/* Isolated software composition, never a board entry. Actual scheduler C +
 * pinned original constructor/start/update + ROM parameter check/update.
 * ES insertion/list, clock, priority lookup, duration recompute and IRQ policy
 * are explicit fixtures, not a real Controller/event/resource barrier. */
#include "ws63_native_scheduler.h"
#include <stdint.h>
#include <stddef.h>
#include <string.h>

static _Alignas(4) uint8_t env[368],node[32],cfg[72],prepared[88];
_Alignas(4) uint8_t g_es_env[64];
uint8_t g_es_priority[18]={0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0x21,0x32,0x43};
volatile uint32_t ws63_schedule_status,ws63_schedule_line,ws63_schedule_kind;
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
    CHECK(list==g_es_env+32 && cmp==es_elt_cmp_task_id);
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
void es_dur_compute(void)
{
    CHECK(irq);++ws63_schedule_duration_calls;
    if(ws63_schedule_kind==6)cfg[8]^=1;
    if(ws63_schedule_kind==7)clock_us=5000;
}
static audio_result barrier(void *user,unsigned phase)
{
    CHECK(user==env && irq && phase<=1);++ws63_schedule_guard_calls;
    if(ws63_schedule_kind==3 && !phase)return AUDIO_E_STATE;
    if(ws63_schedule_kind==5 && phase)return AUDIO_E_STATE;
    if(ws63_schedule_kind==8 && phase)++ws63_schedule_request.duration8_us;
    return AUDIO_OK;
}
extern int evt_task_gle_iob_create_es_task(void *,const void *);
void ws63_schedule_run(unsigned kind,unsigned role)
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
    if(kind==2)ws63_schedule_captured.bytes[31]=6;
    uint8_t retained=0;
    audio_result result=ws63_native_schedule_geometry(env,&ws63_schedule_view,&ws63_schedule_captured,
        &ws63_schedule_request,barrier,env,&retained);
    ws63_schedule_retained=retained;memcpy(ws63_schedule_after,cfg,72);
    audio_result expected=kind==2?AUDIO_E_STALE:kind==3 || kind==5?AUDIO_E_STATE:
        kind==4?AUDIO_E_RESOURCE:kind==6 || kind==8?AUDIO_E_DATA:kind==7?AUDIO_E_TIMEOUT:AUDIO_OK;
    CHECK(result==expected && !irq);
    CHECK(retained==(kind==2 || kind==3?0:1));
    if(kind==2 || kind==3 || kind==4)CHECK(!memcmp(ws63_schedule_before,cfg,72));
    else CHECK(r32(cfg+4)==80 && r32(cfg+12)==6500 && r32(cfg+8)==(kind==6?6251u:6250u) && cfg[32]==0x43 && cfg[35]==0x43);
    CHECK(r32(node+12)==1000 && r16(node+24)==100 && r16(node+26)==20 && r16(cfg+54)==98 && !cfg[70]);
    ws63_schedule_status=1;ws63_schedule_done();
}
