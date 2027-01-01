package lab

import (
	"context"
	"errors"
	"github.com/liesstv/sofahelm/internal/seat"
	"os"
	"strconv"
	"testing"
	"time"
)

// Only the isolated compositor job supplies both process IDs and the explicit
// opt-in. Ordinary development tests never interact with a desktop.
func TestHeadlessRoundTrip(t *testing.T) {
	if os.Getenv("SOFAHELM_HEADLESS_FIXTURE") != "yes" {
		t.Skip("isolated Sway fixture required")
	}
	pid := func(key string) int {
		n, err := strconv.Atoi(os.Getenv(key))
		if err != nil || n <= 0 {
			t.Fatal("missing fixture PID")
		}
		return n
	}
	home := seat.Target{PID: pid("HOME_PID"), AppID: "sofahelm-home", Output: "HEADLESS-1"}
	player := seat.Target{PID: pid("PLAYER_PID"), AppID: "sofahelm-player", Output: "HEADLESS-1"}
	l := StartUnpaired(t.Context())
	defer l.Close()
	activate := func(app string) error {
		ctx, cancel := context.WithTimeout(t.Context(), 1500*time.Millisecond)
		defer cancel()
		switch app {
		case "home":
			return seat.Confirm(ctx, home, true)
		case "photos":
			return seat.Confirm(ctx, player, true)
		default:
			return errors.New("unsupported fixture application")
		}
	}
	if err := activate("home"); err != nil {
		t.Fatal(err)
	}
	l.rooms["living"].tv.SetPresenter(activate)
	if err := l.Connect("living"); err != nil {
		t.Fatal(err)
	}
	for _, op := range []string{"photos", "home"} {
		result := l.Send("viewer", l.Command("living", op, ""))
		if result != "applied" || l.State("living").App != op {
			t.Fatal(op, result)
		}
	}
	if err := seat.Confirm(t.Context(), home, false); err != nil {
		t.Fatal(err)
	}
	if l.Send("viewer", l.Command("living", "search", "")) == "applied" {
		t.Fatal("confirmed missing client")
	}
}
