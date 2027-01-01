# 0004 · Fail silent on headphone loss

Status — Proposed · 2026-12-31

## Context

Audio fallback can disturb sleeping occupants.

## Decision

Allow only verified headphone links during quiet hours and block playback until route confirmation.

## Alternatives

Reactive pause may leak sound before the event arrives.

## Consequences and review

Availability drops on route loss. Require zero speaker leakage in disconnect and reboot trials.

[Validation plan](../../specs/001-living-room/plan.md)
