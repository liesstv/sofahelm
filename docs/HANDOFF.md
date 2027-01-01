# Handoff

Feature 001 runs locally. Read [setup](../README.md#try-the-browser-remote) and [task status](../specs/001-living-room/tasks.md). The disposable controller pairs two process-isolated simulated agents over a test TLS proxy. Sign in, pair, open TV window, select a local image and use the original tab as a remote. Search uses an expiring QR editor. Optional whisper.cpp runs on this computer with a separate audio socket. Browser traffic is loopback only. Never expose the demo port.

Tested in headless Chromium with synthetic audio and a generated test image. Both language drafts reached the editor. Spanish recognition needed correction. Tested rapid Back, focus restore, cancelled permission, mic cleanup, private draft delivery and field changes. No real TV, microphone or phone validation.

Next separate production routing from the lab. Implement real enrollment and scoped identities behind trusted HTTPS, heartbeat and recovery, then device-local speech routing. Validate NPM and browser capture before enabling LAN access. Keep controller-independent Home and actual HDMI confirmation as separate physical release gates. No hardware or deployment changes are authorized in this milestone.

Local multi-photo rotation and offline Home were exercised under Chromium's offline emulation. Confirm on the physical compositor when hardware work is authorized. No automated wake or background photo activation.

Feature 002 separates the simulated agents into supervised child processes in the browser lab. A controller-assigned connection generation fences stale results and edits. Race-tested process restart, unanswered heartbeat, identity mismatch, disconnect after apply, snapshot recovery and cross-room independence. The simulation still lacks persistent device identities, production routing, a native graphical session and physical validation. Browser pairing requires a new code after controller restart.

Feature 003 adds optional loopback REST under /api/v1. Read docs/automation.md for owner-only grants, private receipts and the example CLI. Browser tests now use a temporary living-only grant to close Search from the API and verify the editor is invalidated. Do not expose the lab. Production still requires managed grant rotation and TLS.

Streamable HTTP MCP is opt-in with the same scoped grants. Read clients see two observation tools, control clients also see Home, Search and Photos. The simulator exposes controller lifecycle checks and grant-filtered metrics. API and MCP integration tests verify browser synchronization. No household integration or public port exists.
