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

The app names represent simulated state. The demo uses fixed test roles, in-memory assignments and a local claim API. It has no actual QR image, phone login, camera, speech engine, media playback or HDMI output. Do not expose the lab to a network. The HTML wireframe runs separately.
