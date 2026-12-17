#ifndef WS63_RF_PROOF_H
#define WS63_RF_PROOF_H
/* Lab-only diagnostic. Never receive a key, packet or expected result
 * from the UART. Only the retired owner can open a comparison window. */
#ifdef WS63_AUDIO_VENDOR_RECEIPT
#include "ws63_native_tx.h"
int ws63_rf_proof_boot(void);
void ws63_rf_proof_take(const ws63_native_tx_result *,int unchanged);
void ws63_rf_proof_retire(void);
void ws63_rf_proof_expire(void);
#endif
#endif
