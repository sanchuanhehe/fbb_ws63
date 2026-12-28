"""Paired E310 operator. No CLI or board access. One shared scan per fresh arm."""
import fcntl
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import time
from types import SimpleNamespace

from boot_ab import A,B,TRIALS,ARMED,ROOT,PEER,sha,read,get,check,canonical,once,arm
import passive_transition as pt
import passive_fixed as fx

rf=pt.rf
GAINS=(40,0)
LOGIN='4f8ccf99eeb41ffdaf65c8936514e10f1bf42748b4aa895a91313c71e6c08030'
HERE=Path(__file__).resolve()


def auxiliary():
    return dict(enabled_if_ready=True,required_before_boot=True,attempts=1,repeat=0,
                trigger_delay_ns=pt.DELAY_NS,scans=rf.DUAL_SAMPLES,channels=['RX1 antenna','RX2 309 coupler'],
                center_hz=2441000000,rate=16000000,bandwidth_hz=10000000,boot=pt.BOOT,serial=pt.DEVICE)


def profile():
    source=json.loads(pt.pinned(pt.PROFILE,pt.PROFILE_SHA))
    check(source['dual_iq']==rf.DUAL_PROFILE,'unchanged ADC plan required')
    source['dual_iq']=fx.fixed_dual_profile(*GAINS)
    return source


def require_plan(trial,plan_hash):
    data=read(trial/'plan.json',plan_hash)
    p=json.loads(data)
    check(trial in TRIALS and trial.resolve()==trial and p['ws63_trial']==p['hi3372_trial']==trial.name and
          p['boot_arm']==arm(trial) and p['pair_sha256']==sha(read(ARMED)) and
          p['passive_iq_auxiliary']==auxiliary() and p['iq_captures']==1 and
          p['rounds']==1 and p['retry']==0 and p['signed'] and
          not (trial/'media-abort.json').exists(),'missing or wrong paired receiver contract')


def expected(raw,frozen):
    check(raw['serial']==pt.DEVICE and raw['boot']==pt.BOOT and raw['delay_ns']==pt.DELAY_NS and
          raw['plan_sha256']==frozen,'wrong E310 boot, timing or trial')


def require_armed(trial):
    frozen=sha(read(trial/'plan.json'))
    require_plan(trial,frozen)
    out=trial/'passive-transition'
    mark=get(out/'armed.json')
    expected(mark,frozen)
    check(0<=time.monotonic_ns()-mark['armed_monotonic_ns']<40_000_000_000 and
          0<=time.time_ns()-mark['armed_unix_ns']<40_000_000_000 and
          mark['complete'] is False and mark['restored'] is False and
          not any((out/name).exists() for name in ('trigger.json','result.json','transition.iq16')),
          'stale or already consumed A/B receiver lease')
    check(get(out/'plan.json')==profile(),'changed ADC profile')
    configured=get(out/'receiver.json')
    check(configured['configured'] is True and not configured['captures'] and
          configured['restored'] is False and configured['serial']==pt.DEVICE and
          configured['dual_profile']==profile()['dual_iq'] and
          [i['gain_db'] for i in configured['configured_dual']['inputs']]==list(GAINS),
          'receiver not in measured manual/manual state')
    pt._require_lease()


class Receiver(fx.FixedDualReceiver):
    """Also verify the per-arm seal at the existing transition's DMA boundary."""
    def capture(self,label,samples):
        require_plan(self.out.parent,self.frozen)
        check(label=='transition' and samples==rf.DUAL_SAMPLES and not self.state['captures'] and
              get(self.out/'plan.json')==profile(),'wrong DMA count or profile')
        return super().capture(label,samples)


def recorded(trial):
    """Check physical mode, shared DMA and idle restore separately from attribution."""
    out=trial/'passive-transition'
    frozen=sha(read(trial/'plan.json'))
    require_plan(trial,frozen)
    result=get(out/'result.json')
    expected(result,frozen)
    s=get(out/'receiver.json')
    check(result['complete'] is True and result['restored'] is True and
          not {'failure','restore_failure'}.intersection(result) and
          s['boot_id']==pt.BOOT and s['serial']==pt.DEVICE and s['restored'] is True and
          s['scan_before']==s['scan_after']==['0']*4 and
          s['buffer_length_before']==s['buffer_length_after']=='4096' and
          s['dual_profile']==get(out/'plan.json')['dual_iq']==profile()['dual_iq'],'incomplete capture/restore')
    inv=s['inventory']
    for stage in ('inventory','configured','armed','after','restored'):
        key=stage+'_dual'
        layout=fx.fixed_layout(read(out/f'iio-{key}.txt').decode(),inv['ad9361-phy'],inv['cf-ad9361-lpc'],
                               serial=pt.DEVICE,gains=None if stage in ('inventory','restored') else GAINS)
        check(layout==s[key],'wrong real IIO readback '+stage)
    row,=s['captures']
    check(row['complete'] is True and row['live_mask']==[1]*4 and row['live_buffer_enabled'] is True and
          row['local_bytes']==rf.DUAL_BYTES==pt._file(out/'transition.iq16').stat().st_size and
          row['summary']['scans']==rf.DUAL_SAMPLES and result['summary']==row['summary'],
          'incomplete shared scan')
    return dict(scans=rf.DUAL_SAMPLES,manual_db=list(GAINS),restored=True,
                result_sha256=pt._sha(out/'result.json'),rf_identity_verified=False)


def run(trial,plan_hash,gate):
    """Use precisely the sealed local OEM operator and strict per-boot host identity."""
    check(Path.cwd()==ROOT and HERE==PEER/'boot_ab_iq.py' and trial in (A,B),'wrong receiver owner')
    require_plan(trial,plan_hash)
    check(gate['plan_sha256']==plan_hash and not any((trial/name).exists() for name in
          ('observe','observed-3372','passive-transition','observe-exits.json')),'stale or active window')
    out=trial/'passive-transition'
    out.mkdir(mode=0o700)
    once(out/'tcl-preflight.json',gate)
    with pt.PROFILE.open('rb') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        spec=profile()
        ref=rf.reference_module(pt.REFERENCE)
        once(out/'plan.json',spec)
        for name,code in [('adapter',pt.pinned(Path(rf.__file__),pt.ADAPTER_SHA)),
                          ('reference',ref._ws63_pinned_source),('trigger',read(Path(pt.__file__))),
                          ('fixed',read(Path(fx.__file__))),('operator',read(HERE))]:
            with (out/f'{name}.executed.py').open('xb') as f:
                f.write(code)
        known=out/'known_hosts'
        with known.open('xb') as f:
            f.write(pt.pinned(pt.POWERED/'known_hosts-current',pt.HOSTS_SHA))
        login=pt._file(pt.TRIALS/'hi3372-tx-wire-gated-window-20261213'/'receiver-once.py')
        pt.pinned(login,LOGIN)
        opts=SimpleNamespace(host=pt.HOST,known_hosts=known,identity=Path('/dev/null'))
        with tempfile.TemporaryDirectory(prefix='ws63-e310-') as scratch:
            socket=scratch+'/ctl'
            remote=rf.Remote(ref,opts,out,socket)
            remote.base[1:1]=['-o','GlobalKnownHostsFile=/dev/null','-o','UpdateHostKeys=no',
                              '-o','PreferredAuthentications=publickey','-o','ConnectionAttempts=1']
            try:
                runpy.run_path(str(login))['login'](known,socket)
                remote.base[1:1]=['-o','ControlMaster=no','-o','ProxyCommand=false']
                rx=Receiver(remote,ref,out,pt.BOOT,serial=pt.DEVICE,rx1_gain_db=GAINS[0],rx2_gain_db=GAINS[1])
                rx.frozen=plan_hash
                pt.run_window(trial,rx,spec['iq'],frozen_sha=plan_hash)
            finally:
                if not remote.pending and Path(socket).exists():
                    subprocess.run(['ssh','-F','/dev/null','-S',socket,'-O','exit','root@'+pt.HOST],check=True)
    return recorded(trial)
