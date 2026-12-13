#!/usr/bin/env python3
"""Apply the SWEET bring-up changes to an iOS root made by tools/mkiosroot.sh.

  sudo sweet-root-tweaks.py MOUNTED_ROOT

MOUNTED_ROOT is the HFS+ image mounted read-write (Linux: run
`fsck.hfsplus -fy` on the image, then `mount -t hfsplus -o loop,force`).
Run as root (it writes root/mobile owned files). Idempotent. This is what
turned the plain mkiosroot.sh output into the images that reach the home
screen (image versions v8-v14 in NOTES.md):

  launchd.plist   _PanicOnCrash -> _PanicOnCrasX (a crashing daemon must not
                  panic the system); CommCenter jobs removed (no baseband: it
                  crash-loops and Setup blocks on its CoreTelephony XPC);
                  background daemons that crash-loop while the screen sleeps
                  (chronod, analyticsd, ReportCrash) removed; the 3D poster and
                  lock-screen widget app extensions unregistered (AegirPoster,
                  LockScreenPeopleWidget). PosterBoard and CollectionsPoster
                  stay: they host/provide the static wallpaper
  wallpaper       the Collections HEIC layers have no decoder in this userland,
                  so tools/sweet-root-fixes.py step `wallpaper` makes PNG twins
                  and repoints main.caml; run from here so one pass yields a
                  poster
  containers      /private/var/containers/{Bundle,Data/System,Shared/SystemGroup,Temp}
                  (on iOS they live on the data volume)
  migration       LastSystemVersion so DataMigration does not run for an hour
                  on every boot
  audio           VirtualAudio HAL plug-in disabled (mediaserverd crash)
  MediaToolbox    StartRecorderServer=false (camera filter prewarm calls a
                  NULL OpenGL function without a GPU -> mediaserverd crash loop)
  SpringBoard     BKNoWatchdogs (one slow CPU path, no scene-create watchdog
                  kills), no cloud-configuration UI
  QuartzCore      DeepFramebuffer/CAEnableDeepFramebuffer and WideColor off in
                  com.apple.CoreAnimation: CoreAnimation stops asking for an
                  XR/deep-framebuffer CAMetalLayer format, so no ten-bit surface
                  is even made
  Setup           skipped: SetupDone, SetupFinishedAllSteps, SetupVersion 11,
                  mini-buddy flags off
  activation      mobileactivationd data ark seeded; the actual Activated state
                  comes from its Hactivation branch, selected by the /chosen
                  security-status properties in tools/mkadt.py
  apps            third-party .app bundles dropped into /Applications/ are
                  indexed: stale LaunchServices/FrontBoard/lsd caches are
                  deleted so the next boot rescans, and (when the image has
                  /usr/bin/uicache) a launchd job runs `uicache -a` at load
"""
import glob, os, plistlib, shutil, subprocess, sys

BUILD, VERSION = '20H392', '16.7.16'
MOBILE = 501


def load(path):
    with open(path, 'rb') as f:
        return plistlib.load(f)


def save(path, data, uid, gid, mode, fmt=plistlib.FMT_BINARY):
    with open(path, 'wb') as f:
        plistlib.dump(data, f, fmt=fmt)
    os.chown(path, uid, gid)
    os.chmod(path, mode)


def merge_pref(root, name, values):
    """Merge keys into /var/mobile/Library/Preferences/NAME.plist (mobile, 0600)."""
    path = os.path.join(root, 'private/var/mobile/Library/Preferences', name + '.plist')
    data = load(path) if os.path.exists(path) else {}
    data.update(values)
    save(path, data, MOBILE, MOBILE, 0o600)
    print('pref', name, sorted(values))


def clear_pref_keys(root, name, keys, disabled=None):
    """Remove keys from NAME.plist and set `disabled` (a dict) false/true/value.

    Removing keys is not always safe (a default may still apply); setting them
    explicitly false is what `merge_pref` does. This removes stale entries AND
    applies `disabled`. Keys are reported, not claimed effective.
    """
    path = os.path.join(root, 'private/var/mobile/Library/Preferences', name + '.plist')
    data = load(path) if os.path.exists(path) else {}
    removed = [k for k in keys if k in data]
    for k in keys:
        data.pop(k, None)
    if disabled:
        data.update(disabled)
    save(path, data, MOBILE, MOBILE, 0o600)
    print('pref', name, 'cleared', sorted(removed), 'set', sorted(disabled or {}))


# Daemons that spin/crash while the display sleeps. They are launchd jobs, so
# removing the job is enough (same pattern as CommCenter). chronod (ChronoCore,
# lock-screen widgets), analyticsd (CoreAnalytics) and ReportCrash run in the
# background; on this port they burn a core and crash-loop when the screen is
# off. PosterBoard is deliberately NOT removed: it hosts the static
# CollectionsPoster that provides the wallpaper, and logs/boot_log.txt has no
# CRASH PosterBoard. Re-add it if a future image shows the crash loop.
DISABLED_DAEMONS = {
    'com.apple.CommCenter',     # no baseband (existing reason)
    'com.apple.chronod',
    'com.apple.analyticsd',
    'com.apple.ReportCrash',
    # 2026-12-12: VisionKit's in-process image analyser (VKImageAnalyzerMadInterface) sends a
    # multi-part request to mediaanalysisd and waits for the reply: logs/boot_log.txt has a 4 s
    # UI stall whose only blocked thread resolves to
    # -[VKImageAnalyzerMadInterface handleCompletionForMultiPartRequest:...]_block_invoke_4, and
    # MobilePhone was killed by the watchdog at the same code. With the daemon gone the request
    # fails at once instead of holding the UI (Visual Look Up / Live Text stop working; the
    # Emoji/static wallpapers and the rest are unaffected).
    'com.apple.mediaanalysisd',
    'com.apple.mediaanalysisd.service',
    'com.apple.photoanalysisd',
}

# App extensions are launched through launchd's AppExtensions table, not through
# LaunchDaemons, so they need their own entry removed. AegirPoster is the 3D
# (Metal) poster and LockScreenPeopleWidget a lock-screen widget provider; both
# crash-loop with PosterBoard/SpringBoard. CollectionsPoster is the static
# WallpaperKit poster and stays registered: it is the wallpaper provider.
DISABLED_EXTENSIONS = {
    '/System/Library/CoreServices/AegirProxyApp.app/PlugIns/AegirPoster.appex',
    '/Applications/PeopleViewService.app/PlugIns/LockScreenPeopleWidget_iOSExtension.appex',
}

# LaunchServices-lsd/FrontBoard/installd caches. They are derived data: deleting
# them only makes the next boot rebuild the application list from /Applications/
# (and from the system directories), which is what makes a side-loaded bundle
# appear. Note that installd's staging directory is not touched: it is not a
# cache of what is installed.
APP_CACHE_PATHS = (
    'private/var/mobile/Library/Caches/com.apple.mobile.installation.plist',
    'private/var/mobile/Library/Caches/com.apple.LaunchServices',
    'private/var/mobile/Library/Caches/com.apple.lsd',
    'private/var/mobile/Library/LaunchServices',
    'private/var/mobile/Library/MobileInstallation/LastLaunchServicesMap.plist',
    'private/var/mobile/Library/FrontBoard',
    'private/var/installd/Library/Caches',
)


def launchd(root):
    path = os.path.join(root, 'System/Library/xpc/launchd.plist')
    st = os.stat(path)
    plist = load(path)
    jobs = plist['LaunchDaemons']
    renamed = 0
    for job in jobs.values():
        if '_PanicOnCrash' in job:
            job['_PanicOnCrasX'] = job.pop('_PanicOnCrash')
            renamed += 1
    removed = [k for k, j in jobs.items() if j.get('Label') in DISABLED_DAEMONS]
    for k in removed:
        del jobs[k]
    extensions = plist.get('AppExtensions', {})
    unregistered = [k for k in extensions if k in DISABLED_EXTENSIONS]
    for k in unregistered:
        del extensions[k]
    save(path, plist, st.st_uid, st.st_gid, st.st_mode & 0o7777)
    print(f'launchd.plist: {renamed} _PanicOnCrash renamed, {len(removed)} background jobs removed, '
          f'{len(unregistered)} app extensions unregistered')


def containers(root):
    base = os.path.join(root, 'private/var/containers')
    for sub, uid in (('Bundle', 33), ('Data/System', 0), ('Shared/SystemGroup', 0), ('Temp', 0)):
        d = os.path.join(base, sub)
        if not os.path.isdir(d):
            os.makedirs(d)
            os.chown(d, uid, uid)
            os.chmod(d, 0o755)
            print('mkdir', d)


def find_container(root, kind, identifier):
    for meta in glob.glob(os.path.join(root, 'private/var/containers', kind, '*',
                                       '.com.apple.mobile_container_manager.metadata.plist')):
        if load(meta).get('MCMMetadataIdentifier') == identifier:
            return os.path.dirname(meta)
    return None


def activation(root):
    c = find_container(root, 'Data/System', 'com.apple.mobileactivationd')
    if c is None:
        print('warning: no mobileactivationd system container in the image; skipped data ark')
        return
    d = os.path.join(c, 'Library/internal')
    os.makedirs(d, exist_ok=True)
    os.chown(d, MOBILE, MOBILE)
    os.chmod(d, 0o755)
    save(os.path.join(d, 'data_ark.plist'), {
        '-ActivationState': 'Activated', '-BrickState': False,
        '-BuildVersion': BUILD, '-ProductVersion': VERSION,
        '-DataMigrationCompleted': True, '-PreSydroDataMigrationCompleted': True,
    }, MOBILE, MOBILE, 0o600)
    print('data ark', d)


def audio(root):
    src = os.path.join(root, 'Library/Audio/Plug-Ins/HAL/VirtualAudio.plugin')
    dst_dir = os.path.join(root, 'Library/Audio/Plug-Ins/HAL.disabled')
    if os.path.exists(src):
        os.makedirs(dst_dir, exist_ok=True)
        shutil.move(src, dst_dir)
        print('VirtualAudio.plugin disabled')
    for conf in glob.glob(os.path.join(root, 'System/Library/Frameworks/MediaToolbox.framework/*/SubServerConfiguration.plist')):
        st = os.stat(conf)
        data = load(conf)
        data['StartRecorderServer'] = False
        save(conf, data, st.st_uid, st.st_gid, st.st_mode & 0o7777, plistlib.FMT_XML)
        print('StartRecorderServer off', os.path.relpath(conf, root))


def wallpaper(root):
    """Give the Collections poster PNG layers: this userland has no HEIC decoder.

    The conversion and main.caml edit live in tools/sweet-root-fixes.py (step
    `wallpaper`; needs heif-convert/magick/convert/vips). Run it here so one
    pass over the root yields a poster; a missing converter is reported and
    does not stop the rest of the tweaks.
    """
    fixes = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sweet-root-fixes.py')
    if not os.path.exists(fixes):
        print('wallpaper: tools/sweet-root-fixes.py not found; skipped')
        return
    print('wallpaper: tools/sweet-root-fixes.py --only wallpaper')
    r = subprocess.run([sys.executable, fixes, root, '--only', 'wallpaper'])
    if r.returncode != 0:
        print(f'wallpaper: sweet-root-fixes.py exited {r.returncode}; step skipped')
    static_wallpaper(root)


def static_wallpaper(root):
    """Fallback: drop a static PNG + Wallpaper.plist into SpringBoard.

    On iOS 16 the home wallpaper is normally provided by PosterBoard +
    CollectionsPoster; on this port CollectionsPoster only emits a 1x1 surface
    (see docs/agent-progress/2026-12-06d... and the boot_poster log), so the
    desktop can stay black even with PosterBoard alive and the Collections
    layers converted to PNG. This is a best-effort, UNVERIFIED fallback for
    the case where we cannot make CollectionsPoster render: it does NOT depend
    on CollectionsPoster. It does NOT produce a .cpbitmap, and it does NOT call
    +[SBSUIWallpaperService restoreDefaultWallpaper] (that is a SpringBoard
    runtime call, not a root-FS file); see tools/restore-default-wallpaper.sh.
    hakios-ref (not in this repo; /home/rukozhop/hakios-ref) has
    userland/userland/src/inject26.c sb_restore_wallpaper + components/wallpaper/
    inject_poster.c + inject_wallpaper.m; not built here.
    A no-op if no PNG was converted; does not stop other tweaks.
    """
    base = os.path.join(root, 'Library/Wallpaper/Collections')
    pngs = []
    if os.path.isdir(base):
        for d, _, files in os.walk(base):
            pngs += [os.path.join(d, f) for f in files if f.lower().endswith('.png')]
    sb = os.path.join(root, 'private/var/mobile/Library/SpringBoard')
    try:
        os.makedirs(sb, exist_ok=True)
    except OSError as ex:
        print(f'static wallpaper: cannot make {sb}: {ex}')
        return
    if not pngs:
        print('static wallpaper: no converted PNG found; skipped')
        return
    src = sorted(pngs)[0]
    dst_png = os.path.join(sb, 'WallpaperStatic.png')
    try:
        shutil.copyfile(src, dst_png)
        os.chmod(dst_png, 0o644)
    except OSError as ex:
        print(f'static wallpaper: cannot copy {src}: {ex}')
        return
    plist_path = os.path.join(sb, 'Wallpaper.plist')
    try:
        with open(plist_path, 'wb') as f:
            plistlib.dump({'WallpaperStaticPNG': 'WallpaperStatic.png',
                           'WallpaperType': 'static'}, f)
    except OSError as ex:
        print(f'static wallpaper: cannot write {plist_path}: {ex}')
        return
    print(f'static wallpaper: {os.path.basename(src)} -> {os.path.relpath(dst_png, root)} + Wallpaper.plist (UNVERIFIED; '
          'not .cpbitmap; runtime restoreDefaultWallpaper separate)')


# Where the pieces of a metal/userland payload have to end up. The Metal build's pay/ mirrors
# the root already (pay/System/Library/Extensions/RedwoodMetal.bundle); the GL library and the
# wallpaper dylibs are build outputs with fixed destinations:
#   topaz_inject.c (inserted into backboardd) dlopens /topaz/lib/libtopaz-gl.dylib;
#   the poster dylib is loaded from /usr/lib by the LaunchAngels plist.
PAYLOAD_MAP = (
    ('gpu', 'topaz/lib'),           # metal.yml before 2026-12-12 put the GL build here
    ('wallpaper', 'usr/lib'),       # ... and the poster dylibs here
    ('topaz/lib', 'topaz/lib'),
    ('usr/lib', 'usr/lib'),
)


def payload_install(root, payload):
    """Install an artifact's pay/ tree into the root at the paths the phone loads from.

    `cp -a pay/. /mnt/iosroot/` is not enough for the 2026-12-12 artifact: it put
    libtopaz-gl.dylib at <root>/gpu/ (the loader reads /topaz/lib/) and the poster dylibs at
    <root>/wallpaper/ (loaded from /usr/lib/), so the CoreImage fix and the wallpaper never
    ran (NOTES 2026-12-12j). This maps both the old and the new layout. Files that are
    already root-relative (System/..., usr/..., private/...) are copied as they are.
    """
    if not os.path.isdir(payload):
        print(f'payload: {payload} is not a directory; skipped')
        return 0
    copied = 0
    for sub, dest in PAYLOAD_MAP:
        src = os.path.join(payload, sub)
        if not os.path.isdir(src):
            continue
        dst = os.path.join(root, dest)
        os.makedirs(dst, exist_ok=True)
        for name in os.listdir(src):
            f = os.path.join(src, name)
            if not os.path.isfile(f):
                continue
            try:
                shutil.copy2(f, os.path.join(dst, name))   # keeps the mode: a dylib, not 0644
                os.chmod(os.path.join(dst, name), 0o755)
                copied += 1
            except OSError as ex:
                print(f'payload: cannot install {f}: {ex}')
    # the Metal plug-in and anything else already laid out as the root
    for top in ('System', 'usr', 'private', 'Library', 'topaz'):
        src = os.path.join(payload, top)
        if not os.path.isdir(src):
            continue
        for d, _, files in os.walk(src):
            rel = os.path.relpath(d, payload)
            dst_dir = os.path.join(root, rel)
            os.makedirs(dst_dir, exist_ok=True)
            for name in files:
                try:
                    # copy2, not copyfile: the Metal bundle and metaltest must stay executable
                    shutil.copy2(os.path.join(d, name), os.path.join(dst_dir, name))
                    copied += 1
                except OSError as ex:
                    print(f'payload: cannot install {os.path.join(d, name)}: {ex}')
    print(f'payload: {copied} file(s) from {payload} into {root} (gpu->topaz/lib, wallpaper->usr/lib, '
          'root-relative trees as they are)')
    return copied


def poster_inject(root, dylib=None):
    """Give PosterBoard libsweet-poster.dylib, through a wrapper (2026-12-12/13).

    PosterBoard's first poster on this product type is com.apple.MercuryPoster (a Metal 3D
    scene) and CollectionsPoster only emits a 1x1 surface, so the wallpaper is black.
    userland/wallpaper/inject_poster.c (HakiOS, APSL-2.0) makes PosterBoard pick
    CollectionsPoster with the default wallpaper.

    launchd/FrontBoard do not pass DYLD_* variables from a job to a platform binary (topaz's
    bbd_wrap.c says so for backboardd), so a LaunchAngels EnvironmentVariables entry does NOT
    load the dylib. The first version moved the real binary to real/PosterBoard and put the
    wrapper at the app's executable path; BackBoardServices then trapped in
    ___BKSHIDEvent__BUNDLE_IDENTIFIER_FOR_CURRENT_PROCESS_IS_NIL__ because the main executable
    was no longer inside the .app (SIGTRAP, before any poster). Now the wrapper is a second
    file inside the bundle, PosterBoard.app/sweet-wrap, and Info.plist's CFBundleExecutable
    points at it; the real binary stays at PosterBoard.app/PosterBoard and the wrapper execs it.
    """
    installed = os.path.join(root, 'usr/lib/libsweet-poster.dylib')
    src = dylib or os.environ.get('SWEET_POSTER_DYLIB')
    if not src and os.path.isfile(installed):
        src = installed
    if not src or not os.path.isfile(src):
        print('poster: libsweet-poster.dylib not found (build metal.yml or install the payload); skipped')
        return
    try:
        os.makedirs(os.path.dirname(installed), exist_ok=True)
        if os.path.abspath(src) != os.path.abspath(installed):
            shutil.copyfile(src, installed)
        os.chmod(installed, 0o755)
    except OSError as ex:
        print(f'poster: cannot install {installed}: {ex}')
        return
    wrap = os.path.join(root, 'usr/libexec/sweet-poster-wrap')
    if not os.path.isfile(wrap):
        print('poster: dylib installed, but usr/libexec/sweet-poster-wrap is missing '
              '(install the metal payload first); PosterBoard not wrapped')
        return
    app = os.path.join(root, 'Applications/PosterBoard.app')
    real = os.path.join(app, 'PosterBoard')
    moved = os.path.join(app, 'real/PosterBoard')
    exe = os.path.join(app, 'sweet-wrap')
    plist_path = os.path.join(app, 'Info.plist')
    try:
        # undo what the first version did
        if not os.path.isfile(real) and os.path.isfile(moved):
            os.rename(moved, real)
            try:
                os.rmdir(os.path.join(app, 'real'))
            except OSError:
                pass
        if not os.path.isfile(real):
            print('poster: no Applications/PosterBoard.app/PosterBoard to wrap; skipped')
            return
        shutil.copyfile(wrap, exe)
        os.chmod(exe, 0o755)
        with open(plist_path, 'rb') as f:
            info = plistlib.load(f)
        if info.get('CFBundleExecutable') != 'sweet-wrap':
            backup = plist_path + '.orig'
            if not os.path.exists(backup):
                shutil.copyfile(plist_path, backup)
            info['CFBundleExecutable'] = 'sweet-wrap'
            with open(plist_path, 'wb') as f:
                plistlib.dump(info, f)
    except (OSError, ValueError) as ex:
        print(f'poster: cannot wrap PosterBoard: {ex}')
        return
    print(f'poster: {os.path.basename(src)} -> {os.path.relpath(installed, root)}; PosterBoard.app/sweet-wrap '
          f'is the entry point (CFBundleExecutable), real binary at {os.path.relpath(real, root)} -- '
          'Mercury -> Collections + default wallpaper, UNVERIFIED')


def apps(root):
    """Make iOS index the .app bundles copied into /Applications/.

    SpringBoard does not scan /Applications itself: LaunchServices (lsd) and
    FrontBoard build the application list from that directory and hand it to
    SpringBoard. On a real device installd/uicache tell lsd to rescan; on this
    port nothing does, so an app that is present on disk never gets an icon.

    Two independent steps, both safe to repeat:
      1. delete the caches lsd/FrontBoard/installd rebuild from scratch, so the
         first boot after this pass performs a full scan (no code signing here,
         so every bundle in /Applications/ is picked up);
      2. add an org.ios-sweet.uicache launchd job running `/usr/bin/uicache -a`
         at load, but only when that binary is actually in the image: a job
         pointing at a missing path would crash-loop like bluetoothd does.

    Neither step is device-verified; the boot log must show the app's exec or
    its icon. Deleting the caches costs one slower first boot.
    """
    removed = []
    for rel in APP_CACHE_PATHS:
        path = os.path.join(root, rel)
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
            removed.append(rel)
        elif os.path.exists(path):
            try:
                os.unlink(path)
                removed.append(rel)
            except OSError as ex:
                print(f'apps: cannot delete {rel}: {ex}')
    print(f'apps: {len(removed)} LaunchServices/FrontBoard cache(s) cleared'
          + (': ' + ', '.join(removed) if removed else ''))

    # Bundle ownership: iOS-third-party apps in /Applications are root:wheel.
    base = os.path.join(root, 'Applications')
    if os.path.isdir(base):
        fixed = 0
        for name in sorted(os.listdir(base)):
            if not name.endswith('.app'):
                continue
            bundle = os.path.join(base, name)
            try:
                st = os.lstat(bundle)
                if st.st_uid != 0 or st.st_gid != 0:
                    os.chown(bundle, 0, 0)
                    fixed += 1
                if st.st_mode & 0o777 != 0o755:
                    os.chmod(bundle, 0o755)
                    fixed += 1
            except OSError as ex:
                print(f'apps: cannot fix ownership of {name}: {ex}')
        print(f'apps: /Applications has {sum(n.endswith(".app") for n in os.listdir(base))} bundle(s), {fixed} fixed')

    uicache = os.path.join(root, 'usr/bin/uicache')
    path = os.path.join(root, 'System/Library/xpc/launchd.plist')
    st = os.stat(path)
    plist = load(path)
    jobs = plist['LaunchDaemons']
    key = '/System/Library/LaunchDaemons/org.ios-sweet.uicache.plist'
    stale = [k for k, j in jobs.items() if j.get('Label') == 'org.ios-sweet.uicache']
    if not os.path.exists(uicache):
        if stale:
            for k in stale:
                del jobs[k]
            save(path, plist, st.st_uid, st.st_gid, st.st_mode & 0o7777)
            print('apps: /usr/bin/uicache is gone; removed the org.ios-sweet.uicache job so it cannot crash-loop')
        else:
            print('apps: no /usr/bin/uicache in this image; only the cache reset was done '
                  '(copy uicache there to enable the launchd job)')
        return
    job = {
        'Label': 'org.ios-sweet.uicache',
        'ProgramArguments': ['/usr/bin/uicache', '-a'],
        'RunAtLoad': True,
        'UserName': 'root',
        'EnvironmentVariables': {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin'},
    }
    if stale == [key] and jobs[key] == job:
        print('apps: org.ios-sweet.uicache already present and current')
        return
    for k in stale:
        del jobs[k]
    jobs[key] = job
    save(path, plist, st.st_uid, st.st_gid, st.st_mode & 0o7777)
    print('apps: added launchd job org.ios-sweet.uicache (/usr/bin/uicache -a at load)')


def main():
    args = sys.argv[1:]
    poster_dylib = None
    payload = None
    if '--payload' in args:
        i = args.index('--payload')
        if i + 1 >= len(args):
            sys.exit(__doc__)
        payload = args[i + 1]
        del args[i:i + 2]
    if '--poster-dylib' in args:
        i = args.index('--poster-dylib')
        if i + 1 >= len(args):
            sys.exit(__doc__)
        poster_dylib = args[i + 1]
        del args[i:i + 2]
    if len(args) != 1 or not os.path.isdir(os.path.join(args[0], 'System/Library/xpc')):
        sys.exit(__doc__)
    root = args[0]
    if payload:
        payload_install(root, payload)
    launchd(root)
    containers(root)
    activation(root)
    audio(root)
    apps(root)
    wallpaper(root)
    poster_inject(root, poster_dylib)
    merge_pref(root, 'com.apple.migration', {
        'LastSystemVersion': BUILD,
        'DMUserDataDisposition': {'SyntheticDidUpgrade': False, 'buildVersion': BUILD}})
    merge_pref(root, 'com.apple.springboard', {
        'BKNoWatchdogs': True,
        'FBLaunchWatchdogExceptions': {'com.apple.purplebuddy': 100.0},
        'MCForceShowCloudConfigurationUI': False})
    # --- 2026-12-13: the side button, and the power menu ---------------------
    # On iOS 16 a long press on the side button starts Siri; the power menu is side+volume. Siri
    # cannot work on this port (no Apple ID, no assistant backend), so the press only got in the
    # way. These are the documented preference gates (com.apple.assistant.support's
    # "Assistant Enabled" and SpringBoard's SBAssistant* keys); with Siri off the same press
    # reaches the system's power menu ("Shut Down"/"Restart"), which 0186 now answers with PSCI.
    # UNVERIFIED key names: unknown keys are inert, and a key that does not exist here changes
    # nothing.
    merge_pref(root, 'com.apple.assistant.support', {
        'Assistant Enabled': False,
        'Siri Enabled': False,
        'Dictation Enabled': False})
    merge_pref(root, 'com.apple.springboard', {
        'SBAssistantEnabled': False,
        'SBAssistantActivationVoice': False,
        'SBAssistantActivationHardwareButton': False})
    # --- Faster UI + less blur (UNVERIFIED keys) ---------------------------
    # Goal: stop heavy blur shaders on app open + home. On iOS the single
    # documented user switch is Accessibility Reduce Transparency; SpringBoard
    # reads `accessibilityReduceTransparency`, which libAccessibility backs
    # (UIAccessibilityIsReduceTransparencyEnabled). We set the known
    # `ReduceTransparencyEnabled` in com.apple.Accessibility, mirror the
    # `ReduceTransparency` name, and set conservative SpringBoard aliases. Not
    # every key is proven to exist; unknown keys are inert. We can't rebuild
    # blur shaders, and can't prove `blur` itself is disabled; this only
    # toggles preference gates where iOS has them. Because blur is suspected on
    # app-open + home but rendering still runs on this port, this may not remove
    # all shader cost. Not device-verified.
    merge_pref(root, 'com.apple.Accessibility', {
        'ReduceTransparencyEnabled': True,
        'ReduceTransparency': True,
        'ReduceMotionEnabled': True})       # fewer animation shaders, harmless if unused
    merge_pref(root, 'com.apple.springboard', {
        'SBDisableBlur': True,
        'SBDisableBlurFolders': True,
        'SBDisableFolderBlur': True,
        'SBDisableBlurWallpaper': True,
        'SBDisableWallpaperBlur': True,
        'SBDisableBlurOnAppOpen': True,
        'SBDisableBlurInFolders': True,
        'SBFolderBlur': False,
        'SBWallpaperBlur': False})
    # --- Remove red rdar / InternalUI status-bar bar -----------------------
    # iOS prints a debug status bar with `😳 rdar:...` when a build flag or
    # pref exposes InternalUI. Known UIKit key `UIStatusBarShowBuildVersion`
    # prints build version in the status bar; `SBShowRdarStatusBar`,
    # `AppleInternal` are the requested checks. We both REMOVE stale keys and
    # write NO/false, in SpringBoard + GlobalPreferences (+ com.apple.UIKit /
    # com.apple.springboard). Unknown keys are inert; we can't find an rdar
    # string in the shared cache to confirm which key this build reads. Not
    # device-verified.
    SB_RDAR_KEYS = ['SBShowRdarStatusBar', 'AppleInternal', 'UIStatusBarShowBuildVersion',
                    'SBShowBuildVersion', 'ShowBuildVersion', 'UIStatusBarShowRdar',
                    'SBStatusBarShowRdar', 'SBInternalUI', 'InternalUI']
    SB_RDAR_DISABLED = {k: False for k in SB_RDAR_KEYS}
    clear_pref_keys(root, 'com.apple.springboard', SB_RDAR_KEYS, SB_RDAR_DISABLED)
    clear_pref_keys(root, 'com.apple.springboard', ['AppleInternalUI', 'SBShowRdar', 'ShowRdarStatusBar'])
    clear_pref_keys(root, '.GlobalPreferences', SB_RDAR_KEYS, SB_RDAR_DISABLED)
    merge_pref(root, 'com.apple.UIKit', {'UIStatusBarShowBuildVersion': False})
    merge_pref(root, 'GlobalPreferences', {k: False for k in SB_RDAR_KEYS})
    # --- Idle auto-off -----------------------------------------------------
    # logs/boot_safari_ok.txt (2026-12-10) settles the question this block used
    # to leave open: SpringBoard never asks for the display off. That log has 12
    # display-off transitions: 11 follow a "SWEET KEYS: key=0 down=1" 4-13 lines
    # earlier (the side button), and the 12th is SpringBoard's own boot-time
    # open of IOPMrootDomain. The longest stretch with the panel on and no touch
    # is 34 s, and there is no lock-screen, idle-timer, PowerAssertion or
    # PreventUserIdleDisplaySleep line anywhere in the log. `AutoLockTime` is a
    # string that exists in IdleTimerServices/SpringBoard, but nothing proves
    # this root's SpringBoard reads it, and the keys written before
    # (AutoLockType=0, SBIdleTime*, SBDimTime, ScreenAutoLockTime) were guesses;
    # AutoLockType 0 may well mean "never" itself. So write the one observed
    # name only, and do not claim it works.
    # The timer that does work is the kernel's own (0182, boot-arg sweetidle=N):
    # it taps the power key through the same HID path as the side button after N
    # s without a touch or a frame, so backboardd blanks the panel and
    # SpringBoard locks. tools/sweet-gpu-image.sh takes SWEETIDLE=N.
    merge_pref(root, 'com.apple.springboard', {'AutoLockTime': 30})
    # metal 0025. QuartzCore reads these from its own domain in every process that links
    # it; 0186r wrote CA keys into com.apple.backboardd only, where nothing reads them. The
    # two names asked for are DeepFramebuffer/WideColor; the long spelling of the first is
    # the one METAL_FINDINGS section 4 read out of QuartzCore's binary, so it is written too
    # (an unknown key costs nothing). With these NO the wide-colour gate is shut before a
    # surface is made, which is cheaper than the driver's substitution of 550-555 and is the
    # same switch the reference flipped in its device tree (artwork-display-gamut sRGB).
    # Not device-verified here.
    merge_pref(root, 'com.apple.CoreAnimation', {
        'DeepFramebuffer': False,
        'CAEnableDeepFramebuffer': False,
        'WideColor': False})
    merge_pref(root, 'com.apple.purplebuddy', {
        'SetupDone': True, 'SetupFinishedAllSteps': True, 'SetupVersion': 11,
        'daemonizeNeedsToRun': False})
    merge_pref(root, 'com.apple.purplebuddy.notbackedup', {
        k: False for k in ('ShouldRunDiagnosticsMiniBuddy', 'ShouldRunHSA2MiniBuddy',
                           'ShouldRunKeychainSyncMiniBuddy', 'ShouldRunMesaMiniBuddy',
                           'ShouldRunPaymentMiniBuddy', 'ShouldRunStandardMiniBuddy',
                           'SilentICDPUpgrade')})
    merge_pref(root, 'com.apple.managedconfiguration.notbackedup', {
        'LockdownActivationIndicatesCloudConfigurationAvailable': False})


if __name__ == '__main__':
    main()
