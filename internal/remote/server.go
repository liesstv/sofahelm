// Package remote is a loopback-only development UI for the simulator.
package remote

import (
	"crypto/rand"
	"embed"
	"encoding/json"
	"github.com/liesstv/sofahelm/internal/control"
	"github.com/liesstv/sofahelm/internal/lab"
	"github.com/skip2/go-qrcode"
	"net/http"
	"strings"
	"sync"
	"time"
)

//go:embed index.html app.js app.css capture.js
var files embed.FS

type request struct {
	Action, Key, Room, Text string
	Revision, Generation    uint64
	Expires                 int64
}
type Server struct {
	Automation       http.Handler
	Transcribe       Recognizer
	processor        chan struct{}
	mu               sync.Mutex
	origin, Password string
	Codes            map[string]string
	displays         map[string]string
	sessions         map[string]time.Time
	until            time.Time
	clock            func() time.Time
	lab              *lab.Lab
	changed          chan struct{}
}

func New(l *lab.Lab, origin string) *Server {
	return &Server{processor: make(chan struct{}, 1), origin: origin, Password: rand.Text(), Codes: map[string]string{"living": rand.Text()[:12], "bedroom": rand.Text()[:12]}, displays: map[string]string{}, sessions: map[string]time.Time{}, clock: time.Now, until: time.Now().Add(5 * time.Minute), lab: l, changed: make(chan struct{})}
}
func (s *Server) notify() { close(s.changed); s.changed = make(chan struct{}) }
func (s *Server) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Cache-Control", "no-store")
	w.Header().Set("Referrer-Policy", "no-referrer")
	w.Header().Set("X-Content-Type-Options", "nosniff")
	w.Header().Set("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")
	if "http://"+r.Host != s.origin {
		w.WriteHeader(403)
		return
	}
	if (strings.HasPrefix(r.URL.Path, "/api/v1/") || r.URL.Path == "/mcp" || r.URL.Path == "/metrics") && s.Automation != nil {
		s.Automation.ServeHTTP(w, r)
		return
	}
	switch r.URL.Path {
	case "/livez", "/readyz":
		if r.Method != http.MethodGet && r.Method != http.MethodHead {
			w.WriteHeader(405)
			return
		}
		w.Header().Set("Content-Type", "text/plain; charset=utf-8")
		if r.URL.Path == "/readyz" && !s.lab.Ready() {
			w.WriteHeader(503)
			return
		}
		_, _ = w.Write([]byte("ok\n"))
		return
	case "/", "/app.js", "/app.css", "/capture.js":
		http.FileServerFS(files).ServeHTTP(w, r)
		return
	case "/speech":
		s.speech(w, r)
		return
	case "/events":
		s.events(w, r)
		return
	case "/api":
	default:
		w.WriteHeader(404)
		return
	}
	if r.Method != "POST" || r.Header.Get("Origin") != s.origin || r.Header.Get("Content-Type") != "application/json" {
		w.WriteHeader(403)
		return
	}
	var in request
	if json.NewDecoder(http.MaxBytesReader(w, r.Body, 16384)).Decode(&in) != nil {
		w.WriteHeader(400)
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	now := s.clock()
	w.Header().Set("Content-Type", "application/json")
	out := func(v any) { _ = json.NewEncoder(w).Encode(v) }
	if in.Action == "login" {
		if in.Key != s.Password {
			w.WriteHeader(401)
			return
		}
		for id, end := range s.sessions {
			if !now.Before(end) {
				delete(s.sessions, id)
			}
		}
		id := rand.Text()
		s.sessions[id] = now.Add(time.Hour)
		http.SetCookie(w, &http.Cookie{Name: "operator", Value: id, HttpOnly: true, SameSite: http.SameSiteStrictMode, Path: "/", MaxAge: 3600})
		out(true)
		return
	}
	id := sessionID(r)
	if !now.Before(s.sessions[id]) {
		w.WriteHeader(401)
		return
	}
	name := in.Room
	switch in.Action {
	case "logout":
		delete(s.sessions, id)
		s.notify()
		out(true)
		return
	case "rooms":
		states := map[string]any{}
		for room := range s.displays {
			st, online := s.lab.Observe(room)
			states[room] = struct {
				control.State
				Online bool `json:"online"`
			}{st, online}
		}
		out(states)
		return
	case "pair":
		if in.Key == "" || s.Codes[name] != in.Key || !now.Before(s.until) {
			w.WriteHeader(403)
			return
		}
		delete(s.Codes, name)
		s.mu.Unlock()
		err := s.lab.Connect(name)
		s.mu.Lock()
		if err != nil {
			s.Codes[name] = in.Key
			w.WriteHeader(503)
			return
		}
		s.displays[name] = id
		s.notify()
		out(true)
		return
	case "scan":
		room, k := s.lab.ScanFor("viewer", id, in.Key)
		if k == "" {
			w.WriteHeader(409)
			return
		}
		out(map[string]any{"room": room, "key": k, "revision": s.lab.State(room).Revision, "generation": s.lab.State(room).Generation})
		return
	case "send":
		s.mu.Unlock()
		status := s.lab.SubmitFor("viewer", id, in.Key, in.Text)
		s.mu.Lock()
		if status != "applied" {
			w.WriteHeader(409)
			return
		}
		s.notify()
		out(true)
		return
	}
	if s.displays[name] == "" {
		w.WriteHeader(409)
		return
	}
	state := s.lab.State(name)
	// Home targets the room, never the previously focused app or field.
	if in.Generation != state.Generation || (in.Action != "home" && in.Revision != state.Revision) {
		w.WriteHeader(409)
		return
	}
	switch in.Action {
	case "display":
		// Only the browser acting as the TV can read the current field.
		if s.displays[name] != id {
			w.WriteHeader(403)
			return
		}
		out(s.lab.VisibleText(name))
	case "qr":
		if s.displays[name] != id {
			w.WriteHeader(403)
			return
		}
		code := s.lab.ShowCode(name)
		if code == "" {
			w.WriteHeader(409)
			return
		}
		data, err := qrcode.Encode(s.origin+"/#"+code, qrcode.Medium, 320)
		if err != nil {
			w.WriteHeader(500)
			return
		}
		w.Header().Set("X-Local-Handoff", code)
		w.Header().Set("Content-Type", "image/png")
		w.Write(data)
	case "photos", "home", "search", "left", "right", "select":
		if in.Expires <= now.UnixMilli() || in.Expires > now.Add(750*time.Millisecond).UnixMilli() {
			w.WriteHeader(409)
			return
		}
		c := s.lab.Command(name, in.Action, "")
		c.Expires = in.Expires
		c.Generation = in.Generation
		c.Revision = state.Revision
		s.mu.Unlock()
		status := s.lab.Send("viewer", c)
		s.mu.Lock()
		if status == "busy" {
			w.WriteHeader(429)
			return
		}
		if status == "unknown" || status == "offline" {
			w.WriteHeader(503)
			return
		}
		if status != "applied" {
			w.WriteHeader(409)
			return
		}
		s.notify()
		out(true)
	default:
		w.WriteHeader(400)
	}
}

func sessionID(r *http.Request) string {
	c, err := r.Cookie("operator")
	if err != nil {
		return ""
	}
	return c.Value
}

// Push invalidations only. Subscribe before the initial refresh so events
// racing a snapshot cannot leave the UI permanently behind.
func (s *Server) events(w http.ResponseWriter, r *http.Request) {
	id := sessionID(r)
	s.mu.Lock()
	end := s.sessions[id]
	start := s.clock()
	s.mu.Unlock()
	if !start.Before(end) {
		w.WriteHeader(401)
		return
	}
	w.Header().Set("Content-Type", "text/event-stream")
	timer := time.NewTimer(end.Sub(start))
	defer timer.Stop()
	for {
		s.mu.Lock()
		ch := s.changed
		link := s.lab.Changes()
		valid := s.clock().Before(s.sessions[id])
		s.mu.Unlock()
		if !valid {
			return
		}
		if _, err := w.Write([]byte("data: refresh\n\n")); err != nil {
			return
		}
		w.(http.Flusher).Flush()
		select {
		case <-timer.C:
			return
		case <-link:
		case <-ch:
		case <-r.Context().Done():
			return
		}
	}
}
