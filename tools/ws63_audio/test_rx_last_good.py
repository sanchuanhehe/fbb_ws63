"""Explicit last-good policy and finite metadata; synthetic logs, no devices."""
import contextlib,io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from pcm_profile import periodic_body_profile,periodic_body_capture_profile
from test_rx_controller_clock import candidate
from rx_clock_evidence import _retention,observation


def build(node=1):
    return dict(candidate(node),pcm_rx_pair_diag_version=1,pcm_prepared_tx_first_version=1,
        pcm_source_slack_version=2,pcm_rx_last_good_version=1)

def composed_manifest(node, version):
    from test_rx_wake_drain import build as drain_build
    return dict(drain_build(node),pcm_idle_timeout_version=2,pcm_rx_wake_drain_version=4,
                pcm_source_timer_version=3,pcm_source_prepare_version=1,pcm_source_owner_version=1,
                pcm_source_slot_version=1,pcm_source_accounting_version=1,pcm_rx_pair_diag_version=1,
                pcm_rx_after_llcp_version=1,pcm_host_source_early_version=1,pcm_source_after_llcp_version=1,
                pcm_tx_clock_fallback_version=1,pcm_host_deadline_defer_version=1,
                pcm_rx_last_good_version=version)


def fixture(usable=3):
    def row(tag,**values):return ('[AUDIOPCM] '+tag+' '+' '.join(f'{k}={v}' for k,v in values.items())+'\n').encode()
    raw=row('RX_PROVIDER_SCOPE',version=1,parent=7,calls=12,usable=11,empty=0,reference=1,age=0,pair=0,project=0,admission=0,irq=0)
    raw+=row('RX_RETAIN_SCOPE',version=1,parent=7,considered=4 if usable else 0,usable=usable,
        projection_failed=1 if usable else 0,samples=min(2,usable),omitted=max(0,usable-2),saturated=0,capacity=2,
        age_limit_us=15000,span_limit_us=1000,physical_bound_verified=0,irq=0)
    if usable:
        raw+=row('RX_RETAIN_CAUSE',version=1,parent=7,reason=0,count=usable,irq=0)
        raw+=row('RX_RETAIN_CAUSE',version=1,parent=7,reason=2,count=1,irq=0)
    for n in range(min(2,usable)):
        raw+=row('RX_RETAIN_POINT',version=1,slot=n,parent=7,stream=2,counter=5+n,projection_result=-7 if n else 0,
            retained=1,consistent=1,valid=1,reason=0,now_us=5000,before_us=1000,after_us=1004,local=100,sequence=3,
            reference=4,current_reference=4,reference_generation=7,reference_observed_us=900,condition=3,
            bad_before_us=2000,bad_after_us=4000,bad_coarse=116,bad_seen=4,bad_sequence=3,irq=0)
    return raw


class LastGood(unittest.TestCase):
    def check(self,data):return _retention(data,7,dict(attempts=12,succeeded=10,project_failed=1))
    def test_bounded_positive_and_unexercised_are_distinct(self):
        q=self.check(fixture());self.assertTrue(q['observation_pass'],q['checks'])
        self.assertTrue(q['exercised']);self.assertFalse(q['all_usable_details_complete']);self.assertFalse(q['full_acceptance'])
        q=self.check(fixture(0));self.assertTrue(q['observation_pass'],q['checks']);self.assertFalse(q['exercised'])

    def test_reference_age_time_and_coarse_constraints_cannot_be_waived(self):
        raw=fixture()
        for a,b in ((b'current_reference=4',b'current_reference=5'),(b'reference_generation=7',b'reference_generation=8'),
                    (b'bad_coarse=116',b'bad_coarse=99'),(b'bad_coarse=116',b'bad_coarse=2000'),
                    (b'bad_after_us=4000',b'bad_after_us=2500'),(b'after_us=1004',b'after_us=2001'),
                    (b'now_us=5000',b'now_us=20000'),(b'reference_observed_us=900',b'reference_observed_us=1100'),
                    (b'condition=3',b'condition=4'),(b'consistent=1',b'consistent=0'),(b'physical_bound_verified=0',b'physical_bound_verified=1')):
            with self.subTest(a=a):self.assertFalse(self.check(raw.replace(a,b))['observation_pass'])
        wrap=raw.replace(b'local=100',b'local=1073741819').replace(b'bad_coarse=116',b'bad_coarse=11')
        self.assertTrue(self.check(wrap)['observation_pass'])

    def test_counts_prefix_malformed_and_undeclared_policy_fail(self):
        raw=fixture()
        for a,b in ((b'considered=4',b'considered=5'),(b'omitted=1',b'omitted=0'),
                    (b'saturated=0',b'saturated=1'),(b'RX_RETAIN_POINT',b'MISSING'),
                    (b'slot=1',b'slot=0'),(b'projection_failed=1',b'projection_failed=0'),
                    (b'counter=6',b'counter=5'),(b'age_limit_us=15000',b'age_limit_us=16000')):
            with self.subTest(a=a):self.assertFalse(self.check(raw.replace(a,b))['observation_pass'])
        self.assertFalse(self.check(raw+raw)['observation_pass'])
        self.assertFalse(observation(raw,7,version=3,pair_version=1)['observation_pass'])

    def test_typed_paired_profile_and_original_default(self):
        a,b=build(1),build(2);self.assertEqual(periodic_body_profile(a)['rx_last_good_version'],1)
        self.assertNotIn('rx_last_good_version',periodic_body_profile(dict(a,pcm_rx_last_good_version=0)))
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        for k,v in (('pcm_rx_last_good_version',True),('pcm_source_slack_version',1),('pcm_rx_pair_diag_version',0),
                    ('pcm_prepared_tx_first_version',0),('pcm_source_trace_defer_version',1),('pcm_tx_controller_first_version',1)):
            with self.subTest(k=k),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':a,'23121305':dict(b,pcm_rx_last_good_version=0)})

    def test_v2_can_be_local_to_one_receiver_with_strict_transmit(self):
        old,new=composed_manifest(1,0),composed_manifest(2,2)
        self.assertEqual(periodic_body_profile(new)['rx_last_good_version'],2)
        periodic_body_capture_profile({'23121305':old,'23121301':new})
        for k in ('pcm_host_deadline_defer_version','pcm_idle_timeout_version',
                  'native_cancel_source_version','pcm_tx_clock_fallback_version'):
            with self.subTest(k=k),self.assertRaises(ValueError):
                periodic_body_profile(dict(new,**{k:0}))
        self.assertTrue(observation(fixture(),7,version=3,pair_version=1,last_good_version=2)['retention']['exercised'])

    def test_explicit_cli_stops_before_any_build_or_device_io(self):
        import build_audio
        flags=json.loads((Path(__file__).parent/'configs/pcm-rx-pair-diag.json').read_text())['arguments']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)),\
             patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),\
             patch.object(sys,'argv',['build','candidate','--control-node','1',*flags,'--pcm-source-slack','--pcm-rx-last-good']):
            with self.assertRaises(Reached):build_audio.main()
        for extra in (['--pcm-rx-last-good'],flags+['--pcm-rx-last-good'],
                      flags+['--pcm-source-slack','--pcm-rx-last-good','--pcm-source-trace-defer']):
            with patch.object(sys,'argv',['build','bad',*extra]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()

    def test_sized_ELF_constprop_route_and_ambiguity(self):
        from controller_clock_evidence import linked_last_good
        names=('retained_pair_consistent','ws63_native_llcp_controller_clock','ws63_native_llcp_clock_observed',
            'project_rx_owned','rx_retention_report.constprop.16','service_timing_report')
        edges={1:'retained_pair_consistent',4:'osal_printk',5:'rx_retention_report.constprop.16'}
        assembly=''.join(f'{0x1000+n*16:08x} <{name}>:\n {0x1000+n*16:x}: 123456ef jal ra,9999 <{edges[n]}>\n' if n in edges else
            f'{0x1000+n*16:08x} <{name}>:\n {0x1000+n*16:x}: 00008067 ret\n' for n,name in enumerate(names))
        layout={'functions':[dict(name=name,address=0x1000+n*16,size=4,section='.text') for n,name in enumerate(names)],'elf_sha256':'fixture'}
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory);(p/'linked.asm').write_text(assembly)
            with patch('controller_clock_evidence.image_layout',return_value=layout):
                q=linked_last_good(p);self.assertTrue(all(q['checks'].values()));self.assertFalse(q['full_acceptance'])
            ambiguous=dict(layout,functions=layout['functions']+[dict(layout['functions'][4],name='rx_retention_report')])
            with patch('controller_clock_evidence.image_layout',return_value=ambiguous),self.assertRaises(ValueError):linked_last_good(p)
            # A forbidden call beyond helper FUNC.size is not inside it; one
            # replacing the actual sized helper instruction must fail.
            (p/'linked.asm').write_text(assembly.replace(' 1000: 00008067 ret',
                ' 1000: 00008067 ret\n 1004: 123456ef jal ra,9999 <uapi_tcxo_get_us>'))
            with patch('controller_clock_evidence.image_layout',return_value=layout):self.assertTrue(all(linked_last_good(p)['checks'].values()))
            (p/'linked.asm').write_text(assembly.replace(' 1000: 00008067 ret',' 1000: 123456ef jal ra,9999 <uapi_tcxo_get_us>'))
            with patch('controller_clock_evidence.image_layout',return_value=layout),self.assertRaises(ValueError):linked_last_good(p)

    def test_actual_capture_copies_policy_before_device_io(self):
        import control_campaign as c
        from test_periodic_body_capture import frozen
        for versions in ((0,0),(1,1),(0,2),(2,2)):
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory);paths,_=frozen(root)
                for node,path in enumerate(paths,1):
                    p=Path(path)/'manifest.json';m=json.loads(p.read_text())
                    version=versions[node-1]
                    spec=composed_manifest(node,version) if 2 in versions else build(node)
                    if versions==(2,2) and node==2:
                        import hashlib
                        marker=b'RELAY_SUBMIT_WAKE version=1 deferred=%u'
                        name='ws63-audio-sign.bin'
                        (Path(path)/name).write_bytes(marker)
                        m['files'][name]['sha256']=hashlib.sha256(marker).hexdigest()
                        m['pcm_relay_submit_defer_version']=1
                    m.update(spec,control_node=node,pcm_rx_last_good_version=version)
                    p.write_text(json.dumps(m))
                argv=['campaign','model-only','--node1-build',paths[0],'--node2-build',paths[1],
                    '--periodic-body-capture','--seconds','40']
                with patch.object(c,'ROOT',root),patch.object(sys,'argv',argv),\
                     patch.object(c,'Session',side_effect=RuntimeError('MODEL: no device IO')) as session,\
                     patch.object(c,'analyze',return_value={'pass':False}),contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(c.main(),1)
                session.assert_called_once()
                m=json.loads((root/'artifacts/ws63-audio/model-only/campaign.json').read_text())
                self.assertEqual(tuple(b['pcm_rx_last_good_version'] for b in m['expected_boards'].values()),versions)
                self.assertEqual([b['node'] for b in m['expected_boards'].values()
                                  if b.get('pcm_relay_submit_defer_version')==1],[2] if versions==(2,2) else [])
                if 2 in versions:
                    new=next(b for b in m['expected_boards'].values() if b['pcm_rx_last_good_version']==2)
                    self.assertEqual([new[k] for k in ('native_cancel_source_version','native_cancel_trace_version',
                        'pcm_tx_clock_fallback_version','pcm_host_deadline_defer_version')],[1,1,1,1])


if __name__=='__main__':unittest.main()
