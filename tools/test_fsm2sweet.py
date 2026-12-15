#!/usr/bin/env python3
"""Host test for tools/fsm2sweet.py against a synthetic fs1815.fsm."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fsm2sweet as f


def entry(addr, pos, length, value):
    return addr | pos << 8 | length << 12 | value << 16


def build(addr=0x34, scene_entries=None, common_entries=None, bad_crc=False):
    if common_entries is None:
        common_entries = [entry(0x11, 0, 15, 0x008f), entry(0x00, 0xf, 1, 10)]
    spk = struct.pack('<H', 3) + struct.pack('<HHH', 10, 5, 0)
    common = struct.pack('<H', len(common_entries)) + b''.join(
        struct.pack('<I', e) for e in common_entries)
    if scene_entries is None:
        scene_entries = [(1, entry(0x18, 0, 15, 0x1111)),
                         (2, entry(0x18, 0, 15, 0x2222))]
    scenes = struct.pack('<H', len(scene_entries)) + b''.join(
        struct.pack('<HI', mask, e) for mask, e in scene_entries)
    blobs = [spk, common, scenes]
    index = struct.pack('<HH', 12, f.DSC_SPK_INFO)
    index += struct.pack('<HH', 12 + len(spk), f.DSC_REG_COMMON)
    index += struct.pack('<HH', 12 + len(spk) + len(common), f.DSC_REG_SCENES)
    dev = struct.pack('<H8s8sIHHHHHHHHH', 0x8001, b'k6a', b'xiaomi', 0, 0, 0,
                      3, 0, addr, 0x1200, 1, 1, 0) + index
    payload = dev + b''.join(blobs)
    body = struct.pack('<H8s8sIHH', 1, b'xiaomi', b'fs1815', 0, 28 + 4 + len(payload), 0) + \
        struct.pack('<H', 1) + struct.pack('<HH', 28 + 4, f.DSC_DEV_INFO) + payload
    assert len(body) == 28 + 4 + len(payload)
    crc = f.crc16(body[26:])
    body = body[:24] + struct.pack('<H', crc ^ (1 if bad_crc else 0)) + body[26:]
    return body


def reject(fn, what):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError('accepted %s' % what)


def main():
    data = build()
    assert f.crc16(b'123456789') == 0xbb3d, 'CRC-16/ARC check value'
    devs = f.parse(data)
    assert len(devs) == 1 and devs[0]['addr'] == 0x34
    assert devs[0]['project'] == 'k6a' and devs[0]['customer'] == 'xiaomi'

    music = f.convert(data, 0x34, 'music')
    assert music == [entry(0x14, 0, 15, 10), entry(0x11, 0, 15, 0x008f),
                     entry(0x00, 0xf, 1, 10), entry(0x18, 0, 15, 0x1111)], music
    voice = f.convert(data, 0x34, 'voice')
    assert voice[-1] == entry(0x18, 0, 15, 0x2222), voice

    reject(lambda: f.convert(data, 0x35, 'music'), 'an unknown address')
    reject(lambda: f.parse(build(bad_crc=True)), 'a bad CRC')
    reject(lambda: f.parse(data[:-2]), 'a truncated file')
    reject(lambda: f.convert(build(common_entries=[entry(0x01, 0, 15, 0)]),0x34,'music'),
           'a write to the device-id register')
    reject(lambda: f.convert(build(common_entries=[entry(0x14, 0xf, 1, 51)]),0x34,'music'),
           'a delay above the limit')
    reject(lambda: f.convert(build(common_entries=[entry(0x14, 0xf, 2, 0x8000)]),0x34,'music'),
           'a wait field wider than 8 bits')
    reject(lambda: f.convert(build(common_entries=[entry(0x14, 1, 15, 0)]),0x34,'music'),
           'a misaligned full write')
    reject(lambda: f.convert(build(common_entries=[], scene_entries=[]),0x34,'music'), 'a table with no records')

    # The scene mask selects only matching entries and SPKCOEF is always first.
    only_voice = f.convert(build(scene_entries=[(2, entry(0x18, 0, 15, 0x2222))]), 0x34, 'music')
    assert only_voice == [entry(0x14, 0, 15, 10), entry(0x11, 0, 15, 0x008f),
                          entry(0x00, 0xf, 1, 10)], only_voice

    # The kernel driver and the converter must agree on the record limit.
    assert f.PROFILE_MAX == 256
    print('PASS: fs1815.fsm parse, CRC, device lookup, scene masks and record checks')
    return 0


if __name__ == '__main__':
    sys.exit(main())
