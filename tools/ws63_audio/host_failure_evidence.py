"""Read-only retained-stream Host failure review; never quality acceptance.

Input is one already selected UART boot and its paired build manifest. The
original owner-v1 reports are retained alongside explicit owner-v2 analysis.
No flashing, reset, device access, clock conversion or verdict relaxation.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import re
from pathlib import Path
from secure_pcm_evidence import _row
from wake_budget_evidence import r1_failure_observation, host_stage_observation, host_history_observation
from pcm_restart_evidence import timed_restart_observation
from pcm_session_evidence import rx_error_observation, rx_status_observation
from business_review_evidence import decode_wire


def _budget_parts(failure,history):
    """Partition observed intervals; unknown prefix/tail never becomes a callee."""
    if not failure['observation_pass'] or not history['observation_pass']:return []
    parts=[]
    for f,h,s in zip(failure['records']['failures'],failure['records']['hosts'],history['samples']):
        known=h['result']==0 and h['running']==1
        due=f['due_us'];cutoff=f['deadline_us'];end=f['observed_us']
        spans=[];cursor=h['host_enter_us'] if known else None
        def add(begin,finish,stage,name):
            before=max(0,min(finish,due)-begin)
            within=max(0,min(finish,cutoff)-max(begin,due))
            after=max(0,finish-max(begin,cutoff))
            assert before+within+after==finish-begin
            spans.append(dict(stage=stage,name=name,begin_us=begin,end_us=finish,
                before_target_us=before,target_to_cutoff_us=within,after_cutoff_us=after))
        if known:
            for interval in s['intervals']:
                if cursor<interval['begin_us']:add(cursor,interval['begin_us'],None,'UNKNOWN')
                add(interval['begin_us'],interval['end_us'],interval['stage'],interval['name'])
                cursor=interval['end_us']
            if cursor<end:add(cursor,end,None,'UNKNOWN')
        parts.append(dict(parent=f['parent'],generation=f['generation'],epoch=f['epoch'],ordinal=f['ordinal'],
            slot=f['slot'],post=h['post'],group=f['group'],target_us=due,cutoff_us=cutoff,decision_us=end,
            host_enter_minus_target_us=h['host_enter_us']-due if known else None,
            topology=('UNKNOWN' if not known else 'ENTERED_AFTER_LOCAL_CUTOFF' if h['host_enter_us']>=cutoff else
                'ENTERED_AFTER_LOCAL_TARGET' if h['host_enter_us']>=due else 'CROSSED_TARGET_IN_HOST'),
            intervals=spans,root_cause_proven=False,pure_cpu=False))
    return parts


def review(data,manifest,parent):
    if type(parent) is not int or not 0<parent<2**32:raise ValueError('explicit parent required')
    required={'pcm_timed_restart_version':1,'pcm_cycle_time_version':2,
              'pcm_receive_budget_version':1,'pcm_host_history_version':1}
    if any(type(manifest.get(k)) is not int or manifest[k]!=v for k,v in required.items()) or manifest.get('pcm_r1_failures_audit') is not True:
        raise ValueError('retained review requires explicit timed restart1/cycle2/receive1/history1/R1 paired build contract')
    current=_row(data,'RX_R1_SCOPE','generation source_generation epoch late incomplete rejected_late irq','PCM')
    if not current or current['generation']!=parent or current['irq'] or not 0<current['source_generation']<2**32:
        raise ValueError('unique current R1 owner required')
    stream=current['source_generation'];options=dict(owner_revision=2,expected_cycles=2)
    old=dict(failure=r1_failure_observation(data,parent,stream),
             history=host_history_observation(data,parent,stream))
    failure=r1_failure_observation(data,parent,stream,**options)
    stages=host_stage_observation(data,parent,stream,**options)
    history=host_history_observation(data,parent,stream,**options)
    return dict(owner_semantics_version=2,parent=parent,current_stream=stream,legacy_owner_v1=old,
        failure=failure,stages=stages,history=history,
        local_budget_parts=_budget_parts(failure,history),
        observation_pass=all(x['observation_pass'] for x in (failure,stages,history)),
        scope='exact local parent/stream/epoch/post and completed STOP receipts; call-site wall spans, not CPU/causation/RF or whole quality acceptance',
        full_acceptance=False,physical_bound_verified=False)


def native_error_pair_review(g_data,g_manifest,t_data,t_manifest):
    """Validate local owners before finding bounded event-counter candidates.

    CYCLE_NATIVE pins ISO epoch; RX epoch and the peer's local epoch may differ.
    No equality of local epochs, raw RX timestamps, or adjacent SDUs is assumed.
    """
    result=dict(observation_pass=False,full_acceptance=False,physical_simultaneity_proven=False,
        per_sdu_correspondence_proven=False,actual_error_channel=None,
        scope='bounded native error pair metadata; event equality is a candidate, not RF cause, simultaneous failure or SDU loss')
    try:
        boards={};wires={};samples={}
        for side,data,m,node in (('g',g_data,g_manifest,1),('t',t_data,t_manifest,2)):
            if (type(m.get('control_node')) is not int or m['control_node']!=node or
                    type(m.get('pcm_rx_status_version')) is not int or m['pcm_rx_status_version']!=1):
                raise ValueError('explicit G/node1 T/node2 and RX status version1 required')
            if data.count(b'[AUDIOCTRL] BOOT ')!=1 or data.count(b'[AUDIOPCM] BOOT ')!=1:
                raise ValueError('one selected PCM/control boot required')
            cycle=timed_restart_observation(data,node,m['pcm_format'],
                start_budget_version=m.get('pcm_start_budget_version',0),
                cold_control_version=m.get('pcm_cold_control_version',0),
                pending_start_version=m.get('pcm_pending_start_rx_version',0),native_custody_version=m.get('native_rx_custody_version',0),cycle_reject_version=m.get('pcm_cycle_tx_reject_version',0))
            if not cycle['observation_pass'] or not cycle['child_install']['observation_pass']:
                raise ValueError('complete timed lifecycle and child installation required')
            child=cycle['child_install']['records']['child'];archives=cycle['records']['CYCLE_NATIVE']
            if (not archives or any(n['parent']!=child['generation'] or n['native_epoch']!=child['epoch']
                    for n in archives)):
                raise ValueError('local parent and native ISO epoch archive mismatch')
            epoch=child['epoch'];handle=child['iob']
            status=rx_status_observation(data,1,epoch,handle);errors=rx_error_observation(data)
            if (not status['distribution_complete'] or not errors['pass'] or
                    errors['headers'][0]['generation']!=epoch or
                    errors['headers'][0]['seen']!=status['header']['errors']):
                raise ValueError('complete owned status/error metadata required')
            wire=re.findall(rb'^\[AUDIOCTRL\] SERVICE_CHANNEL_READY [^\r\n]* wire=([0-9a-f]{112}) map=([0-9a-f]{20})\r?$',data,re.M)
            if len(wire)!=data.count(b'[AUDIOCTRL] SERVICE_CHANNEL_READY ') or len(wire)!=1:
                raise ValueError('unique complete normal READY wire/map required')
            wires[side]=wire[0];counts=Counter(r['status']&0xbb3f for r in errors['rows'])
            bins={r['signature']:r['count'] for r in status['bins']}
            if any(count>bins.get(signature,0) for signature,count in counts.items()):
                raise ValueError('bounded raw samples exceed full signature distribution')
            samples[side]=errors['rows'];boards[side]=dict(parent=child['generation'],native_epoch=epoch,
                handle=handle,local_rx_epochs=[n['rx_epoch'] for n in archives],
                input_sha256=hashlib.sha256(data).hexdigest(),status=status,error_samples=errors)
        if wires['g']!=wires['t']:raise ValueError('same accepted normal wire and channel map required')
        identity=decode_wire(wires['g'][0].decode());groups={}
        for side in ('g','t'):
            groups[side]=defaultdict(list)
            for row in samples[side]:groups[side][row['event']].append(row)
        candidates=[dict(event=event,g_rows=groups['g'][event],t_rows=groups['t'][event],
                        actual_error_channel=None,physical_simultaneity_proven=False,
                        event_wrap_ambiguity_excluded=False)
                    for event in sorted(groups['g'].keys()&groups['t'].keys())]
        result.update(observation_pass=True,boards=boards,event_candidates=candidates,
            normal_wire_identity={k:identity[k] for k in ('set_id','group_id','instant','group_interval','event_interval','events')},
            ready_channel_map=wires['g'][1].decode(),
            bounded_sample_count=sum(map(len,samples.values())),
            total_error_descriptors=sum(b['status']['header']['errors'] for b in boards.values()))
    except (ValueError,KeyError,TypeError) as error:result['error']=str(error)
    return result


def _source_prefix_partition(job,post,flush,accepted,*,relay=False):
    """Exact same-owner task markers. Native publication is not RF success."""
    if post['mask']!=7 or job['result'] or flush['steps']!=3 or flush['error'] or not -(2**31)<=post['flush_result']<=0:
        raise ValueError('complete accepted source/flush prefix required for this partition')
    keys=('parent','generation','post','index','ticket')
    if any(post[k]!=job[k] or flush[k]!=job[k] for k in keys):
        raise ValueError('source/flush prefix identity changed')
    h,n,r=accepted['header'],accepted['native'],accepted['receipt']
    if ((h['parent'],h['generation'],h['ticket'])!=(job['parent'],job['generation'],job['ticket']) or
        (n['generation'],n['source_generation'],n['ticket'])!=(job['parent'],job['generation'],job['ticket']) or
        (r['parent'],r['stream'],r['ticket'])!=(job['parent'],job['generation'],job['ticket'])):
        raise ValueError('accepted native prefix is not this source SDU')
    points=[('due',job['due_us']),('generation_enter',post['generation_enter_us']),
        ('generated',job['generated_us']),('submit_enter',post['submit_enter_us']),
        ('public_submit_return',post['submitted_us']),('flush_enter',post['flush_enter_us']),
        ('session_refresh_return',flush['backend_us']),('SDU_receipt_before',r['before_us']),
        ('SDU_receipt_after',r['after_us']),('native_published',n['published_us']),
        ('native_caller_return_marker',h['finished_us']),('pre_RX_TX_return',flush['tx_us']),
        ('BODY_RX_service_return',flush['rx_us']),('flush_return',post['flush_return_us']),
        ('Host_return',job['host_exit_us'])]
    if relay:
        points.insert(1,('producer_enter',job['producer_enter_us']))
        at=next(i for i,(name,_) in enumerate(points) if name=='flush_enter')
        points[at:at]=[('producer_exit',job['producer_exit_us']),('Host_enter',job['host_enter_us'])]
    values=[v for _,v in points]
    if any(type(v) is not int or not 0<v<2**64 for v in values) or values!=sorted(values):
        raise ValueError('source/native/flush clocks are missing or out of order')
    if not relay and not 0<job['host_enter_us']<=post['generation_enter_us']:
        raise ValueError('source not inside its owning Host callback')
    spans={a+'->'+b:y-x for (a,x),(b,y) in zip(points,points[1:])}
    if sum(spans.values())!=job['host_exit_us']-job['due_us']:raise ValueError('source partition does not balance')
    due=job['due_us']
    return dict(points=dict(points),partition_us=spans,
        due_to_native_publication_us=n['published_us']-due,
        due_to_native_caller_return_us=h['finished_us']-due,
        due_to_pre_RX_TX_return_us=flush['tx_us']-due,
        due_to_BODY_RX_service_return_us=flush['rx_us']-due,
        due_to_Host_return_us=job['host_exit_us']-due,
        native_return_to_Host_return_us=job['host_exit_us']-h['finished_us'],
        BODY_RX_service_to_Host_return_us=job['host_exit_us']-flush['rx_us'],
        native_publication_to_conditional_cutoff_us=r['cutoff_us']-n['published_us'],
        publication_is_air_result=False,service_return_is_same_RX_SDU_proof=False)


def source_prefix_review(data,manifest,parent):
    """BODY v1 two-stream receipts, last-stream prefixes and unchanged legacy views.

    No firmware/quality changes. Prefix clocks do not establish full-stream
    execution bounds, physical clock error, r1, or opposite-direction SDU identity.
    """
    from pcm_profile import periodic_body_profile
    from body_restart_evidence import observation as body_observation
    from service_timing_evidence import tx_accept_prefix_observation
    from wake_budget_evidence import rows,source_job_observation,post_phase_observation,source_flush_observation
    result=dict(owner_semantics_version=2,observation_pass=False,full_acceptance=False,
        physical_bound_verified=False,quality_pass=False,per_frame_RX_attribution_proven=False)
    try:
        if type(parent) is not int or not 0<parent<2**32:raise ValueError('explicit parent required')
        if data.count(b'[AUDIOPCM] BOOT ')!=1 or data.count(b'[AUDIOCTRL] BOOT ')!=1:
            raise ValueError('one already selected boot required')
        profile=periodic_body_profile(manifest);node=manifest.get('control_node')
        relay=profile['relay_source_version']
        if relay:result['owner_semantics_version']=3
        if (profile.get('body_restart_version')!=1 or profile.get('source_flush_version')!=1 or
            profile.get('accept_frontier_version')!=1 or type(node) is not int or node not in (1,2)):
            raise ValueError('explicit retained BODY source/flush/accepted-prefix build required')
        lifecycle=body_observation(data,manifest,node)
        if not lifecycle['observation_pass']:raise ValueError('completed real BODY owner/STOP receipts required')
        windows=lifecycle['timing']['records']['CYCLE_TIME'];sources=lifecycle['timing']['records']['CYCLE_SOURCE']
        if any(w['parent']!=parent for w in windows):raise ValueError('parent does not own completed streams')
        window,source=windows[-1],sources[-1];stream=window['generation']
        def one(tag,fields):
            rs=rows(data,tag,fields)
            if len(rs)!=1:raise ValueError('unique '+tag+' required')
            if any(type(rs[0][k]) is not int or not 0<=rs[0][k]<2**(64 if k.endswith('_us') else 32) for k in fields.split()):
                raise ValueError('bounded nonnegative '+tag+' metadata required')
            return rs[0]
        fields='slot parent generation index ticket post due_us generated_us host_enter_us host_exit_us valid result irq'
        jobs=rows(data,'SOURCE_JOB_SAMPLE',fields)
        relay_owner=None
        if relay:
            from relay_source_evidence import producers
            jobs,relay_owner=producers(data,parent,stream,jobs)
        posts=rows(data,'SOURCE_POST_SAMPLE','version slot parent generation post index ticket mask generation_enter_us submit_enter_us submitted_us flush_enter_us flush_return_us flush_result irq')
        flushes=rows(data,'SOURCE_FLUSH_SAMPLE','version slot parent generation post index ticket steps error backend_us tx_us rx_us irq')
        scope=one('SOURCE_JOB_SCOPE','result version parent generation budget_us marks completed overrun rejected clock_errors samples saturated setup_result max_job_us max_callback_us capacity irq')
        total=one('SOURCE_TIMING','attempts irq');end=one('END','submitted rejected irq')
        post_scope=one('SOURCE_POST_SCOPE','version parent generation attempts submit_returns flush_returns invalid max_generation_us max_submit_us max_before_flush_us max_flush_us irq')
        flush_scope=one('SOURCE_FLUSH_SCOPE','version parent generation completed profiled partial invalid samples capacity omitted max_backend_us max_tx_us max_rx_us max_tail_us extra_clocks irq')
        phase=one('SOURCE_PHASE_BUDGET','generation source_generation valid source_job_us handoff_us due_us source_end_us rx_ready_us collection_slack_us receive_slack_us irq')
        zero=('result','rejected','clock_errors','saturated','setup_result','irq')
        if (scope['version']!=profile['source_job_version'] or scope['parent']!=parent or scope['generation']!=stream or scope['budget_us']!=3000 or
            any(scope[k] for k in zero) or scope['capacity']!=4 or scope['samples']!=min(4,scope['completed']) or
            not 0<=scope['overrun']<=scope['completed'] or scope['marks']!=scope['completed'] or
            not 0<scope['completed']==source['generated'] or total['irq'] or end['irq'] or
            total['attempts']!=sum(x['generated'] for x in sources) or total['attempts']!=end['submitted']+end['rejected']):
            raise ValueError('last-stream source counts versus cumulative receipts mismatch')
        cycles=lifecycle['legacy']['cycles'];previous=cycles[-2]
        last_accepted=cycles[-1]['submitted']-previous['submitted']
        last_rejected=cycles[-1]['rejected']-previous['rejected']
        if last_accepted<0 or last_rejected<0 or last_accepted+last_rejected!=source['generated']:
            raise ValueError('current source API counter deltas do not close')
        if (post_scope['version']!=1 or flush_scope['version']!=1 or
            any(q['parent']!=parent or q['generation']!=stream or q['irq'] or q['invalid'] for q in (post_scope,flush_scope)) or
            post_scope['attempts']!=scope['completed'] or
            not 0<=post_scope['flush_returns']<=post_scope['submit_returns']<=scope['completed'] or
            post_scope['submit_returns']<last_accepted or flush_scope['completed']!=scope['completed'] or
            flush_scope['profiled']+flush_scope['partial']!=scope['completed'] or flush_scope['samples']!=scope['samples'] or
            flush_scope.get('scope')!='same-source-flush-wall-not-CPU' or flush_scope['capacity']!=4 or flush_scope['extra_clocks']!=3 or flush_scope['omitted']!=scope['completed']-scope['samples'] or
            flush_scope.get('pre_tx_ingress',0)!=profile['pre_tx_ingress_version']):
            raise ValueError('source post/flush ledger scope mismatch')
        if (phase['generation']!=parent or phase['source_generation']!=stream or phase['valid']!=1 or phase['irq'] or
            phase['source_job_us']!=scope['budget_us'] or phase['handoff_us']!=500 or
            phase['source_end_us']!=phase['due_us']+phase['source_job_us'] or
            phase['rx_ready_us']!=phase['source_end_us']+phase['handoff_us']):
            raise ValueError('original conditional source phase contract required')
        if any(len(q)!=scope['samples'] or [x['slot'] for x in q]!=list(range(scope['samples'])) for q in (jobs,posts,flushes)):
            raise ValueError('complete unique ordered bounded prefix rows required')
        accepted=tx_accept_prefix_observation(data,parent,stream,1)
        if not accepted['observation_pass']:raise ValueError('same-owner native acceptance metadata required')
        by_ticket={a['ticket']:a for a in accepted['records']};joined=[];unmatched=[]
        previous_job=None
        for j,p,f in zip(jobs,posts,flushes):
            if (j['parent']!=parent or j['generation']!=stream or j['valid']!=1 or
                any(x['irq'] for x in (j,p,f)) or p['version']!=1 or f['version']!=1 or
                any(type(j[k]) is not int or not 0<=j[k]<2**32 for k in ('slot','parent','generation','post','index','ticket','valid')) or
                not -(2**31)<=j['result']<=0 or (not j['ticket'] if j['result']==0 else j['ticket']!=0) or
                not window['request_us']<=j['producer_enter_us' if relay else 'host_enter_us']<=j['generated_us']<=j['host_exit_us']<=window['end_us'] or
                not source['first_index']<=j['index']<=source['last_index'] or
                not source['first_us']<=j['generated_us']<=source['last_us'] or
                j['due_us']!=phase['due_us']+(j['index']-source['first_index'])*window['period_us']):
                raise ValueError('source prefix is outside the real current stream/axis')
            if j['slot']==0 and (j['index']!=source['first_index'] or j['generated_us']!=source['first_us']):
                raise ValueError('first source prefix is not the actual first source frame')
            if previous_job and not (previous_job['post']<j['post'] and previous_job['index']<j['index'] and previous_job['host_exit_us']<=j['host_enter_us']):
                raise ValueError('source posts/indices must advance without callback overlap')
            previous_job=j
            a=by_ticket.get(j['ticket']) if j['result']==0 else None
            if a is None:
                unmatched.append(dict(source=j,post=p,flush=f,reason='NATIVE_ACCEPTANCE_NOT_IN_BOUNDED_PREFIX'));continue
            partition=_source_prefix_partition(j,p,f,a,relay=bool(relay))
            post_parts=(j['generated_us']-p['generation_enter_us'],p['submitted_us']-p['submit_enter_us'],p['flush_enter_us']-p['submitted_us'],p['flush_return_us']-p['flush_enter_us'])
            flush_points=(p['flush_enter_us'],f['backend_us'],f['tx_us'],f['rx_us'],p['flush_return_us'])
            flush_parts=[b-a for a,b in zip(flush_points,flush_points[1:])]
            if any(v>post_scope[k] for v,k in zip(post_parts,('max_generation_us','max_submit_us','max_before_flush_us','max_flush_us'))) or any(v>flush_scope[k] for v,k in zip(flush_parts,('max_backend_us','max_tx_us','max_rx_us','max_tail_us'))):
                raise ValueError('preserved post/flush maxima contradict prefix')
            if (partition['due_to_Host_return_us']>scope['max_job_us'] or
                j['host_exit_us']-j['host_enter_us']>scope['max_callback_us']):raise ValueError('prefix exceeds preserved job maximum')
            joined.append(dict(source=j,post=p,flush=f,accepted=a,**partition))
        if scope['overrun']<sum(p['due_to_Host_return_us']>scope['budget_us'] for p in joined) or (scope['max_job_us']>scope['budget_us'])!=(scope['overrun']>0):
            raise ValueError('preserved whole-Host overrun count contradicts prefix')
        result.update(observation_pass=not unmatched,parent=parent,current_stream=stream,lifecycle_windows=windows,
            current_source=source,current_API_counts=dict(accepted=last_accepted,rejected=last_rejected),
            preserved_job_scope=scope,preserved_post_scope=post_scope,preserved_flush_scope=flush_scope,
            conditional_phase=phase,prefixes=joined,unmatched_sources=unmatched,all_jobs_profiled=flush_scope['profiled']==scope['completed'],
            unused_native_prefix_tickets=sorted(set(by_ticket)-{j['source']['ticket'] for j in joined}),
            all_bounded_sources_joined=len(joined)==len(jobs),
            legacy_single_stream=dict(jobs=source_job_observation(data,parent,stream),
                post=post_phase_observation(data,parent,stream),
                flush=source_flush_observation(data,parent,stream,1,pre_tx_ingress=profile['pre_tx_ingress_version'])),
            scope='last stream counts and first4 source attempts joined by parent/source generation/ticket/post to first4 native accepts; no whole-stream time distribution, CPU/IRQ separation, physical clock bound, RX-SDU attribution or quality verdict')
        if relay:
            result.update(owner_semantics_version=3,relay_owner=relay_owner,
                relay_jobs=source_job_observation(data,parent,stream,relay_version=relay,
                    accounting_version=manifest.get('pcm_source_accounting_version',0)))
    except (ValueError,TypeError,KeyError,IndexError) as error:result['error']=str(error)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('uart',type=Path);p.add_argument('--build',type=Path,required=True);p.add_argument('--parent',type=int,required=True)
    p.add_argument('--source-prefix-budget',action='store_true',help='independent retained BODY source/native/Host-prefix partition; preserves legacy and all quality failures')
    p.add_argument('--core-origin',action='store_true',help='first retained core setter and FAULT operation semantics only;never infer STOP timeout from public op alone')
    p.add_argument('--peer-uart',type=Path,help='optional selected T UART for bounded native error candidates; primary must be G')
    p.add_argument('--peer-build',type=Path,help='paired T build, requires --peer-uart')
    a=p.parse_args()
    if a.source_prefix_budget and (a.peer_uart or a.peer_build):p.error('source prefix budget is local-clock only, no peer join')
    if a.core_origin and (a.source_prefix_budget or a.peer_uart or a.peer_build):p.error('core origin is a separate local read-only classification')
    if bool(a.peer_uart)!=bool(a.peer_build):p.error('--peer-uart and --peer-build must be paired')
    try:
        data=a.uart.read_bytes()
        if data.count(b'[AUDIOPCM] BOOT ')!=1 or data.count(b'[AUDIOCTRL] BOOT ')!=1:
            raise ValueError('input must contain exactly one already selected endpoint boot')
        metadata=json.loads((a.build/'manifest.json').read_text())
        if a.core_origin:
            from fault_origin_evidence import classify
            version=metadata.get('pcm_core_fault_diag_version',0)
            if type(version) is not int or version!=1:raise ValueError('explicit core fault diagnostic1 build required')
            result=classify(data,a.parent,version)
        else:result=(source_prefix_review if a.source_prefix_budget else review)(data,metadata,a.parent)
        if a.peer_uart:
            pair=native_error_pair_review(data,json.loads((a.build/'manifest.json').read_text()),
                a.peer_uart.read_bytes(),json.loads((a.peer_build/'manifest.json').read_text()))
            result['native_error_pair']=pair;result['observation_pass'] &= pair['observation_pass']
    except (OSError,ValueError,TypeError,KeyError) as e:
        result=dict(observation_pass=False,error=str(e),full_acceptance=False)
    print(json.dumps(result,indent=2));return 0 if result['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
