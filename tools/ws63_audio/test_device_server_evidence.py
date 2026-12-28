"""Synthetic server observation/build guards, not hardware or PCM acceptance."""
import json
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import build_audio
import prepare_overlay
from discovery_evidence import server_board,board,query_campaign,handoff_retirement
from test_device_connect_evidence import captured_fixture
from test_discovery_evidence import fixture as radio_fixture
from test_peer_discovery_evidence import fixture as peer_fixture

def fixture():
    radio=radio_fixture(2).replace(b'generation=7',b'generation=1').replace(b'version=1',b'version=3').replace(b'no_connect=1',b'no_connect=0')
    radio=radio.replace(b'stops=1 disabled=1 terminated=0',b'stops=0 disabled=0 terminated=1').replace(b'stop=6000200',b'stop=0')
    build=b'[AUDIOCTRL] DEVICE_SERVER_BUILD version=1 one_campaign=1 known_peer_only=1 scope=standard-advertisement-parent-query-not-PCM irq=0\n'
    watch=b'[AUDIOCTRL] PREBIND_WATCH generation=1 irq=0\n'
    parent=b'[AUDIOCTRL] DEVICE_SERVER_HANDOFF version=1 generation=1 parent=0 type=0 address=026300000001 callback_us=3000000 handoff_us=6000300 known_peer_only=1 radio_removed=1 scope=actual-parent-not-authentication-or-PCM irq=0\n'
    peer=peer_fixture().replace(b'begin_us=1000',b'begin_us=6000400').replace(b'finished_us=50000',b'finished_us=6049400')
    return build+watch+radio+parent+peer

def deferred_fixture():
    data=fixture().replace(b'DEVICE_SERVER_BUILD version=1',b'DEVICE_SERVER_BUILD version=2').replace(
        b'known_peer_only=1 scope=standard-advertisement',b'known_peer_only=1 output=after-parent-retired scope=standard-advertisement')
    radio=b''.join(l for l in data.splitlines(True) if l.startswith(b'[AUDIODISC] '))
    parent=next(l for l in data.splitlines(True) if b'DEVICE_SERVER_HANDOFF ' in l)
    data=b''.join(l for l in data.splitlines(True) if not l.startswith(b'[AUDIODISC] ') and b'DEVICE_SERVER_HANDOFF ' not in l)
    parent=parent.replace(b'version=1',b'version=2').replace(b'known_peer_only=1',b'report_us=7000000 deferred=1 known_peer_only=1').replace(
        b'actual-parent-not-authentication-or-PCM',b'owned-parent-snapshot-not-live')
    return data+radio+parent


class DeviceServerEvidence(unittest.TestCase):
    def test_child_initialization_order_is_bounded_to_the_real_owner(self):
        name='ws63_parent_crypto_install_iob'
        nm=f'00290000 0000000c T {name}\n'
        entry=f'00290000 <{name}>:\n'
        enable='290000: 0000007b  jal16 138ec2 <encrypt_enable_ccmctr_enc>\n'
        key='290004: 0000007b  jal16 138ea6 <encrypt_set_ccmctr_session_key>\n'
        iv='290008: 0000007b  jal16 138e8a <encrypt_set_ccmctr_initial_vector>\n'
        body=entry+enable+key+iv
        expected=(0x138ec2,0x138ea6,0x138e8a)
        self.assertEqual(build_audio.child_init_order(body+iv.replace('290008','29000c'),nm),expected)
        for wrong in (body.replace('jal16','j16'),body.replace('138e8a','138eaa'),
                      body.replace('290008','29000c'),body.replace('session_key','other'),
                      body+body,entry+enable+key+iv+iv):
            self.assertNotEqual(build_audio.child_init_order(wrong,nm),expected)

    def test_length_call_is_scoped_to_one_native_iob_relocation(self):
        data=('RELOCATION RECORDS FOR [.text.evt_task_gle_iob_process_rx_desc_isr]:\n'
              '00000128 R_RISCV_CALL evt_task_gle_get_rx_length\n')
        self.assertEqual(prepare_overlay.iob_length_relocation(data)['offset'],0x128)
        for bad in (data+data,data.replace('iob','acb'),data.replace('128','124'),
                    data.replace('CALL','RELAX'),data.replace('evt_task_gle_get_rx_length','ws63_query_iob_rx_length')):
            with self.assertRaises(ValueError):
                prepare_overlay.iob_length_relocation(bad)

    def test_length_link_requires_real_call_zero_test_and_content_tail(self):
        asm='''00001000 <native_evt_task_gle_iob_process_rx_desc_isr>:
 1114: cad360ef jal ra,2000 <ws63_query_iob_rx_length>
 1118: f00509e3 beqz a0,102a <native_evt_task_gle_iob_process_rx_desc_isr+0x2a>
 111c: 866e mv a2,s11
 111e: 85ea mv a1,s10
 1120: 855e mv a0,s7
 1122: 80d0 pop {ra,s0-s11},64
 1124: 9933706f j 3000 <evt_task_gle_iob_process_rx_content_isr>
00002000 <ws63_query_iob_rx_length>:
 2000: 000000ef jal ra,4000 <evt_task_gle_get_rx_length>
00003000 <evt_task_gle_iob_process_rx_content_isr>:
00004000 <evt_task_gle_get_rx_length>:
'''
        nm='00002000 00000004 T ws63_query_iob_rx_length\n'
        self.assertTrue(build_audio.query_rx_length_link(asm,nm))
        for bad in (asm.replace('beqz','bnez'),asm.replace('ra,2000','ra,12000'),
                    asm.replace('j 3000','j 3004'),asm.replace('2000:','2004:')):
            self.assertFalse(build_audio.query_rx_length_link(bad,nm))

    def test_turn_overlay_rejects_foreign_owners_before_extracting(self):
        with patch.object(Path,'mkdir',side_effect=AssertionError('attempted to extract')):
            for opts in ({'query_media':False}, {'rx_event_observation':True},
                         {'native_config':False}, {'parent_crypto':False}, {'vendor_turn':1}):
                flags=dict(standard_llcp=True,native_config=True,parent_crypto=True,
                           query_media=True,vendor_turn=True)
                with self.subTest(opts=opts), self.assertRaises(ValueError):
                    prepare_overlay.prepare(Path('unreachable'),**(flags | opts))

    def test_vendor_install_requires_the_frozen_secure_query(self):
        query = ('--control-node 2 --service-db --service-properties --service-config --service-channel '
                 '--pcm-session --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 '
                 '--device-discovery --peer-discovery --device-server --device-server-peer eeef339b8d5c '
                 '--query-responder --query-responder-passive-mtu --query-source-config --query-peer-source '
                 '--query-native-parent --query-native-auth --query-native-open --pcm-secure '
                 '--device-server-address 026300000309 --query-vendor-context').split()
        install = query + ['--query-vendor-install']
        control = install + ['--query-peer-control']
        media = control + ['--query-media']
        child = media + ['--vendor-child-map']
        sampled = child + ['--vendor-rx-base']
        tx_pd = sampled + ['--vendor-tx-pd']
        b2_map = tx_pd + ['--vendor-b2-map']
        readback = b2_map + ['--vendor-install-check']
        links = readback + ['--vendor-link-check']
        iv_last = links + ['--vendor-iv-last']
        edge = iv_last + ['--vendor-tx-retire','--vendor-rxpd-window']
        parent_iv = edge + ['--vendor-ac1','--vendor-parent-iv']
        selector = edge + ['--vendor-ac1','--vendor-ccm-selector']
        stock = edge + ['--vendor-ac2','--vendor-ccm-selector']
        bmic = stock + ['--vendor-rx-guard','--vendor-bmic-input']
        # Stop at the first output operation, before creating files or calling the SDK.
        with patch.object(Path,'mkdir',side_effect=RuntimeError('validated')) as mkdir:
            valid = (query, install, control, media, child, sampled, tx_pd, b2_map, readback, links, iv_last,
                     iv_last + ['--vendor-tx-retire'],edge,edge+['--vendor-ac1'],parent_iv,selector,stock,
                     stock + ['--vendor-rx-guard'],bmic,bmic + ['--vendor-flush-first'],bmic+['--query-restart'],
                     bmic+['--query-restart','--vendor-turn'],
                     bmic+['--query-restart','--vendor-turn','--pcm-retired-output-pacing'],
                     bmic+['--vendor-flush-first','--sle-only-boot'])
            for args in valid:
                with patch.object(sys,'argv',['build_audio.py','candidate']+args):
                    with self.assertRaisesRegex(RuntimeError, '^validated$'):
                        build_audio.main()
            self.assertEqual(mkdir.call_count, len(valid))
            mkdir.reset_mock()
            def reject(args):
                with self.subTest(args=args), patch.object(sys,'argv',['build_audio.py','candidate']+args), \
                        contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as stop:
                        build_audio.main()
                    self.assertEqual(stop.exception.code, 2)
            turn=bmic+['--query-restart','--vendor-turn']
            for other in (install, media, bmic, bmic+['--query-restart'], turn+['--pcm-cold-control']):
                reject(other+['--pcm-retired-output-pacing'])
            for key in ('--vendor-rx-guard','--vendor-tx-retire','--vendor-rxpd-window',
                        '--vendor-tx-pd','--query-restart','--vendor-bmic-input','--pcm-secure'):
                reject([a for a in turn if a!=key])
            for extra in ('--sle-only-boot','--vendor-flush-first','--pcm-1440-session','--pcm-restart'):
                reject(turn+[extra])
            for other in ([],edge,selector,parent_iv,stock[:-1]):
                reject(other + ['--vendor-rx-guard'])
            for other in (install,media,stock,bmic,bmic+['--query-restart']):
                reject(other + ['--sle-only-boot'])
            isolated=bmic+['--vendor-flush-first','--sle-only-boot']
            for required in ('--pcm-secure','--query-native-auth','--vendor-ccm-selector','--vendor-b2-map'):
                reject([x for x in isolated if x!=required])
            reject(isolated+['--pcm-tx-unaligned-probe'])
            reject(isolated+['--query-restart'])
            reject([x if x!='026300000309' else '026300000305' for x in isolated])
            reject(['--query-peer-control'])
            reject(query + ['--query-peer-control'])
            reject(['--query-media'])
            reject(install + ['--query-media'])
            reject(query + ['--query-peer-control','--query-media'])
            reject(['--vendor-child-map'])
            reject(control + ['--vendor-child-map'])
            reject(['--vendor-rx-base'])
            reject(media + ['--vendor-rx-base'])
            reject(['--vendor-tx-pd'])
            reject(child + ['--vendor-tx-pd'])
            reject(['--vendor-b2-map'])
            reject(sampled + ['--vendor-b2-map'])
            reject(['--vendor-install-check'])
            reject(tx_pd + ['--vendor-install-check'])
            reject(readback + ['--pcm-restart'])
            reject(['--vendor-link-check'])
            reject(b2_map + ['--vendor-link-check'])
            reject(links + ['--pcm-restart'])
            reject(['--vendor-iv-last'])
            reject(readback + ['--vendor-iv-last'])
            reject(links + ['--vendor-tx-retire'])
            reject(['--vendor-tx-retire'])
            reject(['--vendor-parent-iv'])
            reject(['--vendor-bmic-input'])
            reject(['--vendor-flush-first'])
            reject(['--query-restart'])
            reject(stock + ['--query-restart'])
            for missing in ('--pcm-secure','--query-media','--vendor-bmic-input','--vendor-tx-retire'):
                reject([arg for arg in bmic if arg!=missing]+['--query-restart'])
            for extra in ('--vendor-flush-first','--pcm-restart','--pcm-stop-cancel','--vendor-receipt'):
                reject(bmic+['--query-restart',extra])
            reject(stock+['--vendor-rx-guard','--vendor-flush-first'])
            reject([arg for arg in bmic if arg!='--vendor-tx-retire']+['--vendor-flush-first'])
            reject(bmic+['--vendor-flush-first','--vendor-receipt'])
            reject(stock + ['--vendor-bmic-input'])
            reject(bmic + ['--vendor-receipt'])
            reject(bmic + ['--vendor-parent-iv'])
            reject([x for x in bmic if x!='--pcm-secure'])
            reject([x for x in bmic if x!='--vendor-ac2'])
            reject(['eeef339b8d5d' if x=='eeef339b8d5c' else x for x in bmic])
            reject(edge + ['--vendor-parent-iv'])
            reject(['--vendor-ccm-selector'])
            reject(edge + ['--vendor-ccm-selector'])
            reject(parent_iv + ['--vendor-ccm-selector'])
            reject(['--vendor-ac2'])
            reject(edge + ['--vendor-ac2'])
            for additional in ('--vendor-ac1', '--vendor-parent-iv', '--parent-protection-probe',
                               '--pcm-wrong-key-role 1', '--pcm-gfsk2m-ac1'):
                reject(stock+additional.split())
            for missing in ('--vendor-iv-last','--vendor-link-check','--vendor-install-check',
                            '--vendor-rxpd-window','--query-media','--query-responder-passive-mtu'):
                reject([arg for arg in stock if arg!=missing])
            for missing in ('--pcm-secure','--query-native-auth','--query-media','--vendor-iv-last'):
                reject([arg for arg in parent_iv if arg!=missing])
            reject(parent_iv+['--pcm-restart'])
            reject([arg if arg!='026300000309' else '026300000301' for arg in parent_iv])
            for profile in valid[1:]:
                for option in ('--query-vendor-context', '--query-native-auth', '--pcm-secure', '--query-peer-source',
                               '--query-native-open', '--query-source-config', '--peer-discovery'):
                    reject([arg for arg in profile if arg != option])
                for wrong in ('--control-node 1', '--device-server-address 026300000305',
                              '--device-server-peer eeef339b8d5d', '--pcm-client-radio-role T', '--vendor-b2-probe',
                              '--pcm-body-periodic', '--pcm-body-transport', '--pcm-duration-ms 3000',
                              '--peer-session', '--pcm-restart', '--pcm-recovery', '--parent-fresh-pair',
                              '--pcm-20ms-experiment', '--pcm-1440-session', '--pcm-psk4m', '--pcm-receive-cache-ms 20',
                              '--iob-open-lead-events 40', '--parent-timeout-ms 2000', '--map-update'):
                    reject(profile+wrong.split())
            mkdir.assert_not_called()

    def test_stock_ac2_requires_unchanged_policy_and_no_setter(self):
        ready=b'[AUDIOCTRL] QUERY_SUITE_READY version=1 generation=%u query=1c07 status=0 masks='
        image=ready+b'03030302 readback=1 irq=0\r\n\0[AUDIOCTRL] QUERY_SUITE_SELECTED version=1 '
        marks=build_audio.vendor_suite_markers
        self.assertTrue(marks(image,False,True))
        self.assertTrue(marks(image.replace(b'03030302',b'01010302'),True,False))
        self.assertTrue(marks(b'',False,False))
        for ac1,ac2 in ((True,True),(True,False),(False,False)):
            self.assertFalse(marks(image,ac1,ac2))
        for bad in (b'',image*2,image[:-1],image.replace(b'03030302',b'01010302')):
            self.assertFalse(marks(bad,False,True))
        link=build_audio.ac2_responder_link
        with patch.object(build_audio,'cold_control_call_witness',return_value=True) as witness:
            self.assertTrue(all(link('','').values()))
            for symbol in ('ws63_native_hci_select_ac1','ws63_native_hci_ac1_current',
                           'uapi_gle_set_secu_params','sapi_gle_set_security_params','gle_sm_set_security_params'):
                self.assertFalse(all(link('',f'00004400 00000006 T {symbol}.isra.0\n').values()))
            witness.side_effect=lambda asm,caller,callee: caller!='gle_hci_command_remove'
            self.assertFalse(all(link('','').values()))

    def test_peer_control_link_requires_the_correct_callers_and_sized_instructions(self):
        targets = ('audio_service_properties_query_peer_source', 'audio_service_catalog_peer_control',
                   'ws63_audio_control_poll', 'audio_service_session_bind_remote_source', 'ws63_native_ssap_events')
        nm = ''.join(f'{0x100+i*4:08x} 00000004 T {name}\n' for i,name in enumerate(targets))
        asm = ''.join(f'{0x100+i*4:08x} <{name}>:\n' +
                      (f' {0x100+i*4:x}: 000000ef jal ra,{0x104+i*4:x} <{targets[i+1]}>\n'
                       if i in (0,2,3) else '') for i,name in enumerate(targets))
        good = build_audio.query_peer_control_link(asm, nm)
        self.assertEqual(len(good), 3)
        self.assertTrue(all(good.values()))
        self.assertFalse(all(build_audio.query_peer_control_link(asm, nm, media=True).values()))
        for bad in (asm.replace('100:','104:'),asm.replace('108:','10c:'),asm.replace('10c:','110:'),
                    asm.replace('ra,104','ra,108'),asm.replace('jal ra','lw ra')):
            self.assertFalse(all(build_audio.query_peer_control_link(bad, nm).values()))

    def test_query_media_requires_follower_attach_and_task_service(self):
        calls = {
            'audio_service_properties_query_peer_source':('audio_service_catalog_peer_control',),
            'audio_service_session_bind_remote_source':('ws63_native_ssap_events','audio_service_properties_peer_sink'),
            'ws63_audio_control_poll':('audio_service_session_bind_remote_source','query_media_attach',
                                       'audio_pcm_endpoint_poll','audio_ws63_host_flush_submissions',
                                       'fault_endpoint_parked_report'),
            'fault_endpoint_parked_report':('query_open_ingress_report',),
            'query_media_attach':('audio_service_session_parent_prepare','audio_ws63_host_attach',
                                  'audio_pcm_endpoint_attach'),
            'audio_ws63_host_attach':('audio_session_backend_attach',),
        }
        names = list(dict.fromkeys([*calls, *(target for group in calls.values() for target in group)]))
        addresses = {name:0x100+i*32 for i,name in enumerate(names)}
        nm = ''.join(f'{start:08x} 00000020 T {name}\n' for name,start in addresses.items())
        lines = []
        for name,start in addresses.items():
            lines.append(f'{start:08x} <{name}>:\n')
            for i,callee in enumerate(calls.get(name,())):
                lines.append(f' {start+i*4:x}: 000000ef jal ra,{addresses[callee]:x} <{callee}>\n')
        asm = ''.join(lines)
        checks = build_audio.query_peer_control_link(asm, nm, media=True)
        self.assertTrue(all(checks.values()), checks)
        # The pre-host retire site cannot stand in for the attached fault.
        old = asm.replace('<fault_endpoint_parked_report>:', '<retire_prehost_control>:')
        self.assertFalse(build_audio.query_peer_control_link(old, nm, media=True)[
            'fault_endpoint_parked_report->query_open_ingress_report'])
        for line in lines:
            if 'jal ra' in line:
                with self.subTest(line=line):
                    bad = asm.replace(line, line.replace('jal ra','lw ra'))
                    self.assertFalse(all(build_audio.query_peer_control_link(bad, nm, media=True).values()))

    def test_explicit_server_peer_requires_exact_public_parent(self):
        peer='1175a496ea17'
        data=deferred_fixture().replace(b'address=026300000001 callback',b'address='+peer.encode()+b' callback')
        self.assertTrue(server_board(data,peer.upper())['observation_pass'])
        self.assertFalse(server_board(data)['observation_pass'])
        self.assertFalse(server_board(deferred_fixture(),peer)['observation_pass'])
        self.assertFalse(server_board(data.replace(b'type=0 address='+peer.encode(),b'type=1 address='+peer.encode()),peer)['observation_pass'])
        for invalid in ('', '000000000000', 'ffffffffffff', '026300000002'):
            with self.assertRaises(ValueError):
                server_board(data,invalid)

    def test_complete_query_is_not_pairing_or_pcm(self):
        r=server_board(fixture());self.assertTrue(r['observation_pass'],r)
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['pairing_proven']);self.assertFalse(r['PCM_delivery_proven'])
        self.assertFalse(board(fixture(),2)['observation_pass']) # original radio-only verdict is preserved

    def test_deferred_server_keeps_event_time_and_requires_real_retirement_order(self):
        data=deferred_fixture();r=server_board(data);self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['parent']['handoff_us'],6000300);self.assertEqual(r['parent']['report_us'],7000000)
        self.assertFalse(r['full_acceptance'])
        for a,b in ((b'deferred=1',b'deferred=0'),(b'report_us=7000000',b'report_us=6000300'),
            (b'output=after-parent-retired',b'output=live'),(b'owned-parent-snapshot-not-live',b'actual-parent-not-authentication-or-PCM')):
            self.assertFalse(server_board(data.replace(a,b))['observation_pass'],a)
        line=next(l for l in data.splitlines(True) if b'DEVICE_SERVER_HANDOFF ' in l)
        self.assertFalse(server_board(line+data.replace(line,b''))['observation_pass'])

    def test_actual_terminal_remove_and_known_identity_required(self):
        for old,new in ((b'terminated=1',b'terminated=0'),(b'removed=1',b'removed=0'),
            (b'queued=0',b'queued=1'),(b'control_drops=0',b'control_drops=1'),
            (b'address=026300000001',b'address=026300000003'),(b'parent=0',b'parent=1'),
            (b'known_peer_only=1',b'known_peer_only=0'),(b'handoff_us=6000300',b'handoff_us=3000000')):
            self.assertFalse(server_board(fixture().replace(old,new))['observation_pass'],old)
        for tag in (b'DEVICE_SERVER_BUILD ',b'DEVICE_SERVER_HANDOFF ',b'PREBIND_WATCH '):
            line=next(x for x in fixture().splitlines(True) if tag in x)
            for altered in (b'',line+line,line.replace(b' irq=0',b' irq=0 extra=1'),line.replace(b' irq=0',b' irq=0 irq=0')):
                self.assertFalse(server_board(fixture().replace(line,altered))['observation_pass'],(tag,altered))

    def test_invalid_builds_cannot_create_output(self):
        flags=['--control-node','2','--service-db','--service-properties','--service-config','--service-channel',
               '--pcm-session','--startup-policy','ready-gate','--device-discovery','--peer-discovery','--device-server']
        invalid=[['--device-server'],[x for x in flags if x!='--peer-discovery'],[x for x in flags if x!='--device-discovery'],
                 flags+['--device-connect'],flags+['--peer-session'],flags+['--pcm-secure'],flags+['--pcm-duration-ms','3000']]
        wrong=flags.copy();wrong[1]='1';invalid.append(wrong)
        with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)):
            for args in invalid:
                with patch.object(sys,'argv',['build_audio.py','rejected-model']+args),contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as e:build_audio.main()
                self.assertEqual(e.exception.code,2);self.assertFalse((Path(folder)/'artifacts').exists())

    def test_query_capture_cannot_downgrade_media_or_radio_only(self):
        from pcm_profile import discovery_query_capture_profile,campaign_profile
        fmt=dict(sample_rate_hz=16000,interval_us=10000,sdu_bytes=320,bits=16,channels=1,signed_samples=1,little_endian=1)
        base=dict(peer_discovery_only=True,peer_discovery_version=1,pcm_session_audit=False,
            service_channel_audit=False,device_discovery_only=False,pcm_secure_experiment=False,pcm_format=fmt,
            radio_frame_contract_version=1,radio_buffer_contract_version=1)
        pair={1:dict(base,node=1,device_discovery_radio_version=2,device_connect_version=2,device_server_version=0),
              2:dict(base,node=2,device_discovery_radio_version=3,device_connect_version=0,device_server_version=1)}
        self.assertEqual(discovery_query_capture_profile(pair),(10000,320,False))
        for v in (1,2,True):
            changed={k:dict(b,radio_native_review_version=v) for k,b in pair.items()}
            if type(v) is int and v==1:
                self.assertEqual(discovery_query_capture_profile(changed),(10000,320,False))
            else:
                with self.assertRaises(ValueError):discovery_query_capture_profile(changed)
        with self.assertRaises(ValueError):campaign_profile(pair) # ordinary gate stays strict
        for key,value in [('pcm_session_audit',True),('service_channel_audit',True),('pcm_secure_experiment',True),
            ('device_discovery_only',True),('peer_session_version',1),('pcm_body_periodic_version',1),
            ('pcm_restart_experiment',True),('iob_parameter_exchange_version',1),('security_hci_owner_version',1),
            ('device_server_version',True),('radio_frame_contract_version',False),
            ('radio_native_review_version',1)]:
            changed={1:dict(pair[1]),2:{**pair[2],key:value}}
            with self.assertRaises(ValueError):discovery_query_capture_profile(changed)

    def test_paired_reset_and_build_scope_are_independently_verified(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);expected={};boundaries={};offsets={};events=[]
            for node,sn,data in ((1,'23121301',captured_fixture()),(2,'23121305',fixture())):
                b=root/str(node);b.mkdir();fmt=dict(sample_rate_hz=16000,interval_us=10000,sdu_bytes=320,bits=16,channels=1,signed_samples=1,little_endian=1)
                e=dict(node=node,build=str(b),image_sha256='0'*64,peer_discovery_only=True,peer_discovery_version=1,
                    pcm_session_audit=False,service_channel_audit=False,device_discovery_only=False,pcm_format=fmt,
                    device_discovery_radio_version=2 if node==1 else 3,device_connect_version=2 if node==1 else 0,
                    device_server_version=0 if node==1 else 1,radio_frame_contract_version=1,radio_buffer_contract_version=1)
                expected[sn]=e;(b/'manifest.json').write_text(json.dumps(dict(e,control_node=node,files={'ws63-audio-sign.bin':{'sha256':'0'*64}})))
                old=b'[AUDIOCTRL] FAIL old instance\n';boot=f'[AUDIOPCM] BOOT fixture\n[AUDIOCTRL] BOOT ws63-audio-control-node-{node} fixture\n'.encode()
                (root/(sn+'.uart.bin')).write_bytes(old+boot+data);(root/(sn+'.reset.log')).write_bytes(b'CAPTURE_RESET_ASSERTED\nCAPTURE_RESET_RELEASED\n')
                offsets[sn]=len(old);boundaries[sn]=dict(version=1,offset=len(old),uart_offsets={sn:len(old)},held_observed_s=0.6,quiet_observed_s=0.3);events.append(dict(serial=sn,exit=0))
            meta=dict(discovery_query_capture_version=1,expected_boards=expected,reset_boundary_version=1,
                reset_boundaries=boundaries,reset_offsets=offsets,reset_events=events)
            (root/'campaign.json').write_text(json.dumps(meta))
            with patch('discovery_evidence.verify',return_value={'pass':True}):
                q=query_campaign(root);self.assertTrue(q['observation_pass'],q);self.assertFalse(q['full_acceptance'])
                with patch('discovery_evidence.verify',return_value={'pass':False}),self.assertRaises(ValueError):query_campaign(root)
                meta['expected_boards']['23121305']['device_server_version']=2;(root/'campaign.json').write_text(json.dumps(meta))
                with self.assertRaises(ValueError):query_campaign(root)
                stats=(b'[AUDIOCTRL] TM_HANDOFF_RETIRED version=2 generation=1 performed=2 rejected=0 high_per_binding=5 indication_full=0 tm_full=0 core_full=0 scope=same-slot-two-stage-not-media irq=0\n'
                       b'[AUDIOCTRL] TM_RETIRED generation=1 queued=4 delivered=4 discarded=0 cancelled=0 rejected=0 scope=lifetime irq=0\n'
                       b'[AUDIOCTRL] PREBIND_RETIRED generation=1 queued=2 delivered=2 discarded=0 scope=lifetime irq=0\n')
                for node,sn,data in ((1,'23121301',captured_fixture()),(2,'23121305',deferred_fixture())):
                    e=meta['expected_boards'][sn];e['native_ssap_handoff_version']=2
                    (Path(e['build'])/'manifest.json').write_text(json.dumps(dict(e,control_node=node,files={'ws63-audio-sign.bin':{'sha256':'0'*64}})))
                    line=next(l for l in data.splitlines(True) if b'[AUDIOCTRL] END ' in l)
                    data=data.replace(line,stats+line)
                    old=b'[AUDIOCTRL] FAIL old instance\n';boot=f'[AUDIOPCM] BOOT fixture\n[AUDIOCTRL] BOOT ws63-audio-control-node-{node} fixture\n'.encode()
                    (root/(sn+'.uart.bin')).write_bytes(old+boot+data)
                (root/'campaign.json').write_text(json.dumps(meta));r=query_campaign(root)
                self.assertTrue(r['observation_pass'],r);self.assertTrue(r['boards']['23121305']['native_handoff']['validated'])

    def test_native_handoff_observation_is_versioned_and_never_media(self):
        data=(b'[AUDIOCTRL] TM_HANDOFF_RETIRED version=1 generation=1 performed=2 rejected=0 high_per_binding=5 scope=same-slot-two-stage-not-media irq=0\n'
              b'[AUDIOCTRL] TM_RETIRED generation=1 queued=4 delivered=4 discarded=0 cancelled=0 rejected=0 scope=lifetime irq=0\n'
              b'[AUDIOCTRL] PREBIND_RETIRED generation=1 queued=2 delivered=2 discarded=0 scope=lifetime irq=0\n')
        r=handoff_retirement(data,1);self.assertTrue(r['validated']);self.assertFalse(r['full_acceptance'])
        self.assertFalse(handoff_retirement(b'',0)['validated'])
        for a,b in ((b'performed=2',b'performed=0'),(b'high_per_binding=5',b'high_per_binding=9'),
            (b'rejected=0',b'rejected=1'),(b'discarded=0',b'discarded=1'),(b'queued=4',b'queued=5'),
            (b'irq=0',b'irq=1'),(b'version=1',b'version=2')):
            self.assertFalse(handoff_retirement(data.replace(a,b),1)['observation_pass'],a)
        for line in data.splitlines(True):
            self.assertFalse(handoff_retirement(data.replace(line,b''),1)['observation_pass'])
            self.assertFalse(handoff_retirement(data+line,1)['observation_pass'])
        with self.assertRaises(ValueError):handoff_retirement(data,True)
        tagged=data.replace(b'version=1',b'version=2').replace(b'high_per_binding=5',b'high_per_binding=5 indication_full=0 tm_full=0 core_full=0')
        self.assertTrue(handoff_retirement(tagged,2)['validated'])
        for name in (b'indication_full',b'tm_full',b'core_full'):
            self.assertFalse(handoff_retirement(tagged.replace(name+b'=0',name+b'=1'),2)['observation_pass'])
            self.assertFalse(handoff_retirement(tagged.replace(b' '+name+b'=0',b''),2)['observation_pass'])

    def test_handoff_sdk_requires_original_consumers_and_repost(self):
        native='fsm_event_func_external'
        wrapped='__wrap_fsm_event_func_external'
        callers=('native_finish','native_enqueue','gle_tm_data_recv')
        for pcm_session,post,other in ((False,native,wrapped),(True,wrapped,native)):
            with self.subTest(pcm_session=pcm_session):
                expected={('native_finish','gle_tm_data_recv_core'),
                    ('native_finish','ssap_recv_data_ind_cbk'),('native_enqueue','btos_new')}
                expected.update((caller,post) for caller in callers)
                linked=expected.copy()
                with patch('build_audio.cold_control_call_witness',side_effect=lambda _,a,b:(a,b) in linked):
                    result=build_audio.ssap_handoff_link('model',pcm_session=pcm_session)
                    self.assertEqual(result['fsm_post'],post)
                    self.assertTrue(all(result['checks'].values()))
                    for missing in expected:
                        linked=expected-{missing}
                        with self.assertRaises(ValueError):build_audio.ssap_handoff_link('model',pcm_session=pcm_session)
                    for caller in callers:
                        linked=expected|{(caller,other)}
                        with self.assertRaises(ValueError):build_audio.ssap_handoff_link('model',pcm_session=pcm_session)

    def test_real_call_edges_are_required(self):
        missing=None
        def edge(assembly,a,b):return (a,b)!=missing and (a,b)!=('device_server_handoff','osal_printk') and not (a=='ws63_audio_control_poll' and b in ('ws63_native_ssap_watch_peer','sle_start_announce','sle_stop_announce','sle_remove_announce'))
        with patch('build_audio.cold_control_call_witness',side_effect=edge):
            self.assertTrue(all(build_audio.discovery_radio_link('fixture',server=True)['checks'].values()))
            for missing in (('device_server_begin','ws63_native_ssap_watch_peer'),
                ('device_server_handoff','ws63_device_discovery_server_quiet'),
                ('device_server_connection','ws63_device_discovery_parent_admit'),
                ('discovery_begin_owned','audio_device_info_encode')):
                with self.assertRaises(ValueError):build_audio.discovery_radio_link('fixture',server=True)
            with self.assertRaises(ValueError):build_audio.discovery_radio_link('fixture',True,True)

if __name__=='__main__':unittest.main()
