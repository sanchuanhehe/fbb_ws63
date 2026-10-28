#include "audio_iob_airtime.h"

audio_result audio_iob_gfsk_airtime(void *user,const audio_iob_direction *d,uint32_t *us)
{
    if(user || !d || !us) return AUDIO_E_ARGUMENT;
    if(d->frame!=0 || d->bandwidth>2 || d->pilot!=3 || d->crc_type>1 ||
       (d->feedback!=0 && d->feedback!=26 && d->feedback!=6 && d->feedback!=7))
        return AUDIO_E_UNSUPPORTED;
    if(d->pdu_max>2047 || d->storage_bytes>2047 || d->storage_bytes<d->pdu_max ||
       (d->storage_bytes!=d->pdu_max && d->storage_bytes!=d->pdu_max+4u)) return AUDIO_E_DATA;
    /* Sections6.2.1.1,6.3.2,6.4.1.4:10us preamble at every bandwidth,
     *32bit sync,40bit uncoded A3, uncoded PHY data/MIC,24/32bit CRC.
     * No pilots, FEC tail or PSK switching symbols in this GFSK profile. */
    uint32_t bits=32u+40u+(uint32_t)d->storage_bytes*8u+(d->crc_type?32u:24u);
    uint32_t rate=1u<<d->bandwidth;
    *us=10u+(bits+rate-1u)/rate;
    return AUDIO_OK;
}
