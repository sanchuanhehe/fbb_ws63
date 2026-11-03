/* SPDX-License-Identifier: GPL-3.0-or-later
 * Headless bounded capture against the locally installed libsigrok4DSL API.
 * API/layout reference: DreamSourceLab DSView 2e9e2c8, libsigrok.h and
 * DSView/pv/data/logicsnapshot.cpp (64 consecutive bits per enabled channel).
 * This tool changes analyzer configuration only; it never operates the DUT.
 */
#include <libsigrok4DSL/libsigrok.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static atomic_int ended = 0, failed = 0;
static FILE *out;
static uint64_t bytes;
static int active;
static void cleanup(void)
{
    if (active)
        ds_release_actived_device();
    ds_lib_exit();
    if (out)
        fclose(out);
}
static void event(int e)
{
    printf("event=%d monotonic_us=%lld\n", e, (long long)g_get_monotonic_time());
    fflush(stdout);
    if (e == 102 || e == 105 || e == 106) {
        if (e != 102)
            failed = 1;
        ended = 1;
    }
}
static void feed(const struct sr_dev_inst *s, const struct sr_datafeed_packet *p)
{
    (void)s;
    if (p->type == SR_DF_LOGIC) {
        const struct sr_datafeed_logic *l = p->payload;
        if (p->status || l->data_error || l->format != LA_CROSS_DATA) {
            failed = 1;
            return;
        }
        if (fwrite(l->data, 1, l->length, out) != l->length)
            failed = 1;
        bytes += l->length;
    } else {
        printf("packet=%u status=%u\n", p->type, p->status);
        fflush(stdout);
    }
}
static int cfg(int k, GVariant *v)
{
    g_variant_ref_sink(v);
    int r = ds_set_actived_device_config(NULL, NULL, k, v);
    g_variant_unref(v);
    printf("config=%d rc=%d\n", k, r);
    return r;
}
int main(int argc, char **argv)
{
    if (argc != 5) {
        fprintf(stderr, "resource-dir device-name seconds output (seconds 0 lists only)\n");
        return 2;
    }
    char *end = NULL;
    long parsed = strtol(argv[3], &end, 10);
    if (!*argv[3] || *end || parsed < 0 || parsed > 60)
        return 2;
    int seconds = (int)parsed;
    if (seconds < 0 || seconds > 60)
        return 2;
    ds_set_firmware_resource_dir(argv[1]);
    ds_set_event_callback(event);
    ds_set_datafeed_callback(feed);
    if (ds_lib_init())
        return 1;
    struct ds_device_base_info *list = NULL;
    int n = 0;
    ds_get_device_list(&list, &n);
    ds_device_handle selected = 0;
    int matches = 0;
    for (int i = 0; i < n; i++) {
        printf("device=%s\n", list[i].name);
        if (!strcmp(list[i].name, argv[2])) {
            selected = list[i].handle;
            matches++;
        }
    }
    g_free(list);
    if (!seconds) {
        ds_lib_exit();
        return 0;
    }
    if (matches != 1 || !selected || ds_active_device(selected)) {
        ds_lib_exit();
        return 1;
    }
    active = 1;
    atexit(cleanup);
    GVariant *v = NULL;
    ds_get_actived_device_config(NULL, NULL, SR_CONF_CONN, &v);
    if (v) {
        char *p = g_variant_print(v, TRUE);
        printf("connection=%s\n", p);
        g_free(p);
        g_variant_unref(v);
    }
    if (cfg(SR_CONF_OPERATION_MODE, g_variant_new_int16(LO_OP_STREAM)) ||
        cfg(SR_CONF_SAMPLERATE, g_variant_new_uint64(1000000)) ||
        cfg(SR_CONF_LIMIT_SAMPLES, g_variant_new_uint64((uint64_t)seconds * 1000000)) ||
        cfg(SR_CONF_VTH, g_variant_new_double(1.5)))
        return 1;
    GSList *chs = ds_get_actived_device_channels();
    for (GSList *c = chs; c; c = c->next) {
        struct sr_channel *ch = c->data;
        printf("channel=%d name=%s enabled=%d\n", ch->index, ch->name, ch->enabled);
        if (ds_enable_device_channel(ch, TRUE))
            return 1;
    }
    for (int k = 0; k < 4; k++) {
        int keys[] = {SR_CONF_SAMPLERATE, SR_CONF_LIMIT_SAMPLES, SR_CONF_CHANNEL_MODE, SR_CONF_RLE};
        GVariant *q = NULL;
        int rc = ds_get_actived_device_config(NULL, NULL, keys[k], &q);
        if (!rc && q) {
            char *z = g_variant_print(q, TRUE);
            printf("read_config=%d value=%s\n", keys[k], z);
            g_free(z);
            g_variant_unref(q);
        }
    }
    ds_trigger_set_en(0);
    out = fopen(argv[4], "wbx");
    if (!out)
        return 1;
    fflush(stdout);
    int r = ds_start_collect();
    for (int i = 0; !r && !ended && i < (seconds + 10) * 10; i++)
        usleep(100000);
    if (!ended) {
        failed = 1;
        ds_stop_collect();
    }
    printf("bytes=%llu ended=%d failed=%d\n", (unsigned long long)bytes, ended, failed);
    return r || failed || !bytes;
}
