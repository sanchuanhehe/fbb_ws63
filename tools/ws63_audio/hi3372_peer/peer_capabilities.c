/* Single authenticated client, one lifetime per boot. Native callback memory
 * is borrowed. Copy bounded records and evaluate the peer database on the
 * existing discovery task. No global SSAP callback table is installed here. */
#include "peer_capabilities.h"
#ifdef HI3372_CONFIGURE_SOURCE
#include "peer_configure.h"
#endif
#ifdef HI3372_NATIVE_ISO_GROUP
#include "peer_iso_group.h"
#endif
#include "audio_service_peer.h"
#include "sle_errcode.h"
#include "soc_osal.h"
#include <stddef.h>
#include <string.h>

_Static_assert(offsetof(native_property, operations) == 4 && offsetof(native_property, uuid) == 8 &&
               offsetof(native_property, descriptor_count) == 25, "pinned native property layout");
_Static_assert(offsetof(native_read, length) == 4 && offsetof(native_read, value) == 8, "pinned native read result");
extern errcode_t ssapc_read_req(uint8_t, uint16_t, uint16_t, uint8_t);
enum { CAPS_IDLE, CAPS_STARTED, CAPS_PROPERTIES, CAPS_READING, CAPS_COMPLETE, CAPS_FAILED };
typedef struct {
    uint32_t magic, version, size, generation, client, conn, active, phase;
    uint32_t service, handle, native_request, native_reply, stale, overflow, properties, reads;
    int32_t result, tx_result, rx_result;
    audio_as_peer_endpoint tx, rx;
} caps_record;
caps_record hi3372_pcm_caps_record;
audio_as_peer_cache hi3372_pcm_peer_cache;
#define report hi3372_pcm_caps_record
#define cache hi3372_pcm_peer_cache
static struct {
    struct { uint16_t handle; uint32_t operations; sle_uuid_t uuid; } rows[AUDIO_AS_PEER_PROPERTIES];
    uint8_t bytes[AUDIO_AS_PEER_VALUE_MAX];
    uint16_t length;
    uint8_t count, done;
} inbox;

void hi3372_caps_begin_locked(uint32_t generation, uint8_t client, uint16_t conn)
{
    report = (caps_record){.magic=0x43415050u, .version=1, .size=sizeof(report), .generation=generation,
        .conn=conn, .client=client, .active=1, .phase=CAPS_STARTED, .native_request=UINT32_MAX,
        .native_reply=UINT32_MAX, .tx_result=AUDIO_E_STATE, .rx_result=AUDIO_E_STATE};
}
static void fail_locked(audio_result r)
{
    if (report.phase > CAPS_IDLE && report.phase < CAPS_COMPLETE) { report.result=r; report.phase=CAPS_FAILED; }
}
void hi3372_caps_down_locked(void)
{
    report.active=0;
    fail_locked(AUDIO_E_CANCELLED);
}
static bool owned(uint8_t client, uint16_t conn, unsigned phase)
{
    if (report.active && report.client==client && report.conn==conn && report.phase==phase) return true;
    ++report.stale;
    return false;
}
void hi3372_caps_property(uint8_t client, uint16_t conn, native_property *p, errcode_t status)
{
    unsigned key=osal_irq_lock();
#ifdef HI3372_CONFIGURE_SOURCE
    if (hi3372_configure_active_locked()) {
        hi3372_configure_property_locked(client,conn,p,status);
        osal_irq_restore(key);
        return;
    }
#endif
    if (owned(client,conn,CAPS_PROPERTIES)) {
        if (!p || status || inbox.done) { report.native_reply=status; fail_locked(AUDIO_E_DATA); }
        else if (inbox.count==AUDIO_AS_PEER_PROPERTIES) { ++report.overflow; fail_locked(AUDIO_E_QUEUE_FULL); }
        else {
            inbox.rows[inbox.count].handle=p->handle;
            inbox.rows[inbox.count].operations=p->operations;
            inbox.rows[inbox.count++].uuid=p->uuid;
        }
    }
    osal_irq_restore(key);
}
void hi3372_caps_complete_locked(uint8_t client, uint16_t conn, native_completion *p, errcode_t status)
{
    if (!owned(client,conn,CAPS_PROPERTIES)) return;
    report.native_reply=status;
    bool end=!status || status==SSAP_ERRCODE_ATTRIBUTE_NOT_FOUND || status==ERRCODE_SSAP_ENTRIES_NOT_FOUND;
    if (inbox.done || !p || p->type!=SSAP_FIND_TYPE_PROPERTY || !end) fail_locked(AUDIO_E_DATA);
    else inbox.done=1;
}
void hi3372_caps_read(uint8_t client, uint16_t conn, native_read *p, errcode_t status)
{
    unsigned key=osal_irq_lock();
#ifdef HI3372_CONFIGURE_SOURCE
    if (hi3372_configure_active_locked()) {
        hi3372_configure_read_locked(client,conn,p,status);
        osal_irq_restore(key);
        return;
    }
#endif
    if (owned(client,conn,CAPS_READING)) {
        report.native_reply=status;
        if (status || !p || !p->value || !p->length || p->handle!=report.handle ||
            p->type!=SSAP_PROPERTY_TYPE_VALUE || inbox.done) fail_locked(AUDIO_E_DATA);
        else if (p->length>sizeof(inbox.bytes)) { ++report.overflow; fail_locked(AUDIO_E_QUEUE_FULL); }
        else {
            memcpy(inbox.bytes,p->value,p->length);
            inbox.length=p->length;
            inbox.done=1;
        }
    }
    osal_irq_restore(key);
}

static audio_result request(unsigned phase, uint16_t service, uint16_t handle, native_find *find, unsigned *budget)
{
    unsigned key=osal_irq_lock();
    if (!report.active || report.phase==CAPS_FAILED) { osal_irq_restore(key); return (audio_result)report.result; }
    report.phase=phase;
    report.service=service;
    report.handle=handle;
    report.native_reply=UINT32_MAX;
    inbox.count=0;
    inbox.done=0;
    inbox.length=0;
    osal_irq_restore(key);
    errcode_t rc= find ? ssapc_find_structure(report.client,report.conn,find)
                       : ssapc_read_req(report.client,report.conn,handle,SSAP_PROPERTY_TYPE_VALUE);
    key=osal_irq_lock();
    report.native_request=rc;
    if (rc) fail_locked(AUDIO_E_RESOURCE);
    for (;;) {
        if (report.phase==CAPS_FAILED || !report.active) {
            audio_result failure=(audio_result)report.result;
            osal_irq_restore(key);
            return failure;
        }
        if (inbox.done) { osal_irq_restore(key); return AUDIO_OK; }
        if (!*budget) { osal_irq_restore(key); return AUDIO_E_TIMEOUT; }
        osal_irq_restore(key);
        --*budget;
        osal_msleep(10);
        key=osal_irq_lock();
    }
}
static audio_result enumerate(uint16_t service, uint16_t first, uint16_t last, unsigned *budget)
{
    native_find f={.type=SSAP_FIND_TYPE_PROPERTY,.start=first,.end=last};
    audio_result r=request(CAPS_PROPERTIES,service,0,&f,budget);
    if (r!=AUDIO_OK) return r;
    for (unsigned i=0;i<inbox.count;++i) {
        const sle_uuid_t *uuid=&inbox.rows[i].uuid;
        uint16_t n=0;
        if (uuid->len==2) {
            n=(uint16_t)(uuid->uuid[14] | ((uint16_t)uuid->uuid[15]<<8));
            sle_uuid_t canonical;
            uuid_setu2(&canonical,n);
            if (memcmp(&canonical,uuid,sizeof(canonical))) n=0;
        }
        r=audio_as_peer_cache_property(&cache,service,n,inbox.rows[i].handle,inbox.rows[i].operations);
        if (r!=AUDIO_OK) return r;
        ++report.properties;
    }
    return audio_as_peer_cache_enumerated(&cache,service);
}
void hi3372_caps_query(uint16_t as_first, uint16_t as_last, uint16_t cap_first, uint16_t cap_last)
{
    unsigned budget=500;
    audio_result r=audio_as_peer_cache_begin(&cache,report.generation);
    if (r==AUDIO_OK) r=audio_as_peer_cache_service(&cache,0x0605,as_first,as_last);
    if (r==AUDIO_OK) r=audio_as_peer_cache_service(&cache,0x0606,cap_first,cap_last);
    if (r==AUDIO_OK) r=audio_as_peer_cache_services_done(&cache);
    if (r==AUDIO_OK) r=enumerate(0x0605,as_first,as_last,&budget);
    if (r==AUDIO_OK) r=enumerate(0x0606,cap_first,cap_last,&budget);
    while (r==AUDIO_OK) {
        uint16_t handle=0;
        r=audio_as_peer_cache_next_read(&cache,&handle);
        if (r!=AUDIO_OK || !handle) break;
        r=request(CAPS_READING,cache.properties[cache.cursor].service,handle,NULL,&budget);
        if (r==AUDIO_OK) r=audio_as_peer_cache_store(&cache,handle,inbox.bytes,inbox.length);
        if (r==AUDIO_OK) ++report.reads;
    }
    audio_pcm_format format=audio_pcm_16k(10000);
    audio_as_peer_selection tx={0}, rx={0};
    audio_result tx_result=AUDIO_E_STATE, rx_result=AUDIO_E_STATE;
    if (r==AUDIO_OK) {
        tx_result=audio_as_peer_select_pcm(&cache.database,report.generation,&format,1,AUDIO_AS_LOCAL_TX,&tx);
        rx_result=audio_as_peer_select_pcm(&cache.database,report.generation,&format,1,AUDIO_AS_LOCAL_RX,&rx);
    }
    unsigned key=osal_irq_lock();
    if (report.active && report.phase!=CAPS_FAILED) {
        report.tx_result=tx_result;
        report.rx_result=rx_result;
        report.tx=tx.transmit;
        report.rx=rx.receive;
        report.result=r;
        report.phase=(r==AUDIO_OK) ? CAPS_COMPLETE : CAPS_FAILED;
    }
    osal_irq_restore(key);
#if (defined(HI3372_NATIVE_ISO_GROUP) && !defined(HI3372_NATIVE_INCOMING_CONTROL)) || \
    defined(HI3372_INCOMING_LABEL_OBSERVE)
    if (r!=AUDIO_OK || tx_result!=AUDIO_OK || rx_result!=AUDIO_OK) return;
    key=osal_irq_lock();
    bool live=hi3372_configure_link_locked(report.generation,report.client,report.conn);
    osal_irq_restore(key);
#ifdef HI3372_INCOMING_LABEL_OBSERVE
    if (!live || !hi3372_peer_iso_arm_label_observation(report.generation,report.conn)) return;
#else
    if (!live || !hi3372_peer_iso_group_reserve(report.generation,report.conn)) return;
#endif
#endif
#ifdef HI3372_CONFIGURE_SOURCE
    if (r==AUDIO_OK && rx_result==AUDIO_OK)
        hi3372_configure_source(report.generation,report.client,report.conn,as_first,as_last,&rx.receive);
#endif
#ifdef HI3372_CONFIGURE_SINK
    if (r==AUDIO_OK && tx_result==AUDIO_OK && rx_result==AUDIO_OK)
        hi3372_configure_sink(report.generation,report.client,report.conn,&tx.transmit);
#endif
#ifdef HI3372_NATIVE_ISO_GROUP
#ifdef HI3372_NATIVE_CONTROLLER_GROUP
    audio_as_sle_qos qos;
    if (hi3372_configured_duplex_qos(report.generation,report.client,report.conn,&qos)) {
#ifdef HI3372_NATIVE_OPEN_CONTROL
#ifdef HI3372_NATIVE_INCOMING_CONTROL
        if(hi3372_peer_iso_incoming_arm(report.generation,report.conn,&qos))
            hi3372_peer_run_open(report.generation,report.client,report.conn);
#else
        if (hi3372_peer_iso_group_program(report.generation,report.conn,&qos))
            hi3372_peer_run_open(report.generation,report.client,report.conn);
#endif
#else
        (void)hi3372_peer_iso_group_program(report.generation,report.conn,&qos);
#endif
    }
#endif
    /* Retire on the same application task even after a rejected method. */
#ifndef HI3372_NATIVE_INCOMING_CONTROL
    (void)hi3372_peer_iso_group_retire(report.generation,report.conn);
#endif
#endif
}
