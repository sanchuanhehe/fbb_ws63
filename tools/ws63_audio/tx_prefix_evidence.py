"""Read-only owned-prefix canary evidence; never interprets a standard head.

Cold TX_PREFIX rows are scalar copies after safe close. TX_ENVELOPE is the
existing independent first-construct/START observer. No devices or mutations.
"""
import re
import hashlib


def observation(data,version,envelope):
    if type(version) is not int or version not in (0,1):raise ValueError('typed prefix marker version required')
    out=dict(version=version,input_sha256=hashlib.sha256(data).hexdigest(),
        header_owner_proven=False,standard_framing_proven=False,full_acceptance=False)
    if not version:
        return dict(out,selected=False,observation_pass=b'[AUDIOPCM] TX_PREFIX_' not in data)
    out.update(selected=True,observation_pass=False)
    def row(tag,fields):
        names=fields.split();pattern=rb'^\[AUDIOPCM\] TX_PREFIX_'+tag.encode()+b' '+b' '.join(n.encode()+rb'=(\d+)' for n in names)+rb' irq=0\r?$'
        found=re.findall(pattern,data,re.M)
        return dict(zip(names,map(int,found[0]))) if len(found)==1 else None
    scope=row('SCOPE','version slots bytes per_boot used')
    owner=row('OWNER','generation handle em_size stride seeded restored faults')
    rows=re.findall(rb'^\[AUDIOPCM\] TX_PREFIX_ROW slot=(\d+) block=(\d+) offset=(\d+) irq=0\r?$',data,re.M)
    blobs=re.findall(rb'^\[AUDIOPCM\] TX_PREFIX_BYTES slot=(\d+) phase=(\d+) hex=([0-9a-f]{8}) irq=0\r?$',data,re.M)
    if (scope!=dict(version=1,slots=2,bytes=4,per_boot=1,used=1) or owner is None or len(rows)!=2 or len(blobs)!=8 or
        data.count(b'[AUDIOPCM] TX_PREFIX_')!=12):return dict(out,evidence_complete=False)
    parsed=[dict(slot=int(n),block=int(b),offset=int(p)) for n,b,p in rows]
    values={(int(n),int(k)):bytes.fromhex(v.decode()) for n,k,v in blobs}
    expected_order=[b'SCOPE',b'OWNER']
    for n in range(2):expected_order.extend([b'ROW']+[b'BYTES']*4)
    order=re.findall(rb'^\[AUDIOPCM\] TX_PREFIX_([A-Z]+) ',data,re.M)
    complete=(order==expected_order and [r['slot'] for r in parsed]==[0,1] and
        [(int(n),int(k)) for n,k,_ in blobs]==[(n,k) for n in range(2) for k in range(4)])
    geometry=(0<owner['generation']<=0xffffffff and 0<=owner['handle']<=0xffff and 0<owner['em_size']<=65536 and
        owner['stride']>=8 and owner['stride']%4==0 and owner['seeded']==owner['restored']==3 and owner['faults']==0 and
        all(0<=r['block']<=owner['em_size']-owner['stride'] and r['offset']==r['block']+4 and
            r['offset']%4==0 for r in parsed) and
        abs(parsed[0]['block']-parsed[1]['block'])>=owner['stride'])
    markers=(values.get((0,1))==bytes.fromhex('d36ca55a') and values.get((1,1))==bytes.fromhex('2c935aa5'))
    restored=all(values.get((n,0))==values.get((n,3)) for n in range(2))
    e=envelope;m=e.get('memory') or {};o=e.get('owner') or {};raw=e.get('captures') or {}
    # Existing observer names raw byte groups as string keys in JSON, ints in memory.
    def captured(k):
        value=raw.get(k,raw.get(str(k)))
        return bytes.fromhex(value) if isinstance(value,str) else value
    matching=[r for r in parsed if r['block']==m.get('block') and r['offset']==m.get('offset')]
    bound=(e.get('observation_pass') is True and len(matching)==1 and owner['generation']==o.get('generation') and
        owner['handle']==o.get('handle') and owner['em_size']==m.get('em_size') and owner['stride']==m.get('stride') and m.get('prefix')==4)
    checks=dict(complete=complete,owned_geometry=geometry,known_markers=markers,original_restored=restored,first_construct_bound=bound)
    n=matching[0]['slot'] if len(matching)==1 else 0
    return dict(out,evidence_complete=complete,owner=owner,rows=parsed,
        phases={f'{n}:{k}':v.hex() for (n,k),v in values.items()},checks=checks,
        constructed_prefix=captured(1).hex() if isinstance(captured(1),bytes) else None,
        installed_prefix=captured(4).hex() if isinstance(captured(4),bytes) else None,
        constructor_preserved_marker=captured(1)==values.get((n,1)),
        start_preserved_marker=captured(4)==values.get((n,1)),
        retirement_preserved_markers=all(values.get((j,2))==values.get((j,1)) for j in range(2)),
        observation_pass=all(checks.values()))
