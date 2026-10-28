#ifndef AUDIO_IOB_AIRTIME_H
#define AUDIO_IOB_AIRTIME_H
#include "audio_iob_plan.h"
/* Standard V2.2.0 GFSK type1/A3 PHY airtime (ceil to us). storage_bytes must
 * include ALL PHY data bytes and MIC, i.e. protocol headers if carried in the
 * PHY data. No extra private/test/SDU header is silently added. CRC is appended
 * separately. This is a STANDARD calculation, not verified WS63 PHY mapping,
 * native queue capacity, authenticated security or scheduler admission.
 * Supports GFSK bandwidth1/2/4MHz, no pilots, CRC24/32, zero/4byte MIC.
 * Unicast feedback is carried in the40bit A3 control; reverse frame airtime is
 * calculated separately by the plan. Gaps/slot rounding belong to the plan.
 * Null user only; non-null is rejected to prevent implicit profile overrides.
 * Output unchanged on failure. */
audio_result audio_iob_gfsk_airtime(void *user,const audio_iob_direction *direction,uint32_t *us);
#endif
