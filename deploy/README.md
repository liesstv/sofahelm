# Fedora GNOME hardware pilot

Run from an Ansible control machine. Use a fresh dedicated TV endpoint with GDM, SSH already limited to your management network, a verified host key and working public key sudo account. Verify a second independent key login before enabling the optional password restriction. Keep private inventory outside the repository.

```ini
[living]
pilot ansible_host=tv.example.invalid ansible_user=operator sofahelm_hostname=sofahelm-living ansible_ssh_private_key_file=/absolute/path/to/key
```

Optional inventory group variables include a list of absolute controller paths in `sofahelm_public_keys` and boolean `sofahelm_key_verified`. The existing administrator home must have an initialized .ssh directory. Reserve the name sofahelm for a new locked unprivileged account. This playbook changes GDM automatic login and lid behavior on AC. Physical access gives desktop access. Keep the laptop ventilated.

```sh
ansible-playbook -i /private/inventory deploy/fedora.yml -K --limit pilot
ansible-playbook -i /private/inventory deploy/fedora.yml -K --limit pilot
```

Expect zero changes on repeat. Review package health and reboot separately. Confirm the graphical login and inspect the user service with systemctl --user status sofahelm. On the controller use a trusted private terminal to open an SSH tunnel with local forwarding 127.0.0.1:18746 to 127.0.0.1:18746 on the laptop. Read the private file /run/user/UID/sofahelm.url as the TV user and open its link locally. Never share it or forward the port on other interfaces. Reopen the link after a page reload. The remote sends commands only. Acknowledgement does not prove playback.

To return to manual login, set AutomaticLoginEnable=False in /etc/gdm/custom.conf, remove the SofaHelm autostart entry and lid drop-in, then reboot when safe. Disconnect HDMI before boot to use the internal screen. Preserve the administrator account and SSH access.

After deployment run `ansible-playbook -i /private/inventory deploy/verify.yml -K --limit pilot` to check the running session. For an attended maintenance window after updates, adding `-e sofahelm_reboot=true` requests a reboot before the checks. Confirm console access, AC power and a tested recovery method first. Do not reboot during a package transaction.

## Private phone control with one enrolled room

Use a dedicated Debian guest with python3-aiohttp and a private TLS reverse proxy. Permit TCP 8080 only from the proxy before starting the controller. Enable WebSocket upgrades, force HTTPS and restrict the host to home networks. The guest trusts its proxy. No public ingress or public runner is needed.

Copy hub.py, approvals.py, identity.py, kids.py, photos.py, phone.html, sofahelm-hub.service and install-hub.sh together. Run `sh install-hub.sh` as root in that directory. The script preserves the 48-byte random room secret on upgrades. Transfer /etc/sofahelm.key through an authenticated private channel to the endpoint after account creation, owner root, group sofahelm, mode 0640. Never put its value in inventory, command arguments or logs. Configure the private inventory before applying the endpoint again.

```yaml
sofahelm_sites:
  Hub: https://remote.example.invalid
  Jellyfin: https://media.example.invalid
  Photos: https://photos.example.invalid
  Watch: https://watch.example.invalid
  Games: https://games.example.invalid
```

Restart the graphical user service after updates. The endpoint initiates /agent over WSS and retries after outages. Scan the launcher QR to open the mobile remote. The fragment is consumed once and expires within two minutes. Anyone who can see the code can pair. Up to eight sessions last eight hours each. Restarting the hub revokes them. The unpaired URL alone grants no control. For a lost device credential replace the key on both sides and restart both services.

Use the phone keyboard microphone or type, review the query and press Search on TV. Netflix is the default. Select Viki for the secondary service. The submitted search goes to the selected provider and can appear in browser history. Photos opens the configured web app. Authentication and album selection remain local to that app. The TV acknowledges app dispatch, not playback. Run `python3 -m unittest test_hub` in this directory for the isolated pairing and command test.

## Phone navigation

Launching a site switches the paired phone to Remote. Apps returns to the app list without closing the site. Home stops the active browser service. On the launcher, arrows move the highlighted button and Select activates it. Next and Previous use browser tab order. Volume and mute use the GNOME media keys.

The GNOME session requires Mutter remote desktop input and AT-SPI accessibility. The agent checks the active window against the player service’s main PID or its dedicated cgroup before sending browser input. Touchpad gestures use relative motion. Tap for a left click. Send text inserts printable characters into the focused field. Never send passwords, codes or payment data through this tool. Use the service's own authentication flow.

Netflix catalog navigation uses visible carousel links. Select opens the focused title and looks for the Play link inside its details dialog. The player retains normal Enter behavior. Netflix markup and accessibility vary across releases. Jellyfin search requires an authenticated library session. Its sign-in screen uses form order for Up and Down. The optional inventory variable sofahelm_firefox_profile is the existing dedicated profile directory name inside the TV user's Firefox configuration. The playbook suppresses startup recovery prompts for that profile and changes browser shutdown to allow child processes to exit cleanly.

### Couch layout and volume

With Watch configured, the 1080p pilot uses a three-column launcher with large app tiles and a lower row of audio controls. Set the optional inventory variable `sofahelm_browser_scale` to a string such as `"1.5"` for the dedicated Firefox profile. The scale applies on the next Firefox start and leaves the phone and HDMI resolution unchanged. Website layouts can respond differently to the reduced CSS viewport.

Volume and mute use GNOME media keys to show the shell's native volume bar above fullscreen video. While testing with USB capture equipment, check the default sink with wpctl. A capture device may take priority over the laptop speakers. Use the TV account to select the built-in analog sink until the television is connected.

### Watch and Immich

Watch, Photos (Immich), Games and Jellyfin share the owner Chromium profile for Zitadel single sign-on. Lingopie has its own saved Chromium profile. Netflix and Viki keep the legacy Firefox profile. Choose **Open a guest session** to use a temporary profile instead. Switching users closes the current browser. A provider can still require a fresh sign-in.

Use the remote touchpad to select the identity provider. In Immich choose the configured OAuth sign-in button. Enter your login name using the TV text field. If your provider offers a passkey, choose the phone or another device in the browser prompt. Use Bluetooth and the phone camera to complete the browser's challenge. This QR is separate from room pairing. The remote does not relay passkeys or sign-in codes. Support depends on the browser, phone and identity provider.

When Immich opens, the launcher checks for its English version announcement during the first few minutes. It requires the active player process, the configured Photos HTTPS origin, the specific version heading, a Release notes link and a visible Acknowledge button in the same dialog. Other dialogs remain interactive. This does not change server update settings.

### Photo frame

Home starts a 30-second slideshow. The clock uses the laptop timezone. Scan the corner QR to pair a phone. Select or click anywhere to show the app launcher. On the frame, Left and Right browse and Space pauses. The phone offers sequence, shuffle and capture-day groups.

Under **Home → Photo frame → Frame settings**, choose Photos only, Photos and videos (the default), or Videos only. Mixed mode requests a muted video after 8–12 new photos. Clips end after about 20 seconds or at the end of the video, whichever comes first. **Play current video with sound** starts the current clip over without the preview limit. Everyone paired with the TV can request this. Previous and Next navigate slides, including videos.

The TV uses GStreamer playbin with gtk4paintablesink and the installed system codecs. Enable Immich video playback for the frame key and use a compatible transcode such as H.264/AAC MP4. The controller relays byte ranges to the authenticated TV for recently issued video previews. It keeps up to 16 grants for an hour and rechecks asset visibility. It stores no video files. Unsupported clips are skipped. Both the TV and paired phone controls can expose private memories to others in the room.

The upper-left caption shows the Immich location and local photo date when available. It omits missing fields. Immich may estimate the date for images without camera metadata. Only the authenticated TV receives the caption. Coordinates and filenames are excluded.

For a private collection, configure /etc/sofahelm-frame.json on the controller only. Set owner root, group sofahelm and mode 0640. Supply an HTTPS Immich base URL as `url`, a read-only Immich API credential as `key` and exactly one `source`. Use an approved album UUID, `favorites`, or explicitly opt into `timeline`. Never commit this file. Set `"mode": "Shuffle"` to start in shuffle mode. Timeline shuffle samples 100 random images per batch, skips likely screenshots and small images, and keeps one per capture day. These filters can miss sensitive photos. The clock stays visible while waiting for the first preview. Later fetch failures leave the last photo on screen. The frame never uses personal browser cookies.

The hub serves previews only to the authenticated room agent. Hidden, archived, offline and trashed items are skipped. Library modes use a batch of up to 300 assets per type. Album membership is refreshed at least every 15 minutes when requested. The endpoint keeps up to five rendered frames in memory. Close and restart the endpoint to clear history after changing the authorized source. Capture-day grouping uses local photo dates, without face recognition or external inference.

### Watch navigation

Watch uses the top edge of each card to identify rows. Left and Right stay in the row. Up and Down choose the closest column in the adjacent row, including offscreen cards. To check navigation, move down across a viewport boundary, reverse direction and confirm focus returns to the same card. Check a short final row and the top navigation links as well.

### Recent and search

Recent lists up to 30 items in the TV account's local state directory. Paired phones share this room history. Jellyfin contributes its English Continue Watching shelf. Refresh from Jellyfin opens it on the TV. Netflix, Viki and Watch contribute new playback when the browser exposes a playing media session with a supported same-site link and title. The provider controls resume position and may require sign-in or profile selection. Private browser exit does not erase room history. Remove the TV account's ~/.local/state/sofahelm/recent.json while the launcher is stopped to clear the list.

Search shows a pending message immediately. Jellyfin results open a details page. Netflix and Viki acknowledge launch only. Existing phone pairings use keyed digests in a private runtime directory for up to eight hours. Restarting the controller preserves them. Stopping it or rebooting the host clears them.

The remote sends a heartbeat every 20 seconds while visible. After 90 seconds without a heartbeat or command, the agent requests a pairing window over the active app. Returning to a valid remote or scanning the QR dismisses the window. A locked phone can trigger recovery. Reload an already open remote after upgrading the phone UI.

Run `python3 tests/pilot_phone.py` from the repository root with Playwright Chromium installed to test search, recent titles and a burst of directional commands against a simulated controller.

### Frame actions

The optional controller-only file `/etc/sofahelm-frame-write.key` must contain a separate Immich key with asset.update for the same owner as the frame. Set root ownership, group sofahelm and mode 0640. Every paired remote can favorite or archive the displayed asset. Favorite adds it to Immich Favorites. Archive removes it from the main timeline across devices. Restore it in Immich Archive. The confirmation expires after 25 seconds, is bound to the paired session and fails if the displayed photo changes. No asset identifier is sent to the phone.

### Seeking

Tap either 10-second button to skip. Hold for 450 ms or tap Scrub to fetch the managed browser's media position. Drag to a time, then tap Seek. The controller rejects a changed track. Netflix, Jellyfin, Viki and Watch depend on the browser exposing a seekable MPRIS session. Live streams, ads or restricted players may lack a duration or disable seeking. Netflix also accepts arrow-key skips while its player is open.

Viki's English video-quality status message is closed only on its video page. Display protection and resolution limits remain in effect.

### Games

Configure Games as an HTTPS site in the private inventory. Open Games, then choose **Play here** to use the host phone. **Invite player** shows a single-use TV QR that is valid for 90 seconds. Inviting also connects the host pad. The first slot is reserved for a paired host. Guests use slots 2–4 even when they connect first. Repeat for each guest. A guest can send gamepad input only for this Games session. The phone bridge supports four simultaneous slots. The browser and game determine player order and controller limits. Press a face button to let the browser detect each pad.

For USB, plug in a controller and tap **Controllers → Refresh**. For Bluetooth, put one gamepad in pairing mode, tap **Scan Bluetooth**, select the matching device and repeat. The picker filters for gamepad or joystick devices. Pairing methods requiring a PIN may need the desktop.

The bridge accepts a fixed button mask via a TV-group-only local socket. It emits gamepad events and releases buttons after 800 ms without input. The bridge removes devices after five seconds of silence or on an explicit disconnect. Phones retry dropped connections and the hub holds the same slot for 20 seconds in the current game. Device access stays in the system service. The browser and launcher cannot write to /dev/uinput directly.

Run `python3 tests/pilot_gamepad.py` from the repository root with Playwright Chromium installed for the phone layout and guest tests.

### Phone approval and idle display

Install python3-jwt and python3-cryptography on the hub. Register a confidential Zitadel web client using the authorization code grant, Basic client authentication, RS256 and an exact HTTPS callback at /oidc/callback. Set /etc/sofahelm-oidc.json to root:sofahelm mode 0640 with issuer (no trailing slash), redirect (full callback URL), client, secret and members. The members object maps stable Zitadel subject IDs to objects with name and role. Only the owner role can approve existing saved sessions. Do not assign this role to users who should not share the same TV accounts. Without configuration, guest pairing remains available.

An owner tapping a saved app or Resume on a signed-in remote opens it directly. Requests from other phones or the TV still prompt for approval.

Scan the room code and choose Sign in with Zitadel. Remembered browsers skip the chooser on future scans for up to 90 days. Sign out revokes that device on the hub. In allowlist mode, removing a subject from members withdraws profile access. The room still requires pairing independently. Approval prompts last 45 seconds. Sign-out does not close a running TV app.

Kids opens a temporary picker without signing out. Its optional /etc/sofahelm-kids.json maps opaque IDs to objects with app, title, rating and route. See kids.py for accepted routes and ratings. The list is a snapshot. This UI does not restrict the underlying account, recommendations or other remotes. The TV shows up to twelve titles. Games opens the full RomM library. No child content controls are implied.

After 90 seconds without phone activity the TV can cover an app with the photo frame. **Resume app** returns to the existing window and requests approval for saved profiles only when the caller lacks owner access. Supported players pause and resume only if previously playing. Home closes the browser.

Frame settings persist per TV. Optional house data comes from the separate house.py timer. Keep Home Assistant credentials readable only by its service account. Solar value estimates gross generation at $0.192 per kWh. Actual bill savings depend on consumption and export credits.

### Optional owner sign-in assistance

Add a login field to the authorized owner in the private controller config. The TV receives it only for approved launches. A short-lived helper scoped to the configured HTTPS issuer fills an empty loginName field and submits Continue. Identity confirmation and passkeys remain with Zitadel. The owner Chromium profile reuses the existing Games data directory. A provider may require a new login even with shared cookies. Keep the TV account and the controller configuration private.

Point Lingopie at the signed-in catalog route for the desired language. The bundled extension gives non-focusable show cards keyboard navigation. The Games helper dismisses recognized RomM version banners. GNOME shortcut inhibition is denied in the TV session.

### Photo review

Create a private Immich album and an API key with only albumAsset.create. Store the album UUID as album and the credential as key in /etc/sofahelm-review.json on the controller, owner root, group sofahelm, mode 0640. Recommend deletion adds the current verified frame asset to that album. It does not change the asset visibility or delete anything. Repeated recommendations are safe. Removing a photo from the album removes the recommendation.

### Room setup and optional services

Set household to true in the private OIDC config only when every interactive
account at the issuer may use the remote, including test accounts. Unlisted
subjects get the member role. Choose my apps stores hidden button names per
profile. A default hidden list in the member record applies until first save.
Button visibility is a preference and does not authorize or block a service.

Add Music as the full Jellyfin web library URL with the music topParentId,
collectionType=music and tab=5 for Songs. Music and Prime Video use the owner
Chromium storage. Amazon authentication is separate from Zitadel. Set Prime
to the Prime Video site and Nebula to its /login/scan route. Nebula uses a
dedicated saved profile. Keep account secrets out of inventories.

Jellyfin and Music must use the same scheme, hostname and port to reuse
the TV login. Opening Jellyfin on the TV requests owner approval. The
signed-in owner can launch directly from the remote. Guest sessions stay
isolated. The phone and TV have separate browser sessions.

For album selection, supply a private /etc/sofahelm-music.json on the hub
with a server ID under "server" and an "albums" object mapping each 32-digit
lowercase hexadecimal album ID to an object with "name" and "artist" strings.
Refresh this snapshot after library changes. Show photos keeps Music running
and leaves the remote transport buttons assigned to the music queue.

Channel surf is available to the owner. It rotates services using links in
the room history plus an optional list of Jellyfin movies stored as
/etc/sofahelm-channels.json. Each entry has app, title and route. Jellyfin
routes use the same validation as the Kids catalog. Previous revisits the
preceding pick. Each profile retains keyed hashes of its last 30 picks across
restarts. Exhausted services are skipped until the title pool runs out or a
pick ages out. A service may still require choosing a viewer or pressing Play.

On the host gamepad, Controllers and browser Back release held inputs while
retaining the player's slot. Use Invite player for a separate controller-only
QR. Invited phones cannot access the host's pairing key.

The frame defaults to 306-pixel pairing codes. Photo motion pans wide
panoramas and gently zooms every third ordinary slide. The photo renderer
keeps status and pairing overlays stationary.

### Provider accounts

Configure AmazonMusic with https://music.amazon.com/ in sofahelm_sites.
The phone's Sign-in accounts panel stores one email per signed-in profile
and provider in the private controller database. Amazon applies to Prime
Video and Amazon Music. Zitadel applies to Games, Immich, Watch and both
Jellyfin buttons. Save an empty email for manual input. Changing the hint
doesn't sign out an existing session or grant access to the owner's browser.
Other members open these apps in temporary sessions. Guests can choose the
temporary session from the approval dialog.

On the email-only Amazon sign-in page the helper enters a saved address and
clicks Continue once. If Amazon offers Sign in with a passkey, the helper selects it once. Complete
any passkey prompt on your device. Never send passwords through TV text input.

### Optional TV cameras

Set sofahelm_cameras to true on the Fedora endpoint. Reload the user
systemd manager and start sofahelm-view.service for an existing session.
Signed-in members can select All cameras for a labeled overview or open
a single camera. A green dot indicates a recent frame and amber indicates
a waiting feed. The overview resumes after a ring if time remains.
Members can show a view for five minutes or dismiss
it early. A new ring replaces the view for 25 seconds, including when
guests are watching. Phones never receive the feed. The TV window does
not stop the underlying player.

Install python3-aiohttp, python3-av and python3-pil on the controller.
Use a dedicated sofahelm-camera system user and private group, plus a
sofahelm-view group shared with the hub user. Install camera_reader.py in
/opt/sofahelm and sofahelm-camera.service in /etc/systemd/system. Configure
/etc/sofahelm-camera.json as root:sofahelm-camera mode 0640. It takes a
local HTTPS console url, pin (SHA-256 certificate fingerprint in hex without
separators), username, password, names (array of allowed camera names)
and bell (the doorbell name). Use a read-only account. After verifying a
console certificate renewal, update the pin. Enable the service and restart
the hub to pick up group membership.

The adapter polls Protect for changes in lastRing every two seconds. It
opens a local RTSP video stream only while requested or ringing, or fetches
snapshots for cameras without streaming enabled. RTSP uses TCP port 7447
on the trusted LAN without encryption. No audio or recordings are stored.

An optional /etc/sofahelm-nebula.json catalog adds public Featured picks
without requiring viewing history. Supply a JSON list of objects with app
"Nebula", a title and a relative /videos/slug route. Refresh the snapshot
when the selection ages. The picker chooses among services with eligible
titles before selecting an individual title. Hidden services stay excluded.
Prime Video contributes recently played detail links when the browser exposes
them. Prime may require a separate Play selection.

Set `sofahelm_hdmi_scale: 2` for a 4K HDMI display with a 1920 × 1080 logical desktop. The default is 1. The launcher applies the scale when HDMI is connected and demo mirroring is off.

### Additional rooms

Run one controller process per endpoint. A second endpoint connected to the
same controller disconnects the first. For a room mounted at `/living/`:

* Set `SOFAHELM_BASE_PATH=/living`, a dedicated `SOFAHELM_PORT`, a unique
  `SOFAHELM_KEY_FILE`, and a distinct systemd `RuntimeDirectory` for pairing.
  Install that room's key as `/etc/sofahelm.key` on its TV only.
* Proxy the entire prefix, including WebSockets, to that listener. Strip the
  prefix on forwarding. Apply the same private access restrictions as the
  original route and limit the listener to the reverse proxy.
* Register the additional `/living/oidc/callback` URL on the household client.
  Set the endpoint Hub URL to the HTTPS origin followed by `/living` without
  a trailing slash. On the same origin, sign-in and account preferences are
  shared. Each room has its own phone pairing and selected app.
* For cameras, run a separate adapter and use the same room-specific
  `SOFAHELM_CAMERA_SOCKET` in that adapter and controller. Use separate
  runtime directories to keep camera selection private to each room.
