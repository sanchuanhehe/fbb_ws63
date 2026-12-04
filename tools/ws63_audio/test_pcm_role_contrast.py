from copy import deepcopy
import unittest

from pcm_role_contrast import compare


def arm(g, t, g_tx, t_tx):
    def board(role, submitted):
        return dict(role=role, counts=dict(public_accepted=submitted, tx_expired=28,
                    formal=141, consumed=140, zero=32, native_queued_expired=2),
                    TX_rejections=[dict(expired=12), dict(expired=14)])

    return dict(role_to_board={'G': g, 'T': t}, images={1: 'g signed', 2: 't signed'},
                client_role=0, capture_seconds=40,
                profiles={'G': 'g profile', 'T': 't profile'},
                boards={g: board('G', g_tx), t: board('T', t_tx)},
                original_quality_pass=False)


class RoleContrast(unittest.TestCase):
    def test_matches_role_and_serial_separately_and_uses_remote_denominator(self):
        forward = arm('301', '305', 600, 605)
        reverse = arm('305', '301', 601, 598)
        result = compare(forward, reverse)
        physical = result['by_physical_board']['301']
        self.assertEqual([(r['role'], r['local_submission_count'], r['remote_submission_count'])
                          for r in physical], [('G', 600, 605), ('T', 598, 601)])
        g_rows = result['by_radio_role']['G']
        self.assertEqual([row['serial'] for row in g_rows], ['301', '305'])
        self.assertEqual(g_rows[0]['local_tx_adapter_expired'], 26)
        self.assertEqual(g_rows[0]['local_tx_native_queued_expired'], 2)
        self.assertEqual(g_rows[0]['local_digital_consumption'], 140)
        self.assertEqual(g_rows[0]['local_formal_receive'], 141)
        self.assertFalse(result['full_acceptance'])
        self.assertFalse(result['captures'][0]['original_quality_pass'])

    def test_rejects_repeated_mapping_and_incompatible_captures(self):
        forward = arm('301', '305', 600, 605)
        reverse = arm('305', '301', 601, 598)
        with self.assertRaises(ValueError):
            compare(forward, forward)
        for key, value in [('images', {1: 'other', 2: 't signed'}), ('client_role', 1),
                           ('capture_seconds', 45), ('profiles', {'G': 'other', 'T': 't profile'})]:
            altered = deepcopy(reverse)
            altered[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                compare(forward, altered)
