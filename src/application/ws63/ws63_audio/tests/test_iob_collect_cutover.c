#include "iob_collect_compare.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static const audio_radio_task_limits limits={1000000,0,0,1};
static const audio_radio_task_sample sample={.reference={.generation=7,.sequence=4,
    .remote_tick=1288,.local_tick=1288,.observed_us=989000,.interval_ticks=80},
    .remote={1288,0},.local_tick=1288,.before_us=989995,.after_us=989999};
static void reject(const audio_iob_collect_cutover *t,unsigned first,uint64_t current,uint64_t now,audio_result want)
{
    audio_iob_collect_window v,saved;memset(&saved,0xa5,sizeof(saved));memcpy(&v,&saved,sizeof(v));
    assert(audio_iob_collect_select_cutover(t,first,&sample,7,now,&limits,current,1000,&v)==want &&
        !memcmp(&v,&saved,sizeof(v)));
}
int main(void)
{
    audio_iob_wire old={.instant=1000,.group_interval=80,.first_period_us=10000,.second_period_us=10000,
        .first_sdu=320,.second_sdu=320,.first_pdu=320,.second_pdu=320,.first_new_packets=1,
        .second_new_packets=1,.first_flush=1,.second_flush=1,.anchor_delay_us=8000,.reference_delay_us=6000};
    audio_iob_wire newer=old;
    const uint64_t origins[]={0,33,65535,UINT64_C(0x100000001),(UINT64_C(1)<<39)-10u};
    for(unsigned first=0;first<2;first++)for(unsigned o=0;o<sizeof(origins)/sizeof(origins[0]);o++) {
        uint64_t origin=origins[o],last=origin+5u;
        audio_iob_collect_cutover t={&old,&newer,origin,last+1u,1};
        audio_iob_collect_window v,legacy;
        for(int phase=-1;phase<=1;phase++) {
            newer.instant=(uint32_t)(1480+phase);
            assert(audio_iob_collect_at_origin(&old,first,origin,&sample,7,1000000,&limits,last,1000,&legacy)==AUDIO_OK);
            assert(audio_iob_collect_at_cutover(&t,first,&sample,7,1000000,&limits,last,1000,&v)==AUDIO_OK);
            assert(v.counter==last && v.group_start.coarse==1400 && v.after_us==legacy.after_us &&
                v.through_us==legacy.through_us && v.next_opening.delta_us==legacy.next_opening.delta_us+phase*125);
            assert(v.next_opening.latest_us==(uint64_t)((int64_t)legacy.next_opening.latest_us+phase*125));
            assert(audio_iob_collect_at_cutover(&t,first,&sample,7,1000000,&limits,last+1u,1000,&v)==AUDIO_OK &&
                v.counter==last+1u && v.group_start.coarse==newer.instant);
            assert(audio_iob_collect_at_origin(&newer,first,t.new_origin,&sample,7,1000000,&limits,last+1u,1000,&legacy)==AUDIO_OK);
            same_window(&legacy,&v);
        }
        /* An accepted earlier next opening cuts the LAST OLD load window.
         * No r1/cache/clock is moved to make the gap disappear. */
        newer.instant=1416;t.new_tx_ready=0;
        assert(audio_iob_collect_at_cutover(&t,first,&sample,7,999000,&limits,last,1000,&legacy)==AUDIO_OK &&
            legacy.through_us==999869 && legacy.next_opening.latest_us==1000000);
        assert(audio_iob_collect_select_cutover(&t,first,&sample,7,999869,&limits,last,1000,&v)==AUDIO_OK && v.counter==last);
        reject(&t,first,last,999870,AUDIO_E_BUSY); /* next group is not published */
        t.new_tx_ready=1;
        reject(&t,first,last,999870,AUDIO_E_BUSY); /* next opening remains ambiguous */
        reject(&t,first,last,1000000,AUDIO_E_BUSY); /* strict opening equality */
        assert(audio_iob_collect_select_cutover(&t,first,&sample,7,1000001,&limits,last,1000,&v)==AUDIO_OK &&
            v.counter==last+1u && v.after_us==1000000 && v.through_us==1004869);
        newer.instant=1481;t.new_tx_ready=0;
        reject(&t,first,last+1u,1009000,AUDIO_E_BUSY);t.new_tx_ready=1;
        reject(&t,first,last,1002870,AUDIO_E_TIMEOUT); /* old cutoff, no reassignment */
        if(origin)reject(&t,first,origin-1u,1000000,AUDIO_E_STALE);
        audio_iob_collect_cutover invalid=t;invalid.new_origin=origin;
        reject(&invalid,first,last,1000000,AUDIO_E_ARGUMENT);
        newer.first_period_us=5000;reject(&t,first,last,1000000,AUDIO_E_UNSUPPORTED);newer.first_period_us=10000;
        newer.second_flush=2;reject(&t,first,last,1000000,AUDIO_E_UNSUPPORTED);newer.second_flush=1;
        newer.instant=1384; /* new opening overlaps the old opening: no feasible window */
        reject(&t,first,last,998001,AUDIO_E_UNSUPPORTED);
    }
    /* All old-axis projections fit. The replacement next-opening projection
     * fails after the private candidate is filled. No partial public result. */
    newer=old;newer.instant=1520;
    audio_iob_collect_cutover distant={&old,&newer,0,6,1};
    const audio_radio_task_limits short_projection={20000,0,0,1};
    audio_iob_collect_window partial,saved;
    memset(&partial,0xa5,sizeof(partial));memcpy(&saved,&partial,sizeof(saved));
    assert(audio_iob_collect_at_origin(&old,1,0,&sample,7,1000000,&short_projection,5,1000,&partial)==AUDIO_OK);
    memcpy(&partial,&saved,sizeof(partial));
    assert(audio_iob_collect_at_cutover(&distant,1,&sample,7,1000000,&short_projection,5,1000,&partial)==AUDIO_E_ARGUMENT &&
        !memcmp(&partial,&saved,sizeof(partial)));
    /* 30-bit clock wrap, with a non-slot-aligned A/R source span. */
    old.instant=AUDIO_RADIO_MASK-399u;old.reference_delay_us=6001;newer=old;newer.instant=81;
    audio_iob_collect_cutover wrap={&old,&newer,0,6,1};audio_radio_task_sample wrapped=sample;
    wrapped.remote.coarse=wrapped.local_tick=wrapped.reference.remote_tick=wrapped.reference.local_tick=AUDIO_RADIO_MASK-111u;
    audio_iob_collect_window v;
    assert(audio_iob_collect_at_cutover(&wrap,0,&wrapped,7,1000000,&limits,5,1000,&v)==AUDIO_OK &&
        v.group_start.coarse==0 && v.next_opening.latest_us==1008124);
    puts("Accepted two-axis collection MODEL PASS; exact old/new global identity and boundary cutoff, no native/transaction/clock-certification claim");return 0;
}
