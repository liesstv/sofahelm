package remote

import (
	"context"
	"github.com/coder/websocket"
	"github.com/coder/websocket/wsjson"
	"net/http"
	"time"
	"unicode/utf8"
)

type Recognizer func(context.Context, string, []byte) (string, error)

func (s *Server) speech(w http.ResponseWriter, r *http.Request) {
	id := sessionID(r)
	s.mu.Lock()
	allowed := s.clock().Before(s.sessions[id])
	s.mu.Unlock()
	if !allowed || r.Header.Get("Origin") != s.origin {
		w.WriteHeader(403)
		return
	}
	c, err := websocket.Accept(w, r, nil)
	if err != nil {
		return
	}
	defer c.CloseNow()
	c.SetReadLimit(2048)
	ctx, cancel := context.WithTimeout(r.Context(), 45*time.Second)
	defer cancel()
	reply := func(status, text string) error {
		return wsjson.Write(ctx, c, map[string]string{"status": status, "text": text})
	}
	var meta struct{ Room, Key, Lang string }
	hello, stop := context.WithTimeout(ctx, 3*time.Second)
	err = wsjson.Read(hello, c, &meta)
	stop()
	if err != nil {
		return
	}
	current := func() bool {
		s.mu.Lock()
		alive := s.clock().Before(s.sessions[id])
		s.mu.Unlock()
		return alive && s.lab.Editing(meta.Room, id, meta.Key)
	}
	if (meta.Lang != "en" && meta.Lang != "es") || !current() {
		reply("invalid", "")
		return
	}
	if s.Transcribe == nil {
		reply("unavailable", "")
		return
	}
	select {
	case s.processor <- struct{}{}:
		defer func() { <-s.processor }()
	default:
		reply("busy", "")
		return
	}
	if reply("ready", "") != nil {
		return
	}
	// Independent lease checks also cancel a blocked worker after Home or logout.
	go func() {
		t := time.NewTicker(120 * time.Millisecond)
		defer t.Stop()
		for {
			select {
			case <-ctx.Done():
				return
			case <-t.C:
				if !current() {
					cancel()
					return
				}
			}
		}
	}()
	capture, end := context.WithTimeout(ctx, 25*time.Second)
	defer end()
	pcm := make([]byte, 0, 640000)
	defer func() { clear(pcm) }()
	for {
		typ, frame, err := c.Read(capture)
		if err != nil {
			return
		}
		if typ == websocket.MessageText && string(frame) == "finish" {
			break
		}
		if typ != websocket.MessageBinary || len(frame) != 640 || len(pcm)+len(frame) > cap(pcm) {
			return
		}
		pcm = append(pcm, frame...)
	}
	end()
	if len(pcm) < 8000 || !current() {
		reply("invalid", "")
		return
	}
	// A close from the browser cancels inference without waiting for a result.
	live := c.CloseRead(ctx)
	worker, done := context.WithTimeout(live, 18*time.Second)
	defer done()
	text, err := s.Transcribe(worker, meta.Lang, pcm)
	if err != nil || text == "" || len(text) > 4096 || !utf8.ValidString(text) {
		reply("failed", "")
		return
	}
	if worker.Err() == nil && current() {
		reply("final", text)
	}
}
