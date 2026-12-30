#!/usr/bin/env bash
# Start the PC version (scripts/build-mgr.sh pc): the port in a window on Linux, to try it without a PS4.
#   bash scripts/run-pc.sh                      720p
#   bash scripts/run-pc.sh --vfs_overlay=none   without the PS3's movies; any setting of mgr.toml works like this
#
# It reads the game from ~/mgr-build/game (or MGR_GAME), the PS3's buttons from ~/mgr-build/patches and the PS3's movies
# from ~/mgr-build/ps3-movies. Saves, settings and the log (run.log) go to ~/mgr-build/pc (or MGR_PC). It needs a
# desktop: start it outside the build container.
#
# A controller works too (Share, Create or the touch pad = Back). The keyboard: WASD = left stick, arrows = right stick,
# Shift + arrows = D-pad, Space = Cross, Backspace = Circle, L = Square, P = Triangle, 1 and 3 = L1 and R1,
# Q and E = L2 and R2, F and K = L3 and R3, Enter = Start, Tab = Back.
set -euo pipefail
MGR="$HOME/mgr-build"
GAME="${MGR_GAME:-$MGR/game}"
PC="${MGR_PC:-$MGR/pc}"
EXE="$MGR/build-pc/sa2"
[ -x "$EXE" ] || { echo "no $EXE: run scripts/build-mgr.sh pc first" >&2; exit 1; }
[ -f "$GAME/default.xex" ] || { echo "no $GAME/default.xex: the game isn't there" >&2; exit 1; }
mkdir -p "$PC/user"
cd "$PC"
[ ! -f run.log ] || mv run.log run-before.log
echo "log: $PC/run.log"
# A setting may be given only once: yours replaces the one here.
options=()
for option in --game_data_root="$GAME" --user_data_root="$PC/user" --log_file="$PC/run.log" \
    --log_level=info --log_flush_interval=1 --fullscreen=false --sa2_renderer=renut --renut_gpu_backend=vulkan \
    --input_xbox_layout=true --mgr_shared_input=true --mnk_mode=true \
    --sa2_render_height_handheld=720 --sa2_render_height_docked=720 \
    --vfs_patches="$MGR/patches" --vfs_overlay="$MGR/ps3-movies"; do
    case " $* " in *" ${option%%=*}="*) ;; *) options+=("$option") ;; esac
done
exec "$EXE" "${options[@]}" "$@"
