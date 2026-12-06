#===============================================================================
# @brief    cmake file
# Copyright (c) HiSilicon (Shanghai) Technologies Co., Ltd. 2022-2022. All rights reserved.
#===============================================================================
set(COMPONENT_NAME "liteos_port")

if(${OS} MATCHES "liteos")
    set(SOURCES
        ${CMAKE_CURRENT_SOURCE_DIR}/riscv31/idle_config.c
        ${CMAKE_CURRENT_SOURCE_DIR}/riscv31/tick_timer.c
        ${CMAKE_CURRENT_SOURCE_DIR}/riscv31/memory_info.c
    )
    set(PUBLIC_HEADER
        ${CMAKE_CURRENT_SOURCE_DIR}/riscv31
    )
endif()

set(PRIVATE_HEADER
)


set(PRIVATE_DEFINES
)

if(TARGET_COMMAND STREQUAL "ws63-liteos-app" AND
   "$ENV{WS63_AUDIO}" STREQUAL "1" AND "$ENV{WS63_AUDIO_SYSTEM_NMI}" STREQUAL "1")
    list(APPEND PRIVATE_HEADER ${CMAKE_CURRENT_SOURCE_DIR}/../../../../../application/ws63/ws63_audio/platform)
    list(APPEND PRIVATE_DEFINES WS63_AUDIO_SYSTEM_NMI=1)
endif()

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
    false
)

build_component()
