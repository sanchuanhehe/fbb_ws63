#include "audio_media_loss_probe.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static unsigned irq,arms,reports;static long tid=15;
int osal_in_interrupt(void) { return (int)irq; }
long osal_get_current_tid(void) { return tid; }
int osal_printk(const char *fmt,...)
{
    assert(!irq && tid==15);
    va_list ap;va_start(ap,fmt);
    if(strstr(fmt,"MEDIA_LOSS_ARM")) {
        assert(va_arg(ap,unsigned)==2 && va_arg(ap,unsigned)==3 && va_arg(ap,unsigned)==20);
        assert(va_arg(ap,unsigned long long)==200000 && va_arg(ap,unsigned long long)==1700000);++arms;
    } else {
        assert(strstr(fmt,"MEDIA_LOSS_FAULT"));
        assert(va_arg(ap,unsigned)==2 && va_arg(ap,unsigned)==3 && va_arg(ap,int)==AUDIO_E_TIMEOUT);
        assert(va_arg(ap,unsigned)==100);++reports;
    }
    va_end(ap);return 0;
}
int main(void)
{
    irq=1;audio_media_loss_probe_accepted(2,3,1);assert(!audio_media_loss_probe_drop(2,3,1));irq=0;
    assert(!audio_media_loss_probe_drop(2,3,0));
    for(unsigned i=1;i<=19;i++) {
        audio_media_loss_probe_accepted(2,3,i*10000u);assert(!audio_media_loss_probe_drop(2,3,i*10000u));
    }
    assert(!arms);audio_media_loss_probe_accepted(2,3,200000);assert(arms==1);
    assert(!audio_media_loss_probe_drop(2,3,199999));
    tid=16;assert(!audio_media_loss_probe_drop(2,3,210000));tid=15;
    for(unsigned i=1;i<=100;i++)assert(audio_media_loss_probe_drop(2,3,200000u+i*10000u));
    assert(!audio_media_loss_probe_drop(2,3,210000)); /* time regression */
    assert(!audio_media_loss_probe_drop(3,3,1200000));assert(!audio_media_loss_probe_drop(2,4,1200000));
    audio_media_loss_probe_report(3,3,AUDIO_E_TIMEOUT,1201000);assert(!reports);
    audio_media_loss_probe_report(2,3,AUDIO_E_TIMEOUT,1201000);assert(reports==1);
    audio_media_loss_probe_report(2,3,AUDIO_E_TIMEOUT,1202000);assert(reports==1);
    assert(!audio_media_loss_probe_drop(2,3,1700000));
    for(unsigned i=0;i<40;i++)audio_media_loss_probe_accepted(3,4,1800000u+i*10000u);
    assert(arms==1 && !audio_media_loss_probe_drop(3,4,2000000));
    puts("media loss fixture: one-shot, owner/generation/time gates PASS; model only");return 0;
}
