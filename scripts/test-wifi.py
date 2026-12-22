#!/usr/bin/env python3
"""Offline WLAN lifecycle tests; commands/sysfs are isolated host fixtures."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
LOADER = BASE / 'overlay-openwrt/usr/lib/wayne/wlan-load.sh'
DIAG = BASE / 'scripts/wifi-diag.sh'

# Minimal uci for the loader harness: one AP wifi-iface on radio0, radio enabled,
# no BSSID pinned yet. The macaddr store lives next to the stub.
UCI_STUB = '''#!/bin/sh
db="$(dirname "$0")/macaddr"
[ "$1" = -q ] && shift
case "$1" in
    get)
        case "$2" in
            wireless.default_radio0) echo wifi-iface ;;
            wireless.default_radio0.mode) echo ap ;;
            wireless.default_radio0.disabled) echo '' ;;
            wireless.default_radio0.device) echo radio0 ;;
            wireless.default_radio0.ifname) echo wlan0 ;;
            wireless.radio0.disabled) echo 0 ;;
            wireless.default_radio0.macaddr) [ -s "$db" ] && cat "$db" || return 1 ;;
            *) return 1 ;;
        esac ;;
    set)
        case "$2" in
            wireless.default_radio0.macaddr=*) printf '%s\\n' "${2#*=}" > "$db" ;;
            *) return 1 ;;
        esac ;;
    commit) return 0 ;;
    *) return 1 ;;
esac
'''


class LoaderTests(unittest.TestCase):
    def run_loader(self, *, phy_after=8, existing=False, module_failure=False,
                   config_failure=False, configured=False, modem_online=True,
                   builtin=False, module_present=True, stock_mode='ap',
                   radio_disabled=False, iface_disabled=False, native_up_failure=False,
                   ap_recovers=True, concurrent_sta=False):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            phy = root / 'sys/class/ieee80211'
            phy.mkdir(parents=True)
            (root / 'sys/bus/msm_subsys/devices/subsys0').mkdir(parents=True)
            (root / 'sys/bus/msm_subsys/devices/subsys0/name').write_text('modem\n')
            (root / 'sys/bus/msm_subsys/devices/subsys0/state').write_text('ONLINE\n' if modem_online else 'OFFLINE\n')
            (root / 'sys/bus/msm_subsys/devices/subsys1').mkdir()
            (root / 'sys/bus/msm_subsys/devices/subsys1/name').write_text('adsp\n')
            (root / 'sys/bus/msm_subsys/devices/subsys1/state').write_text('ONLINE\n')
            mods = root / 'lib/modules/test'
            mods.mkdir(parents=True)
            if module_present:
                (mods / 'wlan.ko').touch()
            fw = root / 'lib/firmware/wlan/qca_cld'
            fw.mkdir(parents=True)
            (fw / 'bdwlan.bin').write_bytes(b'fixture-bdf')
            helper = root / 'usr/lib/wayne/wayne-wlfw'
            helper.parent.mkdir(parents=True)
            helper.write_text('#!/bin/sh\nexit 0\n')
            helper.chmod(0o755)
            guest_mac = root / 'usr/lib/wayne/guest-mac.sh'
            guest_mac.write_text((BASE / 'overlay-openwrt/usr/lib/wayne/guest-mac.sh').read_text())
            guest_mac.chmod(0o755)
            if builtin:
                (root / 'sys/module/wlan').mkdir(parents=True)
                (mods / 'modules.builtin').write_text(
                    'kernel/drivers/staging/qcacld-3.0/wlan.ko\n')
                (root / 'registered').touch()
            if existing:
                (phy / 'phy0').mkdir()
            (root / 'tick').write_text('0')
            (root / 'calls').touch()
            (root / 'radios').write_text('wireless.saved=wifi-device\nwireless.other=wifi-device\n' if configured else '')
            if concurrent_sta:
                with (root / 'radios').open('a') as radios:
                    radios.write('wireless.uplink=wifi-iface\n')
            (root / 'settings').write_text('saved.disabled=0\nsaved.ssid=private\n')
            bin_dir = root / 'bin'
            bin_dir.mkdir()
            commands = {
                'dmesg': 'echo "WLAN FW is ready"',
                'sleep': '''n=$(cat "$FIXTURE/tick"); n=$((n+$1)); echo "$n" > "$FIXTURE/tick"
if ([ -f "$FIXTURE/registered" ] || [ "$BUILTIN" = 1 ]) && [ "$n" -ge "$PHY_AFTER" ]; then
    mkdir -p "$FIXTURE/sys/class/ieee80211/phy0"
fi''',
                'modprobe': '''echo "modprobe $*" >> "$FIXTURE/calls"
[ "$MODULE_FAILURE" = 1 ] && exit 1
touch "$FIXTURE/registered"''',
                'insmod': 'echo "insmod $*" >> "$FIXTURE/calls"; exit 1',
                'rmmod': 'echo "rmmod $*" >> "$FIXTURE/calls"; rm -f "$FIXTURE/registered"',
                'wifi': '''echo "wifi $*" >> "$FIXTURE/calls"
case "$1" in
config)
    [ "$CONFIG_FAILURE" = 1 ] && exit 1
    if ! [ -s "$FIXTURE/radios" ]; then
        echo 'wireless.radio0=wifi-device' > "$FIXTURE/radios"
        echo 'radio0.disabled=0' >> "$FIXTURE/settings"
    fi
    ;;
up)
    [ "$NATIVE_UP_FAILURE" = 1 ] && exit 1
    [ "$AP_RECOVERS" = 1 ] || exit 0
    # A native 'wifi up' (down/reload/up) re-arms netifd so hostapd reclaims
    # wlan0 as an AP. Model that recovery: once an up has run, iw reports the
    # interface as 'type AP'. Tests that fail before reaching 'wifi up' never
    # create the marker, so ap_up() stays false for them.
    mkdir -p "$FIXTURE/sys/class/net"
    : > "$FIXTURE/ap-up"
    ;;
esac''',
                'iw': '''# ap_up() greps 'type AP' from iw dev <iface> info. Reflect recovery only
# after a native wifi up has run (see the wifi up case above).
if [ -f "$FIXTURE/ap-up" ]; then
    echo "Interface $2"
    echo "  type AP"
fi''',
                'uci': '''echo "uci $*" >> "$FIXTURE/calls"
[ "$1" = -q ] && shift
case "$1" in
show) cat "$FIXTURE/radios" ;;
get)
    case "$2" in
        wireless.default_radio0) echo wifi-iface ;;
        wireless.default_radio0.device) echo radio0 ;;
        wireless.default_radio0.mode) echo "$STOCK_MODE" ;;
        wireless.default_radio0.ifname) echo wlan0 ;;
        wireless.default_radio0.macaddr) echo 02:11:22:33:44:55 ;;
        wireless.default_radio0.disabled) echo "$IFACE_DISABLED" ;;
        wireless.radio0.disabled) echo "$RADIO_DISABLED" ;;
        wireless.uplink.device) echo radio0 ;;
        wireless.uplink.mode) echo sta ;;
        wireless.uplink.disabled) echo 0 ;;
        *) exit 1 ;;
    esac
    ;;
set) echo "$2" >> "$FIXTURE/settings" ;;
commit) : ;;
*) exit 93 ;;
esac''',
            }
            for name, body in commands.items():
                path = bin_dir / name
                path.write_text('#!/bin/sh\n' + body + '\n')
                path.chmod(0o755)
            source = LOADER.read_text()
            for absolute in ('/sys/', '/lib/modules', '/lib/firmware',
                             '/usr/lib/wayne', '/root/wlan-load.log'):
                source = source.replace(absolute, str(root) + absolute)
            # Make bounded waits cheap without changing their decisions.
            source = source.replace('WAIT_MODEM=45', 'WAIT_MODEM=2')
            source = source.replace('WAIT_FW=60', 'WAIT_FW=2')
            source = source.replace('WAIT_PHY=60', 'WAIT_PHY=12')
            script = root / 'loader.sh'
            script.write_text(source)
            (root / 'root').mkdir()
            env = dict(os.environ, FIXTURE=str(root), PHY_AFTER=str(phy_after),
                       MODULE_FAILURE=str(int(module_failure)),
                       CONFIG_FAILURE=str(int(config_failure)),
                       BUILTIN=str(int(builtin)), STOCK_MODE=stock_mode,
                       RADIO_DISABLED=str(int(radio_disabled)),
                       IFACE_DISABLED=str(int(iface_disabled)),
                       NATIVE_UP_FAILURE=str(int(native_up_failure)),
                       AP_RECOVERS=str(int(ap_recovers)),
                       PATH=str(bin_dir) + ':' + os.environ['PATH'])
            result = subprocess.run(['sh', str(script)], env=env,
                                    text=True, capture_output=True, timeout=10)
            return (result, (root / 'calls').read_text(),
                    (root / 'settings').read_text(),
                    (root / 'root/wlan-load.log').read_text())

    def test_late_phy_rearms_netifd_after_initial_no_phy_failure(self):
        # Real-device negative control: wifi reload and ubus wireless up leave
        # retry_setup_failed latched; the native wifi up down/reload/up clears it.
        result, calls, settings, log = self.run_loader(phy_after=1, configured=True)
        self.assertEqual(result.returncode, 0, log)
        self.assertIn('wifi up\n', calls, log)
        self.assertNotIn('wifi reload\n', calls, log)
        self.assertNotIn('uci -q set', calls)

    def test_other_online_subsystem_is_not_reported_as_modem_online(self):
        result, calls, settings, log = self.run_loader(modem_online=False)
        self.assertIn('modem_online_observed: no', log)

    def test_builtin_wlan_without_module_artifact_waits_for_phy(self):
        result, calls, settings, log = self.run_loader(
            phy_after=999, module_present=False, builtin=True)
        self.assertNotEqual(result.returncode, 0, log)
        self.assertNotIn('wlan.ko absent', log)
        self.assertIn('timed out; driver retained', log)
        self.assertNotIn('modprobe wlan', calls)

    def test_builtin_wlan_waits_for_and_uses_late_phy(self):
        result, calls, settings, log = self.run_loader(
            phy_after=1, module_present=False, builtin=True)
        self.assertEqual(result.returncode, 0, log)
        self.assertNotIn('modprobe', calls)
        self.assertIn('RESULT phy=phy0', log)

    def test_successful_registration_is_retained_for_delayed_phy(self):
        result, calls, settings, log = self.run_loader()
        self.assertNotIn('rmmod', calls, log)
        self.assertEqual(calls.count('modprobe wlan'), 1, log)
        self.assertEqual(result.returncode, 0, log)
        self.assertIn('RESULT phy=phy0', log)

    def test_builtin_driver_waits_for_phy_without_module_insertion(self):
        result, calls, settings, log = self.run_loader(builtin=True)
        self.assertEqual(result.returncode, 0, log)
        self.assertIn('wlan_driver_state: builtin', log)
        self.assertIn('WLAN driver already registered; no module insertion attempted', log)
        self.assertNotIn('modprobe wlan', calls, log)
        self.assertIn('RESULT phy=phy0', log)

    def test_late_phy_gets_native_configuration_before_reload(self):
        result, calls, settings, log = self.run_loader(phy_after=1)
        self.assertEqual(result.returncode, 0, log)
        self.assertIn('wifi config\n', calls, log)
        self.assertIn('wireless.radio0.disabled=1', settings)
        self.assertLess(calls.index('wifi config'), calls.index('disabled=1'))
        self.assertLess(calls.index('disabled=1'), calls.index('wifi up'))
        self.assertNotIn('firewall', calls)

    def test_existing_phy_still_gets_native_inventory_without_loading(self):
        result, calls, settings, log = self.run_loader(existing=True)
        self.assertEqual(result.returncode, 0, log)
        self.assertNotIn('modprobe', calls)
        self.assertIn('wifi config\n', calls)

    def test_existing_user_configuration_is_not_disabled_or_overwritten(self):
        result, calls, settings, log = self.run_loader(existing=True, configured=True)
        self.assertEqual(result.returncode, 0, log)
        self.assertNotIn('uci -q set', calls)
        self.assertEqual(settings, 'saved.disabled=0\nsaved.ssid=private\n')

    def test_missing_phy_reports_failure_without_unloading_or_configuring(self):
        result, calls, settings, log = self.run_loader(phy_after=999)
        self.assertNotEqual(result.returncode, 0, log)
        self.assertNotIn('rmmod', calls)
        self.assertNotIn('wifi config', calls)
        self.assertIn('RESULT phy=none', log)

    def test_missing_driver_reports_failure_without_modprobe(self):
        result, calls, settings, log = self.run_loader(module_present=False)
        self.assertNotEqual(result.returncode, 0, log)
        self.assertNotIn('modprobe wlan', calls)
        self.assertIn('neither registered nor shipped as wlan.ko', log)

    def test_failed_module_load_reports_failure(self):
        result, calls, settings, log = self.run_loader(module_failure=True)
        self.assertNotEqual(result.returncode, 0, log)
        self.assertNotIn('wifi config', calls)

    def test_failed_native_detection_is_not_masked_by_ap_recovery(self):
        result, calls, settings, log = self.run_loader(existing=True, config_failure=True)
        self.assertNotEqual(result.returncode, 0, log)
        self.assertNotIn('wifi reload', calls)
        self.assertNotIn('wifi down', calls)
        self.assertNotIn('wifi up', calls)

    def test_failed_native_up_is_not_masked_by_ap_recovery(self):
        result, calls, settings, log = self.run_loader(existing=True, native_up_failure=True)
        self.assertNotEqual(result.returncode, 0, log)
        self.assertNotIn('wifi down', calls)

    def test_disabled_or_sta_only_profile_has_no_ap_recovery(self):
        for radio_disabled, iface_disabled, stock_mode in (
                (True, False, 'ap'), (False, True, 'ap'), (False, False, 'sta')):
            with self.subTest(radio_disabled=radio_disabled,
                              iface_disabled=iface_disabled, stock_mode=stock_mode):
                result, calls, settings, log = self.run_loader(
                    existing=True, configured=True, ap_recovers=False,
                    radio_disabled=radio_disabled, iface_disabled=iface_disabled,
                    stock_mode=stock_mode)
                self.assertEqual(result.returncode, 0, log)
                self.assertNotIn('wifi down', calls)

    def test_concurrent_sta_is_not_disconnected_by_ap_recovery(self):
        result, calls, settings, log = self.run_loader(
            existing=True, configured=True, ap_recovers=False, concurrent_sta=True)
        self.assertNotEqual(result.returncode, 0, log)
        self.assertNotIn('wifi down', calls)
        self.assertIn('STA', log)


class WlanServiceTests(unittest.TestCase):
    SERVICE = BASE / 'overlay-openwrt/etc/init.d/wayne-wlan'
    SUPERVISOR = BASE / 'overlay-openwrt/usr/lib/wayne/wlan-supervise.sh'

    def test_init_service_uses_failure_only_supervisor(self):
        service = self.SERVICE.read_text()
        assembly = (BASE / 'scripts/assemble-2410.py').read_text()
        self.assertIn('procd_set_param command /bin/sh /usr/lib/wayne/wlan-supervise.sh', service)
        self.assertNotIn('procd_set_param respawn', service)
        self.assertIn("('overlay-openwrt/usr/lib/wayne/wlan-supervise.sh', 'usr/lib/wayne/wlan-supervise.sh')", assembly)

    def run_supervisor(self, outcomes):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            state = root / 'attempts'
            fake_loader = root / 'loader.sh'
            fake_loader.write_text(
                '#!/bin/sh\n'
                f'n=$(cat {state} 2>/dev/null || echo 0)\n'
                'n=$((n + 1))\n'
                f'echo "$n" > {state}\n'
                + ('exit 0\n' if outcomes == 'success' else 'if [ "$n" -lt 2 ]; then exit 1; fi\nexit 0\n'))
            fake_loader.chmod(0o755)
            source = self.SUPERVISOR.read_text().replace(
                'LOAD=/usr/lib/wayne/wlan-load.sh', f'LOAD={fake_loader}')
            harness = 'sleep() { echo "$1" >> ' + str(root / 'sleeps') + '; }\nlogger() { :; }\n'
            result = subprocess.run(['sh', '-c', harness + source], text=True,
                                    capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            attempts = int(state.read_text())
            sleeps = (root / 'sleeps').read_text().splitlines() if (root / 'sleeps').exists() else []
            return attempts, sleeps

    def test_supervisor_retries_failure_then_stops_after_success(self):
        attempts, sleeps = self.run_supervisor('retry')
        self.assertEqual(attempts, 2)
        self.assertEqual(sleeps, ['60'])

    def test_supervisor_does_not_repeat_successful_wifi_setup(self):
        attempts, sleeps = self.run_supervisor('success')
        self.assertEqual(attempts, 1)
        self.assertEqual(sleeps, [])


class NativeDefaultsTests(unittest.TestCase):
    def test_native_detection_defaults_disabled_before_hotplug_can_reload(self):
        spec = importlib.util.spec_from_file_location('assembly', BASE / 'scripts/assemble-2410.py')
        assert spec is not None and spec.loader is not None
        assembly = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(assembly)
        # The exact generated UCI record from 24.10.4's mac80211.uc. This
        # tests the assembly transformation, not target ucode execution.
        record = "set ${s}.disabled='0'"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            detector = root / 'lib/wifi/mac80211.uc'
            detector.parent.mkdir(parents=True)
            detector.write_text("print(`" + record + "\\n`);\n")
            patch = getattr(assembly, 'disable_wifi_autostart', lambda root: None)
            patch(root)
            self.assertNotIn(record, detector.read_text())
            self.assertIn("set ${s}.disabled='1'", detector.read_text())
            first = detector.read_bytes()
            patch(root)
            self.assertEqual(detector.read_bytes(), first)

    def test_unknown_detector_layout_fails_closed(self):
        spec = importlib.util.spec_from_file_location('assembly', BASE / 'scripts/assemble-2410.py')
        assert spec is not None and spec.loader is not None
        assembly = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(assembly)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            detector = root / 'lib/wifi/mac80211.uc'
            detector.parent.mkdir(parents=True)
            detector.write_text('// incompatible generator\n')
            patch = getattr(assembly, 'disable_wifi_autostart', lambda root: None)
            with self.assertRaises(ValueError):
                patch(root)


class FirmwareTests(unittest.TestCase):
    def stage(self, source, root):
        return subprocess.run(['sh', str(BASE / 'scripts/stage-wifi-fw.sh'),
                               str(source), str(root)], text=True,
                              capture_output=True, timeout=10)

    def test_real_firmware_aliases_and_idempotence(self):
        source = BASE / 'modem-firmware'
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for _ in range(2):
                result = self.stage(source, root)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                fw = root / 'lib/firmware/wlan/qca_cld'
                self.assertEqual((fw / 'wlanmdsp.mbn').read_bytes(),
                                 (source / 'WLANMDSP.MBN').read_bytes())
                for path in source.glob('BDWLAN.*'):
                    for name in (path.name, path.name.lower(),
                                 'bdwlan30.' + path.suffix[1:].lower()):
                        self.assertEqual((fw / name).read_bytes(), path.read_bytes())
                self.assertFalse((fw / 'wlan_mac.bin').exists())

    def test_conflicting_bdf_alias_is_preserved_and_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fw = root / 'lib/firmware/wlan/qca_cld'
            fw.mkdir(parents=True)
            target = fw / 'bdwlan30.bin'
            # Conflicting real variant, never fabricated board data.
            original = (BASE / 'modem-firmware/BDWLAN.B0A').read_bytes()
            self.assertNotEqual(original, (BASE / 'modem-firmware/BDWLAN.BIN').read_bytes())
            target.write_bytes(original)
            result = self.stage(BASE / 'modem-firmware', root)
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertEqual(target.read_bytes(), original)
            self.assertFalse(target.is_symlink())

    def test_missing_source_is_not_hidden_by_previous_staging(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'root'
            result = self.stage(BASE / 'modem-firmware', root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            source = Path(temp) / 'empty'
            source.mkdir()
            result = self.stage(source, root)
            self.assertNotEqual(result.returncode, 0, result.stdout)


class LegacyDefaultsTests(unittest.TestCase):
    def test_legacy_defaults_do_not_replace_user_ap_or_firewall(self):
        source = (BASE / 'overlay-openwrt/etc/uci-defaults/91-wifi-ap').read_text()
        harness = '''
ls() { echo phy0; }
logger() { :; }
uci() { echo "UCI MUTATION: $*"; }
wifi() { echo "RADIO MUTATION: $*"; }
'''
        # Replace the only absolute service invocation with a harmless sentinel.
        source = source.replace('/etc/init.d/firewall', 'firewall')
        harness += 'firewall() { echo "FIREWALL MUTATION: $*"; }\n' + source
        result = subprocess.run(['sh', '-c', harness], capture_output=True,
                                text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('MUTATION:', result.stdout)


class GuestBssidTests(unittest.TestCase):
    """The guest AP needs a distinct non-zero BSSID before hostapd starts.
    On this radio a second BSS with an all-zero BSSID makes hostapd fail beacon
    setup and takes the whole phy (primary included) off air. wlan-load.sh pins
    a derived BSSID via guest-mac.sh; these tests exercise that derivation and
    the wiring, offline.
    """

    GUEST_MAC = BASE / 'overlay-openwrt/usr/lib/wayne/guest-mac.sh'
    WLAN_LOAD = BASE / 'overlay-openwrt/usr/lib/wayne/wlan-load.sh'
    WIRELESS = BASE / 'overlay-openwrt/etc/config/wireless'

    def run_guest_mac(self, base):
        return subprocess.run(['sh', str(self.GUEST_MAC), base],
                              capture_output=True, text=True, timeout=10)

    def test_guest_mac_is_valid_disjoint_and_local(self):
        for base in ('fc:cb:b9:1a:37:ea', '3c:5a:b4:12:34:56',
                     '00:11:22:33:44:55'):
            r = self.run_guest_mac(base)
            self.assertEqual(r.returncode, 0, r.stderr)
            mac = r.stdout.strip()
            self.assertRegex(mac, r'^([0-9a-f]{2}:){5}[0-9a-f]{2}$')
            self.assertNotEqual(mac, base, 'guest BSSID must differ from primary')
            self.assertNotEqual(mac, '00:00:00:00:00:00')
            first = int(mac.split(':')[0], 16)
            self.assertTrue(first & 0x02, 'guest BSSID must be locally-administered')
            self.assertFalse(first & 0x01, 'guest BSSID must be unicast')

    def test_guest_mac_rejects_invalid_input(self):
        for bad in ('', 'nonsense', '0:0:0:0:0:0', 'fc:cb:b9:1a:37',
                    'fc:cb:b9:1a:37:gg'):
            r = self.run_guest_mac(bad)
            self.assertNotEqual(r.returncode, 0, bad)

    def test_wlan_load_sources_guest_mac_helper(self):
        text = self.WLAN_LOAD.read_text()
        self.assertIn('. /usr/lib/wayne/guest-mac.sh', text)
        self.assertIn('derive_guest_mac', text)
        self.assertIn('pin_guest_mac()', text)
        self.assertIn('pin_guest_mac || true', text)

    def test_wlan_load_guards_the_optional_helper_source(self):
        """A bare '.' of a missing file EXITS a non-interactive POSIX shell.

        '|| true' does not save it: the shell leaves before the list operator
        runs. check-router-rootfs.py executes this function block on the host,
        where /usr/lib/wayne/guest-mac.sh does not exist, so an unguarded source
        aborted the loader with status 2 before pin_ap_mac ever ran (the first
        24.10 release run of 15 Dec failed exactly there).
        """
        text = self.WLAN_LOAD.read_text()
        self.assertIn('if [ -f /usr/lib/wayne/guest-mac.sh ]; then', text)
        self.assertNotIn('. /usr/lib/wayne/guest-mac.sh 2>/dev/null || true', text)
        functions = text[:text.index('\nmain()')]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            address = tmp / 'wlan0-address'
            address.write_text('08:f3:95:98:bd:6c\n')
            stub = tmp / 'uci'
            stub.write_text(UCI_STUB)
            stub.chmod(0o755)
            script = ('uci() { ' + str(stub) + ' "$@"; }\n'
                      + functions.replace('/sys/class/net/wlan0/address', str(address))
                      + '\npin_ap_mac\n')
            run = subprocess.run(['sh', '-c', script], capture_output=True,
                                 text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual((tmp / 'macaddr').read_text().strip(),
                             '08:f3:95:98:bd:6c',
                             'the loader must pin the MAC even without the helper')

    def test_wlan_load_pins_guest_bssid_before_native_config(self):
        text = self.WLAN_LOAD.read_text()
        # The pin must happen before `wifi config` generates hostapd config.
        self.assertLess(text.index('pin_guest_mac || true'),
                        text.index('wifi config'))

    def test_wireless_has_no_guest_ap(self):
        """Guest AP dropped (owner decision 2026-12-18): WCN3990 has no DBS or
        dual-beacon WMI, so a second AP is impossible on this hardware. The
        config must not carry a guest VAP that could be enabled by mistake."""
        text = self.WIRELESS.read_text()
        self.assertNotIn("guest_radio0", text)
        self.assertNotIn('00:00:00:00:00:00', text)


if __name__ == '__main__':
    unittest.main()