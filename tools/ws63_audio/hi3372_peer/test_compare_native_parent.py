import unittest

from compare_native_parent import inspect_auth, inspect_controller, inspect_group, inspect_parent, native_command_result
from service_config_evidence import codec, metadata, qos


class TestNativeParent(unittest.TestCase):
    def test_controller_retirement_distinguishes_raw_status_paths(self):
        completion = dict(events=1, reason=0, length=6, prefix='0128010f0800')
        self.assertEqual(native_command_result(completion, 0x2801),
                         dict(outcome='command_complete', status=15, controller_credit=1,
                              returned_set=8, returned_member_count=0))
        self.assertEqual(native_command_result(completion, 0x2804)['outcome'], 'unclassified_retirement')
        early = dict(events=1, reason=15, length=6, prefix='0f00ee000000')
        self.assertEqual(native_command_result(early, 0x2801), dict(outcome='command_status_error', status=15))
        timeout = dict(events=1, reason=0x102, length=6, prefix='0d0001280000')
        self.assertEqual(native_command_result(timeout, 0x2801),
                         dict(outcome='host_command_timeout', reason=258, local_error=13))
        self.assertEqual(native_command_result(timeout, 0x2804)['outcome'], 'unclassified_retirement')
        for altered, outcome in ((dict(completion, events=2), 'ambiguous'),
                                 (dict(completion, events=0), 'unobserved'),
                                 (dict(completion, prefix=None), 'unclassified_retirement'),
                                 (dict(early, reason=6), 'unclassified_retirement')):
            self.assertEqual(native_command_result(altered, 0x2801)['outcome'], outcome)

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

    def test_group_configuration_requires_both_ids_and_real_retirement(self):
        link = dict(generation=1, local_conn=7)
        host = dict(initialized=True, generation=1, connection=7, phase=4, init_rc=0, deinit_rc=0,
                    creates=1, removes=1, wrong=0, host_new=1, host_gone=1, set=8, group=0,
                    host_set=8, host_member=0)

        def served(ap, set_id=8, group=0):
            fields = b'\x01' + codec() + b'\x02' + qos()[:2] + bytes((set_id, group)) + qos()[4:]
            fields += b'\x03' + metadata(29)
            wire = bytes((1, 1, ap)) + len(fields).to_bytes(2, 'little') + fields
            return f'[AUDIOCTRL] PCM_CONFIG_SERVE request={wire.hex()} response=0101{ap:02x}00 irq=0\n'.encode()

        uart = served(1) + served(2)
        self.assertTrue(inspect_group(uart, link, host)['confirmed'])
        verdict = inspect_group(served(1) + served(2, 8, 1), link, host)
        self.assertEqual(verdict['outcome'], 'configured_group_does_not_match_native_allocation')
        verdict = inspect_group(uart, link, dict(host, host_gone=0))
        self.assertEqual(verdict['outcome'], 'native_host_group_retirement_unverified')
        self.assertFalse(inspect_group(uart, link, dict(host, host_set=9))['confirmed'])
        self.assertFalse(inspect_group(uart, link, dict(host, generation=2))['confirmed'])
        self.assertTrue(inspect_group(uart, link, dict(host, deinit_rc=0xffffffff), controller=True)['confirmed'])
        self.assertFalse(inspect_group(uart, link, host, controller=True)['confirmed'])

    def test_controller_requires_native_body_completion_and_retirement(self):
        link = dict(generation=1, local_conn=7)
        group = dict(set=8, group=0, phase=4, deinit_rc=0xffffffff, removes=1, host_gone=1)
        record = dict(initialized=True, generation=1, connection=7, role_rc=0, role=0, register_rc=0,
                      set_rc=0, set_done=1, set_status=0, count=1, member=0, group_handle=0x50, member_handle=0x101,
                      remove_rc=0, remove_done=1, remove_status=0, remove_len=1, remove_set=8, conflict=0, set_len=23,
                      set_wire='0810270010270000000014001400010100400140010000')
        self.assertTrue(inspect_controller(link, group, record)['confirmed'])
        for change in (dict(generation=2), dict(set_wire='00'*23), dict(set_done=0), dict(set_status=1),
                       dict(member_handle=0xffff), dict(conflict=1)):
            self.assertFalse(inspect_controller(link, group, dict(record, **change))['configured'])
        for change in (dict(remove_done=0), dict(remove_status=1), dict(remove_set=9)):
            verdict = inspect_controller(link, group, dict(record, **change))
            self.assertTrue(verdict['configured'])
            self.assertFalse(verdict['retired'])
        self.assertFalse(inspect_controller(link, dict(group, host_gone=0), record)['retired'])
        fixed = dict(record, version=2, sent_len=22, sent_wire=record['set_wire'][:28]+record['set_wire'][30:])
        self.assertTrue(inspect_controller(link, group, fixed)['confirmed'])
        self.assertFalse(inspect_controller(link, group, dict(fixed, sent_len=23))['configured'])
        cross = {key: fixed[key][:16] + '01' + fixed[key][18:] for key in ('set_wire', 'sent_wire')}
        self.assertTrue(inspect_controller(link, group, dict(fixed, **cross), allocation=1)['confirmed'])
        self.assertFalse(inspect_controller(link, group, fixed, allocation=1)['configured'])
        cross = dict(fixed, **cross, version=3)
        set_result = dict(events=1, reason=0, length=8, prefix='0128010008010101')
        remove_result = dict(events=1, reason=0, length=5, prefix='0428010008')
        cross.update(set_result=set_result, remove_result=remove_result)
        self.assertTrue(inspect_controller(link, group, cross, allocation=1)['confirmed'])
        invalid_handle = dict(cross, set_result=dict(set_result, prefix='0128010008010001'))
        self.assertEqual(inspect_controller(link, group, invalid_handle, allocation=1)['outcome'],
                         'controller_group_raw_completion_unverified')
        invalid_remove = dict(cross, remove_result=dict(remove_result, prefix='042801000a'))
        self.assertEqual(inspect_controller(link, group, invalid_remove, allocation=1)['outcome'],
                         'controller_group_raw_removal_unverified')
        tx = dict(calls=1, length=27, returns=1, status=0, wire='a101281600'+cross['sent_wire'])
        cross.update(version=4, set_transport=tx,
                     remove_transport=dict(calls=1, length=6, returns=1, status=0, wire='a10428010008'))
        self.assertTrue(inspect_controller(link, group, cross, allocation=1)['confirmed'])
        self.assertFalse(inspect_controller(link, group, dict(cross, set_transport=dict(tx, returns=0)),
                                            allocation=1)['confirmed'])

    def test_fixed_controller_requires_stock_wire_and_native_member(self):
        link = dict(local_conn=7, generation=1)
        group = dict(set=8, group=0, phase=4, deinit_rc=0xffffffff, removes=1, host_gone=1)
        body = '080010270010270001012800000100010001400140014701470100000000000003030101'
        record = dict(initialized=True, version=5, generation=1, connection=7, role_rc=0, role=0, register_rc=0,
                      set_rc=0, set_done=1, set_status=0, count=1, member=0, group_handle=0, member_handle=0x101,
                      remove_rc=0, remove_done=1, remove_status=0, remove_len=1, remove_set=8, conflict=0,
                      set_len=36, set_wire=body, sent_len=36, sent_wire=body,
                      set_transport=dict(calls=1, length=41, returns=1, status=0, wire='a111282400'+body),
                      set_result=dict(events=1, length=8, reason=0, prefix='1128010008010101'),
                      remove_transport=dict(calls=1, length=6, returns=1, status=0, wire='a10428010008'),
                      remove_result=dict(events=1, length=5, reason=0, prefix='0428010008'))
        self.assertTrue(inspect_controller(link, group, record)['confirmed'])
        bad = dict(record, set_result=dict(record['set_result'], prefix='0128010008010101'))
        self.assertFalse(inspect_controller(link, group, bad)['confirmed'])
        bad = dict(record, set_transport=dict(record['set_transport'], status=1))
        self.assertFalse(inspect_controller(link, group, bad)['confirmed'])
