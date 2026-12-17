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
static unsigned char sent_msg[1024];
static unsigned int sent_len;
int qrtr_open(int port) { return 42; }
void qrtr_close(int sock) { }
int qrtr_new_lookup(int s, uint32_t svc, uint16_t ver, uint16_t inst) { return 0; }
int qrtr_poll(int sock, unsigned int ms) { return received < 2; }
int qrtr_sendto(int s, uint32_t n, uint32_t p, const void *d, unsigned int len)
{ ++sent; if (len <= sizeof(sent_msg)) { memcpy(sent_msg, d, len); sent_len = len; } return len; }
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
    if (argc < 3) return 2;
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
        /* args: uim-activate [extras...] --quiet */
        char *args[16] = {"uim-activate", NULL};
        int nargs = 1, n = 3;
        if (n + 1 < argc && !strcmp(argv[n], "--state-file")) {
            args[nargs++] = argv[n];
            args[nargs++] = argv[n + 1];
            n += 2;
        }
        if (n < argc && !strcmp(argv[n], "--slot")) {
            args[nargs++] = argv[n];
            args[nargs++] = argv[n + 1];
            n += 2;
        }
        if (n < argc && !strcmp(argv[n], "--aid")) {
            args[nargs++] = argv[n];
            args[nargs++] = argv[n + 1];
            n += 2;
        }
        args[nargs++] = "--quiet";
        int rc = helper_main(nargs, args);
        printf("%d %d ", rc, sent);
        for (unsigned int k = 0; k < sent_len; ++k) printf("%02x", sent_msg[k]);
        printf("\n");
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

    def run_mode(self, mode, data=None, *extra):
        args = [str(self.binary), mode]
        if data is not None:
            args.append(data.hex())
        args.extend(extra)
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

    def _ok(self):
        """A full QMI response frame the parser accepts: primary-GW success."""
        success = bytes.fromhex("02 04 00 00 00 00 00")
        return struct.pack("<BHHH", 2, 1, 0x38, len(success)) + success

    def test_request_default_matches_slot1_aid(self):
        # Default (no args) must produce slot 1 + the historical default AID.
        hex_ = self.run_mode("response", self._ok())
        rc, sent, msg = hex_.split(" ", 2)
        self.assertEqual(rc, "0")
        self.assertEqual(sent, "1")
        payload = bytes.fromhex(msg)[7:]
        fields = {}
        while payload:
            tag, size = struct.unpack_from("<BH", payload)
            fields[tag] = payload[3:3+size]
            payload = payload[3+size:]
        slot, aid_len = fields[0x10][:2]
        self.assertEqual(slot, 1)
        self.assertEqual(aid_len, 16)
        self.assertEqual(fields[0x10][2:].hex().upper(), "A0000000871002FF86110489FFFFFFFF")

    def test_state_file_overrides_slot_and_aid(self):
        # /etc/wayne-sim-slot written by the telemetry backend must drive the
        # no-arg boot/path activation to slot 2.
        with tempfile.NamedTemporaryFile("w", suffix=".slot", delete=False) as f:
            f.write("slot=2\naid=A0000000871002FF86110489FFFFFFFF\n")
            path = f.name
        try:
            hex_ = self.run_mode("response", self._ok(),
                                  "--state-file", path)
            rc, sent, msg = hex_.split(" ", 2)
            payload = bytes.fromhex(msg)[7:]
            fields = {}
            while payload:
                tag, size = struct.unpack_from("<BH", payload)
                fields[tag] = payload[3:3+size]
                payload = payload[3+size:]
            slot, aid_len = fields[0x10][:2]
            self.assertEqual(slot, 2)
            self.assertEqual(aid_len, 16)
            self.assertEqual(fields[0x10][2:].hex().upper(), "A0000000871002FF86110489FFFFFFFF")
        finally:
            os.unlink(path)

    def test_explicit_args_override_state_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".slot", delete=False) as f:
            f.write("slot=2\naid=A0000000871002FF86110489FFFFFFFF\n")
            path = f.name
        try:
            # --slot 1 must win over the state file's slot 2.
            hex_ = self.run_mode("response", self._ok(),
                                  "--state-file", path, "--slot", "1")
            rc, sent, msg = hex_.split(" ", 2)
            payload = bytes.fromhex(msg)[7:]
            fields = {}
            while payload:
                tag, size = struct.unpack_from("<BH", payload)
                fields[tag] = payload[3:3+size]
                payload = payload[3+size:]
            slot, aid_len = fields[0x10][:2]
            self.assertEqual(slot, 1)
        finally:
            os.unlink(path)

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
        self.assertTrue(self.run_mode("response", good).startswith("0 1"))
        for bad in (struct.pack("<BHHH", 4, 1, 0x38, len(success)) + success,
                    struct.pack("<BHHH", 2, 1, 0x38, len(success)+1) + success,
                    good + b"\x00"):
            with self.subTest(frame=bad.hex()):
                self.assertFalse(self.run_mode("response", bad).startswith("0 1"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
