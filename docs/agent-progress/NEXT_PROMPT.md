## 2026-12-10: boot the 0180 fix (`sweetbt=1` now hands over), reinstall `wland-4mb`, check `.app` icons

**State.** `xnu/patches/0180-sweet-bt-wcn3990.patch` corrected (host-only:
`check-patch.py` ok, `git apply --check` clean on `~/cxnu` @ `295549c`).
A first CI build failed with two errors (`sweet_bt_host.c:701/711`, implicit
`sweet_bt_publish`/`sweet_bt_unpublish`); the prototypes are now in
`bsd/dev/sweet_bt.h` — the kernel still has to be rebuilt to confirm.
`tools/sweet-root-tweaks.py` gained `apps()`. Findings for the 2026-12-09 boot:
`NOTES.md` 2026-12-10 and the correction section at the top of
`docs/agent-progress/2026-12-08-sweet-bt-wcn3990-0180.md`.
Nothing built, no CI, nothing flashed; 0013/0014/0015/0176/0179 untouched.

**What the last boot actually proved**

- BT: no `SWEET BT` line exists in any log (`logs/boot_log.txt` is the whole
  4 MiB ring with its head overwritten) and `sweetbt=1` could not have worked:
  `BoardBluetooth` + firmware were only set up at `mode == 2`. 1,342
  `exec bluetoothd` = no `bluetooth` IOService.
- Wi-Fi: the installed `wland` is the 2 MiB build (`scm: hyp_assign
  e1001000+200000`), the 3 MiB `rmtfs alloc` overruns it, the modem goes
  `smp2p state 7 ERR-FATAL` 121 ms later and `tms/pdr_enabled` stays
  `0 domain(s)`, so 0014/0015 never run.
- `.app` icons: nothing tells lsd/FrontBoard to rescan `/Applications`.

**1. Rebuild the kernel image (CI, not a local guess).** Full series through
`0180`; then confirm in the build log that `sweet_bt.c` and `BoardBluetooth.cpp`
compile and that the kernel string `sweetbt=%d: starting` is present in the
binary (`strings` on the built kernelcache is enough).

**2. Wi-Fi first — it is one command and it is not a code change.**
```
sudo tools/install-wifi-usbnet.sh          # NOT --skip-rmtfs
```
Verify afterwards that `wland` is 285,360 B sha256 `5095f595…d4b` and the
manifest says `rmtfs_buf_size 0x400000`; the script removes `rmtfs/.buffer` and
`wland.boot`. Do **not** patch 0013/0014/0015 again: 0015 could not have run.

**3. Root tweaks for the `.app` icons.** Run `sudo tools/sweet-root-tweaks.py
/mnt/iosroot` on the mounted root. It clears the LaunchServices/FrontBoard/lsd
caches and normalises `/Applications/*.app` to root:wheel 0755. If
`/usr/bin/uicache` is not in the image it prints that and adds no job — getting
an `uicache` binary for arm64/iOS 16 is a separate decision (do not drop an
unverified binary in).

**4. Device boot (`fastboot boot`, RAM only).** Capture the **head** of the ring
this time, not only the tail: `tools/sweet-log-pull.sh`, or pull
`logs/boot_log.txt.bin` and cut the first 300 lines. Boot args:
`... sweetbt=1` (1 and 2 are now equivalent), firmware already in
`/private/var/local/fw/bt/`.
- Expected BT order: `sweetbt=1: starting` → `thread up: mode 1, firmware 1,
  firmware directory ...` → `sw-ctrl GPIO73 ...` → `GCC clocks on` →
  `GENI_FW_REVISION_RO ...` → `UART 115200 8N1` → `loopback: 5 of 5` →
  `HCI_Reset` / `answered` → `product id ... ROM version ...`.
  The **first missing line** is the step; record it verbatim.
- If `gpio38 cfg 0x0` / `gpio73 level` look like an unmapped page, the TLMM
  base is wrong: the DTS says `pinctrl@3400000`, the patch uses north
  `0x3900000` / south `0x3d00000`. Change **only** that and only with the log
  in hand.
- `sweetbt=-1` on the same kernel is the read-only A/B for the pin/clocks block.
- bluetoothd: `exec bluetoothd` should stop repeating; `SWEET BT: the channel
  opened by pid ...` is the handover. Settings → Bluetooth is `not-tested`
  until it shows.
- Wi-Fi: `hyp_assign ... +400000`, `tms/pdr_enabled -> 1`, `tftp`,
  `0015: wlanmdsp.mbn delivered`, `STATE_UP`, `wlfw`, `flame wlan: the radio is
  up`.
- Icons: the added app must appear (or `SWEET`/`exec <Bundle>` must show it was
  launched). If it is still absent, the next suspect is that the bundle is not
  signed/`Info.plist` is not a valid iOS app, not the cache.

**5. Record** the exact first-missing `SWEET BT` line, the `wland` hashes, the
icon result, evidence level; update `NOTES.md`, `PROJECT_STATE.md`, this file.
Do not claim Bluetooth or Wi-Fi working from a single boot.

**Preserve.** No protected partitions/GPT; `userdata` writes confirmed;
no dumps/serials/Apple artifacts or firmware in git (`logs/` gitignored);
do not commit untracked user files; no `reset --hard` / `clean -fd`;
leave 0013/0014/0015/0176/0179 alone.

---
*(previous 2026-12-08 prompt preserved below; superseded.)*

## 2026-12-08: verify + device-test Bluetooth patch `0180-sweet-bt-wcn3990`

**State.** `xnu/patches/0180-sweet-bt-wcn3990.patch` + `tools/install-bt-fw.sh`
+ `tools/mkadt.py --bt-mac` added; host checks only; **not** built/CI/device;
no flashing; don't touch 0013/0014/0015/0179; don't commit user files;
firmware from `/media/rukozhop/data1/ios-sweet-data/bt_fw/` (`crbtfw*.tlv`,
`crnv*.bin`, NOT `ap*`); patch source HakiOS `62e09f8` APSL-2.0; Linux GPL
read not copied. Findings `docs/agent-progress/2026-12-08-sweet-bt-wcn3990-0180.md`.
