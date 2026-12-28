/* Private include of audio_pcm_endpoint.c. Only the serialized Host writes the
 * mapping, after the existing content and rolling-history gates. The first
 * in-window callback anchors (local SDU sequence - ramp) modulo 65536.
 * No assumption about remote DLI PSNs, initial group number or air time. */
#ifdef PCM_QUERY_RX_MAP
_Static_assert(sizeof(struct pcm_query_rx_map)==68,"bounded query receiver metadata");
static void query_rx_observe(uint16_t seq,uint32_t frame)
{
    if(endpoint.node!=2 || endpoint.format.sdu_bytes!=320 || endpoint.format.interval_us!=10000)return;
    struct pcm_query_rx_map *m=&endpoint.query_rx;
    uint16_t diff=(uint16_t)(seq-frame);
    if(m->high_plus_one && diff!=m->base) {
        if(!m->changes) {
            m->first_at=endpoint.received+1u;
#ifdef WS63_AUDIO_QUERY_RESTART
            m->first_at-=endpoint.query_rx_base;
#endif
            m->first_seq=seq;m->first_frame=(uint16_t)frame;
        }
        ++m->changes;
    }
    if(frame>=300u) { ++m->outside;return; }
    if(!m->high_plus_one)m->base=diff;
    uint32_t *word=&m->bits[frame/32u],bit=1u<<(frame%32u);
    if(*word&bit) { ++m->duplicates;return; }
    *word|=bit;
    if(frame<m->high_plus_one)++m->reordered;
    else m->high_plus_one=(uint16_t)(frame+1u);
}

#ifdef WS63_AUDIO_QUERY_RESTART
static void query_rx_line(const pcm_endpoint_state *e,const struct pcm_query_rx_map *m,
    uint32_t generation,audio_result fault,uint32_t received)
{
#else
static void query_rx_report(const pcm_endpoint_state *e,unsigned emitted)
{
    if(emitted || e->node!=2 || e->format.sdu_bytes!=320 || e->format.interval_us!=10000 || !e->trace_generation)return;
    const struct pcm_query_rx_map *m=&e->query_rx;
#endif
    const uint32_t *b=m->bits;
    /* 75 hex digits, bit zero at the right. A zero map has no base. at is one based. */
    osal_printk("[AUDIOPCM] QUERY_RX_MAP version=1 parent=%u session=%u generation=%u fault=%d rx=%u outside=%u dup=%u reorder=%u base=%u changes=%u at=%u seq=%u frame=%u map=%03x%08x%08x%08x%08x%08x%08x%08x%08x%08x irq=0\r\n",
#ifdef WS63_AUDIO_QUERY_RESTART
        e->parent_generation,e->session,generation,fault,received,
#else
        e->parent_generation,e->session,e->trace_generation,e->fault,e->received,
#endif
        m->outside,m->duplicates,m->reordered,(unsigned)m->base,
        m->changes,m->first_at,(unsigned)m->first_seq,(unsigned)m->first_frame,
        b[9],b[8],b[7],b[6],b[5],b[4],b[3],b[2],b[1],b[0]);
}
#else
#define query_rx_observe(seq,frame)
#define query_rx_report(e,emitted)
#endif
