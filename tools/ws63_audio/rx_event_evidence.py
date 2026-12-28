"""Bounded native RX callback evidence; neither RF nor application delivery."""
import re
from bisect import bisect_left
from stack_audit import instructions
from secure_pcm_evidence import _row

def native_event_fence_link(disassembly,observed_dispatch=False):
    """Compiled native receipt routing only; no RF or full ISO reference proof."""
    from stack_audit import instructions
    def edges(name,target):
        m=re.search(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',disassembly,re.M|re.S)
        if not m:raise ValueError('missing EEQ fence function: '+name)
        return [a for a,op,args in instructions(m[1]) if op in ('j','j16','jal','jal16','jalr') and re.search(r'<'+re.escape(target)+r'>$',args)]
    checks={}
    dispatcher=('native_' if observed_dispatch else '')+'evt_task_gle_iob_isr_cbk'
    for suffix in ('evt_cbk','late_cbk','sket_cbk'):
        hook='evt_task_gle_iob_'+suffix;original='native_'+hook
        a=edges(hook,'ws63_native_iob_event_enter');b=edges(hook,original);c=edges(hook,'ws63_native_iob_event_leave')
        checks[suffix+'_ordered_single_forward']=len(a)==len(b)==len(c)==1 and a[0]<b[0]<c[0]
        checks[suffix+'_dispatch_interposed']=len(edges(dispatcher,hook))==1
        checks[suffix+'_no_recursion']=not edges(original,hook)
    if not all(checks.values()):raise ValueError('native EEQ fence edges failed: '+repr(checks))
    return dict(scope='compiled original callback receipt routing, not hardware/air/TX/RX/full ISO retirement',checks=checks)



CALLBACKS=('evt_task_gle_iob_evt_cbk','evt_task_gle_iob_rx_cbk','evt_task_gle_iob_isr_cbk')


def linked_rx_copy(assembly,symbols,enabled):
    """Check only the selected copy call within the exact receive text extent.

    This does not execute the ROM trampoline or prove memcpy timing, bounds,
    alignment or the failure/publication branch; those need separate evidence.
    """
    if type(enabled) is not bool:raise ValueError('explicit RX copy selection required')
    entries=re.findall(r'^([0-9a-f]+) ([0-9a-f]+) [tT] receive_descriptor$',symbols,re.M)
    if len(entries)!=1:raise ValueError('missing/ambiguous receive text')
    start,size=(int(v,16) for v in entries[0])
    rows=[(a,op,args) for a,op,args in instructions(assembly) if start<=a<start+size]
    if not size or not rows:raise ValueError('missing receive text body')
    sites=[a for a,op,args in rows if op in ('j','j16','jal','jal16','call','tail') and '<memcpy_s>' in args]
    if bool(sites)!=enabled:raise ValueError('native RX checked-copy selection differs')
    if enabled:
        addresses=re.findall(r'^([0-9a-f]+) A memcpy_s$',symbols,re.M)
        if addresses!=['0010aeb4'] or len(sites)!=1:raise ValueError('unique pinned WS63 ROM copy entry required')
        call=next(args for a,op,args in rows if a==sites[0])
        target=re.search(r'\b([0-9a-f]+) <memcpy_s>$',call)
        if not target or int(target[1],16)!=0x10aeb4:raise ValueError('checked-copy target differs from pinned ROM')

    return {'scope':'selected ELF receive-to-checked-copy edge only; not runtime safety/timing or RF proof',
        'enabled':enabled,'address':start,'size':size,'copy_sites':sites,'full_acceptance':False}


def linked_rx_events(assembly,symbols,link_map,enabled,*,turn_elf=None):
    """Selected ELF text bounds from nm/map, never the next label or data."""
    if type(enabled) is not bool:raise ValueError('explicit RX event selection required')
    if turn_elf is not None:
        if enabled:raise ValueError('TURN and 1440 RX observers cannot share the dispatcher')
        return _turn_link(assembly,symbols,link_map,turn_elf)
    if not enabled:
        aliases=[name for name in CALLBACKS if ' native_'+name in symbols]
        if aliases:
            if aliases!=[CALLBACKS[0]]:raise ValueError('unexpected RX event native aliases in ordinary build')
            # The always-on END reference fence is separate from optional RX
            # sampling. Accept only its fully audited original routing.
            native_event_fence_link(assembly)
        return {'scope':__doc__,'enabled':False,'full_acceptance':False}
    names=CALLBACKS+tuple('native_'+n for n in CALLBACKS)+('evt_task_gle_iob_create',
        'parent_auth_retired','audio_service_session_rx_events_report')
    bounds=_text_bounds(assembly,symbols,link_map,names)
    if any(bounds[n]['address']==bounds['native_'+n]['address'] for n in CALLBACKS):
        raise ValueError('RX native alias resolves to its wrapper')
    edges={name:('native_'+name,) for name in CALLBACKS}
    edges['native_evt_task_gle_iob_isr_cbk']=CALLBACKS[:2]+('evt_task_gle_iob_start_cbk',)
    edges['parent_auth_retired']=('audio_service_session_rx_events_report',)
    edges['audio_service_session_rx_events_report']=('audio_service_session_media_quiescent',)
    found={}
    for caller,targets in edges.items():
        for target in targets:
            sites=[a for a,op,args in bounds[caller]['instructions']
                   if op in ('j','j16','jal','jal16','call','tail') and '<'+target+'>' in args]
            if not sites:raise ValueError('RX linked edge absent: '+caller+' -> '+target)
            found[caller+' -> '+target]=sites
    return {'scope':'selected final ELF callback registration/delegation/report edges; not runtime, IRQ timing, ownership or RF proof',
        'enabled':True,'functions':bounds,'edges':found,'registration':_registration(bounds),'full_acceptance':False}


def _text_bounds(assembly,symbols,link_map,names):
    parsed=instructions(assembly);bounds={}
    for name in names:
        if name.startswith('native_'):
            aliases=re.findall(r'^([0-9a-f]+) T '+re.escape(name)+r'$',symbols,re.M)
            if len(aliases)!=1:raise ValueError('missing/ambiguous RX alias '+name)
            start=int(aliases[0],16);original=name.removeprefix('native_')
            entries=re.findall(r'^ \.text\.'+re.escape(original)+
                r'\n\s+(0x[0-9a-f]+)\s+(0x[0-9a-f]+) [^\n]*libbgtp\.a\(evt_task_gle_iob\.c\.obj\)$',link_map,re.M)
            entries=[int(z,16) for a,z in entries if int(a,16)==start]
            if len(entries)!=1:raise ValueError('missing/ambiguous RX input section '+name)
            size=entries[0]
        else:
            entries=re.findall(r'^([0-9a-f]+) ([0-9a-f]+) [tT] '+re.escape(name)+r'$',symbols,re.M)
            if len(entries)!=1:raise ValueError('missing/ambiguous RX text '+name)
            start,size=(int(v,16) for v in entries[0])
        rows=parsed[bisect_left(parsed,(start,)):bisect_left(parsed,(start+size,))]
        if not size or not rows:raise ValueError('missing RX text body '+name)
        bounds[name]={'address':start,'size':size,'instructions':rows,
            'unresolved_indirect':[a for a,op,args in rows if op in ('jr','jalr')]}
    return bounds


def _registration(bounds):
    address=bounds['evt_task_gle_iob_isr_cbk']['address']
    creation=bounds['evt_task_gle_iob_create']['instructions']
    registration=[a for i,(a,op,args) in enumerate(creation[:-1])
                  if op=='l.li' and args=='a5,0x'+format(address,'x') and creation[i+1][1:]==('sw','a5,8(s0)')]
    if len(registration)!=1:raise ValueError('RX ISR callback registration differs')
    return registration


def _turn_link(assembly,symbols,link_map,elf):
    """Two-window T only. The 1440-B observer and the ordinary profile stay disjoint."""
    import struct
    from firmware_equivalence import allocated_bytes
    prefix='evt_task_gle_iob_'
    isr=prefix+'isr_cbk'
    walk=prefix+'flush_and_free_txnode'
    pred=prefix+'status'
    clock='__wrap_dts_gle_read_cur_clock'
    original='native_'+walk
    stats=prefix+'statistics'
    raw='native_'+isr
    check='native_'+pred
    event='native_'+prefix+'evt_cbk'
    slots=('start_cbk','sket_cbk','late_cbk','evt_cbk','evt_cbk','rx_cbk')
    if [n for n in CALLBACKS if ' native_'+n in symbols]!=[CALLBACKS[0],isr]:
        raise ValueError('unexpected TURN dispatcher aliases')
    # Exact text extents. In particular, the following six pointers are data.
    names=[raw,check,original,event,clock,isr,pred,walk,stats,'native_'+prefix+'judge_flush',
           'ws63_native_tx_flush_clock','tx_retire_report','turn_report']
    names+=[prefix+n for n in (*dict.fromkeys(slots),'create','idle_event_int','ending_event_int',
            'tx_node_free','free_tx_prog_queue','process_rx_desc_isr','recv_data_isr','destory','env_deinit')]
    b=_text_bounds(assembly,symbols,link_map,names)
    def addr(n):return b[n]['address']
    def body(n):return b[n]['instructions']
    def need(ok,msg):
        if not ok:raise ValueError('TURN link mismatch: '+msg)
    need(len(set(map(addr,names)))==len(names),'aliased text')
    calls={}
    def edge(src,dst,count=1):
        found=re.findall(r'^([0-9a-f]+)(?: [0-9a-f]+)? [tTA] '+re.escape(dst)+r'$',symbols,re.M)
        need(len(found)==1,dst+' address')
        location=r'\b'+format(int(found[0],16),'x')+r' <'+re.escape(dst)+r'>$'
        sites=[pc for pc,op,args in body(src) if op in ('j','j16','jal','jal16','call','tail') and
               re.search(location,args)]
        need(len(sites)==count,src+' -> '+dst)
        calls[src+' -> '+dst]=sites
        return sites[0]
    edge(isr,raw,2)  # one transparent fallback and one observed branch
    edge(walk,original);edge(pred,check)
    end=addr(raw)+b[raw]['size']
    # RV32 permits a halfword-aligned function. Its six 32-bit table entries
    # start at the next word. Check both the linker's exact fill and the
    # address materialised by the original code, never scan for pointers.
    table=(end+3)&~3
    need(b[raw]['size']==0x34 and end%2==0,'dispatch text extent')
    if table!=end:
        fill=re.findall(r'^ \*fill\*\s+0x([0-9a-f]+)\s+0x2 ff\n \.rodata\.evt_task_gle_iob_isr_cbk$',link_map,re.M)
        need([int(x,16) for x in fill]==[end] and allocated_bytes(elf,end,2)==b'\xff\xff','dispatch alignment')
    hi,lo,index=struct.unpack('<3I',allocated_bytes(elf,addr(raw)+12,12))
    need(hi&4095==0x7b7 and lo&0xfffff==0x78793 and index==0x04a7851b and
         (hi&~4095)+((lo>>20)^2048)-2048==table,'dispatch lui/addi/index')
    mapped=re.findall(r'^ \.rodata\.evt_task_gle_iob_isr_cbk\n\s+0x([0-9a-f]+)\s+0x18 [^\n]*'
                      r'libbgtp\.a\(evt_task_gle_iob\.c\.obj\)$',link_map,re.M)
    need([int(x,16) for x in mapped]==[table],'dispatch table')
    targets=struct.unpack('<6I',allocated_bytes(elf,table,24))
    need(all(pc==edge(raw,prefix+name) for pc,name in zip(targets,slots)),'8/9 END and 10 RX')
    edge(prefix+'start_cbk','ws63_turn_arm_locked')
    edge(prefix+'destory','ws63_turn_retire_locked')
    edge(prefix+'env_deinit','ws63_turn_retire_locked',2)
    edge(prefix+'rx_cbk',prefix+'recv_data_isr')
    need(edge(event,prefix+'recv_data_isr') < edge(event,stats) <
         edge(event,'fsm_send_basic_msg_without_log'),'END RX, statistics, publication')
    edge(prefix+'recv_data_isr',prefix+'process_rx_desc_isr')
    edge(prefix+'process_rx_desc_isr','ws63_turn_rx_locked')
    edge(prefix+'ending_event_int',prefix+'idle_event_int')
    for caller,mode,back in ((prefix+'idle_event_int',1,1),('native_'+prefix+'judge_flush',0,2)):
        call=edge(caller,walk)
        i=next(i for i,row in enumerate(body(caller)) if row[0]==call)
        need(i>=back and body(caller)[i-back][1:]==('li','a1,'+str(mode)),caller+' mode')
    returned={}
    edge(clock,'dts_gle_read_cur_clock')
    need(any(args=='136576 <dts_gle_read_cur_clock>' for _,_,args in body(clock)),'ROM clock')
    for caller,offset,hook in ((stats,8,'ws63_turn_stats_clock'),(original,12,'ws63_native_tx_flush_clock')):
        call=edge(caller,clock)
        i=next(i for i,r in enumerate(body(caller)) if r[0]==call)
        returned[caller]=addr(caller)+offset
        need(i+1<len(body(caller)) and body(caller)[i+1][0]==returned[caller],caller+' return PC')
        guard=[i for i,(_,op,args) in enumerate(body(clock)) if (op,args)==('l.li',f'a5,0x{addr(caller):x}')]
        need(len(guard)==1 and body(clock)[guard[0]+1][1:]==('addi',f'a5,a5,{offset}'),caller+' guard')
        site=edge(clock,hook)
        need(any(body(clock)[guard[0]][0]<pc<site and op=='bne' and args.startswith('a5,s1,')
                 for pc,op,args in body(clock)),caller+' comparison')
    need(edge(original,pred)<edge(original,'list_pop')<edge(original,prefix+'tx_node_free'),'pop order')
    need([(op,args) for _,op,args in body(check) if op in ('lhu','andi','srli')][-5:]==[
        ('lhu','a4,10(a5)'),('andi','a4,a4,128'),('lhu','a0,8(a5)'),('srli','a0,a0,0x7'),
        ('andi','a0,a0,1')],'original TXPD predicate')
    edge('ws63_native_tx_flush_clock','ws63_turn_first_locked')
    edge(prefix+'tx_node_free','ws63_turn_free_locked')
    edge(prefix+'free_tx_prog_queue',prefix+'tx_node_free')
    edge('tx_retire_report','turn_report')
    edge('turn_report','ws63_turn_closed')
    native_event_fence_link(assembly,True)
    return dict(scope='TURN v1 link only. No runtime clock, delivery or air result.',
                enabled=False,vendor_turn_version=1,full_acceptance=False,
                registration=_registration(b),dispatch_table=table,dispatch_targets=targets,
                clock_returns=returned,edges=calls,
                functions={n:[addr(n),b[n]['size']] for n in names})


def native_rx_events_observation(data,role):
    if type(role) is not int or role not in (0,1):raise ValueError('explicit G0/T1 role required')
    header=_row(data,'RX_EVENTS','generation result end_calls data_calls d5 d6 d7 d8 d9 d10 samples skipped overflow invalid_post saturated irq','PCM')
    end=_row(data,'RX_EVENTS_END','generation samples result irq','PCM')
    auth=_row(data,'PARENT_AUTH_RETIRED','generation irq','CTRL')
    row_fields='i generation handle event kind ordinal role info post_owner origin_irq entered_us left_us irq'
    point_fields='i side status raw env_event processed total secondary cursor buffer valid irq'
    matches=list(re.finditer(rb'^\[AUDIOPCM\] RX_EVENT [^\r\n]*\r?$',data,re.M))
    point_matches=list(re.finditer(rb'^\[AUDIOPCM\] RX_EVENT_POINT [^\r\n]*\r?$',data,re.M))
    raw_rows=[m[0] for m in matches];raw_points=[m[0] for m in point_matches]
    rows=[_row(line,'RX_EVENT',row_fields,'PCM') for line in raw_rows]
    points=[_row(line,'RX_EVENT_POINT',point_fields,'PCM') for line in raw_points]
    checks={'single_retired_report':False,'bounded_counts':False,'complete_rows':False,
        'identities_and_clock':False,'sampling_policy':False,'raw_points':False}
    records=[]
    if header and end and auth:
        generation=header['generation'];n=header['samples'];calls=[header['end_calls'],header['data_calls']]
        selected=sum(min(v,20)+v//32 for v in calls)
        checks['single_retired_report']=(0<generation<2**32 and auth['generation']==end['generation']==generation and
            auth['irq']==header['irq']==end['irq']==header['result']==end['result']==0 and
            0<=data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ')<data.find(b'[AUDIOPCM] RX_EVENTS ')<data.find(b'[AUDIOPCM] RX_EVENTS_END ') and
            b'[AUDIOPCM] RX_EVENT_READ_FAIL ' not in data)
        counters='end_calls data_calls d5 d6 d7 d8 d9 d10 skipped overflow invalid_post'.split()
        checks['bounded_counts']=(0<=n<=48 and end['samples']==n and header['saturated']==0 and
            all(0<=header[k]<2**32 for k in counters) and
            n+header['overflow']==selected and header['skipped']==sum(calls)-selected and
            (not header['overflow'] or n==48))
        checks['complete_rows']=(len(rows)==data.count(b'[AUDIOPCM] RX_EVENT ')==n and all(rows) and
            len(points)==data.count(b'[AUDIOPCM] RX_EVENT_POINT ')==2*n and all(points))
        if checks['complete_rows']:
            checks['complete_rows']=all(data.find(b'[AUDIOPCM] RX_EVENTS ')<m.start()<
                data.find(b'[AUDIOPCM] RX_EVENTS_END ') for m in matches+point_matches)
            checks['complete_rows'] &= all(matches[i].start()<point_matches[2*i].start()<point_matches[2*i+1].start() and
                (i+1==n or point_matches[2*i+1].start()<matches[i+1].start()) for i in range(n))
            checks['identities_and_clock']=all(r['i']==i and r['generation']==generation and r['role']==role and
                r['kind'] in (0,1) and r['info'] in (0,1) and r['post_owner'] in (0,1) and r['origin_irq'] in (0,1) and
                r['irq']==0 and 0<=r['handle']<65535 and 0<=r['event']<65536 and
                0<r['entered_us']<=r['left_us']<2**64 and (not i or r['entered_us']>=rows[i-1]['entered_us'])
                for i,r in enumerate(rows))
            checks['identities_and_clock'] &= sum(not r['post_owner'] for r in rows)==header['invalid_post']
            ordinals=[0,0];policy=True
            for r in rows:
                k=r['kind']
                if k not in (0,1):policy=False;continue
                expected=ordinals[k]+1 if ordinals[k]<20 else 32 if ordinals[k]==20 else ordinals[k]+32
                policy=policy and r['ordinal']==expected and r['ordinal']<=calls[k]
                ordinals[k]=r['ordinal']
            checks['sampling_policy']=policy
            valid=True
            for j,p in enumerate(points):
                i=j//2;side=j%2
                widths={'status':65536,'raw':2048,'env_event':65536,'processed':256,'total':256,
                        'secondary':16,'cursor':256,'buffer':256,'valid':256}
                valid=valid and p['i']==i and p['side']==side and p['irq']==0 and all(0<=p[k]<z for k,z in widths.items())
                if side and not rows[i]['post_owner']:
                    valid=valid and all(p[k]==0 for k in widths)
                else:
                    mask=p['valid'];valid=valid and bool(mask&1) and (not mask&16 or bool(mask&8))
                    if not mask&2:valid=valid and p['total']==0
                    if not mask&4:valid=valid and p['secondary']==0
                    if not mask&8:valid=valid and p['status']==p['raw']==p['buffer']==0
                if side:
                    before=points[j-1]
                    records.append(dict(rows[i],before=before,after=p,
                        observed_span_us=rows[i]['left_us']-rows[i]['entered_us'],
                        snapshot_difference_mod256=(before['total']-before['processed'])%256))
            checks['raw_points']=valid
    consistent=all(checks.values())
    return {'scope':'bounded raw native callback observations; spans include instrumentation/interrupts, snapshot differences are NOT the original actual receive argument, formal delivery or root cause',
        'observation_consistent':consistent,'checks':checks,'header':header,'end':end,'samples':records,
        'maximum_observed_callback_span_us':max((r['observed_span_us'] for r in records),default=None) if consistent else None,
        'sample_policy_complete':consistent and header['overflow']==0,
        'all_sampled_points_complete':bool(points) and all((p['valid']&31)==31 for p in points) if consistent else False,
        'full_acceptance':False}
