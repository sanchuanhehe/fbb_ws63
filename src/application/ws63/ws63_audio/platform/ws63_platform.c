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
    return "INCOMPLETE: PCM service / standard ISO SDU adapter / encrypted ISO not integrated; private control/PDU exercises only";
}

audio_result audio_ws63_init(const audio_callbacks *cb, audio_context **ctx)
{
    /* Public service integration remains incomplete. Private native RX,
     * negotiated start/terminate and bounded TX do not establish the complete
     * backend contract. Advertise zero capabilities until service/SDU/security
     * admission is connected; real audio requests fail UNSUPPORTED. */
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
