# Findings 2026-11-30b — shim-boot-metal-fix.img black screen; 0175 not active in THIS log

Branch `gpu-k6a`. Read `SWEEP_REPORT.md`, `userland/metal/*.patch`, `xnu/patches/0175-sweet-k6a-touch-power.patch`, `tools/sweet-gpu-image.sh`. Evidence labels per CLAUDE. **No hardware run; nothing flashed; root cause not proven.**

## Boot used
`shim-boot-metal-fix.img` (17 MB) + `sweetgpu=2 sweetmetal=1 metal_profile=1 sweetmetal_procs=backboardd,SpringBoard sweetmetal_fddebug=sysmem gpu_ts=1`. Kernel logs + GPU/touch init passed; screen faded to black with lag; `SWEET FB display off` (lock timeout; no picture). (User observations.)

## Q1. Did RedwoodMetal.bundle + /redwood/lib/libredwoodair.dylib load in backboardd & SpringBoard, or blocked by dyld/AMFI/Sandbox/not found on HFS+?

**Cannot confirm from these excerpts; no evidence in THIS log.** 
- `metalfix_grep.txt` SWEET kinds = `{SWEET FPS, SWEET THERM}` only. `metalfix_tail.txt` = `{SWEET FPS, SWEET RPMH, SWEET THERM, SWEET TOUCH}`. 
- **No `SWEET METAL`** (`0160` `SWEET METAL: discovery properties published (sweetmetal)`), no `SWEET GPU`, no `RedwoodMetal`, no `libredwoodair`, no `MTLRegisterDevices`/`initWithAcceleratorPort`, no `SWEET Sandbox`, no `SWEET AMFI`, no `dyld`, no `dyld: Library not loaded`, no `no suitable image found`, no `code signature`, no `CRASH backboardd`/`CRASH SpringBoard`. 
- **Not proven blocked by dyld/AMFI/Sandbox, and not proven loaded.** `SWEEP_REPORT`: `SWEET Sandbox permissive`/`SWEET AMFI platform binary policy` + permissive `Sandbox`; `SWEET AMFI user client ... trusted` (seen elsewhere, not here); `SWEET Sandbox ... denied` doesn't necessarily block Metal; `METAL_FINDINGS` `SWEEP_REPORT`: **`sweetmetal=1` advertised + refused device → backboardd sig11 (0160t1)**; need `metal_profile=1`; `sweetmetal_procs`. `metal-build.sh` ad-hoc `codesign`; install `pay/`→`/System/Library/Extensions/RedwoodMetal.bundle`, `/redwood/lib/libredwoodair.dylib`, rebuild `ios16-root.simg` (`raw2simg` FILL). **Can't verify HFS+ paths from excerpts.**
- **To prove Q1 on next boot:** read full log for `SWEET METAL`, `dyld`, `AMFI`, `Sandbox`, `CRASH`; run `sweetmetal_procs=metaltest` + `sweetnull=...` + `/redwood/bin/metaltest`; `ls /System/Library/Extensions/RedwoodMetal.bundle /redwood/lib` on phone/recovery; `sweetmetal_passlog=1`. 

## Q2. Why SWEET FPS 0 swaps / 0 presents — CRASH, or stuck on first frame without sweetmetal_async=1/sweet_fbpool=1/SWEET_SCALE=2?

**`SWEET FPS 0 swaps/0 presents, GPU 0 pending fence 0, 0 waited for GPU`, vsync 17ms, `9 surfaces`, `0 creates failed`, `SMP` sampler (not `CRASH`). NOT proven to be missing `sweetmetal_async`/`sweet_fbpool`/`SWEET_SCALE`.** 
- **No `CRASH backboardd`/`CRASH SpringBoard` in excerpts.** `SMP --- sample N` all-thread dumps ≠ `CRASH`. So "stuck / no frame produced" not "crash". (Earlier excerpt `CRASH assetsd sig6`, and `SpringBoard` re-exec, not in `metalfix_*`.) 
- `SWEET FPS` counts FB swaps; `0 swaps` = compositor isn't calling swap; `GPU 0 pending fence 0` = no GPU work in flight; but `SWEET FPS`≠Metal submission. **No GPU/Metal fault proves WHY.** 
- `SWEET FB display off` (lock timeout) because no first frame. 
- `sweetmetal_async=1` (0017 async; NOT minimal; default off; smooth-extra), `sweetmetal_commitwait`, `sweetmetal_drawwait`, `sweet_fbpool=1` (0094 opt-in with `sweetgpu>=2`; `--gpupool`), `SWEET_SCALE=2` (`--scale2` ADT 750x1624; `sweet-gpu-image.sh` `SWEET_SCALE`, known-smooth; **not cmdline**), `gpu_slack=1`, `sweet_surfclear_ms`. **No evidence they're the root; first make Q1 hold + get `SWEET METAL` + `metaltest`.** 

## Q3. logs/metalfix_grep.txt re patch 0175 (SWEET HID)?

**Nothing in `metalfix_grep.txt`.** `metalfix_grep.txt` SWEET kinds = `{SWEET FPS, SWEET THERM}`; no `SWEET HID`, no `SWEET TOUCH`, no `event reject`, no `SWEET GPU`, no `SWEET METAL`, no `SWEET RPMH`, no `CRASH`. (User's `metalfix_grep.txt` filter doesn't include those; honest.) 
**`metalfix_tail.txt` shows TOUCH but patch 0175 NOT active in THIS kernel!** 
```
SWEET RPMH: ldoc11 addr=0x41a00 slave=4 ...
SWEET RPMH: TCS0 ACTIVE 3200 mV mode=7 enable=1 ...
SWEET RPMH: TCS0 done=1 ... cmd-status=0x10101/0x10101/0x10101
SWEET RPMH: L11C ACTIVE vote complete ...           <-- NOT ldoc7 / NOT L7C (0175 not in kernel!)
SWEET TOUCH: probe ... addr=0x5d ... err=6 irq=0x409 seen=0x40000409 tx=2 rx=0
SWEET TOUCH: probe 0x5d err=6 pid=a5a5a5a5 ...     <-- NACK, no IC on 0x5d
SWEET TOUCH: probe 0x38 err=6/6 ...
SWEET TOUCH: no unique supported IC (goodix=0 fts=0 dead=0); stopping
```
**0175 (`sweet_rpmh_vreg_enable("ldoc7",3200)`, `strcmp(res,"ldoc7")`, `mv 3000..3300`, `L7C ACTIVE`, `ldoc7`, `event reject`, `px>1079||py>2399->EIO` reject + k6a scaling, no clamp; `check-patch.py` ok) NOT reflected.** No `SWEET HID` because no `touch_report`. **Re-apply 0175 (after 0001–0174, before `sweetgpu=2`... it's `0175`), rebuild kernel CI, confirm `SWEET RPMH ldoc7`/`L7C ACTIVE` + `probe 0x5d err=0 pid=...9896` + `SWEET HID: touch` + no `event reject`.** 

## Exact diagnosis + next step

**From THIS log: can't reach a working GPU desktop yet; two proven blockers + one unproven.** 
1. **Proven in THIS log:** patch **0175 not active in the running kernel** (`ldoc11`/`L11C`, touch `err=6`, no `SWEET HID`). → re-apply/rebuild. 
2. **Not proven from excerpts:** RedwoodMetal.bundle + `/redwood/lib/libredwoodair.dylib` loaded in backboardd+SpringBoard (no `SWEET METAL`, no dyld/AMFI/Sandbox evidence, no CRASH). → verify. 
3. **Not proven:** `sweetmetal_async`/`sweet_fbpool`/`SWEET_SCALE` needed; 0 swaps = no frame produced, no crash. → minimal first, extras after. 

**Ordered minimal next step:**
```sh
# 1. ensure kernel has 0175 (after 0001-0174) + gpu-k6a; CI xnu.yml; NOT userland.yml/metal.yml for kernel
# 2. ensure pay/ in root + rebuild ios16-root.simg (metal-build.sh macOS; metal.yml artifact redwood-metal; raw2simg FILL; rollback; confirm flash)
# 3. FIRST diagnostic image, not SpringBoard yet (separates Q1 vs Q2):
tools/sweet-gpu-image.sh KERNEL metaltest \
  "sweetmetal=1 metal_profile=1 sweetmetal_procs=metaltest sweetmetal_fddebug=sysmem gpu_ts=1 sweetmetal_passlog=1 sweetgpu_reboot=300 sweetnull=backboardd,SpringBoard,metaltest"
#    fastboot boot shim/out/shim-boot-metaltest.img ; run /redwood/bin/metaltest ; pull log
#    require: SWEET RPMH ldoc7 + L7C ACTIVE; probe 0x5d err=0 pid=9896; SWEET HID touch; SWEET METAL discovery;
#             RedwoodMetal.bundle + libredwoodair loaded; no dyld/AMFI/Sandbox block; no CP_HW_FAULT/SMMU; metaltest PASS; then SWEET FPS swaps>0
# 4. THEN SpringBoard minimal:
tools/sweet-gpu-image.sh KERNEL metal \
  "sweetmetal=1 metal_profile=1 sweetmetal_procs=backboardd,SpringBoard sweetmetal_fddebug=sysmem gpu_ts=1"
# 5. only if stable & needed, add known-smooth extras one at a time:
#    sweetmetal_async=1 ; sweet_fbpool=1 ; SWEET_SCALE=2 ; gpu_slack=1 ; sweetmetal_commitwait=1 ; sweetmetal_drawwait=1
```
`sweet-gpu-image.sh` adds `sweetgpu=2 --gpupool base SHIM_GPUPROBE/GPUBOOT`; `sweetmetal*` EXTRA; `sweetgpu_reboot=N`. 

## userland/metal/*.patch + SWEEP_REPORT cross-check
Applied by `tools/metal-build.sh` (name order) to donor; NOT `userland.yml`. `sweetmetal=1`+`metal_profile=1`; allowlist; fddebug; async/commitwait; scissor; f16vary; etc. `SWEEP_REPORT`: `userland.yml`=GL; **`tools/sweet-gpu-userland.py` missing**; **topaz license**; `raw2simg FILL`; known-good `gpu-known-good-2026-11-23`; `gpu_ts=1`; `SWEEP SCALE`. No `sweetmetal`/`sweetgpu` defaults contradictions beyond `sweetmetal_procs=*` caution. 

**Not verified-working; can't claim GPU desktop from excerpts.**
