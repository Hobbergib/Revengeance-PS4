# Build the package and check the icons (for a coding agent on the owner's PC)

This goes on where `scripts/dumps/AGENT.md` ended. The PS3's movies can stand in for the Xbox 360's, and the extracted
Xbox 360 game is in `~/mgr-build/game`. Now we want:

1. The first installable package, with the new quick menu: holding the touch pad.
2. To know where the button icons are, and whether the PS3's can take their place.
3. One PS3 movie to try on the PS4.
4. The addresses of the game's movie code, in case the larger movies need more memory.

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

### 2. Compare the menu pictures

`mgr-ui-files.zip` is from the first round.

```bash
python3 "$REPO/scripts/dumps/compare_ui.py" ~/mgr-work/mgr-ui-files.zip --out ~/mgr-work
```

This writes `icons.md` and the folder `icons/`, with the Xbox 360 on the left and the PS3 on the right. The tool has
never read real files before. If textures are "not read", compare the headers it prints with its code and fix it. The
tests must still pass. Then look at the pictures and answer:

- Does `ui_core.dtt`, `core.wtb`, texture 1 hold all button icons? Give its size, format and number of mip levels in
  both versions, and whether it says "same layout".
- Is each PS3 icon at the same place and of the same size as the Xbox 360 icon it stands for? Name those that aren't.
- Which other changed pictures show a button or a controller? For whole controllers: do the lines and labels around them
  sit at other places?
- Which other files differ (`.uvd`, `.uid`, text files), and does any name a button in words?

### 3. Set up the build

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

### 4. Build the package

`sha1sum ~/mgr-build/game/default.xex` must say `2dffd4d46e727d4a64c331d54251c4d9a0a26edf`. If not, don't build: report
it and go on with step 5.

```bash
bash scripts/build-mgr.sh host
MGR_FLAVOR=optimised bash scripts/build-mgr.sh codegen
bash scripts/build-mgr.sh shaders
bash scripts/build-mgr.sh app
MGR_VERSION=00.10 bash scripts/build-mgr.sh pkg
```

The package is `out/MGR-v00.10.pkg`. The logs are in `~/mgr-build/logs`. `app` takes the longest: it compiles the
whole game. Run it in the background and do steps 5 and 6 meanwhile.

### 5. Prepare one PS3 movie

Take the movie that plays first in a new game: probably `ev0000`, check a few frames of it. If `movie_ui/` has one for
the title screen, take that too: it shows at once whether PS3 movies play.

```bash
python3 scripts/dumps/ps3_movies.py --xbox ~/mgr-build/game --ps3 "$PS3" --out ~/mgr-build/ps3-movies --only ev0000
```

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
- the answers from step 2, and the three addresses from step 6;
- the package's size, and the movies you prepared;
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

3. Close the game, send the PS3 movie, start the game again and watch the same movie. Is it sharper? Does it stutter,
   stop or get skipped?

   ```bash
   python3 scripts/upload-data.py ~/mgr-build/ps3-movies --host PS4_IP
   ```

   To go back, send `~/mgr-build/game` again: it replaces only the files that differ.

4. Get the newest log from the PS4's `/data/MGR/logs/` and add its `[movie]` and error lines to the report.

If it doesn't start, get `/data/MGR/boot-trace.log` and `/data/MGR/crash.log` too.
