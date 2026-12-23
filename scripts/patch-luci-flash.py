#!/usr/bin/env python3
"""Route the LuCI firmware page through the detached Wayne launcher.

rpcd SIGKILLs the sysupgrade child started by LuCI's flash page when its exec
timeout expires or the browser request goes away, so the install dies mid-way
and nothing is flashed. The page is rewritten to call /usr/sbin/wayne-web-flash,
which detaches the real sysupgrade and returns immediately. --test,
--list-backup and --restore-backup stay on /sbin/sysupgrade: they are short and
the page awaits their output.

Usage:
  patch-luci-flash.py ROOT            install (idempotent)
  patch-luci-flash.py ROOT --check    verify the installed rootfs
"""
import json
import sys
from pathlib import Path

VIEW = 'www/luci-static/resources/view/system/flash.js'
ACL = 'usr/share/rpcd/acl.d/luci-mod-system.json'
LAUNCHER = 'usr/sbin/wayne-web-flash'

OLD = "fs.exec('/sbin/sysupgrade',args);"
NEW = "fs.exec('/usr/sbin/wayne-web-flash',args);"

# The page builds the vector from keep/force/skip_orig/backup_pkgs, so these
# are the only combinations rpcd can ever see. Listed explicitly (LuCI style)
# plus one glob so a future checkbox cannot break flashing silently.
GRANTS = [
    '', ' -n', ' --force', ' --force -k', ' --force -u', ' --force -u -k',
    ' -k', ' -u', ' -u -k', ' -n --force',
]


def patch_view(source):
    if NEW in source:
        return source
    if source.count(OLD) != 1:
        raise ValueError('LuCI flash confirm contract changed: %d call sites'
                         % source.count(OLD))
    return source.replace(OLD, NEW)


def _acl_files(data):
    """25.12 (ImmortalWrt) ACLs are flat; 24.10 wraps them in "permissions"."""
    root = data['permissions'] if 'permissions' in data else data
    return root['luci-mod-system-flash']['write']['file']


def patch_acl(text):
    data = json.loads(text)
    files = _acl_files(data)
    for suffix in GRANTS:
        files['/usr/sbin/wayne-web-flash' + suffix + ' /tmp/firmware.bin'] = ['exec']
    files['/usr/sbin/wayne-web-flash *'] = ['exec']
    return json.dumps(data, indent='\t', sort_keys=False) + '\n'


def install(root):
    view = root / VIEW
    view.write_text(patch_view(view.read_text()))
    acl = root / ACL
    acl.write_text(patch_acl(acl.read_text()))


def check(root):
    view = (root / VIEW).read_text()
    assert NEW in view, 'LuCI flash page still calls sysupgrade directly'
    assert OLD not in view, 'LuCI flash page kept the racy call site'
    assert "fs.exec('/sbin/sysupgrade',['--test','/tmp/firmware.bin'])" in view, \
        'LuCI image check no longer runs synchronously'
    launcher = root / LAUNCHER
    assert launcher.is_file() and launcher.stat().st_mode & 0o111, \
        'web-flash launcher missing or not executable'
    files = _acl_files(json.loads((root / ACL).read_text()))
    assert '/usr/sbin/wayne-web-flash *' in files, 'web-flash exec grant missing'
    assert files['/usr/sbin/wayne-web-flash --force -u -k /tmp/firmware.bin'] == ['exec'], \
        'default LuCI vector not granted'


if __name__ == '__main__':
    root = Path(sys.argv[1])
    if '--check' in sys.argv[2:]:
        check(root)
        print('PASS: LuCI flash page routed through the detached launcher')
    else:
        install(root)
        print('PASS: installed detached LuCI flash launcher and ACL grants')
