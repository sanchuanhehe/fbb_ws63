"""Offline public records of the three pinned FT2/4 MHz two-window pairs.

The controller, RX descriptor, native offer, callback and consumption columns
have different populations. No map prediction or lifetime average is a measured
channel. Import only this module's public functions, never a device operator.
"""
from collections import Counter
from pathlib import Path
import hashlib
import json
import sys

ROOT=Path.cwd()
sys.path.insert(0,str(ROOT/'tools/ws63_audio'))
import application_radio_role as role
import body_restart_evidence as body
import channel_map_evidence as maps
import event_fence_evidence as fence
import pcm_session_evidence as pcm
import rx_custody_evidence as custody
from secure_pcm_evidence import _row
from hi3372_peer.sed_channels import RF
from pcm_observation_evidence import native_counter_observation
import tx_mcs_evidence as mcs
from service_timing_evidence import runtime_time_observation

A=ROOT/'artifacts/ws63-audio'
# campaign, original control result, 301 UART, 305 UART. Keep both failures.
PINS={
'control-source-after-llcp-g301-20261206':(
'7239d986c8cbc15dd8cb3902266f7517f05d949930cf31ee9f903efbf0389ba7',
'bd612bd448d223a94675636a2f817d8cf81bfadffa5f292c366cdcd522c7a6a7',
'44232dceafde2cb7f85dad55560e6abc3d9e068a276d27770e05bd907c795a25',
'7ecd4618c20e3e6e524ee2f79e58457d2a2c037a415ff643d21c66e4058e54a3'),
'control-source-after-llcp-g305-20261206':(
'a9497ffa71162bb715def2976ddb06877cb17cf3ba1322ff6d68bb20000de115',
'093ca39e895b6156d27a934b51a64afccf3d5833de424065eccbbc2f84cc9e55',
'3f01fc548e919f858665a92178cc72595cd60f32e73bddfd1617e0cd35759ad3',
'6e8bcbfce194a9083fd363443a3d38262d824c931d7cad9ac0f7a3ca0fb77444'),
'control-relay-due-g305-20261217-r1':(
'9ebbf5492786ec49bec43f51e51f296713f1b38d2ed21b3f80d1652b0d79d8cc',
'2bf58953cff87bba22862c3a8e3c194e3dc995d89f5a8f7f8a22952142cee8eb',
'328562c5374d2db4253891bde8a9dfb9bc7e499e44c4d1ffa1bd8d9a265165f6',
'ad7bcf6983a534d8292142c3058a3d82d7f8d0a4f9de6eef8dafacc027d5b20e')}
SERIAL=('23121301','23121305')


def need(ok,reason):
    if not ok:raise ValueError(reason)


def pinned(file,digest):
    need(file.is_file() and file.resolve()==file.absolute(),'regular archived evidence only')
    data=file.read_bytes()
    need(hashlib.sha256(data).hexdigest()==digest,file.name+' identity')
    return data


def num(data,name,fields):
    row=_row(data,name,fields+' irq','PCM')
    need(row and not row['irq'] and all(type(row[k]) is int and 0<=row[k]<2**32-1
                                        for k in fields.split()),name+' counters')
    return row


def signature(raw):
    need(type(raw) is int and 0<=raw<=65535,'RXPD status')
    key=raw & 0xbb3f
    if not key & 0x8000:return 'missing_done'
    return {0x8000:'clean',0x8001:'0x8001',0x8008:'0x8008'}.get(key,'other_done')


# Table 45. RF indices have a gap at 23, physical numbering has 0/22/78 removed.
FOUR={i:2402+r for i,r in enumerate(RF) if r%4==3 and r!=23}
FOUR_MASK=sum(1<<i for i in FOUR)


def map_snapshot(r):
    raw=bytes.fromhex(r['live'])
    n=int.from_bytes(raw,'little')
    need(len(raw)==10 and 0<n<1<<len(RF) and r['selected']==r['live'],'physical SED image')
    return dict(counter=r['counter'],live=r['live'],controller_map_bits=n.bit_count(),
                outside_4mhz=(n&~FOUR_MASK).bit_count(),
                table45_intersection_mhz=[f for i,f in FOUR.items() if n>>i&1],
                actual_center_mhz=None)


def descriptor_counts(data,m,h):
    status=pcm.rx_status_observation(data,m['pcm_rx_status_version'],h['child'],h['handle'])
    phase=pcm.rx_phase_observation(data)
    errors=pcm.rx_error_observation(data)
    need(status['distribution_complete'] and phase['pass'] and errors['pass'],'RX observations incomplete')
    header=status['header']
    phased=phase['headers'][0]
    need(phased['generation']==errors['headers'][0]['generation']==h['child'] and
         header['descriptors']==phased['descriptors'] and
         phased['errors']==errors['headers'][0]['seen']==header['errors'] and
         header['missing_done']==phased['missing_done'],'scope of RX_PHASE and RX_ERROR')
    need(phased['event_step']==1 and phased['group_ticks']==80,'unsupported event period')
    bins=Counter({r['signature']:r['count'] for r in status['bins']})
    need(len(bins)==len(status['bins']) and not bins[0x8000],'redundant status bin')
    bins[0x8000]=header['descriptors']-header['errors']
    categories=Counter({name:0 for name in ('clean','0x8001','0x8008','other_done','missing_done')})
    for k,n in bins.items():categories[signature(k)]+=n
    need(categories['missing_done']==header['missing_done'] and
         sum(categories.values())==header['descriptors'],'descriptor partition')
    # RX_ERROR includes a subset of the very same ordinals as RX_PHASE.
    # Keep a single copy per local ordinal; repeated events need not be retries.
    rows={}
    for r in phase['rows']+errors['rows']:
        n=r['n']
        v=(r['event'],r['scheduled'],r['status'])
        need(n not in rows or rows[n]==v,'contradictory descriptor observation')
        rows[n]=v
    need(sum(n for k,n in bins.items() if k&1)==phased['bit0'],'bit0 partition')
    selected=Counter(v[2]&0xbb3f for v in rows.values())
    need(not (selected-bins),'observed sample exceeds full distribution')
    joined=[e for e,s,_ in rows.values() if e==s and 0<=e<h['events']]
    native=num(data,'RX_NATIVE','descriptors errors valid missing_done')
    need(all(native[k]==header[k] for k in ('descriptors','errors','missing_done')) and
         native['valid']<=categories['clean'],'native gate or status ownership')
    return dict(descriptors=header['descriptors'],done=header['descriptors']-header['missing_done'],
                **categories,owner_gate_valid=native['valid'],
                other_signatures={hex(k):v for k,v in bins.items() if signature(k)=='other_done'},
                phase_or_error_rows=len(rows),without_phase_or_error_row=header['descriptors']-len(rows),
                overlapping_observer_rows=len(phase['rows'])+len(errors['rows'])-len(rows),
                distinct_sampled_events=len(set(joined)),additional_rows_same_event=len(joined)-len(set(joined)),
                sample_event_mismatch=len(rows)-len(joined),error_rows_omitted=errors['headers'][0]['omitted'])


def local(data,m,serial):
    node=m['node']
    ca=maps.board(data,m)
    need(ca['observation_complete'],'incomplete map observation')
    h=ca['header']
    rr=role.observation(data,m,node,h['role'])
    need(rr['observation_pass'] and rr['selected'] and rr['record']['generation']==h['parent'],'application role')
    need(m['pcm_body_psk4m_version']==m['native_rx_custody_version']==1 and m['pcm_psk4m_experiment'] is True,
         'wrong radio build')
    phy=num(data,'PHY_OBSERVE','generation handle result profile checks mismatches format_tx format_rx bw_tx bw_rx')
    need((phy['generation'],phy['handle'])==(h['child'],h['handle']) and
         [phy[k] for k in ('result','profile','mismatches','format_tx','format_rx','bw_tx','bw_rx')]==[0,1,0,2,2,4,4]
         and phy['checks']>0,'FT2 4MHz PHY receipt')
    f=fence.board(data,h)
    need(f['observation_pass'],'native event ownership')
    x=f['rows'][0]
    counts=native_counter_observation(data)
    need(counts['pass'],'native accounting')
    n=counts['rows'][0]
    need(n['generation']==h['child'] and n['result']==n['fault']==n['wraps']==n['high']==0 and
         n['starts']+n['cancels']==n['low']==x['settled']==x['next']==h['events']<65536 and
         n['cancels']==x['cancelled']==0 and ca['first']['counter']==0 and ca['current']['counter']==n['low']-1,
         'unscoped or wrapped events')
    r=body.observation(data,m,node)
    need(r['observation_pass'],'two retained BODY windows')
    streams=r['timing']['streams']
    need(all(s['parent']==h['parent'] and s['native_epoch']==h['child']
             for s in r['native']['records']['CYCLE_NATIVE']),'wrong parent / native epoch')
    svc=num(data,'RX_SERVICE','seen foreign prestart stopped faulted stale invalid pushed push_failed')
    end=num(data,'END','submitted consumed received bad duplicate zero')
    pub=num(data,'RX_PUBLIC','accepted delivered consumed reject_duplicate')
    tx=num(data,'TX_OUTCOME','completed unconfirmed expired cancelled failed')
    need(sum(tx[k] for k in ('completed','unconfirmed','expired','cancelled','failed'))==
         end['submitted']==sum(s['generated'] for s in streams),'TX lifetime partition')
    need(all(sum(s['rx'][k] for s in streams)==pub[k] for k in ('accepted','delivered','consumed')) and
         end['received']==pub['delivered'] and end['consumed']==pub['consumed'] and
         end['zero']==sum(s['rx']['zero'] for s in streams),'callback lifetime partition')
    timing=runtime_time_observation(data,h['parent'],streams[-1]['generation'])
    returns=timing['consume_return']
    need(timing['observation_pass'] and timing['actual_generation_span_us']==streams[-1]['actual_source_span_us']
         and returns['samples']==sum(s['rx']['returned'] for s in streams)==pub['consumed']
         and returns['over_target']==sum(s['rx']['return_over_target'] for s in streams),'return accounting')
    outgoing=pcm.native_tx_envelope_observation(data,node,m['pcm_tx_envelope_version'])
    mc=mcs.observation(data,m,outgoing)
    need(mc['version']==1 and mc['observation_pass'],'TX PHY owner')
    pr=mc['record']
    need(pr['generation']==h['parent'] and pr['checked']>=pr['applied']==tx['unconfirmed']
         and outgoing['owner']['generation']==h['parent'] and outgoing['owner']['role']==h['role'] and outgoing['owner']['handle']==h['handle'],
         'wrong TX projection')
    env=pcm.native_rx_envelope_observation(data,node,m['pcm_rx_envelope_version'])
    need(env['observation_pass'] and all(env['owner'][k]==h[v] for k,v in
         (('role','role'),('handle','handle'),('generation','parent'),('epoch','child'))),
         'first descriptor owner')
    # RXPD+6 is used by the ACB mean. There is no IOB unit/validity proof.
    first=dict(event=env['owner']['event'],byte6_raw=bytes.fromhex(env['captures']['0'])[6],
               rssi_dbm=None,actual_center_mhz=None)
    return dict(serial=serial,node=node,role='GT'[h['role']],map=ca,header=h,
                events={k:x[k] for k in ('settled','normal','late','skipped','cancelled')},
                owner={k:h[k] for k in maps.IDENTITY},rx=descriptor_counts(data,m,h),
                streams=streams,deltas=r['native']['deltas'],service=svc,tx=tx,public=pub,end=end,
                first=first,tx_phy=pr,returns=returns,data=data,clock=m['pcm_rx_last_good_version'])


def direction(tx,rx):
    need({tx['role'],rx['role']}=={'G','T'} and {tx['serial'],rx['serial']}==set(SERIAL),'opposite endpoints')
    p=custody.periodic_pipeline(rx['data'],tx['data'],parent=rx['header']['parent'],
                               peer_parent=tx['header']['parent'],last_good_version=rx['clock'])
    need(p['observation_pass'],'retired pipeline')
    wire=p['wire']
    need(wire['event_interval']==8 and wire['intra_us']==wire['inter_us']==125 and wire['receiver_order']==1 and all(
         wire[side+'_'+k]==v for side,f in (('first',26),('second',7))
         for k,v in [('frame',1),('bw',2),('pilot',2),('max_time',4),('feedback',f),('crc_type',0),('flush',1)]),'not original 4 MHz')
    c=p['counts'];s=rx['service']
    need(c['peer_native_programmed']==tx['tx']['unconfirmed'] and c['formal_valid']==rx['end']['received']
         and c['before_BODY_UNCLASSIFIED']==sum(s[k] for k in ('foreign','prestart','stopped','faulted','stale','invalid'))
         and c['native_RX_offered']<=rx['rx']['owner_gate_valid'],'source/custody mismatch')
    # Per-side local windows. No cross-clock or per-frame join.
    src=[dict(generation=q['generation'],generated=q['generated'],span_us=q['actual_source_span_us']) for q in tx['streams']]
    sink=[dict(generation=q['generation'],callback=q['rx']['delivered'],consumed=q['rx']['consumed'],zero=q['rx']['zero'],
               return_over_target=q['rx']['return_over_target'],skipped=q['rx']['skipped'],
               host_push_late=d['push_late'],host_dispatch_late=d['dispatch_late'])
          for q,d in zip(rx['streams'],rx['deltas'],strict=True)]
    return dict(direction=tx['role']+'->'+rx['role'],tx_serial=tx['serial'],rx_serial=rx['serial'],
                tx_owner=tx['owner'],rx_owner=rx['owner'],bandwidth_mhz=4,frame=2,slot_ticks=[4,4],
                flush_groups=1,new_packets=1,events_per_group=1,configured_extra_retry_slots=0,
                map_transitions=rx['header']['changes'],rx_native_events=rx['events'],
                rx_descriptors=rx['rx'],first_owned_nonempty_only=rx['first'],
                measured_channel_rows=0,per_channel={},actual_channel_opportunities=None,
                mcs_template=10,feedback_type='TB',feedback_codes=[26,7],inter_us=125,intra_us=125,
                actual_air_attempts=None,events_without_rxpd=None,air_duplicates=None,actual_retries=None,
                rssi_valid=None,rssi_invalid=None,verified_iob_rssi_rows=0,
                tx_generated=tx['end']['submitted'],tx_outcomes=tx['tx'],tx_windows=src,tx_owned_phy=tx['tx_phy'],
                rx_pipeline=c,service_stopped=s['stopped'],rx_windows=sink,
                consume_return=rx['returns'],
                callback_duplicates=rx['end']['duplicate'],public_duplicate_rejects=rx['public']['reject_duplicate'],
                callback_valid=rx['end']['received'],consumed=rx['end']['consumed'],zero=rx['end']['zero'],
                per_frame_attribution=False,RF_proven=False,full_acceptance=False)


def archived(name):
    campaign,original,*raw=PINS[name]
    path=A/name
    meta=json.loads(pinned(path/'campaign.json',campaign))
    need(json.loads(pinned(path/'control-result.json',original))['pass'] is False,'original failure changed')
    need(set(meta['expected_boards'])==set(SERIAL),'missing participant')
    boards={}
    for sn,digest in zip(SERIAL,raw,strict=True):
        m=meta['expected_boards'][sn]
        build=Path(m['build']).name
        need(build.startswith('build-') and meta['reset_boundaries'][sn]['offset']==meta['reset_offsets'][sn]==0,
             'unexpected archive')
        pinned(A/build/'manifest.json',m['build_manifest_sha256'])
        data=pinned(path/(sn+'.uart.bin'),digest)
        need(data.count(b'[AUDIOPCM] BOOT ')==data.count(b'[AUDIOCTRL] BOOT ')==1,'boot ambiguity')
        d,_=pcm.pcm_boot_epoch(data)
        x=local(d,m,sn)
        boards[x['role']]=x
    need(set(boards)=={'G','T'},'role collision')
    g,t=boards['G'],boards['T']
    need(maps.pair(g['map'],t['map'])['observation_pass'],'paired maps')
    def parent_samples(x):
        by_revision={r['revision']:r['new'] for r in x['parent_transitions']}
        need(len(by_revision)==len(x['parent_transitions']),'parent map revision collision')
        records=[x['first']]+x['changes']
        for row in x['startup']+x['before_changes']+x['changes']+[x['current']]:
            need(maps._event_sed(by_revision[row['revision']],False)==row['live'],'parent to child map')
        return [dict(map_snapshot(row),parent_rf=by_revision[row['revision']]) for row in records]
    samples=parent_samples(g['map'])
    need(samples==parent_samples(t['map']),'distinct live and parent map sources')
    return dict(campaign_sha256=campaign,original_control_pass=False,
                shared_live_map_samples=samples,
                directions=[direction(g,t),direction(t,g)],full_acceptance=False)


if __name__=='__main__':
    print(json.dumps({k:archived(k) for k in PINS},indent=2,sort_keys=True))
