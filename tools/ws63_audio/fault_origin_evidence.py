"""First actual core-fault predicate, pre-cleanup; no air/native classification."""
import re
from secure_pcm_evidence import _row
FIELDS='version parent session read seen generation token origin result state operation clock_valid observed_us last_rx_us streaming_since_us poll_time_us operation_deadline_us irq'
RX='version parent generation accepted delivered highest next tx_used rx_used credits pending dispatched completed polling radio_lost rebuffering have_playout have_highest deadline_expired irq'


def observation(data,parent,version=0):
    if type(version) is not int or version not in (0,1):raise ValueError('typed core-fault diagnostic0/1 required')
    present=b'[AUDIOPCM] CORE_FAULT ' in data or b'[AUDIOPCM] CORE_FAULT_RX ' in data
    if not version:return dict(selected=False,observation_pass=not present,full_acceptance=False)
    checks={};f=r=first=None;errors=[];available=False;age=None
    try:
        end=_row(data,'END','fault','PCM');first=_row(data,'FIRST_FAILURE','generation result observed_us','PCM')
        if not end or not first:raise ValueError('missing original END/FIRST_FAILURE')
        if not first['result']:
            checks['no_fault_record_without_original_failure']=not present and end['fault']==0
            return dict(selected=True,exercised=False,checks=checks,core_origin_available=False,observation_pass=all(checks.values()),full_acceptance=False)
        f=_row(data,'CORE_FAULT',FIELDS,'PCM');r=_row(data,'CORE_FAULT_RX',RX,'PCM')
        if not f or not r:raise ValueError('missing first-core-fault evidence')
        checks['unique_owner']=data.count(b'[AUDIOPCM] CORE_FAULT ')==data.count(b'[AUDIOPCM] CORE_FAULT_RX ')==1 and f['version']==r['version']==1 and f['parent']==r['parent']==parent and f['irq']==r['irq']==0 and r['scope']=='core-first-fault-pre-cleanup-not-native-or-air'
        if f['read']!=0:
            checks['explicit_unavailable']=f['read'] in (-1,-4,-7,-12) and all(v==0 for k,v in f.items() if k not in ('version','parent','session','read','irq')) and all(v==0 for k,v in r.items() if k not in ('version','parent','scope','irq'))
        else:
            available=True
            checks['actual_generation']=f['seen']==1 and f['generation']==r['generation']==first['generation']>0 and f['result']<0 and f['origin'] in (1,2,3,4) and f['state'] in range(8) and f['operation'] in range(6)
            checks['bounded_core_state']=all(r[k] in (0,1) for k in ('pending','dispatched','completed','polling','radio_lost','rebuffering','have_playout','have_highest','deadline_expired')) and 0<=r['delivered']<=r['accepted']<2**64 and 0<=r['highest']<65536 and 0<=r['next']<65536 and 0<=r['tx_used']<=8 and 0<=r['rx_used']<=12 and r['tx_used']+r['credits']==2
            if f['origin']==2:
                checks['backend_notice_has_no_fabricated_clock']=f['clock_valid']==f['observed_us']==r['deadline_expired']==0
            elif f['origin']==4:
                checks['tx_queue_fault_in_poll']=(f['result']==-11 and r['polling']==1 and r['tx_used']>0
                    and f['clock_valid']==f['observed_us']==r['deadline_expired']==0)
            else:
                checks['same_board_clock']=f['clock_valid']==1 and 0<f['observed_us']<=first['observed_us']<2**64 and f['poll_time_us']<=f['observed_us']
                checks['control_deadline_semantics']=r['deadline_expired']==int(bool(r['pending'] and f['observed_us']>=f['operation_deadline_us']))
                if f['origin']==1:
                    age=f['observed_us']-f['last_rx_us']
                    checks['actual_watchdog_predicate']=f['result']==-8 and f['state']==4 and 0<f['streaming_since_us']<=f['last_rx_us']<=f['observed_us'] and age>=1000000
                else:checks['actual_control_timeout']=f['result']==-8 and r['pending']==1
    except (ValueError,KeyError,TypeError) as e:errors.append(str(e));checks['syntax']=False
    return dict(selected=True,exercised=present,checks=checks,record=f,core_rx=r,first_endpoint_failure=first,core_origin_available=available,watchdog_age_us=age,errors=errors,observation_pass=all(checks.values()),scope='Actual first local core setter in its generation, retained before cleanup. WATCHDOG age is time since last core-valid ingress, not air loss; BACKEND_NOTICE has unknown trigger clock/context. Not native quiescence,calibration or media acceptance.',full_acceptance=False)


def classify(data,parent,version=1):
    """Separate opt-in interpretation; preserve historical observation/replay.

    control_poll uses AUDIO_STOP as FAULT notification fallback when no request
    is pending. The public op alone is never proof of a STOP request/timeout.
    Only the retained pre-cleanup core setter and matching FAULT are classified.
    """
    if type(parent) is not int or not 0<parent<2**32:raise ValueError('typed parent generation required')
    original=observation(data,parent,version)
    f=original.get('record') or {};rx=original.get('core_rx') or {}
    fault_lines=re.findall(rb'^\[AUDIOPCM\] EVENT type=3 [^\r\n]+\r?\n',data,re.M)
    event=_row(b''.join(fault_lines),'EVENT','type op result state sync generation','PCM')
    checks=dict(core_evidence_valid=original['observation_pass'],first_setter_available=original.get('core_origin_available') is True,
        one_matching_FAULT=bool(len(fault_lines)==data.count(b'[AUDIOPCM] EVENT type=3 ')==1 and event and event['type']==3 and event['state']==7 and
            event['result']==f.get('result') and event['generation']==f.get('generation')),
        operation_semantics=False)
    names={1:'RX_WATCHDOG',2:'BACKEND_NOTICE',3:'CONTROL_TIMEOUT_RESULT',4:'TX_ORDER'}
    cause='UNKNOWN';operation_kind='UNKNOWN'
    if checks['core_evidence_valid'] and checks['first_setter_available']:
        cause=names.get(f.get('origin'),'UNKNOWN')
        if event:
            # A pending operation is meaningful only in the actual snapshot;
            # the last START operation/deadline can remain after completion.
            pending=bool(rx['pending'])
            checks['operation_semantics']=event['op']==(f['operation'] if pending else 4)
            if checks['operation_semantics']:
                operation_kind='PENDING_OPERATION' if pending else 'DEFAULT_FAULT_NOTIFICATION'
    passed=all(checks.values())
    return dict(version=1,checks=checks,classification=cause if passed else 'UNKNOWN',
        notification_operation_semantics=operation_kind if passed else 'UNKNOWN',
        STOP_request_pending=bool(rx['pending'] and f['operation']==4) if passed else None,
        control_deadline_expired=bool(rx['deadline_expired']) if passed else None,
        public_FAULT=event,original_core_observation=original,observation_pass=passed,
        scope='first local core predicate and notification semantics only;not native/RF loss,peer cause,clock correlation,normal STOP success or recovery',
        full_acceptance=False)


def linked(assembly,build,*,tx_order=False):
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    names=('core_fault_record','audio_backend_fault_snapshot','audio_backend_fault','receive_watchdog','control_poll','endpoint_fault_set','first_failure_report')
    if tx_order:names+=('tx_poll',)
    layout=image_layout(build);actual=[]
    for n in names:
        m=[f['name'] for f in layout['functions'] if f['name']==n or f['name'].startswith(n+'.constprop.')]
        if len(m)!=1:raise ValueError('unique sized core-fault FUNC required: '+n)
        actual.append(m[0])
    chosen_raw=selected_functions(layout,assembly,actual);chosen={n:chosen_raw[a] for n,a in zip(names,actual)};body={n:x['instructions'] for n,x in chosen.items()}
    checks=dict(actual_watchdog_setter=len(_sites(body[names[3]],actual[0]))==1,
        actual_backend_setter=len(_sites(body[names[2]],actual[0]))==1,
        actual_control_setter=len(_sites(body[names[4]],actual[0]))==1,
        endpoint_copies_readonly_snapshot=len(_sites(body[names[5]],actual[1]))==1,
        cold_report_preserves_original_and_adds_two_rows=len(_sites(body[names[6]],'osal_printk'))==3,
        record_no_clock_alloc_callback=not any(op=='jalr' or re.search(r'<[^>]*(?:tcxo|printk|alloc|callback|notify)[^>]*>',arg) for _,op,arg in body[names[0]]))
    if tx_order:
        checks['actual_tx_order_setter']=len(_sites(body['tx_poll'],actual[0]))==1
    if not all(checks.values()):raise ValueError('core fault link witnesses: '+repr(checks))
    return dict(checks=checks,selected=chosen,scope='Sized actual FUNC setter/read/report edges; predicates and lock/rearm semantics tested in real C. Not full CFG/IRQ/ROM/WCET or hardware success.',full_acceptance=False)
