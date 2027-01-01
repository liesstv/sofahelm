// Command seat is a local compositor test harness. No daemon or shell access.
package main

import (
	"context"
	"flag"
	"fmt"
	"github.com/liesstv/sofahelm/internal/seat"
	"os"
)

func main() {
	output := flag.String("output", "", "required Sway output name")
	pid := flag.Int("pid", 0, "PID of the registered test client")
	check := flag.Bool("check", false, "only verify the current state")
	flag.Parse()
	if os.Getenv("SWAYSOCK") == "" || *output == "" || *pid <= 0 || flag.NArg() != 1 || (flag.Arg(0) != "home" && flag.Arg(0) != "player") {
		fmt.Fprintln(os.Stderr, "usage inside test session: seat -output NAME -pid PID [-check] home|player")
		os.Exit(2)
	}
	target := seat.Target{Output: *output, AppID: "sofahelm-" + flag.Arg(0), PID: *pid}
	if err := seat.Confirm(context.Background(), target, !*check); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
	fmt.Println("Confirmed visible fullscreen focus:", flag.Arg(0))
}
