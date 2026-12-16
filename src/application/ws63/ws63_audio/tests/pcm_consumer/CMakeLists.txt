cmake_minimum_required(VERSION 3.16)
project(pcm_client C)
add_subdirectory("${AUDIO_DIR}" audio EXCLUDE_FROM_ALL)
# Compile the Host separately. Only pcm_terminal supplies the client's link dependencies.
add_library(pcm_host_pool OBJECT host_pool.c)
target_link_libraries(pcm_host_pool PRIVATE ws63_audio_core)
add_executable(client client.c $<TARGET_OBJECTS:pcm_host_pool>)
target_link_libraries(client PRIVATE pcm_terminal)
