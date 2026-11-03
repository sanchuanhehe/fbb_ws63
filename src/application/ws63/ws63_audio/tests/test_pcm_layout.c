#include "ws63_pcm_layout.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static unsigned irq,depth,printed;
static char logbuf[8192];
static size_t used;
unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned k) { assert(depth==k+1);depth=k; }
int osal_in_interrupt(void) { return (int)irq; }
int osal_printk(const char *fmt,...)
{
    assert(!irq && !depth);++printed;
    va_list ap;va_start(ap,fmt);int n=vsnprintf(logbuf+used,sizeof(logbuf)-used,fmt,ap);va_end(ap);
    assert(n>=0 && (size_t)n<sizeof(logbuf)-used);used+=(size_t)n;return n;
}
int main(int argc,char **argv)
{
    assert(argc==2);
    ws63_pcm_layout_meta m={.generation=7,.length=1,.raw_length=65535,.handle=3};
    uint8_t tiny[1]={0x63},large[648];memset(large,0x5a,sizeof(large));
    if(!strcmp(argv[1],"missing")) {
        ws63_pcm_layout_report();assert(strstr(logbuf,"tx=0 rx=0"));
        ws63_pcm_layout_capture(0,&m,tiny,1);ws63_pcm_layout_report();
        assert(!strstr(logbuf,"PCM_LAYOUT kind="));return 0;
    }
    irq=1;
    ws63_pcm_layout_capture(2,&m,tiny,1);
    ws63_pcm_layout_capture(0,NULL,tiny,1);ws63_pcm_layout_capture(0,&m,NULL,1);
    ws63_pcm_layout_capture(0,&m,tiny,0);
    m.generation=0;ws63_pcm_layout_capture(0,&m,tiny,1);m.generation=7;
    m.length=0;ws63_pcm_layout_capture(0,&m,tiny,1);
    m.length=641;ws63_pcm_layout_capture(0,&m,large,sizeof(large));
    m.length=1;ws63_pcm_layout_capture(0,&m,tiny,1);tiny[0]=0xff;
    /* Repeat attempts, even another identity, cannot replace the first copy. */
    m.generation=8;for(unsigned i=0;i<100;i++)ws63_pcm_layout_capture(0,&m,tiny,1);
    m.length=640;m.raw_length=644;
    size_t available=!strcmp(argv[1],"edge")?641u:sizeof(large);
    ws63_pcm_layout_capture(1,&m,large,available);memset(large,0xff,sizeof(large));
    ws63_pcm_layout_report();assert(!printed);irq=0;
    ws63_pcm_layout_report();assert(strstr(logbuf,"tx=1 rx=1"));
    assert(strstr(logbuf,"generation=7") && strstr(logbuf,"raw=65535 length=1 extent=1"));
    assert(strstr(logbuf,"kind=0 offset=0 hex=63 irq=0"));
    assert(strstr(logbuf,available==641?"length=640 extent=641":"length=640 extent=648"));
    assert(strstr(logbuf,available==641?"offset=640 hex=5a irq=0":"offset=640 hex=5a5a5a5a5a5a5a5a irq=0"));
    unsigned saved=printed;ws63_pcm_layout_report();ws63_pcm_layout_capture(1,&m,large,available);
    assert(printed==saved);puts("Bounded immutable native PCM capture: host only");return 0;
}
