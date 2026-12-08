#!/bin/bash
# Install Qualcomm WCN3990 Bluetooth firmware (patch 0180) into a mounted
# sweet root filesystem.
#
#   tools/install-bt-fw.sh                 dry-run: show what would be copied + checksums
#   tools/install-bt-fw.sh --install       copy + verify sha256 (REQUIRES $MNT mounted)
#   tools/install-bt-fw.sh --help
#
# Copies   crbtfw*.tlv  (ROM patch; WCN3990 tries crbtfw21.tlv, then crbtfw20.tlv, crbtfw11.tlv)
#   and    crnv*.bin    (NVM configuration; tries crnv21.bin, then crnv20.bin, crnv11.bin)
# from $BT_FW (default /media/rukozhop/data1/ios-sweet-data/bt_fw/)
# to     $MNT/private/var/local/fw/bt/   (default MNT=/mnt/iosroot)
# read in-kernel at sweetbt=2 from /private/var/local/fw/bt/ after root mount.
#
# Firmware is NOT in git; it comes with the phone (Android vendor/firmware) or a
# download; sha256 is printed per file, verified against $BT_FW/SHA256SUMS when
# that file lists it, and (with --install) re-verified in the destination. Dry-run
# is the default; no image or root filesystem is touched without --install, and
# $MNT must be a mountpoint (e.g. a mounted HFS image or an extracted root tree;
# confirm before any destructive step). Flashing the image afterwards is separate
# and needs explicit confirmation (fastboot flash userdata / fastboot boot).
set -euo pipefail

BT_FW=${BT_FW:-/media/rukozhop/data1/ios-sweet-data/bt_fw}
MNT=${MNT:-/mnt/iosroot}
DEST_SUB=private/var/local/fw/bt
DRY=1

say()  { printf '* %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() { sed -n '2,28p' "$0"; }

for a in "$@"; do
	case $a in
	--install)   DRY=0 ;;
	--dry-run)   DRY=1 ;;
	-h|--help)   usage; exit 0 ;;
	*)           die "unknown argument: $a (see --help)" ;;
	esac
done

command -v sha256sum >/dev/null 2>&1 || die "missing host tool: sha256sum"
[ -d "$BT_FW" ] || die "no firmware directory: $BT_FW (set BT_FW)"

DEST="$MNT/$DEST_SUB"

# ---- gather: crbtfw*.tlv + crnv*.bin ----------------------------------------
shopt -s nullglob
PATCH=("$BT_FW"/crbtfw*.tlv)
NVM=("$BT_FW"/crnv*.bin)
shopt -u nullglob
[ ${#PATCH[@]} -gt 0 ] || die "no crbtfw*.tlv in $BT_FW (Bluetooth ROM patch, e.g. crbtfw21.tlv)"
[ ${#NVM[@]} -gt 0 ]   || die "no crnv*.bin in $BT_FW (Bluetooth NVM, e.g. crnv21.bin)"

# Prefer the crbtfw21/crnv21 pair when present; still copy what exists (the
# driver tries 21 -> 20 -> 11 itself at boot). Nothing else in $BT_FW is copied
# (e.g. apbtfw*/apnv* for other controllers, or modem/Wi-Fi files).
FILES=("${PATCH[@]}" "${NVM[@]}")

# ---- preflight checksums -----------------------------------------------------
SUMS="$BT_FW/SHA256SUMS"
verify_listed() {           # verify_listed FILE -- check sha256 against $SUMS when it lists FILE
	local name sums
	name=$(basename "$1")
	[ -f "$SUMS" ] || return 0
	sums=$(sha256sum "$1" | awk '{print $1}')
	# SUMS lines: "<sha256>  <name>" or "<sha256> *<name>" or "<sha256>  <dir/name>"
	if grep -E "^${sums}[[:space:]]+[*]?(\\./)?(.*/)?${name}$" "$SUMS" >/dev/null; then
		say "ok   $name sha256 $sums (SHA256SUMS)"
	elif grep -E "[[:space:]*]((\\./)?(.*/)?${name})$" "$SUMS" >/dev/null; then
		die "$name: sha256 mismatch vs $SUMS (have $sums; want $(grep -E "[[:space:]*]((\\./)?(.*/)?${name})$" "$SUMS" | head -1 | awk '{print $1}'))"
	else
		say "note $name sha256 $sums (not listed in SHA256SUMS)"
	fi
}

say "source: $BT_FW"
say "dest:   $DEST"
say ""

for f in "${FILES[@]}"; do
	name=$(basename "$f")
	hash=$(sha256sum "$f" | awk '{print $1}')
	size=$(wc -c < "$f" | tr -d ' ')
	if [ "$DRY" = 1 ]; then
		printf 'would copy %-20s %9s bytes  sha256 %s\n' "$name" "$size" "$hash"
	else
		printf 'copying   %-20s %9s bytes  sha256 %s\n' "$name" "$size" "$hash"
	fi
	verify_listed "$f"
done

if [ "$DRY" = 1 ]; then
	say ""
	say "dry-run only; re-run with --install (requires $MNT mounted)"
	if command -v mountpoint >/dev/null 2>&1; then
		if mountpoint -q "$MNT"; then
			say "$MNT is a mountpoint"
		else
			say "$MNT is not currently a mountpoint"
		fi
	fi
	exit 0
fi

# ---- install -----------------------------------------------------------------
[ -d "$MNT" ] || die "no mount point directory: $MNT"
command -v mountpoint >/dev/null 2>&1 || die "missing host tool: mountpoint"
mountpoint -q "$MNT" || die "$MNT is not a mountpoint; mount the root filesystem first (e.g. hfsplus/fsck + mount); refusing"

mkdir -p "$DEST" || die "cannot create $DEST"

for f in "${FILES[@]}"; do
	name=$(basename "$f")
	want=$(sha256sum "$f" | awk '{print $1}')
	cp "$f" "$DEST/$name" || die "copy failed: $name"
	got=$(sha256sum "$DEST/$name" | awk '{print $1}')
	[ "$got" = "$want" ] || die "sha256 mismatch after copy: $name (want $want have $got)"
	say "ok   $name sha256 $got verified in destination"
done

say "installed ${#FILES[@]} firmware file(s) into $DEST"
say "boot with sweetbt=2 (firmware read from /$DEST_SUB after root mount); sweetbt_fw=0 skips"
