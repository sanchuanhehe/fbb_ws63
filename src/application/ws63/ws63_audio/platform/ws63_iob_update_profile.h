#ifndef WS63_IOB_UPDATE_PROFILE_H
#define WS63_IOB_UPDATE_PROFILE_H
/* Common native/control machinery, distinct resource/acceptance profiles.
 * Never define EMPTY for a media build or advertise either as business AUTO. */
#if defined(WS63_AUDIO_IOB_UPDATE_EMPTY) && defined(WS63_AUDIO_IOB_MEDIA_UPDATE)
#error Empty and media IOB update profiles are mutually exclusive
#endif
#if defined(WS63_AUDIO_IOB_UPDATE_EMPTY) || defined(WS63_AUDIO_IOB_MEDIA_UPDATE)
#define WS63_AUDIO_IOB_UPDATE_ENABLED 1
#endif
#endif
