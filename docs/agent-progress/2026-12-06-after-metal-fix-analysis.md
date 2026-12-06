# After-metal-fix triage (2026-12-06) — logs/boot_log.txt + logs/after_metal_fix.txt

Scope: analysis only. New image (rebuilt `RedwoodMetal.bundle` with metal **0002** `[super init]` fix, wallpaper converter run, `userdata` reflashed). **Not re-verified on device; nothing built/flashed by me.** Symbolization: `ipsw dyld a2s` / `ipsw dyld disass` on `/tmp/opencode/dsc2/20H392__iPhone10,3_6/dyld_shared_cache_arm64`, slide `0x36888000` (per-boot; old log slide `0x1c5dc000`, old pc `0x1aa143628`).

## 1. Old `_dispatch_release+8` crash (bug 1/2) — GONE; new state

- `grep pc 0x1aa143628 / pc 0x1d6417628 / _dispatch_release` in `logs/boot_log.txt` + `logs/after_metal_fix.txt`: **none.** Our metal-0002 fix removed the `dispatch_release(NULL)` trap.
- Only `Metal device allowed` = backboardd + SpringBoard; `Metal device not offered` count **0**; `sweetmetal_procs` refusal now returns nil silently. No `CAMetalLayerInvalid` anywhere.
- New `CRASH` totals in `logs/boot_log.txt` (10079 lines): **2 `sig 11` + 6 `sig 6` + 1 `sig 9` = 36**, vs old image 175 `sig 11`. Slide `0x36888000`.
- **No WebKit crash in this capture.** `grep WebKit` in current `boot_log.txt`/`after_metal_fix.txt` = 0. Safari not in this log; blank render here is not provably a crash anymore. Can't assert bug 2 fixed on device.

### New symbolized crashes

**MobileSMS `sig 11`, 2×** (`CRASH MobileSMS[311]/[315]`, `code 0x100000001`, `slide 0x36888000`):
- `pc 0x0`, `lr 0x1cb3c058c`, `far 0x0`. **pc=0 = call through NULL `x8`.**
- `lr` → `CI::GLContext::init + 204` (`0x194b3858c`, func `0x194b384c0..0x194b3872c`).
- bt → `CI::GLContext::CI::GLContext(ShareContextInfo, CGColorSpace*, CGColorSpace*, PixelFormat, bool, unsigned long, bool, bool) + 500` → `+[CIContext(Internal) internalContextWithEAGLContext:options:] + 580` → `-[CIContext initWithOptions:] + 504` → `___67+[CIContext(IconServicesAdditions) _MI_sharedIconCompositorContext]_block_invoke + 184` → `__dispatch_client_callout` → `__dispatch_main_queue_*` → CFRunLoop.
- `ipsw dyld disass --vaddr 0x194b384c0`: at `0x194b38588` `blr x8`, `x8` = `ldr x8,[sp,#0xe8]`, `x0=[sp,#0x8]`, `w1=0xb71`; `[sp,#0xe8]==0`. **Cause: CoreImage `CI::GLContext::init` calls a NULL GL dispatch function pointer** on this port's GL; uncaught → SIGSEGV. NOT Metal-refusal, NOT CommCenter, NOT sandbox. CoreImage-on-EAGL path (`internalContextWithEAGLContext`), called by IconServices `_MI_sharedIconCompositorContext`.
- **Not our metal-0002 regression** (that path is CoreImage GL; `CI::GLContext`, not `MTLCreateSystemDefaultDevice`). MobileSMS was already crashing in old image (at the shared Metal PC); now it crashes later, here.

**PosterBoard `sig 6`, 2×** (`CRASH PosterBoard[214]/[322]`, `code 0x0`, `reason ns 2 code 0x6`, `slide 0x36888000`, `far 0x2156fae28`):
- `pc 0x1f8e9f198` → `___pthread_kill + 8`; `lr 0x20842e5f8` → `_pthread_kill + 208`.
- bt → `_abort + 124` → `__cxxabiv1::__aligned_malloc_with_fallback(unsigned long)` (`0x1d1adef54`) → `demangling_terminate_handler() + 300` → `objc_terminate() + 124` → `std::__terminate` → `std::terminate` → `__dispatch_client_callout` → `__dispatch_main_queue_drain` → `__dispatch_main_queue_callback_4CF` → `__CFRUNLOOP_IS_SERVICING_THE_MAIN_DISPATCH_QUEUE__`.
- **Cause: SIGABRT on the main queue — an uncaught Objective-C/C++ exception reaches `objc_terminate`/`std::terminate`.** NOT `CAMetalLayerInvalid`, NOT metal-refusal (we checked `CAMetalLayerInvalid`/`unsupported extended range format`/`MTLPixelFormatInvalid`: absent). **`CAMetalLayerInvalid: unsupported extended range format` is already handled by metal patch `0025-wide-color-xr-fallback.patch`.** Exact exception string not in log; need `abort()` message capture or a `CFSetUncaughtExceptionHandler`. 
- **Not newly caused by us re-adding PosterBoard**, strictly: old image already `exec PosterBoard` (tweaks not applied there). But old image's PosterBoard died with metal `sig 11`; now metal refusal is fixed so it proceeds further and then aborts `sig 6`. Re-enabling it exposes a pre-existing PosterBoard crash that metal-refusal previously masked.

**assetsd `sig 6`, 4×**: identical `pc/lr/bt` to PosterBoard (`__pthread_kill`/`abort`/`__aligned_malloc_with_fallback`/`demangling_terminate_handler`/`objc_terminate`/`std::terminate`/dispatch main queue). **Cause: same uncaught-exception abort pattern.** assetsd crashing is relevant because IconServices/assetsd backs `CIContext _MI_sharedIconCompositorContext`, but causation to MobileSMS not proven.

**driverkitd `sig 9`, 1×**: extension check-in timeout (`kill`), separate.

### `SWEET Sandbox ... denied`

Present but **not** for `WebKit.WebContent`, `MobileSMS`, `MobilePhone`, `PosterBoard`. Listed: `privilege 10001 denied` (cloudd, dasd, kernel_task, mDNSResponder, nsurlsessiond), `1002 denied` (aggregated, cloudd, dasd, healthd, logd, rapportd, symptomsd), `10003`, `1007` (SpringBoard), `12000`, `12001`, `op 1/2/4/12/15/16/28`, `permissive policy registered (0)`. These are SWEET sandbox permission denials; **they are not the crash cause** for the named processes. Old `com.apple.WebKit.Ne privilege 10001 denied` not present now.

## 2. Phone (MobilePhone) / Messages (MobileSMS) regression

- **`com.apple.CommCenter` removal is NOT a change introduced by this rebuild.** `com.apple.CommCenter` has always been in `DISABLED_DAEMONS` in `tools/sweet-root-tweaks.py`. `git diff 81f8902 9b53883 -- tools/sweet-root-tweaks.py`: only changes are **PosterBoard kept, CollectionsPoster kept, +`wallpaper()`**; CommCenter/chronod/analyticsd/ReportCrash removal unchanged. `DISABLED_DAEMONS` = `CommCenter`, `chronod`, `analyticsd`, `ReportCrash`.
- Current log: **no `exec CommCenter`, no `CRASH CommCenter`; `exec CommCenterMobileHelper`.** Without `com.apple.CommCenter`, CoreTelephony has no daemon backend → no cellular/calls/SMS delivery. **That's absence of telephony, not a crash.** (No-baseband port; CommCenter crash-loops + blocks Setup on CoreTelephony XPC per code comment.) But crash-vs-no-backend separated by log.
- **Metal change cannot crash MobilePhone.** metal-0002 only changes `RedwoodMetalDevice -initWithAcceleratorPort:` refusal (non-allowlisted → nil instead of `dispatch_release(NULL)` trap). It doesn't remove symbols/libs.
- **`MobilePhone` in current log: `exec MobilePhone` ×2, NO `CRASH MobilePhone`.** No `SWEET Sandbox` for it. **Cannot verify "previously opened, now crashes" — this capture has no MobilePhone crash.** Need a log capturing opening Phone on both images.
- **MobileSMS in current log: crashes, symbolized above (CoreImage `CI::GLContext::init` null call).** In old image MobileSMS crashed too (3× `sig 11` at shared Metal PC). Not a CommCenter/shared-lib regression; different crash site.
- **Cannot confirm "padenie obshchikh bibliotek":** old shared `_dispatch_release+8` is gone. Remaining shared aborts are `objc_terminate`/`std::terminate` `sig 6` in `assetsd`/`PosterBoard`, which are per-process, not the named ones.
- **What to verify on mounted image / fresh log:** `launchd.plist` `LaunchDaemons` has no `com.apple.CommCenter` (expected); capture `CRASH MobilePhone`/`CRASH MobileSMS` while opening each; compare. The MobileSMS CoreImage-GL crash is a real bug independent of CommCenter.

## 3. Wallpaper still black

- **PosterBoard runs** (`exec PosterBoard`, re-exec) but **`CRASH PosterBoard sig 6`** (uncaught exception, above), re-execs. **CollectionsPoster runs** (`exec CollectionsPoster`) but creates **only a 1×1 surface**: `SWEET SURF: CollectionsPoster create id 10 1x1 fmt 0x42475241 bpe 4 bpr 16 planes 0 size 16384`, `sel 21/10/20/11`, `trap 1`, `backboardd ... id 10 (1x1)`. No full-screen wallpaper layer. 
- **`CAMetalLayerInvalid` (unsupported extended range format): NOT in log.** metal **0025** already serves XR (550-555/94) as BGRA8 + `CAMetalLayerInvalid (metal 0025)` fallback + kernel 0087 `w40a`. No regression here. (`PBGRAXm`/`PBGRABsovXm` XR pipeline labels appear; `fmt 0x42475241`='BGRA'.)
- **HEIC→PNG conversion did run** in `sweet-root-tweaks.py` `wallpaper()` → `sweet-root-fixes.py --only wallpaper`. Host-validated separately. But that only feeds CollectionsPoster renderable layers; **the poster still aborts and only emits a 1×1 surface**, so black wallpaper persists. 
- **Root = PosterBoard `sig 6` + CollectionsPoster 1×1, not CAMetalLayerInvalid.** Cannot confirm on device whether `main.caml` PNG rewrite landed in the image. 

## Prior-context corrections

- Old `pc 0x1aa143628` = old slide `0x1c5dc000` + `_dispatch_release+8`; current slide `0x36888000`, old pc value not reused. Current `_dispatch_release+8` = `0x1c2617198`-style but not present.
- Old image `logs/boot_log.txt`(2026-12-05) slide `0x488b0000`, 175 `sig 11`, slide printed `0x1d6417628`-style; current differs. Don't compare raw PCs across boots; compare **unslid** `pc - slide`.

## Verdict & next

- **0002 fix: confirmed removing `_dispatch_release+8`.** Old `sig 11` storm gone. NOT device-verified for Safari render, Phone/SMS, wallpaper.
- **Remaining real bugs:** (a) MobileSMS `CI::GLContext::init` NULL `blr x8` (CoreImage GL); (b) PosterBoard `sig 6` `objc_terminate`; (c) assetsd `sig 6` `objc_terminate`; (d) CollectionsPoster 1×1. None is CAMetalLayerInvalid.
- Next (not done): capture uncaught-exception message (`@try/@catch` in PosterBoard / `abort` handler / `malloc` logging); symbolize MobileSMS `[sp,#0xe8]` source / GL dispatch table; capture a full log incl. opening Phone+SMS; inspect mounted image `launchd.plist`, `main.caml`, `.png`, `Contents.json` for Collections; verify no `com.apple.CommCenter`. 
