/* libbgtp 017a773c...f6ddc7f only. See docs/ws63_audio/native-config-install.txt.
 * The six aliases are supplied by prepare_overlay.py, not GNU --wrap: native
 * same-object calls must resolve to these strong definitions before scheduling.
 */
#include "ws63_native_iob_config.h"
#include "audio_iob_syncword.h"
#include "soc_osal.h"
#include <string.h>

#ifdef WS63_AUDIO_NATIVE_TEST
extern uint8_t ws63_test_em[];
#define EM_BASE ((uintptr_t)ws63_test_em)
#else
#define EM_BASE ((uintptr_t)0x49010000u)
_Static_assert(sizeof(void *)==4, "WS63 ABI requires 32-bit pointers");
#endif
extern uint32_t g_em_size;
extern uint16_t g_em_comm_sed_offset;
extern uint8_t g_max_nb_active_link;
extern void *evt_task_comm_env_get(uint16_t id);
extern void *lm_comm_get_desc_env(uint16_t id);
extern uint8_t em_get_sed_type(uint16_t id);
extern int lm_gle_iob_start_master(uint16_t *id, void *parameters);
extern int lm_gle_iob_start_slave(uint16_t *id, void *parameters);
extern void native_evt_task_gle_iob_init_sed(void *env);
extern void native_evt_task_gle_iob_init_link_param(void *env);
extern void native_evt_task_gle_iob_update_sed(void *env);
extern int native_evt_task_gle_iob_create_es_task(void *env, const void *parameters);
extern int native_evt_task_gle_iob_destory(uint16_t id);
extern void native_evt_task_gle_iob_env_deinit(void);
extern void ws63_native_iob_retire(uint16_t);
extern void ws63_native_iob_retire_all(void);

typedef struct {
    ws63_native_iob_config config;
    uint8_t *env;
    uint32_t syncword;
    uint16_t handle;
    uint8_t used, installed, scheduler_called, failed;
    audio_result admission;
} binding;
static binding slots[2];
static binding *pending;
static uint16_t *pending_handle;
static long pending_owner;

static uint16_t get16(const uint8_t *p)
{ return (uint16_t)(p[0] | ((uint16_t)p[1]<<8)); }
static uint32_t get32(const uint8_t *p)
{ return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
static void put16(uint8_t *p,uint16_t v)
{ p[0]=(uint8_t)v; p[1]=(uint8_t)(v>>8); }
static void put32(uint8_t *p,uint32_t v)
{ put16(p,(uint16_t)v); put16(p+2,(uint16_t)(v>>16)); }
/* EM access uses native aligned halfword transactions, not unaligned uint32. */
static volatile uint16_t *sed(uint16_t id)
{
    uint32_t offset=(uint32_t)g_em_comm_sed_offset+196u*id;
    if (id>=g_max_nb_active_link || (offset&1u) || offset>g_em_size ||
        g_em_size-offset<196u) { return NULL; }
    return (volatile uint16_t *)(EM_BASE+offset);
}
static binding *owned(void *env)
{
    for (unsigned i=0;i<2;i++) {
        binding *b=&slots[i];
        if (b->used && b->env==env && env &&
            evt_task_comm_env_get(b->handle)==env && em_get_sed_type(b->handle)==9) { return b; }
    }
    return NULL;
}
static int constructing(void)
{ return pending && !osal_in_interrupt() && osal_get_current_tid()==pending_owner; }

void evt_task_gle_iob_init_sed(void *opaque)
{
    uint8_t *env=opaque;
    unsigned key=osal_irq_lock();
    binding *b=owned(env);
    if (!b && constructing() && !pending->env && pending_handle &&
        *pending_handle==get16(env+56) && get16(env+40)==*pending_handle &&
        evt_task_comm_env_get(*pending_handle)==env && em_get_sed_type(*pending_handle)==9) {
        b=pending; b->env=env; b->handle=*pending_handle;
    }
    if (b) {
        const ws63_native_iob_config *c=&b->config;
        if (!sed(b->handle) || env[42]!=c->role) {
            b->failed=1; osal_irq_restore(key); return;
        }
        put32(env+100,c->group_ticks);
        put32(env+104,c->reservation_ticks); put32(env+108,c->reservation_ticks);
        put16(env+74,c->first_offset_ticks); put16(env+76,c->event_ticks);
        env[60]=env[61]=0; env[62]=env[63]=0; /* native GFSK,1MHz */
        env[119]=0; put32(env+120,c->shared_crc24);
        env[351]=env[352]=env[353]=env[354]=1;
    }
    osal_irq_restore(key);
    native_evt_task_gle_iob_init_sed(env);
    /* All original initializers have now run. The create_es_task gate below
     * checks readback before the very first scheduler call. */
    key=osal_irq_lock();
    if (b && owned(env)==b) { b->installed=1; }
    osal_irq_restore(key);
}

void evt_task_gle_iob_update_sed(void *env)
{
    native_evt_task_gle_iob_update_sed(env);
    unsigned key=osal_irq_lock(); binding *b=owned(env);
    if (b) {
        volatile uint16_t *s=sed(b->handle);
        if (!s) { b->failed=1; }
        else {
            s[3]=(uint16_t)b->syncword; s[4]=(uint16_t)(b->syncword>>16);
            if(b->config.map_valid) {
                const unsigned offsets[5]={14,15,16,69,70};
                for(unsigned n=0;n<5;n++) s[offsets[n]]=get16(b->config.sed_map+2*n);
                s[70]|=0x8000u;s[8]=(uint16_t)((s[8]|0x8000u)&0xff7fu);
                s[93]&=0xff7fu;
            }
        }
    }
    osal_irq_restore(key);
}

void evt_task_gle_iob_init_link_param(void *opaque)
{
    native_evt_task_gle_iob_init_link_param(opaque);
    unsigned key=osal_irq_lock(); binding *b=owned(opaque);
    if (b) {
        volatile uint16_t *s=sed(b->handle);
        if (!s) { b->failed=1; }
        else {
            uint16_t n=b->config.event_count;
            s[49]=(uint16_t)((s[49]&0xff00u)|n);
            s[31]=(uint16_t)((s[31]&0xe000u)|n);
            s[45]=(uint16_t)((s[45]&0x00ffu)|((uint32_t)n<<8));
            put16((uint8_t *)opaque+346,n); /* event-start reuses this copy */
        }
    }
    osal_irq_restore(key);
}

static int matches(binding *b)
{
    const uint8_t *e=b->env; const ws63_native_iob_config *c=&b->config;
    volatile uint16_t *s=sed(b->handle);
    if(s && c->map_valid) {
        const unsigned offsets[5]={14,15,16,69,70};
        for(unsigned n=0;n<5;n++) if((s[offsets[n]]&(n==4?0x7fffu:0xffffu))!=get16(c->sed_map+2*n)) return 0;
        if((s[8]&0x8080u)!=0x8000u || !(s[70]&0x8000u) || (s[93]&0x80u)) return 0;
    }
    return s && b->installed && !b->failed && e[6]==0x83 && e[42]==c->role &&
        get32(e+100)==c->group_ticks && get32(e+104)==c->reservation_ticks &&
        get32(e+108)==c->reservation_ticks && get16(e+74)==c->first_offset_ticks &&
        get16(e+76)==c->event_ticks && get16(e+346)==c->event_count &&
        !e[60] && !e[61] && !e[62] && !e[63] && !e[119] &&
        get32(e+120)==c->shared_crc24 && e[351]==1 && e[352]==1 && e[353]==1 && e[354]==1 &&
        s[3]==(uint16_t)b->syncword && s[4]==(uint16_t)(b->syncword>>16) &&
        s[5]==(uint16_t)c->shared_crc24 && (s[6]&0xffu)==(c->shared_crc24>>16) &&
        !(s[2]&0x0f00u) && /* reject unexpected cipher/MIC enable; not authentication */
        !(s[46]&0x0707u) && !(s[84]&0x0c00u) && !(s[77]&0xe000u) &&
        (s[78]&0x1ffu)==c->first_offset_ticks && s[50]==c->event_ticks &&
        s[49]==(uint16_t)(0x1100u|c->event_count) &&
        (s[31]&0x1fffu)==c->event_count && (s[45]>>8)==c->event_count;
}

int evt_task_gle_iob_create_es_task(void *env, const void *parameters)
{
    unsigned key=osal_irq_lock(); binding *b=owned(env);
    if ((constructing() && b!=pending) || (b && (!matches(b) || b->scheduler_called))) {
        if (pending && constructing()) { pending->failed=1; }
        if (b) { b->failed=1; }
        osal_irq_restore(key); return -1; /* native create/fsm_create unwind */
    }
    if(b && b->config.guard) {
        b->admission=b->config.guard(b->config.guard_user,b->handle,0);
        if(b->admission!=AUDIO_OK) { b->failed=1;osal_irq_restore(key);return -1; }
        b->scheduler_called=1;
        int status=native_evt_task_gle_iob_create_es_task(env,parameters);
        if(!status) {
            b->admission=b->config.guard(b->config.guard_user,b->handle,1);
            if(b->admission!=AUDIO_OK) b->failed=1;
        }
        /* Never return a synthetic native error after successful publication:
         * native create would free its event while the scheduler still owns it. */
        osal_irq_restore(key);return status;
    }
    if (b) { b->scheduler_called=1; }
    osal_irq_restore(key);
    return native_evt_task_gle_iob_create_es_task(env,parameters);
}

int evt_task_gle_iob_destory(uint16_t id)
{
    unsigned key=osal_irq_lock();
    ws63_native_iob_retire(id);
    for (unsigned i=0;i<2;i++) {
        if (slots[i].used && slots[i].handle==id) {
            slots[i].env=NULL; slots[i].used=0;
        }
    }
    osal_irq_restore(key);
    return native_evt_task_gle_iob_destory(id);
}
void evt_task_gle_iob_env_deinit(void)
{
    unsigned key=osal_irq_lock();
    ws63_native_iob_retire_all();
    for (unsigned i=0;i<2;i++) { slots[i].env=NULL; slots[i].used=0; }
    osal_irq_restore(key);
    native_evt_task_gle_iob_env_deinit();
}

audio_result ws63_native_iob_start_configured(const void *legacy,
    const ws63_native_iob_config *c, ws63_native_iob_build *out)
{
    if (!out) { return AUDIO_E_ARGUMENT; }
    *out=(ws63_native_iob_build){.handle=UINT16_MAX,.native_status=-1};
    if (osal_in_interrupt()) { return AUDIO_E_CONTEXT; }
    if (!legacy || !c || !c->generation || c->role>1 || !c->group_ticks ||
        !c->event_ticks || !c->first_offset_ticks || c->first_offset_ticks>511 ||
        !c->reservation_ticks || c->reservation_ticks>c->group_ticks || !c->event_count ||
        c->shared_crc24>0xffffffu) { return AUDIO_E_ARGUMENT; }
    if(c->map_valid>1 || (c->map_valid && (c->sed_map[9]&0xf0u))) return AUDIO_E_ARGUMENT;
    if(c->map_valid) {
        unsigned any=0;for(unsigned n=0;n<10;n++) any|=c->sed_map[n];
        if(!any) return AUDIO_E_ARGUMENT;
    }
    /* Necessary native field bounds only, NOT an airtime/admission proof. */
    uint32_t last=(uint32_t)(c->event_count-1u)*c->event_ticks+c->first_offset_ticks;
    if (last>=c->group_ticks || last>=c->reservation_ticks) { return AUDIO_E_UNSUPPORTED; }
    uint32_t words[2];
    audio_result r=audio_iob_syncword_validate(c->shared_pid,0);
    if (r!=AUDIO_OK) { return r; }
    r=audio_iob_syncword_encode(c->shared_pid,0,words);
    if (r!=AUDIO_OK) { return r; }
    uint32_t params[20]; memcpy(params,legacy,sizeof(params));
    /* Make the copied fields seen by LM agree with the event configuration. */
    uint8_t *p=(uint8_t *)params;
    put16(p+9,c->group_ticks); p[23]=0; p[24]&=0xfeu; p[32]&=0xf0u;
    p[38]=(uint8_t)c->shared_crc24; p[39]=(uint8_t)(c->shared_crc24>>8);
    p[40]=(uint8_t)(c->shared_crc24>>16); p[41]=0;
    if(c->map_valid) memcpy(p+50,c->sed_map,10);
    osal_kthread_lock(); unsigned key=osal_irq_lock();
    binding *b=NULL;
    if (!pending) {
        for (unsigned i=0;i<2;i++) { if (!slots[i].used) { b=&slots[i]; break; } }
    }
    if (!b) { osal_irq_restore(key); osal_kthread_unlock(); return AUDIO_E_BUSY; }
    *b=(binding){.config=*c,.syncword=words[0],.handle=UINT16_MAX,.used=1};
    uint16_t handle=UINT16_MAX;
    pending=b; pending_handle=&handle; pending_owner=osal_get_current_tid();
    osal_irq_restore(key);
    int status=c->role ? lm_gle_iob_start_slave(&handle,params) : lm_gle_iob_start_master(&handle,params);
    key=osal_irq_lock();
    out->generation=c->generation; out->syncword=words[0]; out->native_status=status;
    out->admission=b->admission;
    out->handle=handle; out->installed=b->installed; out->scheduler_called=b->scheduler_called;
    int live=handle<g_max_nb_active_link &&
        (evt_task_comm_env_get(handle) || lm_comm_get_desc_env(handle));
    int valid=!status && b->used && owned(b->env)==b && matches(b) && b->scheduler_called;
    out->retained=(uint8_t)(live && !valid);
    if (!valid && !live) { memset(b,0,sizeof(*b)); }
    else if (!valid) { b->used=1; b->handle=handle; b->failed=1; }
    /* The guard context may live on the caller's stack; never retain it. */
    b->config.guard=NULL;b->config.guard_user=NULL;
    pending=NULL; pending_handle=NULL;
    osal_irq_restore(key); osal_kthread_unlock();
    return valid ? AUDIO_OK : (out->retained ? AUDIO_E_STATE :
        (out->admission!=AUDIO_OK?out->admission:AUDIO_E_RESOURCE));
}
