#include "audio_map_timeline.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>
static audio_map_transition entry(uint32_t revision,uint32_t instant,uint64_t now,uint8_t old,uint8_t next)
{
    audio_map_transition e={.revision=revision,.instant=instant,.observed_us=now,.approved=1,.settled=1};
    e.old_map[0]=old;e.new_map[0]=next;return e;
}
static void rejects(const audio_map_timeline *t,uint32_t tick,uint16_t fine,uint32_t span,uint64_t now,audio_result result)
{
    audio_map_selection out,canary;memset(&canary,0xa5,sizeof(canary));out=canary;
    assert(audio_map_select(t,(audio_radio_instant){tick,fine},span,now,&out)==result);
    assert(!memcmp(&out,&canary,sizeof(out)));
}
int main(void)
{
    audio_map_timeline t={0};audio_map_selection out;
    rejects(&t,100,0,100,1000,AUDIO_E_BUSY);
    audio_map_transition e=entry(1,100,1000,0x7e,0x1e);e.approved=e.settled=0;
    assert(audio_map_record(&t,&e)==AUDIO_OK);
    assert(audio_map_select(&t,(audio_radio_instant){99,0},125,1000,&out)==AUDIO_OK && out.map[0]==0x7e && !out.revision);
    rejects(&t,99,124,2,1000,AUDIO_E_BUSY);
    rejects(&t,100,0,125,1000,AUDIO_E_STATE);
    e.instant=110;assert(audio_map_record(&t,&e)==AUDIO_OK); /* TX refresh */
    assert(audio_map_select(&t,(audio_radio_instant){100,0},125,1000,&out)==AUDIO_OK && !out.revision);
    e.approved=1;assert(audio_map_record(&t,&e)==AUDIO_OK);
    assert(audio_map_select(&t,(audio_radio_instant){110,0},125,1000,&out)==AUDIO_OK && out.revision==1 && out.map[0]==0x1e);
    rejects(&t,110,0,125,4001000,AUDIO_E_STATE); /* old but never settled */
    e.settled=1;assert(audio_map_record(&t,&e)==AUDIO_OK);
    assert(audio_map_select(&t,(audio_radio_instant){10,0},125,86400001000ull,&out)==AUDIO_OK && out.revision==1);
    rejects(&t,110,0,125,999,AUDIO_E_STALE);
    for(unsigned i=2;i<=5;i++) {
        uint8_t old=(i&1u)?0x3e:0x1e,next=(i&1u)?0x1e:0x3e;
        e=entry(i,100+i*100,1000+i,old,next);assert(audio_map_record(&t,&e)==AUDIO_OK);
    }
    assert(t.truncated && t.count==4);
    rejects(&t,200,0,125,1005,AUDIO_E_STALE);
    assert(audio_map_select(&t,(audio_radio_instant){350,0},125,1005,&out)==AUDIO_OK && out.revision==2);
    rejects(&t,399,124,2,1005,AUDIO_E_BUSY);
    assert(audio_map_select(&t,(audio_radio_instant){600,0},125,1005,&out)==AUDIO_OK && out.revision==5);
    ++e.instant;assert(audio_map_record(&t,&e)==AUDIO_E_DATA); /* settled instant cannot move */
    rejects(&t,600,0,125,1005,AUDIO_E_DATA);
    memset(&t,0,sizeof(t));e=entry(1,AUDIO_RADIO_MASK-9,1000,0x7e,0x1e);assert(audio_map_record(&t,&e)==AUDIO_OK);
    e=entry(2,10,1001,0x1e,0x3e);assert(audio_map_record(&t,&e)==AUDIO_OK);
    assert(audio_map_select(&t,(audio_radio_instant){0,0},125,1001,&out)==AUDIO_OK && out.revision==1);
    assert(audio_map_select(&t,(audio_radio_instant){10,0},125,1001,&out)==AUDIO_OK && out.revision==2);
    rejects(&t,9,124,2,1001,AUDIO_E_BUSY);
    for(unsigned mode=0;mode<5;mode++) {
        memset(&t,0,sizeof(t));e=entry(1,100,1000,0x7e,0x1e);assert(audio_map_record(&t,&e)==AUDIO_OK);
        e=entry(2,200,1001,0x1e,0x3e);
        if(mode==0)e.revision=3;
        if(mode==1)e.old_map[0]=0x0e;
        if(mode==2)e.new_map[0]=1;
        if(mode==3)e.instant=99;
        if(mode==4)e.approved=2;
        assert(audio_map_record(&t,&e)==AUDIO_E_DATA);
    }
    puts("map timeline: boundaries, ACK, refresh, eviction, old epochs, wrap and sticky faults pass");return 0;
}
