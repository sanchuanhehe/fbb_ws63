#!/usr/bin/env python3
"""Read-only internal HCI envelope custody; NOT Controller/future-producer fence."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from compiled_evidence import Functions,edge,literal
from empty_update_evidence import rows
from parent_auth_evidence import observe_security_queue
from secure_pcm_evidence import campaign_boot_epoch
from verify_evidence import verify

CHECKS=('native_producer_to_gate gate_preserves_native_internal native_queue_no_reentry event_shared_claim sm_shared_claim '
    'installs_run installs_cancel run_checks_token cancel_checks_token cancel_disposes_nested overflow_disposes_nested '
    'native_dispose null_instance original_event_free retirement_checks_shared_queue retirement_reports_events').split()


def compiled_valid(a):
    return (type(a.get('version')) is int and a['version']==1 and isinstance(a.get('checks'),dict) and
        set(a['checks'])==set(CHECKS) and all(v is True for v in a['checks'].values()))


FIELDS='version generation submitted executed cancelled rejected pending high failures stale producer consumer capacity irq'
CONTEXT_SCOPE='boot-encrypt-change-enqueue-to-dispatch-not-future-fence'
CONTEXT_CHECKS=('capture_before_enqueue consumer_checks selected_identity capture_lookup current_lookup '
    'same_metadata release_entry release_return original_cancel no_runtime_work cold_report').split()


def context_declared(expected,manifest):
    values=[q.get('crypto_hci_context_version',0) for q in (expected,manifest)]
    if any(type(v) is not int or v not in (0,1) for v in values) or values[0]!=values[1]:
        raise ValueError('paired typed HCI encryption context contract required')
    return values[0]


def context_compiled_valid(q):
    return (type(q.get('version')) is int and q['version']==1 and isinstance(q.get('checks'),dict) and
        set(q['checks'])==set(CONTEXT_CHECKS) and all(v is True for v in q['checks'].values()) and
        q.get('hardware_execution') is False and q.get('secure_recovery_proved') is False and q.get('full_acceptance') is False)


def linked_context(assembly,symbols):
    f=Functions(assembly,symbols);code=f.code
    capture=code('hci_encrypt_capture',part=True);current=code('hci_encrypt_current',part=True)
    identity=code('hci_encrypt_identity',part=True)
    def call(body,name):
        return any(op in ('jal','jal16','call','tail','j','j16') and
            re.search(r'<'+re.escape(name)+r'(?:\.(?:constprop|isra|part)\.\d+)*>$',arg) for _,op,arg in body)
    checks=dict(capture_before_enqueue=call(code('__wrap_fsm_event_func_internal'),'hci_encrypt_capture'),
        consumer_checks=call(code('security_finish',part=True),'hci_encrypt_current'),
        selected_identity=all(call(b,'hci_encrypt_identity') for b in (capture,current)) and
            any(op in ('beqi','bnei') and ',17,' in arg for _,op,arg in identity),
        capture_lookup=edge(capture,'gle_dm_secu_link_find_by_handle'),current_lookup=edge(current,'gle_dm_secu_link_find_by_handle'),
        same_metadata=bool(re.search(r'^[0-9a-f]+ 000003c0 [bB] tickets$',symbols,re.M)),
        release_entry=edge(code('__wrap_gle_sm_link_release'),'ws63_native_security_link_release_begin'),
        release_return=edge(code('__wrap_gle_sm_link_release'),'ws63_native_security_link_release_end'),
        original_cancel=edge(code('hci_event_dispose'),'hci_tl_gle_recv_event_proc') and literal(code('hci_event_dispose'),0,'a0'),
        no_runtime_work=not any(edge(b,n) for b in (capture,current,identity) for n in
            ('btos_new','LOS_MemAlloc','dts_malloc','osal_printk','osal_kthread_create','audio_submit')),
        cold_report=edge(code('parent_auth_retired'),'ws63_native_hci_event_get_stats'))
    if set(checks)!=set(CONTEXT_CHECKS) or not all(checks.values()):raise ValueError('HCI encryption context link boundary changed '+repr(checks))
    return dict(version=1,checks=checks,scope='selected compiled call sites/metadata only; not complete CFG or producer closure',
        hardware_execution=False,secure_recovery_proved=False,full_acceptance=False)


def observe_context(data):
    fields='version generation captured checked cancelled irq'.split()
    found=rows(data,'SECURITY_HCI_CONTEXT_RETIRED',fields+['scope'],('scope',))
    events=rows(data,'SECURITY_HCI_EVENT_RETIRED',FIELDS.split()+['scope'],('scope',))
    q=found[0] if len(found)==1 else None;e=events[0] if len(events)==1 else None
    checks=dict(typed_complete=False,same_report=False,bounded=False,quiet=False,retirement_order=False)
    if q and e:
        checks['typed_complete']=q['version']==1 and q['scope']==CONTEXT_SCOPE and all(type(q[k]) is int and 0<=q[k]<2**32 for k in fields)
        checks['same_report']=0<q['generation']==e['generation']<2**32
        checks['bounded']=(q['cancelled']<=q['checked']<=q['captured']<=e['submitted'] and q['cancelled']<=e['cancelled'] and
            q['captured']-q['checked']<=e['cancelled']-q['cancelled'])
        checks['quiet']=q['irq']==e['pending']==e['rejected']==e['failures']==e['stale']==0 and e['submitted']==e['executed']+e['cancelled']
        checks['retirement_order']=data.find(b'[AUDIOCTRL] SECURITY_HCI_EVENT_RETIRED ')<data.find(b'[AUDIOCTRL] SECURITY_HCI_CONTEXT_RETIRED ')<data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED ') and b'[AUDIOCTRL] PARENT_AUTH_RETIRED ' in data
    closed=all(checks.values());active=bool(q and q['checked'])
    return dict(version=1,record=q,checks=checks,retirement_snapshot_pass=closed,observation_pass=closed and active,
        status='OBSERVED' if closed and active else 'NOT_EXERCISED' if closed else 'FAIL_OR_MISSING',
        stale_context_drop_observed=closed and bool(q['cancelled']),per_event_audio_generation_proved=False,
        controller_producer_fence_proved=False,secure_recovery_proved=False,full_acceptance=False)


def linked(assembly,symbols,nodes=False):
    if type(nodes) is not bool:raise ValueError("typed node ownership selection required")
    f=Functions(assembly,symbols);code=f.code;gate=code('__wrap_fsm_event_func_internal')
    dispose=code('hci_event_dispose');finish=code('security_finish')
    checks=dict(native_producer_to_gate=edge(code('gle_hci_tl_recv_data_buff'),'__wrap_fsm_event_func_internal'),
        gate_preserves_native_internal=edge(gate,'fsm_event_func_internal'),
        native_queue_no_reentry=not edge(code('fsm_event_func_internal'),'__wrap_fsm_event_func_internal'),
        event_shared_claim=edge(gate,'security_claim'),sm_shared_claim=edge(code('ws63_native_security_queue_post'),'security_claim'),
        installs_run=f.pointer(gate,'hci_event_execute','a1'),installs_cancel=f.pointer(gate,'hci_event_cancel','a2'),
        run_checks_token=edge(code('hci_event_execute'),'security_finish'),
        cancel_checks_token=edge(code('hci_event_cancel'),'security_finish'),
        cancel_disposes_nested=edge(finish,'hci_event_dispose'),overflow_disposes_nested=edge(gate,'hci_event_dispose'),
        native_dispose=edge(dispose,'hci_tl_gle_recv_event_proc'),null_instance=literal(dispose,0,'a0'),
        original_event_free=edge(code('hci_tl_gle_recv_event_proc'),'__wrap_btos_free' if nodes else 'btos_free'),
        retirement_checks_shared_queue=edge(code('parent_auth_queues'),'ws63_native_security_queue_quiescent'),
        retirement_reports_events=edge(code('parent_auth_retired'),'ws63_native_hci_event_get_stats'))
    if set(checks)!=set(CHECKS) or not all(checks.values()):raise ValueError('internal HCI custody link audit failed '+repr(checks))
    q=dict(version=1,scope='selected exact compiled call/pointer sites; not whole CFG, Controller fence or execution',checks=checks,full_acceptance=False)
    if nodes:q['node_gate_version']=1
    return q


def observe(data):
    found=rows(data,'SECURITY_HCI_EVENT_RETIRED',FIELDS.split()+['scope'],('scope',))
    parents=rows(data,'PARENT_AUTH_RETIRED','generation fault notification_error scope irq'.split(),('scope',))
    q=found[0] if len(found)==1 else None;p=parents[0] if len(parents)==1 else None
    sm=observe_security_queue(data)
    checks=dict(typed_complete=False,same_snapshot=False,balanced=False,bounded=False,task_context=False,
        shared_owners_quiet=sm['pass'],shared_consumer=False)
    if q and p:
        checks['typed_complete']=(q['version']==1 and q['irq']==0 and
            q['scope']=='boot-internal-event-custody-not-producer-fence' and q['capacity']==20 and
            all(type(q[k]) is int and 0<=q[k]<2**32 for k in FIELDS.split() if k not in ('producer','consumer')))
        checks['retirement_order']=(data.find(b'[AUDIOCTRL] SECURITY_HCI_EVENT_RETIRED ')<data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED '))
        checks['same_snapshot']=(0<q['generation']==p['generation']<2**32 and p['irq']==0 and p['scope']=='adapter-not-full-SM')
        checks['shared_consumer']=(not q['executed'] or len(sm['snapshots'])==1 and sm['snapshots'][0]['consumer']==q['consumer'])
        checks['balanced']=(q['submitted']==q['executed']+q['cancelled'] and
            q['pending']==q['rejected']==q['failures']==q['stale']==0)
        checks['bounded']=(0<q['high']<=min(20,q['submitted']) if q['submitted'] else q['high']==0)
        checks['task_context']=(q['producer'] in (-1,) or 0<q['producer']<2**31) if q['submitted'] else q['producer']==0
        checks['task_context'] &= (0<q['consumer']<2**31 if q['executed'] else q['consumer']==0)
    snapshot=all(checks.values());executed=bool(q and q['executed']>0)
    return dict(version=1,record=q,parent=p,sm=sm,checks=checks,retirement_snapshot_pass=snapshot,
        run_exercised=executed,cancel_exercised=bool(q and q['cancelled']>0),
        observation_pass=snapshot and executed,status='OBSERVED' if snapshot and executed else
            'NOT_EXERCISED' if snapshot else 'FAIL_OR_MISSING',
        per_event_parent_identity_proved=False,controller_producer_fence_proved=False,
        secure_recovery_proved=False,full_acceptance=False)


NODE_FIELDS='version generation allocated issued freed allocation_failed pending high faults capacity irq'
WORKER_FIELDS=('version generation requested allocated create_failed deleted already_gone freed pending faults '
    'rejected last_delete last_free serial owner irq').split()
WORKER_CHECKS=('strong_create_destroy exact_rom_trampolines native_alias_fallbacks sized_native_platform_aliases '
    'native_constructor_detached identity_before_delete_free scheduler_exclusion no_old_void_destroy_for_selected_delete '
    'auth_queue_gate original_kernel_globals actual_task_backing_stride native_worker_globals original_kernel_stride '
    'original_kernel_state_flags original_kernel_identity selected_identity_layout bounded_identity_no_kernel_info_or_allocation').split()
NODE_CHECKS=('selected_prepare native_allocator24 native_queue_requests20 native_queue_consumes_owned '
    'other_nodes_preserved scheduler_free cleanup_path_accounted shutdown_free instance_path_accounted free_begin '
    'original_free free_end free_return_order reports_node').split()


def linked_nodes(assembly,symbols,link_map=""):
    f=Functions(assembly,symbols);code=f.code;free=code('__wrap_btos_free')
    def positions(name):
        return [addr for addr,op,arg in free if edge([(addr,op,arg)],name)]
    dispositions={}
    def optional_exit(name):
        found=[r for r in f.symbols if r[2]==name]
        if found:
            ok=edge(code(name),'__wrap_btos_free');dispositions[name]='LINKED_FREE_GATE' if ok else 'UNWRAPPED'
            return ok
        chunks=link_map.split('Discarded input sections\n',1)
        if len(chunks)!=2:raise ValueError('missing native exit and discarded map proof '+name)
        discarded=chunks[1].split('Memory Configuration',1)[0]
        matches=re.findall(r'^ \.text\.'+re.escape(name)+r'\n\s+0x0+\s+0x([0-9a-f]+) [^\n]*libbg_common\.a\(fsm\.c\.obj\)$',discarded,re.M)
        if len(matches)!=1 or not int(matches[0],16):raise ValueError('ambiguous native discarded exit '+name)
        dispositions[name]='DISCARDED_INPUT_SECTION'
        return True
    original=positions('btos_free');end=positions('ws63_native_security_node_free_end')
    checks=dict(selected_prepare=edge(code('__wrap_fsm_event_func_internal'),'hci_node_prepare'),
        native_allocator24=edge(code('hci_node_prepare'),'btos_new') and literal(code('hci_node_prepare'),24,'a0'),
        native_queue_requests20=literal(code('fsm_event_func_internal'),20,'a0'),
        native_queue_consumes_owned=edge(code('fsm_event_func_internal'),'__wrap__list_s_node_new'),
        other_nodes_preserved=edge(code('__wrap__list_s_node_new'),'_list_s_node_new'),
        scheduler_free=edge(code('schedule_loop'),'__wrap_btos_free'),
        cleanup_path_accounted=optional_exit('fsm_q_buf_cleanup'),
        shutdown_free=edge(code('fsm_q_buf_done'),'__wrap_btos_free'),
        instance_path_accounted=optional_exit('fsm_inst_free'),
        free_begin=edge(free,'ws63_native_security_node_free_begin'),original_free=bool(original),free_end=bool(end),
        free_return_order=bool(original and end and max(original)<min(end)),
        reports_node=edge(code('parent_auth_retired'),'ws63_native_security_node_get_stats'))
    if set(checks)!=set(NODE_CHECKS) or not all(checks.values()):raise ValueError('native node ownership link audit failed '+repr(checks))
    return dict(version=1,checks=checks,optional_exits=dispositions,scope='exact selected live nodes/free return; discarded exits are not runtime coverage; not future/Controller fence',full_acceptance=False)


def node_audit_valid(q):
    return (type(q.get('version')) is int and q['version']==1 and isinstance(q.get('checks'),dict) and
        set(q['checks'])==set(NODE_CHECKS) and all(v is True for v in q['checks'].values()))


def observe_nodes(data):
    records=rows(data,'SECURITY_HCI_NODE_RETIRED',NODE_FIELDS.split()+['scope'],('scope',))
    q=records[0] if len(records)==1 else None;ev=observe(data)
    checks=dict(typed_complete=False,exact_snapshot=False,all_nodes_freed=False,bounded=False,event_custody=ev['retirement_snapshot_pass'],retirement_order=False)
    if q and ev['record']:
        e=ev['record']
        checks['typed_complete']=(q['version']==1 and q['capacity']==20 and q['irq']==0 and
            q['scope']=='selected-native-node-free-return-not-future-fence' and
            all(type(q[k]) is int and 0<=q[k]<2**32 for k in NODE_FIELDS.split()))
        checks['retirement_order']=(data.find(b'[AUDIOCTRL] SECURITY_HCI_EVENT_RETIRED ')<data.find(b'[AUDIOCTRL] SECURITY_HCI_NODE_RETIRED ')<data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED '))
        checks['exact_snapshot']=0<q['generation']==e['generation']<2**32
        checks['all_nodes_freed']=(q['allocated']==q['issued']==q['freed']==e['submitted'] and
            q['allocation_failed']==q['pending']==q['faults']==0)
        checks['bounded']=(0<q['high']<=min(20,q['allocated'],e['high']) if q['allocated'] else q['high']==0)
    snapshot=all(checks.values());exercised=bool(q and q['allocated']>0)
    return dict(version=1,record=q,checks=checks,retirement_snapshot_pass=snapshot,observation_pass=snapshot and exercised,
        status='OBSERVED' if snapshot and exercised else 'NOT_EXERCISED' if snapshot else 'FAIL_OR_MISSING',
        allocation_failure_exercised=bool(q and q['allocation_failed']),all_native_queues_fenced=False,
        controller_producer_fence_proved=False,secure_recovery_proved=False,full_acceptance=False)


def worker_audit_valid(q):
    return (type(q.get('version')) is int and q['version']==1 and isinstance(q.get('checks'),dict) and
        set(q['checks'])==set(WORKER_CHECKS) and all(v is True for v in q['checks'].values()) and
        q.get('hardware_execution') is False and q.get('secure_recovery_proved') is False and
        q.get('full_acceptance') is False)


def observe_worker(data):
    records=rows(data,'SECURITY_CRYPTO_WORKER_RETIRED',WORKER_FIELDS+['scope'],('scope',))
    parents=rows(data,'PARENT_AUTH_RETIRED','generation fault notification_error scope irq'.split(),('scope',))
    q=records[0] if len(records)==1 else None;p=parents[0] if len(parents)==1 else None
    checks=dict(typed_complete=False,parent_snapshot=False,retirement_order=False,balanced=False,
        quiet=False,owner=False,last_result=False)
    if q and p:
        checks['typed_complete']=(q['version']==1 and q['irq']==0 and
            q['scope']=='boot-worker-handle-not-engine-or-future-fence' and
            all(type(q[k]) is int and 0<=q[k]<2**32 for k in WORKER_FIELDS if k!='owner'))
        checks['parent_snapshot']=(0<q['generation']==p['generation']<2**32 and p['irq']==0 and
            p['scope']=='adapter-not-full-SM')
        checks['retirement_order']=(data.find(b'[AUDIOCTRL] SECURITY_CRYPTO_WORKER_RETIRED ')<
            data.find(b'[AUDIOCTRL] PARENT_AUTH_RETIRED '))
        checks['balanced']=(q['requested']==q['allocated']+q['create_failed']==q['serial'] and
            q['allocated']==q['deleted']+q['already_gone']==q['freed'])
        checks['quiet']=q['pending']==q['faults']==q['rejected']==q['last_free']==0
        checks['owner']=(0<=q['owner']<2**31 if q['requested'] else q['owner']==-1)
        expected={0,0x0200020a} if q['deleted'] and q['already_gone'] else (
            {0x0200020a} if q['already_gone'] else {0})
        checks['last_result']=q['last_delete'] in expected
    snapshot=all(checks.values());exercised=bool(q and q['freed']>0)
    return dict(version=1,record=q,parent=p,checks=checks,retirement_snapshot_pass=snapshot,
        observation_pass=snapshot and exercised,handle_retirement_exercised=exercised,
        status='OBSERVED' if snapshot and exercised else 'NOT_EXERCISED' if snapshot else 'FAIL_OR_MISSING',
        delete_failure_exercised=False,free_failure_exercised=False,
        per_worker_parent_identity_proved=False,controller_producer_fence_proved=False,
        secure_recovery_proved=False,full_acceptance=False)


def campaign(path,crypto_worker=False):
    if type(crypto_worker) is not bool:raise ValueError('typed explicit worker observation required')
    path=Path(path);meta=json.loads((path/'campaign.json').read_text());boards={};inputs={}
    if len(meta['expected_boards'])!=2:raise ValueError('two actual boards required')
    contracts=[e.get('security_hci_node_version',0) for e in meta['expected_boards'].values()]
    if any(type(v) is not int or v not in (0,1) for v in contracts) or len(set(contracts))!=1:
        raise ValueError('paired typed native node ownership required')
    node_contract=contracts[0];nodes=[]
    if crypto_worker:
        if node_contract!=1 or any(type(e.get('crypto_worker_custody_version')) is not int or
            e['crypto_worker_custody_version']!=1 for e in meta['expected_boards'].values()):
            raise ValueError('explicit paired worker1/native-node1 capture contract required')
    for sn,e in meta['expected_boards'].items():
        build=Path(e['build']);m=json.loads((build/'manifest.json').read_text())
        context_version=context_declared(e,m)
        if context_version and not context_compiled_valid(json.loads((build/'hci-context-link-audit.json').read_text())):
            raise ValueError('missing compiled HCI encryption context audit1')
        for src in (e,m):
            if (type(src.get('security_hci_event_version')) is not int or src['security_hci_event_version']!=1 or
                type(src.get('security_hci_owner_version')) is not int or src['security_hci_owner_version']!=2):
                raise ValueError('matched typed internal HCI event1 and four-class owner2 required')
        if not verify(build/'manifest.json','build')['pass']:raise ValueError('unverified build inputs')
        a=json.loads((build/'hci-event-link-audit.json').read_text())
        if type(m.get('security_hci_node_version',0)) is not int or m.get('security_hci_node_version',0)!=node_contract:
            raise ValueError('node build/capture version mismatch')
        if node_contract:
            n=json.loads((build/'hci-node-link-audit.json').read_text())
            if not node_audit_valid(n) or a.get('node_gate_version')!=1:raise ValueError('missing compiled native node1 audit')
        if not compiled_valid(a):raise ValueError('missing compiled internal-event audit1')
        if crypto_worker:
            if type(m.get('crypto_worker_custody_version')) is not int or m['crypto_worker_custody_version']!=1:
                raise ValueError('matched compiled crypto-worker1 contract required')
            if not worker_audit_valid(json.loads((build/'crypto-worker-link-audit.json').read_text())):
                raise ValueError('missing complete compiled worker1 audit')
        if type(e.get('node')) is not int or e['node'] not in (1,2) or m['control_node']!=e['node']:raise ValueError('typed actual PCM node required')
        nodes.append(e['node']);raw=(path/(sn+'.uart.bin')).read_bytes()
        data,selection=campaign_boot_epoch(path/(sn+'.uart.bin'),path/'campaign.json',e['node']-1)
        q=observe(data);q['checks']['reset_window_clean']=not selection['has_failure_or_exception']
        if context_version:
            q['encryption_context']=observe_context(data)
            q['observation_pass'] &= q['encryption_context']['observation_pass']
        q['observation_pass'] &= q['checks']['reset_window_clean']
        if not q['checks']['reset_window_clean']:q['status']='FAIL_OR_MISSING'
        if node_contract:
            q['native_nodes']=observe_nodes(data);q['observation_pass'] &= q['native_nodes']['observation_pass']
        if crypto_worker:
            w=observe_worker(data);w['checks']['reset_window_clean']=q['checks']['reset_window_clean']
            w['retirement_snapshot_pass'] &= w['checks']['reset_window_clean']
            w['observation_pass'] &= w['checks']['reset_window_clean']
            if not w['checks']['reset_window_clean']:w['status']='FAIL_OR_MISSING'
            q['crypto_worker']=w;q['observation_pass'] &= w['observation_pass']
        q['selection']=selection;boards[sn]=q
        inputs[sn]=dict(raw_sha256=hashlib.sha256(raw).hexdigest(),selected_sha256=hashlib.sha256(data).hexdigest())
    if sorted(nodes)!=[1,2]:raise ValueError('distinct G0/T1 node identities required')
    result=dict(version=2 if node_contract else 1,scope=__doc__,boards=boards,inputs=inputs,observation_pass=all(q['observation_pass'] for q in boards.values()),full_acceptance=False)
    if crypto_worker:result['crypto_worker_observation_version']=1
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('campaign',type=Path)
    p.add_argument('--crypto-worker',action='store_true',help='also require compiled worker1 and nonempty balanced worker retirement on both boards')
    a=p.parse_args()
    try:q=campaign(a.campaign,a.crypto_worker)
    except (ValueError,OSError,KeyError,TypeError) as e:q=dict(observation_pass=False,error=str(e),full_acceptance=False)
    print(json.dumps(q,indent=2));return 0 if q['observation_pass'] else 1


if __name__=='__main__':raise SystemExit(main())
