# 0005 · Bind QR entry to one field

Status — Proposed · 2026-12-31

## Context

A phone should reach the visible field without another room picker.

## Decision

Use an expiring single-use challenge and authenticated field lease. Require explicit Send.

## Alternatives

Permanent room links can go stale. Live typing exposes unfinished text.

## Consequences and review

Requires phone sign-in and a supported field. Test stolen or reused links, field changes and racing scans.

[Validation plan](../../specs/001-living-room/plan.md)
