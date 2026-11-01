"""Trigger-only models; no reset/UART access. Uses the hardware tool's venv."""
import unittest
from control_campaign import both_streaming


class FaultTriggerTest(unittest.TestCase):
    def test_requires_two_actual_public_start_completions(self):
        row=b'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0'
        self.assertTrue(both_streaming({'301':row,'305':row}))
        for data in ({'301':row}, {'301':row,'305':b'SERVICE_CHANNEL_READY'},
                     {'301':row,'305':row.replace(b'result=0',b'result=-8')},
                     {'301':row,'305':row.replace(b'op=3',b'op=2')},
                     {'301':row,'305':row.replace(b'state=4',b'state=3')}):
            self.assertFalse(both_streaming(data))


if __name__=='__main__':unittest.main()
