#ifndef HI3372_PEER_SOURCE_IDENTITY_H
#define HI3372_PEER_SOURCE_IDENTITY_H
#include <stdbool.h>
#include <stdint.h>

bool hi3372_source_identity_start(void);
void hi3372_source_identity_up_locked(uint32_t generation,uint16_t conn);
void hi3372_source_identity_down_locked(void);
/* Keeps the verified one-shot parent available for the reverse SSAP read. */
void hi3372_source_identity_wait(void);
uint8_t hi3372_source_identity_observed(uint32_t generation,uint16_t conn);
#ifdef HI3372_PEER_CONTROL
/* Implemented by the connection owner. Caller holds its IRQ lock. */
bool hi3372_control_authorized_locked(uint32_t generation,uint16_t conn);
/* Read the real server-assigned handles for this authenticated parent.
 * Caller holds the connection lock. On failure both outputs are unchanged. */
bool hi3372_control_handles_locked(uint32_t generation,uint16_t conn,uint16_t *method,uint16_t ap[2]);
#ifdef HI3372_NATIVE_MEDIA
/* One fixed SYSTICK scale for this one-shot authenticated media owner. */
uint64_t hi3372_media_now_us(void);
/* Caller holds the CM lock. A reverse operation excludes another START. */
bool hi3372_control_media_pristine_locked(uint32_t gen,uint16_t conn);
/* Still under the CM lock, immediately before publishing forward START.
 * The reverse request may arrive during the SDK call, before its response. */
bool hi3372_control_media_start_locked(uint32_t gen,uint16_t conn,uint64_t now,bool fresh);
#ifdef HI3372_MEDIA_RESTART
/* Once, under the same lock, after both STOPs and path/owner revalidation.
 * Publish immediately before the retained-channel START. No retry. */
bool hi3372_control_media_restart_locked(uint32_t gen,uint16_t conn,uint64_t now);
#endif
typedef struct {
    uint32_t generation,token;
    uint16_t conn,method,request_id;
    uint8_t length,body[4];
} hi3372_media_request;

/* One authenticated parent per boot. Arm before OPEN. The timeout starts
 * at each individual request and is enforced by the application task at
 * take/finish. The task must poll within the budget, then cancel on exit. */
bool hi3372_control_media_arm(uint32_t generation,uint16_t conn,uint32_t timeout_ms);
bool hi3372_control_media_take(uint32_t generation,uint16_t conn,hi3372_media_request *out);
/* The task checks actual path/stream state and performs the action first.
 * True means the SDK accepted the corresponding reply (including a refusal
 * for action_ok=false). Never infer execution, reception or safe teardown. */
bool hi3372_control_media_finish(const hi3372_media_request *request,bool action_ok);
bool hi3372_control_media_cancel(uint32_t generation,uint16_t conn);
/* Read-only under the connection IRQ lock. The one-shot reverse START
 * completed locally and no request or SDK response is still borrowed. */
bool hi3372_control_media_fault_closed_locked(uint32_t gen,uint16_t conn);
#endif
#endif
#endif
