#!/usr/bin/env python3
"""Repair vendor IKCONFIG provenance and verify diagnostics in the boot payload."""
import argparse
import hashlib
from pathlib import Path
import re
import sys
import zlib

REQUIRED = ('PSTORE', 'PSTORE_RAM', 'PSTORE_CONSOLE', 'PSTORE_PMSG')


def patch_ikconfig(root):
    path = Path(root) / 'kernel/Makefile'
    text = path.read_text()
    # This vendor tree embeds an unrelated defconfig, not the compiled config.
    pattern = r'(?m)^(\$\(obj\)/config_data\.gz:) [^\n]+ FORCE$'
    matches = re.findall(pattern, text)
    if len(matches) != 1:
        raise ValueError('Expected exactly one IKCONFIG gzip prerequisite')
    text = re.sub(pattern, lambda m: m[1] + ' $(KCONFIG_CONFIG) FORCE', text)
    path.write_text(text)


def verify(image, resolved=None):
    if image.startswith(b'\x1f\x8b'):
        image = zlib.decompress(image, 31)  # Image.gz-dtb has trailing DTBs.
    if image.count(b'IKCFG_ST') != 1:
        raise ValueError('Expected exactly one embedded IKCONFIG')
    data = image.split(b'IKCFG_ST', 1)[1]
    decoder = zlib.decompressobj(31)
    config = decoder.decompress(data).decode()
    if not decoder.eof or not decoder.unused_data.startswith(b'IKCFG_ED'):
        raise ValueError('Truncated or invalid embedded IKCONFIG')
    lines = config.splitlines()
    for symbol in REQUIRED:
        if lines.count(f'CONFIG_{symbol}=y') != 1:
            raise ValueError(f'Boot kernel lacks built-in CONFIG_{symbol}=y')
    if resolved is not None and config != resolved:
        raise ValueError('Embedded IKCONFIG and resolved .config differ')
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--patch-ikconfig', type=Path)
    parser.add_argument('--kernel', type=Path)
    parser.add_argument('--config', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        if args.patch_ikconfig:
            patch_ikconfig(args.patch_ikconfig)
            print('IKCONFIG now embeds $(KCONFIG_CONFIG), not a vendor defconfig')
        elif args.kernel:
            image = args.kernel.read_bytes()
            config = verify(image, args.config.read_text() if args.config else None)
            if args.output:
                args.output.write_text(config)
            print(f'PASS: boot kernel {args.kernel} sha256={hashlib.sha256(image).hexdigest()}')
            print('\n'.join(f'CONFIG_{s}=y' for s in REQUIRED))
            if args.config:
                print('PASS: embedded IKCONFIG equals resolved .config byte-for-byte')
        else:
            parser.error('provide --patch-ikconfig or --kernel')
    except (ValueError, OSError, zlib.error, UnicodeError) as error:
        print(f'::error::{error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
