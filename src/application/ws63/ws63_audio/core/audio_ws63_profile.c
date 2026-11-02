#include "audio_ws63_profile.h"
#include "audio_iob_syncword.h"
#include "audio_radio_time.h"
#include <string.h>

/* GFSK type1/A3, 1MHz, no FEC/pilot, CRC24, no MIC; 327B PHY data
 * includes the periodic SDU layout. 10+32+40+327*8+24=2722us.
 * ceil((2722+125)/125)=23 slots/direction; 46 slots/event.
 * Feedback is in A3, not an additional frame. One SDU/group, no extra
 * retransmission opportunity/aggregation. This row does not claim encryption,
 * 640B fragmentation, 5ms/2.5ms, or universal PHY support. */
static const audio_iob_wire baseline={
    .group_interval=AUDIO_WS63_PCM_PERIOD_US/AUDIO_WS63_SLOT_US,
    .event_interval=46,.events=1,.slot=4,.receiver_order=1,
    .intra_us=AUDIO_WS63_GAP_US,.inter_us=AUDIO_WS63_GAP_US,
    .first_pilot=3,.second_pilot=3,
    .first_sdu=AUDIO_WS63_PCM_BYTES,.second_sdu=AUDIO_WS63_PCM_BYTES,
    .first_period_us=AUDIO_WS63_PCM_PERIOD_US,.second_period_us=AUDIO_WS63_PCM_PERIOD_US,
    .first_pdu=AUDIO_WS63_PCM_PDU_BYTES,.second_pdu=AUDIO_WS63_PCM_PDU_BYTES,
    .first_max_time=23,.second_max_time=23,
    .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1,
    .first_crc=0x555555,.second_crc=0x555555,.first_feedback=26,.second_feedback=7
};
audio_result audio_ws63_pcm_configuration(const audio_as_configuration *a)
{
    if(!a)return AUDIO_E_ARGUMENT;
    const audio_as_sle_qos *q=&a->qos;
    if(a->present!=AUDIO_AS_CONFIGURED || audio_pcm_validate(&a->format)!=AUDIO_OK ||
       a->format.interval_us!=AUDIO_WS63_PCM_PERIOD_US || a->format.sdu_bytes!=AUDIO_WS63_PCM_BYTES ||
       q->maximum_sdu!=AUDIO_WS63_PCM_BYTES || q->interval_us!=AUDIO_WS63_PCM_PERIOD_US ||
       q->adaptation || q->retransmissions || q->transport_ms!=AUDIO_WS63_TRANSPORT_MS ||
       q->buffer_ms!=AUDIO_WS63_BUFFER_MS || !q->set_id || !q->group_id)return AUDIO_E_UNSUPPORTED;
    return AUDIO_OK;
}
audio_result audio_ws63_pcm_pair(const audio_as_configuration ap[2])
{
    if(!ap)return AUDIO_E_ARGUMENT;
    if(audio_ws63_pcm_configuration(&ap[0])!=AUDIO_OK ||
       audio_ws63_pcm_configuration(&ap[1])!=AUDIO_OK ||
       ap[0].qos.set_id!=ap[1].qos.set_id || ap[0].qos.group_id!=ap[1].qos.group_id)
        return AUDIO_E_UNSUPPORTED;
    return AUDIO_OK;
}
audio_result audio_ws63_pcm_proposal(const audio_as_configuration ap[2],
    uint8_t role,uint32_t id,uint32_t instant,audio_iob_wire *out)
{
    if(!ap || !out || role>1)return AUDIO_E_ARGUMENT;
    audio_result r=audio_ws63_pcm_pair(ap);if(r!=AUDIO_OK)return r;
    if(!id || instant>AUDIO_RADIO_MASK || audio_iob_syncword_validate(id,0)!=AUDIO_OK)return AUDIO_E_DATA;
    /* All remaining operations are infallible. No stack-sized wire copy. */
    *out=baseline;out->set_id=ap[0].qos.set_id;out->group_id=ap[0].qos.group_id;
    out->instant=instant;out->first_id=out->second_id=id;return AUDIO_OK;
}
int audio_ws63_pcm_peer_supported(const audio_as_configuration ap[2],uint8_t role,const audio_iob_wire *w)
{
    if(!w)return 0;
    audio_iob_wire expected;
    if(audio_ws63_pcm_proposal(ap,role,w->first_id,w->instant,&expected)!=AUDIO_OK)return 0;
    uint8_t a[AUDIO_IOB_WIRE_MAX],b[AUDIO_IOB_WIRE_MAX];size_t na=0,nb=0;
    /* Compare only encoded IND fields; never C padding or REQ/UPDATE fields.
     * This deliberately rejects other standard-legal but unimplemented modes. */
    return audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,w,a,sizeof(a),&na)==AUDIO_OK &&
        audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&expected,b,sizeof(b),&nb)==AUDIO_OK &&
        na==nb && !memcmp(a,b,na);
}
