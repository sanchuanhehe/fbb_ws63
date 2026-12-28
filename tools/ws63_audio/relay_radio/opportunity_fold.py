"""Pure reference fold for already reviewed witnesses. No witness producer.

This file is test-only. Never use a map, SED base, time proximity, descriptor
number, or an ACB measurement as an event's channel. Caller must independently
bind each active centre and each optional per-packet label to the given event.
"""
from collections import Counter,defaultdict
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from relay_quality import FOUR,need,signature


def key(campaign,d):
    return (campaign,d['tx_serial'],d['rx_serial'],*(d['rx_owner'][k] for k in
            ('role','parent','child','handle','installation')))


def fold(campaign,d,observations,receipts=frozenset()):
    """One direction, BN1, NSE1, no wrap. Missing fields remain unknown.

    Event: (scope, event, reviewed_centre_mhz_or_None, complete_rxpd_list_or_None).
    RXPD: (n,raw_status,rssi_valid,duplicate,retry,formal_key).
    Three flags are True, False, or None. A formal key must independently match
    a reviewed (stream_generation,business_ordinal) in receipts.
    """
    f=d['rx_native_events'];h=d['rx_descriptors']
    n=f['settled'];total=h['descriptors']
    need(f['normal']==n and 0<n<65536 and f['late']==f['skipped']==f['cancelled']==0 and
         d['events_per_group']==d['new_packets']==d['flush_groups']==1,'narrow event contract')
    expected=key(campaign,d)
    need(d['direction']==('G->T' if expected[3]==1 else 'T->G') and
         d['tx_owner']['role']==1-expected[3] and expected[1]!=expected[2],'direction')
    remaining=Counter({name:h[name] for name in ('clean','0x8001','0x8008','other_done','missing_done')})
    need(sum(remaining.values())==total,'descriptor population')
    receipt_limit={r['generation']:r['callback'] for r in d['rx_windows']}
    need(all(type(g) is type(i) is int and i>=0 and g in receipt_limit for g,i in receipts)
         and not (Counter(g for g,_ in receipts)-Counter(receipt_limit)),'formal receipt scope')
    seen=set();ordinals=set();used=set();bins=defaultdict(Counter)
    known_events=set()
    for scope,event,center,desc in observations:
        need(tuple(scope)==expected and all(type(a) is type(b) for a,b in zip(scope,expected))
             and type(event) is int and 0<=event<n and event not in seen,'event owner or repeat')
        seen.add(event)
        need(center is None or type(center) is int and center in FOUR.values(),'not a 4MHz centre')
        b=bins[str(center) if center is not None else 'unknown']
        if center is not None:known_events.add(event)
        b['settled']+=1
        if desc is None:
            b['rxpd_coverage_unknown']+=1
            continue
        need(type(desc) is list,'descriptor list')
        b['zero_rxpd' if not desc else 'one_rxpd' if len(desc)==1 else 'multiple_rxpd']+=1
        for number,raw,rssi,duplicate,retry,formal in desc:
            need(type(number) is int and 1<=number<=total and number not in ordinals,'descriptor ID')
            ordinals.add(number)
            s=signature(raw)
            need(remaining[s]>0,'descriptor class overbooked')
            remaining[s]-=1
            b['descriptors']+=1;b[s]+=1
            for label,value in (('rssi_valid',rssi),('duplicate',duplicate),('retry',retry)):
                need(type(value) is bool or value is None,'independent label')
                b[label+{True:'_yes',False:'_no',None:'_unknown'}[value]]+=1
            if formal is not None:
                need(s=='clean' and duplicate is not True and type(formal) is tuple and
                     all(type(x) is int for x in formal) and formal in receipts and formal not in used,'formal reuse')
                used.add(formal);b['linked_formal']+=1
    absent=n-len(seen)
    if absent:
        bins['unknown']['settled']+=absent;bins['unknown']['rxpd_coverage_unknown']+=absent
    need(sum(b['rxpd_coverage_unknown'] for b in bins.values()) or not sum(remaining.values()),'missing descriptors')
    return dict(conditional={k:dict(v) for k,v in bins.items()},
                settled=n,channel_unknown=n-len(known_events),unlocated_descriptors=dict(remaining),
                formal_total=d['callback_valid'],formal_without_join=d['callback_valid']-len(used),
                reviewed_links=len(used),rf_attempts=None,full_acceptance=False)
