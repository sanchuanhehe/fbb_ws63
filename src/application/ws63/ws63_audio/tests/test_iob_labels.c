#include "audio_iob_labels.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
typedef struct {
    audio_iob_labels *owner;
    audio_result validation,send_result,quiet;
    audio_iob_wire packet;
    uint16_t opcode;
    unsigned sends,validations;
} device;
static audio_result validate(void *u,const audio_iob_wire *p)
{
    device *d=u;++d->validations;assert(p->receiver_order==1 && p->first_flush==1);
    assert(audio_iob_labels_cancel(d->owner,AUDIO_E_CANCELLED)==AUDIO_E_CONTEXT);
    return d->validation;
}
static audio_result send(void *u,uint16_t op,const audio_iob_wire *p)
{
    device *d=u;if(d->send_result)return d->send_result;
    ++d->sends;d->packet=*p;d->opcode=op;d->quiet=AUDIO_E_BUSY;return AUDIO_OK;
}
static audio_result quiet(void *u) { return ((device *)u)->quiet; }
static void bind(audio_iob_labels *m,device *d,uint8_t role)
{
    memset(m,0,sizeof(*m));*d=(device){.owner=m};
    audio_iob_label_ops ops={d,validate,send,quiet};
    assert(audio_iob_labels_bind(m,1,role,&ops)==AUDIO_OK);
    assert(audio_iob_labels_scope(m,7)==AUDIO_OK);
}
static audio_iob_wire proposal(void)
{
    return (audio_iob_wire){.set_id=2,.group_id=3,.tag=4,.group_interval=80,.event_interval=27,
        .events=1,.first_id=7,.second_id=7,.receiver_order=1,.first_max_time=14,.second_max_time=13,
        .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1};
}
static void ack(audio_iob_labels *m,device *d,uint64_t now)
{
    d->quiet=AUDIO_OK;
    assert(audio_iob_labels_event(m,1,AUDIO_LABEL_TX_ACK,d->opcode,NULL,now,2000)==AUDIO_OK);
}
static void exchange(void)
{
    static audio_iob_labels g,t;device dg,dt;bind(&g,&dg,0);bind(&t,&dt,1);
    audio_iob_wire p=proposal();
    assert(audio_iob_labels_request(&g,1,&p,100,2000)==AUDIO_OK && !g.labels[4].valid);
    dg.validation=AUDIO_E_BUSY;
    assert(audio_iob_labels_poll(&g,101,1)==AUDIO_E_BUSY && !dg.sends);
    dg.validation=AUDIO_OK;dg.send_result=AUDIO_E_NO_CREDIT;
    assert(audio_iob_labels_poll(&g,102,1)==AUDIO_E_BUSY && !dg.sends && g.deadline_us==2000);
    dg.send_result=AUDIO_OK;assert(audio_iob_labels_poll(&g,103,1)==AUDIO_E_BUSY && dg.sends==1);
    assert(dg.opcode==0x23 && dg.packet.first_flush==0 && dg.packet.first_max_time==14);
    assert(audio_iob_labels_event(&t,1,AUDIO_LABEL_RX,0x23,&dg.packet,104,2000)==AUDIO_OK);
    assert(audio_iob_labels_poll(&t,105,0)==AUDIO_E_BUSY && !dt.sends);
    assert(audio_iob_labels_event(&t,1,AUDIO_LABEL_RX,0x23,&dg.packet,106,2000)==AUDIO_OK && t.stats.duplicates==1);
    assert(audio_iob_labels_poll(&t,107,1)==AUDIO_E_BUSY && dt.opcode==0x24 && dt.sends==1);
    assert(dt.packet.first_max_time==13 && dt.packet.first_new_packets==0 && dt.packet.first_flush==0 && !dt.packet.receiver_order);
    assert(audio_iob_labels_event(&g,1,AUDIO_LABEL_RX,0x24,&dt.packet,108,2000)==AUDIO_OK);
    assert(audio_iob_labels_poll(&g,109,1)==AUDIO_E_BUSY && !g.labels[4].valid); /* RSP alone insufficient */
    ack(&g,&dg,110);dg.validation=AUDIO_E_BUSY;
    assert(audio_iob_labels_poll(&g,111,1)==AUDIO_E_BUSY && !g.labels[4].valid);
    dg.validation=AUDIO_OK;assert(audio_iob_labels_poll(&g,112,1)==AUDIO_OK && g.labels[4].valid);
    assert(!t.labels[4].valid);ack(&t,&dt,113);
    assert(audio_iob_labels_poll(&t,114,1)==AUDIO_OK && t.labels[4].valid);
    assert(!memcmp(g.labels[4].bytes,t.labels[4].bytes,52));
    uint32_t sequence=0;audio_result result=AUDIO_E_DATA;
    assert(audio_iob_labels_take(&g,1,&sequence,&result)==AUDIO_OK && sequence==1 && result==AUDIO_OK);
    assert(audio_iob_labels_take(&g,1,&sequence,&result)==AUDIO_E_BUSY);
    assert(audio_iob_labels_request(&g,1,&p,115,2000)==AUDIO_E_STALE); /* immutable tag */
    assert(audio_iob_labels_take(&t,1,&sequence,&result)==AUDIO_OK && result==AUDIO_OK);
    assert(audio_iob_labels_event(&t,1,AUDIO_LABEL_RX,0x23,&dg.packet,116,2000)==AUDIO_OK);
    assert(audio_iob_labels_poll(&t,117,1)==AUDIO_E_BUSY);ack(&t,&dt,118);
    assert(audio_iob_labels_poll(&t,119,1)==AUDIO_OK); /* exact duplicate replay */
}
static void negative(void)
{
    static audio_iob_labels g,t;device dg,dt;bind(&g,&dg,0);bind(&t,&dt,1);audio_iob_wire p=proposal();
    assert(audio_iob_labels_request(&g,1,&p,100,2000)==AUDIO_OK);
    assert(audio_iob_labels_poll(&g,101,1)==AUDIO_E_BUSY);
    assert(audio_iob_labels_event(&t,1,AUDIO_LABEL_RX,0x23,&dg.packet,102,2000)==AUDIO_OK);
    dt.validation=AUDIO_E_UNSUPPORTED;
    assert(audio_iob_labels_poll(&t,103,1)==AUDIO_E_BUSY && dt.opcode==3);
    audio_iob_wire reason={.reason=14};
    assert(audio_iob_labels_event(&g,1,AUDIO_LABEL_REJECT,0x23,&reason,104,2000)==AUDIO_OK);
    assert(audio_iob_labels_poll(&g,105,1)==AUDIO_E_BUSY);
    ack(&g,&dg,106);ack(&t,&dt,107);
    assert(audio_iob_labels_poll(&g,108,1)==AUDIO_OK && audio_iob_labels_poll(&t,108,1)==AUDIO_OK);
    uint32_t seq;audio_result result;
    assert(audio_iob_labels_take(&g,1,&seq,&result)==AUDIO_OK && result==AUDIO_E_UNSUPPORTED && !g.labels[4].valid);
    assert(audio_iob_labels_take(&t,1,&seq,&result)==AUDIO_OK && result==AUDIO_E_UNSUPPORTED && !t.labels[4].valid);
}
static void cancellation(void)
{
    static audio_iob_labels m;device d;audio_iob_wire p=proposal();uint32_t seq=999;audio_result result=AUDIO_OK;
    bind(&m,&d,0);assert(audio_iob_labels_request(&m,1,&p,100,2000)==AUDIO_OK);
    assert(audio_iob_labels_cancel(&m,AUDIO_E_CANCELLED)==AUDIO_OK);
    assert(audio_iob_labels_poll(&m,101,0)==AUDIO_OK && !d.sends);
    assert(audio_iob_labels_take(&m,1,&seq,&result)==AUDIO_OK && result==AUDIO_E_CANCELLED && !m.needs_parent_close);
    p.tag=5;assert(audio_iob_labels_request(&m,1,&p,102,2000)==AUDIO_OK);
    assert(audio_iob_labels_poll(&m,103,1)==AUDIO_E_BUSY);
    assert(audio_iob_labels_scope(&m,8)==AUDIO_E_BUSY);
    assert(audio_iob_labels_poll(&m,2000,0)==AUDIO_E_BUSY && m.needs_parent_close && m.poisoned);
    assert(audio_iob_labels_take(&m,1,&seq,&result)==AUDIO_E_BUSY);
    /* Safe retirement without a success ACK still completes the failure. */
    d.quiet=AUDIO_OK;assert(audio_iob_labels_poll(&m,2001,0)==AUDIO_OK);
    assert(audio_iob_labels_take(&m,1,&seq,&result)==AUDIO_OK && result==AUDIO_E_TIMEOUT && !m.labels[5].valid);
    p.tag=6;assert(audio_iob_labels_request(&m,1,&p,2002,3000)==AUDIO_E_STATE);
    bind(&m,&d,1);audio_iob_wire raw=p;raw.first_flush=raw.second_flush=0;
    assert(audio_iob_labels_event(&m,1,AUDIO_LABEL_RX,0x23,&raw,100,2000)==AUDIO_OK);
    assert(audio_iob_labels_cancel(&m,AUDIO_E_STATE)==AUDIO_OK);
    assert(audio_iob_labels_poll(&m,101,0)==AUDIO_OK && !d.sends);
}
static void late_and_bad(void)
{
    static audio_iob_labels m;device d;bind(&m,&d,0);audio_iob_wire p=proposal();
    assert(audio_iob_labels_request(&m,1,&p,100,2000)==AUDIO_OK);
    assert(audio_iob_labels_poll(&m,101,1)==AUDIO_E_BUSY);
    audio_iob_wire rsp=d.packet;rsp.receiver_order=0;rsp.first_max_time--;rsp.second_max_time--;
    rsp.first_new_packets--;rsp.second_new_packets--;rsp.tag=3;
    assert(audio_iob_labels_event(&m,1,AUDIO_LABEL_RX,0x24,&rsp,102,2000)==AUDIO_E_STALE && !m.negative);
    rsp.tag=4;rsp.first_id++;
    assert(audio_iob_labels_event(&m,1,AUDIO_LABEL_RX,0x24,&rsp,103,2000)==AUDIO_OK && m.negative && m.needs_parent_close);
    assert(!m.labels[4].valid);
    assert(audio_iob_labels_poll(&m,102,0)==AUDIO_E_BUSY); /* backwards clock cannot undo fault */
    d.quiet=AUDIO_OK;assert(audio_iob_labels_poll(&m,104,0)==AUDIO_OK);
    uint32_t seq;audio_result result;
    assert(audio_iob_labels_take(&m,2,&seq,&result)==AUDIO_E_STALE);
    assert(audio_iob_labels_take(&m,1,&seq,&result)==AUDIO_OK && result==AUDIO_E_UNSUPPORTED);
}
int main(void)
{ exchange();negative();cancellation();late_and_bad();puts("IOB label control ownership: PASS (host models only)");return 0; }
