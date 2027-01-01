# Feature specification · Control one physical television

**Status** Draft · **Feature** 001-living-room · **Created** 2026-12-31

## User scenarios and testing

### US1 · See the result on the selected TV (P1)
Given two registered rooms, when an authorized viewer opens Photos in one, only that display shows the sample image. The phone reports success after visibility is observed. Home restores the focused launcher tile. Disconnect the server and repeat Home with a physical remote.

### US2 · Dictate into search (P1)
Given a focused search field, when the viewer dictates a Spanish title and corrects it, the TV changes only on Send. Cancel or a changed target leaves both TVs untouched.

### US3 · Scan to type (P2)
Given a supported TV field, when the viewer chooses Type on phone and scans the code, the authorized phone opens that field directly. Type or use keyboard dictation, review, then Send. A second scan, expired code, unauthorized user or field change cannot insert anything.

## Requirements

- FR-001 Bind input to one authorized room and active device. Never replay disconnected input.
- FR-002 Report observed state and preserve offline local control.
- FR-003 Support editable English and Spanish dictation with explicit recording, cancel and commit.
- FR-004 Offer ephemeral QR entry for non-sensitive fields with native keyboard and self-hosted dictation choices. Identify privacy differences.
- FR-005 Exclude typed and spoken content from logs and persistent storage.

## Success criteria

Ten consecutive photo/Home cycles succeed on a physical TV. In 100 mixed commands there are zero duplicate or wrong-room effects. Both languages preserve edited Unicode exactly. Two simultaneous scans yield at most one editor. Every expired or stale submission is rejected.

## Review amendments

- FR-006 Only a currently active search field accepts editing. Reject Send outside that field. Clear uncommitted input on target change and clear displayed text on field exit, even if the same field reopens.
- FR-007 Bind each scan and commit to an authorized principal and current room, device, connection generation and field instance. Expire challenges at 90 seconds and leases at two minutes. Require a fresh scan after a disconnect.

Use unique synthetic markers for typed text, dictated text and audio. Assert zero occurrences in diagnostic output, state broadcasts and persistent artifacts across success, rejection and disconnect. Keep display text only in volatile field state. Phone OS dictation is governed by its provider. Never assume it is offline.

### Local browser milestone
- FR-008 Require a signed-in browser, same-origin writes and expiring sessions. Sign-out invalidates access. Broadcast state changes without input contents.
- FR-009 Pair each simulated TV via a distinct expiring single-use code from the local console. Keep unpaired rooms unavailable.
- FR-010 Render a local QR image for the active search field. Decode it independently and submit from a second browser context. Erase the URL fragment before login and never grant access from a scan alone.

### Speech milestone
FR-011 A signed-in editor explicitly starts English or Spanish dictation. Stop releases the mic before local inference. Only the editor receives the editable result. Send remains a separate gesture. Reject stale leases, unsupported languages, overlong audio and concurrent work. Cancel capture and discard results on navigation, session loss or target change. Never start the microphone from a remote command.

FR-012 In the desktop simulation, a separate TV window must reflect the selected room's state, support arrow keys, Select, Home and Back, preserve focus on return, and show a local picture without uploading it. The TV session alone selects the file. Other sessions must never receive its name or bytes.

FR-013 In the paired TV view, select multiple local images. Photos cycles in selection order. Left and Right change image, Space toggles pause, and Home or Back stops the slideshow. During network loss, Home must immediately hide the photo and latch the launcher until a conscious return to viewing. Never queue old input for reconnect.
