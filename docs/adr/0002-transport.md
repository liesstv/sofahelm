# 0002 · Route commands through one TLS origin

Status — Proposed · 2026-12-31

## Context

Independent rooms need live feedback without incoming laptop ports.

## Decision

Use outbound WSS, per-device generations, bounded commands and observed state.

## Alternatives

Polling adds latency. MQTT introduces another required service.

## Consequences and review

The remote depends on the proxy. Test duplicate input, partitions and reconnects before release.

[Validation plan](../../specs/001-living-room/plan.md)
