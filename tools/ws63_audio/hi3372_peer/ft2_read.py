"""Offline fields only. Caller binds the release, trial, parent and B0/B2 externally."""
from struct import Struct
from member_events import ROW, _event, _receipt

HEADER = Struct('<IIHH4B')

def profile(pilot):
    if type(pilot) is not int or pilot not in (0,2):
        raise ValueError('explicit FT2 pilot 0 or 2 required')
    return bytes.fromhex('0800102700102700010128000001000100014001400147014701')+bytes((1,1,1,1,6,6,pilot,pilot,1,1))

def read_pair(raw, controller, trace, *, pilot, generation):
    """Controller and trace use native_controller_record and native_member_hci_record."""
    w = profile(pilot)
    if type(generation) is not int or not 1 <= generation <= 0xffffffff:
        raise ValueError('missing retained generation')
    if not isinstance(raw,(bytes,bytearray)) or len(raw)!=96:
        raise ValueError('unexpected FT21 extent')
    magic,gen,conn,member,group,seen,bad,pad = HEADER.unpack_from(raw)
    if not any(raw):
        return {'status':'not_observed','pair_fields_match':None}
    if magic!=0x31325446 or pad or (seen|bad)&~3:
        raise ValueError('malformed or unsupported FT21 header')
    c,t = controller,trace
    chk = dict(identity=(generation,1,0xa2,8)==(gen,conn,member,group)==
               (c['generation'],c['connection'],c['member_handle'],8)==
               (t['generation'],t['conn'],t['handle'],t['set']), trace_complete=t['complete'] and not t['overflow'],
               order_complete=(seen==3 and not bad))
    chk['set'] = (c['set_status']==c['set_rc']==c['conflict']==0 and c['set_done']==1
        and c['version']==5 and c['set_len']==c['sent_len']==36 and c['set_wire']==c['sent_wire']==w.hex()
        and c['set_transport']==dict(calls=1,length=41,returns=1,status=0,wire='a111282400'+w.hex(),truncated=False)
        and all(c[k]==dict(events=1,reason=reason,length=8,prefix='112801000801a200',truncated=False)
                for k,reason in (('set_ingress',2),('set_result',0))))
    bodies,fields=[],[]
    for i in range(2):
        typ,n,b=ROW.unpack_from(raw,HEADER.size+i*ROW.size)
        observed=bool(seen&(1<<i))
        if not observed and (typ or n or any(b)):
            raise ValueError('unused row is nonzero')
        shape=observed and typ==0x61+i and n==36-i and not any(b[n:])
        chk['row_%02x'%(0x61+i)] = shape if observed else None
        bodies.append(b[:n] if shape else None)
        fields.append(_event(b[:n],i==0) if shape else None)
    _receipt(chk,t,bodies)
    label,up=fields
    def same(q):
        return (q['status']==0 and q['conn']==conn and q['handle']==member and q['interval']==40 and
                q['phy']==[1,1] and q['mcs']==[6,6] and q['bn']==q['ft']==[1,1] and
                q['max_pdu']==[327,327] and q['nse']==1)
    chk['label']=(same(label) and label['set']==8 and label['count']==1 and label['label']==label['member_id']==0
                  and label['frame']==[1,1] and label['max_sdu']==[320,320]) if label else None
    chk['established']=(same(up) and up['active_index']==0 and up['pilot']==[pilot,pilot]) if up else None
    chk['latency_agrees']=(label['latency_us']==up['latency_us']) if label and up else None
    return dict(generation=gen,conn=conn,member=member,set=group,pilot=pilot,seen=seen,invalid=bad,
                label=label,established=up,checks=chk,pair_fields_match=all(v is True for v in chk.values()),
                scope='local control fields only, no release, radio or traffic verdict')

def budget(b0, *, pilot):
    """Only pass a complete 60 B B0 independently bound to the same parent, B2 and member."""
    profile(pilot)
    if not isinstance(b0,(bytes,bytearray)) or len(b0)!=60 or b0[:8]!=bytes.fromhex('b000380008005000'):
        raise ValueError('unexpected B0 envelope or member')
    def le(start,n): return int.from_bytes(b0[start:start+n],'little')
    packed=le(50,10)
    slots=[packed>>s&511 for s in (52,64)]
    residue=[le(x,2) for x in (37,39)]
    time=[125*slot-rem for slot,rem in zip(slots,residue)]
    shape=(b0[48]==0x11 and b0[49]==(5|pilot<<4|pilot<<6) and b0[20:23]==bytes((17,1,1))
           and b0[31]&3==0 and b0[33:35]==bytes((1,0)) and b0[41]==1 and le(15,5)==(10000|10000<<20)
           and [packed>>s&8191 for s in (0,13,26,39)]==[320,320,327,327])
    arithmetic=(all(x>0 for x in time) and sum(slots)<=80 and all(r>=125 for r in residue))
    return dict(phy_fields_match=shape,slots=slots,residual_us=residue,
                capacity_time_us=time if shape and arithmetic else None,
                group_us=le(45,3),member_us=le(42,3),member_interval_us=le(35,2),
                scope='conditional G Controller capacity, not a measured RF packet or schedule approval')

def masked_sed(masked):
    """Only masked, externally owner/event-bracketed 16-bit fields; no memory access."""
    masks={92:0x6707,114:0x7f,134:0x6000,192:0xc00}
    if masked.keys()!=masks.keys() or any(type(masked[k]) is not int or masked[k]&~m for k,m in masks.items()):
        raise ValueError('only the four pre-masked PHY fields are accepted')
    w,x,y,z=[masked[i] for i in (92,114,134,192)]
    return dict(frame_fields=[z>>10,y>>13],bandwidth_fields=[w>>8&7,w&7],pilot_fields=[x>>5&3,x&3],
                tx_rate=w>>13,tx_polar_r=x>>2&7,
                projected_txpd18_low7=((w>>13)|(x&0x7c)) if z>>10==2 else None)

def host_retirements(trace,member,*,generation):
    """G local delivery only. DLI body agreement is separate in read_pair."""
    if type(generation) is not int or not 1<=generation<=0xffffffff:
        raise ValueError('missing retained generation')
    if not trace.get('initialized') or not member.get('initialized'):
        return dict(host_callbacks_matched=None)
    rows=trace['entries']
    label=[i for i,r in enumerate(rows) if r['stage']=='label_report']
    up=[i for i,r in enumerate(rows) if r['stage']=='member_callback' and r['member_state']==1]
    times=[[i for i,r in enumerate(rows) if r['stage']=='retire' and r['opcode']==op] for op in (0xa80f,0xa812)]
    checks=dict(owner=(generation,1,8,162)==(trace['generation'],trace['conn'],trace['set'],trace['handle'])==
          (member['generation'],member['connection'],member['set'],member['handle']),
          complete=trace['complete'] and not trace['overflow'],
          host_link=member['host_linked']==member['up']==1 and
                member['failed']==member['foreign']==member['label']==member['create_rc']==0,
          label=len(label)==1 and rows[label[0]]['status']==0 and rows[label[0]]['parameters_present'],
          up=len(up)==1 and rows[up[0]]['reason']==0,
          retirements=all(len(ix)==1 and rows[ix[0]]['detail']==0 and rows[ix[0]]['length']==n
                          for ix,n in zip(times,(36,35))),
          order=all(len(ix)==1 for ix in [*times,label,up]) and times[0][0]<label[0]<times[1][0]<up[0])
    return dict(retire_rows=times,label_rows=label,up_rows=up,checks=checks,
                host_callbacks_matched=all(v is True for v in checks.values()),
                scope='local reports and Host linked, not media or release')

def read_sed(raw,install,samples,*,generation):
    """Only public observation coordinates. Caller separately verifies original installation records."""
    if type(generation) is not int or not 1<=generation<=0xffffffff:
        raise ValueError('missing retained generation')
    if any(not isinstance(b,(bytes,bytearray)) or len(b)!=n for b,n in ((raw,96),(install,256),(samples,320))):
        raise ValueError('bad F2P1 or companion extent')
    if not any(raw):return dict(observed=False,complete=None)
    magic,gen,conn,member,group,first,last,steady=HEADER.unpack_from(raw)
    a,v,n,ig,ic,im,attempts,invalid=Struct('<8I').unpack_from(install)
    if (magic!=0x31503246 or (a,v,n)!=(0x31435349,1,256) or attempts>4 or invalid>attempts or
           first>>attempts or last&~first or steady&~last):
        raise ValueError('unexpected F2P1 header or read masks')
    owner=(generation,1,162,8)==(gen,conn,member,group)==(ig,ic,im,8)
    rows=[]
    keys=(92,114,134,192)
    previous=0
    values=[]
    for i,accepted in enumerate((0,0,1,32)):
        ev,*words=Struct('<I8H').unpack_from(raw,16+20*i)
        started,finished,stable=[bool(flag&(1<<i)) for flag in (first,last,steady)]
        if not started and (ev or any(words)) or not finished and any(words[4:]):
            raise ValueError('unused PHY record or fields are nonzero')
        start,end,count,before,after,valid,why=Struct('<QQIII26xBB').unpack_from(install,32+56*i)
        sample,=Struct('<I').unpack_from(samples,80*i)
        first_words,last_words=words[:4],words[4:]
        for w in (first_words,last_words):masked_sed(dict(zip(keys,w)))
        bound=(owner and i<attempts and started and finished and stable and valid==1 and not why
               and before==after==ev==sample and count==accepted and previous<=start<=end and start>0
               and first_words==last_words)
        if i<attempts: previous=end
        fields=masked_sed(dict(zip(keys,first_words))) if bound else None
        if fields: values.append(tuple(first_words))
        rows.append(dict(index=i,accepted=count if i<attempts else None,event=ev if started else None,
             began=started,ended=finished,stable=stable,associated=bound,
             elapsed_us=end-start if i<attempts and end>=start and start else None,
             first=first_words if started else None,last=last_words if finished else None,
             fields=fields))
    complete=owner and attempts==4 and invalid==0 and len(values)==4
    return dict(observed=True,owner=owner,complete=complete,rows=rows,
                same_at_all_points=(len(set(values))==1) if complete else None,
                ft2_fields_at_all_points=all(r['fields']['frame_fields']==[2,2] for r in rows) if complete else None,
                txpd_observed=False,scope='four bracketed first-window positions only, no RF or delivery verdict')
