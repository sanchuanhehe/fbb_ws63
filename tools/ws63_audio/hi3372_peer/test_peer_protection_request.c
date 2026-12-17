/* Compile this test and peer_protection_request.c once per diagnostic mode. */
#include "peer_protection_request.h"
#include "soc_osal.h"
#include <assert.h>
#include <stddef.h>
#if defined(__has_feature)
#if __has_feature(address_sanitizer)
#define TEST_PROTECTION_ASAN 1
#endif
#endif
#if defined(TEST_PROTECTION_ASAN) || defined(__SANITIZE_ADDRESS__)
#include <sanitizer/asan_interface.h>
#define POISON(p) __asan_poison_memory_region((p), 16)
#define UNPOISON(p) __asan_unpoison_memory_region((p), 16)
#else
#define POISON(p) ((void)0)
#define UNPOISON(p) ((void)0)
#endif

extern void __wrap_gle_aa_enable_encryption(void *);
static unsigned locked, delegated;
static bool revoke_during;
static uint8_t *expected;
static uint8_t expected_indicator;
#define result hi3372_pcm_protection_record
enum { HANDLE = 0x0102, MODE = HI3372_PROTECTION_MODE };

unsigned int osal_irq_lock(void)
{
    assert(!locked);
    return locked++;
}

void osal_irq_restore(unsigned int irq)
{
    assert(locked == 1 && !irq);
    locked = irq;
}

void __real_gle_aa_enable_encryption(void *request)
{
    assert(!locked && expected && request == expected && expected[20] == expected_indicator);
    unsigned irq = osal_irq_lock();
    assert(!hi3372_protection_submitted_locked());
    if (revoke_during) hi3372_protection_revoke_locked();
    osal_irq_restore(irq);
    ++delegated;
}

static bool arm(uint32_t generation, uint16_t handle, uint32_t mode)
{
    unsigned irq = osal_irq_lock();
    bool ok = hi3372_protection_arm_locked(generation, handle, mode);
    osal_irq_restore(irq);
    return ok;
}

static bool submitted(void)
{
    unsigned irq = osal_irq_lock();
    bool ok = hi3372_protection_submitted_locked();
    osal_irq_restore(irq);
    return ok;
}

static void fresh(void)
{
    assert(!locked);
    result = (hi3372_protection_record){ .magic = HI3372_PROTECTION_MAGIC, .version = 1,
                                        .size = HI3372_PROTECTION_SIZE };
    delegated = 0;
    revoke_during = false;
    assert(!submitted());
}

static void request(uint16_t handle, uint8_t algorithm, uint8_t kdf, uint8_t initial, uint8_t wanted)
{
    /* Only public synthetic bytes. Poison the entire opaque span, including
     * both boundaries, to detect widened public loads and full-object copies. */
    _Alignas(8) uint8_t storage[32];
    uint8_t *p = storage + 6;
    p[-1] = 0x59;
    p[0] = (uint8_t)handle;
    p[1] = (uint8_t)(handle >> 8);
    p[18] = algorithm;
    p[19] = kdf;
    p[20] = initial;
    p[21] = 0x37;
    expected = p;
    expected_indicator = wanted;
    unsigned before = delegated;
    POISON(p + 2);
    __wrap_gle_aa_enable_encryption(p);
    UNPOISON(p + 2);
    expected = NULL;
    assert(!locked && delegated == before + 1 && result.returned == delegated);
    assert(p[-1] == 0x59 && p[21] == 0x37 && p[20] == wanted);
    assert(p[0] == (uint8_t)handle && p[1] == (uint8_t)(handle >> 8));
    assert(p[18] == algorithm && p[19] == kdf);
}

static void mismatch(uint16_t handle, uint8_t algorithm, uint8_t kdf, uint8_t initial)
{
    fresh();
    assert(arm(1, HANDLE, MODE));
    request(handle, algorithm, kdf, initial, initial);
    assert(result.invalid == 1 && !result.armed && !result.selected && !submitted());
    request(HANDLE, 0, 0, 0, 0);
    assert(result.invalid == 2 && !result.selected && !submitted());
}

int main(void)
{
    assert(result.magic == 0x50525131 && result.version == 1 && result.size == 48);
    assert(arm(1, HANDLE, MODE) && result.armed && !submitted());
    request(HANDLE, 0, 0, 0, MODE);
    assert(result.generation == 1 && result.handle == HANDLE && result.mode == MODE);
    assert(submitted() && !result.armed && !result.invalid && !result.revoked);
    request(HANDLE, 0, 0, 0, 0);
    assert(result.calls == 2 && result.selected == 1 && result.invalid == 1 && !submitted());
    assert(!arm(2, HANDLE, MODE));

    mismatch(HANDLE ^ 1, 0, 0, 0);
    mismatch(HANDLE ^ 0x100, 0, 0, 0);
    mismatch(HANDLE, 1, 0, 0);
    mismatch(HANDLE, 0, 1, 0);
    mismatch(HANDLE, 0xff, 0, 0);
    mismatch(HANDLE, 0, 0, 1);
    mismatch(HANDLE, 0, 0, 2);
    mismatch(HANDLE, 0, 0, 3);

    fresh();
    request(HANDLE, 0, 0, 0, 0);
    assert(result.invalid && !arm(1, HANDLE, MODE));
    fresh();
    assert(!arm(0, HANDLE, MODE) && !arm(1, HANDLE, MODE));
    fresh();
    assert(!arm(1, UINT16_MAX, MODE));
    fresh();
    assert(!arm(1, HANDLE, MODE ^ 1));
    fresh();
    assert(!arm(1, HANDLE, 2));
    fresh();
    assert(arm(1, HANDLE, MODE) && !arm(2, HANDLE, MODE));
    request(HANDLE, 0, 0, 0, 0);
    assert(!result.selected && !submitted());
    fresh();
    assert(arm(1, HANDLE, MODE));
    unsigned irq = osal_irq_lock();
    hi3372_protection_revoke_locked();
    hi3372_protection_revoke_locked();
    osal_irq_restore(irq);
    request(HANDLE, 0, 0, 0, 0);
    assert(result.revoked == 1 && !result.selected && !submitted() && !arm(1, HANDLE, MODE));
    fresh();
    assert(arm(1, HANDLE, MODE));
    revoke_during = true;
    request(HANDLE, 0, 0, 0, MODE);
    assert(result.revoked && result.returned == 1 && !submitted());
    fresh();
    assert(arm(1, HANDLE, MODE));
    __wrap_gle_aa_enable_encryption(NULL);
    assert(!locked && !delegated && result.invalid && !result.selected && !submitted());
    return 0;
}
