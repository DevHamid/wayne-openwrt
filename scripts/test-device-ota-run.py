#!/usr/bin/env python3
"""Offline tests for scripts/device-ota-run.sh.

The runner is the only thing standing between a verified release asset and a
phone that reboots, so its guard rails get tested without a phone: gh, scp and
ssh are stubbed, the sha256 check runs for real, and the assertions are on the
command log and the exit code.

Run: python3 scripts/test-device-ota-run.py -v
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "device-ota-run.sh"
ASSET_2410 = "immortalwrt-24.10.4-wayne-sysupgrade.bin"
ASSET_2512 = "immortalwrt-25.12.1-testbuild-wayne-sysupgrade.bin"

STUB_GH = """#!/usr/bin/env bash
# gh release download TAG -R REPO -p A [-p B] -D DIR --clobber
echo "gh $*" >> "$STUB_LOG"
dir=""
prev=""
for a in "$@"; do
  [ "$prev" = "-D" ] && dir="$a"
  prev="$a"
done
[ -n "$dir" ] || exit 1
mkdir -p "$dir"
cp "$STUB_FIXTURES"/* "$dir"/
"""

STUB_SCP = """#!/usr/bin/env bash
echo "scp $*" >> "$STUB_LOG"
src="${@: -2:1}"
dst="${@: -1}"
cp "$src" "$STUB_DIR/uploaded.bin"
[ -n "$dst" ] || exit 1
"""

STUB_SSH = """#!/usr/bin/env bash
cmd="${@: -1}"
echo "ssh $cmd" >> "$STUB_LOG"
case "$cmd" in
  *sha256sum*) sha256sum "$STUB_FIXTURES/$ASSET_NAME" | awk '{print $1}' ;;
  *"sysupgrade --test"*) exit "${STUB_TEST_RC:-0}" ;;
  *"sysupgrade -c"*) echo "INSTALL -c" >> "$STUB_LOG"; exit 255 ;;
  *"sysupgrade -n"*) echo "INSTALL -n" >> "$STUB_LOG"; exit 255 ;;
  *wayne-build.json*) cat "$STUB_DIR/build.json" ;;
  *"sh -s"*) cat > /dev/null; echo "VERIFY" >> "$STUB_LOG"; cat "$STUB_DIR/checks.txt" ;;
  *) exit 0 ;;
esac
"""


class DeviceOtaRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ota-test-"))
        self.bin = self.tmp / "bin"
        self.fix = self.tmp / "fixtures"
        self.dl = self.tmp / "downloads"
        self.stubdir = self.tmp / "stub"
        for d in (self.bin, self.fix, self.stubdir):
            d.mkdir(parents=True)
        (self.fix / ASSET_2410).write_bytes(b"rom-image-fixture\n")
        (self.fix / ASSET_2512).write_bytes(b"rom-image-fixture-2512\n")
        digest = subprocess.run(
            ["sha256sum", ASSET_2410], cwd=self.fix, capture_output=True, text=True
        ).stdout.strip()
        (self.fix / "SHA256SUMS").write_text(digest + "\n")
        (self.stubdir / "checks.txt").write_text(
            "CHECK|app-version|PASS|1.3.6-r1\nCHECK|modem|PASS|online\n"
        )
        (self.stubdir / "build.json").write_text('{"version":"beta17"}\n')
        self.log = self.tmp / "calls.log"
        self.log.write_text("")
        for name, body in (("gh", STUB_GH), ("scp", STUB_SCP), ("ssh", STUB_SSH)):
            p = self.bin / name
            p.write_text(body)
            p.chmod(0o755)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_script(self, *args, test_rc="0"):
        env = dict(os.environ)
        env.update(
            PATH=f"{self.bin}:{env['PATH']}",
            STUB_LOG=str(self.log),
            STUB_FIXTURES=str(self.fix),
            STUB_DIR=str(self.stubdir),
            STUB_TEST_RC=test_rc,
            ASSET_NAME=ASSET_2410,
            HOME=str(self.tmp),
        )
        return subprocess.run(
            ["bash", str(SCRIPT), "--dir", str(self.dl), *args],
            capture_output=True,
            text=True,
            env=env,
        )

    def calls(self):
        return self.log.read_text()

    def test_script_parses(self):
        r = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_default_run_never_installs(self):
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        log = self.calls()
        self.assertIn("sysupgrade --test", log)
        self.assertNotIn("INSTALL", log)
        self.assertIn("nothing installed", r.stdout)

    def test_install_keeps_config_and_collects_evidence(self):
        ev = self.tmp / "evidence.txt"
        r = self.run_script("--install", "--evidence", str(ev))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        log = self.calls()
        self.assertIn("INSTALL -c", log)
        self.assertIn("wayne-build.json", log)
        self.assertIn("VERIFY", log)
        body = ev.read_text()
        self.assertIn("CHECK|app-version|PASS|1.3.6-r1", body)
        self.assertIn("install=1 clean=0", body)

    def test_clean_uses_n(self):
        r = self.run_script("--install", "--clean", "--evidence", str(self.tmp / "e.txt"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("INSTALL -n", self.calls())

    def test_failed_test_aborts_before_copy(self):
        r = self.run_script(test_rc="1")
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("INSTALL", self.calls())
        self.assertNotIn("VERIFY", self.calls())

    def test_sha_mismatch_refuses_to_copy(self):
        (self.fix / "SHA256SUMS").write_text("0" * 64 + "  " + ASSET_2410 + "\n")
        r = self.run_script()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("sha256 mismatch", r.stderr)
        self.assertNotIn("scp", self.calls())

    def test_fail_check_line_makes_the_run_fail(self):
        (self.stubdir / "checks.txt").write_text("CHECK|modem|FAIL|no operator\n")
        ev = self.tmp / "evidence.txt"
        r = self.run_script("--install", "--evidence", str(ev))
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAIL|no operator", ev.read_text())

    def test_dry_run_touches_nothing(self):
        r = self.run_script("--install", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls(), "")
        self.assertFalse(self.dl.exists() and any(self.dl.iterdir()))


if __name__ == "__main__":
    unittest.main()
