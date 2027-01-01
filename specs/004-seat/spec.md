# Feature 004 · Verify the Wayland seat boundary

A local operator needs evidence that Home actually focuses a managed surface on the intended output. A process existing is insufficient.

- S1 Identify one launcher and one player using a registered application ID, process ID and output. Reject ambiguous, missing and wrong-output windows, even if the title matches.
- S2 Expose only local status, Home and player selection. Observe the focus and fullscreen state through Sway after the request. Do not infer TV power, HDMI input or protected playback.
- S3 A simulated service outage must not block local Home. Use a separate headless compositor for tests. No access to host display sockets or controller required.

Success means ten verified round trips, failed selection of a missing player and successful Home after a player exit. This is a compositor probe, not a claim of physical display compatibility.

S4 Controller success requires actual compositor confirmation in the isolated seat test. Exercise a controller command through the proxy, outbound agent and native window switch. On driver failure withhold success and the requested application revision. Use placeholder windows only.
