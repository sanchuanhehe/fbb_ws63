import hashlib
import json
from pathlib import Path
import struct
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import observe_3372 as o
import observe_309 as follower


class ProtectionWitness(unittest.TestCase):
    def test_only_fixed_retired_directories(self):
        for base in ('', 'reply'):
            for name in ('before-code', 'after-code', 'other'):
                out = o.ARTIFACTS/'hi3372-negotiation-rom-20261217'/base/name
                for stage in ('boot', 'retired'):
                    env = o.debug_environment(out, stage, o.CCM_SELECTOR_LAYOUT)
                    args = out, env, 'idle', 'proc init {} {puts idle; exit 42}'
                    if stage == 'retired' and name != 'other':
                        o._check_boot_prefix(*args)
                    else:
                        with self.assertRaisesRegex(ValueError, 'CCM selector requires'):
                            o._check_boot_prefix(*args)


class MemberHistoryInputs(unittest.TestCase):
    @unittest.skipUnless((o.ARTIFACTS/o.PARENT_IV_TRIAL/'SHA256SUMS').is_file(),
                         'sealed PARENT_IV required')
    def test_parent_input_preserves_fault_exit_and_requires_own_receipt(self):
        self._check_snapshot('PARENT_IV', 88, 0, ['local_stop_exit.authorized'], installed='MEMBER_AUTH')
        trial = o.ARTIFACTS/o.PARENT_IV_TRIAL
        import media_evidence
        report = media_evidence.review(trial)
        for record, name in ((report['fangge_checks'], 'same_parent_input_at_samples'),
                             (report['link_setup'], 'observed_same_relation'),
                             (report['link_setup']['parent_input'], 'retired')):
            with self.subTest(name=name), patch.dict(record, {name: 0}), \
                    patch.object(media_evidence, 'review', return_value=report):
                with self.assertRaisesRegex(ValueError, 'installed-parent retirement'):
                    o.member_clock_exit_evidence(trial)

    @unittest.skipUnless((o.ARTIFACTS/o.AC1_TRIAL/'SHA256SUMS').is_file(),
                         'sealed AC1 required')
    def test_ac1_same_g_install_requires_fresh_exit(self):
        self._check_snapshot('AC1', 88, 0, ['local_stop_exit.authorized'], installed='MEMBER_AUTH')
        trial = o.ARTIFACTS/o.AC1_TRIAL
        import media_evidence
        report = media_evidence.review(trial)
        for name in ('suite_both_ac1', 'suite_binding'):
            with self.subTest(name=name), patch.dict(report['fangge_checks'], {name: False}), \
                    patch.object(media_evidence,'review',return_value=report):
                with self.assertRaisesRegex(ValueError,'protected selection'):
                    o.member_clock_exit_evidence(trial)

    @unittest.skipUnless((o.ARTIFACTS/o.MEMBER_AUTH_TRIAL/'SHA256SUMS').is_file(),
                         'sealed MEMBER_AUTH required')
    def test_auth_exit_keeps_failed_local_stop(self):
        self._check_snapshot('MEMBER_AUTH', 88, 0, ['local_stop_exit.authorized'])
        with self.assertRaisesRegex(ValueError, 'unconfirmed RX_BASE'):
            o.check_rx_base_retirement(o.ARTIFACTS/o.MEMBER_AUTH_TRIAL/'observed-3372')

    @unittest.skipUnless((o.ARTIFACTS/o.MEMBER_HISTORY_TRIAL/'SHA256SUMS').is_file(),
                         'sealed MEMBER_HISTORY required')
    def test_specific_failed_exit_is_not_a_reuse_permit(self):
        self._check_snapshot('MEMBER_HISTORY', 68, 1, ['local_stop_exit.authorized'])

    @unittest.skipUnless((o.ARTIFACTS/o.MEMBER_QUEUE_TRIAL/'SHA256SUMS').is_file(),
                         'sealed MEMBER_QUEUE required')
    def test_two_closed_stop_samples_still_do_not_permit_reuse(self):
        self._check_snapshot('MEMBER_QUEUE', 88, 0, [])

    def _check_snapshot(self, kind, accepted, cancelled, failed, installed=None):
        trial = o.ARTIFACTS/getattr(o,kind+'_TRIAL')
        proof = o.ARTIFACTS/getattr(o,(installed or kind)+'_TRIAL')/'flash3372'
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp).resolve()/'isolation'
            with patch.object(o,kind+'_ISOLATION',out), patch.object(
                    o,'require_free_retired_probe',side_effect=RuntimeError('busy')) as owner:
                with self.assertRaisesRegex(ValueError,'unused isolation'):
                    o.capture_member_clock_isolation(trial,o.ARTIFACTS/o.MEMBER_CLOCK_TRIAL/'flash3372',out)
                owner.assert_not_called()
                with self.assertRaisesRegex(RuntimeError,'busy'):
                    o.capture_member_clock_isolation(trial,proof,out)
                self.assertFalse(out.exists())
                previous = trial/'observed-3372'
                out.mkdir()
                for key,_ in o.records_for(getattr(o,(installed or kind)+'_LAYOUT')):
                    shutil.copyfile(previous/(key+'.bin'),out/(key+'.bin'))
                for witness in previous.glob('*-code-info.bin'):
                    shutil.copyfile(witness,out/witness.name)
                # Offline, change the duration only to exercise the second-snapshot parser.
                text=(previous/'records.log').read_text()
                duration=next(r.split()[4] for r in text.splitlines() if r.startswith('dumped 72 '))
                (out/'records.log').write_text(text.replace(duration,'0.040000s',1))
                state=o.check_member_clock_isolation(out)
                self.assertEqual((state['snapshot_objects'], state['credits']['accepted']),(44,accepted))
                self.assertEqual(state['ws63']['fault_tx']['cancelled'],cancelled)
                self.assertEqual(state['failed_checks'],failed)
                self.assertEqual(state['rx_base_retirement'],not failed)
                self.assertFalse(state['normal_release'] or state['same_boot_reuse'])
                for key in ('member-history','member-remote-features'):
                    path=out/(key+'.bin')
                    raw=path.read_bytes()
                    path.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
                    with self.assertRaises(ValueError):
                        o.check_member_clock_isolation(out)
                    path.write_bytes(raw)


    def test_member_reuse_is_ordered_by_both_images(self):
        plans = [follower.member_clock_plan(), follower.tx_retire_plan(), follower.member_history_plan(),
                 follower.member_queue_plan(), follower.member_auth_plan(), follower.ac1_plan(),
                 follower.parent_iv_plan()]
        for p in plans:
            pair = (p['ws63_signed'],p['ws63_package'])
            o.check_install_pair(p['signed'],pair,p)
            for other in plans:
                if p is other:
                    continue
                with self.assertRaises(ValueError):
                    o.check_install_pair(other['signed'],(other['ws63_signed'],other['ws63_package']),p)
        for k in ('member_history_version','ws63_trial','member_remote_features_version'):
            with self.assertRaises(ValueError):
                o.check_install_pair(p['signed'],pair,{k0:v for k0,v in p.items() if k0!=k})

    def test_suite_requires_original_g_and_fresh_t(self):
        self.check_protected_follower(follower.ac1_plan(), 'check_ac1_predecessor', o.AC1_READBACK)

    def test_parent_input_requires_new_sector_fresh_t_and_unchanged_g(self):
        plan = follower.parent_iv_plan()
        self.check_protected_follower(plan, 'check_parent_iv_predecessor', o.PARENT_IV_READBACK)
        diffs = {k for k,v in plan.items() if follower.ac1_plan().get(k) != v}
        self.assertEqual(diffs, {'ws63_trial','ws63_deployment','prior_window','vendor_parent_iv_version',
                                'ws63_signed','ws63_package','ws63_elf','ws63_source_revision',
                                'readback_309_expected','restore_309','ws63_flash_range','iv_scope'})
        for key,value in (('vendor_parent_iv_version',True),('ws63_flash_range',[0x230000,0x3c5000]),
                          ('restore_309',o.AC1_READBACK),('ws63_signed',o.FANGGE_VENDOR_AC1_PAIR[0]),
                          ('receive_first_us',0)):
            with self.assertRaises(ValueError):
                follower.check_parent_iv_plan(dict(plan, **{key:value}))

    def check_protected_follower(self, plan, verifier, digest):
        trial = o.ARTIFACTS/plan['ws63_trial']
        proof = o.ARTIFACTS/o.MEMBER_AUTH_TRIAL/'flash3372'
        pair = o.MEMBER_WINDOWS[trial.name].pair
        self.assertTrue(o.media_pair_matches(o.MEMBER_AUTH_SIGNED, pair))
        self.assertFalse(o.media_pair_matches(o.MEMBER_QUEUE_SIGNED, pair))
        identity = dict(image=pair[0], package_sha256=pair[1], readback_sha256=digest)
        with patch.object(o, 'verified_announcer', return_value=identity), patch.object(
                o, verifier) as verify:
            o.check_refresh_deployment(trial, plan, identity, proof, trial)
            verify.assert_called_once_with()
            for wrong, dep, image in ((trial/'flash3372',trial,identity),
                                     (proof,proof.parent,identity),
                                     (proof,trial,dict(identity, readback_sha256=o.RX_EDGE_READBACK))):
                with self.assertRaises(ValueError):
                    o.check_refresh_deployment(trial,plan,image,wrong,dep)
            for key,value in (('retry',1), ('vendor_ac1_version',True), ('rf_samples',1),
                              ('hi3372_trial',trial.name), ('ws63_reused',True),
                              ('restore_309',o.AC1_READBACK), ('nominal_frames',100)):
                with self.assertRaises(ValueError):
                    o.check_refresh_deployment(trial, dict(plan, **{key:value}), identity, proof, trial)

    def test_member_queue_dual_install_and_plan(self):
        self.check_dual_install(follower.member_queue_plan(), o.MEMBER_HISTORY_TRIAL, 'check_member_queue_predecessor')
        self.check_dual_install(follower.member_auth_plan(), o.MEMBER_QUEUE_TRIAL, 'check_member_auth_predecessor')

    def check_dual_install(self, plan, previous, check):
        trial = o.ARTIFACTS / plan['ws63_trial']
        identity = dict(image=plan['ws63_signed'], package_sha256=plan['ws63_package'],
                        readback_sha256=o.RX_EDGE_READBACK)
        proof = trial/'flash3372'
        old = o.ARTIFACTS/previous
        with patch.object(o, 'verified_announcer', return_value=identity), patch.object(
                o, check) as verify:
            o.check_refresh_deployment(trial,plan,identity,proof,trial)
            verify.assert_called_once_with()
            for folder, gproof, deployment, d in ((trial, old/'flash3372', trial, identity),
                    (old, proof, old, identity), (trial,proof,old,identity),
                    (trial,proof,trial,dict(identity,readback_sha256=o.TX_RETIRE_READBACK))):
                with self.assertRaises(ValueError):
                    o.check_refresh_deployment(folder,plan,d,gproof,deployment)
            for k in ('vendor_rxpd_window_version','member_queue_version','member_auth_version'):
                with self.assertRaises(ValueError):
                    o.check_refresh_deployment(trial,dict(plan,**{k: True}),identity,proof,trial)
            verify.assert_called_once_with()

    def test_idle_history_and_exact_cm_sentinels(self):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            for name,_ in o.records_for(o.MEMBER_HISTORY_LAYOUT):
                (d/(name+'.bin')).write_bytes(bytes(7400 if name=='member-history' else 1))
            cm = d/'member-remote-features.bin'
            initial = struct.pack('<6I',0x31464d43,1,64,0,0xffffffff,0xffffffff)+bytes(40)
            for raw in (bytes(64),initial[:20]+bytes(44),initial[:-1]+b'x',initial[:-1]):
                cm.write_bytes(raw)
                with self.assertRaisesRegex(ValueError,'CM record'):
                    o.check_idle_records(d,o.MEMBER_HISTORY_LAYOUT)
            cm.write_bytes(initial)
            o.check_idle_records(d,o.MEMBER_HISTORY_LAYOUT)
            (d/'member-history.bin').write_bytes(bytes(7399)+b'x')
            with self.assertRaisesRegex(ValueError,'member-history'):
                o.check_idle_records(d,o.MEMBER_HISTORY_LAYOUT)
            o.check_idle_records(d,o.MEMBER_CLOCK_LAYOUT)
            for size in (7400, 7791, 7793):
                (d/'member-history.bin').write_bytes(bytes(size))
                with self.assertRaisesRegex(ValueError, 'member-history'):
                    o.check_idle_records(d,o.MEMBER_QUEUE_LAYOUT)
            (d/'member-history.bin').write_bytes(bytes(7792))
            o.check_idle_records(d,o.MEMBER_QUEUE_LAYOUT)
            with self.assertRaisesRegex(ValueError, 'member-history'):
                o.check_idle_records(d,o.MEMBER_HISTORY_LAYOUT)
            with self.assertRaisesRegex(ValueError, 'member-history'):
                o.check_idle_records(d,o.MEMBER_AUTH_LAYOUT)
            (d/'member-history.bin').write_bytes(bytes(7800))
            o.check_idle_records(d,o.MEMBER_AUTH_LAYOUT)
            with self.assertRaisesRegex(ValueError, 'member-history'):
                o.check_idle_records(d,o.MEMBER_QUEUE_LAYOUT)


@unittest.skipUnless((o.ARTIFACTS/o.MEMBER_CLOCK_TRIAL/'SHA256SUMS').is_file(), 'sealed MEMBER_CLOCK archive required')
class MemberClockIsolation(unittest.TestCase):
    trial = o.ARTIFACTS/o.MEMBER_CLOCK_TRIAL
    prior = trial/'observed-3372'

    def test_member_read_never_boots_or_overwrites_and_requires_free_probe(self):
        proof = self.trial/'flash3372'
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, 'run_debug', side_effect=AssertionError('offline')):
            out = Path(tmp).resolve()/'snapshot'
            with patch.object(o,'MEMBER_CLOCK_ISOLATION',out), patch.object(
                    o,'require_free_retired_probe',side_effect=RuntimeError('busy')) as check:
                with self.assertRaisesRegex(ValueError,'unused isolation'):
                    o.capture_member_clock_isolation(self.trial,self.prior,out)
                check.assert_not_called()
                with self.assertRaisesRegex(RuntimeError,'busy'):
                    o.capture_member_clock_isolation(self.trial,proof,out)
                self.assertFalse(out.exists())
                check.assert_called_once_with()
                check.side_effect = None
                with patch.object(o,'collect_identified_records',return_value={'n':42}) as collect, patch.object(
                        o,'check_member_clock_isolation',return_value={'snapshot_verified':True}) as validate:
                    report = o.capture_member_clock_isolation(self.trial,proof,out)
                    collect.assert_called_once_with(out,o.MEMBER_CLOCK_LAYOUT,proof)
                    validate.assert_called_once_with(out)
                    self.assertEqual(report,json.loads((out/'isolation.json').read_text()))
                    with self.assertRaisesRegex(ValueError,'unused isolation'):
                        o.capture_member_clock_isolation(self.trial,proof,out)
                    self.assertEqual(1,collect.call_count)

    def test_late_disconnect_keeps_the_old_failure(self):
        with self.assertRaisesRegex(ValueError, 'unconfirmed RX_BASE'):
            o.check_rx_base_retirement(self.prior)
        with patch.object(o, 'run_debug', side_effect=AssertionError('offline only')):
            result = o.member_clock_exit_evidence(self.trial)
        self.assertEqual(result['failed_checks'], ['local_stop_exit.authorized'])
        self.assertEqual(result, json.loads(json.dumps(result)))
        for key in ('rx_base_retirement','normal_release','same_boot_reuse','snapshot_verified'):
            self.assertIs(result[key], False)
        cm, member, credits, ws63 = (result[k] for k in ('connection','member','credits','ws63'))
        self.assertEqual((cm['local_stop_exit']['authorized'], cm['peer_stop_exit']['authorized'],
                          cm['sample_gap_us'], cm['disconnected']), (1,0,11171,True))
        self.assertEqual((member['group_phase'], member['identity']['member'], member['remove']['returned_set']),
                         (8,0xa2,8))
        self.assertTrue(member['owners']['both_cancelled'] and member['quarantine'])
        self.assertFalse(member['paths_retired'] or member['host_clear'])
        self.assertEqual((credits['accepted'], credits['applied'], credits['late']['returned'],
                          credits['samples']['after']['credit']), (88,87,1,16))
        self.assertTrue(credits['a4_reconciled'])
        self.assertFalse(credits['live_balanced'] or ws63['parent_alive'])
        self.assertEqual((ws63['fault_tx']['unconfirmed'], ws63['ledger']['free']), (99,2))
        self.assertIn('peer_stop_submission', result['unknown'])
        self.assertIn('per_packet_air_outcome', result['unknown'])
        json.dumps(result)

    def test_only_the_sealed_window_and_late_disconnect_match(self):
        import media_evidence
        with self.assertRaisesRegex(ValueError,'sealed MEMBER_CLOCK'):
            o.member_clock_exit_evidence(o.ARTIFACTS/o.IV_LAST_TRIAL)
        for module, name in ((o,'MEMBER_CLOCK_DEPLOYMENT'),(media_evidence,'MEMBER_CLOCK_SEAL')):
            with patch.object(module, name, '0'*64), self.assertRaisesRegex(ValueError, 'sealed MEMBER_CLOCK'):
                o.member_clock_exit_evidence(self.trial)
        report = media_evidence.review(self.trial)
        samples = report['boundary']['samples']
        with patch.object(media_evidence, 'review', return_value=report):
            for row, key, wrong in ((samples['local_stop_exit'],'authorized',0),
                                    (samples['peer_stop_exit'],'authorized',1),
                                    (samples['peer_stop_exit'],'in_flight',1),
                                    (samples['peer_stop_exit'],'observed_us',samples['local_stop_exit']['observed_us']),
                                    (report,'normal_release',True),
                                    (report['fault_owners'],'both_cancelled',False),
                                    (report['controller']['raw_remove'],'returned_set',9),
                                    (report['credit_tail']['samples']['after'],'pending',1),
                                    (report['loss_tail'],'returned',0),
                                    (report['ws63']['fault_tx_final'],'public_balanced',False),
                                    (report['ws63_pools'],'credits',1)):
                with self.subTest(key=key, wrong=wrong), patch.dict(row,{key:wrong}), self.assertRaises(ValueError):
                    o.member_clock_exit_evidence(self.trial)

    def test_separate_snapshot_requires_identified_unmodified_objects_and_own_log(self):
        with self.assertRaisesRegex(ValueError,'pre-boot folder'):
            o.check_member_clock_isolation(self.prior)
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, 'run_debug', side_effect=AssertionError('offline')):
            folder = Path(tmp).resolve()
            for key,_ in o.records_for(o.MEMBER_CLOCK_LAYOUT):
                shutil.copyfile(self.prior/(key+'.bin'),folder/(key+'.bin'))
            for witness in self.prior.glob('*-code-info.bin'):
                shutil.copyfile(witness,folder/witness.name)
            log = folder/'records.log'
            archived = (self.prior/log.name).read_text()
            # Simulate a second passive capture with a different first dump duration.
            fresh = archived.replace('dumped 72 bytes in 0.023050s', 'dumped 72 bytes in 0.023051s', 1)
            with patch.object(o, 'MEMBER_CLOCK_ISOLATION',folder):
                for bad in (archived, archived+'extra line\n', fresh.replace(o.PROBE,o.PROBE+'0'),
                            fresh.replace('allrunning 1','allrunning 0'),
                            fresh+'AFTER=failed\n', fresh.replace('PEER_STAGE_OK=retired','PEER_STAGE_OK=boot'),
                            fresh.replace('dumped 72 bytes','dumped 73 bytes',1)):
                    log.write_text(bad)
                    with self.assertRaisesRegex(ValueError, 'pre-boot probe'):
                        o.check_member_clock_isolation(folder)
                log.write_text(fresh)
                result = o.check_member_clock_isolation(folder)
                self.assertEqual((result['snapshot_verified'], result['snapshot_objects']), (True,42))
                self.assertEqual(result, json.loads(json.dumps(result)))
                self.assertFalse(result['same_boot_reuse'] or result['normal_release'] or result['rx_base_retirement'])
                for name in ('bt-expected-code-info.bin','acpu-live-code-info.bin','member-rate.bin','owner-stop.bin'):
                    target = folder/name
                    original = target.read_bytes()
                    target.write_bytes(bytes([original[0]^1])+original[1:])
                    with self.subTest(name=name), self.assertRaises(ValueError):
                        o.check_member_clock_isolation(folder)
                    target.write_bytes(original)
                target = folder/'member-samples.bin'
                target.unlink()
                with self.assertRaisesRegex(ValueError, 'missing or shared'):
                    o.check_member_clock_isolation(folder)
                target.symlink_to(self.prior/target.name)
                with self.assertRaisesRegex(ValueError, 'missing or shared'):
                    o.check_member_clock_isolation(folder)


class TxRetireWindow(unittest.TestCase):
    @unittest.skipUnless((o.ARTIFACTS/o.TX_RETIRE_TRIAL/'SHA256SUMS').is_file(), 'sealed T archive required')
    def test_installed_g_is_same_but_last_fault_is_not_interchangeable(self):
        root = o.ARTIFACTS/o.TX_RETIRE_TRIAL
        proof = o.ARTIFACTS/o.MEMBER_CLOCK_TRIAL/'flash3372'
        with patch.object(o,'run_debug',side_effect=AssertionError('offline only')):
            with self.assertRaisesRegex(ValueError,'unconfirmed RX_BASE'):
                o.check_rx_base_retirement(root/'observed-3372')
            state = o.member_clock_exit_evidence(root)
            self.assertEqual(state['failed_checks'],['local_stop_exit.authorized'])
            self.assertEqual(state['connection']['sample_gap_us'],11292)
            self.assertEqual(state['ws63']['fault_tx']['unconfirmed'],98)
            self.assertFalse(any(state[k] for k in ('snapshot_verified','normal_release','same_boot_reuse')))
            with patch.object(o,'TX_RETIRE_DEPLOYMENT',o.MEMBER_CLOCK_DEPLOYMENT), self.assertRaises(ValueError):
                o.member_clock_exit_evidence(root)
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp).resolve()/'isolation'
                with patch.object(o,'TX_RETIRE_ISOLATION',out), patch.object(
                        o,'require_free_retired_probe',side_effect=RuntimeError('busy')) as owner:
                    for trial, installation in ((root,root/'flash3372'), (proof.parent,proof)):
                        with self.assertRaisesRegex(ValueError,'unused isolation'):
                            o.capture_member_clock_isolation(trial,installation,out)
                    owner.assert_not_called()
                    with self.assertRaisesRegex(RuntimeError,'busy'):
                        o.capture_member_clock_isolation(root,proof,out)
                    owner.assert_called_once_with()
                    self.assertFalse(out.exists())

    def test_t_only_window_retains_original_member_clock_layout_and_boot(self):
        plan = follower.tx_retire_plan()
        pair = o.FANGGE_VENDOR_TX_RETIRE_PAIR
        image = o.MEMBER_CLOCK_SIGNED
        trial = o.ARTIFACTS/o.TX_RETIRE_TRIAL
        self.assertTrue(o.media_pair_matches(image,pair))
        self.assertFalse(o.media_pair_matches(o.GROUP_INSTALL_SIGNED,pair))
        self.assertEqual(o.check_live_tcl(trial/'observed-3372')['flags'],'member-clock-1')
        o.check_install_pair(image,pair,plan)
        for bad_image,bad_pair,bad_plan in ((image,pair,follower.member_clock_plan()),
                (o.GROUP_INSTALL_SIGNED,pair,plan), (image,o.FANGGE_VENDOR_IV_LAST_PAIR,plan),
                (image,pair,plan | dict(vendor_tx_retire_version=True))):
            with self.assertRaises(ValueError):
                o.check_install_pair(bad_image,bad_pair,bad_plan)
        with tempfile.TemporaryDirectory() as tmp, patch.object(o,'ARTIFACTS',Path(tmp).resolve()):
            root=o.ARTIFACTS/o.TX_RETIRE_TRIAL
            root.mkdir()
            (root/'plan.json').write_text(json.dumps(plan))
            proof=o.ARTIFACTS/o.MEMBER_CLOCK_TRIAL/'flash3372'
            self.assertEqual(o.service_deployment(root,proof,False,image),proof.parent)
            for wrong,boot in ((root/'flash3372',False),(proof,True),(o.ARTIFACTS/o.GROUP_INSTALL_TRIAL/'flash3372',False)):
                with self.assertRaises(ValueError):
                    o.service_deployment(root,wrong,boot,image)
            identity=dict(image=pair[0],package_sha256=pair[1],readback_sha256=o.TX_RETIRE_READBACK)
            with patch.object(o,'check_tx_retire_predecessor') as check, patch.object(
                    o,'verified_announcer',return_value=identity):
                o.check_refresh_deployment(root,plan,identity,proof,root)
                check.assert_called_once_with()
                for path,dep in ((root/'flash3372',root),(proof,proof.parent)):
                    with self.assertRaises(ValueError):
                        o.check_refresh_deployment(root,plan,identity,path,dep)
                with self.assertRaises(ValueError):
                    o.check_refresh_deployment(root,plan,dict(identity,readback_sha256=o.IV_LAST_READBACK),proof,root)
                (root/'first-boot').mkdir()
                with self.assertRaises(ValueError):
                    o.check_refresh_deployment(root,plan,identity,proof,root)

    @unittest.skipUnless((o.MEMBER_CLOCK_ISOLATION/'SHA256SUMS').is_file(), 'sealed isolation required')
    def test_sealed_isolation_is_not_normal_release(self):
        state=o.check_tx_retire_predecessor()
        self.assertFalse(state['normal_release'] or state['same_boot_reuse'])
        self.assertTrue(state['snapshot_verified'])
        with patch.object(o,'check_member_clock_isolation',return_value=state | dict(same_boot_reuse=True)):
            with self.assertRaisesRegex(ValueError,'isolation state'):
                o.check_tx_retire_predecessor()


class HostCancellationWindow(unittest.TestCase):
    def test_member_clock_requires_new_group_profile_and_original_iv_last_follower(self):
        p=follower.member_clock_plan()
        root=o.ARTIFACTS/o.MEMBER_CLOCK_TRIAL
        image=o.MEMBER_CLOCK_SIGNED
        pair=o.FANGGE_VENDOR_IV_LAST_PAIR
        self.assertTrue(o.media_pair_matches(image,pair))
        self.assertFalse(o.media_pair_matches(image,o.FANGGE_VENDOR_LINK_CHECK_PAIR))
        self.assertEqual(o.MEMBER_CLOCK_RELEASE.predecessor,o.GROUP_INSTALL_RELEASE.full)
        self.assertEqual(o.MEMBER_CLOCK_RELEASE.span,o.GROUP_INSTALL_RELEASE.span)
        self.assertEqual(o.check_live_tcl(root/'observed-3372')['flags'],'member-clock-1')
        o.check_install_pair(image,pair,p)
        for wrong,candidate in ((o.GROUP_INSTALL_SIGNED,p),(image,follower.iv_last_plan())):
            with self.assertRaises(ValueError):
                o.check_install_pair(wrong,pair,candidate)
        for k in p:
            with self.subTest(field=k),self.assertRaises(ValueError):
                o.check_install_pair(image,pair,{**p,k:0 if p[k] is None else None})
        identity=dict(image=pair[0],package_sha256=pair[1],readback_sha256=o.IV_LAST_READBACK)
        with patch.object(o,'check_member_clock_predecessor') as check, \
             patch.object(o,'verified_announcer',return_value=identity):
            o.check_refresh_deployment(root,p,identity,root/'flash3372',root)
            check.assert_called_once_with()
            for proof,dep in ((o.ARTIFACTS/o.GROUP_INSTALL_TRIAL/'flash3372',root),
                              (root/'flash3372',o.ARTIFACTS/o.IV_LAST_TRIAL)):
                with self.assertRaises(ValueError):
                    o.check_refresh_deployment(root,p,identity,proof,dep)
        for image in (o.MEMBER_CLOCK_SIGNED,o.GROUP_INSTALL_SIGNED):
            with self.assertRaises(ValueError):
                o.service_deployment(root,o.ARTIFACTS/o.GROUP_INSTALL_TRIAL/'flash3372',True,image)

    def test_retired_clock_is_opt_in_and_cannot_start_a_session(self):
        with patch.dict(o.os.environ,{'PEER_RETIRED_CLOCK':'1'}):
            env=o.debug_environment(Path('.'),'retired',o.GROUP_INSTALL_LAYOUT)
            self.assertNotIn('PEER_RETIRED_CLOCK',env)
            for options in ({'bcpu_status_window':True},{'live_map_boot':True}):
                with self.assertRaises(ValueError):
                    o.debug_environment(Path('.'),'retired-clock',o.GROUP_INSTALL_LAYOUT,**options)
            with self.assertRaises(ValueError):
                o.debug_environment(Path('.'),'retired-clock',o.HOST_CANCEL_LAYOUT)
            env=o.debug_environment(Path('.'),'retired-clock',o.GROUP_INSTALL_LAYOUT)
            self.assertEqual((env['PEER_STAGE'],env['PEER_RETIRED_CLOCK']),('retired','1'))
        with self.assertRaises(ValueError):
            o.capture_retired_clock(o.ARTIFACTS/o.LINK_CHECK_TRIAL,
                                    o.ARTIFACTS/o.GROUP_INSTALL_TRIAL/'flash3372',o.ARTIFACTS/'wrong')

    def test_retired_clock_does_not_certify_active_frequency(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            def pair(first=33562,second=33562,valid=1,magic=0xdeaddead):
                for i,hz in enumerate([first,second]):
                    (out/f'clock-shared-{i}.bin').write_bytes(struct.pack('<IIB',magic,hz,valid))
                    (out/f'clock-local-{i}.bin').write_bytes(struct.pack('<I',3200000))
                    (out/f'clock-cache-{i}.bin').write_bytes(struct.pack('<I',32768))
                result=o.read_retired_clock(out)
                self.assertIsNone(result['during_stream_hz'])
                self.assertIsNone(result['fresh'])
                self.assertEqual(result['reads'][0]['local_getter_hz'],32000)
                return result['published_hz']
            self.assertEqual(pair(),33562)
            for kw in (dict(first=1),dict(valid=0),dict(valid=2),dict(magic=0),dict(first=0,second=0)):
                self.assertIsNone(pair(**kw))
            (out/'clock-cache-1.bin').write_bytes(bytes(3))
            with self.assertRaises(struct.error):
                o.read_retired_clock(out)

    def test_iv_last_is_one_new_follower_against_the_last_failed_pair(self):
        a,b=follower.link_plan(),follower.iv_last_plan()
        changed={key for key in a.keys()|b.keys() if a.get(key)!=b.get(key)}
        self.assertEqual(changed,{'ws63_trial','ws63_deployment','ws63_signed','ws63_package','ws63_elf',
                                  'ws63_source_revision','readback_309_expected','restore_309','prior_window',
                                  'vendor_iv_last_version'})
        self.assertEqual((b['restore_309'],b['prior_window']),(a['readback_309_expected'],a['ws63_trial']))
        trial=o.ARTIFACTS/follower.IV_LAST_TRIAL
        pair=o.FANGGE_VENDOR_IV_LAST_PAIR
        self.assertEqual(o.check_live_tcl(trial/'observed-3372')['flags'],'group-install-1')
        self.assertTrue(o.media_pair_matches(o.GROUP_INSTALL_SIGNED,pair))
        o.check_install_pair(o.GROUP_INSTALL_SIGNED,pair,b)
        for key,value in [('receive_first_us',0),('rounds',2),('rf_samples',1),('vendor_iv_last_version',True),
                          ('retry',1),('ws63_elf',a['ws63_elf']),('prior_window',o.GROUP_INSTALL_TRIAL),
                          ('restore_309',a['restore_309']),('vendor_link_check_version',0),('pcm_bytes',323)]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                o.check_install_pair(o.GROUP_INSTALL_SIGNED,pair,dict(b,**{key:value}))
        for wrong,plan in ((pair,a),(o.FANGGE_VENDOR_LINK_CHECK_PAIR,b)):
            with self.assertRaises(ValueError):
                o.check_install_pair(o.GROUP_INSTALL_SIGNED,wrong,plan)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_CANCEL_SIGNED,pair,b)
        with self.assertRaises(ValueError):
            o.service_deployment(trial,trial/'flash3372',True,o.GROUP_INSTALL_SIGNED)

    @unittest.skipUnless((o.ARTIFACTS/o.LINK_CHECK_TRIAL/'SHA256SUMS').is_file(),
                         'requires archived LINK_CHECK deployment')
    def test_iv_last_predecessor_is_the_full_link_readback_after_cleanup(self):
        old=follower.iv_last_predecessor()
        self.assertEqual(len(old),follower.LINK_CHECK_END-0x230000)
        self.assertEqual(hashlib.sha256(old).hexdigest(),follower.LINK_CHECK_READBACK)

    def test_link_check_keeps_the_existing_group_image_and_changes_only_the_follower(self):
        plan = follower.link_plan()
        trial = o.ARTIFACTS/follower.LINK_CHECK_TRIAL
        pair = o.FANGGE_VENDOR_LINK_CHECK_PAIR
        o.check_install_pair(o.GROUP_INSTALL_SIGNED,pair,plan)
        self.assertTrue(o.media_pair_matches(o.GROUP_INSTALL_SIGNED,pair))
        self.assertEqual(o.check_live_tcl(trial/'observed-3372')['flags'],'group-install-1')
        for k,v in [('ws63_flash_range',[0x230000,0x3c4000]),('hi3372_reused',1),
                    ('ws63_reused',True),('hi3372_trial',trial.name),('retry',1),
                    ('rounds',2),('nominal_frames',100),('rf_samples',1),
                    ('vendor_link_check_version',False),('ws63_signed',o.FANGGE_VENDOR_INSTALL_CHECK_PAIR[0])]:
            with self.subTest(field=k), self.assertRaises(ValueError):
                o.check_install_pair(o.GROUP_INSTALL_SIGNED,pair,dict(plan,**{k:v}))
        for signed,other in ((o.GROUP_INSTALL_SIGNED,o.FANGGE_VENDOR_INSTALL_CHECK_PAIR),
                             (o.HOST_CANCEL_SIGNED,pair),(o.HOST_DISPATCH_SIGNED,pair)):
            with self.assertRaises(ValueError):
                o.check_install_pair(signed,other,plan)
        self.assertFalse(o.media_pair_matches(o.HOST_CANCEL_SIGNED,pair))
        with self.assertRaises(ValueError):
            o.check_install_pair(o.GROUP_INSTALL_SIGNED,pair,follower.group_install_plan())
        with self.assertRaises(ValueError):
            o.service_deployment(trial,trial/'flash3372',True,o.GROUP_INSTALL_SIGNED)

    @unittest.skipUnless((o.ARTIFACTS/o.GROUP_INSTALL_TRIAL/'SHA256SUMS').is_file(),
                         'requires archived GROUP_INSTALL deployment')
    def test_full_new_read_includes_the_historical_extra_sector(self):
        old=follower.link_predecessor()
        self.assertEqual(len(old),0x195000)
        self.assertEqual(hashlib.sha256(old).hexdigest(),follower.LINK_CHECK_PREIMAGE)
        self.assertEqual(hashlib.sha256(old[:-4096]).hexdigest(),o.INSTALL_CHECK_READBACK)
        self.assertNotEqual(old[-4096:],b'\xff'*4096)

    def test_group_install_has_a_single_normal_boot_and_four_bounded_points(self):
        trial = o.ARTIFACTS/o.GROUP_INSTALL_TRIAL
        plan = follower.group_install_plan()
        pair = o.FANGGE_VENDOR_INSTALL_CHECK_PAIR
        o.check_install_pair(o.GROUP_INSTALL_SIGNED, pair, plan)
        boot = o.check_live_tcl(trial/'observed-3372')
        self.assertEqual((boot['flags'],boot['signed']), ('group-install-1',o.GROUP_INSTALL_SIGNED))
        self.assertEqual(len(o.records_for(o.GROUP_INSTALL_LAYOUT)), 40)
        for key,value in [('retry',1),('rounds',True),('rf_samples',1),('bcpu_status_window',True),
                          ('receive_first_us',0),('ws63_trial',o.HOST_CANCEL_TRIAL),('pcm_bytes',323),
                          ('flash_range',[0x2d000,0x153000]),('group_install_version',True),
                          ('g_source_revision','unconfirmed'),('prior_window',o.INSTALL_CHECK_TRIAL)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                o.check_install_pair(o.GROUP_INSTALL_SIGNED, pair, dict(plan,**{key:value}))
        for candidate,other in ((o.HOST_CANCEL_SIGNED,pair),
                                (o.GROUP_INSTALL_SIGNED,o.FANGGE_VENDOR_MEDIA_B2_MAP_PAIR)):
            with self.assertRaises(ValueError):
                o.check_install_pair(candidate, other, plan)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.GROUP_INSTALL_SIGNED, pair, follower.host_cancel_plan())

    def test_exact_images_and_non_intrusive_boot(self):
        trial = o.ARTIFACTS/o.HOST_CANCEL_TRIAL
        plan = follower.host_cancel_plan()
        pair = o.FANGGE_VENDOR_INSTALL_CHECK_PAIR
        o.check_install_pair(o.HOST_CANCEL_SIGNED, pair, plan)
        gate = o.check_live_tcl(trial/'observed-3372')
        self.assertEqual((gate['flags'],gate['signed']), ('host-cancel-1',o.HOST_CANCEL_SIGNED))
        with self.assertRaises(ValueError):
            o.check_live_tcl(trial/'stale')
        for key,value in [('retry',1),('rounds',True),('rf_samples',1),('bcpu_status_window',True),
                          ('receive_first_us',0),('ws63_trial',o.INSTALL_CHECK_TRIAL),
                          ('live_map_version',1),('host_cancel_version',False),('pcm_bytes',323)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_CANCEL_SIGNED,pair,dict(plan,**{key:value}))
        for candidate, other in [(o.HOST_DISPATCH_SIGNED,pair),
                                 (o.HOST_CANCEL_SIGNED,o.FANGGE_VENDOR_MEDIA_B2_MAP_PAIR)]:
            with self.assertRaises(ValueError):
                o.check_install_pair(candidate,other,plan)

    @unittest.skipUnless((o.ARTIFACTS/'hi3372-terminal-host-preflight-20261213/current/result.json').is_file(),
                         'local parked snapshot unavailable')
    def test_quarantine_is_separate_from_successful_retirement(self):
        import rx_reject
        o.check_cancel_predecessor()
        previous = rx_reject.review()
        previous['ws63_pools']['credits'] = 1
        with patch.object(rx_reject, 'review', return_value=previous), self.assertRaises(ValueError):
            o.check_cancel_predecessor()
        previous['ws63_pools']['credits'] = 2
        previous['normal_release'] = True
        with patch.object(rx_reject, 'review', return_value=previous), self.assertRaises(ValueError):
            o.check_cancel_predecessor()


class DispatchPredecessor(unittest.TestCase):
    @unittest.skipUnless((o.ARTIFACTS/o.TX_DISPATCH_TRIAL/'observed-3372/result.json').is_file(),
                         'local TX_DISPATCH recording unavailable')
    def test_history_reuses_exact_fault_release_and_snapshot(self):
        previous = o.ARTIFACTS / o.TX_DISPATCH_TRIAL
        with tempfile.TemporaryDirectory() as temp, patch.object(o, 'ARTIFACTS', Path(temp)):
            origin = o.ARTIFACTS/o.TX_DISPATCH_TRIAL
            origin.symlink_to(previous, target_is_directory=True)
            trial = o.ARTIFACTS/o.RX_HISTORY_TRIAL
            folder, proof = trial/'preflight3372', origin/'flash3372'
            shutil.copytree(previous/'observed-3372', folder)
            o.check_history_predecessor(trial, proof)
            with self.assertRaises(ValueError):
                o.check_history_predecessor(trial, trial/'flash3372')
            for name in ('owner-stop','native-group','native-member','media-clock',
                         'acpu-live-code-info','bt-live-code-info'):
                path = folder/(name+'.bin')
                before = path.read_bytes()
                path.write_bytes(bytes([before[0]^1])+before[1:])
                with self.subTest(name=name), self.assertRaises(ValueError):
                    o.check_history_predecessor(trial, proof)
                path.write_bytes(before)

    @unittest.skipUnless((o.ARTIFACTS/o.RX_LEAD_TRIAL/'observed-3372/result.json').is_file(),
                         'local RX_LEAD recording unavailable')
    def test_sealed_fault_replay_rejects_changed_owners_and_code(self):
        # Only copied evidence in a temporary directory. No probe or live preflight.
        previous = o.ARTIFACTS / o.RX_LEAD_TRIAL
        with tempfile.TemporaryDirectory() as temp, patch.object(o, 'ARTIFACTS', Path(temp)):
            (o.ARTIFACTS/o.RX_LEAD_TRIAL).symlink_to(previous, target_is_directory=True)
            trial = o.ARTIFACTS/o.TX_DISPATCH_TRIAL
            folder = trial/'preflight3372'
            shutil.copytree(previous/'observed-3372', folder)
            o.check_dispatch_predecessor(trial)
            for name in ('owner-stop','owner-cancel','owner-invalid','acpu-live-code-info',
                         'bt-live-code-info','media-clock','native-group','native-member'):
                path = folder/(name+'.bin')
                raw = path.read_bytes()
                path.write_bytes(bytes([raw[0]^1])+raw[1:])
                with self.subTest(name=name), self.assertRaises(ValueError):
                    o.check_dispatch_predecessor(trial)
                path.write_bytes(raw)


class LiveMapTrigger(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        artifacts = patch.object(o, 'ARTIFACTS', root)
        artifacts.start()
        self.addCleanup(artifacts.stop)
        self.trial = root / o.LIVE_MAP_TRIAL
        self.out = self.trial/'observed-3372'
        self.out.mkdir(parents=True)
        self.signal = self.out/'live-map-go'
        self.peer = self.trial/'observe'
        self.peer.mkdir()
        self.path = self.peer/'label-status-boundaries.json'
        self.raw = (b'announce\n[AUDIOCTRL] CONNECTION id=1 state=1 ok\n'
                    b'[AUDIOCTRL] PCM_CONFIG_SERVE error=0 ap1=7 ap2=7 ok\n')
        self.marks = {k: dict(uart_offset=offset, host_unix_ns=1000 + i)
                      for i,(k,offset) in enumerate(o.label_status_boundaries(self.raw,0).items())}
        self.path.write_text(json.dumps(self.marks))
        self.state = dict(marker=dict(uart_offset=0), pmu_launch_ns=20, live_map_window_unix_ns=900,
                          live_map_delay_ms=850)
        self.target = 1001 + 850_000_000
        self.proc = Mock()
        self.proc.poll.return_value = None

    def poll(self, now, elapsed=1):
        with patch.object(o.time, 'time_ns', return_value=now), patch.object(o.time, 'monotonic_ns', return_value=20+elapsed):
            o.poll_live_map(self.out,self.state,self.proc)

    def boot_receipt(self):
        (self.peer/'23121309.uart.bin').write_bytes(self.raw)
        (self.peer/'announce-request.json').write_text(json.dumps(self.state['marker']))
        (self.trial/'readback309').mkdir()
        (self.trial/'readback309/result.json').write_bytes(b'current')
        (self.out/'normal-restart.log').write_bytes(b'boot')
        return dict(self.state, live_map_version=1, diagnostic_only=True, performance_eligible=False,
                    media_txpd_trace=False, readback309_sha256=o.sed_readback_id(self.trial),
                    boot_exit=0, snapshot_exit=0, vendor_install_boot_sha256=hashlib.sha256(b'boot').hexdigest())

    def test_actual_tcl_window_policy_and_stale_files(self):
        from observe_309 import require_peer_gate
        for window, (_, _, mode) in o.LIVE_MAP_WINDOWS.items():
            with self.subTest(window=window):
                out = o.ARTIFACTS / window / 'observed-3372'
                out.mkdir(exist_ok=True, parents=True)
                gate = o.check_live_tcl(out)
                self.assertEqual(gate['flags'].split()[0], mode)
                self.assertEqual(gate['signed'], {o.TX_DISPATCH_TRIAL: o.HOST_DISPATCH_SIGNED,
                                                  o.RX_HISTORY_TRIAL: o.HOST_DISPATCH_SIGNED,
                                                  o.INSTALL_CHECK_TRIAL: o.HOST_DISPATCH_SIGNED,
                                                  o.RX_LEAD_TRIAL: o.HOST_LEAD_SIGNED}.get(window, o.HOST_HANDOFF_SIGNED))
                self.assertEqual(gate['stage'], 'before-init')
                self.assertFalse(list(out.iterdir()))
                if window in (o.TX_WIRE_TRIAL, *o.B2_MAP_WINDOWS):
                    self.assertEqual(gate['flags'], f'{mode} 1 1 1')
                    (out.parent/'plan.json').write_bytes(b'{}')
                    armed = o.time.monotonic_ns()
                    (out/'armed').write_text(str(armed))
                    gate.update(armed_ns=armed, plan_sha256=hashlib.sha256(b'{}').hexdigest())
                    for key in gate:
                        (out/'tcl-preflight.json').write_text(json.dumps({**gate, key: None}))
                        with self.subTest(broken=key), self.assertRaises(ValueError):
                            require_peer_gate(out.parent)
                    (out/'tcl-preflight.json').write_text(json.dumps(gate))
                    require_peer_gate(out.parent)
                    with patch.object(o.time, 'monotonic_ns', return_value=armed+40_000_000_000):
                        with self.assertRaises(ValueError):
                            require_peer_gate(out.parent)
                    (out/'live-map-go').touch()
                    with self.assertRaises(ValueError):
                        require_peer_gate(out.parent)
                    with self.assertRaises(ValueError):
                        o.check_live_tcl(out)

    def test_b2_map_rejects_wrong_generation_and_live_owner(self):
        src = o.ARTIFACTS/o.IDLE_HANDOFF
        trial = o.ARTIFACTS/o.B2_MAP_TRIAL
        old = o.ARTIFACTS/o.TX_WIRE_TRIAL/'observed-3372'
        for folder in (src/'after', trial/'preflight3372', old):
            folder.mkdir(parents=True)
        for f in (old/'result.json', src/'after/result.json', src/'session.log'):
            f.write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError, 'unverified G retirement'):
            o.check_disconnected_handoff(trial, src)

    def test_real_tcl_rejects_crossed_mode_digest_and_original_name(self):
        out = o.ARTIFACTS/o.TX_WIRE_TRIAL/'observed-3372'
        mode = o.debug_environment(out, 'boot', o.HOST_HANDOFF_LAYOUT, live_map_boot=True)
        original = out.parent.parent/'hi3372-tx-wire-window-20261213'/'observed-3372'
        for bad in (dict(PEER_LIVE_MAP='3'), dict(PEER_STAGE='retired'), dict(READOUT=str(original)),
                    dict(READOUT=str(out.parent/'wrong')), dict(PEER_SIGNED_SHA256='0'*64),
                    dict(PEER_BCPU_STATUS_WINDOW='1'), dict(PEER_LAYOUT='stock-native-media-down')):
            with self.subTest(bad=bad), patch.object(o, 'debug_environment', return_value=mode|bad):
                with self.assertRaisesRegex(ValueError, 'pre-init Tcl policy rejected'):
                    o.check_live_tcl(out)

    def test_tx_pd_early_trigger_and_receipt_are_exclusive(self):
        self.state.update(o.live_map_features(o.TX_PD_TRIAL))
        target = self.marks['configured']['host_unix_ns'] + 400_000_000
        self.poll(target - 1)
        self.assertFalse(self.signal.exists())
        self.poll(target)
        self.assertTrue(self.signal.exists())
        receipt = self.boot_receipt()
        self.assertEqual(receipt['live_map_trigger']['target_unix_ns'], target)
        with self.assertRaises(ValueError):
            o.check_live_map_receipt(self.trial, receipt)
        current = self.trial.rename(o.ARTIFACTS / o.TX_PD_TRIAL)
        o.check_live_map_receipt(current, receipt)
        for bad in (dict(vendor_tx_pd_version=True), dict(member_rx_version=False), dict(live_map_ap0_only=False),
                    dict(vendor_map_ingress_version=None), dict(live_map_delay_ms=850), dict(live_map_delay_ms=400.0),
                    dict(live_map_trigger=dict(receipt['live_map_trigger'], target_unix_ns=self.target))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                o.check_live_map_receipt(current, receipt | bad)

    def test_signal_once_with_replayable_accepted_boundary(self):
        self.poll(self.target-1)
        self.assertFalse(self.signal.exists())
        self.assertNotIn('live_map_trigger', self.state)
        self.poll(self.target+o.LIVE_MAP_LATE_NS)
        event = self.state['live_map_trigger'].copy()
        self.assertEqual(event['status'], 'issued')
        self.assertEqual(event['error_ns'], o.LIVE_MAP_LATE_NS)
        self.assertEqual(self.signal.read_bytes(), b'')
        self.poll(self.target+o.LIVE_MAP_LATE_NS+1)
        self.assertEqual(self.state['live_map_trigger'], event)
        receipt = self.boot_receipt()
        o.check_live_map_receipt(self.trial, receipt)
        for bad in (dict(live_map_version=True), dict(live_map_delay_ms=850.0),
                    dict(live_map_ap0_only=True), dict(vendor_map_ingress_version=1),
                    dict(readback309_sha256='other'), dict(live_map_trigger=dict(event, error_ns=0)),
                    dict(live_map_trigger=dict(status='late')), dict(performance_eligible=True)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                o.check_live_map_receipt(self.trial, receipt | bad)
        current = self.trial.rename(o.ARTIFACTS / o.MAP_INGRESS_TRIAL)
        ingress = dict(receipt, live_map_ap0_only=True, vendor_map_ingress_version=1)
        o.check_live_map_receipt(current, ingress)
        member = dict(ingress, member_rx_version=1)
        for bad in (receipt, member, dict(ingress, live_map_ap0_only=1), dict(ingress, live_map_ap0_only=False),
                    dict(ingress, vendor_map_ingress_version=True)):
            with self.assertRaises(ValueError):
                o.check_live_map_receipt(current, bad)
        current = current.rename(o.ARTIFACTS / o.MEMBER_RX_TRIAL)
        o.check_live_map_receipt(current, member)
        for bad in (ingress, dict(member, member_rx_version=True), dict(member, live_map_ap0_only=False),
                    dict(member, vendor_tx_pd_version=1),
                    dict(member, vendor_map_ingress_version=None), dict(member, live_map_delay_ms=851)):
            with self.assertRaises(ValueError):
                o.check_live_map_receipt(current, bad)
        current.rename(self.trial)
        (self.peer/'23121309.uart.bin').write_bytes(b'other\n'+self.raw)
        with self.assertRaisesRegex(ValueError, 'unbound'):
            o.check_live_map_receipt(self.trial, receipt)

    def test_missing_stale_retired_or_late_is_terminal(self):
        for marks, elapsed, status in (
                ({}, o.LIVE_MAP_BOOT_NS, 'timeout'),
                (dict(self.marks,disconnected={}), 2, 'retired'),
                (dict(self.marks,configured=dict(self.marks['configured'],host_unix_ns=100)), 2, 'invalid'),
                (self.marks, 2, 'late')):
            with self.subTest(status=status):
                self.path.write_text(json.dumps(marks))
                self.poll(self.target+o.LIVE_MAP_LATE_NS+1,elapsed)
                self.path.write_text(json.dumps(self.marks))
                self.poll(self.target)
                self.assertFalse(self.signal.exists())
                self.assertEqual(self.state.pop('live_map_trigger')['status'], status)
        (self.peer/'label-status-parent-retired.json').touch()
        self.poll(self.target)
        self.assertEqual(self.state['live_map_trigger']['status'], 'retired')
        self.assertFalse(self.signal.exists())

    def test_only_dedicated_boot_receives_live_environment(self):
        with patch.dict(o.os.environ, PEER_LIVE_MAP='1'), patch.object(o.subprocess, 'Popen') as spawn:
            for stage in ('boot','retired'):
                o.run_debug(self.out,stage,o.HOST_HANDOFF_LAYOUT)
                self.assertNotIn('PEER_LIVE_MAP', spawn.call_args.kwargs['env'])
            o.run_debug(self.out,'boot',o.HOST_HANDOFF_LAYOUT,live_map_boot=True)
            self.assertEqual(spawn.call_args.kwargs['env']['PEER_LIVE_MAP'],'1')
            new = o.ARTIFACTS / o.MAP_INGRESS_TRIAL / 'observed-3372'
            new.mkdir(parents=True)
            o.run_debug(new,'boot',o.HOST_HANDOFF_LAYOUT,live_map_boot=True)
            self.assertEqual(spawn.call_args.kwargs['env']['PEER_LIVE_MAP'],'2')
            member = o.ARTIFACTS / o.MEMBER_RX_TRIAL / 'observed-3372'
            member.mkdir(parents=True)
            o.run_debug(member,'boot',o.HOST_HANDOFF_LAYOUT,live_map_boot=True)
            self.assertEqual(spawn.call_args.kwargs['env']['PEER_LIVE_MAP'],'3')
            tx = o.ARTIFACTS / o.TX_PD_TRIAL / 'observed-3372'
            tx.mkdir(parents=True)
            o.run_debug(tx,'boot',o.HOST_HANDOFF_LAYOUT,live_map_boot=True)
            self.assertEqual(spawn.call_args.kwargs['env']['PEER_LIVE_MAP'],'4')
            with self.assertRaises(ValueError):
                o.run_debug(new,'boot',o.HOST_HANDOFF_LAYOUT,live_map_boot=True,bcpu_status_window=True)
            (new/'live-map-go').touch()
            (member/'live-map-go').touch()
            (tx/'live-map-go').touch()
            for out, stage, layout in ((self.out,'retired',o.HOST_HANDOFF_LAYOUT),
                                       (self.out,'boot',o.HOST_START_LAYOUT),
                                       (new,'boot',o.HOST_HANDOFF_LAYOUT),
                                       (member,'boot',o.HOST_HANDOFF_LAYOUT),
                                       (tx,'boot',o.HOST_HANDOFF_LAYOUT),
                                       (o.ARTIFACTS/o.RX_BASE_TRIAL/'observed-3372','boot',o.HOST_HANDOFF_LAYOUT)):
                with self.assertRaises(ValueError):
                    o.run_debug(out,stage,layout,live_map_boot=True)
            self.assertEqual(spawn.call_count,6)

    def test_ingress_pins_prior_fault_records_and_both_images(self):
        self.check_fault_pin(o.MAP_INGRESS_TRIAL, o.LIVE_MAP_TRIAL, 'LIVE_MAP_RETIRED')

    def test_member_rx_pins_ingress_fault_records_and_both_images(self):
        self.check_fault_pin(o.MEMBER_RX_TRIAL, o.MAP_INGRESS_TRIAL, 'MAP_INGRESS_RETIRED')

    def test_tx_pd_pins_member_rx_fault_records_and_both_images(self):
        self.check_fault_pin(o.TX_PD_TRIAL, o.MEMBER_RX_TRIAL, 'MEMBER_RX_RETIRED')

    def test_tx_wire_pins_tx_pd_fault_records_and_both_images(self):
        self.check_fault_pin(o.TX_WIRE_TRIAL, o.TX_PD_TRIAL, 'TX_PD_RETIRED')

    def check_fault_pin(self, window, previous, pin):
        root = o.ARTIFACTS / window
        fresh = root/'preflight3372'
        fresh.mkdir(parents=True)
        (fresh/'records.log').write_text('PEER_STAGE_OK=retired\n')
        proof = o.ARTIFACTS / o.HANDOFF_TRIAL / 'flash3372'
        proof.mkdir(parents=True)
        (proof/'after.bin').write_bytes(b'application')
        controller = proof/'test-controller.bin'
        controller.write_bytes(b'controller')
        records = {str(n): str(n) for n in range(36)}
        prior = o.ARTIFACTS/previous/'observed-3372/result.json'
        prior.parent.mkdir(parents=True, exist_ok=True)
        prior.write_text(json.dumps(records))
        images = {'bt':b'bt', 'acpu':b'acpu'}
        for core, expected in images.items():
            (fresh/f'{core}-live-code-info.bin').write_bytes(expected)
        with (patch.object(o, pin, hashlib.sha256(prior.read_bytes()).hexdigest()),
              patch.object(o, 'BMIC_CONTROLLER', controller),
              patch.object(o, 'local_feature_image_witnesses', return_value=images),
              patch.object(o, 'read_objects', return_value=records) as snapshot,
              patch.object(o, 'check_rx_base_retirement') as retired):
            o.check_disconnected_handoff(root, proof)
            snapshot.assert_called_once_with(fresh, o.HOST_HANDOFF_LAYOUT)
            retired.assert_called_once_with(fresh)
            for bad in (dict(records, bad='extra'), dict(records, **{'1':'stale'}), {}):
                snapshot.return_value = bad
                with self.assertRaisesRegex(ValueError, 'changed fault state'):
                    o.check_disconnected_handoff(root, proof)
            snapshot.return_value = records
            for core, expected in images.items():
                path = fresh/f'{core}-live-code-info.bin'
                path.write_bytes(b'other')
                with self.assertRaisesRegex(ValueError, 'changed HANDOFF image'):
                    o.check_disconnected_handoff(root, proof)
                path.write_bytes(expected)
            prior.write_bytes(prior.read_bytes()+b'\n')
            with self.assertRaisesRegex(ValueError, 'prior HANDOFF'):
                o.check_disconnected_handoff(root, proof)


class NativeConnectionWindow(unittest.TestCase):
    def check_rx_stamp(self, handoff):
        from compare_services import vendor_capture_pair_matches
        stamp = o.FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR
        self.assertIn(stamp, o.B2_QUEUE_PAIRS)
        self.assertTrue(vendor_capture_pair_matches(o.HOST_HANDOFF_SIGNED, stamp))
        self.assertFalse(vendor_capture_pair_matches(o.HOST_START_SIGNED, stamp))
        plan = dict(handoff, ws63_trial=o.RX_STAMP_TRIAL, ws63_deployment=o.RX_STAMP_TRIAL,
                    prior_window=o.HANDOFF_TRIAL, prior_fangge_phase=8, ws63_reused=False,
                    ws63_signed=stamp[0], ws63_package=stamp[1], rx_stamp_version=1,
                    ws63_elf=o.RX_STAMP_ELF, ws63_source_revision=o.RX_STAMP_REVISION,
                    readback_309_expected=o.RX_STAMP_READBACK, passive_iq_auxiliary={"enabled_if_ready":False})
        del plan['original_309_deployment']
        o.check_install_pair(o.HOST_HANDOFF_SIGNED, stamp, plan)
        for key in ('rx_stamp_version', 'tx_handoff_version', 'ws63_trial', 'ws63_deployment',
                    'ws63_reused', 'prior_window', 'prior_fangge_phase', 'hi3372_trial', 'restore_309',
                    'ws63_elf', 'ws63_source_revision', 'ws63_package', 'ws63_signed',
                    'readback_309_expected', 'query_start_version', 'rx_event_track_version',
                    'b2_ingress_version', 'passive_iq_auxiliary'):
            with self.subTest(field=key), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED, stamp, plan | {key:None})
        for wrong in (dict(rx_stamp_version=True), dict(original_309_deployment=o.QUERY_START_TRIAL),
                      dict(bcpu_status_window=True), dict(media_txpd_trace=True),
                      dict(passive_iq_auxiliary={'enabled_if_ready': True})):
            with self.subTest(change=wrong), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED, stamp, plan | wrong)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_HANDOFF_SIGNED, o.FANGGE_VENDOR_MEDIA_QUERY_START_PAIR,
                                 dict(handoff, rx_stamp_version=1))
        root = o.ARTIFACTS / o.RX_STAMP_TRIAL
        root.mkdir()
        (root/'plan.json').write_text(json.dumps(plan))
        ident = dict(image=stamp[0],package_sha256=stamp[1],readback_sha256=o.RX_STAMP_READBACK,
                     verified_scope=plan['ws63_flash_range'])
        receipt = dict(paired_ws63=ident, hi3372_signed_sha256=o.HOST_HANDOFF_SIGNED,
                       rx_stamp_version=1, plan_sha256=hashlib.sha256((root/'plan.json').read_bytes()).hexdigest(),
                       hi3372_install_proof=str(o.ARTIFACTS/o.HANDOFF_TRIAL/'flash3372'),
                       ws63_deployment=str(root), vendor_install_boot_sha256='fixture')
        with patch.object(o, 'verified_announcer', return_value=ident):
            o.check_refresh_receipt(root, receipt)
            for wrong in (dict(hi3372_install_proof=str(root/'flash3372')), dict(plan_sha256='bad'),
                          dict(rx_stamp_version=True), dict(ws63_deployment=str(o.ARTIFACTS/o.HANDOFF_TRIAL)),
                          dict(media_txpd_trace=True), dict(bcpu_status_window=True)):
                with self.subTest(receipt=wrong), self.assertRaises(ValueError):
                    o.check_refresh_receipt(root, receipt | wrong)

        pair = o.FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR
        child = dict(plan, ws63_trial=o.CHILD_MAP_TRIAL, ws63_deployment=o.CHILD_MAP_TRIAL,
                     prior_window=o.SED_STAMP_TRIAL, prior_fangge_phase=7, vendor_child_map_version=1,
                     ws63_signed=pair[0], ws63_package=pair[1], ws63_elf=o.CHILD_MAP_ELF,
                     ws63_source_revision=o.CHILD_MAP_REVISION, restore_309=o.RX_STAMP_READBACK,
                     readback_309_expected=o.CHILD_MAP_READBACK)
        o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, child)
        self.assertIn(pair, o.B2_QUEUE_PAIRS)
        self.assertTrue(vendor_capture_pair_matches(o.HOST_HANDOFF_SIGNED, pair))
        for change in (dict(media_txpd_trace=True), dict(sed_map_trace_version=3),
                       dict(prior_fangge_phase=8), dict(vendor_child_map_version=True),
                       dict(ws63_elf=o.RX_STAMP_ELF), dict(restore_309=o.QUERY_START_READBACK),
                       dict(readback_309_expected=o.RX_STAMP_READBACK), dict(ws63_trial=o.RX_STAMP_TRIAL)):
            with self.subTest(child=change), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, child | change)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_HANDOFF_SIGNED, stamp, child)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, plan)
        fresh = o.ARTIFACTS / o.CHILD_MAP_TRIAL
        fresh.mkdir()
        (fresh/'plan.json').write_text(json.dumps(child))
        updated = dict(ident, image=pair[0], package_sha256=pair[1], readback_sha256=o.CHILD_MAP_READBACK)
        current = dict(receipt, vendor_child_map_version=1, paired_ws63=updated, ws63_deployment=str(fresh),
                       plan_sha256=hashlib.sha256((fresh/'plan.json').read_bytes()).hexdigest())
        with patch.object(o, 'verified_announcer', return_value=updated), patch.object(o, 'check_disconnected_handoff') as idle:
            o.check_refresh_receipt(fresh, current)
            idle.assert_called_once_with(fresh, o.ARTIFACTS/o.HANDOFF_TRIAL/'flash3372')
            for change in (dict(vendor_child_map_version=None), dict(paired_ws63=ident),
                           dict(media_txpd_trace=True), dict(plan_sha256='stale')):
                with self.assertRaises(ValueError):
                    o.check_refresh_receipt(fresh, current | change)

        base = o.FANGGE_VENDOR_MEDIA_RX_BASE_PAIR
        self.assertIn(base, o.B2_QUEUE_PAIRS)
        self.assertTrue(vendor_capture_pair_matches(o.HOST_HANDOFF_SIGNED, base))
        self.assertFalse(vendor_capture_pair_matches(o.HOST_START_SIGNED, base))
        base_plan = dict(child, ws63_trial=o.RX_BASE_TRIAL, ws63_deployment=o.RX_BASE_TRIAL,
                         prior_window=o.CHILD_MAP_TRIAL, prior_fangge_phase=8, vendor_rx_base_version=1,
                         ws63_signed=base[0], ws63_package=base[1], ws63_elf=o.RX_BASE_ELF,
                         ws63_source_revision=o.RX_BASE_REVISION, restore_309=o.CHILD_MAP_READBACK,
                         readback_309_expected=o.RX_BASE_READBACK)
        o.check_install_pair(o.HOST_HANDOFF_SIGNED, base, base_plan)
        for key in ('prior_window', 'prior_fangge_phase', 'ws63_trial', 'ws63_deployment', 'ws63_signed',
                    'ws63_package', 'ws63_elf', 'ws63_source_revision', 'restore_309', 'readback_309_expected'):
            with self.subTest(swapped=key), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED, base, base_plan | {key: child[key]})
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, child | dict(vendor_rx_base_version=1))
        base_root = o.ARTIFACTS / o.RX_BASE_TRIAL
        base_root.mkdir()
        (base_root/'plan.json').write_text(json.dumps(base_plan))
        image = dict(updated, image=base[0], package_sha256=base[1], readback_sha256=o.RX_BASE_READBACK)
        record = dict(current, paired_ws63=image, vendor_rx_base_version=1, ws63_deployment=str(base_root),
                      plan_sha256=hashlib.sha256((base_root/'plan.json').read_bytes()).hexdigest())
        self.check_live_map_pair(base_plan, record)
        with patch.object(o, 'verified_announcer', return_value=image):
            with self.assertRaises(FileNotFoundError):
                o.check_refresh_receipt(base_root, record)
            with patch.object(o, 'check_disconnected_handoff') as retired:
                o.check_refresh_receipt(base_root, record)
                retired.assert_called_once_with(base_root, o.ARTIFACTS/o.HANDOFF_TRIAL/'flash3372')
                for change in (dict(vendor_rx_base_version=True), dict(vendor_child_map_version=None),
                               dict(plan_sha256=current['plan_sha256']), dict(paired_ws63=updated),
                               dict(ws63_deployment=str(fresh)), dict(media_txpd_trace=True)):
                    with self.subTest(mixed=change), self.assertRaises(ValueError):
                        o.check_refresh_receipt(base_root, record | change)
                with self.assertRaises(ValueError):
                    o.check_refresh_receipt(fresh, current | dict(vendor_rx_base_version=1))

        isolated = dict(plan, ws63_trial=o.SED_STAMP_TRIAL, ws63_deployment=o.SED_STAMP_TRIAL,
                        ws63_reused=True, prior_window=o.RX_STAMP_TRIAL,
                        original_309_deployment=o.RX_STAMP_TRIAL, restore_309=o.RX_STAMP_READBACK,
                        sed_map_trace_version=3, media_txpd_trace=True, diagnostic_only=True,
                        performance_eligible=False, hits=1, txpd_pc=0x3c4fa)
        o.check_install_pair(o.HOST_HANDOFF_SIGNED, stamp, isolated)
        for key in ('ws63_trial', 'ws63_deployment', 'prior_window', 'original_309_deployment',
                    'sed_map_trace_version', 'media_txpd_trace', 'diagnostic_only',
                    'performance_eligible', 'hits', 'txpd_pc', 'ws63_reused', 'restore_309'):
            with self.subTest(sed_stamp=key), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED, stamp, isolated | {key: plan.get(key)})
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_START_SIGNED, stamp, isolated)
        window = o.ARTIFACTS / o.SED_STAMP_TRIAL
        window.mkdir()
        (window/'plan.json').write_text(json.dumps(isolated))
        (window/'readback309').mkdir()
        (window/'readback309/result.json').write_text('fresh')
        d = window/'observed-3372'
        d.mkdir()
        pre = window/'preflight3372'
        pre.mkdir()
        for filename in ('bt-live-code-info.bin','acpu-live-code-info.bin'):
            for base in (pre, d):
                (base/filename).write_bytes(b'live')
        receipt = dict(receipt, ws63_deployment=str(window), diagnostic_only=True,
                       performance_eligible=False, media_txpd_trace=True, media_txpd_trace_sha256='test',
                       sed_map_trace_version=3, plan_sha256=hashlib.sha256((window/'plan.json').read_bytes()).hexdigest())
        del receipt['vendor_install_boot_sha256']
        marker = 'SED_READBACK='+o.sed_readback_id(window)
        for filename in (o.SED_TRACE+'.log','records.log'):
            (d/filename).write_text(marker+'\n')
        with patch.object(o, 'verified_announcer', return_value=ident), patch.object(o, 'check_sed_preflight') as verify:
            o.check_refresh_receipt(window, receipt)
            verify.assert_called_once_with(window, o.ARTIFACTS/o.HANDOFF_TRIAL/'flash3372')
            for change in (dict(performance_eligible=True), dict(diagnostic_only=False),
                           dict(vendor_install_boot_sha256='other'), dict(media_txpd_trace=False)):
                with self.assertRaises(ValueError):
                    o.check_refresh_receipt(window, receipt | change)
            (d/'records.log').write_text(marker+'\n'+marker+'\n')
            with self.assertRaises(ValueError):
                o.check_refresh_receipt(window, receipt)

    def check_live_map_pair(self, prior, record):
        root = o.ARTIFACTS / o.LIVE_MAP_TRIAL
        root.mkdir()
        plan = dict(prior, ws63_trial=root.name, ws63_deployment=root.name, ws63_reused=True,
                    prior_window=o.RX_BASE_TRIAL, original_309_deployment=o.RX_BASE_TRIAL,
                    restore_309=o.RX_BASE_READBACK, live_map_version=1, live_map_delay_ms=850,
                    diagnostic_only=True, performance_eligible=False)
        pair = o.FANGGE_VENDOR_MEDIA_RX_BASE_PAIR
        o.check_install_pair(o.HOST_HANDOFF_SIGNED,pair,plan)
        for bad in (dict(ws63_reused=False), dict(media_txpd_trace=True), dict(hits=1),
                    dict(prior_fangge_phase=7), dict(live_map_delay_ms=849), dict(diagnostic_only=False),
                    dict(restore_309=o.CHILD_MAP_READBACK),dict(hi3372_trial=o.RX_BASE_TRIAL)):
            with self.subTest(crossed=bad), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED,pair,plan | bad)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_HANDOFF_SIGNED,pair,prior | dict(live_map_version=1))
        (root/'plan.json').write_text(json.dumps(plan))
        receipt = dict(record, ws63_deployment=str(root), diagnostic_only=True, performance_eligible=False,
                       media_txpd_trace=False, live_map_version=1,
                       plan_sha256=hashlib.sha256((root/'plan.json').read_bytes()).hexdigest())
        self.check_map_ingress_pair(plan, receipt)
        with (patch.object(o, 'verified_announcer', return_value=receipt['paired_ws63']) as verify,
              patch.object(o, 'check_live_map_receipt') as trigger,
              patch.object(o, 'check_disconnected_handoff') as idle):
            o.check_refresh_receipt(root, receipt)
            verify.assert_called_once_with(root)
            trigger.assert_called_once_with(root, receipt)
            idle.assert_called_once_with(root, o.ARTIFACTS / o.HANDOFF_TRIAL / 'flash3372')
            with self.assertRaises(ValueError):
                o.check_refresh_receipt(o.ARTIFACTS / o.RX_BASE_TRIAL, receipt)
            (root/'preimage309').mkdir()
            with self.assertRaisesRegex(ValueError, 'original installations'):
                o.check_refresh_receipt(root, receipt)

    def check_map_ingress_pair(self, prior, record):
        from compare_services import vendor_capture_pair_matches
        root = o.ARTIFACTS / o.MAP_INGRESS_TRIAL
        root.mkdir()
        pair = o.FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR
        self.assertTrue(vendor_capture_pair_matches(o.HOST_HANDOFF_SIGNED, pair))
        self.assertFalse(vendor_capture_pair_matches(o.HOST_START_SIGNED, pair))
        plan = dict(prior, ws63_trial=root.name, ws63_deployment=root.name, ws63_reused=False,
                    prior_window=o.LIVE_MAP_TRIAL, ws63_flash_range=[0x230000,0x3c4000],
                    ws63_signed=pair[0], ws63_package=pair[1], ws63_elf=o.MAP_INGRESS_ELF,
                    ws63_source_revision=o.MAP_INGRESS_REVISION, restore_309=o.MAP_INGRESS_PREIMAGE,
                    readback_309_expected=o.MAP_INGRESS_READBACK, vendor_map_ingress_version=1,
                    live_map_ap0_only=True)
        del plan['original_309_deployment']
        o.check_install_pair(o.HOST_HANDOFF_SIGNED,pair,plan)
        for key in ('ws63_trial', 'ws63_deployment', 'ws63_reused', 'ws63_flash_range', 'prior_window',
                    'ws63_signed', 'ws63_package', 'ws63_elf', 'ws63_source_revision', 'restore_309',
                    'readback_309_expected', 'original_309_deployment', 'vendor_map_ingress_version',
                    'live_map_ap0_only'):
            with self.subTest(swapped=key), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, plan | {key:prior.get(key)})
        for bad in (dict(rounds=2), dict(retry=1), dict(vendor_map_ingress_version=True),
                    dict(live_map_ap0_only=False), dict(media_txpd_trace=True), dict(performance_eligible=True)):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED,pair,plan | bad)
        (root/'plan.json').write_text(json.dumps(plan))
        image = dict(image=pair[0], package_sha256=pair[1], readback_sha256=o.MAP_INGRESS_READBACK,
                     verified_scope=plan['ws63_flash_range'])
        receipt = dict(record, ws63_deployment=str(root), paired_ws63=image, live_map_ap0_only=True,
                       vendor_map_ingress_version=1,
                       plan_sha256=hashlib.sha256((root/'plan.json').read_bytes()).hexdigest())
        self.check_member_rx_pair(plan, receipt)
        with (patch.object(o, 'verified_announcer', return_value=image) as verify,
              patch.object(o, 'check_live_map_receipt') as trigger,
              patch.object(o, 'check_disconnected_handoff') as idle):
            o.check_refresh_receipt(root, receipt)
            verify.assert_called_once_with(root)
            trigger.assert_called_once_with(root, receipt)
            idle.assert_called_once_with(root, o.ARTIFACTS/o.HANDOFF_TRIAL/'flash3372')
            for bad in (dict(paired_ws63=record['paired_ws63']), dict(ws63_deployment=record['ws63_deployment']),
                        dict(vendor_rx_base_version=True), dict(vendor_child_map_version=0),
                        dict(paired_ws63=dict(image, verified_scope=prior['ws63_flash_range']))):
                with self.subTest(crossed=bad), self.assertRaises(ValueError):
                    o.check_refresh_receipt(root, receipt | bad)

    def check_member_rx_pair(self, prior, record):
        root = o.ARTIFACTS / o.MEMBER_RX_TRIAL
        root.mkdir()
        pair = o.FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR
        plan = dict(prior, ws63_trial=root.name, ws63_deployment=root.name, ws63_reused=True,
                    prior_window=o.MAP_INGRESS_TRIAL, original_309_deployment=o.MAP_INGRESS_TRIAL,
                    restore_309=o.MAP_INGRESS_READBACK, member_rx_version=1)
        o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, plan)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, prior | dict(member_rx_version=1))
        for key in ('ws63_trial', 'ws63_deployment', 'ws63_reused', 'prior_window', 'original_309_deployment',
                    'restore_309', 'member_rx_version'):
            with self.subTest(swapped=key), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, plan | {key:prior.get(key)})
        for bad in (dict(member_rx_version=True), dict(prior_fangge_phase=7), dict(live_map_ap0_only=False),
                    dict(media_txpd_trace=True), dict(live_map_delay_ms=851), dict(retry=1)):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED,pair,plan | bad)
        (root/'plan.json').write_text(json.dumps(plan))
        receipt = dict(record, ws63_deployment=str(root), member_rx_version=1,
                       plan_sha256=hashlib.sha256((root/'plan.json').read_bytes()).hexdigest())
        self.check_tx_pd_pair(plan, receipt)
        with (patch.object(o, 'verified_announcer', return_value=record['paired_ws63']) as verify,
              patch.object(o, 'check_live_map_receipt') as trigger,
              patch.object(o, 'check_disconnected_handoff') as idle):
            o.check_refresh_receipt(root, receipt)
            verify.assert_called_once_with(root)
            trigger.assert_called_once_with(root, receipt)
            idle.assert_called_once_with(root, o.ARTIFACTS/o.HANDOFF_TRIAL/'flash3372')
            for key in ('ws63_deployment', 'plan_sha256'):
                with self.subTest(crossed=key), self.assertRaises(ValueError):
                    o.check_refresh_receipt(root, receipt | {key:record[key]})
            for name in ('preimage309', 'flash309'):
                (root/name).mkdir()
                with self.assertRaisesRegex(ValueError, 'original installations'):
                    o.check_refresh_receipt(root, receipt)
                (root/name).rmdir()

    def check_tx_pd_pair(self, prior, record):
        from compare_services import vendor_capture_pair_matches
        root = o.ARTIFACTS / o.TX_PD_TRIAL
        root.mkdir()
        pair = o.FANGGE_VENDOR_MEDIA_TX_PD_PAIR
        self.assertTrue(vendor_capture_pair_matches(o.HOST_HANDOFF_SIGNED, pair))
        self.assertFalse(vendor_capture_pair_matches(o.HOST_START_SIGNED, pair))
        plan = dict(prior, ws63_trial=root.name, ws63_deployment=root.name, ws63_reused=False,
                    prior_window=o.MEMBER_RX_TRIAL, ws63_flash_range=[0x230000,o.TX_PD_END],
                    ws63_signed=pair[0], ws63_package=pair[1], ws63_elf=o.TX_PD_ELF,
                    ws63_source_revision=o.TX_PD_REVISION, restore_309=o.TX_PD_PREIMAGE,
                    readback_309_expected=o.TX_PD_READBACK, vendor_tx_pd_version=1, live_map_delay_ms=400)
        del plan['original_309_deployment']
        o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, plan)
        b2_pair = o.FANGGE_VENDOR_MEDIA_B2_MAP_PAIR
        self.assertTrue(vendor_capture_pair_matches(o.HOST_HANDOFF_SIGNED, b2_pair))
        b2 = dict(plan, ws63_trial=o.B2_MAP_TRIAL, ws63_deployment=o.B2_MAP_TRIAL,
                  prior_window=o.TX_WIRE_TRIAL, prior_fangge_phase=0, prior_connection_phase=3, restore_309=o.TX_PD_READBACK,
                  ws63_signed=b2_pair[0], ws63_package=b2_pair[1], ws63_elf=o.B2_MAP_ELF,
                  ws63_source_revision=o.B2_MAP_REVISION, readback_309_expected=o.B2_MAP_READBACK,
                  idle_handoff=o.IDLE_HANDOFF, idle_receipt=o.IDLE_HANDOFF_RECEIPT,
                  **o.live_map_features(o.B2_MAP_TRIAL))
        o.check_install_pair(o.HOST_HANDOFF_SIGNED, b2_pair, b2)
        lead = b2 | dict(signed=o.HOST_LEAD_SIGNED, elf=o.HOST_LEAD_ELF,
                         flash_backup_sha=o.HOST_HANDOFF_RELEASE.full, fangge_after=o.HOST_LEAD_RELEASE.full,
                         ws63_reused=True, original_309_deployment=o.B2_MAP_TRIAL, prior_window=o.B2_MAP_TRIAL,
                         prior_fangge_phase=8, restore_309=o.B2_MAP_READBACK, hi3372_trial=o.RX_LEAD_TRIAL,
                         fangge_source_revision=o.HOST_LEAD_REVISION, ws63_trial=o.RX_LEAD_TRIAL,
                         ws63_deployment=o.RX_LEAD_TRIAL, **o.live_map_features(o.RX_LEAD_TRIAL))
        for key in ('idle_handoff','idle_receipt','prior_connection_phase'):
            del lead[key]
        o.check_install_pair(o.HOST_LEAD_SIGNED, b2_pair, lead)
        trial = o.TX_DISPATCH_TRIAL
        dispatch = lead | dict(signed=o.HOST_DISPATCH_SIGNED, elf=o.HOST_DISPATCH_ELF,
                              flash_backup_sha=o.HOST_LEAD_RELEASE.full, fangge_after=o.HOST_DISPATCH_RELEASE.full,
                              hi3372_trial=trial, ws63_trial=trial, ws63_deployment=trial,
                              prior_fangge_phase=7, prior_window=o.RX_LEAD_TRIAL,
                              fangge_source_revision='3442e098391d7117e00bff3ae38e352a1309f402',
                              source_seconds=None, **o.live_map_features(trial))
        o.check_install_pair(o.HOST_DISPATCH_SIGNED, b2_pair, dispatch)
        history = dispatch | dict(ws63_trial=o.RX_HISTORY_TRIAL, ws63_deployment=o.RX_HISTORY_TRIAL,
                                  prior_window=o.TX_DISPATCH_TRIAL, prior_fangge_phase=8, hi3372_reused=True,
                                  rx_history_version=1)
        o.check_install_pair(o.HOST_DISPATCH_SIGNED, b2_pair, history)
        checked = o.FANGGE_VENDOR_INSTALL_CHECK_PAIR
        target = o.INSTALL_CHECK_TRIAL
        check = history | dict(ws63_trial=target, ws63_deployment=target, ws63_reused=False,
            ws63_signed=checked[0], ws63_package=checked[1], ws63_elf=o.INSTALL_CHECK_ELF,
            ws63_source_revision=o.INSTALL_CHECK_REVISION, readback_309_expected=o.INSTALL_CHECK_READBACK,
            prior_window=o.RX_HISTORY_TRIAL, prior_fangge_phase=0, prior_connection_phase=3,
            idle_handoff=o.RX_CLASS_HANDOFF, idle_receipt=o.RX_CLASS_IDLE, vendor_install_check_version=1)
        check.pop('original_309_deployment')
        o.check_install_pair(o.HOST_DISPATCH_SIGNED, checked, check)
        for change in (dict(vendor_install_check_version=True),dict(vendor_install_check_version=0),
                       dict(hi3372_reused=False),dict(hi3372_trial=target),dict(ws63_reused=True),
                       dict(original_309_deployment=o.B2_MAP_TRIAL),dict(prior_window=o.TX_DISPATCH_TRIAL),
                       dict(prior_fangge_phase=8),dict(idle_receipt=o.IDLE_HANDOFF_RECEIPT),
                       dict(readback_309_expected=o.B2_MAP_READBACK),dict(ws63_elf=o.B2_MAP_ELF),
                       dict(rf_samples=1),dict(retry=1),dict(rounds=2),dict(rx_history_version=0)):
            with self.subTest(check=change), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_DISPATCH_SIGNED, checked, check | change)
        for crossed, test in ((checked, history),(b2_pair,check),(b2_pair,history | dict(vendor_install_check_version=1))):
            with self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_DISPATCH_SIGNED, crossed, test)
        for change in (dict(rx_history_version=True), dict(rx_history_version=0), dict(hi3372_reused=False),
                       dict(hi3372_trial=o.RX_HISTORY_TRIAL), dict(prior_window=o.RX_LEAD_TRIAL),
                       dict(prior_fangge_phase=7), dict(elf=o.HOST_LEAD_ELF), dict(ws63_reused=False),
                       dict(live_map_delay_ms=850), dict(rf_samples=1), dict(retry=1), dict(rounds=2)):
            with self.subTest(history=change), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_DISPATCH_SIGNED, b2_pair, history | change)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_DISPATCH_SIGNED, b2_pair, dispatch | dict(rx_history_version=1))
        for change in (dict(tx_dispatch_version=True), dict(tx_dispatch_version=0), dict(rx_lead_us=0),
                       dict(signed=o.HOST_LEAD_SIGNED), dict(ws63_reused=False), dict(prior_fangge_phase=8),
                       dict(elf=o.HOST_LEAD_ELF), dict(prior_window=o.B2_MAP_TRIAL), dict(retry=1),
                       dict(source_seconds=3), dict(rf_samples=1), dict(passive_iq_auxiliary=dict(enabled_if_ready=True)),
                       dict(flash_backup_sha=o.HOST_HANDOFF_RELEASE.full),dict(fangge_after=o.HOST_LEAD_RELEASE.full)):
            with self.subTest(dispatch=change), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_DISPATCH_SIGNED, b2_pair, dispatch | change)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_LEAD_SIGNED, b2_pair, lead | dict(tx_dispatch_version=1))
        for bad in (dict(ws63_reused=False), dict(prior_fangge_phase=0), dict(rx_lead_us=0),
                    dict(rx_lead_version=True), dict(loss_tail_version=None), dict(live_map_delay_ms=850),
                    dict(idle_receipt=o.IDLE_HANDOFF_RECEIPT), dict(elf=o.HOST_HANDOFF_ELF),
                    dict(restore_309=o.TX_PD_READBACK), dict(fangge_after=o.HOST_HANDOFF_RELEASE.full),
                    dict(original_309_deployment=o.TX_PD_TRIAL),dict(rf_samples=1),dict(retry=1)):
            with self.subTest(lead=bad), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_LEAD_SIGNED, b2_pair, lead | bad)
        for bad in (b2, lead | dict(signed=o.HOST_HANDOFF_SIGNED)):
            with self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_LEAD_SIGNED, b2_pair, bad)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_HANDOFF_SIGNED, b2_pair, b2 | dict(rx_lead_us=400000))
        for bad in (dict(ws63_reused=True), dict(prior_fangge_phase=8), dict(ws63_signed=pair[0]),
                    dict(vendor_b2_map_version=True), dict(vendor_tx_pd_version=0), dict(idle_receipt=''),
                    dict(rx_bracket_version=0), dict(live_map_delay_ms=400), dict(tx_wire_version=1),
                    dict(passive_iq_auxiliary=dict(enabled_if_ready=True)), dict(prior_window=o.TX_PD_TRIAL)):
            with self.subTest(b2=bad), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED, b2_pair, b2 | bad)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, plan | dict(vendor_b2_map_version=1))
        from passive_transition import BOOT, DEVICE, DELAY_NS, check_window
        aux = dict(enabled_if_ready=True, required_before_boot=True, boot=BOOT, serial=DEVICE,
                   scans=33554432, attempts=1, repeat=0, channels=['RX1 antenna','RX2 309 coupler'],
                   center_hz=2441000000, rate=16000000, bandwidth_hz=10000000, trigger_delay_ns=DELAY_NS)
        wire = dict(plan, ws63_trial=o.TX_WIRE_TRIAL, ws63_deployment=o.TX_WIRE_TRIAL,
                    ws63_reused=True, original_309_deployment=o.TX_PD_TRIAL, prior_window=o.TX_PD_TRIAL,
                    restore_309=o.TX_PD_READBACK, tx_wire_version=1, passive_iq_auxiliary=aux)
        check_window(wire)
        o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, wire)
        self.assertEqual(o.live_map_features(o.TX_WIRE_TRIAL), o.live_map_features(o.TX_PD_TRIAL))
        for bad in (dict(ws63_reused=False), dict(prior_window=o.MEMBER_RX_TRIAL), dict(restore_309=o.TX_PD_PREIMAGE),
                    dict(tx_wire_version=True), dict(live_map_delay_ms=850), dict(vendor_tx_pd_version=None),
                    dict(original_309_deployment=o.MAP_INGRESS_TRIAL), dict(nominal_source_ms=1000),
                    *(dict(passive_iq_auxiliary=aux | entry) for entry in (
                        dict(enabled_if_ready=False), dict(required_before_boot=False), dict(attempts=True),
                        dict(boot='old'), dict(trigger_delay_ns=0), dict(rate=8000000), dict(serial='other')))):
            with self.subTest(wire=bad), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, wire | bad)
        for key in ('ws63_trial', 'ws63_deployment', 'ws63_reused', 'prior_window', 'original_309_deployment',
                    'ws63_signed', 'ws63_package', 'ws63_elf', 'ws63_source_revision', 'readback_309_expected',
                    'vendor_tx_pd_version', 'live_map_delay_ms'):
            with self.subTest(swapped=key), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, plan | {key:prior.get(key)})
        for bad in (dict(vendor_tx_pd_version=True), dict(member_rx_version=None), dict(prior_fangge_phase=7),
                    dict(live_map_ap0_only=False), dict(media_txpd_trace=True), dict(retry=1)):
            with self.subTest(change=bad), self.assertRaises(ValueError):
                o.check_install_pair(o.HOST_HANDOFF_SIGNED, pair, plan | bad)
        (root/'plan.json').write_text(json.dumps(plan))
        image = dict(image=pair[0], package_sha256=pair[1], readback_sha256=o.TX_PD_READBACK,
                     verified_scope=plan['ws63_flash_range'])
        receipt = dict(record, ws63_deployment=str(root), paired_ws63=image, vendor_tx_pd_version=1,
                       live_map_delay_ms=400, plan_sha256=hashlib.sha256((root/'plan.json').read_bytes()).hexdigest())
        with (patch.object(o, 'verified_announcer', return_value=image) as verify,
              patch.object(o, 'check_live_map_receipt') as trigger,
              patch.object(o, 'check_disconnected_handoff') as idle):
            o.check_refresh_receipt(root, receipt)
            verify.assert_called_once_with(root)
            trigger.assert_called_once_with(root, receipt)
            idle.assert_called_once_with(root, o.ARTIFACTS/o.HANDOFF_TRIAL/'flash3372')
            for key in ('paired_ws63', 'ws63_deployment', 'plan_sha256'):
                with self.subTest(crossed=key), self.assertRaises(ValueError):
                    o.check_refresh_receipt(root, receipt | {key:record[key]})

    def test_sed_stage_rejects_crossed_window_before_init(self):
        script = """proc echo {s} {}
proc init {} {exit 42}
if {[catch {source observe_3372.tcl} err]} {puts stderr $err; exit 1}
exit 2
"""
        for window, release, other in ((o.SED_TRIAL, o.HOST_START_RELEASE, o.SED_STAMP_TRIAL),
                                       (o.SED_STAMP_TRIAL, o.HOST_HANDOFF_RELEASE, o.SED_TRIAL)):
            env = dict(PEER_SED_WINDOW=window, PEER_SIGNED_SHA256=release.signed,
                       PEER_SED_READBACK='a'*64, PEER_LAYOUT=release.layout,
                       PEER_STAGE=o.SED_TRACE, PEER_BCPU_STATUS_WINDOW='0')
            for changes, code in (({},42), (dict(PEER_STAGE='retired'),42), (dict(PEER_STAGE='boot'),1),
                                  (dict(PEER_SED_WINDOW=other),1), (dict(PEER_SED_READBACK=''),1),
                                  (dict(PEER_SIGNED_SHA256='0'*64),1), (dict(PEER_BCPU_STATUS_WINDOW='1'),1)):
                with self.subTest(window=window, change=changes):
                    result = subprocess.run(['tclsh'], cwd=Path(__file__).parent, env=env | changes,
                                            text=True, input=script, capture_output=True, timeout=3)
                    self.assertEqual(result.returncode, code, result.stderr)

    def test_icb_pair_requires_each_record_and_pinned_readback(self):
        from compare_services import vendor_capture_pair_matches
        release, elf, pair, ws_elf = o.MEDIA_PROFILES[o.HOST_ICB_SIGNED]
        plan = dict(signed=release.signed, elf=elf, controller=o.HI3372_CONTROLLER_PIN,
            ws63_elf=ws_elf, ws63_signed=pair[0], ws63_package=pair[1], rounds=1, retry=0,
            source_seconds=None, nominal_source_ms=3000, rf_samples=0, capture_seconds=30,
            bcpu_status_window=False, host_paths=True, host_path_version=2, vendor_install=True,
            stock_bandwidth=1, query_media=True, flash_backup_sha=o.HOST_MEDIA_RELEASE.full,
            fangge_after=release.full, vendor_schedule=False, flash_range=[0x2d000,0x151000],
            ws63_flash_range=[0x230000,0x3c2000], ws63_address='026300000309', opcode='0x2811',
            allocation=1, media_boundary=True, first_tx_icb=True, role_order='FangGe G / WS63 23121309 T',
            restore_309='7ae4d9013f38f36faa0e5f24d9dbc41cacb7e4c943bc53f3ccc194916ed55432',
            readback_309_expected='6102ccf3eee0758f66347520fe63cb696548367334c34d7b09ef4b89e61829aa')
        o.check_install_pair(release.signed,pair,plan)
        txpd = o.HOST_DOWN_RELEASE
        probe = dict(plan, signed=txpd.signed, elf=o.HOST_DOWN_ELF, flash_backup_sha=release.full,
                     fangge_after=txpd.full, ws63_reused=True, media_txpd_trace=True, hits=1,
                     diagnostic_only=True, txpd_pc=0x3c4fa, vendor_peer_phase=False,
                     vendor_schedule_parent=False)
        del probe['restore_309']
        o.check_install_pair(txpd.signed, pair, probe)
        flow, fg_elf, follower, ws_elf = o.MEDIA_PROFILES[o.HOST_FLOW_SIGNED]
        run = dict(plan, signed=flow.signed, elf=fg_elf, ws63_elf=ws_elf, ws63_signed=follower[0],
                   ws63_package=follower[1], flash_backup_sha=txpd.full, fangge_after=flow.full,
                   media_txpd_trace=False, ws63_reused=False, vendor_peer_phase=False,
                   vendor_schedule_parent=False, completion_observation=True, rxpd_words=True,
                   restore_309=plan['readback_309_expected'],
                   readback_309_expected='ee9cbac2ba12b5fcf9b7feee842ef4ee6212c7a46904e10d4d106cbfae6c7d54')
        o.check_install_pair(flow.signed, follower, run)
        self.assertTrue(vendor_capture_pair_matches(flow.signed, follower))
        clock = o.HOST_CLOCK_RELEASE
        fixed = dict(run, signed=clock.signed, elf=o.HOST_CLOCK_ELF, flash_backup_sha=flow.full,
                     fangge_after=clock.full, ws63_reused=True, media_clock='systick_fixed_hz',
                     clock_observation=True, ws63_deployment='hi3372-media-flow-20261213')
        o.check_install_pair(clock.signed, follower, fixed)
        tail = o.HOST_TAIL_RELEASE
        final = dict(fixed, signed=tail.signed, elf=o.HOST_TAIL_ELF, flash_backup_sha=tail.predecessor,
                     fangge_after=tail.full, flash_range=[0x2d000,0x152000], credit_tail=True)
        o.check_install_pair(tail.signed, follower, final)
        self.assertTrue(vendor_capture_pair_matches(tail.signed, follower))
        refresh=o.FANGGE_VENDOR_MEDIA_REFRESH_PAIR
        new=dict(final, ws63_signed=refresh[0],ws63_package=refresh[1],ws63_elf=o.REFRESH_ELF,
                 ws63_reused=False,ws63_trial='fresh',ws63_deployment='fresh',hi3372_trial=o.TAIL_DEPLOYMENT,
                 restore_309=o.FLOW_READBACK,readback_309_expected=o.REFRESH_READBACK,
                 projection_refresh=True,ws63_source_revision='cc0c497260df65042ac883eefe79f68b5b2b5a80')
        o.check_install_pair(tail.signed, refresh, new)
        self.assertTrue(vendor_capture_pair_matches(tail.signed, refresh))
        fault, elf, parked, parked_elf = o.MEDIA_PROFILES[o.HOST_FAULT_SIGNED]
        paired = dict(new, signed=fault.signed, elf=elf, flash_backup_sha=tail.full, fangge_after=fault.full,
                      ws63_signed=parked[0], ws63_package=parked[1], ws63_elf=parked_elf, hi3372_trial='fresh',
                      restore_309=o.REFRESH_READBACK, readback_309_expected=o.PARKED_READBACK,
                      parked_ingress=True, fault_group=True,
                      fangge_source_revision='f4cd7051b72c3814ed70e0239b88452531f7c942',
                      ws63_source_revision='3321eb9782c18ceaf8e6b7a1827272e2438fb582')
        o.check_install_pair(fault.signed, parked, paired)
        self.assertTrue(vendor_capture_pair_matches(fault.signed, parked))
        start, start_elf, follower_start, t_elf = o.MEDIA_PROFILES[o.HOST_START_SIGNED]
        both = dict(paired, signed=start.signed, elf=start_elf, flash_backup_sha=start.predecessor,
                    fangge_after=start.full, flash_range=[0x2d000,0x153000],
                    ws63_signed=follower_start[0], ws63_package=follower_start[1], ws63_elf=t_elf,
                    restore_309=o.PARKED_READBACK, readback_309_expected=o.START_READBACK,
                    start_methods_version=2, fangge_source_revision='333e87ada6ac101864feff8c78566758b915f912',
                    ws63_source_revision='ddcca71ede7382f557d607967f34ebe795579529')
        o.check_install_pair(start.signed, follower_start, both)
        self.assertTrue(vendor_capture_pair_matches(start.signed, follower_start))
        self.assertFalse(vendor_capture_pair_matches(start.signed, parked))
        self.assertFalse(vendor_capture_pair_matches(fault.signed, follower_start))
        for wrong in (dict(start_methods_version=1), dict(start_methods_version=2.0),
                      dict(flash_range=paired['flash_range']), dict(restore_309=o.REFRESH_READBACK),
                      dict(ws63_source_revision=paired['ws63_source_revision']), dict(ws63_reused=True),
                      dict(hi3372_trial='other'), dict(rounds=2), dict(retry=1)):
            with self.subTest(start=wrong), self.assertRaises(ValueError):
                o.check_install_pair(start.signed, follower_start, both | wrong)
        with self.assertRaises(ValueError):
            o.check_install_pair(fault.signed, parked, dict(paired, start_methods_version=2))
        with tempfile.TemporaryDirectory() as name, patch.object(o, 'ARTIFACTS', Path(name).resolve()):
            trial = o.ARTIFACTS/'fresh'
            trial.mkdir()
            (trial/'plan.json').write_text(json.dumps(both))
            ident = dict(image=follower_start[0], package_sha256=follower_start[1], readback_sha256=o.START_READBACK)
            receipt = dict(paired_ws63=ident, hi3372_signed_sha256=start.signed, ws63_deployment=str(trial),
                           hi3372_install_proof=str(trial/'flash3372'))
            o.check_refresh_receipt(trial, receipt)
            ident['readback_sha256'] = o.PARKED_READBACK
            with self.assertRaises(ValueError):
                o.check_refresh_receipt(trial, receipt)
            track = o.FANGGE_VENDOR_MEDIA_TRACK_PAIR
            self.assertTrue(vendor_capture_pair_matches(start.signed, track))
            self.assertFalse(vendor_capture_pair_matches(tail.signed, track))
            self.assertFalse(vendor_capture_pair_matches(fault.signed, track))
            current = dict(both, hi3372_trial=o.START_DEPLOYMENT, ws63_elf=o.TRACK_ELF,
                ws63_source_revision=o.TRACK_REVISION, ws63_signed=track[0], ws63_package=track[1],
                ws63_flash_range=[0x230000,0x3c3000], rx_event_track_version=1,
                restore_309=o.TRACK_PREIMAGE, readback_309_expected=o.TRACK_READBACK)
            o.check_install_pair(start.signed, track, current)
            wake = o.FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR
            self.assertTrue(vendor_capture_pair_matches(start.signed, wake))
            self.assertFalse(vendor_capture_pair_matches(fault.signed, wake))
            candidate = dict(current, ws63_elf=o.WAKE_ELF, ws63_source_revision=o.WAKE_REVISION,
                             ws63_signed=wake[0], ws63_package=wake[1], b2_ingress_version=1,
                             restore_309=o.TRACK_READBACK, readback_309_expected=o.WAKE_READBACK,
                             prior_window='hi3372-event-window-20261213', prior_fangge_phase=7)
            o.check_install_pair(start.signed, wake, candidate)
            query=o.FANGGE_VENDOR_MEDIA_QUERY_START_PAIR
            self.assertTrue(vendor_capture_pair_matches(start.signed,query))
            self.assertFalse(vendor_capture_pair_matches(fault.signed,query))
            fields=dict(ws63_trial=o.QUERY_START_TRIAL,ws63_deployment=o.QUERY_START_TRIAL,
                        ws63_signed=query[0],ws63_package=query[1],query_start_version=1,
                        ws63_elf=o.QUERY_START_ELF,ws63_source_revision=o.QUERY_START_REVISION,
                        restore_309=o.WAKE_READBACK,readback_309_expected=o.QUERY_START_READBACK,
                        prior_window=o.SED_TRIAL,prior_fangge_phase=4)
            o.check_install_pair(start.signed,query,candidate | fields)
            handoff_release=o.HOST_HANDOFF_RELEASE
            fresh=dict(signed=handoff_release.signed,elf=o.HOST_HANDOFF_ELF,ws63_reused=True,
                       flash_backup_sha=start.full,fangge_after=handoff_release.full,
                       original_309_deployment=o.QUERY_START_TRIAL,ws63_trial=o.HANDOFF_TRIAL,
                       hi3372_trial=o.HANDOFF_TRIAL,ws63_deployment=o.HANDOFF_TRIAL,
                       tx_handoff_version=1,fangge_source_revision=o.HANDOFF_REVISION,
                       prior_window=o.QUERY_START_TRIAL,prior_fangge_phase=7,
                       restore_309=o.QUERY_START_READBACK)
            handoff=candidate | fields | fresh
            self.assertTrue(vendor_capture_pair_matches(handoff_release.signed,query))
            o.check_install_pair(handoff_release.signed,query,handoff)
            self.check_rx_stamp(handoff)
            for key in fresh:
                with self.subTest(wrong_handoff=key), self.assertRaises(ValueError):
                    o.check_install_pair(handoff_release.signed,query,handoff | {key:None})
            for changed in (dict(tx_handoff_version=True),dict(media_txpd_trace=True),dict(txpd_pc=1),
                            dict(sed_map_trace_version=3),dict(bcpu_status_window=True)):
                with self.subTest(stop=changed), self.assertRaises(ValueError):
                    o.check_install_pair(handoff_release.signed,query,handoff | changed)
            with self.assertRaises(ValueError):
                o.check_install_pair(start.signed,query,candidate | fields | dict(tx_handoff_version=1))
            entries=dict(o.records_for(handoff_release.layout))
            self.assertEqual(len(entries),36)
            entries['tx-handoff'](bytes(240))
            entries['media-methods'](bytes(144))
            self.assertNotIn('tx-handoff',dict(o.records_for(start.layout)))
            for key in fields:
                with self.subTest(wrong_query=key),self.assertRaises(ValueError):
                    o.check_install_pair(start.signed,query,candidate | fields | {key:candidate.get(key)})
            with self.assertRaises(ValueError):
                o.check_install_pair(start.signed,wake,candidate | dict(query_start_version=1))
            changes = dict(ws63_trial=o.SED_TRIAL, ws63_deployment=o.SED_TRIAL, ws63_reused=True,
                           prior_window=o.WAKE_DEPLOYMENT, prior_fangge_phase=8,
                           original_309_deployment=o.WAKE_DEPLOYMENT, restore_309=o.WAKE_READBACK,
                           sed_map_trace_version=3, media_txpd_trace=True, diagnostic_only=True,
                           performance_eligible=False, txpd_pc=0x3c4fa, hits=1)
            sed = candidate | changes
            o.check_install_pair(start.signed, wake, sed)
            for key in changes:
                with self.subTest(wrong=key),self.assertRaises(ValueError):
                    o.check_install_pair(start.signed,wake,sed | {key:candidate.get(key)})
            for bad in (dict(hits=2),dict(hits=True),dict(vendor_schedule=True),dict(rf_samples=1)):
                with self.assertRaises(ValueError):
                    o.check_install_pair(start.signed,wake,sed | bad)
            with self.assertRaises(ValueError):
                o.check_install_pair(start.signed,track,current | changes)
            for k in ('ws63_elf','ws63_package','restore_309','readback_309_expected',
                      'b2_ingress_version','ws63_source_revision','prior_window','prior_fangge_phase'):
                with self.assertRaises(ValueError, msg=k):
                    o.check_install_pair(start.signed, wake, candidate | {k:current.get(k)})
            with self.assertRaises(ValueError):
                o.check_install_pair(start.signed, track, dict(current,b2_ingress_version=1))
            for k in ('hi3372_trial','ws63_flash_range','restore_309','readback_309_expected',
                      'ws63_elf','ws63_source_revision','rx_event_track_version','ws63_package'):
                with self.assertRaises(ValueError, msg=k):
                    o.check_install_pair(start.signed, track, current | {k:both.get(k)})
            with self.assertRaises(ValueError):
                o.check_install_pair(start.signed, follower_start, dict(both,rx_event_track_version=1))
            (trial/'plan.json').write_text(json.dumps(current))
            pre = trial/'preimage309'
            pre.mkdir()
            data = bytes(0x192000) + b'X'*4096
            (pre/'application.bin').write_bytes(data)
            (pre/'extension.bin').write_bytes(data[-4096:])
            ident = dict(image=track[0],package_sha256=track[1],readback_sha256=o.TRACK_READBACK,
                         verified_scope=current['ws63_flash_range'])
            pinned = dict(receipt,paired_ws63=ident,
                hi3372_install_proof=str(o.ARTIFACTS/o.START_DEPLOYMENT/'flash3372'))
            with self.assertRaises(ValueError):
                o.check_refresh_receipt(trial, pinned)
            with patch.object(o,'TRACK_PREIMAGE',hashlib.sha256(data).hexdigest()):
                current['restore_309'] = o.TRACK_PREIMAGE
                (trial/'plan.json').write_text(json.dumps(current))
                o.check_refresh_receipt(trial, pinned)
                for wrong in (dict(hi3372_install_proof=str(trial/'flash3372')),
                              dict(ws63_deployment=str(o.ARTIFACTS/o.START_DEPLOYMENT)),
                              dict(paired_ws63=dict(ident,verified_scope=both['ws63_flash_range'])),
                              dict(paired_ws63=dict(ident,readback_sha256=o.START_READBACK))):
                    with self.assertRaises(ValueError):
                        o.check_refresh_receipt(trial, pinned | wrong)
                (pre/'extension.bin').write_bytes(bytes(4096))
                with self.assertRaises(ValueError):
                    o.check_refresh_receipt(trial, pinned)
        decoder = dict(o.records_for(start.layout))['media-methods']
        self.assertEqual(decoder(bytes(144))['bytes'], 144)
        with self.assertRaises(ValueError):
            decoder(bytes(84))
        self.assertFalse(vendor_capture_pair_matches(fault.signed, refresh))
        self.assertFalse(vendor_capture_pair_matches(tail.signed, parked))
        for wrong in (dict(hi3372_trial='old'), dict(restore_309=o.FLOW_READBACK),
                      dict(fault_group=1), dict(parked_ingress=False), dict(credit_tail=False),
                      dict(ws63_reused=True), dict(readback_309_expected=o.REFRESH_READBACK)):
            with self.subTest(fault=wrong), self.assertRaises(ValueError):
                o.check_install_pair(fault.signed, parked, paired | wrong)
        with tempfile.TemporaryDirectory() as name, patch.object(o, 'ARTIFACTS', Path(name).resolve()):
            trial = o.ARTIFACTS/'fresh'
            trial.mkdir()
            (trial/'plan.json').write_text(json.dumps(paired))
            ident = dict(image=parked[0], package_sha256=parked[1], readback_sha256=o.PARKED_READBACK)
            receipt = dict(paired_ws63=ident, hi3372_signed_sha256=fault.signed, ws63_deployment=str(trial),
                           hi3372_install_proof=str(trial/'flash3372'))
            o.check_refresh_receipt(trial, receipt)
            with self.assertRaises(ValueError):
                o.check_refresh_receipt(trial, receipt | dict(hi3372_install_proof=str(trial/'old')))
        self.assertFalse(vendor_capture_pair_matches(clock.signed, refresh))
        for wrong in (final,dict(ws63_trial=o.TAIL_DEPLOYMENT),dict(hi3372_trial='fresh'),
                      dict(ws63_deployment='old'),dict(readback_309_expected=o.FLOW_READBACK),
                      dict(restore_309=o.REFRESH_READBACK),dict(projection_refresh=1),dict(ws63_elf=ws_elf)):
            with self.subTest(refresh=wrong), self.assertRaises(ValueError):
                o.check_install_pair(tail.signed, refresh, new | wrong)
        with self.assertRaises(ValueError):
            o.check_install_pair(clock.signed,refresh,new)
        with tempfile.TemporaryDirectory() as name, patch.object(o,'ARTIFACTS',Path(name).resolve()):
            trial=o.ARTIFACTS/'fresh'
            trial.mkdir()
            (trial/'plan.json').write_text(json.dumps(new))
            proof=o.ARTIFACTS/o.TAIL_DEPLOYMENT/'flash3372'
            ident=dict(image=refresh[0],package_sha256=refresh[1],readback_sha256=o.REFRESH_READBACK)
            receipt=dict(paired_ws63=ident,hi3372_signed_sha256=tail.signed,
                         hi3372_install_proof=str(proof),ws63_deployment=str(trial))
            o.check_refresh_receipt(trial,receipt)
            for swap in (dict(hi3372_install_proof=str(trial/'flash3372')),dict(ws63_deployment=str(proof.parent)),
                         dict(paired_ws63=dict(ident,readback_sha256=o.FLOW_READBACK))):
                with self.assertRaises(ValueError):
                    o.check_refresh_receipt(trial,receipt | swap)

        for key in final:
            with self.subTest(tail=key), self.assertRaises(ValueError):
                o.check_install_pair(tail.signed, follower, {k:v for k,v in final.items() if k!=key})
        for wrong in (dict(credit_tail=1), dict(credit_tail=False), dict(flash_backup_sha=clock.full),
                      dict(flash_range=fixed['flash_range']), dict(media_txpd_trace=True),
                      dict(bcpu_status_window=True), dict(ws63_reused=False), dict(retry=1)):
            with self.subTest(tail=wrong), self.assertRaises(ValueError):
                o.check_install_pair(tail.signed, follower, final | wrong)
        with self.assertRaises(ValueError):
            o.check_install_pair(clock.signed, follower, dict(fixed, credit_tail=True))
        self.assertNotIn('media-credit-tail', dict(o.records_for(clock.layout)))
        decode_tail = dict(o.records_for(tail.layout))['media-credit-tail']
        self.assertFalse(decode_tail(bytes(172))['initialized'])
        for size in (171, 173):
            with self.assertRaises(ValueError):
                decode_tail(bytes(size))
        for key in fixed:
            with self.subTest(clock=key), self.assertRaises(ValueError):
                o.check_install_pair(clock.signed, follower, {k:v for k,v in fixed.items() if k!=key})
        with self.assertRaises(ValueError):
            dict(o.records_for(clock.layout))['media-clock'](bytes(39))
        for key in run:
            with self.subTest(flow=key), self.assertRaises(ValueError):
                o.check_install_pair(flow.signed, follower, {k:v for k,v in run.items() if k!=key})
        for image,wrong in ((flow.signed,pair),(txpd.signed,follower)):
            self.assertFalse(vendor_capture_pair_matches(image,wrong))
            with self.assertRaises(ValueError):
                o.check_install_pair(image,wrong,run)
        decoder = dict(o.records_for(flow.layout))['media-completions']
        self.assertFalse(decoder(bytes(160))['initialized'])
        with self.assertRaises(ValueError):
            decoder(bytes(159))
        for key in probe:
            with self.subTest(trace=key), self.assertRaises(ValueError):
                o.check_install_pair(txpd.signed, pair, {k:v for k,v in probe.items() if k!=key})
        with self.assertRaises(ValueError):
            o.check_install_pair(release.signed,pair,dict(plan,media_txpd_trace=True))
        for key in plan:
            with self.subTest(key=key), self.assertRaises(ValueError):
                o.check_install_pair(release.signed,pair,dict(plan,**{key:1 if type(plan[key]) is bool else 'wrong'}))
        for signed, wrong in ((o.HOST_MEDIA_SIGNED,pair), (release.signed,o.FANGGE_VENDOR_MEDIA_PAIR)):
            self.assertFalse(vendor_capture_pair_matches(signed,wrong))
            with self.assertRaises(ValueError):
                o.check_install_pair(signed,wrong,plan)
        self.assertTrue(vendor_capture_pair_matches(release.signed,pair))
        for name,size in (('media-boundary',544),('first-tx-icb',400)):
            decoder = dict(o.records_for(release.layout))[name]
            self.assertFalse(decoder(bytes(size))['initialized'])
            with self.assertRaises(ValueError):
                decoder(bytes(size-1))

    def test_b2_wake_requires_both_physical_images_across_the_full_range(self):
        with tempfile.TemporaryDirectory() as name, patch.object(o,'ARTIFACTS',Path(name).resolve()):
            trial=o.ARTIFACTS/'candidate'
            old=b'A'*0x193000
            new=b'B'*0x193000
            before=trial/'preimage309/application.bin'
            after=trial/'readback309/application.bin'
            for path,data in ((before,old),(after,new)):
                path.parent.mkdir(parents=True)
                path.write_bytes(data)
            plan=dict(ws63_trial=trial.name,ws63_deployment=trial.name,hi3372_trial=o.START_DEPLOYMENT)
            pair=o.FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR
            proof=o.ARTIFACTS/o.START_DEPLOYMENT/'flash3372'
            digest=hashlib.sha256(new).hexdigest()
            identity=dict(image=pair[0],package_sha256=pair[1],verified_scope=[0x230000,0x3c3000],
                          readback_sha256=digest)
            with patch.object(o,'TRACK_READBACK',hashlib.sha256(old).hexdigest()), \
                 patch.object(o,'WAKE_READBACK',digest), \
                 patch.dict(o.REUSED_PEERS,{pair:(o.HOST_START_SIGNED,o.START_DEPLOYMENT,digest)}):
                o.check_refresh_deployment(trial,plan,identity,proof,trial)
                for path,data in ((before,old),(after,new)):
                    path.write_bytes(data[:-1]+b'X')
                    with self.assertRaises(ValueError):
                        o.check_refresh_deployment(trial,plan,identity,proof,trial)
                    path.write_bytes(data)

    def test_media_pair_requires_reciprocal_profile_and_bounded_records(self):
        item = o.HOST_MEDIA_RELEASE
        pair = o.FANGGE_VENDOR_MEDIA_PAIR
        plan = dict(signed=item.signed, elf=o.HOST_MEDIA_ELF, controller=o.HI3372_CONTROLLER_PIN,
            ws63_elf='5b54cb0ed214df77fcf0c78b05f2cd02765c49f3e3402af09fd89de1be2a44e4',
            ws63_signed=pair[0], ws63_package=pair[1], rounds=1, retry=0, source_seconds=None,
            nominal_source_ms=3000, rf_samples=0, capture_seconds=30, bcpu_status_window=False,
            host_paths=True, host_path_version=2, vendor_install=True, stock_bandwidth=1, query_media=True,
            flash_backup_sha=item.predecessor, fangge_after=item.full, vendor_schedule=False,
            flash_range=[0x2d000,0x151000], ws63_flash_range=[0x230000,0x3c2000],
            ws63_address='026300000309', opcode='0x2811', allocation=1)
        o.check_install_pair(item.signed, pair, plan)
        for key in plan:
            missing = plan.copy()
            del missing[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                o.check_install_pair(item.signed, pair, missing)
        for wrong in (o.FANGGE_VENDOR_GUARD_PAIR, o.FANGGE_VENDOR_INSTALL_PAIR):
            with self.assertRaises(ValueError):
                o.check_install_pair(item.signed, wrong, plan)
        records = dict(o.records_for(item.layout))
        self.assertFalse(records['media'](bytes(960))['initialized'])
        with self.assertRaises(ValueError):
            records['first-icb'](bytes(23))

    def test_guarded_host_pair_and_record_version(self):
        guard = o.HOST_GUARD_RELEASE
        pair = o.FANGGE_VENDOR_GUARD_PAIR
        plan = dict(signed=guard.signed, elf=o.HOST_GUARD_ELF, host_paths=True, host_path_version=2,
                    controller=o.HI3372_CONTROLLER_PIN, ws63_signed=pair[0], ws63_package=pair[1],
                    ws63_elf='8e2996f1d1b5616f41904ff4959c52f92d79478af4668ed86b06caef6da1cd8f',
                    capture_seconds=30, rounds=1, retry=0, rf_samples=0, source_seconds=0,
                    bcpu_status_window=False, vendor_schedule=False, vendor_install=True, stock_bandwidth=1,
                    flash_backup_sha=guard.predecessor, fangge_after=guard.full, flash_range=[0x2d000, 0x14c000],
                    ws63_address='026300000309', opcode='0x2811', allocation=1)
        o.check_install_pair(guard.signed, pair, plan)
        for key in plan:
            with self.subTest(key=key), self.assertRaises(ValueError):
                o.check_install_pair(guard.signed, pair, dict(plan, **{key:None}))
        with self.assertRaises(ValueError):
            o.check_install_pair(o.HOST_PATH_SIGNED, pair, plan)
        with self.assertRaises(ValueError):
            o.check_install_pair(guard.signed, o.FANGGE_VENDOR_INSTALL_PAIR, plan)
        with self.assertRaises(ValueError):
            o.check_install_pair(o.STOCK_PEER_GFSK_2M_SIGNED, pair, plan)
        for layout in o.HOST_PATH_LAYOUTS:
            version = 1 if layout == o.HOST_PATH_LAYOUT else 2
            records = dict(o.records_for(layout))
            self.assertEqual(len(records), {o.HOST_MEDIA_LAYOUT:24,o.HOST_ICB_LAYOUT:26,o.HOST_DOWN_LAYOUT:26,
                                            o.HOST_FLOW_LAYOUT:27,o.HOST_CLOCK_LAYOUT:28,o.HOST_TAIL_LAYOUT:29,
                                            o.HOST_FAULT_LAYOUT:35,o.HOST_START_LAYOUT:35,
                                            o.HOST_HANDOFF_LAYOUT:36,o.HOST_LEAD_LAYOUT:38,
                                            o.HOST_DISPATCH_LAYOUT:39,o.HOST_CANCEL_LAYOUT:39,
                                            o.GROUP_INSTALL_LAYOUT:40,o.MEMBER_CLOCK_LAYOUT:42,
                                            o.MEMBER_HISTORY_LAYOUT:44, o.MEMBER_QUEUE_LAYOUT:44, o.MEMBER_AUTH_LAYOUT:44,
                                            o.CCM_SELECTOR_LAYOUT:45}.get(layout,17))
            if layout == o.CCM_SELECTOR_LAYOUT:
                self.assertFalse(records['ccm-selector'](bytes(736))['initialized'])
                for length in (735,737):
                    with self.assertRaisesRegex(ValueError, 'truncated'):
                        records['ccm-selector'](bytes(length))
            decoder = records['host-paths']
            self.assertFalse(decoder(bytes(260))['initialized'])
            raw = bytearray(260)
            struct.pack_into('<13I',raw,0,0x50444350,version,260,1,3,8,0,0x105,0,0,0,0,0)
            self.assertTrue(decoder(raw)['initialized'])
            raw[4] = 3-version
            with self.assertRaisesRegex(ValueError, 'record version'):
                decoder(raw)

    def test_stock_phase_timeout_admits_retired_fixture_without_confirming_configuration(self):
        wire = bytes.fromhex('a10bfc0600050128000000')
        base = (0x314f4241, 1, 116, 40, 0, 1, 1, 1, 0, 50, 0, 0)
        for reason, body, expected in ((0x102, '0d000bfc0000', True), (0x102, '0d0007fc0000', False),
                                       (0, '0d000bfc0000', False)):
            retired = struct.pack('<IIII12s', 1, reason, 6, 1, bytes.fromhex(body))
            record = o.native_acb_offset_record(struct.pack('<12I28s28s11sx', *base, bytes(28), retired, wire))
            self.assertEqual(bool(o.stock_offset_timeout_retired(record)), expected)
            self.assertFalse(record['confirmed'])

    def test_stock_acb_offset_requires_matching_completion_and_native_retirement(self):
        body = bytes.fromhex('0bfc0100')

        def receipt(ready, retirement, ingress=body):
            def sample(reason, data):
                return struct.pack('<IIII12s', int(bool(data)), reason, len(data), int(bool(data)), data)
            return struct.pack('<12I28s28s11sx', 0x314f4241, 1, 116, 40, 0, 1, 1, 1, 0,
                               1 if ready else 50, ready, 0, sample(2, ingress), sample(0, retirement),
                               bytes.fromhex('a10bfc0600050128000000'))

        self.assertTrue(o.native_acb_offset_record(receipt(1, body))['confirmed'])
        self.assertFalse(o.native_acb_offset_record(receipt(0, body))['confirmed'])
        self.assertFalse(o.native_acb_offset_record(receipt(0, b''))['confirmed'])
        with self.assertRaisesRegex(ValueError, 'opened without a complete result'):
            o.native_acb_offset_record(receipt(1, b''))
        with self.assertRaisesRegex(ValueError, 'opened without a complete result'):
            o.native_acb_offset_record(receipt(1, body, bytes.fromhex('0bfc010f')))

    def test_stock_peer_schedule_verifies_each_command_and_cleanup(self):
        body = bytes.fromhex('02630000030901000800')
        header = struct.pack('<5I10s2x',0x31534350,1,256,1,0,body)

        def request(opcode, *, result=0, success=True, retired=True, wire_body=body):
            event = struct.pack('<HBB',opcode,1,result)
            ingress = struct.pack('<IIII12s',1,2,len(event),1,event)
            host = struct.pack('<IIII12s',1,0,len(event),1,event) if retired else bytes(28)
            wire = struct.pack('<BHH10sx',0xa1,opcode,len(wire_body),wire_body)
            return struct.pack('<10I28s28s16s',opcode,1,0,1,1,1,0,retired,success,0,ingress,host,wire)

        applied = request(0xfc20)
        cleared = request(0xfc22)
        record = o.native_peer_schedule_record(header+applied+cleared)
        self.assertTrue(record['set']['confirmed'])
        self.assertTrue(record['clear']['confirmed'])
        self.assertEqual(record['address'],'026300000309')
        self.assertFalse(o.native_peer_schedule_record(header+applied+request(
            0xfc22,result=6,success=False))['clear']['confirmed'])
        with self.assertRaisesRegex(ValueError,'without|lacks'):
            o.native_peer_schedule_record(header+request(0xfc20,wire_body=b'\x03'+body[1:])+cleared)
        with self.assertRaisesRegex(ValueError,'registration/clear order'):
            o.native_peer_schedule_record(header+request(0xfc20,retired=False,success=False)+cleared)

    def test_local_feature_witness_rejects_unknown_controller_and_short_application(self):
        offset = o.CODE_INFO.start
        application = bytes(offset) + struct.pack('<I', 0x4b0f2d2d) + b'A' * 68
        controller = bytes(offset) + struct.pack('<I', 0x4bf01e2d) + b'B' * 68
        with patch.object(o, 'HI3372_CONTROLLER_PIN', hashlib.sha256(controller).hexdigest()):
            self.assertEqual(o.local_feature_image_witnesses(application, controller),
                             {'acpu': application[offset:], 'bt': controller[offset:]})
            with self.assertRaisesRegex(ValueError, 'unexpected signed FangGe BT'):
                o.local_feature_image_witnesses(application, controller + b'X')
            with self.assertRaisesRegex(ValueError, 'invalid code information'):
                o.local_feature_image_witnesses(application[:-1], controller)

    def test_local_feature_receipt_requires_real_native_completion_and_retirement(self):
        request = bytes.fromhex('a103040000')
        wire = bytes.fromhex('02000e0003040100a3dfff07120000018001')
        def read(event, cause=0, malformed=0, ingress=1):
            data = struct.pack('<15I5s18sx', 0x464c4350, 1, 84, 1, 1, 1, 1, 1, 0, ingress,
                               len(event), 1, cause, 1, malformed, request, event)
            return o.local_features_record(data)
        result = read(wire)
        self.assertTrue(result['confirmed'])
        self.assertFalse(result['synchronous_unicast_g'])
        self.assertTrue(result['synchronous_unicast_t'])
        self.assertEqual(result['features'], wire[8:].hex())
        self.assertEqual(read(bytes.fromhex('020004000304010f'))['outcome'], 'controller_rejected')
        self.assertEqual(read(wire, cause=0x102)['outcome'], 'native_command_retirement_unverified')
        self.assertEqual(read(b'', cause=0x102, ingress=0)['outcome'], 'no_native_command_complete')
        self.assertEqual(read(wire, malformed=1)['outcome'], 'invalid_native_command_complete')
        self.assertEqual(read(bytes.fromhex('0200040003040100'))['outcome'], 'invalid_native_command_complete')

    def test_controller_result_preserves_native_prefix_and_absence(self):
        record = bytearray(192)
        struct.pack_into('<III', record, 0, 0x44474350, 3, len(record))
        struct.pack_into('<IIII12s', record, 136, 2, 0, 16, 1, bytes(range(12)))
        struct.pack_into('<IIII12s', record, 164, 1, 6, 6, 0, bytes(12))
        decoded = o.native_controller_record(record)
        self.assertEqual(decoded['set_result'], dict(events=2, reason=0, length=16,
                         prefix=bytes(range(12)).hex(), truncated=True))
        self.assertEqual(decoded['remove_result'], dict(events=1, reason=6, length=6, prefix=None, truncated=False))
        self.assertFalse(o.native_controller_record(bytes(192))['initialized'])
        record[176] = 2
        with self.assertRaisesRegex(ValueError, 'result presence'):
            o.native_controller_record(record)

    def test_transport_snapshot_separates_request_return_and_ingress(self):
        record = bytearray(336)
        struct.pack_into('<III', record, 0, 0x44474350, 4, len(record))
        wire = bytes.fromhex('a10128160008102700102700000100140014000100400140010000')
        struct.pack_into('<IIII28s', record, 192, 1, len(wire), 1, 0, wire)
        struct.pack_into('<IIII12s', record, 280, 1, 0x3001, 8, 1, bytes.fromhex('0128010008010101'))
        decoded = o.native_controller_record(record)
        self.assertEqual(decoded['set_transport'], dict(calls=1, length=len(wire), returns=1, status=0,
                         wire=wire.hex(), truncated=False))
        self.assertEqual(decoded['set_ingress'], dict(events=1, reason=0x3001, length=8,
                         prefix='0128010008010101', truncated=False))
        self.assertEqual(decoded['set_result']['events'], 0)
        self.assertIsNone(decoded['remove_transport']['status'])

    def test_fixed_snapshot_retains_full_transport_frame(self):
        record = bytearray(396)
        struct.pack_into('<III', record, 0, 0x44474350, 5, len(record))
        wire = b'\xa1\x11\x28\x24\0' + bytes(range(36))
        struct.pack_into('<IIII44s', record, 220, 1, len(wire), 1, 0, wire)
        struct.pack_into('<IIII12s', record, 340, 1, 0x3001, 8, 1, bytes.fromhex('1128010008010101'))
        decoded = o.native_controller_record(record)
        self.assertEqual(decoded['set_transport']['wire'], wire.hex())
        self.assertFalse(decoded['set_transport']['truncated'])
        self.assertEqual(decoded['set_ingress']['prefix'], '1128010008010101')

    def test_capability_release_binds_signed_bytes_tail_and_loader(self):
        sha = lambda data: hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            elf = path/'capabilities.elf'
            elf.write_bytes(b'caps elf')
            with patch.object(o, 'CAPS_ELF', sha(elf.read_bytes())):
                release = o.service_release(elf)
            self.assertEqual((release.layout, release.span, release.signed_size),
                             ('capabilities', 282*4096, 1152864))
            before = bytes([1])*release.span
            after = bytes([2])*release.signed_size + before[release.signed_size:]
            test_release = o.ServiceRelease('capabilities', sha(after[:release.signed_size]), release.signed_size,
                                            sha(before), sha(after), len(before))
            (path/'before.bin').write_bytes(before)
            (path/'after.bin').write_bytes(after)
            with patch.object(o, 'service_release', return_value=test_release), patch.object(o, 'verify_loader_receipt') as verify:
                self.assertEqual(o.service_install(path, elf), test_release)
                verify.assert_called_once_with(path, before, after, test_release.span)
                verify.reset_mock()
                (path/'before.bin').write_bytes(before[:0x118000])
                with self.assertRaises(ValueError):
                    o.service_install(path, elf)
                verify.assert_not_called()

    def test_tail_release_requires_exact_new_sector_and_full_span(self):
        self.check_extension(o.HOST_TAIL_RELEASE, 0x60011058, 0x151000, 3280)

    def test_start_release_requires_exact_new_sector_and_full_span(self):
        self.check_extension(o.HOST_START_RELEASE, 0x60011098, 0x152000, 2896)

    def test_handoff_retains_full_start_window_and_final_sector(self):
        self.check_extension(o.HOST_HANDOFF_RELEASE, 0x60011198, 0x152000, 2192)

    def check_extension(self, tail, cache, offset, preserved):
        from compare_capabilities import cache_address
        self.assertEqual(cache_address(tail.signed), cache)
        self.assertEqual(tail.span + 0x2d000 - offset, 4096)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            before = bytes(tail.span-4096) + b'\xff'*4096
            after = b'x'*tail.signed_size + before[tail.signed_size:]
            self.assertEqual(len(after) - tail.signed_size, preserved)
            mock_release = o.ServiceRelease(tail.layout, hashlib.sha256(after[:tail.signed_size]).hexdigest(),
                                            tail.signed_size, hashlib.sha256(before).hexdigest(),
                                            hashlib.sha256(after).hexdigest(), tail.span)
            (path/'before.bin').write_bytes(before)
            (path/'after.bin').write_bytes(after)
            with patch.object(o, 'service_release', return_value=mock_release), \
                    patch.object(o, 'HOST_TAIL_IMAGES', (*o.HOST_TAIL_IMAGES, mock_release.signed)), \
                    patch.object(o, 'HOST_MEDIA_IMAGES', (*o.HOST_MEDIA_IMAGES, mock_release.signed)), \
                    patch.object(o, 'verify_loader_receipt') as verify:
                for wrong in (before[-20480:], before[-4095:], bytes(4096)):
                    (path/'before-extension.bin').write_bytes(wrong)
                    with self.assertRaisesRegex(ValueError, 'extension'):
                        o.service_install(path, path/'test.elf')
                verify.assert_not_called()
                (path/'before-extension.bin').write_bytes(before[-4096:])
                receipt = dict(stage='preimage-confirmed', sha256=mock_release.predecessor,
                               extension_offset=offset, extension_bytes=4096,
                               extension_sha256=hashlib.sha256(before[-4096:]).hexdigest())
                for field in receipt:
                    (path/'events.jsonl').write_text(json.dumps(receipt | {field:None})+'\n')
                    with self.assertRaisesRegex(ValueError, 'extension receipt'):
                        o.service_install(path, path/'test.elf')
                verify.assert_not_called()
                (path/'events.jsonl').write_text(json.dumps(receipt)+'\n')
                self.assertEqual(o.service_install(path, path/'test.elf'), mock_release)
                verify.assert_called_once_with(path, before, after, tail.span)

    def test_capability_objects_include_cache_and_preserve_unstarted_phase(self):
        self.assertEqual([name for name, _ in o.records_for('capabilities')],
                         ['discovery', 'connection', 'services', 'capabilities', 'peer-cache'])
        self.assertEqual(o.capability_record(bytes(96)), dict(initialized=False, phase_name='not_started'))
        with self.assertRaises(ValueError):
            o.capability_record(bytes(95))
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, 'records_for', return_value=[('peer-cache', None)]):
            path = Path(tmp)
            (path/'peer-cache.bin').write_bytes(bytes(1731))
            with self.assertRaises(ValueError):
                o.read_objects(path, 'capabilities')
            (path/'peer-cache.bin').write_bytes(bytes(1732))
            self.assertEqual(o.read_objects(path, 'capabilities'), {'peer-cache_sha256': hashlib.sha256(bytes(1732)).hexdigest()})

    def test_reuse_installed_service_candidate_for_a_new_radio_window(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, 'ARTIFACTS', Path(tmp)):
            old = Path(tmp)/'installed'
            trial = Path(tmp)/'new-server-window'
            trial.mkdir()
            proof = old/'flash3372'
            self.assertEqual(o.service_deployment(old, proof, True), old)
            plan = dict(hi3372_trial=old.name, signed=o.SERVICE_SIGNED)
            (trial/'plan.json').write_text(json.dumps(plan))
            self.assertEqual(o.service_deployment(trial, proof, False), old)
            for path, check, change in [(proof, True, {}), (old/'first-boot', False, {}),
                                         (proof, False, dict(hi3372_trial=trial.name)),
                                         (proof, False, dict(signed='other'))]:
                (trial/'plan.json').write_text(json.dumps(dict(plan, **change)))
                with self.assertRaises(ValueError):
                    o.service_deployment(trial, path, check)

    def test_normal_reset_bound_to_b4_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            tx = o.RESET
            rx = b'\r\nReset device...\r\n' + bytes.fromhex('efbeadde0c00e11e5aa5dac7')
            proof = path / 'flash3372'
            record = dict(o.classify(rx), command='SEBOOT_RESET', reset_issued=True,
                          expected_sha256=o.SERVICE_FULL, offset=0x2d000, bytes=0x118000,
                          rx_sha256=hashlib.sha256(rx).hexdigest(), receipt=str(proof))
            (path/'result.json').write_text(json.dumps(record))
            (path/'tx.bin').write_bytes(tx)
            (path/'rx.uart').write_bytes(rx)
            self.assertEqual(o.normal_boot(path, proof), record['rx_sha256'])
            with self.assertRaises(ValueError):
                o.normal_boot(path, path/'another')
            (path/'rx.uart').write_bytes(rx[:-1])
            with self.assertRaises(ValueError):
                o.normal_boot(path, proof)

    def test_service_release_needs_matching_elf_and_completed_loader_readback(self):
        sha = lambda data: hashlib.sha256(data).hexdigest()
        before = bytes(0x118000)
        signed = bytes([0x11])*1146608
        after = signed + before[len(signed):]
        events = [dict(stage='loader-completed', result=0x5a),
                  dict(stage='readback-confirmed', bytes=len(after), sha256=sha(after))]
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(o, SERVICE_ELF=sha(b'elf'), FULL=sha(before),
                                                                 SERVICE_FULL=sha(after), SERVICE_SIGNED=sha(signed)):
            directory = Path(tmp)
            elf = directory/'application.elf'
            elf.write_bytes(b'elf')
            (directory/'before.bin').write_bytes(before)
            (directory/'after.bin').write_bytes(after)
            receipt = directory/'events.jsonl'
            receipt.write_text(''.join(json.dumps(e)+'\n' for e in events))
            o.service_install(directory, elf)
            for invalid in (events[:1], [dict(events[0], result=0xa5), events[1]],
                            [events[0], dict(events[1], bytes=len(after)-1)]):
                receipt.write_text(''.join(json.dumps(e)+'\n' for e in invalid))
                with self.assertRaises(ValueError):
                    o.service_install(directory, elf)
            receipt.write_text(''.join(json.dumps(e)+'\n' for e in events))
            (directory/'after.bin').write_bytes(after[:-1]+b'x')
            with self.assertRaises(ValueError):
                o.service_install(directory, elf)
            elf.write_bytes(b'other')
            with self.assertRaises(ValueError):
                o.service_install(directory, elf)

    def test_marker_identity_and_monotonic_bound(self):
        marker = dict(serial='23121309', text='[ACore] sle start announce in, adv_id:1', receipt_monotonic_ns=10)
        o.accept_marker(marker, 8, 15)
        for changed, armed, seen in [(marker, 11, 15), (marker, 8, 9), (marker, 8, 500000011),
                                     (dict(marker, serial='23121301'), 8, 15),
                                     (dict(marker, text='finished'), 8, 15)]:
            with self.assertRaises(ValueError):
                o.accept_marker(changed, armed, seen)

    def test_preflight_checks_stored_readback_bytes(self):
        data = bytes(1142976) + bytes([255]) * 3904
        full = hashlib.sha256(data).hexdigest()
        signed = hashlib.sha256(data[:1142976]).hexdigest()
        with tempfile.TemporaryDirectory() as tmp, patch.object(o, 'FULL', full), patch.object(o, 'SIGNED', signed):
            path = Path(tmp)
            record = dict(sha256=full, length=len(data), matches_expected=True,
                          signed_acpu_body_and_header_match=True, sector_tail_matches_original=True,
                          loop_resumed_after_each_read=True)
            (path/'result.json').write_text(json.dumps(record))
            for offset in range(0, len(data), 65536):
                (path/f'acpu-{offset:06x}.bin').write_bytes(data[offset:offset+65536])
            o.installed(path)
            (path/'acpu-110000.bin').write_bytes(b'corrupt')
            with self.assertRaises(ValueError):
                o.installed(path)
