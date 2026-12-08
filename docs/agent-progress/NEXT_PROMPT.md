## 2026-12-08: verify + device-test Bluetooth patch `0180-sweet-bt-wcn3990`

**State.** `xnu/patches/0180-sweet-bt-wcn3990.patch` + `tools/install-bt-fw.sh`
+ `tools/mkadt.py --bt-mac` added; host checks only; **not** built/CI/device;
no flashing; don't touch 0013/0014/0015/0179; don't commit user files;
firmware from `/media/rukozhop/data1/ios-sweet-data/bt_fw/` (`crbtfw*.tlv`,
`crnv*.bin`, NOT `ap*`); patch source HakiOS `62e09f8` APSL-2.0; Linux GPL
read not copied. Findings `docs/agent-progress/2026-12-08-sweet-bt-wcn3990-0180.md`.

**1. Re-run checks.** `python3 tools/check-patch.py
xnu/patches/0180-sweet-bt-wcn3990.patch`; `git apply --check` on fresh `~/cxnu`
copy at post-0179 `295549c`, full series rebuild `0001..0180`, **not**
hand-edited; `python3 tools/mkadt.py out.adt --bt-mac AA:BB:CC:DD:EE:FF`
(or `--bt-mac` locally-administered); `tools/install-bt-fw.sh` (dry-run). 

**2. CI.** `gh` workflow `xnu.yml`, full patch series incl `0180` (`gh run
watch`, logs; **CI kernel build, not device**). `validate-repo.py` has 12 known
pre-existing failures; only `check-patch` + `git apply` + `mkadt` + `install`
checks are required. 

**3. Firmware + DT (mounted root; confirm target + backup; no real MAC leaked;
no protected partitions; `fastboot getvar product`=sweet).**
```
MNT=/mnt/iosroot tools/install-bt-fw.sh             # dry-run
MNT=/mnt/iosroot tools/install-bt-fw.sh --install   # sha256; requires mountpoint
```
dest `private/var/local/fw/bt/`; keep `crbtfw*.tlv`/`crnv*.bin`; choose test
or real locally-administered `mac-address-bluetooth0`. `sweetbt_fw=0` can test
ROM first. 

**4. Device `fastboot boot` (RAM only; rollback; explicit confirmation for
anything destructive; flash nothing).** Build boot image with series + mkadt.
- `sweetbt=-1` read GCC/pin/power; `SWEET BT`, `SWEET RPMH`.
- `sweetbt=1` check `sweet_rpmh_bt_rails_on`, `sw-ctrl`, `GCC clocks on`,
  `SE protocol is not UART`, `UART`, `answered`, `getver`, `product`,
  `ROM version`, `patch version`; sampling/flow `16`/`32`, `CTS/RTS`;
  `SW_CTRL`; `sw-ctrl`; `H4 event`.
- `sweetbt=2` check `crbtfw21→20→11`/`crnv21→20→11`, `download mode`,
  `segment refused`, `taken`, HCI Reset; `service "bluetooth"`; bluetoothd
  `com.apple.uart.sk.bluetooth`, `os_channel`, Skywalk `board_bt`,
  `com.apple.nexus.board_bt`, `mac-address-bluetooth0`, `H4BC`, version/scan/
  pair/connect. `sweetbt_quirks=`, `sweetbt_fwdir=`, `sweetbt_rampatch=`,
  `sweetbt_nvm=`. 
- Check which WCN3990 (not `wcn3998`) + firmware rom match; `SW_CTRL`; `0xfc`
  pulse; `0x04` vs `0x1e`; CTS/RTS. If bring-up stalls `root filesystem`, check
  `/private/var/local/fw/bt`, filenames, sha256, logs. 

**5. Record** `SWEET BT` logs (no serials/dumps/firmware in git; `logs/`
gitignored), evidence level, failed step; `NOTES.md`, `PROJECT_STATE.md`,
this file; commit only repo patch/scripts/docs. **Don't claim working.** 

**Fallback previous 2026-12-07b prompt** (Wi-Fi `wland-4mb`, audio, blur,
idle; unrelated to `0180`): see git history `docs/agent-progress/NEXT_PROMPT.md`
or `docs/agent-progress/2026-12-07-wifi-audio-bt-blur-idle-triage.md`. 

---
*(previous content preserved below for reference; superseded by `0180`.)*

## 2026-12-07b: Wi-Fi restore `wland-4mb` + rmtfs + WPA; audio/BT `sweet_k6a`; `0026 sweetmetal_noblur=1`; idle `PreventUserIdleDisplaySleep`

**Findings:** `docs/agent-progress/2026-12-07-wifi-audio-bt-blur-idle-triage.md`. Nothing built/flashed/device-verified. `logs/boot_latest` old; current `logs/boot_log`,`logs/wland.log`. d21c13c=state commit; tweaks `88b3095`. 

**1 Wi-Fi.** No d21c13c removal; no sweet-root-tweaks Wi-Fi conflict. Current `boot_log` flame+en0 but no scan; `wland` `smp2p7`,no `pdr_enabled=1`,no `wlanmdsp`,no `wlfw`,`state0`. `wland-4mb` + `wifi.yml` 0013/0014/0015. `install-wifi-usbnet.sh`. 
```
sudo tools/install-wifi-usbnet.sh       # NOT --skip-rmtfs; confirm userdata
```
Set `WIFI_SRC` artifact `wland`,`netsvc`,`SHA256SUMS`,`wifi-build.json` `rmtfs_buf_size=0x400000`; `MODEM_FW` `wlanmdsp.mbn`,`modem.mdt`,`modem.b??`,`modemr.jsn`,`modemuw.jsn`,`bdwlan`,`modem_pr`. `RMTFS_FW` `modemst1`,`modemst2`,`fsg`,`fsc`. `wland.boot`,`.buffer`. 
Logs required `scm +400000`,`pdr`,`0x47`,`kernel/elf_loader`,`wlanmdsp`,`read done`,`0015`,`wlan_pd STATE_UP`,`0x45`,`wlfw`,`FW_HELLO`,`scan`,`joined`. If flame+en0+no scan, check `wifid`,scan request,channels,regulatory,`bdwlan`,SSID,sandbox. `sweetmetal_procs` unrelated. 

**2 audio + BT `sweet_k6a`.** No code added. `sweet_k6a` `bt_wcn3990`, `hsuart0`,SE3 `0x88c000`,`qupv3_se3_4uart`,GPIO38/39/40/41 `qup03`,`0x25c`,`bt-vdd-*`,`status=disabled`. Find BT_EN/reset/wake + exact UART; confirm regulator rails/clocks; source **`qca/crbtfw21.tlv`,`qca/crnv21.bin`**, check `crbtfw32`,`crnv32`,`crbtfw01`,`crnv01`,`msbtfw*.mbn`,`msnv*.bin`. `sound` inspect; no WCD937x proven; verify `speaker_amp`/`mic_amp` `awinic,aw88263s`, `PRIMARY_MI2S`,I2C4,`adsp`. 
Port **first:** hakios `drivers/board/bt_qca.c`,`bt_qca.h`,`workbench/bt_qca_test.c`; then `bt_uart`,`bt_host`,`BoardBluetooth`,`bt_hci`, `H4BC`,`com.apple.uart.sk.bluetooth`,Skywalk,`bluetoothd`. Firmware dirs `usr/share/qcom/dsp/adsp`,`usr/share/qcom/acdb`, `lib/firmware/qcom/sm7150/sweet_k6a/adsp.mbn`. Audio `IOAudio2`,LPASS,ADSP,Q6ASM/Q6AFE/Q6ROUTING,MI2S,DMA,ACDB,AW88263S,`VirtualAudio`. Currently `audio()` disabled VirtualAudio + StartRecorderServer. No artifacts committed. 
Hakios audio `audio_plugin.c`,`audio_plugin.plist`,`sound_test`,`record_test`,`Speaker`,`Hawking`,`Actuator`,`Codec`,`/dev/hakios-audio`,`/dev/hakios-mic`. `RESEARCH_LEDGER`. 

**3 Blur.** Built repo patch **`userland/metal/0026-sweet-disable-blur.patch`.** Add boot `sweetmetal_noblur=1`. It matches `blur/Blur/BLUR`,`Tvrb`,`PBGRABsovXm_Tvrb` on pipeline `label` + fragment `name`; `runDraw` returns without `mesa.render_draw`. No shader rewriting/`CAFilter`. **Validate** `git apply --check`,`tools/metal-build.sh driver payload`,`sweetmetal_noblur=1`; test home+app-open `SWEET FPS`,blank/output regressions; A/B off. If matching pipeline not named, add `rw_print` capture actual labels/shaders. SpringBoard fallback runtime swizzle `CAFilter`/`MTMaterialLayer`/`PBUIWallpaperEffectViewBase`. Plist keys `ReduceTransparency`,`SBDisableBlur*` unverified. 

**4 idle.** No `PreventUserIdleDisplaySleep`,`PowerAssertion`,`IdleTimer`,`AutoLock` logs. No kernel idle. `ioreg -n IOPMrootDomain`, `PowerAssertions`, IdleTimer snapshots; list assertion holder `PreventUserIdleDisplaySleep`. `AutoLockTime=30` only verified key candidate; leave `AutoLockType`,`SBIdleTime*`,`SBDimTime`,`ScreenAutoLockTime` out until proven. A/B power-button off vs idle + `SWEET FB display` + `SWEET POWER`; touch wake. `SWEET Sandbox` doesn't prove idle. 

**Preserve.** `py_compile`. No protected partitions/GPT; confirm `userdata`; no dumps/serials/Apple; `logs/`; don't commit untracked; don't `reset --hard`/`clean -fd`. 0013/0014/0015 +0179. 
