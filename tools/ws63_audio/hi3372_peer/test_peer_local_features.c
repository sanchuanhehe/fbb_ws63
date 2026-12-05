#include "peer_local_features.h"
#include "soc_osal.h"
#include <assert.h>
#include <string.h>

typedef struct { uint32_t source; const uint8_t *begin, *end; } native_event;
extern uint32_t __wrap_hci_data_send(const uint8_t *, uint16_t);
extern void __wrap_hci_tl_gle_recv_event_proc(uint32_t, uint32_t, native_event *);
extern void __wrap_gle_hci_command_remove(void *, uint8_t *, uint16_t, uint32_t);

static unsigned locked, submissions, delivered, real_remove, slept;
static int mode;
static uint32_t node, other;

unsigned int osal_irq_lock(void) { return locked++; }
void osal_irq_restore(unsigned int irq) { assert(locked == irq+1); locked = irq; }
unsigned long osal_msleep(unsigned int ms) { slept += ms; return 0; }

void *pack_hci_gle_par(uint32_t opcode, uint8_t owner)
{
    assert(opcode == 0x0403 && owner == 0x55 && !locked);
    return mode == 'a' ? NULL : &node;
}

uint32_t __real_hci_data_send(const uint8_t *wire, uint16_t length)
{
    assert(wire[0] == 0xa1 && length == 5 && !locked);
    return mode == 's' ? 7u : 0u;
}

void __real_hci_tl_gle_recv_event_proc(uint32_t fsm, uint32_t event, native_event *message)
{
    assert(fsm == 1 && event == 2 && message && !locked);
    ++delivered;
}

void __real_gle_hci_command_remove(void *command, uint8_t *payload, uint16_t length, uint32_t reason)
{
    (void)payload; (void)length; (void)reason;
    assert((command == &node || command == &other) && !locked);
    assert(!hi3372_pcm_local_features_record.retired);
    ++real_remove;
}

void gle_hci_cmd_send_proc(void *cmd, const uint8_t *payload, uint16_t length, uint32_t owner)
{
    assert(!locked && cmd == &node && !payload && !length && owner == 0);
    ++submissions;
    const uint8_t request[] = {0xa1,3,4,0,0};
    assert(__wrap_hci_data_send(request, sizeof(request)) == (mode == 's' ? 7u : 0u));
    if (mode == 't') return;
    uint8_t received[] = {2,0,14,0,3,4,1,0,1,2,3,4,5,6,7,8,0x80,10};
    native_event msg = {.begin=received, .end=received+sizeof(received)};
    if (mode == 'x') msg.end = received+7;
    __wrap_hci_tl_gle_recv_event_proc(1, 2, &msg);
    if (mode == 'd') __wrap_hci_tl_gle_recv_event_proc(1, 2, &msg);
    __wrap_gle_hci_command_remove(&other, NULL, 0, 0);
    __wrap_gle_hci_command_remove(&node, NULL, 0, 0);
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    mode = argv[1][0];
    hi3372_peer_read_local_features();
    hi3372_peer_read_local_features();
    const hi3372_local_features_record *r = &hi3372_pcm_local_features_record;
    assert(r->started == 1 && r->window_ended == 1 && !locked);
    if (mode == 'a') {
        assert(!submissions && !r->allocated && !r->queue_returned && !r->send_calls && !r->retired);
        return 0;
    }
    assert(submissions == 1 && r->allocated && r->queue_returned && r->send_calls == 1 && r->send_returns == 1);
    assert(!memcmp(r->command, (const uint8_t[]){0xa1,3,4,0,0}, 5));
    if (mode == 't') assert(slept == 3000 && !delivered && !r->recorded && !real_remove && !r->retired);
    else {
        assert(!slept && delivered == (mode == 'd' ? 2u : 1u));
        assert(real_remove == 2 && r->retired == 1 && !r->retire_reason && r->ingress_events == delivered);
        assert(r->malformed == (mode == 'x') && r->recorded == (mode == 'x' ? 0u : 18u));
        assert(r->send_rc == (mode == 's' ? 7u : 0u));
        if (mode != 'x') assert(r->event[16] == 0x80);
    }
    return 0;
}
