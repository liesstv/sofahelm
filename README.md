# SofaHelm

A local-first TV launcher and multi-room remote for Linux. Design stage. No installable release yet.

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
