#ifndef WS63_NATIVE_ACB_TIMEOUT_H
#define WS63_NATIVE_ACB_TIMEOUT_H
#include <stdint.h>
/* Diagnostic first-attempt owner. Never resets records or changes native state. */
void ws63_acb_timeout_arm(uint32_t generation);
/* Task only, after the existing control retirement fence. Seals the prefix. */
void ws63_acb_timeout_report(void);
#endif
