# 0009 · Expose a narrow tool set over Streamable HTTP

Status — Proposed for the loopback simulator

## Context
Automation clients need device state and intentional actions without unrestricted input or separate business rules.

## Decision
Use the official Go SDK in stateless mode behind the same bearer checks. Enable separately from REST. Construct one tool catalog per grant. Offer observation tools to readers. Control tools require an observed room, controller epoch, generation, revision and explicit request ID. Reuse the REST dispatch and receipt store with a distinct ID namespace. Bound the internal execution window from arrival. The client never specifies a shell command, file, text or URL.

## Alternatives and review
Generating every tool from OpenAPI would expose operations without reviewing their effects. An independent daemon would add a new ingress route and inconsistent state. Verify binding, tool list and retries using a real client. Replace file-based grants with audience-scoped OAuth before network deployment. Do not connect the simulator to a cloud agent by default.
