# ps4-kit

The PS4 base this port links against: toolchain set-up, runtime, Mesa RADV for the PS4, the Vulkan swapchain, packaging
and the profile tool.

It is made by ShiroKlein (iHaiDeeZ) and is under the [MIT licence](LICENSE). This is a copy of
[ps4-kit](https://github.com/iHaiDeeZ/ps4-kit) at `6a80791`, without its samples, notes and other tools, and with two
Mesa patches of its newer version `a591304`: `0032` (a pipeline switch emits only the shaders that change) and `0036` (all
8 render backends). Three files of `scripts/` are changed or new, for
packages of many GB: `make-pkg.sh`, `gp4-fix-dirs.py` (both take links) and `fix-pkgtool.py` (a sum in the toolchain's
PkgTool). The licence was added to ps4-kit later, in `79d173b`. The Mesa patches are under Mesa's MIT licence, and
`runtime/third_party/dlmalloc` keeps Doug Lea's notice.

`scripts/setup-linux.sh` copies it to `~/ps4-kit` and builds its libraries there.
