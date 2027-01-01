# Fedora pilot

As a household operator I can reproduce the first endpoint on another existing Fedora GNOME installation without rebuilding the disk.

* Given verified key-based SSH and sudo, apply the inventory twice. The second run must report zero changes. No inventory or secret belongs in Git.
* Given external HDMI at login, show a fullscreen launcher on it. With HDMI absent keep GNOME's default display. Sign in automatically only to a dedicated non-wheel account.
* Allow keyboard selection and an authenticated loopback browser remote. Reject unauthenticated mutations. Opening Viki starts a fixed Firefox kiosk and Home terminates only the owned browser. Verify the visible result independently.
* After reboot require unattended disk unlock, verified host key, automatic graphical session and a fresh remote token. A broken SSH tunnel must leave the keyboard usable.
* No central enrollment, user account login to streaming services, or changes to boot security are implied.
