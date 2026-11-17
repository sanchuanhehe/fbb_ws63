#include "ws63_native_scheduler.h"
#include "audio_radio_time.h"
#include <assert.h>
#include <stdalign.h>
#include <string.h>
#include <stdio.h>

/* Real publication helper, explicitly modeled native list/32-bit pointers,
 * clock and native future branch. Not Controller or hardware execution. */
alignas(4) uint8_t g_es_env[132];
static alignas(4) uint8_t env[368],other[368],node[32],config[72],node2[32],config2[72];
static unsigned irq,in_irq,published,guard_calls,guard_move,clock_calls;
static uint64_t now;
static unsigned queued_mask;
static int absent,native_error,native_corrupt,guard_error,clock_back;
static uint16_t r16(const uint8_t *p) { return (uint16_t)(p[0]|((uint16_t)p[1]<<8)); }
static uint32_t r32(const uint8_t *p) { return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static void w16(uint8_t *p,uint16_t v) { p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8); }
static void w32(uint8_t *p,uint32_t v) { w16(p,(uint16_t)v);w16(p+2,(uint16_t)(v>>16)); }
unsigned int osal_irq_lock(void) { unsigned k=irq;++irq;return k; }
void osal_irq_restore(unsigned int k) { assert(irq==k+1);irq=k; }
int osal_in_interrupt(void) { return (int)in_irq; }
uint64_t uapi_tcxo_get_us(void)
{ assert(irq);++clock_calls;return clock_back && clock_calls==2?now-1:now; }
void *ws63_test_scheduler_pointer(uint32_t p)
{ return p==1?env:p==2?config:p==3?other:p==4?config2:NULL; }
int es_elt_cmp_task_id(const void *a,const void *b)
{ const uint8_t *n=a;return r32(ws63_test_scheduler_pointer(r32(n+4)))==r32(b); }
void *list_locate(void *list,int (*compare)(const void *,const void *),const void *id)
{
    assert(irq && compare==es_elt_cmp_task_id);
    for(unsigned i=0;i<3;i++)if(list==g_es_env+44u+12u*i)return (queued_mask&(1u<<i)) && compare(node2,id)?node2:NULL;
    assert(list==g_es_env+32);return absent?NULL:compare(node,id)?node:NULL;
}
int evt_sched_update_acl_param_with_instant(const uint32_t *p)
{
    assert(irq && p[0]==r32(env) && !config[70]);++published;
    /* Independent transcription of the audited native future branch. */
    uint16_t event=(uint16_t)(p[3]>>16),distance=(uint16_t)(event-r16(node+24));
    assert(distance && distance<0x8000u);
    if(native_error)return native_error;
    config[70]=1;w16(config+56,event);w32(config+60,p[1]);w32(config+64,p[2]);w16(config+68,(uint16_t)p[3]);
    if(native_corrupt==1)config[70]=0;
    if(native_corrupt==2)config[64]^=1;
    if(native_corrupt==3)w32(config+4,p[1]);
    if(native_corrupt==4)w32(node+8,4);
    return 0;
}
static audio_result guard(void *user)
{
    assert(irq && user==env);++guard_calls;
    if(guard_move==1)w16(node+24,(uint16_t)(r16(node+24)+1u));
    if(guard_move==2)w32(node+4,3);
    if(guard_move==3)now=5000;
    if(guard_move==4)absent=1;
    return guard_error?AUDIO_E_STATE:AUDIO_OK;
}
static ws63_native_schedule_view setup(void)
{
    assert(!irq);memset(env,0,sizeof(env));memset(other,0,sizeof(other));memset(node,0,sizeof(node));
    memset(config,0,sizeof(config));memset(config2,0,sizeof(config2));memset(node2,0,sizeof(node2));
    w32(env,0x2e0001);w32(other,0x2e0001);env[6]=other[6]=0x83;
    w32(node+4,1);w32(node+8,2);w32(node+12,1000);w16(node+24,100);w16(node+26,20);
    w32(config+4,80);w32(config+8,5750);w32(config+12,5750);config[27]=2;w16(config+54,98);
    published=guard_calls=guard_move=clock_calls=in_irq=queued_mask=0;absent=native_error=native_corrupt=guard_error=clock_back=0;now=1000;
    ws63_native_schedule_view v;assert(ws63_native_schedule_read(env,&v)==AUDIO_OK);
    assert(v.event==100 && v.period==80 && v.tick==1000 && v.fine==20 && !v.pending && v.processed_event==98);
    return v;
}
static ws63_native_schedule_request request(void)
{ return (ws63_native_schedule_request){.period=160,.tick=1240,.event=103,.fine=21,.deadline_us=5000}; }
static ws63_native_schedule_template full_input;
static ws63_native_geometry_request full_request;
static unsigned full_calls,full_damage,full_guard_phase,full_guard_damage;
static uint64_t full_delay;
int evt_task_comm_task_update(const void *input)
{
    const uint8_t *p=input;assert(irq && !((uintptr_t)p&3u));++full_calls;
    for(unsigned i=0;i<36;i++)if(i<8 || i>=20)assert(p[i]==full_input.bytes[i]);
    assert(r32(p+8)==full_request.period && r32(p+12)==full_request.duration8_us &&
        r32(p+16)==full_request.duration12_us);
    w32(config+4,r32(p+8));w32(config+8,r32(p+12));
    if(full_damage!=1)w32(config+12,r32(p+16));
    w32(config+16,r32(p+20));config[24]=p[33];config[25]=p[34];
    config[32]=config[35]=0xab; /* native resets its own priority aging */
    if(full_damage==2)w16(node+26,21);
    if(full_damage==3)config[70]=1;
    if(full_damage==4)w32(node+8,4);
    now+=full_delay;
    return native_error;
}
static audio_result full_guard(void *user,unsigned phase)
{
    assert(user==env && irq && phase<=1);++guard_calls;
    if(phase!=full_guard_phase)return AUDIO_OK;
    if(full_guard_damage==1)w16(node+24,101);
    if(full_guard_damage==2)++full_request.duration8_us;
    if(full_guard_damage==3)++full_input.bytes[35];
    if(full_guard_damage==4)now=full_request.deadline_us;
    if(full_guard_damage==5)absent=1;
    if(full_guard_damage==6)queued_mask=4;
    if(full_guard_damage==7)env[7]=1;
    return guard_error?AUDIO_E_STATE:AUDIO_OK;
}
static ws63_native_schedule_view full_setup(void)
{
    ws63_native_schedule_view view=setup();memcpy(node2,node,sizeof(node2));
    memset(&full_input,0x63,sizeof(full_input));
    w32(full_input.bytes,view.task_id);w32(full_input.bytes+8,view.period);
    w32(full_input.bytes+12,view.duration8_us);w32(full_input.bytes+16,view.duration12_us);
    w32(full_input.bytes+20,0x12345678u);w16(full_input.bytes+24,0x1234);
    full_input.bytes[28]=0x83;full_input.bytes[29]=1;full_input.bytes[30]=2;full_input.bytes[31]=5;
    full_input.bytes[32]=0;full_input.bytes[33]=3;full_input.bytes[34]=0;
    w32(config+16,r32(full_input.bytes+20));w16(config+20,r16(full_input.bytes+24));
    config[22]=1;config[23]=2;config[24]=3;
    full_request=(ws63_native_geometry_request){160,6375,6250,5000};
    full_calls=full_damage=full_guard_phase=full_guard_damage=0;full_delay=0;
    return view;
}
static audio_result full_update(const ws63_native_schedule_view *v,uint8_t *retained)
{ return ws63_native_schedule_geometry(env,v,&full_input,&full_request,full_guard,env,retained); }
static void immediate_geometry_contract(void)
{
    ws63_native_schedule_view view=full_setup(),after;uint8_t retained=0;
    assert(full_update(&view,&retained)==AUDIO_OK && retained && full_calls==1 && guard_calls==2);
    assert(ws63_native_schedule_read(env,&after)==AUDIO_OK && after.period==160 &&
        after.duration8_us==6375 && after.duration12_us==6250 && after.tick==view.tick &&
        after.event==view.event && after.fine==view.fine && !after.pending &&
        config[32]==0xab && config[35]==0xab && r32(full_input.bytes+8)==80);
    assert(full_update(&after,&retained)==AUDIO_E_STATE && full_calls==1);
    for(unsigned bad=0;bad<13;bad++) {
        view=full_setup();retained=0;audio_result error=AUDIO_E_ARGUMENT;
        if(bad==0)full_request.period=0;
        if(bad==1)full_request.duration8_us=0;
        if(bad==2)full_request.duration12_us=6251;
        if(bad==3)full_request.duration8_us=20125;
        if(bad==4)full_request.deadline_us=now,error=AUDIO_E_TIMEOUT;
        if(bad==5)full_request.deadline_us=now+2000001u;
        if(bad==6)full_input.bytes[31]=6,error=AUDIO_E_STALE;
        if(bad==7)++view.event,error=AUDIO_E_STALE;
        if(bad==8) {
            config[70]=1;w16(config+56,103);w32(config+60,160);w32(config+64,1240);w16(config+68,20);
            error=AUDIO_E_STALE;
        }
        if(bad==9)absent=1,error=AUDIO_E_STATE;
        if(bad==10)in_irq=1,error=AUDIO_E_CONTEXT;
        if(bad==11)clock_back=1,error=AUDIO_E_DATA;
        if(bad==12)now=0,error=AUDIO_E_DATA;
        uint8_t saved[72];memcpy(saved,config,sizeof(saved));
        audio_result result=full_update(&view,&retained);
        if(result!=error)fprintf(stderr,"geometry invalid case%u: got%d expected%d\n",bad,result,error);
        assert(result==error && !retained && !full_calls &&
            !memcmp(saved,config,sizeof(saved)));
    }
    for(unsigned phase=0;phase<=1;phase++)for(unsigned bad=1;bad<=7;bad++) {
        view=full_setup();retained=0;full_guard_phase=phase;full_guard_damage=bad;
        audio_result result=full_update(&view,&retained);
        assert(result!=AUDIO_OK && retained==phase && full_calls==phase);
    }
    /* A native copy carries the SAME config pointer, not a detached budget.
     * Preexisting references reject before guards/native write. Removing only
     * a pending flag or observing a quiet EEQ cannot hide any queued copy. */
    for(unsigned source=0;source<4;source++) {
        view=full_setup();retained=0;memcpy(node2,node,sizeof(node2));
        if(source==3)env[7]=1;else queued_mask=1u<<source;
        uint8_t before[72];memcpy(before,config,sizeof(before));
        assert(full_update(&view,&retained)==AUDIO_E_BUSY && !retained && !full_calls && !guard_calls &&
            !memcmp(before,config,sizeof(before)) && r32(node2+8)==r32(node+8));
    }
    view=full_setup();retained=0;queued_mask=7;
    memcpy(node2,node,sizeof(node2));w32(node2+4,3);w32(node2+8,4);w32(other,0x2e0002);
    uint8_t unrelated[72];memcpy(unrelated,config2,sizeof(unrelated));
    assert(full_update(&view,&retained)==AUDIO_OK && retained && full_calls==1 && !memcmp(unrelated,config2,sizeof(unrelated)));
    view=full_setup();retained=0;guard_error=1;
    assert(full_update(&view,&retained)==AUDIO_E_STATE && !retained && !full_calls);
    for(unsigned bad=0;bad<=5;bad++) {
        view=full_setup();retained=0;full_damage=bad;
        if(!bad)native_error=1;
        if(bad==5)full_delay=4000;
        assert(full_update(&view,&retained)==(bad==0?AUDIO_E_RESOURCE:bad==4?AUDIO_E_UNSUPPORTED:bad==5?AUDIO_E_TIMEOUT:AUDIO_E_DATA) &&
            retained && full_calls==1); /* no rollback after possible mutation */
    }
    view=full_setup();retained=0;
    assert(ws63_native_schedule_geometry(env,&view,&full_input,&full_request,full_guard,env,full_input.bytes)==AUDIO_E_ARGUMENT);
    assert(ws63_native_schedule_geometry(env,&view,(const ws63_native_schedule_template *)(void *)config,
        &full_request,full_guard,env,&retained)==AUDIO_E_ARGUMENT && !retained && !full_calls);
    assert(ws63_native_schedule_geometry(env,&view,&full_input,&full_request,NULL,env,&retained)==AUDIO_E_ARGUMENT);
}
static audio_result publish(ws63_native_schedule_view *v,ws63_native_schedule_request *r,uint8_t *held)
{ return ws63_native_schedule_future(env,v,r,guard,env,held); }
static void success_and_early_consumption(void)
{
    ws63_native_schedule_view v=setup(),pending;ws63_native_schedule_request r=request();uint8_t held=0;
    assert(publish(&v,&r,&held)==AUDIO_OK && held && published==1 && guard_calls==1);
    assert(ws63_native_schedule_read(env,&pending)==AUDIO_OK && pending.pending && pending.period==80 && pending.event==100 && pending.pending_period==160 && pending.pending_event==103);
    held=0;assert(publish(&pending,&r,&held)==AUDIO_E_BUSY && !held && published==1);
    /* Native prepares the first new node BEFORE its real START/CANCEL.
     * pending clears, active period changes; this is NOT an applied event. */
    config[70]=0;w32(config+4,160);w32(node+12,1240);w16(node+24,103);w16(node+26,21);
    assert(ws63_native_schedule_read(env,&pending)==AUDIO_OK && !pending.pending && pending.period==160 && pending.event==103 && pending.processed_event==98);
    assert(publish(&v,&r,&held)==AUDIO_E_STALE && !held && published==1);
}
static void failures(void)
{
    for(unsigned i=0;i<10;i++) {
        ws63_native_schedule_view v=setup();ws63_native_schedule_request r=request();uint8_t held=0;audio_result expected=AUDIO_E_STALE;
        if(i==0){r.event=v.event;}
        if(i==1){r.event=(uint16_t)(v.event-1u);}
        if(i==2){r.event=(uint16_t)(v.event+0x8000u);}
        if(i==3){r.tick=v.tick;}
        if(i==4){r.tick=(v.tick+8001u)&AUDIO_RADIO_MASK;}
        if(i==5){r.fine=125;expected=AUDIO_E_ARGUMENT;}
        if(i==6){r.period=8001;expected=AUDIO_E_ARGUMENT;}
        if(i==7){r.deadline_us=now;expected=AUDIO_E_TIMEOUT;}
        if(i==8){r.deadline_us=now+2000001u;expected=AUDIO_E_ARGUMENT;}
        if(i==9){clock_back=1;expected=AUDIO_E_DATA;}
        assert(publish(&v,&r,&held)==expected && !held && !published && !config[70]);
    }
    for(unsigned i=1;i<=4;i++) {
        ws63_native_schedule_view v=setup();ws63_native_schedule_request r=request();uint8_t held=0;
        guard_move=i;assert(publish(&v,&r,&held)==(i==3?AUDIO_E_TIMEOUT:i==4?AUDIO_E_STATE:AUDIO_E_STALE) && !held && !published);
    }
    ws63_native_schedule_view v=setup();ws63_native_schedule_request r=request();uint8_t held=0;
    guard_error=1;assert(publish(&v,&r,&held)==AUDIO_E_STATE && !held && !published);
    v=setup();now=0;assert(publish(&v,&r,&held)==AUDIO_E_DATA && !held && !guard_calls && !published);
    for(unsigned i=0;i<=4;i++) {
        v=setup();native_error=i?0:2;native_corrupt=(int)i;
        assert(publish(&v,&r,&held)==(i?AUDIO_E_DATA:AUDIO_E_RESOURCE) && held && published==1);
    }
}
static void read_and_identity(void)
{
    ws63_native_schedule_view v=setup(),canary;memset(&canary,0x63,sizeof(canary));
    for(unsigned i=0;i<9;i++) {
        (void)setup();ws63_native_schedule_view out=canary;audio_result expected=AUDIO_E_DATA;
        if(i==0){absent=1;expected=AUDIO_E_STATE;}
        if(i==1){w32(node+4,3);expected=AUDIO_E_STALE;}
        if(i==2){w32(node+8,0);}
        if(i==3){config[26]=1;expected=AUDIO_E_UNSUPPORTED;}
        if(i==4){config[27]=0;expected=AUDIO_E_UNSUPPORTED;}
        if(i==5){config[25]=2;expected=AUDIO_E_UNSUPPORTED;}
        if(i==6){w16(node+26,125);}
        if(i==7){w32(config+4,0);}
        if(i==8){env[6]=0x82;expected=AUDIO_E_UNSUPPORTED;}
        assert(ws63_native_schedule_read(env,&out)==expected && !memcmp(&out,&canary,sizeof(out)));
    }
    v=setup();ws63_native_schedule_request r=request();uint8_t held=0;
    in_irq=1;assert(ws63_native_schedule_read(env,&v)==AUDIO_OK);
    assert(publish(&v,&r,&held)==AUDIO_E_CONTEXT && !published);in_irq=0;
    assert(ws63_native_schedule_read(env,(ws63_native_schedule_view *)env)==AUDIO_E_ARGUMENT);
    assert(ws63_native_schedule_read(env,(ws63_native_schedule_view *)config)==AUDIO_E_ARGUMENT);
    assert(publish(&v,&r,(uint8_t *)&v)==AUDIO_E_ARGUMENT);
    assert(publish(&v,&r,config)==AUDIO_E_ARGUMENT && !published);
    assert(!config[0]);
    assert(ws63_native_schedule_future(env,&v,&r,NULL,env,&held)==AUDIO_E_ARGUMENT);
}
static void wrap(void)
{
    for(unsigned bits=0;bits<2;bits++) {
        ws63_native_schedule_view v=setup();ws63_native_schedule_request r=request();uint8_t held=0;
        w16(node+24,65534);w32(node+12,AUDIO_RADIO_MASK-100u);
        if(bits)config[25]=1;
        assert(ws63_native_schedule_read(env,&v)==AUDIO_OK);
        r.event=1;r.tick=139;r.fine=0;
        assert(publish(&v,&r,&held)==AUDIO_OK && held && published==1);
    }
}
#ifdef WS63_AUDIO_IOB_UPDATE_EMPTY
static void observed_original_predicates(void)
{
    ws63_native_schedule_view v=setup();ws63_native_schedule_request r=request();uint8_t held=0;
    ws63_schedule_attempt trace={0},canary;
    w16(node+24,101);w32(node+12,1080);w16(config+54,99);
    assert(ws63_native_schedule_future_observe(env,&v,&r,guard,env,&held,&trace)==AUDIO_E_STALE);
    assert(trace.stage==3 && trace.result==AUDIO_E_STALE && trace.seen==1 &&
        trace.mismatch==((1u<<5)|(1u<<8)|(1u<<10)) && trace.expected.event==100 &&
        trace.current.event==101 && trace.expected.tick==1000 && trace.current.tick==1080 && !held && !published && !guard_calls);
    v=setup();guard_move=1;
    assert(ws63_native_schedule_future_observe(env,&v,&r,guard,env,&held,&trace)==AUDIO_E_STALE &&
        trace.stage==10 && trace.seen==3 && trace.mismatch==(1u<<8) && !held && !published && guard_calls==1);
    v=setup();native_error=1;
    assert(ws63_native_schedule_future_observe(env,&v,&r,guard,env,&held,&trace)==AUDIO_E_RESOURCE &&
        trace.stage==12 && trace.seen==3 && held && published==1);
    v=setup();held=0;
    assert(ws63_native_schedule_future_observe(env,&v,&r,guard,env,&held,&trace)==AUDIO_OK &&
        trace.stage==14 && trace.seen==7 && !trace.mismatch && held && trace.current.pending &&
        trace.current.pending_event==r.event && trace.current.pending_tick==r.tick);
    v=setup();held=0;memset(&canary,0x63,sizeof(canary));trace=canary;absent=1;
    assert(ws63_native_schedule_future_observe(env,&v,&r,guard,env,&held,&trace)==AUDIO_E_STATE &&
        !memcmp(&trace,&canary,sizeof(trace)) && !held && !published);
    v=setup();uint8_t saved[72];memcpy(saved,config,72);
    assert(ws63_native_schedule_future_observe(env,&v,&r,guard,env,&held,(ws63_schedule_attempt *)(void *)config)==AUDIO_E_ARGUMENT &&
        !memcmp(saved,config,72) && !published);
}
#endif
int main(void) {
    immediate_geometry_contract();
#ifdef WS63_AUDIO_IOB_UPDATE_EMPTY
    observed_original_predicates();
#endif
 success_and_early_consumption();failures();read_and_identity();wrap();return 0; }
