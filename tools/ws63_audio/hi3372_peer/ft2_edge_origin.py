"""RS02 paired with the same fixed G member's RS01, offline only.

gap is the second source due time minus the actual first origin, in microseconds.
The caller still verifies absolute source deadlines, B2, member and transport.
"""
from hashlib import sha256
from struct import Struct

import restart_queue as rq
import restart_slots as rs

HEADER = Struct('<IBBBB')
STRIDE = rq.COUNTERS.size + rq.mq.READ.size
SIZE = HEADER.size + 4*STRIDE
MAGIC = 0x32305352
PERIOD = rq.PERIOD
MASK = rq.h.MASK
REASONS = ('unused','stable','owner_before','owner_between','owner_after','current',
           'different','start_edge')
SUMMARY = ('event','scheduled','window','base','offset','psn','target','starts','ends')


def _need(test, why):
    if not test:
        raise ValueError('RS02 '+why)


def _read(raw, used):
    if not used:
        _need(not any(raw), 'data in an unread sample')
        return None
    c,q = rq._read(raw,0)
    # Every attempted sample follows a 300-accept first segment. Unread
    # queue suffixes retain their original BSS zeros.
    stage = (1 if q['group_seen']!=1 or q['member_seen']!=1 else
             2 if q['bn']!=1 or q['within']!=1 else 3)
    _need(q['stage']==stage and (stage>1 or not (q['bn'] or q['within'])) and
          (stage==3 or not any(q[k] for k in ('base','offset','psn','target'))),
          'queue stage or unread suffix')
    c['ends'] = c.pop('code9')
    return c|q


def _next(r, gap):
    """Replay next_slots. Missing time cannot contradict the structural projection."""
    if (r['stage']!=3 or r['psn'] or r['base']<r['offset'] or r['base']>MASK
            or r['route'] or r['insert_failed'] or r['code67'] or r['removed'] or r['code8']
            or r['heads']>r['starts']):
        return None,'queue_or_counters'
    if (max(r[k] for k in ('event','scheduled','window'))>MASK or r['ends']>r['event']
            or ((r['window'] + 80*r['ends'] - r['scheduled']) & MASK)>=80):
        return None,'schedule'
    paired = r['ends'] - int(r['ends']<r['event'])
    edge = r['starts']-paired
    if paired<0 or edge not in (0,1) or r['bit0']+r['other']+r['clean']!=paired:
        return None,'statistics'
    anchor = r['base']-r['offset']
    elapsed = r['event']+edge-anchor
    if r['target']!=anchor+299 or not 299<=elapsed<65535-300:
        return None,'previous_target_or_range'
    if gap is not None and abs(gap-elapsed*PERIOD)>=2*PERIOD:
        return None,'source_gap'
    return elapsed+1,None


def _pair(probe, i, why, gap):
    off = HEADER.size + i*2*STRIDE
    a = _read(probe[off:off+STRIDE],why!=2)
    b = _read(probe[off+STRIDE:off+2*STRIDE],why not in (2,3))
    changed = [k for k in a if a[k]!=b[k]] if b is not None else None
    if why==1:
        _need(not changed,'unstable pair labelled stable')
    elif why in (6,7):
        _need(changed,'equal reads labelled different')
    eligible = None
    if not i and why in (6,7):
        # Exactly one increment at offset 22. The 60-byte format has no padding.
        exact = changed==['starts'] and b['starts']==a['starts']+1
        first = _next(a,gap)[0]
        last = _next(b,gap)[0]
        possible = exact and first is not None and last==first+1
        eligible = None if possible and gap is None else possible
        _need(eligible is None or eligible==(why==7),'inconsistent START edge')
    return dict(a=a,b=b,reason=why,reason_name=REASONS[why],changed=changed,edge_eligible=eligible)


def decode(probe: bytes, slots: bytes, gap: int | None):
    """Return local evidence, never an operation. Contradictory records raise ValueError."""
    _need(isinstance(probe,(bytes,bytearray)) and len(probe)==SIZE==248,'extent')
    _need(gap is None or type(gap) is int and 0<gap<(1<<64)-1-PERIOD,'invalid source gap')
    s = rs.decode(slots)
    status = s['status']
    _need(status==1 or not s['newbase'],'unbound PSN')
    _need(status in (1,5,6) or not s['end_us'],'premature end')
    out = dict(observed=any(probe),attempts=0,reasons=[],pairs=[],summary_from=None,
               cross_pair_equal=None,probe_sha256=sha256(probe).hexdigest(),slots=s,
               gap_us=gap,elapsed_us=None,within_2ms=None,selection_issue=None,
               absolute_deadline_checked=False,reported_bound=status==1,verified=False,
               second_psn=None,issue=s['state'])
    if not out['observed']:
        _need(status in (0,2) and not any(s[k] for k in SUMMARY),'missing reads for active RS01')
        return out
    magic,n,a,b,pad = HEADER.unpack_from(probe)
    _need(magic==MAGIC and not pad and
          ((n==1 and 1<=a<=6 and not b and not any(probe[HEADER.size+2*STRIDE:]))
           or (n==2 and a==7 and 1<=b<=6)),'header or unused pair')
    _need(status in (1,3,4,5,6) and s['gen']==1 and s['member']==0xa2,'wrong RS01 owner')
    # Both origins are nonzero. The lead opens at or after its due time,
    # and the binding begins at or after that opening.
    _need(s['begin_us']>(gap or 0),'begin precedes the possible second origin')
    reasons = [a,b][:n]
    pairs = [_pair(probe,i,why,gap) for i,why in enumerate(reasons)]
    out.update(attempts=n,reasons=reasons,pairs=pairs)
    # Only a pair reaching the second read can publish to RS01. On a
    # second owner rejection at entry or midpoint the first publication stays.
    source = next((i for i in reversed(range(n)) if pairs[i]['b'] is not None),None)
    row = pairs[source]['a'] if source is not None else {}
    _need(all(s[k]==row.get(k,0) for k in SUMMARY),'RS01 sample projection')
    out['summary_from'] = None if source is None else 'a'+str(source)
    final = pairs[-1]
    if n==2 and final['a'] is not None:
        out['cross_pair_equal'] = pairs[0]['b']==final['a']
    if final['reason']!=1 or out['cross_pair_equal'] is False:
        _need(status==3,'unstable or discontinuous read advanced past status 3')
        out['issue'] = final['reason_name'] if final['reason']!=1 else 'between_pairs'
        return out
    _need(status!=3,'stable read stopped before selection')
    psn,issue = _next(row,gap)
    out['selection_issue'] = issue if issue or gap is not None else 'missing_source_gap'
    if status==4:
        _need(issue is not None or gap is None,'valid selection rejected')
        return out
    _need(psn is not None,'impossible selection')
    elapsed = s['end_us']-s['begin_us']
    out.update(elapsed_us=elapsed if elapsed>=0 else None,within_2ms=0<elapsed<2000)
    if status==5:
        # Even if the 2 ms test passed, end >= base + 10 ms can reject.
        # The gap alone gives only a strict lower bound on that deadline.
        _need(not out['within_2ms'] or s['end_us']>(gap or 0)+PERIOD,
              'impossible time rejection')
        return out
    _need(out['within_2ms'] and s['end_us']<(1<<64)-1,'elapsed time beyond the original bracket')
    if status==6:
        return out
    _need(status==1 and s['newbase']==psn,'wrong bound PSN')
    if gap is None:
        out['issue']='missing_source_gap'
    else:
        out.update(verified=True,second_psn=psn,issue=None)
    return out


def on_axis(probe, slots, *, instant, generation, first_begin, second_begin, observed, generated):
    """Check a successful pair against the independent B2 and source clocks.

    A late or absent second source may still leave a useful probe. In that
    case keep decode()'s local evidence separately, never synthesize a PSN.
    """
    clocks = (instant,generation,first_begin,second_begin,observed,generated)
    _need(all(type(v) is int for v in clocks) and 0 <= instant <= MASK and
          generation==1 and 0<first_begin<second_begin<=observed<=generated<second_begin+PERIOD,
          'invalid source or group clocks')
    local=decode(probe,slots,second_begin-first_begin)
    _need(local['verified'],'not locally bound')
    p=rs.project(local['slots'],instant=instant,generation=generation,first_begin=first_begin,
                 second_begin=second_begin,observed=observed,generated=generated)
    _need(p['second_psn']==local['second_psn'] and p['index0_target']==p['anchor']+local['second_psn'],
          'different PSN or target')
    return local | dict(absolute_deadline_checked=True,projection=p)
