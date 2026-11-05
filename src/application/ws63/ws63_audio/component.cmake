# Included ONLY by the explicit WS63_AUDIO=1 firmware entry.
set(WS63_AUDIO_DIR ${CMAKE_CURRENT_LIST_DIR})
list(APPEND SOURCES
    ${WS63_AUDIO_DIR}/core/audio_core.c
    ${WS63_AUDIO_DIR}/core/audio_business.c
    ${WS63_AUDIO_DIR}/core/audio_radio_select.c
    ${WS63_AUDIO_DIR}/core/audio_playout_clock.c
    ${WS63_AUDIO_DIR}/core/audio_sync_watch.c
    ${WS63_AUDIO_DIR}/core/audio_pcm.c
    ${WS63_AUDIO_DIR}/core/audio_service_wire.c
    ${WS63_AUDIO_DIR}/core/audio_service_config.c
    ${WS63_AUDIO_DIR}/core/audio_service_owner.c
    ${WS63_AUDIO_DIR}/core/audio_media.c
    ${WS63_AUDIO_DIR}/core/audio_periodic.c
    ${WS63_AUDIO_DIR}/core/audio_ssap.c
    ${WS63_AUDIO_DIR}/core/audio_iob_wire.c
    ${WS63_AUDIO_DIR}/core/audio_iob_update.c
    ${WS63_AUDIO_DIR}/core/audio_map_timeline.c
    ${WS63_AUDIO_DIR}/core/audio_radio_time.c
    ${WS63_AUDIO_DIR}/core/audio_iob_plan.c
    ${WS63_AUDIO_DIR}/core/audio_iob_budget.c
    ${WS63_AUDIO_DIR}/core/audio_iob_service.c
    ${WS63_AUDIO_DIR}/core/audio_iob_business.c
    ${WS63_AUDIO_DIR}/core/audio_iob_resource.c
    ${WS63_AUDIO_DIR}/core/audio_iob_collect.c
    ${WS63_AUDIO_DIR}/core/audio_iob_airtime.c
    ${WS63_AUDIO_DIR}/core/audio_ws63_profile.c
    ${WS63_AUDIO_DIR}/core/audio_iob_syncword.c
    ${WS63_AUDIO_DIR}/platform/ws63_platform.c
    ${WS63_AUDIO_DIR}/platform/ws63_radio_planner.c
    ${WS63_AUDIO_DIR}/platform/ws63_kernel_context.c
    ${WS63_AUDIO_DIR}/platform/ws63_schedule_trace.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_clock.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_iob_config.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_iob_start.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_channel.c
    ${WS63_AUDIO_DIR}/platform/ws63_service_channel.c
    ${WS63_AUDIO_DIR}/platform/ws63_service_timing.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_iob_fsm.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_iob.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_ssap.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_service.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_work.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_llcp.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_map.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_hci.c
    ${WS63_AUDIO_DIR}/platform/ws63_native_tx.c
    ${WS63_AUDIO_DIR}/app/audio_entry.c)
if("$ENV{WS63_AUDIO_PCM_LAYOUT_CAPTURE}" STREQUAL "1")
    list(APPEND SOURCES ${WS63_AUDIO_DIR}/platform/ws63_pcm_layout.c)
endif()

set_source_files_properties(${WS63_AUDIO_DIR}/platform/ws63_native_iob.c ${WS63_AUDIO_DIR}/platform/ws63_native_iob_config.c
    PROPERTIES COMPILE_DEFINITIONS WS63_AUDIO_LLCP=1)
list(APPEND PRIVATE_HEADER ${WS63_AUDIO_DIR}/include ${WS63_AUDIO_DIR}/core ${WS63_AUDIO_DIR}/platform)
if("$ENV{WS63_AUDIO_CONTROL_NODE}" MATCHES "^[12]$")
    list(APPEND SOURCES ${WS63_AUDIO_DIR}/app/audio_control.c)
    set(AUDIO_CONTROL_DEFINITIONS "WS63_AUDIO_CONTROL_NODE=$ENV{WS63_AUDIO_CONTROL_NODE}")
    if(DEFINED ENV{WS63_AUDIO_INITIAL_PARENT_US} AND NOT "$ENV{WS63_AUDIO_INITIAL_PARENT_US}" STREQUAL "")
        if(NOT "$ENV{WS63_AUDIO_INITIAL_PARENT_US}" MATCHES "^(10000|20000)$")
            message(FATAL_ERROR "Unsupported initial parent interval experiment")
        endif()
        list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_INITIAL_PARENT_US=$ENV{WS63_AUDIO_INITIAL_PARENT_US})
    endif()
    if(DEFINED ENV{WS63_AUDIO_PARENT_TIMEOUT_MS} AND NOT "$ENV{WS63_AUDIO_PARENT_TIMEOUT_MS}" STREQUAL "")
        if(NOT "$ENV{WS63_AUDIO_PARENT_TIMEOUT_MS}" MATCHES "^(2000|5000)$")
            message(FATAL_ERROR "Unsupported initial parent timeout profile")
        endif()
        list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_PARENT_TIMEOUT_MS=$ENV{WS63_AUDIO_PARENT_TIMEOUT_MS})
    endif()
    if("$ENV{WS63_AUDIO_SERVICE_DB}" STREQUAL "1")
        list(APPEND SOURCES ${WS63_AUDIO_DIR}/app/audio_service_catalog.c)
        list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_SERVICE_DB=1)
        if("$ENV{WS63_AUDIO_SERVICE_PROPERTIES}" STREQUAL "1")
            list(APPEND SOURCES ${WS63_AUDIO_DIR}/app/audio_service_properties.c)
            if("$ENV{WS63_AUDIO_SERVICE_CONFIG}" STREQUAL "1")
                list(APPEND SOURCES ${WS63_AUDIO_DIR}/app/audio_service_session.c)
                list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_SERVICE_CONFIG=1)
                set_property(SOURCE ${WS63_AUDIO_DIR}/app/audio_service_session.c ${WS63_AUDIO_DIR}/app/audio_service_properties.c ${WS63_AUDIO_DIR}/app/audio_pdu_exercise.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_SERVICE_CONFIG=1)
                if("$ENV{WS63_AUDIO_SERVICE_CHANNEL}" STREQUAL "1")
                    list(APPEND SOURCES ${WS63_AUDIO_DIR}/app/audio_session_backend.c)
                    list(APPEND PRIVATE_HEADER ${WS63_AUDIO_DIR}/app)
                    list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_SERVICE_CHANNEL=1)
                    if(DEFINED ENV{WS63_AUDIO_IOB_OPEN_LEAD_EVENTS} AND NOT "$ENV{WS63_AUDIO_IOB_OPEN_LEAD_EVENTS}" STREQUAL "")
                        if(NOT "$ENV{WS63_AUDIO_IOB_OPEN_LEAD_EVENTS}" MATCHES "^(20|40)$")
                            message(FATAL_ERROR "Unsupported IOB OPEN lead experiment")
                        endif()
                        set_property(SOURCE ${WS63_AUDIO_DIR}/platform/ws63_service_channel.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_IOB_OPEN_LEAD_EVENTS=$ENV{WS63_AUDIO_IOB_OPEN_LEAD_EVENTS})
                    endif()

                    if("$ENV{WS63_AUDIO_PCM_SESSION}" STREQUAL "1")
                        if("$ENV{WS63_AUDIO_STARTUP_POLICY}" STREQUAL "ready-gate")
                            list(APPEND SOURCES ${WS63_AUDIO_DIR}/platform/ws63_boot_gate.c)
                            list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_BOOT_GATE=1)
                            get_filename_component(WS63_AUDIO_SDK_MAIN "${WS63_AUDIO_DIR}/../ws63_liteos_application/main.c" ABSOLUTE)
                            set_property(SOURCE ${WS63_AUDIO_SDK_MAIN} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_BOOT_GATE=1)
                        endif()
                        if("$ENV{WS63_AUDIO_PARENT_AUTH}" STREQUAL "1")
                            list(APPEND SOURCES ${WS63_AUDIO_DIR}/platform/ws63_parent_auth.c ${WS63_AUDIO_DIR}/platform/ws63_parent_crypto.c ${WS63_AUDIO_DIR}/platform/ws63_native_security_queue.c ${WS63_AUDIO_DIR}/platform/ws63_native_sm_timer.c)
                            set_property(SOURCE ${WS63_AUDIO_DIR}/platform/ws63_native_hci_rx.c ${WS63_AUDIO_DIR}/platform/ws63_native_hci_timer.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PARENT_AUTH=1)
                            set_property(SOURCE ${WS63_AUDIO_DIR}/platform/ws63_parent_auth.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_SERVICE_CHANNEL=1)
                            list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_PARENT_AUTH=1)
                            if("$ENV{WS63_AUDIO_PARENT_FRESH_PAIR}" STREQUAL "1")
                                list(APPEND SOURCES ${WS63_AUDIO_DIR}/platform/ws63_parent_unpair.c)
                                list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_PARENT_FRESH_PAIR=1)
                            endif()
                            set_property(SOURCE ${WS63_AUDIO_DIR}/platform/ws63_native_iob_config.c ${WS63_AUDIO_DIR}/platform/ws63_native_channel.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PARENT_AUTH=1)
                            set_property(SOURCE ${WS63_AUDIO_DIR}/app/audio_service_properties.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PARENT_AUTH=1)
                        endif()
                        list(APPEND SOURCES ${WS63_AUDIO_DIR}/app/audio_pcm_endpoint.c)
                        set_property(SOURCE ${WS63_AUDIO_DIR}/app/audio_pcm_endpoint.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_SERVICE_CHANNEL=1)
                        list(APPEND SOURCES ${WS63_AUDIO_DIR}/platform/ws63_native_deadline.c)
                        list(APPEND SOURCES ${WS63_AUDIO_DIR}/platform/ws63_host_stack.c)
                        list(APPEND SOURCES ${WS63_AUDIO_DIR}/platform/ws63_native_hci_rx.c ${WS63_AUDIO_DIR}/platform/ws63_native_connection.c)
                        list(APPEND SOURCES ${WS63_AUDIO_DIR}/platform/ws63_native_hci_owner.c ${WS63_AUDIO_DIR}/platform/ws63_native_hci_timer.c)
                        list(APPEND SOURCES ${WS63_AUDIO_DIR}/platform/ws63_parent_update.c)
                        set_property(SOURCE ${WS63_AUDIO_DIR}/app/audio_service_session.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_SESSION=1)
                        set_property(SOURCE ${WS63_AUDIO_DIR}/platform/ws63_native_hci.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_SESSION=1)
                        set_property(SOURCE ${WS63_AUDIO_DIR}/platform/ws63_native_llcp.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_SESSION=1)
                        list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_PCM_SESSION=1)
                        if("$ENV{WS63_AUDIO_PCM_RECOVERY}" STREQUAL "1")
                            list(APPEND SOURCES ${WS63_AUDIO_DIR}/core/audio_reconnect.c)
                            list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_PCM_RECOVERY=1)
                            if("$ENV{WS63_AUDIO_PCM_FAIL_NODE}" MATCHES "^[12]$" AND "$ENV{WS63_AUDIO_PCM_FAIL_AFTER}" MATCHES "^[0-6]$")
                                list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_PCM_FAIL_NODE=$ENV{WS63_AUDIO_PCM_FAIL_NODE} WS63_AUDIO_PCM_FAIL_AFTER=$ENV{WS63_AUDIO_PCM_FAIL_AFTER})
                            endif()
                        endif()
                        if("$ENV{WS63_AUDIO_HCI_FRAGMENT_PROBE}" STREQUAL "1")
                            list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_HCI_FRAGMENT_PROBE=1)
                            set_property(SOURCE ${WS63_AUDIO_DIR}/platform/ws63_native_hci_rx.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_HCI_FRAGMENT_PROBE=1)
                        endif()
                        if("$ENV{WS63_AUDIO_PCM_MEDIA_LOSS_NODE}" STREQUAL "$ENV{WS63_AUDIO_CONTROL_NODE}")
                            list(APPEND SOURCES ${WS63_AUDIO_DIR}/app/audio_media_loss_probe.c)
                            set_property(SOURCE ${WS63_AUDIO_DIR}/app/audio_session_backend.c ${WS63_AUDIO_DIR}/app/audio_media_loss_probe.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_MEDIA_LOSS_PROBE=1)
                        endif()
                        if("$ENV{WS63_AUDIO_PCM_DURATION_MS}" MATCHES "^[1-9][0-9]*$")
                            set_property(SOURCE ${WS63_AUDIO_DIR}/app/audio_pcm_endpoint.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_DURATION_MS=$ENV{WS63_AUDIO_PCM_DURATION_MS})
                        endif()
                        if("$ENV{WS63_AUDIO_PCM_RESTART}" STREQUAL "1")
                            set_property(SOURCE ${WS63_AUDIO_DIR}/app/audio_pcm_endpoint.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_RESTART=1)
                        endif()
                        if("$ENV{WS63_AUDIO_PCM_RECONFIGURE}" STREQUAL "1")
                            set_property(SOURCE ${WS63_AUDIO_DIR}/app/audio_pcm_endpoint.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_RECONFIGURE=1)
                        endif()
                        if("$ENV{WS63_AUDIO_PCM_STOP_NODE}" MATCHES "^[12]$")
                            set_property(SOURCE ${WS63_AUDIO_DIR}/app/audio_pcm_endpoint.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_STOP_TEST=$ENV{WS63_AUDIO_PCM_STOP_NODE})
                            # Entry/control definitions are assigned together below;
                            # an earlier per-source append would be overwritten.
                            list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_PCM_STOP_TEST=$ENV{WS63_AUDIO_PCM_STOP_NODE})
                        endif()
                        set_property(SOURCE ${WS63_AUDIO_DIR}/platform/ws63_native_iob.c ${WS63_AUDIO_DIR}/platform/ws63_native_iob_config.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_SESSION=1)
                    endif()
                    set_property(SOURCE ${WS63_AUDIO_DIR}/app/audio_service_session.c ${WS63_AUDIO_DIR}/app/audio_session_backend.c ${WS63_AUDIO_DIR}/platform/ws63_platform.c APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_SERVICE_CHANNEL=1)
                endif()
            endif()
            list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_SERVICE_PROPERTIES=1)
            set_source_files_properties(${WS63_AUDIO_DIR}/app/audio_service_catalog.c PROPERTIES COMPILE_DEFINITIONS WS63_AUDIO_SERVICE_PROPERTIES=1)
        endif()
    endif()
    if("$ENV{WS63_AUDIO_MAP_UPDATE}" STREQUAL "1")
        list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_MAP_UPDATE=1)
    endif()
    if("$ENV{WS63_AUDIO_IOB_ESTABLISH}" STREQUAL "1")
        list(APPEND SOURCES ${WS63_AUDIO_DIR}/app/audio_iob_lifecycle.c ${WS63_AUDIO_DIR}/app/audio_pdu_exercise.c)
        list(APPEND AUDIO_CONTROL_DEFINITIONS WS63_AUDIO_IOB_ESTABLISH=1 WS63_AUDIO_PCM_PDU=$ENV{WS63_AUDIO_PCM_PDU} WS63_AUDIO_LIVE_MAP_UPDATE=$ENV{WS63_AUDIO_LIVE_MAP_UPDATE} WS63_AUDIO_IOB_PARENT_LOSS=$ENV{WS63_AUDIO_IOB_PARENT_LOSS})
    endif()
    set_source_files_properties(${WS63_AUDIO_DIR}/app/audio_entry.c ${WS63_AUDIO_DIR}/app/audio_control.c
        PROPERTIES COMPILE_DEFINITIONS "${AUDIO_CONTROL_DEFINITIONS}")
endif()

# Source-side backpressure/latency comparison; no online protocol changes.
foreach(option PCM_PREFILL PCM_SOURCE_STALL)
    if("$ENV{WS63_AUDIO_${option}}" STREQUAL "1")
        set_property(SOURCE ${WS63_AUDIO_DIR}/app/audio_pdu_exercise.c APPEND PROPERTY COMPILE_DEFINITIONS
            WS63_AUDIO_${option}=1)
    endif()
endforeach()

# Compiler stack evidence for the component only; vendor flags are unchanged.
foreach(audio_source IN LISTS SOURCES)
    if(audio_source MATCHES "/ws63_audio/.*\\.c$")
        set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_OPTIONS -fstack-usage)
    endif()
endforeach()

# Candidate capability must be enabled for the whole component, never only the
# endpoint. Default firmware keeps the single320B row.
if("$ENV{WS63_AUDIO_PCM_20MS_EXPERIMENT}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_SESSION}" STREQUAL "1")
        message(FATAL_ERROR "20ms candidate requires explicit PCM session")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_20MS_EXPERIMENT=1)
        endif()
    endforeach()
endif()
if("$ENV{WS63_AUDIO_PCM_PLAYOUT_TRACKING}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_SESSION}" STREQUAL "1")
        message(FATAL_ERROR "Playout tracking requires explicit PCM session")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_PLAYOUT_TRACKING=1)
        endif()
    endforeach()
endif()
if("$ENV{WS63_AUDIO_PCM_PERIOD_SWITCH}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_SESSION}" STREQUAL "1" OR
       NOT "$ENV{WS63_AUDIO_PCM_RECONFIGURE}" STREQUAL "1" OR
       "$ENV{WS63_AUDIO_PCM_20MS_EXPERIMENT}" STREQUAL "1")
        message(FATAL_ERROR "Period switching requires PCM reconfiguration, excludes fixed20ms")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_PERIOD_SWITCH=1)
        endif()
    endforeach()
endif()
if("$ENV{WS63_AUDIO_PCM_SOURCE_5MS_LEAD}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_20MS_EXPERIMENT}" STREQUAL "1")
        message(FATAL_ERROR "5ms source lead requires explicit20ms PCM experiment")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_SOURCE_5MS_LEAD=1)
        endif()
    endforeach()
endif()

# Isolated PHY candidate. No environment-driven widening of ordinary entry.
if("$ENV{WS63_AUDIO_PCM_PSK4M}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_SECURE}" STREQUAL "1" OR NOT "$ENV{WS63_AUDIO_PCM_TX_ALIGN4}" STREQUAL "1")
        message(FATAL_ERROR "PSK4M candidate requires explicit secure aligned PCM entry")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_PSK4M=1)
        endif()
    endforeach()
endif()

# Explicit security profile must reach every component translation unit.
if("$ENV{WS63_AUDIO_PCM_SECURE}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_SESSION}" STREQUAL "1" OR NOT "$ENV{WS63_AUDIO_PARENT_AUTH}" STREQUAL "1")
        message(FATAL_ERROR "Secure PCM requires PCM session and parent authentication")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_SECURE=1 WS63_AUDIO_PARENT_AUTH=1)
        endif()
    endforeach()
endif()

# Diagnostic raw PCM capture: absent from every ordinary firmware entry.
if("$ENV{WS63_AUDIO_PCM_LAYOUT_CAPTURE}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_SECURE}" STREQUAL "1")
        message(FATAL_ERROR "PCM layout capture requires explicit secure test entry")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_LAYOUT_CAPTURE=1)
        endif()
    endforeach()
endif()

# Explicit address-layout counterexample experiment, never default behavior.
if("$ENV{WS63_AUDIO_PCM_TX_ALIGN4}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_LAYOUT_CAPTURE}" STREQUAL "1" OR NOT "$ENV{WS63_AUDIO_PCM_SECURE}" STREQUAL "1")
        message(FATAL_ERROR "TX alignment experiment requires secure layout capture")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_TX_ALIGN4=1)
        endif()
    endforeach()
endif()

if("$ENV{WS63_AUDIO_PCM_TX_CHECKED_COPY}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_SECURE}" STREQUAL "1" OR
       NOT "$ENV{WS63_AUDIO_PCM_TX_ALIGN4}" STREQUAL "1" OR
       NOT "$ENV{WS63_AUDIO_PCM_1440_SESSION}" STREQUAL "1")
        message(FATAL_ERROR "Checked TX copy requires secure aligned1440B comparison")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_TX_CHECKED_COPY=1)
        endif()
    endforeach()
endif()

if("$ENV{WS63_AUDIO_PCM_SERVICE_TIMING}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_TX_CHECKED_COPY}" STREQUAL "1" OR
       NOT "$ENV{WS63_AUDIO_PCM_1440_SESSION}" STREQUAL "1")
        message(FATAL_ERROR "Service timing requires explicit checked1440B comparison")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_SERVICE_TIMING=1)
        endif()
    endforeach()
endif()

if("$ENV{WS63_AUDIO_PCM_SOURCE_BUDGET}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_SERVICE_TIMING}" STREQUAL "1")
        message(FATAL_ERROR "Source budget placement requires conditional service timing")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_SOURCE_BUDGET=1)
        endif()
    endforeach()
endif()

if("$ENV{WS63_AUDIO_PCM_SOURCE_JOBS}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_SOURCE_BUDGET}" STREQUAL "1")
        message(FATAL_ERROR "Source job observation requires conditional source placement")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_SOURCE_JOBS=1)
        endif()
    endforeach()
endif()

if("$ENV{WS63_AUDIO_PCM_R1_FAILURES}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_SOURCE_JOBS}" STREQUAL "1")
        message(FATAL_ERROR "R1 failure snapshots require actual Host job observation")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_R1_FAILURES=1)
        endif()
    endforeach()
endif()

if("$ENV{WS63_AUDIO_PCM_DUE_SERVICE}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_RELAY_BUDGET}" STREQUAL "1")
        message(FATAL_ERROR "Due service candidate requires relay budget observation")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_DUE_SERVICE=1)
            if("$ENV{WS63_AUDIO_PCM_DUE_SERVICE_STAGE}" STREQUAL "entry")
                set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_DUE_ENTRY=1)
            elseif(NOT "$ENV{WS63_AUDIO_PCM_DUE_SERVICE_STAGE}" STREQUAL "tail")
                message(FATAL_ERROR "Due service stage must be entry or tail")
            endif()
        endif()
    endforeach()
endif()
if("$ENV{WS63_AUDIO_PCM_DUE_PRIORITY}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_DUE_SERVICE}" STREQUAL "1" OR NOT "$ENV{WS63_AUDIO_PCM_DUE_SERVICE_STAGE}" STREQUAL "entry")
        message(FATAL_ERROR "Held RX priority requires the isolated entry due service")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_DUE_PRIORITY=1)
        endif()
    endforeach()
endif()
if("$ENV{WS63_AUDIO_PCM_DUE_AFTER_SOURCE}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_DUE_PRIORITY}" STREQUAL "1")
        message(FATAL_ERROR "After-source service requires isolated held RX priority")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_DUE_AFTER_SOURCE=1)
        endif()
    endforeach()
endif()
if("$ENV{WS63_AUDIO_PCM_RELAY_BUDGET}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_R1_FAILURES}" STREQUAL "1")
        message(FATAL_ERROR "Relay budget requires actual R1 failure snapshots")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_RELAY_BUDGET=1)
        endif()
    endforeach()
endif()

if("$ENV{WS63_AUDIO_PCM_KERNEL_CONTEXT}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_RELAY_BUDGET}" STREQUAL "1")
        message(FATAL_ERROR "Kernel context requires the isolated relay budget")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_KERNEL_CONTEXT=1)
        endif()
    endforeach()
endif()
if("$ENV{WS63_AUDIO_PCM_SCHEDULE_TRACE}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_KERNEL_CONTEXT}" STREQUAL "1")
        message(FATAL_ERROR "Schedule trace requires checked kernel context")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_SCHEDULE_TRACE=1)
        endif()
    endforeach()
endif()
if("$ENV{WS63_AUDIO_PCM_WRONG_KEY_ROLE}" MATCHES "^[01]$")
    if(NOT "$ENV{WS63_AUDIO_PCM_TX_ALIGN4}" STREQUAL "1")
        message(FATAL_ERROR "Wrong-key experiment requires secure aligned capture")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_WRONG_KEY_ROLE=$ENV{WS63_AUDIO_PCM_WRONG_KEY_ROLE})
        endif()
    endforeach()
endif()

# Dedicated GPIO08 measurement fixture: task markers only, default absent.
if("$ENV{WS63_AUDIO_PCM_GPIO_TRACE}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_SESSION}" STREQUAL "1")
        message(FATAL_ERROR "GPIO trace requires explicit PCM session")
    endif()
    list(APPEND SOURCES ${WS63_AUDIO_DIR}/platform/ws63_pcm_gpio.c)
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_GPIO_TRACE=1)
        endif()
    endforeach()
endif()

# Apply after ALL conditional sources have been appended: same private storage
# ABI in core/platform/app. Pool-only keeps320B; session is a separate opt-in.
if("$ENV{WS63_AUDIO_PCM_1440_POOL}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_PSK4M}" STREQUAL "1")
        message(FATAL_ERROR "1440B pool experiment requires explicit PSK4M entry")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_1440_POOL=1)
        endif()
    endforeach()
endif()
if("$ENV{WS63_AUDIO_PCM_1440_SESSION}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_1440_POOL}" STREQUAL "1" OR
       NOT "$ENV{WS63_AUDIO_PCM_PSK4M}" STREQUAL "1" OR
       NOT "$ENV{WS63_AUDIO_PCM_SECURE}" STREQUAL "1" OR
       NOT "$ENV{WS63_AUDIO_PCM_TX_ALIGN4}" STREQUAL "1" OR
       NOT "$ENV{WS63_AUDIO_PCM_LAYOUT_CAPTURE}" STREQUAL "1" OR
       NOT "$ENV{WS63_AUDIO_PARENT_FRESH_PAIR}" STREQUAL "1")
        message(FATAL_ERROR "1440B session requires pool/PSK4M/secure/align4/layout/fresh-pair")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS
                WS63_AUDIO_PCM_1440_SESSION=1 WS63_AUDIO_PCM_1440_POOL=1
                WS63_AUDIO_PCM_PSK4M=1 WS63_AUDIO_PCM_SECURE=1
                WS63_AUDIO_PCM_TX_ALIGN4=1 WS63_AUDIO_PCM_LAYOUT_CAPTURE=1)
        endif()
    endforeach()
endif()

# Explicit diagnostic only; apply after every conditional audio source exists.
set(audio_first_extra "$ENV{WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS}")
if(audio_first_extra STREQUAL "")
    set(audio_first_extra "0")
endif()
if(NOT audio_first_extra MATCHES "^[0123]$")
    message(FATAL_ERROR "Invalid first-direction sweep ticks")
endif()
if(NOT audio_first_extra STREQUAL "0")
    if(NOT "$ENV{WS63_AUDIO_PCM_1440_SESSION}" STREQUAL "1" OR
       "$ENV{WS63_AUDIO_PCM_1440_WIDE_EVENT}" STREQUAL "1" OR
       (NOT "$ENV{WS63_AUDIO_PCM_1440_EVENT_MARGIN}" STREQUAL "" AND
        NOT "$ENV{WS63_AUDIO_PCM_1440_EVENT_MARGIN}" STREQUAL "0"))
        message(FATAL_ERROR "First-direction sweep requires1440B and excludes legacy margins")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS
                WS63_AUDIO_PCM_1440_FIRST_MARGIN_TICKS=${audio_first_extra})
        endif()
    endforeach()
endif()
set(audio_event_margin "$ENV{WS63_AUDIO_PCM_1440_EVENT_MARGIN}")
if(audio_event_margin STREQUAL "")
    set(audio_event_margin "0")
endif()
if(NOT audio_event_margin MATCHES "^[012]$")
    message(FATAL_ERROR "Invalid directional event margin")
endif()
if(NOT audio_event_margin STREQUAL "0")
    if(NOT "$ENV{WS63_AUDIO_PCM_1440_SESSION}" STREQUAL "1" OR
       "$ENV{WS63_AUDIO_PCM_1440_WIDE_EVENT}" STREQUAL "1")
        message(FATAL_ERROR "One directional margin requires1440B and excludes both-margin alias")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS
                WS63_AUDIO_PCM_1440_EVENT_MARGIN=${audio_event_margin})
        endif()
    endforeach()
endif()
if("$ENV{WS63_AUDIO_PCM_1440_WIDE_EVENT}" STREQUAL "1")
    if(NOT "$ENV{WS63_AUDIO_PCM_1440_SESSION}" STREQUAL "1")
        message(FATAL_ERROR "Wide event requires explicit1440B session")
    endif()
    foreach(audio_source IN LISTS SOURCES)
        if(audio_source MATCHES "/ws63_audio/.*\\.c$")
            set_property(SOURCE ${audio_source} APPEND PROPERTY COMPILE_DEFINITIONS WS63_AUDIO_PCM_1440_WIDE_EVENT=1)
        endif()
    endforeach()
endif()
