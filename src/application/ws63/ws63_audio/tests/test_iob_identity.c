#include "audio_iob_plan.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void bad(const audio_iob_wire *w,unsigned first,uint64_t origin,uint64_t base,uint8_t ordinal,audio_result want)
{
    audio_iob_periodic_identity id,saved;memset(&saved,0xa5,sizeof(saved));id=saved;
    assert(audio_iob_periodic_identify(w,first,origin,base,ordinal,&id)==want);
    assert(!memcmp(&id,&saved,sizeof(id)));
}
static void encoded_maxima(void)
{
    const uint64_t maximum=(UINT64_C(1)<<39)-1u;
    for(unsigned first=0;first<2;first++)for(unsigned single=0;single<2;single++) {
        uint32_t bn=single?1u:15u,group=single?8191u:65535u,period=group*125u/bn;
        audio_iob_wire w={.instant=AUDIO_RADIO_MASK,.group_interval=group,
            .first_sdu=1,.second_sdu=1,.first_pdu=1,.second_pdu=1,
            .first_period_us=period,.second_period_us=period,.first_new_packets=bn,.second_new_packets=bn,
            .first_flush=255,.second_flush=255,.anchor_delay_us=0xffffff,.reference_delay_us=0xffffff};
        uint64_t groups[]={0,UINT32_MAX,UINT64_C(0x100000001),(maximum-(bn-1u))/bn};
        for(unsigned n=0;n<sizeof(groups)/sizeof(groups[0]);n++) {
            uint64_t g=groups[n],base=g*bn;
            uint8_t ordinal=(uint8_t)(bn-1u);audio_iob_periodic_identity id;
            if(base>maximum-ordinal)continue;
            assert(audio_iob_periodic_identify(&w,first,0,base,ordinal,&id)==AUDIO_OK);
            uint64_t start=w.instant+g*group;
            uint64_t delay=UINT64_C(0xffffff)+UINT64_C(254)*group*125u+(uint64_t)ordinal*period;
            assert(id.group==g && id.sdu==g*bn+ordinal && id.counter==base+ordinal &&
                id.delivery.coarse==((start+delay/125u)&AUDIO_RADIO_MASK) && id.delivery.fine_us==delay%125u);
        }
    }
}
/* Accepted radio anchor moves while global identities and PDU origin do not.
 * Generic geometry is arithmetic only, not a new executable native mode. */
static void updated_anchor(void)
{
    const uint64_t anchors[]={0,33,68,65535,65536,UINT64_C(0x100000001),(UINT64_C(1)<<39)-4u};
    for(unsigned first=0;first<2;first++)for(unsigned n=1;n<=3;n++) {
        audio_iob_wire w={.instant=AUDIO_RADIO_MASK-79u,.group_interval=80u*n,
            .first_sdu=32,.second_sdu=32,.first_pdu=32,.second_pdu=32,
            .first_period_us=10000,.second_period_us=10000,.first_new_packets=n,.second_new_packets=n,
            .first_flush=2,.second_flush=2,.anchor_delay_us=8001,.reference_delay_us=6000};
        for(unsigned a=0;a<sizeof(anchors)/sizeof(anchors[0]);a++) {
            uint64_t anchor=anchors[a],g=anchor+2u,origin=17,base=origin+g*n;
            if(base+n>=(UINT64_C(1)<<39))continue;
            for(uint8_t ordinal=0;ordinal<n;ordinal++) {
                audio_iob_periodic_identity id;
                assert(audio_iob_periodic_identify_at(&w,first,origin,anchor,base,ordinal,&id)==AUDIO_OK);
                uint64_t start=(uint64_t)w.instant+2u*w.group_interval;
                uint64_t delay=8001u+w.group_interval*125u+(uint64_t)ordinal*10000u;
                assert(id.group==g && id.counter==base+ordinal && id.sdu==g*n+ordinal &&
                    id.group_start.coarse==(start&AUDIO_RADIO_MASK) &&
                    id.delivery.coarse==((start+delay/125u)&AUDIO_RADIO_MASK) && id.delivery.fine_us==delay%125u);
                if(!anchor) {
                    audio_iob_periodic_identity initial;
                    assert(audio_iob_periodic_identify(&w,first,origin,base,ordinal,&initial)==AUDIO_OK &&
                        !memcmp(&initial,&id,sizeof(id)));
                }
            }
            audio_iob_periodic_identity id,saved;memset(&saved,0xa5,sizeof(saved));id=saved;
            if(anchor)assert(audio_iob_periodic_identify_at(&w,first,origin,anchor,origin+(anchor-1u)*n,0,&id)==AUDIO_E_STALE &&
                !memcmp(&id,&saved,sizeof(id)));
            assert(audio_iob_periodic_identify_at(&w,first,origin,UINT64_C(1)<<39,base,0,&id)==AUDIO_E_ARGUMENT &&
                !memcmp(&id,&saved,sizeof(id)));
        }
    }
    /* Last valid39bit counter and both low16 event/30bit radio wrap. */
    audio_iob_wire w={.instant=AUDIO_RADIO_MASK-79u,.group_interval=80,.first_sdu=1,.first_pdu=1,
        .first_period_us=10000,.first_new_packets=1,.first_flush=1};
    audio_iob_periodic_identity id;
    uint64_t end=(UINT64_C(1)<<39)-1u;
    assert(audio_iob_periodic_identify_at(&w,1,0,end-1u,end,0,&id)==AUDIO_OK &&
        id.counter==end && id.group==end && id.sdu==end && id.group_start.coarse==0);
}
int main(void)
{
    encoded_maxima();updated_anchor();
    unsigned count=0;
    for(unsigned n=1;n<=5;n++)for(unsigned fragments=1;fragments<=3;fragments++)
        for(unsigned direction=0;direction<2;direction++)for(unsigned ft=1;ft<=3;ft++) {
            uint32_t bn=n*fragments;
            audio_iob_wire w={.group_interval=n*40u,.instant=AUDIO_RADIO_MASK-20u,
                .anchor_delay_us=8001,.reference_delay_us=2500,
                .first_period_us=5000,.second_period_us=5000,.first_pdu=32,.second_pdu=32,
                .first_sdu=fragments*32u-1u,.second_sdu=fragments*32u-1u,
                .first_new_packets=bn,.second_new_packets=bn,.first_flush=ft,.second_flush=ft};
            uint64_t groups[]={0,1,65535,65536,UINT32_MAX,UINT64_C(0x100000001)};
            for(unsigned o=0;o<3;o++)for(unsigned k=0;k<sizeof(groups)/sizeof(groups[0]);k++)
                for(uint8_t ordinal=0;ordinal<bn;ordinal++) {
                    uint64_t origin=o==0?0:o==1?17:UINT64_C(0x100000007),g=groups[k],base=origin+g*bn;
                    audio_iob_periodic_identity id;
                    assert(audio_iob_periodic_identify(&w,direction,origin,base,ordinal,&id)==AUDIO_OK);
                    assert(id.counter==base+ordinal && id.group==g && id.sdu==g*n+ordinal/fragments);
                    assert(id.ordinal==ordinal && id.fragment==ordinal%fragments && id.sdu_in_group==ordinal/fragments);
                    uint64_t start=(uint64_t)w.instant+g*n*40u;
                    uint64_t delivery=start*125u+8001u+(ft-1u)*n*5000u+(ordinal/fragments)*5000u;
                    assert(id.group_start.coarse==(start&AUDIO_RADIO_MASK) && !id.group_start.fine_us);
                    assert(id.delivery.coarse==((delivery/125u)&AUDIO_RADIO_MASK) && id.delivery.fine_us==delivery%125u);
                    ++count;
                }
            bad(&w,direction,0,0,(uint8_t)bn,AUDIO_E_DATA);
            audio_iob_periodic_identity id;uint64_t last=(UINT64_C(1)<<39)-bn;
            assert(audio_iob_periodic_identify(&w,direction,last,last,(uint8_t)(bn-1u),&id)==AUDIO_OK);
            if(bn>1)bad(&w,direction,last+1,last+1,0,AUDIO_E_DATA); /* WHOLE batch overflow */
            if(bn>1)bad(&w,direction,0,1,0,AUDIO_E_DATA);
            bad(&w,direction,1,0,0,AUDIO_E_STALE);
        }
    audio_iob_wire w={.group_interval=80,.first_sdu=320,.first_pdu=327,.first_period_us=10000,
        .first_flush=1,.first_new_packets=1};
    bad(&w,2,0,0,0,AUDIO_E_ARGUMENT);bad(&w,1,UINT64_C(1)<<39,0,0,AUDIO_E_ARGUMENT);
    bad(&w,1,0,UINT64_C(1)<<39,0,AUDIO_E_ARGUMENT);
    w.first_new_packets=2;bad(&w,1,0,0,0,AUDIO_E_UNSUPPORTED);w.first_new_packets=1;
    w.instant=AUDIO_RADIO_MASK+1u;bad(&w,1,0,0,0,AUDIO_E_DATA);w.instant=0;
    w.first_period_us=6000;bad(&w,1,0,0,0,AUDIO_E_UNSUPPORTED);
    assert(count==9720);
    printf("Periodic identity PASS:%u counter/group/SDU/delivery vectors, no native multi-SDU or timing proof\n",count);return 0;
}
