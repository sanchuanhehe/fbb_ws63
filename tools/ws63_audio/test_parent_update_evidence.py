import unittest
import json
from pathlib import Path
import tempfile
from parent_update_evidence import linked_initial_interval, paired_initial_interval, update_observation


def capture(initial=20000, role=0):
    raw = f'[AUDIOCTRL] BOOT candidate\n[AUDIOCTRL] PARENT_INTERVAL initial_parent_interval_us={initial} native={initial//125} target_us=10000 scope=requested-not-active irq=0\n'
    request = int(initial == 20000 and role == 0)
    if request:
        raw += '[AUDIOCTRL] PARENT_UPDATE_REQUEST generation=1 conn=7 acb=0 from_interval=160 interval=80 timeout=200 irq=0\n'
        raw += '[AUDIOCTRL] PARENT_UPDATE_APPLIED generation=1 conn=7 notified=1 api=0 status=0 interval=80 latency=0 timeout=200 before_seq=3 after_seq=8 requested_us=100 poll_us=190 observed_us=200 confirmed_us=210 irq=0\n'
    raw += f'[AUDIOCTRL] PARENT_PREPARED generation=1 conn=7 acb=0 role={role} interval=80 sequence=8 requested={request} irq=0\n'
    raw += '[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0\n'
    raw += f'[AUDIOCTRL] PARENT_UPDATE_RETIRED generation=1 requested={request} ready=1 fault=0 irq=0\n'
    return raw.encode()


class ParentUpdateEvidence(unittest.TestCase):
    def test_full_analyzer_attaches_observation_after_role_and_board(self):
        from analyze_control import analyze
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            expected = {}
            for node, role in ((1, 0), (2, 1)):
                sn = str(node)
                expected[sn] = {'node': node, 'pcm_session_audit': True,
                    'service_channel_audit': True, 'llcp_binding_audit': True,
                    'initial_parent_interval_us': 20000}
                raw = capture(role=role).replace(b'BOOT candidate',
                    f'BOOT ws63-audio-control-node-{node}'.encode())
                raw += f'[AUDIOCTRL] LLCP_BOUND acb=0 role={role} generation=1 host_tid=15\n'.encode()
                (p / f'{sn}.uart.bin').write_bytes(raw)
            (p / 'campaign.json').write_text(json.dumps({'expected_boards': expected}))
            r = analyze(p)
            self.assertFalse(r['pass'])  # Parent evidence cannot waive PCM.
            for sn, board in r['boards'].items():
                self.assertTrue(board['parent_update_observation']['pass'])
                self.assertEqual(board['native_role'], int(sn)-1)
                self.assertFalse(board['checks']['pcm_callback_counts'])
            for value in expected.values():
                del value['initial_parent_interval_us']
            (p / 'campaign.json').write_text(json.dumps({'expected_boards': expected}))
            legacy = analyze(p)
            for sn, board in legacy['boards'].items():
                self.assertNotIn('parent_update_observation', board)
                self.assertEqual(board['checks'], r['boards'][sn]['checks'])

    def test_configuration_identity(self):
        self.assertIsNone(paired_initial_interval({'a': {}, 'b': {}}))
        for n in (10000, 20000):
            p = {'initial_parent_interval_us': n}
            self.assertEqual(paired_initial_interval({'a': p, 'b': p}), n)
            linked_initial_interval(f'initial_parent_interval_us={n}\0'.encode(), n)
            with self.assertRaises(ValueError):
                linked_initial_interval(f'initial_parent_interval_us={30000-n}\0'.encode(), n)
            with self.assertRaises(ValueError):
                paired_initial_interval({'a': p, 'b': {}})
        for n in (True, 5000, None, '10000'):
            with self.assertRaises(ValueError):
                linked_initial_interval(b'', n)

    def test_update_and_baseline_are_separate(self):
        for n in (10000, 20000):
            for role in (0, 1):
                r = update_observation(capture(n, role), n, role)
                self.assertTrue(r['pass'], r)
                self.assertFalse(r['full_acceptance'])
        self.assertFalse(update_observation(capture(10000), 20000, 0)['pass'])
        self.assertFalse(update_observation(capture(), 20000, 1)['pass'])

    def test_reject_false_activation_and_missing_retirement(self):
        raw = capture()
        for before, after in ((b'from_interval=160', b'from_interval=80'),
                              (b'notified=1', b'notified=0'), (b'api=0', b'api=1'),
                              (b'status=0', b'status=1'), (b'after_seq=8', b'after_seq=3'),
                              (b'observed_us=200', b'observed_us=99'),
                              (b'confirmed_us=210', b'confirmed_us=2000100'),
                              (b'observed_us=200', b'observed_us=211'),
                              (b'poll_us=190', b'poll_us=99'),
                              (b'poll_us=190', b'poll_us=211'),
                              (b'conn=7 notified', b'conn=8 notified'),
                              (b'fault=0', b'fault=-6'), (b'irq=0', b'irq=1'),
                              (b'PARENT_UPDATE_RETIRED', b'NO_RETIREMENT')):
            self.assertFalse(update_observation(raw.replace(before, after), 20000, 0)['pass'], before)
        for bad in (b'', raw+raw, raw+b'[AUDIOCTRL] PARENT_PREPARED invalid\n', raw+b'[AUDIOCTRL] FAIL x\n'):
            self.assertFalse(update_observation(bad, 20000, 0)['pass'])

    def test_native_sample_can_precede_host_poll(self):
        raw = capture()
        for observed in (100, 180, 190, 200, 210):
            self.assertTrue(update_observation(raw.replace(b'observed_us=200',
                f'observed_us={observed}'.encode()), 20000, 0)['pass'])
        # The native reference age bound is 100ms, independently of the 2s
        # operation deadline. Preserve both bounds rather than dropping age.
        for confirmed, expected in ((100200, True), (100201, False)):
            self.assertEqual(update_observation(raw.replace(b'confirmed_us=210',
                f'confirmed_us={confirmed}'.encode()), 20000, 0)['pass'], expected)



def switch_capture(role):
    lines=['[AUDIOCTRL] BOOT candidate',
        f'[AUDIOCTRL] PARENT_PREPARED generation=1 conn=7 acb=0 role={role} interval=80 sequence=8 requested=0 irq=0',
        '[AUDIOPCM] EVENT type=0 op=1 result=0 state=2 sync=0 generation=1 irq=0',
        '[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0']
    for i,target in enumerate((160,80)):
        t=1000000+i*4000000;epoch=6+4*i;seq=10+2*i;g=3+2*i
        lines.append(f'[AUDIOCTRL] PARENT_RECONFIGURE generation=1 epoch={epoch} conn=7 from_interval={240-target} interval={target} requested_us={t} deadline_us={t+2000000} irq=0')
        if role==0:
            lines.extend([f'[AUDIOCTRL] PARENT_UPDATE_REQUEST generation=1 conn=7 acb=0 from_interval={240-target} interval={target} timeout=200 irq=0',
                f'[AUDIOCTRL] PARENT_UPDATE_APPLIED generation=1 conn=7 notified=1 api=0 status=0 interval={target} latency=0 timeout=200 before_seq={seq-1} after_seq={seq} requested_us={t+10} poll_us={t+100} observed_us={t+90} confirmed_us={t+110} irq=0'])
        lines.extend([f'[AUDIOCTRL] PARENT_RECONFIGURED generation=1 epoch={epoch} conn=7 interval={target} revision={i+1 if role==0 else 0} poll_us={t+100} observed_us={t+90} irq=0',
            f'[AUDIOCTRL] PARENT_PREPARED generation=1 conn=7 acb=0 role={role} interval={target} sequence={seq} requested={1-role} irq=0',
            f'[AUDIOPCM] EVENT type=0 op=1 result=0 state=2 sync=0 generation={g} irq=0',
            f'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation={g} irq=0'])
    lines.append(f'[AUDIOCTRL] PARENT_UPDATE_RETIRED generation=1 requested={1-role} ready=1 fault=0 irq=0')
    return ('\n'.join(lines)+'\n').encode()


class PeriodSwitchParentEvidence(unittest.TestCase):
    def test_full_analyzer_uses_scoped_parent_observer_without_waiving_pcm(self):
        from analyze_control import analyze
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);expected={}
            for role in (0,1):
                sn=str(role+1);expected[sn]={'node':role+1,'pcm_session_audit':True,'service_channel_audit':True,
                    'llcp_binding_audit':True,'initial_parent_interval_us':10000,
                    'pcm_reconfigure_experiment':True,'pcm_period_switch_experiment':True,
                    'pcm_duration_ms':3000}
                raw=switch_capture(role).replace(b'BOOT candidate',f'BOOT ws63-audio-control-node-{role+1}'.encode())
                raw+=f'[AUDIOCTRL] LLCP_BOUND acb=0 role={role} generation=1 host_tid=15\n'.encode()
                (p/(sn+'.uart.bin')).write_bytes(raw)
            (p/'campaign.json').write_text(json.dumps({'expected_boards':expected}))
            r=analyze(p);self.assertFalse(r['pass'])
            for b in r['boards'].values():
                self.assertTrue(b['period_switch_parent_observation']['pass'])
                self.assertNotIn('parent_update_observation',b)
                self.assertFalse(b['checks']['pcm_period_switch_acceptance_supported'])
                self.assertFalse(b['checks']['pcm_callback_counts'])

    def test_actual_targets_precede_public_configuration(self):
        from parent_update_evidence import period_switch_observation as observe
        for role in (0,1):
            r=observe(switch_capture(role),role)
            self.assertTrue(r['pass'],r['checks']);self.assertFalse(r['full_acceptance'])
            self.assertFalse(observe(switch_capture(role),1-role)['pass'])
            raw=switch_capture(role)
            for line in raw.splitlines(True):
                self.assertFalse(observe(raw.replace(line,b'',1),role)['pass'])
                self.assertFalse(observe(raw+line,role)['pass'])
            for old,new in [(b'interval=160',b'interval=80'),(b'epoch=10',b'epoch=6'),
                            (b'observed_us=1000090',b'observed_us=999999'),
                            (b'deadline_us=3000000',b'deadline_us=3000001'),
                            (b'poll_us=1000100',b'poll_us=3000000'),
                            (b'conn=7 interval=160',b'conn=8 interval=160'),
                            (b'sequence=12',b'sequence=10'),(b'fault=0',b'fault=-6')]:
                self.assertFalse(observe(raw.replace(old,new),role)['pass'],(role,old,new))
            line=next(l for l in raw.splitlines(True) if b'PARENT_RECONFIGURED ' in l)
            self.assertFalse(observe(line+raw.replace(line,b'',1),role)['pass'])
        raw=switch_capture(0)
        for old,new in [(b'notified=1',b'notified=0'),(b'api=0',b'api=1'),
                        (b'status=0',b'status=1'),(b'after_seq=10',b'after_seq=9'),
                        (b'confirmed_us=1000110',b'confirmed_us=3000000')]:
            self.assertFalse(observe(raw.replace(old,new),0)['pass'])

if __name__ == '__main__':
    unittest.main()
