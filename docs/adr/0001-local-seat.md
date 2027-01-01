# 0001 · Keep control on the physical seat

Status — Proposed · 2026-12-31

## Context

Home must work when the server fails.

## Decision

Run a session-bound agent with a local launcher and compositor IPC. Start with Sway.

## Alternatives

A remote desktop targets the wrong display. A single-app kiosk limits app switching.

## Consequences and review

Linux session integration requires hardware tests. Revisit if Home fails under fullscreen or hotplug.

[Validation plan](../../specs/001-living-room/plan.md)
