/* Real service method/result code. Transport and journal-failure boundary are
 * controlled; no hardware, cipher or timing improvement claim. */
#define WS63_TEST_CONTROL_OUTPUT 1
#define main retained_session_channel_main
#include "test_session_channel.c"
#undef main
audio_result ws63_native_tx_current_group(uint16_t h,uint32_t g,ws63_native_tx_group_reference *out)
{(void)h;(void)g;(void)out;assert(0);return AUDIO_E_STATE;}
audio_result ws63_native_tx_submit_window(uint16_t h,uint32_t g,uint32_t ticket,const uint8_t *p,uint16_t n,
    uint32_t stream,uint64_t generated,uint64_t deadline,const ws63_native_tx_window *w)
{(void)h;(void)g;(void)ticket;(void)p;(void)n;(void)stream;(void)generated;(void)deadline;(void)w;assert(0);return AUDIO_E_STATE;}
audio_result ws63_native_work_wake_read(unsigned index,ws63_native_work_wake_stats *s,ws63_native_work_wake_sample *sample)
{(void)index;(void)s;(void)sample;assert(0);return AUDIO_E_STATE;}
static unsigned journal_calls;
static uint8_t observed_opcode,last_bytes[6];
static ws63_control_kind observed_kind;
static audio_result journal_result=AUDIO_E_RESOURCE;
audio_result ws63_control_journal_wire(ws63_control_kind kind,uint32_t p,uint32_t g,uint16_t handle,
    uint32_t epoch,uint8_t op,uint8_t error,const uint8_t *value,uint16_t n,const uint8_t *reply,uint16_t m)
{
    assert(!irq && tid==15 && p==1 && g==7 && handle==33 && !epoch && !error && n<=6 && !m && !reply);
    assert(kind==WS63_CONTROL_REMOTE_CALL || kind==WS63_CONTROL_REMOTE_REPLY);assert(op==3 || op==4);
    ++journal_calls;observed_kind=kind;observed_opcode=op;memcpy(last_bytes,value,n);return journal_result;
}
audio_result ws63_control_journal_immediate(uint32_t p,uint32_t g,uint16_t h,uint8_t op,uint8_t error,
    uint8_t a,uint8_t b,const uint8_t *value,uint16_t n,const uint8_t *reply,uint16_t m)
{(void)p;(void)g;(void)h;(void)op;(void)error;(void)a;(void)b;(void)value;(void)n;(void)reply;(void)m;assert(0);return AUDIO_E_STATE;}
int main(void)
{
    assert(audio_service_session_bind(4,1,9)==AUDIO_OK && audio_service_session_channel_bind(0,0)==AUDIO_OK);
    channel.media_enabled=1;channel.stream_generation=7;unsigned initial=model_control_output;
    /* Observer resource failure must neither block transport nor hot-print. */
    assert(audio_service_session_remote(AUDIO_AS_START)==AUDIO_OK && peer.pending && transport_calls==1);
    assert(journal_calls==1 && observed_kind==WS63_CONTROL_REMOTE_CALL && observed_opcode==3 && !memcmp(last_bytes,transport,transport_length));
    assert(model_control_output==initial);
    const uint8_t negative[]={3,1,transport[2],12};
    audio_service_session_complete(1,33,AUDIO_OK,0,negative,sizeof(negative));
    assert(audio_service_session_remote_result()==AUDIO_E_STATE && !peer.pending && !peer.failed);
    assert(journal_calls==2 && observed_kind==WS63_CONTROL_REMOTE_REPLY && !memcmp(last_bytes,negative,sizeof(negative)));
    assert(model_control_output==initial);
    journal_result=AUDIO_E_CONTEXT;
    assert(audio_service_session_remote(AUDIO_AS_STOP)==AUDIO_OK && peer.pending);
    const uint8_t malformed[]={4,0};
    audio_service_session_complete(1,33,AUDIO_OK,0,malformed,sizeof(malformed));
    assert(audio_service_session_remote_result()==AUDIO_E_DATA && peer.failed);
    assert(journal_calls==4 && observed_opcode==4 && model_control_output==initial);
    /* A real transport refusal keeps its own result and never records an
     * accepted control occurrence or publishes a successful operation. */
    peer.failed=peer.pending=peer.done=0;transport_result=AUDIO_E_NO_CREDIT;
    assert(audio_service_session_remote(AUDIO_AS_START)==AUDIO_E_NO_CREDIT && !peer.pending && journal_calls==4);
    puts("PERIODIC_CONTROL_OUTPUT actual service START/STOP calls/results; journal RESOURCE/CONTEXT never hot-fallback or change protocol; transport/journal fixtures, no timing/HIL proof");
    return 0;
}
