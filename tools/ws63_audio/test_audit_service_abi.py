"""Source/ELF boundary counterexamples; no SDK, ROM image, keys or devices."""
from types import SimpleNamespace
import struct
import unittest
from audit_service_abi import host_mp_linked,HOST_MP_CUSTODY_CHECKS,bounded_rom_slice,host_mp_rom_contract,indexed_callers,decode_patch_jump,host_mp_image_patch


def rom_parts():
    # Semantic disassembly fixture only, not a binary ROM or algorithm test.
    code={
      'init':[(0x14a158,'push','{ra,s0},-16'),(0x14a15a,'lui','s0,0x1'),
        (0x14a15c,'addi','a0,s0,-1728'),(0x14a160,'jal','ra,0x14ce58'),
        (0x14a164,'l.li','a5,0x182880'),(0x14a16a,'sw','a0,0(a5)'),
        (0x14a16c,'addi','s0,s0,-1856'),(0x14a170,'addi','a5,a0,1472'),
        (0x14a174,'l.li','a4,0x182884'),(0x14a17a,'sw','a5,0(a4)'),
        (0x14a17c,'add','a0,a0,s0'),(0x14a17e,'l.li','a5,0x18287c'),
        (0x14a184,'sw','a0,0(a5)'),(0x14a186,'popret','{ra,s0},16')],
      'free':[(0x14a188,'push','{ra,s0},-16'),(0x14a18a,'l.li','s0,0x182880'),
        (0x14a190,'lw','a0,0(s0)'),(0x14a192,'jal','ra,0x14ce50'),
        (0x14a196,'sw','zero,0(s0)'),(0x14a19a,'popret','{ra,s0},16')],
      'public_rom':[(0x14a20c,'push','{ra,s0-s2},-16'),(0x14a218,'jal','ra,0x14a158'),
        (0x14a22a,'j','0x14a188')]}
    return {name:''.join(f'{a:08x}: 00000013 {op} {arg}\n' for a,op,arg in rows) for name,rows in code.items()}


class HostMpReference(unittest.TestCase):
    def test_actual_dump_bounds_exclude_installed_veneer(self):
        data=bytes(0x4c000)
        self.assertEqual(len(bounded_rom_slice(data,0x14a158,0x14a188)),48)
        self.assertEqual(len(bounded_rom_slice(data,0x14bffc,0x14c000)),4)
        for lo,hi in ((0xffffe,0x100000),(0x14ce50,0x14ce54),(0x14a188,0x14a158),
                      (0x100000,0x100000),(True,0x100004),(0x100000,False)):
            with self.assertRaises(ValueError):bounded_rom_slice(data,lo,hi)

    def test_selected_witnesses_not_free_return_or_full_call_proof(self):
        checks=host_mp_rom_contract(rom_parts());self.assertTrue(all(checks.values()))
        self.assertEqual(len(checks),8)

    def test_wrong_size_view_address_allocator_or_early_clear_rejected(self):
        raw=rom_parts()
        for name,old,new in (('init','s0,-1728','s0,-1724'),('init','a0,1472','a0,1476'),
                ('init','s0,-1856','s0,-1852'),('init','ra,0x14ce58','ra,0x14ce50'),
                ('init','a5,0x182880','a5,0x182884'),('free','ra,0x14ce50','ra,0x14ce58'),
                ('free','zero,0(s0)','zero,4(s0)'),('public_rom','ra,0x14a158','ra,0x14a15a')):
            bad=dict(raw);bad[name]=bad[name].replace(old,new)
            with self.subTest(old=old),self.assertRaises(ValueError):host_mp_rom_contract(bad)
        for name in raw:
            bad=dict(raw);bad[name]=''
            with self.assertRaises(ValueError):host_mp_rom_contract(bad)

    def test_call_index_excludes_zero_size_alias_data_and_indirect_calls(self):
        f=SimpleNamespace(symbols=[(0x1000,4,'one'),(0x1000,4,'alias'),(0x1004,0,'zero_size'),(0x2000,8,'two')],
            insns=[(0x1000,'jal','ra,3000 <target>'),(0x1004,'j16','3000 <target>'),
                   (0x1800,'jal','ra,3000 <target>'),(0x2000,'jalr','ra,t0,0'),
                   (0x2002,'word','3000 <target>'),(0x2004,'j','3000 <target>')])
        q=indexed_callers(f,{'target'});self.assertEqual([x['address'] for x in q],[0x1000,0x2004])
        self.assertEqual(q[0]['caller_candidates'],['one','alias']);self.assertEqual(q[1]['caller_candidates'],['two'])
        self.assertTrue(all(x['boundary']=='sized ELF FUNC' for x in q))

    def test_targets_are_exact_symbol_names(self):
        f=SimpleNamespace(symbols=[(0x1000,16,'owner')],insns=[(0x1000,'jal','ra,2000 <mp_var_init+0x2>'),
            (0x1004,'jal','ra,2000 <mp_var_initial>'),(0x1008,'jal','ra,2000 <mp_var_init>')])
        self.assertEqual([x['address'] for x in indexed_callers(f,{'mp_var_init'})],[0x1008])


class HostMpImagePatch(unittest.TestCase):
    def fixture(self):
        cfg='\n'.join(('Device_Code_Version = Version1','Patch_Cpu_Core = APPLICATION','Table_Max_Size = 8','Table_Reg_Size = 8',
            'TABLE_REG_CONUT = 194','Patch_TBL_Run_Address = 0x14c000','Patch_TBL_Address = 0x400','Patch_File_Address = 0x0'))
        symbols={n:dict(address=a,size=s) for n,a,s in (('patch_remap',0x14c000,1552),('patch_cmp',0x14c610,788),
            ('mp_seckey',0x14a066,0),('mp_seckey_patch',0x326cb8,68),('mp_var_init',0x14a158,0),('mp_var_free',0x14a188,0))}
        data=bytearray(0x400+1552+788);struct.pack_into('<2I',data,0x410,0x1dd317,0xc5230067)
        struct.pack_into('<4I',data,0xa10,0,0x14c000,1,0x14a067)
        return data,cfg,symbols

    def test_decode_uses_original_halfword_pc_and_signed_low_immediate(self):
        self.assertEqual(decode_patch_jump(0x14a066,(0x1dd317,0xc5230067)),0x326cb8)
        self.assertEqual(decode_patch_jump(0x1000,(0x317,0xffe30067)),0xffe)
        for address,words in ((True,(0x317,0x30067)),(0x1001,(0x317,0x30067)),
            (0x1000,(0x317,)),(0x1000,(0x297,0x30067)),(0x1000,(0x317,0x300e7))):
            with self.assertRaises(ValueError):decode_patch_jump(address,words)

    def test_postprocessed_image_not_elf_template_and_not_runtime_proof(self):
        data,cfg,symbols=self.fixture();q=host_mp_image_patch(data,cfg,symbols)
        self.assertEqual(q['slot'],0);self.assertEqual(q['original_address'],0x14a066)
        self.assertEqual(q['remap_address'],0x14c010);self.assertFalse(q['live_readback_proved']);self.assertFalse(q['algorithm_proved'])
        with self.assertRaises(ValueError):host_mp_image_patch(bytes(len(data)),cfg,symbols)

    def test_truncation_disabled_duplicate_wrong_target_and_padding_rejected(self):
        data,cfg,symbols=self.fixture()
        with self.assertRaises(ValueError):host_mp_image_patch(data[:-1],cfg,symbols)
        for offset,values in ((0xa10+8,(193,)),(0xa10+12,(0x14a066,)),(0xa10+8,(2,0x14a067,0x14a067)),
            (0xa10+16,(1,)),(0x410,(0x317,)),(0xa10+12,(0x14a159,))):
            bad=bytearray(data);struct.pack_into('<'+'I'*len(values),bad,offset,*values)
            with self.subTest(offset=offset),self.assertRaises(ValueError):host_mp_image_patch(bad,cfg,symbols)

    def test_wrong_schema_or_elf_layout_rejected(self):
        data,cfg,symbols=self.fixture()
        for old,new in (('Version1','Version2'),('Table_Reg_Size = 8','Table_Reg_Size = 4'),('194','192')):
            with self.assertRaises(ValueError):host_mp_image_patch(data,cfg.replace(old,new),symbols)
        bad={k:dict(v) for k,v in symbols.items()};bad['patch_cmp']['address']+=4
        with self.assertRaises(ValueError):host_mp_image_patch(data,cfg,bad)




def custody_fixture():
    code={
      '__wrap_mp_var_init':['jal <mp_var_init>'],'__wrap_mp_var_free':['jal <mp_var_free>'],
      'ws63_native_host_mp_kernel_free':['jal <LOS_MemFree>'],
      'ws63_native_host_mp_quiescent':['ret'],'ws63_native_host_mp_get_stats':['ret'],
      'smp_ecdh_public_key_reserv':['jal <__wrap_mp_var_init>','j <__wrap_mp_var_free>'],
      'smp_ecdh_dh_key_reserv':['jal <__wrap_mp_var_init>','j <__wrap_mp_var_free>'],
      '__wrap_LOS_MemFree':['jal <ws63_native_host_mp_kernel_free>'],
      'parent_auth_queues':['jal <ws63_native_host_mp_quiescent>'],
      'ws63_crypto_epoch_retire':['jal <ws63_native_host_mp_quiescent>'],
      '__wrap_encrypt_init':['jal <ws63_native_host_mp_quiescent>'],
      'aes_lifecycle':['jal <ws63_native_host_mp_quiescent>'],
      'parent_auth_retired':['jal <ws63_native_host_mp_get_stats>']}
    asm=[];nm=[]
    for i,(name,rows) in enumerate(code.items()):
        a=0x320000+0x100*i;nm.append(f'{a:08x} {len(rows)*4:08x} T {name}')
        asm.extend(f'{a+4*j:08x}: 00000013 {v}' for j,v in enumerate(rows))
    for name,a in (('mp_var_init',0x14a158),('mp_var_free',0x14a188),('s_pubkey_mpint_par',0x182880),
                   ('s_pubkey_proj_par',0x182884),('s_pubkey_affine_par',0x18287c)):
        nm.append(f'{a:08x} A {name}')
    nm+=['00a10000 00000001 B g_ecdh_ecc_calc_state','00a10004 00000004 B g_bth_global_heap_statistic_enable']
    return '\n'.join(asm)+'\n','\n'.join(nm)+'\n'


class HostMpCustodyLink(unittest.TestCase):
    def test_selected_entry_kernel_gates_not_full_ROM_fence(self):
        q=host_mp_linked(*custody_fixture());self.assertEqual(set(q['checks']),set(HOST_MP_CUSTODY_CHECKS))
        self.assertTrue(all(q['checks'].values()));self.assertFalse(q['hardware_execution']);self.assertFalse(q['secure_recovery_proved'])

    def test_removed_wrapping_kernel_or_gate_is_rejected(self):
        asm,nm=custody_fixture()
        for name in ('__wrap_mp_var_init','__wrap_mp_var_free','mp_var_init','mp_var_free',
                     'ws63_native_host_mp_kernel_free','LOS_MemFree','ws63_native_host_mp_quiescent','ws63_native_host_mp_get_stats'):
            with self.subTest(name=name),self.assertRaises(ValueError):
                host_mp_linked(asm.replace('<'+name+'>','<unrelated>'),nm)
        for bad in (nm.replace('00182880','00182884'),nm.replace('0014a158','0014a15a'),
                    nm.replace('T __wrap_mp_var_init','W __wrap_mp_var_init'),nm+nm):
            with self.assertRaises(ValueError):host_mp_linked(asm,bad)

    def test_data_outside_FUNC_is_not_a_missing_kernel_or_gate(self):
        asm,nm=custody_fixture()
        for name in ('LOS_MemFree','ws63_native_host_mp_quiescent'):
            bad=asm.replace('<'+name+'>','<unrelated>')+f'00400000: 00000013 jal <{name}>\n'
            with self.assertRaises(ValueError):host_mp_linked(bad,nm)


def pair_link_fixture(version=1):
    targets={
        'ws63_native_security_queue_post':['security_pair_capture'],
        'security_finish':['security_pair_current'],
        'security_pair_capture':['gle_dm_secu_link_find_by_rmt_addr'],
        'security_pair_current':['gle_dm_secu_link_find_by_rmt_addr'],
        '__wrap_gle_sm_link_release':['ws63_native_security_link_release_begin','gle_sm_link_release','ws63_native_security_link_release_end'],
        'ws63_native_security_link_release_begin':[],'ws63_native_security_link_release_end':[],
        'gle_sm_link_release':[],'gle_dm_secu_link_find_by_rmt_addr':[],
        'gle_disconnect_create_cfm':['__wrap_gle_sm_link_release']}
    if version==2:
        targets['ws63_native_security_queue_post']+=['security_secret_clear']
        targets['security_finish']+=['security_secret_clear']
        for name in ('security_pair_capture','security_pair_current'):targets[name]+=['gle_dm_secu_link_find_by_handle']
        targets['gle_dm_secu_link_find_by_handle']=[];targets['security_secret_clear']=[]
    addresses={name:0x400000+i*0x100 for i,name in enumerate(targets)};asm=[];nm=[]
    for name,calls in targets.items():
        pc=addresses[name];asm.append(f'{pc:08x} <{name}>:')
        for i,callee in enumerate(calls):asm.append(f' {pc+4*i:x}: 000000ef jal ra,{addresses[callee]:x} <{callee}>')
        if name=='security_secret_clear':
            asm.append(f' {pc:x}: 00050023 sb zero,0(a0)')
            asm.append(f' {pc+4:x}: 00000013 ret');size=8
        else:
            asm.append(f' {pc+4*len(calls):x}: 00000013 ret');size=(len(calls)+1)*4
        nm.append(f'{pc:08x} {size:08x} T {name}')
    nm+=['00700000 000003c0 b tickets','00701000 00000080 b pair_epochs','00701100 00000020 b pair_releasing']
    return '\n'.join(asm)+'\n','\n'.join(nm)+'\n'


class PairContextLink(unittest.TestCase):
    def test_native_and_adapter_selected_edges(self):
        from audit_service_abi import pair_context_linked,PAIR_CONTEXT_CHECKS
        q=pair_context_linked(*pair_link_fixture());self.assertEqual(set(q['checks']),set(PAIR_CONTEXT_CHECKS))
        self.assertFalse(q['hardware_execution']);self.assertFalse(q['secure_recovery_proved'])

    def test_missing_snapshot_check_original_release_or_end_rejected(self):
        from audit_service_abi import pair_context_linked
        asm,nm=pair_link_fixture()
        for callee in ('security_pair_capture','security_pair_current','ws63_native_security_link_release_begin',
            'gle_sm_link_release','ws63_native_security_link_release_end','__wrap_gle_sm_link_release','gle_dm_secu_link_find_by_rmt_addr'):
            with self.subTest(callee=callee),self.assertRaises(ValueError):
                pair_context_linked(asm.replace('<'+callee+'>','<unrelated>'),nm)

    def test_exact_storage_and_no_new_work(self):
        from audit_service_abi import pair_context_linked
        asm,nm=pair_link_fixture()
        for old,new in (('000003c0 b tickets','00000280 b tickets'),('00000080 b pair_epochs','0000007c b pair_epochs'),
            ('00000020 b pair_releasing','00000040 b pair_releasing')):
            with self.assertRaises(ValueError):pair_context_linked(asm,nm.replace(old,new))
        with self.assertRaises(ValueError):pair_context_linked(asm.replace('<gle_dm_secu_link_find_by_rmt_addr>','<osal_printk>'),nm)

    def test_sized_functions_reject_adjacent_data_and_ambiguous_clone(self):
        from audit_service_abi import pair_context_linked
        asm,nm=pair_link_fixture()
        bad=asm.replace('400300: 000000ef jal ra,400800 <gle_dm_secu_link_find_by_rmt_addr>',
            '400300: 00000013 nop').replace('400304: 00000013 ret',
            '400304: 00000013 ret\n 400308: 000000ef jal ra,400800 <gle_dm_secu_link_find_by_rmt_addr>')
        with self.assertRaises(ValueError):pair_context_linked(bad,nm)
        with self.assertRaises(ValueError):pair_context_linked(asm,nm+'00410000 00000004 t security_pair_capture.constprop.0\n')


class HandleContextLink(unittest.TestCase):
    def test_version2_adds_handle_lookup_and_erase_edges(self):
        from audit_service_abi import pair_context_linked,SM_CONTEXT_CHECKS
        q=pair_context_linked(*pair_link_fixture(2),version=2)
        self.assertEqual(set(q['checks']),set(SM_CONTEXT_CHECKS));self.assertTrue(all(q['checks'].values()))
        self.assertFalse(q['hardware_execution']);self.assertFalse(q['full_acceptance'])

    def test_missing_handle_lookup_erase_edge_store_or_unknown_version_rejected(self):
        from audit_service_abi import pair_context_linked
        asm,nm=pair_link_fixture(2)
        for old,new in (('<gle_dm_secu_link_find_by_handle>','<unrelated>'),('<security_secret_clear>','<unrelated>'),('sb zero,0(a0)','lw a0,0(a0)')):
            with self.assertRaises(ValueError):pair_context_linked(asm.replace(old,new),nm,version=2)
        for version in (True,0,3,'2'):
            with self.assertRaises(ValueError):pair_context_linked(asm,nm,version=version)
        with self.assertRaises(ValueError):pair_context_linked(*pair_link_fixture(),version=2)


if __name__=='__main__':unittest.main()
