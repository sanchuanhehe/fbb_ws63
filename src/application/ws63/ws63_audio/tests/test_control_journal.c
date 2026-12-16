/* Ownership/copy/cold-output model. Native release/timer/state are modeled. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdarg.h>
#include "../platform/ws63_control_journal.c"
static long tid=15;static unsigned irq,prints,reenter;
static uint64_t clock_us=1000;
static audio_state state=AUDIO_DISCONNECTED;
static int released;static audio_result quiet=AUDIO_E_BUSY,control_idle=AUDIO_E_BUSY;
static audio_context *core=(audio_context *)(uintptr_t)1;
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
static char last_line[512];
#endif
int osal_in_interrupt(void){return (int)irq;}
long osal_get_current_tid(void){return tid;}
uint64_t uapi_tcxo_get_us(void){return clock_us;}
audio_state audio_get_state(audio_context *c){assert(c==core);return state;}
uint32_t audio_backend_generation(audio_context *c){assert(c==core);return 1;}
audio_result audio_service_session_report_ready(uint32_t parent){assert(parent==1);return released?control_idle:AUDIO_E_BUSY;}
#ifdef WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL
static int parent_retired;
audio_result audio_service_session_reports_ready(uint32_t parent)
{return parent_retired?audio_service_session_report_ready(parent):AUDIO_E_BUSY;}
#endif
audio_result ws63_native_deadline_quiescent(void){return quiet;}
int osal_printk(const char *s,...){(void)s;++prints;
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    va_list args;va_start(args,s);int n=vsnprintf(last_line,sizeof(last_line),s,args);va_end(args);
    assert(n>1 && (size_t)n<sizeof(last_line) && last_line[n-2]=='\r' && last_line[n-1]=='\n');
    /* A competing whole vendor line AFTER each call cannot split a value.
     * This model proves our call boundaries, not the hardware UART lock. */
    if(!strstr(s,"CONTROL_JOURNAL version="))assert(n<256);
#endif
    if(reenter){audio_event e={.type=AUDIO_EVENT_COMPLETE,.operation=AUDIO_START,.generation=1};
        assert(ws63_control_journal_event(1,&e)==AUDIO_E_CONTEXT);}
    return 0;}
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
static void whole_line_values(void)
{
    static const uint8_t data[]={0,1,0x80,0xff,0x24,3};
    static const char *tags[]={"SERVICE_LOCAL ","SERVICE_REMOTE_CALL ","SERVICE_REMOTE_REPLY ",
        "SERVICE_MEDIA_REQUEST ","SERVICE_MEDIA_REPLY ","PCM_CONFIG_SERVE "};
    for(unsigned kind=WS63_CONTROL_LOCAL;kind<=WS63_CONTROL_IMMEDIATE;kind++) {
        ws63_control_record r={.kind=(ws63_control_kind)kind};
        r.data.wire.epoch=UINT32_MAX;r.data.wire.handle=UINT16_MAX;r.data.wire.error=255;
        r.data.wire.opcode=3;r.data.wire.length=6;memcpy(r.data.wire.value,data,6);
        if(kind==WS63_CONTROL_LOCAL || kind==WS63_CONTROL_IMMEDIATE) {
            r.data.wire.reply_length=6;memcpy(r.data.wire.reply,data,6);
        }
        unsigned before=prints;render(&r);assert(prints==before+1);
        assert(strstr(last_line,tags[kind-WS63_CONTROL_LOCAL]) && strstr(last_line,"000180ff2403"));
        if(kind==WS63_CONTROL_MEDIA_REPLY)assert(!strcmp(last_line,
            "[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=4294967295 error=255 value=000180ff2403 irq=0\r\n"));
        if(r.data.wire.reply_length)assert(strstr(last_line,"response=000180ff2403"));
    }
    char text[15];memset(text,'z',sizeof(text));
    assert(ws63_trace_hex(text+1,13,data,6) && text[0]=='z' && text[14]=='z' && !strcmp(text+1,"000180ff2403"));
    memset(text,'z',sizeof(text));
    assert(!ws63_trace_hex(text,12,data,6) && text[0]=='z');
    assert(!ws63_trace_hex(text,sizeof(text),data,SIZE_MAX) && text[0]=='z');
    assert(!ws63_trace_hex(text,0,data,0) && text[0]=='z');
    assert(ws63_trace_hex(text,1,NULL,0) && !text[0]);
    assert(!ws63_trace_hex(NULL,1,NULL,0) && !ws63_trace_hex(text,2,NULL,1));
}
#endif
int main(int argc,char **argv)
{
    assert(argc==2);assert(!prints);
    assert(ws63_control_journal_begin(NULL,1,1)==AUDIO_E_ARGUMENT);
    irq=1;assert(ws63_control_journal_begin(core,1,1)==AUDIO_E_CONTEXT);irq=0;
    assert(ws63_control_journal_begin(core,1,1)==AUDIO_OK);
    assert(ws63_control_journal_begin(core,1,1)==AUDIO_OK && !journal.used);
    assert(ws63_control_journal_begin(core,2,1)==AUDIO_E_BUSY);
    audio_event e={AUDIO_EVENT_COMPLETE,AUDIO_START,AUDIO_OK,AUDIO_STREAMING,AUDIO_SYNC_NONE,1};
    tid=16;assert(ws63_control_journal_event(1,&e)==AUDIO_E_CONTEXT);tid=15;
    irq=1;assert(ws63_control_journal_event(1,&e)==AUDIO_E_CONTEXT);irq=0;
    assert(!journal.used && !prints);
#ifdef WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL
    assert(!strcmp(argv[1],"stop") && WS63_CONTROL_JOURNAL_CAPACITY==2);
    uint8_t req[]={4,2,1,2},rsp[]={4,2,1,0,2,0};
    assert(ws63_control_journal_wire(WS63_CONTROL_MEDIA_REQUEST,1,1,17,3,3,0,req,4,NULL,0)==AUDIO_E_ARGUMENT);
    assert(ws63_control_journal_wire(WS63_CONTROL_MEDIA_REPLY,1,2,0,3,4,0,rsp,6,NULL,0)==AUDIO_E_ARGUMENT);
    assert(ws63_control_journal_wire(WS63_CONTROL_MEDIA_REQUEST,1,1,17,0,4,0,req,4,NULL,0)==AUDIO_E_ARGUMENT);
    assert(journal.invalid==3 && !journal.used);
    ++clock_us;
    assert(ws63_control_journal_wire(WS63_CONTROL_MEDIA_REQUEST,1,1,17,3,4,0,req,4,NULL,0)==AUDIO_OK);
    ++clock_us;
    assert(ws63_control_journal_wire(WS63_CONTROL_MEDIA_REPLY,1,1,0,3,4,0,rsp,6,NULL,0)==AUDIO_OK);
    assert(ws63_control_journal_wire(WS63_CONTROL_MEDIA_REPLY,1,1,0,3,4,0,rsp,6,NULL,0)==AUDIO_E_RESOURCE);
    memset(req,0xa5,sizeof(req));memset(rsp,0xa5,sizeof(rsp));
    assert(journal.records[0].captured==1001 && journal.records[1].captured==1002 &&
           journal.records[0].data.wire.value[3]==2 && journal.records[1].data.wire.value[5]==0 &&
           journal.records[0].data.wire.handle==17 && journal.records[1].data.wire.epoch==3);
    assert(journal.dropped==1 && journal.used==2 && !prints);
    released=1;control_idle=AUDIO_OK;quiet=AUDIO_OK;
    assert(ws63_control_journal_flush(1)==AUDIO_E_BUSY && !prints);
    parent_retired=1;control_idle=AUDIO_E_BUSY;
#else
    if(!strcmp(argv[1],"overflow")) {
        for(unsigned i=0;i<WS63_CONTROL_JOURNAL_CAPACITY+3;i++) {
            ++clock_us;audio_result r=ws63_control_journal_event(1,&e);
            assert(r==(i<WS63_CONTROL_JOURNAL_CAPACITY?AUDIO_OK:AUDIO_E_RESOURCE));
        }
        assert(journal.used==48 && journal.dropped==3 && !prints);
    } else {
        uint8_t p[]={3,1,2},reply[]={3,1,2,0};
        assert(ws63_control_journal_wire(WS63_CONTROL_REMOTE_CALL,1,1,17,0,3,0,p,3,NULL,0)==AUDIO_OK);
        memset(p,0xa5,sizeof(p));assert(journal.records[0].data.wire.value[0]==3);
        ++clock_us;assert(ws63_control_journal_event(1,&e)==AUDIO_OK);e.generation=99;
        assert(journal.records[1].data.event.generation==1);
        ws63_control_stack s={3,1,15,8192,3448,640,0};
        assert(ws63_control_journal_stack(&s)==AUDIO_OK);
        assert(ws63_control_journal_immediate(1,0,17,3,0,1,2,reply,4,reply,4)==AUDIO_OK);
        assert(journal.records[3].data.wire.ap1==1 && journal.records[3].generation==0);
        assert(ws63_control_journal_wire(WS63_CONTROL_REMOTE_REPLY,1,1,17,0,3,0,reply,7,NULL,0)==AUDIO_E_ARGUMENT);
        assert(journal.invalid==1 && journal.used==4 && !prints);
        if(!strcmp(argv[1],"clock")) {
            clock_us=0;e.generation=1;assert(ws63_control_journal_event(1,&e)==AUDIO_OK && journal.clock_errors==1);
        }
    }
#endif
    state=AUDIO_STREAMING;released=1;quiet=AUDIO_OK;
    assert(ws63_control_journal_flush(1)==AUDIO_E_BUSY && !prints && !journal.flushed);
    state=AUDIO_DISCONNECTED;released=0;assert(ws63_control_journal_flush(1)==AUDIO_E_BUSY && !prints);
    released=1;quiet=AUDIO_E_BUSY;assert(ws63_control_journal_flush(1)==AUDIO_E_BUSY && !prints);
    quiet=AUDIO_OK;assert(ws63_control_journal_flush(2)==AUDIO_E_STALE && !prints);
    assert(ws63_control_journal_flush(1)==AUDIO_E_BUSY && !prints); /* response not down */
    control_idle=AUDIO_OK;reenter=1;
    assert(ws63_control_journal_flush(1)==AUDIO_E_BUSY && prints==1 && journal.started && !journal.next);
    unsigned held=prints;control_idle=AUDIO_E_BUSY;
    assert(ws63_control_journal_flush(1)==AUDIO_E_BUSY && prints==held && !journal.next);
    control_idle=AUDIO_OK;
    for(unsigned i=0;i<journal.used;i++) {
        assert(ws63_control_journal_flush(1)==AUDIO_E_BUSY && journal.next==i+1 && !journal.flushed);
    }
    assert(ws63_control_journal_flush(1)==AUDIO_OK && journal.flushed);reenter=0;
    unsigned count_before=prints;assert(ws63_control_journal_flush(1)==AUDIO_OK && prints==count_before);
    assert(ws63_control_journal_begin(core,1,1)==AUDIO_E_BUSY);
    assert(ws63_control_journal_begin(core,2,1)==AUDIO_OK && !journal.used);
    assert(ws63_control_journal_event(1,&e)==AUDIO_E_STALE && !journal.used && journal.invalid==1);
#ifdef WS63_AUDIO_IOB_RETIRED_TRACE
    whole_line_values();
#endif
    puts("Bounded copied control observation model, not wire/timing/hardware acceptance");return 0;
}
