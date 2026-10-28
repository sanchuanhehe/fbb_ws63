#include "audio_internal.h"
#include "soc_osal.h"
#include "tcxo.h"

static audio_context instance;
static uint8_t initialized;
static uintptr_t platform_lock(void *user) { (void)user; return osal_irq_lock(); }
static void platform_unlock(void *user, uintptr_t key) { (void)user; osal_irq_restore((unsigned int)key); }
static int platform_isr(void *user) { (void)user; return osal_in_interrupt(); }
static uint64_t platform_now(void *user) { (void)user; return uapi_tcxo_get_us(); }

const char *audio_ws63_backend_status(void)
{
    return "BLOCKED M0: SSAP method dispatch / native ISO negotiation / TX completion / encrypted ISO ABI unverified";
}

audio_result audio_ws63_init(const audio_callbacks *cb, audio_context **ctx)
{
    /* Deliberately advertise ZERO verified backend capabilities. In particular,
     * do not forward into the diagnostic start_master/slave with copied anchors,
     * nor into lm_gle_send_llcp_iob_terminate_ind (empty in this library).
     * Portable components are usable; real audio requests fail UNSUPPORTED. */
    audio_backend b = {0};
    if (!cb || !ctx) { return AUDIO_E_ARGUMENT; }
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    uintptr_t key=platform_lock(NULL);
    if (initialized) { platform_unlock(NULL,key); return AUDIO_E_STATE; }
    b.lock=platform_lock; b.unlock=platform_unlock; b.in_isr=platform_isr; b.now_us=platform_now;
    audio_result r=audio_core_init(&instance,&b,cb);
    if (r==AUDIO_OK) { initialized=1; *ctx=&instance; }
    platform_unlock(NULL,key); return r;
}
