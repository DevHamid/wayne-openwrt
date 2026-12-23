#!/usr/bin/env python3
"""Fail-closed, offline fresh-rootfs router gate; no device or network writes.

Assembly always runs the structural gate. --qemu additionally executes the
shipped aarch64 UCI parser against a disposable config copy, executes first-boot
scripts with the target shell/libraries under PRoot + qemu, and runs the legacy
iptables version command. This is packaging evidence, not a hardware boot test.
"""
import argparse
import importlib.util
import json
import os
import re
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile


def load_assembly():
    spec = importlib.util.spec_from_file_location('assembly', Path(__file__).with_name('assemble-2410.py'))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def config_sections(path):
    sections = []
    for line in path.read_text().splitlines():
        parts = shlex.split(line, comments=True)
        if not parts:
            continue
        if parts[0] == 'config' and len(parts) in (2, 3):
            sections.append({'type': parts[1], 'name': parts[2] if len(parts) == 3 else None,
                             'options': {}, 'lists': {}})
        elif parts[0] == 'option' and len(parts) == 3 and sections:
            sections[-1]['options'][parts[1]] = parts[2]
        elif parts[0] == 'list' and len(parts) == 3 and sections:
            sections[-1]['lists'].setdefault(parts[1], []).append(parts[2])
        else:
            raise AssertionError(f'Unexpected UCI syntax in {path}: {line}')
    return sections


def check_community_services(root):
    """Require the actual installed init/config, not just optional-app menus."""
    repo = Path(__file__).resolve().parents[1]
    for path in ('etc/init.d/adguardhome', 'etc/config/adguardhome',
                 'usr/lib/wayne/wayne-adguardhome',
                 'etc/uci-defaults/98-wayne-dockerd'):
        installed = root / path
        assert installed.read_bytes() == (repo / 'overlay-openwrt' / path).read_bytes(), \
            'Community service overlay not shipped: ' + path
        if not path.startswith('etc/config/'):
            assert os.access(installed, os.X_OK), 'Not executable: ' + path
            subprocess.run(['sh', '-n', str(installed)], check=True)
    for path in ('etc/init.d/dockerd', 'usr/bin/dockerd', 'usr/bin/AdGuardHome'):
        assert os.access(root / path, os.X_OK), 'Missing packaged service: ' + path
    assert os.readlink(root / 'etc/rc.d/S99dockerd') == '../init.d/dockerd'


def check_modem_services(root):
    """Gate the installed dbus override and the complete LuCI menu/view/ACL chain."""
    repo = Path(__file__).resolve().parents[1]
    load_assembly().complete_enabled_service_links(root, check=True)
    migration = 'etc/uci-defaults/11-wayne-radio-bootstrap'
    assert (root / migration).read_bytes() == (repo / 'overlay-openwrt' / migration).read_bytes(), \
        'Legacy S-only service migration not shipped'
    assert os.access(root / migration, os.X_OK), 'Radio bootstrap migration not executable'
    subprocess.run(['sh', '-n', str(root / migration)], check=True)
    init = root / 'etc/init.d/dbus'
    assert init.read_bytes() == (repo / 'overlay-openwrt/etc/init.d/dbus').read_bytes(), \
        'Wayne dbus no-jail override not shipped'
    assert os.access(init, os.X_OK), 'dbus init is not executable'
    subprocess.run(['sh', '-n', str(init)], check=True)
    assert os.readlink(root / 'etc/rc.d/S60dbus') == '../init.d/dbus'
    assert (root / 'usr/bin/dbus-daemon').is_file(), 'dbus daemon missing'
    menus = {}
    for path in (root / 'usr/share/luci/menu.d').glob('*.json'):
        menus.update(json.loads(path.read_text()))
    assert 'admin/modem' in menus, 'dedicated Modem parent missing'
    assert menus['admin/modem']['action']['type'] == 'firstchild'
    # Landing page: LuCI resolves "/" to the lowest-order child of admin, so the
    # Modem group must sort ahead of stock Status (order 10), and its first child
    # (the merged app's Dashboard) is then what "/" opens.
    assert menus['admin/modem']['order'] < 10, \
        'Modem group must sort before stock Status (order 10) or "/" lands on Overview'
    # One package owns the whole group: luci-app-wayne-modemmanager ships the
    # parent and ONE page. The tab strip (Dashboard / Modem & bearer / Radio) is
    # in-app React, not a second LuCI menu node, so only the dashboard view is
    # registered. The legacy wayne-modem / wayne-radio apps are gone, so their
    # menu files must not exist at all.
    app = menus['admin/modem/wayne']
    assert app['action'] == {'type': 'alias', 'path': 'admin/modem/wayne/dashboard'}
    assert app['depends']['acl'] == ['luci-app-wayne-modemmanager']
    entry = menus['admin/modem/wayne/dashboard']
    assert entry['action'] == {'type': 'view', 'path': 'wayne/dashboard'}
    assert entry['depends']['acl'] == ['luci-app-wayne-modemmanager']
    assert (root / 'www/luci-static/resources/view/wayne/dashboard.js').is_file()
    assert menus['admin/modem/wayne']['order'] < entry['order']
    for stale in ('admin/modem/dashboard', 'admin/modem/wayne-modem',
                  'admin/modem/wayne-radio', 'admin/modem/wayne/modem',
                  'admin/modem/wayne/radio'):
        assert stale not in menus, 'superseded menu entry still shipped: ' + stale
    sms = menus['admin/modem/luci-app-sms-manager']
    assert sms['depends']['acl'] == ['luci-app-sms-manager']
    assert sms['depends']['uci'] == {'sms_manager': True}
    # The ROM keeps both backend helpers; the package's ACL is what grants them.
    assert (root / 'usr/lib/wayne/wayne-modem-status.sh').is_file()
    assert (root / 'usr/lib/wayne/wayne-modem-ctl.sh').is_file()
    acl = json.loads((root / 'usr/share/rpcd/acl.d/luci-app-wayne-modemmanager.json').read_text())
    grants = acl['luci-app-wayne-modemmanager']
    assert 'exec' in grants['read']['file']['/usr/lib/wayne/wayne-modem-status.sh']
    assert 'exec' in grants['write']['file']['/usr/lib/wayne/wayne-modem-ctl.sh']
    check_cellular_menu(root)


def check_cellular_menu(root):
    menu = json.loads((root / 'usr/share/luci/menu.d/luci-proto-modemmanager.json').read_text())
    entry = menu['admin/status/modemmanager']
    assert entry['action'] == {'type': 'view', 'path': 'modemmanager/status'}
    assert entry['depends'] == {'acl': ['luci-proto-modemmanager']}, 'Cellular route must not depend on a live modem'
    view = 'www/luci-static/resources/view/modemmanager/status.js'
    assert (root / view).read_bytes() == (Path(__file__).resolve().parents[1] / 'overlay-openwrt' / view).read_bytes(), 'resilient Cellular Network view not shipped'


def native_dbus_check(root, qemu):
    """Run the installed init's registered daemon in a disposable PRoot runtime.

    This exercises the shipped daemon/config/socket, not target procd or ujail.
    The init's ownership calls are omitted: assembly already creates the dbus
    account, and a rootless PRoot cannot change real host ownership.
    """
    import signal
    import socket
    import time
    proot = shutil.which('proot')
    if not proot:
        raise RuntimeError('dbus runtime gate requires proot')
    with tempfile.TemporaryDirectory(prefix='wayne-dbus-') as temporary:
        temp = Path(temporary)
        for name in ('tmp', 'run', 'lib'):
            (temp / name).mkdir()
        command = [proot, '-0', '-r', str(root.resolve()), '-w', '/',
                   '-b', f'{temp / "tmp"}:/tmp', '-b', f'{temp / "run"}:/run',
                   '-b', f'{temp / "run"}:/var/run',
                   '-b', f'{temp / "lib"}:/var/lib/dbus', '-b', '/dev/null:/dev/null']
        if qemu is not None:
            command += ['-q', str(qemu.resolve())]
        harness = '''
chown() { :; }
procd_open_instance() { :; }
procd_set_param() { if [ "$1" = command ]; then shift; command="$*"; fi; }
procd_append_param() { if [ "$1" = command ]; then shift; command="$command $*"; fi; }
procd_close_instance() { exec $command; }
. /etc/init.d/dbus
start_service
'''
        with (temp / 'log').open('w+') as log:
            process = subprocess.Popen(command + ['/bin/sh', '-c', harness],
                                       stdout=log, stderr=log, start_new_session=True,
                                       env=dict(os.environ, PATH='/usr/sbin:/usr/bin:/sbin:/bin'))
            try:
                address = temp / 'run/dbus/system_bus_socket'
                deadline = time.monotonic() + 15
                while not address.exists() and process.poll() is None and time.monotonic() < deadline:
                    time.sleep(0.1)
                log.seek(0)
                assert address.exists() and process.poll() is None, \
                    'shipped dbus failed to open system bus socket: ' + log.read()
                with socket.socket(socket.AF_UNIX) as bus:
                    bus.settimeout(2)
                    bus.connect(str(address))
                return 'PASS: shipped init command + daemon/config create system_bus_socket (PRoot)'
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)


def check_power_storage(root):
    required = ('etc/config/wayne-charge', 'etc/init.d/wayne-charge',
                'etc/init.d/wayne-sdcard', 'usr/lib/wayne/charge.uc',
                'usr/lib/wayne/charge-loop', 'usr/lib/wayne/sdcard-mount',
                'usr/libexec/rpcd/wayne.charge',
                'usr/share/rpcd/acl.d/luci-app-wayne-charge.json')
    for path in required:
        assert (root / path).is_file(), f'Missing power/storage file {path}'
    settings = config_sections(root / 'etc/config/wayne-charge')
    assert len(settings) == 1 and settings[0]['type'] == 'charge'
    assert settings[0]['options'] == {'enabled': '1', 'limit': '90', 'hysteresis': '5',
                                      'shutdown_enabled': '1', 'shutdown_percent': '3'}
    acl = json.loads((root / 'usr/share/rpcd/acl.d/luci-app-wayne-charge.json').read_text())
    assert acl['luci-app-wayne-charge']['read'] == {'ubus': {'wayne.charge': ['status']}}
    assert acl['luci-app-wayne-charge']['write'] == {'ubus': {'wayne.charge': ['control']}}
    for name, target in {'S90wayne-charge':'wayne-charge','K10wayne-charge':'wayne-charge',
                         'S12wayne-sdcard':'wayne-sdcard','K89wayne-sdcard':'wayne-sdcard'}.items():
        assert os.readlink(root / 'etc/rc.d' / name) == '../init.d/' + target
    daemon = (root / 'usr/lib/wayne/charge-loop').read_text()
    assert 'sleep 30' in daemon and 'charge.uc tick' in daemon
    mount = (root / 'usr/lib/wayne/sdcard-mount').read_text()
    assert 'rw,noatime,nodev,nosuid,noexec' in mount
    assert 'remount,bind,rw,nodev,nosuid,noexec' in mount
    assert 'SDCARD=/sdcard' in mount and 'EMULATED=/emulated' in mount
    assert 'check) check_rw; exit 0' in mount
    assert 'ro,noload' not in mount
    assert mount == (Path(__file__).resolve().parents[1] / 'overlay-openwrt/usr/lib/wayne/sdcard-mount').read_text()
    assert 'e2fsck' not in mount and 'mkfs' not in mount


def check_upgrade_validation(root):
    # validate_firmware_image sources the platform hooks rather than decoding
    # WAYNEUP1 itself. Do not let an upstream validator add a second od-only
    # reader outside our portable hook (the stock BusyBox has no od applet).
    validator = root / 'usr/libexec/validate_firmware_image'
    commands = '\n'.join(line for line in validator.read_text().splitlines()
                         if not line.lstrip().startswith('#'))
    assert 'include /lib/upgrade' in commands, 'validator must load Wayne platform hooks'
    assert not re.search(r'\bod\s+-', commands), \
        'validate_firmware_image has an unconditional od reader; use the portable platform hook'
    assert any((root / directory / name).is_file() and
               os.access(root / directory / name, os.X_OK)
               for directory in ('bin', 'usr/bin', 'sbin', 'usr/sbin')
               for name in ('od', 'hexdump')), \
        'WAYNEUP1 validation needs od or hexdump in the shipped rootfs'


def check_one_wayne_ui_package(root):
    """Exactly one Wayne UI package may be installed: the merged app.

    The acceptance line for the merge is `opkg list-installed | grep wayne` /
    `apk list` showing one package. Two would mean a superseded app came back,
    and the stale views that came with it would fight the package's own menu.
    """
    status = root / 'usr/lib/opkg/status'
    apkdb = root / 'lib/apk/db/installed'
    if status.is_file():
        manager = 'opkg'
        names = [line.split(':', 1)[1].strip() for line in status.read_text().splitlines()
                 if line.startswith('Package: ')]
    else:
        assert apkdb.is_file(), 'no package database in the assembled rootfs'
        manager = 'apk'
        names = [line[2:].strip() for line in apkdb.read_text().splitlines()
                 if line.startswith('P:')]
    wayne = sorted(name for name in names if name.startswith('luci-app-wayne'))
    assert wayne == ['luci-app-wayne-modemmanager'], (
        f'{manager}: expected exactly one Wayne UI package, found {wayne}')
    for view in ('wayne/dashboard', 'wayne/modem', 'wayne/radio'):
        assert (root / f'www/luci-static/resources/view/{view}.js').is_file(), view
    for stale in ('status.js', 'connection.js', 'radio.js',
                  'dashboard.css', 'modem-house.svg'):
        path = root / 'www/luci-static/resources/view/wayne-modem' / stale
        assert not path.exists(), 'superseded modem asset still shipped: ' + str(path.relative_to(root))


def check(root):
    check_community_services(root)
    check_modem_services(root)
    check_one_wayne_ui_package(root)
    check_power_storage(root)
    # Status/Overview must show stock System only. luci-mod-status requires
    # every .js in view/status/include; the Pocket Modem includes (00_wayne,
    # 01_wayne_charge) are removed, the stock System include stays.
    include = root / 'www/luci-static/resources/view/status/include'
    assert (include / '10_system.js').is_file(), 'stock System include missing'
    for gone in ('00_wayne.js', '01_wayne_charge.js'):
        assert not (include / gone).exists(), f'Pocket Modem include must be removed: {gone}'
    check_upgrade_validation(root)
    subprocess.run([sys.executable, str(Path(__file__).with_name('wayne-upgrade.py')),
                    str(root)], check=True)
    assembly = load_assembly()
    configs = {name: config_sections(root / 'etc/config' / name)
               for name in ('network', 'dhcp', 'wireless', 'firewall')}

    def section(config, kind, name=None):
        hits = [s for s in configs[config] if s['type'] == kind
                and (name is None or s['name'] == name)]
        assert len(hits) == 1, (config, kind, name, hits)
        return hits[0]

    expected = {
        ('dhcp', 'dnsmasq', None): {'confdir': '/tmp/etc/dnsmasq.d'},
        ('network', 'interface', 'lan'): {'device': 'br-lan', 'proto': 'static',
                                         'ipaddr': '192.168.3.1', 'netmask': '255.255.255.0'},
        ('network', 'interface', 'usb0'): {'device': 'usb0', 'proto': 'static',
                                          'ipaddr': '192.168.1.1', 'netmask': '255.255.255.0'},
        ('network', 'interface', 'wwan'): {'proto': 'modemmanager', 'device': 'qcom-soc',
                                          'iptype': 'ipv4', 'auto': '1', 'apn': 'internet'},
        ('dhcp', 'odhcpd', 'odhcpd'): (
            {'maindhcp': '0', 'piodir': '/tmp/odhcpd-piodir',
             'hostsdir': '/tmp/hosts', 'leasefile': '/tmp/odhcpd.leases'}
            if (root / 'lib/apk/db/installed').exists() else
            {'maindhcp': '0', 'piofolder': '/tmp/odhcpd-piofolder'}),
        ('dhcp', 'dhcp', 'lan'): {'interface': 'lan', 'start': '100', 'limit': '150',
                                 'leasetime': '12h'},
        ('dhcp', 'dhcp', 'usb0'): {'interface': 'usb0', 'start': '100', 'limit': '150',
                                  'leasetime': '12h'},
        ('wireless', 'wifi-device', 'radio0'): {'type': 'mac80211', 'band': '2g', 'channel': '1',
                                              'htmode': 'HT20', 'country': 'ID', 'disabled': '0'},
        ('wireless', 'wifi-iface', 'default_radio0'): {'device': 'radio0', 'ifname': 'wlan0',
            'network': 'lan', 'mode': 'ap', 'ssid': 'ImmortalWrt', 'encryption': 'psk2',
            'key': 'test1234'},
        ('firewall', 'zone', 'lan'): {'name': 'lan', 'input': 'ACCEPT', 'output': 'ACCEPT',
                                     'forward': 'ACCEPT', 'family': 'ipv4'},
        ('firewall', 'zone', 'wan'): {'name': 'wan', 'masq': '1', 'input': 'REJECT',
                                     'forward': 'REJECT', 'family': 'ipv4'},
        ('firewall', 'forwarding', 'lan_wan'): {'src': 'lan', 'dest': 'wan'},
        ('firewall', 'include', 'legacy_lte_nat'): {'type': 'script',
            'path': '/usr/sbin/legacy-lte-nat', 'reload': '1', 'family': 'ipv4'},
    }
    for target, options in expected.items():
        actual = section(*target)['options']
        for key, value in options.items():
            assert actual.get(key) == value, (target, key, actual.get(key), value)
        assert actual.get('ignore', '0') == '0', target
    bridges = [s for s in configs['network'] if s['options'].get('name') == 'br-lan']
    assert len(bridges) == 1, bridges
    assert bridges[0]['type'] == 'device'
    assert bridges[0]['options']['type'] == 'bridge'
    assert not bridges[0]['lists'].get('ports'), 'Wi-Fi ports must follow wifi-iface.network, not a fixed STA-capable netdev'
    assert section('firewall', 'zone', 'lan')['lists']['network'] == ['usb0', 'lan']
    assert section('firewall', 'zone', 'wan')['lists']['network'] == ['wwan']
    defaults = section('firewall', 'defaults')['options']
    for key in ('fullcone', 'fullcone6', 'flow_offloading', 'flow_offloading_hw'):
        assert defaults.get(key) == '0', key
    assert not any(s['name'] == 'wlan' for s in configs['network']), 'retired wlan network'

    status = root / 'usr/lib/opkg/status'
    if status.exists():
        packages = {p['Package']: p for p in assembly.package_fields(status.read_text())}
    else:
        # 25.12 uses APK. Read real installed records; no opkg database is shipped.
        # (re is imported at module top; a local `import re` here would shadow it
        # and make `re` a local for the whole function, breaking the later
        # platform.sh guard's re.match with UnboundLocalError on the opkg path.)
        packages = {}
        for block in (root / 'lib/apk/db/installed').read_text().split('\n\n'):
            fields = {}
            for line in block.splitlines():
                if len(line) > 1 and line[1] == ':' and line[0] not in fields:
                    fields[line[0]] = line[2:]
            if 'P' not in fields:
                continue
            name = lambda dep: re.split(r'[<>=~]', dep, 1)[0]
            packages[fields['P']] = {
                'Package': fields['P'], 'Version': fields['V'],
                'Depends': ', '.join(name(dep) for dep in fields.get('D', '').split() if not dep.startswith('!')),
                'Provides': ', '.join(name(dep) for dep in fields.get('p', '').split()),
            }
    assert not (assembly.NFT_PACKAGES & packages.keys()), 'nft backend still installed'
    required = {'firewall', 'iptables-zz-legacy', 'xtables-legacy', 'libip4tc2', 'libip6tc2',
                'libiptext0', 'libiptext6-0', 'libxtables12', 'dnsmasq', 'modemmanager',
                'wifi-scripts'}
    if status.exists():
        assert 'wpad-basic-mbedtls' in packages, '24 Wi-Fi package missing'
    else:
        assert 'wpad-mbedtls' in packages, '25 image requires full mesh-capable wpad'
        assert not any(name.startswith('wpad-basic') for name in packages), 'basic wpad still installed'
    assert required <= packages.keys(), sorted(required - packages.keys())
    providers = dict(packages)
    for p in packages.values():
        for provided in p.get('Provides', '').split(','):
            if provided.strip():
                providers[provided.strip().split()[0]] = p
    visited = set()

    def dependencies(name):
        assert name in providers, f'Unsatisfied legacy userspace dependency: {name}'
        p = providers[name]
        if p['Package'] in visited:
            return
        visited.add(p['Package'])
        assert name not in assembly.NFT_PACKAGES and not name.startswith('kmod-'), name
        for dep in p.get('Depends', '').split(','):
            if dep.strip():
                assert '|' not in dep, dep
                dependencies(dep.strip().split()[0])

    dependencies('firewall')
    dependencies('iptables-zz-legacy')
    dependencies('dnsmasq')
    for package in packages.values():
        for dep in package.get('Depends', '').split(','):
            if dep.strip():
                assert dep.strip().split()[0] not in assembly.NFT_PACKAGES, (package['Package'], dep)
    for path in ('sbin/fw4', 'usr/sbin/nft'):
        assert not (root / path).exists() and not (root / path).is_symlink(), path
    for path in ('sbin/fw3', 'usr/sbin/xtables-legacy-multi', 'usr/sbin/iptables-legacy',
                 'etc/init.d/dnsmasq', 'etc/init.d/network', 'lib/netifd/proto/modemmanager.sh'):
        assert (root / path).exists(), path
    for suffix in ('', '-save', '-restore'):
        assert os.readlink(root / ('usr/sbin/iptables' + suffix)) == 'xtables-legacy-multi'
    for link, target in {'S19firewall': 'firewall', 'S19dnsmasq': 'dnsmasq',
                         'S95legacy-lte-nat': 'legacy-lte-nat',
                         'K10legacy-lte-nat': 'legacy-lte-nat'}.items():
        assert os.readlink(root / 'etc/rc.d' / link) == '../init.d/' + target, link
        assert os.access(root / 'etc/init.d' / target, os.X_OK), target
    for path in ('usr/sbin/legacy-lte-nat', 'etc/init.d/legacy-lte-nat',
                 'etc/hotplug.d/iface/95-legacy-lte-nat', 'etc/hotplug.d/net/20-br-lan-attach', 'etc/uci-defaults/90-usb0-lan',
                 'etc/uci-defaults/92-wifi-network', 'etc/init.d/wpad',
                 'usr/lib/wayne/wlan-load.sh', 'usr/lib/wayne/guest-mac.sh'):
        script = root / path
        assert os.access(script, os.X_OK), path
        subprocess.run(['sh', '-n', str(script)], check=True)
    for path in ('etc/init.d/wpad', 'usr/lib/wayne/wlan-load.sh'):
        expected_source = Path(__file__).resolve().parents[1] / 'overlay-openwrt' / path
        assert (root / path).read_bytes() == expected_source.read_bytes(), f'AP override not shipped: {path}'
    # Native sysupgrade must be wired to the WAYNEUP1 container, not the stock
    # armsr EFI/GPT hooks (which fail on Wayne with "Unable to determine
    # upgrade device" because there is no root= PARTUUID to resolve a boot
    # disk from). The shipped hooks are 0644 and source-only, so they are
    # syntax-checked but deliberately not required to be executable.
    platform = root / 'lib/upgrade/platform.sh'
    assert platform.is_file(), 'Wayne sysupgrade platform hooks not shipped'
    # Source-only hooks: stat the mode rather than os.access(X_OK), which root
    # satisfies for any file regardless of its permission bits.
    assert not (stat.S_IMODE(platform.stat().st_mode) & 0o111), \
        'platform.sh must stay non-executable (0644)'
    subprocess.run(['sh', '-n', str(platform)], check=True)
    hooks = platform.read_text()
    expected_hooks = Path(__file__).resolve().parents[1] / 'overlay-openwrt/lib/upgrade/platform.sh'
    assert hooks == expected_hooks.read_text(), 'Wayne platform.sh override not shipped verbatim'
    for token in ('platform_check_image', 'platform_do_upgrade', 'platform_copy_config',
                  'WAYNEUP1', '/usr/lib/wayne/wayne-sysupgrade'):
        assert token in hooks, f'platform.sh missing {token}'
    # The byte-for-byte comparison above is the real guard: it pins the whole
    # file to the reviewed source. This re-check is cheap defense in depth that
    # fails loudly if the stock armsr EFI/disk path is reintroduced as a
    # top-level call site. (Calls nested inside a function body are not matched;
    # the verbatim comparison covers those.) Prose comments that explain WHY
    # export_bootdevice cannot work on Wayne are skipped so they don't trip it.
    for line in hooks.splitlines():
        stripped = line.lstrip()
        if stripped.startswith('#'):
            continue
        assert not re.match(r'export_bootdevice\b|export_partdevice\b|get_partitions\b|'
                            r'default_do_upgrade\b|platform_do_upgrade_efi', stripped), \
            f'stock armsr EFI/disk upgrade path leaked into platform.sh: {stripped}'
    # LuCI must flash through the detached launcher. rpcd SIGKILLs a file.exec
    # child when its exec timeout fires (uci rpcd.@rpcd[0].timeout, 30 s on
    # Wayne), so a direct fs.exec('/sbin/sysupgrade', args) aborts the install
    # mid-way: the page only ever shows "Flashing..." and a refresh shows the
    # old firmware. Measured on device: the racy call dies at 30 s, the
    # launcher returns in 0 s and the install completes at 45 s.
    launcher = root / 'usr/sbin/wayne-web-flash'
    assert launcher.is_file(), 'web-flash launcher not shipped'
    assert stat.S_IMODE(launcher.stat().st_mode) & 0o111, 'web-flash launcher not executable'
    subprocess.run(['sh', '-n', str(launcher)], check=True)
    expected_launcher = (Path(__file__).resolve().parents[1] /
                         'overlay-openwrt/usr/sbin/wayne-web-flash')
    assert launcher.read_bytes() == expected_launcher.read_bytes(), \
        'web-flash launcher not shipped verbatim'
    view = (root / 'www/luci-static/resources/view/system/flash.js').read_text()
    assert "fs.exec('/usr/sbin/wayne-web-flash',args);" in view, \
        'LuCI flash page still runs sysupgrade under rpcd'
    assert "fs.exec('/sbin/sysupgrade',args);" not in view, \
        'racy LuCI flash call site remains'
    assert "fs.exec('/sbin/sysupgrade',['--test','/tmp/firmware.bin'])" in view, \
        'LuCI image check no longer runs synchronously'
    assert '/usr/sbin/wayne-web-flash *' in \
        (root / 'usr/share/rpcd/acl.d/luci-mod-system.json').read_text(), \
        'web-flash exec grant missing from the luci-mod-system ACL'
    applier = (root / 'usr/sbin/legacy-lte-nat').read_text()
    for token in ('iptables-legacy', '/proc/sys/net/ipv4/ip_forward', 'MASQUERADE',
                  'RELATED,ESTABLISHED', '-I FORWARD 1', '-C POSTROUTING'):
        assert token in applier, token
    # In addition to copied config files, inspect the active first-boot mutation path.
    for path in (root / 'etc/uci-defaults').iterdir():
        text = path.read_text(errors='replace')
        commands = '\n'.join(line for line in text.splitlines()
                             if not line.lstrip().startswith('#'))
        assert 'delete network.lan' not in commands and 'delete dhcp.lan' not in commands, path
    return {'result': 'PASS', 'lan': 'br-lan/wlan0 192.168.3.1/24',
            'dhcp': 'lan + usb0, start=100 limit=150 leasetime=12h',
            'firewall': 'fw3 + legacy iptables; nft backend absent',
            'nat': 'boot + iface hotplug + fw3 reload include',
            'legacy_dependency_closure': sorted(visited)}


def run_first_boot_defaults(root, qemu, configs, state):
    """Resolve shell libraries and child processes inside the shipped rootfs.

    PRoot is a path-isolation fixture, not a security sandbox. Only disposable
    config and /tmp directories are bound in; never use -R (host auto-binds).
    qemu=None permits a same-architecture filesystem regression test.
    """
    proot = shutil.which('proot')
    if not proot:
        raise RuntimeError('Native router defaults require proot + qemu-user-static')
    command = [proot, '-r', str(root), '-w', '/',
               '-b', f'{configs}:/etc/config', '-b', f'{state}:/tmp',
               '-b', '/dev/null:/dev/null']
    if qemu is not None:
        command += ['-q', str(qemu.resolve())]
    environment = dict(os.environ, PATH='/usr/sbin:/usr/bin:/sbin:/bin')
    # OpenWrt sources defaults from a function; retain that scope for "local".
    shell = 'run_defaults() { . "$1"; }; run_defaults "$1"'
    for name in ('15_odhcpd', '90-usb0-lan', '92-wifi-network'):
        subprocess.run(command + ['/bin/sh', '-c', shell, 'first-boot',
                                  '/etc/uci-defaults/' + name],
                       env=environment, check=True, timeout=60)


def native_check(root, qemu):
    root = root.resolve()
    runner = [str(qemu), '-L', str(root)]
    with tempfile.TemporaryDirectory(prefix='wayne-router-uci-') as temporary:
        temp = Path(temporary)
        configs, state = temp / 'config', temp / 'state'
        shutil.copytree(root / 'etc/config', configs)
        state.mkdir()
        command = runner + [str(root / 'sbin/uci'), '-c', str(configs), '-t', str(state)]
        before = {p.name: p.read_bytes() for p in configs.iterdir() if p.is_file()}
        for name in ('network', 'dhcp', 'wireless', 'firewall'):
            subprocess.run(command + ['show', name], capture_output=True, text=True, check=True)
        run_first_boot_defaults(root, qemu, configs, state)
        wrapper = 'uci() { ' + shlex.join(command) + ' "$@"; }\n'
        for name in ('network', 'dhcp', 'wireless', 'firewall'):
            assert (configs / name).read_bytes() == before[name], f'First boot changed {name}'
        values = {'network.br_lan.type': 'bridge',
                  'network.lan.ipaddr': '192.168.3.1', 'dhcp.lan.interface': 'lan',
                  'dhcp.@dnsmasq[0].confdir': '/tmp/etc/dnsmasq.d',
                  'firewall.lan.network': 'usb0 lan', 'firewall.wan.network': 'wwan',
                  'wireless.default_radio0.network': 'lan', 'wireless.radio0.disabled': '0',
                  'wireless.default_radio0.ifname': 'wlan0'}
        for key, want in values.items():
            result = subprocess.run(command + ['get', key], capture_output=True, text=True, check=True)
            assert result.stdout.strip() == want, (key, result.stdout)
        result = subprocess.run(command + ['get', 'network.br_lan.ports'],
                                capture_output=True, text=True)
        assert result.returncode != 0, 'Static wireless bridge ports can capture a STA uplink'
        # Exercise the shipped MAC pin with the shipped parser, isolated from
        # host/device sysfs. Initial boot may see the PHY only after defaults.
        address = temp / 'wlan0-address'
        address.write_text('08:f3:95:98:bd:6c\n')
        loader = (root / 'usr/lib/wayne/wlan-load.sh').read_text()
        functions = loader[:loader.index('\nmain()')].replace(
            '/sys/class/net/wlan0/address', str(address))
        subprocess.run(['sh', '-c', wrapper + functions + '\npin_ap_mac\n'], check=True)
        result = subprocess.run(command + ['get', 'wireless.default_radio0.macaddr'],
                                capture_output=True, text=True, check=True)
        assert result.stdout.strip() == '08:f3:95:98:bd:6c', result.stdout
        pinned = (configs / 'wireless').read_bytes()
        subprocess.run(['sh', '-c', wrapper + functions + '\npin_ap_mac\n'], check=True)
        assert (configs / 'wireless').read_bytes() == pinned, 'AP MAC pin is not idempotent'
        version = subprocess.run(runner + [str(root / 'usr/sbin/iptables-legacy'), '--version'],
                                 capture_output=True, text=True, check=True).stdout.strip()
        assert '(legacy)' in version, version
        if (root / 'lib/apk/db/installed').exists():
            subprocess.run(runner + [str(root / 'usr/sbin/wpa_supplicant'), '-vmesh'], check=True)
        return {'native_uci': 'PASS: shipped parser + first-boot defaults preserve router configs',
                'mesh_wpad': 'PASS: shipped 25 wpa_supplicant mesh feature probe' if (root / 'lib/apk/db/installed').exists() else '24 package policy unchanged',
                'iptables_version': version}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rootfs', type=Path)
    parser.add_argument('--qemu', type=Path)
    args = parser.parse_args()
    result = check(args.rootfs)
    if args.qemu:
        result.update(native_check(args.rootfs, args.qemu))
        result['dbus_system_bus'] = native_dbus_check(args.rootfs, args.qemu)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
