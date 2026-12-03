#!/usr/bin/env python3
"""Patch pristine ModemManager 1.22.0 (03f786ce) for the vendor IPA-v2 bearer.

Keep upstream libqmi WDA/WDS state machines, clients, indications and teardown.
Only QRTR + rmnet_ipa uses the fixed embedded/1,mux1 IPv4 backend. Android
IPACM DL state moves from ConnectContext to the connected bearer, never an
independent WDS helper. All anchors are checked before writing any source.
"""
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]


def replace(text, old, new, count=1):
    actual = text.count(old)
    if actual != count:
        raise ValueError(f"expected {count} anchors, got {actual}: {old!r}")
    return text.replace(old, new)


def patch(root):
    paths = ["src/mm-port-qmi.c", "src/mm-bearer-qmi.c", "src/meson.build",
             "src/kerneldevice/mm-kernel-device-generic.c",
             "src/plugins/qcom-soc/mm-broadband-modem-qmi-qcom-soc.c"]
    original = {p: (root / p).read_text() for p in paths}
    out = dict(original)
    p = "src/mm-port-qmi.c"
    text = out[p]
    text = replace(text,
        "    self->priv->endpoint_type = mm_port_net_driver_to_qmi_endpoint_type (self->priv->net_driver);",
        "    self->priv->endpoint_type = mm_port_net_driver_to_qmi_endpoint_type (self->priv->net_driver);\n"
        "    /* Vendor IPA-v2 GET_EPID=1; matches DPM and retained WDS. */\n"
        "    if (!g_strcmp0 (self->priv->net_driver, \"rmnet_ipa\"))\n"
        "        self->priv->endpoint_type = QMI_DATA_ENDPOINT_TYPE_EMBEDDED;")
    text = replace(text,
        '    if (g_strcmp0 (self->priv->net_driver, "ipa") == 0)\n        return MM_PORT_QMI_KERNEL_DATA_MODE_MUX_RMNET;',
        '    if (g_strcmp0 (self->priv->net_driver, "ipa") == 0 ||\n'
        '        g_strcmp0 (self->priv->net_driver, "rmnet_ipa") == 0)\n'
        '        return MM_PORT_QMI_KERNEL_DATA_MODE_MUX_RMNET;', 2)
    text = replace(text,
        '         ctx->data_format_combination_i <= (gint)G_N_ELEMENTS (data_format_combinations);',
        '         ctx->data_format_combination_i < (gint)G_N_ELEMENTS (data_format_combinations);')
    text = replace(text,
        '        combination = &data_format_combinations[ctx->data_format_combination_i];',
        '        combination = &data_format_combinations[ctx->data_format_combination_i];\n'
        '        /* This vendor RMNET driver supports QMAP v1, not v4/v5. */\n'
        '        if (!g_strcmp0 (self->priv->net_driver, "rmnet_ipa") &&\n'
        '            combination->wda_dap != QMI_WDA_DATA_AGGREGATION_PROTOCOL_QMAP)\n'
        '            continue;')
    text = replace(text, '    ctx->action = action;\n    ctx->step = INTERNAL_SETUP_DATA_FORMAT_STEP_FIRST;',
        '    ctx->action = (!g_strcmp0 (self->priv->net_driver, "rmnet_ipa") &&\n'
        '                   action != MM_PORT_QMI_SETUP_DATA_FORMAT_ACTION_QUERY) ?\n'
        '        MM_PORT_QMI_SETUP_DATA_FORMAT_ACTION_SET_MULTIPLEX : action;\n'
        '    ctx->step = INTERNAL_SETUP_DATA_FORMAT_STEP_FIRST;')
    text = replace(text, '    internal_reset (self,\n                    data,\n                    ctx->device,',
        '    /* Vendor pipe state survives a bearer disconnect: never delete/rearm\n'
        '     * all RMNET links in the generic reset path. */\n'
        '    if (!g_strcmp0 (self->priv->net_driver, "rmnet_ipa")) {\n'
        '        internal_setup_data_format (self, ctx->device, ctx->data, ctx->action,\n'
        '            (GAsyncReadyCallback)internal_setup_data_format_ready, task);\n'
        '        return;\n'
        '    }\n'
        '    internal_reset (self,\n                    data,\n                    ctx->device,')
    text = replace(text,
        '    task = g_task_new (self, NULL, callback, user_data);\n\n    ctx = g_slice_new0 (InternalResetContext);',
        '    task = g_task_new (self, NULL, callback, user_data);\n'
        '    /* Vendor IPA-v2 pipe and mux cache outlive MM probing/reset. */\n'
        '    if (!g_strcmp0 (self->priv->net_driver, "rmnet_ipa")) {\n'
        '        g_task_return_boolean (task, TRUE);\n'
        '        g_object_unref (task); return;\n'
        '    }\n\n    ctx = g_slice_new0 (InternalResetContext);')
    out[p] = text
    p = "src/mm-bearer-qmi.c"
    text = out[p]
    text = replace(text, '#include "mm-modem-helpers.h"',
        '#include "mm-modem-helpers.h"\n#include "wayne-managed-ipa.h"\n#include <errno.h>')
    text = replace(text, 'struct _MMBearerQmiPrivate {',
        'struct _MMBearerQmiPrivate {\n    struct wayne_managed_ipa *wayne;')
    text = replace(text, '    MMBearerQmi *self;\n    MMBaseModem *modem;\n    ConnectStep  step;',
        '    MMBearerQmi *self;\n    MMBaseModem *modem;\n    ConnectStep  step;\n    struct wayne_managed_ipa *wayne;')
    text = replace(text, 'connect_context_free (ConnectContext *ctx)\n{',
        'connect_context_free (ConnectContext *ctx)\n{\n'
        '    g_clear_pointer (&ctx->wayne, wayne_managed_ipa_close);')
    text = replace(text, '    /* setup network cancellable */',
        '    if (mm_port_get_subsys (MM_PORT (ctx->qmi)) == MM_PORT_SUBSYS_QRTR &&\n'
        '        !g_strcmp0 (mm_kernel_device_get_driver (mm_port_peek_kernel_device (ctx->data)), "rmnet_ipa")) {\n'
        '        if (!ctx->ipv4 || ctx->ipv6) {\n'
        '            g_task_return_new_error (task, MM_CORE_ERROR, MM_CORE_ERROR_UNSUPPORTED,\n'
        '                                     "Wayne IPA-v2 managed backend requires IPv4 only");\n'
        '            g_object_unref (task); return;\n'
        '        }\n'
        '        ctx->wayne = wayne_managed_ipa_open ();\n'
        '        if (!ctx->wayne) {\n'
        '            g_task_return_new_error (task, MM_CORE_ERROR, MM_CORE_ERROR_FAILED,\n'
        '                                     "Wayne IPA acquire failed: %s", g_strerror (errno));\n'
        '            g_object_unref (task); return;\n'
        '        }\n'
        '        ctx->endpoint.type = QMI_DATA_ENDPOINT_TYPE_EMBEDDED;\n'
        '        ctx->endpoint.interface_number = 1;\n'
        '        ctx->endpoint.sio_port = QMI_SIO_PORT_NONE;\n'
        '        ctx->mux_id = 1;\n'
        '        ctx->multiplex = MM_BEARER_MULTIPLEX_SUPPORT_REQUIRED;\n'
        '    }\n\n    /* setup network cancellable */')
    text = replace(text, '    case CONNECT_STEP_SETUP_LINK:\n',
        '    case CONNECT_STEP_SETUP_LINK:\n'
        '        if (ctx->wayne) {\n'
        '            /* Native RMNET and IPA mux registration were validated by acquire. */\n'
        '            ctx->link = MM_PORT (mm_port_net_new ("rmnet_data0"));\n'
        '            ctx->step++; connect_context_step (task); return;\n'
        '        }\n')
    text = replace(text,
        '            qmi_message_wds_bind_mux_data_port_input_set_mux_id (input, ctx->mux_id, NULL);',
        '            qmi_message_wds_bind_mux_data_port_input_set_mux_id (input, ctx->mux_id, NULL);\n'
        '            if (ctx->wayne)\n'
        '                qmi_message_wds_bind_mux_data_port_input_set_client_type (input, QMI_WDS_CLIENT_TYPE_TETHERED, NULL);', 2)
    text = replace(text, '        /* Port is connected; update the state */',
        '        if (ctx->wayne) {\n'
        '            struct in_addr address;\n'
        '            const gchar *str = ctx->ipv4_config ? mm_bearer_ip_config_get_address (ctx->ipv4_config) : NULL;\n'
        '            if (!str || inet_pton (AF_INET, str, &address) != 1 ||\n'
        '                wayne_managed_ipa_apply (ctx->wayne, ntohl (address.s_addr))) {\n'
        '                complete_connect (task, NULL,\n'
        '                    g_error_new (MM_CORE_ERROR, MM_CORE_ERROR_FAILED, "Wayne DL provisioning failed"));\n'
        '                return;\n'
        '            }\n'
        '            ctx->self->priv->wayne = ctx->wayne;\n'
        '            ctx->wayne = NULL;\n'
        '            mm_obj_msg (self, "Wayne managed bearer endpoint=embedded/1 mux=1 child=rmnet_data0 DL applied");\n'
        '        }\n\n        /* Port is connected; update the state */')
    text = replace(text, '            mm_port_qmi_cleanup_link (self->priv->qmi,',
        '            /* Preserve the vendor once-per-boot child/pipe registration. */\n'
        '            if (g_strcmp0 (mm_port_get_device (self->priv->link), "rmnet_data0") != 0 || !self->priv->wayne)\n'
        '                mm_port_qmi_cleanup_link (self->priv->qmi,')
    text = replace(text, '        self->priv->mux_id = QMI_DEVICE_MUX_ID_UNBOUND;',
        '        g_clear_pointer (&self->priv->wayne, wayne_managed_ipa_close);\n'
        '        self->priv->mux_id = QMI_DEVICE_MUX_ID_UNBOUND;')
    out[p] = text
    p = "src/kerneldevice/mm-kernel-device-generic.c"
    out[p] = replace(out[p],
        '    ptr_array_add_sysfs_attribute_link_basename (drivers, self->priv->sysfs_path, "driver", NULL);',
        '    ptr_array_add_sysfs_attribute_link_basename (drivers, self->priv->sysfs_path, "driver", NULL);\n'
        '    if (drivers->len == 0 &&\n'
        '        g_strcmp0 (mm_kernel_event_properties_get_subsystem (self->priv->properties), "net") == 0)\n'
        '        ptr_array_add_sysfs_attribute_link_basename (drivers, self->priv->sysfs_path, "device/driver", NULL);')
    p = "src/plugins/qcom-soc/mm-broadband-modem-qmi-qcom-soc.c"
    out[p] = replace(out[p], 'if (g_strcmp0 (net_port_driver, "ipa") == 0)',
        'if (g_strcmp0 (net_port_driver, "ipa") == 0 ||\n'
        '        g_strcmp0 (net_port_driver, "rmnet_ipa") == 0)')
    p = "src/meson.build"
    out[p] = replace(out[p], "# Additional QMI support in ModemManager\nif enable_qmi\n  sources += files(",
        "# Additional QMI support in ModemManager\nif enable_qmi\n"
        "  # Keep upstream MM gnu89; compile only the imported IPACM/RMNET glue as gnu11.\n"
        "  wayne_ipa = static_library('wayne-ipa',\n"
        "    files('wayne-managed-ipa.c', 'wayne-wan-dl.c', 'wayne-rmnet-managed.c'),\n"
        "    include_directories: top_inc, override_options: ['c_std=gnu11'])\n"
        "  deps += declare_dependency(link_with: wayne_ipa)\n"
        "  sources += files(")
    for p, text in out.items():
        (root / p).write_text(text)
    for name in ["wayne-managed-ipa.c", "wayne-managed-ipa.h", "wayne-wan-dl.c", "wayne-wan-dl.h",
                 "wayne-rmnet-managed.c", "wayne-rmnet-mux1.c"]:
        shutil.copyfile(ROOT / "tools" / name, root / "src" / name)
    # All four headers are the exact exported UAPI from the pinned driver,
    # never hand-redeclared structures. Supplied by the CI staging step.
    print("Wayne managed IPv4 bearer patch applied to pristine MM 1.22.0")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-mm-managed.py SOURCE")
    patch(pathlib.Path(sys.argv[1]))
