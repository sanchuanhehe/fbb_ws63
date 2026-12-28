/* Diagnostic first-window source phase. One AS task owns the entire record.
 * A valid edge refers to two reads of a public START count, never to RF.
 * No write to the Controller, no access to the private clock latch. */
#if HI3372_FIRST_PHASE != 1 || HI3372_FT2_SYNC64 != 1 || HI3372_FT2_SED != 1 || \
    HI3372_RESTART_SLOTS != 1 || HI3372_MEDIA_RESTART != 1 || HI3372_RESTART_QUEUE != 1
#error "first phase needs the protected retained FT2 P0 profile"
#endif
enum { PHASE_PROBE_US=4000, PHASE_LIMIT_US=10000+PHASE_PROBE_US };
typedef struct {
    uint32_t event,scheduled,window;
    uint16_t starts,ends;
} phase_edge;
typedef struct {
    uint64_t begin,end;
    phase_edge value;
} phase_sample;
typedef struct {
    uint32_t event,group,target;
    uint16_t starts,ends,heads;
    uint8_t depth,valid;
} phase_queue;
typedef struct {
    uint64_t generated,submit,returned,end,last_consume;
    uint32_t n,accepted;
    phase_queue pre,post;
} phase_point;
static struct {
    uint32_t magic,generation,status,attempts;
    uint64_t entered;
    uint16_t conn,member,skips,pad;
    phase_sample old,next;
    phase_point points[5];
} phase1 __asm__("hi3372_first_phase") __attribute__((used));
_Static_assert(sizeof(phase1)==536 && PERIOD_US==10000 && FRAMES==300 && RX_LEAD_US==400000,
               "PH01 profile");

static void phase_edge_read(uint32_t m,phase_edge *x)
{
    x->event=BMIC_U32(m+92);
    x->scheduled=BMIC_U32(m+124);
    x->window=BMIC_U32(m+148);
    uint32_t counts=BMIC_U32(m+196);
    x->starts=(uint16_t)counts;
    x->ends=(uint16_t)(counts>>16);
}

/* Capture one positive edge in the initial, non-reset statistics segment.
 * In particular, a single observation inside an event is not an edge.
 * Keep the sink running, and leave its absolute deadlines alone. */
static __attribute__((noinline)) bool first_phase_origin(uint32_t gen,uint16_t conn,uint64_t *base)
{
    if(osal_in_interrupt() || first_stop_epoch || phase1.magic)return false;
    phase1.magic=0x31304850u;
    phase1.status=1;
    phase1.generation=gen;
    phase1.conn=conn;
    phase1.member=(uint16_t)stats.member;
    phase1.entered=*base;
    if(!*base || *base>UINT64_MAX-PHASE_LIMIT_US || !gen || gen!=stats.generation ||
       conn!=1 || stats.conn!=conn || !stats.linked || !stats.bound || !stats.reply ||
       stats.streaming!=BOTH || stats.member!=0xa2 || proof.member!=stats.member ||
       proof.set!=8 || proof.slot || lead.magic || stats.generated || stats.accepted ||
       !current(gen,conn))return false;
    uint32_t m=BMIC_U32(0xfe74),g=BMIC_U32(0x10314);
    phase_sample *a=&phase1.old,*b=&phase1.next;
    phase_edge *x=&a->value,*y=&b->value;
    uint64_t last=*base;
    for(unsigned poll=0;poll<16;poll++) {
        uint64_t now=hi3372_media_now_us();
        phase1.status=2;
        if(now<last || now-*base>=PHASE_LIMIT_US || !current(gen,conn) ||
           consume(now,false)==SINK_OWNER_LOST || !install_owner(m,g))return false;
        phase1.attempts++;
        phase_edge repeat;
        b->begin=hi3372_media_now_us();
        phase_edge_read(m,y);
        phase_edge_read(m,&repeat);
        if(!install_owner(m,g) || !current(gen,conn))return false;
        last=b->end=hi3372_media_now_us();
        if(b->begin<now || last<=b->begin || last-b->begin>=2000u || last-*base>PHASE_LIMIT_US)
            return false;
        phase1.status=3;
        if(memcmp(y,&repeat,sizeof(repeat)) || y->ends!=y->event) {
            ++phase1.skips;
            continue;
        }
        if(!y->event || y->event>=65534u || y->starts<y->ends || y->starts>y->ends+1u ||
           BMIC_U32(m+200) || BMIC_U16(m+204) || BMIC_U8(m+426) || BMIC_U16(m+178) ||
           BMIC_U8(m+369) || !install_owner(m,g) ||
           !y->window || y->window>=1u<<30 || y->scheduled>=1u<<30 ||
           ((y->window+80u*y->event-y->scheduled)&0x3fffffffu)>=80u)return false;
        if(a->begin) {
            phase1.status=4;
            if(x->window!=y->window || y->event<x->event || y->event-x->event>2u ||
               y->scheduled!=((x->scheduled+80u*(y->event-x->event))&0x3fffffffu) ||
               y->starts<x->starts || y->starts>x->starts+1u)return false;
            if(y->starts!=x->starts) {
                if(last-a->begin>PHASE_PROBE_US)return false;
                phase1.status=5;
                *base=last;
                return true;
            }
        }
        *a=*b;
        if(poll<15)osal_msleep(1);
    }
    phase1.status=6;
    return false;
}

/* Do not block, wait or retry inside the media loop. Group and member advance
 * through different callbacks. Never turn a pre-submit read into a PSN. */
static void phase_queue_read(uint32_t m,uint32_t g,phase_queue *x)
{
    x->event=BMIC_U32(m+92);
    x->group=BMIC_U32(g+44);
    x->target=BMIC_U32(m+376);
    uint32_t c=BMIC_U32(m+196);
    x->starts=(uint16_t)c;
    x->ends=(uint16_t)(c>>16);
    x->heads=BMIC_U16(m+178);
    x->depth=BMIC_U8(m+369);
    x->valid=0;
}
static __attribute__((noinline)) void phase_snapshot(phase_queue *out)
{
    uint32_t m=BMIC_U32(0xfe74),g=BMIC_U32(0x10314);
    if(!install_owner(m,g))return;
    phase_queue first;
    phase_queue_read(m,g,&first);
    phase_queue_read(m,g,out);
    if(install_owner(m,g) && !memcmp(out,&first,sizeof(first)))out->valid=1;
}
static phase_point *phase_before(unsigned n,uint64_t generated)
{
    if(first_stop_epoch || phase1.status!=5)return NULL;
    unsigned k=n==1?0:n==9?1:n==250?2:n==270?3:n==290?4:5;
    if(k==5)return NULL;
    phase_point *p=&phase1.points[k];
    p->n=n;
    p->generated=generated;
    p->last_consume=stats.last_consume;
    phase_snapshot(&p->pre);
    p->submit=hi3372_media_now_us();
    return p;
}
