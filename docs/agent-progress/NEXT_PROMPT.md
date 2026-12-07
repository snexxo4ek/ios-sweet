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
