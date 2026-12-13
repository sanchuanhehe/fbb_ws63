/* GROUP_INSTALL diagnostic only. The publisher is the socmn2 clock driver.
 * Read the SDK object, never a captured RAM address or the mutable HAL cache. */
#ifndef HI3372_PEER_MEDIA_RATE_H
#define HI3372_PEER_MEDIA_RATE_H
#include "share_record_message.h"
#include <stddef.h>

typedef struct {
    uint32_t magic,hz,finished;
} hi3372_rate_read;
_Static_assert(offsetof(share_record_msg_ctrl,calibrated_32K_info)==4 &&
               offsetof(calibrated_32K_info_t,is_finished)==4 &&
               sizeof(((calibrated_32K_info_t *)0)->is_finished)==1,"SDK clock publication layout");

static inline hi3372_rate_read published_rate(void)
{
    const volatile share_record_msg_ctrl *ctrl=share_record_message_get_ctrl();
    if(!ctrl)return (hi3372_rate_read){0};
    const volatile calibrated_32K_info_t *rate=&ctrl->calibrated_32K_info;
    hi3372_rate_read v;
    v.magic=ctrl->magic;
    /* Read the representation so a corrupt non-canonical bool is rejected. */
    v.finished=*(const volatile unsigned char *)&rate->is_finished;
    __atomic_thread_fence(__ATOMIC_ACQUIRE);
    v.hz=rate->calibrated_freq;
    return v;
}
#endif
