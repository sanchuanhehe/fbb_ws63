"""Two coherent stopped-media TaskCB observations; no reset/flash/app writes.

Requires an existing round's quiet-resource and full-image receipts. Reads the
same boot with the pinned108B TaskCB layout, halts/resumes each CPU twice, never
waits/retries until a transient pending/producing bit happens to become zero.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from periodic_native_snapshot import GDB,HS,ROOT,QUIET,locations,observations,quiet
from application_radio_role import round_nodes,policy as role_policy


def owner_fields(retired_idle=False, *, source_prepare=False):
    if type(retired_idle) is not bool or type(source_prepare) is not bool:
        raise ValueError('typed retired-idle and scratch preparation selections required')
    result=dict(QUIET)
    result.update({k:"'ws63_native_work.c'::work."+k for k in
        ('host_tid','producer_tid','have_tid','pending','producing','enabled','publication')})
    result.update({k:"'ws63_native_work.c'::work.stats."+k for k in ('posted','executed')})
    result.update(task_array='g_osTaskCBArray',task_count='g_taskMaxNum',
        endpoint_phase="'audio_pcm_endpoint.c'::endpoint.phase",core_state="'ws63_platform.c'::instance.state")
    for k in ('tx_used','rx_used','credits'):result[k]="'ws63_platform.c'::instance.stats."+k
    if retired_idle:
        result.update(idle_token="'ws63_native_work.c'::idle.token",
            idle_invalid="'ws63_native_work.c'::idle.stats.invalid",
            idle_saturated="'ws63_native_work.c'::idle.stats.saturated",
            deadline_active="'ws63_native_deadline.c'::deadline.stats.active",
            deadline_armed="'ws63_native_deadline.c'::deadline.stats.armed",
            deadline_fault="'ws63_native_deadline.c'::deadline.fault")
    if source_prepare:
        result.update(preparing="'ws63_native_work.c'::work.preparing",
            prepare_due="'ws63_native_work.c'::work.prepare_due",
            prepared_done="'audio_pcm_endpoint.c'::source_owner.prepared_done",
            source_borrows="'ws63_platform.c'::instance.source_borrows")
    return result


def task_fields(v):
    base=v['task_array'];count=v['task_count']
    if type(base) is not int or type(count) is not int or not (0<count<=128 and
        base%4==0 and 0xa00000<=base<base+count*108<=0xa80000):raise ValueError('bounded pinned TaskCB array required')
    result={}
    tids=(v['host_tid'],v['producer_tid'],6)
    if len(set(tids))!=3 or any(type(t) is not int or not 0<=t<count for t in tids):raise ValueError('three distinct task IDs required')
    for name,tid in zip(('Host','producer','observed_BT'),tids):
        result[name+'_state_priority']=dict(address=base+tid*108+4,size=4)
        result[name+'_ID_entry']=dict(address=base+tid*108+20,size=8)
    return result


def observation(before,after,entries,retired_idle=False,*,relay_ready=False,source_prepare=False):
    checks={};tasks={}
    try:
        if type(relay_ready) is not bool:raise ValueError('typed relay priority selection required')
        fields=owner_fields(retired_idle,source_prepare=source_prepare)
        checks['typed_complete']=all(type(v.get(k)) is int and 0<=v[k]<2**64
            for v in (before,after) for k in fields)
        if retired_idle:
            checks['idle_policy_retired']=all(v[k]==0 for v in (before,after) for k in
                ('idle_token','idle_invalid','idle_saturated','deadline_active','deadline_armed','deadline_fault'))
        if source_prepare:
            checks['scratch_retired']=all(v[k]==0 for v in (before,after)
                for k in ('preparing','prepare_due','prepared_done','source_borrows'))
        checks['native_resources']=quiet(before) and quiet(after)
        checks['stopped_public_media']=all(v['endpoint_phase'] in (8,9) and v['core_state']==0 and
            v['tx_used']==v['rx_used']==0 and v['credits']==2 for v in (before,after))
        immutable=('host_tid','producer_tid','have_tid','enabled','task_array','task_count','endpoint_phase','core_state','credits')
        checks['stable_identity']=all(before[k]==after[k] for k in immutable) and before['have_tid']==before['enabled']==1
        checks['bounded_transient_work']=all(v[k] in (0,1) for v in (before,after) for k in ('pending','producing'))
        checks['empty_work_progress']=all(0<=before[k]<after[k]<2**32 for k in ('posted','executed'))
        task_fields(before);task_fields(after)
        for name,tid,priority in (('Host',before['host_tid'],11),('producer',before['producer_tid'],10 if relay_ready else 25),('observed_BT',6,1)):
            sp=after[name+'_state_priority'];ie=after[name+'_ID_entry']
            if type(sp) is not int or not 0<=sp<2**32 or type(ie) is not int or not 0<=ie<2**64:raise ValueError('typed TaskCB words required')
            t=dict(tid=ie&0xffffffff,entry=ie>>32,state=sp&0xffff,priority=sp>>16)
            checks[name]=t['tid']==tid and t['priority']==priority and not t['state']&1 and t['entry']==entries[name]
            tasks[name]=t
    except (KeyError,TypeError,ValueError) as error:checks['syntax']=False;checks['error']=str(error)
    return dict(checks=checks,tasks=tasks,observation_pass=all(v is True for v in checks.values()),
        scope='Stopped public/native media and progressing empty Host work; pending/producing are not native resources; point TaskCB priorities,not retrospective scheduler cause or PCM acceptance',full_acceptance=False)


def _capture(serial,out,layout,label):
    lines=['init','poll off','set status [catch {','halt 2000','ws63_ap1_sync_dcache','targets WS63.ap1']
    lines += [f'echo SNAPSHOT_{k}=[read_memory {v["address"]} 8 {v["size"]}]' for k,v in layout.items()]
    lines += ['} result]','targets WS63.cpu','if {[WS63.cpu curstate] eq "halted"} {resume}',
        'echo SNAPSHOT_RESUMED=[WS63.cpu curstate]','if {$status != 0} {echo "SNAPSHOT_ERROR $result"}','shutdown']
    cfg=out/(label+'.tcl');cfg.write_text('\n'.join(lines)+'\n')
    cmd=[str(HS/'openocd'),'-s',str(HS),'-f','jlink.cfg','-c',f'adapter serial {serial}; adapter speed 4000; gdb_port disabled; tcl_port disabled; telnet_port disabled; set WS63_FLASH 0','-f','ws63.cfg','-f',str(cfg)]
    with (out/(label+'.log')).open('xb') as log:code=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT).returncode
    raw=(out/(label+'.log')).read_text(errors='replace');values,arrays=observations(raw,layout)
    report=dict(command=cmd,exit=code,layout=layout,values=values,arrays=arrays,
        resumed='SNAPSHOT_RESUMED=running' in raw,resources_quiet=quiet(values),full_acceptance=False)
    (out/(label+'.json')).write_text(json.dumps(report,indent=2)+'\n')
    if code or not report['resumed'] or not report['resources_quiet'] or 'SNAPSHOT_ERROR' in raw:
        raise ValueError('capture incomplete/unquiet; retain log,no retry/reset/free')
    return values


def capture_round(receipt,plan_file,output,retired_idle=False):
    if type(retired_idle) is not bool:raise ValueError('typed retired-idle selection required')
    s=json.loads(Path(receipt).read_text());p=json.loads(Path(plan_file).read_text());out=Path(output).resolve()
    if not out.is_relative_to(ROOT/'artifacts') or {s['plan']['T'],s['plan']['G']}!={'23121301','23121305'}:
        raise ValueError('authorized pair and fresh artifact output required')
    if not all(v is True for v in (s['resources']['resources_quiet'],s['resources']['CPU_resumed'],s['runtime_code']['pass_'])):
        raise ValueError('existing retired resource/full-image receipts required before target access')
    prepared=[]
    for serial,node in round_nodes(p,s['plan']):
        image=p['images'][s['plan']['arm']][node-1]
        b=ROOT/image['build'];manifest_bytes=(b/'manifest.json').read_bytes();m=json.loads(manifest_bytes)
        if ('manifest_sha256' in image and hashlib.sha256(manifest_bytes).hexdigest()!=image['manifest_sha256'] or
            any(hashlib.sha256((b/k).read_bytes()).hexdigest()!=v for k,v in image['files'].items())):
            raise ValueError('frozen build identity changed')
        if 'client_radio_role' in p and role_policy(m)!=(1,p['client_radio_role']):
            raise ValueError('frozen client role disagrees with the build')
        if type(m.get('pcm_relay_source_version')) is not int or m['pcm_relay_source_version']!=1 or type(m.get('pcm_idle_timeout_version',0)) is not int or m.get('pcm_idle_timeout_version',0)!=int(retired_idle):raise ValueError('explicit retained relay/retired-idle scope required')
        ready=m.get('pcm_relay_ready_priority_version',0)
        prepare=m.get('pcm_source_prepare_version',0)
        if any(type(v) is not int or v not in (0,1) for v in (ready,prepare)):
            raise ValueError('typed build priority and preparation versions required')
        if any(key in p and (type(p[key]) is not int or p[key]!=v)
               for key,v in (('pcm_relay_ready_priority_version',ready),('pcm_source_prepare_version',prepare))):
            raise ValueError('frozen relay scheduling policy disagrees with the build')
        if retired_idle:
            from pcm_profile import idle_cancel_observation_policy
            if idle_cancel_observation_policy(m)!=1:raise ValueError('declared idle/CANCEL composition required')
        flash=json.loads((ROOT/s['flashes'][serial]/'metadata.json').read_text())
        if flash.get('serial')!=serial or flash.get('flash_exit')!=0 or flash.get('reset_exit')!=0 or flash.get('image_sha256')!=m['files']['ws63-audio-sign.bin']['sha256']:raise ValueError('matching flash receipt required')
        prepared.append((serial,b,m,bool(ready),bool(prepare)))
    out.mkdir(exist_ok=False);report=dict(boards={},complete=False,full_acceptance=False)
    if retired_idle:report['retired_idle_version']=1
    (out/'driver.py').write_bytes(Path(__file__).read_bytes())
    def save():(out/'readback.json').write_text(json.dumps(report,indent=2)+'\n')
    save()
    for serial,b,m,ready,prepare in prepared:
        abi=json.loads((b/'tx-irq-cost-link-audit.json').read_text())
        if not all(abi['checks'].get(k) is True for k in ('actual_task_stride108','actual_task_entry_offset','actual_task_id_offset','actual_task_state_priority')):raise ValueError('paired TaskCB ABI audit required')
        entries={};syms=(b/'symbols.txt').read_text()
        for name,symbol in (('Host','schedule_loop'),('producer','audio_task'),('observed_BT','bt_thread_handle')):
            found=re.findall(r'^([0-9a-f]+)(?: [0-9a-f]+)? [A-Za-z] '+symbol+r'$',syms,re.M)
            if len(found)!=1:raise ValueError('one actual task entry required')
            entries[name]=int(found[0],16)
        d=out/serial;d.mkdir();names=owner_fields(retired_idle,source_prepare=prepare);args=[str(GDB),'-batch','-ex','file '+str(b/'ws63-audio.elf')]
        for e in names.values():args+=['-ex','p/x &'+e,'-ex','p sizeof('+e+')']
        raw=subprocess.check_output(args,text=True);(d/'gdb-layout.txt').write_text(raw);layout=locations(raw,names)
        before=_capture(serial,d,layout,'before');after=_capture(serial,d,dict(layout,**task_fields(before)),'after')
        observed=observation(before,after,entries,retired_idle,relay_ready=ready,source_prepare=prepare)
        report['boards'][serial]=dict(build=str(b),ELF_sha256=m['files']['ws63-audio.elf']['sha256'],
            abi_audit_sha256=hashlib.sha256((b/'tx-irq-cost-link-audit.json').read_bytes()).hexdigest(),
            before=before,after=after,observation=observed)
        save()
        if not observed['observation_pass']:raise ValueError('owner observation incomplete; no retry or resource override')
    report['complete']=True;save();return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('round',type=Path);p.add_argument('plan',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--retired-idle',action='store_true',help='explicit declared idle/CANCEL build;requires revoked idle token and quiescent healthy timer in both observations')
    a=p.parse_args();r=capture_round(a.round,a.plan,a.output,retired_idle=a.retired_idle);print(json.dumps(dict(complete=r['complete'],full_acceptance=False)));return 0


if __name__=='__main__':raise SystemExit(main())
