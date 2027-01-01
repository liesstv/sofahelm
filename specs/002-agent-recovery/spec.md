# Feature 002 · Recover an independent room agent

## Priorities
1. A viewer can continue in one room if the other agent loses its connection.
2. A returning device restores its observed application without replaying old inputs.
3. A disconnected editor loses its ability to send immediately.

## Requirements
- R1 Authenticate a separate process over outbound WSS, bound to one room, device and protocol major. Never transmit credentials via command line, URL or logs.
- R2 On missing pong or transport loss, publish unavailable, invalidate edits and refuse input. An uncertain command is never retried.
- R3 Reconnect after full-jitter exponential delays bounded by 30 seconds. Accept only a fresh snapshot. Fence old connection generations and prevent duplicate active agents.
- R4 Cancel cleanly when the lab ends. Recovery must not expose a listener on the agent.

## Success criteria
Force loss during a search, verify old edits fail and another room remains responsive. Interrupt the worker process, verify supervised restart, then shut down with no surviving child. Check wrong credentials, wrong device, stale commands, missing pong and duplicate connections. Do not infer HDMI or OS-session readiness from these tests.
