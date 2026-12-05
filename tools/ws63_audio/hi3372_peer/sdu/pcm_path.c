/* Local demo_bmic_rx libbth_gle. See docs/ws63_audio/hi3372-host-sdu.md. */
#include "pcm_path.h"
#include "pcm_path_native.h"

static bool resolve_pcm_handles(const struct hi3372_pcm_link *link, uint16_t *group, uint16_t *member)
{
    return sle_iso_get_link_hdl(link->type, link->group, &link->id, group, member) == 0 &&
           *member <= 0xfff;
}

static bool pcm_handles_match(const struct hi3372_pcm_path *path)
{
    uint16_t group, member;
    return resolve_pcm_handles(&path->link, &group, &member) &&
           group == path->group_handle && member == path->member_handle;
}

bool hi3372_pcm_path_setup(struct hi3372_pcm_path *path, uint32_t generation,
                           const struct hi3372_pcm_link *link, enum hi3372_pcm_direction direction,
                           const struct hi3372_pcm_dli_codec *codec)
{
    if (!path || !generation || !link || link->type > 1 || !codec ||
        (direction != HI3372_PCM_RX && direction != HI3372_PCM_TX) ||
        path->state != HI3372_PATH_EMPTY || codec->delay_us > 4000000 ||
        (codec->config_bytes && !codec->config))
        return false;
    struct hi3372_pcm_path next = {.generation = generation, .link = *link, .direction = direction,
                                   .state = HI3372_PATH_SETTING};
    if (!resolve_pcm_handles(link, &next.group_handle, &next.member_handle))
        return false;
    const struct native_path_config cfg = {
        .direction = (uint8_t)direction, .path_id = 0, .format = codec->format,
        .company = codec->company, .vendor = codec->vendor, .delay_us = codec->delay_us,
        .config_bytes = codec->config_bytes, .config = codec->config
    };
    /* SDK copies cfg and its tail before posting the asynchronous request.
     * The owner serializes this call and dispatch of the resulting callback. */
    if (sle_iso_set_data_path(link->type, link->group, &link->id, &cfg) != 0)
        return false;
    *path = next;
    return true;
}

bool hi3372_pcm_path_current(const struct hi3372_pcm_path *path, uint32_t generation,
                             enum hi3372_pcm_direction direction)
{
    return path && generation && path->generation == generation && path->direction == direction &&
           path->state == HI3372_PATH_READY && !path->cancelled && pcm_handles_match(path);
}

void hi3372_pcm_path_cancel(struct hi3372_pcm_path *path, uint32_t generation)
{
    if (path && generation && path->generation == generation)
        path->cancelled = true;
}

bool hi3372_pcm_path_remove(struct hi3372_pcm_path *path, uint32_t generation)
{
    if (!path || !generation || path->generation != generation ||
        path->state != HI3372_PATH_READY || !pcm_handles_match(path))
        return false;
    const struct hi3372_pcm_link *link = &path->link;
    if (sle_iso_remove_data_path(link->type, link->group, &link->id, (uint8_t)path->direction) != 0)
        return false;
    path->state = HI3372_PATH_REMOVING;
    return true;
}

enum hi3372_pcm_path_result hi3372_pcm_path_result(
    struct hi3372_pcm_path *path, uint32_t generation, bool remove, uint8_t group, uint8_t type,
    const struct hi3372_pcm_member *id, uint8_t direction, uint8_t status)
{
    if (!path || !generation || path->generation != generation || direction != path->direction ||
        path->state != (remove ? HI3372_PATH_REMOVING : HI3372_PATH_SETTING))
        return HI3372_PATH_UNRELATED;
    if (!id)
        return status ? HI3372_PATH_UNATTRIBUTED_ERROR : HI3372_PATH_UNRELATED;
    if (group != path->link.group || type != path->link.type ||
        id->connection != path->link.id.connection || id->member != path->link.id.member)
        return HI3372_PATH_UNRELATED;
    if (status || !pcm_handles_match(path)) {
        path->state = HI3372_PATH_FAULT;
        return HI3372_PATH_FAILED;
    }
    path->state = remove ? HI3372_PATH_REMOVED : HI3372_PATH_READY;
    return HI3372_PATH_CONFIRMED;
}
