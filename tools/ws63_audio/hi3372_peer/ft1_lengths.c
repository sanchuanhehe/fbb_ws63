/* Offline exercise of the same single-SDU geometry and PHY budget as WS63.
 * Column 1 = -1 means a length control without linked adaptation fields. */
#include <stdio.h>
#include "audio_iob_airtime.h"
#include "audio_iob_frame.h"

int main(void)
{
    audio_iob_direction d = {.frame=0, .bandwidth=1, .pilot=3, .crc_type=0};
    for (int index=-1; index<2; ++index) {
        for (unsigned mic=0; mic<=4; mic+=4) {
            uint32_t us;
            audio_iob_periodic_extent e = {0};
            if (index >= 0) {
                audio_iob_periodic_layout layout = {
                    .version=1, .linked=1, .type_index=(uint8_t)index, .mic_bytes=(uint8_t)mic
                };
                if (audio_iob_periodic_extent_get(320,327,&layout,&e) != AUDIO_OK ||
                    e.fragments != 1) return 1;
                d.pdu_max = e.pdu_bytes;
                d.storage_bytes = e.phy_data_bytes;
            } else {
                d.pdu_max = 320;
                d.storage_bytes = (uint16_t)(320u + mic);
            }
            if (audio_iob_gfsk_airtime(NULL,&d,&us) != AUDIO_OK) return 2;
            printf("%d %u %u %u %u %u %u\n", index, mic, e.outer_bytes, e.body_bytes,
                   d.pdu_max, d.storage_bytes, us);
        }
    }
    return 0;
}
