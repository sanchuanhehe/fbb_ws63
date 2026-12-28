"""Four RQ01 G task observations from one pinned boot. No acquisition or media verdict."""
from hashlib import sha256
import struct

import tx_handoff_restart as tx
import member_history as h
import member_queue as mq

HEADER = struct.Struct('<II')
POINT = struct.Struct('<QQQIIII')
COUNTERS = struct.Struct('<3I11H2B')   # event, scheduled, window, counters; no history cursor
NAMES = ('event',) + h.NAMES[2:]
STRIDE = POINT.size + 2*(COUNTERS.size + mq.READ.size)
SIZE = HEADER.size + 4*STRIDE
MAGIC = 0x31305152
PERIOD = 10000
# One OPEN, one reverse START, one STOP. Local SOURCE activation has no operation epoch.
STOP = (0, 3)


def _matches(d, **want):
    return all(type(d.get(k)) is type(v) and d[k] == v for k,v in want.items())


def _source(joint, i, *, second_psn=tx.FRAMES):
    """Use the actual G source and both local transport bitmaps even on a later fault."""
    a, g = joint['association'], joint['g']
    b = a['binding']
    gen, instant = b['g_generation'], b['instant']
    ident = dict(generation=gen, conn=1, member=0xa2)
    slot = dict(ident, set=8, slot=0)
    w, src = g['windows'][i], joint['windows'][i]['g_to_t']['source']
    f, lead, methods, edge = (w[k] for k in ('fangge','rx_lead','methods','boundary'))
    if not (type(gen) is int and 0 < gen < 1<<32 and type(instant) is int and 0 <= instant <= h.MASK
            and _matches(b,g_connection=1,g_local_group=0,g_handle=0xa2,external_set=8,label=0,member_slot=0)
            and _matches(a,protected=True,labels=True,t_install=True,b2_queue=True)
            and _matches(joint['binding'],g_member_linked=True,g_paths_installed=True)
            and _matches(g['paths'],generation=gen,connection=1,handle=0xa2,group_handle=0,
                         set=8,label=0,initialized=True,ready=True,conflicts=0)
            and _matches(g['local_ap'],**slot) and _matches(edge['identity'],**slot)
            and _matches(w,number=i+1,prefix='' if i else 'first-')
            and _matches(w['checks'],same_owner=True,start_reply=True)
            and all(_matches(d,**ident) for d in (f,lead,methods))
            and _matches(g['media_clock'],generation=gen,consistent=True)):
        return 'unbound owner, member or START'
    origin, end, n = f['source_begin'], f['source_end'], f['accepted']
    linked = edge['samples']['source_linked']
    if not (lead['complete'] is True and linked['authorized']==1 and
            0 < methods['end_us'] <= linked['observed_us'] <= lead['begin'] and
            lead['begin']+400000 == lead['due'] == origin <= lead['observed'] <= f['first_generated'] and
            origin <= f['first_generated'] <= f['last_generated'] <= end and
            type(n) is int and 0 < n <= f['generated'] <= 300 and f['first_generated'] < origin+PERIOD):
        return 'source clock, lead or count'
    if i:
        prev = g['windows'][0]
        if not (_matches(prev['checks'],stop=True,boundary_state=True) and
                _matches(prev['methods'],**ident,remote_stop=1,stopped=1) and
                prev['fangge']['source_end'] <= prev['boundary']['samples']['peer_stop_exit']['observed_us']
                <= methods['begin_us'] <= methods['end_us']):
            return 'missing preceding STOP'
    else:
        first = g['first_tx_icb']
        pt = joint['installation_points']['points'][2]
        if not (g['checks']['first_tx_handoff'] is True and _matches(first,**slot,psn=0,ramp_index=0,
                complete_vector=True,psn_matches_ramp=True,ts=0,pb=0,returned=1,transport_return=0) and
                _matches(pt,point=2,valid=True,accepted=1,header=0) and
                f['first_generated'] <= first['observed_us'] <= pt['begin_us'] <= pt['end_us'] <= end):
            return 'missing first A4 or installation bracket'
    hand, dispatch = (g['transport'][k] for k in ('tx_handoff','tx_dispatch'))
    ready = [x['windows'][i] for x in (hand,dispatch)]
    ids = f['tx_indices']
    if not (all(_matches(x,**slot,group_handle=0,version=2) for x in (hand,dispatch))
            and _matches(hand['checks'],bound=True,clean=True,entered_matches_sdk=True,all_returned_ok=True)
            and dispatch['comparable'] is True and _matches(src,origin_us=origin,end_us=end,accepted=n,
                    first_us=f['first_generated'],generated=f['generated'],host_hci_a4_match=True) and
            all(_matches(x,psn_base=second_psn*i) for x in [src]+ready) and
            len(ids)==n and ids==sorted(set(ids)) and all(type(k) is int and 0<=k<300 for k in ids)
            and src['sdk_indices']==src['returned_a4_indices']==ids
            and all(ready[0][k]==ids for k in ('sdk_indices','entered_indices','returned_ok_indices'))
            and all(ready[1][k]==ids for k in ('host_indices','hci_indices','returned_indices'))
            and not ready[0]['late_indices'] and not ready[0]['returned_error_indices']):
        return 'SDK, Host, HCI or returned A4 PSN disagreement'
    return dict(gen=gen,instant=instant,origin=origin,end=end,ids=ids,psn=src['psn_base'],
                earliest=f['first_generated'] if i else pt['end_us'])


def _read(raw, off):
    c = dict(zip(NAMES,COUNTERS.unpack_from(raw,off),strict=True))
    q = dict(zip(mq.NAMES,mq.READ.unpack_from(raw,off+COUNTERS.size),strict=True))
    return c, q


def _point(raw, i, j, src):
    off = HEADER.size + (2*i+j)*STRIDE
    begin,end,due,gen,stop,n,valid = POINT.unpack_from(raw,off)
    x,a = _read(raw,off+POINT.size)
    y,b = _read(raw,off+POINT.size+COUNTERS.size+mq.READ.size)
    row = dict(begin_us=begin,end_us=end,due_us=due,generation=gen,stop_epoch=stop,accepted=n,
               valid=valid,first=a,last=b,first_count=x,last_count=y,issue=None,position='unknown',
               anchor=None,psn_candidate=None,target_minus_event=None)
    issue = None
    if not any(raw[off:off+STRIDE]):
        issue = 'not sampled'
    elif isinstance(src,str):
        issue = src
    elif (gen!=src['gen'] or stop!=STOP[i] or n!=(1,9)[j] or
          src['ids'][:n]!=list(range(n)) or due!=src['origin']+n*PERIOD):
        issue = 'wrong generation, STOP, accepted prefix or due'
    elif not (max(due-PERIOD,src['earliest'])<=begin<=due-2000 and
              0<end-begin<2000 and end<due and end<=src['end']):
        issue = 'missing or late observation'
    elif x!=y or a!=b:
        issue = 'changed event, counters or queue'
    elif (x['scheduled']!=((src['instant']+80*x['event']) & h.MASK) or
          not 0<x['window']<=h.MASK or x['route'] not in (0,1,2,3,254) or not h._subsets(x)
          or bool(x['clean_nonempty'])!=bool(x['last_nonzero']) or x['last_nonzero']>0x1fff-4):
        issue = 'schedule, window, route or counters'
    else:
        # +148 marks a fresh statistics interval. Derive its origin from the
        # absolute 80-tick schedule, never from a guessed number of resets.
        ticks = (x['window']-src['instant']) & h.MASK
        epoch, phase = divmod(ticks,80)
        # At a rollover 0x3d990 clears the preceding START before 0x3d9c2
        # counts its END. Only the following ENDs pair to STARTs here.
        local = x['event']-epoch
        paired = local-int(epoch!=0)
        row.update(counter_origin=epoch,window_phase_ticks=phase)
        if (ticks>=1<<29 or x['event']*80>=1<<29 or (not i and epoch) or
                local!=x['code9'] or paired<0 or (epoch and x['code8'])):
            issue = 'statistics origin does not match the absolute event'
        else:
            # Preserve raw E and code9. Only _issue uses the aligned counts.
            row['paired_ends'] = paired
            issue = mq._issue(dict(statistics_valid=True,first=dict(x,event=paired,code9=paired),accepted=n,
                                  begin_us=begin,end_us=end),a,b,src['origin'])
            if not issue and (valid!=1 or a['stage']!=3):
                issue = 'unverified read or no BN=1 publication'
    if not issue:
        # No wrap in this diagnostic. Only infer a candidate within the actual accepted prefix.
        base = a['base']-a['offset']
        anchor = base-a['psn']
        psn = a['target']-anchor
        if (base<0 or a['psn'] not in (0,src['psn']) or a['target']>=1<<31 or
                not src['psn'] <= psn < src['psn']+n):
            issue = 'no current-window PSN candidate'
        else:
            d = a['target']-x['event']
            position = ('already_past' if d<0 else 'future' if d>0 else
                        'start_observed' if x['starts']>paired else 'current')
            row.update(position=position,anchor=anchor,psn_candidate=psn,target_minus_event=d)
    row['issue'] = issue
    return row


def _window(i, points, src):
    p,r = points
    w = dict(number=i+1,points=points,source_issue=src if isinstance(src,str) else None,
             issue=p['issue'] or r['issue'],anchor=None,classification='unknown')
    if not isinstance(src,str):
        w.update(generation=src['gen'],source_begin=src['origin'],source_end=src['end'],
                 psn_base=src['psn'],accepted=len(src['ids']))
    if w['issue']:
        return w
    a,b = p['first'],r['first']
    x,y = p['last_count'],r['first_count']
    d = {k:y[k]-x[k] for k in h.RX+h.EVENTS+('insert_failed',)}
    step = y['event']-x['event']
    # RQ01 is tied to the first and ninth source deadlines, not the 44-point poll cadence.
    if (step<=0 or x['window']!=y['window'] or x['route']!=y['route'] or
            p['counter_origin']!=r['counter_origin'] or
            min(d.values())<0 or not h._subsets(d) or
            not d['clean_nonempty'] and x['last_nonzero']!=y['last_nonzero']):
        w['issue'] = 'counter, window or route discontinuity'
    else:
        w['issue'] = mq._interval(p,r,dict(delta=d,event_advance=step))
    if not w['issue'] and (any(a[k]!=b[k] for k in ('base','offset','psn')) or
                           r['psn_candidate']<=p['psn_candidate']):
        w['issue'] = 'anchor changed or target did not advance'
    if not w['issue']:
        # p ends before the earliest generation of ANY later SDU. E = origin + code9.
        # A target already completed at p cannot be explained by observing r late.
        if b['target']<x['event']:
            kind = 'past_before_earliest_supply'
        elif any(pt['position'] in ('already_past','start_observed') for pt in points):
            kind = 'observed_after_start_only'
        else:
            kind = 'no_past_target_observed'
        w.update(classification=kind,anchor=p['anchor'],first_psn=a['psn'])
    return w


def decode_restart_queue(raw, joint, *, second_psn=tx.FRAMES):
    """Pass exactly one sealed G RQ01 record and its same_member_review.combined() result.

    The caller pins the image, object hashes and boot. All conclusions are local
    projections under BN=1. No Controller selection, drop, ACK or RF inference.
    """
    tx.check_second_psn(second_psn)
    if not isinstance(raw,(bytes,bytearray)) or len(raw)!=SIZE or (
            any(raw) and HEADER.unpack_from(raw)!=(MAGIC,SIZE)):
        raise ValueError('RQ01 layout or extent')
    windows = []
    for i in (0,1):
        try:
            src = _source(joint,i,second_psn=second_psn)
        except (KeyError,IndexError,AttributeError,TypeError):
            src = 'incomplete owner or source evidence'
        windows.append(_window(i,[_point(raw,i,j,src) for j in (0,1)],src))
    a,b = windows
    relation = 'unknown'
    if not (a['issue'] or b['issue']):
        if a['points'][1]['last_count']['event']>=b['points'][0]['first_count']['event']:
            b.update(issue='non-increasing event across START',classification='unknown',anchor=None)
        elif b['first_psn']==second_psn:
            relation = 'new_psn_anchor'
        elif a['anchor']!=b['anchor']:
            relation = 'projection_changed'
        else:
            relation = 'same_projection'
    return dict(version=1,sha256=sha256(raw).hexdigest(),windows=windows,relation=relation,
                scope='Local BN=1 projection at four G task reads. No per-SDU arrival time, '
                      'expiry action, RF, ACK, delivery or lifecycle verdict.')
