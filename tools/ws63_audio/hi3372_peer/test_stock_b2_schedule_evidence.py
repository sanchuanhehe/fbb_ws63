import struct
import unittest

from stock_b2_schedule_evidence import decode, inclusive_overlap, join_radio


def sample(*, phase=4, next_record=0):
    request = bytearray(36)
    struct.pack_into('<6I', request, 0, 0x7a0036, 80, 80, 80, 2, 2)
    record = bytearray(52)
    struct.pack_into('<4I', record, 0, next_record, 0x450001, 80, 4)
    struct.pack_into('<H', record, 32, 80)
    struct.pack_into('<2I', record, 40, 0, 3)
    return (
        'B2_SCHEDULE reset=confirmed\n'
        f'B2_SCHEDULE begin request=0x00017cb0 group=08000001 config=28000000 raw={request.hex()}\n'
        'B2_SCHEDULE list request=0x00017c40 head=0x000133ec\n'
        f'B2_SCHEDULE entry address=0x000133ec raw={record.hex()}\n'
        f'B2_SCHEDULE output request=0x00017c40 phase={phase} limit=80 '
        f'remaining=0x{next_record:08x} raw={request.hex()}\n'
        'OFFSET_TRACE cleanup=running\n'
        'B2_SCHEDULE mcpu_after=DMSTATUS 0x000c0c82 authenticated 1 allrunning 1 allhalted 0\n'
        'PEER_STAGE_OK=schedule-boot-trace\n'
    )


def parent_sample():
    capture = sample().replace('\nB2_SCHEDULE list', ' group_address=0x00019340\nB2_SCHEDULE list')
    return capture.replace(
        '\nOFFSET_TRACE cleanup=running',
        '\nB2_PARENT env=0x000194a8 record=0x000133ec member_parent=1 '
        'group=0x00019340 group_phase=4 link_phase=0000\nOFFSET_TRACE cleanup=running'
    ).replace('PEER_STAGE_OK=schedule-boot-trace', 'PEER_STAGE_OK=schedule-parent-boot-trace')


class StockB2ScheduleTest(unittest.TestCase):
    def test_primary_intervals_include_both_endpoints(self):
        record = decode(sample(), 0)
        self.assertTrue(record['verified'])
        self.assertEqual((record['requested_length'], record['effective_length']), (2, 2))
        self.assertEqual([row['conflicting_keys'] for row in record['phases']], [[0x450001]] * 4 + [[]])

    def test_overlap_across_period_boundary(self):
        self.assertTrue(inclusive_overlap(0, 1, 7, 8, 8))
        self.assertTrue(inclusive_overlap(7, 9, 1, 2, 8))
        self.assertFalse(inclusive_overlap(7, 9, 2, 3, 8))

    def test_selected_overlap_is_invalid(self):
        record = decode(sample(phase=3), 0)
        self.assertFalse(record['verified'])
        self.assertEqual(record['outcome'], 'selected_interval_conflicts')

    def test_truncated_list_does_not_prove_interval(self):
        record = decode(sample(next_record=0x13400), 0)
        self.assertFalse(record['verified'])
        self.assertEqual(record['outcome'], 'schedule_capture_truncated')

    def test_reject_bad_context_or_probe_exit(self):
        capture = sample()
        for marker, replacement in (
                ('config=28000000', 'config=29000000'),
                ('entry address=0x000133ec', 'entry address=0x000133e8'),
                ('list request=0x00017c40', 'list request=0x00017c44'),
                ('authenticated 1', 'authenticated 0'),
                ('OFFSET_TRACE cleanup=running', 'OFFSET_TRACE cleanup=unknown')):
            with self.subTest(marker=marker):
                self.assertFalse(decode(capture.replace(marker, replacement), 0)['verified'])
        self.assertFalse(decode(capture, 1)['verified'])

    def test_compare_only_a_protected_bound_member_and_real_projection(self):
        schedule = decode(parent_sample(), 0, with_parent=True)
        event = dict(group='8', label='0', member='0', ticks='80', instant='53204', generation='1')
        opening = dict(member=dict(initialized=True, set=8, label=0, connection=1), label_before_create=True,
                       vendor_context=dict(confirmed=True, records=[event]),
                       vendor_radio=dict(confirmed=True, stage=4, result=-13, maps=[dict(phase_us='500')]))
        result = join_radio(schedule, opening)
        self.assertTrue(result['verified'])
        self.assertTrue(result['parent']['verified'])
        self.assertTrue(result['phase_matches_125_us_projection'])
        self.assertEqual((result['proposal_instant'], result['ws63_window_result']), (53204, -13))
        opening['vendor_radio']['stage'] = 3
        self.assertFalse(join_radio(schedule, opening)['verified'])
        opening['vendor_radio']['stage'] = 4
        opening['member']['connection'] = 2
        self.assertFalse(join_radio(schedule, opening)['parent']['verified'])
        event['label'] = '1'
        self.assertFalse(join_radio(schedule, opening)['verified'])

    def test_owner_claim_requires_same_pointer_group_phase_and_parent_chart(self):
        capture = parent_sample()
        self.assertFalse(decode(capture, 0)['verified'])
        for marker, replacement, outcome in (
                ('record=0x000133ec', 'record=0x000133e8', 'parent_interval_outside_search_list'),
                ('group=0x00019340', 'group=0x00019348', 'parent_binding_unverified'),
                ('group_phase=4', 'group_phase=5', 'parent_binding_unverified'),
                ('link_phase=0000', 'link_phase=0100', 'parent_interval_phase_changed')):
            with self.subTest(marker=marker):
                report = decode(capture.replace(marker, replacement), 0, with_parent=True)
                self.assertTrue(report['verified'])
                self.assertFalse(report['parent']['verified'])
                self.assertEqual(report['parent']['outcome'], outcome)
