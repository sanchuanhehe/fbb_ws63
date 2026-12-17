"""Offline generated receipts only. No observation process, actual trial, USB or network."""
import contextlib, struct, subprocess, sys, tempfile
from unittest import mock
from pathlib import Path
import mode_observe as m

def must_fail(f,*args):
    try:
        f(*args)
    except (ValueError, RuntimeError, FileExistsError, KeyError, FileNotFoundError):
        return
    raise AssertionError((f.__name__,args))

def t_raw(mode):
    mask=3072 if mode else 3840
    return ("""[AUDIOCTRL] BOOT ws63-audio-control-node-2 scope=control-candidate-not-full-PCM-service
[AUDIOCTRL] QUERY_SUITE_READY version=1 generation=1 query=1c07 status=0 masks=01010302 readback=1 irq=0
[AUDIOCTRL] READY node=2 client=1 server=1 host_tid=15
[AUDIOCTRL] PREBIND_WATCH generation=1 irq=0
[ACore] sle start announce in, adv_id:1
[ACore] sle adv cbk in, event:3 status:0
[AUDIOCTRL] CONNECTION id=0 state=1 reason=0 irq=0
[ACore] sle adv cbk in, event:5 status:0
[AUDIOCTRL] LLCP_BOUND acb=0 role=1 generation=1 host_tid=15
[AUDIOCTRL] QUERY_NATIVE_AUTH_ARMED generation=1 conn=0 acb=0 auth=1 enc=0 protection=0 initiator=0 irq=0
[AUDIOCTRL] CONNECTION id=0 state=2 reason=17 irq=0
[AUDIOCTRL] PREBIND_RETIRED generation=1 queued=0 delivered=0 discarded=0 scope=lifetime irq=0
[AUDIOCTRL] TM_RETIRED generation=1 queued=0 delivered=0 discarded=0 cancelled=0 rejected=0 scope=lifetime irq=0
[AUDIOCTRL] CONNECTION_RETIRED submitted=2 completed=2 rejected=0 pending=0 high=1 faults=0 producer=15 consumer=9 scope=connection-state-only irq=0
[AUDIOCTRL] HCI_QUEUE_RETIRED generation=1 acb=0 queued=0 executed=0 discarded=0 cancelled=0 rejected=0 pending=0 invalid=0 context_errors=0 producer=6 consumer=15 scope=global-queues irq=0
[AUDIOCTRL] SECURITY_HCI_RETIRED version=2 generation=1 classes=4 command_pending=0 timer_pending=0 command_faults=0 timer_faults=0 scope=boot-security-classes-not-controller-fence irq=0
[AUDIOCTRL] PARTIAL_CONTROL_RETIRED generation=1 conn=0 acquired=8 pcm_attached=0 irq=0
[AUDIOCTRL] SECURITY_CRYPTO_EPOCH_RETIRED version=1 generation=1 acb=0 phase=3 binds=1 closed=1 retired=1 admitted=1 unscoped=0 foreign=0 denied=0 callbacks=1 callback_blocked=0 faults=0 owner=15 scope=x irq=0
[AUDIOCTRL] PARENT_MATERIAL_RETIRED generation=1 fault=-9 cleared=1 scope=private-copy-only irq=0
[AUDIOCTRL] PARENT_AUTH_RETIRED generation=1 fault=-9 notification_error=0 scope=adapter-not-full-SM irq=0
[AUDIOCTRL] PARENT_MODE version=1 gen=1 conn=0 acb=0 n=160 span_ms=470 first={0} last={0} selector=5120 end=5120 changes=0 busy=0 auth=1 enc=1 irq=0
[AUDIOCTRL] PARENT_MODE_END gen=1 pair=1 auth=1 cipher=1 kdf=1 indicated=0 invalid=0 foreign=0 retired=1 cleared=1 gate=-9 attached=0 irq=0
[AUDIOCTRL] DEVICE_SERVER_HANDOFF version=2 generation=1 parent=0 type=0 address=eeef339b8d5c callback_us=123 handoff_us=345 report_us=555 deferred=1 known_peer_only=1 radio_removed=1 scope=x irq=0
[AUDIOCTRL] QUERY_MTU_END version=1 generation=0 conn=0 events=0 status=0 present=0 mtu=0 callback_version=0 foreign=0 conflict=0 initiator=peer irq=0
[AUDIOCTRL] QUERY_RESPONDER_END version=2 generation=1 conn=0 state=98 down=1 reason=17 pair_events=1 pair_status=0 auth_events=1 auth_status=0 auth_info=1 foreign=0 primary_requests=0 invalid=0 request_lcid=0 first=0 last=0 first_control=0 scope=x irq=0
""".format(mask).replace('\n','\r\n')).encode()

def g_raw(out,mode,live):
    u=m.U
    addr=bytes.fromhex(m.T_ADDRESS)
    def write(k,blob):
        assert len(blob)==m.OBJECTS[k][1]
        (out/(k+'.bin')).write_bytes(blob)
    def ints(k,x):
        write(k,struct.pack('<%dI'%len(x),*x))
    h=[0x374d4350,2,2252,4,0,0,0,0,1,0,0,0,0,1,0,live,live,0,0,0,0,0,1,1,0,0,u]
    body=bytes.fromhex('010101020102070405060606030e0606010000000100000001000000')
    scan=struct.pack('<27I',*h)
    if live:
        scan+=struct.pack('<B6sBb1xH',0,addr,3,-50,len(body))+body
    write('discovery',scan.ljust(2252,b'\0'))
    c=[0x434d4350,1,96]
    if live:
        c+=[1,9,0,0,0,u,0,0,0,1,1,1,1,1,1,16,0,0,u]
        n=struct.pack('<8I5H2B',0x50434d50,1,44,1,0,0,1,0,80,80,508,32,32,1,1)
        mask=0xc00 if mode else 0xf00
        p=[1,1,mode,4,0,1,0,0,0,1,0,1,0,1,1,0,0,200,500,1,1,0]+[1,0,0,0,0]+[1,mask,mask,0x1400,0x1400]*2
        q=[1,1,mode,0,1,1,1,0,1]
    else:
        c+=[0,3,u,0,u,u,u,0,0,0,0,u,0,u,u,0,0,0,u]
        n=bytes(44)
        p=[0,u,mode,0,0,u,u,u,u,0,u,0,u,u,u,u]+[0]*21
        q=[0]*9
    write('connection',struct.pack('<22IB6sB',*c,0,addr if live else bytes(6),0))
    write('native-parent',n)
    ints('parent-protection',[0x50525031,1,160]+p)
    ints('protection',[0x50525131,1,48]+q)

def validate(data,mode):
    m.check_t(m.t_records(data,0),mode)

def records(out,mode):
    raw=t_raw(mode)
    validate(raw,mode)
    must_fail(validate,raw,1-mode)
    must_fail(m.t_ready,raw,0)
    for text in ('FAIL where=probe','CONNECTION id=0 state=2','SERVICE_DB_WIRE x=3','QUERY_NATIVE_OPEN_ARMED x=1'):
        must_fail(validate,raw+('[AUDIOCTRL] '+text+'\r\n').encode(),mode)
    for a,b in [('gate=-9','gate=0'),('cleared=1','cleared=0'),('acquired=8','acquired=9'),
                ('PARENT_MODE_END','PARENT_DROPPED'),('PREBIND_WATCH','PREBIND_BROKEN'),
                ('n=160','n=0'),('changes=0','changes=1'),('0 state=2','1 state=2'),('eeef339b8d5c','eeef339b8d5b'),
                ('primary_requests=0','primary_requests=1'),('radio_removed=1','radio_removed=0'),
                ('event:3 status:0','event:3 status:1'),('selector=5120','selector=0'),('pair_events=1','pair_events=2')]:
        must_fail(validate,raw.replace(a.encode(),b.encode()),mode)
    for live in (0,1):
        stage='retired' if live else 'idle'
        g_raw(out,mode,live)
        row=m.decode_g(out)
        m.check_g(row,mode,stage)
        must_fail(m.check_g,row,1-mode,stage)
        must_fail(m.check_g,row,mode,'idle' if live else 'retired')
        row['request']['calls']+=1
        must_fail(m.check_g,row,mode,stage)
    print('PASS generated T/G records, cancellation, service exclusion, duplicate and mismatch cases',mode)


def tcl_model(base,mode):
    trial=base/'ws63-audio'/next(k for k,v in m.TRIALS.items() if v==mode)
    for stage in ('idle','boot','retired'):
        out=m.destination(trial,stage)
        out.mkdir(parents=True,exist_ok=False)
        (out/'operation.json').touch()
        if stage=='boot':
            for f in (out/'mode-g-start.json',trial/'mode-idle/result.json',trial/'observe/announce-request.json',
                      trial/'passive-transition/armed.json'):
                f.parent.mkdir(exist_ok=True)
                f.touch()
        for name in ('bt','acpu'):
            (out/(name+'-expected-code-info.bin')).write_bytes(bytes(72))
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
        script=base/'emulate.tcl'
        script.write_text(program)
        def run(**update):
            return subprocess.run(['tclsh',str(script),str(m.TCL)],capture_output=True,text=True,
                     env=m.environment(trial,stage)|update,timeout=2)
        result=run()
        assert result.returncode==0 and 'PEER_STAGE_OK='+stage in result.stdout,(result.stderr,result.stdout)
        (out/'openocd.log').write_text(result.stdout)
        m.g_log(out,stage)
        assert ('RESET_run' in result.stdout)==(stage=='boot')
        if stage!='boot':
            assert result.stdout.count('READ ')==7 and result.stdout.count('RELEASE')==1
            (out/'bt-expected-code-info.bin').write_bytes(b'-'*72)
            bad=run()
            assert bad.returncode and bad.stdout.count('RELEASE')==1 and bad.stdout.count('READ ')==2
            assert 'PEER_STAGE_OK' not in bad.stdout and 'AFTER=' in bad.stdout
        else:
            (trial/'mode-abort.json').touch()
            bad=run()
            assert bad.returncode and 'RESET' not in bad.stdout and 'INIT' not in bad.stdout
        for update in (dict(MODE_ID=str(1-mode)),dict(PEER_LIVE_MAP='1'),dict(PEER_STAGE='other')):
            bad=run(**update)
            assert bad.returncode and 'INIT' not in bad.stdout
    print('PASS tclsh model with no OpenOCD: fixed address count, single PMU branch, refusal and release after mismatch',mode)


def exercise(root,mode,fail):
    trial=root/'ws63-audio'/next(k for k,v in m.TRIALS.items() if v==mode)
    trial.mkdir(parents=True)
    raw=t_raw(mode)
    if fail:
        raw=raw.replace(b'gate=-9',b'gate=-8')
    i=raw.index(b'[AUDIOCTRL] CONNECTION id=')
    plan=dict(ws63_trial=trial.name,parent_protection_version=1,integr_chk_ind=mode,
              rounds=1,retry=0,source_seconds=0,role_order='FangGe G / WS63 23121309 T',
              passive_iq_auxiliary=m.iq.mode_auxiliary(),mode_g_entry_sha256=m.sha(m.TCL),
              mode_t_entry_sha256=m.sha(m.SELF))
    m.once(trial/'plan.json',plan)
    ot,og=trial/'observe',trial/'observed-3372'
    class Clock:
        tick=100_000_000_000
        def monotonic_ns(self):return self.tick
        def time_ns(self):return self.tick+500_000_000_000
        def monotonic(self):return self.tick*1e-9
    clock=Clock()
    class Session:
        def __init__(self,out,coupler_rf):
            assert out==ot and coupler_rf
            self.mapping=m.mapping()
            self.data={m.t.SERIAL:bytearray()}
            self.logs={}
        def __enter__(self):
            self.logs[m.t.SERIAL]=(ot/'23121309.uart.bin').open('xb')
            return self
        def __exit__(self,*exc):self.logs[m.t.SERIAL].close()
        def collect(self,dt):
            clock.tick+=100_000_000
            pos=len(self.data[m.t.SERIAL])
            segment=raw[pos:i if clock.monotonic()<105 else len(raw)]
            self.data[m.t.SERIAL].extend(segment)
            self.logs[m.t.SERIAL].write(segment)
            self.logs[m.t.SERIAL].flush()
    launches=[]
    class Model:
        def __init__(self,args,**kw):
            if args[0]==str(m.t.HS/'openocd'):
                assert args==m.t.reset_command(m.t.HS,m.t.SERIAL,capture_boundary=True,coupler_rf=True)
                kw['stdout'].write(b'CAPTURE_RESET_ASSERTED\nCAPTURE_RESET_RELEASED\n')
                launches.append('T')
            else:
                assert args==m.probe_args(trial,'boot')[0] and (og/'mode-g-start.json').exists()
                launches.append('G')
                lines=['BEFORE','BOOT_SAMPLE_0','BOOT_SAMPLE_1']
                (og/'openocd.log').write_text(''.join(k+'=authenticated 1 allrunning 1\n' for k in lines)+
                                               'PMU=request_sent 1\nPEER_STAGE_OK=boot\n')
            self.returncode=0
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def poll(self):return self.returncode
        def wait(self,timeout):return self.returncode
    with contextlib.ExitStack() as stack:
        for obj,key,what in ((m.iq,'TRIALS',trial.parent),(m,'ART',trial.parent),
                             (m,'time',clock),(m.iq,'time',clock),
                             (m.iq,'_require_lease',lambda:None),(m,'free_boards',lambda:None),
                             (m.t,'Session',Session),(m.g,'collect',lambda *x:None),
                             (m.g,'p2_port',lambda:contextlib.nullcontext(0)),
                             (m.t,'held_reset_boundary',lambda *a:dict(offset=0)),
                             (m,'preflight_tcl',lambda *a:'MODEL'),
                             (m.subprocess,'Popen',Model)):
            stack.enter_context(mock.patch.object(obj,key,what))
        info=m.plan(trial)
        m.iq.register_mode_preflight(trial,m.TCL,m.SELF)
        rx=trial/'passive-transition'
        rx.mkdir()
        m.once(rx/'armed.json',dict(boot=m.iq.BOOT,serial=m.iq.DEVICE,integr_chk_ind=mode,
             delay_ns=m.iq.MODE_DELAY_NS,complete=False,restored=False,
             armed_monotonic_ns=clock.monotonic_ns(),armed_unix_ns=clock.time_ns(),
             plan_sha256=m.sha(trial/'plan.json'),preflight_sha256=m.sha(trial/'mode-preflight.json')))
        if not fail:
            assert m.observe(trial,info)['g_boot']
            m.verify_window(trial,info)
            assert not (trial/'mode-abort.json').exists()
        else:
            must_fail(m.observe,trial,info)
            assert (trial/'mode-abort.json').is_file()
            must_fail(m.verify_window,trial,info)
        must_fail(m.observe,trial,info)
        assert launches==['T','G']
    print('PASS generated T/G model','mode',mode,'failure',fail,'one T + one G, no repeated launch')

import unittest


class TestModeObservation(unittest.TestCase):
    def test_tm_lifetime_is_not_an_outstanding_count(self):
        raw=t_raw(1).replace(b'TM_RETIRED generation=1 queued=0 delivered=0',
                             b'TM_RETIRED generation=1 queued=4 delivered=4')
        validate(raw,1)
        for bad in (b'queued=4 delivered=3',b'queued=4 delivered=5',b'queued=-1 delivered=-1'):
            must_fail(validate,raw.replace(b'queued=4 delivered=4',bad),1)
        must_fail(validate,raw.replace(b'delivered=4 discarded=0',b'delivered=4 discarded=1'),1)

    def test_abort_cannot_become_receiver_success(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(m.iq,'TRIALS',Path(tmp)):
            root=Path(tmp)/m.FIRST.name
            root.mkdir()
            (root/'mode-abort.json').write_text('{}')
            (root/'SHA256SUMS').write_text('')
            must_fail(m.iq.closed_integrity_trial,root)
            self.assertFalse((root/'mode-retired.json').exists())

    def test_public_records_and_tcl(self):
        with tempfile.TemporaryDirectory() as temp:
            for mode in (1,0):
                records(Path(temp),mode)
                tcl_model(Path(temp),mode)

    def test_bounded_window(self):
        for mode in (1,0):
            for fail in (False,True):
                with tempfile.TemporaryDirectory() as tmp:
                    exercise(Path(tmp),mode,fail)


if __name__ == '__main__':
    unittest.main()
