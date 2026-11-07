#ifdef WS63_AUDIO_IOB_PARAMETER_TIMING
#include "ws63_parameter_timing.h"
#include <stdint.h>
void ws63_parameter_timing_record(ws63_parameter_timing *t,unsigned stage,
    const ws63_parameter_time_sample *sample,uint64_t after,audio_result result)
{
    if(!t)return;
    if(stage>=WS63_PARAMETER_TIME_STAGES || !sample || sample->media>3) {
        if(t->invalid_stage!=UINT32_MAX)++t->invalid_stage;
        return;
    }
    ws63_parameter_time_bucket *b=&t->bucket[stage][!!sample->media];
    if(b->calls==UINT32_MAX){b->saturated=1;return;}
    ++b->calls;
    if(!sample->before_us || after<sample->before_us) {++b->invalid;return;}
    uint64_t elapsed=after-sample->before_us;
    if(elapsed>UINT64_MAX-b->total_us){b->saturated=1;++b->invalid;return;}
    if(!b->valid || elapsed>b->maximum.after_us-b->maximum.before_us) {
        b->maximum=*sample;b->maximum.after_us=after;b->maximum.result=result;
    }
    if(!b->valid || elapsed<b->minimum_us)b->minimum_us=elapsed;
    b->total_us+=elapsed;++b->valid;
}
#endif
