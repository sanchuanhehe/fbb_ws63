"""Versioned evidence counterexamples only; never hardware acceptance."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pcm_review import report_contract, source_contract, board_review, review
from test_pcm_session_evidence import ownership_trace
from test_service_channel_evidence import deferred_release_trace

EXPECTED = dict(pcm_session_audit=True, service_channel_audit=True, pcm_retired_report_version=2,
                pcm_time_observation_version=1, pcm_tx_origin_audit=True, pcm_period_us=10000)
IDENTITY = dict(parent=1, child=1, role=0, handle=3, installation=2)


def report_trace():
    rows = deferred_release_trace(ownership_trace(1)).splitlines(keepends=True)
    native = [r for r in rows if any(tag in r for tag in (b'[AUDIOPCM] RX_NATIVE ', b'[AUDIOPCM] RX_SERVICE ', b'[AUDIOPCM] RX_PERIODIC '))]
    stack = [r for r in rows if b'HOST_STACK_CAPTURE ' in r or b'deferred=1 irq=0' in r and b'HOST_STACK_PHASE ' in r]
    rows = [r for r in rows if r not in native+stack and b'PCM_CONFIG_CLOSE ' not in r]
    cut = next(i for i, r in enumerate(rows) if b'[AUDIOPCM] TRACE ' in r)
    capture = b'[AUDIOPCM] REPORT_CAPTURE version=2 session=1 parent=1 captured_us=4000100 stored=1 capacity=2 dropped=0 irq=0\n'
    down = b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=0 irq=0\n'
    close = b'[AUDIOCTRL] PCM_CONFIG_CLOSE generation=1 active=0 ap1=0 ap2=0 irq=0\n'
    scope = b'[AUDIOCTRL] RETIRED_DETAIL_SCOPE version=2 parent=1 child=1 role=0 handle=3 installation=2 captured_us=4000050 begin_us=4100000 end_us=6200000 parent_result=0 map_result=0 dropped=0 released=1 idle=1 parent_retired=1 irq=0\n'
    begin = b'[AUDIOPCM] REPORT_EMIT_BEGIN version=2 session=1 parent=1 captured_us=4000100 irq=0\n'
    end = b'[AUDIOPCM] REPORT_EMIT_END version=2 session=1 parent=1 dropped=0 irq=0\n'
    return b''.join(rows[:cut])+capture+b''.join(stack)+down+close+b'[AUDIOPCM] TX_RAW_SCOPE generation=1 returned=300 overflow=0 irq=0\n'+b''.join(native)+scope+begin+b''.join(rows[cut:])+end


def source_trace():
    rows = ['[AUDIOPCM] SOURCE_ORIGIN generation=9 producer_us=95000 origin_us=100000 pending=0 waiting=0 period_us=10000 lead_us=5000 irq=0']
    for i in range(4):
        scheduled = 100000+i*10000
        generated = scheduled+1250
        common = f'slot={i} generation=9 ticket={i+1} index={i}'
        rows.extend((
            f'[AUDIOPCM] SOURCE_SAMPLE {common} generated_us={generated} before_us={generated+2} accepted_us={generated+10} irq=0',
            f'[AUDIOPCM] SOURCE_SCHEDULE {common} scheduled_us={scheduled} generated_us={generated} deadline_us={scheduled+100000} irq=0',
            f'[AUDIOPCM] TX_ORIGIN slot={i} generation=2 source_generation=9 ticket={i+1} valid=1 generated_us={generated} deadline_us={scheduled+100000} submitted_us={generated+5} programmed_us={generated+30} irq=0',
            f'[AUDIOPCM] TX_STARTUP slot={i} parent=2 generation=9 ticket={i+1} submitted_us={generated+5} programmed_us={generated+30} irq=0'))
    rows.extend((
        '[AUDIOPCM] SOURCE_RUN version=1 parent=2 generation=9 generated=4 first_index=0 last_index=3 first_us=101250 last_us=131250 stop_observed_us=140000 stop_kind=1 clock_errors=0 irq=0',
        '[AUDIOPCM] RECEIVE_CACHE version=1 samples=0 min_us=0 max_us=0 over_target=0 consume_tardiness_max_us=0 irq=0',
        '[AUDIOPCM] CONSUME_RETURN version=1 samples=0 invalid=0 min_us=0 max_us=0 over_target=0 tardiness_max_us=0 callback_max_us=0 irq=0'))
    return ('\n'.join(rows)+'\n').encode()


class PcmReview(unittest.TestCase):
    def test_readonly_boundary_retains_raw_reset_selection_and_failed_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            old = b'[AUDIOPCM] BOOT old\n[AUDIOCTRL] BOOT old\n'
            selected = b'[AUDIOPCM] BOOT current\n[AUDIOCTRL] BOOT current\n'
            (path/'one.uart.bin').write_bytes(old+selected)
            original = dict(pass_result=False, boards={'one': {}})
            original['pass'] = False
            (path/'control-result.json').write_text(json.dumps(original))
            (path/'campaign.json').write_text(json.dumps(dict(expected_boards={'one': {}}, reset_offsets={'one': len(old)})))
            before = {p: p.read_bytes() for p in path.iterdir()}
            digest = lambda data: hashlib.sha256(data).hexdigest()
            maps = dict(pair={}, boards={'one': {}}, inputs={'one': dict(raw_sha256=digest(old+selected), selected_sha256=digest(selected))})
            with patch('pcm_review.campaign_profile'), patch('analyze_control.analyze', return_value=original) as replay, \
                    patch('pcm_review.map_campaign', return_value=maps), patch('pcm_review.board_review', return_value={}) as board:
                result = review(path)
                replay.assert_called_once_with(path.resolve(), write_result=False)
                self.assertEqual(board.call_args.args[0], selected)
                self.assertFalse(result['legacy_total_pass'])
                self.assertFalse(result['full_acceptance'])
            self.assertEqual(before, {p: p.read_bytes() for p in path.iterdir()})
            with patch('pcm_review.campaign_profile'), patch('analyze_control.analyze', return_value={'pass': True}):
                with self.assertRaisesRegex(ValueError, 'legacy replay differs'):
                    review(path)

    def test_unsupported_or_inferred_profile_cannot_borrow_current_contract(self):
        for expected in ({}, EXPECTED, dict(EXPECTED, pcm_retired_report_version=True),
                         dict(EXPECTED, pcm_period_us=20000), dict(EXPECTED, pcm_secure_experiment=True)):
            with self.assertRaises(ValueError):
                board_review(b'', expected, {}, {})

    def test_post_parent_contract_preserves_old_order_failure(self):
        data = report_trace()
        result = report_contract(data, EXPECTED, IDENTITY, True)
        self.assertTrue(result['observation_consistent'], result['checks'])
        self.assertFalse(result['legacy_trace']['checks']['emission_order'])
        self.assertFalse(result['legacy_ownership']['checks']['ordering'])
        self.assertFalse(result['full_acceptance'])
        self.assertFalse(report_contract(data, EXPECTED, IDENTITY, False)['observation_consistent'])
        for version in (0, 1, True):
            self.assertFalse(report_contract(data, dict(EXPECTED, pcm_retired_report_version=version), IDENTITY, True)['observation_consistent'])

    def test_early_export_capture_corruption_owner_and_duplicates_still_fail(self):
        data = report_trace()
        stack = next(r for r in data.splitlines(keepends=True) if b'HOST_STACK_CAPTURE ' in r)
        early = data.replace(stack, b'').replace(b'[AUDIOPCM] EVENT type=0 op=5', stack+b'[AUDIOPCM] EVENT type=0 op=5')
        for bad in (early, data+stack, data.replace(b'parent_retired=1', b'parent_retired=0'),
                    data.replace(b'installation=2', b'installation=3'), data.replace(b'capture_us=1000000', b'capture_us=999999'),
                    data.replace(b'cancel_after=6', b'cancel_after=5'), data.replace(b'stored=1', b'stored=0')):
            self.assertFalse(report_contract(bad, EXPECTED, IDENTITY, True)['observation_consistent'])

    def test_actual_generation_offsets_do_not_move_nominal_expiry_or_prove_latency(self):
        result = source_contract(source_trace(), EXPECTED, 2, 9)
        self.assertTrue(result['observation_consistent'], result['checks'])
        self.assertFalse(result['legacy_origin']['pass'])
        self.assertFalse(result['legacy_origin']['checks']['first_source'])
        self.assertEqual([r['generation_offset_us'] for r in result['bounded_samples']], [1250]*4)
        self.assertEqual(result['runtime']['actual_generation_span_us'], 30000)
        self.assertFalse(result['runtime']['exercised'])
        self.assertFalse(result['runtime']['observation_pass'])
        self.assertFalse(result['full_acceptance'])

    def test_source_identity_nominal_phase_clock_and_deadline_counterexamples(self):
        data = source_trace()
        for a, b in ((b'deadline_us=200000', b'deadline_us=201250'),
                     (b'origin_us=100000', b'origin_us=100001'),
                     (b'source_generation=9', b'source_generation=8'),
                     (b'first_us=101250', b'first_us=101251'),
                     (b'clock_errors=0', b'clock_errors=1'),
                     (b'accepted_us=101260', b'accepted_us=101251'),
                     (b'programmed_us=101280', b'programmed_us=200000')):
            self.assertFalse(source_contract(data.replace(a, b), EXPECTED, 2, 9)['observation_consistent'], (a, b))
        self.assertFalse(source_contract(data, EXPECTED, 3, 9)['observation_consistent'])
        self.assertFalse(source_contract(data, EXPECTED, 2, 8)['observation_consistent'])
        self.assertFalse(source_contract(data+data, EXPECTED, 2, 9)['observation_consistent'])
        self.assertFalse(source_contract(data, dict(EXPECTED, pcm_time_observation_version=True), 2, 9)['observation_consistent'])


if __name__ == '__main__':
    unittest.main()
