#!/usr/bin/env python3
"""ImmortalWrt 25.12.1 APK adapter for the unchanged Wayne overlay assembler.

Never mix 24.10 IPKs with the APK rootfs. The managed MM package must be built
against the 25.12 SDK by this run before assembly is attempted.
"""
import argparse
import importlib.util
import json
import io
import tarfile
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('wayne_assembly', HERE / 'assemble-2410.py')
assert spec is not None and spec.loader is not None
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)
VERSION = '25.12.1'
RELEASE = 'https://downloads.immortalwrt.org/releases/' + VERSION + '/'
ROOTFS_SHA256 = '55945c8ef456e1b1dfc0d9d3f5456e5ba65d653c47a1fcc24a8c028c81626f9c'
FEEDS = [RELEASE + 'targets/armsr/armv8/packages/'] + [
    RELEASE + 'packages/aarch64_generic/' + feed + '/'
    for feed in ('base', 'packages', 'luci')]
# Only native, data-only APKs from the self-hosted feed belong in the 25 lane.
# Pin the snapshot so future feed changes cannot silently change a ROM build.
THEME_FEED_COMMIT = '4d01417c1c2f044952c4ad676fabdfbdc8eaf43a'
THEME_FEED = ('https://raw.githubusercontent.com/DevHamid/wayne-opkg-feed/' +
              THEME_FEED_COMMIT + '/apk/25.12/noarch/packages.adb')
THEME_PACKAGES = {'luci-theme-aurora': '1.4.4-r20261209',
                  'luci-app-aurora-config': '1.2.5-r20260920',
                  'luci-theme-shadcn': '0.6.4-r20261209'}
TAILSCALE_VERSION = '1.106.4-r1'
# The five user-facing community APKs are converted from their checksum-pinned
# 24 IPKs; SMS Manager is built separately from its pinned noarch payload.
OMITTED = []
COMMUNITY_MANIFEST = HERE.parent / 'packages/apk/25.12/community.json'
COMMUNITY_PACKAGES = json.loads(COMMUNITY_MANIFEST.read_text())['packages']
# The feed's newer stock MM must not supersede the local managed 25 SDK APK.
MANAGED_MM_VERSION = '1.22.0-r2512'
REQUESTED = ['iw', 'iwinfo', 'wpad-mbedtls', 'wifi-scripts', 'wireless-regdb',
             'firewall', 'iptables-zz-legacy', 'dnsmasq', 'modemmanager=' + MANAGED_MM_VERSION,
             'luci-proto-modemmanager', 'qmi-utils', 'openssh-sftp-server', 'curl',
             'tcpdump', 'ethtool', 'ip-full', 'htop', 'procps-ng', 'rsync',
             'ucode', 'ucode-mod-fs', 'ucode-mod-uci', 'flock', 'rpcd-mod-file',
             'sms-tool', 'adguardhome', 'luci-app-dockerman'] + [
                 name + '=' + version for name, version in THEME_PACKAGES.items()] + [
                 package['name'] + '=' + package['version'] for package in COMMUNITY_PACKAGES] + [
                 'tailscale=' + TAILSCALE_VERSION]


# SMS Manager is shell/JS/config only. Repackage its checksum-pinned data
# payload with native APK tooling; never install the foreign IPK or its scripts.
SMS_SOURCE_COMMIT = '4d01417c1c2f044952c4ad676fabdfbdc8eaf43a'
SMS_SOURCE_URL = ('https://raw.githubusercontent.com/DevHamid/wayne-opkg-feed/' +
                  SMS_SOURCE_COMMIT + '/aarch64_generic/luci-app-sms-manager_1.0.9_all.ipk')
SMS_SOURCE_SHA256 = 'ee06c8d6ab9c8ef8a66ed37490eab14510e983c5d1f28c2174ee698bcca0036d'
SMS_APK_VERSION = '1.0.9-r1'
# The dedicated modem app (dashboard + modem + radio) is published by
# wayne-opkg-feed's 25.12 SDK lane. It is fetched by pinned commit and
# checksum and installed as-is: 1.3.8-r1 declares no kmod dependency, so the
# payload the SDK produced is exactly what this image installs.
WAYNE_APP_COMMIT = '9e2e039488379d00ad64a521a2a752275b8ea305'
WAYNE_APP_NAME = 'luci-app-wayne-modemmanager'
WAYNE_APP_VERSION = '1.3.11-r2'
WAYNE_APP_URL = ('https://raw.githubusercontent.com/DevHamid/wayne-opkg-feed/' +
                 WAYNE_APP_COMMIT + '/apk/25.12/aarch64_generic/' +
                 WAYNE_APP_NAME + '-' + WAYNE_APP_VERSION + '.apk')
WAYNE_APP_SHA256 = '74274a47d0b520deba06cd5f9562a8a32bb908b7618561a5e940654bc13207e1'
WAYNE_APP_REQUIRED = (
    'usr/share/luci/menu.d/luci-app-wayne-modemmanager.json',
    'usr/share/rpcd/acl.d/luci-app-wayne-modemmanager.json',
    'www/luci-static/resources/view/wayne/dashboard.js',
    'www/luci-static/resources/view/wayne/modem.js',
    'www/luci-static/resources/view/wayne/radio.js',
    'usr/libexec/rpcd/wayne.telemetry',
)
SMS_REQUIRED = ('etc/config/sms_manager',
                'usr/share/luci/menu.d/luci-app-sms-manager.json',
                'usr/share/rpcd/acl.d/luci-app-sms-manager.json',
                'usr/libexec/rpcd/sms_manager_sms_forward',
                'www/luci-static/resources/view/modem/sms_manager_readsms.js',
                'www/luci-static/resources/view/modem/sms_manager_sendsms.js',
                'www/luci-static/resources/view/modem/sms_manager_sendussd.js',
                'www/luci-static/resources/view/modem/sms_manager_sendat.js',
                'www/luci-static/resources/view/modem/sms_manager_config.js',
                'www/luci-static/resources/view/modem/sms_manager_support.js')


def extract_sms_payload(payload, destination):
    """Extract only regular, non-ELF data from the architecture-all package."""
    with tarfile.open(fileobj=io.BytesIO(payload), mode='r:*') as ipk:
        member = next((entry for entry in ipk if entry.name.removeprefix('./') == 'data.tar.gz'), None)
        data = ipk.extractfile(member) if member is not None and member.isfile() else None
        if data is None:
            raise ValueError('SMS Manager has no data payload')
        with tarfile.open(fileobj=io.BytesIO(data.read()), mode='r:*') as archive:
            for entry in archive:
                path = Path(entry.name)
                if path.is_absolute() or '..' in path.parts or not (entry.isdir() or entry.isfile()):
                    raise ValueError('Unsafe SMS Manager payload path: ' + entry.name)
                if entry.isdir():
                    continue
                stream = archive.extractfile(entry)
                if stream is None:
                    raise ValueError('Unreadable SMS Manager payload entry')
                content = stream.read()
                if content.startswith(b'\x7fELF'):
                    raise ValueError('Native binary forbidden in noarch SMS Manager')
                target = destination / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
                target.chmod(entry.mode & 0o777)


def apk_records(text):
    """Read APK installed records, retaining their original file metadata."""
    result = {}
    for block in text.strip().split('\n\n'):
        fields = {}
        for line in block.splitlines():
            if len(line) > 1 and line[1] == ':' and line[0] not in fields:
                fields[line[0]] = line[2:]
        if 'P' in fields:
            result[fields['P']] = (fields, block)
    return result


def dep_name(dep):
    return re.split(r'[<>=~]', dep.lstrip('!'), maxsplit=1)[0]


# These are package-manager metadata exceptions for the reused vendor 4.19
# kernel. Packages already present in the 25 rootfs are removed from the base
# state before their real payload is re-added with only the unsatisfiable kmod
# dependency stripped; no foreign module is installed.
REMOVE_FROM_BASE = frozenset({'libnetfilter-conntrack3'})
ADAPTED_PACKAGES = ('firewall', 'xtables-legacy', 'ppp', 'libnetfilter-conntrack3',
                    'shellsync', 'dockerd', 'docker', 'docker-compose',
                    'btrfs-progs', 'iptables-mod-extra', 'tailscale')


def strip_vendor_kernel_deps(name, original):
    """Return (kept, dropped) APK deps for one adapted package."""
    dropped = []
    kept = []
    for dep in original:
        dn = dep_name(dep)
        builtin = dn in a.LEGACY_BUILTIN_DEPS
        unused = name == 'firewall' and dn in a.LEGACY_UNUSED_DEPS
        # PPP's kernel components are supplied by the reused vendor artifact,
        # never by the 6.12 release feed.
        ppp = name == 'ppp' and dn in {'kmod-ppp', 'kmod-pppoe', 'kmod-pppox', 'kmod-mppe'}
        # The 25 rootfs carries this userspace library from nftables' default
        # stack. Keep the library for legacy conntrack consumers but remove its
        # unavailable 6.12 netlink kmod dependency.
        conntrack_netlink = (name == 'libnetfilter-conntrack3' and
                             dn == 'kmod-nf-conntrack-netlink')
        # 25's shellsync package declares macvlan, but the 4.19 image does
        # not ship the 6.12 kmod package. shellsync itself remains usable.
        macvlan = name == 'shellsync' and dn == 'kmod-macvlan'
        docker = name in a.KMOD_STRIP_PACKAGES and dn in (a.KMOD_STRIP | a.DROP_DEPS)
        # Match 24's existing, package-scoped CONFIG_TUN=y exception.
        tun = name == 'tailscale' and dn == 'kmod-tun'
        if builtin or unused or ppp or conntrack_netlink or macvlan or docker or tun:
            dropped.append(dep)
        else:
            kept.append(dep)
    return kept, dropped


class ApkPackages:
    def __init__(self, root, apk, managed, qmi_packages=None):
        self.root, self.apk, self.managed = root, apk, managed
        self.qmi_packages = Path(qmi_packages).resolve() if qmi_packages else None
        self.added = []

    def command(self, *args, capture=False):
        command = [str(self.apk), '--root', str(self.root), '--arch', 'aarch64_generic', *args]
        return subprocess.check_output(command, text=True) if capture else subprocess.run(command, check=True)

    def prepare(self):
        # Delete generic modules and nft userspace using the *real* APK manifests.
        db = self.root / 'lib/apk/db/installed'
        records = apk_records(db.read_text())
        remove = set(a.NFT_PACKAGES) | {'kernel', 'ppp-mod-pppoe', 'luci-proto-ppp',
            'ntfs3-mount', 'automount', 'luci-app-attendedsysupgrade',
            'attendedsysupgrade-common', 'owut', 'luci', 'luci-light'}
        remove |= REMOVE_FROM_BASE
        remove |= {name for name in records if name.startswith('kmod-') or name.startswith('wpad-basic')}
        for name in remove:
            manifest = self.root / 'lib/apk/packages' / (name + '.list')
            if manifest.exists():
                for entry in manifest.read_text().splitlines():
                    if '..' in Path(entry).parts:
                        raise ValueError('Unsafe APK manifest path: ' + entry)
                    path = self.root / entry.lstrip('/')
                    if path.is_file() or path.is_symlink():
                        path.unlink()
            for path in (self.root / 'lib/apk/packages').glob(name + '.*'):
                path.unlink()
        db.write_text('\n\n'.join(block for name, (_, block) in records.items()
                                   if name not in remove) + '\n\n')
        world = self.root / 'etc/apk/world'
        world.write_text('\n'.join(line for line in world.read_text().splitlines()
                                   if dep_name(line) not in remove) + '\n')
        repositories = self.root / 'etc/apk/repositories.d/distfeeds.list'
        repositories.write_text('\n'.join(base + 'packages.adb' for base in FEEDS) + '\n')
        self.configure_theme_feed()
        self.refresh_repository_indexes()

    def configure_theme_feed(self):
        keys = self.root / 'etc/apk/keys'
        keys.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE / 'keys/wayne-themes.pem', keys / 'wayne-themes.pem')
        repositories = self.root / 'etc/apk/repositories.d'
        repositories.mkdir(parents=True, exist_ok=True)
        (repositories / 'wayne-themes.list').write_text(THEME_FEED + '\n')

    def verify_themes(self):
        records = apk_records((self.root / 'lib/apk/db/installed').read_text())
        for name, expected in THEME_PACKAGES.items():
            fields = records.get(name, ({}, ''))[0]
            if fields.get('V') != expected or fields.get('A') != 'noarch':
                raise ValueError('Missing or unexpected 25 noarch theme APK: ' + name)
        for theme in ('aurora', 'shadcn'):
            for asset in ('www/luci-static/' + theme + '/main.css',
                          'usr/share/ucode/luci/template/themes/' + theme + '/header.ut'):
                if not (self.root / asset).is_file():
                    raise ValueError('Missing theme asset: ' + asset)

    def refresh_repository_indexes(self):
        # The upstream feeds can republish ADB indexes in place. Never resolve
        # packages using stale indexes carried in the pinned rootfs archive.
        cache = self.root / 'var/cache/apk'
        for index in cache.glob('*.adb'):
            index.unlink()
        self.command('--force-refresh', 'update')

    def build_sms_apk(self, temp):
        payload = a.fetch(SMS_SOURCE_URL)
        if a.digest(payload) != SMS_SOURCE_SHA256:
            raise ValueError('SMS Manager source checksum failed')
        files = temp / 'sms-files'
        extract_sms_payload(payload, files)
        for path in SMS_REQUIRED:
            if not (files / path).is_file():
                raise ValueError('Missing SMS Manager payload: ' + path)
        # The shared ROM overlay owns the parent and ordering on both releases.
        menu = files / 'usr/share/luci/menu.d/luci-app-sms-manager.json'
        entries = json.loads(menu.read_text())
        entries.pop('admin/modem', None)
        menu.write_text(json.dumps(entries, indent=2) + '\n')
        output = temp / ('luci-app-sms-manager-' + SMS_APK_VERSION + '.apk')
        # Static apk cannot see fakeroot's LD_PRELOAD ownership. Its ID cache
        # resolves numeric host IDs through --root/etc/{passwd,group}; map this
        # newly-created data tree's owner to target root, without a fake pkg DB.
        owner_map = temp / 'sms-owner-map'
        (owner_map / 'etc').mkdir(parents=True)
        (owner_map / 'etc/passwd').write_text(f'root:x:{os.getuid()}:{os.getgid()}:root:/:/bin/false\n')
        (owner_map / 'etc/group').write_text(f'root:x:{os.getgid()}:\n')
        for directory in (files, *[path for path in files.rglob('*') if path.is_dir()]):
            directory.chmod(0o755)
        command = [str(self.apk), '--root', str(owner_map), 'mkpkg', '--no-xattrs',
                   '--files', str(files), '--output', str(output)]
        for key, value in {
            'name': 'luci-app-sms-manager', 'version': SMS_APK_VERSION,
            'arch': 'noarch', 'description': 'LuCI SMS Manager via ModemManager',
            'license': 'GPL-3.0-only', 'origin': 'luci-app-sms-manager',
            'url': 'https://github.com/DevHamid/wayne-opkg-feed',
            'depends': 'modemmanager luci-base luci-proto-modemmanager rpcd-mod-file sms-tool'
        }.items():
            command += ['--info', key + ':' + value]
        subprocess.run(command, check=True)
        return output

    def fetch_wayne_app_apk(self, temp):
        """Fetch the published modem app APK, pinned by commit + checksum.

        The feed APK is built by the 25.12 SDK lane, so its payload is native.
        Nothing is rewritten: since 1.2.0-r2 the package declares no kmod
        dependency (the vendor 4.19 kernel builds conntrack in), so every dep
        resolves from the release feed. A kmod dep reappearing means the package
        drifted from what this image can install — refuse loudly rather than
        silently shipping an app whose deps cannot be met.
        """
        payload = a.fetch(WAYNE_APP_URL)
        if a.digest(payload) != WAYNE_APP_SHA256:
            raise ValueError('Wayne modem app checksum failed')
        source = temp / (WAYNE_APP_NAME + '-' + WAYNE_APP_VERSION + '.apk')
        source.write_bytes(payload)
        metadata = json.loads(subprocess.check_output(
            [str(self.apk), '--allow-untrusted', 'adbdump', '--format', 'json',
             str(source)], text=True))
        info = metadata['info']
        if info.get('version') != WAYNE_APP_VERSION:
            raise ValueError('Unexpected Wayne modem app version: ' + str(info.get('version')))
        if info.get('arch') != 'aarch64_generic':
            raise ValueError('Unexpected Wayne modem app arch: ' + str(info.get('arch')))
        kmods = [dep for dep in info.get('depends', []) if dep_name(dep).startswith('kmod-')]
        if kmods:
            raise ValueError('Wayne modem app declares kernel modules the vendor '
                             'kernel cannot supply: ' + ', '.join(kmods))
        return source

    def verify_wayne_app(self):
        records = apk_records((self.root / 'lib/apk/db/installed').read_text())
        fields = records.get(WAYNE_APP_NAME, ({}, ''))[0]
        if fields.get('V') != WAYNE_APP_VERSION:
            raise ValueError('Wayne modem app APK missing or wrong version')
        if fields.get('A') != 'aarch64_generic':
            raise ValueError('Wayne modem app APK is not the native lane arch')
        installed_kmods = [dep for dep in fields.get('D', '').split()
                           if dep_name(dep).startswith('kmod-')]
        if installed_kmods:
            raise ValueError('Wayne modem app pulled in kernel modules: '
                             + ', '.join(installed_kmods))
        for path in WAYNE_APP_REQUIRED:
            if not (self.root / path).is_file():
                raise ValueError('Missing installed Wayne modem app asset: ' + path)
        # The legacy app triple must be gone: one package, one definition.
        for stale in ('usr/share/luci/menu.d/luci-app-wayne-modem.json',
                      'usr/share/luci/menu.d/luci-app-wayne-radio.json',
                      'usr/share/rpcd/acl.d/luci-app-wayne-modem.json',
                      'usr/share/rpcd/acl.d/luci-app-wayne-radio.json',
                      'www/luci-static/resources/view/wayne-modem/status.js',
                      'www/luci-static/resources/view/wayne-modem/radio.js',
                      'www/luci-static/resources/view/wayne-modem/connection.js'):
            if (self.root / stale).exists():
                raise ValueError('Superseded modem app asset still shipped: ' + stale)

    def verify_sms(self):
        records = apk_records((self.root / 'lib/apk/db/installed').read_text())
        fields = records.get('luci-app-sms-manager', ({}, ''))[0]
        if fields.get('V') != SMS_APK_VERSION or fields.get('A') != 'noarch':
            raise ValueError('Native noarch SMS Manager APK missing')
        for path in SMS_REQUIRED:
            if not (self.root / path).is_file():
                raise ValueError('Missing installed SMS Manager asset: ' + path)

    def community_apks(self):
        """Only audited native APK artifacts enter the solver; no IPK extraction."""
        result = []
        for package in COMMUNITY_PACKAGES:
            path = COMMUNITY_MANIFEST.parent / 'noarch' / package['file']
            if a.digest(path.read_bytes()) != package['sha256']:
                raise ValueError('Community APK checksum failed: ' + package['name'])
            result.append(str(path))
        return result

    def verify_community(self):
        records = apk_records((self.root / 'lib/apk/db/installed').read_text())
        for package in COMMUNITY_PACKAGES:
            fields = records.get(package['name'], ({}, ''))[0]
            if fields.get('V') != package['version'] or fields.get('A') != 'noarch':
                raise ValueError('Missing native community APK: ' + package['name'])
            for filename, checksum in package['payload_sha256'].items():
                path = self.root / filename
                if not path.is_file() or a.digest(path.read_bytes()) != checksum:
                    raise ValueError('Missing or modified community payload: ' + filename)

    def install(self):
        self.prepare()
        with tempfile.TemporaryDirectory(prefix='wayne-apk-') as temp:
            temp = Path(temp)
            # Adapt only the documented kernel-dependency exceptions, using real
            # APK payloads and native mkpkg/add, not a fabricated installed DB.
            adapted = ADAPTED_PACKAGES
            qmi_locals = []
            qmi_requests = []
            if self.qmi_packages is None or not self.qmi_packages.is_dir():
                raise ValueError('25 SDK qmi-proxy package directory required')
            for path in sorted(self.qmi_packages.glob('*.apk')):
                if path.name.startswith(('libqrtr-glib-', 'libqmi-', 'qmi-utils-')):
                    qmi_locals.append(str(path))
                    metadata = json.loads(subprocess.check_output(
                        [str(self.apk), 'adbdump', '--format', 'json', str(path)], text=True))['info']
                    qmi_requests.append(metadata['name'] + '=' + metadata['version'])
            if {Path(path).name.split('-', 1)[0] for path in qmi_locals} != {'libqrtr', 'libqmi', 'qmi'}:
                raise ValueError('25 SDK qmi-proxy artifact missing libqrtr-glib/libqmi/qmi-utils')
            # Exact local versions prevent the stock feed from replacing the
            # rebuilt proxy during dependency solving.
            requested = [name for name in REQUESTED if name != 'qmi-utils'] + qmi_requests
            locals_ = qmi_locals + [str(self.build_sms_apk(temp)), str(self.fetch_wayne_app_apk(temp))] + self.community_apks()
            adaptations = {}
            checksums = {}
            for prefix in (RELEASE + 'packages/aarch64_generic/',
                           RELEASE + 'targets/armsr/armv8/'):
                for line in a.fetch(prefix + 'sha256sums').decode().splitlines():
                    checksum, filename = line.split(maxsplit=1)
                    checksums[prefix + filename.lstrip('*')] = checksum
            for name in adapted:
                urls = self.command('fetch', '--url', '--simulate', name, capture=True).strip().splitlines()
                if len(urls) != 1 or not urls[0].startswith('https://'):
                    raise ValueError('Unexpected APK URL for ' + name)
                package = temp / (name + '.apk')
                package.write_bytes(a.fetch(urls[0]))
                # Verify against upstream release checksums before adapting;
                # APK keys in the pinned rootfs may predate current feed signing.
                if a.digest(package.read_bytes()) != checksums[urls[0]]:
                    raise ValueError('Upstream APK checksum failed: ' + name)
                metadata = json.loads(subprocess.check_output(
                    [str(self.apk), 'adbdump', '--format', 'json', str(package)], text=True))
                info = metadata['info']
                original = info.get('depends', [])
                deps, dropped = strip_vendor_kernel_deps(name, original)
                if not dropped:
                    continue
                files = temp / (name + '-files')
                files.mkdir()
                extract = [str(self.apk), '--allow-untrusted', 'extract',
                           '--destination', str(files), str(package)]
                output = temp / (name + '-wayne.apk')
                command = [str(self.apk), 'mkpkg', '--files', str(files), '--output', str(output)]
                for key in ('name', 'version', 'arch', 'description', 'license', 'origin', 'url'):
                    if info.get(key):
                        command += ['--info', key + ':' + str(info[key])]
                command += ['--info', 'depends:' + ' '.join(deps)]
                command += ['--info', 'provides:' + ' '.join(info.get('provides', []))]
                shell = shlex.join(extract) + ' && ' + shlex.join(command)
                subprocess.run(['fakeroot', 'sh', '-ec', shell], check=True)
                locals_.append(str(output))
                adaptations[name] = {'upstream_url': urls[0], 'upstream_sha256': a.digest(package.read_bytes()),
                                     'removed_dependencies': dropped}
            self.command('add', '--simulate', '--no-scripts', '--allow-untrusted', *locals_, str(self.managed), *requested)
            self.command('add', '--no-scripts', '--allow-untrusted', *locals_, str(self.managed), *requested)
            (self.root / 'etc/wayne-apk-adaptations.json').write_text(json.dumps(adaptations, indent=2) + '\n')
        self.verify_themes()
        self.verify_sms()
        self.verify_wayne_app()
        self.verify_community()
        current = apk_records((self.root / 'lib/apk/db/installed').read_text())
        if any(name == 'kernel' or name.startswith('kmod-') for name in current):
            raise ValueError('Foreign kernel package installed in APK image')
        version = current.get('modemmanager', ({}, ''))[0].get('V')
        if version != MANAGED_MM_VERSION:
            raise ValueError(f'25 SDK managed ModemManager version {version!r} != {MANAGED_MM_VERSION}')
        mm = (self.root / 'usr/sbin/ModemManager').read_bytes()
        if b'Wayne managed bearer endpoint=embedded/1' not in mm:
            raise ValueError('25 SDK managed ModemManager backend absent; refusing broken LTE image')
        for suffix in ('', '-save', '-restore', '-legacy'):
            link = self.root / ('usr/sbin/iptables' + suffix)
            link.unlink(missing_ok=True)
            link.symlink_to('xtables-legacy-multi')
        # 25's detector disables the iface (${si}), rather than 24's device
        # (${s}). Keep newly detected radios disabled without changing user UCI.
        detector = self.root / 'lib/wifi/mac80211.uc'
        text = detector.read_text()
        anchor = "set ${si}.disabled='0'"
        if text.count(anchor) != 1:
            raise ValueError('Unknown 25 Wi-Fi default layout')
        detector.write_text(text.replace(anchor, "set ${si}.disabled='1'"))
        # --no-scripts is intentional: never execute target postinsts on the
        # host. Apply declarative OpenWrt account/alternatives metadata offline.
        self.accounts_and_alternatives()
        return []

    def accounts_and_alternatives(self):
        passwd = self.root / 'etc/passwd'
        group = self.root / 'etc/group'
        for database in (passwd, group):
            database.write_text(database.read_text().rstrip('\n') + '\n')

        def account(spec, database):
            name, separator, identifier = spec.partition('=')
            if not re.fullmatch(r'[a-z_][a-z0-9_-]*', name):
                raise ValueError('Invalid account name: ' + spec)
            if separator and not identifier.isdigit():
                raise ValueError('Invalid account ID: ' + spec)
            rows = [line.split(':') for line in database.read_text().splitlines()]
            existing = next((row[2] for row in rows if row[0] == name), None)
            if existing is not None:
                return name, existing
            if not separator:
                # OpenWrt group_add_next/user_add allocate from 32768.
                used = {row[2] for row in rows}
                value = 32768
                while str(value) in used:
                    value += 1
                identifier = str(value)
            return name, identifier

        for metadata in sorted((self.root / 'lib/apk/packages').glob('*.rusers')):
            for declaration in metadata.read_text().split():
                user, group_spec = declaration.split(':', 1)
                groupname, gid = account(group_spec, group)
                if not any(line.split(':')[0] == groupname for line in group.read_text().splitlines()):
                    with group.open('a') as out:
                        out.write(f'{groupname}:x:{gid}:\n')
                if user:
                    username, uid = account(user, passwd)
                    if not any(line.split(':')[0] == username for line in passwd.read_text().splitlines()):
                        with passwd.open('a') as out:
                            out.write(f'{username}:x:{uid}:{gid}:{username}:/var/run/{username}:/bin/false\n')
                        with (self.root / 'etc/shadow').open('a') as out:
                            out.write(f'{username}:x:0:0:99999:7:::\n')
                    rows = [line.split(':') for line in group.read_text().splitlines()]
                    for row in rows:
                        if row[0] == groupname and username not in row[3].split(','):
                            row[3] = ','.join(filter(None, [row[3], username]))
                    group.write_text('\n'.join(':'.join(row) for row in rows) + '\n')
        choices = {}
        for metadata in (self.root / 'lib/apk/packages').glob('*.alternatives'):
            for record in metadata.read_text().split():
                priority, link, target = record.split(':', 2)
                if not priority.isdigit() or not link.startswith('/') or '..' in Path(link).parts:
                    raise ValueError('Invalid alternatives record: ' + record)
                if link not in choices or int(priority) > choices[link][0]:
                    choices[link] = (int(priority), target)
        for link, (_, target) in choices.items():
            path = self.root / link.lstrip('/')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink(missing_ok=True)
            path.symlink_to(target)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--source-run', required=True)
    parser.add_argument('--apk', type=Path, required=True)
    parser.add_argument('--managed-mm', type=Path, required=True)
    parser.add_argument('--qmi-packages', type=Path, required=True)
    args = parser.parse_args()
    if os.environ.get('WAYNE_COMMUNITY_FEED'):
        raise ValueError('24 SDK community feed is forbidden for 25.12.1')
    if not args.managed_mm.is_file() or args.managed_mm.suffix != '.apk':
        raise ValueError('25 SDK managed ModemManager APK required')
    a.VERSION = VERSION
    a.ROOTFS_URL = RELEASE + f'targets/armsr/armv8/immortalwrt-{VERSION}-armsr-armv8-rootfs.tar.gz'
    a.ROOTFS_SHA256 = ROOTFS_SHA256
    packages = ApkPackages(args.out.resolve(), args.apk.resolve(), args.managed_mm.resolve(),
                           args.qmi_packages.resolve())
    a.install_wifi = lambda root: packages.install()
    a.install_legacy_firewall = lambda root: []
    def modem(root):
        a.patch_ipa_netport(root)
        a.patch_qcom_soc_rule(root)
        startup_spec = importlib.util.spec_from_file_location('startup', HERE / 'patch-mm-startup.py')
        assert startup_spec is not None and startup_spec.loader is not None
        startup = importlib.util.module_from_spec(startup_spec)
        startup_spec.loader.exec_module(startup)
        startup.patch_startup(root)
        a.patch_radio_preconnect(root)
        # wayne-uim-activate: raw QMI UIM ChangeProvisioningSession (0x0038)
        # once at boot — the root-caused fix for 'not-registered-searching'
        # (qmicli cannot send 0x0038). Built in CI (build-uim-activate.sh) into
        # build/uim-activate-out/wayne-uim-activate. Stage it + its init script
        # if the binary is present and non-empty (mirrors assemble-2410).
        uim_src = HERE.parent / 'build/uim-activate-out/wayne-uim-activate'
        if uim_src.exists() and uim_src.stat().st_size > 0:
            a.copy(HERE.parent, root, 'build/uim-activate-out/wayne-uim-activate',
                   'usr/lib/wayne/wayne-uim-activate', executable=True)
            a.copy(HERE.parent, root, 'overlay-openwrt/etc/init.d/wayne-uim-activate',
                   'etc/init.d/wayne-uim-activate', executable=True)
        return []
    a.install_modem = modem
    a.install_utils = lambda root: []
    import sys
    sys.argv = [str(HERE / 'assemble-2410.py'), '--source', str(args.source),
                '--out', str(args.out), '--source-run', args.source_run]
    a.main()
    # Run after shared overlays, not merely after apk add: placeholder menu JSON
    # must not conceal absent apps, ACLs or views. SMS is intentionally not waived.
    subprocess.run([sys.executable, str(HERE / 'check-app-parity.py'), str(args.out)], check=True)
    if (args.out / 'usr/lib/opkg').exists():
        raise ValueError('Unexpected opkg database in 25 APK image')
    provenance = args.out / 'etc/wayne-build.json'
    data = json.loads(provenance.read_text())
    data.update(testbuild=True, package_manager='apk', omitted_24_sdk_packages=OMITTED,
                managed_mm_sha256=a.digest(args.managed_mm.read_bytes()),
                sms_manager={'version': SMS_APK_VERSION, 'source': SMS_SOURCE_URL,
                             'source_sha256': SMS_SOURCE_SHA256},
                theme_feed=THEME_FEED, theme_feed_commit=THEME_FEED_COMMIT,
                theme_packages=THEME_PACKAGES, default_theme='shadcn',
                community_apks={p['name']: {'version': p['version'], 'sha256': p['sha256']}
                                for p in COMMUNITY_PACKAGES},
                package_adaptations=json.loads((args.out / 'etc/wayne-apk-adaptations.json').read_text()))
    provenance.write_text(json.dumps(data, indent=2) + '\n')
    print(json.dumps(data, indent=2))


if __name__ == '__main__':
    main()
