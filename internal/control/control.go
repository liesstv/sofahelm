// Package control defines the simulator protocol. Revisions cover all
// foreground transitions including closing and reopening the same field.
package control

import (
	"strings"
	"sync"
	"time"
	"unicode/utf8"
)

type State struct {
	Room       string `json:"room"`
	Device     string `json:"device"`
	Generation uint64 `json:"generation"`
	Revision   uint64 `json:"revision"`
	App        string `json:"app"`
}
type Command struct {
	ID         string `json:"id"`
	Room       string `json:"room"`
	Device     string `json:"device"`
	Generation uint64 `json:"generation"`
	Revision   uint64 `json:"revision"`
	Op         string `json:"op"`
	Text       string `json:"text,omitempty"`
	Expires    int64  `json:"expires"`
}
type Result struct {
	Status string
	State  State
}

func (c Command) Check(s State, now time.Time) string {
	if c.Expires <= now.UnixMilli() {
		return "expired"
	}
	if c.ID == "" || len(c.ID) > 128 || c.Expires > now.Add(4*time.Second).UnixMilli() {
		return "invalid"
	}
	if c.Room != s.Room || c.Device != s.Device || c.Generation != s.Generation || c.Revision != s.Revision {
		return "stale"
	}
	switch c.Op {
	case "photos", "home", "search":
		if c.Text != "" {
			return "invalid"
		}
	case "insert":
		if s.App != "search" || strings.TrimSpace(c.Text) == "" || len(c.Text) > 4096 || !utf8.ValidString(c.Text) {
			return "invalid"
		}
	default:
		return "unsupported"
	}
	return ""
}

type TV struct {
	mu    sync.Mutex
	state State
	text  string
	seen  map[string]time.Time
}

func NewTV(room, device string) *TV {
	return &TV{state: State{Room: room, Device: device, App: "home"}, seen: make(map[string]time.Time)}
}
func (t *TV) Reconnect() State {
	t.mu.Lock()
	defer t.mu.Unlock()
	t.state.Generation++
	return t.state
}
func (t *TV) VisibleText() string { t.mu.Lock(); defer t.mu.Unlock(); return t.text }
func (t *TV) Apply(c Command) Result {
	t.mu.Lock()
	defer t.mu.Unlock()
	now := time.Now()
	for id, until := range t.seen {
		if !now.Before(until) {
			delete(t.seen, id)
		}
	}
	if _, ok := t.seen[c.ID]; ok {
		return Result{"duplicate", t.state}
	}
	if err := c.Check(t.state, now); err != "" {
		return Result{err, t.state}
	}
	if c.Op == "insert" {
		t.text = c.Text
	} else {
		t.state.App = c.Op
		t.text = ""
	}
	t.state.Revision++
	t.seen[c.ID] = now.Add(5 * time.Minute)
	return Result{"applied", t.state}
}

// LocalHome models a physical shortcut, independent of the controller.
func (t *TV) LocalHome() {
	t.mu.Lock()
	defer t.mu.Unlock()
	t.state.App = "home"
	t.state.Revision++
	t.text = ""
}
