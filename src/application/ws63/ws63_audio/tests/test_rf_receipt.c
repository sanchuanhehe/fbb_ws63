/* Host-only RF proof fixture. Real SDK declarations, no radio or SDK library.
 * Drivers accept only the public Annex F example and the fixed synthetic
 * second-node ticket 32 below. Driver responses are known answers, not
 * measurements. A body hit alone says nothing about MIC verification. */
#include <assert.h>
#include <stdio.h>
#include "ws63_rf_receipt.h"
#include "ws63_rf_engine_private.h"
#include "ws63_rf_public_long_private.h"

_Static_assert(WS63_RF_TICKETS==32 && WS63_RF_DIGEST==32, "fixed isolated fixture");
_Static_assert(RF_MEDIA==320 && RF_SEALED==324 && MSG==17 && WIRE==21, "fixed lengths");

static int zeroed(const void *data,size_t n)
{
    const uint8_t *p=data;
    for (size_t i=0;i<n;i++) if (p[i]) return 0;
    return 1;
}

enum { SLOT=42, LOADER=43, CHANNEL=44 };
static unsigned fail_at, corrupt, releases, owners, next_step, configured;

static bool media;
static uint8_t plain[320];

static bool fault(unsigned step)
{
    if (media && next_step == 15) next_step=18;
    assert(step == next_step++);
    return step == fail_at;
}
static errcode_t acquire(unsigned stage, unsigned bit)
{
    const unsigned flag = 1u << bit;
    assert(!(owners & flag));
    if (fault(stage)) return ERRCODE_FAIL;
    owners |= flag;
    return ERRCODE_SUCC;
}
static errcode_t release_one(unsigned bit)
{
    const unsigned flag = 1u << bit;
    assert(owners & flag);
    assert(!(releases & flag));
    releases |= flag;
    owners &= ~flag; /* a release was attempted, including on a reported error */
    return fail_at == bit ? ERRCODE_FAIL : ERRCODE_SUCC;
}
static errcode_t simulated(unsigned step)
{
    return fault(step) ? ERRCODE_FAIL : ERRCODE_SUCC;
}

errcode_t uapi_drv_km_init(void) { return acquire(1,31); }
errcode_t uapi_drv_cipher_symc_init(void) { return acquire(2,30); }
errcode_t uapi_drv_keyslot_create(uint32_t *slot, uapi_drv_keyslot_type_t type)
{
    assert(type == UAPI_DRV_KEYSLOT_TYPE_MCIPHER);
    *slot = SLOT;
    return acquire(3,29);
}
errcode_t uapi_drv_klad_create(uint32_t *handle) { *handle=LOADER; return acquire(4,25); }
errcode_t uapi_drv_klad_attach(uint32_t handle, uapi_drv_klad_dest_t dest, uint32_t slot)
{
    assert(handle==LOADER && dest==UAPI_DRV_KLAD_DEST_MCIPHER && slot==SLOT);
    return acquire(5,24);
}
errcode_t uapi_drv_klad_set_attr(uint32_t handle,const uapi_drv_klad_attr_t *attr)
{
    assert(handle==LOADER && attr->key_cfg.engine==UAPI_DRV_KLAD_ENGINE_AES);
    assert(attr->key_cfg.encrypt_support && attr->key_cfg.decrypt_support);
    assert(attr->key_sec_cfg.src_buf_non_sec_support && attr->key_sec_cfg.dest_buf_non_sec_support);
    return simulated(6);
}
td_s32 kapi_klad_set_clear_key(td_handle handle,const crypto_klad_clear_key *key)
{
    assert(handle==LOADER && key->key_length==16 && !key->key_parity);
    assert(!memcmp(key->key,annex_key,16));
    assert(key==&rf_work.clear && key->key==rf_work.key);
    return fault(7) ? -1 : 0;
}
errcode_t uapi_drv_klad_detach(uint32_t handle,uapi_drv_klad_dest_t dest,uint32_t slot)
{
    assert(handle==LOADER && dest==UAPI_DRV_KLAD_DEST_MCIPHER && slot==SLOT);
    return release_one(24);
}
errcode_t uapi_drv_klad_destroy(uint32_t handle)
{
    assert(handle==LOADER && !(owners&(1u<<24)));
    return release_one(25);
}
errcode_t uapi_drv_cipher_symc_create(uint32_t *handle,const uapi_drv_cipher_symc_attr_t *attr)
{
    assert(!(owners&((1u<<24)|(1u<<25))));
    assert(attr->work_mode==UAPI_DRV_CIPHER_SYMC_WORK_MODE_CCM && attr->symc_alg==UAPI_DRV_CIPHER_SYMC_ALG_AES);
    assert(attr->symc_type==UAPI_DRV_CIPHER_SYMC_TYPE_NORMAL && attr->is_long_term);
    assert(zeroed(rf_work.key,sizeof(rf_work.key)));
    *handle=CHANNEL;
    return acquire(8,28);
}
errcode_t uapi_drv_cipher_symc_attach(uint32_t handle,uint32_t slot)
{
    assert(handle==CHANNEL && slot==SLOT);
    return acquire(9,27);
}
errcode_t uapi_drv_cipher_symc_set_config(uint32_t handle,const uapi_drv_cipher_symc_ctrl_t *c)
{
    assert(handle==CHANNEL && (owners&(1u<<27)));
    assert(c->work_mode==UAPI_DRV_CIPHER_SYMC_WORK_MODE_CCM && c->symc_alg==UAPI_DRV_CIPHER_SYMC_ALG_AES);
    assert(c->symc_key_length==UAPI_DRV_CIPHER_SYMC_KEY_128BIT && c->key_parity==UAPI_DRV_CIPHER_SYMC_KEY_EVEN);
    assert(c->symc_bit_width==UAPI_DRV_CIPHER_SYMC_BIT_WIDTH_128BIT);
    assert(c->iv_change_flag==UAPI_DRV_CIPHER_SYMC_CCM_IV_CHANGE_START && c->iv_length==13);
    assert(!memcmp(c->iv,media ? media_nonce : annex_nonce,13));
    const uapi_drv_cipher_symc_config_aes_ccm_gcm_t *p = c->param;
    assert(p->aad_len==1 && p->data_len==(media ? 320u : 17u) && p->tag_len==4);
    assert(p->aad_buf.virt_addr && !*(const uint8_t *)p->aad_buf.virt_addr);
    assert(p->aad_buf.phys_addr==(uintptr_t)p->aad_buf.virt_addr && p->aad_buf.buf_sec==UAPI_DRV_CIPHER_BUF_NONSECURE);
    return simulated(++configured==1 ? 10 : 15);
}
static void check_io(const uapi_drv_cipher_buf_attr_t *a)
{
    assert(a->virt_addr && a->phys_addr==(uintptr_t)a->virt_addr);
    assert(!(a->phys_addr&31u) && a->buf_sec==UAPI_DRV_CIPHER_BUF_NONSECURE);
}
errcode_t uapi_drv_cipher_symc_encrypt(uint32_t handle,const uapi_drv_cipher_buf_attr_t *in,
    const uapi_drv_cipher_buf_attr_t *out,uint32_t len)
{
    assert(handle==CHANNEL && len==(media ? 320u : 17u) && configured==1);
    check_io(in);check_io(out);
    assert(!memcmp(in->virt_addr,media ? plain : annex_plain,len));
    memcpy(out->virt_addr,media ? media_wire : annex_wire,len);
    if (corrupt==1) ((uint8_t *)out->virt_addr)[16]^=1;
    return simulated(11);
}
errcode_t uapi_drv_cipher_symc_decrypt(uint32_t handle,const uapi_drv_cipher_buf_attr_t *in,
    const uapi_drv_cipher_buf_attr_t *out,uint32_t len)
{
    assert(!media && handle==CHANNEL && len==17 && configured==2);
    assert(zeroed(out->virt_addr,320) && zeroed(rf_work.tag,4));
    check_io(in);check_io(out);
    assert(!memcmp(in->virt_addr,annex_wire,17));
    memcpy(out->virt_addr,annex_plain,17);
    if (corrupt==4) ((uint8_t *)out->virt_addr)[16]^=1;
    return simulated(16);
}
errcode_t uapi_drv_cipher_symc_get_tag(uint32_t handle,uint8_t *tag,uint32_t len)
{
    assert(handle==CHANNEL && len==4 && !((uintptr_t)tag&3u));
    if (!(corrupt==6 && configured==2)) memcpy(tag,media ? media_wire+320 : annex_wire+17,4);
    if ((configured==1 && corrupt==2)||(configured==2 && corrupt==5)) tag[3]^=1;
    return simulated(configured==1 ? 12 : 17);
}
errcode_t uapi_drv_cipher_hash_init(void) { return acquire(13,26); }
errcode_t uapi_drv_cipher_sha256(const uint8_t *src,uint32_t len,uint8_t *out,uint32_t size)
{
    assert(size==32 && (owners&(1u<<26)) && src==rf_work.observed);
    if (media) {
        bool first=next_step==14;
        assert(len==(first ? 320u : 324u) && !memcmp(src,media_wire,len));
        assert(out==(first ? rf_work.pair.body : rf_work.pair.frame));
        memcpy(out,first ? media_body_sha : media_frame_sha,32);
        /* The input was independently copied to observed before either hash.
         * Change just one returned result to exercise each startup gate. */
        if(!first && corrupt==7)rf_work.dst[319]^=1;
        if(!first && corrupt==8)rf_work.tag[3]^=1;
        if(corrupt==(first ? 9u : 10u))out[31]^=1;
        return simulated(first ? 14 : 18);
    }
    assert(len==21 && out==rf_work.digest && !memcmp(src,annex_wire,21));
    memcpy(out,annex_digest,32);
    if (corrupt==3) out[31]^=1;
    return simulated(14);
}
errcode_t uapi_drv_cipher_hash_deinit(void) { return release_one(26); }
errcode_t uapi_drv_cipher_symc_detach(uint32_t handle,uint32_t slot)
{
    assert(handle==CHANNEL && slot==SLOT && !(owners&(1u<<26)));
    return release_one(27);
}
errcode_t uapi_drv_cipher_symc_destroy(uint32_t handle)
{
    assert(handle==CHANNEL && !(owners&(1u<<27)));
    return release_one(28);
}
errcode_t uapi_drv_keyslot_destroy(uint32_t slot)
{
    assert(slot==SLOT && !(owners&0x1f000000u));
    return release_one(29);
}
errcode_t uapi_drv_cipher_symc_deinit(void)
{
    assert(!(owners&0x3f000000u));
    return release_one(30);
}
errcode_t uapi_drv_km_deinit(void)
{
    assert(owners==0x80000000u);
    return release_one(31);
}

/* Emulate only the private caller's workspace lifetime, never its live inputs. */
static ws63_rf_digest_pair run(bool use_media,unsigned inject,unsigned change,uint32_t want)
{
    assert(!owners && zeroed(&rf_work,sizeof(rf_work)));
    media=use_media;
    fail_at=inject;
    corrupt=change;
    releases=configured=0;
    next_step=1;
    if (media) {
        memcpy(rf_work.key,annex_key,sizeof(annex_key));
        memcpy(rf_work.nonce,media_nonce,sizeof(media_nonce));
        memcpy(rf_work.src,plain,sizeof(plain));
    }
    uint32_t result=rf_measure(!media);
    assert(result==want && !owners);
    if (!inject && !change) assert(next_step==(media ? 19u : 18u) && releases==0xff000000u);
    assert(zeroed(rf_work.key,sizeof(rf_work.key)));
    assert(zeroed(rf_work.nonce,sizeof(rf_work.nonce)));
    assert(zeroed(&rf_work.ctrl,sizeof(rf_work.ctrl)));
    if (!media && (!result || result==RF_PUBLIC_OK || change==5 || change==6))
        assert(zeroed(rf_work.dst,sizeof(rf_work.dst)));
    ws63_rf_digest_pair pair={0};
    if (media && !result) {
        pair=rf_work.pair;
        assert(!memcmp(pair.body,media_body_sha,32) && !memcmp(pair.frame,media_frame_sha,32));
    }
    rf_wipe(&rf_work,sizeof(rf_work));
    assert(zeroed(&rf_work,sizeof(rf_work)));
    return pair;
}

static ws63_rf_digest_pair engine_cases(void)
{
    (void)run(false,0,0,0x0f0f);
    for (unsigned i=1;i<=17;++i) (void)run(false,i,0,(i<<16)|(i<=12 ? 0u : i<=14 ? 0x0101u : 0x0909u));
    for (unsigned i=24;i<=31;++i) (void)run(false,i,0,(1u<<i)|(i<=25 ? 0u : i==26 ? 0x0909u : 0x0f0fu));
    for (unsigned i=1;i<=6;++i) (void)run(false,0,i,i<=2 ? 0x0100u : i==3 ? 0x0901u : 0x0b09u);
    for (unsigned i=1;i<=14;++i) (void)run(true,i,0,i<<16);
    (void)run(true,18,0,18u<<16);
    for (unsigned i=24;i<=31;++i) (void)run(true,i,0,1u<<i);
    return run(true,0,0,0);
}

static void check_long(unsigned inject,unsigned change)
{
    assert(!owners && zeroed(&rf_work,sizeof(rf_work)));
    media=true;
    fail_at=inject;
    corrupt=change;
    releases=configured=0;
    next_step=1;
    rf_public_check r=rf_public_long();
    assert(!owners && r.imported && r.cleared && zeroed(&rf_work,sizeof(rf_work)));
    assert(rf_public_passed(&r)==(!inject && !change));
    if(inject) {
        assert(r.status && !r.body && !r.tag && !r.body_sha && !r.frame_sha);
    } else {
        assert(!r.status && r.body==(change!=7) && r.tag==(change!=8));
        assert(r.body_sha==(change!=9) && r.frame_sha==(change!=10));
        assert(next_step==19 && releases==0xff000000u);
        r.imported=0;
        assert(!rf_public_passed(&r));
        r.imported=1;
        r.cleared=0;
        assert(!rf_public_passed(&r));
    }
}

static void public_import_cases(void)
{
    /* Follow the eight little-endian halfword stores in the fixed ROM.
     * Check every byte independently with non-palindromic index labels. */
    uint8_t labels[16],expected[16];
    for(unsigned i=0;i<sizeof(labels);i++)labels[i]=(uint8_t)i;
    for(unsigned i=0;i<8;i++) {
        expected[14u-2u*i]=labels[2u*i+1u];
        expected[15u-2u*i]=labels[2u*i];
    }
    annex_work copy={0};
    memcpy(copy.key,expected,sizeof(expected));
    rf_import_ac2(&rf_work,labels);
    assert(!memcmp(&rf_work,&copy,sizeof(copy)));
    for(unsigned i=0;i<sizeof(labels);i++)assert(labels[i]==i);
    assert(memcmp(annex_key,media_controller_fixture,16));
    rf_import_ac2(&rf_work,media_controller_fixture);
    assert(!memcmp(rf_work.key,annex_key,16));
    rf_wipe(&rf_work,sizeof(rf_work));
}

static void byte_cases(void)
{
    /* Independent absolute sample numbering includes byte carry 0x93ff -> 0x9400. */
    for (unsigned i=0;i<160;i++) {
        const unsigned x=0x9362u+i;
        plain[2*i]=(uint8_t)x;
        plain[2*i+1]=(uint8_t)(x>>8);
    }
    assert(ws63_rf_sample(1,0)==0x8002u && ws63_rf_sample(32,159)==0x9401u);
    assert(ws63_rf_ramp(plain,32));
    assert(!ws63_rf_ramp(NULL,32) && !ws63_rf_ramp(plain,0) && !ws63_rf_ramp(plain,33));
    assert(!ws63_rf_ramp(plain,31));
    for (unsigned i=0;i<320;i++) {
        plain[i]^=1;
        assert(!ws63_rf_ramp(plain,32));
        plain[i]^=1;
    }
}

/* Hex input is derived only from fixed public constants, never argv or a capture. */
static ws63_rf_digest_pair decode_cases(const ws63_rf_digest_pair *pair)
{
    static const uint8_t hex[]="0123456789abcdef";
    uint8_t text[130]={0};
    for (unsigned i=0;i<64;i++) {
        unsigned b=i<32 ? media_body_sha[i] : media_frame_sha[i-32];
        text[2*i]=hex[b>>4];
        text[2*i+1]=hex[b&15u];
    }
    ws63_rf_digest_pair air;
    memset(&air,0xff,sizeof(air));
    assert(!ws63_rf_decode(NULL,&air) && !ws63_rf_decode(text,NULL));
    text[128]='0';
    assert(!ws63_rf_decode(text,&air));
    text[128]=0;
    for (unsigned i=0;i<128;i++) {
        uint8_t save=text[i];
        text[i]=0;
        assert(!ws63_rf_decode(text,&air));
        text[i]='A';
        assert(!ws63_rf_decode(text,&air));
        text[i]='g';
        assert(!ws63_rf_decode(text,&air));
        text[i]=save;
    }
    assert(ws63_rf_decode(text,&air));
    assert(!memcmp(pair->body,air.body,32) && !memcmp(pair->frame,air.frame,32));
    ws63_rf_erase(text,sizeof(text));
    return air;
}

#define EXPIRY (UINT64_C(1)<<33)
static void insert(ws63_rf_receipts *r,unsigned index,ws63_rf_digest_pair pair)
{
    r->rows[index]=(ws63_rf_ticket){.valid=1,.event=51,.pd=22,.offset=64,
        .unchanged=1,.selected=1,.digests=pair};
    r->used|=UINT32_C(1)<<index;
    ++r->eligible;
}

static void no_result(ws63_rf_match m)
{
    assert(!m.consistent && !m.ticket && !m.event && !m.pd && !m.offset);
    assert(!m.body_matches && !m.frame_matches && !m.unchanged && !m.selected);
}

static void consume(ws63_rf_receipts *r,const ws63_rf_digest_pair *air,uint64_t now,
                    unsigned ticket,unsigned full)
{
    const ws63_rf_match m=ws63_rf_compare(r,air,now);
    if (!ticket) no_result(m);
    else {
        assert(m.consistent==1 && m.body_matches==1 && m.frame_matches==full);
        assert(m.ticket==ticket && m.event==51 && m.pd==22 && m.offset==64);
        assert(m.unchanged==1 && m.selected==1);
    }
    assert(r->taken==1 && zeroed(r->rows,sizeof(r->rows)));
    no_result(ws63_rf_compare(r,air,EXPIRY-1));
}

static void receipt_cases(ws63_rf_digest_pair pair,const ws63_rf_digest_pair *air)
{
    ws63_rf_receipts base={.until=EXPIRY},r;
    insert(&base,31,pair);
    no_result(ws63_rf_compare(&base,air,EXPIRY-1));
    assert(!base.taken && base.rows[31].valid && base.used==UINT32_C(0x80000000));
    base.closed=1;
    r=base;
    consume(&r,air,EXPIRY-1,32,1);
    /* An erased row alone must not be the reason a second query fails. */
    r.rows[31]=base.rows[31];
    no_result(ws63_rf_compare(&r,air,EXPIRY-1));
    ws63_rf_erase(&r,sizeof(r));
    r=base; consume(&r,NULL,1,0,0);
    r=base; consume(&r,air,0,0,0);
    r=base; consume(&r,air,EXPIRY,0,0);
    r=base; consume(&r,air,EXPIRY+1,0,0);
    r=base; r.error=1u<<31; consume(&r,air,1,0,0);
    r=base; r.eligible=0; consume(&r,air,1,0,0);
    r=base; r.eligible=2; consume(&r,air,1,0,0);
    r=base; r.eligible=33; consume(&r,air,1,0,0);
    r=base; r.used=0; consume(&r,air,1,0,0);
    r=base; r.rows[0]=base.rows[31]; consume(&r,air,1,0,0);
    r=base; r.used|=1; r.rows[0].digests=pair; consume(&r,air,1,0,0);
    r=base; insert(&r,0,pair); consume(&r,air,1,0,0);
    r=base; insert(&r,0,pair); r.rows[0].digests.body[31]^=1; consume(&r,air,1,0,0);
    r=base; insert(&r,0,pair); r.rows[0].digests.frame[0]^=1; consume(&r,air,1,0,0);
    r=base; insert(&r,0,pair); r.rows[0].digests.frame[31]^=1;
    r.rows[31].digests.body[0]^=1; consume(&r,air,1,0,0);
    for (unsigned i=0;i<32;i++) {
        r=base; r.rows[31].digests.body[i]^=1; consume(&r,air,1,0,0);
        r=base; r.rows[31].digests.frame[i]^=1; consume(&r,air,1,32,0);
    }
    r=base;
    for (unsigned i=0;i<31;i++) {
        insert(&r,i,pair);
        r.rows[i].digests.body[0]^=(uint8_t)(i+1u);
        r.rows[i].digests.frame[31]^=(uint8_t)(i+1u);
    }
    assert(r.used==UINT32_MAX && r.eligible==32);
    consume(&r,air,EXPIRY-1,32,1);
    ws63_rf_erase(&base,sizeof(base));
    ws63_rf_erase(&pair,sizeof(pair));
}

int main(void)
{
    public_import_cases();
    byte_cases();
    ws63_rf_digest_pair pair=engine_cases();
    check_long(0,0);
    for(unsigned i=1;i<=14;i++)check_long(i,0);
    check_long(18,0);
    for(unsigned i=24;i<=31;i++)check_long(i,0);
    for(unsigned i=7;i<=10;i++)check_long(0,i);
    puts("PASS 320 B startup: 1 nominal, 15 API faults, 8 cleanup faults, 4 output faults and wipe gate");
    ws63_rf_digest_pair air=decode_cases(&pair);
    receipt_cases(pair,&air);
    ws63_rf_erase(&pair,sizeof(pair));
    ws63_rf_erase(&air,sizeof(air));
    ws63_rf_erase(plain,sizeof(plain));
    puts("PASS fixed public and 320 B: 2 nominal, 32 API faults, 16 release faults, 6 public output faults");
    puts("PASS bytes, hex, 32 tickets, counts, collisions, one-shot, expiry, consume and erase");
    return 0;
}
