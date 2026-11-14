/* Controlled native prefix snapshots; NOT real pool/EEQ/air execution. */
audio_result ws63_native_tx_prefix_read(uint16_t h,uint32_t g,uint32_t source,uint64_t through,ws63_native_tx_prefix *out)
{
    assert(media_test && h==4 && g==9 && source==21 && !irq);
    *out=(ws63_native_tx_prefix){.generation=g,.source_generation=source,.handle=h,.through_wire_counter=through,
        .current_wire_counter=cursor.tx_counter-1u,.old_done=(uint8_t)old_tx_pending,.later_inflight=1,
        .old_collected=(uint8_t)(cursor.tx_counter-1u>through && !old_tx_pending)};
    return AUDIO_OK;
}
audio_result ws63_native_iob_rx_prefix_read(uint16_t h,uint32_t g,uint32_t e,uint32_t cookie,uint64_t through,ws63_native_rx_prefix *out)
{
    assert(media_test && h==4 && g==9 && e==1 && (!cookie || cookie==25) && !irq);
    *out=(ws63_native_rx_prefix){.generation=g,.epoch=e,.handle=h,.cookie=25,.through_wire_counter=through,
        .old_copies=(uint16_t)old_rx_pending,.later_copies=(uint16_t)later_copies};return AUDIO_OK;
}
