"""Synthetic fixtures only. No hardware observation or RF truth."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import channel_map_evidence as maps
import gfsk2m_evidence as gf
from test_channel_map_evidence import (CENTRES, FULL, PARENT, WIRE, evidence,
                                       parent_line, vendor_evidence)

PLAN = '0101b4be000050001a007d007d00010000000000002456341256341200f5400114102700710247394a830611555555005555550001016807'


def expected(node):
    return dict(gf.REQUIRED, node=node, pcm_format=gf.FORMAT)


def map_trace(node):
    role = node-1
    reserve = 3250 + 500*role
    raw = evidence(node,CENTRES,CENTRES,revision=1).replace(WIRE.encode(),PLAN.encode())
    raw = raw.replace(b'reservation=5750',f'reservation={reserve}'.encode()).replace(
        b'span=6000',f'span={reserve+250}'.encode())
    transition = parent_line(node,1,48000)
    actual = transition.split(' old=')[0]+f' old={PARENT} new={PARENT} irq=0\n'
    ident = f'version=1 parent=1 child=1 role={role} handle=3 installation=9'
    binding = (f'[AUDIOCTRL] FIRST_MAP_BIND {ident} valid=1 bound_parent=1 acb=0 head=1 revision=1 '
        f'effective=48000 begin=48820 begin_fine=20 remote=48820 remote_fine=20 span={reserve+250} ref=2 age=100 map={FULL} irq=0\n')
    raw = raw.replace(transition.encode(),(binding+actual+actual.replace('PARENT_MAP_TRANSITION','FIRST_PARENT_MAP')).encode())
    return raw+f'[AUDIOCTRL] PCM_GFSK2M_MAP {ident} policy=1 irq=0\n'.encode()


def radio(plan):
    h, wire = plan['header'], maps.pcm_gfsk2m_wire(plan['plan']['wire'])
    role, handle = h['role'], h['handle']
    coarse = wire['instant'] + 1000*role
    anchor = coarse - 4*role
    sync = gf.encode(wire['first_id'],0)
    reserve = 26+4*role
    fields = f'expected_ref=10 current_ref=11 expected_coarse={coarse} expected_fine=0 projected_coarse={coarse} projected_fine=0'
    lines = [
        'OPEN_PREFLIGHT generation=1 epoch=1 checks=1 reference=10 entered_us=200 observed_us=150 sampled_us=250 result=0',
        f'PHY_OBSERVE result=0 generation=1 profile=2 checks=260 mismatches=0 format_tx=0 format_rx=0 bw_tx=1 bw_rx=1 sed92=257 sed126=0 sed154=256 sed168=0 sync0={sync&65535} sync1={sync>>16} sync2=0 sync3=0 handle={handle}',
        f'PCM_GFSK2M_CRC version=1 generation=1 epoch=1 handle={handle} result=0 valid=3 before_event=0 after_event=0 before=555555 after=555555 latest=555555 checks=262 diff=0 saturated=0',
        f'RADIO_BUDGET result=0 generation=1 handle={handle} checks=260 role={role} valid=1 env_group=80 env_event=26 env_first=13 env104={reserve} env108={reserve} env_events=1 sed100=26 sed156=13 sed98=4353 sed62=1 sed91=0',
        f'PUBLICATION_GUARD generation=1 epoch=1 result=0 checks=2 stage=6 published=1 expected_ref=10 current_ref=11 anchor={anchor} clock={anchor-1600} lead=1600 '+fields.split('current_ref=11 ')[1],
        f'PRECONSTRUCT_REFERENCE version=1 generation=1 epoch=1 result=0 reason=0 {fields} final_reason=0',
        'PRECONSTRUCT_RETRY version=1 generation=1 epoch=1 count=0 first_result=0 first_reason=0 expected_ref=0 current_ref=0 expected_coarse=0 expected_fine=0 projected_coarse=0 projected_fine=0']
    return (''.join(f'[AUDIOPCM] {line} irq=0\n' for line in lines)+
        f"[AUDIOCTRL] PCM_GFSK2M_MAP version=1 parent=1 child=1 role={role} handle={handle} installation={h['installation']} policy=1 irq=0\n").encode()


def radio_trace(plan):
    role = plan['header']['role']
    instant = plan['plan']['anchor']
    return (f'[AUDIOPCM] OPEN_TIMING generation=1 epoch=1 role={role} radio_profile={gf.PROFILE} iob_open_lead_events=20 seen={29 if role else 31} queued_us=100 proposed_us={0 if role else 200} accepted_us=300 constructed_us=400 ready_us=500 reference={0 if role else 47200} instant={instant} irq=0\n'
        '[AUDIOPCM] EVENT type=0 op=5 \n[AUDIOCTRL] PCM_CONFIG_CLOSE \n[AUDIOCTRL] CHANNEL_MAP_SCOPE \n').encode()+radio(plan)+b'[AUDIOCTRL] RETIRED_DETAIL_SCOPE \n'


def mapped(node):
    # Isolate the map contract; complete v2 retirement is checked separately.
    e = expected(node)
    del e['pcm_retired_report_version']
    return maps.board(map_trace(node),e)


class FirstNative(unittest.TestCase):
    def test_checked_layout_selects_only_business_bytes(self):
        rows = [dict(kind=k, generation=1, epoch=k, ticket=1-k, length=320, raw=324,
                     counter=14, event=14, status=0x8080, control=0,
                     bytes_hex='ab'*320+'deadc0de'*2) for k in (0,1)]
        raw = bytearray(196)
        raw[5],raw[15],raw[64],raw[70],raw[76] = 15,20,14,14,14
        good = raw.hex()
        captures = {'5':bytes(28).hex(),'7':good,'0':bytes(72).hex(),'1':good}
        mem = dict(pd=1,block=8,original=10,offset=12)
        packet = dict(observation_pass=True,captures=captures,memory=mem)
        board = dict(node=1,suite={},checks=dict.fromkeys(('declared','child','mapped','physical','service','suite'),True),
            legacy_pcm_checks=dict(pcm_callback_digests=True),retired=dict(callback_samples=[{}]),
            envelopes=dict(checks=dict.fromkeys(('same_installation','first_tx','tx_capture','rx_capture','rx_first_four'),True)))
        with patch.object(gf.pcm,'native_layout_observation',return_value=dict(complete=True,records=rows)), \
             patch.object(gf.pcm,'native_tx_envelope_observation',return_value=packet), \
             patch.object(gf.pcm,'native_rx_envelope_observation',return_value=packet):
            sample = gf._first_native(b'',board)
            self.assertEqual(sample['rx'][1],bytes([0xab])*320)
            self.assertNotIn('captures',sample['tx'][0])
            for row,k,v in ((rows[1],'epoch',2),(rows[0],'ticket',2),(rows[1],'generation',2),
                            (rows[0],'event',13),(rows[0],'raw',320),(rows[1],'length',318),
                            (captures,'1',good[:30]+'00'+good[32:]),(captures,'7',good[:152]+'0f'+good[154:]),
                            (packet,'observation_pass',False),(board['checks'],'suite',False)):
                with self.subTest(field=k), patch.dict(row,{k:v}), self.assertRaises(ValueError):
                    gf._first_native(b'',board)

    def test_direction_and_content_cannot_be_inferred_from_the_event(self):
        for n,base,crc in ((1,0x1001,'b9a27f3a'),(2,0x8002,'c5e02d30')):
            ramp = b''.join((base+i).to_bytes(2,'little') for i in range(160))
            tx = dict(B=8,P0=10,F=12,D=12,pd24=324,group=14,bases=[14,14],selector=0x1400)
            rx = dict(group=14,bases=[14,14],selector=0x1400,pd26=0x2890)
            cb = dict(frame=0,sequence=14,crc32=crc)
            def match(node=n,payload=ramp):
                return gf._compare_native(node,dict(tx=(tx,ramp)),dict(rx=(rx,payload),callback=cb))['matched']
            self.assertTrue(match())
            self.assertFalse(match(3-n))
            self.assertFalse(match(payload=ramp[:178]+bytes([ramp[178]^1])+ramp[179:]))
            for row,k,v in ((tx,'F',10),(tx,'D',14),(tx,'pd24',320),(rx,'pd26',320<<5),
                            (tx,'group',13),(rx,'selector',0),(rx,'bases',[14,15]),
                            (cb,'sequence',13),(cb,'crc32','ffffffff'),(cb,'frame',1)):
                with self.subTest(field=k), patch.dict(row,{k:v}):
                    self.assertFalse(match())

    def test_no_join_without_bound_peers(self):
        with tempfile.TemporaryDirectory() as name:
            r = gf.campaign(Path(name),first=True)
            self.assertFalse(r['first_native']['matched'])
            self.assertEqual(r['first_native']['directions'],{})
            self.assertFalse(r['strict_pass'])


class SignedPhase(unittest.TestCase):
    def test_original_downcounter_crosses_wrap(self):
        m = gf.maps.MASK
        # The map describes local tick -1, while the first raw RX counter
        # describes local tick 0 with 123 us left on a 125 us downcounter.
        row = dict(event=0,scheduled=0,n=1,local=0,fine=5,remote=m,remote_fine=0,
                   ref=8,age_us=200,rx=0,rx_fine=123,rx_timestamp_valid=True)
        edge = dict(local=0,local_fine=5,begin=m,begin_fine=5,counter=0,
                    remote=m,remote_fine=0,ref=8,age=200)
        item = gf._descriptor_phase(row,[edge],0,80)
        self.assertEqual(item,dict(event=0,reference=8,startup_bound=True,
                                  from_event_us=-3,event_offset_us=0,phase_us=-3))
        for bad in (dict(edge,ref=0),dict(edge,age=199),dict(edge,begin=0),dict(edge,begin_fine=6)):
            with self.assertRaises(ValueError): gf._descriptor_phase(row,[bad],0,80)
        for bad in (dict(row,n=2),dict(row,rx_timestamp_valid=False),dict(row,scheduled=1)):
            with self.assertRaises(ValueError): gf._descriptor_phase(bad,[edge],0,80)

    def test_sparse_after_wrap_is_not_bound_to_startup(self):
        row = dict(event=31,scheduled=31,n=32,local=gf.maps.MASK,fine=10,remote=31*80-2,remote_fine=0,
                   ref=42,age_us=400,rx=0,rx_fine=12,rx_timestamp_valid=True)
        item = gf._descriptor_phase(row,[],gf.maps.MASK,80)
        self.assertEqual(item['phase_us'],125+125-12-10)
        self.assertFalse(item['startup_bound'])

    def test_negative_task_reference_not_wrapped_or_reversed_twice(self):
        row = dict(group_start=0,delivery=0,delivery_fine=0)
        ref = dict(sequence=17,event=38,remote=0,local=gf.maps.MASK,fine=5,
                   interval=80,observed_us=98000,role=1)
        stamp = dict(reference=17,raw=gf.maps.MASK,raw_fine=2,phase_us=-3)
        capture = dict(before_us=100000,after_us=100004,local_tick=0,remote=0,remote_fine=120)
        self.assertEqual(gf._prefix_phase(row,stamp,capture,ref),-3)
        for bad in (dict(stamp,reference=16),dict(stamp,raw_fine=123),dict(stamp,phase_us=9997)):
            with self.assertRaises(ValueError): gf._prefix_phase(row,bad,capture,ref)
        with self.assertRaises(ValueError): gf._prefix_phase(row,stamp,dict(capture,remote=1),ref)

    def test_pair_rejects_partial_or_foreign_owners(self):
        pair = dict(capture_complete=True,comparison=dict(checks=dict(maps=True)),
                    inputs={'23121301':dict(matched=False)})
        self.assertFalse(gf.receive_phase(pair,{})['replayed'])
        self.assertFalse(gf.receive_phase({}, {})['replayed'])


class ProfileFence(unittest.TestCase):
    def test_suite_is_paired_and_cannot_be_relabelled(self):
        from gfsk2m_profile import installed_profile,pair_profile
        m={n:dict(expected(n),pcm_gfsk2m_ac1_version=1,control_node=n) for n in (1,2)}
        self.assertTrue(pair_profile(m))
        for change in (expected(2),*(dict(m[2],pcm_gfsk2m_ac1_version=v) for v in [False,True,2,0,None,'1']),
                       dict(m[2],vendor_ac1_version=1)):
            with self.assertRaises(ValueError):pair_profile({1:m[1],2:change})
        base=gf.PROFILE.encode()+b'[AUDIOCTRL] PCM_GFSK2M_MAP version=1 [AUDIOPCM] PCM_GFSK2M_CRC version=1 '
        names=[b'[AUDIOCTRL] PCM_GFSK2M_'+k+b' version=1 ' for k in (b'SUITE',b'SELECTORS',b'POLICY')]
        for n in (1,2):
            markers=names[:n+1]
            valid=base+b''.join(markers)
            installed_profile(m[n],valid)
            log=valid+b'[AUDIOPCM] CONTROL_JOURNAL version=2 [AUDIOPCM] CONTROL_JOURNAL_END version=2 '
            marked=dict(m[n],pcm_gfsk2m_stop_journal_version=1)
            with self.assertRaises(ValueError):installed_profile(m[n],log)
            with self.assertRaises(ValueError):installed_profile(marked,valid)
            if n==1:
                with self.assertRaises(ValueError):installed_profile(marked,log)
            else:
                installed_profile(marked,log)
                self.assertTrue(pair_profile({1:m[1],2:marked}))
                for val in (0,2,True,False,'1',None):
                    with self.assertRaises(ValueError):
                        installed_profile(dict(marked,pcm_gfsk2m_stop_journal_version=val),log)
            with self.assertRaises(ValueError):installed_profile(dict(expected(n),control_node=n),valid)
            for bad in [valid+names[2],base,valid.replace(b'version=1',b'version=2'),
                        *(valid.replace(tag,b'') for tag in markers)]:
                with self.assertRaises(ValueError):installed_profile(m[n],bad)

    def test_same_authenticated_parent_and_child_selector_observations(self):
        for node in (1,2):
            p='[AUDIOCTRL] '
            lines=['PAIR_REMOVE_CONFIRMED api=0', 'READY node=%d'%node,
                   f'PARENT_AUTH_REQUEST generation=1 conn=8 acb=2 initiator={2-node} accepted=1 irq=0',
                   f'PCM_GFSK2M_SUITE version=1 generation=1 node={node} conn=8 acb=2 cipher=1 kdf=1 integrity=0 protection=3840 irq=0',
                   'PARENT_MATERIAL_READY generation=1','PARENT_AUTH_CONFIRMED generation=1',
                   f'PCM_GFSK2M_SELECTORS version=1 generation=1 epoch=1 acb=2 iob=3 role={node-1} parent=5120 child=5120 checks=101 diffs=0 irq=0',
                   'CHILD_CRYPTO_RETIRED result=0']
            policy='PCM_GFSK2M_POLICY version=1 generation=1 query=1c07 status=0 masks=01010302 readback=1 irq=0'
            if node==2:lines.insert(1,policy)
            data=''.join(p+line+'\r\n' for line in lines).encode()
            auth=dict(generation=1,conn=8,acb=2,auth=1,encrypted=1,auth_seen=1,pair_seen=1,
                      protection=3840,api=0,auth_status=0,pair_status=0,irq=0)
            material=dict(generation=1,acb=2,algorithm=0,key_seen=1,iv_seen=1,sealed=1,irq=0)
            child=dict(observation_pass=True,records=dict(child=dict(epoch=1,acb=2,iob=3,task_checks=100),
                                                         auth=auth,material=material))
            self.assertTrue(gf.suite_selection(data,node,child)['observation_pass'])
            for before,after in [('conn=8','conn=9'),('kdf=1','kdf=2'),('cipher=1','cipher=2'),('integrity=0','integrity=1'),
                                 ('acb=2','acb=3'),('epoch=1','epoch=2'),('iob=3','iob=4'),('checks=101','checks=99'),
                                 ('diffs=0','diffs=1'),('child=5120','child=0'),('parent=5120','parent=0')]:
                altered=data.replace(before.encode(),after.encode(),1)
                self.assertFalse(gf.suite_selection(altered,node,child)['observation_pass'],before)
            for altered in (data+data,(p+policy+'\n').encode()+data):
                self.assertFalse(gf.suite_selection(altered,node,child)['observation_pass'])
            material['algorithm']=1
            self.assertFalse(gf.suite_selection(data,node,child)['observation_pass'])

    def test_first_packet_selectors_require_validated_envelopes(self):
        for kind in ('7','1'):
            sed=bytearray(196)
            sed[5]=0xaf
            sed[15]=0x95
            r=dict(observation_pass=True,captures={kind:sed.hex()})
            self.assertEqual(gf.packet_selection(r,kind),dict(protection=0xf00,selector=0x1400))
            self.assertIsNone(gf.packet_selection(dict(r,observation_pass=False),kind))
            r['captures'][kind]=sed[:32].hex()
            self.assertIsNone(gf.packet_selection(r,kind))

    def test_real_pair_only(self):
        from gfsk2m_profile import pair_profile
        a,b=expected(1),expected(2)
        self.assertTrue(pair_profile({'a':a,'b':b}))
        for bad in (dict(node=1),dict(pcm_gfsk2m_version=0),dict(pcm_gfsk2m_version=True),
                    dict(pcm_tx_storage_alignment=2),dict(pcm_tx_align4_experiment=True),
                    dict(pcm_wrong_key_role=0),dict(pcm_sdu_bytes=323),dict(pcm_duration_ms=3000),
                    dict(pcm_body_transport_version=2),dict(pcm_body_periodic_version=1),
                    dict(parent_fresh_pair_experiment=False),dict(pcm_client_radio_role=0),
                    dict(pcm_psk4m_experiment=True),dict(pcm_format=gf.FORMAT|dict(channels=2))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pair_profile({'a':a,'b':b|bad})
        for mode in (dict(periodic_body=True),dict(peer_reset=True)):
            with self.assertRaises(ValueError):
                pair_profile({'a':a,'b':b},**mode)
        b.pop('pcm_gfsk2m_version')
        with self.assertRaises(ValueError):
            pair_profile({'a':a,'b':b})

    def test_diagnostic_bytes_are_required_even_with_a_manifest(self):
        from gfsk2m_profile import installed_profile
        m=expected(1)|dict(control_node=1)
        parts=[gf.PROFILE.encode(), b'[AUDIOCTRL] PCM_GFSK2M_MAP version=1 ',
               b'[AUDIOPCM] PCM_GFSK2M_CRC version=1 ']
        image=b'\0'.join(parts)
        installed_profile(m,image)
        for marker in parts:
            for bad in (image+marker,image.replace(marker,b'')):
                with self.assertRaises(ValueError):
                    installed_profile(m,bad)

    def test_snapshot_preconditions_no_device(self):
        import periodic_native_snapshot as snap
        for opt in ({},dict(body_restart=False,crypto_worker=True),dict(body_restart=False,coupler_rf=True),
                    dict(body_restart=False,fault_public=True)):
            with self.assertRaisesRegex(ValueError,'GFSK2M'):
                snap.capture_pair_resources([],None,gfsk2m=True,**opt)


class StandardTwoMHz(unittest.TestCase):
    def test_version_and_format_require_typed_positive_both_roles(self):
        for node in (1,2):
            e = expected(node)
            self.assertTrue(gf.profile(e))
            for key,value in [('pcm_gfsk2m_version',v) for v in (True,0,None,2,'1')] + [
                    ('pcm_secure_experiment',1),('pcm_wrong_key_role',0),('pcm_body_periodic_version',1),
                    ('pcm_body_transport_version',1),('vendor_install_version',1),
                    ('pcm_duration_ms',2000),('pcm_rx_envelope_version',False),('pcm_receive_cache_ms',20)]:
                self.assertFalse(gf.profile(dict(e,**{key:value})),key)
            self.assertFalse(gf.profile(dict(e,pcm_format=dict(gf.FORMAT,channels=True))))

    def test_standard_plan_only(self):
        self.assertEqual(gf.maps.pcm_gfsk2m_wire(PLAN)['event_interval'],26)
        for pos in (0,1,6,8,10,12,14,15,18,21,22,25,28,29,30,33,35,38,40,41,42,43,44,48,52,53,54,55):
            wire = bytearray.fromhex(PLAN)
            wire[pos] ^= 1
            with self.assertRaises(ValueError, msg=pos):
                maps.pcm_gfsk2m_wire(wire.hex())

    def test_pair_and_same_child_different_parent(self):
        g,t = mapped(1),mapped(2)
        self.assertTrue(maps.pair(g,t)['pcm_gfsk2m_parent_match'])
        # This 1 MHz parent channel is excluded by the 2 MHz mask.
        other = 'fc'+PARENT[2:]
        self.assertEqual(maps._event_sed(other,True),CENTRES)
        full = maps._event_sed(other,False)
        self.assertNotEqual(full,FULL)
        e = expected(2)
        del e['pcm_retired_report_version']
        changed = map_trace(2).replace(PARENT.encode(),other.encode())
        self.assertFalse(maps.board(changed,e)['observation_complete'])
        coherent = maps.board(changed.replace(FULL.encode(),full.encode()),e)
        self.assertTrue(coherent['observation_complete'])
        self.assertFalse(maps.pair(g,coherent)['observation_pass'])
        self.assertFalse(maps.pair(g,coherent)['pcm_gfsk2m_parent_match'])

    def test_unknown_version_b2_marker_missing_map_and_first_eight(self):
        for n in (1,2):
            base = expected(n)
            del base['pcm_retired_report_version']
            raw = map_trace(n)
            def accepted(data,e=base):
                return maps.board(data,e)['observation_complete']
            self.assertTrue(accepted(raw))
            self.assertFalse(accepted(vendor_evidence()))
            for ver in (True,0,'1',2,None):
                self.assertFalse(accepted(raw,dict(base,pcm_gfsk2m_version=ver)))
            self.assertFalse(accepted(raw,dict(base,node=3-n)))
            self.assertFalse(accepted(raw,dict(base,vendor_child_map_version=1)))
            self.assertFalse(accepted(raw+b'[AUDIOCTRL] QUERY_VENDOR_OPEN_RX version=2\n'))
            self.assertFalse(accepted(raw+raw.splitlines(keepends=True)[-1]))
            for a,b in [(b'PCM_GFSK2M_MAP',b'DIFFERENT'),(b'policy=1',b'policy=2'),
                        (b'counter=7 ',b'counter=9 '),(b'sample=7 ',b'sample=6 '),
                        (b'live='+CENTRES.encode(),b'live='+FULL.encode()),
                        (b'selected='+CENTRES.encode(),b'selected='+FULL.encode())]:
                self.assertIn(a,raw)
                self.assertFalse(accepted(raw.replace(a,b)),a)

    def test_native_readback_and_guard(self):
        for node in (1,2):
            m = mapped(node)
            raw = radio_trace(m)
            self.assertTrue(gf.physical(raw,m)['observation_pass'])
            for a,b in [(b'bw_rx=1',b'bw_rx=0'),(b'format_tx=0',b'format_tx=2'),
                        (b'sed92=257',b'sed92=256'),(b'checks=262',b'checks=260'),
                        (b'env_first=13',b'env_first=14'),(b'sed156=13',b'sed156=12'),
                        (b'after_event=0',b'after_event=1'),(b'valid=3',b'valid=1'),
                        (b'latest=555555',b'latest=559240'),(b'diff=0',b'diff=1'),
                        (b'saturated=0',b'saturated=1'),(b'sync1=',b'sync1=9'),
                        (b'lead=1600',b'lead=1601'),(b'published=1',b'published=0'),
                        (b'handle=3',b'handle=4'),(b'irq=0',b'irq=1'),
                        (b'secure-diagnostic',b'other'),(b'OPEN_PREFLIGHT',b'OMITTED')]:
                self.assertIn(a,raw)
                self.assertFalse(gf.physical(raw.replace(a,b),m)['observation_pass'],a)
            self.assertFalse(gf.physical(raw+radio(m),m)['observation_pass'])

    def test_sed_map_and_phy_at_first_payload(self):
        m = mapped(1)
        w = maps.pcm_gfsk2m_wire(PLAN)
        child = bytes.fromhex(CENTRES)
        sed = bytearray(196)
        sed[6:10] = gf.encode(w['first_id'],0).to_bytes(4,'little')
        sed[10:13] = b'\x55'*3
        sed[17] = 128
        sed[28:34],sed[138:142] = child[:6],child[6:]
        sed[141] |= 128
        sed[92:94] = b'\x01\x01'
        sed[98:100] = b'\x01\x11'
        sed[100],sed[156] = 26,13
        self.assertTrue(gf._sed_match(sed.hex(),7,m,w))
        self.assertFalse(gf._sed_match(sed.hex(),10,m,w))
        for i in (6,10,17,28,32,92,98,100,140,141,156):
            bad = sed.copy()
            bad[i] ^= 128 if i in (17,141) else 1
            self.assertFalse(gf._sed_match(bad.hex(),7,m,w),i)

    def test_no_boot_no_capture_or_map_only(self):
        for n in (1,2):
            self.assertFalse(gf.board(map_trace(n),expected(n))['observation_pass'])
            self.assertFalse(gf.board(b'',expected(n))['observation_pass'])
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)
            for marker in ('{}','[]','{invalid'):
                (path/'campaign.json').write_text(marker)
                self.assertFalse(gf.campaign(path)['strict_pass'])

    def test_partial_keeps_map_and_clock_but_fails_the_stream(self):
        for n in (1,2):
            m = mapped(n)
            raw = map_trace(n).split(b'[AUDIOCTRL] PCM_GFSK2M_MAP ')[0] + radio(m)
            e = expected(n)
            del e['pcm_retired_report_version']
            result = gf.board(raw,e)
            self.assertTrue(result['checks']['mapped'])
            self.assertTrue(result['physical']['checks']['crc_observations'])
            self.assertFalse(result['checks']['physical'])
            self.assertFalse(result['checks']['retired'])
            self.assertFalse(result['observation_pass'])

    def test_secure_boot_and_wrong_node(self):
        raw = (b'[AUDIOPCM] BOOT ws63-audio-pcm-session-1 node=2 bytes=320 period_us=10000 buffer_us=60000 '
            b'duration_us=1000000 security=required-experimental time=LOCAL stack_phases=1 fault_deadline=1 '
            b'rx_phase=1 rx_error=1 rx_status=1 rx_track=1 start_fault=1 tx_residency=1 deferred_trace=1 '
            b'trace_origin=start rx_ledger=1 restart=0 pcm_duration_ms=1000 pcm_source_policy=half pcm_playout_policy=fixed\n')
        self.assertTrue(gf._boot(raw,2))
        self.assertFalse(gf._boot(raw,1))
        self.assertFalse(gf._boot(raw+raw,2))
        self.assertFalse(gf._boot(raw.replace(b'required-experimental',b'plaintext'),2))

    def test_pair_uses_real_method_and_callback_checks(self):
        from test_pcm_session_evidence import trace
        peers = []
        for n in (1,2):
            raw = trace(n).replace(b'sent=300 tx_error=0',b'sent=0 tx_error=300')
            service = dict(local_method=17,peer_method=33)
            checks, session = gf.pcm.pcm_session_checks(raw,n,n-1,service,dict(peer_media=1))
            self.assertTrue(checks['pcm_public_lifecycle'] and checks['pcm_callback_digests'])
            self.assertFalse(checks['pcm_tx_success'])
            damaged = raw.replace(b'frame=1 bytes=',b'frame=4 bytes=')
            bad,_ = gf.pcm.pcm_session_checks(damaged,n,n-1,service,dict(peer_media=1))
            self.assertFalse(bad['pcm_callback_digests'])
            # Model the already-checked per-board layers to isolate pair gates.
            sample = session['samples']
            session.update(wire=PLAN,map=CENTRES)
            peers.append(dict(node=n, observation_pass=True, mapped=mapped(n),
                service=dict(local_method=17,peer_method=17),pcm_session=session,legacy_pcm_checks=checks,
                retired=dict(endpoint_counts=session['counts'],callback_samples=sample),
                envelopes=dict(tx=dict(counter=0,pd_length=324),rx=dict(counter=0,raw=324))))
        report = gf.pair(*peers)
        self.assertTrue(report['observation_pass'])
        self.assertFalse(report['tx_success'])
        self.assertFalse(report['all_submissions_consumed'])
        self.assertFalse(report['air_verified'])
        peers[1]['envelopes']['rx']['counter'] += 1
        self.assertFalse(gf.pair(*peers)['observation_pass'])
        peers[1]['envelopes']['rx']['counter'] -= 1
        peers[0]['pcm_session']['replies'][0] = '00'
        self.assertFalse(gf.pair(*peers)['observation_pass'])


class StopJournal(unittest.TestCase):
    """T prints START/RELEASE live, then the two captured STOP values."""
    session=dict(served=['01','02','030102','050201010201','04020102'],
                 responses=['01','02','03010200','050201000200','040201000200'])

    @staticmethod
    def fixture():
        from test_stop_tail_evidence import record
        return b"""[AUDIOCTRL] PCM_CONFIG_SERVE handle=17 error=0 ap1=7 ap2=7 request=01
[AUDIOPCM] EVENT type=0 op=1 result=0 state=2 sync=0 generation=1 irq=0
[AUDIOPCM] EVENT type=0 op=2 result=0 state=3 sync=0 generation=1 irq=0
[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=17 epoch=2 error=0 value=030102 irq=0
[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=2 error=0 value=03010200 irq=0
[AUDIOCTRL] SERVICE_REMOTE_REPLY opcode=3 handle=17 value=03010200 irq=0
[AUDIOPCM] EVENT type=0 op=3 result=0 state=4 sync=0 generation=1 irq=0
[AUDIOPCM] EVENT type=0 op=4 result=0 state=3 sync=0 generation=2 irq=0
[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=17 epoch=4 error=0 value=050201010201 irq=0
[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=1
[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=4 error=0 value=050201000200 irq=0
[AUDIOPCM] EVENT type=0 op=5 result=0 state=0 sync=0 generation=3 irq=0
[AUDIOPCM] REPORT_CAPTURE version=2
[AUDIOCTRL] PCM_CONFIG_CLOSE generation=1
[AUDIOPCM] CONTROL_JOURNAL version=2 parent=1 generation=1 begin_us=1000 records=2 capacity=2 record_bytes=48 dropped=0 invalid=0 clock_errors=0 saturated=0 batch_records=1 gate=disconnected-media-released-control-local-idle-timer-quiescent scope=deferred-control-occurrence-order irq=0
[AUDIOPCM] CONTROL_RECORD version=2 parent=1 seq=0 kind=5 generation=1 captured_us=999900 opcode=4 bytes=4 reply_bytes=0 irq=0
[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=17 epoch=3 error=0 value=04020102 irq=0
[AUDIOPCM] CONTROL_RECORD version=2 parent=1 seq=1 kind=6 generation=1 captured_us=999990 opcode=4 bytes=6 reply_bytes=0 irq=0
[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=3 error=0 value=040201000200 irq=0
[AUDIOPCM] CONTROL_JOURNAL_END version=2 parent=1 records=2 dropped=0 invalid=0 clock_errors=0 saturated=0 irq=0
[AUDIOCTRL] RETIRED_DETAIL_SCOPE version=2
[AUDIOPCM] REPORT_EMIT_BEGIN version=2
"""+record()

    def test_ordered_before_completion_without_claiming_tail_success(self):
        s=self.fixture()
        for data in (s,s.replace(b'999990',b'1000011')):
            obs=gf.stop_pair(data,1,17,self.session)
            self.assertTrue(obs['observation_pass'],obs)
            self.assertEqual(obs['served'][-2:],['04020102','050201010201'])
            self.assertEqual(self.session['served'][-1],'04020102')
            self.assertFalse(obs['full_acceptance'])
        failed=gf.stop_pair(s.replace(b'consumed=2',b'consumed=1').replace(b'expired=0 result=0',b'expired=1 result=-8'),1,17,self.session)
        self.assertTrue(failed['observation_pass'])
        self.assertFalse(failed['tail']['observation_pass'])

    def test_loss_clock_identity_scope_and_duplicates(self):
        s=self.fixture()
        for old,new in [(b'dropped=0',b'dropped=1'),(b'clock_errors=0',b'clock_errors=1'),(b'irq=0',b'irq=1'),
                (b'epoch=3',b'epoch=2'),(b'parent=1 seq=1',b'parent=2 seq=1'),(b'seq=1 kind=6',b'seq=0 kind=5'),
                (b'999900',b'1000010'),(b'999990',b'999880'),(b'999990',b'1060002'),(b'token=5',b'token=6'),
                (b'bytes=4',b'bytes=3'),(b'04020102',b'04020101'),(b'capacity=2',b'capacity=48'),
                (b'RETIRED_DETAIL_SCOPE',b'OTHER'),(b'CONTROL_JOURNAL_END',b'DROPPED_END')]:
            with self.subTest(change=(old,new)):
                self.assertIn(old,s)
                self.assertFalse(gf.stop_pair(s.replace(old,new),1,17,self.session)['observation_pass'])
        for data in (s+s,s+s.splitlines()[16]+b'\n'):
            self.assertFalse(gf.stop_pair(data,1,17,self.session)['observation_pass'])
