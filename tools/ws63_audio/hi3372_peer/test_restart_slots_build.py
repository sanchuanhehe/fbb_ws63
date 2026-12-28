"""Python-only. Closed RQ01 public metadata. Simulated stage/link inputs, no SDK, shell, signer or hardware."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import contextlib, hashlib, json, tempfile, unittest
import build as b
from sdu import check_link as link
import flash_span

A = Path('artifacts/ws63-audio/hi3372-restart-queue-sdk-20261228/bounded')
if not A.is_dir():
    raise unittest.SkipTest("closed RQ01 SDK package required")
M = json.loads((A/'manifest.json').read_bytes())
D = json.loads((A/'dispatch-link.json').read_bytes())
BT = next(v for k,v in M['sdk'].items() if k.endswith('/bt_signed.bin'))
CFG = dict(target_309_address='026300000309', native_label_control=True, stock_acb_offset=True,
           stock_acb_offset_phase_control=True, stock_peer_schedule_control=True, stock_peer_gfsk_2m=True,
           host_sdu=True, peer_control=True, native_media=True, rx_lead=True, tx_dispatch=True,
           retire_host_drop=True, check_group_install=True, member_clock=True, member_remote_features=True,
           media_restart=True, restart_queue=True)
FLAGS = dict(native_media=True, first_tx=True, fault_group=True, tx_handoff=True, tx_dispatch=True,
             retire_host_drop=True, media_restart=True, restart_queue=True)
SLOT = 'hi3372_restart_slots'
FT2 = 'hi3372_ft2_events'
SED = 'hi3372_ft2_sed'
BASE = Path(__file__).resolve().parent

class Slots(TestCase):
    def test_reject_conflicts(self):
        with patch.object(b,'sha',return_value=BT), patch.object(b.subprocess,'run',side_effect=AssertionError):
            for change in [{k:False} for k in CFG if k!='target_309_address']+[
                {k:True} for k in ('member_events','member_history','member_queue','member_auth','ccm_selector',
                    'native_incoming_control','native_standard_create','standard_fixed_group','local_label_update',
                    'observe_incoming_label','ssap_db','local_feature_control')]+[
                dict(parent_protection=1),dict(target_309_address='026300000002')]:
                with self.subTest(change=change), self.assertRaises(ValueError):
                    b.build(BASE/'absent',BASE/'not-created',1,**(CFG|change),restart_slots=True)
        with patch.object(link.subprocess,'check_output',side_effect=AssertionError):
            for k in FLAGS:
                with self.subTest(flag=k), self.assertRaises(ValueError):
                    link.check(None,None,**(FLAGS|{k:False}),restart_slots=True)

    def test_partition(self):
        signed=(A/'application_signed.bin').read_bytes()
        self.assertEqual(hashlib.sha256(signed).hexdigest(),
                         'f0982e6bb30392d8ee506b364e1e6f8477dc73ffdd4ce7e7176d326d690a4fab')
        d=b._restart_slot_profile(signed)
        self.assertEqual((d['sectors'],d['tail_bytes'],d['partition_bytes'],d['signed_bytes']),(296,288,0x1e0000,1212128))
        for bad in (signed[:-1], signed+b'x', signed[:-1]+bytes([signed[-1]^1]), b'', bytes(0x1e0001)):
            with self.assertRaises(ValueError): b._restart_slot_profile(bad)
        # Geometry only. No signed candidate fabricated by this test.
        with patch.object(flash_span,'signed_image'):
            for n, pages, remaining in [(296*4096,296,0),(296*4096+1,297,4095),(0x1e0000,480,0)]:
                d=b._restart_slot_profile(bytes(n))
                self.assertEqual((d['sectors'],d['tail_bytes']),(pages,remaining))
            with self.assertRaises(ValueError): b._restart_slot_profile(bytes(0x1e0001))

    def stage(self,active,ft2=False,p0=False,phase=False,edge=False):
        # Stage just the injected defines. Product source copies, commands, signing, map and object IO are stand-ins.
        with tempfile.TemporaryDirectory() as d, contextlib.ExitStack() as stack:
            root=Path(d); stage=root/'stage'; out=root/'out'
            main=stage/'application/melody/demo_bmic_rx/main'
            main.mkdir(parents=True); (stage/'tools/bin').mkdir(parents=True)
            digest=M['original_archives']|{'bt_signed.bin':BT,'sle_device_discovery.h':M['native_discovery_header'],
                    'sle_connection_manager.h':M['native_connection_header']}
            def copy(_,dst):
                if dst.parent==main: dst.touch()
            def cmd(args, **kw):
                if isinstance(args[1],str) and args[1].endswith('check_link.py'):
                    self.assertEqual('--restart-slots' in args,active)
                    self.assertEqual([s for s in args if s.startswith('--')],['--'+k.replace('_','-') for k in FLAGS]+
                                     (['--restart-slots'] if active else [])+(['--stock-peer-ft2-2m'] if ft2 else [])+
                                     (['--first-phase'] if phase else [])+(['--restart-edge'] if edge else []))
                else:
                    self.assertTrue(args[0]=='rsync' or args[1]=='build.py' or args[1].endswith('change_sign_cfg.py'))
            fake=stack.enter_context(patch.object(b.subprocess,'run',side_effect=cmd))
            stack.enter_context(patch.object(b.tempfile,'TemporaryDirectory',return_value=contextlib.nullcontext(stage)))
            stack.enter_context(patch.object(b,'sha',side_effect=lambda p:digest.get(p.name,'stub')))
            stack.enter_context(patch.object(b.shutil,'copyfile',side_effect=copy))
            stack.enter_context(patch.object(b,'compile_in'))
            inject=stack.enter_context(patch.object(b,'add_at'))
            with patch.object(b,'build_in') as dispatch:
                b.build(root/'absent',out,1,**(CFG|dict(restart_slots=active,stock_peer_gfsk_2m=not ft2,
                                                        stock_peer_ft2_2m=ft2 and not p0,stock_peer_ft2_2m_p0=p0,
                                                        first_phase=phase,restart_edge=edge)))
            phy=[x.args for x in inject.call_args_list if 'HI3372_STOCK_PEER_FT2_2M' in x.args[-1]]
            self.assertEqual([args[0].name for args in phy], ['peer_iso_group.c'] if ft2 else [])
            if ft2:self.assertEqual('_P0 1' in phy[0][-1],p0)
            for tag,files in [('RESTART_SLOTS',{'peer_local_audio','peer_iso_group'} if active else set()),
                              ('RESTART_QUEUE',{'peer_local_audio'}), ('FT2_SED',{'peer_local_audio'} if ft2 else set()),
                              ('FT2_SYNC64',{'peer_local_audio'} if phase else set()),
                              ('FIRST_PHASE',{'peer_local_audio'} if phase else set()),
                              ('RESTART_EDGE',{'peer_local_audio'} if edge else set())]:
                self.assertEqual({p.stem for p in main.glob('*.c') if '#define HI3372_'+tag+' 1\n' in p.read_text()},files)
            self.assertIs(dispatch.call_args.args[-1],active)
            self.assertEqual((main/'peer_first_phase.h').exists(),phase)
            # Mock map for the build driver only. The layout/malformed witness checks run separately.
            with (A/'application.map').open() as records:
                names='\n'.join(parts[-1] for line in records if (parts:=line.split()) and
                              parts[-1].startswith(('hi3372_','__wrap_','sle_', 'share_', 'ssaps_', 'gle_')))
            if phase:names+='\nhi3372_first_phase'
            if edge:names+='\nhi3372_restart_probe'
            frozen={k:(A/k).read_bytes() for k in ('application.bin','application_signed.bin')}
            with patch.object(Path,'read_bytes',autospec=True,side_effect=lambda p:frozen[p.name]), \
                 patch.object(Path,'read_text',return_value=names+('\n'+SLOT if active else '')+('\n'+FT2+'\n'+SED if ft2 else '')):
                b.build_in(*dispatch.call_args.args,**dispatch.call_args.kwargs)
            self.assertEqual(fake.call_count,4)
            return json.loads((out/'manifest.json').read_bytes())

    def test_old_and_new_driver(self):
        a,both=self.stage(False),self.stage(True)
        self.assertEqual(a['media_restart'],M['media_restart'])
        self.assertNotIn('restart_slots',a)
        self.assertEqual(a['restart_queue'],both['restart_queue'])
        self.assertEqual(both['media_restart'],a['media_restart']|dict(version=2,tx_psn_base=[0,None]))
        self.assertEqual(both['restart_slots']['bytes'],64)
        self.assertEqual(set(both['overlay'])-set(a['overlay']),{'flash_span.py','fota.py','sdu/check_link.py'})

    def test_ft2(self):
        with patch.object(b,'sha',return_value=BT), patch.object(b.subprocess,'run',side_effect=AssertionError):
            c=CFG|dict(stock_peer_gfsk_2m=False,stock_peer_ft2_2m=True,restart_slots=True)
            for change in [{k:False} for k in c if k not in ('target_309_address','stock_peer_ft2_2m','stock_peer_gfsk_2m')]+[
                {k:True} for k in ('stock_peer_ft2_2m_p0','stock_peer_gfsk_2m','member_events','local_label_update',
                                    'native_incoming_control','native_standard_create','standard_fixed_group')]:
                with self.subTest(change=change), self.assertRaises(ValueError):
                    b.build(BASE/'absent',BASE/'not-created',1,**(c|change))
        before,after=self.stage(True),self.stage(True,True)
        self.assertNotIn('ft2_events',before)
        p0=self.stage(True,True,True)
        self.assertEqual(p0,after|dict(stock_peer_phy_control=after['stock_peer_phy_control']|dict(pilot=0)))
        self.assertEqual(after['stock_peer_phy_control'],dict(frame=1,bandwidth=1,mcs=6,pilot=2,scope='pre_installation'))
        self.assertEqual(after['ft2_events']['symbol'],FT2)
        self.assertEqual(after['ft2_sed']['symbol'],SED)
        for k in before.keys()-{'stock_peer_phy_control'}:
            self.assertEqual(before[k],after[k],k)
        rs='600184c8 00000040 b '+SLOT
        ft='60018508 00000060 b '+FT2
        sed='60018568 00000060 b '+SED
        layout=self.layout(True,[rs,ft,sed],True)
        self.assertEqual(layout[FT2],dict(address='0x60018508',size=96))
        self.assertEqual(layout[SED],dict(address='0x60018568',size=96))
        for active,on,rows in [(True,False,[rs,ft,sed]),(True,True,[rs]),(False,True,[ft,sed]),
                               (True,True,[rs,ft]),(True,True,[rs,sed]),(True,True,[rs,ft,ft,sed]),
                               (True,True,[rs,ft,sed.replace('60 b ','58 b ')]),
                               (True,True,[rs,ft.replace('60 b ','58 b '),sed])]:
            with self.assertRaises(ValueError):self.layout(active,rows,on)

    def test_first_phase(self):
        for active,ft2 in ((False,False),(True,False),(True,True)):
            with self.assertRaises(ValueError):self.stage(active,ft2,phase=True)
        p0=self.stage(True,True,True)
        ph=self.stage(True,True,True,True)
        self.assertEqual(ph,p0|dict(overlay=p0['overlay']|{'peer_first_phase.h':'stub'},
            ft2_sed=p0['ft2_sed']|dict(version=2),first_phase=dict(version=1,bytes=536,
            symbol='hi3372_first_phase',points=[1,9,250,270,290],first_window_only=True,lead_us=400000)))
        rows=['600184c8 00000040 b '+SLOT,'60018508 00000060 b '+FT2,'60018568 00000060 b '+SED]
        extra='600185c8 00000218 b hi3372_first_phase'
        self.assertEqual(self.layout(True,rows+[extra],True,True)['hi3372_first_phase']['size'],536)
        for more in [[],[extra,extra],[extra.replace('218','210')]]:
            with self.assertRaises(ValueError):self.layout(True,rows+more,True,True)
        with self.assertRaises(ValueError):self.layout(True,rows+[extra],True)

    def test_edge(self):
        with self.assertRaises(ValueError):self.stage(True,True,True,False,True)
        ph=self.stage(True,True,True,True)
        self.assertEqual(self.stage(True,True,True,True,True),ph|dict(restart_probe=dict(
            version=2,bytes=248,symbol='hi3372_restart_probe',attempts=2,limit_us=2000,second_window_only=True)))
        rows=['600184c8 00000040 b '+SLOT,'60018508 00000060 b '+FT2,'60018568 00000060 b '+SED,
              '600185c8 00000218 b hi3372_first_phase']
        probe='600187e0 000000f8 b hi3372_restart_probe'
        self.assertEqual(self.layout(True,rows+[probe],True,True,True)['hi3372_restart_probe']['size'],248)
        for more in [[],[probe,probe],[probe.replace('0f8','0f4')],[probe.replace('7e0','7e4')]]:
            with self.assertRaises(ValueError):self.layout(True,rows+more,True,True,True)
        with self.assertRaises(ValueError):self.layout(True,rows+[probe],True,True)

    def layout(self,active,extra,ft2=False,phase=False,edge=False):
        # Synthesized llvm text for shape and size only. No claim about new executable instructions.
        symbols={n:(d['address'][2:],'b') for n,d in D['native_layout'].items()}
        symbols.update({n:(addr,'T') for addr,n in D['fault_retirement']})
        symbols.update({x['handler']:(x['address'][2:],'T') for x in D['registrations']})
        sizes=[f"{z['address'][2:]} {z['size']:08x} b {n}" for n,z in D['native_layout'].items()]+extra
        def read(args,**kw):
            if args[0].name=='llvm-nm':
                if '--print-size' in args:return '\n'.join(sizes)
                return '\n'.join([f'{a} {kind} {n}' for n,(a,kind) in symbols.items()]+
                    [' '.join(row.split()[0:1]+row.split()[2:]) for row in extra])
            name=args[-2].split('=')[-1]
            for reg in D['registrations']:
                if name==reg['producer']:
                    addr=int(reg['address'],16)
                    return f'lui a1, {addr>>12}\naddi a1, a1, {addr&4095}\njal ra, 0x1 <fsm_event_func_external>'
            edges=D['path_calls'].get(name,[])
            if active:
                if name=='hi3372_local_duplex':edges=edges+['bind_restart_slots']
                if phase and name=='hi3372_local_duplex':edges=edges+['first_phase_origin','phase_snapshot']
                if name=='bind_restart_slots':edges=['queue_fields','hi3372_peer_media_slots_locked']
                if name=='hi3372_peer_media_slots_locked':edges=['hi3372_peer_media_drained_locked']
            if name=='__wrap_hci_data_send':edges=['handoff_owner_locked']+edges
            if name=='hi3372_peer_iso_group_retire':edges=edges[:2]+[n for _,n in D['fault_retirement']]
            return '\n'.join('jal ra, 0x'+symbols.get(n,('1',))[0]+' <'+n+'>' for n in edges)
        with patch.object(link.subprocess,'check_output',side_effect=read), \
             patch.object(link,'return_path',return_value=D['host_return']), \
             patch.object(link,'checked_owner_route',return_value=D['parent_route']), \
             patch.object(link,'dispatch_registration',return_value={}):
            return link.check(A/'application.elf',BASE,**FLAGS,restart_slots=active,stock_peer_ft2_2m=ft2,
                              first_phase=phase,restart_edge=edge)['native_layout']

    def test_slot_symbol(self):
        good='600184c8 00000040 b '+SLOT
        self.assertEqual(self.layout(False,[]),D['native_layout'])
        self.assertEqual(self.layout(True,[good]),D['native_layout']|{SLOT:dict(address='0x600184c8',size=64)})
        for active,rows in [(False,[good]),(True,[]),(True,[good,good]),(True,[good.replace(' b ',' D ')]),
                            (True,[good.replace('00000040','0000003c')])]:
            with self.subTest(active=active,rows=rows),self.assertRaises(ValueError):self.layout(active,rows)
if __name__=='__main__':
    unittest.main()
