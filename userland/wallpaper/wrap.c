/*
 * sweet-poster-wrap: stands in for /Applications/PosterBoard.app/PosterBoard, the way topaz's
 * bbd_wrap.c stands in for /usr/libexec/backboardd.
 *
 * launchd/FrontBoard do not pass DYLD_* variables from a job to a platform binary (topaz's
 * bbd_wrap.c says so for backboardd, and a job's EnvironmentVariables therefore cannot load
 * libsweet-poster.dylib into PosterBoard). tools/sweet-root-tweaks.py (poster_inject()) puts
 * this wrapper at /Applications/PosterBoard.app/sweet-wrap and sets the bundle's
 * CFBundleExecutable to it; the real binary stays at its own path
 * (/Applications/PosterBoard.app/PosterBoard) and the wrapper execs it.
 *
 * Why not move the real binary aside (the first version did): BackBoardServices traps in
 * ___BKSHIDEvent__BUNDLE_IDENTIFIER_FOR_CURRENT_PROCESS_IS_NIL__ when the main executable is not
 * inside the .app, because CFBundleGetMainBundle() then has no Info.plist: PosterBoard crashed
 * with SIGTRAP before it ever asked for a poster. Keeping both binaries inside the bundle keeps
 * the identifier.
 *
 * The dylib is userland/wallpaper/inject_poster.c (HakiOS, APSL-2.0): it makes PosterBoard pick
 * CollectionsPoster with the default wallpaper instead of com.apple.MercuryPoster, whose Metal
 * scene this port cannot draw (the black wallpaper).
 */
#include <stdlib.h>
#include <unistd.h>

#define REAL  "/Applications/PosterBoard.app/PosterBoard"
#define DYLIB "/usr/lib/libsweet-poster.dylib"

int
main(int argc, char *argv[])
{
	(void)argc;
	if (access(DYLIB, R_OK) == 0) {
		setenv("DYLD_INSERT_LIBRARIES", DYLIB, 1);
	}
	execv(REAL, argv);
	return 127;
}
