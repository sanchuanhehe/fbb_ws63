#===============================================================================
# @brief    cmake file
# Copyright (c) HiSilicon (Shanghai) Technologies Co., Ltd. 2022-2022. All rights reserved.
#===============================================================================
set(COMPONENT_NAME "ws63_liteos_app")

set(SOURCES
    ${CMAKE_CURRENT_SOURCE_DIR}/main.c
    ${CMAKE_CURRENT_SOURCE_DIR}/reset_vector.S
    ${CMAKE_CURRENT_SOURCE_DIR}/clock_init.c
)

if("$ENV{WS63_ISO_PROBE}" STREQUAL "1")
    list(APPEND SOURCES ${CMAKE_CURRENT_SOURCE_DIR}/iso_probe.c
        ${CMAKE_CURRENT_SOURCE_DIR}/ws63_iob_rx.c
        ${CMAKE_CURRENT_SOURCE_DIR}/ws63_imb_rx.c)
    set_source_files_properties(${CMAKE_CURRENT_SOURCE_DIR}/iso_probe.c
        PROPERTIES COMPILE_DEFINITIONS WS63_ISO_PROBE)
endif()

set(PUBLIC_HEADER
    ${CMAKE_CURRENT_SOURCE_DIR}
)

set(PRIVATE_HEADER
)

if("$ENV{WS63_AUDIO_REPAIR_PROBE}" STREQUAL "1")
    if(NOT "$ENV{WS63_ISO_PROBE}" STREQUAL "1" OR "$ENV{WS63_AUDIO}" STREQUAL "1")
        message(FATAL_ERROR "Native repair probe is diagnostic only, separate from WS63_AUDIO")
    endif()
    if(NOT EXISTS "$ENV{WS63_AUDIO_PROBE_SOURCE}")
        message(FATAL_ERROR "Missing generated native repair probe source")
    endif()
    list(REMOVE_ITEM SOURCES ${CMAKE_CURRENT_SOURCE_DIR}/iso_probe.c)
    list(APPEND SOURCES "$ENV{WS63_AUDIO_PROBE_SOURCE}"
        ${CMAKE_CURRENT_SOURCE_DIR}/../ws63_audio/platform/ws63_native_iob.c)
    set_source_files_properties("$ENV{WS63_AUDIO_PROBE_SOURCE}" PROPERTIES COMPILE_DEFINITIONS WS63_ISO_PROBE)
    if("$ENV{WS63_AUDIO_NATIVE_CONFIG}" STREQUAL "1")
        list(APPEND SOURCES ${CMAKE_CURRENT_SOURCE_DIR}/../ws63_audio/platform/ws63_native_iob_config.c
            ${CMAKE_CURRENT_SOURCE_DIR}/../ws63_audio/core/audio_iob_syncword.c)
        list(APPEND PRIVATE_HEADER ${CMAKE_CURRENT_SOURCE_DIR}/../ws63_audio/core)
    endif()
    # Preserve the diagnostic IMB wrapper; IOB tests enter at the new ISR hook.
    set_source_files_properties(${CMAKE_CURRENT_SOURCE_DIR}/../ws63_audio/platform/ws63_native_iob.c
        PROPERTIES COMPILE_DEFINITIONS "__wrap_hci_gle_rx_icb_data=ws63_repair_hci_rx_unused")
    list(APPEND PRIVATE_HEADER ${CMAKE_CURRENT_SOURCE_DIR}/../ws63_audio/include
        ${CMAKE_CURRENT_SOURCE_DIR}/../ws63_audio/platform)
endif()

if("$ENV{WS63_AUDIO}" STREQUAL "1")
    if("$ENV{WS63_ISO_PROBE}" STREQUAL "1")
        message(FATAL_ERROR "WS63_AUDIO and WS63_ISO_PROBE are separate firmware entries")
    endif()
    include(${CMAKE_CURRENT_SOURCE_DIR}/../ws63_audio/component.cmake)
    if("$ENV{WS63_AUDIO_SLE_ONLY_BOOT}" STREQUAL "1")
        # Radar boot tasks register HMAC callbacks. Keep them with the Wi-Fi
        # host boot domain while leaving shared address and clock init alone.
        set_property(SOURCE ${CMAKE_CURRENT_SOURCE_DIR}/main.c APPEND PROPERTY
            COMPILE_DEFINITIONS WS63_AUDIO_SLE_ONLY_BOOT=1)
        # Dropping these last references also discards vendor TCM inputs and
        # relocates the pinned GLE IRQ registration. Keep the link roots only.
        target_link_options(${TARGET_NAME} PRIVATE
            -Wl,--undefined=wifi_host_task
            -Wl,--undefined=radar_driver_task
            -Wl,--undefined=radar_feature_task)
    endif()
endif()

if("$ENV{WS63_AUDIO_REPAIR_PROBE}" STREQUAL "1")
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=lm_gle_llcp_terminate_act)
endif()

set(PRIVATE_DEFINES
)

set(PUBLIC_DEFINES
)

# use this when you want to add ccflags like -include xxx
set(COMPONENT_PUBLIC_CCFLAGS
)

set(COMPONENT_CCFLAGS
)

set(WHOLE_LINK
    true
)

set(MAIN_COMPONENT
    true
)

# The SDK updates static archives in-place. Drop the generated application
# archive on configuration so switching entries cannot retain removed members.
file(REMOVE ${CMAKE_CURRENT_BINARY_DIR}/libws63_liteos_app.a)
build_component()

if("$ENV{WS63_AUDIO}" STREQUAL "1")
    if("$ENV{WS63_AUDIO_PCM_SESSION}" STREQUAL "1")
        if("$ENV{WS63_AUDIO_PCM_CONTROLLER_CLOCK_CAPTURE}" STREQUAL "1" OR
           "$ENV{WS63_AUDIO_VENDOR_TX_RETIRE}" STREQUAL "1")
            target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=dts_gle_read_cur_clock)
        endif()
        target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=create_thread)
        target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=fsm_event_func_external)
        if("$ENV{WS63_AUDIO_PARENT_AUTH}" STREQUAL "1")
            target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=fsm_event_func_internal -Wl,--wrap=_list_s_node_new)
        endif()
        target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=timer_add_lite -Wl,--wrap=timer_del_lite -Wl,--wrap=timer_del_free_lite -Wl,--wrap=timer_restart_lite)
        target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=gle_device_link_remove)
        target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=btsrv_send_simple_msg -Wl,--wrap=btsrv_register_msg_handle_func)
        if("$ENV{WS63_AUDIO_PARENT_AUTH}" STREQUAL "1")
            target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=encrypt_set_ccmctr_session_key)
            target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=encrypt_cancel_key_deriv_algo_tasks)
            target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=encrypt_init -Wl,--wrap=encrypt_reset -Wl,--wrap=encrypt_deinit -Wl,--wrap=encrypt_init_ext)
            target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=fsm_common_msg_process -Wl,--wrap=LOS_MemFree)
            target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=mp_var_init -Wl,--wrap=mp_var_free)
            target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=gle_sm_timer_link_restart -Wl,--wrap=gle_sm_timer_repeated_attempts -Wl,--wrap=gle_sm_link_release)
        endif()
        if("$ENV{WS63_AUDIO_HCI_FRAGMENT_PROBE}" STREQUAL "1" OR "$ENV{WS63_AUDIO_PARENT_AUTH}" STREQUAL "1")
            target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=btos_free)
        endif()
    endif()
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=hci_gle_rx_icb_data)
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=evt_task_gle_acb_get_llcp_desc_tbl)
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=ssap_recv_tm_data_cbk)
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=gle_ssap_delete_tl_link_by_addr)
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=ssapc_exchange_info_rsp_handle -Wl,--wrap=ssaps_exchange_info_req_handle)
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=lm_gle_llcp_terminate_act)
    # Keep the integration candidate's native entry points for ABI inspection.
    # These roots do not enable RF or bypass the normal backend capability gate.
    target_link_options(${TARGET_NAME} PRIVATE
        -Wl,--undefined=evt_task_gle_iob_process_rx_content_isr
        -Wl,--undefined=lm_gle_iob_send_terminate_process
        -Wl,--undefined=evt_task_gle_acb_tx_ack_tx_node
        -Wl,--undefined=ws63_native_iob_bind
        -Wl,--undefined=ws63_native_iob_init
        -Wl,--undefined=ws63_native_iob_poll
        -Wl,--undefined=ws63_native_ssap_bind
        -Wl,--undefined=ws63_native_ssap_call
        -Wl,--undefined=ws63_native_ssap_poll
        -Wl,--undefined=ws63_native_ssap_close
        -Wl,--undefined=ws63_native_ssap_detach
        -Wl,--undefined=ws63_native_ssap_get_stats)
    target_link_options(${TARGET_NAME} PRIVATE
        -Wl,--undefined=ws63_native_llcp_bind_peer
        -Wl,--undefined=ws63_native_llcp_send
        -Wl,--undefined=ws63_native_llcp_reject
        -Wl,--undefined=ws63_native_llcp_poll
        -Wl,--undefined=ws63_native_llcp_close)
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--undefined=ws63_native_llcp_reference -Wl,--undefined=audio_radio_project)
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--undefined=ws63_native_llcp_parent -Wl,--undefined=ws63_native_llcp_parent_validate)
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--undefined=audio_iob_plan_build -Wl,--undefined=audio_iob_gfsk_airtime -Wl,--undefined=ws63_native_iob_start_configured -Wl,--undefined=ws63_native_iob_start_negotiated)
endif()

if("$ENV{WS63_ISO_PROBE}" STREQUAL "1")
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=evt_task_gle_acb_create)
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=hci_gle_rx_icb_data)
endif()
