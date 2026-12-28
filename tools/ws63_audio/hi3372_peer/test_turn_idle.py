"""Purely local tests, including Tcl with a map-backed reader. No OpenOCD or USB."""
from pathlib import Path
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import turn_idle as t

SN='23121309'
PRE=b'Info : clock speed 2000 kHz\nInfo : SWD DPIDR 0x5ba02477\nInfo : Examined RISC-V core; found 1 harts\nCODE_BEGIN=running\n'
POST=b'CODE_END=running\nshutdown command invoked\n'
D,W=t.D,t.W


def data(phase,app,q,changes):
    raw={}
    dynamic=dict(zip(t.WATCH,(1,0,1)))
    dynamic.update({'audio_control.deadline':20500,D+'began_us':2500000,D+'active_us':2505000,D+'stop_us':17505100,
                    D+'stopped_us':17506100,D+'removed_us':17507100,D+'done_us':17507100,D+'last_us':24000000+phase*1000000,
                    W+'stats.executed':800+phase,W+'stats.posted':800+phase,W+'publication':800+phase,W+'stats.cancelled':0})
    for k,v in q.items():
        c=v['condition']
        width=v['width_bits']//8
        x=changes.get(k,dynamic.get(k,c if type(c) is int else 0))
        for j in range(v['size']//width):
            raw[(v['address']+j*width,width*8)]=(x>>(8*j*width))%2**(8*width)
    for a,value in t.r.native.image_witnesses(app).items():
        for i,v in enumerate(value):raw[(a+i,8)]=v
    return [f'set ram({phase},{a},{w}) {x}' for (a,w),x in raw.items()]


def simulated(mark,q,app,changes=None,override=''):
    lines=['set i 0','set naps {}','proc WS63.cpu {cmd} {return running}',
           'proc targets {target} {if {$target ne "WS63.ap1"} {error wrongTarget}}',
           'proc echo {x} {puts $x}','proc sleep {ms} {global naps; lappend naps $ms}',
           'proc read_memory {a w n} {global ram i; set v {}',
           'for {set j 0} {$j<$n} {incr j} {set p [expr {$a+$j*($w/8)}]; lappend v $ram($i,$p,$w)}',
           override,'return $v','}']
    for i,x in enumerate(changes or ({},{})):lines+=data(i,app,q,x)
    lines+=['if {[catch {',*t.program(q,app,mark),'} msg]} {puts "READBACK_FAILED=1";puts $msg}']
    run=subprocess.run(['/usr/bin/tclsh'],text=True,input='\n'.join(lines)+'\n',timeout=6,capture_output=True)
    if run.returncode or run.stderr:raise AssertionError(run.stderr)
    return PRE+run.stdout.encode()+POST


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec,cls.q,cls.app=t.inputs()
        cls.op,cls.cfg=t.operation(cls.spec,cls.q,cls.app,'f'*32)
        cls.mark=cls.op['mark']
        cls.good=simulated(cls.mark,cls.q,cls.app)
        cls.owner=t.read(t.f.run/'owners-after.log',t.OWN)
    def test_real_stopped_log_scope(self):
        s=self.spec['static']
        self.assertEqual(s['pcm_boot_lines'],[25,1304])
        self.assertEqual(s['boot']['clock_hz'],31827)
        self.assertEqual([a[0] for a in s['actual_post_boot_adv']],[0,1,2,3])
        self.assertEqual([a[0] for a in s['install_ref_adv']],[0,1,2,3,4,5])
        self.assertEqual(len(self.q),260)
        self.assertEqual((self.q['audio_control.pcm_watch']['address'],self.q[t.WATCH[2]]['address']),(0xa14a5c,0xa3073e))
        self.assertEqual(self.q['sdk.g_evt_task_env_null']['size'],64)
        self.assertNotIn('audio_control.native_acb',self.q)
    def test_template_equality(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            p=Path(tmp)
            cmd=t.rt.ap1_read_command(SN,{},p,read_commands=t.program(self.q,self.app,self.mark))
            self.assertEqual((p/'readback.cfg').read_bytes(),self.cfg)
            self.assertEqual(cmd[:-1],self.op['argv'][:-1])
        self.assertEqual(self.cfg.count(b'adapter serial 23121309\n'),1)
        self.assertEqual(self.cfg.count(b'read_memory '),1)
        self.assertEqual(self.cfg.count(b'foreach i {0 1}'),1)
        self.assertEqual(self.cfg.count(b'ti_read 0xa33c24 32 4'),1)
        self.assertNotRegex(self.cfg,rb'\b(?:halt|resume|reset|program|dump_image|load_image|write_memory|mww|exec|ws63_ap1_sync_dcache)\b')
    def test_init_session_before_parent(self):
        self.assertEqual(self.q[t.INITIAL]['condition'],1)
        for value in (0,2):
            raw=simulated(self.mark,self.q,self.app,({t.INITIAL:value},{}))
            self.assertIn(b'TURN_GUARD 0',raw)
            self.assertEqual(t.decode(self.q,self.mark,raw)['observations'],1)
    def test_layout_shift(self):
        for key,new in [('address',0xa5fffc),('size',48),('condition',1)]:
            q=copy.deepcopy(self.q);q['audio_control.pcm_watch'][key]=new
            with self.assertRaises(ValueError):t.program(q,self.app,self.mark)
    def test_two_observations_never_authorize(self):
        out=t.decode(self.q,self.mark,self.good)
        self.assertEqual(out['disposition'],'retained_prebind_fault')
        self.assertEqual(out['watch_bits'],[[1,0,1],[1,0,1]])
        self.assertTrue(out['controller_tables_empty'])
        self.assertFalse(out['unresolved'])
        self.assertTrue(out['trial_failed'])
        for key in ('quiet_proven','watch_retired','normal_release','same_boot_reuse','may_restart','may_flash','timeout_reason_recorded'):
            self.assertFalse(out.get(key))
    def test_bad_identity_never_enters_observation(self):
        raw=simulated(self.mark,self.q,self.app,({'ws63_boot_gate.gate.clock_hz':31832},{}))
        self.assertIn(b'TI_BOOT',raw)
        self.assertNotIn(b'TURN_POINT',raw)
        with self.assertRaises(ValueError):t.decode(self.q,self.mark,raw)
    def test_xip_and_width_failed(self):
        for injected in ('if {$a==0x230128} {return [lreplace $v 0 0 [expr {1^[lindex $v 0]}]]}',
                         'if {$a==0xa14ed0} {return {}}',
                         'if {$a==0xa14ed0} {return 4294967296}',
                         'if {$a==0xa23c7c} {return 1}'):
            raw=simulated(self.mark,self.q,self.app,override=injected)
            self.assertIn(b'READBACK_FAILED',raw)
            with self.assertRaises(ValueError):t.decode(self.q,self.mark,raw)
    def test_guard_rejects_additional_reads_and_redacts(self):
        for k in ('sdk.g_lm_gle_adv_desc_null','sdk.g_evt_task_env_null','sdk.gle_link_managet_list_head_null',
                  'ws63_native_tx.path.slots[0].node','ws63_native_ssap.bindings[0].link','ws63_native_work.work.pending'):
            raw=simulated(self.mark,self.q,self.app,({k:0xdeadbeef},{}))
            self.assertNotIn(b'3735928559',raw)
            self.assertIn(b'TURN_GUARD 0',raw)
            self.assertNotIn(b'TURN_POINT 1',raw)
            out=t.decode(self.q,self.mark,raw)
            self.assertEqual((out['observations'],out['disposition']),(1,'needs_review'))
            self.assertIn('point 0: '+k,out['unresolved'])
            with self.assertRaises(ValueError):t.decode(self.q,self.mark,raw.replace(b'TURN_GUARD 0',b'TURN_GUARD 1'))
    def test_pending_second_is_preserved(self):
        raw=simulated(self.mark,self.q,self.app,({}, {'ws63_native_work.work.pending':1}))
        self.assertIn(b'TURN_GUARD 1',raw)
        self.assertEqual(t.decode(self.q,self.mark,raw)['observations'],2)
    def test_time_watch_progress(self):
        for k,v in [(t.WATCH[2],0),(D+'stop_us',17504999),(D+'last_us',24000000),(W+'publication',800),
                    (W+'stats.cancelled',1),('audio_control.deadline',20501)]:
            raw=simulated(self.mark,self.q,self.app,({},{k:v}))
            self.assertEqual(t.decode(self.q,self.mark,raw)['disposition'],'needs_review')
    def test_truncated_foreign_order(self):
        for old,new in [(b'TURN_POINT 1',b'TURN_POINT 0'),(b'CODE_BEGIN=running',b'CODE_BEGIN=halted'),
                        (b'TURN_END=',b'TURN_END=2'),(POST,POST*2),(POST,b''),(b'TURN_POINT 0|',b'TURN_POINT 0|0|'),
                        (b'TURN_POINT 1|1|',b'TURN_POINT 1|9|'),(PRE,b'Error: test\n'+PRE)]:
            raw=self.good.replace(old,new)
            self.assertNotEqual(raw,self.good)
            with self.assertRaises(ValueError):t.decode(self.q,self.mark,raw)
    def test_ownership_projection(self):
        pid=101
        path=t.nodes(self.owner)[1].encode()
        self.assertTrue(json.loads(t.owner_receipt(self.owner,pid,path+b':  101\n'))['sole'])
        for raw in (path+b': 123\n',path+b': 101 123\n',b'',b'/dev/ttyUSB4: 101\n'):
            with self.assertRaises(ValueError):t.owner_receipt(self.owner,pid,raw)
    def test_offline_receipt(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as temp,patch.object(t,'OUT',Path(temp)),patch.object(t,'inputs',return_value=(self.spec,self.q,self.app)):
            op,cfg=t.operation(self.spec,self.q,self.app,'f'*32)
            live=t.owner_receipt(self.owner,101,t.nodes(self.owner)[1].encode()+b': 101\n')
            receipt=dict(exit=0,pid=101,operation_sha256=t.sha(t.js(op)),during_sha256=t.sha(live),owners_sha256=t.OWN,log_sha256=t.sha(self.good))
            for name,val in [('layout.json',t.js(self.q)),('plan.json',t.js(self.spec)),('operation.json',t.js(op)),
                             ('readback.cfg',cfg),('openocd.log',self.good),('owners-before.log',self.owner),
                             ('owners-after.log',self.owner),('during.json',live),('exit.json',t.js(receipt))]:
                t.put(t.OUT/name,val)
            self.assertEqual(t._verify(record=True),t.check())
            (t.OUT/'openocd.log').write_bytes(self.good+b' ')
            with self.assertRaises(ValueError):t.check()


if __name__=='__main__':unittest.main()
