# Findings 2026-11-30 — Metal black+hang on gpu-k6a + `userland.yml`

Branch `gpu-k6a`. Read `CLAUDE.md`, `docs/agent-progress/{PROJECT_STATE,NEXT_PROMPT}.md`, `SWEEP_REPORT.md`, `tools/sweet-gpu-image.sh`, `.github/workflows/userland.yml`(+`xnu.yml`,`metal.yml`). Evidence labels per CLAUDE. **No hardware run; nothing flashed; root cause not proven.**

## A. Boot used (user)
`sweetmetal=1 metal_profile=1 sweetmetal_procs=* sweetmetal_fddebug=sysmem gpu_ts=1`. Built+flashed RedwoodMetal.bundle + gpu-k6a kernel. Screen showed `SWEET GPU: backboardd hid 0..3`, `SweetFB: copying ...`, then black + hang >5 min. (These two lines + user's screen observations are NOT in `docs/`, NOT in `xnu/patches` strings I can find, NOT in the excerpts; can't verify.)

## B. What the provided logs actually show

**`logs/gpu_grep.txt` = 0 bytes (empty).** No `SWEET GPU` / `SWEET METAL` / `RedwoodMetal` / `fd6` / `CP_HW_FAULT` / `SMMU` / `RBBM` fault lines in `gpu_grep.txt`. 

**`logs/gpu_fail_tail.txt` (excerpt):** NO explicit GPU/Metal fault. Sequence:
- Kernel console + `SWEET SURF` creates/frees, `AppleM2ScalerCSCDriver` matching failed (harmless; no scaler), `SWEET FB`/`SWEET FPS`.
- `SWEET FPS ... N swaps ... M presents ... GPU 0 ms pending (fence 0); 0 waited for the GPU ... 0 creates failed`. After `SpringBoard`, **`0 swaps / 0 presents`** (screen collapse; black), `GPU 0 ms pending fence 0` → **GPU not submitting/finishing Metal work; `SWEET FPS` measures FB swaps, NOT Metal submissions.**
- `SpringBoard` restarts (`exec xpcproxy`, `SpringBoard[26]`, freed `SpringBoard` id 53...). Non-fatal `SpringBoard` logs: `trying to set state of nil layer`, `AppleM2ScalerCSCDriver`, `UICollectionViewFlowLayout ... item width...`, `AppleM2ScalerCSCDriver`. **No `CRASH SpringBoard` in excerpt.** `MTLAssetUpgraderD` execs.
- `SMP --- sample 7` sampler dumps for `backboardd` + `SpringBoard` (all threads; `SWEET SANDBOX`, no fault) — **`SMP`, not `CRASH`.**
- `SWEET FB: display off` / `display on` (power key via `SWEET KEYS key=0`), `SWEET HID key 0x30`; `SWEET KEYS key=2 key=0`, `key 0xea`. 
- Only `CRASH` in excerpt: **`CRASH assetsd sig 6`** (crash-looping `assetsd`, known; NOT GPU). `SWEET THERM` ~45 C. `EXC_RESOURCE` thread high-watermark for `suggestd`/`duetexpertd` (suppressed).

**So from THESE excerpts, nothing GPU-faulted explicitly; what hangs is the compositor producing no swaps + SpringBoard/backboardd re-exec + black screen.** Honest fidelity. `SWEET GPU ... hid`, `SweetFB: copying` not in repo sources to corroborate.

## C. Cross-check SWEEP_REPORT.md + tools/sweet-gpu-image.sh

`SWEEP_REPORT.md` (2026-11-21) relevant:
- `METAL_FINDINGS.md` **0160mp1**: `sweetmetal=1 metal_profile=1` draws UI (partially-working); faults; `sweetmetal_procs` default none.
- **0160t1**: `sweetmetal_procs=metaltest`, kernel still advertises plug-in → **backboardd sig11 ×28**; "compositor on GL, apps on Metal NOT working"; **`sweetmetal=1` then refuse device → crash.**
- `DECISIONS.md`: **Metal allow-list `sweetmetal_procs`, default none**; **`metal_profile=1`** (Apple2; profile0 → MPS "Failed to get MPSDevice" → SpringBoard abort 0160mh1; profile1 → draws 0160mp1; `SWEEP_REPORT`).
- `sweetmetal=1` **`0160`** publishes discovery; `sweetmetal_fddebug=sysmem` (k6a, avoid GMEM over-fetch); `gpu_ts=1` (xnu 0165); `sweetmetal_async`, `sweetmetal_commitwait`, `sweet_fbpool`, `SWEET_SCALE`, `gpu_slack`.
- `SWEEP_REPORT` conflicts/stales; `raw2simg` FILL; `sweetmetal_procs=*`,`sweetnull=...` in 0160t2 note; known-good tag `gpu-known-good-2026-11-23`; **smooth known config `sweetgpu=2 sweetmetal=1 metal_profile=1 sweetmetal_fddebug=sysmem ... sweetmetal_async=1 SWEET_SCALE=2 gpu_ts=1`** (`NEXT_PROMPT`/`PROJECT_STATE`, not `verified-working`). (SWEEP_REPORT itself doesn't add contradictory info for 0160t1.)

`tools/sweet-gpu-image.sh KERNEL_DIR TAG [extra]` (runs on **Linux**; needs `aarch64-linux-gnu-gcc`, `mkbootimg`, `python3`, `shim/build.sh`):
- `mkadt.py --highmem --gpupool` (`SWEET_SCALE=2→--scale2`, `xr`,`xrx`,`SWEET_WLAN`,`SWEET_AMP`), 
- **always injects `sweetgpu=2`**, `cpus=8`, `sweetepoch=$EPOCH`, `sweetfb_noconsole=1`, `sweetfb_hz=$HZ(30)`, base `rd=ufsroot0 ufsrw=1 rootrw=1 ...`, 
- shim `SHIM_GPUPROBE SHIM_GPUBOOT` (`SWEET_CPUMAX→SHIM_CPUMAX`), `payload-$T.bin`, `shim-boot-$T.img`, ramdisk `cmp`. 
- **does NOT inject `sweetmetal*`/`metal_profile`/`sweetgpu_reboot`.** `sweetmetal_*` are EXTRA; **`sweetgpu_reboot=N`** added via EXTRA; `sweet-boot-test.sh` REQUIRES `sweetgpu_reboot=[0-9]`. `sweet_fbpool=1` not injected; `SWEET_SCALE` not a cmdline (ADT).

## D. Likely cause of black + hang (inference, not proven from excerpts)

1. **`sweetmetal_procs=*` is too broad.** `sweetmetal=1` advertises RedwoodMetal while `*` grants EVERY process incl. backboardd/SpringBoard/apps; `METAL_FINDINGS` warns refused-while-advertised → backboardd sig11; `SWEEP_REPORT` says tests used explicit processes. Known-good uses `sweetmetal=1 metal_profile=1` (0160mp1) or explicit allowlist. → use **`sweetmetal_procs=backboardd,SpringBoard`** (or leave unset/`backboardd`). 
2. **Missing `sweetgpu=2`.** User passed only `sweetmetal=1`... `sweetgpu=2` is SEPARATE: `sweetmetal=1` (0160 discovery) does NOT start RedwoodGPU/Adreno + `--gpupool`; `sweetgpu=2` (`0083`,`0088`,`0164`,`sweet-gpu-image.sh`) does. `gpu_ts=1` (0165) needs GPU on. **Advertised Metal with no working GPU backend → black + no swaps + hang.** → **add `sweetgpu=2`.** 
3. `sweetmetal_fddebug=sysmem` is k6a-safe; `metal_profile=1` correct; `gpu_ts=1` adds timestamps (not root). `sweetmetal_async`/`sweetmetal_commitwait` not in known-good minimal; don't add for diagnosis. `sweet_fbpool=1`+`SWEET_SCALE=2` known-smooth-extra, not minimal. 

**Not proven** from excerpts (no GPU fault + empty `gpu_grep.txt`); SMP ≠ crash; `assetsd`/`SpringBoard` restarts may be downstream. 

## E. Exact boot-args / minimal fix (SpringBoard hardware Metal Adreno 618)

Use `tools/sweet-gpu-image.sh` (it adds `sweetgpu=2` + pool + base); append Metal as EXTRA:
```sh
# Linux OK for THIS step (kernel CI separate; RedwoodMetal built on macOS!)
tools/sweet-gpu-image.sh xnu/out-NNNN metal \
  "sweetmetal=1 metal_profile=1 sweetmetal_procs=backboardd,SpringBoard sweetmetal_fddebug=sysmem gpu_ts=1"
# produces shim/out/shim-boot-metal.img + payload-metal.bin ; fastboot boot shim/out/shim-boot-metal.img
```
Equivalent `--cmdline` (if not using the script; must include `sweetgpu=2` + `--gpupool` ADT + `SHIM_GPUPROBE/SHIM_GPUBOOT` shim):
```
debug=0xc serial=0 cpus=8 keepsyms=1 -enable_kprintf_spam -noprogress rd=ufsroot0 unentitled_ios_sim_launch=1 ignition_level=1 wdt_test=no_user_checkin ufsrw=1 rootrw=1 launchd_unsecure_cache=1 wdt=-1 sweetfb_noconsole=1 sweetfb_hz=30 \
sweetgpu=2 sweetepoch=UNIX \
sweetmetal=1 metal_profile=1 sweetmetal_procs=backboardd,SpringBoard sweetmetal_fddebug=sysmem gpu_ts=1
```
**Minimal fix vs user's run:** `sweetgpu=2` + `sweetmetal_procs=*`→`sweetmetal_procs=backboardd,SpringBoard`. Keep `sweetmetal=1 metal_profile=1 sweetmetal_fddebug=sysmem gpu_ts=1`. 
**Diagnostic first:** use `sweetmetal_procs=metaltest` + `sweetgpu=2` + `sweetgpu_reboot=300`, run `/redwood/bin/metaltest` (check `SWEET METAL`, fences, `SWEET GPU: ... RBBM/CP_HW_FAULT/SMMU`, self-test PASS/FAIL); only then SpringBoard procs. `sweetmetal_passlog=1`. 
**Known-smooth extra (not minimal, repo labels not verified-working):** `sweetmetal_async=1`, `sweet_fbpool=1`, `SWEET_SCALE=2`, `gpu_slack=1`, `sweetmetal_commitwait`/`sweetmetal_drawwait` per SPEC. **Do NOT claim 60fps.** 
**`sweetnull`** for logs `sweetnull=backboardd,SpringBoard,metaltest`. 
**`sweetgpu_reboot=N`** for auto-return to fastboot + `tools/sweet-boot-test.sh`. 

## F. `.github/workflows/userland.yml` — what it's for, what to do

`userland.yml`, name `userland`, `runs-on macos-15`, `workflow_dispatch` + `push branches main paths userland/** + .github/workflows/userland.yml`. It builds the **OLD OpenGL-ES baseline**, NOT Metal:
- clones pinned `MakrSas/ios-topaz@e4772911e116ab4ab6c4ac1f38e6106fefe8b483` + `oosexgang/hackios-xnu-kernel@a3384e031eb1e605cf37adaefc19991f04f6274b`,
- `brew install meson ninja bison`, 
- `bash userland/build-gpu.sh donor out` (Mesa freedreno+softpipe `libOSMesa.8.dylib`, `libtopaz-gl.dylib`, `libtopaz-inject.dylib`, `backboardd`, `gl_test`; ad-hoc signed; installed `/topaz/lib`), 
- upload `out` artifact **`gpu-userland`**.
**Purpose:** produce the **GL** userland artifact (`fix-in-place`, GL default; SWEEP_REPORT "no Wi-Fi/GPU... GL baseline"). **Not needed for Metal Adreno 618** (`sweetmetal=1` + `RedwoodMetal`+`libredwoodair`; your `metal.yml`). 
**`SWEEP_REPORT.md` + `CLAUDE.md`:** `userland/build-gpu.sh` references **`tools/sweet-gpu-userland.py`, NOT in checkout** — it's only a trailing comment (script doesn't call it), so artifact build isn't blocked, but **there is no installer** (manual `cp -a out/* /topaz/lib` + rebuild simg); **topaz donor license unresolved** (`ios-topaz` none; `hackios` NOASSERTION; `hakios-metal` MIT; `RESEARCH_LEDGER`; keep GPL out). 
**What to do:** **leave `userland.yml` as-is** for GL baseline; it's `not-tested` here. Two notes: (1) `on push userland/**` means **any `userland/metal/*` patch change also triggers a GL `userland` build** (it only applies `userland/metal` in `metal-build`, not `build-gpu.sh`, but the artifact rebuilds) — harmless noise; restrict `paths` to `userland/build-gpu.sh`,`userland/eagl-sweet.py`,`userland.yml` if unwanted. (2) For Adreno 618 Metal use `metal.yml`, not `userland.yml`. Not run; no conflict. (userland.yml also exists on base; not edited.)
