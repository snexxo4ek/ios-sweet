## 2026-12-11b: Wi-Fi never comes up, the present path waits on the GPU, idle fires during boot

**State.** `bt-flip-idle2` booted (`logs/boot_log.txt`, `sweetepoch=1796985522`): the black
screen is gone (Metal discovery + `Metal device allowed` + 335 `redwoodmetal`), `SWEET FLIP:
on`, 305 flips, 0 timeouts/underruns, `SWEET FREEZE` 0, canvas 750x1624. **Wi-Fi is dead**
and the UI lags.

- Wi-Fi: `logs/wland_4mb.log` (this boot; `logs/wland.log` is the 2026-12-05 2 MiB run) —
  modem boots, cell up, WLFW `0x47` up at 17.3 s, `tms/pdr_enabled -> 1`, `kernel/elf_loader
  -> 1`, but `msm/modem/wlan_pd` is `0x7fffffff (uninit)` at 20.1 s, no `wlanmdsp.mbn` tftp
  read, and 0014's watchdog (`radio not up within 30000 ms; deep sleep sleep(60)`) stops
  everything at 30.4 s. Kernel: no `flame wlan: the radio is up` in ~228 s (working boot:
  49 s). Two changes since the working boot: 0180's BT ran for the first time (shared
  WCN3990 rails voted, `sw-ctrl low after wait`, 4 x HCI_Reset timeout, thread stops) and
  wland went 2 MiB -> 4 MiB.
- Lag: 21.2 presents per active second wait for the GPU (working boot 4.0), 20.5 presents/s
  vs 35.9, GPU busy 31 % vs 19 %, `exec` 1582 us vs 1251 us; the copy is unchanged
  (4.8–5.1 ms). `sweetfbflip=1` is the only new element inside that path.
- 0182's idle timer fires 30 s into boot (`swaps == 0` while the logo is up, line 521) and
  its injected power key later puts the panel to sleep at line 1624.

**1. Boot the no-BT image** (RAM only, user confirms; nothing is written to a partition):
```
fastboot boot shim/out/shim-boot-bt-flip-idle3.img
```
sha256 `47732855ca77e35db5d03b7498ff8aee03ad673497b4a2396ad09b0ae10e419f`, `RAMDISK MATCH`,
identical boot-args to `bt-flip-idle2` except that `sweetbt` is absent. In the ring:

- `SWEET METAL: discovery properties published` + `Metal device allowed` (else the image is
  wrong again);
- **no** `SWEET BT:` line at all (that is the point: 0180 off);
- `flame wlan: /dev/wlan ready`, then — the decisive line — `flame wlan: the radio is up
  (…)` and `net: the link (wcn3990) is up`, and `logs/wland_4mb.log` must show
  `tftp: read … wlanmdsp.mbn`, `servreg: … state` no longer `uninit`, and no
  `0014: Wi-Fi radio not up within 30000 ms`;
- if the radio is still absent, the 4 MiB wland (0013/0014/0015) is the cause, not BT:
  reinstall the 2 MiB build that worked on 2026-12-10 and add logging around
  `wlfw_start()`.

**2. Then the lag A/B.** Same image, next boot, `SWEETFBFLIP=0` (everything else equal):
if the GPU waits drop back to ~4/s and presents/s rise, 0170's flip is what serializes the
present path on this root, and it should go back to opt-in (`SWEETFBFLIP=0` default) until
the guard can be enabled (line counter off = `guard off`).

**3. Fix 0182 before the next CI run.** Arm `idle_last` only after the first present of the
display-on interval (a `presents != 0` seen since `fPowerOff` went 0), so the timer cannot
turn the panel off during boot. Also consider `sweetidle` >= 60 in the test images.

**4. User's eyes, same boot.** Smoothness vs the previous boot; whether the panel stays on
while the user reads; whether Wi-Fi rejoins by itself.

**5. wland half: written, not built (separate CI).**
`userspace/wifi/wland-4mb/0016-sweet-wlan-quiet-after-display-off.patch` (46 added lines)
reads `kern.sweet_wlan_sleep` once a second; while 1 it polls the glink rings every 20 ms
instead of 1 ms and does no scans, and on wake it rescans. It applies cleanly on a fresh
donor checkout after the 12 pinned + 0013-0015 patches (verified here with `git apply`).
Build it with `gh workflow run wifi.yml` (macos-15-intel runner; 30 min timeout), then
install `userspace/out/wland-4mb` with `sudo tools/install-wifi-usbnet.sh` (never
`--skip-rmtfs`) and reboot. In `/var/local/wland.log` look for
`0016: no kern.sweet_wlan_sleep ... never quiet` with an old kernel, and
`0016: display off, quiet down (kern.sweet_wlan_sleep=1): poll every 20 ms, scans paused`
then `0016: display on, back to work ...` with 0182. This quiets the daemon (1 kHz poll
loop -> 50 Hz, no scans); it does **not** suspend the WCN3990 firmware, which needs a WMI
PDEV_SUSPEND path this donor does not have.

**6. Still pending from 2026-12-10b/c.** `SWEET_GAMUT=srgb` A/B for MobilePhone,
`sudo tools/install-wifi-usbnet.sh` (never `--skip-rmtfs`), `sudo tools/sweet-root-tweaks.py
/mnt/iosroot`, and the BT bring-up itself (0180 now reaches `sending HCI_Reset` and times
out 4 x 500 ms; the chip's `SW_CTRL` never goes high, so the rails/UART power-on sequence
is the next thing to read, not the HCI layer).
`SWEET_GAMUT=srgb` A/B for MobilePhone, `sudo tools/install-wifi-usbnet.sh` (never
`--skip-rmtfs`), `sudo tools/sweet-root-tweaks.py /mnt/iosroot`.

**Preserve.** No protected partitions/GPT; `userdata` writes only with the user's
confirmation; no dumps/serials/Apple artifacts or firmware in git (`logs/` gitignored);
don't commit untracked user files; no `reset --hard` / `clean -fd`; leave
0013/0014/0015/0176/0179 alone (0181/0182 only add to them).

---

## 2026-12-10c: rebuild after the TLMM-window fix — the first `sweetbt=1` boot panicked in `ml_io_map`

**State.** Kernel `8c5ee31` + `sweetbt=1` panicked at start:
`kmem_alloc(0xfffffe100c304ad8, 3145728, 0x100021): failed with 3 @vm_kern.c:178`.
`0x100021` = `KMA_NOFAIL|KMA_PAGEABLE|KMA_PERMANENT` = `io_map()`/`ml_io_map()`
(`osfmk/arm/io_map.c`, `IO_MAP_SIZE` = **8 MiB** submap, `KMA_NOFAIL` turns the
run-out into `__kmem_failed_panic` at `vm_kern.c:178`; 3 = `KERN_NO_SPACE`).
0180 asked for **two 3 MiB TLMM windows** (GPIO38-41 south, GPIO73 north).
Fixed in 0180: `BT_TLMM_SOUTH_PA 0x03d26000`/`0x4000` and
`BT_TLMM_NORTH_PA 0x03949000`/`0x1000`, offsets via `BT_TLMM_SOUTH_OFF`/
`BT_TLMM_NORTH_OFF`; total BT io-submap share 424 KiB. `check-patch.py` ok,
`git apply --check` clean on `~/cxnu` @ `295549c`; **not built or booted**.

**1. Rebuild on CI** (a local single-file test is not enough: the patch adds
`bsd/dev/sweet_bt.c`, `sweet_bt_host.c`, `BoardBluetooth.cpp`). Push and watch
`gh run list --workflow=xnu`; in the build log confirm `0180` is applied (no
`Skipping patch ... 0180 ...`) and that `sweet_bt.o` + `sweet_bt_host.o` build.
Then `strings kernel.development.sweet | grep 'sweetbt=%d: starting'` must find
it (one line), and `llvm-nm | grep sweet_bt_init` must name the symbol.

**2. Image + boot** (`fastboot boot`, RAM only, user confirms):
```
tools/sweet-gpu-image.sh <kernel-dir> bt-tlmm "sweetbt=1"
```
Capture the **head** of the ring. The panic must be gone and the first lines
must be `SWEET BT: sweetbt=1: starting` → `thread up: mode 1, firmware 1, ...`
→ `sw-ctrl GPIO73 mux ...` → `gpio38 cfg ... gpio39 ... gpio40 ... gpio41 ...`
→ `GCC clocks on` → `GENI_FW_REVISION_RO ...` → `UART 115200 8N1 ...`.
Record the first missing line verbatim. If `gpio38 cfg 0x0` (an unmapped page),
the TLMM **base** is what is wrong (DTS `pinctrl@3400000` vs 0x3d00000/0x3900000)
— change only that, with the log in hand.

**3. Still pending from 2026-12-10b:** the MobilePhone `'RGhA'`/P3 A/B
(`SWEET_GAMUT=srgb` on the image build), `sudo tools/install-wifi-usbnet.sh`
(never `--skip-rmtfs`) and `sudo tools/sweet-root-tweaks.py /mnt/iosroot`.

**Preserve.** No protected partitions/GPT; `userdata` writes only with the
user's confirmation; no dumps/serials/Apple artifacts or firmware in git
(`logs/` gitignored); don't commit untracked user files; no `reset --hard` /
`clean -fd`; leave 0013/0014/0015/0176/0179 alone.

---
*(2026-12-10b below assumed the `8c5ee31` artifact could be booted as is; it
now needs the rebuilt kernel.)*

## 2026-12-10b: the image that was booted is from 2026-12-08 and has no `0180` — rebuild the image from the `8c5ee31` artifact

**State.** The last boot did not run the patched kernel. `shim/out/shim-boot.img`
(mtime 2026-12-08 14:57:31 +03, built with `shim/out/payload-metal-bt.bin`) has
**0** `sweetbt`/`SWEET BT`/`sweet_bt_init` strings; its `sweetepoch=1796731049`
= 2026-12-08T11:57:31Z is launchd's first `2026-12-08 11:57:30` line. `0180`
landed 14:12 MSK that day, `e89481a`'s CI failed and `8c5ee31`'s kernel was
built 08:55 MSK on Dec 10 — so the image carried the Dec-5 kernel. The
`8c5ee31` artifact itself is correct: `_sweet_bt_init` is called from
`_sweet_ufs_rootdev` between `_sweet_wlan_smmu_start` and `_flame_wlan_init`
(the two lines that do print), the gating matches the source, and
`check-patch.py` is ok. **Do not "fix" 0180 again.** Evidence: `NOTES.md`
2026-12-10b.

**1. Build the image from the downloaded artifact** (no device write; this
overwrites `shim/out/shim-boot.img`, the current RAM image):
```
ls -l /tmp/opencode/k/kernel.development.sweet   # sha256 c1897f88…4850
tools/sweet-gpu-image.sh /tmp/opencode/k bt8c5ee31 "sweetbt=1"
grep -a -c "sweetbt=%d: starting" shim/out/shim-boot.img   # must be 1, not 0
```
`sweetbt=1` and `2` are now the same path. Firmware is already installed under
`/private/var/local/fw/bt/` (`crbtfw21.tlv`, `crnv21.bin`).

**2. Boot it (`fastboot boot`, RAM only, user confirms) and capture the head**
of the ring (`tools/sweet-log-pull.sh`, or cut the first 300 lines of
`logs/boot_log.txt.bin`). Expected order: `sweetbt=1: starting` → `thread up:
mode 1, firmware 1, firmware directory …` → `sw-ctrl GPIO73 …` → `GCC clocks
on, SE source …` → `GENI_FW_REVISION_RO …` → `UART 115200 8N1 …` →
`loopback` → `HCI_Reset`/`answered` → `product id … ROM version …` → firmware
`crbtfw21.tlv` + `crnv21.bin` → `identification complete; the firmware taken`
→ `sweet_bt_host_start()` / the `bluetooth` service. **Record the first missing
line verbatim**; that line names the real bug. Only then touch the TLMM base
(`0x3900000`/`0x3d0000` vs DTS `pinctrl@3400000`), and only that.

**3. MobilePhone ("Звонки") — no drawable, not a launch failure.** The app is
executed (:6936, :7826, no `CRASH`), but its window is a `525x1137 fmt
0x52476841` ('RGhA' = RGBA16Float, 8 B a texel) surface wrapping client memory,
and `RedwoodGPUUserClient::surfaceBuffer()` answers `0xe00002c7`
(`kIOReturnUnsupported`), so CoreAnimation gets no drawable and `SWEET FPS`
stays at 0 swaps / 0 presents. The cause of that format is the ADT: this image
still declares `artwork-display-gamut = P3`, so MobileGestalt reports extended
colour and CA asks for the half-float surface. One-change A/B on the same new
kernel:
```
SWEET_GAMUT=srgb tools/sweet-gpu-image.sh /tmp/opencode/k bt8c5ee31 "sweetbt=1"
```
which writes `artwork-display-gamut = "sRGB"` as the reference does. If
`0x52476841` still appears, the next step is 0087/0083 territory (add the
format, or let `surfaceBuffer()` describe the wrapped mapping) — **not** before
a log line proves which half of `s->memory == NULL || s->kernelAddress() == 0`
is taken; create returned 0, which points at `kernelAddress()`, but that is
inference.

**4. Wi-Fi and icons are unchanged from the previous section** — `sudo
tools/install-wifi-usbnet.sh` (never `--skip-rmtfs`) and
`sudo tools/sweet-root-tweaks.py /mnt/iosroot` are still the pending steps.

**Preserve.** No protected partitions/GPT; `userdata` writes with the user's
confirmation; no dumps/serials/Apple artifacts or firmware in git (`logs/` is
gitignored); do not commit untracked user files; no `reset --hard`/`clean -fd`;
leave 0013/0014/0015/0176/0179 alone.

---
*(the 2026-12-10 section below assumed the booted kernel was `8c5ee31`; its
"rebuild the kernel" step is done, keep the rest.)*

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
