package api

import (
	"context"
	"crypto/rand"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/liesstv/sofahelm/internal/lab"
)

func TestRoomAPI(t *testing.T) {
	l := lab.Start(t.Context())
	defer l.Close()
	ctl, view, expired := rand.Text(), rand.Text(), rand.Text()
	end := time.Now().Add(time.Hour)
	h, err := New(l, []Grant{
		{ctl, []string{"living"}, "control", end},
		{view, []string{"living"}, "read", end},
		{expired, []string{"bedroom"}, "read", time.Now().Add(-time.Second)},
	})
	if err != nil {
		t.Fatal(err)
	}
	request := func(method, path, token, body string) (int, string) {
		r := httptest.NewRequest(method, "/api/v1/"+path, strings.NewReader(body))
		r.Header.Set("Content-Type", "application/json")
		r.Header.Set("Authorization", "Bearer "+token)
		r.Header.Set("Idempotency-Key", "test-1")
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		return w.Code, w.Body.String()
	}
	for _, tok := range []string{"", expired, "bogus"} {
		if code, _ := request("GET", "rooms", tok, ""); code != 401 {
			t.Fatal("bad auth", code)
		}
	}
	for _, path := range []string{"rooms", "devices", "devices/tv-a/state", "devices/tv-a/capabilities"} {
		code, s := request("GET", path, view, "")
		if code != 200 || strings.Contains(s, "bedroom") || strings.Contains(s, "tv-b") || strings.Contains(s, view) {
			t.Fatal("scope", path, code)
		}
	}
	if code, _ := request("GET", "devices/tv-b/state", ctl, ""); code != 404 {
		t.Fatal("cross-room read")
	}
	path := "devices/tv-a/commands"
	cmd := Input{Epoch: h.epoch, Room: "living", Op: "photos", Generation: l.State("living").Generation, Revision: 0, Assignment: 1, Expires: time.Now().Add(time.Second).UnixMilli()}
	data, _ := json.Marshal(cmd)
	if code, _ := request("POST", path, view, string(data)); code != 403 {
		t.Fatal("read only")
	}
	if code, _ := request("POST", "devices/tv-b/commands", ctl, string(data)); code != 404 {
		t.Fatal("cross-room write")
	}
	results := make(chan int, 8)
	for range 8 {
		go func() { code, _ := request("POST", path, ctl, string(data)); results <- code }()
	}
	for range 8 {
		if code := <-results; code != 200 {
			t.Fatal("duplicate", code)
		}
	}
	if l.State("living").Revision != 1 || l.State("bedroom").Revision != 0 {
		t.Fatal("effect count")
	}
	if code, _ := request("POST", path, ctl, strings.Replace(string(data), "photos", "home", 1)); code != 409 {
		t.Fatal("changed payload")
	}
	if code, s := request("GET", "commands/test-1", ctl, ""); code != 200 || !strings.Contains(s, "applied") {
		t.Fatal("no receipt")
	}
	if code, _ := request("GET", "commands/test-1", view, ""); code != 404 {
		t.Fatal("receipt shared across grants")
	}
}

func TestRefuseStaleAndOffline(t *testing.T) {
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	l := lab.Start(ctx)
	defer l.Close()
	key := rand.Text()
	h, err := New(l, []Grant{{key, []string{"living"}, "control", time.Now().Add(time.Hour)}})
	if err != nil {
		t.Fatal(err)
	}
	post := func(c Input) int {
		data, _ := json.Marshal(c)
		r := httptest.NewRequest(http.MethodPost, "/api/v1/devices/tv-a/commands", strings.NewReader(string(data)))
		r.Header.Set("Content-Type", "application/json")
		r.Header.Set("Authorization", "Bearer "+key)
		r.Header.Set("Idempotency-Key", rand.Text())
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		return w.Code
	}
	c := Input{Epoch: h.epoch, Room: "living", Generation: 1, Assignment: 1, Op: "home"}
	if post(c) != 409 {
		t.Fatal("expired")
	}
	c.Expires = time.Now().Add(500 * time.Millisecond).UnixMilli()
	c.Epoch = "previous"
	if post(c) != 409 {
		t.Fatal("controller restart replay")
	}
	c.Epoch = h.epoch
	c.Revision = 5
	if post(c) != 409 {
		t.Fatal("revision")
	}
	c.Revision = 0
	c.Op = "insert"
	if post(c) != 422 {
		t.Fatal("unauthorized text")
	}
	c.Op = "photos"
	l.Disconnect("living")
	if post(c) != 503 {
		t.Fatal("offline")
	}
}

func TestGrantsFile(t *testing.T) {
	l := lab.StartUnpaired(t.Context())
	defer l.Close()
	path := filepath.Join(t.TempDir(), "grants.json")
	g := Grant{rand.Text(), []string{"living"}, "control", time.Now().Add(time.Hour)}
	b, _ := json.Marshal([]Grant{g})
	if err := os.WriteFile(path, b, 0600); err != nil {
		t.Fatal(err)
	}
	if _, err := Load(l, path); err != nil {
		t.Fatal(err)
	}
	if err := os.Chmod(path, 0644); err != nil {
		t.Fatal(err)
	}
	if _, err := Load(l, path); err == nil {
		t.Fatal("readable by others")
	}
	if _, err := New(l, []Grant{g, g}); err == nil {
		t.Fatal("duplicate grants")
	}
	g.Rooms = []string{"unknown"}
	if _, err := New(l, []Grant{g}); err == nil {
		t.Fatal("unknown room")
	}
}

func TestMetricsScope(t *testing.T) {
	l := lab.Start(t.Context())
	defer l.Close()
	token := rand.Text()
	h, err := New(l, []Grant{{token, []string{"living"}, "read", time.Now().Add(time.Hour)}})
	if err != nil {
		t.Fatal(err)
	}
	get := func(auth bool) *httptest.ResponseRecorder {
		r := httptest.NewRequest("GET", "/metrics", nil)
		if auth {
			r.Header.Set("Authorization", "Bearer "+token)
		}
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		return w
	}
	if get(false).Code != 401 {
		t.Fatal("public metrics")
	}
	if l.Send("viewer", l.Command("living", "search", "")) != "applied" {
		t.Fatal("search")
	}
	c := l.Command("living", "insert", "hidden-phrase")
	if l.Send("viewer", c) != "applied" {
		t.Fatal("insert")
	}
	for i, want := range []string{"1", "0", "1"} {
		if i == 1 {
			l.Disconnect("living")
		}
		if i == 2 {
			if err := l.Connect("living"); err != nil {
				t.Fatal(err)
			}
		}
		r := get(true)
		text := r.Body.String()
		if r.Code != 200 || !strings.Contains(text, `sofahelm_agent_online{room="living"} `+want) {
			t.Fatal("liveness", i)
		}
		for _, hidden := range []string{"bedroom", c.Text, c.ID, token, "tv-a", "search"} {
			if strings.Contains(text, hidden) {
				t.Fatal("data leak")
			}
		}
	}
}
