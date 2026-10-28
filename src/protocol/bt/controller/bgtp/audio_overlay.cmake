# Audio overlay is a separate, hash-audited build artifact; vendor archive stays intact.
if("$ENV{WS63_AUDIO}" STREQUAL "1" OR "$ENV{WS63_AUDIO_REPAIR_PROBE}" STREQUAL "1")
    if(NOT EXISTS "$ENV{WS63_AUDIO_BGTP_OVERLAY}")
        message(FATAL_ERROR "Build audio with tools/ws63_audio/build_audio.py (audited native overlay required)")
    endif()
    set(LINK_LIB_bgtp "$ENV{WS63_AUDIO_BGTP_OVERLAY}" CACHE FILEPATH "Audio native ABI overlay" FORCE)
else()
    # Do not leak an audio overlay into an ordinary SDK/probe incremental build.
    unset(LINK_LIB_bgtp CACHE)
endif()
