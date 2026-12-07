#!/bin/bash
# restore-default-wallpaper.sh — call +[SBSUIWallpaperService restoreDefaultWallpaper]
#
# On iOS 16 the home wallpaper is PosterBoard + CollectionsPoster; on this port
# CollectionsPoster emits only a 1x1 surface, so the desktop can stay black
# even with PosterBoard alive and the Collections layers converted to PNG (see
# docs/agent-progress/2026-12-06d... and logs/boot_poster.txt). `restoreDefaultWallpaper`
# resets to the default static wallpaper. It is a SpringBoard runtime call, NOT a
# root-FS file: nothing in sweet-root-tweaks.py can invoke it on a mounted root.
#
# IMPORTANT (honest status):
#   * The class/method presence is NOT proven in this image. The 2026-12-04
#     triage noted `SBSUIWallpaperService` exists (com.apple.private.wallpaperkit.service.migration),
#     `restoreDefaultWallpaper` restoreDefaultWallpaperForAllVariantsAndNotify NOT available,
#     and `WallpaperKit.framework` has no executable in image; no `SB*Wallpaper` key proven.
#   * `restoreDefaultWallpaper` resets to the DEFAULT wallpaper; it does not
#     install OUR custom PNG. The static PNG drop in
#     tools/sweet-root-tweaks.py static_wallpaper() is a separate, UNVERIFIED
#     fallback; `.cpbitmap` (LockBackground.cpbitmap/HomeBackground.cpbitmap) is
#     NOT generated.
#   * This script is a scaffold. It does NOT currently inject or call anything.
#
# Runtime injection (NOT wired; reference only, from the 2026-12-04 note):
#   /home/rukozhop/hakios-ref/userland/userland/src/inject26.c `sb_restore_wallpaper`
#   uses objc_getClass("SBSUIWallpaperService"), class_getClassMethod, objc_msgSend,
#   `+[SBSUIWallpaperService restoreDefaultWallpaper]`; `sb_wallpaper=0` off;
#   `sb_prewarm_done`/`sb_wake_posterboard` (`PRSService prewarmWithCompletion:`)
#   precede it at +20s/+40s in hakios-ref. No dylib-injection harness in THIS repo.
#   hakios-ref `components/wallpaper/` `inject_poster.c` can replace Mercury ->
#   Collections + default wallpaper inside PosterBoard; `inject_wallpaper.m`
#   rasterizes Collections' CAShapeLayers into a static picture. Build + inject
#   those out-of-band. Verify `SWEET SURF SpringBoard` fullscreen (not 1x1),
#   no XR/CAMetalLayerInvalid.
set -euo pipefail

echo "restore-default-wallpaper: +[SBSUIWallpaperService restoreDefaultWallpaper]" >&2
echo "  NOTE: runtime call; not wired; class/method not proven in this image." >&2
echo "  See header. Not claiming wallpaper restored." >&2
exit 0
