/* Real secure service/assembler; native lifetime/queue boundaries modeled.
 * Does not prove RF or a real task-response bound. */
#define main legacy_timing_main
#include "test_service_timing.c"
#undef main
static ws63_service_channel channel;
static audio_as_owner owner;
static uint8_t pcm[1440];
static audio_rx_status status_seen;
static unsigned callback_count;
static audio_result read_now(void *user,uint64_t *out)
{ (void)user;*out=now;return AUDIO_OK; }
static void arrived(void *user,audio_stream_handle h,const uint8_t *p,const audio_rx_info *info)
{
    (void)user;assert(!irq && tid==15 && channel.busy && channel.rx.busy && h.generation==1);
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_CONTEXT);
    assert(!info->length || (info->length==sizeof(pcm) && !memcmp(p,pcm,sizeof(pcm))));
    ++callback_count;status_seen=info->status;
}
static void held(void)
{
    now=1000000;test_sdu=1440;setup(&channel,&owner,0,20);observed=1;
    channel.native=(ws63_native_channel){.state=WS63_CHANNEL_LINK_READY,.owned=1,.handle=3,.generation=20};
    channel.ready=channel.receiving=channel.media_enabled=1;channel.stream_generation=1;
    channel.callbacks=(audio_callbacks){.receive=arrived};
    assert(audio_periodic_init_timed(&channel.rx,(audio_stream_handle){1,2},1440,1440,
        &channel.callbacks,read_now,NULL)==AUDIO_OK);
    assert(audio_periodic_push_timed(&channel.rx,1,1,pcm,sizeof(pcm),now+2000,now+4000)==AUDIO_OK);
    callback_count=0;ordinary_delay=5000;
}
int main(void)
{
    assert(legacy_timing_main()==0); /* keep full normal setup/stop/sync model */
    held();now+=2000;
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && callback_count==1 && status_seen==AUDIO_RX_LOST);
    held();now+=1999;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && !callback_count);
    now++;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_OK && callback_count==1 && status_seen==AUDIO_RX_VALID);
    assert(!ordinary_polls && control_polls==1 && now==1002000 && channel.due_priority.delivered==1);
    assert(ws63_service_channel_poll(&channel)==AUDIO_OK && ordinary_polls==1 && callback_count==1);
    held();now+=4000;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_OK && status_seen==AUDIO_RX_LOST &&
        channel.due_priority.late==1); /* unchanged hard deadline, never revive */
    held();now+=2000;owner.queued=1;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && !control_polls && !callback_count);
    owner.queued=0;test_terminal=1;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_BUSY && !callback_count);
    test_terminal=0;secure_result=AUDIO_E_SECURITY;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_SECURITY && channel.closing && !callback_count);
    held();now+=2000;parent_alive=0;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_STATE && !control_polls && !callback_count);
    held();now+=2000;radio_status=(ws63_iob_sync_status){.active=1,.expired=1};
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_TIMEOUT && !callback_count);
    held();now+=2000;
    assert(ws63_service_channel_poll_due(&channel,2)==AUDIO_E_STALE && !control_polls && !callback_count);
    irq=1;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_CONTEXT);irq=0;
    tid=14;assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_CONTEXT);tid=15;
    channel.due_priority.delivered=UINT32_MAX;
    assert(ws63_service_channel_poll_due(&channel,1)==AUDIO_E_RESOURCE && !callback_count);
    puts("Held RX before unrelated queue work: MODEL ONLY; guards/deadline/normal later drain preserved");return 0;
}
