"""Offline only. The whole predecessor is a prediction and must not pass the CLI receipt gate."""
from pathlib import Path
from copy import deepcopy
import json, sys, tempfile, unittest
from unittest.mock import patch

import loader_download as d
from test_loader_download import Loader

HERE=Path(__file__).resolve().parent
ART=HERE.parents[2]/'artifacts/ws63-audio'
MG=ART/'hi3372-media-boundary-sdk-20261217/locked/application_signed.bin'
G0=ART/'hi3372-protection-setup-20261217/g0-initial/application_signed.bin'
G1=ART/'hi3372-protection-setup-20261217/g1-initial/application_signed.bin'
STOCK=ART/'hi3372-peer-profile-20261205/original-acpu/acpu-partition.bin'
CDC=ART/'hi3372-ccm-dual-window-20261216'
SIZE=296*4096


def flipped(data,pos):
    i=pos%len(data)
    return data[:i]+bytes([data[i]^1])+data[i+1:]


class Stages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile=json.loads(d.RELEASES.read_text())
        cls.stock=STOCK.read_bytes()
        cls.base=G0.read_bytes()
        cls.child=MG.read_bytes()
        old=(CDC/'flash3372/after.bin').read_bytes()
        template=(CDC/'verified-pack/install.fwpkg').read_bytes()
        assert d.sha(template)==d.PROTECTION_PACKAGES[d.CCM_SELECTOR_RELEASE]
        d.package_image(template,old,SIZE)
        _,start,length,*_=d.ITEM.unpack_from(template,12+d.ITEM.size)
        first=G1.read_bytes()+old[len(G1.read_bytes()):]
        cls.before=cls.base+first[len(cls.base):]
        cls.after=cls.child+cls.before[len(cls.child):]
        assert d.sha(first)==d.PROTECTION_WINDOWS[d.PROTECTION_ONE]
        cls.packs={}
        items={}
        for name,data in [('install',cls.after),('restore',cls.before)]:
            # Calculate hashes in memory from a known same-span SDK package. Never export or invoke a packer.
            packed=template[:start]+data+template[start+length:]
            d.package_image(packed,data,SIZE)
            cls.packs[name]=packed
            items[name]=dict(fwpkg=d.sha(packed),transferred=d.sha(data))
        cls.manifest=dict(offline_only=False,start=d.START,end=d.START+SIZE,xip=d.XIP+d.START,
                          loader_sha256=d.LOADER,tail=1680,restore_target=d.PROTECTION_ZERO,
                          readback_bytes=SIZE,predecessor_readback_sha256=d.sha(cls.before),
                          signed_predecessor_sha256=d.sha(cls.base),signed_candidate_sha256=d.sha(cls.child),
                          items=items)

    def spans(self,old,base=None,child=None):
        return d.release_spans(self.stock,self.child if child is None else child,
                               self.base if base is None else base,from_controller_group=True,predecessor_window=old)

    def test_real_released_inputs_and_predicted_chain(self):
        self.assertEqual(d.START+SIZE,0x155000)
        self.assertEqual(d.MEDIA_STAGES_ITEMS,self.manifest['items'])
        self.assertEqual(self.spans(self.before),(self.before,self.after))
        self.assertEqual(self.before[-1680:],self.after[-1680:])
        self.assertNotEqual(self.before[:4096],self.after[:4096])
        self.assertNotEqual(self.before[-4096:],self.after[-4096:])
        self.assertEqual(d.MEDIA_SAME_WINDOW[d.MEDIA_STAGES_RELEASE],d.PROTECTION_ZERO)
        self.assertEqual(d.MEDIA_RESTORE_SPANS[d.PROTECTION_ZERO],SIZE)
        self.assertNotIn(d.PROTECTION_ZERO,d.PROTECTION_SUCCESSORS)
        self.assertEqual(d.controller_followup(self.profile,self.child,self.base),d.MEDIA_STAGES_RELEASE)
        with self.assertRaisesRegex(ValueError,'ambiguous media stages'):
            d.controller_followup(dict(self.profile,alias=self.profile[d.MEDIA_STAGES_RELEASE]),self.child)

    def test_must_match_all_input_bytes(self):
        for wrong in (None,self.base,self.before[:-1],self.before+b'x',flipped(self.before,0),
                      flipped(self.before,len(self.child)),flipped(self.before,-1),self.after):
            with self.assertRaises(ValueError):
                self.spans(wrong)
        for wrong in (G1.read_bytes(),flipped(self.base,0),flipped(self.base,-1)):
            with self.assertRaises(ValueError):self.spans(self.before,base=wrong)
        for wrong in (flipped(self.child,0),flipped(self.child,-1)):
            with self.assertRaises(ValueError):self.spans(self.before,child=wrong)
        for change in (dict(parent_protection_mode=0),dict(extra_sector=True),dict(preserve_predecessor_window=True),
                       dict(predecessor=d.PROTECTION_ONE),dict(preserved_tail_sha256='bad'),dict(installed_window_sha256='bad')):
            profile=deepcopy(self.profile)
            profile[d.MEDIA_STAGES_RELEASE].update(change)
            with patch.object(d,'RELEASES') as f:
                f.read_text.return_value=json.dumps(profile)
                with self.assertRaises(ValueError):self.spans(self.before)

    def test_both_packages_pinned(self):
        for action,data in (('install',self.after),('restore',self.before)):
            def check(record,prev=d.PROTECTION_ZERO):
                d.verify_package_manifest(record,self.before,action,self.packs[action],data,same_window_predecessor=prev)
            check(self.manifest)
            for prior in (None,d.PROTECTION_ONE,d.CCM_SELECTOR_RELEASE,d.MEMBER_AUTH_RELEASE):
                with self.assertRaises(ValueError):check(self.manifest,prior)
            for change in (dict(tail=67040),dict(readback_bytes=SIZE-4096),dict(offline_only=True),
                           dict(pending_extension={}),dict(parent_protection={}),dict(restore_target=d.PROTECTION_ONE),
                           dict(signed_candidate_sha256='bad'),dict(signed_predecessor_sha256='bad')):
                with self.assertRaises(ValueError):check(self.manifest|change)
            for name in self.packs:
                for field in ('fwpkg','transferred'):
                    record=deepcopy(self.manifest)
                    record['items'][name][field]='incorrect'
                    with self.assertRaises(ValueError):check(record)

    def test_predictions_rejected_before_any_live_action(self):
        with tempfile.TemporaryDirectory(dir=HERE) as path:
            missing=Path(path)/'expected-predecessor.bin'
            missing.write_bytes(self.before)
            args=['loader_download.py',str(STOCK),str(MG),'--from-controller-group',str(G0)]
            for sub in (['prepare',path,path],['apply','install',path,path],
                        ['apply','restore',path,path],['boot','install',path,path]):
                with patch.object(sys,'argv',args+sub+['--predecessor-readback',str(missing)]), \
                     patch('rom_handshake.p2_port',side_effect=AssertionError('no UART')), \
                     patch('subprocess.run',side_effect=AssertionError('no packer')):
                    with self.assertRaisesRegex(ValueError,'flash.bin'):
                        d.main()

    def test_ram_only_transfers_boundaries_and_retirement(self):
        for action in ('install','restore'):
            prior,success=(self.before,self.after) if action=='install' else (self.after,self.before)
            cases=[None,'before0','before1','after0','after1']
            if action=='install':cases+=['extra0','extra1']
            for problem in cases:
                calls=[]
                line=Loader(success)
                def read(cpu,address,length):
                    calls.append((address,length))
                    step='extra' if address!=d.START else 'after' if cpu.completed else 'before'
                    blob=success if step=='after' else prior
                    blob=blob[address-d.START:address-d.START+length]
                    if problem and problem.startswith(step):
                        return flipped(blob,0 if problem.endswith('0') else -1)
                    return blob
                with self.subTest(action=action,problem=problem),tempfile.TemporaryDirectory(dir=HERE) as path:
                    out=Path(path)/'receipt'
                    def operate():
                        return d.apply(line,read,action,self.before,self.after,self.packs[action],out,window=SIZE)
                    if problem:
                        with self.assertRaisesRegex(ValueError,'differing NOR offset'):
                            operate()
                        self.assertEqual(line.completed,problem.startswith('after'))
                        self.assertNotIn('readback-confirmed',(out/'events.jsonl').read_text())
                    else:
                        self.assertEqual(operate(),success)
                        self.assertTrue(line.completed)
                        guard=[(d.START+SIZE-4096,4096)] if action=='install' else []
                        self.assertEqual(calls,guard+[(d.START,SIZE)]*2)
                        self.assertEqual((out/'before.bin').read_bytes(),prior)
                        self.assertEqual((out/'after.bin').read_bytes(),success)
                        self.assertIn('readback-confirmed',(out/'events.jsonl').read_text())

if __name__=='__main__':
    unittest.main(verbosity=2)
