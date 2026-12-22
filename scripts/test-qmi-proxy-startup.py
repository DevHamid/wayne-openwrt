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

    def test_procd_owns_proxy_but_service_cleans_only_unmanaged_strays(self):
        service = SERVICE.read_text()
        self.assertIn("procd_set_param command \"$QMI_PROXY\" --no-exit", service)
        self.assertIn("procd_set_param respawn 3600 5 0", service)
        # Cleanup is guarded by absence of the exact procd-managed signature;
        # only PPID-1 processes lacking --no-exit are eligible for termination.
        self.assertIn("procd_proxy_running()", service)
        self.assertIn("procd_proxy_running && return 0", service)
        self.assertIn("[ \"$_ppid\" = 1 ]", service)
        self.assertIn("*--no-exit*", service)
        self.assertIn('kill "$_p"', service)

    def test_recovery_restarts_use_service_and_keep_field_mitigations(self):
        heal = (ROOT / "overlay-openwrt/usr/lib/wayne/wayne-modem-heal").read_text()
        dpm = (ROOT / "overlay-openwrt/etc/init.d/wayne-dpm-open").read_text()
        self.assertIn('[ "$round" -eq 1 ]', heal)
        self.assertIn("wayne-qmi-proxy-control restart", heal)
        self.assertNotIn("killall -q qmi-proxy", heal)
        self.assertIn("wayne-qmi-proxy-control restart", dpm)
        self.assertNotIn("killall -q qmi-proxy", dpm)
        self.assertIn("--device-open-proxy", dpm)
        self.assertIn("proxy_ready=0", dpm)
        self.assertIn('[ "$proxy_ready" -eq 1 ] || {', dpm)
        self.assertIn("refusing ModemManager probe", dpm)
        self.assertLess(
            dpm.index("if /usr/lib/wayne/wayne-qmi-proxy-control ready"),
            dpm.index("qmi_call --device-open-proxy"),
        )

    def test_control_serializes_service_restart_and_checks_bound_socket(self):
        control = (ROOT / "overlay-openwrt/usr/lib/wayne/wayne-qmi-proxy-control").read_text()
        self.assertIn('LOCK=${LOCK:-/var/run/wayne-qmi-proxy.restart.lock}', control)
        self.assertIn('mkdir "$LOCK"', control)
        self.assertIn('"$SERVICE" restart', control)
        self.assertIn("wait_ready", control)
        self.assertIn("[ \"$ppid\" = 1 ]", control)
        self.assertIn("*--no-exit*", control)
        self.assertIn("grep -Fq '@qmi-proxy' /proc/net/unix", control)

    def test_only_dpm_open_uses_qmicli_proxy_auto_open(self):
        callers = []
        for path in (ROOT / "overlay-openwrt").rglob("*"):
            if path.is_file():
                try:
                    text = path.read_text()
                except (UnicodeDecodeError, OSError):
                    continue
                if "--device-open-proxy" in text:
                    callers.append(str(path.relative_to(ROOT)))
        self.assertEqual(callers, ["overlay-openwrt/etc/init.d/wayne-dpm-open"])

    def test_assembly_stages_service_after_modem_boot_before_mm_gate(self):
        assembly = ASSEMBLY.read_text()
        self.assertIn(
            "('overlay-openwrt/etc/init.d/wayne-qmi-proxy', 'etc/init.d/wayne-qmi-proxy')",
            assembly,
        )
        self.assertIn(
            "('overlay-openwrt/usr/lib/wayne/wayne-qmi-proxy-control', 'usr/lib/wayne/wayne-qmi-proxy-control')",
            assembly,
        )
        trigger = "('modem-boot-trigger', 97)"
        proxy = "('wayne-qmi-proxy', 97)"
        mm_gate = "('wayne-dpm-open', 98)"
        self.assertLess(assembly.index(trigger), assembly.index(proxy))
        self.assertLess(assembly.index(proxy), assembly.index(mm_gate))
        self.assertIn("'etc/init.d/wayne-qmi-proxy'", CHECK.read_text())
        self.assertIn("'usr/lib/wayne/wayne-qmi-proxy-control'", CHECK.read_text())
        self.assertIn("('wayne-qmi-proxy', 97)", CHECK.read_text())


if __name__ == "__main__":
    unittest.main()
