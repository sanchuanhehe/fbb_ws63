"""Pinned RAM relocations/unchanged instructions; not ROM or RF execution."""
import hashlib
import contextlib
import copy
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import sys
from unittest.mock import patch

from prepare_overlay import (CANCEL_SOURCE_RELOCATIONS, LIB, PIN, TOOL,
                             cancel_source_relocations, prepare, prepare_cancel_source)
from event_fence_evidence import cancel_source_trace,cancel_source_linked,cancel_trace
from test_native_event_anomaly import cancel_fixture,line
from test_rx_last_good import build as last_good_build
from pcm_profile import periodic_body_profile,periodic_body_capture_profile


def source_build(node=1):
    return dict(last_good_build(node),pcm_rx_last_good_version=0,native_cancel_trace_version=1,
                native_cancel_source_version=1)


def source_fixture(count=2):
    header=dict(version=1,parent=7,child=2,role=0,handle=1,installation=3,result=0,
                seen=count,used=count,capacity=4,omitted=0,saturated=0,ram_only=1,cpu_time_valid=0,irq=0)
    data=line('NATIVE_CANCEL_SOURCE_SCOPE',header)
    for slot in range(count):
        data+=line('NATIVE_CANCEL_SOURCE',dict(version=1,slot=slot,parent=7,child=2,role=0,handle=1,
            installation=3,caller=0x14db1a,word12=1200+slot*80,word16=0x08000001,event=2+slot*2,
            fine=20,byte28=0x83,byte29=2,byte30=7,byte31=5,irq=0))
    return data


def relocation_text(member, target='es_move_to_cancel_list'):
    return ''.join(f'RELOCATION RECORDS FOR [{s}]:\n{o:08x} R_RISCV_CALL {target}\n'
                   for s, o in CANCEL_SOURCE_RELOCATIONS[member])


class CancelSource(unittest.TestCase):
    def test_exact_join_unknown_and_duplicate_are_not_air_outcomes(self):
        cancel=cancel_trace(cancel_fixture(),7,2,0,1)
        good=cancel_source_trace(source_fixture(),7,2,0,1,cancel)
        self.assertTrue(good['observation_pass'],good)
        self.assertTrue(good['all_cancel_sources_matched'])
        self.assertFalse(good['full_acceptance'])
        self.assertEqual(good['matches'][0]['source']['word16'],0x08000001)
        unknown=cancel_source_trace(source_fixture(0),7,2,0,1,cancel)
        self.assertTrue(unknown['observation_pass'])
        self.assertFalse(unknown['all_cancel_sources_matched'])
        self.assertEqual([r['classification'] for r in unknown['matches']],['UNKNOWN','UNKNOWN'])
        duplicate=source_fixture().replace(b'word12=1280',b'word12=1200').replace(b'event=4',b'event=2')
        q=cancel_source_trace(duplicate,7,2,0,1,cancel)
        self.assertTrue(q['observation_pass'])
        self.assertFalse(q['all_cancel_sources_matched'])
        self.assertEqual(q['matches'][0]['candidate_count'],2)
        self.assertIsNone(q['matches'][0]['source'])

    def test_incomplete_or_undeclared_source_is_not_observation_success(self):
        cancel=cancel_trace(cancel_fixture(),7,2,0,1);raw=source_fixture()
        for old,new in ((b'parent=7',b'parent=8'),(b'irq=0',b'irq=1'),(b'omitted=0',b'omitted=1'),
                        (b'caller=1366810',b'caller=0'),(b'saturated=0',b'saturated=1'),
                        (b'used=2',b'used=1'),(b'installation=3',b'installation=4')):
            bad=raw.replace(old,new)
            self.assertNotEqual(raw,bad)
            self.assertFalse(cancel_source_trace(bad,7,2,0,1,cancel)['observation_pass'])
        self.assertFalse(cancel_source_trace(raw,7,2,0,0,cancel)['observation_pass'])
        self.assertTrue(cancel_source_trace(b'',7,2,0,0,cancel)['observation_pass'])
        for version in (True,2,'1'):
            with self.assertRaises(ValueError):cancel_source_trace(raw,7,2,0,version,cancel)

    def test_selected_profile_and_real_capture_metadata_are_paired(self):
        import control_campaign as c
        from test_periodic_body_capture import frozen
        a,b=source_build(1),source_build(2)
        self.assertEqual(periodic_body_profile(a)['native_cancel_source_version'],1)
        periodic_body_capture_profile({'23121301':a,'23121305':b})
        with self.assertRaises(ValueError):
            periodic_body_capture_profile({'23121301':a,'23121305':dict(b,native_cancel_source_version=0)})
        for change in ({'native_cancel_source_version':True},{'pcm_rx_last_good_version':1},
                       {'pcm_source_slack_version':1},{'native_cancel_trace_version':0}):
            with self.assertRaises(ValueError):periodic_body_profile(dict(a,**change))
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);paths,_=frozen(root)
            for node,path in enumerate(paths,1):
                p=Path(path)/'manifest.json';m=json.loads(p.read_text());m.update(source_build(node),control_node=node)
                p.write_text(json.dumps(m))
            argv=['campaign','model-only','--node1-build',paths[0],'--node2-build',paths[1],
                  '--periodic-body-capture','--seconds','40']
            with patch.object(c,'ROOT',root),patch.object(sys,'argv',argv),\
                 patch.object(c,'Session',side_effect=RuntimeError('MODEL: no device IO')) as session,\
                 patch.object(c,'analyze',return_value={'pass':False}),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(c.main(),1)
            session.assert_called_once()
            m=json.loads((root/'artifacts/ws63-audio/model-only/campaign.json').read_text())
            self.assertEqual([v['native_cancel_source_version'] for v in m['expected_boards'].values()],[1,1])

    def test_compiled_boundary_requires_original_tail_and_all_ram_edges(self):
        call=lambda n:[(0,'jal','ra,100 <'+n+'>')]
        code={'ws63_native_cancel_enqueue':call('cancel_source_capture')+[(4,'j','139f00 <es_move_to_cancel_list>')],
              'cancel_source_capture':[(0,'ret','')],'ws63_native_iob_cancel_source_read':[(0,'ret','')],
              'cancel_source_report':call('ws63_native_iob_cancel_source_read')}
        for name in ('es_finetimer_get_first_target_time','es_elt_cancel','es_task_insert','es_refresh_eeq_ready_list','evt_prog_program_eeq'):
            code[name]=call('ws63_native_cancel_enqueue')+[(4,'ret','')]
        layout=dict(functions=[dict(name=n) for n in code])
        def audit(values):
            with patch('kernel_context_evidence.image_layout',return_value=layout),\
                 patch('kernel_context_evidence.selected_functions',return_value={n:dict(instructions=v) for n,v in values.items()}):
                return cancel_source_linked('fixture','fixture')
        self.assertTrue(all(audit(code)['checks'].values()))
        for name,target in (('cancel_source_capture','osal_printk'),('cancel_source_capture','uapi_tcxo_get_us'),
                            ('es_task_insert','es_move_to_cancel_list')):
            bad=copy.deepcopy(code);bad[name]+=call(target)
            with self.assertRaises(ValueError):audit(bad)
        bad=copy.deepcopy(code);bad['ws63_native_cancel_enqueue'][-1]=(4,'jal','ra,139f00 <es_move_to_cancel_list>')
        with self.assertRaises(ValueError):audit(bad)

    def test_only_the_five_pinned_ram_sites_are_accepted(self):
        self.assertEqual(sum(map(len, CANCEL_SOURCE_RELOCATIONS.values())), 5)
        for member in CANCEL_SOURCE_RELOCATIONS:
            raw = relocation_text(member)
            self.assertEqual(len(cancel_source_relocations(member, raw)),
                             len(CANCEL_SOURCE_RELOCATIONS[member]))
            for bad in ('', raw+raw, raw.replace('R_RISCV_CALL', 'R_RISCV_32'),
                        raw.replace('.text.', '.data.'), raw.replace(
                            f'{CANCEL_SOURCE_RELOCATIONS[member][0][1]:08x}',
                            f'{CANCEL_SOURCE_RELOCATIONS[member][0][1]+2:08x}')):
                with self.subTest(member=member, raw=bad):
                    with self.assertRaises(ValueError):
                        cancel_source_relocations(member, bad)

    def test_no_wrong_target_or_partial_owner_overlay(self):
        with self.assertRaises(ValueError):
            cancel_source_relocations('unknown', '')
        member = next(iter(CANCEL_SOURCE_RELOCATIONS))
        with self.assertRaises(ValueError):
            cancel_source_relocations(member, relocation_text(member), 'unreviewed')
        for options in ({'cancel_source': True}, {'cancel_source': True, 'native_config': True},
                        {'cancel_source': True, 'standard_llcp': True},
                        {'cancel_source': 1, 'native_config': True, 'standard_llcp': True}):
            with tempfile.TemporaryDirectory() as d:
                out = Path(d)/'not-created'
                with self.assertRaises(ValueError):
                    prepare(out, **options)
                self.assertFalse(out.exists())

    def test_actual_archive_rebind_changes_no_caller_instruction_bytes(self):
        before = hashlib.sha256(LIB.read_bytes()).hexdigest()
        self.assertEqual(before, PIN)
        with tempfile.TemporaryDirectory() as d:
            out = Path(d); archive = out/'libbgtp.a'; shutil.copy2(LIB, archive)
            evidence = prepare_cancel_source(archive, out)
            self.assertEqual(evidence['version'], 1)
            self.assertTrue(evidence['ram_only'])
            self.assertFalse(evidence['ROM_internal_calls_observed'])
            for index, (member, sites) in enumerate(CANCEL_SOURCE_RELOCATIONS.items()):
                original = out/f'original-{index}.o'
                original.write_bytes(subprocess.check_output([TOOL/'riscv32-linux-musl-ar', 'p', LIB, member]))
                patched = out/member
                for n, (section, _) in enumerate(sites):
                    a, b = out/f'before-{index}-{n}.bin', out/f'after-{index}-{n}.bin'
                    for source, dest in ((original, a), (patched, b)):
                        subprocess.run([TOOL/'riscv32-linux-musl-objcopy',
                                        '--dump-section='+section+'='+str(dest), source], check=True)
                    self.assertTrue(a.read_bytes())
                    self.assertEqual(a.read_bytes(), b.read_bytes())
                table = subprocess.check_output([TOOL/'riscv32-linux-musl-objdump', '-t', patched], text=True)
                self.assertNotIn(' es_move_to_cancel_list\n', table)
                found = [s for s in table.splitlines() if s.endswith(' ws63_native_cancel_enqueue')]
                self.assertEqual(len(found), 1)
                self.assertIn('*UND*', found[0])
        self.assertEqual(hashlib.sha256(LIB.read_bytes()).hexdigest(), before)


if __name__ == '__main__':
    unittest.main()
