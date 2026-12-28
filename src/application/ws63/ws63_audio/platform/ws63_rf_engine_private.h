/* Private to the synthetic 309 parent owner. The independent SDK
 * MCIPHER path checks a public Annex F vector before it may measure a
 * retired, locally generated ramp. There is no caller-supplied key, data,
 * nonce, packet number, direction or cryptographic output interface. */
#include "kapi_km.h"
#include "cipher.h"
#include "km.h"
#include "security_sha256.h"
#include <stddef.h>
#include <string.h>

#if defined(CRYPTO_CCM_TRACE_ENABLE) || defined(CONFIG_SECURITY_UNIFIED_SUPPORT_DEEP_SLEEP)
#error "Review SDK tracing and SHA finish cleanup before using this fixed diagnostic"
#endif

enum { F_ENCODE=1, F_DECODE=2, F_REJECT=4, F_DIGEST=8,
       RF_PUBLIC_OK=0x0f0f, RF_MEDIA=320, RF_SEALED=324 };
enum { MSG = 17, TAG = 4, WIRE = MSG + TAG, SHA = 32 };

static const uint8_t annex_key[16] = {
    0x78,0x03,0xe5,0xc6,0x08,0x07,0x00,0x00,0xbd,0x80,0x1c,0xf3,
    0xcf,0x11,0xa1,0xf4,
};
static const uint8_t annex_nonce[13] = {
    0x00,0x00,0x7a,0xef,0x1b,0x00,0x00,0x00,0x00,0x00,0x00,0x00,
    0x00,
};
static const uint8_t annex_plain[17] = {
    0x00,0x01,0x02,0x03,0x04,0x05,0x06,0x07,0x08,0x09,0x0a,0x0b,
    0x0c,0x0d,0x0e,0x0f,0x10,
};
static const uint8_t annex_wire[21] = {
    0x7c,0x5d,0x84,0xab,0x12,0x28,0xff,0x2c,0x32,0x1d,0x3e,0xcf,
    0xd2,0x3f,0xee,0x61,0x4e,0x8a,0x85,0x6a,0x16,
};
static const uint8_t annex_digest[32] = {
    0xf2,0x0f,0x4b,0x9f,0xcd,0x78,0xfb,0x0b,0x08,0x37,0xf1,0x1c,
    0x0e,0xa4,0xf8,0x35,0xaf,0x34,0xc2,0x60,0x02,0xd4,0x38,0x26,
    0xf7,0xad,0x54,0x51,0x48,0x87,0x6b,0x03,
};

/* Only the buffers below can reach the driver. They live until cleanup. */
typedef struct {
    _Alignas(32) uint8_t src[RF_MEDIA], dst[RF_MEDIA], observed[352], digest[SHA];
    _Alignas(32) uint8_t aad;
    _Alignas(32) uint8_t key[16], nonce[13], tag[TAG];
    _Alignas(32) ws63_rf_digest_pair pair;
    uint32_t slot, klad, cipher;
    crypto_klad_clear_key clear;
    uapi_drv_cipher_symc_ctrl_t ctrl;
    uapi_drv_cipher_symc_config_aes_ccm_gcm_t params;
    uapi_drv_cipher_buf_attr_t in, out;
} annex_work;
static annex_work rf_work; /* Single task, one operation at a time, never DMA from EM. */
_Static_assert(sizeof(rf_work.key)==16 && sizeof(annex_key)==sizeof(rf_work.key),
               "AC2 receipt requires exactly one 128-bit value");

/* This is the private verifier's input boundary. The Controller callback
 * presents the reverse of the 16-byte CMAC output. KLAD takes the API
 * order used for the published AES vector. The source never aliases w.
 * Use a single entry for the public check and the bound local TX. */
static __attribute__((noinline)) void rf_import_ac2(annex_work *w,const uint8_t controller[16])
{
    for(size_t i=0;i<sizeof(w->key);++i)
        w->key[i]=controller[sizeof(w->key)-1u-i];
}
_Static_assert(offsetof(annex_work,key)%4==0, "KLAD only reads aligned words");
_Static_assert(offsetof(annex_work,pair)%32==0 && sizeof(ws63_rf_digest_pair)==64,
               "Both digest outputs have the same alignment as the public vector");

static void rf_wipe(void *memory, size_t count)
{
    volatile uint8_t *p = memory;
    while (count--) *p++ = 0;
}

static const uapi_drv_klad_attr_t key_attr = {
    .key_cfg = {.engine=UAPI_DRV_KLAD_ENGINE_AES, .encrypt_support=true, .decrypt_support=true},
    .key_sec_cfg = {.src_buf_non_sec_support=true, .dest_buf_non_sec_support=true}
};
static const uapi_drv_cipher_symc_attr_t symc_attr = {
    .symc_alg=UAPI_DRV_CIPHER_SYMC_ALG_AES, .work_mode=UAPI_DRV_CIPHER_SYMC_WORK_MODE_CCM,
    .symc_type=UAPI_DRV_CIPHER_SYMC_TYPE_NORMAL, .is_long_term=true
};

#define TRY(step, call, fail) do { if ((call) != ERRCODE_SUCC) { \
    result |= (uint32_t)(step) << 16; goto fail; } } while (0)
#define DROP(bit, call) do { if ((call) != ERRCODE_SUCC) result |= UINT32_C(1) << (bit); } while (0)
#define CHECKED(flag) ((uint32_t)(flag) << 8)

static uint32_t rf_load_slot(annex_work *w)
{
    uint32_t result = 0;
    /* Pin the SDK owner-checked KAPI. The UAPI shim adds a non-erased
     * temporary copy. This build excludes deep sleep. Keep all KLAD
     * ownership, attachment, attribute, order and length checks. */
    w->clear.key = w->key;
    w->clear.key_length = sizeof(w->key);
    TRY(4, uapi_drv_klad_create(&w->klad), end);
    TRY(5, uapi_drv_klad_attach(w->klad, UAPI_DRV_KLAD_DEST_MCIPHER, w->slot), destroy);
    TRY(6, uapi_drv_klad_set_attr(w->klad, &key_attr), detach);
    TRY(7, kapi_klad_set_clear_key(w->klad, &w->clear), detach);
detach:
    DROP(24, uapi_drv_klad_detach(w->klad, UAPI_DRV_KLAD_DEST_MCIPHER, w->slot));
destroy:
    DROP(25, uapi_drv_klad_destroy(w->klad));
end:
    rf_wipe(w->key, sizeof(w->key));
    return result;
}

/* The SDK provides the computed tag, not a CCM verify operation.
 * Never publish unauthenticated output, even for this public example. */
static bool valid_tag_or_erase(annex_work *w)
{
    unsigned different = 0;
    for (size_t i=0; i<TAG; ++i) different |= w->tag[i] ^ annex_wire[MSG+i];
    if (different) rf_wipe(w->dst, sizeof(w->dst));
    return different == 0;
}

/* Only public_test may decrypt, and only the published Annex F bytes.
 * For a real TX the caller has already bound the single local test frame.
 * Free the slot on every path before publishing even an internal digest.
 * A cleanup failure poisons this entire set of receipts. */
static uint32_t rf_measure(int public_test)
{
    const uint32_t n = public_test ? MSG : RF_MEDIA;
    annex_work *const current=&rf_work;
    if (public_test) {
        memcpy(current->src,annex_plain,MSG);
        memcpy(current->key,annex_key,sizeof(current->key));
        memcpy(current->nonce,annex_nonce,sizeof(current->nonce));
    }
    uint32_t result = 0;
    TRY(1, uapi_drv_km_init(), done);
    TRY(2, uapi_drv_cipher_symc_init(), km);
    TRY(3, uapi_drv_keyslot_create(&current->slot, UAPI_DRV_KEYSLOT_TYPE_MCIPHER), symc);
    result = rf_load_slot(current);
    if (result) goto slot;
    TRY(8, uapi_drv_cipher_symc_create(&current->cipher, &symc_attr), slot);
    TRY(9, uapi_drv_cipher_symc_attach(current->cipher, current->slot), destroy);
    current->in.virt_addr = current->src;
    current->in.phys_addr = (uintptr_t)current->src;
    current->out.virt_addr = current->dst;
    current->out.phys_addr = (uintptr_t)current->dst;
    current->params.aad_buf.virt_addr = &current->aad;
    current->params.aad_buf.phys_addr = (uintptr_t)&current->aad;
    current->in.buf_sec = current->out.buf_sec = current->params.aad_buf.buf_sec = UAPI_DRV_CIPHER_BUF_NONSECURE;
    current->params.aad_len = 1; /* One zero octet, with length added by the driver. */
    current->params.data_len = n;
    current->params.tag_len = TAG;
    current->ctrl.symc_alg = symc_attr.symc_alg;
    current->ctrl.work_mode = symc_attr.work_mode;
    current->ctrl.symc_key_length = UAPI_DRV_CIPHER_SYMC_KEY_128BIT;
    current->ctrl.key_parity = UAPI_DRV_CIPHER_SYMC_KEY_EVEN;
    current->ctrl.symc_bit_width = UAPI_DRV_CIPHER_SYMC_BIT_WIDTH_128BIT;
    current->ctrl.iv_change_flag = UAPI_DRV_CIPHER_SYMC_CCM_IV_CHANGE_START;
    current->ctrl.iv_length = sizeof(annex_nonce);
    memcpy(current->ctrl.iv,current->nonce,sizeof(current->nonce));
    current->ctrl.param = &current->params;

    TRY(10, uapi_drv_cipher_symc_set_config(current->cipher, &current->ctrl), detach);
    TRY(11, uapi_drv_cipher_symc_encrypt(current->cipher, &current->in, &current->out, n), detach);
    TRY(12, uapi_drv_cipher_symc_get_tag(current->cipher, current->tag, TAG), detach);
    memcpy(current->observed,current->dst,n);
    memcpy(current->observed+n,current->tag,TAG);
    if (!public_test) {
        TRY(13, uapi_drv_cipher_hash_init(), detach);
        TRY(14, uapi_drv_cipher_sha256(current->observed,RF_MEDIA,current->pair.body,SHA), hash);
        TRY(18, uapi_drv_cipher_sha256(current->observed,RF_SEALED,current->pair.frame,SHA), hash);
        goto hash;
    }
    result |= CHECKED(F_ENCODE);
    if (memcmp(current->observed, annex_wire, WIRE)) goto detach;
    result |= F_ENCODE;

    /* Hash the complete observed 21 bytes before reusing the tag storage. */
    TRY(13, uapi_drv_cipher_hash_init(), detach);
    TRY(14, uapi_drv_cipher_sha256(current->observed, WIRE, current->digest, SHA), hash);
    result |= CHECKED(F_DIGEST);
    if (!memcmp(current->digest, annex_digest, SHA)) result |= F_DIGEST;
hash:
    DROP(26, uapi_drv_cipher_hash_deinit());
    if (!public_test) goto detach;
    if (result != (F_ENCODE|F_DIGEST|CHECKED(F_ENCODE|F_DIGEST))) goto detach;

    memcpy(current->src, annex_wire, MSG);
    rf_wipe(current->dst, sizeof(current->dst));
    rf_wipe(current->tag, sizeof(current->tag));
    TRY(15, uapi_drv_cipher_symc_set_config(current->cipher, &current->ctrl), detach);
    TRY(16, uapi_drv_cipher_symc_decrypt(current->cipher, &current->in, &current->out, MSG), detach);
    TRY(17, uapi_drv_cipher_symc_get_tag(current->cipher, current->tag, TAG), detach);
    result |= CHECKED(F_DECODE);
    if (!valid_tag_or_erase(current) || memcmp(current->dst, annex_plain, MSG)) goto detach;
    result |= F_DECODE;

    /* Only the local verifier sees the fixed one-bit mismatch. */
    current->tag[0] ^= 1;
    result |= CHECKED(F_REJECT);
    if (!valid_tag_or_erase(current)) {
        unsigned residue = 0;
        for (size_t i=0; i<sizeof(current->dst); ++i) residue |= current->dst[i];
        if (!residue) result |= F_REJECT;
    }
detach:
    DROP(27, uapi_drv_cipher_symc_detach(current->cipher, current->slot));
destroy:
    DROP(28, uapi_drv_cipher_symc_destroy(current->cipher));
slot:
    DROP(29, uapi_drv_keyslot_destroy(current->slot));
symc:
    DROP(30, uapi_drv_cipher_symc_deinit());
km:
    DROP(31, uapi_drv_km_deinit());
done:
    /* The caller consumes the private result in the same task, then wipes
     * the entire fixed workspace even if validation or release failed. */
    rf_wipe(current->key, sizeof(current->key));
    rf_wipe(current->nonce, sizeof(current->nonce));
    rf_wipe(&current->ctrl, sizeof(current->ctrl));

    return result;
}

#undef TRY
#undef DROP
#undef CHECKED
