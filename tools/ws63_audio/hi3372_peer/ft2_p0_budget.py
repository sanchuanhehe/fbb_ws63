"""Offline, public FT2 budget for one *fresh* FangGe G group, 2 MHz, MCS6.

review() checks archived ROM bytes, mapped bmic, the archived C airtime
measurements and existing independent standard arithmetic. compare_b0() is
only for a full B0 already bound externally to the intended member/boot.
No peer sample, schedule, release or RF result is implied by review().
"""
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import sys

ROOT=Path.cwd()
TOOLS=ROOT/'tools/ws63_audio'
PEER=TOOLS/'hi3372_peer'
sys.path[:0]=[str(PEER),str(TOOLS)]
import audit_airtime as air
import audit_controller_open as ctrl
from audit_iob_install import compressed_jump
from audit_radio_reference import text_elf
import ft2_read

A=ROOT/'artifacts/ws63-audio'
CODE=A/'hi3372-ft2-phy-code-20261228'
HOST=A/'hi3372-ft2-phy-host-20261228'
CORE=ROOT/'src/application/ws63/ws63_audio/core'
AIR=A/'psk2-independent-20261104-r2'
SDK=ROOT.parent/'hi3372/headset'
BMIC='79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36'
PLAN='851c971a9fda4d7f3e8095b0018ef7d5ff313abb0802aa6d61bd28afd8f529e7'
RESULT='1ce1222a78caa0f1e61646db53c562b80584d2b12fa444e429353424330024c9'
DUMP='18039bb74b3f520c867063ffccf63a891df66cc88678be0a65db7571e6396ac7'
AIR_RECORD='749c9809a07c8315ac17c1dff9dc10ad0ec775538e62114ec5a2f51d981da392'
ROM_ASM={0xaed4e:'f4badfb456331dcbfface7c51de3f8b254a3b35defe6d9ff22d5b2141a869ba8',
         0xaede0:'4a7666b3823d3123b715597ed6debd5ac06f6069b067388aea23fe3ab133a687'}
CALLS=((0x526c2,0xaed4e,32,'phy_convert'),(0x526ce,0xaed6e,46,'pilot_ratio_convert'),
       (0x526d8,0xaed9c,14,'tx_rate_convert_by_mcs'),(0x526e2,0xaedaa,16,'tx_polar_r_convert_by_mcs'),
       (0x526f6,0xaede0,132,'get_time'))
# Only the selected public G control/length paths. End addresses are exclusive.
SPANS=((0x35fe8,0x36016),(0x4952c,0x4954e),(0x52538,0x52590),
       (0x52602,0x52648),(0x5265c,0x526fc),(0x526fc,0x52786),(0x528f0,0x529ba),
       (0x52a00,0x52ada),(0x52adc,0x52b86),(0x52c0c,0x52c1e),
       (0x54892,0x548b2),(0x6f080,0x6f092),(0x5909a,0x590f6),
       (0x5916a,0x59280),(0x592a8,0x592ec))
NO=dict(executed_member_path_proven=False,rf_proven=False,actual_mcs_proven=False,
        installation_proven=False,may_start=False)


def need(ok,why):
    if not ok:raise ValueError(why)


def read(p,digest=None):
    need(p.is_file() and p.resolve()==p.absolute(),str(p))
    raw=p.read_bytes()
    need(digest is None or hashlib.sha256(raw).hexdigest()==digest,'changed '+p.name)
    return raw


def matched(text,pc,raw):
    """All instruction bytes and PCs must cover the requested extent exactly."""
    start=text.index(f'   {pc:x}: ')
    used=0
    n=0
    for line in text[start:start+len(raw)*100].splitlines():
        m=re.fullmatch(r'\s*([0-9a-f]+): ((?:[0-9a-f]{2} ){1,4})\s*\t.*',line)
        need(m and int(m[1],16)==pc+used,'instruction address')
        ins=bytes.fromhex(m[2])
        need(len(ins) in (2,4) and raw[used:used+len(ins)]==ins,'instruction bytes')
        used+=len(ins)
        n+=1
        if used==len(raw):return n
    raise ValueError('short listing')


def rom():
    p=read(CODE/'plan.json',PLAN)
    spec=json.loads(p)
    need(p==read(HOST/'plan.json') and spec['controller']==BMIC and
         spec['code_windows']==[[0xaed4e,108],[0xaede0,132]] and
         not any(spec[k] for k in ('ws63_operations','rf','media','flash','retries')),'boot scope')
    result=read(CODE/'result.json',RESULT)
    rec=json.loads(result)
    # receipt.json has two operator lines before the recorded JSON.
    wrapper=read(HOST/'receipt.json','7f3f382fe16644df3edf7024a1ef7358eb381f5498446e16a47c66050d0d6973')
    need(wrapper.split(b'\n',2)[-1]==result and rec['no_peer'] is True,'boot receipt')
    for sub in (CODE,CODE/'before',CODE/'after'):
        need(json.loads(read(sub/'exit.json'))=={'exit':0},'boot exit')
    for kind,r in zip(('before','after'),rec['snapshots'],strict=True):
        need(r['verified'] is True and r['count']==50 and r['stage']==kind,'snapshot metadata')
        read(CODE/kind/'records.log',r['log'])
    log=read(CODE/'boot.log',rec['log']).decode()
    labels=('PHY_RESET=confirmed','PHY_CODE_OK','OFFSET_TRACE cleanup=running','shutdown command invoked')
    need(all(log.splitlines().count(k)==1 for k in labels) and 'Error:' not in log and
         re.findall(r'(?m)serial=(\S+)',log)==[spec['serial']] and
         re.findall(r'(?m)^PHY_(BEFORE|AFTER)=DMSTATUS \S+ authenticated 1 allrunning 1 allhalted 0',log)
         ==['BEFORE','AFTER'],'probe or recovery')
    rows=re.findall(r'(?m)^PHY_CODE=(0x[0-9a-f]+),([0-9a-f]+)$',log)
    code={}
    for (pc,size),(name,blob) in zip(spec['code_windows'],rows,strict=True):
        b=read(CODE/(name+'.bin'),rec['code'][name])
        need(name==hex(pc) and len(b)==size and b.hex()==blob,'ROM record')
        need(read(HOST/(name+'.elf'))==text_elf(b,pc),'host ELF identity')
        matched(read(HOST/(name+'.asm'),ROM_ASM[pc]).decode(),pc,b)
        code[pc]=b
    return code,rec['code']


def tables(code):
    raw=read(SDK/'interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin',BMIC)
    img=ctrl.MappedImage(raw)
    symbols=read(SDK/ctrl.ROM_SYMBOLS,ctrl.PROFILES['bmic'][3]).decode()
    sym={int(a,16):name for name,a in re.findall(r'^-Wl,--defsym,(\w+)=(0x\w+)$',symbols,re.M)}
    def target(pc,link=1):
        b=img.read(pc,4)
        return ctrl.jump_target(pc,int.from_bytes(b,'little'),link) if b[0]&3==3 else compressed_jump(pc,b[:2],bool(link))
    for pc,entry,length,name in CALLS:
        need(target(pc)==entry and sym[entry]=='evt_task_gle_'+name and
             min(k for k in sym if k>entry)==entry+length and
             not any(s['type']==3 and s['start']<entry+length and entry<s['end'] for s in img.segments),
             'unmapped ROM helper or wrong call')
    need((target(0x526ee),target(0x523b8,0),target(0x3888,0))==(0x523b8,0x3888,0x35fe8)
         and img.read(0x72bd0,1)==b'\x02','FT2 selector')
    need(sym[target(0x548ae)]=='memset_s' and sym[target(0x54896)]=='__wrap_dts_malloc' and
         (target(0x52b2c),target(0x6f08e),target(0x52b58),target(0x52b82))==
         (0x6f080,0x5484c,0x529c4,0x528f0),'new member/setup flow')
    need(sym[target(0x592b6)]=='fsm_msg_alloc' and sym[target(0x592c4)]=='memset_s',
         'B0 allocation or cleared padding')
    header=ctrl.inspect_bmic_header_length(img)
    packet=ctrl.inspect_bmic_vendor_precursor(img,0xd70e0)
    radio=ctrl.inspect_bmic_vendor_radio(img)
    need(header['action']['argument']==0 and header['byte_address']==0x10c01 and
         packet['b0_constructor']==target(0x592ce)==0x5909a and
         packet['b0_length_base']+packet['b0_member_stride']==60 and
         radio['b0_slot']['start_bits']==[452,464] and radio['b0_phy']['common_first_guard_us']==125,
         '2811 or B0 contract')
    asm=read(A/'hi3372-llcp-rx-dispatch-20261206-r1/controller-mapped.asm',DUMP).decode()
    count=sum(matched(asm,pc,img.read(pc,end-pc)) for pc,end in SPANS)
    # Compressed lui 1 and signed addi in both MCS lookups and the timing lookup.
    def table_address(pc):
        start=0xaede0 if pc>=0xaede0 else 0xaed4e
        b=code[start][pc-start:pc-start+6]
        need(b[:2]==(b'\x85\x67' if pc==0xaee30 else b'\x85\x65'),'coefficient base')
        return 4096+(int.from_bytes(b[2:],'little',signed=True)>>20)
    m=table_address(0xaed9c)
    j=table_address(0xaee30)
    need(m==table_address(0xaedaa)==0xab8 and j==0xacb,'coefficient addresses')
    # 0xaed82 handles input direction zero. Select the actual little-endian
    # byte of the immediate at 0xaed88/8c, only for public pilot codes 0 or 2.
    a,b=(int.from_bytes(code[0xaed4e][k:k+4],'little') for k in (0x3a,0x3e))
    pilots=(a&~4095)+(b>>20)
    mc=img.read(m+6,1)[0]
    rate,polar=mc&3,mc>>2&7
    factors=img.read(j,4)
    mult=img.read(j+4+polar,1)[0]
    need((pilots,mc,rate,polar,mult,factors.hex())==(0x30102,0x1a,2,6,40,'10121411'),
         'MCS6 or pilot tables')
    return dict(instructions=count,mcs_byte=mc,rate=rate,polar_index=polar,polar_factor=mult,
                pilot_lookup=pilots,pilot_factors=list(factors))


def standard_rows():
    """Take the actual retained C rows; do not replace the Polar segmenter."""
    report=json.loads(read(AIR/'result.json',AIR_RECORD))
    need(report['pass'] is True and report['complete'] is True and report['exit']==0 and
         not report['mismatches'] and report['standard']['sha256']==air.STANDARD_SHA256,'airtime audit')
    read(TOOLS/'audit_airtime.py',report['outputs']['audit_airtime.py'])
    for name in ('audio_iob_airtime.h','audio_iob_airtime.c'):
        archived=A/'host-psk2-airtime-20261104-r2/source/core'/name
        suffix='/'+str(archived.relative_to(ROOT))
        pinned=[v for k,v in report['inputs'].items() if k.endswith(suffix)]
        need(len(pinned)==1 and read(archived,pinned[0])==read(CORE/name),'changed C airtime')
    read(CORE/'audio_iob_budget.c','fe640426c182be281e8b536a0a9d658e9ef6ccef5a66eb98a6f0bfb172911140')
    raw=read(AIR/'c-records.csv.gz',report['outputs']['c-records.csv.gz'])
    rows={}
    wanted={(size,pilot) for size in (324,330,331) for pilot in (0,2)}
    prefixes=tuple(f'{size},0,6,{p},1,'.encode() for size,p in wanted)
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
        for line in f:
            if not line.startswith(prefixes):continue
            row=tuple(map(int,line.split(b',')))
            key=row[0],row[3]
            need(key not in rows and row[5:]==air.expected(row),'C/independent mismatch')
            rows[key]=dict(storage_bytes=row[0],blocks=list(row[5:10]),coded_bits=row[10],
                data_symbols=row[11],control_pilots=row[12],data_pilots=row[13],total_symbols=row[14],
                quarter_us=row[15],rounded_us=row[16],required_ticks=(row[16]+125+124)//125)
    need(rows.keys()==wanted,'missing C rows')
    return rows


def direction(profile,t,rows,i):
    # bmic 5265c: selected direction 0 or 1, fresh 2811 setup, H=0,
    # nonzero MaxPDU plus four protected bytes. 0xaede0 uses selector 0
    # (three CRC bytes). Value at +114/+115 is required *before* 529b0.
    frame,bw,mcs,pilot=(profile[k+i] for k in (26,28,30,32))
    pdu=int.from_bytes(profile[22+2*i:24+2*i],'little')
    need((frame,bw,mcs,pdu)==(1,1,6,327) and pilot in (0,2),'fixed DLI row')
    native_pilot=(t['pilot_lookup']>>(8*pilot))&255
    multiplier=t['pilot_factors'][native_pilot]
    # 0xaee30..0xaee62. Preserve each integer floor and the 16-bit truncation.
    n=(pdu+4)+(4-1)  # protected MaxPDU, then CRC24
    a=(n*multiplier)>>4
    b=(a*t['polar_factor']//30)&0xffff
    symbols=8*b//max(1,t['rate'])
    us=((symbols+76)//(bw+1)+2)&0xffff
    ticks=(us+125+124)//125
    standard=rows[pdu+4,pilot]
    return dict(native_frame=2,native_bandwidth=1,native_pilot=native_pilot,pilot_factor=multiplier,
                input_with_crc_bytes=n,after_pilot_floor=a,after_polar_floor=b,integer_symbols=symbols,
                controller_us=us,ticks=ticks,residual_us=ticks*125-us,
                required_ticks=standard['required_ticks'],
                raw_margin_quarter_us=4*(ticks*125-125)-standard['quarter_us'],
                rounded_margin_us=ticks*125-125-standard['rounded_us'],
                covers_standard_upper_bound=ticks>=standard['required_ticks'])


def branches(pilot,t,rows):
    p=ft2_read.profile(pilot)
    need(len(p)==36 and p[:22]==bytes.fromhex('08001027001027000101280000010001000140014001')
         and p[32:]==bytes((pilot,pilot,1,1)),'unexpected group contract')
    directions=[direction(p,t,rows,i) for i in (0,1)]
    first,second=directions
    need(first==second,'not the symmetric group')
    # 52602 sums independently rounded directions. 52918..52972 uses
    # the first slot and the remaining interval for the second allocation.
    interval=sum(r['ticks'] for r in directions)*125
    slots=[first['ticks'],interval//125-first['ticks']]
    rem=[ticks*125-r['controller_us'] for ticks,r in zip(slots,directions)]
    need(all(125<=r<250 for r in rem),'residual outside duration rounding')
    six=b''.join(v.to_bytes(2,'little') for v in (interval,*rem))
    # 591d2..591fe packs the two control codes, not their native ROM indices.
    phy=bytes((p[26]|p[27]<<4,p[28]|p[29]<<2|p[32]<<4|p[33]<<6))
    full=all(x['covers_standard_upper_bound'] for x in directions)
    return dict(control_pilot=pilot,ratio=4<<pilot,first=first,second=second,
                standard=[rows[n,pilot] for n in (324,330,331)],
                predicted_b0=dict(interval_us=interval,slots=slots,residual_us=rem,
                                  bytes_35_40=six.hex(),bytes_48_49=phy.hex()),
                standard_bound_fits=full,
                decision='budget_only_await_peer_observation' if full else 'reject_short_controller_slot')


def review():
    """Re-read all pinned evidence on every review; no device import or command."""
    code,receipts=rom()
    mapped=tables(code)
    rows=standard_rows()
    cases={f'p{p}':branches(p,mapped,rows) for p in (0,2)}
    need(cases['p0']['standard_bound_fits'] and not cases['p2']['standard_bound_fits'],'budget boundary')
    return dict(**NO,rom_byte_witnesses=receipts,signed_bmic=BMIC,controller_tables=mapped,
        physical_profile=dict(frame_type=2,bandwidth_mhz=2,mcs=6,modulation='QPSK',polar='3/4',
                              sdu_bytes=320,period_us=10000,max_pdu=327,protected_bytes=4,crc_bits=24,
                              flush_groups=1,events=1,new_packets=1),
        provenance=dict(boot_plan=PLAN,boot_receipt=RESULT,c_oracle=AIR_RECORD,
                        standard_sha256=air.STANDARD_SHA256,bmic_listing=DUMP),
        conditions=['fresh allocated and cleared member, label zero, one member',
                    'symmetric 0x2811 parameters, H=0 at configuration, CRC24 selectors zero',
                    'mapped lookup tables unchanged, normal 0x280f B0 construction'],
        pending=['actual same-parent B0/B2 and control 0x61/0x62',
                 'actual per-direction PHY, MCS, pilots, scheduler and protected traffic'],
        **cases)


def compare_b0(raw,*,pilot=0):
    """Compare only public schedule fields. Caller owns parent/B2 binding,
    PID/CRC checks, actual MCS, admission, installation and recovery."""
    observed=ft2_read.budget(raw,pilot=pilot)
    case=review()[f'p{pilot}']
    expected=case['predicted_b0']
    packed=int.from_bytes(raw[50:60],'little')
    checks=dict(shape=observed['phy_fields_match'],head=raw[8]==0x24,
                selectors_and_label=raw[31:35]==bytes((0,0,1,0)),
                slot_padding=(packed>>61&7)==0 and (packed>>73)==0,
                interval_and_residuals=raw[35:41].hex()==expected['bytes_35_40'],
                member_and_group=observed['member_us']==observed['group_us']==expected['interval_us'],
                phy=raw[48:50].hex()==expected['bytes_48_49'],slots=observed['slots']==expected['slots'],
                capacity=observed['capacity_time_us']==[case[k]['controller_us'] for k in ('first','second')])
    predicted=all(checks.values())
    return dict(**NO,control_pilot=pilot,observed=observed,checks=checks,prediction_match=predicted,
                predicted_slots_cover_standard=case['standard_bound_fits'],
                p0_schedule_fields_only=pilot==0 and predicted and case['standard_bound_fits'],
                external_identity_required=True)


if __name__=='__main__':
    print(json.dumps(review(),sort_keys=True,indent=2))
