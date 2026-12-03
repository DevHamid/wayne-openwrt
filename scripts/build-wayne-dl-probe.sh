#!/bin/sh
# Userspace only: copy exactly four exported vendor UAPI headers. No make,
# kernel configuration, generated kernel headers, or local kernel compilation.
set -eu
: "${KERNEL_SOURCE:?set to the pinned kernel checkout}"
: "${CC:?set to a native or aarch64 userspace compiler}"
OUT=${OUT:-${TMPDIR:?set OUT or TMPDIR}/wayne-dl-userspace-build}
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
mkdir -p "$OUT/include/linux"
for h in msm_ipa.h ipa_qmi_service_v01.h rmnet_ipa_fd_ioctl.h msm_rmnet.h; do
    cp "$KERNEL_SOURCE/include/uapi/linux/$h" "$OUT/include/linux/$h"
done
"$CC" -std=gnu11 -O2 -Wall -Wextra -Werror -static -I"$OUT/include" \
    "$ROOT/tools/wayne-wds-dl-probe.c" "$ROOT/tools/wayne-wan-dl.c" \
    -o "$OUT/wayne-wds-dl-probe"
"$CC" -std=gnu11 -O2 -Wall -Wextra -Werror -static -I"$OUT/include/linux" \
    "$ROOT/tools/wayne-rmnet-mux1.c" -o "$OUT/wayne-rmnet-mux1"
cp "$ROOT/tools/NOTICE.ipacm" "$OUT/NOTICE.ipacm"
sha256sum "$OUT"/include/linux/*.h "$OUT/wayne-wds-dl-probe" "$OUT/wayne-rmnet-mux1"
