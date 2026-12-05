#ifndef HI3372_PEER_CAPABILITIES_H
#define HI3372_PEER_CAPABILITIES_H
#include "peer_services.h"

typedef struct { uint16_t handle; uint32_t operations; sle_uuid_t uuid; uint8_t descriptor_count; } native_property;
typedef struct { uint16_t handle; uint8_t type; uint16_t length; uint8_t *value; } native_read;
void hi3372_caps_begin_locked(uint32_t generation, uint8_t client, uint16_t conn);
void hi3372_caps_down_locked(void);
void hi3372_caps_complete_locked(uint8_t, uint16_t, native_completion *, errcode_t);
void hi3372_caps_property(uint8_t, uint16_t, native_property *, errcode_t);
void hi3372_caps_read(uint8_t, uint16_t, native_read *, errcode_t);
void hi3372_caps_query(uint16_t as_first, uint16_t as_last, uint16_t cap_first, uint16_t cap_last);
#endif
