"""No hardware. Use a simulated P2 and temporary media ownership boundaries."""
import contextlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import rq01_window as w
from test_loader_download import Loader


class Trial(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()

    def test_no_boot_on_short_or_stale_read(self):
        g=w.deploy
        before,after=g.release.images()
        for fail in (0,1,2,None):
            tape=[]
            line=Loader(after)
            def memory(cpu, address, count):
                self.assertIs(line,cpu)
                index=len(tape)
                tape.append((address,count))
                data=after if cpu.completed else before
                data=data[address-g.d.START:address-g.d.START+count]
                return data[:-1] if index==fail else data
            out=self.root/str(fail)
            out.mkdir()
            with (patch.object(g,'INSTALL',out),
                  patch.object(g.g.handshake,'p2_port',return_value=contextlib.nullcontext(77)),
                  patch.object(g.g.up,'Line',return_value=line),patch.object(g.g.up,'upload',memory),
                  patch.object(g.g.boot,'boot') as boot):
                opts=dict(original=before,installed=after,action='install',partial=None,
                          window=g.g.SIZE,pkg=g.read(g.PACK/'install.fwpkg'))
                if fail is None:
                    g._program(opts)
                    boot.assert_called_once_with(line,before,after,out/'flash3372',out/'first-boot',
                                                 verified=after,window=g.g.SIZE)
                else:
                    with self.assertRaises(ValueError):
                        g._program(opts)
                    boot.assert_not_called()
                self.assertEqual(line.completed,fail in (2,None))
                self.assertEqual(tape,[(0x154000,4096),(0x2d000,1212416),(0x2d000,1212416)][:3 if fail is None else fail+1])

    def test_rq01_single_attempt_and_stale_listener(self):
        info=dict(plan_sha256='a'*64,t_result_sha256='b'*64)
        stage=w.o.outdir(self.root,'boot')
        stage.mkdir()
        arm=stage/'armed'
        w.o.once(arm,3)
        w.o.once(stage/'tcl-preflight.json',dict(window=self.root.name,stage='before-init',armed_ns=3,
                 flags=w.r.spec().name,signed=w.release.SIGNED,tcl_sha256=w.PROFILE,plan_sha256='a'*64))
        with patch.object(w,'W',self.root),patch.object(w.r,'armed'):
            with patch.object(w.time,'monotonic_ns',return_value=3+35*10**9):
                self.assertRaises(ValueError,w.gate_t,info)
            with patch.object(w.time,'monotonic_ns',return_value=3000):
                w.gate_t(info)
                self.assertRaises(ValueError,w.gate_t,dict(plan_sha256='b'*64))
                w.o.once(stage/'mode-g-start.json',{})
                self.assertRaises(ValueError,w.gate_t,info)
            self.assertRaises(ValueError,w.fresh)
        state=w.expected_t(info)
        self.assertEqual((state['iq_captures'],state['nominal_source_ms'],state['window_seconds']),(0,[3000,3000],42))

    def test_failure_never_authorizes_normal_read_or_success(self):
        with (patch.object(w,'paired',return_value=({},b'bad')),
              patch.object(w.o,'snapshot') as observe,patch.object(w.r,'extract') as review):
            self.assertRaises(ValueError,w.retired)
            self.assertRaises(ValueError,w.review)
            observe.assert_not_called()
            review.assert_not_called()

    def test_reject_other_commands_and_nonspecific_adapter(self):
        request=w.deploy.request()
        self.assertIn('adapter serial '+w.g.PROBE, ' '.join(request))
        self.assertEqual(request[-1].count('hi3372_chip_reset run'),1)
        for action in ('erase','install','reset','repeat','retry','capture','restore'):
            self.assertRaises(ValueError,w.run,action)


if __name__=='__main__':
    unittest.main()
