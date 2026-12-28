"""A is a read-only fixture. Do not depend on a B run for the gate tests."""
from copy import deepcopy
import unittest
from unittest.mock import patch
import boot_ab_identity as identity
import boot_ab_media as m


class Identity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=m.get(m.A/'tasks.json')

    def test_real_309(self):
        self.assertEqual(m.operators(m.A),m.MEDIA)
        extra=identity.review()
        self.assertFalse(extra['initial_point_verified'])
        self.assertTrue(extra['post_stop_identity_verified'])
        self.assertEqual(extra['host_tid'],self.r['host_binding']['tid'])
        self.assertEqual(len(extra['frw_tids']),2)
        self.assertIsNone(extra['wifi_rf_activity'])

    def test_unknown_address_wrong_priority_and_missing_worker(self):
        for case in ('entry','prio','multiple','count','irq','host','new_failure','scope'):
            with self.subTest(case=case):
                r=deepcopy(self.r)
                rom=next(v for v in r['live'] if not v['symbols'])
                frw=next(v for v in r['live'] if v['entry']==identity.FRW_ENTRY)
                if case=='entry': rom['entry']+=2
                if case=='prio': frw['priority']+=1
                if case=='multiple': rom['symbols']=['a','b']
                if case=='count': r['live'].remove(frw)
                if case=='irq': r['irq_after']+=2
                if case=='host': r['host_binding']['tid']+=1
                if case=='new_failure': r['checks']['host_entry_once']=False
                if case=='scope': r['profile']['boot_version']=2
                with self.assertRaises((ValueError,RuntimeError)):
                    identity.workers(r)

    def test_no_setting_changed(self):
        before=m.get(m.BASE/'plan-b.json')
        after=m.template(m.B)
        self.assertNotEqual(before['observer_sha256'], after['observer_sha256'])
        self.assertEqual(before, after|dict(observer_sha256=m.A_OPERATOR))

    def test_no_advance_on_any_release_failure(self):
        for k in ('release','e310_restored','resumed','irq_matches'):
            v=dict(release=True,e310_restored=True,resumed=True,irq_matches=True,point_verified=False)
            v[k]=False
            with self.subTest(key=k),patch.object(m,'ledger',return_value=m.read(m.A/'SHA256SUMS')), \
                 patch.object(m,'tasks',return_value=v),patch.object(identity,'review') as extra:
                with self.assertRaises((ValueError,RuntimeError)):
                    m.retired_a()
                extra.assert_not_called()
