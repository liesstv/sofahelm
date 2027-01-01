// Command controller hosts only the disposable browser lab.
package main

import (
	"context"
	"fmt"
	"github.com/liesstv/sofahelm/internal/lab"
	"github.com/liesstv/sofahelm/internal/remote"
	"net"
	"net/http"
	"time"
)

func main() {
	ln, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		panic(err)
	}
	origin := "http://" + ln.Addr().String()
	l := lab.StartUnpaired(context.Background())
	defer l.Close()
	app := remote.New(l, origin)
	fmt.Println("Open", origin)
	fmt.Println("Temporary login", app.Password)
	fmt.Println("Living room", app.Codes["living"])
	fmt.Println("Bedroom", app.Codes["bedroom"])
	fmt.Println("Local simulation only. Codes expire in five minutes. Keep these credentials private.")
	server := http.Server{Handler: app, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 10 * time.Second, IdleTimeout: time.Minute}
	if err := server.Serve(ln); err != nil {
		panic(err)
	}
}
