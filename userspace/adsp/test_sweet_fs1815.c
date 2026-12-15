/* Host test for the portable FS1815 model: profile validation, the Android
 * reset/init/start/shutdown sequence, REVID 0x0011 field remapping and fault poll. */
#include "sweet_fs1815.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
struct mock {
 uint16_t r[256];
 uint16_t id,revid,chipini,status;
 int asserted,fail_init,reads,writes;
 uint8_t seq[1024];unsigned nseq;
};
static void push(struct mock *m,uint8_t v){if(m->nseq<sizeof(m->seq))m->seq[m->nseq++]=v;}
static int rd(void *ctx,uint8_t reg,uint16_t *v)
{
 struct mock *m=ctx;
 if(m->asserted)return -1;
 m->reads++;
 if(reg==0x00)*v=m->status;
 else if(reg==0x01)*v=m->id;
 else if(reg==0x02)*v=m->revid;
 else if(reg==0x0e)*v=m->chipini;
 else *v=m->r[reg];
 return 0;
}
static int wr(void *ctx,uint8_t reg,uint16_t v)
{
 struct mock *m=ctx;
 if(m->asserted)return -1;
 m->writes++;push(m,reg);
 m->r[reg]=v;
 if(reg==0x10){
  if(v==0x0002)m->chipini=0;
  if(v==0x0001 && !m->fail_init)m->chipini=0x0003;
 }
 return 0;
}
static int rst(void *ctx,int asserted){struct mock *m=ctx;m->asserted=asserted;if(asserted)m->chipini=0;return 0;}
static void slp(void *ctx,unsigned ms){(void)ctx;(void)ms;}
static void init(struct mock *m)
{
 memset(m,0,sizeof(*m));m->id=0x3112;m->revid=0x0011;m->r[0x08]=0xffff;m->r[0x18]=0xffff;m->r[0x20]=0x0003;
}
static void rec(uint8_t *p,unsigned addr,unsigned pos,unsigned len,uint16_t val)
{
 uint32_t e=(uint32_t)addr|(uint32_t)pos<<8|(uint32_t)len<<12|(uint32_t)val<<16;
 p[0]=(uint8_t)e;p[1]=(uint8_t)(e>>8);p[2]=(uint8_t)(e>>16);p[3]=(uint8_t)(e>>24);
}
static unsigned profile(uint8_t *p)
{
 unsigned n=0;
 rec(p+4*n++,0x14,0,15,0x1234);
 rec(p+4*n++,0x08,8,3,0);
 rec(p+4*n++,0x20,8,4,0x0f);
 rec(p+4*n++,0x59,0,15,0x0002);
 rec(p+4*n++,0x00,0xf,1,5);
 rec(p+4*n++,0x20,0xf,2,(1u<<12)|(0<<8)|0x03);
 return n;
}
int main(void)
{
 struct mock m;struct sweet_fs1815 a;struct sweet_fs_io io={&m,rd,wr,rst,slp};
 uint8_t buf[SWEET_FS_PROFILE_MAX*4];struct sweet_fs_profile p={buf,0};
 init(&m);p.count=profile(buf);
 assert(!sweet_fs_profile_check(&p));
 assert(!sweet_fs1815_prepare(&a,&io,&p));
 assert(a.prepared&&a.verified&&a.revid==0x0011);
 assert(m.r[0x14]==0x1234);
 assert(m.r[0x08]==0xf0ff);            /* bitfield update preserved the top bits */
 assert(m.r[0x20]==0x1103);            /* compat remap of the 0x0f field */
 assert(m.r[0x59]==0x0005);            /* compat remap: 2 -> 2*2+1 */
 assert(m.r[0x10]==0x0001);            /* shut down after init */
 assert(m.r[0x11]==0x0000);
 unsigned n=m.nseq;assert(n>=8);assert(m.seq[n-2]==0x10&&m.seq[n-1]==0x11);
 assert(!sweet_fs1815_start(&a,192));
 assert(a.active&&m.r[0xbc]==0x9433&&m.r[0x11]==0x008f&&m.r[0x10]==0x0000);
 m.status=0;assert(!sweet_fs1815_poll(&a));assert(a.active);
 m.status=0x0a00;assert(sweet_fs1815_poll(&a));assert(!a.active&&m.asserted);
 /* The driver never accepts identity/status/OTP registers or unsafe delays. */
 init(&m);p.count=profile(buf);
 rec(buf,0x01,0,15,0);assert(sweet_fs_profile_check(&p));
 rec(buf,0x1f,0,15,0xca91);assert(sweet_fs_profile_check(&p));
 rec(buf,0x00,0,15,0);assert(sweet_fs_profile_check(&p));
 rec(buf,0x14,0xf,1,51);assert(sweet_fs_profile_check(&p));
 rec(buf,0x14,0xf,2,0x0800);assert(sweet_fs_profile_check(&p));
 rec(buf,0x14,12,5,0);assert(sweet_fs_profile_check(&p));
 rec(buf,0x14,1,15,0);assert(sweet_fs_profile_check(&p));
 rec(buf,0x14,0,15,0);assert(!sweet_fs_profile_check(&p));
 /* A profile without the vendor temperature coefficient is refused before I2C. */
 rec(buf,0x18,0,15,0x1234);assert(sweet_fs_profile_check(&p));
 p.count=SWEET_FS_PROFILE_MAX+1;assert(sweet_fs_profile_check(&p));
 p.count=0;assert(sweet_fs_profile_check(&p));
 /* Wrong device id fails and leaves the reset asserted. */
 init(&m);m.id=0x2032;p.count=profile(buf);
 assert(sweet_fs1815_prepare(&a,&io,&p));assert(m.asserted&&!a.prepared);
 /* An IC that never reports CHIPINI done fails the same way. */
 init(&m);m.fail_init=1;p.count=profile(buf);
 assert(sweet_fs1815_prepare(&a,&io,&p));assert(m.asserted&&!a.prepared);
 /* Exactly the maximum number of records is accepted. */
 init(&m);
 rec(buf,0x14,0,15,0x1234);
 for(unsigned i=1;i<SWEET_FS_PROFILE_MAX;i++)rec(buf+4*i,0x18,0,15,(uint16_t)i);
 p.count=SWEET_FS_PROFILE_MAX;assert(!sweet_fs_profile_check(&p));
 assert(!sweet_fs1815_prepare(&a,&io,&p));assert(a.prepared);
 printf("PASS: FS1815 profile/init/start/stop and fault handling (%u writes)\n",m.writes);
 return 0;
}
