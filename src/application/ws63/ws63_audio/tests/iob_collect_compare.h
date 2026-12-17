#ifndef WS63_TEST_IOB_COLLECT_COMPARE_H
#define WS63_TEST_IOB_COLLECT_COMPARE_H
#include "audio_iob_collect.h"
#include <assert.h>

static void equal_projection(const audio_radio_task_window *a,const audio_radio_task_window *b)
{
    assert(a->earliest_us==b->earliest_us && a->latest_us==b->latest_us &&
           a->delta_us==b->delta_us && a->model_margin_us==b->model_margin_us);
}
/* Compare every semantic field on success. Only absence of mutation on
 * rejection is a byte representation guarantee, including ABI padding. */
static void same_window(const audio_iob_collect_window *a,const audio_iob_collect_window *b)
{
    assert(a->counter==b->counter && a->group_start.coarse==b->group_start.coarse &&
           a->group_start.fine_us==b->group_start.fine_us &&
           a->after_us==b->after_us && a->through_us==b->through_us);
    equal_projection(&a->group,&b->group);
    equal_projection(&a->opening,&b->opening);
    equal_projection(&a->next_opening,&b->next_opening);
}
#endif
