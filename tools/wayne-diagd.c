/*
 * wayne-diagd.c — /dev/diag drain daemon for the wayne (sdm660) OpenWrt build.
 *
 * WHY THIS EXISTS
 * --------------
 * The modem's DIAG task starves ("dog_hb: Task starvation: diag" -> ERR_FATAL,
 * ~90 s crash loop) when nothing on the AP holds /dev/diag open and drains it.
 * Stock Android keeps qcrild on it all boot. The earlier `cat /dev/diag`
 * drain worked on the adios-wayne kernel, but the v2 (LKGeek) kernel's
 * diagchar driver rejects a raw read until the message/log masks are set up:
 *   diag: In diag_copy_to_user_msg_mask Unable to send msg masks to user
 *         space clients, err: -22   (EINVAL)
 * A bare `cat` does no ioctl, so the driver has no mask session for the fd and
 * refuses the copy. This daemon performs the DIAG ioctl handshake the way
 * Android's qcrild / MobileInsight's diag_revealer do, then drains forever.
 *
 * Handshake reference:
 *   MobileInsight diag_revealer.c
 *   (github.com/mobile-insight/mobileinsight-mobile, BSD)
 *   msm kernel drivers/char/diag/diagchar_core.c + include/linux/diagchar.h
 *
 * SAFETY
 * ------
 * Read-only on the DIAG channel. Never touches EFS / modemst / calibration.
 * If any handshake ioctl fails we log it and keep draining anyway (best
 * effort) — a non-fatal handshake must not stop the anti-starvation drain,
 * because the drain is what keeps the modem alive.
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
#define DIAG_IOCTL_COMMAND_REG       0
#define DIAG_IOCTL_SWITCH_LOGGING    7
#define DIAG_IOCTL_LSM_DEINIT        9
#define DIAG_IOCTL_DCI_REG           23
#define DIAG_IOCTL_REMOTE_DEV        32

/* diag_ioctl_switch_logging_mode.request_mode values */
#define DIAG_USB_MODE                1
#define DIAG_MEMORY_DEVICE_MODE      2
#define DIAG_NO_LOGGING_MODE         3

/* DIAG_COMMAND_REG command types (write() framing) */
#define DIAG_CMD_IOCTL_SWITCH_LOGGING 1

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

/* Best-effort: try an ioctl, log the outcome, never abort the drain. */
static void try_ioctl(int fd, unsigned long req, void *arg, const char *name)
{
    int ret = ioctl(fd, req, arg);
    if (ret < 0)
        logmsg("ioctl %s failed: %s (errno=%d) — continuing", name, strerror(errno), errno);
    else
        vlog("ioctl %s ok (ret=%d)", name, ret);
}

int main(int argc, char **argv)
{
    int fd;
    int remote_dev = 0;
    /* The driver can deliver a diag mask payload up to MAX_USERSPACE_BUF_SIZ
     * (100000, drivers/char/diag/diag_masks.c:22) plus a 4-byte data-type
     * header on a single read. diag_copy_to_user_msg_mask() returns -EINVAL
     * when (count - sizeof(int)) < update_buf_client_len, so a read buffer
     * smaller than the pending mask payload makes the drain read fail, the
     * modem's diag channel backs up, and the modem watchdog starves
     * (dog_hb.c:266 "Task starvation: diag" -> "Fatal error on the modem").
     * Size the buffer to cover the worst case so every read succeeds and the
     * channel actually drains. */
    uint8_t buf[100404];

    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "-v")) g_verbose = 1;
        else if (!strcmp(argv[i], "-h")) {
            fprintf(stderr, "usage: %s [-v]\n", argv[0]);
            return 0;
        }
    }

    /* 1. Open read/write — DIAG handshake ioctls require O_RDWR. */
    fd = open("/dev/diag", O_RDWR);
    if (fd < 0) {
        logmsg("open /dev/diag failed: %s (errno=%d)", strerror(errno), errno);
        return 1;
    }
    vlog("opened /dev/diag fd=%d", fd);

    /* 2. Handshake. All best-effort: on some trees these succeed, on others
     *    they are no-ops. Either way the goal is a persistent drain. */

    /* 2a. Which remote device mask? 0 = local MSM (wayne is local). */
    try_ioctl(fd, DIAG_IOCTL_REMOTE_DEV, &remote_dev, "DIAG_IOCTL_REMOTE_DEV");

    /* 2a-b. Clear any STALE md_session left by a previous DIAGD that died
     *    (e.g. killed by the bootloop). diag_md_session_check() returns
     *    -EINVAL ("Another MD Session owns a requested peripheral") when the
     *    modem's md_session is still registered from the dead instance, so the
     *    SWITCH_LOGGING below can never take the modem. LSM_DEINIT tears down
     *    this fd's lingering session/masks first so we start clean. */
    try_ioctl(fd, DIAG_IOCTL_LSM_DEINIT, NULL, "DIAG_IOCTL_LSM_DEINIT");

    /* 2b. Switch logging to MEMORY_DEVICE so the driver routes DIAG to the
     *     registered client (us) instead of expecting a USB host. The struct
     *     must match include/linux/diagchar.h's diag_logging_mode_param_t
     *     (__packed, 28 bytes):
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
        try_ioctl(fd, DIAG_IOCTL_SWITCH_LOGGING, &mode, "DIAG_IOCTL_SWITCH_LOGGING");
    }

    /* 2c. Register a command client so the driver allocates a mask session
     *     for this fd. This is the step that clears the EINVAL on
     *     diag_copy_to_user_msg_mask. Payload is a DIAG_COMMAND_REG header;
     *     exact layout varies, so we send a minimal, driver-tolerated form. */
    {
        unsigned char cmdreg[16];
        memset(cmdreg, 0, sizeof(cmdreg));
        cmdreg[0] = DIAG_CMD_IOCTL_SWITCH_LOGGING; /* command type */
        try_ioctl(fd, DIAG_IOCTL_COMMAND_REG, cmdreg, "DIAG_IOCTL_COMMAND_REG");
    }

    /* 3. Drain forever. procd restarts us if we ever exit. */
    logmsg("draining /dev/diag");
    for (;;) {
        ssize_t n = read(fd, buf, sizeof(buf));
        if (n < 0) {
            if (errno == EINTR || errno == EAGAIN) {
                usleep(10000);
                continue;
            }
            /* EINVAL here means the driver has no populated mask session for
             * this fd yet — diag_copy_to_user_msg_mask() returns -EINVAL when
             * mask_info->update_buf is NULL, i.e. the SWITCH_LOGGING handshake
             * never took hold (masks not ready when we opened). The masks
             * arrive once the modem finishes booting, so RE-RUN the handshake
             * now and keep retrying. Doing only a backoff (the old behavior)
             * meant the session was never established, every read kept failing
             * EINVAL, the modem's diag channel backed up, and the watchdog
             * starved (dog_hb.c:266) at ~67s. Re-handshaking on EINVAL lets
             * the session latch as soon as the masks come up. */
            if (errno == EINVAL) {
                vlog("read EINVAL - mask session not ready, re-running handshake");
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
                    mode.req_mode        = DIAG_MEMORY_DEVICE_MODE;
                    mode.peripheral_mask = 0x2u;   /* DIAG_CON_MPSS (modem) */
                    mode.pd_mask         = 0;
                    mode.peripheral      = -1;
                    mode.device_mask     = 1u << 0; /* DIAG_PROC_LOCAL */
                    ioctl(fd, DIAG_IOCTL_SWITCH_LOGGING, &mode);
                }
                {
                    unsigned char cmdreg[16];
                    memset(cmdreg, 0, sizeof(cmdreg));
                    cmdreg[0] = DIAG_CMD_IOCTL_SWITCH_LOGGING;
                    ioctl(fd, DIAG_IOCTL_COMMAND_REG, cmdreg);
                }
                usleep(200000);
                continue;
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
