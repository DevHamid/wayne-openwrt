#!/usr/bin/env python3
"""Compile a host-only QMI peer; never opens a real radio socket."""
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]

class Protocol(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="wlfw-protocol-")
        cls.dir = pathlib.Path(cls.temp.name)
        cls.exe = cls.dir / "peer"
        (cls.dir / "bdwlan.bin").write_bytes(bytes(19152))
        subprocess.run(["cc", "-D_GNU_SOURCE", "-Wall", "-Wextra", "-o", str(cls.exe),
                        str(ROOT / "scripts/fixtures/wlfw-protocol-test.c")], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_case(self, name):
        result = subprocess.run([str(self.exe), name, str(self.dir)], capture_output=True, text=True, cwd=self.dir)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS " + name, result.stdout)

for case in ("legacy-final", "success", "already-ready", "intermediate", "internal", "unknown-build",
             "unknown-chip", "unknown-family", "bad-result", "bad-error-high", "missing-result"):
    setattr(Protocol, "test_" + case.replace("-", "_"), lambda self, name=case: self.run_case(name))

if __name__ == "__main__":
    unittest.main()
