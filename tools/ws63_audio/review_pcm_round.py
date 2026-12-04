#!/usr/bin/env python3
"""Read-only finite PCM diagnostic safety review; never media qualification.

Consolidates the existing ssap-handoff review composition. Known media quality
FAIL stays FAIL. No raw round/campaign mutation or device access; one new report.
"""
from pathlib import Path
import argparse
import json,sys,shutil
from secure_pcm_evidence import _row
from tx_mcs_evidence import observation as mcs_observation
from fault_origin_evidence import observation as core
from rx_clock_evidence import observation as clock
from source_clock_evidence import observation as source_clock,arm_observation
from relay_source_evidence import due_observation,ready_priority_observation,release_observation
from source_handoff_evidence import internal_observation
from tx_clock_evidence import observation as tx_clock
from publish_atomic_evidence import observation as publication
from prepared_tx_evidence import observation as prepared
from event_fence_evidence import cancel_trace,cancel_source_trace
from tx_acceptance_evidence import window_rejections
from discovery_evidence import handoff_retirement
ROOT=Path(__file__).resolve().parents[2]

def review(out,index):
    r=ROOT;a=r/'artifacts/ws63-audio';out=Path(out).resolve()
    if not out.is_relative_to(a) or type(index) is not int or index<1:
        raise ValueError('existing audio artifact round required')
    plan=json.loads((out/'matrix-plan.json').read_text());p=out/f'round-{index:02d}.json';state=json.loads(p.read_text());x=json.loads((a/state['name']/'control-result.json').read_text());checks={'resources':state['resources']['completed'] and state['resources']['resources_quiet'] and state['resources']['CPU_resumed'],'live_maps':x['live_maps']['observation_pass'],'actual_SRAM_code':state.get('runtime_code',{}).get('pass_',False)};details={}
    for sn,b in x['boards'].items():
     checks[sn+'_passive_timeout_complete']=state['passive_timeout'][sn].get('complete') is True
     from irq_queue_evidence import linked as queue_linked,observation as queue_observation,runtime_dispatch
     B=r/plan['images'][state['plan']['arm']][b['node']-1]['build'];m=json.loads((B/'manifest.json').read_text());audit=queue_linked(B)
     runtime_path=state.get('runtime_paths',{}).get(sn)
     dispatch_path=r/runtime_path/'dispatch.bin' if runtime_path else out/f'runtime-code-{index:02d}'/(sn+'.dispatch.bin')
     try:
      table=runtime_dispatch(B,dispatch_path.read_bytes())
     except (FileNotFoundError,ValueError) as error:
      table=None
      queue_result={'observation_pass':False,'error':str(error),'dispatch_path':str(dispatch_path)}
     else:
      queue_result=queue_observation((out/f'{index:02d}-{sn}.selected.uart.bin').read_bytes(),m,dict(audit,dispatch=table['dispatch']))
     checks[sn+'_IRQ_queue_complete']=queue_result['observation_pass']
     ready=ready_priority_observation((out/f'{index:02d}-{sn}.selected.uart.bin').read_bytes(),m.get('pcm_relay_ready_priority_version',0));checks[sn+'_ready_priority_complete']=ready['observation_pass']
     checks[sn+'_native_event_source']=b.get('timing',{}).get('native_event_source',{}).get('observation_pass',False)
     data=(out/f'{index:02d}-{sn}.selected.uart.bin').read_bytes();sc=_row(data,'SERVICE_TIMING_SCOPE','generation source_generation rx_mapped clock_errors','PCM');d={'owner':sc,'diagnostics':{},'IRQ_queue':queue_result,'runtime_table':table,'ready_priority':ready}
     if sc:
      g,s=sc['generation'],sc['source_generation']
      d['diagnostics']={'core':core(data,g,1),'clock':clock(data,g,version=3,pair_version=1,last_good_version=0),'source_clock':source_clock(data,g,s,1),'cancel':cancel_trace(data,g,b['timing']['native_event_anomaly']['fence']['child'],b['timing']['native_event_anomaly']['fence']['role'],1),'arm':arm_observation(data,g,s,0),'source_due':due_observation(data,g,1),'internal':internal_observation(data,g,0),'TX_clock':tx_clock(data,g,0),'publication':publication(data,g,0),'prepared':prepared(data,g,1)}
      from relay_source_evidence import idle_observation
      d['diagnostics']['idle_guard']=idle_observation(data,g,m.get('pcm_idle_timeout_version',0))
      checks[sn+'_idle_ledger']=d['diagnostics']['idle_guard']['observation_pass']
      from rx_wake_drain_evidence import observation as rx_wake_observation
      d['diagnostics']['rx_wake']=rx_wake_observation(data,g,m.get('pcm_rx_wake_drain_version',0))
      checks[sn+'_RX_wake_ledger']=d['diagnostics']['rx_wake']['observation_pass']
      d['diagnostics']['source_release']=release_observation(data,g,s,m.get('pcm_source_release_version',0))
      from relay_source_evidence import arm_observation as timer_arm_observation
      d['diagnostics']['source_arm']=timer_arm_observation(data,g,s,m.get('pcm_source_arm_version',0))
      checks[sn+'_source_arm_complete']=d['diagnostics']['source_arm']['observation_pass'] and d['diagnostics']['source_arm']['arm_evidence_complete']
      checks[sn+'_source_dispatch_complete']=d['diagnostics']['source_release']['dispatch_evidence_complete']
      from service_timing_evidence import selection_freshness_observation
      d['diagnostics']['selection_freshness']=selection_freshness_observation(data,g,s,m.get('pcm_selection_freshness_version',0))
      f=d['diagnostics']['selection_freshness'];checks[sn+'_final_selection_clock']=f['observation_pass'] and f['record']['invalid']==f['record']['saturated']==0
      fence=b['timing']['native_event_anomaly']['fence']
      d['diagnostics']['cancel_source']=cancel_source_trace(data,g,fence['child'],fence['role'],1,d['diagnostics']['cancel'])
      checks[sn+'_diagnostics']=all(v['observation_pass'] for v in d['diagnostics'].values()) and not d['diagnostics']['core'].get('exercised',True)
     else:checks[sn+'_diagnostics']=False
     checks[sn+'_board_safety']=not b.get('error') and all(v for k,v in b['checks'].items() if k not in ('periodic_chain','formal_delivery'))
     bad=[k for k,v in b['formal']['checks'].items() if not v];d['formal_bad']=bad
     checks[sn+'_formal_safety']=not bad
     normal=b['formal'].get('normal_STOP',{});checks[sn+'_normal_STOP']=normal.get('selected') is True and normal.get('observation_pass') is True
     d['DRAIN_records']=[x.get('record') for x in b['formal'].get('tail',{}).get('cycles',[])];d['nonempty_DRAIN_count']=sum(bool(x and x['eligible']) for x in d['DRAIN_records'])
     core_entry=b['formal'].get('source_core_entry',{});checks[sn+'_core_entry_complete']=core_entry.get('observation_pass') is True and core_entry.get('complete_population') is True
     dispatch=b['formal'].get('source_core_dispatch',{});d['core_dispatch']=dispatch;checks[sn+'_core_dispatch_complete']=dispatch.get('selected') is True and dispatch.get('observation_pass') is True and len(dispatch.get('records',[]))==8
     timing=b['timing'];checks[sn+'_source_objective']=(timing.get('source_phase_budget') or {}).get('observation_pass',False) and timing.get('checks',{}).get('source_phase_objective',False)
     checks[sn+'_native_tail']=b['formal']['native']['observation_pass'] and b['formal']['tail']['observation_pass'] and timing['body_policy']['PSK_native']['register_observation_pass']
     anomaly=timing['native_event_anomaly'];checks[sn+'_all_normal']=anomaly['observation_pass'] and anomaly['all_native_events_normal']
     h=state['parent_entry'][sn]['scope'];entries=state['parent_entry'][sn]['entries'];checks[sn+'_parent_prefix']=len(h)==1 and h[0]['version']==1 and h[0]['used']==len(entries) and h[0]['capacity']==8 and not any(h[0][k] for k in ('omitted','invalid','zero_clock','irq')) and [e['index'] for e in entries]==list(range(len(entries))) and all(e['generation']==h[0]['generation'] and e['version']==1 and 1<=e['kind']<=5 and e['capture_us']>0 and e['tid']>0 and not e['irq'] for e in entries)
     manifest=json.loads((r/plan['images'][state['plan']['arm']][b['node']-1]['build']/'manifest.json').read_text())
     d['TX_MCS']=mcs_observation(data,manifest,b['tx_envelope']);checks[sn+'_TX_MCS']=d['TX_MCS']['observation_pass']
     if m.get('native_period_irq_clock_version',0):
      checks[sn+'_period_irq_clock_metadata']=b.get('timing',{}).get('native_period_irq_clock',{}).get('observation_pass',False)
     checks[sn+'_period_cost_metadata']=b.get('timing',{}).get('native_period_cost',{}).get('observation_pass',False);d['period_cost']=b.get('timing',{}).get('native_period_cost');d['native_window_rejections']=window_rejections(data,sc['generation']);checks[sn+'_window_metadata']=d['native_window_rejections']['observation_pass'];details[sn]=d
    for sn,b in x['boards'].items():
     data=(out/f'{index:02d}-{sn}.selected.uart.bin').read_bytes();h=handoff_retirement(data,2);details[sn]['SSAP_handoff']=h;checks[sn+'_SSAP_handoff']=h['observation_pass']
    review={'checks':checks,'details':details,'continue_diagnostic_only':all(checks.values()),'original_result_pass':x['pass'],'original_result_unchanged':True,'scope':'same original finite diagnostic safety gates; quality/latency/empty-tail coverage failures retained,not waived or acceptance','full_acceptance':False}
    return review


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('round_directory',type=Path)
    p.add_argument('index',type=int);p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    if args.output.exists():p.error('new output path required')
    result=review(args.round_directory,args.index)
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(checks=result['checks'],continue_diagnostic_only=result['continue_diagnostic_only'],
        original_result_pass=result['original_result_pass'],full_acceptance=False),indent=2))
    return 0 if result['continue_diagnostic_only'] else 1


if __name__=='__main__':raise SystemExit(main())
