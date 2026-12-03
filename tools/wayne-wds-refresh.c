/*
 * wayne-wds-refresh.c — single-socket QMI-over-QRTR LTE data-call bring-up for
 * the wayne (sdm660) built-in modem.
 *
 * WHY THIS EXISTS: ModemManager 1.22 on wayne cannot connect a bearer (its QMI
 * bearer path skips WDS Bind Mux Data Port, so Start Network returns QMI error
 * 70 InvalidOperation). Driving qmicli does not help: each qmicli process is a
 * distinct QRTR socket, and without --client-no-release-cid the WDS Bind does
 * not carry to a later Start on a different socket. This tool opens ONE QRTR
 * socket and runs Bind -> Start -> Get Current Settings on the SAME WDS client,
 * which the modem accepts (proven on device: yields a real IPv4 + route).
 *
 * It is intentionally dependency-free (raw AF_QIPCRTR, no libqmi) so it can be
 * built as a static aarch64 binary and dropped onto the OpenWrt rootfs.
 *
 * Usage:
 *   wayne-wds-refresh --run <apn> [mux]   bring up the data call end to end
 *   wayne-wds-refresh bind <mux>          WDS Bind Mux Data Port only
 *   wayne-wds-refresh start <apn> [prof]  WDS Start Network only
 *   wayne-wds-refresh stop                WDS Stop Network (handle 0)
 *   wayne-wds-refresh settings            WDS Get Current Settings
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <errno.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <linux/qrtr.h>
#include <linux/netlink.h>
#include <linux/rtnetlink.h>
#include <linux/if_addr.h>
#include <linux/if_ether.h>

#ifndef IFF_UP
#define IFF_UP 0x1
#endif

/* ---- rmnet IPA ingress-pipe ioctl (from include/uapi/linux/msm_rmnet.h) ----
 * The downlink (APPS_WAN_CONS / EP5) ingress pipe is armed ONLY by
 * RMNET_IOCTL_SET_INGRESS_DATA_FORMAT (handle_ingress_format in rmnet_ipa.c).
 * OpenWrt bring-up never issues it, so EP5 is never allocated and RX=+0. We
 * reproduce what Android rmnetctl/ipa userspace does at iface-up. */
#include <sys/ioctl.h>
#include <net/if.h>

#define RMNET_IOCTL_EXTENDED              0x000089FD
#define RMNET_IOCTL_SET_INGRESS_DATA_FORMAT 0x0007

/* Input values for RMNET_IOCTL_SET_INGRESS_DATA_FORMAT */
#define RMNET_IOCTL_INGRESS_FORMAT_MAP             (1<<1)
#define RMNET_IOCTL_INGRESS_FORMAT_DEAGGREGATION   (1<<2)
#define RMNET_IOCTL_INGRESS_FORMAT_DEMUXING        (1<<3)
#define RMNET_IOCTL_INGRESS_FORMAT_CHECKSUM        (1<<4)
#define RMNET_IOCTL_INGRESS_FORMAT_AGG_DATA        (1<<5)

/* struct rmnet_ioctl_extended_s — mirrors msm_rmnet.h. We only need the
 * extended_ioctl selector + the generic u.data flags field. */
struct rmnet_ioctl_extended_s {
    uint32_t extended_ioctl;
    union {
        uint32_t data;
        struct {
            uint32_t __data;
            uint32_t agg_size;
            uint32_t agg_count;
        } ingress_format;
    } u;
};

#define QRTR_TYPE_NEW_SERVER 4
#define QRTR_TYPE_NEW_LOOKUP 10
#define QMI_SVC_WDS 1
#define QMI_SVC_WDA 26

static int fd;
static unsigned txn = 0;
static int wds_node, wds_port;
static uint8_t active_client = 0;  /* client id placed in QMUX header for xchg() */
static uint8_t wds_client = 0;     /* allocated WDS client id */
static uint32_t g_call_handle = 0;
static uint8_t g_ipv4[4], g_gw[4], g_dns[4];
static int g_have_ipv4, g_have_gw, g_have_dns;

struct qrtr_server {
    uint32_t service;
    uint32_t instance;
    uint32_t node;
    uint32_t port;
};
struct ctrl_pkt {
    uint32_t cmd;
    struct qrtr_server server;
};

static void hexdump(const uint8_t *b, ssize_t n) {
    for (ssize_t i = 0; i < n; i += 16) {
        printf("   %04zx:", i);
        for (ssize_t j = i; j < i + 16 && j < n; j++) printf(" %02x", b[j]);
        printf("\n");
    }
}

static int do_fmt(void);
static int do_ingress_format(unsigned mux);
static int configure_iface(unsigned mux);
static int add_host_route(int nl, unsigned idx, const uint8_t *dst, const uint8_t *src);

static void ip_to_str(const uint8_t *ip, char *out) {
    sprintf(out, "%u.%u.%u.%u", ip[0], ip[1], ip[2], ip[3]);
}

static int lookup_svc(unsigned id, int *node, int *port) {
    struct sockaddr_qrtr sq;
    socklen_t sl = sizeof(sq);
    struct ctrl_pkt pkt;
    struct timeval tv = { .tv_sec = 3 };
    if (getsockname(fd, (struct sockaddr *)&sq, &sl) < 0) return -1;
    memset(&sq, 0, sizeof(sq));
    sq.sq_family = AF_QIPCRTR;
    sq.sq_node = 1;
    sq.sq_port = QRTR_PORT_CTRL;
    memset(&pkt, 0, sizeof(pkt));
    pkt.cmd = QRTR_TYPE_NEW_LOOKUP;
    pkt.server.service = id;
    pkt.server.instance = 0;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    if (sendto(fd, &pkt, sizeof(pkt), 0, (struct sockaddr *)&sq, sizeof(sq)) < 0) return -1;
    for (;;) {
        ssize_t n = recv(fd, &pkt, sizeof(pkt), 0);
        if (n <= 0) return -1;
        if (n < (ssize_t)sizeof(pkt)) continue;
        if (pkt.cmd != QRTR_TYPE_NEW_SERVER) continue;
        if (pkt.server.service != id) continue;
        *node = (int)pkt.server.node;
        *port = (int)pkt.server.port;
        return 0;
    }
}

static ssize_t xchg(int svc, int node, int port, uint16_t msgid,
                    const uint8_t *tlvs, size_t tl, uint8_t *resp, size_t rl, int timeout_s) {
    /* Raw QMI-over-QRTR framing (NO QMUX wrapper). This modem's qrtr QMI
     * endpoints answer raw-QMI datagrams — a QMUX-wrapped request to the WDS
     * endpoint is ignored outright, while this framing gets real responses
     * (proven: settings/bind both reply). Service routing happens via the qrtr
     * destination address, so no service/client bytes are needed in-band. */
    uint8_t req[1024];
    size_t need = 7 + tl;
    unsigned t = ++txn;
    req[0] = 0x00;
    req[1] = t & 0xff; req[2] = (t >> 8) & 0xff;
    req[3] = msgid & 0xff; req[4] = (msgid >> 8) & 0xff;
    req[5] = tl & 0xff; req[6] = (tl >> 8) & 0xff;
    if (tl) memcpy(req + 7, tlvs, tl);
    struct sockaddr_qrtr dst = { .sq_family = AF_QIPCRTR, .sq_node = node, .sq_port = port };
    struct timeval tv = { .tv_sec = timeout_s };
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    if (sendto(fd, req, need, 0, (struct sockaddr *)&dst, sizeof(dst)) < 0) return -1;
    for (;;) {
        struct sockaddr_qrtr from; socklen_t fl = sizeof(from);
        ssize_t n = recvfrom(fd, resp, rl, 0, (struct sockaddr *)&from, &fl);
        if (n <= 0) return n;
        if ((size_t)n < 7) continue;
        if ((resp[1] | (resp[2] << 8)) != t) continue;
        return n;
    }
    (void)svc;
}

static const uint8_t *tlv(const uint8_t *r, ssize_t n, uint8_t type, uint16_t *len) {
    ssize_t i = 7; /* raw-QMI header is 7 bytes; TLVs start right after */
    while (i + 3 <= n) {
        uint8_t t = r[i];
        uint16_t l = r[i + 1] | (r[i + 2] << 8);
        if (i + 3 + l > n) return NULL;
        if (t == type) { *len = l; return r + i + 3; }
        i += 3 + l;
    }
    return NULL;
}

static int show_result(const uint8_t *r, ssize_t n) {
    uint16_t l; const uint8_t *v = tlv(r, n, 0x02, &l);
    if (v && l >= 4) {
        unsigned status = v[0] | (v[1] << 8);
        unsigned err = v[2] | (v[3] << 8);
        printf("  result: status=%u err=%u\n", status, err);
        return (status == 0) ? 0 : (int)err;
    }
    printf("  no result TLV\n");
    return -1;
}

/* QMI CTL (service 0) Allocate Client Id (0x0022) for WDS. The modem rejects a
 * WDS Bind sent without an allocated client id (error 3), so mirror what
 * qmicli/libqmi do: allocate a WDS client up front on the same socket. */
static int ctl_node, ctl_port;
static int ctl_allocate_wds(void) {
    if (lookup_svc(0, &ctl_node, &ctl_port) < 0) { printf("CTL service not found\n"); return -1; }
    printf("CTL @ %d:%d\n", ctl_node, ctl_port);
    uint8_t tl[8], resp[1024]; size_t t = 0;
    tl[t++] = 0x01; tl[t++] = 1; tl[t++] = 0; tl[t++] = QMI_SVC_WDS; /* service = WDS */
    ssize_t n = xchg(0, ctl_node, ctl_port, 0x0022, tl, t, resp, sizeof(resp), 10);
    printf("CTL Allocate Client Id (WDS):\n");
    if (n <= 0) { printf("  no response (%s)\n", strerror(errno)); return -1; }
    hexdump(resp, n);
    if (show_result(resp, n) != 0) return -1;
    uint16_t l; const uint8_t *v = tlv(resp, n, 0x01, &l);
    if (v && l >= 1) { wds_client = v[0]; printf("  allocated WDS client id=%u\n", wds_client); return 0; }
    printf("  no client-id TLV\n");
    return -1;
}

static int do_bind(unsigned mux) {
    if (mux == 0 || mux > 255) {
        fprintf(stderr, "mux must be 1..255 (IPA-v2 mux-zero cache trap)\n");
        return -1;
    }
    uint8_t tl[64], resp[2048];
    /* EXACT TLVs qmicli sends for a SUCCESSFUL Bind Mux Data Port (decoded from
     * `qmicli --wds-bind-mux-data-port=... --verbose`):
     *   Endpoint Info (0x10) len 8: endpoint_type=4 (embedded), iface=1  [u32,u32]
     *   Mux ID        (0x11) len 1: mux                             [u8]
     *   Client Type   (0x13) len 4: 1 ("tethered")                  [u32 LE]
     * Earlier revisions used endpoint_type 2/3 and a 1-byte Client Type, which
     * the modem rejected (error 3 invalid-arg, then error 1 internal). */
    size_t t = 0;
    tl[t++] = 0x10; tl[t++] = 8; tl[t++] = 0;
    uint32_t ep[2] = { 4, 1 };
    memcpy(tl + t, ep, 8); t += 8;
    tl[t++] = 0x11; tl[t++] = 1; tl[t++] = 0; tl[t++] = (uint8_t)mux;
    tl[t++] = 0x13; tl[t++] = 4; tl[t++] = 0;
    uint32_t ct = 1;
    memcpy(tl + t, &ct, 4); t += 4;
    ssize_t n = xchg(QMI_SVC_WDS, wds_node, wds_port, 0x00A2, tl, t, resp, sizeof(resp), 15);
    printf("WDS Bind Mux Data Port (mux=0x%02x ep_type=4 iface=1 client_type=1):\n", mux);
    if (n <= 0) { printf("  no response (%s)\n", strerror(errno)); return -1; }
    hexdump(resp, n);
    return show_result(resp, n);
}

static int do_start(const char *apn, unsigned prof) {
    uint8_t tl[128], resp[4096]; size_t t = 0;
    /* Match qmicli's SUCCESSFUL Start Network encoding exactly:
     *   APN               (0x14) len N: ASCII apn bytes (no ip-type prefix)
     *   IP Family Pref    (0x19) len 1: 4 = ipv4
     * An earlier revision sent a malformed APN (length 6 with 7 non-ASCII
     * bytes), IP-family=1, and an extra profile TLV (0x31); the modem
     * rejected that with error 1 (internal). */
    (void)prof;
    tl[t++] = 0x19; tl[t++] = 1; tl[t++] = 0; tl[t++] = 4;
    if (apn && *apn) {
        size_t al = strlen(apn);
        tl[t++] = 0x14; tl[t++] = (uint8_t)al; tl[t++] = 0;
        memcpy(tl + t, apn, al); t += al;
    }
    ssize_t n = xchg(QMI_SVC_WDS, wds_node, wds_port, 0x0020, tl, t, resp, sizeof(resp), 45);
    printf("WDS Start Network (apn=%s ip-family=4):\n", (apn && *apn) ? apn : "(default)");
    if (n <= 0) { printf("  no response (%s)\n", strerror(errno)); return -1; }
    hexdump(resp, n);
    int rc = show_result(resp, n);
    uint16_t l; const uint8_t *v;
    if ((v = tlv(resp, n, 0x01, &l)) && l >= 4) {
        g_call_handle = v[0] | (v[1] << 8) | (v[2] << 16) | ((unsigned)v[3] << 24);
        printf("  call handle=%u\n", g_call_handle);
    }
    if ((v = tlv(resp, n, 0x12, &l)) && l >= 4) { memcpy(g_ipv4, v, 4); g_have_ipv4 = 1; printf("  ipv4=%u.%u.%u.%u\n", v[0], v[1], v[2], v[3]); }
    if ((v = tlv(resp, n, 0x15, &l)) && l >= 4) { memcpy(g_gw, v, 4); g_have_gw = 1; printf("  gw=%u.%u.%u.%u\n", v[0], v[1], v[2], v[3]); }
    if ((v = tlv(resp, n, 0x1E, &l)) && l >= 4) { memcpy(g_dns, v, 4); g_have_dns = 1; printf("  dns1=%u.%u.%u.%u\n", v[0], v[1], v[2], v[3]); }
    return rc;
}

static int do_settings(void) {
    uint8_t resp[4096];
    ssize_t n = xchg(QMI_SVC_WDS, wds_node, wds_port, 0x002d, NULL, 0, resp, sizeof(resp), 15);
    printf("WDS Get Current Settings (0x002d):\n");
    if (n <= 0) { printf("  no response (%s)\n", strerror(errno)); return -1; }
    hexdump(resp, n);
    int rc = show_result(resp, n);
    uint16_t l; const uint8_t *v;
    if ((v = tlv(resp, n, 0x1E, &l)) && l >= 4) { memcpy(g_ipv4, v, 4); g_have_ipv4 = 1; printf("  ipv4=%u.%u.%u.%u\n", v[0], v[1], v[2], v[3]); }
    if ((v = tlv(resp, n, 0x20, &l)) && l >= 4) { memcpy(g_gw, v, 4); g_have_gw = 1; printf("  gw=%u.%u.%u.%u\n", v[0], v[1], v[2], v[3]); }
    if ((v = tlv(resp, n, 0x21, &l)) && l >= 4) { memcpy(g_dns, v, 4); g_have_dns = 1; printf("  dns1=%u.%u.%u.%u\n", v[0], v[1], v[2], v[3]); }
    if ((v = tlv(resp, n, 0x23, &l)) && l >= 2) printf("  mtu=%u\n", v[0] | (v[1] << 8));
    return rc;
}

static void stat_u32(const uint8_t *r, ssize_t n, uint8_t type, const char *name) {
    uint16_t l; const uint8_t *v = tlv(r, n, type, &l);
    if (v && l >= 4) printf("  %-22s = %u\n", name, v[0] | (v[1] << 8) | (v[2] << 16) | ((unsigned)v[3] << 24));
}

/* WDS Get Packet Statistics (0x0024). Mask TLV 0x01 (u32) requests the
 * counter set; 0x7 = rx/tx ok + rx/tx error. RX counters advancing while
 * rmnet_ipa0 rx stays flat => modem IS receiving downlink and IPA is
 * dropping/mis-routing it (mux_id/QMAP). RX staying 0 => DL bearer down. */
static int do_pktstats(void) {
    uint8_t tl[8], resp[2048]; size_t t = 0;
    uint32_t mask = 0xFFFFFFFFu;
    tl[t++] = 0x01; tl[t++] = 4; tl[t++] = 0; memcpy(tl + t, &mask, 4); t += 4;
    ssize_t n = xchg(QMI_SVC_WDS, wds_node, wds_port, 0x0024, tl, t, resp, sizeof(resp), 15);
    printf("WDS Get Packet Statistics (0x0024):\n");
    if (n <= 0) { printf("  no response (%s)\n", strerror(errno)); return -1; }
    int rc = show_result(resp, n);
    stat_u32(resp, n, 0x10, "tx packets ok");
    stat_u32(resp, n, 0x11, "rx packets ok");
    stat_u32(resp, n, 0x12, "tx packets err");
    stat_u32(resp, n, 0x13, "rx packets err");
    stat_u32(resp, n, 0x19, "tx bytes ok");
    stat_u32(resp, n, 0x1A, "rx bytes ok");
    return rc;
}

/* Full bring-up + live downlink probe on ONE retained QRTR socket:
 * WDA fmt -> Bind -> Start -> Settings -> configure rmnet_data<mux> ->
 * arm EP5 ingress -> stats snapshot -> ping gw -> stats snapshot.
 * The socket (and thus the WDS client + call handle) stays open across the
 * ping so the modem's RX counters are read on the SAME client that owns the
 * call. This splits "modem DL bearer down" from "IPA drops/mis-routes DL". */
static int do_probe(const char *apn, unsigned mux, const uint8_t *dst) {
    /* busybox on this rootfs has no `timeout`; self-terminate so a blocked
     * QMI recv can never wedge the device shell. 75s covers the full probe. */
    alarm(75);
    do_fmt();
    if (do_bind(mux) != 0) fprintf(stderr, "warn: bind non-zero, continuing\n");
    int rc = do_start(apn, 1);
    if (rc != 0) { fprintf(stderr, "start failed rc=%d\n", rc); return rc; }
    do_settings();
    if (configure_iface(mux) != 0) fprintf(stderr, "warn: iface configure failed\n");
    if (do_ingress_format(0) != 0) fprintf(stderr, "warn: ingress ioctl failed\n");

    char dststr[32]; ip_to_str(dst, dststr);
    printf("\n===== DL probe: gw=%s mux=%u =====\n", dststr, mux);
    printf("[stage] bring-up done, arming EP5 ingress\n");

    /* Route the probe traffic through THIS call, not the MM bearer's call.
     * The probe call owns g_ipv4/g_gw. Add a host route to dst via rmnet_data0
     * with src=g_ipv4 so the ICMP echo goes out (and any reply comes back on)
     * the probe's own WDS call -> the modem's per-call RX counter below actually
     * measures the solicited downlink. */
    if (g_have_ipv4 && g_have_gw) {
        char probe_src[32]; ip_to_str(g_ipv4, probe_src);
        char probe_gw[32]; ip_to_str(g_gw, probe_gw);
        int nl = socket(AF_NETLINK, SOCK_RAW, NETLINK_ROUTE);
        if (nl >= 0) {
            struct sockaddr_nl sa = { .nl_family = AF_NETLINK };
            if (bind(nl, (struct sockaddr *)&sa, sizeof(sa)) == 0) {
                unsigned idx = 0;
                struct {
                    struct nlmsghdr nh;
                    struct ifinfomsg ifi;
                    char buf[64];
                } req;
                memset(&req, 0, sizeof(req));
                req.nh.nlmsg_len = NLMSG_LENGTH(sizeof(struct ifinfomsg));
                req.nh.nlmsg_type = RTM_GETLINK;
                req.nh.nlmsg_flags = NLM_F_REQUEST;
                req.ifi.ifi_family = AF_UNSPEC;
                int nlen = strlen("rmnet_data0") + 1;
                struct rtattr *rta = (struct rtattr *)((char *)&req + NLMSG_ALIGN(req.nh.nlmsg_len));
                rta->rta_type = IFLA_IFNAME; rta->rta_len = RTA_LENGTH(nlen);
                memcpy(RTA_DATA(rta), "rmnet_data0", nlen);
                req.nh.nlmsg_len = NLMSG_ALIGN(req.nh.nlmsg_len) + rta->rta_len;
                if (send(nl, &req, req.nh.nlmsg_len, 0) > 0) {
                    static char rb[8192];
                    ssize_t rn = recv(nl, rb, sizeof(rb), 0);
                    for (struct nlmsghdr *nh = (struct nlmsghdr *)rb; NLMSG_OK(nh, rn); nh = NLMSG_NEXT(nh, rn))
                        if (nh->nlmsg_type == RTM_NEWLINK) { idx = ((struct ifinfomsg *)NLMSG_DATA(nh))->ifi_index; break; }
                }
                if (idx) {
                    uint8_t dbytes[4] = { dst[0], dst[1], dst[2], dst[3] };
                    if (add_host_route(nl, idx, dbytes, g_ipv4) == 0)
                        printf("  host route %s via %s src %s dev rmnet_data0 (probe call)\n", dststr, probe_gw, probe_src);
                    else
                        printf("  host route add failed (ping will use default route / MM call)\n");
                }
                close(nl);
            } else close(nl);
        }
    }

    printf("--- stats BEFORE ping ---\n");
    do_pktstats();
    printf("[stage] stats-before done\n");
    printf("--- ipa0/rd0 rx before ---\n");
    char cmd[256];
    snprintf(cmd, sizeof(cmd),
        "cat /sys/class/net/rmnet_ipa0/statistics/rx_packets /sys/class/net/rmnet_data0/statistics/rx_packets");
    fflush(stdout); system(cmd);
    snprintf(cmd, sizeof(cmd),
        "ping -c 12 -i 1 -W 3 -I rmnet_data0 %s 2>&1 | tail -3", dststr);
    printf("--- ping x10 over rmnet_data0 ---\n");
    fflush(stdout); system(cmd);
    printf("--- ipa0/rd0 rx after ---\n");
    fflush(stdout); system(cmd);
    printf("--- stats AFTER ping ---\n");
    do_pktstats();
    return 0;
}

static int do_stop(void) {
    uint8_t tl[16], resp[1024]; size_t t = 0;
    tl[t++] = 0x01; tl[t++] = 4; tl[t++] = 0;
    tl[t++] = g_call_handle & 0xff; tl[t++] = (g_call_handle >> 8) & 0xff;
    tl[t++] = (g_call_handle >> 16) & 0xff; tl[t++] = (g_call_handle >> 24) & 0xff;
    ssize_t n = xchg(QMI_SVC_WDS, wds_node, wds_port, 0x0021, tl, t, resp, sizeof(resp), 20);
    printf("WDS Stop Network (handle=%u):\n", g_call_handle);
    if (n <= 0) { printf("  no response (%s)\n", strerror(errno)); return -1; }
    hexdump(resp, n);
    return show_result(resp, n);
}
static int do_fmt(void) {
    int node, port;
    if (lookup_svc(QMI_SVC_WDA, &node, &port) < 0) { printf("WDA not found\n"); return -1; }
    uint8_t tl[64], resp[2048]; size_t t = 0;
    /* Match qmicli --wda-set-data-format=link-layer-protocol=raw-ip exactly.
     * All three are u32 LE. An earlier revision sent u8 values + a bogus
     * 0x10 TLV, which the modem rejected with error 1. */
    uint32_t llp = 2;   /* 0x11 Link Layer Protocol = raw-ip */
    uint32_t ul  = 0;   /* 0x12 Uplink Data Aggregation = disabled */
    uint32_t dl  = 0;   /* 0x13 Downlink Data Aggregation = disabled */
    uint32_t ep[2] = { 4, 1 }; /* same embedded interface as DPM and WDS */
    tl[t++] = 0x17; tl[t++] = 8; tl[t++] = 0;
    memcpy(tl + t, ep, sizeof(ep)); t += sizeof(ep);
    tl[t++] = 0x11; tl[t++] = 4; tl[t++] = 0; memcpy(tl + t, &llp, 4); t += 4;
    tl[t++] = 0x12; tl[t++] = 4; tl[t++] = 0; memcpy(tl + t, &ul, 4);  t += 4;
    tl[t++] = 0x13; tl[t++] = 4; tl[t++] = 0; memcpy(tl + t, &dl, 4);  t += 4;
    ssize_t n = xchg(QMI_SVC_WDA, node, port, 0x0020, tl, t, resp, sizeof(resp), 15);
    printf("WDA Set Data Format (raw-ip, no agg):\n");
    if (n <= 0) { printf("  no response (%s)\n", strerror(errno)); return -1; }
    hexdump(resp, n);
    return show_result(resp, n);
}

/* ---- netlink: configure rmnet_data<mux> with the IPv4 + default route ---- */
static unsigned ifindex_by_name(int nl, const char *name) {
    struct {
        struct nlmsghdr nh;
        struct ifinfomsg ifi;
        char buf[64];
    } req;
    memset(&req, 0, sizeof(req));
    req.nh.nlmsg_len = NLMSG_LENGTH(sizeof(struct ifinfomsg));
    req.nh.nlmsg_type = RTM_GETLINK;
    req.nh.nlmsg_flags = NLM_F_REQUEST;
    req.ifi.ifi_family = AF_UNSPEC;
    int nlen = strlen(name) + 1;
    struct rtattr *rta = (struct rtattr *)((char *)&req + NLMSG_ALIGN(req.nh.nlmsg_len));
    rta->rta_type = IFLA_IFNAME;
    rta->rta_len = RTA_LENGTH(nlen);
    memcpy(RTA_DATA(rta), name, nlen);
    req.nh.nlmsg_len = NLMSG_ALIGN(req.nh.nlmsg_len) + rta->rta_len;
    if (send(nl, &req, req.nh.nlmsg_len, 0) < 0) return 0;
    static char rbuf[8192];
    ssize_t n = recv(nl, rbuf, sizeof(rbuf), 0);
    if (n <= 0) return 0;
    for (struct nlmsghdr *nh = (struct nlmsghdr *)rbuf; NLMSG_OK(nh, n); nh = NLMSG_NEXT(nh, n)) {
        if (nh->nlmsg_type == NLMSG_ERROR) return 0;
        if (nh->nlmsg_type == RTM_NEWLINK) {
            struct ifinfomsg *ifi = NLMSG_DATA(nh);
            if (ifi->ifi_index) return (unsigned)ifi->ifi_index;
        }
    }
    return 0;
}

static int nl_request(int nl, struct nlmsghdr *nh) {
    static char rbuf[8192];
    /* Bound the netlink recv: a bare recv() here blocked the whole probe
     * (configure_iface -> if_up/route) with no timeout, wedging the run. */
    struct timeval tv = { .tv_sec = 5 };
    setsockopt(nl, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    if (send(nl, nh, nh->nlmsg_len, 0) < 0) return -1;
    ssize_t n = recv(nl, rbuf, sizeof(rbuf), 0);
    if (n <= 0) return -1;
    for (struct nlmsghdr *r = (struct nlmsghdr *)rbuf; NLMSG_OK(r, n); r = NLMSG_NEXT(r, n)) {
        if (r->nlmsg_type == NLMSG_ERROR) {
            struct nlmsgerr *e = (struct nlmsgerr *)NLMSG_DATA(r);
            if (e->error) { fprintf(stderr, "  netlink error: %s\n", strerror(-e->error)); return -1; }
            return 0;
        }
        if (r->nlmsg_type == nh->nlmsg_type) return 0;
    }
    return 0;
}


static int if_up(int nl, unsigned idx) {
    struct {
        struct nlmsghdr nh;
        struct ifinfomsg ifi;
    } req;
    memset(&req, 0, sizeof(req));
    req.nh.nlmsg_len = NLMSG_LENGTH(sizeof(struct ifinfomsg));
    req.nh.nlmsg_type = RTM_NEWLINK;
    req.nh.nlmsg_flags = NLM_F_REQUEST;
    req.ifi.ifi_family = AF_UNSPEC;
    req.ifi.ifi_index = (int)idx;
    req.ifi.ifi_flags = IFF_UP;
    req.ifi.ifi_change = IFF_UP;
    return nl_request(nl, &req.nh);
}

static int add_addr(int nl, unsigned idx, const uint8_t *ip, int prefix) {
    struct {
        struct nlmsghdr nh;
        struct ifaddrmsg ifa;
        char buf[64];
    } req;
    memset(&req, 0, sizeof(req));
    req.nh.nlmsg_len = NLMSG_LENGTH(sizeof(struct ifaddrmsg));
    req.nh.nlmsg_type = RTM_NEWADDR;
    req.nh.nlmsg_flags = NLM_F_REQUEST | NLM_F_CREATE | NLM_F_EXCL;
    req.ifa.ifa_family = AF_INET;
    req.ifa.ifa_prefixlen = (unsigned char)prefix;
    req.ifa.ifa_index = idx;
    struct rtattr *rta = (struct rtattr *)((char *)&req + NLMSG_ALIGN(req.nh.nlmsg_len));
    rta->rta_type = IFA_LOCAL; rta->rta_len = RTA_LENGTH(4);
    memcpy(RTA_DATA(rta), ip, 4);
    req.nh.nlmsg_len = NLMSG_ALIGN(req.nh.nlmsg_len) + rta->rta_len;
    rta = (struct rtattr *)((char *)&req + NLMSG_ALIGN(req.nh.nlmsg_len));
    rta->rta_type = IFA_ADDRESS; rta->rta_len = RTA_LENGTH(4);
    memcpy(RTA_DATA(rta), ip, 4);
    req.nh.nlmsg_len = NLMSG_ALIGN(req.nh.nlmsg_len) + rta->rta_len;
    return nl_request(nl, &req.nh);
}

static int add_default_route(int nl, unsigned idx, const uint8_t *gw) {
    struct {
        struct nlmsghdr nh;
        struct rtmsg rt;
        char buf[64];
    } req;
    memset(&req, 0, sizeof(req));
    req.nh.nlmsg_len = NLMSG_LENGTH(sizeof(struct rtmsg));
    req.nh.nlmsg_type = RTM_NEWROUTE;
    req.nh.nlmsg_flags = NLM_F_REQUEST | NLM_F_CREATE | NLM_F_EXCL;
    req.rt.rtm_family = AF_INET;
    req.rt.rtm_table = RT_TABLE_MAIN;
    req.rt.rtm_protocol = RTPROT_STATIC;
    req.rt.rtm_scope = RT_SCOPE_UNIVERSE;
    req.rt.rtm_type = RTN_UNICAST;
    req.rt.rtm_dst_len = 0;
    struct rtattr *rta = (struct rtattr *)((char *)&req + NLMSG_ALIGN(req.nh.nlmsg_len));
    rta->rta_type = RTA_GATEWAY; rta->rta_len = RTA_LENGTH(4);
    memcpy(RTA_DATA(rta), gw, 4);
    req.nh.nlmsg_len = NLMSG_ALIGN(req.nh.nlmsg_len) + rta->rta_len;
    rta = (struct rtattr *)((char *)&req + NLMSG_ALIGN(req.nh.nlmsg_len));
    rta->rta_type = RTA_OIF; rta->rta_len = RTA_LENGTH(4);
    unsigned oif = idx; memcpy(RTA_DATA(rta), &oif, 4);
    req.nh.nlmsg_len = NLMSG_ALIGN(req.nh.nlmsg_len) + rta->rta_len;
    return nl_request(nl, &req.nh);
}

/* Host route to a single /32 dst, preferred source = the probe call's own IPv4.
 * This pins the probe's ICMP echo (and its reply) to the probe's own WDS call
 * instead of the MM bearer's default route, so the modem's per-call RX counter
 * measures the downlink actually solicited by this probe. */
static int add_host_route(int nl, unsigned idx, const uint8_t *dst, const uint8_t *src) {
    struct {
        struct nlmsghdr nh;
        struct rtmsg rt;
        char buf[96];
    } req;
    memset(&req, 0, sizeof(req));
    req.nh.nlmsg_len = NLMSG_LENGTH(sizeof(struct rtmsg));
    req.nh.nlmsg_type = RTM_NEWROUTE;
    req.nh.nlmsg_flags = NLM_F_REQUEST | NLM_F_CREATE;
    req.rt.rtm_family = AF_INET;
    req.rt.rtm_table = RT_TABLE_MAIN;
    req.rt.rtm_protocol = RTPROT_STATIC;
    req.rt.rtm_scope = RT_SCOPE_UNIVERSE;
    req.rt.rtm_type = RTN_UNICAST;
    req.rt.rtm_dst_len = 32;
    struct rtattr *rta = (struct rtattr *)((char *)&req + NLMSG_ALIGN(req.nh.nlmsg_len));
    rta->rta_type = RTA_DST; rta->rta_len = RTA_LENGTH(4);
    memcpy(RTA_DATA(rta), dst, 4);
    req.nh.nlmsg_len = NLMSG_ALIGN(req.nh.nlmsg_len) + rta->rta_len;
    rta = (struct rtattr *)((char *)&req + NLMSG_ALIGN(req.nh.nlmsg_len));
    rta->rta_type = RTA_PREFSRC; rta->rta_len = RTA_LENGTH(4);
    memcpy(RTA_DATA(rta), src, 4);
    req.nh.nlmsg_len = NLMSG_ALIGN(req.nh.nlmsg_len) + rta->rta_len;
    rta = (struct rtattr *)((char *)&req + NLMSG_ALIGN(req.nh.nlmsg_len));
    rta->rta_type = RTA_OIF; rta->rta_len = RTA_LENGTH(4);
    unsigned oif = idx; memcpy(RTA_DATA(rta), &oif, 4);
    req.nh.nlmsg_len = NLMSG_ALIGN(req.nh.nlmsg_len) + rta->rta_len;
    return nl_request(nl, &req.nh);
}

static int configure_iface(unsigned mux) {
    char ifname[32];
    /* Native rmnet child name is not its QMAP mux ID. */
    (void)mux;
    snprintf(ifname, sizeof(ifname), "rmnet_data0");
    int nl = socket(AF_NETLINK, SOCK_RAW, NETLINK_ROUTE);
    if (nl < 0) { perror("netlink socket"); return -1; }
    struct sockaddr_nl sa = { .nl_family = AF_NETLINK };
    if (bind(nl, (struct sockaddr *)&sa, sizeof(sa)) < 0) { perror("netlink bind"); return -1; }

    unsigned idx = ifindex_by_name(nl, ifname);
    if (!idx) { fprintf(stderr, "interface %s not present (mux not up?)\n", ifname); return -1; }
    printf("configuring %s (ifindex %u)\n", ifname, idx);

    if (g_have_ipv4) {
        char ipstr[32]; ip_to_str(g_ipv4, ipstr);
        /* derive prefix from gateway being on the same /27-ish subnet: default to 30 unless settings give one.
           The modem hands a point-to-point style subnet; /30 is the safe minimal. Use 30. */
        int prefix = 30;
        if (add_addr(nl, idx, g_ipv4, prefix) == 0) printf("  added %s/%d on %s\n", ipstr, prefix, ifname);
        else printf("  add addr %s failed (may already exist)\n", ipstr);
    }
    if (if_up(nl, idx) == 0) printf("  %s set UP\n", ifname);
    if (g_have_gw) {
        char gwstr[32]; ip_to_str(g_gw, gwstr);
        if (add_default_route(nl, idx, g_gw) == 0) printf("  added default via %s dev %s\n", gwstr, ifname);
        else printf("  add default route via %s failed (may already exist)\n", gwstr);
    }
    close(nl);
    return 0;
}

/* Arm the downlink (APPS_WAN_CONS / EP5) ingress pipe on rmnet_data<mux>.
 * This issues RMNET_IOCTL_SET_INGRESS_DATA_FORMAT via the extended-ioctl path
 * (ipa_wwan_ioctl case RMNET_IOCTL_EXTENDED -> handle_ingress_format), which
 * calls ipa2_setup_sys_pipe with client=IPA_CLIENT_APPS_WAN_CONS and
 * notify=apps_ipa_packet_receive_notify — allocating EP5 and giving downlink a
 * place to land. Flags: raw-ip, no aggregation, no checksum-offload -> u.data=0
 * (mirrors the working egress config, which also uses hdr_len=4). */
static int do_ingress_format(unsigned mux) {
    const char *ifname = (mux == 0) ? "rmnet_ipa0" : "rmnet_data0";
    /* mux==0 (default) targets the PHYSICAL IPA device rmnet_ipa0, which owns
     * ndo_do_ioctl == ipa_wwan_ioctl (ipa_netdevs[0]). The rmnet_data<mux>
     * vchannels have no do_ioctl (rmnet_vnd_ops), so ioctl on them returns
     * -EOPNOTSUPP. handle_ingress_format() delivers RX to ipa_netdevs[0]
     * regardless, so arming on rmnet_ipa0 is the correct target. */
    (void)mux;
    int fd_ioctl = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd_ioctl < 0) { perror("ioctl socket"); return -1; }

    struct ifreq ifr;
    struct rmnet_ioctl_extended_s ext;
    memset(&ifr, 0, sizeof(ifr));
    strncpy(ifr.ifr_name, ifname, IFNAMSIZ - 1);
    memset(&ext, 0, sizeof(ext));
    ext.extended_ioctl = RMNET_IOCTL_SET_INGRESS_DATA_FORMAT;
    ext.u.data = 0;  /* raw-ip, no deagg, no checksum */
    ifr.ifr_data = (char *)&ext;

    printf("SET_INGRESS_DATA_FORMAT on %s (extended_ioctl=0x%x data=0x%x):\n",
           ifname, ext.extended_ioctl, ext.u.data);
    int rc = ioctl(fd_ioctl, RMNET_IOCTL_EXTENDED, &ifr);
    if (rc < 0) {
        printf("  ioctl failed: %s (errno=%d)\n", strerror(errno), errno);
        close(fd_ioctl);
        return -1;
    }
    printf("  ioctl OK — EP5/APPS_WAN_CONS ingress pipe armed\n");
    close(fd_ioctl);
    return 0;
}

static int do_run(const char *apn, unsigned mux) {
    /* Set the WDA link-layer format (raw-ip, no aggregation) before the call so
     * downlink frames are demuxed to the rmnet child correctly. */
    do_fmt();
    if (do_bind(mux) != 0) fprintf(stderr, "warn: bind returned non-zero, continuing\n");
    int rc = do_start(apn, 1);
    if (rc != 0) { fprintf(stderr, "start failed rc=%d\n", rc); return rc; }
    /* refresh settings to pick up final IPv4/gw/dns */
    do_settings();
    rc = configure_iface(mux);
    if (rc != 0) return rc;
    /* Arm the downlink ingress pipe (EP5/APPS_WAN_CONS) on the physical IPA dev.
     * OpenWrt skips this, leaving RX=+0. Target rmnet_ipa0 (arg 0) which owns
     * ipa_wwan_ioctl. */
    if (do_ingress_format(0) != 0)
        fprintf(stderr, "warn: ingress-format ioctl failed, downlink may be dead\n");
    return 0;
}

int main(int argc, char **argv) {
    /* line-buffer stdout: if the probe wedges on a QMI recv and is killed by
     * the alarm(), everything printed up to that point still reaches the log. */
    setvbuf(stdout, NULL, _IOLBF, 0);
    fd = socket(AF_QIPCRTR, SOCK_DGRAM, 0);
    if (fd < 0) { perror("qrtr socket"); return 1; }
    struct sockaddr_qrtr sa = { .sq_family = AF_QIPCRTR, .sq_node = 0, .sq_port = 0 };
    /* Non-fatal: qrtr assigns the local port on first sendto if this bind
     * reports EINVAL before qrtr-ns has fully registered the local node. */
    if (bind(fd, (struct sockaddr *)&sa, sizeof(sa)) < 0)
        fprintf(stderr, "qrtr bind: %s (continuing)\n", strerror(errno));
    if (lookup_svc(QMI_SVC_WDS, &wds_node, &wds_port) < 0) { printf("WDS service not found\n"); return 1; }
    printf("WDS @ %d:%d\n", wds_node, wds_port);
    /* NOTE: no CTL client allocation is needed — this modem's raw-QMI WDS
     * endpoint accepts the Bind with the correct TLVs (endpoint_type=4,
     * client_type=1) without a pre-allocated client id, and looking up the CTL
     * service (id 0) via qrtr blocks indefinitely because CTL is not in the
     * name-server lookup list. */

    if (argc < 2) { printf("usage: %s --run <apn> [mux] | bind <mux> | start <apn> [prof] | stop | settings | fmt\n", argv[0]); return 1; }
    if (!strcmp(argv[1], "--run")) {
        const char *apn = argc > 2 ? argv[2] : "internet";
        unsigned mux = argc > 3 ? (unsigned)strtoul(argv[3], NULL, 0) : 1;
        return do_run(apn, mux);
    }
    if (!strcmp(argv[1], "bind")) return do_bind((unsigned)strtoul(argc > 2 ? argv[2] : "1", NULL, 0));
    if (!strcmp(argv[1], "start")) return do_start(argc > 2 ? argv[2] : "", (unsigned)strtoul(argc > 3 ? argv[3] : "1", NULL, 0));
    if (!strcmp(argv[1], "stop")) return do_stop();
    if (!strcmp(argv[1], "settings")) return do_settings();
    if (!strcmp(argv[1], "fmt")) return do_fmt();
    if (!strcmp(argv[1], "ingress")) return do_ingress_format((unsigned)strtoul(argc > 2 ? argv[2] : "0", NULL, 0));
    if (!strcmp(argv[1], "pktstats")) return do_pktstats();
    if (!strcmp(argv[1], "probe")) {
        const char *apn = argc > 2 ? argv[2] : "internet";
        unsigned mux = argc > 3 ? (unsigned)strtoul(argv[3], NULL, 0) : 1;
        const char *dsts = argc > 4 ? argv[4] : "157.248.128.10";
        uint8_t d[4]; unsigned o[4];
        if (sscanf(dsts, "%u.%u.%u.%u", &o[0], &o[1], &o[2], &o[3]) != 4) {
            fprintf(stderr, "bad dst ip '%s'\n", dsts); return 1;
        }
        for (int i = 0; i < 4; i++) d[i] = (uint8_t)o[i];
        return do_probe(apn, mux, d);
    }
    printf("unknown command\n");
    return 1;
}
