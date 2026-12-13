"""No devices or trial files. Synthetic capture, controller and timeline records."""
from pathlib import Path
import struct
import subprocess
import unittest

import live_map as lm


def trace(**kw):
    values = dict(via='AP2', pc='0x3cd18', env='0x1a880', group='0x1b000',
                  ids='000001000200', group_ids='0008', parent='220000000000000000f0',
                  child='0a000000000000000090', event=58, tx=58, rx=58)
    line = ' '.join(f'{k}={v}' for k, v in dict(values, **kw).items())
    route = ('LIVE_MAP_ROUTE code0=0x0c451503 code1=0xd80395be\n' if kw.get('via') == 'AP0' else
             'LIVE_MAP_ROUTE code0=0x00000000 code1=0x00000000\nOFFSET_TRACE cleanup=running\n')
    return ('Info : LIVE_MAP_BEGIN\n'+route+'Info : LIVE_MAP_SAMPLE '+line+
            '\nLIVE_MAP_END elapsed_ms=453 restored=1\n').encode()


def follower():
    first = '0a000000000000000000'
    second = '22000000000000000000'
    return dict(events=90, parent=31, epoch=44, handle=1, instant=321, pid='aa2211', edges=[
        dict(revision=1, event=0, parent_sed=first, t_live=first, g_candidates={'and': first}),
        dict(revision=2, event=35, parent_sed=second, t_live=second, g_candidates={'and': second})])


def control():
    t = follower()
    host = dict(ready=True, same_member=True, generation=9, set=8, label=0, handle=162, connection=1,
                group_handle=0, conflicts=0,
                operations=[dict(name=name, confirmed=True) for name in ('set_tx', 'set_rx')])
    ingress = dict(complete=True, records=[
        dict(opcode=k, peer='eeef339b8d5c', pdu='') for k in ('00b0', '00b2')])
    record = dict(group='8', label='0', member='0', generation='31', instant='321', acb='0')
    opened = dict(ssap_open=True, hi3372_member_up=True, ws63_ready=True, label_before_create=True,
                  member_hci=dict(complete=True, overflow=0, generation=9, conn=1, set=8, handle=162),
                  host_paths=host, vendor_context=dict(confirmed=True, records=[record]), vendor_ingress=ingress,
                  vendor_radio=dict(confirmed=True, maps=[dict(parent_sed=t['edges'][0]['parent_sed'])]),
                  vendor_install=dict(confirmed=True, rows=dict(
                      QUERY_VENDOR_PLAN=[dict(instant='321', pid='aa2211', epoch='44')],
                      QUERY_VENDOR_CHILD=[dict(epoch='44', handle='1', generation='31')])))
    receipt = dict(status=0, returned_set=8, returned_member_count=1, returned_member_handle=162)
    return dict(protected=True, control_identity=dict(confirmed=True), b2_queue=dict(confirmed=True),
                controller=dict(set_opcode=0x2811, configured=True, raw_set=receipt), open=opened)


class LiveMap(unittest.TestCase):
    @staticmethod
    def pd_trace(bracket=False, history=False):
        # Real mode-4 Tcl with the existing in-memory AP0 fixture. Upper/lower
        # lane canaries catch accidental 32-bit or misaligned field decoding.
        fixture = """
            source test_live_map_probe.tcl
            set code 0x0c451503
            rename hi3372_read_word fixture_word
            set addresses {}
            proc hi3372_read_word {ap a} {
                lappend ::addresses $a
                return [fixture_word $ap $a]
            }
            foreach {addr word} {
                0x1a930 0xaaaa0011 0x1a934 0x00045555 0x1a8fc 0x1234 0x1a908 0x122e
                0x1a8b0 0xdead020d 0x1b024 0x000d001a 0x598139f4 0xfffffe0d
                0x59813958 0x000dffff 0x598139a4 0xaaaa001a
                0x59813944 0x5678bbbb 0x59813948 0xaaaa1234
            } {set mem([expr {$addr+0}]) $word}
            puts "LIVE_MAP_BEGIN"
            foreach line [live_map_probe $retired 1 1 1] {puts $line}
            puts "LIVE_MAP_END elapsed_ms=81 restored=1"
            verify {[llength $addresses] == 98}
            foreach base {18 66} {
                set expected {0xa601a930 0xa601a934 0xa601a8fc 0xa601a908 0xa601a8b0
                              0xa601b024 0x598139f4 0x59813958 0x598139a4 0x59813944 0x59813948}
                foreach addr $expected {verify {[lindex $addresses $base] == $addr}; incr base}
            }
            verify {[catch {live_map_probe $retired 0 1 1}]}
            verify {[catch {live_map_probe $retired 1 0 1}]}
            check_restored $n
        """
        if bracket:
            fixture = (fixture.replace('$retired 1 1 1]', '$retired 1 1 1 1]')
                       .replace('== 98', '== 114').replace('18 66', '18 74'))
            fixture += """
                foreach base {31 87} {
                    foreach a {0x59813944 0xa601a918 0xa601a920 0xa601a8dc
                               0xa601a8fc 0xa601a908 0xa601aa2c 0xa601a8dc} {
                        verify {[lindex $addresses $base] == $a}
                        incr base
                    }
                }
                verify {[catch {live_map_probe $retired 1 1 0 1}]}
                check_restored $n
            """
        if history:
            fixture = (fixture.replace('$retired 1 1 1 1]', '$retired 1 1 1 1 1]')
                       .replace('== 114', '== 162').replace('18 74', '18 98').replace('31 87','31 111')
                       .replace('0x1a930 0xaaaa0011', '''
                           0x1a968 0x0050ff04 0x1a96c 0x00100008 0x1a970 0xffffffff
                           0x1a974 0xffffffff 0x1a978 0xffffffff 0x1a97c 0xffffffff
                           0x1a980 0xffffffff 0x1a984 0xffffffff
                           0x102fc 0x80900000 0x10300 0 0x10304 0 0x10308 0 0x1030c 0 0x10310 0
                           0x1a930 0xaaaa0011'''))
            fixture += """
                foreach base {39 119} {
                    foreach a {0x1a8dc 0x1a914 0x1a91c 0x1a920 0x1a968 0x1a96c 0x1a970 0x1a974
                               0x1a978 0x1a97c 0x1a980 0x1a984 0x1a968 0x1a91c 0x1a920 0x1a914
                               0x1a8dc 0x102fc 0x10300 0x10304 0x10308 0x1030c 0x10310 0x1a8dc} {
                        verify {[lindex $addresses $base] == 0xa6000000+$a}
                        incr base
                    }
                }
                verify {[catch {live_map_probe $retired 1 1 1 0 1}]}
                verify {[catch {live_map_probe $retired 0 1 1 1 1}]}
                check_restored $n
            """
        proc = subprocess.run(['tclsh'], cwd=Path(__file__).parent,
                              input=fixture.encode(), capture_output=True, check=True)
        if proc.stderr:
            raise AssertionError(proc.stderr)
        return proc.stdout.split(b'LIVE_MAP_FIXTURE_OK\n')[-1]

    def test_member_error_prefix_is_not_shared_status_or_a_length(self):
        raw=self.pd_trace(bracket=True,history=True)
        def parse(data):
            return lm.ap0_fields(data,member_rx=True,tx_pd=True,bracket=True,history=True)
        ap=parse(raw)
        for row in ap['error_history']:
            self.assertEqual(row['accumulated_or'],[0x80900000,0,0,0,0,0])
            self.assertEqual(row['committed_prefix'],[0x50,8,16])
            self.assertEqual(row['branch_masks'],[16,8,16])
            self.assertNotIn('length',row)
        for invalid in (raw.replace(b' rx_history=',b' ',1),self.pd_trace(bracket=True)):
            with self.assertRaises(ValueError):
                parse(invalid)
        with self.assertRaises(ValueError):
            lm.ap0_fields(raw,member_rx=True,tx_pd=True,bracket=True)

    def test_history_cursors_before_publish_and_reset(self):
        words=[8,7,4<<16,3,0x00100003,0xffff0050]+[0xffffffff]*6+[0x00100004,5<<16,3,7,9]+[0]*6+[9]
        def parse(**changes):
            w=words.copy()
            for key,value in changes.items():
                w[int(key[1:])]=value
            return lm.error_history(struct.pack('<24I', *w),dict(reference=7,reference_end=7,other=4),
                                    dict(events=[7,7,8],clean=3))
        self.assertEqual(parse()['committed_prefix'],[16,80])
        for bad in (dict(w15=8),dict(w14=4),dict(w4=0),dict(w12=0x00100001),dict(w12=0x100010),
                    dict(w13=21<<16),dict(w4=0x00100001),dict(w12=0x00500004)):
            self.assertEqual(parse(**bad)['committed_prefix'],[])
        for bad in (dict(w4=17),dict(w23=8),dict(w0=7),dict(w5=1),dict(w5=0x40),dict(w5=0x8010)):
            with self.assertRaises(ValueError):parse(**bad)

    def test_short_brackets(self):
        raw = self.pd_trace(bracket=True)
        def parse(data):
            return lm.ap0_fields(data, member_rx=True, tx_pd=True, bracket=True)
        scope = parse(raw)
        expected = dict(events=[64]*3, control=0xbbbb, nonempty=1, bit0=2, clean=5,
                        control_single_counter=True, schedule_single_counter=True,
                        schedule124=0x1234, last_clean136=0x122e, last_length=320)
        self.assertEqual(scope['rx_brackets'], [expected, expected])
        self.assertTrue(scope['whole_read_equal'])
        with self.assertRaises(ValueError):
            lm.ap0_fields(raw, member_rx=True, tx_pd=True)
        with self.assertRaises(ValueError):
            parse(raw.replace(b' rx_bracket=bb', b' rx_bracket=', 1))
        with self.assertRaises(ValueError):
            parse(raw.replace(b'400000003412', b'3f0000003412', 1))
        moving = raw.replace(b'400000003412', b'410000003412').replace(b'400140000000', b'400141000000')
        # The second read must not begin before the prior bracket ends.
        with self.assertRaises(ValueError):
            parse(moving)
        changed = raw.rsplit(b'400140000000', 1)
        late = parse(b'400141000000'.join(changed))
        self.assertFalse(late['whole_read_equal'])
        self.assertTrue(late['rx_brackets'][1]['control_single_counter'])
        self.assertFalse(late['rx_brackets'][1]['schedule_single_counter'])

    def test_tx_pd_roundtrip_and_scope(self):
        data = self.pd_trace()
        def fields(raw):
            return lm.ap0_fields(raw, member_rx=True, tx_pd=True)
        result = fields(data)
        pd = result['tx_pd']
        self.assertTrue(result['whole_read_equal'])
        self.assertTrue(all(all(c.values()) for c in pd['install_checks']))
        self.assertEqual(pd['reads'], [dict(done_unmarked=17, retired_other=4,
            schedule124=0x1234, last_clean136=0x122e, member48=0x20d, group36=26, group38=13,
            sed180_low9=13, sed26=13, sed100=26, sync_word=0x12345678)] * 2)
        moving = data.replace(b'tx_counts=1100', b'tx_counts=1000', 1)
        self.assertFalse(fields(moving)['whole_read_equal'])
        self.assertEqual(fields(moving)['tx_pd']['counter_delta'], dict(done_unmarked=1, retired_other=0))
        for bad in (b'tx_counts=1200', b'tx_counts=ffff'):
            self.assertIsNone(fields(data.replace(b'tx_counts=1100', bad, 1))['tx_pd']['counter_delta'])
        self.assertIsNone(fields(data.replace(b'ref_end=34', b'ref_end=56', 1))['tx_pd']['counter_delta'])
        changed = fields(data.replace(b'sed180_low9=13', b'sed180_low9=14', 1))['tx_pd']
        self.assertFalse(changed['configuration_stable'])
        self.assertIsNone(changed['counter_delta'])
        self.assertFalse(changed['install_checks'][0]['member48_low9'])
        for invalid in (data.replace(b'sed180_low9=13', b'sed180_low9=512', 1),
                        data.replace(b' sync=78563412', b'', 1)):
            with self.assertRaises(ValueError):
                fields(invalid)
        for kwargs in (dict(member_rx=True), dict(tx_pd=True)):
            with self.assertRaises(ValueError):
                lm.ap0_fields(data, **kwargs)

    def test_tx_pd_peer_binding(self):
        c = control()
        rows = c['open']['vendor_install']['rows']
        shared = dict(generation='44', handle='1', checks='3', irq='0', result='0')
        rows['PHY_OBSERVE'] = [dict(shared, mismatches='0', sync0='22136', sync1='4660', sync2='0', sync3='0')]
        rows['RADIO_BUDGET'] = [dict(shared, valid='1', role='1', sed100='26')]
        reads = [dict(sync_word=0x12345678, sed100=26), dict(sync_word=123, sed100=12)]
        result = lm._pd_peer(reads, c, follower())
        self.assertEqual(result['sync_matches_t'], [True, False])
        self.assertEqual(result['sed100_matches_t'], [True, False])
        for name in ('PHY_OBSERVE', 'RADIO_BUDGET'):
            rows[name][0]['generation'] = '9'
            with self.assertRaises(ValueError):
                lm._pd_peer(reads, c, follower())
            rows[name][0]['generation'] = '44'

    def test_member_rx_scope_and_partial_updates(self):
        prefix = trace(via='AP0', pc='none').splitlines()
        suffix = (b' ref=34120000 counts=00000200030004000500 length=0000 route=00 h=00'
                  b' ref_end=34120000 event_end=3a000000')
        def capture(a, b):
            return b'\n'.join(prefix[:2]+[prefix[2]+s for s in (a, b)]+prefix[-1:])
        def fields(a=suffix, b=suffix):
            return lm.ap0_fields(capture(a, b), member_rx=True)
        head = fields()['member_rx']
        self.assertEqual(head['outcome'], 'clean_without_nonzero_rom_length')
        self.assertEqual(head['reads'][0]['bit5'], 3)
        loaded = suffix.replace(b'counts=0000', b'counts=0100').replace(b'length=0000', b'length=4001')
        result = fields(loaded, loaded)['member_rx']
        self.assertEqual(result['outcome'], 'nonzero_rom_length_observed')
        self.assertEqual(result['reads'][0]['last_length'], 320)
        error = suffix.replace(b'0500 length', b'0000 length')
        self.assertEqual(fields(error, error)['member_rx']['outcome'], 'only_error_counts_observed')
        for changed in (loaded, suffix.replace(b'route=00', b'route=03'),
                        suffix.replace(b'ref_end=34', b'ref_end=54'),
                        suffix.replace(b'event_end=3a', b'event_end=38'),
                        suffix.replace(b'03000400', b'06000400'),
                        suffix.replace(b'length=0000', b'length=4001')):
            self.assertEqual(fields(b=changed)['member_rx']['outcome'], 'inconclusive')
        with self.assertRaises(ValueError):
            fields(b=b'')
        with self.assertRaises(ValueError):
            lm.ap0_fields(capture(suffix, suffix))

    def test_ingress_running_maps_preserve_separate_counters(self):
        first = trace(via='AP0', pc='none')
        def pair(**updates):
            row = trace(via='AP0', pc='none', **updates).splitlines()[2]
            return first.replace(b'LIVE_MAP_END', row + b'\nLIVE_MAP_END')
        result = lm.ap0_fields(pair(event=59, tx=60))
        self.assertTrue(result['map_bytes_equal'])
        self.assertFalse(result['whole_read_equal'])
        self.assertEqual([s['event'] for s in result['reads']], [58, 59])
        self.assertTrue(lm.ap0_fields(pair())['whole_read_equal'])
        self.assertFalse(lm.ap0_fields(pair(child='22000000000000000000'))['map_bytes_equal'])
        for invalid in (first, trace(), pair(env='0x1a884'), pair()+pair(),
                        pair().replace(b'0x0c451503', b'0x00000000'), pair() + b'LIVE_MAP_MISSING reason=bad'):
            with self.assertRaises(ValueError):
                lm.ap0_fields(invalid)

    def test_parent_advances_child_holds(self):
        g = lm.sample(trace())
        self.assertEqual((g['maps']['parent_upper'], g['maps']['child_upper']), (15, 9))
        result = lm.compare(g, follower())
        self.assertEqual(result['selected'], 'first_intersection')
        self.assertEqual(result['t_event_range'], [35, 89])
        self.assertEqual(result['t_child_matches'], [1])
        self.assertTrue(result['discriminated'])

    def test_follow_and_other(self):
        for child, verdict in [('22000000000000000000', 'updated_intersection'),
                               ('2a000000000000000000', 'neither_intersection')]:
            g = lm.sample(trace(via='AP0', pc='none', child=child))
            self.assertEqual(lm.compare(g, follower())['selected'], verdict)

    def test_torn_or_invalid_snapshot(self):
        for field in (dict(pc='none'), dict(via='AP0'), dict(env='0x1fffc'), dict(group='0x1a888'),
                      dict(env='0x1a881'), dict(group='0xffff'), dict(ids='000002000200'),
                      dict(group_ids='0009'), dict(event=2**32), dict(tx=2**39), dict(rx=2**39),
                      dict(child='deadcafe'), dict(parent='x'*20), dict(child='0'*18+'f0')):
            with self.subTest(field=field), self.assertRaises(ValueError):
                lm.sample(trace(**field))
        for data in (trace()*2, trace().splitlines()[1], trace().replace(b'restored=1', b'restored=0'),
                     trace().replace(b'LIVE_MAP_END', b'LIVE_MAP_SAMPLE'),
                     trace().replace(b'OFFSET_TRACE cleanup=running', b''),
                     trace(via='AP0', pc='none').replace(b'0x0c451503', b'0x0c451502')):
            with self.assertRaises(ValueError):
                lm.sample(data)

    def test_no_unique_transition(self):
        g = lm.sample(trace())
        t = follower()
        t['edges'][1]['parent_sed'] = t['edges'][0]['parent_sed']
        self.assertFalse(lm.compare(g, t)['discriminated'])
        t = follower()
        t['edges'][0]['parent_sed'] = t['edges'][1]['parent_sed']
        self.assertFalse(lm.compare(g, t)['discriminated'])
        t = follower()
        t['edges'][1]['g_candidates'] = t['edges'][0]['g_candidates']
        self.assertFalse(lm.compare(g, t)['discriminated'])
        self.assertFalse(lm.compare(lm.sample(trace(parent=t['edges'][0]['parent_sed'])), t)['discriminated'])

    def test_boundary_or_mixed_counters_retain_raw_values(self):
        for event, tx in [(35, 35), (34, 34), (58, 57), (89, 89), (91, 91)]:
            g = lm.sample(trace(event=event, tx=tx, rx=event))
            result = lm.compare(g, follower())
            self.assertFalse(result['discriminated'])
            self.assertTrue(result['matches_first'])
            self.assertFalse(result['matches_current'])

    def test_member_not_local_generation_equality(self):
        ident = lm.transaction(control(), follower())
        self.assertEqual(ident['g_generation'], 9)
        self.assertEqual(ident['g_handle'], 162)
        for key, value in [('parent', 9), ('epoch', 9), ('pid', 'aa0000'), ('instant', 345), ('handle', 162)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                lm.transaction(control(), dict(follower(), **{key:value}))

    def test_crossed_transactions(self):
        for obj, field, value in [('open', 'ssap_open', False), ('open', 'ws63_ready', False),
                                  ('host_paths', 'group_handle', 8), ('host_paths', 'same_member', False),
                                  ('member_hci', 'generation', 31), ('member_hci', 'handle', 1),
                                  ('vendor_context', 'confirmed', False), ('vendor_install', 'confirmed', False)]:
            c = control()
            (c['open'] if obj == 'open' else c['open'][obj])[field] = value
            with self.subTest(obj=obj, field=field), self.assertRaises(ValueError):
                lm.transaction(c, follower())
        c = control()
        c['controller']['raw_set']['returned_member_handle'] = 1
        with self.assertRaises(ValueError):
            lm.transaction(c, follower())


class TestRunningAP0(unittest.TestCase):
    @staticmethod
    def echo(second=66, back=0x1a880, last_word=0x500):
        lines = ['LIVE_MAP_BEGIN']

        def emit(values):
            for value in values:
                lines.extend(f'0x{n:08x}' for n in (0x43800042, 0, value, 0))

        emit([0x0c451503, 0xd80395be])
        lines.append('LIVE_MAP_ROUTE code0=0x0c451503 code1=0xd80395be')
        for event in (65, second):
            emit([32, 0x3778, 0x1a880, 0x1b000, 0x10000, 0x10002, 0x800, back, event,
                  0x33221100, 0xcccc5544, 0x7766eeee, 0xaaaaf988,
                  0x4542aaaa, 0x81475555, 0x00055fbe, last_word if event == 65 else 0x500,
                  event, 0x0042ff80, 0x80000000])
        clock = [0x20000477, 0, 1, 0x74770001, 0x43800042, 0, 7, 0, 0x74770001,
                 0x43800042, 0, 0x000c0c82, 0, 1, 0]
        lines.extend(['0x00000001', '0x00000000', 'adapter speed: 100 kHz'])
        lines.extend(f'0x{v:08x}' for v in clock)
        lines.extend(['LIVE_MAP_MISSING reason=unstable running sample', 'PEER_STAGE_OK=boot'])
        return ('\n'.join(lines)+'\n').encode()

    def test_running_ledger_cannot_pass_sample(self):
        raw = self.echo()
        a, b = lm.running_reads(raw)
        self.assertEqual(a['maps']['parent'], '00112233445566778809')
        self.assertEqual(a['child_raw'], 'aaaa4245555505000005')
        self.assertEqual((a['tx'], a['rx'], b['event']), (65, 66, 66))
        with self.assertRaises(ValueError):
            lm.sample(raw)

    def test_reject_missing_crossed_or_unattributed(self):
        raw = self.echo()
        for bad in (self.echo(second=65), self.echo(back=0), self.echo(last_word=0x501),
                    raw.replace(b'0x43800042', b'0x43800041', 1),
                    raw.replace(b'0x00000000\n', b'', 1), raw+raw,
                    raw.replace(b'0x000c0c82', b'0x00000000')):
            with self.assertRaises(ValueError):
                lm.running_reads(bad)


if __name__ == '__main__':
    unittest.main()
