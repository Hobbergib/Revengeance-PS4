# PlayStation button prompts in the MGR-PS4 FPKG: design

Status: waiting for approval. Marked **[call]** where I chose something you didn't specify.

## Intent

MGR-PS4 plays with a DualShock 4 but shows Xbox 360 prompts. The result is an installable FPKG that shows PlayStation
prompts everywhere the game shows a button, with gameplay and all other assets unchanged. The patching part should be
reusable by other statically recompiled games.

**Decided by you:** the icons ship inside the FPKG; the art comes from your own PS3 dump, and the target is your own
Xbox 360 dump; **no icon is redrawn: the PS3's pictures are used exactly as they are.** Users make the patch from their own PS3 dump.

**Done when:** every screen on the test checklist shows the right prompt on your PS4, and removing the patch brings back
the original icons.

## What the port does today

- The FPKG holds the program only. The game's data is read from `/data/MGR/game_root`, mostly from
  `media/data000.cpk` and `media/data001.cpk`.
- The game's normal and scatter reads both end in one function, `File::ReadSync` (`sdk/src/system/xfile.cpp`).
- The DualShock 4 driver mapped Options to Start and the touch pad click to Back. The PS4 keeps Share for itself: apps
  are never told it was pressed.
- The quick menu opened with L3 + R3, the game's Ripper Mode. **Changed in this version at your request:** holding the
  touch pad opens the menu, and the touch pad does nothing else. Tapping OPTIONS is Start; holding it is Back **[call]**.

## Approaches

| | Trade-off | |
|---|---|---|
| Patch the `.cpk` on the console | No rebuild, but changes your game copy and isn't in the FPKG | Used as the first test only |
| **Small patch in the FPKG, applied as files are read** | Needs one rebuild; game copy untouched; not tied to a renderer | **Picked** |
| Swap textures in the renderer | Works only with this renderer, and adds a check to every texture | Not used |

## Design

### 1. Find the prompts (PC, Python)

- Read the UI archives of both dumps, decode every texture to plain pixels, and pair them by archive and texture ID.
- Pairs that differ are candidates. Text messages are compared the same way, for wording such as "START button".
- Output: a list of every candidate (size, format, mip levels, transparency) and a side-by-side picture sheet. You
  confirm the list before anything is replaced.
- Prompts that turn out to be chosen by game code rather than stored in textures get investigated then (your step 7).
  Nothing in the code is changed unless the comparison shows it is needed.

### 2. Make the replacements

- Same size and layout on both consoles: use the PS3 texture as it is. The compressed blocks are only reordered for the
  Xbox 360's memory layout, so there is no quality loss.
- Different layout: copy icon by icon into the Xbox texture, leaving all other pixels alone.
- Start and Back get the PS3's START and SELECT pictures, unchanged. On the PS4, START is OPTIONS tapped and SELECT is
  OPTIONS held; the README's controls table says so.
- Size, format, mip levels and transparency always stay those of the Xbox texture. The build stops if they differ.
- Archive entries that were compressed are stored compressed again **[call]**, so the game loads them the usual way.

### 3. The patch file

- It holds only the changed byte ranges of a `.cpk`: the updated table of contents and the new entries, placed after the
  end of the original file. Plus the original's size and a checksum of the ranges it replaces.
- The tool can also write a fully patched `.cpk` from the same data, for testing with the FPKG you already have.

### 4. Applying it on the PS4 (SDK, C++)

- At start, after the game folder is mounted and its index saved, patches in the package's `/app0/patches` are matched
  to their files. A matched file reports its patched size, and reads inside a changed range come from the patch.
- **If the size or checksum doesn't match, the patch is ignored and the game runs with its original icons.** The log says
  so. One setting in `mgr.toml` turns patches off **[call]**; no new row in the quick menu.
- This part knows nothing about MGR or about icons. It lives in the SDK's file layer, so other ReXGlue ports can use it.

### 5. Building the package

- `scripts/build-mgr.sh` gets a `prompts` step (your two dumps in, patch out), and `pkg` includes the patch if it exists.
- You run the build on your PC with the README's setup. No game art goes into the repository: it is made from your dumps.

## Checking it

- **Here:** the texture conversion must return the original bytes when nothing is changed. Reading through the patch must
  match the fully patched `.cpk` byte for byte, including reads that cross a boundary.
- **Here, on your files:** everything outside the replaced entries must be identical to the original.
- **On your PS4, first:** the patched `.cpk` with your current FPKG. This proves the icons before any rebuild.
- **On your PS4, last:** the new FPKG with the original `.cpk`, following a checklist: title and pause menus, VR and
  tutorial messages, Blade Mode, parry and finisher prompts, quick-time events, codec, customise menu, results. Also
  Ripper Mode with L3 + R3, pause with OPTIONS, the codec with OPTIONS held, and the quick menu with the touch pad held.

## Not included

- Prompts baked into the `movie_ui` videos. I'll list them if there are any, and we decide then.
- PS5 icons, a menu switch between icon sets, and any other change to controls or gameplay.
- Publishing the FPKG or the patch: both contain game art, so they are for your own console. For the same reason no PS3
  texture or movie goes into the repository, only the tools that take them from a dump **[call]**.
- The PS3's movies: a separate piece of work, designed once `scripts/dumps/compare_dumps.py` has read both dumps.
- The PS3's extra graphical effects: they are in the PS3's own program and shaders, and this port is built from the
  Xbox 360's, so there is nothing to copy over.

## Risks

- **No dump has been read yet.** Archive names, layouts and texture IDs on the console versions are unconfirmed.
- The game may check its archives in a way that rejects a changed table of contents. The first PS4 test shows this.
- The PS3 and Xbox layouts may differ more than expected, which means more icon-by-icon work.

## What you get at the end

The tool, the SDK change as a patch on top of `mgr-ps4.patch`, the updated build script, a guide to the whole process,
and a short note on using it for another recompiled game.
