// Package lab creates a disposable loopback-only controller, TLS proxy and
// simulated outbound agents. No production endpoints or real credentials.
package lab

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/json"
	"fmt"
	"github.com/liesstv/sofahelm/internal/agent"
	"github.com/liesstv/sofahelm/internal/session"
	"net/http"
	"net/http/httptest"
	"net/http/httputil"
	"net/url"
	"os"
	"sync"
	"time"

	"github.com/coder/websocket"
	"github.com/coder/websocket/wsjson"
	"github.com/liesstv/sofahelm/contracts/fixtures"
	"github.com/liesstv/sofahelm/internal/control"
)

type room struct {
	dispatch     sync.Mutex
	handoff      session.Book
	mu           sync.Mutex
	tv           *control.TV
	secret       string
	state        control.State
	conn         *websocket.Conn
	device, text string
	responses    chan agent.Reply
	stop         context.CancelFunc
	done         chan struct{}
	process      *os.Process
}
type Lab struct {
	interval, timeout time.Duration
	executable        string
	args              []string
	eventsMu          sync.Mutex
	change            chan struct{}
	cancel            context.CancelFunc
	ctx               context.Context
	rooms             map[string]*room
	backend, proxy    *httptest.Server
	logMu             sync.Mutex
	log               bytes.Buffer
}

func Start(ctx context.Context) *Lab {
	l := StartUnpaired(ctx)
	for name := range l.rooms {
		if err := l.Connect(name); err != nil {
			panic(err)
		}
	}
	return l
}
func StartUnpaired(ctx context.Context) *Lab {
	ctx, cancel := context.WithCancel(ctx)
	l := &Lab{ctx: ctx, cancel: cancel, interval: 25 * time.Second, timeout: 10 * time.Second, change: make(chan struct{}), rooms: map[string]*room{}}
	var config []struct{ Room, Device string }
	if err := json.Unmarshal(fixtures.Rooms, &config); err != nil {
		panic(err)
	}
	for _, c := range config {
		l.rooms[c.Room] = &room{device: c.Device, tv: control.NewTV(c.Room, c.Device), secret: rand.Text()}
	}
	mux := http.NewServeMux()
	mux.HandleFunc("GET /ws/v1/agent/{room}", l.accept)
	l.backend = httptest.NewServer(mux)
	upstream, _ := url.Parse(l.backend.URL)
	l.proxy = testProxy(httputil.NewSingleHostReverseProxy(upstream))

	return l
}
func (l *Lab) Close() {
	l.cancel()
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
func (l *Lab) VisibleText(name string) string {
	s := l.rooms[name]
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.text
}
func (l *Lab) Command(name, op, text string) control.Command {
	s := l.State(name)
	return control.Command{ID: rand.Text(), Room: name, Device: s.Device, Generation: s.Generation, Revision: s.Revision, Op: op, Text: text, Expires: time.Now().Add(4 * time.Second).UnixMilli()}
}
func (l *Lab) Diagnostics() string { l.logMu.Lock(); defer l.logMu.Unlock(); return l.log.String() }
func (l *Lab) Send(actor string, c control.Command) (status string) {
	defer func() {
		l.logMu.Lock()
		defer l.logMu.Unlock()
		if l.log.Len() > 32*1024 {
			l.log.Reset()
		}
		fmt.Fprintln(&l.log, status)
	}()
	s := l.rooms[c.Room]
	if s == nil || !allowed(actor, c.Room) {
		return "forbidden"
	}
	// Serialize dispatch per device without holding its state lock while
	// waiting for I/O. Drop overlapping input rather than building a queue.
	if !s.dispatch.TryLock() {
		return "busy"
	}
	defer s.dispatch.Unlock()
	s.mu.Lock()
	conn, responses := s.conn, s.responses
	state := s.state
	s.mu.Unlock()
	if conn == nil {
		return "offline"
	}
	if c.Device != state.Device || c.Generation != state.Generation {
		return "stale"
	}
	if c.Expires <= time.Now().UnixMilli() {
		return "expired"
	}
	ctx, cancel := context.WithTimeout(l.ctx, 2*time.Second)
	defer cancel()
	var reply agent.Reply
	if wsjson.Write(ctx, conn, c) == nil {
		select {
		case reply = <-responses:
		case <-ctx.Done():
		}
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.conn != conn {
		return "unknown"
	}
	result := reply.Result
	next := result.State
	if reply.ID == c.ID && valid(next) && next.Room == c.Room && next.Device == c.Device && next.Generation == c.Generation {
		switch result.Status {
		case "applied":
			if next.Revision == state.Revision+1 {
				s.handoff.Cancel()
				s.state = next
				s.text = ""
				if c.Op == "insert" {
					s.text = c.Text
				}
				l.signal()
				return "applied"
			}
		case "unconfirmed":
			return "unknown"
		case "invalid", "expired", "duplicate", "unsupported", "stale":
			return result.Status
		}
	}
	s.detach()
	l.signal()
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

func (l *Lab) Known(room string) bool { return l.rooms[room] != nil }
func (l *Lab) Observe(room string) (control.State, bool) {
	s := l.rooms[room]
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.state, s.conn != nil
}
