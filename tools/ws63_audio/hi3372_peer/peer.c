/* Hi3372 demo_bmic_rx discovery experiment. Standard public-information
 * decoding is shared with the audio endpoint. Commands run in the AT task. */
#include <stdint.h>
#include <string.h>
#include "soc_osal.h"
#ifdef HI3372_STOCK_ACB_OFFSET
#include "peer_iso_group.h"
#endif
#include "at.h"
#include "dut.h"
#include "sle_device_manager.h"
#include "sle_device_discovery.h"
#include "audio_device_info.h"
#include "ssf_config_stru.h"
#ifdef HI3372_PCM_CONNECT_309
#include "peer_connect.h"
#endif
#ifdef HI3372_LOCAL_FEATURE_CONTROL
#include "peer_local_features.h"
#endif


enum { REPORT_CAPACITY = 8, SEEK_MS = 2000 };

typedef struct {
    uint8_t address_type;
    uint8_t address[6];
    uint8_t event;
    int8_t rssi;
    uint8_t data_status;
    uint16_t length;
    uint8_t bytes[AUDIO_DI_INPUT_MAX];
} seek_report;

/* Exactly one request per boot. SDK callbacks have no request token.
 * Do not join two campaigns, discard callbacks or free storage on timeout. */
struct peer_record {
    uint32_t magic, version, size, phase;
    uint32_t device_cb_rc, discovery_cb_rc, param_rc, enable_rc, stack_events, stack_state;
    uint32_t registration, start, stop, states, state, reports, count, duplicate, overflow, invalid;
    uint32_t listening, copying, used;
    uint32_t disable_events, disable_result, power_events, power_result;
    seek_report rows[REPORT_CAPACITY];
};
struct peer_record hi3372_pcm_record;
#define seek hi3372_pcm_record
_Static_assert(offsetof(struct peer_record, rows) == 108 && sizeof(seek_report) == 268,
               "record ABI v2");
_Static_assert(offsetof(seek_report, bytes) == 12, "report ABI");

_Static_assert(sizeof(sle_seek_param_t) == 20 && offsetof(sle_seek_param_t, seek_type) == 4 &&
               offsetof(sle_seek_param_t, seek_window) == 14, "sle_srv_dd scan config ABI");
_Static_assert(sizeof(sle_announce_seek_callbacks_t) == 32 &&
               offsetof(sle_announce_seek_callbacks_t, seek_result_cb) == 24, "sle_srv_dd callback ABI");
_Static_assert(offsetof(sle_seek_result_info_t, addr) == 1 && offsetof(sle_seek_result_info_t, rssi) == 15 &&
               offsetof(sle_seek_result_info_t, data_length) == 17 && offsetof(sle_seek_result_info_t, data) == 20,
               "sle_srv_dd report ABI");

static void report(sle_seek_result_info_t *result)
{
    unsigned int irq = osal_irq_lock();
    if (!seek.listening) {
        osal_irq_restore(irq);
        return;
    }
    ++seek.reports;
    if (!result || !result->data || !result->data_length) {
        ++seek.invalid;
        osal_irq_restore(irq);
        return;
    }
    const sle_addr_t *source = &result->addr;
    const uint8_t *data = result->data;
    uint16_t length = result->data_length;
    uint8_t event = result->event_type;
    if (seek.copying) {
        ++seek.overflow;
        osal_irq_restore(irq);
        return;
    }
    seek.copying = 1;
    osal_irq_restore(irq);
    unsigned i;
    for (i = 0; i < seek.count; ++i) {
        const seek_report *r = &seek.rows[i];
        if (r->event == event && r->data_status == result->data_status && r->address_type == source->type &&
            memcmp(r->address, source->addr, sizeof(r->address)) == 0 &&
            r->length == length && memcmp(r->bytes, data, length) == 0) {
            break;
        }
    }
    bool publish = i == seek.count && i < REPORT_CAPACITY;
    if (publish) {
        seek_report *r = &seek.rows[i];
        r->address_type = source->type;
        memcpy(r->address, source->addr, sizeof(r->address));
        r->event = event;
        r->data_status = result->data_status;
        r->rssi = result->rssi;
        r->length = length;
        memcpy(r->bytes, data, length);
    }
    irq = osal_irq_lock();
    if (publish) {
        ++seek.count;
    } else if (i < seek.count) {
        ++seek.duplicate;
    } else {
        ++seek.overflow;
    }
    seek.copying = 0;
    osal_irq_restore(irq);
}

static void stack_changed(uint8_t state)
{
    unsigned int irq = osal_irq_lock();
    ++seek.stack_events;
    seek.stack_state = state;
    osal_irq_restore(irq);
}

static void power_on(uint8_t status)
{
    unsigned int irq = osal_irq_lock();
    ++seek.power_events;
    seek.power_result = status;
    osal_irq_restore(irq);
}

static void scan_started(errcode_t status)
{
    unsigned int irq = osal_irq_lock();
    ++seek.states;
    seek.state = status;
    osal_irq_restore(irq);
}

static void scan_stopped(errcode_t status)
{
    unsigned int irq = osal_irq_lock();
    ++seek.disable_events;
    seek.disable_result = status;
    osal_irq_restore(irq);
}

static bool received(const uint32_t *count)
{
    unsigned int irq = osal_irq_lock();
    bool seen = *count != 0;
    osal_irq_restore(irq);
    return seen;
}

static bool wait_callback(const uint32_t *count)
{
    for (unsigned i = 0; i < 200 && !received(count); ++i) {
        osal_msleep(10);
    }
    return received(count);
}

static at_ret_t read_seek(void)
{
    unsigned int irq = osal_irq_lock();
    uint32_t states = seek.states;
    uint32_t state = seek.state;
    if (seek.listening || seek.copying) {
        osal_irq_restore(irq);
        return AT_RET_CMD_IN_PROGRESS_BLOCK;
    }
    osal_irq_restore(irq);
    uapi_at_print("+PCMSEEK: used=%u register=%x start=%x stop=%x states=%u state=%u reports=%u kept=%u duplicate=%u overflow=%u invalid=%u\r\n",
                  seek.used, seek.registration, seek.start, seek.stop, states, state,
                  seek.reports, seek.count, seek.duplicate, seek.overflow, seek.invalid);
    /* Snapshot bytes are immutable when listening has ended. UART output
     * happens after the active window. Preserve the original report bytes. */
    for (unsigned i = 0; i < seek.count; ++i) {
        const seek_report *r = &seek.rows[i];
        const uint8_t *a = r->address;
        audio_device_info parsed;
        audio_result rc = audio_device_info_decode(r->bytes, r->length, &parsed);
        uapi_at_print("+PCMREPORT: slot=%u type=%u addr_sdk=%02x%02x%02x%02x%02x%02x event=%u rssi=%d len=%u decode=%d services=%u streams=%u bytes=",
                      i, r->address_type, a[0], a[1], a[2], a[3], a[4], a[5],
                      r->event, (int)r->rssi, r->length, (int)rc,
                      rc == AUDIO_OK ? parsed.services : 0,
                      rc == AUDIO_OK ? parsed.streams.supported : 0);
        for (unsigned j = 0; j < r->length; ++j) {
            uapi_at_print("%02x", r->bytes[j]);
        }
        uapi_at_print("\r\n");
    }
    return AT_RET_OK;
}

#ifndef HI3372_LOCAL_FEATURE_CONTROL
static void start_seek(void)
{
    sle_seek_param_t config = {.own_addr_type = SLE_ADDRESS_TYPE_PUBLIC,
        .seek_filter_policy = SLE_SEEK_FILTER_ALLOW_ALL, .seek_phys = SLE_SEEK_PHY_1M,
        .seek_type = {SLE_SEEK_ACTIVE}, .seek_interval = {800}, .seek_window = {800}};
    seek.param_rc = sle_set_seek_param(&config);
    if (seek.param_rc != ERRCODE_SUCC) return;
    seek.used = 1;
    unsigned int irq = osal_irq_lock();
    seek.listening = 1;
    osal_irq_restore(irq);
    seek.start = sle_start_seek();
    if (seek.start == ERRCODE_SUCC) {
        if (wait_callback(&seek.states) && seek.state == ERRCODE_SUCC) {
            osal_msleep(SEEK_MS);
        }
        seek.stop = sle_stop_seek();
        if (seek.stop == ERRCODE_SUCC) (void)wait_callback(&seek.disable_events);
    }
    irq = osal_irq_lock();
    seek.listening = 0;
    osal_irq_restore(irq);
}
#endif

/* Read existing SSF configuration without changing it. The query ABI can
 * return success when its list is shorter than the reported count; retain
 * untouched records as unknown and never infer PCM transmission from ID 0. */
static at_ret_t read_profile(void)
{
    enum { MAX_CODECS = 8 };
    struct {
        uint16_t count;
        sle_config_as_codec_cap_param_t rows[MAX_CODECS];
    } caps;
    _Static_assert(offsetof(__typeof__(caps), rows) == offsetof(sle_config_as_codec_capability_set_t, capability),
                   "SDK capability array offset");
    uint16_t count = 0;
    uint16_t size = sizeof(count);
    errcode_t rc = bs_sle_get_config(SLE_CONFIG_AS_CODEC_CAPABILITY_COUNT, &count, &size);
    uapi_at_print("+PCMPROFILE: count_rc=%x count=%u size=%u\r\n", rc, count, size);
    if (rc != ERRCODE_SUCC || size != sizeof(count) || !count || count > MAX_CODECS) {
        return AT_RET_RUN_ERROR;
    }
    memset(&caps, 0xa5, sizeof(caps));
    caps.count = count;
    uint16_t expected = (uint16_t)(offsetof(__typeof__(caps), rows) + count * sizeof(caps.rows[0]));
    size = expected;
    rc = bs_sle_get_config(SLE_CONFIG_AS_CODEC_CAPABILITY, &caps, &size);
    uapi_at_print("+PCMPROFILE: data_rc=%x size=%u\r\n", rc, size);
    if (rc != ERRCODE_SUCC || size != expected || caps.count != count) {
        return AT_RET_RUN_ERROR;
    }
    bool valid = true;
    for (unsigned i = 0; i < count; ++i) {
        const sle_config_as_codec_cap_param_t *r = &caps.rows[i];
        if (r->id == 0xa5) {
            valid = false;
        }
        uapi_at_print("+PCMCODEC: index=%u id=%u rate_bits=%x depth_bits=%x channel_bits=%x\r\n",
                      i, r->id, r->samp_freq, r->samp_dep, r->channel);
    }
    return valid ? AT_RET_OK : AT_RET_RUN_ERROR;
}

void hi3372_pcm_peer_init(void)
{
    static const at_cmd_entry_t commands[] = {{
        .name = "PCMSEEK", .cmd_id = 0, .attribute = DUT_CMD_LEVEL_WHITELIST,
        .cmd = read_seek, .read = read_seek,
    }, {
        .name = "PCMPROFILE", .cmd_id = 1, .attribute = DUT_CMD_LEVEL_WHITELIST,
        .cmd = read_profile,
    }};
    static sle_dev_manager_callbacks_t device_callbacks = {.sle_power_on_cb = power_on, .sle_enable_cb = stack_changed};
    static sle_announce_seek_callbacks_t discovery = {
        .seek_enable_cb = scan_started, .seek_disable_cb = scan_stopped, .seek_result_cb = report};
    seek.magic = 0x374d4350u;
    seek.version = 2;
    seek.size = sizeof(seek);
    seek.phase = 1;
    seek.device_cb_rc = seek.discovery_cb_rc = seek.param_rc = seek.enable_rc = UINT32_MAX;
    seek.start = seek.stop = seek.power_result = seek.disable_result = seek.stack_state = seek.state = UINT32_MAX;
    seek.registration = uapi_at_cmd_table_register(commands, 2, 1);
#ifdef HI3372_PCM_CONNECT_309
    hi3372_peer_connection_init();
#endif
    seek.device_cb_rc = sle_dev_manager_register_callbacks(&device_callbacks);
    if (seek.device_cb_rc == ERRCODE_SUCC) {
        seek.discovery_cb_rc = sle_announce_seek_register_callbacks(&discovery);
    }
    if (seek.discovery_cb_rc == ERRCODE_SUCC) {
        seek.phase = 2;
        seek.enable_rc = enable_sle();
    }
    if (seek.enable_rc == ERRCODE_SUCC && wait_callback(&seek.stack_events) &&
        seek.stack_state == SLE_ENABLE_DISABLE_SUCCESS) {
        seek.phase = 3;
#ifdef HI3372_LOCAL_FEATURE_CONTROL
        hi3372_peer_read_local_features();
#else
#ifdef HI3372_STOCK_ACB_OFFSET
        bool offset_ready = hi3372_peer_apply_stock_acb_offset();
#ifdef HI3372_STOCK_ACB_OFFSET_PHASE_CONTROL
        if (!offset_ready) offset_ready = hi3372_peer_stock_acb_offset_phase_retired();
#endif
        if (offset_ready) start_seek();
#else
        start_seek();
#endif
#endif
    }
    seek.phase = 4;
#ifdef HI3372_PCM_CONNECT_309
    /* Report bytes are stable after a successful stop and the final writer's
     * publication. Incomplete scans retain evidence and cannot select a peer. */
    unsigned int irq = osal_irq_lock();
    bool complete = seek.start == ERRCODE_SUCC && seek.states == 1 && seek.state == ERRCODE_SUCC &&
                    seek.stop == ERRCODE_SUCC && seek.disable_events == 1 &&
                    seek.disable_result == ERRCODE_SUCC && !seek.listening && !seek.copying &&
                    !seek.invalid && !seek.overflow;
    osal_irq_restore(irq);
    uint32_t matched = UINT32_MAX;
    for (unsigned i = 0; complete && i < seek.count; ++i) {
        const seek_report *r = &seek.rows[i];
        if (hi3372_peer_candidate(r->address_type, r->address, r->data_status, r->bytes, r->length)) {
            matched = i;
            break;
        }
    }
    hi3372_peer_connect_after_scan(complete, matched);
#endif
}
