// Package lab creates a disposable loopback-only controller, TLS proxy and
// simulated outbound agents. No production endpoints or real credentials.
package lab

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/json"
	"fmt"
	"github.com/liesstv/sofahelm/internal/session"
	"net/http"
	"net/http/httptest"
	"net/http/httputil"
	"net/url"
	"strings"
	"sync"
	"time"

	"github.com/coder/websocket"
	"github.com/coder/websocket/wsjson"
	"github.com/liesstv/sofahelm/contracts/fixtures"
	"github.com/liesstv/sofahelm/internal/control"
)

type room struct {
	handoff session.Book
	mu      sync.Mutex
	tv      *control.TV
	secret  string
	state   control.State
	conn    *websocket.Conn
	agent   *websocket.Conn
}
type Lab struct {
	ctx            context.Context
	rooms          map[string]*room
	backend, proxy *httptest.Server
	logMu          sync.Mutex
	log            bytes.Buffer
}

func Start(ctx context.Context) *Lab {
	l := StartUnpaired(ctx)
	for name := range l.rooms {
		l.Connect(name)
	}
	return l
}
func StartUnpaired(ctx context.Context) *Lab {
	l := &Lab{ctx: ctx, rooms: map[string]*room{}}
	var config []struct{ Room, Device string }
	if err := json.Unmarshal(fixtures.Rooms, &config); err != nil {
		panic(err)
	}
	for _, c := range config {
		l.rooms[c.Room] = &room{tv: control.NewTV(c.Room, c.Device), secret: rand.Text()}
	}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /ws/v1/agent/{room}", l.accept)
	l.backend = httptest.NewServer(mux)
	upstream, _ := url.Parse(l.backend.URL)
	l.proxy = httptest.NewTLSServer(httputil.NewSingleHostReverseProxy(upstream))

	return l
}
func (l *Lab) accept(w http.ResponseWriter, r *http.Request) {
	slot := l.rooms[r.PathValue("room")]
	if slot == nil || r.Header.Get("Authorization") != "Bearer "+slot.secret || r.Header.Get("Origin") != "" {
		w.WriteHeader(http.StatusForbidden)
		return
	}
	conn, err := websocket.Accept(w, r, nil)
	if err != nil {
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	var snapshot control.State
	if wsjson.Read(ctx, conn, &snapshot) != nil {
		conn.CloseNow()
		return
	}
	slot.mu.Lock()
	defer slot.mu.Unlock()
	if slot.conn != nil || snapshot.Generation <= slot.state.Generation || snapshot.Room != r.PathValue("room") || snapshot.Device != slot.state.Device {
		conn.CloseNow()
		return
	}
	slot.conn = conn
	slot.state = snapshot
	if wsjson.Write(ctx, conn, "ready") != nil {
		slot.conn = nil
		conn.CloseNow()
	}
}
func (l *Lab) Connect(name string) {
	slot := l.rooms[name]
	slot.mu.Lock()
	if slot.agent != nil {
		slot.mu.Unlock()
		panic("already connected")
	}
	snapshot := slot.tv.Reconnect()
	slot.state.Device = snapshot.Device
	slot.mu.Unlock()
	ctx, cancel := context.WithTimeout(l.ctx, 4*time.Second)
	defer cancel()
	conn, _, err := websocket.Dial(ctx, "wss"+strings.TrimPrefix(l.proxy.URL, "https")+"/ws/v1/agent/"+name, &websocket.DialOptions{
		HTTPClient: l.proxy.Client(), HTTPHeader: http.Header{"Authorization": {"Bearer " + slot.secret}}})
	if err != nil {
		panic(err)
	}
	var ready string
	if wsjson.Write(ctx, conn, snapshot) != nil || wsjson.Read(ctx, conn, &ready) != nil || ready != "ready" {
		panic("agent handshake failed")
	}
	slot.mu.Lock()
	slot.agent = conn
	slot.mu.Unlock()
	go func() {
		defer conn.CloseNow()
		for {
			var c control.Command
			if wsjson.Read(l.ctx, conn, &c) != nil {
				return
			}
			if wsjson.Write(l.ctx, conn, slot.tv.Apply(c)) != nil {
				return
			}
		}
	}()
}
func (l *Lab) Disconnect(name string) {
	s := l.rooms[name]
	s.mu.Lock()
	defer s.mu.Unlock()
	s.handoff.Cancel()
	if s.conn != nil {
		s.conn.CloseNow()
		s.conn = nil
	}
	if s.agent != nil {
		s.agent.CloseNow()
		s.agent = nil
	}
}
func (l *Lab) Close() {
	for name := range l.rooms {
		l.Disconnect(name)
	}
	l.proxy.Close()
	l.backend.Close()
}
func (l *Lab) State(name string) control.State {
	s := l.rooms[name]
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.state
}
func (l *Lab) VisibleText(name string) string { return l.rooms[name].tv.VisibleText() }
func (l *Lab) Command(name, op, text string) control.Command {
	s := l.State(name)
	return control.Command{ID: rand.Text(), Room: name, Device: s.Device, Generation: s.Generation, Revision: s.Revision, Op: op, Text: text, Expires: time.Now().Add(4 * time.Second).UnixMilli()}
}
func (l *Lab) Diagnostics() string { l.logMu.Lock(); defer l.logMu.Unlock(); return l.log.String() }
func (l *Lab) Send(actor string, c control.Command) (status string) {
	defer func() { l.logMu.Lock(); defer l.logMu.Unlock(); fmt.Fprintln(&l.log, status) }()
	s := l.rooms[c.Room]
	if s == nil || !allowed(actor, c.Room) {
		return "forbidden"
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.conn == nil {
		return "offline"
	}
	// The agent is authoritative for duplicate detection. Fence a previous
	// session before dispatch, even when the same application is still open.
	if c.Device != s.state.Device || c.Generation != s.state.Generation {
		return "stale"
	}
	ctx, cancel := context.WithTimeout(l.ctx, 2*time.Second)
	defer cancel()
	var r control.Result
	if wsjson.Write(ctx, s.conn, c) != nil || wsjson.Read(ctx, s.conn, &r) != nil {
		s.conn.CloseNow()
		s.conn = nil
		return "unknown"
	}
	s.state = r.State
	switch r.Status {
	case "applied", "invalid", "expired", "duplicate", "unsupported", "stale":
		return r.Status
	}
	return "unknown"
}

func allowed(actor, name string) bool {
	return actor == "viewer" || actor == "guest" && name == "bedroom"
}

// A scan carries only a random secret. Resolve it against live fields, never
// a destination supplied by the scanning phone.
func (s *room) field() session.Field {
	if s.conn == nil || s.state.App != "search" {
		return session.Field{}
	}
	return session.Field{Room: s.state.Room, Device: s.state.Device, Generation: s.state.Generation, Revision: s.state.Revision}
}
func (l *Lab) ShowCode(name string) string {
	s := l.rooms[name]
	if s == nil {
		return ""
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.handoff.Issue(s.field(), time.Now())
}
func (l *Lab) Scan(actor, code string) string {
	_, key := l.ScanFor(actor, actor, code)
	return key
}
func (l *Lab) ScanFor(actor, editor, code string) (string, string) {
	for name, s := range l.rooms {
		s.mu.Lock()
		key := s.handoff.Claim(code, editor, allowed(actor, name), s.field(), time.Now())
		s.mu.Unlock()
		if key != "" {
			return name, key
		}
	}
	return "", ""
}
func (l *Lab) Submit(actor, key, text string) string {
	return l.SubmitFor(actor, actor, key, text)
}
func (l *Lab) SubmitFor(actor, editor, key, text string) string {
	for name, s := range l.rooms {
		if !allowed(actor, name) {
			continue
		}
		s.mu.Lock()
		f := s.field()
		ok := s.handoff.Commit(key, editor, f, time.Now())
		s.mu.Unlock()
		if ok {
			// Preserve the checked field even if Home races this submission.
			return l.Send(actor, control.Command{ID: rand.Text(), Room: name, Device: f.Device, Generation: f.Generation, Revision: f.Revision, Op: "insert", Text: text, Expires: time.Now().Add(4 * time.Second).UnixMilli()})
		}
	}
	return "stale"
}

// LocalHome models the offline shortcut. Reconnect reports the new snapshot.
func (l *Lab) LocalHome(name string) {
	s := l.rooms[name]
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.conn != nil {
		panic("offline simulation requires disconnect")
	}
	s.tv.LocalHome()
}

func (l *Lab) Editing(name, actor, key string) bool {
	s := l.rooms[name]
	if s == nil {
		return false
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.handoff.Active(key, actor, s.field(), time.Now())
}
