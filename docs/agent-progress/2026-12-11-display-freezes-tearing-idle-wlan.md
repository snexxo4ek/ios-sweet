# 2026-12-11 — freezes, tearing, idle auto-off and Wi-Fi sleep in `logs/boot_safari_ok.txt`

One boot, `logs/boot_safari_ok.txt` (2026-12-10, the Metal/safari run). Boot-args of
that boot: `sweetfb_hz=30 sweetgpu=2 sweetmetal=1 metal_profile=1 sweetmetal_async=1
sweet_fbpool=1 gpu_slack=1 sweetddr=1` — and **no `sweetfbflip`**. Everything below is
read from that file unless a host-side artifact is named.

Patches written (host-only: `check-patch.py` ok, `git apply --check` clean; **not built,
not booted**): `0181` (freeze probe ignores display off) and `0182` (idle auto-off +
`kern.sweet_wlan_sleep`). Doc-level change: `tools/sweet-gpu-image.sh` now passes
`sweetfbflip=1` and optional `SWEETIDLE`; `tools/sweet-root-tweaks.py` stops writing the
six guessed idle keys.

## 1. The "freezes" in this log are mostly not freezes

Counts in the file: 42 `SWEET FREEZE` lines, 13 `SWEET FB: display off` (line 76 is the
`start()` banner, not a transition), 12 real off/on power transitions, 24 `SWEET POWER`
lines (12 off + 12 on), 7741 `SWEET FPS` lines, 51 `SWEET KEYS`, **0 `SWEET FLIP`** (the
flag was off).

Two populations:

- **False, during display off.** After `SWEET POWER: display off` (1660, 2904, 3039, 5211,
  9780, 11444, 32674, 32959, 33141, 33656, 35289, 37698) backboardd stops swapping, so
  `SWEET FPS` reads `0 swaps in 1001 ms … 0 presents` for the whole interval and the
  freeze probe keeps counting. Three dumps (lines 9850, 10046, 10241 — "no frame for
  16/36/56 s", fence stuck at 51562) and seven `SWEET FREEZE: frames again` lines (7,
  183, 5475, 16, 122, 637, 82 s, lines 9778, 10903, 32650, 33034, 33603, 37619, 38050)
  are inside or end exactly at an off interval — 13 of the 42 `SWEET FREEZE` lines.
  **0181** fixes the counter: while `fPowerOff` the probe resets `quiet`/`inflight` and
  takes no dump.
- **Real: five stalls of 4–5 s with the panel on and the user touching**, lines 5226,
  5524, 6394, 7959, 9354, each "`no frame for 4-5 s, 2-26 touch reports since; GPU request
  in flight 0 ms`" with a fence that does not move (24217, 25082, 29977, 37955, 51549)
  and no display transition within a hundred lines. Around 5212 the same second reads
  `2 swaps in 1001 ms (1583 ms longest, 1 late), 0 presents` — CoreAnimation swaps, the
  present does not happen, while the GPU has nothing in flight. So the GPU and the Metal
  driver are not the cause; something on the present/CitySurfaces side (or a process that
  holds it) is. What the log also shows in that region: `exec lskdd` x6577 and zombies
  climbing to 431–582 — a process storm, which is the better suspect and is not a kernel
  bug this repository can patch blindly.

The remaining 18 `SWEET FREEZE: frames again after` lines are gaps of 1–29 s. A static
screen legitimately presents nothing (CoreAnimation only swaps on change), so a 1–5 s gap
with no touch means little; the 29 s one (line 7443) is inside the 34 s no-touch stretch
and the log cannot say whether the UI was frozen or still. Treat only dumps with touch
reports as stalls.

What 0181 does **not** claim: the five real stalls are still there and still reported.
The probe stays useful; it just stops counting the off interval.

## 2. Tearing: the same log shows why, and 0170 already fixes it

Every present in this boot costs 4.5–5.3 ms CPU (`SWEET FPS`: `54 presents (4525 us
average, 5433 us longest …)`), because without 0170 a present copies the whole
750x1624x4 = 4.9 MB frame into the buffer the panel is scanning out (0142). 56 swaps
produce 49 presents a second — frames are lost, and a copy into the scanned buffer tears.

The existing A/B (`TEST_LOG.md`, 0185a/0185b, 2026-11-28):

| image | flips | timeouts/underruns | `SWEET FREEZE` |
|---|---|---|---|
| 0185a (flip off) | 0 | – | 23 |
| 0185a2 (flip off) | 0 | – | **97** |
| 0185b (flip on) | 12966 | 0 / 0 | 0 |
| 0185b2 (flip on) | 13166 | 0 / 0 | 0 |

So `sweetfbflip=1` (0170) is the one-change fix for tearing, it never timed out or
underrun in 26k flips, and it is not the source of the freeze difference (AegirPoster
crash-looped in only one of each pair). 0170 needs no edit. `tools/sweet-gpu-image.sh` now
puts `sweetfbflip=1` in the default boot-args (`SWEETFBFLIP=0` to go back).

During display off the MDP/INTF keeps scanning, which is why the 0179 fade is visible with
`present()` returning early: the pending flip latches when the panel comes back.

## 3. Display-off energy: what 0176 already does, and what is left

`SWEET POWER: display off: cpu 8/10 -> 0/0, gpu 6 -> 2` (12 times): the two gold cores and
both silver cores go offline via PSCI, the GPU ceiling drops to 267/300 MHz (0176). All
display-off transitions are followed by an on with `cpu 8/10, gpu 6`.

Not done, and why:

- **DDR (0174 `sweetddr=1`, vote `0x3fff`).** Lowering it while the panel is off could
  save DRAM power, but any DMA still running (radio, background download) would slow down
  and `sweet_rpmh_bcm_vote()` rejects 0:0, so the floor would be a guess that this boot
  cannot test. Left alone.
- **Cores beyond PSCI CPU_OFF** need CPU_SUSPEND/cluster collapse, which the shim does
  not implement; not attempted.

## 4. Idle auto-off: SpringBoard never asks for the display off here

Evidence from this log:

- every one of the 11 off transitions after the side-button driver's first log (line 2897)
  follows a `SWEET KEYS: key=0 down=1` 4–13 lines earlier (offs at 2902, 3037, 5208, 9775,
  11442, 32672, 32955, 33137, 33652, 35286, 37692);
- the remaining one (line 1619) comes right after `IOK SpringBoard: open IOPMrootDomain`
  and before the key driver logs anything — a boot-time SpringBoard power request, not
  idle;
- the longest stretch with the panel on and **no touch at all** is 34 s (line 7431), and
  the panel stays on; `SWEET FPS` there shows normal swapping throughout;
- no `PreventUserIdleDisplaySleep`, `PowerAssertion`, `SBAutoLock`, lock-screen or
  idle-timer line exists anywhere in the log.

So `kSweetFBRequestPowerChange` works (the button path proves it); the missing piece is
that SpringBoard's auto-lock never fires. `tools/sweet-root-tweaks.py` used to write
`AutoLockTime`, `AutoLockType=0`, `SBIdleTimeBeforeDimming`, `SBIdleTimeBeforeAutoLock`,
`SBIdleTime`, `SBDimTime`, `ScreenAutoLockTime` into `com.apple.springboard` — all guessed
names, and `AutoLockType=0` may itself mean "never". Nothing proves this root's
SpringBoard reads them. The tweak now writes only `AutoLockTime=30` and says it is
unverified.

**0182** implements the timer where it can be observed: the 1 Hz statistics thread, after
`sweetidle=N` seconds with neither a presented frame nor a `sweet_hid_touches` change,
taps the power key through 0058 (`sweet_hid_key(0,1)`, 20 ms, `sweet_hid_key(0,0)`) — the
side button's own path — so backboardd blanks the panel and SpringBoard locks. The fade
(0179), the clock drop (0176) and the radio timer below all follow, which a kernel-only
black panel would not (CoreAnimation would keep swapping at 60 Hz behind it). Default 0 =
off. Known limit: a held-still finger sends no reports and counts as idle.

## 5. Wi-Fi: 150 s of display off, then `wland` may sleep the WCN3990

The radio is up in this boot: `net: the link (wcn3990) is up` (line 4620),
`flame wlan: the radio is up (02:50:49:58:45:4c)`, `ASSOCIATE_RESULT value 1`. `wland` is
the only process on `/dev/wlan`, so the kernel cannot run the WMI/PDEV suspend; it can
only say *when*.

0182 counts display-off seconds in the same tick (boot-arg `sweetwlansleep=N`, default
150, 0 = leave the radio alone) and at N calls `sweet_wlan_sleep_set(true)` in
`bsd/dev/sweet_power.c`, which sets `kern.sweet_wlan_sleep=1` (a `SYSCTL_INT(_kern,
OID_AUTO, …)`). Display on clears it in the same `kSweetFBRequestPowerChange` call that
restores the clocks, before the first frame. Without a reader this is a flag and two log
lines; nothing else changes.

The userspace half is `userspace/wifi/wland-4mb/0016-sweet-wlan-quiet-after-display-off.patch`
(the daemon is built by `wifi.yml` from the pinned donor `Yofuness/ios-sunfish@f09fdb5`
plus our patch stack). 0016 reads `kern.sweet_wlan_sleep` once a second and, while it is
1, polls the glink/IPCRTR rings every 20 ms instead of every 1 ms (`link.c`:
`delay_ms(wland_sleepy ? 20 : 1)`) and does no scans (`radio.c`: the 20 s periodic scan,
`scan_asked`, and `radio_rescan` all wait). Wi-Fi stays associated, RX latency becomes
20 ms (invisible with the screen off), and on display on the daemon rescans after 1 s.
It logs `0016: display off, quiet down (kern.sweet_wlan_sleep=1): poll every 20 ms, scans
paused` and the matching wake line; on a kernel without 0182 it says
`0016: no kern.sweet_wlan_sleep ... never quiet` once.

What 0016 deliberately does not do: put the WCN3990 firmware itself to sleep. That is a
WMI command (`PDEV_SUSPEND`/deep-sleep), and this donor has no PDEV_SUSPEND path at all
(grep finds only the `wow filters` field in `WCNSS_WMI_INIT`), so sending one would mean
guessing the ABI. The kernel flag is the hook for it once the command is implemented and
tested; today the saving is host-side (1 kHz poll loop -> 50 Hz, no scans).

## 6. Files

- `xnu/patches/0181-sweet-freeze-probe-display-off.patch` — `fPowerOff` branch in the
  freeze probe.
- `xnu/patches/0182-sweet-idle-display-off-and-wlan-sleep.patch` — `fIdleSeconds`,
  `fWlanSleepSeconds`, the idle tap, `sweet_wlan_sleep`/`sweet_wlan_sleep_set`.
- `userspace/wifi/wland-4mb/0016-sweet-wlan-quiet-after-display-off.patch` — the daemon
  half (46 added lines over the pinned stack; verified with `git apply` in a fresh donor
  checkout after the 12 pinned + 0013-0015 patches).
- `.github/workflows/wifi.yml` — copies 0016 into the patch stack and explains it.
- `tools/sweet-gpu-image.sh` — `sweetfbflip=1` by default, `SWEETFBFLIP=0`,
  `SWEETIDLE=N`.
- `tools/sweet-root-tweaks.py` — one unverified idle key instead of seven.

## 7. Build

CI `xnu` run 48712444488 @ `85afed5` (2026-12-11) is green: artifact `xnu-kernel`
sha256 `a7a0cb85f2a17d5c59324654ad113230ff0df3f71934e13a28aeaa4d1ce31854`, and
`strings` finds `sweetidle`, `kern.sweet_wlan_sleep`, `SWEET IDLE`, `SWEET POWER: wlan
%s`, `sweetbt=%d: starting`.

Image: `SWEETIDLE=30 tools/sweet-gpu-image.sh /tmp/opencode/k2 bt-flip-idle "sweetbt=1"`
→ `shim/out/shim-boot-bt-flip-idle.img`, sha256
`7a306581734bbd2fdea7760a5ebaf41479bdd925387a452cbd67e3361fd47bca`, `RAMDISK MATCH`,
boot-args end `sweetfbflip=1 sweetidle=30 sweetbt=1`. Booted: `logs/boot_log.txt`
(identical to `logs/boot_2026-12-11_idle.txt`) — **black screen, no Apple logo**, and it
is an image problem, not a kernel one: the GPU came up (`GPU ALIVE UNDER XNU`,
`Adreno 618 handed to RedwoodGPU`) but the log has 61 swaps in 279 `SWEET FPS` lines
(23541 in `boot_safari_ok.txt`), **0** `SWEET METAL: discovery properties published`,
**0** `Metal device allowed`, **0** `redwoodmetal[...]`. `sweet-gpu-image.sh` writes only
its own fixed boot-args plus `EXTRA`, so `"sweetbt=1"` silently dropped the working
boot's `sweetmetal=1 metal_profile=1 sweetmetal_procs=backboardd,SpringBoard ...`, and
`SWEET_SCALE` defaults to 3 (canvas 1125x2436) while the working boot had `SWEET_SCALE=2`
(750x1624). Without the Metal discovery properties + allowlist the framework does not
load RedwoodMetal; without `fScale` 0170 cannot flip at all (log: `flips=0`, `SWEET
FLIP: guard: INTF_1 line counter not enabled (0)`). Rebuilt with `SWEET_SCALE=2
SWEETFB_HZ=60 SWEETIDLE=30` and the `boot_safari_ok.txt` args + `sweetbt=1`:
`shim/out/shim-boot-bt-flip-idle2.img` sha256 `b9e32c3a…0fa11`, ADT canvas 750/1624.

Building it exposed a script bug: since `7dcbb87`,
`SHIM_CFLAGS_GPU="… $([ "${SWEET_CPUMAX:-0}" = 1 ] && echo -DSHIM_CPUMAX)"` is an
assignment whose exit status is the failed `[`, so `set -e` aborted the script before
`rm`/`build.sh` and `tools/sweet-gpu-image.sh` could not build anything. Fixed with an
`if` (commit 2026-12-11).

## Open

- The five 4–5 s stalls with `0 presents` and `GPU request in flight 0 ms` are not
  explained; the `exec lskdd` storm around them is the next thing to look at, not the GPU.
- Whether the power-key tap is accepted while SpringBoard is busy (the same lskdd storm
  could delay it); the log line `SWEET IDLE: no touch and no frame for N s: power key`
  will show the tap happened, and a following `SWEET FB: display off` without a
  `SWEET KEYS` line will show it worked.
- `AutoLockTime` is still unverified; if 0182 proves out, drop it.
