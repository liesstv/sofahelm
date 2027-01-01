# SofaHelm

A local-first TV launcher and multi-room remote for Linux. Local simulation stage. No installable TV release yet.

[System design](docs/Design.md) · [Downloadable interactive wireframes](docs/Wireframes.html) · [Handoff](docs/HANDOFF.md)

## Spec-driven development

Initialized with [GitHub Spec Kit](https://github.com/github/spec-kit) v1.5.1 and Codex skills. Read the [constitution](.specify/memory/constitution.md) before proposing a feature. Work through specification, clarification, planning, tasks and analysis before implementation. Keep diagrams in Mermaid. Record significant decisions in numbered ADRs. After acceptance, supersede a decision with a linked record instead of rewriting history.

[First feature](specs/001-living-room/spec.md) · [Plan](specs/001-living-room/plan.md) · [Tasks](specs/001-living-room/tasks.md)

## Proposed architecture decisions

- [0001 · Keep control on the physical seat](docs/adr/0001-local-seat.md)
- [0002 · Route commands through one TLS origin](docs/adr/0002-transport.md)
- [0003 · Separate speech from navigation](docs/adr/0003-speech.md)
- [0004 · Fail silent on headphone loss](docs/adr/0004-quiet-audio.md)
- [0005 · Bind QR entry to one field](docs/adr/0005-scan-to-type.md)

## License

Original SofaHelm work © 2026 SofaHelm contributors, [AGPL-3.0-only](LICENSE). Preserve notices and provide corresponding source as required, including to remote users of modified network versions. Generated GitHub Spec Kit tooling and templates retain their [MIT license](LICENSE-SPEC-KIT).

## Run the two-room simulation

Requires Go 1.26 or later, Node.js for the preview check, and local loopback sockets. The race detector on Linux also needs a C compiler.

```sh
go run ./cmd/simtv
go test -race ./...
go vet ./...
node tests/preview.cjs
```

The demo creates a temporary TLS reverse proxy and controller on loopback. Two simulated agents authenticate with disposable credentials and open outbound WebSockets. The living room goes through Photos, Home, Search, a simulated QR claim and Unicode insertion, then Home. The bedroom stays idle. The process exits after checking observed state.

The app names represent simulated state. The demo uses fixed test roles, in-memory assignments and a local claim API. This command-line version has no QR image, phone login, camera, speech engine, media playback or HDMI output. Do not expose the lab to a network. The HTML wireframe runs separately.

## Try the browser remote

Run `go run ./cmd/controller` on a trusted development machine. Keep the terminal private. It prints a temporary loopback URL, login and two one-time pairing codes. Restarting creates a fresh lab.

1. Open the printed URL, sign in and pair Living room within five minutes. This browser session represents the simulated TV. Pair Bedroom separately using its own code.
2. Try Photos and Home. Choose Search, then **Type on phone**. The QR contains a one-use challenge valid for 90 seconds. The editor expires after two minutes.
3. Use **Open editor in a new tab** on the same computer. Enter a title and send. Watch it appear on the original simulated display. Return Home to erase the field. A phone camera cannot reach a desktop loopback address.
4. To check independent controls, open the original URL in a private browser profile and sign in. The second session can change apps and observe state. Only the pairing session can show the code and read the field. Restart the lab to reset pairing after the display session signs out or expires.

The browser shell uses HTTP on 127.0.0.1 with session cookies, JSON commands and event-stream invalidations. It is a single-operator test harness with fixed rooms, no persistence or real device registration. Agent traffic uses the separate TLS proxy. Never forward this port, use sensitive text or reuse the temporary credentials. Stop with Ctrl+C.

The optional browser test uses Python with Playwright, Pillow and zxing-cpp. Install the Playwright Chromium browser first. It decodes the rendered QR pixels, checks the local link and drives two isolated contexts.

```sh
go build -o /tmp/sofahelm-lab ./cmd/controller
python3 tests/browser.py /tmp/sofahelm-lab chromium
```
