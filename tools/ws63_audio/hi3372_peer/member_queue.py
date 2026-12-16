"""Optional MQ01 observations on the same parked G member history.

Never auto-detect a profile. The caller must pin the image, layout, raw records
and binding of one window before calling. Neither the old counters nor any
media/credit verdict depend on these diagnostics.
"""
import hashlib
import struct

import member_history as h

PREFIX = h.HEADER.size + h.STRIDE*h.LIMIT
HEADER = struct.Struct('<4sI')
READ = struct.Struct('<H6B4I')
NAMES = ('heads', 'depth', 'stage', 'group_seen', 'member_seen', 'bn', 'within',
         'base', 'offset', 'psn', 'target')
LIMIT = 8
SIZE = PREFIX + HEADER.size + 2*LIMIT*READ.size


def _host(binding, group, lead, fg, first, handoff, dispatch):
    """The A4 bitmap supplies a set, not the order of later Controller arrivals.

    dispatch.first_psn is a *miss* field. Host event 9 is independent.
    """
    n = fg['accepted']
    if type(n) is not int or not 1 <= n <= 300 or not all((first,handoff,dispatch)):
        return False
    identity = dict(generation=binding['g_generation'], conn=1, set=8, slot=0, member=0xa2)
    if any(type(r.get(k)) is not int or r[k] != v
           for r in (first,handoff,dispatch) for k,v in identity.items()):
        return False
    if not (handoff['group_handle'] == dispatch['group_handle'] == 0 and
            lead['complete'] is True and lead['due']-lead['begin'] == 400000 and
            lead['due'] == fg['source_begin'] <= first['observed_us'] <= fg['source_end'] and
            any(r['valid'] is True and r['accepted'] == 1 and r['header'] == 0
                and first['observed_us'] <= r['begin_us'] for r in group['points'])):
        return False
    seq = list(range(n))
    return (first['complete_vector'] is True and first['psn_matches_ramp'] is True and
            first['psn'] == first['ramp_index'] == first['pb'] == first['ts'] == 0 and
            first['length'] == 329 and first['dli_extent'] == 324 and first['sdu_field'] == 320 and
            first['returned'] == 1 and not any(first[k] for k in
            ('truncated','transport_return','irq','unowned','foreign','short_id')) and
            all(handoff['checks'][k] is True for k in
                ('bound','clean','sdk_nonempty','entered_matches_sdk','all_returned_ok')) and
            n == handoff['seen'] == handoff['entered_count'] == handoff['returned_count'] and
            not any(handoff[k] for k in ('late','first_error_rc','returned_error','not_returned')) and
            dispatch['comparable'] is True and n == dispatch['host_calls'] == dispatch['hci_calls'] and
            not any(dispatch[k] for k in ('missed','returned_without_a4','irq','overflow','conflict',
                                          'malformed','foreign','duplicates')) and
            seq == fg['tx_indices'] == dispatch['host'] == dispatch['hci'] == dispatch['returned']
            == handoff['entered'] == handoff['returned_ok'])


def _issue(p, a, b, base):
    if not p['statistics_valid']:
        return p['statistics_issue']
    begin = p['begin_us']
    due = base if begin < base else base + (1+(begin-base)//10000)*10000
    if due-begin < 2000 or not 0 < p['end_us']-begin < 2000:
        return 'duration'
    if a != b:
        return 'different queue reads'
    c = p['first']
    if not (c['starts']-c['code9'] in (0,1) and c['code9'] == c['event'] and
            a['heads'] <= c['starts']):
        return 'unresolved START or counter epoch'
    if a['member_seen'] > 1 or a['group_seen'] > 1:
        return 'unknown flags'
    if not (p['accepted'] and a['member_seen'] and a['group_seen']):
        expected = 1
    elif a['bn'] == a['within'] == 1:
        expected = 3
    else:
        expected = 2
    if (a['stage'] != expected or (expected == 1 and (a['bn'] or a['within'])) or
            (expected < 3 and any(a[k] for k in ('base','offset','psn','target')))):
        return 'inconsistent gate'
    return None


def _interval(prev, row, p):
    d = p['delta']
    if prev['issue'] or row['issue'] or not d:
        return 'unusable endpoint or changed window'
    if not (p['event_advance'] == d['starts'] == d['code9'] == d['clean']+d['bit0']+d['other']
            and not (d['code67'] or d['removed'] or d['code8'] or d['insert_failed'])):
        return 'event accounting gap'
    dh = row['first']['heads']-prev['last']['heads']
    if not 0 <= dh <= d['starts']:
        return 'ambiguous edge, wrap or reset'
    row['nonempty_head_delta'] = dh
    return None


def _first(points):
    """Only corroborate the initial candidate across adjacent, stable points.

    Zero submissions, then two points with a stable base and different targets
    must all be on the same accounting window. Never interpolate a gap.
    """
    i = next((k for k,p in enumerate(points) if p['accepted']), None)
    if not i or i+1 >= len(points):
        return None
    a, b = points[i:i+2]
    if (a['interval_issue'] or b['interval_issue'] or
            any(pre['first'][k] for pre in points[:i] if not pre['issue']
                for k in ('heads','depth','group_seen','member_seen')) or
            a['candidate'] is None or a['candidate'] != b['candidate'] or
            b['accepted'] <= a['accepted'] or b['first']['target'] <= a['first']['target']):
        return None
    fixed = ('base','offset','psn')
    if any(any(p['first'][k] != a['first'][k] for k in fixed) for p in points
           if not p['issue'] and p['first']['stage'] == 3):
        return None
    return a['candidate']


def first_head_limit(history, queue, selectors):
    """CDC1 only. Independent of T, RF fitting and the crossed MQ01 point 5.

    Under serial visibility, let a be a zero read in group x, b a one read
    in group x+1. Even if b precedes that group's traversal there are only
    starts-(x+1) remaining opportunities before the closed counters at c.
    Saturating every opportunity excludes x+1 as the *first* increment.
    This is before DONE filtering. A nonempty list does not identify a packet.
    """
    if not (history['bound'] and queue['version']==1 and
            history['generation']==queue['generation'] and
            len(history['points'])==history['used']>=LIMIT and len(queue['points'])==LIMIT):
        raise ValueError('unbound MQ01 history')
    a,b = (next((r for r in selectors if r['slot']==i),None) for i in (5,6))
    h,c = history['points'][6],queue['points'][6]
    if not (a and b and a['valid'] and b['valid'] and a['first']==a['last'] and b['first']==b['last']
            and h['statistics_valid'] and h['point']==c['point']==6 and not c['issue']
            and h['first']==h['last'] and c['first']==c['last']
            and 0<a['begin_us']<a['end_us']<b['begin_us']<b['end_us']<h['begin_us']<h['end_us']
            and a['accepted']==1 and b['accepted']==2 and h['accepted']==c['accepted']>=2):
        raise ValueError('unusable individual head reads')
    u,v,w = a['first'],b['first'],h['first']
    x,y,end = u['event'],v['event'],w['starts']
    total = c['first']['heads']
    if not (u['heads']==0 and v['heads']==1 and x+1==y and y<end<65536 and
            end==w['code9']==w['event']==c['event']==w['clean']+w['other']+w['bit0']
            and not any(w[k] for k in ('code67','removed','code8','insert_failed'))
            and 1<=total<=end-x):
        raise ValueError('incompatible cumulative counts')
    return dict(zero_event=x,one_event=y,closed_before=end,remaining_reads=total-1,
                remaining_starts=end-y,first_if_serial=x if total-1==end-y else None,
                interval_issue=c['interval_issue'], actual_txpd=None,actual_transmission=None,
                scope='Assumes ordered START from zero, no reset, carry or other writer, at most one increment per group.')


def member_queue(raw, binding, group, lead, fg, first, handoff, dispatch, *, version):
    """Return unchanged history plus separate local evidence. v0 has no suffix."""
    if type(version) is not int or version not in (0,1) or len(raw) != (SIZE if version else PREFIX):
        raise ValueError('member queue layout or extent')
    history = h.member_history(raw[:PREFIX],binding,group,lead,fg)
    if not version:
        return history, None
    tag, gen = HEADER.unpack_from(raw, PREFIX)
    n = min(LIMIT,history['used'])
    off = PREFIX+HEADER.size
    if (tag != b'MQ01' or not gen or history['generation'] != gen or
            any(raw[off+2*n*READ.size:])):
        raise ValueError('member queue tag, generation or unused tail')
    host = bool(history['bound'] and _host(binding,group,lead,fg,first,handoff,dispatch))
    points = []
    for i,p in enumerate(history['points'][:n]):
        a,b = (dict(zip(NAMES, READ.unpack_from(raw,off+(2*i+j)*READ.size),strict=True)) for j in (0,1))
        issue = _issue(p,a,b,lead['due'])
        row = dict(point=i, event=p['first']['event'], accepted=p['accepted'], first=a, last=b,
                   issue=issue, nonempty_head_delta=None, candidate=None)
        row['interval_issue'] = _interval(points[-1],row,p) if i else 'baseline only'
        if (not issue and host and a['stage'] == 3 and a['psn'] == 0 and
                first['observed_us'] <= p['begin_us'] and a['base'] >= a['offset']):
            target0 = a['base']-a['offset']
            # BN=1, no PSN or event wrap. Latest can lag the Host.
            if 0 <= a['target']-target0 < p['accepted']:
                row['candidate'] = target0
        points.append(row)
    return history, dict(version=1,sha256=hashlib.sha256(raw).hexdigest(),generation=gen,
                         host_prefix=host,points=points,first_target_candidate=_first(points),
                         txpd_sn=None,txpd_deadline=None,
                         scope='Local only. +178 counts a nonempty list before DONE filtering. '
                               '+369 is instantaneous. No packet selection, deadline, ACK, '
                               'RF identity, MIC classification or delivery inference.')
