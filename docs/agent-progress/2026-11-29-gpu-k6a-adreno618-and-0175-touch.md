# Findings 2026-11-29 — Adreno 618 GPU userland + 0175 touch patch + edge phantoms

Branch `gpu-k6a`. Read `CLAUDE.md`, `docs/agent-progress/{PROJECT_STATE,NEXT_PROMPT}.md`, updated `README.md`, `SWEEP_REPORT.md`, `userland/`, `docs/`. Evidence labels per CLAUDE. No hardware run in this session; nothing flashed.

## A. GPU driver (Adreno 618 / A618): what `userland/` + `tools/` actually provide

There are TWO userland paths in `userland/`; don't mix them:

1. **Metal (the current priority path; README "Metal driver", `docs/agent-progress/METAL_FINDINGS.md`, `DECISIONS.md`).**
   - Driver: `RedwoodMetal.bundle` plug-in (`redwoodmetal.m`/`redwooddrawable.m` donor, **not** in this repo) + **`libredwoodair.dylib`** Mesa **freedreno + ir3 for A618**. Mesa **25.0.7** pinned (`tools/metal-build.sh` `MESA`/`MESA_SHA`), donor `oosexgang/hackios-xnu-userland@a79ff0772a3454fd1ef127e181e5b3bce6c9ce18` (MIT). Our changes are ONLY `userland/metal/*.patch` (0001–0024), applied in name order; `RESEARCH_LEDGER.md` records source/commit/license. `sweetmetal=1 metal_profile=1`.
   - `userland/metaltest/` = headless self-test `metaltest.m` + `shaders.metal`; installed at `/redwood/bin/metaltest`, `/redwood/share/metaltest/default.metallib`; "15/19" upstream, "16/20" with 0010, "24/24 metaltest" `NEXT_PROMPT`, **not `verified-working`**.
2. **OpenGL ES (older baseline; `fix-in-place`, GL default).** `userland/build-gpu.sh DONOR_DIR OUT_DIR`: pinned `topaz/` (`MakrSas/ios-topaz`, note **license unresolved** `SWEEP_REPORT`) + `hackios/` (`oosexgang/hackios-xnu-kernel`), **Mesa freedreno + softpipe as `libOSMesa.8.dylib`**, `libtopaz-gl.dylib`, `libtopaz-inject.dylib`, `backboardd` wrapper (`bbd_wrap.c`), `gl_test`; installed under **`/topaz/lib`**; `eagl-sweet.py` transforms `eagl.c`.
   - **`userland/build-gpu.sh` references `tools/sweet-gpu-userland.py`, which is NOT in this checkout** (no installer script); comment says installed under `/topaz/lib`. Metal path is complete.

### Build & install — exact commands (host must be **macOS + Xcode/iPhoneOS SDK + Homebrew bison + gpatch**; NOT buildable in this Linux checkout)

```sh
# Metal: build everything (host air2nir/ir3_compiler, iOS libredwoodair, driver, test, payload)
tools/metal-build.sh all            # stages: host|ios|driver|test|payload; METAL_WORK=...
#   -> $METAL_WORK/pay/:
#      redwood/lib/libredwoodair.dylib
#      System/Library/Extensions/RedwoodMetal.bundle/{RedwoodMetal,Info.plist}
#      redwood/bin/metaltest
#      redwood/share/metaltest/default.metallib   (if `metal`/`metallib` toolchain present)
# ad-hoc `codesign -f -s -` applied; PREFIX=/redwood
```

`userland/metal/*.patch` are **not** applied by hand — `tools/metal-build.sh` applies them to the donor. `userland/build-gpu.sh` (GL) builds `.dylib`s + `backboardd` ad-hoc signed; install into `/topaz/lib`.

### Install into iOS root + rebuild `ios16-root.simg`

**Yes, a `userdata` rebuild is required for the GPU driver; it "lives in the root" (METAL_FINDINGS).** The driver is NOT delivered via kernel/ADT/`payload.bin`. Flow:

```sh
# simplest provided tool (macOS; needs explicit user confirmation for flashing userdata!):
tools/metal-flash-test.sh ROOT.raw BOOT.img TAG [WAIT]
#   copies $METAL_WORK/pay/ into the HFS+ root, rebuilds TAG.simg with tools/raw2simg.py
#   (NOT DONT_CARE-zero; FILL — SWEEP_REPORT TEST_LOG 0160m1..3 tool bug),
#   `fastboot getvar product`==sweet check, `fastboot -S 512M flash userdata`, boots, pulls log, returns to fastboot.
#   CLAUDE standing approval ONLY for flashing a test root built from work1.raw via this script; original .simg rollback required.
```

Manual equivalent: mount HFS+ root (`sudo mount -t hfsplus -o loop,force`, `fsck.hfsplus -fy` first; `tools/mkiosroot.sh OS.dmg SystemOS.dmg AppOS.dmg ios16-root.img 16G`, `sweet-root-tweaks.py`, then `cp -a pay/. /`, `sync`, unmount, rebuild simg `img2simg ios16-root.img ios16-root.simg` **or** `tools/raw2simg.py`). `mkiosroot.sh`+`sweet-root-tweaks.py` is needed only when (re)creating a root from IPSW; to add GPU files you only need to inject `pay/` and rebuild simg. **Keep the original `ios16-root.simg` as rollback.** No Apple firmware/root/vendor blobs in git (CLAUDE).

### payload.bin / boot-args

`tools/mkpayload.py KERNEL ADT payload.bin --cmdline "..."`. Base cmdline (`README`, `tools/sweet-gpu-image.sh`): `debug=0xc serial=3 cpus=8 keepsyms=1 -enable_kprintf_spam -noprogress rd=ufsroot0 unentitled_ios_sim_launch=1 ignition_level=1 wdt_test=no_user_checkin ufsrw=1 rootrw=1 launchd_unsecure_cache=1 wdt=-1 sweetfb_noconsole=1 sweetfb_hz=30`. `tools/sweet-gpu-image.sh KERNEL_DIR TAG [extra]` adds `cpus=8 sweetgpu=2 sweetepoch=$EPOCH sweetfb_hz=$HZ(30)` + `sweetgpu_reboot=N`, builds ADT `tools/mkadt.py --highmem --gpupool [--scale2|--xr|--xr-x-art]`, shim `SHIM_GPUPROBE SHIM_GPUBOOT [SHIM_CPUMAX]`, verifies ramdisk. `fastboot boot shim-boot.img` (RAM only).

**New GPU boot-args (`--cmdline`, read by XNU `PE_parse_boot_argn` / donor; defaults noted; this patch series):**
- `sweetgpu=1` = Adreno handoff check (**`0082-sweet-gpu-handoff`**); **`sweetgpu=2`** = RedwoodGPU up before backboardd + GPU pool. Required for GPU.
- `sweetgpu_reboot=SECONDS` (>20) return-to-fastboot + full-boot log; **`sweetgpu_swipe=SECONDS`** synthetic touch; `sweetgpu_gestures=SECONDS`.
- `sweet_fbpool=1` (with `sweetgpu>=2`; **0094 opt-in**, 0088→0163...; `sweet_fbpool=0` off); `SWEET_SCALE=2/3/xr/xrx` ADT (`sweetgpu=2` + `--gpupool`); `sweetepoch=` (0156 RTC has no wall time; `SWEET_EPOCH`, also `sweetepoch`); `sweetfb_noconsole=1`, `sweetfb_hz=30|60`, `sweetfb_*` (0158 `sweetfb_scale_optin`, 0163 band-dst, 0167-0172 bilinear/page-flip/canvas, 0172 DSI backlight, `SWEET_SERIAL=0`).
- **Metal:** `sweetmetal=1` (**0160**; default off), **`metal_profile=1`** (donor, Apple2 family; profile 0 → MPS "Failed to get MPSDevice"/SpringBoard abort; DECISIONS), `sweetmetal_procs=` (comma list; `*`; default none; `sweetmetal_procs=metaltest` etc; NOTE 0160t1 crash when refused while advertised).
- **Perf/debug `sweetmetal_*` (patches 0011-0020 + xnu 0164/0165; defaults off unless noted):** `sweetmetal_fddebug=sysmem|gmem` (k6a: `sysmem` avoids 60 Hz GMEM over-fetch; proposed `FD_MESA_DEBUG`), `sweetmetal_async=1`, `sweetmetal_commitwait=1`, `sweetmetal_drawwait=1`, `sweetmetal_nolock=1`, `sweetmetal_noscissor=1`, `sweetmetal_depthrefuse=1`, `sweetmetal_f16vary=1`, `sweetmetal_fc_undef`, `sweetmetal_ubowhole`, `sweetmetal_passlog=1`, `sweetmetal_prof=1`, `sweetmetal_fc_undef`. **xnu `gpu_ts=1`** (0165), **`gpu_slack=1`** (0164, default off; xnu-0175... name is 0164). Current smooth known-good-ish (not `verified-working`): `NEXT_PROMPT` 0185b `SWEET_SCALE=2` 750x1624 `gpu_ts=1` etc; 0174s `sweetmetal_async=1`.
- Touch still separate: `sweettouch`, `sweettouchirq`, `sweettouchdelay`, `sweetkeys`, `sweetgpu=2`'s synthetic swipe; `sweetgpu` GPU flag does not replace `sweettouch`.

### README vs this branch notes
Updated `README.md` still describes base upstream + Metal; `SWEEP_REPORT.md` (2026-11-21) lists stale agent notes (check-patch count, cxnu path, handoff, etc). **`SWEEP_REPORT`/`PROJECT_STATE` say base sweet touch = PM6150L L11C `ldoc11`, but branch `gpu-k6a` hardware is sweet_k6a = PM6150L L7C `ldoc7` (this 0175 patch); README "Touch ... LDO11" is upstream sweet text.** `PROJECT_STATE` revision says branch `gpu`, this checkout is `gpu-k6a`. Metal donor licensing unresolved (`SWEEP_REPORT`), `userland/build-gpu.sh` → `tools/sweet-gpu-userland.py` missing, `tools/metal-build.sh` is macOS-only. CI `check-patch.py` count snapshot in `SWEEP_REPORT` outdated; this branch has 161 patches + `0175`.

## B. 0175 touch patch applies cleanly on 0001–0174?

`xnu/patches/0175-sweet-k6a-touch-power.patch` (this session edits; checked `tools/check-patch.py` → **ok**):
- Touches only `bsd/dev/sweet_touch.c` + `bsd/dev/sweet_rpmh.c`. Context `GOODIX_*`, `touch_checksum`, `touch_goodix_ack`, `touch_event_fail`-insert-point `touch_report`, `touch_goodix`, `touch_gpio`, `sweet_rpmh_vreg_enable`, `rh_send`.
- **No numbering collision with `0082-sweet-gpu-handoff.patch`** (different file; `sweetgpu`, `sweet_rpmh`, ... not `ldoc`; it doesn't rename `conflicting inherited L11C`; **does it call `sweet_rpmh_vreg_enable`?** no; **does it call `rh_send` for non-touch? `sweet_rpmh_bcm_vote`→`rh_send`!**)
- **Application (honest fidelity):** `tools/check-patch.py` passes. `git apply`/`patch` context match against `sweet_touch.c`/`sweet_rpmh.c` reconstructed by replaying 0001–0174 in order from `xnu/patches/` (no FAILED; offsets/fuzz in MY reconstruction only, `SWEEP_REPORT` says CI uses `git apply`; **can't run CI `git apply`/`xnu.yml` here: no `xnu-8796` source tree (`research/bt28`/`~/Developer/.../cxnu` absent) and no `gh` auth; NOT hardware-tested).** Recommend CI `gh workflow run xnu.yml` + `tools/check-patch.py xnu/patches/0175-*.patch`.
- **SEMANTIC overlaps to review on real tree / in CI (not textual conflicts):**
  - `sweet_touch.c` also patched by **0072**, **0082-gpu-handoff**, **0093**, **0097b**, **0147** (this branch: `fEdge`, `kIOHIDDigitizerEventFromEdgeTip`, move-rate 0093, gestures 0097b `sweetgpu_gestures`, WiFi 0147, GPU 0082). My hunks sit inside `touch_goodix`, after `touch_checksum`, after `GOODIX_POINT_LEN`, `touch_gpio` calls — no overlap with those lines.
  - `sweet_rpmh.c` also patched by 0063?, **0072**, **0082-gpu**, **0143**, **0147**, **0154**, **0155**, **0174**. `rh_send` shared. `sweet_rpmh_vreg_enable` at ~451 not 328; patch applies by context. **My `conflicting inherited L11C request`→`conflicting inherited L7C request` renames in `rh_send`, which `sweet_rpmh_bcm_vote` (0155/0174 WCN3990/modem) also calls** — LOG STRING only, no behaviour change, but on this GPU branch it's noisy; consider scoping message. `sweet_rpmh_bcm_vote`'s allowlist **`ldoc11` (3000..3400, WCN3990/modem) is NOT touched**; only `sweet_rpmh_vreg_enable`'s `strcmp(res,"ldoc11")`→`ldoc7`. `sweet_rpmh_write` uses `rh_send_cmds`, unaffected. k6a=ldoc7; sweet mainline touch L11C on `main`, not this branch.
  - `ldoc11` references left in `sweet_rpmh.c` (bcm allowlist, comments) intentionally.

## C. Touch now works, but top/bottom edges glitch + random touches

Proven log evidence baseline (`logs/boot.txt`, `NOTES.md`, `SWEEP_REPORT`...): k6a GT9896; original `px>1079||py>2399->EIO` + checksum + clamping in `SweetHIDTouch::touch`. NOTES: k6a `panel-max-x=0x21bf(8640) panel-max-y=0x4aff(19199)`. `SweetHIDTouch::touch` (0058 + **0071**) **clamps x→0..1079,y→0..2399**, normalizes IOFixed, and **0071 `SWEET_TOUCH_EDGE_PX=48` sets `kIOHIDDigitizerEventFromEdgeTip`** for contacts starting within 48 px of any edge (incl. top/bottom) → iPhone X top/bottom edge gestures. `0093` move-rate, `0097b` `sweetgpu_gestures` synthetic touches, `sweetgpu_swipe`. 

**Strongest inference (NOT proven on device; no raw event log in this session):** my original 0175 hunk **removed `px>1079||py>2399->EIO` AND clamped out-of-range to `GOODIX_*_MAX-1`**, i.e. **converted invalid/garbage frames into phantom contacts at screen edges (0/1079/2399, top/bottom)**; combined with 0071 `fEdge`, edge touches → random touches + top/bottom glitch; and **my linear `*1080/8640`,`*2400/19199` scaling assumes k6a raw sensor maps full-range to panel edges, which is NOT proven** (k6a `tpd-filter`, sensor margins, pixel-vs-raw output; sweet outputs pixels). The original sweet-touch **rejected** out-of-range instead of clamping.

**Change applied to 0175 (smallest safe fix, honest caveat):** reject `px > GOODIX_SENSOR_MAX_X-1 || py > GOODIX_SENSOR_MAX_Y-1` (ack + `touch_event_fail("range",...)` + EIO, NOT clamp); scale only VALID raw sensor coords `*1080/8640`,`*2400/19199`; pixel-range passthrough; keep pen(id-nibble 1/3)/id≥10/dup + checksum + `touch_event_fail`. `tools/check-patch.py` ok; re-verified applies. **Not device-verified.**

**To find exact k6a coordinate semantic & confirm edge fix:** rebuild CI + `fastboot boot`, tap corners/edges/center, read `SWEET TOUCH: event reject=...` + **`SWEET HID: touch N down at X,Y`** + `SWEET TOUCH: probe raw`; compare raw px/py vs output; `SWEET TOUCH: report err=5`. If k6a outputs **pixel** coords not raw sensor, drop scaling (passthrough) — my passthrough+reject still drops >max; if `SWEET_HID` edge gestures are the issue, adjust `SWEET_TOUCH_EDGE_PX`/`fEdge` in `SweetHID.cpp` 0071 or filter noisy edge contacts. Nothing about RPMh/I2C/pins (Q1-Q4 previously verified) needs to change. **Confirm edge fix on device before claiming.**
