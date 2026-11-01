import unittest
from build_audio import audit_stop_probe_link,audit_acquisition_probe_link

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

if __name__=='__main__':unittest.main()
