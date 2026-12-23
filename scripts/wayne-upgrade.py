#!/usr/bin/env python3
"""Install Wayne OTA hooks after all distro packages (24 opkg and 25 APK)."""
from pathlib import Path
import shutil
import subprocess

SELECTION = r'''# Wayne SYSTEM-root config selection: /etc is live, including userdata mounts.
if [ "$SAVE_OVERLAY" = 1 ] && [ "$SAVE_OVERLAY_PATH" = / ]; then
    echo "Wayne does not support -o; use -c to preserve live /etc" >&2
    exit 1
fi
build_list_of_backup_wayne_files() {
    { list_static_conffiles "$find_filter"; list_changed_conffiles
      find /etc \( -type f -o -type l \) $find_filter |
        sed -e '\,^/etc/board.json$,d' -e '\,^/etc/urandom.seed$,d' \
            -e '\,^/etc/apk/world$,d' -e '\,/[^/]*-opkg$,d'
    } | sort -u > "$1"
}
if [ "$SAVE_OVERLAY" = 1 ]; then
    sysupgrade_init_conffiles="build_list_of_backup_wayne_files"
else
    sysupgrade_init_conffiles="build_list_of_backup_config_files"
fi
'''
HANDOFF = '''# Wayne stages on mounted SYSTEM, not procd's unmounted ramfs root.
# Validation, --test, confirmation and config backup completed above.
export WAYNE_SAVE_CONFIG="$SAVE_CONFIG"
export WAYNE_CONFIG_ARCHIVE=""
[ "$SAVE_CONFIG" = 0 ] || export WAYNE_CONFIG_ARCHIVE="$CONF_TAR"
exec /usr/lib/wayne/wayne-sysupgrade "$IMAGE"
exit 1

'''
PATHS = ('lib/upgrade/platform.sh', 'usr/lib/wayne/wayne-sysupgrade', 'usr/sbin/wayne-ota',
         'usr/sbin/wayne-web-flash')


def install(repo, root):
    for name in PATHS:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        # Unlink a stock symlink rather than following it outside the rootfs.
        if target.is_symlink():
            target.unlink()
        shutil.copyfile(repo / 'overlay-openwrt' / name, target)
        target.chmod(0o644 if name.endswith('.sh') else 0o755)
    cli = root / 'sbin/sysupgrade'
    text = cli.read_text()
    if SELECTION not in text:
        start = text.find('if [ $SAVE_OVERLAY = 1 ]; then\n')
        end = text.find('\nfi\n', start)
        anchor = 'install_bin /sbin/upgraded'
        if start < 0 or end < 0 or text.count(anchor) != 1:
            raise ValueError('Unknown upstream sysupgrade layout; refusing unsafe handoff')
        text = text[:start] + SELECTION + text[end + len('\nfi\n'):]
        text = text.replace(anchor, HANDOFF + anchor)
        cli.write_text(text)
    subprocess.run(['sh', '-n', str(cli)], check=True)


def check(root):
    repo = Path(__file__).resolve().parents[1]
    for name in PATHS:
        assert (root / name).read_bytes() == (repo / 'overlay-openwrt' / name).read_bytes(), \
            f'Wayne upgrade override not shipped verbatim: {name}'
    hooks = (root / PATHS[0]).read_text()
    for token in ('command -v hexdump', 'b=($1<0)?$1+256:$1', 'printf "%u\\n", v'):
        assert token in hooks, f'installed platform.sh lacks unsigned decoder: {token}'
    text = (root / 'sbin/sysupgrade').read_text()
    assert SELECTION in text and HANDOFF in text, 'Wayne sysupgrade CLI patch absent'
    assert "Cannot find '/overlay/upper/etc'" not in text, 'stock overlay config guard remains'
    assert text.index('if [ $TEST -eq 1 ]; then') < text.index(HANDOFF)
    assert text.index(HANDOFF) < text.index('install_bin /sbin/upgraded')
    subprocess.run(['sh', '-n', str(root / 'sbin/sysupgrade')], check=True)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('root', type=Path)
    parser.add_argument('--install', action='store_true')
    args = parser.parse_args()
    if args.install:
        install(Path(__file__).resolve().parents[1], args.root)
    else:
        check(args.root)
    print('PASS: installed Wayne OTA hooks, unsigned decoder and SYSTEM config handoff')
