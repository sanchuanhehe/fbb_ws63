"""Offline retained-member projections. Never infer an ACK, selected TXPD, or delivery."""
from restart_queue import PERIOD, STOP, h
from media_observe import need


def _edge(point, source, instant, accepted, index):
    """Inspect both stable reads at one boundary, even if interval evidence is missing."""
    x, q = point['first_count'], point['first']
    need(not point['issue'] and point['valid'] == 1 and point['generation'] == source['generation']
         and point['stop_epoch'] == STOP[index] and point['accepted'] == accepted
         and x == point['last_count'] and q == point['last'], 'unstable or different owner')
    due = source['source_begin'] + accepted * PERIOD
    need(due == point['due_us'] and due - PERIOD <= point['begin_us'] < point['end_us'] < due,
         'outside accepted source prefix')
    need(q['group_seen'] == q['member_seen'] == q['bn'] == q['within'] == 1 and q['stage'] == 3
         and not any(x[k] for k in ('route','code67','code8','removed','insert_failed')),
         'not the uninterrupted BN1 path')
    event, origin = x['event'], point['counter_origin']
    ticks = (x['window'] - instant) & h.MASK
    need(0 <= event*80 < 1<<29 and ticks < 1<<29 and
         divmod(ticks,80) == (origin,point['window_phase_ticks']) and
         x['scheduled'] == (instant + event*80) & h.MASK and event == origin + x['code9'],
         'absolute member and statistics epochs disagree')
    # A noninitial statistics segment includes the preceding START's END.
    paired = x['code9'] - int(origin != 0)
    delta = x['starts'] - paired
    need(paired == point['paired_ends'] == x['clean']+x['bit0']+x['other'] and
         delta in (0,1) and 0 <= q['heads'] <= x['starts'], 'unaccounted event')
    anchor = q['base'] - q['offset'] - q['psn']
    psn = source['psn_base'] + accepted - 1
    need(anchor >= 0 and point['anchor'] == anchor and point['psn_candidate'] == psn and
         q['target'] == anchor + psn, 'not the latest accepted target')
    first_unseen = event + delta
    return dict(accepted=accepted,psn=psn,read_us=[point['begin_us'],point['end_us']],
                epoch=origin,event=event,starts=x['starts'],ends=x['code9'],paired=paired,
                heads=q['heads'],depth=q['depth'],start_seen=delta,anchor=anchor,
                target=q['target'],target_minus_event=q['target']-event,
                first_unseen_start=first_unseen,unseen_minus_target=first_unseen-q['target'])


def project(window, instant):
    """Keep the original decision. Test a separate, bounded START/END consistency identity."""
    i = window['number'] - 1
    need(i in (0,1) and window['source_issue'] is None and window['accepted'] >= 9 and
         window['issue'] in (None, 'event accounting gap'), 'missing source or invalid observation')
    p, r = window['points']
    a, b = [_edge(point,window,instant,n,i) for point,n in ((p,1),(r,9))]
    need(a['epoch'] == b['epoch'] and p['first_count']['window'] == r['first_count']['window']
         and a['read_us'][1] < b['read_us'][0]
         and all(p['first'][k] == r['first'][k] for k in ('base','offset','psn')),
         'queue anchor or statistics reset inside observation')
    d = {k:r['first_count'][k]-p['first_count'][k] for k in h.RX}
    ds, de = b['starts']-a['starts'], b['ends']-a['ends']
    edge_delta = b['start_seen']-a['start_seen']
    need(min(d.values()) >= 0 and h._subsets(d) and de > 0 and
         de == b['event']-a['event'] == d['clean']+d['bit0']+d['other']
         and ds == b['first_unseen_start']-a['first_unseen_start'] == de+edge_delta
         and 0 <= b['heads']-a['heads'] <= ds and b['target']-a['target'] == 8
         and (window['issue'] is None) == (ds == de), 'unexplained interval')
    # Even without interpreting START counters, the first observation ends within slot 0.
    # Item 9 cannot yet have been generated. A strictly lower event is already in the past.
    return dict(number=i+1,observations=[a,b],original_issue=window['issue'],
                original_classification=window['classification'],delta_starts=ds,delta_ends=de,
                edge_delta=edge_delta,heads_delta=b['heads']-a['heads'],
                target9_past_by_first_read=b['target'] < a['event'],
                first_event_minus_ninth_target=a['event']-b['target'],
                next_index0_projection=a['first_unseen_start'] if ds == 8 else None)


def projection(joint):
    q = joint['restart_queue']
    binding = joint['association']['binding']
    left, right = q['windows']
    need(left['number'] == 1 and right['number'] == 2 and
         left['generation'] == right['generation'] == binding['g_generation'] and
         left['source_end'] < right['source_begin'], 'different member or overlapping START')
    a, b = (project(w,binding['instant']) for w in (left,right))
    p, r = left['points'][0]['first'], right['points'][0]['first']
    need(a['observations'][1]['event'] < b['observations'][0]['event'], 'rewound event')
    same = all(p[k] == r[k] for k in ('base','offset','psn'))
    first, second = a['next_index0_projection'], b['next_index0_projection']
    return dict(original_relation=q['relation'],windows=[a,b],same_sampled_anchor=same,
                source_origin_delta_us=right['source_begin']-left['source_begin'],
                source_psn_delta=right['psn_base']-left['psn_base'],
                unseen_start_delta=None if first is None or second is None else second-first,
                scope='Four G task reads only. A first unseen START is not a submission deadline. '
                      'No inference of continuous counters between reads, expiry, PD selection or RF.')
