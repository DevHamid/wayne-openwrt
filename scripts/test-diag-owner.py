#!/usr/bin/env python3
"""Host-only tests of the read-only DIAG owner probe using an ioctl shim."""
import os
import pathlib
import subprocess
import tempfile

repo = pathlib.Path(__file__).resolve().parents[1]
work = pathlib.Path(tempfile.mkdtemp(prefix="diag-owner-host-"))
shim = work / "shim.c"
shim.write_text(r'''
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
struct query { uint32_t mask, pd; int32_t pid, dev; };
int open(const char *path, int flags, ...) {
    (void)flags;
    if (strcmp(path,"/dev/diag")) { errno=ENOENT; return -1; }
    return 4242;
}
int close(int fd) { (void)fd; return 0; }
int ioctl(int fd, unsigned long req, ...) {
    if (fd!=4242) _exit(90);
    va_list ap; va_start(ap,req); void *arg=va_arg(ap,void *); va_end(ap);
    if (req==40) { uint32_t *p=arg; p[0]=255; p[1]=7; p[2]=1; return 0; }
    if (req!=41) _exit(91); /* No mode-changing ioctl is allowed. */
    struct query *q=arg;
    if (q->dev!=1 || q->pd || q->mask==255) _exit(92);
    unsigned int owner_mask=(unsigned int)strtoul(getenv("OWNER_MASK"),NULL,0);
    q->pid=(q->mask & owner_mask) ? ((q->mask==owner_mask) ? 777 : -EINVAL) : 0;
    return 0;
}
''')
probe = work / "owner"
subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", str(repo / "tools/wayne-diag-owner.c"), "-o", str(probe)], check=True)
subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC", str(shim), "-o", str(work / "shim.so")], check=True)
help_run = subprocess.run([str(probe), "--help"], capture_output=True, text=True, check=True)
assert "Query only" in help_run.stdout
print("PASS: --help requires no DIAG device")
for mask, expected_code, expected in [
    ("0", 0, "no modem map entry observed"),
    ("0x2", 0, "owner_pid=777"),
    ("0x3", 0, "MATCH user_mask=0x3 owner_pid=777"),
    ("0xff", 2, "RESULT: unresolved"),
]:
    run = subprocess.run([str(probe)], env={**os.environ, "LD_PRELOAD": str(work / "shim.so"), "OWNER_MASK": mask}, text=True, capture_output=True)
    assert run.returncode == expected_code, (mask, run.returncode, run.stdout, run.stderr)
    assert expected in run.stdout, (mask, run.stdout)
    print(f"PASS: owner_mask={mask} exit={run.returncode}; only query ioctls; unsafe ALL shortcut excluded")
print("LIMIT: userspace ioctl-shim test, not on-device ownership evidence")
