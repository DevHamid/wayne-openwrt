#!/usr/bin/env python3
"""Execute extracted vendor DIAG ownership code in a host-only harness.

This is NOT a kernel build and does not emulate transport, concurrency or LTE.
Allocations/mux/file removal are stubs; session_check, peripheral_switch,
get_pid, LSM_DEINIT and the DEINIT read branch come from the supplied source.
"""
import argparse
import pathlib
import subprocess
import tempfile


def extract(source, signature):
    start = source.index(signature)
    opening = source.index("{", start)
    depth = 1
    end = opening + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end]


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("kernel", type=pathlib.Path)
parser.add_argument("--idempotent-patch", action="store_true")
args = parser.parse_args()
source = (args.kernel / "drivers/char/diag/diagchar_core.c").read_text()
functions = "\n".join(extract(source, signature) for signature in [
    "struct diag_md_session_t *diag_md_session_get_pid(int pid)\n{",
    "static int diag_md_peripheral_switch(",
    "static int diag_md_session_check(",
    "static int diag_ioctl_lsm_deinit(void)\n{",
])
needle = """\t\tif (session_info && driver->md_session_mode[proc] !=
\t\t\t\t\t\t\tDIAG_MD_NONE) {
"""
addition = """\t\t\t/* Same-owner retries must not remove their own route. */
\t\t\tif ((session_info->peripheral_mask[proc] &
\t\t\t     param->peripheral_mask) == param->peripheral_mask) {
\t\t\t\t*change_mode = 1;
\t\t\t\tmutex_unlock(&driver->md_session_lock);
\t\t\t\treturn 0;
\t\t\t}
"""
if args.idempotent_patch:
    if functions.count(needle) != 1:
        raise SystemExit("Expected exactly one vendor same-owner branch")
    functions = functions.replace(needle, needle + addition, 1)
read_deinit = extract(source, "\tif (driver->data_ready[index] & DEINIT_TYPE) {")
preamble = r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define NUM_DIAG_MD_DEV 1
#define NUM_MD_SESSIONS 8
#define DIAG_MD_NONE 0
#define DIAG_MD_PERIPHERAL 1
#define DIAG_USB_MODE 0
#define DIAG_MEMORY_DEVICE_MODE 1
#define DIAG_MULTI_MODE 3
#define DEINIT_TYPE 16
#define MD_PERIPHERAL_MASK(i) (1U << (i))
#define DIAG_DEBUG_USERSPACE 1
#define DIAG_LOG(...) ((void)0)
#define mutex_lock(x) ((void)(x))
#define mutex_unlock(x) ((void)(x))
#define atomic_inc(x) (++*(x))
#define atomic_dec(x) (--*(x))
#define wake_up_interruptible(x) ((void)(x))
#define COPY_USER_SPACE_OR_ERR(buf,data,length) do { (void)(buf); (void)(data); ret += (length); } while (0)
struct diag_md_session_t { int pid; int peripheral_mask[1]; };
struct diag_logging_mode_param_t { unsigned int peripheral_mask; };
struct state {
    int md_session_lock, diagchar_mutex, hdlc_disable_mutex, wait_q;
    unsigned int md_session_mask[1]; int md_session_mode[1];
    unsigned int logging_mask[1]; int p_hdlc_disabled[8];
    struct diag_md_session_t *md_session_map[1][8];
    int num_clients; struct { int pid; } client_map[1];
    int data_ready[1], data_ready_notif[1];
};
static struct state state;
static struct state *driver = &state;
static struct { int tgid; } task;
#define current (&task)
static struct diag_md_session_t allocation[16];
static int allocated;
static struct diag_md_session_t *diag_md_session_get_pid(int pid);
static int diag_md_session_create(int mode, int mask, int proc) {
    (void)mode;
    struct diag_md_session_t *s = diag_md_session_get_pid(current->tgid);
    if (!s) { assert(allocated < 16); s = &allocation[allocated++]; s->pid = current->tgid; }
    for (int i=0;i<8;i++) if (mask & (1U<<i)) {
        if (driver->md_session_map[proc][i]) return -EEXIST;
        driver->md_session_map[proc][i]=s;
    }
    s->peripheral_mask[proc] |= mask;
    driver->md_session_mask[proc] |= mask;
    driver->md_session_mode[proc]=DIAG_MD_PERIPHERAL;
    return 0;
}
static void diag_md_session_close(int pid) {
    for (int i=0;i<8;i++) {
        struct diag_md_session_t *s=driver->md_session_map[0][i];
        if (s && s->pid==pid) { driver->md_session_map[0][i]=NULL; driver->md_session_mask[0]&=~(1U<<i); }
    }
    if (!driver->md_session_mask[0]) driver->md_session_mode[0]=DIAG_MD_NONE;
}
static int diag_remove_client_entry(void *file) {
    (void)file;
    diag_md_session_close(current->tgid);
    driver->client_map[0].pid=0;
    return 0;
}
'''
read_wrapper = r'''
static int read_pending_deinit(void) {
    int index=0, ret=0, data_type=0;
    void *file=(void *)1;
    char *buf=NULL;
''' + read_deinit + r'''
    return 0;
exit:
    return -EFAULT;
}
static void reset(void) {
    memset(&state,0,sizeof(state)); memset(allocation,0,sizeof(allocation));
    allocated=0; current->tgid=101;
    state.num_clients=1; state.client_map[0].pid=101;
}
static int claim(unsigned int mask) {
    struct diag_logging_mode_param_t p={.peripheral_mask=mask}; uint8_t change=0;
    return diag_md_session_check(0,DIAG_USB_MODE,DIAG_MEMORY_DEVICE_MODE,&p,&change);
}
int main(void) {
    reset(); assert(claim(1)==0);
    assert(state.md_session_map[0][0]->pid==101);
    puts("PASS: fresh claim installs caller in AP RAM map");
    current->tgid=202; assert(claim(1)==-EINVAL);
    assert(state.md_session_map[0][0]->pid==101);
    puts("PASS: foreign caller rejected; original owner preserved");
    current->tgid=101; assert(claim(1)==0);
#ifdef PATCHED
    assert(state.md_session_map[0][0] && state.md_session_map[0][0]->pid==101);
    assert(state.md_session_mask[0]==1);
    puts("PASS: candidate patch preserves same-owner retry");
    reset(); assert(claim(3)==0); assert(claim(1)==0);
    assert(state.md_session_mask[0]==3);
    puts("PASS: candidate patch preserves owned-subset retry");
#else
    assert(state.md_session_map[0][0]==NULL && state.md_session_mask[0]==0);
    puts("REPRODUCED: vendor same-owner retry returns success but unmaps modem");
#endif
    reset(); assert(claim(1)==0);
    assert(diag_ioctl_lsm_deinit()==1);
    assert(state.client_map[0].pid==101 && (state.data_ready[0]&DEINIT_TYPE));
    assert(read_pending_deinit()==4);
    assert(state.client_map[0].pid==0 && state.md_session_map[0][0]==NULL);
    puts("REPRODUCED: LSM_DEINIT queues DEINIT; read removes the current client");
    assert(claim(1)==0);
    assert(state.md_session_map[0][0]->pid==101 && state.client_map[0].pid==0);
    puts("REPRODUCED: ioctl can recreate an MD owner after client removal (ghost)");
    reset(); assert(state.md_session_mask[0]==0);
    puts("PASS: modeled new driver lifetime has no surviving owner");
    return 0;
}
'''
# Source invariants, not substitute runtime tests.
init = extract(source, "static void diag_md_session_init(void)\n{")
assert "driver->md_session_mask[proc] = 0;" in init
assert "driver->md_session_map[proc][i] = NULL;" in init
assert "diag_remove_client_entry(file);" in read_deinit
work = pathlib.Path(tempfile.mkdtemp(prefix="diag-session-host-"))
harness = work / "harness.c"
harness.write_text(preamble + functions + read_wrapper)
command = ["cc", "-std=c11", "-Wall", "-Wextra", "-Wno-sign-compare", "-o", str(work / "harness"), str(harness)]
if args.idempotent_patch:
    command.insert(1, "-DPATCHED")
subprocess.run(command, check=True)
subprocess.run([str(work / "harness")], check=True)
print("SOURCE:", args.kernel)
print("LIMIT: extracted-code sequential harness; not a kernel/concurrency/modem test")
