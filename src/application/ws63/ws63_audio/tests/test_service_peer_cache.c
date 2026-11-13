#define main peer_selector_original_main
#include "test_service_peer.c"
#undef main

static audio_as_peer_cache cache;
static void enumerate_cache(void)
{
    assert(audio_as_peer_cache_begin(&cache,17)==AUDIO_OK);
    assert(audio_as_peer_cache_service(&cache,0x0609,1,10)==AUDIO_OK);
    assert(audio_as_peer_cache_service(&cache,0x0605,0x100,0x180)==AUDIO_OK);
    assert(audio_as_peer_cache_service(&cache,0x0606,0x200,0x280)==AUDIO_OK);
    assert(audio_as_peer_cache_services_done(&cache)==AUDIO_OK);
    for(unsigned service=0x0605;service<=0x0606;++service) {
        for(size_t i=0;i<db.count;++i)if(values[i].service==service)
            assert(audio_as_peer_cache_property(&cache,(uint16_t)service,values[i].uuid,values[i].handle,0x1d)==AUDIO_OK);
        assert(audio_as_peer_cache_enumerated(&cache,(uint16_t)service)==AUDIO_OK);
    }
}
static void copied_values(void)
{
    fixture();enumerate_cache();uint16_t handle=0,previous=0;
    while(audio_as_peer_cache_next_read(&cache,&handle)==AUDIO_OK && handle) {
        assert(handle>previous);previous=handle;size_t i=0;
        for(;i<db.count && values[i].handle!=handle;++i){}assert(i<db.count && values[i].value);
        uint8_t bytes[128];memcpy(bytes,values[i].value,values[i].length);
        assert(audio_as_peer_cache_store(&cache,handle,bytes,values[i].length)==AUDIO_OK);
        memset(bytes,0xa5,sizeof(bytes));
    }
    assert(!handle && cache.read_count==8 && cache.used==106);
    assert(audio_as_peer_cache_select(&cache,17,&format,1,3)==AUDIO_OK && cache.revision==1);
    assert(audio_as_peer_cache_snapshot(&cache,17,1,&selected)==AUDIO_OK && selected.transmit.ap==42 && selected.receive.ap==91);
    assert(audio_as_peer_cache_snapshot(&cache,17,2,&selected)==AUDIO_E_STALE);
    assert(audio_as_peer_cache_begin(&cache,18)==AUDIO_E_BUSY);
    assert(audio_as_peer_cache_retire(&cache,18)==AUDIO_E_STALE);
    assert(audio_as_peer_cache_retire(&cache,17)==AUDIO_OK);
    assert(audio_as_peer_cache_snapshot(&cache,17,1,&selected)==AUDIO_E_STATE);
    assert(audio_as_peer_cache_begin(&cache,17)==AUDIO_E_STALE);
    assert(audio_as_peer_cache_begin(&cache,18)==AUDIO_OK && cache.revision==1);
    assert(audio_as_peer_cache_retire(&cache,18)==AUDIO_OK);
}
static void capacity(void)
{
    assert(audio_as_peer_cache_begin(&cache,19)==AUDIO_OK);
    assert(audio_as_peer_cache_service(&cache,0x0605,1,100)==AUDIO_OK);
    assert(audio_as_peer_cache_service(&cache,0x0606,200,400)==AUDIO_OK);
    assert(audio_as_peer_cache_services_done(&cache)==AUDIO_OK);
    for(unsigned i=0;i<9;++i)assert(audio_as_peer_cache_property(&cache,0x0606,0x101a,(uint16_t)(201+i),1)==AUDIO_OK);
    assert(audio_as_peer_cache_enumerated(&cache,0x0605)==AUDIO_OK);
    assert(audio_as_peer_cache_enumerated(&cache,0x0606)==AUDIO_OK);
    uint8_t bytes[128]={0};uint16_t h=0;
    for(unsigned i=0;i<8;++i) {
        assert(audio_as_peer_cache_next_read(&cache,&h)==AUDIO_OK);
        assert(audio_as_peer_cache_store(&cache,h,bytes,sizeof(bytes))==AUDIO_OK);
    }
    assert(cache.used==1024 && cache.read_count==8);
    assert(audio_as_peer_cache_next_read(&cache,&h)==AUDIO_OK);
    assert(audio_as_peer_cache_store(&cache,h,bytes,1)==AUDIO_E_QUEUE_FULL);
    assert(cache.used==1024 && cache.read_count==8 && cache.state==AUDIO_AS_PEER_CACHE_FAULT);
    assert(audio_as_peer_cache_retire(&cache,19)==AUDIO_OK);
    assert(audio_as_peer_cache_begin(&cache,20)==AUDIO_OK);
    assert(audio_as_peer_cache_service(&cache,0x0605,1,100)==AUDIO_OK);
    assert(audio_as_peer_cache_service(&cache,0x0606,200,400)==AUDIO_OK);
    assert(audio_as_peer_cache_services_done(&cache)==AUDIO_OK);
    for(unsigned i=0;i<32;++i)assert(audio_as_peer_cache_property(&cache,0x0606,0xaaaa,(uint16_t)(201+i),0)==AUDIO_OK);
    assert(audio_as_peer_cache_property(&cache,0x0606,0xbbbb,233,0)==AUDIO_E_QUEUE_FULL);
    assert(cache.database.count==32);
}
int main(void)
{ copied_values();capacity();puts("bounded peer cache copy, identity and capacity: host only");return 0; }
