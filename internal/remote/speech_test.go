package remote

import (
	"context"
	"encoding/json"
	"github.com/coder/websocket"
	"github.com/coder/websocket/wsjson"
	"github.com/liesstv/sofahelm/internal/lab"
	"net/http"
	"net/http/httptest"
	"os"
	"strings"
	"testing"
	"time"
)

func TestSpeechIsolation(t *testing.T) {
	ctx, cancel := context.WithTimeout(t.Context(), 6*time.Second)
	defer cancel()
	l := lab.Start(ctx)
	defer l.Close()
	a := New(l, "")
	a.sessions["editor"] = time.Now().Add(time.Minute)
	entered := make(chan struct{})
	stopped := make(chan struct{})
	a.Transcribe = func(ctx context.Context, lang string, pcm []byte) (string, error) {
		if lang != "es" || len(pcm) != 16000 {
			t.Error("invalid input")
		}
		close(entered)
		<-ctx.Done()
		close(stopped)
		return "never deliver", ctx.Err()
	}
	srv := httptest.NewServer(a)
	defer srv.Close()
	a.origin = srv.URL
	l.Send("viewer", l.Command("living", "search", ""))
	_, key := l.ScanFor("viewer", "editor", l.ShowCode("living"))
	dial := func(secret string) *websocket.Conn {
		c, _, err := websocket.Dial(ctx, "ws"+strings.TrimPrefix(srv.URL, "http")+"/speech", &websocket.DialOptions{HTTPHeader: http.Header{"Origin": {srv.URL}, "Cookie": {"operator=editor"}}})
		if err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() { c.CloseNow() })
		if err := wsjson.Write(ctx, c, map[string]string{"key": secret, "lang": "es", "room": "living"}); err != nil {
			t.Fatal(err)
		}
		return c
	}
	var reply map[string]string
	if wsjson.Read(ctx, dial("bad"), &reply) == nil && reply["status"] == "ready" {
		t.Fatal("invalid lease")
	}
	c := dial(key)
	if err := wsjson.Read(ctx, c, &reply); err != nil || reply["status"] != "ready" {
		t.Fatal(err, reply)
	}
	for range 25 {
		if err := c.Write(ctx, websocket.MessageBinary, make([]byte, 640)); err != nil {
			t.Fatal(err)
		}
	}
	c.Write(ctx, websocket.MessageText, []byte("finish"))
	select {
	case <-entered:
	case <-ctx.Done():
		t.Fatal("worker never started")
	}
	if err := wsjson.Read(ctx, dial(key), &reply); err != nil || reply["status"] != "busy" {
		t.Fatal("admission", err, reply)
	}
	if l.Send("viewer", l.Command("living", "home", "")) != "applied" {
		t.Fatal("blocked home")
	}
	select {
	case <-stopped:
	case <-time.After(time.Second):
		t.Fatal("stale worker")
	}
	if strings.Contains(l.Diagnostics(), "never deliver") {
		t.Fatal("leak")
	}
}

func TestSpeechPrivacy(t *testing.T) {
	t.Chdir(t.TempDir())
	ctx := t.Context()
	l := lab.Start(ctx)
	defer l.Close()
	a := New(l, "")
	a.sessions["editor"] = time.Now().Add(time.Minute)
	const secret = "private transcript 42"
	a.Transcribe = func(ctx context.Context, lang string, pcm []byte) (string, error) { return secret, nil }
	srv := httptest.NewServer(a)
	defer srv.Close()
	a.origin = srv.URL
	l.Send("viewer", l.Command("living", "search", ""))
	_, key := l.ScanFor("viewer", "editor", l.ShowCode("living"))
	c, _, err := websocket.Dial(ctx, "ws"+strings.TrimPrefix(srv.URL, "http")+"/speech", &websocket.DialOptions{HTTPHeader: http.Header{"Origin": {srv.URL}, "Cookie": {"operator=editor"}}})
	if err != nil {
		t.Fatal(err)
	}
	defer c.CloseNow()
	if wsjson.Write(ctx, c, map[string]string{"room": "living", "key": key, "lang": "en"}) != nil {
		t.Fatal("setup")
	}
	var reply map[string]string
	if wsjson.Read(ctx, c, &reply) != nil || reply["status"] != "ready" {
		t.Fatal("admission")
	}
	for range 20 {
		if c.Write(ctx, websocket.MessageBinary, []byte(strings.Repeat("pcm!", 160))) != nil {
			t.Fatal("capture")
		}
	}
	c.Write(ctx, websocket.MessageText, []byte("finish"))
	if wsjson.Read(ctx, c, &reply) != nil || reply["text"] != secret {
		t.Fatal("private response")
	}
	b, _ := json.Marshal(l.State("living"))
	for _, v := range []string{secret, "pcm!", key} {
		if strings.Contains(l.Diagnostics()+string(b), v) {
			t.Fatal("private data in diagnostics or state")
		}
	}
	if l.VisibleText("living") != "" {
		t.Fatal("auto-commit")
	}
	if files, err := os.ReadDir("."); err != nil || len(files) != 0 {
		t.Fatal("persistence")
	}
}
