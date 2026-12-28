"""Normal parent authentication evidence. Never an encrypted ISO/PCM verdict."""
import re


def observe_fresh_pair(data):
    """Explicit one-peer removal and real fresh authentication; not PCM acceptance."""
    definitions={
        'policy':rb'SECURITY_FRESH_PAIR enabled=1 scope=remove-only-test-peer-before-connect irq=0',
        'request':rb'PAIR_REMOVE_REQUEST initial_record=([01]) accepted=1 scope=only-test-peer irq=0',
        'removed':rb'PAIR_REMOVE_CONFIRMED api=0 callback=0 seen=1 native_absent=1 queues_quiet=1 foreign=0 irq=0',
        'initial':rb'PARENT_AUTH_INITIAL generation=(\d+) conn=(\d+) acb=(\d+) auth=0 encrypted=0 protection=0 irq=0',
        'auth_request':rb'PARENT_AUTH_REQUEST generation=(\d+) conn=(\d+) acb=(\d+) initiator=([01]) accepted=1 irq=0',
        'confirmed':rb'PARENT_AUTH_CONFIRMED generation=(\d+) conn=(\d+) acb=(\d+) auth=1 encrypted=1 protection=3840 auth_seen=1 pair_seen=1 api=0 auth_status=0 pair_status=0 elapsed_us=(\d+) scope=parent-only irq=0',
    }
    matches={name:list(re.finditer(rb'\[AUDIOCTRL\] '+pattern+rb'(?=\r?\n|\Z)',data)) for name,pattern in definitions.items()}
    checks={name+'_unique':len(matches[name])==data.count(b'[AUDIOCTRL] '+pattern.split(b' ')[0]+b' ')==1
            for name,pattern in definitions.items()}
    timers=observe_security_timers(data)
    checks['armed_timer_retirement']=timers['pass']
    if all(checks.values()):
        ordered=[matches[name][0] for name in definitions]
        initial=matches['initial'][0];confirmed=matches['confirmed'][0]
        checks['ordered']=all(a.end()<b.start() for a,b in zip(ordered,ordered[1:]))
        checks['same_parent']=initial.groups()==matches['auth_request'][0].groups()[:3]==confirmed.groups()[:3]
        checks['same_retirement']=int(initial[1])==timers['snapshots'][0]['generation']>0
        checks['confirmed_before_timer_retirement']=confirmed.end()<data.index(b'[AUDIOCTRL] SECURITY_TIMER_RETIRED ')
        checks['within_auth_deadline']=0<int(confirmed[4])<10000000
    return {'scope':'one-peer removal plus fresh auth/encryption and selected timer snapshot; not PCM/M4/M5, NV durability or complete recovery',
            'checks':checks,'timers':timers,'pass':all(checks.values()),'full_acceptance':False}


def observe_security_timers(data):
    """Selected boot-global timer retirement; zero creations are NOT exercised."""
    fields = 'generation created create_failed queued executed cancelled deleted stale failures pending high freed owner'.split()
    tag = b'[AUDIOCTRL] SECURITY_TIMER_RETIRED '
    rows = list(re.finditer(re.escape(tag)+b' '.join(name.encode()+rb'=(-?\d+)' for name in fields)+
        rb' scope=owned-SM-timers-not-full-generation irq=0(?=\r?\n|\Z)', data))
    parents = list(re.finditer(rb'\[AUDIOCTRL\] PARENT_AUTH_RETIRED generation=(\d+) fault=(-?\d+) notification_error=(\d+) scope=adapter-not-full-SM irq=0(?=\r?\n|\Z)', data))
    checks = {'unique_complete_snapshot':len(rows)==data.count(tag)==1,
              'unique_parent_retirement':len(parents)==data.count(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ')==1}
    snapshots = [dict(zip(fields,map(int,row.groups()))) for row in rows]
    exercised = timeout = False
    if all(checks.values()):
        s=snapshots[0];parent=parents[0];allocated=s['created']+s['create_failed']
        exercised=s['created']>0;timeout=s['executed']>0
        checks.update({
            'nonnegative_counters':all(v>=0 for v in s.values()),
            'same_generation':s['generation']==int(parent[1])>0,
            'timer_precedes_parent_retirement':rows[0].end()<parent.start(),
            'empty_without_fault':s['pending']==s['failures']==0,
            'bounded_high_water':0<=s['high']<=min(16,allocated) and bool(s['high'])==bool(allocated),
            'successful_timers_deleted':s['created']<=s['deleted']<=allocated,
            'queued_results_possible':s['executed']+s['cancelled']<=s['queued']<=allocated,
            'payload_frees_bounded':s['freed']<=allocated,
            'owner_observed_when_used':s['owner']>0 or allocated==0,
            'parent_notification_error_clear':int(parent[3])==0,
        })
    retirement=all(checks.values())
    return {'scope':'selected boot-global SM timer snapshot only; not fresh authentication, full security generation or recovery',
            'checks':checks,'snapshots':snapshots,'retirement_snapshot_pass':retirement,
            'armed_timer_observed':exercised,'native_timeout_observed':timeout,
            'status':'PASS_SELECTED_SNAPSHOT' if retirement and exercised else ('NOT_EXERCISED' if retirement else 'FAIL'),
            'pass':retirement and exercised,'full_acceptance':False}


def observe_security_queue(data):
    """One selected-command drain snapshot; never full SM/timer retirement."""
    fields = 'generation submitted executed cancelled rejected pending high failures stale producer consumer'.split()
    tag = b'[AUDIOCTRL] SECURITY_COMMAND_QUEUE_RETIRED '
    rows = list(re.finditer(re.escape(tag)+b' '.join(name.encode()+rb'=(-?\d+)' for name in fields)+
        rb' scope=selected-external-SM-not-timers irq=0(?=\r?\n|\Z)', data))
    parents = list(re.finditer(rb'\[AUDIOCTRL\] PARENT_AUTH_RETIRED generation=(\d+) fault=(-?\d+) notification_error=(\d+) scope=adapter-not-full-SM irq=0(?=\r?\n|\Z)', data))
    checks = {'unique_complete_snapshot':len(rows)==data.count(tag)==1,
              'unique_parent_retirement':len(parents)==data.count(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ')==1}
    snapshots = [dict(zip(fields,map(int,row.groups()))) for row in rows]
    if all(checks.values()):
        s=snapshots[0];parent=parents[0]
        checks.update({
            'same_generation':s['generation']==int(parent[1])>0,
            'queue_precedes_parent_retirement':rows[0].end()<parent.start(),
            'commands_exercised':s['submitted']>0 and s['executed']>0,
            'balanced':s['submitted']==s['executed']+s['cancelled'] and s['cancelled']>=0,
            'empty_without_fault':all(s[k]==0 for k in ('rejected','pending','failures','stale')),
            'bounded_high_water':0<s['high']<=min(20,s['submitted']),
            'task_contexts_observed':s['producer'] in (-1,) or s['producer']>0,
            'consumer_observed':s['consumer']>0,
            'parent_notification_error_clear':int(parent[3])==0,
        })
    return {'scope':'selected external SM command snapshot only; excludes armed timers, future producers and generation reuse',
            'checks':checks,'snapshots':snapshots,'pass':all(checks.values()),'full_acceptance':False}


def linked_security_queue(nm, disassembly):
    """Pinned WS63 selected external SM queue, not armed timer coverage."""
    pairs = (
        ('gle_sm_pairing_start', 'gle_sm_pairing_start_core'),
        ('gle_sm_pairing_remove', 'gle_sm_pairing_remove_core'),
        ('gle_sm_pairing_remove_all', 'gle_sm_pairing_remove_all_core'),
        ('gle_sm_set_all_unpaired', 'gle_sm_set_all_unpaired_core'),
        ('gle_sm_recover_key', 'gle_sm_recover_key_core'),
        ('gle_sm_enable_encryption', 'gle_sm_cmd_enable_encryption'),
        ('gle_sm_encryption_param_req_reply', 'gle_sm_cmd_encrypt_param_req_reply'),
        ('gle_sm_encryption_param_req_negative_reply', 'gle_sm_cmd_encrypt_param_req_negative_reply'),
        ('gle_sm_read_support_crypto_algo', 'gle_sm_cmd_read_support_crypto_algo'),
        ('gle_sm_timer_link_restart', 'gle_sm_timer_rtx'),
    )
    bodies = re.findall(r'^[0-9a-f]+ <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)', disassembly, re.M | re.S)
    def body(name):
        values = [code for symbol, code in bodies if symbol == name]
        if len(values) != 1:
            raise RuntimeError('Missing/ambiguous selected SM queue function: '+name)
        return values[0]
    def edge(caller, callee):
        return bool(re.search(r'^\s*[0-9a-f]+:\s+(?:[0-9a-f]+\s+)+(?:jal(?:16)?|j(?:16)?|call)\s[^\n]*<'+re.escape(callee)+r'>', body(caller), re.M))
    def pointer(caller, symbol, register):
        values = [int(line.split()[0], 16) for line in nm.splitlines() if line.endswith(' '+symbol)]
        if len(values) != 1:
            return False
        code = body(caller)
        if re.search(r'\bl\.li\s+'+register+r',0x'+format(values[0], 'x')+r'\b', code):
            return True
        # The timer fallback keeps its consumer in a callee-saved register:
        # lui s3,HI; ... call timer_restart_lite ...; addi a1,s3,LO.
        # Accept that exact constant construction only if the base is unchanged.
        for load in re.finditer(r'\blui\s+(s\d+),0x([0-9a-f]+)\b', code):
            base, high = load.groups()
            tail = code[load.end():]
            use = re.search(r'\baddi\s+'+register+','+base+r',(-?\d+)\b', tail)
            if not use:
                continue
            if re.search(r'\s[a-z][a-z0-9.]*\s+'+base+r',', tail[:use.start()]):
                continue
            if ((int(high,16)<<12)+int(use[1])) & 0xffffffff == values[0]:
                return True
        return False
    checks = {}
    for producer, consumer in pairs:
        checks[producer+'_gate'] = edge(producer, '__wrap_fsm_event_func_external')
        checks[producer+'_run'] = pointer(producer, consumer, 'a1')
        checks[producer+'_cancel'] = pointer(producer, 'gle_fsm_free_arg', 'a2')
    for label, caller, callee in (
        ('gate_tracks_selected', '__wrap_fsm_event_func_external', 'ws63_native_security_queue_post'),
        ('keeps_native_dispatcher', 'ws63_native_security_queue_post', 'fsm_event_func_external'),
        ('run_checks_ticket', 'security_execute', 'security_finish'),
        ('cancel_checks_ticket', 'security_cancel', 'security_finish'),
        ('retirement_checks_queue', 'parent_auth_queues', 'ws63_native_security_queue_quiescent'),
        ('retirement_reports_counts', 'parent_auth_retired', 'ws63_native_security_queue_get_stats'),
    ):
        checks[label] = edge(caller, callee)
    checks['installs_run_ticket'] = pointer('ws63_native_security_queue_post', 'security_execute', 'a1')
    checks['installs_cancel_ticket'] = pointer('ws63_native_security_queue_post', 'security_cancel', 'a2')
    if not all(checks.values()):
        raise RuntimeError('Selected SM queue link audit failed: '+repr(checks))
    return {'scope': 'selected external SM commands/fallback only; NOT armed timers, generation isolation or hardware acceptance',
            'checks': checks, 'full_acceptance': False}


def linked_auth(disassembly, ssap_recheck=False, material=False, before_media=False, auth_budget=False,
                query_responder=False, query_initiator=False):
    if type(auth_budget) is not bool:raise ValueError('typed AUTH budget link selection required')
    if query_initiator and not query_responder:raise ValueError('query initiator requires a query responder build')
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
    if auth_budget:
        edges['host_waits_completion']=('ws63_audio_control_poll','auth_budget_poll')
        edges['observer_preserves_actual_auth']=('auth_budget_poll','ws63_parent_auth_poll')
        edges['observer_labels_only_phase']=('auth_budget_poll','ws63_parent_auth_budget_phase')
    if before_media:
        edges['host_arms_identity']=('ws63_audio_control_poll','ws63_parent_auth_arm_before_media')
        edges.update({
            'early_arm_uses_same_material_owner': ('ws63_parent_auth_arm_before_media','ws63_parent_auth_arm'),
            'early_arm_requires_empty_media': ('ws63_parent_auth_arm_before_media','audio_service_session_security_quiescent'),
            'begin_rechecks_empty_media': ('ws63_parent_auth_begin','audio_service_session_security_quiescent'),
            'retire_rechecks_empty_media': ('ws63_parent_auth_retire','audio_service_session_security_quiescent'),
        })
    if query_responder:
        if not before_media or not material or ssap_recheck or auth_budget:
            raise ValueError('query responder requires the early native material owner')
        starter='ws63_audio_control_poll' if query_initiator else 'query_native_auth_arm'
        edges.update({
            'known_peer_gate': ('ws63_audio_control_poll','query_native_auth_arm'),
            'host_arms_identity': ('query_native_auth_arm','ws63_parent_auth_arm_before_media'),
            'query_pairing_owner': (starter,'query_native_auth_start'),
            'host_starts_query_auth': ('query_native_auth_start','ws63_parent_auth_begin'),
            'auth_callback': ('query_authenticated','ws63_parent_auth_notify'),
            'encryption_callback': ('query_paired','ws63_parent_auth_pair_notify'),
        })
        del edges['host_requests_pairing']
    if ssap_recheck:
        edges.update({
            'host_issues_real_read': ('ws63_audio_control_poll', 'audio_service_properties_recheck_begin'),
            'real_sdk_read': ('audio_service_properties_recheck_begin', 'ssapc_read_req'),
            'host_checks_read_result': ('ws63_audio_control_poll', 'audio_service_properties_recheck_poll'),
            'read_waits_native_notifications': ('audio_service_properties_recheck_poll', 'ws63_native_connection_quiescent'),
            'read_refreshes_deadline_clock': ('audio_service_properties_recheck_poll', 'uapi_tcxo_get_us'),
        })
    if material:
        edges.update({
            'bind_private_material': ('ws63_parent_auth_arm','ws63_parent_crypto_bind'),
            'confirm_private_material': ('ws63_parent_auth_poll','ws63_parent_crypto_seal'),
            'retire_private_material': ('ws63_parent_auth_retire','ws63_parent_crypto_retire'),
            'deferred_child_snapshot': ('child_crypto_report','ws63_parent_crypto_observe'),
            'native_selected_key_input': ('lm_gle_acb_retrieve_sk','__wrap_encrypt_set_ccmctr_session_key'),
            'key_keeps_rom_setter': ('__wrap_encrypt_set_ccmctr_session_key','encrypt_set_ccmctr_session_key'),
            'iv_keeps_native_adjustment': ('lm_gle_acb_set_iv','native_lm_gle_acb_set_iv'),
            'iv_keeps_rom_setter': ('native_lm_gle_acb_set_iv','encrypt_set_ccmctr_initial_vector'),
            'g_uses_iv_owner': ('lm_gle_acb_g_calculate_sk','lm_gle_acb_set_iv'),
            't_uses_iv_owner': ('lm_gle_acb_t_calculate_sk','lm_gle_acb_set_iv'),
        })
    # Local function names can repeat across objects. Select by unique callee;
    # require exactly one matching body, not the first same-named function.
    bodies = re.findall(r'^[0-9a-f]+ <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)', disassembly, re.M | re.S)
    checks = {key: sum(name == caller and '<'+callee+'>' in code for name, code in bodies) == 1
              for key, (caller, callee) in edges.items()}
    if not all(checks.values()):
        raise RuntimeError('Parent authentication link audit failed: '+repr(checks))
    return {'scope': 'linked call sites only; not authenticated hardware or encrypted ISO', 'checks': checks}


def observe_parent_auth(data, node, existing_key=False):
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
    initial = rows(b'PARENT_AUTH_INITIAL', 'generation conn acb auth encrypted protection irq'.split()) if existing_key else []
    checks = {
        'policy': data.count(b'SECURITY_POLICY parent_auth_after_pcm=1 scope=parent-only-not-encrypted-PCM irq=0') == 1,
        'unique_complete_rows': all(len(v) == 1 for v in (request, done, retired, closed)) and
            all(data.count(b'[AUDIOCTRL] '+tag+b' ') == 1 for tag in
                (b'PARENT_AUTH_REQUEST', b'PARENT_AUTH_CONFIRMED', b'PARENT_AUTH_RETIRED')),
        'no_control_failure': b'[AUDIOCTRL] FAIL ' not in data,
        'normal_control_end': len(re.findall(rb'\[AUDIOCTRL\] END .*scope=pcm-control', data)) == 1,
    }
    if existing_key:
        checks['initial_state_contract'] = (len(initial)==1 and
            data.count(b'[AUDIOCTRL] PARENT_AUTH_INITIAL ')==1 and
            data.count(b'SECURITY_ENTRY existing_authenticated_parent=1 scope=native-state-not-new-auth irq=0')==1)
    if checks['unique_complete_rows']:
        cr, c = closed[0]; qr, q = request[0]; dr, d = done[0]; rr, r = retired[0]
        checks.update({
            'ordered_after_media_close': cr < qr < dr < rr,
            'same_identity': q['generation'] == d['generation'] == r['generation'] == c['generation'] > 0
                and q['conn'] == d['conn'] and q['acb'] == d['acb'],
            'service_closed': not any(c[k] for k in ('active', 'ap1', 'ap2', 'irq')),
            'one_initiator': q['initiator'] == (1 if node == 1 else 0) and q['accepted'] == 1 and q['irq'] == 0,
            'confirmed_parent': all(d[k] == 1 for k in ('auth', 'encrypted', 'pair_seen'))
                and (d['auth_seen']==1 or existing_key and len(initial)==1 and initial[0][1]['auth']==1 and d['auth_seen']==0)
                and d['protection'] & 0x300 == 0x300 and all(d[k] == 0 for k in ('api', 'auth_status', 'pair_status')),
            'within_deadline': 0 <= d['elapsed_us'] < 10000000,
            'clean_adapter_retirement': r['fault'] == 0 and r['notification_error'] == 0,
        })
        if existing_key and len(initial)==1:
            ir,i=initial[0]
            checks['initial_parent_identity']=(ir<cr and i['generation']==q['generation'] and
                i['conn']==q['conn'] and i['acb']==q['acb'] and i['auth'] in (0,1) and
                i['encrypted']==i['protection']==i['irq']==0)
    result = {'scope': 'normal parent authentication only; no ISO key/MIC, full SM fence or encrypted PCM acceptance',
            'checks': checks, 'pass': all(checks.values()), 'full_acceptance': False,
            'requests': [v for _, v in request], 'confirmations': [v for _, v in done], 'retirements': [v for _, v in retired]}
    if existing_key:result['initial_states']=[v for _,v in initial]
    return result


def observe_native_material(data, parent_auth):
    """Metadata of real native inputs/erasure. No key values or ISO verdict."""
    ready=list(re.finditer(rb'\[AUDIOCTRL\] PARENT_MATERIAL_READY generation=(\d+) acb=(\d+) algorithm=(\d+) key_seen=1 iv_seen=1 sealed=1 scope=native-input-not-ISO irq=0(?=\r?\n|\Z)',data))
    retired=list(re.finditer(rb'\[AUDIOCTRL\] PARENT_MATERIAL_RETIRED generation=(\d+) fault=0 cleared=1 scope=private-copy-only irq=0(?=\r?\n|\Z)',data))
    confirmed=list(re.finditer(rb'\[AUDIOCTRL\] PARENT_AUTH_CONFIRMED ',data))
    end=list(re.finditer(rb'\[AUDIOCTRL\] PARENT_AUTH_RETIRED ',data))
    checks={'parent_lifecycle':parent_auth.get('pass') is True,
            'unique_complete_rows':len(ready)==len(retired)==len(confirmed)==len(end)==1 and
                data.count(b'[AUDIOCTRL] PARENT_MATERIAL_READY ')==data.count(b'[AUDIOCTRL] PARENT_MATERIAL_RETIRED ')==1}
    confirmations=parent_auth.get('confirmations',[])
    checks['parent_identity_available']=len(confirmations)==1
    if checks['unique_complete_rows'] and checks['parent_identity_available']:
        q,r,d=ready[0],retired[0],confirmations[0]
        checks.update({'same_identity':int(q[1])==int(r[1])==d['generation']>0 and int(q[2])==d['acb'],
                       'supported_native_algorithm':int(q[3]) in (0,1),
                       'ordered':q.start()<confirmed[0].start()<r.start()<end[0].start()})
    return {'scope':'private copies of native session inputs and their erasure only; no ISO installation, key agreement or nonce verification',
            'checks':checks,'pass':all(checks.values()),'full_acceptance':False}


def observe_secure_ssap(data, properties, parent_auth, maximum_sdu=320):
    """One real read in each direction, with live parent checks on client side.

    Server response is required after media close; it may precede its local
    client confirmation because tasks are asynchronous. No fabricated packet
    authentication, key correctness or encrypted-ISO verdict is inferred.
    """
    from lifecycle_evidence import pcm_capability_bytes
    def matches(pattern):
        return list(re.finditer(rb'\[AUDIOCTRL\] '+pattern+rb' irq=0(?=\r?\n|\Z)', data))
    req = matches(rb'PCM_PROPERTY_RECHECK_REQUEST generation=(\d+) conn=(\d+) uuid=101a handle=(\d+) accepted=1')
    done = matches(rb'PCM_PROPERTY_RECHECK_RESULT generation=(\d+) conn=(\d+) uuid=101a handle=(\d+) length=(\d+) value=([0-9a-f]+)')
    guard = matches(rb'PARENT_AUTH_TRAFFIC generation=(\d+) conn=(\d+) acb=(\d+) auth=1 encrypted=1 protection=(\d+) requests=1 completed=1 scope=standard-SSAP-not-ISO')
    auth = list(re.finditer(rb'\[AUDIOCTRL\] PARENT_AUTH_CONFIRMED ', data))
    close = list(re.finditer(rb'\[AUDIOCTRL\] PCM_CONFIG_CLOSE ', data))
    retire = list(re.finditer(rb'\[AUDIOCTRL\] PARENT_AUTH_RETIRED ', data))
    policy = b'SECURITY_TRAFFIC parent_auth_ssap_recheck=1 scope=standard-capability-read irq=0'
    checks = {'policy': data.count(policy)==1, 'parent_lifecycle': parent_auth.get('pass') is True,
              'complete_rows': len(parent_auth.get('confirmations',[]))==1 and all(len(v)==1 for v in (req,done,guard,auth,close,retire)) and
                  all(data.count(b'[AUDIOCTRL] '+name+b' ')==1 for name in
                      (b'PCM_PROPERTY_RECHECK_REQUEST',b'PCM_PROPERTY_RECHECK_RESULT',b'PARENT_AUTH_TRAFFIC'))}
    result = {'scope': 'standard SSAP capability bytes after parent encryption confirmation; not encrypted ISO, key/MIC negative tests or full SLE regression',
              'checks': checks, 'full_acceptance': False}
    if checks['complete_rows']:
        q,d,g = req[0],done[0],guard[0];expected=pcm_capability_bytes(maximum_sdu)
        checks.update({
            'ordered': close[0].start()<auth[0].start()<q.start()<d.start()<g.start()<retire[0].start(),
            'identity': int(q[1])==int(d[1])==int(g[1])>0 and int(q[2])==int(d[2])==int(g[2])
                and int(g[1])==parent_auth['confirmations'][0]['generation']
                and int(g[2])==parent_auth['confirmations'][0]['conn']
                and int(g[3])==parent_auth['confirmations'][0]['acb'],
            'requested_discovered_handle': int(q[3])==int(d[3])==properties.get('peer',{}).get(str(0x101a)),
            'full_standard_value': int(d[4])==len(expected) and d[5].decode()==expected.hex(),
            'still_encrypted': int(g[4])&0x300==0x300,
        })
        tail=data[close[0].start():]
        served=list(re.finditer(rb'PCM_PROPERTY_SERVE handle=(\d+) request=(\d+) status=0 length=(\d+) result=0 irq=0\r?\n',tail))
        checks['one_real_server_response']=(len(served)==tail.count(b'PCM_PROPERTY_SERVE ')==1 and
            int(served[0][1])==properties.get('local',{}).get(str(0x101a)) and int(served[0][3])==len(expected))
        result['handle']=int(d[3]);result['value_hex']=d[5].decode()
    result['pass']=all(checks.values());return result


def linked_iso_install(disassembly,build=None,*,publication=False):
    """Private construction/retirement edges; never a secure-PCM verdict."""
    if type(publication) is not bool:raise ValueError('typed publication installation selection required')
    constructor='evt_task_gle_iob_create_es_task' if publication else 'evt_task_gle_iob_init_sed'
    edges = {
        'constructor_installs_private_material': (constructor, 'ws63_parent_crypto_install_iob'),
        'constructor_tracks_partial_owner': (constructor, 'ws63_parent_crypto_iob_owned'),
        'real_session_key_setter': ('ws63_parent_crypto_install_iob', 'encrypt_set_ccmctr_session_key'),
        'real_iv_setter': ('ws63_parent_crypto_install_iob', 'encrypt_set_ccmctr_initial_vector'),
        'real_cipher_and_mic_enable': ('ws63_parent_crypto_install_iob', 'encrypt_enable_ccmctr_enc'),
        'host_reaps_private_installation': ('ws63_native_channel_poll', 'ws63_native_iob_reap_configured'),
        'reaper_waits_native_retirement': ('reap_crypto', 'ws63_parent_crypto_retire_iob'),
        'live_check_uses_private_epoch': ('crypto_live', 'ws63_parent_crypto_iob_live'),
        'native_start_checks_security': ('evt_task_gle_iob_start_cbk', 'crypto_live'),
    }
    bodies = re.findall(r'^[0-9a-f]+ <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)', disassembly, re.M | re.S)
    checks = {key: sum(name == caller and '<'+callee+'>' in code for name, code in bodies) == 1
              for key, (caller, callee) in edges.items()}
    if publication:
        from stack_audit import instructions
        from wake_budget_evidence import _sites,_reachable
        checks={key:sum(name==caller and len(_sites(instructions(body),callee))==1
                       for name,body in bodies)==1 for key,(caller,callee) in edges.items()}
        selected={name:instructions(code) for name,code in bodies if name in (constructor,'evt_task_gle_iob_init_sed')}
        code=selected.get(constructor,[])
        installs=_sites(code,'ws63_parent_crypto_install_iob');native=_sites(code,'native_evt_task_gle_iob_create_es_task')
        checks['no_initialization_crypto_consumption']=sum(name=='evt_task_gle_iob_init_sed' for name,_ in bodies)==1 and not _sites(selected.get('evt_task_gle_iob_init_sed',[]),'ws63_parent_crypto_install_iob')
        checks['install_to_native_publication_path']=bool(len(installs)==1 and native and
            any(_reachable(code,installs[0],site,set()) for site in native))
    from relay_budget_evidence import linked_channel_edge
    reaper=linked_channel_edge(disassembly,'ws63_native_iob_reap_configured',build)
    checks['host_reaps_private_installation']=reaper['pass_']
    if not all(checks.values()):
        raise RuntimeError('Private ISO installation link audit failed: '+repr(checks))
    return {'scope': 'linked private constructor/retirement only; no secure profile, scheduling or RF acceptance',
            'checks': checks, 'reaper_path':reaper,'publication_version':int(publication),
            'indirect_guard_order_proven':False,'full_acceptance': False}


def _stock_ft2_calls(assembly,build):
    """T-only OPEN has no local G proposal or accepted standard 0x22 peer.
    Check its real replacement path and two live validations around proposal.
    """
    from kernel_context_evidence import image_layout, selected_functions
    from wake_budget_evidence import logical_tail_sites
    required={
        'ws63_native_llcp_poll':('vendor_radio_compare',),
        'vendor_radio_compare':('vendor_layout','audio_ws63_radio_airtime','audio_iob_slots_measure',
                                'audio_iob_parent_measure','ws63_native_llcp_first_map'),
        'audio_ws63_radio_airtime':('audio_iob_psk2_airtime',),
        'work_open':('ws63_vendor_open_plan','ws63_parent_crypto_reserve_iob','ws63_native_channel_open_secure'),
        'ws63_vendor_open_plan':('vendor_active','audio_ws63_pcm_proposal','vendor_ft2_wire'),
        'vendor_active':('live','vendor_group_unchanged','vendor_layout'),
        'ws63_native_iob_start_into':('first_map_capture','ws63_native_iob_start_configured'),
        'first_map_capture':('ws63_native_llcp_first_map','ws63_vendor_first_guard'),
        'ws63_vendor_first_guard':('vendor_active','vendor_ft2_wire'),
        'ws63_parent_crypto_install_iob':('identity','child_sync_matches'),
        'ws63_parent_crypto_iob_live':('identity','child_sync_matches'),
    }
    if build is None:raise ValueError('FT2 requires the linked follower ELF')
    selected=selected_functions(image_layout(build),assembly,required)
    sites={}
    for caller,targets in required.items():
        code=selected[caller]['instructions']
        sites[caller]={}
        for name in targets:
            pcs,_=logical_tail_sites(code,name)
            count=2 if (caller,name) in (('ws63_vendor_open_plan','vendor_active'),
                                         ('ws63_parent_crypto_install_iob','child_sync_matches')) else 1
            if len(pcs)!=count:raise ValueError(f'FT2 follower edge {caller} -> {name}: {len(pcs)}')
            sites[caller][name]=pcs
    proposal=sites['ws63_vendor_open_plan']
    if not (proposal['vendor_active'][0] < proposal['audio_ws63_pcm_proposal'][0] <
            proposal['vendor_ft2_wire'][0] < proposal['vendor_active'][1]):
        raise ValueError('FT2 OPEN no longer brackets the proposal with both live checks')
    return sites


def linked_secure_pcm(disassembly,build=None,*,media_rebind=False,vendor_ft2_p0=False):
    """Explicit experimental path; no inference from a profile name alone."""
    edges={
        'g_identity':('send_proposal','ws63_parent_crypto_reserve_iob'),
        't_identity':('work_open','ws63_parent_crypto_reserve_iob'),
        'proposal_budget':('send_proposal','ws63_native_iob_translate_owned'),
        'peer_subset':('work_open','audio_ws63_pcm_peer_supported'),
        'secure_open':('work_open','ws63_native_channel_open_secure'),
        'secure_open_owner':('ws63_native_channel_open_secure','open_owned'),
        'open_budget':('open_owned','ws63_native_iob_translate_owned'),
        'live_budget':('ws63_native_channel_poll','ws63_native_iob_translate_owned'),
        'owned_constructor':('ws63_native_channel_poll','ws63_native_iob_start_owned'),
        'constructor_budget':('ws63_native_iob_start_owned','ws63_native_iob_translate_owned'),
        'constructor_installer':('ws63_native_iob_start_owned','ws63_native_iob_start_configured'),
        'tx_owner_health':('security_ok','ws63_native_iob_secure'),
        'tx_mic':('security_ok','encrypt_is_tx_mic_en'),
        'tx_native_identity':('ws63_native_iob_secure','crypto_live'),
        'public_attach_security':('audio_session_backend_attach','audio_service_session_security_ready'),
        'public_request_security':('audio_session_backend_request','audio_service_session_security_ready'),
        'public_transmit_security':('audio_session_backend_transmit_origin','audio_service_session_security_ready'),
        'public_poll_security':('audio_session_backend_poll','audio_service_session_security_ready'),
        'public_private_owner':('audio_service_session_security_ready','ws63_parent_crypto_ready'),
    }
    if type(media_rebind) is not bool:raise ValueError('typed media rebind selection required')
    if type(vendor_ft2_p0) is not bool or vendor_ft2_p0 and not media_rebind:
        raise ValueError('FT2 requires the explicit retained T profile')
    if media_rebind:
        edges.update(media_private_health=('media','ws63_native_iob_secure'),
            media_retained_storage=('media','ws63_native_tx_quiescent'),
            media_publication=('media','audio_as_owner_media_backend'))
    bodies=re.findall(r'^[0-9a-f]+ <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
    checks={label:sum(name==caller and '<'+callee+'>' in code for name,code in bodies)==1
            for label,(caller,callee) in edges.items()}
    follower={}
    if vendor_ft2_p0:
        # Keep all shared security, capacity, publication and retirement tests.
        # Deliberately reject a dual-role or mixed OPEN image under this gate.
        excluded={label:checks.pop(label) for label in ('g_identity','proposal_budget','peer_subset')}
        if any(excluded.values()) or any(name in ('send_proposal','audio_ws63_pcm_peer_supported')
                                         for name,_ in bodies):
            raise ValueError('FT2 T image contains another OPEN path')
        follower=dict(stock_t_edges=_stock_ft2_calls(disassembly,build),
                      absent_standard_and_g_edges=excluded,stock_t_profile='FT2/P0')
    from relay_budget_evidence import linked_channel_edge
    paths={label:linked_channel_edge(disassembly,target,build) for label,target in
        (('live_budget','ws63_native_iob_translate_owned'),('owned_constructor','ws63_native_iob_start_owned'))}
    workspace=linked_channel_edge(disassembly,'ws63_native_iob_start_into',build)
    if workspace['pass_']:
        # The one-workspace constructor moved live translation inside the
        # actual called installer. Require BOTH edges, never merely its symbol
        # or an uncalled legacy start_owned wrapper which also remains linked.
        from stack_audit import instructions
        constructors=[code for name,code in bodies if name=='ws63_native_iob_start_into']
        def called(target):
            return len(constructors)==1 and sum(op in ('j','j16','jal','jal16','call','tail') and
                bool(re.search(r'<'+re.escape(target)+r'>$',arg)) for _,op,arg in instructions(constructors[0]))==1
        checks['constructor_budget']=called('ws63_native_iob_translate_owned')
        checks['constructor_installer']=called('ws63_native_iob_start_configured')
        paths['owned_constructor']=workspace
        paths['live_budget']=dict(pass_=workspace['pass_'] and checks['constructor_budget'],
            channel=workspace,constructor='ws63_native_iob_start_into',scope='called workspace -> actual live translation edge')
    checks.update({label:path['pass_'] for label,path in paths.items()})
    prepare=[code for name,code in bodies if name=='audio_service_session_parent_prepare']
    checks['no_unimplemented_protected_parent_update']=(len(prepare)==1 and
        '<ws63_parent_update_begin>' not in prepare[0] and '<ws63_parent_crypto_ready>' in prepare[0])
    if not all(checks.values()):raise RuntimeError('Secure PCM path link audit failed: '+repr(checks))
    return {'scope':'real linked secure candidate path only; no RF/MIC/PCM acceptance',
            'checks':checks,'channel_paths':paths,'workspace_constructor':workspace['pass_'],**follower,
            'media_rebind_version':int(media_rebind),'full_acceptance':False}


def linked_retained_identity(assembly,build):
    """Sized getter FUNC and pinned ROM entry calls; no ROM body/time bound."""
    import subprocess
    from stack_audit import READELF
    from kernel_context_evidence import image_layout,selected_functions
    from build_audio import cold_control_call_witness
    name='ws63_parent_crypto_identity_progress_read'
    selected=selected_functions(image_layout(build),assembly,(name,))
    symbols=subprocess.check_output([str(READELF),'-sW',str(build/'ws63-audio.elf')],text=True)
    rows=[line.split() for line in symbols.splitlines() if len(line.split())>=8 and line.split()[7]=='uapi_tcxo_get_us']
    if len(rows)!=1 or rows[0][3]!='NOTYPE' or rows[0][6]!='ABS' or int(rows[0][1],16)!=0x10d34a:
        raise ValueError('unique pinned WS63 ROM TCXO entry required')
    clock=[]
    for address,op,arg in selected[name]['instructions']:
        if op not in ('jal','jal16','j','j16','call','tail'):continue
        target=re.search(r'\b([0-9a-f]+) <uapi_tcxo_get_us>$',arg)
        if target and int(target[1],16)==0x10d34a:clock.append(address)
    edges=(('ws63_service_channel_stopped','ws63_native_tx_quiescent'),
        ('ws63_service_channel_stopped','ws63_native_tx_capacity_get'),
        ('ws63_service_channel_stopped',name),(name,'__wrap_osal_irq_lock'),(name,'__wrap_osal_irq_restore'))
    checks={a+'->'+b:cold_control_call_witness(assembly,a,b) for a,b in edges}
    checks['two_pinned_ROM_clock_calls_in_getter_FUNC']=len(clock)==2
    if not all(checks.values()):raise ValueError('retained identity cold-copy call audit failed: '+repr(checks))
    return dict(checks=checks,selected=selected,clock_entry=0x10d34a,clock_sites=clock,
        scope=linked_retained_identity.__doc__,full_acceptance=False)


def linked_identity_cache(assembly,build):
    """Actual FUNC boundaries, preserving cold validation and live checks."""
    from kernel_context_evidence import image_layout,selected_functions
    from wake_budget_evidence import _sites,_reachable
    names=('installed_identity','ws63_parent_crypto_iob_live','live_parent','identity','ws63_parent_crypto_install_iob','evt_task_comm_env_get')
    layout=image_layout(build)
    selected=selected_functions(layout,assembly,names);code={k:v['instructions'] for k,v in selected.items()}
    import subprocess
    from stack_audit import READELF
    symbols=subprocess.check_output([str(READELF),'-sW',str(build/'ws63-audio.elf')],text=True)
    env_edge=crypto_env_edge(assembly,layout,symbols,(build/'ws63-audio.map').read_text(),
        code['ws63_parent_crypto_iob_live'],selected['evt_task_comm_env_get'])
    leaf=code['installed_identity'];live=code['ws63_parent_crypto_iob_live']
    fast=_sites(live,'installed_identity');cold=_sites(live,'identity')
    checks=dict(cold_constructor_revalidates=bool(_sites(code['ws63_parent_crypto_install_iob'],'identity')),
        cache_lookup_is_leaf=not any(o in ('jal','jalr','call','tail') for _,o,_ in leaf),
        exact_fast_and_fallback_sites=len(fast)==len(cold)==1,
        cache_branch_cannot_reenter_identity=bool(len(fast)==len(cold)==1 and not _reachable(live,fast[0],cold[0],set())),
        live_parent_rechecked=bool(_sites(live,'live_parent')),
        native_environment_rechecked=env_edge['pass_'],
        native_type_rechecked=bool(_sites(live,'em_get_sed_type')),
        task_authentication_rechecked=bool(_sites(code['live_parent'],'gle_sm_link_is_authenticated')),
        task_encryption_rechecked=bool(_sites(code['live_parent'],'gle_sm_link_is_encrypted')))
    if not all(checks.values()):raise ValueError('identity cache actual selected-call audit failed: '+repr(checks))
    return dict(scope='actual selected ELF calls/control reachability, not all CFG/ROM/security or future WCET; SED/tuple semantics covered by separate models',
        selected=selected,environment_edge=env_edge,checks=checks,full_acceptance=False)


def rom_callback_edge(assembly,layout,symbols,map_text,live,target,callee,veneer,address):
    """Pinned4B executable zero-size FUNC veneer, bounded by its actual map input."""
    from wake_budget_evidence import _sites,_body
    if _sites(live,callee):
        return dict(pass_=True,direct=True,scope='actual caller to selected getter FUNC')
    name=veneer;checks={}
    syms=[p for line in symbols.splitlines() if len(p:=line.split())>=8 and p[7]==name]
    matches=[s for s in layout['sections'] if len(syms)==1 and s['index']==syms[0][6] and
        'AX' in s['flags'] and s['address']<=address and (address+4)<=s['address']+s['size']]
    checks['actual_executable_zero_size_FUNC_symbol']=bool(len(syms)==1 and syms[0][3]=='FUNC' and
        int(syms[0][1],16)==address and int(syms[0][2])==0 and len(matches)==1)
    checks['map_input_bounds4']=bool(re.search(r'^ \.'+re.escape(callee)+r'\.romcall\.text\n\s+0x0*'+format(address,'x')+r'\s+0x4\s+[^\n]*librom_callback\.a\(rom_callback\.S\.obj\)',map_text,re.M))
    try:code=_body(assembly,name)
    except ValueError:code=[]
    checks['one_tail_to_selected_getter']=bool(len(code)==1 and code[0][0]==address and
        code[0][1] in ('j','j16','tail') and re.fullmatch(format(target['address'],'x')+r' <'+re.escape(callee)+r'>',code[0][2]))
    checks['caller_reaches_veneer']=bool(_sites(live,name))
    return dict(pass_=all(checks.values()),direct=False,checks=checks,instructions=code,
        scope='selected call to pinned zero-size FUNC/executable4B SDK veneer to real ELF getter FUNC; no arbitrary data-heading or ROM-dump inference')


def crypto_env_edge(assembly,layout,symbols,map_text,live,target):
    """Existing pinned getter ABI, through the shared strict veneer checker."""
    return rom_callback_edge(assembly,layout,symbols,map_text,live,target,
        'evt_task_comm_env_get','__wrap_evt_task_comm_env_get',0x14cc88)


def linked_identity_encoding(assembly,build):
    """Bounded actual FUNC calls: one encode plus the same pure constraints.

    No claim about CPU cycles, whole IRQ duration, native radio or PCM quality.
    """
    from kernel_context_evidence import image_layout,selected_functions
    from wake_budget_evidence import _sites
    names=('identity','audio_iob_syncword_encode_validated','audio_iob_syncword_validate',
        'audio_iob_syncword_encode','validate_words','ws63_parent_crypto_iob_live','live_parent')
    selected=selected_functions(image_layout(build),assembly,names)
    code={k:v['instructions'] for k,v in selected.items()}
    checked=code['audio_iob_syncword_encode_validated'];identity=code['identity']
    checks=dict(identity_uses_checked_once=len(_sites(identity,'audio_iob_syncword_encode_validated'))==1,
        identity_has_no_second_encode=not _sites(identity,'audio_iob_syncword_encode') and not _sites(identity,'audio_iob_syncword_validate'),
        checked_encodes_once=len(_sites(checked,'audio_iob_syncword_encode'))==1,
        checked_validates_encoded_words=len(_sites(checked,'validate_words'))==1,
        legacy_validator_preserved=len(_sites(code['audio_iob_syncword_validate'],'audio_iob_syncword_encode'))==1 and
            len(_sites(code['audio_iob_syncword_validate'],'validate_words'))==1,
        live_parent_rechecked=bool(_sites(code['ws63_parent_crypto_iob_live'],'live_parent')),
        live_identity_still_checked=bool(_sites(code['ws63_parent_crypto_iob_live'],'identity')))
    if not all(checks.values()):raise ValueError('checked identity actual selected-call audit failed: '+repr(checks))
    return dict(version=1,selected=selected,checks=checks,full_acceptance=False,
        scope='selected actual FUNC calls only; no operation time/WCET/whole security or media proof')
