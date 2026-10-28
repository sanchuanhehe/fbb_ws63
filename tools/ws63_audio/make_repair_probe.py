"""Generate a clearly diagnostic native-RX test harness from preserved r40.

The old adapter observes synchronization only; its payload callback is disabled.
All APP_RX payload checks are fed exclusively by the NEW native ISR repair's
task queue. This tests the patch, not normal ISO negotiation or PCM services.
"""
from pathlib import Path

RESOURCE_FIRMWARE = 'r43resource'
CONFIG_FIRMWARE = 'r44config'
TIMING_FIRMWARE = 'r45timing'

RESOURCE_SNAPSHOT=r'''
/* Diagnostic read-only snapshots in the command worker, never radio ISR.
 * Heap and Controller samples are separate observations, not one atomic state. */
static void probe_resource_snapshot(void)
{
    uint32_t free_buffers,free_txpd,active_seds=0,active_events=0;
    unsigned int key=osal_irq_lock();
    free_buffers=list_size(hw_em_get_gle_tx_buff_free_list());
    free_txpd=list_size(hw_em_tx_desc_get_txpd_free_list());
    uint32_t handles=g_max_nb_active_link;
    if (handles>64) { osal_irq_restore(key); return; }
    for (uint16_t id=0;id<handles;id++) {
        if (em_get_sed_type(id)) { active_seds++; }
        if (evt_task_comm_env_get(id)) { active_events++; }
    }
    osal_irq_restore(key);
    LOS_MEM_POOL_STATUS heap={0};
    uint32_t heap_status=LOS_MemInfoGet(m_aucSysMem0,&heap);
    ws63_native_stats native; ws63_native_iob_stats(&native);
    /* The radio clock latch waits indefinitely when the radio domain sleeps.
     * Use always-available local TCXO time; this is not an RF reference time. */
    osal_printk("[AUDIT] RESOURCE clock_us=%u connected=%u buffers=%u txpd=%u seds=%u events=%u heap_status=%u heap_used=%u heap_free=%u heap_nodes=%u rx_used=%u rx_queued=%u rx_delivered=%u rx_released=%u\r\n",
        (uint32_t)uapi_tcxo_get_us(),g_connected,free_buffers,free_txpd,active_seds,active_events,
        heap_status,heap.uwTotalUsedSize,heap.uwTotalFreeSize,heap.uwUsedNodeNum,
        native.used,native.queued,native.delivered,native.released);
}
'''

BRIDGE=r'''
static void probe_app_receive(const ws63_iob_rx_message *, void *);
static void probe_repair_observe(const ws63_iob_rx_message *message, void *user)
{ (void)message; (void)user; } /* old queue is synchronization/control only */
static void probe_repair_receive(const ws63_native_rx *r, void *user)
{
    ws63_iob_rx_message message={0};
    message.generation=r->generation; message.handle=r->handle; message.length=r->length;
    message.status=r->status; message.coarse=r->coarse; message.fine=r->fine;
    for (uint16_t i=0;i<r->length;i++) { message.payload[i]=r->payload[i]; }
    probe_app_receive(&message,user);
}
static int probe_repair_worker(void *unused)
{
    (void)unused;
    for (;;) { (void)ws63_native_iob_poll(); osal_msleep(1); }
    return 0;
}
static void probe_repair_init(void)
{
    int r=ws63_native_iob_init(probe_repair_receive,NULL);
    osal_printk("[NATIVE] RX repair init=%d diagnostic=1 normal_negotiation=0\r\n",r);
    if (r) { return; }
    osal_task *t=osal_kthread_create(probe_repair_worker,NULL,"audio_native_rx",0x2000);
    if (t) { osal_kfree(t); }
}
static void probe_repair_detach(uint16_t id)
{
    int r=-1;
    for (unsigned i=0;i<200;i++) {
        r=ws63_native_iob_unbind(id); if (r==0) { break; } osal_msleep(10);
    }
    ws63_native_stats s; ws63_native_iob_stats(&s);
    osal_printk("[NATIVE] RX detach=%d queued=%u delivered=%u overflow=%u invalid=%u released=%u quarantined=%u used=%u high=%u\r\n",
        r,s.queued,s.delivered,s.overflow,s.invalid,s.released,s.quarantined,s.used,s.high_water);
    if (r || s.used || s.queued!=s.delivered || s.quarantined) { g_iob_needs_reset=1; }
}
'''


def generate(root: Path, output: Path, resources=False, native_config=False, timing_profile="baseline"):
    if timing_profile not in ('baseline','offset23') or (timing_profile!='baseline' and not native_config):
        raise ValueError('timing profile requires the native configuration experiment')
    original=root/'src/application/ws63/ws63_liteos_application/iso_probe.c'
    text=original.read_text()
    if 'ws63-iso-probe-fedora-r40-' not in text:
        raise RuntimeError('repair probe transformation requires preserved r40 source')
    replacements={
        '#include "ws63_iob_rx.h"':'#include "ws63_iob_rx.h"\n#include "ws63_native_iob.h"',
        'static void probe_app_receive(const ws63_iob_rx_message *message, void *context)':
            BRIDGE+'\nstatic void probe_app_receive(const ws63_iob_rx_message *message, void *context)',
        'ws63_iob_rx_init(probe_app_receive, NULL)':'ws63_iob_rx_init(probe_repair_observe, NULL)',
        'app_attach = ws63_iob_rx_attach(id);':
            'app_attach = ws63_iob_rx_attach(id);\n                int native_attach=ws63_native_iob_bind_rx(id,g_app_anchor);\n'
            '                osal_printk("[NATIVE] RX attach=%d id=%u\\r\\n",native_attach,id);\n'
            '                if (native_attach) { g_iob_needs_reset=1; }',
        'int detached = ws63_iob_rx_detach(id, 2000);':
            'int detached = ws63_iob_rx_detach(id, 2000);\n        probe_repair_detach(id);',
    }
    for before,after in replacements.items():
        if text.count(before)!=1: raise RuntimeError('r40 source anchor mismatch: '+before)
        text=text.replace(before,after)
    text=text.replace('ws63-iso-probe-fedora-r40-','ws63-iso-probe-fedora-r41native-')
    before='    osal_printk("[ISO] APP_RX_INIT status=%d\\r\\n", ws63_iob_rx_init(probe_repair_observe, NULL));'
    if text.count(before)!=1: raise RuntimeError('initialization anchor mismatch')
    text=text.replace(before,'    probe_repair_init();\n'+before)
    if resources:
        text=text.replace('#include "ws63_native_iob.h"','#include "ws63_native_iob.h"\n#include "tcxo.h"')
        before='static void probe_status(void)'
        if text.count(before)!=1: raise RuntimeError('status source anchor mismatch')
        text=text.replace(before,RESOURCE_SNAPSHOT+'\n'+before)
        before='    osal_printk("[ISO] EM size=%u sed=0x%x count=%u txpd=0x%x rxpd=0x%x\\r\\n",'
        if text.count(before)!=1: raise RuntimeError('ready-only resource anchor mismatch')
        text=text.replace(before,'    probe_resource_snapshot();\n'+before)
        text=text.replace('ws63-iso-probe-fedora-r41native-',f'ws63-iso-probe-fedora-{RESOURCE_FIRMWARE}-')
    if native_config:
        text=text.replace('#include "ws63_native_iob.h"','#include "ws63_native_iob.h"\n#include "ws63_native_iob_config.h"')
        before='    int status = role == 0 ? lm_gle_iob_start_master(&id, parameters) : lm_gle_iob_start_slave(&id, parameters);'
        after=r"""    /* Native-field experiment only. Paired anchors are diagnostic, not M1.
     * Keep r40 timing first20/event40/group80 and75-tick reservation as control;
     * replace its invalid fixed syncword and explicitly install event_count=1. */
    ws63_native_iob_config config={.generation=master_anchor ? master_anchor : 1,
        .shared_pid=0x123456,.shared_crc24=0x555555,.group_ticks=80,.event_ticks=40,
        .first_offset_ticks=20,.reservation_ticks=75,.event_count=1,.role=(uint8_t)role};
    ws63_native_iob_build built;
    int status=ws63_native_iob_start_configured(parameters,&config,&built);
    id=built.handle;
    osal_printk("[NATIVE] CONFIG status=%d native=%d id=%u generation=%u installed=%u scheduler=%u retained=%u syncword=%08x diagnostic=1 normal_negotiation=0\r\n",
        status,built.native_status,id,built.generation,built.installed,built.scheduler_called,built.retained,built.syncword);
    if (built.retained) { g_iob_needs_reset=1; }"""
        if text.count(before)!=1: raise RuntimeError('native constructor source anchor mismatch')
        if timing_profile=='offset23':
            after=after.replace('first20/event40/group80 and75-tick reservation',
                                'first23/event46/group80 and46-tick reservation')
            after=after.replace('.group_ticks=80,.event_ticks=40,','.group_ticks=80,.event_ticks=46,')
            after=after.replace('.first_offset_ticks=20,.reservation_ticks=75,',
                                '.first_offset_ticks=23,.reservation_ticks=46,')
            after=after.replace('    ws63_native_iob_build built;',
                '    osal_printk("[NATIVE] TIMING group_ticks=80 event_ticks=46 first_offset_ticks=23 reservation_ticks=46\\r\\n");\n'
                '    ws63_native_iob_build built;')
        text=text.replace(before,after)
        old=RESOURCE_FIRMWARE if resources else 'r41native'
        firmware=CONFIG_FIRMWARE if timing_profile=='baseline' else TIMING_FIRMWARE
        text=text.replace(f'ws63-iso-probe-fedora-{old}-',f'ws63-iso-probe-fedora-{firmware}-')
    output.write_text(text)
