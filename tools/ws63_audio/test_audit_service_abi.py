"""Source/ELF boundary counterexamples; no SDK, ROM image, keys or devices."""
from types import SimpleNamespace
import struct
import unittest
from audit_service_abi import bounded_rom_slice,host_mp_rom_contract,indexed_callers,decode_patch_jump,host_mp_image_patch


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


if __name__=='__main__':unittest.main()
