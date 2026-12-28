"""Replay the one PH01 comparison, including the aborted second source.

Keep the original verdict and all three clocks separate. No firmware or device I/O.
"""
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import sys

if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent))

import ft2_phase_observe as obs
import ft2_phase_origin as phase
import ft2_p0_join as p0
import ft2_sync64
from audit_controller_open import MappedImage
from ft2_p0_join import m, fields, need, pinned

TRIAL=obs.W
ROOT=TRIAL.parents[2]
RESULT=TRIAL.with_name('hi3372-ft2-phase-result-20261228')
DESIGN=TRIAL.with_name('hi3372-ft2-phase-design-20261228')
INPUTS='897b9036c9094a4621e61cfe41022fb43457158adc4fb9bd632300ab25c1b5cf'
FROZEN='5eca04e50a8a99ed42cd1313cea37265cef6a5a7839178379f7d43e890993b1b'
PLAN='70f32cea5995044f37357ce63454a52c25410c57bf0b7b2a00c1e79b88df23b2'
UART='c6e213c2b560ad92683b1dcf2baf4cd055f9ef11e1a626a7141d6ce27c2c87c6'
JOIN='9f0874d93bc4559de4408c4849d140c291268ab457e60cde837358e2b7a660ed'
SPANS='60223c0d4b9bdd0012bce5faf5483b8ceedecfae2520c71d23174ea208f782dd'


def scheduling_image():
    """Use original file offsets as a second check on signed address translation."""
    a=json.loads(pinned(RESULT/'conditions.json',SPANS))
    image=MappedImage(pinned(obs.g.BMIC_CONTROLLER,a['image']))
    total=0
    for pc,item in a['checked'].items():
        start=int(pc,16)
        n=item['bytes']
        need(start+n==int(item['end_exclusive'],16) and
             image.file_offset(start,n)==int(item['file_offset'],16) and
             sha256(image.read(start,n)).hexdigest()==item['sha256'],'unbound scheduler span')
        total+=n
    return dict(image=a['image'],spans=len(a['checked']),bytes=total)


def source():
    need(Path.cwd()==ROOT, 'run at repository root')
    rows=pinned(RESULT/'input.sha256',INPUTS).decode().splitlines()
    need(len(rows)==230,'input scope')
    for row in rows:
        digest,name=row.split('  ',1)
        pinned(ROOT/name,digest)
    original=json.loads(pinned(DESIGN/'frozen-review.json',FROZEN))
    fields(original,trial=TRIAL.name,plan_sha256=PLAN,objects=53,t_slice_sha256=UART,reusable=False,rf=None)
    fields(original['result'],normal_release=None,media_pass=None,full_acceptance=False,errors=dict(
        association='unexpected fields prior_result',
        t_details=['incomplete TX row identity, event or raw status']))
    records=TRIAL/'observed-3372'
    retained=json.loads(pinned(records/'result.json',original['g_retired']))
    @cache
    def fetch(k):
        return pinned(records/(k+'.bin'),retained[k+'_sha256'])
    return fetch,pinned(TRIAL/'observe/23121309.uart.bin',UART),original


def transitions(raw):
    """Unlike the P0 control the first publication had identical old and new bytes."""
    parents=m._rows(raw,'PARENT',2)
    clocks=m._rows(raw,'CLOCK_REFERENCE',2)
    changes=m._rows(raw,'PARENT_MAP_TRANSITION',3)
    for i,r in enumerate(changes):
        fields(r,version='1',parent='1',child='1',role='1',handle='1',installation='1',
               result='0',revision=str(i+1),late=str(i+1),failed='0',approved='1',settled='1')
        need((r['old']==r['new'])==(i==0) and 0<int(r['effective'])<1<<30 and
             (not i or (changes[i-1]['new']==r['old'] and
                        int(changes[i-1]['effective'])<int(r['effective']))),'map chronology')
    for i,(r,c) in enumerate(zip(parents,clocks,strict=True)):
        fields(r,sample=str(i+1),acb='0',generation='1',role='1',interval='80',protection='3840',
               map_pending='0',revalidated='1',prior_result=('0','-7')[i],wire_map=changes[i]['new'],
               sed_map=m.cm._event_sed(changes[i]['new'],False))
        fields(c,sample=r['sample'],generation='1',role='1',seq=r['seq'],interval='80',quality='uncalibrated')
        need(int(changes[i]['effective'])<=int(c['remote'])<int(changes[i+1]['effective']),
             'sample outside observed publication')
    delta=int(clocks[1]['event'])-int(clocks[0]['event'])
    need(all(parents[0][k]==parents[1][k] for k in
             ('addr_type','peer','duration88','duration92','timeout_native')) and
         int(parents[0]['seq'])<int(parents[1]['seq']) and delta>0 and
         int(clocks[1]['remote'])-int(clocks[0]['remote'])==80*delta,'stale identity or clock')
    return dict(samples=parents,clocks=clocks,changes=changes,prior_sample_matches=False,
                current_revalidated=True,origin_of_stale_proven=False)


def failure_point(j,s,b):
    """First side of the bracket only. Never reconstruct the second read or select a PSN."""
    fields(s,status=3,state='read',gen=b['g_generation'],member=b['g_handle'],newbase=0,end_us=0)
    g=j['g']
    w=g['windows'][1]
    f=w['fangge']
    h=g['transport']
    fields(f,generated=0,accepted=0,first_generated=0,last_generated=0)
    fields(h['tx_dispatch'],host_calls=300,hci_calls=300)
    fields(h['tx_handoff'],entered_count=300,returned_count=300)
    for layer in ('tx_dispatch','tx_handoff'):
        # The generic restart reader labels empty arrays with a default base.
        # Do not export this label or treat it as a real second transmission.
        a,z=h[layer]['windows']
        need(all(not v for k,v in z.items() if k.endswith('_indices')) and
             a['psn_base']==0,'unexpected second source')
    fields(w['rx_lead'],opened=1,complete=True,due=f['source_begin'])
    need(f['source_begin']<=w['rx_lead']['observed']<=s['begin_us']<=f['source_end'] and
         s['event']>0 and s['scheduled']==(b['instant']+80*s['event'])&phase.MASK and
         s['base']>=s['offset'] and s['target']==s['base']-s['offset']+299,
         'unbound RS01 failure')
    return dict(record=s,second_psn=None,first_read_anchor=s['base']-s['offset'],
                binding_elapsed_upper_us=f['source_end']-s['begin_us'],
                source_open_us=f['source_end']-f['source_begin'],
                possible=['final_owner','two_reads_differ','current_session'],
                selected=False,confirmed_reason=None,second_generated=0)


def first_phase(blob,j,b,anchor):
    """Require actual first source only. The two-source check is inapplicable to this failure."""
    h=obs.first_phase(blob)
    fields(h,observed=True,status=5,captured=True)
    g=j['g']
    first=g['windows'][0]
    fields(g,ordered=True,assigned=True)
    fields(g['checks'],first_tx_handoff=True,order_observed=True)
    fields(g['media_clock'],generation=1,consistent=True)
    fields(first['checks'],source=True,same_owner=True,source_order=True)
    fields(first['rx_lead'],opened=1,complete=True,due=first['rx_lead']['begin']+400000)
    src=j['windows'][0]['g_to_t']['source']
    fields(src,generated=300,accepted=300,psn_base=0,host_hci_a4_match=True,lead_gate=True,
           rx_lead_us=400000,origin_us=first['rx_lead']['due'],first_us=first['fangge']['first_generated'])
    need(first['fangge']['tx_indices']==src['sdk_indices']==src['returned_a4_indices']==list(range(300)),
         'first dispatch bitmap')
    hz=g['media_clock']['hz']
    need(33185<=hz<=34161,'G tick rate')
    out=dict(attempts=h['attempts'],skips=h['skips'],entered_us=h['entered'],
             points=[],issues=[],hz=hz,sha256=sha256(blob).hexdigest())
    out['edge']=phase._edge(blob,out,j,b['instant'],hz)
    # This is an axis check against the T bitmap and early PH01 endpoints.
    # No committed second START transport origin exists.
    out['second']=dict(anchor=anchor)
    phase._positions(blob,out,j,hz)
    del out['second']
    a,c=[p['post'] for p in out['points'][:2]]
    need(a['matches_latest'] and c['matches_latest'] and a['raw_target']==anchor and
         c['raw_target']==anchor+8,'first origin not corroborated by two G snapshots')
    out.update(first_anchor=anchor,anchor_minus_nominal=anchor-out['edge']['nominal_due_event'],
               starts_delta=c['starts']-a['starts'],heads_delta=c['heads']-a['heads'])
    return out


def visibility(install,samples,first,a4,instant):
    """Bound time to seeing the next START count. Not enqueue, ISR or RF time."""
    need(len(install)==256 and len(samples)==320,'ISC1 companion lengths')
    pos=32+56*2
    begin,end,accepted,event,tail=unpack_from('<QQIII',install,pos)
    need((accepted,event,tail)==(1,first['first_anchor'],event) and
         unpack_from('<BB',install,pos+54)==(1,0) and
         unpack_from('<I',samples,160)==(event,),'ISC1 first return')
    left=samples[176:208]
    need(left==samples[208:240],'counts changed during probe')
    c=dict(zip(p0.rq.NAMES[1:],unpack_from('<II11HBB',left),strict=True))
    fields(c,scheduled=(instant+80*event)&phase.MASK,window=first['edge']['next']['window'],
           starts=event,code9=event)
    p=first['points'][0]
    need(p['submit_us']<a4<p['returned_us']<=p['end_us']<=begin<end,'not post-accept')
    for t in (begin,end,a4):
        phase._tick(t,first['hz'])
    bounds={k:begin-v-2*first['edge']['tick_ceil_us'] for k,v in
            dict(submit=p['submit_us'],a4=a4,sdk_return=p['returned_us']).items()}
    return dict(event=event,begin_us=begin,end_us=end,local_counter_only=True,counts=c,
                lower_to_visible_start_us=bounds,controller_margin_us=None)


def review():
    fetch,raw,original=source()
    life=m.group.lifetime(fetch)
    fields(life,phase=4,local_release=True)
    fields(life['controller'],retired=True)
    assoc=m._reader(p0,JOIN,'association',prior_transition=transitions)(fetch,raw,life)
    fields(assoc,protected=True,t_install=True,b2_queue=True,g_open_and_release=True,ssap_release=True)
    b=assoc['binding']
    sed=ft2_sync64.read_sed(fetch('ft2-sed'),fetch('install-check'),fetch('member-samples'),
                            generation=b['g_generation'],pid=int(b['pid'],16))
    fields(sed,complete=True,p0_fields_at_all_points=True,sync64_matches_pid=True)
    j=m.v.pair.joint(fetch,raw)
    g,t=j['g'],j['t']
    fields(t,quiet=True,errors=[],complete=False)
    fields(t['start_scope'],instant=b['instant'])
    fields(j['binding'],control_pair=True,g_member_linked=True,g_paths_installed=True)
    fields(j['lifecycle'],t_normal_exit=True,g_member_retired=True,g_host_paths_removed=True,
           g_host_hci_a4_credit=False,t_credit_restored=True,t_tx_retire_track=False,
           t_two_drains_and_retired=True,t_release_reply_and_channel_retired=True)
    fields(g['transport']['media_completions'],balanced=True,global_credit_restored=True,
           accepted=300,applied=300)
    fields(t['ledger']['tx'],submitted=342,returned=342,collected=342,free=2,
           queued=0,inflight=0,done=0)
    need(all(g['resources'].values()),'incomplete resource snapshot')
    for i,w in enumerate(j['windows']):
        fields(w['control'],paired=True,g_start=True,g_stop=True,g_stopped_edge=True,
               t_generation=i+1,t_tail_associated=i==0)
        need(w['t_to_g']['comparison']['compatible_counts_and_range'],'callback range')
        fields(w['t_to_g']['receiver'],invalid=0,duplicates=0,bad_consume=0)
    z=failure_point(j,m.slots.decode(fetch('restart-slots')),b)
    anchor=z['first_read_anchor']
    origin=first_phase(fetch('first-phase'),j,b,anchor)
    origin['visibility']=visibility(fetch('install-check'),fetch('member-samples'),origin,
                                    g['first_tx_icb']['observed_us'],b['instant'])
    ev=m.turn.decode(raw)['events']
    need(len(ev)==assoc['maps']['events']==431,'partial event history')
    a,bw=j['windows']
    gt,tg=a['g_to_t'],a['t_to_g']
    w1=dict(g_to_t=m.turn.ledger.direction(gt['source'],t['windows'][0]['rx'],fangge_tx=True),
            t_to_g=m.turn.ledger.direction(tg['source'],tg['receiver'],fangge_tx=False))
    axis=dict(first=anchor,end_exclusive=anchor+300)
    census=p0.split_events(ev,axis,dict(t_rx=gt['receiver']))
    fields(bw['g_to_t']['receiver'],valid=0)
    src,rx=bw['t_to_g']['source'],bw['t_to_g']['receiver']
    fields(src,first_index=0,last_index=41,generated=42,submitted=42,skipped=0,rejected=0,stop_kind=2)
    need(len(set(rx['unique_indices']))==rx['valid']==rx['valid_consumed'] and
         set(rx['unique_indices'])<=set(range(src['submitted'])),'reverse prefix')
    w2=dict(g_to_t=dict(generated=0,submitted=0,source_span_us=None,valid=0,
                        missing=None,delivery_ratio=None,second_psn=None),
            t_to_g=dict(generated=src['generated'],submitted=src['submitted'],valid=rx['valid'],
                        elapsed_us=src['source_elapsed_us'],first_to_last_us=src['actual_source_span_us'],
                        missing=src['submitted']-rx['valid'],consumed=rx['valid_consumed'],zero=rx['zero'],
                        cancelled=rx['cancelled'],icb_stopping=rx['stopping'],bad=rx['invalid'],
                        duplicates=rx['duplicates'],indices=rx['unique_indices'],ticket_proof=False))
    return dict(trial=TRIAL.name,plan=PLAN,inputs=INPUTS,frozen=FROZEN,uart=UART,scheduler=scheduling_image(),
                original_errors=original['result']['errors'],original_release=None,original_media=None,
                association=assoc,g_sed=sed,g_group=life,phase=origin,blocked=z,census=census,
                windows=[w1,w2],resources=g['resources'],lifecycle=j['lifecycle'],
                t_credit=t['ledger']['tx'],g_credit=g['transport']['media_completions'],
                receipts=[dict(control=w['control'],t_stop=t['windows'][i]['tail'],
                               t_rx=w['g_to_t']['receiver'],g_rx=w['t_to_g']['receiver'])
                          for i,w in enumerate(j['windows'])],
                reuse=False,media_pass=False,full_acceptance=False,rf=None,latency=None,
                scope='Two local STOP/RELEASE and credit observations only. Failed second G source. '
                      'No second G PSN, recovery permit, PHY timing or device action.')


if __name__=='__main__':
    print(json.dumps(review(),sort_keys=True,indent=2))
