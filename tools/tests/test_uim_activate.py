#!/usr/bin/env python3
"""Host-only QMI wire regressions; transport stubs never open a socket.

Contract: libqmi 1.34.0 data/qmi-service-uim.json (0x0038) and
src/libqmi-glib/qmi-message.c struct tlv (uint8 type, uint16 LE length).
"""
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "wayne-uim-activate.c"
HEADER = r"""
#include <stdint.h>
#include <linux/qrtr.h>
int qrtr_open(int);
void qrtr_close(int);
int qrtr_new_lookup(int, uint32_t, uint16_t, uint16_t);
int qrtr_poll(int, unsigned int);
int qrtr_recvfrom(int, void *, unsigned int, uint32_t *, uint32_t *);
int qrtr_sendto(int, uint32_t, uint32_t, const void *, unsigned int);
"""
HARNESS = r"""
#define main helper_main
#include "SOURCE"
#undef main
static unsigned char reply[1024];
static unsigned int reply_len;
static int received, sent;
int qrtr_open(int port) { return 42; }
void qrtr_close(int sock) { }
int qrtr_new_lookup(int s, uint32_t svc, uint16_t ver, uint16_t inst) { return 0; }
int qrtr_poll(int sock, unsigned int ms) { return received < 2; }
int qrtr_sendto(int s, uint32_t n, uint32_t p, const void *d, unsigned int len)
{ ++sent; return len; }
int qrtr_recvfrom(int s, void *buf, unsigned int len, uint32_t *n, uint32_t *p)
{
    *n = 9;
    if (received++ == 0) {
        struct qrtr_ctrl_pkt cp = {0};
        cp.cmd = htole32(QRTR_TYPE_NEW_SERVER);
        cp.server.service = htole32(UIM_SERVICE);
        cp.server.node = htole32(9);
        cp.server.port = htole32(42);
        *p = QRTR_PORT_CTRL;
        memcpy(buf, &cp, sizeof(cp));
        return sizeof(cp);
    }
    *p = 42;
    memcpy(buf, reply, reply_len);
    return reply_len;
}
int main(int argc, char **argv)
{
    if (argc < 2) return 2;
    if (!strcmp(argv[1], "request")) {
        uint8_t out[128];
        int len = build_request(out, sizeof(out), 0x1234);
        for (int i = 0; i < len; ++i) printf("%02x", out[i]);
        puts("");
        return 0;
    }
    if (!strcmp(argv[1], "small-buffer")) {
        uint8_t out[8];
        printf("%d\n", build_request(out, sizeof(out), 1));
        return 0;
    }
    if (argc != 3) return 2;
    size_t len = strlen(argv[2]) / 2;
    if (len > sizeof(reply)) return 2;
    for (size_t i = 0; i < len; ++i) {
        unsigned int byte;
        if (sscanf(argv[2] + 2*i, "%2x", &byte) != 1) return 2;
        reply[i] = byte;
    }
    if (!strcmp(argv[1], "result")) {
        uint16_t error = 0;
        int rc = parse_result_tlv(reply, len, &error);
        printf("%d %u\n", rc, error);
    } else {
        reply_len = len;
        char *args[] = {"uim-activate", "--quiet", NULL};
        int rc = helper_main(2, args);
        printf("%d %d\n", rc, sent);
    }
    return 0;
}
"""


class UimWireTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="uim-wire-", dir=os.environ.get("TMPDIR"))
        root = Path(cls.tmp.name)
        (root / "libqrtr.h").write_text(HEADER)
        (root / "harness.c").write_text(HARNESS.replace("SOURCE", str(SOURCE)))
        cls.binary = root / "harness"
        subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-Wall", "-Wextra",
                        "-Werror", "-Wno-unused-parameter", "-g",
                        *os.environ.get("UIM_TEST_CFLAGS", "").split(),
                        "-I", str(root), str(root / "harness.c"), "-o", str(cls.binary)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_mode(self, mode, data=None):
        args = [str(self.binary), mode]
        if data is not None:
            args.append(data.hex())
        return subprocess.run(args, text=True, capture_output=True, check=True, timeout=3).stdout.strip()

    def test_request_matches_upstream_tlv_contract(self):
        request = bytes.fromhex(self.run_mode("request"))
        kind, txn, msg, length = struct.unpack_from("<BHHH", request)
        self.assertEqual((kind, txn, msg, length), (0, 0x1234, 0x38, len(request)-7))
        payload = request[7:]
        fields = {}
        while payload:
            self.assertGreaterEqual(len(payload), 3)
            tag, size = struct.unpack_from("<BH", payload)
            self.assertGreaterEqual(len(payload), 3+size, "QMI TLV length must be uint16 LE")
            fields[tag] = payload[3:3+size]
            payload = payload[3+size:]
        self.assertEqual(set(fields), {1, 0x10})
        self.assertEqual(fields[1], b"\x00\x01")  # primary GW (uint8), activate
        slot, aid_len = fields[0x10][:2]
        self.assertEqual(slot, 1)
        self.assertEqual(aid_len, len(fields[0x10][2:]))
        self.assertGreater(aid_len, 0)

    def test_small_output_buffer_refused(self):
        self.assertEqual(self.run_mode("small-buffer"), "-1")

    def test_standard_success(self):
        self.assertEqual(self.run_mode("result", bytes.fromhex("02 04 00 00 00 00 00")), "0 0")

    def test_invalid_argument_is_48_not_12288(self):
        self.assertEqual(self.run_mode("result", bytes.fromhex("02 04 00 01 00 30 00")), "-1 48")

    def test_real_12288_stays_12288(self):
        self.assertEqual(self.run_mode("result", bytes.fromhex("02 04 00 01 00 00 30")), "-1 12288")

    def test_unknown_tlv_uses_full_uint16_length(self):
        prefix = struct.pack("<BH", 0x80, 256) + bytes(256)
        result = bytes.fromhex("02 04 00 01 00 30 00")
        self.assertEqual(self.run_mode("result", prefix + result), "-1 48")

    def test_truncated_or_missing_result_refused(self):
        for payload in (b"", b"\x02", b"\x02\x04", bytes.fromhex("02 04 00 00 00 00"),
                        bytes.fromhex("02 05 00 00 00 00 00"), bytes.fromhex("80 02 00 00")):
            with self.subTest(payload=payload.hex()):
                self.assertEqual(self.run_mode("result", payload), "-1 65535")

    def test_response_frame_validated_before_result(self):
        success = bytes.fromhex("02 04 00 00 00 00 00")
        good = struct.pack("<BHHH", 2, 1, 0x38, len(success)) + success
        self.assertEqual(self.run_mode("response", good), "0 1")
        for bad in (struct.pack("<BHHH", 4, 1, 0x38, len(success)) + success,
                    struct.pack("<BHHH", 2, 1, 0x38, len(success)+1) + success,
                    good + b"\x00"):
            with self.subTest(frame=bad.hex()):
                self.assertNotEqual(self.run_mode("response", bad), "0 1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
