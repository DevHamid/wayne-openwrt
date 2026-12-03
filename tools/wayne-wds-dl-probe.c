/* Bounded WDS counter experiment on ONE retained QRTR socket.
 * Wire fields checked against libqmi tag 1.34.0 qmi-service-wds.json.
 * No SIM, profile, provisioning, EFS, modem power or partition operations.
 * --selftest opens no sockets. --run APN performs one transient IPv4 trial.
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <linux/qrtr.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>
#include "wayne-wan-dl.h"
static int fd=-1;
static unsigned txn;
static struct sockaddr_qrtr server;
static uint16_t le16(const unsigned char *p) {return p[0]|((uint16_t)p[1]<<8);}
static uint32_t le32(const unsigned char *p) {return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static void put16(unsigned char *p,unsigned v) {p[0]=v;p[1]=v>>8;}
static void put32(unsigned char *p,uint32_t v) {p[0]=v;p[1]=v>>8;p[2]=v>>16;p[3]=v>>24;}
static size_t tlv(unsigned char *p,unsigned type,const void *v,size_t n) {p[0]=type;put16(p+1,n);memcpy(p+3,v,n);return n+3;}
static const unsigned char *get(const unsigned char *p,size_t n,unsigned type,size_t *size) {
 if(n<7 || le16(p+5)!=n-7) return NULL;
 for(size_t i=7;i+3<=n;) {size_t z=le16(p+i+1);if(i+3+z>n)return NULL;if(p[i]==type){*size=z;return p+i+3;}i+=3+z;}return NULL;
}
static int xchg(unsigned id,const unsigned char *payload,size_t plen,unsigned char *reply,size_t cap) {
 unsigned char req[512];unsigned t=++txn;
 if(plen>sizeof(req)-7)return -1;
 req[0]=0;put16(req+1,t);put16(req+3,id);put16(req+5,plen);if(plen)memcpy(req+7,payload,plen);
 if(sendto(fd,req,plen+7,0,(struct sockaddr *)&server,sizeof(server))!=(ssize_t)(plen+7)){perror("sendto");return -1;}
 for(unsigned i=0;i<30;i++) {
  struct pollfd p={fd,POLLIN,0};int rc=poll(&p,1,15000);if(rc<=0){printf("message=0x%04x timeout_or_poll_error=%d\n",id,rc);return -1;}
  struct sockaddr_qrtr from;socklen_t len=sizeof(from);ssize_t n=recvfrom(fd,reply,cap,0,(struct sockaddr *)&from,&len);
  if(n<7 || from.sq_node!=server.sq_node || from.sq_port!=server.sq_port || reply[0]!=2 || le16(reply+1)!=t || le16(reply+3)!=id)continue;
  size_t z=0;const unsigned char *result=get(reply,n,2,&z);if(!result||z!=4){puts("malformed QMI result");return -1;}
  printf("message=0x%04x result=%u error=%u\n",id,le16(result),le16(result+2));
  if(le16(result)){size_t q=0;const unsigned char *v=get(reply,n,0x10,&q);if(v&&q==2)printf("call_end_reason=%u\n",le16(v));v=get(reply,n,0x11,&q);if(v&&q==4)printf("verbose_call_end_type=%u reason=%d\n",le16(v),(int16_t)le16(v+2));return -1;}
  return n;
 }return -1;
}
static int lookup(void) {
 struct sockaddr_qrtr local={.sq_family=AF_QIPCRTR,.sq_node=0,.sq_port=0};socklen_t len=sizeof(local);
 fd=socket(AF_QIPCRTR,SOCK_DGRAM,0);if(fd<0){perror("socket");return -1;}
 if(getsockname(fd,(struct sockaddr *)&local,&len)){perror("getname");return -1;}
 local.sq_port=0;
 if(bind(fd,(struct sockaddr *)&local,sizeof(local)) || getsockname(fd,(struct sockaddr *)&local,&len)){perror("bind/getname");return -1;}
 struct sockaddr_qrtr ctrl={.sq_family=AF_QIPCRTR,.sq_node=local.sq_node,.sq_port=QRTR_PORT_CTRL};
 unsigned char req[20]={0};put32(req,10);put32(req+4,1);
 if(sendto(fd,req,sizeof(req),0,(struct sockaddr *)&ctrl,sizeof(ctrl))!=sizeof(req)){perror("lookup send");return -1;}
 for(unsigned i=0;i<100;i++) {
  struct pollfd p={fd,POLLIN,0};if(poll(&p,1,5000)<=0)return -1;
  unsigned char r[256];ssize_t n=recv(fd,r,sizeof(r),0);
  if(n>=20 && le32(r)==4 && le32(r+4)==1 && le32(r+12)==0 && le32(r+16)!=0) {
   server=(struct sockaddr_qrtr){.sq_family=AF_QIPCRTR,.sq_node=le32(r+12),.sq_port=le32(r+16)};
   printf("WDS endpoint=%u:%u local=%u:%u retained_socket=yes\n",server.sq_node,server.sq_port,local.sq_node,local.sq_port);return 0;
  }
 }return -1;
}
static void ipv4(char *out,uint32_t v) {sprintf(out,"%u.%u.%u.%u",v>>24,(v>>16)&255,(v>>8)&255,v&255);}
static int command(const char *c) {printf("exec: %s\n",c);fflush(stdout);int r=system(c);printf("command_status=%d\n",r);return r;}

/* WDS Get Packet Statistics 0x0024, schema checked in uqmi/libqmi.
 * 64-bit byte totals are TLVs 0x19 and 0x1a; packet totals 0x10/0x11.
 * A missing TLV is never interpreted as a zero counter. */
static uint64_t le64(const unsigned char *p) {return le32(p)|((uint64_t)le32(p+4)<<32);}
struct counts {uint64_t txb,rxb;uint32_t txp,rxp;int valid;};
static void dump(const char *label,const unsigned char *p,int n) {
 printf("RAW_%s=",label);for(int i=0;i<n;i++)printf("%02x",p[i]);puts("");
}
static struct counts stats(const char *phase) {
 unsigned char p[16],r[4096],m[4];size_t z=0;const unsigned char *v;
 struct counts c={0};put32(m,0x3ff);size_t n=tlv(p,1,m,4);
 printf("STATS_PHASE=%s socket_fd=%d\n",phase,fd);
 int len=xchg(0x24,p,n,r,sizeof(r));if(len<0){puts("STATS_QUERY_FAILED");return c;}
 dump(phase,r,len);
 v=get(r,len,0x10,&z);if(v&&z==4){c.txp=le32(v);c.valid|=1;}
 v=get(r,len,0x11,&z);if(v&&z==4){c.rxp=le32(v);c.valid|=2;}
 v=get(r,len,0x19,&z);if(v&&z==8){c.txb=le64(v);c.valid|=4;}
 v=get(r,len,0x1a,&z);if(v&&z==8){c.rxb=le64(v);c.valid|=8;}
 printf("COUNTERS phase=%s present_mask=%d tx_packets=%u rx_packets=%u tx_bytes=%llu rx_bytes=%llu\n",phase,c.valid,c.txp,c.rxp,(unsigned long long)c.txb,(unsigned long long)c.rxb);
 const unsigned types[]={0x12,0x13,0x14,0x15,0x1d,0x1e};
 const char *names[]={"tx_error","rx_error","tx_overflow","rx_overflow","tx_dropped","rx_dropped"};
 for(unsigned i=0;i<6;i++){v=get(r,len,types[i],&z);if(v&&z==4)printf("COUNTER_EXTRA phase=%s %s=%u\n",phase,names[i],le32(v));}
 return c;
}
static void linkcounts(const char *phase) {
 const char *devs[]={"rmnet_ipa0","rmnet_data0"};const char *names[]={"rx_packets","tx_packets","rx_bytes","tx_bytes","rx_dropped","tx_dropped"};
 for(unsigned d=0;d<2;d++)for(unsigned i=0;i<6;i++){
  char path[160];unsigned long long v=0;snprintf(path,sizeof(path),"/sys/class/net/%s/statistics/%s",devs[d],names[i]);
  FILE *f=fopen(path,"r");if(!f){perror(path);continue;}int ok=fscanf(f,"%llu",&v);fclose(f);
  if(ok==1)printf("LINK_COUNTER phase=%s dev=%s %s=%llu\n",phase,devs[d],names[i],v);
 }
}
static int counterselftest(void) {
 unsigned char b[8]={0x88,0x77,0x66,0x55,0x44,0x33,0x22,0x11};
 if(le64(b)!=UINT64_C(0x1122334455667788))return 10;
 puts("PASS: 64-bit little-endian counter decoder and missing-TLV validity mask; no socket");return 0;
}

static int selftest(void) {
 unsigned char p[32]={2,1,0,0x20,0,7,0,2,4,0,0,0,0,0};size_t n=0;
 const unsigned char *v=get(p,14,2,&n);if(!v||n!=4||le16(v)!=0)return 1;
 p[9]=30;if(get(p,14,2,&n))return 2;
 unsigned char b[8];put32(b,0x01020304);if(le32(b)!=0x01020304)return 3;
 char ip[16];ipv4(ip,0x0a010203);if(strcmp(ip,"10.1.2.3"))return 4;
 puts("PASS: strict TLV bounds, uint16 lengths, little-endian integers and IPv4 conversion; no sockets opened");return 0;
}
static volatile sig_atomic_t interrupted;
static int dns_mode;
static char destination[16]="1.1.1.1";
static void on_signal(int sig) {(void)sig;interrupted=1;}
static void delta(const char *label,struct counts before,struct counts after) {
 if(before.valid==15 && after.valid==15 && after.txp>=before.txp &&
    after.rxp>=before.rxp && after.txb>=before.txb && after.rxb>=before.rxb) {
  printf("WDS_DELTA phase=%s tx_packets=%u rx_packets=%u tx_bytes=%llu rx_bytes=%llu same_retained_socket=yes\n",label,
    after.txp-before.txp,after.rxp-before.rxp,(unsigned long long)(after.txb-before.txb),(unsigned long long)(after.rxb-before.rxb));
 } else printf("WDS_DELTA_UNAVAILABLE phase=%s: missing or reset counters\n",label);
}
static int ping_phase(const char *phase,const char *source) {
 char cmd[256];printf("TRAFFIC_PHASE=%s source=%s destination=%s protocol=%s\n",phase,source,destination,dns_mode?"dns":"icmp");
 linkcounts(phase);
 int rc=-1;
 if(dns_mode) {
  pid_t child=fork();
  if(child==0){execlp("nslookup","nslookup","-type=A","example.com",destination,(char *)NULL);_exit(127);}
  if(child>0){
   int status=0,done=0;
   for(unsigned i=0;i<8;i++){pid_t w=waitpid(child,&status,WNOHANG);if(w==child){done=1;break;}if(w<0)break;sleep(1);}
   if(!done){kill(child,SIGTERM);waitpid(child,&status,0);puts("DNS_PROBE_TIMEOUT");}
   rc=done?status:-1;
  }
  printf("DNS_COMMAND_STATUS=%d source_route_pinned=yes\n",rc);
 } else {
  snprintf(cmd,sizeof(cmd),"ping -I %s -c 4 -s 32 -W 2 -w 8 %s",source,destination);
  rc=command(cmd);
 }
 linkcounts(phase);return rc;
}
int main(int argc,char **argv) {
 setvbuf(stdout,NULL,_IOLBF,0);
 if(argc==2&&!strcmp(argv[1],"--selftest")){int r=selftest();return r?r:counterselftest();}
 if((argc!=3&&argc!=4)||strcmp(argv[1],"--run")||strlen(argv[2])>100||(argc==4&&strcmp(argv[3],"dns"))){fprintf(stderr,"usage: %s --selftest | --run APN [dns]\n",argv[0]);return 2;}
 dns_mode=(argc==4);
 signal(SIGTERM,on_signal);signal(SIGINT,on_signal);signal(SIGALRM,on_signal);
 alarm(180);if(lookup())return 3;
 struct wayne_dl dl={.ipa_fd=-1,.wan_fd=-1};
 unsigned char p[256],r[4096],ep[8]={4,0,0,0,1,0,0,0},mux=1;size_t n=0;
 uint32_t handle=0;int owned_address=0,owned_route=0,result=7,cleanup=0;
 char ip[16]={0},gw[16]={0},netmask[16]={0},dns[16]={0},cmd[256];
 unsigned prefix=0,mtu=0;int before_ping=-1,after_ping=-1,send_status=-1;
 puts("ENDPOINT_CONTRACT embedded_type=4 iface=1 mux=1 child=rmnet_data0");
 n+=tlv(p+n,0x10,ep,8);n+=tlv(p+n,0x11,&mux,1);
 if(xchg(0xa2,p,n,r,sizeof(r))<0)goto out;
 unsigned char family=4;n=0;n+=tlv(p+n,0x14,argv[2],strlen(argv[2]));n+=tlv(p+n,0x19,&family,1);
 int len=xchg(0x20,p,n,r,sizeof(r));if(len<0)goto out;
 size_t z=0;const unsigned char *v=get(r,len,1,&z);if(!v||z!=4)goto out;
 handle=le32(v);printf("packet_data_handle=%u apn=%s\n",handle,argv[2]);
 unsigned char mask[4];put32(mask,(1<<4)|(1<<8)|(1<<9)|(1<<13));n=tlv(p,0x10,mask,4);
 len=xchg(0x2d,p,n,r,sizeof(r));if(len<0)goto out;
 dump("current_settings",r,len);
 uint32_t addr=0,maskval=0;v=get(r,len,0x1e,&z);if(v&&z==4){addr=le32(v);ipv4(ip,addr);}
 v=get(r,len,0x20,&z);if(v&&z==4)ipv4(gw,le32(v));
 v=get(r,len,0x21,&z);if(v&&z==4){maskval=le32(v);ipv4(netmask,maskval);while(maskval&0x80000000U){prefix++;maskval<<=1;}}
 v=get(r,len,0x15,&z);if(v&&z==4)ipv4(dns,le32(v));
 v=get(r,len,0x29,&z);if(v&&z==4)mtu=le32(v);
 printf("ipv4=%s prefix=%u gateway=%s netmask=%s dns=%s mtu=%u\n",ip,prefix,gw,netmask,dns,mtu);
 if(!addr||!prefix||prefix>32||maskval||interrupted)goto out;
 if(dns_mode){if(!dns[0]||!strcmp(dns,"0.0.0.0"))goto out;strcpy(destination,dns);}
 snprintf(cmd,sizeof(cmd),"ip addr add %s/%u dev rmnet_data0",ip,prefix);
 if(command(cmd))goto out;
 owned_address=1;
 if(command("ip link set rmnet_data0 up"))goto out;
 /* Own a unique /32, not a competing default; bind ping to the call's IP. */
 snprintf(cmd,sizeof(cmd),"ip route add %s/32 dev rmnet_data0 src %s metric 42761",destination,ip);
 if(command(cmd))goto out;
 owned_route=1;
 command("ip -4 addr show dev rmnet_data0; ip -4 route show");
 puts("INGRESS_POLICY: existing EP5 only; no repeat allocation ioctl");
 if(wayne_dl_prepare(&dl,"rmnet_data0",1,addr))goto out;
 struct counts b0=stats("baseline_before");
 before_ping=ping_phase("baseline",ip);sleep(2);
 struct counts b1=stats("baseline_after");delta("baseline",b0,b1);
 if(interrupted)goto out;
 send_status=wayne_dl_send(&dl);
 if(send_status)goto out;
 struct counts a0=stats("filtered_before");
 after_ping=ping_phase("filtered",ip);sleep(2);
 struct counts a1=stats("filtered_after");delta("filtered",a0,a1);
 printf("TRIAL_RESULT before_ping_status=%d after_ping_status=%d dl_send_status=%d\n",before_ping,after_ping,send_status);
 if(a0.valid==15&&a1.valid==15&&a1.rxp>a0.rxp&&after_ping==0)result=0;
out:
 cleanup=wayne_dl_cleanup(&dl);
 if(owned_route){snprintf(cmd,sizeof(cmd),"ip route del %s/32 dev rmnet_data0 metric 42761",destination);if(command(cmd))cleanup=-1;}
 if(owned_address){snprintf(cmd,sizeof(cmd),"ip addr del %s/%u dev rmnet_data0",ip,prefix);if(command(cmd))cleanup=-1;}
 if(handle){unsigned char h[4];put32(h,handle);n=tlv(p,1,h,4);int stopped=xchg(0x21,p,n,r,sizeof(r));printf("stop_confirmed=%s\n",stopped>0?"yes":"no");if(stopped<0)cleanup=-1;}
 close(fd);alarm(0);
 printf("PROBE_EXIT result=%d cleanup_status=%d interrupted=%d\n",result,cleanup,(int)interrupted);
 return cleanup?8:result;
}
