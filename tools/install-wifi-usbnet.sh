#!/bin/bash
# Install the prebuilt Wi-Fi + USB-network payload into the sweet iOS root image.
#
#   sudo tools/install-wifi-usbnet.sh [--dry-run] [--skip-rmtfs] [--console]
#                                     [--accept-rebuilt]
#
# 1. fsck.hfsplus -fy and mount ROOT_IMG at MNT;
# 2. /private/var/local/bin/{wland,netsvc} (0755, root:wheel);
# 3. Wi-Fi/modem firmware into /private/var/local/fw/modem (bdwlan.bin -> bdwlan.b00)
#    and the EFS images into /private/var/local/fw/rmtfs;
# 4. add the org.ios-sweet.wland and org.ios-sweet.netsvc launchd jobs, delete
#    /private/var/local/wland.boot, unmount, rebuild OUT_SIMG with raw2simg.py.
#
# Defaults (override with the environment):
#   ROOT_IMG  /media/rukozhop/data1/ios-sweet-data/ios16-root.img
#   OUT_SIMG  /media/rukozhop/data1/ios-sweet-data/ios16-wifi.simg
#   WIFI_SRC  /tmp/wifi-0239                     (wland, netsvc, SHA256SUMS[,
#                                                 wifi-build.json])
#   MODEM_FW  /media/rukozhop/data1/ios-sweet-data/modem_fw
#   RMTFS_FW  /media/rukozhop/data1/ios-sweet-data/rmtfs_fw
#   MNT       /mnt/iosroot
#
# The default binaries are the DC28088/ios-sweet artifact sweet-wifi-0239-ios16
# (donor Yofuness/ios-sunfish @f09fdb5 + userspace/wifi/wland-0239/0001..0012).
# A rebuilt wland (workflow wifi.yml, artifact wland-4mb: same donor and patches,
# rmtfs BUF_SIZE raised to 4 MiB) is accepted as-is: each binary is checked
# against its SHA256SUMS entry and, when they disagree, against the artifact's
# own wifi-build.json `files` map.  An artifact without either manifest needs
# --accept-rebuilt, which only warns and prints the installed hashes.
# --console also runs tools/patch-launchd-plist.py on the two jobs
# (stdout/stderr to /dev/console); that helper additionally renames _PanicOnCrash in
# every job, so it is opt-in. --skip-rmtfs allows an install without the EFS images.
#
# The image is modified in place; keep the original ios16-root.simg as rollback.
# Flashing userdata is destructive: confirm with the user before fastboot flash.
set -euo pipefail

DATA=/media/rukozhop/data1/ios-sweet-data
ROOT_IMG=${ROOT_IMG:-$DATA/ios16-root.img}
OUT_SIMG=${OUT_SIMG:-$DATA/ios16-wifi.simg}
WIFI_SRC=${WIFI_SRC:-/tmp/wifi-0239}
MODEM_FW=${MODEM_FW:-$DATA/modem_fw}
RMTFS_FW=${RMTFS_FW:-$DATA/rmtfs_fw}
MNT=${MNT:-/mnt/iosroot}
DRY=0
SKIP_RMTFS=0
CONSOLE=0
ACCEPT_REBUILT=0
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)

usage() { sed -n '2,35p' "$0"; }
say()   { printf '* %s\n' "$*"; }
warn()  { printf 'warning: %s\n' "$*" >&2; }
die()   { printf 'error: %s\n' "$*" >&2; exit 1; }

for a in "$@"; do
	case $a in
	--dry-run)    DRY=1 ;;
	--skip-rmtfs) SKIP_RMTFS=1 ;;
	--console)    CONSOLE=1 ;;
	--accept-rebuilt) ACCEPT_REBUILT=1 ;;
	-h|--help)    usage; exit 0 ;;
	*)            die "unknown argument: $a (see --help)" ;;
	esac
done

need() { [ -e "$1" ] || die "missing input: $1"; }

# ---- preflight: everything must be present before the image is touched --------
tools=()
for t in fsck.hfsplus mount umount mountpoint python3 install sha256sum; do
	command -v "$t" >/dev/null 2>&1 || tools+=("$t")
done
[ ${#tools[@]} -eq 0 ] || die "missing host tools: ${tools[*]}"
[ -f "$ROOT_IMG" ] || die "no root image: $ROOT_IMG"
[ "$OUT_SIMG" != "$ROOT_IMG" ] || die "OUT_SIMG must differ from ROOT_IMG"
case $(basename "$OUT_SIMG") in
ios16-root.simg|ios16-root-rollback.simg)
	die "refusing to overwrite $OUT_SIMG (pick another name, e.g. ios16-wifi.simg)" ;;
esac

need "$WIFI_SRC/wland"
need "$WIFI_SRC/netsvc"
# Accept both the published donor artifact (SHA256SUMS) and a rebuilt wland
# (wifi.yml -> wland-4mb, whose SHA256SUMS describes its own bytes).  A rebuilt
# binary placed next to the donor's old SHA256SUMS still passes when the
# artifact's wifi-build.json lists it.
python3 - "$WIFI_SRC" "$ACCEPT_REBUILT" <<'PY' ||
import hashlib, json, pathlib, sys

src = pathlib.Path(sys.argv[1])
accept = sys.argv[2] == '1'
names = ('wland', 'netsvc')
actual = {n: hashlib.sha256((src / n).read_bytes()).hexdigest() for n in names}

sums = {}
sp = src / 'SHA256SUMS'
if sp.exists():
	for line in sp.read_text().splitlines():
		line = line.strip()
		if not line or line.startswith('#'):
			continue
		parts = line.split(None, 1)
		if len(parts) == 2:
			sums[parts[1].lstrip('*')] = parts[0].lower()

manifest = {}
mp = src / 'wifi-build.json'
if mp.exists():
	try:
		manifest = {k: str(v).lower()
			    for k, v in (json.loads(mp.read_text()).get('files') or {}).items()}
	except (OSError, ValueError) as e:
		raise SystemExit(f'error: {mp}: {e}')

bad = []
for n in names:
	a = actual[n]
	s = sums.get(n)
	m = manifest.get(n)
	if s == a:
		print(f'ok   {n} sha256 {a} (SHA256SUMS)')
	elif m == a:
		extra = ', SHA256SUMS is the donor build' if s else ''
		print(f'ok   {n} sha256 {a} (wifi-build.json{extra})')
	elif s or m:
		want = s or m
		if accept:
			print(f'warn {n} sha256 {a}, not the pinned {want}; '
			      'accepted with --accept-rebuilt', file=sys.stderr)
		else:
			bad.append(f'{n}: have {a}, expected {want}')
	elif accept:
		print(f'warn {n} sha256 {a}; no hash to compare, accepted with '
		      '--accept-rebuilt', file=sys.stderr)
	else:
		print(f'warn {n} sha256 {a}; not listed in SHA256SUMS/wifi-build.json',
		      file=sys.stderr)
for b in bad:
	print(f'error: {b}', file=sys.stderr)
if bad:
	print('error: artifact checksum mismatch (use --accept-rebuilt for a '
	      'deliberate rebuild)', file=sys.stderr)
sys.exit(1 if bad else 0)
PY
	die "checksum verification failed in $WIFI_SRC"

need "$MODEM_FW/wlanmdsp.mbn"
need "$MODEM_FW/modem.mdt"
need "$MODEM_FW/bdwlan.bin"
need "$MODEM_FW/modemr.jsn"
need "$MODEM_FW/modemuw.jsn"
[ -d "$MODEM_FW/modem_pr" ] || die "missing $MODEM_FW/modem_pr/"
shopt -s nullglob
MODEM_B=("$MODEM_FW"/modem.b[0-9][0-9])
shopt -u nullglob
[ ${#MODEM_B[@]} -gt 0 ] || die "no $MODEM_FW/modem.b?? segments"

RMTFS_NAMES=(modemst1 modemst2 fsg fsc)
RMTFS_SRCS=()
if [ "$SKIP_RMTFS" = 1 ]; then
	say "rmtfs: skipped on request (--skip-rmtfs)"
elif [ ! -d "$RMTFS_FW" ]; then
	die "no EFS images: $RMTFS_FW does not exist (use --skip-rmtfs only if they really are absent)"
else
	for n in "${RMTFS_NAMES[@]}"; do
		src=
		for cand in "$RMTFS_FW/$n.img" "$RMTFS_FW/$n"; do
			[ -f "$cand" ] && src=$cand && break
		done
		[ -n "$src" ] || die "missing EFS image $n(.img) in $RMTFS_FW"
		RMTFS_SRCS+=("$src")
	done
fi

# raw2simg emits one chunk per non-zero 4 KiB block: expect ~75% of the raw size.
[ -d "$(dirname "$OUT_SIMG")" ] || die "no output directory: $(dirname "$OUT_SIMG")"
avail_kb=$(df -Pk "$(dirname "$OUT_SIMG")" | awk 'NR == 2 { print $4 }')
need_kb=$(( $(stat -c %s "$ROOT_IMG") / 1024 * 3 / 4 ))
[ "$avail_kb" -ge "$need_kb" ] || die "not enough space for $OUT_SIMG: need ~$((need_kb / 1048576)) GiB, have $((avail_kb / 1048576)) GiB"

fw_count=$(( 4 + ${#MODEM_B[@]} ))   # wlanmdsp, modem.mdt, modemr.jsn, modemuw.jsn + segments
if [ "$DRY" = 1 ]; then
	echo
	say "dry run: nothing is mounted or written"
	say "root image   $ROOT_IMG"
	say "output simg  $OUT_SIMG"
	say "wland        $WIFI_SRC/wland    -> $MNT/private/var/local/bin/wland (0755)"
	say "netsvc       $WIFI_SRC/netsvc   -> $MNT/private/var/local/bin/netsvc (0755)"
	say "firmware     $fw_count files + bdwlan.b00 + modem_pr/ -> $MNT/private/var/local/fw/modem"
	if [ "$SKIP_RMTFS" = 1 ]; then
		say "EFS images   skipped"
	else
		say "EFS images   ${RMTFS_SRCS[*]} -> $MNT/private/var/local/fw/rmtfs/*.img"
	fi
	say "launchd      + org.ios-sweet.wland (/var/local/bin/wland auto, RunAtLoad)"
	say "             + org.ios-sweet.netsvc (/var/local/bin/netsvc up, RunAtLoad, retry on failure)"
	[ "$CONSOLE" = 1 ] && say "console      patch-launchd-plist.py for both jobs"
	say "then         rm wland.boot + rmtfs/.buffer, umount, raw2simg.py -> $OUT_SIMG"
	exit 0
fi

[ "$(id -u)" -eq 0 ] || die "run with sudo (fsck and mount need root)"
mountpoint -q "$MNT" && die "$MNT is already mounted; unmount it first"

# ---- mount -------------------------------------------------------------------
say "fsck.hfsplus -fy $ROOT_IMG"
set +e
fsck.hfsplus -fy "$ROOT_IMG"
fsck_rc=$?
set -e
case $fsck_rc in
0) say "fsck: clean" ;;
4) say "fsck: errors corrected (volume marked modified)" ;;
*) die "fsck.hfsplus failed (exit $fsck_rc); the image was not mounted" ;;
esac

mkdir -p "$MNT"
MOUNTED=0
cleanup() {
	if [ "$MOUNTED" = 1 ]; then
		sync || true
		umount "$MNT" 2>/dev/null || umount -l "$MNT" 2>/dev/null || true
	fi
}
trap cleanup EXIT

say "mount -t hfsplus -o loop,force,rw $ROOT_IMG $MNT"
mount -t hfsplus -o loop,force,rw "$ROOT_IMG" "$MNT" 2>/dev/null ||
	mount -t hfsplus -o loop,rw "$ROOT_IMG" "$MNT" ||
	die "mount failed (hfsplus module loaded? image already mounted elsewhere?)"
MOUNTED=1
[ -f "$MNT/System/Library/xpc/launchd.plist" ] || die "$MNT is not the iOS root"
[ -d "$MNT/private/var" ] || die "$MNT has no /private/var"

# ---- binaries ----------------------------------------------------------------
say "installing /private/var/local/bin/{wland,netsvc} (0755 root:wheel)"
install -d -m 0755 "$MNT/private/var/local/bin" \
	"$MNT/private/var/local/fw/modem" "$MNT/private/var/local/fw/rmtfs"
put() { # src dst mode
	install -m "$3" "$1" "$2"
	chown 0:0 "$2" 2>/dev/null || warn "cannot chown $2 to 0:0 on this mount"
	cmp -s "$1" "$2" || die "verification failed: $2 differs from $1"
}
put "$WIFI_SRC/wland"  "$MNT/private/var/local/bin/wland"  0755
put "$WIFI_SRC/netsvc" "$MNT/private/var/local/bin/netsvc" 0755

# ---- firmware ----------------------------------------------------------------
say "installing firmware: $fw_count files + bdwlan.b00 + modem_pr/"
dst=$MNT/private/var/local/fw/modem
put "$MODEM_FW/wlanmdsp.mbn" "$dst/wlanmdsp.mbn" 0644
put "$MODEM_FW/modem.mdt"    "$dst/modem.mdt"    0644
for f in "${MODEM_B[@]}"; do
	put "$f" "$dst/$(basename "$f")" 0644
done
put "$MODEM_FW/modemr.jsn" "$dst/modemr.jsn" 0644
put "$MODEM_FW/modemuw.jsn" "$dst/modemuw.jsn" 0644
put "$MODEM_FW/bdwlan.bin" "$dst/bdwlan.b00" 0644   # the BDF wland asks for (board 0)
install -d -m 0755 "$dst/modem_pr"
cp -a --no-preserve=ownership "$MODEM_FW/modem_pr/." "$dst/modem_pr/"
chown -R 0:0 "$dst/modem_pr" 2>/dev/null || warn "cannot chown $dst/modem_pr to 0:0"
chmod -R u=rwX,go=rX "$dst/modem_pr"

if [ ${#RMTFS_SRCS[@]} -gt 0 ]; then
	say "installing EFS images into /private/var/local/fw/rmtfs"
	for i in "${!RMTFS_NAMES[@]}"; do
		put "${RMTFS_SRCS[$i]}" "$MNT/private/var/local/fw/rmtfs/${RMTFS_NAMES[$i]}.img" 0644
	done
fi

# ---- launchd -----------------------------------------------------------------
plist=$MNT/System/Library/xpc/launchd.plist
if [ ! -e "$ROOT_IMG.launchd.orig" ]; then
	cp -p "$plist" "$ROOT_IMG.launchd.orig"
	say "backup of the original launchd.plist: $ROOT_IMG.launchd.orig"
fi

say "adding launchd jobs org.ios-sweet.wland, org.ios-sweet.netsvc"
python3 - "$plist" <<'PY'
import os, plistlib, sys

path = sys.argv[1]
PATHENV = '/var/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'
# Key = the source plist path launchd uses as the job's name in the merged cache.
# Same shape as tools/sweet-metaltest-job.py and the donor's prepare-sweet-wland-job.py.
JOBS = {
    '/System/Library/LaunchDaemons/org.ios-sweet.wland.plist': {
        'Label': 'org.ios-sweet.wland',
        'ProgramArguments': ['/var/local/bin/wland', 'auto'],
        'RunAtLoad': True,
        'UserName': 'root',
        'EnvironmentVariables': {'PATH': PATHENV},
    },
    '/System/Library/LaunchDaemons/org.ios-sweet.netsvc.plist': {
        'Label': 'org.ios-sweet.netsvc',
        'ProgramArguments': ['/var/local/bin/netsvc', 'up'],
        'RunAtLoad': True,
        # netsvc exits 0 after publishing ue0; retry only if it ran before configd.
        'KeepAlive': {'SuccessfulExit': False},
        'UserName': 'root',
        'EnvironmentVariables': {'PATH': PATHENV},
    },
}

with open(path, 'rb') as f:
    cfg = plistlib.load(f)
jobs = cfg.get('LaunchDaemons')
if not isinstance(jobs, dict):
    sys.exit('error: launchd.plist has no LaunchDaemons dictionary')
before = len(jobs)
changed = []
for key, job in JOBS.items():
    old = [k for k, v in jobs.items() if v.get('Label') == job['Label']]
    if old == [key] and jobs[key] == job:
        print(f'  {job["Label"]}: already present and current')
        continue
    for k in old:
        del jobs[k]
    jobs[key] = job
    changed.append(job['Label'])
if not changed:
    print(f'launchd: {before} jobs, nothing to write')
    sys.exit(0)

st = os.stat(path)
tmp = path + '.new'
with open(tmp, 'wb') as f:
    plistlib.dump(cfg, f, fmt=plistlib.FMT_BINARY)
    f.flush()
    os.fsync(f.fileno())
try:
    os.chown(tmp, st.st_uid, st.st_gid)
except PermissionError:
    pass
os.chmod(tmp, st.st_mode & 0o7777)
os.replace(tmp, path)

with open(path, 'rb') as f:
    check = plistlib.load(f)
cj = check['LaunchDaemons']
for key, job in JOBS.items():
    if cj.get(key) != job:
        sys.exit(f'error: {job["Label"]} did not survive the rewrite')
if any(v.get('Label') in changed for k, v in cj.items() if k not in JOBS):
    sys.exit('error: a duplicate job label survived the rewrite')
print(f'launchd: {before} -> {len(cj)} jobs; added {", ".join(changed)}')
PY

if [ "$CONSOLE" = 1 ]; then
	warn "--console: patch-launchd-plist.py also renames _PanicOnCrash in every job"
	tmp=$(mktemp)
	python3 -I "$REPO/tools/patch-launchd-plist.py" "$plist" "$tmp" \
		org.ios-sweet.wland org.ios-sweet.netsvc
	install -m 0644 "$tmp" "$plist"
	chown 0:0 "$plist" 2>/dev/null || true
	rm -f "$tmp"
fi

rm -f "$MNT/private/var/local/wland.boot"
say "removed stale /private/var/local/wland.boot (wland keys its start on boottime)"
# rmtfs records its hyp_assign buffer (pa + kern.boottime seconds) in .buffer
# and reuses it within the same boot.  A rebuilt wland with a larger BUF_SIZE
# must not reuse the old, smaller mapping, so forget it here; outside that boot
# the file is stale anyway.
rm -f "$MNT/private/var/local/fw/rmtfs/.buffer"
say "removed stale /private/var/local/fw/rmtfs/.buffer (rmtfs re-runs hyp_assign)"
sync

# ---- unmount and rebuild the sparse image ------------------------------------
say "umount $MNT"
for _ in 1 2 3 4 5; do
	umount "$MNT" 2>/dev/null && { MOUNTED=0; break; }
	sleep 1
done
[ "$MOUNTED" = 0 ] || die "umount $MNT failed; the image is still mounted and was not rebuilt"
trap - EXIT

say "raw2simg.py $ROOT_IMG $OUT_SIMG"
tmp_simg=$OUT_SIMG.tmp.$$
trap 'rm -f "$tmp_simg"' EXIT
python3 -I "$REPO/tools/raw2simg.py" "$ROOT_IMG" "$tmp_simg"
mv -f "$tmp_simg" "$OUT_SIMG"
trap - EXIT
chmod --reference="$ROOT_IMG" "$OUT_SIMG"
chown --reference="$ROOT_IMG" "$OUT_SIMG" 2>/dev/null || true

echo
say "done: $OUT_SIMG ($(du -h "$OUT_SIMG" | cut -f1))"
say "flash only after the user confirms (destroys the current userdata contents):"
echo "    fastboot -S 512M flash userdata $OUT_SIMG"
say "boot args for the radio rung: sweetpmem=1 sweetsmmuwlan=1 sweetwifid=1 (plus SWEET_WLAN=1)"
