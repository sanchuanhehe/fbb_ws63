/* Isolated software composition, never a board entry. Actual scheduler C +
 * pinned original constructor/start/update + ROM parameter check/update.
 * ES insertion/list, clock, priority lookup and IRQ policy remain fixtures.
 * Explicit ROM-duration profile also executes unchanged shared ROM arithmetic;
 * original coex consumer also executes; adapters are deterministic cache fixtures,
 * not a real Controller/event/resource barrier. */
#include "ws63_native_scheduler.h"
#include <stdint.h>
#include <stddef.h>
#include <string.h>

static _Alignas(4) uint8_t env[368],node[32],cfg[72],prepared[88];
#ifdef WS63_SCHEDULE_ROM_DURATION
_Alignas(4) __attribute__((section(".native.es_env"))) uint8_t g_es_env[132];
__attribute__((section(".native.duration"))) uint8_t ws63_schedule_duration_state[12];
static _Alignas(4) uint8_t extra_env[3][368],extra_node[3][32],extra_cfg[3][72];
uint8_t ws63_schedule_extra_before[216],ws63_schedule_extra_after[216],ws63_schedule_duration_before[12];
extern void es_dur_compute(void);
volatile uint32_t ws63_schedule_scenario,ws63_schedule_coex_calls,ws63_schedule_coex[6];
uint32_t ws63_schedule_adapter_before[2],ws63_schedule_adapter_after[2];
volatile uint32_t ws63_schedule_adapter_words[2],ws63_schedule_adapter_sets;
extern int native_coex_if_btstate_set(unsigned,unsigned);
/* Capture RAW entry registers, then forward into actual pinned coex consumer.
 * The consumer takes state/count; raw_a2 is not a claimed third API argument.
 * Only coex_adapter_st_get/set below it remain deterministic cache fixtures. */
__attribute__((section(".fixed.coex"),noinline)) int coex_if_btstate_set(unsigned state,unsigned count,unsigned raw_a2)
{
    unsigned i=ws63_schedule_coex_calls++;
    if(i<2){ws63_schedule_coex[3*i]=state;ws63_schedule_coex[3*i+1]=count;ws63_schedule_coex[3*i+2]=raw_a2;}
    return native_coex_if_btstate_set(state,count);
}
#else
_Alignas(4) uint8_t g_es_env[132];
#endif
uint8_t g_es_priority[18]={0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0x21,0x32,0x43};
#ifdef WS63_SCHEDULE_REFERENCE_MATRIX
static _Alignas(4) uint8_t copy_node[32],other_node[32],other_env[368],other_cfg[72];
uint8_t ws63_schedule_copy_before[72],ws63_schedule_copy_after[72];
volatile uint32_t ws63_schedule_copy_count,ws63_schedule_copy_shared,ws63_schedule_active;
extern void *es_create_elt_and_cpy_without_hdr(void *);
static void reference_copy(unsigned head,unsigned other);
#endif
volatile uint32_t ws63_schedule_status,ws63_schedule_line,ws63_schedule_kind,ws63_schedule_result;
volatile uint32_t ws63_schedule_inserted,ws63_schedule_native_calls,ws63_schedule_duration_calls;
volatile uint32_t ws63_schedule_retained,ws63_schedule_guard_calls;
ws63_native_schedule_template ws63_schedule_captured;
uint8_t ws63_schedule_before[72],ws63_schedule_after[72];
ws63_native_schedule_view ws63_schedule_view;
ws63_native_geometry_request ws63_schedule_request;
static uint64_t clock_us;
static unsigned irq;
static uint32_t r32(const uint8_t *p){return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);}
static uint16_t r16(const uint8_t *p){return (uint16_t)(p[0]|((uint16_t)p[1]<<8));}
static void w32(uint8_t *p,uint32_t v){for(unsigned i=0;i<4;i++)p[i]=(uint8_t)(v>>(i*8u));}
static void w16(uint8_t *p,uint16_t v){p[0]=(uint8_t)v;p[1]=(uint8_t)(v>>8);}
__attribute__((noinline)) void ws63_schedule_done(void){for(;;)__asm__ volatile("nop");}
#define CHECK(x) do{if(!(x)){ws63_schedule_line=__LINE__;ws63_schedule_status=2;ws63_schedule_done();}}while(0)
#ifdef WS63_SCHEDULE_ROM_DURATION
unsigned coex_adapter_st_get(unsigned type,unsigned scope)
{ CHECK(type>=1 && type<=2 && !scope);return ws63_schedule_adapter_words[type-1]; }
int coex_adapter_st_set(unsigned type,unsigned value,unsigned scope)
{
    CHECK(type>=1 && type<=2 && !scope);ws63_schedule_adapter_words[type-1]=value;
    ++ws63_schedule_adapter_sets;return 0;
}
#endif
void *memset(void *d,int c,size_t n){uint8_t *p=d;while(n--)*p++=(uint8_t)c;return d;}
void *memcpy(void *d,const void *s,size_t n){uint8_t *p=d;const uint8_t *q=s;while(n--)*p++=*q++;return d;}
int memcmp(const void *a,const void *b,size_t n){const uint8_t *p=a,*q=b;while(n--){if(*p!=*q)return (int)*p-(int)*q;++p;++q;}return 0;}
unsigned osal_irq_lock(void){return irq++;}
void osal_irq_restore(unsigned k){CHECK(irq==k+1);irq=k;}
int osal_in_interrupt(void){return 0;}
uint64_t uapi_tcxo_get_us(void){return clock_us;}
void *ws63_test_scheduler_pointer(uint32_t p){return (void *)(uintptr_t)p;}
int es_elt_cmp_task_id(const void *n,const void *id){return r32((const uint8_t *)(uintptr_t)r32((const uint8_t *)n+4))==r32(id);}
extern int evt_sched_update_task(const void *);
void *list_locate(void *list,int (*cmp)(const void *,const void *),const void *id)
{
    CHECK(cmp==es_elt_cmp_task_id);
    if(list==g_es_env+44 || list==g_es_env+56 || list==g_es_env+68) {
#ifdef WS63_SCHEDULE_REFERENCE_MATRIX
        void *copy=(void *)(uintptr_t)r32(list);return copy && cmp(copy,id)?copy:NULL;
#else
        return NULL;
#endif
    }
    CHECK(list==g_es_env+32);
    /* Native-only list miss injection. C prechecks still use the valid owner. */
    uintptr_t caller=(uintptr_t)__builtin_return_address(0),begin=(uintptr_t)evt_sched_update_task;
    if(ws63_schedule_kind==4 && caller>=begin && caller<begin+160)return NULL;
    return cmp(node,id)?node:NULL;
}
/* ROM update contains fixed calls to these patch addresses. Linker pins the
 * fixtures there; no original instruction rewriting or trap suppression. */
__attribute__((section(".fixed.es_type"),noinline)) int es_get_es_type(unsigned type){(void)type;return 0;}
__attribute__((section(".fixed.priority"),noinline)) void *es_get_priority(unsigned index)
{CHECK(index==5);return g_es_priority+3u*index;}
__attribute__((section(".fixed.log2"),noinline)) void log_event_print2(void){ }
void log_event_print1(void){ }
void log_event_print4(void){ }
void evt_sched_delete_task(const void *p){(void)p;CHECK(0);}
int evt_sched_insert_task(void *e,const void *input)
{
    const uint8_t *p=input;CHECK(e==env);++ws63_schedule_inserted;
    memcpy(ws63_schedule_captured.bytes,p,36);
    /* Modeled ES insertion; field mapping audited independently against ROM
     * initializer. Constructor and comm-start above this fixture are original. */
    w32(node+4,(uint32_t)(uintptr_t)env);w32(node+8,(uint32_t)(uintptr_t)cfg);
    w32(node+12,r32(p+4));w16(node+24,100);w16(node+26,r16(p+26));
    w32(cfg+4,r32(p+8));w32(cfg+8,r32(p+12));w32(cfg+12,r32(p+16));w32(cfg+16,r32(p+20));
    w16(cfg+20,r16(p+24));cfg[22]=p[29];cfg[23]=p[30];cfg[24]=p[33];cfg[25]=p[34];
    cfg[26]=0;cfg[27]=2;cfg[29]=p[32];memcpy(cfg+30,g_es_priority+15,3);w16(cfg+54,98);
    return 0;
}
#ifndef WS63_SCHEDULE_ROM_DURATION
void es_dur_compute(void)
{
    CHECK(irq);++ws63_schedule_duration_calls;
    if(ws63_schedule_kind==6)cfg[8]^=1;
    if(ws63_schedule_kind==7)clock_us=5000;
}
#endif
#ifdef WS63_SCHEDULE_REFERENCE_MATRIX
void *dts_malloc(unsigned bytes)
{CHECK(bytes==32 && !ws63_schedule_copy_count);++ws63_schedule_copy_count;return copy_node;}
int memcpy_s(void *out,unsigned capacity,const void *in,unsigned bytes)
{CHECK(out==copy_node+4 && capacity==28 && bytes==28);memcpy(out,in,bytes);return 0;}
static void reference_copy(unsigned head,unsigned other)
{
    CHECK(head==44 || head==56 || head==68);
    if(other) {
        w32(other_env,other==1?0x2e0002u:0x2e0001u);other_env[6]=0x83;
        w32(other_node+4,(uint32_t)(uintptr_t)other_env);w32(other_node+8,(uint32_t)(uintptr_t)other_cfg);
        memset(other_cfg,0x63,sizeof(other_cfg));
    }
    void *copy=es_create_elt_and_cpy_without_hdr(other?other_node:node);CHECK(copy==copy_node);
    w32(g_es_env+head,(uint32_t)(uintptr_t)copy);
    ws63_schedule_copy_shared=(r32(copy_node+8)==(uint32_t)(uintptr_t)cfg);
    memcpy(ws63_schedule_copy_before,(void *)(uintptr_t)r32(copy_node+8),72);
}
#endif
static audio_result barrier(void *user,unsigned phase)
{
    CHECK(user==env && irq && phase<=1);++ws63_schedule_guard_calls;
    if(ws63_schedule_kind==3 && !phase)return AUDIO_E_STATE;
    if(ws63_schedule_kind==5 && phase)return AUDIO_E_STATE;
    if(ws63_schedule_kind==8 && phase)++ws63_schedule_request.duration8_us;
#ifdef WS63_SCHEDULE_REFERENCE_MATRIX
    unsigned ref=ws63_schedule_kind-9u;
    if(ref==5 && !phase)reference_copy(44,0);
    if(ref==6 && !phase)env[7]=1;
    if(ref==7 && phase)reference_copy(68,0);
    if(ref==8 && phase)env[7]=1;
#endif
    return AUDIO_OK;
}
extern int evt_task_gle_iob_create_es_task(void *,const void *);
#ifdef WS63_SCHEDULE_ROM_DURATION
static void extra_task(unsigned index,unsigned type,unsigned period,unsigned duration)
{
    uint8_t *n=extra_node[index],*c=extra_cfg[index],*e=extra_env[index];
    e[6]=(uint8_t)type;w32(n+4,(uint32_t)(uintptr_t)e);w32(n+8,(uint32_t)(uintptr_t)c);
    w32(c+4,period);w32(c+8,duration);w32(c+12,duration);
}
static void duration_setup(unsigned scenario)
{
    /* All are labeled model task inputs, not observed radio configurations.
     * Cases probe exact native period25 threshold, defaults, short-task minima,
     * aggregate maxima and two independent coex type counters. */
    CHECK(scenario<10);ws63_schedule_scenario=scenario;
    if(scenario==1)extra_task(0,0x82,80,2000);
    if(scenario==2)extra_task(0,0x47,16,2000);
    if(scenario==3)extra_task(0,0x48,80,3000);
    if(scenario==4){extra_task(0,0x47,16,2000);extra_task(1,0x48,80,3000);extra_task(2,0x82,80,2000);}
    if(scenario==5)extra_task(0,0x47,24,1);
    if(scenario==6)extra_task(0,0x47,25,2000);
    if(scenario==7)extra_task(0,0x47,4,2500);
    if(scenario==8){extra_task(0,0x47,24,2000);extra_task(1,0x47,16,6000);}
    uint8_t *last=node;
    for(unsigned i=0;i<3;i++)if(extra_env[i][6]){w32(last,(uint32_t)(uintptr_t)extra_node[i]);last=extra_node[i];}
    w32(g_es_env+32,(uint32_t)(uintptr_t)node);
    memcpy(ws63_schedule_extra_before,extra_cfg,sizeof(extra_cfg));
    /* Explicit setup: prime actual ROM from the old modeled task list before
     * testing the real C update. This is not a claim that native ES insertion
     * itself has been executed here. Coex adapters remain modeled caches. */
    ++irq;es_dur_compute();--irq;
    memcpy(ws63_schedule_duration_before,ws63_schedule_duration_state,12);
    memcpy(ws63_schedule_adapter_before,(const void *)ws63_schedule_adapter_words,sizeof(ws63_schedule_adapter_before));
    ws63_schedule_adapter_sets=0;
    ws63_schedule_coex_calls=0;memset((void *)ws63_schedule_coex,0,sizeof(ws63_schedule_coex));
}
#endif
void ws63_schedule_run(unsigned kind,unsigned role,unsigned scenario)
{
    ws63_schedule_kind=kind;clock_us=1000;
    w32(env,0x2e0001);env[6]=0x83;env[42]=(uint8_t)role;w16(env+56,1);
    w32(env+100,160);w32(env+104,100);w32(env+108,102);
    /* Explicit prepared native timing carrier; not application SDU/LM wire. */
    w32(prepared+80,1000);w16(prepared+84,20);
    CHECK(evt_task_gle_iob_create_es_task(env,prepared)==0 && ws63_schedule_inserted==1 && env[49]==1);
    const uint8_t *p=ws63_schedule_captured.bytes;
    CHECK(r32(p)==0x2e0001 && r32(p+4)==1000 && r32(p+8)==160 && r32(p+12)==12750 && r32(p+16)==12500);
    CHECK(!r32(p+20) && !r16(p+24) && r16(p+26)==20 && p[28]==0x83 && p[29]==role && p[30]==2 && p[31]==5);
    CHECK(!r32(p+32));
    CHECK(ws63_native_schedule_read(env,&ws63_schedule_view)==AUDIO_OK);
    memcpy(ws63_schedule_before,cfg,72);
    ws63_schedule_request=(ws63_native_geometry_request){80,6250,6500,5000};
#ifdef WS63_SCHEDULE_ROM_DURATION
    duration_setup(scenario);
    if(scenario==9)ws63_schedule_request=(ws63_native_geometry_request){16,1250,1875,5000};
#else
    (void)scenario;
#endif
    uint32_t target_period=ws63_schedule_request.period,target8=ws63_schedule_request.duration8_us,target12=ws63_schedule_request.duration12_us;
#ifdef WS63_SCHEDULE_REFERENCE_MATRIX
    CHECK(kind>=9 && kind<=19);unsigned ref=kind-9;
    if(ref==1)env[7]=1;
    if(ref>=2 && ref<=4)reference_copy(44u+12u*(ref-2u),0);
    if(ref==9 || ref==10)reference_copy(56,ref==9?1u:2u);
#endif
    if(kind==2)ws63_schedule_captured.bytes[31]=6;
    uint8_t retained=0;
    audio_result result=ws63_native_schedule_geometry(env,&ws63_schedule_view,&ws63_schedule_captured,
        &ws63_schedule_request,barrier,env,&retained);
    ws63_schedule_result=(uint32_t)result;ws63_schedule_retained=retained;memcpy(ws63_schedule_after,cfg,72);
#ifdef WS63_SCHEDULE_ROM_DURATION
    memcpy(ws63_schedule_extra_after,extra_cfg,sizeof(extra_cfg));
    memcpy(ws63_schedule_adapter_after,(const void *)ws63_schedule_adapter_words,sizeof(ws63_schedule_adapter_after));
    CHECK(!memcmp(ws63_schedule_extra_before,ws63_schedule_extra_after,sizeof(extra_cfg)));
#endif
    audio_result expected=kind==2?AUDIO_E_STALE:kind==3 || kind==5?AUDIO_E_STATE:
        kind==4?AUDIO_E_RESOURCE:kind==6 || kind==8?AUDIO_E_DATA:kind==7?AUDIO_E_TIMEOUT:AUDIO_OK;
    unsigned expected_retained=kind==2 || kind==3?0u:1u;
    unsigned unchanged=kind==2 || kind==3 || kind==4;
#ifdef WS63_SCHEDULE_REFERENCE_MATRIX
    unsigned pre=(ref>=1 && ref<=6) || ref==10;
    expected=pre?AUDIO_E_BUSY:ref==7 || ref==8?AUDIO_E_STATE:AUDIO_OK;
    expected_retained=!pre;unchanged=pre;ws63_schedule_active=env[7];
    if(ws63_schedule_copy_count)memcpy(ws63_schedule_copy_after,(void *)(uintptr_t)r32(copy_node+8),72);
#endif
    CHECK(result==expected && !irq);
    CHECK(retained==expected_retained);
    if(unchanged)CHECK(!memcmp(ws63_schedule_before,cfg,72));
    else CHECK(r32(cfg+4)==target_period && r32(cfg+12)==target12 && r32(cfg+8)==target8+(kind==6?1u:0u) && cfg[32]==0x43 && cfg[35]==0x43);
    CHECK(r32(node+12)==1000 && r16(node+24)==100 && r16(node+26)==20 && r16(cfg+54)==98 && !cfg[70]);
    ws63_schedule_status=1;ws63_schedule_done();
}
