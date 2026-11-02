"""Protocol-only commissioning evidence counterexamples; no hardware I/O."""
import json
from pathlib import Path
import tempfile
import unittest
from commissioning import paired_policy,linked_policy,protocol_checks,paired_open_lead,linked_open_lead,open_timing_observation
from analyze_control import analyze

GOOD=(b'[AUDIOCTRL] BOOT ws63-audio-control-node-1\n'
      b'[AUDIOCTRL] COMMISSION_POLICY pcm_commission=protocol-only irq=0\n'
      b'[AUDIOPCM] ATTACH session=1 parent=1 core_generation=1 irq=0\n'
      b'[AUDIOCTRL] PCM_COMMISSION generation=1 scope=protocol-pending-not-started irq=0\n'
      b'[AUDIOPCM] EVENT type=0 op=0 result=0 state=1 sync=0 generation=1 irq=0\n'
      b'[AUDIOCTRL] END bound=1 native_disconnect=1 detach_failed=0 rx=20 tx=20 scope=pcm-control\n')


class Commissioning(unittest.TestCase):
    def test_profile_and_link_reject_diagnostic_or_unknown_pair(self):
        b={'pcm_session_audit':True,'pcm_commissioning':'protocol-only'}
        self.assertEqual(paired_policy({'a':b,'b':b}),'protocol-only')
        self.assertIsNone(paired_policy({'a':{},'b':{}}))
        for other in ({},dict(b,pcm_session_audit=False),dict(b,pcm_commissioning='unknown')):
            with self.assertRaises(ValueError):paired_policy({'a':b,'b':other})
        asm='00100000 <ws63_audio_control_poll>:\n 100000: call <pcm_commission_begin>\n'
        asm+='00100100 <sample_clock_reference>:\n 100100: call <ws63_native_llcp_parent>\n'
        image=b'pcm_commission=protocol-only\0'
        linked_policy(image,asm,True);linked_policy(b'',asm,False)
        for raw,body,pcm in ((image+image,asm,True),(b'',asm,True),(image,asm,False),
                            (image,'',True),(image,asm.replace('call <pcm_commission_begin>','call <ws63_native_ssap_call>'),True),
                            (image,asm+' call <osal_printk>\n',True)):
            with self.assertRaises(ValueError):linked_policy(raw,body,pcm)

    def test_actual_order_clean_retirement_and_no_diagnostic_fake_success(self):
        self.assertTrue(all(protocol_checks(GOOD).values()))
        for bad in (GOOD+GOOD,GOOD.replace(b'irq=0',b'irq=1'),
                    GOOD.replace(b'bound=1',b'bound=0'),GOOD.replace(b'detach_failed=0',b'detach_failed=1'),
                    GOOD.replace(b'native_disconnect=1',b'native_disconnect=0'),
                    GOOD.replace(b'result=0 state=1',b'result=-3 state=1'),
                    GOOD+ b'METHOD_SUBMIT lcid=0 handle=65535 accepted=1\n',
                    GOOD+ b'METHOD_COMPLETE expected_rejection=1\n',
                    GOOD.replace(b'PCM_COMMISSION generation=1',b'PCM_COMMISSION generation=2'),
                    GOOD.replace(b'[AUDIOPCM] ATTACH',b'[MISSING] ATTACH')):
            self.assertFalse(all(protocol_checks(bad).values()))
        lines=GOOD.splitlines(keepends=True);lines[2],lines[3]=lines[3],lines[2]
        self.assertFalse(protocol_checks(b''.join(lines))['pcm_protocol_commission_order'])

    def test_analyzer_version_scope_does_not_waive_pcm(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);(p/'301.uart.bin').write_bytes(GOOD)
            expected={'node':1,'pcm_session_audit':True,'service_channel_audit':True,'pcm_commissioning':'protocol-only'}
            (p/'campaign.json').write_text(json.dumps({'expected_boards':{'301':expected}}))
            b=analyze(p)['boards']['301'];c=b['checks']
            self.assertTrue(c['pcm_protocol_commission_order']);self.assertTrue(c['native_cleanup'])
            self.assertNotIn('method_submitted',c);self.assertNotIn('method_peer_error',c)
            self.assertFalse(b['pass']);self.assertFalse(c['pcm_callback_counts']);self.assertFalse(c['pcm_method_wire'])
            del expected['pcm_commissioning']
            (p/'campaign.json').write_text(json.dumps({'expected_boards':{'301':expected}}))
            c=analyze(p)['boards']['301']['checks']
            self.assertFalse(c['method_submitted']);self.assertFalse(c['method_peer_error']);self.assertFalse(c['native_cleanup'])


if __name__=='__main__':unittest.main()


class OpenLead(unittest.TestCase):
    def test_profile_pair_and_link_identity(self):
        self.assertIsNone(paired_open_lead({'a':{},'b':{}}))
        for n in (20,40):
            good={'iob_open_lead_events':n}
            self.assertEqual(paired_open_lead({'a':good,'b':good}),n)
            linked_open_lead(f'iob_open_lead_events={n}\0'.encode(),n)
            for other in ({},{'iob_open_lead_events':60-n},{'iob_open_lead_events':True}):
                with self.assertRaises(ValueError):paired_open_lead({'a':good,'b':other})
        for raw,n in [(b'',20),(b'iob_open_lead_events=40\0',20),(b'iob_open_lead_events=20\0'*2,20),(b'',True)]:
            with self.assertRaises(ValueError):linked_open_lead(raw,n)

    def test_first_open_observation_is_not_hardware_guard_proof(self):
        raw=b'[AUDIOPCM] OPEN_TIMING generation=2 epoch=1 role=0 iob_open_lead_events=20 seen=31 queued_us=1 proposed_us=2 accepted_us=3 constructed_us=4 ready_us=5 reference=100 instant=1720 irq=0\n'
        r=open_timing_observation(raw,20);self.assertTrue(r['pass'],r)
        self.assertEqual(r['records'][0]['constructed_to_ready_us'],1)
        self.assertFalse(r['full_acceptance'])
        for a,b in [(b'seen=31',b'seen=15'),(b'accepted_us=3',b'accepted_us=6'),
                    (b'proposed_us=2',b'proposed_us=0'),(b'queued_us=1',b'queued_us=7'),
                    (b'irq=0',b'irq=1'),(b'events=20',b'events=40'),(b'instant=1720',b'instant=1073741824')]:
            self.assertFalse(open_timing_observation(raw.replace(a,b),20)['pass'],(a,b))
        t=raw.replace(b'role=0',b'role=1').replace(b'seen=31',b'seen=29').replace(b'proposed_us=2',b'proposed_us=0').replace(b'reference=100',b'reference=0')
        self.assertTrue(open_timing_observation(t,20)['pass'])
        self.assertFalse(open_timing_observation(b'',20)['pass'])
        self.assertFalse(open_timing_observation(raw+raw,20)['pass'])
        self.assertFalse(open_timing_observation(raw.replace(b'events=20',b'events=99'),99)['pass'])
        self.assertTrue(open_timing_observation(raw+b'[AUDIOCTRL] BOOT reset\n'+raw,20)['pass'])

    def test_versioned_radio_profile_marker_preserves_timing_guards(self):
        raw=b'[AUDIOPCM] OPEN_TIMING generation=1 epoch=1 role=0 radio_profile=ws63-pcm-gfsk1m-v1 iob_open_lead_events=20 seen=31 queued_us=1 proposed_us=2 accepted_us=3 constructed_us=4 ready_us=5 reference=100 instant=1720 irq=0\n'
        result=open_timing_observation(raw,20)
        self.assertTrue(result['pass'],result)
        self.assertEqual(result['records'][0]['radio_profile'],'ws63-pcm-gfsk1m-v1')
        for before,after in [(b'gfsk1m-v1',b'gfsk1m-v2'),
                             (b'radio_profile=',b'extra=1 radio_profile='),
                             (b'seen=31',b'seen=15'),(b'accepted_us=3',b'accepted_us=6'),
                             (b'irq=0',b'irq=1'),(b'events=20',b'events=40')]:
            self.assertFalse(open_timing_observation(raw.replace(before,after),20)['pass'])
        self.assertFalse(open_timing_observation(raw+raw,20)['pass'])
        self.assertFalse(result['full_acceptance'])
