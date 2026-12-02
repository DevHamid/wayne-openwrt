#!/usr/bin/env python3
"""Exercise the actual QMI service callbacks in a small host-side fixture.

This is not a device test. The full kernel must separately compile in CI.
"""
import argparse
import pathlib
import subprocess
import tempfile

BASE = "351be85781b46f612765875e00832287289c12ce"
REL = "drivers/soc/qcom/qmi_interface.c"
GUARD = """\t/* NEW_SERVER may repeat a lookup result before it is withdrawn. */
\tlist_for_each_entry(svc, &qmi->lookup_results, list_node) {
\t\tif (svc->service == service &&
\t\t    svc->version == (instance & 0xff) &&
\t\t    svc->instance == (instance >> 8) &&
\t\t    svc->node == node && svc->port == port)
\t\t\treturn;
\t}

"""

def function(source, name):
    start = source.index("static void " + name + "(")
    body = source.index("{", start)
    depth = 1
    end = body + 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kernel", type=pathlib.Path)
    parser.add_argument("--source-only", action="store_true")
    args = parser.parse_args()
    source = (args.kernel / REL).read_text()
    base = subprocess.check_output(
        ["git", "-C", str(args.kernel), "show", BASE + ":" + REL], text=True
    )
    assert source.count(GUARD) == 1, "exact full-tuple guard missing"
    assert source.replace(GUARD, "", 1) == base, "unexpected changes outside guard"
    new = function(source, "qmi_recv_new_server")
    assert new.index(GUARD) < new.index("kzalloc") < new.index("ops->new_server(qmi, svc)")
    for name in ("qmi_recv_del_server", "qmi_recv_bye", "qmi_handle_net_reset"):
        assert function(source, name) == function(base, name), name + " changed"
    print("PASS: full-tuple dedupe precedes allocation/callback; DEL_SERVER/BYE/net-reset unchanged", flush=True)
    if args.source_only:
        return
    prefix = r'''
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
struct list_head { struct list_head *next, *prev; };
#define INIT_LIST_HEAD(h) ((h)->next = (h)->prev = (h))
#define container_of(p,t,m) ((t *)((char *)(p) - offsetof(t,m)))
#define list_for_each_entry(p,h,m) \
 for (struct list_head *_n=(h)->next; _n!=(h) && ((p)=container_of(_n,__typeof__(*(p)),m),1); _n=_n->next)
#define list_for_each_entry_safe(p,t,h,m) \
 for (struct list_head *_n=(h)->next,*_next; _n!=(h) && \
 ((_next=_n->next),(p)=container_of(_n,__typeof__(*(p)),m), \
 (t)=_next==(h)?NULL:container_of(_next,__typeof__(*(t)),m),1); _n=_next)
static void list_add(struct list_head *n,struct list_head *h) {
 n->next=h->next; n->prev=h; h->next->prev=n; h->next=n;
}
static void list_del(struct list_head *n) { n->prev->next=n->next; n->next->prev=n->prev; }
struct qmi_service { unsigned service,version,instance,node,port; void *priv; struct list_head list_node; };
struct qmi_handle;
struct qmi_ops {
 int (*new_server)(struct qmi_handle *,struct qmi_service *);
 void (*del_server)(struct qmi_handle *,struct qmi_service *);
 void (*bye)(struct qmi_handle *,unsigned);
};
struct qmi_handle { struct qmi_ops ops; struct list_head lookup_results; };
static bool alloc_fail;
static unsigned allocations, callbacks, deletes, byes, checks;
static int callback_result;
#define GFP_KERNEL 0
static void *kzalloc(size_t n,int flags) { (void)flags; if (alloc_fail) return NULL; allocations++; return calloc(1,n); }
#define kfree free
#define CHECK(expr) do { checks++; assert(expr); } while (0)
static int found(struct qmi_handle *q,struct qmi_service *s) { (void)q; callbacks++; s->priv=(void *)0x1234; return callback_result; }
static void gone(struct qmi_handle *q,struct qmi_service *s) { (void)q; CHECK(s->priv==(void *)0x1234); deletes++; }
static void bye(struct qmi_handle *q,unsigned node) { (void)q;(void)node;byes++; }
static void init(struct qmi_handle *q) { INIT_LIST_HEAD(&q->lookup_results); q->ops=(struct qmi_ops){found,gone,bye}; }
static unsigned count(struct qmi_handle *q) { unsigned n=0;struct qmi_service *s;list_for_each_entry(s,&q->lookup_results,list_node) n++;return n; }
'''
    suffix = r'''
int main(void) {
 struct qmi_handle q,other; struct qmi_service *s; unsigned a,c,d;
 init(&q);init(&other);
 qmi_recv_new_server(&q,49,0x201,0,36);
 CHECK(callbacks==1 && count(&q)==1);
 a=allocations;
 qmi_recv_new_server(&q,49,0x201,0,36);
 CHECK(callbacks==1 && allocations==a && count(&q)==1);
 s=container_of(q.lookup_results.next,struct qmi_service,list_node);
 CHECK(s->service==49 && s->version==1 && s->instance==2 && s->node==0 && s->port==36);
 CHECK(s->priv==(void *)0x1234);
 qmi_recv_new_server(&q,50,0x201,0,36);
 qmi_recv_new_server(&q,49,0x202,0,36);
 qmi_recv_new_server(&q,49,0x301,0,36);
 qmi_recv_new_server(&q,49,0x201,1,36);
 qmi_recv_new_server(&q,49,0x201,0,37);
 CHECK(callbacks==6 && count(&q)==6);
 qmi_recv_new_server(&other,49,0x201,0,36);
 CHECK(callbacks==7 && count(&other)==1);
 c=callbacks; qmi_recv_new_server(&q,49,0x201,0,0);
 CHECK(callbacks==c && count(&q)==6);
 qmi_recv_del_server(&q,0,36);
 CHECK(count(&q)==2);
 c=callbacks;qmi_recv_new_server(&q,49,0x201,0,36);
 CHECK(callbacks==c+1 && count(&q)==3);
 qmi_recv_bye(&q,0); CHECK(count(&q)==1 && byes==1);
 c=callbacks;qmi_recv_new_server(&q,49,0x201,0,36);
 CHECK(callbacks==c+1 && count(&q)==2);
 qmi_recv_del_server(&q,-1,-1);CHECK(count(&q)==0);
 c=callbacks;qmi_recv_new_server(&q,49,0x201,0,36);
 CHECK(callbacks==c+1 && count(&q)==1);
 qmi_recv_del_server(&q,-1,-1);
 callback_result=-1;c=callbacks;
 qmi_recv_new_server(&q,49,0x201,0,36);qmi_recv_new_server(&q,49,0x201,0,36);
 CHECK(callbacks==c+2 && count(&q)==0);
 callback_result=0;alloc_fail=true;c=callbacks;
 qmi_recv_new_server(&q,49,0x201,0,36);CHECK(callbacks==c && count(&q)==0);
 alloc_fail=false;qmi_recv_new_server(&q,49,0x201,0,36);CHECK(count(&q)==1);
 q.ops.new_server=NULL;c=callbacks;
 qmi_recv_new_server(&q,49,0x201,0,37);CHECK(callbacks==c && count(&q)==1);
 d=deletes;qmi_recv_del_server(&q,9,9);CHECK(deletes==d && count(&q)==1);
 qmi_recv_del_server(&q,-1,-1);qmi_recv_del_server(&other,-1,-1);
 CHECK(count(&q)==0 && count(&other)==0);
 printf("PASS: %u assertions; duplicate suppression, tuple distinctions, per-handle isolation, EOF, rejection/allocation retries, DEL_SERVER/BYE/reset-style invalidation\n",checks);
 return 0;
}
'''
    combined = prefix + "\n".join(function(source, name) for name in (
        "qmi_recv_new_server", "qmi_recv_del_server", "qmi_recv_bye")) + suffix
    with tempfile.TemporaryDirectory(prefix="qmi-dedupe-") as tmp:
        cfile = pathlib.Path(tmp) / "test.c"
        exe = pathlib.Path(tmp) / "test"
        cfile.write_text(combined)
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                        "-Wno-sign-compare", "-Wno-unused-but-set-variable",
                        "-fsanitize=address,undefined", "-g", str(cfile), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)

if __name__ == "__main__":
    main()
