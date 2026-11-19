#ifndef AUDIO_CONTROL_RADIO_ROLE_H
#define AUDIO_CONTROL_RADIO_ROLE_H
#include <stdint.h>
#include "sle_device_discovery.h"
/* Isolated application/radio-role experiment. Zero preserves the original
 * negotiable announcer; 1/2 request client G/T through the normal SDK only.
 * gt_negotiate is a separate API field and stays at the existing value 1. */
#ifndef WS63_AUDIO_PCM_CLIENT_RADIO_ROLE
#define WS63_AUDIO_PCM_CLIENT_RADIO_ROLE 0
#endif
#if WS63_AUDIO_PCM_CLIENT_RADIO_ROLE < 0 || WS63_AUDIO_PCM_CLIENT_RADIO_ROLE > 2
#error Unsupported client radio role experiment
#endif
static inline uint8_t audio_control_announce_role(void)
{
#if WS63_AUDIO_PCM_CLIENT_RADIO_ROLE == 1
    return SLE_ANNOUNCE_ROLE_T_NO_NEGO;
#elif WS63_AUDIO_PCM_CLIENT_RADIO_ROLE == 2
    return SLE_ANNOUNCE_ROLE_G_NO_NEGO;
#else
    return SLE_ANNOUNCE_ROLE_T_CAN_NEGO;
#endif
}
static inline uint8_t audio_control_expected_role(unsigned node)
{
#if WS63_AUDIO_PCM_CLIENT_RADIO_ROLE
    return (uint8_t)((WS63_AUDIO_PCM_CLIENT_RADIO_ROLE-1) ^ (node==2));
#else
    (void)node;
    return UINT8_MAX; /* No requested-role claim for the original baseline. */
#endif
}
#endif
