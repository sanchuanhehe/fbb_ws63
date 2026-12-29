#include "ws63_audio_periodic.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static audio_periodic_rx rx;
static uint8_t pcm[AUDIO_MAX_SDU],bad[327];
static uint64_t clock_us,slow_us;
static audio_result clock_result;
static unsigned calls,clock_reads,fail_after_callback;
static struct { uint16_t sequence,length;audio_rx_status status;uint64_t observed;audio_rx_delivery delivery; } delivered[32];
static audio_result read_clock(void *user,uint64_t *now)
{
    assert(user==&clock_us && rx.busy);++clock_reads;
    assert(audio_periodic_stop(&rx)==AUDIO_E_CONTEXT);
    assert(audio_periodic_poll_timed(&rx)==AUDIO_E_CONTEXT);
    if(clock_result!=AUDIO_OK)return clock_result;
    *now=clock_us;return AUDIO_OK;
}
static void receive(void *user,audio_stream_handle stream,const uint8_t *p,const audio_rx_info *info)
{
    assert(user==&rx && stream.id==2 && stream.generation==rx.stream.generation && calls<32);
    assert(info->time_quality==AUDIO_TIME_LOCAL && !info->reference_us && !info->time_error_us);
    assert(info->delivery.version==AUDIO_RX_DELIVERY_VERSION && info->delivery.observed_us==clock_us &&
        info->delivery.target_us<=clock_us && info->delivery.deadline_us>info->delivery.target_us);
    assert(!info->length || (p && !memcmp(p,pcm,info->length)));
    assert(audio_periodic_stop(&rx)==AUDIO_E_CONTEXT);
    assert(audio_periodic_poll_timed(&rx)==AUDIO_E_CONTEXT);
    assert(audio_periodic_push_timed(&rx,stream.generation,0,pcm,1,1,2)==AUDIO_E_CONTEXT);
    uint64_t due=33;assert(audio_periodic_next_delivery(&rx,&due)==AUDIO_E_CONTEXT && due==33);
    delivered[calls].sequence=info->sequence;delivered[calls].length=info->length;
    delivered[calls].status=info->status;delivered[calls].observed=clock_us;
    delivered[calls].delivery=info->delivery;++calls;
    assert(rx.causes.dispatch_valid+rx.causes.dispatch_invalid+rx.causes.dispatch_incomplete+
        rx.causes.dispatch_late==rx.timing.dispatches);
    assert(rx.timing.dispatch_deviation.samples==rx.timing.dispatches);
    clock_us+=slow_us;
    if(fail_after_callback)clock_result=AUDIO_E_STALE;
}
static void open_rx(uint16_t sdu,uint16_t pdu,uint32_t generation)
{
    calls=clock_reads=fail_after_callback=0;clock_us=slow_us=0;clock_result=AUDIO_OK;
    audio_callbacks cb={.receive=receive,.user=&rx};
    assert(audio_periodic_init_timed(&rx,(audio_stream_handle){generation,2},sdu,pdu,&cb,read_clock,&clock_us)==AUDIO_OK);
    assert(audio_periodic_init_timed(&rx,(audio_stream_handle){generation,2},sdu,pdu,&cb,read_clock,&clock_us)==AUDIO_E_BUSY);
}
static void push(uint64_t counter,const uint8_t *p,uint16_t n,uint64_t due,uint64_t deadline,audio_result result)
{
    unsigned before=calls;
    assert(audio_periodic_push_timed(&rx,rx.stream.generation,counter,p,n,due,deadline)==result);
    assert(calls==before); /* includes invalid, expiry, full and duplicate cases */
    const audio_periodic_causes *c=&rx.causes;
    assert(c->push_attempts==c->push_accepted+c->push_late+c->push_full+c->push_invalid+
        c->push_duplicate+c->push_stale+c->push_clock+c->push_other);
}
static void check(unsigned index,unsigned sequence,audio_rx_status status,unsigned length)
{
    assert(index<calls && delivered[index].sequence==(uint16_t)sequence &&
        delivered[index].status==status && delivered[index].length==length);
}
static void assembly_and_targets(void)
{
    open_rx(640,327,7);clock_us=10;
    push(201,pcm+327,313,100,120,AUDIO_OK);++clock_us;
    push(200,pcm,327,100,120,AUDIO_OK);
    assert(rx.stats.used==1 && rx.timing.held==1 && !calls);
    push(201,pcm+327,313,100,120,AUDIO_E_STALE);
    uint64_t due=0;assert(audio_periodic_next_delivery(&rx,&due)==AUDIO_OK && due==100);
    assert(audio_periodic_push(&rx,7,0,pcm,320,12,100)==AUDIO_E_STATE);
    assert(audio_periodic_poll(&rx,100)==AUDIO_E_STATE);
    clock_us=99;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && !calls);
    clock_us=100;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==1);
    check(0,100,AUDIO_RX_VALID,640);assert(!rx.stats.used && rx.stats.delivered==1);
    due=55;assert(audio_periodic_next_delivery(&rx,&due)==AUDIO_E_BUSY && due==55);
    push(200,pcm,327,300,400,AUDIO_E_STALE); /* completed counter cannot revive */
    /* Physical insertion order differs from delivery order. */
    push(204,pcm,327,300,320,AUDIO_OK);push(205,pcm+327,313,300,320,AUDIO_OK);
    push(202,pcm,327,200,220,AUDIO_OK);push(203,pcm+327,313,200,220,AUDIO_OK);
    clock_us=200;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==2);
    check(1,101,AUDIO_RX_VALID,640);assert(rx.stats.used==1);
    clock_us=300;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==3);
    check(2,102,AUDIO_RX_VALID,640);
    push(206,pcm,327,400,500,AUDIO_OK);clock_us=400;
    push(207,pcm+327,313,400,500,AUDIO_E_TIMEOUT); /* grace cannot finish assembly */
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==4);
    check(3,103,AUDIO_RX_LOST,0);assert(rx.timing.incomplete==1 && rx.timing.rejected_late==1);
    clock_us=450;push(208,pcm,327,500,600,AUDIO_OK);
    push(208,pcm,327,501,600,AUDIO_E_DATA); /* immutable target */
    push(208,pcm,327,500,601,AUDIO_E_DATA); /* immutable hard deadline */
    memcpy(bad,pcm,sizeof(bad));bad[0]^=1;
    push(208,bad,327,500,600,AUDIO_E_DATA);
    push(209,pcm+327,313,500,600,AUDIO_E_DATA); /* poisoned, no repair */
    clock_us=500;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==5);
    check(4,104,AUDIO_RX_INVALID,0);
    push(210,pcm,300,600,620,AUDIO_OK);push(211,pcm+327,313,600,620,AUDIO_E_DATA);
    clock_us=600;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==6);
    check(5,105,AUDIO_RX_INVALID,0);
    push(212,pcm,300,700,720,AUDIO_OK);push(213,NULL,0,700,720,AUDIO_OK);
    clock_us=700;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==7);
    check(6,106,AUDIO_RX_VALID,300);assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
static void slow_and_failed_clock(void)
{
    open_rx(320,327,7);clock_us=1;
    push(0,pcm,320,100,105,AUDIO_OK);push(1,pcm,320,110,115,AUDIO_OK);
    slow_us=20;clock_us=100;
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==2);
    check(0,0,AUDIO_RX_VALID,320);check(1,1,AUDIO_RX_LOST,0);
    assert(delivered[1].observed==120 && rx.timing.late==1 && !rx.stats.used);
    const audio_delivery_distribution *d=&rx.timing.dispatch_deviation;
    assert(d->samples==2 && d->bins[0]==1 && d->bins[1]==1 && d->cutoff==1 &&
        !d->invalid && !d->early && d->min_us==0 && d->max_us==10 &&
        d->max_generation==7 && d->max_sequence==1 && d->max_target_us==110 && d->max_observed_us==120);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
    open_rx(320,327,8);clock_us=1;
    push(0,pcm,320,100,200,AUDIO_OK);push(1,pcm,320,110,210,AUDIO_OK);
    clock_result=AUDIO_E_STALE;push(2,pcm,320,120,220,AUDIO_E_STALE);
    assert(rx.stats.used==2 && rx.timing.clock_errors==1);
    clock_result=AUDIO_OK;clock_us=100;fail_after_callback=1;
    assert(audio_periodic_poll_timed(&rx)==AUDIO_E_STALE && calls==1 && rx.stats.used==1);
    assert(rx.timing.clock_errors==2 && !rx.busy);
    assert(audio_periodic_stop(&rx)==AUDIO_OK && rx.stats.cancelled==1);
    open_rx(320,327,9);clock_us=10;push(0,pcm,320,100,200,AUDIO_OK);
    clock_us=9;assert(audio_periodic_poll_timed(&rx)==AUDIO_E_DATA && !calls && rx.stats.used==1);
    assert(rx.timing.clock_backwards==1 && audio_periodic_stop(&rx)==AUDIO_OK);
}
static void capacity_generation_and_wrap(void)
{
    open_rx(320,327,7);
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)push(i,pcm,320,1000+i,2000,AUDIO_OK);
    uint64_t next=0;
    assert(audio_periodic_next_delivery(&rx,&next)==AUDIO_OK && next==1000);
    push(12,pcm,320,1000,2000,AUDIO_E_QUEUE_FULL);
    assert(rx.stats.used==12 && rx.stats.high_water==12 && !calls);
    assert(audio_periodic_stop(&rx)==AUDIO_OK && rx.stats.cancelled==12);
    open_rx(320,327,7);
    push(0,pcm,320,100,200,AUDIO_OK);push(1,pcm,320,150,200,AUDIO_OK);
    clock_us=100;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==1);
    assert(!rx.slots[0].active && rx.stats.used==1);
    assert(audio_periodic_next_delivery(&rx,&next)==AUDIO_OK && next==150);
    clock_us=150;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==2);
    assert(audio_periodic_next_delivery(&rx,&next)==AUDIO_E_BUSY && next==150);
    clock_us=149;assert(audio_periodic_poll_timed(&rx)==AUDIO_E_DATA);
    assert(rx.timing.clock_backwards==1 && audio_periodic_stop(&rx)==AUDIO_OK);
    open_rx(320,327,7);
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)push(i,pcm,320,100,200,AUDIO_OK);
    unsigned reads=clock_reads;clock_us=100;
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==12 && !rx.stats.used &&
        rx.timing.dispatches==12 && clock_reads-reads==12);
    for(unsigned i=0;i<AUDIO_RX_SLOTS;i++)check(i,i,AUDIO_RX_VALID,320);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
    open_rx(320,327,8);
    assert(audio_periodic_push_timed(&rx,7,0,pcm,320,100,200)==AUDIO_E_STALE && !rx.stats.used);
    push(65535,pcm,320,1,2,AUDIO_OK);clock_us=1;
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK);check(0,65535,AUDIO_RX_VALID,320);
    push(65536,pcm,320,3,4,AUDIO_OK);clock_us=3;
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK);check(1,0,AUDIO_RX_VALID,320);
    push(65537,NULL,0,5,6,AUDIO_OK);clock_us=5;
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK);check(2,1,AUDIO_RX_VALID,0);
    push(65538,pcm,320,UINT64_MAX-1u,UINT64_MAX,AUDIO_OK);clock_us=UINT64_MAX;
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK);check(3,2,AUDIO_RX_LOST,0);
    assert(rx.timing.late==1 && audio_periodic_stop(&rx)==AUDIO_OK);
    audio_callbacks cb={.receive=receive,.user=&rx};
    assert(audio_periodic_init(&rx,(audio_stream_handle){7,2},320,327,&cb)==AUDIO_OK);
    assert(audio_periodic_poll_timed(&rx)==AUDIO_E_STATE);
    assert(audio_periodic_push_timed(&rx,7,0,pcm,320,1,2)==AUDIO_E_STATE);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
static void maximum_sdu(void)
{
    open_rx((uint16_t)sizeof(pcm),327,9);
    unsigned fragments=((unsigned)sizeof(pcm)+326u)/327u;
    for(unsigned j=fragments;j;j--) {
        unsigned i=j-1u,offset=i*327u,left=(unsigned)sizeof(pcm)-offset;
        push(64u*fragments+i,pcm+offset,(uint16_t)(left>327u?327u:left),100,120,AUDIO_OK);
    }
    assert(!calls && rx.stats.used==1 && rx.stats.accepted==fragments);
    clock_us=100;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==1 && !rx.stats.used);
    check(0,64,AUDIO_RX_VALID,sizeof(pcm));assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
static void reason_boundaries(void)
{
    open_rx(320,327,15);clock_us=99;
    push(0,pcm,320,100,120,AUDIO_OK); /* r1-1 accepted */
    clock_us=100;push(1,pcm,320,100,120,AUDIO_E_TIMEOUT); /* exact r1 rejected */
    clock_us=101;push(2,pcm,320,100,120,AUDIO_E_TIMEOUT);
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==1);
    assert(delivered[0].delivery.reason==AUDIO_DELIVERY_VALID &&
        delivered[0].delivery.assembly_status==AUDIO_RX_VALID);
    push(3,pcm,320,110,120,AUDIO_OK);clock_us=120;
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==2);
    assert(delivered[1].delivery.reason==AUDIO_DELIVERY_HOST_LATE &&
        delivered[1].delivery.assembly_status==AUDIO_RX_VALID && !delivered[1].length);
    /* An invalid complete copy that also misses dispatch keeps both facts. */
    clock_us=121;push(4,pcm,320,130,140,AUDIO_OK);
    memcpy(bad,pcm,sizeof(bad));bad[0]^=1;
    push(4,bad,320,130,140,AUDIO_E_DATA);clock_us=140;
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==3);
    assert(delivered[2].delivery.reason==AUDIO_DELIVERY_HOST_LATE &&
        delivered[2].delivery.assembly_status==AUDIO_RX_INVALID);
    assert(rx.causes.push_attempts==6 && rx.causes.push_accepted==3 && rx.causes.push_late==2 &&
        rx.causes.push_invalid==1 && rx.causes.dispatch_valid==1 && rx.causes.dispatch_late==2);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
    open_rx(640,327,16);clock_us=1;
    push(0,pcm,327,100,120,AUDIO_OK);clock_us=100;
    assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==1 &&
        delivered[0].delivery.reason==AUDIO_DELIVERY_INCOMPLETE &&
        delivered[0].delivery.assembly_status==AUDIO_RX_LOST && rx.causes.dispatch_incomplete==1);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
static void immutable_projection_context(void)
{
    open_rx(640,327,18);clock_us=10;
    audio_delivery_projection p={.earliest_us=90,.latest_us=100,.protocol_tick=0x3fffffff,
        .protocol_fine_us=124,.mapping_sequence=8,.schedule_epoch=4,.kind=AUDIO_DELIVERY_CONDITIONAL_PROJECTION};
    assert(audio_periodic_push_projected(&rx,18,0,pcm,327,100,120,&p)==AUDIO_OK);
    audio_delivery_projection changed=p;changed.mapping_sequence++;
    assert(audio_periodic_push_projected(&rx,18,1,pcm+327,313,100,120,&changed)==AUDIO_E_DATA);
    assert(rx.slots[0].projection.mapping_sequence==8 && rx.slots[0].mask==1);
    assert(audio_periodic_push_timed(&rx,18,1,pcm+327,313,100,120)==AUDIO_E_DATA);
    assert(audio_periodic_push_projected(&rx,18,1,pcm+327,313,100,120,&p)==AUDIO_OK);
    clock_us=100;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK && calls==1);
    const audio_delivery_projection *got=&delivered[0].delivery.projection;
    assert(got->kind==AUDIO_DELIVERY_CONDITIONAL_PROJECTION && got->earliest_us==90 && got->latest_us==100 &&
        got->protocol_tick==0x3fffffff && got->protocol_fine_us==124 &&
        got->mapping_sequence==8 && got->schedule_epoch==4);
    uint64_t attempts=rx.causes.push_attempts;
    for(unsigned n=0;n<7;n++) {
        changed=p;
        switch(n) {
        case 0:changed.earliest_us=101;break;case 1:changed.latest_us=99;break;
        case 2:changed.protocol_tick=0x40000000;break;case 3:changed.protocol_fine_us=125;break;
        case 4:changed.mapping_sequence=0;break;case 5:changed.schedule_epoch=0;break;
        default:changed.kind=2;break;
        }
        assert(audio_periodic_push_projected(&rx,18,2,pcm,327,100,120,&changed)==AUDIO_E_ARGUMENT);
    }
    assert(rx.causes.push_attempts==attempts && !rx.stats.used && calls==1);
    assert(audio_periodic_push_projected(&rx,18,2,pcm,327,100,120,&p)==AUDIO_E_TIMEOUT);
    assert(rx.timing.failure_samples==1 && rx.timing.failure[0].kind==AUDIO_PERIODIC_LATE_PUSH &&
        rx.timing.failure[0].projection.mapping_sequence==8 && rx.timing.failure[0].projection.schedule_epoch==4 &&
        rx.timing.failure[0].projection.earliest_us==90);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
static void failures_after_successful_prefix(void)
{
    open_rx(640,327,12);
    for(unsigned i=0;i<6;i++) {
        clock_us=100u*i+1u;uint64_t due=clock_us+9;
        push(2u*i,pcm,327,due,due+20,AUDIO_OK);
        push(2u*i+1u,pcm+327,313,due,due+20,AUDIO_OK);
        clock_us=due;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK);
    }
    assert(calls==6 && rx.timing.samples==4 && !rx.timing.failures);
    clock_us=600;push(12,pcm,327,600,620,AUDIO_E_TIMEOUT);
    clock_us=601;push(14,pcm,327,700,720,AUDIO_OK);
    clock_us=700;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK);
    clock_us=701;push(16,pcm,327,800,820,AUDIO_OK);push(17,pcm+327,313,800,820,AUDIO_OK);
    clock_us=820;assert(audio_periodic_poll_timed(&rx)==AUDIO_OK);
    assert(calls==8 && rx.timing.failures==3 && rx.timing.failure_samples==3 && !rx.timing.failure_overflow);
    const audio_periodic_failure *a=&rx.timing.failure[0],*b=&rx.timing.failure[1],*c=&rx.timing.failure[2];
    assert(a->kind==AUDIO_PERIODIC_LATE_PUSH && a->group==6 && a->delivery==a->observed && a->length==327);
    assert(b->kind==AUDIO_PERIODIC_INCOMPLETE && b->group==7 && b->observed==700 && !b->length);
    assert(c->kind==AUDIO_PERIODIC_LATE_DISPATCH && c->group==8 && c->observed==c->deadline && !c->length);
    assert(a->status==AUDIO_RX_LOST && b->status==AUDIO_RX_LOST && c->status==AUDIO_RX_LOST);
    assert(!a->held_us && !b->held_us && !c->held_us); /* this fixture has no completion clock */
    for(unsigned i=0;i<5;i++)push(18u+2u*i,pcm,327,800,900,AUDIO_E_TIMEOUT);
    assert(rx.timing.failures==8 && rx.timing.failure_samples==4 && rx.timing.failure_overflow==4 && calls==8);
    rx.timing.failures=rx.timing.failure_overflow=UINT32_MAX;
    push(28,pcm,327,800,900,AUDIO_E_TIMEOUT);
    assert(rx.timing.failures==UINT32_MAX && rx.timing.failure_overflow==UINT32_MAX && rx.timing.failure_saturated);
    assert(audio_periodic_stop(&rx)==AUDIO_OK);
}
static void distribution_numeric_boundaries(void)
{
    audio_delivery_distribution d={0};
    const uint64_t deltas[]={0,1,249,250,499,500,999,1000,1999,2000,3999,4000,7999,8000,UINT64_MAX};
    for(unsigned i=0;i<sizeof(deltas)/sizeof(deltas[0]);i++)
        audio_delivery_distribution_observe(&d,9,(uint16_t)(65530u+i),0,2000,deltas[i],1);
    assert(d.samples==15 && d.bins[0]==1 && d.cutoff==6 && d.max_us==UINT64_MAX &&
        d.max_sequence==8 && d.max_observed_us==UINT64_MAX && d.max_generation==9);
    for(unsigned i=1;i<8;i++)assert(d.bins[i]==2);
    audio_delivery_distribution_observe(&d,9,3,1,2,0,1); /* early, no unsigned subtraction */
    audio_delivery_distribution_observe(&d,10,4,1,1,4,1); /* broken cutoff */
    audio_delivery_distribution_observe(&d,10,5,1,2,4,0); /* unknown metadata */
    assert(d.samples==18 && d.early==1 && d.invalid==2 && d.first_generation==9 &&
        d.last_generation==10 && !d.saturated && d.min_us==0 && d.max_us==UINT64_MAX);
    d.samples=UINT32_MAX;audio_delivery_distribution before=d;
    audio_delivery_distribution_observe(&d,11,6,1,2,3,1);before.saturated=1;
    assert(!memcmp(&d,&before,sizeof(d))); /* never wrap a long-run count */
}
int main(void)
{
    for(unsigned i=0;i<sizeof(pcm);i++)pcm[i]=(uint8_t)(i*17u+3u);
    assembly_and_targets();slow_and_failed_clock();capacity_generation_and_wrap();maximum_sdu();failures_after_successful_prefix();reason_boundaries();immutable_projection_context();distribution_numeric_boundaries();
    puts("Timed task SDU delivery PASS: bounded shared slots, immutable targets, slow callbacks/clock faults/stop; no radio-time calibration claim");return 0;
}
