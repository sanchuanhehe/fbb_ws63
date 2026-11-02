"""Counterexamples for packed timer remap evidence, no device access."""
import struct
import unittest
from audit_timer import patch_check,host_lifetime_edges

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

if __name__=='__main__':unittest.main()
