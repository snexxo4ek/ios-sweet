#!/usr/bin/env python3
"""Fetch the pinned wland-0239 patch stack for the wifi-4mb workflow.

`wland` is built from two outside trees: the donor `Yofuness/ios-sunfish` at
f09fdb5, and the Sweet board patches `userspace/wifi/wland-0239/0001..0012`
in `DC28088/ios-sweet`.  The donor is pinned by commit in the workflow; the 12
patches are pinned here by commit *and* sha256, so a changed patch stops the
build instead of silently producing a different binary.

    tools/wifi-fetch-patches.py --dest wifi-0239

Writes `<dest>/<name>.patch` and prints each verified hash.  python3 only.
"""
import argparse
import hashlib
import pathlib
import sys
import time
import urllib.request

REPO = "DC28088/ios-sweet"
COMMIT = "01008be10106c40a2eba88dd28f19bd366051d89"
DIR = "userspace/wifi/wland-0239"

# Per-patch source commits for files that changed after the manifest of the
# artifact the phone was tested with.  0012 v4 (01008be, 2026-11-24 01:31)
# changes the DIAG server/client encoding; the published 0239 artifact
# (`/tmp/wifi-0239/wifi-build.json`, wland sha256 50211bc5...) records v3
# (86e0903c, commit 0675cb5).  Follow the manifest so the 4 MiB rebuild differs
# from the tested stack only in rmtfs BUF_SIZE, not in DIAG behaviour.
SOURCES = {
	"0012-sweet-modem-diag-f3": "0675cb5f97cb2a09d3a1e554517b5868717cd417",
}

# sha256 of every patch at COMMIT (wifi-build.json of the 0239 artifact lists
# 0001..0011 identically; 0012 is the v4 revision from 2026-11-24).
PATCHES = {
	"0001-sweet-board-rails-msa-bdf": "f2d208e0ccdc10e8fcb1b28a59646387c4d11e19f6da12794e30eb26bfebec21",
	"0002-sweet-kernel-programs-wlan-smmu-stream": "f6a6e8a70d56f0e7fecdca1b36a8c64e9f61486eff371ddabf1b5a650201574c",
	"0003-sweet-cellular-qmi-client": "7f85531893f1192d9586c6f1bfb0b0d79c2646e8acfad9dd0a5794f1ae5803a0",
	"0004-sweet-reentrant-qrtr-send": "aa302a5f9f95b6a3465c1fa02da53c88921ab6faf1cc8f34e8eca0000c67e64a",
	"0005-sweet-wifi-fast-scan": "3dc4001bb138bb2fdaf6428095cdbd0c3ec35e0b183c87eaa10e9a86e72b8894",
	"0006-sweet-wifi-fresh-scan-list": "a29666e7413c35025f342ad15954f361bcffd13f7e650606f901c4a79ae5f4f7",
	"0007-sweet-wland-boot-session-stamp": "cbe73c87c1b4ea4bb4f7fb6b5ffde1f8ef5eb8c7329ae97deaa5e64a2f8f38a5",
	"0008-sweet-ipa-data-path": "1630c9c4f7f0ed4fb7b3a13d794bac846a826bc992f7c5ab9abd5b6279d425aa",
	"0009-sweet-wlan-pd-servreg-doorbell": "6b816beaf21a8ca971705a98fa667f3297228f2823f1e7a4a9c478193f3124a4",
	"0010-sweet-bb-128-ports": "ff5d4f9e54e420e4ebfa5a1f022744267c562adc522c61aeed04b41b8e78ea7e",
	"0011-sweet-pdm-hold-elf-loader": "f377cb875bf944c67c011296a7bd48a719ea7fbc03224de980c0d2f7eca71b1f",
	"0012-sweet-modem-diag-f3": "86e0903cda4012b9e2505edbddca75a43098e75cf707396b099c9e1a785becc5",
}


def fetch(url, timeout=30.0, attempts=3):
	last = None
	for i in range(attempts):
		try:
			with urllib.request.urlopen(url, timeout=timeout) as r:
				return r.read()
		except Exception as e:                  # retry a flaky runner link
			last = e
			if i + 1 < attempts:
				time.sleep(2 * (i + 1))
	raise SystemExit(f"error: {url}: {last}")


def main():
	ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	ap.add_argument("--dest", required=True, help="directory for the .patch files")
	a = ap.parse_args()

	dest = pathlib.Path(a.dest)
	dest.mkdir(parents=True, exist_ok=True)
	for name, want in PATCHES.items():
		src = SOURCES.get(name, COMMIT)
		url = f"https://raw.githubusercontent.com/{REPO}/{src}/{DIR}/{name}.patch"
		data = fetch(url)
		got = hashlib.sha256(data).hexdigest()
		if got != want:
			raise SystemExit(f"error: {name}.patch: sha256 {got} != pinned {want}\n"
					 f"       the patch set at {REPO}@{src[:12]} changed; "
					 "update tools/wifi-fetch-patches.py deliberately")
		(dest / f"{name}.patch").write_bytes(data)
		origin = "" if src == COMMIT else f" (from {src[:12]})"
		print(f"ok   {name}.patch {got[:12]}{origin}")
	print(f"{len(PATCHES)} patches -> {dest} (base {REPO}@{COMMIT[:12]})")


if __name__ == "__main__":
	main()
