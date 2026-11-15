import unittest
import json
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from secure_pcm_evidence import wrong_key_observation, wrong_key_fault_exit_observation,child_install_observation,campaign_child_epoch
from secure_pcm_evidence import campaign_fault_epoch,fault_source_observation


class FaultBootSelection(unittest.TestCase):
    def fixture(self,d):
        build=d/'build';build.mkdir();image=build/'ws63-audio-sign.bin';image.write_bytes(b'synthetic-no-firmware')
        sha=hashlib.sha256(image.read_bytes()).hexdigest()
        declaration=dict(control_node=1,pcm_secure_experiment=True,pcm_wrong_key_role=0,
            files={'ws63-audio-sign.bin':{'sha256':sha}})
        (build/'manifest.json').write_text(json.dumps(declaration))
        uart=d/'23121301.uart.bin';campaign=d/'campaign.json'
        boot=b'[AUDIOPCM] BOOT test node=1\n[AUDIOCTRL] BOOT ws63-audio-control-node-1 scope=test\n'
        old=b'[AUDIOCTRL] FAIL stale-before-reset\n'
        actual=boot+b'[AUDIOCTRL] FAIL where=fixture code=0x1 stage=8\n'
        uart.write_bytes(old+actual)
        expected=dict(node=1,pcm_session_audit=True,build=str(build),pcm_secure_experiment=True,
            pcm_wrong_key_role=0,image_sha256=sha)
        campaign.write_text(json.dumps(dict(expected_boards={'23121301':expected},reset_offsets={'23121301':len(old)})))
        return uart,campaign,build,actual

    def test_explicit_fault_boot_keeps_fail_and_ignores_only_proven_old_prefix(self):
        with TemporaryDirectory() as tmp:
            uart,campaign,_,actual=self.fixture(Path(tmp));data,meta=campaign_fault_epoch(uart,campaign,0,0)
            self.assertEqual(data,actual);self.assertTrue(meta['has_failure_or_exception'])
            self.assertTrue(meta['reset_window_exception_absent']);self.assertEqual(meta['target_role'],0)
            with self.assertRaises(ValueError):campaign_child_epoch(uart,campaign,0)

    def test_exception_before_or_after_boot_remains_a_failure(self):
        for marker in (b'APP|exception:',b'SP error!'):
            for before in (True,False):
                with TemporaryDirectory() as tmp:
                    uart,campaign,_,actual=self.fixture(Path(tmp));q=json.loads(campaign.read_text())
                    offset=q['reset_offsets']['23121301'];old=uart.read_bytes()[:offset]
                    uart.write_bytes(old+(marker+b'\n'+actual if before else actual+marker+b'\n'))
                    _,meta=campaign_fault_epoch(uart,campaign,0,0)
                    self.assertFalse(meta['reset_window_exception_absent'])

    def test_wrong_target_nonsecure_or_untyped_capture_rejected(self):
        with TemporaryDirectory() as tmp:
            uart,campaign,_,_=self.fixture(Path(tmp));original=json.loads(campaign.read_text())
            for key,value in (('pcm_wrong_key_role',1),('pcm_wrong_key_role',True),('pcm_secure_experiment',False)):
                q=json.loads(json.dumps(original));q['expected_boards']['23121301'][key]=value;campaign.write_text(json.dumps(q))
                with self.assertRaises(ValueError):campaign_fault_epoch(uart,campaign,0,0)
            campaign.write_text(json.dumps(original))
            for target in (True,2,None):
                with self.assertRaises(ValueError):campaign_fault_epoch(uart,campaign,0,target)

    def test_mismatched_or_changed_build_image_rejected(self):
        with TemporaryDirectory() as tmp:
            uart,campaign,build,_=self.fixture(Path(tmp));manifest=build/'manifest.json';q=json.loads(manifest.read_text())
            for key,value in (('pcm_wrong_key_role',1),('control_node',2),('pcm_secure_experiment',False)):
                bad=dict(q,**{key:value});manifest.write_text(json.dumps(bad))
                with self.assertRaises(ValueError):campaign_fault_epoch(uart,campaign,0,0)
            manifest.write_text(json.dumps(q));(build/'ws63-audio-sign.bin').write_bytes(b'changed')
            with self.assertRaises(ValueError):campaign_fault_epoch(uart,campaign,0,0)

    def test_new_ambiguous_boot_and_unrecorded_reset_rejected(self):
        with TemporaryDirectory() as tmp:
            uart,campaign,_,actual=self.fixture(Path(tmp));uart.write_bytes(uart.read_bytes()+actual)
            with self.assertRaises(ValueError):campaign_fault_epoch(uart,campaign,0,0)
            uart.write_bytes(actual);q=json.loads(campaign.read_text());q['reset_offsets']['23121301']=True
            campaign.write_text(json.dumps(q))
            with self.assertRaises(ValueError):campaign_fault_epoch(uart,campaign,0,0)

    def test_fault_source_version_is_typed_and_bound_to_both_inputs(self):
        with TemporaryDirectory() as tmp:
            uart,campaign,build,_=self.fixture(Path(tmp));m=build/'manifest.json'
            original=json.loads(m.read_text());capture=json.loads(campaign.read_text())
            for left,right in ((1,0),(0,1),(True,1),(1,True),(2,2),('1','1')):
                a=json.loads(json.dumps(capture));a['expected_boards']['23121301']['pcm_fault_source_version']=left
                campaign.write_text(json.dumps(a));m.write_text(json.dumps(dict(original,pcm_fault_source_version=right)))
                with self.assertRaises(ValueError):campaign_fault_epoch(uart,campaign,0,0)
            a['expected_boards']['23121301'].update(pcm_fault_source_version=1,pcm_period_us=10000);campaign.write_text(json.dumps(a))
            m.write_text(json.dumps(dict(original,pcm_fault_source_version=1,pcm_period_us=10000)))
            self.assertEqual(campaign_fault_epoch(uart,campaign,0,0)[1]['fault_source_version'],1)
            for period in (None,True,20000):
                m.write_text(json.dumps(dict(original,pcm_fault_source_version=1,pcm_period_us=period)))
                with self.assertRaises(ValueError):campaign_fault_epoch(uart,campaign,0,0)


def child_trace(role):
    return (b'[AUDIOCTRL] PARENT_MATERIAL_READY generation=7 acb=0 algorithm=1 key_seen=1 iv_seen=1 sealed=1 irq=0\n'
            b'[AUDIOCTRL] PARENT_AUTH_CONFIRMED generation=7 acb=0 auth=1 encrypted=1 protection=3840 irq=0\n'+
            f'[AUDIOCTRL] CHILD_CRYPTO_RETIRED result=0 generation=7 epoch=2 id=3 acb=0 iob=1 role={role} attempted=1 installed=1 retired=1 parent_protection=3840 child_protection=3840 counters_zero=1 install_result=0 task_checks=12 isr_checks=30 live_failures=0 first_live_failure=0 saturated=0 irq=0\n'.encode()+
            b'[AUDIOCTRL] PARENT_MATERIAL_RETIRED generation=7 fault=0 cleared=1 irq=0\n'
            b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=7 fault=0 notification_error=0 irq=0\n')


class ChildInstallEvidence(unittest.TestCase):
    def test_boot_observation_keeps_failure_and_strict_child_rejects_it(self):
        from secure_pcm_evidence import campaign_boot_epoch
        with TemporaryDirectory() as tmp:
            p=Path(tmp);uart=p/'23121305.uart.bin';campaign=p/'campaign.json'
            boot=b'[AUDIOPCM] STORAGE pcm_pool_max_sdu=1440 tx_slots=8 rx_slots=12 capability=unchanged irq=0\n[AUDIOPCM] BOOT test\n[AUDIOCTRL] BOOT ws63-audio-control-node-1 test\n'
            campaign.write_text(json.dumps({'expected_boards':{'23121305':{'node':1,'pcm_session_audit':True}},'reset_offsets':{'23121305':3}}))
            uart.write_bytes(b'old'+boot)
            _,provenance=campaign_boot_epoch(uart,campaign,0)
            self.assertFalse(provenance['has_failure_or_exception'])
            self.assertNotIn('has_failure_or_exception',campaign_child_epoch(uart,campaign,0)[1])
            for marker in (b'[AUDIOCTRL] FAIL code=-7\n',b'APP|exception:\n',b'SP error!\n'):
                uart.write_bytes(b'old'+boot+marker)
                data,provenance=campaign_boot_epoch(uart,campaign,0)
                self.assertTrue(provenance['has_failure_or_exception']);self.assertIn(marker,data)
                with self.assertRaises(ValueError):campaign_child_epoch(uart,campaign,0)
            with self.assertRaises(ValueError):campaign_boot_epoch(uart,campaign,1)

    def test_distinct_installation_not_pcm_or_air_acceptance(self):
        for role in (0,1):
            r=child_install_observation(child_trace(role),role)
            self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
            self.assertFalse(child_install_observation(child_trace(role),1-role)['observation_pass'])
        self.assertFalse(child_install_observation(trace(0,0),0)['observation_pass'])

    def test_source_order_is_material_then_auth(self):
        lines=child_trace(0).splitlines(keepends=True)
        lines[0],lines[1]=lines[1],lines[0]
        self.assertFalse(child_install_observation(b''.join(lines),0)['observation_pass'])

    def test_explicit_campaign_boot_and_reject_ambiguous_or_wrong_role(self):
        with TemporaryDirectory() as tmp:
            d=Path(tmp);uart=d/'23121301.uart.bin';campaign=d/'campaign.json'
            stale=child_trace(0)
            boot=b'[AUDIOPCM] BOOT test node=1\n[AUDIOCTRL] BOOT ws63-audio-control-node-1 scope=test\n'
            valid=boot+child_trace(0)
            raw=stale+valid;uart.write_bytes(raw)
            manifest={'reset_offsets':{'23121301':len(stale)},
                      'expected_boards':{'23121301':{'node':1,'pcm_session_audit':True}}}
            campaign.write_text(json.dumps(manifest))
            self.assertFalse(child_install_observation(raw,0)['observation_pass'])
            selected,info=campaign_child_epoch(uart,campaign,0)
            self.assertEqual(selected,valid);self.assertEqual(info['pcm_epoch_offset'],len(stale))
            self.assertTrue(child_install_observation(selected,0)['observation_pass'])
            with self.assertRaises(ValueError):campaign_child_epoch(uart,campaign,1)
            for bad in (raw+boot,stale+child_trace(0),raw+b'[AUDIOCTRL] FAIL test\n',
                        raw+b'APP|exception:',raw+b'SP error!'):
                uart.write_bytes(bad)
                with self.assertRaises(ValueError):campaign_child_epoch(uart,campaign,0)
            uart.write_bytes(raw)
            for offset in (None,True,-1,len(raw),len(stale)+len(boot)):
                manifest['reset_offsets']['23121301']=offset;campaign.write_text(json.dumps(manifest))
                with self.assertRaises(ValueError):campaign_child_epoch(uart,campaign,0)

    def test_failed_partial_or_unexercised_lifetimes(self):
        raw=child_trace(0)
        for old,new in ((b'attempted=1',b'attempted=0'),(b'installed=1',b'installed=2'),
                        (b'retired=1',b'retired=0'),(b'counters_zero=1',b'counters_zero=0'),
                        (b'child_protection=3840',b'child_protection=256'),
                        (b'parent_protection=3840',b'parent_protection=0'),
                        (b'install_result=0',b'install_result=-8'),(b'task_checks=12',b'task_checks=0'),
                        (b'isr_checks=30',b'isr_checks=0'),(b'live_failures=0',b'live_failures=1'),
                        (b'first_live_failure=0',b'first_live_failure=-8'),(b'saturated=0',b'saturated=1'),
                        (b'cleared=1',b'cleared=0'),(b'fault=0',b'fault=-8'),(b'key_seen=1',b'key_seen=0'),
                        (b'encrypted=1',b'encrypted=0'),(b'iob=1',b'iob=0'),(b'id=3',b'id=0'),
                        (b'epoch=2',b'epoch=0'),(b'generation=7',b'generation=8')):
            with self.subTest(old=old):self.assertFalse(child_install_observation(raw.replace(old,new,1),0)['observation_pass'])

    def test_missing_duplicate_malformed_and_out_of_order(self):
        raw=child_trace(0)
        for line in raw.splitlines(keepends=True):
            for bad in (raw.replace(line,b''),raw+line):self.assertFalse(child_install_observation(bad,0)['observation_pass'])
        for bad in (raw.replace(b'installed=1',b'installed=bad'),raw.replace(b'installed=1',b'installed=1 installed=1')):
            self.assertFalse(child_install_observation(bad,0)['observation_pass'])
        lines=raw.splitlines(keepends=True);lines[-2],lines[-3]=lines[-3],lines[-2]
        self.assertFalse(child_install_observation(b''.join(lines),0)['observation_pass'])
        for role in (True,2,None):
            with self.assertRaises(ValueError):child_install_observation(raw,role)


def trace(role,target):
    return (f'[AUDIOPCM] PCM_KEY_FAULT_SCOPE target_role={target} installs={int(role==target)} child_only=1 experiment=1 irq=0\n'
            '[AUDIOCTRL] PARENT_AUTH_CONFIRMED auth=1 encrypted=1 protection=3840\n'
            '[AUDIOPCM] END node=1 submitted=30 received=0 bad=0 duplicate=0 consumed=0 zero=27 irq=0\n'
            '[AUDIOPCM] TX_LEDGER valid=1 submitted=30 programmed=30 returned=30 cancelled=0 expired=0 collected=30 free=2 queued=0 inflight=0 done=0 irq=0\n'
            '[AUDIOPCM] RX_NATIVE descriptors=40 errors=30 queued=0 delivered=0 released=0 used=0 overflow=0 invalid=0 stale=0 error_or=16\n'
            '[AUDIOCTRL] SERVICE_CHANNEL_RETIRED native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 rx_used=0 txpd=0 buffers=0 term_failed=0 term_ack=1 term_rx=0 irq=0\n'
            '[AUDIOCTRL] PARENT_MATERIAL_RETIRED cleared=1 fault=0 irq=0\n').encode()


class WrongKeyEvidence(unittest.TestCase):
    def test_both_roles_and_targets_are_narrow_observations(self):
        for role in (0,1):
            for target in (0,1):
                r=wrong_key_observation(trace(role,target),role,target)
                self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
                self.assertEqual(r['records']['end']['zero'],27)

    def test_no_delivery_alone_never_proves_rejection(self):
        raw=trace(0,0)
        for old,new in ((b'programmed=30',b'programmed=0'),(b'errors=30',b'errors=0'),
                        (b'installs=1',b'installs=0'),(b'error_or=16',b'error_or=0'),
                        (b'auth=1',b'auth=0'),(b'received=0',b'received=1'),
                        (b'bad=0',b'bad=1'),(b'delivered=0',b'delivered=1'),
                        (b'collected=30',b'collected=29'),(b'cleared=1',b'cleared=0'),
                        (b'overflow=0',b'overflow=1'),(b'returned=30',b'returned=29'),
                        (b'buffers=0',b'buffers=1'),(b'child_only=1',b'child_only=0')):
            with self.subTest(old=old):self.assertFalse(wrong_key_observation(raw.replace(old,new),0,0)['observation_pass'])

    def test_missing_duplicate_malformed_or_wrong_role(self):
        raw=trace(0,0)
        for line in raw.splitlines(keepends=True):
            for bad in (raw.replace(line,b''),raw+line):
                self.assertFalse(wrong_key_observation(bad,0,0)['observation_pass'])
        for bad in (b'',raw.replace(b'errors=30',b'errors=bad'),raw.replace(b'installs=1',b'installs=1 installs=1')):
            self.assertFalse(wrong_key_observation(bad,0,0)['observation_pass'])
        self.assertFalse(wrong_key_observation(raw,1,0)['observation_pass'])
        for role in (True,2,None):
            with self.assertRaises(ValueError):wrong_key_observation(raw,role,0)


def fault_trace(role=0,target=0):
    raw=trace(role,target).replace(b'PARENT_AUTH_CONFIRMED ',b'PARENT_AUTH_CONFIRMED generation=7 ')
    raw=raw.replace(b'END node=1 ',f'END node={role+1} fault=-8 '.encode())
    raw=raw.replace(b'TX_LEDGER ',b'TX_LEDGER generation=7 ')
    raw=raw.replace(b'PARENT_MATERIAL_RETIRED cleared=1 fault=0',b'PARENT_MATERIAL_RETIRED generation=7 cleared=1 fault=-9')
    raw=b'\n'.join(line for line in raw.splitlines() if b'SERVICE_CHANNEL_RETIRED ' not in line)+b'\n'
    return raw+(
        b'[AUDIOCTRL] SERVICE_CHANNEL_FAULT_RETIRED generation=7 epoch=2 fault=-8 native_fault=-9 owner_fault=0 state=6 native_retired=1 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 rx_used=0 txpd=0 buffers=0 tx_queued=0 tx_inflight=0 tx_done=0 parent_alive=0 irq=0\n'
        b'[AUDIOCTRL] FAULT_CONTROL_RETIRED generation=7 state=faulted irq=0\n'
        b'[AUDIOPCM] REARM_POOLS parent=7 tx_used=0 rx_used=0 credits=2 native_rx=0 txpd=0 buffers=0 queued=0 inflight=0 completed=0 irq=0\n'
        b'[AUDIOPCM] REARM_RETIRED session=1 parent=7 fault=-8 tx_used=0 rx_used=0 credits=2 core_generation=2 state=parked irq=0\n')


class FaultSourceEvidence(unittest.TestCase):
    def fixture(self):
        raw=fault_trace()
        capture=b'[AUDIOPCM] RETIRED_REPORT_CAPTURE session=1 parent=7 captured_us=1350000 stored=1 held=1 dropped=0 irq=0\n'
        at=raw.index(b'[AUDIOPCM] REARM_RETIRED ');raw=raw[:at]+capture+raw[at:]
        return raw+(b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=7 fault=-9 notification_error=0 scope=adapter-not-full-SM irq=0\n'
            b'[AUDIOPCM] FAULT_SOURCE_RUN version=1 parent=7 session=1 generation=1 period_us=10000 fault=-8 generated=30 first_index=0 last_index=29 first_us=1000000 last_us=1290000 stop_observed_us=1300000 stop_kind=4 clock_errors=0 captured_us=1350000 emitted_us=1400000 slot=0 capacity=2 dropped=0 scope=frozen-local-generation-completion-not-observation-window irq=0\n')

    def test_local_source_times_are_distinct_from_observation_and_e2e(self):
        q=fault_source_observation(self.fixture());self.assertTrue(q['observation_pass'])
        self.assertEqual(q['completion_span_us'],290000);self.assertEqual(q['first_completion_to_close_us'],300000)
        self.assertFalse(q['full_acceptance']);self.assertFalse(q['calibrated_e2e_proved'])
        self.assertTrue(fault_source_observation(self.fixture(),10000)['observation_pass'])
        self.assertFalse(fault_source_observation(self.fixture(),20000)['observation_pass'])

    def test_no_source_has_no_duration_claim(self):
        raw=self.fixture().replace(b'submitted=30',b'submitted=0').replace(b'generated=30',b'generated=0').replace(
            b'last_index=29',b'last_index=0').replace(b'first_us=1000000 last_us=1290000',b'first_us=0 last_us=0')
        q=fault_source_observation(raw);self.assertTrue(q['observation_pass']);self.assertEqual(q['status'],'NOT_EXERCISED')
        self.assertIsNone(q['completion_span_us']);self.assertIsNone(q['first_completion_to_close_us'])

    def test_bad_owner_overflow_times_count_and_scope_are_rejected(self):
        raw=self.fixture()
        for old,new in ((b'FAULT_SOURCE_RUN version=1',b'FAULT_SOURCE_RUN version=2'),(b'session=1 generation=1',b'session=2 generation=1'),
            (b'generation=1 period_us',b'generation=2 period_us'),(b'first_index=0 last_index=29',b'first_index=3 last_index=2'),
            (b'generated=30',b'generated=29'),(b'last_us=1290000',b'last_us=999999'),(b'first_us=1000000',b'first_us=0'),
            (b'stop_observed_us=1300000',b'stop_observed_us=1289999'),(b'emitted_us=1400000',b'emitted_us=1349999'),
            (b'clock_errors=0',b'clock_errors=1'),(b'slot=0',b'slot=2'),(b'dropped=0',b'dropped=1'),
            (b'capacity=2',b'capacity=3'),(b'stop_kind=4',b'stop_kind=0'),(b'period_us=10000',b'period_us=0'),
            (b'frozen-local-generation-completion-not-observation-window',b'observation-window')):
            with self.subTest(old=old):self.assertFalse(fault_source_observation(raw.replace(old,new))['observation_pass'])

    def test_missing_duplicate_and_early_records_do_not_pass(self):
        raw=self.fixture();lines=raw.splitlines(keepends=True)
        for tag in (b'FAULT_SOURCE_RUN ',b'RETIRED_REPORT_CAPTURE ',b'REARM_RETIRED ',b'PARENT_AUTH_RETIRED ',b'END '):
            line=next(x for x in lines if tag in x)
            self.assertFalse(fault_source_observation(raw.replace(line,b''))['observation_pass'])
            self.assertFalse(fault_source_observation(raw+line)['observation_pass'])
        lines[-1],lines[-2]=lines[-2],lines[-1]
        self.assertFalse(fault_source_observation(b''.join(lines))['observation_pass'])


class FaultExitEvidence(unittest.TestCase):
    def test_separate_contract_preserves_normal_failure(self):
        for role in (0,1):
            for target in (0,1):
                raw=fault_trace(role,target);r=wrong_key_fault_exit_observation(raw,role,target)
                self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
                self.assertFalse(r['normal_exit_observation_pass'])
                self.assertFalse(wrong_key_observation(raw,role,target)['observation_pass'])

    def test_retained_resources_parent_generation_and_faults(self):
        raw=fault_trace()
        for old,new in ((b'txpd=0',b'txpd=1'),(b'buffers=0',b'buffers=1'),
                        (b'tx_done=0',b'tx_done=1'),(b'rx_used=0',b'rx_used=1'),
                        (b'parent_alive=0',b'parent_alive=1'),(b'native_retired=1',b'native_retired=0'),
                        (b'state=6',b'state=5'),(b'parent=7',b'parent=8'),
                        (b'fault=-8',b'fault=bad'),(b'cleared=1',b'cleared=0'),
                        (b'core_generation=2',b'core_generation=1'),(b'state=parked',b'state=running'),
                        (b'errors=30',b'errors=0'),(b'programmed=30',b'programmed=0')):
            with self.subTest(old=old):self.assertFalse(wrong_key_fault_exit_observation(raw.replace(old,new),0,0)['observation_pass'])

    def test_missing_duplicates_and_order(self):
        raw=fault_trace()
        for line in raw.splitlines(keepends=True):
            for bad in (raw.replace(line,b''),raw+line):
                self.assertFalse(wrong_key_fault_exit_observation(bad,0,0)['observation_pass'])
        lines=raw.splitlines(keepends=True)
        lines[-1],lines[-2]=lines[-2],lines[-1]
        self.assertFalse(wrong_key_fault_exit_observation(b''.join(lines),0,0)['observation_pass'])


if __name__=='__main__':unittest.main()
