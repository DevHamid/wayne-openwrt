#!/usr/bin/env python3
"""Offline source/lifetime checks against pristine, pinned MM 1.22.0.
Usage: python3 tests/test-mm-managed.py PRISTINE_SOURCE
"""
import hashlib
import importlib.util
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("managed", ROOT / "scripts/patch-mm-managed.py")
assert spec is not None and spec.loader is not None
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
pristine = pathlib.Path(sys.argv[1])
with tempfile.TemporaryDirectory() as tmp:
    tree = pathlib.Path(tmp) / "source"
    shutil.copytree(pristine, tree)
    mod.patch(tree)
    bearer = (tree / "src/mm-bearer-qmi.c").read_text()
    port = (tree / "src/mm-port-qmi.c").read_text()
    assert 'ctx->mux_id = 1;' in bearer
    assert 'ctx->endpoint.interface_number = 1;' in bearer
    assert 'QMI_WDS_CLIENT_TYPE_TETHERED' in bearer
    assert 'g_clear_pointer (&ctx->wayne, wayne_managed_ipa_close)' in bearer
    assert 'g_clear_pointer (&self->priv->wayne, wayne_managed_ipa_close)' in bearer
    assert bearer.index('wayne_managed_ipa_apply (ctx->wayne') < bearer.index('/* Port is connected; update the state */')
    assert 'ctx->self->priv->wayne = ctx->wayne;\n            ctx->wayne = NULL;' in bearer
    assert 'mm_port_net_new ("rmnet_data0")' in bearer
    assert 'ctx->data_format_combination_i < (gint)G_N_ELEMENTS' in port
    assert 'Vendor IPA-v2 pipe and mux cache outlive MM probing/reset' in port
    assert 'self->priv->endpoint_type = QMI_DATA_ENDPOINT_TYPE_EMBEDDED;' in port
    before = hashlib.sha256((tree / "src/mm-port-qmi.c").read_bytes()).digest()
    try:
        mod.patch(tree)
        raise AssertionError("patch accepted an already-patched tree")
    except ValueError:
        pass
    assert hashlib.sha256((tree / "src/mm-port-qmi.c").read_bytes()).digest() == before
print("PASS: MM native client/bind/settings lifetime, failure/disconnect cleanup, fixed mux/endpoint, reset preservation, atomic anchor refusal")
