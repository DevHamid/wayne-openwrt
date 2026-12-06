#!/usr/bin/env python3
"""Compile source-derived refusal/driver-priority and GET-only probe fixtures."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("patcher", HERE / "scripts/patch-mm-parentless-ipa.py")
assert spec is not None and spec.loader is not None
patcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patcher)

PREFIX = r'''
#include <stdlib.h>
#include <string.h>
#include <stdio.h>
#define g_autofree
#define gchar char
#define g_strcmp0(a,b) strcmp((a)?(a):"",(b)?(b):"")
#define g_steal_pointer(p) (*(p))
struct array { int len; char *value; };
static int probes, verified, calls, fail_call, epid=1, rx=4, tx=5, closes, sockfail;
static const char *bound;
static const char *mm_kernel_event_properties_get_subsystem(const char *p) { return p; }
static char *read_sysfs_attribute_link_basename(const char *p,const char *a) {
 if(strcmp(p,"/sys/bus/platform/devices/soc:qcom,rmnet-ipa")||strcmp(a,"driver")) abort();
 return bound ? strdup(bound) : NULL;
}
static void g_ptr_array_add(struct array *a,char *v) { a->len++; a->value=v; }
struct priv {const char *properties,*sysfs_path;};
struct self {struct priv *priv;};
static int wayne_rmnet_parentless_probe(void) {probes++;return verified;}
static int run(const char *sub,const char *path,int len) {
 struct priv p={sub,path}; struct self s={&p},*self=&s;
 struct array arr={len,NULL},*drivers=&arr;
'''
SUFFIX = r'''
 return drivers->len;
}
int main(void) {
 const char *path="/sys/devices/virtual/net/rmnet_ipa0";
 bound="rmnet_ipa";verified=1;
 if(run("net",path,0)!=1||probes!=1)return 1;
 probes=0;
 if(run("net",path,1)!=1||probes)return 2;
 if(run("usb",path,0)||probes)return 3;
 if(run("net","/sys/devices/virtual/net/other0",0)||probes)return 4;
 bound=NULL;if(run("net",path,0)||probes)return 5;
 bound="unrelated";if(run("net",path,0)||probes)return 6;
 bound="rmnet_ipa";verified=0;if(run("net",path,0)||probes!=1)return 7;
 puts("PASS: driver priority, exact netdev/subsystem, missing/wrong binding, endpoint refusal");
 return 0;
}
'''
PROBE_PREFIX = r'''
#include <string.h>
#include <stdio.h>
#define AF_INET 2
#define SOCK_DGRAM 2
#define RMNET_IOCTL_EXTENDED 100
#define RMNET_IOCTL_GET_EPID 1
#define RMNET_IOCTL_GET_EP_PAIR 2
struct rmnet_ioctl_extended_s { unsigned extended_ioctl; union { unsigned data; struct {unsigned consumer_pipe_num,producer_pipe_num;} ipa_ep_pair;} u;};
struct ifreq {char ifr_name[16];void *ifr_data;};
static int calls,fail_call,epid=1,rx=4,tx=5,closes,sockfail;
static int socket(int a,int b,int c){return sockfail ? -1:7;}
static int close(int fd){closes++;return 0;}
static int ioctl(int fd,unsigned cmd,struct ifreq *ifr){
 struct rmnet_ioctl_extended_s *x=ifr->ifr_data;
 if(fd!=7||cmd!=RMNET_IOCTL_EXTENDED||strcmp(ifr->ifr_name,"rmnet_ipa0"))return -1;
 calls++;if(calls==fail_call)return -1;
 if(x->extended_ioctl==RMNET_IOCTL_GET_EPID)x->u.data=epid;
 else if(x->extended_ioctl==RMNET_IOCTL_GET_EP_PAIR){x->u.ipa_ep_pair.consumer_pipe_num=rx;x->u.ipa_ep_pair.producer_pipe_num=tx;}
 else return -1;
 return 0;
}
'''
PROBE_SUFFIX = r'''
int main(void){
 int i;
 for(i=0;i<7;i++){
  calls=closes=fail_call=sockfail=0;epid=1;rx=4;tx=5;
  if(i==1)epid=0;if(i==2)rx=5;if(i==3)tx=4;
  if(i==4)fail_call=1;if(i==5)fail_call=2;if(i==6)sockfail=1;
  if(wayne_rmnet_parentless_probe()!=(i==0))return i+1;
  if(closes!=(i!=6))return 10+i;
  if(calls>2)return 20+i;
 }
 puts("PASS: GET-only probe success, wrong endpoint IDs, ioctl/socket failures, descriptor cleanup");
 return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    for name, source in [("driver", PREFIX + patcher.FALLBACK + SUFFIX), ("probe", PROBE_PREFIX + patcher.PROBE + PROBE_SUFFIX)]:
        path = Path(tmp) / (name + ".c")
        path.write_text(source)
        exe = Path(tmp) / name
        subprocess.run(["cc", "-std=gnu11", "-Werror=implicit-function-declaration", str(path), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
if len(sys.argv) > 1:
    root = Path(sys.argv[1]) / "src"
    assert patcher.FALLBACK in (root / "kerneldevice/mm-kernel-device-generic.c").read_text()
    assert patcher.PROBE in (root / "wayne-rmnet-managed.c").read_text()
print("PASS: parentless IPA regression fixtures")
