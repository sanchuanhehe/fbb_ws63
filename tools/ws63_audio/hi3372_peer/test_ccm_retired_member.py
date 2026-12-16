"""Synthetic CDC1 fault and AP0 fixtures only. No access to a trial, probe or serial device."""
from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import media_evidence as media
import observe_309 as t
import observe_3372 as g


def digest(raw):
    return sha256(raw).hexdigest()


class RetiredSelector(unittest.TestCase):
    def setUp(self):
        from test_ccm_selector_follower import line, row
        from test_iob_control_evidence import Selector
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        root = Path(self.stack.enter_context(TemporaryDirectory())).resolve()
        self.trial = root / t.CCM_DUAL_TRIAL
        self.proof = self.trial/'flash3372'
        self.folder = root / g.CCM_DUAL_ISOLATION.name
        self.observed, self.peer = self.trial/'observed-3372', self.trial/'observe'
        for d in (self.proof, self.observed, self.peer):
            d.mkdir(parents=True)
        self.stack.enter_context(patch.multiple(g, ARTIFACTS=root, CCM_DUAL_ISOLATION=self.folder,
                                                CCM_DUAL_EXIT=(35, 36, 1)))
        self.seal = digest(b'CDC1 host fixture')
        (self.trial/'SHA256SUMS').write_bytes(b'CDC1 host fixture')
        (self.trial/'plan-commit.txt').write_text(g.CCM_DUAL_DEPLOYMENT+'\n')
        self.stack.enter_context(patch.object(media, 'CCM_DUAL_SEAL', self.seal))
        self.probe = self.stack.enter_context(patch.object(g, 'require_free_retired_probe'))
        self.read = self.stack.enter_context(patch.object(g, 'collect_identified_records'))
        self.stack.enter_context(patch.object(g, 'run_debug', side_effect=AssertionError('no probe')))
        self.stack.enter_context(patch.object(g, 'service_install', return_value=g.CCM_SELECTOR_RELEASE))
        self.stack.enter_context(patch.object(g, '_retired_probe_hash', return_value='mock-trace'))
        self.stack.enter_context(patch.object(g, '_handoff_witnesses'))
        self.fault_exit = self.stack.enter_context(patch.object(t, '_check_fault_exit'))
        # Reuse the two existing public selector fixtures and actual parsers.
        c = Selector()
        c.setUp()
        self.blob = c.blob
        self.raw = line([row(0,0,0), row(1,13,1), row(2,10,1,0x8090), row(2,41,32,0x8000)])
        (self.observed/'ccm-selector.bin').write_bytes(c.blob)
        (self.peer/'23121309.uart.bin').write_bytes(self.raw)
        (self.peer/'result.json').write_text('{"reset_boundary":{"offset":0}}')
        self.hashes = {name+'_sha256': digest(b'') for name,_ in g.records_for(g.CCM_SELECTOR_LAYOUT)}
        self.hashes.update(acpu_live_code_info_sha256=digest(b'acpu'), bt_live_code_info_sha256=digest(b'bt'))
        self.hashes['ccm-selector_sha256'] = digest(c.blob)
        (self.observed/'result.json').write_text(json.dumps(dict(self.hashes,
            hi3372_signed_sha256=g.CCM_SELECTOR_SIGNED, snapshot_log_sha256='mock-trace')))
        self.read.return_value = self.hashes
        cm = dict(generation=1, phase_name='disconnected', connected=1, disconnected=1, conn_id=1,
                  disconnect_id=1, unmatched_callbacks=0, disconnect_reason=16)
        model = dict(generation=1, conn=1, connection=1, phase=8, active=False)
        group = dict(model, set=8, host_set=8, creates=1, host_new=1, removes=1, host_gone=1)
        member = dict(model, set=8, handle=162, up=1, down=1, host_linked=1, label=0, host_clear=0, last_reason=16)
        for name, fn, value in [('connection','decode_connection',cm), ('services','decode_services',model),
                                ('configuration','decode_configuration',model), ('source-identity','source_record',model),
                                ('native-group','native_group_record',group), ('native-member','native_member_record',member),
                                ('host-paths','host_path_record',dict(pending=0, retired=0)),
                                ('native-open','native_open_record',dict(model,pending=0,released=0,member_retired=0))]:
            (self.observed/(name+'.bin')).touch()
            self.stack.enter_context(patch.object(g, fn, return_value=value))
        stop = dict(generation=1, stopping=1, linked=1, member=162, global_credit=16, in_flight=0, stopped=0)
        samples = dict(local_stop_exit=dict(stop, observed_us=1, authorized=1),
                       peer_stop_exit=dict(stop, observed_us=2, authorized=0))
        credit = dict(down=dict(order=69, pending=1, credit=15, flags=171),
                      before=dict(order=70, pending=1, credit=15, flags=171),
                      after=dict(order=71, pending=0, credit=16, flags=171))
        ledger = dict(generation=1, valid=1, submitted=36, programmed=36, returned=36, collected=36,
                      free=2, queued=0, inflight=0, done=0, irq=0)
        final = dict(accounted=True, native_retired=True, public_balanced=True, same_source=True,
                     record=dict(submitted=37, dispatch=36, unconfirmed=36, cancelled=1), cancelled_before_dispatch=1)
        self.report = dict(window=self.trial.name, manifest=self.seal, diagnostic_only=True, performance_eligible=False,
                rf_assessed=False, normal_release=False,
                link_setup=dict(record=dict(generation=1,epoch=1,acb=0,iob=1)),
                binding=dict(g_generation=1, g_connection=1, g_handle=162, external_set=8, member_slot=0),
                group_install=c.group, member_auth=dict(c.auth, state=17, first_accepted_queue={}),
                fangge_checks=dict(suite_both_ac1=True, suite_binding=True),
                rx_edge=dict(generation=1,handle=1,ambiguous=False,irq=0),
                member_queue=dict(generation=1,host_prefix=True),
                boundary=dict(complete=True, samples=samples, identity=dict(generation=1,conn=1,member=162,set=8,slot=0)),
                methods=dict(stopped=False,remote_stop=False,closed=False,stop=dict(responses=0),stop_submit_confirmed=False),
                reverse=dict(generation=1,conn=1,phase=5), fault_owners=dict(both_cancelled=True,group_counts=(0,0),list_empty=True,
                    same_member=True,flags=dict(stop=True,cancel=True,invalid=False)),
                controller=dict(fault_remove_receipts=True,host_node_removed=True,
                    raw_remove=dict(outcome='command_complete',status=0,controller_credit=1,returned_set=8)),
                terminal_loss=dict(fault_remove=True,quarantine=True,a4_reconciled=True,disposition='not_exercised'),
                media_completions=dict(accepted=35,raw_total=35,returns=35,applied=34,paired=34,conflict=1,balanced=False),
                credit_tail=dict(consistent=True,order='down_before_event',delta_observed=True,samples=credit),
                loss_tail=dict(checked=1, returned=1, reconciled=True),
                ws63=dict(fault_tx_final=final,TX_LEDGER=[ledger]),
                ws63_retained=dict(SERVICE_CHANNEL_FAULT_RETIRED=[dict(generation='1',native_retired='1',parent_alive='0')]),
                ws63_pools=dict(parent=1,tx_used=0,rx_used=0,credits=2,native_rx=0,
                                txpd=0,buffers=0,queued=0,inflight=0,completed=0,irq=0))
        self.legacy = deepcopy(self.report)
        self.stack.enter_context(patch.object(media,'review',return_value=self.report))
        self.base_exit = self.stack.enter_context(patch.object(g,'check_rx_base_retirement'))
        r = self.report
        r['boundary']['samples']['local_stop_exit']['authorized'] = 0
        r['member_queue']['host_prefix'] = False
        r['controller']['retired'] = False
        r['methods']['ran'] = 0
        r['methods']['stop']['rc'] = 0xffffffff
        r['member_auth'].update(queue_code=0x88,first_accepted_queue=None)
        r['fangge_checks'].update(first_queue_observed=False,member_intervals_observed=False,cm_observed=False,
                                 tx_handoff=False,dispatch_observed=False,member_credit=False,credit_snapshot=False)
        r['terminal_loss'].update(disposition='post_down_local_cancel',local_psn=34)
        r['fangge'] = dict(tx_indices=list(range(35)))
        r['tx_dispatch'] = dict(comparable=True,host=list(range(35)),hci=list(range(35)),
                 returned=list(range(35)),returned_without_a4=[34],first_observation=dict(
                    psn=34,row=True,handle=True,connection=False,down_on_entry=True,
                    down_on_return=True,credit=16,state=0,pending=0))
        r['tx_handoff'] = dict(entered=list(range(34)),returned_ok=list(range(34)),sdk_missing=[34])
        r['media_completions'].update(raw_total=34,returns=34,member_events=34,conflict=0,foreign=2,
            checks=dict(same_member=True,counts=True,first_event=True,clean=True,
                        deltas=True,pending_drained=True,member_returns=False))
        r['loss_tail'].update(checked=0,returned=0,reconciled=False)
        r['credit_tail'].update(order='down_after_event',samples=dict(
            before=dict(order=67,flags=103,returns=33,pending=1,credit=15,row_conn=1,row_state=6),
            after=dict(order=68,flags=103,returns=34,pending=0,credit=16,row_conn=1,row_state=6),
            down=dict(order=69,flags=171,returns=34,pending=0,credit=16,row_conn=65535,row_state=0)))

    def capture(self):
        return g.capture_member_clock_isolation(self.trial, self.proof, self.folder)

    def test_pins_before_hardware(self):
        for seal in (None, media.AC1_SEAL, media.PARENT_IV_SEAL, '1'*64):
            with patch.object(media, 'CCM_DUAL_SEAL', seal), self.assertRaises(ValueError):
                self.capture()
        for pins in (None, (35,36,False), (35,36,0), (35,35,1), (36,36,1), (0,36,1), (35,300,1)):
            with patch.object(g, 'CCM_DUAL_EXIT', pins), self.assertRaises(ValueError):
                self.capture()
        (self.trial/'plan-commit.txt').write_text(g.PARENT_IV_DEPLOYMENT)
        with self.assertRaises(ValueError):
            self.capture()
        self.probe.assert_not_called()
        self.read.assert_not_called()

    def test_one_actual_layout_and_no_reuse(self):
        archives = {a.trial.name:a for a in g._member_archives()}
        current, old = archives[t.CCM_DUAL_TRIAL], archives[t.PARENT_IV_TRIAL]
        self.assertEqual((current.proof,current.release,current.count), (self.proof,g.CCM_SELECTOR_RELEASE,45))
        self.assertEqual((old.release,old.count), (g.MEMBER_AUTH_RELEASE,44))
        with self.assertRaises(ValueError):
            g.capture_member_clock_isolation(self.trial,old.proof,self.folder)
        result = self.capture()
        self.read.assert_called_once_with(self.folder,g.CCM_SELECTOR_LAYOUT,self.proof)
        self.assertEqual(self.fault_exit.call_args.args[-1], t.CCM_DUAL_READBACK)
        self.assertTrue(result['snapshot_verified'])
        self.assertEqual(result['snapshot_objects'],45)
        self.assertFalse(result['normal_release'] or result['same_boot_reuse'])
        self.assertTrue(result['rx_base_retirement'])
        self.assertIn('first_queue_observed',result['failed_checks'])
        self.assertEqual(result['post_down']['last_cancelled_locally'],34)
        self.assertEqual(result['credits']['returns'],34)
        self.base_exit.assert_called_with(self.observed)
        self.assertEqual((result['ccm']['g_mask'],result['ccm']['t_mask']),(255,15))
        self.assertIsNone(result['ccm']['independent_mic'])
        self.assertFalse(result['ccm']['rf_assessed'])
        with self.assertRaises(ValueError):
            self.capture()
        (self.folder/'result.json').write_text('{}')
        with self.assertRaises(ValueError):
            g.check_member_clock_isolation(self.folder)

    def test_changed_loss_credit_or_normal_exit_is_rejected(self):
        r=self.report
        for obj,key,value in ((r,'normal_release',True), (r['link_setup'],'parent_input',{}),
                (r['fangge_checks'],'suite_binding',False), (r['credit_tail']['samples']['after'],'credit',15),
                (r['media_completions'],'returns',35), (r['fault_owners'],'list_empty',False),
                (r['controller'],'retired',True), (r['media_completions'],'foreign',1),
                (r['methods']['stop'],'rc',0), (r['methods'],'ran',1),
                (r['tx_dispatch']['first_observation'],'connection',True),
                (r['tx_handoff'],'entered',list(range(1,35))),
                (r['member_auth'],'queue_code',0), (r['credit_tail'],'order','down_before_event'),
                (r['credit_tail']['samples']['down'],'order',67),
                (r['terminal_loss'],'local_psn',33), (r['member_queue'],'host_prefix',True),
                (r['ws63_pools'],'txpd',1), (r['boundary']['samples']['local_stop_exit'],'authorized',1)):
            with self.subTest(key=key), patch.dict(obj,{key:value}), self.assertRaises(ValueError):
                self.capture()
        self.probe.assert_not_called()
        self.read.assert_not_called()

    def test_selector_owners_and_missing_records(self):
        for raw in (b'', self.raw*2, self.raw.replace(b'epoch=1', b'epoch=2')):
            (self.peer/'23121309.uart.bin').write_bytes(raw)
            with self.assertRaises(ValueError):
                self.capture()
        (self.peer/'23121309.uart.bin').write_bytes(self.raw)
        with patch.dict(self.report['binding'],g_handle=163), self.assertRaises(ValueError):
            self.capture()
        (self.observed/'ccm-selector.bin').write_bytes(bytes(736))
        with self.assertRaises(ValueError):
            self.capture()
        self.read.assert_not_called()

    def test_legacy_parent_window_keeps_its_own_relation_and_counts(self):
        old = self.trial.parent / t.PARENT_IV_TRIAL
        self.trial.rename(old)
        (old/'plan-commit.txt').write_text(g.PARENT_IV_DEPLOYMENT)
        r = self.report
        r.clear()
        r.update(self.legacy)
        r.update(window=old.name)
        r['fangge_checks']['same_parent_input_at_samples'] = True
        r['link_setup'].update(observed_same_relation=True, parent_input={'retired': 1})
        r['media_completions'].update(accepted=88, raw_total=88, returns=88, applied=87, paired=87)
        for index, key in enumerate(('down', 'before', 'after')):
            r['credit_tail']['samples'][key]['order'] = 175 + index
        r['ws63']['TX_LEDGER'][0].update(submitted=98, programmed=98, returned=98, collected=98)
        r['ws63']['fault_tx_final'].update(cancelled_before_dispatch=0)
        r['ws63']['fault_tx_final']['record'].update(submitted=98, dispatch=98, unconfirmed=98, cancelled=0)
        with patch.object(media,'CCM_DUAL_SEAL',None), patch.object(media,'PARENT_IV_SEAL',self.seal):
            out = g.member_clock_exit_evidence(old)
            self.assertNotIn('ccm', out)
            self.assertEqual(out['credits']['accepted'],88)
            self.assertFalse(out['normal_release'])
            self.assertEqual(self.fault_exit.call_args.args[-1], t.PARENT_IV_READBACK)
            r['link_setup']['observed_same_relation'] = False
            with self.assertRaisesRegex(ValueError,'installed-parent retirement'):
                g.member_clock_exit_evidence(old)
        self.probe.assert_not_called()

    def test_no_partial_reuse_or_wrong_image(self):
        with patch.object(g, 'service_install', return_value=g.MEMBER_AUTH_RELEASE), self.assertRaises(ValueError):
            self.capture()
        self.probe.assert_not_called()
        with patch.object(g, 'require_free_retired_probe', side_effect=RuntimeError('busy')), self.assertRaises(RuntimeError):
            self.capture()
        self.assertFalse(self.folder.exists())
        self.read.side_effect = RuntimeError('partial fixture')
        with self.assertRaises(RuntimeError):
            self.capture()
        self.assertTrue(self.folder.is_dir())
        self.assertFalse((self.folder/'isolation.json').exists())
        with self.assertRaises(ValueError):
            self.capture()
        self.read.assert_called_once()
