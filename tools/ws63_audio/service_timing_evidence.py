"""Explicit legacy A8/R6 and periodic BODY conditional task timing witnesses.

No physical clock bound, calibrated latency, RF result or AUTO acceptance is
inferred. Host r1 dispatch and final application callbacks remain separate.
"""
import re
import argparse
import hashlib
import json
from pathlib import Path
from secure_pcm_evidence import _row
from rx_identity_evidence import conditional_task_window,rx_task_window_observation,rx_identity_observation
from tx_acceptance_evidence import acceptance_observation
from pcm_observation_evidence import native_tx_counter_observation,native_tx_origin_observation
from stack_audit import instructions
from service_tx_link import service_tx_submit_link


def linked_receive_admission(assembly,build=None,priority=False,revision=1,cold_control=False):
    if type(revision) is not int or revision not in (1,2):raise ValueError('explicit admission link revision required')
    if type(cold_control) is not bool:raise ValueError('explicit typed cold control link scope required')
    names=('bind_media','audio_service_session_pcm_bind_context','ws63_service_channel_media_context','media',
        'receive_admission','work','rx','rx_stop')+ (('due_owned',) if priority else ())
    if revision==2:names+=('audio_backend_stop_snapshot','report_totals','receive_admission_report')
    variants=lambda n,v:re.fullmatch(re.escape(n)+r'(?:\.(?:isra|constprop)\.\d+)?',v) is not None
    if build is not None:
        from kernel_context_evidence import image_layout,selected_functions
        layout=image_layout(build);resolved={};folded_report=None
        for n in names:
            found=[v['name'] for v in layout['functions'] if variants(n,v['name'])]
            if not found and n=='report_totals':
                # MULTI_CYCLES has only one report owner, so GCC can inline
                # totals/full into the cold report.part.N. Require a real,
                # unique FUNC and its known endpoint caller, never a label.
                found=[v['name'] for v in layout['functions'] if re.fullmatch(r'report\.part\.[0-9]+',v['name']) or
                    (cold_control and v['name']=='report')]
                if len(found)==1:folded_report=found[0]
            if len(found)!=1:raise ValueError('one actual admission ELF FUNC required: '+n)
            resolved[n]=found[0]
        if folded_report:
            found=[v['name'] for v in layout['functions'] if variants('pcm_endpoint_poll_owned',v['name'])]
            if len(found)!=1:raise ValueError('one actual folded report endpoint caller required')
            resolved['pcm_endpoint_poll_owned']=found[0]
        selected=selected_functions(layout,assembly,tuple(resolved.values()))
        code={n:selected[v]['instructions'] for n,v in resolved.items()}
    else:
        folded_report=None
        functions=re.findall(r'^[0-9a-f]+ <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
        bodies={n:[v for label,v in functions if variants(n,label)] for n in names}
        if any(len(v)!=1 for v in bodies.values()):raise ValueError('missing/ambiguous admission function')
        bodies={k:v[0] for k,v in bodies.items()}
        code={k:instructions(v) for k,v in bodies.items()}
    def sites(caller,callee):return [a for a,o,v in code[caller] if o in ('jal','jal16','call','j','j16','tail') and
        re.search(r'<'+re.escape(callee)+r'(?:\.(?:isra|constprop)\.\d+)?>$',v)]
    checks=dict(formal_backend_binds_context=bool(sites('bind_media','audio_service_session_pcm_bind_context')),
        session_uses_guarded_owner=bool(sites('audio_service_session_pcm_bind_context','ws63_service_channel_media_context')),
        binding_uses_same_media_owner=bool(sites('ws63_service_channel_media_context','media')),
        binding_checks_core_generation=bool(sites('media','audio_backend_generation')),
        gate_checks_core_generation=bool(sites('receive_admission','audio_backend_generation' if revision==1 else 'audio_backend_stop_snapshot')),
        gate_reads_actual_public_state=bool(sites('receive_admission','audio_get_state' if revision==1 else 'audio_backend_stop_snapshot')),
        gate_cancels_owned_copies=bool(sites('receive_admission','rx_stop')) and bool(sites('rx_stop','audio_periodic_stop')),
        ordinary_and_native_rx_consult_gate=all(sites(n,'receive_admission') for n in ('work','rx')),
        gate_no_indirect_native_tx_or_completion=not any(o=='jalr' or re.search(r'<[^>]*(?:ws63_native_|tx_done|backend_complete|printk|alloc|notify)[^>]*>',v) for _,o,v in code['receive_admission']))
    # Non-priority PCM may collect this helper away; selected deployments with
    # DUE_PRIORITY retain it. Never require a symbol that the caller did not use.
    if priority:checks['priority_consults_gate']=bool(sites('due_owned','receive_admission'))
    if revision==2:
        checks['quiet_reads_actual_core_stop']=bool(sites('report_totals','audio_backend_stop_snapshot'))
        checks['quiet_admission_uses_frozen_records']=not bool(sites('receive_admission_report','audio_backend_stop_snapshot'))
    if folded_report:
        checks['folded_quiet_has_endpoint_caller']=bool(sites('pcm_endpoint_poll_owned',folded_report))
    if not all(checks.values()):raise ValueError('receive admission call witness failed: '+repr(checks))
    result=dict(scope='selected ELF function call edges; not whole CFG/state/ROM proof, RF or PCM acceptance',checks=checks,full_acceptance=False)
    if folded_report:result['quiet_report_layout']=dict(kind='folded',function=folded_report,caller=resolved['pcm_endpoint_poll_owned'])
    return result


def stop_acceptance_observation(data):
    fields='version generation token current_generation state active before_us after_us clock_valid irq'
    r=_row(data,'STOP_ACCEPT',fields,'PCM')
    valid=bool(r and r.get('scope')=='core-lifetime-last-stop' and r['version']==1 and r['irq']==0 and r['active'] in (0,1) and r['clock_valid'] in (0,1) and
        all(0<=r[k]<2**32 for k in fields.split() if not k.endswith('_us')) and
        all(0<=r[k]<2**64 for k in ('before_us','after_us')) and 0<r['current_generation'] and 0<=r['state']<=7 and
        (0<r['generation']<=r['current_generation'] and r['token']>0 if r['token'] else
         r['generation']==r['before_us']==r['after_us']==r['clock_valid']==r['active']==0) and
        bool(r['clock_valid'])==(0<r['before_us']<=r['after_us']) and
        (r['generation']==r['current_generation'] and r['state']==5 and r['token']>0 if r['active'] else True))
    return dict(scope='atomic last local core STOP acceptance record; no parent association, protocol completion or RF timing',
        record=r,observation_pass=valid,known=bool(valid and r['token']),clock_witness=bool(valid and r['clock_valid']),full_acceptance=False)


def _receive_admission_v2(data,parent,base,periodic):
    fields=('version parent generation guarded closed closures cancelled state before_us after_us clock_valid '
        'stop_before_us stop_after_us stop_token stop_clock_valid before_target in_window after_deadline unknown late_ready samples irq')
    r=_row(data,'RX_ADMISSION_SCOPE',fields,'PCM');stop=stop_acceptance_observation(data);errors=[];records=[]
    sf='version slot parent generation token closure group target_us deadline_us stop_before_us stop_after_us timed ready status kind irq'
    def relation(v):
        if not v['timed'] or not 0<v['stop_before_us']<=v['stop_after_us']:return 3
        if v['stop_after_us']<v['target_us']:return 0
        if v['stop_before_us']>=v['deadline_us']:return 2
        if v['stop_before_us']>=v['target_us'] and v['stop_after_us']<v['deadline_us']:return 1
        return 3
    valid=bool(r and periodic and stop['observation_pass'] and r['version']==2 and r['parent']==parent and
        r['guarded']==1 and r['closed'] in (0,1) and r['irq']==0 and
        all(0<=r[k]<2**64 if k.endswith('_us') else 0<=r[k]<2**32 for k in fields.split()) and
        r['clock_valid'] in (0,1) and r['stop_clock_valid'] in (0,1) and
        r['cancelled']==sum(r[k] for k in ('before_target','in_window','after_deadline','unknown')) and
        r['late_ready']<=r['after_deadline'] and r['samples']==min(4,r['cancelled']) and
        r['cancelled']<=periodic['cancelled'] and periodic['used']==0)
    if valid and r['closures']:
        a=stop['record']
        valid &= (r['generation']>0 and r['state']==5 and r['cancelled']<=r['closures']*12 and r['stop_token']>0 and
            bool(r['clock_valid'])==(0<r['before_us']<=r['after_us']) and
            bool(r['stop_clock_valid'])==(0<r['stop_before_us']<=r['stop_after_us']) and
            (r['stop_after_us']<=r['before_us'] if r['clock_valid'] and r['stop_clock_valid'] else True) and
            r['generation']<=a['generation'] and
            (r['stop_token']==a['token'] and r['stop_before_us']==a['before_us'] and r['stop_after_us']==a['after_us']
             if r['generation']==a['generation'] else True))
    elif valid:
        valid &= all(r[k]==0 for k in fields.split() if k not in ('version','parent','guarded'))
    try:
        raw=re.findall(rb'^\[AUDIOPCM\] STOP_CANCEL [^\r\n]*\r?$',data,re.M)
        records=[_row(v,'STOP_CANCEL',sf,'PCM') for v in raw]
        if (not valid or len(records)!=r['samples'] or len(raw)!=data.count(b'[AUDIOPCM] STOP_CANCEL ') or
            any(v is None for v in records) or [v['slot'] for v in records]!=list(range(len(records)))):
            raise ValueError('missing/invalid admission or bounded cancellation records')
        identities=set();counts=[0]*4;late=0
        for v in records:
            if (v['version']!=1 or v['parent']!=parent or v['irq'] or not 0<v['generation']<=r['generation'] or
                not 0<v['token'] or not 0<v['closure']<=r['closures'] or v['timed'] not in (0,1) or
                v['ready'] not in (0,1) or v['status'] not in (0,1,2) or v['kind'] not in range(4) or
                any(not 0<=v[k]<2**64 if k.endswith('_us') or k=='group' else not 0<=v[k]<2**32 for k in sf.split()) or
                (not v['target_us']<v['deadline_us'] if v['timed'] else False) or relation(v)!=v['kind']):
                raise ValueError('cancel owner/clock/relation mismatch')
            if v['closure']==r['closures'] and (v['generation']!=r['generation'] or v['token']!=r['stop_token'] or
                v['stop_before_us']!=r['stop_before_us'] or v['stop_after_us']!=r['stop_after_us']):
                raise ValueError('last closure differs from accepted stop')
            identity=(v['closure'],v['group'])
            if identity in identities:raise ValueError('duplicated cancelled SDU')
            identities.add(identity);counts[v['kind']]+=1
            late+=v['kind']==2 and v['ready']==1 and v['status']==0
        if any(counts[i]>r[k] for i,k in enumerate(('before_target','in_window','after_deadline','unknown'))) or late>r['late_ready']:
            raise ValueError('bounded cancel subset exceeds totals')
    except (ValueError,TypeError,KeyError) as error:errors.append(str(error))
    return dict(scope='local STOP acceptance brackets and cancellation relations, not protocol completion or successful delivery; late_ready remains a missed deadline',
        version=2,record=r,periodic=periodic,stop=stop,cancel_records=records,errors=errors,observation_pass=bool(valid and not errors),
        fence_exercised=bool(valid and r['closures']),local_clock_witness=bool(valid and r['clock_valid'] and r['stop_clock_valid']),full_acceptance=False)


def receive_admission_observation(data,parent,revision=None):
    if type(parent) is not int or not 0<parent<2**32:raise ValueError('explicit parent generation required')
    fields='version parent generation guarded closed closures cancelled state before_us after_us clock_valid irq'
    r=_row(data,'RX_ADMISSION_SCOPE',fields,'PCM');periodic=_row(data,'RX_PERIODIC','cancelled used','PCM')
    valid=bool(r and periodic and r['version']==1 and r['parent']==parent and r['guarded']==1 and r['irq']==0 and
        all(0<=r[k]<2**32 for k in fields.split() if not k.endswith('_us')) and
        all(0<=r[k]<2**64 for k in ('before_us','after_us')) and r['closed'] in (0,1) and r['clock_valid'] in (0,1) and
        r['cancelled']<=periodic['cancelled'] and periodic['used']==0 and
        (r['closures'] and r['generation']>0 and r['state']==5 and r['cancelled']<=r['closures']*12 and
         (0<r['before_us']<=r['after_us'] if r['clock_valid'] else not (0<r['before_us']<=r['after_us'])) or
         not r['closures'] and all(r[k]==0 for k in ('generation','cancelled','state','before_us','after_us','clock_valid','closed'))))
    if revision is None:revision=2 if r and r['version']==2 else 1
    if type(revision) is not int or revision not in (1,2):raise ValueError('known local admission revision required')
    valid &= bool(r and r['version']==revision)
    if revision==2:return _receive_admission_v2(data,parent,r,periodic)
    valid &= b'[AUDIOPCM] STOP_ACCEPT ' not in data and b'[AUDIOPCM] STOP_CANCEL ' not in data
    return dict(scope='local RX admission/copy cancellation only; not protocol STOP completion, TX retirement or a delivery success/exclusion',
        version=1,record=r,periodic=periodic,observation_pass=bool(valid),fence_exercised=bool(valid and r['closures']),
        local_clock_witness=bool(valid and r['closures'] and r['clock_valid']),full_acceptance=False)


def ready_projection_observation(data,parent,version):
    """Own-slot completion precedes live projection; not on-time/RF acceptance."""
    tag='PERIODIC_READY_PROJECTION'
    raw=re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' [^\r\n]*\r?$',data,re.M)
    if type(version) is not int or version not in (0,1):raise ValueError('typed ready projection version required')
    if not version:return dict(selected=False,observation_pass=not raw,full_acceptance=False)
    causes=periodic_cause_observation(data,parent);errors=list(causes['errors']);records={}
    if not 1<=len(raw)<=2:errors.append('one archived and optional active ready projection record required')
    for line in raw:
        q=_row(line,tag,'version parent stream epoch archived projections late_bind completion_late rollbacks cutoff_us irq','PCM')
        if not q or q['version']!=1 or q['parent']!=parent or q['archived'] not in (0,1) or q['irq'] or q['cutoff_us']!=2000 or \
           any(not 0<=q[k]<2**64 for k in ('projections','late_bind','completion_late','rollbacks')) or \
           any(not 0<=q[k]<2**32 for k in ('stream','epoch')):
            errors.append('ready projection version/owner/context/bounds');continue
        key=(q['stream'],q['epoch'],q['archived'])
        if key in records:errors.append('duplicate ready scope')
        records[key]=q
    pushed={(q['stream'],q['epoch'],q['archived']):q for q in causes['records']['PERIODIC_PUSH_CAUSES']}
    if set(records)!=set(pushed):errors.append('ready/cause ownership scopes differ')
    for key,q in records.items():
        p=pushed.get(key)
        if not p:continue
        if not p['accepted']<=q['projections']<=p['attempts'] or q['late_bind']>p['accepted'] or \
           q['completion_late']>p['late'] or q['rollbacks']<q['completion_late']:
            errors.append('ready copy/bind/local admission accounting')
    if not sum(q['projections'] for q in records.values()):errors.append('no actual prepared SDU projection observed')
    return dict(selected=True,records=list(records.values()),errors=errors,observation_pass=not errors,
        scope='actual assembler copy before projection; late_bind retains Host-after-target fact, not on-time delivery; unchanged2ms dispatch cutoff',
        full_acceptance=False,physical_bound_verified=False)


def periodic_cause_observation(data,parent,late_complete=False):
    """Independent v1 local ledgers; never an air-loss or PCM acceptance gate.

    Archived totals span retired epochs. Their stream/epoch identify the report
    context, not all contributing sessions. Active rows, if present, are disjoint.
    Push outcomes count fragments; dispatch outcomes count SDUs. No addition of
    those two totals into a loss count is meaningful.
    """
    if type(parent) is not int or not 0<parent<2**32 or type(late_complete) is not bool:raise ValueError('explicit parent generation/policy required')
    push='attempts accepted late full invalid duplicate stale clock other'
    dispatch='dispatches valid invalid incomplete host_late'
    tables={};errors=[];present=False
    for tag,fields in (('PERIODIC_PUSH_CAUSES',push),('PERIODIC_DISPATCH_CAUSES',dispatch)):
        raw=re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' [^\r\n]*\r?$',data,re.M)
        present |= bool(raw)
        table={}
        if not 1<=len(raw)<=2:errors.append(tag+': expected archived and optional active record')
        for line in raw:
            r=_row(line,tag,'version parent stream epoch archived irq '+fields,'PCM')
            if not r or any(not 0<=r[k]<2**64 for k in fields.split()) or r['version']!=(2 if late_complete else 1) or r['irq']!=0 or \
               r['parent']!=parent or not 0<=r['stream']<2**32 or not 0<=r['epoch']<2**32 or r['archived'] not in (0,1):
                errors.append(tag+': malformed/version/owner/context');continue
            key=(r['stream'],r['epoch'],r['archived'])
            if key in table:errors.append(tag+': duplicate scope')
            table[key]=r
        if sum(k[2]==1 for k in table)!=1 or sum(k[2]==0 for k in table)>1:
            errors.append(tag+': ambiguous retired/live ownership')
        tables[tag]=table
    p=tables['PERIODIC_PUSH_CAUSES'];d=tables['PERIODIC_DISPATCH_CAUSES']
    if set(p)!=set(d):errors.append('push/dispatch scope mismatch')
    for r in p.values():
        if r['attempts']!=sum(r[k] for k in push.split() if k!='attempts'):
            errors.append('fragment admission ledger mismatch')
    for r in d.values():
        if r['dispatches']!=sum(r[k] for k in dispatch.split() if k!='dispatches'):
            errors.append('SDU dispatch ledger mismatch')
    return dict(scope='Local fragment admission and SDU dispatch accounting only; not radio errors, physical timing, formal app delivery or playout acceptance',
        present=present,version=(2 if late_complete else 1) if present else None,parent=parent,errors=errors,
        ledger_consistent=present and not errors,full_acceptance=False,
        fragments={k:sum(r[k] for r in p.values()) for k in push.split()},
        sdus={k:sum(r[k] for r in d.values()) for k in dispatch.split()},
        records={tag:list(table.values()) for tag,table in tables.items()})


def late_complete_observation(data,parent,generation,response_us,clock_error_us,retirement_version=0):
    """Quiescent single-PDU local accounting, NOT quality/timing acceptance."""
    if (type(retirement_version) is not int or retirement_version not in (0,1) or
        any(type(v) is not int or not 0<v<2**32 for v in (parent,generation)) or
        type(response_us) is not int or not 1<=response_us<=100000 or
        type(clock_error_us) is not int or not 0<=clock_error_us<=100000):
        raise ValueError('explicit owners and declared late budgets required')
    causes=periodic_cause_observation(data,parent,True);errors=list(causes['errors']);rows=[]
    fields='version parent stream epoch archived checked kept budget unavailable errors response_us clock_error_us physical_bound_verified irq'
    for line in re.findall(rb'^\[AUDIOPCM\] PERIODIC_LATE_POLICY [^\r\n]*\r?$',data,re.M):
        r=_row(line,'PERIODIC_LATE_POLICY',fields,'PCM')
        if not r or any(not 0<=v<2**64 for v in r.values()):errors.append('malformed late row');continue
        rows.append(r)
    marker=_row(data,'LATE_COMPLETE_POLICY','version response_us clock_error_us physical_bound_verified metadata irq','PCM')
    public_fields='version accepted dispatched ingress_expired refused_before budget_before irq'
    public=_row(data,'LATE_COMPLETE_PUBLIC',public_fields,'PCM')
    rx=_row(data,'RX_PUBLIC','ingress accepted delivered consumed reject_state reject_stale reject_invalid reject_late reject_duplicate reject_full cancel_before cancel_after expire_before expire_after used irq','PCM')
    total=_row(data,'RX_PERIODIC_TOTAL','active accepted delivered expired cancelled used irq','PCM')
    periodic=_row(data,'RX_PERIODIC','fragments irq','PCM')
    end=_row(data,'END','received consumed bad duplicate irq','PCM')
    checks=dict(paired_policy_marker=bool(marker and marker['version']==1 and marker['response_us']==response_us and
        marker['clock_error_us']==clock_error_us and marker['physical_bound_verified']==marker['irq']==0 and marker['metadata']==3 and
        len(re.findall(rb'^\[AUDIOPCM\] LATE_COMPLETE_POLICY ',data,re.M))==1),cause_ledger=causes['ledger_consistent'])
    keys=lambda table:{(r['stream'],r['epoch'],r['archived']) for r in table}
    checks['quiescent_owned_rows']=bool(len(rows)==1 and keys(rows)==keys(causes['records']['PERIODIC_DISPATCH_CAUSES']) and
        rows[0]['version']==1 and rows[0]['parent']==parent and rows[0]['stream']==generation and rows[0]['archived']==1 and
        rows[0]['physical_bound_verified']==rows[0]['irq']==0 and rows[0]['response_us']==response_us and
        rows[0]['clock_error_us']==clock_error_us and periodic and periodic['fragments']==1 and not periodic['irq'] and
        total and total['active']==total['used']==total['irq']==0)
    counters={k:sum(r[k] for r in rows) for k in ('checked','kept','budget','unavailable','errors')}
    checks['query_partition']=all(r['checked']==sum(r[k] for k in ('kept','budget','unavailable','errors')) for r in rows)
    d=causes['sdus'];kept=counters['kept'];private_valid=d['valid']+kept;private_unusable=d['invalid']+d['incomplete']+d['host_late']-kept
    checks['assembly_partition']=bool(total and all(0<=v<2**64 for v in total.values()) and 0<=kept<=d['host_late'] and total['delivered']==private_valid and
        total['expired']==d['incomplete']+d['host_late']-kept and
        total['accepted']==total['delivered']+total['expired']+d['invalid']+total['cancelled'])
    checks['public_copy_and_callback_partition']=bool(rx and end and all(0<=v<2**64 for v in list(rx.values())+list(end.values())) and rx['irq']==end['irq']==0 and
        rx['ingress']==d['dispatches']==rx['accepted']+sum(rx[k] for k in ('reject_state','reject_stale','reject_invalid','reject_late','reject_duplicate','reject_full')) and
        rx['accepted']<=private_valid and rx['reject_invalid']>=private_unusable>=0 and
        rx['accepted']==rx['delivered']+rx['cancel_before']+rx['expire_before'] and
        rx['delivered']==end['received']==rx['consumed']+rx['cancel_after']+rx['expire_after'] and rx['consumed']==end['consumed'] and not rx['used'])
    checks['retained_public_subset']=bool(public and public['version']==1 and public['irq']==0 and
        public.get('scope')=='local-policy-not-protocol-success' and
        all(0<=public[k]<2**64 for k in public_fields.split()) and
        public['dispatched']<=public['accepted']<=kept and public['ingress_expired']<=kept-public['accepted'] and
        public['budget_before']<=public['refused_before']<=public['accepted']-public['dispatched'])
    extra={}
    if retirement_version or any(tag in data for tag in (b'LATE_COMPLETE_RETIRE ',b'RECEIVE_TRACE_POLICY ')):
        columns='version selected returned cancel_before cancel_after expire_before expire_after irq'
        retired=_row(data,'LATE_COMPLETE_RETIRE',columns,'PCM')
        trace=_row(data,'RECEIVE_TRACE_POLICY','version ordinary_capacity late_capacity capacity irq','PCM')
        checks['declared_retirement_and_trace']=bool(retirement_version==1 and trace and trace['version']==1 and
            trace['ordinary_capacity']==trace['late_capacity']==2 and trace['capacity']==4 and trace['irq']==0)
        checks['retained_copy_retirement']=bool(public and retired and retired['version']==1 and retired['irq']==0 and
            retired.get('scope')=='core-owned-copy-retirement' and all(0<=retired[k]<2**64 for k in columns.split()) and
            public['accepted']==public['dispatched']+retired['cancel_before']+retired['expire_before'] and
            public['dispatched']==retired['selected']+retired['cancel_after']+retired['expire_after'] and
            retired['returned']<=retired['selected'] and public['refused_before']<=retired['expire_before'] and rx and
            retired['selected']<=rx['consumed'] and retired['cancel_before']<=rx['cancel_before'] and
            retired['cancel_after']<=rx['cancel_after'] and retired['expire_before']<=rx['expire_before'] and
            retired['expire_after']<=rx['expire_after'])
        extra=dict(retirement_version=retirement_version,retirement=retired,trace_policy=trace)
    return dict(scope='Quiescent single-PDU local policy/assembly/copy/formal/sink accounting only; content, protocol deviation, actual consumption, native/TX and quality gates remain separate',
        version=1,parent=parent,generation=generation,declared_response_us=response_us,conditional_clock_error_us=clock_error_us,
        checks=checks,errors=errors,observation_pass=all(checks.values()) and not errors,causes=causes,policy=rows,public=public,
        rx=rx,end=end,counters=counters,private_valid=private_valid,private_unusable=private_unusable,
        query_exercised=counters['checked']>0,retained_formal_exercised=bool(public and public['dispatched']>0),
        physical_bound_verified=False,full_acceptance=False,**extra)


def _normalized_constants(code):
    result=[]
    for address,op,arg in code:
        match=re.fullmatch(r'(\w+),(0x[0-9a-f]+|\d+)',arg)
        if op in ('li','l.li') and match:op,arg='li',match[1]+','+str(int(match[2],0))
        elif op=='mv' and arg.endswith(',zero'):op,arg='li',arg.split(',')[0]+',0'
        result.append((address,op,arg))
    return result


def _bound_stack_callback(code,callee,address,offset=4):
    """Pinned RV32 aggregate ABI: callback is outgoing stack word4, no lease.
    Require dominating live literal/store and stable stack through the call.
    Unknown compiler/dataflow forms reject; not a general CFG/ABI proof.
    """
    from kernel_context_evidence import _sites,_reachable
    code=_normalized_constants(code);calls=_sites(code,callee)
    if len(calls)!=1 or not code:return False
    call=calls[0];entry=code[0][0]
    for store,op,arg in code:
        m=re.fullmatch(r'(\w+),'+str(offset)+r'\(sp\)',arg)
        if op!='sw' or not m:continue
        reg=m[1]
        if not _reachable(code,entry,store,set()) or not _reachable(code,store,call,set()) or _reachable(code,entry,call,{store}):continue
        after=[(a,o,v) for a,o,v in code if a not in (store,call) and _reachable(code,store,a,{call}) and _reachable(code,a,call,set())]
        if any(o in ('jal','jal16','jalr','call','push','pop','popret') or v.startswith('sp,') or
               o in ('sw','sh','sb') and re.search(r','+str(offset)+r'\(sp\)$',v) for _,o,v in after):continue
        for load,o,v in code:
            if o!='li' or v!=reg+','+str(address):continue
            if not _reachable(code,entry,load,set()) or not _reachable(code,load,store,set()) or _reachable(code,entry,store,{load}):continue
            path=[(a,operation,args) for a,operation,args in code if a not in (load,store) and
                _reachable(code,load,a,{store}) and _reachable(code,a,store,set())]
            if not any(operation in ('jal','jal16','jalr','call') or
                args.split(',')[0]==reg and operation not in ('sw','sh','sb') and not operation.startswith('b')
                for _,operation,args in path):return True
    return False


def tx_flush_observation(data,version):
    if type(version) is not int or version not in (0,1):raise ValueError('typed TX flush revision required')
    marker=_row(data,'TX_FLUSH_POLICY','version irq','PCM')
    valid=bool(marker and marker['version']==1 and marker['irq']==0 and marker.get('mode')=='tx-control-ready') if version else b'TX_FLUSH_POLICY ' not in data
    return dict(version=version,marker=marker,observation_pass=valid,
        scope='Declared task TX/control drain with ready-work full-poll fallback only; not timings, no-rejection or hardware acceptance',full_acceptance=False)


def linked_tx_flush(assembly,build,enabled):
    from kernel_context_evidence import image_layout,selected_functions,_sites
    if type(enabled) is not bool:raise ValueError('explicit TX flush mode required')
    layout=image_layout(build);names=['audio_ws63_host_flush_submissions']
    if enabled:names.append('audio_backend_poll_tx')
    fs=selected_functions(layout,assembly,names);outer=fs['audio_ws63_host_flush_submissions']['instructions']
    if enabled:
        tx=fs['audio_backend_poll_tx']['instructions']
        checks=dict(session_refresh=bool(_sites(outer,'audio_session_backend_poll')),tx_core=bool(_sites(outer,'audio_backend_poll_tx')),
            ready_work_full_fallback=bool(_sites(outer,'audio_poll')),legacy_full_wrapper_absent=not _sites(outer,'audio_ws63_host_poll'),
            real_tx_retirement=bool(_sites(tx,'tx_poll')),no_unconditional_rx_sink=not any(_sites(tx,n) for n in ('rx_poll','sink_poll','audio_poll')))
    else:
        checks=dict(legacy_full_wrapper=bool(_sites(outer,'audio_ws63_host_poll')),
            no_specialized_entry=not _sites(outer,'audio_backend_poll_tx'))
    if not all(checks.values()):raise ValueError('strict TX flush ELF mode failed: '+repr(checks))
    return dict(version=1,enabled=enabled,checks=checks,functions=fs,elf_sha256=layout['elf_sha256'],
        scope='Selected exact ELF calls only; source/models cover ready/control guards, not whole CFG/ROM/WCET',full_acceptance=False)


def linked_late_complete(assembly,build,response_us,clock_error_us):
    from kernel_context_evidence import image_layout,selected_functions,_constant_call_argument
    if type(response_us) is not int or not 1<=response_us<=100000 or type(clock_error_us) is not int or not 0<=clock_error_us<=100000:
        raise ValueError('explicit bounded late policy inputs required')
    names=('receive_init','receive_late_window','audio_periodic_init_late_budgeted','audio_backend_playout_window',
        'audio_receive_clock_window','audio_periodic_poll_timed','late_window','late_receive_window','audio_backend_receive','rx_poll')
    layout=image_layout(build);f=selected_functions(layout,assembly,names)
    def edge(a,b):
        return any(op in ('jal','jal16','j','j16','call','tail') and re.search(r'\b'+format(f[b]['address'],'x')+r' <'+re.escape(b)+r'>',arg)
            for _,op,arg in f[a]['instructions'])
    checks={a+'->'+b:edge(a,b) for a,b in [('receive_init','audio_periodic_init_late_budgeted'),
        ('receive_late_window','audio_backend_playout_window'),('audio_backend_playout_window','audio_receive_clock_window'),
        ('audio_periodic_poll_timed','late_window'),('audio_backend_receive','late_receive_window'),
        ('rx_poll','late_receive_window'),('late_receive_window','audio_receive_clock_window')]}
    code=_normalized_constants(f['receive_late_window']['instructions'])
    checks['declared_response_argument']=_constant_call_argument(code,'audio_backend_playout_window','a5',response_us)
    checks['conditional_clock_argument']=_constant_call_argument(code,'audio_backend_playout_window','a6',clock_error_us)
    checks['owned_callback_binding']=_bound_stack_callback(f['receive_init']['instructions'],
        'audio_periodic_init_late_budgeted',f['receive_late_window']['address'])
    if not all(checks.values()):raise ValueError('late owner ELF witness failed: '+repr(checks))
    return dict(version=1,scope='Selected actual ELF FUNC calls and pinned argument/binding witnesses; no whole CFG, WCET, physical clock or hardware proof',
        checks=checks,functions=f,elf_sha256=layout['elf_sha256'],response_us=response_us,conditional_clock_error_us=clock_error_us,
        full_acceptance=False,physical_bound_verified=False)


def receive_budget_observation(data,parent,generation,period_us=10000,late_complete=False):
    """Local completion->callback->digital-consume witnesses, not E2E proof."""
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,generation)) or period_us not in (10000,20000) or type(late_complete) is not bool:
        raise ValueError('explicit parent/stream identity and supported experiment period required')
    b=_row(data,'RECEIVE_BUDGET','version anchors invalid expired bracket_max_us dispatch_wait_max_us observations ignored advance_us delay_us physical_bound_verified irq','PCM')
    cache=_row(data,'RECEIVE_CACHE','version samples min_us max_us over_target consume_tardiness_max_us irq','PCM')
    public=_row(data,'RX_PUBLIC','consumed','PCM')
    fields='version slot parent generation frame seq metadata buffer_us complete_valid complete_before_us complete_after_us target_us dispatch_us callback_us consumed due_us consume_enter_us validated_us projection schedule_epoch mapping irq'
    rows=[];well_formed=True
    for line in re.findall(rb'^\[AUDIOPCM\] RECEIVE_TIME [^\r\n]*\r?$',data,re.M):
        r=_row(line,'RECEIVE_TIME',fields,'PCM');well_formed &= r is not None
        if r:rows.append(r)
    counts=bool(b and all(0<=b[k]<2**64 for k in ('anchors','invalid','expired','bracket_max_us','dispatch_wait_max_us','observations','ignored','advance_us','delay_us')) and
        b['version']==1 and b['irq']==b['physical_bound_verified']==0 and b['ignored']<=b['observations'] and
        b['advance_us']+b['delay_us']<=(b['observations']-b['ignored'])*(period_us//1000))
    identity=bool(well_formed and 0<len(rows)<=4 and len({r['slot'] for r in rows})==len(rows) and
        len({(r['generation'],r['seq']) for r in rows})==len(rows) and all(r['version']==1 and r['parent']==parent and
        r['generation']==generation and all(0<=r[k]<2**64 for k in fields.split()) and
        0<=r['slot']<4 and 0<=r['seq']<65536 and r['metadata'] in ((2,3) if late_complete else (2,)) and
        r['complete_valid']==r['projection']==1 and r['schedule_epoch']>0 and r['mapping']>0 and r['irq']==0 and
        0<r['buffer_us']<=100000 and r['consumed'] in (0,1) for r in rows))
    ordered=all(0<=r['complete_before_us']<=r['complete_after_us']<=r['dispatch_us']<=r['callback_us']<2**64 and
        r['target_us']<=r['dispatch_us'] and (not r['consumed'] or
        r['callback_us']<=r['consume_enter_us']<=r['validated_us']<2**64 and r['due_us']<=r['consume_enter_us']) for r in rows)
    checks={'typed_scope_and_slew':counts,'bounded_real_identities':identity,'ordered_local_stamps':ordered,
        'public_consumption_accounted':bool(cache and public and cache['version']==1 and cache['irq']==0 and
            cache['samples']==public['consumed'] and 0<=cache['over_target']<=cache['samples'] and
            (0<cache['min_us']<=cache['max_us'] if cache['samples'] else cache['min_us']==cache['max_us']==0))}
    late_windows=[];callback_budget_overruns=[]
    if late_complete or b'LATE_COMPLETE_POLICY ' in data or b'RECEIVE_LATE_WINDOW ' in data:
        policy=_row(data,'LATE_COMPLETE_POLICY','version response_us clock_error_us physical_bound_verified metadata irq','PCM')
        checks['declared_late_policy']=bool(late_complete and policy and policy['version']==1 and
            1<=policy['response_us']<=100000 and 0<=policy['clock_error_us']<=100000 and
            policy['physical_bound_verified']==policy['irq']==0 and policy['metadata']==3)
        late_fields='version slot parent generation frame seq play_us response_us clock_error_us schedule_epoch mapping irq'
        for line in re.findall(rb'^\[AUDIOPCM\] RECEIVE_LATE_WINDOW [^\r\n]*\r?$',data,re.M):
            item=_row(line,'RECEIVE_LATE_WINDOW',late_fields,'PCM')
            if item:late_windows.append(item)
            else:checks['declared_late_policy']=False
        expected={r['slot']:r for r in rows if r['metadata']==3}
        bound=bool(policy and len(late_windows)==len(expected) and len({r['slot'] for r in late_windows})==len(late_windows))
        for w in late_windows:
            r=expected.get(w['slot']);bound &= bool(policy and r and w['version']==1 and w['irq']==0 and
                all(0<=v<2**64 for v in w.values()) and all(w[k]==r[k] for k in ('parent','generation','frame','seq','schedule_epoch','mapping')) and
                w['response_us']==policy['response_us'] and w['clock_error_us']==policy['clock_error_us'] and
                r['dispatch_us']-r['target_us']>=2000 and r['dispatch_us']+w['response_us']+w['clock_error_us']<w['play_us']<2**64)
            if r:callback_budget_overruns.append(r['callback_us']+w['response_us']+w['clock_error_us']>=w['play_us'])
        checks['late_windows_bound']=bound
        trace=_row(data,'RECEIVE_TRACE_POLICY','version ordinary_capacity late_capacity capacity irq','PCM')
        if b'RECEIVE_TRACE_POLICY ' in data:
            checks['bounded_split_trace']=bool(late_complete and trace and trace['version']==1 and trace['irq']==0 and
                trace['ordinary_capacity']==trace['late_capacity']==2 and trace['capacity']==4 and
                sum(r['metadata']==3 for r in rows)<=2 and sum(r['metadata']!=3 for r in rows)<=2)
    consumed=[r for r in rows if r['consumed']]
    result=dict(scope='Receiver-local software completion brackets, formal callback and matched digital validation only; no physical clock/E2E or RF acceptance',
        parent=parent,generation=generation,checks=checks,records=rows,budget=b,cache=cache,
        exercised=bool(consumed),observation_pass=bool(consumed) and all(checks.values()),full_acceptance=False,
        captured_cache_upper_us=[r['validated_us']-r['complete_before_us'] for r in consumed],
        captured_callback_queue_us=[r['callback_us']-r['dispatch_us'] for r in rows])
    if late_complete or late_windows:
        result.update(late_windows=late_windows,captured_late_callback_budget_exhausted=callback_budget_overruns,
            captured_late_consumed=sum(r['metadata']==3 and r['consumed'] for r in rows),
            captured_late_target_shift_us=[r['due_us']-w['play_us'] for w in late_windows for r in rows
                if r['slot']==w['slot'] and r['consumed']])
    return result


def runtime_time_observation(data,parent,generation):
    """Actual source first/last and post-consume-return local lifetime ledger.

    These are different scopes: SOURCE_RUN is the last source stream, whereas
    CONSUME_RETURN/RECEIVE_CACHE are core lifetime. Never subtract transmitter
    and receiver clocks or reinterpret a quiet capture as active generation.
    """
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,generation)):
        raise ValueError('explicit parent and source stream identity required')
    source_fields='version parent generation generated first_index last_index first_us last_us stop_observed_us stop_kind clock_errors irq'
    s=_row(data,'SOURCE_RUN',source_fields,'PCM')
    fields='version samples invalid min_us max_us over_target tardiness_max_us callback_max_us irq'
    c=_row(data,'CONSUME_RETURN',fields,'PCM')
    old=_row(data,'RECEIVE_CACHE','version samples min_us max_us over_target consume_tardiness_max_us irq','PCM')
    valid_s=bool(s and s['version']==1 and s['parent']==parent and s['generation']==generation and s['irq']==0 and
        all(0<=s[k]<2**64 for k in source_fields.split()) and 0<=s['stop_kind']<=5 and
        all(s[k]<2**32 for k in ('generated','first_index','last_index','clock_errors')) and
        (s['generated'] and s['last_index']-s['first_index']>=s['generated']-1 and s['last_us']>=s['first_us'] or
         not s['generated'] and s['first_us']==s['last_us']==s['first_index']==s['last_index']==0) and
        (s['stop_kind'] and (not s['generated'] or s['stop_observed_us']>=s['last_us']) or
         not s['stop_kind'] and s['stop_observed_us']==0))
    valid_c=bool(c and old and c['version']==old['version']==1 and c['irq']==old['irq']==0 and
        all(0<=c[k]<2**64 for k in fields.split()) and c['samples']+c['invalid']==old['samples'] and
        c['over_target']<=c['samples'] and
        (c['samples'] and 0<c['min_us']<=c['max_us'] and c['callback_max_us']<=c['max_us'] or
         not c['samples'] and all(c[k]==0 for k in ('min_us','max_us','over_target','tardiness_max_us','callback_max_us'))))
    exercised=bool(valid_s and s['generated'] and valid_c and c['samples'])
    return dict(scope='Last source stream actual generation spans plus independent core-lifetime callback-return ledger; no continuous-source, E2E, deadline, RF or PCM acceptance',
        source=s,consume_return=c,decision_cache=old,source_well_formed=valid_s,consume_ledger_consistent=valid_c,
        actual_generation_span_us=s['last_us']-s['first_us'] if valid_s and s['generated'] and not s['clock_errors'] else None,
        observed_source_until_close_us=s['stop_observed_us']-s['first_us'] if valid_s and s['generated'] and s['stop_kind'] and not s['clock_errors'] else None,
        exercised=exercised,observation_pass=bool(exercised and s['clock_errors']==c['invalid']==0),full_acceptance=False)


def linked_service_timing(assembly,source_budget=False,projected_context=False,receive_budget=False,clock_capture=False,clock_deadline=False,clock_provider=False,late_complete=False,radio_anchor=False,*,media_update=False,retirement_join=False,receipt=False,body_periodic=False,symbols=None,ready_project=False,rx_clock_trace=False,rx_clock_budget=False,rx_controller=False,direct_shape=False,prepared_view=False,opening_reuse=False,prepared_plan=False,rx_retention_entry=False):
    if type(direct_shape) is not bool:raise ValueError("typed direct shape selection required")
    if type(prepared_view) is not bool or prepared_view and not body_periodic:
        raise ValueError('prepared view requires timed periodic BODY selection')
    if type(prepared_plan) is not bool or prepared_plan and not (prepared_view and retirement_join):
        raise ValueError('prepared plan requires the timed view and retirement join')
    if type(opening_reuse) is not bool or opening_reuse and not receipt:
        raise ValueError('opening reuse requires recorded SDU receipt')
    bodies={}
    for address,name,code in re.findall(r'^([0-9a-f]+) <([^>]+)>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S):
        bodies.setdefault(name,[]).append((address,code))
    def edge(caller,target):
        if len(bodies.get(caller,[]))!=1 or len(bodies.get(target,[]))!=1:return False
        return bool(re.search(r'\b(?:jal|jal16|j|j16|call|tail)\b[^\n]*\b'+
            format(int(bodies[target][0][0],16),'x')+r' <'+re.escape(target)+r'>',bodies[caller][0][1]))
    required={
        'owned_submit':'ws63_service_channel_submit_origin ws63_service_timing_submit',
        'actual_group':'ws63_service_timing_submit ws63_native_tx_current_group',
        'actual_clock':'ws63_service_timing_submit ws63_native_llcp_task_clock',
        'collection_choice':'ws63_service_timing_submit audio_iob_collect_select',
        'bounded_native_publish':'ws63_service_timing_submit ws63_native_tx_submit_window',
        'origin_collection':'ws63_service_timing_origin audio_iob_collect_at',
        'rx_actual_projection':'receive_identity ws63_service_timing_project',
        'rx_actual_clock':'ws63_service_timing_project ws63_native_llcp_task_clock',
        'rx_conditional_window':'ws63_service_timing_project audio_radio_task_project',
        'owned_timed_init':'receive_init audio_periodic_init_timed',
        'owned_timed_push':'rx audio_periodic_push_timed',
        'owned_timed_poll':'work audio_periodic_poll_timed',
        'wake_receive_query':'arm_stream_deadline audio_ws63_host_next_receive',
        'wake_absolute_timer':'arm_stream_deadline ws63_native_deadline_at',
        'query_owned_pool':'ws63_service_channel_next_delivery audio_periodic_next_delivery'}
    if any(type(v) is not bool for v in (source_budget,projected_context,receive_budget,clock_capture,clock_deadline,clock_provider,late_complete,radio_anchor,media_update,retirement_join,receipt,body_periodic,ready_project,rx_clock_trace,rx_clock_budget,rx_controller)):
        raise ValueError('explicit source budget/projection selections required')
    if type(rx_retention_entry) is not bool or rx_retention_entry and not rx_controller:
        raise ValueError('separate RX retention entry requires RX-only clock source')
    if rx_controller and (not rx_clock_trace or rx_clock_budget or clock_provider):raise ValueError('RX-only source requires its trace, excludes other clock owners')
    if media_update:
        required['owned_submit']='ws63_service_channel_submit_origin ws63_service_update_submit'
        required.update(media_base='ws63_service_update_submit ws63_service_timing_submit',
            media_cutover='ws63_service_update_submit ws63_service_timing_submit_cutover',
            media_same_submit='ws63_service_timing_submit_cutover ws63_service_timing_submit',
            media_selection='ws63_service_timing_submit audio_iob_collect_select_cutover')
    if clock_deadline and not clock_capture:raise ValueError('deadline audit requires owned capture path')
    if clock_capture:required.update(
        actual_clock='ws63_service_timing_submit ws63_native_llcp_task_clock_observed',
        ordinary_clock_wrapper='ws63_native_llcp_task_clock ws63_native_llcp_task_clock_observed',
        bounded_observed_clock='ws63_native_llcp_task_clock_observed ws63_native_clock_latch_observed',
        ordinary_latch_wrapper='ws63_native_clock_latch ws63_native_clock_latch_observed')
    if clock_deadline:required.update(
        actual_clock='ws63_service_timing_submit ws63_native_llcp_task_clock_budgeted',
        bounded_observed_clock='task_clock_owned ws63_native_clock_latch_observed',
        ordinary_owner='ws63_native_llcp_task_clock_observed task_clock_owned',
        budgeted_owner='ws63_native_llcp_task_clock_budgeted task_clock_owned',
        same_request_continuation='task_clock_owned ws63_native_clock_continue')
    if projected_context:required.update(owned_timed_push='rx audio_periodic_push_projected',
        owned_projected_core='audio_periodic_push_projected push_timed')
    if receive_budget:required['owned_timed_init']='receive_init audio_periodic_init_budgeted'
    if late_complete:
        if not receive_budget:raise ValueError('late owner requires receive budget')
        required['owned_timed_init']='receive_init audio_periodic_init_late_budgeted'
    if source_budget:required.update(origin_source_budget='ws63_service_timing_origin plan_source_phase',
        opposite_rx_deadline='plan_source_phase audio_iob_collect_next_receive',
        actual_phase_solver='plan_source_phase audio_iob_source_phase_measure',
        same_capture_projection='audio_iob_collect_next_receive audio_radio_task_project')
    if clock_provider:required.update(actual_clock='ws63_service_timing_submit controller_observe',
        rx_actual_clock='ws63_service_timing_project controller_observe',
        native_clock_copy='controller_observe ws63_native_llcp_controller_clock',
        retained_origin_clock='ws63_service_timing_origin ws63_native_llcp_task_clock')
    if radio_anchor:
        names={'audio_iob_collect_select':'audio_iob_collect_select_origin',
            'audio_iob_collect_at':'audio_iob_collect_at_origin',
            'audio_iob_collect_next_receive':'audio_iob_collect_next_receive_origin'}
        required={k:' '.join(names.get(n,n) for n in v.split()) for k,v in required.items()}
    if receipt:
        if not radio_anchor:raise ValueError('receipt assignment requires explicit global anchor')
        required['collection_choice']='ws63_service_timing_submit audio_iob_collect_assign_received_origin'
        required['receipt_uses_existing_projection']='audio_iob_collect_assign_received_origin audio_iob_collect_at_origin'
        if media_update:
            required['media_selection']='ws63_service_timing_submit audio_iob_collect_assign_received_cutover'
            required['receipt_uses_accepted_cutover']='audio_iob_collect_assign_received_cutover audio_iob_collect_at_cutover'
        if opening_reuse:
            required.update(receipt_uses_existing_projection='audio_iob_collect_assign_received_origin audio_iob_collect_project_origin',
                origin_uses_same_projection='audio_iob_collect_at_origin audio_iob_collect_project_origin',
                projection_checks_each_new_point='audio_iob_collect_project_origin audio_radio_task_project')
            if media_update:
                required.update(receipt_uses_accepted_cutover='audio_iob_collect_assign_received_cutover collect_at_cutover',
                    cutover_uses_same_projection='collect_at_cutover audio_iob_collect_project_origin',
                    cutover_checks_next_anchor='collect_at_cutover audio_radio_task_project')
    if body_periodic:
        if not (source_budget and projected_context and receive_budget and radio_anchor and retirement_join and receipt) or late_complete:
            raise ValueError('isolated periodic BODY owner selections required')
        required.pop('bounded_native_publish')
        required.pop('owned_projected_core')
        required['owned_submit']='ws63_service_channel_submit_origin ws63_native_tx_submit_input_window'
        required['owned_timed_push']='rx audio_periodic_push_identified'
        required.update(body_timing_bridge='body_submit ws63_service_timing_submit_periodic',
            same_body_timing='ws63_service_timing_submit_periodic ws63_service_timing_submit',
            body_publisher='publish_body_sdu ws63_service_tx_submit_periodic')
        if prepared_view:
            required['body_prepare_view']='ws63_service_timing_submit_periodic audio_iob_periodic_sdu_view_bounded'
            required['body_publisher']='publish_body_sdu ws63_service_tx_submit_periodic_view'
        if prepared_plan:
            required['body_prepare_native_input']='ws63_service_timing_submit_periodic ws63_service_tx_prepare_periodic_view'
            required['body_publisher']='publish_body_sdu ws63_service_tx_submit_periodic_prepared'
        if media_update:
            for key in ('media_base','media_cutover','media_same_submit'):required.pop(key)
            required.update(body_timing_bridge='body_submit ws63_service_update_submit_periodic',
                body_current_axis='ws63_service_update_submit_periodic ws63_service_timing_submit_periodic',
                body_accepted_axis='ws63_service_update_submit_periodic ws63_native_iob_update_timeline',
                body_cutover_bridge='ws63_service_update_submit_periodic ws63_service_timing_submit_periodic_cutover',
                body_same_bridge='ws63_service_timing_submit_periodic_cutover ws63_service_timing_submit_periodic',
                body_shape_recheck='cutover_shape '+('audio_iob_wire_establish_phase_match' if direct_shape else 'audio_iob_update_phase_match'))
    if ready_project:
        if not body_periodic or not receive_budget:raise ValueError('ready projection requires budgeted BODY')
        required['rx_actual_projection']='resolve_receive ws63_service_timing_project'
        required['owned_timed_push']='rx audio_periodic_push_identified_resolved'
        required['readonly_stop_fence']='resolve_receive audio_backend_stop_snapshot'
    if rx_clock_budget and not rx_clock_trace:raise ValueError('RX budget requires its owned trace')
    if rx_clock_trace:
        if not (body_periodic and ready_project) or clock_capture or clock_deadline or clock_provider:
            raise ValueError('RX trace requires unchanged clock on explicit ready BODY')
        required.update(rx_actual_projection='resolve_receive ws63_service_timing_project_rx',
            rx_projection_owner='ws63_service_timing_project_rx project_rx_owned',
            quiet_RX_report='service_timing_report rx_clock_report',
            rx_actual_clock='project_rx_owned ws63_native_llcp_task_clock_observed',
            rx_conditional_window='project_rx_owned audio_radio_task_project',
            ordinary_clock_wrapper='ws63_native_llcp_task_clock ws63_native_llcp_task_clock_observed',
            bounded_observed_clock='ws63_native_llcp_task_clock_observed ws63_native_clock_latch_observed',
            ordinary_latch_wrapper='ws63_native_clock_latch ws63_native_clock_latch_observed')
        if rx_controller:
            if rx_clock_budget:raise ValueError('RX Controller cannot continue a Host request')
            required['rx_actual_clock']='project_rx_owned '+('ws63_native_llcp_rx_controller_clock' if rx_retention_entry
                                                            else 'ws63_native_llcp_controller_clock')
            required.pop('bounded_observed_clock')
            required['quiet_RX_point']='rx_clock_report rx_clock_point'
        if rx_clock_budget:
            required.update(rx_actual_clock='project_rx_owned ws63_native_llcp_task_clock_rx_budgeted',
                rx_budget_owner='ws63_native_llcp_task_clock_rx_budgeted task_clock_owned',
                ordinary_clock_owner='ws63_native_llcp_task_clock_observed task_clock_owned',
                bounded_observed_clock='task_clock_owned ws63_native_clock_latch_observed',
                RX_same_request_continuation='task_clock_owned ws63_native_clock_continue',
                quiet_RX_point='rx_clock_report rx_clock_point')
        elif 'ws63_native_clock_continue' in bodies:raise ValueError('RX trace cannot enable undeclared continuation')
    checks={k:edge(*v.split()) for k,v in required.items()}
    if opening_reuse and 'audio_iob_periodic_admit_single_wire' in bodies:
        # Older captures keep the original receipts and link audit results.
        # A present leaf is insufficient unless the real projector calls it.
        timings=['audio_iob_collect_project_origin']
        if media_update:timings.append('collect_at_cutover')
        for caller in timings:
            checks[caller+'_single_wire_admission']=edge(caller,'audio_iob_periodic_admit_single_wire')
            checks[caller+'_no_general_budget']=not edge(caller,'audio_iob_periodic_measure')
    tx_sdu_map=service_tx_submit_link(assembly,required['owned_submit'].split()[1],body_transport=body_periodic,body_periodic=body_periodic,symbols=symbols,media_update=media_update and body_periodic,direct_shape=direct_shape,prepared_view=prepared_view,prepared_plan=prepared_plan) if retirement_join else None
    if retirement_join:checks['owned_submit']=tx_sdu_map['pass_']
    rom_edges={}
    if clock_deadline or rx_clock_budget:
        # Pinned WS63 acore.sym: absolute ROM target, no linked application FUNC
        # body exists. Require the real instruction and exact target; do not
        # infer the ROM callee's stack/time from its symbol annotation.
        caller='ws63_native_clock_continue';code=bodies.get(caller,[])
        checks['continuation_tcxo_rom_call']=bool(len(code)==1 and re.search(
            r'\b(?:jal|jal16|call)\b[^\n]*\b10d34a <uapi_tcxo_get_us>',code[0][1]))
        rom_edges['continuation_tcxo_rom_call']=[caller,'uapi_tcxo_get_us',0x10d34a]
    if not all(checks.values()):raise ValueError('service timing link audit failed: '+repr(checks))
    return dict(scope='actual function-boundary direct/tail call witnesses; NOT every CFG, indirect/ROM path, clock error or RF acceptance',
        checks=checks,edges={k:v.split() for k,v in required.items()},rom_edges=rom_edges,
        retirement_join_version=int(retirement_join),tx_sdu_map=tx_sdu_map,full_acceptance=False)


def linked_deferred_reporting(assembly,symbols,*,body_periodic=False,paced=False):
    """Exact cold-gate/terminal-call witnesses, not a complete CFG proof."""
    if type(body_periodic) is not bool:raise ValueError('explicit periodic BODY selection required')
    if type(paced) is not bool or (paced and not body_periodic):
        raise ValueError('pacing audit requires the normal periodic BODY selection')
    matches=re.findall(r'^([0-9a-f]+) 0*1 [bB] timing_reports_released$',symbols,re.M)
    if len(matches)!=1:raise ValueError('one byte BSS report gate required')
    gate=int(matches[0],16)
    def body(name):
        rows=re.findall(r'^[0-9a-f]+ <'+re.escape(name)+r'>:\n(.*?)(?=\n[0-9a-f]+ <|\Z)',assembly,re.M|re.S)
        if len(rows)!=1:raise ValueError('missing/ambiguous report function: '+name)
        return rows[0]
    def calls(code,target):
        return [a for a,op,arg in instructions(code) if op in ('jal','jal16','j','j16','call','tail') and
            re.search(r'<'+re.escape(target)+r'>$',arg)]
    def bounded_read_guard():
        # The current normal-output hold is a finite read of owned BSS. Do
        # not permit arbitrary pre-gate calls, MMIO, stores or backward jumps.
        regions=[]
        for n in ('channel','owner','normal_reports_released'):
            found=re.findall(r'^([0-9a-f]+) ([0-9a-f]+) [bB] '+n+r'$',symbols,re.M)
            # Other translation units have static owner POINTERS with this
            # name. Select the unique aggregate, never their pointed memory.
            if n=='owner':found=[v for v in found if int(v[1],16)>4]
            if len(found)!=1:return False
            start,size=(int(v,16) for v in found[0])
            if not size or not 0xa00000<=start<start+size<=0xa80000:return False
            regions.append((start,start+size))
        code=instructions(body('normal_output_held'));registers={};loads=0
        if not 1<len(code)<=64 or code[-1][1]!='ret':return False
        for at,op,arg in code[:-1]:
            parts=arg.split(',')
            if op in ('l.li','lui','li'):
                if len(parts)!=2 or parts[0] in ('ra','sp','gp'):return False
                try:value=int(parts[1],0)
                except ValueError:return False
                registers[parts[0]]=value*4096 if op=='lui' else value
            elif op=='add':
                if len(parts)!=3 or parts[0] in ('ra','sp','gp') or any(registers.get(v) is None for v in parts[1:]):return False
                registers[parts[0]]=registers[parts[1]]+registers[parts[2]]
            elif op in ('lb','lbu'):
                m=re.fullmatch(r'(\w+),(-?\d+)\((\w+)\)(?: #.*)?',arg)
                if not m or m[1] in ('ra','sp','gp') or registers.get(m[3]) is None:return False
                address=registers[m[3]]+int(m[2])
                if not any(lo<=address<hi for lo,hi in regions):return False
                registers[m[1]]=None;loads+=1
            elif op in ('beqz','bnez'):
                m=re.fullmatch(r'\w+,([0-9a-f]+) <[^>]+>',arg)
                if not m or int(m[1],16)!=code[-1][0] or at>=code[-1][0]:return False
            elif op=='seqz':
                if len(parts)!=2 or parts[0] in ('ra','sp','gp'):return False
                registers[parts[0]]=None
            else:return False
        return bool(loads)
    checks={};guards={}
    for name in ('raw_report_once','radio_report_if_quiet','ledger_report_once'):
        code=instructions(body(name));ok=False
        for i,(a,op,arg) in enumerate(code[:-2]):
            pointer=re.fullmatch(r'(\w+),0x([0-9a-f]+)',arg)
            if op!='l.li' or not pointer or int(pointer[2],16)!=gate:continue
            _,load,operand=code[i+1];value=re.fullmatch(r'(\w+),0\('+pointer[1]+r'\)',operand)
            at,branch,operand=code[i+2];cold=re.fullmatch(r'(\w+),([0-9a-f]+) <[^>]+>',operand)
            if load!='lbu' or not value or branch!='beqz' or not cold or value[1]!=cold[1]:continue
            target=next((x for x in code if x[0]==int(cold[2],16)),None)
            prior=[(j,x) for j,x in enumerate(code[:i]) if x[1] in ('jal','jal16','call','jalr','j','j16','tail')]
            read_guard=False
            if len(prior)==1:
                j,call=prior[0];m=re.fullmatch(r'(?:ra,)?([0-9a-f]+) <normal_output_held>',call[2])
                entries=re.findall(r'^([0-9a-f]+) <normal_output_held>:',assembly,re.M)
                read_guard=bool(m and len(entries)==1 and int(m[1],16)==int(entries[0],16) and
                    j+1<i and code[j+1][1]=='bnez' and target and
                    re.fullmatch(r'a0,'+format(target[0],'x')+r' <[^>]+>',code[j+1][2]) and
                    j+2==i and all(x[1]=='push' for x in code[:j]) and bounded_read_guard())
            ok=bool(target and target[1] in ('ret','popret') and (not prior or read_guard))
            guards[name]=dict(gate=gate,branch=at,cold_return=target[0] if target else None,
                bounded_normal_read_guard=read_guard)
        checks[name+'_cold_returns_before_work']=ok
    terminal='audio_service_session_reports_flush' if body_periodic else 'audio_service_session_rx_events_report'
    final=body(terminal);code=instructions(final)
    setters=[]
    for i,(a,op,arg) in enumerate(code):
        pointer=re.fullmatch(r'(\w+),0x([0-9a-f]+)',arg)
        if op!='l.li' or not pointer or int(pointer[2],16)!=gate:continue
        for j,(at,store,operand) in enumerate(code[i+1:],i+1):
            value=re.fullmatch(r'(\w+),0\('+pointer[1]+r'\)',operand)
            if store=='sb' and value:
                # GCC may materialize the shared constant before the gate
                # pointer (normal flag and timing flag both receive one).
                prior=code[max(0,i-4):j] if body_periodic else code[i+1:j]
                definitions=[(k,p) for k,p in enumerate(prior) if p[2].split(',')[0]==value[1] and
                    p[1] not in ('sb','sh','sw','beqz','bnez','beq','bne')]
                if definitions and definitions[-1][1][1]=='li' and definitions[-1][1][2]==value[1]+',1' and not any(
                    p[1] in ('jal','jal16','call','jalr') for p in prior[definitions[-1][0]+1:]):setters.append(at)
    quiet=calls(final,'audio_service_session_reports_ready' if body_periodic else 'audio_service_session_media_quiescent')
    if body_periodic:
        details=re.findall(r'^[0-9a-f]+ <(retired_detail_report(?:\.part\.\d+)?)>:',assembly,re.M)
        if len(details)!=1:raise ValueError('unique retired detail outlet required')
        outlets=('raw_report_once','radio_report_if_quiet',details[0])
        checks['retired_details_include_ledger']=bool(calls(body(details[0]),'ledger_report_once'))
        ready=body('audio_service_session_reports_ready')
        for target in ('audio_service_session_media_quiescent','ws63_native_ssap_quiescent','ws63_native_llcp_parent_retired'):
            checks['normal_ready_'+target]=bool(calls(ready,target))
        # Witness the actual nonzero-result branch to the final return before
        # either release flag is stored, not merely the presence of a call.
        qi=next((i for i,x in enumerate(code) if quiet and x[0]==quiet[0]),None)
        after=code[qi+1:qi+4] if qi is not None else []
        branches=[x for x in after if x[1]=='bnez' and x[2].startswith('a0,')]
        destination=int(branches[0][2].split(',')[1].split()[0],16) if len(branches)==1 else -1
        tail=[x for x in code if x[0]>=destination]
        short_epilogue=(len(tail) in (1,2) and tail[-1][1] in ('ret','popret') and
                        all(x[1] in ('mv','ret','popret') for x in tail))
        # BiSheng also emits an out-of-line stack restore for this five-register
        # frame. Accept only stack loads, the saved result and a direct return.
        full_epilogue=False
        if len(tail)==5 and [x[1] for x in tail]==['addi','mv','ldmia','addi','ret']:
            offset=re.fullmatch(r'(t[0-6]),sp,(\d+)',tail[0][2])
            adjust=re.fullmatch(r'sp,sp,(\d+)',tail[3][2])
            full_epilogue=bool(offset and adjust and 0<=int(offset[2])<int(adjust[1])<=2048 and
                re.fullmatch(r'a0,s(?:[0-9]|1[01])',tail[1][2]) and
                re.fullmatch(r'\{ra(?:,s\d+(?:-s\d+)?)+\},\('+offset[1]+r'\)',tail[2][2]))
        checks['normal_ready_failure_returns_before_release']=bool(
            setters and (short_epilogue or full_epilogue) and destination>setters[0])
    else:outlets=('raw_report_once','radio_report_if_quiet','ledger_report_once')
    report_calls={n:calls(final,n) for n in outlets}
    checks['terminal_release_after_quiet_before_reports']=(len(setters)==len(quiet)==1 and
        quiet[0]<setters[0] and all(len(v)==1 and setters[0]<v[0] for v in report_calls.values()))
    caller=body('audio_service_session_channel_poll')
    checks['no_unguarded_channel_dumps']=not calls(caller,'tx_raw_report') and not calls(caller,'tx_ledger_report')
    if body_periodic:
        endpoint=body('audio_pcm_endpoint_reports_flush')
        checks['endpoint_normal_retirement_terminal_hook']=bool(calls(endpoint,terminal))
        if paced:
            chain=[calls(endpoint,name) for name in (
                'audio_service_session_media_quiescent','ws63_native_deadline_quiescent',
                'audio_service_session_reports_ready','ws63_control_journal_flush',
                'ws63_retired_output_begin',terminal,'ws63_retired_output_end')]
            checks['pacing_scope_after_endpoint_retirement']=all(len(edge)==1 for edge in chain) and all(
                first[0]<second[0] for first,second in zip(chain,chain[1:]))
            checks['pacing_uses_kernel_task_delay']=len(calls(body('ws63_retired_output_after'),'LOS_TaskDelay'))==1
    else:checks['existing_security_retirement_terminal_hook']=bool(calls(body('parent_auth_retired'),'audio_service_session_rx_events_report'))
    if not all(checks.values()):raise ValueError('deferred report link witness failed: '+repr(checks))
    return dict(scope='cold byte gate and ordered actual terminal-call witnesses; no complete CFG, timing or hardware proof',
        checks=checks,guards=guards,gate_setters=setters,terminal=terminal,full_acceptance=False)


FIELDS={
 'SERVICE_T_CAPTURE':'slot kind generation source_generation ticket current counter observed_us before_us after_us local remote fine irq',
 'SERVICE_T_REFERENCE':'slot kind generation owner sequence event remote local fine interval observed_us role irq',
 'SERVICE_T_WINDOW':'slot kind generation counter group earliest_us latest_us after_us through_us irq',
 'TX_COLLECT':'slot generation source_generation ticket targeted valid target after_us through_us wire irq',
 'RX_R1_SAMPLE':'slot generation source_generation epoch group due_us deadline_us observed_us bytes status irq'}


def _rows(data,tag):
    raw=re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' ([^\r\n]+)\r?$',data,re.M)
    rows=[_row(b'[AUDIOPCM] '+tag.encode()+b' '+r+b'\n',tag,FIELDS[tag],'PCM') for r in raw]
    if len(raw)!=data.count(b'[AUDIOPCM] '+tag.encode()+b' ') or any(r is None for r in rows):
        raise ValueError('malformed '+tag)
    return rows


def failed_service_timing_observation(data,role,source_budget=False,clock_provider=0):
    """Retain partial witnesses in a failed boot; never authorize normal life."""
    ready=_row(data,'SERVICE_CHANNEL_READY','generation epoch role irq','CTRL')
    stream=_row(data,'TX_STARTUP_SCOPE','parent generation count irq','PCM')
    lines=re.findall(rb'^\[AUDIOCTRL\] SERVICE_CHANNEL_READY ([^\r\n]+)\r?$',data,re.M)
    wire=re.search(rb'(?:^| )wire=([0-9a-f]{112})(?: |$)',lines[0]) if len(lines)==1 else None
    if not ready or not stream or not wire or type(role) is not int or role not in (0,1) or \
        ready['role']!=role or ready['generation']!=stream['parent'] or ready['irq']!=0 or stream['irq']!=0:
        return dict(observation_pass=False,error='no unique owned failed-epoch service transaction',full_acceptance=False)
    result=service_timing_observation(data,ready['generation'],stream['generation'],ready['epoch'],role,bytes.fromhex(wire[1].decode()),source_budget,clock_provider)
    result.update(scope='FAILED reset epoch partial diagnostics; '+result['scope'],normal_lifetime_accepted=False)
    return result


def periodic_body_scope(data,parent,generation,epoch,role,wire,*,body_budget=None,body_psk4m_version=0):
    """Versioned wire/policy agreement; not full PHY re-derivation or RF proof."""
    if type(body_psk4m_version) is not int or body_psk4m_version not in (0,1) or body_psk4m_version and body_budget!={'version':2,'host_us':2000}:
        raise ValueError('explicit PSK4M BODY requires policy2/Host2000')
    b=_row(data,'BODY_TRANSPORT','version parent epoch role business body mic policy anchor reference irq','CTRL')
    p=_row(data,'BODY_PERIODIC_POLICY','version parent generation native_epoch interval_us sdu body mic quantum_us host_us clock_us ready_phase_us ready_radius_us derived_at_open physical_bound_verified irq','PCM')
    bits=int.from_bytes(wire,'little');field=lambda off,n:(bits>>off)&((1<<n)-1)
    version=1 if body_budget is None else body_budget['version']
    host=1000 if body_budget is None else body_budget['host_us']
    expected=dict(version=version,parent=parent,generation=generation,native_epoch=epoch,interval_us=10000,sdu=320,body=323,
        quantum_us=125,host_us=host,clock_us=250,ready_phase_us=2625,ready_radius_us=2375,derived_at_open=1,physical_bound_verified=0,irq=0)
    checks=dict(unique_scope_and_policy=bool(b and p),wire_geometry=False,wire_scope=False,engineering_policy=False)
    if b and p:
        checks['wire_geometry']=(0<field(120,24)<=20000 and 0<field(144,24)<10000 and
            field(120,24)%125==field(144,24)%125==0 and field(48,16)==80 and field(112,8)==1 and
            field(171,2)==0 and field(173,1)==1 and field(174,2)==0 and field(168,3)==4 and
            all(field(off,n)==v for off,n,v in ((240,12,320),(252,12,320),(264,20,10000),(284,20,10000),
                (304,11,327),(315,11,327),(344,4,1),(348,4,1),(416,8,1),(424,8,1))))
        checks['wire_scope']=(all(b[k]==v for k,v in dict(version=2,parent=parent,epoch=epoch,role=role,
            business=320,body=323,policy=version,anchor=field(120,24),reference=field(144,24),irq=0).items()) and
            b['mic']==p['mic'] in (0,4) and all(b.get(k)==v for k,v in dict(native='opaque',source='software-body-only',
                RF_unique_head='unknown',timing='conditional').items()))
        checks['engineering_policy']=all(p[k]==v for k,v in expected.items())
    if version==2:
        contract=_row(data,'BODY_BUDGET_CONTRACT',
            'version parent generation native_epoch policy source_job_us source_job_verified host_us host_verified clock_verified irq','PCM')
        values=dict(version=1,parent=parent,generation=generation,native_epoch=epoch,policy=2,
            source_job_us=3000,source_job_verified=0,host_us=host,host_verified=0,clock_verified=0,irq=0,
            source_ready='pcm-generation-complete',submit_end='adapter-complete-SDU-entry',
            host_begin='last-new-PDU-RF-end',host_end='owned-complete-SDU',dispatch_begin='protocol-target',
            dispatch_end='formal-callback',source_job_scope='due-to-Host-return')
        checks['explicit_unverified_budget_boundaries']=bool(contract and all(contract.get(k)==v for k,v in values.items()))
        # Independently reproduce the selected standard row, not a payload-only
        # rate estimate. Both reuse the same service/source-phase equations.
        if body_psk4m_version:
            from audit_airtime import expected
            frame=expected((331,0,10,2,2))[-1]
            phy_fields=((224,4,1),(228,4,1),(232,2,2),(234,2,2),(236,2,2),(238,2,2))
        else:
            frame=10+32+40+(327+4)*8+24
            phy_fields=((224,4,0),(228,4,0),(232,2,0),(234,2,0),(236,2,3),(238,2,3))
        slots=(frame+125+124)//125
        anchor=((slots*125+frame+host+250+124)//125)*125
        refs=[r for r in range(6500,10000,125) if any(
            250+phase+3000<=r-1250 and 250+phase+3500<=((anchor+r)%10000 or 10000)-250
            for phase in range(250,2001,125))]
        checks['model_A_R_derived']=bool(refs and p and p['mic']==4 and
            field(120,24)==anchor and field(144,24)==refs[0] and
            all(field(off,n)==v for off,n,v in ((64,16,slots*2),(326,9,slots),(335,9,slots),
                (80,16,125),(96,16,125),(432,1,0),(433,1,0))+phy_fields))
        if body_psk4m_version:
            from phy_evidence import field_observation
            phy=field_observation(data,role,body_delays_us=(anchor,refs[0])) if refs else None
            checks['PSK_native_installation_readback']=bool(phy and phy['register_observation_pass'])
    else:
        checks['no_unselected_budget_contract']=b'] BODY_BUDGET_CONTRACT ' not in data
    return dict(**({'PSK_native':phy} if body_psk4m_version else {}),checks=checks,observation_pass=all(checks.values()),scope_record=b,policy_record=p,
        full_phy_derived=False,header_owner_proven=False,standard_RF_proven=False,full_acceptance=False)


def source_phase_policy_matches(data,parent,stream,version,blocked_begin=0,blocked_end=0):
    """Cold declaration check only; no service/physical-bound proof."""
    if type(version) is not int or version not in (0,1,2,3):raise ValueError('unknown source phase objective revision')
    count=data.count(b'] SOURCE_PHASE_POLICY ')
    if not version:return count==0
    fields='version parent generation absolute_period bound_verified irq'
    expected=dict(version=version,parent=parent,generation=stream,objective='max-slack',window='unchanged',absolute_period=1,bound_verified=0,irq=0)
    if version in (2,3):
        if not 0<blocked_begin<blocked_end:return False
        fields+=' previous_rx_before_us previous_rx_after_us grace_us'
        expected.update(previous_rx_before_us=blocked_begin,previous_rx_after_us=blocked_end,grace_us=2000)
    return count==1 and _row(data,'SOURCE_PHASE_POLICY',fields,'PCM')==expected


def preparation_grid_matches(data,parent,stream,role,opening,through,previous_rx,origin,budget):
    """Independently check T scratch placement. The positive Host grid still has to fit."""
    row=_row(data,'SOURCE_PREP_GRID',
        'version parent generation role lead_us scratch_us prepare_us host_budget_us irq','PCM')
    return (role==1 and data.count(b'] SOURCE_PREP_GRID ')==1 and
            row==dict(version=1,parent=parent,generation=stream,role=1,lead_us=1500,
                      scratch_us=500,prepare_us=origin,host_budget_us=budget,irq=0) and
            0<through-10000<origin==opening-1500 and origin+500<=previous_rx and
            opening<budget<=through)


def service_timing_observation(data,generation,stream,epoch,role,wire,source_budget=False,clock_provider=0,*,body_periodic=False,body_budget=None,rx_identity_diagnostic_version=1,body_psk4m_version=0,rx_controller=0,source_slack=0):
    """Join by actual owned ticket/group; never infer matching adjacent pulses."""
    if (any(type(v) is not int or not 0<v<2**32 for v in (generation,stream,epoch)) or
        type(role) is not int or role not in (0,1) or type(wire) is not bytes or len(wire)!=56 or type(source_budget) is not bool):
        raise ValueError('explicit normal native/stream/OPEN owners, role and accepted IND required')
    if type(clock_provider) is not int or clock_provider not in (0,1):raise ValueError('explicit clock provider revision0/1 required')
    if type(body_periodic) is not bool or body_periodic and not source_budget:
        raise ValueError('periodic BODY requires its selected source budget')
    if type(body_psk4m_version) is not int or body_psk4m_version not in (0,1) or body_psk4m_version and not body_periodic:
        raise ValueError('explicit PSK4M BODY observation owner required')
    if type(rx_identity_diagnostic_version) is not int or rx_identity_diagnostic_version not in (1,2) or rx_identity_diagnostic_version==2 and not body_periodic:
        raise ValueError('RX diagnostic2 requires explicit periodic BODY')
    if type(rx_controller) is not int or rx_controller not in (0,1) or rx_controller and (not body_periodic or clock_provider):raise ValueError('typed RX-only source requires ordinary TX BODY')
    if type(source_slack) is not int or source_slack not in (0,1,2,3) or source_slack and not (body_periodic and body_psk4m_version):raise ValueError('typed source slack requires periodic PSK4M')
    pcm_bytes=320 if body_periodic else 1440
    a=acceptance_observation(data,generation,stream,323 if body_periodic else pcm_bytes,body_periodic=body_periodic)
    counter=native_tx_counter_observation(data,1,generation,stream)
    rx=rx_task_window_observation(data,generation,epoch,role,wire,rx_controller or clock_provider,diagnostic_version=rx_identity_diagnostic_version)
    s=_row(data,'SERVICE_TIMING_SCOPE','generation source_generation version anchor_us reference_us phase_us setup_us grace_us attempts accepted rejected rx_mapped clock_errors origins origin_valid samples bound_verified irq','PCM')
    r1=_row(data,'RX_R1_SCOPE','generation source_generation epoch held dispatches late incomplete rejected_late clock_errors backwards samples irq','PCM')
    bits=int.from_bytes(wire,'little');instant=(bits>>16)&0xffffffff;g=(bits>>48)&65535
    anchor=(bits>>120)&0xffffff if body_periodic else 8000
    reference=(bits>>144)&0xffffff if body_periodic else 6000
    checks={'owned_acceptance':a['observation_pass'],'counter_retirement':counter['observation_pass'],
        'owned_rx_projection':rx['observation_pass'],'exact_experiment':bool(s and
            all(s[k]==v for k,v in dict(generation=generation,source_generation=stream,version=3 if body_periodic else 2 if source_budget else 1,anchor_us=anchor,
             reference_us=reference,setup_us=1000,grace_us=2000,origin_valid=1,samples=4,bound_verified=0,irq=0).items()) and
            (source_budget or s['phase_us']==2000) and
            s['attempts']==s['accepted']+s['rejected'] and s['accepted']==counter.get('ledger',{}).get('submitted') and
            4<=s['accepted']<2**32 and 0<=s['rejected']<2**32 and 0<s['origins']<2**32 and
            (bits>>120)&0xffffff==anchor and (bits>>144)&0xffffff==reference and g==80),
        'five_unique_clock_points':False,'exact_collection_windows':False,'target_bound_publication':False,
        'actual_initial_origin':False,'absolute_source_schedule':False,'owned_r1_dispatch':False,
        'r1_matches_rx_target':False,'formal_callback_after_host_dispatch':False}
    body_scope=None
    if body_periodic:
        identities=rx_identity_observation(data,generation,epoch,role,wire,diagnostic_version=rx_identity_diagnostic_version)['records']['RX_IDENTITY']
        checks['native_BODY_extent']=bool(len(identities)==4 and all(v and v['bytes']==323 for v in identities))
        body_scope=periodic_body_scope(data,generation,stream,epoch,role,wire,body_budget=body_budget,body_psk4m_version=body_psk4m_version)
        checks['explicit_periodic_body_policy']=body_scope['observation_pass']
    phase_budget=None
    if source_budget:checks['source_phase_budget']=False
    early_grid=b'] SOURCE_PREP_GRID ' in data
    if early_grid:checks['T_preparation_grid']=False
    if clock_provider:checks['owned_controller_choices']=False
    records={};samples=[];errors=[]
    try:
        records={tag:_rows(data,tag) for tag in FIELDS}
        maps={tag:{(r['kind'],r['slot']):r for r in records[tag]} for tag in ('SERVICE_T_CAPTURE','SERVICE_T_REFERENCE','SERVICE_T_WINDOW')}
        if clock_provider:
            from controller_clock_evidence import _records,STAMP,stamp_match
            stamps=_records(data,'SERVICE_T_CONTROLLER',STAMP);records['SERVICE_T_CONTROLLER']=stamps
            checks['owned_controller_choices']=len(stamps)==4 and [s['slot'] for s in stamps]==list(range(4))
            sm={s['slot']:s for s in stamps}
        keys={(1,0)}|{(0,i) for i in range(4)}
        checks['five_unique_clock_points']=all(len(records[t])==5 and set(m)==keys for t,m in maps.items())
        collect={r['ticket']:r for r in records['TX_COLLECT']}
        accepts={r['ticket']:r for r in a['records'] if r is not None}
        startup={r['ticket']:r for r in counter['samples']}
        windows=publication=checks['five_unique_clock_points']
        origin_window=None
        if windows:
            for key in sorted(keys):
                c,r,w=(maps[t][key] for t in maps)
                group=(instant+c['counter']*g)%2**30
                point=conditional_task_window(dict(c,local_tick=c['local'],remote_fine=c['fine']),r,group)
                opening=point['latest_us']-reference
                through=min(point['earliest_us']-1000,point['earliest_us']-reference+10000)
                windows &= (all(z['generation']==generation and z['irq']==0 for z in (c,r,w)) and
                    c['source_generation']==stream and r['owner']==generation and r['role']==role and
                    0<=c['current']<=c['counter']<=c['current']+2<2**39 and
                    c['after_us']<=c['observed_us']<2**64 and c['observed_us']-c['after_us']<=100000 and
                    w['counter']==c['counter'] and w['group']==group and
                    w['earliest_us']==point['earliest_us'] and w['latest_us']==point['latest_us'] and
                    w['after_us']==opening and w['through_us']==through and 0<opening<through)
                if key[0]==0:
                    if clock_provider:
                        stamp=sm.get(key[1])
                        checks['owned_controller_choices'] &= bool(stamp_match(stamp,
                            dict(c,local_tick=c['local']),r,generation,stream,c['ticket'],0) and
                            stamp['now_us']<=c['observed_us'])
                    t=collect.get(c['ticket']);accepted=accepts.get(c['ticket']);native=startup.get(c['ticket'])
                    publication &= bool(t and accepted and native and t['generation']==generation and t['source_generation']==stream and
                        t['slot']==c['slot'] and t['targeted']==t['valid']==1 and t['irq']==0 and
                        t['target']==t['wire']==native['wire']==c['counter'] and
                        t['after_us']==opening and t['through_us']==through and
                        opening<accepted['before_us']<=accepted['after_us']<=through and
                        c['observed_us']<=accepted['copy_begin_us'])
                else:
                    origin_window=(c,opening,through)
                samples.append(dict(kind=key[0],slot=key[1],ticket=c['ticket'],counter=c['counter'],
                    group_window_us=[point['earliest_us'],point['latest_us']],collect_after_us=opening,collect_through_us=through))
        checks['exact_collection_windows']=windows
        checks['target_bound_publication']=bool(publication and len(collect)==len(records['TX_COLLECT'])==4 and set(collect)==set(accepts)==set(startup))
        origin=_row(data,'SOURCE_ORIGIN','generation producer_us origin_us pending waiting period_us lead_us irq','PCM')
        if origin_window and origin:
            c,opening,through=origin_window
            scheduled=opening-1500 if early_grid else opening+(s['phase_us'] if source_budget and s else 2000)
            checks['actual_initial_origin']=(c['ticket']==0 and origin['generation']==stream and origin['lead_us']==origin['irq']==0 and
                origin['period_us']==10000 and 0<origin['producer_us']<=c['observed_us'] and
                origin['origin_us']==scheduled<=through and
                1000<=origin['origin_us']-c['observed_us']<=15000)
            raw=re.findall(rb'^\[AUDIOPCM\] SOURCE_SCHEDULE ([^\r\n]+)\r?$',data,re.M)
            schedule=[_row(b'[AUDIOPCM] SOURCE_SCHEDULE '+v+b'\n','SOURCE_SCHEDULE',
                'slot generation ticket index scheduled_us generated_us deadline_us irq','PCM') for v in raw]
            checks['absolute_source_schedule']=(len(schedule)==data.count(b'[AUDIOPCM] SOURCE_SCHEDULE ')==4 and
                all(v is not None for v in schedule) and len({v['ticket'] for v in schedule})==4 and
                all(v['generation']==stream and v['irq']==0 and v['index']>=0 and
                    v['scheduled_us']==origin['origin_us']+v['index']*10000 and
                    v['scheduled_us']<=v['generated_us']<v['deadline_us']==v['scheduled_us']+100000 and
                    v['ticket'] in accepts and v['deadline_us']==accepts[v['ticket']]['deadline_us'] for v in schedule))
            if source_budget:
                fields='generation source_generation checks failures valid minimum_us preferred_us quantum_us source_job_us handoff_us phase_us due_us source_end_us rx_ready_us collection_slack_us receive_slack_us irq'
                record=_row(data,'SOURCE_PHASE_BUDGET',fields,'PCM')
                reference=maps['SERVICE_T_REFERENCE'][(1,0)]
                group=(instant+c['counter']*g)%2**30
                # Independent periodic r1 construction and exhaustive phase
                # grid, not the C solver's clamp implementation. Explicit
                # current BN1/FT1 experiment; no RF/clock proof is inferred.
                period=10000;anchor=(bits>>120)&0xffffff;ref=(bits>>144)&0xffffff
                after=(anchor+ref)%period or period
                coarse,fine=divmod(after-ref,125)
                target=(group+coarse)%2**30
                window=conditional_task_window(dict(c,local_tick=c['local'],remote_fine=c['fine']),reference,target,fine)
                feasible=[v for v in range(250,2001,125) if opening+v+3000<=through and
                    opening+v+3500<=window['earliest_us']]
                slack=source_slack
                blocked_begin=window['earliest_us']-period if slack in (2,3) else 0
                blocked_end=window['latest_us']-period+2000 if slack in (2,3) else 0
                if slack in (2,3):
                    # Preserve the full dispatch exclusion proof for both. In
                    # v3 only scratch preparation has an earlier reservation.
                    conservative=[v for v in feasible if opening+v+3500<=blocked_begin or opening+v>=blocked_end]
                    if slack==2 or not conservative:
                        feasible=conservative
                    else:
                        start=window['latest_us']-period+500
                        feasible=[v for v in feasible if opening+v+3500<=blocked_begin or opening+v>=start]
                phase=(min(feasible) if slack else max(feasible)) if feasible else None
                if slack:
                    checks['source_phase_objective']=source_phase_policy_matches(data,generation,stream,slack,blocked_begin,blocked_end)
                elif b'] SOURCE_PHASE_POLICY ' in data:
                    checks['unexpected_source_phase_objective']=False
                expected=dict(generation=generation,source_generation=stream,failures=0,valid=1,
                    minimum_us=250,preferred_us=2000,quantum_us=125,source_job_us=3000,handoff_us=500,irq=0)
                if early_grid:
                    checks['T_preparation_grid']=bool(body_periodic and body_psk4m_version==1 and
                        slack==3 and record and phase is not None and preparation_grid_matches(
                            data,generation,stream,role,opening,through,blocked_begin,origin['origin_us'],opening+phase))
                checks['source_phase_budget']=bool(record and s and phase is not None and
                    all(record[k]==v for k,v in expected.items()) and 0<record['checks']<2**32 and
                    all((bits>>offset)&mask==1 for offset,mask in ((344,15),(348,15),(416,255),(424,255))) and
                    all((bits>>offset)&0xfffff==period for offset in (264,284)) and
                    record['phase_us']==s['phase_us']==phase and
                    record['due_us']==opening+phase and
                    (checks['T_preparation_grid'] if early_grid else record['due_us']==origin['origin_us']) and
                    record['source_end_us']==opening+phase+3000 and record['rx_ready_us']==opening+phase+3500 and
                    record['collection_slack_us']==through-record['source_end_us'] and
                    record['receive_slack_us']==window['earliest_us']-record['rx_ready_us'])
                phase_budget=dict(record=record,recomputed_rx_window=window,recomputed_phase_us=phase,
                    feasible_phases_us=feasible,observation_pass=checks['source_phase_budget'],
                    physical_bound_verified=False,full_acceptance=False)
        dispatch=records['RX_R1_SAMPLE']
        checks['owned_r1_dispatch']=bool(r1 and r1['generation']==generation and r1['source_generation']==stream and
            0<r1['epoch']<2**32 and r1['irq']==0 and r1['samples']==4 and r1['dispatches']>=4 and
            len(dispatch)==4 and [v['slot'] for v in dispatch]==list(range(4)) and
            all(v['generation']==generation and v['source_generation']==stream and v['epoch']==r1['epoch'] and v['irq']==0 and
                v['bytes']==pcm_bytes and v['status']==0 and 0<v['due_us']<=v['observed_us']<v['deadline_us']<2**64 and
                v['deadline_us']==v['due_us']+2000 for v in dispatch))
        if rx['observation_pass']:
            # RX identity rows are returned by the nested identity observer.
            identities=rx_identity_observation(data,generation,epoch,role,wire,diagnostic_version=rx_identity_diagnostic_version)['records']['RX_IDENTITY']
            targets={v['sdu']:w['latest_us'] for v,w in zip(identities,rx['records']['RX_TASK_WINDOW'])}
            checks['r1_matches_rx_target']=len(targets)==4 and len(dispatch)==4 and all(targets.get(v['group'])==v['due_us'] for v in dispatch)
        raw=re.findall(rb'^\[AUDIOPCM\] SAMPLE ([^\r\n]+)\r?$',data,re.M)
        callbacks=[_row(b'[AUDIOPCM] SAMPLE '+v+b'\n','SAMPLE','seq bytes capture_us generation irq','PCM') for v in raw]
        by_sequence={v['seq']:v for v in callbacks if v is not None}
        checks['formal_callback_after_host_dispatch']=(len(callbacks)==data.count(b'[AUDIOPCM] SAMPLE ')==len(by_sequence)==4 and
            len(dispatch)==4 and all(v is not None and v['generation']==stream and v['irq']==0 and v['bytes']==pcm_bytes for v in callbacks) and
            all(v['group']%65536 in by_sequence and by_sequence[v['group']%65536]['capture_us']>=v['observed_us'] for v in dispatch))
    except (ValueError,KeyError,TypeError) as error:errors.append(str(error))
    quality=bool(s and r1 and s['rejected']==s['clock_errors']==0 and
        all(r1[k]==0 for k in ('late','incomplete','rejected_late','clock_errors','backwards')))
    result=dict(scope=('explicit periodic BODY323/PCM320 wire-A/R conditional collection and Host r1 dispatch' if body_periodic else 'explicit one-PDU A8/R6 conditional collection and Host r1 task dispatch')+'; final application PCM checked separately; NOT calibrated/E2E latency, all SDUs, RF or AUTO acceptance',
        observation_pass=all(checks.values()),checks=checks,quality_without_rejection=quality,
        scope_record=s,r1_record=r1,records=records,samples=samples,errors=errors,
        physical_bound_verified=False,full_acceptance=False)
    if source_budget:result['source_phase_budget']=phase_budget
    if body_periodic:result.update(body_policy=body_scope,native_bytes=323,business_bytes=320)
    return result


def periodic_body_rx_chain_observation(data,build,parent,stream,native_epoch,role,*,owner_revision=1):
    """Existing first4 failure records, not complete causes or a new PCM gate."""
    from pcm_profile import rx_admission_policy
    from parameter_evidence import rx_admission_records,rx_admission_local_parts,decode_wire
    from wake_budget_evidence import r1_failure_observation
    from secure_pcm_evidence import child_install_observation
    selected=rx_admission_policy(build)
    result=dict(version=selected,rows=[],full_acceptance=False,physical_bound_verified=False,
        all_failure_causes_proven=False,scope='first4 stored failure prefix only; same-board publication/take/projection wall time, not RF/CPU or calibrated r1')
    marker=b'[AUDIOPCM] R1_RX_CHAIN'
    if not selected:return dict(result,observation_pass=marker not in data,exercised=False)
    try:
        if type(owner_revision) is not int or owner_revision not in (1,2):
            raise ValueError('typed explicit RX-chain owner revision1/2 required')
        archives=None
        if owner_revision==2:
            from pcm_profile import body_restart_policy
            from pcm_restart_evidence import cycle_time_observation,cycle_native_observation
            if body_restart_policy(build)!=1:raise ValueError('retained BODY declaration required')
            windows=cycle_time_observation(data,2,receive_budget=True,semantics_version=2)
            native=cycle_native_observation(data,windows['records']['CYCLE_TIME'])
            if not windows['observation_pass'] or not native['observation_pass']:
                raise ValueError('complete retained time/native receipts required')
            archives={n['generation']:n for n in native['records']['CYCLE_NATIVE']}
            if len(archives)!=2 or windows['records']['CYCLE_TIME'][-1]['generation']!=stream:
                raise ValueError('two disjoint streams and final stream owner required')
        failure=r1_failure_observation(data,parent,stream,**(dict(owner_revision=2,expected_cycles=2) if owner_revision==2 else {}))
        child=child_install_observation(data,role);c=child.get('records',{}).get('child')
        if not failure['observation_pass'] or not child['observation_pass'] or not c or c['generation']!=parent or c['epoch']!=native_epoch:
            raise ValueError('original bounded failure/Host and child installation identities required')
        wires=re.findall(rb'^\[AUDIOCTRL\] SERVICE_CHANNEL_READY [^\r\n]*\bwire=([0-9a-f]{112})(?: |\r?$)',data,re.M)
        identity=_row(data,'RX_IDENTITY_SCOPE','generation origin irq','PCM')
        if len(wires)!=1 or not identity or identity['generation']!=parent or identity['origin']!=identity['irq'] or identity['origin']!=0:
            raise ValueError('single fresh BN1/FT1 native group origin required')
        wire=decode_wire(wires[0].decode())
        if any(wire[f'{d}_{k}']!=1 for d in ('first','second') for k in ('new_packets','flush')):
            raise ValueError('unknown native group geometry')
        h=_row(data,'R1_RX_CHAIN_SCOPE','version parent admission_late captured omitted invalid capacity irq','PCM')
        total=failure['record']['admission_late'];failures={f['slot']:f for f in failure['records']['failures'] if f['kind']==1}
        hosts={x['slot']:x for x in failure['records']['hosts']}
        if not h or h['version']!=1 or h['parent']!=parent or h['admission_late']!=total or h['capacity']!=4 or h['irq'] or h['captured']!=len(failures) or h['omitted']!=total-h['captured'] or not 0<=h['invalid']<=h['captured']:
            raise ValueError('bounded RX-chain scope/prefix accounting differs')
        raw=rx_admission_records(data,h)
        if [x['slot'] for x in raw]!=list(failures):raise ValueError('missing, duplicate or unordered captured failure identity')
        invalid=0
        for row in raw:
            f=failures[row['slot']];host=hosts[row['slot']]
            if (row['version']!=1 or row['irq'] or host['result'] or host['running']!=1 or
                any(row[k]!=f[k] for k in ('parent','generation','epoch','ordinal')) or
                (row['generation']!=stream if archives is None else row['generation'] not in archives) or
                row['parent']!=row['native_parent'] or row['parent']!=parent or
                row['native_rx_epoch']!=f['epoch'] or row['handle']!=c['iob'] or not 0<=row['native_base']<2**39 or
                row['native_base']!=f['group'] or (row['air_control']>>3)&31 or
                any(not 0<=row[k]<65536 for k in ('event','sed_group','air_control'))):
                raise ValueError('same-entry body/native RX epoch/BN1 identity mismatch')
            if archives is not None:
                archive=archives[row['generation']]
                if (archive['parent']!=parent or archive['native_epoch']!=c['epoch'] or
                    archive['rx_epoch']!=row['native_rx_epoch']):
                    raise ValueError('retained child and RX epochs do not map to this stream')
            parts,valid=rx_admission_local_parts(row,f,host,native_epoch)
            invalid+=int(not valid);result['rows'].append(parts)
        if invalid!=h['invalid']:raise ValueError('clock invalid accounting differs')
        result.update(record=h,exercised=bool(raw),bounded_prefix_valid=not invalid,
            uncaptured_admission_failures=h['omitted'],full_failure_coverage=h['omitted']==0 and not invalid,
            observation_pass=not invalid)
        if owner_revision==2:result.update(owner_semantics_version=2,native_archives=list(archives.values()))
    except (ValueError,KeyError,TypeError) as error:result.update(observation_pass=False,error=str(error))
    return result


def _rx_wait_bucket(row,source,window):
    """Strictly order the entire RX publication bracket against verified Host boundaries."""
    c=row['record'];h=row['host_post_context']
    begin,end=c['enqueue_before_us'],c['enqueue_after_us']
    entry,previous=h['host_enter_us'],h['previous_exit_us']
    if not window['request_us']<=begin<=end<=row['decision_us']<=window['end_us']:
        return 'conflict','publication_outside_retained_generation'
    if source['kind'] and (source['parent'],source['generation'])!=(c['parent'],c['generation']):
        return 'conflict','source_post_owner_differs'
    if source['mask']>=3 and source['flush_enter_us']<source['host_enter_us']:
        return 'conflict','flush_before_source_post_entry'
    if entry<window['request_us']:
        return 'unknown','post_crosses_generation_boundary'
    if entry<begin:
        return 'same_post','publication_after_current_entry'
    if entry<=end:
        return 'unknown','publication_touches_current_entry'
    if not previous or previous<window['request_us']:
        return 'unknown','previous_exit_not_in_generation'
    if previous<begin:
        return 'previous_post_exited','publication_between_posts'
    if previous<=end:
        return 'unknown','publication_touches_previous_exit'
    # An exit during the wait alone does not establish when that post began.
    # Kind 2 binds the exact previous entry and exit to the failure snapshot.
    if source['kind']!=2:
        return 'unknown','previous_entry_unobserved'
    if not window['request_us']<=source['host_enter_us']<begin:
        return 'unknown','previous_entry_not_proven_before_publication_in_generation'
    if source['mask']!=7 or source['flush_return_us']>=begin:
        return 'unknown','previous_flush_not_proven_returned_before_publication'
    return 'previous_tail_overlap','publication_after_previous_flush_before_exit'


def periodic_body_rx_wait_observation(data,build,parent,stream,native_epoch,role):
    """Opt-in retained BODY diagnostic on one UART, separate from all campaign verdicts.

    Buckets describe the local time of RX publication relative to the post
    that took it. The TX source stamps identify Host intervals only. Neither
    wake causality, matching TX/RX SDUs nor RF delivery follows from overlap.
    """
    from pcm_restart_evidence import cycle_native_observation
    from source_distribution_evidence import rx_admission_crossing
    from wake_budget_evidence import post_phase_observation,_retained_failure_windows
    counts=dict(previous_post_exited=0,previous_tail_overlap=0,same_post=0,unknown=0,conflict=0)
    result=dict(version=1,observation_pass=False,rows=[],counts=counts,full_failure_coverage=False,
        scope='bounded admission failures only, local wall time including preemption and IRQs',
        causation_proven=False,rf_proven=False,physical_bound_verified=False,full_acceptance=False)
    try:
        if (any(type(v) is not int or not 0<v<2**32 for v in (parent,stream,native_epoch)) or
                type(role) is not int or role not in (0,1)):
            raise ValueError('explicit positive owners and role0/1 required')
        ready=_row(data,'SERVICE_CHANNEL_READY','generation epoch role','CTRL')
        if (any(data.count(marker)!=1 for marker in (b'[AUDIOPCM] BOOT ',b'[AUDIOCTRL] BOOT ')) or
                not ready or (ready['generation'],ready['epoch'],ready['role'])!=(parent,native_epoch,role)):
            raise ValueError('single boot and matching READY required')
        chain=periodic_body_rx_chain_observation(data,build,parent,stream,native_epoch,role,owner_revision=2)
        if not chain['observation_pass'] or chain.get('owner_semantics_version')!=2:
            raise ValueError(chain.get('error','verified retained RX chain required'))
        scope=chain['record']
        result.update(admission_late=scope['admission_late'],captured=scope['captured'],omitted=scope['omitted'])
        windows=_retained_failure_windows(data,parent,stream,2)['windows']
        native=cycle_native_observation(data,list(windows.values()))
        if (not native['observation_pass'] or len(native['deltas'])!=2 or
                sum(d['push_late'] for d in native['deltas'])!=scope['admission_late']):
            raise ValueError('retained STOP admission totals disagree with RX failure scope')
        phases=post_phase_observation(data,parent,stream,retained_cycles=2,
            relay_version=build.get('pcm_relay_source_version',0),
            accounting_version=build.get('pcm_source_accounting_version',0))
        if not phases['observation_pass']:
            raise ValueError('unverified Host source posts: '+repr(phases['errors']))
        # The stored prefix can also contain dispatch failures. Join by the
        # verified failure slot, never by admission row index or time proximity.
        sources={p['slot']:p['record'] for p in phases['failures']}
        posts={};rows=[]
        for row in chain['rows']:
            c=row['record'];h=row['host_post_context'];source=sources[c['slot']]
            context=(c['generation'],h['host_enter_us'],h['enqueue_begin_us'],h['previous_post'],h['previous_exit_us'])
            if posts.setdefault(h['post'],context)!=context:
                raise ValueError('one Host post changed owner or timing boundaries')
            bucket,reason=_rx_wait_bucket(row,source,windows[c['generation']])
            rows.append(dict(row,bucket=bucket,reason=reason,source_post=source,
                crossing=rx_admission_crossing(row),
                publication_end_to_post_enqueue_begin_us=h['enqueue_begin_us']-c['enqueue_after_us']))
        cycles=[]
        for archive,delta in zip(chain['native_archives'],native['deltas']):
            cycle={k:archive[k] for k in ('parent','generation','native_epoch','rx_epoch')}
            local=dict.fromkeys(counts,0)
            for row in rows:
                if row['record']['generation']==cycle['generation']:local[row['bucket']]+=1
            captured=sum(local.values())
            if captured>delta['push_late']:raise ValueError('captured admissions exceed their STOP generation')
            cycles.append(dict(cycle,counts=local,captured=captured,admission_late=delta['push_late'],
                omitted=delta['push_late']-captured))
        for row in rows:counts[row['bucket']]+=1
        classified=len(rows)-counts['unknown']-counts['conflict']
        result.update(rows=rows,cycles=cycles,exercised=bool(rows),classified=classified,observation_pass=not counts['conflict'],
            full_failure_coverage=bool(classified and classified==scope['admission_late']))
    except (KeyError,ValueError,TypeError) as error:
        result.update(error=str(error))
    return result


def _reserve_irq_interval(exit_us, enqueue_us, reserve_us, before, after):
    """Bound measured outer IRQ residence after FIFO publication, on one TCXO."""
    elapsed=reserve_us-exit_us
    irq=(after-before) & 0xffffffff
    if not 0<exit_us<=enqueue_us<=reserve_us or not irq<=elapsed<2**32:
        raise ValueError('IRQ delta outside the bounded inter-post interval')
    gap=reserve_us-enqueue_us
    lo=max(0,irq-(enqueue_us-exit_us))
    hi=min(irq,gap)
    return dict(interpost_us=elapsed,interpost_irq_us=irq,publication_to_reserve_us=gap,
                tracked_irq_us=[lo,hi],outside_tracked_irq_us=[gap-hi,gap-lo])


def _gap_records(data,marker,fields,expected):
    pattern=rb'^'+re.escape(marker)+b' '+b' '.join(k.encode()+rb'=([0-9]+)' for k in fields)+rb'\r?$'
    samples=[dict(zip(fields,map(int,values))) for values in re.findall(pattern,data,re.M)]
    if len(samples)!=expected or len(samples)!=data.count(marker):
        raise ValueError('missing or ambiguous inter-post IRQ record')
    return samples


def _irq_part_bounds(parts,bounds):
    """Marginal bounds. A nested handler belongs to its outer id for this measurement."""
    totals={name:(parts['r'+suffix]-parts['x'+suffix]) & 0xffffffff
            for name,suffix in (('irq47','47'),('irq27','27'),('other','o'))}
    # The complete interval is shorter than 2^32 us. Do not mask the sum:
    # a crossed pair of classes could otherwise conceal a second wrap.
    if sum(totals.values())!=bounds['interpost_irq_us']:
        raise ValueError('outer IRQ class durations do not partition the total')
    after=bounds['publication_to_reserve_us']
    before=bounds['interpost_us']-after
    return dict(interpost_us=totals,completed_mod32=(parts['rn']-parts['xn']) & 0xffffffff,
                publication_to_reserve_us={k:[max(0,v-before),min(v,after)] for k,v in totals.items()})


def _rx_reserve_gaps(data,build,wait,joined):
    from pcm_profile import rx_reserve_irq_policy
    marker=b'[AUDIOPCM] R1_RX_GAP'
    extra=b'[AUDIOPCM] R1_IRQ_PART'
    revision=rx_reserve_irq_policy(build).get('pcm_rx_reserve_irq_version',0)
    if revision!=2 and extra in data:raise ValueError('undeclared IRQ parts')
    if not revision:
        if marker in data:raise ValueError('undeclared inter-post IRQ record')
        return  # Preserve old reports byte for byte. No historical IRQ inference.
    fields=('version slot parent generation epoch ordinal group prior_parent prior_gen exit_token '
            'reserve_token exit_irq_us reserve_irq_us irq').split()
    samples=_gap_records(data,marker,fields,len(joined))
    cols='version slot parent generation exit reserve x47 x27 xo xn r47 r27 ro rn irq'.split()
    parts=_gap_records(data,extra,cols,len(joined)) if revision==2 else [None]*len(joined)
    posts={}
    for gap,row,out,part in zip(samples,wait['rows'],joined,parts,strict=True):
        w=out['receipt']; h=row['host_post_context']; c=row['record']
        if (any(not 0<=v<2**(64 if k=='group' else 32) for k,v in gap.items()) or
                gap['version']!=revision or any(gap[k]!=w[k] for k in fields[1:7]) or gap['irq'] or
                gap['reserve_token']!=w['take_token'] or not 0<gap['exit_token']<w['take_token']):
            raise ValueError('missing, stale or invalid inter-post IRQ stamps')
        stamps=tuple(gap[k] for k in fields[7:-1])
        if part is not None:
            if (part['version']!=1 or part['irq'] or any(v>=2**32 for v in part.values()) or
                    any(part[k]!=gap[k] for k in cols[1:4]) or
                    (part['exit'],part['reserve'])!=(gap['exit_token'],gap['reserve_token'])):
                raise ValueError('foreign IRQ parts or missing owner')
            for prefix,total in (('x','exit_irq_us'),('r','reserve_irq_us')):
                if sum(part[prefix+k] for k in ('47','27','o')) % 2**32 != gap[total]:
                    raise ValueError('IRQ parts do not match boundary')
            stamps+=tuple(part[k] for k in cols[6:-1])
        if posts.setdefault(w['take_post'],stamps)!=stamps:
            raise ValueError('different inter-post IRQ stamps on one Host post')
        value=dict(record=gap,bounds=None,reason=None)
        if part is not None:value['parts']=part
        if (gap['prior_parent'],gap['prior_gen'])!=(w['parent'],w['generation']):
            value['reason']='previous_owner_differs'
        elif h['previous_post']+1!=w['take_post'] or gap['exit_token']+1!=w['take_token'] or w['cancelled']:
            value['reason']='nonconsecutive_publication'
        elif out['same_reservation'] or row['bucket']!='previous_post_exited':
            value['reason']='not_between_exit_and_reservation'
        elif gap['exit_token']!=w['notify_token'] or h['previous_post']!=w['notify_post']:
            raise ValueError('publication conflicts with the RX notification')
        else:
            bounds=_reserve_irq_interval(h['previous_exit_us'],c['enqueue_after_us'],w['reserve_us'],
                                         gap['exit_irq_us'],gap['reserve_irq_us'])
            # Strict push requires now < delivery. Keep the measured post-
            # reservation work fixed for this counterfactual only.
            needed=row['decision_us']-row['target_us']+1
            if needed<=0:raise ValueError('expected a late push')
            value['bounds']=dict(bounds,advance_needed_us=needed,
                tracked_irq_too_short=bounds['tracked_irq_us'][1]<needed)
            if part is not None:value['bounds']['outer']=_irq_part_bounds(part,bounds)
        out['interpost']=value


def _irq_window(begin,end,intervals):
    """Bound marginal occupancy in a union of local half-open intervals."""
    start,total,parts=begin
    stop,last,final=end
    elapsed=stop-start
    span=_reserve_irq_interval(start,start,stop,total,last)
    fields={prefix+k:v for prefix,values in (('x',parts),('r',final)) for k,v in values.items()}
    outer=_irq_part_bounds(fields,span)
    totals=outer['interpost_us']
    completed=outer['completed_mod32']
    covered=0
    cursor=start
    pieces=[]
    for a,b in sorted(intervals):
        if not 0<a<=b:
            raise ValueError('reversed IRQ review interval')
        left,right=max(a,cursor),min(b,stop)
        if right>left:
            covered+=right-left
            cursor=right
            pieces.append([left,right])
    def bounds(n):
        return [max(0,n-(elapsed-covered)),min(covered,n)]
    # Completed is modulo 2^32. The peak lower bound only holds if this
    # short window did not contain an additional full turn of the counter.
    max47=completed-int(totals['irq27']>0)-int(totals['other']>0)
    longest=(totals['irq47']+max47-1)//max47 if max47>0 and totals['irq47'] else None
    return dict(start_us=start,stop_us=stop,elapsed_us=elapsed,outer_us=totals,
        completed_mod32=completed,one_irq47_at_least_us_if_count_unaliased=longest,
        portions_us=pieces,covered_us=covered,tracked_irq_us=bounds(span['interpost_irq_us']),
        marginal_us={k:bounds(n) for k,n in totals.items()})


def _stream_firing(t,row):
    """Latest matching stream timer only. It need not be the wake that serviced this RX."""
    if (t['result'] or t['fault'] or not t['active'] or t['armed'] or not t['token'] or
            t.get('arm_origin')!=2 or t.get('fire_origin')!=2 or t['token']!=t['fire_token'] or
            t['generation']!=t['fire_generation'] or t['generation']!=row['record']['generation'] or
            t['due_us']!=t['fire_due_us'] or not 0<t['armed_us']<=t['fire_us']<=row['decision_us']):
        return None
    due,arm,fire=t['due_us'],t['armed_us'],t['fire_us']
    return dict(token=t['token'],target_us=due,arm_read_us=arm,fire_us=fire,
        arm_minus_target_us=arm-due,fire_minus_target_us=fire-due,
        fire_minus_delivery_us=fire-row['target_us'],fire_minus_cutoff_us=fire-row['cutoff_us'],
        positive_wait_us=max(0,fire-max(due,arm)))


def _irq_windows(wait,joined,timers):
    """Bind previous exit to reservation, and a reservation to its own later exit."""
    reservations,exits,owners,records={},{},{},[]
    for row,out in zip(wait['rows'],joined,strict=True):
        host,c=row['host_post_context'],row['record']
        gap=out['interpost']['record']
        parts=out['interpost']['parts']
        w=out['receipt']
        owner=(w['parent'],w['generation'],w['epoch'])
        rec=dict(slot=w['slot'],group=w['group'],generation=w['generation'],
                 timer=_stream_firing(timers[c['slot']],row),timer_window=None)
        records.append(rec)
        suffixes=('47','27','o','n')
        start=(host['previous_exit_us'],gap['exit_irq_us'],{k:parts['x'+k] for k in suffixes})
        end=(w['reserve_us'],gap['reserve_irq_us'],{k:parts['r'+k] for k in suffixes})
        key=owner+(w['take_token'],w['take_post'])
        if reservations.setdefault(key,end)!=end:
            raise ValueError('different reservation snapshots')
        owners.setdefault(owner,[]).append((c['enqueue_after_us'],c['dequeued_us']))
        if ((gap['prior_parent'],gap['prior_gen'])!=owner[:2] or not host['previous_post']
                or w['cancelled'] or gap['exit_token']+1!=w['take_token']
                or host['previous_post']+1!=w['take_post']):
            continue
        old=owner+(gap['exit_token'],host['previous_post'])
        if exits.setdefault(old,start)!=start:
            raise ValueError('different Host exit snapshots')
        t=rec['timer']
        if t and t['positive_wait_us'] and start[0]<=max(t['arm_read_us'],t['target_us']) and t['fire_us']<=end[0]:
            rec['timer_window']=_irq_window(start,end,[(max(t['arm_read_us'],t['target_us']),t['fire_us'])])
    pairs=[]
    for key in sorted(reservations.keys() & exits.keys()):
        # Both boundaries must name the same publication and owning stream.
        # Never sum overlapping waits or assign the whole bound to one RX.
        a,b=reservations[key],exits[key]
        pairs.append(dict(parent=key[0],generation=key[1],rx_epoch=key[2],token=key[3],post=key[4],
                          fifo_wait_union=_irq_window(a,b,owners[key[:3]])))
    return dict(rows=records,matched_posts=pairs,causation_proven=False,
                scope='Local TCXO only. Timer is stream context, not r1. Nested IRQs count under the outer id.')


def _rx_entry_irqs(data,wait,joined):
    """One retained notification owner's task entry per late push, after validated GAP v2."""
    fields='version slot parent generation epoch ordinal group post token at_us total gle timer other n irq'.split()
    samples=_gap_records(data,b'[AUDIOPCM] R1_ENTRY_IRQ',fields,len(joined))
    rows=[];seen={};schedule={}
    for row,r in zip(wait['rows'],joined,strict=True):
        h=row['host_post_context'];w=r['receipt']
        schedule[w['take_post']]=(w['take_token'],h['host_enter_us'])
    for v,row,r in zip(samples,wait['rows'],joined,strict=True):
        w,h,c=r['receipt'],row['host_post_context'],row['record']
        g,p=r['interpost']['record'],r['interpost']['parts']
        if (v['version']!=1 or v['irq'] or any(v[k]!=w[k] for k in fields[1:7]) or
                any(x>=2**(64 if k in ('group','at_us') else 32) for k,x in v.items()) or
                (v['gle']+v['timer']+v['other'])%2**32!=v['total']):
            raise ValueError('invalid Host entry IRQ receipt')
        item=dict(record=v,window=None,reason=None)
        rows.append(item)
        current=r['same_reservation']
        active=bool(w['state']&4)
        eligible=current or (active and not w['cancelled'] and w['notify_token']==g['exit_token'] and
            w['notify_token']+1==w['take_token'] and w['notify_post']==h['previous_post'] and
            w['notify_post']+1==h['post'])
        if not eligible:
            if any(v[k] for k in fields[7:]):raise ValueError('unowned Host entry IRQ receipt')
            item['reason']='no_current_or_adjacent_active_owner'
            continue
        post=h['post'] if current else h['previous_post']
        source=row['source_post']
        if (not v['token'] or not v['at_us'] or not post or v['post']!=post or
                v['token']!=w['notify_token'] or
                (post in schedule and schedule[post]!=(v['token'],v['at_us'])) or
                (source['kind']==2 and not current and source['host_enter_us']!=v['at_us'])):
            raise ValueError('Host entry differs from the actual publication owner')
        stamp=(v['at_us'],v['total'],dict(zip(('47','27','o','n'),(v['gle'],v['timer'],v['other'],v['n']))))
        if seen.setdefault((post,v['token']),stamp)!=stamp:
            raise ValueError('inconsistent Host entry for one post')
        if current:
            a=(w['reserve_us'],g['reserve_irq_us'],{k:p['r'+k] for k in ('47','27','o','n')})
            b=stamp
            item['scope']='reservation_to_entry'
            if active:
                _irq_window(a,b,[])  # validate the clocks, but the wait followed this entry
                item['reason']='publication_after_entry'
                continue
        else:
            if (g['prior_parent'],g['prior_gen'])!=(w['parent'],w['generation']):
                item['reason']='previous_owner_differs'
                continue
            a=stamp
            b=(h['previous_exit_us'],g['exit_irq_us'],{k:p['x'+k] for k in ('47','27','o','n')})
            item['scope']='previous_entry_to_exit'
        if not a[0]<=c['enqueue_before_us']<=c['enqueue_after_us']<=b[0]<=c['dequeued_us']:
            raise ValueError('Host entry IRQ span does not contain publication')
        window=_irq_window(a,b,[(c['enqueue_after_us'],b[0])])
        needed=row['decision_us']-row['target_us']+1
        if needed<=0:raise ValueError('expected a late push')
        item.update(window=window,advance_needed_us=needed,
            tracked_irq_too_short=window['tracked_irq_us'][1]<needed)
    covered=sum(r['window'] is not None for r in rows)
    return dict(version=1,rows=rows,captured=len(rows),omitted=wait['omitted'],covered=covered,
        exercised=bool(covered),causation_proven=False,full_acceptance=False)


def periodic_body_rx_wake_observation(data,build,parent,stream,native_epoch,role,*,irq_windows=False):
    """Opt-in FIFO notification receipts. Shared event writes do not identify a wake cause."""
    result=dict(version=1,observation_pass=False,rows=[],causation_proven=False,rf_proven=False,
        physical_bound_verified=False,full_acceptance=False,
        scope='bounded admission slots, local notification routes and all-source interval counters only')
    fields=('version slot parent generation epoch ordinal group notify_token notify_post dirty state route '
            'take_token take_post reserve_us coalesced prepare_kicks cancelled valid irq')
    routes={1:'disabled',2:'active_deferred',3:'queued_deferred',4:'event_written',5:'event_write_error'}
    try:
        if any(type(build.get(k)) is not int or build[k]!=v for k,v in (
                ('pcm_rx_wake_drain_version',4),('pcm_source_prepare_version',1),('pcm_relay_source_version',1))):
            raise ValueError('explicit queued RX drain and source preparation required')
        wait=periodic_body_rx_wait_observation(data,build,parent,stream,native_epoch,role)
        if not wait['observation_pass'] or (not wait.get('exercised') and 'pcm_rx_entry_irq_version' not in build):
            raise ValueError(wait.get('error','matching retained RX wait samples required'))
        for k in ('admission_late','captured','omitted'):result[k]=wait[k]
        keys=fields.split()
        pattern=rb'^\[AUDIOPCM\] R1_RX_WAKE '+b' '.join(k.encode()+rb'=([0-9]+)' for k in keys)+rb'\r?$'
        raw=[dict(zip(keys,map(int,values))) for values in re.findall(pattern,data,re.M)]
        if len(raw)!=wait['captured'] or len(raw)!=data.count(b'[AUDIOPCM] R1_RX_WAKE'):
            raise ValueError('one RX wake receipt per retained late push required')
        posts={};tokens={};joined=[]
        for w,row in zip(raw,wait['rows']):
            c,h=row['record'],row['host_post_context']
            if (any(not 0<=v<2**(64 if k in ('group','reserve_us') else 32)
                    for k,v in w.items()) or w['version']!=1 or w['irq'] or w['valid']!=1 or
                    any(w[k]!=c[k] for k in ('slot','parent','generation','epoch','ordinal')) or
                    w['group']!=row['group'] or w['take_post']!=h['post']):
                raise ValueError('invalid, duplicate or foreign RX wake receipt')
            state,route=w['state'],w['route']
            pending,producing,active,prepare=(bool(state&bit) for bit in (1,2,4,8))
            if (state>63 or w['dirty']>127 or route not in routes or
                    ((active or producing) and not pending) or (active and producing) or
                    (route==2 and (not active or prepare)) or
                    (route==3 and (not pending or active or producing or prepare)) or
                    (route in (4,5) and active and not prepare)):
                raise ValueError('RX notification route contradicts work state')
            token,post,reserve=w['take_token'],w['take_post'],w['reserve_us']
            same=token==w['notify_token']
            if (not 0<post<=token or not w['notify_post']<=w['notify_token']<=token or
                    w['prepare_kicks']>w['coalesced'] or w['cancelled']>post-w['notify_post'] or
                    (pending and not producing and not w['notify_post']) or
                    not 0<reserve<=h['enqueue_begin_us']<=h['host_enter_us']<=c['dequeued_us'] or
                    (same and (not pending or reserve>c['enqueue_before_us'] or w['cancelled'] or
                        producing!=(w['notify_post']<post))) or
                    (not same and (w['notify_post']>=post or reserve<c['enqueue_after_us'])) or
                    posts.setdefault(post,(token,reserve))!=(token,reserve) or tokens.setdefault(token,post)!=post):
                raise ValueError('RX reservation identity, interval or counters conflict')
            if (pending and not producing and w['notify_post'] in posts and
                    posts[w['notify_post']][0]!=w['notify_token']):
                raise ValueError('pending notification reused another post token')
            if same and ((active and h['host_enter_us']>c['enqueue_before_us']) or
                    (not active and h['host_enter_us']<c['enqueue_after_us']) or
                    (producing and h['enqueue_begin_us']<c['enqueue_after_us']) or
                    (not producing and h['enqueue_begin_us']>c['enqueue_before_us'])):
                raise ValueError('notification crossed the owning reservation boundary')
            # The owning reservation can predate this RX even when the post
            # counter still names the previous job. Keep signed time differences.
            joined.append(dict(receipt=w,route=routes[route],bucket=row['bucket'],same_reservation=same,
                publication_end_to_reserve_us=reserve-c['enqueue_after_us'],
                reserve_to_post_enqueue_us=h['enqueue_begin_us']-reserve,
                post_enqueue_to_host_enter_us=h['post_enqueue_to_host_enter_us'],
                host_enter_to_take_us=h['host_enter_to_take_us']))
        _rx_reserve_gaps(data,build,wait,joined)
        if build.get('pcm_rx_entry_irq_version'):
            result['entry_irq']=_rx_entry_irqs(data,wait,joined)
        elif b'[AUDIOPCM] R1_ENTRY_IRQ' in data:
            raise ValueError('undeclared Host entry IRQ')
        if irq_windows:
            from wake_budget_evidence import r1_failure_observation
            if build.get('pcm_rx_reserve_irq_version')!=2:
                raise ValueError('IRQ windows require version 2 reserve parts')
            failure=r1_failure_observation(data,parent,stream,owner_revision=2,expected_cycles=2)
            if not failure['observation_pass']:
                raise ValueError('invalid retained timer receipts')
            result['irq_windows']=_irq_windows(wait,joined,{v['slot']:v for v in failure['records']['timers']})
        result.update(observation_pass=True,rows=joined)
    except (KeyError,ValueError,TypeError) as error:
        result.update(error=str(error))
    return result


def periodic_body_observation(data,build,parent,generation,epoch,role):
    """Single already-selected log, explicit manifest. Never selects a boot.

    A valid observation is not reset provenance, installed-image attestation,
    every-frame content, calibrated r1/E2E, unique RF framing or M0-M5 acceptance.
    """
    from pcm_profile import periodic_body_profile
    from body_transport_evidence import _pattern
    from pcm_observation_evidence import consumption_observation
    import zlib
    profile=periodic_body_profile(build)
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,generation,epoch)) or type(role) is not int or role not in (0,1):
        raise ValueError('explicit positive owners and native role0/1 required')
    ready=_row(data,'SERVICE_CHANNEL_READY','generation epoch role','CTRL')
    wires=re.findall(rb'^\[AUDIOCTRL\] SERVICE_CHANNEL_READY [^\r\n]*\bwire=([0-9a-f]{112})(?: |\r?$)',data,re.M)
    if not ready or len(wires)!=1 or (ready['generation'],ready['epoch'],ready['role'])!=(parent,epoch,role):
        raise ValueError('one owned normal READY and exact accepted56B wire required')
    kwargs={'body_budget':profile['timing_budget']} if profile['timing_budget']['version']==2 else {}
    kwargs['rx_identity_diagnostic_version']=profile['rx_identity_diag_version']
    if profile.get('rx_controller_clock_version'):kwargs['rx_controller']=profile['rx_controller_clock_version']
    if profile.get('source_slack_version'):kwargs['source_slack']=profile['source_slack_version']
    if profile.get('body_psk4m_version'):kwargs['body_psk4m_version']=profile['body_psk4m_version']
    result=service_timing_observation(data,parent,generation,epoch,role,bytes.fromhex(wires[0].decode()),True,profile['controller_clock_provider_version'],body_periodic=True,**kwargs)
    from rx_wake_drain_evidence import observation as rx_wake_drain_observation
    from rx_wake_drain_evidence import relay_submit_observation
    submit_wake=relay_submit_observation(data,profile.get('relay_submit_defer_version',0))
    if submit_wake['selected']:
        result['relay_submit_wake']=submit_wake
        result['checks']['relay_submit_wake_ledger']=submit_wake['observation_pass']
    elif not submit_wake['observation_pass']:result['checks']['undeclared_relay_submit_wake']=False
    rx_drain=rx_wake_drain_observation(data,parent,profile.get('rx_wake_drain_version',0))
    if rx_drain['selected']:
        result['rx_wake_drain']=rx_drain;result['checks']['rx_wake_drain_ledger']=rx_drain['observation_pass']
    elif not rx_drain['observation_pass']:result['checks']['undeclared_rx_wake_drain']=False
    from relay_source_evidence import idle_observation
    idle=idle_observation(data,parent,profile.get('idle_timeout_version',0))
    if idle['selected']:
        result['idle_timeout']=idle;result['checks']['idle_timeout_ledger']=idle['observation_pass']
    elif not idle['observation_pass']:result['checks']['undeclared_idle_timeout']=False
    from event_fence_evidence import anomaly,cancel_trace
    event_diag=anomaly(data,parent,epoch,role,profile.get('native_event_anomaly_version',0))
    if event_diag['selected']:
        result['native_event_anomaly']=event_diag;result['checks']['native_event_anomaly_integrity']=event_diag['observation_pass']
    elif not event_diag['observation_pass']:result['checks']['undeclared_native_event_anomaly']=False
    from event_fence_evidence import event_source
    if profile.get('native_event_source_version',0) or b'NATIVE_EVENT_SOURCE ' in data:
        event_source_diag=event_source(data,parent,epoch,role,profile.get('native_event_source_version',0))
        result['native_event_source']=event_source_diag
        result['checks']['native_event_source_integrity']=event_source_diag['observation_pass']
    if profile.get('native_period_cost_version',0) or b'IOB_UPDATE_COST ' in data:
        from event_fence_evidence import period_cost
        cost=period_cost(data,parent,epoch,role,profile.get('native_period_cost_version',0))
        result['native_period_cost']=cost;result['checks']['native_period_cost_integrity']=cost['observation_pass']
    if profile.get('native_period_irq_clock_version',0) or b'IOB_UPDATE_IRQ_CLOCK ' in data:
        from event_fence_evidence import period_irq_clock
        irq_cost=period_irq_clock(data,result.get('native_period_cost',{}),profile.get('native_period_irq_clock_version',0))
        result['native_period_irq_clock']=irq_cost
        result['checks']['native_period_irq_clock_integrity']=irq_cost['observation_pass']
    cancel_diag=cancel_trace(data,parent,epoch,role,profile.get('native_cancel_trace_version',0))
    if cancel_diag['selected']:
        result['native_cancel_trace']=cancel_diag;result['checks']['native_cancel_trace_integrity']=cancel_diag['observation_pass']
    elif not cancel_diag['observation_pass']:result['checks']['undeclared_native_cancel_trace']=False
    from event_fence_evidence import cancel_source_trace
    source_diag=cancel_source_trace(data,parent,epoch,role,profile.get('native_cancel_source_version',0),cancel_diag)
    if source_diag['selected']:
        result['native_cancel_source']=source_diag;result['checks']['native_cancel_source_integrity']=source_diag['observation_pass']
    elif not source_diag['observation_pass']:result['checks']['undeclared_native_cancel_source']=False
    from relay_source_evidence import due_observation
    from relay_source_evidence import ready_priority_observation
    relay_ready=ready_priority_observation(data,profile.get('relay_ready_priority_version',0))
    if relay_ready['selected']:
        result['relay_ready_priority']=relay_ready;result['checks']['relay_ready_priority_applied']=relay_ready['observation_pass']
    elif not relay_ready['observation_pass']:result['checks']['undeclared_relay_ready_priority']=False
    source_due=due_observation(data,parent,profile.get('source_due_diag_version',0))
    if source_due['selected']:
        result['source_due']=source_due;result['checks']['source_due_diagnostic']=source_due['observation_pass']
    elif not source_due['observation_pass']:result['checks']['undeclared_source_due_diagnostic']=False
    from source_handoff_evidence import internal_observation
    internal=internal_observation(data,parent,profile.get('internal_handoff_version',0))
    if internal['selected']:
        result['internal_handoff']=internal;result['checks']['internal_control_handoff']=internal['observation_pass']
    elif not internal['observation_pass']:result['checks']['undeclared_internal_handoff']=False
    from prepared_tx_evidence import observation as prepared_observation
    prepared=prepared_observation(data,parent,profile.get('prepared_tx_first_version',0))
    if prepared['selected']:
        result['prepared_tx_order']=prepared
        result['checks']['selected_prepared_tx_order']=prepared['observation_pass']
    elif not prepared['observation_pass']:result['checks']['undeclared_prepared_tx_order']=False
    if profile.get('rx_clock_trace_version'):
        from rx_clock_evidence import observation as rx_clock_observation
        result['rx_clock_trace']=rx_clock_observation(data,parent,version=profile['rx_clock_trace_version'],pair_version=profile.get('rx_pair_diag_version',0),last_good_version=profile.get('rx_last_good_version',0))
        result['checks']['selected_RX_clock_trace']=result['rx_clock_trace']['observation_pass']
    if profile['ready_project_version'] or b'] PERIODIC_READY_PROJECTION ' in data:
        result['ready_projection']=ready_projection_observation(data,parent,profile['ready_project_version'])
        result['checks']['selected_ready_projection']=result['ready_projection']['observation_pass']
    from wake_budget_evidence import source_flush_observation
    flush=source_flush_observation(data,parent,generation,profile['source_flush_version'],pre_tx_ingress=profile['pre_tx_ingress_version'],relay_version=profile['relay_source_version'],
        retained_cycles=2 if profile['relay_source_version'] and profile['host_history_version'] else None,
        partial_revision=profile['source_partial_version'],accounting_version=build.get('pcm_source_accounting_version',0))
    result['source_flush']=flush;result['checks']['selected_source_flush_evidence']=flush['observation_pass']
    from parameter_evidence import pre_tx_ingress_observation,source_priority_observation,body_control_service_observation
    pre=pre_tx_ingress_observation(data,parent,generation,epoch,profile['pre_tx_ingress_version'])
    result['pre_tx_ingress']=pre;result['checks']['selected_pre_TX_ingress']=pre['observation_pass']
    after_llcp=profile.get('rx_after_llcp_version',0)
    if after_llcp or b'[AUDIOPCM] RX_AFTER_LLCP ' in data:
        from rx_wake_drain_evidence import after_llcp_observation
        ingress=after_llcp_observation(data,parent,generation,epoch,after_llcp)
        result['rx_after_llcp']=ingress
        result['checks']['selected_post_LLCP_ingress']=ingress['observation_pass']
    source_after_llcp=profile.get('source_after_llcp_version',0)
    if source_after_llcp or b'[AUDIOCTRL] SOURCE_AFTER_LLCP ' in data:
        from rx_wake_drain_evidence import source_after_llcp_observation
        source=source_after_llcp_observation(data,parent,source_after_llcp)
        result['source_after_llcp']=source
        result['checks']['selected_post_LLCP_source']=source['observation_pass']
    channel_tail=profile.get('channel_tail_rx_version',0)
    if channel_tail or b'[AUDIOCTRL] CHANNEL_TAIL_RX ' in data:
        from rx_wake_drain_evidence import channel_tail_observation
        tail=channel_tail_observation(data,parent,channel_tail)
        result['channel_tail_rx']=tail
        result['checks']['selected_channel_tail_rx']=tail['observation_pass']
    priority=source_priority_observation(data,parent,generation,profile['source_priority_version'])
    result['source_priority']=priority;result['checks']['selected_source_priority']=priority['observation_pass']
    from parameter_evidence import post_flush_rearm_observation
    rearm=post_flush_rearm_observation(data,parent,generation,profile['post_flush_rearm_version'],
        held_revision=profile.get('post_flush_held_rx_version',0))
    result['post_flush_rearm']=rearm;result['checks']['selected_post_flush_rearm']=rearm['observation_pass']
    from wake_budget_evidence import host_history_observation
    history=host_history_observation(data,parent,generation,profile['host_history_version'],
        **(dict(owner_revision=2,expected_cycles=2) if profile['host_history_version'] else {}))
    result['host_history']=history;result['checks']['selected_BODY_host_history']=history['observation_pass']
    control=body_control_service_observation(data,parent,generation,epoch,profile['body_control_service_version'])
    result['body_control_service']=control;result['checks']['selected_BODY_control_service']=control['observation_pass']
    # The native record is a bounded rejection witness, not TX success. Keep
    # historical unselected BODY results intact; selected or unexpected tags
    # must never disappear behind the ordinary timing observer.
    if profile['native_frontier_version'] or b'] SERVICE_REJECT_NATIVE ' in data:
        frontier=tx_frontier_observation(data,parent,generation,native=True)
        result['native_tx_frontier']=frontier
        result['checks']['selected_native_TX_frontier']=bool(profile['native_frontier_version'] and frontier['observation_pass'])
    if profile['reject_cost_version'] or any(tag in data for tag in
            (b'] SERVICE_REJECT_IRQ ',b'] SERVICE_REJECT_IRQ_MAX ',b'] SERVICE_REJECT_TASK ')):
        rejected=tx_rejected_cost_observation(data,parent,generation,profile['reject_cost_version'],
            result.get('native_tx_frontier',{}))
        result['rejected_tx_cost']=rejected
        result['checks']['selected_rejected_TX_cost']=rejected['observation_pass']
    if profile['accept_frontier_version'] or any(tag in data for tag in (b'] SERVICE_ACCEPT_FRONTIER',b'] SERVICE_ACCEPT_IRQ',b'] SERVICE_ACCEPT_TASK ')):
        accepted=tx_accept_prefix_observation(data,parent,generation,profile['accept_frontier_version'],
            clock_provider=profile['controller_clock_provider_version'],tx_copy=profile.get('tx_controller_first_version',0),
            tx_fallback=build.get('pcm_tx_clock_fallback_version',0))
        result['accepted_tx_prefix']=accepted
        result['checks']['selected_TX_accept_prefix']=accepted['observation_pass']
        if profile['irq_cost_version'] or any(tag in data for tag in (b'] SERVICE_ACCEPT_IRQ',b'] SERVICE_ACCEPT_TASK ')):
            irq_cost=tx_irq_cost_observation(data,parent,generation,profile['irq_cost_version'],accepted)
            result['irq_cost']=irq_cost
            result['checks']['selected_TX_IRQ_cost']=irq_cost['observation_pass']
    from fault_origin_evidence import observation as core_fault_observation
    if profile.get('core_fault_diag_version') or b'] CORE_FAULT ' in data:
        fault_origin=core_fault_observation(data,parent,profile.get('core_fault_diag_version',0))
        result['core_fault_origin']=fault_origin;result['checks']['selected_core_fault_origin']=fault_origin['observation_pass']
    from channel_fault_evidence import observation as channel_fault_observation
    if profile.get('channel_fault_diag_version') or b'] CHANNEL_FIRST_FAILURE ' in data:
        channel_origin=channel_fault_observation(data,parent,profile.get('channel_fault_diag_version',0))
        result['channel_fault_origin']=channel_origin;result['checks']['selected_channel_fault_origin']=channel_origin['observation_pass']
    from source_clock_evidence import arm_observation
    if profile.get('defer_source_arm_version') or b'] SOURCE_ARM_DEFER ' in data:
        deferred_arm=arm_observation(data,parent,generation,profile.get('defer_source_arm_version',0))
        result['deferred_source_arm']=deferred_arm;result['checks']['selected_deferred_source_arm']=deferred_arm['observation_pass']
    from source_clock_evidence import observation as source_clock_observation,placement_observation
    if profile.get('source_trace_defer_version',0) or b'[AUDIOPCM] SOURCE_CLOCK_PLACEMENT ' in data:
        placement=placement_observation(data,parent,generation,profile.get('source_trace_defer_version',0))
        result['source_clock_placement']=placement
        result['checks']['selected_source_clock_placement']=placement['observation_pass']
    if profile.get('source_clock_diag_version') or b'] SOURCE_CLOCK_SCOPE ' in data:
        clock_trace=source_clock_observation(data,parent,generation,profile.get('source_clock_diag_version',0))
        result['source_clock_continuity']=clock_trace;result['checks']['selected_source_clock_continuity']=clock_trace['observation_pass']
    from publish_atomic_evidence import observation as publication_observation
    if profile.get('publish_atomic_version') or b'] PUBLISH_ATOMIC_SCOPE ' in data:
        publication=publication_observation(data,parent,profile.get('publish_atomic_version',0))
        result['publication_atomic']=publication;result['checks']['selected_publication_atomic']=publication['observation_pass']
    from tx_clock_evidence import observation as tx_clock_observation
    if profile.get('tx_controller_first_version') or b'] TX_CLOCK_SCOPE ' in data:
        route=tx_clock_observation(data,parent,profile.get('tx_controller_first_version',0))
        result['tx_clock_route']=route;result['checks']['selected_TX_clock_route']=route['observation_pass']
    from tx_acceptance_evidence import preparation_observation
    prepare=preparation_observation(data,parent,generation,profile['tx_prepare_version'])
    result['tx_prepare']=prepare
    result['checks']['selected_TX_preparation']=prepare['observation_pass']
    from controller_clock_evidence import observation as controller_clock_observation
    if profile['controller_clock_provider_version'] or b'] CONTROLLER_CLOCK_SCOPE ' in data:
        controller=controller_clock_observation(data,2)
        result['controller_clock']=controller
        result['checks']['selected_BODY_controller_clock']=bool(profile['controller_clock_provider_version'] and controller['observation_pass'])
    from host_continuation_evidence import observation as continuation_observation
    continuation=continuation_observation(data,parent,profile['host_continuation_version'])
    result['host_continuation']=continuation
    result['checks']['selected_host_continuation']=continuation['observation_pass']
    p=result['body_policy']['policy_record']
    result['checks']['manifest_MIC_matches_policy']=bool(p and p['mic']==profile['mic_bytes'])
    from parameter_evidence import rx_entry_observation
    entry_options={'body_timing_revision':2} if profile['timing_budget']['version']==2 else {}
    entry=rx_entry_observation(data,parent,profile['rx_entry_version'],**entry_options)
    result['rx_entry']=entry
    chain=periodic_body_rx_chain_observation(data,build,parent,generation,epoch,role)
    result['rx_chain']=chain;result['checks']['selected_RX_chain_metadata']=chain['observation_pass']
    auth_version=profile.get('source_after_auth_version',0)
    if not auth_version and b'CYCLE_AUTH_' in data:
        result['checks']['undeclared_post_auth_claim']=False
    if profile['body_restart_version']:
        from pcm_restart_evidence import cycle_time_observation
        retained_time=cycle_time_observation(data,2,receive_budget=True,semantics_version=2)
        completed=retained_time['records']['CYCLE_TIME']
        if auth_version:
            from rx_wake_drain_evidence import auth_cycles
            claims=auth_cycles(data,parent,completed,auth_version)
            result['source_after_auth']=claims
            result['checks']['selected_post_auth_claims']=claims['observation_pass']
        # Separate owner2 diagnostic. Preserve the legacy single-stream
        # predicate and every quality/STOP gate; do not reinterpret old FAIL.
        result['retained_rx_chain']=periodic_body_rx_chain_observation(data,build,parent,
            completed[-1]['generation'] if completed else generation,epoch,role,owner_revision=2)
        if 'pcm_rx_entry_irq_version' in build:
            # A zero-length retained admission prefix has no IRQ evidence.
            # Keep the old delivery, recovery and timing criteria unchanged.
            receipts=periodic_body_rx_wake_observation(data,build,parent,
                completed[-1]['generation'] if completed else generation,epoch,role)
            result['retained_entry_irq']=receipts.get('entry_irq',dict(error=receipts.get('error')))
            result['checks']['retained_entry_irq_records']=receipts['observation_pass']
        elif b'[AUDIOPCM] R1_ENTRY_IRQ' in data:
            result['checks']['undeclared_entry_irq']=False
    result['checks']['bounded_RX_entry_policy']=entry['observation_pass']
    if profile['child_failure_version']:
        from secure_pcm_evidence import child_failure_observation
        failure=child_failure_observation(data);record=failure['record']
        result['child_crypto_failure']=failure
        result['checks']['selected_child_failure_evidence']=bool(failure['observation_pass'] and record and
            record['generation']==parent and record['epoch']==epoch)
    else:
        result['checks']['selected_child_failure_evidence']=b'] CHILD_CRYPTO_FAILURE ' not in data
    if profile['identity_cache_version']:
        from secure_pcm_evidence import identity_cache_observation
        cache=identity_cache_observation(data);record=cache['records']['cache']
        result['crypto_identity_cache']=cache
        result['checks']['selected_crypto_identity_cache']=bool(cache['observation_pass'] and record and
            record['generation']==parent and record['epoch']==epoch)
    else:
        result['checks']['selected_crypto_identity_cache']=b'] CRYPTO_IDENTITY_CACHE ' not in data
    if profile['journal_version']:
        from control_journal_evidence import control_journal_observation
        journal=control_journal_observation(data,[],[],version=2,baseline=True,expected_parent=parent)
        result['control_journal']=journal;result['checks']['cold_control_occurrences']=journal['observation_pass']
        events=[r['event'] for r in journal.get('records',[]) if r['kind']==0]
        result['checks']['cold_control_single_lifecycle']=[(e['op'],e['state'],e['generation']) for e in events]==[
            (0,1,generation),(1,2,generation),(2,3,generation),(3,4,generation),(4,3,generation+1),(5,0,generation+2)]
        wire_records=[r for r in journal.get('records',[]) if r['kind']>=2]
        result['checks']['cold_control_stream_wire']=bool({r['opcode'] for r in wire_records}=={3,4} and
            all(r['generation']==generation for r in wire_records))
    receipt=sdu_receipt_observation(data,parent,generation)
    scope=receipt['record'];timing=result['scope_record']
    accepted={v['record']['ticket']:v['record'] for v in receipt['samples'] if v['record']['kind']==0}
    copies=acceptance_observation(data,parent,generation,323,body_periodic=True)['records']
    origins=native_tx_origin_observation(data,parent)['records']['TX_ORIGIN']
    generated={v['ticket']:v['generated_us'] for v in origins if v}
    captures={v['ticket']:v for v in result['records'].get('SERVICE_T_CAPTURE',[]) if v['kind']==0}
    # The complete-SDU claim precedes the task clock and native copy. Do not
    # equate either later acceptance with the original collection boundary.
    claim_join=bool(receipt['observation_pass'] and scope and timing and
        all(scope[k]==timing[k] for k in ('attempts','accepted','rejected')) and
        len(accepted)==len(copies)==len(origins)==len(captures)==4 and
        set(accepted)==set(captures)==set(generated)=={v['ticket'] for v in copies if v})
    if claim_join:
        for copy in copies:
            claim=accepted[copy['ticket']];capture=captures[copy['ticket']]
            claim_join &= (generated[copy['ticket']]<=claim['before_us']<=claim['after_us']<=capture['before_us']<=capture['after_us'] and
                claim['observed_us']==capture['observed_us']<=copy['copy_begin_us'])
    result['checks']['complete_SDU_receipt_join']=bool(claim_join)
    result['receipt']=receipt
    raw=re.findall(rb'^\[AUDIOPCM\] SAMPLE ([^\r\n]+)\r?$',data,re.M)
    callbacks=[_row(b'[AUDIOPCM] SAMPLE '+v+b'\n','SAMPLE','seq frame bytes quality capture_us generation irq','PCM') for v in raw]
    checks=[]
    for line,row in zip(raw,callbacks):
        crc=re.findall(rb'(?:^| )crc=([0-9a-f]{8})(?: |$)',line)
        checks.append(bool(row and len(crc)==1 and row['generation']==generation and row['quality']==row['irq']==0 and
            row['bytes']==320 and 0<=row['seq']<65536 and 0<=row['frame']<2048 and
            crc[0].decode()==f'{zlib.crc32(_pattern(3-build["control_node"],row["frame"])):08x}'))
    result['checks']['sampled_formal_business_content']=bool(len(checks)==4 and all(checks))
    source=_row(data,'SOURCE_RUN','version parent generation generated first_index last_index first_us last_us stop_observed_us stop_kind clock_errors irq','PCM')
    result['checks']['actual_source_run']=bool(source and source['version']==1 and source['parent']==parent and
        source['generation']==generation and 0<source['generated']<2**32 and
        0<=source['first_index']<=source['last_index']<2**32 and
        0<source['first_us']<=source['last_us']<=source['stop_observed_us']<2**64 and
        0<source['stop_kind']<2**8 and 0<=source['clock_errors']<2**32 and source['irq']==0 and
        source.get('scope')=='last-source-stream-actual-completion')
    result['source_run']=source
    result['source_actual_completion_span_us']=source['last_us']-source['first_us'] if result['checks']['actual_source_run'] else None
    if source and source['clock_errors']:result['quality_without_rejection']=False
    consumption=consumption_observation(data)
    result['checks']['digital_consumption_accounting']=consumption['pass']
    result['checks']['no_fault_in_selected_log']=not any(marker in data for marker in
        (b'[AUDIOCTRL] FAIL ',b'APP|exception:',b'SP error!',b'[AUDIOPCM] TRACE_FAULT '))
    result.update(consumption=consumption,wire=wires[0].decode(),profile=profile,node=build['control_node'],
        observation_pass=all(result['checks'].values()),reset_provenance_proven=False,installed_image_proven=False,
        standard_RF_proven=False,header_owner_proven=False,per_frame_consumption_correlated=False,all_received_content_proven=False,tx_air_result_proven=False,
        resource_retirement_observed=result['checks']['counter_retirement'],
        sampled_formal_callback_observed=result['checks']['sampled_formal_business_content'] and result['checks']['formal_callback_after_host_dispatch'],
        consumption_quality=dict(no_zero_fill=consumption['no_zero_fill'],no_skipped_consumption=consumption['no_skipped_consumption']),
        full_acceptance=False)
    return result


def periodic_body_capture(folder):
    """Read-only paired reset/build/native/r1/formal evidence, never acceptance.

    A first-capture mismatch remains missing evidence; do not select a later
    packet, repair UART or subtract unrelated board clock domains.
    """
    from pcm_profile import periodic_body_capture_profile,_same_policy
    from secure_pcm_evidence import campaign_boot_epoch,child_install_observation
    from pcm_session_evidence import native_layout_observation,native_tx_envelope_observation,native_rx_envelope_observation
    from body_transport_evidence import decode_body,formal_observation
    from channel_map_evidence import board as map_board,pair as map_pair
    from service_channel_evidence import native_channel_rows
    from control_journal_evidence import required_link_edges
    from verify_evidence import verify
    folder=Path(folder);campaign=folder/'campaign.json';manifest=json.loads(campaign.read_bytes())
    if type(manifest.get('periodic_body_capture_version')) is not int or manifest['periodic_body_capture_version']!=1:
        raise ValueError('explicit periodic BODY capture1 required')
    if any(type(manifest.get(k,0)) is not int or manifest.get(k,0)!=0 for k in ('body_transport_capture_version','tx_pressure_capture_version')) or 'fault_injection' in manifest:
        raise ValueError('periodic capture cannot inherit FIFO/pressure/fault-reset scope')
    coupler=manifest.get('coupler_rf_version',0)
    if type(coupler) is not int or coupler not in (0,1):raise ValueError('typed explicit coupler scope0/1 required')
    expected=manifest['expected_boards']
    if coupler:periodic_body_capture_profile(expected,coupler_rf=True)
    else:periodic_body_capture_profile(expected)
    if type(manifest.get('reset_boundary_version')) is not int or manifest['reset_boundary_version']!=1:
        raise ValueError('actual held-reset boundary version1 required')
    boards={}
    for serial,b in expected.items():
        result=dict(node=b['node'],observation_pass=False,full_acceptance=False)
        try:
            path=Path(b['build']);metadata=path/'manifest.json';raw=metadata.read_bytes();build=json.loads(raw)
            audit=json.loads((path/'body-periodic-control-journal-link-audit.json').read_bytes())
            link={a+'->'+c for a,c in required_link_edges(body_periodic=True)}
            copied={k:v for k,v in b.items() if k in build}
            if (hashlib.sha256(raw).hexdigest()!=b.get('build_manifest_sha256') or
                not verify(metadata,'build')['pass'] or type(build.get('control_node')) is not int or build['control_node']!=b['node'] or
                b['image_sha256']!=build['files']['ws63-audio-sign.bin']['sha256'] or
                not _same_policy(copied,{k:build[k] for k in copied}) or
                type(audit.get('checks')) is not dict or set(audit['checks'])!=link or
                any(v is not True for v in audit['checks'].values())):
                raise ValueError('frozen build/metadata/image/static journal witness mismatch')
            if (build.get('pcm_rx_reserve_irq_version')==2 or
                    'pcm_rx_entry_irq_version' in build or 'pcm_rx_entry_irq_version' in b):
                from pcm_profile import rx_reserve_irq_policy
                if rx_reserve_irq_policy(b)!=rx_reserve_irq_policy(build,(path/'ws63-audio-sign.bin').read_bytes()):
                    raise ValueError('Host entry IRQ campaign and signed image mismatch')
            if build.get('service_channel_selected_parent_version')==2:
                proof=json.loads((path/'body-selected-parent-link-audit.json').read_bytes())
                edges={a+'->'+c for a,c in (('evt_task_gle_iob_start_cbk','ws63_native_llcp_map_witness'),
                    ('map_report','selected_parent_report'),('selected_parent_report','ws63_native_iob_selected_parent_read'))}
                if proof.get('version')!=2 or set(proof.get('checks',{}))!=edges or any(v is not True for v in proof['checks'].values()):
                    raise ValueError('actual BODY selected-parent capture/report link witness missing')
            if build.get('pcm_crypto_identity_encode_version',0)==1:
                proof=json.loads((path/'crypto-identity-encoding-link-audit.json').read_bytes())
                keys={'identity_uses_checked_once','identity_has_no_second_encode','checked_encodes_once',
                    'checked_validates_encoded_words','legacy_validator_preserved','live_parent_rechecked','live_identity_still_checked'}
                if type(proof.get('version')) is not int or proof['version']!=1 or set(proof.get('checks',{}))!=keys or any(v is not True for v in proof['checks'].values()):
                    raise ValueError('actual single-encode identity link witness missing')
            if build.get('pcm_tx_irq_cost_version',0)==1:
                proof=json.loads((path/'tx-irq-cost-link-audit.json').read_bytes())
                from kernel_context_evidence import irq_cost_compiled_valid
                if not irq_cost_compiled_valid(proof,build.get('pcm_tx_reject_cost_version',0)):
                    raise ValueError('actual IRQ provider/dispatch hook proof missing')
            if build.get('pcm_tx_prepare_version',0):
                from tx_acceptance_evidence import preparation_compiled_valid
                proof=json.loads((path/'tx-prepare-link-audit.json').read_bytes())
                if not preparation_compiled_valid(proof,build['pcm_tx_prepare_version']):
                    raise ValueError('actual selected input preparation/owner proof missing')
            # This helper's historical role argument selects application boot
            # node. The actual G/T role below comes ONLY from the READY row.
            data,selection=campaign_boot_epoch(folder/(serial+'.uart.bin'),campaign,b['node']-1)
            result.update(selection=selection,build_manifest_sha256=hashlib.sha256(raw).hexdigest())
            _,starts,_,_=native_channel_rows(data)
            if len(starts)!=1 or data.count(b'SERVICE_CHANNEL_READY ')!=1:
                raise ValueError('one fresh normal parent/child READY identity required')
            r=starts[0];ready=dict(role=int(r[1]),handle=int(r[2]),wire=r[4].decode(),map=r[5].decode())
            result.update(ready_wire=ready['wire'],ready_plan_map=ready['map'])
            role=ready['role']
            from application_radio_role import observation as radio_role_observation
            application_role=radio_role_observation(data,build,b['node'],role)
            from pcm_profile import body_restart_policy
            restart=body_restart_policy(build)
            # Preserve the legacy single-stream verdict separately. Global
            # first-four timing samples cannot prove both media generations.
            timing=periodic_body_observation(data,build,1,2 if restart else 1,1,role)
            if restart:
                from body_restart_evidence import observation as restart_observation
                formal=restart_observation(data,build,b['node'])
            else:formal=formal_observation(data,b['node'])
            maps=map_board(data,b)
            layout=native_layout_observation(data,b['node'])
            from pcm_profile import tx_block_start_policy
            tx=(native_tx_envelope_observation(data,b['node'],1,block_start=True) if tx_block_start_policy(b) else
                native_tx_envelope_observation(data,b['node'],1));rx=native_rx_envelope_observation(data,b['node'],1)
            child=child_install_observation(data,role);decoded={}
            if len(layout['records'])!=2 or {r['kind'] for r in layout['records']}!={0,1}:
                raise ValueError('exact immutable first TX/RX captures required')
            for r in layout['records']:
                if r['kind'] not in (0,1) or r['length']!=323 or r['raw']!=327:raise ValueError('typed first BODY capture extent mismatch')
                decoded[str(r['kind'])]=dict(decode_body(bytes.fromhex(r['bytes_hex'])[:323],b['node'] if r['kind']==0 else 3-b['node']),counter=r['counter'])
            checks=dict(recorded_fresh_reset=not selection['has_failure_or_exception'],
                frozen_input_build=True,periodic_chain=timing['observation_pass'],formal_delivery=formal['observation_pass'],
                application_radio_role=application_role['observation_pass'],
                live_map=maps['observation_complete'],first_native_capture=bool(layout['complete'] and set(decoded)=={'0','1'}),
                tx_descriptor=tx['observation_pass'],rx_descriptor=rx['observation_pass'],child_install_retirement=child['observation_pass'])
            if build.get('radio_business_review_version')==5:
                from business_review_evidence import business_review_observation
                review=business_review_observation(data,maps['header']['parent'],role,bytes.fromhex(ready['wire']),
                    version=5,buffer_version=build['radio_buffer_contract_version'],
                    frame_version=build['radio_frame_contract_version'],catalog_version=build['radio_review_catalog_version'],
                    native_version=build['radio_native_review_version'],periodic_build=build)
                result['business_review']=review
                checks['periodic_review_replayed']=review['observation_pass']
            if overdue_source_version:=build.get('pcm_source_overdue_wake_version',0):
                from pcm_session_evidence import tx_notification_checks,deadline_observation
                wake=tx_notification_checks(data,overdue_source_version=overdue_source_version)
                timer=deadline_observation(data,build.get('pcm_source_timer_version',0))
                checks['source_overdue_wake_accounting']=wake['pass'] and timer['pass']
                result['source_overdue_wake']={'notification':wake,'timer':timer}
            from tx_clock_evidence import timeout_fallback
            fallback=timeout_fallback(data,1,role,build.get('pcm_tx_clock_fallback_version',0))
            if fallback['selected'] or not fallback['observation_pass']:
                checks['tx_clock_fallback_accounting']=fallback['observation_pass']
                result['tx_clock_fallback']=fallback
            owner=tx.get('owner');receiver=rx.get('owner')
            tx_layout=next(r for r in layout['records'] if r['kind']==0)
            rx_layout=next(r for r in layout['records'] if r['kind']==1)
            # RX admission epoch is independent of native child epoch. Join the
            # two immutable RX captures, never compare it to READY epoch1.
            checks['same_native_owners']=bool(owner and receiver and
                owner['generation']==receiver['generation']==tx_layout['generation']==rx_layout['generation']==1 and
                owner['source_generation']==1 and type(receiver['epoch']) is int and 0<receiver['epoch']<2**32 and
                receiver['epoch']==rx_layout['epoch'] and owner['counter']==tx_layout['counter'] and receiver['counter']==rx_layout['counter'] and
                owner['role']==receiver['role']==role and owner['handle']==receiver['handle']==tx_layout['handle']==rx_layout['handle']==ready.get('handle') and
                owner['length']==receiver['length']==323)
            result.update(role=role,application_radio_role=application_role,checks=checks,selection=selection,timing=timing,formal=formal,maps=maps,layout=layout,
                tx_envelope=tx,rx_envelope=rx,child=child,decoded=decoded,wire=timing['wire'],
                build_manifest_sha256=hashlib.sha256(raw).hexdigest(),observation_pass=all(checks.values()))
            if restart:
                result['restart_lifecycle_observed']=all(v for k,v in checks.items() if k!='periodic_chain')
        except (ValueError,KeyError,OSError,TypeError) as error:result['error']=str(error)
        boards[serial]=result
    values=list(boards.values());maps=map_pair(*(q['maps'] for q in values)) if all('maps' in q for q in values) else dict(observation_pass=False,live_map_evidence_complete=False)
    directions=[];by_node={b['node']:b for b in boards.values()}
    for source,target in ((1,2),(2,1)):
        a,b=by_node[source],by_node[target];tx=a.get('decoded',{}).get('0');rx=b.get('decoded',{}).get('1')
        same=bool(tx and rx and tx['counter']==rx['counter'] and tx['frame']==rx['frame'] and tx['body_sha256']==rx['body_sha256'] and a.get('wire')==b.get('wire'))
        directions.append(dict(source_node=source,target_node=target,same_first_packet_witness=same,source_first=tx,target_first=rx))
    observed=bool(all(q['observation_pass'] for q in values) and maps['observation_pass'] and
        all(d['same_first_packet_witness'] for d in directions) and 'error' not in manifest)
    # Preserve the historical READY wire+nonzero plan-map predicate separately
    # from the first-event live-map observer, including on later parse failure.
    configured=None
    if all(q.get('ready_wire') and q.get('ready_plan_map') for q in values):
        a,b=values;configured=bool(a['ready_wire']==b['ready_wire'] and
            a['ready_plan_map']==b['ready_plan_map'] and int(a['ready_plan_map'],16)!=0)
    return dict(scope='paired secure periodic BODY323/PCM320 bounded native/r1/formal/control witnesses; not standard RF or full PCM qualification',
        periodic_chain_observed=observed,boards=boards,directions=directions,live_maps=maps,
        periodic_restart_lifecycle_observed=bool(all(q.get('restart_lifecycle_observed') is True for q in values) and
            maps['observation_pass'] and all(d['same_first_packet_witness'] for d in directions) and 'error' not in manifest),
        configured_channel_pair_matches=configured,
        header_owner_proven=False,standard_RF_proven=False,installed_image_proven=False,
        per_frame_consumption_correlated=False,calibrated_E2E_proven=False,full_acceptance=False,**{'pass':False})



def delivery_distribution_observation(data,parent,generation):
    """Complete local-target bins at two distinct software boundaries.

    Periodic is the retained assembler epoch only; app is endpoint lifetime and
    can span generations. Invalid/early/saturated observations are not hidden.
    Even a complete clean histogram is not physical r1 or E2E acceptance.
    """
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,generation)):
        raise ValueError('explicit parent and stream generations required')
    fields=('version parent generation epoch first_generation last_generation samples invalid early cutoff saturated '
        'min_us max_us b0 b1 b2 b3 b4 b5 b6 b7 max_generation max_sequence max_target_us max_observed_us physical_bound_verified irq')
    scopes={'PERIODIC_DEVIATION':'retained-assembler-epoch-decision-local-target',
        'APP_RX_DEVIATION':'endpoint-lifetime-content-valid-callback-observation-local-target'}
    records={tag:_row(data,tag,fields,'PCM') for tag in scopes};errors=[]
    def bin_for(value):
        return 0 if value==0 else 1 if value<250 else 2 if value<500 else 3 if value<1000 else 4 if value<2000 else 5 if value<4000 else 6 if value<8000 else 7
    for tag,r in records.items():
        if not r or r.get('scope')!=scopes[tag] or r['version']!=1 or r['parent']!=parent or r['generation']!=generation or r['irq']!=0 or r['physical_bound_verified']!=0 or any(
            not 0<=r[k]<(2**64 if k.endswith('_us') else 2**32) for k in fields.split()):
            errors.append(tag+': missing/version/type/scope/owner');continue
        n=sum(r['b'+str(i)] for i in range(8));occupied=[i for i in range(8) if r['b'+str(i)]]
        if (r['samples']!=n+r['invalid']+r['early'] or r['cutoff']>n or r['saturated'] not in (0,1) or
            r['saturated'] and r['samples']!=2**32-1 or r['max_sequence']>=65536):
            errors.append(tag+': partition/saturation/range')
        if r['samples']:
            if not r['first_generation'] or not r['last_generation']:errors.append(tag+': missing history')
        elif any(r[k] for k in ('first_generation','last_generation','min_us','max_us','max_generation','max_sequence','max_target_us','max_observed_us')):
            errors.append(tag+': nonempty identity on empty distribution')
        if n:
            if not (r['max_generation']>0 and r['min_us']<=r['max_us'] and r['max_observed_us']>=r['max_target_us'] and
                r['max_observed_us']-r['max_target_us']==r['max_us'] and
                occupied[0]==bin_for(r['min_us']) and occupied[-1]==bin_for(r['max_us'])):
                errors.append(tag+': min/max or largest-observation identity')
        elif any(r[k] for k in ('min_us','max_us','max_generation','max_sequence','max_target_us','max_observed_us')):
            errors.append(tag+': no timed observations but nonempty min/max')
        if tag=='PERIODIC_DEVIATION' and (r['epoch']==0 or r['samples'] and
            (r['first_generation']!=generation or r['last_generation']!=generation or n and r['max_generation']!=generation)):
            errors.append(tag+': assembler identity mismatch')
        if tag=='APP_RX_DEVIATION' and r['epoch']!=0:errors.append(tag+': endpoint lifetime is not an assembler epoch')
    decision=_row(data,'RX_R1_SCOPE','generation source_generation epoch dispatches irq','PCM')
    public=_row(data,'END','received irq','PCM')
    periodic=records['PERIODIC_DEVIATION'];app=records['APP_RX_DEVIATION']
    if not (decision and periodic and decision['generation']==parent and decision['source_generation']==generation and
        decision['epoch']==periodic['epoch'] and decision['irq']==0 and decision['dispatches']==periodic['samples']):
        errors.append('retained periodic decision count/epoch mismatch')
    if not (public and app and public['irq']==0 and public['received']==app['samples']):
        errors.append('content-valid formal PCM callback count mismatch')
    return dict(scope='Local execution-target deviation distributions; periodic retained epoch versus formal endpoint lifetime, not interchangeable or calibrated r1/E2E',
        records=records,errors=errors,observation_pass=not errors,
        complete_local_observations=not errors and all(not r['saturated'] and not r['invalid'] and not r['early'] for r in records.values()),
        bin_ranges_us=[[0,0],[1,249],[250,499],[500,999],[1000,1999],[2000,3999],[4000,7999],[8000,None]],
        physical_bound_verified=False,full_acceptance=False)


def tx_accept_prefix_observation(data,parent,generation,version,*,clock_provider=0,tx_copy=0,tx_fallback=0):
    """Same-ticket accepted prefixes only; wall spans, never CPU/RF/air success."""
    from wake_budget_evidence import rows
    tags=('SERVICE_ACCEPT_FRONTIER_SCOPE','SERVICE_ACCEPT_FRONTIER','SERVICE_ACCEPT_NATIVE')
    present=any(b'[AUDIOPCM] '+t.encode()+b' ' in data for t in tags)
    if type(version) is not int or version not in (0,1):raise ValueError('typed accepted-prefix revision required')
    if not version:return dict(observation_pass=not present,selected=False,full_acceptance=False)
    if type(clock_provider) is not int or clock_provider not in (0,1):raise ValueError('typed Controller provider0/1 required')
    errors=[];joined=[];scope=None
    try:
        scopes=rows(data,tags[0],'version parent generation accepted samples omitted capacity irq')
        if len(scopes)!=1:raise ValueError('one accepted-prefix scope required')
        scope=scopes[0]
        if any(scope[k]!=v for k,v in dict(version=1,parent=parent,generation=generation,capacity=4,irq=0).items()) or scope.get('scope')!='task-wall-not-CPU-or-RF':
            raise ValueError('accepted-prefix owner/scope mismatch')
        if not 0<=scope['accepted']<2**32 or scope['samples']!=min(scope['accepted'],4) or scope['omitted']!=scope['accepted']-scope['samples']:
            raise ValueError('accepted-prefix bounded counts do not close')
        headers=rows(data,tags[1],'version slot parent generation ticket selected_us finished_us read irq')
        native=rows(data,tags[2],'version slot generation source_generation ticket handle serial valid flags result enter_us locked_us eligible_us copied_us published_us unlock_us irq')
        receipts=[q for q in rows(data,'SERVICE_SDU_RECEIPT','version kind slot parent stream ticket before_us after_us observed_us assigned target opening_us cutoff_us result irq') if q['kind']==0]
        clocks=[q for q in rows(data,'SERVICE_T_CAPTURE','slot kind generation source_generation ticket current counter observed_us before_us after_us local remote fine irq') if q['kind']==0]
        copies=rows(data,'TX_ACCEPT','slot generation source_generation ticket valid copy_begin_us before_us after_us deadline_us bytes irq')
        stamps=[];references=[]
        if clock_provider:
            from controller_clock_evidence import _records,STAMP,stamp_match
            stamps=_records(data,'SERVICE_T_CONTROLLER',STAMP)
            references=[q for q in rows(data,'SERVICE_T_REFERENCE','slot kind generation owner sequence role') if q['kind']==0]
            if len(stamps)!=scope['samples'] or len(references)!=scope['samples'] or [q['slot'] for q in stamps]!=list(range(scope['samples'])) or [q['slot'] for q in references]!=list(range(scope['samples'])):
                raise ValueError('missing/duplicate Controller prefix stamps')
        routes=[];route_stamps={};fallback={}
        if tx_fallback:
            if type(tx_fallback) is not int or tx_fallback!=1 or clock_provider or tx_copy:
                raise ValueError('isolated TX timeout route required')
            from tx_clock_evidence import timeout_points,check_timeout_point
            fallback=timeout_points(data)
            references=[q for q in rows(data,'SERVICE_T_REFERENCE','slot kind generation owner sequence role observed_us irq') if q['kind']==0]
        if tx_copy:
            if type(tx_copy) is not int or tx_copy!=1 or clock_provider:raise ValueError('isolated typed TX route required')
            from tx_clock_evidence import prefixes
            routes,route_stamps=prefixes(data)
            references=[q for q in rows(data,'SERVICE_T_REFERENCE','slot kind generation owner sequence role') if q['kind']==0]
        groups=(headers,native,receipts,clocks,copies)
        if any(len(q)!=scope['samples'] or [v['slot'] for v in q]!=list(range(scope['samples'])) for q in groups):
            raise ValueError('missing/duplicate/reordered accepted prefixes')
        if len({q['ticket'] for q in headers})!=len(headers):raise ValueError('duplicate accepted ticket')
        if any(slot>=scope['samples'] for (kind,slot) in fallback if kind==0):
            raise ValueError('fallback point without an accepted prefix')
        for h,n,r,c,a in zip(*groups):
            if h['version']!=1 or n['version']!=1 or h['parent']!=parent or h['generation']!=generation or n['generation']!=parent or n['source_generation']!=generation or c['generation']!=parent or c['source_generation']!=generation or a['generation']!=parent or a['source_generation']!=generation or r['parent']!=parent or r['stream']!=generation:
                raise ValueError('mixed accepted-prefix generation')
            if not 0<h['ticket']<2**32 or any(q['ticket']!=h['ticket'] or q['irq'] for q in (n,r,c,a)) or h['irq']:
                raise ValueError('mixed accepted-prefix ticket/context')
            if h['read'] or n['result'] or n['valid']!=1 or n['flags']!=15 or not 0<n['serial']<2**32 or r['result'] or r['assigned']!=1 or a['valid']!=1:
                raise ValueError('no successfully read actual accepted native record')
            begin,end=c['before_us'],c['after_us']
            stamp=None
            if clock_provider:
                stamp=stamps[h['slot']];ref=references[h['slot']]
                if ref['generation']!=parent or not stamp_match(stamp,dict(c,local_tick=c['local']),ref,parent,generation,h['ticket'],0):
                    raise ValueError('Controller prefix actual copy/reference/owner mismatch')
                begin,end=stamp['now_us'],c['observed_us']
            if tx_copy:
                route=next((q for q in routes if q['kind']==0 and q['slot']==h['slot']),None)
                if not route or route['ticket']!=h['ticket']:raise ValueError('missing accepted TX route')
                if route['route']==1:
                    from controller_clock_evidence import stamp_match
                    stamp=route_stamps.get((0,h['slot']));ref=next((q for q in references if q['slot']==h['slot']),{})
                    if not stamp_match(stamp,dict(c,local_tick=c['local']),ref,parent,generation,h['ticket'],0):raise ValueError('actual accepted TX copy mismatch')
                    begin,end=stamp['now_us'],c['observed_us']
                elif route['route']!=2 or route['host_result']!=0:raise ValueError('accepted TX has no valid clock route')
            if point:=fallback.get((0,h['slot'])):
                ref=[q for q in references if q['slot']==h['slot']]
                if len(ref)!=1:raise ValueError('missing or repeated fallback reference')
                check_timeout_point(point,r,c,ref[0])
                begin,end=point['query_us'],c['observed_us']
            times=[r['before_us'],r['after_us'],begin,end,c['observed_us'],h['selected_us'],n['enter_us'],n['locked_us'],n['eligible_us'],n['copied_us'],n['published_us'],n['unlock_us'],h['finished_us']]
            if not all(type(t) is int and 0<t<2**64 for t in times) or times!=sorted(times) or r['observed_us']!=c['observed_us']:
                raise ValueError('invalid/nonmonotone accepted clocks')
            if (a['copy_begin_us'],a['before_us'],a['after_us'])!=(n['eligible_us'],n['copied_us'],n['published_us']):
                raise ValueError('actual native copy/publication witnesses disagree')
            joined.append(dict(ticket=h['ticket'],header=h,native=n,receipt=r,clock=c,copy=a,clock_provider=clock_provider,
                clock_window=dict(begin_us=begin,end_us=end),controller_stamp=stamp,wall_us={
                'receipt_to_clock':begin-r['after_us'],'clock_bracket':end-begin,
                'clock_return':c['observed_us']-end,'selection':h['selected_us']-c['observed_us'],
                'selected_to_native':n['enter_us']-h['selected_us'],'entry_to_lock':n['locked_us']-n['enter_us'],
                'native_guard':n['eligible_us']-n['locked_us'],'copy':n['copied_us']-n['eligible_us'],
                'publication':n['published_us']-n['copied_us'],'native_finish':n['unlock_us']-n['published_us'],
                'publisher_return':h['finished_us']-n['unlock_us']}))
            if tx_fallback:joined[-1]['timeout_copy']=point
    except (ValueError,KeyError,TypeError) as exc:errors.append(str(exc))
    return dict(selected=True,scope=scope,records=joined,errors=errors,observation_pass=not errors,
        prefix_only=True,CPU_bound=False,RF_proven=False,full_acceptance=False)


def irq_cost_integrity(c,m,t):
    """Shared observed-window integrity only, not CPU accounting or ownership."""
    if c['result'] or c['valid']!=1 or m['errors'] or m['overflow'] or m['calls']!=m['completed'] or not 0<=m['calls']<2**32 or not 0<=m['nested']<=m['calls'] or not 0<=m['depth']<=4:
        raise ValueError('IRQ window failed/incomplete/nesting overflow')
    if not 0<c['begin_us']<=c['end_us']<2**64 or not 0<=c['total_us']<=c['end_us']-c['begin_us']:
        raise ValueError('IRQ window clock/total invalid')
    if m['calls']:
        if not 1<=m['depth']<=4 or not c['begin_us']<=m['begin_us']<=m['end_us']<=c['end_us'] or not 0<m['end_us']-m['begin_us']<=c['total_us'] or not 0<=m['number']<2**32 or not 0<=m['handler']<2**32:
            raise ValueError('invalid maximum outer IRQ witness')
    elif c['total_us'] or any(m[k] for k in ('nested','depth','number','handler','begin_us','end_us')):
        raise ValueError('no IRQ calls but nonzero residence')
    if not 0<=t['switches']<2**32 or not 0<=t['away_us']<=c['end_us']-c['begin_us']:
        raise ValueError('invalid non-Host task residence')
    if t['away_us']:
        if t['switches']<2 or not 0<=t['number']<128 or not c['begin_us']<=t['begin_us']<t['end_us']<=c['end_us'] or t['end_us']-t['begin_us']>t['away_us']:
            raise ValueError('non-Host task maximum interval invalid')
    elif any(t[k] for k in ('number','begin_us','end_us')):
        raise ValueError('no task residence but a maximum is claimed')


def tx_irq_cost_observation(data,parent,generation,version,accepted):
    """Inclusive outer-IRQ hook residence inside one owning-task TX prefix.

    Handler pre/post time excludes interrupt entry/exit and observer overhead;
    residual wall time is NOT CPU time or proof that no task switch occurred.
    """
    from wake_budget_evidence import rows
    tags=('SERVICE_ACCEPT_IRQ','SERVICE_ACCEPT_IRQ_MAX','SERVICE_ACCEPT_TASK')
    present=any(b'[AUDIOPCM] '+t.encode()+b' ' in data for t in tags)
    if type(version) is not int or version not in (0,1):raise ValueError('typed IRQ cost revision required')
    if not version:return dict(selected=False,observation_pass=not present,full_acceptance=False)
    errors=[];joined=[]
    try:
        if accepted.get('observation_pass') is not True:raise ValueError('accepted-prefix identity/clock proof missing')
        costs=rows(data,tags[0],'version slot parent generation ticket result valid begin_us end_us total_us irq')
        maximum=rows(data,tags[1],'version slot parent generation ticket calls completed nested depth errors overflow number handler begin_us end_us irq')
        tasks=rows(data,tags[2],'version slot parent generation ticket switches away_us number begin_us end_us irq')
        prefixes=accepted['records']
        if len(costs)!=len(prefixes) or len(maximum)!=len(prefixes) or len(tasks)!=len(prefixes):raise ValueError('missing/duplicate IRQ prefix records')
        for i,(c,m,t,p) in enumerate(zip(costs,maximum,tasks,prefixes)):
            if any(q['version']!=1 or q['slot']!=i or q['parent']!=parent or q['generation']!=generation or q['ticket']!=p['ticket'] or q['irq'] for q in (c,m,t)):
                raise ValueError('IRQ prefix owner/ticket mismatch')
            irq_cost_integrity(c,m,t)
            h=p['header'];r=p['receipt']
            if not 0<r['after_us']<=c['begin_us']<=p.get('clock_window',{}).get('begin_us',p['clock']['before_us']) or c['end_us']!=h['finished_us']:
                raise ValueError('IRQ window is not the recorded submission interval')
            if m['calls'] and max(m['begin_us'],p['native']['locked_us'])<min(m['end_us'],p['native']['unlock_us']):
                raise ValueError('IRQ residence contradicts the native IRQ-exclusion clock interval')
            if t['away_us'] and max(t['begin_us'],p['native']['locked_us'])<min(t['end_us'],p['native']['unlock_us']):
                raise ValueError('task residence contradicts the native exclusion interval')
            overlap={k:max(0,min(m['end_us'],end)-max(m['begin_us'],begin)) for k,begin,end in (
                ('clock_return',p.get('clock_window',{}).get('end_us',p['clock']['after_us']),p['clock']['observed_us']),
                ('selection',p['clock']['observed_us'],h['selected_us']),
                ('selected_to_native',h['selected_us'],p['native']['enter_us']),
                ('publisher_return',p['native']['unlock_us'],h['finished_us']))}
            joined.append(dict(ticket=p['ticket'],cost=c,maximum=m,task=t,maximum_outer_overlap_us=overlap,
                unattributed_wall_us=c['end_us']-c['begin_us']-c['total_us']))
    except (ValueError,KeyError,TypeError) as exc:errors.append(str(exc))
    return dict(selected=True,records=joined,errors=errors,observation_pass=not errors,
        prefix_only=True,residence_classes_may_overlap=True,CPU_bound=False,RF_proven=False,full_acceptance=False)


def tx_rejected_cost_observation(data,parent,generation,version,frontier):
    """Same rejected ticket/window only; unmeasured is never zero cost or CPU."""
    from wake_budget_evidence import rows
    tags=('SERVICE_REJECT_IRQ','SERVICE_REJECT_IRQ_MAX','SERVICE_REJECT_TASK')
    present=any(b'[AUDIOPCM] '+tag.encode()+b' ' in data for tag in tags)
    if type(version) is not int or version not in (0,1):raise ValueError('typed rejected TX cost version required')
    if not version:return dict(selected=False,observation_pass=not present,full_acceptance=False)
    errors=[];joined=[]
    try:
        if frontier.get('observation_pass') is not True:raise ValueError('rejected native frontier identity proof missing')
        def exact(tag,fields):
            values=rows(data,tag,fields)
            for q in values:
                if set(q)!=set(fields.split()) or any(type(v) is not int or not
                        (-15<=v<=0 if k=='result' else 0<=v<(2**64 if k.endswith('_us') else 2**32)) for k,v in q.items()):
                    raise ValueError('unexpected field/type/range in '+tag)
            return values
        costs=exact(tags[0],'version slot parent generation ticket result valid begin_us end_us total_us irq')
        maxima=exact(tags[1],'version slot parent generation ticket calls completed nested depth errors overflow number handler begin_us end_us irq')
        tasks=exact(tags[2],'version slot parent generation ticket switches away_us number begin_us end_us identity entry priority state irq')
        prefixes=frontier['samples']
        if any(len(q)!=len(prefixes) for q in (costs,maxima,tasks)):raise ValueError('missing/duplicate rejected cost records')
        for i,(c,m,t,p) in enumerate(zip(costs,maxima,tasks,prefixes)):
            a=p['rejection'];e=p['frontier'];n=p.get('native')
            if any(q['version']!=1 or q['slot']!=i or q['parent']!=parent or q['generation']!=generation or q['ticket']!=a['ticket'] or q['irq'] for q in (c,m,t)):
                raise ValueError('rejected cost owner/ticket mismatch')
            if c['result']:
                # Deliberately outside bounded scope, or foreign switch-hook owner.
                # Zero storage is required, and does not assert zero residence.
                if c['result'] not in (-2,-4) or any(v for q in (c,m,t) for k,v in q.items()
                        if k not in ('version','slot','parent','generation','ticket','result','irq')):
                    raise ValueError('invalid unmeasured rejected cost')
                joined.append(dict(ticket=a['ticket'],measured=False,result=c['result'],cost=None,task=None));continue
            irq_cost_integrity(c,m,t)
            if not c['begin_us']<=a['observed_us']<=c['end_us'] or c['end_us']!=a['finished_us']:
                raise ValueError('rejected cost is not the same submission interval')
            if t['identity'] not in (0,1) or (not t['identity'] and any(t[k] for k in ('entry','priority','state'))) or (t['identity'] and
                    (not t['away_us'] or not 0<t['entry']<2**32 or t['priority']>31 or t['state']>=65536 or t['state']&1)):
                raise ValueError('invalid optional same-switch task identity')
            if n and n['valid']:
                for q,active in ((m,m['calls']),(t,t['away_us'])):
                    if active and max(q['begin_us'],n['locked_us'])<min(q['end_us'],n['unlock_us']):
                        raise ValueError('rejected cost contradicts native IRQ exclusion')
            intervals=[('selection',a['observed_us'],e['selected_us'])] if a['stage']>=2 else []
            if n and n['valid']:intervals.extend((('selected_to_native',e['selected_us'],n['enter_us']),
                ('entry_to_lock',n['enter_us'],n['locked_us']),('publisher_return',n['unlock_us'],a['finished_us'])))
            overlap=lambda q:{k:max(0,min(q['end_us'],end)-max(q['begin_us'],begin)) for k,begin,end in intervals}
            joined.append(dict(ticket=a['ticket'],measured=True,cost=c,maximum=m,task=t,
                maximum_outer_overlap_us=overlap(m),maximum_task_overlap_us=overlap(t),
                wall_without_outer_IRQ_us=c['end_us']-c['begin_us']-c['total_us']))
    except (ValueError,KeyError,TypeError) as exc:errors.append(str(exc))
    return dict(selected=True,version=1,records=joined,errors=errors,observation_pass=not errors,
        sampled_rejections=sum(q['measured'] for q in joined),unmeasured_rejections=sum(not q['measured'] for q in joined),
        all_saved_rejections_measured=bool(joined) and not errors and all(q['measured'] for q in joined),
        exercised=any(q['measured'] for q in joined),attempt_prefix_limit=16,saved_rejection_capacity=4,
        scope='same owning-task submit, first16 attempts plus original first4 accepted prefix; optional switch-in identity',
        residence_classes_may_overlap=True,CPU_bound=False,RF_proven=False,full_acceptance=False)


def tx_frontier_observation(data,parent,generation,*,native=False):
    """Four existing rejected tickets only; never all TX, copy CPU or RF loss."""
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,generation)):
        raise ValueError('explicit parent and source generation required')
    if type(native) is not bool:raise ValueError('explicit native observation flag required')
    scope_fields='version generation source_generation rejected samples omitted capacity irq'.split()
    base_fields=('slot generation source_generation ticket stage flags result raw_result current group_ticks '
                 'observed_us finished_us generated_us deadline_us target after_us through_us irq').split()
    extra_fields='version slot generation source_generation ticket selected_us irq'.split()
    scope=_row(data,'SERVICE_TX_FRONTIER_SCOPE',' '.join(scope_fields),'PCM')
    errors=[];joined=[]
    def rows(tag,fields):
        prefix=b'[AUDIOPCM] '+tag.encode()+b' '
        found=re.findall(rb'^'+re.escape(prefix)+rb'([^\r\n]*)\r?$',data,re.M);out=[]
        if len(found)!=data.count(prefix):raise ValueError('malformed '+tag)
        for line in found:
            pairs=[x.split('=',1) for x in line.decode('ascii').split()]
            if len(pairs)!=len(fields) or len({k for k,v in pairs})!=len(fields) or {k for k,v in pairs}!=set(fields):
                raise ValueError('wrong/duplicate '+tag+' fields')
            q={k:int(v) for k,v in pairs}
            if any(not -(2**31)<=v<2**64 for v in q.values()):raise ValueError('out of range '+tag)
            if any(v<0 for k,v in q.items() if k not in ('result','raw_result','read')):raise ValueError('negative unsigned '+tag)
            out.append(q)
        return out
    try:
        base=rows('SERVICE_REJECT',base_fields);extra=rows('SERVICE_REJECT_FRONTIER',extra_fields)
        if not scope or scope.get('scope')!='task-wall-not-copy-or-RF' or any(scope[k]!=v for k,v in
            dict(version=1,generation=parent,source_generation=generation,capacity=4,irq=0).items()):
            raise ValueError('missing/wrong frontier scope')
        if not 0<=scope['samples']<=4 or not 0<=scope['omitted']<2**32 or not 0<=scope['rejected']<2**32 or scope['samples']+scope['omitted']!=scope['rejected']:
            raise ValueError('sample/omitted counts do not close')
        if len(base)!=scope['samples'] or len(extra)!=scope['samples']:raise ValueError('missing/repeated frontier tickets')
        if [q['slot'] for q in base]!=list(range(len(base))) or [q['slot'] for q in extra]!=list(range(len(extra))):
            raise ValueError('ambiguous/reordered sample slots')
        if len({q['ticket'] for q in base})!=len(base):raise ValueError('repeated ticket')
        for a,e in zip(base,extra):
            if any(a[k]!=e[k] for k in ('slot','generation','source_generation','ticket')) or e['version']!=1 or e['irq'] or a['irq'] or a['generation']!=parent or a['source_generation']!=generation or not 0<a['ticket']<2**32:
                raise ValueError('frontier identity mismatch')
            if a['stage'] not in (0,1,2,3) or a['result']>=0 or a['raw_result']>=0 or not 0<a['observed_us']<=a['finished_us']:
                raise ValueError('invalid stage/result/clock')
            if a['stage']>=2:
                if not a['observed_us']<=e['selected_us']<=a['finished_us']:raise ValueError('invalid selection frontier clock')
                if a['stage']==2 and a['flags']!=3:raise ValueError('selection has no group/clock')
            elif e['selected_us']:raise ValueError('selection not reached but timestamp present')
            if a['stage']==3 and (a['flags']!=7 or not 0<a['after_us']<a['through_us']<=a['deadline_us']):
                raise ValueError('publication has no immutable window')
            c='OTHER_REJECTION'
            if a['result']==-8:
                if a['finished_us']>=a['deadline_us']:c='SOFTWARE_DEADLINE_REACHED_AT_RETURN'
                elif a['stage']==2:c='COLLECTION_SELECTION_TIMEOUT'
                elif a['stage']==3:
                    c='WINDOW_PASSED_BEFORE_NATIVE' if e['selected_us']>a['through_us'] else (
                      'NATIVE_INTERVAL_CROSSED_WINDOW' if a['finished_us']>a['through_us'] else 'NATIVE_TIMEOUT_BEFORE_WINDOW_END_UNKNOWN')
                else:c='TIMEOUT_ORIGIN_UNKNOWN'
            joined.append(dict(rejection=a,frontier=e,classification=c,
                selection_wall_us=e['selected_us']-a['observed_us'] if a['stage']>=2 else None,
                native_interval_wall_us=a['finished_us']-e['selected_us'] if a['stage']==3 else None))
        if native:
            native_fields=('version slot generation source_generation ticket read native_generation native_source native_ticket '
                'handle serial valid flags result enter_us locked_us eligible_us copied_us published_us unlock_us irq').split()
            actual=rows('SERVICE_REJECT_NATIVE',native_fields)
            ready=re.findall(rb'^\[AUDIOCTRL\] SERVICE_CHANNEL_READY generation=(\d+) epoch=\d+ role=[01] handle=(\d+) ',data,re.M)
            if len(ready)!=1 or int(ready[0][0])!=parent or int(ready[0][1])>=65535:
                raise ValueError('unique matching native READY required')
            if len(actual)!=len(joined):raise ValueError('missing/repeated native attempts')
            serial=0
            for sample,n in zip(joined,actual):
                a,e=sample['rejection'],sample['frontier']
                if any(n[k]!=a[k] for k in ('slot','generation','source_generation','ticket')) or n['version']!=1 or n['irq']:
                    raise ValueError('native attempt caller identity mismatch')
                fields=['native_generation','native_source','native_ticket','handle','serial','valid','flags','result',
                    'enter_us','locked_us','eligible_us','copied_us','published_us','unlock_us']
                sample['native']=n
                if a['stage']!=3:
                    if n['read']>=0 or any(n[k] for k in fields):raise ValueError('native attempt invented before publish stage')
                    sample['native_classification']='NOT_SUBMITTED';continue
                if n['read'] or n['valid']!=1 or not serial<n['serial']<2**32 or n['handle']!=int(ready[0][1]) or \
                   n['native_generation']!=parent or n['native_source']!=generation or n['native_ticket']!=a['ticket'] or n['result']!=a['raw_result']:
                    raise ValueError('native exact owner/ticket/result mismatch')
                serial=n['serial']
                if n['flags'] not in (0,1,3,7) or not e['selected_us']<=n['enter_us']<=n['locked_us']<=n['unlock_us']<=a['finished_us']:
                    raise ValueError('invalid native IRQ bracket/flags')
                previous=n['locked_us']
                for bit,key in ((1,'eligible_us'),(2,'copied_us'),(4,'published_us')):
                    if n['flags']&bit:
                        if not previous<=n[key]<=n['unlock_us']:raise ValueError('invalid native reached clock')
                        previous=n[key]
                    elif n[key]:raise ValueError('unreached native clock present')
                c='OTHER_NATIVE_REJECTION'
                if n['result']==-8:
                    points=[n[k] for k in ('eligible_us','copied_us','published_us') if n[k]]
                    if any(t>=a['deadline_us'] for t in points):c='SDU_DEADLINE_REACHED_AT_ACCEPTANCE_CHECK'
                    elif e['selected_us']>a['through_us']:c='WINDOW_PASSED_BEFORE_NATIVE'
                    elif n['enter_us']>a['through_us']:c='WINDOW_PASSED_BY_ENTRY_OBSERVATION'
                    elif n['locked_us']>a['through_us']:c='WINDOW_PASSED_BY_LOCK_OBSERVATION'
                    elif n['eligible_us']>a['through_us']:c='GUARD_INTERVAL_CROSSED_WINDOW'
                    elif n['copied_us']>a['through_us']:c='OWNED_COPY_INTERVAL_CROSSED_WINDOW'
                    elif n['published_us']>a['through_us']:c='PUBLICATION_INTERVAL_CROSSED_WINDOW'
                    else:c='NATIVE_TIMEOUT_ORIGIN_UNKNOWN'
                sample.update(native_classification=c,caller_to_entry_wall_us=n['enter_us']-e['selected_us'],
                    entry_to_locked_wall_us=n['locked_us']-n['enter_us'],locked_to_eligible_wall_us=n['eligible_us']-n['locked_us'] if n['flags']&1 else None,
                    owned_copy_interval_us=n['copied_us']-n['eligible_us'] if n['flags']&2 else None,
                    publication_interval_us=n['published_us']-n['copied_us'] if n['flags']&4 else None)
    except (ValueError,UnicodeError,KeyError) as error:errors.append(str(error))
    return dict(scope='bounded rejected tickets, local task wall intervals; no pure copy/CPU, calibrated clock, air-loss or quality proof',
        observation_pass=not errors,scope_record=scope,samples=joined,errors=errors,
        all_rejections_recorded=not errors and scope['omitted']==0,exercised=bool(joined),
        full_acceptance=False,physical_bound_verified=False)



def selection_freshness_observation(data,parent,generation,version=0):
    """Declared final selection gate accounting, not packet/RF or timing success."""
    if type(version) is not int or version not in (0,1):raise ValueError('typed selection freshness0/1 required')
    tag=b'[AUDIOPCM] SERVICE_SELECTION_FRESHNESS '
    if not version:return dict(selected=False,observation_pass=tag not in data,full_acceptance=False)
    errors=[];record=None
    try:
        record=_row(data,'SERVICE_SELECTION_FRESHNESS','version parent stream checked late invalid saturated irq','PCM')
        claim=_row(data,'SERVICE_SDU_RECEIPT_SCOPE','parent stream attempts assigned accepted rejected','PCM')
        reject=_row(data,'SERVICE_REJECT_SCOPE','generation source_generation publish','PCM')
        if not record or not claim or not reject or data.count(tag)!=1:raise ValueError('one complete selection/receipt/rejection scope required')
        if (set(record)!=set('version parent stream checked late invalid saturated scope irq'.split()) or
            record['version']!=1 or record['parent']!=parent or record['stream']!=generation or
            record['scope']!='selected-before-publish' or record['irq'] or record['saturated'] or
            any(type(v) is not int or not 0<=v<2**32 for k,v in record.items() if k!='scope') or
            (claim['parent'],claim['stream'])!=(parent,generation) or
            (reject['generation'],reject['source_generation'])!=(parent,generation) or
            record['checked']!=claim['accepted']+reject['publish']+record['late']+record['invalid'] or
            record['checked']>claim['assigned'] or claim['assigned']>claim['attempts'] or
            record['late']+record['invalid']>claim['rejected']):raise ValueError('selection scope identity/counter partition mismatch')
    except (KeyError,TypeError,ValueError) as error:errors.append(str(error))
    return dict(selected=True,record=record,errors=errors,observation_pass=not errors,
        scope=selection_freshness_observation.__doc__,full_acceptance=False)


def sdu_receipt_observation(data,parent,generation):
    """Bounded local adapter claim, NOT SDU origin/airtime or clock calibration."""
    if any(type(v) is not int or not 0<v<2**32 for v in (parent,generation)):
        raise ValueError('explicit parent/stream generations required')
    sf=('version parent stream attempts assigned entry_late clock_late accepted rejected '
        'accepted_samples rejected_samples omitted capacity boundary irq').split()
    rf=('version kind slot parent stream ticket before_us after_us observed_us assigned target opening_us cutoff_us result irq').split()
    errors=[];samples=[];scope=None
    fresh=None;selection_late=selection_invalid=0
    def parse(tag,fields,string=()):
        prefix=b'[AUDIOPCM] '+tag.encode()+b' '
        lines=re.findall(rb'^'+re.escape(prefix)+rb'([^\r\n]*)\r?$',data,re.M)
        if len(lines)!=data.count(prefix):raise ValueError('malformed '+tag)
        values=[]
        for line in lines:
            pairs=[x.split('=',1) for x in line.decode('ascii').split()]
            if any(len(x)!=2 for x in pairs) or len(pairs)!=len(fields) or {x[0] for x in pairs}!=set(fields):
                raise ValueError('missing/extra/duplicate '+tag+' fields')
            row={k:v if k in string else int(v) for k,v in pairs}
            if any(not -(2**31)<=v<2**64 for k,v in row.items() if k not in string):raise ValueError('out of range '+tag)
            values.append(row)
        return values
    try:
        if b'[AUDIOPCM] SERVICE_SELECTION_FRESHNESS ' in data:
            fresh=selection_freshness_observation(data,parent,generation,1)
            if not fresh['observation_pass']:raise ValueError('invalid paired selection freshness scope')
        scopes=parse('SERVICE_SDU_RECEIPT_SCOPE',sf,('boundary',))
        if len(scopes)!=1:raise ValueError('one receipt scope required')
        scope=scopes[0]
        if (scope['version']!=1 or scope['parent']!=parent or scope['stream']!=generation or scope['irq'] or
            scope['capacity']!=8 or scope['boundary']!='controller-adapter-claim' or
            any(not 0<=v<2**32 for k,v in scope.items() if k!='boundary') or
            scope['attempts']!=scope['accepted']+scope['rejected'] or
            scope['accepted_samples']!=min(4,scope['accepted']) or scope['rejected_samples']!=min(4,scope['rejected']) or
            scope['attempts']!=scope['accepted_samples']+scope['rejected_samples']+scope['omitted'] or
            not scope['accepted']<=scope['assigned']<=scope['attempts'] or
            scope['entry_late']+scope['clock_late']>min(scope['assigned'],scope['rejected'])):
            raise ValueError('invalid receipt scope/accounting')
        records=parse('SERVICE_SDU_RECEIPT',rf)
        if len(records)!=scope['accepted_samples']+scope['rejected_samples']:raise ValueError('missing/repeated receipt sample')
        identities=set();counts=[0,0];assigned=entry_late=clock_late=0
        def join(tag,fields,kind,slot):
            lines=re.findall(rb'^\[AUDIOPCM\] '+tag.encode()+rb' [^\r\n]*\r?$',data,re.M)
            rows=[_row(v,tag,fields,'PCM') for v in lines]
            found=[v for v in rows if v and v['slot']==slot and ('kind' not in v or v['kind']==kind)]
            if len(found)!=1:raise ValueError('unique matching '+tag+' required')
            return found[0]
        for v in records:
            if (v['version']!=1 or v['parent']!=parent or v['stream']!=generation or v['irq'] or v['kind'] not in (0,1) or
                not 0<v['ticket']<2**32 or v['assigned'] not in (0,1) or
                not 0<v['before_us']<=v['after_us']<=v['observed_us']<2**64 or
                v['slot']!=counts[v['kind']] or (v['parent'],v['stream'],v['ticket']) in identities or
                (v['result']!=0 or not v['assigned'] if v['kind']==0 else not -(2**31)<=v['result']<0)):
                raise ValueError('receipt identity/clock/result mismatch')
            counts[v['kind']]+=1;identities.add((v['parent'],v['stream'],v['ticket']))
            if v['assigned']:
                if not (0<=v['target']<2**39 and 0<v['opening_us']<v['before_us'] and v['opening_us']<v['cutoff_us']<2**64):
                    raise ValueError('invalid assigned collection interval')
                assigned+=1
                if v['after_us']>v['cutoff_us']:classification='ADAPTER_CLAIM_AFTER_LOAD_CUTOFF';entry_late+=1
                elif v['observed_us']>v['cutoff_us']:classification='CLOCK_WORK_AFTER_LOAD_CUTOFF';clock_late+=1
                else:classification='READY_AT_CLOCK_RETURN' if v['kind']==0 else 'NATIVE_OR_LATER_REFUSAL'
                if classification.endswith('CUTOFF') and (v['kind']!=1 or v['result']!=-8):raise ValueError('late assignment was not rejected')
            else:
                if v['target'] or v['opening_us'] or v['cutoff_us']:raise ValueError('unassigned group evidence present')
                classification='UNASSIGNED'
            if v['kind']==0:
                c=join('SERVICE_T_CAPTURE','slot kind generation source_generation ticket counter observed_us',0,v['slot'])
                w=join('SERVICE_T_WINDOW','slot kind generation counter after_us through_us',0,v['slot'])
                if (c['generation']!=parent or c['source_generation']!=generation or c['ticket']!=v['ticket'] or
                    c['counter']!=v['target'] or c['observed_us']!=v['observed_us'] or w['generation']!=parent or
                    w['counter']!=v['target'] or w['after_us']!=v['opening_us'] or w['through_us']!=v['cutoff_us']):
                    raise ValueError('accepted receipt differs from immutable window')
            else:
                a=join('SERVICE_REJECT','slot generation source_generation ticket observed_us result stage flags target after_us through_us',1,v['slot'])
                fresh_invalid=False
                if (fresh and v['assigned'] and v['after_us']<=v['cutoff_us'] and v['observed_us']<=v['cutoff_us'] and
                    a['stage']==2 and a['flags']==3):
                    end=join('SERVICE_REJECT_FRONTIER','version slot generation source_generation ticket selected_us',1,v['slot'])
                    if (end['version']!=1 or end['generation']!=parent or end['source_generation']!=generation or
                        end['ticket']!=v['ticket'] or type(end['selected_us']) is not int or not 0<=end['selected_us']<2**64):
                        raise ValueError('selection refusal lacks same-ticket final clock')
                    if not end['selected_us'] or end['selected_us']<v['observed_us']:
                        if v['result']!=-11:raise ValueError('invalid selection clock result changed')
                        classification='SELECTION_CLOCK_INVALID';selection_invalid+=1;fresh_invalid=True
                    elif end['selected_us']>v['cutoff_us']:
                        if v['result']!=-8:raise ValueError('late selection result changed')
                        classification='SELECTION_WORK_AFTER_LOAD_CUTOFF';selection_late+=1
                    else:raise ValueError('valid final clock cannot claim selection cutoff/clock refusal')
                snapshot_valid=(a['stage'] in (0,1,2,3) and a['flags'] in ((0,1) if a['stage']==0 else (1,) if a['stage']==1 else (3,) if a['stage']==2 else (7,)))
                if not classification.endswith('CUTOFF') and v['assigned'] and not fresh_invalid:snapshot_valid &= a['stage']==3 and a['flags']==7
                if (not snapshot_valid or a['generation']!=parent or a['source_generation']!=generation or a['ticket']!=v['ticket'] or
                    a['observed_us']!=v['observed_us'] or a['result']!=v['result'] or
                    (a['stage']!=2 or a['flags']!=3 if classification.endswith('CUTOFF') else False) or
                    (not v['assigned'] or (a['target'],a['after_us'],a['through_us'])!=(v['target'],v['opening_us'],v['cutoff_us']) if a['flags']&4 else False)):
                    raise ValueError('rejected receipt differs from original rejection')
            samples.append(dict(record=v,classification=classification,claim_to_clock_return_us=v['observed_us']-v['after_us']))
        if counts!=[scope['accepted_samples'],scope['rejected_samples']]:raise ValueError('sample partitions mismatch')
        for n,value in (('assigned',assigned),('entry_late',entry_late),('clock_late',clock_late)):
            if value>scope[n] or (not scope['omitted'] and value!=scope[n]):raise ValueError('sample/total receipt reasons mismatch')
        if fresh:
            for n,value in (('late',selection_late),('invalid',selection_invalid)):
                if value>fresh['record'][n] or (not scope['omitted'] and value!=fresh['record'][n]):raise ValueError('selection sample/counter mismatch')
    except (ValueError,UnicodeError,KeyError) as error:errors.append(str(error))
    result=dict(scope='local Controller-adapter complete-SDU claim and bounded immutable-group evidence; no RF or calibrated time bound',
        version=1,observation_pass=not errors,record=scope,samples=samples,errors=errors,
        all_attempts_recorded=not errors and scope['omitted']==0,physical_bound_verified=False,full_acceptance=False)
    if fresh is not None:result['selection_freshness']=fresh
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description="Read-only local periodic/receive-budget witnesses; never full PCM acceptance")
    parser.add_argument("mode",choices=("receive-budget","periodic-causes","runtime-time","receive-admission","delivery-distribution","tx-frontier","sdu-receipt","periodic-body"))
    parser.add_argument("uart",type=Path)
    parser.add_argument("--parent",type=int,required=True)
    parser.add_argument("--generation",type=int)
    parser.add_argument("--period-us",type=int,choices=(10000,20000),default=10000)
    parser.add_argument("--native",action="store_true",help="tx-frontier only: require exact native task/IRQ bracket records")
    parser.add_argument("--late-complete",action="store_true",help="explicit v2 cause/v3 receive policy; not quality acceptance")
    parser.add_argument("--build",type=Path,help="periodic-body only: frozen explicit build manifest")
    parser.add_argument("--epoch",type=int,help="periodic-body native child epoch")
    parser.add_argument("--role",type=int,choices=(0,1),help="periodic-body native G0/T1, independent of application node")
    args=parser.parse_args(argv)
    if args.native and args.mode!="tx-frontier":parser.error("--native requires tx-frontier")
    if args.mode in ("receive-budget","runtime-time","delivery-distribution","tx-frontier","sdu-receipt","periodic-body") and args.generation is None:parser.error("--generation required for time observations")
    if args.mode=="periodic-body" and (args.build is None or args.epoch is None or args.role is None or args.late_complete or args.period_us!=10000):parser.error("periodic-body requires build/epoch/role and unchanged10ms policy")
    if args.mode!="periodic-body" and any(v is not None for v in (args.build,args.epoch,args.role)):parser.error("build/epoch/role require periodic-body")
    try:
        build=None
        if args.mode=="periodic-body":
            from pcm_profile import periodic_body_profile
            build_bytes=args.build.read_bytes();build=json.loads(build_bytes);periodic_body_profile(build)
        raw=args.uart.read_bytes()
        if args.mode=="periodic-body":
            result=periodic_body_observation(raw,build,args.parent,args.generation,args.epoch,args.role)
            result.update(build=str(args.build.resolve()),build_manifest_sha256=hashlib.sha256(build_bytes).hexdigest())
        elif args.mode=="sdu-receipt":result=sdu_receipt_observation(raw,args.parent,args.generation)
        elif args.mode=="tx-frontier":result=tx_frontier_observation(raw,args.parent,args.generation,native=args.native)
        elif args.mode=="receive-budget":result=receive_budget_observation(raw,args.parent,args.generation,args.period_us,args.late_complete)
        elif args.mode=="runtime-time":result=runtime_time_observation(raw,args.parent,args.generation)
        elif args.mode=="receive-admission":result=receive_admission_observation(raw,args.parent)
        elif args.mode=="delivery-distribution":result=delivery_distribution_observation(raw,args.parent,args.generation)
        else:result=periodic_cause_observation(raw,args.parent,args.late_complete)
        result.update(input=str(args.uart.resolve()),input_sha256=hashlib.sha256(raw).hexdigest())
        ok=result.get("observation_pass",result.get("ledger_consistent",False))
        print(json.dumps(result,indent=2));return 0 if ok else 1
    except (OSError,ValueError) as error:
        print(json.dumps(dict(error=str(error),full_acceptance=False),indent=2));return 2


if __name__=="__main__":
    raise SystemExit(main())
