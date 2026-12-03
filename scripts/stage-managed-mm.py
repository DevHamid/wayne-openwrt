#!/usr/bin/env python3
"""Stage the CI-built managed MM into an OFFLINE assembled rootfs.

Never run this against the phone's live / (SYSTEM). Live tests use temporary
bind mounts and netifd dynamic interfaces instead of persistent installation.
No kernel build, image write, opkg script execution or flashing occurs here.
"""
import argparse
import importlib.util
import io
import pathlib
import re
import shutil
import tarfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
MARKER = b"Wayne managed bearer endpoint=embedded/1 mux=1 child=rmnet_data0 DL applied"


def stage(root, package, apn):
    root = root.resolve()
    if root == pathlib.Path('/') or not (root / 'etc/init.d/wayne-dpm-open').is_file():
        raise ValueError('require an offline Wayne rootfs; live / is forbidden')
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}', apn):
        raise ValueError('APN must be an explicit simple APN, not shell/config syntax')
    with tarfile.open(package, 'r:*') as ipk:
        data_name = next(n for n in ipk.getnames() if n.removeprefix('./').startswith('data.tar.'))
        control_name = next(n for n in ipk.getnames() if n.removeprefix('./').startswith('control.tar.'))
        data_file = ipk.extractfile(data_name)
        control_file = ipk.extractfile(control_name)
        assert data_file is not None and control_file is not None
        data, control = data_file.read(), control_file.read()
    with tarfile.open(fileobj=io.BytesIO(control), mode='r:*') as archive:
        member = next(m for m in archive.getmembers() if m.name.removeprefix('./') == 'control')
        source = archive.extractfile(member)
        assert source is not None
        fields = dict(line.split(': ', 1) for line in source.read().decode().splitlines() if ': ' in line)
    if fields.get('Package') != 'modemmanager' or fields.get('Version') != '1.22.0-r24' or fields.get('Architecture') != 'aarch64_generic':
        raise ValueError('require exact CI managed modemmanager 1.22.0-r24 aarch64_generic package')
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as archive:
        member = next(m for m in archive.getmembers() if m.name.removeprefix('./') == 'usr/sbin/ModemManager')
        binary = archive.extractfile(member)
        assert binary is not None
        if MARKER not in binary.read():
            raise ValueError('package lacks native managed bearer implementation')
        archive.extractall(root, filter='tar')
    spec = importlib.util.spec_from_file_location('assemble', ROOT / 'scripts/assemble-2410.py')
    assert spec is not None and spec.loader is not None
    assemble = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(assemble)
    assemble.patch_ipa_netport(root)
    assemble.patch_qcom_soc_rule(root)
    init = root / 'etc/init.d/modemmanager'
    text = init.read_text()
    if text.count('START=70') != 1:
        raise ValueError('unexpected ModemManager init ordering')
    init.write_text(text.replace('START=70', 'START=99'))
    uim = root / 'etc/init.d/wayne-uim-activate'
    text = uim.read_text()
    if text.count('START=99') != 1:
        raise ValueError('unexpected UIM init ordering')
    uim.write_text(text.replace('START=99', 'START=98'))
    # DPM runs synchronously at S98; UIM follows at S98; MM starts at S99.
    # Remove the old early-daemon restart, which defeats that ordering.
    dpm = root / 'etc/init.d/wayne-dpm-open'
    text, count = re.subn(r'\tif \[ -x "\$MM_INIT" \]; then\n.*?\n\tfi',
                         '\t# MM is deliberately started at S99, after DPM and UIM.',
                         dpm.read_text(), flags=re.S)
    if count != 1:
        raise ValueError('unexpected DPM restart stanza')
    dpm.write_text(text)
    wrapper = root / 'usr/sbin/ModemManager-wrapper'
    text = wrapper.read_text()
    anchor = '\n\tmm_report_events_from_cache\n'
    if text.count(anchor) != 1:
        raise ValueError('unexpected ModemManager wrapper')
    wrapper.write_text(text.replace(anchor, anchor + '\t/usr/lib/wayne/mm-netport-replay || logger -t mm-netport "startup replay failed"\n'))
    monitor = root / 'usr/sbin/ModemManager-monitor'
    text = monitor.read_text()
    anchor = '\tsysfspath=$(modemmanager_get_field "${modemstatus}" "modem.generic.physdev")\n'
    if text.count(anchor) != 1:
        raise ValueError('unexpected ModemManager monitor physical-device lookup')
    monitor.write_text(text.replace(anchor, anchor +
        '\t# Native no-udev QRTR UID is valid without a physical sysfs device.\n'
        '\t[ -n "${sysfspath}" ] || [ "${device}" != "qcom-soc" ] || sysfspath="qcom-soc"\n'))
    target = root / 'usr/lib/wayne/mm-netport-replay'
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / 'overlay-openwrt/usr/lib/wayne/mm-netport-replay', target)
    target.chmod(0o755)
    for name, order in [('modemmanager', 99), ('wayne-uim-activate', 98)]:
        for path in (root / 'etc/rc.d').glob('S[0-9][0-9]' + name):
            path.unlink()
        (root / f'etc/rc.d/S{order}{name}').symlink_to('../init.d/' + name)
    network = root / 'etc/config/network'
    text = network.read_text()
    if re.search(r"config\s+interface\s+['\"]?wwan(?:['\"]|\s|$)", text):
        raise ValueError('existing wwan configuration must be preserved; configure it explicitly')
    network.write_text(text + "\nconfig interface 'wwan'\n\toption proto 'modemmanager'\n"
        "\toption device 'qcom-soc'\n\toption apn '" + apn + "'\n"
        "\toption iptype 'ipv4'\n\toption allow_roaming '0'\n\toption auto '1'\n")
    status = root / 'usr/lib/opkg/status'
    entries = list(assemble.package_fields(status.read_text()))
    for entry in entries:
        if entry.get('Package') == 'modemmanager':
            entry.update(fields)
            entry['Status'] = 'install ok installed'
    status.write_text('\n\n'.join('\n'.join(f'{k}: {v}' for k, v in e.items()) for e in entries) + '\n\n')
    print('Staged native managed MM r24, DPM/UIM-before-MM order, restart pairing replay and netifd wwan auto=1')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=pathlib.Path)
    parser.add_argument('package', type=pathlib.Path)
    parser.add_argument('--apn', required=True)
    args = parser.parse_args()
    stage(args.root, args.package, args.apn)
