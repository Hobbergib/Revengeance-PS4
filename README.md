# Revengeance PS4

**Metal Gear Rising: Revengeance, running natively on a jailbroken PS4.** [Build and install](docs/BUILD.md)

The Xbox 360 game's code is translated to C++ and compiled for the PS4. It isn't an emulator. The aim is a port that
feels like a real PS4 game:

- **PlayStation buttons:** the PS3 version's own button pictures, in all 7 languages, with a DualShock 4 on the
  controller screens.
- **Sharper movies:** the PS3 version's, at 1280x720 and about three times the data rate.
- **A locked 60:** the goal, at 720p first and at 1080p if the PS4 can hold it.
- **Nothing on top:** no extra menu, no overlay, no upscaler. Ripper Mode is on L3 + R3, as it should be.

**Bring your own game.** You need the Xbox 360 version, and the PS3 version for its buttons and movies. No game files are
in this repository, and there is no package to download: you [build your own](docs/BUILD.md).

## Status

**This version hasn't run on a PS4 yet.**

| | |
|---|---|
| On a PC | 50 minutes of play went well, with PlayStation buttons and the PS3's movies |
| On a PS4 | next. The port this one started from ran at 47 to 60 fps in gameplay, on one PS4 |

## Controls

| DualShock 4 | In the game |
|---|---|
| OPTIONS | Start: pause |
| Touch pad (press) | Select: the codec |
| L3 + R3 | Ripper Mode |
| Everything else | the button the game shows |

## Settings

You don't need any. They are in `/data/MGR/mgr.toml`, written on the first start and read at every start.

| Setting | Default | What it does |
|---|---|---|
| `sa2_render_height_handheld`, `sa2_render_height_docked` | 720 | The resolution, always the same one. Set both |
| `mgr_skip_logos` | false | Skips the company logos at the start |
| `mgr_check_ahead` | true | Uses spare CPU cores to draw faster. If models flicker, try false |
| `mgr_gpu_all_backends` | true | Uses the whole GPU to draw. If parts of the picture are missing, try false |
| `mgr_frame_counter` | 0 | 1 shows the frame rate, 2 also the times |

## Problems

- **Xbox buttons?** The package was built without the PS3's pictures. See
  [the PS3's buttons](docs/BUILD.md#the-ps3s-buttons-and-movies).
- **Cutscenes at 30 fps?** The game itself draws its live cutscenes at 30.
- **Something else?** Open an [issue](../../issues) with your PS4 model and firmware, what you were doing, and the newest
  log from `/data/MGR/logs/`.

How it works inside: [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Credits and licence

This is an independent project. It started from [MGR-PS4](https://github.com/iHaiDeeZ/MGR-PS4) v00.09 by iHaiDeeZ and
builds on [mgr-nx-deko](https://github.com/tuancapoo/mgr-nx-deko) by tuancapoo, [ReXGlue](https://github.com/rexglue/rexglue-sdk),
[Xenia](https://xenia.jp), [Renut](https://github.com/masterspike52/reNut) and many others: see [CREDITS.md](CREDITS.md).
None of them are responsible for this version; please report its problems here.

[GPL-3.0](LICENSE). A fan project with no ties to Konami, PlatinumGames, Sony or Microsoft. Their names and trademarks
belong to them.
