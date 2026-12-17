#ifndef WS63_CCM_SELECTOR_H
#define WS63_CCM_SELECTOR_H
/* Private single-transaction observer. No runtime choice of addresses or masks. */
#include "ws63_parent_crypto.h"
#if defined(WS63_AUDIO_VENDOR_AC2) && (WS63_AUDIO_VENDOR_AC2 != 1 || defined(WS63_AUDIO_VENDOR_AC1) || \
    defined(WS63_AUDIO_PARENT_PROTECTION_PROBE) || defined(WS63_AUDIO_PCM_GFSK2M_AC1))
#error "AC2 observations require the stock protected responder alone"
#endif
#if WS63_AUDIO_VENDOR_CCM_SELECTOR != 1 || (!defined(WS63_AUDIO_VENDOR_AC2) && WS63_AUDIO_VENDOR_AC1 != 1) || \
    WS63_AUDIO_VENDOR_IV_LAST != 1 || WS63_AUDIO_VENDOR_LINK_CHECK != 1 || \
    WS63_AUDIO_VENDOR_INSTALL_CHECK != 1 || defined(WS63_AUDIO_VENDOR_PARENT_IV) || \
    defined(WS63_AUDIO_PCM_WRONG_KEY_ROLE)
#error "CCM1 requires the protected IV-last T comparison without parent-input substitution"
#endif
#if !defined(WS63_AUDIO_NATIVE_TEST) && (!defined(WS63_AUDIO_VENDOR_B2_WAKE) || \
    !defined(WS63_AUDIO_VENDOR_INSTALL) || !defined(WS63_AUDIO_PCM_SECURE))
#error "CCM1 requires the installed secure media path"
#endif

enum { WS63_CCM_INSTALL=0,WS63_CCM_TX=1,WS63_CCM_RX=2,
       WS63_CCM_TX32=3,WS63_CCM_RX32=4,WS63_CCM_SLOTS=5 };
enum { WS63_CCM_OWNER=1,WS63_CCM_CHANGED=2,WS63_CCM_PROTECTION=4,WS63_CCM_PD=8 };
typedef struct {
    uint16_t parent,child,parent_ctrl,child_ctrl,tx[3],rx[3];
} ws63_ccm_fields;
typedef struct {
    uint16_t event,index,offset,status,control,length;
    uint8_t kind,ordinal,bit6,reason;
    ws63_ccm_fields sample[2];
} ws63_ccm_point;
_Static_assert(sizeof(ws63_ccm_point)==56,"CCM selector row: <6H4B20H, no padding");
/* One paired source, 300 SDUs per direction. No received or transmitted
 * payload bytes. Keep producer order, including simultaneous returns. */
enum { WS63_CCM_LIMIT=300, WS63_CCM_WORDS=11, WS63_CCM_BATCH=3 };
typedef struct {
    uint16_t count,omitted;
    uint16_t data[WS63_CCM_LIMIT][WS63_CCM_WORDS];
} ws63_ccm_track;
typedef struct {
    uint32_t generation,epoch;
    uint16_t acb,iob;
    uint8_t mask,invalid,tx,rx;
    ws63_ccm_point rows[WS63_CCM_SLOTS];
    ws63_ccm_track tx_pd,rx_pd;
} ws63_ccm_log;

/* IRQ lock already held. TX after successful load; RX only for nonempty
 * DONE before native filtering. Null pd records a failed ownership check. */
void ws63_ccm_selector_pd_locked(uint32_t generation,uint16_t handle,const void *env,
    uint8_t kind,uint16_t event,uint16_t index,const volatile uint8_t *pd,uint16_t expected);
const ws63_ccm_log *ws63_ccm_selector_retired(const ws63_parent_crypto_observation *);
#endif
