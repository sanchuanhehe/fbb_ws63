#include "peer_protection_request.h"
#include "sle_connection_manager.h"
#include "soc_osal.h"

#if !defined(HI3372_PROTECTION_REQUEST) || HI3372_PROTECTION_REQUEST != 1 || \
    !defined(HI3372_PROTECTION_MODE) || defined(HI3372_NATIVE_INCOMING_CONTROL) || \
    defined(HI3372_READ_CAPABILITIES) || defined(HI3372_CONFIGURE_SOURCE) || \
    defined(HI3372_PUBLISH_SOURCE) || defined(HI3372_PEER_CONTROL) || defined(HI3372_NATIVE_MEDIA)
#error "Requires the isolated G parent diagnostic v1"
#endif
_Static_assert(HI3372_PROTECTION_MODE == 0 || HI3372_PROTECTION_MODE == 1, "MIC required");
_Static_assert(SLE_CRYTO_ALGO_AC1 == 1 && SLE_KEY_DERIV_ALGO_HA1 == 1 &&
               SLE_ENCRYPTION_ENABLE_INTEGRITY_CHK_ENABLE == 0 &&
               SLE_ENCRYPTION_DISABLE_INTEGRITY_CHK_ENABLE == 1, "reviewed CM enums");
_Static_assert(sizeof(hi3372_protection_record) == HI3372_PROTECTION_SIZE, "request record v1");

/* Only demo_bmic_rx libbth_gle.a b770a1dc, bmic 79ff4ed4. The build pins
 * both images. gle_sm_cmd.c.obj passes its unsubmitted request to the AA
 * constructor in gle_aa_secu_ui.c.obj. AA owns construction and cleanup,
 * then the original SM callback frees the request. */
extern void __real_gle_aa_enable_encryption(void *request);
enum { AA_ALGORITHM = 18, AA_KDF = 19, AA_INDICATOR = 20 };
hi3372_protection_record hi3372_pcm_protection_record = {
    .magic = HI3372_PROTECTION_MAGIC, .version = 1, .size = HI3372_PROTECTION_SIZE
};
#define record hi3372_pcm_protection_record

static void invalidate_locked(void)
{
    record.armed = 0;
    if (record.invalid != UINT32_MAX) ++record.invalid;
}

bool hi3372_protection_arm_locked(uint32_t generation, uint16_t handle, uint32_t mode)
{
    /* AA carries no generation. An early call or a second attempt permanently
     * disqualifies this boot, including reuse of the same connection handle. */
    if (!generation || handle == UINT16_MAX || mode != HI3372_PROTECTION_MODE ||
        record.generation || record.calls || record.invalid || record.revoked) {
        invalidate_locked();
        return false;
    }
    record.generation = generation;
    record.handle = handle;
    record.mode = mode;
    record.armed = 1;
    return true;
}

void hi3372_protection_revoke_locked(void)
{
    record.armed = 0;
    record.revoked = 1;
}

bool hi3372_protection_submitted_locked(void)
{
    return record.calls == 1 && record.selected == 1 && record.returned == 1 &&
           !record.invalid && !record.revoked;
}

void __wrap_gle_aa_enable_encryption(void *request)
{
    /* Individual volatile accesses only. Never copy or retain the request.
     * SM maps the CM algorithm and KDF enums to zero-based command fields. */
    volatile uint8_t *p = request;
    unsigned irq = osal_irq_lock();
    if (record.calls != UINT32_MAX) ++record.calls;
    if (p && record.armed && record.calls == 1 && !record.revoked && !record.invalid &&
        (uint32_t)(p[0] | ((uint16_t)p[1] << 8)) == record.handle &&
        p[AA_ALGORITHM] == SLE_CRYTO_ALGO_AC1 - 1 && p[AA_KDF] == SLE_KEY_DERIV_ALGO_HA1 - 1 &&
        p[AA_INDICATOR] == SLE_ENCRYPTION_ENABLE_INTEGRITY_CHK_ENABLE) {
        record.armed = 0;
        record.selected = 1;
        /* T/XS 10003 section 8.6.3. The baseline performs no store. */
        if (HI3372_PROTECTION_MODE == 1)
            p[AA_INDICATOR] = SLE_ENCRYPTION_DISABLE_INTEGRITY_CHK_ENABLE;
    } else {
        invalidate_locked();
    }
    osal_irq_restore(irq);
    if (!request) return; /* The pinned constructor unconditionally dereferences its input. */
    __real_gle_aa_enable_encryption(request);
    irq = osal_irq_lock();
    if (record.returned != UINT32_MAX) ++record.returned;
    osal_irq_restore(irq);
}
