"""Pure metadata checks for one retired, authenticated AC2_ORDER observation.

No file reader, radio, comparison, payload, key, UART, digest or command interface.
The caller must verify the sealed plan, both owners and the complete primary scan
before projecting the public fields below. This is not an authorization check.
"""
from itertools import product
import re

import coupler_ft1_receipt as old
from constant_map_witness import constant_direction

TRIAL = 'hi3372-ac2-order-20261228'
CHECK_TIME = re.compile(rb'\[AUDIOCTRL\] RF_CHECK_TIME version=1 dts_delivery=1 '
                        rb'over2ms_mask=(0|[1-9][0-9]{0,9}) irq=0')
ft, fields, need = old.ft, old.fields, old.check


def _window(plan, pair, proof, table, timeline):
    g = old.media.stage.member
    fields(plan, ws63_trial=TRIAL, hi3372_trial=TRIAL, role_order='FangGe G / WS63 23121309 T',
           signed=g.SIGNED, elf=g.ELF, fangge_after=g.FULL, controller=old.SIGNATURE,
           vendor_receipt_ac2_order_version=1, vendor_receipt_version=1, vendor_receipt_long_version=1,
           vendor_ac2_version=1, vendor_ccm_selector_version=2, vendor_install=True,
           vendor_rxpd_window_version=1, vendor_slot_trace_version=1, vendor_rx_guard_version=1,
           vendor_tx_retire_version=1, vendor_rx_label_version=1, member_events_version=1,
           early_owner_version=1, stock_bandwidth=1, pcm_bytes=320, interval_us=10000,
           receive_first_us=400000, rounds=1, retry=0, diagnostic_only=True, performance_eligible=False)
    need(not any(k in plan for k in ('vendor_ac1_version','vendor_parent_iv_version',
                                     'parent_protection_version')), 'mixed profile')
    fields(pair,trial=TRIAL,window_verified=True,same_boot_reuse=False)
    fields(pair['member_events'],complete=True)
    fields(pair['rx_labels'],complete=True,descriptors=len(table))
    fields(proof,trial=TRIAL,plan_sha256=pair['plan_sha256'],sealed=True,public_kats=True,
           retired=True,authenticated=True,receiver_verified=True,scans=ft.SCANS,
           rate_hz=ft.RATE,restored=True,primary_complete=True)
    owner = tuple(pair['t_packets'][k] for k in ('generation','epoch','acb','iob'))
    need(owner==(1,1,0,1) and old.media.cdc.HASH.fullmatch(pair['plan_sha256']),
         'foreign generation')
    old.stage_gate(pair,owner)
    anchor = pair['binding']['instant']
    need(0<len(table)<=ft.map_replay.TRACK_CAPACITY and all(
        r['event']==i and r['g_tick']==((anchor+80*i)&((1<<30)-1)) and
        r['seed']==(64|(r['g_tick']&63)) for i,r in enumerate(table)), 'incomplete event track')
    changes = [(r['event'],r['revision']) for i,r in enumerate(table)
               if not i or r['revision']!=table[i-1]['revision']]
    need(changes==[(r['event'],r['revision']) for r in timeline], 'different revision history')


def _first(rows, empty, proof):
    """Require the complete output of selected_rows, including non-winning positions."""
    fields(proof,positions=len(rows),rx1_empty=len(empty),isolated_phases_verified=True,
           controls_verified=True,nonrepeating=True)
    need(sum(len(r['scans'])>1 for r in rows)<=2, 'unsupported one-scan ambiguity')
    end = 0
    for r in rows:
        views, starts = r['views'],r['scans']
        need(starts==sorted({v['start'] for v in views}) and end<=starts[0] and
             starts[-1]-starts[0]<=1 and len({v['channel'] for v in views})==len(views) and
             all(type(v['start']) is int and v['channel'] in (1,2) and
                 v['centre_mhz']==r['bin_mhz'] in ft.CENTRES and
                 64<=v['seed']==r['seed']<128 and old.it.valid(v) and
                 v['header28']>>17==v['length'] and not v['header28'] & 0x18004 and
                 v['frame_scans']==(ft.PREFIX+ft.CONTROL+8*v['length']+ft.CRC_WIDTH)*ft.SPS
                 for v in views), 'conflicting primary views')
        end = starts[-1]+views[0]['frame_scans']
        need(end<=ft.SCANS and len({(v['header28'],v['length']) for v in views})==1,
             'incomplete or inconsistent frame')
    for v in empty:
        fields(v,channel=1,status='empty_control',header28=4,length=0)
        need(v['centre_mhz'] in ft.CENTRES and 64<=v['seed']<128 and type(v['start']) is int and
             0<=v['start']<=ft.SCANS-(ft.PREFIX+ft.CONTROL)*ft.SPS, 'edge or partial control')
    first,_ = old.choose(rows)
    need(((first['views'][0]['header28']>>3)&31)==0, 'different local TX sequence')
    return first['scans'][0],first['bin_mhz']


def _direction(rows, empty, table, timeline, start, mhz):
    """A static map can duplicate the entire catalog. No partial or majority vote."""
    try:
        event,lead,_ = old.direction(rows,empty,table,start)
    except ValueError as exc:
        if str(exc)!='no unique complete primary schedule':
            raise
        (event,lead,_),_ = constant_direction(rows,empty,table,timeline,start)
    need(2402+table[event]['t_rf']==mhz and
         abs(start-lead-1625*old.RATE)<=old.media.gaps.GATE, 'wrong follower slot')
    # The older selector also checks T with its paired control omitted. Check
    # that every joint missing-scan route retains the same G lead as well.
    slots = {p:list(ft.locations(table,p)) for p in table[0]['g_rf']}
    phases = [r['views'] if len(r['scans'])==2 else r['views'][:1] for r in rows]
    for series in product(*phases):
        joint = sorted([*series,*empty],key=lambda v:v['start'])
        for folded in (False,True):
            old.require_unique(joint,slots,folded,lead,(event,'G',mhz))
    return event,lead


def _physical(proof,event,lead,start,mhz):
    fields(proof,selected_scan=start,both_views_verified=True,channel_word_equal=True)
    for ch in ('rx1','rx2'):
        window = proof[ch]
        fields(window,event=event,g_scan=lead,bin_mhz=mhz,nominal_scan=lead+1625*old.RATE)
        hit, = window['hits']
        fields(hit,scan=start,preamble_errors=0,sync_errors=0)


def _ticket(pair, ledger, stats, event):
    """Recheck the startup contract against public parsed rows. No ticket input."""
    startup,tx = pair['tx_selection'],pair['t_packets']['tx']
    fields(startup,complete=True,epoch=1,handle=1)
    first = tx['rows'][0]
    fields(first,ordinal=1,valid=True,length=old.SIZE,base=first['event'],sed76=first['event'])
    used,checked,selected,stable = (stats[k] for k in ('used','checked','selected','unchanged'))
    need(all(type(x) is int and x>=0 for x in (used,checked,selected,stable)) and
         0<used<=checked<2**32 and used.bit_count()==stats['eligible'] and
         not (used & ~checked or (stable|selected) & ~used) and
         checked.bit_length()<=len(ledger) and 0<=stats['over2ms']<=stats['eligible'],
         'invalid receipt coverage')
    need(0<=(event-first['event'])*10000<400000 and len(startup['samples'])==4 and
         sum(x['event']==event for x in ledger)==sum(x['event']==event for x in tx['rows'])==1,
         'ambiguous event')
    sample, = [x for x in startup['samples'] if x['event']==event]
    fields(sample['checks'],address=True,length=True,selected=True,slot_budget=True)
    n = sample['ticket']
    need(type(n) is int and 1<=n<=4 and used & selected & stable & (1<<(n-1)), 'missing local witness')
    pd,row = sample['descriptor'],ledger[n-1]
    addr = pd['f']
    fields(row,ticket=n,event=event,pd=pd['pd'],head=pd['pd'],flags=255)
    need(event<=row['retire_event']<pair['rx_labels']['descriptors'] and
         0<addr<=65536-old.SIZE and addr%4==0 and 0<pd['pd']<=65536-28, 'local extent')
    fields(pd,parent=1,source=1,handle=1,armed=1,prog24=old.SIZE,prog4=addr,p0=addr-2)
    fields(sample['words'],w4=addr,w24=old.SIZE,ctx=0,retire_event=row['retire_event'])
    fields(sample['installed'],cb=event,event=event,head=pd['pd'],end=pd['pd'],sed100=26,sed156=13)
    fields(sample['native'],wire=event,packet=event+1,event=event,result=-14,ticket=n,bytes=320)
    fields(tx['rows'][n-1],ordinal=n,event=event,offset=pd['pd'],base=event,sed76=event,
           valid=True,length=old.SIZE,child='AES',tx_sn=0)
    return n


def _timely(lines,stats,ticket):
    """A set bit means >=2 ms or no valid clock. It never selects another ticket."""
    line, = lines
    match = CHECK_TIME.fullmatch(line)
    need(match and type(stats['over2ms']) is int, 'unbound delivery timing')
    mask = int(match[1])
    need(mask<2**32 and mask.bit_count()==stats['over2ms'] and not (mask & ~stats['used']) and
         not (mask & (1<<(ticket-1))), 'missing or late delivery clock')


def select(*,plan,pair,table,timeline,rows,empty,proof,ledger,stats):
    """Return public conditional observations only, with no retry or later candidate.

    pair is the in-memory stage decode. table/timeline are ft.predict and its
    complete replay timeline. rows/empty are the entire checked primary groups
    and RX1 empty controls, stripped of body identifiers. proof carries the
    upstream checks in _window and _first, plus both following_window results
    and check_view equality for only the earliest strict pair. proof['check_time']
    is the list of all RF_CHECK_TIME bytes lines after splitlines(), nothing
    else from the UART. ledger/stats are validated public retirement records.
    """
    reason = 'window'
    try:
        _window(plan,pair,proof,table,timeline)
        reason = 'population'
        start,mhz = _first(rows,empty,proof)
        reason = 'schedule'
        event,lead = _direction(rows,empty,table,timeline,start,mhz)
        reason = 'dual'
        _physical(proof,event,lead,start,mhz)
        reason = 'local'
        ticket = _ticket(pair,ledger,stats,event)
        reason = 'timing'
        _timely(proof['check_time'],stats,ticket)
        return dict(observation_ok=True,conditional_event=event,ticket=ticket,digital_mhz=mhz,
                    empty_control_scan=lead,scan=start)
    except (KeyError,IndexError,TypeError,ValueError,OverflowError,AttributeError):
        return dict(observation_ok=False,reason=reason)
