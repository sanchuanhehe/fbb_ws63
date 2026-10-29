#ifndef WS63_AUDIO_CONTROL_H
#define WS63_AUDIO_CONTROL_H
void ws63_audio_control_init(void);
void ws63_audio_control_poll(void *unused);
void ws63_audio_control_log_map(const char *tag,unsigned sample);
void ws63_audio_control_log_map_selected(const char *tag,unsigned sample,unsigned revision);
#endif
