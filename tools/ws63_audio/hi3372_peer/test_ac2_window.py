"""Offline AC2_ORDER profile, boot and replay checks. No hardware calls."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import ac2_window as w
import media_observe as o


class TestAc2Window(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)/'ws63-audio'
        for mod, key in ((o,'ORDER'),(w,'WINDOW'),(w,'SETUP')):
            path = root/getattr(mod,key).name
            path.mkdir(exist_ok=True,parents=True)
            ctx = patch.object(mod,key,path)
            ctx.start()
            self.addCleanup(ctx.stop)
        for name,body in w.operators(o).items():
            (w.SETUP/name).write_bytes(body)
        w.spec().tcl.write_bytes(w.program(o))
        self.plan = w.WINDOW/'plan.json'
        self.initial = w.expected(o)
        self.plan.write_text(json.dumps(self.initial))

    def test_bindings(self):
        self.assertEqual(w.verify_plan(o)['trial'],w.WINDOW.name)
        self.assertEqual(o.profile(w.WINDOW).version,7)
        self.assertEqual(o.static_check(w.WINDOW)['objects'],o.layout(o.MEMBER))
        self.assertEqual(w.t_install(o)['t_result_sha256'],self.initial['prior_t_verified'])
        self.assertEqual(w.install.SERIAL,'23121309')
        self.assertNotEqual(w.spec().full,o.profile(o.MEMBER).full)
        self.assertEqual(o.g_image(w.WINDOW),o.g_image(o.MEMBER))
        self.assertEqual(self.initial['ws63_deployment'],w.install.TRIAL.name)
        self.assertEqual(self.initial['hi3372_original_deployment'],o.MEMBER.name)
        self.assertEqual(self.initial['rf_selection_sha256'],w.FIRST)
        self.assertEqual(self.initial['same_boot_reuse'],False)

    def test_crossed_profiles(self):
        for key,bad in (('retry',1),('vendor_receipt_ac2_order_version',True),('pcm_bytes',323),
                        ('ws63_signed',o.profile(o.MEMBER).signed),('ws63_deployment',o.MEMBER.name),
                        ('prior_t_verified',w.PRIOR_G),('prior_ack','0'*64),('member_events_version',0),
                        ('rf_selection_sha256','1'*64),('pcm_receive_cache_ms',61),('media_stages_version',6)):
            with self.subTest(key=key):
                self.plan.write_text(json.dumps(self.initial|{key:bad}))
                with self.assertRaises(ValueError):
                    w.verify_plan(o)
        for key in ('repeat','channels','trigger_delay_ns','attempts'):
            other=copy.deepcopy(self.initial)
            other['passive_iq_auxiliary'][key]=None
            self.plan.write_text(json.dumps(other))
            with self.assertRaises(ValueError):
                w.verify_plan(o)

    def test_no_new_g_write(self):
        reset=o.stock.isolate_program(o,w.WINDOW)
        self.assertEqual(reset.count(b'hi3372_chip_reset run'),1)
        self.assertNotIn(b'dump_image',reset)
        self.assertNotIn(b'flash write',reset)
        self.assertNotIn(b'mww',reset)
        ops=w.operators(o)
        self.assertEqual(set(ops),{'observe.sh','receiver-once.py'})
        self.assertEqual(ops['observe.sh'].count(b'--operator-login'),1)
        self.assertNotIn(b'g-install',ops['observe.sh'])

    def test_tcl_and_operator_replacement(self):
        with patch.object(w,'CHECK','f'*64):
            with self.assertRaises(ValueError):
                w.t_install(o)
        with patch.object(w,'CHECK',None):
            with self.assertRaises(ValueError):
                w.t_install(o)
        for path in (w.SETUP/'observe.sh',w.SETUP/'receiver-once.py',w.spec().tcl):
            before=path.read_bytes()
            path.write_bytes(before+b'\n')
            with self.assertRaises(ValueError):
                w.verify_plan(o)
            path.write_bytes(before)

    def test_sealed_member_not_live(self):
        for action in ('window','isolate','retired','idle'):
            with self.assertRaises(ValueError):
                o.operation(o.MEMBER,action)
        self.assertEqual(o.plan(o.MEMBER)['plan_sha256'],w.PRIOR_PLAN)
        self.assertNotIn(o.MEMBER.name,o.iq.MEDIA_TRIALS[-1:])
        self.assertEqual(o.iq.MEDIA_TRIALS[-1],w.WINDOW.name)


if __name__=='__main__':
    unittest.main()
