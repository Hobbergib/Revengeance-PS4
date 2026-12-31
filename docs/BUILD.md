# Building and installing

You build the package from your own copy of the game. It holds code made from your `default.xex`: keep it for your own
console.

**You need:**

- a jailbroken PS4 with **GoldHEN**, and an FTP connection to it;
- a PC with **Linux**, or Windows with **WSL 2** (Ubuntu 24.04), 16 GB of RAM and about 20 GB free;
- *Metal Gear Rising - Revengeance (USA, Europe) (En,Ja,Fr,De,Es,It,Pt)* for **Xbox 360**, as a disc image or extracted.
  Its `default.xex` must have SHA-1 `2dffd4d46e727d4a64c331d54251c4d9a0a26edf`: no other version works;
- for PlayStation buttons and the sharper movies: the **PS3** version too, extracted to a folder.

## Steps

1. Set up the tools and the sources, from this repository's folder in Ubuntu (WSL or a PC):

   ```bash
   sudo bash scripts/setup-linux.sh packages
   ```

   ```bash
   bash scripts/setup-linux.sh
   ```

   The first command installs clang 21 (from [apt.llvm.org](https://apt.llvm.org)), the build tools and the
   [PacBrew](https://github.com/PacBrew) OpenOrbis toolchain. The second builds the libraries of
   [ps4-kit](../ps4-kit/README.md) and gets the port's sources with this repository's patch. **On another Linux**, use an
   Ubuntu container (below).

2. Extract your disc into `~/mgr-build/game` with upstream's extractor (or any tool that leaves `default.xex` and
   `media/` there):

   ```bash
   python3 ~/mgr-build/src/mgr-nx-deko/tools/extract_iso.py "/path/to/your.iso" -o ~/mgr-build/game
   ```

3. If you have the PS3 version, make its button pictures ready (see
   [below](#the-ps3s-buttons-movies-and-pictures)).

4. Build, from this repository's folder:

   ```bash
   bash scripts/build-mgr.sh host
   bash scripts/build-mgr.sh codegen
   bash scripts/build-mgr.sh shaders
   bash scripts/build-mgr.sh app
   MGR_VERSION=00.17 bash scripts/build-mgr.sh pkg
   ```

   `host` builds the code generator and the shader translator, `codegen` writes the game's C++ from your
   `default.xex`, `shaders` translates the shaders of your `data000.cpk`, `app` compiles the eboot (about 1.5 GB of
   RAM per compile job) and `pkg` makes **`out/MGR-v00.17.pkg`** (title ID `MGRR00001`, about 115 MB: the game's
   files aren't in it, but for the button pictures if you made them).

   To have the game in the package too, see [One package with everything](#one-package-with-everything): then skip step 5.

5. Copy your game (`default.xex` and `media/`, 7.3 GB) to the console's `/data/MGR/game_root`, with GoldHEN's FTP server
   on. From Linux:

   ```bash
   python3 scripts/upload-data.py ~/mgr-build/game --host YOUR_PS4_IP
   ```

   With WSL, run it from Windows instead:

   ```bash
   py scripts/upload-data.py --host YOUR_PS4_IP
   ```

6. Copy the package to the console (FTP to `/data/pkg`) and install it with GoldHEN's **Package Installer**.

> **Tip:** an interrupted upload resumes where it stopped: files already on the console with the same size are
> skipped.

**Updating:** run `bash scripts/setup-linux.sh` again, build the newer version and install it on top of the old one.
Your game files, saves and settings in `/data/MGR/` stay.

<details>
<summary><b>On a Linux that isn't Ubuntu 24.04</b></summary>

Run the set-up and the build in a container, from this repository's folder. `podman` takes the same options.

```bash
mkdir -p ~/mgr-build ~/ps4kit-build ~/ps4-kit
docker run -it --name mgr-build -v ~/mgr-build:/root/mgr-build -v ~/ps4kit-build:/root/ps4kit-build \
    -v ~/ps4-kit:/root/ps4-kit -v "$PWD":/repo -w /repo --security-opt label=disable \
    -e GIT_CONFIG_COUNT=1 -e GIT_CONFIG_KEY_0=safe.directory -e GIT_CONFIG_VALUE_0='*' ubuntu:24.04
```

In it, run the same commands without `sudo`. `docker start -ai mgr-build` opens it again later.

</details>

## The PS3's buttons, movies and pictures

The Xbox 360 version shows Xbox buttons. If you own the PS3 version too, take its button pictures and movies from your
own copy, extracted to a folder (the one with `PS3_GAME` in it). The tools only read your copies. What they make
is from the game: keep it for your own console.

**Button pictures** go into the package. Run this before `build-mgr.sh pkg`:

```bash
python3 scripts/dumps/ps3_icons.py --xbox ~/mgr-build/game --ps3 "/path/to/your PS3 folder" --out ~/mgr-build/patches
```

They are the PS3's own, with the PS3's places on the screen. Five small icons get a touch-up of a pixel or less, such as
a gap between the L and the stick below it. Only what the PS4's controller doesn't have is drawn for this port: a
DualShock 4 in place of the PS3's controller, and the touch pad in place of SELECT. Without this step the package shows
the Xbox 360's.

**Movies** go to a folder of their own on the console, up to 18 GB of them. The port plays those it finds there and
the game's own for the rest:

```bash
python3 scripts/dumps/ps3_movies.py --xbox ~/mgr-build/game --ps3 "/path/to/your PS3 folder" --out ~/mgr-build/ps3-movies
```

```bash
python3 scripts/upload-data.py ~/mgr-build/ps3-movies --host YOUR_PS4_IP --dest /data/MGR/overlay
```

Add `--only ev0000` to the first command to try a single movie. To go back, delete `/data/MGR/overlay`.

**The home screen's picture** goes into the package too. The PS4 then shows it behind the game on the home screen, and
while the game starts:

```bash
python3 scripts/dumps/ps3_pictures.py --ps3 "/path/to/your PS3 folder" --out ~/mgr-build/pictures
```

Add `--icon LEFT,TOP,SIZE` to cut a square out of it for the icon, for example `--icon 420,0,1080` for its middle.

## One package with everything

With `MGR_FULL=1` the whole game goes into the package, and the PS3's movies in place of the Xbox 360's if you made them
(`MGR_MOVIES=none` leaves them out). There is nothing else to copy, and deleting the app on the home screen removes the
game too. Your saves and settings stay in `/data/MGR`.

```bash
MGR_FULL=1 MGR_VERSION=00.17 bash scripts/build-mgr.sh pkg
```

It makes `out/MGR-v00.17-full.pkg`: about 8 GB, and with the PS3's movies about 23. The game loads as fast from
there as from `/data/MGR`. Good to know:

- The PC needs that much free space. The PS4 needs it twice if you copy the package to it first: delete the copy after
  the installation. A USB drive with it has to be exFAT.
- The port looks in its package first. When it runs from there, you can delete `/data/MGR/game_root` and
  `/data/MGR/overlay`.
- A newer version has to be a full package again, or the game has to be in `/data/MGR/game_root`.
- It holds the whole game: never share it.

## Your files

Everything sits in **`/data/MGR/`**:

- `game_root/`: your game (`default.xex` and `media/`), copied there by you, if it isn't in the package
- `mgr/`: the Xbox 360 profile and your saves
- `overlay/`: files the port reads in place of the game's, such as the PS3's movies (you make this folder)
- `mgr.toml`: the [settings](../README.md#settings)
- `logs/mgr_NNN.log`: one log for every session
- `boot-trace.log`, `crash.log`: ps4-kit's start-up trace and crash record
- `cache/`, `pipeline_list.bin`: the game folder's index and the Vulkan pipeline caches
- `shader_capture/`: shaders the game made that the build didn't have (attach them to a report: they go into the
  next build)
- `profiles/`: the CPU profiles of this session, `profiles-1/` and so on: of earlier ones (`mgr_profile`, for developers)
