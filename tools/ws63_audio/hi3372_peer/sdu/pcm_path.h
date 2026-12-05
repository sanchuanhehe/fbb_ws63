#ifndef HI3372_PCM_PATH_H
#define HI3372_PCM_PATH_H
#include <stdbool.h>
#include <stdint.h>

/* Serialized AS owner, one receipt per native member and local direction.
 * Obtain this identity from an established single-peer connection. */
struct hi3372_pcm_member {
    uint16_t connection;
    uint8_t member;
};
struct hi3372_pcm_link {
    struct hi3372_pcm_member id;
    uint8_t type, group;
};
enum hi3372_pcm_direction { HI3372_PCM_TX, HI3372_PCM_RX };
enum hi3372_pcm_path_state {
    HI3372_PATH_EMPTY, HI3372_PATH_SETTING, HI3372_PATH_READY,
    HI3372_PATH_REMOVING, HI3372_PATH_REMOVED, HI3372_PATH_FAULT
};
struct hi3372_pcm_path {
    uint32_t generation;
    struct hi3372_pcm_link link;
    uint16_t group_handle, member_handle;
    enum hi3372_pcm_direction direction;
    enum hi3372_pcm_path_state state;
    bool cancelled;
};
/* The local Controller's verified DLI codec configuration. The media service
 * codec number alone is insufficient to fill this parameter. */
struct hi3372_pcm_dli_codec {
    uint32_t delay_us;
    uint16_t company, vendor;
    uint8_t format, config_bytes;
    const uint8_t *config;
};

bool hi3372_pcm_path_setup(struct hi3372_pcm_path *path, uint32_t generation,
                           const struct hi3372_pcm_link *link, enum hi3372_pcm_direction direction,
                           const struct hi3372_pcm_dli_codec *codec);
void hi3372_pcm_path_cancel(struct hi3372_pcm_path *path, uint32_t generation);
bool hi3372_pcm_path_remove(struct hi3372_pcm_path *path, uint32_t generation);
enum hi3372_pcm_path_result {
    HI3372_PATH_UNRELATED, HI3372_PATH_UNATTRIBUTED_ERROR, HI3372_PATH_FAILED, HI3372_PATH_CONFIRMED
};
/* Forward the original slot 8 (remove=false) or 9 (remove=true) callback.
 * Its actual ABI args are group, type, id, direction, status. The owner
 * supplies its pending local transaction and the generation it belongs to. */
enum hi3372_pcm_path_result hi3372_pcm_path_result(
    struct hi3372_pcm_path *path, uint32_t generation, bool remove, uint8_t group, uint8_t type,
    const struct hi3372_pcm_member *id, uint8_t direction, uint8_t status);
bool hi3372_pcm_path_current(const struct hi3372_pcm_path *path, uint32_t generation,
                             enum hi3372_pcm_direction direction);

#endif
