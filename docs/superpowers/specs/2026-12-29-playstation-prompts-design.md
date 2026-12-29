# PS3 icons and PS3 movies in MGR-PS4: design

Status: waiting for approval. Marked **[call]** where I chose something you didn't specify.

## Intent

MGR-PS4 plays with a DualShock 4 but shows Xbox 360 prompts and the Xbox 360's lower quality movies. The result is an
installable FPKG that shows the PS3's button icons, plays the PS3's movies when they are on the console, and leaves
gameplay and everything else as it is. The parts that don't depend on this game should be reusable by other ports.

**Decided by you:** the icons ship inside the FPKG. They come from your own PS3 dump and no icon is redrawn: the PS3's
pictures are used exactly as they are. The PS3's movies are part of the project. Users make both from their own dumps.

**Done when:** every screen on the checklist shows the right icon on your PS4, the PS3's movies play from start to end
with sound, and switching both off gives the original game back.

## What we know

**From your dumps (`scripts/dumps/`):** 40 movies are in both versions. All 40 have the same length, frame rate, video
format and sound layout. They differ only in the picture: 1280x720 on the PS3, 1024x576 on the Xbox 360, at about three
times the bit rate, and they look better.

**From [mgr-ps5](https://github.com/ChaosTheory1075/mgr-ps5)**, a PS5 port of the same Xbox 360 game (GPL-3.0, as this
port). It is built from another version of the program, so its addresses don't fit ours:

- Every button icon is in one 128x1024 picture (`ui_core.dtt`, `core.wtb`, texture 1). That port swaps the picture while
  drawing, and it works. Pictures of a whole controller are in `ui_core`, `ui_option` and `ui_manual`.
- The game plays larger movies, even 1920x1080, but the memory it sets aside for a movie fits the disc's size. If it is
  too small, the movie is skipped. That port adds memory when needed.

**In this port:** textures are loaded in one function (`Upload`, `app/src/renut_engine/gpu/render/textures.cpp`), and
every path the game asks for is looked up in one place (`sdk/src/filesystem/virtual_file_system.cpp`). File sizes are
checked at every start, so larger files are not cut short.

**Already changed at your request:** holding the touch pad opens the quick menu, and the touch pad does nothing else.
Tapping OPTIONS is Start; holding it is Back **[call]**. L3 + R3 is Ripper Mode again. Not tried on a PS4 yet.

## 1. Icons

| Approach | Trade-off | |
|---|---|---|
| **Swap the picture when the renderer loads it** | Small, and works on this game in mgr-ps5; the game's files are never touched; needs this renderer | **Picked** |
| Patch the `.cpk` archives as they are read | Works with any renderer, but archives must be rebuilt and compressed again | Was the plan before the icons turned out to be in one picture |
| Change the `.cpk` on the console | No rebuild, but it isn't in the FPKG and changes your game copy | Not used |

- **On the PC:** a tool takes the PS3's pictures from your dump and saves each one as a `.dds` file in
  `~/mgr-build/textures`, named after a checksum of the Xbox 360 picture it replaces (its largest level, as it is in the
  Xbox 360's file). The compressed picture data is copied, not converted: nothing is lost.
- **Which pictures:** a list of names in the repository, made from your `icons.md`. Size, format and mip levels must
  match, or the tool stops. If single icons sit at other places, whole blocks are copied icon by icon.
- **Start and Back** get the PS3's START and SELECT icons, unchanged. The README's table says how to press them.
- **On the PS4:** the files are in the package (`/app0/textures`). When the game loads a picture of the same size and
  format, its checksum is compared, and a match is drawn from the package's file. **No match, no change:** the original
  icon stays. One setting in `mgr.toml` turns it off **[call]**.
- `scripts/build-mgr.sh pkg` adds the files if they exist. They are your game's art: never in the repository.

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

- **Here:** tests with made-up pictures and files for the tools, the checksum, the swap and the folder. The swapped
  picture must reach the renderer byte for byte as the PS3 has it.
- **On your files:** your PC's agent runs the tools and looks at every swapped picture.
- **On your PS4:** title and pause menus, VR and tutorial messages, Blade Mode, parry and finisher prompts, quick-time
  events, codec, customise menu, results. Ripper Mode with L3 + R3, pause with OPTIONS, the quick menu with the touch
  pad held. One movie from start to end, then all of them.

## Not included

- Prompts baked into movies. I'll list them if there are any, and we decide then.
- PS4 or PS5 style icons, higher resolution icons, and any other change to controls or gameplay.
- Publishing the FPKG, the icons or the movies: they hold the game's art. The repository has only the tools **[call]**.
- The PS3's extra graphical effects: they are in the PS3's own program, and this port is built from the Xbox 360's.

## Risks

- The icon tool has only read made-up files so far. Your agent's run shows whether it reads the real ones.
- Text that names a button ("Press START") may differ between the versions. `icons.md` lists the files that do.
- Nobody has confirmed on a console that v00.09 plays movies to the end. The first test starts with the Xbox 360's.
- 1280x720 at three times the bit rate is more work for the PS4's CPU. The first test shows whether it keeps up.

## What you get at the end

The tools, the changes in `patches/mgr-ps4.patch`, the build script with both steps, the guide in the README, and a
short note on using it for another recompiled game.
