import copy
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from body_transport_evidence import capture_profile
from pcm_profile import campaign_profile
from test_body_transport_evidence import build
from tx_pressure_evidence import FIELDS,observation


def record(tag,**values):
    row=dict.fromkeys(FIELDS[tag].split(),0);row.update(values)
    return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in row.items())+'\n').encode()


def fixture(state=2):
    raw=record('TX_PRESSURE_SCOPE',version=1,parent=7,generation=1,capacity=4,seen=1,used=1,retired=1)
    raw+=record('SOURCE_REJECT',generation=1,index=13,period_us=10000,result=-5,
        generated_us=10000,attempted_us=10001,observed_us=10020,tx_used=2)
    raw+=record('TX_PRESSURE',index=13,parent=7,generation=1,before_us=10003,after_us=10006,
        used=2,core_i=2,handle=3,native_parent=7,native_generation=1,
        inflight=2 if state==2 else 1,done=int(state==3),submitted=13,programmed=13,returned=12 if state==3 else 11,collected=11)
    for i in range(2):
        s=state if i==0 else 2
        raw+=record('TX_PRESSURE_CORE',row=i,state=2,ticket=12+i,generated_us=9900,submitted_us=9901,deadline_us=19000)
        raw+=record('TX_PRESSURE_NATIVE',row=i,state=s,ticket=12+i,generation=1,bytes=323,index=17+i,
            submitted_us=9902,programmed_us=9910,returned_us=10002 if s==3 else 0,deadline_us=19000,
            pd_valid=1,pd=900+28*i,status8=0x2000,status10=0x80,
            retired_valid=int(s==3),retired_result=-14 if s==3 else 0,
            retired_status_valid=int(s==3),retired_status8=0x2000 if s==3 else 0,retired_status10=0x80 if s==3 else 0)
    return raw+b'[AUDIOPCM] TX_REJECT credit=1 full=0 state=0 busy=0 expired=0 irq=0\n'+\
        b'[AUDIOPCM] STATS tx_used=0 rx_used=0 credits=2\n'+\
        b'[AUDIOPCM] TX_LEDGER generation=7 valid=1 submitted=20 collected=20 free=2 queued=0 inflight=0 done=0 irq=0\n'+context()


def context():
    return b'[AUDIOCTRL] SERVICE_CHANNEL_READY generation=7 epoch=1 role=0 handle=3 irq=0\n'+\
        b'[AUDIOPCM] SOURCE_RUN version=1 parent=7 generation=1 generated=100 irq=0\n'


class PressureEvidence(unittest.TestCase):
    def test_link_audit_does_not_use_following_rodata_as_instructions(self):
        from build_audio import cold_control_call_witness,sized_function_assembly
        asm='00000100 <caller>:\n 100: 0001 nop\n 102: 8082 ret\n 104: 000000ef jal ra,200 <target>\n00000200 <target>:\n 200: 8082 ret\n'
        nm='00000100 00000004 T caller\n00000200 00000002 T target\n'
        self.assertTrue(cold_control_call_witness(asm,'caller','target'))
        self.assertFalse(cold_control_call_witness(sized_function_assembly(asm,nm),'caller','target'))
    def test_inflight_bits_do_not_imply_retirement_or_ack(self):
        result=observation(fixture())
        self.assertTrue(result['observation_complete'],result)
        self.assertEqual([r['resource_state'] for r in result['samples'][0]['resources']],['NATIVE_INFLIGHT']*2)
        self.assertFalse(result['air_result_proven']);self.assertFalse(result['full_acceptance'])
        self.assertEqual(result['samples'][0]['snapshot_duration_us'],3)
    def test_done_is_safe_retirement_waiting_host_not_success(self):
        result=observation(fixture(3));self.assertTrue(result['observation_complete'],result)
        self.assertEqual(result['samples'][0]['resources'][0]['resource_state'],'NATIVE_DONE_WAITING_HOST')
        self.assertEqual(result['samples'][0]['native'][0]['retired_result'],-14)
    def test_public_completion_pending_and_queued_are_separate(self):
        raw=fixture();raw=raw.replace(b'core_q=0 core_i=2 core_done=0',b'core_q=1 core_i=0 core_done=1')
        raw=raw.replace(b'free=0 queued=0 inflight=2 done=0',b'free=2 queued=0 inflight=0 done=0')
        lines=raw.splitlines(keepends=True)
        for i,line in enumerate(lines):
            if b'TX_PRESSURE_NATIVE ' in line:
                row=0 if b'row=0 ' in line else 1;lines[i]=record('TX_PRESSURE_NATIVE',row=row)
            if b'TX_PRESSURE_CORE ' in line:
                lines[i]=line.replace(b'state=2',b'state=1' if b'row=0 ' in line else b'state=3')
        r=observation(b''.join(lines));self.assertTrue(r['observation_complete'],r)
        self.assertEqual([v['resource_state'] for v in r['samples'][0]['resources']],['PUBLIC_QUEUED','PUBLIC_COMPLETION_PENDING'])
    def test_missing_or_wrong_identity_bracket_and_overflow_fail_closed(self):
        for before,after in ((b'version=1 parent=7',b'version=2 parent=7'),(b'overflow=0',b'overflow=1'),
            (b'invalid=0',b'invalid=1'),(b'saturated=0',b'saturated=1'),(b'retired=1',b'retired=0'),
            (b'before_us=10003',b'before_us=9999'),(b'after_us=10006',b'after_us=10021'),
            (b'native_parent=7',b'native_parent=8'),(b'native_generation=1',b'native_generation=2'),
            (b'core_result=0',b'core_result=-5'),(b'native_result=0',b'native_result=-2'),
            (b'bytes=323',b'bytes=320'),(b'credit=1 ',b'credit=0 '),(b'pd_valid=1',b'pd_valid=0'),
            (b'row=1 state=2 ticket=13',b'row=1 state=2 ticket=12'),(b'state=2 ticket=12 generation=1',b'state=3 ticket=12 generation=1')):
            with self.subTest(before=before):self.assertFalse(observation(fixture().replace(before,after))['observation_complete'])
        for tag in ('TX_PRESSURE_SCOPE','TX_PRESSURE','TX_PRESSURE_CORE','TX_PRESSURE_NATIVE','SOURCE_REJECT'):
            lines=fixture().splitlines(keepends=True);chosen=next(x for x in lines if b'] '+tag.encode()+b' ' in x)
            self.assertFalse(observation(fixture().replace(chosen,b'',1))['observation_complete'])
            self.assertFalse(observation(fixture()+chosen)['observation_complete'])
            self.assertFalse(observation(fixture().replace(chosen,chosen.replace(b'irq=0',b'irq=0 irq=0')))['observation_complete'])
    def test_zero_rejections_is_no_event_not_a_repair_claim(self):
        raw=record('TX_PRESSURE_SCOPE',version=1,parent=7,generation=1,capacity=4,retired=1)
        raw+=b'[AUDIOPCM] TX_REJECT credit=0 full=0 state=0 busy=0 expired=0 irq=0\n'+\
            b'[AUDIOPCM] STATS tx_used=0 rx_used=0 credits=2\n'+\
            b'[AUDIOPCM] TX_LEDGER generation=7 valid=1 submitted=100 collected=100 free=2 queued=0 inflight=0 done=0 irq=0\n'+context()
        r=observation(raw);self.assertTrue(r['observation_complete'],r);self.assertEqual(r['samples'],[])
        self.assertFalse(observation(raw.replace(b'parent=7 generation=1 generated=100',b'parent=7 generation=2 generated=100'))['observation_complete'])
        self.assertFalse(observation(raw.replace(b'role=0 handle=3',b'role=0 handle=65535'))['observation_complete'])
        self.assertFalse(observation(raw.replace(b'generated=100 irq=0',b'generated=0 irq=0'))['observation_complete'])
    def test_child_identity_and_descriptor_aliases_are_not_accepted(self):
        for before,after in ((b'epoch=1 role=0 handle=3',b'epoch=1 role=0 handle=4'),
            (b'parent=7 generation=1 generated=100',b'parent=8 generation=1 generated=100'),
            (b'index=18 ',b'index=17 '),(b'pd=928 ',b'pd=900 '),(b'pd=928 ',b'pd=929 ')):
            with self.subTest(before=before):self.assertFalse(observation(fixture().replace(before,after))['observation_complete'])
        self.assertFalse(observation(fixture().replace(context(),b''))['observation_complete'])
        self.assertFalse(observation(fixture()+context())['observation_complete'])
    def test_typed_explicit_profile_never_silently_downgrades(self):
        builds={'a':dict(build(1),pcm_tx_pressure_version=1),'b':dict(build(2),pcm_tx_pressure_version=1)}
        self.assertEqual(capture_profile(builds,pressure=True),(10000,320,False))
        with self.assertRaises(ValueError):capture_profile(builds)
        with self.assertRaises(ValueError):campaign_profile(builds)
        for value in (0,True,None,'1',2):
            bad=copy.deepcopy(builds);bad['b']['pcm_tx_pressure_version']=value
            with self.assertRaises(ValueError):capture_profile(bad,pressure=True)
        for value in (True,None,'0',1):
            bad={'a':dict(build(1),pcm_tx_pressure_version=value),'b':build(2)}
            with self.assertRaises(ValueError):capture_profile(bad)
    def test_capture_copies_pressure_identity_before_device_access(self):
        import control_campaign as c
        for selected in (False,True):
            with self.subTest(selected=selected),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);paths=[]
                for node in (1,2):
                    folder=root/str(node);folder.mkdir();image=b'no-device-fixture'
                    (folder/'ws63-audio-sign.bin').write_bytes(image)
                    meta=dict(build(node),control_node=node,pcm_tx_pressure_version=1,
                        files={'ws63-audio-sign.bin':{'sha256':hashlib.sha256(image).hexdigest()}})
                    (folder/'manifest.json').write_text(json.dumps(meta));paths.append(str(folder))
                args=['control_campaign','pressure-model','--node1-build',paths[0],'--node2-build',paths[1],'--body-transport-capture']
                if selected:args.append('--tx-pressure-capture')
                with patch.object(sys,'argv',args),patch.object(c,'ROOT',root), \
                     patch.object(c,'Session',side_effect=RuntimeError('MODEL: before device IO')) as session, \
                     patch.object(c,'analyze',return_value={'pass':False}),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    if selected:self.assertEqual(c.main(),1)
                    else:
                        with self.assertRaises(SystemExit) as e:c.main()
                        self.assertEqual(e.exception.code,2)
                if selected:
                    session.assert_called_once()
                    m=json.loads((root/'artifacts/ws63-audio/pressure-model/campaign.json').read_text())
                    self.assertEqual(m['tx_pressure_capture_version'],1)
                    self.assertEqual(capture_profile(m['expected_boards'],pressure=True),(10000,320,False))
                    self.assertTrue((root/'artifacts/ws63-audio/pressure-model/tx_pressure_evidence.py').is_file())
                else:session.assert_not_called();self.assertFalse((root/'artifacts').exists())


if __name__=='__main__':unittest.main()
