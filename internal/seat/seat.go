// Package seat verifies the local compositor. It has no network operations.
package seat

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os/exec"
	"time"
)

type Node struct {
	ID         int64  `json:"id"`
	Type       string `json:"type"`
	Name       string `json:"name"`
	AppID      string `json:"app_id"`
	PID        int    `json:"pid"`
	Focused    bool   `json:"focused"`
	Visible    bool   `json:"visible"`
	Fullscreen int    `json:"fullscreen_mode"`
	Nodes      []Node `json:"nodes"`
	Floating   []Node `json:"floating_nodes"`
}

func (n Node) Active() bool { return n.Focused && n.Visible && n.Fullscreen > 0 }

type Target struct {
	Output, AppID string
	PID           int
}

func find(tree Node, t Target) (Node, error) {
	var hit Node
	count := 0
	var walk func(Node, string)
	walk = func(n Node, output string) {
		if n.Type == "output" {
			output = n.Name
		}
		if (n.Type == "con" || n.Type == "floating_con") && n.ID > 0 && n.PID == t.PID && n.AppID == t.AppID && output == t.Output {
			hit = n
			count++
		}
		for _, child := range n.Nodes {
			walk(child, output)
		}
		for _, child := range n.Floating {
			walk(child, output)
		}
	}
	walk(tree, "")
	if t.Output == "" || t.PID <= 0 || t.AppID == "" || count != 1 {
		return Node{}, errors.New("expected exactly one managed window on the selected output")
	}
	return hit, nil
}

func inspect(ctx context.Context, t Target) (Node, error) {
	raw, err := exec.CommandContext(ctx, "swaymsg", "-r", "-t", "get_tree").Output()
	if err != nil {
		return Node{}, errors.New("cannot query Sway")
	}
	var root Node
	if err := json.Unmarshal(raw, &root); err != nil {
		return Node{}, errors.New("invalid Sway tree")
	}
	return find(root, t)
}

// Confirm uses compositor state, never window titles or process existence.
func Confirm(ctx context.Context, t Target, activate bool) error {
	ctx, cancel := context.WithTimeout(ctx, 2*time.Second)
	defer cancel()
	first, err := inspect(ctx, t)
	if err != nil {
		return err
	}
	if first.Active() {
		return nil
	}
	if !activate {
		return errors.New("managed window is not focused, visible and fullscreen")
	}
	command := fmt.Sprintf("[con_id=%d] focus, fullscreen enable", first.ID)
	data, err := exec.CommandContext(ctx, "swaymsg", "-r", "-t", "command", command).Output()
	var replies []struct {
		Success bool `json:"success"`
	}
	if err != nil || json.Unmarshal(data, &replies) != nil || len(replies) == 0 {
		return errors.New("Sway rejected activation")
	}
	for _, reply := range replies {
		if !reply.Success {
			return errors.New("activation failed")
		}
	}
	for {
		next, err := inspect(ctx, t)
		if err != nil {
			return err
		}
		if next.ID != first.ID {
			return errors.New("managed surface replaced")
		}
		if next.Active() {
			return nil
		}
		select {
		case <-ctx.Done():
			return errors.New("activation not confirmed")
		case <-time.After(25 * time.Millisecond):
		}
	}
}
