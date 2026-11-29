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
