#!/usr/bin/env python3
"""Static CI gates for the SDK-built QRTR EAGAIN fix."""
from pathlib import Path
import re
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / 'patches/libqrtr-glib-0001-retry-eagain.patch'
QMI_SCRIPT = ROOT / 'scripts/patch-qmi-proxy-sdk.sh'
W2410 = ROOT / '.github/workflows/build-2410-split-rom.yml'
W2512 = ROOT / '.github/workflows/build-2512-split-rom.yml'


class QmiProxyFixTests(unittest.TestCase):
    def test_retry_patch_is_bounded_poll_based_and_cancellable(self):
        source = PATCH.read_text()
        for token in ('#include <poll.h>', 'QRTR_SEND_MAX_ATTEMPTS',
                      'QRTR_SEND_INITIAL_BACKOFF_MS', 'QRTR_SEND_MAX_BACKOFF_MS',
                      'errno != EAGAIN', 'errno != EWOULDBLOCK',
                      'poll (&pollfd, 1', 'g_cancellable_is_cancelled'):
            self.assertIn(token, source)
        self.assertRegex(source, r'for \(attempt = 0; attempt < QRTR_SEND_MAX_ATTEMPTS; attempt\+\+\)')
        self.assertNotIn('O_NONBLOCK', source)

    def test_sdk_stager_pins_both_qmi_layers(self):
        source = QMI_SCRIPT.read_text()
        self.assertIn('libqrtr-glib/Makefile', source)
        self.assertIn('libqmi/Makefile', source)
        self.assertIn('libqrtr-glib-0001-retry-eagain.patch', source)
        self.assertIn('25.12) PKG_RELEASE=2512', source)
        self.assertIn('*) PKG_RELEASE=wayne1', source)
        subprocess.run(['sh', '-n', str(QMI_SCRIPT)], check=True)

    def test_both_lanes_build_and_ship_rebuilt_packages(self):
        r24, r25 = W2410.read_text(), W2512.read_text()
        self.assertIn('patch-qmi-proxy-sdk.sh', r24)
        self.assertIn('patch-qmi-proxy-sdk.sh', r25)
        self.assertIn('wayne-qmi-proxy-2410', r24)
        self.assertIn("-name 'libqrtr-glib_*.ipk'", r24)
        self.assertIn("-name 'libqrtr-glib-*.apk'", r25)
        self.assertIn("-name 'qmi-utils-*.apk'", r25)
        self.assertIn('--qmi-packages', r24)
        self.assertIn('package/feeds/packages/libqmi/compile', r24)
        self.assertIn('package/feeds/packages/libqmi/compile', r25)

    def test_pairing_failure_is_retryable_not_destructive(self):
        source = (ROOT / 'scripts/patch-mm-startup.py').read_text()
        self.assertIn('while ! MM_OWNER_PID=', source)
        self.assertIn('retrying while ModemManager stays alive', source)
        self.assertNotIn('kill -TERM "$CHILD"', source)


if __name__ == '__main__':
    unittest.main()
