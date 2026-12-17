#!/usr/bin/env python3
"""Offline two-START BODY320 ledger. Keep the sealed verdict and all stage boundaries."""
import argparse
import hashlib
import json
from pathlib import Path

from pcm_observation_evidence import consumption_observation
from pcm_session_evidence import tx_notification_checks
from rx_custody_evidence import periodic_pipeline
from secure_pcm_evidence import _row, campaign_boot_epoch
from service_timing_evidence import periodic_body_capture
from stop_tail_evidence import failure_observation
from verify_evidence import unique_object


def require(condition, message):
    if not condition:
        raise ValueError(message)


TIMING_SHA256 = '543ba656b44922a09910f8f13f981b90296b06ce19a598bb5df314733f194fe1'


def check_expiry_source(build):
    """Pin the two audited increment sites and the CONSUMPTION reporting expression."""
    source = Path(build) / 'source'
    core = (source / 'core/audio_core.c').read_bytes()
    report = (source / 'app/audio_pcm_endpoint.c').read_bytes()
    marker = b'    osal_printk("[%s] CONSUMPTION consumed='
    require(report.count(marker) == 1, 'ambiguous CONSUMPTION site')
    start = report.index(marker)
    statement = report[start:report.index(b');\n', start)+3]
    # CLAIM and CURSOR share both post-callback expiry sites and the reporting
    # expression. The latter changes only the equivalent cursor arithmetic.
    require(hashlib.sha256(core).hexdigest() in (
            '88c5667ef8fa068ee08ff576ca9d692735271caecde11e012921b010ca559300',
            '6ed51f39c5b64ead75d1b854d37cc3c24c610a875f75e8d7e12213dae59e7df5') and
            hashlib.sha256(statement).hexdigest() ==
            'a8fc991da8db445b2ac9f5d6df0f18ccb72d4689307caa74ab92d248ddef9995',
            'unreviewed core or CONSUMPTION mapping')


def expiry_split(after, deadline):
    """Only lifetime selected-frame deadline rejections are directly counted."""
    require(len(after) == 2 and all(type(n) is int and 0 <= n < 2**32-1 for n in (*after, deadline))
            and deadline <= sum(after), 'invalid expiry partition')
    windows = []
    for count in after:
        lo, hi = max(0, deadline - (sum(after) - count)), min(deadline, count)
        windows.append(dict(selected_deadline_bounds=[lo, hi], cursor_bounds=[count-hi, count-lo],
                            unique_counts=lo == hi))
    return dict(selected_deadline=deadline, cursor=sum(after)-deadline, windows=windows)


def same_cycle(i, native, transport, owner, tx, app):
    """Check *local* ownership before matching opposite boards by START ordinal."""
    parent, generation = native['parent'], native['generation']
    require(parent > 0 and generation > 0 and
            all((row['index'], row['generation']) == (i, generation)
                for row in (native, transport, owner, tx)) and
            tx['parent'] == owner['parent'] == app['parent'] == parent and
            app['generation'] == generation and (not app['samples'] or
                all(app[k] == generation for k in ('first_generation','last_generation','max_generation'))),
            'crossed local owner or generation')


def check_ready_counts(data, board, public):
    """The observed strict one-PDU READY_PROJECT path, without a retained partial epoch."""
    formal = board['formal']
    timing = formal['timing']
    records = timing['records']
    native = formal['native']['records']
    owner = formal['legacy']['rx_ownership']['rows']
    current = owner['RX_PERIODIC']
    totals = owner['RX_PERIODIC_TOTAL']
    ready = board['timing']['ready_projection']
    require(ready['selected'] and ready['observation_pass'] and len(ready['records']) == 1
            and data.count(b'[AUDIOPCM] PERIODIC_READY_PROJECTION ') == 1, 'missing READY_PROJECT evidence')
    proof = ready['records'][0]
    require(len(formal['native']['deltas']) == len(formal['legacy']['cycles']) == 2, 'need two STARTs')
    previous = {}
    # append() counts a complete copy *before* projection and rollback.
    for i, p in enumerate(formal['native']['deltas']):
        n = native['CYCLE_NATIVE'][i]
        r = native['CYCLE_TRANSPORT'][i]
        rejected = records['CYCLE_REJECT'][i]
        app = timing['app_distributions'][i]
        same_cycle(i, n, r, formal['source_owner']['records'][i],
                   formal['stopped_tx_reject_archive']['records'][i], app)
        require(all((rows[i]['index'],rows[i]['generation']) == (i,n['generation']) for rows in records.values()),
                'out-of-order per-generation record')
        require(not any(rejected[k] for k in ('unknown','valid','content_invalid','incomplete'))
                and not records['CYCLE_LATE'][i]['accepted'], 'non-strict rejection or delivery')
        require(app['cutoff'] == app['b5'] + app['b6'] + app['b7'], '2ms callback cutoff histogram mismatch')
        require(n['rx_epoch'] == r['rx_epochs'] == i+1, 'added or missing RX epoch')
        for k, value in (('accepted',p['push_attempts']),('delivered',p['dispatch_valid']),
                         ('expired',p['dispatch_late']),('cancelled',0)):
            field = 'rx_'+k
            require(r[field] - previous.get(field,0) == value and
                    (not i or (totals[k] == r[field] and current[k] == value)), 'RX assembler archive '+k)
        previous = r
    require(totals['epochs'] == 2 and current['fragments'] == 1 and not totals['active']
            and not any(row[k] for row in (totals,current)
                        for k in ('duplicates','stale','invalid','overflow','used')), 'unsupported assembler scope')
    n = native['CYCLE_NATIVE'][-1]
    p = native['CYCLE_PERIODIC'][-1]
    require((proof['parent'],proof['stream'],proof['epoch'],proof['archived']) ==
            (n['parent'],n['generation'],n['rx_epoch'],1) and proof['cutoff_us'] == 2000
            and proof['projections'] == p['push_attempts'] and proof['completion_late'] == p['push_late']
            and proof['rollbacks'] == p['push_late'] + p['push_other'], 'READY copy / cutoff / rollback mismatch')
    reasons = _row(data, 'RX_DELIVERY_REJECTED', 'version unknown valid invalid incomplete host_late irq', 'PCM')
    require(reasons and reasons['version'] == 1 and
            not any(reasons[k] for k in ('irq','unknown','valid','invalid','incomplete')) and
            reasons['host_late'] == p['dispatch_late'] == public['reject_invalid'] and
            public['ingress'] == p['dispatches'] == public['accepted'] + public['reject_invalid'] and
            not any(public[k] for k in ('reject_state','reject_stale','reject_late','reject_duplicate','reject_full')),
            'public ingress / late rejection mismatch')


def read_board(data, board):
    formal = board['formal']
    old = formal['legacy']['checks']
    need = 'rows lifecycle no_fault generations wire_restarts response_before_start stop_responses one_native_lifecycle'
    require(all(old[k] for k in need.split()), 'missing real two-START lifecycle')
    require(all(v for k, v in formal['checks'].items() if k != 'normal_control')
            and formal['checks']['normal_STOP'] and formal['timing']['complete_local_app_observations'],
            'invalid owner, timing, callback or STOP evidence')
    tail = failure_observation(data, restart=True)
    sink = consumption_observation(data)
    tx = tx_notification_checks(data)
    require(tail['evidence_complete'] and all(not x['record']['seen'] for x in tail['cycles']),
            'STOP fault or incomplete STOP rows')
    require(sink['pass'] and tx['pass'], 'consumption or TX outcome ledger')
    sink = sink['rows'][0]
    times = formal['timing']['records']
    rx = times['CYCLE_RX']
    public = formal['legacy']['rx_ownership']['rows']['RX_PUBLIC']
    check_ready_counts(data, board, public)
    require(public and public['used'] == 0 and
            all(public[k] == sum(r[k] for r in rx) for k in
                ('accepted', 'delivered', 'consumed', 'cancel_before', 'cancel_after', 'expire_before', 'expire_after'))
            and all(sink[k] == sum(r[k] for r in rx) for k in ('consumed', 'zero', 'skipped')),
            'public / sink totals disagree with generations')
    split = expiry_split([r['expire_after'] for r in rx], sink['expired'])
    stops = []
    pre = post = 0
    for i, cycle in enumerate(formal['legacy']['cycles']):
        n = formal['native']['records']['CYCLE_NATIVE'][i]
        stop = formal['tail']['cycles'][i]['record']
        require(cycle['tx_used'] == cycle['rx_used'] == 0 and cycle['credits'] == 2
                and cycle['delta']['received'] == rx[i]['delivered']
                and all(cycle['delta'][k] == rx[i][k] for k in
                        ('accepted', 'delivered', 'consumed', 'cancel_before', 'cancel_after')),
                'public STOP snapshot or delta')
        require(stop['generation'] == n['generation'] and stop['associated'] == 1-i
                and stop['policy'] == stop['expired'] == stop['result'] == 0
                and stop['consumed'] == stop['eligible'] <= rx[i]['consumed']
                and stop['cancel_after'] <= rx[i]['cancel_after'] and stop['cancel_before'] <= rx[i]['cancel_before'],
                'STOP not a completed bounded drain')
        pre += rx[i]['expire_before']
        post += rx[i]['expire_after']
        require(cycle['accepted']-cycle['delivered']-cycle['cancel_before'] == pre
                and cycle['received']-cycle['consumed']-cycle['cancel_after'] == post,
                'unexplained legacy retirement residual')
        stops.append(dict(index=i, parent=n['parent'], native_epoch=n['native_epoch'], rx_epoch=n['rx_epoch'],
                          legacy_before_residual_cumulative=pre, legacy_after_residual_cumulative=post,
                          native_free=n['free'], public_credits=cycle['credits'], duration_us=stop['completed_us']-stop['accepted_us'],
                          **{k: stop[k] for k in ('generation','token','eligible','consumed','cancel_before','cancel_after',
                             'expired','associated','accepted_us','completed_us','restarted_us','released_us')}))
    require(formal['checks']['normal_control'] == old['retirement'] == (pre == post == 0),
            'legacy control discrepancy not isolated to expiry accounting')
    return dict(stops=stops, expiry=split, sink=sink, outcomes=tx['outcomes'][0],
                original_normal_control=formal['checks']['normal_control'], original_retirement=old['retirement'],
                original_formal=formal['observation_pass'], original_lifecycle=board['restart_lifecycle_observed'],
                original_legacy_failures=sorted(k for k, v in old.items() if not v), role=board['role'],
                uart_sha256=board['selection']['uart_sha256'], build_manifest_sha256=board['build_manifest_sha256'])


def segment(source, target, i):
    """Pair by repeated control ordinal, never equality of local epochs or clock times."""
    owner = source['source_owner']['records'][i]
    src = source['timing']['records']['CYCLE_SOURCE'][i]
    tx = source['stopped_tx_reject_archive']['records'][i]
    rx = target['timing']['records']['CYCLE_RX'][i]
    reject = target['timing']['records']['CYCLE_REJECT'][i]
    p = target['native']['deltas'][i]
    app = target['timing']['app_distributions'][i]
    snapshots = target['native']['records']['CYCLE_TRANSPORT']
    current, previous = snapshots[i], snapshots[i-1] if i else {}
    # clock_errors_total is a *local parent* counter. In addition to failed
    # RX projections, the same timing object increments it on a final TX
    # acquisition failure. Only separate proven, local CLOCK_SAMPLE results.
    local = target['stopped_tx_reject_archive']['records'][i]
    total, prior = current['clock_errors_total'], previous.get('clock_errors_total', 0)
    require(all(type(x) is int and 0 <= x < 2**32-1 for x in
                (total, prior, local['clock'], local['clock_sample'], local['rejected'])) and
            (local['index'], local['generation']) == (i, rx['generation']) and
            local['clock_sample'] == local['clock'] <= local['rejected'] == current['tx_rejected']
            and total >= prior + local['clock'], 'unresolved parent clock or local TX sample')
    clock = total - prior - local['clock']
    mapped = current['rx_mapped_total'] - previous.get('rx_mapped_total', 0)
    require(owner['next'] == owner['skipped'] + owner['generated'] and
            owner['accepted'] == owner['generated'] == src['generated'] >= tx['attempts'] and not owner['rejected'],
            'source grid or public rejection outside supported scope')
    require(clock == p['push_other'] and mapped + clock == p['push_attempts'] and
            mapped == p['push_late'] + p['push_accepted'] and
            p['push_accepted'] == p['dispatches'] == p['dispatch_valid'] + p['dispatch_late']
            and p['dispatch_late'] == reject['host_late'], 'additional periodic outcome or parent delta mismatch')
    require(p['dispatch_valid'] == rx['accepted'] == rx['delivered'] == app['samples'] and app['cutoff'] <= app['samples']
            and rx['consumed'] == rx['returned'] and not rx['return_invalid']
            and rx['accepted'] == rx['delivered'] + rx['cancel_before'] + rx['expire_before']
            and rx['delivered'] == rx['consumed'] + rx['cancel_after'] + rx['expire_after'],
            'formal / sink boundary mismatch')
    counts = dict(source_grid=owner['next'], skipped=owner['skipped'], generated=owner['generated'],
                  before_transport=owner['generated']-tx['attempts'], attempts=tx['attempts'],
                  tx_expired=tx['expired'], tx_busy=tx['busy'], tx_other=tx['rejected']-tx['expired']-tx['busy'],
                  native_accepted=tx['accepted'], native_minus_push=tx['accepted']-p['push_attempts'],
                  pushes=p['push_attempts'], clock_reject=clock, mapped=mapped, r1_reject=p['push_late'],
                  dispatches=p['dispatches'], dispatch_late=p['dispatch_late'], formal=rx['delivered'],
                  callback_cutoff=app['cutoff'], consumed=rx['consumed'], zero=rx['zero'], sink_skipped=rx['skipped'],
                  cancel_before=rx['cancel_before'], cancel_after=rx['cancel_after'],
                  expire_before=rx['expire_before'], expire_after=rx['expire_after'])
    require(all(type(v) is int and 0 <= v < 2**32-1 for v in counts.values()),
            'negative, saturated or cross-generation counts')
    require(counts['source_grid'] == sum(counts[k] for k in
            ('skipped','before_transport','tx_expired','tx_busy','tx_other','native_minus_push','clock_reject',
             'r1_reject','dispatch_late','cancel_after','expire_after','consumed')), 'source grid closure')
    row = dict(index=i, tx_generation=src['generation'], rx_generation=rx['generation'],
               source_span_us=src['last_us']-src['first_us'], counts=counts)
    if local['clock']:
        row['local_tx_clock_errors'] = local['clock']  # opposite direction, not another loss
    return row


def direction(s, r, raw, boards, local, expected):
    sender, receiver = boards[s]['formal'], boards[r]['formal']
    ledger = periodic_pipeline(raw[r], raw[s], parent=local[r]['stops'][0]['parent'],
                               peer_parent=local[s]['stops'][0]['parent'],
                               last_good_version=expected[r]['pcm_rx_last_good_version'])
    require(ledger['observation_pass'], 'unresolved native custody, clock, formal or geometry evidence')
    segments = [segment(sender, receiver, i) for i in range(2)]
    if any('local_tx_clock_errors' in row for row in segments):
        timing = Path(expected[r]['build'])/'source/platform/ws63_service_timing.c'
        require(hashlib.sha256(timing.read_bytes()).hexdigest() == TIMING_SHA256,
                'unreviewed parent clock source')
    for row, bounds in zip(segments, local[r]['expiry']['windows']):
        row['after_expiry'] = bounds
    totals = {k: sum(x['counts'][k] for x in segments) for k in segments[0]['counts']}
    c = ledger['counts']
    require(all(totals[k] == c[name] for k, name in (
        ('native_accepted','peer_native_programmed'), ('mapped','RX_mapped'), ('clock_reject','RX_clock_rejected'),
        ('r1_reject','Host_admission_late'), ('dispatch_late','Host_dispatch_late'), ('formal','formal_valid'))),
        'lifetime custody mismatch')
    gates = 'foreign prestart stopped faulted stale invalid'
    service = _row(raw[r], 'RX_SERVICE', 'seen pushed push_failed irq '+gates, 'PCM')
    radio = _row(raw[r], 'RX_RADIO_DELIVERY', 'dropped irq', 'PCM')
    custody = _row(raw[r], 'RX_CUSTODY', 'delivered irq', 'PCM')
    require(radio and custody and service and radio['dropped'] == radio['irq'] == custody['irq'] == service['irq'] == 0
            and custody['delivered'] == service['seen'] and all(0 <= service[k] < 2**32-1 for k in gates.split())
            and service['seen'] == totals['pushes'] + c['before_BODY_UNCLASSIFIED']
            and service['pushed'] == totals['dispatches'] and service['pushed'] + service['push_failed'] == totals['pushes']
            and sum(service[k] for k in gates.split()) == c['before_BODY_UNCLASSIFIED'], 'RX_SERVICE gates')
    require(local[s]['outcomes'] == dict(completed=0, unconfirmed=totals['native_accepted'],
            expired=totals['tx_expired'], cancelled=totals['before_transport'],
            failed=totals['tx_busy']+totals['tx_other']), 'TX outcomes not closed at retirement')
    return dict(segments=segments, totals=totals, lifetime_custody=c,
                before_BODY_gates={k:service[k] for k in gates.split()})


def canonical(data):
    return json.dumps(data, sort_keys=True, allow_nan=False)


def first_late_sample(stop, native, selected, *, split_clock=False):
    """Only split STOP marginals when every publish refusal has a late guard.

    On the reviewed submit path a BUSY at SELECT is necessarily unassigned.
    Count the unassigned population separately before using the residual.
    """
    require(all(stop[k] == native[k] for k in ('index', 'parent', 'generation')),
            'crossed cutoff checkpoint')
    # Optional accounting on the reviewed code only. CLOCK_SAMPLE can
    # only be produced by CLOCK before an assignment. Equality of these
    # two marginals then exhausts the entire CLOCK population. A timeout
    # at CLOCK without this result still makes the split ambiguous.
    samples = 0
    if split_clock:
        from pcm_restart_evidence import TX_REJECT_CODES
        counters = TX_REJECT_CODES + 'attempts accepted rejected assigned group clock select publish'.split()
        require(all(type(stop.get(k)) is int and 0 <= stop[k] < 2**32-1 for k in counters),
                'missing or invalid rejection counter')
        samples = stop['clock_sample']
        require(sum(stop[k] for k in TX_REJECT_CODES) == stop['rejected']
                and stop['clock'] == samples and stop['busy'] <= stop['select'],
                'unresolved clock population')
    require(not any((stop['group'], stop['clock']-samples, native['receipt'], native['unknown'],
                     native['unclassified_publish'])) and
            stop['attempts'] == stop['accepted'] + stop['rejected'] and
            stop['attempts'] - stop['assigned'] == stop['busy'] + samples == stop['rejected'] - stop['expired'] and
            stop['select'] + stop['publish'] + samples == stop['rejected'] and
            stop['publish'] == native['before_copy'] + native['after_copy'] + native['publication'],
            'unresolved rejection population')
    pre_copy = {k:native[k] for k in ('input_enter','input_exit','native_enter','locked','eligible')}
    late = stop['select'] - stop['busy'] - stop['entry_late'] - stop['clock_late']
    require(sum(pre_copy.values()) == native['before_copy'] and
            (selected is None or late == selected), 'cutoff boundary mismatch')
    points = dict(entry=stop['entry_late'], clock=stop['clock_late'], selected=late, **pre_copy,
                  after_copy=native['after_copy'], publication=native['publication'])
    require(all(type(n) is int and 0 <= n < 2**32-1 for n in points.values()) and
            sum(points.values()) == stop['expired'], 'invalid first-late totals')
    result = dict(index=stop['index'], parent=stop['parent'], generation=stop['generation'],
                  expired=stop['expired'], busy_unassigned=stop['busy'], first_late=points,
                  selected_cross_checked=selected is not None)
    if split_clock:
        result['clock_sample_unassigned'] = samples
        result['legacy_frontier_compatible'] = not samples
    return result


def tx_frontier(data, board, build, *, split_clock=False):
    from source_distribution_evidence import tx_cutoff_observation, tx_expiry_observation
    # Selection after assignment and native refusal classifications are code
    # properties. Keep the ordinary direction ledger usable on other builds.
    root = Path(build)
    for file, digest in (
            ('ws63_service_timing.c', TIMING_SHA256),
            ('ws63_native_tx.c', '8b822a75053e051b05f5d3377157d6841451584f1af6acf264ce5c317aa28963')):
        require(hashlib.sha256((root/'source/platform'/file).read_bytes()).hexdigest() == digest,
                'unreviewed TX cutoff source '+file)
    raw = (root/'manifest.json').read_bytes()
    require(hashlib.sha256(raw).hexdigest() == board['build_manifest_sha256'], 'TX cutoff manifest')
    m = json.loads(raw, object_pairs_hook=unique_object)
    formal, timing = board['formal'], board['timing']
    expiry = tx_expiry_observation(formal, timing)
    native = tx_cutoff_observation(data, m, formal, timing, expiry)
    require(expiry['observation_pass'] and native['observation_pass'], 'incomplete TX cutoff replay')
    stops = formal['stopped_tx_reject_archive']['records']
    cycles = [first_late_sample(s, n, e['selection_freshness_late'], split_clock=split_clock)
              for s,n,e in zip(stops, native['cycles'], expiry['cycles'], strict=True)]
    require(len(cycles) == 2 and cycles[-1]['selected_cross_checked'], 'missing final freshness check')
    return dict(cycles=cycles, totals={k:sum(q['first_late'][k] for q in cycles)
                                      for k in cycles[0]['first_late']},
                scope='First late local sample per expired submission. No per-ticket or CPU cause.')


def review(folder, *, with_frontier=False, split_clock=False):
    require(not split_clock or with_frontier, 'clock split requires --tx-frontier')
    folder = Path(folder)
    campaign = folder / 'campaign.json'
    expected = json.loads(campaign.read_bytes(), object_pairs_hook=unique_object)['expected_boards']
    require(set(expected) == {'23121301','23121305'}, 'expected only WS63 301/305')
    for config in expected.values():
        policy = config['pcm_service_timing_policy']
        body = policy['body_policy']
        require(config['pcm_secure_experiment'] is True and config['pcm_body_psk4m_version'] == 1
                and config['pcm_ready_project_version'] == 1
                and (body['version'],body['sdu_bytes'],body['body_bytes'],body['interval_us']) == (2,320,323,10000)
                and policy['dispatch_grace_us'] == 2000
                and config['pcm_receive_cache_ms'] == 60 and config['pcm_late_complete_version'] == 0,
                'outside secure PSK4M 60ms / 2ms strict profile')
    sealed = (folder / 'control-result.json').read_bytes()
    original = json.loads(sealed, object_pairs_hook=unique_object)
    replay = periodic_body_capture(folder)
    require(canonical(original) == canonical(replay), 'control-result differs from fresh selected-boot replay')
    boards = replay['boards']
    require(set(boards) == set(expected) and len(replay['directions']) == 2 and
            {(d['source_node'],d['target_node']) for d in replay['directions']} == {(1,2),(2,1)}
            and replay['configured_channel_pair_matches'] and replay['live_maps']['observation_pass']
            and all(d['same_first_packet_witness'] for d in replay['directions']), 'unpaired channel or first packet')
    raw, local = {}, {}
    for s, board in boards.items():
        require(all(v for k, v in board['checks'].items() if k not in ('periodic_chain','formal_delivery')),
                'missing installation or control evidence')
        check_expiry_source(expected[s]['build'])
        raw[s], selected = campaign_boot_epoch(folder/(s+'.uart.bin'), campaign, board['node']-1)
        require(selected == board['selection'], 'changed boot or UART')
        local[s] = read_board(raw[s], board)
        if with_frontier:
            local[s]['tx_frontier'] = tx_frontier(raw[s], board, expected[s]['build'], split_clock=split_clock)
        local[s]['timing_policy'] = expected[s]['pcm_service_timing_policy']
        local[s]['duration_ms'] = board['formal']['declared_source_duration_ms']
    directions = {s+'-to-'+r: direction(s,r,raw,boards,local,expected) for s in boards for r in boards if s != r}
    return dict(version=1, campaign=folder.name, control_sha256=hashlib.sha256(sealed).hexdigest(),
                original={k:replay[k] for k in ('pass','periodic_chain_observed','periodic_restart_lifecycle_observed','full_acceptance')},
                boards=local, directions=directions, full_acceptance=False, per_frame_attribution=False,
                scope='Two retired BODY320 streams. Grid is last attempted ordinal plus one. Lifetime gates, UNKNOWN and TX results are not per-stream causes. Cutoff is a subset of callbacks. Zero and skipped sink slots are separate. No RF, clock, quality or causal verdict.')


def contrast(reference, candidate):
    require(reference['control_sha256'] != candidate['control_sha256'], 'same control capture')
    for s, board in reference['boards'].items():
        other = candidate['boards'][s]
        require(all(board[k] == other[k] for k in ('role','timing_policy','duration_ms'))
                and board['uart_sha256'] != other['uart_sha256'], 'changed profile/role or repeated UART')
    delta = {}
    for key, a in reference['directions'].items():
        b = candidate['directions'][key]
        delta[key] = {k:b['totals'][k]-v for k, v in a['totals'].items()}
    return dict(reference=reference, candidate=candidate, candidate_minus_reference=delta,
                causal_claim=False, full_acceptance=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--candidate', type=Path, help='second independent campaign with the same roles and timing')
    parser.add_argument('--tx-frontier', action='store_true', help='split first late local TX samples on reviewed builds')
    parser.add_argument('--split-clock-sample', action='store_true',
                        help='separate unassigned CLOCK_SAMPLE from expiry under --tx-frontier; original verdict retained')
    args = parser.parse_args()
    try:
        result = review(args.folder, with_frontier=args.tx_frontier, split_clock=args.split_clock_sample)
        if args.candidate:
            result = contrast(result, review(args.candidate, with_frontier=args.tx_frontier, split_clock=args.split_clock_sample))
    except (ValueError, KeyError, TypeError, IndexError, OSError) as error:
        parser.error('insufficient evidence: '+str(error))
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
