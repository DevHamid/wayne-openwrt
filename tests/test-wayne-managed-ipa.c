/* Lifecycle fixture: fake RMNET and DL calls; no modem/device sockets. */
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/file.h>
#include <unistd.h>
#include "wayne-managed-ipa.h"
#include "wayne-wan-dl.h"
static int lock_fd=-1, fail_rmnet, prepares, sends, cleanups;
int __wrap_open(const char *p,int f,...){(void)p;(void)f;return ++lock_fd+20;}
int __wrap_close(int f){(void)f;return 0;}
int __wrap_flock(int f,int op){(void)f;assert(op==(LOCK_EX|LOCK_NB));return 0;}
int wayne_rmnet_ensure(void){if(fail_rmnet){errno=EPROTO;return -1;}return 0;}
int wayne_dl_prepare(struct wayne_dl *s,const char *d,unsigned mux,uint32_t ip){
    (void)d;assert(mux==1&&ip==0x0a010203);prepares++;
    s->request=calloc(1,sizeof(*s->request));assert(s->request);return 0;
}
int wayne_dl_send(struct wayne_dl *s){assert(s->request);sends++;return 0;}
int wayne_dl_cleanup(struct wayne_dl *s){cleanups++;free(s->request);return 0;}
int main(void){
    fail_rmnet=1;assert(!wayne_managed_ipa_open());assert(!prepares&&!sends&&!cleanups);
    fail_rmnet=0;struct wayne_managed_ipa *s=wayne_managed_ipa_open();assert(s);
    assert(!prepares&&!sends); /* No rule/send until WDS current settings exists. */
    assert(!wayne_managed_ipa_apply(s,0x0a010203));assert(prepares==1&&sends==1);
    assert(wayne_managed_ipa_apply(s,0x0a010203)<0);assert(prepares==1&&sends==1);
    wayne_managed_ipa_close(s);assert(cleanups==1);
    s=wayne_managed_ipa_open();assert(s);wayne_managed_ipa_close(s);assert(cleanups==2);
    puts("PASS managed lifetime: acquire failure, no premature rules, apply once, release and reconnect");
}
