#!/usr/bin/env python3
"""Verify a wayne flashable ROM zip BEFORE it goes near the phone.

Two installs in a row were wrong for the same reason: the artifact looked right
and was not. `wayne-openwrt-rom.zip` exists in two workflows and only one of
them is the product, and the kernel branch is a separate input that can silently
be the hang-prone one. This reads the facts out of the zip itself.

Usage:
    check-rom-provenance.py ROM.zip [--expect-rootfs 25.12.1] [--expect-kernel-ref wayne/bar-base]

Exit 0 only when every requested expectation matches (and the structural
checks pass). Facts always print, so it doubles as a summary.
"""
import argparse
import hashlib
import io
import json
import sys
import tarfile
import zipfile


def read_rom(path):
    with open(path, "rb") as f:
        blob = f.read()
    out = {"zip": path, "zip_sha256": hashlib.sha256(blob).hexdigest(), "zip_bytes": len(blob)}
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = set(z.namelist())
        for need in ("boot/boot.img", "system/rootfs.tar.gz"):
            if need not in names:
                raise SystemExit(f"FAIL: {path} is not a wayne ROM zip (missing {need})")
        boot = z.read("boot/boot.img")
        out["boot_sha256"] = hashlib.sha256(boot).hexdigest()
        out["boot_bytes"] = len(boot)
        rootfs = z.read("system/rootfs.tar.gz")
    out["rootfs_sha256"] = hashlib.sha256(rootfs).hexdigest()
    out["rootfs_bytes"] = len(rootfs)

    build = None
    release = None
    with tarfile.open(fileobj=io.BytesIO(rootfs), mode="r:gz") as t:
        for m in t.getmembers():
            n = m.name.lstrip("./")
            if n not in ("etc/wayne-build.json", "etc/openwrt_release") or not m.isfile():
                continue
            fh = t.extractfile(m)
            if fh is None:
                continue
            if n == "etc/wayne-build.json":
                build = json.loads(fh.read().decode("utf-8", "replace"))
            else:
                release = fh.read().decode("utf-8", "replace")
    if build is None:
        raise SystemExit(f"FAIL: {path} rootfs has no etc/wayne-build.json")
    out["wayne_build"] = build
    out["openwrt_release"] = release

    ks = build.get("kernel_source", "") or ""
    ref = ""
    for line in ks.splitlines():
        if line.startswith("ref="):
            ref = line[4:].strip()
            break
    out["kernel_ref"] = ref
    out["kernel_sha256"] = build.get("kernel_sha256", "")
    out["source_run"] = build.get("source_run", "")
    out["rootfs"] = build.get("rootfs", "")

    # The donor image that was installed by mistake: 21.02.7 armvirt, no mmcli.
    rel = release or ""
    out["immortalwrt_release"] = ""
    for line in rel.splitlines():
        if line.startswith("DISTRIB_RELEASE="):
            out["immortalwrt_release"] = line.split("=", 1)[1].strip().strip("'")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rom")
    ap.add_argument("--expect-rootfs", default="")
    ap.add_argument("--expect-kernel-ref", default="")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    info = read_rom(a.rom)
    if a.json:
        print(json.dumps(info, indent=2))
    else:
        print(f"zip            {info['zip']}")
        print(f"  size {info['zip_bytes']}  sha256 {info['zip_sha256']}")
        print(f"boot.img  size {info['boot_bytes']}  sha256 {info['boot_sha256']}")
        print(f"rootfs    size {info['rootfs_bytes']}  sha256 {info['rootfs_sha256']}")
        print(f"openwrt_release {info['immortalwrt_release'] or '(missing)'}")
        print(f"wayne-build.json rootfs={info['rootfs']} source_run={info['source_run']}")
        print(f"kernel_ref      {info['kernel_ref'] or '(missing)'}")
        print(f"kernel_sha256   {info['kernel_sha256']}")

    bad = []
    if info["immortalwrt_release"] in ("", "21.02.7"):
        bad.append(f"immortalwrt_release={info['immortalwrt_release']!r} (not a product lane)")
    if not info["kernel_ref"]:
        bad.append("kernel_ref missing from wayne-build.json")
    if a.expect_rootfs and info["rootfs"] != a.expect_rootfs:
        bad.append(f"rootfs {info['rootfs']} != expected {a.expect_rootfs}")
    if a.expect_kernel_ref and info["kernel_ref"] != a.expect_kernel_ref:
        bad.append(f"kernel_ref {info['kernel_ref']} != expected {a.expect_kernel_ref}")

    if bad:
        for b in bad:
            print("FAIL:", b, file=sys.stderr)
        return 1
    print("OK: provenance matches expectations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
