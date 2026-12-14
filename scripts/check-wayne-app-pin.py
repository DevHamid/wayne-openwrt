#!/usr/bin/env python3
"""Gate: the Wayne modem app this ROM pins is the one the feed serves.

assemble-2512.py only ever sees the URL it was given, so a stale pin (the r1
build, which still carried the mock-series app.js) would sail through every
offline test. This gate closes that hole by comparing the pin against the
feed's own indexes:

  * the pinned URL resolves and its sha256 equals WAYNE_APP_SHA256;
  * the payload is the native aarch64_generic APK at WAYNE_APP_VERSION and
    declares no kmod dependency (the vendor 4.19 kernel has none to offer);
  * the 25.12 APK lane index and the 24.10 opkg index both list the merged
    package, at the pinned version, so both images can install it.

Usage:
  python3 scripts/check-wayne-app-pin.py --apk /path/to/apk.static
"""
import argparse
import gzip
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location(
    'wayne_assembly_2512', HERE / 'assemble-2512.py')
assert spec is not None and spec.loader is not None
assembly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembly)
common = assembly.a

FEED = 'https://raw.githubusercontent.com/DevHamid/wayne-opkg-feed/master/'
LANE_INDEX = FEED + 'apk/25.12/aarch64_generic/packages.adb'
OPKG_INDEX = FEED + 'aarch64_generic/Packages.gz'


def fetch(url):
    """Fetch a URL the same way the assembler does, with a curl fallback.

    Some sandboxes terminate urllib's TLS handshake to raw.githubusercontent
    while curl succeeds; the assembler's own fetch is tried first so this gate
    exercises the same path the build uses.
    """
    try:
        return common.fetch(url)
    except Exception:
        return subprocess.check_output(['curl', '-fsSL', url])


def adbdump(apk, payload):
    return json.loads(subprocess.check_output(
        [str(apk), '--allow-untrusted', 'adbdump', '--format', 'json', str(payload)],
        text=True))


def package_fields(text):
    block = []
    for line in text.splitlines() + ['']:
        if not line.strip():
            if block:
                yield {k.strip(): v.strip() for k, v in
                       (row.split(':', 1) for row in block if ':' in row)}
                block = []
            continue
        block.append(line)


def check_pin(apk, temp):
    payload = fetch(assembly.WAYNE_APP_URL)
    digest = common.digest(payload)
    assert digest == assembly.WAYNE_APP_SHA256, (
        f'pinned sha256 {assembly.WAYNE_APP_SHA256} != fetched {digest}')
    path = temp / (assembly.WAYNE_APP_NAME + '-' + assembly.WAYNE_APP_VERSION + '.apk')
    path.write_bytes(payload)
    info = adbdump(apk, path)['info']
    assert info['name'] == assembly.WAYNE_APP_NAME, info['name']
    assert info['version'] == assembly.WAYNE_APP_VERSION, info['version']
    assert info['arch'] == 'aarch64_generic', info['arch']
    kmods = [dep for dep in info['depends'] if dep.split('=')[0].startswith('kmod-')]
    assert not kmods, 'pinned app needs kernel modules this image cannot supply: ' + ', '.join(kmods)
    print(f'pin OK: {info["name"]} {info["version"]} {info["arch"]} '
          f'sha256={digest[:12]}… {len(payload)} B')
    return len(payload)


def check_apk_lane(apk, size, temp):
    index = temp / 'lane.adb'
    index.write_bytes(fetch(LANE_INDEX))
    listed = {p['name']: p for p in adbdump(apk, index)['packages']}
    entry = listed.get(assembly.WAYNE_APP_NAME)
    assert entry, 'the 25.12 APK lane index does not list ' + assembly.WAYNE_APP_NAME
    assert entry['version'] == assembly.WAYNE_APP_VERSION, (
        f'lane index serves {entry["version"]}, the ROM pins '
        f'{assembly.WAYNE_APP_VERSION} — the pin is stale')
    assert entry['file-size'] == size, (
        f'lane index file-size {entry["file-size"]} != pinned payload {size}')
    print(f'25.12 lane index OK: {entry["name"]} {entry["version"]} {entry["file-size"]} B')


def check_opkg_index():
    text = gzip.decompress(fetch(OPKG_INDEX)).decode()
    entry = next((p for p in package_fields(text)
                  if p.get('Package') == assembly.WAYNE_APP_NAME), None)
    assert entry, 'the 24.10 opkg index does not list ' + assembly.WAYNE_APP_NAME
    assert entry['Version'] == assembly.WAYNE_APP_VERSION, (
        f'opkg index serves {entry["Version"]}, the ROM pins '
        f'{assembly.WAYNE_APP_VERSION} — the pin is stale')
    kmods = [dep.strip() for dep in entry['Depends'].split(',')
             if dep.strip().startswith('kmod-')]
    assert not kmods, 'opkg index package needs kernel modules: ' + ', '.join(kmods)
    assert entry['Architecture'] == 'aarch64_generic', entry['Architecture']
    print(f'24.10 opkg index OK: {entry["Package"]} {entry["Version"]} '
          f'{entry["Architecture"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apk', type=Path, required=True,
                        help='apk-tools 3.x host executable')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='wayne-app-pin-') as raw:
        temp = Path(raw)
        size = check_pin(args.apk, temp)
        check_apk_lane(args.apk, size, temp)
        check_opkg_index()
    print('RESULT ok')
    return 0


if __name__ == '__main__':
    sys.exit(main())
