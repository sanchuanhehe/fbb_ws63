#include "audio_iob_lifecycle.h"
#include "ws63_native_iob.h"
#include "ws63_native_iob_start.h"
#include "ws63_native_channel.h"
#include "soc_osal.h"
#include "tcxo.h"
#include "audio_control.h"
#include "ws63_native_hci.h"
#include "audio_pdu_exercise.h"
#include <string.h>

const char ws63_iob_lifecycle_id[]="ws63-audio-iob-lifecycle-1";
static uint16_t acb,iob=UINT16_MAX;
static uint8_t role,sent,received,acked,created,observed,stopping,done;
static uint32_t generation,unexpected_payloads;
static int loss_mode;
static int live_map_mode;
static int pcm_mode,pcm_open;
static audio_result pcm_verdict;
static unsigned map_after,map_complete,map_submitted;
static uint64_t map_after_at;
static uint64_t limit,stop_at;
static audio_iob_wire indication;
static ws63_native_channel channel;
static uint8_t aborting,abort_reported;
extern uint8_t em_get_sed_type(uint16_t);
static uint64_t now_ms(void) { return uapi_tcxo_get_us()/1000u; }
static void raw_rx(const ws63_native_rx *rx,void *user)
{ (void)user;if(pcm_mode)audio_pdu_exercise_receive(rx);else ++unexpected_payloads; }
audio_result audio_iob_lifecycle_init(int parent_loss,int live_map,int pcm_pdu)
{
    loss_mode=parent_loss;
    live_map_mode=live_map;
    pcm_mode=pcm_pdu;
    osal_printk("[AUDIOCTRL] IOB_PROFILE %s scope=%s\r\n",ws63_iob_lifecycle_id,loss_mode?"normal-lifecycle-parent-loss":pcm_mode?"normal-lifecycle-periodic-PDU":"normal-lifecycle-empty-frames");
    return ws63_native_iob_init(raw_rx,NULL);
}
static audio_result event_map_record(unsigned sample)
{
    ws63_iob_map_status m;
    audio_result r=ws63_native_iob_map_status(iob,generation,&m);
    if(r!=AUDIO_OK) return r;
    ws63_native_stats s;ws63_native_iob_stats(&s);
    osal_printk("[AUDIOCTRL] IOB_MAP sample=%u generation=%u events=%u switches=%u revision=%u instant=%u ref=%u age=%u begin=%u fault=%d frames=%u map=",
        sample,m.generation,m.events,m.switches,m.revision,m.instant,m.reference_sequence,(unsigned)m.reference_age_us,
        m.remote_begin,m.fault,s.valid_frames);
    for(unsigned n=0;n<10;n++) osal_printk("%02x",m.sed_map[n]);
    osal_printk(" irq=%d scope=installed-map-empty-frames\r\n",osal_in_interrupt());
    ws63_audio_control_log_map_selected("LIVE_MAP",sample,m.revision);
    if(sample==2) {
        osal_printk("[AUDIOCTRL] IOB_RX_COUNTS descriptors=%u valid=%u errors=%u last_status=%u irq=%d\r\n",
            s.rx_descriptors,s.valid_frames,s.rx_error_frames,s.last_rx_status,osal_in_interrupt());
        osal_printk("[AUDIOCTRL] IOB_CLOCK adjustments=%u acquisition=%u irq=%d\r\n",
            m.clock_adjustments,m.acquisition_adjustments,osal_in_interrupt());
        for(unsigned n=0;n<m.startup_count;n++) {
            const ws63_iob_event_observation *o=&m.startup[n];
            osal_printk("[AUDIOCTRL] IOB_EVENT sample=%u local=%u fine=%u event=%u data_id=%u window=%u offset=%u irq=%d\r\n",
                n,o->local_tick,o->fine,o->event,o->data_id,o->rx_window,o->clock_offset,osal_in_interrupt());
        }
    }
    return m.fault;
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
static audio_result event_map_evidence(void)
{
    ws63_iob_map_status m;audio_result r=ws63_native_iob_map_status(iob,generation,&m);
    if(r!=AUDIO_OK)return r;
    osal_printk("[AUDIOCTRL] IOB_EVENT_MAPS generation=%u role=%u anchor=%u group=%u count=%u events=%u fault=%d irq=%d\r\n",
        generation,role,indication.instant,indication.group_interval,m.startup_count,m.events,m.fault,osal_in_interrupt());
    for(unsigned n=0;n<m.startup_count;n++) {
        const ws63_iob_event_observation *o=&m.startup[n];char hex[21];
        static const char digits[]="0123456789abcdef";
        for(unsigned j=0;j<10;j++) { hex[j*2]=digits[o->sed_map[j]>>4];hex[j*2+1]=digits[o->sed_map[j]&15]; }hex[20]=0;
        osal_printk("[AUDIOCTRL] IOB_EVENT_MAP sample=%u local=%u event=%u remote=%u fine=%u revision=%u instant=%u ref=%u age=%u span=%u before=%u after=%u native=%d map=%s irq=%d\r\n",
            n,o->local_tick,o->event,o->remote_tick,o->remote_fine,o->revision,o->instant,o->reference_sequence,
            (unsigned)o->reference_age_us,o->span_us,o->map_before_native,o->map_after_native,o->native_result,hex,osal_in_interrupt());
    }
    return AUDIO_OK;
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
        audio_result r;
        if(channel.state==WS63_CHANNEL_EMPTY) {
            ws63_iob_parent p;r=ws63_native_llcp_parent(acb,generation,&p);
            if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE)return 0;
            if(r!=AUDIO_OK)return r;
            r=ws63_native_channel_open(&channel,1,&indication,&p);
            if(r==AUDIO_E_BUSY)return 0;
            if(r!=AUDIO_OK)return r;
            osal_printk("[AUDIOCTRL] IOB_OWNER_OPEN epoch=%u generation=%u accepted=1 native_owned=%u irq=%d\r\n",
                channel.epoch,generation,channel.owned,osal_in_interrupt());
        }
        r=ws63_native_channel_poll(&channel);
        if(!channel.owned)return r==AUDIO_E_BUSY?0:r;
        ws63_native_iob_build build=channel.build;
        ws63_native_iob_start_plan plan=channel.plan;
        ws63_iob_parent p=channel.parent;
        audio_result construction=channel.fault;
        osal_printk("[AUDIOCTRL] IOB_START role=%u handle=%u result=%d native=%d installed=%u scheduled=%u retained=%u admission=%d generation=%u remote=%u local=%u fine=%u phase=%u reservation=%u irq=%d\r\n",
            role,build.handle,construction,build.native_status,build.installed,build.scheduler_called,build.retained,build.admission,
            generation,plan.legacy[0],plan.legacy[17],(unsigned)((uint8_t *)plan.legacy)[72],plan.phase_us,plan.config.reservation_ticks,osal_in_interrupt());
        iob=build.handle;created=1;
        if(construction!=AUDIO_OK)return construction;
        limit=t+((live_map_mode || pcm_mode)?4000u:1500u);
        if(pcm_mode) { r=audio_pdu_exercise_begin(iob,generation,role);if(r!=AUDIO_OK)return r;pcm_open=1; }
        osal_printk("[AUDIOCTRL] IOB_START_MAP ");for(unsigned n=0;n<10;n++) osal_printk("%02x",p.sed_map[n]);osal_printk("\r\n");
    }
    audio_result channel_result=ws63_native_channel_poll(&channel);
    if(channel_result!=AUDIO_OK && channel_result!=AUDIO_E_BUSY)return channel_result;
    if(!observed) {
        if(channel.state!=WS63_CHANNEL_LINK_READY)return 0;
        ws63_native_iob_observation observation=channel.observation;
        observed=1;stop_at=t+(pcm_mode?1400u:100u);
        osal_printk("[AUDIOCTRL] IOB_OWNER_READY epoch=%u generation=%u native_owned=%u irq=%d scope=link-not-PCM\r\n",
            channel.epoch,generation,channel.owned,osal_in_interrupt());
        osal_printk("[AUDIOCTRL] IOB_OBSERVED role=%u handle=%u generation=%u coarse=%u fine=%u status=%u irq=%d scope=raw-valid-frame-not-PCM\r\n",
            role,iob,observation.generation,observation.coarse,observation.fine,observation.status,osal_in_interrupt());
        if(live_map_mode) {
            audio_result r=event_map_record(1);if(r!=AUDIO_OK)return r;
            map_after_at=t+1100;stop_at=t+1400;limit=t+4000;

        }
    }
    if(pcm_open) {
        audio_result r=audio_pdu_exercise_poll(t);if(r!=AUDIO_OK)return r;
    }
    if(live_map_mode && !role && !map_submitted) {
        ws63_iob_parent parent;audio_result r=ws63_native_llcp_parent(acb,generation,&parent);
        if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE)return 0;
        if(r!=AUDIO_OK)return r;
        uint8_t map[10]={0xfe,0xff,0xbf,0xff,0xff,0xff,0xff,0xff,0xff,0x3f};
        unsigned excluded=0;
        for(unsigned bit=1;bit<78 && excluded<7;bit++) if((parent.llcp_map[bit/8]>>(bit%8))&1u) {
            map[bit/8]&=(uint8_t)~(1u<<(bit%8));++excluded;
        }
        if(!excluded)return AUDIO_E_DATA;
        r=ws63_native_hci_classify(acb,generation,map);
        if(r==AUDIO_E_BUSY || r==AUDIO_E_STALE)return 0;
        osal_printk("[AUDIOCTRL] MAP_SUBMIT result=%d generation=%u map=",r,generation);
        for(unsigned n=0;n<10;n++)osal_printk("%02x",map[n]);
        osal_printk(" irq=%d\r\n",osal_in_interrupt());
        if(r!=AUDIO_OK)return r;
        map_submitted=1;
    }
    if(live_map_mode && !map_after && t>=map_after_at) {
        if(!role && !map_complete) {
            ws63_native_hci_result result;
            audio_result r=ws63_native_hci_take_result(acb,generation,&result);
            if(r==AUDIO_E_BUSY)return 0;
            if(r!=AUDIO_OK)return r;
            osal_printk("[AUDIOCTRL] MAP_COMPLETE generation=%u result=%d native=%u controller=%u length=%u irq=%d\r\n",
                result.generation,result.result,result.native_status,result.controller_status,result.response_length,osal_in_interrupt());
            map_complete=1;if(result.result!=AUDIO_OK)return result.result;
        }
        audio_result r=event_map_record(2);if(r!=AUDIO_OK)return r;
        map_after=1;
    }
    if(!role && !stopping && t>=stop_at) {
        if(loss_mode) { stopping=1;limit=t+2000;return 2; }
        audio_result r=ws63_native_channel_close(&channel,channel.epoch,0x16,1);
        osal_printk("[AUDIOCTRL] IOB_STOP_SUBMIT role=%u handle=%u result=%d irq=%d\r\n",role,iob,r,osal_in_interrupt());
        if(r!=AUDIO_OK) return r;
        stopping=1;limit=t+2000;
    }
    if(pcm_open) {
        if(channel.native_retired) {
            audio_result r=audio_pdu_exercise_close(&pcm_verdict);
            if(r==AUDIO_E_BUSY)return 0;
            if(r!=AUDIO_OK)return r;
            pcm_open=0;
        }
    }
    audio_result closed=ws63_native_channel_poll(&channel);
    if(closed==AUDIO_E_BUSY) return 0;
    if(closed!=AUDIO_OK) return closed;
    if(channel.state!=WS63_CHANNEL_CLOSED)return 0;
    osal_printk("[AUDIOCTRL] IOB_OWNER_CLOSED epoch=%u generation=%u native_owned=%u retired=%u fault=%d irq=%d\r\n",
        channel.epoch,generation,channel.owned,channel.native_retired,channel.fault,osal_in_interrupt());
    audio_result evidence=event_map_evidence();if(evidence!=AUDIO_OK)return evidence;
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
audio_result audio_iob_lifecycle_verdict(void)
{ return done?pcm_verdict:AUDIO_E_BUSY; }
void audio_iob_lifecycle_abort(void)
{
    if(pcm_open)audio_pdu_exercise_report();
    aborting=1;
    if(channel.state!=WS63_CHANNEL_EMPTY && channel.state!=WS63_CHANNEL_CLOSED) {
        audio_result r=ws63_native_channel_close(&channel,channel.epoch,0x16,0);
        osal_printk("[AUDIOCTRL] IOB_ABORT handle=%u local_stop_request=%d stopped=0\r\n",iob,r);
    }
}
void audio_iob_lifecycle_cleanup(void)
{
    if(!aborting || abort_reported || channel.state==WS63_CHANNEL_EMPTY)return;
    (void)ws63_native_channel_poll(&channel);
    if(pcm_open && channel.native_retired) {
        audio_result r=audio_pdu_exercise_close(&pcm_verdict);
        if(r!=AUDIO_OK)return;
        pcm_open=0;
    }
    (void)ws63_native_channel_poll(&channel);
    if(!channel.owned && !pcm_open) {
        abort_reported=1;
        osal_printk("[AUDIOCTRL] IOB_ABORT_RETIRED epoch=%u owned=0 fault=%d parent_close=%u scope=failed-operation-not-success\r\n",
            channel.epoch,channel.fault,channel.needs_parent_close);
    }
}
