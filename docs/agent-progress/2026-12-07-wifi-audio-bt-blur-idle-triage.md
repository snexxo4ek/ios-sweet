# 2026-12-07 — Wi-Fi after d21c13c; audio + Bluetooth; real blur; idle-off

Evidence labels: observed / read / not proven. **No build/flash/device test by me.** `CLAUDE.md`, `PROJECT_STATE`, `NEXT_PROMPT`. `hakios-ref` = `/home/rukozhop/hakios-ref`, commit `62e09f850f1f713192228cb9031da256033ede93`. Nothing under `logs/`, firmware, root images, `Firmware/`, `redwood-metal/`, or user files committed.

## 0. Inputs + log status (important)

- User says image includes `d21c13c`. `git log`: `d21c13c` = PROJECT_STATE commit; actual tweaks commit = `88b3095`, which added only `tools/sweet-root-tweaks.py` idle/blur/rdar keys + `tools/restore-default-wallpaper.sh` + notes; `d21c13c` changed no Wi-Fi code. `git diff 88b3095~1 88b3095 -- tools/sweet-root-tweaks.py` reviewed.
- **`logs/boot_latest.txt`** exists but is old (no `wland`, no `flame wlan`, no scan lines; cannot diagnose this boot). Fresh observed logs here are **`logs/boot_log.txt`** + **`logs/wland.log`** + `logs/wland_4mb.log`. We cannot match them byte-for-byte to `d21c13c`.
- `tools/install-wifi-usbnet.sh` read: preflight + SHA256SUMS/`wifi-build.json`, `wland-4mb`, `wland`,`netsvc`, `org.ios-sweet.wland`, `org.ios-sweet.netsvc`, `/var/local/bin`, `/var/local/fw`, `bdwlan.b00`, `modem`, `rmtfs`, `wland.boot`, `.buffer`, `OUT_SIMG`, rollback; it does not touch `sweet-root-tweaks` idle/blur/rdar output except when building image. 
- `sweet-root-tweaks.py` launchd removes only `com.apple.CommCenter`, `com.apple.chronod`, `com.apple.analyticsd`, `com.apple.ReportCrash`, `AegirPoster`, `LockScreenPeopleWidget`. **No `wland`, `wifid`, `mDNSResponder`, `SpringBoard`, `backboardd`, `bluetoothd`, `mediaserverd`, `netsvc` removal.** `audio()` moves `VirtualAudio.plugin`, not Wi-Fi. `merge_pref` + `clear_pref_keys` touched `com.apple.springboard`, `com.apple.Accessibility`, `com.apple.UIKit`, `com.apple.CoreAnimation`, `GlobalPreferences`, `.GlobalPreferences`, not Wi-Fi.

## 1. Wi-Fi no scans

### Current observed `logs/wland.log` + `logs/boot_log.txt`
- `flame wlan: /dev/wlan ready`, **`flame wlan: the radio is up (...): en0 for wifid`**, `net: en0`, `IOServiceFirstMatch BSD Name en0 -> 1 found`, `skip attaching fsw to en0`, `wifid`. So **RF/core firmware handoff + en0 are up in one observed log; no-scan is not proven to be no-radio.** 
- `exec wland`, `exec wifid`, `org.ios-sweet.wland`, `org.ios-sweet.netsvc`; no Wi-Fi sandbox denial for Wi-Fi scan in current excerpt.
- Blocking exactly observed in **fresh `logs/wland.log`:** `smp2p: modem state 7 ERR-FATAL`, `modem state 6 ready handover`, `pd-mapper: tms/pdr_enabled -> 0 domain(s)`, `tms/pddump_disabled -> 0`, `servreg > REGISTER_LISTENER "msm/modem/wlan_pd"`, no `tms/pdr_enabled -> 1`, no `0x47`, no `0x45`, no `kernel/elf_loader`, no `tftp read wlanmdsp.mbn`, no `tftp read done`, no `0015: wlanmdsp.mbn delivered`, no `wlfw`, no `FW_HELLO`, no `STATE_UP`, no `bdwlan` reads, no scan lines, no joined. `radio: stats: state 0`. `rmtfs` reads `modem_fs1`,`modem_fs2`,`modem_fsg`, `alloc`; second session `scm hyp_assign e1001000+200000`, **not +0x400000**, while `wland-4mb` needs 4 MiB if patched.
- If `flame wlan: the radio is up` + en0 but scans are empty, then remaining checks are `wifid` scan request/response, channel list, regulatory `regdb`, `bdwlan`, SSID visibility, sandbox `SWEET Sandbox`, not metal/wallpaper. 

### Regression check vs patch 0015
- `wifi.yml` copies `0013`,`0014`,`0015`; **0013/0014 not broken**; `0013` unchanged; `0014` only extended. `0015` re-arms tftp/servreg on forward-ACK `wlanmdsp.mbn` progress + one grace + `wlfw_pending`; requires `0014` to get transfer delivered. 
- `0015` can't help current trace because `wlanmdsp.mbn` transfer never starts; **current blocker precedes `0015`.** Earlier verified `0015` on device with `logs/wland_4mb.log`, not current `logs/wland.log`. 
- What to verify (not claimed changed by d21c13c): image contains **`wand-4mb`/`wland-4mb` artifact `wland`,`netsvc`,`SHA256SUMS`,`wifi-build.json`, `rmtfs_buf_size 0x400000`**; `WIFI_SRC`; artifact hashes; `tools/install-wifi-usbnet.sh` run **without `--skip-rmtfs`**; rmtfs `modemst1`,`modemst2`,`fsg`,`fsc` source; destination `modem_fs1`,`modem_fs2`,`modem_fsg`,`modem_fsc`; `.buffer` + `wland.boot` removed; root `modem_fw`; `bdwlan.b00`; `sweetmetal_procs` irrelevant; **not `sweetmetal_procs=*`.** Capture `sweetscan`? No, that's kernel 0051; not Wi-Fi. 
- Minimal `wland.log` diff vs working `logs/wland_4mb.log`: `scm +400000`, `pdr_enabled`, `0x47`, `kernel/elf_loader`, `tftp read wlanmdsp.mbn`, `read done`, `wlan_pd`, `STATE_UP`, `0x45`, `wlfw`, `FW_HELLO`, `scan`. 

## 2. Audio + Bluetooth on `sweet_k6a`

### What `sweet_k6a.dts` + ios-sweet actually contain
- `dtb/sweet_k6a.dts`: `bt_wcn3990` `qca,wcn3990`, regulators `bt-vdd-io`,`bt-vdd-core`,`bt-vdd-pa`,`bt-vdd-xtal`, voltage/current levels; **no `bt_en`,`bt_reset`,BT wake pins, UART node named BT in this file**; `hsuart0=/soc/qcom,qup_uart@0x88c000`, `serial0=/soc/qcom,qup_uart@0xa88000`; `qcom,qup_uart@0x88c000`, reg `0x88c000`, `0x4000`, `msm-geni-serial-hs`, clocks `0x4a,0x67,0x68`, `qupv3_se3_4uart`, **pins GPIO38 CTS,39 RTS,40 TX,41 RX function `qup03`,** `0x25c`, `wrapper 0x168`, currently `status="disabled"`. Likely BT SE3 from `hsuart0`, **not proven from downstream DTS.** 
- `btfmslim_codec`, `slim@62e40000`, `wcn3990` `btfmslim_slave`, `btfmslim_ifd`, `BTFM`, `wcn-btfm`, `sound`, **Bluetooth audio separate from speaker audio; BT H4 UART transport separate from BTFM Slim/Soundwire speaker routing.**
- `sound` in downstream DTS: `qcom,sm6150-asoc-snd`, `mi2s`, `auxpcm`, `wcn-btfm`, `sm6150`, `asoc`, `PRIMARY_MI2S`, `Speaker`, `adsp`, `fastrpc`. No `wcd937x` in downstream; only `wcd934x_mclk`. **WCD937x not verified for sweet_k6a.** Our `audio()` disables `Library/Audio/Plug-Ins/HAL/VirtualAudio.plugin`, `StartRecorderServer=false`. Hakios-ref audio `VirtualAudio.plugin` expects `Speaker`,`Hawking`,`Actuator`,`Codec`, `/dev/hakios-audio`, `/dev/hakios-mic`, `/dev/hakios-haptic`, `/dev/hakios-audio` kernel output, `IOAudio2`, `iokit`, but **nothing feeds it on sweet**; we currently disable it. 
- `MOBILE`, `MOBILE_UID` etc. no sound tweaks. No iOS audio `IOAudio2`, `CoreAudio`, `AppleAudio`, `LPASS`, `ADSP`, `Q6`, `WCD`, `MI2S`, `DMA`, `GPIO`, `clock`, `regulator`, `i2c`, `soundwire` patches in ios-sweet. 

### hakios-ref Bluetooth
- `drivers/board/bt_qca.{h,c}` `BT_WCN_UART`; Qualcomm `WCN`; pure packet construction. `BT_QCA_SEGMENT=243`, `BT_QCA_TLV_REQUEST=0x1e`, `BT_QCA_OPCODE=0xfc00`, `BT_QCA_PATCH`,`BT_QCA_NVM`,`BT_QCA_ELF`, download-mode `ANSWERS_ALL`,`NO_VENDOR_EVENT`,`NO_COMPLETE`,`NO_EITHER`, TLV patch/NVM, ELF `.mbn`. 
- `bt_qca_*`, `bt_qca_parse`, `bt_qca_request`, `BT_QCA`; `workbench/bt_qca_test.c` referenced in Kconfig; **this pure test + `bt_qca.c` can be ported first.** 
- `bt_uart.c`: QUP GENI UART, H4, `115200`, power, regulators `rail`, `rfclk`, `GPIO`, `RPMh`, `SPI`, `PMIC`, `CDN`, `BT_EN`, wake/reset node `bluetooth-wcn-uart`, `bt=`; firmware `bluetooth { }`, `crbtfw21.tlv`, `crnv21.bin`, ROM fallback; `bt_wait_us`. 
- `bt_host.c`, `BoardBluetooth.cpp`, `/System/Library/LaunchDaemons` not checked as install; it exposes `bluetooth`, `H4BC`, `com.apple.uart.sk.bluetooth`, Skywalk, `/dev/btwake`,`/dev/btreset`,`/dev/btpoweroff`, `BT_HCI_TRANSPORT`, `bt_quirks`, `bt_hci.h`. **Not a ready iOS XNU patch.** 
- Firmware source known upstream **Linux `linux-firmware`, `qca/crbtfw21.tlv`, `qca/crnv21.bin`, `qca/crbtfw32.tlv`, `qca/crnv32.bin`, `qca/crbtfw01.tlv`,`qca/crnv01.bin`**; **which `cr*` file this exact sweet_k6a ROM wants is not proven; artifacts not in repo.** 
- Kernel patches needed: XNU `BoardBluetooth`, `bt_uart`, `bt_qca`, `bt_host`, H4 `Skywalk`, iOS `bluetoothd` transport, sandbox; DTS `bt_wcn3990`, `hsuart0`/SE3 wiring, BT_EN/reset/wake, regulators, pins; firmware `qca/crbtfw21.tlv`, `qca/crnv21.bin`, possibly `crbtfw32`,`crnv32`, `msbtfw*.mbn`,`msnv*.bin`; re-sign/rebuild. 
- Bluetooth audio additionally needs BTFM Slim/Soundwire or BT audio profile, `wcn3990`, `btfmslim_slave`, routing. 

### hakios-ref audio + sweet_k6a mainline cross-check
- `components/audio/audio_plugin.c`, `audio_plugin.plist`, `record_test`,`sound_test`, `HakiosAudio`. 
- `CAFilter` no. 
- External (not in repo; read, not committed) `sm7150-mainline/firmware-xiaomi-sweet_k6a` has **`lib/firmware/qcom/sm7150/sweet_k6a/adsp.mbn`, `usr/share/qcom/dsp/adsp/*`, `usr/share/qcom/acdb/*`; no `crbtfw21.tlv`/`crnv21.bin`.** 
- External mainline `sm7150-mainline/linux` **Xiaomi sweet** (note repo says Redmi Note 10 Pro, whereas this task says `sweet_k6a` Redmi Note 10 Pro; `sweet_k6a` not found in checkout): `sound` `qcom,sm8250-sndcard`, `PRIMARY_MI2S_RX`, `speaker_amp`, `mic_amp`. **Speaker + mic amp `awinic,aw88263s`,** `speaker_amp@34`, `mic_amp@35`, I2C4; reset/irq pins speaker `reset GPIO64`, `irq GPIO93`, mic `reset GPIO72`, `irq GPIO56`, `pri_mi2s`; `speaker_amp`, `mic_amp`, `sound-name-prefix`. **No `WCD937x`.** 
- **Concrete audio prerequisites:** iOS XNU `IOAudio2`/custom LPASS+ADSP+Q6ASM/Q6AFE+routing+clocks+regulators+I2C/MI2S DMA+`AW88263S` (and mic amp if needed)+ACDB/calibration+`adsp.mbn`+`ADSP.PI` modules; `adsp.mbn` external; **`WCD937x` not proven; `LPASS/WCD937x` can't be assumed;** `VirtualAudio` re-enable + `StartRecorderServer` + hakios `audio_plugin` only after `/dev` + kernel sources exist. **No extra invented DTS change in this repo.** 
- **Firmware not committed** per CLAUDE + user; hakios-ref `firmware/` says nonfree not in repo; `RESEARCH_LEDGER` source/commit would be required if porting third-party code. 

## 3. Real blur reduction

### What plist did not do
- Our unverified `ReduceTransparencyEnabled`, `ReduceTransparency`, `ReduceMotion`, SpringBoard `SBDisableBlur*`, `SBDisableFolderBlur`, `SBDisableWallpaperBlur`, `SBFolderBlur`, `SBWallpaperBlur`, `SBDisableBlurOnAppOpen`, `SBDisableBlurInFolders` are not proven keys. Observed SpringBoardHome `UIAccessibilityIsReduceTransparencyEnabled`, `accessibilityReduceTransparency`, `setReduceTransparencyEnabled`, `_accessibilityReduceTransparencyEnabled`, `MTMaterialLayer`, `PBUIWallpaperEffectViewBase`. No `DisableBlur`,`DisableFolderBlur`,`SBDisableBlur`; no `CAFilter`. 

### New `userland/metal/0026-sweet-disable-blur.patch`
- **Opt-in `sweetmetal_noblur=1`.** Adds `_sweetSkip`, `sweet_noblur`, `sweet_blur_text`, `sweetSkip`, skip in `runDraw`. 
- Trigger check reads `kern.bootargs` `sweetmetal_noblur=1`. 
- Matcher: `label`, `fragmentFunction` `name`; case `"blur"`,`"Blur"`,`"BLUR"`, `"Tvrb"`, `"PBGRABsovXm_Tvrb"`; observed CoreAnimation `PBGRABsovXm_TvrbA2Xhfn...`, `BlurState::tile_downsample`, `tile_downsample`, `PBGRABsovXm`, `PBGRAXm`, MPS `MPSImageGaussianBlur`, app-open `31 passes`, `8 draws`, `17.8 ms`, `22 ms`, `37`, `PBGRABsovXm_Timg...`. 
- Action: `runDraw` returns `YES` **without `mesa.render_draw`.** No shader rewriting, no `CAFilter`, no `MTLRenderPipelineState` replacement, no removal of blur pipeline creation, no bypass of `BlurState::tile_downsample`, no rendering equivalence. Blur pipelines matching labels/shader names only; can't prove CoreAnimation labels. **Can't promise home/app-open blur removed; `sweetmetal_procs=backboardd,SpringBoard`, UI was smooth before; not HW tested.** `0025` untouched; `0013/0014/0015`,`0179` untouched. 
- Validation: `git apply --check` of **0026 alone** on donor `hackios-xnu-userland@a79ff07`; can't compile Objective-C Metal on Linux; full series replay not clean because checkout artifacts/prior applied patches; not CI. 
- **SpringBoard `CAFilter` alternative:** no repo injection. hakios-ref `inject26.c`, `swizzle`, `CAFilter`, no blur; `sb_restore_wallpaper`,`sb_wake_posterboard`. Would need SpringBoard runtime swizzle `CAFilter`/`MTMaterialLayer`/`PBUIWallpaperEffectViewBase`, not plist. 

## 4. Screen auto-off after `AutoLockTime`, `SBIdleTime*`, `SBDimTime`

- `kSweetFBRequestPowerChange`, `SWEET FB display`, `fPowerOff`, `fFadeStep`, `sweet_power_display`, `SWEET POWER`, `SWEET FPS`. 
- `SWEET FPS` lines while `fPowerOff`, `display off`, `display on`, touch `SWEET HID`, key `SWEET KEYS`. 
- `logs/boot_latest` + `logs/boot_log`: **no `IdleTimer`, no `AutoLock`, no `PreventUserIdleDisplaySleep`, no `PowerAssertion`, no `SWEET FB display` in `logs/boot_latest`; current `logs/boot_log` has `SWEET FB display`, but no idle logs.** `SWEET Sandbox` `privilege`,`op` denials not proof of idle assertion. 
- Observed cached `IdleTimerServices` `ITIdleTimerStateService`, `ITIdleTimerStateServer`, `ITIdleTimerConfiguration`, `addIdleTimerConfiguration`, `removeIdleTimerConfiguration`, `clientConfiguration:handleIdleEvent`, `SBAutoLockTimerFired`, `updateIdleTimerSettingsForAutoLockTimeout`, `AutoLockTime`,`AutoLockType`. 
- **Not proven:** actual idle timeout key name(s); `AutoLockTime` unit/value; `AutoLockType`; `SBIdleTimeBeforeDimming`; `SBIdleTimeBeforeAutoLock`; `SBIdleTime`; `SBDimTime`; `ScreenAutoLockTime`; domain (`com.apple.springboard`,`.GlobalPreferences`,`GlobalPreferences`,`com.apple.UIKit`); whether `SpringBoard` reads our keys; **whether `PreventUserIdleDisplaySleep` is held.** 
- **No check of live `ioreg`,`ioreg -n IOPMrootDomain`,`pmset`, `ITIdleTimerState` snapshots,`SpringBoard` idle-event capture,`idle-timer` logs.** No user content holding display sleep; no `Caffeinate`. 
- **No kernel idle watchdog in 0176/0079**; **no `SweetFramebuffer` touch timestamp + `mach_absolute_time` idle check**; no `sweet_power_display(false)` idle trigger; **can't safely add one without activity tracking + power assertion check.** 

### Focused test
1. Rebuild with only verified `AutoLockTime=30`,`AutoLockType=0`, leave other unproven keys out; verify `cfprefsd` reads `com.apple.springboard`. 
2. Boot `sweetscan` irrelevant. `sweetpower=1`. Lock screen; no touch 35 s; check `SWEET FB display off` + `SWEET POWER display off`, then wake touch + `SWEET FB display on`. 
3. `ioreg` `PowerAssertions`, `IOPMPowerSource`, `IdleTimer`,`AutoLock`; find which process `PreventUserIdleDisplaySleep`. 
4. Compare against power button off `SWEET FB display off` + `SWEET POWER`. If power-button off works but idle doesn't, `kSweetFBRequestPowerChange` driver is fine; idle service/prefs/assertions are the blocker. If power-button off can't wake/dim, check `SweetFramebuffer`. 
