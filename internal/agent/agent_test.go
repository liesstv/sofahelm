package agent

import (
	"testing"
	"time"
)

func TestBackoff(t *testing.T) {
	for i := range 100 {
		cap := min(30*time.Second, time.Second<<min(i, 5))
		if d := Backoff(i); d < 0 || d > cap {
			t.Fatal("outside jitter window")
		}
	}
}
