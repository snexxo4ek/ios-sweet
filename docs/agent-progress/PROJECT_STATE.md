# Project state — 2026-11-20 (records through `0e06cf4`)

**Revision:** branch `gpu`, pushed to `origin` (`limonetexd/ios-sweet-gpu`) for CI builds; `origin/gpu` may trail local HEAD. Agent files (`CLAUDE.md`, `.claude/`, this directory) are tracked.

**Phase:** 0, 1, 1b done. Metal is the primary path (user, 2026-11-08). Metal draws the UI on the phone with `metal_profile=1` and patches 0003-0007 (0160vA: UI renders recognisably); on-device self-test 15 of 19 pass (0160vA). Details and work list: `METAL_FINDINGS.md`. `fix-in-place` still governs GL, which stays the default. No kernel or device changes.

## What works, at what evidence level

Nothing is `verified-working`. Full table: `FEATURE_MATRIX.md`.

- `partially-working` (real device, `NOTES.md` only): boot to SpringBoard, UFS/HFSX root, CPU-copy display, touch, CoreAnimation on the A618 via Mesa GL, 512 MiB GPU VA.
- `partially-working` (real device, two boots, `TEST_LOG` 0160s2, 0160w1): GL home screen (SpringBoard, lock screen, Control Centre, Settings, touch; laggy); second boot about 2 min.
- `partially-working` (real device, one boot, 0160vA): Metal UI renders recognisably (Settings, home, App Library, Control Centre). Faults: respring on app exit, blur dotted pattern, missing glyphs, low frame rate. Self-test 15 of 19 (0160vA).
- `experimental`: Wi-Fi (rungs 1–2 passed; rung 3 result unrecorded), battery.
- `not-working`: sustained 60 fps (best no-idle run 36 swaps/s; swipe runs are bursts with no per-frame data), 120 Hz, automated screenshots, blur-dismiss stability.
- Host: `check-patch.py` 151/151 (2026-11-21); `validate-repo.py` fails on known numbering.

## Environment gaps

- `logs/` recovered 2026-11-08 (gitignored); `reports/` absent. Metal work tree, IPSW and shaders are outside the repository.
- Present: `aarch64-linux-gnu-gcc`, `mkbootimg` (in `~/Developer/ios-sweet-work/bin`, put it on `PATH`), `ipsw` (`/usr/local/bin`). Missing: `qemu-system-aarch64`, `img2simg`. Kernel patch tree: `~/Developer/ios-sweet-work/cxnu` (not `~/cxnu`; `tools/xnu-tree.sh` defaults to `~/cxnu`, see the warning below).

## Top three next tasks

Re-planned 2026-11-11 (full list: `METAL_FINDINGS.md` section 10; routing: `SUBAGENTS.md`).

1. GPU fault then compositor crash (0160d9, `METAL_FINDINGS.md` 10 item 1b). Respring on app exit is `partially-working` with patches 0008+0009 (one boot, attribution unknown).
2. (withdrawn) Blue tint of whites: camera artefact, not on the screen (user, 2026-11-11).
3. Visual faults: patch 0010 (scissor rectangle) is on the phone, `partially-working` (0161sA/0161sB, one boot each, 2026-11-12): green fault and app-close fault gone with it, back without it; self-test 16 of 20. Left: status-bar battery icon, dotted blur, Control Centre glyphs, widgets.
4. Frame rate (user priority 1), 2026-11-14: RAM boots only. 750x1624 boots drew only a strip at the top of the screen (user photos): their numbers are invalid. Valid: 1125x2436 + sysmem + 60 Hz (0168s60), 26.1 ms a frame, best second 29, 0 faults. 60 not reached. 1125x2436 is capped at 30 (26 ms a frame). The 60 Hz fault is a GMEM over-fetch, avoided by `sweetmetal_fddebug=sysmem`. Since then: 0162 booted (0169pf, 0169sf; `sweet_surfclear_ms=0` -1.66 ms, one boot); 0163 fixes the 750x1624 strip (`144ba95`); Metal 0016 (commit before the GPU wait) closed as neutral; xnu 0164 `gpu_slack=1` (default off) lets GMEM run at native with 0 faults: GPU 21.95 -> 18.87 ms a submission, 21.4 swaps/s (0165b, one boot). Only 32 % of batches are tiled. 2026-11-19/20: forced GMEM loses (0170g); metal 0017 async completion (`sweetmetal_async=1`, default off) 27.4 swaps/s, best 51 (0171a, picture not user-confirmed); xnu 0165 `gpu_ts=1`: ~21 ms GPU execution a frame, GPU busy 37-63 % (0171t). 2026-11-21: 750x1624 with async completion is the first config the user calls smooth (0174s, best second 61; pixelated, rdar bar, some freezes); AMP (0166) and DontCare (0020) neutral. Upstream: `UPSTREAM_SURVEY-2026-11-19.md`, `SMOOTH_PORTS-2026-11-21.md`. Detail: `TEST_LOG.md` (last sections); next: `NEXT_PROMPT.md`.

Video (decoder, YUV compositing) needs its own audit and is `not-tested`.

## Handoff

- Current phase and next step: `NEXT_PROMPT.md` (2026-11-22: metaltest 24/24 closed, cold + warm + stress on `5cf3dec`, 0181s + 0182c; next phase to pick with the user).
- **Risk (still true):** donor license unresolved (`ios-topaz` none detected, `hackios` NOASSERTION; `hakios-metal/` is MIT). `tools/xnu-tree.sh:44-45` runs `git reset --hard` and `clean -fdx` in its `XNU_TREE` target (default `~/cxnu`), so never point it at this repository.

**Update 2026-11-29 (gpu-k6a):** GPU userland + touch. Findings `docs/agent-progress/2026-11-29-gpu-k6a-adreno618-and-0175-touch.md`. Metal `tools/metal-build.sh`->`pay/`, `tools/metal-flash-test.sh`, rebuild `ios16-root.simg`; `sweetgpu=2`+`sweetmetal=1 metal_profile=1`. Patch `0175-sweet-k6a-touch-power` `check-patch.py` ok + reconstructed replay 0001-0174; NOT CI/HW. Touch edge phantoms root-cause inference + fix (reject not clamp); NOT device-verified. **Branch `gpu-k6a`; hardware sweet_k6a ldoc7 vs README/PROJECT_STATE sweet L11C; no kernel source/`gh` in checkout.**

**2026-11-30:** Metal black+hang on gpu-k6a `sweetmetal_procs=*` no `sweetgpu=2`; excerpts empty gpu_grep/no GPU fault; minimal `sweetgpu=2 sweetmetal=1 metal_profile=1 sweetmetal_procs=backboardd,SpringBoard sweetmetal_fddebug=sysmem gpu_ts=1` + sweet-gpu-image.sh; NOT proven. `userland.yml`=GL baseline not Metal; missing sweet-gpu-userland.py. `docs/agent-progress/2026-11-30-metal-blackscreen-and-userland.yml.md`.

**2026-11-30d:** `SWEET GPU cx/gx gdsc 0x222001 GPU not powered shim without SHIM_GPUBOOT?`: `SWEET GPU` from XNU `sweet_gpu.c` 0082, `(cx>>31)&&(gx>>31)`; 0x222001 SW_COLLAPSE=1 PWR_ON=0; k6a `sweet_k6a.dts` GPUCC 0x5090000(0x9000) GX 0x100c CX 0x106c GPU 0x5000000 GMU 0x506a000 SMMU 0x5040000 gpucc-sdmmagpie chipid 0x6010800 match shim+xnu; **root shim/build.sh `gpuprobe.c`/`plog`/`gpufw.S` `#ifdef SHIM_GPUPROBE` + SHIM_GPUBOOT->gpuprobe_run; `sweet-gpu-image.sh` `||true` swallow+cp stale shim-boot + `gpufw.S` `.incbin` Qualcomm `research/gpu-sweet/fw` missing; SHIM_GPUBOOT needs SHIM_GPUPROBE + `sweetgpu=2 --gpupool`.** Fixed shim/build.sh + sweet-gpu-image.sh. `CRASH driverkitd sig9` not proven/GPU. NOT CI/HW. NOT 0175.

**2026-11-30e:** shim `error: 1 absolute relocations in C objects` = `R_AARCH64_ABS64 gmu_fw-0x506d000` `.rodata.cst8` from `gpuprobe.c gmu_boot` `__builtin_memcpy(gmu_fw+o,4)`+`wr32(GMU_REG(GMU_ITCM)+o)` reassoc; replaced with `copy_in(GMU_REG(GMU_ITCM),gmu_fw,fwlen)`; readelf ABS64=0 (C objs); no reloc pass; NOT full build/HW.

**2026-12-01 (gpu-k6a) touch edge full-range:** user re-checked `SWEET TOUCH`/`SWEET HID` on `logs/boot_latest.txt`. Confirmed `SweetHIDTouch` panel clamp `x>1079/y>2399` (patch **0058**, not 0071) + `fOffX/fOffY` pad + fScale/828 crop => edges can't reach `0/fLogicalW-1/fLogicalH-1`. Targeted fix: **0071** removes panel clamp; **0175** adds SweetHID hunk (ordered after 0129/0138/0172) clamp in logical space + snap panel edge to full `0..fLogicalW-1/0..fLogicalH-1` + recompute `moved`. `tools/check-patch.py` 158/158 + ordered `git apply` replay OK. NOT CI/HW/device. Actual boot scaled `SWEET_SCALE=2` 750x1624 fOffX=0; user premise 1125x2436 fOffX22/fOffY18 = unscaled. `touch_focaltech` `px>1079||py>2399->EIO` untouched (not k6a). `probe 0x38 err=6`=focaltech(0x38) not on k6a. **`logs/boot_latest.txt`: 0175 IS active** (`voting L7C`,`ldoc7`,`L7C ACTIVE`,no `ldoc11`,no `event reject`,GT9896 `probe 0x5d err=0`); `L11C/ldoc11`/no-`SWEET HID` case = `logs/boot_metaltest_0175.txt`. Detail `NOTES.md` 2026-12-01.

**2026-12-01 (gpu-k6a) wallpaper XR formats:** reference does not emulate 550-555 (driver refusal `air_metal.c:2184`, kernel 'w30r'/'b3a8'->BGRA in `MiniIOSurface.cpp`, drawable refusal `drawable.m:383-410`) and keeps CA off XR by writing `/product artwork-display-gamut = "sRGB"` (`arch/arm64/boot/src/devicetree.c:96-113`); its wallpaper is a CA CollectionsPoster, not Metal; no `CAEnableDeepFramebuffer` in it. Our ADT keeps D22AP's P3 while every surface is 8-bit BGRA (0087) -> `CAMetalLayerInvalid` (0186r). Added `tools/mkadt.py --gamut-srgb` / `SWEET_GAMUT=srgb` (default off) as the one-change A/B; per-process CA prefs and a driver-side XR fallback are the fallbacks. Not built/flashed/device-tested.

**2026-12-01 (gpu-k6b) XR fallback implemented:** `userland/metal/0025-wide-color-xr-fallback.patch` serves 94 and 550-555 as `PIPE_FORMAT_B8G8R8A8_UNORM/_SRGB` in `air_metal.c` (Metal-visible format unchanged, so texture and pipeline still agree), makes `rwd_format_of_metal` return `'BGRA'`/4 with a one-time log, and adds the MTLDevice answers UIKit apps ask (rotation, linear alignment, counter sampling, binary archives, dynamic libraries, rate maps, shared textures, events=nil, default sample positions, tile pipelines). `xnu/patches/0087` extended with `'w40a'` (552) — kernel rebuild needed for 552. `tools/sweet-root-tweaks.py` writes `com.apple.CoreAnimation` `DeepFramebuffer=NO`, `WideColor=NO`. **115 (RGBA16Float) deliberately not substituted**: it is already served as `'RGhA'`/RGBA16Float and a 115→80 blanket mapping would mis-stride both imports and `replaceRegion:`. Full 0001-0025 replay + `git apply --check` + `py_compile` pass; no CI, no build, no device. A/B order: sRGB gamut, then root CA prefs, then 0025+0087.
