#!/bin/bash
# Extract stock iOS app bundles from a restore IPSW (or the .dmg files already unpacked from it)
# so they can be copied to /mnt/iosroot/Applications on the sweet.
#
#   tools/extract-ipsw-apps.sh [--ipsw FILE] [--dmg-dir DIR] [--out DIR] [App ...]
#
# Defaults: the first *.ipsw under /media/rukozhop/data1/ios-sweet-data, out = ./out/ipsw-apps.
# With no App names a small stock set is extracted (Calculator, Notes, Weather, VoiceMemos,
# Compass, Contacts, Calendar, Clock, Mail, Reminders, Maps, Music, Files, Books, Health, Home,
# Stocks, Tips, Shortcuts, Freeform, Magnifier, Measure, Podcasts, News, Wallet, TV, Translate).
#
# Where the apps live in 16.x: /Applications (MobileSMS, MobilePhone, ...) and
# /private/var/staged_system_apps (the apps that become the app cryptex: Calculator, MobileNotes,
# Weather, VoiceMemos, Compass, ...). 7z (>= 21) reads the LZFSE DMG and the APFS inside it, so
# nothing is mounted and no root is needed.
set -euo pipefail

DATA=${SWEET_IPSW_DIR:-/media/rukozhop/data1/ios-sweet-data}
IPSW=
DMGDIR=
OUT=out/ipsw-apps
APPS=()

while [ $# -gt 0 ]; do
	case "$1" in
	--ipsw) IPSW=$2; shift 2 ;;
	--dmg-dir) DMGDIR=$2; shift 2 ;;
	--out) OUT=$2; shift 2 ;;
	-h|--help) sed -n '2,16p' "$0"; exit 0 ;;
	*) APPS+=("$1"); shift ;;
	esac
done

command -v 7z >/dev/null || { echo "7z not found (p7zip-full)" >&2; exit 1; }

if [ -z "$DMGDIR" ]; then
	if [ -z "$IPSW" ]; then
		IPSW=$(ls -S "$DATA"/*.ipsw 2>/dev/null | head -1 || true)
	fi
	if [ -n "$IPSW" ]; then
		echo "IPSW: $IPSW"
		DMGDIR=$(mktemp -d /tmp/ipsw-dmg.XXXXXX)
		echo "unpacking the DMGs to $DMGDIR"
		unzip -q -o "$IPSW" '*.dmg' -d "$DMGDIR"
	fi
fi
[ -n "$DMGDIR" ] || { echo "no IPSW or --dmg-dir given" >&2; exit 1; }

# The root filesystem is the DMG that has an Applications/ directory (the OS volume). The
# SystemCryptex/ramdisk DMGs are raw APFS or ramdisks and do not.
ROOTFS=
for f in "$DMGDIR"/*.dmg; do
	[ -f "$f" ] || continue
	# not `7z l | grep -q`: with pipefail grep -q closes the pipe early and the pipeline
	# reads as a failure
	tmp=$(mktemp)
	if 7z l "$f" >"$tmp" 2>/dev/null && grep -qE ' +Applications$' "$tmp"; then
		ROOTFS=$f
		rm -f "$tmp"
		break
	fi
	rm -f "$tmp"
done
[ -n "$ROOTFS" ] || { echo "no root-filesystem DMG in $DMGDIR" >&2; exit 1; }
echo "root filesystem: $ROOTFS"

# name -> bundle, for the apps whose bundle name differs from the display name
bundle_of() {
	case "$1" in
	Notes) echo MobileNotes ;;
	Calendar) echo MobileCal ;;
	Mail) echo MobileMail ;;
	Clock) echo MobileTimer ;;
	Wallet) echo Passbook ;;
	TV) echo AppleTV ;;
	Translate) echo SequoiaTranslator ;;
	*) echo "$1" ;;
	esac
}

if [ ${#APPS[@]} -eq 0 ]; then
	APPS=(Calculator Notes Weather VoiceMemos Compass Contacts Calendar Clock Mail Reminders Maps
	    Music Files Books Health Home Stocks Tips Shortcuts Freeform Magnifier Measure Podcasts
	    News Wallet TV Translate)
fi

mkdir -p "$OUT"
listing=$(mktemp)
7z l "$ROOTFS" >"$listing" 2>/dev/null || true

for name in "${APPS[@]}"; do
	bundle=$(bundle_of "$name")
	path=
	for dir in Applications private/var/staged_system_apps; do
		if grep -qE "(^| )$dir/$bundle\.app$" "$listing"; then
			path=$dir/$bundle.app
			break
		fi
	done
	if [ -z "$path" ]; then
		echo "  $name: not in $ROOTFS"
		continue
	fi
	echo "  $name: $path"
	rm -rf "${OUT:?}/$bundle.app"
	7z x "$ROOTFS" "$path/*" -o"$OUT" -y >/dev/null
	mv "$OUT/$path" "$OUT/$bundle.app" 2>/dev/null || true
	# 7z keeps the directory tree; flatten it
	if [ -d "$OUT/$path" ]; then
		rm -rf "${OUT:?}/$bundle.app"
		mv "$OUT/$path" "$OUT/$bundle.app"
	fi
	rm -rf "$OUT/Applications" "$OUT/private"
done
rm -f "$listing"

echo
echo "extracted into $OUT:"
ls -1 "$OUT" 2>/dev/null | sed 's/^/  /'
cat <<EOF

Copy them to the phone's root (mounted at /mnt/iosroot), then rebuild the uicache:
  sudo cp -R "$OUT"/*.app /mnt/iosroot/Applications/
  sudo chown -R root:wheel /mnt/iosroot/Applications/*.app
  sudo /mnt/iosroot/usr/bin/uicache -a    # only if the helper is installed
EOF
