# Verification plan

Use [ADR 0010](../../docs/adr/0010-seat.md). Fixture tests cover nested containers, floating windows, spoofed titles, ambiguous matches and disconnected outputs. CI starts a private wlroots headless compositor and two inert native Wayland clients. Use separate workspaces on the same output and inspect actual state for every transition. Never pass a caller-provided shell expression. The lab remains unchanged. Actual HDMI, keyboard and DRM remain later hardware checks.
