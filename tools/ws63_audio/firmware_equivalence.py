#!/usr/bin/env python3
"""Read-only image equivalence, not new source-path or hardware acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

FILES=('ws63-audio.bin','ws63-audio-sign.bin','ws63-audio-app.fwpkg')


def _slice(data,offset,size):
    if offset<0 or size<0 or offset>len(data) or size>len(data)-offset:
        raise ValueError('ELF range outside file')
    return data[offset:offset+size]


def elf_image(data):
    """Canonical ELF32 little-endian RV execution metadata and allocated bytes.

    Include NOBITS address/size/flags and PT_LOAD memory sizes, not merely the
    flash binary. Exclude debug/symbol sections and irrelevant file offsets.
    Extended numbering/unknown ELF encodings are rejected, never assumed equal.
    """
    h=struct.unpack('<16sHHIIIIIHHHHHH',_slice(data,0,52))
    ident,kind,machine,version,entry,phoff,shoff,flags,hs,ps,pn,ss,sn,strings=h
    if (ident[:7]!=b'\x7fELF\x01\x01\x01' or kind!=2 or machine!=243 or version!=1 or
            hs!=52 or ps!=32 or ss!=40 or not pn or not sn or not 0<strings<sn or pn==65535):
        raise ValueError('unsupported ELF32 RISC-V image')
    _slice(data,phoff,pn*ps);_slice(data,shoff,sn*ss)
    headers=[struct.unpack('<10I',_slice(data,shoff+i*ss,ss)) for i in range(sn)]
    shstr=headers[strings]
    if shstr[1]!=3:raise ValueError('missing section string table')
    names=_slice(data,shstr[4],shstr[5]);sections=[]
    digest=lambda x:hashlib.sha256(x).hexdigest()
    for name,t,f,address,offset,size,link,info,align,entsize in headers:
        if not f&2:continue
        end=names.find(b'\0',name)
        if name>=len(names) or end<0:raise ValueError('invalid section name')
        payload=None if t==8 else digest(_slice(data,offset,size))
        sections.append(dict(name=names[name:end].decode('ascii'),type=t,flags=f,address=address,
                             size=size,alignment=align,entry_size=entsize,sha256=payload))
    loads=[]
    for i in range(pn):
        t,offset,virtual,physical,size,memory,f,align=struct.unpack('<8I',_slice(data,phoff+i*ps,ps))
        if t!=1:continue
        if size>memory:raise ValueError('load file size exceeds memory size')
        loads.append(dict(virtual=virtual,physical=physical,file_size=size,memory_size=memory,
                          flags=f,alignment=align,sha256=digest(_slice(data,offset,size))))
    if not sections or not loads:raise ValueError('missing allocated image')
    return dict(entry=entry,flags=flags,osabi=ident[7],abi_version=ident[8],
                sections=sections,loads=loads)


def allocated_bytes(data,address,size):
    """One uniquely file-backed RV32 allocated range, never debug/NOBITS data.

    This describes the saved ELF, not the device's current writable contents.
    Reuse the strict image validator before examining section file offsets.
    """
    elf_image(data)
    if (type(address) is not int or type(size) is not int or address<0 or
            size<=0 or address+size>2**32):
        raise ValueError('invalid allocated ELF range')
    shoff=struct.unpack_from('<I',data,32)[0]
    stride,count=struct.unpack_from('<HH',data,46)
    found=[]
    for i in range(count):
        _,kind,flags,start,offset,length,*_=struct.unpack_from('<10I',data,shoff+i*stride)
        if kind==1 and flags&2 and start<=address and address+size<=start+length:
            found.append(_slice(data,offset+address-start,size))
    if len(found)!=1:raise ValueError('allocated range not uniquely file-backed')
    return found[0]


def compare(before,after):
    before,after=Path(before),Path(after);checks={};inputs={}
    for name in (*FILES,'ws63-audio.elf'):
        a,b=(before/name).read_bytes(),(after/name).read_bytes()
        inputs[name]=dict(before_sha256=hashlib.sha256(a).hexdigest(),after_sha256=hashlib.sha256(b).hexdigest())
        if name.endswith('.elf'):
            images=[elf_image(a),elf_image(b)];checks['allocated_ELF_and_loads']=images[0]==images[1]
            checks['ELF_allocated_sections']=images[0]['sections']==images[1]['sections']
            layouts=[{**v,'loads':[{k:w for k,w in load.items() if k!='sha256'} for load in v['loads']]} for v in images]
            checks['ELF_execution_layout']=layouts[0]==layouts[1]
            checks['ELF_load_bytes']=[p['sha256'] for p in images[0]['loads']]==[p['sha256'] for p in images[1]['loads']]
        else:checks[name]=a==b
    return dict(scope='exact flash/sign/package and allocated ELF/load equivalence only; no source-path coverage, protocol or hardware acceptance',
                before=str(before),after=str(after),checks=checks,inputs=inputs,
                allocated_images=images,equivalent=all(checks.values()),hardware_execution=False,full_acceptance=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('before',type=Path);p.add_argument('after',type=Path);a=p.parse_args()
    try:r=compare(a.before,a.after)
    except (OSError,ValueError,struct.error,UnicodeError) as error:p.error(str(error))
    print(json.dumps(r,indent=2));return 0 if r['equivalent'] else 1


if __name__=='__main__':raise SystemExit(main())
