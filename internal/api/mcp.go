package api

import (
	"context"
	"errors"
	"github.com/modelcontextprotocol/go-sdk/mcp"
	"net/http"
)

type selection struct {
	Room string `json:"room" jsonschema:"Exact permitted room from list_rooms"`
}
type effect struct {
	Room       string `json:"room" jsonschema:"Exact room from get_state"`
	Epoch      string `json:"epoch" jsonschema:"Controller epoch from get_state"`
	Generation uint64 `json:"generation" jsonschema:"Connection generation from get_state"`
	Revision   uint64 `json:"revision" jsonschema:"Observed revision from get_state"`
	ID         string `json:"requestId" jsonschema:"Unique action ID of 1 to 80 letters numbers hyphens or underscores. Reuse only for an identical retry."`
}
type inventory struct {
	Rooms []observation `json:"rooms"`
}

var unavailable = errors.New("room not available to this client")

func (a *API) lookup(p *principal, name string) (observation, error) {
	for _, d := range a.observations(p) {
		if d.Room == name {
			return d, nil
		}
	}
	return observation{}, unavailable
}

// EnableMCP configures the opt-in endpoint before serving any requests.
func (a *API) EnableMCP() {
	for _, p := range a.clients {
		server := mcp.NewServer(&mcp.Implementation{Name: "sofahelm-lab", Version: "0.1.0"}, nil)
		mcp.AddTool(server, &mcp.Tool{Name: "list_rooms", Description: "List permitted paired TV simulations with their last observed state."},
			func(context.Context, *mcp.CallToolRequest, struct{}) (*mcp.CallToolResult, inventory, error) {
				return nil, inventory{a.observations(p)}, nil
			})
		mcp.AddTool(server, &mcp.Tool{Name: "get_state", Description: "Read a permitted room. Offline state is historical."},
			func(_ context.Context, _ *mcp.CallToolRequest, in selection) (*mcp.CallToolResult, observation, error) {
				d, err := a.lookup(p, in.Room)
				return nil, d, err
			})
		if p.grant.Permission == "control" {
			for name, op := range map[string]string{"home": "home", "open_photos": "photos", "open_search": "search"} {
				mcp.AddTool(server, &mcp.Tool{Name: name, Description: "Switch the specified simulated TV to " + op + " using its observed context."},
					func(ctx context.Context, _ *mcp.CallToolRequest, in effect) (*mcp.CallToolResult, Receipt, error) {
						d, err := a.lookup(p, in.Room)
						if err != nil {
							return nil, Receipt{}, err
						}
						if !keyPattern.MatchString(in.ID) {
							return nil, Receipt{}, errors.New("invalid request ID")
						}
						e, code := a.issue(p, d, "mcp."+in.ID, Input{Epoch: in.Epoch, Room: in.Room, Generation: in.Generation, Revision: in.Revision, Assignment: 1, Op: op})
						if code != 0 {
							return nil, Receipt{}, errors.New("request refused. Check context and request ID")
						}
						select {
						case <-ctx.Done():
							return nil, Receipt{}, ctx.Err()
						case <-e.done:
						}
						if e.code != 200 {
							return nil, Receipt{}, errors.New(e.receipt.Status)
						}
						result := e.receipt
						result.ID = in.ID
						return nil, result, nil
					})
			}
		}
		p.tools = mcp.NewStreamableHTTPHandler(func(*http.Request) *mcp.Server { return server }, &mcp.StreamableHTTPOptions{Stateless: true, JSONResponse: true})
	}
}
