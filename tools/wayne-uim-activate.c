// SPDX-License-Identifier: GPL-2.0-only
/*
 * wayne-uim-activate.c - activate the UIM primary-GW provisioning session
 *                        on the wayne (Mi 6X / sdm660) modem over QRTR.
 *
 * Static musl aarch64, zero runtime deps (raw libqrtr, no glib/libqmi-glib).
 * Same build philosophy as rmtfs / wayne-diagd: link everything static so it
 * drops onto any aarch64 OpenWrt rootfs.
 *
 * This sends a provisioning-state change, not a read-only diagnostic. Its
 * ability to resolve the observed registration failure is not established.
 * Upstream qmicli 1.34.0 also sends this message directly; it has no SIM
 * power-off preamble in the change-provisioning-session path.
 *
 * WIRE FORMAT (libqmi 1.34.0 data/qmi-service-uim.json and qmi-message.c)
 *   qmi_header { type=0(req), txn_id, msg_id=0x0038, msg_len }   (LE, packed)
 *   Every TLV header is { type:uint8, length:uint16 LE }.
 *   TLV 0x01 Session Change : [session_type=0x00 primary-gw][activate=0x01]
 *   TLV 0x10 App Information: [slot=0x01][aid_len:uint8][aid bytes]
 * SessionType is uint8 on the wire (PrimaryGWProvisioning = 0).
 *
 * QMI SERVICE: UIM = 0x0B. Service node/port discovered via QRTR name-service
 * lookup (qrtr_new_lookup -> QRTR_TYPE_NEW_SERVER), same as rmtfs.
 *
 * TXN: QMI-over-QRTR uses the 2-byte-txn qmi_header (raw libqrtr layout),
 * which is what the modem's qrtr UIM endpoint speaks.
 *
 * Usage: wayne-uim-activate [--slot N] [--aid AA:BB:...] [--state-file PATH] [-q|--quiet]
 *   Default slot 1 with the compile-time default AID, so a fresh device is
 *   unchanged. When the state file exists it supplies slot+AID, which a
 *   successful SIM switch persists (see /etc/wayne-sim-slot). Explicit
 *   --slot/--aid override the state file.
 *   Exit 0 = modem accepted the activation; non-zero = failure.
 *   Run once at modem bring-up, before ModemManager/data bring-up.
 */

#include <ctype.h>
#include <endian.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "libqrtr.h"

#define UIM_SERVICE                       0x0B
#define UIM_VERSION                       0
#define UIM_INSTANCE                      0
#define QMI_MSG_CHANGE_PROVISIONING_SESSION 0x0038
#define WAYNE_UIM_SLOT                    0x01
#define QMI_TYPE_REQUEST                  0x00
#define QMI_TYPE_RESPONSE                 0x02

/* Persisted data-SIM target, written by the telemetry backend on a successful
 * switch so the boot/recovery provisioning path re-activates the same slot
 * instead of the compile-time slot 1. Format: key=value lines. */
#define SIM_STATE_FILE                    "/etc/wayne-sim-slot"

/*
 * Historical USIM application AID; not dynamically verified against the
 * currently inserted card. Get the current value from
 * `qmicli -d qrtr://0 --uim-get-card-status` -> Application[N] "Application ID".
 * TODO: read the AID dynamically from GetCardStatus (0x002F) instead of
 * hardcoding, so a SIM swap does not need a rebuild.
 */
static const uint8_t WAYNE_UIM_AID[] = {
    0xA0, 0x00, 0x00, 0x00, 0x87, 0x10, 0x02, 0xFF,
    0x86, 0x11, 0x04, 0x89, 0xFF, 0xFF, 0xFF, 0xFF,
};
#define WAYNE_UIM_AID_LEN  (sizeof(WAYNE_UIM_AID))
#define AID_MAX_LEN         32

/*
 * Parse an AID string into bytes. Accepts both colon-separated hex
 * ("A0:00:...:00") and contiguous hex ("A000...00"); colons, spaces and
 * hyphens are ignored. Returns 0 and fills out/out_len on success, -1 on
 * invalid characters, odd nibble count, or an over-long AID.
 */
static int parse_aid_hex(const char *s, uint8_t *out, size_t out_max, size_t *out_len)
{
	size_t n = 0;
	int hi = -1;

	for (const char *p = s; *p; p++) {
		int c = (unsigned char)*p;
		int v;

		if (c == ':' || c == ' ' || c == '\t' || c == '-')
			continue;
		if (c >= '0' && c <= '9')
			v = c - '0';
		else if (c >= 'a' && c <= 'f')
			v = c - 'a' + 10;
		else if (c >= 'A' && c <= 'F')
			v = c - 'A' + 10;
		else
			return -1;

		if (hi < 0) {
			hi = v;
		} else {
			if (n >= out_max)
				return -1;
			out[n++] = (uint8_t)((hi << 4) | v);
			hi = -1;
		}
	}
	if (hi >= 0 || n == 0)
		return -1;
	*out_len = n;
	return 0;
}

/*
 * Read slot+AID from a SIM state file (key=value lines: "slot=N" and
 * "aid=..."). Returns 1 and fills *slot/out/out_len when a valid slot+aid
 * pair is present; returns 0 when the file is absent or malformed (caller
 * falls back to its default).
 */
static int read_sim_state(const char *path, int *slot, uint8_t *out,
                          size_t out_max, size_t *out_len)
{
	FILE *fp = fopen(path, "r");
	int got_slot = 0, got_aid = 0;
	int sl = 0;
	char line[256];

	if (!fp)
		return 0;

	while (fgets(line, sizeof(line), fp)) {
		char *eq, *key, *val, *end;
		long v;
		size_t len;

		line[strcspn(line, "\r\n")] = '\0';
		eq = strchr(line, '=');
		if (!eq)
			continue;
		*eq = '\0';
		key = line;
		val = eq + 1;
		while (*key == ' ' || *key == '\t')
			key++;
		end = key + strlen(key);
		while (end > key && (end[-1] == ' ' || end[-1] == '\t'))
			*--end = '\0';

		if (!strcmp(key, "slot")) {
			v = strtol(val, &end, 10);
			if (end != val && v >= 1 && v <= 255) {
				sl = (int)v;
				got_slot = 1;
			}
		} else if (!strcmp(key, "aid")) {
			if (parse_aid_hex(val, out, out_max, &len) == 0 && len > 0) {
				*out_len = len;
				got_aid = 1;
			}
		}
	}
	fclose(fp);

	if (got_slot && got_aid) {
		*slot = sl;
		return 1;
	}
	return 0;
}


#define LOOKUP_TIMEOUT_MS   10000   /* wait up to 10s for the UIM server */
#define REPLY_TIMEOUT_MS    15000   /* wait up to 15s for the QMI reply */
#define POLL_STEP_MS        200

/* QMI-over-QRTR wire header (raw libqrtr layout), little-endian, packed. */
struct __attribute__((packed)) qmi_header {
	uint8_t  type;
	uint16_t txn_id;
	uint16_t msg_id;
	uint16_t msg_len;
};

/* qrtr_ctrl_pkt is from libqrtr.h; server.{service,instance,node,port} are LE. */

/* Resolved target slot/AID. Defaults to the compile-time slot 1 / default
 * AID (below), so a fresh device behaves exactly as before. main() overrides
 * these from the state file and/or --slot/--aid. */
static int g_slot = WAYNE_UIM_SLOT;
static uint8_t g_aid[AID_MAX_LEN] = {
	0xA0, 0x00, 0x00, 0x00, 0x87, 0x10, 0x02, 0xFF,
	0x86, 0x11, 0x04, 0x89, 0xFF, 0xFF, 0xFF, 0xFF,
};
static size_t g_aid_len = WAYNE_UIM_AID_LEN;

static int g_verbose = 1;
#define LOG(...)  do { if (g_verbose) { fprintf(stderr, "[uim-activate] " __VA_ARGS__); fputc('\n', stderr); } } while (0)
#define ERR(...)  do { fprintf(stderr, "wayne-uim-activate: error: " __VA_ARGS__); fputc('\n', stderr); } while (0)

/*
 * Discover the UIM service's node/port via the QRTR name service.
 * Returns 0 and fills node/port outputs on success, -1 on timeout/not found.
 */
static int find_uim_server(int sock, uint32_t *out_node, uint32_t *out_port)
{
	int waited_ms = 0;

	if (qrtr_new_lookup(sock, UIM_SERVICE, UIM_VERSION, UIM_INSTANCE) < 0) {
		ERR("qrtr_new_lookup(UIM) failed");
		return -1;
	}

	while (waited_ms < LOOKUP_TIMEOUT_MS) {
		char buf[512];
		uint32_t src_node, src_port;
		int n;

		if (qrtr_poll(sock, POLL_STEP_MS) <= 0) {
			waited_ms += POLL_STEP_MS;
			continue;
		}

		n = qrtr_recvfrom(sock, buf, sizeof(buf), &src_node, &src_port);
		if (n <= 0) {
			waited_ms += POLL_STEP_MS;
			continue;
		}

		/* Name-service control packets arrive from QRTR_PORT_CTRL. */
		if (src_port != QRTR_PORT_CTRL)
			continue;

		struct qrtr_ctrl_pkt *cp = (struct qrtr_ctrl_pkt *)buf;
		if ((size_t)n < sizeof(*cp))
			continue;

		uint32_t cmd = le32toh(cp->cmd);
		if (cmd != QRTR_TYPE_NEW_SERVER)
			continue;

		uint32_t svc = le32toh(cp->server.service);
		if (svc != UIM_SERVICE)
			continue;

		*out_node = le32toh(cp->server.node);
		*out_port = le32toh(cp->server.port);
		LOG("found UIM service at node %u port %u", *out_node, *out_port);
		return 0;
	}

	ERR("timed out waiting for UIM service (0x0B) to appear");
	return -1;
}

/*
 * Build the ChangeProvisioningSession (0x0038) request into out[].
 * Returns the total message size (qmi_header + payload), or -1.
 * TLV 0x01 {session_type, activate}, TLV 0x10 {slot, aid_len, aid bytes}.
 */
static int build_request(uint8_t *out, size_t out_sz, uint16_t txn_id)
{
	struct qmi_header hdr;
	uint8_t payload[3 + 3 + 2 + AID_MAX_LEN];
	int plen = 0;

	/* TLV 0x01 'Session Change': primary-GW provisioning, activate = 1 */
	payload[plen++] = 0x01;             /* TLV type          */
	payload[plen++] = 0x02;             /* TLV length, low   */
	payload[plen++] = 0x00;             /* TLV length, high  */
	payload[plen++] = 0x00;             /* session_type = 0  (primary-gw) */
	payload[plen++] = 0x01;             /* activate     = 1              */

	/* TLV 0x10 'Application Information': slot + AID. */
	payload[plen++] = 0x10;                          /* TLV type   */
	payload[plen++] = (uint8_t)(2 + g_aid_len);      /* TLV length: slot + aid_len + AID */
	payload[plen++] = 0x00;                          /* length high byte */
	payload[plen++] = (uint8_t)g_slot;               /* slot       */
	payload[plen++] = (uint8_t)g_aid_len;            /* AID length */
	memcpy(payload + plen, g_aid, g_aid_len);
	plen += g_aid_len;

	if ((size_t)(sizeof(hdr) + plen) > out_sz) {
		ERR("output buffer too small");
		return -1;
	}

	memset(&hdr, 0, sizeof(hdr));
	hdr.type    = QMI_TYPE_REQUEST;
	hdr.txn_id  = htole16(txn_id);
	hdr.msg_id  = htole16(QMI_MSG_CHANGE_PROVISIONING_SESSION);
	hdr.msg_len = htole16((uint16_t)plen);

	memcpy(out, &hdr, sizeof(hdr));
	memcpy(out + sizeof(hdr), payload, plen);

	return (int)(sizeof(hdr) + plen);
}

/*
 * Parse the QMI 'Result' TLV (type 0x02) from a response payload.
 * Standard QMI result: [status:uint16 LE][error:uint16 LE]; status 0 = OK.
 * Returns 0 if the modem reported success, -1 otherwise (fills *qmi_err).
 */
static int parse_result_tlv(const uint8_t *payload, int payload_len, uint16_t *qmi_err)
{
	int i = 0;

	*qmi_err = 0xffff;
	while (i + 3 <= payload_len) {
		uint8_t  type = payload[i];
		uint16_t len = (uint16_t)payload[i + 1] |
		               ((uint16_t)payload[i + 2] << 8);
		int      hdr  = 3;
		if (len > payload_len - i - hdr)
			return -1;

		if (type == 0x02) {
			if (len != 4)
				return -1;
			const uint8_t *value = payload + i + hdr;
			uint16_t status = (uint16_t)value[0] | ((uint16_t)value[1] << 8);
			uint16_t error  = (uint16_t)value[2] | ((uint16_t)value[3] << 8);
			*qmi_err = error;
			return (status == 0) ? 0 : -1;
		}

		i += hdr + len;
	}

	*qmi_err = 0xffff;
	return -1;
}

int main(int argc, char **argv)
{
	int sock;
	uint32_t uim_node = 0, uim_port = 0;
	uint8_t msg[sizeof(struct qmi_header) + 3 + 3 + 2 + AID_MAX_LEN];
	int msg_len;
	uint16_t txn_id = 1;
	int waited_ms = 0;
	int rc = 1;
	const char *state_path = SIM_STATE_FILE;
	int i;

	/* Parse arguments: --slot N, --aid AA:BB:..., --state-file PATH,
	 * -q/--quiet. Unknown options are treated as a usage error. */
	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "-q") || !strcmp(argv[i], "--quiet")) {
			g_verbose = 0;
		} else if (!strcmp(argv[i], "--slot") && i + 1 < argc) {
			char *end;
			long v = strtol(argv[++i], &end, 10);
			if (end == argv[i] || v < 1 || v > 255 || *end) {
				ERR("invalid --slot '%s'", argv[i]);
				return 2;
			}
			g_slot = (int)v;
		} else if (!strcmp(argv[i], "--aid") && i + 1 < argc) {
			uint8_t aid[AID_MAX_LEN];
			size_t len;
			if (parse_aid_hex(argv[++i], aid, sizeof(aid), &len) != 0) {
				ERR("invalid --aid '%s'", argv[i]);
				return 2;
			}
			memcpy(g_aid, aid, len);
			g_aid_len = len;
		} else if (!strcmp(argv[i], "--state-file") && i + 1 < argc) {
			state_path = argv[++i];
		} else {
			ERR("unknown option '%s'", argv[i]);
			return 2;
		}
	}

	/* Load the persisted data-SIM target (if any). Explicit --slot/--aid
	 * were applied above and take precedence. */
	{
		uint8_t aid[AID_MAX_LEN];
		size_t len;
		int slot;

		if (read_sim_state(state_path, &slot, aid, sizeof(aid), &len)) {
			/* Only honor the state when no explicit slot/AID was given. */
			int explicit_slot = 0, explicit_aid = 0;
			for (int j = 1; j < argc; j++) {
				if (!strcmp(argv[j], "--slot"))
					explicit_slot = 1;
				if (!strcmp(argv[j], "--aid"))
					explicit_aid = 1;
			}
			if (!explicit_slot)
				g_slot = slot;
			if (!explicit_aid) {
				memcpy(g_aid, aid, len);
				g_aid_len = len;
			}
		}
	}

	sock = qrtr_open(0);   /* rport 0 = ephemeral client port */
	if (sock < 0) {
		ERR("qrtr_open failed");
		return 2;
	}

	if (find_uim_server(sock, &uim_node, &uim_port) < 0) {
		qrtr_close(sock);
		return 3;
	}

	msg_len = build_request(msg, sizeof(msg), txn_id);
	if (msg_len < 0) {
		qrtr_close(sock);
		return 4;
	}

	LOG("sending ChangeProvisioningSession (0x0038) primary-gw activate=1 slot=%d, txn=%u",
	    g_slot, txn_id);

	if (qrtr_sendto(sock, uim_node, uim_port, msg, msg_len) < 0) {
		ERR("qrtr_sendto failed");
		qrtr_close(sock);
		return 5;
	}

	/* Wait for the QMI response from the UIM server. */
	while (waited_ms < REPLY_TIMEOUT_MS) {
		char rbuf[1024];
		uint32_t src_node, src_port;
		int n;

		if (qrtr_poll(sock, POLL_STEP_MS) <= 0) {
			waited_ms += POLL_STEP_MS;
			continue;
		}

		n = qrtr_recvfrom(sock, rbuf, sizeof(rbuf), &src_node, &src_port);
		if (n <= 0) {
			waited_ms += POLL_STEP_MS;
			continue;
		}

		if (src_node != uim_node || src_port != uim_port)
			continue;   /* not from the UIM server */

		if ((size_t)n < sizeof(struct qmi_header))
			continue;

		struct qmi_header *rh = (struct qmi_header *)rbuf;
		if (rh->type != QMI_TYPE_RESPONSE ||
		    le16toh(rh->msg_len) != (size_t)n - sizeof(*rh))
			continue;
		if (le16toh(rh->msg_id) != QMI_MSG_CHANGE_PROVISIONING_SESSION)
			continue;
		if (le16toh(rh->txn_id) != txn_id)
			continue;

		uint8_t *payload = (uint8_t *)(rbuf) + sizeof(struct qmi_header);
		int      plen    = le16toh(rh->msg_len);
		uint16_t qmi_err = 0;

		if (parse_result_tlv(payload, plen, &qmi_err) == 0) {
			LOG("SUCCESS: modem accepted provisioning session activation");
			rc = 0;
		} else {
			ERR("modem REJECTED activation (QMI error %u)", qmi_err);
			rc = 7;
		}
		break;
	}

	if (rc == 1 && waited_ms >= REPLY_TIMEOUT_MS)
		ERR("timed out waiting for ChangeProvisioningSession reply");

	qrtr_close(sock);
	return rc;
}
