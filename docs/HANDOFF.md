# Handoff

Feature 001 runs locally. Read [setup](../README.md#try-the-browser-remote) and [task status](../specs/001-living-room/tasks.md). The disposable controller pairs two simulated agents over a test TLS proxy. Sign in, pair, open TV window, select a local image and use the original tab as a remote. Search uses an expiring QR editor. Optional whisper.cpp runs on this computer with a separate audio socket. Browser traffic is loopback only. Never expose the demo port.

Tested in headless Chromium with synthetic audio and a generated test image. Both language drafts reached the editor. Spanish recognition needed correction. Tested rapid Back, focus restore, cancelled permission, mic cleanup, private draft delivery and field changes. No real TV, microphone or phone validation.

Next separate production routing from the lab. Implement real enrollment and scoped identities behind trusted HTTPS, heartbeat and recovery, then device-local speech routing. Validate NPM and browser capture before enabling LAN access. Keep controller-independent Home and actual HDMI confirmation as separate physical release gates. No hardware or deployment changes are authorized in this milestone.

Local multi-photo rotation and offline Home were exercised under Chromium's offline emulation. Confirm on the physical compositor when hardware work is authorized. No automated wake or background photo activation.
