# 2026-12-05: touch drag rate (0178) and wland 0015 (firmware-progress watchdog)

**Evidence.** Source + log analysis; host replay and `tools/check-patch.py`; **NOT CI, NOT
device-tested**. Nothing here proves the Wi-Fi radio comes up or that the drag is smooth; it
removes two mechanisms that would keep both from working even if the rest were right.

## 1. Touch: what `logs/boot_after_4mb.txt` says, and what it does not

- The GUI in that boot runs at **60 Hz**, not 120: `SWEET FB: vsync 60 Hz ... (sweetfb_vhz,
  sweetfb_hz)`, `SWEET FB: modes published: 750x1624 at 60 Hz`, `IOMFBDisplayRefresh 60 Hz`.
  Boot-args carry `sweetfb_hz=30` and later `sweetfb_hz=120`, but 0151's vsync rate
  (`sweetfb_vhz`) and 0150's `sweetfb_rate` were not set, so they default to 60. The panel
  itself scans at 120 Hz; the published display rate is 60.
- The log has **818 `SWEET HID: touch N ... at` lines and every one is a down/up**, no move
  (the 20 other `SWEET HID` lines are registration, open and key events). That is not an
  omission in the capture: `SweetHIDTouch::touch()` (0058/0071) only logs when `was != down`,
  and 0175's reject diagnostics are rate-limited. So the log cannot show move delivery; only
  the code can.
- The same boot has **27 `SWEET FREEZE: no frame for N s`** lines (up to 28 s) and almost all
  `SWEET FPS` windows report `0 swaps`. Frame production stalls. 0178 does not touch that and
  must not be sold as fixing freezes.

## 2. Why a drag advanced in ~25-40 Hz steps (code reading)

`bsd/dev/sweet_touch.c` before 0178:

1. `touch_thread()` did `touch_wait(10)` unconditionally, so it slept 10 ms between polls even
   while a finger was down. Two I2C reads (touch record + ACK) and their wait states add to
   that, so the panel's report stream (up to 120 Hz, 8.3 ms) was sampled irregularly.
2. `touch_report()` (0093) forwarded a move only when
   `now - touch_move_last >= touch_move_gap`, with `touch_move_gap = 1/60 s` by default. A
   report that landed a hair inside 16.67 ms was dropped and the next one was taken, so the
   delivered sequence was every second or third panel frame: roughly 25-40 Hz. On a 60 Hz
   display that is visible as stepping while the inertial scroll after the finger lifts is
   smooth (SpringBoard's own animation).

There is no per-move `IOLog` to remove: per-move logging never existed. The spam hypothesis is
wrong; the delivery-rate hypothesis fits the code and the user's description.

## 3. `xnu/patches/0178-sweet-touch-drag-rate.patch`

- `touch_thread()`: `touch_wait(st.active ? 2 : 10)` - 2 ms while any contact is down, 10 ms
  when idle. Only the down path pays the extra polls; the thread blocks on
  `assert_wait_deadline`, it does not spin.
- Move gate: default `sweettouchhz` follows `sweetfb_vhz` (the display's vsync rate, 60 unless
  the boot asks for 120), so a drag sends one move per displayed frame and does not double
  HID work on a 60 Hz boot. `sweettouchhz=N` still overrides it; `sweettouchhz=0` still
  forwards every panel report. Values outside 30..240 fall back to 60.
- Tolerance: `gap = touch_move_gap - touch_move_gap/8`, and `touch_move_last` is stamped once
  per report that actually sent a move. A report landing up to 1/8 of a frame early is now
  forwarded instead of being skipped into the next frame.
- One init line prints the effective rate (`moves at most N Hz (sweettouchhz, default
  sweetfb_vhz)`, or the `sweettouchhz=0` case); the existing line says
  `poll=10ms idle/2ms down`.

Host checks: `tools/check-patch.py` ok; the full ordered replay 0001..0178 (0172 skipped as in
CI) applies cleanly in `~/cxnu` (160 patch commits). No build, no device.

## 4. Wi-Fi: what 0014 did and what it ran into (`logs/wland_4mb.log`)

0014 worked as designed:

- `pd-mapper: "tms/pdr_enabled" -> 1 domain(s)`, `tms/pddump_disabled -> 0` (44);
- QRTR service `0x47` up at 1286 ms, `kernel/elf_loader` answered immediately at 1287 ms;
- `tftp: read "wlanmdsp.mbn"` (rsize 3812144, 3723 blocks) with resends after blocks
  10/30/90/120 and `tftp: read done` at **41034 ms**;
- no `smp2p state 7 ERR-FATAL` at all, so the ERR-FATAL branch of the watchdog never fired.

What it ran into:

- `servreg: > REGISTER_LISTENER "msm/modem/wlan_pd"` went out at **20338 ms**, while the modem
  was still reading the 3.8 MB image. The reply was `state 0x7fffffff (uninit)`; 0013 then
  correctly did not restart the PD. No `STATE_UPDATED`, no `0x45`/`wlfw`.
- 0014's watchdog deadline was computed once at `net()` entry (30 s). `tftp_handle()` runs
  inside `link_poll()`, and a single `link_poll()` can serve the whole transfer, so `net()`
  never got an iteration in between to see progress. The deadline expired during the 41 s
  transfer, and **33 ms after `tftp: read done`** the log shows
  `0014: Wi-Fi radio not up within 30000 ms; deep sleep sleep(60)`.

So the battery protection did exactly what it was told; the deadline was simply measured from
the wrong place. It is not evidence that `wlan_pd` cannot start - it never got the chance to
report after the firmware was in.

## 5. `userspace/wifi/wland-4mb/0015-sweet-wlan-fw-progress-watchdog.patch`

- `tftp.c` exports `tftp_last_progress` (wall clock of the last **forward** ACK: a block past
  `last_acked`, so retransmissions after a client timeout do not count as progress),
  `tftp_wlan_active` (a `wlanmdsp.mbn` read is open) and `tftp_wlan_fw_done` (the final ACK
  arrived). `tftp.h` declares them. `<strings.h>` is added for `strcasecmp`.
- `servreg.c` gains `servreg_rearm()`: `step = 0`, `ask_at = now + 1 s`, so `servreg_poll()`
  sends `REGISTER_LISTENER` once more after the image is in; it does nothing if `wlfw_seen`
  or the notifier never answered, and it does not change 0013's `uninit` policy.
- `wland.c net()`: while a WLAN read is active its progress pushes `radio_deadline` to
  `last_progress + WLAND_RADIO_TIMEOUT_MS`. When `tftp_wlan_fw_done` first appears it calls
  `servreg_rearm()` and gives `wlan_pd` one more full timeout. The watchdog condition also
  skips the one iteration where `wlfw_pending()` is true, so a WLFW server that arrives in the
  same tick as the deadline is not killed before `wlfw_start()`.
- Battery semantics are unchanged: `ERR-FATAL`, `wlfw_start`/`radio_start` failure and a
  stalled transfer (no forward ACK for the timeout) still lead to `wland_quiesce = 1` and
  `for (;;) sleep(60)`. A retransmission loop is not progress.

Host checks: replay `f09fdb5` + 0001..0012 + 0013 + 0014 + 0015 applies cleanly (0015 alone
also `git apply --check`s on top of 0014); `tools/check-patch.py` ok; `tftp.c`, `servreg.c`,
`wland.c` pass `gcc -fsyntax-only -std=gnu99 -Iphone/wifi`. `.github/workflows/wifi.yml` copies
0015 next to 0013/0014 and `wifi-build.json` will list its sha256. NOT CI, NOT flashed.

## 6. What the next device run must show

For Wi-Fi (in `/var/local/wland.log`):

1. `pd-mapper "kernel/elf_loader" -> 1`; no `smp2p state 7`.
2. `tftp: read "wlanmdsp.mbn" ...` and `tftp: read done`; **no** `0014: Wi-Fi radio not up`
   before it.
3. `0015: wlanmdsp.mbn delivered; wlan_pd grace 30000 ms, servreg re-check`.
4. `servreg: > REGISTER_LISTENER` again, then either
   `servreg: < REGISTER_LISTENER ... state 0x1fffffff` / `STATE_UPDATED` / QRTR `0x45` /
   `wlfw:` / `flame wlan: the radio is up`, or a second clean `0014: ... sleep(60)` 30 s after
   delivery.

If `wlan_pd` is still `uninit` after the image is in, the remaining candidates are modem-side
(`modem_fsc`/fsc, `modemst1`, `modem_pr`, diag F3), not another servreg retry patch.

For touch: boot 0178 and check the two new init lines, then drag in Settings. A rough check is
that move events reach HID once per display frame (`sweettouchhz` default now follows
`sweetfb_vhz`); the `SWEET FREEZE` stalls, if they persist, are a separate problem.
