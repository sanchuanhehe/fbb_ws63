#ifndef AUDIO_IOB_SYNCWORD_H
#define AUDIO_IOB_SYNCWORD_H
#include "ws63_audio.h"
/* T/XS10002-2025 V2.2.0 section6.2.3.1/.2. frame is the STANDARD
 * encoding0(GFSK)/1(PSK), not native PSK encoding2. words[0] contains the
 * first32 on-air bits, least significant bit first; words[1]=0 for GFSK.
 * Encoding alone does not validate the sequence or install SED/registers.
 * Output is unchanged for invalid arguments or unsupported frame types. */
audio_result audio_iob_syncword_encode(uint32_t pid,uint8_t frame,uint32_t words[2]);
/* Validate the sequence constraints as well as the24bit PID/frame. No claim
 * of PID uniqueness, parent authentication, airtime or native installation. */
audio_result audio_iob_syncword_validate(uint32_t pid,uint8_t frame);
/* Encode once and enforce the SAME sequence constraints before publishing.
 * Unlike raw encode, invalid sequences leave output unchanged. Pure function;
 * does not cache or authorize any parent/child, cipher or native resource. */
audio_result audio_iob_syncword_encode_validated(uint32_t pid,uint8_t frame,uint32_t words[2]);
#endif
