#!/usr/bin/env python3
"""Offline contract tests for the procd-owned QRTR QMI proxy."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SERVICE = ROOT / "overlay-openwrt/etc/init.d/wayne-qmi-proxy"
ASSEMBLY = ROOT / "scripts/assemble-2410.py"
CHECK = ROOT / "scripts/check-2410.py"


class QmiProxyLifecycleTests(unittest.TestCase):
    def test_service_owns_a_persistent_no_exit_proxy(self):
        self.assertTrue(SERVICE.is_file(), "missing qmi-proxy init service")
        result = subprocess.run(["sh", "-n", str(SERVICE)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        source = SERVICE.read_text()
        self.assertIn("START=97", source)
        self.assertIn("USE_PROCD=1", source)
        self.assertIn("/usr/libexec/qmi-proxy", source)
        self.assertIn("--no-exit", source)
        # retry 0 = unlimited. A finite retry budget leaves the proxy dead for
        # the rest of the boot once it crashes a few times (device 2026-12-19:
        # exit 139, procd stopped respawning, no modem object afterwards).
        self.assertIn("procd_set_param respawn 3600 5 0", source)
        self.assertNotIn("respawn 3600 5 5", source)
        self.assertNotIn("qmi-proxy --no-exit &", source)

    def test_start_service_registers_exact_command_and_respawn(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            calls = root / "calls"
            fake_proxy = root / "qmi-proxy"
            fake_proxy.write_text("#!/bin/sh\nexit 0\n")
            fake_proxy.chmod(0o755)
            source = SERVICE.read_text().replace(
                "/usr/libexec/qmi-proxy", str(fake_proxy)
            )
            script = root / "service.sh"
            script.write_text(source)
            harness = r'''
set -eu
. "$SERVICE"
procd_open_instance() { echo open >> "$CALLS"; }
procd_set_param() { printf '%s\n' "$*" >> "$CALLS"; }
procd_close_instance() { echo close >> "$CALLS"; }
start_service
'''
            result = subprocess.run(
                ["sh", "-c", harness, "test"],
                env=dict(os.environ, CALLS=str(calls), SERVICE=str(script)),
                capture_output=True,
                text=True,
                timeout=5,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                calls.read_text().splitlines(),
                [
                    "open",
                    f"command {fake_proxy} --no-exit",
                    "respawn 3600 5 0",
                    "stdout 1",
                    "stderr 1",
                    "close",
                ],
            )

    def test_assembly_stages_service_after_modem_boot_before_mm_gate(self):
        assembly = ASSEMBLY.read_text()
        self.assertIn(
            "('overlay-openwrt/etc/init.d/wayne-qmi-proxy', 'etc/init.d/wayne-qmi-proxy')",
            assembly,
        )
        trigger = "('modem-boot-trigger', 97)"
        proxy = "('wayne-qmi-proxy', 97)"
        mm_gate = "('wayne-dpm-open', 98)"
        self.assertLess(assembly.index(trigger), assembly.index(proxy))
        self.assertLess(assembly.index(proxy), assembly.index(mm_gate))
        self.assertIn("'etc/init.d/wayne-qmi-proxy'", CHECK.read_text())
        self.assertIn("('wayne-qmi-proxy', 97)", CHECK.read_text())


if __name__ == "__main__":
    unittest.main()
