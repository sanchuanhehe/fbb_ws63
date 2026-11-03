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

/* Standard frame type2 calculation, explicitly separate from native MCS
 * encodings. Supports standard MCS5/6/7 (QPSK) and9/10/11 (8PSK), whose
 * rates5/8,3/4,7/8 have complete Kcb rows in V2.2 table24. Other MCS values
 * remain unsupported, including rate1: no guessed bypass/segmentation.
 * pilot0/1/2=every4/8/16 data symbols;3=no data pilots. Nonempty PHY data
 * only, same explicit storage/MIC contract as GFSK. No gap/slot/parent budget.
 * Section6.9.1.2 can produce an index outside published table20 for arbitrary
 * bit lengths. All admitted byte-aligned data+CRC lengths are checked in
 * tests; keep the guard and never extrapolate a table row.
 * This does not widen WS63 capability or install any native field. */
typedef struct { uint32_t version; uint8_t standard_mcs; } audio_iob_psk2_mode;
typedef struct {
    uint32_t input_bits, coded_bits, data_symbols, data_pilots;
    uint32_t total_symbols, quarter_us, rounded_us;
    uint16_t blocks[5]; /*1024,512,256,128,64*/
    uint8_t control_pilots, bits_per_symbol;
} audio_iob_psk2_measurement;
audio_result audio_iob_psk2_measure(const audio_iob_psk2_mode *,
    const audio_iob_direction *,audio_iob_psk2_measurement *);
/* user must point to an immutable version1 audio_iob_psk2_mode for this query.
 * Output unchanged on any failure; no allocation, MMIO, clock or mutation. */
audio_result audio_iob_psk2_airtime(void *user,const audio_iob_direction *,uint32_t *us);
#endif
