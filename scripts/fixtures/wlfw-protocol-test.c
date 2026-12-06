/* Host-only WLFW peer: exercise the real bring_up/upload wire path. */
#include <sys/socket.h>
#include <stdint.h>
#include <assert.h>
static ssize_t peer_sendto(int, const void *, size_t, int, const struct sockaddr *, socklen_t);
static ssize_t peer_recvfrom(int, void *, size_t, int, struct sockaddr *, socklen_t *);
#define sendto peer_sendto
#define recvfrom peer_recvfrom
#define main daemon_main
#include "../../tools/wayne-wlfw.c"
#undef main
#undef sendto
#undef recvfrom

static uint8_t reply[1024];
static size_t reply_len;
static const char *testcase;
static int downloads, reports, macs;
static const char build[] = "QC_IMAGE_VERSION_STRING=WLAN.HL.1.0.1.c2-00538-QCAHLSWMTPLZ-1.214870.1";

static ssize_t peer_sendto(int fd, const void *data, size_t size, int flags,
                          const struct sockaddr *addr, socklen_t alen)
{
    const uint8_t *msg = data, *end, *payload;
    uint16_t id = msg[3] | msg[4] << 8, len;
    uint8_t result[4] = {0};
    uint32_t chip[2] = {0x140, 0x4002};
    uint64_t status = !strcmp(testcase, "already-ready") ? 7 : 4;
    size_t off = 7;
    (void)fd; (void)flags; (void)addr; (void)alen;
    memcpy(reply, msg, 7); reply[0] = QMI_RESP;
    if (id == WLFW_BDF_DOWNLOAD || id == WLFW_CAL_DOWNLOAD) {
        end = get_tlv(msg, size, 0x14, &len);
        assert(end && len == 1);
        payload = get_tlv(msg, size, 0x13, &len);
        assert(payload && len >= 2);
        assert((unsigned)(payload[0] | payload[1] << 8) == (unsigned)len - 2);
        downloads++;
        if ((!strcmp(testcase, "intermediate") && !*end) ||
            (strcmp(testcase, "success") && *end)) {
            result[0] = 1; result[2] = !strcmp(testcase, "internal") ? 3 : 1;
        }
        if (!strcmp(testcase, "bad-result") && *end) result[0] = 2;
        if (!strcmp(testcase, "bad-error-high") && *end) result[3] = 1;
        if (!strcmp(testcase, "missing-result") && *end) {
            reply_len = 7; return size;
        }
    }
    off += put_tlv(reply + off, 2, result, 4);
    if (id == WLFW_IND_REGISTER) off += put_tlv(reply + off, 0x10, &status, 8);
    if (id == WLFW_CAP) {
        if (!strcmp(testcase, "unknown-chip")) chip[0]++;
        if (!strcmp(testcase, "unknown-family")) chip[1]++;
        off += put_tlv(reply + off, 0x10, chip, sizeof(chip));
        const char *fw = !strcmp(testcase, "unknown-build") ? "UNKNOWN" : build;
        off += put_tlv(reply + off, 0x14, fw, strlen(fw));
        fw_mem_ready = 1; /* Avoid wall-clock waiting in this host-only peer. */
    }
    if (id == WLFW_CAL_REPORT) reports++;
    if (id == WLFW_MAC_ADDR) macs++;
    reply[5] = (off - 7) & 255; reply[6] = (off - 7) >> 8;
    reply_len = off;
    return size;
}

static ssize_t peer_recvfrom(int fd, void *buf, size_t size, int flags,
                            struct sockaddr *addr, socklen_t *alen)
{
    (void)fd; (void)flags;
    assert(size >= reply_len);
    memcpy(buf, reply, reply_len);
    memcpy(addr, &srv, sizeof(srv)); *alen = sizeof(srv);
    return reply_len;
}

int main(int argc, char **argv)
{
    assert(argc == 3);
    testcase = argv[1];
    sock = -1; srv_up = 1;
    srv.sq_family = AF_QIPCRTR; srv.sq_port = 89;
    int rc = bring_up(argv[2], "02:00:00:00:00:01");
    int warm = !strcmp(testcase, "already-ready");
    int expect_ok = warm || !strcmp(testcase,"legacy-final") || !strcmp(testcase,"success");
    assert((rc == 0) == expect_ok);
    assert((reports == 1 && macs == 1) == (expect_ok && !warm));
    if (warm) assert(downloads == 0 && reports == 0 && macs == 0);
    else if (expect_ok) assert(downloads == 4);
    printf("PASS %s downloads=%d reports=%d macs=%d\n", testcase, downloads, reports, macs);
    return 0;
}
