"""Reconcile bounded CDC1 selector and PD observations. Offline, no secret material."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import ccm_selector as ccm
import media_evidence as media
import tx_retire_track as retire
from observe_309 import CCM_DUAL_TRIAL
from sed_channels import RF
from tx_retire_relation import BASE


def require(ok, why):
    if not ok:
        raise ValueError(why)


def compare_suite(pair, g, t):
    """A successful comparison covers only the published brackets, not every engine invocation."""
    suite = pair['suite_t']
    cm = pair['member_auth']['indication']
    expected = {1: 'SM4', 2: 'AES'}.get(cm['crypto_algo'])
    require(expected and all(cm[k] == suite[k] for k in ('crypto_algo','integr_chk_ind','both_enabled'))
            and cm['both_enabled'] and g['expected'] == expected
            and pair['fangge_checks']['suite_binding'] and pair['fangge_checks']['suite_both_ac1'],
            'unbound CM selection')
    checks = {}
    for role, points in (('G', g), ('T', t)):
        valid = [p for p in points['points'] if p['valid']]
        different = [p['slot'] for p in valid if p['first']['parent'] != expected
                     or p['first']['child'] != expected]
        checks[role] = dict(observed=len(valid), complete=points['complete'], mismatched_slots=different,
                            all_expected=False if different else True if points['complete'] else None)
    return dict(algorithm=expected, checks=checks, engine_execution=None,
                continuous_coverage=False, sender_mic=None, receiver_mic=None, status_8010_is_mic=None)


def count_if_base_applies(base, sn):
    """Conditional 39-bit arithmetic only. A sampled base may advance before the selected TX."""
    require(type(base) is int and 0<=base<1<<39 and type(sn) is int and 0<=sn<32, 'invalid base or PHY SN')
    return (base + sn) % (1 << 39)


def bind_tx(rows, ledger):
    """Join each local PD to one specific program/retire instance. PD offsets alone are reused."""
    candidates = defaultdict(list)
    for row in ledger['rows']:
        candidates[(row['event'], row['pd'])].append(row)
    early = {r['ticket']: r for r in ledger['first_four']}
    joined = []
    for pd in rows:
        if not pd['valid']:
            continue
        matches = candidates.get((pd['event'],pd['offset']), ())
        require(len(matches) == 1, 'ambiguous TX load')
        r = matches[0]
        capture = early.get(r['ticket'])
        if capture:
            require((capture['event'], capture['pd'], capture['length'], capture['words']['w4'],
                     capture['words']['w24']) ==
                    (pd['event'], pd['offset'], pd['length'], pd['control'], pd['length_word']),
                    'first-four TXPD mismatch')
        # No ticket==event or ordinal==ticket identity assumption.
        joined.append(dict(event=r['event'], pd=r['pd'], ordinal=pd['ordinal'], ticket=r['ticket'],
                           retire_event=r['retire_event'], head=r['head'], head_owner=r['head_owner'],
                           local_pd_cross_check=capture is not None, tx_sn=pd['tx_sn'], local_base=pd['base'],
                           count_if_sn_and_sampled_base_apply=count_if_base_applies(pd['base'],pd['tx_sn'])))
    require(len({r['ticket'] for r in joined}) == len(joined), 'repeated retirement join')
    require(all(x['ticket'] < y['ticket'] for x,y in zip(joined,joined[1:])), 'retirement order')
    return joined


def _rx_class(item):
    if item['kind'] == 'clean_nonzero':
        return media.RXPD_DONE, None
    if item['kind'] == 'error' and item['raw11']:
        return item['signature'], item['raw11']
    return None


def _rx_signature(status, length, observed):
    require(type(status) is int and 0 <= status <= 0xffff, 'invalid T RXPD status')
    sig = status & (media.RXPD_MASK | media.RXPD_DONE)
    require(observed and sig == observed[0] and (observed[1] is None or length == observed[1]),
            'RX event/PD mismatch')
    return sig


def bind_rx(rows, track):
    """The old event classifier is a separate *local* check, not evidence of a transmitted packet."""
    event_count = {}
    for i in range(len(track['codes'])):
        desc = _rx_class(track['legend'][str(track['codes'][i])])
        if desc:
            event_count[(track['first']+i) & 0xffff] = desc
    result = []
    for pd in rows:
        if not pd['valid']:
            continue
        obs = event_count.pop(pd['event'], None)
        sig = _rx_signature(pd['status'], pd['length'], obs)
        result.append(dict(ordinal=pd['ordinal'], event=pd['event'], pd=pd['offset'], signature=sig,
                           length=pd['length'], local_base=pd['base'], peer_tx_sn=None, actual_count=None))
    return result, sorted(event_count)


def packet_coverage(suite, packets, ledger):
    tx, rx = packets['tx'], packets['rx']
    programmed = bind_tx(tx['rows'], ledger)
    seen, missing_rx = bind_rx(rx['rows'], ledger['track'])
    require(len(programmed) <= ledger['loads'], 'more PD than programs')
    complete = packets['complete'] and len(programmed) == ledger['loads'] and not missing_rx
    hist = {}
    for name, stream in [('tx',tx), ('rx',rx)]:
        valid = [r for r in stream['rows'] if r['valid']]
        hist[name] = dict(valid=len(valid), overflow=stream['overflow'],
                          different=[r['ordinal'] for r in valid if r['child'] != suite['algorithm']],
                          length=dict(Counter(r['length'] for r in valid)),
                          observed=dict(Counter(r['child'] for r in valid)),
                          sed76_delta=dict(Counter((r['sed76']-r['event'])%65536 for r in valid)),
                          base_delta=dict(Counter(r['base']-r['event'] for r in valid)))
    return dict(complete=complete, histogram=hist, programmed=programmed, rx_events=seen,
                unobserved_rx=missing_rx, tx_to_rf=None, rx_to_rf=None, delivery=None,
                rx_signatures=dict(Counter(hex(row['signature']) for row in seen)),
                scope='Local PD, SED, retirement and event snapshots. No radio or MIC verdict.')


def leader_timing(points, pair):
    """Explain the early idle observation opportunity on the G task clock."""
    by_slot = {p['slot']:p for p in points if p['valid']}
    first = pair['first_tx_icb']
    auth = pair['member_auth']
    due = pair['fangge']['source_begin'] + 10000
    end = by_slot[2]['end_us'] if 2 in by_slot else None
    late = by_slot[5]['begin_us'] if 5 in by_slot else None
    return dict(first_icb_us=first['observed_us'], first_vector=first['complete_vector'],
                first_psn=first['psn'], sdu_octets=first['sdu_field'], icb_octets=first['length'],
                first_queue_code=auth['queue_code'], first_queue_bound=auth['first_accepted_queue'] is not None,
                missing=[i for i in range(8) if i not in by_slot], next_due_us=due,
                early_remaining_us=None if end is None else due-5000-end,
                later_poll_remaining_us=None if late is None else due-late, first_tx_event=None)


def non_packet_status(pair, raw, owner):
    """Bind DOWN and local validity checks to this member, never to a packet."""
    from secure_pcm_evidence import _row, child_failure_observation
    generation, epoch, acb, iob = owner
    binding, tail = pair['binding'], pair['credit_tail']
    fields = ('generation','conn','set','slot','member_handle','group_handle')
    keys = ('g_generation','g_connection','external_set','member_slot','g_handle','g_local_group')
    require(tail['consistent'] and tail['checks']['native_down'] and tail['down_count']==1
            and tuple(tail[k] for k in fields)==tuple(binding[k] for k in keys)
            and tail['slot']==binding['label'] and 0 <= tail['down_reason'] <= 255,
            'G DOWN does not match the member receipt')
    lines = [line for line in raw.splitlines() if b'[AUDIOCTRL] CONNECTION ' in line]
    require(len(lines)==2, 'ambiguous T parent lifetime')
    up, down = [_row(line,'CONNECTION','id state reason irq','CTRL') for line in lines]
    end = _row(raw,'QUERY_RESPONDER_END',
               'version generation conn down reason auth_events auth_status foreign irq','CTRL')
    require(up and down and end and binding['t_acb']==acb==up['id']==down['id']==end['conn']
            and end['generation']==generation and end['version']==2
            and (up['state'], down['state'], end['down'])==(1,2,1)
            and up['irq']==down['irq']==end['irq']==end['foreign']==end['auth_status']==0
            and end['auth_events']==1 and 0 <= down['reason']==end['reason'] <= 255,
            'T parent DOWN and responder disagree')
    failure = child_failure_observation(raw)
    live = failure['live']
    require(failure['observation_pass'] and tuple(live.get(k) for k in
            ('generation','epoch','acb','iob','role','retired'))==(*owner,1,1),
            'T rejection belongs to a different child')
    first = failure['record']
    return dict(version=1,
        g_member_down={**{k:tail[k] for k in fields}, 'reason':tail['down_reason']},
        t_parent_down=dict(generation=generation,acb=acb,reason=down['reason'],
                           local=down['reason']==0x11 if down['reason'] in (0x10,0x11) else None),
        t_local_check=dict(generation=generation,epoch=epoch,iob=iob,first=first['first'],
                           reason=first['reason'],count=first['failures'],
                           first_reason_is_live_parent=first['reason']==20 if first['failures'] else None),
        independent_sender_mic=None,independent_receiver_match=None,exclusive_rxpd_reason=None,
        scope='Connection and local retirement records only. No per-PDU integrity result.')


def review(*, g_brackets=False, retirement_bins=False, edge_report=None, return_windows=False,
           g_publication=False, rx_control=False, pd_aliases=False, joint_routes=False,
           directional_pds=False, g_first_returns=False):
    if directional_pds:
        joint_routes = True
    if joint_routes:
        g_brackets = return_windows = pd_aliases = True
    require(not pd_aliases or edge_report is not None, 'PD alias check requires the sealed edge fit')
    require(not return_windows or (edge_report is not None and g_brackets),
            'return windows require both the sealed edge fit and G brackets')
    root = BASE / CCM_DUAL_TRIAL
    pair = media.review(root)
    ledger = retire.report(CCM_DUAL_TRIAL)
    require(ledger['complete'], 'incomplete retirement replay')
    raw = (root/'observe/23121309.uart.bin').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == ledger['uart_sha256'], 'UART provenance')
    offset = ledger['reset_offset']
    require(not any(mark in raw[:offset] for mark in
                    (b'CCM_SELECTOR_RETIRED', b'CCM_PD ', b'CCM_BLOCK ')), 'orphan PD before reset')
    report = pair['link_setup']['record']
    owner = tuple(report[k] for k in ('generation','epoch','acb','iob'))
    b = pair['binding']
    scope = ledger['scope']
    require(owner == (scope['parent'], scope['epoch'], b['t_acb'], scope['handle'])
            and pair['ws63']['TX_LEDGER'] == [ledger['ledger']]
            and pair['suite_t'] == ledger['t_cm_selection'], 'crossed owner')
    g = ccm.member_points((root/'observed-3372/ccm-selector.bin').read_bytes(), b,
                          pair['member_auth'], pair['group_install'])
    t = ccm.follower_points(raw[offset:], *owner)
    suite = compare_suite(pair, g, t)
    packets = ccm.follower_packets(raw[offset:])
    require(packets['tx'] is not None and packets['rx'] is not None and
            tuple(packets[k] for k in ('generation','epoch','acb','iob')) == owner,
            'unbound PD tracks')
    coverage = packet_coverage(suite, packets, ledger)
    result = dict(window=root.name, seal=ledger['seal_sha256'], plan=ledger['plan_sha256'],
                  uart=ledger['uart_sha256'], owner=owner, selectors=suite, g=g, t=t,
                  member={k:v for k,v in b.items() if k not in ('peer','b2')},
                  leader=leader_timing(g['points'],pair), coverage=coverage, packets=packets)
    if edge_report is not None:
        result['transition'] = transition(pair, result, root, edge_report, return_windows=return_windows,
                                          pd_aliases=pd_aliases, joint_routes=joint_routes,
                                          directional_pds=directional_pds)
    if g_brackets:
        result['g_brackets'] = check_g_bounds(pair, packets)
        if edge_report is not None:
            result['g_head_bound'] = check_head_bound(pair, g['points'])
    if g_publication or g_first_returns:
        result['g_publication'] = check_publication(pair, g['points'], result['leader'])
    if g_first_returns:
        result['g_first_returns'] = first_return_bound(pair, g['points'], result['g_publication'])
    if rx_control:
        result['non_packet_status'] = non_packet_status(pair, raw[offset:], owner)
    if retirement_bins:
        result['t_retire_mhz'] = retirement_frequencies(coverage, ledger)
    return result


def transition(pair, result, root, source, *, return_windows=False, pd_aliases=False, joint_routes=False,
               directional_pds=False):
    """Overlay sealed RF-only fits on the retained blank-to-data window, after the fit."""
    import rx_edge
    from coupler_ft1_cdc import seal
    import coupler_ft1_interval as interval
    from coupler_ft1 import sha

    digest = '240db9cc1e5155b5f3d6e07228d39ce1df0c3900d8c5857749dff535dbd0a841'
    checked = seal(root)
    blob = source.read_bytes()
    require(hashlib.sha256(blob).hexdigest()==digest, 'unsealed CDC1 edge report')
    report = json.loads(blob)
    require(report['trial']==root.name and report['seal']==result['seal'] and
            report['parent_member']==result['member'] and report['t_owner']==list(result['owner']),
            'different CDC1 member')
    raw = checked('observe/23121309.uart.bin').read_bytes()
    require(hashlib.sha256(raw).hexdigest()==result['uart'], 'different T record')
    mapped = rx_edge.replay_window(raw,json.loads(checked('plan.json').read_bytes()))
    block = mapped['rx_edge']
    require(block==pair['rx_edge'] and not block['ambiguous'], 'unbound RX edge')
    first, = (p for p in result['t']['points'] if p['stage']=='first_rx')
    e = first['event']
    slots = rx_edge.reuse(block['rows'],first,result['packets']['rx']['rows'])
    air = BASE/'hi3372-ccm-dual-result-20261216'/'air.json'
    require(sha(air)==report['air_sha256']==interval.AIR_SHA256, 'different primary replay')
    original = json.loads(air.read_bytes())
    require(original['instrument']['sha256']==report['iq_sha256'], 'different dual ADC')
    if joint_routes:
        import coupler_ft1_edges as edges
        fits = edges.joint_timing(report, original, edges.ft.predict(mapped))
    extra = {}
    if return_windows or pd_aliases:
        holds = tx_holds(result['coverage'], result['packets']['tx']['rows'])
    if pd_aliases:
        reference = (BASE/'hi3372-ccm-edges-20261216/reference.json').read_bytes()
        require(hashlib.sha256(reference).hexdigest() ==
                '1cbd66f97020514c82f6bdcee3909d1490afc50ccb7fde7d89cadcabacad5f97',
                'unsealed CDC1 reference')
        ref = json.loads(reference)
        require(ref['audit_sha256'] == digest, 'different CDC1 reference population')
        extra['pd_aliases'] = descriptor_aliases(report['positions'], result['packets'], holds, ref)
    if return_windows:
        extra['return_windows'] = return_coverage(report['positions'], holds, member_intervals(pair))
    if joint_routes:
        extra['joint_routes'] = route_coverage(fits,report['positions'],result['packets'],holds)
    if directional_pds:
        extra['directional_pds'] = directional_coverage(report['positions'],extra['joint_routes']['routes'],
                                                       mapped['event_track'],result['packets'])
    return dict(edge_sha256=digest, slots=slots, **extra,
                local_clock=rx_edge.clock_intervals(block['rows'], mapped['rx_stamps'], report, original, e),
                g_queue=leader_queue(pair,result,e), actual_g_selected_txpd=None,
                sender_mic=None, receiver_mic=None, status_8010_is_mic=None)


def leader_queue(pair, result, event):
    """Keep crossed snapshots and missing acceptance evidence separate from stable reads."""
    import member_queue
    member = pair['member_history']
    history = member['points']
    queue = pair['member_queue']
    # MQ01 captures only a prefix of the larger member history, in physical slot order.
    n = min(member['used'], member_queue.LIMIT)
    require(member['bound'] and queue['version']==1 and queue['generation']==member['generation']
            and len(history)==member['used'] and len(queue['points'])==n, 'different MQ01 prefix')
    points = []
    for i,(h,q) in enumerate(zip(history[:n],queue['points'],strict=True)):
        require(h['point']==q['point']==i and h['accepted']==q['accepted']
                and h['first']['event']==q['event'], 'different G queue slot')
        begin, end = h['first']['event'], h['last']['event']
        if not q['accepted']:
            continue
        points.append(dict(point=h['point'], events=[begin,end], accepted=q['accepted'],
                           sample_issue=q['issue'], first=q['first'], last=q['last'],
                           stable_event=begin if begin==end and not q['issue'] else None))
    valid = [dict(slot=p['slot'], event=p['first']['event'], heads=p['first']['heads'],
                  word=p['first']['head_word'], accepted=p['accepted'], begin=p['begin_us'], end=p['end_us'])
             for p in result['g']['points'] if p['valid'] and abs(p['first']['event']-event)<=1]
    return dict(history_count=len(history), queue_prefix=n, queue_reads=points,
                task_reads=valid, host_prefix=queue['host_prefix'],
                initial_queue_bound=result['leader']['first_queue_bound'], matched_psn=None,
                scope='G task and history observations, not live selected descriptors.')


def _opaque_start(start):
    return start + 8*(52+40)


def a3_ranges(packet):
    """Half-open scan intervals within one authenticated-link FT1 candidate.

    This is an interpretation of length and ADC support, not tag verification.
    The bytes remain opaque and are never returned.
    """
    require(packet['status'] == 'crc24' and packet['crc24']['installed'],
            'not an installed-seed codeword')
    fields = dict(kind=(0,2), empty=(2,1), tx=(3,5), rx=(8,5), flow=(13,1),
                  async_flag=(14,1), reserved=(15,2), length=(17,11))
    header = packet['header28']
    require(0 <= header < 1 << 28 and all(
        (header >> offset) & ((1 << size) - 1) == packet[key]
        for key,(offset,size) in fields.items()), 'A3 fields do not match raw header')
    require(not packet['kind'] and not packet['reserved'] and not packet['empty'],
            'unsupported A3 flags')
    span = packet['span']
    start = _opaque_start(packet['start'])
    last = start + packet['length']*8*8
    require(packet['length'] >= 4 and span['opaque_start'] == start and
            span['crc24_start'] == last and span['end'] == last+8*24,
            'misplaced opaque body or PHY CRC24')
    return dict(opaque_octets=packet['length'], if_mic4=dict(
        protected_octets=packet['length']-4, protected_scans=[start,last-4*8*8],
        tag_scans=[last-4*8*8,last]), phy_crc_scans=[last,span['end']])


def local_candidate(slot, packet, packets):
    """Side-by-side comparison after an RF-only fit. Never chooses an event."""
    require(slot['role'] in ('G','T') and packet['start'] == slot['start']
            and slot['seed'] == packet['seed'], 'crossed RF observation')
    t_sends = slot['role'] == 'T'
    t_side = 'tx' if t_sends else 'rx'
    pd = [r for r in packets[t_side]['rows'] if r['valid'] and r['event'] == slot['event']]
    rows = []
    for r in pd:
        sn = r['tx_sn'] if t_sends else None
        rows.append(dict(ordinal=r['ordinal'],pd=r['offset'], event=r['event'], base=r['base'],
                         child=r['child'], status=hex(r['status']),
                         length=r['length'], length_matches=r['length']==packet['length'],
                         tx_sn=sn, tx_sn_matches=(sn == packet['tx']) if t_sends else None,
                         if_same_event_and_base_unchanged=(r['base']+packet['tx']) % (1 << 39)))
    return dict(start=packet['start'], tx_sn=packet['tx'], rx_sn=packet['rx'],
                event_if_fit_holds=slot['event'], sender_if_fit_holds=slot['role'],
                direction_if_fit_holds=0 if t_sends else 1, t_side=t_side, t_rows=rows,
                g_pd=None, unique_pair=False, actual_count=None)


def _joint_option(p,event,role,mhz):
    options = [o for o in p['options'] if o['with_holes_and_rx1_empty'] and
               (o['comparison']['event_if_fit_holds'],o['comparison']['sender_if_fit_holds'],
                o['mhz_if_model'])==(event,role,mhz)]
    require(len(options)==1 and role in ('T','G'), 'unbound joint choice')
    return options[0]


def route_coverage(fits, positions, packets, holds):
    """Describe each conditional assignment. Never eliminate one using a local PD."""
    from coupler_ft1_gaps import SCANS_US, GATE
    require(set(fits)=={'earliest','latest'} and positions, 'incomplete CDC1 start bounds')
    routes = []
    for phase, modes in fits.items():
        for mode, paths in modes.items():
            for (policy,path), counts in sorted(paths.items()):
                require(len(path)==len(positions) and counts, 'incomplete joint slots')
                row = dict(phase=phase, mode=mode, policy=policy, events=[], roles='', mhz=[],
                           control_extensions=[dict(min_scans=n,paths=v) for n,v in sorted(counts.items())],
                           min_scans=min(counts), min_us=min(counts)/SCANS_US,
                           t_tx=[], missing_t_hold=[], t_rx=[], missing_t_rxpd=[])
                for i, ((_,event,role,mhz),p) in enumerate(zip(path,positions,strict=True)):
                    option = _joint_option(p,event,role,mhz)
                    header, start = p['header28'], p['observations'][0][1]
                    packet = dict(start=start,seed=p['seed'],length=header>>17,
                                  tx=(header>>3)&31,rx=(header>>8)&31)
                    slot = dict(event=event,role=role,seed=p['seed'],start=start)
                    candidate = local_candidate(slot,packet,packets)
                    require(candidate==option['comparison'], 'crossed joint descriptor')
                    row['events'].append(event)
                    row['roles'] += role
                    row['mhz'].append(mhz)
                    if role=='T':
                        live = holds.get(event,[])
                        require(live==option['t_held'], 'different joint hold')
                        row['t_tx'].append(dict(position=i,event=event,tickets=[h['ticket'] for h in live]))
                        if not live:
                            row['missing_t_hold'].append(event)
                    else:
                        records = candidate['t_rows']
                        row['t_rx'].append(dict(position=i,event=event,ordinals=[r['ordinal'] for r in records]))
                        if not records:
                            row['missing_t_rxpd'].append(event)
                routes.append(row)
    return dict(gate_scans=GATE, scans_per_us=SCANS_US, routes=routes,
                actual_lost_scans=None, selected_path=None, unique_pairs=0,
                scope='RX1 empty controls. Minimum assumes two-sided residuals. Holds and RXPD do not identify a transmission.')


def directional_coverage(positions, routes, track, packets):
    """The archived t_descriptor_class is always T RX, even when T is a candidate sender."""
    rx, missing = bind_rx(packets['rx']['rows'],track)
    received = {r['event']:r for r in rx}
    require(not missing and len(received)==len(rx) and track['first']==0 and
            0<len(track['codes'])<=65536, 'incomplete CDC1 local RX classes')
    # Use only the union of *whole* RF paths. An opposite direction status
    # must neither choose a path nor become a result on the sending side.
    require(positions and routes and all(len(r['events'])==len(r['roles'])==len(r['mhz'])==len(positions)
                                        for r in routes), 'incomplete directional paths')
    counts, rows = Counter(), []
    for i,p in enumerate(positions):
        choices = sorted({(r['events'][i],r['roles'][i],r['mhz'][i]) for r in routes})
        senders = ''.join(sorted({role for _,role,_ in choices}))
        counts[senders] += 1
        items = []
        for event,role,mhz in choices:
            require(role in ('T','G') and type(event) is int and 0<=event<len(track['codes']),
                    'unknown candidate owner')
            option = _joint_option(p,event,role,mhz)
            local = option['comparison']
            cls = track['legend'][str(track['codes'][event])]
            require(option['t_descriptor_class']==cls and local['t_side']==('tx' if role=='T' else 'rx')
                    and local['direction_if_fit_holds']==int(role=='G') and not local['unique_pair']
                    and local['actual_count'] is None, 'crossed T descriptor direction')
            pd = received.get(event)
            if role=='G':
                require([r['ordinal'] for r in local['t_rows']]==([pd['ordinal']] if pd else [])
                        and not option['t_held'], 'crossed T receiver evidence')
            context = dict(classification=cls,rxpd=pd)
            items.append(dict(event=event, sender_if_fit_holds=role, mhz_if_model=mhz,
                              direction_if_fit_holds=local['direction_if_fit_holds'],
                              t_tx_if_t=option['t_held'] if role=='T' else None,
                              t_rx_if_g=context if role=='G' else None,
                              t_opposite_rx_if_t=context if role=='T' else None))
        rows.append(dict(position=i, observations=p['observations'], senders_if_fit_holds=senders,
                         choices=items))
    return dict(rows=rows, position_counts=counts, actual_direction=None, unique_pairs=0,
                sender_mic=None, receiver_mic=None, status_8010_is_mic=None,
                scope='T RX in the same group is reverse traffic for a T transmission. No actual TX selection or G PD.')


def packet_row(i, p, fitted):
    """One RF position, including alternative scan starts and simultaneous local holds."""
    require(i==fitted['position'] and p['observations']==fitted['observations'] and
            p['unique_tx_rf_rx'] is False and all(p[k] is None for k in
            ('actual_count','actual_direction','sender_mic','receiver_mic')), 'crossed CDC1 position')
    length, sn = p['header28'] >> 17, (p['header28'] >> 3) & 31
    starts = sorted({v[1] for v in p['observations']})
    spans = []
    for start, extent in zip(starts,p['adc_ranges'],strict=True):
        body = _opaque_start(start)
        end = body + 64*length
        require(length==extent['opaque_octets']==324 and
                extent['if_mic4']==dict(protected_octets=length-4,
                    protected_scans=[body,end-256],tag_scans=[end-256,end]) and
                extent['phy_crc_scans']==[end,end+192], 'crossed tag or CRC boundary')
        spans.append(dict(start=start,body_start=body,tag_start_if_mic4=end-256,crc_start=end))
    choices = []
    for item in fitted['choices']:
        role,event,mhz = item['sender_if_fit_holds'],item['event'],item['mhz_if_model']
        option = _joint_option(p,event,role,mhz)
        comparison = option['comparison']
        require(comparison['actual_count'] is None and comparison['g_pd'] is None and not comparison['unique_pair']
                and comparison['tx_sn']==sn and item['direction_if_fit_holds']==int(role=='G')
                and comparison['direction_if_fit_holds']==item['direction_if_fit_holds'],
                'invalid CDC1 packet witness')
        fit = dict(sender=role,event=event,direction=item['direction_if_fit_holds'],mhz=mhz)
        if role=='T':
            require(item['t_rx_if_g'] is None and item['t_tx_if_t']==option['t_held'],
                    'crossed TX and reverse RX')
            loads = []
            for h in item['t_tx_if_t']:
                require(h['programmed']<=event<=h['retired'], 'expired T load')
                loads.append(dict(ticket=h['ticket'],txpd=h['txpd'],load_event=h['programmed'],
                    retire_event=h['retired'],selector=h['child_at_load'],base=h['base_at_load'],
                    length=h['length_at_load'],sn=h['tx_sn_at_load'],count_if_load_applies=count_if_base_applies(
                        h['base_at_load'],h['tx_sn_at_load'])))
            fit['t_loads']=loads
        else:
            require(role=='G' and item['t_tx_if_t'] is None, 'invalid G sender')
            context=item['t_rx_if_g']
            pd=context['rxpd']
            rec,=comparison['t_rows']
            require(pd and pd['actual_count'] is None and pd['peer_tx_sn'] is None and
                    rec['event']==pd['event']==event and
                    rec['pd']==pd['pd'] and rec['ordinal']==pd['ordinal'] and rec['base']==pd['local_base'] and
                    rec['length']==pd['length']==length, 'crossed T RXPD')
            # The compact PD and raw word come from separate projections.
            # Keep the unmasked status and never assign it to the opposite TX.
            require(context['classification']==option['t_descriptor_class'] and
                    isinstance(rec['status'],str), 'crossed T RX event')
            status=int(rec['status'],16)
            require(rec['status']==hex(status) and
                    pd['signature']==_rx_signature(status,length,_rx_class(context['classification'])),
                    'crossed T RXPD status')
            fit['t_rx']=dict(rxpd=pd['pd'],ordinal=pd['ordinal'],signature=hex(pd['signature']),
                             selector=rec['child'],base=rec['base'],length=rec['length'],status=rec['status'],
                             count_if_base_applies=count_if_base_applies(rec['base'],sn))
        choices.append(fit)
    require(choices and ''.join(c['sender'] for c in choices)==fitted['senders_if_fit_holds'],
            'incomplete conditional roles')
    return dict(position=i,views=p['observations'],rails=p['rails'],opaque_sha256=p['opaque_sha256'],
                length=length,tx_sn=sn,scan_bounds=spans,if_fit_holds=choices)


def packet_paths(rows, joint):
    """Keep only whole-window combinations. Never select one using local status."""
    require(rows and joint['routes'] and joint['actual_lost_scans'] is None and
            joint['selected_path'] is None and joint['unique_pairs']==0, 'invalid conditional routes')
    columns=[]
    for i,row in enumerate(rows):
        choices=row['if_fit_holds']
        by_key={(c['event'],c['sender'],c['mhz']):k for k,c in enumerate(choices)}
        require(i==row['position'] and choices and len(by_key)==len(choices), 'invalid position choices')
        columns.append(by_key)
    paths=defaultdict(list)
    for r in joint['routes']:
        require(len(r['events'])==len(r['roles'])==len(r['mhz'])==len(rows) and
                r['phase'] in ('earliest','latest'), 'incomplete indexed route')
        pick=[]
        tx,rx=[],[]
        for i,key in enumerate(zip(r['events'],r['roles'],r['mhz'],strict=True)):
            require(key in columns[i], 'unbound indexed route')
            pick.append(columns[i][key])
            c=rows[i]['if_fit_holds'][pick[-1]]
            if c['sender']=='T':
                tx.append(dict(position=i,event=c['event'],tickets=[h['ticket'] for h in c['t_loads']]))
            else:
                rx.append(dict(position=i,event=c['event'],ordinals=[c['t_rx']['ordinal']]))
        require(tx==r['t_tx'] and rx==r['t_rx'], 'crossed route descriptor')
        paths[tuple(pick)].append({k:r[k] for k in ('phase','mode','policy','min_scans','control_extensions')})
    for i,options in enumerate(columns):
        require({p[i] for p in paths}==set(options.values()), 'orphan packet choice')
    return dict(selected_path=None,actual_lost_scans=None,gate_scans=joint['gate_scans'],
                scans_per_us=joint['scans_per_us'],
                alternatives=[dict(choice_indices=list(p),fits=fits) for p,fits in paths.items()])


def local_gap_witness(rows, joint):
    """Bound the disputed interval only, never infer a sender or select a PD."""
    from coupler_ft1_gaps import interval_witness, GATE, SCANS_US
    require(joint['alternatives'] and joint['gate_scans']==GATE and joint['scans_per_us']==SCANS_US and
            joint['selected_path'] is None and joint['actual_lost_scans'] is None,
            'changed ADC clock, pair tolerance or scope')
    disputed=[i for i,r in enumerate(rows) if len(r['if_fit_holds'])>1]
    require(disputed and disputed[0]>0, 'need an unambiguous left anchor')
    lo,hi=disputed[0]-1,disputed[-1]
    section=rows[lo:hi+1]
    starts=[[s['start'] for s in p['scan_bounds']] for p in section]
    alternatives=[]
    for a in joint['alternatives']:
        require(a['fits'] and len(a['choice_indices'])==len(rows) and
                all(type(i) is int and 0<=i<len(r['if_fit_holds'])
                    for r,i in zip(rows,a['choice_indices'],strict=True)), 'unbound local gap path')
        choices=[r['if_fit_holds'][i] for r,i in zip(section,a['choice_indices'][lo:hi+1],strict=True)]
        events=[c['event'] for c in choices]
        roles=''.join(c['sender'] for c in choices)
        witness=interval_witness(starts,events,roles)
        require(all(f['min_scans']>=witness['strongest']['required_at_least'] for f in a['fits']),
                'local deficit exceeds a whole-window fit')
        alternatives.append(dict(roles=roles,events=events,**witness))
    return dict(first_position=lo,last_position=hi,starts=starts,gate_scans=GATE,
                scans_per_us=SCANS_US,alternatives=alternatives,actual_lost_scans=None,selected_path=None)


def packet_index(result, source, *, with_routes=False, local_gaps=False):
    """Restricted to the single sealed CDC1 replay. No data bytes or individual tags."""
    t=result['transition']
    blob=source.read_bytes()
    require(hashlib.sha256(blob).hexdigest()==t['edge_sha256'], 'changed edge input')
    edge=json.loads(blob)
    d=t['directional_pds']
    require(d['unique_pairs']==edge['unique_pairs']==edge['independent_mic_checks']==0 and
            edge['status_8010_is_mic'] is None and all(d[k] is None for k in
            ('actual_direction','sender_mic','receiver_mic','status_8010_is_mic')),
            'unknown CDC1 verdict format')
    rows=[packet_row(i,p,r) for i,(p,r) in enumerate(zip(edge['positions'],d['rows'],strict=True))]
    report=dict(trial=result['window'],member=result['member'],t_owner=result['owner'],
                edge_sha256=t['edge_sha256'],iq_sha256=edge['iq_sha256'],uart_sha256=result['uart'],
                selectors=result['selectors'],position_counts=d['position_counts'],rows=rows,
                unique_pairs=d['unique_pairs'],independent_checks=edge['independent_mic_checks'],
                unknown_for_every_position=dict(selected_txpd=None,paired_rxpd=None,direction=None,
                    engine_algorithm=None,payload_count=None,sender_mic=None,receiver_mic=None,
                    status_8010_is_mic=None))
    require(not local_gaps or with_routes, 'need complete routes for local gap witnesses')
    if with_routes:
        report['joint_choices']=packet_paths(rows,t['joint_routes'])
        if local_gaps:
            report['local_gaps']=local_gap_witness(rows,report['joint_choices'])
    return report


def descriptor_aliases(positions, packets, holds, ref):
    """Falsify weak PD keys, never use a PD or digest to select an RF hypothesis."""
    import re
    bins, digests, roles = defaultdict(list), set(), Counter()
    valid = [r for r in ref['rows'] if r['status'] == 'crc24']
    require(all(r['header_ok'] and r['data_crc']['installed'] for r in valid),
            'unconfirmed reference codeword')
    scans = Counter((r['channel'], r['scan']) for r in valid)
    dual = []
    for index, p in enumerate(positions):
        header, views = p['header28'], p['observations']
        require(not p['unique_tx_rf_rx'] and p['actual_direction'] is None and
                p['actual_count'] is None and len(views) in (1, 2) and
                len({v[0] for v in views}) == len(views) and
                re.fullmatch('[0-9a-f]{64}', p['opaque_sha256']), 'invalid CDC1 position')
        # The two receivers can report one identical start, or one scan apart.
        # Extents describe distinct starts. Clipping describes individual views.
        require(0 <= header < 1 << 28 and header >> 17 == 324, 'wrong CDC1 length')
        starts = sorted({v[1] for v in views})
        for start, span in zip(starts, p['adc_ranges'], strict=True):
            require(span['opaque_octets'] == header >> 17 and
                    span['if_mic4']['protected_scans'][0] == _opaque_start(start), 'crossed A3 span')
        for (channel, start, mhz), rail in zip(views, p['rails'], strict=True):
            require(channel in (1, 2) and scans.pop((channel, start), 0) == 1 and rail >= 0 and
                    mhz == p['bin_mhz'], 'crossed ADC view')
        if len(views) == 2:
            dual.append(dict(scans=views, protected_region_equal=True, last_four_equal=True))
        digests.add(p['opaque_sha256'])
        fits = [o for o in p['options'] if o['with_holes_and_rx1_empty']]
        roles_here = [o['comparison']['sender_if_fit_holds'] for o in fits]
        require(fits and set(roles_here) <= {'G','T'} and len(set(roles_here)) == len(fits)
                and all(o['with_holes'] for o in fits), 'invalid direction hypotheses')
        if len(fits) != 1:
            roles['unresolved'] += 1
            continue
        option, = fits
        local = option['comparison']
        role, event = local['sender_if_fit_holds'], local['event_if_fit_holds']
        roles[role] += 1
        packet = dict(start=views[0][1], seed=p['seed'], length=header >> 17,
                      tx=(header >> 3) & 31, rx=(header >> 8) & 31)
        slot = dict(event=event, role=role, seed=p['seed'], start=views[0][1])
        require(local_candidate(slot, packet, packets) == local, 'crossed local PD population')
        # Use only singleton local witnesses. Even an exact match at load
        # and retirement leaves the actual selection at airtime unknown.
        head = ticket = None
        if role == 'T':
            require(holds.get(event, []) == option['t_held'], 'crossed T hold')
            if len(option['t_held']) != 1:
                continue
            load, = option['t_held']
            if load['programmed'] != event or load['retired'] != event:
                continue
            head, ticket = load['head_at_load'], load['ticket']
        rows = [r for r in packets[local['t_side']]['rows'] if r['valid'] and r['event'] == event]
        if len(rows) != 1 or rows[0]['length'] != packet['length']:
            continue
        pd, = rows
        if role == 'T':
            require((load['txpd'],load['address_at_load']) == (pd['offset'],pd['control']),
                    'crossed T load')
        key = (role, p['bin_mhz'], header, pd['offset'], pd['status'], pd['control'],
               pd['length_word'], pd['bit6'], pd['child'], head)
        bins[key].append(dict(index=index, event_if_fit_holds=event, ordinal=pd['ordinal'],
                              ticket=ticket, views=views, rail_words=p['rails'],
                              data_only_roles=[o['comparison']['sender_if_fit_holds']
                                               for o in p['options'] if o['with_holes']]))
    require(not scans and dual == ref['dual'], 'incomplete or unequal reference views')
    names = 'sender_if_fit_holds mhz header28 pd status control length_word bit6 algorithm head_at_load'
    cases = []
    for key, rows in sorted(bins.items()):
        distinct = len({positions[r['index']]['opaque_sha256'] for r in rows})
        if distinct > 1:
            cases.append(dict(fields=dict(zip(names.split(), key, strict=True)), rows=rows,
                              distinct_extents=distinct))
    return dict(views=len(valid), positions=len(positions), distinct_extents=len(digests),
                conditional_directions=roles, collisions=cases, unique_pairs=0,
                sender_mic=None, receiver_mic=None, status_8010_is_mic=None,
                scope='CDC1 data with holes and RX1 empty controls. Conditional counterexamples only.')


def compare_air(rf, result):
    """Only after deriving assignments without descriptor or content priors."""
    require(rf['trial'] == result['window'] and rf['seal'] == result['seal']
            and rf['plan_sha256'] == result['plan']
            and rf['instrument']['raw_uart_sha256'] == result['uart'], 'unrelated RF record')
    codes = [p for p in rf['packets'] if p['status']=='crc24' and p['crc24']['installed']
             and p['length'] and not p['reserved'] and not p['empty']]
    matrix = rf['packet_matrix']['packets']
    slots = rf['conditional_slots']
    require(len(matrix)==len(codes) and len(slots) in (0,len(codes)), 'unbound ADC population')
    rows = []
    for i, (w,p) in enumerate(zip(matrix,codes)):
        require((w['scan'],w['end'],w['bin_mhz']) ==
                (p['start'],p['span']['end'],p['centre_mhz']) and p['crc24']==w['crc24']
                and all(p[k]==v for k,v in w['a3'].items()), 'ambiguous capture row')
        conditional = None
        if slots:
            s = slots[i]
            require((s['event'],s['role']) ==
                    (w['conditional']['event'],w['conditional']['model_role']), 'unrelated slot')
            conditional = local_candidate(s,p,result['packets'])
        rows.append(dict(scan=w['scan'],bin_mhz=w['bin_mhz'],held_out=w['held_out_match'],
                         ordered_candidates=len(w['ordered_folded']),conditional=conditional,
                         **a3_ranges(p)))
    return dict(frozen_codewords=len(codes), rows=rows, matched_tx_rf_rx=0, sender_mic=None,
                receiver_mic=None, status_8010_is_mic=None,
                scope='FT1 data boundaries under MIC4 only. No independent tag or peer descriptor.')


def compare_endpoints(rf, intervals, result):
    """Annotate an existing ADC-only assignment. PD metadata cannot change the fit."""
    require(intervals['trial'] == result['window'] and intervals['seal'] == result['seal']
            and intervals['plan_sha256'] == result['plan']
            and intervals['iq_sha256'] == rf['instrument']['sha256']
            and intervals['sync'] == rf['identity']['sync'], 'foreign interval result')
    original = [i for i,p in enumerate(rf['packets']) if p['status']=='crc24' and p['crc24']['installed']
                and p['length'] and not p['reserved'] and not p['empty']]
    groups = intervals['groups']
    require(original == [n for group in groups for n in group['source_packets']],
            'incomplete interval comparison')
    out = dict(agreed=intervals['agreement'], rows=[], unique_joins=0,
               direction_verified=False, counts_verified=False, sender_mic=None, receiver_mic=None,
               status_8010_is_mic=None, scope='Conditional local comparisons. No actual G PD or engine record.')
    if not intervals['agreement']:
        return out
    for group in groups:
        require(group['observation_only'] and not group['hardware_join']
                and group['actual_sender'] is None, 'unqualified RF identity')
        a,b = group['earliest'],group['latest']
        require(all(a[k] == b[k] for k in ('role','event','mhz','seed')), 'slot changed across interval')
        candidates = []
        for point, index in ((a,group['source_packets'][0]), (b,group['source_packets'][-1])):
            packet = rf['packets'][index]
            require(packet['centre_mhz'] == point['mhz'] and packet['start'] == point['scan']
                    and group['full_word_checks'] > 0, 'RF endpoint mismatch')
            candidates.append(local_candidate(dict(point,start=point['scan']),packet,result['packets']))
        require({k:v for k,v in candidates[0].items() if k!='start'} ==
                {k:v for k,v in candidates[1].items() if k!='start'}, 'different local matches')
        same_event = [dict(slot=p['slot'], head_word=p['first']['head_word'],
                           heads=p['first']['heads'], base=p['first']['tx_base' if a['role']=='G' else 'rx_base'],
                           parent=p['first']['parent'], child=p['first']['child'])
                      for p in result['g']['points'] if p['valid'] and p['first']['event']==a['event']]
        tx = []
        if a['role']=='T':
            tx = [p for p in result['coverage']['programmed'] if p['event']==a['event']]
        out['rows'].append(dict(source_packets=group['source_packets'], scans=[a['scan'],b['scan']],
                                spans=[a3_ranges(rf['packets'][i]) for i in group['source_packets']],
                                held_out=all(p['held_out_match'] is True for p in (a,b)),
                                ordered_candidates=len(group['ordered_folded']), model_mhz=a['mhz'],
                                g_task_same_event=same_event,
                                t_programmed=tx, conditional=candidates[0]))
    return out


def tx_holds(coverage, tx):
    """Closed T-local brackets. Even a single intersecting load need not have gone on air."""
    require(coverage['complete'] and tx and len(coverage['programmed']) == len(tx),
            'no complete retirement span')
    holds = defaultdict(list)
    for item, pd in zip(coverage['programmed'], tx, strict=True):
        start, end = item['event'], item['retire_event']
        require(0 <= start <= end < 117 and pd['valid'] and
                (pd['event'], pd['ordinal'], pd['offset'], pd['base'], pd['tx_sn']) ==
                (start, item['ordinal'], item['pd'], item['local_base'], item['tx_sn']),
                'unbound CDC1 load or retirement')
        for event in range(start, end+1):
            holds[event].append(dict(ticket=item['ticket'], programmed=start, retired=end,
                txpd=item['pd'], head_at_load=item['head'], address_at_load=pd['control'],
                base_at_load=pd['base'], child_at_load=pd['child'], tx_sn_at_load=pd['tx_sn'],
                length_at_load=pd['length']))
    return holds


def packet_windows(result, radio, gaps):
    """Join opaque observation ranges to both local directions, after RF-only inference."""
    require(result['intervals']['agreed'] and result['window'] == gaps['trial'] and
            result['seal'] == gaps['seal'] and gaps['iq_sha256'] == radio['instrument']['sha256']
            and gaps['both_phases_direct_and_folded_agree'], 'different radio population')
    streams = result['packets']
    held = tx_holds(result['coverage'], streams['tx']['rows'])
    model = gaps['model']
    out = []
    for row, options, constrained in zip(result['intervals']['rows'], model['supported'],
                                          model['rx1']['supported'], strict=True):
        event = row['conditional']['event_if_fit_holds']
        bins = {(e, mhz) for e, role, mhz in options}
        # Keep even hypotheses with no apparent local descriptor. No pruning
        # based on head selection, retirement, absence of receipt or content.
        require(bins == {(event,row['model_mhz'])} and all(s[1] in ('G','T') for s in options)
                and constrained and all(s in options for s in constrained), 'unstable event or frequency')
        air = [radio['packets'][j] for j in row['source_packets']]
        require([a3_ranges(p) for p in air] == row['spans'] and
                [air[0]['start'],air[-1]['start']] == row['scans'] and
                len({(p['opaque_sha256'],p['header28']) for p in air}) == 1,
                'different opaque field, phase or A3')
        # Opposite traffic can occupy the same event. Do not borrow a TX
        # sequence field or a count hypothesis from that direction for RX.
        rx = [dict(rxpd=p['offset'], base=p['base'], raw_length=p['length'],
                   child=p['child'], status=hex(p['status']), signature=hex(p['signature']))
              for p in streams['rx']['rows'] if p['valid'] and p['event']==event]
        out.append(dict(event_if_fit_holds=event, mhz=row['model_mhz'],
            senders_data_only=[s[1] for s in options], senders_with_rx1_empty=[s[1] for s in constrained],
            scans=row['scans'], source_packets=row['source_packets'], ranges=row['spans'],
            opaque_sha256=air[0]['opaque_sha256'], air_tx_sn=air[0]['tx'], air_rx_sn=air[0]['rx'],
            t_local_tx_brackets=held.get(event, []), t_rxpd_at_label=rx,
            g_task_same_event=row['g_task_same_event'], actual_g_pd=None, actual_direction=None,
            actual_payload_count=None, unique_pair=False, sender_mic=None, receiver_mic=None))
    return dict(trial=gaps['trial'], seal=gaps['seal'], iq_sha256=gaps['iq_sha256'],
                air_sha256=gaps['air_sha256'], member=result['member'], t_owner=result['owner'],
                selectors=result['selectors'], direction_if_sender={'G':1, 'T':0}, rows=out,
                scope='Each role is conditional. Brackets include both boundary events. No engine identity.')


def retirement_frequencies(coverage, ledger):
    """Translate the T retirement index, after establishing the local load identity."""
    require(coverage['complete'] and ledger['complete'], 'missing T retirement population')
    bins = {}
    for load, row in zip(coverage['programmed'], ledger['rows'], strict=True):
        ticket = row['ticket']
        index = row['r8'] & 127
        require(ticket not in bins and all(load[k] == row[k] for k in ('ticket','event','retire_event','pd')),
                'different T retirement owner')
        require(index < len(RF) and row['retire_index_match'] is True, 'unverified T retirement index')
        bins[ticket] = 2402 + RF[index]
    return bins


def bin_conflicts(windows, radio, frequencies):
    """Test the frequency shortcut without using it to select direction or packet ID."""
    air = radio['packets']
    indices = [i for i, p in enumerate(air) if p['status']=='crc24']
    require(indices and indices == [i for row in windows['rows'] for i in row['source_packets']],
            'incomplete or reordered CRC24 population')
    views = Counter(air[i]['centre_mhz'] for i in indices)
    retired = Counter(frequencies.values())
    rows = []
    for position in windows['rows']:
        channel = position['mhz']
        event = position['event_if_fit_holds']
        observed = [air[i] for i in position['source_packets']]
        require(observed and all(p['centre_mhz']==channel and p['opaque_sha256']==position['opaque_sha256']
                                 for p in observed), 'changed radio position')
        # A load can be held through a channel change. Keep those brackets
        # intact even if the retirement field describes a subsequent event.
        ending = [p for p in position['t_local_tx_brackets'] if p['retired']==event]
        require(all(frequencies.get(p['ticket'])==channel for p in ending), 'retirement and model differ')
        owners = set(position['senders_data_only'])
        constrained = set(position['senders_with_rx1_empty'])
        require(constrained and constrained <= owners <= {'G','T'}, 'invalid RF direction sets')
        single = views[channel] == retired[channel] == len(ending) == 1
        rows.append(dict(conditional_event=event, mhz=channel, crc_views=views[channel],
                         t_retirements=retired[channel], tickets_ending_here=[p['ticket'] for p in ending],
                         singleton=single, opposite_in_both_models=single and owners=={'G'}))
    return dict(rows=rows, counterexamples=sum(p['opposite_in_both_models'] for p in rows),
                distinct_headers=len({air[i]['header28'] for i in indices}),
                unique_packet_by_frequency=False, sender_mic=None, receiver_mic=None,
                scope='Frequency is a consistency check only. Event and direction remain conditional.')


def status_sites(image):
    """Check the actual linked CDC1 call sites, not the older RX_LEAD addresses."""
    from audit_iob_install import allocated_bytes, compressed_jump, jump_target, sha
    from observe_309 import CCM_DUAL_ELF

    def code(pc, size):
        return allocated_bytes(image, pc, size)

    def call(pc):
        return jump_target(pc, int.from_bytes(code(pc, 4), 'little'), link=1)

    require(sha(image) == CCM_DUAL_ELF, 'unreviewed CDC1 application')
    native = code(0x34a876, 0x142)
    record = code(0x34a6aa, 0xbc)
    require(call(0x34a9d4) == 0x2804fa and call(0x28051a) == 0x34a876
            and sha(native) == '0aaf4f0aba7208bcfb170a97063fd1929084ed1f88218e70302a89a8dfb240b4'
            and sha(record) == '18672088490c5d3a61c158ae76742ab7ab628da53198b55275133e3494ec1b0f',
            'CDC1 wrapper or native consumer changed')
    mask = int.from_bytes(code(0x34a8cc, 2), 'little') & ~0x40
    require(code(0x34a892, 4) == bytes.fromhex('858b99cb')
            and mask == media.RXPD_MASK and code(0x34a8d2, 6) == bytes.fromhex('93f7f7fbe1e7')
            and call(0x34a98a) == 0x27fbc0
            and compressed_jump(0x34a9a2, code(0x34a9a2, 2), link=True) == 0x34a6aa
            and code(0x34a9a8, 14) == bytes.fromhex('7bde2e9a83d70b0b85072398fb0a'),
            'unbound record, free or other error counter')
    return dict(elf_sha256=CCM_DUAL_ELF, native_sha256=sha(native), record_sha256=sha(record),
                wrapper=0x2804fa, native=0x34a876, record=0x34a6aa, bit0_counter_offset=174,
                shared_mask=mask, shared_counter_offset=176, dedicated_bit4_reason=None)


def _check_rx_paths(code):
    """Check the CDC1 error arms. Do not infer IOB causes from a different bearer."""
    # Bound checks to reviewed instructions in the pinned, deployed application.
    # The SDK disassembler understands the vendor 48-bit immediate and jal16.
    def at(pc, expected):
        require(code.get(pc) == expected, f'changed CDC1 receive instruction at {pc:#x}')

    # All three use the same 72-byte stride and status halfword. ACB stores
    # a flag, which still needs the later counter check for termination.
    for pc in (0x343bdc, 0x34a884):
        at(pc, 'muliadd s2,zero,a1,72')
    at(0x343c22, 'lui a5,0x4')
    at(0x343c24, 'addi a4,a5,-1153')
    at(0x343c28, 'and a4,a4,a3')
    at(0x343c2a, 'andi a4,a4,-65')
    at(0x343c2e, 'bnez a4,343cec')
    at(0x343cec, 'lhu a5,2(s0)')
    at(0x343cf2, 'srli a5,a5,0x4')
    at(0x343cf4, 'andi a1,a5,1')
    at(0x343cfa, 'j 343b76')
    at(0x343b80, 'jal16 139034')
    at(0x343b84, 'beqz a0,343b8e')
    at(0x343b86, 'bnei s1,1,343b8e')
    at(0x343b8a, 'sb s1,261(s0)')
    at(0x343f94, 'lbu a5,261(s0)')
    at(0x343fa8, 'bne a5,a4,343fb2')
    at(0x343fae, 'jal ra,3419fa')
    at(0x341a06, 'li a5,27')
    at(0x341a08, 'sb a5,0(a0)')
    # IMB tests the MIC enable and bit 4 directly before passing 27.
    at(0x347baa, 'muliadd s3,zero,a1,72')
    at(0x347bda, 'l.li a5,0x3b7f')
    at(0x347be6, 'and a5,a5,a4')
    at(0x347be8, 'andi a5,a5,-65')
    at(0x347bec, 'bnez a5,347c22')
    at(0x347c24, 'jal16 139034')
    at(0x347c28, 'beqz a0,347c3c')
    at(0x347c2a, 'lhu a5,2(s1)')
    at(0x347c2c, 'andi a5,a5,16')
    at(0x347c2e, 'beqz a5,347c3c')
    at(0x347c34, 'li a2,27')
    at(0x347c38, 'jal ra,3467de')
    at(0x3467e6, 'mv s0,a2')
    at(0x3467ee, 'sb s0,0(a0)')
    # IOB rejects on one mask, then rereads status and records another.
    # The named termination helper is called under a separate env guard.
    at(0x34a88c, 'lhu a5,2(s0)')
    at(0x34a8ca, 'l.li a5,0x3b7f')
    at(0x34a8d0, 'and a5,a5,a4')
    at(0x34a8d2, 'andi a5,a5,-65')
    at(0x34a8d6, 'bnez a5,34a99e')
    at(0x34a9a2, 'jal ra,34a6aa')
    at(0x34a6c4, 'lhu a4,0(a1)')
    at(0x34a6cc, 'l.li a2,0x3b7f')
    at(0x34a6da, 'and a4,a4,a2')
    at(0x34a6dc, 'sh a4,186(a3)')
    at(0x34a9a8, 'jal16 137b4a')
    at(0x34a9b2, 'sh a5,176(s7)')
    at(0x34a9b6, 'popret {ra,s0-s11},64')
    at(0x34a060, 'lbu a5,265(a0)')
    at(0x34a064, 'beqz a5,34a074')
    at(0x34a06e, 'jal ra,349da0')
    at(0x349dac, 'li a5,61')
    at(0x349db0, 'sb a5,0(a0)')


def rx_word_review(rx, sites):
    """Project observed words, never substitute a projection for a second physical read."""
    require(rx['complete'] is True and sites['shared_mask'] == 0x3b3f and
            rx['count'] == rx['valid'] == rx['rejected'] == len(rx['rows']) and
            not rx['overflow'] and not rx['repeated_events'] and not rx['regressions'],
            'complete CDC1 RX owner and pinned error predicate required')
    shared_errors(rx, sites)
    groups = defaultdict(list)
    for index, r in enumerate(rx['rows'], 1):
        word = r['status']
        require(len(r['words']) == 11 and all(type(w) is int and 0 <= w <= 65535 for w in r['words'])
                and r['valid'] is True and r['rx_rejected'] is True and r['length'] == 324
                and ccm._packet(r['words'], False, index) == r,
                'unbound or changed CDC1 RX row')
        groups[word].append(r['event'])
    require(groups, 'no rejected CDC1 data')
    return [dict(raw_status=word, observed_signature=word & (media.RXPD_DONE | sites['shared_mask']),
                 reject_bits=word & sites['shared_mask'], record_if_unchanged=word & 0x3b7f,
                 count=len(events), events=events) for word, events in sorted(groups.items())]


def rx_path_review(result):
    import subprocess
    from observe_309 import CCM_DUAL_BUILD, CCM_DUAL_ELF
    from prepare_overlay import TOOL
    from stack_audit import instructions
    elf = BASE/CCM_DUAL_BUILD/'ws63-audio.elf'
    sites = result['rx_control']['sites']
    require(hashlib.sha256(elf.read_bytes()).hexdigest() == sites['elf_sha256'] == CCM_DUAL_ELF,
            'different CDC1 receive binary')
    asm = subprocess.check_output([TOOL/'riscv32-linux-musl-objdump', '-d', '--start-address=0x3419fa',
                                   '--stop-address=0x34a9b8', elf], text=True)
    _check_rx_paths({pc: (op+' '+arg.split(' <')[0]).strip() for pc,op,arg in instructions(asm)})
    return dict(version=1, elf_sha256=CCM_DUAL_ELF, record_mask=0x3b7f, reject_mask=sites['shared_mask'],
                words=rx_word_review(result['packets']['rx'], sites),
                conditional_reason_acb=27, conditional_reason_imb=27,
                iob_separate_env_offset=265, iob_separate_message_byte=61,
                iob_bit4_to_env_proven=False, firmware_reread_observed=False, mic_verdict=None)


def tx_guard_events(coverage):
    """Local group overlap only. A load in this group is not a receive verdict."""
    tx, rx = coverage['programmed'], coverage['rx_events']
    require(coverage['complete'] and not coverage['unobserved_rx'] and tx and rx, 'incomplete guard tracks')
    for track in (tx, rx):
        events = [r['event'] for r in track]
        require(all(type(e) is int and 0 <= e < 65536 for e in events)
                and events == sorted(set(events)), 'repeated or wrapping CDC1 groups')
    require(len({p['ticket'] for p in tx}) == len(tx), 'reused TX ticket')
    loads = {p['event']: p['ticket'] for p in tx}
    windows = []
    for r in rx:
        n = r['event']
        require(r['length'] == 324 and r['signature'] in (0x8010, 0x8008),
                'outside CDC1 nonempty RX comparison')
        windows.append(dict(group=n, rxpd=r['pd'], signature=r['signature'],
                            same_group_ticket=loads.get(n), next_group_ticket=loads.get(n+1)))
    return windows


def _check_tx_guard(guard, program):
    """Only the pinned 309 build. Check entry and loop cuts in the linked producer."""
    from wake_budget_evidence import _reachable

    def check(body, sites):
        code = {pc: (op+' '+arg.split(' <')[0]).strip() for pc,op,arg in body}
        for pc, expected in sites.items():
            require(code.get(pc) == expected, f'changed CDC1 guard instruction at {pc:#x}')

    check(guard, {0x28eb52:'bnez a0,28eb58', 0x28eb54:'li a0,0',
                  0x28eb56:'popret {ra,s0-s1},16', 0x28eb58:'lbu a5,264(a0)',
                  0x28eb5c:'bnez a5,28eb54', 0x28eb5e:'lbu a5,265(a0)',
                  0x28eb62:'bnez a5,28eb54', 0x28eb64:'mv a0,a1',
                  0x28eb6a:'jal16 139012', 0x28eb6e:'bnei a0,1,28eb54',
                  0x28eb76:'jal ra,2835e6', 0x28eb7a:'seqz a0,a0', 0x28eb7e:'j 28eb56'})
    check(program, {0x28fada:'mv s9,a0', 0x28fadc:'l.li s1,0xa31a78',
                    0x28faec:'lw s0,4(s1)', 0x28faee:'beq s0,s9,28fb00',
                    0x28fc12:'lw a2,16(s1)', 0x28fc14:'lhu a1,12(s1)', 0x28fc16:'lw a0,4(s1)',
                    0x28fc18:'jal ra,28eb50', 0x28fc1c:'bnez a0,28fc46',
                    0x28fe4c:'mv a0,s9', 0x28fe7c:'jal ra,34a2b8',
                    0x28ffc4:'li a3,1', 0x28ffc6:'mv a2,s9', 0x28ffca:'jal ra,2916fc'})
    # Reviewed local jal helpers are straight-line thunks ending in ret or
    # an external tail call. Model normal calls as returning to the next PC.
    require(len(program) == 432 and not _reachable(program, 0x28fc1e, 0x28fe7c, set()),
            'unexpected rejection or instruction span')
    for start, end, cuts in (
            (0x28fad8, 0x28fe7c, (0x28faee, 0x28fc18, 0x28fc1c, 0x28fc46)),
            (0x28fe80, 0x28fe7c, (0x28fc18, 0x28fc1c, 0x28fc46)),
            (0x28fad8, 0x28ffca, (0x28fe7c,)), (0x28ffce, 0x28ffca, (0x28fe7c,))):
        require(_reachable(program, start, end, set()) and
                all(not _reachable(program, start, end, {cut}) for cut in cuts),
                'missing mandatory CDC1 TX path')


def tx_guard_review(result):
    """Verify the pre-load software gates independently of RX error attribution."""
    import subprocess
    from audit_iob_install import allocated_bytes, sha
    from iob_control_evidence import CAPTURE, verify_code
    from observe_309 import CCM_DUAL_BUILD, CCM_DUAL_ELF, CCM_DUAL_READBACK
    from prepare_overlay import TOOL
    from wake_budget_evidence import _body

    elf = BASE/CCM_DUAL_BUILD/'ws63-audio.elf'
    image = elf.read_bytes()
    app = (BASE/CCM_DUAL_TRIAL/'readback309/application.bin').read_bytes()
    require(result['window'] == CCM_DUAL_TRIAL and result['rx_paths']['iob_separate_env_offset'] == 265
            and sha(image) == result['rx_paths']['elf_sha256'] == CCM_DUAL_ELF
            and sha(app) == CCM_DUAL_READBACK, 'unbound CDC1 deployment')
    for pc, size in ((0x28eb50, 48), (0x28fad8, 0x518), (0x2916fc, 0x290), (0x34a054, 48),
                     (0x291092, 0x198), (0x2835e6, 0x7a)):
        block = allocated_bytes(image, pc, size)
        require(app.count(block) == 1 and app.startswith(block, pc-0x230000), 'changed guard readback')
    asm = subprocess.check_output([TOOL/'riscv32-linux-musl-objdump', '-d', '--start-address=0x28eb50',
                                   '--stop-address=0x28fff0', elf], text=True)
    _check_tx_guard(_body(asm, 'security_ok'), _body(asm, 'evt_task_gle_iob_prog_hci_data'))
    # selector_packet reads SED+4, compares mask 0xf00, and ORs 4 into
    # observation word 10 on mismatch. This is not RXPD status bit 4.
    require(allocated_bytes(image, 0x2911ce, 22).hex() ==
            '52219f07000f00007d8e6306f60052281366460052a8', 'changed PD control observation')
    rom = (BASE/'rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin').read_bytes()
    t = ccm.ws63_mic_controls(rom, ccm.current_table(image, app))
    g = verify_code((BASE/CAPTURE/'session.log').read_text())
    for direction in ('tx', 'rx'):
        for alg, entry in t[direction]['getters'].items():
            require(entry['bit'] == g['dispatch'][alg.lower()][direction+'_bit'],
                    'independent enable mappings disagree')
    brackets = {}
    for side in ('g', 't'):
        valid = [point for point in result[side]['points'] if point['valid']]
        require(valid and all(point[end][kind+'_enable'] == 0xf00 for point in valid
                              for end in ('first', 'last') for kind in ('parent', 'child')),
                'protection not observed in every valid bracket')
        brackets[side] = [point['slot'] for point in valid]
    windows = tx_guard_events(result['coverage'])
    protected = {}
    for side, track in (('tx', 'programmed'), ('rx', 'rx_events')):
        rows = result['packets'][side]['rows']
        require(len(rows) == len(result['coverage'][track]) and
                all(p['valid'] and p['words'][10] == 0 and p['child'] == result['selectors']['algorithm']
                    for p in rows), 'incomplete PD protection coverage')
        protected[side] = len(rows)
    return dict(readback=CCM_DUAL_READBACK, guarded_loads=len(result['coverage']['programmed']),
                g_code=g['bmic_sha256'], g_controls=g['dispatch'], t_code=ccm.T_ROM, t_controls=t,
                protected_brackets=brackets, protected_t_pd=protected,
                windows=windows, rx_flag_at_rejection=None, rx_before_tx=None,
                sender_mic=None, receiver_mic=None, status_8010_is_mic=None,
                scope='Local T load gates only. Group overlap does not establish execution order or packet identity.')


def status_libraries(root):
    """Compare two named, unrelocated sections only. Use the workspace toolchain."""
    import re
    import subprocess
    from tempfile import TemporaryDirectory
    from audit_radio_reference import section_bytes
    from prepare_overlay import LIB, PIN, TOOL
    from provenance import archive_members
    root = root.resolve(strict=True)
    folder = root / 'protocol/bt/controller/bgtp'
    functions = {}
    libraries = []
    with TemporaryDirectory() as tmp:
        obj = Path(tmp)/'evt_task_gle_iob.c.obj'
        for lib in sorted(folder.glob('*/libbgtp.a')):
            digest = hashlib.sha256(lib.read_bytes()).hexdigest()
            if lib == LIB:
                require(digest == PIN, 'different primary libbgtp')
            members = archive_members(lib)
            member, = [h for name, _, h in members if name == obj.name]
            if member not in functions:
                data = subprocess.check_output([TOOL/'riscv32-linux-musl-ar', 'p', lib, obj.name])
                require(hashlib.sha256(data).hexdigest() == member, 'wrong IOB member')
                obj.write_bytes(data)
                sections = {}
                for name in ('process_rx_desc_isr', 'rx_error_record'):
                    section = '.text.evt_task_gle_iob_' + name
                    text = subprocess.check_output([TOOL/'riscv32-linux-musl-objdump', '-s', '-j',
                                                    section, obj], text=True)
                    sections[name] = hashlib.sha256(section_bytes(text, section)).hexdigest()
                functions[member] = sections
            libraries.append(dict(target=lib.parent.name, sha256=digest, iob_object=member))
    require(libraries, 'no GLE controller libraries at SDK root')
    xml_dir = root/'interim_binary/ws63/acore/build_hso_cfg/hso_database/xml/base/closed_comp'
    catalogs = {}
    for name in ('iob', 'acb_isr'):
        path = xml_dir / f'evt_task_gle_{name}.c.xml'
        if not path.is_file():
            catalogs[name] = None
            continue
        raw = path.read_bytes()
        matches = re.findall(rb'(?:RX DATA MIC ERROR|othererr=)[^@\n]*@evt_task_gle_[a-z_]+\.c\((\d+)\)', raw)
        catalogs[name] = dict(sha256=hashlib.sha256(raw).hexdigest(), lines=list(map(int, matches)),
                              names_rx_data_mic_error=b'RX DATA MIC ERROR' in raw,
                              names_othererr=b'othererr=' in raw)
    return dict(root=str(root), libraries=libraries, objects=functions, messages=catalogs)


def shared_errors(rx, sites):
    """Status low bit has a distinct path. It cannot be folded into othererr."""
    grouped = {}
    for r in rx['rows']:
        if r['valid'] and r['rx_rejected']:
            word = r['status']
            require(word & media.RXPD_DONE and not word & 1 and word & sites['shared_mask']
                    and r['signature'] == word & (media.RXPD_DONE | sites['shared_mask'])
                    and r['length'] > 0, 'not shared nonempty rejection')
            grouped.setdefault(hex(r['signature']), []).append(r['event'])
    return grouped


def status_review(result, references):
    """Recheck negative controls separately from current native RXPD evidence."""
    from iob_control_evidence import rejection_review
    from observe_309 import CCM_DUAL_BUILD
    from prepare_overlay import LIB, ROOT
    sites = status_sites((BASE/CCM_DUAL_BUILD/'ws63-audio.elf').read_bytes())
    samples = [status_libraries(p) for p in (ROOT/'src', *references)]
    require(len({v['root'] for v in samples}) == len(samples), 'repeated SDK root')
    first = samples[0]
    primary, = [v for v in first['libraries'] if v['target'] == LIB.parent.name]
    known = first['objects'][primary['iob_object']]
    prior = rejection_review()
    saved = (BASE/'hi3372-rx-reject-20261213/role-audit.json').read_bytes()
    original = hashlib.sha256(saved).hexdigest()
    require(original == '1f5603ef97e9bc6b774ea99a9732400c4566c89e65283d2e0c1125d24d06acd1'
            and prior == json.loads(saved), 'prior controls changed')
    rx = result['packets']['rx']
    grouped = shared_errors(rx, sites)
    require(result['coverage']['rx_signatures'] == {k:len(v) for k,v in grouped.items()},
            'shared error counts do not reconcile')
    return dict(sites=sites, catalog_comparison=samples,
                same_selected_sections=all(s == known for sdk in samples for s in sdk['objects'].values()),
                previous_sha256=original, control_indexes=prior['control_indexes'], controls=prior['totals'],
                current=dict(window=result['window'], seal=result['seal'], uart=result['uart'],
                             rx_complete=rx['complete'], shared_reject_nonempty=grouped),
                status_8010_is_mic=None, independently_verified=0, unique_hardware_pairs=0,
                scope='Section bytes before relocation and separate historical role totals only. '
                      'Different PHY and link settings. No inferred IOB error name or tag result.')


def member_intervals(pair):
    """Adjacent G clock brackets only. Keep invalid reads as barriers, including split event labels."""
    history, counters, install = (pair[k] for k in ('member_history', 'member_counters', 'group_install'))
    require(history['bound'] and history['generation']==pair['binding']['g_generation']
            and history['used']==len(history['points']) and not history['capacity_reached']
            and counters['complete'] and install['complete'],
            'unbound G records')
    for stream in (history['points'], install['points']):
        require(all(a['end_us'] < b['begin_us'] for a,b in zip(stream,stream[1:])),
                'reordered G sample times')
    points = []
    for i, p in enumerate(history['points']):
        require(p['point']==i, 'reordered G history')
        points.append((p['begin_us'], p['end_us'], f'history{i}', p['accepted'],
                       p['first']['event'], p['first'] if p['statistics_valid'] else None))
        require(not p['statistics_valid'] or p['first']==p['last'], 'unequal G history reads')
    for i, (p, c) in enumerate(zip(install['points'], counters['points'], strict=True)):
        require(p['point']==i==c['point'] and p['valid'] and c['bound'] and c['statistics_valid']
                and c['first']==c['last'] and p['event']==c['event'] and c['schedule_match'],
                'crossed G companion')
        points.append((p['begin_us'], p['end_us'], f'install{i}', p['accepted'], p['event'], c['first']))

    points.sort(key=lambda row: row[0])
    barriers = {}
    for _, _, name, _, event, s in points:
        if s is None:
            barriers[name] = dict(issue='invalid G history double read')
            continue
        require(s['scheduled']==(pair['binding']['instant']+event*80) % (1 << 30)
                and s['code9']==event and s['starts']-event in (0,1)
                and not any(s[k] for k in ('code67','removed','code8','insert_failed')),
                'unbound G event counters')
        classified = s['clean']+s['other']+s['bit0']
        if classified!=event:
            barriers[name] = dict(issue='classification and event totals differ',
                                  event=event, classified=classified)
    ranges = []
    for left, right in zip(points, points[1:]):
        begin, end, a, accepted, lo, x = left
        following, finish, b, after, hi, y = right
        require(0 < begin <= end < following <= finish and accepted <= after, 'crossed G reads')
        if a in barriers or b in barriers:
            continue
        require(lo<=hi and all(x[k]==y[k] for k in ('route','window','last_nonzero')),
                'changed G label, route or statistics window')
        d = {k:y[k]-x[k] for k in ('starts','code9','clean','clean_nonempty','other','bit0','bit5')}
        require(min(d.values())>=0 and d['clean_nonempty']<=d['clean'] and d['bit5']<=d['other'],
                'inconsistent G classification')
        if lo!=hi:
            ranges.append(dict(begin=lo, end=hi, points=[a,b], delta=d))
    return dict(ranges=ranges, barriers=barriers)


def return_coverage(positions, holds, intervals):
    """Compare the T alternatives after RF fitting, without pruning the fit on endpoint observations."""
    rows = []
    for position in positions:
        options = [o for o in position['options'] if o['with_holes']]
        senders = [o['comparison']['sender_if_fit_holds'] for o in options]
        constrained = [o['comparison']['sender_if_fit_holds'] for o in options if o['with_holes_and_rx1_empty']]
        require(constrained and set(senders)<={'G','T'} and len(set(senders))==len(senders)
                and not any(o['with_holes_and_rx1_empty'] and not o['with_holes'] for o in position['options']),
                'ambiguous RF fit set')
        if 'T' not in senders:
            continue
        t = options[senders.index('T')]
        event = t['comparison']['event_if_fit_holds']
        require(t['comparison']['direction_if_fit_holds']==0
                and t['comparison']['tx_sn']==((position['header28'] >> 3) & 31)
                and all(o['comparison']['event_if_fit_holds']==event for o in options)
                and t['t_held']==holds.get(event, []), 'crossed event or TX lifetime')
        matches = [r for r in intervals['ranges'] if r['begin']<=event<r['end']]
        require(len(matches)<=1, 'overlapping G intervals')
        sn=t['comparison']['tx_sn']
        # Keep both loads even if only one load-time SN or base looks plausible.
        hypotheses=[dict(h, same_sn_at_load=h['tx_sn_at_load']==sn,
                         count_if_load_base_applies=count_if_base_applies(h['base_at_load'],sn))
                    for h in t['t_held']]
        rows.append(dict(event_if_fit_holds=event, senders_data_only=senders,
                         senders_with_rx1_empty=constrained, observations=position['observations'],
                         adc_ranges=position['adc_ranges'], t_held=hypotheses,
                         a3_tx_sn=sn, direction_if_t_sends=t['comparison']['direction_if_fit_holds'],
                         g_interval=matches[0] if matches else None, actual_txpd=None, actual_rxpd=None,
                         actual_payload_count=None, actual_direction=None, sender_mic=None, receiver_mic=None))
    return dict(rows=rows, barriers=intervals['barriers'],
                scope='Conditional labels in [begin,end). G totals are not per-event RXPDs. '
                'No direction, engine counter, individual reject reason or MIC is inferred.')


def counter_limits(pair, packets):
    """Can the G classifier totals alone identify a particular incoming T frame?"""
    from member_history import possible_appends
    history = pair['member_history']
    points = history['points']
    require(history['bound'] and not history['interval_coverage'] and not history['capacity_reached']
            and len(points) == history['used'] == 14 and packets['tx']['complete']
            and all(p['point'] == i for i,p in enumerate(points))
            and [p['point'] for p in points if not p['statistics_valid']] == [5, 13],
            'CDC1 history scope changed')
    neighbors = []
    for tx in packets['tx']['rows']:
        if tx['event'] not in (15, 26, 33, 51, 110):
            continue
        require(tx['valid'], 'missing local TX program')
        matches = [(a, b) for a, b in zip(points, points[1:]) if a['statistics_valid']
                   and b['statistics_valid'] and b['delta'] and not b['delta_issue']
                   and a['last']['event'] <= tx['event'] < b['first']['event']]
        require(len(matches) <= 1, 'ambiguous G range')
        extra = {}
        if matches:
            a, b = matches[0]
            extra = dict(points=[a['point'], b['point']], classified=b['counts_delta'],
                         original_mask_issue=b['mask_issue'])
        neighbors.append(dict(conditional_event=tx['event'], local_tx_ordinal=tx['ordinal'],
                              peer_rxpd=None, inferred_class=None, **extra))
    require([r['conditional_event'] for r in neighbors] == [15, 26, 33, 51, 110], 'different T sequence')

    # This interval has no bit0 or clean increments. Do not cross either
    # invalid point or promote a local classification to a per-event reason.
    a, b = points[2:4]
    middle = pair['member_counters']['points'][1]
    check = pair['group_install']['points'][1]
    orders = possible_appends(a, b)
    require((a['last']['event'], middle['event'], b['first']['event']) == (27,31,36)
            and middle['bound'] and middle['statistics_valid'] and middle['first'] == middle['last']
            and check['valid'] and check['event'] == middle['event']
            and a['end_us'] < check['begin_us'] < check['end_us'] < b['begin_us']
            and b['mask_issue'] == 'event accounting gap' and b['delta']['starts'] == 8
            and b['delta']['code9'] == b['delta']['other'] == 9 and not b['delta']['bit0'],
            'different middle witness')
    m = middle['first']
    require(m['starts'] == m['code9'] == 31 and m['other']-a['last']['other'] == 4
            and all(a['last'][k] == m[k] == b['first'][k] for k in
                    ('window','route','bit0','bit5','clean','clean_nonempty','removed','insert_failed')),
            'unbound G31 counters')
    # A constructive non-identifiability result, not claims of actual
    # scheduling. The cumulative counter at 31 cannot disambiguate them.
    cases = []
    for sizes in ([1]*9, [1,1,1,1,1,1,0,2,1]):
        require(sum(sizes[:4]) == m['other']-a['last']['other'] and
                all(sum(sizes) == len(r['branch']) for r in orders), 'counterexample totals')
        cases.append(dict(counts_27_to_35=sizes, records_at_33=sizes[6]))
    return dict(source=history['sha256'], original={k:history[k] for k in
                ('usable_intervals','rejected_other','unresolved_other','branch_histogram','interval_coverage')},
                neighbors=neighbors, orders=orders, counterexamples=cases,
                actual_pd_links=0, mic_verdict=None,
                scope='Serial single-writer bound. Even matching aggregate totals do not identify a descriptor.')


def published_head(previous, nodes):
    """bmic 0x3bd00..0x3bd3a. Input addresses are SED words, already scaled."""
    if not nodes:
        return 0, 0
    # +178 increments before filtering. popret at 3bd28 skips the write
    # when the list is nonempty but all nodes have DONE set.
    return next((word for word, done in nodes if not done), previous), 1


def completion_scope(binding, c):
    """The sum determines the individual counts only if all were positive."""
    identity = ('g_generation','g_connection','external_set','member_slot','g_handle','g_local_group')
    fields = ('generation','conn','set','slot','member_handle','group_handle')
    require(tuple(binding[k] for k in identity) == tuple(c[k] for k in fields)
            and c['seen'] == c['foreign'] + c['member_events']
            and not any(c[k] for k in ('zero','group_only','saturated','malformed','clamped',
                                        'delta_error','irq','conflict','missing'))
            and c['member_events'] > 0 and all(c[k]==c['member_events'] for k in
                ('raw_total','paired','applied','returns')), 'unbound or non-unit G returns')
    return c['member_events']


def check_publication(pair, selectors, leader):
    """CDC1. Condition the first word change on writer/order, never assign a packet."""
    from audit_iob_install import SDK, allocated_bytes, sha
    from iob_control_evidence import history_image
    from observe_309 import CCM_SELECTOR_ELF
    image,_,pin,_ = history_image(SDK)
    require(sha(image.read(0x3bcd0,0x6c)) ==
            '06356c02d19f311f5b84c3b9e41c6b6f471b9ab2ad030ea467a293195fa72775',
            'different DONE traversal, empty or publication path')
    elf = (BASE/'hi3372-ccm-select-20261216/checked/application.elf').read_bytes()
    # Reviewed Host branch: call A4, subtract credit, increment byte 6 of this group.
    require(sha(elf)==CCM_SELECTOR_ELF and allocated_bytes(elf, 0x70121a94, 22).hex() ==
            '953a0545eff0efec0385690093155d6005052383a900', 'unreviewed G completion handlers')
    returns = completion_scope(pair['binding'],pair['media_completions'])
    require(returns==pair['tx_handoff']['seen']==pair['tx_handoff']['returned_count'],
            'different G handoff or return population')
    bound = check_head_bound(pair,selectors)
    by_slot = {p['slot']:p for p in selectors if p['valid'] and p['first']==p['last']}
    indexes = (2,5,6,3,7)
    require(all(i in by_slot for i in indexes) and leader['first_psn']==0 and
            leader['first_vector'] and pair['first_tx_icb']['psn_matches_ramp'],
            'missing G reads or unbound initial ICB')
    a,b,c,d,e = points = [by_slot[i] for i in indexes]
    due = leader['next_due_us']
    word = c['first']['head_word']
    require(0 < leader['first_icb_us'] <= a['begin_us'] and
            all(p['end_us']<q['begin_us'] for p,q in zip(points,points[1:])) and
            b['end_us']<due<c['begin_us'] and word>0 and
            [p['accepted'] for p in points]==[1,1,2,32,32] and
            [p['first']['head_word'] for p in points]==[0,0,word,word,word] and
            1==c['first']['heads']<d['first']['heads']==e['first']['heads'],
            'different G publication or second application opportunity')
    # Two local histories yield the same word and the same +178 increment.
    retained = published_head(word, [(word, True)])
    selected = published_head(word, [(word, False)])
    require(retained==selected==(word,1) and published_head(0,[(word,True)])==(0,1),
            'invalid head counterexample')
    return dict(bmic=pin,elf=CCM_SELECTOR_ELF, traversal=bound,
                slots=list(indexes), second_local_due_us=due, before_us=due-b['end_us'],
                after_us=c['begin_us']-due, observed_word=word, unit_returns=returns,
                all_done=retained, selected_same_address=selected,
                first_change='At least one eligible publication if sole writer, ordered and coherent.',
                callback_scope='Member and quantity only. No event, PD lease or PSN.',
                selected_psn=None, actual_txpd=None, actual_tx_event=None, independent_mic=None)


def first_return_bound(pair, selectors, publication):
    """CDC1 only. Separate a software count constraint from a local source-time bound."""
    manifest = (BASE/'hi3372-ccm-select-20261216/checked/manifest.json').read_bytes()
    require(hashlib.sha256(manifest).hexdigest() ==
            '535a8a15ccafe441b8fbf396402a938c43663ea97aefbee67b4323bd4c0e6654'
            and json.loads(manifest)['overlay']['peer_local_audio.c'] ==
            'be881d76c5a4957de4e18288aa522be8637040233a5fb93a11243efc53421285',
            'different G source schedule')
    b, c, fg = pair['binding'], pair['media_completions'], pair['fangge']
    t, d, tail = pair['tx_handoff'], pair['tx_dispatch'], pair['credit_tail']
    n = completion_scope(b, c)
    require(n == publication['unit_returns'] == t['entered_count'] == t['returned_count']
            and t['checks']['bound'] and t['checks']['clean'] and t['checks']['all_returned_ok']
            and d['comparable'] and d['returned_without_a4'] == t['sdk_missing'] == [n]
            and not t['sdk_unexpected'] and t['entered'] == t['returned_ok'] == list(range(n))
            and c['accepted'] == fg['accepted'] == n+1 == 69 and not c['balanced'],
            'different G A4 population or SDK-only tail')
    member = b['g_handle']
    require(c['first_wire'] == (b'\x09\x00\x03\x00'+member.to_bytes(2,'little')+b'\x01').hex()
            and c['first_count'] == c['last_count'] == 1
            and all(c['checks'][k] for k in ('same_member','counts','first_event','clean','deltas')),
            'unbound first G member return')
    initial = fg['initial_credit']
    for name, pending in (('first',2), ('last',1)):
        s = c[name]
        require(initial == 16 and s['flags'] == 7 and s['applied'] == 1
                and (s['before_pending'],s['after_pending']) == (pending,pending-1)
                and (s['before_credit'],s['after_credit']) == (initial-pending,initial-pending+1),
                'different G credit edges')
    end, down = (tail['samples'][p] for p in ('after','down'))
    require(tail['consistent'] and tail['order'] == 'down_after_event'
            and all(tail['checks'][k] for k in ('same_member','event','single_down','clean','rows',
                                               'no_reuse','ordering','native_down'))
            and end['order'] == 2*n
            and down['order'] == end['order']+1 and end['flags'] == 103
            and end['row_state'] == 6 and end['row_conn'] == b['g_connection']
            and end['member_events'] == end['returns'] == end['raw_total'] == n
            and end['pending'] == 0 and end['credit'] == initial, 'no linked G closing edge')

    # The source sets index=floor((now-base)/10000) before generating or submitting.
    points = {p['slot']:p for p in selectors}
    require(len(points)==len(selectors) and {5,6} <= points.keys(), 'missing G edge observations')
    a, z = points[5], points[6]
    source = fg['source_begin']
    third = source + 20000
    require(publication['second_local_due_us'] == source+10000
            and all(p['valid'] and p['first']==p['last'] for p in (a,z))
            and a['first']['head_word'] == 0 and z['first']['head_word'] == publication['observed_word'] > 0
            and a['accepted']==1 and z['accepted']==2 and fg['tx_indices'][:2]==[0,1]
            and source <= a['begin_us'] <= a['end_us'] < source+10000 <= z['begin_us'] <= z['end_us'] < third,
            'G head observations no longer bound the third source opportunity')
    return dict(member=member, first_wire=c['first_wire'], first=c['first'], last=c['last'],
                linked_after=end, down_order=down['order'], a4_returns=n, member_units=n,
                sdk_only=t['sdk_missing'], balanced=c['balanced'], observed_initial_pending=None,
                if_sole_writer=dict(initial_pending=end['pending']+c['applied']-t['returned_count'],
                                    debits_before_first_handler=c['first']['before_pending']),
                source_begin_us=source, head_observation_end_us=z['end_us'],
                third_due_us=third, third_remaining_us=third-z['end_us'],
                possible_if_current_source=[0,1], first_completion_psn=None, actual_txpd=None,
                selected_psn=None, air_packet=None, independent_mic=None,
                scope=('Assume one increment per A4, one decrement per returned unit and no other '
                       'pending writes or reset. Separate source bound assumes a coherent current '
                       'G source. No common timestamp or FIFO attribution between these observations.'))


def check_head_bound(pair, selectors):
    from audit_iob_install import SDK, compressed_jump, jump_target, sha
    from iob_control_evidence import history_image
    from member_queue import first_head_limit
    image,_,pin,_ = history_image(SDK)
    require(sha(image.read(0x3cd18,0x58))=='ca3c753d462253306c8212b04b27974b9a03b5cb6cf8854effbf4123c3787ffa'
            and sha(image.read(0x3bcd0,0x5e))=='79294433d2da0b444aec722f754eb39400999b6be22e05e717fc541ce88b121a'
            and jump_target(0x3cd68,int.from_bytes(image.read(0x3cd68,4),'little'),link=1)==0x3bcd0
            and compressed_jump(0x3bcd8,image.read(0x3bcd8,2),link=True)==0x3bce2,
            'different START, nonempty-head or DONE path')
    return dict(bmic=pin,start_write=0x3cd22,nonempty_write=0x3bd0e,done_test=0x3bd1e,
                **first_head_limit(pair['member_history'],pair['member_queue'],selectors))


def check_g_bounds(pair, packets):
    from audit_iob_install import SDK, compressed_jump, jump_target, sha
    from iob_control_evidence import history_image, history_program
    program = history_program()
    image, _, pin, _ = history_image(SDK)
    require(pin == program['image'] and
            sha(image.read(0x3d290, 0x3c)) == '86c0b40d4d56aa6050172e978e4772690779bb43fccd8e8aef5a91aec1074af6'
            and compressed_jump(0x3d97e, image.read(0x3d97e, 2), link=True) == 0x3d290
            and jump_target(0x3dada, int.from_bytes(image.read(0x3dada, 4), 'little'), link=1) == 0x3d290,
            'unverified RX processing loop or caller')
    return dict(bmic=pin, loop=0x3d290, callers=[0x3d97e, 0x3dada],
                **counter_limits(pair, packets))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--edge-report', type=Path, help='cross-check the retained T transition against the sealed CDC1 edge audit')
    parser.add_argument('--air', type=Path, help='also replay the pinned ADC report and both IQ phases')
    parser.add_argument('--pd-windows', action='store_true', help='include T loads held across event labels')
    parser.add_argument('--retirement-bins', action='store_true', help='test frequency-only joins against both direction models')
    parser.add_argument('--rx-control', action='store_true', help='compare CDC1 and prior native IOB errors')
    parser.add_argument('--tx-guard', action='store_true', help='compare local TX gate coverage with --rx-control')
    parser.add_argument('--g-brackets', action='store_true', help='check conditional G counterexample bounds')
    parser.add_argument('--g-first-returns', action='store_true',
                        help='CDC1 local member return and first source bounds, without PSN assignment')
    parser.add_argument('--g-publication', action='store_true', help='test the G SED head and unit returns independently of RF')
    parser.add_argument('--return-windows', action='store_true', help='check T holds and adjacent G statistics for the edge fit')
    parser.add_argument('--pd-aliases', action='store_true', help='check repeated public PD fields against sealed RF extents')
    parser.add_argument('--joint-routes', action='store_true', help='compare whole RF paths and conditional scan deficits to T holds')
    parser.add_argument('--directional-pds', action='store_true', help='separate conditional T transmit and reverse RX records on joint routes')
    parser.add_argument('--packet-index', action='store_true', help='CDC1 position table, requires --edge-report. Add --joint-routes to preserve whole-window choices')
    parser.add_argument('--local-gaps', action='store_true', help='conditional ADC deficit bounds in the disputed interval, not an estimate of actual sample loss')
    parser.add_argument('--compare-sdk', type=Path, action='append', default=[],
                        help='additional SDK source root to compare only with --rx-control')
    args = parser.parse_args()
    if args.local_gaps and not (args.packet_index and args.joint_routes):
        parser.error('--local-gaps requires --packet-index and --joint-routes')
    if args.packet_index:
        if not args.edge_report or any(v for k,v in vars(args).items() if k not in ('packet_index','edge_report','joint_routes','local_gaps')):
            parser.error('use --packet-index with --edge-report and optionally --joint-routes [--local-gaps]')
        evidence = review(edge_report=args.edge_report, directional_pds=True)
        print(json.dumps(packet_index(evidence,args.edge_report,with_routes=args.joint_routes,local_gaps=args.local_gaps),
                         indent=2,sort_keys=True,allow_nan=False))
        parser.exit()
    if args.compare_sdk and not args.rx_control:
        parser.error('--compare-sdk requires --rx-control')
    if args.tx_guard and not args.rx_control:
        parser.error('--tx-guard requires --rx-control')
    if args.pd_windows and not args.air:
        parser.error('--pd-windows requires --air')
    if args.retirement_bins and not args.pd_windows:
        parser.error('--retirement-bins requires --pd-windows')
    if args.return_windows and not (args.g_brackets and args.edge_report):
        parser.error('--return-windows requires --edge-report and --g-brackets')
    if args.pd_aliases and not args.edge_report:
        parser.error('--pd-aliases requires --edge-report')
    if args.joint_routes and not args.edge_report:
        parser.error('--joint-routes requires --edge-report')
    if args.directional_pds and not args.edge_report:
        parser.error('--directional-pds requires --edge-report')
    result = review(g_brackets=args.g_brackets, retirement_bins=args.retirement_bins,
                    edge_report=args.edge_report, return_windows=args.return_windows,
                    g_publication=args.g_publication, g_first_returns=args.g_first_returns,
                    rx_control=args.rx_control, pd_aliases=args.pd_aliases,
                    joint_routes=args.joint_routes, directional_pds=args.directional_pds)
    if args.rx_control:
        result['rx_control'] = status_review(result, args.compare_sdk)
        result['rx_paths'] = rx_path_review(result)
        if args.tx_guard:
            result['tx_guard'] = tx_guard_review(result)
    if args.air:
        import coupler_ft1_interval as interval
        spans, primary, table = interval.replay(BASE / CCM_DUAL_TRIAL, args.air, diagnose_agc=True)
        blob = args.air.read_bytes()
        require(hashlib.sha256(blob).hexdigest()==interval.AIR_SHA256,'changed primary report')
        radio = json.loads(blob)
        result['rf'] = compare_air(radio, result)
        result['intervals'] = compare_endpoints(radio, spans, result)
        if args.pd_windows:
            import coupler_ft1_gaps
            gaps = coupler_ft1_gaps.analyze(spans,primary,table)
            result['pd_windows'] = packet_windows(result, radio, gaps)
            if args.retirement_bins:
                result['bin_conflicts'] = bin_conflicts(result['pd_windows'], radio, result.pop('t_retire_mhz'))
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
