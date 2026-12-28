"""Local, fixed public PHY instructions and derived examples only. No I/O to either endpoint."""
import hashlib, json, re, sys, subprocess
from pathlib import Path
root=Path.cwd()
tool=root/'tools/ws63_audio'
peer=tool/'hi3372_peer'
sys.path[:0]=[str(peer),str(tool)]
import ft2_p0_budget as b
import syncword_reference as ref

need=b.need
def sha(raw):return hashlib.sha256(raw).hexdigest()

def pin():
    original={'syncword_reference.py':'ff5d119e64cd8d30dc0d429435c01afa9e37d41b2eb56e4f9431202e9c4c8784',
        'hi3372_peer/ft2_read.py':'a7afae69fb7493961f0be17b72ab2db6c5ecb02954caff42571f76dfbaaeed96',
        'hi3372_peer/ft2_p0_budget.py':'7e439dd19cc0cc2e287e4ebb5f248754a2c99564bc7c7efdf00662711402fd2f',
        'hi3372_peer/audit_controller_open.py':'4f8483bdf4e6d9b7fcf6db3adca64dede7448d7955bfe46ca1c20f17e7849809'}
    for file,digest in original.items():b.read(tool/file,digest)
    return original

def standard():
    pdf,=(Path.home()/'Documents/opensparklink/sparklink-standards/10_接入层').glob('T-XS-10002-2025_V2.2.0*.pdf')
    digest=sha(pdf.read_bytes())
    need(digest=='2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7','T/XS 10002')
    anchors={12:'0x7DE7585C6D226540',13:'0o17323260404441',23:'64位同步序列'}
    for printed,term in anchors.items():
        num=str(printed+6)
        page=subprocess.check_output(['pdftotext','-layout','-f',num,'-l',num,str(pdf),'-']).decode()
        need(term in page and page.strip().splitlines()[-1].strip()==str(printed),num)
    return dict(sha256=digest,printed=list(anchors),pdf_offset=6)

def fixed():
    need(b.BMIC=='79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36','release')
    img=b.ctrl.MappedImage(b.read(b.SDK/'interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin',b.BMIC))
    tag='68053cbbd88e90edf6d67d9c36ef98e5c6cd1ffa1bf8623a62f92c694ef903fb'
    syms=b.read(b.SDK/b.ctrl.ROM_SYMBOLS,tag)
    need(b',evt_task_gle_generate_access_addr=0x000aec90' in syms and
         b',__wrap_evt_task_gle_frame_type_convert=0x00003888' in syms,'symbols')
    need(not any(s['type']==3 and s['start']<=0xaec90<s['end'] for s in img.segments),'unmapped ROM required')
    path=b.A/'hi3372-llcp-rx-dispatch-20261206-r1/controller-mapped.asm'
    asm=b.read(path,b.DUMP).decode()
    spans=((0x3dc64,0x3dc86),(0x3dcf8,0x3ddc8),(0x3ddc8,0x3deaa),(0x3deac,0x3deb8),
           (0x3df62,0x3dfc6),(0x3e18e,0x3e198),(0x3f28e,0x3f2a6),(0x35fe8,0x36016),
           (0x590ca,0x59108),(0x58d5c,0x58d60),(0x36290,0x362a6),(0x54ea6,0x54eea),
           (0x55044,0x55056),(0x3e962,0x3e96c),(0x3e9ce,0x3e9d8),(0x3e45c,0x3e47c),(0x3e4e2,0x3e4f2))
    intervals={}
    for lo,hi in spans:
        raw=img.read(lo,hi-lo)
        intervals[f'{lo:x}..{hi:x}']=dict(instructions=b.matched(asm,lo,raw),sha256=sha(raw))
    def jump(pc,link=1):
        code=img.read(pc,4)
        if code[0]&3==3:return b.ctrl.jump_target(pc,int.from_bytes(code,'little'),link)
        need(link in (0,1),'C.J/C.JAL')
        return b.compressed_jump(pc,code[:2],bool(link))
    for pc,link,dst in ((0x3e190,1,0x3ddc8),(0x3dea8,0,0x3dcf8),(0x3dfc4,1,0x3dcf8),
                        (0x3dd2a,1,0x3dc64),(0x3dd6e,1,0x3dc64),(0x3dc64,5,0x3f28e),
                        (0x3dd58,1,0xaec90),(0x3dda8,1,0xaec90),(0x3ddf2,1,0x3deac),
                        (0x3ddfa,1,0x3deac),(0x3deac,0,0x3888),(0x3888,0,0x35fe8),
                        (0x590fa,1,0x58d5c),(0x59106,1,0x58d5c),(0x58d5c,0,0x36290),
                        (0x55048,1,0x54ea6),(0x55052,1,0x3e962),(0x3e9d6,1,0x3e45c)):
        need(jump(pc,link)==dst,hex(pc))
    need(img.read(0x72bd0,1)==bytes([2]),'frame1 lookup result')
    need([img.read(pc,4)[-1] for pc in (0x3dd1c,0x3f298)]==[228]*2,'SED stride')
    need(img.read(0x3ddac,26).hex()=='0b6081012313a40c41812311b40c2314a40c13d505012312a40c','stores')
    # RV32 S-form sh rs2, imm(s0). A0 parts are word0. A1 parts are word1.
    def sh(pc,reg):
        w=int.from_bytes(img.read(pc,4),'little')
        need(w&0x1fff07f==0x23+(reg<<20)+(8<<15)+(1<<12),'SH register')
        return ((w>>25)<<5)|((w>>7)&31)
    offsets=[sh(0x3ddb0,10),sh(0x3ddba,10),sh(0x3ddb6,11),sh(0x3ddc2,10)]
    need(offsets==[198,200,194,196],'FT2 order')
    shape=b.ctrl.inspect_bmic_vendor_event_contract(img)['sed_layout']
    need(shape==dict(base=0x59810000,bank_offset_word=0x92c,stride=228,cleared_bytes=226),'stride')
    # These are fixed conditions of the existing G install_owner check, not a fresh observation.
    child=shape['base']+0x3778+2*shape['stride']
    need(child==0x59813940 and max(offsets)+2<=shape['cleared_bytes'],'fixed owner')
    return dict(bmic=b.BMIC,rom_sym=tag,asm=b.DUMP,intervals=intervals,
        instructions=sum(x['instructions'] for x in intervals.values()),rom_body_verified=False,
        selector_byte_offsets_masks={'192':'0x0c00','134':'0x6000'},ft1_target=0,ft2_target=2,
        conditional_child=hex(child),sed_byte_order=offsets,sed_halfword_order=[i//2 for i in offsets],
        conditional_addresses=[hex(child+i) for i in offsets])

def demos():
    path=root/'src/application/ws63/ws63_audio/tests/test_iob_syncword.c'
    digest='c915a51ab442809270c422c7d8f3f27b570e8c3c3a6ad6275814dbf2acbdefe5'
    text=b.read(path,digest).decode().split('cases[][4]=')[1].split('};')[0]
    vectors=[[int(y,0) for y in x.split(',')] for x in re.findall(r'\{([^{}]+)\}',text)]
    need(len(vectors)==5,'local reference')
    cases=[]
    for pid,ft1,lo,hi in vectors:
        w=ref.encode(pid,1)
        need(w==hi<<32|lo and ft1==ref.encode(pid,0) and w>>63==0 and ref.valid(w,1)==(pid!=0xffffff),'public sample')
        halves=[w>>(16*i)&0xffff for i in range(4)]
        backing={f'+{k}':hex(v) for k,v in sorted(zip([198,200,194,196],halves))}
        cases.append(dict(pid=hex(pid),expected=hex(w),g_sed=backing,
            ref_word_order=[hex(h) for h in halves],in_p0_pid_domain=0<pid<0xffffff))
    gates=[]
    for tx in range(4):
        for rx in range(4):
            fields=b.ft2_read.masked_sed({92:0,114:0,134:rx<<13,192:tx<<10})
            need(fields['frame_fields']==[tx,rx],'masked fields')
            gates.append(dict(tx=tx,rx=rx,writes_ft1=0 in (tx,rx),writes_ft2=2 in (tx,rx),
                              p0_duplex_selector=(tx,rx)==(2,2)))
    return dict(file_hash=digest,scope='Derived public vectors, no RF or real samples',cases=cases,gates=gates)

if __name__=='__main__':
    print(json.dumps(dict(tools=pin(),standard=standard(),fixed=fixed(),examples=demos()),indent=2))
