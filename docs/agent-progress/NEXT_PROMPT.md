## 2026-12-11d: 0183 (touch edges/crop) + the TLMM base fix — build, boot, then the fill canvas

**State.** The user's `bt-flip-idle4` boot (BT on) has Wi-Fi up and smooth animations; BT still
`sw-ctrl low`, but that kernel predates 0180a (the thread runs before the radio). The DTS says
0180's four rails were right; the missing piece is `rfclka2` (XO clock). The TLMM base was wrong:
south = `0x3400000` (DT), north = +0x500000, west = +0x900000, so GPIO38-41 at `0x3d26000` were
in the west tile — 0180 now uses `0x3426000`. `0183` maps touches through the framebuffer's crop
rect (750/828/720/native), puts the edge bands in panel pixels (`sweetedge_top` 132 = the 44 pt
status bar, bottom 60, side 58), removes 0175's 15 px last-pixel snap and sends the first move
after a down at once. It also adds a 720x1600 @2x fill canvas. `check-patch.py` ok; both patches
apply on a tree rebuilt from the repo (`~/cxnu` is stale).

**1. Boot the built images** (CI 48963227389 @ 74b06cd, kernel `0959b042…`: 0172 + 0180b + 0183
all applied, ADT has the `wlan` node): `shim/out/shim-boot-touch-bt2.img` `827ee6d5…` (750x1624)
first, then `shim/out/shim-boot-touch-bt2-fill.img` `e39ee440…` (720x1600). RAM only, user
confirms. Check: `exec wifid` appears and Settings' Wi-Fi toggle turns on (the previous boot had
no `exec wifid` at all -- the ADT had no `wlan` node); `SWEET BT: ... sending HCI_Reset` now comes
after the 0xfc pulse and either answers (`answered`, then GETVER / crbtfw21.tlv) or names the next
missing piece. (Kept below: how they were built.)
```
SWEET_SCALE=2 SWEETFB_HZ=60 SWEETIDLE=30 tools/sweet-gpu-image.sh /tmp/opencode/k4 touch-bt   "sweetmetal=1 metal_profile=1 sweetmetal_procs=backboardd,SpringBoard gpu_ts=1 sweetmetal_async=1    sweet_fbpool=1 gpu_slack=1 sweetddr=1 sweetmetal_fc_undef=1 sweetfb_bilinear=0 sweetfb_fade=4    sweettouchhz=60 sweetpmem=1 sweetsmmuwlan=1 sweetwifid=1 sweetusb=2 sweetbt=1"
```
Boot it (RAM, user confirms). In the ring: `SWEET HID: touch registered (750x1624 frames, source
15,12 720x1600, edge top 132 bottom 60 side 58)`; `SWEET BT: thread up` **after**
`flame wlan: the radio is up` (the wait works); Wi-Fi stays up; BT either passes `sw-ctrl high`
(TLMM base was the bug) or still says `sw-ctrl low` (then `rfclka2` is the next change).

**2. The user's hands, same boot.** Pull the shade from the status bar on the left and on the
right (should open on the first try, no page scroll), back-swipe from both side edges, home swipe
from the bottom, and a normal scroll starting near the top edge (must not accelerate).

**3. Then the fill canvas A/B.** Same kernel, `SWEET_SCALE=fill` (canvas 720x1600 @2x, 360x800 pt):
`SWEET FB: ... 720x1600 frames, source 0,0 720x1600 scaled to the panel`, `SWEET HID: ... (720x1600
frames, source 0,0 720x1600, ...)`. Touches must map the whole glass (0..1079 -> 0..719,
0..2399 -> 0..1599) with no crop and no bars; check whether SpringBoard's layout at 360x800 pt is
acceptable (icon grid, status bar) before making it the default.

**4. BT after that.** If `sw-ctrl` is still low with the south base, vote `rfclka2` (RPMh clock,
not a vreg: needs a clock send, the way wland's QMP `{class: clock, res: ...}` does) and only then
look at the UART/H4 path again.

**5. Still pending.** `sudo tools/install-wifi-usbnet.sh` (never `--skip-rmtfs`),
`sudo tools/sweet-root-tweaks.py /mnt/iosroot`, wland 0016 (built by `wifi.yml`, not installed).

## 2026-12-11c: 0180a + 0182a written; build and boot with BT on, then the display

**State.** The A/B is decided: `bt-flip-idle3` (`sweetepoch=1797010629`, `sweetbt` absent) has Wi-Fi
(`flame wlan: the radio is up`, `en0 attached`, `wlfw: wlan config sent, mission mode on`, scans of
14-23 networks; no join — no SSID configured). The previous boot's dead `msm/modem/wlan_pd` was
0180's BT power-on. `0180a`: BT waits for `flame_wlan_ready()` (120 s) and, with the radio up, votes
no rails and sends no 0xfc pulse; the rail list now includes `ldoa9` 640 mV (it was missing).
`0182a`: the idle timer arms only after a presented frame. Both `check-patch.py` ok and `git apply`
clean on `~/cxnu` @ `295549c` + 0181. Not built, not booted.

**1. CI** (`gh workflow run xnu.yml`, ~30 min): the artifact must carry `wait_wlan_radio` /
`flame_wlan_ready` / `idle_armed`. Then build an image with BT **on** to prove the fix:
```
SWEET_SCALE=2 SWEETFB_HZ=60 SWEETIDLE=30 tools/sweet-gpu-image.sh /tmp/opencode/k3 bt-flip-idle4   "sweetmetal=1 metal_profile=1 sweetmetal_procs=backboardd,SpringBoard gpu_ts=1 sweetmetal_async=1    sweet_fbpool=1 gpu_slack=1 sweetddr=1 sweetmetal_fc_undef=1 sweetfb_bilinear=0 sweetfb_fade=4    sweettouchhz=60 sweetpmem=1 sweetsmmuwlan=1 sweetwifid=1 sweetusb=2 sweetbt=1"
```
Boot it (RAM, user confirms). It must show, in this order: `SWEET BT: sweetbt=1: starting` ->
`SWEET BT: thread up` -> **no** `SWEET BT: sw-ctrl ...`/rails before the radio: the thread waits,
so the Wi-Fi lines come first: `flame wlan: the radio is up` and `net: en0 attached`, then
`SWEET BT: GCC clocks on` / `UART ... loopback` / `sending HCI_Reset`. If `HCI_Reset` still times
out, the next one-change A/B is the south TLMM base `0x3400000` (DTS) instead of `0x3d00000`.
Wi-Fi must stay up in the same boot (`wland_4mb.log`: no `0014: ... deep sleep`).

**2. The idle timer.** Same boot: no `SWEET IDLE: no touch and no frame for 30 s` before the first
`SWEET FPS` with presents; the first one must come only after the desktop has drawn.

**3. Display: pick one and implement it.** Three options, all in `tools/mkadt.py` + `0172`:
- **native 1080x2400 @3x** (`sweetfb_native=1`, display-scale 3, 360x800 pt): 1:1, no crop, no
  resample, no bars. Needs 0170 to flip without `fScale` (`0170:484` is `fFlip && fScale`), else the
  full 10.4 MB copy per present is back. The cleanest end state; two changes (mkadt + 0170).
- **828x1840 @2x**: exactly the panel's 0.45 aspect (no crop), but 1080/828 = 1.304 non-integer
  (bilinear with `sweetfb_filter=1`); needs a new canvas branch in 0172.
- **750x1624 (now)**: exact 1.5x, sharp, but crops 15 px/side + 12 px top/bottom and the logical
  375x812 pt is not the panel aspect.
Measure sharpness/bars with a test pattern; do not change two of the three at once.

**4. Artefacts (independent of the canvas).** In this boot backboardd asked 10 times for a drawable
of `surface 9`, a 1x1 BGRA surface created by **CollectionsPoster**, and `surfaceBuffer()` answered
`0xe00002c7` because it wraps the process's own memory (`s->memory == NULL`,
`xnu/patches/0083-sweet-gpu-redwood.patch:1520`). Fix that path (describe a wrapped surface by
mapping the client's memory, or copy it once at create) — it is the concrete "empty icon/glyph"
lead. Separately try `SWEET_GAMUT=srgb` (the ADT still says P3, so CA asks for RGhA/RGBA16Float:
`fmt 0x52476841` once this boot). The blur is a third thing (backdrop/framebuffer fetch under batch
reordering, `METAL_FINDINGS` #7; 0026 is opt-in and unverified) — do not mix it with the canvas work.

**5. Still pending.** `sudo tools/install-wifi-usbnet.sh` (never `--skip-rmtfs`),
`sudo tools/sweet-root-tweaks.py /mnt/iosroot`, and wland 0016 (built by `wifi.yml`, not installed).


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
