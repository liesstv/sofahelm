# SofaHelm · Architecture decision draft 01

**Build a locally operable TV with a network remote.** Each TV owns its session, focus, playback and safety rules. Server coordinates people, devices and speech. Losing Server loses phone control. It must leave local navigation and ongoing playback alone, subject to the media source itself remaining reachable.

**First demonstration.** On the living-room client A attached directly to the TV, pair by a code shown on that screen. From a phone choose Living room, open a bundled photograph, see Photos confirmed by the visible application, press Home and verify launcher focus. Open the launcher's own search field, dictate “La reina de las lágrimas” on the phone, review the Server transcript, tap Send and see those characters on HDMI. Repeat with a simulated bedroom connected and verify it receives nothing. Then unplug the controller network and press Home locally. A single photo, one input field and a keyboard acting as a remote suffice. No album account, CEC, speech commands or player automation needed for this proof.

**Independent go/no-go test.** Run a real protected Viki episode as soon as the OS session hands over the hardware. [Viki's browser matrix](https://support.viki.com/hc/en-us/articles/236201547-Supported-Browsers) omits Linux. Success today would still leave support risk. If this is the primary household service, keep a supported playback option available until it passes repeatedly after browser updates.

## Deployment boundary

Households choose their own subscriptions and local streams. [ADR 0017](adr/0017-media-sources.md) defines how one source registry will drive the phone and TV and when a service needs a new adapter.

Use a private LAN origin with trusted TLS and an always-on Linux server. Household configuration stays outside this public repository.

## Boundaries and stack

```mermaid
flowchart TB
 DNS["Split DNS · SofaHelm origin"] -. resolves to .-> NPM["Nginx Proxy Manager · LAN only · TLS 443"]
 PWA["Phone / desktop PWA"] <-->|HTTPS and WSS| NPM
 HA["Home Assistant"] <-->|REST and events| NPM
 MCP["MCP clients"] <-->|Streamable HTTP| NPM
 subgraph Host["Server · dedicated LXC"]
 C["Controller · REST / MCP / WSS"]
 C --- DB[("SQLite")]
 C <-->|Unix socket| W["Central speech worker"]
 end
 NPM <-->|Verified upstream TLS| C
 subgraph Seat["Physical seat · one per room"]
 R["Remote · HID and microphone"] --> A["Laptop agent"]
 A <-->|Unix socket| L["Local speech worker"]
 A --> S["Sway · physical session"]
 S --> Apps["Launcher · Chrome · Kodi · games"]
 Apps --> TV["HDMI television"]
 A --> Audio["PipeWire · headphones / HDMI"]
 end
 A -->|Outbound WSS · control and audio| NPM
 C -->|Photo requests| Media["NPM · existing media origins"]
 Media --> Immich
 Apps -->|Library playback| Media
 Media --> Jellyfin
```

All network entry to SofaHelm uses the single origin, including metrics, speech and integrations. Same-host private IPC uses Unix sockets. HA initiates its own subscription and can consume authorized power requests. Immich and Jellyfin retain their existing proxy origins. Viki internet delivery and optional game protocols belong to those applications. Ordinary NPM HTTP proxying cannot carry arbitrary game UDP. Leave game streaming disabled unless a separate media path is acceptable. Keep TVs offline initially.

* **Go** controller and native user agent, shared typed reducer, command validation and capability library. Use net/http, maintained WebSocket library (coder/websocket), official Go MCP SDK, SQLite WAL on local persistent disk with one writer. One controller instance avoids broker and distributed coordination. Store room assignments, grants, policy revisions and device credential hashes. Live state expires. No durable input queue.
* **React + TypeScript** for the installable remote and locally packaged launcher, shared controls, separate layouts. Serve PWA assets from controller, cache only fingerprinted static files. Local launcher runs from packaged assets in a separate locked browser profile with a narrow native messaging bridge to the agent, no listening HTTP socket. Test extension installation and native host permissions early. A Qt Quick launcher with local socket is the fallback if cold start, memory or bridge reliability fails. Keep streaming Chrome separate, sandboxed, without launcher privileges.
* **Physical seat** dedicated non-admin streaming account, display-manager session on seat0 using [Fedora Sway](https://packages.fedoraproject.org/pkgs/sway/sway/). Start a session target from compositor startup after importing WAYLAND_DISPLAY, SWAYSOCK and XDG_CURRENT_DESKTOP into the user manager. Bind services to session lifetime, stop on exit, never use lingering alone as proof of a seat. [Sway IPC](https://man.archlinux.org/man/sway-ipc.7.en) tracks output, focused window and fullscreen. Pin launcher and player to distinct workspaces on the connected TV. Match known app IDs plus launched process ownership, never title alone. Confirm launcher readiness and visible workspace before reporting Home. Screen power remains unknown without independent evidence.
* GNOME preserves desktop convenience but reliable cross-app focus would depend on an extension or interactive remote-desktop permissions. Single-client kiosks complicate switching. Kodi is excellent for libraries and remotes but a difficult host for protected web content and custom dictation. A new compositor costs too much. Retain normal Fedora login as maintenance fallback. No virtual desktop, root input injector or browser debugger exposed.
* **Speech** separate process using the same streaming contract on both hosts. Start with multilingual whisper.cpp for a CPU baseline. Python workers may compete behind that boundary. Limit CPU, memory and queue independently. Give control higher scheduling priority.

### Proposed repository

```text
sofahelm/
  cmd/{controller,agent,simtv}/      Go entrypoints
  internal/{commands,auth,rooms,session,drivers,store}/
  contracts/{openapi.yaml,events,worker,fixtures}/
  web/{tv,remote,shared}/            separate build targets
  workers/{cpp,bench}/               model manifest and checksums
  integrations/homeassistant/        independently installable
  deploy/{compose,fedora,proxy,proxmox,monitoring}/
  migrations/   tests/{e2e,faults,hardware}/   docs/{adr,runbooks,HANDOFF.md}
  .github/workflows/   Makefile   go.mod   README.md   SECURITY.md
```

Keep household values in private deployment inventory outside portable defaults. Pin Go, Node, worker tools, dependencies, action commits and container digests. Proposed make dev starts a local TLS reverse proxy, controller, deterministic fake worker and two simulated agents with synthetic identities. make test checks shared fixtures, race tests, UI and reconnection. No household repository imports, required cloud login, models downloaded at runtime or home DNS in CI.

## Command and state contract

Room is a user-facing assignment. Device UUID is the execution target. Assignment revision changes on reassignment. Each agent advertises protocol range, capabilities, random boot ID and a full snapshot. Server issues one active connection generation per device and fences prior sockets. Agent serializes all local and remote actions, increments state revision on observed changes, and publishes deltas. A gap requests a snapshot. Reconnect replaces observed state, reconciles versioned desired configuration and discards pending input. Old controller state never overrides newer local playback.

```mermaid
sequenceDiagram
 participant P as Phone
 participant N as NPM
 participant C as Controller
 participant A as Agent
 participant T as Physical TV session
 A->>N: Open outbound WSS
 N->>C: Authenticate agent
 P->>N: Open Photos in living room
 N->>C: Forward command
 C->>C: Check permission, target and expiry
 C-->>N: Accepted
 N-->>P: Pending
 C->>N: Dispatch on existing socket
 N->>A: Deliver command
 A->>A: Validate generation, ID and focus
 A->>T: Present photo
 T-->>A: Visible on active output
 A-->>N: Applied with state revision
 N-->>C: Observed state
 C-->>N: Result and authorized updates
 N-->>P: Photos confirmed
```

* REST under /api/v1, published OpenAPI 3.1. GET /rooms, /devices, /devices/{id}/capabilities, /devices/{id}/state, /commands/{id}. POST /enrollments and /devices/{id}/revoke are admin-only. POST /devices/{id}/commands with Idempotency-Key matching id returns 202 and a result URL. 403 forbidden, 409 changed context, 422 unsupported, 429 busy, 503 offline. WebSocket endpoints /ws/v1/{agent,client,audio}. Example messages, one object per frame, abbreviated identifiers.

```json
{"type":"command","id":"c7","room":"living","device":"d1","assignment":3,"op":"app.open","args":{"app":"photos"},"ttlMs":4000,"context":"home-8","issuedAtMs":1800000000000}
{"type":"dispatch","id":"c7","room":"living","device":"d1","assignment":3,"generation":"g2","seq":17,"op":"app.open","args":{"app":"photos"},"context":"home-8","expiresAtMs":1800000004000}
{"type":"result","id":"c7","status":"applied","boot":"b9","rev":42}
{"type":"state","device":"d1","boot":"b9","rev":42,"app":"photos","visible":true,"tvPower":"unknown","playback":"unknown","audio":"hdmi","context":"photos-9"}
```

* Verify bounded clock offset at handshake and heartbeats, reject time-sensitive input if uncertain. Cap navigation at 750 ms from gesture, launch at 4 s to start. Expiry prevents starting, a separate completion timer bounds waiting. Never resend on reconnect. Reject wrong generation, old sequence, expired or changed focus. Cache results by principal, device and ID for 5 min, reject changed payload with same ID, dedupe again at agent. After uncertain disconnect report unknown and re-read state. No exactly-once claim. Prefer pause and absolute volume over toggles. Hold repeats require fresh events, expire on silence.
* Serialize per device, rate-limit each caller, coalesce volume, preempt queued work with Home, cancel prior field leases on focus change. Local safety always wins. One editor per field, other users see busy. Background automation must recheck idle immediately at execution. Distinguish accepted, applied, failed, expired and unknown. A dispatched keystroke proves only input delivery. Report playback/title only from a reliable adapter.
* Server pings every 25 s with 10 s pong deadline. Mark stale on timeout, disconnect or sleep. Reconnect with full jitter from 0–1 s doubling to 30 s maximum, reset after stable minute. Refresh expired credentials separately. Show last seen, never queue offline actions. Wake is routed only to an independently online authorized helper.
* Typed operations include nav.press, home, app.open/close, text.insert, search, media.play/pause/seek, volume.set, mute.set, output.select, frame.start/stop, album.show, notice.show, dashboard.open, host.sleep/wake, tv.power/input and intent.execute. Use catalog IDs and bounded values. Local HID, HA, PWA, REST and MCP use these same validators and agent policy.
* [MCP Streamable HTTP](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports) at /mcp via NPM. Offer list_rooms(), get_state(room), open_app(room,app), pause(room), show_album(room,album), select_output(room,output), home(room) and scoped wrappers for remaining supported operations. Resolve exact room once, reject ambiguity. Return command ID and observed result or pending. Speech tools can create authorized sessions for client-supplied audio, never activate a remote microphone. No general shell, raw Sway, URL or keystroke tool.

## Speech as a separate path

```mermaid
sequenceDiagram
 participant P as Phone
 participant N as NPM
 participant C as Controller
 participant W as Server worker
 participant A as Agent and TV
 P->>N: Start Spanish dictation
 N->>C: Bind user, room and active field
 C-->>N: Session and processor
 N-->>P: Ready
 P->>N: Stream on audio WSS
 N->>C: Audio frames
 C->>W: Local PCM stream
 P->>P: Stop microphone
 P->>N: Finish
 N->>C: End stream
 C->>W: Finish
 W-->>C: Final transcript
 C-->>N: Private result
 N-->>P: Review and edit
 P->>N: Explicit Send
 N->>C: Commit once
 C->>N: Insert into locked field
 N->>A: Deliver over agent WSS
 alt Same room and field
 A->>A: Render text on HDMI
 A-->>N: Applied
 else Target changed
 A-->>N: Reject stale field
 end
 N-->>C: Result
 C-->>N: Notify origin
 N-->>P: Show outcome
```

```mermaid
sequenceDiagram
 participant R as Physical remote
 participant A as Laptop agent
 participant W as Local speech worker
 participant T as Launcher on HDMI
 Note over R,T: Works offline
 R->>A: Talk pressed
 A->>T: Lock field and show recording
 A->>W: Selected microphone PCM
 R->>A: Talk released
 A->>A: Stop capture
 A->>W: Finish
 W-->>A: Final text
 A->>T: Preview for editing
 R->>A: Confirm
 A->>A: Revalidate field and utterance
 A->>T: Insert once
 T-->>A: Rendered
```

POST /api/v1/speech/sessions with device, room revision, mode, language, field token and requested route. Return one-use audio binding, expiry and resolved processor. Bind to authenticated subject, connection and utterance. Send binding in first authenticated frame, never URL. POST /speech/sessions/{id}/finish, DELETE /speech/sessions/{id} and GET /speech/sessions/{id}/result under the same prefix. Push partial/final events privately to origin. Purge on use, cancel or after 60 s. No browser cache. A separate command with utterance ID commits once.

| Source | Default | Explicit alternative |
|---|---|---|
| Phone or desktop | WSS through NPM → Server process | Relay through agent-initiated audio WSS via NPM → laptop |
| Physical remote | PipeWire → local process | Agent audio WSS via NPM → Server |

Worker interface Open(metadata), Audio(seq,pcm), Finish, Cancel → Partial?, Final or Error. No model gets command permissions. Start with 16 kHz mono signed PCM16 little endian, 20 ms frames (640 bytes each, 256 kb/s). Use [getUserMedia](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia) on trusted HTTPS, AudioWorklet and stateful anti-alias resampling from actual rate. Try browser echo cancellation and noise suppression, compare raw. Avoid MediaRecorder container differences. Add Opus only if measured bandwidth warrants it. VAD trims silence conservatively, never opens mic. Bound buffering to 500 ms, fail on overflow or sequence gap. Cap utterances at 20 s and one active capture per originator. Reject overload before recording. No automatic rerouting, audio retries or catch-up.

Display locked room, mode, processor, recording timer, level and Cancel. Hold uses pointer capture, release stops and finishes. Tap toggles explicitly. On cancel, lost pointer, hidden page, navigation, disconnect, track loss or timeout stop every track, close graph, clear buffers and invalidate session. Stop tracks even if permission resolves after cancellation. Use short audio-session liveness leases to catch half-open sockets. Browser suspension can delay JS cleanup, so expire at server independently. Permission denied → typed search. Test Safari on iPhone, installed PWA, Android Chrome and desktop with lock, call interruption, Bluetooth transition and denied permission.

Dictation always produces editable inert text. Only insert into a known active non-secret field with matching target token. Use launcher state directly. For third-party apps, prefer supported search actions, then origin-scoped accessibility or extension APIs with visible focus and user action. Disable when unreliable. No system clipboard injection. Command mode maps EN/ES aliases to typed intents such as {"op":"media.seek","args":{"deltaSeconds":-30}}. Validate ranges and permissions. Ask on ambiguity, low confidence, power, audio override or a spoken room differing from the locked one (require fresh selection). Optional future language model may propose a schema only.

### Benchmark before choosing

Compare multilingual [Whisper](https://github.com/openai/whisper) base and small via [whisper.cpp](https://github.com/ggml-org/whisper.cpp) quantized and [faster-whisper](https://github.com/SYSTRAN/faster-whisper) CPU int8 against [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3) which includes both languages. No assumed CUDA. Test Parakeet on a supported runtime if memory permits. Try a small grammar recognizer only for offline commands if necessary. Benchmark Whisper on Server directly.  A shared Server endpoint is optional later if isolation, privacy and capacity are verified.

Use an explicitly consented disposable set of 60 utterances per language across speakers, half commands, half dictation including Korean titles pronounced in English, accents, names and technical words. Repeat in quiet and TV noise on phone and remote. Same clips across engines, held-out titles, forced language vs auto. On Server, client A and client B measure cold load, warm p50/p95 end-of-speech to final, real-time factor, word errors, exact title/intent and slots, idle and peak RSS/CPU, GPU if available, dropped video frames and Pause latency with one and two streams. Include silence and accidental speech. Proposed gates per language ≥95% quiet command accuracy, ≥90% noisy, zero wrong-target actions, p95 final ≤2 s for five-second clips, control p95 ≤150 ms under load. Prefer smallest passing engine per host/language. Delete test audio after scoring.

## Scan to type

On a supported text field, Select → Type on phone shows a QR overlay and retains logical field focus. Encode a same-origin HTTPS deep link with a random single-use 128-bit challenge in the fragment. No room, text, credentials or persistent pairing. Expire after 90 seconds. Generate QR locally. Remove fragment from browser history immediately, keep the challenge in memory through authentication or require a fresh scan. No third-party resources, referrers, analytics or caching.

Require a signed-in operator authorized for that room. Exchange the challenge atomically for a two-minute edit lease bound to user, room assignment, agent session, app and field generation. Reject a second claimant. Show the room, app and field on the phone with a focused text box and a visible keyboard activation button if mobile autofocus fails. Type, use the phone keyboard's microphone (OS provider may use cloud processing), or choose explicitly self-hosted dictation. Never auto-open a mic. Review then Send once. No live keystroke mirroring. Return success only after the TV confirms insertion. Close the overlay and restore app focus. Revoke on Back, Home, navigation, disconnect, expiry or loss of focus. Exclude passwords, payments and unsupported fields. Offer the on-screen keyboard offline.

## Physical experience

See [interactive wireframes](Wireframes.html). Design at 1080p then scale by output. Keep 5% margins, 36 px or larger primary labels, thick focus outline plus scale, no focus by hover, high contrast, reduced motion and adjustable text. D-pad follows explicit neighbor map, no surprise wrapping. Remember last tile per room. Back closes overlays, then steps through application history, then Home. Home always escapes via compositor binding, pauses supported media, otherwise closes the managed player if needed to prevent hidden audio. Never destroy the persistent login profile. Filter recents and resume rows by available provider metadata and privacy. Offer search, alphabetical onscreen keyboard, physical keyboard and dictation. Bedroom defaults to dim artwork and hidden history.

**Input chain.** Bind Home and recovery shortcut in Sway. Let ordinary HID navigation go directly to the focused app when supported. In managed mode map a specific receiver through a least-privilege device helper, suppress duplicate compositor delivery for that device and normalize repeats, select, media, volume, text and talk. Never capture every keyboard. Use MPRIS when advertised, Kodi JSON-RPC locally, player shortcuts or an origin-limited browser adapter. No universal Wayland synthetic typing assumption. Add controller and other HID profiles behind the same semantic actions.

**MX3 test.** [Seller example](https://www.ranboda.com/product/mx3-air-mouse/) describes a product family. Record exact SKU, USB IDs and interfaces with lsusb -t, libinput list-devices, evtest on receiver nodes, arecord -l and wpctl status. Compare press/release edges with audio node creation and measured signal in a deliberate test. RF may gate audio without a Linux event, send a key without audio, or expose neither. If no dependable release, use an explicit mapped toggle with timeout or phone. Disable pointer via lock and verify after power cycle, otherwise disable only its pointer interface. Record learned IR keys separately (may produce no HID). Test keyboard side, repeats, range, USB wake and resume separately. Buy nothing based on listing alone.

**Viki validation sheet.** Current stable official Chrome with dedicated persistent profile, current Widevine, sandbox enabled. Check sign-in survives restart. Direct HDMI, lid shut, TV only. [Viki protection guidance](https://support.viki.com/hc/en-us/articles/56709426496275-Black-Screen-Endless-Loading-Low-Video-Quality-or-Video-Won-t-Play-HDCP-DRM-Playback-Issues) calls for HDCP 1.4 or higher for HD and limits free viewing to 480p. Record account tier, title, browser/CDM, port, display mode, observed decoded resolution when available, errors and audio sync. A 4K output mode proves nothing about stream quality. Test 20 minutes protected playback, seek, next episode, fullscreen, [subtitle selection](https://support.viki.com/hc/en-us/articles/203317604-How-do-I-turn-subtitles-on-off) and [styling](https://support.viki.com/hc/en-us/articles/4407761133331-How-Do-I-Change-My-Subtitle-Settings), restart, network drop and HDMI reconnect on each chain. Check Tab/Shift-Tab, Enter, Space, arrows, Escape, Back and field focus for search and episode choice. If needed try supported accessibility actions after reviewing site terms. Keep optional touchpad for recovery. Fail the couch-use gate if routine playback needs pointer help. Retry once with a direct known-good cable and supported browser control device. Never bypass DRM.

**Library and games.** First test existing Jellyfin via its NPM URL, dedicated viewer, subtitles, alternate audio, resume and direct play vs server transcode. Compare Kodi with Jellyfin adapter for D-pad quality against web playback. mpv IPC is a good simple fallback for known files but requires building discovery and resume. Verify VA-API with vainfo and actual decoder stats for H.264, HEVC and AV1, measure frame drops and sync. Later compare [Moonlight](https://moonlight-stream.org/) + Sunshine for general host streaming with Steam Remote Play for a Steam household. Pair a Bluetooth pad locally, test 1080p60 hardware decode, Wi-Fi jitter, controller lag and reserved exit chord before 4K. Avoid exposing a general host desktop.

**Photos.** Trial [ImmichFrame](https://immichframe.dev/) with a dedicated account shared only approved albums. Check favorites, collections, shuffle, transition, interval, control, offline and per-room isolation. If it cannot meet the single-origin or credential boundary, use a small controller adapter to [Immich](https://docs.immich.app/features/user-settings/) with album read and preview-only permissions supported by the installed version. Intersection of account visibility and room allowlist applies even to favorites. Serve resized metadata-stripped images via authenticated same-origin endpoints. Fit portraits on a dark matte, preserve landscape aspect ratio, avoid repeats. Cache off by default, optional bounded encrypted cache with expiry, purge on removal and fail closed on expired grants offline.

## Bedroom and appliance rules

Pair to the **laptop** for visibility and control via BlueZ, PipeWire and [WirePlumber](https://pipewire.pages.freedesktop.org/wireplumber/policies/linking.html). TV pairing may simplify external inputs but hides routing failure. Remember approved devices by identity, use stereo A2DP and a separate mic. Check latency with a lip-sync clip and store supported per-output offsets. Expose connecting, ready, disconnected, muted and blocked.

During quiet hours and on uncertain policy start muted. Disable speaker and HDMI profiles for the session before allowing playback, including USB and newly appearing sinks via allowlist. Route media through a controlled virtual sink with its only permitted link to verified headphones, disable fallback and auto-relink for that link. Enforce below applications, including system sounds. On loss cut the link, mute, pause and show reconnect. Reconnect with bounded retries, verify route and capped volume before explicit resume. A reactive pause alone can leak sound. If graph isolation fails testing, leave bedroom media disabled at night until fixed. Explicit temporary speaker override requires confirmation, expires at session end or timer. Test reboot, browser start, policy transition, unplug, suspend, HDMI return and policy daemon crash with external audio monitoring. Require zero audible speaker samples. Prefer subtitles, sleep timer and no automatic wake. Dimming UI doesn't reduce panel backlight globally. Test actual TV controls or set a TV preset manually.

| Independent state | First approach | Later validation |
|---|---|---|
| Computer awake | AC idle, no suspend during initial use | Test USB and Wi-Fi wake from actual sleep on AC, firmware settings and wake sources, Ethernet WoL only if wired. A sleeping agent cannot wake itself. HA helper needs a proven wake method. |
| TV power | Original remote or learned IR | [LG webOS](https://www.home-assistant.io/integrations/webostv/) wake support varies. Test paired control while awake then after deep standby on isolated LAN. [VIZIO SmartCast](https://www.home-assistant.io/integrations/vizio/) compatibility of individual models unproven. Deny WAN and permit only HA as needed. |
| Input | Manually leave HDMI selected | Check /dev/cec*, cec-ctl and libCEC enumeration. [Kernel CEC guide](https://docs.kernel.org/6.2/admin-guide/media/cec.html) covers USB and DP adapters. Require documented CEC tunneling for USB-C. Borrow Pulse-Eight before buying, retest HDCP and mode passthrough. Prefer discrete IR codes. Never blindly retry toggles. |
| Foreground | Agent observes output, focus and app readiness | Reconcile on hotplug and resume. No inferred TV-on or input confirmation from process existence. |

Sequence wake → agent ready → TV on → input confirmed → app. Bound each step, surface unknown and offer manual continuation. On shutdown pause first, stop frame and record manual-off inhibit. External KVM is break-glass recovery only.

Check [logind lid behavior](https://www.freedesktop.org/software/systemd/man/devel/logind.conf.html) on AC/docked and with no HDMI during a TV power cycle. Keep battery protection when unplugged. Test power return firmware, autologin versus disk unlock, Wi-Fi reconnect, hotplug output restore and session restart limits. Watchdog restarts failed launcher only, backs off to recovery screen after three failures in five minutes. Do not restart healthy media on controller loss. Check vents in vertical stands, sustained temperatures, charge thresholds exposed by firmware, low battery shutdown and actual wall draw.

At an illustrative $0.19/kWh every continuous watt costs $1.66/year. Sleeping 20 h/day instead of idling at 5, 10 or 15 W with 1 W suspend saves about $5.55, $12.48 or $19.42 per laptop annually. Measure 24 h on AC with charged battery and TV off, separately with warm ASR. Stay awake initially. Consider suspend after 20/20 successful wake trials and measured savings worth the inconvenience.

## Home Assistant

Build a [native integration](https://developers.home-assistant.io/docs/core/entity/media-player/) with config flow, one device per enrolled agent, HTTPS snapshot plus WSS deltas and scoped service token. Advertise only supported media_player features, source, volume, mute, playback and optional title. Separate entities for output selection, availability, display/input, sleep, frame, agent health and ASR availability. Expose services for album, notice, dashboard, sleep and wake. During disconnect mark unavailable. REST alone suits scripts but requires polling for state. MQTT discovery adds a broker and retained command hazards. Skip unless another consumer needs it. HA consumes requested TV effects via subscription and acknowledges observations with correlation IDs to avoid loops.

Proposed daytime rule, disabled until opted in. Require home presence AND room occupied AND allowed hours AND idle launcher for 15 minutes AND fresh HA inputs AND no playback, recent input, DND, quiet hours or manual-off latch. Unknown vetoes. Automatic power-on needs separate permission and confirmed discrete control. Recheck at agent and before each power step. Bedroom automatic wake disabled. Manual shutdown persists until explicit human activation. Stop only the automation-owned frame on vacancy or quiet hours. First human action exits it. Never stop a subsequently opened player.

## Security review and provisioning checklist

Proposed work after approval of implementation phase. Nothing below ran.

- [ ] Recheck owner, NPM host list, internal DNS, certificates, host capacity, VLAN and CT inventory. Protect main, review releases and isolate CI. Public repository uses AGPL-3.0-only for original work. Keep project-specific templates, release notes and rollback instructions here.
- [ ] Allocate an unprivileged Server LXC with reserved address and firewall on services VLAN. Start controller at 1 vCPU/512 MiB budget, separately cap worker at 2 cores/2 GiB pending measurement. Verify Compose nesting, storage and total host headroom first. Non-root containers, read-only root, no Docker socket, persistent /var/lib/sofahelm, read-only model volume, ephemeral audio on memory. Keep worker socket private.
- [ ] Set split A to internal NPM, deliberately handle AAAA with internal answer or authoritative no-data. Issue separate DNS-01 certificate, least-privilege DNS access, monitor renewal. No WAN forward. Configure internal-only NPM access list allowing selected household, agent and HA sources, default deny IPv4 and IPv6. Verify actual source addresses through NAT. Restrict CT application port to NPM alone, including Docker forwarding rules. Verify upstream TLS name and trust. Reject unknown Host and untrusted forwarded headers.
- [ ] Enable Websockets Support. Inspect generated config for [HTTP/1.1 Upgrade and Connection forwarding](https://nginx.org/en/docs/http/websocket.html). Set read/send timeouts 90 s, disable buffering and caching on streaming paths including MCP SSE. Bound request sizes, concurrent sockets and unauthenticated handshake time. Test 101, idle 10 minutes, forced loss and reconnection, MCP streaming and revoked access. Confirm external denial with correct host/SNI and direct backend rejection from another LAN host.
- [ ] Create dedicated Zitadel OIDC client for browser users, authorization code + PKCE, exact callback, issuer/audience/state/nonce validation, server sessions with Secure HttpOnly SameSite=Lax host cookie. Portable alternative local accounts via established password library with Argon2id and throttling. Avoid redirecting device upgrades through interactive SSO. Separate scoped HA token and OAuth resource audience for MCP. Require HTTPS, [Origin validation](https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html), CSRF protection, strict CSP, no framing, microphone self only, no third-party scripts. Deny absent Origin for cookie clients. Machine endpoints require explicit credentials.
- [ ] Pair locally with short-lived single-use code shown on TV, rate-limited, approved by room admin with device fingerprint match. Issue unique random refresh credential once over TLS, store hash at controller and protected OS credential on laptop. Exchange for 15-minute access token in Authorization header. Rotate refresh on use with replay detection, close sessions on revoke or room change. Device removal tombstones identity, withdraws HA entities and requires local cache/profile cleanup. Offline removal cannot remotely wipe a laptop.
- [ ] Use dedicated 1Password items for deployment, OIDC, HA, Immich and backup keys. Inject only required files. Never reuse household-wide automation credentials. Test rotation and session inventory/logout. Separate roles viewer, operator, speech, automation and admin per room, verify each request, event subscription and reconnect. No shared room broadcast of transcripts. Treat media metadata as untrusted. Block arbitrary paths and URLs. An auto-login TV is physically accessible, limit saved accounts and disable browser sync/password saving. A compromised user session can still see its media.
- [ ] Future coding agent belongs to another OS account, separate credentials, explicit working directory, isolated tool allowlist, separate deliberate invocation, reviewed transcript, approvals and audit. Never promote media requests or microphone sessions into administration.
- [ ] CI on disposable runners tests schema compatibility, simulator, fake proxy, two-room races, offline behavior, keyboard focus, permission denial, duplicate packets, worker stalls and restore. Build signed versioned OCI and native agent packages with checksums and SBOM. Only protected release jobs reach a repo-specific LXC runner with restricted deploy wrapper. Avoid executing PRs there. Initially promote manually, canary living room while idle, then bedroom. Schedule Fedora/browser security updates outside playback with retest and retained previous package. Never restart agents for a controller release.
- [ ] Expose /livez, /readyz and authenticated /metrics via NPM with low-cardinality status, ack latency, reconnect counts, speech queue/RTF, dropped frames and route failures. Worker failure degrades speech only. Optional local OTel to optional telemetry through approved proxy. Alert on certificate, backup age, sustained failure or unsafe audio. Allowlist log fields (opaque request ID, operation, duration, result), redact NPM paths/queries and crash dumps. No content, tokens, photos, field values, audio or transcripts. Default short retention, e.g. seven days.
- [ ] Negotiate current and previous protocol major, additive optional fields, reject unsupported commands. Expand schema first, migrate transactionally after snapshot, postpone destructive cleanup. Nightly SQLite online backup plus policy, deployment versions and encrypted credential recovery material to independent storage. Exclude caches, models, browser cookies and speech. Target RPO 24 h, RTO 1 h. Quarterly restore isolated with egress disabled, verify integrity, assignments, deny rules and simulator, invalidate restored sessions and reconcile revocations before reconnecting. Roll back by previous image digest and compatible schema or restore matched snapshot. Never run two active controllers.

## Build order and exit tests

| Priority | Deliverable and cheapest experiment | Acceptance before moving on |
|---|---|---|
| 0 · feasibility | After OS handoff test protected HDMI Viki first, physical Sway Home, remote USB matrix if available and quiet audio isolation. No new purchases. | Record each chain as pass, fail or unknown. Failures block that feature, not the photo prototype. Preserve supported viewing fallback. |
| 1 · foundation | Fake living room and bedroom, WSS behind development proxy, auth, room grants, snapshot and command contract, stub worker. | 100 mixed commands, zero wrong-room or duplicate effects. Remove network mid-command, reconnect with fresh snapshot and zero replay. Deny revoked agent and wrong Origin. |
| 2 · first usable slice | One physical seat, launcher, bundled photo, phone and Server multilingual worker. | Complete opening demonstration ten times. Confirm physical focus, Unicode insertion, denied mic fallback, cancellation and stale field rejection. Controller restart leaves local control working. |
| 3 · daily use | Real remote, Viki if viable, Jellyfin and local speech. | From cold boot choose episode, subtitles, pause and Home without pointer. Local dictation works offline. Meet speech/control targets or document limitations. Run bedroom audio fault matrix before enabling bedroom. |
| 4 · automation | HA push, Immich, per-room rules, power probes and recovery drill. | Simulate manual off, sleep, stale presence, active playback and guest albums. Zero forbidden wakes or photos. Restore test passes. Enable only verified power functions. |
| 5 · optional | Game streaming, new hardware and remotes, richer intents. | Demonstrate measured latency and reliable exit, capability downgrade on unsupported hardware. Separate review before any coding agent. |

Highest residual risks in order are unsupported protected playback, speaker leakage, Wayland focus and text delivery, stale or cross-room control, then RF mic variability, ASR contention and standby wake. Record raw observations separately from expected behavior. The diagrams, budgets and pass thresholds describe proposed behavior, not measured performance.
