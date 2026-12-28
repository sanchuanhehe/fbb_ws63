import os
import unittest
from rx_event_evidence import CALLBACKS,linked_rx_events,linked_rx_copy,native_rx_events_observation


class RxCopyLink(unittest.TestCase):
    symbols='00001000 00000010 t receive_descriptor\n0010aeb4 A memcpy_s\n'
    assembly='00001000 <receive_descriptor>:\n 1000: 000000ef jal ra,10aeb4 <memcpy_s>\n'

    def test_checked_copy_selected_in_exact_receive_text(self):
        r=linked_rx_copy(self.assembly,self.symbols,True)
        self.assertEqual(r['copy_sites'],[0x1000]);self.assertFalse(r['full_acceptance'])
        ordinary=self.assembly.replace('jal ra,10aeb4 <memcpy_s>','addi zero,zero,0')
        self.assertFalse(linked_rx_copy(ordinary,self.symbols,False)['enabled'])
        with self.assertRaises(ValueError):linked_rx_copy(ordinary,self.symbols,True)
        with self.assertRaises(ValueError):linked_rx_copy(self.assembly,self.symbols,False)

    def test_decoy_outside_text_or_data_label_does_not_supply_copy(self):
        for a,s in ((self.assembly.replace('1000:','1010:'),self.symbols),
            (self.assembly,self.symbols.replace('00000010','00000000')),
            (self.assembly,self.symbols.replace(' t receive',' b receive')),
            (self.assembly,self.symbols+self.symbols)):
            with self.assertRaises(ValueError):linked_rx_copy(a,s,True)

    def test_copy_name_cannot_override_ROM_identity(self):
        for a,s in ((self.assembly.replace('10aeb4 <','10aeb6 <'),self.symbols),
            (self.assembly,self.symbols.replace('0010aeb4','0010aeb6')),
            (self.assembly,self.symbols.replace(' A memcpy_s',' T memcpy_s')),
            (self.assembly,self.symbols+'0010aeb4 A memcpy_s\n')):
            with self.assertRaises(ValueError):linked_rx_copy(a,s,True)

    def test_selection_requires_an_explicit_boolean(self):
        for enabled in (None,1,'yes'):
            with self.assertRaises(ValueError):linked_rx_copy(self.assembly,self.symbols,enabled)


def point(i,side,**values):
    p=dict(i=i,side=side,status=32768 if not side else 0,raw=1440,env_event=14,
        processed=2 if not side else 0,total=3,secondary=1,cursor=side,buffer=0,valid=159,irq=0)
    p.update(values)
    return '[AUDIOPCM] RX_EVENT_POINT '+' '.join(f'{k}={v}' for k,v in p.items())+'\n'


def trace(count=1,overflow=False):
    calls=160 if overflow else count
    ordinals=list(range(1,min(count,20)+1)) if not overflow else list(range(1,21))+[32,64,96,128]
    n=2*len(ordinals);selected=2*(min(calls,20)+calls//32)
    header=(f'[AUDIOCTRL] PARENT_AUTH_RETIRED generation=1 fault=-9 notification_error=0 irq=0\n'
        f'[AUDIOPCM] RX_EVENTS generation=1 result=0 end_calls={calls} data_calls={calls} d5=0 d6=0 d7=0 d8={calls} d9=0 d10={calls} samples={n} skipped={2*calls-selected} overflow={selected-n} invalid_post=0 saturated=0 irq=0\n')
    data=header
    for ordinal in ordinals:
        for kind in (0,1):
            i=(ordinals.index(ordinal))*2+kind
            data+=(f'[AUDIOPCM] RX_EVENT i={i} generation=1 handle=1 event=14 kind={kind} ordinal={ordinal} role=0 info=1 post_owner=1 origin_irq=1 entered_us={1000+i*100} left_us={1050+i*100} irq=0\n'+point(i,0)+point(i,1))
    return (data+f'[AUDIOPCM] RX_EVENTS_END generation=1 samples={n} result=0 irq=0\n').encode()


class RxEvents(unittest.TestCase):
    def test_failed_boot_raw_callback_evidence_is_not_delivery(self):
        r=native_rx_events_observation(b'[AUDIOCTRL] FAIL example\n'+trace(),0)
        self.assertTrue(r['observation_consistent'],r);self.assertFalse(r['full_acceptance'])
        self.assertTrue(r['sample_policy_complete']);self.assertTrue(r['all_sampled_points_complete'])
        self.assertEqual(r['maximum_observed_callback_span_us'],50)
        self.assertEqual(r['samples'][0]['snapshot_difference_mod256'],1)
        self.assertEqual(r['samples'][0]['before']['cursor'],0)
        self.assertEqual(r['samples'][0]['after']['cursor'],1)

    def test_bounded_policy_overflow_stays_explicit(self):
        r=native_rx_events_observation(trace(overflow=True),0)
        self.assertTrue(r['observation_consistent'],r);self.assertFalse(r['sample_policy_complete'])
        self.assertEqual(len(r['samples']),48);self.assertEqual(r['header']['overflow'],2)
        self.assertFalse(r['full_acceptance'])

    def test_retired_owner_has_no_post_dereference_evidence(self):
        raw=trace().replace(b'invalid_post=0',b'invalid_post=1')
        row=raw.splitlines(keepends=True)[2]
        raw=raw.replace(row,row.replace(b'post_owner=1',b'post_owner=0'))
        old=point(0,1).encode();new=point(0,1,status=0,raw=0,env_event=0,processed=0,total=0,secondary=0,cursor=0,buffer=0,valid=0).encode()
        r=native_rx_events_observation(raw.replace(old,new),0)
        self.assertTrue(r['observation_consistent'],r);self.assertFalse(r['all_sampled_points_complete'])

    def test_bad_counts_epochs_order_widths_or_missing_rows_cannot_pass(self):
        raw=trace()
        changes=((b'samples=2',b'samples=3'),(b'skipped=0',b'skipped=1'),(b'd8=1',b'd8=-1'),
            (b'saturated=0',b'saturated=1'),(b'role=0',b'role=1'),(b'kind=0',b'kind=7'),
            (b'ordinal=1',b'ordinal=2'),(b'post_owner=1',b'post_owner=2'),(b'origin_irq=1',b'origin_irq=2'),
            (b'entered_us=1000',b'entered_us=1060'),(b'left_us=1050',b'left_us=999'),
            (b'raw=1440',b'raw=2048'),(b'status=32768',b'status=65536'),
            (b'valid=159',b'valid=16'),(b'secondary=1',b'secondary=16'),
            (b'processed=2',b'processed=256'),(b'event=14',b'event=65536'),(b'irq=0',b'irq=1'))
        for a,b in changes:
            r=native_rx_events_observation(raw.replace(a,b),0)
            self.assertFalse(r['observation_consistent'],(a,b,r));self.assertIsNone(r['maximum_observed_callback_span_us'])
        for line in raw.splitlines(keepends=True):
            self.assertFalse(native_rx_events_observation(raw+line,0)['observation_consistent'])
            self.assertFalse(native_rx_events_observation(raw.replace(line,b''),0)['observation_consistent'])
        lines=raw.splitlines(keepends=True);lines[0],lines[1]=lines[1],lines[0]
        self.assertFalse(native_rx_events_observation(b''.join(lines),0)['observation_consistent'])
        lines=raw.splitlines(keepends=True);lines[2],lines[3]=lines[3],lines[2]
        self.assertFalse(native_rx_events_observation(b''.join(lines),0)['observation_consistent'])
        for role in (True,None,2):
            with self.assertRaises(ValueError):native_rx_events_observation(raw,role)


def link_fixture():
    addresses=dict(zip(CALLBACKS,(0x1000,0x1100,0x1200)))
    addresses.update({'native_'+n:a+0x1000 for n,a in list(addresses.items())})
    addresses.update(evt_task_gle_iob_create=0x1300,parent_auth_retired=0x1400,audio_service_session_rx_events_report=0x1500)
    edges={n:['native_'+n] for n in CALLBACKS};edges['native_evt_task_gle_iob_isr_cbk']=list(CALLBACKS[:2])+['evt_task_gle_iob_start_cbk']
    edges['parent_auth_retired']=['audio_service_session_rx_events_report']
    edges['audio_service_session_rx_events_report']=['audio_service_session_media_quiescent']
    symbols=[];linkmap='';assembly=''
    for name,start in addresses.items():
        if name.startswith('native_'):
            symbols.append(f'{start:08x} T {name}')
            linkmap+=f' .text.{name.removeprefix("native_")}\n                0x{start:x} 0x40 /tmp/libbgtp.a(evt_task_gle_iob.c.obj)\n'
        else:symbols.append(f'{start:08x} 00000040 T {name}')
        assembly+=f'{start:08x} <{name}>:\n'
        if name=='evt_task_gle_iob_create':
            assembly+=f' {start:x}: 0000079f     l.li a5,0x1200\n {start+6:x}: c41c     sw a5,8(s0)\n'
        else:
            if not edges.get(name):assembly+=f' {start:x}: 00000013     addi zero,zero,0\n'
            for i,target in enumerate(edges.get(name,[])):
                assembly+=f' {start+4*i:x}: 000000ef     jal ra,{addresses.get(target,0x9000):x} <{target}>\n'
    return assembly,'\n'.join(symbols)+'\n',linkmap


class RxLink(unittest.TestCase):
    def test_turn_cannot_coexist_with_1440_or_use_the_ordinary_isr(self):
        with self.assertRaisesRegex(ValueError,'cannot share'):
            linked_rx_events('', '', '',True,turn_elf=b'')
        with self.assertRaisesRegex(ValueError,'unexpected TURN'):
            linked_rx_events('', '', '',False,turn_elf=b'')

    @unittest.skipUnless(os.getenv('WS63_TURN_BUILD'),'requires a retained 309 TURN ELF')
    def test_actual_turn_link_and_independent_failures(self):
        from pathlib import Path
        from unittest.mock import patch
        import rx_event_evidence as rx
        import struct
        root=Path(os.environ['WS63_TURN_BUILD'])
        a,s,m=[(root/n).read_text() for n in ('linked.asm','symbols.txt','ws63-audio.map')]
        elf=(root/'ws63-audio.elf').read_bytes()
        with self.assertRaisesRegex(ValueError,'ordinary build'):
            linked_rx_events(a,s,m,False)
        audit=linked_rx_events(a,s,m,False,turn_elf=elf)
        self.assertEqual((audit['vendor_turn_version'],audit['enabled'],audit['full_acceptance']),
                         (1,False,False))
        self.assertEqual(len(audit['edges']),33)
        # Mutate actual linked words and separately the decoder's instruction
        # inputs. Reuse the exact text extents for these negative checks only.
        words=struct.pack('<6I',*audit['dispatch_targets'])
        self.assertEqual(elf.count(words),1)
        wrong=elf.replace(words,words[:16]+words[20:]+words[16:20])
        text=rx._text_bounds(a,s,m,audit['functions'])
        with patch.object(rx,'_text_bounds',return_value=text):
            start,size=audit['functions']['native_evt_task_gle_iob_isr_cbk']
            self.assertEqual((start+size+3)&~3,audit['dispatch_table'])
            from firmware_equivalence import allocated_bytes
            code=allocated_bytes(elf,start,24)
            self.assertEqual(elf.count(code),1)
            bad_code=code[:18]+bytes([code[18]^16])+code[19:]
            with self.assertRaisesRegex(ValueError,'dispatch lui'):
                linked_rx_events(a,s,m,False,turn_elf=elf.replace(code,bad_code))
            if (start+size)%4:
                with self.assertRaisesRegex(ValueError,'dispatch alignment'):
                    linked_rx_events(a,s,m.replace('0x2 ff\n .rodata.evt_task_gle_iob_isr_cbk',
                        '0x2 00\n .rodata.evt_task_gle_iob_isr_cbk'),False,turn_elf=elf)
            with self.assertRaisesRegex(ValueError,'END and 10 RX'):
                linked_rx_events(a,s,m,False,turn_elf=wrong)
            for name,op,args,replace in (
                    ('__wrap_dts_gle_read_cur_clock','addi','a5,a5,12','a5,a5,8'),
                    ('__wrap_dts_gle_read_cur_clock','addi','a5,a5,8','a5,a5,12'),
                    ('evt_task_gle_iob_idle_event_int','li','a1,1','a1,0'),
                    ('native_evt_task_gle_iob_judge_flush','li','a1,0','a1,1'),
                    ('native_evt_task_gle_iob_status','lhu','a4,10(a5)','a4,8(a5)')):
                with self.subTest(name=name,args=args):
                    rows=text[name]['instructions']
                    i=next(i for i,r in enumerate(rows) if r[1:]==(op,args))
                    old=rows[i]
                    try:
                        rows[i]=(old[0],op,replace)
                        with self.assertRaisesRegex(ValueError,'TURN link mismatch'):
                            linked_rx_events(a,s,m,False,turn_elf=elf)
                    finally:
                        rows[i]=old

    def test_exact_text_edges_registration_and_disabled_selection(self):
        a,s,m=link_fixture();r=linked_rx_events(a,s,m,True)
        self.assertEqual(len(r['edges']),8);self.assertEqual(r['registration'],[0x1300]);self.assertFalse(r['full_acceptance'])
        self.assertFalse(linked_rx_events('', '', '',False)['enabled'])
        with self.assertRaises(ValueError):linked_rx_events(a,s,m,False)

    def test_decoy_edges_outside_text_or_bad_alias_and_registration_are_rejected(self):
        a,s,m=link_fixture()
        for bad_a,bad_s,bad_m in ((a.replace('1000:','9000:'),s,m),
            (a.replace('a5,0x1200','a5,0x2200'),s,m),(a.replace('a5,8(s0)','a5,12(s0)'),s,m),
            (a,s,m.replace('0x2200 0x40','0x2200 0x4')),
            (a,s.replace('00002000 T native_evt_task_gle_iob_evt_cbk','00001000 T native_evt_task_gle_iob_evt_cbk'),m.replace('0x2000 0x40','0x1000 0x40'))):
            with self.assertRaises(ValueError):linked_rx_events(bad_a,bad_s,bad_m,True)

    def test_overlay_option_rejects_unowned_scope_before_output(self):
        import tempfile
        from pathlib import Path
        from prepare_overlay import prepare
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'unused'
            for kwargs in ({'rx_event_observation':True},{'rx_event_observation':1},
                           {'rx_event_observation':True,'standard_llcp':True}):
                with self.assertRaises(ValueError):prepare(out,**kwargs)
                self.assertFalse(out.exists())
