#!/usr/bin/env python3
"""Assemble 24.10 userspace with the proven vendor kernel's matching modules."""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import urllib.request
import zlib

VERSION = '24.10.4'
ROOTFS_URL = ('https://downloads.immortalwrt.org/releases/24.10.4/targets/armsr/armv8/'
              'immortalwrt-24.10.4-armsr-armv8-rootfs.tar.gz')
ROOTFS_SHA256 = '16e1cd7c5dfb4b944119024843612b39afc1e6980383c6114a5966cca1b77fc5'
BASE = 'https://downloads.immortalwrt.org/releases/24.10.4/packages/aarch64_generic/base/'
# ImmortalWrt 24.10 is the MANDATORY baseline for this project (operator
# directive, 2026-11-24). Never assemble or ship a 21.02-era rootfs; the CI
# gate asserts the assembled rootfs reports rootfs == '24.10.4' in
# etc/wayne-build.json. Downgrades are a build failure by design.
REQUIRED_ROOTFS = '24.10.4'
# Package repositories searched when injecting extra userspace. modemmanager
# and friends live in the community `packages` feed, the LuCI protocol handler
# in `luci`; only `ppp` comes from `base`.
#
# ORDER MATTERS: the index merge in install_* uses dict.setdefault, so the
# FIRST feed that carries a package wins. `wayne` is listed FIRST as a
# deliberate override feed — it carries the PATCHED modemmanager (IPA/QRTR
# endpoint fix for WDA error 48) that must shadow the stock `packages` build.
# Its runtime deps (libqmi/libmbim/libqrtr-glib/ppp/…) are NOT hosted in the
# wayne feed, so they still resolve from base/packages below.
# Community LuCI apps (store/advanced/guest-wifi/tailscale-community/
# mini-diskmanager) are NOT in any official 24.10 feed. They are compiled
# against the 24.10 SDK by .github/workflows/build-community-packages.yml,
# which uploads a `community-packages-2410` artifact (a directory of .ipk +
# a Packages index). build-2410-split-rom.yml downloads that artifact and
# points WAYNE_COMMUNITY_FEED at it, so install_utils resolves these apps
# from a LOCAL feed with the same SHA256-verified, opkg-DB-consistent path
# as every other package. Empty (default) = no community feed, matching the
# historical behaviour for builds that skip the community step.
COMMUNITY_FEED = os.environ.get('WAYNE_COMMUNITY_FEED', '').strip()

PKG_REPOS = {
    # Override feed first: patched ModemManager + third-party pkgs. See DevHamid/wayne-opkg-feed.
    'wayne': 'https://raw.githubusercontent.com/DevHamid/wayne-opkg-feed/master/aarch64_generic/',
    'base': BASE,
    'packages': 'https://downloads.immortalwrt.org/releases/24.10.4/packages/aarch64_generic/packages/',
    'luci': 'https://downloads.immortalwrt.org/releases/24.10.4/packages/aarch64_generic/luci/',
}
if COMMUNITY_FEED:
    # Local directory feed (file:// URL). Inserted FIRST so the community apps
    # shadow any same-named package in a later feed (dict.setdefault wins on
    # first insertion in the install_* index merge).
    PKG_REPOS = {'community': Path(COMMUNITY_FEED).resolve().as_uri().rstrip('/') + '/',
                 **PKG_REPOS}

# The armsr/armv8 target publishes NO kmod packages, and this image refuses
# foreign kernel modules by design (it runs the vendor 4.19 kernel whose
# features are built in, =y, not as loadable kmods). Two requested apps
# hard-Depends on kmod-* that therefore can never resolve:
#
#   luci-app-dockerman -> the docker backend pulls dockerd + docker-compose,
#     which hard-Depends on kmod-veth, kmod-ipt-nat, kmod-ipt-nat6,
#     kmod-ipt-physdev, kmod-nf-ipvs, kmod-fs-btrfs. NOTE these kmod deps sit
#     on the docker/DOCKERD/DOCKER-COMPOSE control records, NOT on
#     luci-app-dockerman itself — so the strip must apply across the whole
#     docker dependency chain, not just the LuCI app (a per-app filter would
#     still walk into dockerd and die on kmod-veth).
#   luci-app-lite-watchdog -> kmod-usb-serial, kmod-usb-serial-option (+ comgt).
#
# For dockerman the vendor kernel ALREADY builds the essential Docker plumbing
# into the image: VETH, BRIDGE, OVERLAY_FS, NAMESPACES, NET_NS, CGROUP_*,
# NF_CONNTRACK, NF_NAT, XT_MATCH_CONNTRACK, XT_TARGET_MASQUERADE,
# XT_MATCH_IPVS (kernel-config-fragment.txt). So we install the docker stack by
# STRIPPING the unsatisfiable kmod-* deps from those control records — the app
# + docker daemon work for bridge/veth/overlay/NAT containers, which covers the
# pocket-modem Docker-host use case. Known gaps (kernel lacks the option):
# btrfs storage driver, IPv6 NAT, physdev match. Documented in README.
#
# lite-watchdog is NOT shipped: its watchdog scripts drive a USB serial GSM
# modem via comgt, and the vendor kernel has no USB-serial host driver
# (CONFIG_USB_G_SERIAL unset, no option.ko). Stripping its kmods would install
# a UI whose core function cannot work on this device — a broken package, not
# a feature. See README "Package blockers".
# Packages whose control records we install but whose unsatisfiable kmod-* deps
# we strip (the armsr target publishes no kmods; the vendor kernel builds the
# needed features in). This is the whole docker dependency chain — the kmod deps
# sit on docker/DOCKERD/DOCKER-COMPOSE/BTRFS-PROGS records, NOT on
# luci-app-dockerman itself, so a per-LuCI-app filter would still walk into
# dockerd and die on kmod-veth.
# The modem app must be exactly the version wayne-opkg-feed publishes. The feed
# index keeps EVERY version it ever published and index_packages() picks the
# newest, so this is a gate, not a resolver hint: if the feed stops serving the
# pinned build the assembly fails instead of silently shipping an older UI
# (1.2.0-r2 drifted in that way while the pin said 1.3.1).
WAYNE_APP_NAME = 'luci-app-wayne-modemmanager'
WAYNE_APP_PIN = '1.3.23-r1'

KMOD_STRIP_PACKAGES = frozenset({
    'luci-app-dockerman', 'docker', 'dockerd', 'docker-compose',
    # btrfs-progs (docker storage driver) hard-deps kmod-fs-btrfs; the vendor
    # kernel has no btrfs, so strip it — Docker falls back to overlay2 (built in).
    'btrfs-progs', 'btrfs-progs-extra', 'iptables-mod-extra',
    # luci-app-wayne-modemmanager is listed as a safety net only: 1.2.0-r2
    # dropped its kmod-nf-conntrack dep, so nothing is stripped today. If a
    # future build re-adds a kmod dep (conntrack is built into the vendor 4.19
    # kernel and the armsr target publishes no kmods), the image keeps the app
    # instead of failing to resolve a module it can never have.
    'luci-app-wayne-modemmanager',
})
# iptables/ip6tables virtual frontends are already supplied by the installed
# legacy firewall stack. Keep iptables-mod-extra: Docker needs its addrtype
# userspace extension even when the matching kernel capability is built in.
# Adapt that package's kmod dependency, never omit the userspace extension.
DROP_DEPS = frozenset({
    'iptables', 'iptables-mod-ipopt', 'iptables-mod-nat',
    'iptables-mod-conntrack', 'iptables-mod-filter',
    'ip6tables', 'ip6tables-extra', 'ip6tables-mod-nat',
})
# kmod-* names to strip from KMOD_STRIP_PACKAGES control records.
KMOD_STRIP = frozenset({
    'kmod-veth', 'kmod-ipt-nat', 'kmod-ipt-nat6', 'kmod-ipt-physdev',
    'kmod-nf-ipvs', 'kmod-fs-btrfs', 'kmod-usb-serial', 'kmod-usb-serial-option',
    'kmod-ipt-extra', 'kmod-ip6tables', 'kmod-ip6tables-nat',
    'kmod-ipt-conntrack', 'kmod-ipt-filter', 'kmod-ip-opt',
    # Conntrack is built into the vendor 4.19 kernel (fw3/xtables-legacy use it).
    'kmod-nf-conntrack',
})


def filter_deps(name, depends):
    """Drop unsatisfiable deps for the documented vendor-kernel Docker stack.

    For the allow-listed packages only, drop (a) any kmod-* dep in KMOD_STRIP
    and (b) any userspace frontend dep in DROP_DEPS (virtual-or-kmod-dragging
    iptables/ip6tables). Every other package keeps its Depends verbatim, so a
    genuinely-needed kmod elsewhere still fails loudly rather than silently
    degrading. The docker packages themselves are NEVER dropped — only their
    unsatisfiable deps are — so the Docker engine still installs.
    """
    if name == 'tailscale':
        # The matched vendor kernel has CONFIG_TUN=y; never inject a foreign
        # kmod-tun. Retain every other dependency and the real userspace package.
        return ','.join(d for d in depends.split(',')
                        if d.strip() and d.strip().split()[0] != 'kmod-tun')
    if name not in KMOD_STRIP_PACKAGES:
        return depends
    drop = KMOD_STRIP | DROP_DEPS
    kept = [d for d in depends.split(',')
            if d.strip() and d.strip().split()[0] not in drop]
    return ','.join(kept)


assert VERSION == REQUIRED_ROOTFS, (
    f'ImmortalWrt {REQUIRED_ROOTFS} is the mandatory baseline; refusing to assemble {VERSION}. '
    'Do not downgrade to 21.02 — update REQUIRED_ROOTFS only with an explicit operator decision.')


def fetch(url):
    with urllib.request.urlopen(url, timeout=90) as response:
        return response.read()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def newc(data):
    pos = 0
    while pos + 110 <= len(data):
        h = data[pos:pos + 110]
        if h[:6] not in (b'070701', b'070702'):
            raise ValueError(f'Invalid newc header at {pos}')
        v = [int(h[j:j + 8], 16) for j in range(6, 110, 8)]
        pos += 110
        name = data[pos:pos + v[11] - 1].decode().removeprefix('./')
        pos = (pos + v[11] + 3) & ~3
        payload = data[pos:pos + v[6]]
        pos = (pos + v[6] + 3) & ~3
        if name == 'TRAILER!!!':
            return
        if name.startswith('/') or '..' in Path(name).parts:
            raise ValueError(f'Unsafe archive path {name}')
        yield name, v[1], payload
    raise ValueError('CPIO has no trailer')


def boot_parts(image):
    if image[:8] != b'ANDROID!':
        raise ValueError('Not Android boot image')
    ks, rs, page = (struct.unpack_from('<I', image, n)[0] for n in (8, 16, 36))
    if page < 512 or page & (page - 1):
        raise ValueError('Invalid boot page size')
    rd = page + ((ks + page - 1) // page) * page
    return image[page:page + ks], image[rd:rd + rs]


def write_entry(root, name, mode, data):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    if stat.S_ISDIR(mode):
        p.mkdir(exist_ok=True)
    elif stat.S_ISREG(mode):
        p.write_bytes(data)
        p.chmod(stat.S_IMODE(mode))
    elif stat.S_ISLNK(mode):
        target = data.decode()
        if p.is_symlink() or p.exists():
            p.unlink()
        p.symlink_to(target)
    else:
        raise ValueError(f'Unexpected special file {name}')


def package_fields(text):
    for paragraph in text.strip().split('\n\n'):
        fields = dict(l.split(': ', 1) for l in paragraph.splitlines()
                      if ': ' in l and not l.startswith(' '))
        if fields.get('Package'):
            yield fields


def version_key(version):
    """Sort key for opkg versions such as 1.3.1-r2 (digits compared as ints)."""
    base, _, rev = str(version).partition('-r')
    nums = tuple(int(''.join(ch for ch in part if ch.isdigit()) or 0)
                 for part in base.split('.'))
    return nums + (int(rev) if rev.isdigit() else 0,)


def index_packages(fields, base):
    """Map Package -> newest index record from one feed.

    The feed keeps every published version in the same Packages file, so a plain
    setdefault() would pin the OLDEST build forever: 1.2.0-r2 is listed before
    1.3.1-r1, and the 24.10 image shipped 1.2.0-r2 while the pin said 1.3.1.
    """
    index = {}
    for p in fields:
        cur = index.get(p['Package'])
        if cur is None or version_key(p['Version']) > version_key(cur['Version']):
            index[p['Package']] = dict(p, _base=base)
    return index


def merge_index(index, fields, base):
    """Fold one feed's NEWEST record per package into a shared index.

    Feed priority is unchanged: the first feed that carries a name wins, which is
    what makes the wayne feed's patched modemmanager shadow the stock build. Only
    the per-feed choice changed -- newest version, not first line in the file.
    """
    for name, record in index_packages(fields, base).items():
        index.setdefault(name, record)
    return index


def disable_wifi_autostart(root):
    """Keep native detection/LuCI, but require explicit radio enablement.

    wifi-scripts' ieee80211 hotplug hook can run before wayne-wlan. Patch
    the generator, not existing UCI configurations or only the late loader.
    """
    detector = root / 'lib/wifi/mac80211.uc'
    text = detector.read_text()
    enabled = "set ${s}.disabled='0'"
    disabled = "set ${s}.disabled='1'"
    if text.count(enabled) == 1 and disabled not in text:
        detector.write_text(text.replace(enabled, disabled))
    elif text.count(disabled) != 1 or enabled in text:
        raise ValueError('Unknown native Wi-Fi default layout; refusing automatic AP enablement')


def install_wayne_wireless(root, repo):
    """Preseed native LuCI/netifd inventory even when ICNSS has not probed yet."""
    copy(repo, root, 'overlay-openwrt/etc/config/wireless',
         'etc/config/wireless', executable=False)
    copy(repo, root, 'overlay-openwrt/etc/uci-defaults/92-wifi-network',
         'etc/uci-defaults/92-wifi-network')
    copy(repo, root, 'overlay-openwrt/etc/uci-defaults/93-wifi-guest',
         'etc/uci-defaults/93-wifi-guest')
    # Disables the guest AP on every install path, including OTA (which keeps
    # /etc/config): a second BSS with a zero BSSID takes the whole phy off air.
    copy(repo, root, 'overlay-openwrt/etc/uci-defaults/94-wifi-guest-disabled',
         'etc/uci-defaults/94-wifi-guest-disabled')
    # Installed after wpad's package: persist the vendor-kernel no-jail policy.
    copy(repo, root, 'overlay-openwrt/etc/init.d/wpad', 'etc/init.d/wpad')


# These packages are target-built userspace despite Architecture=aarch64_generic.
# Never extract a foreign kernel or kmod from this feed into the vendor rootfs.
TARGET_PACKAGES = ('https://downloads.immortalwrt.org/releases/24.10.4/'
                   'targets/armsr/armv8/packages/')
LEGACY_BUILTIN_DEPS = {'kmod-ipt-core', 'kmod-ipt-conntrack', 'kmod-ipt-nat'}
# fw3's ImmortalWrt recipe enables optional fullcone/IPv6 dependencies. This
# image deliberately uses IPv4 MASQUERADE, not those unsupported features.
LEGACY_UNUSED_DEPS = {'iptables-mod-fullconenat', 'kmod-nf-conntrack6'}
# The stock dnsmasq-full also hard-depends on nftables-json; use dnsmasq.
NFT_PACKAGES = {'firewall4', 'nftables-json', 'nftables-nojson', 'iptables-nft',
                'ip6tables-nft', 'xtables-nft', 'libiptext-nft0', 'dnsmasq-full'}


def install_legacy_firewall(root):
    """Replace fw4 with fw3 + legacy xtables; satisfy built-ins, never kmods.

    ImmortalWrt names firewall3's ipk `firewall` and its legacy IPv4 frontend
    `iptables-zz-legacy` (Provides: iptables, iptables-legacy). Extracting ipks
    does not run opkg's Alternatives hook, so install those links explicitly.
    """
    status = root / 'usr/lib/opkg/status'
    old = list(package_fields(status.read_text()))
    info_dir = root / 'usr/lib/opkg/info'
    for name in NFT_PACKAGES:
        manifest = info_dir / (name + '.list')
        if manifest.exists():
            for entry in manifest.read_text().splitlines():
                path = root / entry.lstrip('/')
                if '..' in Path(entry).parts:
                    raise ValueError(f'Unsafe package path: {entry}')
                if path.is_symlink() or path.is_file():
                    path.unlink()
        for path in info_dir.glob(name + '.*'):
            path.unlink()
    old = [p for p in old if p['Package'] not in NFT_PACKAGES]
    installed = {p['Package']: p for p in old}
    index = {}
    for base in (BASE, TARGET_PACKAGES):
        merge_index(index, package_fields(
            gzip.decompress(fetch(base + 'Packages.gz')).decode()), base)
    added, visiting = {}, set()

    def install(name):
        if name in installed or name in added:
            return
        if name in NFT_PACKAGES or name == 'kernel' or name.startswith('kmod-'):
            raise ValueError(f'Refusing non-legacy/foreign kernel dependency {name}')
        if name in visiting:
            raise ValueError(f'Dependency cycle {name}')
        visiting.add(name)
        info = dict(index[name])
        original_deps = info.get('Depends', '')
        deps, builtin, unused = [], [], []
        for dep in original_deps.split(','):
            if not dep.strip():
                continue
            if '|' in dep:
                raise ValueError(f'Unsupported alternative {dep}')
            dep_name = dep.strip().split()[0]
            if dep_name in LEGACY_BUILTIN_DEPS:
                builtin.append(dep_name)
                continue
            if name == 'firewall' and dep_name in LEGACY_UNUSED_DEPS:
                unused.append(dep_name)
                continue
            install(dep_name)
            actual = (installed.get(dep_name) or added[dep_name])['Version']
            exact = re.search(r'\(=\s*([^ )]+)\)', dep)
            if exact and exact.group(1) != actual:
                raise ValueError(f'Version mismatch {dep_name}: {actual} != {exact.group(1)}')
            deps.append(dep.strip())
        payload = fetch(info['_base'] + info['Filename'])
        if digest(payload) != info['SHA256sum']:
            raise ValueError(f'Package checksum failed: {name}')
        with tarfile.open(fileobj=io.BytesIO(payload), mode='r:*') as ipk:
            member = next(m for m in ipk.getmembers()
                          if m.name.removeprefix('./').startswith('data.tar.'))
            member_file = ipk.extractfile(member)
            if member_file is None:
                raise ValueError(f'Invalid data member in {name}')
            data = member_file.read()
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as archive:
            archive.extractall(root, filter='tar')
            (info_dir / (name + '.list')).write_text('\n'.join(
                '/' + m.name.removeprefix('./') for m in archive.getmembers()) + '\n')
        # Keep opkg metadata honest: these are image-local dependency adaptations,
        # not installed 6.6 modules or a claim of FULLCONENAT/IPv6 support.
        info.pop('_base')
        info['Depends'] = ', '.join(deps)
        if builtin:
            info['X-Wayne-Kernel-Builtins'] = ', '.join(builtin)
        if unused:
            info['X-Wayne-Disabled-Feature-Depends'] = ', '.join(unused)
        info['Status'] = 'install ok installed'
        added[name] = info
        visiting.remove(name)

    for name in ('firewall', 'iptables-zz-legacy', 'dnsmasq'):
        install(name)
    for suffix in ('', '-save', '-restore'):
        link = root / ('usr/sbin/iptables' + suffix)
        link.unlink(missing_ok=True)
        link.symlink_to('xtables-legacy-multi')
    status.write_text('\n\n'.join('\n'.join(f'{k}: {v}' for k, v in p.items())
                                for p in old + list(added.values())) + '\n\n')
    return [{k: p[k] for k in ('Package', 'Version', 'Filename', 'SHA256sum')}
            for p in added.values()]


def install_wayne_router(root, repo):
    """Install fresh-flash LAN/DHCP/AP defaults and firewall-independent NAT."""
    install_wayne_wireless(root, repo)
    for name in ('network', 'dhcp', 'firewall'):
        copy(repo, root, 'overlay-openwrt/etc/config/' + name,
             'etc/config/' + name, executable=False)
    if VERSION == '25.12.1':
        # Match 25's odhcpd schema so its real first-boot migration is a no-op.
        # Keep 24's overlay untouched; both lines retain byte-preservation gates.
        dhcp = root / 'etc/config/dhcp'
        dhcp.write_text(dhcp.read_text().replace(
            "option leasefile '/tmp/hosts/odhcpd'", "option leasefile '/tmp/odhcpd.leases'").replace(
            "option piofolder '/tmp/odhcpd-piofolder'",
            "option piodir '/tmp/odhcpd-piodir'\n\toption hostsdir '/tmp/hosts'"))
    for path in ('etc/uci-defaults/90-usb0-lan', 'usr/sbin/legacy-lte-nat',
                 'etc/init.d/legacy-lte-nat', 'etc/hotplug.d/iface/95-legacy-lte-nat',
                 'etc/hotplug.d/net/20-br-lan-attach'):
        copy(repo, root, 'overlay-openwrt/' + path, path)
    for name, order in (('firewall', '19'), ('legacy-lte-nat', '95'), ('dnsmasq', '19')):
        link = root / f'etc/rc.d/S{order}{name}'
        link.parent.mkdir(parents=True, exist_ok=True)
        link.unlink(missing_ok=True)
        link.symlink_to('../init.d/' + name)
    stop = root / 'etc/rc.d/K10legacy-lte-nat'
    stop.unlink(missing_ok=True)
    stop.symlink_to('../init.d/legacy-lte-nat')


def install_wifi(root):
    status = root / 'usr/lib/opkg/status'
    old = list(package_fields(status.read_text()))
    installed = {p['Package']: p for p in old}
    index = index_packages(package_fields(
        gzip.decompress(fetch(BASE + 'Packages.gz')).decode()), BASE)
    requested = ['iw', 'iwinfo', 'wpad-basic-mbedtls', 'wifi-scripts', 'wireless-regdb']
    added, visiting = {}, set()

    def install(name):
        if name in installed or name in added:
            return
        if name in visiting:
            raise ValueError(f'Dependency cycle {name}')
        if name.startswith('kmod-') or name == 'kernel':
            raise ValueError(f'Refusing foreign kernel dependency {name}')
        visiting.add(name)
        info = index[name]
        for dep in info.get('Depends', '').split(','):
            if not dep.strip():
                continue
            # Stop if a new alternative dependency appears; never guess a provider.
            if '|' in dep:
                raise ValueError(f'Unsupported alternative {dep}')
            dep_name = dep.strip().split()[0]
            install(dep_name)
            exact = re.search(r'\(=\s*([^ )]+)\)', dep)
            actual = (installed.get(dep_name) or added[dep_name])['Version']
            if exact and exact.group(1) != actual:
                raise ValueError(f'Version mismatch {dep_name}: {actual} != {exact.group(1)}')
        payload = fetch(BASE + info['Filename'])
        if digest(payload) != info['SHA256sum']:
            raise ValueError(f'Package checksum failed: {name}')
        with tarfile.open(fileobj=io.BytesIO(payload), mode='r:*') as ipk:
            m = next(m for m in ipk.getmembers() if m.name.removeprefix('./').startswith('data.tar.'))
            member_file = ipk.extractfile(m)
            if member_file is None:
                raise ValueError(f'Invalid data member in {name}')
            data = member_file.read()
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as archive:
            archive.extractall(root, filter='tar')
        added[name] = {key: value for key, value in dict(info, Status='install ok installed').items()
                       if not key.startswith('_')}
        info_dir = root / 'usr/lib/opkg/info'
        (info_dir / (name + '.list')).write_text('\n'.join('/' + m.name.removeprefix('./') for m in tarfile.open(fileobj=io.BytesIO(data)).getmembers()) + '\n')
        visiting.remove(name)

    for name in requested:
        install(name)
    # Native ieee80211 hotplug can detect a late PHY before the WLAN loader.
    disable_wifi_autostart(root)
    # Drop metadata for the removed generic kernel modules: they cannot load
    # into the vendor kernel. This is an overlay assembly, not an opkg upgrade.
    keep = [p for p in old if p['Package'] != 'kernel' and not p['Package'].startswith('kmod-')]
    status.write_text('\n\n'.join('\n'.join(f'{k}: {v}' for k, v in p.items()) for p in keep + list(added.values())) + '\n\n')
    for name in installed:
        if name == 'kernel' or name.startswith('kmod-'):
            for path in (root / 'usr/lib/opkg/info').glob(name + '.*'):
                path.unlink()
    return [{k: p[k] for k in ('Package', 'Version', 'Filename', 'SHA256sum')} for p in added.values()]


def patch_ipa_netport(root):
    """Let ModemManager's hotplug report the IPA netdev `rmnet_ipa0`.

    OpenWrt ships ModemManager with `-Dudev=false` and no `77-mm-qcom-soc.rules`;
    port events reach the daemon only via `/etc/hotplug.d/*` scripts calling
    `mm_report_event()` in `modemmanager.common`. That helper suppresses *virtual*
    netdevs (sysfspath containing `/virtual/`) except a fixed allowlist
    (`qmapmux*`/`qmimux*`/`mbimmux*`), returning 1 for everything else. `rmnet_ipa0`
    lives at `/sys/devices/virtual/net/rmnet_ipa0`, so the mux-noise filter swallows
    the IPA data port, and the `qcom-soc` plugin never pairs it with the QMI control
    port -> "Failed to find a net port in the QMI modem".

    Add `rmnet_ipa*` to the allowlist so the IPA netdev is reported. The plugin
    (MM >= 1.20 supports QRTR+IPA) then pairs control+net into one modem object and
    runs the IPA 'DPM Open Port' sequence that binds the hardware TX/RX endpoints.
    This is the durable fix for the SDM660 built-in SoC modem data-call under OpenWrt.
    Idempotent: skips cleanly if already patched or the file is absent.
    """
    common = root / 'usr/share/ModemManager/modemmanager.common'
    if not common.is_file():
        raise ValueError('modemmanager.common not found; cannot patch IPA netport')
    text = common.read_text()
    if 'rmnet_ipa' in text:
        return  # already patched
    comment = ('# IPA data port of the built-in Qualcomm SoC modem (sdm660):\n'
               '# must be reported so the qcom-soc plugin pairs it with the QMI\n'
               '# control port and runs the IPA DPM Open Port TX/RX binding.\n')
    # Anchor on the stable `mbimmux` mux arm terminator immediately followed by the
    # catch-all `*)`. Tolerant of quoting/indent/return-form differences between
    # ModemManager releases (master ends the fallthrough with `return 1`; 24.10 uses
    # bare `return` — we do NOT anchor on the return form). Insert the `rmnet_ipa*`
    # case just before the catch-all `*)` so only that arm is affected.
    arm_re = (r'([ \t]*)(["\']?)mbimmux(["\']?)[ \t]*\*[ \t]*\)\n'
              r'(?:.*?\n)*?[ \t]*;;[ \t]*\n'
              r'([ \t]*)\*[ \t]*\)[ \t]*\n')
    m = re.search(arm_re, text)
    if not m:
        raise ValueError('mux-allowlist fallthrough not found; upstream file changed')
    indent = m.group(1)
    star_at = m.start(4)  # start of the catch-all `*)` line
    comment_block = ''.join(indent + c + '\n' for c in comment.rstrip('\n').split('\n'))
    insert = (f'{indent}"rmnet_ipa"*)\n'
              f'{indent}\tmm_log "debug" "IPA netdevice $name"\n'
              f'{indent}\t;;\n')
    common.write_text(text[:star_at] + comment_block + insert + text[star_at:])


def patch_qcom_soc_rule(root):
    """Tag the driver-less IPA netdev so the qcom-soc plugin claims it.

    MM ships `/lib/udev/rules.d/77-mm-qcom-soc.rules`, which routes Qualcomm SoC
    ports to `mm_qcom_soc_process` (setting ID_MM_QCOM_SOC=1 + ID_MM_PHYSDEV_UID=
    qcom-soc) by matching `SUBSYSTEM=="net", DRIVERS=="ipa"`. But the sdm660 IPA
    data netdev `rmnet_ipa0` is a *virtual* netdev (`/sys/devices/virtual/net/
    rmnet_ipa0`) with NO driver link, so `DRIVERS=="ipa"` never matches, the rule
    skips it, the tag is never set, and the qcom-soc plugin's driver check filters
    the port -> "Failed to find a net port in the QMI modem".

    MM is built `-Dudev=false` but parses udev rules itself, so adding a
    KERNEL-based match makes MM tag the netdev, which both allowlists it past the
    port filter AND binds it (ID_MM_PHYSDEV_UID=qcom-soc) into the same device as
    the QRTR control port -> the modem is created with BOTH ports. Device-verified
    2026-11-28: mmcli -L then shows the full QUALCOMM modem
    (firmware MPSS.AT.3.1-00777-SDM660, ports qrtr0 (qmi) + rmnet_ipa0 (net)).
    Idempotent.
    """
    rule = root / 'lib/udev/rules.d/77-mm-qcom-soc.rules'
    if not rule.is_file():
        raise ValueError('77-mm-qcom-soc.rules not found; cannot patch qcom-soc rule')
    text = rule.read_text()
    if 'rmnet_ipa' in text:
        return  # already patched
    # Insert a KERNEL-based match for the driver-less IPA netdev at the TOP of the
    # rule set (right after the leading "# do not edit" header), BEFORE the
    # ACTION!="add|change|move|bind" fallthrough. It MUST be standalone lines:
    # MM is built -Dudev=false and parses these rules itself, and its parser does
    # NOT honour a mid-line '#'. Gluing the comment inline after a comma (the old
    # behaviour, inserted at the first GOTO) produced a line like
    #   ACTION!="...", # comment...
    # which MM parsed as a rule token -> "Invalid rule item, missing operator" ->
    # the WHOLE rule file aborted, rmnet_ipa0 was never tagged, and MM discarded
    # the modem with "Failed to find a net port in the QMI modem". Verified
    # on-device 2026-11-29: with standalone comment lines the parse error is gone
    # and rmnet_ipa0 gets ID_MM_QCOM_SOC=1 + ID_MM_PHYSDEV_UID=qcom-soc and joins
    # the qcom-soc device (paired with the QRTR control port). Idempotent.
    header = '# do not edit this file, it will be overwritten on update\n'
    if header not in text:
        raise ValueError('qcom-soc rule header not found; upstream file changed')
    insert = ('# sdm660 IPA data netdev is a driver-less virtual netdev, so the\n'
              '# DRIVERS=="ipa" match below never hits. Match by KERNEL instead so\n'
              '# MM tags it (ID_MM_QCOM_SOC + ID_MM_PHYSDEV_UID=qcom-soc) and the\n'
              '# qcom-soc plugin pairs it with the QRTR control port.\n'
              'SUBSYSTEM=="net", KERNEL=="rmnet_ipa*", GOTO="mm_qcom_soc_process"\n'
              '\n')
    # Only insert if not already present (idempotence beyond the 'rmnet_ipa' check).
    text = text.replace(header, header + '\n' + insert, 1)
    rule.write_text(text)


def patch_radio_preconnect(root):
    """Restore after netifd's default mode/registration writes, before bearer setup."""
    proto = root / 'lib/netifd/proto/modemmanager.sh'
    text = proto.read_text()
    marker = '# Wayne saved radio policy: after registration, before connect.'
    if marker in text:
        return
    anchor = '\t# Wayne post-registration readiness: re-enable only if disabled.'
    if anchor not in text:
        anchor = '\t# setup connect args; APN mandatory (even if it may be empty)'
    if text.count(anchor) != 1:
        raise ValueError('Unknown modemmanager netifd pre-connect contract')
    hook = (f'\t{marker}\n'
            '\tif [ -x /usr/lib/wayne/wayne-radio-boot ]; then\n'
            '\t\t/usr/lib/wayne/wayne-radio-boot preconnect || logger -t wayne-radio "safe restore skipped; connecting with baseline policy"\n'
            '\tfi\n\n')
    proto.write_text(text.replace(anchor, hook + anchor, 1))


def install_modem(root):
    """Install ModemManager + LuCI glue so the built-in sdm660 modem is
    controllable from OpenWrt. ModemManager's `qcom-soc` plugin speaks QMI
    over QRTR and runs the IPA 'DPM Open Port' sequence that binds the
    hardware TX/RX endpoints — the step the bare WDS requests were missing.
    Packages live across the base/packages/luci feeds, so the index is merged.

    WAYNE_QMI_FEED, when set by the SDK lane, is a directory containing the
    locally rebuilt libqrtr-glib/libqmi/qmi-utils IPKs. Those three packages
    deliberately replace any stock copies in the rootfs; otherwise the image
    could carry the patched proxy source in CI but still boot the old binary.
    """
    status = root / 'usr/lib/opkg/status'
    old = list(package_fields(status.read_text()))
    installed = {p['Package']: p for p in old}
    local_qmi = {}
    qmi_feed = os.environ.get('WAYNE_QMI_FEED', '').strip()
    if qmi_feed:
        feed = Path(qmi_feed).resolve()
        if not feed.is_dir():
            raise ValueError(f'Wayne QMI feed is not a directory: {feed}')
        for path in sorted(feed.glob('*.ipk')):
            with tarfile.open(path, mode='r:*') as package:
                control = next((m for m in package.getmembers()
                                if m.name.removeprefix('./').startswith('control.tar.')), None)
                if control is None:
                    raise ValueError(f'QMI package has no control member: {path}')
                stream = package.extractfile(control)
                if stream is None:
                    raise ValueError(f'QMI package control member unreadable: {path}')
                with tarfile.open(fileobj=io.BytesIO(stream.read()), mode='r:*') as archive:
                    control_file = next((m for m in archive.getmembers()
                                         if m.name.removeprefix('./') == 'control'), None)
                    if control_file is None:
                        raise ValueError(f'QMI package has no control record: {path}')
                    record = archive.extractfile(control_file)
                    if record is None:
                        raise ValueError(f'QMI package control record unreadable: {path}')
                    fields = dict(line.split(': ', 1) for line in
                                  record.read().decode().splitlines() if ': ' in line)
            name = fields.get('Package')
            if name in ('libqrtr-glib', 'libqmi', 'qmi-utils'):
                local_qmi[name] = (dict(fields, Filename=path.name,
                                        SHA256sum=digest(path.read_bytes())), path)
        if set(local_qmi) != {'libqrtr-glib', 'libqmi', 'qmi-utils'}:
            raise ValueError('WAYNE_QMI_FEED must contain libqrtr-glib, libqmi and qmi-utils')
        # Remove stock files and records before the local dependency walk.
        info_dir = root / 'usr/lib/opkg/info'
        for name in local_qmi:
            manifest = info_dir / (name + '.list')
            if manifest.exists():
                for entry in manifest.read_text().splitlines():
                    path = root / entry.lstrip('/')
                    if '..' in Path(entry).parts:
                        raise ValueError(f'Unsafe package path: {entry}')
                    if path.is_symlink() or path.is_file():
                        path.unlink()
            for path in info_dir.glob(name + '.*'):
                path.unlink()
            installed.pop(name, None)
    index = {}
    for base in PKG_REPOS.values():
        text = gzip.decompress(fetch(base + 'Packages.gz')).decode()
        merge_index(index, package_fields(text), base)
    for name, (info, path) in local_qmi.items():
        index[name] = dict(info, _base='__wayne_local_qmi__', _path=path)
    requested = ['modemmanager', 'luci-proto-modemmanager', 'qmi-utils',
                 'luci-theme-aurora', 'luci-app-aurora-config',
                 'luci-theme-shadcn']
    added, visiting = {}, set()

    def install(name):
        if name in installed or name in added:
            return
        if name in visiting:
            raise ValueError(f'Dependency cycle {name}')
        if name.startswith('kmod-') or name == 'kernel':
            raise ValueError(f'Refusing foreign kernel dependency {name}')
        if name not in index:
            raise ValueError(f'Package not found in any feed: {name}')
        visiting.add(name)
        info = index[name]
        base = info['_base']
        for dep in info.get('Depends', '').split(','):
            if not dep.strip():
                continue
            if '|' in dep:
                raise ValueError(f'Unsupported alternative {dep}')
            dep_name = dep.strip().split()[0]
            install(dep_name)
            exact = re.search(r'\(=\s*([^ )]+)\)', dep)
            actual = (installed.get(dep_name) or added[dep_name])['Version']
            if exact and exact.group(1) != actual:
                raise ValueError(f'Version mismatch {dep_name}: {actual} != {exact.group(1)}')
        local_path = info.get('_path')
        payload = (local_path.read_bytes() if isinstance(local_path, Path)
                   else fetch(str(base) + str(info['Filename'])))
        if digest(payload) != info['SHA256sum']:
            raise ValueError(f'Package checksum failed: {name}')
        with tarfile.open(fileobj=io.BytesIO(payload), mode='r:*') as ipk:
            m = next(m for m in ipk.getmembers() if m.name.removeprefix('./').startswith('data.tar.'))
            member_file = ipk.extractfile(m)
            if member_file is None:
                raise ValueError(f'Invalid data member in {name}')
            data = member_file.read()
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as archive:
            archive.extractall(root, filter='tar')
        added[name] = {key: value for key, value in dict(info, Status='install ok installed').items()
                       if not key.startswith('_')}
        info_dir = root / 'usr/lib/opkg/info'
        (info_dir / (name + '.list')).write_text('\n'.join('/' + m.name.removeprefix('./') for m in tarfile.open(fileobj=io.BytesIO(data)).getmembers()) + '\n')
        visiting.remove(name)

    for name in requested:
        install(name)
    proxy = root / 'usr/libexec/qmi-proxy'
    if not proxy.is_file() or not os.access(proxy, os.X_OK):
        raise ValueError('qmi-utils did not provide executable /usr/libexec/qmi-proxy')
    mm = installed.get('modemmanager') or added.get('modemmanager', {})
    if mm.get('Version') != '1.22.0-r24':
        raise ValueError('Wayne requires managed ModemManager 1.22.0-r24; check override feed')
    patch_ipa_netport(root)
    patch_qcom_soc_rule(root)
    # Reapply after installing the package; opkg payloads contain stock wrappers.
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        'mm_startup', Path(__file__).with_name('patch-mm-startup.py'))
    assert spec is not None and spec.loader is not None
    startup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(startup)
    startup.patch_startup(root)
    patch_radio_preconnect(root)
    keep = [p for p in old if p['Package'] != 'kernel' and not p['Package'].startswith('kmod-')]
    status.write_text('\n\n'.join('\n'.join(f'{k}: {v}' for k, v in p.items()) for p in keep + list(added.values())) + '\n\n')
    return [{k: p[k] for k in ('Package', 'Version', 'Filename', 'SHA256sum')} for p in added.values()]


def install_utils(root):
    """Install utility packages (SFTP, network diagnostics, monitoring).

    Packages live across base + community feeds, so the index is merged over
    PKG_REPOS (install_wifi only searches base). Dependency resolution mirrors
    install_modem: walks Depends transitively, refuses foreign kernel/kmod
    deps, verifies SHA256, and writes opkg list/status entries so the overlay
    stays a consistent opkg database (not a bare tar overwrite).
    """
    status = root / 'usr/lib/opkg/status'
    old = list(package_fields(status.read_text()))
    installed = {p['Package']: p for p in old}
    # Installed virtual packages are satisfied too: the base rootfs's firewall4
    # and our legacy firewall replacement both Provide uci-firewall, which has
    # no standalone armsr feed ipk. Keep the provider's real status record and
    # the consumer's Depends intact; never invent an installed virtual package.
    for p in old:
        if p.get('Status', '').split()[-1:] != ['installed']:
            continue
        for provided in p.get('Provides', '').split(','):
            provided = provided.strip()
            if provided:
                installed.setdefault(provided, p)
    index = {}
    # Merge the target-built userspace feed too: dockerd (via luci-app-dockerman)
    # Depends on iptables-mod-extra / ip6tables, which the armsr target publishes
    # ONLY in TARGET_PACKAGES, not in base/packages/luci. Without it dockerman
    # fails with "Package not found in any feed". kmod-*/kernel entries from this
    # feed are still refused by the install() guard below.
    for base in (*PKG_REPOS.values(), TARGET_PACKAGES):
        text = gzip.decompress(fetch(base + 'Packages.gz')).decode()
        merge_index(index, package_fields(text), base)
    # NB: no 'wget' — it's a busybox applet on OpenWrt, not a standalone package
    # (feeds only ship wget-nossl/wget-ssl). Requesting 'wget' fails install_utils
    # with "Package not found in any feed". busybox wget is already present.
    requested = ['openssh-sftp-server', 'curl', 'tcpdump',
                 'ethtool', 'ip-full', 'htop', 'procps-ng', 'rsync',
                 'luci-app-sms-manager',
                 'ucode', 'ucode-mod-fs', 'ucode-mod-uci', 'flock', 'rpcd-mod-file',
                 'sms-tool',  # sms-manager reads SMS via sms-tool (official feed).
                 # The dedicated modem app (dashboard + modem + radio tabs) from
                 # the wayne feed. It replaces luci-app-wayne-modem and
                 # luci-app-wayne-radio: one package, one ACL, one menu entry.
                 # Since 1.2.0-r2 its Depends are all userspace and resolve from
                 # the feed as published; KMOD_STRIP_PACKAGES holds a no-op
                 # entry so a re-added kmod dep cannot block the install.
                 'luci-app-wayne-modemmanager',
                 # Requested app packages (kanban: "add 8 LuCI apps").
                 # Official 24.10 feeds:
                 'adguardhome',           # packages feed; DNS ad-blocking
                 'luci-app-dockerman',    # luci feed; Docker host UI. Its docker
                                          # backend hard-deps kmod-* the armsr
                                          # target never publishes; filter_deps
                                          # strips those (vendor kernel builds the
                                          # needed plumbing in). See KMOD_STRIP_*.
                 ]
    if COMMUNITY_FEED:
        # Compiled from source against the 24.10 SDK by
        # build-community-packages.yml and resolved from the LOCAL community
        # feed. Only requested when that feed is wired in, so a build that
        # skips the community step still assembles.
        requested += [
            'luci-app-guest-wifi',           # kenzok8
            'luci-app-store',                # kenzok8
            'luci-app-advanced',             # kenzok8
            'luci-app-tailscale-community',  # Tokisaki-Galaxy
            'luci-app-mini-diskmanager',     # 4IceG
        ]
    # NOTE: 'luci-app-lite-watchdog' (4IceG) is deliberately NOT requested —
    # it needs USB-serial host kmods the vendor kernel lacks; shipping a
    # kmod-stripped copy would install a UI whose watchdog function cannot run
    # on this device. Documented blocker (README "Package blockers").
    added, visiting = {}, set()

    def install(name):
        if name in installed or name in added:
            return
        if name in visiting:
            raise ValueError(f'Dependency cycle {name}')
        if name.startswith('kmod-') or name == 'kernel':
            raise ValueError(f'Refusing foreign kernel dependency {name}')
        if name not in index:
            providers = [p['Package'] for p in index.values()
                         if name in [v.strip() for v in p.get('Provides', '').split(',')]]
            if len(providers) != 1:
                raise ValueError(f'Package not found in any feed: {name}'
                                 + (f' (ambiguous providers: {providers})' if providers else ''))
            provider = providers[0]
            install(provider)
            # Keep only the actual provider in opkg status. The alias is used
            # for dependency/version resolution, including providers added now.
            installed[name] = installed.get(provider) or added[provider]
            return
        visiting.add(name)
        info = index[name]
        base = info['_base']
        if name == WAYNE_APP_NAME and info['Version'] != WAYNE_APP_PIN:
            raise ValueError(
                f'{name} pin mismatch: the feed resolves {info["Version"]}, '
                f'but this ROM pins {WAYNE_APP_PIN}; republish the pinned build '
                f'or bump WAYNE_APP_PIN deliberately')
        # Strip allow-listed unsatisfiable kmod deps (dockerman) so the walker
        # never recurses into a kmod-* package, then record the stripped
        # Depends so the shipped opkg status matches what is actually satisfied.
        deps = filter_deps(name, info.get('Depends', ''))
        for dep in deps.split(','):
            if not dep.strip():
                continue
            if '|' in dep:
                raise ValueError(f'Unsupported alternative {dep}')
            dep_name = dep.strip().split()[0]
            install(dep_name)
            exact = re.search(r'\(=\s*([^ )]+)\)', dep)
            actual = (installed.get(dep_name) or added[dep_name])['Version']
            if exact and exact.group(1) != actual:
                raise ValueError(f'Version mismatch {dep_name}: {actual} != {exact.group(1)}')
        local_path = info.get('_path')
        payload = (local_path.read_bytes() if isinstance(local_path, Path)
                   else fetch(str(base) + str(info['Filename'])))
        if digest(payload) != info['SHA256sum']:
            raise ValueError(f'Package checksum failed: {name}')
        with tarfile.open(fileobj=io.BytesIO(payload), mode='r:*') as ipk:
            m = next(m for m in ipk.getmembers() if m.name.removeprefix('./').startswith('data.tar.'))
            member_file = ipk.extractfile(m)
            if member_file is None:
                raise ValueError(f'Invalid data member in {name}')
            data = member_file.read()
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as archive:
            archive.extractall(root, filter='tar')
        added[name] = dict(info, Status='install ok installed', Depends=deps)
        info_dir = root / 'usr/lib/opkg/info'
        (info_dir / (name + '.list')).write_text('\n'.join('/' + m.name.removeprefix('./') for m in tarfile.open(fileobj=io.BytesIO(data)).getmembers()) + '\n')
        visiting.remove(name)

    for name in requested:
        install(name)
    keep = [p for p in old if p['Package'] != 'kernel' and not p['Package'].startswith('kmod-')]
    status.write_text('\n\n'.join('\n'.join(f'{k}: {v}' for k, v in p.items()) for p in keep + list(added.values())) + '\n\n')
    return [{k: p[k] for k in ('Package', 'Version', 'Filename', 'SHA256sum')} for p in added.values()]


def copy(repo, root, source, target, executable=True):
    path = root / target
    path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(repo / source, path)
    path.chmod(0o755 if executable else 0o644)


def install_wayne_community_services(repo, root):
    """Apply service integration after packages in both release lanes."""
    for path in ('etc/init.d/adguardhome', 'etc/config/adguardhome',
                 'usr/lib/wayne/wayne-adguardhome',
                 'etc/uci-defaults/98-wayne-dockerd'):
        copy(repo, root, 'overlay-openwrt/' + path, path,
             executable=not path.startswith('etc/config/'))
    # Use the packaged dockerd init (not /etc/init.d/docker). Its native UCI
    # generator and firewall hooks must remain intact. APK offline installs
    # do not enable it; stage the boot link as well as the first-boot hook.
    rc = root / 'etc/rc.d'
    rc.mkdir(parents=True, exist_ok=True)
    link = rc / 'S99dockerd'
    link.unlink(missing_ok=True)
    link.symlink_to('../init.d/dockerd')


def install_wayne_dbus(repo, root):
    """Replace the package init after installation on both opkg and APK lanes."""
    copy(repo, root, 'overlay-openwrt/etc/init.d/dbus', 'etc/init.d/dbus')


def install_wayne_sysntpd(repo, root):
    """Stock sysntpd minus the ujail bundle: procd_add_jail aborts on this kernel.

    The 25.12 SDK builds ujail with CAP_LAST_CAP=40 while the vendor 4.19 kernel
    stops at CAP_AUDIT_READ (37), so the capability drop loop fails and ntpd
    never execs - procd logs 'in a crash loop N crashes, 0 seconds since last
    crash' every 5 s. Same workaround as dbus and wpad."""
    copy(repo, root, 'overlay-openwrt/etc/init.d/sysntpd', 'etc/init.d/sysntpd')


def install_wayne_power_storage(repo, root):
    """Ship default-enabled charge inhibition and non-destructive Android media exposure."""
    paths = (
        'etc/config/wayne-charge', 'etc/init.d/wayne-charge',
        'etc/init.d/wayne-sdcard', 'usr/lib/wayne/charge.uc',
        'usr/lib/wayne/charge-loop', 'usr/lib/wayne/sdcard-mount',
        'usr/libexec/rpcd/wayne.charge',
        'usr/share/rpcd/acl.d/luci-app-wayne-charge.json',
    )
    for path in paths:
        copy(repo, root, 'overlay-openwrt/' + path, path,
             executable=path.startswith(('etc/init.d/', 'usr/libexec/')) or
             path in ('usr/lib/wayne/charge-loop', 'usr/lib/wayne/sdcard-mount'))
    rc = root / 'etc/rc.d'
    rc.mkdir(parents=True, exist_ok=True)
    for link, service in (('S90wayne-charge', 'wayne-charge'),
                          ('K10wayne-charge', 'wayne-charge'),
                          ('S12wayne-sdcard', 'wayne-sdcard'),
                          ('K89wayne-sdcard', 'wayne-sdcard')):
        target = rc / link
        target.unlink(missing_ok=True)
        target.symlink_to('../init.d/' + service)


def install_wayne_dashboard(repo, root):
    """Add the home/status include, narrow RPC endpoint and shadcn default."""
    paths = [
        'usr/libexec/rpcd/wayne.dashboard',
        'usr/lib/wayne/dashboard.uc',
        'usr/share/rpcd/acl.d/luci-app-wayne-dashboard.json',
        'www/luci-static/resources/view/status/include/10_system.js',
        'etc/uci-defaults/99-wayne-dashboard',
    ]
    for path in paths:
        copy(repo, root, 'overlay-openwrt/' + path, path,
             executable=path in ('usr/libexec/rpcd/wayne.dashboard',
                                 'etc/uci-defaults/99-wayne-dashboard'))


def install_wayne_modem_menu(repo, root):
    """Own the dedicated parent independently of optional community packages.

    Also ship the hostname-derived menu-title generator: ucode backend, a boot
    init job, a first-boot uci-defaults enabler, and a hotplug uci hook so a
    live `uci commit system` hostname change re-runs it. LuCI's menu index
    cache invalidates on the JSON file mtime, so a regenerated title shows up
    on the next page load.
    """
    paths = ['usr/share/luci/menu.d/' + name + '.json' for name in (
        'wayne-modem-section', 'luci-app-sms-manager')]
    for path in paths:
        copy(repo, root, 'overlay-openwrt/' + path, path, executable=False)
    # Hostname-derived menu titles (boot + first-boot + live uci commit).
    for path in ('usr/lib/wayne/wayne-menu-title.uc',
                 'etc/init.d/wayne-menu-title',
                 'etc/uci-defaults/99-wayne-menu-title',
                 'etc/hotplug.d/uci/11-wayne-menu-title'):
        copy(repo, root, 'overlay-openwrt/' + path, path,
             executable=not path.endswith('.uc'))
    rc = root / 'etc/rc.d'
    rc.mkdir(parents=True, exist_ok=True)
    link = rc / 'S95wayne-menu-title'
    link.unlink(missing_ok=True)
    link.symlink_to('../init.d/wayne-menu-title')
    link = rc / 'K10wayne-menu-title'
    link.unlink(missing_ok=True)
    link.symlink_to('../init.d/wayne-menu-title')


def install_wayne_radio(repo, root):
    """Install the MM-owned radio UI and passive, cached readout service."""
    paths = [
        'etc/config/wayne-radio', 'etc/init.d/wayne-radio',
        'etc/init.d/wayne-radio-boot', 'usr/lib/wayne/wayne-radio-boot',
        'usr/lib/wayne/radio-lib.uc', 'usr/lib/wayne/wayne-radio.uc',
        'usr/lib/wayne/wayne-radio-status', 'usr/lib/wayne/wayne-radio-ctl',
        'usr/lib/wayne/wayne-radio-daemon',
    ]
    executable = {'etc/init.d/wayne-radio', 'etc/init.d/wayne-radio-boot',
                  'usr/lib/wayne/wayne-radio-boot',
                  'usr/lib/wayne/wayne-radio-status',
                  'usr/lib/wayne/wayne-radio-ctl', 'usr/lib/wayne/wayne-radio-daemon'}
    for path in paths:
        copy(repo, root, 'overlay-openwrt/' + path, path, executable=path in executable)
    rc = root / 'etc/rc.d'
    rc.mkdir(parents=True, exist_ok=True)
    link = rc / 'S96wayne-radio'
    link.unlink(missing_ok=True)
    link.symlink_to('../init.d/wayne-radio')
    link = rc / 'S99wayne-radio-boot'
    link.unlink(missing_ok=True)
    link.symlink_to('../init.d/wayne-radio-boot')


def complete_enabled_service_links(root, check=False):
    """Match rc.common enable: a START link alone fails enabled() with STOP set."""
    for start in sorted((root / 'etc/rc.d').glob('S[0-9][0-9]*')):
        name = start.name[3:]
        init = root / 'etc/init.d' / name
        if not start.is_symlink() or start.readlink() != Path('../init.d') / name:
            raise ValueError(f'Unexpected service start link: {start}')
        text = init.read_text()
        stop = re.search(r'^STOP=(\d{1,2})\s*$', text, re.MULTILINE)
        if not stop:
            if re.search(r'^STOP=', text, re.MULTILINE):
                raise ValueError(f'Non-literal STOP in {init}')
            continue
        link = root / f'etc/rc.d/K{int(stop[1]):02d}{name}'
        target = Path('../init.d') / name
        if check:
            assert link.is_symlink() and link.readlink() == target, \
                f'Incomplete rc.common enablement: {link}'
        else:
            link.unlink(missing_ok=True)
            link.symlink_to(target)


def configure_console(root):
    inittab = root / 'etc/inittab'
    rows = [r for r in inittab.read_text().splitlines() if not r.startswith('ttyGS0:')]
    inittab.write_text('\n'.join(rows + ['ttyGS0::askfirst:/usr/libexec/login.sh']) + '\n')


def validate_console(data):
    expected = b'ttyGS0::askfirst:/usr/libexec/login.sh'
    if not data.endswith(b'\n') or data.splitlines().count(expected) != 1 or b'login.sh\\n' in data:
        raise ValueError('ttyGS0 login record malformed: require one LF-terminated executable path')


def require_wlfw_helper(repo):
    """Reject missing/wrong-host WLFW artifacts before creating an output tree."""
    helper = repo / 'build/wlfw-out/wayne-wlfw'
    hint = 'Run bash scripts/build-wlfw.sh build/wlfw-out before assembly'
    if not helper.is_file() or not os.access(helper, os.X_OK):
        raise ValueError(f'WLFW helper missing or not executable: {helper}. {hint}')
    header = helper.read_bytes()[:20]
    if (len(header) < 20 or header[:6] != b'\x7fELF\x02\x01'
            or struct.unpack_from('<H', header, 18)[0] != 183):
        raise ValueError(f'WLFW helper must be a little-endian ELF64 aarch64 binary. {hint}')
    return helper


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--source-run', required=True)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    require_wlfw_helper(repo)
    root = args.out.resolve()
    root.mkdir(parents=True, exist_ok=False)
    original = next(args.source.rglob('openwrt-initramfs.cpio.gz'))
    kernel = next(args.source.rglob('Image.gz-dtb')).read_bytes()
    plain = zlib.decompressobj(31).decompress(kernel)
    match = re.search(rb'Linux version ([^ ]+) [^\0]+', plain)
    if match is None:
        raise ValueError('Kernel banner missing')
    banner = match.group(0).decode()
    kv = banner.split()[2]
    base = fetch(ROOTFS_URL)
    if digest(base) != ROOTFS_SHA256:
        raise ValueError('Rootfs checksum failed')
    with tarfile.open(fileobj=io.BytesIO(base), mode='r:gz') as archive:
        archive.extractall(root, filter='tar')
    shutil.rmtree(root / 'lib/modules', ignore_errors=True)
    # Reuse modules and static daemon from the SAME compiled-kernel artifact.
    for name, mode, data in newc(gzip.decompress(original.read_bytes())):
        if name.startswith(f'lib/modules/{kv}/') or name == f'lib/modules/{kv}' or name in ('usr/bin/rmtfs', 'bin/busybox-static'):
            write_entry(root, name, mode, data)
    modules = root / 'lib/modules' / kv
    ko = modules / 'kernel/drivers/soc/qcom/modem-boot.ko'
    if not ko.is_file():
        raise ValueError('Matching modem-boot.ko absent')
    for path in sorted(modules.rglob('*.ko')):
        flat = modules / path.name
        if path != flat:
            if flat.exists() or flat.is_symlink():
                raise ValueError(f'Flat module collision: {flat}')
            flat.symlink_to(path.relative_to(modules))
    # One native LF record, verified below. Never append literal backslash-n.
    configure_console(root)
    validate_console((root / 'etc/inittab').read_bytes())
    for source, target, *mode in [
        ('overlay-openwrt/init', 'init'),
        ('overlay-common/usb-gadget.sh', 'usb-gadget.sh'),
        # Persistent layout: init.d/usb-gadget sources this path on the ROM
        # (the root-level copy above is RAM/bootstrap-only and is stripped
        # from the ROM tar).
        ('overlay-common/usb-gadget.sh', 'usr/lib/wayne/usb-gadget.sh'),
        ('overlay-openwrt/usb-gadget.init', 'etc/init.d/usb-gadget'),
        ('overlay-openwrt/usr/sbin/wayne-ota', 'usr/sbin/wayne-ota'),
        # wayne-sysupgrade: parses wayne-sysupgrade.bin (WAYNEUP1 header +
        # boot.img + rootfs.tar.gz) and calls wayne-ota to stage + flash.
        # Lets the user OTA from the running system: sftp the .bin, run
        # wayne-sysupgrade, done. No PC + sideload needed.
        ('overlay-openwrt/usr/lib/wayne/wayne-sysupgrade', 'usr/lib/wayne/wayne-sysupgrade'),
        # Native sysupgrade platform hooks: replace the stock armsr platform.sh
        # (which fails with "Unable to determine upgrade device" because Wayne
        # has no root= PARTUUID / EFI disk) with hooks that accept ONLY the
        # WAYNEUP1 container and delegate to wayne-sysupgrade -> wayne-ota.
        # Makes `sysupgrade --test/-c wayne-sysupgrade.bin` and the LuCI manual
        # firmware upload work; boot/system are found by wayne-ota's PARTNAME
        # lookup, so no modem/vendor/userdata partition is ever written.
        ('overlay-openwrt/lib/upgrade/platform.sh', 'lib/upgrade/platform.sh', False),
        ('scripts/screen.sh', 'root/screen.sh'),
        ('overlay-openwrt/etc/init.d/burnin-guard', 'etc/init.d/burnin-guard'),
        # The modem's diag task starves (dog_hb "Task starvation: diag" ->
        # ERR_FATAL) when nothing on the AP holds /dev/diag open. Stock
        # Android keeps qcrild on it all boot; this init service does the
        # same job on OpenWrt. Must be in every ROM.
        ('overlay-openwrt/etc/init.d/diag-reader', 'etc/init.d/diag-reader'),
        # wayne-diagd: /dev/diag drain that performs the DIAG ioctl msg-mask
        # handshake. A bare `cat` worked on the adios kernel, but the v2
        # kernel's diagchar driver returns EINVAL on a raw read until the
        # masks are set up (diag_copy_to_user_msg_mask err -22), so the drain
        # must speak the handshake. Built in CI (build-diagd.sh) and staged
        # into build/diagd-out/wayne-diagd before assemble runs. OPTIONAL: the
        # standalone test-rootfs job does not run build-diagd.sh, so if the
        # binary is absent we skip it and the diag-reader init falls back to
        # `cat` (best-effort drain) rather than failing the whole assemble.
        *([('build/diagd-out/wayne-diagd', 'usr/lib/wayne/wayne-diagd')]
          if (repo / 'build/diagd-out/wayne-diagd').exists() else []),
        # wayne-uim-activate: sends the raw QMI UIM ChangeProvisioningSession
        # (0x0038) once at boot to initialize the UIM provisioning state
        # machine — the root-caused fix for 'not-registered-searching'
        # (qmicli cannot send 0x0038; see tools/wayne-uim-activate.c). Built
        # in CI (build-uim-activate.sh), staged into
        # build/uim-activate-out/wayne-uim-activate. OPTIONAL: skip if absent
        # so a rootfs job that skips the build still assembles.
        *([('build/uim-activate-out/wayne-uim-activate', 'usr/lib/wayne/wayne-uim-activate')]
          if ((repo / 'build/uim-activate-out/wayne-uim-activate').exists()
              and (repo / 'build/uim-activate-out/wayne-uim-activate').stat().st_size > 0) else []),
        ('overlay-openwrt/etc/init.d/wayne-uim-activate', 'etc/init.d/wayne-uim-activate'),
        # wayne-dpm-open: run the IPA "DPM Open Port" QMI sequence once the
        # modem is online, so ModemManager's WDA Set-Data-Format on rmnet_ipa0
        # no longer fails with QMI error 48 'InvalidArgument' (kanban #1).
        # Uses the installed qmicli (qmi-utils); safe/reversible no-op if the
        # endpoint is already open. Ordered START=98 (before net-port replay
        # S99, so the endpoint is open when MM pairs the ports).
        ('overlay-openwrt/etc/init.d/wayne-dpm-open', 'etc/init.d/wayne-dpm-open'),
        # wayne-mm-netport: re-play the IPA net-port (rmnet_ipa0) add-event to a
        # running ModemManager. MM (S70) races the IPA netdev's add-event and
        # otherwise aborts modem creation with 'Failed to find a net port',
        # flapping the modem object. Re-firing the event after MM is up makes
        # the qrtr0 + rmnet_ipa0 pairing deterministic. Ordered START=98.
        ('overlay-openwrt/etc/init.d/wayne-mm-netport', 'etc/init.d/wayne-mm-netport'),
        ('overlay-openwrt/usr/lib/wayne/mm-netport-replay', 'usr/lib/wayne/mm-netport-replay'),
        ('overlay-openwrt/usr/lib/wayne/wayne-modem-ready', 'usr/lib/wayne/wayne-modem-ready'),
        ('overlay-openwrt/usr/lib/wayne/wayne-modem-guard', 'usr/lib/wayne/wayne-modem-guard'),
        ('overlay-openwrt/usr/lib/wayne/wayne-modem-quiesce.sh', 'usr/lib/wayne/wayne-modem-quiesce.sh'),
        ('overlay-openwrt/etc/init.d/wayne-modem-boot', 'etc/init.d/wayne-modem-boot'),
        # Bounded recovery for the boot where MM never discovers the modem: the
        # net-port event is reported once, so if it lands early nothing retries
        # and MM stays at 'No modems were found' until a reboot. Verified on
        # device 2026-12-19: re-reporting the event picked the modem up in 25 s.
        ('overlay-openwrt/usr/lib/wayne/wayne-modem-heal', 'usr/lib/wayne/wayne-modem-heal'),
        ('overlay-openwrt/usr/lib/wayne/wayne-qmi-proxy-control', 'usr/lib/wayne/wayne-qmi-proxy-control'),
        ('overlay-openwrt/etc/init.d/wayne-modem-heal', 'etc/init.d/wayne-modem-heal'),
        # LuCI "Wayne Modem" status/control app (luci-app-wayne-modem).
        # Backend helpers are STATELESS mmcli --output-json readers/drivers: the
        # modem state already lives in ModemManager, so the page queries it on
        # demand (client-side poll) instead of a resident poller. status.sh is a
        # read action; ctl.sh (connect/disconnect/enable/disable/restart-mm) is a
        # write action. The menu/ACL/view triple now ships inside the
        # luci-app-wayne-modemmanager package from the wayne feed, whose
        # acl.d/luci-app-wayne-modemmanager.json grants file.exec on exactly
        # these two helpers plus the radio helpers. Verified on device:
        # status.sh emits valid JSON through rpcd file.exec; ctl.sh
        # connect/disconnect cycle re-establishes the rmnet_data0 bearer.
        ('overlay-openwrt/usr/lib/wayne/wayne-modem-status.sh', 'usr/lib/wayne/wayne-modem-status.sh'),
        ('overlay-openwrt/usr/lib/wayne/wayne-modem-ctl.sh', 'usr/lib/wayne/wayne-modem-ctl.sh'),
        ('modem/rmtfs', 'etc/init.d/rmtfs'),
        ('scripts/modem-boot-trigger.init', 'etc/init.d/modem-boot-trigger'),
        # Keep one persistent QRTR QMI proxy under procd before ModemManager's
        # first probe. This removes the per-reprobe proxy spawn race diagnosed
        # in docs/lte-boot-qmi-transport-investigation.md.
        ('overlay-openwrt/etc/init.d/wayne-qmi-proxy', 'etc/init.d/wayne-qmi-proxy'),
        ('overlay-openwrt/etc/uci-defaults/90-usb0-lan', 'etc/uci-defaults/90-usb0-lan'),
        # Radio stack: the modem cannot come up (or stay up) without these
        # user-space services, and the WLAN loader depends on them too.
        ('modem/radio-bin/pd-mapper', 'usr/lib/wayne/radio/pd-mapper'),
        ('modem/radio-bin/qrtr-ns', 'usr/lib/wayne/radio/qrtr-ns'),
        ('modem/radio-bin/locator-query', 'usr/lib/wayne/radio/locator-query'),
        ('modem/radio-bin/qrtr-lookup', 'usr/lib/wayne/radio/qrtr-lookup'),
        ('modem/radio-bin/tqftpserv', 'usr/bin/tqftpserv'),
        ('overlay-openwrt/etc/init.d/pd-mapper', 'etc/init.d/pd-mapper'),
        ('overlay-openwrt/etc/init.d/tqftpserv', 'etc/init.d/tqftpserv'),
        ('overlay-openwrt/etc/init.d/qrtr-ns', 'etc/init.d/qrtr-ns'),
        ('overlay-openwrt/etc/init.d/wayne-wlan-fw', 'etc/init.d/wayne-wlan-fw'),
        ('overlay-openwrt/etc/init.d/wayne-wlfw', 'etc/init.d/wayne-wlfw'),
        ('overlay-openwrt/etc/init.d/wayne-wlan', 'etc/init.d/wayne-wlan'),
        ('overlay-openwrt/usr/lib/wayne/wlan-load.sh', 'usr/lib/wayne/wlan-load.sh'),
        ('overlay-openwrt/usr/lib/wayne/wlan-supervise.sh', 'usr/lib/wayne/wlan-supervise.sh'),
        ('overlay-openwrt/usr/lib/wayne/guest-mac.sh', 'usr/lib/wayne/guest-mac.sh'),
        # The WLFW userspace phase is built from the same source tree as the ROM.
        # Do not silently assemble a ROM with only the kernel-side ICNSS client.
        ('build/wlfw-out/wayne-wlfw', 'usr/lib/wayne/wayne-wlfw'),
        ('scripts/wifi-diag.sh', 'root/wifi-diag.sh'),
    ]:
        # trailing optional `False` => non-executable (0644); default is 0755.
        copy(repo, root, source, target, *(mode or []))
    (root / 'bin/busybox-static').chmod(0o755)
    # PD maps + modem firmware: PIL probes these by name from /lib/firmware.
    for m in ('MODEMR.JSN', 'MODEMUW.JSN'):
        copy(repo, root, 'modem/pd-maps/' + m, 'usr/share/wayne/pd-maps/' + m)
    fw = root / 'lib/firmware'
    fw.mkdir(parents=True, exist_ok=True)
    for src in sorted((repo / 'modem-firmware').iterdir()):
        if src.is_file():
            shutil.copyfile(src, fw / src.name)
    # PIL probes lowercase names on a case-sensitive rootfs; add lowercase
    # copies of the modem boot chain exactly like the 21.02 ROM does.
    for up in ('MBA.MBN', 'MODEM.MDT'):
        if (fw / up).is_file():
            shutil.copyfile(fw / up, fw / up.lower())
    # Service order must match each init script's own START= value: procd runs
    # /etc/rc.d/S<NN><name> in NN order, so a wrong NN silently changes ordering.
    # dbus MUST come up before the manually gated ModemManager start (MM speaks
    # to the system bus), and diag-reader must start BEFORE modem-boot-trigger
    # (97) so /dev/diag is already being drained when the modem comes online.
    # Do not create the package's usual S70modemmanager boot link: the
    # wayne-dpm-open oneshot starts MM only after DPM has been opened, re-asserted
    # after settling, and QRTR reachability has been confirmed.
    for name, order in [('qrtr-ns', 11), ('dbus', 60),
                        ('usb-gadget', 95), ('rmtfs', 95), ('wayne-wlan-fw', 95),
                        ('pd-mapper', 96), ('tqftpserv', 96),
                        ('modem-boot-trigger', 97), ('wayne-qmi-proxy', 97),
                        ('wayne-wlfw', 98),
                        ('wayne-wlan', 99),
                        ('burnin-guard', 99), ('diag-reader', 25),
                        # DPM, UIM activation and radio-online are synchronous
                        # prerequisites of MM's first probe inside this gate.
                        ('wayne-dpm-open', 98),
                        # Net-port replay must run AFTER modem-boot-trigger (97)
                        # so the modem subsystem is online and qrtr0 exists, and
                        # AFTER DPM-open (98) so the endpoint is open when MM
                        # pairs the ports.
                        ('wayne-modem-boot', 99),
                        ('wayne-mm-netport', 99),
                        # S99 on purpose: an S20 start (barbase8) re-reported the
                        # net port before MM's probe window settled and 2 of 2
                        # boots ended with no modem object (76 port flaps). Late
                        # start, real-stall-only action.
                        ('wayne-modem-heal', 99)]:
        link = root / f'etc/rc.d/S{order}{name}'
        link.unlink(missing_ok=True)
        link.symlink_to('../init.d/' + name)
    # The IPA use-after-free that reboot-looped the device is fixed in this
    # kernel (f997eb3), so the modem may auto-boot on the main ROM again.
    (root / 'etc/config/wayne-modem').write_text("config modem 'main'\n\toption allow_boot '1'\n")
    # A RAM-debug image must not automount internal Android filesystems rw.
    # The modem service alone mounts its firmware volume ro when needed.
    (root / 'etc/uci-defaults/11-anonmount').unlink(missing_ok=True)
    (root / 'etc/config/fstab').write_text("config global\n\toption anon_mount '0'\n\toption auto_mount '0'\n\toption anon_swap '0'\n\toption auto_swap '0'\n")
    # Do not configure an open AP or generate placeholder calibration/MAC data.
    subprocess.run(['sh', str(repo / 'scripts/stage-wifi-fw.sh'), str(repo / 'modem-firmware'), str(root)], check=True)
    packages = install_wifi(root)
    packages += install_legacy_firewall(root)
    install_wayne_router(root, repo)
    packages += install_modem(root)
    install_wayne_dbus(repo, root)
    install_wayne_sysntpd(repo, root)
    # ModemManager's package init script is installed, but it must not be
    # boot-enabled independently of DPM. Remove inherited/package-generated
    # enable links; wayne-dpm-open starts it after the confirmed endpoint open.
    modemmanager_init = (root / 'etc/init.d/modemmanager').resolve()
    for link in (root / 'etc/rc.d').glob('S*modemmanager'):
        if not link.is_symlink() or link.resolve() != modemmanager_init:
            raise ValueError(f'Unexpected ModemManager boot link: {link}')
        link.unlink()
    for link in (root / 'etc/rc.d').glob('S*wayne-uim-activate'):
        link.unlink()
    packages += install_utils(root)
    install_wayne_community_services(repo, root)
    install_wayne_radio(repo, root)
    install_wayne_dashboard(repo, root)
    install_wayne_modem_menu(repo, root)
    copy(repo, root, 'overlay-openwrt/www/luci-static/resources/tools/wayne-wireless.js',
         'www/luci-static/resources/tools/wayne-wireless.js', executable=False)
    subprocess.run([sys.executable, str(repo / 'scripts/patch-luci-wireless.py'),
                    str(root)], check=True)
    for path in ('www/luci-static/resources/view/modemmanager/status.js',
                 'usr/share/luci/menu.d/luci-proto-modemmanager.json',
                 'usr/share/luci/menu.d/zz-wayne-community.json',
                 'usr/share/rpcd/acl.d/luci-app-wayne-adguardhome.json',
                 'www/luci-static/resources/view/wayne-modem/adguardhome.js'):
        copy(repo, root, 'overlay-openwrt/' + path, path, executable=False)
    install_wayne_power_storage(repo, root)
    for svc in ('wpad',):
        link = root / f'etc/rc.d/S19{svc}'
        if not link.exists() and not link.is_symlink():
            link.symlink_to('../init.d/' + svc)
    # Shared by 24 opkg and 25 APK: sysupgrade records a service as disabled
    # unless both its START and STOP links exist. Preserve the script's STOP
    # order, and repair backups produced by older S-only Wayne images once.
    complete_enabled_service_links(root)
    copy(repo, root, 'overlay-openwrt/etc/uci-defaults/11-wayne-radio-bootstrap',
         'etc/uci-defaults/11-wayne-radio-bootstrap')
    # Apply OTA overrides AFTER all packages, shared with the 25 APK assembler.
    subprocess.run([sys.executable, str(repo / 'scripts/wayne-upgrade.py'),
                    str(root), '--install'], check=True)
    # LuCI flashes through a detached launcher: rpcd SIGKILLs a file.exec child
    # when its 30 s timeout fires, which used to abort the install mid-way.
    subprocess.run([sys.executable, str(repo / 'scripts/patch-luci-flash.py'),
                    str(root)], check=True)
    subprocess.run([sys.executable, str(repo / 'scripts/check-router-rootfs.py'),
                    str(root)], check=True)
    # Kernel provenance: the reused artifact carries kernel-source.txt (the ref
    # and sha the kernel was compiled from). Ship it inside the image so a
    # release can be audited from the sysupgrade.bin alone, not from CI logs.
    _ks = next(args.source.rglob('kernel-source.txt'), None)
    kernel_source = _ks.read_text().strip() if _ks is not None else 'unrecorded'
    (root / 'etc/wayne-kernel-source.txt').write_text(kernel_source + '\n')
    provenance = {
        'rootfs': VERSION, 'rootfs_url': ROOTFS_URL, 'rootfs_sha256': ROOTFS_SHA256,
        'source_run': args.source_run, 'kernel_banner': banner,
        'kernel_source': kernel_source,
        'kernel_sha256': digest(kernel), 'modem_module_sha256': digest(ko.read_bytes()),
        'repository_commit': subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip(),
        'packages_added': packages,
        'router_defaults': {
            'firewall': 'firewall3 (firewall ipk) + iptables-zz-legacy; no nftables',
            'kernel_builtin_dependencies': sorted(LEGACY_BUILTIN_DEPS),
            'disabled_feature_dependencies': sorted(LEGACY_UNUSED_DEPS),
            'lan': 'br-lan/wlan0 192.168.3.1/24; DHCP 100+150,12h',
            'nat': 'S95legacy-lte-nat + iface hotplug + fw3 reload include',
        },
        'modem_powerup_default': 'enabled: IPA QMI use-after-free fixed (kernel f997eb3)',
        'limits': ['Hardware boot/radio/screen-off still require device verification', 'No EFS/calibration writes permitted'],
    }
    (root / 'etc/wayne-build.json').write_text(json.dumps(provenance, indent=2) + '\n')
    print(json.dumps(provenance, indent=2))


if __name__ == '__main__':
    main()
