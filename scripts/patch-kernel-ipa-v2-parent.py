#!/usr/bin/env python3
"""Apply the minimal IPA-v2 rmnet netdev parent fix in a CI clone.

The kernel is not vendored in this repository.  CI calls this after cloning
LKGeek_sdm660, so the source anchor is checked against the exact tree before
any write.  This patch only establishes the netdev's platform parent; it does
not select or invent modem endpoint IDs.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path


REL = Path("drivers/platform/msm/ipa/ipa_v2/rmnet_ipa.c")
ANCHOR = "\tret = register_netdev(dev);\n"
PARENT = "\tSET_NETDEV_DEV(dev, &pdev->dev);\n"


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} KERNEL_SOURCE", file=sys.stderr)
        return 2

    root = Path(sys.argv[1])
    defconfig = root / "arch/arm64/configs/vendor/wayne-oss-perf_defconfig"
    source_path = root / REL
    if not defconfig.is_file() or not source_path.is_file():
        raise SystemExit("IPA-v2 parent patch: expected Wayne kernel files are missing")

    config = defconfig.read_text()
    if not re.search(r"^CONFIG_IPA=y$", config, re.MULTILINE):
        raise SystemExit("IPA-v2 parent patch: CONFIG_IPA=y is not selected")
    if not re.search(r"^CONFIG_RMNET_IPA=y$", config, re.MULTILINE):
        raise SystemExit("IPA-v2 parent patch: CONFIG_RMNET_IPA=y is not selected")

    text = source_path.read_text()
    parent_count = text.count(PARENT)
    anchor_count = text.count(ANCHOR)

    if parent_count == 1 and anchor_count == 1:
        if text.index(PARENT) < text.index(ANCHOR):
            print("IPA-v2 parent patch: already present")
            return 0
        raise SystemExit("IPA-v2 parent patch: existing SET_NETDEV_DEV is misplaced")

    if parent_count != 0:
        raise SystemExit("IPA-v2 parent patch: unexpected existing SET_NETDEV_DEV count")
    if anchor_count != 1:
        raise SystemExit("IPA-v2 parent patch: register_netdev anchor drifted")

    updated = text.replace(ANCHOR, PARENT + ANCHOR, 1)
    source_path.write_text(updated)
    print(f"IPA-v2 parent patch: inserted in {REL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
