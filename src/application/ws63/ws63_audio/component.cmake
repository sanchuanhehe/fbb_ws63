# Included ONLY by the explicit WS63_AUDIO=1 firmware entry.
set(WS63_AUDIO_DIR ${CMAKE_CURRENT_LIST_DIR})
list(APPEND SOURCES
    ${WS63_AUDIO_DIR}/core/audio_core.c
    ${WS63_AUDIO_DIR}/core/audio_pcm.c
    ${WS63_AUDIO_DIR}/core/audio_media.c
    ${WS63_AUDIO_DIR}/core/audio_ssap.c
    ${WS63_AUDIO_DIR}/platform/ws63_platform.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_iob.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_ssap.c
    ${WS63_AUDIO_DIR}/app/audio_entry.c)
list(APPEND PRIVATE_HEADER ${WS63_AUDIO_DIR}/include ${WS63_AUDIO_DIR}/core)
