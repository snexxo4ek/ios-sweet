#!/bin/bash
# install-ssh.sh — add an SSH server (dropbear) over Wi-Fi to the sweet iOS root.
#
#   sudo tools/install-ssh.sh MNT [--dry-run]
#
# MNT is an already-mounted read-write iOS root (Linux: fsck.hfsplus -fy then
# `mount -t hfsplus -o loop,force,rw`; see tools/install-wifi-usbnet.sh).
# Adds /private/var/local/bin/dropbear (+ sftp-server if present), an SSH host
# key under /private/var/local/etc/dropbear, and a launchd job
# `org.ios-sweet.dropbear` (RunAtLoad + KeepAlive, root) in
# /System/Library/LaunchDaemons via the merged /System/Library/xpc/launchd.plist.
#
# *** HONEST STATUS ***
#   * ios16-root.img contains NO sshd, dropbear, or sftp-server, and this repo
#     ships none. This script does NOT build or download a daemon; it REQUIRES a
#     cross-compiled aarch64 iOS-mach-o binary supplied out-of-band. Without it
#     it stops (blocked) and writes nothing. `ssh root@<phone-IP>` is NOT
#     claimed to work; verify on device (Wi-Fi up via org.ios-sweet.wland).
#   * Provide a built dropbear:  DROPBEAR_BIN=/path/to/dropbear
#       (and optionally DROPBEARKEY_BIN=/path/to/dropbearkey to generate host
#        keys on-host, SFTP_SERVER_BIN=/path/to/sftp-server, SCP_BIN=/path/to/scp)
#     OR a pre-made host key:  DROPBEAR_HOSTKEY=/path/to/dropbear_rsa_host_key
#     OR an already-installed MNT/private/var/local/bin/dropbear.
#   * `ssh root@<IP>` requires a root password/key on the image; none is set
#     here. .ipa install to /Applications/ needs an AppSync/notarisation-bypass
#     path this repo does not provide; installing files needs sftp/scp + write
#     access. Not claiming .ipa install works.
#   * Flashing userdata is destructive; confirm with the user before fastboot.
set -euo pipefail

say()   { printf '* %s\n' "$*"; }
warn()  { printf 'warning: %s\n' "$*" >&2; }
die()   { printf 'error: %s\n' "$*" >&2; exit 1; }

MNT=${1:-}
shift || true
DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1

[ -n "$MNT" ] || die "usage: sudo tools/install-ssh.sh MNT [--dry-run]"
[ -d "$MNT/System/Library/xpc" ] || die "$MNT is not the iOS root (no System/Library/xpc)"

BIN_DIR="$MNT/private/var/local/bin"
ETC_DIR="$MNT/private/var/local/etc/dropbear"
LAUNCHD_DIR="$MNT/System/Library/LaunchDaemons"
PLIST="$MNT/System/Library/xpc/launchd.plist"
JOB_KEY='/System/Library/LaunchDaemons/org.ios-sweet.dropbear.plist'

DROPBEAR_BIN=${DROPBEAR_BIN:-}
DROPBEARKEY_BIN=${DROPBEARKEY_BIN:-}
DROPBEAR_HOSTKEY=${DROPBEAR_HOSTKEY:-}
SFTP_SERVER_BIN=${SFTP_SERVER_BIN:-}
SCP_BIN=${SCP_BIN:-}

# --- locate or refuse to invent a daemon -------------------------------------
if [ -z "$DROPBEAR_BIN" ]; then
    if [ -x "$BIN_DIR/dropbear" ]; then
        DROPBEAR_BIN="$BIN_DIR/dropbear"
        say "using already-installed $DROPBEAR_BIN"
    elif [ -x "$MNT/usr/sbin/dropbear" ] || [ -x "$MNT/usr/sbin/sshd" ] || [ -x "$MNT/sbin/dropbear" ]; then
        warn "found an in-image daemon; using it"
        DROPBEAR_BIN=$(ls "$MNT/usr/sbin/dropbear" "$MNT/usr/sbin/sshd" "$MNT/sbin/dropbear" 2>/dev/null | head -1)
    else
        die "no SSH daemon found and DROPBEAR_BIN not set.
   ios16-root.img has no sshd/dropbear/sftp-server and this repo ships none.
   Cross-compile dropbear for aarch64-apple-darwin/iOS (mach-o) out-of-band and
   re-run with DROPBEAR_BIN=/path/to/dropbear [DROPBEARKEY_BIN=... SFTP_SERVER_BIN=...].
   Blocked; nothing written."
    fi
fi
[ -f "$DROPBEAR_BIN" ] || die "DROPBEAR_BIN=$DROPBEAR_BIN not found"

# --- install binaries --------------------------------------------------------
run() { if [ "$DRY" = 1 ]; then say "dry-run: $*"; else "$@"; fi; }

say "installing dropbear -> $BIN_DIR/dropbear"
run install -d "$BIN_DIR" "$ETC_DIR"
run install -m 0755 "$DROPBEAR_BIN" "$BIN_DIR/dropbear"
[ -n "$SFTP_SERVER_BIN" ] && [ -f "$SFTP_SERVER_BIN" ] && run install -m 0755 "$SFTP_SERVER_BIN" "$BIN_DIR/sftp-server" || true
[ -n "$SCP_BIN" ] && [ -f "$SCP_BIN" ] && run install -m 0755 "$SCP_BIN" "$BIN_DIR/scp" || true

# --- host key ----------------------------------------------------------------
HOSTKEY="$ETC_DIR/dropbear_rsa_host_key"
if [ -n "$DROPBEAR_HOSTKEY" ] && [ -f "$DROPBEAR_HOSTKEY" ]; then
    run install -m 0600 "$DROPBEAR_HOSTKEY" "$HOSTKEY"
elif [ -x "$DROPBEARKEY_BIN" ]; then
    say "generating host key with $DROPBEARKEY_BIN"
    run "$DROPBEARKEY_BIN" -t rsa -f "$HOSTKEY"
elif [ -x "$BIN_DIR/dropbearkey" ] || [ -x "$MNT/usr/sbin/dropbearkey" ]; then
    run "$(ls "$BIN_DIR/dropbearkey" "$MNT/usr/sbin/dropbearkey" 2>/dev/null | head -1)" -t rsa -f "$HOSTKEY"
elif [ "$DRY" = 1 ]; then
    say "dry-run: would need DROPBEAR_HOSTKEY or DROPBEARKEY_BIN to create $HOSTKEY"
elif [ ! -f "$HOSTKEY" ]; then
    warn "no host key and no dropbearkey; create $HOSTKEY on device once: dropbearkey -t rsa -f $HOSTKEY"
fi

# --- launchd job -------------------------------------------------------------
say "adding launchd job org.ios-sweet.dropbear"
run install -d "$LAUNCHD_DIR"
JOB_JSON=$(cat <<JSON
{
  "key": "$JOB_KEY",
  "Label": "org.ios-sweet.dropbear",
  "ProgramArguments": ["/private/var/local/bin/dropbear", "-F", "-E", "-p", "22",
                       "-r", "/private/var/local/etc/dropbear/dropbear_rsa_host_key",
                       "-K", "300"],
  "RunAtLoad": true,
  "KeepAlive": true,
  "UserName": "root",
  "StandardOutPath": "/dev/console",
  "StandardErrorPath": "/dev/console",
  "EnvironmentVariables": {"PATH": "/private/var/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"}
}
JSON
)
if [ "$DRY" = 1 ]; then
    say "dry-run: would merge into $PLIST"; printf '%s\n' "$JOB_JSON"
    exit 0
fi
[ -f "$PLIST" ] || die "$PLIST missing"
cp -p "$PLIST" "$PLIST.ssh.orig"
python3 - "$PLIST" "$JOB_KEY" <<'PY'
import plistlib, sys
path, key = sys.argv[1], sys.argv[2]
with open(path, 'rb') as f:
    cfg = plistlib.load(f)
jobs = cfg.setdefault('LaunchDaemons', {})
label = 'org.ios-sweet.dropbear'
jobs[key] = {
    'Label': label,
    'ProgramArguments': ['/private/var/local/bin/dropbear', '-F', '-E', '-p', '22',
                         '-r', '/private/var/local/etc/dropbear/dropbear_rsa_host_key', '-K', '300'],
    'RunAtLoad': True,
    'KeepAlive': True,
    'UserName': 'root',
    'StandardOutPath': '/dev/console',
    'StandardErrorPath': '/dev/console',
    'EnvironmentVariables': {'PATH': '/private/var/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'},
}
with open(path + '.new', 'wb') as f:
    plistlib.dump(cfg, f, fmt=plistlib.FMT_BINARY)
PY
mv "$PLIST.new" "$PLIST"

say "done. ssh root@<phone-IP> (Wi-Fi up via org.ios-sweet.wland); NOT claimed working."
say ".ipa -> /Applications needs sftp-server + AppSync; not provided."
say "flash userdata only with explicit confirmation; keep rollback."
