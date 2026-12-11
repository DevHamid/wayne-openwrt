#!/usr/bin/env python3
"""Audit beta worker checkpoints; optionally push committed tips without force."""
import argparse
import json
import subprocess
from typing import Any

BRANCHES = (
    'ci/le9uo-kernel-default',
    'fix/modem-boot-qmi-persistence',
    'fix/charge-limit-enable',
    'fix/wayne-wifi-bringup-audit',
    'feat/wayne-dashboard-thermal-panels',
    'docs/sysupgrade-stock-comparison-t-f850affb',
    'docs/wayne-usb-boot-emmc-readonly-t_04f503d1',
    'docs/beta-progress-20261211',
)


def git(*args, cwd=None):
    result = subprocess.run(['git', *args], cwd=cwd, text=True,
                            capture_output=True, timeout=120)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return result.stdout.strip()


def audit(push=False):
    remote = git('remote', 'get-url', 'origin')
    if remote not in ('https://github.com/DevHamid/wayne-openwrt.git',
                      'git@github.com:DevHamid/wayne-openwrt.git'):
        raise RuntimeError('Refusing an origin other than DevHamid/wayne-openwrt')
    worktrees = {}
    for block in git('worktree', 'list', '--porcelain').split('\n\n'):
        fields = dict(line.split(' ', 1) for line in block.splitlines() if ' ' in line)
        if 'branch' in fields:
            worktrees[fields['branch'].removeprefix('refs/heads/')] = fields['worktree']
    rows = []
    for branch in BRANCHES:
        ref = f'refs/heads/{branch}'
        row: dict[str, Any] = {'branch': branch}
        try:
            row['local'] = git('rev-parse', '--verify', ref)
            path = worktrees.get(branch)
            row['dirty'] = git('status', '--porcelain', cwd=path).splitlines() if path else []
            if push:
                git('push', 'origin', f'{ref}:{ref}')
            remote_lines = git('ls-remote', '--heads', 'origin', ref).splitlines()
            row['remote'] = remote_lines[0].split()[0] if remote_lines else None
            row['backed_up'] = row['local'] == row['remote'] and not row['dirty']
        except RuntimeError as error:
            row['error'] = str(error)
            row['backed_up'] = False
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--push', action='store_true',
                        help='push committed feature tips; never stage, commit, merge or force')
    args = parser.parse_args()
    try:
        rows = audit(args.push)
    except (RuntimeError, subprocess.TimeoutExpired) as error:
        print(json.dumps({'ok': False, 'error': str(error)}))
        return 1
    ok = all(row['backed_up'] for row in rows)
    print(json.dumps({'ok': ok, 'branches': rows}, indent=2))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
