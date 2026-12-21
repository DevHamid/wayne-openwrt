#!/usr/bin/env python3
"""Regression test for check-rom-provenance.py.

Builds synthetic ROM zips (a real zip with a real tar.gz inside) and asserts:
  - a 25.12.1 image on the expected kernel branch passes
  - the same image on a different kernel branch fails (wrong-kernel gate)
  - a 21.02.7 donor image fails regardless of the kernel ref
  - a zip without etc/wayne-build.json is rejected
"""
import io
import json
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "scripts" / "check-rom-provenance.py"


def make_rom(path, release, build_json):
    tar_buf = io.BytesIO()
    with tarfile.open(fileobj=tar_buf, mode="w:gz") as t:
        def add(name, data):
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
        add("./etc/openwrt_release", f"DISTRIB_RELEASE='{release}'\n".encode())
        if build_json is not None:
            add("./etc/wayne-build.json", json.dumps(build_json).encode())
        add("./sbin/init", b"\x7fELF")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("boot/boot.img", b"ANDROID!" + b"\0" * 64)
        z.writestr("system/rootfs.tar.gz", tar_buf.getvalue())


def run(*args):
    p = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True, text=True)
    return p.returncode, p.stderr


def main():
    failures = 0
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        good = {"rootfs": "25.12.1", "source_run": "123", "kernel_source": "ref=wayne/bar-base\nabc\n", "kernel_sha256": "x"}
        wrong = dict(good, kernel_source="ref=feat/le9uo-switch-zstd\nabc\n")
        donor = dict(good)

        make_rom(d / "good.zip", "25.12.1", good)
        make_rom(d / "wrong.zip", "25.12.1", wrong)
        make_rom(d / "donor.zip", "21.02.7", donor)
        make_rom(d / "nobuild.zip", "25.12.1", None)

        rc, err = run(str(d / "good.zip"), "--expect-rootfs", "25.12.1", "--expect-kernel-ref", "wayne/bar-base")
        if rc != 0:
            print("FAIL: good image rejected:", err); failures += 1
        else:
            print("PASS: expected-rootfs + expected-kernel-ref passes")

        rc, err = run(str(d / "wrong.zip"), "--expect-rootfs", "25.12.1", "--expect-kernel-ref", "wayne/bar-base")
        if rc == 0 or "kernel_ref" not in err:
            print("FAIL: wrong kernel ref accepted:", err); failures += 1
        else:
            print("PASS: wrong kernel ref is rejected")

        rc, err = run(str(d / "donor.zip"), "--expect-kernel-ref", "wayne/bar-base")
        if rc == 0 or "immortalwrt_release" not in err:
            print("FAIL: 21.02.7 donor accepted:", err); failures += 1
        else:
            print("PASS: 21.02.7 donor is rejected")

        rc, err = run(str(d / "nobuild.zip"))
        if rc == 0:
            print("FAIL: zip without wayne-build.json accepted"); failures += 1
        else:
            print("PASS: zip without wayne-build.json is rejected")

    print("---")
    if failures:
        print(f"{failures} check(s) failed")
        return 1
    print("all rom provenance checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
