"""F2P2, local public PHY samples only. No live reads or endpoint control.

Use pid only after binding equal 24-bit B0 IDs to this member. The caller also
validates ISC1 independently with group_install_points(..., sync=word & 0xffffffff).
Do not use the 32-bit relation label to classify FT2. No TXPD, ACK or RF claim.
"""
from struct import Struct
from ft2_read import HEADER, masked_sed
from syncword_reference import encode, valid

PHY=Struct('<I8H')
# Only the public owner, control, observation and validity fields.
POINT=Struct('<QQ5I12xHH2xBB')


def read_sed(raw,install,samples,*,generation,pid=None):
    if type(generation) is not int or not 1<=generation<=0xffffffff:
        raise ValueError('missing generation')
    if any(not isinstance(b,(bytes,bytearray)) or len(b)!=n for b,n in ((raw,96),(install,256),(samples,320))):
        raise ValueError('F2P2 or companion extent')
    word=None
    if pid is not None:
        if type(pid) is not int or not 0<pid<1<<24 or not valid(encode(pid,1),1):
            raise ValueError('missing or broadcast-alias B0 PID')
        word=encode(pid,1)
    if not any(raw):
        if any(install) or any(samples):raise ValueError('missing F2P2 companion')
        return dict(observed=False,complete=None)
    magic,gen,conn,member,group,first,last,steady=HEADER.unpack_from(raw)
    a,v,n,ig,ic,im,attempts,invalid=Struct('<8I').unpack_from(install)
    if (magic!=0x32503246 or (a,v,n)!=(0x31435349,1,256) or not 1<=attempts<=4 or
            invalid>attempts or first>>attempts or last&~first or steady&~last or
            any(install[32+56*attempts:]) or any(samples[80*attempts:])):
        raise ValueError('wrong F2P2 version, extent or read masks')
    owner=(generation,1,162,8)==(gen,conn,member,group)==(ig,ic,im,8)
    if not owner:raise ValueError('foreign F2P2 owner')
    rows=[]
    prev=event=failed=0
    parents=set()
    for i,accepted in enumerate((0,0,1,32)):
        hi,*parts=PHY.unpack_from(raw,16+20*i)
        x,y=parts[:4],parts[4:]
        began,ended,stable=(bool(flag&(1<<i)) for flag in (first,last,steady))
        if (not began and (hi or any(x))) or (not ended and any(y)):
            raise ValueError('unused F2P2 bytes')
        fields,end_fields=(masked_sed(dict(zip((92,114,134,192),p))) for p in (x,y))
        start,end,count,before,after,parent,lo,pc,cc,ok,why=POINT.unpack_from(install,32+56*i)
        sample,=Struct('<I').unpack_from(samples,80*i)
        if i<attempts:
            if ok!=int(not why) or why>9:raise ValueError('bad ISC1 validity')
            failed+=not ok
        seen=began and fields['frame_fields']==[2,2]
        if (not seen and hi) or (not began and lo):raise ValueError('sync without FT2 selector')
        measured=hi<<32|lo if seen else None
        if stable and (not ok or x!=y):raise ValueError('contradictory stability')
        bound=bool(ok and seen and ended and stable and end_fields['frame_fields']==[2,2]
             and count==accepted and before==after==sample and 0<start<=end and prev<=start
             and (not i or (before-event)%2**32<2**31) and (pc&0xf00)==(cc&0xf00)==0xf00
             and parent not in (0,lo,0xffffffff) and lo not in (0,0xffffffff)
             and not hi>>31 and valid(measured,1))
        if i<attempts:prev,event=end,before
        if bound:parents.add(parent)
        rows.append(dict(index=i,accepted=count if i<attempts else None,event=before if began else None,
             began=began,ended=ended,stable=stable,associated=bound,reason=why if i<attempts else None,
             elapsed_us=end-start if i<attempts and end>=start and start else None,
             first=x if began else None,last=y if ended else None,fields=fields if bound else None,
             child_sync64=measured,matches_pid=measured==word if bound and word is not None else None))
    if invalid!=failed:raise ValueError('failure count')
    captured=len(parents)==1 and all(r['associated'] for r in rows)
    same=all(r['first']==rows[0]['first'] for r in rows) if captured else None
    p0=all(r['fields']['bandwidth_fields']==[1,1] and r['fields']['pilot_fields']==[2,2]
           for r in rows) if captured else None
    match=all(r['matches_pid'] for r in rows) if captured and word is not None else None
    return dict(observed=True,owner=owner,version=2,rows=rows,brackets_complete=captured,
                complete=bool(same and p0 and match),same_at_all_points=same,ft2_fields_at_all_points=captured,
                p0_fields_at_all_points=p0,sync64_matches_pid=match,txpd_observed=False,
                scope='F2P2 first START public G fields only. Rate, T match and RF require separate evidence.')
