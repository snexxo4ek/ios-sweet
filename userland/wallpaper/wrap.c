/*
 * sweet-poster-wrap: stands in for /Applications/PosterBoard.app/PosterBoard, the way topaz's
 * bbd_wrap.c stands in for /usr/libexec/backboardd.
 *
 * launchd/FrontBoard do not pass DYLD_* variables from a job to a platform binary (topaz's
 * bbd_wrap.c says so for backboardd, and a job's EnvironmentVariables therefore cannot load
 * libsweet-poster.dylib into PosterBoard). So the real binary is moved to
 * /Applications/PosterBoard.app/real/PosterBoard (tools/sweet-root-tweaks.py, poster_inject())
 * and this wrapper, at the original path, adds the dylib to DYLD_INSERT_LIBRARIES and execs the
 * real one: same pid, same Mach services, same argv.
 *
 * The dylib is userland/wallpaper/inject_poster.c (HakiOS, APSL-2.0): it makes PosterBoard pick
 * CollectionsPoster with the default wallpaper instead of com.apple.MercuryPoster, whose Metal
 * scene this port cannot draw (the black wallpaper).
 */
#include <stdlib.h>
#include <unistd.h>

#define REAL  "/Applications/PosterBoard.app/real/PosterBoard"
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
