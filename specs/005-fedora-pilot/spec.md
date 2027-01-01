# Fedora pilot

As a household operator I can reproduce the first endpoint on another existing Fedora GNOME installation without rebuilding the disk.

* Given verified key-based SSH and sudo, apply the inventory twice. The second run must report zero changes. No inventory or secret belongs in Git.
* Given external HDMI at login, show a fullscreen launcher on it. With HDMI absent keep GNOME's default display. Sign in automatically only to a dedicated non-wheel account.
* Allow keyboard selection and an authenticated loopback browser remote. Reject unauthenticated mutations. Opening Viki starts a fixed Firefox kiosk and Home terminates only the owned browser. Verify the visible result independently.
* After reboot require unattended disk unlock, verified host key, automatic graphical session and a fresh remote token. A broken SSH tunnel must leave the keyboard usable.
* No central enrollment, user account login to streaming services, or changes to boot security are implied.

## Enrolled pilot extension

With a private controller explicitly provisioned, scan the visible HDMI code and open the room remote. Reject expired and replayed codes, anonymous commands and unsupported actions. Default to Netflix, offer Viki second and submit a Viki search from the phone and verify the visible result. Launch configured media sites and return Home. Restart the controller and verify a new code works without touching the laptop. Keep simulated agents isolated.

## Physical remote acceptance

- Verify all four directions move focus on Home and Select activates the highlighted app.
- Check direct volume changes without a settings window. Confirm Home retires all browser processes before a new launch.
- Measure actual cursor movement after a mobile swipe. Keep typing and clicks confined to an active browser in the dedicated service.
- On Jellyfin, move through the login controls to Quick Connect. Never approve a login during this test.
- On Netflix, move between profile buttons and across catalog rows. Verify focused links change, then test Select into playback and Select again to pause.

## Home as a digital photo frame

At login and on Home show a local clock and date, a slideshow and rotating pairing code in opposite corners. Select reveals the launcher. The authenticated phone can pause, browse, shuffle or group by capture day. When no source is approved, display local backgrounds. Never expose the Immich credential to the TV, QR or phone. Do not sign out a running personal app to activate a frame upgrade.
