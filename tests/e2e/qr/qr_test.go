package qr_test

import (
	"github.com/liesstv/sofahelm/internal/lab"
	"github.com/liesstv/sofahelm/internal/session"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

func TestClaim(t *testing.T) {
	var b session.Book
	now := time.Now()
	f := session.Field{Room: "living", Device: "a", Generation: 1, Revision: 3}
	token := b.Issue(f, now)
	if b.Claim(token, "guest", false, f, now) != "" {
		t.Fatal("unauthorized")
	}
	var wins atomic.Int32
	var wg sync.WaitGroup
	for range 16 {
		wg.Go(func() {
			if b.Claim(token, "owner", true, f, now) != "" {
				wins.Add(1)
			}
		})
	}
	wg.Wait()
	if wins.Load() != 1 {
		t.Fatal(wins.Load())
	}
}
func TestExpiry(t *testing.T) {
	var b session.Book
	now := time.Now()
	f := session.Field{Room: "living", Device: "a", Generation: 1, Revision: 3}
	if b.Claim(b.Issue(f, now), "a", true, f, now.Add(90*time.Second)) != "" {
		t.Fatal("expired")
	}
	lease := func() string { return b.Claim(b.Issue(f, now), "a", true, f, now) }
	k := lease()
	if b.Commit(k, "b", f, now) || !b.Commit(k, "a", f, now) || b.Commit(k, "a", f, now) {
		t.Fatal("one editor once")
	}
	if b.Commit(lease(), "a", f, now.Add(2*time.Minute)) {
		t.Fatal("late")
	}
	for _, wrong := range []session.Field{{Room: "living", Device: "a", Generation: 2, Revision: 3}, {Room: "living", Device: "a", Generation: 1, Revision: 4}, {Room: "bedroom", Device: "b", Generation: 1, Revision: 3}} {
		if b.Commit(lease(), "a", wrong, now) {
			t.Fatal("stale field")
		}
	}
}

func TestRoundTrip(t *testing.T) {
	l := lab.Start(t.Context())
	defer l.Close()
	const name = "living"
	run := func(op string) {
		t.Helper()
		if l.Send("viewer", l.Command(name, op, "")) != "applied" {
			t.Fatal(op)
		}
	}
	if l.ShowCode(name) != "" {
		t.Fatal("no field")
	}
	run("search")
	claim := func() string {
		t.Helper()
		code := l.ShowCode(name)
		if code == "" || l.Scan("guest", code) != "" {
			t.Fatal("permission")
		}
		key := l.Scan("viewer", code)
		if key == "" || l.Scan("viewer", code) != "" {
			t.Fatal("claim")
		}
		return key
	}
	key := claim()
	run("home")
	run("search")
	if l.Submit("viewer", key, "stale") == "applied" {
		t.Fatal("reopened")
	}
	key = claim()
	l.Disconnect(name)
	l.Connect(name)
	if l.Submit("viewer", key, "stale") == "applied" {
		t.Fatal("reconnected")
	}
	key = claim()
	if l.Submit("viewer", key, "acción") != "applied" || l.Submit("viewer", key, "twice") == "applied" || l.VisibleText(name) != "acción" || l.VisibleText("bedroom") != "" {
		t.Fatal("single insertion")
	}
}
