#include "ws63_pcm_layout.h"
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static unsigned irq,depth,printed;
static char logbuf[8192];
static size_t used;
static unsigned interleave,injected;
unsigned osal_irq_lock(void) { return depth++; }
void osal_irq_restore(unsigned k) { assert(depth==k+1);depth=k; }
int osal_in_interrupt(void) { return (int)irq; }
int osal_printk(const char *fmt,...)
{
    assert(!irq && !depth);++printed;
    size_t start=used;
    va_list ap;va_start(ap,fmt);int n=vsnprintf(logbuf+used,sizeof(logbuf)-used,fmt,ap);va_end(ap);
    assert(n>=0 && (size_t)n<sizeof(logbuf)-used);used+=(size_t)n;
    if(interleave && strstr(logbuf+start,"_DATA ")) {
        /* External output may run BETWEEN printk calls. The complete bounded
         * record must already have been submitted in this one call. */
        assert(strstr(logbuf+start," irq=0\r\n"));
        if(!injected++) {
            const char foreign[]="xo update temp:3,diff:0,xo:0x3083c\r\n";
            assert(sizeof(foreign)<sizeof(logbuf)-used);memcpy(logbuf+used,foreign,sizeof(foreign));used+=sizeof(foreign)-1u;
            unsigned before=printed;ws63_pcm_layout_report();assert(before==printed);
        }
    }
    return n;
}
int main(int argc,char **argv)
{
    assert(argc==2);
    interleave=!strcmp(argv[1],"interleave");
    int pattern=!strcmp(argv[1],"pattern");
    ws63_pcm_layout_meta m={.generation=7,.length=1,.raw_length=65535,.handle=3};
    uint8_t tiny[1]={0x63},large[648];memset(large,0x5a,sizeof(large));
    if(pattern)for(unsigned i=0;i<sizeof(large);i++)large[i]=(uint8_t)i;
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
    if(pattern) {
        assert(strstr(logbuf,"kind=1 offset=0 hex=000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f irq=0"));
        assert(strstr(logbuf,"offset=640 hex=8081828384858687 irq=0"));
    } else assert(strstr(logbuf,available==641?"offset=640 hex=5a irq=0":"offset=640 hex=5a5a5a5a5a5a5a5a irq=0"));
    unsigned saved=printed;ws63_pcm_layout_report();ws63_pcm_layout_capture(1,&m,large,available);
    assert(printed==saved);puts("Bounded immutable native PCM capture: host only");return 0;
}
