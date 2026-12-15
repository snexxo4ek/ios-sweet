/* SPDX-License-Identifier: MIT */
#ifndef SWEET_FS1815_H
#define SWEET_FS1815_H
#ifdef KERNEL
#include <sys/types.h>
#else
#include <stddef.h>
#include <stdint.h>
#endif
/*
 * FourSemi FS1815 smart PA (sweet_k6a: fs1815@0x34 TOP, fs1815@0x35 BOT, resets on
 * TLMM GPIO 64 and 72, same QUP0 SE4 I2C bus as the Awinic AW882xx on sweet).
 * The register preset comes from the device's own fs1815.fsm (common + Music scene)
 * through tools/fsm2sweet.py; no vendor values are embedded here.
 */
#define SWEET_FS_PROFILE_MAX 256u
/* 4-byte entries copied from the .fsm: addr:8, pos:4, len:4, value:16 (little endian).
 * pos=0xF,len=1 is a delay in ms; pos=0xF,len=2 waits for a bit field. */
struct sweet_fs_profile {const uint8_t *records;size_t count;};
struct sweet_fs_io {
 void *ctx;
 int (*read)(void *,uint8_t,uint16_t *);
 int (*write)(void *,uint8_t,uint16_t);
 int (*reset)(void *,int asserted);
 void (*sleep_ms)(void *,unsigned);
};
struct sweet_fs1815 {
 struct sweet_fs_io io;
 unsigned prepared,active,verified;
 uint16_t revid,last_status;
};
/* Profile sanity only: writable control registers, no ID/status/init/OTP access,
 * bounded delays, and the vendor SPKCOEF (register 0x14) must be present. */
int sweet_fs_profile_check(const struct sweet_fs_profile *);
/* External reset, ID/REVID check, the fs1815_i2c_reset handshake, then the caller's
 * register preset under power-down. The chip is left shut down (muted). */
int sweet_fs1815_prepare(struct sweet_fs1815 *,const struct sweet_fs_io *,const struct sweet_fs_profile *);
/* SYSCTRL all-enable, power up: the vendor scene's gain is the output level, so the
 * caller's attenuation cannot make it louder and is not applied (Android does the
 * same for this part: fsm_config_vol returns early when is1820). */
int sweet_fs1815_start(struct sweet_fs1815 *,unsigned attenuation_eighth_db);
int sweet_fs1815_poll(struct sweet_fs1815 *);
void sweet_fs1815_stop(struct sweet_fs1815 *);
#endif
