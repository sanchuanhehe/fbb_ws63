#define main retained_stack_model
#include "test_host_stack.c"
#undef main
#include "../platform/ws63_control_journal.c"
audio_state audio_get_state(audio_context *c){assert(c);return AUDIO_DISCONNECTED;}
uint32_t audio_backend_generation(audio_context *c){assert(c);return 1;}
audio_result audio_service_session_report_ready(uint32_t parent){assert(parent==1);return AUDIO_OK;}
audio_result ws63_native_deadline_quiescent(void){return AUDIO_OK;}
int main(void)
{
    assert(__wrap_create_thread(schedule_loop)==15 && created==1);
    assert(ws63_control_journal_begin((audio_context *)(uintptr_t)1,1,1)==AUDIO_OK);
    for(unsigned op=0;op<6;op++)for(unsigned point=0;point<2;point++) {
        ++clock_us;assert(ws63_host_stack_checkpoint(op,point)==AUDIO_OK);
    }
    assert(!reports && journal.used==12 && journal.records[7].data.stack.phase==3);
    snapshot.uwPeakUsed=7169;
    assert(ws63_host_stack_checkpoint(3,1)==AUDIO_E_RESOURCE && !reports);
    snapshot.uwPeakUsed=5000;
    irq=1;assert(ws63_host_stack_checkpoint(3,1)==AUDIO_E_CONTEXT && !reports);irq=0;
    assert(ws63_host_stack_checkpoint(8,0)==AUDIO_OK && reports==1); /* separate post-media/fault scope */
    for(unsigned i=0;i<journal.used+2;i++)
        assert(ws63_control_journal_flush(1)==(i<journal.used+1?AUDIO_E_BUSY:AUDIO_OK));
    assert(reports && journal.flushed);
    puts("Native stack snapshot routing and deferred phase model only");return 0;
}
