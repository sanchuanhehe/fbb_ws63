/* Hi3372 demo_bmic_rx, pinned libbth_gle. See hi3372-host-sdu.md. */
#include "pcm_sdu.h"
#include <stddef.h>
#include "soc_osal.h"

enum { PCM_BYTES = 320, DLI_HEADER_BYTES = 8 };
static struct {
    struct hi3372_pcm_sdu_binding binding;
    struct hi3372_pcm_sdu_counts counts;
    uint32_t last_generation, in_flight;
    uint16_t last_sequence;
    bool have_sequence, offering, stopping;
#ifdef HI3372_NATIVE_MEDIA
#ifdef HI3372_MEDIA_RESTART
    struct hi3372_pcm_link link;
    uint16_t group_handle;
    bool restarted;
#endif
    bool started;
    uint32_t before_start;
#endif
} rx;

static uint16_t le16(const uint8_t *p)
{
    return (uint16_t)p[0] | (uint16_t)((uint16_t)p[1] << 8);
}

bool hi3372_pcm_sdu_bind(const struct hi3372_pcm_sdu_binding *binding,
                         const audio_pcm_format *negotiated, const struct hi3372_pcm_path *path)
{
    if (!binding || !binding->generation || binding->member_handle > 0xfff || !binding->offer ||
        !negotiated || negotiated->sdu_bytes != PCM_BYTES || negotiated->interval_us != 10000 ||
        negotiated->sample_rate_hz != 16000 || negotiated->bits != 16 ||
        negotiated->channels != 1 || negotiated->signed_samples != 1 || negotiated->little_endian != 1)
        return false;
    if (!hi3372_pcm_path_current(path, binding->generation, HI3372_PCM_RX) ||
        path->member_handle != binding->member_handle)
        return false;
    unsigned int irq = osal_irq_lock();
    bool ok = !rx.binding.generation && binding->generation > rx.last_generation;
    if (ok) {
        rx.binding = *binding;
        rx.last_generation = binding->generation;
        rx.counts = (struct hi3372_pcm_sdu_counts){0};
        rx.have_sequence = false;
        rx.stopping = false;
#ifdef HI3372_NATIVE_MEDIA
#ifdef HI3372_MEDIA_RESTART
        rx.link = path->link;
        rx.group_handle = path->group_handle;
        rx.restarted = false;
#endif
        rx.started = false;
        rx.before_start = 0;
#endif
    }
    osal_irq_restore(irq);
    return ok;
}

#ifdef HI3372_NATIVE_MEDIA
#ifdef HI3372_MEDIA_RESTART
bool hi3372_pcm_sdu_restart(const struct hi3372_pcm_sdu_binding *b,
                            const struct hi3372_pcm_path *path)
{
    if (osal_in_interrupt() || !b || !b->generation ||
        !hi3372_pcm_path_current(path, b->generation, HI3372_PCM_RX))
        return false;
    unsigned int irq = osal_irq_lock();
    bool ok = rx.started && rx.stopping && !rx.restarted && !rx.in_flight && !rx.offering &&
        rx.binding.generation == b->generation && rx.binding.offer == b->offer &&
        rx.binding.member_handle == b->member_handle && path->member_handle == b->member_handle &&
        rx.group_handle == path->group_handle && rx.link.type == path->link.type &&
        rx.link.group == path->link.group && rx.link.id.member == path->link.id.member &&
        rx.link.id.connection == path->link.id.connection;
    if (ok) {
        /* No new binding, queue or PSN origin. Pending ICBs still belong
         * to this owner and are freed, but cannot reach the application. */
        rx.restarted = true;
        rx.started = rx.stopping = false;
    }
    osal_irq_restore(irq);
    return ok;
}
#endif

bool hi3372_pcm_sdu_commit_start_locked(uint32_t generation, uint16_t member,
                                         bool accepted, uint32_t *before_start)
{
    if (!generation || rx.binding.generation != generation ||
        rx.binding.member_handle != member || rx.started || !before_start)
        return false;
    *before_start = rx.before_start;
    if (rx.stopping || !accepted) {
        rx.stopping = true;
        return false;
    }
    rx.started = true;
    return true;
}
#endif

bool hi3372_pcm_sdu_stop(uint32_t generation)
{
    unsigned int irq = osal_irq_lock();
    bool ok = generation && rx.binding.generation == generation;
    if (ok)
        rx.stopping = true;
    osal_irq_restore(irq);
    return ok;
}

bool hi3372_pcm_sdu_idle(uint32_t generation)
{
    unsigned int irq = osal_irq_lock();
    bool idle = generation && rx.binding.generation == generation && rx.stopping && !rx.in_flight;
    osal_irq_restore(irq);
    return idle;
}

bool hi3372_pcm_sdu_retired(uint32_t generation)
{
    unsigned int irq = osal_irq_lock();
    bool ok = generation && rx.binding.generation == generation && rx.stopping && !rx.in_flight;
    if (ok)
        rx.binding = (struct hi3372_pcm_sdu_binding){0};
    osal_irq_restore(irq);
    return ok;
}

bool hi3372_pcm_sdu_counts(uint32_t generation, struct hi3372_pcm_sdu_counts *out)
{
    unsigned int irq = osal_irq_lock();
    bool ok = generation && generation == rx.last_generation && out;
    if (ok)
        *out = rx.counts;
    osal_irq_restore(irq);
    return ok;
}

/* schedule_loop dispatches (instance, event, owned event data). On this
 * pinned target the stock ICB handler is empty. fsm_free is the release
 * function registered by the original ICB producer on enqueue/cancel. */
extern void __real_hci_tl_gle_recv_icb_data_proc(void *, uint8_t, void *);
extern void fsm_free(void *, uint8_t, void *);

#ifdef HI3372_NATIVE_MEDIA
/* No pointer retention, no logging. Keep the first actual matched native
 * header even for refused TS/PB/length. It is not an RF packet. */
static struct {
    uint32_t generation,bytes;
    uint8_t prefix[16];
} first_icb __asm__("hi3372_first_icb") __attribute__((used));

static struct {
    uint32_t entries, malformed, unbound, foreign, matched, overflow;
} ingress;

static void classify_locked(uint32_t *bucket)
{
    if (ingress.entries == UINT32_MAX) {
        ingress.overflow = 1;
        return;
    }
    ++ingress.entries;
    ++*bucket;
}

void hi3372_pcm_sdu_sample_locked(struct hi3372_icb_sample *out)
{
    out->entries = ingress.entries;
    out->malformed = ingress.malformed;
    out->unbound = ingress.unbound;
    out->foreign = ingress.foreign;
    out->matched = ingress.matched;
    out->overflow = ingress.overflow;
    out->generation = rx.binding.generation;
    out->member = rx.binding.member_handle;
    out->in_flight = rx.in_flight;
    out->stopping = rx.stopping;
    out->counts = rx.binding.generation ? rx.counts : (struct hi3372_pcm_sdu_counts){0};
}
#endif

static bool offer_member(const uint8_t *dli, uint16_t size)
{
    /* The wrapper has checked the extent of the member identity. */
    uint16_t flags = le16(dli);
    unsigned int irq = osal_irq_lock();
    struct hi3372_pcm_sdu_binding bound = rx.binding;
#ifdef HI3372_NATIVE_MEDIA
    classify_locked(!bound.generation ? &ingress.unbound :
                    (flags & 0xfff) != bound.member_handle ? &ingress.foreign : &ingress.matched);
#endif
    if (!bound.generation || (flags & 0xfff) != bound.member_handle) {
        osal_irq_restore(irq);
        return false;
    }
    ++rx.in_flight;
#ifdef HI3372_NATIVE_MEDIA
    if (!first_icb.generation) {
        first_icb.generation=bound.generation;
        first_icb.bytes=size;
        for (unsigned i=0; i<size && i<sizeof(first_icb.prefix); ++i)first_icb.prefix[i]=dli[i];
    }
#endif
    uint16_t sequence = 0;
    bool offer = false;
    if (rx.stopping) {
        ++rx.counts.stopping;
    } else if (osal_in_interrupt()) {
        ++rx.counts.wrong_context;
#ifdef HI3372_NATIVE_MEDIA
    } else if (!rx.started) {
        /* Already owned, so the wrapper still releases this ICB exactly once.
         * Do not advance PSN, parse status or invoke the application. */
        if (rx.before_start == UINT32_MAX)
            ingress.overflow = 1;
        else
            ++rx.before_start;
#endif
    } else if (size < DLI_HEADER_BYTES) {
        ++rx.counts.short_header;
    } else if (flags & 0x4000u) {
        ++rx.counts.timestamped;
    } else if (flags & 0x3000u) {
        ++rx.counts.unsupported_fragment;
    } else if ((le16(dli + 2) & 0xc000u) || le16(dli + 2) != size - 4u) {
        ++rx.counts.invalid_length; /* includes DLI RFU and extent mismatch */
    } else {
        uint16_t sdu = le16(dli + 6);
        unsigned status = sdu >> 14;
        sequence = le16(dli + 4);
        ++rx.counts.status[status];
        if (status == 0) {
            uint16_t delta = (uint16_t)(sequence - rx.last_sequence);
            if (size != DLI_HEADER_BYTES + PCM_BYTES || (sdu & 0x3fff) != PCM_BYTES)
                ++rx.counts.invalid_length;
            else if (rx.offering)
                ++rx.counts.busy;
            else if (rx.have_sequence && delta == 0)
                ++rx.counts.duplicate;
            else if (rx.have_sequence && delta >= 0x8000u)
                ++rx.counts.stale;
            else
                offer = rx.offering = true;
        }
    }
    osal_irq_restore(irq);
    if (offer) {
        bool accepted = bound.offer(bound.generation, sequence, dli + DLI_HEADER_BYTES, PCM_BYTES);
        irq = osal_irq_lock();
        if (accepted) {
            ++rx.counts.delivered;
            rx.have_sequence = true;
            rx.last_sequence = sequence;
        } else {
            ++rx.counts.refused;
        }
        rx.offering = false;
        osal_irq_restore(irq);
    }
    return true;
}

void __wrap_hci_tl_gle_recv_icb_data_proc(void *instance, uint8_t event, void *buffer)
{
    const uint8_t *raw = buffer;
    bool member = false;
    uint16_t total = raw ? le16(raw) : 0;
    uint16_t offset = raw ? le16(raw + 2) : 0;
    /* Upstream SDK allocation extent is its responsibility. Its buffer
     * starts at +4, independent of the data cursor described by offset. */
    if (offset <= total && total - offset >= 2) {
        member = offer_member(raw + 4u + offset, (uint16_t)(total - offset));
    }
#ifdef HI3372_NATIVE_MEDIA
    else {
        unsigned int irq = osal_irq_lock();
        classify_locked(&ingress.malformed);
        osal_irq_restore(irq);
    }
#endif
    if (!member)
        __real_hci_tl_gle_recv_icb_data_proc(instance, event, buffer);
    if (buffer)
        fsm_free(instance, event, buffer);
    if (member) {
        unsigned int irq = osal_irq_lock();
        --rx.in_flight;
        osal_irq_restore(irq);
    }
}
