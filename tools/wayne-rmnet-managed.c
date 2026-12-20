/* SPDX-License-Identifier: BSD-3-Clause
 * Reuse the proven native RMNET operations, preserving mux 1 across MM
 * disconnects. The vendor pipe allocation is NOT a per-bearer operation.
 */
#define WAYNE_RMNET_LIBRARY
#include "wayne-rmnet-mux1.c"
#include "wayne-managed-ipa.h"
#include <fcntl.h>
#include <sys/time.h>

static int validate_child(void)
{
    struct {struct nlmsghdr n; struct ifinfomsg i;} req = {
        .n={.nlmsg_len=NLMSG_LENGTH(sizeof(struct ifinfomsg)),
            .nlmsg_type=RTM_GETLINK,.nlmsg_flags=NLM_F_REQUEST,.nlmsg_seq=42},
        .i={.ifi_family=AF_UNSPEC,.ifi_index=0}};
    req.i.ifi_index=if_nametoindex(CHILD);
    int f=socket(AF_NETLINK,SOCK_RAW,NETLINK_ROUTE);
    if(f<0)return -1;
    struct timeval tv={.tv_sec=3};setsockopt(f,SOL_SOCKET,SO_RCVTIMEO,&tv,sizeof(tv));
    struct sockaddr_nl dst={.nl_family=AF_NETLINK};
    if(sendto(f,&req,sizeof(req),0,(void *)&dst,sizeof(dst))<0){close(f);return -1;}
    char buf[8192];ssize_t size=recv(f,buf,sizeof(buf),0);close(f);
    unsigned parent=0,mux=0;int kind=0;
    for(struct nlmsghdr *n=(void *)buf;size>0&&NLMSG_OK(n,size);n=NLMSG_NEXT(n,size)){
        if(n->nlmsg_type!=RTM_NEWLINK)continue;
        struct ifinfomsg *info=NLMSG_DATA(n);int left=IFLA_PAYLOAD(n);
        for(struct rtattr *a=IFLA_RTA(info);RTA_OK(a,left);a=RTA_NEXT(a,left)){
            if(a->rta_type==IFLA_LINK&&RTA_PAYLOAD(a)==4)memcpy(&parent,RTA_DATA(a),4);
            if((a->rta_type&NLA_TYPE_MASK)!=IFLA_LINKINFO)continue;
            int il=RTA_PAYLOAD(a);
            for(struct rtattr *i=RTA_DATA(a);RTA_OK(i,il);i=RTA_NEXT(i,il)){
                if(i->rta_type==IFLA_INFO_KIND&&RTA_PAYLOAD(i)==6&&!memcmp(RTA_DATA(i),"rmnet",6))kind=1;
                if((i->rta_type&NLA_TYPE_MASK)!=IFLA_INFO_DATA)continue;
                int dl=RTA_PAYLOAD(i);
                for(struct rtattr *d=RTA_DATA(i);RTA_OK(d,dl);d=RTA_NEXT(d,dl))
                    if(d->rta_type==IFLA_RMNET_MUX_ID&&RTA_PAYLOAD(d)==2){uint16_t v;memcpy(&v,RTA_DATA(d),2);mux=v;}
            }
        }
    }
    if(!kind||mux!=1||parent!=if_nametoindex("rmnet_ipa0")){errno=EPROTO;return -1;}
    puts("WAYNE_RMNET validated existing native child parent=rmnet_ipa0 mux=1; no ingress reallocation");
    return 0;
}
int wayne_rmnet_ensure(void)
{
    int fd=socket(AF_INET,SOCK_DGRAM,0);if(fd<0)return -1;
    struct rmnet_ioctl_extended_s x={.extended_ioctl=RMNET_IOCTL_GET_EPID};
    struct ifreq ifr={0};strcpy(ifr.ifr_name,"rmnet_ipa0");ifr.ifr_data=(void *)&x;
    if(ioctl(fd,RMNET_IOCTL_EXTENDED,&ifr)||x.u.data!=1){close(fd);errno=EPROTO;return -1;}
    x.extended_ioctl=RMNET_IOCTL_GET_EP_PAIR;
    if(ioctl(fd,RMNET_IOCTL_EXTENDED,&ifr)||x.u.ipa_ep_pair.consumer_pipe_num!=4||x.u.ipa_ep_pair.producer_pipe_num!=5){close(fd);errno=EPROTO;return -1;}
    if(if_nametoindex(CHILD)){close(fd);return validate_child();}
    /* Reserve before allocation; any failure requires inspection, not an
     * unsafe retry of SET_INGRESS_DATA_FORMAT. /tmp resets at boot. */
    int once=open("/tmp/wayne-rmnet-ingress.once",O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0600);
    if(once<0){
        /* An earlier bearer in this boot programmed the ingress pipe and later
         * lost the child (SIM switch, netifd teardown). The pipe is not a
         * per-bearer resource: re-create only the mux child, never redo the
         * ingress format, and treat an already-registered channel as success. */
        if(errno!=EEXIST){close(fd);return -1;}
        if(linkop(1)){close(fd);return -1;}
        int rc=extended(fd,RMNET_IOCTL_ADD_MUX_CHANNEL,0,1);
        close(fd);
        return (rc&&errno==EEXIST)?0:rc;
    }
    close(once);
    if(linkop(1)){close(fd);return -1;}
    int rc=extended(fd,RMNET_IOCTL_SET_EGRESS_DATA_FORMAT,RMNET_IOCTL_EGRESS_FORMAT_MAP|RMNET_IOCTL_EGRESS_FORMAT_MUXING,0);
    if(!rc)rc=extended(fd,RMNET_IOCTL_SET_INGRESS_DATA_FORMAT,RMNET_IOCTL_INGRESS_FORMAT_MAP|RMNET_IOCTL_INGRESS_FORMAT_DEMUXING,0);
    if(!rc)rc=extended(fd,RMNET_IOCTL_ADD_MUX_CHANNEL,0,1);
    close(fd);return rc;
}
