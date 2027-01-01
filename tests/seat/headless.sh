#!/usr/bin/env bash
# Only run this in a disposable CI worker. Ignore inherited display sockets.
set -euo pipefail
unset DISPLAY SWAYSOCK WAYLAND_DISPLAY I3SOCK
export XDG_RUNTIME_DIR
XDG_RUNTIME_DIR=$(mktemp -d)
chmod 700 "$XDG_RUNTIME_DIR"
export WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDERER=pixman WLR_HEADLESS_OUTPUTS=1
cleanup() {
    if [[ -n "${SWAYSOCK:-}" ]]; then swaymsg exit >/dev/null 2>&1 || true; fi
    for child in "${player:-}" "${home:-}" "${wm:-}"; do
        if [[ -n "$child" ]]; then kill "$child" 2>/dev/null || true; fi
    done
}
trap cleanup EXIT
cat > "$XDG_RUNTIME_DIR/config" <<'CONFIG'
output HEADLESS-1 mode 1280x720
default_border none
assign [app_id="^sofahelm-home$"] workspace 1
assign [app_id="^sofahelm-player$"] workspace 2
CONFIG
sway -c "$XDG_RUNTIME_DIR/config" >"$XDG_RUNTIME_DIR/sway.log" 2>&1 &
wm=$!
export SWAYSOCK="$XDG_RUNTIME_DIR/sway-ipc.$UID.$wm.sock"
for _ in {1..100}; do
    if [[ -S "$SWAYSOCK" ]]; then break; fi
    sleep .05
done
if ! [[ -S "$SWAYSOCK" ]]; then cat "$XDG_RUNTIME_DIR/sway.log"; exit 1; fi
wayland=$(find "$XDG_RUNTIME_DIR" -type s -name 'wayland-*' -print -quit)
test -n "$wayland"
export WAYLAND_DISPLAY="${wayland##*/}"
foot --app-id=sofahelm-home sleep 240 &
home=$!
foot --app-id=sofahelm-player sleep 240 &
player=$!
for _ in {1..100}; do
    count=$(swaymsg -r -t get_tree | jq '[..|objects|.app_id?|strings|select(startswith("sofahelm-"))]|length')
    if [[ "$count" = 2 ]]; then break; fi
    sleep .05
done
test "$count" = 2
seat() { "$RUNNER_TEMP/seat" -output HEADLESS-1 "$@"; }
if seat -pid "$player" home; then exit 1; fi
for _ in {1..10}; do
    seat -pid "$home" home
    seat -pid "$player" player
    seat -check -pid "$player" player
done
SOFAHELM_HEADLESS_FIXTURE=yes HOME_PID="$home" PLAYER_PID="$player" \
    go test -count=1 -timeout=30s -v -run '^TestHeadlessRoundTrip$' ./internal/lab
kill "$player"
wait "$player" || true
if seat -pid "$player" player; then exit 1; fi
player=""
seat -pid "$home" home
