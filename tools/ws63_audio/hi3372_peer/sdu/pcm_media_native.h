#ifndef HI3372_PCM_MEDIA_NATIVE_H
#define HI3372_PCM_MEDIA_NATIVE_H
#include "pcm_path.h"
#include <stddef.h>
struct native_pcm_sdu {
    uint16_t sequence, size;
    const uint8_t *pcm;
};
_Static_assert(offsetof(struct native_pcm_sdu, size) == 2, "native TX size");
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(offsetof(struct native_pcm_sdu, pcm) == 4, "native TX data");
_Static_assert(sizeof(struct native_pcm_sdu) == 8, "native TX request");
#endif
extern uint16_t sle_get_device_id_by_conn_id(uint16_t connection);
extern uint16_t gle_tx_icb_data_len_get(void);
extern uint8_t gle_tx_icb_data_num_get(void);
extern uint32_t sle_iso_send_data(uint8_t, uint8_t, const struct hi3372_pcm_member *,
                                  const struct native_pcm_sdu *);
#endif
