"""Synthetic AUTH_PLAY on the D2b fixture. No ADVANCE or AUTHPLAY capture."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_advance as d2b
from test_advance import rx, q, tc
from rx_wake_drain_evidence import auth_cycles


A=b'[AUDIOPCM] AUTH_PLAY version=1 parent=1 slot=0 stream=1 checked=77 consumed=54 open=53 irq=0\r\n'
B=b'[AUDIOPCM] AUTH_PLAY version=1 parent=1 slot=1 stream=2 checked=0 consumed=0 open=0 irq=0\r\n'


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        old=d2b.Tests
        cls.addClassCleanup(old.doClassCleanups)
        old.setUpClass()
        cls.board=old.board
        cls.prior=rx.audit(old.data,cls.board,old.base)
        cls.manifest=deepcopy(old.base)
        cls.manifest['repository']['base_commit']='e'*40
        pins={k:sha256(('authplay/'+k).encode()).hexdigest() for k in q.AUTHPLAY}
        for k,h in pins.items():cls.manifest['files']['source/'+k]={'sha256':h}
        cls.enterClassContext(patch.dict(q.AUTHPLAY,pins))
        cls.enterClassContext(patch.object(q,'AUTHPLAY_COMMIT','e'*40))
        tag=b'[AUDIOPCM] SINK_SPLIT '
        x,y,z=old.data.split(tag)
        cls.raw=x+A+tag+y+B+tag+z

    def test_separate_domains(self):
        out=rx.audit(self.raw,self.board,self.manifest)
        auth=out.pop('auth_play')
        self.assertEqual(out,self.prior)
        self.assertFalse(out['full_acceptance'] or auth['full_acceptance'])
        a,b=auth['streams']
        self.assertEqual((a['ready'],a['taken'],a['checked'],a['consumed'],a['open']),(77,0,77,54,53))
        self.assertEqual((a['early_play'],a['sink_pcm'],a['sink_zero']),(43,245,55))
        self.assertEqual((b['ready'],b['taken'],b['checked'],b['open']),(37,1,0,0))

    def test_width_order_and_population(self):
        for old,new in ((b'parent=1',b'parent=2'),(b'stream=1',b'stream=2'),(b'slot=0',b'slot=1'),
                        (b'version=1',b'version=2'),(b'irq=0',b'irq=1'),(b'open=53',b'open=55'),
                        (b'consumed=54',b'consumed=78'),(b'checked=77',b'checked=78'),
                        (b'open=53',b'open=4294967296'),(b'open=53',b'open=01'),
                        (A,b''),(A,A+A),(A,B),(A,A.rstrip())):
            with self.subTest(new=new),self.assertRaises(ValueError):
                rx.audit(self.raw.replace(A,A.replace(old,new)),self.board,self.manifest)
        shifted=self.raw.replace(A,b'').replace(B,A+B)
        for bad in (shifted,self.raw.replace(b'ready=77 deferred=77',b'ready=77 deferred=76'),
                    self.raw.replace(b'consumed=245',b'consumed=244')):
            with self.assertRaises(ValueError):rx.audit(bad,self.board,self.manifest)

    def test_zero_cannot_pad(self):
        raw=self.raw.replace(b'empty=168 ready=77 deferred=77',b'empty=42 ready=203 deferred=203')
        board=deepcopy(self.board)
        board['timing']['source_after_auth']=auth_cycles(raw,1,board['formal']['timing']['records']['CYCLE_TIME'],1)
        edge=raw.replace(A,A.replace(b'checked=77 consumed=54',b'checked=203 consumed=202'))
        rx.audit(edge,board,self.manifest)  # 202 + 43 == 245 real PCM
        with self.assertRaisesRegex(ValueError,'AUTH_PLAY population'):
            rx.audit(edge.replace(b'consumed=202 open=',b'consumed=203 open='),board,self.manifest)

    def test_identity(self):
        old=d2b.Tests
        for data,m in ((self.raw,old.base),(old.data,self.manifest),
                       (self.raw,dict(self.manifest,pcm_source_after_auth_version=0)),
                       (self.raw,dict(self.manifest,repository=old.base['repository']))):
            with self.assertRaises(ValueError):rx.audit(data,self.board,m)
        self.assertIn('app/audio_pcm_endpoint.h',q.AUTHPLAY)
        for k in q.AUTHPLAY:
            with self.subTest(name=k),patch.dict(self.manifest['files']['source/'+k],sha256='0'*64):
                with self.assertRaises(ValueError):rx.audit(self.raw,self.board,self.manifest)
        with patch.object(q,'AUTHPLAY_COMMIT','UNBOUND'):
            with self.assertRaisesRegex(ValueError,'AUTHPLAY'):rx.audit(self.raw,self.board,self.manifest)
        with self.assertRaisesRegex(ValueError,'AUTHPLAY'):
            tc.supplement('control-relay-authplay-g305-20261229-r1','','23121305','','','',source='a'*40)
        with patch.object(tc,'sealed',side_effect=ValueError('seal')):
            with self.assertRaisesRegex(ValueError,'seal'):
                tc.supplement('control-relay-authplay-g301-20261229-r1','','23121301','','','',source='e'*40)


if __name__=='__main__':unittest.main()
