#include "ws63_audio_backend.h"
#include "app_init.h"
#include "soc_osal.h"

/* Distinct marker: this is an integration candidate, not a passed PCM release. */
const char ws63_audio_build_id[] = "ws63-audio-m0-candidate-1";
static int audio_task(void *unused)
{
    (void)unused;
    audio_callbacks callbacks = {0}; audio_context *context = NULL;
    audio_result r=audio_ws63_init(&callbacks,&context);
    osal_printk("[AUDIO] %s init=%d\r\n",ws63_audio_build_id,r);
    osal_printk("[AUDIO] %s\r\n",audio_ws63_backend_status());
    /* No diagnostic injection, private notifications or fabricated success.
     * Do not enable an automatic RF experiment with an incomplete backend. */
    return 0;
}
static void audio_entry(void)
{
    osal_kthread_lock();
    osal_task *task=osal_kthread_create(audio_task,NULL,"ws63_audio",0x1000);
    if (task) { (void)osal_kthread_set_priority(task,25); osal_kfree(task); }
    osal_kthread_unlock();
}
app_run(audio_entry);
