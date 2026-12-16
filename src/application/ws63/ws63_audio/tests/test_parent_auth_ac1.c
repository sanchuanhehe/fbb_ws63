/* The real owner is exercised separately with the pinned Host. These cases
 * isolate the additional CM checks from the existing native queue models. */
#define main retained_auth_models
#include "test_parent_auth.c"
#undef main
static int current;
int ws63_native_hci_ac1_current(uint32_t generation)
{
#if WS63_AUDIO_PCM_GFSK2M_AC1 == 1
    (void)generation;assert(0); /* G cannot own the cold setter */
#endif
    assert(locks && generation==9);
    return current;
}
int main(void)
{
#ifdef WS63_AUDIO_PCM_GFSK2M_AC1
    const int g=WS63_AUDIO_PCM_GFSK2M_AC1==1;
    for(unsigned n=0;n<9;++n) {
        reset();current=n!=4;fixture_algorithm=n==5?1u:0u;
        arm();assert(ws63_parent_auth_begin(&a,n==6?!g:g,100)==AUDIO_OK);
        info.crypto_algo=(uint8_t)(n==1?2:1);
        info.key_deriv_algo=(uint8_t)(n==2?2:1);
        info.integr_chk_ind=(uint8_t)(n==3);
        auth=encrypted=1;parent.protection=(uint16_t)(n==7?0x300:0xf00);
        ws63_parent_auth_pair_notify(&a,7,&peer,0);
        assert(ws63_parent_auth_poll(&a,101)==AUDIO_E_BUSY && !a.material.sealed);
        if(n==8) {
            assert(ws63_parent_auth_poll(&a,10000100)==AUDIO_E_TIMEOUT);
            continue;
        }
        ws63_parent_auth_notify(&a,7,&peer,0,&info);
        if(!n || (g && n==4)) {
            assert(ws63_parent_auth_poll(&a,102)==AUDIO_OK && a.material.sealed);
            if(g)parent.protection=0x300;else current=0;
            assert(ws63_parent_auth_poll(&a,103)==AUDIO_E_SECURITY);
        } else assert(ws63_parent_auth_poll(&a,102)==AUDIO_E_SECURITY && !a.material.sealed);
        assert(a.state==WS63_AUTH_FAILED && submits==(unsigned)(n==6?!g:g));
    }
#else
    for(unsigned n=0;n<8;++n) {
        reset();current=n!=4;
        auth=n!=7; /* the existing responder may have authenticated before arm */
        arm();assert(ws63_parent_auth_begin(&a,0,100)==AUDIO_OK);
        info.crypto_algo=(uint8_t)(n==1?2:1);
        info.key_deriv_algo=(uint8_t)(n==2?2:1);
        info.integr_chk_ind=(uint8_t)(n==3);
        auth=encrypted=1;parent.protection=(uint16_t)(n==5?0x300:0xf00);
        ws63_parent_auth_pair_notify(&a,7,&peer,0);
        assert(ws63_parent_auth_poll(&a,101)==AUDIO_E_BUSY && !a.material.sealed);
        if(n==6) {
            assert(ws63_parent_auth_poll(&a,10000100)==AUDIO_E_TIMEOUT);
            continue;
        }
        ws63_parent_auth_notify(&a,7,&peer,0,&info);
        if(n==0 || n==7) {
            assert(ws63_parent_auth_poll(&a,102)==AUDIO_OK && a.material.sealed);
            current=0;
            assert(ws63_parent_auth_poll(&a,103)==AUDIO_E_SECURITY);
        } else {
            assert(ws63_parent_auth_poll(&a,102)==AUDIO_E_SECURITY && !a.material.sealed);
        }
        assert(a.state==WS63_AUTH_FAILED && !submits);
    }
#endif
    reset();
    return 0;
}
