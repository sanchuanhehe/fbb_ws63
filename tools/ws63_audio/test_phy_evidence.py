import unittest
from phy_evidence import field_observation
from pcm_profile import expected_wire
from syncword_reference import encode
from test_secure_pcm_evidence import child_trace


def fixture(role):
    word=encode(3,1)
    values=dict(result=0,generation=7,profile=1,checks=600,mismatches=0,
                format_tx=2,format_rx=2,bw_tx=4,bw_rx=4,sed92=0x6404,sed126=0x3b,sed154=0x4100,sed168=0x800,
                **{'sync'+str(i):(word>>(16*i))&65535 for i in range(4)},irq=0)
    line=b'[AUDIOPCM] PHY_OBSERVE '+' '.join(f'{k}={v}' for k,v in values.items()).encode()+b'\n'
    wire=expected_wire(10000,psk4m=True,logical_id=3).hex()
    ready=f'[AUDIOCTRL] SERVICE_CHANNEL_READY generation=7 epoch=2 role={role} handle=1 associated=3 tx=1 rx=1 observed_generation=7 status=32768 irq=0 wire={wire} map=ffffffffffffffffff0f\n'.encode()
    coarse=12000 if role else 10000;anchor=coarse-(4 if role else 0)
    guard=f'[AUDIOPCM] PUBLICATION_GUARD generation=7 epoch=2 result=0 checks=2 stage=6 published=1 expected_ref=10 current_ref=11 anchor={anchor} clock=9000 lead={anchor-9000} expected_coarse={coarse} expected_fine=0 projected_coarse={coarse} projected_fine=0 irq=0\n'.encode()
    return child_trace(role)+line+ready+guard,line,ready


class PhyEvidence(unittest.TestCase):
    def test_radio_task_clock_uses_explicit_flag_and_actual_child_owner(self):
        import contextlib,io,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import phy_evidence
        from test_pcm_observation_evidence import Pcm1440Observation,RadioTaskClockObservation
        from test_pcm_profile import high_pcm_build
        for enabled,clock,passed in ((False,'good',True),(True,'good',True),(True,'missing',False),(True,'old-owner',False)):
            base=high_pcm_build()
            if enabled:base['pcm_radio_task_clock_audit']=True
            expected={str(role):dict(base,node=role+1) for role in (0,1)}
            with tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp);(p/'campaign.json').write_text(json.dumps({'expected_boards':expected}))
                for role in (0,1):
                    data,_,ready=fixture(role)
                    data=data.replace(ready,ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),
                        expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3).hex().encode()))
                    rows=RadioTaskClockObservation.trace(role) if clock!='missing' else b''
                    if clock=='old-owner':rows=rows.replace(b'generation=7',b'generation=6')
                    (p/(str(role)+'.uart.bin')).write_bytes(data+Pcm1440Observation.trace(role)+rows)
                def selected(uart,*args):return uart.read_bytes(),{'reset_offset':0}
                output=io.StringIO()
                with patch('sys.argv',['phy_evidence',tmp]),patch.object(phy_evidence,'campaign_boot_epoch',side_effect=selected), \
                     patch.object(phy_evidence,'campaign_child_epoch',side_effect=selected),contextlib.redirect_stdout(output):
                    with self.assertRaises(SystemExit) as e:phy_evidence.main()
                r=json.loads(output.getvalue());self.assertEqual(e.exception.code,0 if passed else 1)
                if enabled:self.assertEqual(r['radio_task_clock_pair_observed'],passed)
                else:self.assertNotIn('radio_task_clock_pair_observed',r)
                self.assertFalse(r['full_acceptance'])

    def test_credit_observation_requires_explicit_manifest_and_owned_stream(self):
        import contextlib,io,json,re,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import phy_evidence
        from test_pcm_observation_evidence import Pcm1440Observation,RetiredCreditGap,SourceCreditObservation
        from test_pcm_profile import high_pcm_build
        base=dict(high_pcm_build(),pcm_tx_origin_audit=True)
        for flag,damage,passed in ((False,b'',True),(True,b'',True),(True,b'missing',False),
                                   (True,b'wrong-generation',False)):
            b=dict(base,pcm_source_credit_audit=True) if flag else base
            expected={str(role):dict(b,node=role+1) for role in (0,1)}
            raw=(RetiredCreditGap.trace()+SourceCreditObservation.records()).replace(b'generation=2 ',b'generation=7 ').replace(b'parent=2 ',b'parent=7 ')
            raw=re.sub(rb'^\[AUDIOPCM\] END [^\n]*\n',b'',raw,flags=re.M) # the PCM fixture owns its END
            if damage==b'missing':raw=raw.replace(b'SOURCE_CREDIT ',b'MISSING ')
            if damage==b'wrong-generation':raw=raw.replace(b'SOURCE_CREDIT generation=9',b'SOURCE_CREDIT generation=8')
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp);(path/'campaign.json').write_text(json.dumps({'expected_boards':expected}))
                for role in (0,1):
                    data,_,ready=fixture(role)
                    data=data.replace(ready,ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),
                        expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3).hex().encode()))
                    (path/(str(role)+'.uart.bin')).write_bytes(data+Pcm1440Observation.trace(role)+raw)
                def selected(uart,*args):return uart.read_bytes(),{'reset_offset':0}
                output=io.StringIO()
                with patch('sys.argv',['phy_evidence',tmp]),patch.object(phy_evidence,'campaign_boot_epoch',side_effect=selected), \
                     patch.object(phy_evidence,'campaign_child_epoch',side_effect=selected),contextlib.redirect_stdout(output):
                    with self.assertRaises(SystemExit) as e:phy_evidence.main()
                r=json.loads(output.getvalue());self.assertEqual(e.exception.code,0 if passed else 1,(flag,damage,r.get('source_credit_pair_integrity')))
                if flag:self.assertEqual(r['source_credit_pair_integrity'],passed)
                else:self.assertNotIn('source_credit_pair_integrity',r)
                self.assertFalse(r['full_acceptance'])

    def test_explicit_origin_audit_requires_exact_observations(self):
        import contextlib,io,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import phy_evidence
        from test_pcm_observation_evidence import Pcm1440Observation,SourceOrigin
        from test_pcm_profile import high_pcm_build
        base=dict(high_pcm_build(),pcm_tx_origin_audit=True)
        expected={str(role):dict(base,node=role+1) for role in (0,1)}
        for origin,passed in ((SourceOrigin.trace().replace(b'generation=2 ',b'generation=7 ').replace(b'parent=2 ',b'parent=7 '),True),(b'',False)):
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp);(path/'campaign.json').write_text(json.dumps({'expected_boards':expected}))
                for role in (0,1):
                    data,_,ready=fixture(role)
                    data=data.replace(ready,ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),
                        expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3).hex().encode()))
                    (path/(str(role)+'.uart.bin')).write_bytes(data+Pcm1440Observation.trace(role)+origin)
                def selected(uart,*args):return uart.read_bytes(),{'reset_offset':0}
                output=io.StringIO()
                with patch('sys.argv',['phy_evidence',tmp]),patch.object(phy_evidence,'campaign_boot_epoch',side_effect=selected), \
                     patch.object(phy_evidence,'campaign_child_epoch',side_effect=selected),contextlib.redirect_stdout(output):
                    with self.assertRaises(SystemExit) as e:phy_evidence.main()
                r=json.loads(output.getvalue());self.assertEqual(e.exception.code,0 if passed else 1)
                self.assertEqual(r['tx_origin_pair_observed'],passed);self.assertFalse(r['full_acceptance'])

    def test_explicit_counter_window_needs_owned_generation_and_real_rows(self):
        import contextlib,io,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import phy_evidence
        from test_pcm_observation_evidence import Pcm1440Observation,NativeTxWindow
        from test_pcm_profile import high_pcm_build
        expected={str(role):dict(high_pcm_build(),node=role+1,pcm_tx_counter_window_audit=True) for role in (0,1)}
        raw={}
        for role in (0,1):
            data,_,ready=fixture(role)
            changed=ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),
                expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3).hex().encode())
            raw[str(role)]=data.replace(ready,changed)+Pcm1440Observation.trace(role)
        for counters,passed in ((NativeTxWindow.trace(1).replace(b'generation=1',b'generation=7'),True),
                                (NativeTxWindow.trace(1),False),(b'',False)):
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp);(path/'campaign.json').write_text(json.dumps({'expected_boards':expected}))
                for sn,data in raw.items():(path/(sn+'.uart.bin')).write_bytes(data+counters)
                def selected(uart,*args):return (uart.read_bytes(),{'reset_offset':0})
                output=io.StringIO()
                with patch('sys.argv',['phy_evidence',tmp]), \
                     patch.object(phy_evidence,'campaign_boot_epoch',side_effect=selected), \
                     patch.object(phy_evidence,'campaign_child_epoch',side_effect=selected),contextlib.redirect_stdout(output):
                    with self.assertRaises(SystemExit) as e:phy_evidence.main()
                r=json.loads(output.getvalue());self.assertEqual(e.exception.code,0 if passed else 1)
                self.assertEqual(r['tx_counter_pair_observed'],passed)
                self.assertTrue(r['register_pair_pass']);self.assertTrue(r['pcm1440_pair_observed'])
                self.assertFalse(r['full_acceptance'])

    def test_raw_timing_readback_is_explicit_and_compared_with_each_margin(self):
        from pcm_profile import EVENT_PROFILES
        from test_pcm_observation_evidence import Pcm1440Observation
        for role in (0,1):
            for mode,(_,first,second) in EVENT_PROFILES.items():
                raw,line,ready=fixture(role)
                raw=raw.replace(line,line.replace(b'profile=1',b'handle=1 profile=1'))
                changed=ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),
                    expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3,wide_event=mode=='both',margin_mode=mode).hex().encode())
                raw=raw.replace(ready,changed)+Pcm1440Observation.trace(role)
                event=first+second;reserve=event+4*role
                values=dict(result=0,generation=7,handle=1,checks=600,role=role,valid=1,
                    env_group=80,env_event=event,env_first=first,env104=reserve,env108=reserve,
                    env_events=1,sed100=event,sed156=first|0x8000,sed98=0x1101,sed62=0x4001,sed91=1,irq=0)
                timing=b'[AUDIOPCM] RADIO_BUDGET '+' '.join(f'{k}={v}' for k,v in values.items()).encode()+b'\n'
                def observe(data,required=True):
                    return field_observation(data,role,True,Pcm1440Observation.fmt,mode=='both',mode,required)
                good=observe(raw+timing)
                self.assertTrue(good['register_observation_pass'],good)
                self.assertEqual(good['timing_observation'],values)
                self.assertFalse(good['full_acceptance'])
                old=observe(raw,False)
                self.assertNotIn('timing_observation',old)
                self.assertNotIn('raw_timing_matches',old['checks'])
                self.assertEqual(old,observe(raw+timing,False))
                for damaged in (raw,raw+timing+timing,raw+timing.replace(b'RADIO_BUDGET result',b'RADIO_BUDGET invalid_result')):
                    self.assertFalse(observe(damaged)['register_observation_pass'])
                for key,value in values.items():
                    if key=='sed91':continue
                    replacement=(value+1 if key!='sed156' else -1)
                    altered=timing.replace(f'{key}={value}'.encode(),f'{key}={replacement}'.encode())
                    self.assertFalse(observe(raw+altered)['register_observation_pass'],(role,mode,key))
                self.assertEqual(good['timing_uninterpreted_fields'],['sed91'])
                for value in (0,255):
                    observed=observe(raw+timing.replace(b'sed91=1',f'sed91={value}'.encode()))
                    self.assertTrue(observed['register_observation_pass'])
                    self.assertEqual(observed['timing_observation']['sed91'],value)
                for value in (-1,256):
                    self.assertFalse(observe(raw+timing.replace(b'sed91=1',f'sed91={value}'.encode()))['register_observation_pass'])
                # A correct raw row cannot make failed normal retirement pass.
                self.assertFalse(observe((raw+timing).replace(b'installed=1',b'installed=0'))['register_observation_pass'])
        raw,_,_=fixture(0)
        for args in ((False,None,False,None,True),(True,Pcm1440Observation.fmt,False,None,1)):
            with self.assertRaises(ValueError):field_observation(raw,0,*args)

    def test_same_total_different_direction_margin_cannot_pass_each_other(self):
        from test_pcm_observation_evidence import Pcm1440Observation
        for role in (0,1):
            raw,_,ready=fixture(role)
            for mode,other in (('first','second'),('second','first'),('first1','first2'),
                               ('first2','first'),('first3','first2')):
                changed=ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),
                    expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3,margin_mode=mode).hex().encode())
                data=raw.replace(ready,changed)+Pcm1440Observation.trace(role)
                result=field_observation(data,role,True,Pcm1440Observation.fmt,False,mode)
                self.assertTrue(result['register_observation_pass']);self.assertFalse(result['full_acceptance'])
                for wrong in (None,other):
                    self.assertFalse(field_observation(data,role,True,Pcm1440Observation.fmt,False,wrong)['register_observation_pass'])

    def test_wide_event_wire_never_inferred_from_ready_payload(self):
        from test_pcm_observation_evidence import Pcm1440Observation
        raw,_,ready=fixture(0)
        wide=ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),
            expected_wire(10000,psk4m=True,pcm1440=True,wide_event=True,logical_id=3).hex().encode())
        data=raw.replace(ready,wide)+Pcm1440Observation.trace(0)
        self.assertFalse(field_observation(data,0,True,Pcm1440Observation.fmt)['register_observation_pass'])
        r=field_observation(data,0,True,Pcm1440Observation.fmt,True)
        self.assertTrue(r['register_observation_pass']);self.assertFalse(r['full_acceptance'])
        for args in ((False,None,True),(True,Pcm1440Observation.fmt,1)):
            with self.assertRaises(ValueError):field_observation(data,0,*args)

    def test_failed_1440_boot_exposes_counts_without_passing_child_selection(self):
        import contextlib,io,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from test_pcm_observation_evidence import Pcm1440Observation
        import phy_evidence
        expected={str(role):dict(node=role+1,pcm_session_audit=True,pcm_psk4m_experiment=True,
            pcm_1440_session_experiment=True,pcm_native_rx_flow_observation=True,pcm_native_rx_event_observation=True,pcm_period_us=10000,pcm_sdu_bytes=1440,
            pcm_20ms_experiment=False,pcm_format=Pcm1440Observation.fmt) for role in (0,1)}
        from test_rx_event_evidence import trace
        raw=Pcm1440Observation.trace(0).replace(b'fault=0',b'fault=-8')+trace()
        selection={'has_failure_or_exception':True,'reset_offset':0}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);(path/'campaign.json').write_text(json.dumps({'expected_boards':expected}))
            for serial in expected:(path/(serial+'.uart.bin')).write_bytes(raw)
            output=io.StringIO()
            with patch('sys.argv',['phy_evidence',tmp]),patch.object(phy_evidence,'campaign_profile'), \
                 patch.object(phy_evidence,'campaign_boot_epoch',return_value=(raw,selection)), \
                 patch.object(phy_evidence,'campaign_child_epoch',side_effect=ValueError('failure/exception in reset window')), \
                 contextlib.redirect_stdout(output):
                with self.assertRaises(SystemExit) as e:phy_evidence.main()
            self.assertEqual(e.exception.code,1);r=json.loads(output.getvalue())
            self.assertFalse(r['register_pair_pass']);self.assertFalse(r['pcm1440_pair_observed'])
            self.assertFalse(r['full_acceptance'])
            self.assertFalse(r['boards']['0']['native_rx_flow']['observation_consistent'])
            self.assertTrue(r['boards']['0']['native_rx_flow']['selection']['has_failure_or_exception'])
            self.assertTrue(r['boards']['0']['native_rx_events']['observation_consistent'])
            self.assertFalse(r['boards']['1']['native_rx_events']['observation_consistent'])
            f=r['boards']['0']['failed_capture'];self.assertFalse(f['full_acceptance'])
            self.assertEqual(f['pcm1440']['records']['END']['fault'],-8)
            self.assertEqual(f['pcm1440']['records']['END']['received'],300)
            self.assertTrue(f['pcm1440']['checks']['four_callback_crc_witnesses'])
            self.assertFalse(f['pcm1440']['observation_pass'])

    def test_1440_wire_requires_explicit_selection_and_formal_format_witness(self):
        from test_pcm_observation_evidence import Pcm1440Observation
        raw,_,ready=fixture(0)
        large=ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),
                            expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3).hex().encode())
        data=raw.replace(ready,large)+Pcm1440Observation.trace(0)
        r=field_observation(data,0,True,Pcm1440Observation.fmt)
        self.assertTrue(r['register_observation_pass']);self.assertTrue(r['pcm1440']['observation_pass'])
        self.assertFalse(field_observation(data,0)['register_observation_pass'])
        r=field_observation(data.replace(b'bits=24',b'bits=16'),0,True,Pcm1440Observation.fmt)
        self.assertTrue(r['register_observation_pass']);self.assertFalse(r['pcm1440']['observation_pass'])

    def test_preflight_observation_stays_separate_from_legacy_register_verdict(self):
        raw,_,_=fixture(0);r=field_observation(raw,0)
        self.assertTrue(r['register_observation_pass']);self.assertFalse(r['open_preflight']['record_available'])
        row=b'[AUDIOPCM] OPEN_PREFLIGHT generation=7 epoch=2 checks=1 reference=10 entered_us=100 observed_us=105 sampled_us=110 result=0 irq=0\n'
        r=field_observation(raw+row,0)
        self.assertTrue(r['register_observation_pass']);self.assertTrue(r['open_preflight']['observation_pass'])
        r=field_observation(raw+row.replace(b'result=0',b'result=-7'),0)
        self.assertTrue(r['register_observation_pass']);self.assertFalse(r['open_preflight']['observation_pass'])
        self.assertFalse(r['full_acceptance'])
        r=field_observation((raw+row).replace(b'generation=7',b'generation=0'),0)
        self.assertFalse(r['register_observation_pass']);self.assertIsNone(r['open_preflight'])

    def test_exact_requested_installed_and_retired_both_roles(self):
        for role in (0,1):
            raw,_,_=fixture(role);r=field_observation(raw,role)
            self.assertTrue(r['register_observation_pass'],r)
            self.assertTrue(r['reference_advance_exercised'])
            self.assertFalse(r['full_acceptance'])
            self.assertFalse(field_observation(raw,1-role)['register_observation_pass'])

    def test_rejects_corrupt_fields_epochs_context_missing_and_duplicates(self):
        raw,line,ready=fixture(0)
        for a,b in ((b'profile=1',b'profile=0'),(b'checks=600',b'checks=2'),
                    (b'mismatches=0',b'mismatches=1'),(b'sed92=25604',b'sed92=1028'),
                    (b'sed126=59',b'sed126=55'),(b'sed154=16640',b'sed154=256'),
                    (b'sed168=2048',b'sed168=0'),(b'format_tx=2',b'format_tx=0'),
                    (b'bw_tx=4',b'bw_tx=2'),(b'irq=0',b'irq=1'),
                    (b'epoch=2',b'epoch=3'),(b'generation=7',b'generation=8')):
            damaged=raw.replace(line,line.replace(a,b)) if a in line else raw.replace(ready,ready.replace(a,b))
            self.assertNotEqual(damaged,raw,(a,b))
            self.assertFalse(field_observation(damaged,0)['register_observation_pass'],(a,b))
        for damaged in (raw+line,raw+ready,raw.replace(line,b''),raw.replace(ready,b''),
                        raw.replace(b'id=3',b'id=0')):
            self.assertFalse(field_observation(damaged,0)['register_observation_pass'])

    def test_legacy_wire_cannot_pass_the_explicit_candidate(self):
        raw,_,ready=fixture(0)
        old=ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),expected_wire(10000,logical_id=3).hex().encode())
        self.assertFalse(field_observation(raw.replace(ready,old),0)['register_observation_pass'])
        with self.assertRaises(ValueError):expected_wire(1,20000,psk4m=True)
        with self.assertRaises(ValueError):expected_wire(1,psk4m=1)

    def test_publication_success_requires_exact_projection_and_real_lead(self):
        raw,_,_=fixture(0)
        for a,b in ((b'lead=1000',b'lead=999'),(b'clock=9000',b'clock=9001'),
                    (b'projected_coarse=10000',b'projected_coarse=10001'),
                    (b'projected_fine=0',b'projected_fine=1'),(b'current_ref=11',b'current_ref=9'),
                    (b'stage=6',b'stage=2'),(b'published=1',b'published=0')):
            self.assertFalse(field_observation(raw.replace(a,b),0)['register_observation_pass'],(a,b))
        guard=next(line for line in raw.splitlines(keepends=True) if b'PUBLICATION_GUARD' in line)
        self.assertFalse(field_observation(raw+guard,0)['register_observation_pass'])
        self.assertFalse(field_observation(raw.replace(guard,b''),0)['register_observation_pass'])

if __name__=='__main__':unittest.main()
