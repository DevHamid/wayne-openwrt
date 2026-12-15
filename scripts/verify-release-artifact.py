#!/usr/bin/env python3
"""Open a WAYNEUP1 sysupgrade.bin and report what is actually inside it.

A green CI run is not a release: the workflow can assemble a tree that lacks the
pinned app or the patched kernel. This gate opens the published artifact itself
and prints the facts a release note must carry:

  * the container header (version, boot/rootfs sizes) and both payload sha256s,
  * /etc/wayne-kernel-source.txt (the kernel ref/sha the image was built from),
  * /etc/wayne-build.json (source_run, repository_commit, kernel_source),
  * the installed luci-app-wayne-modemmanager version, read from the image's own
    package database (opkg status on 24.10, apk installed db on 25.12),
  * the helpers the modem pages depend on (diag-reader, crash guard, quiesce,
    radio boot re-apply),
  * the strings the shipped frontend bundle must contain.

Exit status is 0 only when every requested expectation holds, so it can be used
as a publish gate:

  verify-release-artifact.py --bin wayne-sysupgrade.bin \\
      --expect-kernel-ref fix/ipa-ssr-panic --expect-app 1.3.6-r1 \\
      --expect-source-run 49626975796
"""
import argparse
import hashlib
import io
import json
import struct
import sys
import tarfile
import tempfile
from pathlib import Path

MAGIC = b'WAYNEUP1'
HEADER = struct.Struct('<8sIIII64s64s')

REQUIRED_FILES = (
    'etc/init.d/diag-reader',
    'usr/lib/wayne/wayne-modem-guard',
    'usr/lib/wayne/wayne-modem-quiesce.sh',
    'usr/lib/wayne/wayne-radio-boot',
)
BUNDLE_STRINGS = ('fadeSlide', 'Keep band/mode', 'reapply_boot')


def parse_header(blob):
    if len(blob) < HEADER.size:
        raise SystemExit('artifact shorter than the WAYNEUP1 header')
    magic, version, boot_size, rootfs_size, reserved, boot_sha, rootfs_sha = \
        HEADER.unpack_from(blob, 0)
    if magic != MAGIC:
        raise SystemExit(f'bad magic {magic!r}, expected {MAGIC!r}')
    if reserved != 0:
        raise SystemExit('nonzero reserved header field')
    want = HEADER.size + boot_size + rootfs_size
    if want != len(blob):
        raise SystemExit(f'container length {len(blob)} != header total {want}')
    boot = blob[HEADER.size:HEADER.size + boot_size]
    rootfs = blob[HEADER.size + boot_size:]
    for name, payload, declared in (('boot.img', boot, boot_sha),
                                    ('rootfs.tar.gz', rootfs, rootfs_sha)):
        actual = hashlib.sha256(payload).hexdigest()
        if actual != declared.decode():
            raise SystemExit(f'{name} sha256 {actual} != header {declared.decode()}')
    return {'version': version, 'boot_size': boot_size,
            'rootfs_size': rootfs_size,
            'boot_sha256': boot_sha.decode(),
            'rootfs_sha256': rootfs_sha.decode()}, boot, rootfs


def installed_app_version(root):
    """Version of luci-app-wayne-modemmanager from the image's own DB."""
    status = root / 'usr/lib/opkg/status'
    if status.is_file():
        for paragraph in status.read_text().split('\n\n'):
            fields = dict(line.split(': ', 1) for line in paragraph.splitlines()
                          if ': ' in line and not line.startswith(' '))
            if fields.get('Package') == 'luci-app-wayne-modemmanager':
                return fields.get('Version'), 'opkg'
    db = root / 'lib/apk/db/installed'
    if db.is_file():
        for block in db.read_text().strip().split('\n\n'):
            fields = {}
            for line in block.splitlines():
                if len(line) > 1 and line[1] == ':' and line[0] not in fields:
                    fields[line[0]] = line[2:]
            if fields.get('P') == 'luci-app-wayne-modemmanager':
                return fields.get('V'), 'apk'
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bin', type=Path, required=True)
    ap.add_argument('--expect-kernel-ref', default='')
    ap.add_argument('--expect-app', default='')
    ap.add_argument('--expect-source-run', default='')
    args = ap.parse_args()

    blob = args.bin.read_bytes()
    header, _boot, rootfs = parse_header(blob)
    report = {'artifact': str(args.bin), 'size': len(blob), 'header': header}

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / 'root'
        root.mkdir()
        with tarfile.open(fileobj=io.BytesIO(rootfs), mode='r:gz') as tar:
            tar.extractall(root, filter='tar')

        ks = root / 'etc/wayne-kernel-source.txt'
        kernel_source = ks.read_text().strip() if ks.is_file() else None
        report['kernel_source'] = kernel_source
        ref = ''
        if kernel_source:
            first = kernel_source.splitlines()[0]
            ref = first[len('ref='):] if first.startswith('ref=') else ''

        build_json = root / 'etc/wayne-build.json'
        build = json.loads(build_json.read_text()) if build_json.is_file() else {}
        report['build'] = {k: build.get(k) for k in
                           ('rootfs', 'source_run', 'repository_commit',
                            'kernel_banner', 'kernel_source', 'kernel_sha256')}

        version, db = installed_app_version(root)
        report['app'] = {'version': version, 'database': db}

        report['files'] = {name: (root / name).is_file() for name in REQUIRED_FILES}

        bundle = root / 'www/luci-static/resources/wayne-dash/app.js'
        if not bundle.is_file():
            bundle = root / 'www/luci-static/resources/view/wayne/modem.js'
        text = bundle.read_text(errors='replace') if bundle.is_file() else ''
        report['bundle'] = {'path': str(bundle.relative_to(root)) if bundle.is_file() else None,
                            'size': len(text),
                            'strings': {s: text.count(s) for s in BUNDLE_STRINGS}}

    print(json.dumps(report, indent=2))

    failures = []
    if args.expect_kernel_ref and ref != args.expect_kernel_ref:
        failures.append(f'kernel ref {ref!r} != expected {args.expect_kernel_ref!r}')
    if args.expect_app and version != args.expect_app:
        failures.append(f'app version {version!r} != expected {args.expect_app!r}')
    run = (report['build'] or {}).get('source_run')
    if args.expect_source_run and str(run) != args.expect_source_run:
        failures.append(f'source_run {run!r} != expected {args.expect_source_run!r}')
    for name, present in report['files'].items():
        if not present:
            failures.append(f'missing {name}')
    for s, count in report['bundle']['strings'].items():
        if not count:
            failures.append(f'bundle lacks {s!r}')
    if failures:
        print('\n'.join('FAIL: ' + f for f in failures), file=sys.stderr)
        return 1
    print('RESULT ok')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
