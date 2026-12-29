# Build the package (for a coding agent on the owner's PC)

This goes on where `scripts/dumps/AGENT.md` ended. The extracted Xbox 360 game is in `~/mgr-build/game`. Now we want:

1. A package with the PS3's button pictures and without a menu, in two versions: the normal one and one with LTO, which
   may be faster.
2. The PS3's movies in a folder of their own on the PS4.
3. The addresses of the game's movie code, in case the larger movies need more memory.
4. Frame rate measurements. The goal is a locked 60 at a fixed 720p, and at 1080p if the PS4 can hold it there.

If you did an earlier version of these steps, start again at step 1: what is built already is used again. Only the
game's own code has to be compiled once more for LTO.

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
git -C "$REPO" switch playstation-prompts
git -C "$REPO" pull
python3 "$REPO/scripts/dumps/test_ps3_icons.py"
python3 "$REPO/scripts/dumps/test_ps3_movies.py"
```

### 2. Set up the build

This needs Ubuntu 24.04, or WSL 2 with it. On any other Linux, use the container in the README ("On a Linux that isn't
Ubuntu 24.04") for this step and step 4, and only for them. It asks for a terminal: start it with `-d` and
`sleep infinity` instead of `-it`, and use `docker exec`.

Tell the owner what it installs: clang 21, build tools and PacBrew's PS4 toolchain. If `sudo` asks for a password, let
the owner type the first command.

```bash
cd "$REPO"
sudo bash scripts/setup-linux.sh packages
bash scripts/setup-linux.sh
```

### 3. Make the PS3's button pictures ready

```bash
python3 scripts/dumps/ps3_icons.py --xbox ~/mgr-build/game --ps3 "$PS3" --out ~/mgr-build/patches
```

It should name 21 menus (`ui_core`, `ui_manual` and `ui_option`, each in seven languages), each with "the PS3's pictures
and layouts", and write one file of about 15 MB, `~/mgr-build/patches/media/data000.cpk.rxpatch`. Report any menu that
"stays as it is" with its reason. The next step puts the file into the package.

### 4. Build both packages

`sha1sum ~/mgr-build/game/default.xex` must say `2dffd4d46e727d4a64c331d54251c4d9a0a26edf`. If not, don't build: report
it and go on with step 5.

```bash
bash scripts/build-mgr.sh host
MGR_FLAVOR=optimised bash scripts/build-mgr.sh codegen
bash scripts/build-mgr.sh shaders
bash scripts/build-mgr.sh app
MGR_VERSION=00.10 bash scripts/build-mgr.sh pkg
MGR_LTO=1 bash scripts/build-mgr.sh app
MGR_LTO=1 MGR_VERSION=00.10 bash scripts/build-mgr.sh pkg
```

The packages are `out/MGR-v00.10.pkg` and `out/MGR-v00.10-lto.pkg`. `pkg` must say "with the PS3 icons". The logs are in
`~/mgr-build/logs`. `app` takes the longest: it compiles the whole game, once for each package. Run it in the background
and do steps 5 and 6 meanwhile. If the LTO one fails, for example for lack of memory, report it and go on with the
normal one.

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
ffmpeg -nostdin -v error -i "$M" -map 0:v -f null -
```

"Error during demuxing: Invalid data found" means that ffmpeg came to a place where no next piece of the movie starts.
With the same count twice, that place is after the last picture and harmless. With two different counts, or messages
about damaged pictures, don't send the movie to the PS4: do the same with the Xbox 360's `ev0000` and report both.

### 6. Find the movie code

After `codegen`, the game's code is in `~/mgr-build/src/mgr-nx-deko/app/generated/default/`, one C++ function per game
function, named after its address (`sub_828ACXXX`). Find these three. The ranges are estimates from another port, so
look around them too:

| Function | Expected in | What it does |
|---|---|---|
| Start a movie | `828AC8E0`-`828AD588` | `r3` is the movie object. Reads its state (+8), its heap (+12) and CRI's player (+32). Returns 0 while the width (+64) is still `0xFFFFFFFF`. Then works out a size, asks the heap for it and keeps the address (+40) |
| Take memory from a heap | `828C4CF0`-`828C68F8` | Called by the first: `r3` is the heap, `r4` the size. Returns the address, or 0 if there is no room |
| Release a movie | `828AE0D8`-`828AED80` | `r3` is the movie object. If +40 isn't 0, gives that memory back |

Give each address with the lines that show it. Don't paste more of the game's code than that. "Not found" is a good
answer too; don't guess.

### 7. Report to the owner

Write `~/mgr-work/report2.md` and show it to the owner as text they can copy, at most 60 lines:

- the PC: Linux version, CPU threads, RAM, free disk space;
- what worked, what didn't, and every change you made to the scripts;
- what `ps3_icons.py` said, if it wasn't what step 3 expects;
- the three addresses from step 6;
- both packages' sizes, how many movies are ready, and `ev0000`'s two counts;
- what you saw and what you only suspect.

Then offer the owner the test below.

## On the PS4, together with the owner

The PS4 needs GoldHEN with its FTP server on. Ask for its IP address (`PS4_IP`), its model, and for a go before each
upload. The game goes there once (7.3 GB).

### A. Does it work?

```bash
python3 scripts/upload-data.py ~/mgr-build/game --host PS4_IP
curl --ftp-create-dirs -T out/MGR-v00.10.pkg ftp://PS4_IP:2121/data/pkg/
curl -T out/MGR-v00.10-lto.pkg ftp://PS4_IP:2121/data/pkg/
```

The owner installs `MGR-v00.10.pkg` with GoldHEN's Package Installer, starts it and checks:

- Does it start, and does the first movie of a new game play to its end?
- Are the buttons PlayStation's, in the menus and in the game (the quick-time events, Blade Mode)? Does the controller
  screen in the options look right: every label at its button, nothing missing or in the wrong place?
- Does tapping OPTIONS pause the game? Does holding it open the codec?
- Does L3 + R3 start Ripper Mode? Does the touch pad do nothing?

### B. Is it a locked 60?

The log measures by itself: a `[pace]` line every 10 seconds. The owner plays the same fight four times, a big one, for
two minutes each:

| Round | Package | Resolution |
|---|---|---|
| 1 | `MGR-v00.10.pkg` | 720 |
| 2 | `MGR-v00.10.pkg` | 1080 |
| 3 | `MGR-v00.10-lto.pkg` | 1080 |
| 4 | `MGR-v00.10-lto.pkg` | 720 |

- For the resolution, close the game, get `/data/MGR/mgr.toml`, set both `sa2_render_height_` lines (take the `#` away
  for 1080, put it back for 720), send it back and start the game.
- To change the package, the owner deletes the app on the home screen and installs the other one. The game, the saves
  and the settings in `/data/MGR` stay. If the LTO one doesn't start, that is a result too: go back to the normal one.
- Each start writes a new log in `/data/MGR/logs/`. For each round, report the `[pace]` lines of the fight: frames a
  second, late frames, the longest, and the three times (game, render thread, GPU). Real-time cutscenes run at 30, so
  leave their lines out.

Last, for the slowest 720 round: set `mgr_profile_button = true` in `mgr.toml`, start the game, and hold the touch pad
in the same fight. Get the profile from `/data/MGR/profiles/` and name its functions with
`python3 ~/ps4-kit/scripts/profile.py --elf ~/mgr-build/oelf/v00.10.elf PROFILE_FILE` (`v00.10-lto.elf` for the LTO
package). Report the busiest threads and their functions. Then set it back to `false`.

### C. The PS3's movies

One first, then the rest (18 GB; ask whether the PS4 has the space):

```bash
curl --ftp-create-dirs -T ~/mgr-build/ps3-movies/media/movie/ev0000.usm ftp://PS4_IP:2121/data/MGR/overlay/media/movie/
```

Start the game and watch the same movie as before. Is it sharper? Does it stutter, stop or get skipped? If it plays to
its end:

```bash
python3 scripts/upload-data.py ~/mgr-build/ps3-movies --host PS4_IP --dest /data/MGR/overlay
```

To go back, delete `/data/MGR/overlay` on the PS4: the Xbox 360's movies are still there.

### Report

Add to `report2.md`: the answers of A and C, the four rounds of B as a table, and from the newest log the `[patch]`,
`[overlay]`, `[movie]`, `[clock]` and error lines. If something doesn't start, get `/data/MGR/boot-trace.log` and
`/data/MGR/crash.log` too.
