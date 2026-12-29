# A real port: locked 60, PS3 icons and PS3 movies: design

Status: approved ("Build all three"), then extended at your request: no quick menu, and a locked 60 first. Marked
**[call]** where I chose something you didn't specify. The steps are in
[the plan](../plans/2026-12-29-locked-60-icons-movies.md).

## Intent

MGR-PS4 plays with a DualShock 4 but shows Xbox 360 prompts and the Xbox 360's lower quality movies. The result is an
installable FPKG that shows the PS3's button icons, plays the PS3's movies when they are on the console, and leaves
gameplay and everything else as it is. The parts that don't depend on this game should be reusable by other ports.

**Decided by you:** the icons ship inside the FPKG. They come from your own PS3 dump and no icon is redrawn: the PS3's
pictures are used exactly as they are. The PS3's movies are part of the project. Users make both from their own dumps.

**A real port:** no menu of the port on the screen, and a locked 60. 1080p if it holds 60, otherwise 720p.

**Done when:** heavy fights stay at 60 on your PS4, every screen on the checklist shows the right icon on your PS4, the PS3's movies play from start to end
with sound, and switching both off gives the original game back.

## What we know

**From your dumps (`scripts/dumps/`):** 40 movies are in both versions. All 40 have the same length, frame rate, video
format and sound layout. 39 differ only in the picture: 1280x720 on the PS3, 1024x576 on the Xbox 360, at about three
times the bit rate, and they look better. They take 18 GB instead of 5 GB. The last one, the title screen's logo, has
another shape on the PS3 and is no larger: it stays the Xbox 360's.

**From [mgr-ps5](https://github.com/ChaosTheory1075/mgr-ps5)**, a PS5 port of the same Xbox 360 game (GPL-3.0, as this
port). It is built from another version of the program, so its addresses don't fit ours:

- Every button icon is in one picture (`ui_core.dtt`, `core.wtb`, texture 1). Pictures of a whole controller are in
  `ui_core`, `ui_option` and `ui_manual`. The comparison below confirms both.
- The game plays larger movies, even 1920x1080, but the memory it sets aside for a movie fits the disc's size. If it is
  too small, the movie is skipped. That port adds memory when needed.

**From your menu files (`compare_ui.py`):**

- The PS3 packs its icons differently: 512x512 where the Xbox 360 has 128x1024. A small file (`core.uvd`) says where
  each icon is. Both versions list the same 78 names in the same order.
- 26 icons and the controller have another size on the PS3: L2 is 53x30, LT is 45x30. Put in the Xbox 360's places they
  would be squeezed, so the PS3's picture needs the PS3's `.uvd` with it.
- The controller screens (`ui_core`, `ui_option`, `ui_manual`) also have one layout file each (`.uid`) that differs.
  All other layouts and nearly all texts are the same in both. Each of the three has the same pictures and texts on
  both consoles, in other places. The parts have numbers, and those are the same too.
- The PS3's `ui_core` textures take as many bytes as the Xbox 360's, `ui_manual`'s take fewer.
- The HUD's "RT" sign (Ninja Run) has no counterpart on the PS3, and no layout file uses it.

**In this port:** every path the game asks for is looked up in one place
(`sdk/src/filesystem/virtual_file_system.cpp`). File sizes are checked at every start, so larger files are not cut
short.

**Already changed at your request:** L3 + R3 is Ripper Mode again. Tapping OPTIONS is Start; holding it is Back
**[call]**. Not tried on a PS4 yet.

**Frame rate so far** (iHaiDeeZ's tests, v00.07, rendering at 1080p): 47 to 49 in heavy fights, up to 60 elsewhere. The
processor sets that limit: the game takes 16 to 21 ms a frame and the thread that draws takes 17, and 60 fps leaves 16.7
for each. How long the graphics chip needs at 1080p isn't written down anywhere.

## 0. A locked 60 and no menu

- **The quick menu goes.** Nothing of the port is drawn over the game and the touch pad does nothing. What the menu could
  set is in `mgr.toml`. The frame counter and the CPU profile stay as developer settings there, off by default, because
  we need them to measure **[call]**.
- **720p or 1080p:** 720p stays the default until 1080p has held 60 in heavy fights on your PS4. A 720p picture has to be
  stretched to the TV's 1080p by something; FSR 1 does it now, and one setting turns it off.
- **Counting late frames:** an average of 60 can hide stutter. Every 10 seconds the log says how many frames came late,
  the longest one, and what the game, the drawing thread and the graphics chip took.
- **First speed-up, built now:** linking the whole program in one go (LTO), as the Switch version does. A second package,
  so both can be compared.
- **After your numbers, one at a time:** the checks of 11.7 MB of vertex data a frame move off the drawing thread; a
  PS4 Pro's faster clocks, if you have one; whatever the CPU profile shows on top.

## 1. Icons

| Approach | Trade-off | |
|---|---|---|
| **The game reads the PS3's menu files, supplied by the package** | Exactly the PS3's icons and controller screens; your game files stay as they are; works with any renderer | **Picked** |
| Swap the picture when the renderer loads it | Small, but 26 icons would be squeezed and the controller screens would have wrong labels | Was the plan before your files were compared |
| Change `data000.cpk` on the console | Needs no new code, but it isn't in the FPKG and changes your game copy | Useful as a first test |

- **On the PC:** a tool takes `ui_core`, `ui_option` and `ui_manual` in all languages. It keeps the Xbox 360's archives
  and puts in the PS3's `.uvd`, the `.uid` files that differ and the pictures. The compressed picture data is only put
  in the Xbox 360's order, so nothing is lost. The result is one file with the changes to `data000.cpk`.
- **On the PS4:** the package has that file (`/app0/patches`). When the game reads `data000.cpk`, it sees the new menu
  files in place of the old ones; everything else comes from your copy. The file names the exact `data000.cpk` it is
  made for (size and checksum of its index). **Another one, no change:** the original icons stay **[call]**.
- One setting in `mgr.toml` turns it off **[call]**. `scripts/build-mgr.sh pkg` adds the file if it exists. It is your
  game's art: never in the repository.
- **Start and Back** get the PS3's START and SELECT icons, unchanged. The README's table says how to press them.
- **The "RT" sign** stays as it is until we see on the PS4 whether the game shows it.

## 2. Movies

| Approach | Trade-off | |
|---|---|---|
| Replace the files in the game's folder | No new package, but the next upload of the game puts the old ones back | Used for the first test |
| **A folder of their own, used when it is there** | Your game copy stays whole; delete the folder to go back; both sets of movies take space on the console | **Picked** |
| Inside the FPKG | A huge package to install again at every update | Not used |

- **On the PC:** `scripts/dumps/ps3_movies.py` puts the PS3's movies together. `scripts/upload-data.py` sends them there
  with `--dest`.
- **On the PS4:** `/data/MGR/overlay` has the same folders as the game. A file in it is opened in place of the game's
  file of that name **[call]**. The log says so. This knows nothing about movies, so other ports can use it.
- **Memory:** when the game can't set aside enough memory for a movie, it comes from the system's memory and is given
  back when the movie ends, as mgr-ps5 does. Built only if the first test shows that 1280x720 needs it.
- **If they stutter on the PS4:** first a middle bit rate, made on the PC. The PS4's own video chip only as a last
  resort, because it needs a new player.

## 3. Later: live cutscenes at 1080p

Cutscenes drawn by the console run at 30 frames a second, so there may be time to draw them at full 1080p: not measured
yet. The port can see when one runs. A separate piece of work, after icons and movies.

## Checking it

- **Here:** tests with made-up files for the tools, the patched archive and the folder. With your menu files: each new
  picture, read back, must be the PS3's byte for byte.
- **On your PC:** your agent makes the changes file from the whole game and builds the package.
- **On your PS4:** title and pause menus, VR and tutorial messages, Blade Mode, parry and finisher prompts, quick-time
  events, codec, customise menu, results. Ripper Mode with L3 + R3, pause with OPTIONS, nothing on the touch pad.
  The same heavy fight at 720p and 1080p, with both packages. One movie from start to end, then all of them.

## Not included

- Prompts baked into movies. I'll list them if there are any, and we decide then.
- PS4 or PS5 style icons, higher resolution icons, and any other change to controls or gameplay.
- Publishing the FPKG, the icons or the movies: they hold the game's art. The repository has only the tools **[call]**.
- The PS3's extra graphical effects: they are in the PS3's own program, and this port is built from the Xbox 360's.

## Risks

- Nobody can promise a locked 60 before it is measured. If the game's own thread needs more than 16.7 ms after all of
  the above, the choice is a few drops in the heaviest fights or a steady 30.
- The Xbox 360's program has never read the PS3's `.uid` files. The format and the numbers in them are the same, but
  only the PS4 shows it. If one goes wrong, its Xbox 360 layout can stay, with its parts moved to the PS3's places.
- Nobody has confirmed on a console that v00.09 plays movies to the end. The first test starts with the Xbox 360's.
- 1280x720 at three times the bit rate is more work for the PS4's CPU. The first test shows whether it keeps up.

## What you get at the end

The tools, the changes in `patches/mgr-ps4.patch`, the build script with both steps, the guide in the README, and a
short note on using it for another recompiled game.
