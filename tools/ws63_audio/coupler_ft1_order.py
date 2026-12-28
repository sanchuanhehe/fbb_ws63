"""Offline AC2_ORDER adapter. Only report the public first-position observation.

No device access, comparison requests, second candidate or edge search. The two
pins are independently frozen, never read from arguments or discovered in a trial.
"""
import argparse
from collections import Counter, defaultdict
import json

import coupler_ft1_first as first
import coupler_ft1_labels as labels
from retired_compare import terminal

receipt, stage, media, ft = labels.receipt, labels.stage, labels.media, labels.ft
fields, need = labels.fields, labels.require
INSTALL = 'hi3372-ac2-order-install-20261228'
ORDER_PLAN = 'c4303f9ccb7dd37c7039efd0d34588efe0a1986dbb782a36e157f6410fdb9ad4'
ORDER_SEAL = '3e5e8a08d584ebc04e5e8af5e83852a1a4ab1d3e0c850ac90974c98e1b487215'
IMPORT = b'[AUDIOCTRL] RF_IMPORT_KAT version=1 public_ac2=1 irq=0'


class OrderArchive(labels.LabelArchive):
    def __init__(self):
        pins = (ORDER_PLAN,ORDER_SEAL)
        need(all(type(x) is str and media.cdc.HASH.fullmatch(x) for x in pins) and
             len(set(pins))==2 and not set(pins).intersection(
                 (labels.PLAN,labels.SEAL,labels.MEMBER_PLAN,labels.MEMBER_SEAL)), 'not frozen')
        self.root = stage.ORDER
        self.plan_sha,self.seal = pins
        self.ac2 = self.guard = True
        need(self.root==stage.TRIAL.parent/first.TRIAL and self.root.resolve()==self.root,
             'different AC2_ORDER path')
        self.verify_seal(None)
        files = {p.relative_to(self.root).as_posix() for p in self.root.rglob('*')
                 if p.is_symlink() or not p.is_dir()}
        need(files==set(self.index)|{'SHA256SUMS'}, 'unsealed files')


def _plan(p,t):
    fields(p,ws63_trial=first.TRIAL,hi3372_trial=first.TRIAL,media_stages_version=7,
           vendor_receipt_ac2_order_version=1,member_events_version=1,early_owner_version=1,
           ws63_deployment=INSTALL,hi3372_original_deployment=labels.MEMBER_NAME,
           prior_window=labels.MEMBER_NAME,signed=labels.MEMBER_SIGNED,elf=stage.member.ELF,
           fangge_after=stage.member.FULL,controller=receipt.SIGNATURE,
           ws63_signed=t.signed,ws63_package=t.package,ws63_elf=t.elf,readback_309_expected=t.full,
           rf_selection_sha256=ft.sha(receipt.regular(first.__file__)))
    need(t.version==7 and t.signed.startswith('d1ebba3f') and media.cdc.HASH.fullmatch(t.signed)
         and media.cdc.HASH.fullmatch(p['prior_t_verified']), 'different T deployment')


def _installed(a,p,obs):
    """The T readback belongs to the standalone installation, never to the old RX_LABEL."""
    verified = stage.t_install(a.root)
    fields(verified,t_result_sha256=p['prior_t_verified'],t_signed_sha256=p['ws63_signed'],
           t_flash_sha256=p['readback_309_expected'])
    path = receipt.regular(a.root.parent/INSTALL/'readback309/result.json')
    need(path.stat().st_nlink==1 and ft.sha(path)==p['prior_t_verified'], 'different AP1 receipt')
    fields(json.loads(path.read_bytes()),trial=INSTALL,original_309_deployment=INSTALL,serial='23121309',
           scope=[0x230000,0x3c8000],bytes_read=0x198000,sha256_read=p['readback_309_expected'],
           whole_range_matches=True,same_signed_image=True,erased_pad=True,
           cpu_running_before_and_after=True,openocd_exit=0)
    fields(obs,image=p['ws63_signed'],package_sha256=p['ws63_package'],readback_sha256=p['readback_309_expected'])


def _kats(raw):
    stage.t.public_kats(raw)
    need(raw.count(b' RF_IMPORT_KAT ')==raw.splitlines().count(IMPORT)==1 and
         raw.index(b' RF_KAT ')<raw.index(IMPORT)<raw.index(b' RF_MEDIA_KAT '), 'public tests')


def _endpoints(a):
    p = a.row('plan.json')
    _plan(p,stage.profile(a.root))
    fields(a.row('observe-exits.json'),ws63=0,fangge=0)
    obs = a.row(media.T+'result.json')
    _installed(a,p,obs)
    pair = stage.operation(a.root,'decode')
    fields(pair,trial=first.TRIAL,window_verified=True,plan_sha256=a.plan_sha,same_boot_reuse=False)
    raw = media.active_uart(a.file(media.T+'23121309.uart.bin').read_bytes(),obs,
                            a.row(media.T+'announce-request.json'))
    _kats(raw)
    ident,table,_ = labels.peer_anchors(a,p,pair,raw,obs,p['prior_t_verified'])
    mapped = media.cdc.rx_edge.replay_window(raw,p)
    need(pair['rx_labels']==mapped['rx_labels'] and ident['t']==mapped['identity'] and
         ft.predict(mapped)==table, 'crossed T observation')
    stats,ledger = terminal(raw)
    proof = dict(trial=first.TRIAL,plan_sha256=a.plan_sha,sealed=True,public_kats=True,retired=True,
                 authenticated=True,check_time=[r for r in raw.splitlines() if b'RF_CHECK_TIME' in r])
    return ident,dict(plan=p,pair=pair,table=table,timeline=mapped['timeline'],
                      ledger=ledger,stats=stats,proof=proof)


def _view(v):
    """Project public headers only. Never pass body identifiers to the selector."""
    return {k:v[k] for k in ('channel','start','centre_mhz','status','seed','header28','length',
                             'rail_words','crc24','reserved','empty','frame_scans',
                             'preamble_errors','sync_errors') if k in v}


def _primary(iq,ident,context):
    proof = context['proof']
    views = ft.dual_scan(iq,ident,2)
    groups = receipt.selected_rows(views,iq,ident)
    controls = [v for v in views if v['channel']==1 and v['status']=='empty_control']
    for v in controls:
        receipt.check_view(iq[1],v,ident,control=True)
    rows = [dict(scans=r['scans'],bin_mhz=r['bin_mhz'],seed=r['seed'],
                 views=list(map(_view,r['views']))) for r in groups]
    empty = list(map(_view,controls))
    proof.update(primary_complete=True,positions=len(rows),rx1_empty=len(empty),isolated_phases_verified=True,
                 controls_verified=True,nonrepeating=True)
    first._window(context['plan'],context['pair'],proof,context['table'],context['timeline'])
    start,mhz = first._first(rows,empty,proof)
    try:
        event,lead = first._direction(rows,empty,context['table'],context['timeline'],start,mhz)
    except ValueError:
        return dict(observation_ok=False,reason='schedule')
    selected, = [g for g in groups if g['scans']==[start]]
    words = {}
    for v in selected['views']:
        ch = v['channel']
        proof['rx'+str(ch)] = media.following_window(iq[ch],lead,event,mhz,ident['sync'])
        words[ch] = receipt.check_view(iq[ch],v,ident,control=False)[0]
    proof.update(selected_scan=start,both_views_verified=True,
                 channel_word_equal=bool(receipt.np.array_equal(words[1],words[2])))
    return first.select(rows=rows,empty=empty,**context)


def grid_counts(views):
    """Public CRC view totals on the primary grid, before any grouping decision."""
    positions = defaultdict(list)
    counts = {}
    for channel in (1,2):
        rows = [row for row in views if row['channel']==channel]
        valid = [row for row in rows if receipt.it.valid(row)]
        for row in valid:
            positions[row['start'],row['centre_mhz']].append(channel)
        counts[f'rx{channel}'] = dict(status=Counter(row['status'] for row in rows),
            lengths=Counter(row['length'] for row in valid), crc_views=len(valid),
            rail_views=sum(row['rail_words']>0 for row in valid),
            b0_views=sum(bool(row.get('crc24',{}).get('b0')) for row in rows))
    adjacent = sorted((s,s+1,f) for s,f in positions if (s+1,f) in positions)
    return dict(**counts,exact_positions=len(positions),adjacent=adjacent,
                dual_positions=sum(channels==[1,2] for channels in positions.values()),
                scope='CRC views and exact scan/frequency positions only. No packet attribution or MIC.')


def review(*,counts=False):
    """Pinned, read-only review. No detailed exception or raw data leave this boundary."""
    reason = 'seal'
    try:
        a = OrderArchive()
        reason = 'window'
        ident,context = _endpoints(a)
        reason = 'receiver'
        adc = a.root/media.ADC
        spec = receipt.Input(a.root,a.seal,a.plan_sha,None,None,adc/'transition.rx1.iq16',
                             adc/'transition.rx2.iq16',adc/'transition.iq16')
        iq = receipt.receiver(a,context['plan'],spec)
        proof = context['proof']
        proof.update(receiver_verified=True,restored=True,scans=ft.SCANS,rate_hz=ft.RATE)
        reason = 'primary'
        if counts:
            return dict(statistics=grid_counts(ft.dual_scan(iq,ident,2)),
                        plan=a.plan_sha,manifest=a.seal)
        return _primary(iq,ident,context)
    except receipt.NoCandidate:
        return dict(observation_ok=False,reason='no_strict_pair')
    except Exception:
        return dict(observation_ok=False,reason=reason)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    cli.add_argument('--counts',action='store_true',help='Only count primary-grid views. Never select a packet.')
    counts = cli.parse_args().counts
    result = review(counts=counts)
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    if counts:
        raise SystemExit(0 if 'statistics' in result else 1)
    raise SystemExit(0 if result['observation_ok'] else 1)
