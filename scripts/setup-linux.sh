#!/usr/bin/env bash
# One-time set-up of everything scripts/build-mgr.sh needs, on Ubuntu 24.04 (a PC, WSL 2 or an ubuntu:24.04 container):
#   sudo bash scripts/setup-linux.sh packages   the tools: clang 21, CMake, ..., PacBrew's OpenOrbis toolchain
#   bash scripts/setup-linux.sh                 ps4-kit (this repo's copy) with its libraries, and the port's sources with
#                                               this repo's patch
#
# Needs no game files. Run it again any time: it skips what is there, and when patches/mgr-ps4.patch has changed it
# replaces the old patch in the sources. It writes to:
#   /opt/pacbrew, /etc/pacman.conf, /etc/apt      (packages)
#   ~/ps4-kit, ~/ps4kit-build, ~/mgr-build/src    (the second command, about 2.5 GB)
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"

packages() {
    [ "$(id -u)" = 0 ] || { echo "run this step with sudo" >&2; exit 1; }
    command -v apt-get >/dev/null || { echo "this step is for Ubuntu or Debian; elsewhere use an ubuntu:24.04 container" >&2; exit 1; }
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install -y --no-install-recommends ca-certificates curl
    if ! apt-cache policy clang-21 | grep -q 'Candidate: [0-9]'; then
        . /etc/os-release
        install -d /etc/apt/keyrings
        curl -fsSL https://apt.llvm.org/llvm-snapshot.gpg.key -o /etc/apt/keyrings/llvm.asc
        echo "deb [signed-by=/etc/apt/keyrings/llvm.asc] https://apt.llvm.org/$VERSION_CODENAME/ llvm-toolchain-$VERSION_CODENAME-21 main" \
            > /etc/apt/sources.list.d/llvm-21.list
        apt-get update
    fi
    apt-get install -y --no-install-recommends clang-21 lld-21 llvm-21 cmake ninja-build git rsync xz-utils python3 \
        python3-pil python3-venv pkg-config libwayland-dev libx11-xcb-dev libxau-dev libxcb1-dev libxdmcp-dev \
        glslang-tools bison flex pacman-package-manager
    # The PC version's window and sound (build-mgr.sh pc).
    apt-get install -y --no-install-recommends libxext-dev libxrandr-dev libxcursor-dev libxi-dev libxss-dev \
        libxfixes-dev libxtst-dev libxkbcommon-dev libasound2-dev libpulse-dev
    # PacBrew's repository, as its README sets it up.
    grep -q '^\[pacbrew\]' /etc/pacman.conf || printf '\n[pacbrew]\nSigLevel = Optional TrustAll\nServer = %s\n' \
        https://pacman.mydedibox.fr/pacbrew/packages/ >> /etc/pacman.conf
    pacman -Sy
    pacman -S --noconfirm --needed ps4-openorbis ps4-openorbis-zlib
}

kit() {
    local kit="$HOME/ps4-kit" psb="$HOME/ps4kit-build" zlib=/opt/pacbrew/ps4/openorbis/usr/lib/libz.a mesa series
    [ -f "$zlib" ] || { echo "run 'sudo bash $0 packages' first" >&2; exit 1; }
    if [ -d "$kit/.git" ]; then  # a clone. An earlier version of this script made one: it becomes a plain folder
        if [ "$(git -C "$kit" rev-parse --short=7 HEAD)" != 6a80791 ] ||
            ! git -C "$kit" -c core.fileMode=false diff --quiet HEAD ||
            [ -n "$(git -C "$kit" ls-files --others -- gpu/mesa-patches)" ]; then
            echo "$kit is a clone with other work in it: move it away and run this again" >&2
            exit 1
        fi
        mv "$kit/.git" "$kit/.git-before"
    fi
    # Only what differs is written, so nothing compiles again without need.
    rsync -rc --exclude=/gpu/mesa-patches "$REPO/ps4-kit/" "$kit/"
    mkdir -p "$kit/gpu/mesa-patches"
    rsync -rc --delete "$REPO/ps4-kit/gpu/mesa-patches/" "$kit/gpu/mesa-patches/"
    # Its scripts call each other directly. A clone or a Windows folder may not have the executable bit.
    find "$kit" -name "*.sh" -exec chmod +x {} +
    chmod +x "$kit"/toolchain/bin/*
    mkdir -p "$psb"/{src,build,out,logs,oelf,host-tools/bin}
    # The kit's own seed-build-tree.sh copies these libraries from another port's build tree. This port needs only
    # libc++ (from source), zlib (PacBrew's) and Mesa (from source).
    [ -f "$psb/sysroot/lib/libc++.a" ] || bash "$kit/toolchain/build-libcxx.sh"
    cp "$zlib" "$psb/sysroot/lib/"
    mesa="$psb/src/mesa"
    if [ ! -d "$mesa/.git" ]; then  # build-mesa.sh would clone the whole history: 1 GB
        rm -rf "$mesa.new"
        git clone -q --depth 1 --branch mesa-26.0.8 -c advice.detachedHead=false \
            https://gitlab.freedesktop.org/mesa/mesa.git "$mesa.new"
        mv "$mesa.new" "$mesa"
    fi
    # The kit's patches, on a branch named after them. A tree with other patches gets a new branch.
    series="ps4-kit-$(cat "$kit"/gpu/mesa-patches/*.patch | sha1sum | cut -c1-12)"
    if [ "$(git -C "$mesa" branch --show-current)" != "$series" ]; then
        set -- git -C "$mesa" -c user.name=ps4-kit -c user.email=ps4-kit@localhost
        "$@" am --abort 2>/dev/null || true  # an update that was interrupted
        "$@" switch -q -C "$series.new" mesa-26.0.8
        "$@" am -q "$kit"/gpu/mesa-patches/*.patch
        "$@" branch -M "$series"
    fi
    bash "$kit/gpu/build-mesa.sh"
}

sources() {
    local src="$HOME/mgr-build/src" patch="$REPO/patches/mgr-ps4.patch" applied old f
    mkdir -p "$src"
    [ -d "$src/mgr-nx-deko" ] || git clone -q https://github.com/tuancapoo/mgr-nx-deko "$src/mgr-nx-deko"
    applied="$src/mgr-nx-deko/.git/mgr-ps4.patch"  # the patch these sources have
    if ! cmp -s "$patch" "$applied"; then
        cd "$src/mgr-nx-deko"
        # Before anything is touched: does the new patch fit the version it is made for?
        GIT_INDEX_FILE="$applied.index" git read-tree d4bc16e
        GIT_INDEX_FILE="$applied.index" git apply --cached --check "$patch"
        rm "$applied.index"
        old="$(mktemp -d)"
        trap '' INT TERM HUP  # one patch out, the other in: not to be left halfway
        if [ -f "$applied" ]; then
            git apply --numstat "$applied" | cut -f3 | while read -r f; do
                [ ! -f "$f" ] || cp -p --parents "$f" "$old"
            done
            git apply --whitespace=nowarn -R "$applied"
            rm "$applied"
        else
            git switch -q ps4 2>/dev/null || git switch -q -c ps4 d4bc16e
        fi
        git apply --whitespace=nowarn "$patch"
        cp "$patch" "$applied"
        trap - INT TERM HUP
        # What is the same in both patches keeps its date: the next build compiles only what changed.
        (cd "$old" && find . -type f) | while read -r f; do
            ! cmp -s "$old/$f" "$f" || touch -r "$old/$f" "$f"
        done
        rm -rf "$old"
        cd - >/dev/null
    fi
    [ -d "$src/rexglue-sdk" ] || git clone -q https://github.com/rexglue/rexglue-sdk "$src/rexglue-sdk"
    git -C "$src/rexglue-sdk" -c advice.detachedHead=false checkout -q c94f5eb
    git -C "$src/rexglue-sdk" submodule update -q --init --recursive --depth 1
    [ -d "$src/dxc-bin" ] || git clone -q https://github.com/renderbag/dxc-bin "$src/dxc-bin"
    git -C "$src/dxc-bin" -c advice.detachedHead=false checkout -q 737ac9f
}

case "${1:-}" in
packages) packages ;;
"") kit; sources; echo "ready: next, bash scripts/build-mgr.sh host" ;;
*) echo "usage: $0 [packages]" >&2; exit 2 ;;
esac
