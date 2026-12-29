<p align="center">
  <img src="docs/images/banner.png" alt="Metal Gear Rising: Revengeance, Xbox 360 recomp for PS4" width="100%">
</p>

<p align="center">
  <a href="https://github.com/iHaiDeeZ/MGR-PS4/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/iHaiDeeZ/MGR-PS4?label=release&color=ff4a45"></a>
  <img alt="PS4 homebrew" src="https://img.shields.io/badge/PS4-homebrew-1f5fd6">
  <img alt="Xbox 360 recomp" src="https://img.shields.io/badge/Xbox%20360-static%20recomp-107c10">
  <img alt="Vulkan on Mesa RADV" src="https://img.shields.io/badge/Vulkan-Mesa%20RADV-d64545">
  <a href="LICENSE"><img alt="GPL-3.0" src="https://img.shields.io/badge/license-GPL--3.0-ffc46b"></a>
  <a href="https://discord.gg/fqjMs9gDJh"><img alt="Discord" src="https://img.shields.io/badge/Discord-join-5865f2?logo=discord&logoColor=white"></a>
</p>

<h3 align="center">Metal Gear Rising: Revengeance, recompiled to run natively on the PS4.</h3>

<p align="center">
  <a href="https://github.com/iHaiDeeZ/MGR-PS4/releases/latest"><b>⬇ Get the latest release</b></a> ·
  <a href="#getting-started">Getting started</a> ·
  <a href="#controls">Controls</a> ·
  <a href="#the-ps3s-buttons-and-movies">PS3 buttons and movies</a> ·
  <a href="#settings">Settings</a> ·
  <a href="#faq">FAQ</a> ·
  <a href="https://discord.gg/fqjMs9gDJh">Discord</a> ·
  <a href="CREDITS.md">Credits</a>
</p>

---

## Overview

MGR-PS4 brings [mgr-nx-deko](https://github.com/tuancapoo/mgr-nx-deko), tuancapoo's native Switch port of the Xbox 360
version of **Metal Gear Rising: Revengeance** (PlatinumGames, 2013), to jailbroken PS4 consoles. There's no emulator:
the PowerPC code of the game's `default.xex` is statically recompiled to C++ by
[ReXGlue](https://github.com/rexglue/rexglue-sdk) on your PC and compiled for the PS4's CPU. The game's Direct3D calls
are drawn by the Renut renderer through plume's **Vulkan** back end, on Mesa's RADV driver adapted to the PS4's AMD
GPU.

It's a full x86-64 conversion: none of the Switch port's ARM code (fiber assembly, fault decoding, NEON rewrites) is
carried over. The PS4 runs the SDK's x86-64 paths, built for its Jaguar CPU, with a PS4 platform layer of its own.

It installs as an app on the home screen and plays with a DualShock 4, like any other PS4 game: no menu of the port's
own, no overlays. If you also own the **PS3 version**, its **PlayStation button pictures** and its **sharper movies**
can go in, made from your own copy.

**You bring your own game.** Nothing copyrighted is in this repository or its releases: no game code, art or sound.
The package you build holds code made from your `default.xex`, so it's for your console only.

## Highlights

**The whole game, natively**
- The game's PowerPC code recompiled ahead of time and built for the PS4's Jaguar cores: no interpreter, no JIT.
- Upstream's optimised code generation (guest registers as C++ locals, constants folded from read-only data),
  without its ARM-only rewrites.
- PowerPC's fused multiply-adds as a multiply and an add: the Jaguar has no FMA unit, and the software `fma` took a
  third of the game's audio thread.
- The game's 1,202 shaders translated to SPIR-V when you build, from your own `data000.cpk`.
- Sound at 48 kHz (the game's 5.1 folded to stereo) and rumble on the DualShock 4.
- The game's own saves, kept in `/data/MGR/mgr` across updates.

**Sharp and smooth**
- Rendered at a fixed **720p**, the game's own resolution, and scaled to the TV's 1080p with **FSR 1** (AMD's EASU +
  RCAS). 1080p is a [setting](#settings).
- The goal is a **locked 60**. The log counts every late frame, so each version can be compared with the last.
- Menus at 60 fps, gameplay at 47 to 60 in the tests so far. Real-time cutscenes run at 30, as the game sets them.
- The 360's clock on the PS4's time stamp counter (since v00.09): the game runs at its normal speed, with no frame
  skipping.

**At home on a PlayStation**
- The PS3 version's button pictures and controller screens in all 7 languages, from your own PS3 copy, built into your
  package.
- The PS3 version's movies (1280x720 at about three times the bit rate, not 1024x576), read from a folder of their own.
- Your copy of the game on the console stays as it is with both.

**When something goes wrong**
- A log for every session, ps4-kit's boot trace and its crash log (with the crashing thread's stack) in `/data/MGR/`.
- In the log: the late frames, the game's long waits and a check of its clock. For developers, a frame counter and an
  8-second CPU profile of every thread.

## Status

| | |
|---|---|
| Boots, menus, title, gameplay | yes |
| Frame rate | menus 60; gameplay 47-60 fps (v00.07, rendering at 1080p); real-time cutscenes 30, the game's own |
| Game speed | v00.07 and v00.08 ran too fast at high frame rates: fixed in v00.09, **not confirmed on a console yet** |
| Story movies | stalled and started again in v00.07 and v00.08 (the same cause): fixed in v00.09, **not confirmed yet** |
| PS3 buttons and movies | the buttons are right in the PC version; **neither is tried on a console yet** |
| Tested on | one PS4 with GoldHEN |

## Getting started

**You need:** a jailbroken PS4 with **GoldHEN** and an FTP connection to it; a PC with **Linux** or Windows with
**WSL 2** (Ubuntu 24.04, 16 GB of RAM, about 20 GB free); and your **own** copy of **Metal Gear Rising:
Revengeance** for Xbox 360, *Metal Gear Rising - Revengeance (USA, Europe) (En,Ja,Fr,De,Es,It,Pt)*, as a disc image or
extracted.

Its `default.xex` must have SHA-1 `2dffd4d46e727d4a64c331d54251c4d9a0a26edf` (title `4B4E080A`, version 0.0.0.4): the
code generator's configuration is made for that file. Other versions aren't supported.

> **Note:** the build also needs **[ps4-kit](https://github.com/iHaiDeeZ/ps4-kit)**, the shared PS4 base of these ports
> (toolchain setup, runtime, Mesa RADV for the PS4, VideoOut swapchain, packaging). The set-up script gets the version
> this release was built with, [`6a80791`](https://github.com/iHaiDeeZ/ps4-kit/commit/6a80791).

### Building the package

1. Set up the tools and the sources, from this repository's folder in Ubuntu (WSL or a PC):

   ```bash
   sudo bash scripts/setup-linux.sh packages
   ```

   ```bash
   bash scripts/setup-linux.sh
   ```

   The first command installs clang 21 (from [apt.llvm.org](https://apt.llvm.org)), the build tools and the
   [PacBrew](https://github.com/PacBrew) OpenOrbis toolchain. The second gets ps4-kit and builds its libraries, and gets
   the port's sources with this repository's patch. **On another Linux**, use an Ubuntu container (below).

2. Extract your disc into `~/mgr-build/game` with upstream's extractor (or any tool that leaves `default.xex` and
   `media/` there):

   ```bash
   python3 ~/mgr-build/src/mgr-nx-deko/tools/extract_iso.py "/path/to/your.iso" -o ~/mgr-build/game
   ```

3. If you have the PS3 version, make its button pictures ready (see
   [The PS3's buttons and movies](#the-ps3s-buttons-and-movies)).

4. Build, from this repository's folder:

   ```bash
   bash scripts/build-mgr.sh host
   MGR_FLAVOR=optimised bash scripts/build-mgr.sh codegen
   bash scripts/build-mgr.sh shaders
   bash scripts/build-mgr.sh app
   MGR_VERSION=00.10 bash scripts/build-mgr.sh pkg
   ```

   `host` builds the code generator and the shader translator, `codegen` writes the game's C++ from your
   `default.xex`, `shaders` translates the shaders of your `data000.cpk`, `app` compiles the eboot (about 1.5 GB of
   RAM per compile job) and `pkg` makes **`out/MGR-v00.10.pkg`** (title ID `MGRR00001`, about 115 MB: the game's
   files aren't in it, but for the button pictures if you made them).

5. Copy your game (`default.xex` and `media/`, 7.3 GB) to the console's `/data/MGR/game_root`, with GoldHEN's FTP server
   on. From Linux:

   ```bash
   python3 scripts/upload-data.py ~/mgr-build/game --host YOUR_PS4_IP
   ```

   With WSL, run it from Windows instead:

   ```bash
   py scripts/upload-data.py --host YOUR_PS4_IP
   ```

6. Copy the package to the console (FTP to `/data/pkg`) and install it with GoldHEN's **Package Installer**.

> **Tip:** an interrupted upload resumes where it stopped: files already on the console with the same size are
> skipped.

**Updating:** run `bash scripts/setup-linux.sh` again, build the newer version and install it on top of the old one.
Your game files, saves and settings in `/data/MGR/` stay.

<details>
<summary><b>On a Linux that isn't Ubuntu 24.04</b></summary>

Run the set-up and the build in a container, from this repository's folder. `podman` takes the same options.

```bash
mkdir -p ~/mgr-build ~/ps4kit-build ~/ps4-kit
docker run -it --name mgr-build -v ~/mgr-build:/root/mgr-build -v ~/ps4kit-build:/root/ps4kit-build \
    -v ~/ps4-kit:/root/ps4-kit -v "$PWD":/repo -w /repo --security-opt label=disable \
    -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0='*' ubuntu:24.04
```

In it, run the same commands without `sudo`. `docker start -ai mgr-build` opens it again later.

</details>

## The PS3's buttons and movies

The Xbox 360 version shows Xbox buttons. If you own the PS3 version too, take its button pictures and movies from your
own copy, extracted to a folder (the one with `PS3_GAME` in it). Both tools only read your two copies. What they make
is from the game: keep it for your own console.

**Button pictures** go into the package. Run this before `build-mgr.sh pkg`:

```bash
python3 scripts/dumps/ps3_icons.py --xbox ~/mgr-build/game --ps3 "/path/to/your PS3 folder" --out ~/mgr-build/patches
```

They are the PS3's own, unchanged, with the PS3's places on the screen. Without this step the package shows the
Xbox 360's.

**Movies** go to a folder of their own on the console, up to 18 GB of them. The port plays those it finds there and
the game's own for the rest:

```bash
python3 scripts/dumps/ps3_movies.py --xbox ~/mgr-build/game --ps3 "/path/to/your PS3 folder" --out ~/mgr-build/ps3-movies
```

```bash
python3 scripts/upload-data.py ~/mgr-build/ps3-movies --host YOUR_PS4_IP --dest /data/MGR/overlay
```

Add `--only ev0000` to the first command to try a single movie. To go back, delete `/data/MGR/overlay`.

## Controls

| DualShock 4 | Xbox 360 controller |
|---|---|
| Cross / Circle / Square / Triangle | A / B / X / Y |
| L1 / R1 | LB / RB |
| L2 / R2 | Left / right trigger |
| OPTIONS (tap) | Start |
| OPTIONS (hold) | Back |
| Left / right stick | Left / right stick |
| L3 / R3 | Stick buttons |
| D-pad | D-pad |
| L3 + R3 (Ripper Mode) | Both stick buttons |

The touch pad does nothing.

## Settings

The game needs none. `/data/MGR/mgr.toml`, written on the first start, lists them with an explanation; edit it over
FTP. Every setting is read when the game starts.

| Setting | Default | What |
|---|---|---|
| `sa2_render_height_handheld` and `sa2_render_height_docked` | 720 | The resolution the game is drawn at, always the same one. 1080 needs about twice the GPU time; whether it holds 60 isn't measured yet. Set both |
| `renut_fsr` | true | FSR 1 below 1080; false = plain scaling |
| `renut_fsr_sharpness` | 0.2 | 0.0 = the sharpest, 2.0 = the softest |
| `mgr_check_ahead` | true | Checks the models' data on spare CPU cores. If models flicker or look torn, try false and [report it](#problems) |
| `mgr_frame_counter` | 0 | For developers: 1 = frames a second, 2 = with the frame, game, render-thread and GPU times |
| `mgr_profile_button` | false | For developers: holding the touch pad records 8 s of every thread to `/data/MGR/profiles/` |

## Your files

Everything sits in **`/data/MGR/`**:

- `game_root/`: your game (`default.xex` and `media/`), copied there by you
- `mgr/`: the Xbox 360 profile and your saves
- `overlay/`: files the port reads in place of the game's, such as the PS3's movies (you make this folder)
- `mgr.toml`: the [settings](#settings)
- `logs/mgr_NNN.log`: one log for every session
- `boot-trace.log`, `crash.log`: ps4-kit's start-up trace and crash record
- `cache/`, `pipeline_list.bin`: the game folder's index and the Vulkan pipeline caches
- `shader_capture/`: shaders the game made that the build didn't have (attach them to a report: they go into the
  next build)
- `profiles/`: the CPU profiles

## FAQ

**Why isn't there a package to download?**
The package holds code recompiled from the game and its translated shaders. You build it from your own copy; the
releases are source only.

**Which version of the game works?**
Only the Xbox 360 release named above, with that exact `default.xex`: the recompiled code is made for it.

**Why are some cutscenes at 30 fps?**
The game draws its real-time cutscenes at 30, on the 360 too. Menus and gameplay go up to 60.

**Why does it dip below 60 in big fights?**
The PS4's CPU is the limit there: the game's own threads and the renderer's. A lower resolution helps less than you'd
think.

**I still see Xbox buttons.**
The package was built without the PS3's pictures, or your `data000.cpk` isn't the one they were made from. The log's
`[patch]` lines say which.

**The game ran too fast, and the story movies kept stopping.**
That was v00.07 and v00.08: the 360's clock ran at a multiple of real time on the PS4. v00.09 counts the CPU's time
stamp counter instead. If you still see it, report it with your log: its `[clock]` lines compare the game's time with
real time.

**How do I report a bug?**
On [Discord](https://discord.gg/fqjMs9gDJh) or in an [issue](https://github.com/iHaiDeeZ/MGR-PS4/issues). Attach the
newest `logs/mgr_NNN.log`, `boot-trace.log` and, if there is one, `crash.log` from `/data/MGR/`, with the version,
what you were doing, your PS4 model and firmware.

## How it works on the PS4

| Part | PS4 |
|---|---|
| Game code | ReXGlue's generator writes C++ from `default.xex` on your PC (upstream's optimised flavour without its AArch64 passes); ps4-kit's clang 21 builds it for the Jaguar (`-march=btver2`) |
| Guest memory | the 360's 4.5 GB address window reserved at once; physical memory is PS4 direct memory, mapped in 64 KB chunks on first use and aliased into every mirror (`0xA0000000`, `0xC0000000`, `0xE0000000`); the 360's 4 KB protection kept on the PS4's 16 KB pages |
| Faults | FreeBSD signal frames; an allowed 4 KB page inside a closed 16 KB page is single-stepped with the trap flag |
| Threads | guest threads on PS4 pthreads with their stacks in direct memory; suspension with `pthread_suspend_np`; user APCs at alertable points; fibers by an x86-64 stack switch |
| Clock | the time stamp counter (`sceKernelGetTscFrequency` + `rdtsc`) |
| Renderer | Renut (the game's D3D calls) on plume's Vulkan back end, Mesa RADV through ps4-kit, VideoOut swapchain at 1920x1080; FSR 1 in the present |
| Shaders | XenosRecomp turns the game's 1,202 shader containers into SPIR-V at build time; RADV's pipelines are cached in `/data/MGR` |
| Sound | `sceAudioOut`, 48 kHz float stereo, one 360 audio frame (256 samples) at a time |
| Pad | `scePad` (DualShock 4) with rumble |
| Files | `/data/MGR/game_root` is the game disc, with `/data/MGR/overlay` in front of it and the package's `patches/` applied; the 360's storage is `/data/MGR/mgr` |

Bugs found on the way that matter for other ports of this SDK:

- **The clock.** The SDK took its tick rate from `clock_getres` and counted nanoseconds. On the PS4 (FreeBSD)
  `clock_getres` answers `1e9 / timecounter frequency + 1` ns, 2 ns here, so the 360's performance counter and system
  time ran twice as fast. The engine steps its world from that time: at 30 fps a cap on its steps hid it, at 50-60 the
  game ran too fast and the story movies (video on that clock, audio in real time) stalled. Never derive a tick rate
  from `clock_getres` on the PS4.
- **The physical window's offset.** With 64 KB allocation granularity the `0xE0000000` range has a 4 KB host offset,
  as on Windows. Every piece of code that lists Windows and Apple silicon as the hosts with the offset needs the PS4
  too: Renut's `GuestPtr` (a null D3D device at start) and the optimised flavour's D-form access macros (a null
  critical section at start).
- **The generator embeds its templates.** After a change in `sdk/resources/templates`, rebuild the host code
  generator before generating code again.
- **Thread stacks.** libkernel takes thread stacks from the app's flexible memory; 27 guest threads with 16 MB stacks
  used it up (`C0000017` from `CreateThread`), so guest stacks come from direct memory.
- **No FMA unit.** `std::fma` on the Jaguar is libm's software emulation: a third of the game's audio thread. The
  11,909 fused multiply-adds are a multiply and an add on the PS4 (`tools/ps4_unfused_fma.py`).
- **Every view readable.** The 360 reads physical memory through any of its windows; views that started at no access
  crashed Renut's shader registration.

## Good to know

- v00.09's clock fix hasn't been confirmed on a console yet (see [Status](#status)).
- Save in the game; there are no save states. Your saves carry over to new versions.
- Only one PS4 has been tested so far. Reports from other models, and from the PS4 Pro, are welcome.

## Community

Join the **[Discord](https://discord.gg/fqjMs9gDJh)** for help, reports and news.

## Thanks

- **[tuancapoo](https://github.com/tuancapoo/mgr-nx-deko)**: mgr-nx-deko, the Metal Gear Rising port this one builds on
- **[ReXGlue](https://github.com/rexglue/rexglue-sdk)** by Tom Clay, with portions from **[Xenia](https://xenia.jp)**:
  the static recompiler and the Xbox 360 runtime
- **[sa2-nx](https://github.com/chanseyisthebest/sa2-nx)** (ChanseyIsTheBest),
  **[masseffect-nx](https://github.com/nebadasSwifty/masseffect-nx)** (NebadasSwifty),
  **[nfsmw-nx](https://github.com/StevensND/nfsmw-nx)** (StevensND) and
  **[NFSMW Recompiled](https://github.com/madelrandel-blip/NFSMW-Recompiled)** (madelrandel-blip): the ports and runtime
  work upstream builds on
- **[Renut](https://github.com/masterspike52/reNut)** and banjo-nx: the Direct3D-level renderer;
  **[plume](https://github.com/renderbag/plume)**: the graphics layer under it
- **[XenosRecomp](https://github.com/hedge-dev/XenosRecomp)** (hedge-dev): the shader translator
- **[Mesa](https://mesa3d.org)**: the RADV Vulkan driver that draws every frame
- **[AMD FidelityFX](https://gpuopen.com/fidelityfx-superresolution/)**: FSR 1
- **[OpenOrbis](https://github.com/OpenOrbis)** and **[PacBrew](https://github.com/PacBrew)**: the PS4 toolchains

Everyone involved, with licences, is listed in **[CREDITS.md](CREDITS.md)**. How the port is built and what it
changes: **[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)**.

## License and disclaimer

This repository is released under the **GNU GPL v3**, as mgr-nx-deko is. See [LICENSE](LICENSE). The upstream files
the patch changes keep their own licences (BSD-3-Clause for the ReXGlue SDK in `sdk/`, MIT for plume and FSR 1); see
[CREDITS.md](CREDITS.md).

This is a fan-made project with no ties to Konami, PlatinumGames, Microsoft, Sony Interactive Entertainment or the
authors of the projects it builds on. Metal Gear Rising: Revengeance is a trademark of Konami Digital Entertainment;
Xbox 360 is a trademark of Microsoft; PlayStation and PS4 are trademarks of Sony Interactive Entertainment. Please
only play games you own. This project won't help you find or share game files.
