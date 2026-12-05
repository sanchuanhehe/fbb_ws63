/* Feed the native client the existing independently specified T/XS vectors.
 * Run each case in a fresh process: the board candidate makes one attempt per boot. */
#define main peer_vectors_main
#include "test_service_peer.c"
#undef main
#include "peer_capabilities.c"

static char scenario;
static unsigned owner=7, native_conn=119, requests, sleep_ms;
unsigned int osal_irq_lock(void) { return 0; }
void osal_irq_restore(unsigned int key) { (void)key; }
unsigned long osal_msleep(unsigned int ms) { sleep_ms+=ms; return 0; }
void uuid_setu2(sle_uuid_t *u,uint16_t n)
{
    memset(u,0x74,sizeof(*u)); u->len=2; u->uuid[14]=(uint8_t)n; u->uuid[15]=(uint8_t)(n>>8);
}
errcode_t ssapc_find_structure(uint8_t client,uint16_t conn,native_find *f)
{
    assert(client==owner && conn==native_conn && f->type==SSAP_FIND_TYPE_PROPERTY);
    assert((f->start==0x100 || f->start==0x200) && f->end==f->start+0x80);
    uint16_t service=f->start==0x100 ? 0x0605 : 0x0606;
    for (size_t i=0;i<db.count;++i) {
        const audio_as_peer_property *v=&values[i];
        if (v->service!=service || (scenario=='s' && v->uuid==0x1015)) continue;
        native_property p={.handle=v->handle,.operations=1};
        uuid_setu2(&p.uuid,v->uuid);
        hi3372_caps_property(client+1,conn,&p,0);
        hi3372_caps_property(client,conn,&p,0);
        if (scenario=='x' && v->uuid==0x1078) hi3372_caps_property(client,conn,&p,0);
    }
    native_completion end={.type=SSAP_FIND_TYPE_PROPERTY};
    hi3372_caps_complete_locked(client,conn,&end,SSAP_ERRCODE_ATTRIBUTE_NOT_FOUND);
    return 0;
}
errcode_t ssapc_read_req(uint8_t client,uint16_t conn,uint16_t h,uint8_t type)
{
    assert(client==owner && conn==native_conn && type==SSAP_PROPERTY_TYPE_VALUE);
    ++requests;
    if (scenario=='d') { hi3372_caps_down_locked(); return 0; }
    if (scenario=='t') return 0;
    if (scenario=='r') return 42;
    for (size_t i=0;i<db.count;++i) if(values[i].handle==h) {
        const audio_as_peer_property *v=&values[i];
        uint8_t borrowed[AUDIO_AS_PEER_VALUE_MAX+1];
        assert(v->length && v->length<=sizeof(borrowed));
        memcpy(borrowed,v->value,v->length);
        if (scenario=='g' && v->uuid==0x1019) borrowed[2]++;
        native_read p={.handle=h,.type=type,.length=(uint16_t)v->length,.value=borrowed};
        if (scenario=='h') ++p.handle;
        if (scenario=='o') p.length=sizeof(borrowed);
        hi3372_caps_read(client,conn+1,&p,0);
        hi3372_caps_read(client,conn,&p,0);
        if (scenario=='b') hi3372_caps_read(client,conn,&p,0);
        memset(borrowed,0,sizeof(borrowed));
        return 0;
    }
    assert(0); return 42;
}
int main(int argc,char **argv)
{
    assert(argc==2 && strlen(argv[1])==1); scenario=argv[1][0];
    fixture();
    hi3372_caps_begin_locked(17,owner,native_conn);
    hi3372_caps_query(0x100,0x180,0x200,0x280);
    assert(report.generation==17 && report.stale>0);
    if (scenario=='a' || scenario=='s') {
        assert(report.phase==CAPS_COMPLETE && !report.result && !report.tx_result && report.tx.ap==42);
        assert(report.reads==requests && report.tx.capability_handle==0x242);
        if (scenario=='a') {
            assert(!report.rx_result && report.rx.ap==91 && report.rx.capability_handle==0x222 && report.reads==8);
        } else assert(report.rx_result==AUDIO_E_UNSUPPORTED && !report.rx.ap && report.reads==7);
    } else if (scenario=='g') {
        assert(report.phase==CAPS_COMPLETE && report.rx_result==AUDIO_E_DATA && !report.rx.ap);
    } else {
        int want=AUDIO_E_DATA;
        if (scenario=='r') want=AUDIO_E_RESOURCE;
        if (scenario=='d') want=AUDIO_E_CANCELLED;
        if (scenario=='t') { want=AUDIO_E_TIMEOUT; assert(sleep_ms==5000); }
        if (scenario=='o') { want=AUDIO_E_QUEUE_FULL; assert(report.overflow==1); }
        assert(report.phase==CAPS_FAILED && report.result==want && !report.tx.ap && !report.rx.ap);
    }
    hi3372_caps_down_locked();
    assert(fwrite(&report,1,sizeof(report),stdout)==sizeof(report));
    return 0;
}
