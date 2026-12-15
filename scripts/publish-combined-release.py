#!/usr/bin/env python3
"""Publish the three Wayne lanes (24.10.4 opkg, 25.12.1 TESTBUILD apk, USB) on
ONE release page.

The lane workflows each own their own tag and asset names, so a combined page
cannot reuse those names: `wayne-sysupgrade.bin` exists in both lanes. This
script copies every release asset to a single tag under a lane prefix, one file
at a time (download -> upload -> delete), so the host never needs room for more
than the largest asset. It then reads the page back and verifies each asset's
size against the source release.

Nothing is rebuilt here: this only republishes artifacts that already passed
their own lane gate (see scripts/verify-release-artifact.py).

  publish-combined-release.py --tag wayne-24.10.4-25.12.1-usb-20261215 \\
      --target <commit> --notes-file notes.md \\
      --lane immortalwrt-24.10.4=testbuild-24.10.4-beta17 \\
      --lane immortalwrt-25.12.1-testbuild=testbuild-25.12.1-beta15 \\
      --lane usb=testbuild-24.10.4-beta17
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Assets every lane page must carry, and the suffix they keep on the combined
# page. USB-only names are matched per lane by the caller's --usb-prefix list.
LANE_ASSETS = ('wayne-sysupgrade.bin', 'wayne-openwrt-rom.zip',
               'rom-boot.img', 'rootfs.tar.gz', 'MANIFEST')
USB_ASSETS = ('boot-usb.img', 'rootfs-usb.img.xz', 'USB-SHA256SUMS',
              'USB-PROVENANCE.json', 'USB-BOOT.md', 'rootfs-usb.layout.json',
              'usb-kernel.config', 'usb-initramfs.cpio.gz')


def gh(*args, **kwargs):
    return subprocess.run(['gh', *args], check=True, text=True, **kwargs)


def release(repo, tag):
    out = gh('release', 'view', tag, '--repo', repo, '--json',
             'tagName,isPrerelease,assets', capture_output=True).stdout
    return json.loads(out)


def ensure_release(repo, tag, target, title, notes_file, prerelease):
    try:
        release(repo, tag)
        print(f'release {tag} exists; attaching assets')
        return
    except subprocess.CalledProcessError:
        pass
    gh('release', 'create', tag, '--repo', repo, '--target', target,
       '--title', title, '--notes-file', str(notes_file),
       *(['--prerelease'] if prerelease else []))
    print(f'created release {tag}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--repo', required=True)
    ap.add_argument('--tag', required=True)
    ap.add_argument('--target', required=True)
    ap.add_argument('--title', required=True)
    ap.add_argument('--notes-file', type=Path, required=True)
    ap.add_argument('--lane', action='append', default=[],
                    metavar='PREFIX=SOURCE_TAG')
    ap.add_argument('--usb', default='', metavar='SOURCE_TAG')
    ap.add_argument('--usb-prefix', default='usb')
    ap.add_argument('--public', action='store_true')
    args = ap.parse_args()

    ensure_release(args.repo, args.tag, args.target, args.title,
                   args.notes_file, not args.public)

    plan = []
    for lane in args.lane:
        prefix, _, source = lane.partition('=')
        if not source:
            raise SystemExit(f'--lane needs PREFIX=SOURCE_TAG, got {lane!r}')
        src = release(args.repo, source)
        names = {a['name']: a for a in src['assets']}
        missing = [n for n in LANE_ASSETS if n not in names]
        if missing:
            raise SystemExit(f'{source} is missing {missing}; not a complete lane')
        for name in LANE_ASSETS:
            plan.append((source, name, f'{prefix}-{name}'))
    if args.usb:
        src = release(args.repo, args.usb)
        names = {a['name']: a for a in src['assets']}
        missing = [n for n in USB_ASSETS if n not in names]
        if missing:
            raise SystemExit(f'{args.usb} is missing USB assets {missing}')
        for name in USB_ASSETS:
            plan.append((args.usb, name, f'{args.usb_prefix}-{name}'))

    digests = {}
    for source, name, published in plan:
        with tempfile.TemporaryDirectory(prefix='combined-rel-') as tmp:
            tmp = Path(tmp)
            gh('release', 'download', source, '--repo', args.repo,
               '--pattern', name, '--dir', str(tmp))
            staged = tmp / name
            if not staged.is_file():
                raise SystemExit(f'download of {name} from {source} produced nothing')
            renamed = tmp / published
            shutil.move(staged, renamed)
            size = renamed.stat().st_size
            digests[published] = hashlib.file_digest(renamed.open('rb'), 'sha256').hexdigest()
            gh('release', 'upload', args.tag, '--repo', args.repo, '--clobber',
               str(renamed))
            print(f'{published} <- {source}/{name} ({size} B)')
            # verify the page now carries the same byte count
            after = {a['name']: a for a in release(args.repo, args.tag)['assets']}
            if published not in after or after[published]['size'] != size:
                raise SystemExit(f'{published} did not land on {args.tag}')

    sums_text = ''.join(f'{digest}  {name}\n'
                        for name, digest in sorted(digests.items()))
    with tempfile.TemporaryDirectory(prefix='combined-sums-') as tmp:
        sums = Path(tmp) / 'SHA256SUMS'
        sums.write_text(sums_text)
        gh('release', 'upload', args.tag, '--repo', args.repo, '--clobber', str(sums))
    print(sums_text)

    final = release(args.repo, args.tag)
    print(json.dumps({'tag': final['tagName'],
                      'assets': sorted(a['name'] for a in final['assets'])}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
