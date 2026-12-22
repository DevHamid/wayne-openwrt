#!/usr/bin/env python3
"""Add a read-only, ABI-verified Wayne IPA-v2 driver-discovery fallback.

Apply AFTER patch-mm-managed.py from the pinned r24 source. Do not accept
arbitrary null drivers or invent sysfs links. The real platform binding and
GET_EPID/GET_EP_PAIR must agree before the existing rmnet_ipa backend is used.
"""
from pathlib import Path
import sys

PROBE = r'''
/* Legacy IPA-v2 omitted SET_NETDEV_DEV. These GET operations are read-only;
 * never allocate ingress pipes or create mux children during discovery. */
int wayne_rmnet_parentless_probe(void)
{
    struct rmnet_ioctl_extended_s x = { .extended_ioctl = RMNET_IOCTL_GET_EPID };
    struct ifreq ifr = {0};
    int fd, ok;
    fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0)
        return 0;
    strcpy(ifr.ifr_name, "rmnet_ipa0");
    ifr.ifr_data = (void *)&x;
    ok = !ioctl(fd, RMNET_IOCTL_EXTENDED, &ifr) && x.u.data == 1;
    if (ok) {
        x.extended_ioctl = RMNET_IOCTL_GET_EP_PAIR;
        ok = !ioctl(fd, RMNET_IOCTL_EXTENDED, &ifr) &&
             x.u.ipa_ep_pair.consumer_pipe_num == 4 &&
             x.u.ipa_ep_pair.producer_pipe_num == 5;
    }
    close(fd);
    return ok;
}
'''

FALLBACK = '''    /* Only the parentless Wayne IPA-v2 netdev: require the real platform
     * binding AND both read-only vendor endpoint queries. Keep all other
     * missing drivers unsupported and preserve normal driver precedence. */
    if (drivers->len == 0 &&
        g_strcmp0 (mm_kernel_event_properties_get_subsystem (self->priv->properties), "net") == 0 &&
        g_strcmp0 (self->priv->sysfs_path, "/sys/devices/virtual/net/rmnet_ipa0") == 0) {
        g_autofree gchar *bound_driver = NULL;
        bound_driver = read_sysfs_attribute_link_basename (
            "/sys/bus/platform/devices/soc:qcom,rmnet-ipa", "driver");
        if (g_strcmp0 (bound_driver, "rmnet_ipa") == 0 && wayne_rmnet_parentless_probe ())
            g_ptr_array_add (drivers, g_steal_pointer (&bound_driver));
    }
'''


def patch(root):
    names = ["kerneldevice/mm-kernel-device-generic.c", "wayne-managed-ipa.h", "wayne-rmnet-managed.c"]
    paths = {name: root / "src" / name for name in names}
    texts = {name: path.read_text() for name, path in paths.items()}
    name = names[0]
    anchor = '        ptr_array_add_sysfs_attribute_link_basename (drivers, self->priv->sysfs_path, "device/driver", NULL);\n'
    include = '#include "mm-kernel-device-generic.h"\n'
    if texts[name].count(anchor) != 1 or texts[name].count(include) != 1:
        raise ValueError("expected exact managed-r24 generic driver anchors")
    if any("wayne_rmnet_parentless_probe" in text for text in texts.values()):
        raise ValueError("parentless IPA patch already applied")
    texts[name] = texts[name].replace(include, include + '#include "wayne-managed-ipa.h"\n').replace(anchor, anchor + FALLBACK)
    texts[names[1]] += "\nint wayne_rmnet_parentless_probe(void);\n"
    texts[names[2]] += PROBE
    for name, path in paths.items():
        path.write_text(texts[name])
    print("parentless Wayne IPA: platform binding + read-only endpoint verification installed")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-mm-parentless-ipa.py SOURCE")
    patch(Path(sys.argv[1]))
