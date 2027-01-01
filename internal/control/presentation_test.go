package control

import (
	"errors"
	"testing"
	"time"
)

func TestPresentationBoundary(t *testing.T) {
	tv := NewTV("living", "a")
	tv.Bind(1)
	calls := 0
	tv.SetPresenter(func(app string) error { calls++; return errors.New("missing surface") })
	cmd := Command{ID: "x", Room: "living", Device: "a", Op: "photos", Generation: 1, Expires: time.Now().Add(time.Second).UnixMilli()}
	if tv.Apply(cmd).Status == "applied" || tv.Snapshot().App != "home" || tv.Snapshot().Revision != 0 {
		t.Fatal("unverified change")
	}
	cmd.Expires = 0
	if tv.Apply(cmd).Status != "expired" || calls != 1 {
		t.Fatal("invalid command reached presenter")
	}
}
