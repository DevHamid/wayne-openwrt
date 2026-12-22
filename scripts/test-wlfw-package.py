#!/usr/bin/env python3
"""Offline gates for the WLFW binary that the WLAN loader requires."""
import importlib.util
import os
from pathlib import Path
import struct
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('assembly_wlfw', BASE / 'scripts/assemble-2410.py')
assert spec is not None and spec.loader is not None
assembly = importlib.util.module_from_spec(spec)
spec.loader.exec_module(assembly)


class WlfwPackagingTests(unittest.TestCase):
    def test_missing_helper_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, 'build-wlfw.sh'):
                assembly.require_wlfw_helper(Path(tmp))

    def test_empty_nonexecutable_or_wrong_architecture_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            helper = root / 'build/wlfw-out/wayne-wlfw'
            helper.parent.mkdir(parents=True)
            for content, mode in [(b'', 0o755), (b'#!/bin/sh\n', 0o755),
                                  (b'\x7fELF\x02\x01' + bytes(12) + struct.pack('<H', 62), 0o755),
                                  (b'\x7fELF\x02\x01' + bytes(12) + struct.pack('<H', 183), 0o644)]:
                helper.write_bytes(content)
                helper.chmod(mode)
                with self.assertRaises(ValueError):
                    assembly.require_wlfw_helper(root)

    def test_real_cross_compiled_helper_is_accepted_when_supplied(self):
        binary = os.environ.get('WLFW_TEST_BINARY')
        if not binary:
            self.skipTest('set WLFW_TEST_BINARY for real aarch64 artifact validation')
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            helper = root / 'build/wlfw-out/wayne-wlfw'
            helper.parent.mkdir(parents=True)
            shutil.copy2(binary, helper)
            self.assertEqual(assembly.require_wlfw_helper(root), helper)

    def test_every_assembly_entrypoint_builds_and_checks_helper(self):
        entrypoints = []
        for workflow in sorted((BASE / '.github/workflows').glob('*.yml')):
            lines = workflow.read_text().splitlines()
            for i, line in enumerate(lines):
                if 'python3 scripts/assemble-2410.py --source ' not in line:
                    continue
                entrypoints.append(workflow.name)
                self.assertIn('bash scripts/build-wlfw.sh "$GITHUB_WORKSPACE/build/wlfw-out"', lines[i - 2])
                self.assertIn('test -x "$GITHUB_WORKSPACE/build/wlfw-out/wayne-wlfw"', lines[i - 1])
                self.assertIn('test -x build/openwrt/usr/lib/wayne/wayne-wlfw', lines[i + 1])
        self.assertEqual(len(entrypoints), 4, entrypoints)

    def test_preflight_precedes_output_creation_and_payload_is_mandatory(self):
        source = (BASE / 'scripts/assemble-2410.py').read_text()
        main = source[source.index('def main():'):]
        self.assertLess(main.index('require_wlfw_helper(repo)'), main.index('root.mkdir('))
        self.assertIn("('build/wlfw-out/wayne-wlfw', 'usr/lib/wayne/wayne-wlfw'),", main)
        self.assertNotIn("if (repo / 'build/wlfw-out/wayne-wlfw').exists()", main)
        workflow = (BASE / '.github/workflows/build-2410-split-rom.yml').read_text()
        self.assertIn('./usr/lib/wayne/wayne-wlfw ./etc/init.d/wayne-wlfw ./etc/rc.d/S98wayne-wlfw', workflow)


if __name__ == '__main__':
    unittest.main()
