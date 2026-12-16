"""One frozen diagnostic contract for admission, post-retirement reads and replay."""
PROFILE = 'ws63-pcm-gfsk2m-v1-secure-diagnostic'
FORMAT = dict(sample_rate_hz=16000, interval_us=10000, sdu_bytes=320, bits=16,
              channels=1, signed_samples=1, little_endian=1)
REQUIRED = dict(pcm_gfsk2m_version=1, radio_review_catalog_version=2,
    pcm_tx_storage_alignment=4, pcm_tx_align4_experiment=False, parent_fresh_pair_experiment=True,
    pcm_tx_unaligned_probe=False, parent_timeout_ms=5000, pcm_client_radio_role=-1,
    pcm_period_us=10000, pcm_sdu_bytes=320,
    pcm_duration_ms=1000, pcm_duration_explicit=True, pcm_receive_cache_ms=60,
    pcm_source_lead_us=5000, pcm_commissioning='protocol-only', pcm_startup='ready-gate',
    initial_parent_interval_us=10000, iob_open_lead_events=20, pcm_time_observation_version=1,
    service_channel_audit=True, pcm_session_audit=True, pcm_secure_experiment=True,
    pcm_wrong_key_role=None, pcm_psk4m_experiment=False, pcm_restart_experiment=False,
    pcm_body_transport_version=0, pcm_tx_origin_audit=True, pcm_rx_identity_audit=True,
    pcm_layout_capture_experiment=True, pcm_rx_identity_version=1, pcm_rx_status_version=1,
    pcm_tx_envelope_version=1, pcm_rx_envelope_version=1, pcm_retired_report_version=2,
    service_channel_live_map_version=1, service_channel_map_binding_version=1,
    service_channel_first_parent_version=1, native_rx_drain_version=1, native_tx_drain_version=1)

def _matches(actual, expected):
    return isinstance(actual, dict) and all(k in actual and type(actual[k]) is type(v) and actual[k] == v
               for k, v in expected.items())


def profile(e, node_field='node'):
    if not isinstance(e,dict):return False
    node = e.get(node_field)
    return (type(node) is int and node in (1, 2) and _matches(e, REQUIRED)
            and ('pcm_gfsk2m_ac1_version' not in e or _matches(e, {'pcm_gfsk2m_ac1_version':1}))
            and ('pcm_gfsk2m_stop_journal_version' not in e or
                 node==2 and _matches(e, {'pcm_gfsk2m_ac1_version':1,'pcm_gfsk2m_stop_journal_version':1}))
            and _matches(e.get('pcm_format') or {}, FORMAT)
            and all(type(e.get(k, 0)) is int and e.get(k, 0) == 0 for k in
                    ('pcm_body_periodic_version', 'vendor_install_version', 'vendor_child_map_version',
                     'vendor_b2_map_version', 'pcm_cold_control_version', 'iob_diagnostic_phase_version',
                     'vendor_ac1_version','vendor_parent_iv_version','vendor_ccm_selector_version'))
            and not any(e.get(k) for k in ('pcm_recovery_experiment', 'pcm_reconfigure_experiment',
                                          'pcm_period_switch_experiment', 'pcm_tx_unaligned_probe')))


def pair_profile(expected, *, peer_reset=False, periodic_body=False):
    if not any('pcm_gfsk2m_version' in v for v in expected.values()):
        return False
    if (periodic_body or peer_reset or len(expected)!=2 or
            not all(profile(x) for x in expected.values()) or
            len({x.get('pcm_gfsk2m_ac1_version') for x in expected.values()})!=1 or
            {x['node'] for x in expected.values()}!={1,2}):
        raise ValueError('two matching secure WS63 GFSK2M control builds required')
    return True


def suite_markers(image, node, ac1):
    # The initiator must never link the private responder-only policy.
    for name in (b'SUITE',b'SELECTORS',b'POLICY'):
        tag=b'[AUDIOCTRL] PCM_GFSK2M_'+name+b' '
        required=int(ac1 and (name!=b'POLICY' or node==2))
        if image.count(tag)!=required or image.count(tag+b'version=1 ')!=required:
            return False
    return True


def installed_profile(manifest, image):
    # A stripped version in a copied manifest must not downgrade admission.
    journal=int('pcm_gfsk2m_stop_journal_version' in manifest) if isinstance(manifest,dict) else 0
    if (not profile(manifest, 'control_node') or
            image.count(b'[AUDIOPCM] CONTROL_JOURNAL ')!=journal or
            image.count(b'[AUDIOPCM] CONTROL_JOURNAL version=2 ')!=journal or
            image.count(b'[AUDIOPCM] CONTROL_JOURNAL_END version=2 ')!=journal or
            not suite_markers(image,manifest.get('control_node'),'pcm_gfsk2m_ac1_version' in manifest) or
            any(image.count(marker)!=1 for marker in
                (PROFILE.encode(), b'[AUDIOCTRL] PCM_GFSK2M_MAP version=1 ',
                 b'[AUDIOPCM] PCM_GFSK2M_CRC version=1 '))):
        raise ValueError('explicit protected GFSK2M declaration and image witnesses required')
