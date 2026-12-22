#!/usr/bin/env python3
"""Fail if a packed rootfs archive carries non-root ownership.

ModemManager refuses to execute any helper in /usr/lib/ModemManager/connection.d
that it does not consider root-owned:

    Cannot run connection status report operation from
    /usr/lib/ModemManager/connection.d/10-report-down: File '...' not owned by root

The managed ModemManager ipk is compiled by the SDK on a CI runner, so its payload
records the build user's ids (1001:1001) instead of root. The build therefore packs
the rootfs with --owner=0 --group=0 --numeric-owner; this gate proves the archive
really carries root:root for every entry, so the defect cannot ship silently again.
"""
import sys
import tarfile


def offenders(path):
    bad = []
    with tarfile.open(path, 'r:gz') as tar:
        for member in tar:
            if member.uid or member.gid:
                bad.append(f'{member.name}:{member.uid}:{member.gid}')
    return bad


def main():
    if len(sys.argv) != 2:
        raise SystemExit('usage: check-archive-ownership.py <rootfs.tar.gz>')
    bad = offenders(sys.argv[1])
    if bad:
        raise SystemExit('non-root ownership in archive: ' + ', '.join(bad[:10]))
    print('PASS: every archive entry is root:root')


if __name__ == '__main__':
    main()
