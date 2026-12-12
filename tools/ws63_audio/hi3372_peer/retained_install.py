"""Offline AP1 supplement for the 309 r3 OPEN and subsequent failed preflight. Never writes devices or UART."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from struct import unpack_from

from compare_native_parent import review
from compare_services import ws63_events
from coupler_rf import FANGGE_VENDOR_INSTALL_PAIR
from observe_309 import verified_announcer

# Addresses/offsets from this ELF's DWARF only. These are retired software copies.
ELF = '450f123c462bef34844cab867bce54b5092c43954c90dfea61b290e8bc383ff7'
RANGES = dict(owner=(0xa189c0,32),config=(0xa18b50,120),build=(0xa18d30,92),
              preflight=(0xa18d98,40),phy=(0xa25910,144))


FAILED_RANGES = dict((name, span) for name, span in RANGES.items() if name != 'phy')
FAILED_RANGES.update(reference=(0xa18aa8,40),plan_time=(0xa18bc8,48),retry=(0xa18dc0,76))


def retained(directory,ranges=RANGES):
    commands = (directory/'readback.cfg').read_text().splitlines()
    log = (directory/'openocd.log').read_text().splitlines()
    if ('adapter serial 23121309' not in commands or 'set WS63_FLASH 0' not in commands or
            'READBACK_FAILED=1' in log or any(log.count('CODE_'+mark+'=running')!=1 for mark in ('BEGIN','END'))):
        raise ValueError('not a running 309 AP1 read')
    out = {}
    for name,(address,size) in ranges.items():
        pattern = rf'ws63_ap1_dump \{{[^}}]*/{directory.name}/{name}\.bin\}} {address:#x} {size:#x}'
        data = (directory/(name+'.bin')).read_bytes()
        if sum(bool(re.fullmatch(pattern,c)) for c in commands)!=1 or len(data)!=size:
            raise ValueError('unexpected AP1 geometry: '+name)
        out[name] = data
    return out


def fields(raw,offset,fmt,names):
    return dict(zip(names.split(), unpack_from('<'+fmt,raw,offset),strict=True))


def decode(raw):
    owner = fields(raw['owner'],8,'IIIHHBBBB','generation epoch crypto_epoch acb handle owned retired stop submitted')
    owner['state'] = raw['owner'][0]
    c = raw['config']
    config = fields(c,0,'IIIIHHHHBBB','generation pid crc crypto_epoch group event first reserve count role valid')
    config.update(sed=c[27:37].hex(),follow=c[37],profile=c[38])
    first = fields(c,56,'IIIIIIQIH2xIH2xHB','generation head revision effective span ref age begin fine remote remote_fine acb valid')
    first['sed'] = c[107:117].hex()
    b = raw['build']
    build = fields(b,0,'IIIibxHBBBB','generation sync installation status admission handle installed scheduled retained crypto')
    guard = fields(b,24,'9IHHBB','checks stage expected current anchor clock lead coarse projected fine projected_fine published reason')
    pre = fields(raw['preflight'],0,'QQQIIb','entered observed sampled checks reference result')
    slots = [raw['phy'][i:i+72] for i in (0,72)]
    used = [s for s in slots if any(s)]
    if len(used)!=1:
        raise ValueError('missing or ambiguous child PHY')
    phy = fields(used[0],0,'III5HI4x5Bx4I7HBBB',
        'generation checks mismatches handle sed92 sed126 sed154 sed168 sync profile tx rx bw_tx bw_rx crc '
        'group env104 env108 event first count sed100 sed156 sed98 sed62 role sed91 valid')
    return dict(owner=owner,config=config,first=first,build=build,publication=guard,preflight=pre,phy=phy)


def matches(row,**values):
    return all(row.get(key)==str(value) for key,value in values.items())


def verify(trial,elf):
    plan = json.loads((trial/'plan.json').read_text())
    ident = verified_announcer(trial)
    if (hashlib.sha256(elf.read_bytes()).hexdigest()!=ELF or plan['ws63_elf']!=ELF or
            (ident['image'],ident['package_sha256'])!=FANGGE_VENDOR_INSTALL_PAIR):
        raise ValueError('not the r3 installation image')
    raw = retained(trial/'retained-first')
    if raw!=retained(trial/'retained-second'):
        raise ValueError('retained operands changed')
    state = decode(raw)
    a,c,f,b,g,p,h = state.values()
    base = review(trial)
    opened = base['open']
    uart = (trial/'observe/23121309.uart.bin').read_bytes()
    meta = json.loads((trial/'observe/result.json').read_text())
    uart = uart[meta['reset_boundary']['offset']:]
    def single(tag):
        row, = ws63_events(uart,tag)
        if row.get('irq')!='0':
            raise ValueError('unexpected output context: '+tag)
        return row
    ready,ctx,proposal,bind,event,scope,crypto = map(single,('SERVICE_CHANNEL_READY','QUERY_VENDOR_CONTEXT',
        'QUERY_VENDOR_PLAN','FIRST_MAP_BIND','FIRST_EVENT_MAP','CHANNEL_MAP_SCOPE','CHILD_CRYPTO_RETIRED'))
    radio = opened['vendor_radio']
    profile, = radio['profile']
    radio_map, = radio['maps']
    common = dict(parent=a['generation'],child=a['epoch'],role=1,handle=a['handle'],installation=b['installation'])
    checks = dict(
        original_control=base['outcome']=='install_record_missing_duplicate_or_irq' and
            base['protected'] and all(base[k]['confirmed'] for k in ('auth','controller','group')) and
            base['peer_registration']['clear']['confirmed'] and base['peer_registration']['member_matched'] and
            not base['peer_registration']['cleanup_blocked'] and opened['label_before_create'] and
            opened['member_hci']['complete'] and not opened['record']['invalid'] and not opened['record']['pending'] and
            all(opened[k] for k in ('ssap_open','hi3372_member_up','ws63_ready','ssap_release',
                                    'hi3372_member_retired','ws63_retired')),
        proposal=opened['vendor_ingress']['complete'] and opened['vendor_context']['confirmed'] and
            radio['confirmed'] and radio['stage']==6 and profile['pid']==proposal['pid'] and
            (profile['slot_g'],profile['slot_t'])==('13','13') and
            matches(proposal,version=1,generation=a['generation'],epoch=a['epoch'],acb=a['acb'],
                    pid=f"{c['pid']:06x}",instant=ctx['instant'],parent_crc=f"{c['crc']:06x}",last_check=0) and
            int(proposal['first_checks'])>=2 and int.from_bytes(bytes.fromhex(ready['wire'])[2:6],'little')==int(ctx['instant']),
        binding=matches(ready,generation=a['generation'],epoch=a['epoch'],handle=a['handle'],map=c['sed']) and
            a['generation']==b['generation']==c['generation']==f['generation']==h['generation'] and
            a['crypto_epoch']==c['crypto_epoch']==a['epoch'] and a['handle']==b['handle']==h['handle'] and
            a['acb']==f['acb'] and c['role']==h['role']==1 and c['profile']==h['profile']==2,
        preflight=p['checks']>0 and p['result']==0 and p['reference']==g['expected'] and
            b['status']==b['admission']==b['retained']==0 and b['installed']==b['scheduled']==b['crypto']==1,
        publication=g['checks']>=2 and g['published']==1 and g['reason']==0 and g['stage']==6 and
            g['lead']==(g['anchor']-g['clock'])&0x3fffffff and g['lead']>=9 and
            (g['coarse'],g['fine'])==(g['projected'],g['projected_fine']),
        first_map=matches(bind,**common,valid=1,acb=f['acb'],revision=f['revision'],effective=f['effective'],
            begin=f['begin'],begin_fine=f['fine'],remote=f['remote'],remote_fine=f['remote_fine'],ref=f['ref'],
            age=f['age'],span=4000,map=f['sed']) and matches(event,**common,ordinal=1,local=g['anchor'],
            before=1,after=1,lm_after=1,native=0,span=f['span'],revision=f['revision'],effective=f['effective'],
            selected=f['sed'],live=f['sed']) and f['valid']==c['valid']==c['follow']==1 and
            f['sed']==c['sed']==radio_map['parent_sed'] and matches(scope,**common,result=0,fault=0,overflow=0,invalid=0),
        phy=h['checks']>0 and h['mismatches']==h['tx']==h['rx']==0 and h['bw_tx']==h['bw_rx']==h['valid']==1 and
            h['sync']==b['sync'] and h['crc']==c['crc'] and h['sed92']&0x6707==0x101 and
            not h['sed168']&0xc00 and not h['sed154']&0xe000,
        timing=h['group']==c['group']==80 and h['event']==c['event']==h['sed100']==26 and
            h['first']==c['first']==h['sed156']&511==13 and h['env104']==h['env108']==c['reserve']==30 and
            c['count']==h['count']==1,
        retirement=a['state']==5 and a['owned']==0 and a['retired']==a['stop']==a['submitted']==1 and
            matches(crypto,generation=a['generation'],epoch=a['epoch'],acb=a['acb'],iob=a['handle'],result=0,
                    installed=1,retired=1,parent_protection=3840,child_protection=3840,live_failures=0))
    return dict(confirmed=all(checks.values()), checks=checks, retained=state, events=int(scope['events']),
                original_uart_verdict=base['outcome'], scope='r3 empty ISO OPEN and retirement only, no RF or PCM')


def projection(instant, remote):
    if not (0 <= instant < (1 << 30) and 0 <= remote < (1 << 30)):
        raise ValueError("invalid coarse time")
    ahead = (instant - remote) & 0x3fffffff
    delta = ahead if ahead < (1 << 29) else ahead - (1 << 30)
    return dict(instant=instant, remote=remote, forward_ticks=ahead, signed_ticks=delta,
                within_project_range=0 < ahead <= 8000)


def failed_preflight(trial,elf):
    # The second trial retained the r3 image, so the actual readback is in its predecessor.
    plan = json.loads((trial/'plan.json').read_text())
    if (plan.get('ws63_trial') != 'hi3372-native-install-309-20261213' or
            not plan.get('host_paths') or plan['ws63_elf'] != ELF or
            hashlib.sha256(elf.read_bytes()).hexdigest() != ELF):
        raise ValueError('not the r3 Host paths trial')
    ident = verified_announcer(trial.parent/plan['ws63_trial'])
    meta = json.loads((trial/'observe/result.json').read_text())
    if (not ident.items() <= meta.items() or
            (ident['image'],ident['package_sha256']) != FANGGE_VENDOR_INSTALL_PAIR):
        raise ValueError('r3 readback mismatch')
    raw = retained(trial/'retained-first', FAILED_RANGES)
    if raw != retained(trial/'retained-second', FAILED_RANGES):
        raise ValueError('failed OPEN operands changed')
    base = review(trial)
    opened = base['open']
    ingress = opened['vendor_ingress']
    b2, = [bytes.fromhex(row['pdu']) for row in ingress['records'] if row['opcode']=='00b2']
    if len(b2)!=36 or b2[:3]!=bytes.fromhex('b20021'):
        raise ValueError('missing long B2')
    ref = fields(raw['reference'],0,'5I2HB7xQ','generation sequence remote local interval fine event role observed')
    pre = fields(raw['preflight'],0,'QQQIIb','entered observed sampled checks reference result')
    old = fields(raw['plan_time'],0,'II','generation reference')
    owner = fields(raw['owner'],8,'IIIHH','generation epoch crypto acb handle')
    times = projection(int.from_bytes(b2[6:10],'little'),ref['remote'])
    uart = (trial/'observe/23121309.uart.bin').read_bytes()[meta['reset_boundary']['offset']:]
    line, = (line for line in uart.splitlines() if line.startswith(b'[AUDIOPCM] OPEN_PREFLIGHT '))
    row = {k.decode():v.decode() for k,v in re.findall(rb'(\w+)=([^\s]+)',line)}
    proposal, = ws63_events(uart,'QUERY_VENDOR_PLAN')
    checks = dict(
        same_parent=base['protected'] and ingress['complete'] and opened['host_paths']['same_member'] and
            ref['generation']==owner['generation']==old['generation'] and owner['crypto']==owner['epoch'] and
            matches(proposal,generation=owner['generation'],epoch=owner['epoch'],acb=owner['acb'],
                    instant=times['instant'],pid=f"{int.from_bytes(raw['config'][4:8],'little'):06x}",irq=0),
        last_preflight=matches(row,generation=owner['generation'],epoch=owner['epoch'],entered_us=pre['entered'],
            observed_us=ref['observed'],sampled_us=pre['sampled'],checks=pre['checks'],reference=ref['sequence'],
            result=-1,irq=0) and ref['role']==1 and ref['sequence']==pre['reference'] and
            ref['observed']==pre['observed'] and pre['result']==-1 and pre['checks']>1,
        past_instant=times['signed_ticks']<0 and not times['within_project_range'],
        no_publication=raw['build']==bytes(12)+bytes.fromhex('ffffffff0000ffff')+bytes(72) and
            not any(raw['retry']) and not opened['ws63_ready'])
    return dict(scope='last preflight only, no first rejection or retirement inferred', confirmed=False,
                original_outcome=base['outcome'], verified_last_failure=all(checks.values()), checks=checks,
                reference=ref, previous_plan=old, last_preflight=pre, projection=times)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial',type=Path)
    parser.add_argument('elf',type=Path)
    parser.add_argument('--failed-preflight',action='store_true')
    args=parser.parse_args()
    result=(failed_preflight if args.failed_preflight else verify)(args.trial,args.elf)
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['confirmed'] else 1)
