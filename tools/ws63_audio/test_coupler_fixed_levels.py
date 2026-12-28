"""No devices. Synthetic arrays, public status lines and IIO text fixtures only."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import coupler_fixed_levels as f
from test_passive_fixed import ADC, PHY, FixedDevice


def controls():
    d = FixedDevice()
    d.serial = f.media.iq.DEVICE
    idle = d.info()
    d.attrs.update(in_voltage_sampling_frequency='16000000', in_voltage_rf_bandwidth='10000000',
                   in_voltage0_gain_control_mode='manual', in_voltage0_hardwaregain='40',
                   in_voltage1_gain_control_mode='manual', in_voltage1_hardwaregain='0')
    active = d.info()
    old = dict(zip(f.manual.rf.ATTRS, ('30720000','18000000','2400000000','slow_attack','69.000000 dB','0','fdd')))
    now = dict(zip(f.manual.rf.ATTRS, ('16000000','10000000','2441000000','manual','0.000000 dB','1','fdd')))
    meta = dict(boot_id=f.media.iq.BOOT, serial=d.serial, version=3, dual_profile=f.PROFILE,
                configuration=f.IQ, capture_capacity=1, mutated=True, configured=True, restored=True,
                scan_before=['0']*4, scan_after=['0']*4, buffer_length_before='4096', buffer_length_after='4096',
                before=old, actual=now, after={**old,'in_voltage1_hardwaregain':'56.000000 dB'},
                inventory={'ad9361-phy':PHY, 'cf-ad9361-lpc':ADC})
    texts = {}
    for key in ('inventory_dual','configured_dual','armed_dual','after_dual','restored_dual'):
        target = None if key in ('inventory_dual','restored_dual') else (40,0)
        msg = active if target else idle
        texts['iio-'+key+'.txt'] = msg
        meta[key] = f.manual.fixed_layout(msg, PHY, ADC, serial=d.serial, gains=target)
    return meta, texts


class FixedLevels(unittest.TestCase):
    def test_fixed_scope(self):
        trial = 'hi3372-boot-a-20261228'
        aux = dict(enabled_if_ready=True, required_before_boot=True, scans=33554432,
                   attempts=1, repeat=0, trigger_delay_ns=450000000, boot=f.media.iq.BOOT,
                   serial=f.media.iq.DEVICE, channels=['RX1 antenna','RX2 309 coupler'],
                   rate=16000000, bandwidth_hz=10000000, center_hz=2441000000)
        p = dict(ws63_trial=trial, hi3372_trial=trial, controller=f.labels.receipt.SIGNATURE,
                 role_order='FangGe G / WS63 23121309 T', vendor_tx_retire_version=1,
                 vendor_rx_label_version=1, vendor_slot_trace_version=1, pcm_bytes=320, interval_us=10000,
                 receive_first_us=400000, stock_bandwidth=1, rounds=1, retry=0, diagnostic_only=True,
                 performance_eligible=False, boot_arm='a', sle_only_boot_version=0, signed=f.labels.MEMBER_SIGNED,
                 vendor_flush_first_version=1, passive_iq_auxiliary=aux)
        f.profile(p,trial)
        for bad in (dict(boot_arm='b'),dict(sle_only_boot_version=2),dict(retry=1),dict(signed='a'*64),
                    dict(passive_iq_auxiliary=dict(aux,center_hz=2412000000))):
            with self.assertRaises(ValueError):
                f.profile({**p,**bad},trial)
        b = 'hi3372-boot-b-20261228'
        f.profile(dict(p,ws63_trial=b,hi3372_trial=b,boot_arm='b',sle_only_boot_version=2),b)

    def test_stable_levels_and_ambiguous_exclusion(self):
        a, b = np.zeros((5000,2),dtype='<i2'), np.zeros((5000,2),dtype='<i2')
        a[2200:2203,1] = 2047
        b[2200:2936] = [3,4]
        slot = dict(event=0,role='T',length=0,mhz=2442,bin_mhz=2442,seed=66,
                    rx1_gap_choices=[(0,'T',2442)],rx1_gap_agrees=True,
                    views=[dict(scan=2200,channel=1,rail_words=3)])
        results = dict(policy='hold',slots=[slot])
        table = [dict(t_rf=40,seed=66)]
        channels = {1:a,2:b}
        actual, = f.position_levels(results,channels,table)
        self.assertEqual(actual['frame']['rx2']['rms_codes'],5.0)
        self.assertEqual(actual['frame']['rx1']['rail_words'],3)
        self.assertEqual(actual['reference']['rx1']['rail_words'],0)
        summary = f.level_table([actual,dict(actual,gap_stable=False)])
        self.assertEqual(summary['T_0']['rx2']['frame']['n'],1)
        self.assertIsNone(summary['G_324']['rx1']['frame'])
        for bad in (dict(bin_mhz=2440),dict(rx1_gap_agrees=False),dict(seed=64),dict(views=slot['views']*2)):
            with self.assertRaises(ValueError):
                f.position_levels(dict(results,slots=[{**slot,**bad}]),channels,table)

    def test_no_data_or_duplicate_identity(self):
        view = dict(channel=1, start=400, status='crc24', length=324, reserved=0, empty=0,
                    crc24={'installed':True}, opaque_sha256='a'*64)
        with patch.object(f.labels,'member_groups',return_value=[[view],[dict(view,start=50000)]]):
            with self.assertRaisesRegex(ValueError,'repeated payload'):
                f.slots(dict(observations=[]),[],{},{},{},legacy=False)
        raw = dict(kind='clean_nonzero')
        t = dict(t_kind='clean_nonzero', t_rxpd_length=324, t_callback_ramp=9, descriptor=raw, t_rf=40)
        e, = f.regions([], [t], {}, 0)
        self.assertEqual(e['t_rx'],'clean_nonzero')
        self.assertEqual(e['conditional_g'],'unassigned')
        self.assertEqual(e['t_callback_ramp'],9)
        self.assertIsNone(e['t_tx'])

    def test_controls(self):
        m, tx = controls()
        gains = f.manual_controls(m,tx.__getitem__)
        self.assertEqual(gains['armed_dual'], [40,0])
        self.assertEqual(len(gains),5)
        for k in tx:
            other = tx['iio-armed_dual.txt'] if 'inventory' in k or 'restored' in k else tx['iio-inventory_dual.txt']
            with self.subTest(k=k), self.assertRaises(ValueError):
                f.manual_controls(m,{**tx,k:other}.__getitem__)
        for wrong in (dict(dual_profile=f.manual.rf.DUAL_PROFILE),dict(version=2),dict(restored=False)):
            with self.assertRaises(ValueError):
                f.manual_controls({**m,**wrong},tx.__getitem__)

    def test_single_buffer(self):
        m, tx = controls()
        n, adc = 101, f.ADC
        x = np.arange(n*4,dtype='<i2').reshape(n,4)
        x[10:12,2] = [-2048,2047]
        with tempfile.TemporaryDirectory() as name, patch.object(f.ft,'SCANS',n):
            root = Path(name)
            (root/adc).mkdir()
            a = f.Selected.__new__(f.Selected)
            a.root, a.plan_sha, a.legacy = root, '4'*64, False
            a.checked, a.index = set(), {}
            def put(key, data):
                path = root/adc/key
                path.write_bytes(data)
                a.index[adc+key] = f.ft.sha(path)
                return a.index[adc+key]
            summary = dict(scans=n, rate_hz=f.ft.RATE, sha256=put('transition.iq16',x.tobytes()),channels=[])
            for ch in range(2):
                path = f'transition.rx{ch+1}.iq16'
                dig = put(path,x[:,2*ch:2*ch+2].tobytes())
                summary['channels'].append(dict(path=path,sha256=dig,clipped_words=2*ch))
            for key, msg in tx.items():
                put(key,msg.encode())
            announce = dict(receipt_monotonic_ns=100)
            connect = dict(uart_offset=99)
            trigger = dict(age_ns=450000000,announcement=announce,connected=connect,request_monotonic_ns=450000100)
            armed = dict(boot=f.media.iq.BOOT,serial=f.media.iq.DEVICE,plan_sha256=a.plan_sha,
                         complete=False,restored=False,armed_monotonic_ns=10)
            result = dict(armed,complete=True,restored=True,trigger=trigger,summary=summary,delay_ns=450000000,
                          prepare_ns=42)
            cap = dict(complete=True,summary=summary,shared_scan=True,live_buffer_enabled=True,live_mask=[1]*4,
                       columns=[0,1,2,3],bytes_per_scan=8,samples_requested=n,local_bytes=n*8,
                       capture_exit=0,download_exit=0,capture_stderr='',sample_loss='unknown',
                       launch_host_monotonic_ns=450000142)
            rows = {adc+'receiver.json':dict(m,captures=[cap]),adc+'trigger.json':trigger,
                    adc+'armed.json':armed,adc+'result.json':result,adc+'plan.json':dict(iq=f.IQ,dual_iq=f.PROFILE),
                    f.T+'announce-request.json':announce,f.T+'label-status-boundaries.json':dict(connected=connect)}
            a.row = rows.__getitem__
            c, _ = f.receiver(a,{})
            self.assertEqual(f.levels(c,0,n)['rx2']['rail_words'],2)
            self.assertIsNone(f.levels(c,-1,n))
            self.assertIsNone(f.levels(c,0,n+1))
            for k, v in [('shared_scan',False),('columns',[2,3,0,1]),('local_bytes',8*n-1)]:
                with patch.dict(cap,{k:v}), self.assertRaises(ValueError):
                    f.receiver(a,{})
            summary['channels'][0]['sha256'] = put('transition.rx1.iq16',x[:,2:].tobytes())
            with self.assertRaises(ValueError):
                f.receiver(a,{})

    def test_masks(self):
        raw = (b'[AUDIOPCM] TX_FLUSH_FIRST_BLOCK offset=0 data=0000\r\n'
               b'[AUDIOPCM] TX_PD10_SCOPE version=1 parent=1 epoch=1 handle=1 rows=4 omitted=0 '
               b'returned=4 m000=1 m080=1 m100=1 m180=1 irq=0\r\n[AUDIOPCM] TX_LEDGER ')
        owner = dict(parent=1, epoch=1, handle=1)
        rows = [dict(r10=k+7) for k in (0,128,256,384)]
        self.assertEqual(sum(f.check_masks(raw,owner,rows).values()),4)
        for wrong in (raw*2,raw.replace(b'epoch=1',b'epoch=2'),raw.replace(b'm180=1',b'm180=0'),
                      raw.replace(b'omitted=0',b'omitted=1'),raw.replace(b'irq=0\r\n',b'irq=0')):
            with self.assertRaises(ValueError):
                f.check_masks(wrong,owner,rows)

    def test_ambiguous_and_absent(self):
        table = [dict(t_rf=10,descriptor=dict(kind='clean_zero')) for _ in range(54)]
        table[50].update(t_rf=36,descriptor=dict(kind='error',signature=0x8001,raw11=0))
        table[51].update(t_rf=44)
        points = [dict(event_if_continuous=50,role_if_continuous='G',length=324,matches_t_bin=True,
                       gap_stable=False,gap_choices=[(50,'G',2438),(50,'T',2438)])]
        events = f.regions(points,table,{},0)
        self.assertEqual(events[50]['conditional_t'],'ambiguous')
        self.assertEqual(events[50]['conditional_g'],'ambiguous')
        self.assertEqual(events[51]['conditional_g'],'unassigned')
        self.assertTrue(events[51]['analog_edge'])
        self.assertEqual(events[52]['conditional_g'],'outside_primary_bins')
        self.assertEqual(sum(r.get('t_8001',0) for r in f.breakdown(events).values()),1)
        self.assertEqual(sum(r['events'] for r in f.breakdown(events).values()),2*(54-41))

    def test_callback_identity(self):
        ep = dict(rx_indices=[0,2],sink_indices=[0],callbacks=2,valid=2,consumed=1,invalid=0,repeat=0,
                  generation=1,member=162,rx_dli_by_ramp=[[0,14],[2,16]])
        first = dict(generation=1,pb=0,ts=0,status=0,handle=162,length=320,sequence=14)
        tx = [dict(event=e) for e in (14,15,16)]
        with patch.object(f.media.cdc.media,'icb',return_value=first):
            self.assertEqual(f.g_callbacks(ep,lambda _:b'',tx)[16],dict(ramp=2,consumed=False))
            for fault in (dict(rx_dli_by_ramp=[[0,14],[2,15]]),dict(sink_indices=[1]),dict(invalid=1)):
                with self.assertRaises(ValueError):
                    f.g_callbacks({**ep,**fault},lambda _:b'',tx)

    def test_unpinned_and_crossed_trials(self):
        with self.assertRaises(ValueError):
            f.fixed(f.labels.NAME,f.labels.SEAL,f.labels.PLAN)
        with self.assertRaises(ValueError):
            f.Selected('../trial','a'*64,'b'*64)
        with self.assertRaises(ValueError):
            f.Selected(next(iter(f.TRIALS)),f.labels.SEAL,f.labels.PLAN)
        with tempfile.TemporaryDirectory() as d, patch.object(f.phase,'ROOT',Path(d)):
            trial = next(iter(f.TRIALS))
            path = Path(d)/trial
            path.mkdir()
            (path/'plan.json').write_text('{}')
            plan = f.ft.sha(path/'plan.json')
            row = f'{plan}  ./plan.json\n'
            index = path/'SHA256SUMS'
            index.write_text(row)
            a = f.Selected(trial,f.ft.sha(index),plan)
            self.assertEqual(a.row('plan.json'),{})
            for bad in (row*2,row.replace('plan.json','../plan.json')):
                index.write_text(bad)
                with self.assertRaises(ValueError):
                    f.Selected(trial,f.ft.sha(index),plan)

    def test_bound_readback(self):
        sha = lambda data: hashlib.sha256(data).hexdigest()
        for arm in ('a','b'):
            with tempfile.TemporaryDirectory() as d:
                a = f.Selected.__new__(f.Selected)
                a.root = Path(d)/f'hi3372-boot-{arm}-20261228'
                a.plan_sha, a.legacy, a.checked, a.index = '4'*64, False, set(), {}
                def put(name,data):
                    path = a.root/name
                    path.parent.mkdir(parents=True,exist_ok=True)
                    path.write_bytes(data if type(data) is bytes else json.dumps(data).encode())
                    a.index[name] = f.ft.sha(path)
                    a.checked.discard(name)
                    return a.index[name]
                n,_,manifest = f.INSTALL[arm]
                image, guard = b'x'*n, b'z'*0x3000
                app = image.ljust(0x197000,b'\xff')
                full = put('readback309/application.bin',app+guard)
                p = dict(boot_arm=arm,ws63_signed=sha(image),readback_309_expected=full,fangge_after='a'*64,
                         pair_sha256='b'*64,ws63_package='f'*64,ws63_elf='c'*64)
                r = dict(trial=a.root.name,plan_sha256=p['pair_sha256'],serial='23121309',openocd_exit=0,
                         scope=[0x230000,0x3ca000],bytes_read=0x19a000,observed_running=True,step='readback309',
                         previous_verified_prefix=False,whole_range_matches=True,sha256_read=full,
                         application_sha256=sha(app),guard_page_matches=True,guard_page=sha(guard))
                with patch.object(f,'GUARD',sha(guard)),patch.dict(f.INSTALL,{arm:(n,sha(image),manifest)}):
                    for changes in ({},dict(bytes_read=0x197000),dict(observed_running=False),
                                    dict(plan_sha256=a.plan_sha),dict(guard_page_matches=False)):
                        dig = put('readback309/result.json',dict(r,**changes))
                        g = dict(t_result_sha256=dig,flash_sha256=p['fangge_after'])
                        put('observe/result.json',dict(installation_receipt=dig))
                        put('installed.json',dict(plan_sha256=p['pair_sha256'],trial=a.root.name,boot_arm=arm,
                            sle_only_boot_version=0 if arm=='a' else 2,serial='23121309',complete_readback=True,
                            read_scope=r['scope'],application_scope=[0x230000,0x3c7000],manifest=manifest,
                            signed=sha(image),length=n,application=sha(app),package=p['ws63_package'],elf=p['ws63_elf'],
                            expected_readback=full,guard_sha256=sha(guard),t_result_sha256=dig,
                            t_signed_sha256=sha(image),t_flash_sha256=full))
                        if changes:
                            with self.assertRaises(ValueError):
                                f.readback(a,p,g)
                        else:
                            f.readback(a,p,g)
                            put('observe/result.json',dict(installation_receipt='e'*64))
                            with self.assertRaises(ValueError):
                                f.readback(a,p,g)


if __name__ == '__main__':
    unittest.main()
