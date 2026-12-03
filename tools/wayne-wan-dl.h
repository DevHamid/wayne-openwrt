/* SPDX-License-Identifier: BSD-3-Clause */
#ifndef WAYNE_WAN_DL_H
#define WAYNE_WAN_DL_H
#include <stdint.h>
#include <linux/msm_ipa.h>
#include <linux/rmnet_ipa_fd_ioctl.h>

/* Own only one IPv4 /32 route and the AP-originated filter request. */
struct wayne_dl {
    int ipa_fd, wan_fd;
    uint32_t route_handle, header_handle, table_index;
    int sent;
    struct ipa_install_fltr_rule_req_msg_v01 *request;
};
int wayne_dl_prepare(struct wayne_dl *d, const char *interface, unsigned mux,
                     uint32_t ipv4_host_order);
int wayne_dl_send(struct wayne_dl *d);
int wayne_dl_cleanup(struct wayne_dl *d);
#endif
