package remote

import (
	"bytes"
	"context"
	"encoding/json"
	"github.com/liesstv/sofahelm/internal/lab"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"
)

func TestSession(t *testing.T) {
	l := lab.StartUnpaired(t.Context())
	defer l.Close()
	now := time.Now()
	a := New(l, "http://127.0.0.1:9000")
	a.clock = func() time.Time { return now }
	var cookie *http.Cookie
	post := func(in request, origin string, expected int) {
		t.Helper()
		data, _ := json.Marshal(in)
		r := httptest.NewRequest("POST", a.origin+"/api", bytes.NewReader(data))
		r.Header.Set("Origin", origin)
		r.Header.Set("Content-Type", "application/json")
		if cookie != nil {
			r.AddCookie(cookie)
		}
		w := httptest.NewRecorder()
		a.ServeHTTP(w, r)
		if w.Code != expected {
			t.Fatalf("%s: %d want %d", in.Action, w.Code, expected)
		}
		if in.Action == "login" && expected == 200 {
			cookie = w.Result().Cookies()[0]
			if !cookie.HttpOnly || cookie.SameSite != http.SameSiteStrictMode {
				t.Fatal("cookie")
			}
		}
	}
	login := request{Action: "login", Key: a.Password}
	post(login, "https://wrong.example", 403)
	post(request{Action: "rooms"}, a.origin, 401)
	post(request{Action: "login", Key: "bad"}, a.origin, 401)
	post(login, a.origin, 200)
	pair := request{Action: "pair", Room: "living", Key: a.Codes["bedroom"]}
	post(pair, a.origin, 403)
	pair.Key = a.Codes["living"]
	post(pair, a.origin, 200)
	post(pair, a.origin, 403)
	now = now.Add(6 * time.Minute)
	post(request{Action: "pair", Room: "bedroom", Key: a.Codes["bedroom"]}, a.origin, 403)
	post(request{Action: "logout"}, a.origin, 200)
	post(request{Action: "rooms"}, a.origin, 401)
	post(login, a.origin, 200)
	now = now.Add(time.Hour)
	post(request{Action: "rooms"}, a.origin, 401)
}

func TestControllerProbes(t *testing.T) {
	ctx, cancel := context.WithCancel(t.Context())
	defer cancel()
	l := lab.Start(ctx)
	defer l.Close()
	a := New(l, "http://127.0.0.1:9000")
	l.Disconnect("living")
	for _, path := range []string{"/livez", "/readyz"} {
		w := httptest.NewRecorder()
		a.ServeHTTP(w, httptest.NewRequest("GET", a.origin+path, nil))
		if w.Code != 200 || w.Body.String() != "ok\n" {
			t.Fatal(path, w.Code)
		}
	}
	cancel()
	w := httptest.NewRecorder()
	a.ServeHTTP(w, httptest.NewRequest("GET", a.origin+"/readyz", nil))
	if w.Code != 503 {
		t.Fatal("ready during shutdown")
	}
}
