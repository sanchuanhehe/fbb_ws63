"""Host-only gates on PH01's one-window comparison with the closed P0."""
from unittest import TestCase
from unittest.mock import patch
import ft2_phase_window as w


class PhaseCampaign(TestCase):
    def test_no_imported_device_entry(self):
        for action in ('freeze', 'install-g', 'idle', 'window', 'retired', 'retry'):
            with self.subTest(action=action), self.assertRaises(ValueError):
                w.run(action)

    def test_new_owner_and_unchanged_partner(self):
        for op in (w.lane.freeze, w.lane.gate_t, w.lane.paired,
                   w.paired_ops._paired_window, w.retired):
            self.assertEqual(op.__globals__['W'], w.W)
            self.assertIs(op.__globals__['o'], w.o)
        self.assertIs(w.retired.__globals__['paired'], w.paired_ops.paired)
        self.assertIs(w.paired_ops._paired_window.__globals__['base'], w.lane)
        self.assertIs(w.lane.paired.__globals__['expected_t'], w.parent.expected_t)
        self.assertNotIn(w.W, (w.parent.W, w.t.TRIAL))
        t = w.lane.expected_t(dict(t_result_sha256='previous', plan_sha256='bound'))
        self.assertEqual((t['installation'], t['installation_receipt'], t['image']),
                         (w.t.TRIAL.name, 'previous', w.t.RELEASE['signed']))
        self.assertEqual((t['window_seconds'], t['serial'], t['iq_captures']), (60, '23121309', 0))

    def test_comparison_is_one_round_no_radio_or_lead_change(self):
        base = dict(rounds=1, retry=0, opens=1, starts=2, stops=2, releases=1, t_installs=0,
                    iq_captures=0, pcm_bytes=320, nominal_frames=[300,300], receive_first_us=400000,
                    vendor_ft2_profile=dict(w.P0), protection='required', delivery_min_per_mille=999,
                    t_reset_required=True, same_boot_reuse=False, local_dispatch_limit_us=2000, require=['P0'])
        with patch.object(w, 'base_contract', return_value=base):
            plan = w.contract()
        self.assertEqual(plan['source_phase_version'], 1)
        self.assertEqual(plan['phase_positions'], [1,9,250,270,290])
        self.assertEqual(plan['require'][0], 'P0')
        self.assertEqual(base['require'], ['P0'])
        for change in (dict(retry=1), dict(t_installs=1), dict(receive_first_us=390000),
                       dict(protection='optional'), dict(local_dispatch_limit_us=4000),
                       dict(vendor_ft2_profile=w.P0 | dict(flush=2)), dict(same_boot_reuse=True),
                       dict(iq_captures=1), dict(nominal_frames=[300,100])):
            with self.subTest(change=change), patch.object(w, 'base_contract', return_value=base | change), \
                    self.assertRaises(ValueError):
                w.contract()
