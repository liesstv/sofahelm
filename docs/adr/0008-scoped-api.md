# 0008 · Explicit machine grants on the existing origin

Status — Proposed for loopback use

## Context
Scripts need to control a room without using a TV operator's session cookie. Stale requests and retries can otherwise apply input to a different screen.

## Decision
Enable the v1 API only when the operator supplies a private grants file. Accept bearer credentials in headers only, with fixed rooms, expiry and read or control permission. Refuse browser origins. Both adapters use the agent's semantic command reducer. Bound idempotency history to a five-minute window and cap it per grant. Require a client-observed generation and revision. The simulator's assignment revision is fixed at one because it cannot reassign an agent.

## Alternatives and consequences
A single shared password grants unnecessary access. A broker adds another identity and retry mechanism. File-based grants suit local development. They require restart to revoke, so production must use managed revocation. A random controller epoch already fences stale requests after restart. Stored test grant files belong outside source control. Never forward this loopback service or reuse a lab key.
