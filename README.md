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
- [0017 · Configure media sources by type and capability](docs/adr/0017-media-sources.md)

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

## TV window and local dictation

Pair a simulated TV and choose **Open TV window**. Use Left, Right and Enter on the launcher, or the remote in the first tab. Home, Escape and Backspace return to the launcher. Choose a local JPEG, PNG or WebP in the TV window before opening Photos. The browser holds an object URL only. Exit with Home. The graphic shown without a selected file is illustrative.

For optional offline speech, install the worker into a dedicated Python 3.13 environment. Obtain the multilingual [Whisper base weights](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-base.bin) in advance, respecting their license. From the repository root on Linux, with the file saved under the ignored private directory, run

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r workers/requirements.txt
echo '60ed5bc3dd14eea856493d334349b405782ddcaf0028d4b5df4088345fba2efe  private/ggml-base.bin' | sha256sum --check
export SOFAHELM_PYTHON="$PWD/.venv/bin/python"
export SOFAHELM_MODEL="$PWD/private/ggml-base.bin"
export SOFAHELM_WORKER="$PWD/workers/whisper.py"
go run ./cmd/controller
```

Use Search → Type on phone → Open editor in a new tab. Select English or Spanish. Tap Start dictation and Stop, or hold the talk button. Discard cancels. Check the draft before Send. The server admits one active utterance and stops capture after about 20 seconds. Closing the editor, leaving the page or changing the TV field interrupts recognition. Only the local demo controller runs inference here. See [the speech decision](docs/adr/0006-voice-lab.md).

The optional browser speech test requires a local model, Playwright Chromium, and a non-sensitive synthetic speech WAV. It uses Chromium's fake microphone. The first few seconds should contain speech.

```sh
go build -o /tmp/sofahelm-lab ./cmd/controller
python3 tests/e2e/speech/browser.py /tmp/sofahelm-lab en /path/to/synthetic-en.wav
python3 tests/e2e/speech/browser.py /tmp/sofahelm-lab es /path/to/synthetic-es.wav
```

A passing test establishes draft delivery, cancellation, track shutdown and corrected text insertion. It does not certify accuracy. With synthetic English and Spanish fixtures on the development host, Whisper base recognized a short English phrase but misheard the Spanish show title. Quantized Small improved the title without getting it fully correct. Do not generalize from these two samples.

### Local slideshow

In the TV window, choose one or more local files. Open Photos to advance every ten seconds. Left and Right browse the selection, and Space toggles pause. When the browser is offline, pressing Home hides the picture locally. Reconnection leaves it hidden until you explicitly return the remote to Home. This safeguard applies to the loaded browser simulation only. It does not power the panel or recover a stopped graphical session.

## Agent recovery

The browser lab starts one isolated child process per paired TV. A private pipe carries the temporary room credential and the per-run TLS certificate. The child opens only an outbound WSS connection. The agent owns the simulated application and focus. The browser still renders the picture. No native compositor is controlled yet.

The test proxy sends through the controller, which pings every 25 seconds and gives each agent 10 seconds to reply. Lost transport invalidates text leases and makes state unavailable. Reconnect uses exponential backoff with jitter capped at 30 seconds. Each successful handshake advances the connection generation. The agent reports its foreground app and clears old field text. If the process itself crashes, its replacement starts at Home. A lost acknowledgment reports unknown, never an automatic retry.

The CLI demo and most unit tests continue to use embedded agents. See [the recovery spec](specs/002-agent-recovery/spec.md) and [process decision](docs/adr/0007-agent-recovery.md). Run `go test -race ./internal/lab` to exercise process replacement, connection loss, duplicate connections, wrong identities, missed pongs and uncertain delivery.

## Local automation

The optional [room-scoped REST API](docs/automation.md) uses separate expiring machine grants and a versioned [OpenAPI contract](contracts/openapi.yaml). It is disabled by default. The example client can list paired devices and operate Photos, Search, Home and directional navigation without receiving private field text.

[Optional MCP and health checks](docs/automation.md#optional-mcp-client-access) are included in the same local binary. The MCP adapter uses the official Go SDK. Explicitly opt in to machine access. No existing client configuration is changed.

CI runs the browser integration suite on desktop Chromium and WebKit in disposable hosted environments with hash-locked Python dependencies. It uses synthetic photos, temporary grants, and no real speech or credentials. These tests do not establish physical phone or TV compatibility.

## Wayland validation

The [seat probe](specs/004-seat/spec.md) runs in CI on an isolated Sway headless output. Two native Wayland clients stand in for launcher and player. The test uses exact process, application and output identity. It switches fullscreen focus ten times, queries Sway after every transition, checks a controller request through the outbound agent and verifies Home after player exit. Missing surfaces cannot generate a successful acknowledgment.

This proves a compositor control mechanism only. The normal demo stays in browser simulation mode and never accesses a desktop session. The fixture does not establish HDMI visibility, DRM playback, physical remote mapping, audio routing or real kiosk startup.

## Hardware pilot

See the [Fedora GNOME Ansible deployment](deploy/README.md) for the experimental launcher with optional private phone pairing. It runs separately from the simulated controller.
