# SofaHelm handoff

The local demo and CI fixtures are separate. [Run the demo](../README.md#try-the-browser-remote). Keep household inventory, secrets and real recordings out of source control.

| Feature | Current implementation | Remaining gate |
|---|---|---|
| 001 · TV and dictation | Two rooms, TV window, local slideshow, QR editor, separate Whisper process and explicit Send. Synthetic microphone tests on Chromium. Both language drafts arrived, Spanish needed correction. | Physical phones and microphones, Spanish benchmarks, real playback and HDMI. |
| 002 · Recovery | Browser lab creates one child agent per room. Outbound WSS via disposable TLS proxy, heartbeat, backoff, generation fencing and observed state. | Persistent device credentials, trusted HTTPS, controller-independent seat supervision. |
| 003 · Automation | [REST, CLI, MCP and metrics](automation.md) disabled until configured. Separate expiring grants. No household client registered. | Managed rotation, OAuth, proxy and LAN controls. |
| 004 · Seat | Sway probe for fixed targets on a disposable virtual output. Controller/agent integration exercised in a dedicated test only. | Supervise real launcher and browser processes. Prove on HDMI and ensure Home works without the controller. |

The lab runs on loopback only. Do not publish its port. The HDMI, browser DRM, Bluetooth quiet-hours, remote receiver and standby experiments remain gated on hardware access. No production deployment or physical computer changes are part of the simulation.
