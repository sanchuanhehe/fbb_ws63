/* Only synthetic public event bodies. Transport ownership stays with the Host. */
#include "peer_member_events.h"
#include <assert.h>
#include <stdio.h>

hi3372_member_events hi3372_pcm_event_record;
#define rec hi3372_pcm_event_record
static const uint8_t label[36]={0,1,0,0xa2,0,8,0,0x28,[19]=1,[35]=1};
static const uint8_t up[35]={0,0,1,0,0xa2,0,0xb2,0xc,[33]=0x28};

static void start(void)
{
    memset(&rec,0,sizeof(rec));
    hi3372_event_cm(9,1,2,1,0);
    assert(rec.seen==FG_CM && rec.kdf==1 && rec.generation==9);
}
static void receive(unsigned type,const uint8_t *p,unsigned n)
{
    hi3372_member_event_locked(9,1,8,0xa2,type,p,n);
}
int main(void)
{
    start();
    receive(0x39,up,35);
    receive(2,label,36);
    assert(!rec.invalid && rec.seen==FG_CM);
    receive(0x61,label,36);
    receive(0x62,up,35);
    assert(rec.seen==7 && !rec.invalid && rec.member==0xa2 && rec.set==8);
    assert(!memcmp(rec.rows[0].body,label,36) && !memcmp(rec.rows[1].body,up,35) &&
           !rec.rows[1].body[35] && rec.rows[1].length==35 && rec.rows[0].type==0x61);
    receive(0x62,up,35);
    assert(rec.invalid==FG_ESTABLISHED);
    start();
    receive(0x62,up,35);
    assert(rec.invalid==FG_ESTABLISHED && rec.seen==FG_CM);
    for(unsigned n=0;n<=37;n++) {
        start();
        if(n!=36) {
            receive(0x61,label,n);
            assert(rec.invalid==FG_LABEL && !rec.rows[0].length);
        }
        start();
        receive(0x61,label,36);
        if(n!=35) {
            receive(0x62,up,n);
            assert(rec.invalid==FG_ESTABLISHED && !rec.rows[1].length);
        }
    }
    for(unsigned i=0;i<8;i++) {
        uint8_t body[36];
        memcpy(body,label,36);
        start();
        if(i<7)body[i==6?19:i]^=1;
        hi3372_member_event_locked(i==7?8:9,1,8,0xa2,0x61,body,36);
        assert(rec.invalid==FG_LABEL && rec.seen==FG_CM);
    }
    start();
    hi3372_event_cm(9,1,2,2,0);
    assert(rec.invalid==FG_CM && rec.kdf==1);
    memset(&rec,0,sizeof(rec));
    hi3372_event_cm(9,1,2,0,0);
    assert(rec.invalid==FG_CM && !rec.seen);
    puts("CM, member event shapes, order, stale owner and duplicate checks passed");
}
