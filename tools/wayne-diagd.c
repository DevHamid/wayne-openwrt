/*
 * wayne-diagd.c — /dev/diag drain daemon for the wayne (sdm660) OpenWrt build.
 *
 * WHY THIS EXISTS
 * --------------
 * The modem's DIAG task starves ("dog_hb: Task starvation: diag" -> ERR_FATAL,
 * ~90 s crash loop) when nothing on the AP holds /dev/diag open and drains it.
 * This daemon claims the modem's MD route once per registered open, then
 * discards its diagnostic stream. Kernel global/session mask buffers are
 * allocated by the matched driver, not by a command-registration handshake.
 * LSM_DEINIT is teardown, not an open-time reset. A read EINVAL must close
 * this client before procd retries; same-fd SWITCH retries are not idempotent.
 *
 * Handshake reference:
 *   MobileInsight diag_revealer.c
 *   (github.com/mobile-insight/mobileinsight-mobile, BSD)
 *   msm kernel drivers/char/diag/diagchar_core.c + include/linux/diagchar.h
 *
 * SAFETY
 * ------
 * Read-only on the DIAG channel. Never touches EFS / modemst / calibration.
 * An unsuccessful ownership claim is not a working modem drain. Close and
 * let procd retry a fresh registered client. No LSM_DEINIT or command
 * registration is needed to discard diagnostic data.
 *
 * Build (aarch64, in CI or on-device with musl-gcc / OpenWrt SDK):
 *   cc -O2 -o wayne-diagd wayne-diagd.c
 * Run:
 *   wayne-diagd            (foreground; procd supervises)
 *   wayne-diagd -v         (verbose ioctl logging to stderr)
 */

#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <sys/types.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

/* ---- diagchar.h ioctl numbers (msm kernel, stable across 4.x) ---- */
#define DIAG_IOCTL_SWITCH_LOGGING    7
#define DIAG_IOCTL_DCI_REG           23
#define DIAG_IOCTL_REMOTE_DEV        32

/* diag_ioctl_switch_logging_mode.request_mode values */
#define DIAG_USB_MODE                1
#define DIAG_MEMORY_DEVICE_MODE      2
#define DIAG_NO_LOGGING_MODE         3

#ifndef DIAG_MD_LOCAL
#define DIAG_MD_LOCAL 0
#endif

static int g_verbose = 0;

static void logmsg(const char *fmt, ...)
{
    va_list ap;
    char ts[32];
    time_t now = time(NULL);
    struct tm tmv;
    localtime_r(&now, &tmv);
    strftime(ts, sizeof(ts), "%H:%M:%S", &tmv);
    fprintf(stderr, "[%s] wayne-diagd: ", ts);
    va_start(ap, fmt);
    vfprintf(stderr, fmt, ap);
    va_end(ap);
    fputc('\n', stderr);
    fflush(stderr);
}

#define vlog(...) do { if (g_verbose) logmsg(__VA_ARGS__); } while (0)

/* Return the ioctl result so a failed ownership claim cannot look ready. */
static int try_ioctl(int fd, unsigned long req, void *arg, const char *name)
{
    int ret = ioctl(fd, req, arg);
    if (ret < 0)
        logmsg("ioctl %s failed: %s (errno=%d)", name, strerror(errno), errno);
    else
        vlog("ioctl %s ok (ret=%d)", name, ret);
    return ret;
}

int main(int argc, char **argv)
{
    int fd;
    uint16_t remote_dev = 0;
    /* Cover MAX_USERSPACE_BUF_SIZ (100000) plus framing. A short buffer
     * makes the kernel's mask helper reject a copy; on the matched driver
     * the outer read can still return a header, so that isn't proof of data. */
    uint8_t buf[100404];

    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-v")) g_verbose = 1;
        else if (!strcmp(argv[i], "-h")) {
            fprintf(stderr, "usage: %s [-v]\n", argv[0]);
            return 0;
        }
    }

    /* 1. Open read/write — DIAG handshake ioctls require O_RDWR. */
    fd = open("/dev/diag", O_RDWR | O_CLOEXEC);
    if (fd < 0) {
        logmsg("open /dev/diag failed: %s (errno=%d)", strerror(errno), errno);
        return 1;
    }
    vlog("opened /dev/diag fd=%d", fd);

    /* 2. Query remote devices, then claim modem DIAG exactly once per open.
     * The matched kernel creates its own masks during initialization and
     * session creation; COMMAND_REG does not allocate those masks. */

    /* REMOTE_DEV is an output query, not a local-device selection. */
    try_ioctl(fd, DIAG_IOCTL_REMOTE_DEV, &remote_dev, "DIAG_IOCTL_REMOTE_DEV");

    /* 2b. Switch logging to MEMORY_DEVICE so the driver routes DIAG to the
     *     registered client (us) instead of expecting a USB host. The struct
     *     must match include/linux/diagchar.h's diag_logging_mode_param_t
     *     (__packed, 24 bytes):
     *       u32 req_mode; u32 peripheral_mask; u32 pd_mask;
     *       u8  mode_param; u8 diag_id; u8 pd_val; u8 reserved;
     *       int peripheral; int device_mask;
     *     The driver hard-requires BOTH masks non-zero:
     *       - peripheral_mask == 0  -> diag_switch_logging returns -EINVAL
     *       - device_mask     == 0  -> diag_switch_logging_proc switches nothing
     *
     *     CRITICAL: peripheral_mask is a DIAG_CON_* USER mask, NOT the
     *     PERIPHERAL_* enum. drivers/char/diag/diagchar.h defines:
     *       DIAG_CON_APSS = 0x0001  (application-processor DIAG)
     *       DIAG_CON_MPSS = 0x0002  (modem / MPSS DIAG)
     *     diag_switch_logging() routes a pd_mask==0 request through
     *     diag_translate_mask(), which maps DIAG_CON_APSS -> APPS_DATA and
     *     DIAG_CON_MPSS -> PERIPHERAL_MODEM. So the bit that actually drains
     *     the MODEM's diag task is 0x2, not 0x1.
     *
     *     We previously sent 1u<<0 (== DIAG_CON_APSS), believing bit0 was the
     *     modem. That selected the AP's OWN diag channel and left the modem's
     *     diag task with no consumer: its buffers fill, flow-control blocks the
     *     modem's diag task, and the modem watchdog ERR_FATALs
     *     ("dog_hb.c:266:Task starvation: diag"). On the registry kernel this
     *     fires ~66s after boot, kills wlan_pd/WCSS (no FW_READY -> no Wi-Fi),
     *     and cascades into the IPA ipa_q6_clnt_svc_arrive mutex_lock panic
     *     (the boot-loop). Setting DIAG_CON_MPSS selects the modem so this
     *     daemon genuinely drains it.
     *     A bare `cat` sends no ioctl at all, which is why it can never
     *     satisfy this handshake. */
    {
        struct {
            uint32_t req_mode;
            uint32_t peripheral_mask;
            uint32_t pd_mask;
            uint8_t  mode_param;
            uint8_t  diag_id;
            uint8_t  pd_val;
            uint8_t  reserved;
            int32_t  peripheral;
            int32_t  device_mask;
        } __attribute__((packed)) mode;
        memset(&mode, 0, sizeof(mode));
        mode.req_mode       = DIAG_MEMORY_DEVICE_MODE;
        mode.peripheral_mask = 0x2u;      /* DIAG_CON_MPSS (modem) - diagchar.h:69 */
        mode.pd_mask        = 0;          /* no PD (sub-system) session */
        mode.mode_param     = 0;
        mode.peripheral     = -1;         /* unused when pd_mask==0 */
        mode.device_mask    = 1u << 0;    /* DIAG_PROC_LOCAL */
        _Static_assert(sizeof(mode) == 24, "DIAG logging ABI");
        if (try_ioctl(fd, DIAG_IOCTL_SWITCH_LOGGING, &mode,
                      "DIAG_IOCTL_SWITCH_LOGGING") < 0) {
            logmsg("modem DIAG claim failed; not claiming that a drain is active");
            close(fd);
            return 1;
        }
    }

    /* 3. Drain after the claim succeeded. A read error is not proof that
     * modem data has flowed; runtime verification must count real payloads. */
    logmsg("draining /dev/diag");
    for (;;) {
        ssize_t n = read(fd, buf, sizeof(buf));
        if (n < 0) {
            if (errno == EINTR || errno == EAGAIN) {
                usleep(10000);
                continue;
            }
            /* EINVAL is not a unique mask-readiness signal. The client
             * may have been removed. Never repeat SWITCH_LOGGING on the
             * same fd: the vendor same-owner path can unmap its route. */
            if (errno == EINVAL) {
                logmsg("read EINVAL: closing client; procd must reopen before another claim");
                close(fd);
                return 1;
            }
            /* Other errors (EFAULT etc): back off, keep the anti-starvation
             * hold — do NOT exit (exiting would drop the hold). */
            vlog("read error: %s (errno=%d) — backoff", strerror(errno), errno);
            usleep(200000);
            continue;
        }
        /* bytes discarded — the point is to keep the channel flowing */
    }
    return 0;
}
