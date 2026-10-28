#include "audio_iob_lifecycle.h"
#include "ws63_native_iob.h"
#include "ws63_native_iob_start.h"
#include "soc_osal.h"
#include "tcxo.h"
#include <string.h>

const char ws63_iob_lifecycle_id[]="ws63-audio-iob-lifecycle-1";
static uint16_t acb,iob=UINT16_MAX;
static uint8_t role,sent,received,acked,created,observed,stopping,done;
static uint32_t generation,unexpected_payloads;
static int loss_mode;
static uint64_t limit,stop_at;
static audio_iob_wire indication;
extern uint8_t em_get_sed_type(uint16_t);
static uint64_t now_ms(void) { return uapi_tcxo_get_us()/1000u; }
static void raw_rx(const ws63_native_rx *rx,void *user)
{ (void)rx;(void)user;++unexpected_payloads; /* no SDUs submitted in this campaign */ }
audio_result audio_iob_lifecycle_init(int parent_loss)
{
    loss_mode=parent_loss;
    osal_printk("[AUDIOCTRL] IOB_PROFILE %s scope=%s\r\n",ws63_iob_lifecycle_id,loss_mode?"normal-lifecycle-parent-loss":"normal-lifecycle-empty-frames");
    return ws63_native_iob_init(raw_rx,NULL);
}
void audio_iob_lifecycle_bind(uint16_t parent,uint8_t radio_role,uint32_t gen)
{ acb=parent;role=radio_role;generation=gen; }
static int wire_record(const char *direction,const audio_iob_wire *w)
{
    uint8_t bytes[56];size_t length=0;
    if(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,w,bytes,sizeof(bytes),&length)!=AUDIO_OK) return 0;
    osal_printk("[AUDIOCTRL] IOB_WIRE direction=%s opcode=34 payload=",direction);
    for(unsigned n=0;n<length;n++) osal_printk("%02x",bytes[n]);
    osal_printk("\r\n");return 1;
}
static audio_iob_wire candidate(const audio_radio_reference *r)
{
    audio_iob_wire w={0};w.set_id=w.group_id=1;
    w.instant=(r->remote_tick+40u*r->interval_ticks+20u)&AUDIO_RADIO_MASK;
    w.group_interval=80;w.event_interval=46;w.intra_us=w.inter_us=125;w.events=1;
    w.slot=4;w.receiver_order=1;w.first_id=w.second_id=0x123456;
    w.first_pilot=w.second_pilot=3;w.first_sdu=w.second_sdu=320;
    w.first_period_us=w.second_period_us=10000;w.first_pdu=w.second_pdu=327;
    w.first_max_time=w.second_max_time=23;w.first_new_packets=w.second_new_packets=1;
    w.first_flush=w.second_flush=1;w.first_crc=w.second_crc=0x555555;
    w.first_feedback=26;w.second_feedback=7;return w;
}
audio_result audio_iob_lifecycle_event(uint32_t gen,ws63_llcp_event event,
    uint16_t opcode,const audio_iob_wire *value)
{
    if(gen!=generation || osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(event==WS63_LLCP_TX_ACK && !role && sent && !acked && opcode==AUDIO_IOB_ESTABLISH) { acked=1;return AUDIO_OK; }
    if(event==WS63_LLCP_RX && role && opcode==AUDIO_IOB_ESTABLISH && value && !received) {
        indication=*value;received=1;limit=now_ms()+1500;
        return wire_record("rx",value)?AUDIO_OK:AUDIO_E_DATA;
    }
    return AUDIO_E_STATE;
}
int audio_iob_lifecycle_poll(void)
{
    if(osal_in_interrupt()) return AUDIO_E_CONTEXT;
    if(done) return 1;
    uint64_t t=now_ms();if(limit && t>limit) return AUDIO_E_TIMEOUT;
    if(unexpected_payloads) return AUDIO_E_DATA;
    if(!role && !sent) {
        ws63_iob_parent p;audio_result r=ws63_native_llcp_parent(acb,generation,&p);
        if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE) return 0;
        if(r!=AUDIO_OK) return r;
        indication=candidate(&p.reference);ws63_native_iob_start_plan plan;
        r=ws63_native_iob_translate(&indication,&p,uapi_tcxo_get_us(),&plan);
        if(r==AUDIO_E_BUSY) return 0;
        if(r!=AUDIO_OK) return r;
        r=ws63_native_llcp_send(acb,AUDIO_IOB_ESTABLISH,&indication);
        if(r==AUDIO_E_BUSY || r==AUDIO_E_NO_CREDIT) return 0;
        if(r!=AUDIO_OK) return r;
        sent=1;limit=t+1500;if(!wire_record("tx",&indication)) return AUDIO_E_DATA;
    }
    if(!created) {
        if(role?!received:!acked) return 0;
        ws63_iob_parent p;audio_result r=ws63_native_llcp_parent(acb,generation,&p);
        if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE) return 0;
        if(r!=AUDIO_OK) return r;
        ws63_native_iob_start_plan plan;
        r=ws63_native_iob_translate(&indication,&p,uapi_tcxo_get_us(),&plan);
        if(r==AUDIO_E_BUSY) return 0;
        if(r!=AUDIO_OK) return r;
        ws63_native_iob_build build;r=ws63_native_iob_start_negotiated(&indication,&p,&build);
        if((r==AUDIO_E_BUSY || r==AUDIO_E_STALE) && !build.retained) return 0;
        osal_printk("[AUDIOCTRL] IOB_START role=%u handle=%u result=%d native=%d installed=%u scheduled=%u retained=%u admission=%d generation=%u remote=%u local=%u fine=%u phase=%u reservation=%u irq=%d\r\n",
            role,build.handle,r,build.native_status,build.installed,build.scheduler_called,build.retained,build.admission,
            generation,plan.legacy[0],plan.legacy[17],(unsigned)((uint8_t *)plan.legacy)[72],plan.phase_us,plan.config.reservation_ticks,osal_in_interrupt());
        if(build.retained || r==AUDIO_OK) { iob=build.handle;created=1; }
        if(r!=AUDIO_OK) return r;
        limit=t+1500;
        osal_printk("[AUDIOCTRL] IOB_START_MAP ");for(unsigned n=0;n<10;n++) osal_printk("%02x",p.sed_map[n]);osal_printk("\r\n");
    }
    (void)ws63_native_iob_poll();
    if(!observed) {
        ws63_native_iob_observation observation;
        audio_result r=ws63_native_iob_observed(iob,generation,&observation);
        if(r==AUDIO_E_BUSY) return 0;
        if(r!=AUDIO_OK) return r;
        observed=1;stop_at=t+100;
        osal_printk("[AUDIOCTRL] IOB_OBSERVED role=%u handle=%u generation=%u coarse=%u fine=%u status=%u irq=%d scope=raw-valid-frame-not-PCM\r\n",
            role,iob,observation.generation,observation.coarse,observation.fine,observation.status,osal_in_interrupt());
    }
    if(!role && !stopping && t>=stop_at) {
        if(loss_mode) { stopping=1;limit=t+2000;return 2; }
        audio_result r=ws63_native_iob_stop(iob,generation,0x16,1);
        osal_printk("[AUDIOCTRL] IOB_STOP_SUBMIT role=%u handle=%u result=%d irq=%d\r\n",role,iob,r,osal_in_interrupt());
        if(r!=AUDIO_OK) return r;
        stopping=1;limit=t+2000;
    }
    audio_result closed=ws63_native_iob_unbind(iob);
    if(closed==AUDIO_E_BUSY) return 0;
    if(closed!=AUDIO_OK) return closed;
    ws63_native_stats s;ws63_native_iob_stats(&s);
    int parent_alive=ws63_native_llcp_parent_alive(acb,generation);
    uint8_t sed_type=em_get_sed_type(iob);
    osal_printk("[AUDIOCTRL] IOB_END role=%u handle=%u unbound=1 parent_alive=%d sed_type=%u queued=%u delivered=%u used=%u term_tx=%u term_ack=%u term_rx=%u term_failed=%u valid=%u invalid=%u unexpected_payloads=%u irq=%d\r\n",
        role,iob,parent_alive,sed_type,s.queued,s.delivered,s.used,s.terminate_queued,s.terminate_acked,s.terminate_received,
        s.terminate_failed,s.valid_observation,s.invalid_observation,unexpected_payloads,osal_in_interrupt());
    if(loss_mode) osal_printk("[AUDIOCTRL] IOB_CASCADE queued=%u alloc_failed=%u irq=%d\r\n",s.cascade_queued,s.cascade_alloc_failed,osal_in_interrupt());
    created=0;iob=UINT16_MAX;
    if(loss_mode) {
        if(parent_alive || s.used || unexpected_payloads || s.terminate_failed || s.terminate_queued ||
            s.terminate_acked || s.terminate_received || s.cascade_queued!=1 || sed_type) return AUDIO_E_DATA;
        done=1;return 1;
    }
    if(!parent_alive || s.used || unexpected_payloads || s.terminate_failed ||
       (role?s.terminate_received!=1:(s.terminate_queued!=1 || s.terminate_acked!=1))) return AUDIO_E_DATA;
    done=1;return 1;
}
int audio_iob_lifecycle_expects_parent_loss(void)
{ return loss_mode && created && observed; }
void audio_iob_lifecycle_abort(void)
{
    if(created) {
        audio_result r=ws63_native_iob_stop(iob,generation,0x16,0);
        osal_printk("[AUDIOCTRL] IOB_ABORT handle=%u local_stop_request=%d stopped=0\r\n",iob,r);
    }
}
