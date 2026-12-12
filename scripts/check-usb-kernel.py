#!/usr/bin/env python3
"""Fail closed on missing built-in USB-root support in a release's real kernel."""
import argparse
import gzip
from pathlib import Path
import zlib


def extract_config(kernel):
    # Image.gz-dtb: gzip member followed by raw vendor DTBs.
    if kernel.startswith(b'\x1f\x8b'):
        kernel = zlib.decompressobj(31).decompress(kernel)
    begin = kernel.find(b'IKCFG_ST')
    end = kernel.find(b'IKCFG_ED', begin + 8)
    if begin < 0 or end < 0:
        raise ValueError('embedded IKCONFIG missing; cannot certify pre-root drivers')
    return gzip.decompress(kernel[begin + 8:end]).decode()


def gate(config, requirements):
    lines = set(config.splitlines())
    missing = [s for s in requirements.splitlines() if s.startswith('CONFIG_') and s not in lines]
    if missing:
        raise ValueError('USB kernel requirements unmet: ' + ', '.join(missing))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kernel', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    config = extract_config(args.kernel.read_bytes())
    args.output.write_text(config)
    gate(config, (Path(__file__).resolve().parents[1] / 'usb-boot/kernel.config').read_text())
    print('PASS: embedded effective kernel config meets USB-root built-in requirements')


if __name__ == '__main__':
    main()
