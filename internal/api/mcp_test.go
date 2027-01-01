package api

import (
	"context"
	"crypto/rand"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/liesstv/sofahelm/internal/lab"
	"github.com/modelcontextprotocol/go-sdk/mcp"
)

type bearer string

func (b bearer) RoundTrip(r *http.Request) (*http.Response, error) {
	copy := r.Clone(r.Context())
	copy.Header.Set("Authorization", "Bearer "+string(b))
	return http.DefaultTransport.RoundTrip(copy)
}
func TestMCP(t *testing.T) {
	ctx, cancel := context.WithTimeout(t.Context(), 10*time.Second)
	defer cancel()
	l := lab.Start(ctx)
	defer l.Close()
	read, control := rand.Text(), rand.Text()
	end := time.Now().Add(time.Minute)
	a, err := New(l, []Grant{{read, []string{"living"}, "read", end}, {control, []string{"living"}, "control", end}})
	if err != nil {
		t.Fatal(err)
	}
	a.EnableMCP()
	srv := httptest.NewServer(a)
	defer srv.Close()
	for _, token := range []string{read, control} {
		client := mcp.NewClient(&mcp.Implementation{Name: "test", Version: "1.0.0"}, nil)
		session, err := client.Connect(ctx, &mcp.StreamableClientTransport{Endpoint: srv.URL + "/mcp", HTTPClient: &http.Client{Transport: bearer(token)}, MaxRetries: -1, DisableStandaloneSSE: true}, nil)
		if err != nil {
			t.Fatal(err)
		}
		defer session.Close()
		tools, err := session.ListTools(ctx, nil)
		if err != nil {
			t.Fatal(err)
		}
		expected := 2
		if token == control {
			expected = 5
		}
		if len(tools.Tools) != expected {
			t.Fatal("unexpected tools", len(tools.Tools))
		}
		call := func(name string, in any) *mcp.CallToolResult {
			t.Helper()
			result, err := session.CallTool(ctx, &mcp.CallToolParams{Name: name, Arguments: in})
			if err != nil {
				t.Fatal(err)
			}
			return result
		}
		rooms := call("list_rooms", map[string]any{})
		raw, _ := json.Marshal(rooms)
		if rooms.IsError || strings.Contains(string(raw), "bedroom") || !strings.Contains(string(raw), "living") {
			t.Fatal("room leak")
		}
		if !call("get_state", map[string]string{"room": "bedroom"}).IsError {
			t.Fatal("cross-room read")
		}
		state := call("get_state", map[string]string{"room": "living"})
		if state.IsError {
			t.Fatal("state")
		}
		target := map[string]any{"room": "living", "epoch": a.epoch, "generation": 1, "revision": 0, "requestId": "same"}
		if token == read {
			result, err := session.CallTool(ctx, &mcp.CallToolParams{Name: "open_photos", Arguments: target})
			if err == nil && !result.IsError {
				t.Fatal("read grant mutated room")
			}
			continue
		}
		for range 2 {
			if call("open_photos", target).IsError {
				t.Fatal("valid request failed")
			}
		}
		if !call("home", target).IsError {
			t.Fatal("changed request ID accepted")
		}
		if l.State("living").Revision != 1 || l.State("living").App != "photos" || l.State("bedroom").Revision != 0 {
			t.Fatal("wrong effects")
		}
	}
}
