#include "ws63_native_hci_security.h"
/* One version-controlled mapping shared by command, timer and reporting.
 * No private payload inspection, runtime registration or allocated storage. */
static const uint32_t security_commands[WS63_HCI_SECURITY_COUNT]={
    WS63_HCI_ENCRYPT_RAW,0x1c05u,0x1c06u,0x1c07u
};
uint32_t ws63_hci_security_raw(unsigned n)
{return n<WS63_HCI_SECURITY_COUNT?security_commands[n]:0;}
uint16_t ws63_hci_security_opcode(unsigned n)
{return (uint16_t)(ws63_hci_security_raw(n)&0x7fffu);}
/* Stable private compiled boundaries for exact call-site audits. This is a
 * control path, not per-frame work or a timing/Controller capability claim. */
__attribute__((noinline)) unsigned ws63_hci_security_raw_class(uint32_t raw)
{
    for(unsigned i=0;i<WS63_HCI_SECURITY_COUNT;++i)if(security_commands[i]==raw)return i;
    return WS63_HCI_SECURITY_COUNT;
}
__attribute__((noinline)) unsigned ws63_hci_security_opcode_class(uint16_t opcode)
{
    for(unsigned i=0;i<WS63_HCI_SECURITY_COUNT;++i)
        if((security_commands[i]&0x7fffu)==opcode)return i;
    return WS63_HCI_SECURITY_COUNT;
}
