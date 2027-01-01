package seat

import (
	"encoding/json"
	"testing"
)

func TestMatch(t *testing.T) {
	var root Node
	err := json.Unmarshal([]byte(`{"type":"root","nodes":[{"type":"output","name":"TV","nodes":[{"type":"workspace","floating_nodes":[{"id":21,"app_id":"sofahelm-home","type":"floating_con","pid":10,"focused":true,"visible":true,"fullscreen_mode":1},{"id":22,"name":"sofahelm-home","app_id":"browser","pid":11}]}]}]}`), &root)
	if err != nil {
		t.Fatal(err)
	}
	target := Target{"TV", "sofahelm-home", 10}
	hit, err := find(root, target)
	if err != nil || hit.ID != 21 || !hit.Active() {
		t.Fatal("missed floating window")
	}
	for _, bad := range []Target{{"TV", "sofahelm-home", 11}, {"other", "sofahelm-home", 10}, {"TV", "browser", 10}, {"TV", "sofahelm-home", 0}} {
		if _, err := find(root, bad); err == nil {
			t.Fatal("unsafe match", bad)
		}
	}
	root.Nodes = append(root.Nodes, root.Nodes...)
	if _, err := find(root, target); err == nil {
		t.Fatal("ambiguous")
	}
}
func TestReadback(t *testing.T) {
	for _, n := range []Node{{Focused: true, Visible: true}, {Visible: true, Fullscreen: 1}, {Focused: true, Fullscreen: 1}} {
		if n.Active() {
			t.Fatal("false confirmation")
		}
	}
}
