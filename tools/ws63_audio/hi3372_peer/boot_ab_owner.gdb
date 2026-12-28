set pagination off
set may-call-functions off
set history save off
symbol-file artifacts/ws63-audio/hi3372-same-member-g-sdk-20261228/linked/application.elf
printf "owner.generation 0x%08x %u\n", &'peer_local_audio.c'::session.owner.generation, sizeof('peer_local_audio.c'::session.owner.generation)
printf "owner.queued 0x%08x %u\n", &'peer_local_audio.c'::session.owner.queued, sizeof('peer_local_audio.c'::session.owner.queued)
printf "owner.inflight 0x%08x %u\n", &'peer_local_audio.c'::session.owner.inflight, sizeof('peer_local_audio.c'::session.owner.inflight)
printf "owner.dispatching 0x%08x %u\n", &'peer_local_audio.c'::session.owner.dispatching, sizeof('peer_local_audio.c'::session.owner.dispatching)
printf "rx.generation 0x%08x %u\n", &'pcm_sdu.c'::rx.binding.generation, sizeof('pcm_sdu.c'::rx.binding.generation)
printf "rx.member 0x%08x %u\n", &'pcm_sdu.c'::rx.binding.member_handle, sizeof('pcm_sdu.c'::rx.binding.member_handle)
printf "rx.in_flight 0x%08x %u\n", &'pcm_sdu.c'::rx.in_flight, sizeof('pcm_sdu.c'::rx.in_flight)
printf "rx.offering 0x%08x %u\n", &'pcm_sdu.c'::rx.offering, sizeof('pcm_sdu.c'::rx.offering)
printf "rx.stopping 0x%08x %u\n", &'pcm_sdu.c'::rx.stopping, sizeof('pcm_sdu.c'::rx.stopping)
set $index=0
while $index<sizeof('peer_local_audio.c'::endpoint.slot)/sizeof('peer_local_audio.c'::endpoint.slot[0])
    printf "slot%02u.state 0x%08x %u\n", $index, &'peer_local_audio.c'::endpoint.slot[$index].state, sizeof('peer_local_audio.c'::endpoint.slot[$index].state)
    set $index=$index+1
end
printf "icb.credit 0x%08x %u\n", (unsigned long)&g_gle_tx_data_config+5, sizeof(unsigned char)
