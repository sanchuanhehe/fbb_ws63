import unittest

from trace_stock_acb_offset import summarize


COMPLETE = '''OFFSET_TRACE pmu_reset_elapsed_ms=154
OFFSET_TRACE armed
OFFSET_TRACE decoded_input payload=050128000000 destination=0x00019dc4
OFFSET_TRACE store_input address=0x100b0 value=0x00000028
OFFSET_TRACE reply request=0x00019dac buffer=0x0001a000 kind=0x30002 value_bytes=28000000 body=00000bfc000100
OFFSET_TRACE cleanup=running
OFFSET_TRACE mcpu_after=DMSTATUS 0x000c0c82 authenticated 1 allrunning 1 allhalted 0
PEER_STAGE_OK=offset-boot-trace
'''


class TraceStockOffsetTest(unittest.TestCase):
    def test_same_object_and_value_written_in_controller(self):
        result = summarize(COMPLETE, 0, identity=True)
        self.assertTrue(result['verified'])
        self.assertEqual(result['offset_value_readback'], 40)
        self.assertEqual(result['reply_context']['body'], '00000bfc000100')

    def test_reset_and_cleanup_can_be_evidenced_without_a_store(self):
        text = '\n'.join(COMPLETE.splitlines()[:2] + COMPLETE.splitlines()[5:7])
        result = summarize(text, 1, identity=True)
        self.assertEqual(result['reset_receipts'], 1)
        self.assertTrue(result['bcpu_running_restored'])
        self.assertFalse(result['verified'])

    def test_reject_wrong_object_wrong_value_or_duplicate_reset(self):
        for changed in (COMPLETE.replace('request=0x00019dac', 'request=0x00019da0'),
                        COMPLETE.replace('value_bytes=28000000', 'value_bytes=29000000'),
                        COMPLETE + 'OFFSET_TRACE pmu_reset_elapsed_ms=154\n',
                        COMPLETE.replace('PEER_STAGE_OK=offset-boot-trace', '')):
            with self.subTest(changed=changed):
                self.assertFalse(summarize(changed, 0, identity=True)['verified'])
        self.assertFalse(summarize(COMPLETE, 0, identity=False)['verified'])
