"""AC2_ORDER quarantine. Run at repository root with -I -B.

The default, layout and verify actions are offline. An existing retirement
snapshot suffices for its own timestamp. Only an independently reviewed,
explicit pre-cold-start stability requirement can reach the one-read owner.
No mode authorizes reuse, recovery, media or reset.
"""
import argparse
import fcntl
import os
import re
import importlib.util
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
PEER = Path.cwd()/'tools/ws63_audio/hi3372_peer'
sys.path[:0] = [str(PEER),str(PEER.parent)]
import member_exit as previous
from member_exit import fields, need, o, _inventory, _file
import media_evidence as media
import tx_retire_track as track
from discovery_evidence import handoff_retirement
from pcm_observation_evidence import connection_notification_observation, hci_timer_observation

TRIAL = o.ART/'hi3372-ac2-order-20261228'
SETUP = o.ART/'hi3372-ac2-order-setup-20261228'
INSTALL = o.ART/'hi3372-ac2-order-install-20261228'
RESULT = o.ART/'hi3372-ac2-order-result-20261228/raw-decode.json'
PLAN = 'c4303f9ccb7dd37c7039efd0d34588efe0a1986dbb782a36e157f6410fdb9ad4'
SEAL = '3e5e8a08d584ebc04e5e8af5e83852a1a4ab1d3e0c850ac90974c98e1b487215'
SETUP_SEAL = 'd4cb233c23f740acdf446de5108d4e367abfd607597a1c0f04ae9027554146cd'
INSTALL_SEAL = '0df7eac07c77e2e497aa828aa0160ef278462d2da0e8b3ec9c59ed233c352581'
DECODE = 'a2176242cf3ff440031177e94675b13ce170d260e25d548119d11528e077ff98'
G_RECEIPT = 'f661ed7138e7dac087f792164886ccff1376344f8e97333af33f951f71050260'
T_RECEIPT = '034ca7c12033b085ab1fdb6658e93a98c8c263ead8d9d08ab650270586d2f686'
T_READBACK = '927fc8ea66b456753f31e00932b9088a96b15e28ea34fd37f1f0525b9c57dbdd'
ENTRY = '4170c252ea9953ad22dd306771600b8f689fef7f8bf216fb113bb3c388c977c4'
TCL = '02a54b20206b3895120bd164ad565ed3ee7642e07f6161240e131fbe76d77847'
SIGNED, ELF, FULL, PROBE = previous.SIGNED, previous.ELF, previous.FULL, previous.PROBE
PARKED = TRIAL/'observed-3372'


def _reference(plan):
    # Reuse the sealed predicates verbatim. Their return-PC helper takes the
    # actual build. The old member_exit._reference fixes a different T image.
    review = o.ART/'hi3372-rx-label-exit-review-20261228'
    _inventory(review,'ec8213231c88b07469f0ca5abbb5269212fbb7e04567f6b7279825e200426012',4)
    spec = importlib.util.spec_from_file_location('_rx_label_fault',review/'fault_shape.py')
    ref = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ref)
    t = o.profile(TRIAL)
    fields(plan,ws63_elf=t.elf,ws63_signed=t.signed,ws63_package=t.package,readback_309_expected=t.full)
    manifest=json.loads(_file(t.build/'manifest.json',t.manifest))
    symbols=manifest['files']['symbols.txt']['sha256']
    edges=ref.linked_edges(_file(t.build/'ws63-audio.elf',t.elf),_file(t.build/'symbols.txt',symbols),
                           t.elf,symbols)
    need(edges==(0x34ca02,0x34d774),'different v7 return sites')
    return ref,edges


def _ctrl(raw,tag,**expected):
    row=track.old.row(raw,tag,'','CTRL')
    fields(row,**expected)
    return row


def _watch(raw):
    """The local watch, queues and selected references retire after the actual DOWN."""
    tags=('PREBIND_WATCH CONNECTION BOUND FAULT_POOLS END RETIRED_REPORT_CAPTURE CONNECTION '
          'QUERY_RESPONDER_END CHANNEL_FIRST_FAILURE CHANNEL_FIRST_PARENT SERVICE_CHANNEL_FAULT_RETIRED '
          'PREBIND_RETIRED TM_RETIRED TM_HANDOFF_RETIRED CONNECTION_RETIRED HCI_QUEUE_RETIRED '
          'FAULT_CONTROL_RETIRED REARM_POOLS REARM_RETIRED PARENT_MATERIAL_RETIRED PARENT_AUTH_RETIRED '
          'TX_RAW_SOURCE RX_CUSTODY CORE_FAULT FAULT_SOURCE_RUN FAULT_TX_FINAL').split()
    lines=[line for line in raw.splitlines() if line.startswith((b'[AUDIOCTRL] ',b'[AUDIOPCM] '))]
    observed=[line.split()[1] for line in lines]
    want=[n.encode() for n in tags]
    need([x for x in observed if x in want]==want,'crossed boot, capture or retirement reports')
    up,down=[line for line in lines if line.startswith(b'[AUDIOCTRL] CONNECTION ')]
    _ctrl(up,'CONNECTION',id=0,state=1,reason=0)
    _ctrl(down,'CONNECTION',id=0,state=2,reason=17)
    _ctrl(raw,'PREBIND_WATCH',generation=1)
    bound=track.old._row(raw,'BOUND','lcid generation host_tid','CTRL')
    fields(bound,lcid=0,generation=1,host_tid=15)
    _ctrl(raw,'QUERY_RESPONDER_END',generation=1,conn=0,state=99,down=1,reason=17,foreign=0,invalid=0)
    _ctrl(raw,'CHANNEL_FIRST_FAILURE',parent=1,stream=1,child=1,seen=1,result=-3,parent_read=0)
    _ctrl(raw,'CHANNEL_FIRST_PARENT',parent=1,seen=1,acb=0,closing=1,trigger_irq=0,binding_fault=-3)
    _ctrl(raw,'FAULT_CONTROL_RETIRED',generation=1,conn=0,lcid=0,state='faulted',local_db='retained')
    hand=handoff_retirement(raw,2)
    fields(hand,observation_pass=True,validated=True,full_acceptance=False)
    fields(hand['prebind'],generation=1,queued=1,delivered=1)
    fields(hand['TM'],generation=1,queued=40,delivered=40)
    fields(hand['record'],generation=1,performed=23)
    conn=connection_notification_observation(raw)
    need(conn['pass'] and hci_timer_observation(raw)['pass'],'callback or timer lifetime')
    for tag,n in [('CONNECTION',2),('SERVICE_NOTIFICATIONS',24),('SECURITY_NOTIFICATIONS',2),
                  ('PARAMETER_NOTIFICATIONS',1)]:
        _ctrl(raw,tag+'_RETIRED',submitted=n,completed=n,pending=0,faults=0,rejected=0,
              producer=bound['host_tid'],consumer=9)
    empty=dict(discarded=0,cancelled=0,rejected=0,pending=0,invalid=0,context_errors=0)
    _ctrl(raw,'HCI_QUEUE_RETIRED',generation=1,acb=0,queued=40,executed=40,consumer=15,**empty)
    _ctrl(raw,'PARAMETER_QUEUE_RETIRED',queued=0,executed=0,**empty)
    _ctrl(raw,'HCI_FRAGMENT_RETIRED',removes=1,nonempty=0,cleared=0,faults=0,tid=15)
    _ctrl(raw,'HCI_COMMANDS_RETIRED',submitted=2,retired=2,removed=2,cleared=0,pending=0,faults=0,owner=15)
    _ctrl(raw,'HCI_TIMERS_RETIRED',created=2,deleted=2,create_failed=0,queued=0,executed=0,
          cancelled=0,stale=0,failures=0,pending=0,owner=15)
    _ctrl(raw,'SECURITY_HCI_RETIRED',version=2,generation=1,command_pending=0,timer_pending=0,
          command_faults=0,timer_faults=0)
    _ctrl(raw,'SECURITY_HCI_NODE_RETIRED',generation=1,allocated=73,issued=73,freed=73,
          allocation_failed=0,pending=0,faults=0)
    return dict(t_watch_retired=True,t_control_faulted=True,t_local_db_retained=True,
                t_prebind=hand['prebind']['delivered'],t_tm=hand['TM']['delivered'],
                t_handoffs=hand['record']['performed'],t_selected_references_drained=True)


def _t_account(r,raw):
    """Keep first fault, endpoint END and after-rearm evidence separate."""
    w=r['ws63']
    end,=w['END']
    run,=w['FAULT_SOURCE_RUN']
    final=w['fault_tx_final']
    need(final==media.fault_tx_final(raw),'changed source or terminal accounting')
    fields(final,accounted=True,native_retired=True,public_balanced=True,same_source=True,
           cancelled_before_dispatch=0)
    rec=final['record']
    fields(rec,submitted=96,dispatch=96,initial_used=1,unconfirmed=96,cancelled=0,completed=0)
    fields(run,generated=98,first_index=0,last_index=97,period_us=10000)
    fields(end,submitted=96,rejected=2,tx_error=95,sent=0)
    need(run['generated']==end['submitted']+end['rejected'] and
         end['tx_error']+rec['initial_used']==rec['unconfirmed'],'unassigned T source residue')
    fault,=w['CORE_FAULT']
    at_fault,=w['CORE_FAULT_RX']
    fields(fault,version=1,parent=1,session=1,generation=1,result=-8,clock_valid=1,seen=1,irq=0)
    fields(at_fault,parent=1,generation=1,tx_used=2,rx_used=0,credits=0,accepted=0,delivered=0,irq=0)
    need(fault['last_rx_us']==fault['streaming_since_us'] and
         fault['observed_us']-fault['last_rx_us']==w['rx_watchdog_us']>=1000000 and
         run['last_us']<=fault['observed_us']<=run['stop_observed_us']<=rec['captured_us'],
         'watchdog or fault chronology')
    first=track.old.row(raw,'FAULT_POOLS','sample tx_used credits')
    fields(first,sample=0,tx_used=rec['initial_used'],rx_used=0,credits=1,native_rx=0,
           txpd=2,buffers=2,queued=0,inflight=0,completed=1)
    last=track.old.row(raw,'REARM_POOLS','parent tx_used rx_used credits')
    fields(last,**r['ws63_pools'])
    fields(track.old.row(raw,'REARM_RETIRED','session parent core_generation'),
           session=1,parent=1,core_generation=2,state='parked',fault=-8,credits=2,tx_used=0,rx_used=0)
    fields(track.old.row(raw,'TX_RESIDENCY_ORIGIN','generation source_generation ticket valid'),
           generation=1,source_generation=1,ticket=rec['dispatch'],valid=1)
    rx,=w['RX_CUSTODY']
    fields(rx,offered=0,freed=0,delivered=0,copy_retired=0,copy_cancelled=0,stale=0)
    native,=w['RX_NATIVE']
    fields(native,queued=0,delivered=0,released=0,used=0,missing_done=0,overflow=0,irq=0)
    fields(r['rx_labels'],complete=True,no_opportunity=False,ambiguous=0,descriptors=native['descriptors'],
           sampled_nonempty=6,paired_nonempty=6)
    rows=track.decode(raw,dict(parent=1,source=1,epoch=1,handle=1),rec['dispatch'])
    need([row['event'] for row in rows]==[i for i in range(13,111) if i not in (19,29)] and
         rows[-1]['retire_event']==111,'different v7 retirement history')
    # A skipped event cannot identify a rejected source frame.
    return dict(t_generated=run['generated'],t_rejected=end['rejected'],t_submitted=end['submitted'],
                t_dispatched=rec['dispatch'],t_unconfirmed=rec['unconfirmed'],t_end_errors=end['tx_error'],
                t_before_dispatch_cancelled=final['cancelled_before_dispatch'],t_initial_used=first['tx_used'],
                t_program_gaps=[19,29],t_final_credits=last['credits'],t_watchdog_us=w['rx_watchdog_us'],
                t_generation_span_us=run['last_us']-run['first_us'],t_service_fault=-3,t_native_fault=-9,
                t_rearmed_parked=True,t_all_host_references_proved=False)


def _g_account(r):
    n=r['fangge']['accepted']
    fields(r['fangge'],accepted=88,stopped=0,zeros=0,rx_indices=[],sink_indices=[])
    fields(r['fangge']['available'],initial_credit=True,stop_credit=False,final_credit=False,icb=False)
    ids=list(range(n))
    fields(r['tx_dispatch'],host_calls=n,hci_calls=n,host=ids,hci=ids,returned=ids,
           comparable=True,hci_without_return=[],returned_without_a4=[])
    fields(r['tx_handoff'],entered_count=n,returned_count=n,entered=ids,returned_ok=ids,not_returned=[])
    fields(r['tx_handoff']['checks'],clean=True,bound=True,all_returned_ok=True,event9_consistent=False)
    fields(r['media_completions'],accepted_minus_applied=1,global_credit_restored=None)
    fields(r['media_completions']['checks'],clean=False,deltas=False,pending_drained=False,first_event=True)
    fields(r['icb_accounting'],consistent=True,bound=True,terminal_settled=None)
    fields(r['local_ap'],generation=1,conn=1,member=162,retired=0)
    fields(r['paths'],outcome='remove_rx_not_observed',confirmed=False)
    fields(r['boundary']['samples']['duplex_exit'],authorized=0)
    fields(r['boundary']['samples']['local_stop_exit'],authorized=0)
    fields(r['methods']['stop'],rc=0xffffffff,responses=0)
    fields(r,order_observed=False,tx_first_order=None)
    tail=r['credit_tail']['samples']
    return dict(g_applied=r['media_completions']['applied'],g_order_observed=False,g_down_reason=16,
                g_tail_order=[tail[x]['order'] for x in ('down','before','after')],
                g_tail_pending=[tail[x]['pending'] for x in ('before','after')],
                g_tail_credit=[tail[x]['credit'] for x in ('before','after')],
                g_generation_span_us=r['fangge']['generation_span_us'],g_credit_snapshot=False,
                g_global_credit_restored=None,g_all_references_released=None,g_parent_down=True)


def _fault(r,active,plan,ref,edges):
    labels,_=ref.rx_observation(r,active,plan)
    need(labels==r['rx_labels'],'different RX labels')
    result=ref.fault_shape(r,active,edges)
    fields(result,normal_release=False,media_pass=False,same_boot_reuse=False,
           snapshot_verified=False,quarantine=True,read_authorized=False)
    result['g_authority']=list(result['g_authority'])
    return result|_g_account(r)|_t_account(r,active)|_watch(active)


def _sealed():
    need((TRIAL,SETUP,INSTALL)==(o.ORDER,o.order.SETUP,o.order.install.TRIAL) and o.PEER==PEER,
         'foreign trial or operator')
    _inventory(TRIAL,SEAL,179)
    _inventory(SETUP,SETUP_SEAL,774)
    _inventory(INSTALL,INSTALL_SEAL,19)
    _inventory(o.order.ISOLATED,'9adf8cdccf39966c85d21108e12fa946c360a01e971794a9154f891b7a785278',58)
    plan=json.loads(_file(TRIAL/'plan.json',PLAN))
    fields(plan,hi3372_trial=TRIAL.name,ws63_trial=TRIAL.name,ws63_deployment=INSTALL.name,
           ws63_reused=True,hi3372_reused=True,hi3372_original_deployment=previous.TRIAL.name,
           g_entry_sha256=ENTRY,tcl_sha256=TCL,media_stages_version=7,prior_t_verified=T_READBACK,
           vendor_receipt_ac2_order_version=1,member_events_version=1,early_owner_version=1,
           signed=SIGNED,elf=ELF,fangge_after=FULL,t_install_sha256=o.order.CHECK)
    _file(SETUP/'install-check.json',plan['t_install_sha256'])
    ap=json.loads(_file(INSTALL/'readback309/result.json',T_READBACK))
    fields(ap,serial='23121309',trial=INSTALL.name,original_309_deployment=INSTALL.name,
           scope=[0x230000,0x3c8000],bytes_read=0x198000,sha256_read=plan['readback_309_expected'],
           whole_range_matches=True,same_signed_image=True,erased_pad=True,cpu_running_before_and_after=True,
           openocd_exit=0)
    _file(o.g_entry(TRIAL),ENTRY)
    _file(PEER/'member_exit.py','d18e24220d8410757bfe6ee674825897f786de509dd801ffded39e4513d19d3f')
    _file(PEER/'media_evidence.py','fb808ff207907db5348d0036cf974381dc80d69082b7461ad4390b31d396e85b')
    _file(PEER/'tx_retire_track.py','5cee4f240daab76ada8726b271772ec5cbbe7390908af6fd4f73d05c27784259')
    rows=previous._rows(_file(TRIAL/'operator.tcl',TCL))
    need(rows==o.layout(TRIAL)==o.layout(previous.TRIAL),'changed G read set')
    return plan


def check():
    """Reproduce a parked fault snapshot. No claim that it has remained stable."""
    plan=_sealed()
    o.no_abort(TRIAL)
    fields(o.get(TRIAL/'observe-exits.json'),fangge=0,ws63=0)
    need(_file(TRIAL/'rf.exit').strip()==b'0','passive endpoint not retired')
    fields(o.get(TRIAL/'passive-transition/result.json'),plan_sha256=PLAN,complete=True,restored=True)
    obs=TRIAL/'observe'
    o.t._check_fault_exit(obs,_file(obs/'result.json',T_RECEIPT),o.profile(TRIAL).full)
    uart,offset,quiet=o.t_window(TRIAL)
    need(quiet=='connected_then_disconnected','no T disconnect')
    # Read-only primitives only. Reuse G's previous installation, verify the
    # reset/idle trace and bind independent T AP1 evidence to this exact boot.
    base=o.plan(TRIAL)|o.prior(TRIAL)|o.g_install(TRIAL)
    info=o.board_inputs(TRIAL,base)
    fields(info,t_result_sha256=T_READBACK,t_signed_sha256=plan['ws63_signed'],
           t_flash_sha256=plan['readback_309_expected'],signed=SIGNED,flash_sha256=FULL)
    saved=json.loads(_file(PARKED/'result.json',G_RECEIPT))
    fields(saved,stage='retired',confirmed=True,snapshot_verified=True,snapshot_exit=0,
           g_parent_down=True,g_phase='disconnected',g_disconnect_reason=16,t_quiet=quiet,
           same_boot_reuse=False,media_pass=None,normal_release=None)
    previous._retired_g(lambda tag:_file(PARKED/(tag+'.bin')))
    o.g.check_rx_base_retirement(PARKED)
    r=o.decode(TRIAL,info)
    fields(r,trial=TRIAL.name,window_verified=True,plan_sha256=PLAN,
           g_receipt_sha256=G_RECEIPT,t_receipt_sha256=T_RECEIPT)
    need(json.dumps(r,sort_keys=True)==json.dumps(json.loads(_file(RESULT,DECODE)),sort_keys=True),
         'different replay or raw-decode evidence')
    result=_fault(r,uart[offset:],plan,*_reference(plan))
    return dict(result,trial=TRIAL.name,manifest=SEAL,setup_manifest=SETUP_SEAL,install_manifest=INSTALL_SEAL,
                plan_sha256=PLAN,prior_receipt_sha256=G_RECEIPT,t_receipt_sha256=T_RECEIPT,
                raw_decode_sha256=DECODE,serial=PROBE,objects=48,code_witnesses=2,
                archived_retired_snapshot=True)


# Additional independent stability evidence only. Do not repurpose the
# disconnected generation. A complete or partial prior operation consumes it.
SELF = Path(__file__).resolve()
OUT = o.ART/'hi3372-ac2-order-isolation-20261228'
REVIEW = o.ART/'hi3372-ac2-order-exit-review-20261228'
PROGRAM = '78973f53e060d8d308b17f36de986891ba5ca5aecada5d6159b90f59c2478e4b'
ARMED = '93252667385fb12d0bf2eef7f8eb8b1e2c7f463acdbcd5b909586e90d6b97fd5'
PRIOR_READER = 'd18e24220d8410757bfe6ee674825897f786de509dd801ffded39e4513d19d3f'
BUILDER = 'ddc5d34f3f5004f92031a1576bc7cbf6d2c5ac79a4cc83031129e297df7cb492'
_sha = previous._sha


def _program():
    """Byte-identical to the reviewed v6 isolation script apart from the two paths."""
    _file(previous.SELF,PRIOR_READER)
    _file(previous.legacy.SELF,BUILDER)
    old=_file(o.order.ISOLATED/'records.tcl',previous.PROGRAM)
    need(old==previous._program() and old.count(previous.TRIAL.name.encode())==1 and
         old.count(previous.OUT.name.encode())==2,'different previous reader')
    expected=old.replace(previous.TRIAL.name.encode(),TRIAL.name.encode())
    expected=expected.replace(previous.OUT.name.encode(),OUT.name.encode())
    operator=_file(TRIAL/'operator.tcl',TCL)
    table=previous._declarations(operator)
    need(table==previous._declarations(old) and previous._rows(operator)==o.layout(TRIAL)==o.layout(previous.TRIAL),
         'new read extent')
    window=previous.legacy.ExitWindow(TRIAL,OUT,SEAL,PLAN,ENTRY,179)
    base=previous.legacy._program(window)
    program=base.replace(o.SIGNED.encode(),SIGNED.encode()).replace(previous._declarations(base),table)
    need(_sha(program)==PROGRAM and program==expected and program.count(table)==1 and
         program.count(b'hi3372_debug_release')==1 and program.count(SIGNED.encode())==1,
         'different isolation guard or read set')
    return program


def reviewed_reader():
    # The physical reread has already been used. Replay its immutable reader
    # as data, without executing any source from the evidence directory.
    if REVIEW==PEER.parents[2]/'artifacts/ws63-audio/hi3372-ac2-order-exit-review-20261228':
        return _file(o.bmic.RELEASE/'ac2_order_exit.py',
                     '94c36bbeace35c4f590804acaea178f51202c85e0beaf777be1b0b2b597dd841')
    return _file(SELF)


def layout():
    """Review metadata only. No device lookup or operation authorization."""
    need(TRIAL==o.ORDER and OUT==o.ART/'hi3372-ac2-order-isolation-20261228' and
         o.SELF==PEER/'media_observe.py' and PROBE==o.g.PROBE and
         (SIGNED,ELF,FULL)==(o.member.SIGNED,o.member.ELF,o.member.FULL),'different observer')
    _file(o.g_entry(TRIAL),ENTRY)
    _file(SETUP/'armed.sha256',ARMED)
    rows=previous._rows(_program())
    return dict(trial=TRIAL.name,serial=PROBE,entry_sha256=_sha(reviewed_reader()),
                program_sha256=PROGRAM,tcl_sha256=TCL,archive_sha256=SEAL,plan_sha256=PLAN,
                setup_sha256=SETUP_SEAL,install_sha256=INSTALL_SEAL,decode_sha256=DECODE,
                prior_receipt_sha256=G_RECEIPT,t_receipt_sha256=T_RECEIPT,armed_sha256=ARMED,
                signed=SIGNED,elf=ELF,objects=len(rows),objects_bytes=sum(n for _,_,n in rows.values()),
                code_witnesses=2,code_bytes=144,segments=50,purpose='pre-cold-start-stability-only',
                read_started=False)


def _review(mark):
    """Require the operator-supplied independent review pin and the exact archived entry."""
    need(type(mark) is str and re.fullmatch('[0-9a-f]{64}',mark) and
         mark not in (PLAN,SEAL,SETUP_SEAL,INSTALL_SEAL,DECODE,PROGRAM),'missing independent review')
    _inventory(REVIEW,mark,len(_file(REVIEW/'SHA256SUMS',mark).splitlines()))
    meta=layout()
    need(_file(REVIEW/'ac2_order_exit.py',meta['entry_sha256'])==reviewed_reader() and
         _file(REVIEW/'records.tcl.template',PROGRAM)==_program(),'changed reviewed code')
    fields(dict(operator=o.get(REVIEW/'operator.json')),operator=meta)
    return meta['entry_sha256']


def _prior(mark):
    _review(mark)
    r=check()
    fields(dict(actual=o.get(REVIEW/'check-first.json')),actual=r)
    fields(r,snapshot_verified=False,archived_retired_snapshot=True,g_parent_down=True,
           normal_release=False,same_boot_reuse=False,media_pass=False,quarantine=True,
           read_authorized=False,t_accounted=True,t_public_balanced=True,t_watch_retired=True)
    return dict(r,review_sha256=mark)


def _compare_snapshot(prior,read,parked,idle_log,entry):
    """Reuse the original trace and byte comparators. No member_exit global patching."""
    op_raw=read('operation.json')
    op=json.loads(op_raw)
    need(set(op)==set(prior)|{'nonce','entry_sha256','program_sha256','purpose'},'wrong operation scope')
    fields(op,**prior,entry_sha256=entry,program_sha256=PROGRAM,purpose='pre-cold-start-stability-only')
    fields(prior,trial=TRIAL.name,plan_sha256=PLAN,manifest=SEAL,setup_manifest=SETUP_SEAL,
           install_manifest=INSTALL_SEAL,raw_decode_sha256=DECODE,t_receipt_sha256=T_RECEIPT,
           serial=PROBE,objects=48,code_witnesses=2,quarantine=True,g_parent_down=True,
           normal_release=False,media_pass=False,same_boot_reuse=False,archived_retired_snapshot=True,
           read_authorized=False,snapshot_verified=False)
    program=_program()
    need(read('records.tcl')==program,'unreviewed read')
    rows=previous._rows(program)
    receipt=parked('result.json')
    need(_sha(receipt)==prior['prior_receipt_sha256'],'changed retirement receipt')
    log=previous._trace(read('records.log'),op['nonce'],rows,idle_log,parked('records.log'))
    hashes=previous._compare_records(rows,read,parked,json.loads(receipt))
    return hashes,dict(prior,snapshot_verified=True,snapshot_log_sha256=log,
                       operation_sha256=_sha(op_raw),probe_exit=0)


def _output(*,final,sealed=False):
    names=previous._isolation_names(previous._rows(_program()),final=final)
    if sealed:
        names.add('SHA256SUMS')
    need(OUT.resolve()==OUT and OUT.is_dir() and {p.name for p in OUT.iterdir()}==names and
         all(p.is_file() and p.resolve()==p and p.stat().st_nlink==1 for p in OUT.iterdir()),
         'incomplete, extra, redirected or shared evidence')


def _compare(prior):
    return _compare_snapshot(prior,lambda n:_file(OUT/n),lambda n:_file(PARKED/n),
                             _file(o.outdir(TRIAL,'idle')/'records.log'),_review(prior['review_sha256']))


def verify(mark,*,sealing=False):
    """Always reuse the archived snapshots. This path cannot launch a reader."""
    prior=_prior(mark)
    _output(final=True,sealed=not sealing)
    if not sealing:
        seal=_sha(_file(OUT/'SHA256SUMS'))
        _inventory(OUT,seal,58)
    hashes,proof=_compare(prior)
    fields(dict(result=o.get(OUT/'result.json'),isolation=o.get(OUT/'isolation.json')),
           result=hashes,isolation=proof)
    return proof if sealing else dict(proof,isolation_manifest=seal)


def _operator_static():
    """Retain the exact v7 G and T inputs and every toolchain pin before ownership."""
    lines=_file(SETUP/'armed.sha256',ARMED).decode().splitlines()
    need(len(lines)==len(set(lines))==83,'wrong armed set')
    for line in lines:
        digest,name=line.split('  ',1)
        path=Path(os.path.abspath(o.ROOT/name))
        need(not Path(name).is_absolute() and ('..' not in Path(name).parts or o.PINS.get(path)==digest),
             'invalid frozen path')
        need(o.sha(path)==digest,'changed armed input '+name)
    static=o.static_check(TRIAL)
    need(static['objects']==previous._rows(_program()) and static['code_info']=={'acpu':72,'bt':72},
         'wrong installed object layout')
    info=o.board_inputs(TRIAL,o.plan(TRIAL)|o.prior(TRIAL)|o.g_install(TRIAL))
    fields(o.get(PARKED/'result.json'),**info,**o.raw_witness(TRIAL,'retired'))


def reread(mark,*,cold_stability_required=False):
    """One explicitly requested protection only. No fallback if output already exists."""
    need(cold_stability_required is True,'reuse archived retirement evidence')
    need(sys.flags.isolated and sys.dont_write_bytecode and Path.cwd()==o.ROOT and
         Path(__file__).absolute()==SELF==o.PEER/'ac2_order_exit.py' and
         OUT.resolve()==OUT==o.ART/'hi3372-ac2-order-isolation-20261228' and
         REVIEW.resolve()==REVIEW==o.ART/'hi3372-ac2-order-exit-review-20261228',
         'reviewed installed reader only')
    need(_file(SELF)==reviewed_reader(),'closed reader is replay only')
    entry=_review(mark)
    with o.SELF.open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        o.absent(OUT.parent,OUT.name)
        prior=_prior(mark)
        _operator_static()
        program=_program()
        nonce=os.urandom(16).hex()
        env=dict(PATH=os.environ['PATH'],LANG='C',LC_ALL='C',PEER_STAGE='isolation',
                 READOUT=str(OUT),MEDIA_SIGNED=SIGNED,STAGES_EXIT=nonce)
        previous._owners()
        OUT.mkdir(mode=0o700)
        for core in ('acpu','bt'):
            name=core+'-expected-code-info.bin'
            with (OUT/name).open('xb') as f:
                f.write(_file(PARKED/name))
        script=OUT/'records.tcl'
        with script.open('xb') as f:
            f.write(program)
        operation=dict(prior,nonce=nonce,entry_sha256=entry,program_sha256=PROGRAM,
                       purpose='pre-cold-start-stability-only')
        o.once(OUT/'operation.json',operation)
        args=o.g.probe_command(OUT/'records.log',script)
        with (OUT/'records-console.log').open('xb') as log:
            need(_review(mark)==entry and o.get(OUT/'operation.json')==operation and
                 OUT.resolve()==OUT,'changed operation')
            _file(script,PROGRAM)
            o.absent(OUT,'records.log')
            previous._owners()
            try:
                previous._run_once(args,env,log)
            finally:
                previous._owners()
        _output(final=False)
        need(_prior(mark)==prior,'changed trial or review')
        hashes,proof=_compare(prior)
        o.once(OUT/'result.json',hashes)
        o.once(OUT/'isolation.json',proof)
        need(verify(mark,sealing=True)==proof,'fresh isolation mismatch')
        items=sorted(OUT.iterdir())
        need(len(items)==58,'wrong isolation file count')
        with (OUT/'SHA256SUMS').open('x') as f:
            for item in items:
                f.write(_sha(_file(item))+'  '+item.name+'\n')
        return verify(mark)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('action',choices=('check','layout','verify','reread'),nargs='?',default='check')
    parser.add_argument('--review-sha256')
    parser.add_argument('--require-cold-stability',action='store_true')
    args=parser.parse_args()
    need(args.require_cold_stability==(args.action=='reread'),'wrong stability scope')
    mark=args.review_sha256
    if args.action=='check':
        result=check() if mark is None else _prior(mark)
    elif args.action=='layout':
        need(mark is None,'unexpected mark')
        result=layout()
    elif args.action=='verify':
        result=verify(mark)
    else:
        result=reread(mark,cold_stability_required=True)
    print(json.dumps(result,indent=2,allow_nan=False))
