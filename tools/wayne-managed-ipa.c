/* SPDX-License-Identifier: BSD-3-Clause
 * Bearer ownership around the source-pinned Android IPACM IPv4 subset.
 * No WDS socket, polling connection manager or independent traffic generator.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/file.h>
#include <unistd.h>
#include "wayne-managed-ipa.h"
#include "wayne-wan-dl.h"
struct wayne_managed_ipa { int owner; struct wayne_dl dl; };
struct wayne_managed_ipa *wayne_managed_ipa_open(void)
{
    struct wayne_managed_ipa *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->dl.ipa_fd = s->dl.wan_fd = -1;
    s->owner = open("/tmp/wayne-managed-ipa.lock", O_CREAT|O_RDWR|O_CLOEXEC, 0600);
    if (s->owner < 0 || flock(s->owner, LOCK_EX|LOCK_NB)) {
        int e = errno;
        if (s->owner >= 0) close(s->owner);
        free(s); errno = e; return NULL;
    }
    if (wayne_rmnet_ensure()) {
        int e = errno; close(s->owner); free(s); errno = e; return NULL;
    }
    puts("WAYNE_MANAGED_IPA acquired endpoint=embedded/1 mux=1 child=rmnet_data0");
    return s;
}
int wayne_managed_ipa_apply(struct wayne_managed_ipa *s, uint32_t address)
{
    if (!s || s->dl.request) { errno = EINVAL; return -1; }
    if (wayne_dl_prepare(&s->dl, "rmnet_data0", 1, address) || wayne_dl_send(&s->dl))
        return -1;
    puts("WAYNE_MANAGED_IPA applied: legacy ioctl return is not modem acknowledgement");
    return 0;
}
void wayne_managed_ipa_close(struct wayne_managed_ipa *s)
{
    if (!s) return;
    int rc = wayne_dl_cleanup(&s->dl);
    printf("WAYNE_MANAGED_IPA released cleanup_status=%d\n", rc);
    close(s->owner);
    free(s);
}
