"""Check selected public instruction witnesses against four frozen local ELF files."""
from pathlib import Path
import sys,re,json,struct
sys.path.insert(0,str(Path(__file__).resolve().parent))
from relay_quality import A,FOUR,RF,pinned,need

BUILDS={
"build-host-relay-service-node1-20261228":"0ad1a24e6454462ad837445953230ad603ae1221ffbe7ce0ef32910344c94e23",
"build-host-relay-service-node2-20261228":"1862b67316672a40f5bdf9c628688f2492d8a41770da9d71b98e27af7354d441",
"build-host-relay-due-node1-20261217":"d0c8f288c77de1aabca9118886735a5bcdf7f4cac9a95be9c95b0bef9ea5972e",
"build-host-relay-due-node2-20261217":"f85a7e3c0261b902c88892d5759778f77f713444edc06ca0cf3e75492df12849"}
# Offsets in the node1 SERVICE linked.asm. Match all four by symbol, not constant relocation.
E={
"evt_task_gle_acb_llcp_find_desc":{8:"<__wrap_evt_task_gle_acb_get_llcp_desc_tbl>",0x1e:"addi a4,a4,6"},
"__wrap_evt_task_gle_acb_get_llcp_desc_tbl":{0x1e:"<evt_task_gle_acb_get_llcp_desc_tbl>",0x28:"bnei a5,46,",0x3e:"li a2,276",0x54:"bnei a4,34,",0x58:"li a4,59",0x60:"addi a2,a2,1",0x68:"li s1,35",0x98:"bnei s1,39,",0xa2:"li a5,50"},
"lm_gle_llcp_min_used_chnl_act":{0x4:"addi a5,a5,-2",0x8:"bgeui a5,75,",0x16:"sb a5,105(a0)"},
"chnl_calc_gle_4m_phy_chnl_map_from_1m":{0x12:"beq a2,a4,",0x0c:"addi a2,a1,-1",0x16:"bnei a3,2,",0x1a:"andi a5,a5,8",0x24:"andi a5,a5,-120"},
"native_lm_gle_req_map_upd_act":{0x82:"<evt_task_gle_acb_get_tx_phy>",0x88:"bnei a0,4,",0x90:"<chnl_calc_gle_4m_phy_chnl_map_from_1m>",0x94:"l.li a5,0xa12622",0x9a:"lbu a5,0(a5)",0x9c:"lbu a1,105(s6)",0xa0:"bgeu a1,a5,",0xac:"<lm_chnl_scan_get_gle_chnl_map>"},
"lm_chnl_scan_get_gle_chnl_map":{0x76:"bnei a0,79,",0x7a:"bgeu a1,s2,",0x86:"<lm_chnl_scan_compensate_gle_chnl_map>"},
"lm_chnl_scan_compensate_gle_chnl_map":{0x2e:"bnei s5,4,",0x36:"<chnl_calc_gle_4m_phy_chnl_map_from_1m>",0x94:"<lm_chnl_scan_compensate_gle_4m_phy_rand_chnl_map>"},
"chnl_scan_data_process":{0x60:"<chnl_scan_data_save>",0x64:"bnei s0,79,"},
"evt_task_gle_iob_recv_data_isr":{0xe:"bnez s0,",0x18:"mv a2,s3",0x1c:"<evt_task_gle_iob_process_rx_desc_isr>",0x20:"addi s0,s0,-1",0x26:"<em_get_gle_next_rx_desc>"},
"native_evt_task_gle_iob_process_rx_desc_isr":{0x16:"lhu a5,2(s0)",0x1c:"andi a5,a5,1",0x26:"sh a5,174(a0)",0x54:"l.li a5,0x3b7f",0x5c:"andi a5,a5,-65",0x6c:"sh a5,172(s7)",0x12c:"<evt_task_gle_iob_rx_error_record>",0x13c:"sh a5,176(s7)"},
"evt_task_gle_iob_statistics":{0x60:"sw zero,172(s0)",0x64:"sh zero,176(s0)"},
"evt_task_gle_iob_config_map":{0x36:"<g_em_freq_tbl_offset>",0x3a:"sh a4,128(a5)"},
"evt_task_gle_acb_process_rx_desc_isr":{0x10c:"lbu a1,6(s0)",0x112:"<evt_task_gle_acb_pwr_ctrl_process>"},
"evt_task_gle_acb_pwr_ctrl_process":{0x26:"srai a1,a1,0x18",0x2a:"li a1,-127"},
"lm_gle_hci_read_rssi_act":{0x2a:"<evt_task_gle_acb_get_pwr_ctrl_info>",0x38:"div a5,a4,a5",0x54:"li a5,127",0x5a:"li a5,11"},
"rxpd_get_rx_phy":{4:"<g_em_ble_rx_desc_offset>"},
"rxpd_get_rx_phy_info":{4:"<g_em_ble_rx_desc_offset>"}}


def linked(digest_key):
    p=A/digest_key
    m=json.loads(pinned(p/'manifest.json',BUILDS[digest_key]))
    def read(name):return pinned(p/name,m['files'][name]['sha256'])
    need(m['pcm_body_psk4m_version']==m['pcm_tx_mcs_version']==m['pcm_body_restart_version']==1,'wrong profile')
    elf=read('ws63-audio.elf')
    need(elf[:6]==b'\x7fELF\x01\x01' and struct.unpack_from('<H',elf,18)[0]==243,'ELF32 RV')
    at=struct.unpack_from('<I',elf,28)[0];stride,n=struct.unpack_from('<HH',elf,42)
    segments=[struct.unpack_from('<6I',elf,at+i*stride) for i in range(n)]
    def exact(addr,width):
        matches=[elf[o+addr-v:o+addr-v+width] for typ,o,v,_,length,_ in segments if typ==1 and v<=addr and addr+width<=v+length]
        need(len(matches)==1 and len(matches[0])==width,'unique loaded span')
        return matches[0]
    tables={"g_gle_llcp_desc_tbl":46*6,"g_lm_gle_acb_conn_tbl":65*8}
    names=list(E)+list(tables)+['lm_gle_llcp_chnl_map_ind_act','g_gle_dft_min_valid_chnl_num']
    loc={}
    for line in read('symbols.txt').decode().splitlines():
        f=line.split()
        if f and f[-1] in names:
            need(f[-1] not in loc,'symbol alias')
            loc[f[-1]]=int(f[0],16)
            if f[-1] in tables:need(int(f[1],16)==tables[f[-1]],'LLCP image shape')
    def table(name):return exact(loc[name],tables[name])
    desc=list(struct.iter_unpack('<HBBH',table('g_gle_llcp_desc_tbl')))
    acts=list(struct.iter_unpack('<II',table('g_lm_gle_acb_conn_tbl')))
    expected={0x13:(17,'lm_gle_llcp_chnl_map_ind_act'),0x14:(5,'lm_gle_llcp_min_used_chnl_act')}
    control={}
    for op in (0x10,0x11,0x12,0x13,0x14,0x209):
        lengths=[n for i,n,_,_ in desc if i==op]
        targets=[p for e,p in acts if e==0x60000+op]
        n,name=expected.get(op,(None,None))
        need(lengths==([n] if n else []) and targets==([loc[name]] if name else []),'controller channel dispatch')
        control[hex(op)]={'stock_total_bytes':n,'stock_acb_action':name}
    need([n for i,n,_,_ in desc if i==0x22]==[60],'descriptor preimage')
    minimum=loc['g_gle_dft_min_valid_chnl_num']
    need(minimum==0xa12622,'changed default source')
    points={loc[k]+off:text for k,group in E.items() for off,text in group.items()}
    asm=read('linked.asm')
    count=0
    for m1 in re.finditer(rb'^ +([a-f0-9]+):\t([a-f0-9 ]+)\t(.+)$',asm,re.M):
        a=int(m1[1],16)
        if a not in points:continue
        raw=bytes.fromhex(m1[2].decode())[::-1]
        dis=' '.join(m1[3].decode().split())
        need(exact(a,len(raw))==raw and points[a] in dis,hex(a)+' '+points[a])
        count+=1;del points[a]
    need(not points,'missing instruction sites '+str(points))
    return dict(profile=digest_key,manifest_sha256=BUILDS[digest_key],elf_sha256=m['files']['ws63-audio.elf']['sha256'],
        public_addresses={k:hex(v) for k,v in loc.items()},checked_sites=count,selected_control=control,
        default_acb_minimum_image=exact(minimum,1)[0],runtime_value=None,applicable_to_iob=None)


if __name__=='__main__':
    rf=bytes(8 if i in (2,9) else 136 for i in range(10))
    need({i:2402+r for i,r in enumerate(RF) if rf[r//8]>>(r%8)&1}==FOUR,'table45')
    print(json.dumps(dict(air=False,rf_mask=rf.hex(),centres=FOUR,images=[linked(k) for k in BUILDS]),indent=2))
