/* Hi3372 demo_bmic_rx discovery experiment. Standard public-information
 * decoding is shared with the audio endpoint. Commands run in the AT task. */
#include <stdint.h>
#include <string.h>
#include "soc_osal.h"
#include "at.h"
#include "dut.h"
#include "bc_api.h"
#include "audio_device_info.h"
#include "ssf_config_stru.h"


enum { REPORT_CAPACITY = 8, SEEK_MS = 2000 };

typedef struct {
    uint8_t address_type;
    uint8_t address[6];
    uint8_t event;
    int8_t rssi;
    uint16_t length;
    uint8_t bytes[AUDIO_DI_INPUT_MAX];
} seek_report;

/* Exactly one request per boot. SDK callbacks have no request token.
 * Do not join two campaigns, discard callbacks or free storage on timeout. */
struct peer_record {
    uint32_t magic, version, size, phase;
    uint32_t role_rc, init_rc, stack_cb_rc, enable_rc, stack_events, stack_state;
    uint32_t registration, start, stop, states, state, reports, count, duplicate, overflow, invalid;
    uint32_t listening, copying, used;
    seek_report rows[REPORT_CAPACITY];
};
struct peer_record hi3372_pcm_record;
#define seek hi3372_pcm_record
_Static_assert(offsetof(struct peer_record, rows) == 92 && sizeof(seek_report) == 268,
               "record ABI v1");
_Static_assert(offsetof(seek_report, bytes) == 12, "report ABI");

static void report(uint8_t event, const bs_addr_t *source, const bs_scan_result_t *result,
                   uint8_t *data, uint16_t length)
{
    unsigned int irq = osal_irq_lock();
    if (!seek.listening) {
        osal_irq_restore(irq);
        return;
    }
    ++seek.reports;
    if (!source || !result || !data || !length || length > AUDIO_DI_INPUT_MAX) {
        ++seek.invalid;
        osal_irq_restore(irq);
        return;
    }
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
        if (r->event == event && r->address_type == source->type &&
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

static bool stack_enabled(void)
{
    unsigned int irq = osal_irq_lock();
    bool ready = seek.stack_events && (seek.stack_state & (BS_WORK_STATE_STACK_INIT | BS_WORK_STATE_2_4_G_ENABLED)) ==
                 (BS_WORK_STATE_STACK_INIT | BS_WORK_STATE_2_4_G_ENABLED);
    osal_irq_restore(irq);
    return ready;
}

static void state_changed(bs_phy_type_t type, bs_common_state_t state)
{
    unsigned int irq = osal_irq_lock();
    if (seek.used && type == BS_PHY_TYPE_2_4_G) {
        ++seek.states;
        seek.state = state;
    }
    osal_irq_restore(irq);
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

static at_ret_t start_seek(void)
{
    if (seek.used || !stack_enabled()) {
        return AT_RET_RUN_ERROR;
    }
    seek.used = 1;

    unsigned int irq = osal_irq_lock();
    seek.listening = 1;
    osal_irq_restore(irq);
    seek.start = bs_central_start_pair(BS_PHY_TYPE_2_4_G);
    if (seek.start == ERRCODE_SUCC) {
        osal_msleep(SEEK_MS);
    }
    irq = osal_irq_lock();
    seek.listening = 0;
    osal_irq_restore(irq);
    if (seek.start == ERRCODE_SUCC) {
        seek.stop = bs_central_stop_pair(BS_PHY_TYPE_2_4_G);
    }
    return seek.start == ERRCODE_SUCC && seek.stop == ERRCODE_SUCC ? AT_RET_OK : AT_RET_RUN_ERROR;
}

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
    static bs_livemic_callback_t callbacks = {
        .work_state_change_cb = stack_changed,
        .pairing_state_changed_cb = state_changed,
        .bs_2_4_g_scan_result_cb = report,
    };
    seek.magic = 0x374d4350u;
    seek.version = 1;
    seek.size = sizeof(seek);
    seek.phase = 1;
    seek.role_rc = seek.init_rc = seek.stack_cb_rc = seek.enable_rc = UINT32_MAX;
    seek.registration = seek.start = seek.stop = UINT32_MAX;
    errcode_t at_rc = uapi_at_cmd_table_register(commands, 2, 1);
    seek.registration = at_rc;
    osal_printk("[PCMPEER] board=demo_bmic_rx stage=discovery at_register=%x\r\n", at_rc);
    /* Use the stock BMIC role and single BGS owner, without installing the
     * product-specific vendor-data filter or confirming/pairing any address. */
    bs_config_work_mode_t mode = {.work_mode = BS_WORK_MODE_RX};
    seek.role_rc = bs_livemic_config(BS_CFG_WORK_MODE, &mode);
    if (!seek.role_rc) {
        seek.stack_cb_rc = bs_livemic_register_callback(&callbacks);
    }
    if (!seek.stack_cb_rc) {
        seek.init_rc = bs_livemic_init();
    }
    if (!seek.init_rc) {
        seek.phase = 2;
        seek.enable_rc = bs_livemic_enable(BS_PHY_TYPE_2_4_G);
    }
    if (!seek.enable_rc) {
        for (unsigned i = 0; i < 200 && !stack_enabled(); ++i) {
            osal_msleep(10);
        }
        if (stack_enabled()) {
            seek.phase = 3;
            (void)start_seek();
        }
    }
    seek.phase = 4;
}
