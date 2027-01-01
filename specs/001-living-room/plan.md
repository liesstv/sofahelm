# Implementation plan · 001

## Constitution check
Local Home and offline simulation cover I. Room and field leases cover II. Capture cancellation, redaction and no automatic speaker changes cover III. Write tests before each story for IV. Use synthetic rooms and capability fixtures for V. No exceptions.

## Sequence
1. ADR 0001–0002 · Go controller and simulator behind TLS, then physical seat. Separate observed app state from command acceptance.
2. ADR 0003 · Attach a fake speech worker before CPU inference. Measure Pause latency under load.
3. ADR 0005 · Add phone handoff to the same text insertion contract. Follow the [QR flow](../../docs/Design.md#scan-to-type).
4. ADR 0004 · Quiet audio is a separate hardware release gate. No bedroom playback in this slice.

## Data and contract
Room assignment binds device and revision. Session generation fences connections. Command ID deduplicates effects. Edit leases identify one subject and field and expire on context change. Use the [protocol examples](../../docs/Design.md#command-and-state-contract). Test via two simulated rooms before separately authorized physical trials.

## Verification after review

Test field exit and stale Send against the preview and simulated agent. The controller sees only field identifiers and revisions in state reports. Use a fixed diagnostic vocabulary and no persistence in the simulation. Check synthetic markers on each observable output and repeat against actual audio, storage and logging adapters when added. Race scan claims with a deterministic clock and invalidate old generation tokens on reconnect.

### Local browser milestone
Use a loopback-only development shell with a disposable operator account, console codes and in-memory grants. Push updates on change. Test bad origin, failed authentication, logout, room mismatch and stale field. Use browser automation to decode the PNG independently, edit Unicode and verify single use. Only synthetic content. Production identity, service credentials, physical pairing, LAN access and trusted TLS remain separate gates.

### Speech verification
Use a separate authenticated socket bound to a live edit lease. Stream mono 16 kHz PCM from AudioWorklet for at most 20 seconds. Bound processor admission and cancel subprocesses on disconnect. First use a blocked synthetic worker and prove Home can still run. Then use synthetic microphone files with the local multilingual model, compare English and Spanish, and confirm editing precedes insertion. Pending hardware checks remain separate.

Launch a second window for the paired session. Keep foreground and tile position on the simulated agent. Use a browser-local image object URL. Test keyboard and remote changes, focus restoration, stale fields and absence of photo uploads before claiming desktop simulation support.

Test the paired TV window with two generated images. Verify image changes, pause, local Home while disconnected and no reappearance after reconnect. Keep the offline override local and explicit. The browser simulation does not establish physical agent behavior.
