package lab

import (
	"github.com/coder/websocket/wsjson"
	"github.com/liesstv/sofahelm/internal/agent"
	"github.com/liesstv/sofahelm/internal/control"
	"os"
	"testing"
	"time"
)

func waitFor(t *testing.T, ready func() bool) {
	t.Helper()
	deadline := time.Now().Add(8 * time.Second)
	for !ready() {
		if time.Now().After(deadline) {
			t.Fatal("timed out waiting for connection transition")
		}
		time.Sleep(10 * time.Millisecond)
	}
}
func TestReconnect(t *testing.T) {
	l := Start(t.Context())
	defer l.Close()
	if l.Send("viewer", l.Command("living", "search", "")) != "applied" {
		t.Fatal("search")
	}
	key := l.Scan("viewer", l.ShowCode("living"))
	old := l.Command("living", "home", "")
	l.Interrupt("living")
	if l.Send("viewer", l.Command("bedroom", "photos", "")) != "applied" {
		t.Fatal("room blocked")
	}
	waitFor(t, func() bool { return l.State("living").Generation > old.Generation && l.Online("living") })
	if l.State("living").App != "search" || l.Send("viewer", old) != "stale" || l.Submit("viewer", key, "old") != "stale" {
		t.Fatal("stale input")
	}
}
func TestWrongIdentity(t *testing.T) {
	l := StartUnpaired(t.Context())
	defer l.Close()
	cfg := l.config("living")
	for _, bad := range []string{"device", "token", "version", "room", "duplicate"} {
		b := cfg
		switch bad {
		case "device":
			b.Device = "tv-b"
		case "token":
			b.Token = "invalid"
		case "version":
			b.Version = 9
		case "room":
			b.Room = "bedroom"
		case "duplicate":
			l.Connect("living")
		}
		conn, err := agent.Open(t.Context(), b, control.NewTV(b.Room, b.Device))
		if err == nil {
			conn.CloseNow()
			t.Fatal("accepted", bad)
		}
	}
}
func TestMissingPong(t *testing.T) {
	l := StartUnpaired(t.Context())
	defer l.Close()
	l.interval = 40 * time.Millisecond
	l.timeout = 80 * time.Millisecond
	cfg := l.config("living")
	conn, err := agent.Open(t.Context(), cfg, control.NewTV(cfg.Room, cfg.Device))
	if err != nil {
		t.Fatal(err)
	}
	defer conn.CloseNow()
	// With no reader the client cannot answer control frames.
	waitFor(t, func() bool { return !l.Online("living") })
	if l.Send("viewer", l.Command("living", "photos", "")) != "offline" {
		t.Fatal("queued offline")
	}
}

// The child uses only this isolated test entry point, never the user's desktop.
func TestChildHelper(t *testing.T) {
	if len(os.Args) < 2 || os.Args[1] != "-test.run=^TestChildHelper$" {
		return
	}
	if agent.Child(t.Context(), os.Stdin) != nil {
		t.Fatal("bootstrap")
	}
}
func TestProcessRecovery(t *testing.T) {
	l := StartUnpaired(t.Context())
	defer l.Close()
	self, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	l.UseProcesses(self, "-test.run=^TestChildHelper$")
	if err := l.Connect("living"); err != nil {
		t.Fatal(err)
	}
	if err := l.Connect("bedroom"); err != nil {
		t.Fatal(err)
	}
	if l.Send("viewer", l.Command("living", "photos", "")) != "applied" {
		t.Fatal("photo")
	}
	old := l.State("living")
	s := l.rooms["living"]
	s.mu.Lock()
	child := s.process
	s.mu.Unlock()
	if child == nil || child.Pid == os.Getpid() {
		t.Fatal("no separate process")
	}
	if err := child.Kill(); err != nil {
		t.Fatal(err)
	}
	if l.Send("viewer", l.Command("bedroom", "search", "")) != "applied" {
		t.Fatal("second room stalled")
	}
	waitFor(t, func() bool { return l.State("living").Generation > old.Generation && l.Online("living") })
	if l.State("living").App != "home" || l.State("bedroom").App != "search" {
		t.Fatal("incorrect recovery state")
	}
	l.Disconnect("living")
	if l.Online("living") || s.process != nil {
		t.Fatal("child survived shutdown")
	}
}

func TestUncertainDelivery(t *testing.T) {
	l := StartUnpaired(t.Context())
	defer l.Close()
	if err := l.Connect("bedroom"); err != nil {
		t.Fatal(err)
	}
	cfg := l.config("living")
	tv := control.NewTV(cfg.Room, cfg.Device)
	conn, err := agent.Open(t.Context(), cfg, tv)
	if err != nil {
		t.Fatal(err)
	}
	defer conn.CloseNow()
	result := make(chan string, 1)
	go func() { result <- l.Send("viewer", l.Command("living", "photos", "")) }()
	var c control.Command
	if err := wsjson.Read(t.Context(), conn, &c); err != nil {
		t.Fatal(err)
	}
	if tv.Apply(c).Status != "applied" {
		t.Fatal("apply failed")
	}
	if l.Send("viewer", l.Command("bedroom", "right", "")) != "applied" {
		t.Fatal("other room stalled")
	}
	conn.CloseNow()
	if <-result != "unknown" {
		t.Fatal("lost acknowledgment was treated as success")
	}
	next, err := agent.Open(t.Context(), cfg, tv)
	if err != nil {
		t.Fatal(err)
	}
	defer next.CloseNow()
	if l.State("living").Revision != 1 || l.State("living").App != "photos" {
		t.Fatal("snapshot lost")
	}
	if l.Send("viewer", c) != "stale" {
		t.Fatal("old request dispatched")
	}
}
