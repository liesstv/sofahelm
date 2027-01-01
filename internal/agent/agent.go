// Package agent runs an outbound-only simulated seat over the v1 transport.
package agent

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"io"
	"math/rand/v2"
	"net/http"
	"net/url"
	"time"

	"github.com/coder/websocket"
	"github.com/coder/websocket/wsjson"
	"github.com/liesstv/sofahelm/internal/control"
)

const Version = 1

type Config struct {
	Endpoint, Room, Device, Token string
	Certificate                   []byte
	Version                       int
}
type Hello struct {
	Version int
	State   control.State
}
type Ready struct {
	Version    int
	Generation uint64
}
type Reply struct {
	ID     string
	Result control.Result
}

func Backoff(attempt int) time.Duration {
	limit := min(30*time.Second, time.Second<<min(attempt, 5))
	return rand.N(limit)
}

func Open(parent context.Context, cfg Config, tv *control.TV) (*websocket.Conn, error) {
	ctx, cancel := context.WithTimeout(parent, 4*time.Second)
	defer cancel()
	u, err := url.Parse(cfg.Endpoint)
	if err != nil || u.Scheme != "wss" || u.Hostname() != "127.0.0.1" || u.User != nil || u.RawQuery != "" || u.Fragment != "" || u.Path != "" || cfg.Token == "" {
		return nil, errors.New("invalid lab endpoint")
	}
	cert, err := x509.ParseCertificate(cfg.Certificate)
	if err != nil {
		return nil, err
	}
	roots := x509.NewCertPool()
	roots.AddCert(cert)
	client := &http.Client{Transport: &http.Transport{TLSClientConfig: &tls.Config{RootCAs: roots, MinVersion: tls.VersionTLS13}}, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	c, _, err := websocket.Dial(ctx, cfg.Endpoint+"/ws/v1/agent/"+url.PathEscape(cfg.Room), &websocket.DialOptions{
		HTTPClient: client, HTTPHeader: http.Header{"Authorization": {"Bearer " + cfg.Token}}})
	if err != nil {
		return nil, err
	}
	c.SetReadLimit(32768)
	var ready Ready
	if wsjson.Write(ctx, c, Hello{cfg.Version, tv.Snapshot()}) != nil || wsjson.Read(ctx, c, &ready) != nil || ready.Version != Version || ready.Generation == 0 {
		c.CloseNow()
		return nil, errors.New("agent handshake refused")
	}
	tv.Bind(ready.Generation)
	return c, nil
}
func serve(ctx context.Context, c *websocket.Conn, tv *control.TV) {
	defer c.CloseNow()
	for {
		var cmd control.Command
		if wsjson.Read(ctx, c, &cmd) != nil {
			return
		}
		result := tv.Apply(cmd)
		if wsjson.Write(ctx, c, Reply{cmd.ID, result}) != nil {
			return
		}
	}
}
func Run(ctx context.Context, cfg Config, tv *control.TV) {
	attempt := 0
	for ctx.Err() == nil {
		start := time.Now()
		if conn, err := Open(ctx, cfg, tv); err == nil {
			serve(ctx, conn, tv)
		}
		if time.Since(start) >= time.Minute {
			attempt = 0
		}
		select {
		case <-ctx.Done():
			return
		case <-time.After(Backoff(attempt)):
		}
		attempt = min(attempt+1, 5)
	}
}

// Child reads one bootstrap object. The pipe stays open for parent liveness.
func Child(parent context.Context, r io.Reader) error {
	var cfg Config
	decoder := json.NewDecoder(io.LimitReader(r, 16384))
	if err := decoder.Decode(&cfg); err != nil {
		return err
	}
	ctx, cancel := context.WithCancel(parent)
	defer cancel()
	go func() { var extra any; _ = decoder.Decode(&extra); cancel() }()
	Run(ctx, cfg, control.NewTV(cfg.Room, cfg.Device))
	return nil
}
