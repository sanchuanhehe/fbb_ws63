import unittest
from build_audio import audit_stop_probe_link,audit_acquisition_probe_link,media_loss_link_audit

START='00000100 <audio_task>:\n'
REQUEST='  100:\t12345678\tjal\tra,200 <ws63_audio_control_request_stop>\n'
INIT='  104:\t87654321\tjal16\t300 <ws63_audio_control_init>\n'
END='\n00000200 <other>:\n'


class StopProbeLink(unittest.TestCase):
    def test_selected_and_unselected_entry(self):
        self.assertTrue(all(audit_stop_probe_link(START+REQUEST+INIT+END,True)['checks'].values()))
        self.assertTrue(all(audit_stop_probe_link(START+INIT+END,False)['checks'].values()))

    def test_missing_late_other_function_or_data_reference_is_not_probe(self):
        variants=[START+INIT+END,START+INIT+REQUEST+END,START+REQUEST+END,
                  START+INIT+END+REQUEST,
                  START+'  100:\t12345678\t.word 0x200 <ws63_audio_control_request_stop>\n'+INIT+END]
        for assembly in variants:
            with self.assertRaises(RuntimeError):audit_stop_probe_link(assembly,True)
        with self.assertRaises(RuntimeError):audit_stop_probe_link(START+REQUEST+INIT+END,False)


class AcquisitionProbeLink(unittest.TestCase):
    def test_selected_and_absent_fixture(self):
        head='00000100 <ws63_audio_control_poll>:\n'
        call='  100: 12345678 jal ra,200 <fail_acquired>\n'
        probe='\n00000200 <fail_acquired>:\n  200: 12345678 ret\n'
        self.assertTrue(all(audit_acquisition_probe_link(head+call+probe,True)['checks'].values()))
        self.assertTrue(all(audit_acquisition_probe_link(head,False)['checks'].values()))
        for body,selected in ((head,True),(head+probe,True),(head+call,True),(head+call+probe,False),
                              (head+call.replace('jal',' .word')+probe,True),
                              (head+'\n00000120 <other>:\n'+call+probe,True)):
            with self.assertRaises(RuntimeError):audit_acquisition_probe_link(body,selected)

class MediaLossLink(unittest.TestCase):
    ASM='''00000100 <received>:
  100: 1234 beqi a0,4,120 <received+0x20>
  104: 1234 lw a0,0(s0)
  108: 1234 jal ra,400 <audio_backend_receive>
  10c: 1234 j 500 <audio_media_loss_probe_accepted>
  110: 1234 popret {ra,s0},16
  120: 1234 jal16 800 <uapi_tcxo_get_us>
  124: 1234 jal ra,600 <audio_media_loss_probe_drop>
  128: 1234 beqz a0,104 <received+0x4>
  12c: 1234 j 110 <received+0x10>

00000200 <fault>:
  200: 1234 jal ra,700 <audio_media_loss_probe_report>

00000300 <received>:
  300: 1234 ret
'''
    def test_backward_allow_branch_and_duplicate_static_names(self):
        self.assertTrue(all(media_loss_link_audit(self.ASM)['checks'].values()))

    def test_reversed_or_bypassed_guard_and_data_reference_rejected(self):
        for a,b in (('beqz a0,104','bnez a0,104'),('j 110','j 104'),
                    ('beqi a0,4,120','beqi a0,4,104'),('jal ra,600',' .word 600'),
                    ('beqz a0,104','beqz a0,10c')):
            with self.assertRaises(RuntimeError):media_loss_link_audit(self.ASM.replace(a,b))


if __name__=='__main__':unittest.main()
