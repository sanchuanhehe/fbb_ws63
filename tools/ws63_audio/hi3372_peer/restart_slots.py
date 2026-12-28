"""Offline RS01 evidence for a caller-pinned pair. No device or lifecycle decision."""
from functools import cache
from hashlib import sha256
import struct

import restart_slots_result as result
import retained_schedule as schedule

q, review = result.prior.rq.queue, result.prior.v
ge, need = review.pair.ge, review.need
RECORD = 'restart-slots'
MAGIC = 0x31305352
RECEIPT = struct.Struct('<IHHQQ9IHH')
SIZE = RECEIPT.size
FIELDS = 'magic status newbase begin_us end_us gen member event scheduled window base offset psn target starts ends'.split()
STATUS = ('absent','bound','owner','read','selection','time','binding')
INVALID = result.prior.INVALID + (AttributeError, struct.error)


def decode(raw):
    """Read the exact 64-byte native record. All zero has no binding evidence."""
    need(isinstance(raw,(bytes,bytearray)) and len(raw)==SIZE,'RS01 extent')
    s = dict(zip(FIELDS,RECEIPT.unpack(raw),strict=True))
    need(not any(raw) or s['magic']==MAGIC and 1<=s['status']<len(STATUS),'RS01 header')
    return dict(s, state=STATUS[s['status']], sha256=sha256(raw).hexdigest())


def project(s, *, instant, generation, first_begin, second_begin, observed, generated):
    """Recheck the fields retained by next_slots. No inference from subsequent media."""
    need(s['status']==1 and s['magic']==MAGIC and s['gen']==generation and generation>0 and
         s['member']==0xa2,'unbound RS01 identity')
    need(0<first_begin<second_begin<=(1<<64)-1-q.PERIOD and
         second_begin<=observed<=s['begin_us']<s['end_us']<second_begin+q.PERIOD and
         s['end_us']-s['begin_us']<2000 and (not generated or s['end_us']<=generated),
         'RS01 source or observation time')
    mask = q.h.MASK
    event, ends = s['event'], s['ends']
    need(0<=instant<=mask and max(event,s['window'],s['scheduled'],s['base'])<=mask and
         s['scheduled']==(instant+80*event)&mask,'RS01 B2 schedule')
    ticks = (s['window']-instant)&mask
    epoch, phase = divmod(ticks,80)
    need(event*80<1<<29 and ticks<1<<29 and epoch+ends==event,
         'RS01 absolute event and statistics origin')
    paired = ends-int(ends<event)
    edge = s['starts']-paired
    need(paired>=0 and edge in (0,1),'RS01 unpaired START or END')
    anchor = s['base']-s['offset']
    unseen = event+edge
    need(s['psn']==0 and anchor>=0 and s['target']==anchor+299,'RS01 previous queue or PSN')
    elapsed = unseen-anchor
    gap = second_begin-first_begin
    result.tx.check_second_psn(s['newbase'])
    need(s['newbase']==elapsed+1 and abs(gap-elapsed*q.PERIOD)<2*q.PERIOD,
         'RS01 PSN or elapsed source periods')
    return dict(instant=instant,epoch=epoch,window_phase_ticks=phase,paired_ends=paired,
                start_seen=edge,first_unseen_start=unseen,anchor=anchor,source_delta_us=gap,
                residual_us=gap-elapsed*q.PERIOD,second_psn=s['newbase'],index0_target=unseen+1)


def _bind(fetch, raw, s):
    # These G source clocks and B2 identities are independent of the PSN
    # projection. Do not decode the cumulative transport until they agree.
    a = review.radio(fetch,raw)
    b = a['binding']
    need(all(a[k] for k in ('protected','labels','t_install','b2_queue')) and
         q._matches(b,g_connection=1,g_handle=0xa2,g_local_group=0,external_set=8,label=0,member_slot=0),
         'RS01 B2 member')
    gen = b['g_generation']
    ap = ge.m.local_audio(fetch('local-audio'))
    paths = ge.m.host_path_record(fetch('host-paths'),guarded=True)
    opening = ge.m.native_open_record(fetch('native-open'))
    need(q._matches(ap,generation=gen,conn=1,member=0xa2,set=8,slot=0) and
         q._matches(paths,generation=gen,connection=1,handle=0xa2,group_handle=0,set=8,label=0) and
         q._matches(opening,source=1,sink=2),'RS01 installed paths')
    report = ge.windows_report(fetch,paths,ap,fetch('first-icb'),remote_aps=(1,2))
    first,second = report['windows']
    u,v = first['fangge'],second['fangge']
    lead = second['rx_lead']
    linked = second['boundary']['samples']['source_linked']
    stop = first['boundary']['samples']['peer_stop_exit']['observed_us']
    need(report['assigned'] and first['checks']['source'] and second['checks']['start_reply'] and
         all(q._matches(f,generation=gen,conn=1,member=0xa2) for f in (u,v,lead)) and
         lead['complete'] and linked['authorized']==1 and
         u['source_end']<=stop<=second['methods']['begin_us']<=second['methods']['end_us']<=
         linked['observed_us']<=lead['begin'] and s['end_us']<=v['source_end'],
         'RS01 missing first STOP, lead or member')
    return project(s,instant=b['instant'],generation=gen,first_begin=u['source_begin'],
                   second_begin=v['source_begin'],observed=lead['observed'],generated=v['first_generated'])


def _queue(joint, s, projection):
    # Preserve the RQ01 verdict, including a possible interval accounting gap.
    p = schedule.projection(joint)
    left,right = p['windows']
    before,after = left['observations'][1],right['observations'][0]
    first,last = joint['restart_queue']['windows']
    a,b = (w['points'][0]['first'] for w in (first,last))
    need(before['epoch']<=projection['epoch']<=after['epoch'] and
         (before['epoch']!=projection['epoch'] or first['points'][1]['last_count']['window']==s['window']) and
         (after['epoch']!=projection['epoch'] or last['points'][0]['first_count']['window']==s['window']),
         'RS01/RQ01 statistics window')
    need(before['read_us'][1]<s['begin_us']<s['end_us']<=after['read_us'][0] and
         before['event']<s['event']<=after['event'] and
         after['first_unseen_start']>=projection['first_unseen_start'] and
         all(a[k]==s[k] for k in ('base','offset','psn')) and
         p['source_psn_delta']==projection['second_psn'],'RS01/RQ01 inconsistent order or anchor')
    return dict(original_relation=p['original_relation'],original_issue=right['original_issue'],
                same_sampled_anchor=p['same_sampled_anchor'],
                second_first_psn=b['psn'],second_target=b['target'],
                target_matches_projection=b['target']==projection['index0_target'],
                first_target_minus_unseen=b['target']-after['first_unseen_start'])


def observe(fetch, raw):
    """Caller verifies the board, image and capture. A zero or failed record has no fallback."""
    @cache
    def get(key):
        return bytes(ge._bytes(fetch,key))

    out = dict(verified=False,issue=None,slots=None,projection=None,joint=None,queue=None,queue_issue=None,
               scope='RS01 binding only. Double reads and queue/route/RX guards are firmware checks. '
                     'RQ01 is independent. No RF, credit, application or release verdict.')
    try:
        s = out['slots'] = decode(get(RECORD))
        need(s['status']==1,'RS01 '+s['state'])
        need(isinstance(raw,(bytes,bytearray)),'invalid T slice')
        raw = bytes(raw)
        p = out['projection'] = _bind(get,raw,s)
        out['verified'] = True
        joint = out['joint'] = result.compare(get,raw,second_psn=p['second_psn'])
    except INVALID as exc:
        out['issue'] = str(exc) or type(exc).__name__
        return out
    try:
        out['queue'] = _queue(joint,s,p)
    except INVALID as exc:
        out['queue_issue'] = str(exc) or type(exc).__name__
    return out
