"""Offline addendum to the original RQ01 failure. No media or hardware acceptance."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import rq01_fault as trial
from retained_schedule import projection
from rq01_g_terminal import review_g
from rq01_retirement import reverse_ledger
from media_observe import fields, need, sha

SNAPSHOT='7a41b78020ad5dc947a24603615c54e2086b19856ed186b804744c6fdb6e6518'


def summarize(joint, raw, fetch):
    schedule=projection(joint)
    g=review_g(joint,raw,fetch)
    reverse=reverse_ledger(joint,raw)
    silence=joint['rq01_supplement']['t_silence']
    a=joint['association']
    fields(joint['binding'],g_control_last=True,g_member_linked=True,g_paths_installed=True)
    fields(joint['g']['reverse'],actions=2,offered=2,posted_ok=2,taken=2,action_ok=2,occupied=0,
           failed=0,duplicate=0,expired=0,cancelled=0,stale=0,ambiguous=0,request='030102')
    need(all(a['first_map_checks'].values()) and not joint['review_errors'],'incomplete G/T installation')
    t=trial.w.result.v.t_windows(raw,a['binding'])
    axis=trial.w.result.v.first_axis(t['windows'][0],joint['native_rx'],
                                     joint['g']['windows'][0]['fangge']['rx_dli_by_ramp'])
    windows=[]
    for i, w in enumerate(joint['windows']):
        src=w['g_to_t']['source']
        tx,rx=silence['t_sources'][i],silence['t_receivers'][i]
        fg=w['t_to_g']['receiver']
        rev=reverse['windows'][i]
        need(src['sdk_indices']==list(range(src['accepted']))==src['returned_a4_indices'] and
             src['generated']==src['accepted'] and not src['rejected'] and
             src['host_hci_a4_match'] and set(rx['unique_indices'])<=set(src['sdk_indices']),
             'missing G source or A4 disagreement')
        if not i:
            need(rx['valid']==rx['callbacks']==rx['consumed']==len(rx['unique_indices']) and
                 rx['seq_base']==axis['first'] and not rx['seq_changes'],'G ramp to T sequence')
            count=rx['valid']
        else:
            # QUERY_WINDOW_RX.valid is the validity flag, never a delivery count.
            fields(rx,valid=1,received=0,delivered=0,consumed=0,stop_recorded=False)
            count=rx['delivered']
        need(fg['valid']==rev['g_callbacks'] and fg['valid_consumed']==rev['g_consumed'] and
             tx['submitted']==rev['submitted'],'T/G count mismatch')
        windows.append(dict(
            number=i+1,
            g_to_t=dict(generated=src['generated'],host_a4=src['accepted'],
                        source_us=src['end_us']-src['origin_us'],first_to_last_us=src['actual_source_span_us'],
                        valid=count,missing_from_generated=src['generated']-count,consumed=rx['consumed'],
                        zero=rx['zero'],invalid=rx['bad_rx'] if i else rx['invalid'],
                        duplicates=None if i else rx['duplicates'],cancel_after=rx['cancel_after']),
            t_to_g=dict(generated=tx['generated'],submitted=tx['submitted'],
                        source_us=tx['source_elapsed_us'],first_to_last_us=tx['actual_source_span_us'],
                        valid=fg['valid'],missing_from_generated=tx['generated']-fg['valid'],
                        consumed=fg['valid_consumed'],zero=fg['zero'],invalid=fg['combined_invalid'],
                        duplicates=fg['duplicates'],late=fg['late'],cancelled=fg['cancelled'],
                        unconfirmed=tx['tx_outcomes']['unconfirmed'])))
    need(sum(x['g_to_t']['host_a4'] for x in windows)==g['credit']['accepted'],'G credit scope')
    return dict(failed_window=True,reusable=False,media_pass=False,normal_release=False,
                original_errors=joint['rq01_supplement']['errors'],binding=a['binding'],
                silence_us=silence['no_rx_us'],windows=windows,first_axis=axis,projection=schedule,
                g_fault_exit=g,t_retirement=reverse,
                scope='Missing uses actually generated frames. Not an RF-loss or clock-calibration estimate.')


def review():
    info,raw=trial.check()
    row,data=trial.w.r.extract(trial.W,'retired',info)
    fields(row,confirmed=False,failed_window=True,snapshot_verified=True,snapshot_exit=0,g_parent_down=True)
    need(sha(trial.BASE/'result.json')==SNAPSHOT,'changed snapshot')
    joint=trial.w.result.compare(data.__getitem__,raw)
    return dict(plan_sha256=info['plan_sha256'],g_snapshot=SNAPSHOT,parked=info['t_parked'],
                **summarize(joint,raw,data.__getitem__))


if __name__=='__main__':
    need(len(sys.argv)==1,'offline report takes no arguments')
    print(json.dumps(review(),indent=2,sort_keys=True,allow_nan=False))
