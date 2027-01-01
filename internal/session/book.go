// Package session keeps one pending handoff per TV. Callers supply the live
// field from the agent and check the actor's current room grant before commit.
package session

import (
	"crypto/rand"
	"sync"
	"time"
)

type Field struct {
	Room, Device         string
	Generation, Revision uint64
}
type Book struct {
	mu            sync.Mutex
	field         Field
	token, editor string
	until         time.Time
}

func (b *Book) Issue(f Field, now time.Time) string {
	b.mu.Lock()
	defer b.mu.Unlock()
	if f.Room == "" || f.Device == "" || f.Generation == 0 || f.Revision == 0 {
		return ""
	}
	b.field = f
	b.editor = ""
	b.token = rand.Text()
	b.until = now.Add(90 * time.Second)
	return b.token
}
func (b *Book) Claim(token, actor string, allowed bool, f Field, now time.Time) string {
	b.mu.Lock()
	defer b.mu.Unlock()
	if !allowed || actor == "" || b.editor != "" || token == "" || token != b.token || b.field != f || !now.Before(b.until) {
		return ""
	}
	b.editor = actor
	b.token = rand.Text()
	b.until = now.Add(2 * time.Minute)
	return b.token
}
func (b *Book) Commit(lease, actor string, f Field, now time.Time) bool {
	b.mu.Lock()
	defer b.mu.Unlock()
	if actor == "" || actor != b.editor || lease == "" || lease != b.token || f != b.field || !now.Before(b.until) {
		return false
	}
	b.token = ""
	b.editor = ""
	return true
}
func (b *Book) Cancel() {
	b.mu.Lock()
	defer b.mu.Unlock()
	b.token = ""
	b.editor = ""
}

// Active checks the current editor without consuming the one-shot grant.
func (b *Book) Active(key, actor string, f Field, now time.Time) bool {
	b.mu.Lock()
	defer b.mu.Unlock()
	return actor != "" && actor == b.editor && key != "" && key == b.token && b.field == f && now.Before(b.until)
}
