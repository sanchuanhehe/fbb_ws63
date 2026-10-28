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

build_component()

if("$ENV{WS63_ISO_PROBE}" STREQUAL "1")
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=evt_task_gle_acb_create)
    target_link_options(${TARGET_NAME} PRIVATE -Wl,--wrap=hci_gle_rx_icb_data)
endif()
