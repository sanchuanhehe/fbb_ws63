"""Trigger-only models; no reset/UART access. Uses the hardware tool's venv."""
import unittest
from control_campaign import both_streaming,current_boot,fault_reset_request


class FaultTriggerTest(unittest.TestCase):
    def test_exact_physical_fault_target_and_mutual_exclusion(self):
        for client,server in (('23121301','23121305'),('23121305','23121301')):
            self.assertEqual(fault_reset_request(client),(None,None))
            self.assertEqual(fault_reset_request(client,600),(server,600))
            self.assertEqual(fault_reset_request(client,None,600),(client,600))
            for a,b in ((49,None),(None,1001),(600,600)):
                with self.assertRaises(ValueError):fault_reset_request(client,a,b)
        with self.assertRaises(ValueError):fault_reset_request('unapproved',600)

    def test_requires_two_actual_public_start_completions(self):
        row=b'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0\n'
        self.assertTrue(both_streaming({'301':row,'305':row}))
        for data in ({'301':row}, {'301':row,'305':b'SERVICE_CHANNEL_READY'},
                     {'301':row,'305':row.replace(b'result=0',b'result=-8')},
                     {'301':row,'305':row.replace(b'op=3',b'op=2')},
                     {'301':row,'305':row.replace(b'state=4',b'state=3')}):
            self.assertFalse(both_streaming(data))

    def test_post_reset_boot_epoch_excludes_warm_uart_start(self):
        pcm=b'[AUDIOPCM] BOOT test\n';control=b'[AUDIOCTRL] BOOT test\n'
        start=b'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0\n'
        old=pcm+control+start
        for raw,offset in ((old,len(old)),(old+pcm,len(old)),(old+start,len(old)),
                           (old+pcm,0),(old+pcm+control,len(old))):
            self.assertFalse(both_streaming({s:current_boot(raw,offset,True) for s in ('301','305')}))
        raw=old+pcm+control+start
        epoch=current_boot(raw,len(old),True)
        self.assertEqual(epoch,control+start)
        self.assertTrue(both_streaming({'301':epoch,'305':epoch}))
        self.assertEqual(current_boot(raw+pcm,len(old),True),b'') # reboot before CTRL
        self.assertEqual(current_boot(old+control+start,len(old),True),b'') # missing PCM boot
        self.assertEqual(current_boot(old+control,len(old),False),control) # non-PCM tools

    def test_stop_fault_disconnect_or_partial_start_cannot_trigger(self):
        start=b'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0\n'
        for raw in (start.rstrip(),start.replace(b'irq=0',b'irq=1'),
                    start+b'[AUDIOPCM] EVENT type=0 op=4 result=0 state=3 sync=0 generation=2 irq=0\n',
                    start+b'[AUDIOPCM] EVENT type=3 op=4 result=-3 state=7 sync=3 generation=1 irq=0\n',
                    start+b'[AUDIOCTRL] FAIL where=x\n',
                    start+b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=13 irq=0\n'):
            self.assertFalse(both_streaming({'301':start,'305':raw}))
        sync=start+b'[AUDIOPCM] EVENT type=2 op=3 result=0 state=4 sync=1 generation=1 irq=0\n'
        self.assertTrue(both_streaming({'301':start,'305':sync}))


if __name__=='__main__':unittest.main()
