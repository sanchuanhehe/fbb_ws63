"""Pure host models. Keep all temporary files under /tmp. No real commands, devices, SDK or firmware."""
from contextlib import nullcontext, ExitStack
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import restart_slots_g as a
import rs01_release as r
import test_rs01_release as m
from test_loader_boot import OK as BOOT_OK

class Operator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        m.Release.setUpClass()
        cls.before,cls.after,cls.pkg=m.Release.before,m.Release.after,m.Release.pkg

    def setUp(self):
        stack=ExitStack()
        self.addCleanup(stack.close)
        root=Path(stack.enter_context(tempfile.TemporaryDirectory(dir='/tmp')))
        self.inst=root/a.INSTALL.name
        trial=root/a.W.name
        trial.mkdir()
        self.pack=self.inst/'verified-pack'
        self.pack.mkdir(parents=True)
        self.fixed=dict(signed='a'*64,previous_sha256=r.BEFORE,flash_sha256=r.sha(self.after),
                        manifest_sha256='b'*64,predecessor_readback_sha256=r.rq.FULL,extension_sha256=r.EXT)
        self.inputs=dict(action='install',original=self.before,installed=self.after,pkg=self.pkg,
                         window=r.SIZE,partial=None)
        self.doc=dict(trial=trial.name,serial=a.g.PROBE,flash_range=[0x2d000,0x156000],
                       controller_sha256=a.CONTROLLER,g_package=r.sha(self.pkg),g_restore='d'*64,**self.fixed)
        self.plan=trial/'plan.json'
        self.plan.write_text(json.dumps(self.doc))
        self.digest=r.sha(self.plan.read_bytes())
        self.marker=self.inst/'g-action-used'
        self.used=self.inst/'installed'
        self.log=[]
        self.fault=None
        self.guard_calls=0
        self.restored=a.prior.INSTALL
        self.real_boot=a.boot.boot
        self.boot_calls=0
        self.line=None
        stack.enter_context(patch.multiple(a,INSTALL=self.inst,W=trial,PACK=self.pack,owners=self.owners))
        stack.enter_context(patch.multiple(r,FULL=r.sha(self.after),INSTALL=r.sha(self.pkg),RESTORE='d'*64))
        stack.enter_context(patch.object(a,'fixed',return_value=self.fixed))
        stack.enter_context(patch.object(r,'arguments',return_value=self.inputs))
        stack.enter_context(patch.object(a.g,'_ram',return_value={'ram_loader':'fixture'}))
        stack.enter_context(patch.object(a.prior,'sys',SimpleNamespace(
            executable='no-bootstrap',flags=SimpleNamespace(isolated=True,dont_write_bytecode=True))))
        stack.enter_context(patch.object(a.prior,'subprocess',SimpleNamespace(
            Popen=self.listener,run=self.pmu,STDOUT=-1)))
        self.port=stack.enter_context(patch.object(a.g.handshake,'p2_port',side_effect=self.p2))
        stack.enter_context(patch.object(a.g.up,'Line',side_effect=self.open_model))
        stack.enter_context(patch.object(a.boot,'boot',side_effect=self.simulated_boot))

    def owners(self,root,name):
        self.assertEqual(root,self.inst)
        self.log.append(name)
        data=b'HSLink=/dev/bus/usb/000/001, 309=/dev/bus/usb/000/002 P2=/dev/ttyUSB101 309_uart=/dev/ttyUSB102\n'
        if self.fault=='remap' and name=='owners-before-g.log':data=b'changed'
        (root/name).write_bytes(data)
        return data

    def listener(self,args,**kw):
        self.assertEqual(self.marker.read_text().strip(),self.digest)
        self.assertEqual(args[-3:],[str(self.inst/'ram-loader'),'--seconds','33'])
        self.assertEqual(args[0],'no-bootstrap')
        self.log.append('listener')
        f=self.inst/'ram-loader/handshake/armed'; f.parent.mkdir(parents=True)
        f.write_text(str(time.monotonic_ns()-(10**10 if self.fault=='stale' else 0)))
        return nullcontext(SimpleNamespace(poll=lambda:None,wait=lambda:int(self.fault=='handshake')))

    def pmu(self,args,**kw):
        self.assertEqual(args,a.request())
        self.assertIn('adapter serial '+a.g.PROBE,' '.join(args))
        self.assertEqual(args[-1].count('hi3372_chip_reset run'),1)
        self.log.append('pmu')
        return SimpleNamespace(returncode=0)

    def p2(self):
        self.assertEqual(self.log.count('pmu'),1)
        self.log.append('port')
        return nullcontext(-1)

    def open_model(self,fd):
        self.assertEqual(fd,-1)
        extra=self.before[r.PREFIX:]
        prev=self.before; new=self.after
        if self.fault=='extra':extra=m.changed(extra,-1)
        if self.fault=='prefix':prev=m.changed(prev,0)
        if self.fault=='tail':new=m.changed(new,-1)
        self.line=m.Tape(extra,prev,new,self.fault)
        self.line.pending=bytearray();self.line.fd=-1;self.line.quiet=lambda:b''
        return self.line

    def simulated_boot(self,line,original,after,proof,out,verified,window):
        self.assertIs(line,self.line)
        self.assertEqual(verified,self.after)
        self.assertEqual((proof,out,window),(self.inst/'flash3372',self.inst/'first-boot',r.SIZE))
        self.assertEqual(line.count,1)
        self.boot_calls+=1
        def feed(fd,data,reads):
            self.assertEqual(fd,-1)
            data.extend(BOOT_OK if self.fault!='boot' else b'absent')
            reads.append((time.monotonic_ns(),0,len(data)))
        self.real_boot(line,original,after,proof,out,verified=verified,window=window,capture_rx=feed)

    def guard(self):
        self.guard_calls+=1
        return dict(plan_sha256='e'*64 if self.fault=='changed' and self.guard_calls==3 else self.digest)

    def model(self):
        with patch.object(a,'_context'):
            return a.install(self.digest,self.guard)

    def test_install_order_and_replay(self):
        self.assertEqual(self.model()['flash_sha256'],r.sha(self.after))
        self.assertEqual(self.log,['owners-3372.log','owners-before-g.log','listener','pmu','port','owners-after-g.log'])
        self.assertEqual(self.guard_calls,3)
        self.assertEqual(self.boot_calls,1)
        self.assertEqual(self.line.count,1)
        self.assertEqual(self.used.read_text(),self.marker.read_text())
        self.assertEqual(self.restored,a.prior.INSTALL)
        self.assertNotEqual(a.INSTALL,a.prior.INSTALL)
        self.assertEqual(a.receipt(self.digest)['previous_sha256'],r.BEFORE)
        self.assertRaises(ValueError,self.model)
        self.assertEqual(self.log.count('pmu'),1)
        self.assertEqual(self.port.call_count,1)

    def test_wrong_range_and_stale_plan(self):
        with patch.object(a,'_context'):
            for name,value in [('trial','old'),('serial','unbound'),('flash_range',[r.START,r.EXTRA]),
                               ('previous_sha256',r.rq.FULL),('controller_sha256','c'*64),
                               ('g_package','e'*64),('g_restore','e'*64),('extension_sha256','e'*64)]:
                self.plan.write_text(json.dumps(self.doc|{name:value}))
                with self.subTest(field=name),self.assertRaises(ValueError):
                    a.install(r.sha(self.plan.read_bytes()),self.guard)
            with self.assertRaises(ValueError):a.install(self.digest,self.guard)
        self.assertEqual(self.log,[])
        self.assertFalse(self.marker.exists())

    def test_marker_required(self):
        with patch.object(a,'_context'),self.assertRaises(ValueError):a._program(self.inputs)
        self.port.assert_not_called()

    def failure(self,fault,pmu,d2,boot):
        self.fault=fault
        self.assertRaises(ValueError,self.model)
        self.assertFalse(self.used.exists())
        self.assertEqual(self.marker.exists(),fault!='remap')
        self.assertEqual(self.log.count('pmu'),pmu)
        self.assertEqual(self.line.count if self.line else 0,d2)
        self.assertEqual(self.boot_calls,boot)
        with self.assertRaises(ValueError):self.model()
        self.assertEqual(self.log.count('pmu'),pmu)
        self.assertEqual(self.line.count if self.line else 0,d2)
        self.assertEqual(self.boot_calls,boot)

    def test_ownership(self):self.failure('remap',0,0,0)
    def test_stale(self):self.failure('stale',0,0,0)
    def test_loader_failure(self):self.failure('handshake',1,0,0)
    def test_changed_guard(self):self.failure('changed',1,0,0)
    def test_extension_failure(self):self.failure('extra',1,0,0)
    def test_whole_preimage_failure(self):self.failure('prefix',1,0,0)
    def test_refused(self):self.failure('refused',1,1,0)
    def test_bad_ack(self):self.failure('bad_ack',1,1,0)
    def test_readback_failure(self):self.failure('tail',1,1,0)
    def test_bad_boot(self):self.failure('boot',1,1,1)

if __name__=='__main__':unittest.main()
