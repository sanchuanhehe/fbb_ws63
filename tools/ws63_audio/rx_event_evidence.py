"""Bounded native RX callback evidence; neither RF nor application delivery."""
import re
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


def linked_rx_events(assembly,symbols,link_map,enabled):
    """Selected ELF text bounds from nm/map, never the next label or data."""
    if type(enabled) is not bool:raise ValueError('explicit RX event selection required')
    if not enabled:
        aliases=[name for name in CALLBACKS if ' native_'+name in symbols]
        if aliases:
            if aliases!=[CALLBACKS[0]]:raise ValueError('unexpected RX event native aliases in ordinary build')
            # The always-on END reference fence is separate from optional RX
            # sampling. Accept only its fully audited original routing.
            native_event_fence_link(assembly)
        return {'scope':__doc__,'enabled':False,'full_acceptance':False}
    parsed=instructions(assembly);bounds={}
    names=CALLBACKS+tuple('native_'+n for n in CALLBACKS)+('evt_task_gle_iob_create',
        'parent_auth_retired','audio_service_session_rx_events_report')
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
        rows=[(a,op,args) for a,op,args in parsed if start<=a<start+size]
        if not size or not rows:raise ValueError('missing RX text body '+name)
        bounds[name]={'address':start,'size':size,'instructions':rows,
            'unresolved_indirect':[a for a,op,args in rows if op in ('jr','jalr')]}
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
    address=bounds['evt_task_gle_iob_isr_cbk']['address']
    creation=bounds['evt_task_gle_iob_create']['instructions']
    registration=[a for i,(a,op,args) in enumerate(creation[:-1])
                  if op=='l.li' and args=='a5,0x'+format(address,'x') and creation[i+1][1:]==('sw','a5,8(s0)')]
    if not registration:raise ValueError('RX ISR callback registration differs')
    return {'scope':'selected final ELF callback registration/delegation/report edges; not runtime, IRQ timing, ownership or RF proof',
        'enabled':True,'functions':bounds,'edges':found,'registration':registration,'full_acceptance':False}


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
