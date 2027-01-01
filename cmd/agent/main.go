// Command agent runs an isolated simulator. Credentials arrive via stdin only.
package main

import (
	"context"
	"github.com/liesstv/sofahelm/internal/agent"
	"os"
)

func main() {
	if agent.Child(context.Background(), os.Stdin) != nil {
		os.Exit(1)
	}
}
