## 2026-12-04: build + boot 0176/0177, disable the sleep daemons, rebuild `wland` with a 4 MiB rmtfs buffer

Four things are written and locally validated; none is built or booted. Details `NOTES.md` 2026-12-04.

**1. Power (0176) — CI build first, then one boot with defaults.** Push the branch: `.github/workflows/xnu.yml` builds `DEVELOPMENT`/`SWEET` and applies the patches with `git apply` (it fails the run if `0175` does not land; 0176/0177 are new, so read the compiler output for `bsd/dev/sweet_power.c`). The likely compile risks are only the declarations: `ml_io_map`/`sweet_gpu_regs` return `vm_offset_t`, `delay()` needs `kern/clock.h` (already added), `PE_parse_boot_argn` comes from `pexpert/pexpert.h`. On the phone, lock and unlock the screen and read the kernel console: one `SWEET POWER: display off: cpu 8/10 -> 0/0, gpu 6 -> 2` and one `... display on: cpu 8/10, gpu 6` per transition. Control boot: `sweetpower=0` must print nothing and the phone must stay at the old clocks. What to measure: sleep heat/battery (the point of the patch) and that wake is not slow (clocks are restored before the panel is drawn). If a transition logs `(unchanged: gmu not ready)` the CPU half still worked; that is the `sweetgpu`-unset case.

**2. Root daemons (Task 1.2).** Run `sudo tools/sweet-root-tweaks.py` (or the image build that calls it) and confirm `launchd.plist: N _PanicOnCrash renamed, 5 background jobs removed, 3 app extensions unregistered` (plus the existing persistence steps). On a boot with the display asleep, `top`/`ps` must no longer show `chronod`, `PosterBoard`, `AegirPoster`, `CollectionsPoster`, `analyticsd` or `ReportCrash` burning a core; if the lock screen loses its widgets that is the expected trade-off, not a bug.

**3. GMEM without `sysmem` (Task 2, 0177).** Boot `sweetgpu=2 sweetmetal=1 metal_profile=1 gpu_ts=1` and **without** `sweetmetal_fddebug=sysmem`. Success: no `SMMU`/`FAR`/`THE GPU DID NOT` line, GMEM batches > 0 in the stats, GPU ~18.9 ms a submission, and the UI keeps drawing. Control: `gpu_slack=0` on the same image should bring the 60 Hz fault back. If it faults with slack on, the 3456-byte over-read is bigger than 0164's one-granule allowance and the number must be recomputed from the FAR.

**4. Wi-Fi (Task 3) — the 3 MiB rmtfs buffer is now built.** The donor `phone/wifi/rmtfs.c` is edited before compilation by `tools/wifi-bufsize-step.py` (`BUF_SIZE 0x200000` -> `0x400000`, comment "2 MB" -> "4 MB"), which also asserts `hyp_assign(buf_pa, BUF_SIZE, ...)`, `if (size <= BUF_SIZE)`, the `tmp[BUF_SIZE]` staging buffer and the buffer span `0xE1001000..0xE1401000` (4 KiB guard at each end). `.github/workflows/wifi.yml` (registered on `main`; `gh workflow run wifi.yml`) fetches the pinned donor `Yofuness/ios-sunfish@f09fdb5`, verifies and applies the 12 `userspace/wifi/wland-0239` patches (`tools/wifi-fetch-patches.py`, sha256-pinned at `DC28088/ios-sweet@01008be`), builds and signs `wland`+`netsvc`, and uploads artifact **`wland-4mb`** with `SHA256SUMS`, `wifi-build.json` and `rmtfs-4mb.diff`. Download it, install with `tools/install-wifi-usbnet.sh` (`WIFI_SRC=<artifact dir>`, **without** `--skip-rmtfs`; the script accepts the rebuilt binary via its `wifi-build.json` and removes `rmtfs/.buffer`), flash (confirm with the user first) and boot. Expected `wland.log`: `rmtfs: alloc 3145728 bytes for 1 -> e1001000` is accepted, the modem stays at `state 6`, then `tftp: read .../wlanmdsp.mbn`, `wlfw:` and the kernel's `flame wlan: the radio is up` / `FW_HELLO`; any `state 7` after the alloc means the size was not the only limit. `modem_fsc` is still never opened, so the fsc image stays unverified. The `0xE1001000..0xE1401000` window is the pre-checked low-RAM carve-out just after `radio.c`'s CE pool; the helper refuses a larger size without `--allow-beyond`, but the final confirmation is still a boot (watch for an SMC/XPU fault).

**5. Optional, not done: 0172 would apply after a two-tab whitespace fix.** Its last `SweetHID.cpp` hunk (`@@ -509,14 @@`) has `IOLockUnlock(fLock);`/`return;` with one tab where the tree has two, which is why CI skips the whole patch. Fixing it switches on the 828x1792 canvas + DSI backlight, a behaviour nobody booted here; if that is wanted, fix the two context lines and re-run `git apply --check` 0172 -> 0173 -> ... -> 0177 before building.

## 2026-12-03d: 0073/0074 patched (build + boot), and `wland_internal.txt` is the wrong file

`logs/wland_internal.txt` is **not** a wland log: 80 lines of `strings` from a SIM/carrier-setup Mach-O (`Failed to load BuddyML: %@`, `RemoteUIController` selectors, two CSS rules with base64 PNGs, `_CTCellularDataPlanActivationFailed`), with 0 matches for `wland|wlfw|tftp|rmtfs|radio|modem|boot:|qmi|glink|smem`. Do not diagnose Wi-Fi from it. Details `NOTES.md` 2026-12-03d.

**USB: patches ready, needs a CI build + boot.**
1. `0073`: `ud_epcmd()` budget is now 1000 x `delay(10)` (10 ms); the five ep0 commands are `ud_ep0_setup()`, which prints `GCTL`/`DEPCMD(0)`/`DSTS` on failure; the first failure triggers `ud_core_reset()` (`GCTL.CoreSoftReset` bit 11, 100 ms, `GCTL`/`GUSB2PHYCFG`/`GUSB3PIPECTL` saved and restored), `ud_dev_init()`, then **one retry of all five commands**. `0074`: the QSCRATCH VBUS override now runs before the ep0 block. `0075` unchanged.
2. `python3 tools/check-patch.py` -> ok (already run); push the branch to trigger `.github/workflows/xnu.yml` and read the `sweet_usb.c` errors — nothing was compiled on this host.
3. Boot with `sweetpmem=1 sweetsmmuwlan=1 sweetwifid=1 sweetusb=2` and grep: `ep0 setup failed` must be absent, or followed by `ep0 setup retry after core reset` and then `running (DSTS ...)`, `connected, speed`, `configured (`, `ECM endpoints configured`, growing `ue0 rx`. If it still fails, the new line gives `GCTL`/`DEPCMD(0)`/`DSTS`: `DSTS` bit 0 = still halted, `DEPCMD(0)` bit 10 = command still active.
4. Host side: `dmesg -w` / `lsusb` during the boot, to see whether a stale `fastboot` device is still there.

**Wi-Fi: no code change; get the real log.**
1. Mount the userdata image read-only on the host and read `/private/var/local/wland.log` (+ `.prev`), or reinstall with `--console`. That is the only file that names the line (`boot: no ready from the modem` vs `rmtfs:` vs `tftp:` vs `wlfw:`).
2. Before changing wland: supply the four rmtfs EFS images (`/var/local/fw/rmtfs/{modemst1,modemst2,fsg,fsc}.img`; the install used `--skip-rmtfs`) and re-run `tools/install-wifi-usbnet.sh`, which rebuilds `ios16-wifi.simg` (reflashing `userdata` needs the user's explicit confirmation).
3. Success markers, in order: `boot: modem ready` -> `tftp: ... wlanmdsp.mbn rsize=3812144` -> `wlfw: chip 0x140 family 0x4002 board 0` -> `board data sent (... bdwlan.b00, 19152 bytes)` -> `flame wlan: the radio is up` -> `net: en0 attached` -> `apple80211` scan/join.

**Touch: nothing to do** (verified on the 12-03 boot).

## 2026-12-03c (superseded by 2026-12-03d): USB now dies at `SETEPCONFIG`; fix that first, then read `wland.log`

Boot of `6406e1d` (`logs/boot_wifi_usb.txt`, 9,126 lines; `logs/net_diag_2.txt`): touch fix **verified**, Wi-Fi unchanged, USB regressed to an earlier failure. Details `NOTES.md` 2026-12-03c.

**USB (do this first).** The probe prints `SWEET USB: ep0 cmd 0x1 timeout` (`:185`) and `endpoint 0 setup failed` (`:186`), then returns from 0073's endpoint block, so `DALEPENA`, `ud_start_setup()`, 0074's VBUS override, `DCTL.RunStop` and the event thread never run; that is why 0075's `reset:` line is absent and why the host sees nothing (`sweet-usbnet.sh:17` waits forever). The probe code is byte-identical to the 12-02 boot that enumerated (only 0075 changed, post-configure), so treat this as a command/PHY state or timeout-budget problem, not a patch regression.
1. In `0073` (`ud_epcmd`): the poll budget is 1000 x `delay(1)`; the soft-reset loop uses `delay(1000)` per ms, so the ep0 budget is ~1 ms if `delay` is µs. Raise it (e.g. `delay(10)` x 1000) and print `GCTL`/`DEPCMD(0)`/`DSTS` when it expires.
2. On a `DEPSTARTCFG` timeout, do a `GCTL.CoreSoftReset` (bit 11) + wait and retry the endpoint block **once**, instead of returning.
3. Move 0074's QSCRATCH VBUS override (`HS_PHY_CTRL |= UTMI_OTG_VBUS_VALID | SW_SESSVLD_SEL`, `SS_PHY_CTRL |= LANE0_PWR_PRESENT`) **before** the ep0 commands, so a retry can actually connect.
4. `python3 tools/check-patch.py` on 0073/0074/0075, CI build, boot with `sweetpmem=1 sweetsmmuwlan=1 sweetwifid=1 sweetusb=2`, then grep: `ep0 cmd` must be gone, `running (DSTS ...)` present, `connected, speed 0` present, and on each re-enumeration `SWEET USB: reset: was configured 1, dropped N tx frames` + `ECM endpoints configured` + growing `ue0 rx`. On the host run `lsusb`/`dmesg -w` during the boot to see whether a stale `fastboot` device is still there.

**Wi-Fi (read-only step, no code).** Same stop as 2026-12-02: last kernel-visible `smc 42000205 resumed 129 times -> 0` (`:1025`, PAS auth_and_reset) + `alloc 16384` (`:1027`), then 0 `flame wlan:`/`net: `/`en0`/`apple80211` for ~25 min. `flame wlan: the radio is up` exists only on wland's `FW_HELLO` write to `/dev/wlan` (0147:651), so the stop is between PAS and the firmware download. Pull `/private/var/local/wland.log` (mount the userdata image read-only on the host) or reinstall with `--console`; supply the four rmtfs EFS images (`--skip-rmtfs` was used) before changing wland.

**Touch: no action.** 293 down / 293 up, 44 edge (15.0 %), 0 mismatches with the new rule (old rule: 218 = 74.4 %); sides bottom 30 / right 9 / left 3 / top 2, all real border starts, `edge` never on `up`. The 828 branch was not exercised (ADT 750x1624). UI behaviour is not in the log (0 `|SpringBoard|` lines).

**Log bookkeeping:** this capture replaced the 11,267-line `boot_wifi_usb.txt`; the 2026-12-03 entry's `boot_wifi_usb:NNNN` references no longer resolve in the file. `net_diag.txt` is the 12-02 boot and is the reference for "USB that enumerated".

## 2026-12-03b: the two patch fixes are in — build, then boot

Both defects from the 2026-12-03 log are patched (details `NOTES.md` 2026-12-03b):
- `0071-sweet-touch-edge.patch`: edge flag now computed in presented frames (`15+x*720/1080`, `12+y*1600/2400` for `fScale`), so only the real 48-px screen border is an edge. `0172` got the matching 828x1792 inverse.
- `0075-sweet-usb-ecm.patch`: new `ud_bus_reset()` clears `ud.configured`/`ud.data_alt`, drains the TX queue, clears `ud.tx_busy` and the RX/TX/INT `DALEPENA` bits; the next `SET_CONFIGURATION` re-runs `ud_configure()`+`ud_rx_arm()`. TRB status is checked in `ud_event()` (0/13 = OK/short packet).

1. Run `python3 tools/check-patch.py xnu/patches/0071-sweet-touch-edge.patch xnu/patches/0075-sweet-usb-ecm.patch xnu/patches/0172-sweet-fb-canvas-828-and-dsi-backlight.patch` (expect `ok`, exit 0) and push the branch to trigger `.github/workflows/xnu.yml`; read the build log for `SweetHID.cpp`/`sweet_usb.c` errors (the 0071 edge block now uses `fScale`, declared by 0129 — the final tree is what compiles).
2. Flash the new kernel + the same `ios16-wifi.simg`, boot with `sweetpmem=1 sweetsmmuwlan=1 sweetwifid=1 sweetusb=2`, and grep the log: expect `SWEET USB: reset: was configured 1, dropped N tx frames` at each re-enumeration, `ECM endpoints configured` once per reset, no `ep5 cmd 0x6 status 1`, and `ue0 rx` growing again. Touch: `SWEET HID: ... edge` should almost disappear (~15 % of contacts, only real border starts).
3. USB still needs host NAT for internet (`sudo tools/sweet-linux-share.sh`) after ARP works; run `dmesg -w` on the host during a ping to catch the reset cause if the bulk pair still drops.
4. Wi-Fi is unchanged by this commit: read `/private/var/local/wland.log` (or reinstall with `--console`) and supply the four rmtfs EFS images before changing wland.

## 2026-12-03: real boot of `ios16-wifi.simg` — what to read next (log answered 3 questions)

Boot: `ios16-wifi.simg` flashed to `userdata`, `sweetpmem=1 sweetsmmuwlan=1 sweetwifid=1 sweetusb=2`. Logs: `logs/boot_wifi_usb.txt` (11,267 lines), `logs/boot_head.txt`, `logs/net_diag.txt`. Full analysis: `NOTES.md` 2026-12-03.

**USB — configuration is done, data is not.** `ue0 192.168.7.2/24 up (err 0)`, `netsvc` ran, configd added `192.168.7.0/24` + default via `192.168.7.1`. But RX stops at 164 frames, TX at 183, the host re-enumerates three times, and after a reset the driver never reprograms/re-arms (only one `ECM endpoints configured` vs four `configured (1)`; `ud.configured` is never cleared) and the notify End Transfer fails (`ep5 cmd 0x6 status 1`).
1. Add a TRB-status print in `ud_rx_done`/`ud_event`, and on bus reset clear `ud.configured`, `ud.tx_busy`, the tx queue and call `ud_configure()`+`ud_rx_arm()`; kernel rebuild + `fastboot boot`.
2. On the Linux host run `dmesg -w` while pinging: the `usb ... reset` reason (descriptor read error / babble / overrun) is only on the host side.
3. Only after ARP resolves: `sudo tools/sweet-linux-share.sh` for NAT. Do not touch `netsvc` — it already published.

**Wi-Fi — read `/var/local/wland.log` before changing anything.** Kernel reached `/dev/pmem`, BCM votes, stream armed, SMR6 mapping and `/dev/wlan`; wland ran and its `/dev/pmem` traffic is visible (four rails + rfclka2 + cx/mss -> 0, 2x `alloc 16384`, PAS `42000201`/`42000205` -> 0). After that the radio never announces itself (0 `flame wlan: the radio is up`, 0 `net:`, 0 `apple80211:` in 15 min). wland's stdout is **not** captured (proof: its first line `wland auto: boot ...` is missing), so the missing markers prove nothing about the BDF.
1. Pull `/private/var/local/wland.log` from the phone's (post-boot) root — mount the userdata image read-only on the host — or re-run the installer with `--console` so the job writes stdout to `/dev/console`, then boot again.
2. `rmtfs_fw/` was absent, so the install used `--skip-rmtfs`: `/var/local/fw/rmtfs/{modemst1,modemst2,fsg,fsc}.img` are missing and wland itself serves them to the modem. With the EFS images present, re-run `sudo tools/install-wifi-usbnet.sh` and expect `wland.log` to move past `boot: ...`/`qmp:`/`glink:` to `tftp: read .../wlanmdsp.mbn`.
3. Do not conclude anything from the absence of `net: WLFW bring-up failed` (wland stdout).

**Touch — the edge flag is wrong by a factor of 750/1080.** `0071` compares raw panel x/y (0..1079/0..2399) with `fLogicalW/H=750x1624` and `fOffX=fOffY=0`, so `x<48 || x>701 || y<48 || y>1575` is "edge" (252/252 events match; right third + bottom third).
1. Disable now: `UInt32 mask = 0;` in `SweetHIDTouch::touch` (drop the `fEdge` mask) — no edge-tip events, no edge acceleration; trade-off: the real bottom-edge home swipe loses its hint.
2. Correct instead: `lx = fScale ? 15 + x*720/1080 : x + fOffX`, `ly = fScale ? 12 + y*1600/2400 : y + fOffY`, then the 48 px threshold.
3. Zero-code A/B: boot the native 1125x2436 ADT (`mkadt.py` default) instead of 750x1624; `fOffX/fOffY=22/18` and the raw/logical gap becomes ~26 px.

## 2026-12-02b: two independent tracks — USB internet now, Wi-Fi binary from CI

**USB internet (no kernel change, no Wi-Fi dependency):**
1. Boot the current `gpu-k6a` kernel with `sweetusb=2` in `EXTRA` (`tools/sweet-gpu-image.sh K T "sweetusb=2"`), on the host run `bash tools/sweet-usbnet.sh logs/live-NAME.txt`; verify `SWEET USB: ue0 192.168.7.2/24 up` and that the UDP-5140 log arrives.
2. Root image: one command installs `wland`, `netsvc`, the firmware and both launchd jobs and rebuilds the .simg:
   `sudo tools/install-wifi-usbnet.sh` (defaults `ROOT_IMG=$DATA/ios16-root.img`, `OUT_SIMG=$DATA/ios16-wifi.simg`, `WIFI_SRC=/tmp/wifi-0239`, `MODEM_FW=$DATA/modem_fw`, `RMTFS_FW=$DATA/rmtfs_fw`). It verifies `SHA256SUMS`, backs up the original plist to `$ROOT_IMG.launchd.orig`, and is idempotent. `--dry-run` prints the plan only; `--skip-rmtfs` if the EFS images are absent; `--console` adds `/dev/console` logging via `tools/patch-launchd-plist.py`.
3. On the phone the job runs `netsvc up` (defaults `ue0 192.168.7.2 255.255.255.0 192.168.7.1 1.1.1.1 8.8.8.8`); check `netsvc show`, `scutil --dns`, `route -n get default`, `ping 1.1.1.1`.
4. Host: `sudo tools/sweet-linux-share.sh` (nft `ip sweet_share` masquerade/forward, `ip_forward=1`, DOCKER-USER accepts; untested here). `... off` to revert.
5. If configd still believes only `lo0`, the next thing to read is `SWEET NET:` around the `0081` link event and whether the kernel publishes a real IONetworkInterface for `ue0`.

**Wi-Fi (no local toolchain, so use the prebuilt binary):**
1. `gh api repos/DC28088/ios-sweet/actions/artifacts/14880861130/zip > /tmp/wifi-0239.zip` (or a newer `sweet-wifi-0239-ios16` id) — `wland` sha256 `50211bc5…`, `netsvc` sha256 `005e61f8…`; verify against the bundled `SHA256SUMS`/`wifi-build.json`. Do not build: no clang/lld/ldid/SDK here.
2. `sudo tools/install-wifi-usbnet.sh` (step 2 above) already adds `wland`, the firmware, `org.ios-sweet.wland` (`/var/local/bin/wland auto`, RunAtLoad) and deletes the stale `/private/var/local/wland.boot`. Then the unchanged rungs (`sweetpmem=1 sweetsmmuwlan=2` -> `=1` -> `+sweetwifid=1`) and `tools/sweet-root-fixes.py --only netprefs` on a mounted root. The userdata flash still needs explicit confirmation.
3. Do not try to replace `wland` with hakios-ref (Linux WCN6750/`ath11k`) or a fresh rewrite; only the binary + the 12 public patches are proven together.

## 2026-12-02: Wi-Fi WCN3990 — next concrete step (host reasoning done, no device)

Facts now recorded in `docs/agent-progress/2026-12-01-wifi-wcn3990-state.md` (2026-12-02 section) and `NOTES.md`:

- `sweet_k6a` has **no `qcom,wcn3990-wifi`**; the node is `qcom,icnss@18800000`. Nothing in the DTS names a BDF.
- The only proven file is `bdwlan.b00` (copy of the 19152 B `bdwlan.bin`). `bd_k6agl.bin`/`bd_k6ain.bin` (26328 B) are unnamed by DTS/kernel — guess fallback only.
- Rung 1 `sweetpmem=1 sweetsmmuwlan=2`; Rung 2 `sweetpmem=1 sweetsmmuwlan=1` (**not** `=2` + `=1`); radio rung adds `sweetwifid=1` + `SWEET_WLAN=1`.
- Current `ios16-root.img` has no `/private/var/local` and no `org.ios-sweet.wland` job: binary + launchd job + firmware must be added to a new image.

Next steps, in order (all need the user: `wland` binary, firmware, destructive `userdata` reflash):

1. Use the **published binary** instead of hunting a local copy: `gh api repos/DC28088/ios-sweet/actions/artifacts/14880861130/zip > /tmp/wifi-0239.zip` gives `wland` sha256 `50211bc5…` + `netsvc` sha256 `005e61f8…` + `wifi-build.json` (donor `f09fdb5`, 12 patches). The older `/var/local/bin/wland` sha256 `951a05a2…` is superseded by this one; both need patch 0002's kernel side. Firmware from `/media/rukozhop/data1/ios-sweet-data/modem_fw/`.
2. New root image: mount `ios16-root.img` rw, add `/private/var/local/bin/wland` 0755, `/private/var/local/fw/modem/{wlanmdsp.mbn,bdwlan.b00,modem.*,*.jsn,modem_pr/}`, rmtfs images, and the `org.ios-sweet.wland` job in `/System/Library/xpc/launchd.plist`; run `tools/sweet-root-fixes.py --only wland-boot,netprefs`.
3. `SWEET_WLAN=1 tools/sweet-gpu-image.sh ...` (ADT `--wlan`) + Rung 1 args, `fastboot boot` (RAM, non-destructive), check `SWEET PMEM`, `SWEET SMMU: BCM votes SN15=0 CN0=0`, `SWEET FPS` alive.
4. Same image with `sweetsmmuwlan=1`, check `WLAN 0x240/0x1 -> CB4 via SMR6 ... ok`.
5. Add `sweetwifid=1`, then expect `/dev/wlan`, `en0`, `exec wland`, `tftp: ... wlanmdsp.mbn rsize=3812144`, `wlfw: chip 0x140 family 0x4002 board 0`, `board data sent (... bdwlan.b00, 19152 bytes)`, `radio: *** WMI READY`, `flame wlan: the radio is up`, and **no** `net: WLFW bring-up failed`.
6. Only then the destructive `userdata` reflash (snapshot first, explicit confirmation; keep boot/recovery/modem/persist/fsg/fsc/dtbo/vbmeta/GPT).

## 2026-12-01 (gpu-k6b): XR fallback landed as metal 0025 + kernel 0087 + CA prefs (NOT device-verified)

- New patch `userland/metal/0025-wide-color-xr-fallback.patch` (next after 0024; full 0001-0025 replay passes on donor `a79ff07`):
  - `air_metal.c`: 94 + 550-555 => `PIPE_FORMAT_B8G8R8A8_UNORM/_SRGB`; Metal-visible format stays 554, so texture/pipeline still agree.
  - `redwooddrawable.m`: substituted formats served as `'BGRA'`/4 instead of refused, one `redwooddrawable: pixel format ...` line per process.
  - `redwoodmetal.m`: MTLDevice answers UIKit asks (rotation NO, linear alignment 64, counter sampling NO, binary archives/dynamic libraries/rate maps/shared textures nil, events nil, default sample positions, tile pipelines nil).
  - `xnu/patches/0087`: add `'w40a'` (552) to the BGRA substitution — **kernel rebuild required for 552 only**.
  - `tools/sweet-root-tweaks.py`: `com.apple.CoreAnimation` `DeepFramebuffer=NO`, `WideColor=NO`.
- **115 (RGBA16Float) is not substituted.** It is already served as `'RGhA'`/RGBA16Float; a 115->80 table mapping would halve the texel size and mis-stride both imports and `replaceRegion:`. If 115 is the real failure, the fix is a kernel `'RGhA'`->BGRA substitution plus a 115->80 drawable/pipeline mapping, not this patch.
- Next, cheapest first: (1) `SWEET_GAMUT=srgb` RAM boot (the reference's own lever, already committed); (2) root with the two CA prefs; (3) CI-dispatch `metal.yml` for 0025, then a RAM boot with 0025 + kernel 0087 and `sweetnull=AegirPoster,MobileSlideShow`, grepping `redwooddrawable: pixel format` and confirming no `CAMetalLayerInvalid`. No build/flash/device yet.

---

## 2026-12-01 (gpu-k6a): touch edge full-range 0071+0175 (NOT device-verified)

- Clamp = patch **0058** `x>1079/y>2399`, then `+fOffX/fOffY`, `/fLogicalW/H` (+0129/0172 scaled) => edge `lx=0/fLogicalW-1/ly=0/fLogicalH-1` unreachable; top-shade swipe fails + phantoms.
- Fix: **0071** removes clamp; **0175** ordered hunk clamp+snap panel edge->`0..fLogicalW-1/0..fLogicalH-1`, recompute `moved`. `check-patch.py` 158/158 + ordered `git apply` replay. NOT CI/HW. Rebuild kernel (`tools/xnu-tree.sh`+`sweet-gpu-image.sh`, apply 0001->0175 strict; **`boot_latest.txt` = 0175 active** (`voting L7C`,`ldoc7`,`L7C ACTIVE`,no `event reject`,GT9896 `probe 0x5d err=0`); `probe 0x38 err=6`=focaltech not k6a; `L11C/ldoc11`+no-`SWEET HID` case=`logs/boot_metaltest_0175.txt`), boot RAM, expect `L7C`+`SWEET HID`+no `event reject` range + edge swipe from `ly=0`. Actual boot `SWEET_SCALE=2` 750x1624 (not 1125x2436). `touch_focaltech` untouched. Rung reversible.
- Reference `/home/rukozhop/hakios-ref` = Linux; `goodix.c` `x>=max_x?65535:x*65535/max_x`; `components/statusbar` not `status-bar`.

---

## 2026-11-30: Metal black+hang -> add sweetgpu=2, scope sweetmetal_procs; userland.yml

- Black+hang after `sweetmetal=1 metal_profile=1 sweetmetal_procs=* ...`: excerpts empty `gpu_grep`, no GPU fault, `SWEET FPS 0 swaps GPU0 fence0`, SpringBoard restarts; SMP not crash; only `CRASH assetsd`. NOT proven. Likely `sweetmetal_procs=*` + **no `sweetgpu=2`**. `docs/agent-progress/2026-11-30-metal-blackscreen-and-userland.yml.md`.
- Try `tools/sweet-gpu-image.sh K T "sweetmetal=1 metal_profile=1 sweetmetal_procs=backboardd,SpringBoard sweetmetal_fddebug=sysmem gpu_ts=1"` (`sweetgpu=2` auto; `--gpupool`; `SHIM_GPUPROBE/GPUBOOT`). Diag `sweetmetal_procs=metaltest`+`metaltest`+`sweetgpu_reboot=300`. not verified-working.
- `userland.yml` GL baseline `gpu-userland`, not Metal; use `metal.yml`. `SWEEP_REPORT`: missing `tools/sweet-gpu-userland.py`, topaz license.

---

## 2026-11-29 update (gpu-k6a): Adreno 618 userland + 0175 touch

- GPU Metal: `tools/metal-build.sh all`, install `$METAL_WORK/pay/`, **rebuild `ios16-root.simg`**, `tools/metal-flash-test.sh` (confirm flash!), payload `sweetgpu=2 sweetmetal=1 metal_profile=1` (+`sweetmetal_procs`,`sweetmetal_fddebug=sysmem`,`gpu_ts=1`,`sweetgpu_reboot=N`). macOS-only. Findings `2026-11-29-gpu-k6a-adreno618-and-0175-touch.md`.
- `0175` `check-patch.py` ok + replay 0001-0174; NOT CI/HW. `sweet_rpmh` 0154/0155/0174 shared `rh_send`; `sweet_rpmh_bcm_vote` `ldoc11` untouched.
- **Touch edge phantoms:** 0175 no longer clamps; rejects out-of-range + valid raw scale; 0071 `fEdge`. Confirm on device `SWEET HID`/`event reject`; k6a pixel-vs-raw + `SWEET_TOUCH_EDGE_PX`. Not verified-working.

---

# Next: undo the 0187x regression, then chase the 16 ms "seen" latency

0187x (TEST_LOG): 828x1792 removed the rdar bar but the general scaled copy costs 29.9 ms a present (750: 4.6 ms): glitchy, less smooth.
Lines unchanged by the CA prefs on the root. 0171 says GPU queue 15 us, exec 0.4 ms, but **seen 16.2 ms** after the GPU ended.

1. Back to smooth: boot 0185b set at 750 (`SWEET_SCALE=2`) on kernel-0174 with `gpu_ts=1` only (no backlight/ddr/CPUMAX), confirm present ~4.6 ms
   and read the 0171 seen latency without the slow copy. Rung: reversible.
2. Find who detects GPU completion late (done_seen loop / IRQ / poll period in `SweetAdreno.cpp`, `RedwoodGPU.cpp`, metal 0017 async poll):
   spec, opus-impl fix behind a flag, reviewer, CI, boot A/B. This is the smoothness lever.
3. rdar later, only with a cheap copy (fast path for 806->1080 or no scaling); never ship the general copy again.
4. Optional: restore `com.apple.backboardd.plist` original (scratchpad copy) on the next root flash — prefs did nothing for the lines.
Batch 2 (Dana ports: haptics, speaker, glyph rows, wallpaper XR format) only after 1-2. Measure cost before batching a display change.

## Wallpaper/Gallery XR formats (research 2026-12-01; NOT device-tested)

- Reference answer: hakios-ref refuses 550-555 in the Metal driver, substitutes 'w30r'/'b3a8'->BGRA in the kernel, and above all writes `/product artwork-display-gamut = "sRGB"` so MobileGestalt's `HasExtendedColorDisplay` (the XR gate) is false; the wallpaper itself is a CA CollectionsPoster, not Metal. It never sets `CAEnableDeepFramebuffer`.
- Here the ADT keeps D22AP's **P3**, so CA/UIKit believe in extended range while every surface is 8-bit BGRA (0087): AegirPoster asks for an XR CAMetalLayer format and dies with `CAMetalLayerInvalid` (0186r). Candidate root cause.
- New lever, default off: `SWEET_GAMUT=srgb` (`tools/mkadt.py --gamut-srgb`) writes gamut `sRGB`. A/B rung (reversible RAM boot): `SWEET_GAMUT=srgb SWEET_SCALE=2 SWEETFB_HZ=60 tools/sweet-gpu-image.sh <kernel> <tag> "0185b args + sweetnull=AegirPoster"`. Expect: no `unsupported extended range format`, no XR surface formats, poster/wallpaper without the crash loop. If unchanged: per-process CA prefs (now in `sweet-root-tweaks.py`) in `com.apple.CoreAnimation`; the driver-side XR fallback is now implemented as **metal 0025** (550-555 served as BGRA8) with the kernel `'w40a'` addition in 0087. The reference refuses 550-555 on purpose, so 0025 is our workaround, not their answer; `--gamut-srgb` stays the primary lever.
