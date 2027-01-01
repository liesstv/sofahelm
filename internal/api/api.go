// Package api exposes room-scoped test automation. Browser and machine
// credentials are deliberately not interchangeable.
package api

import (
	"crypto/rand"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"regexp"
	"slices"
	"strings"
	"sync"
	"time"

	"github.com/liesstv/sofahelm/internal/control"
	"github.com/liesstv/sofahelm/internal/lab"
)

type Grant struct {
	Token      string    `json:"token"`
	Rooms      []string  `json:"rooms"`
	Permission string    `json:"permission"`
	Expires    time.Time `json:"expires"`
}
type Input struct {
	Epoch      string `json:"epoch"`
	Room       string `json:"room"`
	Assignment uint64 `json:"assignment"`
	Generation uint64 `json:"generation"`
	Revision   uint64 `json:"revision"`
	Op         string `json:"op"`
	Expires    int64  `json:"expires"`
}
type Receipt struct {
	ID     string `json:"id"`
	Device string `json:"device"`
	Status string `json:"status"`
}
type entry struct {
	input   Input
	receipt Receipt
	code    int
	until   time.Time
	done    chan struct{}
}
type principal struct {
	tools   http.Handler
	grant   Grant
	mu      sync.Mutex
	entries map[string]*entry
}
type API struct {
	epoch   string
	lab     *lab.Lab
	clients map[[32]byte]*principal
}

var errConfig = errors.New("invalid private grants file")
var keyPattern = regexp.MustCompile("^[A-Za-z0-9_-]{1,80}$")
var ops = []string{"home", "search", "photos", "left", "right", "select"}

func decode(r io.Reader, v any) error {
	d := json.NewDecoder(r)
	d.DisallowUnknownFields()
	if d.Decode(v) != nil || d.Decode(new(any)) != io.EOF {
		return errConfig
	}
	return nil
}
func Load(l *lab.Lab, path string) (*API, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, errConfig
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Mode().Perm()&0077 != 0 || info.Size() > 65536 {
		return nil, errConfig
	}
	var grants []Grant
	if decode(f, &grants) != nil {
		return nil, errConfig
	}
	return New(l, grants)
}
func New(l *lab.Lab, grants []Grant) (*API, error) {
	a := &API{epoch: rand.Text(), lab: l, clients: make(map[[32]byte]*principal)}
	if len(grants) == 0 {
		return nil, errConfig
	}
	for _, g := range grants {
		k := sha256.Sum256([]byte(g.Token))
		if len(g.Token) < 26 || !keyPattern.MatchString(g.Token) || a.clients[k] != nil || len(g.Rooms) == 0 || g.Expires.IsZero() || (g.Permission != "control" && g.Permission != "read") {
			return nil, errConfig
		}
		seen := map[string]bool{}
		for _, room := range g.Rooms {
			if !l.Known(room) || seen[room] {
				return nil, errConfig
			}
			seen[room] = true
		}
		g.Token = ""
		a.clients[k] = &principal{grant: g, entries: make(map[string]*entry)}
	}
	return a, nil
}
func write(w http.ResponseWriter, status int, v any) {
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}
func fail(w http.ResponseWriter, status int) {
	write(w, status, map[string]string{"error": http.StatusText(status)})
}

type observation struct {
	Epoch string `json:"epoch"`
	control.State
	Online     bool `json:"online"`
	Assignment int  `json:"assignment"`
}

func (a *API) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	raw, ok := strings.CutPrefix(r.Header.Get("Authorization"), "Bearer ")
	p := a.clients[sha256.Sum256([]byte(raw))]
	if !ok || p == nil || !time.Now().Before(p.grant.Expires) || len(r.Header.Values("Authorization")) != 1 {
		w.Header().Set("WWW-Authenticate", "Bearer")
		fail(w, 401)
		return
	}
	if r.Header.Get("Origin") != "" || r.URL.RawQuery != "" {
		fail(w, 403)
		return
	}
	if r.URL.Path == "/metrics" && r.Method == "GET" {
		w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
		fmt.Fprintln(w, "# HELP sofahelm_agent_online Paired agent currently connected.")
		fmt.Fprintln(w, "# TYPE sofahelm_agent_online gauge")
		for _, d := range a.observations(p) {
			v := 0
			if d.Online {
				v = 1
			}
			fmt.Fprintf(w, "sofahelm_agent_online{room=%q} %d\n", d.Room, v)
		}
		return
	}
	if r.URL.Path == "/mcp" && p.tools != nil {
		r.Body = http.MaxBytesReader(w, r.Body, 65536)
		p.tools.ServeHTTP(w, r)
		return
	}
	path := strings.TrimPrefix(r.URL.Path, "/api/v1/")
	if path == r.URL.Path {
		fail(w, 404)
		return
	}
	parts := strings.Split(path, "/")
	if len(parts) == 2 && parts[0] == "commands" && keyPattern.MatchString(parts[1]) && r.Method == "GET" {
		p.mu.Lock()
		e := p.entries[parts[1]]
		p.mu.Unlock()
		if e == nil || !time.Now().Before(e.until) {
			fail(w, 404)
			return
		}
		e.returnResult(w, r)
		return
	}
	devices := a.observations(p)
	if r.Method == "GET" && path == "devices" {
		write(w, 200, devices)
		return
	}
	if r.Method == "GET" && path == "rooms" {
		rooms := []map[string]string{}
		for _, d := range devices {
			rooms = append(rooms, map[string]string{"room": d.Room, "device": d.Device})
		}
		write(w, 200, rooms)
		return
	}
	if len(parts) == 3 && parts[0] == "devices" {
		for _, d := range devices {
			if d.Device != parts[1] {
				continue
			}
			switch r.Method + " " + parts[2] {
			case "GET state":
				write(w, 200, d)
				return
			case "GET capabilities":
				write(w, 200, ops)
				return
			case "POST commands":
				a.dispatch(w, r, p, d)
				return
			}
		}
	}
	fail(w, 404)
}

func (e *entry) returnResult(w http.ResponseWriter, r *http.Request) {
	select {
	case <-e.done:
		write(w, e.code, e.receipt)
	case <-r.Context().Done():
		return
	}
}

func (a *API) dispatch(w http.ResponseWriter, r *http.Request, p *principal, d observation) {
	if p.grant.Permission != "control" {
		fail(w, 403)
		return
	}
	id := r.Header.Get("Idempotency-Key")
	if !keyPattern.MatchString(id) || len(r.Header.Values("Idempotency-Key")) != 1 || r.Header.Get("Content-Type") != "application/json" {
		fail(w, 400)
		return
	}
	var in Input
	var raw struct {
		Epoch      string  `json:"epoch"`
		Room       string  `json:"room"`
		Assignment uint64  `json:"assignment"`
		Generation uint64  `json:"generation"`
		Revision   *uint64 `json:"revision"`
		Op         string  `json:"op"`
		Expires    int64   `json:"expires"`
	}
	if decode(http.MaxBytesReader(w, r.Body, 4096), &raw) != nil || raw.Revision == nil {
		fail(w, 400)
		return
	}
	in = Input{raw.Epoch, raw.Room, raw.Assignment, raw.Generation, *raw.Revision, raw.Op, raw.Expires}
	if !slices.Contains(ops, in.Op) {
		fail(w, 422)
		return
	}
	e, code := a.issue(p, d, id, in)
	if code != 0 {
		fail(w, code)
		return
	}
	e.returnResult(w, r)
}

// issue reserves one receipt before dispatch so concurrent retries join the
// same operation. Only the MCP adapter can supply the reserved dot prefix.
func (a *API) issue(p *principal, d observation, id string, in Input) (*entry, int) {
	if p.grant.Permission != "control" || !time.Now().Before(p.grant.Expires) {
		return nil, 403
	}
	now := time.Now()
	p.mu.Lock()
	for k, v := range p.entries {
		if !now.Before(v.until) {
			delete(p.entries, k)
		}
	}
	if prev := p.entries[id]; prev != nil {
		p.mu.Unlock()
		if prev.input != in || prev.receipt.Device != d.Device {
			return nil, 409
		}
		return prev, 0
	}
	if len(p.entries) >= 4096 {
		p.mu.Unlock()
		return nil, 429
	}
	e := &entry{input: in, receipt: Receipt{ID: id, Device: d.Device}, done: make(chan struct{}), until: now.Add(5 * time.Minute)}
	p.entries[id] = e
	if strings.HasPrefix(id, "mcp.") {
		in.Expires = now.Add(3 * time.Second).UnixMilli()
	}
	p.mu.Unlock()
	// Generate an independent internal command identifier so clients cannot
	// interfere with another grant's idempotency namespace.
	switch {
	case !d.Online:
		e.receipt.Status = "offline"
	case in.Epoch != a.epoch || in.Room != d.Room || in.Assignment != 1 || in.Generation != d.Generation || in.Revision != d.Revision:
		e.receipt.Status = "stale"
	case in.Expires <= now.UnixMilli() || in.Expires > now.Add(4*time.Second).UnixMilli():
		e.receipt.Status = "expired"
	case (in.Op == "left" || in.Op == "right" || in.Op == "select") && in.Expires > now.Add(750*time.Millisecond).UnixMilli():
		e.receipt.Status = "expired"
	default:
		c := control.Command{ID: rand.Text(), Room: in.Room, Device: d.Device, Generation: in.Generation, Revision: in.Revision, Op: in.Op, Expires: in.Expires}
		e.receipt.Status = a.lab.Send("viewer", c)
	}
	switch e.receipt.Status {
	case "applied":
		e.code = 200
	case "busy":
		e.code = 429
	case "unknown", "offline":
		e.code = 503
	default:
		e.code = 409
	}
	close(e.done)
	return e, 0
}

func (a *API) observations(p *principal) []observation {
	devices := []observation{}
	for _, room := range p.grant.Rooms {
		st, online := a.lab.Observe(room)
		if st.Generation != 0 {
			devices = append(devices, observation{a.epoch, st, online, 1})
		}
	}
	return devices
}
