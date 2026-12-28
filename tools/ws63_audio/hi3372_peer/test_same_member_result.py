"""Offline synthetic fixtures. Both underlying binary readers run without mocks."""
import json
import struct
import unittest

import same_member_result as sr
import test_media_restart_evidence as fg
import test_query_restart as peer


def records():
    r = fg.fixture()
    # G local gen=7, conn=1, member=0x105. T uses 1,0,1. Last SSAP ID 0 is legal.
    r['control'] = bytearray(struct.pack('<21I4H2B6s', 0x54434350,1,100,2,0,0,0,0,0,0,0,1,0,
        7,1,2,0,0,0,2,0,19,22,23,0,1,4,bytes.fromhex('03010200')))
    return r


def pair(g=None, t=None):
    return sr.joint((records() if g is None else g).__getitem__,
                    peer.fixture(300,300,(300,300),0) if t is None else t)


class SameMemberResult(unittest.TestCase):
    def test_damaged_g_record_never_closes_full_pair(self):
        source = records()
        other = peer.fixture(300,300,(300,300),0)
        for key,value in source.items():
            for mode,bad in (('absent',None),('empty',b''),('short',value[:-1]),('zero',bytes(len(value)))):
                with self.subTest(record=key,mode=mode):
                    observed = source.copy()
                    if bad is None:
                        del observed[key]
                    else:
                        observed[key] = bad
                    result = pair(observed,other)
                    self.assertTrue(result['t']['complete'])
                    self.assertIsNone(result['rf'])
                    self.assertFalse(result['binding']['control_pair'] and result['g']['local_evidence_complete'])
                    json.dumps(result,allow_nan=False)

    def test_independent_clocks_epochs_receipts_and_counts(self):
        r = records()
        before = {k:bytes(v) for k,v in r.items()}
        out = pair(r)
        self.assertEqual(r,before)
        self.assertEqual(json.loads(json.dumps(out,allow_nan=False)),out)
        self.assertTrue(out['binding']['control_pair'])
        self.assertEqual(out['binding']['g_control']['request'],0)
        self.assertIsNone(out['binding']['g_first_reverse_id'])
        self.assertTrue(out['lifecycle']['g_member_event9'])
        self.assertTrue(out['lifecycle']['t_normal_exit'])
        self.assertIsNone(out['lifecycle']['g_group_removed'])
        self.assertIsNone(out['rf'])
        self.assertNotIn('pass',out)
        for i,w in enumerate(out['windows']):
            self.assertEqual(w['control']['t_start_operation'],2+2*i)
            self.assertEqual(w['control']['t_stop_token'],5+2*i)
            gt,tg = w['g_to_t'],w['t_to_g']
            self.assertEqual((gt['origin'],tg['origin']),(0x1001+4*i,0x8002+4*i))
            for axis in (gt,tg):
                self.assertTrue(axis['comparison']['full_content_coverage'])
                self.assertTrue(axis['receiver']['full_consumption'])
                self.assertTrue(axis['source']['full_source'])
                self.assertEqual(axis['source']['actual_source_span_us'],2990000)
                self.assertEqual(axis['source']['source_elapsed_us'],3000000)
            self.assertEqual(gt['source']['psn_base'],300*i)
            self.assertTrue(gt['source']['host_hci_a4_match'])
            self.assertEqual(gt['source']['rx_lead_us'],400000)
            self.assertEqual(gt['source']['unique_before_generation'],40)
            self.assertEqual(gt['source']['first_a4_from_lead_us'],None if i else 401000)
            self.assertIs(gt['source']['first_a4_not_early'],None if i else True)
            self.assertEqual(tg['receiver']['before_start'],i)
            self.assertIsNone(gt['receiver']['consume_indices'])
            self.assertEqual(tg['source']['tx_outcomes']['unconfirmed'],300)
            self.assertEqual(tg['source']['tx_outcomes']['sent'],0)
            self.assertEqual(gt['receiver']['seq_base'],351 if i else 65534)

    def test_real_fixture_defaults_are_not_a_possible_joint_run(self):
        out = pair(t=peer.fixture())
        a,b = out['windows']
        self.assertTrue(out['g']['local_evidence_complete'] and out['t']['complete'])
        self.assertEqual(a['g_to_t']['receiver']['stop_cancel_before'],1)
        self.assertFalse(a['g_to_t']['receiver']['no_cancel_or_expire'])
        self.assertTrue(a['g_to_t']['receiver']['full_callback_content'])
        self.assertFalse(a['g_to_t']['receiver']['full_consumption'])
        self.assertEqual(b['g_to_t']['receiver']['stop_cancel_before'],0)
        self.assertEqual(b['g_to_t']['comparison']['accepted_not_received'],[297,298,299])
        self.assertEqual(b['t_to_g']['source']['submitted'],299)
        comp = b['t_to_g']['comparison']
        self.assertEqual(comp['unique_above_submitted'],1)
        self.assertFalse(comp['compatible_counts_and_range'])
        self.assertIsNone(comp['received_without_submission'])
        self.assertIsNone(comp['submitted_not_received'])

    def test_g_acceptance_hole_and_lost_t_callback_are_distinct(self):
        r = records()
        # Source frame 99 was never accepted. T lacks 299 but claims 99.
        local,_ = fg.transport.fixture(range(300),[x for x in range(300) if x != 99])
        r.update(local)
        fg.put(r['media'],92,299,0,1)
        r['media'][176+99//8] &= ~(1<<(99%8))
        first,second = pair(r,peer.fixture(300,300,(300,299),0))['windows']
        self.assertTrue(first['g_to_t']['comparison']['accepted_bitmap_equal'])
        gap = second['g_to_t']['comparison']
        self.assertEqual(gap['accepted_not_received'],[299])
        self.assertEqual(gap['received_without_acceptance'],[99])
        self.assertEqual(gap['received_without_a4_return'],[99])
        self.assertFalse(gap['accepted_bitmap_equal'])

    def test_partial_reverse_no_ticket_to_index_assumption(self):
        r = records()
        # Only three valid offers in window two. The fourth was not recorded.
        fg.put(r['media'],112,3,3)
        fg.put(r['media'],136,3,297)
        for off in (216,256):
            r['media'][off:off+40]=(7).to_bytes(40,'little')
        fg.put(r['media'],896,*fg.decisions(303),1)
        for i in (1,2,3):
            fg.update_row(r,'',i,303,1)
        gate = bytearray(r['rx-lead'])
        fg.put(gate,48,0,0,0,1)
        r['rx-lead'] = gate
        b = pair(r,peer.fixture(300,299,(300,300),0))['windows'][1]['t_to_g']
        self.assertEqual(b['receiver']['unique_indices'],[0,1,2])
        self.assertTrue(b['comparison']['compatible_counts_and_range'])
        self.assertEqual(b['comparison']['submitted_not_received_bounds'],[296,297])
        self.assertIsNone(b['comparison']['submitted_not_received'])
        full = pair(r)['windows'][1]['t_to_g']
        self.assertEqual(full['comparison']['submitted_not_received'],list(range(3,300)))
        self.assertFalse(full['receiver']['full_consumption'])

    def test_zero_opportunity_is_not_a_repair(self):
        a,b = pair(t=peer.fixture(0,0,(0,0),0))['windows']
        for w in (a,b):
            self.assertFalse(w['t_to_g']['comparison']['compatible_counts_and_range'])
            self.assertEqual(w['t_to_g']['comparison']['received_without_submission'],list(range(300)))
            self.assertIsNone(w['g_to_t']['receiver']['seq_base'])
            self.assertEqual(len(w['g_to_t']['comparison']['accepted_not_received']),300)
            self.assertFalse(w['g_to_t']['comparison']['full_content_coverage'])

    def test_late_consume_does_not_remove_formal_callback(self):
        r = records()
        fg.put(r['media'],132,1,299,1)
        r['media'][256+37] &= ~8
        gt = pair(r)['windows'][1]['t_to_g']
        self.assertTrue(gt['receiver']['full_callback_content'])
        self.assertTrue(gt['comparison']['full_content_coverage'])
        self.assertEqual(gt['receiver']['callback_not_consumed'],[299])
        self.assertEqual(gt['receiver']['zero'],1)
        self.assertFalse(gt['receiver']['full_consumption'])

    def test_duplicate_in_t_map_not_a_new_frame(self):
        raw = peer.fixture(300,300,(300,300),0)
        def edit(row):
            if b'] QUERY_RX_MAP ' in row and b'generation=2' in row:
                return row.replace(b' dup=0 ', b' dup=1 ').replace(b'map=ff',b'map=7f')
            if b'] CYCLE index=1 ' in row or b'[AUDIOPCM] END ' in row:
                return row.replace(b'duplicate=0',b'duplicate=1')
            return row
        out = pair(t=b''.join(map(edit,raw.splitlines(keepends=True))))
        self.assertTrue(out['t_data_validated'],out['t']['errors'])
        rx = out['windows'][1]['g_to_t']['receiver']
        self.assertEqual((rx['valid'],rx['unique'],rx['duplicates']),(300,299,1))
        self.assertEqual(rx['missing_slots'],[299])
        self.assertFalse(rx['full_callback_content'])
        self.assertTrue(rx['valid_consumption_count_300'])
        self.assertFalse(rx['full_consumption'])

    def test_no_association_on_mixed_g_owners_methods_or_remote_id(self):
        for key,off in [('control',52),('control',56),('control',60),('control',90),
                        ('control',97),('control',86),('local-audio',42),('local-audio',44),
                        ('native-open',24),('native-member',20),('media-control',104),
                        ('first-media',12),('host-paths',24)]:
            with self.subTest(key=key,offset=off):
                r = records()
                r[key][off] ^= 1
                out = pair(r)
                self.assertFalse(out['binding']['control_pair'])
                self.assertTrue(out['t']['complete'])
                for w in out['windows']:
                    for axis in ('g_to_t','t_to_g'):
                        self.assertIsNone(w[axis]['comparison'])

    def test_partial_receipts_not_relabeled(self):
        for key in ('first-media','control','host-paths','media-control'):
            r = records()
            del r[key]
            out = pair(r)
            self.assertFalse(out['binding']['control_pair'])
            self.assertTrue(out['t']['complete'])
            self.assertIsNone(out['windows'][1]['t_to_g']['comparison'])
        self.assertIsNone(pair({})['windows'][1]['t_to_g']['receiver'])
        out = pair(t=b'')
        self.assertTrue(out['g']['local_evidence_complete'])
        self.assertFalse(out['lifecycle']['t_normal_exit'])
        self.assertIsNone(out['windows'][0]['g_to_t']['receiver'])

    def test_first_explicit_refusal_must_agree_with_both_devices(self):
        raw = peer.fixture(300,300,(300,300),0)
        tag = b'[AUDIOPCM] QUERY_START_DECISION parent=1 index='
        refusal = tag+b'0 operation=1 prepared_us=960000 associated=0 ready=0 queued=0 result=12 irq=0\r\n'
        raw = raw.replace(b'count=2 overflow=0',b'count=3 overflow=0',1)
        raw = raw.replace(tag+b'1',tag+b'2').replace(tag+b'0',refusal+tag+b'1')
        self.assertFalse(pair(t=raw)['binding']['control_pair'])
        r = records()
        m = r['first-media-methods']
        m[84:104] = m[44:64]
        m[59] = 12
        fg.put(m,108,1)
        struct.pack_into('<2Q',m,120,10000,11000)
        self.assertTrue(pair(r,raw)['binding']['control_pair'])
        overflow = peer.fixture().replace(b'count=2 overflow=0',b'count=2 overflow=1',1)
        bad = pair(r,overflow)
        self.assertFalse(bad['binding']['t_start_decisions'])
        self.assertTrue(bad['t_data_validated'])
        self.assertIsNone(bad['windows'][1]['g_to_t']['comparison'])

    def test_first_host_observation_is_not_second_and_cannot_predate_generation(self):
        r = records()
        struct.pack_into('<Q',r['first-media'],32,413500)
        struct.pack_into('<Q',r['first-tx-icb'],32,413300)
        o = pair(r)
        self.assertTrue(o['g']['checks']['first_tx_handoff'])
        a,b = o['windows']
        self.assertFalse(a['g_to_t']['source']['first_a4_not_early'])
        self.assertIsNone(b['g_to_t']['source']['first_a4_from_lead_us'])
        self.assertTrue(o['lifecycle']['g_member_event9'])

    def test_credit_failure_is_separate_from_ordinal_overlap(self):
        r = records()
        fg.put(r['media'],160,15)
        out = pair(r)
        self.assertFalse(out['lifecycle']['g_credit_snapshots'])
        self.assertTrue(out['windows'][1]['g_to_t']['comparison']['full_content_coverage'])
        self.assertTrue(out['lifecycle']['t_credit_restored'])
        fg.put(r['native-open'],52,0)
        self.assertFalse(pair(r)['lifecycle']['g_release'])

    def test_no_join_from_partially_decoded_t_map_or_missing_track(self):
        raw = peer.fixture()
        bad = peer.alter(raw,'frame=0 crc=b9a27f3a','frame=0 crc=c9efa090')
        out = pair(t=bad)
        self.assertTrue(out['t']['quiet'])
        self.assertFalse(out['t_data_validated'])
        self.assertIsNone(out['windows'][0]['g_to_t']['comparison'])
        self.assertIsNone(out['windows'][0]['t_to_g']['comparison'])
        track = peer.alter(raw,'first_count=300','first_count=299')
        out = pair(t=track)
        self.assertTrue(out['t_data_validated'])
        self.assertFalse(out['lifecycle']['t_tx_retire_track'])
        self.assertIsNone(out['windows'][0]['t_to_g']['source']['retired_tickets'])
        self.assertTrue(out['windows'][0]['g_to_t']['comparison']['full_content_coverage'])


if __name__ == '__main__':
    unittest.main()
