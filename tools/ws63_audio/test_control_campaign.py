"""Trigger-only models; no reset/UART access. Uses the hardware tool's venv."""
import unittest
from control_campaign import both_streaming,current_boot,fault_reset_request


class FaultTriggerTest(unittest.TestCase):
    def test_exact_physical_fault_target_and_mutual_exclusion(self):
        for client,server in (('23121301','23121305'),('23121305','23121301')):
            self.assertEqual(fault_reset_request(client),(None,None))
            self.assertEqual(fault_reset_request(client,600),(server,600))
            self.assertEqual(fault_reset_request(client,None,600),(client,600))
            for a,b in ((49,None),(None,1001),(600,600)):
                with self.assertRaises(ValueError):fault_reset_request(client,a,b)
        with self.assertRaises(ValueError):fault_reset_request('unapproved',600)

    def test_requires_two_actual_public_start_completions(self):
        row=b'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0\n'
        self.assertTrue(both_streaming({'301':row,'305':row}))
        for data in ({'301':row}, {'301':row,'305':b'SERVICE_CHANNEL_READY'},
                     {'301':row,'305':row.replace(b'result=0',b'result=-8')},
                     {'301':row,'305':row.replace(b'op=3',b'op=2')},
                     {'301':row,'305':row.replace(b'state=4',b'state=3')}):
            self.assertFalse(both_streaming(data))

    def test_post_reset_boot_epoch_excludes_warm_uart_start(self):
        pcm=b'[AUDIOPCM] BOOT test\n';control=b'[AUDIOCTRL] BOOT test\n'
        start=b'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0\n'
        old=pcm+control+start
        for raw,offset in ((old,len(old)),(old+pcm,len(old)),(old+start,len(old)),
                           (old+pcm,0),(old+pcm+control,len(old))):
            self.assertFalse(both_streaming({s:current_boot(raw,offset,True) for s in ('301','305')}))
        raw=old+pcm+control+start
        epoch=current_boot(raw,len(old),True)
        self.assertEqual(epoch,control+start)
        self.assertTrue(both_streaming({'301':epoch,'305':epoch}))
        self.assertEqual(current_boot(raw+pcm,len(old),True),b'') # reboot before CTRL
        self.assertEqual(current_boot(old+control+start,len(old),True),b'') # missing PCM boot
        self.assertEqual(current_boot(old+control,len(old),False),control) # non-PCM tools

    def test_stop_fault_disconnect_or_partial_start_cannot_trigger(self):
        start=b'[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0\n'
        for raw in (start.rstrip(),start.replace(b'irq=0',b'irq=1'),
                    start+b'[AUDIOPCM] EVENT type=0 op=4 result=0 state=3 sync=0 generation=2 irq=0\n',
                    start+b'[AUDIOPCM] EVENT type=3 op=4 result=-3 state=7 sync=3 generation=1 irq=0\n',
                    start+b'[AUDIOCTRL] FAIL where=x\n',
                    start+b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=13 irq=0\n'):
            self.assertFalse(both_streaming({'301':start,'305':raw}))
        sync=start+b'[AUDIOPCM] EVENT type=2 op=3 result=0 state=4 sync=1 generation=1 irq=0\n'
        self.assertTrue(both_streaming({'301':start,'305':sync}))




class AcquisitionWindow(unittest.TestCase):
    def test_explicit_matching_pair_preserves_fault_and_completion_window(self):
        from control_campaign import acquisition_fixture,capture_stop_reason
        b={'pcm_recovery_experiment':True,'pcm_fail_acquisition':{'node':1,'after':0}}
        self.assertEqual(acquisition_fixture({'a':b,'b':dict(b)}),b['pcm_fail_acquisition'])
        for data in ({'a':b'[AUDIOCTRL] FAIL injected','b':b''},
                     {'a':b'[AUDIOCTRL] END','b':b'[AUDIOCTRL] END'}):
            self.assertIsNone(capture_stop_reason(data,True))
            self.assertIsNotNone(capture_stop_reason(data,False))
        self.assertIsNone(acquisition_fixture({'a':{},'b':{}}))
        for other in ({},dict(b,pcm_restart_experiment=True),dict(b,pcm_stop_test_node=2),
                      dict(b,pcm_recovery_experiment=False),dict(b,hci_fragment_probe=True),
                      dict(b,pcm_fail_acquisition={'node':1,'after':1})):
            with self.assertRaises(ValueError):acquisition_fixture({'a':b,'b':other})
        for step in (-1,7,None):
            bad=dict(b,pcm_fail_acquisition={'node':1,'after':step})
            with self.assertRaises(ValueError):acquisition_fixture({'a':bad,'b':bad})

class MediaLossWindow(unittest.TestCase):
    def test_matching_unmixed_pair_and_full_capture_window(self):
        from control_campaign import media_loss_fixture,capture_stop_reason
        b={'pcm_recovery_experiment':True,'pcm_media_loss_node':1}
        self.assertEqual(media_loss_fixture({'a':b,'b':b})['node'],1)
        self.assertIsNone(media_loss_fixture({'a':{},'b':{}}))
        for field in ('pcm_stop_test_node','pcm_restart_experiment','pcm_fail_acquisition','hci_fragment_probe'):
            with self.assertRaises(ValueError):media_loss_fixture({'a':b,'b':dict(b,**{field:True})})
        for value in (None,0,2,3,True,'1'):
            with self.assertRaises(ValueError):media_loss_fixture({'a':b,'b':dict(b,pcm_media_loss_node=value)})
        for value in (0,3,True):
            bad=dict(b,pcm_media_loss_node=value)
            with self.assertRaises(ValueError):media_loss_fixture({'a':bad,'b':bad})
        with self.assertRaises(ValueError):media_loss_fixture({'a':b,'b':dict(b,pcm_recovery_experiment=False)})
        self.assertIsNone(capture_stop_reason({'a':b'[AUDIOCTRL] FAIL injected','b':b'[AUDIOCTRL] END'},True))


class StartupManifest(unittest.TestCase):
    def test_normal_capture_checkpoints_each_reset_before_terminal_observation(self):
        import contextlib, hashlib, io, json, tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch
        import control_campaign as c

        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);out=root/'artifacts/ws63-audio/trial';builds=[]
            for n in (1,2):
                build=root/str(n);build.mkdir();builds.append(build)
                signed=b'model-only';(build/'ws63-audio-sign.bin').write_bytes(signed)
                m={'control_node':n,'files':{'ws63-audio-sign.bin':{'sha256':hashlib.sha256(signed).hexdigest()}}}
                (build/'manifest.json').write_text(json.dumps(m))

            def checkpoint():
                found=json.loads((out/'campaign.json').read_text())
                self.assertEqual(found['termination_reason'],'observation_active')
                return found

            launches=[]
            def reset(command, *, stdout, stderr):
                del command,stderr
                self.assertEqual(len(checkpoint()['reset_offsets']),len(launches))
                launches.append(len(launches))
                stdout.write(b'CAPTURE_RESET_ASSERTED\nCAPTURE_RESET_RELEASED\n')
                stdout.flush()
                return SimpleNamespace(pid=17+len(launches),poll=lambda:0,returncode=0)

            def interrupt(_):
                self.assertEqual(set(checkpoint()['reset_offsets']),{'23121301','23121305'})
                raise SystemExit(143)

            uart=MagicMock()
            uart.__enter__.return_value=uart
            uart.started=0;uart.data={'23121301':bytearray(), '23121305':bytearray()}
            uart.collect.side_effect=interrupt
            args=['campaign','trial','--node1-build',str(builds[0]),'--node2-build',str(builds[1])]
            with patch.object(c,'ROOT',root),patch.object(c,'repository_state',return_value={}), \
                 patch.object(c,'Session',return_value=uart),patch.object(c.subprocess,'Popen',side_effect=reset), \
                 patch.object(c,'held_reset_boundary',return_value={'offset':0}),patch('sys.argv',args), \
                 contextlib.redirect_stdout(io.StringIO()),self.assertRaises(SystemExit) as raised:
                c.main()
            self.assertEqual(raised.exception.code,143)
            self.assertEqual([e['exit'] for e in checkpoint()['reset_events']],[0,0])
            with self.assertRaisesRegex(ValueError,'no terminal observation'):
                c.analyze(out)
            self.assertFalse((out/'control-result.json').exists())

    def test20ms_peer_reset_preflight_runs_before_device_access(self):
        import contextlib,io,json,hashlib,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import control_campaign as c
        for change in ({},{'pcm_recovery_experiment':False},{'pcm_stop_test_node':1},
                       {'pcm_source_lead_us':5000},
                       {'pcm_source_lead_us':5000,'pcm_source_5ms_lead_experiment':True},
                       {'pcm_period_us':10000,'pcm_sdu_bytes':320,'pcm_20ms_experiment':False}):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);builds=[]
                for n in (1,2):
                    b=root/str(n);b.mkdir();builds.append(b)
                    (b/'ws63-audio-sign.bin').write_bytes(b'model-only')
                    m={'control_node':n,'pcm_session_audit':True,'pcm_recovery_experiment':True,
                       'pcm_period_us':20000,'pcm_sdu_bytes':640,'pcm_20ms_experiment':True,
                       'files':{'ws63-audio-sign.bin':{'sha256':hashlib.sha256(b'model-only').hexdigest()}}}
                    if n==2:m.update(change)
                    (b/'manifest.json').write_text(json.dumps(m))
                args=['campaign','trial','--node1-build',str(builds[0]),'--node2-build',str(builds[1]),
                      '--reset-client-after-stream-ms','300']
                with patch.object(c,'ROOT',root),patch.object(c,'repository_state',return_value={}), \
                     patch.object(c,'Session',side_effect=RuntimeError('model blocks device access')) as device, \
                     patch.object(c,'analyze',return_value={'pass':False}),patch('sys.argv',args), \
                     contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                    if change:
                        with self.assertRaises(SystemExit):c.main()
                        device.assert_not_called()
                        self.assertFalse((root/'artifacts/ws63-audio/trial').exists())
                    else:
                        self.assertEqual(c.main(),1);device.assert_called_once()
                        m=json.loads((root/'artifacts/ws63-audio/trial/campaign.json').read_text())
                        self.assertFalse(m['fault_injection'].get('executed'))
                        self.assertTrue(all(b['pcm_period_us']==20000 for b in m['expected_boards'].values()))

    def test_actual_cli_preserves_build_policy_and_rejects_mixed_before_device(self):
        import contextlib,io,json,hashlib,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import control_campaign as c
        for policies in (('ready-gate','ready-gate'),('legacy-delay','legacy-delay'),
                         ('ready-gate','legacy-delay')):
            with tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);builds=[]
                for n,policy in enumerate(policies,1):
                    b=root/str(n);b.mkdir();builds.append(b)
                    (b/'ws63-audio-sign.bin').write_bytes(b'model-only')
                    (b/'manifest.json').write_text(json.dumps({'control_node':n,
                        'pcm_session_audit':True,'pcm_startup':policy,'files':{
                        'ws63-audio-sign.bin':{'sha256':hashlib.sha256(b'model-only').hexdigest()}}}))
                args=['campaign','trial','--node1-build',str(builds[0]),'--node2-build',str(builds[1])]
                with patch.object(c,'ROOT',root),patch.object(c,'repository_state',return_value={}), \
                     patch.object(c,'Session',side_effect=RuntimeError('model blocks device access')) as device, \
                     patch.object(c,'analyze',return_value={'pass':False}), \
                     patch('sys.argv',args),contextlib.redirect_stdout(io.StringIO()), \
                     contextlib.redirect_stderr(io.StringIO()):
                    if policies[0]!=policies[1]:
                        with self.assertRaises(SystemExit):c.main()
                        device.assert_not_called()
                        self.assertFalse((root/'artifacts/ws63-audio/trial').exists())
                    else:
                        self.assertEqual(c.main(),1)
                        device.assert_called_once()
                        m=json.loads((root/'artifacts/ws63-audio/trial/campaign.json').read_text())
                        self.assertEqual([v['pcm_startup'] for v in m['expected_boards'].values()],list(policies))
                        self.assertEqual(m['termination_reason'],'exception')


if __name__=='__main__':unittest.main()
