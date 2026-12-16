#ifndef AUDIO_IOB_COLLECT_INTERNAL_H
#define AUDIO_IOB_COLLECT_INTERNAL_H
/* Writes private candidate storage, which must be discarded on failure.
 * Only pass &out->next_opening after the immediately preceding candidate
 * succeeded in this receipt search with the same immutable wire, direction,
 * origin, sample, generation, now and limits. This also reuses the static
 * one-SDU check. At the negotiated transition pass NULL for the new axis.
 * Public results are committed separately. */
audio_result audio_iob_collect_project_origin(const audio_iob_wire *,unsigned first,uint64_t origin,
    const audio_radio_task_sample *,uint32_t generation,uint64_t now,const audio_radio_task_limits *,
    uint64_t counter,uint32_t setup,const audio_radio_task_window *opening,audio_iob_collect_window *);
/* Private shared receipt classification; no alternate timing calculator. */
static inline int receipt_alias(const void *a,size_t an,const void *b,size_t bn)
{
    uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return an>UINTPTR_MAX-x || bn>UINTPTR_MAX-y || (x<y+bn && y<x+an);
}
static inline audio_result receipt_validate(const audio_iob_sdu_receipt *r,uint64_t now,
    const audio_radio_task_sample *s,const audio_radio_task_limits *l,const audio_iob_collect_window *out)
{
    if(!r || !s || !l || !out || !r->before_us || r->after_us<r->before_us || r->after_us>now ||
       receipt_alias(r,sizeof(*r),out,sizeof(*out)) || receipt_alias(s,sizeof(*s),out,sizeof(*out)) ||
       receipt_alias(l,sizeof(*l),out,sizeof(*out)))return AUDIO_E_ARGUMENT;
    return AUDIO_OK;
}
/* STALE here means this candidate is older than the receipt; only then may
 * the caller examine the next candidate. Exact next-opening belongs to the
 * previous interval; uncertainty cannot be rounded into either group. */
static inline audio_result receipt_candidate(const audio_iob_sdu_receipt *r,const audio_iob_collect_window *v)
{
    if(r->before_us<=v->after_us)return AUDIO_E_BUSY;
    if(r->before_us>v->next_opening.latest_us)return AUDIO_E_STALE;
    if(r->after_us>v->next_opening.earliest_us)return AUDIO_E_BUSY;
    return AUDIO_OK;
}
#endif
