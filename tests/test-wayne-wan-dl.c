/* Fixture test only: every device open and ioctl is intercepted. */
#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "wayne-wan-dl.h"
static int opens, sends, clears, deletes, fail_index, fail_send;
int __wrap_open(const char *path, int flags, ...)
{
    (void)flags;
    assert(!strcmp(path, "/dev/ipa") || !strcmp(path, "/dev/wwan_ioctl"));
    return ++opens + 10;
}
int __wrap_close(int fd) {(void)fd;return 0;}
int __wrap_ioctl(int fd, unsigned long request, ...)
{
    (void)fd;
    va_list ap; va_start(ap, request);
    if (request == IPA_IOC_PUT_HDR || request == IPA_IOC_PUT_RT_TBL) {
        unsigned h = va_arg(ap, unsigned); va_end(ap);
        assert(h == 111 || h == 333); return 0;
    }
    void *p = va_arg(ap, void *); va_end(ap);
    if (request == IPA_IOC_QUERY_INTF) {
        struct ipa_ioc_query_intf *q=p;q->num_rx_props=q->num_tx_props=1;
    } else if (request == IPA_IOC_QUERY_INTF_RX_PROPS) {
        struct ipa_ioc_query_intf_rx_props *q=p;
        q->rx[0].ip=IPA_IP_v4;q->rx[0].src_pipe=IPA_CLIENT_APPS_LAN_WAN_PROD;
        q->rx[0].attrib.attrib_mask=IPA_FLT_META_DATA;
        q->rx[0].attrib.meta_data=0x01000000;
        q->rx[0].attrib.meta_data_mask=0xff000000;
    } else if (request == IPA_IOC_QUERY_INTF_TX_PROPS) {
        struct ipa_ioc_query_intf_tx_props *q=p;
        q->tx[0].ip=IPA_IP_v4;q->tx[0].dst_pipe=IPA_CLIENT_APPS_WAN_CONS;
        strcpy(q->tx[0].hdr_name,"mux1_header");
    } else if (request == IPA_IOC_COPY_HDR) {
        struct ipa_ioc_copy_hdr *h=p;h->hdr_len=4;h->hdr[1]=1;
    } else if (request == IPA_IOC_GET_HDR) {
        ((struct ipa_ioc_get_hdr *)p)->hdl=111;
    } else if (request == IPA_IOC_ADD_RT_RULE) {
        struct ipa_ioc_add_rt_rule *r=p;
        assert(r->num_rules==1 && r->rules[0].rule.dst==IPA_CLIENT_APPS_WAN_CONS);
        assert(r->rules[0].rule.hdr_hdl==111);
        assert(r->rules[0].rule.attrib.u.v4.dst_addr==0x0a010203);
        r->rules[0].status=0;r->rules[0].rt_rule_hdl=222;
    } else if (request == IPA_IOC_GET_RT_TBL) {
        ((struct ipa_ioc_get_rt_tbl *)p)->hdl=333;
    } else if (request == IPA_IOC_QUERY_RT_TBL_INDEX) {
        if(fail_index){errno=ENOENT;return -1;}
        ((struct ipa_ioc_get_rt_tbl_indx *)p)->idx=12;
    } else if (request == IPA_IOC_GENERATE_FLT_EQ) {
        struct ipa_ioc_generate_flt_eq *e=p;
        assert(e->attrib.meta_data==0x01000000);
        assert(e->attrib.attrib_mask & IPA_FLT_DST_ADDR);
        e->eq_attrib.rule_eq_bitmap=0x1234;
    } else if (request == WAN_IOC_ADD_FLT_RULE) {
        struct ipa_install_fltr_rule_req_msg_v01 *m=p;
        if(!m->filter_spec_list_valid){assert(!m->filter_spec_list_len);clears++;return 0;}
        sends++;
        assert(m->filter_spec_list_len==1 && !m->source_pipe_index_valid);
        struct ipa_filter_spec_type_v01 *r=&m->filter_spec_list[0];
        assert(r->filter_spec_identifier==0 && r->ip_type==QMI_IPA_IP_TYPE_V4_V01);
        assert(r->filter_action==QMI_IPA_FILTER_ACTION_ROUTING_V01);
        assert(r->is_mux_id_valid && r->mux_id==1);
        assert(r->is_routing_table_index_valid && r->route_table_index==12);
        assert(r->filter_rule.rule_eq_bitmap==0x1234);
        if(fail_send){errno=EFAULT;return -1;}
    } else if (request == IPA_IOC_DEL_RT_RULE) {
        struct ipa_ioc_del_rt_rule *d=p;
        assert(d->num_hdls==1 && d->hdl[0].hdl==222);
        d->hdl[0].status=0;deletes++;
    } else {fprintf(stderr,"unexpected ioctl %lx\n",request);assert(0);}
    return 0;
}
int main(void)
{
    struct wayne_dl d;
    assert(wayne_dl_prepare(&d,"rmnet_data0",0,0x0a010203)<0 && opens==0);
    assert(wayne_dl_prepare(&d,"rmnet_data0",1,0x0a010203)==0);
    assert(sends==0 && d.table_index==12);
    assert(wayne_dl_send(&d)==0 && sends==1);
    assert(wayne_dl_send(&d)<0 && sends==1);
    assert(wayne_dl_cleanup(&d)==0 && clears==1 && deletes==1);
    fail_index=1;
    assert(wayne_dl_prepare(&d,"rmnet_data0",1,0x0a010203)<0);
    assert(sends==1 && deletes==2);
    fail_index=0;fail_send=1;
    assert(wayne_dl_prepare(&d,"rmnet_data0",1,0x0a010203)==0);
    assert(wayne_dl_send(&d)<0 && sends==2);
    assert(wayne_dl_cleanup(&d)==0 && clears==2 && deletes==3);
    puts("PASS: queried index, mux-qualified IPv4 send, no duplicate send, cleanup, zero-mux and query/send failure guards");
    return 0;
}
