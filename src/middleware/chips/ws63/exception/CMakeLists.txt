#===============================================================================
# @brief    cmake file
# Copyright (c) HiSilicon (Shanghai) Technologies Co., Ltd. 2022-2022. All rights reserved.
#===============================================================================
set(COMPONENT_NAME "dfx_exception")

if(${ARCH_FAMILY} STREQUAL "arm")
    set(SOURCES
        ${CMAKE_CURRENT_SOURCE_DIR}/exception_arm.s
        ${CMAKE_CURRENT_SOURCE_DIR}/exception_arm.c
    )
elseif (${ARCH_FAMILY} STREQUAL "riscv")
    set(SOURCES
        ${CMAKE_CURRENT_SOURCE_DIR}/exception_riscv.s
        ${CMAKE_CURRENT_SOURCE_DIR}/exception_riscv.c
    )
endif()

set(PUBLIC_HEADER
    ${CMAKE_CURRENT_SOURCE_DIR}
)

set(PRIVATE_HEADER
)

set(PRIVATE_DEFINES
)

if(TARGET_COMMAND STREQUAL "ws63-liteos-app" AND
   "$ENV{WS63_AUDIO}" STREQUAL "1" AND "$ENV{WS63_AUDIO_SYSTEM_NMI}" STREQUAL "1")
    list(APPEND PRIVATE_HEADER ${CMAKE_CURRENT_SOURCE_DIR}/../../../../application/ws63/ws63_audio/platform)
    list(APPEND PRIVATE_DEFINES WS63_AUDIO_SYSTEM_NMI=1)
endif()

set(PUBLIC_DEFINES
    SUPPORT_DFX_EXCEPTION
)

# use this when you want to add ccflags like -include xxx
set(COMPONENT_PUBLIC_CCFLAGS
)

set(COMPONENT_CCFLAGS
    -Wno-incompatible-pointer-types-discards-qualifiers
)

set(WHOLE_LINK
    true
)

set(MAIN_COMPONENT
    false
)

install_sdk_by_sh("${CMAKE_CURRENT_SOURCE_DIR}" "*.h")

build_component()
