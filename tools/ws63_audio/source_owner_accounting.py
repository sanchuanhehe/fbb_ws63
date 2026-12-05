#!/usr/bin/env python3
"""Read-only finite source-owner batch accounting, not media qualification.

Usage: source_owner_accounting.py ROUND_DIRECTORY NEW_REPORT.json [--round N]
Requires complete controlled-boot evidence and SOURCE_OWNERv1 for each selected round. Rebuilds
saved declared-pattern PCM CRCs in Python. Does not claim RF/MIC, unique packet
association, calibrated E2E, complete zero attribution, or throughput/WCET bounds.
"""
from pathlib import Path
import argparse,json,zlib
R=Path(__file__).resolve().parents[2]
from wake_budget_evidence import rows
from secure_pcm_evidence import _row
from pcm_session_evidence import rx_ownership_checks


def post_delivery_retirement(data, end, source_generations):
    """Reconcile formal callbacks with consumption, cancellation and expiry."""
    report=rx_ownership_checks(data,streams=2)
    if not all(report['checks'][k] for k in ('rx_public','consume_retirement')):
        raise ValueError('public receive retirement ledger is incomplete')
    public=report['rows']['RX_PUBLIC']
    fields=('delivered','consumed','cancel_after','expire_after')
    cycles=rows(data,'CYCLE_RX','index generation irq '+' '.join(fields))
    if (public['used'] or (end['received'],end['consumed'])!=(public['delivered'],public['consumed']) or
        [(r['index'],r['generation'],r['irq']) for r in cycles]!=
            [(i,generation,0) for i,generation in enumerate(source_generations)] or
        any(type(r[k]) is not int or r[k]<0 for r in cycles for k in fields)):
        raise ValueError('receive retirement identity or counter mismatch')
    if (any(r['delivered']!=r['consumed']+r['cancel_after']+r['expire_after'] for r in cycles) or
        any(sum(r[k] for r in cycles)!=public[k] for k in fields)):
        raise ValueError('receive retirement does not reconcile per generation')
    return {k:public[k] for k in fields}


def frozen_rounds(plan, selected_round):
    rows = plan.get('rounds')
    version = plan.get('source_owner_version')
    if type(version) is not int or version != 1 or not isinstance(rows, list) or not rows:
        raise ValueError('nonempty frozen SOURCE_OWNERv1 round plan required')
    by_index = {}
    for row in rows:
        index = row.get('index') if isinstance(row, dict) else None
        if type(index) is not int or index < 1 or index in by_index:
            raise ValueError('unique positive frozen round indices required')
        by_index[index] = row
    if selected_round is None:
        return by_index, []
    if type(selected_round) is not int or selected_round not in by_index:
        raise ValueError('one explicit frozen round index required')
    return {selected_round: by_index[selected_round]}, [i for i in by_index if i != selected_round]


def summarize(round_directory, selected_round=None):
    O=Path(round_directory).resolve()
    if not O.is_relative_to(R/'artifacts/ws63-audio'):raise ValueError('existing frozen audio round directory required')
    plan=json.loads((O/'matrix-plan.json').read_text())
    planned, outside_scope = frozen_rounds(plan, selected_round)
    summary={'version':2,'scope':'frozen finite controlled-boot PCM rounds;not A/B performance,RF,calibrated E2E or full goal acceptance','rounds':[],'hardware_retries':0,'RF_CRC_packets':0,'unique_RF_associations':0,'full_acceptance':False}
    if selected_round is not None:
        summary.update(scope='one selected frozen PCM round only',
                       analyzed_round_indices=list(planned), outside_scope_round_indices=outside_scope)
    totals={k:0 for k in ('generated','public_accepted','public_rejected','skipped_source_indices','formal','consumed','zero','bad','duplicate','IRQ_app','tx_completed','tx_unconfirmed','tx_expired','tx_cancelled','tx_failed','tail_eligible','tail_consumed','tail_cancelled','tail_expired','public_HOST_LATE_rejections','public_UNKNOWN_rejections','service_TX_accepted','service_TX_expired','service_CLOCK_SAMPLE','service_BUSY','service_STALE','native_queued_expired')};spans=[];crc_count=0
    totals.update(public_RX_cancel_after=0,public_RX_expire_after=0)
    for index, planned_round in planned.items():
     state=json.loads((O/f'round-{index:02}.json').read_text())
     if state['plan'] != planned_round:
        raise ValueError(f'round {index} receipt does not match the frozen plan')
     control=json.loads((R/'artifacts/ws63-audio'/state['name']/'control-result.json').read_text());review=json.loads((O/f'review-{index:02}.json').read_text());rd={'index':index,'G':state['plan']['G'],'T':state['plan']['T'],'original_quality_pass':control['pass'],'diagnostic_gate_pass':review['continue_diagnostic_only'],'failed_diagnostic_gates':[k for k,v in review['checks'].items() if not v],'live_maps':control['live_maps']['observation_pass'],'boards':{}}
     for sn,b in control['boards'].items():
      data=(O/f'{index:02}-{sn}.selected.uart.bin').read_bytes();end=_row(data,'END','node fault submitted skipped rejected received bad duplicate consumed zero irq','PCM');outcome=_row(data,'TX_OUTCOME','completed unconfirmed expired cancelled failed irq','PCM');identity=_row(data,'SESSION','id parent pattern_base','PCM')
      sources=rows(data,'CYCLE_SOURCE','index generation generated first_index last_index first_us last_us stop_observed_us stop_kind clock_errors irq');owners=rows(data,'SOURCE_OWNER_CYCLE','version index parent generation result lease active busy next attempts generated accepted rejected skipped irq');tails=rows(data,'CYCLE_STOP_TAIL','version generation eligible consumed cancel_before cancel_after expired result native_quiet associated irq');rejects=rows(data,'CYCLE_TX_REJECT','index generation attempts accepted rejected clock select publish expired clock_sample busy stale irq');rx=rows(data,'CYCLE_REJECT','index generation unknown valid content_invalid incomplete host_late irq')
      assert b['formal']['source_owner']['observation_pass'] and len(sources)==len(owners)==len(tails)==2
      assert sum(o['accepted'] for o in owners)==end['submitted'] and sum(o['rejected'] for o in owners)==end['rejected']
      assert end['submitted']==sum(outcome[k] for k in ('completed','unconfirmed','expired','cancelled','failed'))
      assert sum(o['generated'] for o in owners)==sum(s['generated'] for s in sources)
      assert not end['bad'] and not end['duplicate'] and not end['irq']
      retirement=post_delivery_retirement(data,end,[s['generation'] for s in sources])
      ledger=_row(data,'TX_LEDGER','submitted programmed returned expired collected free queued inflight done irq','PCM')
      assert ledger['submitted']==ledger['collected']==sum(r['accepted'] for r in rejects) and ledger['returned']==outcome['unconfirmed']
      assert outcome['expired']==sum(r['expired'] for r in rejects)+ledger['expired']
      all_times=[]
      for s in sources:
       span=s['last_us']-s['first_us'];spans.append(span);all_times.append(dict(generation=s['generation'],generated=s['generated'],first_completion_us=s['first_us'],last_completion_us=s['last_us'],first_to_last_completion_us=span,first_completion_to_close_us=s['stop_observed_us']-s['first_us'],scope='same board TCXO;40s is observation only'))
      samples=rows(data,'CYCLE_SAMPLE','cycle generation seq frame capture_us irq')
      import re
      sample_crc=[]
      for line in data.splitlines():
       if not line.startswith(b'[AUDIOPCM] CYCLE_SAMPLE '):continue
       fields=dict(t.split(b'=',1) for t in line.split()[2:] if b'=' in t);gen=int(fields[b'generation']);frame=int(fields[b'frame']);peer=3-b['node'];base=(0x1001 if peer==1 else 0x8002)+(gen-identity['pattern_base'])*4
       payload=b''.join(((base+frame*160+j)&0xffff).to_bytes(2,'little') for j in range(160));expected=zlib.crc32(payload)&0xffffffff;observed=int(fields[b'crc'],16);assert observed==expected
       sample_crc.append(dict(cycle=int(fields[b'cycle']),local_generation=gen,frame=frame,crc=f'{observed:08x}',match=True))
      assert len(sample_crc)==8;crc_count+=len(sample_crc)
      values={'generated':sum(o['generated'] for o in owners),'public_accepted':sum(o['accepted'] for o in owners),'public_rejected':sum(o['rejected'] for o in owners),'skipped_source_indices':sum(o['skipped'] for o in owners),'formal':end['received'],'consumed':end['consumed'],'zero':end['zero'],'bad':end['bad'],'duplicate':end['duplicate'],'IRQ_app':end['irq'],'tx_completed':outcome['completed'],'tx_unconfirmed':outcome['unconfirmed'],'tx_expired':outcome['expired'],'tx_cancelled':outcome['cancelled'],'tx_failed':outcome['failed'],'tail_eligible':sum(t['eligible'] for t in tails),'tail_consumed':sum(t['consumed'] for t in tails),'tail_cancelled':sum(t['cancel_before']+t['cancel_after'] for t in tails),'tail_expired':sum(t['expired'] for t in tails),'public_HOST_LATE_rejections':sum(t['host_late'] for t in rx),'public_UNKNOWN_rejections':sum(t['unknown'] for t in rx),'service_TX_accepted':sum(t['accepted'] for t in rejects),'service_TX_expired':sum(t['expired'] for t in rejects),'service_CLOCK_SAMPLE':sum(t['clock_sample'] for t in rejects),'service_BUSY':sum(t['busy'] for t in rejects),'service_STALE':sum(t['stale'] for t in rejects),'native_queued_expired':ledger['expired']}
      values.update(public_RX_cancel_after=retirement['cancel_after'],public_RX_expire_after=retirement['expire_after'])
      for k,v in values.items():totals[k]+=v
      fence=b['timing']['native_event_anomaly'];cancel=review['details'][sn]['diagnostics']['cancel_source']
      rd['boards'][sn]=dict(node=b['node'],end=end,counts=values,source_windows=all_times,owners=owners,TX_outcome=outcome,native_TX_ledger=ledger,TX_rejections=rejects,clock_sample_declared=sum(t['clock_sample'] for t in rejects),tail=tails,RX_rejections=rx,saved_PCM_CRC=sample_crc,CRC_scope='independent Python ramp reconstruction for declared receiver pattern/generation;not RF CRC/MIC or unique TX-RF-RX identity',native_fence=fence['fence'],cancel_source=cancel,tracked_resources_quiet=state['resources']['boards'][sn]['quiet'],CPU_resumed=state['resources']['boards'][sn]['resumed'],runtime_image_pass=state['runtime_code']['pass_'])
     summary['rounds'].append(rd)
    summary.update(totals=totals,source_first_to_last_us_range=[min(spans),max(spans)],saved_PCM_CRC_matches=crc_count,valid_PCM_bytes=totals['formal']*320,consumed_valid_PCM_bytes=totals['consumed']*320,zero_not_valid_bytes=totals['zero']*320,notes=['source-owned quiescence/native safe retirement/air result/formal delivery remain separate','TX UNCONFIRMED is safe retirement only;clock failures distinguished from expiry','public_UNKNOWN_rejections is the public validity-gate counter,not native-retired-to-RX UNKNOWN gaps;native gaps not fully computed here;zero counts are not per-frame closure','public_HOST_LATE_rejections does not distinguish periodic admission versus dispatch lateness without separate evidence','STOP tails use local bounded DRAIN;no exact common last-SDU negotiation','no calibrated cross-board/E2E or RF measurement;no throughput/WCET guarantee','controlled campaign boots only;autonomous execution between flash/reset is not assigned a measured source duration'])
    summary['accounting_consistent']=True
    summary['native_TX_to_RX_UNKNOWN_gaps']=None
    summary['zero_causes_closed_per_frame']=False
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('round_directory',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--round',type=int,help='analyze this declared round with complete UART and review')
    args=p.parse_args()
    if args.output.exists():p.error('new output path required')
    try:
        summary=summarize(args.round_directory,args.round)
    except FileNotFoundError as error:
        p.error(f'incomplete round evidence: {error.filename}')
    except ValueError as error:
        p.error(str(error))
    args.output.write_text(json.dumps(summary,indent=2)+'\n')
    print(json.dumps(dict(accounting_consistent=True,totals=summary['totals'],source_span_us=summary['source_first_to_last_us_range'],full_acceptance=False),indent=2))
    return 0


if __name__=='__main__':raise SystemExit(main())
