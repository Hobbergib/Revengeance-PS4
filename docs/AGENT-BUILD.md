# Build the package (for a coding agent on the owner's PC)

This goes on where `scripts/dumps/AGENT.md` ended. The extracted Xbox 360 game is in `~/mgr-build/game`. Now we want:

1. A package with the PS3's button pictures and without a menu, in two versions: the normal one and one with LTO, which
   may be faster.
2. The PS3's movies in a folder of their own on the PS4.
3. A check on the PC, without the PS4: the port runs there with the real game.
4. Frame rate measurements. The goal is a locked 60 at a fixed 720p, and at 1080p if the PS4 can hold it there.

If you built `MGR-v00.10.pkg` or a later one with an earlier version of these steps, start again at step 1: what is
built already is used again, and step 4 says what to leave out. Send only the new package to the PS4.

`REPO` is this repository. `PS3` is the owner's PS3 folder, the one that holds `PS3_GAME`.

## Rules

- **Never change, move or delete anything in the owner's game folders.** Write only to `~/mgr-work`, `~/mgr-build`,
  `~/ps4kit-build`, `~/ps4-kit` and `REPO`.
- Never upload, commit or push game files, pictures from the game, `.rxpatch` files or the package.
- **Ask the owner before you install anything and before you send anything to the PS4.**
- Quote every path: the owner's folders have spaces in their names.
- If a step fails, find the cause. You may fix this repository's scripts; put the change in the report. If you can't,
  write down the exact error and go on with the steps that don't need it.

## Steps

### 1. Update and test

```bash
git -C "$REPO" switch main
git -C "$REPO" pull
python3 "$REPO/scripts/dumps/test_ps3_icons.py"
python3 "$REPO/scripts/dumps/test_ps3_movies.py"
python3 "$REPO/scripts/dumps/test_ps3_pictures.py"
```

### 2. Set up the build

This needs Ubuntu 24.04, or WSL 2 with it. On any other Linux, use the container in `docs/BUILD.md` ("On a Linux that
isn't Ubuntu 24.04") for this step and step 4, and only for them: step 6 needs the desktop. It asks for a terminal: start it
with `-d` and `sleep infinity` instead of `-it`, and use `docker exec`.

Tell the owner what it installs: clang 21, build tools and PacBrew's PS4 toolchain. If `sudo` asks for a password, let
the owner type the first command.

```bash
cd "$REPO"
sudo bash scripts/setup-linux.sh packages
bash scripts/setup-linux.sh
```

Run the second one after every `git pull`: it brings a new patch and a new graphics driver into what is built already. It
ends with `ready:`, and its `mesa:` line must say `31 PS4 patches`.

### 3. Make the PS3's button pictures ready

```bash
python3 scripts/dumps/ps3_icons.py --xbox ~/mgr-build/game --ps3 "$PS3" --out ~/mgr-build/patches
```

It should name 21 menus (`ui_core`, `ui_manual` and `ui_option`, each in seven languages), each with "the PS3's pictures
and layouts", and write one file of about 15 MB, `~/mgr-build/patches/media/data000.cpk.rxpatch`. Report any menu that
"stays as it is" with its reason, and any note about a picture of `art/` or an icon: `v00.14` added a DualShock 4
and a touch pad to the PS3's pictures and touched up five icons. The next step puts the file into the package.

Then the PS3's home screen picture, for the PS4's home screen and for the start of the game:

```bash
python3 scripts/dumps/ps3_pictures.py --ps3 "$PS3" --out ~/mgr-build/pictures
```

Look at `~/mgr-build/pictures/pic1.png`, choose a square of at least 512 pixels that makes a good icon (the person or the
title whole, nothing cut off), and run it again with `--icon LEFT,TOP,SIZE`. Show the owner `icon0.png` next to the icon
so far, `~/mgr-build/src/mgr-nx-deko/app/icon_mgr.jpg`, and let them choose. Without `--icon` that one stays.

### 4. Build both packages

`sha1sum ~/mgr-build/game/default.xex` must say `2dffd4d46e727d4a64c331d54251c4d9a0a26edf`. If not, don't build: report
it and go on with step 5.

The first three make the game's C++ code and its shaders. **Leave them out if you built `MGR-v00.10.pkg`
or a later one before:** nothing they read has changed since, and running them again would only make the whole game
compile again.

```bash
bash scripts/build-mgr.sh host
bash scripts/build-mgr.sh codegen
bash scripts/build-mgr.sh shaders
```

The normal package:

```bash
bash scripts/build-mgr.sh app
MGR_VERSION=00.17 bash scripts/build-mgr.sh pkg
```

It is `out/MGR-v00.17.pkg`, and `pkg` must say "with the PS3 icons" and "with your own pictures". The logs are in
`~/mgr-build/logs`. The first `app` compiles the whole game and takes long: run it in the background. After an earlier
build it compiles only what changed.

Then the PC version for step 6, in the background. It is the same port as a Linux program, and compiles the whole game
once more, in a folder of its own:

```bash
bash scripts/build-mgr.sh pc
```

Last the package with LTO, also in the background and also the whole game again. Start it when the PC version is ready:

```bash
MGR_LTO=1 bash scripts/build-mgr.sh app
MGR_LTO=1 MGR_VERSION=00.17 bash scripts/build-mgr.sh pkg
```

It is `out/MGR-v00.17-lto.pkg`. **Don't wait for it:** go on with the next steps and part A of the PS4 test. If it or
the PC version fails, for example for lack of memory, report it and go on with the normal package.

### 5. Prepare the PS3 movies

```bash
python3 scripts/dumps/ps3_movies.py --xbox ~/mgr-build/game --ps3 "$PS3" --out ~/mgr-build/ps3-movies
```

Where the system allows it they are links and take no space. It leaves out the title screen's logo, `Title_Alpha_s`: the
PS3's has another shape and is no larger.

Then see whether `ev0000`, the first movie of a new game, is whole. The first command counts its pictures: `nb_frames`
is what the movie says it has, `nb_read_packets` what is in the file. The second plays it through and shows any damage:

```bash
M=~/mgr-build/ps3-movies/media/movie/ev0000.usm
ffprobe -v error -count_packets -select_streams v:0 -show_entries stream=nb_frames,nb_read_packets "$M"
ffmpeg -nostdin -v error -i "$M" -map 0:v:0 -f null -
```

The same count twice and no message: it is whole. With two different counts, or messages about damaged pictures, don't
send the movie to the PS4: do the same with the Xbox 360's `ev0000` and report both.

### 6. Try it on the PC, together with the owner

This shows whether the port starts, which buttons it draws and whether the PS3's movies play. It says **nothing about
the PS4's speed or memory**: the PC has another graphics driver, more memory and another processor.

**The play test first.** It opens the game with a copy of the saves, loads the last one, plays for two minutes by itself,
takes pictures and checks the log. It needs the desktop, outside the container, and at least one save. Ask the owner to
leave the window visible and the controllers alone, then:

```bash
python3 scripts/playtest.py
```

It ends with PASSED or FAILED and the reasons. Look at the pictures in `~/mgr-build/pc-test/pictures` too: PlayStation
buttons, nothing missing or in wrong colours. Copy `report.txt` from there to `~/mgr-work`: the next test starts anew.

PASSED doesn't mean that the right menu was open: only the pictures show that. If the steps in `scripts/playtest.txt`
don't fit (another save, another list), go step by step (`start`, `do "press cross; picture menu"`, `stop`; the top of
`playtest.py` explains them), correct the file, and put the corrected steps in the report. Compare speeds only between
tests with the same save. If it fails for any other reason, report that and don't change the test.

**Then the owner plays.**

**Every start moves `run.log` to `run-before.log` and drops the older one.** Copy both to `~/mgr-work` first if they
are from a try nobody has reported yet, and copy the new one after each start below.

Start it on the desktop, outside the container, when the owner is there:

```bash
bash scripts/run-pc.sh
```

A window opens, and the log is `~/mgr-build/pc/run.log`. The keys are at the top of the script; a controller works too.
The owner starts a new game and checks:

- Does it reach the title screen, the menus and the first fight?
- Are the buttons PlayStation's, is a DualShock 4 on the controller screen in the options, and is every label in its
  place there?
- Does Tab open the codec (a controller's touch pad too), and does the game show a touch pad where it names that button?
- Does the first movie play to its end? The log must say `[overlay]` with the number of the PS3's movies.

If a movie stops the game, start it with `--vfs_overlay=none` for the Xbox 360's movies, and with `--vfs_patches=none`
for the Xbox's buttons if a menu does. That tells which of the two it is. If it doesn't start at all, report the last 30
lines of the log and go on: the package doesn't depend on it.

**Deleting a save.** In `v00.13` it did nothing. The owner deletes one they don't need in the game's menu, one that was
there before this start. Copy `~/mgr-build/pc/user` (the saves) to `~/mgr-work` first. Then:

- Is it gone from the game's list, and still gone after the next start? Can a new game be saved in its place, and loaded?
- Are the other saves there, and do they load?
- `grep -E "deleting flag|Deleted|Could not delete" ~/mgr-build/pc/run.log`: each `deleting flag ... true` needs its
  `Deleted` line. Is the file gone from the folder?

If a save that wasn't meant is gone, stop, put the copy back, report the lines, and don't send the package to the PS4.

**The model data checks** passed with `v00.13` (0 WRONG in 50 minutes) and haven't changed since. To repeat them, start with
`--mgr_check_ahead_verify=true`, play a fight, and look for `model data checks` in the log: every line must say `test
mode: 0 WRONG`.

### 7. Report to the owner

Write `~/mgr-work/report7.md` and show it to the owner as text they can copy, at most 60 lines:

- the PC: Linux version, CPU threads, RAM, free disk space;
- what worked, what didn't, and every change you made to the scripts;
- what `ps3_icons.py` said, if it wasn't what step 3 expects;
- the packages' sizes, how many movies are ready, and `ev0000`'s two counts;
- step 6: the play test's `report.txt`; how far the PC version got, the answers, and the `[patch]`, `[overlay]`,
  `[movie]` and error lines of its log; what happened to the deleted save, with its lines;
- what you saw and what you only suspect.

Then offer the owner the test below.

## On the PS4, together with the owner

The PS4 needs GoldHEN with its FTP server on. Ask for its IP address (`PS4_IP`), its model, and for a go before each
upload. The game goes there once (7.3 GB).

### A. Does it work?

```bash
python3 scripts/upload-data.py ~/mgr-build/game --host PS4_IP
curl --ftp-create-dirs -T out/MGR-v00.17.pkg ftp://PS4_IP:2121/data/pkg/
```

The game's upload can run while the packages build.

The owner installs `MGR-v00.17.pkg` with GoldHEN's Package Installer, starts it and checks:

- Does the PS4 show the PS3's picture behind the game on the home screen, and while the game starts? How long is the
  screen black between that picture and the first thing the game shows?
- Does it start, and does the first movie of a new game play to its end?
- Are the buttons PlayStation's, in the menus and in the game (the quick-time events, Blade Mode)? Does the controller
  screen in the options look right: a DualShock 4, every label in its place, nothing missing?
- Does OPTIONS pause the game at once? Does pressing the touch pad open the codec, and does the game show a touch pad
  where it names that button?
- Does L3 + R3 start Ripper Mode?
- Does saving, loading and deleting a save work, also after the next start?
- With `mgr_skip_logos = true` in `/data/MGR/mgr.toml`, does it go to the title screen without the company logos?
- Is the picture whole, in the menus and in the game? It was with `v00.15` and `v00.16`, on a PS4 Slim. If parts
  are missing, striped or flicker, or the screen stays black, set `mgr_gpu_all_backends = false` in
  `/data/MGR/mgr.toml` and start again. Report whether that helps, and keep it so.

### B. Is it a locked 60?

This needs both packages: send `out/MGR-v00.17-lto.pkg` the same way. The log measures by itself: a `[pace]` line every
10 seconds. The owner plays the same fight four times, a big one, for two minutes each:

| Round | Package | Resolution |
|---|---|---|
| 1 | `MGR-v00.17.pkg` | 720 |
| 2 | `MGR-v00.17.pkg` | 1080 |
| 3 | `MGR-v00.17-lto.pkg` | 1080 |
| 4 | `MGR-v00.17-lto.pkg` | 720 |

- For the resolution, close the game, get `/data/MGR/mgr.toml`, set both `sa2_render_height_` lines (take the `#` away
  for 1080, put it back for 720), send it back and start the game.
- To change the package, the owner deletes the app on the home screen and installs the other one. The game, the saves
  and the settings in `/data/MGR` stay. If the LTO one doesn't start, that is a result too: go back to the normal one.
- Each start writes a new log in `/data/MGR/logs/`. For each round, report the `[pace]` lines of the fight: frames a
  second, late frames, the longest, and the three times (game, render thread, GPU). Real-time cutscenes run at 30, so
  leave their lines out.

Then, with the package that did better, the same fight at 720 once more with `banjo_renut_ab_target = 19` in `mgr.toml`:
it switches the model data checks on other cores off and on every 4 seconds. Report the `[renut A/B]` lines (the render
thread's time for both) and the `model data checks` lines, and take the line out again.

Then the render backends: the same fight at 1080 with `mgr_gpu_all_backends = false`, against the 1080 round of the same
package. The third time of the `[pace]` lines, the GPU's, is the one to compare. Take the line out again if all 8 were
fine.

### The CPU profile

It shows which code is slow, and records by itself. Set `mgr_profile = true` in `mgr.toml` and let the owner play:
Blade Mode with many pieces, a door that says "loading...", a big fight. Whenever the game freezes for more than 0.15 s,
drops below 28 frames a second or waits for the render thread, it records up to 8 seconds, and "CPU profile running"
shows at the top left. Nobody has to press anything.

Get the whole folder `/data/MGR/profiles` (the next start moves it to `profiles-1`), and name the functions of each file
with the program of the same package:

```bash
python3 ~/ps4-kit/scripts/profile.py --elf ~/mgr-build/oelf/v00.17.elf profiles/profile_*.txt
```

It is `v00.17-full.elf` or `v00.17-lto.elf` for those packages. The first line of a file says why it was recorded, and the
log has a `[profile]` line for each. Then take the setting out again. The game stutters a little while it records, so
don't compare speeds from the same session.

### C. The PS3's movies

They have about three times the Xbox 360's data a second, so they are more work to play. One first, then the rest (18 GB; ask whether the PS4 has the space):

```bash
curl --ftp-create-dirs -T ~/mgr-build/ps3-movies/media/movie/ev0000.usm ftp://PS4_IP:2121/data/MGR/overlay/media/movie/
```

Start the game and watch the same movie as before. Is it sharper? Does it stutter, stop or get skipped? If it plays to
its end:

```bash
python3 scripts/upload-data.py ~/mgr-build/ps3-movies --host PS4_IP --dest /data/MGR/overlay
```

To go back, delete `/data/MGR/overlay` on the PS4: the Xbox 360's movies are still there.

### D. One package with everything

The same port with the game inside, so nothing has to be copied to `/data/MGR`. `v00.16` installed and ran this way, with
the same loading times. Without the PS3's movies it has about 8 GB (those in `/data/MGR/overlay` are used all the same):

```bash
MGR_FULL=1 MGR_MOVIES=none MGR_VERSION=00.17 bash scripts/build-mgr.sh pkg
curl -T out/MGR-v00.17-full.pkg ftp://PS4_IP:2121/data/pkg/
```

Without `MGR_MOVIES=none` they are in it too, and it has about 23 GB. The PC needs that much free space, and the PS4 twice
as much until the package file is deleted: ask the owner first.

It must say "with the game (7.8 GB)" or close to it, and the PS4 needs 16 GB free. The owner installs it over the
normal package. **Delete nothing in `/data/MGR`.**

Does it install and start? The log must say `mounted '/app0/game_root'`. If it says `/data/MGR/game_root`, the game in
the package wasn't found.

Then delete the package file from `/data/pkg`. If it doesn't install or start, report the PS4's error code, and
install the normal package again.

### Report

Add to `report7.md`: the answers of A, C and D, the four rounds of B as a table, and from the newest log the `[patch]`,
`[overlay]`, `[movie]`, `[clock]` and error lines. If something doesn't start, get `/data/MGR/boot-trace.log` and
`/data/MGR/crash.log` too.
