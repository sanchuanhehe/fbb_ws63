import unittest

from compare_native_parent import inspect_auth, inspect_parent


class TestNativeParent(unittest.TestCase):
    def setUp(self):
        self.link = dict(local_conn=0, generation=1)
        self.sample = (b'[AUDIOCTRL] QUERY_NATIVE_PARENT version=1 generation=1 conn=0 acb=3 role=1 interval=100 '
                       b'sequence=86 duration88=8 duration92=8 timeout=508 protection=3840 map_pending=0 '
                       b'pcm_us=10000 pcm_bytes=320 irq=0\n')
        self.opened = (b'[AUDIOCTRL] CONNECTION id=0 state=1\n'
                       b'[AUDIOCTRL] LLCP_BOUND generation=1 acb=3 role=1\n'
                       b'[AUDIOCTRL] PCM_CONFIG_SERVE ap=1\n[AUDIOCTRL] PCM_CONFIG_SERVE ap=2\n')
        self.closed = b'[AUDIOCTRL] CONNECTION id=0 state=2\n'

    def test_actual_parent_can_differ_from_pcm_period(self):
        result = inspect_parent(self.opened+self.sample+self.closed,self.link)
        self.assertTrue(result['confirmed'])
        self.assertTrue(result['protected'])
        self.assertFalse(result['ten_ms_parent_match'])

    def test_native_provenance_is_required(self):
        self.assertEqual(inspect_parent(self.opened+self.closed,self.link)['outcome'],'native_snapshot_unobserved')
        old = self.sample.replace(b'generation=1', b'generation=2')
        self.assertFalse(inspect_parent(self.opened+old+self.closed,self.link)['confirmed'])
        self.assertFalse(inspect_parent(self.opened+self.sample+self.sample+self.closed,self.link)['confirmed'])

    def test_sealed_material_requires_real_pair_and_retirement_receipt(self):
        rows = (b'[AUDIOCTRL] QUERY_NATIVE_AUTH_ARMED generation=1 conn=0 acb=3 auth=0 enc=0 protection=0 irq=0\n'
                b'[AUDIOCTRL] QUERY_NATIVE_AUTH_READY generation=1 conn=0 acb=3 auth_seen=1 pair_seen=1 protection=3840 sealed=1 irq=0\n') + self.sample + (
                b'[AUDIOCTRL] PARENT_MATERIAL_RETIRED generation=1 fault=0 cleared=1 irq=0\n'
                b'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=1 fault=0 notification_error=0 irq=0\n')
        parent = dict(generation=1, conn=0, acb=3)
        self.assertTrue(inspect_auth(rows,parent)['confirmed'])
        for good,bad in ((b'cleared=1',b'cleared=0'),(b'pair_seen=1',b'pair_seen=0'),(b'auth_seen=1',b'auth_seen=0')):
            self.assertFalse(inspect_auth(rows.replace(good,bad),parent)['confirmed'])
