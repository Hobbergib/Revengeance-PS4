# Locked 60, PS3 icons and PS3 movies: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A package without the port's own menu, that shows the PS3's icons, plays the PS3's movies from a folder and has
what is needed to measure and reach a locked 60.

**Architecture:** The port's file system gets two general features: a folder whose files win over the game's (overlay) and
small files with changed byte ranges for a game file (patches). A PC tool writes such a patch for `data000.cpk` from the
user's two dumps; `build-mgr.sh pkg` puts it in the package. LTO is a build option with a build folder of its own.

**Tech stack:** C++23 (ReXGlue SDK, clang 21, ps4-kit), Python 3.8+ standard library, bash, CMake.

**Spec:** `docs/superpowers/specs/2026-12-29-playstation-prompts-design.md`

**Execution:** native, in the session that wrote it.

## Global constraints

- `SRC` is `~/mgr-build/src/mgr-nx-deko`; its changes reach the repository only through `scripts/save-patch.sh`.
- No game data in the repository: tests make their own files. `*.rxpatch` is ignored by git.
- Python tools: standard library only. They never write into a dump.
- 720p stays the default; 1080p is a setting until it has held 60 on a PS4.
- With no patch file and no overlay folder, every game file is read exactly as before.
- Commits go to `playstation-prompts` on the fork only.

## Review focus

1. The console's `data000.cpk` is another version than the patch was made for: the original icons, one warning, no crash.
2. The patch in the package is cut short or damaged: the same.
3. An overlay file whose upload stopped halfway: can't be told from a whole one, so the log names every file it uses with
   its size.
4. A path in the overlay written with other capitals than the game's (`Media/` for `media/`): it must still win.
5. A PS3 dump of another region with other or missing languages: the tool names what it skipped and does the rest.

---

### Task 1: No menu

**Files:** in `SRC/app`: rename `mgr_src/mgr_ps4_menu.{h,cpp}` to `mgr_src/mgr_ps4_dev.{h,cpp}`, `tests/test_mgr_ps4_quick_menu.cpp`
and `tests/run_mgr_ps4_quick_menu_test.sh` to `tests/test_mgr_ps4_pad.cpp` and `tests/run_mgr_ps4_pad_test.sh`; modify
`mgr_src/mgr_main.cpp`, `CMakeLists.txt`.

**Interfaces:** `std::unique_ptr<rex::ui::ImGuiDialog> mgr::ps4::CreateDevOverlay(rex::ui::ImGuiDrawer*)`: null unless a
developer setting is on. Settings: `mgr_frame_counter` (0 to 2, now **0** by default), `mgr_profile_button` (bool, false:
the touch pad held for 0.4 s records an 8 s CPU profile).

- [x] Tests: by default `CreateDevOverlay` returns null; with every button pressed in turn, the touch pad included, the
  game sees only its own; with `mgr_frame_counter = 1` a counter is drawn and the game still gets every button (it never
  takes the focus); with `mgr_profile_button` the held touch pad starts one profile, a tap none. The L3+R3 and OPTIONS
  tests stay. Run: they fail.
- [x] Remove the menu, its focus handling and its saving. Run: 0 failed.

### Task 2: Late frames in the log

**Files:** create `SRC/app/src/renut_engine/perf/frame_pace.h`, `SRC/app/tests/test_mgr_frame_pace.cpp`; modify
`SRC/app/src/renut_engine/perf/frame_stats.cpp`.

**Interfaces:** `class FramePace { void Add(double ms); struct Report { int frames, late, missed_two; double average_ms, worst_ms; }; Report Take(); }`.
Late: longer than 17.5 ms (one refresh at 59.94 Hz and 0.8 ms of jitter); `missed_two`: longer than 34.2 ms.

- [x] Test: 598 frames of 16.68 ms, one of 33.4 and one of 50 give `frames 600, late 2, missed_two 1, worst 50`; `Take`
  starts over; no frames give zeros, not a division by zero. Run: fails to compile.
- [x] Implement; `OnGameFrame` logs it every 10 s: `[pace] 10.0 s at 1080p: 600 frames (60.0 fps), 2 late, 1 by two
  refreshes or more, longest 50.0 ms; game 14.2 ms, render thread 15.0 ms, GPU 9.1 ms`. Run: passes.

### Task 3: Files of a folder in place of the game's

**Files:** in `SRC/sdk`: modify `include/rex/filesystem/devices/host_path_{device,entry}.h`,
`src/filesystem/devices/host_path_{device,entry}.cpp`, `src/system/runtime.cpp`; in `SRC/app`: `mgr_src/mgr_main.cpp`
(PS4: `vfs_overlay = "/data/MGR/overlay"`), create `tests/test_mgr_file_changes.cpp` and `tests/run_mgr_file_changes_test.sh`.

**Interfaces:** `size_t HostPathDevice::ApplyOverlay(const std::filesystem::path& folder)`: how many files it replaced. Call
it after `Initialize()`, on read-only devices only. Setting `vfs_overlay` (string, empty = off).

- [x] Tests, on a real `HostPathDevice` with a temporary folder: a file in the overlay is read instead, with its own size,
  also after `update()`; other capitals still match; a file the game doesn't have is not added; a missing folder replaces
  nothing; the saved folder index (`host_path_index.cpp`) still lists the game's own file, so removing the overlay brings
  it back. Run: fails to compile.
- [x] Implement. Log each file with its size and each one that matches nothing. Run: passes.

### Task 4: Changed parts of a game file

**Files:** create `SRC/sdk/include/rex/filesystem/file_patch.h`, `SRC/sdk/src/filesystem/file_patch.cpp`; modify
`SRC/sdk/src/filesystem/CMakeLists.txt` and the files of task 3 (PS4: `vfs_patches = "/app0/patches"`).

**The format** (`<game path>.rxpatch`, little-endian): `RXPATCH1`; u32 ranges, u32 0; u64 original size, u64 patched size;
u64 offset, length and FNV-1a 64 of the part of the original that must match; u64 FNV-1a 64 of these 56 bytes and the
ranges' table (64 bytes so far); then per range u64 offset, length, place of its bytes in this file. Ranges are sorted, don't overlap and lie in the patched size; the ones
past the original's end cover it without a gap.

**Interfaces:**
- `static std::shared_ptr<const FilePatch> FilePatch::Load(const std::filesystem::path&, std::string* error)`
- `bool FilePatch::Matches(FileHandle& original, std::string* error) const`, `uint64_t patched_size() const`
- `static std::unique_ptr<FileHandle> FilePatch::Wrap(std::shared_ptr<const FilePatch>, std::unique_ptr<FileHandle> original)`:
  reads like the patched file, refuses writes.
- `size_t HostPathDevice::ApplyPatches(const std::filesystem::path& folder)`; setting `vfs_patches` (string, empty = off).

- [x] Tests: 2,000 random reads of a random patched file equal the same reads of the expected bytes, with reads across
  both ends of a range and past the old and the new end; wrong size, wrong checksum, wrong magic, cut file, overlapping
  ranges and a range outside each give an error and leave the original; through the device, the game's file has the new
  size and content, also through the read-ahead window and after `update()`. Run: fails to compile.
- [x] Implement in `HostPathEntry::Open` (wrap the handle), so the caches above it need no change. Run: passes.

### Task 5: The PC tool for the icons

**Files:** create `scripts/dumps/cpk_patch.py` (for any game), `scripts/dumps/ps3_icons.py`, `scripts/dumps/test_ps3_icons.py`;
modify `scripts/dumps/compare_ui.py` (split where the Xbox 360 keeps each block from reading it), `.gitignore`.

**Interfaces:**
- `cpk_patch.make_patch(cpk_path, {entry name: new bytes}) -> bytes`: new content raw, after the archive's end, at multiples
  of 2048, equal contents once; in the index only `FileOffset`, `FileSize` and `ExtractSize` of those rows change; the
  checked part is the index. Refuses an archive with an index checksum (`TocCrc`) or a constant size column.
- `cpk_patch.apply_patch(patch, original) -> bytes` for the checks.
- `ps3_icons.dat_replace(archive, {name: bytes}) -> bytes`; `ps3_icons.wtb_with_ps3(xbox_wtb, ps3_wtb) -> bytes`
- `python3 ps3_icons.py --xbox GAME --ps3 PS3 --out FOLDER` writes `FOLDER/media/data000.cpk.rxpatch`.

- [x] Tests with made-up archives: the patched `.cpk` read back with `collect_ui.read_toc` has the new files and every
  other file unchanged; plain and masked index; a new texture read back with `compare_ui.wtb_textures(…, "xbox")` equals
  the PS3's blocks, also when its size changed; `.uid`/`.uvd` that got longer; a language missing on the PS3 is named and
  left out; nothing to change is an error; dumps swapped is an error. Run: fails.
- [x] Implement. Before it writes, the tool applies its own patch in memory to the index and reads every new file back.
- [x] With the user's menu files (not in the repository): all 42 archives, every picture equal to the PS3's, and
  `test_ps3_icons.py` with the C++ of task 4: the same file read by both.

### Task 6: Package and LTO

**Files:** `scripts/build-mgr.sh`, `SRC/app/CMakeLists.txt`.

- [x] `pkg` copies `~/mgr-build/patches` (`MGR_PATCHES`) to `patches/` in the package when it is there, and says which it is.
  Check: the built test package lists `patches/media/data000.cpk.rxpatch`.
- [x] `MGR_LTO=1`: CMake option `MGR_PS4_LTO` (thin LTO for `sa2`, `sa2_recomp` and `mgr_renut_gpu`, linked by
  `ld.lld-21`), build folder `build-app-lto`, package `MGR-vXX.YY-lto.pkg`. Off by default until a PS4 has run it. Check:
  both variants build here with stand-in game code and pass `create-fself`.

### Task 7: Documents and the next steps for the PC

**Files:** `README.md`, `docs/DEVELOPMENT.md`, `docs/AGENT-BUILD.md`, `patches/mgr-ps4.patch`, the design's status.

- [x] README: no menu, settings in `mgr.toml`, how to make the icons and the movie folder. DEVELOPMENT.md: both file
  features (for other ports), `[pace]`, LTO. AGENT-BUILD.md: make the patch, build both packages, send movies to
  `/data/MGR/overlay`, the measuring round (720p and 1080p, both packages, same fight), what to report.
- [x] All tests, a full build with stand-in game code from the regenerated patch on a fresh upstream checkout, one review
  of the whole branch, push.
