# Build the package (for a coding agent on the owner's PC)

This goes on where `scripts/dumps/AGENT.md` ended. The PS3's movies can stand in for the Xbox 360's, and the extracted
Xbox 360 game is in `~/mgr-build/game`. Now we want:

1. The first installable package, with the new quick menu: holding the touch pad.
2. One PS3 movie to try on the PS4.
3. The addresses of the game's movie code, in case the larger movies need more memory.
4. A measurement of the frame rate, to compare later versions with.

The button icons are compared already (`docs/DEVELOPMENT.md`): nothing to do there.

`REPO` is this repository. `PS3` is the owner's PS3 folder, the one that holds `PS3_GAME`.

## Rules

- **Never change, move or delete anything in the owner's game folders.** Write only to `~/mgr-work`, `~/mgr-build`,
  `~/ps4kit-build`, `~/ps4-kit` and `REPO`.
- Never upload, commit or push game files, pictures from the game or the package.
- **Ask the owner before you install anything and before you send anything to the PS4.**
- Quote every path: the owner's folders have spaces in their names.
- If a step fails, find the cause. You may fix this repository's scripts; put the change in the report. If you can't,
  write down the exact error and go on with the steps that don't need it.

## Steps

### 1. Update and test

```bash
git -C "$REPO" pull
python3 "$REPO/scripts/dumps/test_compare_ui.py"
python3 "$REPO/scripts/dumps/test_ps3_movies.py"
```

### 2. Set up the build

This needs Ubuntu 24.04, or WSL 2 with it. On any other Linux, use the container in the README ("On a Linux that isn't
Ubuntu 24.04") for this step and the next, and only for them. It asks for a terminal: start it with `-d` and
`sleep infinity` instead of `-it`, and use `docker exec`.

Tell the owner what it installs: clang 21, build tools and PacBrew's PS4 toolchain. If `sudo` asks for a password, let
the owner type the first command.

```bash
cd "$REPO"
sudo bash scripts/setup-linux.sh packages
bash scripts/setup-linux.sh
```

### 3. Build the package

`sha1sum ~/mgr-build/game/default.xex` must say `2dffd4d46e727d4a64c331d54251c4d9a0a26edf`. If not, don't build: report
it and go on with step 4.

```bash
bash scripts/build-mgr.sh host
MGR_FLAVOR=optimised bash scripts/build-mgr.sh codegen
bash scripts/build-mgr.sh shaders
bash scripts/build-mgr.sh app
MGR_VERSION=00.10 bash scripts/build-mgr.sh pkg
```

The package is `out/MGR-v00.10.pkg`. The logs are in `~/mgr-build/logs`. `app` takes the longest: it compiles the
whole game. Run it in the background and do steps 4 and 5 meanwhile.

### 4. Prepare one PS3 movie

Take the movie that plays first in a new game: probably `ev0000`, check a few frames of it. The title screen's logo
keeps the Xbox 360's movie: the PS3's has another shape (1024x320, not 1024x360) and is no larger, so the tool refuses
it.

```bash
python3 scripts/dumps/ps3_movies.py --xbox ~/mgr-build/game --ps3 "$PS3" --out ~/mgr-build/ps3-movies --only ev0000
```

Then see whether that movie is whole. The first command counts its pictures: `nb_frames` is what the movie says it has,
`nb_read_packets` what is in the file. The second plays it through and shows any damage:

```bash
M=~/mgr-build/ps3-movies/media/movie/ev0000.usm
ffprobe -v error -count_packets -select_streams v:0 -show_entries stream=nb_frames,nb_read_packets "$M"
ffmpeg -nostdin -v error -i "$M" -map 0:v -f null -
```

"Error during demuxing: Invalid data found" means that ffmpeg came to a place where no next piece of the movie starts.
With the same count twice, that place is after the last picture and harmless. With two different counts, or messages
about damaged pictures, don't send the movie to the PS4: do the same with the Xbox 360's `ev0000` and report both.

### 5. Find the movie code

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

### 6. Report to the owner

Write `~/mgr-work/report2.md` and show it to the owner as text they can copy, at most 60 lines:

- the PC: Linux version, CPU threads, RAM, free disk space;
- what worked, what didn't, and every change you made to the scripts;
- the three addresses from step 5;
- the package's size, the movie you prepared and its two counts;
- what you saw and what you only suspect.

Then offer the owner the test below.

## On the PS4, together with the owner

The PS4 needs GoldHEN with its FTP server on. Ask for its IP address (`PS4_IP`) and for a go before each upload.

1. Send the game (7.3 GB, once) and the package:

   ```bash
   python3 scripts/upload-data.py ~/mgr-build/game --host PS4_IP
   curl --ftp-create-dirs -T out/MGR-v00.10.pkg ftp://PS4_IP:2121/data/pkg/
   ```

2. The owner installs it with GoldHEN's Package Installer, starts it and checks:
   - Does the game start, and does the first movie of a new game play to its end?
   - Does holding the touch pad open the quick menu, and does a short click do nothing?
   - Does tapping OPTIONS pause the game? Does holding it open the codec?
   - Does L3 + R3 start Ripper Mode, without the quick menu?

3. In a big fight, with the quick menu's frame counter on "Detailed": note the numbers. Then choose "Record a CPU
   profile" and play on for 8 seconds. Write down the resolution and the place in the game, and the PS4's model.

4. Close the game, send the PS3 movie, start the game again and watch the same movie. Is it sharper? Does it stutter,
   stop or get skipped?

   ```bash
   python3 scripts/upload-data.py ~/mgr-build/ps3-movies --host PS4_IP
   ```

   To go back, send `~/mgr-build/game` again: it replaces only the files that differ.

5. Get the newest log from the PS4's `/data/MGR/logs/` and add its `[movie]` and error lines to the report. Get the
   profile from `/data/MGR/profiles/` and name its functions with
   `python3 ~/ps4-kit/scripts/profile.py --elf ~/mgr-build/oelf/v00.10.elf PROFILE_FILE`: add the busiest threads and
   functions.

If it doesn't start, get `/data/MGR/boot-trace.log` and `/data/MGR/crash.log` too.
