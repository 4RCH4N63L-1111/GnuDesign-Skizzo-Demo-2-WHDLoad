#!/bin/bash
# start a private headless sway compositor for test/run.sh (prints its socket)
S=${TMPDIR:-/tmp}/sk2sway; mkdir -p "$S"
cat > "$S/config" <<'C'
output HEADLESS-1 resolution 1920x1080
default_border none
for_window [app_id=".*"] fullscreen enable
C
before=$(ls "$XDG_RUNTIME_DIR" | grep -c '^wayland-[0-9]*$')
WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WAYLAND_DISPLAY= nohup sway -c "$S/config" >"$S/log" 2>&1 &
sleep 2; ls -t "$XDG_RUNTIME_DIR" | grep -m1 '^wayland-[0-9]*$'
