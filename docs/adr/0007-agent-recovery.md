# 0007 · Keep room state in a supervised agent process

Status — Proposed for local validation

## Context
In-process simulations cannot demonstrate network interruption or process failure isolation. Controller and agent must agree on which connection owns each acknowledgment.

## Decision
Use the same outbound WSS protocol for embedded and child agents. Each connection receives a fresh server-assigned generation. Keep one outstanding command per room, match replies by ID and discard uncertain input after failure. A new process starts at Home. A surviving agent reconnects with its own foreground state. Lab credentials and the ephemeral TLS certificate cross a private pipe. The parent supervises one child per paired room.

## Alternatives and limits
An embedded fake alone cannot test process loss. An inbound laptop server would need another firewall opening. Parent supervision is specific to the lab. For physical use, the graphical session must supervise the agent independently of controller lifetime. Replace temporary credentials with scoped persistent enrollment before a network deployment.

## Review
Verify duplicate connection refusal, bounded recovery delays, missed-pong detection, stale lease rejection and shutdown. Revisit after physical session tests.
