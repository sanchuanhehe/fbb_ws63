#ifndef HI3372_PCM_PATH_NATIVE_H
#define HI3372_PCM_PATH_NATIVE_H
#include "pcm_path.h"
#include <stddef.h>

struct native_path_config {
    uint8_t direction, path_id;
    uint8_t reserved[2], format;
    uint16_t company, vendor;
    uint32_t delay_us;
    uint8_t config_bytes;
    const uint8_t *config;
};

_Static_assert(offsetof(struct hi3372_pcm_member, member) == 2, "native member ABI");
_Static_assert(offsetof(struct native_path_config, format) == 4, "format ABI");
_Static_assert(offsetof(struct native_path_config, company) == 6, "company ABI");
_Static_assert(offsetof(struct native_path_config, vendor) == 8, "vendor ABI");
_Static_assert(offsetof(struct native_path_config, delay_us) == 12, "delay ABI");
_Static_assert(offsetof(struct native_path_config, config_bytes) == 16, "length ABI");
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(offsetof(struct native_path_config, config) == 20, "data ABI");
_Static_assert(sizeof(struct native_path_config) == 24, "native setup ABI");
#endif

extern uint32_t sle_iso_get_link_hdl(uint8_t, uint8_t, const struct hi3372_pcm_member *,
                                     uint16_t *, uint16_t *);
extern uint32_t sle_iso_set_data_path(uint8_t, uint8_t, const struct hi3372_pcm_member *,
                                      const struct native_path_config *);
extern uint32_t sle_iso_remove_data_path(uint8_t, uint8_t, const struct hi3372_pcm_member *, uint8_t);

#endif
