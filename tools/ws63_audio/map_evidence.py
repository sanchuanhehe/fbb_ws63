"""Strict native map transaction evidence; not IOB SED/PCM success."""
import re

FIELDS=('sample','result','generation','revision','instant','queued','refreshed',
        'pre','effective','acked','late','failed','approved','seen_pre','seen_effective')
PATTERN=(rb'MAP '+b' '.join(f.encode()+(rb'=(-?\d+)' if f=='result' else rb'=(\d+)') for f in FIELDS)+
         rb' old=([0-9a-f]{20}) new=([0-9a-f]{20}) scope=native-transaction-not-child-map irq=0\r?\n')


def map_transaction_checks(data,role,parents,references):
    rows=[]
    for match in re.findall(PATTERN,data):
        row=dict(zip(FIELDS,map(int,match[:len(FIELDS)])))
        row.update(old=match[-2].decode(),new=match[-1].decode())
        rows.append(row)
    checks={'map_record_count':len(rows)==2 and data.count(b'] MAP ')==2,
            'map_record_fields':False,'map_native_completion':False,'map_committed_matches':False}
    if len(rows)!=2 or len(parents)!=2 or len(references)!=2:
        return checks,rows
    checks['map_record_fields']=all(r['sample']==n+1 and r['result'] in (0,-4) and
        (r['result']==-4 or (r['generation']==1 and r['revision']>0 and 0<=r['instant']<2**30 and
         r['failed']==0 and r['approved'] in (0,1))) for n,r in enumerate(rows))
    r=rows[-1]
    checks['map_native_completion']=(r['result']==0 and r['approved']==1 and r['failed']==0 and
        r['queued']+r['late']>0 and (r['late']>0 or (r['pre']>0 and r['effective']>0 and
        r['seen_pre']==1 and r['seen_effective']==1)) and (role==1 or r['acked']>0))
    checks['map_committed_matches']=(r['result']==0 and int(r['new'],16)!=0 and
        r['new']==parents[-1]['wire_map'] and 0<=(references[-1]['remote']-r['instant'])%2**30<8000)
    return checks,rows


def map_pair_matches(boards):
    rows=[b.get('map_transactions',[]) for b in boards.values()]
    return (len(rows)==2 and all(len(r)==2 for r in rows) and
            rows[0][-1]['result']==rows[1][-1]['result']==0 and
            rows[0][-1]['instant']==rows[1][-1]['instant'] and
            rows[0][-1]['new']==rows[1][-1]['new'] and rows[0][-1]['old']==rows[1][-1]['old'])


def classification_checks(data,role,rows):
    """Submission, actual Host completion and resulting map are separate gates."""
    submitted=re.findall(rb'MAP_SUBMIT result=0 generation=1 map=([0-9a-f]{20}) irq=0\r?\n',data)
    completed=re.findall(rb'MAP_COMPLETE generation=1 result=0 native=0 controller=0 length=4 irq=0\r?\n',data)
    if role==1:
        return {'map_no_T_classification':not submitted and not completed and
                b'MAP_SUBMIT ' not in data and b'MAP_COMPLETE ' not in data}
    effect=False
    if len(submitted)==1 and len(rows)==2:
        requested=int(submitted[0],16); old=int(rows[-1]['old'],16); new=int(rows[-1]['new'],16)
        # Pinned lm_gle_req_map_upd_act copies Host classification then invokes
        # lm_chnl_scan_get_gle_chnl_map: air-use/scan may remove more channels.
        # Keep a strict exclusion test, not equality to a requested final map.
        # Minimum-channel compensation outside the request is NOT accepted by
        # this test profile and needs a separate explicitly instrumented test.
        effect=(submitted[0]==b'00ffbfffffffffffff3f' and old&~requested!=0 and
                new&~requested==0 and new.bit_count()>=2 and old!=new)
    return {'map_host_submission':len(submitted)==1 and data.count(b'MAP_SUBMIT ')==1,
            'map_host_completion':len(completed)==1 and data.count(b'MAP_COMPLETE ')==1,
            'map_requested_exclusions_applied':effect}
