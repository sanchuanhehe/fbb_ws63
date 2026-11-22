"""Synthetic counterexamples for the physical fixture observer; no devices."""
import unittest
import copy
import tempfile
import json
import hashlib
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path
from prehost_failure_campaign import rpc_script,rpc_result,initial_binding,capture_initial
from prehost_failure_evidence import observe,trigger_proof,pc_value,parent_entry_prefix,initial_timeout_operands,initial_timeout_capture,parent_observe_capture


def uart():
    lines=['CONNECTION id=65535 state=2 reason=0 irq=0',
        'FAIL where=prehost_parent_down code=0xfffffffd stage=4',
        'PREBIND_RETIRED generation=1 queued=0 delivered=0 discarded=0 scope=lifetime irq=0',
        'TM_RETIRED generation=1 queued=0 delivered=0 discarded=0 cancelled=0 rejected=0 scope=lifetime irq=0']
    for tag,scope in (('CONNECTION','connection-state-only'),('SERVICE_NOTIFICATIONS','ssap-callbacks'),
            ('SECURITY_NOTIFICATIONS','auth-encryption-callbacks'),('PARAMETER_NOTIFICATIONS','parameter-callbacks')):
        lines.append(f'{tag}_RETIRED submitted=1 completed=1 rejected=0 pending=0 high=1 faults=0 producer=15 consumer=9 scope={scope} irq=0')
    lines+=['HCI_QUEUE_RETIRED generation=1 acb=65535 queued=0 executed=0 discarded=0 cancelled=0 rejected=0 pending=0 invalid=0 context_errors=0 producer=0 consumer=0 scope=global-queues irq=0',
        'HCI_COMMANDS_RETIRED submitted=1 retired=1 removed=1 cleared=0 pending=0 high=1 faults=0 owner=15 scope=selected-command-nodes-v3 irq=0',
        'HCI_TIMERS_RETIRED created=1 create_failed=0 queued=0 executed=0 cancelled=0 deleted=1 stale=0 failures=0 pending=0 high=1 owner=15 scope=selected-command-timers irq=0',
        'PARTIAL_CONTROL_RETIRED generation=1 conn=65535 acquired=0 pcm_attached=0 irq=0']
    return b''.join(b'[AUDIOCTRL] '+s.encode()+b'\r\n' for s in lines)


def tape(client='23121301'):
    peer='23121305' if client=='23121301' else '23121301';address=0x37124c
    cmds=[(client,f'bp {address:#x} 2 hw',''),(client,'resume',''),
        (client,'reg pc','pc (/32): 0x0037124c'),
        (peer,'adapter assert srst; echo NEG_PEER_FAULT_ASSERTED','NEG_PEER_FAULT_ASSERTED'),
        (client,'reg pc','pc (/32): 0x0037124c'),(client,f'rbp {address:#x}',''),(client,'resume',''),
        (peer,'adapter deassert srst; echo NEG_FINAL_RELEASED','NEG_FINAL_RELEASED')]
    return dict(version=1,client=client,peer=peer,breakpoint_address=address,
        operations=[dict(serial=s,command=c,response=v,host_s=i if i<7 else 51) for i,(s,c,v) in enumerate(cmds)],
        terminal=True,trigger=dict(observed=True,pc=address,resumed_after_peer_assertion=True),
        observation_seconds_after_resume=45,cleanup=['released_reset:'+peer],servers={client:[dict(exit=0)],peer:[dict(exit=0)]})


class Prehost(unittest.TestCase):
    def test_complete_local_failure_is_neither_pcm_nor_automatic_recovery(self):
        q=observe(uart());self.assertTrue(q['local_cleanup_observation_pass']);self.assertFalse(q['full_acceptance'])

    def test_missing_partial_unknown_stays_failed(self):
        data=uart().split(b'[AUDIOCTRL] PARTIAL_CONTROL_RETIRED')[0]
        self.assertFalse(observe(data)['local_cleanup_observation_pass'])

    def test_connected_bound_or_pending_debt_cannot_be_called_never_connected(self):
        for old,new in ((b'id=65535 state=2',b'id=0 state=1'),(b'acquired=0',b'acquired=1'),
                        (b'pcm_attached=0',b'pcm_attached=1'),(b'pending=0 high=1',b'pending=1 high=1'),
                        (b'faults=0 producer',b'faults=1 producer'),(b'consumer=9',b'consumer=0'),
                        (b'scope=ssap-callbacks',b'scope=unknown')):
            with self.subTest(old=old):self.assertFalse(observe(uart().replace(old,new))['local_cleanup_observation_pass'])

    def test_duplicate_malformed_or_missing_notification_fails(self):
        lines=uart().splitlines(keepends=True)
        with self.assertRaises(ValueError):observe(uart().replace(b'pending=0 high=1',b'pending=0 pending=0 high=1'))
        self.assertFalse(observe(uart()+lines[4])['local_cleanup_observation_pass'])
        self.assertFalse(observe(b''.join(lines[:4]+lines[5:]))['local_cleanup_observation_pass'])

    def test_real_failure_must_precede_retirement_and_auth_pcm_is_absent(self):
        for extra in (b'[AUDIOCTRL] PARENT_AUTH_INITIAL state=1\n',b'[AUDIOPCM] SOURCE_RUN version=1\n',
                      b'[AUDIOCTRL] PCM_READY role=0\n',b'APP|exception: example\n'):
            self.assertFalse(observe(uart()+extra)['local_cleanup_observation_pass'])
        lines=uart().splitlines(keepends=True)
        self.assertFalse(observe(lines[-1]+b''.join(lines[:-1]))['local_cleanup_observation_pass'])

    def test_explicit_hardware_order_in_both_physical_roles(self):
        for client in ('23121301','23121305'):self.assertTrue(trigger_proof(tape(client)))

    def test_reset_before_halt_or_pc_mismatch_is_not_valid_trigger(self):
        for transform in ('pc','order','peer_release','g_reset','duration','cleanup','live_server','rpc_error','empty_servers','bad_time'):
            q=tape()
            if transform=='pc':q['operations'][4]['response']='pc (/32): 0x00370000'
            elif transform=='order':q['operations'][2],q['operations'][3]=q['operations'][3],q['operations'][2]
            elif transform=='peer_release':q['operations'][4]['serial']=q['peer'];q['operations'][4]['command']='adapter deassert srst'
            elif transform=='g_reset':q['operations'][4]['command']='adapter assert srst'
            elif transform=='duration':q['operations'][-1]['host_s']=50
            elif transform=='cleanup':q['cleanup'].append('unknown_reset')
            elif transform=='live_server':q['servers'][q['client']][0].pop('exit')
            elif transform=='rpc_error':q['operations'][0]['reply_ok']=False
            elif transform=='empty_servers':q['servers']={}
            elif transform=='bad_time':q['operations'][0]['host_s']=float('nan')
            with self.subTest(transform=transform):
                try:self.assertFalse(trigger_proof(q))
                except KeyError:pass # missing terminal state also fails closed

    def test_echo_capture_status_and_restricted_internal_commands(self):
        self.assertIn('capture {adapter assert srst; echo HELD}',rpc_script('adapter assert srst; echo HELD'))
        self.assertEqual(rpc_result('OK:HELD\n'),'HELD\n')
        self.assertEqual(rpc_result('OK:'),'')
        for bad in ('ERROR:halt timed out','','HELD\n'):
            with self.assertRaises(RuntimeError):rpc_result(bad)
        for bad in ('','x\x1ay','echo {x}','echo x\nshutdown'):
            with self.assertRaises(ValueError):rpc_script(bad)

    def test_unambiguous_real_pc_response(self):
        self.assertEqual(pc_value('pc (/32): 0x0037124c\n'),0x37124c)
        for bad in ('','pc (/32): 0x00000000','pc (/32): 0x100000000','pc (/32): 0x123\npc (/32): 0x234'):
            with self.assertRaises(ValueError):pc_value(bad)


class ParentPrefix(unittest.TestCase):
    def entries(self):
        return [dict(version=1,index=i,generation=1,kind=k,stage=3 if i<2 else 4,
            conn=65535 if i<2 else 0,connected=int(i==3),a=1 if i==2 else 0,
            b=251 if i==3 else 0,capture_us=t,tid=15 if i<2 else 9,irq=0)
            for i,(k,t) in enumerate(((1,1000),(2,1060),(3,1211000),(4,1280000)))]

    def raw(self,entries=None,**changes):
        e=self.entries() if entries is None else entries
        h=dict(version=1,generation=1,capacity=8,used=len(e),omitted=0,invalid=0,
            zero_clock=0,scope='first-retired-prefix',irq=0);h.update(changes)
        def line(tag,q):return '[AUDIOCTRL] '+tag+' '+' '.join(f'{k}={v}' for k,v in q.items())+'\n'
        return (line('PARENT_ENTRY_SCOPE',h)+''.join(line('PARENT_ENTRY',q) for q in e)).encode()

    def test_outgoing_and_incoming_have_local_intervals_but_never_PCM_pass(self):
        q=parent_entry_prefix(self.raw());self.assertTrue(q['complete']);self.assertFalse(q['full_acceptance'])
        self.assertEqual(q['local_intervals_us'],dict(request_to_return=60,request_to_connected=1210000,connected_to_info=69000))
        incoming=self.entries()[2:]
        for i,e in enumerate(incoming):e['index']=i
        q=parent_entry_prefix(self.raw(incoming));self.assertTrue(q['complete'])
        self.assertFalse(q['local_API_request_observed']);self.assertIsNone(q['API_return_raw'])
        self.assertIsNone(q['local_intervals_us']['request_to_return'])
        self.assertEqual(q['local_intervals_us']['connected_to_info'],69000)

    def test_prelock_copy_order_and_callback_before_API_return_are_legal(self):
        e=self.entries();e[2]['capture_us']=1020;e[3]['capture_us']=1080
        e=[e[2],e[0],e[1],e[3]]
        for i,v in enumerate(e):v['index']=i
        q=parent_entry_prefix(self.raw(e));self.assertTrue(q['complete'])
        self.assertEqual(q['local_intervals_us'],dict(request_to_return=60,request_to_connected=20,connected_to_info=60))

    def test_missing_duplicate_and_malformed_records_fail_closed(self):
        for raw in (b'',self.raw()+self.raw(),self.raw().replace(b'index=0',b'index=0 index=0'),
                    self.raw().replace(b'capture_us=1000',b'capture_us=x'),self.raw()[:-2]):
            self.assertFalse(parent_entry_prefix(raw)['complete'])

    def test_overflow_empty_and_zero_clock_are_not_complete_evidence(self):
        for kw in ({'omitted':1},{'invalid':1},{'zero_clock':1},{'capacity':9},{'used':9}):
            self.assertFalse(parent_entry_prefix(self.raw(**kw))['complete'])
        self.assertFalse(parent_entry_prefix(self.raw([]))['complete'])

    def test_typed_owner_and_capture_fields_reject_old_or_invalid_records(self):
        for key,value in (('generation',2),('irq',1),('capture_us',0),('tid',0),('a',2**32),('kind',6),('conn',65536)):
            e=self.entries();e[0][key]=value
            self.assertFalse(parent_entry_prefix(self.raw(e))['complete'])

    def test_ambiguous_or_reversed_intervals_remain_null(self):
        e=self.entries();e[1]['capture_us']=999
        q=parent_entry_prefix(self.raw(e));self.assertTrue(q['complete'])
        self.assertIsNone(q['local_intervals_us']['request_to_return'])
        e=self.entries();e.append(dict(e[0],index=4))
        q=parent_entry_prefix(self.raw(e));self.assertTrue(q['complete'])
        self.assertIsNone(q['local_intervals_us']['request_to_return'])
        self.assertIsNone(q['local_intervals_us']['request_to_connected'])


class InitialBinding(unittest.TestCase):
    def test_wrong_device_count_retry_or_window_rejected_before_build_access(self):
        q=json.loads((Path(__file__).parent/'configs/pcm-parent-timeout.json').read_text())
        for k,v in [('T','23121309'),('G','23121301'),('attempts',2),('attempts',True),('retries',1),('boot_wait_s',30),('trigger_wait_s',40),('retire_observe_s',0),('version',False)]:
            bad=copy.deepcopy(q);bad[k]=v
            with self.subTest(k=k,v=v),tempfile.TemporaryDirectory() as d:
                p=Path(d)/'binding.json';p.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):initial_binding(p)


class InitialTimeoutOperands(unittest.TestCase):
    def fixture(self,last=100,delta=481):
        mask=0x3fffffff;env=0xa30000
        contract=dict(version=1,disc_entry=0x35591e,callers=[dict(return_pc=0x3559b4)],mask=mask,half=0x20000000,
            memory_fields={'handle44':(44,2),'timeout70':(70,2),'interval84':(84,4),'flag96':(96,1),'last120':(120,4)})
        values=dict(handle44=0,timeout70=1000,interval84=80,flag96=0,last120=last)
        memory={k:dict(address=env+off,size=size,bytes=list(values[k].to_bytes(size,'little'))) for k,(off,size) in contract['memory_fields'].items()}
        regs=dict(pc=contract['disc_entry'],ra=0x3559b4,a0=env,a1=28,a2=480,a3=mask,a4=(-delta)&mask,a5=last,a6=0x20000000,mstatus=0)
        return dict(registers=regs,memory=memory),contract

    def test_strict_boundary_wrap_and_no_hardware_claim(self):
        for last,delta in [(100,481),(0x3fffff00,481),(100,1000)]:
            r,c=self.fixture(last,delta);q=initial_timeout_operands(r,c)
            self.assertTrue(q['initial_timeout_predicate_matches']);self.assertEqual(q['original_forward_delta_ticks'],delta)
            self.assertEqual(q['decision_clock_mod30_derived'],(last+delta)&0x3fffffff)
            self.assertFalse(q['hardware_trigger_proven']);self.assertFalse(q['full_acceptance'])
        for delta in (0,479,480,0x20000000,0x3fffffff):
            r,c=self.fixture(delta=delta);self.assertFalse(initial_timeout_operands(r,c)['initial_timeout_predicate_matches'])

    def test_wrong_context_state_bytes_or_compare_operand_cannot_pass(self):
        good,c=self.fixture()
        for key,value in [('pc',0x355920),('ra',0x1234),('a0',0xa90000),('a0',0xa30002),('a1',7),('a2',479),('a3',0xffffffff),('a5',101),('a6',1),('mstatus',8),('pc',True)]:
            bad=copy.deepcopy(good);bad['registers'][key]=value
            with self.subTest(key=key,value=value):self.assertFalse(initial_timeout_operands(bad,c)['initial_timeout_predicate_matches'])
        for key,value in [('address',0xa30000),('size',8),('bytes',[80,0,0,256])]:
            bad=copy.deepcopy(good);bad['memory']['interval84'][key]=value
            self.assertFalse(initial_timeout_operands(bad,c)['initial_timeout_predicate_matches'])
        bad=copy.deepcopy(good);bad['memory']['flag96']['bytes']=[1]
        self.assertFalse(initial_timeout_operands(bad,c)['initial_timeout_predicate_matches'])


class InitialCaptureProvenance(unittest.TestCase):
    def fixture(self,path):
        T,G='23121301','23121305';raw,g=InitialTimeoutOperands().fixture();ta=0x35d13c;ga=g['disc_entry']
        code={n:dict(address=a,size=2,hex='0100') for n,a in
            [('evt_task_gle_acb_check_timeout',ga+64),('evt_task_gle_acb_disc_without_terminate',ga),('evt_task_gle_initiate_parse_con_ind',ta)]}
        g['code']=code;t=copy.deepcopy(g);t['code']['evt_task_gle_acb_disc_without_terminate']['address']=0x35598e
        cfg=dict(T=T,G=G,attempts=1,retries=0,retire_observe_s=20,boards={T:dict(build='T'),G:dict(build='G')})
        cfgbytes=json.dumps(cfg).encode();tool=b'fixed captured tool';(path/'driver.py').write_bytes(tool)
        ops=[]
        def add(sn,cmd,response=''):
            ops.append(dict(serial=sn,command=cmd,response=response,reply_ok=True,host_s=len(ops)/100))
        for sn in (T,G):add(sn,'adapter assert srst; echo INITIAL_RESET_ASSERTED')
        add(T,'adapter deassert srst; echo INITIAL_T_RELEASED')
        def dump(sn,name):
            v=code[name];p=path/(sn+'-'+name+'.bin');p.write_bytes(bytes.fromhex(v['hex']))
            add(sn,f'ws63_ap1_dump {p} {v["address"]:#x} {v["size"]}')
        dump(T,'evt_task_gle_initiate_parse_con_ind');add(T,f'bp {ta:#x} 2 hw');add(T,'resume')
        add(G,'adapter deassert srst; echo INITIAL_G_RELEASED')
        dump(G,'evt_task_gle_acb_check_timeout');dump(G,'evt_task_gle_acb_disc_without_terminate');add(G,f'bp {ga:#x} 2 hw');add(G,'resume')
        add(T,'reg pc',f'pc (/32): {ta:#x}');held_s=ops[-1]['host_s']
        for n,v in raw['registers'].items():add(G,'reg '+n,f'{n} (/32): {v:#x}')
        add(G,'ws63_ap1_sync_dcache');add(G,'targets WS63.ap1')
        for v in raw['memory'].values():add(G,f'echo FIELD=[read_memory {v["address"]:#x} 8 {v["size"]}]','FIELD='+' '.join(hex(x) for x in v['bytes']))
        add(G,'targets WS63.cpu')
        for n,v in raw['registers'].items():add(G,'reg '+n,f'{n} (/32): {v:#x}')
        trigger_s=ops[-1]['host_s']
        add(T,f'rbp {ta:#x}');add(G,f'rbp {ga:#x}');add(G,'resume');add(T,'resume')
        uart=b'[AUDIOPCM] BOOT node=1\n[AUDIOCTRL] BOOT node=1\n'+ParentPrefix().raw()
        for sn in (T,G):(path/(sn+'.uart.bin')).write_bytes(uart)
        m=dict(mode='initial-acb-timeout',binding=cfg,contracts={G:g,T:t},source_commit='f'*40,
            binding_sha256=hashlib.sha256(cfgbytes).hexdigest(),terminal=True,no_flash=True,
            operations=ops,servers={sn:[dict(exit=0)] for sn in (T,G)},
            native_trigger=dict(raw,after_cache_sync=raw['registers'],host_s=trigger_s),held_trigger=dict(pc=ta,host_s=held_s),
            retirement_observation_s=20,finished_host_s=21,reset_offsets={T:0,G:0},
            uart_sha256={sn:hashlib.sha256(uart).hexdigest() for sn in (T,G)},
            cleanup=['removed_owned_breakpoint:'+T,'removed_owned_breakpoint:'+G,'resumed_owned_halt:'+G,'resumed_owned_halt:'+T])
        return m,{G:g,T:t},tool,cfgbytes

    def test_complete_trace_is_controlled_only_and_each_missing_proof_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);good,c,tool,cfg=self.fixture(p)
            def git(cmd,**kw):return tool if cmd[-1].endswith('prehost_failure_campaign.py') else cfg
            def linked(build):return c['23121301' if Path(build).name=='T' else '23121305']
            with patch('prehost_failure_evidence.subprocess.check_output',side_effect=git),patch('prehost_failure_evidence.initial_timeout_linked',side_effect=linked):
                for kind in ('good','PC','register_response','memory_response','mutated_memory','extra_write','reset','short_observation','live_server','missing_peer_hold','backwards_time','RPC_error','code','UART','source'):
                    m=copy.deepcopy(good)
                    if kind=='PC':m['native_trigger']['registers']['pc']+=2
                    if kind=='register_response':next(x for x in m['operations'] if x['command']=='reg a1')['response']='a1 (/32): 0x7'
                    if kind=='memory_response':next(x for x in m['operations'] if x['command'].startswith('echo FIELD='))['response']='FIELD=0xff 0xff'
                    if kind=='mutated_memory':m['native_trigger']['memory']['flag96']['bytes']=[1]
                    if kind=='extra_write':m['operations'][-1]['command']='mww 0xa30000 0'
                    if kind=='reset':m['operations'][-1]['command']='adapter assert srst'
                    if kind=='short_observation':m['finished_host_s']=19
                    if kind=='live_server':m['servers']['23121305'][0].pop('exit')
                    if kind=='missing_peer_hold':m['held_trigger']['pc']+=2
                    if kind=='backwards_time':m['operations'][-1]['host_s']=0
                    if kind=='RPC_error':m['operations'][0]['reply_ok']=False
                    if kind=='code':(p/'23121305-evt_task_gle_acb_check_timeout.bin').write_bytes(b'00')
                    if kind=='UART':m['uart_sha256']['23121301']='0'*64
                    if kind=='source':(p/'driver.py').write_bytes(b'wrong tool')
                    (p/'campaign.json').write_text(json.dumps(m))
                    try:result=initial_timeout_capture(p);ok=result['controlled_original_branch_observed']
                    except (ValueError,KeyError):ok=False
                    with self.subTest(kind=kind):
                        self.assertEqual(ok,kind=='good')
                        if kind=='good':self.assertFalse(result['natural_failure_reproduced']);self.assertFalse(result['full_acceptance'])
                    (p/'23121305-evt_task_gle_acb_check_timeout.bin').write_bytes(bytes.fromhex('0100'));(p/'driver.py').write_bytes(tool)


class NormalParentWatchDriver(unittest.TestCase):
    def run_fake(self,path,unexpected=False):
        clock=[0.];calls=[];resets=set();state={};bp={};current=[None];pc=0x340010
        T,G='23121301','23121305'
        q=json.loads((Path(__file__).parent/'configs/pcm-parent-observe.json').read_text())
        for sn,n in ((T,1),(G,2)):
            b=path/f'build{n}';b.mkdir();(b/'manifest.json').write_text(json.dumps(dict(control_node=n)))
            q['boards'][sn]['build']=str(b)
        binding=path/'binding.json';binding.write_text(json.dumps(q));(path/'artifacts/ws63-audio').mkdir(parents=True)
        code={name:dict(address=a,size=2,hex='0100') for name,a in
            [('evt_task_gle_acb_check_timeout',0x3559ce),('evt_task_gle_acb_disc_without_terminate',0x35598e),('evt_task_gle_initiate_parse_con_ind',0x35d13c)]}
        contracts={sn:dict(code=code,disc_entry=code['evt_task_gle_acb_disc_without_terminate']['address']) for sn in (T,G)}
        class Session:
            def __init__(self,out):self.out=out;self.data={T:bytearray(),G:bytearray()};current[0]=self
            def __enter__(self):return self
            def __exit__(self,*args):
                for sn,raw in self.data.items():(self.out/(sn+'.uart.bin')).write_bytes(raw)
            def collect(self,seconds):clock[0]+=seconds
        def factory(hs,out,m,save,start,servers):
            class Debug:
                def __init__(self,sn):
                    self.sn=sn;self.proc=SimpleNamespace(pid=100,returncode=None);self.record={}
                    m['servers'].setdefault(sn,[]).append(self.record);servers[sn]=self
                def close(self):self.proc.returncode=0;self.record['exit']=0
                def command(self,cmd):
                    sn=self.sn;calls.append((sn,cmd,set(resets),clock[0]));response=''
                    if cmd.startswith('adapter assert'):resets.add(sn);state[sn]='reset';response='CAPTURE_RESET_ASSERTED\n'
                    elif cmd.startswith('adapter deassert'):
                        resets.remove(sn);state[sn]='running';response='CAPTURE_RESET_RELEASED\n'
                        current[0].data[sn].extend(f'[AUDIOPCM] BOOT node={1 if sn==T else 2}\n[AUDIOCTRL] READY node={1 if sn==T else 2}\n'.encode())
                    elif 'halt' in cmd:state[sn]='halted'
                    elif cmd=='resume':state[sn]='running'
                    elif cmd.startswith('reg pc'):response=f'pc (/32): {0x345678 if unexpected and T not in resets else pc:#x}\n'
                    elif cmd.startswith('poll;'):
                        if unexpected and T not in resets:state[sn]='halted'
                        response='STATE='+state[sn]+'\n'
                    elif cmd.startswith('ws63_ap1_dump '):Path(cmd.split()[1]).write_bytes(bytes.fromhex('0100'))
                    elif cmd.startswith('bp '):bp[sn]=cmd
                    elif cmd.startswith('rbp '):bp.pop(sn,None)
                    elif cmd=='bp':response=bp.get(sn,'')
                    m['operations'].append(dict(serial=sn,command=cmd,response=response,reply_ok=True,host_s=clock[0]));return response
            return Debug
        def boundary(session,sn,log):
            self.assertIn(sn,resets);session.collect(.6)
            return dict(version=1,offset=0,uart_offsets={T:0,G:0},held_observed_s=.6,quiet_observed_s=.6)
        with patch('prehost_failure_campaign.ROOT',path),patch('prehost_failure_campaign.initial_binding',return_value=(q,contracts)),patch('prehost_failure_campaign.debug_factory',side_effect=factory),patch('hardware_session.Session',Session),patch('control_campaign.held_reset_boundary',side_effect=boundary),patch('prehost_failure_campaign.time.monotonic',side_effect=lambda:clock[0]),patch('prehost_failure_campaign.subprocess.check_output',return_value='f'*40):
            result=capture_initial('capture',binding)
        m=json.loads((path/'artifacts/ws63-audio/capture/campaign.json').read_text())
        return result,m,calls

    def test_normal_watch_arms_before_peer_and_never_halts_T_or_retries(self):
        with tempfile.TemporaryDirectory() as d:
            result,m,calls=self.run_fake(Path(d));self.assertEqual(result,0)
            self.assertTrue(m['native_disconnect_not_observed']);self.assertFalse(m['forced_peer_hold']);self.assertEqual(m['native_trigger'],{})
            self.assertGreaterEqual(m['observation_end_host_s']-m['observation_begin_host_s'],40)
            self.assertEqual(m['retirement_observation_s'],20)
            self.assertFalse(any(sn=='23121301' and ('halt' in cmd or cmd.startswith(('reg ','bp '))) for sn,cmd,_,_ in calls))
            arms=[x for x in calls if x[1].startswith('bp ')];self.assertEqual(len(arms),1);self.assertIn('23121301',arms[0][2])
            self.assertEqual(sum(cmd.startswith('adapter assert') for _,cmd,_,_ in calls),2)
            self.assertEqual(m['cleanup'],['removed_owned_breakpoint:23121305','resumed_owned_halt:23121305'])

    def test_unexpected_halt_never_becomes_timeout_or_gets_forced_resumed(self):
        with tempfile.TemporaryDirectory() as d:
            result,m,calls=self.run_fake(Path(d),True);self.assertEqual(result,2)
            self.assertIn('unexpected halt',m['error']);self.assertEqual(m['native_trigger'],{})
            self.assertFalse(any(cmd=='resume' and '23121301' not in held for _,cmd,held,_ in calls))
            self.assertTrue(any('unexpected halt retained' in x for x in m['cleanup']))


class NormalParentWatchEvidence(unittest.TestCase):
    def test_complete_readonly_watch_and_changed_trace_or_quality_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);_,good,_=NormalParentWatchDriver().run_fake(root);p=root/'artifacts/ws63-audio/capture'
            original=dict(full_acceptance=False,witness=(1,2),**{'pass':False});(p/'control-result.json').write_text(json.dumps(original))
            tool=(p/'driver.py').read_bytes();config=json.dumps(good['binding']).encode()
            def git(cmd,**kw):return tool if cmd[-1].endswith('prehost_failure_campaign.py') else config
            def epoch(path,campaign,node):return Path(path).read_bytes(),dict(test_fixture=True)
            with patch('prehost_failure_evidence.subprocess.check_output',side_effect=git),patch('prehost_failure_campaign.initial_binding',return_value=(good['binding'],good['contracts'])),patch('secure_pcm_evidence.campaign_boot_epoch',side_effect=epoch),patch('service_timing_evidence.periodic_body_capture',return_value=original):
                for kind in ('good','forced','T_halt','G_late_halt','extra_G_halt','wrong_cleanup_PC','short_window','extra_reset','bad_poll','RPC_error','backwards_time','live_process','bad_UART_hash','rewrite_quality','code'):
                    m=copy.deepcopy(good)
                    if kind=='forced':m['forced_peer_hold']=True
                    if kind=='T_halt':m['operations'][0]['command']='halt'
                    if kind=='G_late_halt':next(x for x in m['operations'] if x['command']=='poll on; halt; wait_halt 2000')['host_s']=45
                    if kind=='extra_G_halt':next(x for x in m['operations'] if x['command']=='poll; echo STATE=[WS63.cpu curstate]')['command']='poll on; halt; wait_halt 2000'
                    if kind=='wrong_cleanup_PC':m['end_observation_halt_pc']+=2
                    if kind=='short_window':m['observation_end_host_s']=m['observation_begin_host_s']+39
                    if kind=='extra_reset':m['operations'][-1]['command']='adapter assert srst'
                    if kind=='bad_poll':next(x for x in m['operations'] if x['command']=='poll; echo STATE=[WS63.cpu curstate]')['response']='STATE=halted'
                    if kind=='RPC_error':m['operations'][0]['reply_ok']=False
                    if kind=='backwards_time':m['operations'][-1]['host_s']=0
                    if kind=='live_process':m['servers']['23121305'][-1].pop('exit')
                    if kind=='bad_UART_hash':m['uart_sha256']['23121301']='0'*64
                    if kind=='rewrite_quality':(p/'control-result.json').write_text(json.dumps(dict(original,**{'pass':True})))
                    if kind=='code':(p/'23121305-evt_task_gle_acb_check_timeout.bin').write_bytes(b'00')
                    (p/'campaign.json').write_text(json.dumps(m))
                    try:r=parent_observe_capture(p);ok=r['normal_parent_observation_complete']
                    except (ValueError,KeyError,IndexError):ok=False
                    with self.subTest(kind=kind):
                        self.assertEqual(ok,kind=='good')
                        if kind=='good':self.assertFalse(r['native_disconnect_observed']);self.assertFalse(r['historical_failure_closed']);self.assertFalse(r['full_acceptance']);self.assertFalse(r['original_periodic_result_pass'])
                    (p/'23121305-evt_task_gle_acb_check_timeout.bin').write_bytes(bytes.fromhex('0100'));(p/'control-result.json').write_text(json.dumps(original))


if __name__=='__main__':unittest.main()
