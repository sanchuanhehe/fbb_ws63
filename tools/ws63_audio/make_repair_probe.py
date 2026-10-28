"""Generate a clearly diagnostic native-RX test harness from preserved r40.

The old adapter observes synchronization only; its payload callback is disabled.
All APP_RX payload checks are fed exclusively by the NEW native ISR repair's
task queue. This tests the patch, not normal ISO negotiation or PCM services.
"""
from pathlib import Path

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


def generate(root: Path, output: Path):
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
    output.write_text(text)
