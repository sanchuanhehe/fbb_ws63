#ifndef WS63_NATIVE_HCI_SECURITY_H
#define WS63_NATIVE_HCI_SECURITY_H
#include <stdint.h>
/* Pinned WS63 a0/node+4 identities, NOT a2/node+20 callback metadata.
 * Query is boot-global; these classes do not imply a per-parent generation. */
enum { WS63_HCI_SECURITY_START,WS63_HCI_SECURITY_REPLY,WS63_HCI_SECURITY_NEGATIVE,
       WS63_HCI_SECURITY_QUERY,WS63_HCI_SECURITY_COUNT };
#define WS63_HCI_ENCRYPT_RAW 0x119c03u
#define WS63_HCI_ENCRYPT_OPCODE 0x1c03u
uint32_t ws63_hci_security_raw(unsigned);
uint16_t ws63_hci_security_opcode(unsigned);
unsigned ws63_hci_security_raw_class(uint32_t);
unsigned ws63_hci_security_opcode_class(uint16_t);
#endif
