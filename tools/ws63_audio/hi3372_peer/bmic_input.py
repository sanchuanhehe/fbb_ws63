"""Check the fixed bmic setter ABI with public byte-position indices only.

Reads pinned program text, an application image and two public state records.
No device access, session material, cipher, data frame or general disassembler
interface. A software table permutation is not proof of engine behaviour.
"""
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import audit_iob_install as io
import ccm_selector as sel
from map_replay import require

ROOT = Path(__file__).resolve().parents[3]
A = ROOT/'artifacts/ws63-audio'
ISA = io.ISA
TOOL = io.SDK/'headset/tools/bin/compiler/bisheng_25_09_1/BiSheng-llvm-15.0.4-riscv-x86-linux-25.09.1/bin/llvm-objdump'


def pinned(path, digest):
    data = path.read_bytes()
    require(io.sha(data)==digest, 'changed '+path.name)
    return data


def decode(pc, data):
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp)/'public.elf'
        file.write_bytes(io.text_elf(data, pc))
        run = subprocess.run([TOOL,'-d','--mattr='+ISA,file],capture_output=True,text=True,check=True)
    seen = bytearray()
    rows = {}
    for line in run.stdout.splitlines():
        if not re.match(r'^\s*[a-f0-9]+: ',line):
            continue
        where,raw,op,*args = line.replace(': ','\t',1).split('\t')
        where = int(where,16)
        require(where==pc+len(seen) and len(args)==1, 'missing or unknown instruction')
        seen.extend(bytes.fromhex(raw))
        rows[where]=(op, args[0].split(', '))
    require(seen==data,'incomplete instruction span')
    return rows


def prepare(rows):
    # Only track the provenance of the parameter byte positions. LH is
    # truncated by the byte stores even when sign-extended by the CPU.
    reg, stack = {}, {}
    for pc,(op,args) in sorted(rows.items()):
        if not 0x54ade <= pc <= 0x54b78:
            continue
        rd,src,*tail=args
        if op=='lh':
            off=int(src.removesuffix('(a0)'))
            require(38<=off<=60 and not off%2,'unmapped public index')
            reg[rd]=(off,off+1)
        elif op=='srli':
            require(tail==['8'] and len(reg[src])==2,'different input shift')
            reg[rd]=reg[src][1:]
        elif op in ('sb','sh'):
            off=int(src.removesuffix('(sp)'))
            width=2 if op=='sh' else 1
            require(len(reg[rd])>=width,'truncated token')
            for i in range(width):
                require(off+i not in stack,'duplicate argument byte')
                stack[off+i]=reg[rd][i]
        else:
            require(op=='lbu' and src in ('58(s1)','59(s1)','60(s1)'), 'unexpected preparation')
            reg.pop(rd,None)
    require(set(stack)==set(range(8,32)) and rows[0x54b88]==('addi',['a2','sp','16'])
            and rows[0x54b94]==('addi',['a2','sp','8']), 'different setter arguments')
    return [stack[i]-38 for i in range(16,32)], [stack[i]-54 for i in range(8,16)]


def placed(rows, indices, offset):
    reg, table = {}, {}
    for _,(op,args) in sorted(rows.items()):
        if op in ('lb','lbu'):
            rd,src=args
            i=int(src.removesuffix('(a1)'))
            require(0<=i<len(indices),'wrong parameter')
            reg[rd]=(indices[i],)
        elif op=='orshf':
            rd,lo,hi,*shift=args
            require(shift==['0','8'] and len(reg[lo])==len(reg[hi])==1, 'unexpected packing')
            reg[rd]=reg[lo]+reg[hi]
        elif op=='sh':
            rd,dest=args
            i=int(dest.removesuffix('(a0)'))-offset
            require(i not in table and i+1 not in table and len(reg[rd])==2,'duplicate store')
            table[i],table[i+1]=reg[rd]
        else:
            require(op in ('lui','lw','muliadd','add','jalr'), 'unexpected setter operation')
            reg.pop(args[0],None)
    require(set(table)==set(range(len(indices))), 'partial setter')
    return [table[i] for i in range(len(indices))]


def packing_witness():
    # Independent ordinary state/reason, separate and combined records.
    path=A/'hi3372-member-events-20261228/observed-3372'
    state=pinned(path/'native-member.bin','b3cdf9408b447294e5e02e5e3941516f4ba9095cedcb547e0d41023a340d8645')
    hci=pinned(path/'native-member-hci.bin','f7a753983df1187637488a188e347fb2661eb57d3978eb7de14decaa16bc2688')
    elf=pinned(A/'hi3372-member-events-sdk-20261228/controlled/application.elf',
               'ca7f32a8456458f6d06ec00d68d58e1ed00645a2975c9cf5c96c5291ad2c16cd')
    pc=0x7005ebec
    require(decode(pc,io.allocated_bytes(elf,pc,4))[pc]==('orshf',['a4','s3','s2','0','8']),
            'different packed-state site')
    a,b=(struct.unpack_from('<I',state,i)[0] for i in (36,52))
    word,=struct.unpack_from('<I',hci,276)
    require((a,b,word)==(2,16,0x1002) and word==a|(b<<8),'state byte order')
    return dict(state=a,reason=b,packed=word)


def audit():
    pinned(TOOL,'ec8fa6653a8fe5e865166a76d9c2cb4f4d8f0b5854b91d189358e549b4d0eecc')
    sub,variant,pin,sym=io.PROFILES['bmic']
    im=io.MappedImage(pinned(io.SDK/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin',pin))
    symbols=pinned(io.SDK/sub/io.ROM_SYMBOLS,sym)
    prep=im.read(0x54ac4,218)
    require(im.file_offset(0x54ac4,218)==0x38004 and
            io.sha(prep)=='ba212c05f7f3d88885d756b0a7cd15a96c3e4c7df179c4cdfc123738004a7a4d' and
            im.read(0x54c68,10).hex()=='4a85d285a13d4a85d285' and
            io.compressed_jump(0x54c6c,im.read(0x54c6c,2),True)==0x54ac4,'wrong child preparation')
    code=io.read_code_windows(pinned(A/sel.BOOT/'session.log',
        '79d754925f36b62157c926ad77a61dfbc53fddd7d49fe31e0cdeba4b6e9cfa52').decode(),'SELECT',sel.SELECT)
    g=sel.fangge_program(code,im,symbols)
    vec=io.code_windows(pinned(A/'hi3372-iob-setter-20261213/session.log',
        '35ebca9118f817a212d2a6691619f5b76900e67e97a6092361cc4f263cef7c64').decode())
    for row,target in enumerate((0x96fda,0x96f32)):
        require(struct.unpack('<I',im.read(0x8a60+24*row+4,4))==(target,) and
                io.compressed_jump(target,vec[target])==0x9712e,'changed vector setter')
    g_input,v_input=prepare(decode(0x54ac4,prep))
    out=placed(decode(g['common'],code[g['common']]),g_input,38)
    vector=placed(decode(0x9712e,vec[0x9712e]),v_input,54)
    require(g_input==list(range(16)) and v_input==vector==list(range(8)) and
            out==g_input[::-1], 'G positions differ')
    app=pinned(A/'build-fangge-media-309-ac2-order-20261228/ws63-audio.elf',
               '306c188903a164ac519adc9278849c67c20f4d076b8875263f54179360b62801')
    flash=pinned(A/'hi3372-ac2-order-install-20261228/readback309/application.bin',
                 '8452e6c9cd112e0b4db530233ee75766baa103bdc4ffc71187f6db0c3aae7321')
    t=sel.ws63_program((A/'rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin').read_bytes(),
                       sel.current_table(app,flash))
    prior=json.loads(pinned(A/'hi3372-dts-public-abi-20261228/result.json',
        'd77bc19d8861977c3a6ccca1094de82d7907d3538075bedc5ee8e7b27da9d89c'))
    require(prior['byte_positions_only']['standalone_setter_ascending_38_53']==out,'different T placement')
    return dict(bmic=pin, public_state=packing_witness(),g_argument_positions=g_input,
                g_table_relative_to_parent=out, g_vector_positions=vector,
                g_stride=g['stride'],t_stride=t['stride'],t_install=io.sha(flash),
                scope='Fixed program byte positions only. No radio engine, MIC or delivery claim.')


if __name__=='__main__':
    print(json.dumps(audit(),indent=2))
