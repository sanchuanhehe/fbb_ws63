#ifndef WS63_AUDIO_PLACEMENT_H
#define WS63_AUDIO_PLACEMENT_H
/* Existing WS63 linker/boot-copy section, not a new loader or code cache.
 * Explicit experiment only: no data layout or protocol policy changes. */
#ifdef WS63_AUDIO_NATIVE_PREP_SRAM
#define WS63_NATIVE_PREP_TEXT __attribute__((section(".patch.text.on.sram")))
#else
#define WS63_NATIVE_PREP_TEXT
#endif
/* Same existing boot-copy mechanism for the complete-SDU selection path.
 * Separate paired experiment: no mutable runtime snapshot or policy cache. */
#ifdef WS63_AUDIO_SUBMIT_SRAM
#define WS63_SUBMIT_TEXT __attribute__((section(".patch.text.on.sram")))
#else
#define WS63_SUBMIT_TEXT
#endif
#endif
