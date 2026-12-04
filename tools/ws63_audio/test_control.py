#!/usr/bin/env python3
"""Offline counterexamples: success flags alone cannot establish a control pass."""
import json
import ast
from pathlib import Path
import tempfile
import unittest
from analyze_control import analyze, iob_reject_payload, native_sed_map, parent_context_checks


class ResetBoundary(unittest.TestCase):
    def helpers(self):
        tree=ast.parse(Path(__file__).with_name('control_campaign.py').read_text())
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('reset_command','held_reset_boundary')]
        ns={'time':__import__('time')};exec(compile(ast.Module(body=nodes,type_ignores=[]),'<actual-reset-functions>','exec'),ns)
        return ns

    def test_drain_is_held_reset_boundary_not_process_launch_or_boot_search(self):
        ns=self.helpers()
        with tempfile.TemporaryDirectory() as folder:
            log=Path(folder)/'reset.log';log.write_bytes(b'');now=[0.0];inserted=[False]
            class Session:
                data={'23121301':bytearray(),'23121305':bytearray()}
                def collect(self,seconds):
                    now[0]+=seconds;log.write_bytes(b'CAPTURE_RESET_ASSERTED\n')
                    if now[0]>=0.25 and not inserted[0]:
                        self.data['23121301'].extend(b'[AUDIOCTRL] FAIL old interrupted prefix\n');inserted[0]=True
            session=Session();r=ns['held_reset_boundary'](session,'23121301',log,lambda:now[0])
            self.assertGreaterEqual(r['held_observed_s'],0.5);self.assertGreaterEqual(r['quiet_observed_s'],0.2)
            self.assertEqual(r['offset'],len(session.data['23121301']));self.assertGreater(r['offset'],0)
            session.data['23121301'].extend(b'[AUDIOPCM] BOOT actual\n[AUDIOCTRL] FAIL real post-boundary\n')
            self.assertIn(b'FAIL real',session.data['23121301'][r['offset']:])
            self.assertIn(b'FAIL old',session.data['23121301'][:r['offset']])

    def test_unverified_released_duplicate_and_noisy_boundaries_fail_closed(self):
        ns=self.helpers()
        for mode in ('absent','released','duplicate','noise'):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as folder:
                log=Path(folder)/'reset.log';log.write_bytes(b'');now=[0.0]
                class Session:
                    data={'23121301':bytearray()}
                    def collect(self,seconds):
                        now[0]+=seconds
                        content={'absent':b'','released':b'CAPTURE_RESET_ASSERTED\nCAPTURE_RESET_RELEASED\n',
                            'duplicate':b'CAPTURE_RESET_ASSERTED\nCAPTURE_RESET_ASSERTED\n','noise':b'CAPTURE_RESET_ASSERTED\n'}[mode]
                        log.write_bytes(content)
                        if mode=='noise':self.data['23121301'].extend(b'pending old bytes')
                with self.assertRaises(RuntimeError):ns['held_reset_boundary'](Session(),'23121301',log,lambda:now[0])

    def test_fault_reset_keeps_existing_short_hold(self):
        ns=self.helpers();hs=Path('/audited/openocd')
        initial=ns['reset_command'](hs,'23121301',True);fault=ns['reset_command'](hs,'23121301')
        self.assertIn('sleep 3000',initial[-1]);self.assertIn('CAPTURE_RESET_ASSERTED',initial[-1])
        self.assertEqual(fault[-1],'init; poll off; adapter assert srst; sleep 100; adapter deassert srst; sleep 100; shutdown')
        with self.assertRaises(ValueError):ns['reset_command'](hs,'foreign')

    def test_replay_requires_new_boundary_receipt_and_preserves_real_failures(self):
        from secure_pcm_evidence import campaign_child_epoch
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);sn='23121301';uart=root/(sn+'.uart.bin');campaign=root/'campaign.json';log=root/(sn+'.reset.log')
            prefix=b'[AUDIOCTRL] FAIL interrupted old instance\n'
            boot=b'[AUDIOPCM] BOOT actual\n[AUDIOCTRL] BOOT ws63-audio-control-node-1 actual\n'
            uart.write_bytes(prefix+boot);log.write_bytes(b'CAPTURE_RESET_ASSERTED\nCAPTURE_RESET_RELEASED\n')
            m={'expected_boards':{sn:{'node':1,'pcm_session_audit':True}},'reset_offsets':{sn:len(prefix)},
                'reset_boundary_version':1,'reset_boundaries':{sn:{'version':1,'offset':len(prefix),'held_observed_s':0.52,
                    'quiet_observed_s':0.22,'uart_offsets':{sn:len(prefix)}}},'reset_events':[{'serial':sn,'exit':0}]}
            campaign.write_text(json.dumps(m));selected,_=campaign_child_epoch(uart,campaign,0);self.assertEqual(selected,boot)
            uart.write_bytes(prefix+boot+b'[AUDIOCTRL] FAIL actual new instance\n')
            with self.assertRaises(ValueError):campaign_child_epoch(uart,campaign,0)
            uart.write_bytes(prefix+boot)
            for change in ('offset','marker','hold','version'):
                bad=json.loads(json.dumps(m));log.write_bytes(b'CAPTURE_RESET_ASSERTED\nCAPTURE_RESET_RELEASED\n')
                if change=='offset':bad['reset_offsets'][sn]=0
                elif change=='marker':log.write_bytes(b'CAPTURE_RESET_RELEASED\n')
                elif change=='hold':bad['reset_boundaries'][sn]['held_observed_s']=0.1
                else:bad['reset_boundary_version']=True
                campaign.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):campaign_child_epoch(uart,campaign,0)

class ControlEvidence(unittest.TestCase):
    def test_read_only_replay_preserves_original_and_creates_no_output(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder);original=out/'control-result.json';original.write_bytes(b'original retained bytes\n')
            (out/'campaign.json').write_text(json.dumps({'expected_boards':{'301':{'node':1}}}))
            (out/'301.uart.bin').write_bytes(b'[AUDIOCTRL] BOOT ws63-audio-control-node-1\n')
            before={p:p.read_bytes() for p in out.iterdir()};destination=out/'separate.json'
            result=analyze(out,result_path=destination,write_result=False)
            self.assertFalse(result['pass']);self.assertEqual({p:p.read_bytes() for p in out.iterdir()},before)
            self.assertFalse(destination.exists())
            default=analyze(out,result_path=destination)
            self.assertEqual(default,result);self.assertTrue(destination.exists())
            self.assertEqual(original.read_bytes(),before[original])

    def test_fresh_pair_report_keeps_pcm_gate_and_requires_manifest(self):
        raw=(b'[AUDIOCTRL] BOOT ws63-audio-control-node-1\n'
             b'[AUDIOCTRL] SECURITY_FRESH_PAIR enabled=1 scope=remove-only-test-peer-before-connect irq=0\n'
             b'[AUDIOCTRL] PAIR_REMOVE_REQUEST initial_record=1 accepted=1 scope=only-test-peer irq=0\n'
             b'[AUDIOCTRL] PAIR_REMOVE_CONFIRMED api=0 callback=0 seen=1 native_absent=1 queues_quiet=1 foreign=0 irq=0\n'
             b'[AUDIOCTRL] PARENT_AUTH_INITIAL generation=1 conn=0 acb=0 auth=0 encrypted=0 protection=0 irq=0\n'
             b'[AUDIOCTRL] PARENT_AUTH_REQUEST generation=1 conn=0 acb=0 initiator=1 accepted=1 irq=0\n'
             b'[AUDIOCTRL] PARENT_AUTH_CONFIRMED generation=1 conn=0 acb=0 auth=1 encrypted=1 protection=3840 auth_seen=1 pair_seen=1 api=0 auth_status=0 pair_status=0 elapsed_us=1000 scope=parent-only irq=0\n'
             b'[AUDIOCTRL] SECURITY_COMMAND_QUEUE_RETIRED generation=1 submitted=1 executed=1 cancelled=0 rejected=0 pending=0 high=1 failures=0 stale=0 producer=-1 consumer=15 scope=selected-external-SM-not-timers irq=0\n'
             b'[AUDIOCTRL] SECURITY_TIMER_RETIRED generation=1 created=2 create_failed=0 queued=0 executed=0 cancelled=0 deleted=2 stale=0 failures=0 pending=0 high=1 freed=2 owner=15 scope=owned-SM-timers-not-full-generation irq=0\n'
             b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=1 fault=0 notification_error=0 scope=adapter-not-full-SM irq=0\n')
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)
            for flag,secure,old,new in ((True,True,b'',b''),(False,True,b'',b''),
                (True,False,b'',b''),(True,True,b'auth_seen=1',b'auth_seen=0'),
                (True,True,b'pending=0',b'pending=1')):
                (out/'campaign.json').write_text(json.dumps({'expected_boards':{'301':{
                    'node':1,'parent_fresh_pair_experiment':flag,'pcm_secure_experiment':secure}}}))
                (out/'301.uart.bin').write_bytes(raw.replace(old,new) if old else raw)
                destination=out/'reanalysis.json'
                result=analyze(out,result_path=destination);b=result['boards']['301']
                self.assertEqual(b['checks']['fresh_pair_manifest'],flag and secure)
                self.assertEqual(b['checks']['fresh_pair_selected_contract'],not old)
                self.assertEqual(b['checks']['fresh_pair_command_retirement'],old!=b'pending=0')
                self.assertFalse(b['fresh_pair_observation']['full_acceptance'])
                if secure:self.assertFalse(b['checks']['secure_pcm_acceptance_implemented'])
                self.assertFalse(result['pass'])
                self.assertTrue(destination.exists());self.assertFalse((out/'control-result.json').exists())

    def test_secure_boot_policy_never_proves_secure_pcm(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)
            for secure in (False,True):
                (out/'campaign.json').write_text(json.dumps({'expected_boards':{'301':{
                    'node':1,'pcm_session_audit':True,'pcm_secure_experiment':secure}}}))
                for label in ('plaintext','required-experimental','required',''):
                    raw=(f'[AUDIOPCM] BOOT ws63-audio-pcm-session-1 node=1 bytes=320 period_us=10000 buffer_us=60000 duration_us=3000000 security={label} time=LOCAL\n'
                         '[AUDIOCTRL] BOOT ws63-audio-control-node-1\n').encode()
                    (out/'301.uart.bin').write_bytes(raw)
                    result=analyze(out);checks=result['boards']['301']['checks']
                    self.assertEqual(checks['public_pcm_boot'],label==('required-experimental' if secure else 'plaintext'))
                    self.assertFalse(result['pass'])
                    if secure:self.assertFalse(checks['secure_pcm_acceptance_implemented'])

    def test_period_switch_cannot_inherit_single_channel_acceptance(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)
            for flag,marker in ((True,True),(True,False),(False,True)):
                (out/'campaign.json').write_text(json.dumps({'expected_boards':{'301':{
                    'node':1,'pcm_session_audit':True,'pcm_reconfigure_experiment':True,
                    'pcm_period_switch_experiment':flag}}}))
                (out/'301.uart.bin').write_bytes(b'[AUDIOCTRL] BOOT ws63-audio-control-node-1\n'+
                    b'[AUDIOPCM] RECONFIGURE_CONTRACT pcm_reconfigure=1\n'+
                    (b'[AUDIOPCM] PERIOD_SWITCH_CONTRACT pcm_period_switch=1\n' if marker else b''))
                result=analyze(out);checks=result['boards']['301']['checks']
                self.assertEqual(checks['period_switch_manifest'],flag==marker)
                self.assertFalse(checks['pcm_period_switch_acceptance_supported'])
                self.assertFalse(result['boards']['301']['pass'])

    def test_normal_reconfiguration_cannot_inherit_single_channel_verdict(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)
            for flag,marker in ((True,True),(True,False),(False,True)):
                (out/'campaign.json').write_text(json.dumps({'expected_boards':{'301':{
                    'node':1,'pcm_session_audit':True,'pcm_reconfigure_experiment':flag}}}))
                (out/'301.uart.bin').write_bytes(b'[AUDIOCTRL] BOOT ws63-audio-control-node-1\n'+
                    (b'[AUDIOPCM] RECONFIGURE_CONTRACT pcm_reconfigure=1\n' if marker else b''))
                result=analyze(out);checks=result['boards']['301']['checks']
                self.assertEqual(checks['reconfiguration_manifest'],flag==marker)
                self.assertFalse(checks['pcm_reconfiguration_evidence_supported'])
                self.assertFalse(result['boards']['301']['pass'])

    def test_state_partition_manifest_requires_actual_record(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)
            (out/'campaign.json').write_text(json.dumps({'expected_boards':{'301':{
                'node':1,'pcm_session_audit':True,'pcm_rx_state_audit':True}}}))
            raw=(b'[AUDIOPCM] BOOT fixture\n[AUDIOCTRL] BOOT ws63-audio-control-node-1\n'
                 b'[AUDIOPCM] RX_PUBLIC ingress=2 accepted=0 reject_state=2 used=0 irq=0\n')
            row=b'[AUDIOPCM] RX_STATE_REJECT total=2 fault=0 radio_lost=0 stopping=2 ready=0 other=0 irq=0\n'
            for suffix,ok in ((b'',False),(row,True),(row.replace(b'stopping=2',b'stopping=1'),False)):
                (out/'301.uart.bin').write_bytes(raw+suffix);result=analyze(out)
                self.assertEqual(result['boards']['301']['checks']['pcm_rx_state_partition'],ok)
                self.assertFalse(result['pass']) # partial model never certifies hardware

    def test_public_pcm_entry_cannot_inherit_control_only_verdict(self):
        with tempfile.TemporaryDirectory() as folder:
            out=Path(folder)
            for flag in (False,True):
                for marker in (False,True):
                    (out/'campaign.json').write_text(json.dumps({'expected_boards':{'301':{'node':1,'pcm_session_audit':flag}}}))
                    (out/'301.uart.bin').write_bytes(b'[AUDIOCTRL] BOOT ws63-audio-control-node-1\n'+(b'[AUDIOPCM] END\n' if marker else b''))
                    checks=analyze(out)['boards']['301']['checks']
                    self.assertEqual(checks['public_pcm_evidence_supported'],not(flag or marker))

    def test_event_map_same_group_and_readback(self):
        from map_evidence import event_map_checks,event_map_pair_matches
        def trace(role,anchor):
            log=b'IOB_OWNER_CLOSED epoch=1\n'+f'IOB_EVENT_MAPS generation=1 role={role} anchor={anchor} group=80 count=8 events=150 fault=0 irq=0\n'.encode()
            for i in range(8):
                remote=(anchor+i*80-(5 if role else 1))%2**30
                log+=f'IOB_EVENT_MAP sample={i} local={1000+i*80} event={i} remote={remote} fine=0 revision={1+role} instant=200 ref=10 age=500 span={6500 if role else 6000} before=1 after=1 native=0 map=ffffffffffffffffff0f irq=0\n'.encode()
            return log+b'[AUDIOCTRL] IOB_END role=0\n'
        for anchor in (1000,2**30-160,0):
            boards={}
            for role in (0,1):
                data=trace(role,anchor)
                checks,row=event_map_checks(data,role,{'start':{'remote':anchor}})
                self.assertTrue(all(checks.values()),checks);boards[role]={'event_maps':row}
                for old,new in ((b'after=1',b'after=0'),(b'native=0',b'native=-7'),(b'age=500',b'age=100001'),
                                (b'sample=0',b'sample=1'),(b'fine=0',b'fine=125'),(b'irq=0',b'irq=1'),
                                (b'events=150',b'events=7'),(b'IOB_OWNER_CLOSED',b'MISSING'),(b'count=8',b'count=7')):
                    self.assertFalse(all(event_map_checks(data.replace(old,new,1),role,{'start':{'remote':anchor}})[0].values()),(old,new))
            self.assertTrue(event_map_pair_matches(boards))
            boards[1]['event_maps']['samples'][0]['map']='feffffffffffffffff0f'
            self.assertFalse(event_map_pair_matches(boards))

    def test_event_map_missing_or_wrong_group(self):
        from map_evidence import event_map_checks,event_map_pair_matches
        self.assertFalse(all(event_map_checks(b'',0,{})[0].values()))
        self.assertFalse(event_map_pair_matches({}))
        a={'header':{'role':0,'anchor':1,'group':80},'samples':[]}
        b={'header':{'role':1,'anchor':81,'group':80},'samples':[]}
        self.assertFalse(event_map_pair_matches({0:{'event_maps':a},1:{'event_maps':b}}))

    def test_native_channel_owner_sequence(self):
        from lifecycle_evidence import channel_owner_checks
        log=(b'IOB_WIRE payload=00\n'
             b'IOB_OWNER_OPEN epoch=1 generation=1 accepted=1 native_owned=0 irq=0\n'
             b'IOB_START role=0\n'
             b'IOB_OWNER_READY epoch=1 generation=1 native_owned=1 irq=0 scope=link-not-PCM\n'
             b'IOB_OBSERVED role=0\n'
             b'IOB_OWNER_CLOSED epoch=1 generation=1 native_owned=0 retired=1 fault=0 irq=0\n'
             b'IOB_END unbound=1\n')
        self.assertTrue(all(channel_owner_checks(log).values()))
        for bad in (log+log,log.replace(b'fault=0',b'fault=-6'),log.replace(b'retired=1',b'retired=0'),
                    log.replace(b'IOB_START role=',b'missing '),log.replace(b'irq=0',b'irq=1',1),
                    log.replace(b'accepted=1 native_owned=0',b'accepted=1 native_owned=1')):
            self.assertFalse(all(channel_owner_checks(bad).values()))

    def test_pcm_retirement_verdict(self):
        from lifecycle_evidence import pcm_retirement_checks
        log=(b'PCM_PDU_RESULT x\nPCM_SDU_RESULT x\nPCM_PDU_VERDICT result=0 retired=1 irq=0\n'
             b'IOB_END x\nPARENT_RETIRED x\nLLCP_END x\nEND expected_rejection=1\n')
        self.assertTrue(all(pcm_retirement_checks(log,True).values()))
        self.assertFalse(all(pcm_retirement_checks(log,False).values()))
        for bad in (log.replace(b'retired=1',b'retired=0'),log.replace(b'irq=0',b'irq=1'),
                    log.replace(b'IOB_END ',b'missing '),log+log):
            self.assertFalse(all(pcm_retirement_checks(bad,True).values()))
        failure=log.replace(b'result=0',b'result=-11')+b'FAIL where=pcm_verdict_after_cleanup code=0xfffffff5 stage=10\n'
        checks=pcm_retirement_checks(failure,True)
        self.assertTrue(checks['pcm_retirement_order'] and checks['pcm_failed_after_cleanup'])
        self.assertFalse(checks['pcm_verdict_ok']);self.assertFalse(all(checks.values()))
        self.assertFalse(pcm_retirement_checks(failure.replace(b'fffffff5',b'fffffff4'),True)['pcm_failed_after_cleanup'])
        self.assertFalse(pcm_retirement_checks(failure.replace(b'FAIL where=',b'missing where='),True)['pcm_failed_after_cleanup'])

    def test_pcm_properties(self):
        from lifecycle_evidence import property_checks,property_pair_matches
        values={0x1015:'01010000',0x1016:'02020000',0x1019:'012122002300',
                0x101a:'0100000000001401020400020102030101040102050101060240010101000000',
                0x1077:'01000000',0x101f:'022125002600',
                0x1020:'0100000000001401020400020102030101040102050101060240010101000000',0x1078:'01000000'}
        handles=[19,20,33,34,35,36,37,38]
        lines=['PCM_PROPERTY_SERVICE uuid=0605 first=16 last=20 irq=0',
               'PCM_PROPERTY_SERVICE uuid=0606 first=32 last=38 irq=0']
        for (u,v),h in zip(values.items(),handles):
            lines += [f'PCM_PROPERTY_LOCAL uuid={u:04x} handle={h} irq=0',
                      f'PCM_PROPERTY_READ uuid={u:04x} handle={h} length={len(v)//2} value={v} irq=0',
                      f'PCM_PROPERTY_SERVE handle={h} request=1 status=0 length={len(v)//2} result=0 irq=0']
        log=('\n'.join(lines)+'\n').encode();checks,row=property_checks(log)
        self.assertTrue(all(checks.values()),checks)
        self.assertTrue(property_pair_matches({'a':{'properties':row},'b':{'properties':row}}))
        for before,after in ((b'012122002300',b'012123002200'),(b'irq=0',b'irq=1'),
                             (b'length=32',b'length=31'),(b'status=0',b'status=9'),
                             (b'uuid=1015',b'uuid=1016')):
            self.assertFalse(all(property_checks(log.replace(before,after))[0].values()))
        self.assertFalse(all(property_checks(log+log)[0].values()))
        # Configured channel mode reads the same10 discovery properties but
        # does not run the old10 AP configure/readback comparison transactions.
        # Each mode retains an exact count; neither tolerates omitted reads.
        lines += ['PCM_PROPERTY_SERVICE uuid=0614 first=48 last=50 irq=0']
        for u,h,v in ((0x1063,49,b'WS63 PCM source'),(0x106f,50,b'\x01')):
            lines += [f'PCM_PROPERTY_LOCAL uuid={u:04x} handle={h} irq=0',
                      f'PCM_PROPERTY_READ uuid={u:04x} handle={h} length={len(v)} value={v.hex()} irq=0',
                      f'PCM_PROPERTY_SERVE handle={h} request=1 status=0 length={len(v)} result=0 irq=0']
        configured=('\n'.join(lines)+'\n').encode()
        self.assertTrue(all(property_checks(configured,True,configuration_readbacks=False)[0].values()))
        self.assertFalse(all(property_checks(configured,True)[0].values()))
        self.assertFalse(all(property_checks(configured.replace(b'PCM_PROPERTY_SERVE handle=49',b'missing handle=49'),True,configuration_readbacks=False)[0].values()))
        extra=b''.join(f'PCM_PROPERTY_SERVE handle={h} request=1 status=0 length={n} result=0 irq=0\n'.encode() for h in handles[:2] for n in (4,74,4,74,4))
        self.assertTrue(all(property_checks(configured+extra,True)[0].values()))
        self.assertFalse(all(property_checks(configured+extra,True,configuration_readbacks=False)[0].values()))

    def test_source_prefill_gate(self):
        from lifecycle_evidence import pcm_source_checks
        log=(b'PCM_PREFILL origin=100000 eligible=120000 buffer_us=20000 period_us=10000 credits=2 irq=0 scope=local-tx-not-e2e\n'
             b'PCM_SOURCE_STALL from=120000 until=130000 irq=0 scope=test-source-only\n')
        samples=[{'sequence':i+1,'submit':100000+i*10000,'program':125000+i*10000} for i in range(8)]
        check=lambda data,rows:all(pcm_source_checks(data,True,True,{'samples':rows}).values())
        self.assertTrue(check(log,samples));self.assertFalse(check(log+log,samples))
        for old,new in [(b'eligible=120000',b'eligible=121000'),(b'irq=0',b'irq=1'),(b'until=130000',b'until=120000')]:
            self.assertFalse(check(log.replace(old,new),samples))
        samples[0]['program']=119999;self.assertFalse(check(log,samples))
        self.assertFalse(all(pcm_source_checks(log,False,False,{}).values()))

    def test_local_tx_time(self):
        from lifecycle_evidence import tx_timing_checks
        log=b''
        for i in range(8):
            c=i+4+(i>=2);t=100000+(c-4)*10000
            log+=(f'PCM_META sample={i} rx=0 sequence={i+1} counter={c} x\n'
                  f'PCM_TX_TIME sample={i} sequence={i+1} counter={c} submit={t} program={t+500} returned={t+1000} irq=0 scope=local-tcxo-not-e2e\n').encode()
        checks,row=tx_timing_checks(log);self.assertTrue(all(checks.values()))
        self.assertEqual(row['counter_gaps'],[{'sequence':3,'counter_delta':2,'submit_delta_us':20000,'program_delta_us':20000,'submit_after_previous_program_plus_10ms_us':9500}])
        for old,new in [(b'program=100500',b'program=99999'),(b'irq=0',b'irq=1'),(b'returned=101000',b'returned=100000'),(b'sequence=1',b'sequence=2'),(b'PCM_META',b'MISSING')]:
            self.assertFalse(all(tx_timing_checks(log.replace(old,new))[0].values()))
        self.assertFalse(all(tx_timing_checks(log+log)[0].values()))
        self.assertFalse(all(tx_timing_checks(b'')[0].values()))

    def test_typed_service_discovery(self):
        from lifecycle_evidence import service_db_checks,service_db_pair_matches
        log=(b'SERVICE_DB_SUBMIT server=1 provisional=16 result=0 irq=0 scope=typed-registration-not-audio-service\n'
             b'SERVICE_DB_LOCAL result=0 method=17 event=18 irq=0\nREADY node=1\n'
             b'SERVICE_DB_WIRE lcid=0 length=9 pdu=05031000120005060c irq=0\n'
             b'SERVICE_DB_FOUND first=16 last=18 len=2 uuid=37bea880fc7011eab720000000000506 irq=0\nDISCOVERY client=0\n'
             b'SERVICE_DB_DISCOVERY type=4 status=0 count=1 method=17 event=0 first=16 last=18 irq=0\n'
             b'SERVICE_DB_DISCOVERY type=5 status=0 count=1 method=17 event=18 first=16 last=18 irq=0\nMETHOD_SUBMIT x\n')
        check=lambda data:all(service_db_checks(data)[0].values())
        self.assertTrue(check(log))
        protocol=log.replace(b'METHOD_SUBMIT ',b'PCM_COMMISSION ')
        self.assertTrue(all(service_db_checks(protocol,protocol_commission=True)[0].values()))
        self.assertFalse(check(protocol))
        early=b'PCM_COMMISSION x\n'+protocol.replace(b'PCM_COMMISSION x\n',b'')
        self.assertFalse(service_db_checks(early,protocol_commission=True)[0]['service_order'])
        for old,new in ((b'type=4',b'type=3'),(b'status=0',b'status=11'),(b'count=1',b'count=0'),
                        (b'event=18',b'event=19'),(b'method=17',b'method=16'),(b'irq=0',b'irq=1'),
                        (b'SERVICE_DB_LOCAL',b'MISSING'),(b'first=16',b'first=18'),
                        (b'05060c',b'050602'),(b'len=2',b'len=16'),(b'37bea8',b'000000'),
                        (b'05031000',b'050b1000'),(b'SERVICE_DB_WIRE',b'MISSING_WIRE')):
            self.assertFalse(check(log.replace(old,new)),(old,new))
        self.assertFalse(check(log+log))
        row=service_db_checks(log)[1];pair={1:{'service_db':dict(row)},2:{'service_db':dict(row)}}
        self.assertTrue(service_db_pair_matches(pair));pair[2]['service_db']['local_method']=19
        self.assertFalse(service_db_pair_matches(pair))

    def test_periodic_sdu_metadata(self):
        from lifecycle_evidence import periodic_sdu_checks,periodic_pair_matches,periodic_counter_digest
        self.assertEqual(periodic_counter_digest(4),'7b588535')
        self.assertEqual(periodic_counter_digest(5),'1c748105')
        log=(b'PCM_PDU_RESULT sent=80\n'
             b'PCM_META_SUMMARY tx_first=4 tx_last=83 rx_first=5 rx_last=84 tx_hash=7b588535 rx_hash=1c748105 invalid=0 irq=0 scope=native-counter-ABI\n'
             b'PCM_SDU_RESULT accepted=80 delivered=80 duplicate=0 stale=0 invalid=0 expired=0 overflow=0 used=0 cancelled=0 first=5 last=84 irq=0 scope=periodic-air-SDU-not-service\n')
        for rx in (0,1):
            for n in range(8):
                counter=4+rx+n
                log+=(f'PCM_META sample={n} rx={rx} sequence={n+1} counter={counter} program={0 if rx else counter+1} event={counter} group={counter if rx else 0} control={256 if rx else 0} irq=0\n').encode()
        log+=b'IOB_END role=0\n'
        check=lambda data:all(periodic_sdu_checks(data)[0].values())
        self.assertTrue(check(log))
        for old,new in ((b'rx_last=84',b'rx_last=85'),(b'rx_hash=1c748105',b'rx_hash=1c748104'),
            (b'first=5 last=84',b'first=1 last=80'),(b'delivered=80',b'delivered=79'),
            (b'duplicate=0',b'duplicate=1'),(b'used=0',b'used=1'),(b'invalid=0',b'invalid=1'),
            (b'control=256',b'control=264'),(b'program=5',b'program=4'),(b'group=5',b'group=6'),
            (b'event=4',b'event=5'),(b'sequence=1',b'sequence=2'),(b'irq=0',b'irq=1'),
            (b'PCM_SDU_RESULT ',b'MISSING '),(b'PCM_META sample=7',b'MISSING sample=7')):
            self.assertFalse(check(log.replace(old,new)),(old,new))
        self.assertFalse(check(log+log))
        row=periodic_sdu_checks(log)[1]
        peer={direction+'_'+field:row[('rx' if direction=='tx' else 'tx')+'_'+field]
              for direction in ('tx','rx') for field in ('first','last','hash')}
        pair={1:{'periodic_sdu':row},2:{'periodic_sdu':peer}}
        self.assertTrue(periodic_pair_matches(pair));peer['rx_first']+=1
        self.assertFalse(periodic_pair_matches(pair))

    def test_periodic_pcm_evidence(self):
        from lifecycle_evidence import pcm_pdu_checks, pcm_pdu_digest
        self.assertEqual(pcm_pdu_digest(0), b'92fe6685')
        self.assertEqual(pcm_pdu_digest(1), b'fc645485')
        log=(b'IOB_START role=0\n'
             b'PCM_PDU_OPEN result=0 bytes=320 frames=80 interval_us=10000 credits=2 irq=0 scope=periodic-PDU-not-service-acceptance\n'
             b'PCM_PDU_RESULT sent=80 native_done=80 expired=0 cancelled=0 rx=80 bytes=25600 invalid=0 duplicate=0 reordered=0 rx_irq=0 span_ms=790 txpd_before=8 txpd_after=8 buffers_before=10 buffers_after=10 irq=0\n'
             b'PCM_PDU_DIGEST peer_role=1 fnv1a=fc645485 bytes=25600 irq=0 scope=task-callback-bytes\n'
             b'IOB_END role=0\nCONNECTION id=0 state=2 reason=0 irq=0\n')
        check=lambda data: all(pcm_pdu_checks(data,0).values())
        self.assertTrue(check(log))
        for old,new in ((b'sent=80',b'sent=79'),(b'native_done=80',b'native_done=79'),
            (b'rx=80',b'rx=79'),(b'bytes=25600',b'bytes=25599'),(b'invalid=0',b'invalid=1'),
            (b'duplicate=0',b'duplicate=1'),(b'reordered=0',b'reordered=1'),(b'rx_irq=0',b'rx_irq=1'),
            (b'span_ms=790',b'span_ms=1000'),(b'txpd_after=8',b'txpd_after=7'),
            (b'buffers_after=10',b'buffers_after=9'),(b'irq=0',b'irq=1'),
            (b'PCM_PDU_OPEN ',b'MISSING '),(b'PCM_PDU_RESULT ',b'MISSING '),
            (b'fnv1a=fc645485',b'fnv1a=fc645484'),(b'peer_role=1',b'peer_role=0')):
            self.assertFalse(check(log.replace(old,new)),(old,new))
        self.assertFalse(check(log+log))
        lines=log.splitlines(keepends=True)
        self.assertFalse(check(b''.join(lines[:1]+lines[2:3]+lines[1:2]+lines[3:])))
        # Native expiry can coexist with confirmed RX: release flags are not ACKs.
        self.assertTrue(check(log.replace(b'native_done=80 expired=0',b'native_done=79 expired=1')))

    @staticmethod
    def sync_log(role,frames=111):
        data=f'[AUDIOCTRL] IOB_RX_COUNTS descriptors={frames} valid={frames} errors=0 last_status=32896 irq=0\n'
        data+=f'[AUDIOCTRL] IOB_CLOCK adjustments={role} acquisition={role} irq=0\n'
        for i in range(8):
            shift=4 if role and i>=2 else 0
            data+=f'[AUDIOCTRL] IOB_EVENT sample={i} local={1000+i*80+shift} fine=20 event={i} data_id={i} window={80 if role and i>=2 else 32776} offset={200-shift} irq=0\n'
        return data.encode()

    def test_startup_sync_evidence(self):
        from map_evidence import startup_sync_checks
        for role in (0,1):
            data=self.sync_log(role)
            check=lambda d:all(startup_sync_checks(d,role,111).values())
            self.assertTrue(check(data))
            for old,new in ((b'errors=0',b'errors=1'),(b'descriptors=111',b'descriptors=112'),
                (b'valid=111',b'valid=110'),(b'last_status=32896',b'last_status=32897'),
                (b'window=32776',b'window=80'),(b'data_id=4',b'data_id=5'),
                (b'fine=20',b'fine=125'),(b'offset=200',b'offset=201'),(b'irq=0',b'irq=1')):
                self.assertFalse(check(data.replace(old,new,1)),(role,old,new))
            self.assertFalse(check(data+data))

    def test_live_event_map_evidence(self):
        from map_evidence import live_map_checks
        before=(b'[AUDIOCTRL] IOB_OBSERVED role=0\n'
            b'[AUDIOCTRL] IOB_MAP sample=1 generation=1 events=1 switches=0 revision=0 instant=0 ref=10 age=100 begin=1000 fault=0 frames=1 map=ffffffffffffffffff0f irq=0 scope=installed-map-empty-frames\n'
            b'[AUDIOCTRL] LIVE_MAP sample=1 result=-4 generation=0 revision=0 instant=0 queued=0 refreshed=0 pre=0 effective=0 acked=0 late=0 failed=0 approved=0 seen_pre=0 seen_effective=0 old=00000000000000000000 new=00000000000000000000 scope=native-transaction-not-child-map irq=0\n')
        command=(b'[AUDIOCTRL] MAP_SUBMIT result=0 generation=1 map=00ffbfffffffffffff3f irq=0\n'
            b'[AUDIOCTRL] MAP_COMPLETE generation=1 result=0 native=0 controller=0 length=4 irq=0\n')
        after=(b'[AUDIOCTRL] IOB_MAP sample=2 generation=1 events=111 switches=1 revision=1 instant=2000 ref=120 age=100 begin=9800 fault=0 frames=111 map=80ffffffffffffffff0f irq=0 scope=installed-map-empty-frames\n'
            b'[AUDIOCTRL] LIVE_MAP sample=2 result=0 generation=1 revision=1 instant=2000 queued=1 refreshed=1 pre=1 effective=1 acked=1 late=0 failed=0 approved=1 seen_pre=1 seen_effective=1 old=feffbfffffffffffff3f new=00ffbfffffffffffff3f scope=native-transaction-not-child-map irq=0\n')
        end=b'[AUDIOCTRL] IOB_STOP_SUBMIT result=0\n[AUDIOCTRL] IOB_END role=0\n'
        log=before+command+after+self.sync_log(0)+end
        check=lambda data: all(live_map_checks(data,0,native_sed_map)[0].values())
        self.assertTrue(check(log))
        for old,new in ((b'frames=111',b'frames=1'),(b'events=111',b'events=1'),
            (b'switches=1',b'switches=0'),(b'ref=120',b'ref=10'),(b'fault=0',b'fault=-7'),
            (b'map=80',b'map=ff'),(b'begin=9800',b'begin=1999'),(b'acked=1',b'acked=0'),
            (b'controller=0',b'controller=1'),(b'age=100',b'age=100001'),(b'irq=0',b'irq=1')):
            self.assertFalse(check(log.replace(old,new)),(old,new))
        self.assertFalse(check(command+before+after+end))
        self.assertFalse(check(before+command+end+after))
        self.assertFalse(check(log+after))

    def test_host_classification_evidence(self):
        from map_evidence import classification_checks
        data=(b'[AUDIOCTRL] MAP_SUBMIT result=0 generation=1 map=00ffbfffffffffffff3f irq=0\n'
              b'[AUDIOCTRL] MAP_COMPLETE generation=1 result=0 native=0 controller=0 length=4 irq=0\n')
        rows=[{},dict(old='feffbfffffffffffff3f',new='00ffbfffffffffffff3f')]
        check=lambda log: all(classification_checks(log,0,rows).values())
        self.assertTrue(check(data))
        for old,new in ((b'result=0',b'result=-3'),(b'controller=0',b'controller=11'),
                        (b'native=0',b'native=18'),(b'length=4',b'length=0'),
                        (b'irq=0',b'irq=1'),(b'generation=1',b'generation=2')):
            self.assertFalse(check(data.replace(old,new)))
        self.assertFalse(check(data.splitlines(keepends=True)[0]))
        self.assertFalse(check(data+data))
        self.assertFalse(all(classification_checks(data,1,rows).values()))
        self.assertTrue(all(classification_checks(b'',1,rows).values()))
        rows[-1]['new']='00ffbf3f00fcffffff3f';self.assertTrue(check(data))
        rows[-1]['new']='02ffbf3f00fcffffff3f';self.assertFalse(check(data))
        rows[-1]['new']='00010000000000000000';self.assertFalse(check(data))
        rows[-1]['new']='00000000000000000000';self.assertFalse(check(data))
        rows[-1]['new']=rows[-1]['old'];self.assertFalse(check(data))

    def test_map_transaction_evidence(self):
        from map_evidence import map_transaction_checks,map_pair_matches
        log=(b'[AUDIOCTRL] MAP sample=1 result=-4 generation=0 revision=0 instant=0 queued=0 refreshed=0 pre=0 effective=0 acked=0 late=0 failed=0 approved=0 seen_pre=0 seen_effective=0 old=00000000000000000000 new=00000000000000000000 scope=native-transaction-not-child-map irq=0\n'
             b'[AUDIOCTRL] MAP sample=2 result=0 generation=1 revision=1 instant=1000 queued=1 refreshed=2 pre=1 effective=1 acked=1 late=0 failed=0 approved=1 seen_pre=1 seen_effective=1 old=feffffffffffffffff3f new=0effbf3ff0ffffffff3f scope=native-transaction-not-child-map irq=0\n')
        parent=[{}, {'wire_map':'0effbf3ff0ffffffff3f'}]
        refs=[{}, {'remote':1100}]
        def check(raw):
            return all(map_transaction_checks(raw,0,parent,refs)[0].values())
        self.assertTrue(check(log))
        for old,new in ((b'sample=2',b'sample=3'),(b'generation=1',b'generation=2'),
            (b'queued=1',b'queued=0'),(b'failed=0',b'failed=1'),(b'approved=1',b'approved=0'),
            (b'seen_effective=1',b'seen_effective=0'),(b'acked=1',b'acked=0'),
            (b'new=0e',b'new=0f'),(b'instant=1000',b'instant=1200'),(b'irq=0',b'irq=1'),
            (b'result=0',b'result=-9'),(b'revision=1',b'revision=0')):
            self.assertFalse(check(log.replace(old,new)),(old,new))
        self.assertFalse(check(log+log.splitlines(keepends=True)[-1]))
        rows=map_transaction_checks(log,0,parent,refs)[1]
        boards={1:{'map_transactions':rows},2:{'map_transactions':[dict(r) for r in rows]}}
        self.assertTrue(map_pair_matches(boards))
        boards[2]['map_transactions'][-1]['instant']+=1
        self.assertFalse(map_pair_matches(boards))

    def test_parent_context_evidence(self):
        self.assertEqual(native_sed_map(bytes.fromhex('feffffffffffffffff3f')),bytes.fromhex('ffffffffffffffffff0f'))
        # Dropped bits0/22/78/79 must not leak into the native map.
        for bit in (0,22,78,79):
            self.assertEqual(native_sed_map((1<<bit).to_bytes(10,'little')),bytes(10))
        self.assertEqual(int.from_bytes(native_sed_map((1<<23).to_bytes(10,'little')),'little'),1<<21)
        for node,role in ((1,0),(2,1)):
            refs=[{'sequence':n,'interval':80} for n in (5,105)]
            log=b''
            for sample,seq in ((1,5),(2,105)):
                log+=(f'[AUDIOCTRL] PARENT sample={sample} acb=3 generation=1 role={role} seq={seq} interval=80 '
                    f'duration88=4 duration92=8 timeout_native=500 addr_type=0 peer=0263000000{3-node:02x} '
                    'wire_map=feffffffffffffffff3f sed_map=ffffffffffffffffff0f revalidated=1 prior_result=0 irq=0\n').encode()
            log+=b'[AUDIOCTRL] PARENT_RETIRED result=-3\n'
            check=lambda data: all(parent_context_checks(data,node,role,3,refs)[0].values())
            self.assertTrue(check(log))
            full=log.replace(b' revalidated=',b' protection=0 map_pending=0 revalidated=')
            self.assertTrue(check(full))
            # Actual native comparison includes protection and pending map
            # procedure, even when all the older printed fields are unchanged.
            for field,value in ((b'protection',b'3840'),(b'map_pending',b'1')):
                split=full.index(b'[AUDIOCTRL] PARENT sample=2')
                changed=full[:split]+full[split:].replace(field+b'=0',field+b'='+value,1)
                self.assertFalse(check(changed))
                changed=changed[:split]+changed[split:].replace(b'prior_result=0',b'prior_result=-7',1)
                self.assertTrue(check(changed))
            for bad in (full.replace(b' protection=0 map_pending=0',b'',1),
                        full.replace(b'protection=0',b'protection=1'),
                        full.replace(b'protection=0',b'protection=65536'),
                        full.replace(b'map_pending=0',b'map_pending=2')):
                self.assertFalse(check(bad))
            # Omitted old fields still cannot explain an otherwise unexplained
            # stale snapshot; retain the hardware r2 failure.
            self.assertFalse(check(log.replace(b'prior_result=0',b'prior_result=-7')))
            temperature=b'xo update temp:4,diff:0,xo:0x3083c\r\n'
            # Observed hardware failure: never repair an interrupted record
            # by stripping arbitrary native diagnostics. Separate lines are OK.
            self.assertFalse(check(log.replace(b'peer=',b'peer='+temperature,1)))
            self.assertTrue(check(temperature+log))
            for old,new in ((b'PARENT sample=1',b'MISSING sample=1'),(b'acb=3',b'acb=2'),
                (b'generation=1',b'generation=2'),(b'seq=105',b'seq=106'),(b'interval=80',b'interval=40'),
                (b'duration88=4',b'duration88=0'),(b'duration92=8',b'duration92=81'),
                (b'timeout_native=500',b'timeout_native=0'),(b'addr_type=0',b'addr_type=1'),
                (b'peer=0263',b'peer=0264'),(b'sed_map=ff',b'sed_map=fe'),
                (b'revalidated=1',b'revalidated=0'),(b'irq=0',b'irq=1'),(b'result=-3',b'result=0')):
                self.assertFalse(check(log.replace(old,new)),(node,old,new))
            self.assertFalse(check(log.replace(b'timeout_native=500',b'timeout_native=501',1)))
            # A real update invalidates the OLD plan, while the fresh snapshot
            # remains usable. Merely ignoring STALE must not turn this green.
            updated=log.replace(b'timeout_native=500',b'timeout_native=501',1)
            lines=updated.splitlines(keepends=True)
            lines[1]=lines[1].replace(b'prior_result=0',b'prior_result=-7')
            self.assertTrue(check(b''.join(lines)))
            maps=log.splitlines(keepends=True)
            maps[1]=maps[1].replace(b'wire_map=feffffffffffffffff3f',b'wire_map=0effbf3ff0ffffffff3f').replace(
                b'sed_map=ffffffffffffffffff0f',b'sed_map=87ffff0ffcffffffff0f')
            self.assertFalse(check(b''.join(maps)))
            maps[1]=maps[1].replace(b'prior_result=0',b'prior_result=-7')
            self.assertTrue(check(b''.join(maps)))
            self.assertFalse(check(log.replace(b'prior_result=0',b'prior_result=-7')))
            self.assertFalse(check(log+log.splitlines(keepends=True)[0]))
            self.assertFalse(check(log+b'[AUDIOCTRL] PARENT_RETIRED result=-3\n'))

    def test_strict_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory)
            boards={'23121301':{'node':1},'23121305':{'node':2}}
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            logs={}
            for sn,board in boards.items():
                logs[sn]=(f'[AUDIOCTRL] BOOT ws63-audio-control-node-{board["node"]}\n'
                    '[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0\n'
                    '[AUDIOCTRL] INFO client=0 conn=0 status=0x0 mtu=251\n'
                    '[AUDIOCTRL] DISCOVERY client=0 conn=0 status=0x8000610b\n'
                    '[AUDIOCTRL] BOUND lcid=2048 generation=1 host_tid=15\n'
                    '[AUDIOCTRL] METHOD_SUBMIT lcid=2048 handle=65535 accepted=1\n'
                    '[AUDIOCTRL] METHOD_COMPLETE generation=1 handle=65535 result=-11 peer_error=4 len=0 expected_rejection=1 irq=0\n'
                    '[AUDIOCTRL] END expected_rejection=1 bound=1 native_disconnect=1 detach_failed=0 rx=2 tx=2 scope=control-only\n').encode()
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            self.assertTrue(analyze(out)['pass'])
            for old,new in [(b'peer_error=4',b'peer_error=1'),(b'result=-11',b'result=0'),
                            (b'irq=0',b'irq=1'),(b'detach_failed=0',b'detach_failed=1'),
                            (b'rx=2',b'rx=0'),(b'status=0x8000610b',b'status=0x80006101')]:
                (out/'23121301.uart.bin').write_bytes(logs['23121301'].replace(old,new))
                self.assertFalse(analyze(out)['pass'],(old,new))

            (out/'23121301.uart.bin').write_bytes(logs['23121301']*2)
            self.assertFalse(analyze(out)['pass'])
            (out/'23121301.uart.bin').write_bytes(b'[AUDIOCTRL] FAIL synthetic\n'+logs['23121301'])
            self.assertFalse(analyze(out)['pass'])
            # Native BCH output requires an independent digest, one record,
            # explicit zero mismatches and task context. Old runs stay scoped.
            for sn,board in boards.items():
                board['syncword_audit']=True
                logs[sn]+=b'[AUDIOCTRL] SYNCWORD vectors=512 hash=7aa2d5c7 rejected_fsk=43 mismatch=0 irq=0 scope=local-ABI\n'
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            self.assertTrue(analyze(out)['pass'])
            for old,new in ((b'vectors=512',b'vectors=511'),(b'hash=7aa2d5c7',b'hash=7aa2d5c6'),
                            (b'rejected_fsk=43',b'rejected_fsk=0'),(b'mismatch=0',b'mismatch=1'),
                            (b'irq=0 scope=local-ABI',b'irq=1 scope=local-ABI'),
                            (b'SYNCWORD ',b'MISSING ')):
                (out/'23121301.uart.bin').write_bytes(logs['23121301'].replace(old,new))
                self.assertFalse(analyze(out)['pass'],(old,new))
            (out/'23121301.uart.bin').write_bytes(b'[AUDIOCTRL] FAIL synthetic\n'+logs['23121301'])
            # Pre-reset data must be explicitly identified, not hidden by finding the last boot.
            m={'expected_boards':boards,'reset_offsets':{'23121301':len(b'[AUDIOCTRL] FAIL synthetic\n')}}
            (out/'campaign.json').write_text(json.dumps(m))
            self.assertTrue(analyze(out)['pass'])
            for sn,board in boards.items():
                board['llcp_binding_audit']=True
                logs[sn]+=(f'[AUDIOCTRL] LLCP_BOUND acb=3 role={board["node"]-1} generation=1 host_tid=15\n'
                    '[AUDIOCTRL] LLCP_EVENT generation=1 event=3 opcode=0 result=-3 irq=0\n'
                    '[AUDIOCTRL] LLCP_END close=0 destroyed=1 queued=0 submitted=0 received=0\n').encode()
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            self.assertTrue(analyze(out)['pass'])
            for old,new in [(b'role=0',b'role=1'),(b'destroyed=1',b'destroyed=0'),
                            (b'queued=0',b'queued=1'),(b'submitted=0',b'submitted=1'),
                            (b'event=3',b'event=0'),(b'result=-3',b'result=0'),
                            (b'LLCP_BOUND ',b'MISSING '),(b'host_tid=15',b'host_tid=16')]:
                (out/'23121301.uart.bin').write_bytes(logs['23121301'].replace(old,new))
                self.assertFalse(analyze(out)['pass'],(old,new))

            # A pinned isolated build can move the real Host task number.
            isolated = {sn: dict(board, sle_only_boot_version=2) for sn, board in boards.items()}
            (out/'campaign.json').write_text(json.dumps({'expected_boards': isolated}))
            for sn, board in isolated.items():
                ready = f'[AUDIOCTRL] READY node={board["node"]} client=1 server=1 host_tid=12\n'.encode()
                raw = logs[sn].replace(b'host_tid=15', b'host_tid=12')
                raw = raw.replace(b'[AUDIOCTRL] BOUND ', ready + b'[AUDIOCTRL] BOUND ')
                (out/f'{sn}.uart.bin').write_bytes(raw)
            result = analyze(out)
            self.assertTrue(result['pass'])
            self.assertEqual(result['boards']['23121301']['isolated_host_binding']['tid'], 12)
            (out/'campaign.json').write_text(json.dumps({'expected_boards': boards}))
            self.assertFalse(analyze(out)['pass'])
            isolated['23121305']['sle_only_boot_version'] = 0
            (out/'campaign.json').write_text(json.dumps({'expected_boards': isolated}))
            with self.assertRaises(ValueError):
                analyze(out)

            for sn,board in boards.items():
                board['iob_reject_audit']=True
                role=board['node']-1
                logs[sn]=logs[sn].replace(b'submitted=0 received=0',b'submitted=1 received=1')
                payload=iob_reject_payload(12345).hex()
                direction='tx' if role==0 else 'rx'
                logs[sn]+=(f'[AUDIOCTRL] IOB_WIRE direction={direction} opcode=34 payload={payload}\n'
                    f'[AUDIOCTRL] LLCP_EVENT generation=1 event=1 opcode={34 if role==0 else 3} result=0 irq=0\n'
                    f'[AUDIOCTRL] LLCP_EVENT generation=1 event={2 if role==0 else 0} opcode=34 result=0 irq=0\n'
                    f'[AUDIOCTRL] IOB_REJECT_END role={role} tx_acked=1 peer_rejected={1 if role==0 else 0} native_start=0 irq=0\n').encode()
                logs[sn]+=(b'[AUDIOCTRL] IOB_REJECT_RECEIVED request=34 reason=14 irq=0\n' if role==0 else
                           b'[AUDIOCTRL] IOB_REJECT_SUBMIT request=34 reason=14 native_start=0\n')
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            self.assertTrue(analyze(out)['pass'])
            for old,new in ((b'reason=14',b'reason=0'),(b'event=1 opcode=34',b'event=1 opcode=3'),
                            (b'peer_rejected=1',b'peer_rejected=0'),(b'direction=tx',b'direction=rx'),
                            (b'IOB_WIRE ',b'MISSING '),(b'event=2 opcode=34',b'event=2 opcode=35'),
                            (b'payload=0101',b'payload=0201'),(b'native_start=0',b'native_start=1')):
                (out/'23121301.uart.bin').write_bytes(logs['23121301'].replace(old,new))
                self.assertFalse(analyze(out)['pass'],(old,new))
            # Another structurally valid instant is still NOT the sent peer payload.
            (out/'23121301.uart.bin').write_bytes(logs['23121301'].replace(
                iob_reject_payload(12345).hex().encode(),iob_reject_payload(12346).hex().encode()))
            self.assertFalse(analyze(out)['pass'])

    def test_radio_reference_evidence(self):
        # Reuse the ordinary-control fixture's minimal required events, with
        # independently calculated125us projection and two changing references.
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory);boards={};logs={}
            for node,sn in enumerate(('23121301','23121305'),1):
                role=node-1;boards[sn]={'node':node,'llcp_binding_audit':True,'radio_reference_audit':True}
                prefix=(f'[AUDIOCTRL] BOOT ws63-audio-control-node-{node}\n'
                    '[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0\n'
                    '[AUDIOCTRL] INFO client=0 conn=0 status=0x0 mtu=251\n'
                    '[AUDIOCTRL] DISCOVERY client=0 conn=0 status=0x0\n'
                    '[AUDIOCTRL] BOUND lcid=0 generation=1 host_tid=15\n'
                    '[AUDIOCTRL] METHOD_SUBMIT lcid=0 handle=65535 accepted=1\n'
                    '[AUDIOCTRL] METHOD_COMPLETE generation=1 handle=65535 result=-11 peer_error=4 len=0 expected_rejection=1 irq=0\n'
                    '[AUDIOCTRL] END expected_rejection=1 bound=1 native_disconnect=1 detach_failed=0 rx=2 tx=2 scope=control-only\n'
                    f'[AUDIOCTRL] LLCP_BOUND acb=0 role={role} generation=1 host_tid=15\n'
                    '[AUDIOCTRL] LLCP_EVENT generation=1 event=3 opcode=0 result=-3 irq=0\n'
                    '[AUDIOCTRL] LLCP_END close=0 destroyed=1 queued=0 submitted=0 received=0\n')
                for sample,seq,event,remote in ((1,5,65530,1073740000),(2,105,94,6176)):
                    local=remote if role==0 else (remote+2000)%(2**30)
                    fine=0 if role==0 else 120
                    target=(local*125+fine+100000+37)%((2**30)*125)
                    prefix+=(f'[AUDIOCTRL] CLOCK_REFERENCE sample={sample} generation=1 role={role} seq={seq} event={event} '
                        f'remote={remote} local={local} fine={fine} interval=80 age_us=100 instant={(remote+800)%(2**30)} '
                        f'delay_us=37 projected={target//125} projected_fine={target%125} quality=uncalibrated irq=0\n')
                prefix+='[AUDIOCTRL] CLOCK_RETIRED result=-3\n';logs[sn]=prefix.encode()
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            self.assertTrue(analyze(out)['pass'])
            for old,new in ((b'seq=105',b'seq=5'),(b'age_us=100',b'age_us=100001'),
                            (b'projected_fine=32',b'projected_fine=31'),(b'quality=uncalibrated',b'quality=calibrated'),
                            (b'CLOCK_RETIRED result=-3',b'CLOCK_RETIRED result=0'),
                            (b'event=94',b'event=65530'),(b'interval=80',b'interval=160'),
                            (b'fine=120',b'fine=125'),(b'sample=2',b'sample=1')):
                self.assertIn(old,logs['23121305'])
                (out/'23121305.uart.bin').write_bytes(logs['23121305'].replace(old,new))
                self.assertFalse(analyze(out)['pass'],(old,new))


    def test_normal_lifecycle_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            out=Path(directory); boards={};logs={}
            payload=iob_reject_payload(12345,True).hex()
            for node,sn in enumerate(('23121301','23121305'),1):
                role=node-1
                boards[sn]={'node':node,'llcp_binding_audit':True,'iob_establish_audit':True}
                logs[sn]=(f'[AUDIOCTRL] BOOT ws63-audio-control-node-{node}\n'
                    '[AUDIOCTRL] IOB_PROFILE ws63-audio-iob-lifecycle-1 scope=normal-lifecycle-empty-frames\n'
                    '[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0\n'
                    '[AUDIOCTRL] INFO client=0 conn=0 status=0x0 mtu=251\n'
                    '[AUDIOCTRL] DISCOVERY client=0 conn=0 status=0x0\n'
                    '[AUDIOCTRL] BOUND lcid=0 generation=1 host_tid=15\n'
                    '[AUDIOCTRL] METHOD_SUBMIT lcid=0 handle=65535 accepted=1\n'
                    '[AUDIOCTRL] METHOD_COMPLETE generation=1 handle=65535 result=-11 peer_error=4 len=0 expected_rejection=1 irq=0\n'
                    f'[AUDIOCTRL] LLCP_BOUND acb=0 role={role} generation=1 host_tid=15\n'
                    f'[AUDIOCTRL] IOB_WIRE direction={"tx" if role==0 else "rx"} opcode=34 payload={payload}\n'
                    f'[AUDIOCTRL] LLCP_EVENT generation=1 event={1 if role==0 else 0} opcode=34 result=0 irq=0\n'
                    f'[AUDIOCTRL] IOB_START role={role} handle=3 result=0 native=0 installed=1 scheduled=1 retained=0 admission=0 generation=1 remote=12345 local=12345 fine=0 phase=2500 reservation={46 if role==0 else 50} irq=0\n'
                    '[AUDIOCTRL] IOB_START_MAP ffffffffffffffffff0f\n'
                    f'[AUDIOCTRL] IOB_OBSERVED role={role} handle=3 generation=1 coarse=12346 fine=125 status=32768 irq=0 scope=raw-valid-frame-not-PCM\n').encode()
                if role==0: logs[sn]+=b'[AUDIOCTRL] IOB_STOP_SUBMIT role=0 handle=3 result=0 irq=0\n'
                logs[sn]+=(f'[AUDIOCTRL] IOB_END role={role} handle=3 unbound=1 parent_alive=1 sed_type=0 queued=0 delivered=0 used=0 term_tx={int(role==0)} term_ack={int(role==0)} term_rx={int(role==1)} term_failed=0 valid=1 invalid=0 unexpected_payloads=0 irq=0\n'
                    '[AUDIOCTRL] CONNECTION id=0 state=2 reason=16 irq=0\n'
                    '[AUDIOCTRL] LLCP_EVENT generation=1 event=3 opcode=0 result=-3 irq=0\n'
                    f'[AUDIOCTRL] LLCP_END close=0 destroyed=1 queued=0 submitted={int(role==0)} received={int(role==1)}\n'
                    '[AUDIOCTRL] END expected_rejection=1 bound=1 native_disconnect=1 detach_failed=0 rx=2 tx=2 scope=control-only\n').encode()
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            self.assertTrue(analyze(out)['pass'])
            for sn,role in (('23121301',0),('23121305',1)):
                mutations=[(b'IOB_PROFILE ',b'MISSING '),(b'IOB_START ',b'MISSING '),
                    (b'retained=0',b'retained=1'),(b'admission=0',b'admission=-7'),
                    (b'installed=1',b'installed=0'),(b'scheduled=1',b'scheduled=0'),
                    (b'IOB_OBSERVED ',b'MISSING '),(b'status=32768',b'status=0'),
                    (b'status=32768',b'status=32769'),(b'fine=125',b'fine=126'),
                    (b'parent_alive=1',b'parent_alive=0'),(b'unbound=1',b'unbound=0'),
                    (b'sed_type=0',b'sed_type=9'),(b'CONNECTION id=0 state=2',b'MISSING id=0 state=2'),
                    (b'used=0',b'used=1'),(b'valid=1 invalid=0',b'valid=0 invalid=1'),
                    (b'unexpected_payloads=0',b'unexpected_payloads=1'),
                    (b'IOB_END ',b'MISSING '),(b'phase=2500',b'phase=0'),
                    (b'generation=1 remote=',b'generation=2 remote='),
                    (b'IOB_START_MAP ff',b'IOB_START_MAP fe'),
                    (b'remote=12345',b'remote=12346'),
                    (b'irq=0 scope=raw',b'irq=1 scope=raw')]
                mutations+=([(b'event=1 opcode=34',b'event=0 opcode=34'),
                    (b'term_ack=1',b'term_ack=0'),(b'IOB_STOP_SUBMIT ',b'MISSING ')] if role==0 else
                    [(b'event=0 opcode=34',b'event=1 opcode=34'),(b'term_rx=1',b'term_rx=0')])
                for old,new in mutations:
                    self.assertIn(old,logs[sn])
                    (out/f'{sn}.uart.bin').write_bytes(logs[sn].replace(old,new))
                    self.assertFalse(analyze(out)['pass'],(sn,old,new))
                # Duplicate records and observation-before-publication cannot pass.
                for prefix in (b'[AUDIOCTRL] IOB_END ',b'[AUDIOCTRL] IOB_OBSERVED '):
                    line=next(x for x in logs[sn].splitlines(keepends=True) if x.startswith(prefix))
                    (out/f'{sn}.uart.bin').write_bytes(logs[sn]+line)
                    self.assertFalse(analyze(out)['pass'])
                line=next(x for x in logs[sn].splitlines(keepends=True) if b'IOB_START role=' in x)
                (out/f'{sn}.uart.bin').write_bytes(logs[sn].replace(line,b'')+line)
                self.assertFalse(analyze(out)['pass'])
                (out/f'{sn}.uart.bin').write_bytes(logs[sn])
            # Parent loss is separate evidence: zero peer-termination counts,
            # one native local cascade per board, fault before child cleanup.
            for sn,board in boards.items():
                board['iob_parent_loss_audit']=True
                d=logs[sn].replace(b'normal-lifecycle-empty-frames',b'normal-lifecycle-parent-loss')
                d=d.replace(b'IOB_STOP_SUBMIT role=0 handle=3 result=0 irq=0',b'IOB_PARENT_DROP result=0 irq=0')
                d=d.replace(b'parent_alive=1',b'parent_alive=0').replace(b'term_tx=1',b'term_tx=0').replace(b'term_ack=1',b'term_ack=0').replace(b'term_rx=1',b'term_rx=0')
                fault=b'[AUDIOCTRL] LLCP_EVENT generation=1 event=3 opcode=0 result=-3 irq=0\n'
                d=d.replace(fault,b'').replace(b'[AUDIOCTRL] IOB_END ',fault+b'[AUDIOCTRL] IOB_END ')
                d+=b'[AUDIOCTRL] IOB_CASCADE queued=1 alloc_failed=0 irq=0\n'
                logs[sn]=d
                (out/f'{sn}.uart.bin').write_bytes(d)
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            self.assertTrue(analyze(out)['pass'])
            for old,new in ((b'IOB_CASCADE ',b'MISSING '),(b'IOB_CASCADE queued=1',b'IOB_CASCADE queued=0'),
                (b'parent_alive=0',b'parent_alive=1'),(b'term_ack=0',b'term_ack=1'),
                (b'IOB_PARENT_DROP result=0',b'IOB_PARENT_DROP result=1')):
                (out/'23121301.uart.bin').write_bytes(logs['23121301'].replace(old,new))
                self.assertFalse(analyze(out)['pass'],(old,new))
            (out/'23121301.uart.bin').write_bytes(logs['23121301'])
            # Deleting the audit flag must not downgrade a lifecycle log to control-only.
            boards['23121301']['iob_establish_audit']=False
            (out/'campaign.json').write_text(json.dumps({'expected_boards':boards}))
            self.assertFalse(analyze(out)['pass'])

if __name__=='__main__': unittest.main()
