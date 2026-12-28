/* Exercise the real T ownership, init/update hooks, layout and sample checks.
 * The LM model deliberately returns failure BEFORE scheduler publication.
 * This is not a mock success, radio run or authentication implementation. */
#include <assert.h>
#include <stdlib.h>
#include "../platform/ws63_native_iob_config.c"
_Alignas(4) uint8_t ws63_test_em[392];
uint32_t g_em_size=sizeof(ws63_test_em);
uint16_t g_em_comm_sed_offset;
uint8_t g_max_nb_active_link=2;
static uint8_t mock_env[368];
static const char *scenario;
static unsigned irq_depth,task_depth,created,updates;
static int named(const char *what) {return !strcmp(scenario,what);}
unsigned osal_irq_lock(void) {return irq_depth++;}
void osal_irq_restore(unsigned k) {assert(irq_depth==k+1);irq_depth=k;}
void osal_kthread_lock(void) {assert(!task_depth++);}
void osal_kthread_unlock(void) {assert(task_depth--==1);}
long osal_get_current_tid(void) {return 11;}
int osal_in_interrupt(void) {return 0;}
void *evt_task_comm_env_get(uint16_t id) {return id==1 && created?mock_env:NULL;}
void *lm_comm_get_desc_env(uint16_t id) {(void)id;return NULL;}
uint8_t em_get_sed_type(uint16_t id) {assert(id==1);return 9;}
void ws63_native_iob_fail(uint16_t id,uint32_t generation,audio_result r)
{(void)id;(void)generation;(void)r;abort();}
int lm_gle_iob_start_master(uint16_t *id,void *p) {(void)id;(void)p;abort();}
static audio_result no_publish(void *u,uint16_t handle,int published)
{(void)u;(void)handle;(void)published;abort();}
audio_result ws63_parent_crypto_iob_live(uint16_t acb,uint32_t generation,uint32_t epoch,uint32_t pid,uint16_t id)
{(void)acb;(void)generation;(void)epoch;(void)pid;(void)id;abort();}
audio_result ws63_parent_crypto_retire_iob(uint16_t acb,uint32_t generation,uint32_t epoch,uint16_t id)
{(void)acb;(void)generation;(void)epoch;(void)id;abort();}
void native_evt_task_gle_iob_update_sed(void *env)
{
    const uint8_t *e=env;volatile uint16_t *s=sed(1);++updates;
    /* Emulate only the pinned public PHY fields. Include unrelated bits. */
    s[46]=(uint16_t)(0x0808u|((unsigned)e[62]<<8)|e[63]);
    s[63]|=0x8040u;
    s[77]=(uint16_t)((s[77]&0x9fffu)|((unsigned)e[61]<<13));
    s[84]=(uint16_t)(3u|((unsigned)e[60]<<10));
    s[3]=s[91]=20;s[4]=s[92]=0x7800;s[89]=0xc4bd;s[90]=0x6a28;
    if(named("raw_rate"))s[46]|=0x6000u;
    if(named("raw_frame"))s[84]=0;
    if(named("raw_pilot"))s[63]|=0x3bu;
    if(named("raw_sync"))s[90]^=1u;
    if(named("recode") && updates==2)s[63]^=1u;
}
void native_evt_task_gle_iob_init_sed(void *env)
{
    uint8_t *e=env;volatile uint16_t *s=sed(1);
    assert(env==mock_env && !irq_depth && task_depth && created==1);
    if(named("no_hook"))native_evt_task_gle_iob_update_sed(e);
    else evt_task_gle_iob_update_sed(e);
    s[50]=get16(e+76);s[78]=get16(e+74);s[49]=0x1101;s[31]=1;s[45]=256;
    s[77]|=0x0100u;s[5]=get16(e+120);s[6]=e[122];put16(e+346,1);
    if(named("init_overwrite"))s[63]^=4u;
}
static void samples(binding *b)
{
    ws63_iob_phy_observation o;
    assert(ws63_native_iob_phy_read(1,9,&o)==AUDIO_OK && o.checks==1 && !o.mismatches);
    assert(o.profile==3 && o.format_tx==2 && o.format_rx==2 && o.bandwidth_tx==1 && o.bandwidth_rx==1);
    assert(o.sed92==0x4909 && o.sed126==0x806a && o.sed154==0x4100 && o.sed168==0x0803);
    assert(o.env_group==80 && o.env104==26 && o.env108==26 && o.env_first==11 && o.env_event==22);
    uint32_t sync[2];assert(audio_iob_syncword_encode(0x0cbd5f,1,sync)==AUDIO_OK);
    assert(o.sync[0]==(uint16_t)sync[0] && o.sync[1]==sync[0]>>16);
    assert(o.sync[2]==(uint16_t)sync[1] && o.sync[3]==sync[1]>>16);
    uint8_t info[16]={0};put16(info+8,11);
    b->group_pending=1;
    slot_sample(b,1,1,0);vendor_crc_sample(b,sed(1),info,1);
    vendor_crc_sample(b,sed(1),info,2);assert(observe_phy(b));slot_sample(b,1,2,0);
    assert(ws63_native_iob_phy_read(1,9,&o)==AUDIO_OK && o.crc_valid==3 && !o.crc_diff && !o.crc_saturated);
    assert(o.crc_pre_event==11 && o.crc_post_event==11 && o.crc_pre==0x555555 && o.crc_post==o.crc_pre);
    assert(o.slot.before==1 && o.slot.after==1 && !o.slot.differences && !o.slot.invalid);
    assert(ws63_native_iob_phy_read(1,10,&o)==AUDIO_E_STATE);
    assert(ws63_native_iob_phy_read(0,9,&o)==AUDIO_E_STATE);
}
int lm_gle_iob_start_slave(uint16_t *id,void *ptr)
{
    const uint8_t *p=ptr;uint8_t *e=mock_env;
    assert(task_depth && !irq_depth && !created++);
    assert(p[23]==0x22 && p[32]==0x85 && p[60]==1 && get16(p+9)==80 && p[50]==0xaa);
    *id=1;put16(e+40,1);put16(e+56,1);e[42]=p[60];e[49]=1;
    e[60]=p[23]&15u;e[61]=p[23]>>4;e[62]=p[32]&3u;e[63]=(p[32]>>2)&3u;
    if(named("lm_bw"))e[63]=2;
    if(named("lm_frame"))e[60]=0;
    evt_task_gle_iob_init_sed(e);e[6]=0x83;
    binding *b=owned(e);assert(b);
    if(!strncmp(scenario,"lm_",3)) { assert(b->failed && !updates);return 7; }
    if(!strncmp(scenario,"raw_",4)||named("init_overwrite")||named("no_hook")) {
        assert(b->failed && !matches_layout(b,0) && updates==1 && phy_observed[0].mismatches==1);
        return 7;
    }
    assert(!b->failed && b->installed && matches_layout(b,0));
    samples(b);
    if(!strncmp(scenario,"drift",5)) {
        const uint8_t offsets[]={46,63,77,84,89,90,91,92};
        const unsigned i=(unsigned)(scenario[5]-'0');assert(i<8);
        volatile uint16_t *s=sed(1);
        uint16_t mask=i==2?0x2000u:i==3?0x400u:1u;s[offsets[i]]^=mask;
        assert(!matches_layout(b,0));evt_task_gle_iob_update_sed(e);
        assert(b->failed && updates==1 && phy_observed[0].mismatches==1);return 7;
    }
    evt_task_gle_iob_update_sed(e);assert(updates==2);
    if(named("recode"))assert(b->failed && phy_observed[0].mismatches==1);
    else assert(named("owned") && !b->failed && matches_layout(b,0) && observe_phy(b));
    return 7; /* Observe only construction. Never claim successful publication. */
}
int main(int argc,char **argv)
{
    assert(argc==2);scenario=argv[1];
    if(named("foreign")) {
        uint8_t e[368]={0};e[60]=e[61]=2;e[62]=e[63]=1;
        evt_task_gle_iob_update_sed(e);assert(updates==1 && sed(1)[46]==0x0909 && sed(1)[63]==0x8040);return 0;
    }
    ws63_native_iob_config cfg={.generation=9,.shared_pid=0x0cbd5f,.shared_crc24=0x555555,
        .group_ticks=80,.event_ticks=22,.first_offset_ticks=11,.reservation_ticks=26,.event_count=1,
        .role=1,.phy_profile=WS63_IOB_PHY_FT2_2M_MCS6,.guard=no_publish,.crypto_epoch=1,.map_valid=1,
        .follow_parent=1,.first_map={.valid=1,.generation=9,.span_us=3500,.sed_map={0xff}}};
    assert(ws63_iob_child_map(&cfg,cfg.first_map.sed_map,cfg.sed_map)==AUDIO_OK && cfg.sed_map[0]==0xaa);
    int reject=1;
    if(named("role"))cfg.role=0;
    else if(named("slots"))cfg.first_offset_ticks=10;
    else if(named("reserve"))cfg.reservation_ticks=25;
    else if(named("map"))cfg.sed_map[0]|=1;
    else if(named("generation"))cfg.first_map.generation=8;
    else if(named("span"))cfg.first_map.span_us=3250;
    else if(named("gfsk"))cfg.phy_profile=WS63_IOB_PHY_GFSK2M;
    else if(named("psk4"))cfg.phy_profile=WS63_IOB_PHY_PSK4M_MCS10;
    else if(named("multiple"))cfg.event_count=2;
    else if(!named("blocked"))reject=0;
    uint8_t legacy[80]={0};legacy[32]=0x80;legacy[60]=1;ws63_native_iob_build out;
    audio_result result=ws63_native_iob_start_configured(legacy,&cfg,&out);
    if(reject)assert(result==AUDIO_E_UNSUPPORTED && !created && !out.installed && !out.retained);
    else assert(created==1 && result==AUDIO_E_STATE && out.retained && !out.scheduler_called && out.handle==1);
    assert(!task_depth && !irq_depth && legacy[32]==0x80 && !legacy[23]);
    return 0;
}
