/* SPDX-License-Identifier: MIT
 * Query AP-kernel DIAG MD ownership without SWITCH_LOGGING, LSM_DEINIT,
 * COMMAND_REG, read(), write(), modem boot, or NV/EFS operations.
 * Build with an existing target userspace compiler; this is not a kernel build.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define DIAG_IOCTL_QUERY_CON_ALL 40
#define DIAG_IOCTL_QUERY_MD_PID 41
#define DIAG_CON_MPSS 0x2u

struct diag_query_pid_t {
    uint32_t peripheral_mask;
    uint32_t pd_mask;
    int32_t pid;
    int32_t device_mask;
};
struct diag_con_all_param_t {
    uint32_t diag_con_all;
    uint32_t num_peripherals;
    uint32_t upd_map_supported;
};
_Static_assert(sizeof(struct diag_query_pid_t) == 16, "DIAG query ABI");
_Static_assert(sizeof(struct diag_con_all_param_t) == 12, "DIAG con ABI");

static int query(int fd, uint32_t mask, int *owner)
{
    struct diag_query_pid_t q = {
        .peripheral_mask = mask, .pd_mask = 0, .pid = 0,
        .device_mask = 1,
    };
    int rc = ioctl(fd, DIAG_IOCTL_QUERY_MD_PID, &q);
    if (rc < 0)
        return -errno;
    *owner = q.pid;
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 2 && !strcmp(argv[1], "--help")) {
        puts("usage: wayne-diag-owner [--help]\n"
             "Query only: run once before DIAGD and again during the failing claim.\n"
             "A negative owner_pid is a payload result, not ioctl errno.\n"
             "No ownership or logging-mode changes are requested.");
        return 0;
    }
    if (argc != 1) {
        fprintf(stderr, "usage: %s [--help]\n", argv[0]);
        return 2;
    }
    int fd = open("/dev/diag", O_RDWR | O_CLOEXEC);
    if (fd < 0) {
        fprintf(stderr, "open /dev/diag: %s\n", strerror(errno));
        return 2;
    }
    struct diag_con_all_param_t con = {0};
    if (ioctl(fd, DIAG_IOCTL_QUERY_CON_ALL, &con) < 0) {
        fprintf(stderr, "QUERY_CON_ALL: %s; ABI unsupported, no mode changes attempted\n", strerror(errno));
        close(fd);
        return 2;
    }
    uint32_t all = con.diag_con_all;
    if (!(all & DIAG_CON_MPSS) || __builtin_popcount(all) > 8) {
        fprintf(stderr, "unexpected root-peripheral mask 0x%x; refusing unbounded enumeration\n", all);
        close(fd);
        return 2;
    }
    int owner = 0;
    int rc = query(fd, DIAG_CON_MPSS, &owner);
    printf("probe_pid=%ld root_mask=0x%x num_peripherals=%u modem_query_rc=%d owner_pid=%d\n",
           (long)getpid(), all, con.num_peripherals, rc, owner);
    if (rc < 0) {
        fprintf(stderr, "QUERY_MD_PID syscall: %s\n", strerror(-rc));
        close(fd);
        return 2;
    }
    if (owner >= 0) {
        puts(owner ? "RESULT: modem-only session owner identified; inspect /proc/OWNER/status and fd"
                   : "RESULT: no modem map entry observed at this instant (not proof of a zero md_session_mask)");
        close(fd);
        return 0;
    }
    /* Vendor query requires equality with the owner's ENTIRE internal mask.
     * A modem query yields payload pid=-EINVAL when its owner also owns APSS
     * or another peripheral. Enumerate bounded root subsets containing MPSS.
     * Do not use QUERY_CON_ALL's all-mask shortcut: its vendor aggregation has
     * separate count/equality limitations and can conceal partial sessions.
     */
    unsigned int queries = 1, matches = 0;
    for (uint32_t mask = all; mask; mask = (mask - 1) & all) {
        if (!(mask & DIAG_CON_MPSS) || mask == DIAG_CON_MPSS || mask == all)
            continue;
        owner = 0;
        rc = query(fd, mask, &owner);
        queries++;
        if (rc < 0) {
            fprintf(stderr, "query 0x%x: %s\n", mask, strerror(-rc));
            close(fd);
            return 2;
        }
        if (owner > 0) {
            printf("MATCH user_mask=0x%x owner_pid=%d\n", mask, owner);
            matches++;
        }
    }
    printf("queries=%u matching_snapshots=%u\n", queries, matches);
    puts(matches ? "RESULT: owner candidate(s) above; queries are separate snapshots, confirm in kernel audit"
                 : "RESULT: unresolved: mixed root/PD mask, race, or inconsistent state; use kernel map audit");
    close(fd);
    return matches ? 0 : 2;
}
