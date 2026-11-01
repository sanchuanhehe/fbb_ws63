"""Bounded callback-set and local/global pool evidence, never ACB attribution."""
import re
from lifecycle_evidence import pcm_pdu_digest


def tx_raw_observation(data):
    """Integrity of raw bit13 samples; never a flush/ACK or delivery verdict."""
    def rows(tag, fields):
        pattern=(r'\[AUDIOPCM\] '+tag+' '+' '.join(f+r'=(\d+)' for f in fields)+r' irq=0\r?\n').encode()
        return [dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    scopes=rows('TX_RAW_SCOPE','generation returned overflow'.split())
    samples=rows('TX_RAW_SOURCE','slot pc context samples b13_00 b13_01 b13_10 b13_11 or8 or10'.split())
    checks={'scope_record':len(scopes)==data.count(b'TX_RAW_SCOPE ')==1,
            'source_records':0<len(samples)<=4 and len(samples)==data.count(b'TX_RAW_SOURCE '),
            'sources_unique':len({(s['pc'],s['context']) for s in samples})==len(samples),
            'slots_unique':len({s['slot'] for s in samples})==len(samples),
            'row_counts':bool(samples) and all(s['samples']>0 and s['samples']==sum(s[f'b13_{i}'] for i in ('00','01','10','11'))
                and s['slot']<4 and s['context']<4 and s['pc']>0 and s['or8']<=65535 and s['or10']<=65535
                and bool(s['or8']&0x2000)==bool(s['b13_01']+s['b13_11']) for s in samples),
            'all_retirements_collected':False,'no_source_overflow':False}
    if len(scopes)==1:
        checks['all_retirements_collected']=sum(s['samples'] for s in samples)+scopes[0]['overflow']==scopes[0]['returned']
        checks['no_source_overflow']=scopes[0]['overflow']==0
    return {'scope':'raw observation integrity only; bit13 meaning and air outcome UNCONFIRMED',
            'checks':checks,'pass':all(checks.values()),'scopes':scopes,'sources':samples,
            'programmed_bit13_set':sum(s['b13_10']+s['b13_11'] for s in samples),
            'retired_bit13_set':sum(s['b13_01']+s['b13_11'] for s in samples)}


def observation_checks(data, enabled):
    present=b'PCM_CALLBACK_SET ' in data or b'PCM_TX_POOL ' in data
    checks={'pcm_observation_manifest':bool(enabled)==present};result={}
    if not enabled:return checks,result
    bitmap=list(re.finditer(rb'PCM_CALLBACK_SET frames=80 seen=([0-9a-f]{20}) missing=(\d+) irq=0 scope=validated-task-callback-pattern\r?\n',data))
    fields='stage txpd buffers owned_txpd owned_buffers free queued inflight completed'.split()
    pattern=('PCM_TX_POOL '+' '.join(f+r'=(\d+)' for f in fields)+r' irq=0 scope=global-and-local-not-ACB-attribution\r?\n').encode()
    records=list(re.finditer(pattern,data));rows=[dict(zip(fields,map(int,m.groups()))) for m in records]
    totals=re.findall(rb'PCM_PDU_RESULT sent=\d+ native_done=\d+ expired=\d+ cancelled=\d+ rx=(\d+) bytes=(\d+) ',data)
    checks.update(pcm_callback_set_record=len(bitmap)==data.count(b'PCM_CALLBACK_SET ')==1,
                  pcm_pool_records=len(rows)==data.count(b'PCM_TX_POOL ')==4,
                  pcm_callback_set_count=False,pcm_callback_set_complete=False,pcm_callback_set_digest=False,
                  pcm_local_reservations=False,pcm_observation_order=False)
    if len(bitmap)==1:
        bits=int(bitmap[0][1],16);missing=[n+1 for n in range(80) if not bits>>n&1]
        result.update(missing_sequences=missing,received_sequences=[n+1 for n in range(80) if bits>>n&1])
        checks['pcm_callback_set_count']=(int(bitmap[0][2])==len(missing) and len(totals)==1
            and int(totals[0][0])==bits.bit_count() and int(totals[0][1])==320*bits.bit_count())
        checks['pcm_callback_set_complete']=not missing
        digest=re.findall(rb'PCM_PDU_DIGEST peer_role=([01]) fnv1a=([0-9a-f]{8}) bytes=(\d+) irq=0 scope=task-callback-bytes\r?\n',data)
        checks['pcm_callback_set_digest']=(len(digest)==data.count(b'PCM_PDU_DIGEST ')==1
            and int(digest[0][2])==320*bits.bit_count()
            and digest[0][1]==pcm_pdu_digest(int(digest[0][0]),result['received_sequences']))
    if len(rows)==4:
        result['pools']=rows
        checks['pcm_local_reservations']=(all(r['stage']==i and r['owned_txpd']==r['owned_buffers']==r['free']==(2 if i in (1,2) else 0)
            and r['queued']==r['inflight']==r['completed']==0 for i,r in enumerate(rows)))
        result['global_plus_local_txpd']=[r['txpd']+r['owned_txpd'] for r in rows]
        result['global_plus_local_buffers']=[r['buffers']+r['owned_buffers'] for r in rows]
        result['other_owner_attribution']='unproven; no ACB ownership or global pool repair inferred'
    if len(bitmap)==1 and len(records)==4:
        checks['pcm_observation_order']=(0<=data.find(b'PCM_SDU_RESULT ')<bitmap[0].start()<records[0].start()
            and records[-1].start()<data.find(b'PCM_PDU_VERDICT '))
    return checks,result


def connection_notification_observation(data):
    """Single-boot native state-message lifetime; not recovery/PCM acceptance."""
    fields='submitted completed rejected pending high faults producer consumer'.split()
    pattern=(r'\[AUDIOCTRL\] CONNECTION_RETIRED '+
        ' '.join(f+r'=(\d+)' for f in fields)+r' scope=connection-state-only irq=0\r?\n').encode()
    records=list(re.finditer(pattern,data))
    rows=[dict(zip(fields,map(int,m.groups()))) for m in records]
    contexts=re.findall(rb'CONNECTION_CONTEXT producer_tid=(\d+) generation=\d+ queued_error=(-?\d+) irq=0\r?\n',data)
    hosts=re.findall(rb'READY node=\d+ client=\d+ server=\d+ host_tid=(\d+)\r?\n',data)
    checks={
        'one_retirement':len(rows)==data.count(b'CONNECTION_RETIRED ')==1,
        'native_accounting':bool(rows) and all(r['submitted']==r['completed']>=2 and
            r['rejected']==r['pending']==r['faults']==0 and 0<r['high']<=40 for r in rows),
        'producer_matches_host':len(hosts)==1 and bool(rows) and all(r['producer']==int(hosts[0])>0 for r in rows),
        'consumer_matches_callback':len(contexts)>=2 and bool(rows) and
            all(int(t)==rows[0]['consumer']>0 and int(e)==0 for t,e in contexts),
        'native_retirement_after_down':len(records)==1 and bool(re.search(
            rb'\[AUDIOCTRL\] CONNECTION id=\d+ state=2 ',data[:records[0].start()])),
    }
    return {'scope':'connection-state notification drain only; NOT all-Host quiescence, recovery or PCM acceptance',
            'pass':all(checks.values()),'checks':checks,'rows':rows}


def native_counter_observation(data):
    """Zero-origin one-packet native counter ledger; not application delivery."""
    fields='result generation starts cancels wraps high low fault'.split()
    pattern=(r'\[AUDIOPCM\] NATIVE_COUNTER '+
             ' '.join(f+r'=(-?\d+)' for f in fields)+r' irq=0\r?\n').encode()
    rows=[dict(zip(fields,map(int,m.groups()))) for m in re.finditer(pattern,data)]
    checks={'one_record':len(rows)==data.count(b'NATIVE_COUNTER ')==1,
            'valid_owner':len(rows)==1 and rows[0]['generation']>0,
            'no_fault':len(rows)==1 and rows[0]['result']==rows[0]['fault']==0,
            'accounted':False}
    if len(rows)==1:
        r=rows[0]
        checks['accounted']=(all(0<=r[f]<2**32 for f in ('starts','cancels','wraps')) and
            r['starts']+r['cancels']>0 and 0<=r['low']<65536 and
            0<=r['high']<2**23 and r['high']==r['wraps'] and
            r['starts']+r['cancels']==(r['high']<<16)+r['low'])
    return {'scope':'native event carry accounting only; NOT PCM delivery, air outcome or secure nonce validation',
            'pass':all(checks.values()),'checks':checks,'rows':rows}
