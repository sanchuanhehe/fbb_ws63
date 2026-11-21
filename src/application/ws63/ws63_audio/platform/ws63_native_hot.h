#ifndef WS63_NATIVE_HOT_H
#define WS63_NATIVE_HOT_H
/* Existing WS63 linker/boot-copy section, not a new loader or code cache.
 * Explicit experiment only: no data layout or protocol policy changes. */
#ifdef WS63_AUDIO_NATIVE_PREP_SRAM
#define WS63_NATIVE_PREP_TEXT __attribute__((section(".patch.text.on.sram")))
#else
#define WS63_NATIVE_PREP_TEXT
#endif
#endif
