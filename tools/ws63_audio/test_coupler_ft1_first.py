"""No files or hardware. Public archived timing examples plus synthetic contracts."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import coupler_ft1_first as first

TIME = b'[AUDIOCTRL] RF_CHECK_TIME version=1 dts_delivery=1 over2ms_mask=%d irq=0'


def fixture():
    # RECEIPT 20261217 survey.json / constant-observation.json. Only sample
    # positions, nominal bins, roles and ticket numbers are historical. The
    # remaining map, ownership and admission evidence below is synthetic.
    data = [(17,2436,13035831,12),(25,2442,14315818,12),(28,2438,14795825,2),
            (30,2436,15115814,12),(42,2446,17035795,2),(56,2442,19249891,1),
            (71,2436,21649873,1),(75,2446,22289869,1),(81,2438,23249862,1),
            (89,2444,24529853,1),(90,2438,24689851,1),(94,2444,25355743,12),
            (98,2438,25969843,1),(108,2440,27569831,1),(111,2442,28049828,1)]
    zeros = [(1,2442,10449953),(1,2442,10475841),(4,2436,10929950),(4,2436,10955848),
             (17,2436,13009935),(25,2442,14289926),(28,2438,14769922),
             (30,2436,15089920),(42,2446,17009906)]
    frequencies = {e:f-2402 for e,f,*_ in data+zeros}
    table = []
    for e in range(113):
        rf = frequencies.get(e,0)
        table.append(dict(event=e,revision=1,t_rf=rf,seed=72+16*(e%4),g_tick=8+80*e,
                          g_rf=dict(follow_and=rf,hold_and=rf,follow_merge=2,hold_merge=2)))
    timeline = [dict(event=0,revision=1)]
    rows = []
    for e,mhz,scan,channels in data:
        seed = table[e]['seed']
        views = [dict(channel=int(c),start=scan,centre_mhz=mhz,seed=seed,status='crc24',length=324,
                      header28=42467328,frame_scans=first.old.FRAME,crc24=dict(installed=True),
                      rail_words=0 if c=='2' else 15446,preamble_errors=0,sync_errors=0,
                      reserved=0,empty=0) for c in str(channels)]
        rows.append(dict(scans=[scan],bin_mhz=mhz,seed=seed,views=views))
    empty = [dict(channel=1,start=scan,centre_mhz=mhz,seed=table[e]['seed'],length=0,
                  header28=4,status='empty_control') for e,mhz,scan in zeros]
    g = first.old.media.stage.member
    plan = dict(ws63_trial=first.TRIAL,hi3372_trial=first.TRIAL,role_order='FangGe G / WS63 23121309 T',
                signed=g.SIGNED,elf=g.ELF,fangge_after=g.FULL,controller=first.old.SIGNATURE,
                vendor_receipt_ac2_order_version=1,vendor_receipt_version=1,vendor_receipt_long_version=1,
                vendor_ac2_version=1,vendor_ccm_selector_version=2,vendor_install=True,
                vendor_rxpd_window_version=1,vendor_slot_trace_version=1,vendor_rx_guard_version=1,
                vendor_tx_retire_version=1,vendor_rx_label_version=1,member_events_version=1,
                early_owner_version=1,stock_bandwidth=1,pcm_bytes=320,interval_us=10000,
                receive_first_us=400000,rounds=1,retry=0,diagnostic_only=True,performance_eligible=False)
    samples,ledger,tx = [],[],[]
    for n,e in enumerate(range(14,18),1):
        pd,addr = 8000+28*(n%2),25000+400*(n%2)
        samples.append(dict(event=e,ticket=n,checks=dict(address=True,length=True,selected=True,slot_budget=True),
            descriptor=dict(parent=1,source=1,handle=1,armed=1,pd=pd,prog24=324,prog4=addr,f=addr,p0=addr-2),
            words=dict(w4=addr,w24=324,ctx=0,retire_event=e),
            installed=dict(cb=e,event=e,head=pd,end=pd,sed100=26,sed156=13),
            native=dict(wire=e,packet=e+1,event=e,result=-14,ticket=n,bytes=320)))
        tx.append(dict(ordinal=n,event=e,offset=pd,base=e,sed76=e,valid=True,length=324,child='AES',tx_sn=0))
        ledger.append(dict(ticket=n,event=e,pd=pd,head=pd,flags=255,retire_event=e))
    stats = dict(checked=15,used=15,selected=15,unchanged=15,over2ms=0,eligible=4)
    pair = dict(trial=first.TRIAL,plan_sha256='a'*64,window_verified=True,same_boot_reuse=False,
        member_events=dict(complete=True),rx_labels=dict(complete=True,descriptors=len(table)),
        binding=dict(instant=8),owner=(1,1,0,1),t_packets=dict(generation=1,epoch=1,acb=0,iob=1,tx=dict(rows=tx)),
        tx_selection=dict(complete=True,epoch=1,handle=1,samples=samples),
        fangge_checks=dict(suite_binding=True,suite_both_ac1=False,suite_both_ac2=True,open_member=True,
                           dual_path=True,same_member=True,start_reply=True,reverse_start=True),
        group_install=dict(points=[dict(valid=True,header=0)]),
        member_auth=dict(state=17,indication=dict(crypto_algo=2,integr_chk_ind=0,both_enabled=True)),
        suite=dict(algorithm='AES',key_deriv_algo=dict(T=2),
                   checks={k:dict(observed=1,mismatched_slots=[]) for k in 'GT'},
                   t_packets=dict(tx=dict(mismatched_ordinals=[]))),
        ws63_pools=dict(parent=1,tx_used=0,rx_used=0,credits=2,native_rx=0,txpd=0,buffers=0,queued=0,
                        inflight=0,completed=0,irq=0),
        normal_release=False,fault_owners=dict(group_counts=[0,0],list_empty=True,same_member=True,
            both_cancelled=True,flags=dict(stop=True,cancel=True,invalid=False)))
    window = dict(event=17,g_scan=13009935,bin_mhz=2436,nominal_scan=13035935,
                  hits=[dict(scan=13035831,preamble_errors=0,sync_errors=0)])
    proof = dict(trial=first.TRIAL,plan_sha256='a'*64,sealed=True,public_kats=True,retired=True,
                 authenticated=True,receiver_verified=True,scans=first.ft.SCANS,rate_hz=first.ft.RATE,
                 restored=True,primary_complete=True,positions=15,rx1_empty=9,isolated_phases_verified=True,
                 controls_verified=True,nonrepeating=True,selected_scan=13035831,both_views_verified=True,
                 channel_word_equal=True,rx1=window,rx2=deepcopy(window),check_time=[TIME%0])
    return dict(plan=plan,pair=pair,proof=proof,table=table,timeline=timeline,rows=rows,
                empty=empty,ledger=ledger,stats=stats)


class First(unittest.TestCase):
    def test_receipt_timing_only_no_old_window(self):
        p = fixture()
        self.assertEqual(first.old.choose(p['rows'])[1],4)
        with self.assertRaisesRegex(ValueError,'no unique complete'):
            first.old.direction(p['rows'],p['empty'],p['table'],13035831)
        before = deepcopy(p)
        with patch.object(first.old,'_hashes',side_effect=AssertionError), \
                patch.object(first.old,'check_view',side_effect=AssertionError), \
                patch.object(first.old,'receiver',side_effect=AssertionError):
            self.assertEqual(first.select(**p),dict(observation_ok=True,conditional_event=17,ticket=4,
                             digital_mhz=2436,empty_control_scan=13009935,scan=13035831))
        self.assertEqual(p,before)
        for trial in ('hi3372-media-receipt-20261217','hi3372-rx-label-20261228','hi3372-member-events-20261228'):
            p['pair']['trial'] = p['proof']['trial'] = trial
            p['plan'].update(ws63_trial=trial,hi3372_trial=trial)
            self.assertEqual(first.select(**p),dict(observation_ok=False,reason='window'))

    def test_no_second_position_or_ticket(self):
        for path,value in [
            (('plan','vendor_receipt_ac2_order_version'),True),(('plan','vendor_ac1_version'),1),
            (('pair','window_verified'),False),(('pair','ws63_pools','queued'),1),
            (('pair','owner'),(2,1,0,1)),(('pair','member_auth','state'),0),
            (('pair','binding','instant'),9),(('table',5,'seed'),69),(('table',112,'g_tick'),1),
            (('timeline',0,'event'),1),(('timeline',0,'revision'),2),
            (('pair','rx_labels','descriptors'),112),(('pair','member_events','complete'),False),
            (('proof','public_kats'),False),(('proof','sealed'),False),(('proof','authenticated'),False),
            (('proof','rx1_empty'),8),(('proof','isolated_phases_verified'),False),
            (('proof','selected_scan'),14315818),(('proof','channel_word_equal'),False),
            (('proof','rx1','hits'),[]),(('proof','rx2','hits',0,'scan'),13035832),
            (('proof','rx2','hits',0,'sync_errors'),1),(('proof','rx2','bin_mhz'),2442),
            (('rows',0,'views',1,'header28'),4),(('rows',0,'views',0,'length'),320),
            (('stats','selected'),-1),(('stats','eligible'),3),(('stats','used'),31),
            (('ledger',3,'head'),7777),(('ledger',2,'event'),17),(('stats','unchanged'),7),
            (('ledger',3,'retire_event'),113),(('proof','nonrepeating'),False),
            (('pair','tx_selection','samples',3,'native','wire'),18),
            (('pair','t_packets','tx','rows',3,'base'),18)]:
            p = fixture()
            part = p
            for k in path[:-1]:
                part = part[k]
            part[path[-1]] = value
            with self.subTest(path=path),patch.object(first.old,'choose',wraps=first.old.choose) as choose:
                result = first.select(**p)
                self.assertEqual(set(result),{'observation_ok','reason'})
                self.assertFalse(result['observation_ok'])
                self.assertLessEqual(choose.call_count,1)

    def test_rx_label_and_member_phase_counts_stay_outside_receipt(self):
        # Primary RX_LABEL has six one-scan intervals, MEMBER_EVENTS has three.
        for n in (1,2,3,6):
            p = fixture()
            for index in [1,3,11,5,6,7][:n]:
                row = p['rows'][index]
                if len(row['views'])==1:
                    row['views'].append(dict(row['views'][0],channel=2,rail_words=0))
                row['views'][1]['start'] += 1
                row['scans'].append(row['views'][1]['start'])
            result = first.select(**p)
            if n<=2:
                self.assertEqual((result['conditional_event'],result['ticket']),(17,4))
            else:
                self.assertEqual(result,dict(observation_ok=False,reason='population'))

    def test_unique_map_and_no_unobserved_difference_vote(self):
        p = fixture()
        p['table'][55]['g_rf']['hold_and'] = 4   # uncaptured, breaks catalog equality
        self.assertEqual(first.select(**p),dict(observation_ok=False,reason='schedule'))
        p['table'][56]['g_rf']['hold_and'] = 4   # captured, now one physical policy
        for r in p['table'][55:]:
            r['revision'] = 2
        p['timeline'].append(dict(event=55,revision=2))
        self.assertTrue(first.select(**p)['observation_ok'])

    def test_no_tail_trimming_or_reassignment(self):
        p = fixture()
        # The two terminal primary scans from MEMBER_EVENTS had no in-span
        # assignment. An impossible late position must fail even after a good pair.
        row = deepcopy(p['rows'][-1])
        row['scans'] = [30000000]
        row['views'][0]['start'] = 30000000
        p['rows'].append(row)
        p['proof']['positions'] += 1
        self.assertEqual(first.select(**p),dict(observation_ok=False,reason='schedule'))

    def test_lead_control_and_holes(self):
        p = fixture()
        p['empty'].pop(4)
        p['proof']['rx1_empty'] -= 1
        self.assertEqual(first.select(**p),dict(observation_ok=False,reason='schedule'))
        p = fixture()
        original = first.old.require_unique
        def conflict(series,slots,folded,start,expected):
            if folded and expected[1]=='G':
                raise ValueError('second lead')
            return original(series,slots,folded,start,expected)
        with patch.object(first.old,'require_unique',side_effect=conflict):
            self.assertEqual(first.select(**p),dict(observation_ok=False,reason='schedule'))

    def test_time_mask_only_after_earliest_ticket(self):
        # Ticket four maps to bit 3. Earlier failures are not a vote for a new position.
        p = fixture()
        for mask in (0,1,2,4,7,8,9,15):
            p['proof']['check_time'] = [TIME%mask]
            p['stats']['over2ms'] = mask.bit_count()
            result = first.select(**p)
            if mask & 8:
                self.assertEqual(result,dict(observation_ok=False,reason='timing'))
            else:
                self.assertEqual((result['ticket'],result['scan']),(4,13035831))
        for n in (1,4,32):
            stats = dict(used=0xffffffff,over2ms=1)
            with self.assertRaises(ValueError):
                first._timely([TIME%(1<<(n-1))],stats,n)
            first._timely([TIME%(1<<(n%32))],stats,n)

    def test_time_contract_is_exact_single_and_complete(self):
        line = TIME%1
        p = fixture()
        p['stats']['over2ms'] = 1
        for rows in ([],[line,line],[line+b'\n'+line],[line.replace(b'version=1',b'version=2')],
                     [line.replace(b'dts_delivery=1',b'dts_delivery=0')],[line.replace(b'irq=0',b'irq=1')],
                     [line.replace(b'mask=1',b'mask=01')],[line+b' extra'],[TIME%0],[TIME%3],
                     [TIME%16],[TIME%(-1)],[TIME%(1<<32)]):
            with self.subTest(rows=rows):
                p['proof']['check_time'] = rows
                self.assertEqual(first.select(**p),dict(observation_ok=False,reason='timing'))
        del p['proof']['check_time']
        self.assertEqual(first.select(**p),dict(observation_ok=False,reason='timing'))
