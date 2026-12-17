"""Offline only. No OpenOCD, board access, capture process or SDK build."""
import contextlib
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import unittest
from unittest import mock

import media_observe as o
from test_ccm_selector_follower import line, row
from test_ccm_selector_packets import track, packet
import test_tx_handoff
from tx_handoff import decode_first_order

CDC=o.ART/'hi3372-ccm-dual-window-20261216'
CHECK=o.ART/'hi3372-next-media-check-20261217/verification'
RAW=(CDC/'observe/23121309.uart.bin').read_bytes()


def current():
    slots=[row(0,0,0),row(1,13,1),row(2,10,1,0x8090),row(1,44,32),row(2,41,32,0x8000)]
    return line(slots,version=2,mask=31)+b''.join(track(i,[packet(i,n) for n in range(1,33)]) for i in (1,0))


class Media(unittest.TestCase):
    def setUp(self):
        CHECK.mkdir(parents=True,exist_ok=True)
        work=tempfile.TemporaryDirectory(dir=CHECK)
        self.addCleanup(work.cleanup)
        self.trial=Path(work.name)/'ws63-audio'/o.TRIAL.name
        self.trial.mkdir(parents=True)

    def test_static(self):
        result=o.static_check(o.TRIAL)
        self.assertEqual(len(result['objects']),46)
        self.assertEqual(result['objects']['tx-first-order'],('hi3372_tx_first_order',0x60006ef8,76))
        self.assertEqual(sum(n[2] for n in result['objects'].values()),19435)
        self.assertEqual(result['code_info'],dict(acpu=72,bt=72))
        self.assertRaises(ValueError,o.static_check,CDC)

    def test_plan(self):
        p=o.get(CDC/'plan.json')
        def check():
            (self.trial/'plan.json').write_text(json.dumps(p))
            return o.plan(self.trial)
        self.assertRaises(ValueError,check)
        del p['ccm_dual_version']
        p.update(ws63_trial=self.trial.name,ws63_deployment=self.trial.name,hi3372_trial=self.trial.name,
                 signed=o.SIGNED,elf=o.ELF,fangge_after=o.FULL,ws63_signed=o.T_SIGN,ws63_package=o.T_PKG,
                 ws63_elf=o.T_ELF,readback_309_expected=o.T_FULL,media_stages_version=1,
                 tx_first_order=1,vendor_ccm_selector_version=2)
        self.assertEqual(check()['hi3372_signed_sha256'],o.SIGNED)
        for k,v in (('tx_first_order',True),('vendor_ccm_selector_version',1),('retry',1),
                    ('parent_protection_version',1),('integr_chk_ind',1),('nominal_frames',1)):
            with mock.patch.dict(p,{k:v}):
                self.assertRaises(ValueError,check)

    def test_tcl_model(self):
        # No target commands, mocked Tcl procedures only.
        program="""
proc init {} {puts INIT}
proc echo {x} {puts $x}
proc hi3372_mcpu_status {} {return {authenticated 1 allrunning 1}}
proc hi3372_chip_reset {arg} {puts RESET_$arg; return {request_sent 1}}
proc sleep {ms} {}
proc hi3372_mcpu_connect {} {puts CONNECT}
proc halt {} {puts HALT}
proc hi3372.mcpu {args} {}
proc adapter {args} {puts "SPEED $args"}
proc dump_image {path addr len} {
    puts "READ $addr $len"
    set fp [open $path wb]
    puts -nonewline $fp [string repeat [binary format c 0] $len]
    close $fp
}
proc hi3372_debug_release {} {puts RELEASE}
proc shutdown {} {puts SHUTDOWN}
if {[catch {source [lindex $argv 0]} s]} {puts stderr $s;exit 1}
"""
        script=self.trial/'emulate.tcl'
        script.write_text(program)
        for stage in ('idle','boot','retired'):
            out=o.outdir(self.trial,stage)
            out.mkdir(exist_ok=True)
            (out/(stage+'-operation.json')).touch()
            if stage=='boot':
                for f in (out/'mode-g-start.json',self.trial/'hi3372-boot-records/result.json',
                          self.trial/'observe/announce-request.json',self.trial/'passive-transition/armed.json'):
                    f.parent.mkdir(exist_ok=True)
                    f.touch()
            if stage=='retired':
                for f in (out/'window.json',self.trial/'observe/result.json',
                          self.trial/'passive-transition/result.json'):
                    f.touch()
            for name in ('bt','acpu'):
                (out/(name+'-expected-code-info.bin')).write_bytes(bytes(72))
            def run(**update):
                return subprocess.run(['tclsh',str(script),str(o.TCL)],capture_output=True,text=True,
                                      env=o.environment(self.trial,stage)|update,timeout=3)
            result=run()
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('PEER_STAGE_OK='+stage,result.stdout)
            if stage=='boot':
                self.assertEqual(result.stdout.count('RESET_run'),1)
                self.assertNotIn('HALT',result.stdout)
                self.assertNotIn('READ',result.stdout)
                (self.trial/'media-abort.json').touch()
                self.assertNotIn('INIT',run().stdout)
            else:
                expected=[(0x7002d100,72),(0x7020d100,72)]+[(a,n) for _,a,n in o.layout().values()]
                observed=[(int(a,16),int(n)) for a,n in re.findall(r'READ (\S+) (\d+)',result.stdout)]
                self.assertEqual(observed,expected)
                self.assertNotIn('RESET_run',result.stdout)
                self.assertEqual(result.stdout.count('RELEASE'),1)
                (out/'bt-expected-code-info.bin').write_bytes(b'-'*72)
                bad=run()
                self.assertNotEqual(bad.returncode,0)
                self.assertEqual(bad.stdout.count('READ '),2)
                self.assertEqual(bad.stdout.count('RELEASE'),1)
            for update in (dict(MEDIA_SIGNED='wrong'),dict(PEER_LIVE_MAP='1'),dict(PEER_STAGE='other')):
                bad=run(**update)
                self.assertNotEqual(bad.returncode,0)
                self.assertNotIn('INIT',bad.stdout)

    def test_old_idle_and_fault(self):
        source=CDC/'hi3372-boot-records'
        for k,_ in o.g.records_for(o.g.CCM_SELECTOR_LAYOUT):
            name=k+'.bin'
            (self.trial/name).write_bytes((source/name).read_bytes())
        (self.trial/'tx-first-order.bin').write_bytes(bytes(76))
        o.idle_state(self.trial)
        (self.trial/'tx-first-order.bin').write_bytes(bytes(75)+b'1')
        self.assertRaises(ValueError,o.idle_state,self.trial)
        self.assertEqual(o.quiet_t(RAW),'connected_then_disconnected')
        self.assertRaises(ValueError,o.quiet_t,RAW.split(b'[AUDIOCTRL] CONNECTION id=0 state=2')[0])
        self.assertEqual(o.quiet_t(RAW.replace(b'[AUDIOCTRL] CONNECTION id=0 state=2',b'LOST')),
                         'incomplete_connection_rows_retired_parent')
        self.assertRaises(ValueError,o.quiet_t,RAW.replace(b' down=1 ',b' down=0 '))
        self.assertEqual(o.log_proof(CDC/'observed-3372','boot'),o.sha(CDC/'observed-3372/normal-restart.log'))

    def test_unchanged_v1_refused(self):
        def fetch(name):
            if name=='tx-first-order':
                return bytes(76)
            return (CDC/'observed-3372'/(name+'.bin')).read_bytes()
        r=o.analyse(fetch,RAW)
        self.assertTrue(r['first_tx_handoff'])
        self.assertFalse(r['order_observed'])
        self.assertEqual(r['fangge']['valid'],0)
        self.assertIn('selector line',r['errors']['joint'])
        self.assertIsNone(r['media_pass'])


    def test_window_without_board(self):
        tr=self.trial
        ot,og=tr/'observe',tr/'observed-3372'
        (tr/'passive-transition').mkdir()
        (tr/'passive-transition/armed.json').write_text('{}')
        (tr/'plan.json').write_text('{}')
        info=dict(trial=tr.name,plan_sha256=o.sha(tr/'plan.json'))
        class Clock:
            tick=100_000_000_000
            def monotonic_ns(self):
                return self.tick
            def time_ns(self):
                return self.tick+1_000_000_000_000
        clock=Clock()
        pos=RAW.index(o.t.ANNOUNCE)
        events=[]
        def collect(fd,raw,wait):
            clock.tick+=200_000_000
            if (og/'armed').is_file() and not ot.is_dir():
                ot.mkdir()
                (ot/'23121309.uart.bin').write_bytes(RAW[:pos+len(o.t.ANNOUNCE)])
                o.once(ot/'announce-request.json',dict(serial=o.t.SERIAL,receipt_monotonic_ns=clock.tick,
                       uart_offset=pos,text=o.t.ANNOUNCE.decode()))
                events.append('announce')
        class Model:
            def __init__(self,args,**kw):
                assert args==o.g.probe_command(og/'normal-restart.log',o.TCL)
                assert (og/'mode-g-start.json').exists() and kw['env']['PEER_STAGE']=='boot'
                events.append('G')
                (og/'normal-restart.log').write_bytes((CDC/'observed-3372/normal-restart.log').read_bytes())
                self.returncode=0
            def __enter__(self):
                return self
            def __exit__(self,*args):
                pass
            def poll(self):
                return self.returncode
            def wait(self,timeout):
                return self.returncode
        with contextlib.ExitStack() as stack:
            for obj,key,val in ((o,'time',clock),(o.g,'collect',collect),
                                (o.g,'p2_port',lambda:contextlib.nullcontext(0)),
                                (o.g,'require_free_retired_probe',lambda:None),
                                (o.iq,'require_armed',lambda trial:None),
                                (o.subprocess,'Popen',Model)):
                stack.enter_context(mock.patch.object(obj,key,val))
            self.assertTrue(o.observe(tr,info)['g_boot'])
            self.assertEqual(events,['announce','G'])
            self.assertRaises(FileExistsError,o.observe,tr,info)
            self.assertEqual(events,['announce','G'])
            o.once(ot/'result.json',dict(boot_count=1,start_seen=True))
            self.assertEqual(o.window_witness(tr,info,RAW,0)['boot_exit'],0)
            self.assertRaises(ValueError,o.window_witness,tr,info,b'X'+RAW[1:],0)
            self.assertFalse((og/'result.json').exists())

    def test_g_preflight_binds_t(self):
        tr=self.trial
        ot,og=tr/'observe',tr/'observed-3372'
        for d in (ot,og,tr/'passive-transition'):
            d.mkdir()
        (tr/'passive-transition/armed.json').write_text('{}')
        (tr/'plan.json').write_text('{}')
        gate=dict(plan_sha256=o.sha(tr/'plan.json'),tcl_sha256=o.sha(o.TCL))
        o.once(og/'tcl-preflight.json',gate)
        now=o.time.monotonic_ns()
        pos=RAW.index(o.t.ANNOUNCE)
        mark=dict(serial=o.t.SERIAL,receipt_monotonic_ns=now,uart_offset=pos,text=o.t.ANNOUNCE.decode())
        o.once(ot/'announce-request.json',mark)
        with mock.patch.object(o.iq,'require_armed',lambda _:None):
            for data in (RAW[:pos],RAW[:pos+len(o.t.ANNOUNCE)].replace(b'QUERY_SUITE_READY',b'QUERY_SUITE_WRONG'),
                         RAW[:RAW.index(b'[AUDIOCTRL] CONNECTION id=')+40]):
                (ot/'23121309.uart.bin').write_bytes(data)
                self.assertRaises(ValueError,o.marker_info,tr,now,gate)
                self.assertFalse((og/'mode-g-start.json').exists())
            (ot/'23121309.uart.bin').write_bytes(RAW[:pos+len(o.t.ANNOUNCE)])
            (tr/'media-abort.json').touch()
            self.assertRaises(ValueError,o.marker_info,tr,now,gate)
            self.assertFalse((og/'mode-g-start.json').exists())

    def test_log_extents(self):
        tr=self.trial
        idle,retired=o.outdir(tr,'idle'),o.outdir(tr,'retired')
        for d,src,tag in ((idle,'hi3372-boot-records','idle'),(retired,'observed-3372','retired')):
            d.mkdir()
            log=(CDC/src/'records.log').read_text()
            path=d/'records.log'
            path.write_text(log)
            self.assertRaises(ValueError,o.log_proof,d,tag)
            text=log.replace('AFTER=DMSTATUS','dumped 76 bytes in 0.01s (1.000 KiB/s)\nDump image success!\nAFTER=DMSTATUS')
            path.write_text(text.replace('PEER_STAGE_OK=retired','PEER_STAGE_OK='+tag))
            self.assertEqual(o.log_proof(d,tag),o.sha(path))
        (retired/'records.log').write_text((idle/'records.log').read_text().replace('PEER_STAGE_OK=idle','PEER_STAGE_OK=retired'))
        self.assertRaises(ValueError,o.log_proof,retired,'retired')

    def test_order(self):
        sample=test_tx_handoff.TransportHandoff()
        sample.setUp()
        order,h,d,c=sample.first_samples()
        x=decode_first_order(order,h,d,c)
        self.assertEqual((x['member_pending'],x['second_call_phase']),(3,'after'))
        self.assertIsNone(x['completion_psn'])
        self.assertIsNone(x['actual_txpd'])
        self.assertIsNone(x['mic'])
        self.assertRaises(ValueError,decode_first_order,order[:-1],h,d,c)

    def test_distinct_v2(self):
        pts,pd=o.t_stages(current(),(1,1,0,1))
        self.assertTrue(pd['complete'])
        self.assertEqual([(p['stage'],p['event']) for p in pts['points'][-2:]],[('tx_32',44),('rx_32',41)])
        self.assertRaises(ValueError,o.t_stages,current(),(1,1,0,2))
        self.assertRaises(ValueError,o.t_stages,RAW,(1,1,0,1))

    def test_synthetic_join(self):
        # Replace the two new telemetry inputs IN MEMORY only. Never emit simulated evidence as a trial.
        def fetch(name):
            if name=='tx-first-order':
                return struct.pack('<9I10H5I',0x314f3441,1,76,1,1,8,0,162,0,0,1,2,1,3,4,5,2,2,0,0,7,6,0,16)
            return (CDC/'observed-3372'/(name+'.bin')).read_bytes()
        modified=re.sub(rb'(?m)^(?:\[AUDIOCTRL\] CCM_(?:SELECTOR_RETIRED|PD|BLOCK) [^\n]+\n)+',
                        lambda _:current(),RAW)
        r=o.analyse(fetch,modified)
        self.assertEqual(r['errors'],{})
        self.assertEqual(r['tx_first_order']['second_call_phase'],'after')
        self.assertTrue(r['terminal_loss']['quarantine'])
        self.assertFalse(r['normal_release'])
        self.assertEqual(r['fangge']['callbacks'],0)
        self.assertEqual(r['ws63']['RX_NATIVE'][0]['queued'],0)
        self.assertIsNone(r['media_pass'])
        self.assertIsNone(r['independent_mic'])
        self.assertFalse(r['rf_assessed'])
        json.dumps(r)


if __name__=='__main__':
    unittest.main()
