#!/usr/bin/env python3
"""Compare Android v0 boot payloads without executing them or accessing devices."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import zlib


def digest(data):
    return hashlib.sha256(data).hexdigest()


def ramdisk_manifest(data):
    entries = {}
    offset = 0
    while offset < len(data):
        if data[offset:offset + 6] not in (b'070701', b'070702'):
            raise ValueError('Invalid newc header')
        fields = [int(data[offset + 6 + i * 8:offset + 14 + i * 8], 16)
                  for i in range(13)]
        name = data[offset + 110:offset + 109 + fields[11]].decode()
        offset = (offset + 110 + fields[11] + 3) & ~3
        payload = data[offset:offset + fields[6]]
        if len(payload) != fields[6]:
            raise ValueError('Truncated newc entry')
        offset = (offset + fields[6] + 3) & ~3
        if name == 'TRAILER!!!':
            return entries
        entries[name.removeprefix('./')] = {
            'mode': oct(fields[1]), 'bytes': len(payload), 'sha256': digest(payload)}
    raise ValueError('Missing newc trailer')


def inspect(path):
    data = path.read_bytes()
    if data[:8] != b'ANDROID!':
        raise ValueError('Not an Android boot image')
    fields = struct.unpack_from('<10I', data, 8)
    ks, ka, rs, ra, ss, sa, ta, page, version, osv = fields
    if version != 0 or ss or page not in (2048, 4096, 8192, 16384):
        raise ValueError('Only v0 images without a second stage are supported')
    align = lambda size: (size + page - 1) // page * page
    kernel = data[page:page + ks]
    ro = page + align(ks)
    ramdisk = data[ro:ro + rs]
    if len(kernel) != ks or len(ramdisk) != rs:
        raise ValueError('Truncated boot payload')
    image_id = hashlib.sha1()
    for payload in (kernel, ramdisk, b''):
        image_id.update(payload)
        image_id.update(struct.pack('<I', len(payload)))
    if image_id.digest() != data[576:596]:
        raise ValueError('Android boot image ID mismatch')
    decoder = zlib.decompressobj(31)
    image = decoder.decompress(kernel)
    if not decoder.eof:
        raise ValueError('Truncated gzip kernel')
    dtbs = decoder.unused_data
    start = image.find(b'IKCFG_ST')
    end = image.find(b'IKCFG_ED', start)
    config = gzip.decompress(image[start + 8:end]) if start >= 0 and end >= 0 else b''
    archive = gzip.decompress(ramdisk)
    return {
        'file_bytes': len(data), 'sha256': digest(data),
        'kernel_bytes': ks, 'kernel_sha256': digest(kernel),
        'image_bytes': len(image), 'image_sha256': digest(image),
        'dtb_bytes': len(dtbs), 'dtb_sha256': digest(dtbs),
        'config_sha256': digest(config),
        'ramdisk_bytes': rs, 'ramdisk_sha256': digest(ramdisk),
        'ramdisk_uncompressed_bytes': len(archive),
        'cmdline': (data[64:576].split(b'\0')[0] +
                    data[608:1632].split(b'\0')[0]).decode(),
        'header': dict(zip(('kernel_addr', 'ramdisk_addr', 'second_addr',
                            'tags_addr', 'pagesize', 'header_version', 'os_version'),
                           (ka, ra, sa, ta, page, version, osv))),
        'payload_end': ro + align(rs), 'android_image_id_valid': True,
        'ramdisk_manifest': ramdisk_manifest(archive),
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('good', type=Path)
    parser.add_argument('bad', type=Path)
    args = parser.parse_args()
    good, bad = inspect(args.good), inspect(args.bad)
    ga, ba = good.pop('ramdisk_manifest'), bad.pop('ramdisk_manifest')
    changed = {name: {'good': ga.get(name), 'bad': ba.get(name)}
               for name in sorted(ga.keys() | ba.keys()) if ga.get(name) != ba.get(name)}
    print(json.dumps({'good': good, 'bad': bad, 'changed_ramdisk_entries': changed,
                      'ramdisk_entry_counts': [len(ga), len(ba)]}, indent=2))
