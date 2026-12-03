/* SPDX-License-Identifier: BSD-3-Clause
 * IPA-v2 IPv4 software-routing subset of Android IPACM, revision
 * 624b5c54852e34f3df3bdb1abd71de6009428327, msm8998/ipacm/src/:
 * IPACM_Wan.cpp handle_addr_evt(), install_wan_filtering_rule(true), and
 * IPACM_Filtering.cpp AddWanDLFilteringRule().
 *
 * Use the kernel UAPI verbatim. Do not reproduce its structures or send a
 * guessed routing index. /dev/wwan_ioctl (not a netdev SIOC ioctl) forwards
 * WAN_IOC_ADD_FLT_RULE to ipa_v2/ipa_qmi_service.c qmi_filter_request_send().
 * The modem's returned UL interface properties are NOT DL filter rules.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include "wayne-wan-dl.h"

_Static_assert(sizeof(struct ipa_ipfltri_rule_eq) ==
               sizeof(struct ipa_filter_rule_type_v01), "IPACM equation ABI");

static int fail(const char *operation)
{
    fprintf(stderr, "DL_ERROR operation=%s errno=%d message=%s\n",
            operation, errno, strerror(errno));
    return -1;
}

int wayne_dl_prepare(struct wayne_dl *d, const char *interface, unsigned mux,
                     uint32_t ipv4)
{
    struct ipa_ioc_query_intf query = {0};
    struct ipa_ioc_query_intf_rx_props *rx = NULL;
    struct ipa_ioc_query_intf_tx_props *tx = NULL;
    struct ipa_ioc_add_rt_rule *route = NULL;
    struct ipa_ioc_get_hdr header = {0};
    struct ipa_ioc_copy_hdr copy = {0};
    struct ipa_ioc_get_rt_tbl table = {.ip = IPA_IP_v4};
    struct ipa_ioc_get_rt_tbl_indx index = {.ip = IPA_IP_v4};
    struct ipa_ioc_generate_flt_eq equation = {.ip = IPA_IP_v4};
    int result = -1, have_rx = 0, have_tx = 0;
    memset(d, 0, sizeof(*d));
    d->ipa_fd = d->wan_fd = -1;
    /* mux zero aliases an unoccupied cache entry in this IPA-v2 driver. */
    if (!interface || strlen(interface) >= sizeof(query.name) ||
        mux == 0 || mux > 255 || ipv4 == 0) {
        errno = EINVAL;
        return fail("arguments");
    }
    d->ipa_fd = open(IPA_DEV_NAME, O_RDWR | O_CLOEXEC);
    if (d->ipa_fd < 0) return fail("open /dev/ipa");
    d->wan_fd = open("/dev/wwan_ioctl", O_RDWR | O_CLOEXEC);
    if (d->wan_fd < 0) { fail("open /dev/wwan_ioctl"); goto out; }
    strcpy(query.name, interface);
    if (ioctl(d->ipa_fd, IPA_IOC_QUERY_INTF, &query)) {
        fail("QUERY_INTF"); goto out;
    }
    if (!query.num_rx_props || query.num_rx_props > 16 ||
        !query.num_tx_props || query.num_tx_props > 16) {
        errno = EPROTO; fail("interface property counts"); goto out;
    }
    rx = calloc(1, sizeof(*rx) + query.num_rx_props * sizeof(rx->rx[0]));
    tx = calloc(1, sizeof(*tx) + query.num_tx_props * sizeof(tx->tx[0]));
    route = calloc(1, sizeof(*route) + sizeof(route->rules[0]));
    d->request = calloc(1, sizeof(*d->request));
    if (!rx || !tx || !route || !d->request) { fail("allocate"); goto out; }
    strcpy(rx->name, interface); rx->num_rx_props = query.num_rx_props;
    strcpy(tx->name, interface); tx->num_tx_props = query.num_tx_props;
    if (ioctl(d->ipa_fd, IPA_IOC_QUERY_INTF_RX_PROPS, rx) ||
        ioctl(d->ipa_fd, IPA_IOC_QUERY_INTF_TX_PROPS, tx)) {
        fail("QUERY_INTF_PROPERTIES"); goto out;
    }
    for (unsigned i = 0; i < rx->num_rx_props; i++) {
        if (rx->rx[i].ip != IPA_IP_v4 ||
            rx->rx[i].src_pipe != IPA_CLIENT_APPS_LAN_WAN_PROD) continue;
        equation.attrib = rx->rx[i].attrib;
        have_rx = 1; break;
    }
    for (unsigned i = 0; i < tx->num_tx_props; i++) {
        if (tx->tx[i].ip != IPA_IP_v4 ||
            tx->tx[i].dst_pipe != IPA_CLIENT_APPS_WAN_CONS) continue;
        memcpy(header.name, tx->tx[i].hdr_name, sizeof(header.name));
        header.name[sizeof(header.name) - 1] = 0;
        have_tx = 1; break;
    }
    if (!have_rx || !have_tx || !header.name[0]) {
        errno = EPROTO; fail("native IPv4 IPA properties"); goto out;
    }
    strcpy(copy.name, header.name);
    if (ioctl(d->ipa_fd, IPA_IOC_COPY_HDR, &copy)) {
        fail("COPY_HDR"); goto out;
    }
    if (copy.hdr_len != 4 || copy.hdr[1] != mux) {
        errno = EPROTO; fail("registered QMAP header mux"); goto out;
    }
    if (ioctl(d->ipa_fd, IPA_IOC_GET_HDR, &header)) {
        fail("GET_HDR"); goto out;
    }
    d->header_handle = header.hdl;
    /* Android's own-address route: APPS_WAN_CONS and the registered QMAP
     * header, never a guessed Q6 consumer. Add only a /32 owned by this call,
     * ahead of the driver's mux-zero fallback in its existing WAN table. */
    route->commit = 1; route->num_rules = 1; route->ip = IPA_IP_v4;
    strcpy(route->rt_tbl_name, "ipa_dflt_wan_rt");
    route->rules[0].status = -1;
    route->rules[0].rule.dst = IPA_CLIENT_APPS_WAN_CONS;
    route->rules[0].rule.hdr_hdl = header.hdl;
    route->rules[0].rule.attrib.attrib_mask = IPA_FLT_DST_ADDR;
    route->rules[0].rule.attrib.u.v4.dst_addr = ipv4;
    route->rules[0].rule.attrib.u.v4.dst_addr_mask = UINT32_MAX;
    if (ioctl(d->ipa_fd, IPA_IOC_ADD_RT_RULE, route) || route->rules[0].status) {
        fail("ADD_RT_RULE own-address"); goto out;
    }
    d->route_handle = route->rules[0].rt_rule_hdl;
    strcpy(table.name, route->rt_tbl_name);
    if (ioctl(d->ipa_fd, IPA_IOC_GET_RT_TBL, &table)) {
        fail("GET_RT_TBL"); goto out;
    }
    printf("DL_TABLE name=%s handle=%u\n", table.name, table.hdl);
    if (ioctl(d->ipa_fd, IPA_IOC_PUT_RT_TBL, table.hdl)) {
        fail("PUT_RT_TBL"); goto out;
    }
    strcpy(index.name, table.name);
    if (ioctl(d->ipa_fd, IPA_IOC_QUERY_RT_TBL_INDEX, &index)) {
        fail("QUERY_RT_TBL_INDEX"); goto out;
    }
    d->table_index = index.idx;
    /* IPACM's software routing preserves the queried per-PDN metadata.
     * Further scope this bounded probe to the call's own IPv4 address. */
    equation.attrib.attrib_mask |= IPA_FLT_DST_ADDR;
    equation.attrib.u.v4.dst_addr = ipv4;
    equation.attrib.u.v4.dst_addr_mask = UINT32_MAX;
    if (ioctl(d->ipa_fd, IPA_IOC_GENERATE_FLT_EQ, &equation)) {
        fail("GENERATE_FLT_EQ"); goto out;
    }
    d->request->filter_spec_list_valid = 1;
    d->request->filter_spec_list_len = 1;
    d->request->source_pipe_index_valid = 0;
    struct ipa_filter_spec_type_v01 *rule = &d->request->filter_spec_list[0];
    rule->filter_spec_identifier = 0;
    rule->ip_type = QMI_IPA_IP_TYPE_V4_V01;
    rule->filter_action = QMI_IPA_FILTER_ACTION_ROUTING_V01;
    rule->is_routing_table_index_valid = 1;
    rule->route_table_index = index.idx;
    rule->is_mux_id_valid = 1;
    rule->mux_id = mux;
    memcpy(&rule->filter_rule, &equation.eq_attrib, sizeof(rule->filter_rule));
    printf("DL_PREPARED rules=1 ip=4 mux=%u mux_valid=1 table=%s index=%u "
           "action=routing source_pipe_valid=0 route_handle=%u header=%s "
           "header_handle=%u eq_bitmap=0x%x\n", mux, index.name, index.idx,
           d->route_handle, header.name, header.hdl, equation.eq_attrib.rule_eq_bitmap);
    result = 0;
out:
    free(rx); free(tx); free(route);
    if (result) wayne_dl_cleanup(d);
    return result;
}

int wayne_dl_send(struct wayne_dl *d)
{
    if (!d->request || d->sent || d->wan_fd < 0) {
        errno = EINVAL; return fail("unprepared or duplicate send");
    }
    /* Reserve before the ioctl: a timeout can mean the modem applied it. */
    d->sent = 1;
    int rc = ioctl(d->wan_fd, WAN_IOC_ADD_FLT_RULE, d->request);
    printf("DL_SEND device=/dev/wwan_ioctl ioctl=0x%lx rules=1 rc=%d errno=%d\n",
           (unsigned long)WAN_IOC_ADD_FLT_RULE, rc, rc < 0 ? errno : 0);
    if (rc) return fail("WAN_IOC_ADD_FLT_RULE");
    puts("DL_IOCTL_COMPLETED: ioctl rc=0; legacy kernel may mask modem result outside SSR");
    return 0;
}

int wayne_dl_cleanup(struct wayne_dl *d)
{
    int rc = 0;
    if (d->sent) {
        /* Same empty-list deletion used by AddWanDLFilteringRule(NULL,NULL).
         * This helper requires exclusive ownership of AP-originated DL rules. */
        memset(d->request, 0, sizeof(*d->request));
        int r = ioctl(d->wan_fd, WAN_IOC_ADD_FLT_RULE, d->request);
        printf("DL_CLEAR rules=0 rc=%d errno=%d\n", r, r < 0 ? errno : 0);
        if (r) rc = -1;
        d->sent = 0;
    }
    if (d->route_handle) {
        struct ipa_ioc_del_rt_rule *del = calloc(1, sizeof(*del) + sizeof(del->hdl[0]));
        if (!del) rc = -1;
        else {
            del->commit = 1; del->ip = IPA_IP_v4; del->num_hdls = 1;
            del->hdl[0].hdl = d->route_handle; del->hdl[0].status = -1;
            int r = ioctl(d->ipa_fd, IPA_IOC_DEL_RT_RULE, del);
            printf("DL_ROUTE_DELETE handle=%u rc=%d status=%d\n",
                   d->route_handle, r, del->hdl[0].status);
            if (r || del->hdl[0].status) rc = -1;
            free(del);
        }
        d->route_handle = 0;
    }
    if (d->header_handle) {
        int r = ioctl(d->ipa_fd, IPA_IOC_PUT_HDR, d->header_handle);
        printf("DL_HEADER_PUT handle=%u rc=%d\n", d->header_handle, r);
        if (r) rc = -1;
        d->header_handle = 0;
    }
    if (d->wan_fd >= 0) close(d->wan_fd);
    if (d->ipa_fd >= 0) close(d->ipa_fd);
    d->wan_fd = d->ipa_fd = -1;
    free(d->request); d->request = NULL;
    return rc;
}
