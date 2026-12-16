#!/usr/bin/env python3
"""Coherent, bounded snapshots of the authorized periodic PCM candidate.

Checks two signed application witnesses before briefly halting one CPU to read
fixed SRAM fields and resume it. No flash, reset, firmware calls or pointer
traversal. These witnesses are narrower than a full application readback.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[2]
GDB=ROOT/'src/tools/bin/compiler/riscv/cc_riscv32_musl_105/cc_riscv32_musl/bin/riscv32-linux-musl-gdb'
HS=ROOT.parent/'hs-openocd/output/openocd-linux-x64'
AUDIO_PAIR=('23121301','23121305')
COUPLER_PAIR=('23121301','23121309')
APPLICATION_BASE=0x230000
# These two build-specific ranges were distinct in the signed image headers
# used on the audio boards. Compare the same offsets in the build and XIP.
IMAGE_WITNESS_OFFSETS=(0x128,0x280)
IMAGE_WITNESS_SIZE=32
QUIET={
    'tx_active':"'ws63_native_tx.c'::path.active",
    'tx_preparing':"'ws63_native_tx.c'::path.preparing",
    'tx_reserved_pd':"'ws63_native_tx.c'::path.stats.reserved_txpd",
    'tx_reserved_buf':"'ws63_native_tx.c'::path.stats.reserved_buffers",
    'rx_link0':"'ws63_native_iob.c'::links[0].active",
    'rx_link1':"'ws63_native_iob.c'::links[1].active",
    'rx_used':"'ws63_native_iob.c'::custody.used",
    'rx_borrowed':"'ws63_native_iob.c'::custody.borrowed",
    'channel_ready':"'audio_service_session.c'::channel.ready",
    'channel_closing':"'audio_service_session.c'::channel.closing",
    'channel_working':"'audio_service_session.c'::channel.working",
    'channel_tx_open':"'audio_service_session.c'::channel.tx_open",
    'periodic_initialized':"'audio_service_session.c'::channel.rx.initialized",
}
_FROZEN="'audio_pcm_endpoint.c'::retired_reports."
FAULT_PUBLIC={
    'retired_used':_FROZEN+'used','retired_dropped':_FROZEN+'dropped',
    'frozen_parent':_FROZEN+'slots[0].endpoint.parent_generation',
    'frozen_session':_FROZEN+'slots[0].endpoint.session',
    'frozen_node':_FROZEN+'slots[0].endpoint.node',
    'frozen_source_generation':_FROZEN+'slots[0].endpoint.source_run.generation',
    'frozen_capture_us':_FROZEN+'slots[0].captured',
    **{'frozen_'+k:_FROZEN+'slots[0].stats.'+k for k in
       ('submitted','tx_completed','tx_unconfirmed','tx_expired','tx_cancelled','tx_failed','tx_used','rx_used','credits')},
}
CRYPTO_WORKER={
    'worker_tid':"'ws63_native_crypto_worker.c'::worker.tid",
    **{'worker_'+k:"'ws63_native_crypto_worker.c'::stats."+k for k in
       ('serial','allocated','deleted','already_gone','freed','pending','faults')},
}


SOURCE_STATS=('parent','generation','budget_us','marks','completed','overrun','rejected','clock_errors','samples','saturated',
    'setup_result','max_job_us','max_callback_us','phase_attempts','phase_submitted','phase_flushed','phase_invalid',
    'max_generation_us','max_submit_us','max_before_flush_us','max_flush_us')
SOURCE_SAMPLE=('due_us','generated_us','host_enter_us','host_exit_us','parent','generation','index','ticket','post','valid','result',
    'generation_enter_us','submit_enter_us','submitted_us','flush_enter_us','flush_return_us','phase_mask','flush_result')
RX_FIRST=('used','valid','reason','begin_us','end_us','status_before','status_after')
RX_FIRST_OWNER=('counter','generation','epoch','handle','event','length','index')
SIGNED_FIELDS={'endpoint_fault','source_setup_result'}|{f'source_post{i}_{k}' for i in range(4) for k in ('result','flush_result')}


TASK_SERVICE=('entry','post_tx','gated','deferred','dispatch_runs','errors','reentry','running','saturated')
CONTROL_READY=('ready_gated','ready_empty','ready_future','ready_due','ready_fallback','ready_errors')


def r1_epoch_fields():
    """Existing last assembler, not the parent-lifetime UART failure prefix."""
    c="'audio_service_session.c'::channel."
    result={'r1_'+k:c+v for k,v in (
        ('parent','generation'),('stream','stream_generation'),('epoch','rx_epoch'),
        ('rx_stream','rx.stream.generation'),('failures','rx.timing.failures'),
        ('samples','rx.timing.failure_samples'),('overflow','rx.timing.failure_overflow'),
        ('saturated','rx.timing.failure_saturated'),('max_sdu','rx.max_sdu'),('max_pdu','rx.max_pdu'))}
    for i in range(4):
        for k in ('group','delivery','deadline','observed','length','kind','status'):
            result[f'failure{i}_{k}']=c+f'rx.timing.failure[{i}].'+k
    return result


def r1_epoch_observation(v,owned_quiet):
    """Do not label these retained local decisions as RF loss or calibrated r1."""
    checks={};records=[]
    names=r1_epoch_fields()
    checks['typed_complete']=all(type(v.get(k)) is int and 0<=v[k]<2**64 for k in names)
    if checks['typed_complete']:
        n=v['r1_samples']
        checks['retired_current_owner']=owned_quiet is True and 0<v['r1_parent']<2**32 and \
            0<v['r1_stream']==v['r1_rx_stream']<2**32 and 0<v['r1_epoch']<2**32
        checks['actual_assembler_capacity']=0<v['r1_max_sdu']<2**16 and 0<v['r1_max_pdu']<2**16
        checks['prefix_accounted']=v['r1_saturated']==0 and 0<=n<=4 and \
            v['r1_failures']<2**32 and v['r1_overflow']<2**32 and \
            v['r1_samples']==min(v['r1_failures'],4) and v['r1_overflow']==v['r1_failures']-n
        for i in range(min(n,4)):
            r={k:v[f'failure{i}_{k}'] for k in ('group','delivery','deadline','observed','length','kind','status')}
            r['slot']=i
            checks[f'failure_{i}_decision']=r['kind'] in (1,2,3,4) and 0<r['delivery']<r['deadline']<2**64 and \
                r['observed']>=r['delivery'] and r['length']<=v['r1_max_sdu'] and r['status'] in (0,1,2)
            r['local_target_deviation_us']=r['observed']-r['delivery']
            r['local_deadline_remaining_us']=r['deadline']-r['observed']
            records.append(r)
        checks['unused_zero']=all(v[f'failure{i}_{k}']==0 for i in range(min(n,4),4)
            for k in ('group','delivery','deadline','observed','length','kind','status'))
    return dict(checks=checks,records=records,observation_pass=bool(checks) and all(checks.values()),
        scope='Last retained assembler epoch only; local software timing decisions, not exact physical r1, RF loss, same-packet proof or complete parent history',
        full_acceptance=False)


def fields(periodic,early=False,post=False,task=False,control=False,*,control_revision=1,fault_public=False,crypto_worker=False,r1_epoch=False):
    if type(fault_public) is not bool or fault_public and periodic:raise ValueError('frozen public stats require resource-only capture')
    if type(crypto_worker) is not bool or crypto_worker and periodic:raise ValueError('retired crypto worker identity requires resource-only capture')
    if type(control_revision) is not int or control_revision not in (1,2):raise ValueError('typed BODY control layout revision required')
    if type(r1_epoch) is not bool or r1_epoch and periodic:raise ValueError('retained R1 epoch requires resource-only capture')
    result=dict(QUIET)
    if crypto_worker:result.update(CRYPTO_WORKER)
    if r1_epoch:result.update(r1_epoch_fields())
    if not periodic:return dict(result,**FAULT_PUBLIC) if fault_public else result
    channel="'audio_service_session.c'::channel."
    if task:
        for k in TASK_SERVICE:
            result['task_service_'+k]=channel+'body_task_service.'+({'entry':'calls[0]','post_tx':'calls[1]'}.get(k,k))
        if control:
            result['task_service_after_llcp']=channel+'body_task_service.calls[2]'
            result['task_service_after_auth']=channel+'body_task_service.calls[3]'
            if control_revision==2:
                for k in CONTROL_READY:result['task_service_'+k]=channel+'body_task_service.'+k
        for k in ('checks','runs','deferred','delivered','late','incomplete','errors'):
            result['task_due_'+k]=channel+'due_priority.'+k
        for k in ('calls','runs','delivered','busy','state','stale','context','errors','first_generation','last_generation','max_us'):
            result['task_public_'+k]="'ws63_platform.c'::instance.stats.rx_task_"+k
    if post:
        for k in SOURCE_STATS:result['source_'+k]="'ws63_native_work.c'::source_jobs.stats."+k
        for k in ('marked','running'):result['source_'+k]="'ws63_native_work.c'::source_jobs."+k
        for k,expr in (('parent','generation'),('stream','stream_generation'),('epoch','native.epoch')):
            result['source_channel_'+k]=channel+expr
        for i in range(4):
            for k in SOURCE_SAMPLE:result[f'source_post{i}_{k}']=f"'ws63_native_work.c'::source_jobs.sample[{i}]."+k
        for k in RX_FIRST:result['rx_first_'+k]="'ws63_pcm_layout.c'::rx_envelope."+k
        for k in RX_FIRST_OWNER:result['rx_first_'+k]="'ws63_pcm_layout.c'::rx_envelope.meta.layout."+k
    if early:
        for k in ('checks','runs','gated','errors','saturated'):
            result['rx_entry_'+k]=channel+'rx_entry.'+k
    endpoint="'audio_pcm_endpoint.c'::retired_reports.slots[0].endpoint."
    for k in ('rx_seen','rx_pushed','rx_push_failed','invalid_media_rx','stale_media_rx','prestart_rx','rx_sync_dropped'):
        result[k]=channel+k
    for k in ('accepted','delivered','expired','cancelled','invalid','overflow'):
        result['rx_total_'+k]=channel+'rx_totals.'+k
    for k in ('push_attempts','push_accepted','push_late','push_invalid','push_other','dispatches','dispatch_valid','dispatch_late','dispatch_invalid','dispatch_incomplete'):
        result['rx_cause_'+k]=channel+'rx_totals.causes.'+k
    result['retired_used']="'audio_pcm_endpoint.c'::retired_reports.used"
    result['retired_dropped']="'audio_pcm_endpoint.c'::retired_reports.dropped"
    for k in ('submitted','received','consumed','fault','bad','duplicates','zero','bad_rx','bad_consume','origin'):
        result['endpoint_'+k]=endpoint+k
    for k in ('first_us','last_us','stop_observed_us','generated','stop_kind'):
        result['source_'+k]=endpoint+'source_run.'+k
    for i in range(4):
        for k in ('group','delivery','deadline','observed','kind','status'):
            result[f'failure{i}_{k}']=channel+f'rx.timing.failure[{i}].'+k
        for k in ('captured','generation','frame','crc','sequence','length'):
            result[f'callback{i}_{k}']=endpoint+f'samples[{i}].'+k
    for i in range(2):
        prefix=f"'ws63_pcm_layout.c'::samples[{i}]."
        for k in ('counter','generation','ticket','epoch','handle','index','buffer_offset','pd_buffer_offset','raw_length','length','status','control','event'):
            result[f'body{i}_{k}']=prefix+'meta.'+k
        for k in ('captured','extent','data'):result[f'body{i}_{k}']=prefix+k
    for k in ('used','valid','installed','reason','pd','sed'):
        result['envelope_'+k]="'ws63_pcm_layout.c'::envelope."+('pd[1]' if k=='pd' else k)
    for k in ('counter','generation','source_generation','ticket','block','stride','original','offset','capacity','pd','sed','length','role'):
        result['envelope_meta_'+k]="'ws63_pcm_layout.c'::envelope.meta."+k
    return result


def locations(text,names):
    numbers=[int(x,0) for x in re.findall(r'^\$\d+ = (0x[0-9a-f]+|\d+)$',text,re.M)]
    if len(numbers)!=2*len(names):raise ValueError('exact DWARF address/size pairs required')
    result={k:{'address':numbers[2*i],'size':numbers[2*i+1]} for i,k in enumerate(names)}
    for row in result.values():
        a,n=row['address'],row['size']
        if n not in (1,2,4,8,28,196,648) or not any(lo<=a and a+n<=hi for lo,hi in ((0x180000,0x200000),(0xa00000,0xa80000))):
            raise ValueError('field outside the fixed SRAM/size whitelist')
    return result


def observations(text,layout):
    values={};arrays={}
    for key,raw in re.findall(r'^SNAPSHOT_(\w+)=(.*)$',text,re.M):
        if key=='RESUMED':continue
        if key not in layout or key in values or key in arrays:raise ValueError('unknown/duplicate snapshot field')
        blob=bytes(int(x,0) for x in raw.split())
        if len(blob)!=layout[key]['size']:raise ValueError('truncated field')
        if len(blob)>8:arrays[key]=blob.hex()
        else:values[key]=int.from_bytes(blob,'little',signed=key in SIGNED_FIELDS)
    if set(values)|set(arrays)!=set(layout):raise ValueError('missing field')
    return values,arrays


def image_witnesses(image):
    if len(image)<IMAGE_WITNESS_OFFSETS[-1]+IMAGE_WITNESS_SIZE:
        raise ValueError('signed application is too short for image witnesses')
    return {APPLICATION_BASE+offset:image[offset:offset+IMAGE_WITNESS_SIZE]
            for offset in IMAGE_WITNESS_OFFSETS}


def image_witness_commands(witnesses):
    commands=[
        'proc snapshot_check_image {address expected} {',
        '    set actual [read_memory $address 8 [llength $expected]]',
        '    echo IMAGE_WITNESS_$address=$actual',
        '    if {[llength $actual] != [llength $expected]} { return 0 }',
        '    foreach a $actual b $expected { if {$a != $b} { return 0 } }',
        '    return 1',
        '}',
        'targets WS63.cpu',
        'poll',
        'poll off',
        'if {[WS63.cpu curstate] ne "running"} { error "target was not running" }',
        'targets WS63.ap1',
        'set image_matches 1',
    ]
    for address,expected in witnesses.items():
        values=' '.join(map(str,expected))
        commands.append(f'if {{![snapshot_check_image {address:#x} {{{values}}}]}} {{ set image_matches 0 }}')
    commands.extend(['if {!$image_matches} { error "signed application witness mismatch" }',
                     'targets WS63.cpu'])
    return commands


def image_witness_result(text,witnesses):
    captured=re.findall(r'^IMAGE_WITNESS_(0x[0-9a-f]+)=(.*)$',text,re.M)
    records=[]
    for address,expected in witnesses.items():
        rows=[raw for label,raw in captured if int(label,16)==address]
        actual=None
        if len(rows)==1:
            try:actual=bytes(int(value,0) for value in rows[0].split())
            except ValueError:pass
        records.append(dict(address=address,expected=expected.hex(),actual=actual.hex() if actual is not None else None,
                            match=actual==expected))
    return dict(matches=len(captured)==len(witnesses) and all(row['match'] for row in records),records=records)


def quiet(values):
    return all(k in values and values[k]==0 for k in QUIET)


def frozen_outcomes(v,owned_quiet):
    """One frozen public ledger. Owner association and per-ticket mapping remain caller proofs."""
    checks=dict(fields=all(type(v.get(k)) is int and 0<=v[k]<2**64 for k in FAULT_PUBLIC),
        owned_quiet=owned_quiet is True,one_snapshot=False,owner=False,partition=False,pools=False)
    if checks['fields']:
        checks['one_snapshot']=v['retired_used']==1 and v['retired_dropped']==0
        checks['owner']=all(0<v[k]<2**32 for k in ('frozen_parent','frozen_session','frozen_source_generation')) and v['frozen_node'] in (1,2) and v['frozen_capture_us']>0
        checks['partition']=v['frozen_submitted']==sum(v['frozen_'+k] for k in ('tx_completed','tx_unconfirmed','tx_expired','tx_cancelled','tx_failed'))
        checks['pools']=v['frozen_tx_used']==v['frozen_rx_used']==0 and v['frozen_credits']==2
    return dict(checks=checks,observation_pass=all(checks.values()),
        owner={k:v.get('frozen_'+k) for k in ('parent','session','node','source_generation','capture_us')},
        scope='one frozen public completion partition; match owner/capture to original UART separately',
        per_ticket_native_mapping_proven=False,formal_RX_proven=False,air_success_proven=False,full_acceptance=False)


def frozen_report_available(values):
    # Normal cold output clears the snapshot slot. Those zero bytes are NOT
    # evidence of zero application delivery; use the emitted UART report.
    return values.get('retired_used')==1 and values.get('retired_dropped')==0


def task_service_observation(v,quiet_snapshot,control=False,*,control_revision=1):
    if type(control) is not bool:raise ValueError('typed BODY control-service selection required')
    keys={k for k in fields(True,task=True,control=control,control_revision=control_revision) if k.startswith('task_')}
    checks=dict(fields=all(k in v and type(v[k]) is int and v[k]>=0 for k in keys),
        owned_quiet=quiet_snapshot is True,settled=False,entry_and_post_exercised=False,public_accounted=False)
    if checks['fields']:
        checks['settled']=all(v['task_service_'+k]==0 for k in ('running','saturated','errors','reentry')) and all(
            v['task_public_'+k]==0 for k in ('stale','context','errors')) and v['task_due_errors']==0
        checks['entry_and_post_exercised']=v['task_service_entry']>0 and v['task_service_post_tx']>0
        checks['public_accounted']=(v['task_public_calls']==sum(v['task_public_'+k] for k in ('runs','busy','state','stale','context','errors')) and
            v['task_public_delivered']<=12*v['task_public_runs'])
        if control:
            checks['control_checkpoints_exercised']=v['task_service_after_llcp']>0 and v['task_service_after_auth']>0
            checks['service_calls_accounted']=sum(v['task_service_'+k] for k in ('entry','post_tx','after_llcp','after_auth'))==sum(
                v['task_service_'+k] for k in ('gated','deferred','dispatch_runs'))
            if control_revision==2:
                checks['readiness_partition']=(sum(v['task_service_'+k] for k in CONTROL_READY)==
                    v['task_service_after_llcp']+v['task_service_after_auth'] and not v['task_service_ready_errors'] and
                    v['task_service_ready_gated']<=v['task_service_gated'] and
                    v['task_service_ready_empty']+v['task_service_ready_future']<=v['task_service_deferred'] and
                    v['task_service_ready_due']+v['task_service_ready_fallback']<=v['task_due_checks'])
    return dict(version=control_revision if control else 1,checks=checks,observation_pass=all(checks.values()),
        scope='retired owner/core-lifetime operation counters, not SDU delivery, CPU time, RF or latency acceptance',full_acceptance=False)


def source_phase_observation(v,quiet_snapshot):
    """Value records after retirement, never fabricated UART or a PCM verdict."""
    errors=[];samples=[]
    required={k for k in fields(True,post=True) if k.startswith('source_')}
    if not required<=set(v):errors.append('missing selected source fields')
    elif any(type(v[k]) is not int for k in required):errors.append('non-integer source values')
    if type(quiet_snapshot) is not bool or not quiet_snapshot:errors.append('owned resources not coherently quiet')
    if not errors:
        if (v['source_marked']!=0 or v['source_saturated'] or v['source_clock_errors'] or v['source_setup_result'] or
            v['source_phase_invalid'] or not 0<v['source_samples']<=4 or v['source_completed']!=v['source_marks'] or
            not 0<v['source_parent']==v['source_channel_parent'] or
            not 0<v['source_generation']==v['source_channel_stream'] or not v['source_channel_epoch']):
            errors.append('unsettled, invalid or wrong-owner source records')
        if not 0<=v['source_phase_flushed']<=v['source_phase_submitted']<=v['source_phase_attempts']==v['source_marks']:
            errors.append('source phase counters do not partition attempts')
        for i in range(min(v['source_samples'],4)):
            p={k:v[f'source_post{i}_{k}'] for k in SOURCE_SAMPLE}
            order=[p[k] for k in ('host_enter_us','generation_enter_us','generated_us','submit_enter_us','submitted_us','flush_enter_us','flush_return_us','host_exit_us')]
            valid=(p['valid']==1 and p['phase_mask']==7 and p['parent']==v['source_parent'] and
                p['generation']==v['source_generation'] and 0<p['post'] and p['result']<=0 and p['flush_result']<=0 and
                order[0]>0 and all(a<=b for a,b in zip(order,order[1:])))
            if not valid:errors.append(f'incomplete/unordered source post{i}')
            partitions=dict(zip(('control_prefix_us','generation_us','prepare_submit_us','submit_us','before_flush_us','flush_us','after_flush_us'),
                (b-a for a,b in zip(order,order[1:])))) if valid else None
            samples.append(dict(slot=i,record=p,complete=valid,partitions=partitions))
    return dict(version=1,scope='actual fixed source-post RAM values, bounded conditional local wall-clock intervals including IRQ/preemption/probe; not UART, CPU time, WCET or E2E',
        complete=not errors,errors=errors,stats={k:v.get('source_'+k) for k in SOURCE_STATS},
        samples=samples,full_acceptance=False,physical_bound_verified=False)


def first_rx_source_relation(v,phase):
    """Same-board nested intervals, not source-TX/RX SDU equivalence."""
    names=['rx_first_'+k for k in RX_FIRST+RX_FIRST_OWNER]+['body1_captured']+['body1_'+k for k in RX_FIRST_OWNER]
    checks=dict(fields=all(k in v and type(v[k]) is int for k in names),source=phase.get('complete') is True,
        checked_RX=False,identity=False,time=False)
    matches=[]
    if checks['fields']:
        checks['checked_RX']=(v['rx_first_used']==v['rx_first_valid']==v['body1_captured']==1 and
            v['rx_first_reason']==0 and v['rx_first_status_before']==v['rx_first_status_after'])
        checks['identity']=all(v['rx_first_'+k]==v['body1_'+k] for k in RX_FIRST_OWNER)
        begin,end=v['rx_first_begin_us'],v['rx_first_end_us']
        checks['time']=0<begin<=end<2**64
        if all(checks.values()):
            keys=('host_enter_us','generation_enter_us','generated_us','submit_enter_us','submitted_us','flush_enter_us','flush_return_us','host_exit_us')
            labels=('control_prefix','generation','prepare_submit','submit','before_flush','flush','after_flush')
            for s in phase['samples']:
                p=s['record']
                if p['host_enter_us']<=begin<=end<=p['host_exit_us']:
                    segments=[name for name,a,b in zip(labels,(p[k] for k in keys),(p[k] for k in keys[1:])) if a<=begin<=end<=b]
                    matches.append(dict(slot=s['slot'],post=p['post'],local_TX_index=p['index'],local_TX_ticket=p['ticket'],contained_in=segments))
    return dict(scope='same local clock: first checked native RX copy before FIFO publish versus sampled whole Host source post; opposite directions, no one-way latency/air result',
        checks=checks,observation_pass=all(checks.values()),matches=matches,mapped_to_sampled_post=bool(matches),
        full_acceptance=False,physical_bound_verified=False)


def source_slot_observation(values):
    """This SDK's single static source owner; IDs are not live allocations."""
    keys=('source_owner_id','source_slot_serial','source_slot_borrows')
    typed=all(type(values.get(k)) is int and 0<=values[k]<2**32 for k in keys)
    registered=typed and values['source_owner_id']==values['source_slot_serial'] and values['source_owner_id'] in (0,1)
    quiet=bool(registered and values['source_slot_borrows']==0)
    return dict(version=1,typed=typed,single_owner_registration_consistent=registered,quiet=quiet,
        values={k:values.get(k) for k in keys},
        scope='coherent point source-attempt ownership only; serial persists after STOP;not native/air/peer delivery or full acceptance')


def source_account_observation(values):
    keys=('source_account_pending','source_account_owner','source_account_parent','source_account_generation')
    typed=all(type(values.get(k)) is int and 0<=values[k]<2**32 for k in keys)
    quiet=typed and values['source_account_pending']==0
    return dict(version=1,typed=typed,quiet=bool(quiet),values={k:values.get(k) for k in keys},
        scope='coherent source-result note only; pending note is not disposable;not native/air/peer proof')


def source_relay_observation(values):
    keys=('source_relay_lease','source_relay_running','source_relay_accounted')
    typed=all(type(values.get(k)) is int and 0<=values[k]<2**32 for k in keys)
    return dict(version=1,typed=typed,quiet=typed and all(values[k]==0 for k in keys),
        values={k:values.get(k) for k in keys},scope='producer gate, active attempt and imported Host note retired')


def source_timer_observation(values):
    keys=tuple(lane+'_timer_'+state for lane in ('host','source')
        for state in ('handle','active','armed','fault'))
    typed=all(type(values.get(k)) is int and 0<=values[k]<2**32 for k in keys)
    distinct=bool(typed and values['host_timer_handle'] and values['source_timer_handle'] and
        values['host_timer_handle']!=values['source_timer_handle'])
    return dict(version=1,distinct_leases=distinct,quiet=distinct and
        all(values[k]==0 for k in keys if not k.endswith('_handle')),
        values={k:values.get(k) for k in keys},scope='two actual retained handles, neither has armed or admitted work')


def capture(serial,build,out,flash_record,periodic,*,body_restart=False,fault_public=False,crypto_worker=False,coupler_rf=False,r1_epoch=False,gfsk2m=False):
    build=build.resolve();out=out.resolve();flash=json.loads(flash_record.read_text());m=json.loads((build/'manifest.json').read_text())
    allowed=COUPLER_PAIR if coupler_rf is True else AUDIO_PAIR
    if type(coupler_rf) is not bool or serial not in allowed or not out.is_relative_to(ROOT/'artifacts'):
        raise ValueError('authorized serial and new artifact output required')
    signed=(build/'ws63-audio-sign.bin').read_bytes()
    for name,data in (('ws63-audio.elf',(build/'ws63-audio.elf').read_bytes()),('ws63-audio-sign.bin',signed)):
        if hashlib.sha256(data).hexdigest()!=m['files'][name]['sha256']:raise ValueError('build hash mismatch')
    if flash.get('serial')!=serial or flash.get('flash_exit')!=0 or flash.get('reset_exit')!=0 or flash.get('image_sha256')!=m['files']['ws63-audio-sign.bin']['sha256']:
        raise ValueError('matching successful flash metadata required')
    from pcm_profile import body_restart_policy
    if type(body_restart) is not bool or (body_restart and (periodic or body_restart_policy(m)!=1)):
        raise ValueError('explicit BODY restart resource-only snapshot required')
    if (type(fault_public) is not bool or fault_public and (not body_restart or periodic or
        type(m.get('pcm_body_fault_callbacks_version')) is not int or m['pcm_body_fault_callbacks_version']!=1)):
        raise ValueError('frozen public stats require explicit retained BODY callback revision1 resources')
    if (type(crypto_worker) is not bool or crypto_worker and (not body_restart or periodic or
        type(m.get('pcm_tx_irq_cost_version')) is not int or m['pcm_tx_irq_cost_version']!=1)):
        raise ValueError('retired crypto worker identity requires explicit BODY resources and IRQ cost revision1')
    if type(r1_epoch) is not bool or r1_epoch and (not body_restart or periodic or m.get('pcm_r1_failures_audit') is not True):
        raise ValueError('retained R1 epoch requires explicit BODY resources and existing R1 failure audit')
    if type(gfsk2m) is not bool or (gfsk2m and any((body_restart,periodic,fault_public,crypto_worker,coupler_rf,r1_epoch))):
        raise ValueError('GFSK2M allows only common retired resources on the WS63 pair')
    if gfsk2m:
        from gfsk2m_profile import installed_profile
        installed_profile(m,signed)
    elif ('pcm_gfsk2m_version' in m or b'PCM_GFSK2M_' in signed or m.get('pcm_body_transport_version')!=2
          or m.get('pcm_recovery_experiment') or (m.get('pcm_restart_experiment') and not body_restart)):
        raise ValueError('single-session BODY or explicit retained-restart resource-only candidate required')
    witnesses=image_witnesses(signed)
    out.mkdir(exist_ok=False);shutil.copy2(__file__,out/'driver.py')
    args=[str(GDB),'-batch','-ex','file '+json.dumps(str(build/'ws63-audio.elf'))]
    entry=m.get('pcm_rx_entry_version',0)
    if type(entry) is not int or entry not in (0,2):raise ValueError('typed periodic RX entry selection required')
    post=m.get('pcm_post_phase_version',0)
    if type(post) is not int or post not in (0,1) or post and m.get('pcm_r1_failures_audit') is not True:
        raise ValueError('typed post-phase selection requires existing R1/source owner')
    task=m.get('pcm_body_task_service_version',0)
    if type(task) is not int or task not in (0,1) or task and (entry!=2 or post!=1 or
        m.get('pcm_rx_task_dispatch_version')!=1 or m.get('pcm_tx_flush_version')!=1):
        raise ValueError('typed BODY task service requires entry/post/public RX/TX guards')
    control=m.get('pcm_body_control_service_version',0)
    if type(control) is not int or control not in (0,1,2) or control and (not task or m.get('pcm_source_priority_version')!=1):
        raise ValueError('typed BODY control-service selection requires source priority/task owner')
    names=fields(periodic,entry==2,post==1,task==1,bool(control),control_revision=control or 1,fault_public=fault_public,crypto_worker=crypto_worker,r1_epoch=r1_epoch)
    from relay_source_evidence import owner_policy
    source_owner=owner_policy(m)
    if source_owner:
        names.update(source_owner_active='source_owner.status.active',source_owner_busy='source_owner.status.busy',
            source_owner_lease='source_owner.status.lease',endpoint_source_lease='endpoint.source_lease',
            source_owner_result='endpoint.source_status_result')
    source_slot=m.get('pcm_source_slot_version',0)
    if source_slot:
        names.update(source_owner_id='source_owner.id',
            source_slot_serial="'ws63_platform.c'::instance.source_serial",
            source_slot_borrows="'ws63_platform.c'::instance.source_borrows")
    source_account=m.get('pcm_source_accounting_version',0)
    relay_custody=m.get('pcm_source_relay_custody_version',0)
    if type(relay_custody) is not int or relay_custody not in (0,1) or relay_custody and not source_account:
        raise ValueError('typed source relay custody requires source accounting')
    if source_account:
        names.update(source_account_pending='source_attempt.pending',source_account_owner='source_attempt.owner',
            source_account_parent='source_attempt.parent',source_account_generation='source_attempt.generation')
    if relay_custody:
        names.update(source_relay_lease="'audio_pcm_endpoint.c'::source_relay.lease",
            source_relay_running="'audio_pcm_endpoint.c'::source_relay.running",
            source_relay_accounted="'audio_pcm_endpoint.c'::source_relay.accounted")
    source_timer=m.get('pcm_source_timer_version',0)
    if type(source_timer) is not int or source_timer not in (0,1,2,3) or source_timer and not relay_custody:
        raise ValueError('typed source timer requires retained source ownership')
    if source_timer:
        for lane,symbol in (('host','deadline'),('source','source_deadline')):
            for name,field in (('handle','timer'),('active','stats.active'),('armed','stats.armed'),('fault','fault')):
                names[lane+'_timer_'+name]=f"'ws63_native_deadline.c'::{symbol}.{field}"
    for expr in names.values():args+=['-ex','p/x &'+expr,'-ex','p sizeof('+expr+')']
    raw=subprocess.check_output(args,text=True);(out/'gdb-layout.txt').write_text(raw);layout=locations(raw,names)
    commands=['init','set snapshot_halt_requested 0','set status [catch {',*image_witness_commands(witnesses),
              'set snapshot_halt_requested 1','halt 2000','ws63_ap1_sync_dcache','targets WS63.ap1']
    for k,v in layout.items():commands.append(f'echo SNAPSHOT_{k}=[read_memory {v["address"]} 8 {v["size"]}]')
    commands+=['} result]','targets WS63.cpu',
        'if {$snapshot_halt_requested && [WS63.cpu curstate] eq "halted"} {resume}',
        'echo HALT_REQUESTED=$snapshot_halt_requested','echo SNAPSHOT_RESUMED=[WS63.cpu curstate]',
        'if {$status != 0} {echo "SNAPSHOT_ERROR $result"}','shutdown']
    script=out/'snapshot.tcl';script.write_text('\n'.join(commands)+'\n')
    cmd=[str(HS/'openocd'),'-s',str(HS),'-f','jlink.cfg','-c',f'adapter serial {serial}; adapter speed 4000; gdb_port disabled; tcl_port disabled; telnet_port disabled; set WS63_FLASH 0; reset_config srst_only srst_nogate','-f','ws63.cfg','-f',str(script)]
    report=dict(version=2,serial=serial,build=str(build),ELF_sha256=m['files']['ws63-audio.elf']['sha256'],
        flash_record=str(flash_record.resolve()),layout=layout,expressions=names,command=cmd,
        scope='two signed flash witnesses before bounded SRAM copies; no reset/free/application calls or full image readback',
        quiet=False,full_acceptance=False)
    if crypto_worker:report['crypto_worker_scope']='retained creation ID and retirement counters; associate with this boot UART and same-prefix task ID, not live TaskCB identity or pure crypto CPU time; original13 resource gate unchanged'
    (out/'snapshot.json').write_text(json.dumps(report,indent=2)+'\n')
    with (out/'openocd.log').open('wb') as log:
        proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT);report['pid']=proc.pid
        (out/'snapshot.json').write_text(json.dumps(report,indent=2)+'\n')
        report['exit']=proc.wait() # A live tool is never killed/restarted by an observation timeout.
    text=(out/'openocd.log').read_text(errors='replace')
    report['resumed']='SNAPSHOT_RESUMED=running' in text.splitlines()
    report['halt_requested']='HALT_REQUESTED=1' in text.splitlines()
    report['image_witness']=image_witness_result(text,witnesses)
    try:
        if not report['image_witness']['matches']:
            raise ValueError('signed application identity unverified before resource capture')
        if not report['halt_requested']:
            raise ValueError('bounded resource capture did not start')
        report['values'],report['arrays']=observations(text,layout)
        report['frozen_endpoint_report_available']=frozen_report_available(report['values']) if periodic else False
        report['quiet']=report['exit']==0 and 'SNAPSHOT_ERROR' not in text and report['resumed'] and quiet(report['values'])
        if source_owner:
            v=report['values'];report['source_owner_quiet']=v['source_owner_active']==v['source_owner_busy']==0
            report['source_owner_started']=v['source_owner_lease']>0
            report['source_owner_lease_matches_endpoint']=v['source_owner_lease']==v['endpoint_source_lease']
            report['source_owner_stop_observed_ok']=v['source_owner_result']==0
            report['quiet'] &= report['source_owner_quiet']
        if source_slot:
            report['source_slot']=source_slot_observation(report['values'])
            report['quiet'] &= report['source_slot']['quiet']
        if source_account:
            report['source_account']=source_account_observation(report['values'])
            report['quiet'] &= report['source_account']['quiet']
        if relay_custody:
            report['source_relay']=source_relay_observation(report['values'])
            report['quiet'] &= report['source_relay']['quiet']
        if source_timer:
            report['source_timer']=source_timer_observation(report['values'])
            report['quiet'] &= report['source_timer']['quiet']
        if fault_public:report['frozen_public_outcomes']=frozen_outcomes(report['values'],report['quiet'])
        if r1_epoch:report['r1_epoch_observation']=r1_epoch_observation(report['values'],report['quiet'])
        if periodic and post:
            report['source_phase_layout_revision']=2
            report['source_phase_observation']=source_phase_observation(report['values'],report['quiet'])
            report['first_rx_source_relation']=first_rx_source_relation(report['values'],report['source_phase_observation'])
        if periodic and task:report['task_service_observation']=task_service_observation(report['values'],report['quiet'],bool(control),control_revision=control or 1)
    except ValueError as error:report['error']=str(error)
    finally:(out/'snapshot.json').write_text(json.dumps(report,indent=2)+'\n')
    return report



def capture_pair_resources(requests,output,*,body_restart=True,fault_public=False,crypto_worker=False,coupler_rf=False,gfsk2m=False):
    """Retire observations before parsing owners; never grants another round.

    Exactly the authorized pair. Each capture is the existing blocking bounded
    halt/read/resume operation. A terminal capture error or unquiet observation
    must not suppress the other board's observation. No timers,retries,resets,
    memory writes,application calls or owner/media interpretation are added.
    KeyboardInterrupt/SystemExit still propagate. Snapshot failure is evidence
    failure,not proof of a corrupt resource or a successful lifecycle.
    """
    if type(gfsk2m) is not bool or (gfsk2m and (body_restart is not False or fault_public or crypto_worker or coupler_rf)):
        raise ValueError('isolated protected WS63 GFSK2M resource pair required')
    if (not gfsk2m and body_restart is not True) or type(fault_public) is not bool or type(crypto_worker) is not bool:
        raise ValueError('explicit retained BODY resource pair and typed options required')
    if not isinstance(requests,(list,tuple)) or len(requests)!=2 or any(
        not isinstance(q,dict) or set(q)!={'serial','build','flash_record'} for q in requests):
        raise ValueError('two explicit serial/build/flash_record requests required')
    pair=COUPLER_PAIR if coupler_rf is True else AUDIO_PAIR
    if type(coupler_rf) is not bool or {q['serial'] for q in requests}!=set(pair):
        raise ValueError('exact authorized pair required before target access')
    output=Path(output).resolve()
    if not output.is_relative_to(ROOT/'artifacts'):
        raise ValueError('fresh artifact output required')
    normalized=[dict(serial=q['serial'],build=str(Path(q['build']).resolve()),
        flash_record=str(Path(q['flash_record']).resolve())) for q in requests]
    if gfsk2m:
        from gfsk2m_profile import installed_profile
        nodes=set()
        suites=set()
        for q in normalized:
            root=Path(q['build'])
            manifest=json.loads((root/'manifest.json').read_bytes())
            installed_profile(manifest,(root/'ws63-audio-sign.bin').read_bytes())
            nodes.add(manifest['control_node'])
            suites.add(manifest.get('pcm_gfsk2m_ac1_version'))
        if nodes!={1,2} or len(suites)!=1:raise ValueError('two distinct GFSK2M nodes of one suite required')
    output.mkdir(exist_ok=False);shutil.copy2(__file__,output/'driver.py')
    report=dict(version=1,requests=normalized,boards={},completed=False,resources_quiet=False,
        CPU_resumed=False,scope=capture_pair_resources.__doc__,full_acceptance=False)
    def save():
        (output/'pair-resources.json').write_text(json.dumps(report,indent=2)+'\n')
    save()
    for q in normalized:
        sn=q['serial'];report['boards'][sn]=dict(phase='capturing',quiet=False,resumed=False);save()
        try:
            options=dict(body_restart=body_restart,fault_public=fault_public,crypto_worker=crypto_worker)
            if gfsk2m:options['gfsk2m']=True
            if coupler_rf:options['coupler_rf']=True
            result=capture(sn,Path(q['build']),output/sn,Path(q['flash_record']),False,**options)
            identity=result.get('image_witness')
            phase='identity_unverified' if identity is not None and not identity['matches'] else 'observed'
            report['boards'][sn]=dict(phase=phase,snapshot=str(output/sn/'snapshot.json'),
                quiet=result.get('quiet') is True,resumed=result.get('resumed') is True,
                values=result.get('values',{}))
            if identity is not None:
                report['boards'][sn]['image_witness_matches']=identity['matches']
        except Exception as error:
            report['boards'][sn]=dict(phase='observation_error',quiet=False,resumed=False,error=repr(error))
        save()
    report['completed']=all(q['phase']=='observed' for q in report['boards'].values())
    report['resources_quiet']=all(q['quiet'] for q in report['boards'].values())
    report['CPU_resumed']=all(q['resumed'] for q in report['boards'].values())
    save();return report

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('serial')
    p.add_argument('build',type=Path);p.add_argument('output',type=Path);p.add_argument('--flash-record',required=True,type=Path)
    p.add_argument('--periodic',action='store_true',help='also copy existing frozen report/header/descriptor observations; no live media result inferred')
    p.add_argument('--body-restart-resources',action='store_true',help='explicit retained BODY resource inventory; incompatible with periodic detail')
    p.add_argument('--fault-public',action='store_true',help='also read one frozen fault public completion partition; requires BODY resources and callback revision1; match its owner to UART separately')
    p.add_argument('--crypto-worker',action='store_true',help='also read eight owned worker identity/retirement scalars after normal retirement; requires BODY resources and IRQ cost revision1, not a TaskCB or CPU-time proof')
    p.add_argument('--r1-epoch',action='store_true',help='read the existing last assembler failure prefix after retirement; no new firmware or RF verdict; requires BODY resources and R1 audit')
    p.add_argument('--coupler-rf',action='store_true',help='select the 23121301/23121309 coupler pair')
    a=p.parse_args();r=capture(a.serial,a.build,a.output,a.flash_record,a.periodic,body_restart=a.body_restart_resources,fault_public=a.fault_public,crypto_worker=a.crypto_worker,r1_epoch=a.r1_epoch,coupler_rf=a.coupler_rf)
    result={'quiet':r['quiet'],'resumed':r.get('resumed',False),'scope':r['scope']}
    if a.fault_public:result['frozen_public_outcomes']=r.get('frozen_public_outcomes')
    if a.r1_epoch:result['r1_epoch_observation']=r.get('r1_epoch_observation')
    print(json.dumps(result));return 0 if r['quiet'] and (not a.fault_public or r.get('frozen_public_outcomes',{}).get('observation_pass') is True) and (not a.r1_epoch or r.get('r1_epoch_observation',{}).get('observation_pass') is True) else 1


if __name__=='__main__':raise SystemExit(main())
