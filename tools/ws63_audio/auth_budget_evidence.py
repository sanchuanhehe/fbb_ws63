"""Read-only AUTH call-site intervals. No CPU, WCET, RF or E2E acceptance."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from secure_pcm_evidence import _row
from wake_budget_evidence import rows, _sites, _reachable

SUMMARY='version parent attempts valid invalid reentered confirmed waiting other media_valid saturated inner_max_us outer_max_us outer_call b0 b1 b2 b3 b4 b5 b6 b7 full_call_clock_reads irq'
SAMPLE='version parent kind call phase before after result mask invalid t0 t1 t2 t3 t4 t5 t6 t7 irq'


def observation(data,parent,revision):
    if type(revision) is not int or revision not in (0,1) or type(parent) is not int or not 0<parent<2**32:
        raise ValueError('explicit typed AUTH observation revision and parent required')
    present=b'[AUDIOCTRL] AUTH_BUDGET' in data
    if not revision:return dict(version=0,observation_pass=not present,timing_complete=False,full_acceptance=False)
    errors=[];summary=_row(data,'AUTH_BUDGET',SUMMARY,'CTRL');records=[];intervals=[]
    try:
        if (not summary or set(summary)!=set((SUMMARY+' scope').split()) or summary['version']!=1 or summary['parent']!=parent or
            summary['scope']!='parent-lifetime-phase8-confirmed-observed-IRQ-intervals' or summary['irq'] or
            summary['full_call_clock_reads']!=8 or data.count(b'[AUDIOCTRL] AUTH_BUDGET ')!=1 or
            b'[AUDIOCTRL] AUTH_BUDGET_UNAVAILABLE ' in data):raise ValueError('missing/invalid summary/owner/scope')
        if any(not 0<=summary[k]<(2**64 if k.endswith('_us') else 2**32) for k in SUMMARY.split()):raise ValueError('summary range')
        if summary['saturated'] not in (0,1):raise ValueError('saturation flag')
        if not summary['saturated'] and (summary['attempts']!=summary['valid']+summary['invalid']+summary['reentered'] or
                summary['confirmed']+summary['waiting']+summary['other']!=summary['valid']+summary['invalid']):
            raise ValueError('call partition')
        if not (sum(summary['b'+str(i)] for i in range(8))==summary['media_valid']<=summary['valid'] and
                summary['media_valid']<=summary['confirmed']):raise ValueError('phase8 histogram partition')
        lines=[z+b'\n' for z in data.splitlines() if z.startswith(b'[AUDIOCTRL] AUTH_BUDGET_SAMPLE ')]
        if len(lines)!=2:raise ValueError('exactly last/maximum records required')
        for kind,line in enumerate(lines):
            s=_row(line,'AUTH_BUDGET_SAMPLE',SAMPLE,'CTRL')
            if not s or set(s)!=set((SAMPLE+' scope').split()):raise ValueError('sample format')
            records.append(s)
            if any(not 0<=s[k]<(2**64 if k.startswith('t') and k[1:].isdigit() else 2**32) for k in SAMPLE.split() if k!='result'):
                raise ValueError('sample range')
            if (s['version']!=1 or s['parent']!=parent or s['kind']!=kind or s['irq'] or s['scope']!='selected-local-call-sites-not-pure-CPU' or
                s['before']>5 or s['after']>5 or s['mask']>255 or s['invalid']>31 or s['phase']>99 or
                not -(2**31)<=s['result']<2**31 or s['call']>summary['attempts']):raise ValueError('sample identity/context')
            if not s['call']:
                if any(s[k] for k in 'phase before after result mask invalid t0 t1 t2 t3 t4 t5 t6 t7'.split()):raise ValueError('fabricated empty sample')
                continue
            mask=s['mask'];times=[s['t'+str(i)] for i in range(8)];selected=[v for i,v in enumerate(times) if mask&(1<<i)]
            if mask&0xc7!=0xc7 or any(times[i] for i in range(8) if not mask&(1<<i)) or mask&32 and not mask&16 or mask&16 and not mask&8:
                raise ValueError('stage mask/absent timestamps')
            if not s['invalid']:
                if any(not v for v in selected) or selected!=sorted(selected):raise ValueError('valid clock nonmonotonic/unavailable')
                spans=dict(inner_observed_us=times[6]-times[1],outer_wall_us=times[7]-times[0],guards_us=times[2]-times[1])
                for bit,name,previous in ((3,'queues_us',2),(4,'observe_us',3),(5,'seal_us',4)):
                    spans[name]=times[bit]-times[previous] if mask&(1<<bit) else None
                intervals.append(dict(kind=kind,call=s['call'],phase=s['phase'],before=s['before'],after=s['after'],result=s['result'],**spans,
                    pure_cpu=False,physical_bound_verified=False))
        last,maximum=records
        if not summary['saturated'] and summary['attempts'] and not last['invalid']&8 and last['call']!=summary['attempts']:
            raise ValueError('last call owner')
        if summary['media_valid']:
            if not maximum['call'] or maximum['invalid'] or maximum['phase']!=8 or maximum['before']!=3:
                raise ValueError('maximum does not belong to confirmed phase8')
            inner=maximum['t6']-maximum['t1'];outer=maximum['t7']-maximum['t0']
            def bucket(v):return 0 if v<100 else 1 if v<250 else 2 if v<500 else 3 if v<1000 else 4 if v<2000 else 5 if v<4000 else 6 if v<8000 else 7
            if (inner!=summary['inner_max_us'] or outer>summary['outer_max_us'] or not 0<summary['outer_call']<=summary['attempts'] or
                bucket(inner)!=max(i for i in range(8) if summary['b'+str(i)])):
                raise ValueError('maximum/histogram identity')
        elif maximum['call'] or summary['inner_max_us'] or summary['outer_max_us'] or summary['outer_call']:
            raise ValueError('unmeasured maximum')
    except (ValueError,TypeError,KeyError) as e:errors.append(str(e))
    return dict(version=1,summary=summary,records=records,intervals=intervals,errors=errors,observation_pass=not errors,
        timing_complete=bool(not errors and summary['media_valid'] and not any(summary[k] for k in ('invalid','reentered','saturated'))),
        scope='phase8 includes setup, streaming and cleanup; interior and outer wall observations include observer effects, not pure CPU or WCET',
        full_acceptance=False,physical_bound_verified=False)


def linked(assembly,build):
    from kernel_context_evidence import image_layout,selected_functions
    names=('ws63_parent_auth_poll','auth_budget_begin','auth_budget_stamp','auth_budget_end',
        'ws63_parent_auth_budget_phase','ws63_parent_auth_budget_read','auth_budget_report','parent_auth_retired','ws63_audio_control_poll','auth_budget_poll','osal_irq_lock','osal_irq_restore')
    layout=image_layout(build);selected=selected_functions(layout,assembly,names);code={n:v['instructions'] for n,v in selected.items()}
    def sites(a,b):return _sites(code[a],b)
    from stack_audit import READELF
    from parent_auth_evidence import rom_callback_edge
    symbols=subprocess.check_output([READELF,'-W','-s',str(Path(build)/'ws63-audio.elf')],text=True)
    map_text=(Path(build)/'ws63-audio.map').read_text();poll=code[names[0]]
    irq_edges=[rom_callback_edge(assembly,layout,symbols,map_text,poll,selected[n],n,'__wrap_'+n,address)
        for n,address in (('osal_irq_lock',0x14cea8),('osal_irq_restore',0x14ceb8))]
    begin=sites(names[0],names[1]);end=sites(names[0],names[3])
    lock=sites(names[0],'osal_irq_lock') or sites(names[0],'__wrap_osal_irq_lock')
    restore=sites(names[0],'osal_irq_restore') or sites(names[0],'__wrap_osal_irq_restore')
    checks=dict(actual_begin=bool(begin),original_lock=bool(lock and irq_edges[0]['pass_']),original_restore=bool(restore and irq_edges[1]['pass_']),actual_end=bool(end),
        begin_before_lock=bool(begin and lock and _reachable(poll,begin[0],lock[0],set(end))),
        end_after_restore=bool(restore and end and _reachable(poll,restore[0],end[0],set(begin))),
        original_queues=bool(sites(names[0],'parent_auth_queues')),original_observe=bool(sites(names[0],'parent_auth_observe')),
        original_seal=bool(sites(names[0],'ws63_parent_crypto_seal')),stamp_clock=bool(sites(names[2],'uapi_tcxo_get_us')),
        caller_enters_observed_auth=bool(sites(names[8],names[9])),caller_labels_phase=bool(sites(names[9],names[4])),wrapper_calls_original=bool(sites(names[9],names[0])),wrapper_keeps_clock=bool(sites(names[9],'uapi_tcxo_get_us')),cold_owner_read=bool(sites(names[6],names[5])),
        report_after_retire=bool(sites(names[7],names[6]) and sites(names[7],'ws63_parent_auth_retire')),
        no_active_alloc_print_notify=all(not any(op=='jalr' or re.search(r'<[^>]*(?:alloc|printk|notify|fsm_event)[^>]*>',arg)
            for _,op,arg in code[n]) for n in names[1:6]+(names[9],)))
    if not all(checks.values()):raise ValueError('AUTH execution observer link audit failed: '+repr(checks))
    return dict(scope='actual selected clock/lock/original security/report call edges; not runtime overhead/IRQ latency bounds',checks=checks,irq_edges=irq_edges,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('uart',type=Path);p.add_argument('--build',type=Path,required=True);p.add_argument('--parent',type=int,required=True);a=p.parse_args()
    m=json.loads((a.build/'manifest.json').read_text());r=observation(a.uart.read_bytes(),a.parent,m.get('pcm_auth_budget_version',0));print(json.dumps(r,indent=2));return 0 if r['observation_pass'] else 1
if __name__=='__main__':raise SystemExit(main())
