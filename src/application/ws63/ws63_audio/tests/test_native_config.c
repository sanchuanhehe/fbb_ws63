/* Independent model of audited native construction/call order. Not RF proof. */
#include "ws63_native_iob_config.h"
#include "audio_iob_syncword.h"
#include "ws63_native_map.h"
#include "ws63_native_iob_update.h"
#include "audio_iob_update.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdalign.h>
#ifdef WS63_AUDIO_PARENT_AUTH
#include "ws63_parent_crypto.h"
#endif
#ifdef WS63_AUDIO_PROFILE_INSTALL_TEST
#include "ws63_native_iob_start.h"
#include "audio_ws63_profile.h"
/* Only the parent, clock latch and RX binding are modeled here. The profile,
 * wire/plan translation and native installation/readback are production code. */
static ws63_iob_parent profile_parent;
static unsigned profile_check, profile_validations, profile_bindings;
static uint32_t profile_period; /* Independent test input, not default row. */
static unsigned profile_offset,profile_radio;
static const uint8_t *profile_first_map;
audio_result ws63_native_llcp_parent_validate(const ws63_iob_parent *p,audio_radio_reference *r)
{ assert(profile_check && p==&profile_parent);++profile_validations;*r=p->reference;return AUDIO_OK; }
uint32_t ws63_test_radio_clock_read(void) { assert(profile_check);return 100; }
void ws63_test_radio_clock_write(uint32_t value) { assert(profile_check && (value&0x80000000u)); }
audio_result ws63_native_iob_bind(uint16_t id,uint16_t acb,uint32_t pid,uint32_t generation)
{ assert(profile_check && id==1 && acb==0 && pid==0x123456 && generation==9);++profile_bindings;return AUDIO_OK; }
audio_result ws63_native_iob_unbind(uint16_t id)
{ assert(profile_check && id==1 && profile_bindings);--profile_bindings;return AUDIO_OK; }
#endif

alignas(4) uint8_t ws63_test_em[4096];
uint32_t g_em_size=sizeof(ws63_test_em);
uint16_t g_em_comm_sed_offset=128;
uint8_t g_max_nb_active_link=8;
static uint8_t environments[8][368], lm[8], lm_env[8][100], active[8];
static unsigned irq, task_lock, in_irq, starts, scheduled, init_calls, updates, links, destroys;
static uint16_t next_id=1;
static unsigned failure, corrupt, nested;
static uint8_t rx_retired[8];static unsigned rx_retired_all;
void ws63_native_iob_retire(uint16_t id) { assert(id<8);rx_retired[id]=1; }
void ws63_native_iob_retire_all(void) { ++rx_retired_all; }
static unsigned event_starts,map_queries,map_faults;
static uint64_t local_us=1000000;
static long task_id=15;
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
#define ws63_test_isr_queue (ws63_test_em+3584)
uint16_t g_em_gle_int_queue_offset=3584;
uint8_t g_em_gle_int_queue_cnt=2;
uint8_t *g_gle_isr_queue_head=ws63_test_isr_queue;
uint8_t g_gle_isr_queue_idx=1,g_gle_isr_queue_max_deep=2;
static uintptr_t source_caller=0x139330u;
static audio_result source_clock_result;
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
static unsigned period_clock_copies,period_clock_change;
#endif
uintptr_t ws63_test_event_caller(void) { return source_caller; }
audio_result ws63_native_llcp_irq_clock_read(ws63_gle_irq_clock *out)
{
    assert(out && irq && in_irq);
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
    ++period_clock_copies;
#endif
    if(source_clock_result)return source_clock_result;
    *out=(ws63_gle_irq_clock){.before_us=local_us-50,.after_us=local_us-40,.coarse=1400,.sequence=3};
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
    if(period_clock_change && period_clock_copies>1u)++out->sequence;
#endif
    return AUDIO_OK; /* Native clock producer tested separately, no hardware. */
}
#endif
static unsigned tcxo_reads;
uint64_t uapi_tcxo_get_us(void) { ++tcxo_reads;return local_us; }
static int formal_live=1;
int ws63_native_iob_tx_live(uint16_t id,uint32_t generation)
{ assert(irq && id<8 && generation==9);return formal_live && active[id] && lm[id]; }
static int event_result,event_corrupt_lm,eeq_model,eeq_result,eeq_bad_count;
static unsigned event_corrupt_word;
static uint16_t event_corrupt_mask;
static unsigned eeq_calls;
static uint32_t sync_update[4];static int sync_result;
/* Native list/pointer ABI modeled explicitly, real future/lease code below.
 * Existing tracking tests keep their original native-call fixture behavior. */
alignas(4) uint8_t g_es_env[132];
static alignas(4) uint8_t scheduler_nodes[8][32],scheduler_config[8][72];
static int scheduler_probe,scheduler_corrupt,destroy_result,scheduler_hidden;
static unsigned scheduler_publications,scheduler_reads,native_scheduler_reads;
static unsigned native_scheduler_damage;
static uint64_t scheduler_read_advance;
void native_evt_task_gle_iob_end_process(void *env)
{
    /* Model original scheduler deletion/stop report, not radio confirmation. */
    uint8_t *e=env;uint32_t stop=(uint32_t)e[80]|1u;e[80]=(uint8_t)stop;
}
void *ws63_test_scheduler_pointer(uint32_t p)
{ return p>=1 && p<=8?environments[p-1u]:p>=0x100 && p<0x108?scheduler_config[p-0x100u]:NULL; }
int es_elt_cmp_task_id(const void *a,const void *b)
{ const uint8_t *n=a;const uint8_t *e=ws63_test_scheduler_pointer((uint32_t)n[4]|((uint32_t)n[5]<<8));return e && !memcmp(e,b,4); }
void *list_locate(void *head,int (*compare)(const void *,const void *),const void *id)
{
    assert(irq && head==g_es_env+32 && compare==es_elt_cmp_task_id);
    ++scheduler_reads;
    if(scheduler_read_advance)local_us=scheduler_read_advance;
    if(scheduler_hidden)return NULL;
    for(unsigned i=1;i<8;i++)if(active[i] && compare(scheduler_nodes[i],id))return scheduler_nodes[i];
    return NULL;
}
int evt_sched_update_acl_param_with_instant(const uint32_t *p)
{
    assert(irq);memcpy(sync_update,p,sizeof(sync_update));
    if(scheduler_probe) {
        uint8_t *n=list_locate(g_es_env+32,es_elt_cmp_task_id,p);assert(n);
        uint8_t *c=ws63_test_scheduler_pointer((uint32_t)n[8]|((uint32_t)n[9]<<8));assert(c && !c[70]);
        ++scheduler_publications;
        if(!sync_result) {
            c[56]=(uint8_t)(p[3]>>16);c[57]=(uint8_t)(p[3]>>24);c[68]=(uint8_t)p[3];c[69]=(uint8_t)(p[3]>>8);c[70]=1;
            for(unsigned k=0;k<4;k++){c[60+k]=(uint8_t)(p[1]>>(8u*k));c[64+k]=(uint8_t)(p[2]>>(8u*k));}
            if(scheduler_corrupt)c[64]^=1;
        }
    }
    return sync_result;
}
static audio_result map_result;
static ws63_event_map selected;
static uint32_t expected_begin=999;static uint16_t expected_fine=20;
static uint32_t expected_span=12750;
audio_result ws63_native_llcp_event_map(uint16_t acb,uint32_t gen,audio_radio_instant begin,uint32_t span,ws63_event_map *out,
    ws63_event_map_reject *reject)
{
    assert(acb==0 && gen==9 && irq && begin.coarse==expected_begin && begin.fine_us==expected_fine && span==expected_span);
    ++map_queries;
    if(map_result==AUDIO_OK)*out=selected;
    else if(reject)*reject=(ws63_event_map_reject){.stage=WS63_MAP_REJECT_REFERENCE,.checked_us=101000,
        .reference_us=999,.reference_sequence=42,.t_reference_valid=1};
    return map_result;
}
static audio_result first_check_result;
static unsigned first_checks;
static unsigned witness_calls;
static audio_result witness_result;
audio_result ws63_native_llcp_map_witness(uint16_t acb,uint32_t gen,const ws63_event_map *map,
    ws63_native_map_snapshot *snapshot,audio_map_transition *transition)
{
    assert(irq && acb==0 && gen==9 && map);++witness_calls;
#ifdef WS63_AUDIO_PROFILE_INSTALL_TEST
    if(profile_first_map)assert(!memcmp(map->sed_map,selected.sed_map,10)); /* parent timeline */
#endif
    if(witness_result)return witness_result;
    *snapshot=(ws63_native_map_snapshot){.generation=gen,.revision=map->revision,.instant=map->instant,.approved=1,.effective=1};
    snapshot->old_map[0]=6;snapshot->new_map[0]=12;
    *transition=(audio_map_transition){.revision=map->revision,.instant=map->instant,.approved=1,.settled=1};
    memcpy(transition->old_map,snapshot->old_map,10);memcpy(transition->new_map,snapshot->new_map,10);
    return AUDIO_OK;
}
audio_result ws63_native_llcp_first_map_check(uint16_t acb,uint32_t gen,const ws63_first_map *first,const ws63_event_map *map)
{
    assert(irq && acb==0 && gen==9 && first->valid);++first_checks;
    if(first_check_result)return first_check_result;
    return map->revision==first->revision && map->instant==first->instant && !memcmp(map->sed_map,first->sed_map,10)?AUDIO_OK:AUDIO_E_STALE;
}
#ifdef WS63_AUDIO_PROFILE_INSTALL_TEST
audio_result ws63_native_llcp_first_map(uint16_t acb,uint32_t gen,audio_radio_instant begin,uint32_t span,ws63_first_map *out)
{
    assert(irq && acb==0 && gen==9 && profile_check);
    *out=(ws63_first_map){.generation=gen,.acb=acb,.valid=1,.head_revision=1,.revision=1,.instant=80,
        .span_us=span,.local_begin=begin,.remote_begin=begin};
    memcpy(out->sed_map,profile_first_map?profile_first_map:profile_parent.sed_map,10);return AUDIO_OK;
}
#endif
void ws63_native_iob_fail(uint16_t id,uint32_t gen,audio_result reason)
{ assert(id==1 && gen==9 && irq && reason!=AUDIO_OK);++map_faults; }
static uint16_t rd16(const uint8_t *p);
static uint32_t rd32(const uint8_t *p);
static void wr16(uint8_t *p,uint16_t v);
static void wr32(uint8_t *p,uint32_t v);
static int eeq_complete(void *task,const void *info)
{
    ++eeq_calls;uint8_t *e=environments[*(uint16_t *)task];
    if(!(eeq_bad_count&1) && e[7])--e[7];
    wr16(e+148,(uint16_t)(rd16((const uint8_t *)info+8)+((eeq_bad_count&2)?1u:0u)));return eeq_result;
}
int native_evt_task_gle_iob_evt_cbk(void *task,const void *info) { return eeq_complete(task,info); }
int native_evt_task_gle_iob_late_cbk(void *task,const void *info) { return eeq_complete(task,info); }
int native_evt_task_gle_iob_sket_cbk(void *task,const void *info) { return eeq_complete(task,info); }
static unsigned counter_corrupt,flush_calls,cancel_calls;
static uint64_t before_base,after_base;
/* Independent transcription of pinned cal_basecnt, flush=packets=1.
 * Check both current SED and next TX counters, not just the final high word. */
static uint64_t native_base(const uint8_t *e)
{ return (((uint64_t)rd32(e+236)<<32)|rd32(e+232))<<16|rd16(e+164); }
void native_evt_task_gle_iob_judge_flush(void *e) { (void)e;++flush_calls; }
int native_evt_task_gle_iob_cancel_cbk(void *task,const void *info)
{
    const uint8_t *p=info;uint8_t *e=environments[*(uint16_t *)task];++cancel_calls;
    wr16(e+150,rd16(p+8));wr32(e+152,rd32(p));
    wr16(e+164,(uint16_t)(rd16(e+164)+e[49]));return 0;
}
int native_evt_task_gle_iob_start_cbk(void *task,const void *info)
{
    assert(task && info);++event_starts;
    uint8_t *e=environments[*(uint16_t *)task];
    native_scheduler_reads=scheduler_reads;
    if(e[49] && !(rd32(e+80)&1u) && (uint16_t)(rd16((const uint8_t *)info+8)-rd16(e+150))%e[49]==0) {
        before_base=native_base(e); /* config SED before increment */
        wr16(e+164,(uint16_t)(rd16(e+164)+e[49]+(counter_corrupt==1?1u:0u)));
        if(counter_corrupt==2)wr32(e+232,rd32(e+232)+1u);
        if(counter_corrupt!=3)evt_task_gle_iob_judge_flush(e);
        after_base=native_base(e); /* prog_tx after judge_flush */
        if(eeq_model)++e[7]; /* Original START increments the real task header. */
    }
    if(event_corrupt_mask) {
        uint16_t id=*(uint16_t *)task;
        uint16_t *s=(uint16_t *)(ws63_test_em+g_em_comm_sed_offset+196u*id);
        s[event_corrupt_word]^=event_corrupt_mask;
    }
    if(event_corrupt_lm)lm_env[*(uint16_t *)task][76]^=1u;
    /* Opaque original callback may change the software scheduler/identity.
     * The production post-native check must use a fresh view, never the
     * pre-native installation snapshot. Only enabled at the target below. */
    if(native_scheduler_damage==1)scheduler_hidden=1;
    if(native_scheduler_damage==2)wr32(scheduler_config[*(uint16_t *)task]+4,321);
    return event_result;
}
static int expected_native_status;
static ws63_native_iob_config requested;
#ifdef WS63_AUDIO_PARENT_AUTH
static unsigned secure_damage,crypto_writes,crypto_enable_failed;
#endif
static unsigned guard_calls;static audio_result guard_pre,guard_post;
static audio_result guard(void *user,uint16_t handle,int published)
{
    assert(user==&requested && irq && task_lock && handle<8);
    assert(guard_calls==(unsigned)published);++guard_calls;
#ifdef WS63_AUDIO_PARENT_AUTH
    if(requested.crypto_epoch)assert(crypto_writes==(published?3u:0u));
#endif
    return published?guard_post:guard_pre;
}
static uint8_t input[80], copied[80];
static uint16_t rd16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t rd32(const uint8_t *p) { return rd16(p)|((uint32_t)rd16(p+2)<<16); }
static void wr16(uint8_t *p,uint16_t v) { p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8); }
static void wr32(uint8_t *p,uint32_t v) { wr16(p,(uint16_t)v);wr16(p+2,(uint16_t)(v>>16)); }
static uint16_t *sed(uint16_t id) { return (uint16_t *)(ws63_test_em+g_em_comm_sed_offset+196u*id); }
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
void ws63_native_eeq_push(void *,void *,unsigned);
static unsigned push_calls,push_damage,push_incoming_irq;
static void *push_node,*push_queue;
uint32_t ws63_test_eeq_control(void) { return 0x4100; }
void evt_prog_push_eeq(void *node,void *queue,unsigned urgent)
{
    /* ROM/EM write is a fixture, not actual ROM execution. Exact args and
     * incoming IRQ nesting must survive the observer around this call. */
    assert(node==push_node && queue==push_queue && !urgent && irq==push_incoming_irq);++push_calls;
    uint8_t *q=queue,*n=node;uint8_t *e=ws63_test_scheduler_pointer(rd32(n+4));
    if(q[12] && q[13]<q[12]) {
        uint8_t *d=ws63_test_em+rd32(q+16)+6u*q[13];
        wr16(d,(uint16_t)((rd32(n+16)&255u)<<8 | (rd16(n+28)&127u)));
        wr16(d+2,(uint16_t)(g_em_comm_sed_offset+196u*rd16(e+4)));wr16(d+4,2);
        q[13]=(uint8_t)((q[13]+1u)%q[12]);
        if(push_damage==1)q[13]=(uint8_t)((q[13]+1u)%q[12]);
    }
    if(push_damage==2)--local_us;
}
#endif
#ifdef WS63_AUDIO_PARENT_AUTH
static int parent_secure_alive=1;
static uint8_t secure_key[16],secure_iv[8];
int ws63_native_llcp_parent_alive(uint16_t h,uint32_t g)
{ assert(irq && h==0 && g==9);return parent_secure_alive; }
unsigned gle_sm_link_is_authenticated(uint16_t h) { assert(irq && !in_irq && !h);return 1; }
unsigned gle_sm_link_is_encrypted(uint16_t h) { assert(irq && !in_irq && !h);return 1; }
void native_lm_gle_acb_set_iv(unsigned alg,uint16_t h,uint8_t *iv)
{ assert(alg==1 && !h);iv[0]^=0x63; }
void __real_encrypt_set_ccmctr_session_key(unsigned alg,uint16_t h,const uint8_t *key)
{ assert(alg==1);if(h) { assert(irq && guard_calls==1);memcpy(secure_key,key,16);++crypto_writes; } }
void encrypt_set_ccmctr_initial_vector(unsigned alg,uint16_t h,const uint8_t *iv)
{ assert(irq && alg==1 && h);memcpy(secure_iv,iv,8);++crypto_writes; }
void encrypt_enable_ccmctr_enc(unsigned alg,unsigned protection,uint16_t h,unsigned tx,unsigned rx)
{ assert(irq && alg==1 && !protection && h && tx==1 && rx==1);
  ++crypto_writes;if(!crypto_enable_failed)sed(h)[2]|=0xf00; }
void lm_gle_acb_set_iv(unsigned,uint16_t,uint8_t *);
void __wrap_encrypt_set_ccmctr_session_key(unsigned,uint16_t,const uint8_t *);
#endif
unsigned int osal_irq_lock(void) { unsigned k=irq;irq++;return k; }
void osal_irq_restore(unsigned int key) { assert(irq==key+1);irq=key; }
int osal_in_interrupt(void) { return (int)in_irq; }
long osal_get_current_tid(void) { return task_id; }
void osal_kthread_lock(void) { task_lock++; }
void osal_kthread_unlock(void) { assert(task_lock);task_lock--; }
void *evt_task_comm_env_get(uint16_t id) { return id<8 && active[id] ? environments[id] : NULL; }
void *lm_comm_get_desc_env(uint16_t id) { return id<8 && lm[id] ? lm_env[id] : NULL; }
uint8_t em_get_sed_type(uint16_t id) { return id<8 && lm[id] ? 9 : 0; }
void native_evt_task_gle_iob_update_sed(void *ptr)
{
    uint8_t *e=ptr; uint16_t *s=sed(rd16(e+40)); updates++;
    s[3]=20;s[4]=0x7800; /* exact fixed native syncword must be replaced */
    s[46]=(uint16_t)(((uint16_t)e[62]<<8)|e[63]);
    s[84]=(uint16_t)((s[84]&0xf3ffu)|((uint32_t)e[60]<<10));
    s[77]=(uint16_t)((s[77]&0x9fffu)|((uint32_t)e[61]<<13));
    s[8]&=0x7fffu;s[14]=1;s[15]=s[16]=s[69]=0;s[70]=0x8000;
}
void native_evt_task_gle_iob_init_link_param(void *ptr)
{
    uint8_t *e=ptr; uint16_t *s=sed(rd16(e+40)); links++;
    uint8_t n=s[50] ? (uint8_t)((rd32(e+100)-10u)/s[50]) : 0;
    s[49]=(uint16_t)((uint16_t)n|((uint16_t)e[353]<<8)|((uint16_t)e[354]<<12));
    s[31]=(uint16_t)(0xa000u|n);s[45]=(uint16_t)(((uint32_t)n<<8)|0x55u);
    wr16(e+346,n);
}
void native_evt_task_gle_iob_init_sed(void *ptr)
{
    uint8_t *e=ptr;uint16_t *s=sed(rd16(e+40)); init_calls++;
    memset(s,0,196);s[0]=(uint16_t)(e[42]?5u:4u);
    if (failure==3) { native_evt_task_gle_iob_update_sed(e); }
    else { evt_task_gle_iob_update_sed(e); }
    s[78]=(uint16_t)(0x400u|rd16(e+74));s[50]=rd16(e+76);
    if (failure==4) { native_evt_task_gle_iob_init_link_param(e); }
    else { evt_task_gle_iob_init_link_param(e); }
    s[5]=rd16(e+120);s[6]=e[122];s[77]|=(uint16_t)((uint16_t)e[119]<<15);
#ifdef WS63_AUDIO_PARENT_AUTH
    if(secure_damage==1)s[32]=1;
    if(secure_damage==2)s[0]^=1;
#endif
    if (nested) {
        ws63_native_iob_build out;
        assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_BUSY);
    }
#ifdef WS63_AUDIO_PARENT_AUTH
    if(requested.crypto_epoch)assert(!crypto_writes);
#endif
}
int evt_task_comm_task_start(void *,const void *);
static unsigned comm_start_calls;static void *comm_start_env;static const void *comm_start_parameters;
int native_evt_task_comm_task_start(void *ptr,const void *parameters)
{ ++comm_start_calls;comm_start_env=ptr;comm_start_parameters=parameters;return expected_native_status; } /* native start remains a fixture */
int evt_task_comm_task_update(const void *parameters)
{ (void)parameters;assert(0 && "full-update native execution not modeled in config fixture");return -1; }
int native_evt_task_gle_iob_create_es_task(void *ptr,const void *parameters)
{
    (void)parameters; uint8_t *e=ptr; scheduled++;
#ifdef WS63_AUDIO_PARENT_AUTH
    if(requested.crypto_epoch) {
        assert(irq && (sed(rd16(e+40))[2]&0xf00u)==0xf00u && crypto_writes==3);
        uint32_t word[2];assert(audio_iob_syncword_encode(requested.shared_pid,0,word)==AUDIO_OK);
        for(unsigned i=0;i<16;i++)assert(secure_key[i]==(uint8_t)(0x71u+i));
        for(unsigned i=0;i<8;i++)assert(secure_iv[i]==(uint8_t)((0x92u+i)^(i<4?((word[0]>>(8u*i))&255u):0u)));
    }
#endif
    assert(!!irq==!!requested.guard || !task_lock);
    if (task_lock) {
        /* Observe the fields at the scheduling boundary, not after return. */
#ifdef WS63_AUDIO_PROFILE_INSTALL_TEST
        if(profile_check) {
            const unsigned group=profile_period/125u;
            const unsigned offset=profile_offset;
            const unsigned span=offset*2u+(profile_parent.reference.role?4u:0u);
            assert(irq && profile_bindings==1 && profile_validations==2);
            assert(rd32(e+100)==group && rd32(e+104)==span && rd32(e+108)==span);
            assert(rd16(e+74)==offset && rd16(e+76)==offset*2u && rd16(e+346)==1);
            assert((sed(rd16(e+40))[78]&0x1ffu)==offset && sed(rd16(e+40))[50]==offset*2u);
            assert((sed(rd16(e+40))[49]&255u)==1);
            /* Check legacy fields and live PHY together at publication. */
            const int psk=profile_radio==WS63_IOB_PHY_PSK4M_MCS10;
            const int gfsk2=profile_radio==WS63_IOB_PHY_GFSK2M;
            assert(e[60]==(psk?2u:0u) && e[61]==e[60] &&
                e[62]==(psk?4u:gfsk2?1u:0u) && e[63]==e[62]);
            assert(copied[23]==(psk?0x22u:0u) &&
                (copied[32]&15u)==(psk?10u:gfsk2?5u:0u));
            uint16_t *s=sed(rd16(e+40));
            assert((s[46]&0x6707u)==(psk?0x6404u:gfsk2?0x0101u:0u));
            assert((s[84]&0x0c00u)==(psk?0x0800u:0u));
            assert((s[77]&0xe000u)==(psk?0x4000u:0u));
        } else
#endif
        {
        assert(rd32(e+100)==requested.group_ticks);
        assert(rd32(e+104)*125u==(uint32_t)requested.reservation_ticks*125u);
        assert(rd32(e+108)==requested.reservation_ticks);
        assert(rd16(e+346)==requested.event_count);
        uint32_t words[2];assert(audio_iob_syncword_encode(requested.shared_pid,0,words)==AUDIO_OK);
        assert(sed(rd16(e+40))[3]==(uint16_t)words[0]);
        if(requested.map_valid) {
            const unsigned offsets[5]={14,15,16,69,70};
            for(unsigned n=0;n<5;n++) assert((sed(rd16(e+40))[offsets[n]]&(n==4?0x7fffu:0xffffu))==rd16(requested.sed_map+2*n));
            assert((sed(rd16(e+40))[8]&0x8080u)==0x8000u);
        }
        }
    }
#ifdef WS63_AUDIO_LLCP
    /* Original-argument capture is real C; constructor itself is modeled.
     * Full native instruction composition is verified separately. */
    ws63_native_schedule_template constructor_arg={0};
    wr32(constructor_arg.bytes,rd32(e));wr32(constructor_arg.bytes+8,rd32(e+100));
    wr32(constructor_arg.bytes+12,rd32(e+108)*125u);wr32(constructor_arg.bytes+16,rd32(e+104)*125u);
    constructor_arg.bytes[28]=0x83;constructor_arg.bytes[30]=2;constructor_arg.bytes[31]=5;
    return evt_task_comm_task_start(ptr,constructor_arg.bytes);
#else
    return expected_native_status;
#endif
}
int native_evt_task_gle_iob_destory(uint16_t id)
{
    assert(rx_retired[id]);rx_retired[id]=0;
    destroys++;if(destroy_result)return destroy_result;
    active[id]=0;memset(environments[id],0xdd,368);return 0;
}
void native_evt_task_gle_iob_env_deinit(void)
{ assert(rx_retired_all);--rx_retired_all;memset(active,0,sizeof(active));memset(environments,0xdd,sizeof(environments)); }
static int start(uint16_t *id,void *parameters,unsigned role)
{
    assert(task_lock && !irq);starts++;memcpy(copied,parameters,80);
    if (failure==1) { return 6; }
    *id=next_id++; assert(*id<8);uint8_t *e=environments[*id];
    memset(e,0,368);lm[*id]=active[*id]=1;wr32(e,0x2e0000u|*id);
    wr16(e+40,*id);wr16(e+56,*id);e[42]=(uint8_t)role;e[49]=1;
    /* Model the stock LM -> evt_task_gle_iob_init normalization of
     * legacy +23/+32 before the actual audio wrapper sees the environment. */
    e[60]=copied[23]&15u;e[61]=copied[23]>>4;
    e[62]=copied[32]&3u;e[63]=(copied[32]>>2)&3u;
    wr32(e+100,rd16(copied+9));wr32(e+104,75);wr32(e+108,75);
    wr16(e+74,20);wr16(e+76,40);e[351]=e[352]=e[353]=e[354]=1;
    if (failure!=2) { evt_task_gle_iob_init_sed(e); }
    e[6]=0x83;
    if (corrupt==1) { sed(*id)[3]^=1; }
    if (corrupt==2) { sed(*id)[2]|=0x400; }
    if (corrupt==3) { wr16(e+346,0); }
    if (corrupt==4) { sed(*id)[14]^=1; }
    if (corrupt==5) { wr32(e+100,rd32(e+100)+1u); }
    if (corrupt==6) { wr16(e+74,(uint16_t)(rd16(e+74)+1u)); }
    if (corrupt==7) { sed(*id)[50]++; }
    if (corrupt==8) { wr32(e+104,rd32(e+104)+1u); }
    if(corrupt>=10 && corrupt<=17) {
        const unsigned registers[]={46,63,77,84,89,90,91,92};sed(*id)[registers[corrupt-10]]^=1u<<(corrupt==12?13:corrupt==13?10:0);
    }
    int status=evt_task_gle_iob_create_es_task(e,copied);
    if (status && failure!=5) { active[*id]=lm[*id]=0;memset(e,0xdd,368); }
    return status ? 31 : 0;
}
int lm_gle_iob_start_master(uint16_t *id,void *p) { return start(id,p,0); }
int lm_gle_iob_start_slave(uint16_t *id,void *p) { return start(id,p,1); }
static void reset(void)
{
    task_id=15;
    evt_task_gle_iob_env_deinit(); memset(lm,0,sizeof(lm));memset(ws63_test_em,0,sizeof(ws63_test_em));
    next_id=1;failure=corrupt=nested=0;expected_native_status=0;g_em_size=sizeof(ws63_test_em);
    assert(!irq && !task_lock);
    requested=(ws63_native_iob_config){.generation=9,.shared_pid=0x123456,.shared_crc24=0x555555,
        .group_ticks=160,.event_ticks=40,.first_offset_ticks=20,.reservation_ticks=100,.event_count=2,.role=0};
    memset(input,0x5a,sizeof(input));
    guard_calls=0;guard_pre=guard_post=AUDIO_OK;
    event_result=event_corrupt_lm=0;event_corrupt_mask=0;counter_corrupt=0;formal_live=1;first_check_result=AUDIO_OK;first_checks=0;
    scheduler_probe=scheduler_corrupt=destroy_result=scheduler_hidden=0;scheduler_publications=0;
    scheduler_reads=native_scheduler_reads=native_scheduler_damage=0;
    scheduler_read_advance=0;
    eeq_model=eeq_result=eeq_bad_count=0;eeq_calls=0;
    memset(scheduler_nodes,0,sizeof(scheduler_nodes));memset(scheduler_config,0,sizeof(scheduler_config));
    witness_calls=0;witness_result=AUDIO_OK;
}
static void stop(uint16_t id) { assert(evt_task_gle_iob_destory(id)==0);lm[id]=0; }
static void runtime_maps(void)
{
    ws63_native_iob_build build;ws63_iob_map_status status;
    for(unsigned fail=0;fail<2;fail++) {
        reset();requested.map_valid=1;requested.follow_parent=1;requested.parent_acb=0;
        memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
        assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
        uint16_t task=build.handle;uint8_t info[12]={0};wr32(info,1000);wr16(info+10,145);
        selected=(ws63_event_map){.revision=1,.instant=800,.reference_sequence=12,.reference_age_us=100,
            .remote_begin={999,20}};
        memset(selected.sed_map,0xff,10);selected.sed_map[0]=0x80;selected.sed_map[9]=15;
        map_result=AUDIO_OK;event_starts=map_queries=map_faults=0;in_irq=1;
        witness_result=fail?AUDIO_E_DATA:AUDIO_OK;
        assert(evt_task_gle_iob_start_cbk(&task,info)==0 && event_starts==1 && map_queries==1);
        assert(!memcmp(lm_env[task]+76,selected.sed_map,10) && sed(task)[14]==0xff80);
        evt_task_gle_iob_update_sed(environments[task]);assert(sed(task)[14]==0xff80); /* persistent copy */
        in_irq=0;assert(ws63_native_iob_map_status(task,9,&status)==AUDIO_OK && status.events==1 && status.switches==1 && !status.fault);
        ws63_iob_map_trace header;ws63_iob_first_parent proof;
        assert(ws63_native_iob_first_parent_read(task,9,&header,&proof)==AUDIO_OK && proof.captured &&
            proof.result==witness_result && witness_calls==1);
        assert(status.startup_count==1 && status.startup[0].remote_tick==999 && status.startup[0].remote_fine==20 &&
            status.startup[0].revision==1 && status.startup[0].instant==800 && status.startup[0].reference_sequence==12 &&
            status.startup[0].reference_age_us==100 && status.startup[0].span_us==12750 &&
            status.startup[0].map_before_native && status.startup[0].map_after_native && !status.startup[0].native_result &&
            !memcmp(status.startup[0].sed_map,selected.sed_map,10));
        assert(ws63_native_iob_map_status(task,10,&status)==AUDIO_E_STATE);
        in_irq=1;map_result=fail?AUDIO_E_BUSY:AUDIO_E_STALE;
        assert(evt_task_gle_iob_start_cbk(&task,info)==-1 && event_starts==1 && map_faults==1);
        assert(evt_task_gle_iob_start_cbk(&task,info)==-1 && map_faults==1);
        in_irq=0;assert(ws63_native_iob_map_status(task,9,&status)==AUDIO_OK && status.fault==map_result);
        stop(task);assert(ws63_native_iob_map_status(task,9,&status)==AUDIO_OK && status.fault==map_result);
    }
}
static void map_trace_boundaries(void)
{
    reset();requested.map_valid=1;requested.follow_parent=1;
    memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
    ws63_native_iob_build build;
    assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
    uint16_t task=build.handle;uint8_t info[12]={0};
    ws63_iob_map_trace h;ws63_iob_event_observation row,canary;
    memset(&row,0xa5,sizeof(row));canary=row;memset(&h,0xa5,sizeof(h));
    assert(ws63_native_iob_map_trace_read(task,10,0,0,&h,&row)==AUDIO_E_STATE && !memcmp(&row,&canary,sizeof(row)));
    assert(ws63_native_iob_map_trace_read(task,9,0,0,&h,&row)==AUDIO_E_ARGUMENT);
    ws63_iob_first_parent first,first_canary;memset(&first_canary,0xa5,sizeof(first_canary));first=first_canary;
    assert(ws63_native_iob_first_parent_read(task,9,&h,&first)==AUDIO_E_BUSY && !memcmp(&first,&first_canary,sizeof(first)));
    map_result=AUDIO_OK;event_result=event_corrupt_lm=0;event_corrupt_mask=0;
    for(unsigned n=0;n<12;n++) {
        expected_begin=(AUDIO_RADIO_MASK-100u+n*160u)&AUDIO_RADIO_MASK;expected_fine=20;
        selected=(ws63_event_map){.revision=n+1,.instant=(expected_begin-80u)&AUDIO_RADIO_MASK,
            .reference_sequence=n+2,.reference_age_us=100,.remote_begin={expected_begin,20}};
        memset(selected.sed_map,0xff,10);selected.sed_map[0]=(uint8_t)(0x80u|n);selected.sed_map[9]=15;
        wr32(info,(expected_begin+1u)&AUDIO_RADIO_MASK);wr16(info+10,20);
        wr16(info+8,(uint16_t)(n*environments[task][49]));in_irq=1;
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
        witness_result=n==2?AUDIO_E_STALE:AUDIO_OK;
#endif
        assert(evt_task_gle_iob_start_cbk(&task,info)==0);
        assert(ws63_native_iob_map_trace_read(task,9,0,0,&h,&row)==AUDIO_E_CONTEXT);
        in_irq=0;
    }
    assert(ws63_native_iob_map_trace_read(task,9,0,0,&h,&row)==AUDIO_OK);
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    assert(witness_calls==9); /* first +8 bounded changes, not every event */
#else
    assert(witness_calls==1);
#endif
    assert(ws63_native_iob_first_parent_read(task,9,&h,&first)==AUDIO_OK &&
        first.captured && first.result==AUDIO_OK && first.snapshot.revision==1 && first.transition.revision==1);
    ws63_iob_first_parent accepted=first;
    in_irq=1;assert(ws63_native_iob_first_parent_read(task,9,&h,&first)==AUDIO_E_CONTEXT);in_irq=0;
    assert(ws63_native_iob_first_parent_read(task,10,&h,&first)==AUDIO_E_STATE && !memcmp(&first,&accepted,sizeof(first)));
    assert(h.generation==9 && h.installation && h.changes==11 && h.used==8 && h.overflow==3 && !h.invalid && !h.saturated);
    assert(row.ordinal==12 && row.revision==12 && row.map_before_native && row.map_after_native && row.lm_after_native &&
        !memcmp(row.live_map,selected.sed_map,10));
    assert(ws63_native_iob_map_trace_read(task,9,WS63_IOB_MAP_STARTUP,0,&h,&row)==AUDIO_OK && row.ordinal==1);
    assert(ws63_native_iob_map_trace_read(task,9,WS63_IOB_MAP_STARTUP,8,&h,&row)==AUDIO_E_ARGUMENT);
    assert(ws63_native_iob_map_trace_read(task,9,WS63_IOB_MAP_BEFORE_CHANGE,7,&h,&row)==AUDIO_OK && row.ordinal==8);
    assert(ws63_native_iob_map_trace_read(task,9,WS63_IOB_MAP_CHANGE,7,&h,&row)==AUDIO_OK && row.ordinal==9);
    uint32_t installation=h.installation;
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    ws63_iob_first_parent selected_proof=first_canary;
    assert(ws63_native_iob_selected_parent_read(task,9,installation,0,&h,&selected_proof)==AUDIO_OK &&
        selected_proof.captured && selected_proof.result==AUDIO_OK && selected_proof.snapshot.revision==2);
    assert(ws63_native_iob_selected_parent_read(task,9,installation,1,&h,&selected_proof)==AUDIO_OK &&
        selected_proof.captured && selected_proof.result==AUDIO_E_STALE && !selected_proof.snapshot.revision);
    selected_proof=first_canary;
    assert(ws63_native_iob_selected_parent_read(task,10,installation,0,&h,&selected_proof)==AUDIO_E_STATE &&
        !memcmp(&selected_proof,&first_canary,sizeof(selected_proof)));
    assert(ws63_native_iob_selected_parent_read(task,9,installation+1u,0,&h,&selected_proof)==AUDIO_E_STALE &&
        !memcmp(&selected_proof,&first_canary,sizeof(selected_proof)));
    in_irq=1;
    assert(ws63_native_iob_selected_parent_read(task,9,installation,0,&h,&selected_proof)==AUDIO_E_CONTEXT &&
        !memcmp(&selected_proof,&first_canary,sizeof(selected_proof)));in_irq=0;
    assert(ws63_native_iob_selected_parent_read(task,9,installation,8,&h,&selected_proof)==AUDIO_E_ARGUMENT);
#else
    assert(ws63_native_iob_selected_parent_read(task,9,installation,0,&h,&first)==AUDIO_E_UNSUPPORTED &&
        !memcmp(&first,&accepted,sizeof(first)));
#endif
    stop(task);assert(ws63_native_iob_map_trace_read(task,9,0,0,&h,&row)==AUDIO_OK && row.ordinal==12);
    assert(ws63_native_iob_first_parent_read(task,9,&h,&first)==AUDIO_OK && !memcmp(&first,&accepted,sizeof(first)));
    reset();assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
    assert(ws63_native_iob_map_trace_read(build.handle,9,0,0,&h,NULL)==AUDIO_OK && h.installation!=installation && !h.changes && !h.used);
    assert(ws63_native_iob_map_trace_read(build.handle,9,0,0,&h,&row)==AUDIO_E_ARGUMENT);
#if defined(WS63_AUDIO_IOB_MEDIA_UPDATE) || defined(WS63_AUDIO_PCM_BODY_PERIODIC)
    assert(ws63_native_iob_selected_parent_read(build.handle,9,installation,0,&h,&selected_proof)==AUDIO_E_STALE);
    assert(ws63_native_iob_selected_parent_read(build.handle,9,h.installation,0,&h,&selected_proof)==AUDIO_E_BUSY);
#endif
    first=first_canary;assert(ws63_native_iob_first_parent_read(build.handle,9,&h,&first)==AUDIO_E_BUSY &&
        !memcmp(&first,&first_canary,sizeof(first)));
    stop(build.handle);expected_begin=999;expected_fine=20;
}
static void steady_event_map(void)
{
    /* Same bytes can carry a new effective instant. The LM and live SED
     * remain independent of both RAM snapshots, even after the first eight. */
    for(unsigned damage=0;damage<2;damage++) {
        reset();requested.map_valid=1;requested.follow_parent=1;
        memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
        ws63_native_iob_build build;
        assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
        uint16_t task=build.handle;uint8_t info[12]={0};
        map_result=AUDIO_OK;event_starts=map_queries=map_faults=0;
        for(unsigned n=0;n<=10;n++) {
            const unsigned revision=n<2?1u:n<4?2u:3u;
            expected_begin=999+n*160u;expected_fine=20;
            selected=(ws63_event_map){.revision=revision,.instant=800+(revision-1)*320,
                .reference_sequence=12+n,.reference_age_us=n+1,.remote_begin={expected_begin,20}};
            memcpy(selected.sed_map,requested.sed_map,10);
            if(n>=4)selected.sed_map[0]=0x80;
            wr32(info,expected_begin+1u);wr16(info+10,20);
            wr16(info+8,(uint16_t)(n*environments[task][49]));
            /* Damage before programming must be repaired on every event. */
            memset(lm_env[task]+76,0,10);sed(task)[14]=0;sed(task)[70]=0;
            if(n==10) {
                event_corrupt_lm=(int)damage;
                event_corrupt_word=14;event_corrupt_mask=(uint16_t)(1-damage);
            }
            in_irq=1;int result=evt_task_gle_iob_start_cbk(&task,info);in_irq=0;
            ws63_iob_map_status status;ws63_iob_map_trace trace;ws63_iob_event_observation row;
            assert(ws63_native_iob_map_status(task,9,&status)==AUDIO_OK);
            assert(ws63_native_iob_map_trace_read(task,9,WS63_IOB_MAP_CURRENT,0,&trace,&row)==AUDIO_OK);
            assert(status.events==n+1 && status.events==map_queries && status.events==event_starts &&
                status.switches==(n>=4) && trace.changes==revision-1 && status.revision==revision &&
                status.instant==selected.instant && status.remote_begin==expected_begin &&
                status.reference_sequence==12+n && status.reference_age_us==n+1 &&
                !memcmp(status.sed_map,selected.sed_map,10) && !memcmp(row.sed_map,selected.sed_map,10));
            if(n<10) {
                assert(!result && !status.fault && !trace.invalid && row.map_before_native &&
                    row.map_after_native && row.lm_after_native && !memcmp(row.live_map,selected.sed_map,10));
            } else {
                assert(result==-1 && status.fault==AUDIO_E_DATA && trace.invalid==1 && map_faults==1);
                assert(row.map_after_native==damage && row.lm_after_native==!damage);
            }
        }
        in_irq=1;assert(evt_task_gle_iob_start_cbk(&task,info)==-1 && event_starts==11);in_irq=0;
        stop(task);
    }
    expected_begin=999;expected_fine=20;
}
static void post_map_fault(void)
{
    const struct {unsigned word,byte;uint16_t mask;} damage[]={
        {14,0,1},{15,2,1},{16,4,1},{69,6,1},{70,8,1},
        {8,10,0x80},{8,10,0x8000},{70,10,0x8000},{93,10,0x80},{0,10,0},
    };
    for(unsigned i=0;i<sizeof(damage)/sizeof(damage[0]);i++)for(unsigned fail=0;fail<2;fail++) {
        reset();requested.map_valid=requested.follow_parent=1;
        memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
        ws63_native_iob_build build;assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
        uint16_t h=build.handle;uint8_t info[12]={0};wr32(info,1000);wr16(info+10,20);
        selected=(ws63_event_map){.revision=1,.instant=800,.remote_begin={999,20}};
        memcpy(selected.sed_map,requested.sed_map,10);map_result=AUDIO_OK;event_starts=map_faults=0;expected_begin=999;expected_fine=20;
        event_corrupt_word=damage[i].word;event_corrupt_mask=damage[i].mask;
        event_corrupt_lm=event_corrupt_mask==0;
        uint8_t expected[10];memcpy(expected,selected.sed_map,sizeof(expected));
        if(damage[i].byte<sizeof(expected))expected[damage[i].byte]^=1u;
        event_result=fail?-7:0;in_irq=1;
        assert(evt_task_gle_iob_start_cbk(&h,info)==(fail?-7:-1) && event_starts==1 && map_faults==1);in_irq=0;
        ws63_iob_map_status status;ws63_iob_map_trace trace;ws63_iob_rx_phase_stats stats;
        assert(ws63_native_iob_map_status(h,9,&status)==AUDIO_OK && status.fault==AUDIO_E_DATA &&
            status.startup[0].map_after_native==event_corrupt_lm && status.startup[0].lm_after_native==!event_corrupt_lm &&
            status.startup[0].native_result==(fail?-7:0) && !memcmp(status.startup[0].live_map,expected,sizeof(expected)));
        assert(ws63_native_iob_map_trace_read(h,9,0,0,&trace,NULL)==AUDIO_OK && trace.invalid==1);
        assert(ws63_native_iob_rx_phase_read(h,9,&stats,0,NULL)==AUDIO_OK && stats.start_fault.stage==WS63_START_POST_MAP);
        in_irq=1;assert(evt_task_gle_iob_start_cbk(&h,info)==-1 && event_starts==1);in_irq=0;stop(h);
    }
    expected_begin=999;expected_fine=20;
}
static void first_event_fence(void)
{
    for(unsigned bad=0;bad<6;bad++) {
        reset();requested.map_valid=requested.follow_parent=1;
        memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
        requested.first_map=(ws63_first_map){.generation=9,.acb=0,.valid=1,.head_revision=1,.revision=1,.instant=800,
            .local_begin={999,20},.span_us=12750};
        memset(requested.first_map.sed_map,0xff,10);requested.first_map.sed_map[0]=0x80;requested.first_map.sed_map[9]=15;
        if(bad==1)++requested.first_map.local_begin.coarse;
        if(bad==2)++requested.first_map.span_us;
        if(bad==3)first_check_result=AUDIO_E_STALE;
        if(bad==4)first_check_result=AUDIO_E_BUSY;
        ws63_native_iob_build build;assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
        uint16_t h=build.handle;uint8_t info[12]={0};wr32(info,1000);wr16(info+10,20);
        selected=(ws63_event_map){.revision=bad==5?2u:1u,.instant=800,.remote_begin={999,20}};
        memcpy(selected.sed_map,requested.first_map.sed_map,10);map_result=AUDIO_OK;event_starts=map_faults=0;expected_begin=999;expected_fine=20;
        in_irq=1;int result=evt_task_gle_iob_start_cbk(&h,info);in_irq=0;
        ws63_iob_map_status status;ws63_iob_rx_phase_stats stats;
        assert(ws63_native_iob_map_status(h,9,&status)==AUDIO_OK && ws63_native_iob_rx_phase_read(h,9,&stats,0,NULL)==AUDIO_OK);
        if(bad) {
            assert(result==-1 && !event_starts && !status.events && status.fault && stats.start_fault.stage==WS63_START_FIRST_MAP);
            assert(stats.start_fault.first_map_observed_valid &&
                !memcmp(&stats.start_fault.first_map_observed,&selected,sizeof(selected)));
            ws63_iob_start_fault before=stats.start_fault;selected.revision=99;
            in_irq=1;assert(evt_task_gle_iob_start_cbk(&h,info)==-1);in_irq=0;
            assert(ws63_native_iob_rx_phase_read(h,9,&stats,0,NULL)==AUDIO_OK &&
                !memcmp(&before,&stats.start_fault,sizeof(before))); /* first reject is immutable */
        }
        else {
            assert(!result && event_starts==1 && status.events==1 && first_checks==1);
            /* Once started, real future updates use the existing per-event
             * timeline selection, not a permanently pinned startup map. */
            first_check_result=AUDIO_E_BUSY;selected.revision=2;selected.instant=1100;
            wr32(info,1160);wr16(info+8,1);expected_begin=1159;in_irq=1;
            assert(evt_task_gle_iob_start_cbk(&h,info)==0 && first_checks==1);in_irq=0;
        }
        stop(h);
    }
    expected_begin=999;expected_fine=20;
}
static void acquisition(void)
{
    reset();requested.map_valid=1;requested.follow_parent=1;requested.parent_acb=0;requested.role=1;
    memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
    ws63_native_iob_build build;
    assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
    uint16_t task=build.handle;uint8_t *e=environments[task],info[12]={0};
    wr32(info,1000);wr16(info+10,20);wr32(e+84,200);sed(task)[10]=0x8008;
    map_result=AUDIO_OK;event_starts=map_queries=map_faults=0;in_irq=1;
    assert(evt_task_gle_iob_start_cbk(&task,info)==0);
    wr32(e+144,1324);wr16(e+142,20);wr16(e+140,2);sed(task)[10]=80; /* native first RX */
    sync_result=0;assert(ws63_native_iob_sync_acquired(e)==AUDIO_OK);
    assert(sync_update[1]==160 && sync_update[2]==1323 && sync_update[3]==(105u|(2u<<16)));
    assert(rd32(e+144)==1323 && rd16(e+142)==105 && sed(task)[10]==0x8008);
    wr32(info,1160);wr16(info+8,1);expected_begin=1159;
    assert(evt_task_gle_iob_start_cbk(&task,info)==0 && sed(task)[10]==0x8008 && rd32(e+84)==200);
    wr32(info,1323);wr16(info+8,2);wr16(info+10,105);expected_begin=1322;expected_fine=105;
    assert(evt_task_gle_iob_start_cbk(&task,info)==0 && sed(task)[10]==80 && rd32(e+84)==197);
    assert(sed(task)[80]==197 && rd16(e+72)==105);
    /* Zero further shift; bounded observations cannot grow during steady state. */
    for(unsigned n=3;n<12;n++) {
        wr32(info,1323+(n-2)*160);wr16(info+8,(uint16_t)n);expected_begin=rd32(info)-1;
        assert(evt_task_gle_iob_start_cbk(&task,info)==0 && rd32(e+84)==197);
    }
    in_irq=0;ws63_iob_map_status s;assert(ws63_native_iob_map_status(task,9,&s)==AUDIO_OK);
    assert(s.acquisition_adjustments==1 && s.clock_adjustments==1 && s.startup_count==8 && s.events==12);
    assert(s.startup[1].rx_window==0x8008 && s.startup[2].rx_window==80 && s.startup[2].clock_offset==197);
    /* A discontinuity is a fault, not an unbounded hopping-clock adjustment. */
    in_irq=1;wr32(info,3000);wr16(info+8,12);expected_begin=2999;
    assert(evt_task_gle_iob_start_cbk(&task,info)==-1 && map_faults==1 && rd32(e+84)==197);
    in_irq=0;stop(task);expected_begin=999;expected_fine=20;
    for(unsigned failure_case=0;failure_case<3;failure_case++) {
        reset();requested.map_valid=1;requested.follow_parent=1;requested.parent_acb=0;requested.role=1;
        memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
        assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
        task=build.handle;e=environments[task];memset(info,0,sizeof(info));wr32(info,1000);wr16(info+10,20);
        sed(task)[10]=0x8008;in_irq=1;
        assert(evt_task_gle_iob_start_cbk(&task,info)==0);
        wr32(e+144,1324);wr16(e+142,failure_case==0?126:20);wr16(e+140,failure_case==1?1:2);
        sync_result=failure_case==2?2:0;
        assert(ws63_native_iob_sync_acquired(e)==(failure_case==2?AUDIO_E_RESOURCE:AUDIO_E_DATA));
        in_irq=0;assert(ws63_native_iob_map_status(task,9,&s)==AUDIO_OK && s.fault && !s.acquisition_adjustments);
        ws63_iob_rx_phase_stats captured;
        assert(ws63_native_iob_rx_phase_read(task,9,&captured,0,NULL)==AUDIO_OK);
        ws63_iob_acquire_fault first=captured.acquire_fault;
        assert(first.generation==9 && first.installation==build.map_installation &&
            first.reason==(failure_case==0?WS63_ACQUIRE_FINE:failure_case==1?WS63_ACQUIRE_INSTANT:WS63_ACQUIRE_NATIVE_UPDATE));
        assert(first.result==(failure_case==2?AUDIO_E_RESOURCE:AUDIO_E_DATA) && first.coarse==1324 &&
            first.fine==(failure_case==0?126:20) && first.instant==(failure_case==1?1:2) &&
            first.scheduled_event==0 && first.step==1 && first.have_schedule && !first.pending && first.sed_valid);
        /* Later failure/retirement cannot rewrite the first decision's input. */
        wr16(e+142,126);in_irq=1;assert(ws63_native_iob_sync_acquired(e)==AUDIO_E_DATA);in_irq=0;
        assert(ws63_native_iob_rx_phase_read(task,9,&captured,0,NULL)==AUDIO_OK &&
            !memcmp(&first,&captured.acquire_fault,sizeof(first)));
        stop(task);
    }
    sync_result=0;
    /* Independent modular time arithmetic, including the valid closed endpoint
     * produced by RX raw0. This models native update acceptance, not RF time. */
    const uint16_t fine_cases[]={0,1,39,40,124,125,125,0};
    for(unsigned n=0;n<sizeof(fine_cases)/sizeof(fine_cases[0]);n++) {
        reset();requested.map_valid=requested.follow_parent=1;requested.parent_acb=0;requested.role=1;
        memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
        assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
        task=build.handle;e=environments[task];memset(info,0,sizeof(info));wr32(info,1000);wr16(info+10,20);
        wr32(e+84,200);sed(task)[10]=0x8008;in_irq=1;assert(evt_task_gle_iob_start_cbk(&task,info)==0);
        uint32_t coarse=n==6?AUDIO_RADIO_MASK:n==7?0u:1324u;
        uint16_t native_fine=fine_cases[n];wr32(e+144,coarse);wr16(e+142,native_fine);wr16(e+140,2);
        uint64_t modulus=((uint64_t)AUDIO_RADIO_MASK+1u)*125u;
        uint64_t target=((uint64_t)coarse*125u+native_fine+modulus-40u)%modulus;
        assert(ws63_native_iob_sync_acquired(e)==AUDIO_OK);
        assert(sync_update[2]==target/125u && (sync_update[3]&65535u)==target%125u && (sync_update[3]>>16)==2);
        in_irq=0;assert(ws63_native_iob_map_status(task,9,&s)==AUDIO_OK && !s.fault && s.acquisition_adjustments==1);
        assert(s.normalization_seen==(native_fine==125));
        if(native_fine==125)assert(s.normalized_event==2 && s.normalized_tick==target/125u && s.normalized_fine==85);
        if(n==5) {
            wr32(info,1160);wr16(info+8,1);in_irq=1;expected_begin=1159;
            assert(evt_task_gle_iob_start_cbk(&task,info)==0);
            wr32(info,1324);wr16(info+8,2);wr16(info+10,85);expected_begin=1323;expected_fine=85;
            assert(evt_task_gle_iob_start_cbk(&task,info)==0 && sed(task)[10]==80 && rd32(e+84)==196);
            in_irq=0;
        }
        stop(task);expected_begin=999;expected_fine=20;
    }
}
static void check_rx_status(uint16_t task,uint32_t generation,uint32_t descriptors,uint32_t errors,uint32_t missing)
{
    ws63_rx_status_summary h;ws63_rx_status_bin bin;memset(&h,0xa5,sizeof(h));
    ws63_rx_status_summary before=h;
    in_irq=1;assert(ws63_native_iob_rx_status_read(task,generation,&h,0,NULL)==AUDIO_E_CONTEXT);in_irq=0;
    assert(!memcmp(&before,&h,sizeof(h)));
    assert(ws63_native_iob_rx_status_read(task,0,&h,0,NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_native_iob_rx_status_read(task,generation,NULL,0,NULL)==AUDIO_E_ARGUMENT);
#ifdef WS63_AUDIO_PCM_SESSION
    assert(ws63_native_iob_rx_status_read(task,generation,&h,0,NULL)==AUDIO_OK);
    assert(h.generation==generation && h.descriptors==descriptors && h.errors==errors &&
        h.missing_done==missing && !h.overflow && !h.saturated);
    uint32_t sum=0;
    for(unsigned i=0;i<h.used;i++) {
        assert(ws63_native_iob_rx_status_read(task,generation,&h,i,&bin)==AUDIO_OK);
        assert(bin.count && !bin.reserved && bin.signature!=0x8000);sum+=bin.count;
    }
    assert(sum==errors);before=h;memset(&bin,0xa5,sizeof(bin));ws63_rx_status_bin saved=bin;
    assert(ws63_native_iob_rx_status_read(task,generation,&h,h.used,&bin)==AUDIO_E_ARGUMENT);
    assert(!memcmp(&h,&before,sizeof(h)) && !memcmp(&bin,&saved,sizeof(bin)));
#else
    (void)descriptors;(void)errors;(void)missing;(void)bin;
    assert(ws63_native_iob_rx_status_read(task,generation,&h,0,NULL)==AUDIO_E_UNSUPPORTED);
    assert(!memcmp(&before,&h,sizeof(h)));
#endif
}
#ifdef WS63_AUDIO_QUERY_MEDIA
static void rx_stamp_observation(void)
{
    reset();requested.map_valid=1;requested.follow_parent=1;requested.parent_acb=0;
    memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
    ws63_native_iob_build build;ws63_rx_stamp_stats h;ws63_iob_rx_phase row;
    assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
    uint16_t task=build.handle;uint8_t *e=environments[task],info[12]={0};
    wr32(info,1000);wr16(info+10,20);expected_begin=999;expected_fine=20;
    selected.remote_begin=(audio_radio_instant){777,30};selected.reference_sequence=123;
    selected.reference_age_us=456;map_result=AUDIO_OK;in_irq=1;
    assert(evt_task_gle_iob_start_cbk(&task,info)==0);
    assert(ws63_native_iob_rx_stamp_read(task,9,&h,0,NULL)==AUDIO_E_CONTEXT);
#ifdef WS63_AUDIO_VENDOR_RX_BASE
    sed(task)[35]=UINT16_MAX;sed(task)[36]=UINT16_MAX;sed(task)[37]=UINT16_MAX;
#endif
    for(unsigned i=0;i<8;i++)
        ws63_native_iob_rx_phase_record(e,(uint16_t)i,i<5?0x8080:0x8091,0,0);
    ws63_native_iob_rx_phase_record(e,8,0x0090,0,0);
#ifdef WS63_AUDIO_VENDOR_RX_BASE
    assert(sed(task)[35]==UINT16_MAX && sed(task)[36]==UINT16_MAX && sed(task)[37]==UINT16_MAX);
    sed(task)[35]=0;sed(task)[36]=0;sed(task)[37]=0xff80;
#endif
    for(unsigned i=1;i<=120;i++)
        ws63_native_iob_rx_phase_record(e,(uint16_t)(8+i),0x80d0,4242+i,i==1?999:14);
    in_irq=0;
#ifdef WS63_AUDIO_VENDOR_RX_BASE
    assert(ws63_native_iob_rx_stamp_read(task,9,&h,5,&row)==AUDIO_OK && row.ordinal==7);
    for(unsigned i=0;i<2;++i)
        assert(h.base.words[i][0]==65535 && h.base.words[i][1]==65535 && h.base.words[i][2]==127);
#endif
    assert(ws63_native_iob_rx_stamp_read(task,9,&h,6,&row)==AUDIO_OK);
#ifdef WS63_AUDIO_VENDOR_RX_BASE
    assert(!memcmp(&h.base,&(ws63_rx_base_pair){0},sizeof(h.base)) && sed(task)[37]==0xff80);
#endif
    assert(h.descriptors==129 && h.clean==5 && h.sync==3 && h.other==120 && h.missing==1);
    assert(h.sampled==24 && h.overflow==1 && row.ordinal==10 && row.event==9 &&
           row.scheduled_event==0 && row.rx_fine_raw==999 && row.rx_coarse==4243 &&
           row.status==0x80d0 && row.local_tick==1000 && row.remote_tick==777);
    assert(ws63_native_iob_rx_stamp_read(task,9,&h,10,&row)==AUDIO_OK && row.ordinal==17);
    assert(ws63_native_iob_rx_stamp_read(task,9,&h,23,&row)==AUDIO_OK && row.ordinal==121);
    assert(ws63_native_iob_rx_stamp_read(task,9,&h,24,&row)==AUDIO_E_ARGUMENT);
    assert(ws63_native_iob_rx_stamp_read(task,9,NULL,0,NULL)==AUDIO_E_ARGUMENT);
    stop(task);reset();
    assert(ws63_native_iob_rx_stamp_read(task,9,&h,0,&row)==AUDIO_OK && row.ordinal==1);
    next_id=task;requested.generation=10;
    assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK && build.handle==task);
    assert(ws63_native_iob_rx_stamp_read(task,9,&h,0,NULL)==AUDIO_E_STATE);
    assert(ws63_native_iob_rx_stamp_read(task,10,&h,0,NULL)==AUDIO_OK && !h.descriptors && !h.sampled);
    stop(task);reset();
}
#endif
static void rx_phase_observation(void)
{
    reset();requested.map_valid=1;requested.follow_parent=1;requested.parent_acb=0;
    memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
    ws63_native_iob_build build;ws63_iob_rx_phase_stats h;ws63_iob_rx_phase row;
    assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
    uint16_t task=build.handle;uint8_t *e=environments[task],info[12]={0};
    ws63_native_iob_rx_phase_record(e,0,0x8081,1000,999); /* no schedule yet */
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && !h.descriptors);
    check_rx_status(task,9,0,0,0);
    wr32(info,1000);wr16(info+10,20);expected_begin=999;expected_fine=20;
    selected.remote_begin=(audio_radio_instant){777,30};selected.reference_sequence=123;
    selected.reference_age_us=456;map_result=AUDIO_OK;in_irq=1;
    assert(evt_task_gle_iob_start_cbk(&task,info)==0);
    for(unsigned n=1;n<=416;n++)
        ws63_native_iob_rx_phase_record(e,(uint16_t)(n-1),n>=170?0x8081:0x8080,1000+n*80,n>=170?999:100);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,&row)==AUDIO_E_CONTEXT);
    assert(ws63_native_iob_rx_error_read(task,9,&h,0,&row)==AUDIO_E_CONTEXT);
    in_irq=0;
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,&row)==AUDIO_OK);
    assert(h.descriptors==416 && h.errors==247 && h.bit0==247 && !h.missing_done && !h.saturated);
    check_rx_status(task,9,416,247,0);
    assert(h.first_error_ordinal==170 && h.first_error_event==169 && h.last_error_ordinal==416 && h.last_error_event==415);
    assert(h.samples==16 && row.ordinal==1 && row.local_tick==1000 && row.fine==20 &&
        row.remote_tick==777 && row.remote_fine==30 && row.reference_sequence==123 && row.reference_age_us==456);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,15,&row)==AUDIO_OK && row.ordinal==384 &&
        row.status==0x8081 && row.rx_fine_raw==999); /* bad timestamp stays raw */
    assert(ws63_native_iob_rx_phase_read(task,9,&h,16,&row)==AUDIO_E_ARGUMENT);
    assert(ws63_native_iob_rx_error_read(task,9,&h,0,&row)==AUDIO_OK && h.error_samples==4 &&
        h.errors==247 && row.ordinal==170 && row.event==169 && row.status==0x8081 && row.rx_fine_raw==999);
    assert(ws63_native_iob_rx_error_read(task,9,&h,3,&row)==AUDIO_OK && row.ordinal==173);
    assert(ws63_native_iob_rx_error_read(task,9,&h,4,&row)==AUDIO_E_ARGUMENT);
    assert(ws63_native_iob_rx_error_read(task,10,&h,0,&row)==AUDIO_E_STATE);
    assert(ws63_native_iob_rx_error_read(task,0,&h,0,NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_native_iob_rx_error_read(task,9,NULL,0,NULL)==AUDIO_E_ARGUMENT);
    assert(ws63_native_iob_rx_phase_read(task,10,&h,0,&row)==AUDIO_E_STATE);
    stop(task);ws63_native_iob_rx_phase_record(e,500,0x8081,0,0);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.descriptors==416);
    check_rx_status(task,9,416,247,0);
    reset(); /* Retired evidence survives deinit, like the existing map report. */
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.descriptors==416);
    check_rx_status(task,9,416,247,0);
    assert(ws63_native_iob_rx_error_read(task,9,&h,3,&row)==AUDIO_OK && row.ordinal==173 && h.error_samples==4);
    next_id=task;requested.generation=10;
    assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
    assert(build.handle==task && ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_E_STATE);
    assert(ws63_native_iob_rx_phase_read(task,10,&h,0,NULL)==AUDIO_OK && !h.descriptors && !h.samples);
    assert(ws63_native_iob_rx_error_read(task,9,&h,0,NULL)==AUDIO_E_STATE);
    assert(ws63_native_iob_rx_error_read(task,10,&h,0,NULL)==AUDIO_OK && !h.error_samples);
    check_rx_status(task,10,0,0,0);
#ifdef WS63_AUDIO_PCM_SESSION
    ws63_rx_status_summary old;assert(ws63_native_iob_rx_status_read(task,9,&old,0,NULL)==AUDIO_E_STATE);
#endif
    assert(ws63_native_iob_rx_error_read(task,10,&h,0,&row)==AUDIO_E_ARGUMENT);
    stop(task);reset();
}
static uint16_t tracking_setup_native(uint32_t tick,uint16_t fine,uint16_t event,uint8_t role,int actual_task)
{
    reset();requested.role=role;requested.map_valid=1;requested.follow_parent=1;
    memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
    ws63_native_iob_build build;assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
    uint8_t *e=environments[build.handle],info[12]={0};e[118]=1;sed(build.handle)[10]=80;
    eeq_model=actual_task;if(actual_task)wr16(e,build.handle);
    wr32(info,tick);wr16(info+8,event);wr16(info+10,fine);
    expected_begin=(tick-1u)&AUDIO_RADIO_MASK;expected_fine=fine;
    selected.remote_begin=(audio_radio_instant){777,30};map_result=AUDIO_OK;sync_result=0;
    in_irq=1;assert(evt_task_gle_iob_start_cbk(actual_task?(void *)e:&build.handle,info)==0);in_irq=0;
    return build.handle;
}
static uint16_t tracking_setup_role(uint32_t tick,uint16_t fine,uint16_t event,uint8_t role)
{ return tracking_setup_native(tick,fine,event,role,0); }
static uint16_t tracking_setup(uint32_t tick,uint16_t fine,uint16_t event)
{ return tracking_setup_role(tick,fine,event,1); }
static void tracking_apply(uint16_t task,uint32_t tick,uint16_t fine,uint16_t event,int result)
{
    uint8_t info[12]={0};wr32(info,tick);wr16(info+8,event);wr16(info+10,fine);
    expected_begin=(tick-1u)&AUDIO_RADIO_MASK;expected_fine=fine;
    in_irq=1;assert(evt_task_gle_iob_start_cbk(eeq_model?(void *)environments[task]:&task,info)==result);in_irq=0;
}
static void late_error_observation(void)
{
    uint16_t task=tracking_setup(1000,20,0);ws63_iob_rx_phase_stats h;ws63_iob_rx_phase row;
    ws63_native_iob_build other;
    assert(ws63_native_iob_start_configured(input,&requested,&other)==AUDIO_OK);
    in_irq=1;
    for(unsigned n=1;n<=430;n++)
        ws63_native_iob_rx_phase_record(environments[task],(uint16_t)(n-1),n==429?0:0x8080,123456,1023);
    in_irq=0;
    assert(ws63_native_iob_rx_error_read(task,9,&h,0,&row)==AUDIO_OK && h.error_samples==1 &&
        h.errors==1 && h.missing_done==1 && row.ordinal==429 && row.event==428 && !row.status && row.rx_fine_raw==1023);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,15,&row)==AUDIO_OK && row.ordinal==384);
    assert(ws63_native_iob_rx_error_read(other.handle,9,&h,0,NULL)==AUDIO_OK && !h.error_samples && !h.errors);
    check_rx_status(task,9,430,1,1);check_rx_status(other.handle,9,0,0,0);
    stop(other.handle);stop(task);reset();
}
static void start_failure_observation(void)
{
    ws63_iob_rx_phase_stats h,other_stats;ws63_iob_start_fault saved;
    uint16_t task=tracking_setup(1000,20,0);ws63_native_iob_build other;
    assert(ws63_native_iob_start_configured(input,&requested,&other)==AUDIO_OK);
    unsigned starts_before=event_starts;map_result=AUDIO_E_STALE;
    tracking_apply(task,1160,21,1,-1);
    assert(event_starts==starts_before);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK);
    assert(h.start_fault.stage==WS63_START_EVENT_MAP && h.start_fault.error==AUDIO_E_STALE &&
        h.start_fault.local==1160 && h.start_fault.fine==21 && h.start_fault.event==1 &&
        h.start_fault.previous_local==1000 && h.start_fault.previous_event==0 &&
        h.start_fault.previous_fine==20 && h.start_fault.have_schedule && h.start_fault.info_valid &&
        h.start_fault.map_reject.stage==WS63_MAP_REJECT_REFERENCE && h.start_fault.map_reject.checked_us==101000 &&
        h.start_fault.map_reject.reference_us==999 && h.start_fault.map_reject.reference_sequence==42);
    saved=h.start_fault;tracking_apply(task,1320,22,2,-1);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && !memcmp(&saved,&h.start_fault,sizeof(saved)));
    assert(ws63_native_iob_rx_phase_read(other.handle,9,&other_stats,0,NULL)==AUDIO_OK && !other_stats.start_fault.stage);
    stop(other.handle);stop(task);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && !memcmp(&saved,&h.start_fault,sizeof(saved)));
    evt_task_gle_iob_env_deinit();
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && !memcmp(&saved,&h.start_fault,sizeof(saved)));
    next_id=task;requested.generation=10;
    assert(ws63_native_iob_start_configured(input,&requested,&other)==AUDIO_OK);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_E_STATE);
    assert(ws63_native_iob_rx_phase_read(task,10,&h,0,NULL)==AUDIO_OK && !h.start_fault.stage &&
        !h.start_fault.map_reject.stage);
    stop(task);
    /* Existing coarse-phase guard remains unchanged, with its actual oracle. */
    task=tracking_setup(1000,20,0);tracking_apply(task,1169,20,1,-1);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK &&
        h.start_fault.stage==WS63_START_COARSE_PHASE && h.start_fault.expected==1160 &&
        h.start_fault.local==1169 && h.start_fault.error==AUDIO_E_STALE);stop(task);
    /* Freeze watchdog for this duplicate-event fixture to reach the independent
     * schedule-step guard. No change to production supervision. */
    task=tracking_setup(1000,20,0);formal_live=0;tracking_apply(task,1000,20,0,-1);formal_live=1;
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK &&
        h.start_fault.stage==WS63_START_EVENT_STEP && !h.start_fault.expected);stop(task);
    for(unsigned null_info=0;null_info<2;null_info++) {
        task=tracking_setup(1000,20,0);uint8_t info[12]={0};
        if(!null_info)environments[task][49]=0;
        in_irq=1;assert(evt_task_gle_iob_start_cbk(&task,null_info?NULL:info)==-1);in_irq=0;
        assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK &&
            h.start_fault.stage==WS63_START_INPUT && h.start_fault.info_valid==!null_info &&
            h.start_fault.error==AUDIO_E_DATA);stop(task);
    }
    reset();expected_begin=999;expected_fine=20;
}
static void continuous_tracking(void)
{
    const int errors[]={0,3,-3,4,-4,32,-32,33,-33};
    for(unsigned i=0;i<sizeof(errors)/sizeof(errors[0]);i++) {
        uint16_t task=tracking_setup(1000,20,0);uint8_t *e=environments[task];ws63_iob_rx_phase_stats h;
        int error=errors[i],mag=error<0?-error:error;
        uint8_t before[8];memcpy(before,e+140,8);
        assert(ws63_native_iob_sync_track(e,0,1000,(uint16_t)(65-error))==AUDIO_OK);
        assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.track_seen==1);
        assert(h.track_requested==(unsigned)(mag>=4 && mag<=32));
        assert(h.track_invalid==(unsigned)(mag>32) && !h.track_fault);
        assert(sed(task)[10]==80); /* No widening. */
        if(h.track_requested) {
            uint32_t target=1320;int fine=20+error;
            if(fine<0) { fine+=125;--target; }
            assert(sync_update[2]==target && sync_update[3]==((2u<<16)|(unsigned)fine));
            assert(ws63_native_iob_sync_track(e,0,1000,65)==AUDIO_OK);
            tracking_apply(task,target,(uint16_t)fine,2,0);
            assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.track_applied==1 && !h.track_pending);
        } else assert(!memcmp(before,e+140,8));
        stop(task);
    }
    /* 30-bit coarse and16-bit event rollover, including fine carry. */
    uint32_t base=AUDIO_RADIO_MASK-100u;uint16_t task=tracking_setup(base,120,65535);
    uint8_t *e=environments[task];ws63_iob_rx_phase_stats h;
    assert(ws63_native_iob_sync_track(e,65535,base+1,82)==AUDIO_OK);
    assert(sync_update[2]==220 && sync_update[3]==((1u<<16)|3u));
    tracking_apply(task,220,3,1,0);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.track_applied==1);
    stop(task);
    /* Rejected scheduler request must not publish a partial update. */
    task=tracking_setup(1000,20,0);e=environments[task];uint8_t before[8];memcpy(before,e+140,8);sync_result=2;
    assert(ws63_native_iob_sync_track(e,0,1000,60)==AUDIO_E_RESOURCE);
    assert(!memcmp(before,e+140,8));
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && !h.track_requested && h.track_fault==AUDIO_E_RESOURCE);
    stop(task);
    /* Stale/raw/stop evidence cannot trigger an update; teardown cancels an
     * accepted pending update only after native destroy returns success. */
    task=tracking_setup(1000,20,0);e=environments[task];
    assert(ws63_native_iob_sync_track(e,65535,1000,60)==AUDIO_OK);
    assert(ws63_native_iob_sync_track(e,0,1000,999)==AUDIO_OK);
    assert(ws63_native_iob_sync_track(e,0,100000,60)==AUDIO_OK);
    wr32(e+80,1);assert(ws63_native_iob_sync_track(e,0,1000,60)==AUDIO_OK);wr32(e+80,0);
    assert(ws63_native_iob_sync_track(e,0,1000,60)==AUDIO_OK);stop(task);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.track_invalid==3 && h.track_requested==1 && h.track_cancelled==1 && !h.track_pending);
    assert(ws63_native_iob_sync_track(e,0,1000,60)==AUDIO_OK);
    /* A successful request alone is not proof that the future instant applied. */
    task=tracking_setup(1000,20,0);e=environments[task];
    assert(ws63_native_iob_sync_track(e,0,1000,60)==AUDIO_OK);
    tracking_apply(task,1320,20,2,-1);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.track_fault==AUDIO_E_STALE && !h.track_applied);
    assert(h.start_fault.stage==WS63_START_TRACK_APPLY && h.start_fault.expected==sync_update[2] &&
        h.start_fault.track_fine==(uint16_t)sync_update[3] && h.start_fault.local==1320 && h.start_fault.event==2);
    stop(task);
    task=tracking_setup(1000,20,0);e=environments[task];
    assert(ws63_native_iob_sync_track(e,0,1000,60)==AUDIO_OK);
    evt_task_gle_iob_env_deinit();
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.track_cancelled==1 && !h.track_pending);
    reset();expected_begin=999;expected_fine=20;
}

static void radio_supervision(void)
{
    for(uint8_t role=0;role<2;role++) {
        local_us=1000000;
        uint16_t task=tracking_setup_role(1000,20,0,role);
        uint8_t *e=environments[task];ws63_iob_rx_phase_stats h;map_faults=0;
        for(unsigned i=1;i<=32;i++) {
            local_us+=20000;
            tracking_apply(task,1000+i*160,20,(uint16_t)i,0);
            assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK);
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_EMPTY)
            assert(h.sync_closed==i && h.sync_missing==i && h.sync_lost==(i==32));
#else
            assert(!h.sync_closed && !h.sync_missing && !h.sync_lost);
#endif
        }
        assert(ws63_native_iob_sync_track(e,31,6120,65)==AUDIO_OK);
        assert(ws63_native_iob_sync_track(e,32,6120,999)==AUDIO_OK);
        assert(ws63_native_iob_sync_track(e,32,999999,65)==AUDIO_OK);
        assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK);
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_EMPTY)
        assert(h.sync_missing==32 && h.sync_lost && h.sync_invalid==3);
        ws63_iob_sync_status status;
        assert(ws63_native_iob_sync_status(task,9,&status)==AUDIO_OK && status.generation==9 &&
            status.active && status.lost && status.losses==1 && !status.recovered && !status.expired);
        in_irq=1;assert(ws63_native_iob_sync_status(task,9,&status)==AUDIO_E_CONTEXT);in_irq=0;
        assert(ws63_native_iob_sync_status(task,10,&status)==AUDIO_E_STATE);
#endif
        assert(ws63_native_iob_sync_track(e,32,6120,65)==AUDIO_OK);
        assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && !h.sync_lost && !h.sync_missing);
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_EMPTY)
        assert(h.sync_recovered==1 && h.sync_losses==1);
#endif
        for(unsigned i=33;i<=65;i++) {
            local_us+=20000;tracking_apply(task,1000+i*160,20,(uint16_t)i,0);
        }
        local_us+=999999;tracking_apply(task,11560,20,66,0);
        ++local_us;
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_EMPTY)
        tracking_apply(task,11720,20,67,-1);
        ws63_iob_map_status m;assert(ws63_native_iob_map_status(task,9,&m)==AUDIO_OK);
        assert(m.fault==AUDIO_E_TIMEOUT && map_faults==1 && active[task] && lm[task]);
        assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.sync_expired && h.sync_losses==2);
        assert(h.start_fault.stage==WS63_START_SYNC && h.start_fault.error==AUDIO_E_TIMEOUT && h.start_fault.event==67);
#else
        tracking_apply(task,11720,20,67,0);assert(!map_faults);
#endif
        stop(task);assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK);
        next_id=task;requested.generation=10;ws63_native_iob_build build;
        assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
        assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_E_STATE);
        assert(ws63_native_iob_rx_phase_read(task,10,&h,0,NULL)==AUDIO_OK && !h.sync_losses && !h.sync_expired);
        stop(task);
    }
    /* fine=125-raw needs carry before comparing reservation bounds. */
    local_us=1000000;uint16_t task=tracking_setup_role(AUDIO_RADIO_MASK-15u,0,65520,0);
    for(unsigned i=1;i<=32;i++) {
        local_us+=20000;
        tracking_apply(task,(AUDIO_RADIO_MASK-15u+i*160u)&AUDIO_RADIO_MASK,0,(uint16_t)(65520u+i),0);
    }
    ws63_iob_rx_phase_stats h;uint32_t tick=(AUDIO_RADIO_MASK-15u+32u*160u)&AUDIO_RADIO_MASK;
    assert(ws63_native_iob_sync_track(environments[task],16,(tick-1u)&AUDIO_RADIO_MASK,0)==AUDIO_OK);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && !h.sync_missing && !h.sync_lost);
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_EMPTY)
    assert(h.sync_losses==1 && h.sync_recovered==1 && !h.sync_invalid);
#endif
    stop(task);
    reset();expected_begin=999;expected_fine=20;local_us=1000000;
}

static void radio_cancel_supervision(void)
{
    for(uint8_t role=0;role<2;role++) {
        local_us=1000000;
        uint16_t task=tracking_setup_role(1000,20,65520,role);
        uint8_t *e=environments[task],info[12]={0};ws63_iob_rx_phase_stats h;
        unsigned calls=cancel_calls;map_faults=0;
        for(unsigned i=1;i<=32;i++) {
            local_us+=10000;wr16(info+8,(uint16_t)(65520+i));wr32(info,1000+i*160);
            in_irq=1;assert(evt_task_gle_iob_cancel_cbk(&task,info)==0);in_irq=0;
            assert(rd16(e+150)==(uint16_t)(65520+i) && rd32(e+152)==1000+i*160);
            assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK);
            assert(h.counter_cancels==i && h.counter_low==i+1);
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_EMPTY)
            assert(h.sync_closed==i && h.sync_missing==i && h.sync_lost==(i==32));
#endif
        }
        /* Late RX from the last started event cannot undo cancelled losses
         * or queue a clock correction for an obsolete reservation. */
        assert(ws63_native_iob_sync_track(e,65520,1000,65)==AUDIO_OK);
        assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && !h.track_pending);
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_EMPTY)
        assert(h.sync_lost && !h.sync_recovered && h.sync_invalid==1);
#endif
        local_us+=1000000;wr16(info+8,17);wr32(info,6280);
        in_irq=1;
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_EMPTY)
        assert(evt_task_gle_iob_cancel_cbk(&task,info)==-1);
#else
        assert(evt_task_gle_iob_cancel_cbk(&task,info)==0);
#endif
        in_irq=0;
        assert(cancel_calls==calls+33 && rd16(e+150)==17 && rd32(e+152)==6280);
        assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.counter_cancels==33 &&
            h.counter_low==34 && !h.counter_fault && active[task] && lm[task]);
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_EMPTY)
        assert(h.sync_expired && map_faults==1);
#else
        assert(!h.sync_expired && !map_faults);
#endif
        stop(task);
        /* Formal stop/fault/parent loss makes tx_live false independently
         * of env80. Native cancellation and count bookkeeping still run. */
        local_us=1000000;task=tracking_setup_role(1000,20,0,role);
        for(unsigned i=1;i<=32;i++) { local_us+=10000;tracking_apply(task,1000+i*160,20,(uint16_t)i,0); }
        formal_live=0;map_faults=0;local_us+=2000000;
        wr16(info+8,33);wr32(info,6280);
        in_irq=1;assert(evt_task_gle_iob_cancel_cbk(&task,info)==0);in_irq=0;
        tracking_apply(task,6440,20,34,0);
        assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && !h.sync_expired && !map_faults);
#if defined(WS63_AUDIO_PCM_SESSION) || defined(WS63_AUDIO_IOB_UPDATE_EMPTY)
        assert(h.sync_closed==32 && h.sync_missing==32 && h.sync_lost);
#endif
        assert(h.counter_starts==34 && h.counter_cancels==1);stop(task);
    }
    reset();local_us=1000000;expected_begin=999;expected_fine=20;
}

static void counter_carry(void)
{
    for(unsigned role=0;role<2;role++) {
        reset();requested.map_valid=requested.follow_parent=1;requested.role=(uint8_t)role;
        memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
        ws63_native_iob_build out;ws63_iob_rx_phase_stats h;
        assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_OK);
        uint16_t task=out.handle;uint8_t *e=environments[task],info[12]={0};
        map_result=AUDIO_OK;map_faults=0;expected_fine=20;in_irq=1;
        uint32_t cancelled=0;
        for(uint32_t n=0;n<140000;n++) {
            wr32(info,1000+n*160);wr16(info+8,(uint16_t)n);wr16(info+10,20);
            expected_begin=999+n*160;
            if(n==65535 || n%997==0) { /* includes cancelled wrap and long empty runs */
                assert(evt_task_gle_iob_cancel_cbk(&task,info)==0);++cancelled;
            } else {
                assert(evt_task_gle_iob_start_cbk(&task,info)==0);
                assert(before_base==n && after_base==n+1u);
            }
            assert(native_base(e)==n+1u && !map_faults);
        }
        in_irq=0;
        assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.counter_wraps==2 &&
            h.counter_starts+h.counter_cancels==140000 && h.counter_cancels==cancelled && !h.counter_fault);
        stop(task);assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.counter_wraps==2);
        /* Same slot/address new generation cannot inherit the old high word. */
        next_id=task;requested.generation=10;
        assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_OK);
        assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_E_STATE);
        assert(ws63_native_iob_rx_phase_read(task,10,&h,0,NULL)==AUDIO_OK && !h.counter_wraps && !h.counter_starts);
        stop(task);
    }
    /* Two live slots interleaved: a cancelled wrap belongs only to its owner.
     * A non-unit native step must carry by the actual increment, not +1 low. */
    reset();requested.map_valid=requested.follow_parent=1;
    memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
    ws63_native_iob_build pair[2];ws63_iob_rx_phase_stats left,right;
    assert(ws63_native_iob_start_configured(input,&requested,&pair[0])==AUDIO_OK);
    assert(ws63_native_iob_start_configured(input,&requested,&pair[1])==AUDIO_OK);
    uint16_t a=pair[0].handle,b=pair[1].handle;uint8_t cancelled_info[12]={0};
    environments[a][49]=3;in_irq=1;
    for(unsigned n=0;n<21846;n++) {
        wr16(cancelled_info+8,(uint16_t)(n*3u));
        assert(evt_task_gle_iob_cancel_cbk(&a,cancelled_info)==0);
        if(n<32) { wr16(cancelled_info+8,(uint16_t)n);assert(evt_task_gle_iob_cancel_cbk(&b,cancelled_info)==0); }
    }
    in_irq=0;
    assert(ws63_native_iob_rx_phase_read(a,9,&left,0,NULL)==AUDIO_OK && left.counter_wraps==1 && left.counter_low==2);
    assert(ws63_native_iob_rx_phase_read(b,9,&right,0,NULL)==AUDIO_OK && !right.counter_wraps && right.counter_low==32);
    stop(a);stop(b);
    for(unsigned bad=1;bad<=5;bad++) {
        reset();requested.map_valid=requested.follow_parent=1;
        memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
        ws63_native_iob_build out;ws63_iob_rx_phase_stats h;
        assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_OK);
        uint16_t task=out.handle;uint8_t *e=environments[task],info[12]={0};
        wr32(info,1000);wr16(info+10,20);expected_begin=999;map_result=AUDIO_OK;map_faults=0;
        if(bad<=3)counter_corrupt=bad;
        else if(bad==4) { wr32(e+232,0x7fffff);wr16(e+164,65535); }
        else wr32(e+236,1);
        in_irq=1;assert(evt_task_gle_iob_start_cbk(&task,info)==-1 && map_faults);
        in_irq=0;assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.counter_fault && !h.counter_wraps);
        /* Finish/callback failures are outside this pre-native snapshot. */
        if(bad<=3)assert(!h.start_fault.stage);
        else assert(h.start_fault.stage==WS63_START_COUNTER && h.start_fault.error==h.counter_fault);
        stop(task);
    }
    reset();expected_begin=999;expected_fine=20;
}

#ifdef WS63_AUDIO_PROFILE_INSTALL_TEST
#ifdef WS63_AUDIO_VENDOR_CHILD_MAP
/* Fixed SED_STAMP vector. The original parent excludes two centre channels
 * whose neighbours remain usable. An adjacent-channel union would be wrong. */
static const uint8_t stamp_parent[10]={0xff,0xff,0xff,0xef,0xff,0xff,0xff,0xef,0xff,0x0f};
static const uint8_t stamp_child[10]={0xaa,0xaa,0x4a,0x45,0x55,0x55,0x55,0x45,0x55,0x05};
#ifdef WS63_AUDIO_VENDOR_B2_MAP
/* This installer fixture has no crypto owner. The real B2 admission and
 * nonzero epoch fence are exercised separately in test_native_llcp. */
static audio_result group_check;
audio_result ws63_vendor_b2_map_check(uint16_t acb,uint32_t generation,uint32_t epoch,
                                      const ws63_first_map *first)
{
    assert(irq && !acb && generation==9 && !epoch && first && first->valid);
    assert(!memcmp(first->sed_map,stamp_parent,10) && first->instant==80 && first->revision==1);
    return selected.revision==4?group_check:AUDIO_OK;
}
#endif
static void check_child_sed(uint16_t handle,const uint8_t map[10])
{
    const uint16_t *s=sed(handle);
    assert(s[14]==rd16(map) && s[15]==rd16(map+2) && s[16]==rd16(map+4) &&
           s[69]==rd16(map+6) && s[70]==(0x8000u|rd16(map+8)));
}
static void child_map_boundaries(const ws63_native_iob_config *c)
{
    const uint8_t bad[][10]={{5},{3},{0x0a,0,0,0,0,0,0,0,0,0x10}};
    const uint8_t two[10]={3,0,0,0,0,0,0,0,0,12};
    const uint8_t projected[10]={2,0,0,0,0,0,0,0,0,4};
    uint8_t out[10];
    for(unsigned n=0;n<3;n++) {
        memcpy(out,stamp_child,10);
        assert(ws63_iob_child_map(c,bad[n],out)==AUDIO_E_DATA && !memcmp(out,stamp_child,10));
    }
    assert(ws63_iob_child_map(c,two,out)==AUDIO_OK && !memcmp(out,projected,10));
    ws63_native_iob_config other=*c;
    other.follow_parent=0;
    assert(ws63_iob_child_map(&other,stamp_parent,out)==AUDIO_OK && !memcmp(out,stamp_parent,10));
    other=*c;other.phy_profile=WS63_IOB_PHY_GFSK1M;
    assert(ws63_iob_child_map(&other,stamp_parent,out)==AUDIO_OK && !memcmp(out,stamp_parent,10));
}
static void vendor_child_events(const audio_iob_wire *wire,unsigned slot_damage)
{
    const unsigned follower=profile_parent.reference.role;
    const uint8_t *first=follower?stamp_child:stamp_parent;
    ws63_native_iob_start_plan plan;
    ws63_native_iob_build build;
    ws63_iob_parent original=profile_parent;
    requested.guard=guard;
    if(follower) {
        /* Nonempty parent, empty projection. Reject both at translation and
         * if it first becomes visible at the pre-construction map fence. */
        const uint8_t empty[10]={5};
        unsigned before=starts;
        ws63_iob_parent invalid=profile_parent;
        memcpy(invalid.sed_map,empty,10);
        memset(&plan,0xa5,sizeof(plan));
        ws63_native_iob_start_plan saved=plan;
        assert(ws63_native_iob_translate(wire,&invalid,local_us,&plan)==AUDIO_E_DATA);
        assert(!memcmp(&plan,&saved,sizeof(plan)));
        profile_first_map=empty;
        assert(ws63_native_iob_start_into(wire,&profile_parent,0,&plan,&build)==AUDIO_E_DATA);
        assert(!build.retained && !build.scheduler_called && !profile_bindings && starts==before);
        profile_validations=0;
    }
    /* The first reservation has a newer parent map than translation. Keep
     * the raw parent as the admission witness, and publish only the child. */
    profile_first_map=stamp_parent;
    assert(ws63_native_iob_start_into(wire,&profile_parent,0,&plan,&build)==AUDIO_OK);
    assert(!memcmp(&original,&profile_parent,sizeof(original)) && build.installed && build.scheduler_called);
    assert(!memcmp(plan.config.first_map.sed_map,stamp_parent,10));
    assert(!memcmp(plan.config.sed_map,first,10) && !memcmp((uint8_t *)plan.legacy+50,first,10));
    assert(!memcmp(copied+50,first,10));
    uint16_t task=build.handle;
    check_child_sed(task,first);
#ifdef WS63_AUDIO_VENDOR_SLOT_TRACE
    /* Each run reuses a handle and generation. No previous trace may survive. */
    ws63_iob_phy_observation retained;
    assert(ws63_native_iob_phy_read(task,9,&retained)==AUDIO_OK && !retained.slot.before &&
           !retained.slot.after && !retained.slot.differences);
#endif
    const ws63_first_map *bound=&plan.config.first_map;
    expected_span=follower?4000u:3500u;
    expected_fine=bound->local_begin.fine_us;
    assert(bound->span_us==expected_span);
    map_result=AUDIO_OK;event_starts=map_faults=first_checks=map_queries=witness_calls=0;
    uint8_t info[12]={0},expected[10];
    memcpy(expected,first,10);
    for(unsigned n=0;n<(follower?4u:3u);n++) {
        expected_begin=bound->local_begin.coarse+n*80u;
        wr32(info,expected_begin+1);wr16(info+8,(uint16_t)n);wr16(info+10,expected_fine);
        selected=(ws63_event_map){.revision=n+1,.instant=80u+n*80u,.reference_sequence=12+n,
            .reference_age_us=100,.remote_begin=bound->remote_begin};
        selected.remote_begin.coarse+=n*80u;
        memcpy(selected.sed_map,stamp_parent,10);
        if(n==1 || n==2) {
            /* One centre disappears, then a non-centre only. */
            selected.sed_map[0]=(uint8_t)(n==1?0xfdu:0xfcu);
            expected[0]=follower?0xa8u:selected.sed_map[0];
#ifdef WS63_AUDIO_VENDOR_B2_MAP
            if(follower)expected[0]=stamp_child[0];
#endif
        } else if(n==3) {
            memset(selected.sed_map,0,10);selected.sed_map[0]=5;
#ifdef WS63_AUDIO_VENDOR_B2_MAP
            if(group_check)memcpy(selected.sed_map,stamp_parent,10);
#endif
        }
        ws63_event_map parent=selected;
        /* Flip one scheduling bit on only one side of group 1. The final
         * retained word at group 2 is good in every case. */
        if(n==1 && slot_damage) {
            event_corrupt_word=slot_damage==1?50u:78u;
            event_corrupt_mask=1;
            if(slot_damage==1)sed(task)[50]^=1u;
        }
        in_irq=1;int rc=evt_task_gle_iob_start_cbk(environments[task],info);in_irq=0;
        if(n==1 && slot_damage) {
            event_corrupt_mask=0;
            if(slot_damage==2)sed(task)[78]^=1u;
        }
        ws63_iob_map_status status;
        assert(!memcmp(&selected,&parent,sizeof(parent)) && first_checks==1 && map_queries==n+1);
        assert(ws63_native_iob_map_status(task,9,&status)==AUDIO_OK);
        if(n==3) {
            audio_result reason=AUDIO_E_DATA;
#ifdef WS63_AUDIO_VENDOR_B2_MAP
            if(group_check)reason=group_check;
#endif
            assert(rc==-1 && map_faults==1 && status.fault==reason && status.events==3 &&
                   status.revision==3 && event_starts==3 && active[task]);
        } else {
            unsigned switches=follower && n==2?1u:n;
#ifdef WS63_AUDIO_VENDOR_B2_MAP
            if(follower)switches=0;
#endif
            assert(!rc && !status.fault && !map_faults && status.events==n+1 && event_starts==n+1 &&
                   status.revision==n+1 && status.switches==switches);
            const ws63_iob_event_observation *row=&status.startup[n];
            assert(row->map_before_native && row->map_after_native && row->lm_after_native &&
                   !memcmp(row->sed_map,expected,10) && !memcmp(row->live_map,expected,10));
        }
        assert(!memcmp(status.sed_map,expected,10) && !memcmp(lm_env[task]+76,expected,10));
        check_child_sed(task,expected);
    }
    assert(witness_calls==1 && !memcmp(plan.config.first_map.sed_map,stamp_parent,10));
    stop(task);assert(ws63_native_iob_unbind(task)==AUDIO_OK);
#ifdef WS63_AUDIO_VENDOR_SLOT_TRACE
    assert(ws63_native_iob_phy_read(task,8,&retained)==AUDIO_E_STATE);
    assert(ws63_native_iob_phy_read(task,9,&retained)==AUDIO_OK);
    const ws63_iob_slot_trace *span=&retained.slot;
    if(follower) {
        /* The fourth event fails its map fence before the native call. */
        assert(span->installation==build.map_installation && span->installation && !span->invalid &&
               span->before==3 && span->after==3 && span->first==0 && span->last==2 &&
               span->last_check+1==retained.checks && !retained.mismatches &&
               retained.sed100==26 && (retained.sed156&511u)==13);
        assert(span->differences==(slot_damage?1u:0u) && span->bad_side==slot_damage);
        if(slot_damage)assert(span->bad_group==1 && span->bad_field==(slot_damage==1?8u:9u) &&
                             span->bad_value==(slot_damage==1?27u:(retained.sed156^1u)));
    } else assert(!span->installation && !span->before && !span->after);
#endif
    profile_first_map=NULL;profile_validations=0;next_id=1;
    expected_span=12750;expected_begin=999;expected_fine=20;
}
#endif
static void profile_installation(void)
{
#ifdef WS63_AUDIO_PCM_PERIOD_SWITCH
    const uint32_t periods[]={10000,20000,10000};
#else
    const uint32_t periods[]={AUDIO_WS63_PCM_DEFAULT_PERIOD_US};
#endif
#ifdef WS63_AUDIO_PCM_PSK4M
    const unsigned radios[]={WS63_IOB_PHY_PSK4M_MCS10,WS63_IOB_PHY_GFSK1M,WS63_IOB_PHY_PSK4M_MCS10};
#elif defined(WS63_AUDIO_VENDOR_GFSK2M)
    const unsigned radios[]={WS63_IOB_PHY_GFSK1M,WS63_IOB_PHY_GFSK2M,WS63_IOB_PHY_GFSK1M};
#else
    const unsigned radios[]={WS63_IOB_PHY_GFSK1M};
#endif
    for(unsigned role=0;role<2;role++) for(unsigned damage=0;damage<=8;damage++) {
        reset();
        /* Reuse the same native handle through every row, without reset/deinit
         * between cycles. This is an installer model, not parent negotiation. */
        for(unsigned cycle=0;cycle<sizeof(periods)/sizeof(periods[0]);cycle++) {
        for(unsigned radio=0;radio<sizeof(radios)/sizeof(radios[0]);radio++) {
        profile_check=1;profile_validations=profile_bindings=0;next_id=1;
        const uint32_t period=periods[cycle];profile_period=period;
        audio_as_configuration ap[2];
        ap[0]=(audio_as_configuration){.present=7,.format=audio_pcm_16k(period),
            .qos={.interval_us=period,.maximum_sdu=(uint16_t)(period*32u/1000u),
                .transport_ms=20,.buffer_ms=60,.set_id=1,.group_id=1}};
        ap[1]=ap[0];audio_iob_wire proposal,received;
        assert(audio_ws63_pcm_pair(ap)==AUDIO_OK);
        assert(audio_ws63_pcm_proposal(ap,(uint8_t)role,0x123456,3220,&proposal)==AUDIO_OK);
        profile_radio=radios[radio];
        profile_offset=profile_radio==WS63_IOB_PHY_PSK4M_MCS10?4u:period==20000?44u:23u;
#ifdef WS63_AUDIO_PCM_PSK4M
        if(!profile_radio) {
            /* Private native catalog check only. Fixed service peer policy
             * still rejects this alternate row until a normal catalog
             * negotiation/selection exists. */
            proposal.first_frame=proposal.second_frame=0;
            proposal.first_bw=proposal.second_bw=0;
            proposal.first_pilot=proposal.second_pilot=3;
            proposal.first_max_time=proposal.second_max_time=profile_offset;
            proposal.event_interval=profile_offset*2u;
        }
#endif
#ifdef WS63_AUDIO_VENDOR_GFSK2M
        if(profile_radio==WS63_IOB_PHY_GFSK2M) {
            proposal.instant=3240; /* conditional 5 ms parent phase */
            proposal.first_bw=proposal.second_bw=1;
            profile_offset=13;
            proposal.first_max_time=proposal.second_max_time=13;
            proposal.event_interval=26;
        }
#endif
        uint8_t encoded[AUDIO_IOB_WIRE_MAX];size_t size=0;
        assert(audio_iob_wire_encode(AUDIO_IOB_ESTABLISH,&proposal,encoded,sizeof(encoded),&size)==AUDIO_OK);
        assert(audio_iob_wire_decode(AUDIO_IOB_ESTABLISH,encoded,size,&received)==AUDIO_OK);
        assert(audio_ws63_pcm_peer_supported(ap,(uint8_t)role,&received)==
            (int)(radios[0]==profile_radio));
        profile_parent=(ws63_iob_parent){.acb=0,.timeout_native=500,
            .duration_88_ticks=8,.duration_92_ticks=8,
            .reference={.generation=9,.sequence=2,.interval_ticks=period/125u,
                .observed_us=local_us,.role=(uint8_t)role,.local_tick=role?1000u:0u}};
        memset(profile_parent.sed_map,0xff,10);profile_parent.sed_map[9]=15;
#ifdef WS63_AUDIO_PCM_PSK4M
        audio_iob_wire mixed=received;
        mixed.second_frame=profile_radio?0u:1u;mixed.second_bw=profile_radio?0u:2u;
        mixed.second_pilot=profile_radio?3u:2u;mixed.second_max_time=profile_radio?23u:4u;
        mixed.event_interval=mixed.first_max_time+mixed.second_max_time;
        ws63_native_iob_start_plan rejected,saved;memset(&saved,0xa5,sizeof(saved));rejected=saved;
        unsigned calls_before=starts;
        assert(ws63_native_iob_translate(&mixed,&profile_parent,local_us,&rejected)==AUDIO_E_UNSUPPORTED);
        assert(!memcmp(&rejected,&saved,sizeof(saved)) && starts==calls_before);
#endif
#ifdef WS63_AUDIO_VENDOR_GFSK2M
        if(profile_radio==WS63_IOB_PHY_GFSK2M) {
            ws63_native_iob_start_plan plan;
            assert(ws63_native_iob_translate(&received,&profile_parent,local_us,&plan)==AUDIO_OK);
            assert(plan.config.phy_profile==WS63_IOB_PHY_GFSK2M && plan.phase_us==5000 &&
                plan.config.reservation_ticks==(role?30u:26u));
#ifdef WS63_AUDIO_VENDOR_CHILD_MAP
            const uint8_t centres[10]={0xaa,0xaa,0x4a,0x55,0x55,0x55,0x55,0x55,0x55,0x05};
            const uint8_t *initial=role?centres:profile_parent.sed_map;
            assert(!memcmp(plan.config.sed_map,initial,10) && !memcmp((uint8_t *)plan.legacy+50,initial,10));
            if(!damage) {
                if(role)child_map_boundaries(&plan.config);
                vendor_child_events(&received,0);
#ifdef WS63_AUDIO_VENDOR_SLOT_TRACE
                if(role) {
                    vendor_child_events(&received,1);
                    vendor_child_events(&received,2);
                }
#endif
#ifdef WS63_AUDIO_VENDOR_B2_MAP
                if(role) {
                    group_check=AUDIO_E_UNSUPPORTED;
                    vendor_child_events(&received,0);
                    group_check=AUDIO_OK;
                }
#endif
            }
#else
            assert(!memcmp(plan.config.sed_map,profile_parent.sed_map,10));
#endif
            audio_iob_wire changed=received;
            changed.first_crc_type=changed.second_crc_type=1;
            assert(ws63_native_iob_translate(&changed,&profile_parent,local_us,&plan)==AUDIO_E_UNSUPPORTED);
            changed=received;changed.first_crc=changed.second_crc=0xc3cc8716u;
            assert(ws63_native_iob_translate(&changed,&profile_parent,local_us,&plan)==AUDIO_E_UNSUPPORTED);
            changed=received;changed.second_bw=0;changed.second_max_time=23;
            changed.instant=3220;changed.event_interval=36;
            assert(ws63_native_iob_translate(&changed,&profile_parent,local_us,&plan)==AUDIO_E_UNSUPPORTED);
        }
#endif
        /* requested is only the old stub's IRQ expectation; no hand-built
         * timing config is passed to the installer in this integration. */
        requested.guard=guard;corrupt=damage;unsigned before=scheduled;
        ws63_native_iob_build build;
        audio_result result=ws63_native_iob_start_negotiated(&received,&profile_parent,&build);
        if(!damage) {
            assert(result==AUDIO_OK && build.installed && build.scheduler_called && !build.retained);
            assert(scheduled==before+1 && profile_validations==3 && profile_bindings==1);
            assert(rd16(copied+9)==period/125u);
            stop(build.handle);assert(ws63_native_iob_unbind(build.handle)==AUDIO_OK);
        } else {
            assert(result!=AUDIO_OK && !build.retained && !build.scheduler_called);
            assert(scheduled==before && !profile_bindings && profile_validations==1);
            assert(!active[build.handle]);
        }
        assert(!irq && !task_lock && !profile_bindings && !active[1]);profile_check=0;
        }
        }
    }
    puts("Shared profile -> wire -> native plan -> pre-scheduler env/SED; both roles, eight corruption cases: MODEL ONLY");
}
#endif
#ifdef WS63_AUDIO_VENDOR_GFSK2M
static void gfsk2_installation_readback(void)
{
    for(unsigned role=0;role<2;role++) {
        /* Change only CRC across the delegated event. A later good read must
         * not hide the first pair or contaminate the PHY mismatch count. */
        reset();requested.role=(uint8_t)role;requested.phy_profile=WS63_IOB_PHY_GFSK2M;
        ws63_native_iob_build changed;
        assert(ws63_native_iob_start_configured(input,&requested,&changed)==AUDIO_OK);
        uint8_t point[12]={0};wr16(point+8,65535);
        in_irq=1;event_corrupt_word=5;event_corrupt_mask=1;
        assert(evt_task_gle_iob_start_cbk(&changed.handle,point)==0);
        event_corrupt_mask=0;sed(changed.handle)[5]^=1u;wr16(point+8,0);
        assert(evt_task_gle_iob_start_cbk(&changed.handle,point)==0);
        in_irq=0;stop(changed.handle);
        ws63_iob_phy_observation saved;
        assert(ws63_native_iob_phy_read(changed.handle,9,&saved)==AUDIO_OK &&
               saved.crc_valid==3 && saved.crc_pre_event==65535 && saved.crc_post_event==65535 &&
               saved.crc_pre==requested.shared_crc24 && saved.crc_post==(requested.shared_crc24^1u) &&
               saved.vendor_crc==requested.shared_crc24 && saved.crc_diff==2 && !saved.mismatches);

        for(unsigned stage=0;stage<3;stage++) {
            reset();requested.role=(uint8_t)role;requested.phy_profile=WS63_IOB_PHY_GFSK2M;
            if(!stage)corrupt=10; /* RX BW flips during construction */
            ws63_native_iob_build build;
            const unsigned schedules_before=scheduled;
            const audio_result r=ws63_native_iob_start_configured(input,&requested,&build);
            if(!stage) {
                assert(r!=AUDIO_OK && scheduled==schedules_before && !build.retained && !active[build.handle]);
            } else {
                assert(r==AUDIO_OK && scheduled==schedules_before+1 && build.installed);
                uint8_t info[12]={0};in_irq=1;
                unsigned starts_before=event_starts;
                assert(evt_task_gle_iob_start_cbk(&build.handle,info)==0 && event_starts==starts_before+1);
                if(stage==1)sed(build.handle)[46]^=0x0100u;
                else {event_corrupt_word=46;event_corrupt_mask=0x0100u;}
                assert(evt_task_gle_iob_start_cbk(&build.handle,info)==-1 && event_starts==starts_before+stage);
                in_irq=0;stop(build.handle);
            }
            ws63_iob_phy_observation observed;
            assert(ws63_native_iob_phy_read(build.handle,9,&observed)==AUDIO_OK &&
                observed.profile==WS63_IOB_PHY_GFSK2M && observed.mismatches==1);
            if(stage) {
                assert(observed.crc_valid==3 && observed.crc_pre==requested.shared_crc24 &&
                    observed.crc_post==requested.shared_crc24 && observed.crc_checks>=4 &&
                    !observed.crc_diff && !observed.crc_saturated);
            } else assert(!observed.crc_valid);
            assert(!irq && !task_lock);
        }
    }
    reset();
}
#endif
#ifdef WS63_AUDIO_PARENT_AUTH
static void secure_installation(void)
{
    for(unsigned role=0;role<2;role++)for(unsigned fault=0;fault<16;fault++) {
        reset();ws63_parent_crypto owner={0};
        secure_damage=crypto_writes=crypto_enable_failed=0;parent_secure_alive=1;
        requested.role=(uint8_t)role;requested.map_valid=requested.follow_parent=1;
        requested.guard=guard;requested.guard_user=&requested;requested.crypto_epoch=1;
#ifdef WS63_AUDIO_PCM_PSK4M
        requested.phy_profile=WS63_IOB_PHY_PSK4M_MCS10;
#endif
        memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;sed(0)[2]=0xf00;
        assert(ws63_parent_crypto_bind(&owner,0,9)==AUDIO_OK);
        uint8_t key[16],iv[8];
        for(unsigned i=0;i<16;i++)key[i]=(uint8_t)(0x71u+i);
        for(unsigned i=0;i<8;i++)iv[i]=(uint8_t)(0x92u+i);
        __wrap_encrypt_set_ccmctr_session_key(1,0,key);lm_gle_acb_set_iv(1,0,iv);
        assert(ws63_parent_crypto_seal(&owner)==AUDIO_OK);
        assert(ws63_parent_crypto_reserve_iob(0,9,1,0x123456,&requested.shared_pid)==AUDIO_OK);
        if(fault==1 || fault==2)secure_damage=fault;
        if(fault==3)crypto_enable_failed=1;
        if(fault==4) { failure=5;expected_native_status=-1; }
        if(fault==5)guard_post=AUDIO_E_STALE;
        if(fault==6)parent_secure_alive=0;
        if(fault>=12)guard_pre=fault==12?AUDIO_E_STALE:fault==13?AUDIO_E_BUSY:fault==14?AUDIO_E_TIMEOUT:AUDIO_E_CANCELLED;
        unsigned before=scheduled;ws63_native_iob_build build;
        audio_result r=ws63_native_iob_start_configured(input,&requested,&build);
        assert(build.crypto_consumed==(fault<12 && fault!=1 && fault!=2 && fault!=6));
        if(fault>=12) {
            assert(r==guard_pre && build.admission==guard_pre && !build.retained && !owner.iso_active);
            assert(!owner.claim_installed && !crypto_writes && scheduled==before);
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
            assert(!owner.identity_cache.valid && !owner.observation.cache_installs);
#endif
            if(fault==12 || fault==13) {
                /* Native construction fully unwound before another attempt.
                 * No namespace was consumed; the same claimed epoch/ID may
                 * reach one actual secure installation after a fresh guard. */
                assert(!active[build.handle] && !lm[build.handle]);
                guard_calls=0;guard_pre=AUDIO_OK;
                assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK &&
                    build.crypto_consumed && build.scheduler_called && owner.iso_active &&
                    owner.claim_installed && crypto_writes==3 && scheduled==before+1u);
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
                assert(owner.identity_cache.valid==1 && owner.identity_cache.epoch==1 &&
                    owner.identity_cache.id==requested.shared_pid && owner.observation.cache_installs==1);
#endif
            }
        } else if(fault>=1 && fault<=6) {
            assert(r!=AUDIO_OK);
            if(fault<=3 || fault==6) {
                assert(scheduled==before && !build.retained && !owner.iso_active);
                assert(crypto_writes==(fault==3?3u:0u));
            } else assert(build.retained && owner.iso_active && scheduled==before+1);
        } else {
            assert(r==AUDIO_OK && build.installed && build.scheduler_called && owner.iso_active);
            uint16_t h=build.handle;uint8_t info[12]={0};unsigned called=event_starts;
            in_irq=1;
            if(fault==7)sed(0)[2]=0;
            if(fault==8) { sed(h)[32]=99;unsigned n=links;evt_task_gle_iob_init_link_param(environments[h]);assert(links==n && sed(h)[32]==99); }
            if(fault==9) { sed(h)[32]=99;unsigned n=init_calls;evt_task_gle_iob_init_sed(environments[h]);assert(init_calls==n && sed(h)[32]==99); }
            if(fault==10)sed(h)[3]^=1;
            if(fault>=7 && fault<=10)assert(evt_task_gle_iob_start_cbk(&h,info)==-1 && event_starts==called);
            assert(ws63_native_iob_reap_configured(h,9)==AUDIO_E_CONTEXT);in_irq=0;
        }
        if(owner.iso_active) {
            uint16_t h=build.handle;assert(ws63_parent_crypto_retire(&owner)==AUDIO_E_BUSY);
            assert(ws63_native_iob_reap_configured(h,9)==AUDIO_E_BUSY);
            if(fault==11)evt_task_gle_iob_env_deinit();
            else assert(evt_task_gle_iob_destory(h)==0);
            assert(ws63_native_iob_reap_configured(h,9)==AUDIO_E_BUSY && owner.iso_active);
            unsigned calls=starts;ws63_native_iob_build retry;
            assert(ws63_native_iob_start_configured(input,&requested,&retry)==AUDIO_E_BUSY && starts==calls);
            lm[h]=0;assert(ws63_native_iob_reap_configured(h,10)==AUDIO_E_STALE);
            assert(ws63_native_iob_reap_configured(h,9)==AUDIO_OK && !owner.iso_active);
            assert(ws63_native_iob_reap_configured(h,9)==AUDIO_OK);
            if(!owner.fault && fault<7) {
                uint32_t id=99;
                assert(ws63_parent_crypto_reserve_iob(0,9,1,0,&id)==AUDIO_E_STATE && id==99);
                assert(ws63_parent_crypto_reserve_iob(0,9,2,0x123456,&id)==AUDIO_E_SECURITY && id==99);
            }
        }
        assert(ws63_parent_crypto_retire(&owner)==AUDIO_OK && ws63_parent_crypto_cleared(&owner));
#ifdef WS63_AUDIO_PCM_CRYPTO_IDENTITY_CACHE
        assert(!owner.identity_cache.valid && !owner.identity_cache.mask);
#endif
        secure_damage=crypto_enable_failed=0;parent_secure_alive=1;
    }
    reset();
}
#endif
#ifdef WS63_AUDIO_PCM_PSK4M
static void psk_installation(void)
{
    for(unsigned role=0;role<2;role++)for(unsigned damage=0;damage<9;damage++) {
        reset();requested.role=(uint8_t)role;requested.phy_profile=WS63_IOB_PHY_PSK4M_MCS10;
        corrupt=damage?damage+9u:0;unsigned before=scheduled;
        ws63_native_iob_build b;audio_result r=ws63_native_iob_start_configured(input,&requested,&b);
        if(damage) {
            assert(r!=AUDIO_OK && scheduled==before && !b.retained);
            ws63_iob_phy_observation failed;
            assert(ws63_native_iob_phy_read(b.handle,9,&failed)==AUDIO_OK && failed.handle==b.handle && failed.mismatches==1);
            continue;
        }
        assert(r==AUDIO_OK && b.installed && scheduled==before+1);
        assert(copied[23]==0x22 && (copied[32]&15u)==10);
        ws63_iob_phy_observation o;
        assert(ws63_native_iob_phy_read(b.handle,9,&o)==AUDIO_OK && o.profile==1 && !o.mismatches);
        assert((o.sed92&0x6707u)==0x6404 && (o.sed126&63u)==0x3b);
        assert(o.format_tx==2 && o.format_rx==2 && o.bandwidth_tx==4 && o.bandwidth_rx==4);
#ifdef WS63_AUDIO_PCM_1440_SESSION
        assert(o.timing_valid && o.role==role && o.env_group==requested.group_ticks &&
            o.env104==requested.reservation_ticks && o.env108==requested.reservation_ticks &&
            o.env_event==requested.event_ticks && o.env_first==requested.first_offset_ticks &&
            o.env_events==requested.event_count && o.sed100==requested.event_ticks &&
            (o.sed156&511u)==requested.first_offset_ticks && (o.sed62&8191u)==requested.event_count &&
            o.sed98==(0x1100u|requested.event_count) && o.sed91==requested.event_count);
#endif
        uint32_t psk[2];assert(audio_iob_syncword_encode(requested.shared_pid,1,psk)==AUDIO_OK);
        assert(o.sync[0]==(uint16_t)psk[0] && o.sync[1]==(uint16_t)(psk[0]>>16));
        assert(o.sync[2]==(uint16_t)psk[1] && o.sync[3]==(uint16_t)(psk[1]>>16));
        evt_task_gle_iob_update_sed(environments[b.handle]); /* native clears rate, wrapper restores all fields */
        assert((sed(b.handle)[46]&0x6707u)==0x6404);
        uint8_t info[12]={0};in_irq=1;unsigned calls=event_starts;
        assert(evt_task_gle_iob_start_cbk(&b.handle,info)==0 && event_starts==calls+1);
#ifdef WS63_AUDIO_PCM_1440_SESSION
        /* Observer copies raw runtime values, never re-encodes the requested
         * row as a fake readback or changes the existing PHY decision. */
        sed(b.handle)[50]^=1u;
        assert(evt_task_gle_iob_start_cbk(&b.handle,info)==0);
        in_irq=0;assert(ws63_native_iob_phy_read(b.handle,9,&o)==AUDIO_OK &&
            o.sed100==(requested.event_ticks^1u) && o.env_event==requested.event_ticks);
        sed(b.handle)[50]^=1u;in_irq=1;
        /* Installation equality is not a runtime invariant for every field.
         * Preserve the changed raw byte, without inventing its HW semantics. */
        uint16_t saved90=sed(b.handle)[45];sed(b.handle)[45]&=0xffu;
        assert(evt_task_gle_iob_start_cbk(&b.handle,info)==0);
        in_irq=0;assert(ws63_native_iob_phy_read(b.handle,9,&o)==AUDIO_OK &&
            o.sed91==0 && o.env_events==requested.event_count);
        sed(b.handle)[45]=saved90;in_irq=1;
#endif
        assert(ws63_native_iob_phy_read(b.handle,9,&o)==AUDIO_E_CONTEXT);
        sed(b.handle)[63]^=4;calls=event_starts;
        assert(evt_task_gle_iob_start_cbk(&b.handle,info)==-1 && event_starts==calls);
        in_irq=0;assert(ws63_native_iob_phy_read(b.handle,9,&o)==AUDIO_OK &&
            o.mismatches==1 && (o.sed126&63u)==(0x3bu^4u));
        in_irq=1;
        evt_task_gle_iob_update_sed(environments[b.handle]);
        assert(evt_task_gle_iob_start_cbk(&b.handle,info)==-1 && event_starts==calls); /* fault stays latched */
        in_irq=0;assert(ws63_native_iob_phy_read(b.handle,9,&o)==AUDIO_OK && o.mismatches==1);
        stop(b.handle);assert(ws63_native_iob_phy_read(b.handle,9,&o)==AUDIO_OK);
        assert(ws63_native_iob_phy_read(b.handle,10,&o)==AUDIO_E_STATE);
    }
    for(unsigned role=0;role<2;role++) {
        reset();requested.role=(uint8_t)role;requested.phy_profile=WS63_IOB_PHY_PSK4M_MCS10;
        ws63_native_iob_build b;
        assert(ws63_native_iob_start_configured(input,&requested,&b)==AUDIO_OK);
        event_corrupt_word=84;event_corrupt_mask=0x0400u;
        uint8_t info[12]={0};unsigned calls=event_starts;in_irq=1;
        assert(evt_task_gle_iob_start_cbk(&b.handle,info)==-1 && event_starts==calls+1);
        in_irq=0;ws63_iob_phy_observation o;
        assert(ws63_native_iob_phy_read(b.handle,9,&o)==AUDIO_OK &&
            o.mismatches==1 && (o.sed168&0x0c00u)==0x0c00u);
        stop(b.handle);
    }
    reset();puts("PSK4M constructor and runtime corruption gates: MODEL ONLY");
}
#endif
static void schedule_position(void)
{
    for(uint8_t role=0;role<2;role++) {
        reset();requested.map_valid=requested.follow_parent=1;requested.role=role;
        memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
        ws63_native_iob_build build;
        assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
        uint16_t task=build.handle;uint32_t installation=build.map_installation;
        ws63_iob_schedule_position p,canary;memset(&canary,0xa5,sizeof(canary));p=canary;
        assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_E_BUSY && !memcmp(&p,&canary,sizeof(p)));
        assert(ws63_native_iob_schedule_position(task,10,installation,&p)==AUDIO_E_STALE && !memcmp(&p,&canary,sizeof(p)));
        assert(ws63_native_iob_schedule_position(task,9,installation+1,&p)==AUDIO_E_STALE);
        assert(ws63_native_iob_schedule_position(task,9,0,&p)==AUDIO_E_ARGUMENT);
        task_id=16;assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_E_CONTEXT);task_id=15;
        in_irq=1;assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_E_CONTEXT);in_irq=0;
        uint8_t info[12]={0};wr32(info,1000);wr16(info+10,20);
        expected_begin=999;expected_fine=20;map_result=AUDIO_OK;
        selected=(ws63_event_map){.revision=1,.instant=800,.reference_sequence=12,
            .reference_age_us=100,.remote_begin={999,20}};
        memcpy(selected.sed_map,requested.sed_map,10);
        in_irq=1;assert(evt_task_gle_iob_start_cbk(&task,info)==0);in_irq=0;
        assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_OK && p.next_group==1 &&
            p.next_event==1 && p.tx_counter==1 && p.parent_acb==0 && p.role==role && p.generation==9 &&
            p.installation==installation && !p.crypto_epoch);
        /* Actual cursor implementation feeds the selection backend. Only
         * the already-accepted outer channel lifecycle is modeled here. */
        ws63_native_channel channel={.state=WS63_CHANNEL_LINK_READY,.task=15,.generation=9,
            .epoch=7,.handle=task,.acb=0,.owned=1,.build=build};
        channel.plan.config=requested;
        channel.wire=(audio_iob_wire){.set_id=2,.group_id=3,.slot=4,.instant=AUDIO_RADIO_MASK-100u,
            .group_interval=160,.event_interval=40,.events=2,.intra_us=125,.inter_us=125,
            .receiver_order=1,.first_id=requested.shared_pid,.second_id=requested.shared_pid,
            .first_sdu=320,.second_sdu=320,.first_pdu=320,.second_pdu=320,
            .first_period_us=20000,.second_period_us=20000,.first_max_time=20,.second_max_time=20,
            .first_new_packets=1,.second_new_packets=1,.first_flush=1,.second_flush=1,
            .first_feedback=26,.second_feedback=7};
        ws63_native_iob_update selector={0};const ws63_iob_update_window window={1,5,10};
        assert(ws63_native_iob_update_select_bind(&selector,&channel,&window)==AUDIO_OK);
        audio_iob_wire indication={.set_id=2,.group_id=3,.tag=7,
            .instant=(channel.wire.instant+6u*160u)&AUDIO_RADIO_MASK,.update_offset=160};
        uint64_t ordinal=99;
        if(!role)assert(ws63_native_iob_update_choose(&selector,&channel.wire,1,7,&indication,&ordinal)==AUDIO_OK);
        else assert(ws63_native_iob_update_resolve(&selector,&channel.wire,1,&indication,&ordinal)==AUDIO_OK);
        assert(ordinal==6 && indication.instant==((channel.wire.instant+960u)&AUDIO_RADIO_MASK) && indication.update_offset==160);
        audio_iob_wire parameters=channel.wire;parameters.tag=7;audio_iob_update_preparation prepared;
        assert(audio_iob_update_prepare(&channel.wire,ordinal,AUDIO_IOB_PARAMETERS_REQ,&parameters,&indication,&prepared)==AUDIO_OK &&
            prepared.last_old_group==6 && prepared.effective_tick==((indication.instant+160u)&AUDIO_RADIO_MASK));
        /* Cancellation counts too. Local/coarse timestamps deliberately wrap
         * and jump; they are NOT an ordinal source. Native callback counter
         * wraps16 bits, distinct from the separately carried39-bit identity. */
        for(unsigned n=1;n<=65536;n++) {
            wr16(info+8,(uint16_t)n);wr32(info,n&1u?AUDIO_RADIO_MASK:0u);
            in_irq=1;assert(evt_task_gle_iob_cancel_cbk(&task,info)==0);in_irq=0;
            if(n==65535 || n==65536) {
                assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_OK &&
                    p.next_group==(uint64_t)n+1u && p.next_event==(uint16_t)(n+1u) && p.tx_counter==(uint64_t)n+1u);
            }
        }
        indication.instant=(uint32_t)((channel.wire.instant+UINT64_C(65542)*160u)&AUDIO_RADIO_MASK);
        if(!role)assert(ws63_native_iob_update_choose(&selector,&channel.wire,1,7,&indication,&ordinal)==AUDIO_OK);
        else assert(ws63_native_iob_update_resolve(&selector,&channel.wire,1,&indication,&ordinal)==AUDIO_OK);
        assert(ordinal==65542);
        wr32(environments[task]+80,1);p=canary;
        assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_E_STATE && !memcmp(&p,&canary,sizeof(p)));
        wr32(environments[task]+80,0);formal_live=0;
        assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_E_STATE);formal_live=1;
        wr32(environments[task]+100,161);
        assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_E_DATA);wr32(environments[task]+100,160);
        /* Skip one callback: supervision accepts a forward gap, but an exact
         * original-schedule cursor must not guess the missing native work.
         * Original cancellation/retirement continues unchanged. */
        unsigned calls=cancel_calls;wr16(info+8,2);
        in_irq=1;assert(evt_task_gle_iob_cancel_cbk(&task,info)==0 && cancel_calls==calls+1);in_irq=0;
        assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_E_STALE && !memcmp(&p,&canary,sizeof(p)));
        assert(ws63_native_iob_update_resolve(&selector,&channel.wire,1,&indication,&ordinal)==AUDIO_E_STALE);
        wr16(info+8,3);in_irq=1;assert(evt_task_gle_iob_cancel_cbk(&task,info)==0);in_irq=0;
        assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_E_STALE);
        stop(task);assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_E_STATE);
        next_id=task;assert(ws63_native_iob_start_configured(input,&requested,&build)==AUDIO_OK);
        assert(build.handle==task && build.map_installation!=installation);
        assert(ws63_native_iob_schedule_position(task,9,installation,&p)==AUDIO_E_STALE);
        assert(ws63_native_iob_schedule_position(task,9,build.map_installation,&p)==AUDIO_E_BUSY);
        stop(task);
    }
    reset();expected_begin=999;expected_fine=20;
}
#ifdef WS63_AUDIO_SCHEDULER_LEASE_TEST
static uint32_t lease_installation(uint16_t task)
{
    ws63_iob_map_trace h;ws63_iob_event_observation o;
    assert(ws63_native_iob_map_trace_read(task,9,WS63_IOB_MAP_CURRENT,0,&h,&o)==AUDIO_OK);
    return h.installation;
}
static void lease_raw(uint16_t task)
{
    uint8_t *e=environments[task],*n=scheduler_nodes[task],*c=scheduler_config[task];
    memset(n,0,32);memset(c,0,72);wr32(e,0x2e0000u|task);
    wr32(n+4,(uint32_t)task+1u);wr32(n+8,0x100u+task);wr32(n+12,1320);
    wr16(n+24,2);wr16(n+26,20);wr32(c+4,160);wr32(c+8,12500);wr32(c+12,12500);c[27]=2;
}
static unsigned lease_guard_calls,lease_guard_action;
static const ws63_iob_schedule_lease *lease_guard_token;
static const ws63_native_schedule_view *lease_guard_view;
static const ws63_native_schedule_request *lease_guard_request;
static audio_result lease_check(void *user)
{
    uint16_t task=*(uint16_t *)user;assert(irq && task<8);++lease_guard_calls;
    if(lease_guard_action==1)formal_live=0;
    if(lease_guard_action==2)assert(evt_task_gle_iob_destory(task)==0);
    if(lease_guard_token) {
        assert(ws63_native_iob_schedule_release(lease_guard_token)==AUDIO_E_CONTEXT);
        uint8_t retained=0;
        assert(ws63_native_iob_schedule_publish(lease_guard_token,lease_guard_view,lease_guard_request,
            lease_check,user,&retained)==AUDIO_E_CONTEXT && !retained);
    }
    return AUDIO_OK;
}
static void lease_setup(uint16_t *task,ws63_iob_schedule_lease *lease,ws63_native_schedule_view *view)
{
    local_us=1000000;*task=tracking_setup_native(1000,20,0,1,1);lease_raw(*task);
    lease_guard_calls=lease_guard_action=0;lease_guard_token=NULL;
    assert(ws63_native_iob_schedule_reserve(*task,9,lease_installation(*task),1500000,lease,view)==AUDIO_OK);
    assert(lease->sequence==1 && view->event==2 && !view->pending);
    ws63_native_schedule_template captured,canary;
    memset(&canary,0x63,sizeof(canary));captured=canary;
    assert(ws63_native_iob_schedule_template_read(lease,&captured)==AUDIO_OK &&
        rd32(captured.bytes)==rd32(environments[*task]) && captured.bytes[28]==0x83 &&
        captured.bytes[30]==2 && captured.bytes[31]==5);
    ws63_iob_schedule_lease stale=*lease;++stale.sequence;
    captured=canary;assert(ws63_native_iob_schedule_template_read(&stale,&captured)==AUDIO_E_STALE &&
        !memcmp(&captured,&canary,sizeof(canary)));
    assert(ws63_native_iob_schedule_template_read(lease,(ws63_native_schedule_template *)(void *)environments[*task])==AUDIO_E_ARGUMENT);
}
static void schedule_lease_model(void)
{
    uint16_t task;ws63_iob_schedule_lease token;ws63_native_schedule_view view;
    /* The capture is observational: duplicate/malformed input disables only
     * the later getter. Original args/results survive; no new task owner. */
    lease_setup(&task,&token,&view);
    unsigned forwarded=comm_start_calls;
    assert(evt_task_comm_task_start(environments[task],NULL)==expected_native_status &&
        comm_start_calls==forwarded+1 && comm_start_env==environments[task] && !comm_start_parameters);
    ws63_native_schedule_template captured_probe,canary_probe;
    memset(&captured_probe,0x63,sizeof(captured_probe));canary_probe=captured_probe;
    assert(ws63_native_iob_schedule_template_read(&token,&captured_probe)==AUDIO_E_DATA && !memcmp(&captured_probe,&canary_probe,sizeof(captured_probe)));
    assert(ws63_native_iob_schedule_release(&token)==AUDIO_OK);stop(task);
    _Alignas(4) uint8_t unowned[368]={0},raw[36]={0};
    forwarded=comm_start_calls;expected_native_status=-7;
    assert(evt_task_comm_task_start(unowned,raw)==-7 && comm_start_calls==forwarded+1 &&
        comm_start_env==unowned && comm_start_parameters==raw);
    expected_native_status=0;
    /* Legacy fixture supplies a handle-only task, not the real env argument.
     * Its incomplete EEQ proof must block actual future publication. */
    local_us=1000000;task=tracking_setup(1000,20,0);lease_raw(task);
    assert(ws63_native_iob_schedule_reserve(task,9,lease_installation(task),1500000,&token,&view)==AUDIO_E_DATA);
    stop(task);
    lease_setup(&task,&token,&view);uint8_t *e=environments[task];
    ws63_iob_schedule_lease untouched;memset(&untouched,0x63,sizeof(untouched));
    ws63_iob_schedule_lease out=untouched;ws63_native_schedule_view v=view;
    assert(ws63_native_iob_schedule_reserve(task,9,token.installation,1500000,&out,&v)==AUDIO_E_BUSY && !memcmp(&out,&untouched,sizeof(out)));
    task_id=16;assert(ws63_native_iob_schedule_reserve(task,9,token.installation,1500000,&out,&v)==AUDIO_E_CONTEXT);
    assert(ws63_native_iob_schedule_release(&token)==AUDIO_E_CONTEXT);task_id=15;
    in_irq=1;assert(ws63_native_iob_schedule_release(&token)==AUDIO_E_CONTEXT);in_irq=0;
    ws63_native_schedule_request invalid={160,1640,4,20,1500001};uint8_t untouched_reference=0;
    assert(ws63_native_iob_schedule_publish(&token,&view,&invalid,lease_check,&task,&untouched_reference)==AUDIO_E_STALE && !untouched_reference);
    invalid.deadline_us=1500000;local_us=999999;
    assert(ws63_native_iob_schedule_publish(&token,&view,&invalid,lease_check,&task,&untouched_reference)==AUDIO_E_DATA && !untouched_reference && !lease_guard_calls);
    local_us=1000000;
    unsigned updates_before=scheduler_publications;
    assert(ws63_native_iob_schedule_acquire_gate(e)==AUDIO_E_BUSY);
    assert(ws63_native_iob_sync_acquired(e)==AUDIO_E_BUSY);
    assert(ws63_native_iob_sync_track(e,0,1000,60)==AUDIO_OK && scheduler_publications==updates_before);
    ws63_iob_rx_phase_stats h;assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && !h.track_requested && h.track_busy);
    tracking_apply(task,1160,20,1,0);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.sync_closed==1 && !h.sync_missing);
    wr16(scheduler_nodes[task]+24,3);wr32(scheduler_nodes[task]+12,1480);
    assert(ws63_native_iob_schedule_refresh(&token,&v)==AUDIO_OK && v.event==3 && v.tick==1480 && view.event==2);
    assert(ws63_native_iob_schedule_release(&token)==AUDIO_OK && ws63_native_iob_schedule_acquire_gate(e)==AUDIO_OK);
    assert(ws63_native_iob_schedule_release(&token)==AUDIO_E_STALE);
    assert(ws63_native_iob_schedule_reserve(task,9,token.installation,1500000,&out,&v)==AUDIO_OK && out.sequence==2);
    assert(ws63_native_iob_schedule_release(&token)==AUDIO_E_STALE);
    assert(ws63_native_iob_schedule_release(&out)==AUDIO_OK);
    assert(ws63_native_iob_sync_track(e,1,1160,60)==AUDIO_OK);
    assert(ws63_native_iob_rx_phase_read(task,9,&h,0,NULL)==AUDIO_OK && h.track_requested==1);
    assert(ws63_native_iob_schedule_reserve(task,9,token.installation,1500000,&out,&v)==AUDIO_E_BUSY);stop(task);

    /* Native pending, capacity, clock and alias failures do not consume seq. */
    local_us=1000000;task=tracking_setup_native(1000,20,0,1,1);lease_raw(task);uint32_t installation=lease_installation(task);
    uint8_t *c=scheduler_config[task];c[70]=1;wr16(c+56,4);wr32(c+60,160);wr32(c+64,1640);wr16(c+68,20);
    assert(ws63_native_iob_schedule_reserve(task,9,installation,1500000,&out,&v)==AUDIO_E_BUSY);c[70]=0;
    wr32(c+8,12499);assert(ws63_native_iob_schedule_reserve(task,9,installation,1500000,&out,&v)==AUDIO_E_DATA);wr32(c+8,12500);
    assert(ws63_native_iob_schedule_reserve(task,9,installation,local_us,&out,&v)==AUDIO_E_TIMEOUT);
    assert(ws63_native_iob_schedule_reserve(task,9,installation,local_us+2000001u,&out,&v)==AUDIO_E_ARGUMENT);
    assert(ws63_native_iob_schedule_reserve(task,9,installation,1500000,(ws63_iob_schedule_lease *)environments[task],&v)==AUDIO_E_ARGUMENT);
    environments[task][118]=0;assert(ws63_native_iob_schedule_reserve(task,9,installation,1500000,&out,&v)==AUDIO_E_BUSY);environments[task][118]=1;
    assert(ws63_native_iob_schedule_reserve(task,9,installation,1500000,&out,&v)==AUDIO_OK && out.sequence==1);
    wr32(environments[task]+80,1);assert(ws63_native_iob_schedule_release(&out)==AUDIO_OK);stop(task);

    for(unsigned mode=0;mode<5;mode++) {
        lease_setup(&task,&token,&view);ws63_native_schedule_request request={.period=160,.tick=1640,.event=4,.fine=20,.deadline_us=1500000};
        uint8_t retained=0;scheduler_probe=1;
        lease_guard_token=&token;
        lease_guard_view=&view;lease_guard_request=&request;
        if(mode==1)sync_result=2;
        if(mode==2)scheduler_corrupt=1;
        if(mode==3)lease_guard_action=1;
        if(mode==4)lease_guard_action=2;
        audio_result expected=mode==1?AUDIO_E_RESOURCE:mode==2?AUDIO_E_DATA:mode>=3?AUDIO_E_STATE:AUDIO_OK;
        assert(ws63_native_iob_schedule_publish(&token,&view,&request,lease_check,&task,&retained)==expected);
        assert(retained==(mode<3) && scheduler_publications==(unsigned)(mode<3) && lease_guard_calls==1);
        if(mode>=3) {
            assert(ws63_native_iob_schedule_release(&token)==AUDIO_OK);
            if(mode==3){formal_live=1;stop(task);}else lm[task]=0;
            continue;
        }
        /* Primary preparation clearing pending, and passing all deadlines,
         * do not retire this loan or allow a second publication. */
        scheduler_config[task][70]=0;local_us=3000000;
        assert(ws63_native_iob_schedule_release(&token)==AUDIO_E_BUSY);
        retained=0;assert(ws63_native_iob_schedule_publish(&token,&view,&request,lease_check,&task,&retained)==AUDIO_E_STATE && retained && scheduler_publications==1);
        ws63_iob_schedule_status status;
        environments[task][7]=1;evt_task_gle_iob_end_process(environments[task]);
        assert(ws63_native_iob_schedule_status(&token,&status)==AUDIO_OK && !status.native_end_seen);
        uint8_t end_info[12]={0};assert(evt_task_gle_iob_evt_cbk(environments[task],end_info)==0);
        evt_task_gle_iob_end_process(environments[task]);
        assert(ws63_native_iob_schedule_status(&token,&status)==AUDIO_OK && status.native_end_seen && !status.native_destroyed);
        assert(evt_task_gle_iob_destory(task)==0);
        assert(ws63_native_iob_schedule_release(&token)==AUDIO_E_BUSY);lm[task]=0;
        assert(ws63_native_iob_reap_configured(task,9)==AUDIO_E_BUSY);
        assert(ws63_native_iob_reap_configured(task,10)==AUDIO_E_STALE);
        /* Held tombstone must not be reused for a new binding. */
        ws63_native_iob_build another;assert(ws63_native_iob_start_configured(input,&requested,&another)==AUDIO_OK);
        ws63_native_iob_build no_slot;assert(ws63_native_iob_start_configured(input,&requested,&no_slot)==AUDIO_E_BUSY);
        assert(ws63_native_iob_schedule_release(&token)==AUDIO_OK && ws63_native_iob_reap_configured(task,9)==AUDIO_OK);stop(another.handle);
        next_id=task;assert(ws63_native_iob_start_configured(input,&requested,&another)==AUDIO_OK);
        retained=0;assert(ws63_native_iob_schedule_publish(&token,&view,&request,lease_check,&task,&retained)==AUDIO_E_STALE && !retained);
        assert(ws63_native_iob_schedule_release(&token)==AUDIO_E_STALE);stop(task);
    }
    /* Absence alone after a failed destructor cannot manufacture quiet. */
    lease_setup(&task,&token,&view);ws63_native_schedule_request request={160,1640,4,20,1500000};uint8_t retained=0;
    scheduler_probe=1;assert(ws63_native_iob_schedule_publish(&token,&view,&request,lease_check,&task,&retained)==AUDIO_OK && retained);
    uint8_t end_info[12]={0};assert(evt_task_gle_iob_evt_cbk(environments[task],end_info)==0);
    evt_task_gle_iob_end_process(environments[task]);
    destroy_result=7;assert(evt_task_gle_iob_destory(task)==7);active[task]=lm[task]=0;
    assert(ws63_native_iob_schedule_release(&token)==AUDIO_E_BUSY);destroy_result=0;
    evt_task_gle_iob_env_deinit();assert(ws63_native_iob_schedule_release(&token)==AUDIO_OK);
    /* Direct destruction/global cleanup cannot replace the missing end edge.
     * Keep the final fault tombstone, rather than manufacturing clean STOP. */
    lease_setup(&task,&token,&view);scheduler_probe=1;retained=0;
    assert(ws63_native_iob_schedule_publish(&token,&view,&request,lease_check,&task,&retained)==AUDIO_OK && retained);
    assert(evt_task_gle_iob_destory(task)==0);lm[task]=0;
    ws63_iob_schedule_status status;assert(ws63_native_iob_schedule_status(&token,&status)==AUDIO_OK &&
        status.native_destroyed && !status.native_end_seen && !status.event_present && !status.lm_present);
    assert(ws63_native_iob_schedule_release(&token)==AUDIO_E_BUSY);
    evt_task_gle_iob_env_deinit();assert(ws63_native_iob_schedule_release(&token)==AUDIO_E_BUSY);
    assert(ws63_native_iob_reap_configured(task,9)==AUDIO_E_BUSY);
    ws63_native_schedule_view frozen=view;
    assert(ws63_native_iob_schedule_refresh(&token,&frozen)==AUDIO_E_STATE && frozen.environment==view.environment && frozen.event==view.event);
}
#ifdef WS63_AUDIO_END_RECEIPT_TEST
static void receipt_end(uint16_t task,uint16_t event)
{
    uint8_t info[12]={0};wr16(info+8,event);in_irq=1;
    assert(evt_task_gle_iob_evt_cbk(environments[task],info)==0);in_irq=0;
}
static void end_receipt_model(void)
{
    local_us=1000000;uint16_t task=tracking_setup_native(1000,20,0,1,1);lease_raw(task);
    uint32_t installation=lease_installation(task);ws63_iob_schedule_lease token;
    ws63_native_schedule_view view;ws63_iob_update_identity value,untouched;
    ws63_iob_identity_receipt receipt,receipt_canary;
    memset(&untouched,0x63,sizeof(untouched));memset(&receipt_canary,0x73,sizeof(receipt_canary));
    value=untouched;receipt=receipt_canary;
    assert(ws63_native_iob_schedule_claim(task,9,installation,1500000,&token,&view)==AUDIO_OK);
    assert(ws63_native_iob_update_checkpoint(&token,1,&value,&receipt)==AUDIO_E_BUSY);
    assert(!memcmp(&value,&untouched,sizeof(value)) && !memcmp(&receipt,&receipt_canary,sizeof(receipt)));
    assert(ws63_native_iob_update_identity_read(task,9,installation,&value)==AUDIO_E_BUSY);
    local_us+=500;receipt_end(task,0);
    assert(ws63_native_iob_update_checkpoint(&token,1,&value,&receipt)==AUDIO_OK && receipt.normal &&
        receipt.next_group==1 && receipt.event==0 && receipt.sequence==token.sequence && receipt.captured_us==local_us);
    ws63_iob_update_identity stable=value;
    environments[task][49]=2;
    assert(ws63_native_iob_update_checkpoint(&token,1,&value,&receipt)==AUDIO_E_DATA && !memcmp(&value,&stable,sizeof(value)));
    environments[task][49]=1;
    tracking_apply(task,1160,20,1,0); /* new active reference, past receipt remains exact */
    assert(ws63_native_iob_update_identity_read(task,9,installation,&value)==AUDIO_E_BUSY);
    assert(ws63_native_iob_update_checkpoint(&token,1,&value,&receipt)==AUDIO_OK && !memcmp(&value,&stable,sizeof(value)));
    assert(ws63_native_iob_update_checkpoint(&token,2,&value,&receipt)==AUDIO_E_BUSY);
    unsigned publications=scheduler_publications;
    assert(ws63_native_iob_sync_track(environments[task],1,1160,60)==AUDIO_OK && scheduler_publications==publications);
    local_us+=500;receipt_end(task,1);
    assert(ws63_native_iob_update_checkpoint(&token,2,&value,&receipt)==AUDIO_OK && receipt.next_group==2);
    ws63_iob_schedule_lease old=token;++old.sequence;
    assert(ws63_native_iob_update_checkpoint(&old,1,&value,&receipt)==AUDIO_E_STALE);
    task_id=16;assert(ws63_native_iob_update_checkpoint(&token,1,&value,&receipt)==AUDIO_E_CONTEXT);task_id=15;
    in_irq=1;assert(ws63_native_iob_update_checkpoint(&token,1,&value,&receipt)==AUDIO_E_CONTEXT);in_irq=0;
    local_us=1500000;assert(ws63_native_iob_update_checkpoint(&token,1,&value,&receipt)==AUDIO_E_TIMEOUT);local_us=1001000;
    assert(ws63_native_iob_schedule_release(&token)==AUDIO_OK);
    assert(ws63_native_iob_update_checkpoint(&token,1,&value,&receipt)==AUDIO_E_STALE);
    assert(ws63_native_iob_schedule_claim(task,9,installation,1500000,&token,&view)==AUDIO_OK && token.sequence==2);
    assert(ws63_native_iob_update_checkpoint(&token,1,&value,&receipt)==AUDIO_E_BUSY); /* no previous lease receipt */
    tracking_apply(task,1320,20,2,0);local_us+=100;receipt_end(task,2);
    assert(ws63_native_iob_update_checkpoint(&token,3,&value,&receipt)==AUDIO_OK);
    assert(ws63_native_iob_schedule_release(&token)==AUDIO_OK);stop(task);

    /* Late/skipped/native failures do not manufacture a normal-END receipt. */
    for(unsigned bad=0;bad<3;bad++) {
        local_us=1000000;task=tracking_setup_native(1000,20,0,1,1);lease_raw(task);installation=lease_installation(task);
        assert(ws63_native_iob_schedule_claim(task,9,installation,1500000,&token,&view)==AUDIO_OK);
        uint8_t info[12]={0};in_irq=1;
        if(bad==0)assert(evt_task_gle_iob_late_cbk(environments[task],info)==0);
        else if(bad==1)assert(evt_task_gle_iob_sket_cbk(environments[task],info)==0);
        else {eeq_result=-7;assert(evt_task_gle_iob_evt_cbk(environments[task],info)==-7);eeq_result=0;}
        in_irq=0;
        assert(ws63_native_iob_update_checkpoint(&token,1,&value,&receipt)==(bad==2?AUDIO_E_DATA:AUDIO_E_BUSY));
        assert(ws63_native_iob_schedule_release(&token)==AUDIO_OK);stop(task);
    }

    /* Expanded END identities survive low16 and coarse30 wrap. This is a
     * Controller-boundary model with a bounded local clock, not elapsed RF time. */
    local_us=1000000;uint32_t origin=AUDIO_RADIO_MASK-1000u;
    task=tracking_setup_native(origin,20,0,1,1);lease_raw(task);installation=lease_installation(task);
    assert(ws63_native_iob_schedule_claim(task,9,installation,1500000,&token,&view)==AUDIO_OK);
    for(uint32_t group=0;group<65538u;group++) {
        uint32_t tick=(origin+group*160u)&AUDIO_RADIO_MASK;
        if(group)tracking_apply(task,tick,20,(uint16_t)group,0);
        assert(ws63_native_iob_sync_track(environments[task],(uint16_t)group,tick,65)==AUDIO_OK);
        receipt_end(task,(uint16_t)group);
        assert(ws63_native_iob_update_checkpoint(&token,(uint64_t)group+1u,&value,&receipt)==AUDIO_OK &&
            receipt.next_group==(uint64_t)group+1u && receipt.event==(uint16_t)group);
    }
    assert(ws63_native_iob_schedule_release(&token)==AUDIO_OK);stop(task);

    /* Existing normal T correction may consume its exact pending tuple; claim
     * suppresses only NEW corrections. Unknown pending is never overwritten. */
    local_us=1000000;task=tracking_setup_native(1000,20,0,1,1);lease_raw(task);installation=lease_installation(task);
    scheduler_probe=1;assert(ws63_native_iob_sync_track(environments[task],0,1000,60)==AUDIO_OK);
    uint8_t *c=scheduler_config[task],*n=scheduler_nodes[task];assert(c[70]==1);
    ws63_iob_schedule_lease canary;memset(&canary,0x63,sizeof(canary));token=canary;
    assert(ws63_native_iob_schedule_reserve(task,9,installation,1500000,&token,&view)==AUDIO_E_BUSY);
    c[64]^=4;assert(ws63_native_iob_schedule_claim(task,9,installation,1500000,&token,&view)==AUDIO_E_BUSY && !memcmp(&token,&canary,sizeof(token)));c[64]^=4;
    assert(ws63_native_iob_schedule_claim(task,9,installation,1500000,&token,&view)==AUDIO_OK && view.pending);
    assert(ws63_native_iob_schedule_refresh(&token,&view)==AUDIO_E_BUSY);
    receipt_end(task,0);tracking_apply(task,1160,20,1,0);receipt_end(task,1);
    uint32_t tick=rd32(c+64);uint16_t fine=rd16(c+68),event=rd16(c+56);
    c[70]=0;wr32(n+12,tick);wr16(n+24,event);wr16(n+26,fine);
    tracking_apply(task,tick,fine,event,0);local_us+=100;receipt_end(task,event);
    assert(ws63_native_iob_schedule_refresh(&token,&view)==AUDIO_OK && !view.pending);
    assert(ws63_native_iob_update_checkpoint(&token,3,&value,&receipt)==AUDIO_OK && receipt.next_group==3);
    assert(scheduler_publications==1); /* claim did not produce a future */
    assert(ws63_native_iob_schedule_release(&token)==AUDIO_OK);stop(task);
}
#endif

#ifdef WS63_AUDIO_PERIOD_INSTALL_TEST
static const char *period_mode;
static uint16_t period_task;
static ws63_iob_schedule_lease period_token;
static unsigned period_guards[2];
static audio_result period_check(void *user,unsigned phase)
{
    assert(user==&period_task && irq && phase<2);++period_guards[phase];
    assert(ws63_native_iob_schedule_release(&period_token)==AUDIO_E_CONTEXT);
    if(phase==1) {
        if(!strcmp(period_mode,"guard"))return AUDIO_E_SECURITY;
        if(!strcmp(period_mode,"guard-busy"))return AUDIO_E_BUSY;
        if(!strcmp(period_mode,"list-hidden"))scheduler_hidden=1;
        if(!strcmp(period_mode,"expire"))local_us=1500000;
        if(!strcmp(period_mode,"clockback"))local_us=999999;
        if(!strcmp(period_mode,"read-expire"))scheduler_read_advance=1500000;
        if(!strcmp(period_mode,"read-clockback"))scheduler_read_advance=999999;
        if(!strcmp(period_mode,"parent-loss"))formal_live=0;
        if(!strcmp(period_mode,"stop"))wr32(environments[period_task]+80,1);
        if(!strcmp(period_mode,"nonce"))wr16(environments[period_task]+164,0);
        if(!strcmp(period_mode,"pid"))sed(period_task)[3]^=1;
        if(!strcmp(period_mode,"cipher"))sed(period_task)[2]|=0x400;
        if(!strcmp(period_mode,"step"))environments[period_task][49]=2;
        if(!strcmp(period_mode,"destroy"))assert(evt_task_gle_iob_destory(period_task)==0);
        if(!strcmp(period_mode,"bad-period"))wr32(scheduler_config[period_task]+4,321);
    }
    return AUDIO_OK;
}
static void period_end(uint16_t event)
{
    uint8_t info[12]={0};wr16(info+8,event);in_irq=1;
    assert(evt_task_gle_iob_evt_cbk(environments[period_task],info)==0);in_irq=0;
}
static void period_consume(const ws63_native_schedule_request *r)
{
    uint8_t *c=scheduler_config[period_task],*n=scheduler_nodes[period_task];
    c[70]=0;wr32(c+4,r->period);wr16(n+24,r->event);wr16(n+26,r->fine);wr32(n+12,r->tick);
}
static void period_wrap(const char *mode)
{
    period_mode=mode;ws63_native_schedule_view view;uint64_t last=3;uint32_t tick=239;
    if(!strcmp(mode,"wrap16")) {
        lease_setup(&period_task,&period_token,&view);period_end(0);
        for(uint32_t i=1;i<65536u;i++) {
            uint8_t info[12]={0};wr16(info+8,(uint16_t)i);in_irq=1;
            assert(evt_task_gle_iob_cancel_cbk(environments[period_task],info)==0);in_irq=0;
        }
        last=65538;tick=1480;
    } else {
        local_us=1000000;period_task=tracking_setup_native(AUDIO_RADIO_MASK-400u,20,0,1,1);lease_raw(period_task);
        wr32(scheduler_nodes[period_task]+12,AUDIO_RADIO_MASK-80u);
        assert(ws63_native_iob_schedule_reserve(period_task,9,lease_installation(period_task),1500000,&period_token,&view)==AUDIO_OK);
        period_end(0);
    }
    period_guards[0]=period_guards[1]=0;scheduler_probe=1;
    ws63_native_schedule_request request={.period=320,.tick=tick,.event=(uint16_t)(last+1u),.fine=20,.deadline_us=1500000};uint8_t retained=0;
    assert(ws63_native_iob_period_arm(&period_token,&view,&request,last,period_check,&period_task,&retained)==AUDIO_OK && retained);
    if(!strcmp(mode,"wrap16")) {
        for(uint32_t i=65536;i<=65538;i++) {
            uint8_t info[12]={0};wr16(info+8,(uint16_t)i);in_irq=1;
            assert(evt_task_gle_iob_cancel_cbk(environments[period_task],info)==0);in_irq=0;
        }
    } else for(uint16_t i=1;i<=3;i++) {
        tracking_apply(period_task,(AUDIO_RADIO_MASK-400u+(uint32_t)i*160u)&AUDIO_RADIO_MASK,20,i,0);period_end(i);
    }
    period_consume(&request);tracking_apply(period_task,tick,20,request.event,0);
    ws63_iob_period_status status;
    assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_OK && status.verified && !status.fault &&
        status.last_old_group==last && status.event==(uint16_t)(last+1u) && status.packet_before==last+1u &&
        status.packet_after==status.packet_before && native_base(environments[period_task])==last+2u);
    assert(ws63_native_iob_schedule_release(&period_token)==AUDIO_OK);period_end(request.event);
    tracking_apply(period_task,(tick+320u)&AUDIO_RADIO_MASK,20,(uint16_t)(request.event+1u),0);period_end((uint16_t)(request.event+1u));
    stop(period_task);
}
static void period_model(const char *mode)
{
    if(!strcmp(mode,"wrap16") || !strcmp(mode,"wrap30")) {period_wrap(mode);return;}
    period_mode=mode;ws63_native_schedule_view view;
    lease_setup(&period_task,&period_token,&view);period_guards[0]=period_guards[1]=0;
    ws63_native_schedule_request request={.period=320,.tick=1640,.event=4,.fine=20,.deadline_us=1500000};
    uint8_t retained=0;scheduler_probe=1;ws63_iob_period_status status,untouched;
    memset(&untouched,0x63,sizeof(untouched));status=untouched;
    ws63_iob_schedule_lease old=period_token;++old.installation;
    assert(ws63_native_iob_period_read(&old,&status)==AUDIO_E_STALE && !memcmp(&status,&untouched,sizeof(status)));
    assert(ws63_native_iob_period_arm(&old,&view,&request,3,period_check,&period_task,&retained)==AUDIO_E_STALE && !retained);
    if(!strcmp(mode,"noop"))request.period=160;
    if(!strcmp(mode,"phase")){request.period=160;++request.tick;}
    if(!strcmp(mode,"wrong-event"))request.event=5;
    if(!strcmp(mode,"publish-error"))sync_result=2;
    if(!strcmp(mode,"publish-corrupt"))scheduler_corrupt=1;
    audio_result armed;
#ifdef WS63_AUDIO_IOB_UPDATE_EMPTY
    if(!strcmp(mode,"observer")) {
        ws63_period_attempt attempt,canary;memset(&canary,0x63,sizeof(canary));attempt=canary;
        assert(ws63_native_iob_period_arm_observe(&old,&view,&request,3,period_check,&period_task,&retained,&attempt)==AUDIO_E_STALE &&
            !memcmp(&attempt,&canary,sizeof(attempt)) && !retained && !scheduler_publications);
        ++request.event;
        assert(ws63_native_iob_period_arm_observe(&period_token,&view,&request,3,period_check,&period_task,&retained,&attempt)==AUDIO_E_STALE &&
            attempt.observed && attempt.stage==6 && attempt.result==AUDIO_E_STALE && !attempt.scheduler.stage && !retained && !scheduler_publications);
        --request.event;
        uint16_t processed=rd16(scheduler_config[period_task]+54);wr16(scheduler_config[period_task]+54,(uint16_t)(processed+1u));
        assert(ws63_native_iob_period_arm_observe(&period_token,&view,&request,3,period_check,&period_task,&retained,&attempt)==AUDIO_E_STALE &&
            attempt.stage==9 && attempt.scheduler.publication_stage==7 && attempt.scheduler.stage==3 &&
            attempt.scheduler.mismatch==(1u<<10) && !attempt.retained && !retained && !scheduler_publications);
        wr16(scheduler_config[period_task]+54,processed);
        armed=ws63_native_iob_period_arm_observe(&period_token,&view,&request,3,period_check,&period_task,&retained,&attempt);
        assert(armed==AUDIO_OK && attempt.stage==10 && attempt.retained && attempt.scheduler.stage==14 &&
            attempt.scheduler.seen==7 && !attempt.scheduler.mismatch && attempt.completed_groups==1 && attempt.last_old_group==3);
    } else
#endif
    armed=ws63_native_iob_period_arm(&period_token,&view,&request,3,period_check,&period_task,&retained);
    if(!strcmp(mode,"noop") || !strcmp(mode,"wrong-event")) {
        assert(armed==(!strcmp(mode,"noop")?AUDIO_E_UNSUPPORTED:AUDIO_E_STALE) && !retained && !scheduler_publications);
        assert(ws63_native_iob_schedule_release(&period_token)==AUDIO_OK);stop(period_task);return;
    }
    assert(retained && scheduler_publications==1 && period_guards[0]==1);
    if(!strcmp(mode,"publish-error") || !strcmp(mode,"publish-corrupt")) {
        assert(armed==(!strcmp(mode,"publish-error")?AUDIO_E_RESOURCE:AUDIO_E_DATA));
        assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_OK && status.fault==armed && !status.verified);
        period_end(0);goto cleanup;
    }
    assert(armed==AUDIO_OK && rd32(environments[period_task]+100)==160);
    assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_OK && status.published && !status.configured && !status.verified);
    /* Duplicate publication cannot create another native owner. */
    retained=0;assert(ws63_native_iob_period_arm(&period_token,&view,&request,3,period_check,&period_task,&retained)==AUDIO_E_STATE && retained && scheduler_publications==1);
    period_end(0);
    for(uint16_t event=1;event<=3;event++) {
        tracking_apply(period_task,1000u+(uint32_t)event*160u,20,event,0);
        if(event<3 || strcmp(mode,"old-ref"))period_end(event);
    }
    /* Primary consumption/pending0 is deliberately earlier than target START.
     * It must neither publish the new CPU config nor release this lease. */
    period_consume(&request);
    assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_OK && !status.configured && !status.verified);
    assert(ws63_native_iob_schedule_release(&period_token)==AUDIO_E_BUSY);
    assert(rd32(environments[period_task]+100)==160);
    if(!strcmp(mode,"pending"))scheduler_config[period_task][70]=1;
    if(!strcmp(mode,"wrong-time"))++request.tick;
    if(!strcmp(mode,"native-error"))event_result=-7;
    if(!strcmp(mode,"native-list-hidden"))native_scheduler_damage=1;
    if(!strcmp(mode,"native-schedule-corrupt"))native_scheduler_damage=2;
    if(!strcmp(mode,"cancel")) {
        uint8_t info[12]={0};wr32(info,request.tick);wr16(info+8,4);wr16(info+10,20);in_irq=1;
        assert(evt_task_gle_iob_cancel_cbk(environments[period_task],info)==0);in_irq=0;
        assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_OK && status.fault==AUDIO_E_CANCELLED && !status.verified);
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
        assert(!status.cost.mask); /* No target START occurred. */
#endif
        goto cleanup;
    }
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
    period_clock_copies=0;period_clock_change=(unsigned)!strcmp(mode,"irq-clock-change");
    if(!strcmp(mode,"irq-clock-empty"))source_clock_result=AUDIO_E_BUSY;
#endif
    unsigned before=event_starts,reads_before=scheduler_reads;
    int good=!strcmp(mode,"normal") || !strcmp(mode,"repeat") || !strcmp(mode,"phase") || !strcmp(mode,"observer") || !strncmp(mode,"push-",5) || !strncmp(mode,"irq-clock-",10);
    int native_invoked=good || !strcmp(mode,"native-error") || native_scheduler_damage;
    tracking_apply(period_task,request.tick,20,4,good?0:!strcmp(mode,"native-error")?-7:-1);
    assert(event_starts==before+(unsigned)(native_invoked!=0));
    if(good || native_scheduler_damage) {
        assert(native_scheduler_reads>reads_before && scheduler_reads>native_scheduler_reads);
        printf("PERIOD_VIEW_READS before_native=%u after_native=%u\n",
            native_scheduler_reads-reads_before,scheduler_reads-native_scheduler_reads);
    }
    assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_OK);
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
    if(good) {
        alignas(4) uint8_t n[32];memcpy(n,scheduler_nodes[period_task],32);
        uint8_t *q=g_es_env+80;memset(q,0,20);q[12]=4;q[13]=3;wr32(q+16,3000);
        wr32(n+16,request.tick&0x7ffffffu);wr32(n+20,1000);wr16(n+28,request.fine);
        push_node=n;push_queue=q;push_calls=push_damage=0;push_incoming_irq=irq;in_irq=1;
        unsigned before_push_clock=tcxo_reads;
        if(!strcmp(mode,"push-index"))push_damage=1;
        if(!strcmp(mode,"push-clockback"))push_damage=2;
        if(!strcmp(mode,"push-capacity"))q[12]=0;
        if(!strcmp(mode,"push-nontarget")) {
            wr16(n+24,5);ws63_native_eeq_push(n,q,0);
            assert(tcxo_reads==before_push_clock);
            assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_E_CONTEXT);
            wr16(n+24,4);
        }
        ws63_native_eeq_push(n,q,0);
        if(!strcmp(mode,"push-duplicate"))ws63_native_eeq_push(n,q,0);
        in_irq=0;
        assert(tcxo_reads==before_push_clock+1u);
        assert(push_calls==1u+(unsigned)(!strcmp(mode,"push-nontarget") || !strcmp(mode,"push-duplicate")));
        assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_OK);
        assert(status.cost.push_seen && status.cost.push_done);
#ifdef WS63_AUDIO_NATIVE_PERIOD_IRQ_CLOCK
        assert(period_clock_copies==2 && status.cost.irq_seen==3);
        assert(status.cost.irq_result[0]==source_clock_result && status.cost.irq_result[1]==source_clock_result);
        if(source_clock_result)assert(!status.cost.irq_clock[0].sequence && !status.cost.irq_clock[1].sequence);
        else assert(status.cost.irq_clock[0].sequence==3 && status.cost.irq_clock[1].sequence==3+period_clock_change);
        assert(status.verified && !status.fault); /* diagnostic failure never changes native result */
#endif
        unsigned invalid=(unsigned)(!strcmp(mode,"push-index") || !strcmp(mode,"push-clockback") ||
            !strcmp(mode,"push-capacity") || !strcmp(mode,"push-duplicate"));
        assert(status.cost.push_invalid==invalid && status.verified && !status.fault);
        assert(status.cost.push_overflow==(unsigned)!strcmp(mode,"push-duplicate"));
        if(!invalid)assert(status.cost.entry[1]==g_em_comm_sed_offset+196u*rd16(environments[period_task]+4));
        if(push_damage==2)++local_us;
        push_damage=0;
    }
#endif
#ifdef WS63_AUDIO_NATIVE_PERIOD_COST
    if(native_invoked) {
        assert(status.cost.mask==31 && !status.cost.invalid && status.cost.in_interrupt==1);
        for(unsigned n=0;n<5;n++)assert(status.cost.stamp[n] && (!n || status.cost.stamp[n]>=status.cost.stamp[n-1]));
        assert(status.cost.stamp[0]<=status.programmed_us && status.programmed_us<=status.cost.stamp[1]);
        assert(status.cost.native_result==(!strcmp(mode,"native-error")?-7:0));
        assert(status.cost.wrapper_result==(!strcmp(mode,"native-error")?-7:native_scheduler_damage?-1:0));
    } else {
        assert(status.cost.mask==1 && !status.cost.invalid); /* failure did not invent later edges */
    }
#endif
    if(!good) {
        assert(status.fault && !status.verified);
        if(!strcmp(mode,"guard-busy") || !strcmp(mode,"list-hidden")) {
            assert(status.fault==(!strcmp(mode,"guard-busy")?AUDIO_E_BUSY:AUDIO_E_STATE) && !status.configured);
            assert(status.checkpoint==(!strcmp(mode,"guard-busy")?WS63_PERIOD_GUARD:WS63_PERIOD_SCHEDULE_READ));
            scheduler_hidden=0; /* only modeled visibility, not native destruction */
        }
        assert(status.configured==(unsigned)(!strcmp(mode,"native-error") || native_scheduler_damage));
        if(native_scheduler_damage) {
            assert(status.checkpoint==WS63_PERIOD_NATIVE_FIELDS);
            assert(status.fault==(native_scheduler_damage==1?AUDIO_E_STATE:AUDIO_E_DATA));
            scheduler_hidden=0;native_scheduler_damage=0;period_end(4);
        }
        if(!strcmp(mode,"old-ref"))period_end(3);
        if(!strcmp(mode,"native-error")) {event_result=0;period_end(4);}
        goto cleanup;
    }
    assert(status.checkpoint==WS63_PERIOD_VERIFIED);
    assert(status.configured && status.verified && !status.fault && status.old_period==160 && status.new_period==request.period);
    assert(status.event==4 && status.local_tick==request.tick && status.fine==20 && status.packet_before==4 && status.packet_after==4);
    assert(rd32(environments[period_task]+100)==request.period && native_base(environments[period_task])==5);
    assert(period_guards[1]==1);
    in_irq=1;assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_E_CONTEXT);in_irq=0;
    task_id=16;assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_E_CONTEXT);task_id=15;
    assert(ws63_native_iob_schedule_release(&period_token)==AUDIO_OK); /* new EEQ may remain */
    assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_OK && status.verified);
    assert(ws63_native_iob_schedule_acquire_gate(environments[period_task])==AUDIO_OK);period_end(4);
    if(!strcmp(mode,"phase")) {
        ws63_iob_update_identity identity,canary;memset(&canary,0x63,sizeof(canary));identity=canary;
        volatile uint16_t *s=(volatile uint16_t *)(ws63_test_em+g_em_comm_sed_offset+196u*period_task);
        s[35]=0x1234;s[36]=0x5678;s[37]=0x93;
        assert(ws63_native_iob_update_identity_read(period_task,9,period_token.installation,&identity)==AUDIO_OK &&
            identity.position.next_group==5 && identity.position.tx_counter==5 && identity.group_ticks==160 && identity.rx_base==UINT64_C(0x1356781234));
        identity=canary;
        assert(ws63_native_iob_update_identity_read(period_task,10,period_token.installation,&identity)==AUDIO_E_STALE && !memcmp(&identity,&canary,sizeof(identity)));
        tracking_apply(period_task,1801,20,5,0);
        assert(ws63_native_iob_update_identity_read(period_task,9,period_token.installation,&identity)==AUDIO_E_BUSY && !memcmp(&identity,&canary,sizeof(identity)));
        period_end(5);stop(period_task);return;
    }
    tracking_apply(period_task,1960,20,5,0);period_end(5);
    if(!strcmp(mode,"repeat")) {
        wr16(scheduler_nodes[period_task]+24,6);wr32(scheduler_nodes[period_task]+12,2280);
        assert(ws63_native_iob_schedule_reserve(period_task,9,period_token.installation,1500000,&period_token,&view)==AUDIO_OK && period_token.sequence==2);
        request=(ws63_native_schedule_request){.period=160,.tick=2600,.event=7,.fine=20,.deadline_us=1500000};retained=0;
        assert(ws63_native_iob_period_arm(&period_token,&view,&request,6,period_check,&period_task,&retained)==AUDIO_OK && retained);
        tracking_apply(period_task,2280,20,6,0);period_end(6);period_consume(&request);
        tracking_apply(period_task,2600,20,7,0);
        assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_OK && status.verified && status.packet_before==7 && status.packet_after==7);
        assert(rd32(environments[period_task]+100)==160 && native_base(environments[period_task])==8);
        assert(ws63_native_iob_schedule_release(&period_token)==AUDIO_OK);period_end(7);
        tracking_apply(period_task,2760,20,8,0);period_end(8);
    }
    stop(period_task);return;
cleanup:
    if(!active[period_task]) { /* guard destroyed it; absence alone is not END */
        lm[period_task]=0;assert(ws63_native_iob_schedule_release(&period_token)==AUDIO_E_BUSY);return;
    }
    /* Failure is NOT a live release. Require actual native END/destroy and
     * both environments absent; no forced counter/pending/ownership clear. */
    evt_task_gle_iob_end_process(environments[period_task]);assert(evt_task_gle_iob_destory(period_task)==0);lm[period_task]=0;
    assert(ws63_native_iob_schedule_release(&period_token)==AUDIO_OK);
    assert(ws63_native_iob_period_read(&period_token,&status)==AUDIO_OK && status.fault && !status.verified);
}
#endif
#endif
#ifdef WS63_AUDIO_EVENT_FENCE_TEST
static ws63_native_iob_build event_reference_setup(void)
{
    reset();requested.map_valid=requested.follow_parent=1;requested.role=0;
    memset(requested.sed_map,0xff,10);requested.sed_map[9]=15;
    ws63_native_iob_build b;assert(ws63_native_iob_start_configured(input,&requested,&b)==AUDIO_OK);
    wr16(environments[b.handle],b.handle);eeq_model=1;map_result=AUDIO_OK;
    selected=(ws63_event_map){.revision=1,.instant=800,.reference_sequence=12,.reference_age_us=100,.remote_begin={999,20}};
    memcpy(selected.sed_map,requested.sed_map,10);return b;
}
static void event_reference_program(uint16_t handle,uint64_t ordinal,int cancel)
{
    uint8_t info[12]={0};wr32(info,(uint32_t)(1000+ordinal*160)&AUDIO_RADIO_MASK);
    wr16(info+8,(uint16_t)ordinal);wr16(info+10,20);
    expected_begin=(rd32(info)-1u)&AUDIO_RADIO_MASK;expected_fine=20;in_irq=1;
    int r=cancel?evt_task_gle_iob_cancel_cbk(environments[handle],info):evt_task_gle_iob_start_cbk(environments[handle],info);
    assert(!r);in_irq=0;
}
static int event_reference_end(uint16_t handle,uint16_t event,unsigned kind)
{
    uint8_t info[12]={0};wr16(info+8,event);in_irq=1;
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    wr32(info,1000u+(uint32_t)event*160u);wr16(info+10,20);
    wr32(ws63_test_isr_queue+8,0x8e000123u);wr32(ws63_test_isr_queue+12,0xface0010u+event);
#endif
    int r=kind==WS63_EVENT_NORMAL?evt_task_gle_iob_evt_cbk(environments[handle],info):
        kind==WS63_EVENT_LATE?evt_task_gle_iob_late_cbk(environments[handle],info):evt_task_gle_iob_sket_cbk(environments[handle],info);
    in_irq=0;return r;
}
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
static void event_source_rejections(void)
{
    for(unsigned bad=0;bad<7;bad++) {
        ws63_native_iob_build b=event_reference_setup();uint16_t h=b.handle;
        source_caller=0x139330u;source_clock_result=AUDIO_OK;
        g_gle_isr_queue_head=ws63_test_isr_queue;g_gle_isr_queue_idx=1;g_gle_isr_queue_max_deep=2;
        event_reference_program(h,0,0);
        wr32(ws63_test_isr_queue+8,bad==4?0x0e000123u:0x8e000123u);
        wr32(ws63_test_isr_queue+12,0xabc123u);
        if(bad==0)source_caller=0x139332u;
        if(bad==1)g_gle_isr_queue_head=NULL;
        if(bad==2)g_gle_isr_queue_idx=2;
        if(bad==3)g_gle_isr_queue_max_deep=0;
        if(bad==5)g_gle_isr_queue_head=ws63_test_isr_queue+1;
        if(bad==6)source_clock_result=AUDIO_E_BUSY;
        uint8_t info[12]={0};wr32(info,1000);wr16(info+10,20);in_irq=1;
        assert(!evt_task_gle_iob_late_cbk(environments[h],info));in_irq=0;
        ws63_iob_event_source s,saved;
        assert(ws63_native_iob_event_source_read(h,9,b.map_installation,&s)==AUDIO_OK && s.valid && s.joined);
        if(bad<6)assert(s.queue_result!=AUDIO_OK);else assert(s.queue_result==AUDIO_OK && s.clock_result==AUDIO_E_BUSY);
        saved=s;stop(h);
        assert(ws63_native_iob_event_source_read(h,9,b.map_installation,&s)==AUDIO_OK && !memcmp(&s,&saved,sizeof(s)));
    }
    source_caller=0x139330u;source_clock_result=AUDIO_OK;g_gle_isr_queue_head=ws63_test_isr_queue;
    g_gle_isr_queue_idx=1;g_gle_isr_queue_max_deep=2;
}
#endif
#ifdef WS63_AUDIO_NATIVE_CANCEL_SOURCE
extern void ws63_native_cancel_enqueue(void *);
static unsigned cancel_source_calls,cancel_source_incoming_irq;
static void *cancel_source_argument;
void es_move_to_cancel_list(void *node)
{
    assert(node==cancel_source_argument && irq==cancel_source_incoming_irq);
    ++cancel_source_calls;((uint8_t *)node)[0]=0x5a;
}
static void cancel_source_model(void)
{
    ws63_native_iob_build b=event_reference_setup();uint16_t h=b.handle;uint32_t install=b.map_installation;
    ws63_iob_cancel_source_trace t={0};
    assert(ws63_native_iob_cancel_source_read(h,9,install,&t)==AUDIO_OK && !t.seen && !t.used);
    alignas(4) uint8_t node[32]={0};cancel_source_argument=node;cancel_source_calls=0;cancel_source_incoming_irq=0;
    /* Unowned and hostile task addresses are compared, never dereferenced. */
    wr32(node+4,0xfffffffcu);ws63_native_cancel_enqueue(node);
    assert(node[0]==0x5a && cancel_source_calls==1);
    assert(ws63_native_iob_cancel_source_read(h,9,install,&t)==AUDIO_OK && !t.seen);
    for(unsigned i=0;i<6;i++) {
        memset(node,0,sizeof(node));wr32(node+4,(uint32_t)(uintptr_t)environments[h]);
        wr32(node+12,0x3ffffff0u+16u*i);wr32(node+16,0x07fffff0u+16u*i);
        wr16(node+24,(uint16_t)(65534u+i));wr16(node+26,124);
        node[28]=0x83;node[29]=2;node[30]=(uint8_t)(7u+i);node[31]=5;
        cancel_source_incoming_irq=i&1u;irq=cancel_source_incoming_irq;
        ws63_native_cancel_enqueue(node);assert(irq==cancel_source_incoming_irq && node[0]==0x5a);
        irq=0;
    }
    assert(cancel_source_calls==7 && ws63_native_iob_cancel_source_read(h,9,install,&t)==AUDIO_OK);
    assert(t.seen==6 && t.used==4 && t.omitted==2 && !t.saturated);
    for(unsigned i=0;i<4;i++) {
        const ws63_iob_cancel_source_record *p=&t.records[i];
        assert(p->caller_pc && p->word12==0x3ffffff0u+16u*i && p->word16==0x07fffff0u+16u*i &&
            p->event==(uint16_t)(65534u+i) && p->fine==124 && p->byte28==0x83 &&
            p->byte29==2 && p->byte30==7u+i && p->byte31==5);
    }
    ws63_iob_cancel_source_trace old=t;
    task_id=16;assert(ws63_native_iob_cancel_source_read(h,9,install,&t)==AUDIO_E_CONTEXT && !memcmp(&t,&old,sizeof(t)));task_id=15;
    in_irq=1;assert(ws63_native_iob_cancel_source_read(h,9,install,&t)==AUDIO_E_CONTEXT && !memcmp(&t,&old,sizeof(t)));in_irq=0;
    assert(ws63_native_iob_cancel_source_read(h,10,install,&t)==AUDIO_E_STALE && !memcmp(&t,&old,sizeof(t)));
    assert(ws63_native_iob_cancel_source_read(h,9,install+1,&t)==AUDIO_E_STALE && !memcmp(&t,&old,sizeof(t)));
    stop(h);
    assert(ws63_native_iob_cancel_source_read(h,9,install,&t)==AUDIO_OK && !memcmp(&t,&old,sizeof(t)));
    next_id=h;ws63_native_iob_build next;assert(ws63_native_iob_start_configured(input,&requested,&next)==AUDIO_OK);
    assert(ws63_native_iob_cancel_source_read(h,9,next.map_installation,&t)==AUDIO_OK && !t.seen && !t.used);
    assert(ws63_native_iob_cancel_source_read(h,9,install,&t)==AUDIO_E_STALE);
    stop(h);
}
#endif
static void event_reference_model(void)
{
    ws63_native_iob_build b=event_reference_setup();uint16_t h=b.handle;uint32_t install=b.map_installation;
    ws63_native_event_fence f;ws63_iob_event_anomaly anomaly,first;
    assert(ws63_native_iob_event_anomaly_read(h,9,install,&anomaly)==AUDIO_OK && !anomaly.valid && !anomaly.seen);
    assert(ws63_native_iob_events_retired(h,9,install,0)==AUDIO_E_BUSY);
    event_reference_program(h,0,0);assert(ws63_native_iob_events_retired(h,9,install,0)==AUDIO_E_BUSY);
    event_reference_program(h,1,0);assert(!event_reference_end(h,1,WS63_EVENT_LATE));
    assert(ws63_native_iob_event_anomaly_read(h,9,install,&anomaly)==AUDIO_OK && anomaly.seen==1 &&
        anomaly.valid && anomaly.completed && anomaly.group_valid && anomaly.group==1 && anomaly.event==1 &&
        anomaly.kind==WS63_EVENT_LATE && anomaly.generation==9 && anomaly.installation==install &&
        anomaly.next_group==2 && anomaly.settled_before==0 && anomaly.pending_before==3 &&
        anomaly.active_before==2 && anomaly.active_after==1 && !anomaly.native_result);
    first=anomaly;
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    ws63_iob_event_source source,saved_source;
    assert(ws63_native_iob_event_source_read(h,9,install,&source)==AUDIO_OK && source.valid && source.joined &&
        source.event==1 && source.generation==9 && source.installation==install && source.info0==1160 &&
        source.fine==20 && source.word0==0x8e000123u && source.word1==0xface0011u &&
        source.queue_result==AUDIO_OK && source.clock_result==AUDIO_OK && source.clock.sequence==3);
    saved_source=source;
#endif
    assert(ws63_native_iob_events_retired(h,9,install,1)==AUDIO_E_BUSY);
    assert(!event_reference_end(h,0,WS63_EVENT_NORMAL));
    assert(ws63_native_iob_events_retired(h,9,install,1)==AUDIO_OK);
    event_reference_program(h,2,1);event_reference_program(h,3,0);
    ws63_iob_cancel_trace cancelled;
    assert(ws63_native_iob_cancel_read(h,9,install,&cancelled)==AUDIO_OK && cancelled.seen==1 &&
        cancelled.used==1 && !cancelled.omitted && !cancelled.saturated);
    const ws63_iob_cancel_record *cr=&cancelled.records[0];
    assert(cr->event.valid && cr->event.completed && cr->event.kind==3 && cr->event.group_valid &&
        cr->event.group==2 && cr->event.event==2 && cr->event.next_group==2 &&
        cr->event.settled_before==2 && !cr->event.pending_before && !cr->event.active_before &&
        !cr->event.active_after && !cr->event.native_result && !cr->adapter_result &&
        cr->info_word0==1320 && !cr->env80 && cr->event.generation==9 && cr->event.installation==install);
    assert(ws63_native_iob_events_retired(h,9,install,2)==AUDIO_OK);
    assert(ws63_native_iob_events_retired(h,9,install,3)==AUDIO_E_BUSY);
    assert(!event_reference_end(h,3,WS63_EVENT_SKIPPED));
    assert(ws63_native_iob_events_retired(h,9,install,3)==AUDIO_OK && eeq_calls==3);
    assert(ws63_native_iob_events_read(h,9,install,&f)==AUDIO_OK && f.next_group==4 && f.settled_before==4 &&
        f.normal==1 && f.late==1 && f.skipped==1 && f.cancelled==1 && !f.fault);
    assert(ws63_native_iob_event_anomaly_read(h,9,install,&anomaly)==AUDIO_OK && anomaly.seen==2);
    anomaly.seen=1;assert(!memcmp(&anomaly,&first,sizeof(first))); /* SKET never replaces first LATE */
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    assert(ws63_native_iob_event_source_read(h,9,install,&source)==AUDIO_OK && !memcmp(&source,&saved_source,sizeof(source)));
    task_id=16;assert(ws63_native_iob_event_source_read(h,9,install,&source)==AUDIO_E_CONTEXT);task_id=15;
    in_irq=1;assert(ws63_native_iob_event_source_read(h,9,install,&source)==AUDIO_E_CONTEXT);in_irq=0;
    assert(ws63_native_iob_event_source_read(h,10,install,&source)==AUDIO_E_STALE);
    assert(ws63_native_iob_event_source_read(h,9,install+1,&source)==AUDIO_E_STALE && !memcmp(&source,&saved_source,sizeof(source)));
#endif
    memset(&first,0xa5,sizeof(first));anomaly=first;
    task_id=16;assert(ws63_native_iob_event_anomaly_read(h,9,install,&anomaly)==AUDIO_E_CONTEXT && !memcmp(&anomaly,&first,sizeof(first)));
    task_id=15;in_irq=1;assert(ws63_native_iob_event_anomaly_read(h,9,install,&anomaly)==AUDIO_E_CONTEXT && !memcmp(&anomaly,&first,sizeof(first)));in_irq=0;
    assert(ws63_native_iob_event_anomaly_read(h,10,install,&anomaly)==AUDIO_E_STALE && !memcmp(&anomaly,&first,sizeof(first)));
    assert(ws63_native_iob_event_anomaly_read(h,9,install+1,&anomaly)==AUDIO_E_STALE && !memcmp(&anomaly,&first,sizeof(first)));
    task_id=16;assert(ws63_native_iob_events_retired(h,9,install,3)==AUDIO_E_CONTEXT);task_id=15;
    in_irq=1;assert(ws63_native_iob_events_read(h,9,install,&f)==AUDIO_E_CONTEXT);in_irq=0;
    assert(ws63_native_iob_events_retired(h,10,install,3)==AUDIO_E_STALE);
    assert(ws63_native_iob_events_retired(h,9,install+1,3)==AUDIO_E_STALE);
    assert(!event_reference_end(h,3,WS63_EVENT_NORMAL)); /* Native still forwarded. */
    assert(ws63_native_iob_events_retired(h,9,install,3)==AUDIO_E_STALE);stop(h);
    assert(ws63_native_iob_events_retired(h,9,install,3)==AUDIO_E_STATE);
    assert(ws63_native_iob_events_read(h,9,install,&f)==AUDIO_OK && f.fault==AUDIO_E_STALE);

    b=event_reference_setup();h=b.handle;install=b.map_installation;
    for(uint64_t i=0;i<70000;i++) {
        event_reference_program(h,i,0);assert(!event_reference_end(h,(uint16_t)i,WS63_EVENT_NORMAL));
        assert(ws63_native_iob_events_retired(h,9,install,i)==AUDIO_OK);
    }
    assert(ws63_native_iob_events_read(h,9,install,&f)==AUDIO_OK && f.settled_before==70000 && !f.fault);
    uint8_t info[12]={0};ws63_iob_event_token old=ws63_native_iob_event_enter(environments[h],info,WS63_EVENT_NORMAL);
    stop(h);next_id=h;ws63_native_iob_build next;assert(ws63_native_iob_start_configured(input,&requested,&next)==AUDIO_OK);
    ws63_native_iob_event_leave(&old,0);
    assert(ws63_native_iob_events_read(h,9,next.map_installation,&f)==AUDIO_OK && !f.next_group && !f.fault);
    assert(ws63_native_iob_event_anomaly_read(h,9,next.map_installation,&anomaly)==AUDIO_OK && !anomaly.valid && !anomaly.seen);
    assert(ws63_native_iob_cancel_read(h,9,next.map_installation,&cancelled)==AUDIO_OK && !cancelled.seen && !cancelled.used);
    stop(h);
    b=event_reference_setup();h=b.handle;install=b.map_installation;
    for(uint64_t i=0;i<65538;i++) {
        event_reference_program(h,i,0);assert(!event_reference_end(h,(uint16_t)i,i==65537?WS63_EVENT_LATE:WS63_EVENT_NORMAL));
    }
    assert(ws63_native_iob_event_anomaly_read(h,9,install,&anomaly)==AUDIO_OK &&
        anomaly.group_valid && anomaly.group==65537 && anomaly.event==1 && anomaly.seen==1);
    event_reference_program(h,65538,1);
    assert(ws63_native_iob_cancel_read(h,9,install,&cancelled)==AUDIO_OK && cancelled.seen==1 &&
        cancelled.records[0].event.group_valid && cancelled.records[0].event.group==65538 &&
        cancelled.records[0].event.event==2 && cancelled.records[0].event.next_group==65538);
    stop(h);
    b=event_reference_setup();h=b.handle;install=b.map_installation;
    for(uint64_t n=0;n<4;n++)event_reference_program(h,n,1);
    assert(ws63_native_iob_cancel_read(h,9,install,&cancelled)==AUDIO_OK &&
        cancelled.seen==4 && cancelled.used==2 && cancelled.omitted==2 && !cancelled.saturated);
    assert(cancelled.records[0].event.group==0 && cancelled.records[1].event.group==1 &&
        cancelled.records[0].event.seen==1 && cancelled.records[1].event.seen==2);
    ws63_iob_cancel_trace unchanged=cancelled;
    task_id=16;assert(ws63_native_iob_cancel_read(h,9,install,&cancelled)==AUDIO_E_CONTEXT && !memcmp(&cancelled,&unchanged,sizeof(cancelled)));task_id=15;
    in_irq=1;assert(ws63_native_iob_cancel_read(h,9,install,&cancelled)==AUDIO_E_CONTEXT && !memcmp(&cancelled,&unchanged,sizeof(cancelled)));in_irq=0;
    assert(ws63_native_iob_cancel_read(h,10,install,&cancelled)==AUDIO_E_STALE && !memcmp(&cancelled,&unchanged,sizeof(cancelled)));
    assert(ws63_native_iob_cancel_read(h,9,install+1,&cancelled)==AUDIO_E_STALE && !memcmp(&cancelled,&unchanged,sizeof(cancelled)));
    stop(h);
    for(unsigned bad=0;bad<3;bad++) {
        b=event_reference_setup();h=b.handle;event_reference_program(h,0,0);
        if(bad==0)eeq_result=-7;
        else if(bad==1)eeq_bad_count=1;
        else eeq_bad_count=2;
        assert(event_reference_end(h,0,bad==0?WS63_EVENT_LATE:WS63_EVENT_NORMAL)==(bad==0?-7:0));
        assert(ws63_native_iob_event_anomaly_read(h,9,b.map_installation,&anomaly)==AUDIO_OK);
        if(bad==0)assert(anomaly.valid && anomaly.completed && anomaly.native_result==-7 && anomaly.group_valid && !anomaly.group);
        else assert(!anomaly.valid && !anomaly.seen);
        assert(ws63_native_iob_events_retired(h,9,b.map_installation,0)==AUDIO_E_DATA);
        stop(h);
    }
}
#endif
int main(int argc,char **argv)
{
    (void)argc;(void)argv;
#ifdef WS63_AUDIO_END_RECEIPT_TEST
    end_receipt_model();return 0;
#endif
#ifdef WS63_AUDIO_PERIOD_INSTALL_TEST
    period_model(argc>1?argv[1]:"normal");return 0;
#endif
#ifdef WS63_AUDIO_EVENT_FENCE_TEST
#ifdef WS63_AUDIO_NATIVE_EVENT_SOURCE
    event_source_rejections();
#endif
#ifdef WS63_AUDIO_NATIVE_CANCEL_SOURCE
    cancel_source_model();
#endif
    event_reference_model();
    return 0;
#endif
#ifdef WS63_AUDIO_SCHEDULER_LEASE_TEST
    schedule_lease_model();
    return 0;
#endif
    schedule_position();
#ifdef WS63_AUDIO_PCM_PSK4M
    psk_installation();
#endif
#ifdef WS63_AUDIO_VENDOR_GFSK2M
    gfsk2_installation_readback();
#else
    reset();requested.phy_profile=WS63_IOB_PHY_GFSK2M;
    ws63_native_iob_build unsupported;
    unsigned starts_before=starts;
    assert(ws63_native_iob_start_configured(input,&requested,&unsupported)==AUDIO_E_UNSUPPORTED && starts==starts_before);
#endif
#ifdef WS63_AUDIO_PARENT_AUTH
    secure_installation();
#endif
#ifdef WS63_AUDIO_PROFILE_INSTALL_TEST
    profile_installation();
#endif
    radio_supervision();
    radio_cancel_supervision();
    counter_carry();
    continuous_tracking();
    runtime_maps();map_trace_boundaries();first_event_fence();steady_event_map();post_map_fault();
    acquisition();
    ws63_native_iob_build out;
    reset();nested=1;uint8_t before[80];memcpy(before,input,80);
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_OK);
    assert(out.installed && out.scheduler_called && !out.retained && out.native_status==0);
    assert(!memcmp(input,before,80));assert(rd16(copied+9)==160);
    assert(copied[23]==0 && !(copied[24]&1) && !(copied[32]&15));
    assert(copied[38]==0x55 && copied[39]==0x55 && copied[40]==0x55);
    assert(out.generation==9 && sed(out.handle)[49]==0x1102);
    assert((sed(out.handle)[31]&0xe000)==0xa000 && (sed(out.handle)[45]&255)==0x55);
    /* Original inferred count=(160-10)/40=3; explicit2 wins everywhere. */
    assert(rd16(environments[out.handle]+346)==2);
    evt_task_gle_iob_update_sed(environments[out.handle]);assert(sed(out.handle)[3]==(uint16_t)out.syncword);
    evt_task_gle_iob_init_link_param(environments[out.handle]);assert(sed(out.handle)[49]==0x1102);
    unsigned called=scheduled;
    assert(evt_task_gle_iob_create_es_task(environments[out.handle],input)==-1 && scheduled==called);
    stop(out.handle);
    reset();requested.map_valid=1;memset(requested.sed_map,0xff,10);requested.sed_map[9]=0x0f;
    requested.guard=guard;requested.guard_user=&requested;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_OK && guard_calls==2);
    assert(!memcmp(copied+50,requested.sed_map,10));
    evt_task_gle_iob_update_sed(environments[out.handle]);assert(sed(out.handle)[14]==0xffff);
    stop(out.handle);guard_calls=0;guard_pre=AUDIO_E_STALE;called=scheduled;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_STALE);
    assert(out.admission==AUDIO_E_STALE && !out.retained && !out.scheduler_called && scheduled==called && guard_calls==1);
    guard_calls=0;guard_pre=AUDIO_E_TIMEOUT;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_TIMEOUT);
    assert(out.admission==AUDIO_E_TIMEOUT && out.native_status==31 && out.installed &&
        !out.retained && !out.crypto_consumed && !out.scheduler_called && !active[out.handle] &&
        scheduled==called && guard_calls==1);
    guard_calls=0;guard_pre=AUDIO_OK;guard_post=AUDIO_E_TIMEOUT;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_STATE);
    assert(out.admission==AUDIO_E_TIMEOUT && out.retained && out.scheduler_called && active[out.handle] && guard_calls==2);
    stop(out.handle);guard_calls=0;guard_post=AUDIO_OK;corrupt=4;called=scheduled;
    assert(ws63_native_iob_start_configured(input,&requested,&out)!=AUDIO_OK && scheduled==called && !guard_calls);
#ifdef WS63_AUDIO_QUERY_MEDIA
    rx_stamp_observation();
#endif
    rx_phase_observation();reset();late_error_observation();reset();start_failure_observation();reset();
    /* Reuse exactly the same handle/address after teardown with fresh config. */
    next_id=out.handle;requested.role=1;requested.generation++;requested.shared_crc24=0x123456;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_OK);
    assert(sed(out.handle)[5]==0x3456 && (sed(out.handle)[6]&255)==0x12);stop(out.handle);

    for (unsigned f=1;f<=4;f++) {
        reset();failure=f;called=scheduled;
        assert(ws63_native_iob_start_configured(input,&requested,&out)!=AUDIO_OK);
        assert(!out.retained && scheduled==called);
        failure=0;assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_OK);stop(out.handle);
    }
    for (corrupt=1;corrupt<=3;corrupt++) {
        called=scheduled;
        assert(ws63_native_iob_start_configured(input,&requested,&out)!=AUDIO_OK);
        assert(!out.retained && scheduled==called);
    }
    reset();expected_native_status=-1;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_RESOURCE);
    assert(out.scheduler_called && !out.retained);
    reset();failure=5;expected_native_status=-1;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_STATE && out.retained);
    uint16_t retained=out.handle;
    failure=0;expected_native_status=0;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_OK);
    uint16_t second=out.handle;called=starts;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_BUSY && called==starts);
    stop(retained);stop(second);
    /* Global deinit is a separate native free path, not a call to destory. */
    reset();assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_OK);
    unsigned old_destroys=destroys;evt_task_gle_iob_env_deinit();assert(destroys==old_destroys);
    memset(lm,0,sizeof(lm));next_id=1;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_OK);stop(out.handle);

    reset();called=starts;in_irq=1;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_CONTEXT);in_irq=0;
    requested.shared_pid=0xffffff;
    assert(ws63_native_iob_start_configured(input,&requested,&out)!=AUDIO_OK);
    requested.shared_pid=0x123456;requested.shared_crc24=0x1000000;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_ARGUMENT);
    requested.shared_crc24=0;requested.first_offset_ticks=512;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_ARGUMENT);
    requested.first_offset_ticks=20;requested.event_count=255;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_UNSUPPORTED);
    requested.event_count=2;requested.reservation_ticks=60;
    assert(ws63_native_iob_start_configured(input,&requested,&out)==AUDIO_E_UNSUPPORTED);
    assert(starts==called && out.handle==UINT16_MAX);
    reset();g_em_size=128;called=scheduled;
    assert(ws63_native_iob_start_configured(input,&requested,&out)!=AUDIO_OK && called==scheduled);
    reset();
    /* Unowned legacy entry points invoke exactly the originals once. */
    uint8_t *e=environments[1];memset(e,0,368);lm[1]=active[1]=1;
    wr16(e+40,1);wr16(e+56,1);wr32(e+100,80);wr16(e+74,20);wr16(e+76,40);
    unsigned old_init=init_calls,old_update=updates,old_link=links;
    evt_task_gle_iob_init_sed(e);
    assert(init_calls==old_init+1 && updates==old_update+1 && links==old_link+1);
    assert(sed(1)[3]==20 && sed(1)[4]==0x7800);
    called=scheduled;assert(evt_task_gle_iob_create_es_task(e,input)==0 && scheduled==called+1);
    stop(1);assert(!irq && !task_lock);
    puts("native config: pre-scheduler readback, count/syncword persistence, fail/unwind, retention, reuse and legacy fallback PASS (MODEL ONLY)");
    return 0;
}
