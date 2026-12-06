# 2026-12-06d — PosterBoard sig6 / `SWEET HEAP`?; sweet-root-tweaks last-3-commits diff; Safari+`sweetmetal_procs`

Inputs: user reverted `sweetmetal_procs=backboardd,SpringBoard`; fresh `logs/boot_log.txt`; `docs/agent-progress/2026-12-06-after-metal-fix-analysis.md`. **Analysis only; nothing built/flashed; not device-verified.** NOTE: fresh `logs/boot_log.txt` (9577 lines) boot-args actually show **`sweetmetal_procs=all`**, slide `0x50b9c000`, `sweetmetal=1`,`metal_profile=1`, no `sweetscan`. `logs/` not committed.

## 1. PosterBoard sig 6 — no NSException string; patch 0051 prints `STR`, scans only `sweetscan`; symbolized

- There is **no `SWEET HEAP`** anywhere (`grep SWEET HEAP`=0), and no `NSException`, `*** Terminating app due to uncaught`, `uncaught exception`, `PRSPosterPath`, `_temporaryDirectoryURLWithContainerPath`. `CRASH PosterBoard reason ns 2 code 0x6`.
- **Patch `xnu/patches/0051-sweet-crash-heap-strings.patch` prints `STR text`, not `SWEET HEAP`.** `sweet_crash_log(..., sig==6, ...)` → `sweet_crash_strings(name)`. It scans malloc-heap printable runs (≥24 chars, ≥2 spaces, ≤700 lines, dedup) for **processes named in boot-arg `sweetscan` (comma-separated; default `backboardd`; `-`=off)**. `PosterBoard` is **not** in `sweetscan`, and `sweetscan` is **not** in current boot-args → nothing scanned/printed. **Can't confirm 0051 is in this kernel build; can't see NSException name/reason.**
- PosterBoard **sig 6 ×2** (`CRASH PosterBoard[213]`/`[692]`, `slide 0x50b9c000`, `mh 0x102894000`/`0x100d8c000`, `far 0x22fa0ee28`). Symbolized (`ipsw dyld a2s`, cache `dyld_shared_cache_arm64`, unslid `pc-slide`):
  - `pc 0x2131b3198`→`___pthread_kill + 8` (`0x1c2617198`); `lr 0x2227425f8`→`_pthread_kill + 208` (`0x1d1ba65f8`).
  - bt `_abort + 124`→`__cxxabiv1::__aligned_malloc_with_fallback(unsigned long)`→`demangling_terminate_handler() + 300`→`objc_terminate() + 124`→`std::__terminate`→`std::terminate`→`__dispatch_client_callout + 36`→`__dispatch_main_queue_drain + 888`→`__dispatch_main_queue_callback_4CF`→`__CFRUNLOOP_IS_SERVICING_THE_MAIN_DISPATCH_QUEUE__`.
  - **`__aligned_malloc_with_fallback` disasm (`0x1d1adef54`): `cmp x0,#0; csinc; bl 0x1d1ae1f18; cbnz →ret; else bl sub_1d1adefa0 → _abort`.** `objc_terminate`→`std::terminate`→`demangling_terminate_handler`, which calls `__aligned_malloc_with_fallback`, which `_abort()`s — likely **already inside `std::terminate`, an exception couldn't be allocated/forwarded**, but `__aligned_malloc_with_fallback` returning NULL→abort + `objc_terminate` mean **uncaught ObjC/C++ exception on main queue**. The exact `NSException` class/name + `reason` is **not recoverable from this log.**
- **Old sig5 `PRSPosterPath _temporaryDirectoryURLWithContainerPath` (0x600000001) not present** in this capture. `AegirPoster` still disabled. `CAMetalLayerInvalid` absent (metal 0025). Not metal-refusal.

**How to fix (concrete; not done):**
1. **Get the exception.** Rebuild kernel with 0051 + boot `sweetscan=PosterBoard` (and `sweetscan=PosterBoard,assetsd,MobileSMS`); read `STR <NSException name> ... <reason>` after `CRASH PosterBoard sig 6`. (0051 tag is `STR`, not `SWEET HEAP`.) OR `CFSetUncaughtExceptionHandler` in PosterBoard. The `@try/@catch` boundary must match `objc_terminate`; C++ `terminate` separately.
2. **If can't keep PosterBoard:** re-add `com.apple.PosterBoard` to `DISABLED_DAEMONS` (it sig6-aborts anyway); accept no PosterBoard wallpaper. **Reverting commit `9b53883`'s PosterBoard-keep** is the minimal revert to pre-change state. But wallpaper already black.
3. **Don't "fix" blindly:** can't assert which NSException; can't verify on device.

## 2. sweet-root-tweaks.py — last 3 commits diff; MobilePhone

Commits (newest first): `9b53883`, `04e4575`, `fbc16d9`. `git log -3 -- tools/sweet-root-tweaks.py`.

**`fbc16d9` (metal 0025 / CA prefs):** `com.apple.CoreAnimation` `DeepFramebuffer=NO` + `CAEnableDeepFramebuffer`... `WideColor=NO`; docstring `QuartzCore`. (+also metal/0087 kernel; not tweaks-FS removal.)
**`04e4575` (0176/0177; "sleep daemons off"):** **adds `DISABLED_DAEMONS`** = `com.apple.CommCenter`, `com.apple.chronod`, `com.apple.PosterBoard`, `com.apple.analyticsd`, `com.apple.ReportCrash`; **adds `DISABLED_EXTENSIONS`** = `AegirPoster.appex`, `CollectionsPoster.appex`, `LockScreenPeopleWidget_iOSExtension.appex`. **NOTE: `com.apple.CommCenter` was *already* removed before** (`removed=[...Label=='com.apple.CommCenter']` in `launchd()` at fbc16d9). 
**`9b53883` (metal 0002 + wallpaper):** removes `com.apple.PosterBoard` from `DISABLED_DAEMONS`; removes `CollectionsPoster.appex` from `DISABLED_EXTENSIONS`; adds `wallpaper()`→`sweet-root-fixes.py --only wallpaper`; `import subprocess`.

**Removed/changed in root FS (net `fbc16d9~1`→HEAD):** removed daemons `com.apple.CommCenter`,`com.apple.chronod`,`com.apple.analyticsd`,`com.apple.ReportCrash`; removed extensions `AegirPoster`,`LockScreenPeopleWidget`; kept `PosterBoard`,`CollectionsPoster`; `_PanicOnCrash→_PanicOnCrasX`; `DeepFramebuffer=NO`,`WideColor=NO`; `restoreDefaultWallpaper`-ish wallpaper PNG+`main.caml`. 

**MobilePhone (bug):** 
- **No commit removes anything MobilePhone-specific.** No `com.apple.mobilephone`, no Phone app, no `InCallService`, no `CoreTelephony`/`CommCenter` *file*, no `Preferences` change. `com.apple.CommCenter` removal **predates** `04e4575` and isn't introduced by these 3. 
- Current log: **`exec MobilePhone` ×2, no `CRASH MobilePhone`, no `redwoodmetal[MobilePhone...]`, no `SWEET Sandbox` for it; `exec InCallService`.** Can't verify "used to open, now doesn't show UI" in this capture.
- Plausible (not proven): **no `com.apple.CommCenter` daemon → no CoreTelephony backend** (no-calls ≠ no-UI-crash); **`DeepFramebuffer=NO`/`WideColor=NO`** (fbc16d9) rendering; **`com.apple.ReportCrash` removed** (no crash logs, masks); sibling **MobileSMS `CI::GLContext::init` NULL** (not shown for Phone). 
- **Can't pin on last-3 removals.** Need diff mounted roots (`launchd.plist`, `com.apple.CoreAnimation.plist`, `com.apple.migration`, `main.caml`, appex list) + a `CRASH MobilePhone` log; `git stash`/revert `fbc16d9` `DeepFramebuffer/WideColor`, then revert `9b53883`. 

## 3. Safari / WebKit.WebContent + `sweetmetal_procs`

- `rw_allow_decide` (metal 0002): **`RW_ALLOW_KEY="sweetmetal_procs="`, `RW_ALLOW_MAX=16`; allow-all token is `*`, NOT `all`.** `sweetmetal_procs=all` → `end-value==3`, token `all` matches no process, `memchr(name,'*',len)==NULL` but name≠`me`, `found=false` → **not allowed**. `sweetmetal_procs=*` = allow all. `sweetmetal_procs=backboardd,SpringBoard` (user reverted) = those two only. comma list; `len==0`/`*`-in-name→false; `me==NULL`→false. `rw_process_allowed` cached `dispatch_once`; prints `Metal device allowed for X` or `Metal device not offered to X (sweetmetal_procs)`.
- **Fresh log has `sweetmetal_procs=all`** (not `*`, not the reverted `backboardd,SpringBoard`). `Metal device not offered to backboardd`, `...SpringBoard`; **`redwoodmetal` loaded only in backboardd+SpringBoard.** 
- Safari opened this time: `exec com.apple.WebKit.WebContent` ×6, `com.apple.WebKit.Networking`, `com.apple.WebKit.GPU`, `SWEET SURF com.apple.WebKit.GPU sel 44`. **No `CRASH com.apple.WebKit*`, no `redwoodmetal[com.apple.WebKit...]` error string at all.** 
- **Only WebKit line:** `SWEET Sandbox: com.apple.WebKit.Ne privilege 10001 denied` (`com.apple.WebKit.Ne`=Networking; `privilege 10001`; `10001 denied`, not crash; separate from metal). 
- **Answer to Q3: no `redwoodmetal[com.apple.WebKit...]` error appears in this log.** With `sweetmetal_procs=all`, WebKit isn't allowed (use `*`); refused WebKit gets nil (metal-0002) and doesn't crash; no `CAMetalLayerInvalid`. **Black-vs-white page can't be attributed; can't claim `sweetmetal_procs=all/*` fixes Safari.** `sweetmetal_procs=*` enables RedwoodMetal in WebKit but known draws fail (`METAL_FINDINGS` 08-11); **`backboardd,SpringBoard` (reverted) doesn't render WebKit on Metal anyway.** `SWEET Sandbox com.apple.WebKit.Ne 10001 denied` is the only WebKit error here.

## Verdict

- Q1: no `SWEET HEAP`; 0051=`STR`, `sig==6`, `sweetscan`; `sweetscan=PosterBoard` rebuild; no NSException name; symbolized `objc_terminate`/`std::terminate`/`__aligned_malloc_with_fallback`; fix=capture then correct exception OR drop PosterBoard. Not `CAMetalLayerInvalid`/metal.
- Q2: last-3 commits don't remove MobilePhone pieces; `CommCenter` predates; `PosterBoard`/`CollectionsPoster` un-removal is opposite; `chronod`/`analyticsd`/`ReportCrash`/`AegirPoster`/`LockScreenPeopleWidget` removed; `DeepFramebuffer=NO`/`WideColor=NO`; can't verify Phone regression; no `CRASH MobilePhone`. 
- Q3: `sweetmetal_procs=all`≠`*`; `all` not allowed; no `redwoodmetal[com.apple.WebKit...]`; no WebKit crash; only `SWEET Sandbox com.apple.WebKit.Ne privilege 10001 denied`. 
