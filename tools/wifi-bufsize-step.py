#!/usr/bin/env python3
"""Raise the donor rmtfs staging buffer from 2 MiB to 4 MiB and check the carve-out.

`logs/wland.log` (2026-12-03, both runs) shows the modem's last request before it
aborts: `rmtfs: alloc 3145728 bytes for 1` -> 100/558 ms later `smp2p: modem
state 7 ERR-FATAL`.  The donor answers every ALLOC_BUFF larger than BUF_SIZE with
a QMI error (`phone/wifi/rmtfs.c: if (size <= BUF_SIZE)`), and BUF_SIZE is
0x200000 in the pinned donor, so a 3 MiB request fails.  This edits the donor
tree before the wland build:

  * `#define BUF_SIZE 0x200000u` -> `0x400000u` (4 MiB), and the two "2 MB"
    comments that describe the hyp_assign;
  * asserts the carve-out arithmetic: the buffer is `RMTFS_PA + 0x1000` with a
    4 KiB guard below, so it is 0xE1001000..0xE1401000 and the guard above is
    at 0xE1401000 (the range the 2026-12-04 note pre-checked);
  * asserts the code that makes the size take effect is still there:
    `hyp_assign(buf_pa, BUF_SIZE, ...)`, `if (size <= BUF_SIZE)`, the
    `tmp[BUF_SIZE]` staging buffer and its `bytes > sizeof(tmp)` guard.

Nothing is written unless every check passes.  Idempotent: a file already at
the requested size is verified and left alone.

    tools/wifi-bufsize-step.py --src donor/phone/wifi/rmtfs.c [--buf-size 0x400000]
"""
import argparse
import pathlib
import re
import sys

# Donor layout (phone/wifi/rmtfs.c, pinned f09fdb5).
RMTFS_PA = 0xE1000000
GUARD = 0x1000
# The checked carve-out from NOTES.md 2026-12-04 / NEXT_PROMPT.md.
CHECKED_START = RMTFS_PA + GUARD
CHECKED_END = 0xE1401000
# The modem's request in logs/wland.log.
MODEM_REQUEST = 3145728


def die(msg):
	raise SystemExit(f"error: {msg}")


def parse_size(s):
	try:
		v = int(s, 0)
	except ValueError:
		die(f"--buf-size {s!r} is not a number")
	if v % 0x1000:
		die(f"--buf-size {v:#x} is not a multiple of 4 KiB")
	if v < MODEM_REQUEST:
		die(f"--buf-size {v:#x} is below the modem's {MODEM_REQUEST} byte request")
	return v


def one(text, needle):
	n = text.count(needle)
	if n != 1:
		die(f"expected exactly one {needle!r} in rmtfs.c, found {n}")


def main():
	ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	ap.add_argument("--src", required=True, help="the donor phone/wifi/rmtfs.c")
	ap.add_argument("--buf-size", default="0x400000", help="new BUF_SIZE (hex or decimal)")
	ap.add_argument("--allow-beyond", action="store_true",
			help=f"permit an end above the checked {CHECKED_END:#x}")
	a = ap.parse_args()

	size = parse_size(a.buf_size)
	if size > CHECKED_END - CHECKED_START and not a.allow_beyond:
		die(f"{CHECKED_START:#x}..{CHECKED_START + size:#x} extends past the checked "
		    f"{CHECKED_END:#x}; pass --allow-beyond if that carve-out was re-checked")

	p = pathlib.Path(a.src)
	try:
		s = p.read_text()
	except OSError as e:
		die(f"{p}: {e}")

	m = re.search(r"(?m)^#define BUF_SIZE\s+(0x[0-9a-fA-F]+)u\s*$", s)
	if not m:
		die("no `#define BUF_SIZE 0x...u` line in rmtfs.c")
	old = int(m.group(1), 0)
	if old not in (0x200000, size):
		die(f"BUF_SIZE is {old:#x}, not the pinned 0x200000 or the requested {size:#x}")

	if old != size:
		new = f"#define BUF_SIZE\t{size:#x}u"
		s = s[:m.start()] + new + s[m.end():]
		n = s.count("2 MB")
		if n != 2:
			die(f"expected the two '2 MB' comments in the pinned donor, found {n}")
		s = s.replace("2 MB", f"{size // 1048576} MB")

	# The arithmetic and the code that uses the size.
	one(s, "#define RMTFS_PA\t0xE1000000ull")
	one(s, "buf_pa = RMTFS_PA + 0x1000;")
	one(s, "hyp_assign(buf_pa, BUF_SIZE, src, 1, dst, 2)")
	one(s, "if (size <= BUF_SIZE) {")
	one(s, "static uint8_t tmp[BUF_SIZE];")
	one(s, "bytes > sizeof(tmp)")
	one(s, "#define BUF_SIZE\t" + f"{size:#x}u")
	if "0x200000" in s:
		die("0x200000 still present after the edit")
	if "2 MB" in s:
		die("'2 MB' still present after the edit")

	m = re.search(r"(?m)^#define RMTFS_PA\s+(0x[0-9a-fA-F]+)ull", s)
	if int(m.group(1), 0) != RMTFS_PA:
		die(f"RMTFS_PA is {m.group(1)}, expected {RMTFS_PA:#x}")
	m = re.search(r"buf_pa = RMTFS_PA \+ (0x[0-9a-fA-F]+);", s)
	if int(m.group(1), 0) != GUARD:
		die(f"the guard below the buffer is {m.group(1)}, expected {GUARD:#x}")

	start = RMTFS_PA + GUARD
	end = start + size
	if size == 0x400000 and end != CHECKED_END:
		die(f"4 MiB ends at {end:#x}, expected {CHECKED_END:#x}")

	if s != p.read_text():
		p.write_text(s)
	if old == size:
		print(f"rmtfs: BUF_SIZE already {size:#x} ({size // 1048576} MiB); verified, not rewritten")
	else:
		print(f"rmtfs: BUF_SIZE {old:#x} -> {size:#x} ({old // 1048576} -> {size // 1048576} MiB)")
	print(f"rmtfs: buffer {start:#x}..{end:#x}; guard {RMTFS_PA:#x} and {end:#x} (4 KiB each)")
	print(f"rmtfs: modem request {MODEM_REQUEST} fits ({size - MODEM_REQUEST} bytes spare); "
	      "hyp_assign/iovec/ALLOC reply all use BUF_SIZE")


if __name__ == "__main__":
	main()
