#ifndef AUDIO_CHANNEL_MAP_REPORT_H
#define AUDIO_CHANNEL_MAP_REPORT_H
#include "ws63_native_channel.h"
/* Single owning Host task, retired child only; does not reset/free anything. */
audio_result audio_channel_map_report(const ws63_native_channel *);
#endif
