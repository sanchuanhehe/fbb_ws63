"""Synthetic CDC1 secondary checks. No captured bytes or connected equipment."""
import copy
import unittest
import coupler_ft1_edges as audit


def view(channel=1, centre=2434, scan=1024, status='crc24'):
    return dict(channel=channel, centre_mhz=centre, start=scan, status=status,
                opaque_sha256='f'*64, seed=65, header28=324 << 17, length=324, tx=0, rx=0,
                empty=0, reserved=0, frame_scans=21664, inspected_scans=21664,
                crc24=dict(installed=status=='crc24', b0=False))


def fixture():
    table = [dict(event=n, seed=65+n, g_rf={'model':48}, t_rf=48, descriptor={}) for n in range(3)]
    series = [dict(view(scan=1024+n*160000),seed=65+n) for n in range(3)]
    return series, table


class Edges(unittest.TestCase):
    def test_rejected_timing_requires_all_pairs_and_a_free_slot(self):
        path = [(t,) for t in (0, 16000, 48000, 64000)]
        model = [dict(nominal_us=t) for t in (1000, 2000, 3000)]
        # Earlier minimum and later maximum are both nonadjacent. The two
        # occupied slots must stay unavailable even when a residual fits.
        starts = [10000, 27000, 57000, 75000]
        for scan, accepted in ((41000,True), (40999,False), (44000,True), (44001,False)):
            with self.subTest(scan=scan):
                slots = list(audit.unused_slots(scan, starts, path, model))
                self.assertEqual(slots, [model[1]] if accepted else [])
        for scan in (9999,27000,57000,75001):
            with self.subTest(scan=scan), self.assertRaises(ValueError):
                list(audit.unused_slots(scan, starts, path, model))

    def test_rejected_time_prediction_is_blind_to_bad_data_header(self):
        r, p, t = self.joint_fixture()
        scan = 1024+26000
        expected = audit.omitted_predictions(r,p,t,scan)
        self.assertTrue(any(path['candidates'] for path in expected['earliest']))
        for seed, centre in ((17,2434),(65,2444)):
            p['observations'].append(dict(view(scan=scan, status='bad_data'),seed=seed,centre_mhz=centre))
            self.assertEqual(audit.omitted_predictions(r,p,t,scan),expected)
        r['positions'].pop()
        with self.assertRaises(ValueError):
            audit.omitted_predictions(r,p,t,scan)

    def test_rejected_view_cannot_select_a_favourable_route(self):
        r, p, t = self.joint_fixture()
        for scan, sizes in ((81024, [0]*4), (187024, [0,1,1,1])):
            result = audit.omitted_predictions(r, p, t, scan)
            for phase in ('earliest', 'latest'):
                self.assertEqual(len({tuple(p['route']) for p in result[phase]}), 4)
                self.assertEqual(sorted(len(path['candidates']) for path in result[phase]), sizes)

    def test_rejected_audit_refuses_missing_views_and_non_cdc1_layout(self):
        r, p, t = self.joint_fixture()
        for extra in ([], [view(channel=2, status='bad_data')],
                      [dict(view(status='bad_data'), length=0)]):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                audit.rejected_data(dict(r, edge_observations=extra), p, t, {}, {})

    def joint_fixture(self):
        # The empty RX1 control fits only G0. Each following data position
        # separately admits both roles, but T followed by G is impossible.
        table=[dict(event=n,seed=65+n,g_rf={'m':32},t_rf=32 if n else 42) for n in range(4)]
        control=view(scan=1024,status='empty_control')
        series=[dict(view(scan=1024+n*160000),seed=65+n) for n in (1,2,3)]
        slots={'m':list(audit.ft.locations(table,'m'))}
        saved={'missing_scans':{k:audit.gaps.characterize(series,slots,[control],f)
                                for k,f in (('direct',False),('folded',True))}}
        positions=[dict(observations=[audit.interval.key(v)],seed=v['seed'],bin_mhz=v['centre_mhz'],
                        header28=v['header28'],opaque_sha256=v['opaque_sha256']) for v in series]
        return (dict(positions=positions,earliest=saved,latest=copy.deepcopy(saved),edge_observations=[]),
                dict(observations=series+[control]),table)

    def test_whole_paths_are_not_the_product_of_marginals(self):
        r,p,t=self.joint_fixture()
        fits=audit.joint_timing(r,p,t)
        for phase in ('earliest','latest'):
            for mode in ('direct','folded'):
                self.assertEqual({''.join(s[2] for s in path):min(c)
                                  for (_,path),c in fits[phase][mode].items()},
                                 {'GGG':0,'GGT':24000,'GTT':24000,'TTT':24000})

    def test_joint_rejects_crossed_views_stale_projection_and_missing_control(self):
        for n in range(5):
            r,p,t=self.joint_fixture()
            if n==0:
                p['observations'].pop()
            elif n==1:
                r['positions'][0]['opaque_sha256']='b'*64
            elif n==2:
                r['positions'].pop()
            elif n==3:
                r['latest']['missing_scans']['direct']['rx1']['data_routes']=9
            else:
                r['positions'][0]['observations']*=2
            with self.subTest(n=n), self.assertRaises(ValueError):
                audit.joint_timing(r,p,t)

    def test_dual_requires_exact_same_bin_and_scan(self):
        rows = [view(),view(2)]
        out = audit.populations([], rows)
        self.assertEqual(out['packets'][0]['views'], [1,2])
        self.assertEqual(out['installed_candidates'], 1)
        for change in (dict(start=1025),dict(centre_mhz=2448),dict(opaque_sha256='b'*64)):
            out = audit.populations([], [rows[0],dict(rows[1],**change)])
            self.assertEqual(out['installed_candidates'], 2)

    def test_bad_crc_and_controls_cannot_increase_data_count(self):
        bad = view(status='bad_data')
        ctrl = dict(channel=1, start=3800, centre_mhz=2448, status='bad_control')
        out = audit.populations([view(centre=2436)], [bad,ctrl])
        self.assertEqual(len(out['observations']), 3)
        self.assertEqual(out['installed_candidates'], 1)

    def test_scope(self):
        for main,extra in (([],[view(),view()]), ([view()], []),
                           ([],[view(3)]), ([],[view(centre=2436)])):
            with self.assertRaises(ValueError):
                audit.populations(main,extra)

    def test_alias_not_a_direct_frequency_or_direction(self):
        series, table = fixture()
        note = audit.timing(series, [], table)
        self.assertFalse(note['direct'])
        self.assertIsNone(note['missing_scans']['direct'])
        self.assertEqual({t['mhz'] for f in note['folded'] for t in f['assignment']}, {2450})
        self.assertEqual(len(note['folded']),2)
        self.assertTrue(all(len(roles)==2 for roles in note['missing_scans']['folded']['supported']))

    def test_refuse_missing_multiple_and_conflicting_holdouts(self):
        target = (1,'G',2450)
        row = dict(predictions=[target])
        self.assertTrue(audit.predicted_at_both({target}, [[row],[row]]))
        for right in ([],[dict(predictions=[])],[dict(predictions=[target,target])],
                      [row,dict(predictions=[(1,'T',2450)])]):
            self.assertFalse(audit.predicted_at_both({target}, [[row],right]))
        self.assertFalse(audit.predicted_at_both({target,(1,'T',2450)}, [[row],[row]]))

    def test_holdout_does_not_select_by_omitted_fields(self):
        series, table = fixture()
        original = audit.timing(series, [], table)
        series[1].update(centre_mhz=2440, seed=85)
        altered = audit.timing(series, [], table)
        self.assertEqual(original['withheld'][1], altered['withheld'][1])
        self.assertFalse(altered['folded'])

    def test_t_only_txpd_never_selects_between_two_roles(self):
        series, table = fixture()
        note = audit.timing(series, [], table)
        pd = dict(offset=8112, base=1, event=1, tx_sn=0, status=0, child='SM4', valid=True,
                  ordinal=1, length=324)
        owner = dict(packets={'tx':dict(rows=[pd]), 'rx':dict(rows=[])}, g=dict(points=[]))
        row = audit.annotate(series[1],1,[note,note],table,owner,{1:[dict(ticket=5)]})
        g,t = row['options']
        self.assertEqual(g['comparison']['t_rows'], [])
        self.assertEqual(g['t_held'], [])
        self.assertEqual(t['comparison']['t_rows'][0]['pd'],8112)
        self.assertIsNone(row['actual_direction'])
        self.assertFalse(row['unique_tx_rf_rx'])
        self.assertIsNone(row['sender_mic'])
        self.assertIsNone(row['receiver_mic'])

    def test_seal_member_label_and_epoch(self):
        ident = dict(pid=0x012345,anchor=43100,g=dict(g_generation=2,label=3,member_slot=0,g_handle=4),
                     t=dict(parent=1,child=2,handle=5))
        owner = dict(window=audit.c.WINDOW,seal=audit.c.INPUT_SEAL,plan=audit.c.PLAN_SHA256,
                     uart='raw',owner=(1,2,0,5),member=dict(**ident['g'],pid='012345',instant=43100,t_acb=0))
        rec = dict(raw_uart_sha256='raw')
        audit.bind(owner,rec,ident)
        for key in owner['member']:
            changed=copy.deepcopy(owner)
            changed['member'][key]=None
            with self.assertRaises(ValueError):
                audit.bind(changed,rec,ident)
        for key in ('window','seal','plan','uart','owner'):
            with self.assertRaises(ValueError):
                audit.bind(dict(owner,**{key:None}),rec,ident)

class FixedRegion(unittest.TestCase):
    def test_unknown_reference_not_run(self):
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'oracle.py'
            p.write_text('raise AssertionError("unverified")')
            with self.assertRaisesRegex(ValueError,'unknown standard reference'):
                audit.cross_check(Path(d),None,None,p)

    def test_reference_octets_and_bad_crc_kept_separate(self):
        from test_coupler_ft1 import bits, frame, waveform, with_crc
        ft = audit.ft
        ident = dict(sync=0x12345671, crc_inputs=dict(installed=0x58021b,b0=0x815a72))
        synthetic = bytes((17*i)&255 for i in range(324))
        spec = dict(bits=bits,whiten=lambda b,s:(b^ft.stream(s)[:len(b)]).tolist(),
                    parity=lambda data,w,p,s:with_crc(data,w,p,s)[-w:])
        for bad in (False,True):
            candidate = frame(ident['sync'],74,synthetic,ident['crc_inputs']['installed'])
            if bad:
                candidate[-1] ^= 1
            x = waveform(ident['sync'],candidate,1024,0,tone=-6.97)
            row, = ft.scan_channel(x,2434,ident['sync'],ident['crc_inputs'],edge_review=True)
            self.assertEqual(row['status'], 'bad_data' if bad else 'crc24')
            first = row['start']
            segment = x[first-64:first+row['inspected_scans']+64].copy()
            recovered = audit.reference_word(row,segment,ident,spec)
            self.assertEqual(recovered,None if bad else synthetic)
            with self.assertRaisesRegex(ValueError,'truncated'):
                audit.reference_word(row,segment[:-1],ident,spec)
            with self.assertRaisesRegex(ValueError,'reference data'):
                audit.reference_word(dict(row,opaque_sha256='0'*64),segment,ident,spec)


class ExactAdc(unittest.TestCase):
    ident = dict(sync=0x1517339b,crc_inputs=dict(installed=0x89734b,b0=0x123456))
    data = bytes((23*i+17)&255 for i in range(324))

    def make(self, body, *, tone=3.045, seed=72, crc='installed', shift=0, corrupt=False):
        from test_coupler_ft1 import frame, waveform
        bits = frame(self.ident['sync'],seed,body,self.ident['crc_inputs'][crc])
        if corrupt:
            bits[-1] ^= 1
        return waveform(self.ident['sync'],bits,300+shift,4096,tone)

    def pair(self, other, *, both=False, offset=0):
        import numpy as np
        left = self.make(self.data)
        view = audit.exact_adc(left,315,2444,self.ident)[0]
        originals = [[1,315,2444]]
        if both:
            originals.append([2,315+offset,2444])
        pos = dict(view, bin_mhz=2444,observations=originals)
        return audit.paired_position(np.stack((left,other),axis=1),pos,self.ident)['hypotheses']

    def test_opposite_channel_needs_own_sync_and_installed_crc(self):
        import numpy as np
        for other,status in [(np.zeros_like(self.make(self.data)),'no_sync'),
                             (self.make(self.data,shift=128),'no_sync'),
                             (self.make(self.data,corrupt=True),'bad_data'),
                             (self.make(self.data,crc='b0'),'crc24'),
                             (self.make(self.data[:-1]),'crc24')]:
            row, = self.pair(other)
            self.assertEqual(row['receivers'][1],dict(channel=2,original=False,status=status,installed_324=False))
            for k in ('same_control','same_first_320','same_final_four'):
                self.assertIsNone(row[k])
            with self.assertRaisesRegex(ValueError,'not reproduced'):
                self.pair(other,both=True)

    def test_own_frequency_and_scrambler_without_comparison_data(self):
        import json
        for body, seed, equal in [(self.data,72,(True,True,True)),(self.data,73,(False,True,True)),
                                 (b'a'+self.data[1:],72,(True,False,True)),
                                 (self.data[:-4]+b'last',72,(True,True,False))]:
            row, = self.pair(self.make(body,tone=2.935,seed=seed))
            self.assertEqual(tuple(row[k] for k in ('same_control','same_first_320','same_final_four')),equal)
            self.assertNotIn('opaque',json.dumps(row))
            self.assertEqual(set(row['receivers'][0]),{'channel','status','original','installed_324'})

    def test_keep_both_phases_and_enforce_coverage(self):
        import numpy as np
        rows = self.pair(self.make(self.data,shift=1),both=True,offset=1)
        self.assertEqual([r['scan'] for r in rows],[315,316])
        self.assertEqual([[c['original'] for c in r['receivers']] for r in rows],[[True,False],[False,True]])
        with self.assertRaisesRegex(ValueError,'invalid ADC'):
            self.pair(self.make(self.data),both=True,offset=2)
        with self.assertRaisesRegex(ValueError,'ADC region'):
            audit.exact_adc(self.make(self.data)[:900],315,2444,self.ident)
        with self.assertRaisesRegex(ValueError,'interleaved'):
            audit.paired_position(np.zeros((1000,2)),{},self.ident)

    def test_zero_lag_has_no_offset_search_and_no_energy_gives_no_score(self):
        import numpy as np
        rng = np.random.default_rng(907)
        x = rng.standard_normal(20480)+1j*rng.standard_normal(20480)
        sim = audit.block_similarity(x,3j*x+42)
        self.assertEqual(sim['aligned'],[1.0]*8)
        self.assertEqual(sim['shifted_pairs'],56)
        self.assertTrue(sim['all_aligned_above_shifted'])
        shifted = audit.block_similarity(x,np.roll(x,2560))
        self.assertFalse(shifted['all_aligned_above_shifted'])
        self.assertEqual(shifted['largest_shifted'],1.0)
        self.assertIsNone(audit.block_similarity(x,np.ones(20480)))
        with self.assertRaisesRegex(ValueError,'invalid paired'):
            audit.block_similarity(x[:-1],x)
