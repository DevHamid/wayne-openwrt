#!/usr/bin/env python3
"""Offline unit tests for the wayne-modem-guard crash-guard shell script.

Runs on the host (no device needed): the script's persistent state directory is
overridable via WAYNE_STATE_DIR, and `dmesg` is stubbed so the signature path is
exercised without touching the live kernel log.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / 'overlay-openwrt/usr/lib/wayne/wayne-modem-guard'


def run_guard(state_dir, arg, env_extra=None):
    env = dict(os.environ)
    env['WAYNE_STATE_DIR'] = str(state_dir)
    # Stub dmesg so the sig path is deterministic and never reads the host log.
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        ['sh', str(GUARD), arg], env=env, capture_output=True, text=True)


class GuardTests(unittest.TestCase):
    def test_count_increments_then_skips_at_threshold(self):
        with tempfile.TemporaryDirectory() as d:
            sd = Path(d)
            # First boot: count 1 -> "boot".
            r = run_guard(sd, 'count')
            self.assertEqual(r.returncode, 0)
            self.assertEqual(r.stdout.strip(), 'boot')
            self.assertEqual((sd / 'modem-fail-count').read_text().strip(), '1')
            # Second boot: count 2 -> still "boot".
            r = run_guard(sd, 'count')
            self.assertEqual(r.stdout.strip(), 'boot')
            self.assertEqual((sd / 'modem-fail-count').read_text().strip(), '2')
            # Third boot: count 3 -> "skip".
            r = run_guard(sd, 'count')
            self.assertEqual(r.stdout.strip(), 'skip')
            self.assertEqual((sd / 'modem-fail-count').read_text().strip(), '3')

    def test_online_clears_failure_counter(self):
        with tempfile.TemporaryDirectory() as d:
            sd = Path(d)
            run_guard(sd, 'count')  # 1
            run_guard(sd, 'count')  # 2
            run_guard(sd, 'count')  # 3 (skip state)
            r = run_guard(sd, 'online')
            self.assertEqual(r.stdout.strip(), 'cleared')
            self.assertEqual((sd / 'modem-fail-count').read_text().strip(), '0')
            # After online, back to boot state.
            r = run_guard(sd, 'count')
            self.assertEqual(r.stdout.strip(), 'boot')

    def test_skip_sets_threshold_without_increment(self):
        with tempfile.TemporaryDirectory() as d:
            sd = Path(d)
            run_guard(sd, 'skip')
            self.assertEqual((sd / 'modem-fail-count').read_text().strip(), '3')
            run_guard(sd, 'skip')
            self.assertEqual((sd / 'modem-fail-count').read_text().strip(), '3')

    def test_sig_appends_and_caps(self):
        with tempfile.TemporaryDirectory() as d:
            sd = Path(d)
            with tempfile.TemporaryDirectory() as fakebin:
                fb = Path(fakebin)
                dmesg = fb / 'dmesg'
                # Emit a signature line plus a lot of noise. The cap is 32 KiB.
                noise = 'x' * 100000
                dmesg.write_text(
                    '#!/bin/sh\nprintf "Fatal error on the modem\\n"; '
                    'printf "%s\\n" "' + noise + '"\n')
                dmesg.chmod(0o755)
                # Prepend the stub dir so dmesg resolves to our fake, while the
                # rest of the standard PATH is preserved for grep/stat/tail.
                r = run_guard(
                    sd, 'sig',
                    env_extra={'PATH': str(fb) + ':' + os.environ.get('PATH', '')})
                self.assertEqual(r.returncode, 0)
                sig = sd / 'crash-sig.log'
                self.assertTrue(sig.exists())
                # The signature line is captured and the cap is enforced.
                self.assertIn('Fatal error on the modem', sig.read_text())
                self.assertLessEqual(sig.stat().st_size, 32768)

    def test_status_reports(self):
        with tempfile.TemporaryDirectory() as d:
            sd = Path(d)
            run_guard(sd, 'count')
            run_guard(sd, 'sig')
            r = run_guard(sd, 'status')
            self.assertIn('fail_count=1', r.stdout)


if __name__ == '__main__':
    unittest.main()
