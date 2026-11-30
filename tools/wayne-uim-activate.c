// SPDX-License-Identifier: GPL-2.0-only
/*
 * wayne-uim-activate.c - activate the UIM primary-GW provisioning session
 *                        on the wayne (Mi 6X / sdm660) modem over QRTR.
 *
 * Static musl aarch64, zero runtime deps (raw libqrtr, no glib/libqmi-glib).
 * Same build philosophy as rmtfs / wayne-diagd: link everything static so it
 * drops onto any aarch64 OpenWrt rootfs.
 *
 * WHY THIS EXISTS
 * ---------------
 * The SIM USIM application reaches 'detected' but the UIM provisioning state
 * machine never initializes, so the modem stays 'not-registered-searching'
 * and nas-get-home-network returns UimUninitialized (37). Exhaustive live
 * qmicli testing (2026-11-28) proved qmicli CANNOT send the fix:
 *   - --uim-change-provisioning-session always fails on its own bundled SIM
 *     power-off ('Internal'), even if you pre-power-off the SIM yourself;
 *     no --help-uim flag skips it (qmicli 1.34.0).
 *   - --uim-reset and a full SIM power cycle do NOT initialize the UIM.
 * The only thing that initializes the UIM is the raw QMI UIM
 * 'Change Provisioning Session' (0x0038) sent WITHOUT qmicli's broken
 * power-off preamble. On Android this is RIL CHANGE_UICC_SUBSCRIPTION ->
 * UIM.ChangeProvisioningSession.
 *
 * WIRE FORMAT (authoritative: qmi-go pkg/qmi/uim.go,
 *              buildChangeProvisioningSessionTLVs, verified 2026-11-28)
 *   qmi_header { type=0(req), txn_id, msg_id=0x0038, msg_len }   (LE, packed)
 *   TLV 0x01 Session Change : [session_type=0x00 primary-gw][activate=0x01]
 *   TLV 0x10 App Information: [slot=0x01][aid_len=0x00]
 * SessionType is uint8 on the wire (PrimaryGWProvisioning = 0).
 *
 * QMI SERVICE: UIM = 0x0B. Service node/port discovered via QRTR name-service
 * lookup (qrtr_new_lookup -> QRTR_TYPE_NEW_SERVER), same as rmtfs.
 *
 * TXN: QMI-over-QRTR uses the 2-byte-txn qmi_header (raw libqrtr layout),
 * which is what the modem's qrtr UIM endpoint speaks.
 *
 * Usage: wayne-uim-activate
 *   Exit 0 = modem accepted the activation; non-zero = failure.
 *   Run once at modem bring-up, before ModemManager/data bring-up.
 */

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

/*
 * USIM application AID for the active SIM. A UICC (3G/4G/5G USIM) REQUIRES the
 * application AID in ChangeProvisioningSession's TLV 0x10; sending aid_len=0
 * (the previous behaviour) is only valid for legacy 2G SIMs and the modem
 * rejects it with QMI error 12288 (0x3000). Get this from
 * `qmicli -d qrtr://0 --uim-get-card-status` -> Application[N] "Application ID".
 * TODO: read the AID dynamically from GetCardStatus (0x002F) instead of
 * hardcoding, so a SIM swap does not need a rebuild.
 */
static const uint8_t WAYNE_UIM_AID[] = {
    0xA0, 0x00, 0x00, 0x00, 0x87, 0x10, 0x02, 0xF2,
    0x30, 0xFF, 0x01, 0x89, 0x07, 0x02, 0x00, 0x00,
};
#define WAYNE_UIM_AID_LEN  (sizeof(WAYNE_UIM_AID))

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
 * Payload (8 bytes): TLV 0x01 {session_type, activate}, TLV 0x10 {slot, aid_len}.
 */
static int build_request(uint8_t *out, size_t out_sz, uint16_t txn_id)
{
	struct qmi_header hdr;
	uint8_t payload[32];
	int plen = 0;

	/* TLV 0x01 'Session Change': primary-GW provisioning, activate = 1 */
	payload[plen++] = 0x01;             /* TLV type          */
	payload[plen++] = 0x02;             /* TLV length        */
	payload[plen++] = 0x00;             /* session_type = 0  (primary-gw) */
	payload[plen++] = 0x01;             /* activate     = 1              */

	/*
	 * TLV 0x10 'Application Information': slot + AID.
	 * A UICC/USIM requires the actual application AID here; aid_len=0 is
	 * only valid for legacy 2G SIMs and the modem rejects it with 12288.
	 */
	payload[plen++] = 0x10;                          /* TLV type   */
	payload[plen++] = (uint8_t)(2 + WAYNE_UIM_AID_LEN); /* TLV length: slot + aid_len + AID */
	payload[plen++] = WAYNE_UIM_SLOT;                /* slot       */
	payload[plen++] = (uint8_t)WAYNE_UIM_AID_LEN;    /* AID length */
	memcpy(payload + plen, WAYNE_UIM_AID, WAYNE_UIM_AID_LEN);
	plen += WAYNE_UIM_AID_LEN;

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

	while (i + 2 <= payload_len) {
		uint8_t  type = payload[i];
		uint8_t  len  = payload[i + 1];
		int      hdr  = 2;

		if (type == 0x02 && len >= 4 && i + hdr + 4 <= payload_len) {
			uint16_t status = le16toh(*(const uint16_t *)(payload + i + hdr));
			uint16_t error  = le16toh(*(const uint16_t *)(payload + i + hdr + 2));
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
	uint8_t msg[sizeof(struct qmi_header) + 32];
	int msg_len;
	uint16_t txn_id = 1;
	int waited_ms = 0;
	int rc = 1;

	if (argc > 1 && (!strcmp(argv[1], "-q") || !strcmp(argv[1], "--quiet")))
		g_verbose = 0;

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
	    WAYNE_UIM_SLOT, txn_id);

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
