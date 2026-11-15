/* One native free gate for owned HCI nodes and the retained fragment probe.
 * No allocation/logging or arbitrary pointer inspection. */
#include <stdint.h>
#include "ws63_native_free.h"
#ifdef WS63_AUDIO_PARENT_AUTH
#include "ws63_native_security_queue.h"
#endif
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
#include "ws63_native_hci_rx.h"
#endif
extern void __real_btos_free(void *);
void __wrap_btos_free(void *p)
{
#ifdef WS63_AUDIO_PARENT_AUTH
    uint32_t token=0;int own=ws63_native_security_node_free_begin(p,&token);
    if(own<0)return; /* uncertain native reference retained, sticky fault */
#endif
#ifdef WS63_AUDIO_HCI_FRAGMENT_PROBE
    ws63_native_hci_fragment_free_observe(p);
#endif
    __real_btos_free(p);
#ifdef WS63_AUDIO_PARENT_AUTH
    if(own)ws63_native_security_node_free_end(token);
#endif
}
