#!/usr/bin/env python3
"""Read-only native EEQ receipt accounting, not TX/RX/ISO/media acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
from channel_map_evidence import _rows,IDENTITY,campaign as map_campaign
from pcm_session_evidence import pcm_boot_epoch

FIELDS='version parent child role handle installation result next settled normal late skipped cancelled active fault pending completed irq'.split()


def board(data,identity):
    rows,wellformed=_rows(data,'NATIVE_EVENT_FENCE',FIELDS)
    checks=dict(one_complete_record=wellformed and len(rows)==1,exact_owner=False,valid_receipts=False,
                all_native_references_retired=False,receipt_equation=False)
    if checks['one_complete_record']:
        q=rows[0]
        checks['exact_owner']=bool(identity) and all(q[k]==identity[k] for k in IDENTITY)
        checks['valid_receipts']=(q['version']==1 and q['result']==q['fault']==q['irq']==0 and
            0<q['next']<2**64 and 0<=q['settled']<=q['next'] and
            all(0<=q[k]<2**32 for k in ('normal','late','skipped','cancelled','pending','completed')) and 0<=q['active']<=32)
        checks['all_native_references_retired']=q['next']==q['settled'] and q['pending']==q['completed']==q['active']==0
        checks['receipt_equation']=q['next']==sum(q[k] for k in ('normal','late','skipped','cancelled'))
    return dict(checks=checks,rows=rows,observation_pass=all(checks.values()),full_acceptance=False)



def anomaly(data,parent,child,role,version=0):
    """First owned non-normal receipt; evidence integrity is not allnormal."""
    from secure_pcm_evidence import _row
    import re
    if type(version) is not int or version not in (0,1):raise ValueError('typed native anomaly revision0/1 required')
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,child)) or type(role) is not int or role not in (0,1):raise ValueError('exact native anomaly owners required')
    present=b'] NATIVE_EVENT_ANOMALY ' in data or b'] NATIVE_EVENT_ANOMALY_CONTEXT ' in data
    if not version:return dict(selected=False,observation_pass=not present,full_acceptance=False)
    hfields='version parent role handle installation result seen capacity omitted saturated valid completed kind event group group_valid next settled pending completed_before active_before native_result active_after cpu_time_valid irq'
    cfields='version parent installation captured_parent captured_installation captured_role captured_handle program_event local fine remote matched map_valid revision effective reference age_us lease_sequence lease_held lease_intent irq'
    h=_row(data,'NATIVE_EVENT_ANOMALY',hfields,'CTRL');c=_row(data,'NATIVE_EVENT_ANOMALY_CONTEXT',cfields,'CTRL')
    maps=re.findall(rb'^\[AUDIOCTRL\] NATIVE_EVENT_ANOMALY_CONTEXT [^\r\n]*\bmap=([0-9a-f]{20})(?: |\r?$)',data,re.M)
    if c is not None:c['map_hex']=maps[0].decode() if len(maps)==1 else None
    f=_row(data,'NATIVE_EVENT_FENCE',' '.join(FIELDS),'CTRL');checks={};exercised=False
    checks['one_owned_record']=bool(h and c and f and h['version']==c['version']==1 and
        h['parent']==c['parent']==f['parent']==parent and f['child']==child and h['role']==f['role']==role and
        h['handle']==f['handle'] and 0<h['handle']<65535 and h['installation']==c['installation']==f['installation']>0 and
        h['result']==h['cpu_time_valid']==h['irq']==c['irq']==0 and c.get('scope')=='last-program-snapshot-not-callback-time')
    if checks['one_owned_record']:
        exercised=bool(h['valid'])
        checks['valid_native_receipts']=f['version']==1 and f['result']==f['fault']==f['irq']==0 and 0<=f['settled']<=f['next']<2**64 and all(0<=f[k]<2**32 for k in ('normal','late','skipped','cancelled','pending','completed')) and f['next']==sum(f[k] for k in ('normal','late','skipped','cancelled'))
        flags='valid completed group_valid'.split();ctxflags='matched map_valid lease_held lease_intent'.split()
        checks['typed_bounds']=all(0<=h[k]<=1 for k in flags) and all(0<=c[k]<=1 for k in ctxflags) and h['saturated']==0 and 0<=h['seen']<2**32 and -2**31<=h['native_result']<2**31 and all(0<=h[k]<2**64 for k in ('group','next','settled')) and all(0<=h[k]<2**32 for k in ('pending','completed_before')) and all(0<=h[k]<256 for k in ('active_before','active_after'))
        checks['counter_coverage']=h['capacity']==1 and h['omitted']==max(0,h['seen']-1) and h['seen']==f['late']+f['skipped']
        if exercised:
            checks['first_identity']=h['seen']>0 and h['completed']==1 and h['native_result']==0 and h['kind'] in (1,2) and 0<=h['event']<65536 and h['group_valid']==1 and h['settled']<=h['group']<h['next'] and h['group']%65536==h['event'] and h['group']-h['settled']<32 and h['pending']&(1<<(h['group']-h['settled']))!=0
            checks['pending_identity']=h['next']<=f['next'] and 0<=h['next']-h['settled']<=32 and h['pending'].bit_count()==h['active_before'] and h['pending']&h['completed_before']==0 and (h['pending']|h['completed_before'])<(1<<(h['next']-h['settled']))
            checks['captured_owner']=c['captured_parent']==parent and c['captured_installation']==h['installation'] and c['captured_handle']==h['handle'] and c['captured_role']==role
            checks['snapshot_shape']=all(0<=c[k]<2**30 for k in ('local','remote','effective')) and 0<=c['fine']<125 and 0<=c['program_event']<65536 and all(0<=c[k]<2**32 for k in ('revision','reference','lease_sequence')) and 0<=c['age_us']<2**64 and (not c['matched'] or c['program_event']==h['event']) and bool(re.fullmatch('[0-9a-f]{20}',str(c.get('map_hex',''))))
        else:
            checks['explicit_unexercised']=h['seen']==0 and all(h[k]==0 for k in ('completed','kind','event','group','group_valid','next','settled','pending','completed_before','active_before','native_result','active_after')) and all(c[k]==0 for k in cfields.split() if k not in ('version','parent','installation','irq')) and c.get('map_hex')=='00000000000000000000'
    return dict(selected=True,record=h,context=c,fence=f,checks=checks,exercised=exercised,
        observation_pass=all(checks.values()),callback_CPU_time_available=False,all_non_normal_captured=bool(h and h['seen']<=1 and not h['saturated']),
        program_context_matches=bool(exercised and c and c['matched']),all_native_events_normal=bool(f and f['normal']==f['next'] and f['late']==f['skipped']==0),
        scope='First non-normal original callback identity; latest-program context only,match flag explicit. No actual callback CPU time,air cause,per-SDU delivery or qualification.',full_acceptance=False)


def event_source(data,parent,child,role,version=0):
    """First LATE live IRQ entry and already-read clock; never a media verdict."""
    from secure_pcm_evidence import _row
    import re
    if type(version) is not int or version not in (0,1):raise ValueError('typed event source0/1 required')
    tag=b'NATIVE_EVENT_SOURCE '
    if not version:return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    fields='version parent installation result valid joined captured_parent captured_installation handle role event fine info0 info4 caller queue_result index capacity word0 word1 clock_result sequence coarse before_us after_us captured_us saturated label irq'
    s=_row(data,'NATIVE_EVENT_SOURCE',fields,'CTRL');a=anomaly(data,parent,child,role,1)
    h=a.get('record');c=a.get('context');checks={}
    complete_lines=re.findall(rb'^\[AUDIOCTRL\] NATIVE_EVENT_SOURCE [^\r\n]+\r?\n',data,re.M)
    checks['one_owned_record']=bool(len(complete_lines)==1 and s and h and s['version']==1 and s['result']==s['irq']==0 and s['parent']==parent and
        s['installation']==h['installation'] and s.get('scope')=='first-LATE-live-IRQ-queue-and-last-native-entry-clock' and a['observation_pass'])
    exercised=bool(h and h['valid'] and h['kind']==1)
    if checks['one_owned_record']:
        if not exercised:
            checks['explicit_unexercised']=all(s[k]==0 for k in fields.split() if k not in ('version','parent','installation','result','irq'))
        else:
            checks['callback_identity']=s['valid']==s['joined']==1 and s['captured_parent']==parent and s['captured_installation']==s['installation'] and s['handle']==h['handle'] and s['role']==role and s['event']==h['event'] and s['caller']==0x139330
            checks['live_queue_type7']=s['queue_result']==0 and 0<=s['index']<s['capacity']<=255 and 0<=s['word0']<2**32 and 0<=s['word1']<2**32 and bool(s['word0']&0x80000000) and ((s['word0']>>25)&63)==7 and 0<=s['label']<65536 and ((s['word0']>>16)&255)==(s['label']&255)
            checks['existing_ISR_bracket']=s['clock_result']==0 and s['saturated']==0 and 0<s['sequence']<2**32 and 0<=s['coarse']<2**30 and 0<s['before_us']<=s['after_us']<=s['captured_us']<2**64
            checks['scheduled_info']=0<=s['info0']<2**30 and 0<=s['info4']<2**32 and 0<=s['fine']<65536 and (not c['matched'] or (s['info0']==c['local'] and s['fine']%125==c['fine']))
    complete=all(checks.values());delta=None
    if complete and exercised:
        delta=(s['coarse']-s['info0'])&((1<<30)-1)
        if delta>=1<<29:delta-=1<<30
    return dict(selected=True,record=s,checks=checks,exercised=exercised,observation_pass=complete,
        native_clock_transaction_wall_us=s['after_us']-s['before_us'] if complete and exercised else None,
        since_native_readout_wall_us=s['captured_us']-s['after_us'] if complete and exercised else None,
        native_coarse_minus_scheduled_ticks=delta,root_cause_proven=False,air_result_proven=False,
        scope='raw queue type7 and first adapter observation, prior ISR entry read bracket; not callback entry WCET, RF, cross-device time or physical error bound',full_acceptance=False)


def period_cost(data,parent,child,role,version=0):
    """Exact update target preparation intervals; never EEQ commit/air time.

    Joins transaction, native target and first anomaly by full group/owner and
    local target, not merely an equal16-bit event. Missing evidence stays FAIL.
    """
    import re
    from empty_update_evidence import rows,NATIVE,APPLIED
    if type(version) is not int or version not in (0,1,2):raise ValueError('typed period cost0/1/2 required')
    present=b'] IOB_UPDATE_COST ' in data
    if not version:return dict(selected=False,observation_pass=not present and b'] IOB_UPDATE_EEQ ' not in data,full_acceptance=False)
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,child)) or type(role) is not int or role not in (0,1):
        raise ValueError('exact update owners required')
    fields='version index parent child installation handle lease event tick fine mask invalid callback_irq install_enter_us install_return_us native_enter_us native_return_us wrapper_return_us programmed_us native_result wrapper_result scope irq'.split()
    checks={};records=[];native=[];applied=[];error=None
    try:
        records=rows(data,'IOB_UPDATE_COST',fields,('scope',))
        native=rows(data,'IOB_UPDATE_NATIVE',NATIVE,('map',))
        applied=rows(data,'IOB_UPDATE_APPLIED',APPLIED)
    except (ValueError,UnicodeError) as e:error=str(e)
    complete=re.findall(rb'^\[AUDIOCTRL\] IOB_UPDATE_COST [^\r\n]+\r?\n',data,re.M)
    checks['complete_unique_records']=not error and len(complete)==len(records)==len(native)==len(applied)==2
    first=anomaly(data,parent,child,role,1)
    checks['anomaly_owner']=first['observation_pass']
    samples=[]
    if checks['complete_unique_records']:
        checks['ordered_indices']=[r['index'] for r in records]==[0,1] and [r['index'] for r in native]==[0,1] and [r['index'] for r in applied]==[0,1]
        for c,n,a in zip(records,native,applied):
            identity=(c['version']==a['version']==n['version']==1 and c['parent']==a['parent']==parent and
                c['child']==a['epoch']==child and a['role']==role and
                c['index']==n['index']==a['index'] and c['installation']==n['installation'] and
                0<c['installation']<2**32 and c['lease']==n['lease'] and 0<c['lease']<2**32 and
                c['event']==n['event']==(a['origin']&65535) and 0<a['origin']<2**39 and a['origin']==n['last_old']+1 and
                c['handle']==n['handle'] and 0<c['handle']<65536 and
                c['handle']==(first.get('record') or {}).get('handle') and
                c['tick']==n['tick'] and 0<=c['tick']<2**30 and c['fine']==n['fine'] and 0<=c['fine']<125 and
                c['programmed_us']==n['programmed_us'] and c['scope']=='prepare-wall-not-EEQ-commit' and c['irq']==0)
            times=[c[k] for k in ('install_enter_us','install_return_us','native_enter_us','native_return_us','wrapper_return_us')]
            ordered=all(type(t) is int and 0<t<2**64 for t in times) and times==sorted(times) and times[0]<=c['programmed_us']<=times[1]
            phases=dict(install_us=times[1]-times[0],pre_native_us=times[2]-times[1],
                original_native_us=times[3]-times[2],post_native_us=times[4]-times[3],total_us=times[4]-times[0]) if ordered else None
            ok=identity and ordered and c['mask']==31 and c['invalid']==0 and c['callback_irq'] in (0,1) and c['native_result']==c['wrapper_result']==n['fault']==0
            checks['sample_'+str(c['index'])]=bool(ok)
            samples.append(dict(record=c,origin=a['origin'],identity_match=identity,ordered=ordered,wall=phases))
    matches=[]
    if first.get('exercised') and first['observation_pass']:
        h,x=first['record'],first['context']
        for s in samples:
            c=s['record']
            if s['identity_match'] and x['matched'] and c['installation']==h['installation'] and s['origin']==h['group'] and c['event']==h['event'] and c['tick']==x['local'] and c['fine']==x['fine'] and c['lease']==x['lease_sequence']:
                matches.append(dict(index=c['index'],group=s['origin'],event=c['event'],kind=h['kind'],lease=c['lease'],
                    scope='same first effective update event,not causal proof'))
    push={}
    if version==2:
        push=eeq_push(data,samples);checks['EEQ_push_integrity']=push['observation_pass']
    elif b'] IOB_UPDATE_EEQ ' in data:checks['undeclared_EEQ_push']=False
    return dict(**({'eeq_push':push} if version==2 else {}),selected=True,checks=checks,error=error,records=records,samples=samples,
        first_anomaly_update_matches=matches,observation_pass=all(checks.values()),
        root_cause_proven=False,full_acceptance=False,
        scope=('six TCXO samples per target including post-original-push readback; observer cost included,not exact HW/RF time or WCET' if version==2 else 'five added TCXO samples per target prepare; includes IRQ/preemption and observer cost; excludes subsequent EEQ push/hardware and is not WCET'))


def eeq_push(data,samples):
    """Original push returned + bounded queue readback; no exact HW/RF time."""
    import re
    from empty_update_evidence import rows
    fields='version index parent child installation handle lease event tick fine seen done invalid overflow callback_irq node configuration word12 word16 word20 word28 sed_index sed_offset offset capacity before after urgent entry0 entry1 entry2 control return_us scope irq'.split()
    records=[];error=None;checks={};joined=[]
    try:records=rows(data,'IOB_UPDATE_EEQ',fields,('scope',))
    except (ValueError,UnicodeError) as e:error=str(e)
    complete=re.findall(rb'^\[AUDIOCTRL\] IOB_UPDATE_EEQ [^\r\n]+\r?\n',data,re.M)
    checks['complete_unique']=not error and len(complete)==len(records)==len(samples)==2 and [r['index'] for r in records]==[0,1]
    if checks['complete_unique']:
        for r,s in zip(records,samples):
            c=s['record'];identity=all(r[k]==c[k] for k in ('index','parent','child','installation','handle','lease','event','tick','fine'))
            widths=all(type(r[k]) is int and 0<=r[k]<2**16 for k in ('word28','sed_index','sed_offset','entry0','entry1','entry2'))
            metadata=(r['version']==1 and r['seen']==r['done']==r['callback_irq']==1 and r['invalid']==r['overflow']==r['irq']==0 and
                r['scope']=='post-original-push-readback-not-HW-time' and 0<r['node']<2**32 and r['node']%4==0 and
                0<r['configuration']<2**32 and r['configuration']%4==0 and r['word12']==r['tick'] and
                r['word16']==(r['tick']&0x7ffffff) and 0<r['word20']<2**32 and
                r['offset']%2==0 and 0<=r['offset']<2**16 and 0<r['capacity']<256 and
                0<=r['before']<r['capacity'] and r['after']==(r['before']+1)%r['capacity'] and r['urgent'] in (0,1) and
                0<=r['control']<2**32 and 0<c['wrapper_return_us']<=r['return_us']<2**64)
            # bit7 may already reflect hardware progress; no invented status.
            readback=(widths and (r['entry0']&0xff7f)==((r['word16']&255)<<8 | (r['word28']&127)) and
                r['entry1']==r['sed_offset']+196*r['sed_index'] and r['entry2']&3==2)
            checks['push_'+str(r['index'])]=bool(identity and metadata and readback)
            joined.append(dict(record=r,origin=s['origin'],identity_match=identity,readback_fields_match=readback,
                wrapper_to_push_return_us=r['return_us']-c['wrapper_return_us'],
                install_to_push_return_us=r['return_us']-c['install_enter_us']))
    return dict(checks=checks,records=records,error=error,samples=joined,observation_pass=all(checks.values()),
        scope='one extra TCXO after original ROM push per target; bounded live EEQ readback,not instantaneous HW commit/RF or WCET',full_acceptance=False)


def period_irq_clock(data,cost,version=0):
    """Existing ISR clock copies, not new samples or physical time bounds."""
    import re
    from empty_update_evidence import rows
    if type(version) is not int or version not in (0,1):raise ValueError('typed period IRQ clock0/1 required')
    tag=b'] IOB_UPDATE_IRQ_CLOCK '
    if not version:return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    fields='version index parent child installation handle lease event tick fine phase seen result sequence coarse before_us after_us at_us saturated scope irq'.split()
    records=[];error=None;checks={};samples=[]
    try:records=rows(data,'IOB_UPDATE_IRQ_CLOCK',fields,('scope',))
    except (ValueError,UnicodeError) as e:error=str(e)
    complete=re.findall(rb'^\[AUDIOCTRL\] IOB_UPDATE_IRQ_CLOCK [^\r\n]+\r?\n',data,re.M)
    checks['complete_unique']=not error and len(records)==len(complete)==data.count(tag)==4 and [(r['index'],r['phase']) for r in records]==[(0,0),(0,1),(1,0),(1,1)]
    checks['original_cost_and_push']=cost.get('observation_pass') is True and cost.get('eeq_push',{}).get('observation_pass') is True
    if checks['complete_unique'] and checks['original_cost_and_push']:
        for r in records:
            c=cost['samples'][r['index']]['record'];push=cost['eeq_push']['samples'][r['index']]['record'];phase=r['phase'];t=push['return_us'] if phase else c['install_enter_us']
            identity=all(r[k]==c[k] for k in ('index','parent','child','installation','handle','lease','event','tick','fine')) and r['at_us']==t
            clock=(r['version']==r['seen']==1 and r['irq']==r['result']==r['saturated']==0 and
                0<r['sequence']<2**32 and 0<=r['coarse']<2**30 and 0<r['before_us']<=r['after_us']<=t<2**64 and
                r['scope']=='last-native-ISR-read-not-callback-entry')
            checks[f"sample_{r['index']}_{phase}"]=bool(identity and clock)
            delta=(r['coarse']-r['tick'])&((1<<30)-1)
            samples.append(dict(record=r,identity_match=identity,raw_pair_ordered=clock,
                native_coarse_minus_target_ticks=delta if delta<(1<<29) else delta-(1<<30),
                copy_after_native_readout_us=t-r['after_us'],native_readout_wall_us=r['after_us']-r['before_us'],
                physical_error_bound_verified=False))
    if len(samples)==4:
        for index in range(2):
            first,last=(samples[2*index+j]['record'] for j in (0,1))
            same=first['sequence']==last['sequence']
            checks[f'pair_{index}_native_read_identity']=last['sequence']>=first['sequence'] and (
                not same or all(first[k]==last[k] for k in ('coarse','before_us','after_us','saturated','result')))
            samples[2*index+1]['same_last_native_read']=same
    return dict(selected=True,records=records,samples=samples,checks=checks,error=error,
        observation_pass=all(checks.values()) and len(samples)==4,root_cause_proven=False,full_acceptance=False,
        scope='last existing native ISR read copied at two exact target marks;not necessarily current callback entry;no new latch/calibration,physical bound or air proof')


def period_irq_clock_linked(text,build):
    from kernel_context_evidence import image_layout,selected_functions
    from wake_budget_evidence import _sites
    bodies=selected_functions(image_layout(build),text,('period_cost_mark','ws63_native_eeq_push'))
    checks={n+'_resident_copy_once':len(_sites(b['instructions'],'ws63_native_llcp_irq_clock_read'))==1 for n,b in bodies.items()}
    checks['retired_output']=b'IOB_UPDATE_IRQ_CLOCK version=1' in (Path(build)/'ws63-audio.bin').read_bytes()
    if not all(checks.values()):raise ValueError('period IRQ clock actual selected edges missing: '+repr(checks))
    return dict(version=1,checks=checks,scope='selected actual FUNC edges to existing raw copier;original period cost audit separately retains one TCXO per mark/push and native call;not full CFG or timing',full_acceptance=False)


def period_cost_linked(text,build):
    import re
    from kernel_context_evidence import image_layout,selected_functions
    from wake_budget_evidence import _sites
    layout=image_layout(build)
    names=('period_cost_mark','period_install','evt_task_gle_iob_start_cbk','ws63_service_update_report')
    selected=selected_functions(layout,text,names);code={n:selected[n]['instructions'] for n in names}
    marks={n:_sites(code[n],'period_cost_mark') for n in names[1:3]}
    # GCC can outline the two argument moves into one local tail thunk, with
    # a second entry that preserves the caller's already prepared a2. Count
    # the FOUR returning calls only after verifying each bounded suffix ends
    # in the exact marker and does not touch a1/ra or call anything else.
    wrapper=code[names[2]];positions={a:i for i,(a,_,_) in enumerate(wrapper)};logical=[]
    for i,(at,op,arg) in enumerate(wrapper):
        if op not in ('jal','jal16','call') or not i:continue
        phase=re.fullmatch(r'a1,([1-4])',wrapper[i-1][2]) if wrapper[i-1][1]=='li' else None
        if not phase:continue
        body=[];direct=bool(re.search(r'<period_cost_mark>$',arg))
        if not direct:
            dest=re.fullmatch(r'(?:ra,)?([0-9a-f]+) <[^>]+>',arg)
            start=positions.get(int(dest[1],16)) if dest else None
            if start is None:continue
            body=wrapper[start:start+3]
            if body and body[0][1]=='mv' and re.fullmatch(r'a2,s\d+',body[0][2]):body=body[1:]
            if len(body)<2 or body[0][1]!='mv' or not re.fullmatch(r'a0,s\d+',body[0][2]) or body[1][1] not in ('j','j16') or not re.search(r'<period_cost_mark>$',body[1][2]):continue
        logical.append(dict(edge=int(phase[1]),site=at,direct=direct,thunk=body[:2]))
    ordered=sorted(logical,key=lambda r:r['edge']);native=_sites(wrapper,'native_evt_task_gle_iob_start_cbk')
    calls=' '.join(arg for _,_,arg in code[names[0]])
    checks=dict(one_TCXO=len(_sites(code[names[0]],'uapi_tcxo_get_us'))==1,
        install_mark=len(marks[names[1]])==1,wrapper_marks=[r['edge'] for r in ordered]==[1,2,3,4],
        original_native_retained=len(native)==1,
        native_bracket=bool(len(ordered)==4 and len(native)==1 and ordered[1]['site']<native[0]<ordered[2]['site']),
        no_print_allocate_radio=not any(s in calls for s in ('printk','malloc','alloc','clock_latch','clock_request')),
        retired_report=b'IOB_UPDATE_COST version=1' in (Path(build)/'ws63-audio.bin').read_bytes())
    if b'IOB_UPDATE_EEQ version=1' in (Path(build)/'ws63-audio.bin').read_bytes():
        push=selected_functions(layout,text,('ws63_native_eeq_push',))['ws63_native_eeq_push']['instructions']
        checks['one_original_push']=len(_sites(push,'evt_prog_push_eeq'))==1
        checks['one_post_push_TCXO']=len(_sites(push,'uapi_tcxo_get_us'))==1
        checks['no_push_print_allocate_radio']=not any(s in ' '.join(x[2] for x in push) for s in ('printk','malloc','alloc','clock_latch','clock_request'))
    if not all(checks.values()):raise ValueError('target update cost linked witnesses failed: '+repr(checks))
    return dict(checks=checks,mark_sites=marks,logical_wrapper_marks=ordered,scope='selected actual ELF call sites only,not whole path or hardware timing',full_acceptance=False)


def event_source_linked(text,build):
    """Selected final-ELF edges, plus pinned original ROM callback return PC."""
    from kernel_context_evidence import image_layout,selected_functions
    from compiled_evidence import edge
    layout=image_layout(build);names=('event_source_capture','ws63_native_iob_event_source_read',
        'ws63_native_llcp_irq_clock_read','event_source_report','evt_task_gle_iob_late_cbk')
    actual=[]
    for name in names:
        found=[f['name'] for f in layout['functions'] if f['name']==name or f['name'].startswith(name+'.')]
        if len(found)!=1:raise ValueError('one sized event source FUNC required: '+name)
        actual.append(found[0])
    selected=selected_functions(layout,text,actual);code={n:selected[a]['instructions'] for n,a in zip(names,actual)}
    calls=lambda n:' '.join(arg for _,_,arg in code[n])
    source_calls=calls(names[0]);getter_calls=calls(names[2])
    rom=Path(__file__).resolve().parents[2]/'artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin'
    raw=rom.read_bytes()
    checks=dict(pinned_ROM=hashlib.sha256(raw).hexdigest()=='22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db',
        original_callback_return=raw[0x3932e:0x39330]==bytes.fromhex('8297'),
        late_captures=edge(code[names[4]],actual[0]),late_preserves_original=edge(code[names[4]],'native_evt_task_gle_iob_late_cbk'),
        capture_reuses_ISR_clock=edge(code[names[0]],actual[2]),
        one_local_observation_clock=sum(1 for _,op,arg in code[names[0]] if op in ('jal','jal16','call') and arg.endswith('<uapi_tcxo_get_us>'))==1,
        capture_no_radio_or_dispatch=not any(v in source_calls for v in ('ws63_native_clock','dts_gle_read_cur_clock','osal_printk','malloc','fsm_send','evt_sched_')),
        copied_clock_has_no_clock_or_dispatch=not any(v in getter_calls for v in ('tcxo','dts_gle','native_clock','printk','malloc','fsm_')),
        retired_report_reads_owned=edge(code[names[3]],actual[1]))
    if not all(checks.values()):raise ValueError('event source linked/ROM boundary failed: '+repr(checks))
    return dict(version=1,checks=checks,selected=selected,scope='selected sized ELF functions and fixed ROM return instruction, not full CFG/WCET/queue hardware semantics',full_acceptance=False)


def anomaly_linked(text,build):
    from kernel_context_evidence import image_layout,selected_functions
    from compiled_evidence import edge
    names=('event_anomaly_enter','ws63_native_iob_event_enter','ws63_native_iob_event_leave','ws63_native_iob_event_anomaly_read','event_anomaly_report')
    layout=image_layout(build);actual=[]
    # Historical v1 images copied context in the capture function itself.
    # Keep their audit reproducible; a present shared helper is checked deeply.
    if any(f['name']=='event_snapshot_context' or f['name'].startswith('event_snapshot_context.') for f in layout['functions']):names+=('event_snapshot_context',)
    for name in names:
        matches=[f['name'] for f in layout['functions'] if f['name']==name or f['name'].startswith(name+'.')]
        if len(matches)!=1:raise ValueError('one sized anomaly FUNC required: '+name)
        actual.append(matches[0])
    selected=selected_functions(layout,text,actual);code={n:selected[a]['instructions'] for n,a in zip(names,actual)}
    calls=lambda n:' '.join(op for _,_,op in code[n])
    checks={n+'_present':bool(code[n]) for n in names}
    capture=calls(names[0])+(calls(names[5]) if len(names)==6 else '')
    checks.update(enter_copies_first=edge(code[names[1]],actual[0]),cold_report_reads_owned=edge(code[names[4]],actual[3]),original_receipt_preserved=edge(code[names[2]],'ws63_native_event_complete'),capture_no_clock_or_dispatch=not any(v in capture for v in ('uapi_tcxo','osal_printk','osal_kmalloc','fsm_send','ws63_native_llcp','ws63_native_clock','native_evt_')))
    if len(names)==6:checks['shared_context']=edge(code[names[0]],actual[5])
    elif 'event_snapshot_context' in capture:raise ValueError('shared context has no actual ELF FUNC boundary')
    if not all(checks.values()):raise ValueError('First-native-anomaly linked boundary missing/unsafe: '+str(checks))
    return dict(version=1,checks=checks,selected=selected,scope='sized FUNC instruction call-edge audit; C ownership tests separately cover semantics,not runtime or IRQ WCET',full_acceptance=False)


def cancel_trace(data,parent,child,role,version=0):
    """Two program CANCEL identities, separate from END/LATE/SKET and PCM."""
    if type(version) is not int or version not in (0,1):raise ValueError('typed CANCEL trace revision0/1 required')
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,child)) or type(role) is not int or role not in (0,1):raise ValueError('exact CANCEL trace owners required')
    tags=('NATIVE_CANCEL_SCOPE','NATIVE_CANCEL','NATIVE_CANCEL_CONTEXT')
    if not version:return dict(selected=False,observation_pass=not any(b'] '+t.encode()+b' ' in data for t in tags),full_acceptance=False)
    hf='version parent child role handle installation result seen used capacity omitted saturated cpu_time_valid irq'.split()
    rf='version slot parent installation role handle ordinal kind valid completed event group group_valid next settled pending completed_before active_before active_after original_result adapter_result info_word0 env80 irq'.split()
    cf='version slot parent installation program_event local fine remote matched map_valid revision effective reference age_us lease_sequence lease_held lease_intent'.split()
    headers,hvalid=_rows(data,tags[0],hf);records,rvalid=_rows(data,tags[1],rf);contexts,cvalid=_rows(data,tags[2],cf,(('map',20),));fences,fvalid=_rows(data,'NATIVE_EVENT_FENCE',FIELDS)
    h=headers[0] if len(headers)==1 else None;f=fences[0] if len(fences)==1 else None;checks={};samples=[]
    checks['exact_header']=bool(hvalid and fvalid and h and f and h['version']==f['version']==1 and
        h['parent']==f['parent']==parent and h['child']==f['child']==child and h['role']==f['role']==role and
        h['handle']==f['handle'] and 0<h['handle']<65535 and h['installation']==f['installation']>0 and
        h['result']==h['irq']==h['cpu_time_valid']==f['result']==f['fault']==f['irq']==0)
    if checks['exact_header']:
        checks['bounded_counts']=h['capacity']==2 and h['saturated']==0 and 0<=h['seen']<2**32 and h['used']==min(h['seen'],2) and h['omitted']==h['seen']-h['used'] and h['seen']==f['cancelled']
        checks['retired_fence']=0<f['next']==f['settled']==sum(f[k] for k in ('normal','late','skipped','cancelled'))<2**64 and all(0<=f[k]<2**32 for k in ('normal','late','skipped','cancelled')) and f['pending']==f['completed']==f['active']==0
        checks['complete_coverage']=h['omitted']==0
        checks['exact_records']=rvalid and cvalid and len(records)==len(contexts)==h['used'] and [r['slot'] for r in records]==[c['slot'] for c in contexts]==list(range(h['used']))
        previous=-1
        for r,c in zip(records,contexts):
            identity=(r['version']==c['version']==1 and r['parent']==c['parent']==parent and r['installation']==c['installation']==h['installation'] and r['role']==role and r['handle']==h['handle'] and r['ordinal']==r['slot']+1 and r['kind']==3 and r['valid']==r['completed']==r['group_valid']==1 and r['irq']==r['original_result']==r['adapter_result']==0)
            group=(0<=r['settled']<=r['group']==r['next']<f['next']<2**64 and previous<r['group'] and r['group']%65536==r['event'] and r['group']-r['settled']<32)
            pending=(all(0<=r[k]<2**32 for k in ('pending','completed_before','info_word0','env80')) and 0<=r['active_before']<=32 and 0<=r['active_after']<=32 and r['pending'].bit_count()==r['active_before'] and not r['pending']&r['completed_before'] and group and (r['pending']|r['completed_before'])<(1<<(r['group']-r['settled'])))
            context=(c['matched'] in (0,1) and c['map_valid'] in (0,1) and c['lease_held'] in (0,1) and c['lease_intent'] in (0,1) and all(0<=c[k]<2**30 for k in ('local','remote','effective')) and 0<=c['program_event']<65536 and 0<=c['fine']<125 and all(0<=c[k]<2**32 for k in ('revision','reference','lease_sequence')) and 0<=c['age_us']<2**64 and (not c['matched'] or c['program_event']==r['event']))
            samples.append(dict(record=r,context=c,checks=dict(identity=identity,group=group,pending=pending,context=context),native_stop_bit_set=bool(r['env80']&1),CPU_time_available=False));previous=r['group']
        checks['sample_integrity']=all(all(v['checks'].values()) for v in samples)
    return dict(selected=True,header=h,fence=f,samples=samples,checks=checks,observation_pass=all(checks.values()),
        all_cancellations_captured=all(checks.values()),
        scope='program CANCEL receipts; raw info_word0/env80 and last-program snapshot,not CPU time,upstream cause,air result or PCM cancellation',full_acceptance=False)


def cancel_linked(text,build):
    from kernel_context_evidence import image_layout,selected_functions
    from compiled_evidence import edge
    names=('cancel_observation_enter','cancel_observation_leave','event_snapshot_context','evt_task_gle_iob_cancel_cbk','ws63_native_iob_cancel_read','cancel_report')
    layout=image_layout(build);actual=[]
    for name in names:
        found=[v['name'] for v in layout['functions'] if v['name']==name or v['name'].startswith(name+'.')]
        if len(found)!=1:raise ValueError('one sized CANCEL FUNC required: '+name)
        actual.append(found[0])
    selected=selected_functions(layout,text,actual);code={n:selected[a]['instructions'] for n,a in zip(names,actual)}
    calls=' '.join(arg for n in names[:3] for _,_,arg in code[n])
    checks=dict(original_CANCEL_preserved=edge(code[names[3]],'native_evt_task_gle_iob_cancel_cbk'),enter=edge(code[names[3]],actual[0]),leave=edge(code[names[3]],actual[1]),shared_context=edge(code[names[0]],actual[2]),cold_getter=edge(code[names[5]],actual[4]),no_new_clock_dispatch_or_native_calls=not any(v in calls for v in ('uapi_tcxo','osal_printk','osal_kmalloc','fsm_send','ws63_native_llcp','ws63_native_clock','native_evt_')))
    if not all(checks.values()):raise ValueError('CANCEL trace linked boundary failed: '+str(checks))
    return dict(version=1,checks=checks,selected=selected,scope='actual sized FUNC/call edges,not full CFG/IRQ WCET or cancellation cause',full_acceptance=False)


def cancel_source_trace(data,parent,child,role,version,cancel):
    """Exact raw event+word12 join only; absent RAM evidence stays UNKNOWN."""
    if type(version) is not int or version not in (0,1):raise ValueError('typed RAM CANCEL source revision0/1 required')
    tags=('NATIVE_CANCEL_SOURCE_SCOPE','NATIVE_CANCEL_SOURCE')
    if not version:
        return dict(selected=False,observation_pass=not any(('[AUDIOCTRL] '+t+' ').encode() in data for t in tags),full_acceptance=False)
    fields='version parent child role handle installation result seen used capacity omitted saturated ram_only cpu_time_valid irq'.split()
    headers,valid=_rows(data,tags[0],fields)
    rows,rows_valid=_rows(data,tags[1],
        'version slot parent child role handle installation caller word12 word16 event fine byte28 byte29 byte30 byte31 irq'.split())
    checks=dict(header=valid and len(headers)==1,complete=False,owner=False,records=False,cancel_evidence=bool(cancel.get('selected') and cancel.get('observation_pass')))
    h=headers[0] if checks['header'] else None;matches=[]
    if h:
        checks['complete']=(h['version']==h['ram_only']==1 and h['result']==h['irq']==h['cpu_time_valid']==h['omitted']==h['saturated']==0 and
            h['capacity']==4 and 0<=h['seen']<2**32 and h['used']==h['seen']<=4)
        checks['owner']=(h['parent']==parent and h['child']==child and h['role']==role and 0<=h['handle']<65536 and 0<h['installation']<2**32 and
            bool(cancel.get('header')) and all(h[k]==cancel['header'][k] for k in ('parent','role','handle','installation')))
        checks['records']=(rows_valid and len(rows)==h['used'] and [r['slot'] for r in rows]==list(range(h['used'])) and all(
            r['version']==1 and r['irq']==0 and all(r[k]==h[k] for k in ('parent','child','role','handle','installation')) and
            0<r['caller']<2**32 and not r['caller']%2 and all(0<=r[k]<2**32 for k in ('word12','word16')) and
            all(0<=r[k]<65536 for k in ('event','fine')) and all(0<=r[k]<256 for k in ('byte28','byte29','byte30','byte31')) for r in rows))
        if checks['owner'] and checks['records'] and checks['cancel_evidence']:
            for receipt in cancel['samples']:
                c=receipt['record'];found=[r for r in rows if r['event']==c['event'] and r['word12']==c['info_word0']]
                unique=len(found)==1
                matches.append(dict(event=c['event'],group=c['group'],info_word0=c['info_word0'],
                    source=found[0] if unique else None,classification='unique-ram-enqueue-match' if unique else 'UNKNOWN',
                    candidate_count=len(found)))
    complete=all(checks.values())
    return dict(selected=True,header=h,rows=rows,checks=checks,observation_pass=complete,matches=matches,
        exercised=bool(matches),all_cancel_sources_matched=complete and all(x['source'] for x in matches),
        scope='RAM enqueue snapshot joined by same installation/event/raw word12; ROM-internal calls unobserved; caller interpretation needs actual ELF; not CPU time or air result',full_acceptance=False)


def cancel_source_linked(text,build):
    from kernel_context_evidence import image_layout,selected_functions
    from compiled_evidence import edge
    names=('ws63_native_cancel_enqueue','cancel_source_capture','ws63_native_iob_cancel_source_read','cancel_source_report',
           'es_finetimer_get_first_target_time','es_elt_cancel','es_task_insert','es_refresh_eeq_ready_list','evt_prog_program_eeq')
    layout=image_layout(build);actual=[]
    for name in names:
        found=[v['name'] for v in layout['functions'] if v['name']==name or v['name'].startswith(name+'.')]
        if len(found)!=1:raise ValueError('one sized CANCEL source FUNC required: '+name)
        actual.append(found[0])
    selected=selected_functions(layout,text,actual);code={n:selected[a]['instructions'] for n,a in zip(names,actual)}
    wrapper=code[names[0]];tail=wrapper[-1];callee='es_move_to_cancel_list'
    checks=dict(capture=edge(wrapper,actual[1]),original_called_once=sum(callee+'>' in args for _,_,args in wrapper)==1,
        original_tail=tail[1] in ('j','j16') and tail[2].endswith('<'+callee+'>') and int(tail[2].split()[0],16)==0x139f00,
        report_getter=edge(code[names[3]],actual[2]),
        all_five_RAM_callers_rebound=all(edge(code[n],actual[0]) and not edge(code[n],callee) for n in names[4:]),
        no_new_clock_queue_or_output=not any(v in ' '.join(a for _,_,a in code[names[1]]) for v in
            ('uapi_tcxo','osal_printk','fsm_send','osal_kmalloc','log_event','ws63_native_llcp')))
    if not all(checks.values()):raise ValueError('CANCEL source linked boundary failed: '+str(checks))
    sites=[];tails=[]
    for n in names[4:]:
        for i,(pc,op,arg) in enumerate(code[n]):
            if not arg.endswith('<'+actual[0]+'>'):continue
            if op in ('j','j16','tail'):tails.append(dict(function=n,pc=pc))
            elif op in ('jal','jal16','call') and i+1<len(code[n]):
                sites.append(dict(function=n,call_pc=pc,return_pc=code[n][i+1][0]))
    return dict(version=1,checks=checks,selected=selected,direct_return_sites=sites,tail_delegators=tails,
        scope='sized RAM instruction ranges; tail delegators retain their upstream RA; ROM-internal enqueue calls remain unobserved; no WCET/RF claim',full_acceptance=False)


def campaign(path):
    path=Path(path);metadata=json.loads((path/'campaign.json').read_text());maps=map_campaign(path);boards={}
    for serial,expected in metadata['expected_boards'].items():
        raw=(path/(serial+'.uart.bin')).read_bytes();data=raw[metadata.get('reset_offsets',{}).get(serial,0):]
        if expected.get('pcm_session_audit'):data,_=pcm_boot_epoch(data)
        else:
            start=data.find(b'[AUDIOCTRL] BOOT ');data=data[start:] if start>=0 else b''
        if (hashlib.sha256(raw).hexdigest()!=maps['inputs'][serial]['raw_sha256'] or
            hashlib.sha256(data).hexdigest()!=maps['inputs'][serial]['selected_sha256']):
            raise ValueError('UART changed between map and native event review')
        boards[serial]=board(data,maps['boards'][serial]['header'])
    return dict(scope=__doc__,source=str(path.resolve()),inputs=maps['inputs'],boards=boards,
        original_control_pass=maps['original_control_pass'],pair_live_map=maps['pair'],
        observation_pass=len(boards)==2 and maps['pair']['observation_pass'] and all(q['observation_pass'] for q in boards.values()),
        full_acceptance=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('campaign',type=Path);args=parser.parse_args()
    try:result=campaign(args.campaign)
    except (OSError,ValueError,KeyError,TypeError) as error:result=dict(observation_pass=False,error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
