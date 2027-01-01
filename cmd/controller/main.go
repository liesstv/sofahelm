// Command controller hosts only the disposable browser lab.
package main

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"github.com/liesstv/sofahelm/internal/agent"
	"github.com/liesstv/sofahelm/internal/api"
	"github.com/liesstv/sofahelm/internal/lab"
	"github.com/liesstv/sofahelm/internal/remote"
	"net"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"strings"
	"syscall"
	"time"
)

func main() {
	if len(os.Args) == 2 && os.Args[1] == "--sim-agent" {
		if agent.Child(context.Background(), os.Stdin) != nil {
			os.Exit(1)
		}
		return
	}
	ln, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		panic(err)
	}
	origin := "http://" + ln.Addr().String()
	root, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	l := lab.StartUnpaired(root)
	defer l.Close()
	self, err := os.Executable()
	if err != nil {
		panic(err)
	}
	l.UseProcesses(self, "--sim-agent")
	app := remote.New(l, origin)
	if path := os.Getenv("SOFAHELM_GRANTS"); path != "" {
		automation, err := api.Load(l, path)
		if err != nil {
			fmt.Fprintln(os.Stderr, "Cannot load private automation grants")
			os.Exit(1)
		}
		if os.Getenv("SOFAHELM_MCP") == "1" {
			automation.EnableMCP()
		}
		app.Automation = automation
	}
	if model := os.Getenv("SOFAHELM_MODEL"); model != "" {
		python := os.Getenv("SOFAHELM_PYTHON")
		if python == "" {
			python = "python3"
		}
		script := os.Getenv("SOFAHELM_WORKER")
		if script == "" {
			script = "workers/whisper.py"
		}
		for _, path := range []string{model, script} {
			if info, err := os.Stat(path); err != nil || !info.Mode().IsRegular() {
				panic("missing speech resource")
			}
		}
		app.Transcribe = func(ctx context.Context, lang string, pcm []byte) (string, error) {
			cmd := exec.CommandContext(ctx, python, "-I", script, model, lang)
			cmd.Stdin = bytes.NewReader(pcm)
			data, err := cmd.Output()
			return strings.TrimSpace(string(data)), err
		}
	}
	fmt.Println("Open", origin)
	fmt.Println("Temporary login", app.Password)
	fmt.Println("Living room", app.Codes["living"])
	fmt.Println("Bedroom", app.Codes["bedroom"])
	fmt.Println("Local simulation only. Codes expire in five minutes. Keep these credentials private.")
	server := http.Server{Handler: app, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 10 * time.Second, IdleTimeout: time.Minute}
	server.BaseContext = func(net.Listener) context.Context { return root }
	go func() {
		<-root.Done()
		_ = server.Close()
	}()
	if err := server.Serve(ln); err != nil && !errors.Is(err, http.ErrServerClosed) {
		panic(err)
	}
}
