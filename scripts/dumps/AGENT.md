# Check the two game dumps (for a coding agent on the owner's PC)

If `~/mgr-work/report.md` and `~/mgr-work/mgr-ui-files.zip` exist, this is done: go on with `docs/AGENT-BUILD.md`.

The owner has their own dumps of Metal Gear Rising: an Xbox 360 `.iso` and a PS3 folder. This port is built from the Xbox
360 version. We want to know:

1. Can the PS3's better-looking movies take the place of the Xbox 360's?
2. Where are the button icons in both versions?

You collect the facts and write a report. You don't build, convert or replace anything.

## Rules

- **Never change, move or delete anything in the owner's game folders.** Write only to `~/mgr-work` and `~/mgr-build`.
- Never upload, commit or push game files or the results. The owner passes them on.
- Don't install anything without asking the owner. Steps 1 to 5 need only Python 3.8+ and git.
- Quote every path: the owner's folders have spaces in their names.
- If a step fails, put the exact command and error in the report and go on with the next one. Don't work around it.

## Steps

`GAMES` is the folder the owner gave you, and `REPO` is this repository.

1. **Find the dumps** in `GAMES`: the `.iso` (`ISO`), and the folder that holds `PS3_GAME` (`PS3`). If there are several
   candidates, ask the owner.

2. **Check the space** with `df -h ~`. Step 3 needs about 8 GB. Stop and tell the owner if there isn't enough.

3. **Extract the Xbox 360 disc.** Skip this if `~/mgr-build/game/default.xex` exists. If the source folder exists, use it
   as it is: don't check out another commit in it.

   ```bash
   mkdir -p ~/mgr-build/src ~/mgr-work
   git clone https://github.com/tuancapoo/mgr-nx-deko ~/mgr-build/src/mgr-nx-deko
   git -C ~/mgr-build/src/mgr-nx-deko checkout d4bc16e
   python3 ~/mgr-build/src/mgr-nx-deko/tools/extract_iso.py "$ISO" -o ~/mgr-build/game
   ```

4. **Compare the dumps.** This writes `report.md` and `report.json`. Expect a different picture size: the Xbox 360's
   movies are said to be 1024x576 and the PS3's 1280x720. That alone is not a problem; report what you find.

   ```bash
   python3 "$REPO/scripts/dumps/test_dumps.py"
   python3 "$REPO/scripts/dumps/compare_dumps.py" --xbox ~/mgr-build/game --ps3 "$PS3" --out ~/mgr-work
   ```

5. **Collect the menu and icon files** into one zip:

   ```bash
   python3 "$REPO/scripts/dumps/collect_ui.py" --xbox ~/mgr-build/game --ps3 "$PS3" --out ~/mgr-work/mgr-ui-files.zip
   ```

6. **Put a movie side by side**, if `ffmpeg` is installed. Take a movie that `report.md` shows in both versions, from
   `movie/` and with plenty of motion. If it's inside a `.cpk`, skip this step.

   ```bash
   ffmpeg -i "$XBOX_MOVIE" -i "$PS3_MOVIE" -filter_complex \
     "[0:v]scale=1280:720[a];[1:v]scale=1280:720[b];[a][b]hstack" -ss 20 -frames:v 1 ~/mgr-work/frames.png
   ```

   Look at the picture. It should show the same moment twice, Xbox 360 on the left. Pick another time if it is black or
   nearly still.

7. **Add a section "Agent notes"** at the top of `~/mgr-work/report.md`, at most 25 lines:
   - what steps 1 to 6 did, and every error with its exact text;
   - whether the PS3 frame looks better, and how;
   - whether the movies' languages match (region of each disc, number of audio tracks);
   - the size of `mgr-ui-files.zip`;
   - the PC: Linux version, CPU threads, RAM, free disk space, versions of `clang`, `cmake`, `ninja` and `ffmpeg`, and
     whether `~/ps4-kit` and `/opt/pacbrew/ps4/openorbis` exist;
   - anything unexpected. Say what you saw and what you only suspect.

Then tell the owner to send back `report.md`, `frames.png` and `mgr-ui-files.zip` from `~/mgr-work`.
