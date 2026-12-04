import unittest
import struct
from startup import isolated_host_binding,paired_startup,linked_boot_tasks,linked_startup,startup_observation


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
    def test_isolated_control_host_is_correlated_within_one_boot(self):
        ready = b'[AUDIOCTRL] READY node=1 client=1 server=1 host_tid=12\r\n'
        ssap = b'[AUDIOCTRL] BOUND lcid=0 generation=1 host_tid=12\r\n'
        llcp = b'[AUDIOCTRL] LLCP_BOUND acb=0 role=0 generation=1 host_tid=12\r\n'
        expected = dict(acb=0, role=0, tid=12)
        self.assertEqual(isolated_host_binding(ready + ssap + llcp, 1), expected)
        self.assertEqual(isolated_host_binding(ready + llcp + ssap, 1), expected)
        for capture in (ssap + llcp, ready + llcp, ready + ssap, ssap + ready + llcp,
                        ready * 2 + ssap + llcp, ready + ssap + llcp + llcp.replace(b'role=0', b'role=2'),
                        ready + ssap + llcp.replace(b'host_tid=12', b'host_tid=13'),
                        ready + ssap.replace(b'generation=1', b'generation=2') + llcp,
                        (ready + ssap + llcp).replace(b'host_tid=12', b'host_tid=0'),
                        (ready + ssap + llcp).replace(b'host_tid=12', b'host_tid=129'),
                        ready.replace(b'node=1', b'node=2') + ssap + llcp):
            self.assertIsNone(isolated_host_binding(capture, 1), capture)

    def test_pair_and_legacy(self):
        self.assertIsNone(paired_startup({'a':{},'b':{}}))
        for policy in ('legacy-delay','ready-gate'):
            self.assertEqual(paired_startup({n:{'pcm_startup':policy} for n in ('a','b')}),policy)
        for values in ((None,'ready-gate'),('ready-gate','legacy-delay'),('guess','guess')):
            with self.assertRaises(ValueError):paired_startup({str(i):{'pcm_startup':v} for i,v in enumerate(values)})
        self.assertIsNone(paired_startup({n:{'sle_only_boot_version':2} for n in ('a','b')}))
        for values in ((0,1),(1,2),(False,False),(3,3)):
            with self.assertRaises(ValueError):paired_startup({str(i):{'sle_only_boot_version':v} for i,v in enumerate(values)})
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

    def test_boot_table_uses_actual_file_backed_rows_and_entry_addresses(self):
        tasks={'app':'app_main','log':'log_main','bt':'bt_thread_handle',
               'bt_sdk':'bt_acore_task_main','bth_sdk':'sdk_msg_thread',
               'bt_service':'btsrv_task_body','at':'uapi_at_msg_main'}
        data=bytearray(0x300);data[:7]=b'\x7fELF\x01\x01\x01'
        struct.pack_into('<I',data,32,52);struct.pack_into('<HH',data,46,40,2)
        struct.pack_into('<10I',data,92,0,1,6,0x1000,0x100,0x200,0,0,4,0)
        sections='[1] .text PROGBITS 00001000 000100 000200 00 AX 0 0 4'
        symbols=['00001000 00000070 t g_app_tasks','00001200 00000008 T main']
        for i,(name,entry) in enumerate(tasks.items()):
            text=0x180+i*16;data[text:text+len(name)]=name.encode()
            address=0x1300+i*4
            symbols.append(f'{address:08x} 00000004 t {entry}')
            struct.pack_into('<4I',data,0x100+i*16,text+0xf00,2048,4,address)
        assembly='1200: 000000ef jal ra,1400 <init_dev_addr>\n1204: 000000ef jal ra,1500 <cmu_xo_trim_init>'
        for i,name in enumerate(('wifi_host_task','radar_driver_task','radar_feature_task')):
            address=0x1600+i*4
            symbols.append(f'{address:08x} 00000004 t {name}')
            assembly+=f'\n{address:x}: 00008067 ret'
        nm='\n'.join(symbols)
        r=linked_boot_tasks(bytes(data),sections,assembly,nm,sle_only=True)
        self.assertEqual([(t['name'],t['symbol']) for t in r['tasks']],list(tasks.items()))
        with self.assertRaises(ValueError):linked_boot_tasks(bytes(data),sections,assembly,nm,sle_only=False)
        with self.assertRaises(ValueError):linked_boot_tasks(bytes(data),sections,assembly,nm.replace('wifi_host_task','unrelated'),sle_only=True)
        with self.assertRaises(ValueError):linked_boot_tasks(bytes(data),sections,assembly.replace('jal','lw'),nm,sle_only=True)
        struct.pack_into('<I',data,0x10c,0x1304)  # valid function, wrong boot duty
        with self.assertRaises(ValueError):linked_boot_tasks(bytes(data),sections,assembly,nm,sle_only=True)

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
