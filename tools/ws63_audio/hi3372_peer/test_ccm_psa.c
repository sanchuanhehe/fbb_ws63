/* Offline public identifier check. Compile each header family separately.
 * No crypto operations, key handles, data buffers or device dependencies. */
#include <stdint.h>

#ifdef FANGGE_PSA_IDS
#include "psa/psa_crypto.h"

const uint32_t public_aes = PSA_KEY_TYPE_AES;
const uint32_t public_sm4 = PSA_KEY_TYPE_SM4;
const uint32_t public_ccm4 = PSA_ALG_AEAD_WITH_SHORTENED_TAG(PSA_ALG_CCM, 4);
#else
#include "common.h"
#include "psa_crypto_cipher.h"
#include <stdio.h>

extern const uint32_t public_aes, public_sm4, public_ccm4;

int main(void)
{
    const psa_algorithm_t mode = PSA_ALG_AEAD_WITH_SHORTENED_TAG(PSA_ALG_CCM, 4);
    if (public_aes != PSA_KEY_TYPE_AES || public_sm4 != 0x2405 || public_ccm4 != mode)
        return 1;
    size_t bits = 128;
    mbedtls_cipher_id_t id = MBEDTLS_CIPHER_ID_NONE;
    mbedtls_cipher_mode_t selected = MBEDTLS_MODE_NONE;
    psa_status_t aes = mbedtls_cipher_values_from_psa(mode, public_aes, &bits, &selected, &id);
    if (aes != PSA_SUCCESS || selected != MBEDTLS_MODE_CCM ||
        id != MBEDTLS_CIPHER_ID_AES || bits != 128)
        return 2;
    bits = 128;
    psa_status_t sm4 = mbedtls_cipher_values_from_psa(mode, public_sm4, &bits, &selected, &id);
    printf("CCM4 mapping AES=%d SM4=%d\n", (int)aes, (int)sm4);
    return sm4 == PSA_ERROR_NOT_SUPPORTED ? 0 : 3;
}
#endif
