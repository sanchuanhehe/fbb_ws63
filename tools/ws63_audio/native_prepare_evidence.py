"""Actual ELF placement/copy bytes only, not execution time or PCM acceptance."""
import hashlib
from pathlib import Path
import re
import struct

FUNCTIONS=('evt_task_gle_iob_start_cbk','period_install','period_programmed',
    'period_identity','period_fields','period_view_fields','install_publication_guard',
    'parent_guard','ws63_native_llcp_event_map','ws63_native_llcp_event_time',
    'reference_locked_at','reference_locked')
REQUIRED=frozenset(FUNCTIONS[:-2])
SUBMIT_FUNCTIONS=('ws63_service_timing_submit','publish_periodic',
    'ws63_service_timing_submit_periodic','ws63_service_timing_submit_periodic_cutover',
    'publish_body_sdu','audio_iob_collect_at_origin','audio_iob_collect_assign_received_origin',
    'audio_iob_collect_at_cutover','audio_iob_collect_assign_received_cutover')


def placement(layout,enabled,submit=False,*,opening_reuse=False):
    if type(enabled) is not bool:raise ValueError('explicit placement bool required')
    if type(submit) is not bool or submit and not enabled:raise ValueError('submit placement requires explicit prepare baseline')
    if type(opening_reuse) is not bool or opening_reuse and not submit:
        raise ValueError('opening reuse placement requires submit placement')
    submit_functions=SUBMIT_FUNCTIONS
    if opening_reuse:
        submit_functions=tuple(name for name in submit_functions if name!='audio_iob_collect_at_cutover')
        submit_functions+=('audio_iob_collect_project_origin','collect_at_cutover')
    result=[];absent=[]
    shared=('event_time_locked',) if any(f['name']=='event_time_locked' for f in layout['functions']) else ()
    for name in FUNCTIONS+shared+(submit_functions if submit else ()):
        found=[f for f in layout['functions'] if f['name']==name or re.fullmatch(re.escape(name)+r'\.(?:isra|constprop|part)\.\d+',f['name'])]
        if not found and name in FUNCTIONS and name not in REQUIRED:absent.append(name);continue
        if len(found)!=1 or not found[0]['size']:raise ValueError('one sized prepare FUNC required: '+name)
        f=found[0]
        sec=[s for s in layout['sections'] if s['address']<=f['address'] and
            f['address']+f['size']<=s['address']+s['size'] and 'A' in s['flags'] and 'X' in s['flags']]
        expected='.text_sram' if enabled else '.plat_text_flash'
        if len(sec)!=1 or sec[0]['name']!=expected:raise ValueError('wrong prepare section: '+name)
        lo,hi=(0xa00000,0xa85f00) if enabled else (0x230000,0x470000)
        if not lo<=f['address']<f['address']+f['size']<=hi:raise ValueError('prepare FUNC outside physical region')
        result.append(dict(**f,section=sec[0]['name']))
    return dict(**({'pcm_submit_sram_version':1} if submit else {}),version=1,selected=enabled,functions=result,optional_not_separate=absent,
        selected_function_bytes=sum(f['size'] for f in result),
        scope='sized ELF FUNC placement only; absent optional functions are not separately proven,not latency/RAM peak/hardware/PCM acceptance',full_acceptance=False)


def section_bytes(data,section):
    if data[:6]!=b'\x7fELF\x01\x01' or len(data)<52:raise ValueError('ELF32 little endian required')
    off=struct.unpack_from('<I',data,32)[0];stride,count=struct.unpack_from('<HH',data,46)
    index=int(section['index'])
    if stride<40 or not 0<=index<count or off+stride*count>len(data):raise ValueError('ELF section table bounds')
    _,kind,flags,addr,start,size,_,_,_,_=struct.unpack_from('<10I',data,off+index*stride)
    if kind!=1 or flags&6!=6 or addr!=section['address'] or size!=section['size'] or start+size>len(data):
        raise ValueError('ELF section data mismatch')
    return data[start:start+size]


def linked_placement(build,enabled,submit=False,*,opening_reuse=False):
    from kernel_context_evidence import image_layout
    build=Path(build);layout=image_layout(build);result=placement(layout,enabled,submit,opening_reuse=opening_reuse)
    if enabled:
        sec=next(s for s in layout['sections'] if s['name']=='.text_sram')
        nm=(build/'symbols.txt').read_text()
        def symbol(name):
            found=re.findall(r'^([0-9a-f]+)(?: [0-9a-f]+)? [A-Za-z?] '+re.escape(name)+r'$',nm,re.M)
            if len(found)!=1:raise ValueError('one layout symbol required: '+name)
            return int(found[0],16)
        begin,end,load,heap,arena=map(symbol,('__sram_text_begin__','__sram_text_end__','__sram_text_load__','__heap_start','g_intheap_size'))
        if begin!=sec['address'] or end!=begin+sec['size'] or end>heap or heap+arena!=0xa85f00 or not 0x230000<=load<load+sec['size']<=0x470000:
            raise ValueError('existing SRAM load/heap layout mismatch')
        raw=section_bytes((build/'ws63-audio.elf').read_bytes(),sec)
        (build/'native-prepare-code.bin').write_bytes(raw)
        chunks=[]
        for f in result['functions']:
            at=f['address']-begin;chunks.append(dict(name=f['name'],address=f['address'],size=f['size'],
                sha256=hashlib.sha256(raw[at:at+f['size']]).hexdigest()))
        result.update(SRAM_code=dict(address=begin,size=len(raw),load_address=load,
            sha256=hashlib.sha256(raw).hexdigest()),runtime_chunks=chunks,
            heap_arena_address=heap,heap_arena_bytes=arena,
            checks=dict(actual_existing_SRAM_section=True,load_and_copy_bounds=True,code_before_heap=True))
    return result


def runtime_compare(section,functions,expected,actual):
    checks={};details=[];complete=len(actual)==len(expected)==section['size']
    for f in functions:
        at=f['address']-section['address'];size=f['size']
        valid=0<=at<at+size<=len(expected)
        ok=complete and valid and expected[at:at+size]==actual[at:at+size]
        checks[f['name']]=bool(ok);details.append(dict(name=f['name'],address=f['address'],size=size,match=bool(ok)))
    return dict(pass_=complete and bool(checks) and all(checks.values()),complete=complete,checks=checks,functions=details,
        actual_sha256=hashlib.sha256(actual).hexdigest(),
        scope='selected actual ELF function bytes only; input origin/CPU state/Flash identity/latency/PCM acceptance are separate',full_acceptance=False)


def verify_runtime(build,dump):
    import json
    from kernel_context_evidence import image_layout
    build=Path(build);manifest=json.loads((build/'manifest.json').read_text())
    if type(manifest.get('native_prepare_sram_version')) is not int or manifest['native_prepare_sram_version']!=1:
        raise ValueError('explicit SRAM candidate manifest required')
    submit=manifest.get('pcm_submit_sram_version',0)
    if type(submit) is not int or submit not in (0,1):raise ValueError('typed submit SRAM revision0/1 required')
    layout=image_layout(build);proof=placement(layout,True,bool(submit))
    sec=next(s for s in layout['sections'] if s['name']=='.text_sram')
    expected=section_bytes((build/'ws63-audio.elf').read_bytes(),sec)
    result=runtime_compare(sec,proof['functions'],expected,Path(dump).read_bytes());result['pass']=result.pop('pass_')
    result.update(ELF_sha256=layout['elf_sha256'],dump=str(Path(dump)),selected_function_bytes=proof['selected_function_bytes'])
    return result


if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('build',type=Path);p.add_argument('dump',type=Path)
    a=p.parse_args()
    try:result=verify_runtime(a.build,a.dump)
    except (OSError,ValueError) as error:result=dict(**{'pass':False},error=str(error),full_acceptance=False)
    print(json.dumps(result,indent=2));raise SystemExit(0 if result['pass'] else 1)
