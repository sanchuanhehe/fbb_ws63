"""Normal parent authentication evidence. Never an encrypted ISO/PCM verdict."""
import re


def linked_auth(disassembly):
    edges = {
        'host_arms_identity': ('ws63_audio_control_poll', 'ws63_parent_auth_arm'),
        'host_requests_pairing': ('ws63_audio_control_poll', 'ws63_parent_auth_begin'),
        'sdk_request': ('ws63_parent_auth_begin', 'sle_pair_remote_device'),
        'auth_callback': ('authenticated', 'ws63_parent_auth_notify'),
        'encryption_callback': ('paired', 'ws63_parent_auth_pair_notify'),
        'host_waits_completion': ('ws63_audio_control_poll', 'ws63_parent_auth_poll'),
        'media_retirement': ('ws63_parent_auth_begin', 'audio_service_session_media_quiescent'),
        'actual_parent': ('parent_auth_observe', 'ws63_native_llcp_parent'),
        'native_auth': ('parent_auth_observe', 'gle_sm_link_is_authenticated'),
        'native_encryption': ('parent_auth_observe', 'gle_sm_link_is_encrypted'),
        'retired_native_record': ('ws63_parent_auth_retire', 'gle_dm_secu_link_find_by_handle'),
        'retired_notifications': ('parent_auth_queues', 'ws63_native_connection_quiescent'),
    }
    # Local function names can repeat across objects. Select by unique callee;
    # require exactly one matching body, not the first same-named function.
    bodies = re.findall(r'^[0-9a-f]+ <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)', disassembly, re.M | re.S)
    checks = {key: sum(name == caller and '<'+callee+'>' in code for name, code in bodies) == 1
              for key, (caller, callee) in edges.items()}
    if not all(checks.values()):
        raise RuntimeError('Parent authentication link audit failed: '+repr(checks))
    return {'scope': 'linked call sites only; not authenticated hardware or encrypted ISO', 'checks': checks}


def observe_parent_auth(data, node):
    """Strict one-attempt log contract. No global PCM acceptance changes."""
    def rows(tag, fields):
        pat = rb'\[AUDIOCTRL\] '+tag+rb' '+b' '.join(n.encode()+rb'=(-?\d+)' for n in fields)
        suffix = {b'PARENT_AUTH_CONFIRMED': rb' scope=parent-only irq=0',
                  b'PARENT_AUTH_RETIRED': rb' scope=adapter-not-full-SM irq=0'}.get(tag, b'')
        matches = list(re.finditer(pat+suffix+rb'(?=\r?\n|\Z)', data))
        return [(m.start(), dict(zip(fields, map(int, m.groups())))) for m in matches]
    request = rows(b'PARENT_AUTH_REQUEST', 'generation conn acb initiator accepted irq'.split())
    done = rows(b'PARENT_AUTH_CONFIRMED', 'generation conn acb auth encrypted protection auth_seen pair_seen api auth_status pair_status elapsed_us'.split())
    retired = rows(b'PARENT_AUTH_RETIRED', 'generation fault notification_error'.split())
    closed = rows(b'PCM_CONFIG_CLOSE', 'generation active ap1 ap2 irq'.split())
    checks = {
        'policy': data.count(b'SECURITY_POLICY parent_auth_after_pcm=1 scope=parent-only-not-encrypted-PCM irq=0') == 1,
        'unique_complete_rows': all(len(v) == 1 for v in (request, done, retired, closed)) and
            all(data.count(b'[AUDIOCTRL] '+tag+b' ') == 1 for tag in
                (b'PARENT_AUTH_REQUEST', b'PARENT_AUTH_CONFIRMED', b'PARENT_AUTH_RETIRED')),
        'no_control_failure': b'[AUDIOCTRL] FAIL ' not in data,
        'normal_control_end': len(re.findall(rb'\[AUDIOCTRL\] END .*scope=pcm-control', data)) == 1,
    }
    if checks['unique_complete_rows']:
        cr, c = closed[0]; qr, q = request[0]; dr, d = done[0]; rr, r = retired[0]
        checks.update({
            'ordered_after_media_close': cr < qr < dr < rr,
            'same_identity': q['generation'] == d['generation'] == r['generation'] == c['generation'] > 0
                and q['conn'] == d['conn'] and q['acb'] == d['acb'],
            'service_closed': not any(c[k] for k in ('active', 'ap1', 'ap2', 'irq')),
            'one_initiator': q['initiator'] == (1 if node == 1 else 0) and q['accepted'] == 1 and q['irq'] == 0,
            'confirmed_parent': all(d[k] == 1 for k in ('auth', 'encrypted', 'auth_seen', 'pair_seen'))
                and d['protection'] & 0x300 == 0x300 and all(d[k] == 0 for k in ('api', 'auth_status', 'pair_status')),
            'within_deadline': 0 <= d['elapsed_us'] < 10000000,
            'clean_adapter_retirement': r['fault'] == 0 and r['notification_error'] == 0,
        })
    return {'scope': 'normal parent authentication only; no ISO key/MIC, full SM fence or encrypted PCM acceptance',
            'checks': checks, 'pass': all(checks.values()), 'full_acceptance': False,
            'requests': [v for _, v in request], 'confirmations': [v for _, v in done], 'retirements': [v for _, v in retired]}
