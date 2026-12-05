#include "peer_local_features.h"
#include "soc_osal.h"
#include <string.h>

/* Native demo_bmic_rx Host queue. Owner class 0x55 uses the existing command
 * retirement without an application callback. The original Host owns the node. */
enum { READ_LOCAL_FEATURES = 0x0403, OWNER_CLASS = 0x55, COMMAND_COMPLETE = 2,
       WAIT_POLLS = 300, POLL_MS = 10 };
typedef struct { uint32_t source; const uint8_t *begin, *end; } native_event;
#if UINTPTR_MAX == UINT32_MAX
_Static_assert(sizeof(native_event) == 12, "native GLE event ABI");
#endif
extern void *pack_hci_gle_par(uint32_t, uint8_t);
extern void gle_hci_cmd_send_proc(void *, const uint8_t *, uint16_t, uint32_t);
extern uint32_t __real_hci_data_send(const uint8_t *, uint16_t);
extern void __real_hci_tl_gle_recv_event_proc(uint32_t, uint32_t, native_event *);
extern void __real_gle_hci_command_remove(void *, uint8_t *, uint16_t, uint32_t);

hi3372_local_features_record hi3372_pcm_local_features_record;
#define record hi3372_pcm_local_features_record
_Static_assert(sizeof(record) == HI3372_LOCAL_FEATURES_SIZE, "local features record ABI");
static void *pending;

static uint16_t read16(const uint8_t *bytes)
{
    return (uint16_t)(bytes[0] | (uint16_t)bytes[1] << 8);
}

uint32_t __wrap_hci_data_send(const uint8_t *wire, uint16_t length)
{
    unsigned irq = osal_irq_lock();
    int found = pending && wire && length >= 3 && wire[0] == 0xa1 && read16(wire + 1) == READ_LOCAL_FEATURES;
    if (found) {
        ++record.send_calls;
        if (length != sizeof(record.command) || read16(wire + 3) != 0) ++record.malformed;
        else if (record.send_calls == 1) memcpy(record.command, wire, sizeof(record.command));
    }
    osal_irq_restore(irq);
    uint32_t rc = __real_hci_data_send(wire, length);
    if (found) {
        irq = osal_irq_lock();
        if (!record.send_returns++) record.send_rc = rc;
        osal_irq_restore(irq);
    }
    return rc;
}

void __wrap_hci_tl_gle_recv_event_proc(uint32_t fsm, uint32_t event, native_event *message)
{
    if (fsm && message && message->begin && (uintptr_t)message->end >= (uintptr_t)message->begin &&
        (uintptr_t)message->end - (uintptr_t)message->begin >= 6) {
        const uint8_t *wire = message->begin;
        unsigned irq = osal_irq_lock();
        if (pending && record.send_calls && read16(wire) == COMMAND_COMPLETE && read16(wire + 4) == READ_LOCAL_FEATURES) {
            ++record.ingress_events;
            size_t length = (uintptr_t)message->end - (uintptr_t)wire;
            if (length < 8 || length > sizeof(record.event) || read16(wire + 2) != length - 4) ++record.malformed;
            else if (record.ingress_events == 1) {
                record.recorded = length;
                memcpy(record.event, wire, length);
            }
        }
        osal_irq_restore(irq);
    }
    __real_hci_tl_gle_recv_event_proc(fsm, event, message);
}

void __wrap_gle_hci_command_remove(void *command, uint8_t *payload, uint16_t length, uint32_t reason)
{
    unsigned irq = osal_irq_lock();
    int found = pending && command == pending;
    if (found) pending = NULL;
    osal_irq_restore(irq);
    __real_gle_hci_command_remove(command, payload, length, reason);
    if (found) {
        irq = osal_irq_lock();
        record.retire_reason = reason;
        ++record.retired;
        osal_irq_restore(irq);
    }
}

void hi3372_peer_read_local_features(void)
{
    unsigned irq = osal_irq_lock();
    if (record.started) {
        osal_irq_restore(irq);
        return;
    }
    record.magic = HI3372_LOCAL_FEATURES_MAGIC;
    record.version = 1;
    record.size = sizeof(record);
    record.started = 1;
    osal_irq_restore(irq);
    void *command = pack_hci_gle_par(READ_LOCAL_FEATURES, OWNER_CLASS);
    if (command) {
        irq = osal_irq_lock();
        pending = command;
        record.allocated = 1;
        osal_irq_restore(irq);
        gle_hci_cmd_send_proc(command, NULL, 0, 0);
        irq = osal_irq_lock();
        record.queue_returned = 1;
        osal_irq_restore(irq);
        for (unsigned i = 0; i < WAIT_POLLS; ++i) {
            irq = osal_irq_lock();
            int retired = record.retired != 0;
            osal_irq_restore(irq);
            if (retired) break;
            osal_msleep(POLL_MS);
        }
    }
    irq = osal_irq_lock();
    record.window_ended = 1;
    osal_irq_restore(irq);
}
