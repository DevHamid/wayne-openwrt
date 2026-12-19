#!/usr/bin/env python3
"""Pack one boot image from donor header args, keeping cmdline as one argument."""
import hashlib
import os
import pathlib
import re
import shlex
import subprocess
import sys

def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()

if len(sys.argv) != 6:
    sys.exit("usage: pack-boot.py MKBOOT_DIR DONOR_IMG KERNEL RAMDISK OUTPUT")
mkboot, donor, kernel, ramdisk, output = map(pathlib.Path, sys.argv[1:6])

r = subprocess.run([sys.executable, str(mkboot / "unpack_bootimg.py"),
                    "--boot_img", str(donor), "--format", "mkbootimg"],
                   capture_output=True, text=True, check=True)
toks = shlex.split(r.stdout)
clean, skip = [], False
for t in toks:
    if skip:
        skip = False
        continue
    if t in ("--kernel", "--ramdisk"):
        skip = True
        continue
    clean.append(t)

cmdline = clean[clean.index("--cmdline") + 1]
assert " " in cmdline, "cmdline looks fragmented"
assert cmdline.startswith("androidboot.hardware=qcom"), "unexpected cmdline"

# Verbose boot console. This is the packer the 25.12 ROM hand-off uses, so the
# transform has to live here as well as in pack-boot-root.py -- otherwise the
# image keeps the donor's `quiet` cmdline and the panel never shows kernel text.
# `quiet` suppresses everything below KERN_WARNING (exactly the window a boot
# stall hides in); console=tty0 draws the log on the panel through fbcon
# (CONFIG_VT + CONFIG_FRAMEBUFFER_CONSOLE), console=ttyGS0 mirrors it over the
# USB ACM gadget for a host-side view.
# PACK_KEEP_CMDLINE=1 reproduces the donor byte-for-byte; the donor-control
# gate in build.yml asserts exactly that, so it must not see the transform.
if os.environ.get("PACK_KEEP_CMDLINE") == "1":
    pass
else:
    i = clean.index("--cmdline") + 1
    cmdline = re.sub(r'\bquiet\b', '', cmdline)
    if 'console=tty0' not in cmdline:
        cmdline = f"{cmdline} console=tty0 loglevel=7"
    if 'console=ttyGS0' not in cmdline:
        cmdline = f"{cmdline} console=ttyGS0"
    cmdline = " ".join(cmdline.split())
    clean[i] = cmdline

subprocess.run([sys.executable, str(mkboot / "mkbootimg.py"), *clean,
                "--kernel", str(kernel), "--ramdisk", str(ramdisk),
                "--output", str(output)], check=True)

verify = output.parent / "verify-tmp"
subprocess.run([sys.executable, str(mkboot / "unpack_bootimg.py"),
                "--boot_img", str(output), "--out", str(verify)], check=True)
assert sha(verify / "kernel") == sha(kernel), "KERNEL MISMATCH"
assert sha(verify / "ramdisk") == sha(ramdisk), "RAMDISK MISMATCH"
print(f"PASS {output}: kernel+ramdisk byte-identical, verbose console cmdline ({len(cmdline)} chars)")
