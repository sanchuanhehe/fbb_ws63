"""Counterexamples for packed timer remap evidence, no device access."""
import struct
import unittest
import hashlib
import tempfile
from pathlib import Path
from unittest.mock import patch
from audit_timer import absolute_deadline_edges,patch_check,host_lifetime_edges,owned_timer_edges,OWNED_EDGES,sm_timer_edges,SM_EDGES

class SourceIRQBinding(unittest.TestCase):
    def test_actual_argument_sequence_not_neighbor_data_or_comment(self):
        from audit_timer import source_irq_binding
        rom=bytearray(0x4c000);struct.pack_into('<3I',rom,0xab98,0x10aaa8,0x10aabc,0x10aad0)
        nm='00001000 00000020 T main\n00242870 00000049 T m_auc_int_pri\n'
        for n,a in dict(timer1_irq_handler=0x10aabc,timer_int_callback=0x10a504,uapi_timer_adapter=0x10a61c,
            timer_process_timers=0x10a344,timer_port_register_irq=0x10ab14,g_timers_manager=0x180510,
            g_timerlist_1=0x180448,g_hal_timer_callback=0x18055c).items():nm+=f'{a:08x} A {n}\n'
        asm='\n'.join((' 1000: 0000 0000 0000 l.li a5,0x242870',' 1006: 0000 lbu a2,27(a5)',
            ' 1008: 0000 li a1,27',' 100a: 0000 li a0,1',' 100c: 000000ef jal ra,10a61c <uapi_timer_adapter>'))
        with tempfile.TemporaryDirectory() as d:
            b=Path(d);rp=b/'ROM';rp.write_bytes(rom);(b/'symbols.txt').write_text(nm);(b/'ws63-audio.elf').write_bytes(b'ELF fixture')
            with patch('audit_timer.ROM',rp),patch('audit_timer.ROM_PIN',hashlib.sha256(rom).hexdigest()),\
                 patch('firmware_equivalence.allocated_bytes',return_value=b'\x06'):
                (b/'linked.asm').write_text(asm);r=source_irq_binding(b)
                self.assertEqual((r['irq'],r['handler'],r['priority_argument']),(27,0x10aabc,6))
                self.assertFalse(r['root_cause_proven']);self.assertFalse(r['full_acceptance'])
                for bad in (asm.replace('a1,27','a1,28'),asm.replace('a2,27','a2,28'),asm.replace('a0,1','a0,2'),asm.replace('100c:','1020:')):
                    (b/'linked.asm').write_text(bad)
                    with self.assertRaises(ValueError):source_irq_binding(b)
                (b/'linked.asm').write_text(asm)
                for bad in (nm.replace('0010aabc','0010aabe'),nm+'0010aabc A timer1_irq_handler\n'):
                    (b/'symbols.txt').write_text(bad)
                    with self.assertRaises(ValueError):source_irq_binding(b)

class TimerPatch(unittest.TestCase):
    def test_exact_target_and_missing_or_corrupt_remap(self):
        data=bytearray(0xb00);target=0xa0ef8a;delta=target-0x10a2e4
        hi=(delta+0x800)&0xfffff000;lo=delta&0xfff
        struct.pack_into('<II',data,0x450,hi|0x317,(lo<<20)|0x30067)
        struct.pack_into('<I',data,0xa14,0x14c000);struct.pack_into('<I',data,0xa3c,0x10a2e5)
        self.assertEqual(patch_check(data,target)['target'],hex(target))
        for offset in (0x450,0x454,0xa14,0xa3c):
            bad=data[:];bad[offset]^=1
            with self.assertRaises(ValueError):patch_check(bad,target)
        with self.assertRaises(ValueError):patch_check(data,target+2)
        with self.assertRaises(ValueError):patch_check(data[:0x500],target)

class AbsoluteRearmEdges(unittest.TestCase):
    def test_real_func_bounded_sites_and_old_image_rejection(self):
        asm='\n'.join(f' {0x1000+i*4:x}: 000000ef jal ra,ff00 <{name}>' for i,name in enumerate(
            ('uapi_tcxo_get_us','uapi_timer_stop','uapi_tcxo_get_us','uapi_timer_start')))
        nm='00001000 00000010 T ws63_native_deadline_at'
        result=absolute_deadline_edges(asm,nm)
        self.assertTrue(all(result['checks'].values()));self.assertFalse(result['full_acceptance'])
        self.assertEqual(result['clock_sites'],[0x1000,0x1008])
        self.assertEqual(absolute_deadline_edges(asm+'\n 1100: 000000ef jal ra,ff00 <uapi_tcxo_get_us>',nm),result)
        for bad in (asm.replace('1008:','1100:'),asm.replace('1008:','1002:'),
                    asm.replace('<uapi_timer_stop>','<other>')):
            with self.assertRaises(ValueError):absolute_deadline_edges(bad,nm)
    def test_missing_duplicate_or_data_symbol_does_not_supply_function(self):
        for nm in ('','00001000 00000010 D ws63_native_deadline_at',
                   '00001000 00000010 T ws63_native_deadline_at\n00001100 00000010 T ws63_native_deadline_at'):
            with self.assertRaises(ValueError):absolute_deadline_edges('',nm)

class HostTimerEdges(unittest.TestCase):
    def test_same_object_bypass_and_text_boundaries(self):
        targets={'gle_hci_command_check_send':['timer_add_lite','__wrap_fsm_event_func_external'],
            'gle_hci_command_rtx':['gle_hci_command_remove'],
            'timer_expire_lite':['fsm_event_func_external'],
            'timer_expire_in_sch_lite':['btos_free','osTimerDelete'],
            'timer_del_lite':['btos_free','osTimerDelete'],
            'osTimerDelete':['LOS_SwtmrDelete'],'LOS_SwtmrDelete':[],'OsSwtmrTask':[]}
        asm=[];nm=[]
        for i,(name,edges) in enumerate(targets.items()):
            start=0x1000+i*0x100;nm.append(f'{start:08x} {max(1,len(edges))*4:08x} T {name}')
            if not edges:asm.append(f' {start:x}: 00008067 ret')
            for j,target in enumerate(edges):asm.append(f' {start+4*j:x}: 000000ef jal ra,ffff <{target}>')
        text='\n'.join(asm);symbols='\n'.join(nm)
        r=host_lifetime_edges(text,symbols)
        self.assertTrue(r['normal_expiry_uses_unwrapped_queue']);self.assertFalse(r['full_acceptance'])
        for bad in (text.replace('<fsm_event_func_external>','<__wrap_fsm_event_func_external>'),
                    text.replace('1200:','1204:'),text.replace('1700:','1704:')):
            with self.assertRaises(ValueError):host_lifetime_edges(bad,symbols)
        with self.assertRaises(ValueError):host_lifetime_edges(text,symbols+'\n'+nm[0])

class OwnedTimerEdges(unittest.TestCase):
    def fixture(self,expected=OWNED_EDGES):
        names=list(expected);addresses={n:0x1000+i*0x100 for i,n in enumerate(names)}
        def actual(name):
            return name+'.6' if name=='ws63_native_sm_timer_add.part' else name
        asm=[];nm=[];maps=[]
        for name,targets in expected.items():
            start=addresses[name];size=0x40
            if name.startswith('native_gle_hci_command_'):
                nm.append(f'{start:08x} T {name}')
                maps.append(f' .text.{name.removeprefix("native_")}\n                0x{start:x} 0x{size:x} /tmp/libbth_gle.a(gle_hci_cmd.c.obj)')
            else:nm.append(f'{start:08x} {size:08x} T {actual(name)}')
            for j,target in enumerate(targets):
                asm.append(f' {start+j*4:x}: 000000ef jal ra,ffff <{actual(target)}>')
            callbacks=[]
            if name=='timer_add_owned':callbacks=[('a0','timer_expired')]
            if name=='timer_enqueue':callbacks=[('a1','timer_execute'),('a2','timer_cancel')]
            if name=='ws63_native_sm_timer_add.part':callbacks=[('a0','sm_expired')]
            if name=='sm_enqueue':callbacks=[('a1','sm_execute'),('a2','sm_cancel')]
            for j,(reg,target) in enumerate(callbacks):
                asm.append(f' {start+0x20+j*6:x}: 0000 0000 0000 l.li {reg},0x{addresses[target]:x}')
        return '\n'.join(asm),'\n'.join(nm),'\n'.join(maps),addresses

    def test_selected_calls_callbacks_and_no_safety_claim(self):
        asm,nm,maps,_=self.fixture();r=owned_timer_edges(asm,nm,maps)
        self.assertFalse(r['full_acceptance']);self.assertEqual(len(r['callbacks']),3)
        # The optimized helper name is a bounded text symbol, never a substring
        # match against another unrelated function or data label.
        self.assertFalse(owned_timer_edges(asm.replace('<timer_finish>','<timer_finish.isra.4>'),
            nm.replace(' T timer_finish\n',' T timer_finish.isra.4\n'),maps)['full_acceptance'])

    def test_bypass_outside_text_alias_size_and_wrong_callback(self):
        asm,nm,maps,a=self.fixture()
        for bad in (asm.replace('<__wrap_timer_del_lite>','<timer_del_lite>'),
                    asm.replace('<__wrap_timer_restart_lite>','<timer_restart_lite>'),
                    asm.replace('<__wrap_timer_del_free_lite>','<timer_del_free_lite>'),
                    asm.replace(f'{a["timer_expired"]:x}:',f'{a["timer_expired"]+0x40:x}:'),
                    asm.replace(f'a0,0x{a["timer_expired"]:x}',f'a0,0x{a["timer_cancel"]:x}')):
            with self.assertRaises(ValueError):owned_timer_edges(bad,nm,maps)
        for bad in ('',maps+'\n'+maps,maps.replace('0x40','0x0'),maps.replace('gle_hci_cmd.c.obj','other.obj')):
            with self.assertRaises(ValueError):owned_timer_edges(asm,nm,bad)
        with self.assertRaises(ValueError):owned_timer_edges(asm,nm+"\n"+nm,maps)

class SmTimerEdges(unittest.TestCase):
    def test_split_function_and_original_timeout_bindings(self):
        asm,nm,maps,_=OwnedTimerEdges().fixture(SM_EDGES)
        report=sm_timer_edges(asm,nm,maps)
        self.assertEqual(len(report['functions']),39)
        self.assertEqual(set(report['callbacks']),{'sm_expired','sm_execute','sm_cancel'})
        self.assertFalse(report['full_acceptance'])
        self.assertEqual(report['functions']['ws63_native_sm_timer_add.part']['symbol'],
                         'ws63_native_sm_timer_add.part.6')
        self.assertIn('gle_sm_timer_repeated_attempts',report['functions']['gle_sm_timer_rtx']['edges'])
        for n in (1,27):
            self.assertFalse(sm_timer_edges(asm.replace('.part.6','.part.'+str(n)),
                nm.replace('.part.6','.part.'+str(n)),maps)['full_acceptance'])

    def test_unwrapped_release_wrong_callback_and_split_body_bounds_rejected(self):
        asm,nm,maps,a=OwnedTimerEdges().fixture(SM_EDGES)
        for old,new in (('<__wrap_gle_sm_link_release>','<gle_sm_link_release>'),
                        ('<__wrap_gle_sm_timer_link_restart>','<gle_sm_timer_link_restart>'),
                        ('<__wrap_timer_del_free_lite>','<timer_del_free_lite>'),
                        ('<gle_sm_timer_rtx>','<gle_fsm_free_arg>'),
                        ('<ws63_native_sm_timer_add.part.6>','<unrelated.part.6>'),
                        (f'a0,0x{a["sm_expired"]:x}',f'a0,0x{a["sm_cancel"]:x}'),
                        (f'{a["ws63_native_sm_timer_add.part"]:x}:',f'{a["ws63_native_sm_timer_add.part"]+0x40:x}:')):
            with self.subTest(old=old),self.assertRaises(ValueError):
                sm_timer_edges(asm.replace(old,new),nm,maps)
        split_row=next(row for row in nm.splitlines() if row.endswith('ws63_native_sm_timer_add.part.6'))
        for bad in (nm+'\n'+split_row,nm+'\n'+split_row.replace('.part.6','.part.7'),
                    nm.replace(split_row,''),nm.replace('.part.6','.part.extra')):
            with self.assertRaises(ValueError):sm_timer_edges(asm,bad,maps)

class FreeGateEdges(unittest.TestCase):
    def test_exact_gate_preserves_original_release(self):
        from audit_timer import _free_gate_edges
        for table,audit in ((OWNED_EDGES,owned_timer_edges),(SM_EDGES,sm_timer_edges)):
            asm,nm,maps,_=OwnedTimerEdges().fixture(_free_gate_edges(table,True))
            q=audit(asm,nm,maps,free_gate=True)
            self.assertIn('__wrap_btos_free',q['functions'])
            self.assertIn('btos_free',q['functions']['__wrap_btos_free']['edges'])
            with self.assertRaises(ValueError):audit(asm.replace('<btos_free>','<unverified_free>'),nm,maps,free_gate=True)
            if any('btos_free' in targets for targets in table.values()):
                with self.assertRaises(ValueError):audit(asm.replace('<__wrap_btos_free>','<btos_free>'),nm,maps,free_gate=True)
                with self.assertRaises(ValueError):audit(asm,nm,maps,free_gate=False)

    def test_free_gate_requires_boolean_selection(self):
        from audit_timer import _free_gate_edges
        for value in (1,'1',None):
            with self.assertRaises(ValueError):_free_gate_edges(OWNED_EDGES,value)

if __name__=='__main__':unittest.main()
