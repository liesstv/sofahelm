package privacy_test

import (
	"encoding/json"
	"github.com/liesstv/sofahelm/internal/lab"
	"os"
	"strings"
	"testing"
)

func TestTextLifetime(t *testing.T) {
	dir := t.TempDir()
	t.Chdir(dir)
	l := lab.Start(t.Context())
	defer l.Close()
	const marker = "Sólo aquí 例-76"
	send := func(op, text, want string) {
		t.Helper()
		if got := l.Send("viewer", l.Command("living", op, text)); got != want {
			t.Fatal(op, got)
		}
	}
	send("insert", marker, "invalid")
	send("search", "", "applied")
	stale := l.Command("living", "insert", marker)
	send("insert", marker, "applied")
	if l.VisibleText("living") != marker {
		t.Fatal("unicode")
	}
	b, _ := json.Marshal(l.State("living"))
	if strings.Contains(string(b), marker) {
		t.Fatal("private state")
	}
	send("home", "", "applied")
	send("search", "", "applied")
	if l.VisibleText("living") != "" || l.Send("viewer", stale) != "stale" {
		t.Fatal("reopen")
	}
	l.Disconnect("living")
	if strings.Contains(l.Diagnostics(), marker) {
		t.Fatal("diagnostics")
	}
	if f, e := os.ReadDir(dir); e != nil || len(f) > 0 {
		t.Fatal("disk")
	}
}
