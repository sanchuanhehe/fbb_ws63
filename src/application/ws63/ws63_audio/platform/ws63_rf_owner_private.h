/* Single-boot, second-node synthetic fixture. Included only by the parent
 * owner. Nothing here installs a key, IV or counter in the radio. */
#if !defined(WS63_AUDIO_VENDOR_INSTALL_CHECK) || !defined(WS63_AUDIO_VENDOR_AC2) || \
    !defined(WS63_AUDIO_VENDOR_TX_RETIRE) || !defined(WS63_AUDIO_PCM_SECURE) || \
    defined(WS63_AUDIO_PCM_TX_UNALIGNED_PROBE) || defined(WS63_AUDIO_VENDOR_PARENT_IV) || \
    defined(WS63_AUDIO_PCM_TX_BLOCK_START) || \
    defined(WS63_AUDIO_PCM_WRONG_KEY_ROLE) || defined(WS63_AUDIO_PCM_BODY_TRANSPORT)
#error "Radio receipt requires the isolated, normally protected AC2 follower"
#endif
#include "at.h"
#include "ws63_rf_proof.h"
_Static_assert(WS63_TX_STORAGE_ALIGNMENT==4u,"RF trial requires the existing aligned path");
#include "ws63_rf_receipt.h"
#include "ws63_rf_engine_private.h"
#include "ws63_rf_public_long_private.h"

static ws63_rf_receipts rf;
static uint32_t rf_checked,rf_selected,rf_unchanged,rf_late,rf_late_mask;
static uint16_t rf_last;
static uint8_t rf_started,rf_ready,rf_busy,rf_claimed;
static volatile uint8_t rf_wait;

/* The comparison accepts exactly one pair of hashes of a preselected
 * passive capture. It cannot run a cipher. No AT handler is registered
 * before all parent copies have been erased. */
typedef struct { uint32_t para_map; const uint8_t *text; } receipt_args;
static const at_para_parse_syntax_t receipt_syntax[] = {{
    /* The normal string parser folds the argument to upper case unless
     * FIX_CASE is set. Keep the single-use lower-case comparison exact. */
    .type=AT_SYNTAX_TYPE_STRING,.last=true,
    .attribute=AT_SYNTAX_ATTR_MAX_LENGTH|AT_SYNTAX_ATTR_FIX_CASE,
    .entry.string.max_length=128,.offset=offsetof(receipt_args,text)
}};
static int rf_claim(int expire,uint64_t now)
{
    unsigned k=osal_irq_lock();
    int permitted=rf_wait && rf.closed && !rf_claimed && !owner && !rf_busy &&
        (!expire || now>=rf.until);
    if(permitted) {rf_claimed=1;rf_wait=0;}
    osal_irq_restore(k);
    return permitted;
}
static at_ret_t receipt_set(const void *arg)
{
    const receipt_args *args=arg;
    if(osal_in_interrupt() || !rf_claim(0,0))return AT_RET_PROGRESS_BLOCK;
    ws63_rf_digest_pair air={0};
    int parsed=args && args->para_map==1 && ws63_rf_decode(args->text,&air);
    ws63_rf_match m=ws63_rf_compare(&rf,parsed?&air:NULL,uapi_tcxo_get_us());
    ws63_rf_erase(&air,sizeof(air));
    osal_printk("[AUDIOCTRL] RF_COMPARE version=1 parsed=%d unique=%u full=%u ticket=%u event=%u pd=%u f=%u unchanged=%u selected=%u scope=local-T-only irq=0\r\n",
        parsed,m.consistent,m.frame_matches,m.ticket,m.event,m.pd,m.offset,m.unchanged,m.selected);
    return AT_RET_OK;
}
static const at_cmd_entry_t receipt_cmd[]={{
    .name="PCMRF",.cmd_id=0x7e35,.syntax=receipt_syntax,.set=receipt_set
}};
void ws63_rf_proof_expire(void)
{
    if(!rf_wait)return;
    uint64_t now=uapi_tcxo_get_us();
    if(rf_claim(1,now))(void)ws63_rf_compare(&rf,NULL,now);
}

int ws63_rf_proof_boot(void)
{
    if(rf_started || owner || osal_in_interrupt())return 0;
    rf_started=1;
    uint32_t status=rf_measure(1);
    rf_wipe(&rf_work,sizeof(rf_work));
    osal_printk("[AUDIOCTRL] RF_KAT version=1 status=%u passed=%u scope=public-Annex-F-AES irq=0\r\n",
        (unsigned)status,(unsigned)(status==RF_PUBLIC_OK));
    if(status!=RF_PUBLIC_OK)return 0;
    rf_public_check c=rf_public_long();
    rf_ready=(uint8_t)rf_public_passed(&c);
    osal_printk("[AUDIOCTRL] RF_IMPORT_KAT version=1 public_ac2=%u irq=0\r\n",(unsigned)c.imported);
    osal_printk("[AUDIOCTRL] RF_MEDIA_KAT version=1 status=%u body=%u tag=%u body_sha=%u frame_sha=%u cleared=%u passed=%u irq=0\r\n",
        (unsigned)c.status,(unsigned)c.body,(unsigned)c.tag,(unsigned)c.body_sha,
        (unsigned)c.frame_sha,(unsigned)c.cleared,(unsigned)rf_ready);
    return rf_ready;
}

/* This observer must never call a live predicate that invalidates the
 * parent's state. Recheck the same sealed install before and after use. */
static int rf_bound(const ws63_parent_crypto *p)
{
    if(!rf_dts_delivery || !p || p!=owner || p->generation!=1 || p->claim_epoch!=1 || p->iso_handle!=1 ||
       !p->claim_installed || !p->iso_active || !p->iso_env || p->fault ||
       !p->sealed || !p->iv_complete || !p->claim_id || !rf_sync ||
       p->observation.id!=p->claim_id || p->observation.role!=1 ||
       p->observation.installed!=1 || p->parent_mask==rf_sync ||
       !ws63_native_llcp_parent_alive(p->acb,1) || evt_task_comm_env_get(1)!=p->iso_env)
        return 0;
    volatile uint16_t *s=sed(1);
    return ac2_enabled(p,sed(p->acb)) && ac2_enabled(p,s) &&
        (s[0]&31u)==5u && s[3]==(uint16_t)rf_sync && s[4]==(uint16_t)(rf_sync>>16) &&
        ws63_child_install_matches(p,s,rf_sync);
}

void ws63_rf_proof_take(const ws63_native_tx_result *r,int unchanged)
{
    if(!rf_ready || rf.closed || rf_busy || rf.error || osal_in_interrupt() ||
       !r || r->generation!=1 || r->source_generation!=1 || r->length!=RF_MEDIA ||
       !r->ticket || r->ticket>WS63_RF_TICKETS || r->retire_context || !r->raw_valid ||
       r->result!=AUDIO_E_TX_UNCONFIRMED || r->wire_sequence ||
       !r->native_event || r->wire_counter!=r->native_event ||
       r->packet_counter!=r->wire_counter+1u)return;
    const ws63_tx_pd_snapshot *d=&r->pd;
    if(d->handle!=1 || d->armed!=1 || d->observed!=1 || d->native_result ||
       d->callback!=r->native_event || d->event!=r->native_event || !d->pd ||
       (d->offset&3u) || d->original+2u!=d->offset || d->program4!=d->offset ||
       d->pd4!=d->offset || d->program24!=RF_SEALED || d->pd24!=RF_SEALED ||
       d->sed100!=26 || d->sed156!=13)return;
    const uint32_t bit=UINT32_C(1)<<(r->ticket-1u);
    unsigned k=osal_irq_lock();
    const ws63_parent_crypto *p=owner;
    if((rf_checked&bit) || !rf_bound(p)) {osal_irq_restore(k);return;}
    rf_checked|=bit;
    /* Two safe retirements can be collected out of program order. Do not
     * issue a second reference for any already-used counter. */
    if(r->native_event<=rf_last) {osal_irq_restore(k);return;}
    rf_last=r->native_event;
    rf_busy=1;
    _Static_assert(sizeof(p->session_key)==sizeof(rf_work.key),"Unexpected Controller AC2 width");
    rf_import_ac2(&rf_work,p->session_key);
    memcpy(rf_work.nonce+5,p->iv_basis,sizeof(p->iv_basis));
    osal_irq_restore(k);

    /* Standard §9.3.1.3 candidate: SN=0, BN=1, T after G, one
     * child-specific FT1 adjustment. Never probe other inputs. */
    for(unsigned i=0;i<5;i++)rf_work.nonce[i]=(uint8_t)(r->wire_counter>>(8*i));
    for(unsigned i=0;i<4;i++)rf_work.nonce[5+i]^=(uint8_t)(rf_sync>>(8*i));
    for(unsigned i=0;i<160;i++) {
        uint16_t x=ws63_rf_sample(r->ticket,i);
        rf_work.src[2*i]=(uint8_t)x;rf_work.src[2*i+1]=(uint8_t)(x>>8);
    }
    uint64_t before=uapi_tcxo_get_us();
    uint32_t result=rf_measure(0);
    uint64_t after=uapi_tcxo_get_us();
    k=osal_irq_lock();
    if(result)rf.error=result;
    else if(rf_bound(p)) {
        ws63_rf_ticket *t=&rf.rows[r->ticket-1u];
        t->digests=rf_work.pair;t->event=d->event;t->pd=d->pd;t->offset=d->offset;
        t->unchanged=(uint8_t)!!unchanged;
        t->selected=(uint8_t)(d->head==d->pd && d->head_end==d->pd);
        t->valid=1;rf.used|=bit;rf.eligible++;
        if(t->selected)rf_selected|=bit;
        if(t->unchanged)rf_unchanged|=bit;
        if(!before || after<before || after-before>=2000u) {
            ++rf_late;
            rf_late_mask|=bit;
        }
    }
    osal_irq_restore(k);
    rf_wipe(&rf_work,sizeof(rf_work));
    rf_busy=0;
}

void ws63_rf_proof_retire(void)
{
    if(owner || !rf_ready || rf.closed || rf_busy || osal_in_interrupt())return;
    rf_ready=0;rf.closed=1;
    uint64_t now=uapi_tcxo_get_us();
    int ok=rf.eligible && !rf.error && now && now<=UINT64_MAX-UINT64_C(1800000000);
    if(ok)ok=uapi_at_cmd_table_register(receipt_cmd,1,sizeof(receipt_args))==ERRCODE_SUCC;
    if(ok) {rf.until=now+UINT64_C(1800000000);rf_wait=1;}
    else (void)ws63_rf_compare(&rf,NULL,now);
    osal_printk("[AUDIOCTRL] RF_RECEIPTS version=1 used=%u eligible=%u checked=%u selected=%u unchanged=%u over2ms=%u error=%u ready=%u irq=0\r\n",
        (unsigned)rf.used,(unsigned)rf.eligible,(unsigned)rf_checked,(unsigned)rf_selected,
        (unsigned)rf_unchanged,(unsigned)rf_late,(unsigned)rf.error,(unsigned)ok);
    osal_printk("[AUDIOCTRL] RF_CHECK_TIME version=1 dts_delivery=%u over2ms_mask=%u irq=0\r\n",
        (unsigned)rf_dts_delivery,(unsigned)rf_late_mask);
}
