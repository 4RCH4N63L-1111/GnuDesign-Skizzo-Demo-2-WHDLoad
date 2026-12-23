#!/bin/bash
# run.sh NAME SECONDS INTERVAL [fs-uae options...]
# Boots the original disks in DF0:-DF3: (or nothing if ADF="") in FS-UAE and screenshots its window every INTERVAL s.
set -u
name=$1 secs=$2 step=$3; shift 3
here=$(cd "$(dirname "$0")/.." && pwd)
out=${OUT:-${TMPDIR:-/tmp}/sk2test/shots}/$name
base=${BASE:-${TMPDIR:-/tmp}/sk2test/fsuae}
mkdir -p "$out" "$base"; rm -f "$out"/*.png
# ADF unset: original disk in DF0:; ADF set but empty: no floppy (boot from a hard drive in "$@")
floppy=${ADF-"$here/dl/disk/Skizzo2-1.adf"}
fargs=(); [ -n "$floppy" ] && fargs=(--floppy_drive_0="$floppy" --floppy_drive_1="$here/dl/disk/Skizzo2-2.adf" --floppy_drive_2="$here/dl/disk/Skizzo2-3.adf" --floppy_drive_3="$here/dl/disk/Skizzo2-4.adf")
# runs inside a private headless sway (test/sway.sh) so tests do not depend on the
# desktop: WAYLAND_DISPLAY is that compositor's socket
export WAYLAND_DISPLAY=${SWAY_DISPLAY:-wayland-2} SDL_VIDEODRIVER=wayland
fs-uae --base_dir="$base" "${fargs[@]}" \
  --fullscreen=1 --fullscreen_mode=fullscreen-window --automatic_input_grab=0 \
  --initial_input_grab=0 --keep_aspect=1 --video_sync=auto "$@" >"$out/fs-uae.out" 2>&1 &
pid=$!
t=0
while [ $t -lt "$secs" ]; do
  sleep "$step"; t=$((t+step))
  kill -0 $pid 2>/dev/null || { echo "fs-uae exited at ${t}s"; break; }
  grim "$out/$(printf %04d $t).png"
done
kill $pid 2>/dev/null; wait $pid 2>/dev/null
ls "$out" | wc -l
