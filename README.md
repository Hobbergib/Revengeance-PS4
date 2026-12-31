<p align="center">
  <img src="docs/images/banner.png" alt="Revengeance PS4" width="100%">
</p>

**Metal Gear Rising: Revengeance, running natively on a jailbroken PS4.** The Xbox 360 game's code is translated to C++
and compiled for the PS4. It isn't an emulator.

- **PlayStation buttons:** the PS3 version's own, in all 7 languages, with a DualShock 4 on the controller screens.
- **Sharper movies:** the PS3 version's, at 1280x720 and about three times the data rate.
- **A locked 60 fps:** the goal, at 720p first and at 1080p if the PS4 can hold it.
- **Nothing on top:** no extra menu, no overlay, no upscaler.

> **Where it stands:** it plays on a PS4 (`v00.16`), past Metal Gear RAY and into chapter 2 without errors. It isn't at
> 60 yet: about 40 fps in heavy scenes, and down to 20 when you slice in Blade Mode.

## Build it

There is no package to download: **[build your own](docs/BUILD.md)** from your copy of the Xbox 360 version, and of the
PS3 version for its buttons and movies. No game files are in this repository.

## Controls

**OPTIONS** pauses, a press of the **touch pad** opens the codec, and Ripper Mode is on **L3 + R3**.

## Settings

You don't need any. They are in `/data/MGR/mgr.toml`, written on the first start and read at every start.

| To | Write |
|---|---|
| Skip the company logos at the start | `mgr_skip_logos = true` |
| Show the frame rate | `mgr_frame_counter = 1` |
| Play at 1080p (may not hold 60 fps) | `sa2_render_height_handheld = 1080`<br>`sa2_render_height_docked = 1080` |
| Fix models that flicker | `mgr_check_ahead = false` |
| Fix missing parts of the picture | `mgr_gpu_all_backends = false` |

## Credits

Started from [MGR-PS4](https://github.com/iHaiDeeZ/MGR-PS4) v00.09 by iHaiDeeZ, and builds on
[mgr-nx-deko](https://github.com/tuancapoo/mgr-nx-deko) by tuancapoo, [ReXGlue](https://github.com/rexglue/rexglue-sdk),
[Xenia](https://xenia.jp), [Renut](https://github.com/masterspike52/reNut) and [many others](CREDITS.md). None of them
are responsible for this version: please report its problems here.

[GPL-3.0](LICENSE). A fan project with no ties to Konami, PlatinumGames, Sony or Microsoft, whose names and trademarks
belong to them.
