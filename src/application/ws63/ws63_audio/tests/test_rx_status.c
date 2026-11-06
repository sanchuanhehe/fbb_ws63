#include "ws63_rx_status.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>
static void distribution_and_capacity(void)
{
    ws63_rx_status s={0};s.summary.generation=9;
    for(unsigned i=0;i<100;i++)ws63_rx_status_record(&s,0x8080);
    ws63_rx_status_record(&s,0x8081);ws63_rx_status_record(&s,0xc081);
    ws63_rx_status_record(&s,0x8088);ws63_rx_status_record(&s,0xa086);
    ws63_rx_status_record(&s,0);ws63_rx_status_record(&s,8);
    assert(s.summary.descriptors==106 && s.summary.errors==6 && s.summary.missing_done==2);
    assert(s.summary.used==5 && !s.summary.overflow && !s.summary.saturated);
    assert(s.bins[0].signature==0x8001 && s.bins[0].count==2 && s.bins[1].signature==0x8008);
    assert(s.bins[2].signature==0xa006 && s.bins[3].signature==0 && s.bins[4].signature==8);
    ws63_rx_status_record(&s,0x8002);ws63_rx_status_record(&s,0x8004);ws63_rx_status_record(&s,0x8010);
    assert(s.summary.used==8);ws63_rx_status_record(&s,0x8020);ws63_rx_status_record(&s,0x8020);
    ws63_rx_status_record(&s,0x8081);
    assert(s.summary.errors==12 && s.summary.overflow==2 && s.bins[0].count==3);
    uint32_t sum=s.summary.overflow;for(unsigned i=0;i<s.summary.used;i++){sum+=s.bins[i].count;assert(!s.bins[i].reserved);}
    assert(sum==s.summary.errors);
}
static void saturation_and_fixed_work(void)
{
    ws63_rx_status s={0};s.summary.descriptors=UINT32_MAX-1;
    ws63_rx_status_record(&s,0x8080);assert(s.summary.descriptors==UINT32_MAX && !s.summary.saturated);
    ws63_rx_status before=s;ws63_rx_status_record(&s,0x8081);
    assert(s.summary.saturated && s.summary.descriptors==UINT32_MAX && !s.summary.errors && !s.summary.used);
    before.summary.saturated=1;assert(!memcmp(&s,&before,sizeof(s)));
    s=(ws63_rx_status){0};s.summary.used=UINT32_MAX;ws63_rx_status_record(&s,0);
    assert(s.summary.saturated && !s.summary.descriptors);
    assert(sizeof(ws63_rx_status)==92 && sizeof(ws63_rx_status_bin)==8);
}
int main(void)
{ distribution_and_capacity();saturation_and_fixed_work();puts("Bounded native RX signature accounting PASS; no hardware bit meaning or acceptance claim");return 0; }
