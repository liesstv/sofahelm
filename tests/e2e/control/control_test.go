package control_test

import (
	"github.com/liesstv/sofahelm/internal/lab"
	"testing"
	"time"
)

func TestTwoRooms(t *testing.T) {
	l := lab.Start(t.Context())
	defer l.Close()
	for i := range 100 {
		room, other := "living", "bedroom"
		if i%2 == 1 {
			room, other = other, room
		}
		before := l.State(other)
		c := l.Command(room, "photos", "")
		if l.Send("viewer", c) != "applied" || l.State(room).App != "photos" {
			t.Fatal(i)
		}
		if l.Send("viewer", c) != "duplicate" || l.State(room).Revision != c.Revision+1 {
			t.Fatal("duplicate")
		}
		if l.Send("viewer", l.Command(room, "home", "")) != "applied" || before != l.State(other) {
			t.Fatal("isolation")
		}
	}
}
func TestGuards(t *testing.T) {
	l := lab.Start(t.Context())
	defer l.Close()
	c := l.Command("living", "photos", "")
	if l.Send("guest", c) != "forbidden" {
		t.Fatal("room permission")
	}
	wrong := c
	wrong.Device = "tv-b"
	if l.Send("viewer", wrong) != "stale" {
		t.Fatal("wrong device")
	}
	late := c
	late.Expires = time.Now().UnixMilli()
	if l.Send("viewer", late) != "expired" {
		t.Fatal("late")
	}
	l.Disconnect("living")
	if l.Send("viewer", c) != "offline" {
		t.Fatal("offline")
	}
	l.Connect("living")
	if l.Send("viewer", c) != "stale" {
		t.Fatal("replay")
	}
}

func TestLocalHomeOffline(t *testing.T) {
	l := lab.Start(t.Context())
	defer l.Close()
	if l.Send("viewer", l.Command("living", "photos", "")) != "applied" {
		t.Fatal("photos")
	}
	l.Disconnect("living")
	l.LocalHome("living")
	l.Connect("living")
	if l.State("living").App != "home" {
		t.Fatal("local state was overwritten")
	}
}

func TestFocus(t *testing.T) {
	l := lab.Start(t.Context())
	defer l.Close()
	for _, op := range []string{"right", "select", "home"} {
		if l.Send("viewer", l.Command("living", op, "")) != "applied" {
			t.Fatal(op)
		}
		if op == "select" && l.State("living").App != "search" {
			t.Fatal("wrong selection")
		}
	}
	if l.State("living").Focus != 1 || l.State("bedroom").Focus != 0 {
		t.Fatal("lost focus")
	}
}
