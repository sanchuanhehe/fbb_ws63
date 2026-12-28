#include "ws63_service_tx.h"
#include <assert.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
static ws63_service_tx state;
static ws63_service_tx_plan plan;
static ws63_service_tx_lease lease;
static ws63_service_tx_completion out,canary;
static ws63_native_tx_result part[2];
static void setup(void)
{
    memset(&state,0,sizeof(state));
    plan=(ws63_service_tx_plan){.parent=11,.generation=21,.ticket=77,.part={{101,163},{102,163}},.count=2};
    for(unsigned n=0;n<2;n++)part[n]=(ws63_native_tx_result){.generation=11,.source_generation=21,
        .generated_valid=1,.ticket=101u+n,.length=163,.result=AUDIO_E_TX_UNCONFIRMED};
    memset(&canary,0xa5,sizeof(canary));out=canary;
}
static void accept(void)
{
    assert(ws63_service_tx_prepare(&state,&plan,&lease)==AUDIO_OK && ws63_service_tx_quiet(&state)==AUDIO_E_BUSY);
    assert(ws63_service_tx_publish(&state,&lease)==AUDIO_OK);
}
static void reuse_dirty_slot(unsigned slot,ws63_service_tx_lease *next)
{
    ws63_service_tx_entry *e=&state.entry[slot];
    uint32_t serial=state.serial;
    assert(!e->state);
    memset(e,0xa5,sizeof(*e));e->state=0;
    assert(ws63_service_tx_prepare(&state,&plan,next)==AUDIO_OK && ws63_service_tx_quiet(&state)==AUDIO_E_BUSY);
    assert(next->parent==plan.parent && next->index==slot && next->serial==serial+1u &&
        e->serial==next->serial && !e->returned && e->plan.count==plan.count &&
        e->plan.parent==plan.parent && e->plan.generation==plan.generation && e->plan.ticket==plan.ticket);
    for(unsigned n=0;n<WS63_TX_CREDITS;n++) {
        assert(e->result[n]==AUDIO_OK && e->plan.part[n].ticket==plan.part[n].ticket &&
            e->plan.part[n].length==plan.part[n].length);
    }
    /* Successful leases have field semantics. Change any trailing padding
     * before publish and collection, without assuming a particular ABI. */
    for(size_t i=offsetof(ws63_service_tx_entry,returned)+sizeof(e->returned);i<sizeof(*e);i++)
        ((unsigned char *)e)[i]=0x5a;
    assert(ws63_service_tx_publish(&state,next)==AUDIO_OK);
}
static void collected_failure(ws63_native_tx_result *r,audio_result expected)
{
    ws63_service_tx before=state;out=canary;
    assert(ws63_service_tx_collected(&state,r,&out)==expected && !memcmp(&state,&before,sizeof(state)) &&
        !memcmp(&out,&canary,sizeof(out)));
}
static void finish(void)
{
    assert(ws63_service_tx_collected(&state,&part[0],&out)==AUDIO_OK && !out.ready);
    assert(ws63_service_tx_collected(&state,&part[1],&out)==AUDIO_OK && out.ready &&
        out.generation==21 && out.ticket==77 && ws63_service_tx_quiet(&state)==AUDIO_OK);
}
int main(int argc,char **argv)
{
    assert(argc==2);unsigned mode=(unsigned)strtoul(argv[1],NULL,10);assert(mode<11);setup();
    if(mode==0) {
        accept();assert(ws63_service_tx_abort(&state,&lease)==AUDIO_E_STALE);
        assert(ws63_service_tx_collected(&state,&part[1],&out)==AUDIO_OK && !out.ready);
        assert(ws63_service_tx_quiet(&state)==AUDIO_E_BUSY);
        assert(ws63_service_tx_collected(&state,&part[0],&out)==AUDIO_OK && out.ready && out.ticket==77 &&
            out.generation==21 && out.result==AUDIO_E_TX_UNCONFIRMED && ws63_service_tx_quiet(&state)==AUDIO_OK);
        collected_failure(&part[0],AUDIO_E_STALE);
    } else if(mode==1) {
        const audio_result values[]={AUDIO_OK,AUDIO_E_TX_UNCONFIRMED,AUDIO_E_CANCELLED,AUDIO_E_TIMEOUT,AUDIO_E_SECURITY};
        for(unsigned a=0;a<5;a++)for(unsigned b=0;b<5;b++)for(unsigned reverse=0;reverse<2;reverse++) {
            setup();accept();part[0].result=values[a];part[1].result=values[b];
            assert(ws63_service_tx_collected(&state,&part[reverse],&out)==AUDIO_OK && !out.ready);
            assert(ws63_service_tx_collected(&state,&part[1u-reverse],&out)==AUDIO_OK && out.ready);
            audio_result expected=a>1?values[a]:b>1?values[b]:a==1 || b==1?AUDIO_E_TX_UNCONFIRMED:AUDIO_OK;
            assert(out.result==expected && ws63_service_tx_quiet(&state)==AUDIO_OK);
        }
    } else if(mode==2) {
        assert(ws63_service_tx_prepare(&state,&plan,&lease)==AUDIO_OK);
        collected_failure(&part[0],AUDIO_E_STATE);
        assert(ws63_service_tx_abort(&state,&lease)==AUDIO_OK && ws63_service_tx_quiet(&state)==AUDIO_OK);
        ws63_service_tx_lease old=lease;reuse_dirty_slot(old.index,&lease);
        assert(ws63_service_tx_publish(&state,&old)==AUDIO_E_STALE);
        assert(ws63_service_tx_abort(&state,&old)==AUDIO_E_STALE);finish();
        memset(&state.entry[0],0xa5,sizeof(state.entry[0]));state.entry[0].state=0;
        state.serial=UINT32_MAX;
        unsigned char before[sizeof(state)],prior[sizeof(lease)];
        memcpy(before,&state,sizeof(state));memcpy(prior,&lease,sizeof(lease));
        assert(ws63_service_tx_prepare(&state,&plan,&lease)==AUDIO_E_RESOURCE &&
            !memcmp(&state,before,sizeof(state)) && !memcmp(&lease,prior,sizeof(lease)));
    } else if(mode==3) {
        const ws63_service_tx_plan original=plan;
        for(unsigned n=0;n<9;n++) {
            plan=original;if(n==0)plan.parent=0;if(n==1)plan.generation=0;if(n==2)plan.ticket=0;
            if(n==3)plan.count=0;
            if(n==4)plan.count=3;
            if(n==5)plan.part[1].ticket=101;
            if(n==6)plan.part[1].length=0;
            if(n==7)plan.part[0].length=2048;
            if(n==8)plan.part[0].ticket=0;
            ws63_service_tx before=state;ws63_service_tx_lease l,copy;memset(&l,0xa5,sizeof(l));copy=l;
            assert(ws63_service_tx_prepare(&state,&plan,&l)==AUDIO_E_ARGUMENT && !memcmp(&state,&before,sizeof(state)) &&
                !memcmp(&l,&copy,sizeof(l)));
        }
        plan=original;
        assert(ws63_service_tx_prepare(&state,&plan,(void *)&state)==AUDIO_E_ARGUMENT);
        assert(ws63_service_tx_prepare(&state,&plan,(void *)&plan)==AUDIO_E_ARGUMENT);
        assert(ws63_service_tx_prepare(&state,(void *)&state,&lease)==AUDIO_E_ARGUMENT);
        assert(ws63_service_tx_prepare(&state,&plan,(void *)(UINTPTR_MAX-1u))==AUDIO_E_ARGUMENT);
        accept();assert(ws63_service_tx_collected(&state,&part[0],(void *)&state)==AUDIO_E_ARGUMENT);
        assert(ws63_service_tx_collected(&state,&part[0],(void *)&part[0])==AUDIO_E_ARGUMENT);finish();
    } else if(mode==4) {
        plan.count=1;accept();ws63_service_tx_lease second;
        assert(ws63_service_tx_prepare(&state,&plan,&second)==AUDIO_E_STATE);
        plan.ticket=78;assert(ws63_service_tx_prepare(&state,&plan,&second)==AUDIO_E_STATE);
        plan.part[0]=(ws63_service_tx_part){102,163};
        reuse_dirty_slot(1,&second);
        plan.ticket=79;plan.part[0].ticket=103;
        assert(ws63_service_tx_prepare(&state,&plan,&second)==AUDIO_E_NO_CREDIT);
        assert(ws63_service_tx_collected(&state,&part[1],&out)==AUDIO_OK && out.ready && out.ticket==78);
        assert(ws63_service_tx_collected(&state,&part[0],&out)==AUDIO_OK && out.ready && out.ticket==77 &&
            ws63_service_tx_quiet(&state)==AUDIO_OK);
    } else if(mode==5) {
        accept();ws63_native_tx_result r=part[0];r.generation=10;collected_failure(&r,AUDIO_E_STALE);
        r=part[0];r.source_generation=20;collected_failure(&r,AUDIO_E_STALE);
        r=part[0];r.length=160;collected_failure(&r,AUDIO_E_DATA);
        r=part[0];r.generated_valid=2;collected_failure(&r,AUDIO_E_DATA);
        r=part[0];r.ticket=999;collected_failure(&r,AUDIO_E_STALE);
        r=part[0];r.result=AUDIO_E_BUSY;collected_failure(&r,AUDIO_E_DATA);finish();
    } else if(mode==6) {
        assert(ws63_service_tx_prepare(&state,&plan,&lease)==AUDIO_OK);
        ws63_service_tx_lease invalid=lease;invalid.parent=10;ws63_service_tx before=state;
        assert(ws63_service_tx_publish(&state,&invalid)==AUDIO_E_STALE && !memcmp(&state,&before,sizeof(state)));
        invalid=lease;invalid.index=2;assert(ws63_service_tx_abort(&state,&invalid)==AUDIO_E_ARGUMENT);
        assert(ws63_service_tx_publish(&state,(void *)&state)==AUDIO_E_ARGUMENT);
        assert(ws63_service_tx_publish(&state,&lease)==AUDIO_OK && ws63_service_tx_publish(&state,&lease)==AUDIO_E_STALE);
        finish();
    } else if(mode==7) {
        accept();assert(ws63_service_tx_collected(&state,&part[0],&out)==AUDIO_OK && !out.ready);
        collected_failure(&part[0],AUDIO_E_STALE);plan.ticket=78;plan.part[0].ticket=103;plan.part[1].ticket=104;
        assert(ws63_service_tx_prepare(&state,&plan,&lease)==AUDIO_E_NO_CREDIT);
        assert(ws63_service_tx_collected(&state,&part[1],&out)==AUDIO_OK && out.ready && out.ticket==77);
        assert(ws63_service_tx_prepare(&state,&plan,&lease)==AUDIO_OK && ws63_service_tx_abort(&state,&lease)==AUDIO_OK);
    } else if(mode==8) {
        accept();finish();++plan.parent;++plan.generation;accept();
        collected_failure(&part[0],AUDIO_E_STALE);
        for(unsigned n=0;n<2;n++){++part[n].generation;++part[n].source_generation;}
        assert(ws63_service_tx_collected(&state,&part[0],&out)==AUDIO_OK && !out.ready);
        assert(ws63_service_tx_collected(&state,&part[1],&out)==AUDIO_OK && out.ready && out.generation==22);
    } else if(mode==9) {
        accept();state.entry[lease.index].state=3;collected_failure(&part[0],AUDIO_E_DATA);
        assert(ws63_service_tx_quiet(&state)==AUDIO_E_BUSY);
        plan.ticket=78;plan.part[0].ticket=103;plan.part[1].ticket=104;
        assert(ws63_service_tx_prepare(&state,&plan,&lease)==AUDIO_E_DATA);
    } else {
        accept();for(unsigned n=0;n<2;n++){part[n].generated_valid=0;part[n].source_generation=0;}
        finish();assert(out.generation==21 && out.result==AUDIO_E_TX_UNCONFIRMED);
    }
    return 0;
}
