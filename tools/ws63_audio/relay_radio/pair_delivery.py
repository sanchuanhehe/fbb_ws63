"""Sealed DUE, IDLE and pair-matched builds. Two START ordinals, no new verdict."""
import argparse
import json
from pathlib import Path
import sys

P = Path.cwd()/'tools/ws63_audio'
sys.path[:0] = [str(P), str(P/'relay_radio')]
sys.path.insert(0,str(Path(__file__).resolve().parent))
import queue_slack
import ingress
import body_direction_ledger as ledger
import source_distribution_evidence as dist
from pcm_session_evidence import tx_credit_checks
from service_timing_evidence import irq_cost_integrity
from relay_quality import A, PINS, SERIAL, need, pinned

DUE = 'control-relay-due-g305-20261217-r1'
IDLE = 'control-relay-idle-g305-20261229-r1'
IDLE_SUMS = 'd8f4ceeea813c978b7bd9862acba46fae0fdc86558e260f42722db19d193f18b'
DUE_SUMS = 'bbf46da688dcb0f0260493eecf8c7780ee6cf508602328194e23963054142827'
# node 1 = G, node 2 = T. Distinct build contracts, not CLAIM/CURSOR.
BUILD = {
    'due': ('d0c8f288c77de1aabca9118886735a5bcdf7f4cac9a95be9c95b0bef9ea5972e',
            'f85a7e3c0261b902c88892d5759778f77f713444edc06ca0cf3e75492df12849'),
    'idle': ('dc8a46c621daf49755b715b7047bc21b695aecf6cc8c71f72b87eae50686b55c',
             '56bf79a8953ed68d9f36ea54d7d7c7215b6c556fd2c45f9bae44299fdbb3ec39')}
SCOPE = {
    'per_START': 'SOURCE, TX_REJECT, TX part of TRANSPORT, RX and source phases are stream-local.',
    'differenced': 'TX_CUTOFF, PERIODIC and RX part of TRANSPORT accumulate on one parent.',
    'lifetime': 'TX_LEDGER/TX_OUTCOME, RX custody and pre-BODY causes are not per-ticket records.',
    'before_transport': 'Generated minus attempted, reconciled with lifetime TX_OUTCOME.cancelled.',
    'native': 'Both STOPs paused/free; all accepted retired UNCONFIRMED. No air or ACK identity.',
    'timing': 'Actual span is last minus first generation completion. Local 2ms cutoff is a callback subset.',
    'bounds': 'Latest stream prefixes. IRQ and task away can overlap. Null means unknown.',
    'observed_bracket_us': 'Bounds on outer IRQ only inside measured part of last nonlate to first late. Uncovered wall time is separate.',
    'direction': 'Compare by START ordinal only. Lifetime causes are not per-window assignments.',
    'identity': 'same_first_packet_pair=false remains a failed pairing. Counts never repair packet identity.'}


def source_contract(path, m):
    # Only the audited counter paths. The surrounding translation units differ.
    from hashlib import sha256
    def source(file):
        key = 'source/'+file
        return pinned(path/key, m['files'][key]['sha256'])
    def block(raw, start, end):
        need(raw.count(start) == 1, 'ambiguous source block')
        i = raw.index(start)
        return raw[i:raw.index(end,i)+len(end)]
    family = queue_slack.split_family(m)
    if family:
        pins = queue_slack.SPLIT_PINS[family]
        need(m['pcm_source_slack_version'] == 3 and all(sha256(source(k)).hexdigest() == h
             for k,h in pins.items()), 'mixed or unknown '+family.upper()+' producer')
    tx = block(source('platform/ws63_native_tx.c'),
               b'static __attribute__((noinline)) void tx_cutoff_before_copy',
               b'            path.scheduling=(uint8_t)(targeted?2:1);')
    sink = block(source('app/audio_pcm_endpoint.c'), b'    osal_printk("[%s] CONSUMPTION consumed=', b');\n')
    for raw, digest in (
        (source('platform/ws63_service_timing.c'), queue_slack.timing_digest(m, source)),
        (source('core/audio_core.c'), pins['core/audio_core.c'] if family else
         '49b0bf805df80114534a4e8a5f908e756e9dd9f3a5d9df8365dcba846be079b2'),
        (tx, '9b5a5aeee461af5106f33c732794bcd2916e90d827acad5c361cf688ac3b7b5f'),
        (sink, 'a8fc991da8db445b2ac9f5d6df0f18ccb72d4689307caa74ab92d248ddef9995')):
        need(sha256(raw).hexdigest() == digest, 'unreviewed clock, cutoff or consumption code')


MEMORY_LINE = b'APP|[SYS INFO] mem: used:65592, free:107820; log: drop/all[0/0], at_recv 0.\r\n'


def held_prefix(meta, raw):
    """Supplemental only. The same campaign_boot_epoch checks still apply."""
    events = meta['reset_events']
    need(meta['reset_boundary_version'] == 1 and len(events) == 2 and
         {x['serial'] for x in events} == set(SERIAL) and events[0]['finished_s'] <= events[1]['started_s'] and
         events[0]['uart_before'] == dict.fromkeys(SERIAL,0), 'reset sequence')
    for e in events:
        s = e['serial']
        b = meta['reset_boundaries'][s]
        data = raw[s+'.uart.bin']
        n = meta['reset_offsets'][s]
        need(type(n) is int and 0 <= n < len(data) and n == b['offset'] == e['uart_before'][s] and
             data[:n] in (b'',MEMORY_LINE) and data[n:].startswith(b'boot.\r\n') and
             data.count(b'boot.\r\n') == data.count(b'[AUDIOPCM] BOOT') == data.count(b'[AUDIOCTRL] BOOT') == 1,
             'unexpected pre-reset bytes or extra boot')
        for k in SERIAL:
            need(0 <= e['uart_before'][k] <= b['uart_offsets'][k] <= e['uart_after'][k] <= len(raw[k+'.uart.bin'])
                 and events[0]['uart_after'][k] <= events[1]['uart_before'][k], 'reset UART offsets')


def load(name, seal, g, builds_sha, *, memory_prefix=False):
    need(name == Path(name).name and name.startswith('control-') and g in SERIAL, 'campaign identity')
    root = A/name
    lines = pinned(root/'SHA256SUMS', seal).decode().splitlines()
    files = ('campaign.json', 'control-result.json', *(s+'.uart.bin' for s in SERIAL))
    if memory_prefix:
        files += tuple(s+'.reset.log' for s in SERIAL)
    raw, pins = {}, {}
    for file in files:
        matches = [a for a, sep, b in (line.partition('  ') for line in lines) if sep and b in (file, './'+file)]
        need(len(matches) == 1, 'missing or repeated seal '+file)
        pins[file] = matches[0]
        raw[file] = pinned(root/file, matches[0])
    if name == DUE:
        need(tuple(pins.values()) == PINS[DUE], 'DUE reader pin mismatch')
    meta = json.loads(raw['campaign.json'], object_pairs_hook=ledger.unique_object)
    if memory_prefix:
        held_prefix(meta,raw)
    expected = meta['expected_boards']
    need(set(expected) == set(SERIAL), 'require the two fixed participants')
    builds = {}
    for node, s in enumerate((g, next(peer for peer in SERIAL if peer != g)), 1):
        m = expected[s]
        path = Path(m['build'])
        sha = builds_sha[node-1]
        need(path.parent == A and path.name.startswith('build-host-relay-')
             and m['node'] == node and m['build_manifest_sha256'] == sha, 'wrong build or role')
        builds[s] = json.loads(pinned(path/'manifest.json', sha), object_pairs_hook=ledger.unique_object)
        family = queue_slack.split_family(builds[s])
        arms = queue_slack.strict_arms()
        if family in arms:
            day = arms[family][1]
            need(name == f'control-relay-{family}-g{g[-3:]}-{day}-r1' and
                 path.name == f'build-host-relay-{family}-node{node}-{day}', 'wrong '+family.upper()+' identity')
        else:
            for kind in queue_slack.SPLIT_PINS:
                need((family == kind) == name.startswith('control-relay-'+kind+'-'), 'wrong '+kind.upper()+' family')
        source_contract(path, builds[s])
        need(m['pcm_secure_experiment'] is True and m['pcm_body_psk4m_version'] == 1 and
             m['pcm_ready_project_version'] == 1 and m['pcm_receive_cache_ms'] == 60 and
             m['pcm_late_complete_version'] == 0 and builds[s]['pcm_tx_clock_fallback_version'] == 1,
             'outside reviewed strict BODY scope')
    original = json.loads(raw['control-result.json'], object_pairs_hook=ledger.unique_object)
    replay = ledger.periodic_body_capture(root)
    need(ledger.canonical(replay) == ledger.canonical(original), 'changed control replay')
    need(set(replay['boards']) == set(SERIAL) and replay['configured_channel_pair_matches']
         and replay['live_maps']['observation_pass'] and len(replay['directions']) == 2
         and {(d['source_node'], d['target_node']) for d in replay['directions']} == {(1,2),(2,1)}
         and all(type(d['same_first_packet_witness']) is bool for d in replay['directions']),
         'unpaired campaign')
    logs = {}
    for s, b in replay['boards'].items():
        need(b['role'] == expected[s]['node']-1 and all(v for k, v in b['checks'].items()
             if k not in ('periodic_chain','formal_delivery')), 'wrong role or missing control witness')
        logs[s], sel = ledger.campaign_boot_epoch(root/(s+'.uart.bin'), root/'campaign.json', b['node']-1)
        uart = raw[s+'.uart.bin']
        need(sel == b['selection'] and sel['uart_sha256'] == pins[s+'.uart.bin'] and
             sel['campaign_sha256'] == pins['campaign.json'] and (sel['reset_offset'] == 0 or memory_prefix is True) and
             not sel['has_failure_or_exception'] and logs[s] == uart[sel['pcm_epoch_offset']:] and
             uart.count(b'[AUDIOPCM] BOOT ') == uart.count(b'[AUDIOCTRL] BOOT ') == 1,
             'not the pinned single boot')
    return replay, expected, builds, logs, pins


def irq_bounds(cost, start, end):
    """Bound IRQ time within the observed part of [start,end), with one saved maximum."""
    if not cost.get('measured', True):
        need(cost.get('cost') is None and cost.get('task') is None, 'unmeasured cost has values')
        return None
    c, m, t = (cost[k] for k in ('cost','maximum','task'))
    irq_cost_integrity(c, m, t)
    a, b = c['begin_us'], c['end_us']
    w = dict(begin_us=a, end_us=b, outer_IRQ_us=c['total_us'], task_away_us=t['away_us'],
             maximum_IRQ=m, maximum_task=t)
    res = dist.residency_bounds(dict(cost_measured=True, cost_window=w))
    need(res['available'], 'inconsistent IRQ/task bounds')
    out = dict(total_irq_us=c['total_us'], total_away_us=t['away_us'],
               irq_and_away_us=res['intersection_us'], irq_or_away_us=res['union_us'],
               observed_bracket_us=None, outside_window_us=None)
    if start is not None:
        need(start < end, 'invalid crossing bracket')
        lo, hi = max(a, start), min(b, end)
        width = max(0, hi-lo)
        saved = max(0, min(hi, m['end_us']) - max(lo, m['begin_us']))
        out.update(outside_window_us=end-start-width,
                   observed_bracket_us=[max(saved, c['total_us']-(b-a-width)),
                                        min(width, saved+res['unsaved_IRQ_us'])] if width else None)
    return out


def tx_prefix(t, expiry, cutoff):
    """Second stream bounded prefixes. First late uses the immutable assigned cutoff."""
    path = dist.critical_path(t)
    need(path['observation_pass'], 'bad source/receipt prefix')
    jobs = {q['ticket']:q for q in path['records']}
    exp = {q['ticket']:q for q in expiry['samples']}
    costs = [*t['irq_cost']['records'], *t['rejected_tx_cost']['records']]
    table = {q['ticket']:q for q in costs}
    samples = []
    need(len(table) == len(costs), 'duplicate cost ticket')
    for q in t['receipt']['samples']:
        r = q['record']
        k = r['ticket']
        need(k in table, 'missing cost or repeated receipt')
        cost = table.pop(k)
        if cost.get('measured', True):
            for key in ('cost', 'maximum', 'task'):
                c = cost[key]
                need((c['parent'],c['generation'],c['ticket'],c['irq']) ==
                     (r['parent'],r['stream'],k,0), 'crossed IRQ identity')
            need(r['after_us'] <= cost['cost']['begin_us'] <= r['observed_us'] <= cost['cost']['end_us'],
                 'cost outside receipt')
        limit = r['cutoff_us'] if r['assigned'] else None
        sample = dict(ticket=k, result=r['result'], cutoff_us=limit, first_late=None,
                      bracket_vs_cutoff_us=None, due_to_generated_us=None, generated_to_service_us=None,
                      generated_to_cutoff_us=None, longest_irq_vs_cutoff_us=None)
        if k in jobs:
            a, b = jobs[k]['intervals'][:2]
            need(a['begin'] == 'due' and a['end'] == b['begin'] == 'generation_complete' and
                 b['end'] in ('Host_claim','Host_entry'), 'unexpected service prefix')
            sample.update(due_to_generated_us=a['wall_us'], generated_to_service_us=b['wall_us'],
                          generated_to_cutoff_us=limit-a['end_us'] if limit is not None else None)
        start = end = None
        if r['kind'] and limit is not None:
            reject, = [z['rejection'] for z in t['native_tx_frontier']['samples']
                       if z['rejection']['ticket'] == k]
            generated = reject['generated_us']
            need(0 < generated <= r['before_us'] and
                 sample['generated_to_cutoff_us'] in (None, limit-generated), 'generation witness')
            sample['generated_to_cutoff_us'] = limit-generated
        if k in exp and limit is not None:
            x = exp[k]
            need(x['cutoff_us'] == limit, 'cutoff identity')
            times = dict(x['offsets_us'])
            p, = [p for p in t['tx_prepare']['records'] if p['ticket'] == k and p['kind'] == 1]
            if 'enter_us' in times:
                for key in ('input_enter','input_exit'):
                    times[key] = p['record'][key+'_us']-limit
            stages = ('claim_complete','clock_observed','selection_done','input_enter','input_exit',
                      'enter_us','locked_us','eligible_us','copied_us','published_us')
            names = ('entry','clock','selected','input_enter','input_exit','native_enter','locked',
                     'eligible','after_copy','publication')
            seq = [(name,times[field]) for field,name in zip(stages,names,strict=True) if field in times]
            need(all(a[1] <= b[1] for a,b in zip(seq,seq[1:])), 'nonmonotone saved crossing')
            i = next((i for i,(_,v) in enumerate(seq) if v > 0),None)
            need(i is not None, 'no first crossing for assigned expiry')
            label, late = seq[i]
            sample['first_late'] = label
            if i:
                early = seq[i-1][1]
                sample['bracket_vs_cutoff_us'] = [early,late]
                start, end = early+limit, late+limit
            if cost.get('measured', True) and cost['cost']['total_us']:
                sample['longest_irq_vs_cutoff_us'] = [cost['maximum'][k]-limit for k in ('begin_us','end_us')]
            need(label in cutoff, 'unrecognized first late')
        sample['residence'] = irq_bounds(cost, start, end)
        samples.append(sample)
    need(not table and all(sum(s['first_late'] == k for s in samples) <= n for k,n in cutoff.items()),
         'wrong bounded cost coverage or stage population')
    return dict(samples=samples, source_jobs_outside_receipts=path['unmatched_source'],
                receipts_outside_jobs=path['TX_tickets_outside_source_prefix'])


def admission_irqs(data, b, build, rx):
    """Join the existing sparse RX IRQ windows only on all six local identity fields."""
    from service_timing_evidence import periodic_body_rx_wake_observation
    n = b['formal']['native']['records']['CYCLE_NATIVE'][-1]
    wake = periodic_body_rx_wake_observation(data, build, n['parent'], n['generation'],
                                             n['native_epoch'], b['role'])
    need(wake['observation_pass'] and wake['entry_irq'] == b['timing']['retained_entry_irq'],
         'changed retained RX IRQ witnesses')
    samples = [s for s in rx['samples'] if s['kind'] == 'admission_late']
    for s,w,e in zip(samples, wake['rows'], wake['entry_irq']['rows'], strict=True):
        need(all(s[k] == w['receipt'][k] == e['record'][k] for k in
                 ('parent','generation','epoch','ordinal','group','slot')), 'crossed RX admission')
        gap = w['interpost']['bounds']
        window = e['window']
        s['irq_observation'] = None
        if gap:
            s['irq_observation'] = dict(scope='publication_to_reserve', covered_us=gap['publication_to_reserve_us'],
                tracked_irq_us=gap['tracked_irq_us'], marginal_us=gap['outer']['publication_to_reserve_us'])
        if window:
            need(not gap, 'overlapping RX scopes')
            s['irq_observation'] = dict(scope='publication_to_'+{
                'reservation_to_entry':'entry','previous_entry_to_exit':'previous_exit'}[e['scope']],
                **{k:window[k] for k in ('covered_us','tracked_irq_us','marginal_us')})
    return wake


def board_summary(data, b, build, policy):
    local = ledger.read_board(data, b)
    local.update(timing_counts(data,b,build,policy,local['stops'][0]['parent'],local['outcomes']['unconfirmed']))
    return local


def timing_counts(data, b, build, policy, parent, unconfirmed):
    local = {}
    f, t = b['formal'], b['timing']
    expiry = dist.tx_expiry_observation(f, t)
    cutoff = dist.tx_cutoff_observation(data, build, f, t, expiry)
    irq = dist.irq_custody(data, build)
    rx = dist.rx_expiry_observation(data, f, t)
    wake = admission_irqs(data, b, build, rx) if rx['observation_pass'] else None
    credit = tx_credit_checks(data)
    need(credit['pass'] and irq['selected'] and all(x['observation_pass'] for x in
         (expiry, cutoff, irq, f['source_distribution'])), 'incomplete lifetime or first-late evidence')
    native, = credit['ledgers']
    need(native['generation'] == parent and
         native['submitted'] == native['programmed'] == native['returned'] ==
         native['collected'] == unconfirmed, 'incomplete retirement')
    queue = queue_slack.audit(data, build, f, t, native)
    if queue is not None:
        local['queue_slack'] = queue
    observation = ingress.audit(data, b, build, wake=wake)
    if observation is not None:
        local['ingress'] = observation
    frontiers = [ledger.first_late_sample(s, n, x['selection_freshness_late'], split_clock=True)
                 for s,n,x in zip(f['stopped_tx_reject_archive']['records'],
                                  cutoff['cycles'], expiry['cycles'], strict=True)]
    need(len(frontiers) == 2 and frontiers[-1]['selected_cross_checked'], 'last assignment not witnessed')
    prefix = tx_prefix(t, expiry, frontiers[-1]['first_late'])
    local.update(timing_policy=policy, duration_ms=f['declared_source_duration_ms'],
                 native={k:native[k] for k in ('submitted','programmed','returned','collected',
                                               'cancelled','expired','free','queued','inflight','done')},
                 first_late=frontiers, last_stream=prefix, timer_lifetime=irq,
                 rx_saved=rx if rx['observation_pass'] else dict(available=False, errors=rx['errors']))
    return local


def phases(distribution, segment):
    row = distribution['records'][segment['index']]
    b = row['budget']
    need(b['generation'] == segment['tx_generation'] and b['jobs'] == segment['counts']['generated'] and
         b['jobs'] == b['complete']+b['partial'], 'source population')
    result = {}
    for key, p in zip(dist.PHASES, row['phases'], strict=True):
        bins = [p['b'+str(i)] for i in range(len(dist.BINS))]
        need(sum(bins) == p['count'] == b['complete'], 'phase population')
        result[key] = dict(count=p['count'], max_us=p['max_us'], sum_us=p['sum_us'],
                           ge_1ms=sum(bins[4:]), ge_2ms=sum(bins[5:]), ge_4ms=sum(bins[6:]))
    return dict(complete=b['complete'], partial=b['partial'], wall=result)


def ordinal(s, peer, logs, boards, local, e):
    """Aggregate ordinal counts, retaining any failed first-packet comparison explicitly.

    The original direction() requires an older CLOCK_SAMPLE source. segment()
    is reusable with the reviewed DUE/IDLE source_contract and a separate
    lifetime reconciliation including the receiver's independent clock ledger.
    """
    pipeline = ledger.periodic_pipeline(logs[peer],logs[s],parent=local[peer]['stops'][0]['parent'],
        peer_parent=local[s]['stops'][0]['parent'], last_good_version=e[peer]['pcm_rx_last_good_version'])
    need(pipeline['observation_pass'], 'unresolved custody or lifetime')
    segments = [ledger.segment(boards[s]['formal'],boards[peer]['formal'],i) for i in (0,1)]
    for i, row in enumerate(segments):
        row['after_expiry'] = local[peer]['expiry']['windows'][i]
    total = {k:sum(row['counts'][k] for row in segments) for k in segments[0]['counts']}
    c = pipeline['counts']
    need(all(total[k] == c[m] for k,m in (
        ('native_accepted','peer_native_programmed'), ('mapped','RX_mapped'),
        ('clock_reject','RX_clock_rejected'), ('r1_reject','Host_admission_late'),
        ('dispatch_late','Host_dispatch_late'), ('formal','formal_valid'))), 'lifetime discrepancy')
    gates = 'foreign prestart stopped faulted stale invalid'
    rx = ledger._row(logs[peer], 'RX_SERVICE','seen pushed push_failed irq '+gates,'PCM')
    radio = ledger._row(logs[peer], 'RX_RADIO_DELIVERY','dropped irq','PCM')
    custody = ledger._row(logs[peer], 'RX_CUSTODY','delivered irq','PCM')
    need(rx and radio and custody and rx['irq'] == radio['irq'] == radio['dropped'] == custody['irq'] == 0
         and all(0 <= rx[k] < 2**32-1 for k in gates.split())
         and rx['seen'] == custody['delivered'] == total['pushes']+c['before_BODY_UNCLASSIFIED']
         and sum(rx[k] for k in gates.split()) == c['before_BODY_UNCLASSIFIED']
         and rx['pushed'] == total['dispatches'] and rx['pushed']+rx['push_failed'] == total['pushes'],
         'service gate discrepancy')
    need(local[s]['outcomes'] == dict(completed=0,unconfirmed=total['native_accepted'],
         expired=total['tx_expired'],cancelled=total['before_transport'],
         failed=total['tx_busy']+total['tx_other']), 'TX outcomes')
    return dict(segments=segments,totals=total,lifetime_custody=c,
                before_BODY_gates={k:rx[k] for k in gates.split()})


def review(name=DUE, seal=DUE_SUMS, *, g='23121305', builds_sha=None):
    approved = {DUE:(DUE_SUMS,BUILD['due']), IDLE:(IDLE_SUMS,BUILD['idle'])}
    if name in approved:
        pin, manifests = approved[name]
        need(seal == pin and g == '23121305' and builds_sha is None, 'changed archived profile')
        builds_sha = manifests
    need(builds_sha and len(builds_sha) == 2, 'two explicit image manifest pins required')
    r, e, m, logs, pins = load(name, seal, g, builds_sha)
    boards = r['boards']
    local = {s:board_summary(logs[s], b, m[s], e[s]['pcm_service_timing_policy'])
             for s,b in boards.items()}
    directions = {}
    for s, peer in (SERIAL, SERIAL[::-1]):
        d = ordinal(s, peer, logs, boards, local, e)
        w, = [w for w in r['directions'] if w['source_node'] == boards[s]['node']]
        d['same_first_packet_witness'] = w['same_first_packet_witness']
        d['first'] = {side:{k:w[side][k] for k in ('frame','counter')} if w[side] else None
                      for side in ('source_first','target_first')}
        d['tx_role'], d['rx_role'] = ('GT'[boards[k]['role']] for k in (s,peer))
        d['tx_expiry_total_by_stage'] = {}
        for i, row in enumerate(d['segments']):
            f = local[s]['first_late'][i]
            stop = local[s]['stops'][i]
            c = row['counts']
            need(f['generation'] == stop['generation'] == row['tx_generation'] and
                 c['tx_expired'] == f['expired'] and stop['native_free'] == stop['public_credits'] == 2,
                 'unbound source STOP')
            row['tx_first_late'] = f['first_late']
            row['source_jobs'] = phases(boards[s]['formal']['source_distribution'], row)
            row['return_over_target'] = boards[peer]['formal']['timing']['streams'][i]['rx']['return_over_target']
            for key,n in f['first_late'].items():
                a = d['tx_expiry_total_by_stage']
                a[key] = a.get(key,0)+n
        directions[s+'-to-'+peer] = d
    return dict(version=2, campaign=name, seal=seal, same_first_packet_pair=all(
                d['same_first_packet_witness'] for d in directions.values()), input_pins=pins, control_sha256=pins['control-result.json'],
                original={k:r[k] for k in ('pass','periodic_chain_observed',
                                           'periodic_restart_lifecycle_observed','full_acceptance')},
                boards=local, directions=directions, per_frame_attribution=False,
                RF_proven=False, full_acceptance=False, scope=SCOPE)


def contrast(old,new):
    # Keep the original serial-keyed trees. Match only totals and START ordinals by role.
    def index(report):
        boards = {'GT'[b['role']]:b for b in report['boards'].values()}
        keys = {v['tx_role']+'-to-'+v['rx_role']:k for k,v in report['directions'].items()}
        need(set(boards) == {'G','T'} and set(keys) == {'G-to-T','T-to-G'}, 'incomplete role pair')
        return dict(boards=boards,control_sha256=report['control_sha256'],
                    directions={k:report['directions'][v] for k,v in keys.items()}), keys
    a, src = index(old)
    b, dst = index(new)
    need(all(old['boards'][s]['uart_sha256'] != new['boards'][s]['uart_sha256'] for s in SERIAL),
         'same serial repeated UART')
    result = ledger.contrast(a,b)
    result.update(reference=old, candidate=new, role_to_reference=src, role_to_candidate=dst)
    delta = {}
    for key, d in a['directions'].items():
        paired = zip(d['segments'],b['directions'][key]['segments'], strict=True)
        delta[key] = [dict(index=a['index'], source_span_us=b['source_span_us']-a['source_span_us'],
                           **{k:{p:b[k][p]-x for p,x in a[k].items()} for k in ('counts','tx_first_late')})
                      for a,b in paired]
    return dict(result, candidate_minus_reference_by_START=delta)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    which = parser.add_mutually_exclusive_group()
    which.add_argument('--idle', nargs=2, metavar=('IDLE_FOLDER','SHA256_OF_SHA256SUMS'))
    which.add_argument('--candidate', nargs=5,
                       metavar=('SEALED_FOLDER','SUMS_SHA','G_SERIAL','G_MANIFEST_SHA','T_MANIFEST_SHA'))
    parser.add_argument('--reference', choices=('due','idle'),default='due')
    args = parser.parse_args()
    baseline = review(IDLE, IDLE_SUMS) if args.reference == 'idle' else review()
    if args.idle:
        need(tuple(args.idle) == (IDLE,IDLE_SUMS), 'only sealed IDLE accepted')
        baseline = contrast(baseline,review(*args.idle))
    if args.candidate:
        name, seal, g, *pins = args.candidate
        baseline = contrast(baseline,review(name,seal,g=g,builds_sha=pins))
    print(json.dumps(baseline, sort_keys=True, indent=2, allow_nan=False))
