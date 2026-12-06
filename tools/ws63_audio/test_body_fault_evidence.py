"""Read-only admission/retirement models; no physical reset, RF or recovery claims."""
import contextlib
import io
import unittest
from unittest.mock import patch
from body_fault_evidence import capture_profile,retirement
from test_body_restart_evidence import restart_build
import test_secure_pcm_evidence as secure_fixture


def pair():
    return {sn:dict(restart_build(n),pcm_rx_identity_diag_version=2,
        pcm_tx_checked_copy_experiment=True,pcm_recovery_experiment=False)
        for sn,n in (('23121301',1),('23121305',2))}


class BodyFaultEvidence(unittest.TestCase):
    def test_same_normal_BODY_admission_with_no_automatic_recovery(self):
        capture_profile(pair())
        p=pair()
        for b in p.values():b['pcm_body_fault_callbacks_version']=1
        capture_profile(p)
        for key,value in (('pcm_recovery_experiment',True),('pcm_recovery_experiment',0),
            ('pcm_rx_identity_diag_version',True),('pcm_rx_identity_diag_version',1),
            ('pcm_tx_checked_copy_experiment',False),('pcm_body_restart_version',0),
            ('pcm_sdu_bytes',640),('pcm_receive_cache_ms',20),('pcm_body_fault_callbacks_version',True),
            ('pcm_body_fault_callbacks_version',1)):
            p=pair();p['23121305'][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):capture_profile(p)

    def test_strict_local_retirement_is_not_quality_or_recovery(self):
        raw=secure_fixture.FaultSourceEvidence().fixture();q=retirement(raw)
        self.assertTrue(q['observation_pass']);self.assertFalse(q['full_acceptance'])
        self.assertFalse(q['automatic_recovery_proven']);self.assertFalse(q['whole_Controller_fence_proven'])
        self.assertEqual(q['records']['end']['received'],0) # never calls this a PCM success

    def test_sustained_fault_profile_requires_paired_live_ready_and_callbacks(self):
        import json
        from pathlib import Path
        import tempfile
        import control_campaign as c
        from test_idle_timeout import IdleTimeoutEvidence
        from test_periodic_body_capture import frozen

        sustained={sn:dict(IdleTimeoutEvidence.cancel_build(node),pcm_idle_timeout_version=0,
                           pcm_idle_cancel_observation_version=0,pcm_service_duration_version=4,
                           pcm_duration_ms=30000,pcm_body_fault_callbacks_version=1,
                           pcm_rx_identity_diag_version=2,pcm_tx_checked_copy_experiment=True,
                           pcm_recovery_experiment=False) for sn,node in (('23121301',1),('23121305',2))}
        self.assertEqual(capture_profile(sustained,2),(10000,320,False))
        for profile,version in ((pair(),2),(sustained,1),(sustained,True)):
            with self.assertRaises(ValueError):capture_profile(profile,version)
        for field,value in (('pcm_duration_ms',29990),('pcm_body_fault_callbacks_version',0),
                            ('pcm_recovery_experiment',True)):
            mismatched=dict(sustained,**{'23121305':dict(sustained['23121305'],**{field:value})})
            with self.subTest(field=field),self.assertRaises(ValueError):capture_profile(mismatched,2)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);paths,_=frozen(root)
            for path,flags in zip(paths,sustained.values()):
                manifest=Path(path)/'manifest.json'
                manifest.write_text(json.dumps(json.loads(manifest.read_text())|flags))
            argv=['campaign','sustained-fault','--node1-build',paths[0],'--node2-build',paths[1],
                  '--seconds','80','--periodic-body-capture','--periodic-body-fault-capture',
                  '--reset-client-after-stream-ms','1000']
            with (patch.object(c,'ROOT',root),patch.object(c,'Session',side_effect=RuntimeError('MODEL only')) as device,
                  patch.object(c,'analyze',return_value={'pass':False}),
                  contextlib.redirect_stderr(io.StringIO()),contextlib.redirect_stdout(io.StringIO())):
                with patch('sys.argv',argv),self.assertRaises(SystemExit):c.main()
                device.assert_not_called()
                with patch('sys.argv',argv+['--periodic-body-fault-trigger','native-ready']):
                    self.assertEqual(c.main(),1)
                device.assert_called_once()
            manifest=json.loads((root/'artifacts/ws63-audio/sustained-fault/campaign.json').read_text())
            self.assertEqual(manifest['periodic_body_fault_capture_version'],2)
            self.assertEqual(manifest['fault_injection']['trigger_mode'],'paired-native-ready')

    def test_missing_duplicate_old_owner_and_live_resources_reject(self):
        raw=secure_fixture.FaultSourceEvidence().fixture()
        for tag in ('END','SERVICE_CHANNEL_FAULT_RETIRED','FAULT_CONTROL_RETIRED','REARM_POOLS',
                    'REARM_RETIRED','TX_LEDGER','PARENT_MATERIAL_RETIRED','PARENT_AUTH_RETIRED','FAULT_SOURCE_RUN'):
            row=next(x+b'\n' for x in raw.splitlines() if (' '+tag+' ').encode() in x)
            with self.subTest(tag=tag):
                self.assertFalse(retirement(raw.replace(row,b''))['observation_pass'])
                self.assertFalse(retirement(raw+row)['observation_pass'])
        for old,new in ((b'epoch=2 fault=',b'epoch=0 fault='),(b'parent=7 tx_used=0',b'parent=8 tx_used=0'),
            (b'native_retired=1',b'native_retired=0'),(b'parent_alive=0',b'parent_alive=1'),
            (b'collected=30',b'collected=29'),(b'credits=2',b'credits=1'),
            (b'fault=-8 submitted=',b'fault=0 submitted='),(b'cleared=1',b'cleared=0'),
            (b'dropped=0',b'dropped=1')):
            with self.subTest(old=old):self.assertFalse(retirement(raw.replace(old,new))['observation_pass'])
        self.assertFalse(retirement(raw+b'[AUDIOCTRL] RECOVERY_BEGIN generation=8\n')['observation_pass'])
        self.assertFalse(retirement(raw+b'APP|exception: fault\n')['observation_pass'])

    def test_fault_reset_cli_requires_explicit_scope_before_device_access(self):
        import control_campaign as c
        base=['campaign','model','--node1-build','/not/a/build','--node2-build','/not/a/build']
        for options in (['--periodic-body-fault-capture'],
                        ['--periodic-body-fault-capture','--reset-client-after-stream-ms','250'],
                        ['--periodic-body-fault-capture','--periodic-body-capture']):
            with patch('sys.argv',base+options),patch.object(c,'Session') as device,contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):c.main()
                device.assert_not_called()

    def test_native_ready_is_explicit_live_OPEN_not_public_START(self):
        from control_campaign import both_native_ready,both_streaming,current_boot
        wire=b'ab'*56;sed=b'fc'*10
        def row(role):return b'[AUDIOCTRL] SERVICE_CHANNEL_READY generation=1 epoch=1 role='+str(role).encode()+b' handle=1 associated=3 tx=1 rx=1 observed_generation=1 status=32896 irq=0 wire='+wire+b' map='+sed+b'\n'
        ready={sn:row(role) for sn,role in (('a',0),('b',1))}
        self.assertTrue(both_native_ready(ready));self.assertFalse(both_streaming(ready))
        for old,new in ((b'role=1',b'role=0'),(b'epoch=1',b'epoch=2'),(b'tx=1',b'tx=0'),
            (b'observed_generation=1',b'observed_generation=2'),(b'irq=0',b'irq=1'),
            (wire,b'ac'*56),(sed,b'fe'*10)):
            with self.subTest(old=old):self.assertFalse(both_native_ready(dict(ready,b=ready['b'].replace(old,new))))
        for extra in (row(1),b'[AUDIOCTRL] FAIL where=x\n',b'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=1\n',
                      b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=1 irq=0\n'):
            self.assertFalse(both_native_ready(dict(ready,b=ready['b']+extra)))
        for sn in ready:
            self.assertEqual(current_boot(ready[sn],0,True),b'') # old/live prefix alone is insufficient

    def test_formal_callback_metadata_CRC_is_independent_and_not_air_proof(self):
        import struct,zlib
        from body_fault_evidence import callback_samples
        from secure_pcm_evidence import fault_source_observation
        for node,base in ((1,0x8002),(2,0x1001)):
            raw=secure_fixture.FaultSourceEvidence().fixture().replace(b'END node=1 ',f'END node={node} '.encode()).replace(b'received=0',b'received=4')
            source=fault_source_observation(raw,10000)
            header=f'[AUDIOPCM] FAULT_CALLBACK_SCOPE version=1 parent=7 session=1 node={node} samples=4 capacity=4 captured_us=1350000 irq=0\n'.encode()
            rows=b''.join(f'[AUDIOPCM] FAULT_CALLBACK_SAMPLE version=1 parent=7 session=1 slot={i} generation=1 seq={i+4} frame={i} bytes=320 crc={zlib.crc32(struct.pack("<160H",*((base+i*160+j)&65535 for j in range(160)))):08x} capture_us={1100000+i*10000} irq=0\n'.encode() for i in range(4))
            q=callback_samples(raw+header+rows,source,node)
            self.assertTrue(q['observation_pass']);self.assertFalse(q['full_acceptance']);self.assertFalse(q['RF_proven'])
            for change in (rows[:-8],rows+rows[:rows.index(b'\n')+1],rows.replace(b'slot=1',b'slot=0'),
                rows.replace(b'parent=7',b'parent=8'),rows.replace(b'bytes=320',b'bytes=318'),
                rows.replace(b'frame=1',b'frame=2'),rows.replace(b'generation=1',b'generation=2')):
                with self.subTest(node=node):self.assertFalse(callback_samples(raw+header+change,source,node)['observation_pass'])
            self.assertFalse(callback_samples(raw+rows,source,node)['observation_pass'])
            self.assertFalse(callback_samples(raw+header+header+rows,source,node)['observation_pass'])
