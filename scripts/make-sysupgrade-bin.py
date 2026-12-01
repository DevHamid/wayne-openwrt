#!/usr/bin/env python3
"""Generate a custom WAYNEUP1 bundle (NOT native OpenWrt sysupgrade).

Combines boot.img + rootfs.tar.gz into wayne-sysupgrade.bin with a magic
header. The device-side wrapper (/usr/lib/wayne/wayne-sysupgrade) parses the
header, extracts each part, and calls wayne-ota to flash them.

Format:
  Offset  0: Magic "WAYNEUP1" (8 bytes)
  Offset  8: Version (4 bytes LE, currently 1)
  Offset 12: Boot image size (4 bytes LE)
  Offset 16: Rootfs image size (4 bytes LE)
  Offset 20: Reserved (4 bytes, zero)
  Offset 24: Boot image SHA256 (64 bytes hex)
  Offset 88: Rootfs image SHA256 (64 bytes hex)
  Offset 152: Boot image data (N bytes)
  Offset 152+N: Rootfs image data (M bytes)
"""
import hashlib
import struct
import sys

MAGIC = b"WAYNEUP1"
VERSION = 1
HEADER_SIZE = 152


def make_sysupgrade_bin(boot_path: str, rootfs_path: str, out_path: str) -> None:
    with open(boot_path, "rb") as f:
        boot_data = f.read()
    with open(rootfs_path, "rb") as f:
        rootfs_data = f.read()

    boot_sha = hashlib.sha256(boot_data).hexdigest().encode("ascii")
    rootfs_sha = hashlib.sha256(rootfs_data).hexdigest().encode("ascii")

    header = struct.pack(
        "<8sIIII64s64s",
        MAGIC,
        VERSION,
        len(boot_data),
        len(rootfs_data),
        0,  # reserved
        boot_sha,
        rootfs_sha,
    )
    assert len(header) == HEADER_SIZE, f"header size {len(header)} != {HEADER_SIZE}"

    with open(out_path, "wb") as f:
        f.write(header)
        f.write(boot_data)
        f.write(rootfs_data)

    total = HEADER_SIZE + len(boot_data) + len(rootfs_data)
    print(f"wayne-sysupgrade.bin: {total} bytes "
          f"(boot={len(boot_data)}, rootfs={len(rootfs_data)})")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(f"usage: {sys.argv[0]} <boot.img> <rootfs.tar.gz> <out.bin>", file=sys.stderr)
        sys.exit(1)
    make_sysupgrade_bin(sys.argv[1], sys.argv[2], sys.argv[3])
