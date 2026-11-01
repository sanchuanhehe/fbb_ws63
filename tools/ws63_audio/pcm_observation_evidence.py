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
