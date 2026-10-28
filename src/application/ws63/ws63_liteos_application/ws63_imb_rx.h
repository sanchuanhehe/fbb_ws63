#ifndef WS63_IMB_RX_H
#define WS63_IMB_RX_H
#include <stdint.h>
#define WS63_IMB_RX_CAPACITY 4u
#define WS63_IMB_RX_MAX_PAYLOAD 1532u
typedef struct {
    volatile uint32_t guard_before;
    uint32_t generation;
    uint16_t handle, length;
    uint8_t payload[WS63_IMB_RX_MAX_PAYLOAD];
    volatile uint32_t guard_after;
} ws63_imb_rx_message;
typedef struct {
    uint32_t messages, queued, delivered, overflow, malformed, released, freed_messages;
    uint32_t used, high, attached, callback_in_irq, guard_errors;
} ws63_imb_rx_stats;
/* Payload is borrowed only until callback return, always on imb_rx_host. */
typedef void (*ws63_imb_rx_callback)(const ws63_imb_rx_message *, void *);
int ws63_imb_rx_init(ws63_imb_rx_callback callback, void *context);
int ws63_imb_rx_attach(uint16_t head);
int ws63_imb_rx_detach(uint16_t head, uint32_t timeout_ms);
void ws63_imb_rx_get_stats(ws63_imb_rx_stats *stats);
#endif
