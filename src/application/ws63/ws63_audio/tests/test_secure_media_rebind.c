/* Actual service owner and media rebinding; Controller/crypto/paused storage
 * are explicit fixtures, not a hardware STOP, key or nonce qualification. */
#include "service_channel_stubs.h"
#include <stdlib.h>
audio_result ws63_native_channel_open_secure(ws63_native_channel *c,uint32_t epoch,
    const audio_iob_wire *w,const ws63_iob_parent *p)
{ (void)c;(void)epoch;(void)w;(void)p;assert(0);return AUDIO_E_UNSUPPORTED; }
audio_result ws63_native_iob_translate_owned(const audio_iob_wire *w,const ws63_iob_parent *p,
    uint64_t t,uint32_t epoch,ws63_native_iob_start_plan *out)
{ (void)w;(void)p;(void)t;(void)epoch;(void)out;assert(0);return AUDIO_E_UNSUPPORTED; }
audio_result ws63_parent_crypto_reserve_iob(uint16_t acb,uint32_t gen,uint32_t transaction,
    uint32_t proposed,uint32_t *id)
{ (void)acb;(void)gen;(void)transaction;(void)proposed;(void)id;assert(0);return AUDIO_E_UNSUPPORTED; }
static void bind_case(unsigned mode,uint8_t role)
{
    static ws63_service_channel s,before;audio_as_owner o,old;
    setup(&s,&o,role,7);
    s.stream_generation=10;s.media_enabled=1;
    s.native=(ws63_native_channel){.generation=7,.epoch=4,.handle=3,.crypto_epoch=8,
        .owned=1,.state=WS63_CHANNEL_LINK_READY};
    s.ready=s.tx_open=1;o.associated=3;
    tx_live=tx_paused=1;
    audio_callbacks cb={.user=&o,.receive=receive,.sent=sent_pcm};
    audio_result expected=AUDIO_OK;
    if(mode==0){secure_result=AUDIO_E_SECURITY;expected=AUDIO_E_SECURITY;}
    if(mode==1){secure_result=AUDIO_E_STALE;expected=AUDIO_E_STALE;}
    if(mode==2){s.native.native_retired=1;expected=AUDIO_E_STATE;}
    if(mode==3){s.native.stop_requested=1;expected=AUDIO_E_STATE;}
    if(mode==4){s.native.owned=0;expected=AUDIO_E_STATE;}
    if(mode==5){s.native.state=WS63_CHANNEL_STOPPING;expected=AUDIO_E_STATE;}
    if(mode==6){s.ready=0;expected=AUDIO_E_STATE;}
    if(mode==7){tx_done=1;expected=AUDIO_E_BUSY;}
    if(mode==8){s.rx.stats.used=1;expected=AUDIO_E_BUSY;}
    if(mode==9){irq=1;expected=AUDIO_E_CONTEXT;}
    if(mode==10){tid=99;expected=AUDIO_E_CONTEXT;}
    if(mode==12){s.native.generation=8;expected=AUDIO_E_STALE;}
    if(mode==13){s.native.epoch=0;expected=AUDIO_E_STATE;}
    if(mode==14){s.native.crypto_epoch=0;expected=AUDIO_E_SECURITY;}
    if(mode==15){s.tx_open=0;expected=AUDIO_E_STATE;}
    if(mode==16){s.stream_generation=0;s.media_enabled=s.ready=s.tx_open=0;
        memset(&s.native,0,sizeof(s.native));secure_result=AUDIO_E_SECURITY;}
    if(mode==17){tx_inflight=1;expected=AUDIO_E_BUSY;}
    if(mode==18){o.associated=2;s.tx_open=0;tx_live=tx_paused=0;}
    if(mode==19)o.associated=1;
    before=s;old=o;
    audio_result r=ws63_service_channel_media(&s,11,&cb);
    assert(r==expected);
    if(expected!=AUDIO_OK) {
        assert(!memcmp(&s,&before,sizeof(s)) && !memcmp(&o,&old,sizeof(o)));
        assert(s.stream_generation==10 && tx_live && tx_paused && !tx_closes && !closes);
    } else {
        assert(s.stream_generation==11 && s.callbacks.user==&o && o.media_enabled);
        assert(mode==18?(!tx_live && !tx_paused):(tx_live && tx_paused));
        if(mode!=16)assert(s.native.handle==3 && s.native.epoch==4 && s.native.crypto_epoch==8);
        assert(model_child_secure_checks==(unsigned)(mode!=16));
        assert(ws63_service_channel_media(&s,11,&cb)==AUDIO_E_STALE);
    }
    if(mode<2)assert(model_child_secure_checks==1);
    if(mode>=2 && mode<=10)assert(!model_child_secure_checks);
    if(mode>=12 && mode<=17)assert(!model_child_secure_checks);
    irq=0;tid=15;
}
#ifdef WS63_AUDIO_VENDOR_FT2
/* The fixture asserts if any of these paths reaches native construction. */
static unsigned vendor_calls;
audio_result ws63_vendor_open_plan(uint16_t acb,uint32_t gen,uint32_t epoch,uint64_t queued,
    const audio_as_configuration ap[2],audio_iob_wire *w)
{
    assert(acb==0 && gen && epoch && queued && ap && w);
    ++vendor_calls;
    return AUDIO_E_BUSY;
}
static void stock_open_gate(void)
{
    static ws63_service_channel s;
    audio_as_owner o;
    for(unsigned mode=0;mode<3;mode++) {
        setup(&s,&o,(uint8_t)(mode!=0),5u+mode);method(&o,2,0);
        if(mode==1){
            assert(ws63_service_channel_event(&s,o.generation,WS63_LLCP_RX,AUDIO_IOB_ESTABLISH,&sent,AUDIO_OK)==AUDIO_OK);
            assert(s.received);
        }
        audio_result r=ws63_service_channel_poll(&s);
        if(mode<2)assert(r==AUDIO_E_UNSUPPORTED && s.fault==r && s.needs_parent_close && !vendor_calls);
        else assert(r==AUDIO_E_BUSY && !s.fault && !s.received && vendor_calls==1);
        assert(!sends && !opens && !tx_opens && !s.ready && !s.vendor_open_epoch);
    }
    puts("G and early standard indication rejected, stock T awaits the same vendor pair");
}
#endif
int main(int argc,char **argv)
{
#ifdef WS63_AUDIO_VENDOR_FT2
    if(argc==2 && !strcmp(argv[1],"vendor-ft2")) { stock_open_gate();return 0; }
#endif
    (void)method;assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);assert(mode<20);
    for(uint8_t role=0;role<2;role++)bind_case(mode,role);
    puts("Secure retained-channel rebind: actual C, modeled native/crypto boundary only");return 0;
}
