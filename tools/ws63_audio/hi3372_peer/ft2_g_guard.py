"""Strict RS01 -> FT2/P0 input and archive checks. No transport or SDK execution."""
from hashlib import sha256
from pathlib import Path
import json, struct, sys

REF = Path('artifacts/ws63-audio/hi3372-restart-slots-sdk-20261228/bounded')
SDK = Path('../hi3372/headset')
PEER = Path('tools/ws63_audio/hi3372_peer')
CORE = Path('src/application/ws63/ws63_audio')
# Original P0 and the separately selected source phase driver share the PHY.
CHANGED = {
    'build.py':'27508a82a221eedac3cecebad8805b6e5afb024fcadf5e7fd4e995c6b4a2b611',
    'peer_iso_group.c':'3f5d7c8f19405645bd15ac76a4b55f36857b671a37c8d841a7d31eecc265dab5',
    'peer_install_check.h':'f0d8141d3f305fd31ce0ca99f8240e4ee3cb5a68f80980b93bde35916ee23740',
    'sdu/check_link.py':'8ea5ecd7b3447c567eb6e631c97b591face53da898d63f449127a5ccc7a72719',
}
PHASE = CHANGED | {
    'build.py':'1e8cca5e9f7161b5562cce00b3381bfc5edb708e1a9ac7eb06084f8b5df84a80',
    'peer_install_check.h':'d43f18401c92faa4fcb37db988dfca93f73d900ff77589a8215373797dfd6072',
    'peer_first_phase.h':'17b99171ecb129d4fb7fdcd30b1dd3fdf0e9d88d1eb8166c728a7f6ad582a2e6',
    'peer_local_audio.c':'dd2ac479e534fd5002087df009d58aaec177bd6674facb9fbbef109f36c686d9',
    'sdu/check_link.py':'fbbe5fb1d01683aa057abde14017dfb15c12c3f9b2c2355ac5f6c9657e7888ef',
}
EDGE = PHASE | {
    'build.py':'fac2d09278575c658cda3ad0f86cc3b00fc5003a56bd2710f587d075c34740f5',
    'sdu/check_link.py':'b2c98ef83c6b41e2b8be5bd2216dfd72d827f044b438493810193d746517f2bf',
    'peer_install_check.h':'4f4c3a7a56b9294053a777026ea72f6f7974c55d51bf80fe820b75baadb7db89',
}

def require(ok, name):
    if not ok:
        raise ValueError(str(name))
def sha(path):
    return sha256(path.read_bytes()).hexdigest()
def read(path):
    return json.loads(path.read_bytes())
def check(path, digest):
    require(sha(path)==digest,path)
def same(actual,expected):
    for key in sorted(actual.keys()|expected.keys()):
        require(key in actual and key in expected and
                json.dumps(actual[key],sort_keys=True)==json.dumps(expected[key],sort_keys=True),key)

def inputs(stage,phase=False,edge=False):
    check(REF/'manifest.json','d4465a0e38525d32454fa909648233a25d12820ed6b532c5913a41d56b8dbf9c')
    m=read(REF/'manifest.json')
    for name,d in m['sdk'].items():
        check(SDK/name,d)
    for name,d in m['original_archives'].items():
        check(SDK/'interim_binary/socmn2/libs/bluetooth/bth/demo_bmic_rx'/name,d)
    headers=SDK.parent/'microphone/include/middleware/services/bts/sle'
    check(headers/'sle_device_discovery.h',m['native_discovery_header'])
    check(headers/'sle_connection_manager.h',m['native_connection_header'])
    for name,d in m['core_inputs'].items():
        check(stage/CORE/'core'/name,d)
    check(stage/CORE/'include/ws63_audio.h',m['public_header'])
    m['overlay'].update(EDGE if edge else PHASE if phase else CHANGED)
    for name,d in m['overlay'].items():
        check(stage/PEER/name,d)
    # An additional RS01 shell overlay that is absent from the SDK manifest.
    check(stage/PEER/'peer_member_events.h','f655720f26494a1865d11351d985884e754aa57adc611e65c99781fe1ea75d75')
    return m

def post(m,root,phase=False,edge=False):
    b=root/'bounded'
    report=read(b/'dispatch-link.json')
    audit=sha(b/'dispatch-link.json')
    check(root/'second-audit.json',audit)
    check(REF/'dispatch-link.json',m['tx_dispatch']['link_sha256'])
    prior=read(REF/'dispatch-link.json')
    sizes={k:v['size'] for k,v in prior['native_layout'].items()}
    sizes.update(hi3372_ft2_events=96,hi3372_ft2_sed=96)
    if edge:sizes['hi3372_restart_probe']=248
    if phase:sizes['hi3372_first_phase']=536
    same({k:v['size'] for k,v in report['native_layout'].items()},sizes)
    require(report['host_return']['sha256']==prior['host_return']['sha256'],'Host TX ownership')
    files={name:sha(b/name) for name in m['output']}
    require(files['application.elf']==report['elf_sha256']!=m['output']['application.elf'],'ELF identity')
    require(files['application_signed.bin']!=m['output']['application_signed.bin'],'stale signed candidate')
    elf=(b/'application.elf').read_bytes()
    require(elf[:6]==b'\x7fELF\x01\x01','ELF32')
    ph=struct.unpack_from('<I',elf,28)[0]
    step,count=struct.unpack_from('<HH',elf,42)
    require(step==32 and ph+step*count<=len(elf) and
            sum(struct.unpack_from('<I',elf,ph+i*step)[0]==1 for i in range(count))==11,'ELF segments')
    raw=(b/'application.bin').read_bytes()
    signed=(b/'application_signed.bin').read_bytes()
    r=m['restart_slots']
    require(raw and signed[768:768+len(raw)]==raw and len(signed)<=r['partition_bytes'],'signed body')
    sectors=(len(signed)+4095)//4096
    r.update(signed_bytes=len(signed),sectors=sectors,tail_bytes=sectors*4096-len(signed))
    m['output']=files
    m['tx_dispatch']['link_sha256']=audit
    m['stock_peer_phy_control']=dict(frame=1,bandwidth=1,mcs=6,pilot=0,scope='pre_installation')
    m['ft2_events']=dict(version=1,bytes=96,diagnostic_only=True,symbol='hi3372_ft2_events',dli=[97,98])
    m['ft2_sed']=dict(version=1,bytes=96,points=4,symbol='hi3372_ft2_sed',
                       first_window_only=True,diagnostic_only=True)
    if phase:
        m['ft2_sed']['version']=2
        m['first_phase']=dict(version=1,bytes=536,symbol='hi3372_first_phase',first_window_only=True,
                              points=[1,9,250,270,290],lead_us=400000)
    if edge:
        m['restart_probe']=dict(version=2,bytes=248,symbol='hi3372_restart_probe',attempts=2,
                                limit_us=2000,second_window_only=True)
    same(read(b/'manifest.json'),m)
    return dict(build_only=True,phy=m['stock_peer_phy_control'],changed=sorted(EDGE if edge else PHASE if phase else CHANGED),
                output=files,audit=audit,manifest=sha(b/'manifest.json'),signed=len(signed),
                sectors=sectors,tail=r['tail_bytes'],fits_prior_span=sectors<=297,install_authorized=False)

if __name__=='__main__':
    mode,stage,root,*variant=sys.argv[1:]
    require(variant in ([],['p0'],['phase'],['edge']),'unrecognized G profile')
    edge=variant==['edge']
    phase=edge or variant==['phase']
    stage,root=Path(stage),Path(root)
    m=inputs(stage,phase,edge)
    description={key:m[key] for key in ('target','command','overlay','sdk','original_archives',
        'core_inputs','public_header','native_connection_header','native_discovery_header')}
    if mode=='prepare':
        value=description
    elif mode=='verified':
        same(read(root/'inputs.json'),description)
        value=post(m,root,phase,edge)
    else:
        raise ValueError('mode')
    print(json.dumps(value,indent=2))
