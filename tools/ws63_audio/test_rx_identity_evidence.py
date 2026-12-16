"""Independent UART metadata fixtures; no hardware or clock calibration claim."""
import unittest
from pcm_profile import expected_wire, campaign_profile
from rx_identity_evidence import rx_identity_observation,rx_task_window_observation


def fixture(role=0,carry=False):
    wire=expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3)
    instant=int.from_bytes(wire[2:6],'little')
    rows=['[AUDIOPCM] TRACE generation=19',
        '[AUDIOPCM] RX_IDENTITY_SCOPE generation=7 seen=300 derived=300 invalid=0 mapped=300 clock_errors=0 event_match=300 sed_match=0 phase_in_group=300 samples=4 capacity=4 saturated=0 origin=0 irq=0']
    for i in range(4):
        group=65534+i;start=(instant+group*80)%2**30
        fields=dict(slot=i,generation=7,source_generation=19,epoch=2,base=group,counter=group,group=group,sdu=group,
            ordinal=0,position=0,fragment=0,group_start=start,delivery=start,delivery_fine=0,
            native_event=group%65536,sed_group=0,control=0,bytes=1440,irq=0)
        # Raw fine125 is an exact wrap carry at MASK, regardless of G mapping.
        raw=2**30-1 if carry else start+3
        time=dict(slot=i,generation=7,epoch=2,result=0,raw=raw,raw_fine=125 if carry else 0,
            local=0 if carry else raw,local_fine=0,remote=(start+4)%2**30,remote_fine=0,reference=100+i,phase_us=500,irq=0)
        profile=dict(slot=i,generation=7,epoch=2,first=role,instant=instant,group_ticks=80,period_us=10000,
            sdu_bytes=1440,pdu_bytes=1447,new_packets=1,flush=1,anchor_us=0,reference_us=0,irq=0)
        for tag,data in (('RX_IDENTITY',fields),('RX_IDENTITY_TIME',time),('RX_IDENTITY_PROFILE',profile)):
            rows.append('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in data.items()))
    return ('\n'.join(rows)+'\n').encode(),wire


def task_fixture(role=0):
    data,wire=fixture(role);rows=[];start=int.from_bytes(wire[2:6],'little')
    for i in range(4):
        group=(start+(65534+i)*80)%2**30;local=(group+(400 if role else 0))%2**30
        fine=7 if role else 0;absolute=((group+3)*125-fine)%(2**30*125)
        before=10000000+i*10000;delta=group*125-absolute
        c=dict(slot=i,generation=7,epoch=2,result=0,before_us=before,after_us=before+5,
            local_tick=(local+3)%2**30,remote=absolute//125,remote_fine=absolute%125,irq=0)
        r=dict(slot=i,generation=7,epoch=2,owner=7,sequence=100+i,event=(65534+i)%65536,
            remote=group,local=local,fine=fine,interval=80,observed_us=before-500,role=role,irq=0)
        w=dict(slot=i,generation=7,epoch=2,result=0,host_us=before-1,earliest_us=before+delta-126,
            latest_us=before+5+delta+1,delta_us=delta,margin_us=1,horizon_us=1000000,
            rate_ppm=0,association_us=0,read_us=1,bound_verified=0,model='offset-only',irq=0)
        for tag,values in (('RX_TASK_CAPTURE',c),('RX_TASK_REFERENCE',r),('RX_TASK_WINDOW',w)):
            rows.append('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in values.items()))
    return data+('\n'.join(rows)+'\n').encode(),wire


class RxIdentityEvidence(unittest.TestCase):
    def observe(self,data,wire,role=0):return rx_identity_observation(data,7,2,role,wire)

    def test_prefix_diagnostic_accounting_never_omits_formal_projection(self):
        from rx_identity_evidence import diagnostic_observation
        data,wire=fixture()
        data=data.replace(b'mapped=300',b'mapped=4').replace(b'phase_in_group=300',b'phase_in_group=4')
        row=b'[AUDIOPCM] RX_IDENTITY_DIAG version=2 parent=7 attempted=4 omitted=296 projections=300 projection_failures=0 capacity=4 scope=parent-lifetime-diagnostic-prefix-formal-projection-per-frame irq=0\n'
        q=rx_identity_observation(data+row,7,2,0,wire,diagnostic_version=2)
        self.assertTrue(q['observation_pass'],q['checks']);self.assertFalse(q['full_phase_attempt_coverage'])
        self.assertFalse(q['full_acceptance']);self.assertFalse(diagnostic_observation(data+row,7,1)['observation_pass'])
        self.assertFalse(diagnostic_observation(data,7,2)['observation_pass'])
        for a,b in ((b'omitted=296',b'omitted=295'),(b'projections=300',b'projections=4'),
            (b'attempted=4',b'attempted=5'),(b'parent=7',b'parent=8'),(b'irq=0',b'irq=1')):
            self.assertFalse(diagnostic_observation(data+row.replace(a,b),7,2)['observation_pass'],a)
        self.assertFalse(diagnostic_observation(data+row+row,7,2)['observation_pass'])
        self.assertTrue(diagnostic_observation(data+row.replace(b'projection_failures=0',b'projection_failures=1'),7,2)['observation_pass'])
        for v in (0,True,'2',3):
            with self.assertRaises(ValueError):diagnostic_observation(data,7,v)

    def test_exact_both_roles_and_raw_carry(self):
        for role in (0,1):
            for carry in (False,True):
                data,wire=fixture(role,carry);r=self.observe(data,wire,role)
                self.assertTrue(r['observation_pass'],r['checks']);self.assertFalse(r['full_acceptance'])
                self.assertEqual([w['native_event'] for w in r['witnesses']],[65534,65535,0,1])
                self.assertEqual(r['record']['sed_match'],0) # SED76 is not an origin proof.

    def test_owner_scope_and_metadata_fail_closed(self):
        data,wire=fixture()
        for old,new in ((b'generation=7',b'generation=6'),(b'epoch=2',b'epoch=3'),
            (b'source_generation=19',b'source_generation=7'),(b'irq=0',b'irq=1'),
            (b'origin=0',b'origin=1'),(b'saturated=0',b'saturated=1'),
            (b'seen=300',b'seen=301'),(b'mapped=300',b'mapped=299'),
            (b'base=65534',b'base=549755813888'),(b'counter=65534',b'counter=65535'),
            (b'ordinal=0',b'ordinal=1'),(b'control=0',b'control=8'),(b'control=0',b'control=65536'),(b'fragment=0',b'fragment=1'),
            (b'position=0',b'position=1'),(b'new_packets=1',b'new_packets=2'),
            (b'bytes=1440',b'bytes=1448'),(b'period_us=10000',b'period_us=5000'),
            (b'delivery_fine=0',b'delivery_fine=1'),(b'phase_us=500',b'phase_us=501'),
            (b'raw_fine=0',b'raw_fine=126'),(b'result=0',b'result=-3'),
            (b'reference=100',b'reference=0')):
            r=self.observe(data.replace(old,new,1),wire)
            self.assertFalse(r['observation_pass'],(old,r['checks']))
        line=next(x for x in data.splitlines(keepends=True) if b'RX_IDENTITY_TIME ' in x)
        for bad in (data+line,data.replace(line,b'',1),data.replace(b'slot=1',b'slot=0',1),
            data.replace(b'phase_us=500',b'phase_us=500 phase_us=500',1)):
            self.assertFalse(self.observe(bad,wire)['observation_pass'])
        # The actual producer reads u16(RXPD+4), not a byte. Preserve unknown
        # upper header bits; only bits3..7 select the audited PDU ordinal.
        self.assertTrue(self.observe(data.replace(b'control=0',b'control=32768'),wire)['observation_pass'])

    def test_origin_hypothesis_is_separate_and_never_fitted(self):
        data,wire=fixture()
        bad=data.replace(b'event_match=300',b'event_match=299').replace(b'native_event=65534',b'native_event=65533')
        r=self.observe(bad,wire);self.assertTrue(r['integrity_pass']);self.assertFalse(r['zero_origin_observation_supported'])
        # Internally consistent wrong-group phase is a real failed hypothesis.
        bad=data.replace(b'phase_in_group=300',b'phase_in_group=296')
        import re
        bad=re.sub(rb'remote=(\d+)',lambda m:b'remote='+str(int(m[1])+80).encode(),bad)
        bad=bad.replace(b'phase_us=500',b'phase_us=10500')
        r=self.observe(bad,wire);self.assertTrue(r['integrity_pass']);self.assertFalse(r['observation_pass'])

    def test_wire_contract_and_supported_scope(self):
        data,wire=fixture()
        value=int.from_bytes(wire,'little')
        for offset,width,new in ((16,32,2**30),(48,16,40),(284,20,5000),(348,4,2),(424,8,2),(120,24,5)):
            changed=((value&~(((1<<width)-1)<<offset))|(new<<offset)).to_bytes(56,'little')
            self.assertFalse(self.observe(data,changed)['observation_pass'])
        for args in ((True,2,0,wire),(7,0,0,wire),(7,2,True,wire),(7,2,0,wire[:-1])):
            with self.assertRaises(ValueError):rx_identity_observation(data,*args)

    def test_manifest_flag_is_paired_boolean_and_requires_pcm(self):
        from test_pcm_profile import high_pcm_build
        base=high_pcm_build();b=dict(base,pcm_rx_identity_audit=True)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for value in (1,'true',None):
            with self.assertRaises(ValueError):campaign_profile({'a':dict(base,pcm_rx_identity_audit=value),'b':base})
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':base})
        b=dict(b,pcm_session_audit=False)
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':b})

    def test_campaign_observation_uses_actual_child_owner_and_wire(self):
        import contextlib,io,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import phy_evidence
        from test_pcm_profile import high_pcm_build
        from test_pcm_observation_evidence import Pcm1440Observation,RadioTaskClockObservation
        from test_phy_evidence import fixture as phy_fixture
        for enabled,damage,passed in ((False,'missing',True),(True,'good',True),
                (True,'missing',False),(True,'owner',False),(True,'wire',False),
                (True,'window',True),(True,'bad-window',False)):
            base=high_pcm_build()
            if enabled:base['pcm_rx_identity_audit']=True
            window=damage in ('window','bad-window')
            if window:base.update(pcm_rx_task_window_audit=True,pcm_radio_task_clock_audit=True)
            expected={str(role):dict(base,node=role+1) for role in (0,1)}
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp);(p/'campaign.json').write_text(json.dumps({'expected_boards':expected}))
                for role in (0,1):
                    data,_,ready=phy_fixture(role);rows,wire=task_fixture(role) if window else fixture(role)
                    data=data.replace(ready,ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),wire.hex().encode()))
                    # Public stream has its own generation, unlike native7.
                    rows=b'\n'.join(line for line in rows.split(b'\n') if not line.startswith(b'[AUDIOPCM] TRACE '))
                    if damage=='missing':rows=b''
                    if damage=='owner':rows=rows.replace(b'generation=7',b'generation=6')
                    if damage=='wire':rows=rows.replace(b'pdu_bytes=1447',b'pdu_bytes=1440')
                    if damage=='bad-window':rows=rows.replace(b'bound_verified=0',b'bound_verified=1')
                    if window:rows+=RadioTaskClockObservation.trace(role)
                    (p/(str(role)+'.uart.bin')).write_bytes(data+Pcm1440Observation.trace(role).replace(b'generation=7',b'generation=19')+rows)
                def selected(uart,*args):return uart.read_bytes(),{'reset_offset':0}
                output=io.StringIO()
                with patch('sys.argv',['phy_evidence',tmp]),patch.object(phy_evidence,'campaign_boot_epoch',side_effect=selected), \
                     patch.object(phy_evidence,'campaign_child_epoch',side_effect=selected),contextlib.redirect_stdout(output):
                    with self.assertRaises(SystemExit) as e:phy_evidence.main()
                result=json.loads(output.getvalue())
                self.assertEqual(e.exception.code,0 if passed else 1,(damage,{k:v.get('rx_identity',{}).get('checks') for k,v in result['boards'].items()}))
                if enabled:self.assertEqual(result['rx_identity_pair_observed'],passed or damage=='bad-window')
                else:self.assertNotIn('rx_identity_pair_observed',result)
                if window:self.assertEqual(result['rx_task_window_pair_observed'],passed)
                else:self.assertNotIn('rx_task_window_pair_observed',result)
                self.assertFalse(result['full_acceptance'])


class RxTaskWindowEvidence(unittest.TestCase):
    def test_failed_origin_never_becomes_positive_during_phase_diagnosis(self):
        data,wire=task_fixture(1)
        data=data.replace(b'phase_in_group=300',b'phase_in_group=296')
        def replay(sample,diagnose):
            return rx_task_window_observation(sample,7,2,1,wire,diagnose_phase=diagnose)
        old=replay(data,False)
        diagnostic=replay(data,True)
        self.assertEqual(old['samples'],[])
        self.assertEqual(len(diagnostic['samples']),4)
        self.assertTrue(diagnostic['checks']['exact_target_window'])
        for report in (old,diagnostic):
            self.assertFalse(report['observation_pass'])
            self.assertFalse(report['checks']['owned_identity'])
        bad=replay(data.replace(b'margin_us=1',b'margin_us=2',1),True)
        self.assertFalse(bad['checks']['exact_target_window'])
        self.assertFalse(bad['observation_pass'])

    def test_real_capture_and_conditional_window_both_roles(self):
        for role in (0,1):
            data,wire=task_fixture(role);r=rx_task_window_observation(data,7,2,role,wire)
            self.assertTrue(r['observation_pass'],r['checks'])
            self.assertFalse(r['physical_bound_verified']);self.assertFalse(r['full_acceptance'])
            self.assertEqual(len(r['samples']),4)
            self.assertTrue(all(s['conditional_window_us'][1]-s['conditional_window_us'][0]==132 for s in r['samples']))

    def test_wrong_owner_clock_arithmetic_or_claim_is_rejected(self):
        data,wire=task_fixture()
        for old,new in ((b'owner=7',b'owner=6'),(b'role=0',b'role=1'),
            (b'bound_verified=0',b'bound_verified=1'),(b'model=offset-only',b'model=calibrated'),
            (b'rate_ppm=0',b'rate_ppm=500'),(b'association_us=0',b'association_us=1'),
            (b'read_us=1',b'read_us=0'),(b'margin_us=1',b'margin_us=0'),
            (b'horizon_us=1000000',b'horizon_us=1000001'),
            (b'before_us=10000000',b'before_us=10000001'),(b'host_us=9999999',b'host_us=10000001'),
            (b'observed_us=9999500',b'observed_us=9899999'),(b'sequence=100',b'sequence=0'),
            (b'delta_us=-375',b'delta_us=-374'),(b'result=0 before_us',b'result=-3 before_us')):
            self.assertFalse(rx_task_window_observation(data.replace(old,new,1),7,2,0,wire)['observation_pass'],old)
        line=next(l for l in data.splitlines(keepends=True) if b'RX_TASK_WINDOW ' in l)
        for bad in (data+line,data.replace(line,b'',1)):
            self.assertFalse(rx_task_window_observation(bad,7,2,0,wire)['observation_pass'])

    def test_manifest_requires_explicit_paired_capture_and_identity(self):
        from test_pcm_profile import high_pcm_build
        base=dict(high_pcm_build(),pcm_rx_identity_audit=True,pcm_radio_task_clock_audit=True)
        candidate=dict(base,pcm_rx_task_window_audit=True)
        self.assertEqual(campaign_profile({'a':candidate,'b':candidate}),(10000,1440,False))
        with self.assertRaises(ValueError):campaign_profile({'a':candidate,'b':base})
        for key,value in (('pcm_rx_task_window_audit',1),('pcm_rx_identity_audit',False),('pcm_radio_task_clock_audit',False)):
            bad=dict(candidate,**{key:value})
            with self.assertRaises(ValueError):campaign_profile({'a':bad,'b':bad})
