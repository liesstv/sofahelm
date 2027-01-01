# Handoff

Feature 001 has a local Go simulation. See [run instructions](../README.md#run-the-two-room-simulation) and [task status](../specs/001-living-room/tasks.md). The simulated controller, TLS proxy and outbound agents run in one process. Real hardware remains untested.

Next split production controller routing from the test harness. Add enrollment, room grants, bounded queues, heartbeat, recovery and an authenticated browser client. Bind QR issuance to local TV action, render the image locally and validate camera handoff. Preserve generation checks and explicit Send. Add synthetic speech before real audio, then repeat privacy tests across all adapters. Hardware validation and deployment are separate steps. Never publish private inventory.
