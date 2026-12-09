#!/usr/bin/env python3
"""Exercise config provenance and the boot-kernel diagnostics gate without builds."""
import gzip
import importlib.util
from pathlib import Path
import tempfile
import unittest

SCRIPT = Path(__file__).with_name('kernel-diagnostics.py')


class DiagnosticsTest(unittest.TestCase):
    def load(self):
        self.assertTrue(SCRIPT.exists(), 'boot-kernel diagnostics verifier is missing')
        spec = importlib.util.spec_from_file_location('diagnostics', SCRIPT)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_rejects_old_embedded_config_even_with_pstore_sidecar(self):
        module = self.load()
        good = ''.join(f'CONFIG_{s}=y\n' for s in module.REQUIRED)
        bad = '# CONFIG_PSTORE is not set\n'
        image = gzip.compress(b'Image' + b'IKCFG_ST' + gzip.compress(bad.encode()) + b'IKCFG_ED') + b'DTB'
        with self.assertRaisesRegex(ValueError, 'PSTORE'):
            module.verify(image, good)

    def test_patch_uses_resolved_config_and_is_idempotent(self):
        module = self.load()
        old = '$(obj)/config_data.gz: arch/arm64/configs/vendor/sdm660-perf-full_defconfig FORCE\n\t$(call if_changed,gzip)\n'
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'kernel').mkdir()
            target = root / 'kernel/Makefile'
            target.write_text(old)
            module.patch_ikconfig(root)
            module.patch_ikconfig(root)
            self.assertEqual(target.read_text(), old.replace('arch/arm64/configs/vendor/sdm660-perf-full_defconfig', '$(KCONFIG_CONFIG)'))

    def test_checks_embedded_config_and_sidecar_identity(self):
        module = self.load()
        config = ''.join(f'CONFIG_{s}=y\n' for s in module.REQUIRED)
        raw = b'ImageIKCFG_ST' + gzip.compress(config.encode()) + b'IKCFG_ED'
        self.assertEqual(module.verify(gzip.compress(raw) + b'DTB', config), config)
        self.assertEqual(module.verify(raw), config)
        with self.assertRaisesRegex(ValueError, 'differ'):
            module.verify(raw, config + '# different\n')
        with self.assertRaises(ValueError):
            module.verify(b'no IKCONFIG')
        with self.assertRaises(ValueError):
            module.verify(raw[:-1])
        with self.assertRaises(ValueError):
            module.verify(raw + raw)


if __name__ == '__main__':
    unittest.main()
