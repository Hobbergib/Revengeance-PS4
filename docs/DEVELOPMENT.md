# Development notes

How the PS4 port of [mgr-nx-deko](https://github.com/tuancapoo/mgr-nx-deko) is built, what it changes and what was
learned on the way. For building and installing, see [BUILD.md](BUILD.md).

## What upstream is

- **CPU:** the game's `default.xex` (PowerPC) statically recompiled to C++ by ReXGlue, a Xenia-derived SDK (forked in
  `sdk/`, base rexglue-sdk v0.10.0). The recompiled code is made from the user's own game.
- **GPU:** not Xenia's PM4/Xenos emulation. The game's Direct3D calls are hooked and drawn by the Renut renderer
  (`app/src/renut_engine`) through plume (`app/thirdparty/plume`), which has Vulkan, D3D12, Metal and deko3d back ends.
  The Switch build uses deko3d.
- **Shaders:** the game's 1,202 shader containers in `media/data000.cpk` go through XenosRecomp to HLSL, then SPIR-V.

## The layout

`scripts/build-mgr.sh` (WSL) works on these folders:

| Folder | What |
|---|---|
| `~/mgr-build/src/mgr-nx-deko` | upstream at `patches/BASE.txt` (`d4bc16e`), branch `ps4` = the base + `patches/mgr-ps4.patch` |
| `~/mgr-build/src/rexglue-sdk` | rexglue-sdk v0.10.0 (`c94f5eb`) with its submodules: the third-party sources the fork doesn't carry, copied into `sdk/thirdparty` |
| `~/mgr-build/src/dxc-bin` | renderbag/dxc-bin `737ac9f`: XenosRecomp's DXC |
| `~/mgr-build/game` | your extracted disc (`default.xex` + `media/`) |
| `~/mgr-build/build-sdk`, `build-host`, `build-xenos`, `build-app` | the SDK for the PS4 alone (`sdk` step), the host code generator, XenosRecomp, the eboot |
| `~/mgr-build/build-pc` | the PC version (`pc` step) |
| `~/mgr-build/shaders` | the shader containers, the SPIR-V cache and the shaders captured on the console (game data: never distribute) |
| `~/mgr-build/oelf/vXX.YY.elf` | the unstripped ELF of each package, for symbolizing crash logs and profiles |

`patches/ffmpeg/` is the PS4's FFmpeg configuration (`config.h` picks `config_ps4_x86_64.h` for `__PS4__`); FFmpeg's
`.gitignore` hides both from the fork's git, so the build script copies them in. `scripts/save-patch.sh` exports the
checkout's changes to `patches/mgr-ps4.patch` (new files as intent-to-add entries; `app/codegen_flavor.toml`, which the
codegen step writes, is left out).

`MGR_SRC` and `MGR_APP_BUILD` point the script at a second checkout and build folder, for A/B builds.

## The PS4 route

The rule: a full x86-64 conversion. Everything is built from the SDK's x86-64 paths for the Jaguar, and PS4 code is
written for x86-64. The Switch's `*_switch.cpp` files are only a map of the OS gaps; none of their AArch64 code (fiber
assembly, fault decoding, NEON) is carried over.

| Upstream part | PS4 |
|---|---|
| SDK platform layer (`*_switch.cpp`) | the SDK's own POSIX files (`*_posix.cpp`) with PS4 branches, the Switch fork's tuning where it isn't ARM code, and `*_ps4.cpp` where OpenOrbis differs |
| Guest memory (4.5 GB window, mirrors at `0xA0`/`0xC0`/`0xE0`, faults for MMIO and write watches) | the window reserved with `sceKernelReserveVirtualRange`; physical memory is direct memory, committed in 64 KB chunks on first touch (zeroed privately before it is mapped, so no other thread's writes are lost) and mapped at every mirror (`sceKernelEnableDmemAliasing`); the 360's 4 KB permissions kept on 16 KB kernel pages |
| Renderer: plume deko3d | plume's **Vulkan** back end on ps4-kit's Mesa RADV (only `VK_KHR_swapchain` is required) and the kit's VideoOut swapchain |
| Shaders: DKSH package | SPIR-V compiled into the eboot (`BANJO_RENUT_SHADER_CACHE_CPP`); RADV's pipeline cache in `/data/MGR` |
| Code generation: `-march=armv8-a` | the x86-64 path of `rexglue_helpers.cmake` (`-msse4.1`) plus `-march=btver2` (Jaguar: AVX, no AVX2, no FMA) |
| Audio (`switch_audio_system.cpp`) | `sceAudioOut` |
| Input (`switch_input_driver.cpp`) | `scePad` |
| Files: `sdmc:/switch/mgr-nx-deko/` | `/data/MGR/` (`PS4_DIAG_DATA_DIR`), the game in `/data/MGR/game_root` |

### The PS4 files

| File | What |
|---|---|
| `sdk/src/core/guest_memory_ps4.{h,cpp}` | the window, direct memory in 64 KB chunks, every view mapped with its own access, logical 4 KB permissions on 16 KB pages |
| `sdk/src/core/memory_ps4.cpp` | the `rex::memory` API on top; allocation granularity 64 KB, so the `0xE0000000` heap has the 4 KB host offset (`PhysicalHostOffset`, `REX_PHYS_HOST_OFFSET`), as on Windows |
| `sdk/src/core/exception_handler_ps4.cpp` | FreeBSD `mcontext`; sibling faults (an allowed 4 KB page in a closed 16 KB page) single-stepped with the trap flag; unhandled faults chained to the kit's crash log |
| `sdk/src/core/fiber_ps4.cpp` | an x86-64 System V stack switch (libkernel has no `makecontext`) |
| `sdk/src/core/dynlib_ps4.cpp`, `seh_ps4.cpp` | no `dlopen`; SEH faults are fatal (no throw out of signal frames) |
| `threading_posix.cpp` (PS4 branches) | `pthread_suspend_np`/`pthread_resume_np` for suspension; user APCs queued for alertable points (no signals: they froze earlier ports inside libkernel waits); thread stacks from direct memory (`ps4_stack`, a 16 KB guard page under each, a pool of 8); no robust mutexes |
| `sdk/src/core/clock_posix.cpp` (PS4 branch) | host ticks = the TSC (`sceKernelGetTscFrequency` + `rdtsc`) |
| `sdk/src/audio/ps4/ps4_audio_system.cpp` | one `sceAudioOut` port, 48 kHz float stereo, 256-sample grain (one 360 audio frame), paced by the blocking output; 5.1 folded with the SDK's `StereoFold`; `audio_mute` |
| `sdk/src/input/ps4/ps4_input_driver.cpp` | DS4 through `scePad`, slot n = the n-th signed-in user; Options is Start, pressing the touch pad Back; Share can't be read, the console keeps it; rumble; the SDL driver's keystroke logic |
| `sdk/include/rex/ui/ps4_imgui_input.h` | the DS4 for the SDK's ImGui (Cross accepts, Circle goes back); the game gets a neutral pad while a window has the navigation focus. No window of this port takes it |
| `sdk/src/filesystem/file_patch.{h,cpp}`, `devices/host_path_*.cpp` | the user's PS3 movies and icons in front of the game's own files (["Changed files"](#changed-files)); on every platform |
| `sdk/src/filesystem/entry.cpp` | a file the game marks for deletion goes with its last close (`Entry::SetForDeletion`): that is how it deletes a save, and upstream only kept the mark; on every platform |
| `sdk/src/ui/window_ps4.cpp`, `windowed_app_context_ps4.cpp`, `windowed_app_main_ps4.cpp`, `include/rex/ui/surface_ps4.h` | a 1920x1080 VideoOut window, always focused; the UI loop on a condition variable; `main` leaves through `exit()` |
| `sdk/cmake/rexglue_ps4.cmake` | the runtime linked whole-archive, the PS4 system libraries (ScePad, SceUserService, SceAudioOut) |
| `sdk/src/system/wait_report.cpp` | the `[waits]` and `[clock]` report (below) |
| `app/mgr_src/mgr_ps4.cpp`, `mgr_ps4_dev.{h,cpp}` | the data folder; the developers' frame counter and CPU profile, which don't exist unless `mgr.toml` asks for them. The port has no menu. `app/tests/run_mgr_ps4_pad_test.sh` runs the real pad driver and this on the PC with a simulated pad |
| `app/mgr_src/mgr_skip_logos.cpp` | `mgr_skip_logos`: tells the startup loop (`82BCCC70`) that the six logos are over, so only the loading is left. `82BC9040` loads them, `82BC9920` shows them. On the PC the title's movie opened after 3.2 s, not 26.4. On every platform. Test: `app/tests/test_mgr_skip_logos.cpp` |

Link details: zstd's trace hooks are off (`ZSTD_TRACE=0`: create-fself refuses weak undefined symbols, so they would
become imports), `--undefined=getaddrinfo` (the kit's DNS wrap without netfs), and the export caller is a `__thread`
variable (an `extern thread_local` gives create-fself a weak `_ZTH` import).

### Changed files

Two settings let a port change the game's files and leave the user's copy as it is. They work for any game of this SDK
with its files in a folder (not with an asset pack), and only on read-only folders, so never on saves:

- `vfs_overlay = "<folder>"`: a folder laid out as the game's. Its files are read in place of the game's; what the game
  doesn't have is left out. Here `/data/MGR/overlay`, for the PS3's movies.
- `vfs_patches = "<folder>"`: `<game file>.rxpatch` files, which change parts of a large file. Here the package's
  `patches/`, for the PS3's button pictures in `data000.cpk` (14.8 MB, not 460). `scripts/dumps/cpk_patch.py` makes one
  for any CRI `.cpk`.

Both are applied once at the start, with an `[overlay]` or `[patch]` line in the log for each file. A patch names the
size of the file it was made for and the checksum of a part of it; one that doesn't fit is left out, and the game's own
file is read. The caches above the file (read-ahead, ranges) see the changed file and need no knowledge of it.

The disc's `data000.cpk` has a checksum of its index in its header (`TocCrc`). `cpk_patch.py` sets it to 0, for none,
because how CRI makes it isn't known. A search in `default.xex` found nothing that checks it; the game runs with the
changed archive on the PC.

An `.rxpatch` is little-endian: `RXPATCH1`; u32 number of ranges, u32 0; u64 original size, u64 patched size; u64
offset, length and FNV-1a 64 of the checked part (for a `.cpk`, its index); u64 FNV-1a 64 of these 56 bytes and the
table; then for each range u64 offset in the patched file, u64 length, u64 place in the patch. Ranges are sorted and
don't overlap. `app/tests/run_mgr_file_changes_test.sh` has the tests; built with `KEEP=<program>`, it is also the
reader that `READER=<program> python3 scripts/dumps/test_ps3_icons.py` checks the Python side against.

### The game in the package

`MGR_FULL=1` for `build-mgr.sh pkg` puts the whole game into the package:

- `scripts/stage_game.py` lays it out as links, with the PS3's movies in place of the game's own, and
  `gp4-fix-dirs.py` tells PkgTool where the links lead. Nothing is copied on the way.
- The toolchain's PkgTool refuses most packages past a few GB, depending on the size of their pictures: 9 of 15 tries at 5,
  7.5 and 20 GB. `ps4-kit/scripts/fix-pkgtool.py` corrects the sum behind it in a copy.
- The port looks in `/app0/game_root` before `/data/MGR` (`app/mgr_src/mgr_game_folder.h`). It keeps the list of the game's
  files in `/data/MGR/cache` (`vfs_path_index`), because the package can't be written. If the system can't map
  `default.xex` from there, it is read (`user_module.cpp`).
- `/data/MGR/overlay` and the package's `patches/` still go on top.

`python3 scripts/test_full_package.py` builds, unpacks and compares such a package from a made-up game.
`app/tests/test_mgr_game_folder.cpp` checks where the port looks.

**The pictures:** `build-mgr.sh pkg` takes `icon0.png`, `pic0.png` and `pic1.png` from `~/mgr-build/pictures`. The system
shows its start-up picture until the app's first frame. Upstream's renderer showed a black one long before the game had
something to show, so on the PS4 it now waits (`overlay_only.h`, test: `app/tests/test_mgr_overlay_only.cpp`).

## Code generation

`scripts/build-mgr.sh codegen` (the optimised flavour, the default) gives the generator
`app/perf_overrides.toml`'s options (guest CR/CTR/XER/reservation, non-volatile and non-argument registers as C++
locals, no MSR fences, no `lr` stores, modeless FP moves and compares, inline conversions and divisions) and runs the
flavour's source passes (`pch_no_volatile`, `loop_barriers`, `indirect_calls`, `direct_calls`, `pch_cold_traps`,
`flush_mode_flow`, `ro_constants`, `float_loads`, `frame_traffic`, `loop_locals`, `leaf_locals`). Its three AArch64
rewrites (`guest_cas`, `vec_byteswap`, `pch_neon_shuffles`) are skipped: `# codegen-arch: x86-64` in
`app/codegen_flavor.toml` tells `tools/post_codegen.py`. They only change how the C++ is written, so the port stays a
full x86-64 conversion. `MGR_FLAVOR=classic` is the generator's own output with only MGR's jump-table repair.

- The passes' pch macros have three forms: off, the Switch's bare form, and the PC's verifying form (each use loads,
  compares and counts in one shared global). `ro_constants.py`, `flush_mode_flow.py` and `indirect_calls.py` give
  `__PS4__` the bare forms.
- `tools/ps4_unfused_fma.py` rewrites the generated `std::fma` calls (11,909) as `REX_FMA`, a multiply and an add: the
  Jaguar has no FMA unit, and libm's software `fma` was a third of the audio thread in the first profile. A result
  can differ from the fused one in its last bit; Xenia does the same on CPUs without FMA.
- A hook on a game function that had none when the C++ was made is passed by: the calls are direct. `new_hooks` in
  `scripts/build-mgr.sh` turns them back, by address; a new `codegen` finds the hooks itself.
- The host generator embeds `sdk/resources/templates` when it is built: after a template change, run
  `scripts/build-mgr.sh host` before the codegen.
- LTO (`MGR_LTO=1` for `build-mgr.sh app` and `pkg`; CMake's `MGR_PS4_LTO`) optimizes the game's code, the port's and
  the renderer's as one program, as the Switch build does: thin LTO in a build folder of its own (`build-app-lto`), the
  package is `MGR-vXX.YY-lto.pkg`. The kit links with OpenOrbis's `ld.lld` of LLVM 12, which can't read clang 21's
  bitcode, so `ld.lld-21` links this one. Not run on a console yet: off by default.

## Renderer

- plume's PS4 branches: a headless surface, `ps4kit::vk_get_instance_proc_addr`, the VideoOut 1920x1080 swapchain.
  Renut's native window is the VideoOut window. The SDK's ImGui (the only copy, as on the Switch) draws the
  developers' frame counter in Renut's overlay, over every presented frame; it is off by default.
- With Renut, `ConfigureRuntime` clears the SDK's graphics system, so the SDK's own Vulkan presenter is unused.
- FSR 1 (`app/src/renut_engine/gpu/backend/present.cpp`, `video.cpp`, `shaders/host/fsr_{easu,rcas}_ps.hlsl`): EASU
  upscales the frame into a target of the back buffer's size, RCAS sharpens it onto the back buffer and applies the
  game's gamma ramp; only when the frame is smaller than its place on screen. `renut_fsr` (off:
  the frame is only stretched), `renut_fsr_sharpness` (0.2 stops).
  `ffx_a.h`'s three vector ternaries are `select()` for DXC's `-HV 2021`.
- **Model data checks** (`mgr_check_ahead`, on; `render/check_ahead.h`, `app/tests/test_mgr_check_ahead.cpp`). Renut
  keeps converted copies of the vertex and index data and hashes the game's data to see whether a copy is still right:
  once after every kick, on the render thread. Two changes. A hash now serves every kick the game had already queued
  when it was made: the game may write a buffer again only when the fence of its last kick is done, and the render
  thread writes that fence after the kick's draws. And two helper threads, below the game's priority, hash what the last
  frame used, each range once the kick that closes its interval is queued, never earlier. The render thread takes their
  results, waits for one in progress no longer than the hash itself takes, and hashes what they don't have, as before.
  When the game thread is the slower one its kicks come too late to be ahead of, and nothing is gained or lost.
  banjo-nx had a worker for this once and removed it: it started when the render thread reached a kick, and never
  answered a check in time.
- The real-time cutscenes ask for `D3DPRESENT_INTERVAL_TWO`; `sa2_renut_vblank_pacing` keeps it, so they run at 30
  as on the 360.
- Shaders missing from the cache (built into `default.xex`, not in `data000.cpk`) are captured on the console to
  `/data/MGR/shader_capture`; `scripts/build-mgr.sh shaders` merges `~/mgr-build/shaders/captures/*.bin` into the
  next cache.

## Comparing with the PS3 version

`scripts/dumps/` reads your own Xbox 360 and PS3 dumps, both extracted, and changes nothing in them:

- `compare_dumps.py` reports which of the PS3's movies have the Xbox 360's layout and which files differ.
- `collect_ui.py` zips the menu, icon and font files. `compare_ui.py` reads that zip and shows the pictures that differ
  side by side (CRILAYLA, DAT/DTT, `.wtb` of both consoles, DXT1/3/5 and ARGB8).
- `ps3_movies.py` makes a folder with the PS3's movies under the Xbox 360's names, for `upload-data.py --dest
  /data/MGR/overlay`.
- `ps3_icons.py` makes `data000.cpk.rxpatch` with the PS3's button pictures and layouts, for `build-mgr.sh pkg`.
- `ps3_pictures.py` makes `pic0.png`, `pic1.png` and `icon0.png` from the PS3's `PIC1.PNG`, for `build-mgr.sh pkg`.
- `test_*.py` check them on made-up data. `AGENT.md` and `docs/AGENT-BUILD.md` have the steps for a coding agent.

The results hold game data or its file names: keep them out of git.

**Movies**, compared on one pair of dumps: 40 are in both versions, with the same length, frame rate, video format and
sound layout. The PS3's are 1280x720 at about three times the bit rate, the Xbox 360's 1024x576. Only the title
screen's logo has another shape (1024x320, not 1024x360) and is no larger, so `ps3_movies.py` leaves it out. On a PS4,
`v00.15` found the 39 others; flicker or grain that was seen in cutscenes there isn't explained yet. mgr-ps5 plays
1920x1080 ones in the same game: it adds memory from the system heap when the movie object's own heap is too small,
because the game otherwise skips the movie.

If this port needs that too, this is the code, found in the generated C++ of the supported `default.xex`:

| Function | Address | What it does |
|---|---|---|
| Start a movie | `828AF570` | `r3` is the movie object. Takes the heap from +12 and CRI's player from +32, works out a size (`82685B10`), asks for that much with alignment 32 and keeps the address at +40. With no room it gives the movie up (`828AEB40`). `828B1910` calls it in state 2 (+8) |
| Take memory from a heap | `828C6758` | `r3` the heap, `r4` the size, `r5` the alignment. Tries a second heap (+48) before it returns 0. 1,459 functions call it, so a change belongs at the call in `828AF570` |
| Release a movie | `828B0D30` | Closes the player, then gives +36 and +40 back to the heap it finds in the word before each block: memory from elsewhere needs a valid heap there |

**Button icons:** all in one DXT5 texture, `ui_core.dtt`'s `core.wtb`, texture 1: 128x1024 on the Xbox 360, 512x512 on
the PS3, with the same 78 names in the same order in `ui_core.dat`'s `core.uvd`. 26 icons and the controller differ in
size. A `.uvd` is big-endian on both: a 16-byte header (the texture and icon counts, the offsets of the icons and
textures), then 96 bytes an icon: the name (64), its hash, the texture's id, and as floats x, y, width, height,
1/texture width and 1/texture height. `ui_option` and `ui_manual` have the controller pictures, and each of the three
has one `.uid` that differs.

A `.uid` is a screen's layout, big-endian on both: four counts and their four offsets, then 1/60 as a float; 432 bytes a
part (a group, picture or text: x and y first, its parent's index in word 17, its kind in word 100, its own data's
offset in word 104); pairs of a number and the part it stands for; 64-byte groups of such numbers; a last list. The
PS3's three controller screens have up to three parts fewer, in other places, but the same numbers in the same order, so
they should fit the Xbox 360's program (**not tried on a console yet**). An icon's size comes from the `.uvd`, not from
here: the Xbox 360's `core0005.uid` has the PS3's size for the controller.

`ps3_icons.py` takes the PS3's `.uvd` and `.uid` as they are and writes the PS3's pictures the Xbox 360's way: blocks in
32x32 tiles, bytes swapped in pairs, a D3D texture header with the new size and pitch. Pictures that look the same on
both stay the Xbox 360's. The PS4's controller has no SELECT, and the controller pictures show the PS3's: over those, in
the PS3's texture, it puts the pictures of `scripts/dumps/art/` as DXT5 blocks, but only where the PS3's blocks have the
CRC-32 they were drawn for. `art/draw.py` draws them; nothing in them comes from the game. Five icons that are a little
off get a touch-up with their own pixels (`TOUCH_UPS`), checked the same way: the letter of the filled L and R sticks
goes up a pixel, the two small triangles and the outlined square become even. The new archives go uncompressed behind
the end of `data000.cpk`, whose index points to them (181 of its 3163 files are stored that way on the disc). With the
menu files of one pair of dumps, all 42 archives (three menus, seven languages) read back equal to the PS3's, byte for
byte, but for those pictures and touch-ups.

The texture containers' layout comes from Kerilk's [noesis_bayonetta_pc](https://github.com/Kerilk/noesis_bayonetta_pc)
(MIT) and [bayonetta_tools](https://github.com/Kerilk/bayonetta_tools) (BSD-2-Clause), the facts about icons and movies
from [mgr-ps5](https://github.com/ChaosTheory1075/mgr-ps5) (GPL-3.0). No code of theirs is used.

## Without a PS4

- **The PC version** (`build-mgr.sh pc`, then `run-pc.sh`) is upstream's PC reference build, on Linux: the same
  generated code, shaders, renderer and changed files, with the PC's own Vulkan driver, SDL3's window and sound. It
  shows whether the port starts, what it draws and whether the movies play. It can't show the PS4's speed, memory
  limits, driver, pad or package. It runs the real game. On one laptop (Intel UHD 620): 50 minutes with the PS3's
  buttons, controller screen and movies, at 43 to 58 fps in play at 720p. The GPU was the limit there (19 ms a frame).
- **A PS4 emulator doesn't work for this port.** shadPS4 (source of 2026-12-29, `c8cca10`) looks in every shader for the
  `OrbShdr` record that Sony's compiler adds (`SearchBinaryInfo` in `src/video_core/amdgpu/regs_shader.h`) and stops
  with "Shader binary info not found" without it. This port's shaders come from Mesa's compiler, which doesn't write it.
  This is from reading the source, not from a run. An emulator wouldn't show the PS4's speed either.
- **The play test** (`scripts/playtest.py`, steps in `playtest.txt`) plays the PC version by itself, takes pictures and
  checks the log. The game reads its buttons from `app/mgr_src/mgr_test_pad.cpp`, which is only in the PC program.
  `python3 scripts/test_playtest.py` checks the script without the game.

## Diagnostics

- `/data/MGR/logs/mgr_NNN.log` (one for every session), ps4-kit's `boot-trace.log` and `crash.log`. Symbolize a crash
  address with `~/mgr-build/oelf/vXX.YY.elf` (ELF address = `rip - 0x400000`; libc's functions have no DWARF, so take
  the nearest symbol from `llvm-nm`).
- `[movie]` lines: every `*.usm` the game opens (`opened (N MB)`), then `reads ended` or `reads STOPPED before its end`
  with how far it was read, once nothing was read from it for 3 s (plain and scatter reads).
- `[pace]`, every 10 s: the resolution, the frames, how many were late (longer than one refresh of the TV) and how many
  of those by two refreshes or more, the longest, and the game thread's, render thread's and GPU's time a frame. A
  locked 60 is 0 late; the real-time cutscenes run at 30 by design, so there every frame counts. `frame_pace.h` counts
  them (`app/tests/test_mgr_frame_pace.cpp`).
- `[renut] model data checks`, every 10 s: how many of `mgr_check_ahead`'s checks the render thread hashed itself, how
  many a hash of an earlier kick or a helper's answered, and what the helpers hashed. Far more hashed by the helpers
  than answered means they work for nothing. `banjo_renut_ab_target = 19` switches it off and on every 4 s: the
  `[renut A/B]` line has the render thread's time for both. `mgr_check_ahead_verify = true` compares every answer with
  a new hash (slow): `WRONG` has to stay 0, or the game writes a buffer without waiting for its fence.
- `[overlay]`, `[patch]`: which of the game's files are changed, and why one isn't.
- `[waits]` (`kernel_wait_report`; period `kernel_wait_report_s`, 30 s): each
  guest wait (`XObject::Wait`, `WaitMultiple`, `SignalAndWait`, `XThread::Delay`) records its objects, kind, timeout,
  whether it is alertable, the guest `lr` (0 in the optimised flavour, which elides `lr` stores) and the host address
  of the kernel export's caller (`REX_HOOK` stores `__builtin_return_address(0)`). Every period the log lists each
  guest thread waiting 2 s or more.
- `[clock]`: once, the host tick rate and what `clock_getres` says; every period, the guest time against real time
  (`1.000x` when right).
- The CPU profile (`mgr_profile = true` in `mgr.toml`) records by itself (`app/mgr_src/mgr_auto_profile.h`): a frame that
  takes more than 150 ms, from then until it ends; 8 s when the last 20 frames took more than 36 ms on average, or the
  render thread more than 18 ms a frame. ps4-kit's burst profiler samples every thread into
  `/data/MGR/profiles/profile_<n>.txt`; the next start moves the folder to `profiles-<n>`. `[profile]` in the log says
  when and why. `ps4-kit/scripts/profile.py --elf ~/mgr-build/oelf/vXX.YY.elf` names the functions. Tests:
  `app/tests/test_mgr_auto_profile.cpp` and the pad test. Up to v00.16 the touch pad had to be held for it, and nobody
  ever got one that way.

## History

v00.01 to v00.09 are [MGR-PS4](https://github.com/iHaiDeeZ/MGR-PS4)'s. Revengeance PS4 starts after them.

| Version | What |
|---|---|
| v00.01 | First package. Vulkan on RADV, swapchain flips, guest memory, the game's D3D device and Renut's render thread came up; then a crash in Renut's `RegisterGuestShader` reading a shader through the `0xE0000000` window: every view started at no access, while the 360 reads physical memory through any window. Views take their access since v00.02 |
| v00.02 | Two shaders captured and merged; a naming race in `PosixThread::set_name` fixed (an upstream double free). Then `CreateThread` failed with `C0000017`: libkernel takes thread stacks from flexible memory, 27 guest threads asked for 16 MB each |
| v00.03 | Guest stacks from direct memory, the Switch fork's thread reaper. Then a null title device from `VdGlobalDevice`: Renut's `GuestPtr` was `base + address` off Windows and missed the PS4's 4 KB offset of the `0xE0000000` heap |
| v00.04 | **Works.** Menus 60 fps, real-time cutscenes 30 (the game's interval), gameplay 28-37 fps at 360p, CPU-bound on the game thread (27-35 ms a frame) |
| v00.05 | 720p, FSR 1, the DS4 for ImGui, the frame counter and the L3+R3 quick menu, the `[movie]` lines |
| v00.06 | The optimised codegen: crashed at start (a null critical section in the C runtime's start-up). The D-form macros lacked the PS4's 4 KB offset, because the generator carried an old copy of the template |
| v00.07 | The rebuilt generator, the PS4's bare macro forms, the unfused multiply-adds: heavy play 47-49 fps at 1080p (game thread 16-21 ms a frame, against 33-35 in v00.05), up to 60 elsewhere |
| v00.08 | The `[waits]` report, the `[movie]` line on scatter reads, the PC's census counters off (an atomic add per kernel call on one shared counter) |
| v00.09 | The clock on the TSC: the game ran too fast and the story movies stalled (below) |
| next | No menu any more: L3+R3 is the game's Ripper Mode, and the menu took the pad from the game as soon as it opened; its settings are in `mgr.toml`. The PS3's button pictures and movies, with a DualShock 4 and a touch pad icon drawn for this port, the `[pace]` lines, LTO as a choice, the model data checks on other cores (`mgr_check_ahead`), FSR 1 off by default, the optimised codegen as the default, ps4-kit in this repository, with two newer Mesa patches (pipeline switches, all 8 render backends: `mgr_gpu_all_backends`). Deleting a save works. The company logos can be skipped (`mgr_skip_logos`). Since v00.15 it runs on a PS4, past Metal Gear RAY and into chapter 2 without error lines: 43.6 fps at RAY (render thread 20.8 ms a frame, 2116 draws), 39 to 40 in a codec call, down to 19.8 when slicing in Blade Mode (50.6 ms, 16.7 of them the render thread's). Since v00.16 the game can be in the package. Since v00.17 the CPU profile records by itself, and the package's start-up picture stays until the game's first frame |

### The clock (v00.09)

The SDK's `clock_posix.cpp` took the host tick rate from `clock_getres(CLOCK_MONOTONIC_RAW)` as `1e9 / resolution`
and the ticks from `clock_gettime` of the same clock, in nanoseconds. FreeBSD's `kern_clock_getres` answers
`1e9 / timecounter frequency + 1` ns: 2 ns for a timecounter of 0.5-1 GHz, so the SDK believed in a 500 MHz tick while
it counted nanoseconds, and `KeQueryPerformanceCounter`, the system time and the uptime ran twice as fast. MGR's
engine steps its world from that time. At 30 fps a cap on its steps a frame hid it (v00.04 and v00.05 looked right);
at 50-60 fps the game ran up to twice as fast. The story movies (MPEG-1 video at 29.97 fps timed by that clock, two
ADX tracks, 6 channels and mono, in real time) stalled and restarted, and a pause and resume put them back in step for
a while. The PS4 now counts the TSC, as ps4-kit's `clock_gettime(CLOCK_MONOTONIC)` does, which also saves a system
call per guest clock read. On a PS4, the `[clock]` lines of v00.15 and v00.16 show `1.000x`.

## The first profile

Taken with v00.05 in heavy play at 1080p (game thread 30-36 ms a frame): Wwise's audio thread 94 % busy, a third of
it in libm's software `fma`; the game's render thread 40 %, mostly waiting in guest kernel waits; Renut's render
thread 42 %, 80 % of it idle; the job threads 8-32 %, mostly waiting. No game thread was CPU-bound: the long frame was
the threads waiting on one another, which the optimised codegen and the unfused multiply-adds cut by about 1.7x.

## Next

The goal is a locked 60: at 720p first, then at 1080p if it holds there. One fixed resolution, no adaptive one. The
limit is the CPU so far, so measure on the console first (the `[pace]` lines and the CPU profile, same fight, same
resolution), change one thing, measure again. In this order:

1. **LTO** (`MGR_LTO=1`, see "Code generation"): built, needs its measurement against the normal package.
2. **Renut's render thread:** 81 % busy in v00.07 (17 ms a frame), so it caps a frame at about 58 fps. Its stream checks
   hashed about 545 MB/s of guest vertex data (11.7 MB a frame) on that thread. `mgr_check_ahead` takes most of that
   away when the render thread is the slower one (see "Renderer"): built, needs its measurement
   (`banjo_renut_ab_target = 19`). If the checks still matter after that, the generated code could mark the pages it
   writes, so that unchanged data is not hashed at all: the renderer has that (`banjo_renut_store_cards`), but the pass
   that marks them (`tools/store_cards.py` in banjo-nx) is not in this tree and `g_banjo_store_cards` is fixed to
   `false`. On the PC, `mgr_check_ahead` took 1.1 ms of 9 off the render thread's frame, with 0 WRONG in 50 minutes.
3. **Two Mesa patches** from the newer [ps4-kit](https://github.com/iHaiDeeZ/ps4-kit): built, both need their measurement.
   `0032` makes a pipeline switch cheaper for the render thread (its author measured 1.9 to 2.5 us for one on the
   console before it). `0036` lets the GPU draw with all 8 of its render backends instead of 4, which matters most at
   1080p; its author hadn't tried it on a console. `mgr_gpu_all_backends = false` turns `0036` off.
4. **PS4 Pro:** nothing uses its extra speed yet. Needs someone with a Pro to try it.
5. **Stops of 0.2 to 0.35 s where a new area loads**, for example at the door after the first fight in chapter 1 (224
   ms on the PC). The cause isn't known. A door in chapter 2 took 831 ms on the PS4, both with the game in `/data/MGR`
   and in the package, so it's probably work and not reading. The time is on the game's thread, 30 to 55 MB are read
   around it, and no save is near. Loading a save from the title gives it too (268 ms). mgr-ps5
   logged stops of 280 to 360 ms too, at least one from replacing the save's file on a slow drive. `mgr_profile`
   records these stops: the next step is to read one from the PS4.

Once the port is tested and stable: **a builder with a window**, for Windows and Linux. You pick your game files, tick
the optional parts (the PS3's buttons and movies) and get **one package with everything in it**: no loose files to
copy, and deleting the app on the home screen removes the game too. It would run the same scripts; the build needs
Ubuntu 24.04, so on Windows through WSL 2.

The one package is there (`MGR_FULL=1`, see "The game in the package"): `v00.16` installed and ran from it on a PS4, with
the same loading times as from `/data/MGR` (a save: 1.83 and 1.84 s, a door: 0.83 s).

Looked at and left out: lower shadow and effect quality or presets (they save GPU time, and the GPU isn't the limit),
and compiling shaders at build time, caching pipelines and preparing them at start (already there).
