import unittest
from startup import paired_startup,linked_startup,startup_observation


def linked():
    edges={'app_main':['systick_clock_set','ws63_audio_boot_clock_ready'],
           'audio_entry':['ws63_boot_gate_arm','osal_kthread_create'],
           'audio_task':['ws63_boot_gate_poll'],
           'ws63_boot_gate_arm':['get_bth_power_on_comp_callback_interface','bth_register_power_on_comp_cbk'],
           'bt_vendor_init':['bt_mpc_check_notify_dev_info_state'],
           'bt_mpc_check_notify_dev_info_state':['get_bth_power_on_comp_callback_interface']}
    asm=[];nm=[]
    for i,(name,targets) in enumerate(edges.items()):
        start=0x1000+i*0x100;nm.append(f'{start:08x} {len(targets)*4:08x} T {name}')
        for j,target in enumerate(targets):asm.append(f' {start+4*j:x}: 000000ef jal ra,ffff <{target}>')
    return '\n'.join(asm),'\n'.join(nm)


GOOD=b'[AUDIOPCM] BOOT model\r\n[AUDIO] STARTUP pcm_startup=ready-gate result=0 armed_us=10 power_us=100 clock_us=1100000 ready_us=1100030 power_status=0 clock_hz=24000000 power_count=1 clock_count=1 irq=0\r\n'


class Startup(unittest.TestCase):
    def test_pair_and_legacy(self):
        self.assertIsNone(paired_startup({'a':{},'b':{}}))
        for policy in ('legacy-delay','ready-gate'):
            self.assertEqual(paired_startup({n:{'pcm_startup':policy} for n in ('a','b')}),policy)
        for values in ((None,'ready-gate'),('ready-gate','legacy-delay'),('guess','guess')):
            with self.assertRaises(ValueError):paired_startup({str(i):{'pcm_startup':v} for i,v in enumerate(values)})
        linked_startup(b'pcm_startup=legacy-delay\0','','','legacy-delay')
        with self.assertRaises(ValueError):linked_startup(b'pcm_startup=legacy-delay\0','',' T ws63_boot_gate_arm','legacy-delay')

    def test_sized_link_boundaries_exclude_data_and_wrong_order(self):
        asm,nm=linked();image=b'pcm_startup=ready-gate\0'
        self.assertTrue(all(linked_startup(image,asm,nm,'ready-gate')['checks'].values()))
        for source,symbols in ((asm.replace('<ws63_boot_gate_poll>','<other>'),nm),
              (asm.replace('1200:','1204:'),nm),
              (asm.replace('1100:', '1104:').replace('1104: 000000ef jal ra,ffff <osal_kthread_create>',
                  '1100: 000000ef jal ra,ffff <osal_kthread_create>'),nm)):
            # Out-of-range data cannot satisfy a missing real instruction.
            source+='\n 1fff: 000000ef jal ra,ffff <ws63_boot_gate_poll>'
            with self.assertRaises(ValueError):linked_startup(image,source,symbols,'ready-gate')
        with self.assertRaises(ValueError):linked_startup(image+image,asm,nm,'ready-gate')

    def test_notifications_are_not_sle_or_hardware_acceptance(self):
        r=startup_observation(GOOD);self.assertTrue(r['pass']);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['boots'][0]['wait_us'],1100020)
        self.assertTrue(startup_observation(GOOD+GOOD)['pass']) # separate hard boots allowed
        self.assertFalse(startup_observation(GOOD+GOOD.split(b'\n',1)[1])['pass'])
        for a,b in ((b'result=0',b'result=-8'),(b'power_count=1',b'power_count=0'),
                    (b'clock_count=1',b'clock_count=2'),(b'power_status=0',b'power_status=7'),
                    (b'clock_hz=24000000',b'clock_hz=0'),(b'ready_us=1100030',b'ready_us=1099999'),
                    (b'ready_us=1100030',b'ready_us=5000010'),(b'irq=0',b'irq=1')):
            self.assertFalse(startup_observation(GOOD.replace(a,b))['pass'],(a,b))
        self.assertFalse(startup_observation(b'')['pass'])


if __name__=='__main__':unittest.main()
