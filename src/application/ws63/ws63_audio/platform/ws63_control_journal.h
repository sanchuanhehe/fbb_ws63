#ifndef WS63_CONTROL_JOURNAL_H
#define WS63_CONTROL_JOURNAL_H
#include "ws63_audio.h"
/* Private task-owned observation, never transport ownership or PCM storage.
 * Two-stream fixture:8 completion events+16 phase samples+up to16 normal
 * START/STOP wire/local records, with8 spare. Saturation invalidates evidence
 * without blocking media. A new parent cannot discard unflushed records. */
#ifdef WS63_AUDIO_PCM_GFSK2M_STOP_JOURNAL
#if WS63_AUDIO_PCM_GFSK2M_AC1 != 2 || !defined(WS63_AUDIO_PCM_GFSK2M_DIAG)
#error "STOP-only journal needs the protected GFSK2M AC1 responder"
#endif
/* One incoming STOP request and its accepted SSAP response. */
#define WS63_CONTROL_JOURNAL_CAPACITY 2u
#else
#define WS63_CONTROL_JOURNAL_CAPACITY 48u
#endif
typedef enum { WS63_CONTROL_EVENT,WS63_CONTROL_STACK,WS63_CONTROL_LOCAL,
    WS63_CONTROL_REMOTE_CALL,WS63_CONTROL_REMOTE_REPLY,
    WS63_CONTROL_MEDIA_REQUEST,WS63_CONTROL_MEDIA_REPLY,WS63_CONTROL_IMMEDIATE } ws63_control_kind;
typedef struct { uint32_t phase,point,tid,size,peak,current,overflow; } ws63_control_stack;
audio_result ws63_control_journal_begin(audio_context *,uint32_t parent,uint32_t generation);
audio_result ws63_control_journal_event(uint32_t parent,const audio_event *);
audio_result ws63_control_journal_stack(const ws63_control_stack *);
/* Copied real START/STOP request/response bytes only (at most6 each).
 * LOCAL has request+response; others use the first byte array. */
audio_result ws63_control_journal_wire(ws63_control_kind,uint32_t parent,uint32_t generation,uint16_t handle,
    uint32_t epoch,uint8_t opcode,uint8_t error,const uint8_t *,uint16_t,
    const uint8_t *,uint16_t);
audio_result ws63_control_journal_immediate(uint32_t,uint32_t,uint16_t,uint8_t,uint8_t,uint8_t,uint8_t,
    const uint8_t *,uint16_t,const uint8_t *,uint16_t);
/* Actual same-task core DISCONNECTED, media/control-local-idle and quiescent timer
 * required. No callbacks, resets, cancellation, resource freeing or replay of
 * protocol operations. At most one header / one copied record / END per call;
 * BUSY during progress lets the ordinary Host poll run before the next batch.
 * Not a time bound on printk or RF acknowledgment. Values retained. */
audio_result ws63_control_journal_flush(uint32_t parent);
#endif
