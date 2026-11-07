#ifndef WS63_TRACE_HEX_H
#define WS63_TRACE_HEX_H
#include <stddef.h>
#include <stdint.h>
/* Value rendering only. No allocation, output or borrowed asynchronous buffer.
 * Check capacity without overflowing2*n+1; failure does not modify dst. */
static inline int ws63_trace_hex(char *dst,size_t capacity,const uint8_t *src,size_t n)
{
    static const char digits[]="0123456789abcdef";
    if(!dst || !capacity || (!src && n) || n>(capacity-1u)/2u)return 0;
    for(size_t i=0;i<n;i++) {
        dst[2u*i]=digits[src[i]>>4];dst[2u*i+1u]=digits[src[i]&15u];
    }
    dst[2u*n]=0;return 1;
}
#endif
