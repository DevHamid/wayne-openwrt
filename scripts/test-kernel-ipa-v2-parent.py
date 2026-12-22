#!/usr/bin/env python3
"""Offline regression fixture for the IPA-v2 rmnet parent patch."""
from __future__ import annotations

import re
import sys
from pathlib import Path


V2 = Path("drivers/platform/msm/ipa/ipa_v2/rmnet_ipa.c")
MAKEFILE = Path("drivers/platform/msm/ipa/Makefile")
DT = Path("arch/arm64/boot/dts/vendor/qcom/sdm660.dtsi")
PARENT = "SET_NETDEV_DEV(dev, &pdev->dev);"


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} KERNEL_SOURCE", file=sys.stderr)
        return 2

    root = Path(sys.argv[1])
    defconfig = (root / "arch/arm64/configs/vendor/wayne-oss-perf_defconfig").read_text()
    source = (root / V2).read_text()
    makefile = (root / MAKEFILE).read_text()
    dts = (root / DT).read_text()

    assert re.search(r"^CONFIG_IPA=y$", defconfig, re.MULTILINE)
    assert re.search(r"^CONFIG_RMNET_IPA=y$", defconfig, re.MULTILINE)
    assert not re.search(r"^CONFIG_IPA3=[ym]$", defconfig, re.MULTILINE)
    assert "obj-$(CONFIG_IPA) += ipa_v2/" in makefile
    assert "obj-$(CONFIG_IPA3) += ipa_v3/" in makefile
    assert "compatible = \"qcom,ipa\";" in dts
    assert "compatible = \"qcom,rmnet-ipa\";" in dts

    probe_start = source.index("static int ipa_wwan_probe(")
    remove_start = source.index("static int ipa_wwan_remove(", probe_start)
    probe = source[probe_start:remove_start]
    assert probe.count("alloc_netdev(") == 1
    assert probe.count(PARENT) == 1
    assert probe.count("ret = register_netdev(dev);") == 1
    assert probe.index(PARENT) < probe.index("ret = register_netdev(dev);")
    assert '.name = "rmnet_ipa"' in source

    print("IPA-v2 parent fixture: PASS")
    print("IPA-v2 probe owns alloc/register and is parented before registration")
    print("No endpoint IDs are selected or hardcoded by this fixture")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
