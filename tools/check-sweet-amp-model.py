#!/usr/bin/env python3
"""Keep the kernel's tested amplifier model identical to the portable model."""
from pathlib import Path
import re
root=Path(__file__).resolve().parents[1]

def section(patch,name):
 part=patch.split('diff --git a/bsd/dev/'+name+' b/bsd/dev/'+name+'\n',1)[1].split('\ndiff --git',1)[0]
 return part

def added(patch,name):
 part=section(patch,name)
 return '\n'.join(line[1:] for line in part.splitlines() if line.startswith('+') and not line.startswith('+++'))+'\n'

def apply_hunks(base,part):
 """Apply the patch section's hunks to one file's text (enough for the ABI header)."""
 out=[];lines=base.splitlines(True);pos=0
 for m in re.finditer(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@.*\n(.*?)(?=^@@ |\Z)',part,re.M|re.S):
  start=int(m.group(1))-1
  out+=lines[pos:start];pos=start
  for line in m.group(5).splitlines(True):
   if line.startswith(' '):out.append(line[1:]);pos+=1
   elif line.startswith('-'):pos+=1
   elif line.startswith('+'):out.append(line[1:])
  assert pos<=len(lines)
 out+=lines[pos:]
 return ''.join(out)

patch=(root/'xnu/patches/0214-sweet-speaker-amp-control.patch').read_text()
for name in ['sweet_aw2032.c','sweet_aw2032.h']:
 actual=added(patch,name)
 expected=(root/'userspace/adsp'/name).read_text()
 if name.endswith('.c'):expected=expected.replace('#include <string.h>','#ifdef KERNEL\n#include <sys/systm.h>\n#else\n#include <string.h>\n#endif')
 else:expected=expected.replace('#include <stddef.h>\n#include <stdint.h>','#ifdef KERNEL\n#include <sys/types.h>\n#else\n#include <stddef.h>\n#include <stdint.h>\n#endif')
 assert actual==expected,name+' kernel/portable source drift'

# 0250 raises SWEET_AMP_PROFILE_MAX for the FS1815 common+scene tables and adds the
# FourSemi model; the header must be the 0214 version with exactly that change.
fs=(root/'xnu/patches/0250-sweet-k6a-fs1815-amp.patch').read_text()
header=apply_hunks(added(patch,'sweet_amp_ctl.h'),section(fs,'sweet_amp_ctl.h'))
assert header==(root/'userspace/adsp/sweet_amp_ctl.h').read_text(),'sweet_amp_ctl.h kernel/portable drift'
for name in ['sweet_fs1815.c','sweet_fs1815.h']:
 actual=added(fs,name)
 assert actual==(root/'userspace/adsp'/name).read_text(),name+' kernel/portable source drift'
print('PASS: kernel amplifier model and ABI match the portable tested sources')

patch=(root/'xnu/patches/0215-sweet-coreaudio-pcm-ring.patch').read_text()
name='sweet_pcm_ring.h'
actual=added(patch,name)
assert actual==(root/'userspace/adsp'/name).read_text(),'kernel/portable PCM ring drift'
print('PASS: kernel PCM ring matches the portable tested source')
