// Command simtv runs a disposable, synthetic two-room demonstration.
package main

import (
	"context"
	"fmt"
	"github.com/liesstv/sofahelm/internal/lab"
)

func main() {
	l := lab.Start(context.Background())
	defer l.Close()
	for _, op := range []string{"photos", "home", "search", "insert", "home"} {
		text := ""
		if op == "insert" {
			text = "La reina de las lágrimas"
		}
		var status string
		if op == "insert" {
			code := l.ShowCode("living")
			key := l.Scan("viewer", code)
			status = l.Submit("viewer", key, text)
		} else {
			status = l.Send("viewer", l.Command("living", op, text))
		}
		fmt.Printf("%s → %s | living %s | bedroom %s\n", op, status, l.State("living").App, l.State("bedroom").App)
		if status != "applied" || l.State("bedroom").App != "home" || l.VisibleText("living") != text {
			panic("unexpected state")
		}
	}
}
