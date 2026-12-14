#!/usr/bin/env python3
"""Compile/exercise the candidate userspace lifecycle patch; never build a kernel."""
import os
import pathlib
import shutil
import subprocess
import tempfile

repo = pathlib.Path(__file__).resolve().parents[1]
work = pathlib.Path(tempfile.mkdtemp(prefix="diagd-lifecycle-host-"))
(work / "tools").mkdir()
shutil.copy2(repo / "tools/wayne-diagd.c", work / "tools/wayne-diagd.c")
subprocess.run(["git", "init", "-q", str(work)], check=True)
apply = subprocess.run(["git", "-C", str(work), "apply", str(repo / "patches/diagd-session-lifecycle.patch")],
                       capture_output=True, text=True)
if apply.returncode != 0:
    # The candidate landed in the source (1c39aab); the patch file stays as the
    # provenance record, so a failure here means "already applied", not a
    # defect. Require the merged invariant to be present before exercising it.
    merged = (work / "tools/wayne-diagd.c").read_text()
    marker = "An unsuccessful ownership claim is not a working modem drain"
    if marker not in merged:
        raise SystemExit("diagd lifecycle patch neither applies nor is merged:\n" + apply.stderr)
shim = work / "shim.c"
shim.write_text(r'''
#define _GNU_SOURCE
#include <errno.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static int claimed, reads;
int open(const char *path, int flags, ...) {
    (void)flags;
    if (strcmp(path,"/dev/diag")) { errno=ENOENT; return -1; }
    return 4242;
}
int close(int fd) { (void)fd; fputs("SHIM close\n",stderr); return 0; }
int ioctl(int fd, unsigned long req, ...) {
    if (fd!=4242) _exit(90);
    va_list ap; va_start(ap,req); void *arg=va_arg(ap,void *); va_end(ap);
    if (req==32) { *(uint16_t *)arg=0; return 0; }
    if (req!=7 || claimed) _exit(91);
    claimed=1;
    uint32_t *p=arg;
    if (p[0]!=2 || p[1]!=2 || p[2]!=0 || p[4]!=0xffffffffU || p[5]!=1) _exit(92);
    fputs("SHIM claim=1 ABI=24 mode=2 usermask=2 device=1\n",stderr);
    if (!strcmp(getenv("CASE"),"claim-fail")) { errno=EINVAL; return -1; }
    return 0;
}
ssize_t read(int fd, void *buf, size_t count) {
    (void)fd;
    if (!claimed || !strcmp(getenv("CASE"),"claim-fail")) _exit(93);
    if (!strcmp(getenv("CASE"),"read-einval")) { errno=EINVAL; return -1; }
    if (reads++) { fputs("SHIM payload-drain exercised\n",stderr); _exit(0); }
    if (count<200) _exit(94);
    memset(buf,0,200); *(uint32_t *)buf=32;
    return 200;
}
''')
binary = work / "diagd"
subprocess.run(["cc", "-std=c11", "-D_GNU_SOURCE", "-O2", "-Wall", "-Wextra", "-Werror", str(work / "tools/wayne-diagd.c"), "-o", str(binary)], check=True)
subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", str(shim), "-o", str(work / "shim.so")], check=True)
for case, code in [("normal", 0), ("claim-fail", 1), ("read-einval", 1)]:
    run = subprocess.run([str(binary), "-v"], env={**os.environ, "LD_PRELOAD": str(work / "shim.so"), "CASE": case}, text=True, capture_output=True, timeout=5)
    assert run.returncode == code, (case, run.returncode, run.stderr)
    assert run.stderr.count("SHIM claim=1") == 1, run.stderr
    if case == "normal":
        assert "payload-drain exercised" in run.stderr
    else:
        assert "SHIM close" in run.stderr
    print(f"PASS: {case} exit={code}; one claim, correct ABI, no LSM_DEINIT/COMMAND_REG")
print("LIMIT: mocked device calls; no claim of modem stability or LTE packets")
