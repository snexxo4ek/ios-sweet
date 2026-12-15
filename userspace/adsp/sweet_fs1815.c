/* SPDX-License-Identifier: MIT */
/* Functional implementation from the public FourSemi FS1815 register ABI:
 * fs1815.c, fsm_core.c, fsm_i2c.c and fsm-dev.h in
 * MiCode/vendor_qcom_opensource_audio-kernel (techpack/audio/asoc/codecs/fs1815).
 * One-byte register pointer, 16-bit big-endian value. No vendor preset values are
 * embedded: tools/fsm2sweet.py converts the device's fs1815.fsm (SPKCOEF, common and
 * Music scene tables) into the 4-byte records this driver replays. Bounded
 * diagnostic, like the AW2032 model: output only under the kernel controller's
 * heartbeat, fault poll and hardware reset. */
#include "sweet_fs1815.h"
#ifdef KERNEL
#include <sys/systm.h>
#else
#include <string.h>
#endif
#define FW_STATUS 0x00u
#define FW_DEVID  0x01u
#define FW_REVID  0x02u
#define FW_CHIPINI 0x0eu
#define FW_PWRCTRL 0x10u
#define FW_SYSCTRL 0x11u
#define FW_SPKCOEF 0x14u
#define FW_BSGCTRL 0xbcu
static uint32_t e32(const uint8_t *p)
{
 return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static uint16_t get_bf(uint16_t bf,uint16_t val)
{
 unsigned len=(bf>>12)&0xfu,pos=(bf>>8)&0xfu;
 uint16_t msk=(uint16_t)(((1u<<(len+1))-1u)<<pos);
 return (uint16_t)((val&msk)>>pos);
}
static uint16_t set_bf(uint16_t val,uint16_t bf,uint16_t bits)
{
 unsigned len=(bf>>12)&0xfu,pos=(bf>>8)&0xfu;
 uint16_t msk=(uint16_t)(((1u<<(len+1))-1u)<<pos);
 return (uint16_t)((val&~msk)|((bits<<pos)&msk));
}
static void sleep_ms(struct sweet_fs1815 *a,unsigned n){a->io.sleep_ms(a->io.ctx,n);}
/* fs1815_regs_compat_v1: REVID 0x0011 re-maps two boost/AGC fields. */
static uint16_t compat_v1(unsigned addr,unsigned pos,unsigned len,uint16_t val)
{
 if(addr==0x20){
  if(pos<=8 && pos+len>=12){
   uint16_t bf=(uint16_t)(((8-pos)<<8)|0x4000u|addr);
   unsigned v=get_bf(bf,val);
   if(v<=0x07)v=v;
   else if(v<=0x0f)v+=2;
   else if(v<=0x17)v+=4;
   else if(v==0x18)v=0x1e;
   else v=0x1f;
   val=set_bf(val,bf,(uint16_t)v);
  }
 }else if(addr>=0x59 && addr<=0x5c){
  if(pos==0 && len>=3){
   uint16_t bf=(uint16_t)(0x3000u|addr);
   unsigned v=get_bf(bf,val);
   if(v<=0x2)v=v*2+1;
   else if(v<=0x4)v=0x6;
   else if(v<=0x9)v+=2;
   else if(v<=0xb)v=0xc;
   else v=0xe;
   val=set_bf(val,bf,(uint16_t)v);
  }
 }
 return val;
}
int sweet_fs_profile_check(const struct sweet_fs_profile *p)
{
 int spkcoef=0;
 if(!p || !p->records || !p->count || p->count>SWEET_FS_PROFILE_MAX)return -1;
 for(size_t i=0;i<p->count;i++){
  uint32_t e=e32(p->records+4*i);
  unsigned addr=e&0xffu,pos=(e>>8)&0xfu,len=(e>>12)&0xfu;
  uint16_t val=(uint16_t)(e>>16);
  if(pos==0xfu){
   if(len==1){if(val>50)return -1;}          /* delay, ms */
   else if(len==2){if(((val>>12)&0xfu)>7)return -1;} /* wait bits */
   else return -1;
   continue;
  }
  /* Identity, status, init and OTP-key registers are never profile data. */
  if(addr==FW_STATUS || addr==FW_DEVID || addr==FW_REVID || addr==FW_CHIPINI ||
     addr==0x03u || addr==0x04u || addr==0x07u || addr==0x1fu)return -1;
  if(pos+len>15u || (len==15u && pos!=0u))return -1;
  if(addr==FW_SPKCOEF && pos==0u && len==15u)spkcoef=1;
 }
 return spkcoef?0:-1;
}
static int apply(struct sweet_fs1815 *a,uint32_t e)
{
 unsigned addr=e&0xffu,pos=(e>>8)&0xfu,len=(e>>12)&0xfu;
 uint16_t val=(uint16_t)(e>>16);
 if(pos==0xfu){
  if(len==1){sleep_ms(a,val);return 0;}
  if(len==2){
   /* reg_wait: val[7:0] expected, pos[11:8], len[15:12] (bits-1). */
   unsigned wpos=(val>>8)&0xfu,wlen=(val>>12)&0xfu,want=val&0xffu;
   uint16_t msk=(uint16_t)((1u<<(wlen+1))-1u);
   for(unsigned i=0;i<35;i++){
    uint16_t v;
    sleep_ms(a,1);
    if(a->io.read(a->io.ctx,(uint8_t)addr,&v))return -1;
    if(((v>>wpos)&msk)==want)break;
   }
   return 0;
  }
  return 0; /* other special operations are not used by this part */
 }
 if(a->revid==0x0011u)val=compat_v1(addr,pos,len,val);
 if(pos==0u && len==15u)
  return a->io.write(a->io.ctx,(uint8_t)addr,val)?-1:0;
 uint16_t mask=(uint16_t)(((1u<<(len+1))-1u)<<pos);
 uint16_t old;
 if(a->io.read(a->io.ctx,(uint8_t)addr,&old))return -1;
 return a->io.write(a->io.ctx,(uint8_t)addr,
     (uint16_t)((old&~mask)|(((uint32_t)val<<pos)&mask)))?-1:0;
}
void sweet_fs1815_stop(struct sweet_fs1815 *a)
{
 if(!a || !a->io.reset)return;
 if(a->verified && a->io.write && a->io.sleep_ms){
  (void)a->io.write(a->io.ctx,FW_PWRCTRL,0x0001);
  (void)a->io.write(a->io.ctx,FW_SYSCTRL,0x0000);
  sleep_ms(a,10);
 }
 (void)a->io.reset(a->io.ctx,1);
 a->active=a->prepared=a->verified=0;
}
int sweet_fs1815_prepare(struct sweet_fs1815 *a,const struct sweet_fs_io *io,
    const struct sweet_fs_profile *p)
{
 if(!a || !io || !io->read || !io->write || !io->reset || !io->sleep_ms ||
    sweet_fs_profile_check(p))return -1;
 memset(a,0,sizeof(*a));a->io=*io;
 if(io->reset(io->ctx,1))return -1;
 sleep_ms(a,10);
 if(io->reset(io->ctx,0))goto reset_only;
 sleep_ms(a,1);
 uint16_t id=0;
 if(io->read(io->ctx,FW_DEVID,&id) || (id&0xffu)!=0x12u)goto reset_only;
 if(io->read(io->ctx,FW_REVID,&a->revid))goto reset_only;
 /* fs1815_i2c_reset: 0x10=2 (the first write may NACK), dummy read, 15 ms, then
  * 0x10=1 and CHIPINI=0x0003/0x0300 means the internal init finished. */
 int done=0;
 for(unsigned attempt=0;attempt<5 && !done;attempt++){
  uint16_t v=0;
  (void)io->write(io->ctx,FW_PWRCTRL,0x0002);
  (void)io->read(io->ctx,FW_PWRCTRL,&v);
  sleep_ms(a,15);
  if(io->write(io->ctx,FW_PWRCTRL,0x0001))continue;
  if(!io->read(io->ctx,FW_CHIPINI,&v) && (v==0x0003u || v==0x0300u))done=1;
 }
 if(!done)goto reset_only;
 for(size_t i=0;i<p->count;i++)if(apply(a,e32(p->records+4*i)))goto reset_only;
 a->verified=1;
 /* Android shuts the freshly initialized chip down until start_up. */
 (void)io->write(io->ctx,FW_PWRCTRL,0x0001);
 (void)io->write(io->ctx,FW_SYSCTRL,0x0000);
 sleep_ms(a,10);
 a->prepared=1;
 return 0;
reset_only:
 (void)io->reset(io->ctx,1);
 return -1;
}
int sweet_fs1815_start(struct sweet_fs1815 *a,unsigned attenuation)
{
 (void)attenuation; /* the vendor scene sets the level; this part has no volume register */
 if(!a || !a->prepared || a->active)return -1;
 if(a->revid==0x0011u && a->io.write(a->io.ctx,FW_BSGCTRL,0x9433))goto fail;
 if(a->io.write(a->io.ctx,FW_SYSCTRL,0x008f))goto fail;
 if(a->io.write(a->io.ctx,FW_PWRCTRL,0x0000))goto fail;
 sleep_ms(a,10);
 a->active=1;
 return 0;
fail:
 sweet_fs1815_stop(a);
 return -1;
}
int sweet_fs1815_poll(struct sweet_fs1815 *a)
{
 if(!a || !a->active)return -1;
 uint16_t s;
 if(a->io.read(a->io.ctx,FW_STATUS,&s)){sweet_fs1815_stop(a);return -1;}
 a->last_status=s;
 /* Documented FS1815_STATUS fault codes; unknown bits and 0 are not faults. */
 switch(s&0x0f00u){
 case 0x0200u:case 0x0300u:case 0x0400u:case 0x0500u:
 case 0x0800u:case 0x0900u:case 0x0a00u:case 0x0b00u:
  sweet_fs1815_stop(a);return -1;
 default:
  return 0;
 }
}
