#!/usr/bin/env python3
"""Offline tests for overlay-openwrt/etc/init.d/wayne-crashlog.

The service decides whether a kernel panic survives long enough to be read, so
its behaviour is pinned here: copy every pstore record, summarise the panic
lines, clear pstore only after the copy, and never grow without bound.

Run: python3 scripts/test-crashlog.py -v
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "overlay-openwrt" / "etc" / "init.d" / "wayne-crashlog"

CONSOLE = "console-ramoops-0"
DMESG0 = "dmesg-ramoops-0"
DMESG1 = "dmesg-ramoops-1"


class CrashlogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="crashlog-"))
        self.pstore = self.tmp / "pstore"
        self.dest = self.tmp / "crash"
        self.pstore.mkdir()
        (self.pstore / CONSOLE).write_text("boot console line\n")
        (self.pstore / DMESG0).write_text(
            "[  12.3] Unable to handle kernel paging request at virtual address\n"
            "[  12.4] PC is at qmi_txn_cancel+0x40/0x90\n"
        )
        (self.pstore / DMESG1).write_text("[  11.0] Kernel panic - not syncing: Fatal exception\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_start(self):
        env = dict(os.environ)
        env.update(WAYNE_PSTORE=str(self.pstore), WAYNE_CRASH_DIR=str(self.dest))
        return subprocess.run(
            ["sh", "-c", '. "$1"; start', "sh", str(SCRIPT)],
            capture_output=True,
            text=True,
            env=env,
        )

    def captures(self):
        return sorted(p for p in self.dest.iterdir() if p.is_dir())

    def test_copies_every_record_and_clears_pstore(self):
        r = self.run_start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        dirs = self.captures()
        self.assertEqual(len(dirs), 1)
        d = dirs[0]
        for name in (CONSOLE, DMESG0, DMESG1):
            self.assertTrue((d / name).is_file(), f"{name} was not copied")
        self.assertIn("files=", (d / "meta.txt").read_text())
        self.assertIn("kernel=", (d / "meta.txt").read_text())
        summary = (d / "summary.txt").read_text()
        self.assertIn("Kernel panic", summary)
        self.assertIn("qmi_txn_cancel", summary)
        self.assertEqual(list(self.pstore.iterdir()), [], "pstore must be cleared after the copy")

    def test_empty_pstore_writes_nothing(self):
        for f in self.pstore.iterdir():
            f.unlink()
        r = self.run_start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(self.dest.exists() and self.captures())

    def test_keeps_only_the_newest_captures(self):
        # Four pre-existing captures plus this boot: the oldest must go.
        for i in range(4):
            old = self.dest / f"2026010{i}T000000Z"
            old.mkdir(parents=True)
            (old / "meta.txt").write_text("boot=old\n")
            os.utime(old, (1000 + i, 1000 + i))
        r = self.run_start()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.captures()), 3, "only the newest three captures may stay")
        self.assertFalse((self.dest / "20260100T000000Z").exists())

    def test_start_order_is_early(self):
        text = SCRIPT.read_text()
        self.assertIn("START=10", text)
        self.assertIn("wayne-modem-guard", text, "the reason for the ordering must stay documented")


if __name__ == "__main__":
    unittest.main()
