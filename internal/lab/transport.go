package lab

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"math/big"
	"net"
	"net/http"
	"net/http/httptest"
	"os/exec"
	"strings"
	"time"

	"github.com/coder/websocket"
	"github.com/coder/websocket/wsjson"
	"github.com/liesstv/sofahelm/internal/agent"
	"github.com/liesstv/sofahelm/internal/control"
)

// Generate a unique identity for each run instead of sharing the public
// httptest fixture key across independently launched agents.
func testProxy(h http.Handler) *httptest.Server {
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		panic(err)
	}
	cert := &x509.Certificate{SerialNumber: big.NewInt(1), NotBefore: time.Now().Add(-time.Minute), NotAfter: time.Now().Add(24 * time.Hour), IPAddresses: []net.IP{net.IPv4(127, 0, 0, 1)}, KeyUsage: x509.KeyUsageDigitalSignature, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}}
	der, err := x509.CreateCertificate(rand.Reader, cert, cert, pub, priv)
	if err != nil {
		panic(err)
	}
	server := httptest.NewUnstartedServer(h)
	server.TLS = &tls.Config{Certificates: []tls.Certificate{{Certificate: [][]byte{der}, PrivateKey: priv}}, MinVersion: tls.VersionTLS13}
	server.StartTLS()
	return server
}

func (l *Lab) config(name string) agent.Config {
	s := l.rooms[name]
	return agent.Config{Version: agent.Version, Room: name, Device: s.device, Token: s.secret, Endpoint: "wss" + strings.TrimPrefix(l.proxy.URL, "https"), Certificate: l.proxy.Certificate().Raw}
}
func (l *Lab) accept(w http.ResponseWriter, r *http.Request) {
	name := r.PathValue("room")
	s := l.rooms[name]
	if s == nil || r.Header.Get("Authorization") != "Bearer "+s.secret || r.Header.Get("Origin") != "" {
		w.WriteHeader(403)
		return
	}
	conn, err := websocket.Accept(w, r, nil)
	if err != nil {
		return
	}
	defer conn.CloseNow()
	conn.SetReadLimit(4096)
	ctx, cancel := context.WithTimeout(l.ctx, 3*time.Second)
	defer cancel()
	var hello agent.Hello
	if wsjson.Read(ctx, conn, &hello) != nil {
		return
	}
	snapshot := hello.State
	if hello.Version != agent.Version || snapshot.Device != s.device || snapshot.Room != name || !valid(snapshot) {
		return
	}
	s.mu.Lock()
	if s.conn != nil || l.ctx.Err() != nil {
		s.mu.Unlock()
		return
	}
	snapshot.Generation = s.state.Generation + 1
	if wsjson.Write(ctx, conn, agent.Ready{Version: agent.Version, Generation: snapshot.Generation}) != nil {
		s.mu.Unlock()
		return
	}
	responses := make(chan agent.Reply, 1)
	s.conn = conn
	s.state = snapshot
	s.responses = responses
	s.text = ""
	s.mu.Unlock()
	l.signal()
	defer func() {
		close(responses)
		s.mu.Lock()
		if s.conn == conn {
			s.detach()
			l.signal()
		}
		s.mu.Unlock()
	}()
	watch, stop := context.WithCancel(l.ctx)
	defer stop()
	go l.heartbeat(watch, conn)
	for {
		var response agent.Reply
		if wsjson.Read(watch, conn, &response) != nil {
			return
		}
		select {
		case responses <- response:
		default:
			return
		}
	}
}
func valid(st control.State) bool {
	return st.Focus >= 0 && st.Focus <= 1 && (st.App == "home" || st.App == "photos" || st.App == "search")
}
func (l *Lab) heartbeat(ctx context.Context, c *websocket.Conn) {
	timer := time.NewTicker(l.interval)
	defer timer.Stop()
	for {
		select {
		case <-ctx.Done():
			return
		case <-timer.C:
			ping, end := context.WithTimeout(ctx, l.timeout)
			err := c.Ping(ping)
			end()
			if err != nil {
				c.CloseNow()
				return
			}
		}
	}
}
func (s *room) detach() {
	s.handoff.Cancel()
	s.text = ""
	if s.conn != nil {
		s.conn.CloseNow()
		s.conn = nil
	}
}
func (l *Lab) Online(name string) bool {
	s := l.rooms[name]
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.conn != nil
}
func (l *Lab) signal() {
	l.eventsMu.Lock()
	defer l.eventsMu.Unlock()
	close(l.change)
	l.change = make(chan struct{})
}
func (l *Lab) Changes() <-chan struct{} {
	l.eventsMu.Lock()
	defer l.eventsMu.Unlock()
	return l.change
}

// Interrupt only the transport. The live agent must reconnect by itself.
func (l *Lab) Interrupt(name string) {
	s := l.rooms[name]
	s.mu.Lock()
	defer s.mu.Unlock()
	s.detach()
	l.signal()
}

// UseProcesses selects a local executable before any pairing occurs.
func (l *Lab) UseProcesses(path string, args ...string) {
	l.executable = path
	l.args = args
}
func (l *Lab) Connect(name string) error {
	s := l.rooms[name]
	if s == nil {
		return errors.New("unknown room")
	}
	s.mu.Lock()
	if s.stop != nil {
		s.mu.Unlock()
		return errors.New("already paired")
	}
	ctx, stop := context.WithCancel(l.ctx)
	done := make(chan struct{})
	s.stop = stop
	s.done = done
	cfg := l.config(name)
	s.mu.Unlock()
	go func() {
		defer close(done)
		if l.executable == "" {
			agent.Run(ctx, cfg, s.tv)
			return
		}
		l.supervise(ctx, s, cfg)
	}()
	timer := time.NewTimer(5 * time.Second)
	defer timer.Stop()
	for {
		changed := l.Changes()
		if l.Online(name) {
			return nil
		}
		select {
		case <-changed:
		case <-ctx.Done():
			return ctx.Err()
		case <-timer.C:
			l.Disconnect(name)
			return errors.New("agent startup timeout")
		}
	}
}
func (l *Lab) supervise(ctx context.Context, s *room, cfg agent.Config) {
	for attempt := 0; ctx.Err() == nil; attempt = min(5, attempt+1) {
		cmd := exec.CommandContext(ctx, l.executable, l.args...)
		cmd.Env = []string{"LANG=C"}
		input, err := cmd.StdinPipe()
		if err != nil {
			return
		}
		if cmd.Start() == nil {
			s.mu.Lock()
			s.process = cmd.Process
			s.mu.Unlock()
			if json.NewEncoder(input).Encode(cfg) != nil {
				input.Close()
			}
			_ = cmd.Wait()
			s.mu.Lock()
			s.process = nil
			s.mu.Unlock()
		}
		input.Close()
		select {
		case <-ctx.Done():
			return
		case <-time.After(agent.Backoff(attempt)):
		}
	}
}
func (l *Lab) Disconnect(name string) {
	s := l.rooms[name]
	s.mu.Lock()
	stop, done := s.stop, s.done
	if stop != nil {
		stop()
	}
	s.detach()
	s.mu.Unlock()
	if done != nil {
		<-done
	}
	s.mu.Lock()
	s.stop = nil
	s.done = nil
	s.detach()
	s.mu.Unlock()
	l.signal()
}

// Ready reports controller lifecycle only. Seats and speech may fail independently.
func (l *Lab) Ready() bool { return l.ctx.Err() == nil }
