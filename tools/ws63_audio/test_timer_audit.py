"""Counterexamples for packed timer remap evidence, no device access."""
import struct
import unittest
from audit_timer import patch_check,host_lifetime_edges,owned_timer_edges,OWNED_EDGES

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
    def fixture(self):
        names=list(OWNED_EDGES);addresses={n:0x1000+i*0x100 for i,n in enumerate(names)}
        asm=[];nm=[];maps=[]
        for name,targets in OWNED_EDGES.items():
            start=addresses[name];size=0x40
            if name.startswith('native_gle_hci_command_'):
                nm.append(f'{start:08x} T {name}')
                maps.append(f' .text.{name.removeprefix("native_")}\n                0x{start:x} 0x{size:x} /tmp/libbth_gle.a(gle_hci_cmd.c.obj)')
            else:nm.append(f'{start:08x} {size:08x} T {name}')
            for j,target in enumerate(targets):
                asm.append(f' {start+j*4:x}: 000000ef jal ra,ffff <{target}>')
            callbacks=[]
            if name=='timer_add_owned':callbacks=[('a0','timer_expired')]
            if name=='timer_enqueue':callbacks=[('a1','timer_execute'),('a2','timer_cancel')]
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

if __name__=='__main__':unittest.main()
