#!/usr/bin/env python3
"""Convert a FourSemi fs1815.fsm preset into the records the kernel FS1815 model replays.

The firmware file that Android's vendor_qcom_opensource_audio-kernel loads for this part
(fs1815.c: FSM_FW_NAME "fs1815.fsm") contains a packed preset file. This tool verifies its
CRC16, finds the device entry for the amplifier's I2C address, and emits the SPKCOEF value
(fsm SPK_INFO temperature coefficient), the common register table and the chosen scene's
register table as 4-byte entries:

    uint32 addr:8, pos:4, len:4; uint32 value:16   (little endian, fsm-dev.h reg_unit)

pos=0xF,len=1 is a delay in ms and pos=0xF,len=2 a wait-for-bitfield operation, exactly as
fsm_core.c's fsm_reg_update_bits/fsm_reg_case interpret them. The kernel applies the
REVID 0x0011 field remapping itself (fs1815_regs_compat_v1), so the output is independent
of the chip revision.

The result is the 4-byte record payload of SWEET_AMP_LOAD (sweet_amp_ctl.h); no vendor
values are stored in git. The file itself stays on the device.

  tools/fsm2sweet.py fs1815.fsm --addr 0x34 --scene music -o fs1815-top-music.reg
  tools/fsm2sweet.py fs1815.fsm --list
"""
import argparse
import struct
import sys

HDR = struct.Struct('<H8s8sIHHH')          # preset_header, packed: 28 bytes
INDEX = struct.Struct('<HH')               # fsm_index: offset, type
DEV = struct.Struct('<H8s8sIHHHHHHHHH')     # dev_list, packed: 40 bytes, then index[]
REG = struct.Struct('<I')                  # reg_unit, bitfields in host (little-endian) order

DSC_DEV_INFO, DSC_SPK_INFO, DSC_REG_COMMON, DSC_REG_SCENES = 0, 1, 2, 3
SCENES = {'music': 1 << 0, 'voice': 1 << 1, 'voip': 1 << 2, 'ring': 1 << 3,
          'rcv': 1 << 15}
SPK_TEMPR_COEF = 1
PROFILE_MAX = 256
DELAY_MAX_MS = 50
# Registers a preset must never write: identity, status, init, OTP key/trim.
FORBIDDEN = {0x00, 0x01, 0x02, 0x03, 0x04, 0x07, 0x0e, 0x1f}


def crc16(data):
    """fsm_core.c fsm_calc_checksum: CRC-16/IBM over little-endian words, init 0."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def entry(addr, pos, length, value):
    return addr | pos << 8 | length << 12 | value << 16


def parse(data):
    """Validate the preset and return (devices, common, scenes, spk_info) structures."""
    if len(data) < HDR.size:
        raise ValueError('shorter than the preset header')
    version, customer, project, _, size, checksum, ndev = HDR.unpack_from(data)
    if size != len(data):
        raise ValueError('header size %d != file size %d' % (size, len(data)))
    if ndev == 0 or ndev > 64:
        raise ValueError('implausible device count %d' % ndev)
    if HDR.size + ndev * INDEX.size > len(data):
        raise ValueError('index table outside the file')
    tail = data[HDR.size - 2:]           # from hdr.ndev to the end
    if len(tail) % 2 or crc16(tail) != checksum:
        raise ValueError('CRC16 mismatch (header %#06x)' % checksum)
    devices = []
    for i in range(ndev):
        off, kind = INDEX.unpack_from(data, HDR.size + i * INDEX.size)
        if kind != DSC_DEV_INFO:
            continue
        if off + DEV.size > len(data):
            raise ValueError('device entry %d outside the file' % i)
        (preset_ver, proj, cust, _, _, _, count, bus, addr, dev_type,
         npreset, reg_scenes, eq_scenes) = DEV.unpack_from(data, off)
        if not preset_ver & 0x8000:
            raise ValueError('device %#x: preset version %#04x lacks bit 15' % (addr, preset_ver))
        if count == 0 or off + DEV.size + count * INDEX.size > len(data):
            raise ValueError('device %#x: index table outside the file' % addr)
        devices.append({'version': version, 'project': proj.rstrip(b'\0').decode('latin-1'),
                        'customer': cust.rstrip(b'\0').decode('latin-1'),
                        'addr': addr, 'bus': bus, 'type': dev_type, 'npreset': npreset,
                        'reg_scenes': reg_scenes, 'eq_scenes': eq_scenes,
                        'index': off + DEV.size, 'count': count})
    if not devices:
        raise ValueError('no device entry')
    return devices


def data_list(data, dev, kind):
    """fsm_get_data_list: offset is relative to the start of the device index array."""
    base = dev['index']
    for i in range(dev['count']):
        off, typ = INDEX.unpack_from(data, base + i * INDEX.size)
        if typ == kind:
            at = base + off
            if at + 2 > len(data):
                raise ValueError('data list %d outside the file' % kind)
            return at
    return None


def reg_units(data, at, count):
    out = []
    for i in range(count):
        off = at + 2 + i * REG.size
        if off + REG.size > len(data):
            raise ValueError('register entry %d outside the file' % i)
        out.append(REG.unpack_from(data, off)[0])
    return out


def records_for(data, dev, scene_mask):
    records = []
    spk = data_list(data, dev, DSC_SPK_INFO)
    if spk is None:
        raise ValueError('device %#x has no SPK_INFO' % dev['addr'])
    (length,) = struct.unpack_from('<H', data, spk)
    if length <= SPK_TEMPR_COEF or spk + 2 + (SPK_TEMPR_COEF + 1) * 2 > len(data):
        raise ValueError('SPK_INFO too short for the temperature coefficient')
    (tcoef,) = struct.unpack_from('<H', data, spk + 2 + SPK_TEMPR_COEF * 2)
    if tcoef > 0x7fff:
        raise ValueError('implausible temperature coefficient %#06x' % tcoef)
    records.append(entry(0x14, 0, 15, (tcoef << 1) & 0xffff))

    common = data_list(data, dev, DSC_REG_COMMON)
    if common is not None:
        (count,) = struct.unpack_from('<H', data, common)
        if count > PROFILE_MAX:
            raise ValueError('common table too long (%d)' % count)
        records += reg_units(data, common, count)

    scenes = data_list(data, dev, DSC_REG_SCENES)
    if scenes is not None:
        (count,) = struct.unpack_from('<H', data, scenes)
        if count > PROFILE_MAX:
            raise ValueError('scene table too long (%d)' % count)
        for i in range(count):
            off = scenes + 2 + i * (2 + REG.size)
            if off + 2 + REG.size > len(data):
                raise ValueError('scene entry %d outside the file' % i)
            (mask,) = struct.unpack_from('<H', data, off)
            if mask & scene_mask:
                records.append(REG.unpack_from(data, off + 2)[0])
    if len(records) > PROFILE_MAX:
        raise ValueError('%d records exceed the driver limit %d' % (len(records), PROFILE_MAX))
    if len(records) < 2:
        raise ValueError('empty common/scene tables for %#x' % dev['addr'])
    for e in records:
        check_entry(e)
    return records


def check_entry(e):
    addr, pos, length, value = e & 0xff, (e >> 8) & 0xf, (e >> 12) & 0xf, e >> 16
    if pos == 0xf:
        if length == 1:
            if value > DELAY_MAX_MS:
                raise ValueError('delay %d ms exceeds %d' % (value, DELAY_MAX_MS))
        elif length == 2:
            if (value >> 12) & 0xf > 7:
                raise ValueError('wait field wider than 8 bits')
        else:
            raise ValueError('unknown special operation pos=15 len=%d' % length)
        return
    if addr in FORBIDDEN:
        raise ValueError('preset writes reserved register %#04x' % addr)
    if pos + length > 15 or (length == 15 and pos):
        raise ValueError('bad field pos=%d len=%d at %#04x' % (pos, length, addr))


def convert(data, addr, scene):
    devices = parse(data)
    chosen = [d for d in devices if d['addr'] == addr]
    if not chosen:
        raise ValueError('no device entry for address %#x (have %s)' %
                         (addr, ', '.join('%#x' % d['addr'] for d in devices)))
    return records_for(data, chosen[0], SCENES[scene])


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('firmware')
    ap.add_argument('--addr', type=lambda s: int(s, 0), default=0x34,
                    help='I2C address of the amplifier (0x34 TOP, 0x35 BOT)')
    ap.add_argument('--scene', choices=sorted(SCENES), default='music')
    ap.add_argument('--list', action='store_true', help='list devices/scenes and exit')
    ap.add_argument('-o', '--output', help='write the raw 4-byte records here')
    ap.add_argument('--text', action='store_true', help='print records instead of a binary summary')
    a = ap.parse_args(argv)
    data = open(a.firmware, 'rb').read()
    try:
        devices = parse(data)
        if a.list:
            for d in devices:
                print('addr %#04x bus %d type %#06x project %s customer %s scenes reg=%#06x eq=%#06x'
                      % (d['addr'], d['bus'], d['type'], d['project'], d['customer'],
                         d['reg_scenes'], d['eq_scenes']))
            print('scenes: ' + ', '.join(sorted(SCENES)))
            return 0
        records = convert(data, a.addr, a.scene)
    except (ValueError, OSError) as e:
        print('fsm2sweet: %s' % e, file=sys.stderr)
        return 1
    payload = b''.join(struct.pack('<I', e) for e in records)
    if a.output:
        with open(a.output, 'wb') as f:
            f.write(payload)
        print('fsm2sweet: %d records (%d bytes) -> %s' % (len(records), len(payload), a.output),
              file=sys.stderr)
    if a.text or not a.output:
        for e in records:
            print('%#04x pos %2d len %2d value %#06x' % (e & 0xff, (e >> 8) & 0xf,
                                                         (e >> 12) & 0xf, e >> 16))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
