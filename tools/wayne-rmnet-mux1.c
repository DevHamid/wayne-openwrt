/* Runtime data-path setup using the pinned kernel's public RMNET API.
 * No module reload, modem power, QRTR registry or partition operations.
 * --create is one-shot; never repeat pipe allocation in the same boot.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <net/if.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <linux/netlink.h>
#include <linux/rtnetlink.h>
#include <linux/if_link.h>
#include "msm_rmnet.h"
#define CHILD "rmnet_data0"
static struct {struct nlmsghdr n;struct ifinfomsg i;unsigned char data[512];} request;
static struct rtattr *attr(unsigned type,const void *data,size_t size) {
 size_t off=NLMSG_ALIGN(request.n.nlmsg_len);struct rtattr *a=(void *)((char *)&request+off);
 if(off+RTA_ALIGN(RTA_LENGTH(size))>sizeof(request))abort();
 a->rta_type=type;a->rta_len=RTA_LENGTH(size);if(size)memcpy(RTA_DATA(a),data,size);
 request.n.nlmsg_len=off+RTA_ALIGN(a->rta_len);return a;
}
static int linkop(int create) {
 unsigned parent=if_nametoindex("rmnet_ipa0"),child=if_nametoindex(CHILD);if(!parent)return -1;
 if(create && child){fprintf(stderr,"refusing to replace existing %s\n",CHILD);return -1;}
 if(!create && !child){puts("child already absent");return 0;}
 memset(&request,0,sizeof(request));request.n.nlmsg_len=NLMSG_LENGTH(sizeof(request.i));request.n.nlmsg_type=create?RTM_NEWLINK:RTM_DELLINK;
 request.n.nlmsg_flags=NLM_F_REQUEST|NLM_F_ACK|(create?(NLM_F_CREATE|NLM_F_EXCL):0);request.n.nlmsg_seq=1;request.i.ifi_family=AF_UNSPEC;
 if(create){
  attr(IFLA_LINK,&parent,sizeof(parent));attr(IFLA_IFNAME,CHILD,sizeof(CHILD));
  struct rtattr *info=attr(IFLA_LINKINFO|NLA_F_NESTED,NULL,0);attr(IFLA_INFO_KIND,"rmnet",6);
  struct rtattr *data=attr(IFLA_INFO_DATA|NLA_F_NESTED,NULL,0);uint16_t mux=1;attr(IFLA_RMNET_MUX_ID,&mux,sizeof(mux));
  data->rta_len=(char *)&request+request.n.nlmsg_len-(char *)data;info->rta_len=(char *)&request+request.n.nlmsg_len-(char *)info;
 }else request.i.ifi_index=child;
 int fd=socket(AF_NETLINK,SOCK_RAW,NETLINK_ROUTE);if(fd<0){perror("netlink socket");return -1;}
 struct sockaddr_nl dest={.nl_family=AF_NETLINK};if(sendto(fd,&request,request.n.nlmsg_len,0,(struct sockaddr *)&dest,sizeof(dest))<0){perror("netlink send");close(fd);return -1;}
 char reply[8192];ssize_t n=recv(fd,reply,sizeof(reply),0);close(fd);if(n<0){perror("netlink recv");return -1;}
 for(struct nlmsghdr *h=(void *)reply;NLMSG_OK(h,n);h=NLMSG_NEXT(h,n))if(h->nlmsg_type==NLMSG_ERROR){struct nlmsgerr *e=NLMSG_DATA(h);printf("rtnetlink_%s errno=%d %s\n",create?"create":"delete",-e->error,e->error?strerror(-e->error):"OK");return e->error;}
 return -1;
}
static int extended(int fd,unsigned cmd,unsigned value,int mux) {
 struct rmnet_ioctl_extended_s x={.extended_ioctl=cmd};struct ifreq ifr={0};strcpy(ifr.ifr_name,"rmnet_ipa0");
 if(mux){x.u.rmnet_mux_val.mux_id=1;strcpy((char *)x.u.rmnet_mux_val.vchannel_name,CHILD);}else x.u.data=value;
 ifr.ifr_data=(void *)&x;int rc=ioctl(fd,RMNET_IOCTL_EXTENDED,&ifr);int e=errno;
 printf("rmnet_ioctl=0x%x rc=%d errno=%d data=%u\n",cmd,rc,rc<0?e:0,x.u.data);
 if(cmd==RMNET_IOCTL_GET_EP_PAIR && !rc)printf("ipa_consumer=%u producer=%u\n",x.u.ipa_ep_pair.consumer_pipe_num,x.u.ipa_ep_pair.producer_pipe_num);
 return rc;
}
#ifndef WAYNE_RMNET_LIBRARY
int main(int argc,char **argv) {
 setvbuf(stdout,NULL,_IOLBF,0);
 if(argc==2 && !strcmp(argv[1],"--selftest")){if(sizeof(struct rmnet_ioctl_extended_s)!=24)return 1;puts("PASS: pinned RMNET extended ioctl ABI is 24 bytes; no sockets opened");return 0;}
 if(argc==2 && !strcmp(argv[1],"--delete"))return linkop(0)?1:0;
 if(argc==2 && !strcmp(argv[1],"--refresh-egress")){int fd=socket(AF_INET,SOCK_DGRAM,0); if(fd<0)return 4; int r=extended(fd,RMNET_IOCTL_SET_EGRESS_DATA_FORMAT,RMNET_IOCTL_EGRESS_FORMAT_MAP|RMNET_IOCTL_EGRESS_FORMAT_MUXING,0);close(fd);return r?5:0;}
 if(argc==2 && !strcmp(argv[1],"--child-only")){if(linkop(1))return 3;int f=socket(AF_INET,SOCK_DGRAM,0);if(f<0)return 4;int r=extended(f,RMNET_IOCTL_ADD_MUX_CHANNEL,0,1);close(f);return r?5:0;}
 if(argc!=2 || strcmp(argv[1],"--create"))return 2;
 alarm(30);if(linkop(1))return 3;
 int fd=socket(AF_INET,SOCK_DGRAM,0);if(fd<0)return 4;
 int rc=extended(fd,RMNET_IOCTL_GET_SUPPORTED_FEATURES,0,0);
 if(!rc)rc=extended(fd,RMNET_IOCTL_GET_EP_PAIR,0,0);
 if(!rc)rc=extended(fd,RMNET_IOCTL_SET_EGRESS_DATA_FORMAT,RMNET_IOCTL_EGRESS_FORMAT_MAP|RMNET_IOCTL_EGRESS_FORMAT_MUXING,0);
 if(!rc)rc=extended(fd,RMNET_IOCTL_SET_INGRESS_DATA_FORMAT,RMNET_IOCTL_INGRESS_FORMAT_MAP|RMNET_IOCTL_INGRESS_FORMAT_DEMUXING,0);
 if(!rc)rc=extended(fd,RMNET_IOCTL_ADD_MUX_CHANNEL,0,1);
 close(fd);return rc?5:0;
}
#endif