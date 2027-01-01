# Handoff

Feature 001 now has a two-room simulation and [local browser remote](../README.md#try-the-browser-remote). The controller, TLS proxy and outbound agents run in one process. Console pairing gates agent connection. The browser renders QR challenges, sends text and receives state invalidations. The automated browser test uses a desktop and phone-sized context. No physical hardware has been tested.

Next separate production controller routing from the test harness. Add real enrollment, trusted HTTPS, scoped identities, bounded queues, heartbeat and recovery. Preserve generation checks, explicit Send and the display-only field boundary. Test actual phone scanning only after authorized network setup. Add synthetic speech before real audio, then repeat privacy tests across all adapters. Hardware validation and deployment are separate steps. Never publish private inventory.
