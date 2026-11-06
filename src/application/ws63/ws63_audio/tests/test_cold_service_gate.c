/* Real service report fence with controlled released-state/native boundaries.
 * Separate native_ssap model exercises actual deferred TX -> normal poll. */
#define main retained_session_model
#include "test_session_channel.c"
#undef main
static audio_result local_idle=AUDIO_E_BUSY;
static unsigned idle_reads;
audio_result ws63_native_ssap_local_idle(uint16_t lcid,uint32_t generation)
{assert(lcid==4 && generation==1 && !irq && tid==15);++idle_reads;return local_idle;}
audio_result ws63_control_journal_wire(ws63_control_kind k,uint32_t p,uint32_t g,uint16_t h,
    uint32_t e,uint8_t op,uint8_t error,const uint8_t *a,uint16_t n,const uint8_t *r,uint16_t m)
{(void)k;(void)p;(void)g;(void)h;(void)e;(void)op;(void)error;(void)a;(void)n;(void)r;(void)m;return AUDIO_OK;}
audio_result ws63_control_journal_immediate(uint32_t p,uint32_t g,uint16_t h,uint8_t op,uint8_t error,
    uint8_t ap1,uint8_t ap2,const uint8_t *a,uint16_t n,const uint8_t *r,uint16_t m)
{(void)ap1;(void)ap2;return ws63_control_journal_wire(WS63_CONTROL_IMMEDIATE,p,g,h,0,op,error,a,n,r,m);}
int main(void)
{
    (void)retired_detail_report;
    owner.active=channel.bound=was_ready=reported_retired=1;
    owner.generation=channel.generation=report_channel_epoch=channel.native.epoch=1;
    channel.task=15;channel.native.state=WS63_CHANNEL_CLOSED;peer.lcid=recovery_lcid=4;
    assert(audio_service_session_channel_released());
    assert(audio_service_session_report_ready(1)==AUDIO_E_BUSY && idle_reads==1);
    local_idle=AUDIO_OK;assert(audio_service_session_report_ready(1)==AUDIO_OK);
    deferred.active=1;assert(audio_service_session_report_ready(1)==AUDIO_E_BUSY);deferred.active=0;
    peer.pending=1;assert(audio_service_session_report_ready(1)==AUDIO_E_BUSY);peer.pending=0;
    follow.epoch=2;assert(audio_service_session_report_ready(1)==AUDIO_E_BUSY);follow.epoch=0;
    owner.ap[0].present=1;assert(audio_service_session_report_ready(1)==AUDIO_E_BUSY);owner.ap[0].present=0;
    channel.native.owned=1;assert(audio_service_session_report_ready(1)==AUDIO_E_BUSY);channel.native.owned=0;
    channel.fault=AUDIO_E_TIMEOUT;assert(audio_service_session_report_ready(1)==AUDIO_E_STATE);channel.fault=AUDIO_OK;
    assert(audio_service_session_report_ready(2)==AUDIO_E_STALE);
    irq=1;assert(audio_service_session_report_ready(1)==AUDIO_E_CONTEXT);irq=0;
    tid=16;assert(audio_service_session_report_ready(1)==AUDIO_E_CONTEXT);tid=15;
    channel.busy=1;assert(audio_service_session_report_ready(1)==AUDIO_E_CONTEXT);channel.busy=0;
    /* A genuinely closed parent needs the stronger existing detach fence. */
    owner.active=channel.bound=0;ssap_quiet=AUDIO_E_BUSY;
    assert(audio_service_session_report_ready(1)==AUDIO_E_BUSY);
    ssap_quiet=AUDIO_OK;assert(audio_service_session_report_ready(1)==AUDIO_OK);
    assert(owner.generation==1 && channel.native.epoch==1 && !owner.active && !channel.bound);
    puts("Service local-control/report boundary model only, no peer/RF claim");return 0;
}
