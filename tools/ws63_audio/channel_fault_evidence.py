"""First channel/backend source sites and original Controller predicate; offline only."""
import hashlib,json,re
from pathlib import Path
from secure_pcm_evidence import _row
F='version parent stream child seen site result backend_at_first backend_abort ready closing working receiving transmitting owner_active parent_read irq'
P='version parent seen reason binding_fault acb dead closing role observed trigger_irq irq'

def observation(data,parent,version=0):
    if type(version) is not int or version not in (0,1):raise ValueError('typed channel-fault diagnostic0/1 required')
    present=b'] CHANNEL_FIRST_FAILURE ' in data or b'] CHANNEL_FIRST_PARENT ' in data
    if not version:return dict(selected=False,observation_pass=not present,full_acceptance=False)
    checks={};f=p=None;available=False;errors=[]
    try:
        end=_row(data,'END','fault','PCM')
        if not end:raise ValueError('missing original END')
        if not end['fault']:
            return dict(selected=True,exercised=False,checks={'no_fault_records_without_failure':not present},channel_site_available=False,observation_pass=not present,full_acceptance=False)
        f=_row(data,'CHANNEL_FIRST_FAILURE',F,'CTRL');p=_row(data,'CHANNEL_FIRST_PARENT',P,'CTRL')
        if not f or not p:raise ValueError('missing retired first-channel evidence')
        checks['unique_cold_rows']=data.count(b'] CHANNEL_FIRST_FAILURE ')==data.count(b'] CHANNEL_FIRST_PARENT ')==1 and f['version']==p['version']==1 and f['irq']==p['irq']==0 and f['scope']=='first-channel-fail-before-mutation-no-clock' and p['scope']=='first-controller-false-not-resampled-not-air'
        if not f['seen']:
            checks['explicit_channel_unavailable']=all(v==0 for k,v in f.items() if k not in ('version','scope')) and all(v==0 for k,v in p.items() if k not in ('version','scope'))
        else:
            available=True
            checks['bounded_identity']=all(0<=f[k]<2**32 for k in ('parent','stream','child')) and 0<=p['acb']<65536 and 0<=p['observed']<256
            checks['channel_owner_and_site']=f['seen']==1 and f['parent']==parent and 0<f['site']<1000000 and f['result']<0 and 0<=f['backend_at_first']<1000000 and 0<=f['backend_abort']<1000000 and (not f['backend_at_first'] or f['backend_at_first']==f['backend_abort'])
            checks['channel_state']=all(f[k] in (0,1) for k in ('ready','closing','working','receiving','transmitting','owner_active'))
            if f['parent_read']:
                checks['explicit_parent_unavailable']=f['parent_read'] in (-1,-3,-4,-7,-12) and all(v==0 for k,v in p.items() if k not in ('version','scope'))
            else:
                reason=p['reason'];checks['original_false_owner']=p['seen']==1 and p['parent']==parent and reason in range(1,8) and p['role'] in (0,1) and all(p[k] in (0,1) for k in ('dead','closing','trigger_irq'))
                checks['original_short_circuit']=(reason==1 and p['dead']==1 or reason==2 and not p['dead'] and p['closing']==1 or reason==3 and not(p['dead'] or p['closing']) and p['binding_fault']<0 or reason>=4 and not(p['dead'] or p['closing'] or p['binding_fault'])) and (p['observed']==255 if reason<6 else p['observed']!=7 if reason==6 else p['observed']!=p['role'])
    except (ValueError,KeyError,TypeError) as e:errors.append(str(e));checks['syntax']=False
    return dict(selected=True,exercised=present,record=f,parent_predicate=p,channel_site_available=available,checks=checks,errors=errors,observation_pass=all(checks.values()),scope='First actual channel fail site and retained first Controller FALSE. No trigger time, physical parent death, MIC, air result or recovery proof. Backend site names audio_session_backend.c; channel site names ws63_service_channel.c in the pinned build.',full_acceptance=False)

def resolve_sites(record,build):
    """Resolve only against hashed saved source, never a newer working tree."""
    build=Path(build);m=json.loads((build/'manifest.json').read_text());f=record['record'];out={}
    for key,file,call in (('site','platform/ws63_service_channel.c','fail'),('backend_at_first','app/audio_session_backend.c','fault'),('backend_abort','app/audio_session_backend.c','fault')):
        line=f[key]
        if not line:continue
        name='source/'+file;p=build/name
        if hashlib.sha256(p.read_bytes()).hexdigest()!=m['files'][name]['sha256']:raise ValueError('saved source hash mismatch: '+file)
        lines=p.read_text().splitlines()
        if not 0<line<=len(lines) or not re.search(r'\b'+call+r'\s*\(',lines[line-1]):raise ValueError('source site does not name original call: '+key)
        out[key]=dict(file=name,line=line,text=lines[line-1].strip(),sha256=m['files'][name]['sha256'])
    return out

def linked(assembly,build):
    from kernel_context_evidence import image_layout,selected_functions
    from relay_budget_evidence import _sites
    layout=image_layout(build);names=('fail_at','fault_at','ws63_native_llcp_parent_failure','audio_service_session_abort_at');chosen={}
    for n in names:
        exact=[f['name'] for f in layout['functions'] if f['name']==n];matches=exact or [f['name'] for f in layout['functions'] if f['name'].startswith(n+'.constprop.')]
        if len(matches)!=1:raise ValueError('unique sized first-fault FUNC: '+n)
        chosen[n]=selected_functions(layout,assembly,matches)[matches[0]]
    body={n:f['instructions'] for n,f in chosen.items()}
    checks=dict(channel_copies_parent_before_teardown=len(_sites(body['fail_at'],'ws63_native_llcp_parent_failure'))==1,
        backend_preserves_abort_then_core_notice=len(_sites(body['fault_at'],'audio_service_session_abort_at'))==len(_sites(body['fault_at'],'audio_backend_fault'))==1,
        decorated_abort_keeps_original_abort=len(_sites(body['audio_service_session_abort_at'],'audio_service_session_abort'))==1,
        getter_no_clock_hardware_alloc_callback=not any(op=='jalr' or re.search(r'<[^>]*(?:tcxo|printk|alloc|callback|evt_task_comm|lm_comm|em_get_sed)[^>]*>',a) for _,op,a in body['ws63_native_llcp_parent_failure']))
    # Marker strings are checked in the raw image, not interpreted as instructions.
    raw=(Path(build)/'ws63-audio-sign.bin').read_bytes();checks['two_cold_markers']=all(s in raw for s in (b'CHANNEL_FIRST_FAILURE version=1 ',b'CHANNEL_FIRST_PARENT version=1 '))
    if not all(checks.values()):raise ValueError('first-channel link witnesses: '+repr(checks))
    return dict(checks=checks,selected=chosen,scope='Actual sized setter/getter/abort call witnesses. Real-C tests check all original predicate short-circuits; not full CFG, execution-time bound, RF or hardware root proof.',full_acceptance=False)
