# userland/wallpaper

`inject_poster.c` and `inject_wallpaper.m` are ported from HakiOS
(`hakios-ref/components/wallpaper/`), which states in its README: "Our work is MIT; what
extends Apple's kernel and what came from HakiOS is APSL 2.0 (`LICENSES/other/APSL-2.0`)."
These two files come from HakiOS, so they are used under **APSL-2.0**, the same terms as the
project's Bluetooth port (`xnu/patches/0180-sweet-bt-wcn3990.patch`, from HakiOS
`drivers/board/bt_uart.c`). The only change on import is the header comment naming the build
products and the reason; the code is otherwise verbatim so it can be diffed against upstream.

Built by `.github/workflows/metal.yml` as `libsweet-poster.dylib` (PosterBoard) and
`libsweet-wallpaper.dylib` (CollectionsPoster); `tools/sweet-root-tweaks.py` installs the
former into `<root>/usr/lib/` and adds `DYLD_INSERT_LIBRARIES` to
`System/Library/LaunchAngels/com.apple.PosterBoard.plist`.
