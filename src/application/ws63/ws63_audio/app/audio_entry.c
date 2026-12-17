#include "ws63_audio_backend.h"
#include "app_init.h"
#include "soc_osal.h"
#include "ws63_native_work.h"
#include "ws63_native_ssap.h"
#include "ws63_native_llcp.h"
#include "los_task.h"
#include "ws63_response_policy.h"
#include "ws63_rf_proof.h"
#ifdef WS63_AUDIO_BOOT_GATE
#include "ws63_boot_gate.h"
#endif
#ifdef WS63_AUDIO_PCM_SESSION
#include "audio_pcm_endpoint.h"
#include "ws63_native_deadline.h"
#endif
#ifdef WS63_AUDIO_CONTROL_NODE
#include "audio_control.h"
#else
static void audio_host_poll(void *unused)
{ (void)unused; (void)ws63_native_ssap_poll(); (void)ws63_native_llcp_poll(); }
#endif

/* Distinct marker: this is an integration candidate, not a passed PCM release. */
const char ws63_audio_build_id[] = "ws63-audio-m0-candidate-1";
static int audio_task(void *unused)
{
    (void)unused;
    audio_callbacks callbacks = {0}; audio_context *context = NULL;
#ifdef WS63_AUDIO_PCM_SESSION
    callbacks=*audio_pcm_endpoint_callbacks();
#ifdef WS63_AUDIO_PCM_SECURE
    audio_result r=audio_ws63_init_policy(&callbacks,AUDIO_SECURITY_REQUIRED,&context);
#else
    audio_result r=audio_ws63_init_policy(&callbacks,AUDIO_SECURITY_PLAINTEXT_EXPERIMENT,&context);
#endif
    if(r==AUDIO_OK)r=audio_pcm_endpoint_init(context,WS63_AUDIO_CONTROL_NODE);
    if(r==AUDIO_OK)r=ws63_native_deadline_init();
#else
    audio_result r=audio_ws63_init(&callbacks,&context);
#endif
    osal_printk("[AUDIO] %s init=%d\r\n",ws63_audio_build_id,r);
    osal_printk("[AUDIO] %s\r\n",audio_ws63_backend_status());
    if(r!=AUDIO_OK)return 0;
#ifdef WS63_AUDIO_BOOT_GATE
    do { r=ws63_boot_gate_poll();if(r==AUDIO_E_BUSY)osal_msleep(10); } while(r==AUDIO_E_BUSY);
    ws63_boot_gate_stats boot;ws63_boot_gate_get_stats(&boot);
    osal_printk("[AUDIO] STARTUP %s result=%d armed_us=%llu power_us=%llu clock_us=%llu ready_us=%llu power_status=%u clock_hz=%u power_count=%u clock_count=%u irq=0\r\n",
        "pcm_startup=ready-gate",r,(unsigned long long)boot.armed_us,(unsigned long long)boot.power_us,
        (unsigned long long)boot.clock_us,(unsigned long long)boot.ready_us,
        boot.power_status,boot.clock_hz,boot.power_count,boot.clock_count);
    if(r!=AUDIO_OK)return 0;
#else
    osal_printk("[AUDIO] STARTUP %s\r\n","pcm_startup=legacy-delay");
    osal_msleep(3000);
#endif
#ifdef WS63_AUDIO_CONTROL_NODE
#ifdef WS63_AUDIO_VENDOR_RECEIPT
    if(!ws63_rf_proof_boot())return 0;
#endif
    r=ws63_native_work_configure(ws63_audio_control_poll,NULL);
#ifdef WS63_AUDIO_PCM_RELAY_SOURCE
    if(r==AUDIO_OK)r=ws63_native_work_set_producer(audio_pcm_endpoint_produce,NULL);
#endif
#ifdef WS63_AUDIO_PCM_SOURCE_PREPARE
    if(r==AUDIO_OK)r=ws63_native_work_set_source_prepare(audio_pcm_endpoint_prepare);
#endif
#ifdef WS63_AUDIO_PCM_STOP_TEST
    if(r==AUDIO_OK && WS63_AUDIO_CONTROL_NODE==WS63_AUDIO_PCM_STOP_TEST) {
        audio_result before_init=ws63_audio_control_request_stop();
        osal_printk("[AUDIOCTRL] STOP_PREINIT result=%d node=%u tid=%ld irq=%d\r\n",
            before_init,WS63_AUDIO_CONTROL_NODE,osal_get_current_tid(),osal_in_interrupt());
        if(before_init!=AUDIO_E_STATE)return 0; /* test failure, no fake init */
    }
#endif
    if(r==AUDIO_OK) ws63_audio_control_init();
#else
    r=ws63_native_work_configure(audio_host_poll,NULL);
#endif
    osal_printk("[AUDIO] host_work_configure=%d\r\n",r);
    if(r!=AUDIO_OK) return 0;
#ifdef WS63_AUDIO_PCM_RELAY_READY_PRIORITY
    /* Cold startup only, after configure checked actual applied priority.
     * The original execute gate checks Host11 on every invocation. */
    osal_printk("[AUDIOCTRL] RELAY_READY_PRIORITY version=1 tid=%ld relay=%u host=%u native=unchanged scope=creation-not-response-bound irq=0\r\n",
        osal_get_current_tid(),(unsigned)LOS_TaskPriGet((uint32_t)osal_get_current_tid()),(unsigned)WS63_AUDIO_HOST_PRIORITY);
#endif
#ifdef WS63_AUDIO_PCM_SESSION
    r=ws63_native_work_signal_enable();
    osal_printk("[AUDIO] tx_completion_notify=%d\r\n",r);
    if(r!=AUDIO_OK)return 0;
#endif
    /* OS sleeps may round to native ticks. The one-tick fallback is a kernel
     * wait count,not a PCM period or a verified microsecond bound. Absolute
     * media deadlines use TCXO; optional idle suppression validates that axis. */
#if defined(WS63_AUDIO_PCM_SUBMIT_DRAIN) || defined(WS63_AUDIO_PCM_RX_WAKE_DRAIN)
    unsigned periodic_kick=1;
#endif
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
    unsigned timeout_kick=0; /* bootstrap still performs the original full kick */
#endif
    for(;;) {
#ifdef WS63_AUDIO_VENDOR_RECEIPT
        ws63_rf_proof_expire();
#endif
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
        if(timeout_kick)(void)ws63_native_work_kick_timeout();
        else
#endif
#if defined(WS63_AUDIO_PCM_SUBMIT_DRAIN) || defined(WS63_AUDIO_PCM_RX_WAKE_DRAIN)
        if(periodic_kick)(void)ws63_native_work_kick();
        else (void)ws63_native_work_kick_notified();
#else
        (void)ws63_native_work_kick();
#endif
#ifdef WS63_AUDIO_PCM_SESSION
        audio_result wait=ws63_native_work_wait();
        if(wait!=AUDIO_OK && wait!=AUDIO_E_TIMEOUT) {
            osal_printk("[AUDIO] tx_completion_wait=%d\r\n",wait);
            (void)ws63_native_work_stop();return 0;
        }
#if defined(WS63_AUDIO_PCM_SUBMIT_DRAIN) || defined(WS63_AUDIO_PCM_RX_WAKE_DRAIN)
        periodic_kick=wait==AUDIO_E_TIMEOUT;
#endif
#ifdef WS63_AUDIO_PCM_IDLE_TIMEOUT
        timeout_kick=wait==AUDIO_E_TIMEOUT;
#endif
#else
        (void)LOS_TaskDelay(1);
#endif
    }
    return 0;
}
static void audio_entry(void)
{
#ifdef WS63_AUDIO_BOOT_GATE
    audio_result boot=ws63_boot_gate_arm();
    if(boot!=AUDIO_OK) { osal_printk("[AUDIO] STARTUP_ARM result=%d\r\n",boot);return; }
#endif
    osal_kthread_lock();
    osal_task *task=osal_kthread_create(audio_task,NULL,"ws63_audio",0x1000);
    if (task) { (void)osal_kthread_set_priority(task,WS63_AUDIO_RELAY_PRIORITY); osal_kfree(task); }
    osal_kthread_unlock();
}
app_run(audio_entry);
