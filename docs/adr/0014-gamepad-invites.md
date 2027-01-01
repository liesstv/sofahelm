# 0014 · Separate player invitations from room control

Accepted for the Fedora pilot.

A guest joining a game needs controller input without access to the TV account, viewing history or photo actions. The host requests a one-time invite for one player. The TV renders the code for 90 seconds. The controller exchanges it for a game-only credential bound to the running Games launch. A new launch gets a new identifier. Leaving Games disconnects gamepads and invalidates the old identifier.

The browser receives standard Linux gamepads. A restricted service owns the virtual input device. It accepts four controller positions and a fixed bitmask over a local socket. It has no general key injection API. The phone sends complete snapshots including periodic refreshes. Missing refreshes release held buttons before removing the device. Physical gamepads retain their native connections.

Games choose their own mappings and maximum player counts. Confirm compatibility in each emulator. Do not put game URLs, account credentials, guest tickets or controller addresses in logs.
