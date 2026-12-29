"""D8. One first-maximum ACTIVE cross-post late push per START, after ingress checks."""
from bisect import bisect_right
import re

from queue_slack import UINT

FIELDS = {
    'SELECT': 'parent slot stream epoch n max_us result',
    'TIME': 'slot group queued check edge reason take parsed complete projected target decision',
    'ID': 'slot stage notify_token notify_post take_token take_post',
    'PRIOR': 'slot entered exit before age reserve next_enter at mark total used overflow history_overflow',
    'NEXT': 'slot i at mark stage',
    'TICKET': 'slot post parent stream index ticket matches',
    'SUBMIT': 'slot ticket edge intended assigned target cutoff selected stage result',
}
LONG = set('group queued check take parsed complete projected target decision entered exit before reserve next_enter at intended target cutoff selected'.split())
U64 = rb'(0|[1-9][0-9]{0,19})'
PATTERNS = {tag: re.compile(rb'\[AUDIOPCM\] RX_'+(b'PRIOR_' if tag in ('TICKET','SUBMIT') else b'CROSS_')+tag.encode()+b' version=1 '+
    b' '.join(key.encode()+b'='+(rb'(0|-[1-9]|-1[0-5])' if key=='result' and tag=='SUBMIT' else rb'(0|-7|-11|-12|-13)' if key=='result' else U64 if key in LONG else UINT)
              for key in names.split())+rb' irq=0\r?\n') for tag,names in FIELDS.items()}
IDENTITY = ('parent','slot','stream','epoch')
REASONS = (None, 'held_due','held_soon','sink_due','no_hint','past_hint','sink_soon')


def check(ok, message):
    if not ok:
        raise ValueError('RX_CROSS '+message)


def records(data, slot, start):
    pos = start
    def read(tag):
        nonlocal pos
        m = PATTERNS[tag].match(data,pos)
        check(m, tag+' missing, malformed or out of order')
        pos = m.end()
        row = dict(zip(FIELDS[tag].split(),map(int,m.groups()),strict=True))
        check(row['slot']==slot and all(v < 1 << (64 if k in LONG else 32) for k,v in row.items()),
              tag+' slot or field width')
        return row
    s = read('SELECT')
    t = d = p = None
    points = []
    if s['n']:
        t,d = read('TIME'),read('ID')
        if not s['result']:
            p = read('PRIOR')
            check(p['used']<=6, 'point capacity')
            k=p['tx']=read('TICKET')
            check(k['post']==d['notify_post'] and k['matches']<=2, 'previous source post')
            if not k['ticket']:
                check(not any(k[n] for n in ('matches','parent','stream','index')), 'unowned source')
                k['evidence']='no_ticket_mark'
            else:
                check(k['parent'] and k['stream'], 'unbound source')
                k['evidence']='unmatched'
            if k['matches']==1:
                x=k['submit']=read('SUBMIT')
                check(k['ticket']==x['ticket'] and x['edge']<=2 and x['assigned']<=1 and
                      x['stage']<=3 and min(x['intended'],x['target'])>=0 and
                      max(x['intended'],x['target'])<2**39 and (x['edge'] or not x['intended']),
                      'previous submission identity')
                if x['stage']<2:
                    check(not x['selected'] and not x['assigned'], 'selection before clock')
                else:
                    check(p['entered']<=x['selected']<=p['exit'], 'selection outside previous post')
                if not x['assigned']:
                    check(not x['target'] and not x['cutoff'], 'target before assignment')
                if x['stage']==3:
                    check(x['assigned'] and x['selected']<=x['cutoff'] and
                          (not x['edge'] or x['intended']==x['target']), 'publish eligibility')
                check(x['result'] or x['stage']==3, 'nonpublish success')
                k['evidence']='matched' if (k['stream'],k['parent'])==(s['stream'],s['parent']) else 'other_stream'
            points = [read('NEXT') for _ in range(p['used'])]
    check(data.startswith(b'[AUDIOPCM] RX_FIFO_PHASE ',pos), 'unbound retirement block')
    return s,t,d,p,points


def prior(t,d,p,points,sites):
    q = t['queued']
    check(0 < p['entered'] <= p['at'] == q-p['age'] <= p['before'] <= q <= p['exit'] <=
          p['reserve'] <= p['next_enter'] <= t['take'], 'notification age or callback boundaries')
    check(p['mark'] and p['mark']+p['total'] < 2**32 and p['history_overflow'] in (0,1) and
          p['overflow']==int(p['total']>p['used']) and d['stage'], 'invalid history')
    last = q
    spans = []
    marker = dict(mark=p['mark'],stage=d['stage'],at=p['at'])
    for i,row in enumerate(points):
        check(row['i']==i and row['mark']==marker['mark']+1 and 1<=row['stage']<=sites and
              last<=row['at']<=p['exit'] and (row['at'],row['stage'])!=(p['at'],d['stage']),
              'lost, ambiguous or crossed marker')
        spans.append(dict(stage=marker['stage'],mark=marker['mark'],begin_us=last,end_us=row['at']))
        marker,last = row,row['at']
    if p['history_overflow']:
        # At least one retained mark must prove the omitted tail cannot hide
        # an equal-time notice. Position within the 32-point prefix is unknown.
        check(any(min(6,k)==p['used'] and p['total']>k and p['mark']>=32-k and
                  (k>p['used'] or last>q) for k in range(1,32)), 'impossible history truncation')
    else:
        check(p['total']<=31 and p['used']==min(p['total'],6), 'impossible prefix')
    if not p['overflow']:
        spans.append(dict(stage=marker['stage'],mark=marker['mark'],begin_us=last,end_us=p['exit']))
        last=p['exit']
    if t['check']:
        check(t['check']<=p['exit'] or t['check']>=p['next_enter'], 'barrier in inter-post gap')
    return dict(queued_to_exit_us=p['exit']-q, exit_to_reserve_us=p['reserve']-p['exit'],
                reserve_to_enter_us=p['next_enter']-p['reserve'], enter_to_take_us=t['take']-p['next_enter'],
                intervals=spans, unassigned_tail_us=p['exit']-last)


def marker_bin(stage):
    return {0:0,22:1,9:2,13:3,5:4}.get(stage,5)


def prefix(stream, phase, t, d, p, rows, high, limits):
    """Only an exact first-maximum tie in the saved late prefix can overlap."""
    bins = stream['bins'].copy()
    stages = phase['routes'][1]['late'].copy()
    timing = phase['all'].copy()
    best = None
    for notice,(c,w,e) in zip(stream['notices'],rows,strict=True):
        r = c['record']
        check(all(notice[k]==r[k]==w[k]==e[k] for k in ('parent','generation','epoch','ordinal','slot')),
              'R1 identity')
        bins[bisect_right(limits,notice['wait_us'])]-=1
        timing[2 if not r['projected_us'] or not c['target_us'] else int(r['dequeued_us']<c['target_us'])]-=1
        if notice['route_class']=='cross':
            stages[marker_bin(notice['notify_stage'])]-=1
            if best is None or notice['wait_us']>best[0]['wait_us']:
                best=notice,c,w,e
    check(not best or best[0]['wait_us']<=high, 'maximum below retained cross wait')
    if best and best[0]['wait_us']==high:
        n,c,w,e=best
        r,h=c['record'],c['host_post_context']
        check(n['notify_stage']==d['stage'] and t['group']==n['group']==r['native_base'] and
              all(d[k]==w[k] for k in ('notify_post','notify_token','take_post','take_token')) and
              h['post']==d['take_post'] and h['previous_post']==d['notify_post'] and
              (t['queued'],t['take'],t['parsed'],t['projected'],t['decision'])==
              (r['enqueue_after_us'],r['dequeued_us'],r['preproject_us'],r['projected_us'],c['decision_us']) and
              (not t['target'] or t['target']==c['target_us']), 'R1 first maximum mismatch')
        if p:
            check((p['entered'],p['exit'],p['before'],p['age'],p['reserve'],p['next_enter'])==
                  (e['at_us'],h['previous_exit_us'],r['enqueue_before_us'],n['notify_age_us'],
                   w['reserve_us'],h['host_enter_us']), 'R1 prior interval mismatch')
        return n['slot']
    # The selected peak is additional to all saved R1 slots.
    i = bisect_right(limits,high)
    bins[i]-=1
    stages[marker_bin(d['stage'])]-=1
    timing[2 if not t['target'] else int(t['take']<t['target'])]-=1
    # The FIFO maximum covers all pushes. Reserve space if it cannot
    # refer either to this peak or to any saved admission.
    peak,maximum=stream['peak'],stream['max_us']
    if ((high<maximum or peak[1:]!=[2,d['notify_post'],d['take_post']]) and
            not any(w['raw']==peak and w['wait_us']==maximum for w in stream['notices'])):
        bins[bisect_right(limits,maximum)]-=1
    check(stream['admission_omitted'] and min(bins+stages+timing)>=0 and
          sum(bins[:i+1])>=sum(stages), 'peak exceeds remaining FIFO, stage or timing bins')
    return None


def audit(data, report, stage_version, chain, *, wake):
    """Pass ingress.audit's out after old_turn and fifo_phase, and its verified wake + chain rows."""
    sites={1:22,2:24}.get(stage_version)
    check(type(stage_version) is int and sites, 'stage policy')
    starts=[m.end() for m in re.finditer(rb'^\[AUDIOPCM\] RX_FIRST_BARRIER [a-z_0-9=, ]{1,384}\r?\n',data,re.M)]
    check(len(starts)==2 and len(chain)<=4 and data.count(b'RX_CROSS')<=20, 'retirement bounds')
    saved=[(c,w['receipt'],e['record']) for c,w,e in zip(chain,wake['rows'],wake['entry_irq']['rows'],strict=True)]
    streams=[]
    count=0
    previous=None
    for i,(start,f,b,phase) in enumerate(zip(starts,report['streams'],report['old_turn']['rx'],
                                             report['fifo_phase']['streams'],strict=True)):
        s,t,d,p,points=records(data,i,start)
        count+=1+2*int(t is not None)+int(p is not None)+len(points)
        n,high=s['n'],s['max_us']
        check(all(s[k]==f[k]==b[k]==phase[k] for k in IDENTITY) and s['parent']==report['parent']>0 and
              s['stream']>0 and s['epoch']==i+1 and phase['routes'][1]['cross']==1 and
              n==sum(phase['routes'][1]['late'])<=min(f['active'][1],f['push_late'],65535) and
              high<=f['max_us'], 'identity, cross count or maximum')
        row=dict(select=s,time=t,identity=d,prior=p,next=points,parts=None,r1_slot=None,barrier=None,late_observation=None)
        streams.append(row)
        if not n:
            check(not high and not s['result'], 'empty selection with sample')
            row['status']='no_cross_late'
            continue
        q,take,target=t['queued'],t['take'],t['target']
        check(t['group']<2**39 and 0<q<=take<=t['parsed']<=t['decision'] and high==take-q,
              'group, delay or clock order')
        if target:
            check(t['parsed']<=t['complete']<=t['projected']<=t['decision'] and target<=t['complete'],
                  'late decision without late copy')
        else:
            check(not t['projected'] and not t['complete'], 'partial projection')
        check(d['stage']<=sites and d['notify_token']>=d['notify_post'] and all(0<d['notify_'+k]==d['take_'+k]-1 for k in ('token','post')) and
              (d['stage'] or s['result'] in (-7,-11,-12)), 'notice identity or missing marker')
        check(phase['routes'][1]['late'][marker_bin(d['stage'])] and
              phase['all'][2 if not target else int(take<target)], 'phase or timing absent')
        reason,edge=t['reason'],t['edge']
        if reason:
            check(reason<=6 and edge<3 and q<=t['check']<=take and b['late'][reason-1] and b['edge_late'][edge] and
                  (b['early' if t['check']<target else 'past'] if target else
                   sum(b['late'])>b['early']+b['past']), 'first barrier')
        else:
            check(not edge and not t['check'] and b['rest'], 'missing barrier')
        row['barrier']=REASONS[reason]
        row['late_observation']=('no_fresh_target' if not target else
                                 'at_take' if take>=target else 'after_take')
        row['status']='unknown'
        if p:
            row['parts']=prior(t,d,p,points,sites)
            row['status']='truncated' if p['overflow'] else 'complete'
        if previous:
            check(q>=previous['time']['decision'] and
                  all(d['notify_'+k]>=previous['identity']['take_'+k] for k in ('token','post')),
                  'nonmonotone STARTs')
            if p and previous['prior']:
                a=previous['prior']
                check(p['mark']>a['mark']+a['total'], 'reused mark')
        previous=row
        here=[x for x in saved if x[0]['record']['generation']==f['stream']]
        row['r1_slot']=prefix(f,phase,t,d,p,here,high,report['limits_us'])
    check(data.count(b'RX_CROSS')==count, 'extra or malformed tag')
    check(data.count(b'RX_PRIOR_TICKET')+data.count(b'RX_PRIOR_SUBMIT')==
          sum(1+int('submit' in row['prior']['tx']) for row in streams if row['prior']),
          'extra or malformed TX join')
    check(len(saved)==sum(len(f['notices']) for f in report['streams']), 'unbound R1 sample')
    return dict(version=1,streams=streams,full_acceptance=False,
                scope='First maximum cross-post ACTIVE late FIFO wait per START. Times are local observations. '
                      'Intervals follow the last marker, not CPU attribution. No unsaved marker or RF inference.')
