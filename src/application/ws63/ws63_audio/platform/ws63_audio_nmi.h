#ifndef WS63_AUDIO_NMI_H
#define WS63_AUDIO_NMI_H

void ws63_audio_nmi_idle_kicked(void);
void ws63_audio_nmi_host_enter(void);
#ifdef WS63_AUDIO_PCM_RUNTIME_IRQ_TOTALS
#include <stdint.h>
uint32_t ws63_audio_nmi_rtc_now(void);
#endif
void ws63_audio_nmi_host_exit(void);
void ws63_audio_nmi_capture(void);
void ws63_audio_nmi_report(void);

#endif
