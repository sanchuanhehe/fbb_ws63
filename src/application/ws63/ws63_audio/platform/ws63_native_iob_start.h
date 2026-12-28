#ifndef WS63_NATIVE_IOB_START_H
#define WS63_NATIVE_IOB_START_H
#include "ws63_native_iob_config.h"
#include "ws63_native_llcp.h"
#include "audio_iob_plan.h"

/* Private M1 integration candidate, not a public capability advertisement.
 * Native profile: G first, shared PID/CRC24, catalog-resolved symmetric
 * GFSK1M, GFSK2M, PSK4M/MCS10 or isolated stock T FT2/2M/MCS6,125us gaps,
 * periodic SDUs, one new packet/flush1. T acquisition advances500us; the full
 * front guard precedes that actual reservation. Accounting is conservative;
 * actual native SDU/PDU adaptation and RF admission still require validation.
 * Compile-time service selection is NOT the installed PHY authority: translate
 * resolves the accepted fields through the same bounded catalog oracle used
 * by proposal geometry. Peer/MCS association and normal negotiation remain
 * necessary; this adds no advertised/automatic/runtime-change capability.
 * No allocation, hardware access or state mutation in translate(). */
typedef struct {
    uint32_t legacy[20]; /* aligned80byte input, NOT standard LLCP bytes */
    ws63_native_iob_config config;
    audio_iob_plan plan;
    uint32_t phase_us;
} ws63_native_iob_start_plan;
audio_result ws63_native_iob_translate(const audio_iob_wire *wire,
    const ws63_iob_parent *parent,uint64_t now_us,ws63_native_iob_start_plan *out);

/* Same validated translation with an explicit private secure transaction.
 * Nonzero epochs are accepted only by the secure experimental build. No key
 * lookup, mutation or scheduling in this pure function; installation rechecks. */
audio_result ws63_native_iob_translate_owned(const audio_iob_wire *,
    const ws63_iob_parent *,uint64_t now_us,uint32_t crypto_epoch,ws63_native_iob_start_plan *);
audio_result ws63_native_iob_start_owned(const audio_iob_wire *,
    const ws63_iob_parent *,uint32_t crypto_epoch,ws63_native_iob_build *);
/* One owning caller workspace for the actual translated/first-map-bound plan.
 * No second independent plan or post-publication map substitution. The caller
 * retains this plan through success/retained failure and native retirement. */
audio_result ws63_native_iob_start_into(const audio_iob_wire *,const ws63_iob_parent *,
    uint32_t crypto_epoch,ws63_native_iob_start_plan *,ws63_native_iob_build *);

/* Owner-task only, requires native RX init and an already bound parent.
 * Installs map and RX binding BEFORE scheduling. Revalidates parent/reference,
 * polls the radio coarse latch at most256 times under IRQ exclusion and keeps
 * at least10ms lead before /1ms after publication. Output is construction only;
 * wait for real valid observation and protocol state before declaring ready.
 * Retained means fault with possible scheduler references: do not free/reuse.
 * Active parent map changes and native stop completion remain lifecycle work. */
audio_result ws63_native_iob_start_negotiated(const audio_iob_wire *wire,
    const ws63_iob_parent *parent,ws63_native_iob_build *out);
#endif
