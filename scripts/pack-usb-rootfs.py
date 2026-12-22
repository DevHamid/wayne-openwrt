#!/usr/bin/env python3
"""Pack a staged OpenWrt root as a compressed MBR + ext4 disk image."""
import argparse
import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

LABEL = 'WAYNE_ROOT'
# Deliberately conservative rescue profile; modem/WLAN depend on internal NV.
SAFE_SERVICES = {'boot', 'system', 'sysctl', 'log', 'urngd', 'network', 'dnsmasq',
                 'firewall', 'dropbear', 'rpcd', 'uhttpd', 'cron', 'done', 'umount', 'led'}
DENY = '#!/bin/sh\necho "disabled in Wayne USB rescue track" >&2\nexit 1\n'


def replace(root, name, data, mode=0o755):
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        target.unlink()
    target.write_text(data)
    target.chmod(mode)


def sanitize(root):
    if not (root / 'sbin/init').exists() and not (root / 'sbin/init').is_symlink():
        raise ValueError('source lacks /sbin/init')
    for entry in (root / 'etc/rc.d').glob('*'):
        service = entry.name[3:]
        if service not in SAFE_SERVICES:
            entry.unlink()
    for name in ('etc/init.d/usb-gadget', 'usb-gadget.sh', 'usr/lib/wayne/usb-gadget.sh',
                 'sbin/sysupgrade', 'usr/sbin/wayne-ota', 'usr/lib/wayne/wayne-sysupgrade',
                 'usr/lib/wayne/sdcard-mount', 'sbin/block', 'sbin/swapon', 'sbin/jffs2reset',
                 'sbin/firstboot'):
        replace(root, name, DENY)
    # Neither fstools preinit nor its shutdown/done hooks may scan internal flash.
    replace(root, 'sbin/mount_root', '#!/bin/sh\n# USB root already mounted by initramfs.\nexit 0\n')
    replace(root, 'etc/config/fstab', "config global\n\toption anon_mount '0'\n\toption auto_mount '0'\n\toption anon_swap '0'\n\toption auto_swap '0'\n", 0o644)
    replace(root, 'etc/fstab', '# USB root is owned by the initramfs; no internal mounts.\n', 0o644)
    replace(root, 'etc/wayne-usb-root', LABEL + '\nUSB rescue: normal OTA, gadget, internal mounts and radio autostart disabled.\n', 0o644)
    for name in ('dev', 'proc', 'sys', 'tmp', 'mnt', 'rom', 'overlay'):
        path = root / name
        if path.is_symlink():
            path.unlink()
        path.mkdir(parents=True, exist_ok=True)
    # Generic x86/EFI preinit must never substitute /dev/root or rootfs_data.
    replace(root, 'lib/preinit/80_mount_root', '# Wayne USB: real root and overlay supplied by /init.\n', 0o644)


def make_mbr(sectors):
    if not 2048 < sectors <= 0xffffffff:
        raise ValueError('MBR size out of range')
    mbr = bytearray(512)
    struct.pack_into('<I', mbr, 440, 0x5741594e)
    # CHS saturated; Linux uses LBA. Type 0x83; no misleading PC boot code/flag.
    struct.pack_into('<B3sB3sII', mbr, 446, 0, b'\xfe\xff\xff', 0x83, b'\xfe\xff\xff', 2048, sectors - 2048)
    mbr[510:] = b'\x55\xaa'
    return mbr


def pack(source, output, size_mib):
    if not source.is_dir() or source.is_symlink():
        raise ValueError('source must be a real directory')
    if not output.name.endswith('.img.xz'):
        raise ValueError('output must end with .img.xz')
    # Never accept a real disk or overwrite an existing artifact by accident.
    if output.exists() or output.is_symlink():
        raise ValueError('output exists; choose a new regular-file path')
    if output.resolve().is_relative_to(source.resolve()):
        raise ValueError('output must be outside source tree')
    if size_mib < 64 or size_mib > 16384:
        raise ValueError('size-mib must be 64..16384')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='wayne-usb-') as tmp:
        tmp = Path(tmp)
        root = tmp / 'root'
        subprocess.run(['cp', '-a', str(source), str(root)], check=True)
        sanitize(root)
        part = tmp / 'root.ext4'
        with part.open('wb') as f:
            f.truncate((size_mib - 1) * 1024 * 1024)
        # Disable newer ext4 features that vendor 4.19 kernels do not understand.
        subprocess.run(['mke2fs', '-q', '-t', 'ext4', '-F', '-b', '4096', '-L', LABEL,
                        '-U', '5741594e-4500-4000-8000-000000000001',
                        '-O', '^64bit,^metadata_csum,^orphan_file,^metadata_csum_seed',
                        '-E', 'lazy_itable_init=0,lazy_journal_init=0', '-m', '0',
                        '-d', str(root), str(part)], check=True)
        subprocess.run(['e2fsck', '-fn', str(part)], check=True)
        raw = tmp / 'rootfs-usb.img'
        with raw.open('xb') as disk, part.open('rb') as fs:
            disk.truncate(size_mib * 1024 * 1024)
            disk.write(make_mbr(size_mib * 2048))
            disk.seek(1024 * 1024)
            shutil.copyfileobj(fs, disk)
        compressed = tmp / 'rootfs-usb.img.xz'
        with compressed.open('wb') as stream:
            subprocess.run(['xz', '-9', '-T0', '--stdout', str(raw)],
                           check=True, stdout=stream)
        compressed.replace(output)
    layout = output.with_name(output.name[:-len('.img.xz')] + '.layout.json')
    layout.write_text(json.dumps({
        'table': 'dos', 'sector_size': 512, 'start_sector': 2048,
        'partition_type': '83', 'filesystem': 'ext4', 'label': LABEL,
        'size_mib': size_mib, 'default_mount': 'ro,noload + RAM overlay',
        'boot_method': 'fastboot boot boot-usb.img; not a standalone firmware boot disk',
        'compression': 'xz -9 -T0',
    }, indent=2) + '\n')
    print(f'PASS: {output} ({output.stat().st_size} bytes compressed, {size_mib} MiB raw), MBR LBA2048 ext4 {LABEL}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--size-mib', type=int, default=1024)
    args = p.parse_args()
    pack(args.source, args.output, args.size_mib)


if __name__ == '__main__':
    main()
