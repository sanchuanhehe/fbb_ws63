#ifndef HI3372_PEER_SERVICES_H
#define HI3372_PEER_SERVICES_H
#include "sle_connection_manager.h"
#include "sle_ssap_stru.h"
#include <stdbool.h>

/* demo_bmic_rx libbth_gle client request and discovery completion. */
typedef struct { uint8_t type; uint16_t start, end; sle_uuid_t uuid; uint8_t reserved; } native_find;
typedef struct { uint8_t type; sle_uuid_t uuid; } native_completion;
extern errcode_t ssapc_find_structure(uint8_t, uint16_t, native_find *);
extern void uuid_setu2(sle_uuid_t *, uint16_t);

void hi3372_services_init(sle_connection_callbacks_t *callbacks);
bool hi3372_services_prepare(void);
/* Called inside the connection owner's IRQ critical section after peer and
 * attempt validation. Both events refer to this boot's only attempt. */
void hi3372_services_up(uint32_t generation, uint16_t conn, const sle_addr_t *peer, sle_pair_state_t pair);
void hi3372_services_down(void);
void hi3372_services_observe(void);
void hi3372_services_retire(void);
#endif
