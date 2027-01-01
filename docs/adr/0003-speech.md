# 0003 · Separate speech from navigation

Status — Proposed · 2026-12-31

## Context

Dictation must never block Pause or Home.

## Decision

Default phone speech to the local server and physical mic speech to the agent. Use separate cancellable worker processes.

## Alternatives

Cloud recognition compromises privacy. A central-only worker loses offline dictation.

## Consequences and review

Manage model memory per host. Revisit after bilingual benchmarks under playback load.

[Validation plan](../../specs/001-living-room/plan.md)
