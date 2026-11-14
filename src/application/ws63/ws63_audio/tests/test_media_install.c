#define WS63_TEST_MEDIA_INSTALL 1
#define main retained_installer_models
#include "test_update_install.c"
#undef main

#include "media_install_stubs.h"
static void axes(unsigned newer,int ready)
{
    audio_iob_collect_cutover t;
    assert(ws63_native_iob_update_timeline(&m,&t)==AUDIO_OK);
    assert(t.old_origin==channel.origin_group && t.before==&channel.wire);
    if(newer)assert(t.new_origin==m.prepared.last_old_group+1u && t.after==&m.core.prepared.establish && t.new_tx_ready==ready);
    else assert(t.new_origin==t.old_origin && t.after==t.before);
}
int main(void)
{
    /* The same feature-on binary must preserve every original EMPTY model. */
    media_test=0;assert(retained_installer_models()==0);
    for(unsigned side=0;side<2;side++) {
        media_test=1;old_tx_pending=old_rx_pending=later_copies=0;setup(side,10);
        assert(m.media && epoch==1 && m.media_rx.cookie==25 && !rx_held && !tx_held && !schedule_held);
        axes(0,0);start(4,1);assert(m.core.armed && schedule_held && !tx_held && !rx_held);axes(1,0);
        poll_busy();assert(published);axes(1,1);
        const audio_iob_wire *selected=NULL;uint64_t origin=UINT64_MAX;
        assert(ws63_native_iob_update_rx_axis(&m,m.prepared.last_old_group,&selected,&origin)==AUDIO_OK &&
            selected==&channel.wire && origin==0);
        assert(ws63_native_iob_update_rx_axis(&m,m.prepared.last_old_group+1u,&selected,&origin)==AUDIO_E_BUSY && selected==&channel.wire);
        old_tx_pending=old_rx_pending=1;later_copies=2;native_finish();poll_busy();
        assert(!m.core.applied && schedule_held && !rx_held && !tx_held);
        assert(ws63_native_iob_update_rx_axis(&m,m.prepared.last_old_group+1u,&selected,&origin)==AUDIO_OK &&
            selected==&m.core.prepared.establish && origin==m.prepared.last_old_group+1u);
        programmed.map_revision=2;
        assert(ws63_native_iob_update_rx_axis(&m,m.prepared.last_old_group+1u,&selected,&origin)==AUDIO_E_STALE);
        programmed.map_revision=1;
        old_tx_pending=0;poll_busy();assert(!m.core.applied && schedule_held); /* old borrower still held */
        old_rx_pending=0;poll_busy();assert(m.core.applied && schedule_held); /* newer PD/copies still live */
        assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && m.core.finished && !schedule_held &&
            !rx_held && !tx_held && epoch==1 && !m.epoch_advanced && m.media_rx.later_copies==2 && m.media_tx.later_inflight==1);
        axes(0,0);assert(channel.origin_group==m.prepared.last_old_group+1u && channel.origin_group==m.core.origin_group);
        assert(ws63_native_iob_update_commit(&m.select,&m.core)==AUDIO_OK);
        audio_iob_update_result result;assert(audio_iob_update_take(&m.core,9,7,&result)==AUDIO_OK && result.applied);
        /* Wrong epoch cannot publish even if the underlying FIFO is empty. */
        setup(side,20);start(4,1);++epoch;poll_busy();assert(m.core.negative && !published);
        /* Restore only modeled evidence for cleanup, never a production reset. */
        epoch=1;poll_busy();assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !schedule_held);
        setup(side,30);start(4,1);poll_busy();assert(published);
        resource_bad=1;native_finish();assert(programmed.fault==AUDIO_E_STATE);
        poll_busy();poll_busy();assert(close_calls==1 && schedule_held && !rx_held && !tx_held);
        native_destroyed=1;poll_busy();assert(schedule_held); /* destruction alone is insufficient */
        end_seen=1;
        assert(audio_iob_update_poll(&m.core,++now,1)==AUDIO_OK && !schedule_held &&
            m.core.finished && !m.core.applied && m.core.needs_parent_close && epoch==1);
    }
    puts("Media installer MODEL PASS: no global drain/epoch reset, actual phase/END plus old TX take and RX borrower gates, accepted dual axes; native boundaries modeled");return 0;
}
