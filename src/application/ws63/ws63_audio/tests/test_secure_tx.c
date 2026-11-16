/* Actual bounded TX owner, modeled private security health and native retirement. */
#define main retained_plain_tx_models
#include "test_native_tx.c"
#undef main
static audio_result private_health=AUDIO_OK;
audio_result ws63_native_iob_secure(uint16_t h,uint32_t gen)
{ assert(depth && h==1 && gen==11);return private_health; }
int main(void)
{
    native_profile(1);
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_SECURITY); /* MIC is mandatory */
    mic=1;private_health=AUDIO_E_SECURITY;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_SECURITY);
    private_health=AUDIO_OK;g_em_gle_tx_buff_data_size=323;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);
    g_em_gle_tx_buff_data_size=324;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);
    g_em_gle_tx_buff_data_size=325;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);
    g_em_gle_tx_buff_data_size=326;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_UNSUPPORTED);
    g_em_gle_tx_buff_data_size=328;security_loss_at=4;alloc_calls=0;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_E_SECURITY);
    for(unsigned i=0;i<2;i++)assert(!allocated[i] && !buffer_used[i]);
    mic=1;security_loss_at=0;
    assert(ws63_native_tx_open(1,11,320)==AUDIO_OK);
    ws63_native_tx_checkpoint checkpoint,saved_checkpoint;memset(&saved_checkpoint,0xa5,sizeof(saved_checkpoint));
    checkpoint=saved_checkpoint;
    assert(ws63_native_tx_checkpoint_get(1,12,&checkpoint)==AUDIO_E_STALE &&
        !memcmp(&checkpoint,&saved_checkpoint,sizeof(checkpoint)));
    uint8_t untouched[16];memcpy(untouched,ws63_test_em,sizeof(untouched));
    assert(ws63_native_tx_checkpoint_get(1,11,(void *)ws63_test_em)==AUDIO_E_ARGUMENT &&
        !memcmp(untouched,ws63_test_em,sizeof(untouched)));
    assert(ws63_native_tx_checkpoint_get(1,11,&checkpoint)==AUDIO_OK && checkpoint.free==2 &&
        !checkpoint.have_counter && !checkpoint.paused && checkpoint.index[0]!=checkpoint.index[1]);
    ws63_native_tx_checkpoint first=checkpoint;
    checkpoint=saved_checkpoint;p16(nodes[0]+4,1);
    assert(ws63_native_tx_checkpoint_get(1,11,&checkpoint)==AUDIO_E_DATA &&
        !memcmp(&checkpoint,&saved_checkpoint,sizeof(checkpoint)));p16(nodes[0]+4,0);
    buffers[0][7]=0;
    assert(ws63_native_tx_checkpoint_get(1,11,&checkpoint)==AUDIO_E_DATA &&
        !memcmp(&checkpoint,&saved_checkpoint,sizeof(checkpoint)));buffers[0][7]=1;
    uint8_t data[320];memset(data,0x63,sizeof(data));
    assert(ws63_native_tx_submit_origin(1,11,1,data,320,22,1000,10000)==AUDIO_OK);
    program();returned(0x80,0);ws63_native_tx_result r;
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_TX_UNCONFIRMED &&
        r.generated_valid && r.generated_us==1000 && r.source_generation==22);
    /* Same retained ISO/crypto owner; new public stream does not allocate a
     * fresh nonce/counter namespace. These are actual TX-owner transitions,
     * while MIC query/private security and real retirement remain fixtures. */
    uint64_t previous_packet=r.packet_counter,previous_wire=r.wire_counter;
    unsigned allocations=alloc_calls,frees=buf_free_calls;
    assert(ws63_native_tx_pause(1,11)==AUDIO_OK && ws63_native_tx_quiescent(1,11)==AUDIO_OK);
    assert(ws63_native_tx_checkpoint_get(1,11,&checkpoint)==AUDIO_OK && checkpoint.paused &&
        checkpoint.submitted==checkpoint.programmed && checkpoint.submitted==checkpoint.collected &&
        checkpoint.descriptor_base==previous_packet && checkpoint.wire_base==previous_wire &&
        !memcmp(checkpoint.index,first.index,sizeof(first.index)) && !memcmp(checkpoint.offset,first.offset,sizeof(first.offset)));
    private_health=AUDIO_E_SECURITY;
    assert(ws63_native_tx_resume(1,11)==AUDIO_E_SECURITY);
    ws63_native_tx_stats paused;ws63_native_tx_stats_get(&paused);
    assert(paused.paused && paused.descriptor_base==previous_packet && paused.wire_base==previous_wire && paused.counter_used==1);
    private_health=AUDIO_OK;assert(ws63_native_tx_resume(1,11)==AUDIO_OK);
    assert(ws63_native_tx_submit_origin(1,11,2,data,320,23,1000,10000)==AUDIO_OK);
    program();returned(0,0);
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.source_generation==23 &&
        r.packet_counter>previous_packet && r.wire_counter>previous_wire && r.result==AUDIO_E_TX_UNCONFIRMED);
    assert(alloc_calls==allocations && buf_free_calls==frees);
    assert(ws63_native_tx_checkpoint_get(1,11,&checkpoint)==AUDIO_OK && checkpoint.programmed==2 &&
        checkpoint.collected==2 && checkpoint.free==2 && !checkpoint.paused &&
        checkpoint.descriptor_base==r.packet_counter && checkpoint.wire_base==r.wire_counter);
    assert(ws63_native_tx_submit(1,11,2,data,320,10000)==AUDIO_OK);
    private_health=AUDIO_E_SECURITY;program();
    assert(ws63_native_tx_take(1,11,&r)==AUDIO_OK && r.result==AUDIO_E_SECURITY && !r.raw_valid);
    ws63_native_tx_stats stats;ws63_native_tx_stats_get(&stats);
    assert(stats.free==2 && stats.security==1);
    assert(!live && errors==1);
    assert(ws63_native_tx_submit(1,11,3,data,320,10000)==AUDIO_E_STATE);
    retired_close();
    puts("Secure TX capacity, private-owner loss, safe credit retirement: model only");return 0;
}
