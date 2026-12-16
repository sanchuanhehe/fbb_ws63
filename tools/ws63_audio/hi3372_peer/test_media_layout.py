"""Replay the real Tcl layout with mock OpenOCD commands. No probe or board access."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import MagicMock

from media_txpd import (SED_TRACE, bind_map, bmic_item38, check_stamp_queue, decode,
                        read_trace, relate, replay_stamp, stamp_join)
from observe_309 import SED_TRIAL, SED_STAMP_TRIAL


HERE = Path(__file__).resolve().parent
ARTIFACTS = HERE.parents[2] / 'artifacts/ws63-audio'
OLD = 'stock-native-media'
ICB = 'stock-native-media-icb'
DOWN = 'stock-native-media-down'
DOWN_SIGNED = '1fb8bc9a46ca55ec7f94e1ae9d6d3a561388ff0d8067c46a37f487d8472c5b33'
FLOW = 'stock-native-media-flow'
FLOW_SIGNED = '018f6e9ebab3b963e3b0e462510f90a81c07c61c0511956fc4e7b5d766c41c14'
CLOCK = 'stock-native-media-clock'
CLOCK_SIGNED = '97afd6a03d70d4e7a01dd453d0003bd1c9e61360909d9b724532cd6f267e9d92'
TAIL = 'stock-native-media-tail'
TAIL_SIGNED = '320ce49eb8f652aebfea274c4987ac170380a20bfa31061f5fd9535534cd894f'
FAULT = 'stock-native-media-fault'
FAULT_SIGNED = '9f6dcf5ae07e9ad65e53f39b5e40094c1e54e872f9d9ee12ead86a87116607b3'
START = 'stock-native-media-start'
START_SIGNED = '9353a9708672d9a5879e27f4b7c8b7b41ba742464fbb25a595886e3abceceacd'
HANDOFF = 'stock-native-media-handoff'
HANDOFF_SIGNED = '5e19da96ac69204001fdd73972d2347d1c8ad20ee4487b8ef42b2c0f3fcc381b'
LEAD = 'stock-native-media-rx-lead'
LEAD_SIGNED = 'a02604b4a903f2b878c58e72eba33d0faf2550dc2505fd13b74f1bdaa8b5898f'
DISPATCH = 'stock-native-media-tx-dispatch'
DISPATCH_SIGNED = '87c907af767f3e9810bd3e204ac78b968a55212eb1ea58756af6d86734eaa980'
CANCEL = 'stock-native-media-host-cancel'
CANCEL_SIGNED = '75a094b20e90df48d1933c166d14ba192cb5aaccb4962943eff7264508e4c9a3'
GROUP = 'stock-native-media-group-install'
GROUP_SIGNED = 'c74fb3a7fc508464521943919fb40d9a5f22709018e9ef093798882dff853658'
MEMBER_CLOCK = 'stock-native-media-member-clock'
MEMBER_CLOCK_SIGNED = 'cf354c2c22e971785d23fc7bb031a7898f480c17532f0acd3ce003af9c2785a6'
MEMBER_HISTORY = 'stock-native-media-member-history'
MEMBER_HISTORY_SIGNED = '0b820faa68dc9484b9eedc5b709dc93e6b5585e669589f0caa2548cf21c36067'
MEMBER_QUEUE = 'stock-native-media-member-queue'
MEMBER_QUEUE_SIGNED = 'efcff50695504ad04287dff323dc37882e7bc5334f4bce668d094e2031bf266a'
MEMBER_AUTH = 'stock-native-media-member-auth'
MEMBER_AUTH_SIGNED = '881aa99babb03d06cfed32761ce9736f7e4c8afabb98144c31d1cba11c306c21'
CCM = 'stock-native-media-ccm-selector'
CCM_SIGNED = '4378c921e132919ea62de275d322652fd6d07c2248ea083c4f98a5b24dcb47e3'
CCM_WINDOW = ARTIFACTS / 'hi3372-ccm-dual-window-20261216'
CCM_OUT = CCM_WINDOW / 'observed-3372'
CCM_ISOLATION = ARTIFACTS / 'hi3372-ccm-dual-isolation-20261216'
SIGNED = {CCM: CCM_SIGNED, MEMBER_AUTH: MEMBER_AUTH_SIGNED, MEMBER_QUEUE: MEMBER_QUEUE_SIGNED, MEMBER_HISTORY: MEMBER_HISTORY_SIGNED, MEMBER_CLOCK: MEMBER_CLOCK_SIGNED,
          GROUP: GROUP_SIGNED, CANCEL: CANCEL_SIGNED,
          DISPATCH: DISPATCH_SIGNED, START: START_SIGNED, FAULT: FAULT_SIGNED, DOWN: DOWN_SIGNED, FLOW: FLOW_SIGNED,
          CLOCK: CLOCK_SIGNED, TAIL: TAIL_SIGNED, HANDOFF: HANDOFF_SIGNED, LEAD: LEAD_SIGNED}
TXPD_STAGE = 'media-txpd-boot-trace'
IMAGES = {
    CCM: ('hi3372-ccm-select-20261216/checked', '29dc0802533489ac72cd5429298c9a6703a7d37c482a992ba2f9a7868fa90eb2'),
    MEMBER_AUTH: ('hi3372-member-auth-20261214/checked', 'a02ee4c129dabf56388b51eb6ab0fb98c15eb51205ae722c7b09e98234b44c53'),
    MEMBER_QUEUE: ('hi3372-member-queue-20261214/checked', '83abfd1e7b3a246f1e9d01a49759b1c8f08fe6d11304535c84ee3a8be5e7d109'),
    MEMBER_HISTORY: ('hi3372-member-history-20261214/checked', 'e4c05a557c9fdf93e09648b5300ec15d0f72eb13f7cf4642d43a80fd2582d251'),
    MEMBER_CLOCK: ('hi3372-member-clock-20261214/checked', 'bde36bb56bfade4e56d4b93d958d40144994491876e57f763487869022900486'),
    GROUP: ('hi3372-group-install-20261213/checked', '65272b29b05e5b116f2753a2d98c74c776f808a9cf8cb90bf7605c3d002bd909'),
    CANCEL: ('hi3372-terminal-host-cancel-20261213/shared', '57b6eba65f86a6313983c77bf7d274702d05a69c167899e070bc3a64a1e901c7'),
    DISPATCH: ('hi3372-icb-lifecycle-20261213/sdk', '2f44f471ab6c592c2014a4b1740eca940414c8261da9d23cb434fe221b34bd70'),
    LEAD: ('hi3372-rx-lead-20261213/sdk', 'bfbc3440974dfb0fa4c2f44136093b946a7a29b85a941a090b254da17792d46e'),
    HANDOFF: ('hi3372-tx-handoff-20261213/sdk', '919e3b2fe57c033999386a9f6928389daf95c24b86730b032be85e53fc178095'),
    START: ('hi3372-start-result-fangge-20261213/sdk', 'cbe59559c5bad605725679c58036707efb503e188ae38da62e5eb6c60005b4e0'),
    FAULT: ('hi3372-fault-group-20261213/sdk', 'e97f47699a399cca29007fb2ab8525a93eb81ee800b2ad67dd5867a421b51a23'),
    OLD: ('hi3372-native-media-20261213/fangge', '5de888cdcbbcb09fb98d609871dbfb540c4cb05872d2f5c2faa57b9605894b43'),
    ICB: ('hi3372-media-tx-icb-20261213/publish', '6dc746f71a6e528ed50cf4b4021dc7174af38d21ba224c6d3bea477e092759c4'),
    DOWN: ('hi3372-media-down-20261213/sdk', '9e8c6815ee111cd1c012e8058ff10b0fd9439c649ebd9a231bc7b12edc8361ec'),
    FLOW: ('hi3372-media-completions-20261213/sdk', 'b3b78eb0722749f7422e20547f4328ff0cf8eb48eeaac08ac9b6e6c188caf533'),
    CLOCK: ('hi3372-media-clock-20261213/sdk', '91987203ddf7aa3e9773e6513e9e0a998e5c0628ce39321b04557da7220e8b79'),
    TAIL: ('hi3372-media-credit-tail-20261213/sdk', '3c57f1560ac1936668d46c34a838954bc05cf64b1df8f12d5f0089b6e66bc153'),
}
SYMBOLS = {
    'acb-offset': 'pcm_acb_offset_record', 'peer-schedule': 'pcm_peer_schedule_record',
    'native-member-hci': 'pcm_member_hci_record', 'discovery': 'pcm_record',
    'connection': 'pcm_connection_record', 'services': 'pcm_services_record',
    'capabilities': 'pcm_caps_record', 'peer-cache': 'pcm_peer_cache',
    'configuration': 'pcm_config_record', 'source-identity': 'source_identity_record',
    'sink-configuration': 'pcm_sink_config_record', 'native-parent': 'pcm_native_parent_record',
    'native-group': 'pcm_iso_group_record', 'native-controller': 'pcm_iso_controller_record',
    'native-open': 'pcm_iso_open_record', 'native-member': 'pcm_iso_member_record',
    'host-paths': 'pcm_iso_paths_record', 'control': 'control_record', 'ap-read': 'ap_read_record',
    'media-control': 'media_control_record', 'media-methods': 'media_methods',
    'local-audio': 'local_audio_record', 'media': 'media_record', 'first-icb': 'first_icb',
}
EXTRA = {'first-tx-icb': 'first_tx_icb', 'media-boundary': 'media_boundary'}
RECORDS = {OLD: SYMBOLS, ICB: SYMBOLS | EXTRA, DOWN: SYMBOLS | EXTRA,
           FLOW: SYMBOLS | EXTRA | {'media-completions': 'media_completions'}}
RECORDS[CLOCK] = RECORDS[FLOW] | {'media-clock': 'media_clock'}
RECORDS[TAIL] = RECORDS[CLOCK] | {'media-credit-tail': 'media_credit_tail'}
OWNER_SYMBOLS = {
    'owner-paths': 'host_path', 'owner-stop': 'fault_stop_finished', 'owner-cancel': 'lost_paths_cancelled',
    'owner-invalid': 'media_credit_invalidated', 'owner-groups': 'g_gle_iso_group_cnt',
    'owner-list': 'g_gle_iso_group_list',
}
RECORDS[FAULT] = RECORDS[TAIL] | OWNER_SYMBOLS
RECORDS[START] = RECORDS[FAULT]
RECORDS[HANDOFF] = RECORDS[START] | {'tx-handoff': 'tx_handoff'}
RECORDS[LEAD] = RECORDS[HANDOFF] | {'rx-lead': 'rx_lead', 'media-loss-tail': 'media_loss_tail'}
RECORDS[DISPATCH] = RECORDS[LEAD] | {'tx-dispatch': 'tx_dispatch'}
RECORDS[CANCEL] = RECORDS[DISPATCH]
RECORDS[GROUP] = RECORDS[CANCEL] | {'install-check':'install_check'}
RECORDS[MEMBER_CLOCK] = RECORDS[GROUP] | {'member-rate':'member_rate', 'member-samples':'member_samples'}
RECORDS[MEMBER_HISTORY] = RECORDS[MEMBER_CLOCK] | {
    'member-remote-features':'member_remote_features', 'member-history':'member_history'}
RECORDS[MEMBER_AUTH] = RECORDS[MEMBER_QUEUE] = RECORDS[MEMBER_HISTORY]
RECORDS[CCM] = RECORDS[MEMBER_AUTH] | {'ccm-selector': 'ccm_select'}


# Replace only the debug transport after the real trace procedures load.
# The actual trigger, AP2 save/restore, address checks and decoder still run.
TRACE = r"""
proc init {} {}
proc echo {line} {puts $line}
proc shutdown {} {}
proc hi3372_mcpu_status {} {return {authenticated 1 allrunning 1}}
proc hi3372_chip_reset {mode} {puts "reset $mode"; return {request_sent 1}}
proc hi3372_with_dap_clock {script} {uplevel 1 $script}
proc sleep {ms} {}
set ap {0x44 0x882 0x40 0 0x58 0x03000001 0x60 0 0x10 7 0x80 8 0x84 9 0x88 10}
set csr {0x7a0 0 0x7a1 0x20000000 0x7a2 0x1234 0x7b0 0x80 0x7b1 0x3c4fa}
set saved_ap $ap
set saved_csr $csr
proc adapter {cmd speed} {
    if {$speed != 1000} {return}
    proc offset_ap2_read {addr} {dict get $::ap $addr}
    proc offset_ap2_write {addr word} {dict set ::ap $addr $word}
    proc offset_halt {} {dict set ::ap 0x44 0xa82}
    proc offset_resume {hit} {
        puts "resume $hit [dict get $::csr 0x7a2]"
        if {!$hit} {dict set ::ap 0x44 0x882}
    }
    proc offset_csr {addr args} {
        if {[llength $args]} {dict set ::csr $addr [lindex $args 0]}
        dict get $::csr $addr
    }
    proc offset_gpr {n} {dict get $::env(REGS) $n}
    proc offset_read_bytes {addr n} {
        set key [format "%x-%d" $addr $n]
        puts "read $key"
        return [dict get $::env(MEM) $key]
    }
}
set rc [catch {source observe_3372.tcl} problem]
if {$ap ne $saved_ap || $csr ne $saved_csr} {puts "restore failed"; exit 2}
if {$rc} {puts stderr $problem; exit 1}
"""


class StampQueue(unittest.TestCase):
    def test_item38_is_lossy_and_does_not_decode_the_host_length(self):
        for data,expected in (('00004001',0x4000),('00000001',0x4000),('34121234',0x048d),
                              ('ffffefcd',0x4bf3),('0000ffff',0xcfff)):
            self.assertEqual(bmic_item38(bytes.fromhex(data)),expected)
        with self.assertRaises(ValueError):
            bmic_item38(bytes(8))

    def test_crossed_trial_rejected(self):
        with self.assertRaisesRegex(ValueError,'original SED_STAMP'):
            replay_stamp(ARTIFACTS / SED_TRIAL)

    def test_frozen_stamp_and_crossed_identities(self):
        trial = ARTIFACTS / SED_STAMP_TRIAL
        if not (trial / 'media-availability.json').exists():
            self.skipTest('requires local SED_STAMP evidence')
        replay = replay_stamp(trial)
        self.assertTrue(replay['constructor_consistent'])
        self.assertFalse(replay['unique_packet_match'] or replay['rf_confirmed'])
        self.assertFalse(replay['legacy']['dli_matches_item'])
        self.assertFalse(replay['legacy']['map_binding']['bound'])
        self.assertFalse(replay['legacy']['media_delivery_confirmed'])
        control = json.loads((trial/'independent.json').read_bytes())
        media = json.loads((trial/'media-availability.json').read_bytes())
        wire = (trial/'observed-3372/first-tx-icb.bin').read_bytes()[68:397]
        self.assertEqual(stamp_join(control, media, wire)['legacy']['map_binding'],media['map_binding'])
        opened = control['open']
        for row,key,value in ((opened['host_paths'],'group_handle',8),
                              (opened['vendor_context']['records'][0],'group','0'),
                              (opened['vendor_install']['rows']['QUERY_VENDOR_CHILD'][0],'epoch','9'),
                              (opened['vendor_radio']['maps'][0],'parent_sed','00'*10),
                              (media['first_tx_icb'],'member',163),
                              (media['first_tx_icb'],'generation',2),
                              (media['txpd_comparison'],'follower_crc_equal',False)):
            before = row[key]
            row[key] = value
            self.assertFalse(stamp_join(control, media, wire)['constructor_consistent'],key)
            row[key] = before


@unittest.skipUnless(shutil.which('tclsh'), 'requires tclsh')
class TxpdTrace(unittest.TestCase):
    def trace(self, *, h=0, pcm=320, slot=0, regs=None, memory=None, ok=True, engine='tclsh', sed=False,
              stamp=False, pd18=0):
        base = 0x19a68+1492*slot
        gle = 0x11120+16*slot
        reg = {1:0x3c4f2, 8:0x59812038, 9:pcm+h+(4 if pcm else 0), 18:0x12000,
               19:0x13000, 20:0x59813940, 21:0x14000, 22:0x15000}
        reg.update(regs or {})
        pd = bytearray(28)
        pd[18] = pd18
        pd[4:6] = ((base+4)//4).to_bytes(2,'little')
        pd[24:26] = (reg[9] | 0xe000).to_bytes(2,'little')
        mem = {'10c01-1':h, '92c-4':0x3778, '93c-4':0x2000,
               '59813878-6':'ffffff0f80ff', '598138d2-4':'ffefff8f',
               '5981395c-6':'aaaa4a050055', '598139b6-4':'554555e5',
               '59813a00-2':0x0800, '5981399c-2':0xa000, '598139b2-1':0xbc, '13140-1':0,
               '13018-6':'000001000200', '130c4-2':16, '13038-4':0, '1305c-4':15,
               '5981394a-3':'039f00', '12004-2':2, '59812038-28':pd.hex(),
               '1200c-4':0x14000, '14004-2':pcm+h, '14008-2':4, '14018-4':gle,
               '1503c-4':gle, '1501a-14':(pcm+4).to_bytes(2,'little').hex()+'000000000000040000004001',
               f'{gle+4:x}-4':base+h, '8368-5':'689a010008',
               f'{0x59810000+base:x}-12':'000040010110021003100410'}
        mem.update(memory or {})
        m = ' '.join(f"{k} {v if isinstance(v,str) else v.to_bytes(int(k.split('-')[1]),'little').hex()}"
                     for k,v in mem.items() if v is not None)
        r = ' '.join(f'{n} {v:#x}' for n,v in reg.items())
        args = [engine,'-e',TRACE] if engine=='jimsh' else [engine]
        layout,stage = (HANDOFF,SED_TRACE) if stamp else (START,SED_TRACE) if sed else (DOWN,TXPD_STAGE)
        window = SED_STAMP_TRIAL if stamp else SED_TRIAL if sed else ''
        out = subprocess.run(args, cwd=HERE, env=dict(os.environ, PEER_STAGE=stage, PEER_LAYOUT=layout,
                             PEER_SED_WINDOW=window, PEER_SED_READBACK='a'*64 if window else '',
                             PEER_BCPU_STATUS_WINDOW='0', PEER_SIGNED_SHA256=SIGNED[layout], REGS=r, MEM=m),
                             input=TRACE if engine=='tclsh' else '', text=True, capture_output=True, timeout=4)
        self.assertEqual(out.returncode, 0 if ok else 1, out.stderr+out.stdout)
        self.assertEqual(out.stdout.count('reset run'), 1)
        self.assertEqual(out.stdout.count('resume 1 0x3c4fa'), 1)
        self.assertEqual(out.stdout.count('resume 0 0x1234'), 1)
        self.assertIn('OFFSET_TRACE cleanup=running', out.stdout)
        self.assertIn('B2_SCHEDULE mcpu_after=authenticated 1 allrunning 1', out.stdout)
        self.assertEqual('PEER_STAGE_OK='+stage in out.stdout, ok)
        if not ok:
            self.assertNotIn('IOB_TXPD_ENTRY', out.stdout)
            return
        line, = [x for x in out.stdout.splitlines() if x.startswith('IOB_TXPD_ENTRY ')]
        return dict(p.split('=') for p in line.split()[1:]), out.stdout

    def test_replay_descriptor_independent_of_host_and_delivery(self):
        for slot in (0,7):
            _, log = self.trace(slot=slot)
            pd = decode(log.encode(), 0)
            self.assertTrue(pd['constructed_pcm'])
            self.assertTrue(pd['dli_matches_item'])
            self.assertEqual((pd['header_bytes'],pd['descriptor_offset'],pd['txpd_bytes']),
                             (0,0x19a6c+slot*1492,324))
            self.assertFalse(pd['unique_packet_match'])
            tx = dict(complete_vector=True,conn=1,slot=0,member=162,psn=0)
            data = bytes.fromhex('0110021003100410')
            self.assertTrue(relate(pd,tx,data,b'')['first_host_prefix_equal'])
            tx['psn'] += 1
            self.assertFalse(relate(pd,tx,data,b'')['first_host_psn_equal'])
            tx['member'] += 1
            self.assertIsNone(relate(pd,tx,data,b'')['first_host_prefix_equal'])

    def test_paired_halfwords_are_bound_and_preserve_high_bits(self):
        row, log = self.trace()
        self.assertEqual(row['version'], '3')
        for part in ('59813878-6','598138d2-4','5981395c-6','598139b6-4'):
            self.assertEqual(log.count('read '+part), 1)
        maps = decode(log.encode(),0)['sed_maps']
        self.assertEqual((maps['parent'],maps['child']), ('ffffff0f80ffffefff0f','aaaa4a05005555455505'))
        self.assertEqual((maps['parent_upper'],maps['child_upper']), (8,14))
        self.assertEqual(maps['equal_nonempty'], ['and'])
        self.assertEqual(maps['outside_2mhz'], '00'*10)
        for bad in (log.replace(row['child_words'],'na'), log.replace(row['parent_words'],'na'),
                    log.replace(row['child_words'],'f'*19), log.replace('state=complete','state=partial'),
                    log.replace('ids=000001000200','ids=000000000200')):
            with self.assertRaises(ValueError):
                decode(bad.encode(),0)

    def test_foreign_sed_skips_both_map_reads(self):
        for change in ({'13018-6':'000000000200'}, {'92c-4':0x377c}, {'1503c-4':0x11130}):
            row, log = self.trace(memory=change)
            self.assertEqual((row['parent_words'],row['child_words']), ('na','na'))
            self.assertNotRegex(log, 'read 5981(3878|38d2|395c|39b6)-')
            self.assertIsNone(decode(log.encode(),0)['sed_maps'])

    def test_unreadable_map_restores_trigger_and_is_not_a_complete_trace(self):
        self.trace(memory={'598139b6-4':None}, ok=False)

    def test_start_sed_one_stop_has_its_own_receipt(self):
        _,log = self.trace(sed=True)
        self.assertIn('SED_READBACK='+'a'*64, log)
        result = decode(log.encode(), 0, stage=SED_TRACE)
        self.assertTrue(result['sed_maps'])
        self.assertFalse(result['performance_eligible'])
        with self.assertRaises(ValueError):
            decode(log.encode(), 0)
        self.trace(memory={'598139b6-4':None}, sed=True, ok=False)

    def stamp_result(self, log, stamp=True):
        directory = MagicMock()
        (directory / (SED_TRACE+'.log')).read_bytes.return_value = log.encode()
        receipt = dict(diagnostic_only=True, media_txpd_trace=True, boot_exit=0,
                       media_txpd_trace_sha256=hashlib.sha256(log.encode()).hexdigest(), sed_map_trace_version=3)
        if stamp:
            receipt['rx_stamp_version'] = 1
        return read_trace(directory, receipt)

    def test_stamp_copies_or_clears_low_seven_bits_only(self):
        for selector,flag,actual,branch,ok in ((2,0,0xbd,'copy',True), (1,1,0x3d,'copy',True),
                                              (3,0,0x80,'clear',True), (2,0,0,'copy',False)):
            _,log = self.trace(stamp=True,pd18=actual,memory={'59813a00-2':selector<<10,'13140-1':flag})
            for field in ('59813a00-2','5981399c-2','598139b2-1','13140-1'):
                self.assertEqual(log.count('read '+field),1)
            record = self.stamp_result(log)
            phy = record['phy_selection']
            self.assertEqual((phy['selector'],phy['branch'],phy['pd18'],phy['confirmed']),
                             (selector,branch,actual,ok))
            self.assertEqual(bind_map({}, {}, record, {})['checks']['phy_selection'],ok)
            self.assertTrue(record['constructed_pcm'])
            self.assertFalse(record['on_air_confirmed'])

    def test_stamp_keeps_missing_evidence_and_rejects_cross_binding(self):
        _,log = self.trace(stamp=True,pd18=0x3d)
        line, = [x for x in log.splitlines() if x.startswith('IOB_TXPD_PHY ')]
        partial = self.stamp_result(log.replace(line,''))
        self.assertTrue(partial['constructed_pcm'])
        self.assertFalse(partial['phy_selection']['observed'])
        self.assertFalse(bind_map({}, {}, partial, {})['checks']['phy_selection'])
        for bad in (line+'\n'+line, line.replace('event=0f','event=00'), line.replace('sed192=0008','sed192=8'),
                    line.replace('pd=0x59812038','pd=0x59812030'), line+' child320=00'):
            with self.assertRaises(ValueError):
                self.stamp_result(log.replace(line,bad))
        with self.assertRaises(ValueError):
            self.stamp_result(log, stamp=False)

    def test_stamp_read_guard_and_cleanup(self):
        for opts in (dict(),dict(sed=True),dict(stamp=True,pcm=0),dict(stamp=True,h=2),
                     dict(stamp=True,memory={'13018-6':'000000000200'}),
                     dict(stamp=True,memory={'1503c-4':0x11130})):
            _,log = self.trace(**opts)
            self.assertNotRegex(log,r'IOB_TXPD_PHY|read (59813a00|5981399c|598139b2|13140)-')
            if opts.get('stamp'):
                self.assertFalse(self.stamp_result(log)['phy_selection']['confirmed'])
        self.trace(stamp=True,memory={'598139b2-1':None},ok=False)

    def test_queue_diagnostic_preserves_old_item_failure(self):
        _,log = self.trace(stamp=True,pd18=0x3d,memory={'1501a-14':'4401000000000000040000000040'})
        pd = self.stamp_result(log)
        wire = bytes.fromhex('a4a2004401000040010110021003100410')+bytes(312)
        self.assertTrue(all(check_stamp_queue(pd,wire)['checks'].values()))
        self.assertFalse(pd['dli_matches_item'])
        for k,bad in (('item_bytes',320),('offset',8),('item_sdu_raw',320),('item_psn',1),
                      ('aux_bytes',324),('txpd_bytes',320),('prefix','00'*8)):
            result = check_stamp_queue(dict(pd,**{k:bad}),wire)
            self.assertFalse(all(result['checks'].values()),k)
        for offset in (0,1,2,3,5,7,8,9):
            bad = bytearray(wire)
            bad[offset] ^= 0x40
            result = check_stamp_queue(pd,bad)
            self.assertFalse(all(result['checks'].values()),offset)
            if offset == 7:
                self.assertTrue(result['checks']['item38_repacked'])
                self.assertFalse(result['checks']['host_extent'])
        with self.assertRaises(ValueError):
            check_stamp_queue(pd,wire[:-1])

    def test_bind_constructor_requires_first_vector_and_both_group_namespaces(self):
        _,log = self.trace(sed=True)
        pd = decode(log.encode(),0,stage=SED_TRACE)
        ctx = dict(group='8',label='0',acb='0',generation='6',instant='49960')
        paths = dict(same_member=True, ready=True, group_handle=0, set=8, label=0,
                     connection=1,generation=7,handle=162)
        radio = dict(generation='6',acb='0',parent_sed='ffffff0f80ffffefff0f')
        opened = dict(vendor_context=dict(confirmed=True,records=[ctx]), host_paths=paths,
                      member_hci=dict(complete=True), label_before_create=True,
                      vendor_install=dict(confirmed=True), vendor_radio=dict(confirmed=True,maps=[radio]))
        control = dict(txpd=pd,diagnostic_only=True,performance_eligible=False,confirmed=False,
                       open=opened,protected=True,b2_queue=dict(confirmed=True))
        checks = dict(open_member=True,dual_path=True,same_member=True,first_tx_handoff=True)
        comparison = dict(member_matches_host=True,first_host_psn_equal=True,first_host_prefix_equal=True)
        def bind():
            return bind_map(control,checks,pd,comparison)
        result = bind()
        self.assertTrue(result['bound'])
        self.assertEqual((result['g_generation'],result['t_generation']), (7,6))
        self.assertEqual(result['g_child_matches_t_projection'], ['and'])
        self.assertFalse(result['rf_confirmed'])
        for row,k,v in ((ctx,'group','0'), (paths,'group_handle',8), (ctx,'acb','1'),
                        (control,'protected',False), (checks,'first_tx_handoff',False),
                        (comparison,'first_host_psn_equal',False), (pd,'sed_maps',None)):
            old = row[k]
            row[k] = v
            self.assertFalse(bind()['bound'],k)
            row[k] = old

    def test_first_window_has_no_live_dli_or_pool(self):
        _,log = self.trace()
        log = log.replace('version=3','version=2').replace(
            ' parent_words=ffffff0f80ffffefff8f child_words=aaaa4a050055554555e5','')
        self.assertNotIn('sed_maps', decode(log.encode(),0))
        legacy = log.replace('version=2','version=1').replace(
            'pcm_prefix=0110021003100410 item_psn=0000 item_sdu=4001 pool=689a010008 dli=00004001',
            'pcm_prefix=na')
        pd = decode(legacy.encode(),0)
        self.assertTrue(pd['constructed_pcm'])
        for k in ('pool_live','item_psn','prefix','dli_matches_item'):
            self.assertIsNone(pd[k])

    def test_changed_dli_and_extra_bytes_do_not_prove_delivery(self):
        _,log = self.trace()
        bad = log.replace('dli=00004001','dli=01004001')
        self.assertFalse(decode(bad.encode(),0)['dli_matches_item'])
        with self.assertRaises(ValueError):
            decode(log.replace('pool=689a010008','pool=689a010009').encode(),0)
        with self.assertRaises(ValueError):
            decode(log.replace('dli=00004001','dli=na').encode(),0)

    def test_stop_is_unique_and_requires_restoration(self):
        _, log = self.trace()
        for item in (log+log,log.replace('cleanup=running','cleanup=unknown'),
                     log.replace(' h=00 ', ' h=00 h=00 '),
                     log.replace('pc=0x3c4fa','pc=0x3c4f8')):
            with self.assertRaises(ValueError):
                decode(item.encode(),0)
        with self.assertRaises(ValueError):
            decode(log.encode(),1)

    def test_empty_foreign_and_misaligned_are_not_pcm(self):
        for opts in (dict(pcm=0),dict(memory={'11124-4':0x19a6a}),
                     dict(memory={'1503c-4':0x11130}),dict(regs={9:325})):
            _, log = self.trace(**opts)
            self.assertFalse(decode(log.encode(),0)['constructed_pcm'])

    def test_pinned_chain(self):
        for h in (0,2,5):
            row, _ = self.trace(h=h)
            self.assertEqual((row['state'], row['h'], row['pcm_prefix']),
                             ('complete',f'{h:02x}','na' if h else '0110021003100410'))
            self.assertEqual((row['ids'], row['event'], row['count']), ('000001000200','0f000000','1000'))
            self.assertEqual((len(row['pd_raw']), row['node_idx'], row['sed_crc']), (56,'0200','039f00'))

    @unittest.skipUnless(shutil.which('jimsh'), 'requires Jim Tcl')
    def test_jim_commands(self):
        row, _ = self.trace(engine='jimsh')
        self.assertEqual(row['pcm_prefix'], '0110021003100410')
        _,log = self.trace(engine='jimsh', sed=True)
        self.assertTrue(decode(log.encode(), 0, stage=SED_TRACE)['sed_maps'])
        _,log = self.trace(engine='jimsh', stamp=True,pd18=0x3d)
        self.assertTrue(self.stamp_result(log)['phy_selection']['confirmed'])

    def test_empty_or_foreign_pool_never_reads_payload(self):
        for case in (dict(pcm=0), dict(slot=8), dict(memory={'8368-5':'689a010000'}),
                     dict(memory={'11124-4':0x19a6c}), dict(memory={'8368-5':'009a010008'}),
                     dict(memory={'14008-2':1}), dict(regs={9:325}), dict(h=5)):
            row, log = self.trace(**case)
            self.assertEqual((row['state'],row['pcm_prefix']), ('complete','na'))
            self.assertNotRegex(log, r'read 598[0-9a-f]{5}-12')

    def test_bad_pointer_retains_independent_observations(self):
        for case, forbidden in ((dict(regs={19:0x1fff0}), '13018-6'),
                                (dict(memory={'1200c-4':0x14004}), '14004-2'),
                                (dict(memory={'1503c-4':0x11130}), '11124-4'),
                                (dict(memory={'12004-2':1}), '59812038-28'),
                                (dict(memory={'92c-4':0x377c}), '5981394a-3')):
            row, log = self.trace(**case)
            self.assertEqual((row['h'],row['state'],row['pcm_prefix']), ('00','partial','na'))
            self.assertNotIn('read '+forbidden, log)

    def test_bad_return_context_restores_probe(self):
        self.trace(regs={1:0}, ok=False)


@unittest.skipUnless(shutil.which('tclsh'), 'requires tclsh')
class MediaLayout(unittest.TestCase):
    def run_stage(self, layout, stage='retired', bad='', ap2=False, ok=True, digest=None, clock=False,
                  engine='tclsh', out=None):
        if out is None:
            out = CCM_OUT if layout == CCM else '.'
        stub = """
            proc init {} {puts init}
            proc hi3372_mcpu_status {} {return {authenticated 1 allrunning 1}}
            proc hi3372_chip_reset {mode} {puts "reset $mode"; return {request_sent 1}}
            proc hi3372_mcpu_connect {} {}
            proc hi3372_debug_release {} {puts release}
            proc halt {} {puts halt}
            proc hi3372.mcpu {args} {}
            proc adapter {args} {}
            proc sleep {ms} {}
            proc echo {line} {puts $line}
            proc shutdown {} {}
            proc open {path mode} {return [file tail $path]}
            proc read {key} {
                if {$key eq "$::env(BAD)-live-code-info.bin"} {return [string repeat X 72]}
                return [string repeat Y 72]
            }
            proc close {key} {}
            proc dump_image {path address length} {
                if {[file tail $path] eq $::env(BAD)} {error "missing read"}
                puts "read [file tail $path] $address $length"
            }
            unset -nocomplain ::env(PEER_RETIRED_CLOCK)
            if {$::env(MOCK_RETIRED_CLOCK)} {set ::env(PEER_RETIRED_CLOCK) 1}
            if {[catch {source observe_3372.tcl} err]} {puts stderr $err; exit 1}
        """
        args = [engine,'-e',stub] if engine=='jimsh' else [engine]
        proc = subprocess.run(args, cwd=HERE, env=dict(os.environ, PEER_STAGE=stage,MOCK_RETIRED_CLOCK=str(int(clock)),
                              PEER_LAYOUT=layout, BAD=bad, READOUT=str(out), PEER_BCPU_STATUS_WINDOW=str(int(ap2)),
                              PEER_SIGNED_SHA256=SIGNED.get(layout, '') if digest is None else digest),
                              input=stub if engine=='tclsh' else '', capture_output=True, text=True, timeout=5)
        self.assertEqual(proc.returncode, 0 if ok else 1, proc.stderr)
        self.assertEqual('PEER_STAGE_OK='+stage in proc.stdout.splitlines(), ok)
        return proc.stdout.splitlines()

    def test_retired_clock_runstate_identity_and_exact_ranges(self):
        ordinary=self.run_stage(GROUP)
        lines=self.run_stage(GROUP,clock=True)
        extra=[f'read clock-{key}-{i}.bin {addr} {size}' for i in range(2)
               for key,addr,size in [('shared','0x8700e800',9),('local','0x600049a4',4),('cache','0x60004b40',4)]]
        self.assertEqual([line for line in lines if line not in ordinary], extra)
        self.assertLess(lines.index(extra[-1]),lines.index('release'))
        self.assertNotIn('reset run',lines)
        for layout,stage in [(GROUP,'boot'),(CANCEL,'retired'),(LEAD,'retired'),(MEMBER_CLOCK,'retired'),
                             (MEMBER_HISTORY,'retired'), (MEMBER_QUEUE,'retired'), (MEMBER_AUTH,'retired')]:
            self.assertEqual(self.run_stage(layout,stage,clock=True,ok=False),[])
        for bad in ('acpu','bt','clock-shared-0.bin'):
            failed=self.run_stage(GROUP,bad=bad,clock=True,ok=False)
            self.assertEqual(failed.count('release'),1)
            self.assertNotIn(extra[0],failed)

    def test_normal_boot_only(self):
        lines = self.run_stage(ICB, 'boot')
        self.assertEqual(lines.count('reset run'), 1)
        self.assertNotIn('halt', lines)
        for stage, probe in [('offset-boot-trace', False), ('boot', True)]:
            self.assertEqual(self.run_stage(ICB, stage, ap2=probe, ok=False), [])

    def test_single_stop_guard_before_reset(self):
        for layout in (START, DOWN, FAULT, HANDOFF, LEAD, DISPATCH, CANCEL, GROUP, MEMBER_CLOCK, MEMBER_HISTORY, MEMBER_QUEUE, MEMBER_AUTH):
            self.assertEqual(self.run_stage(layout, SED_TRACE, ok=False), [])
        self.assertEqual(self.run_stage(DOWN, 'boot').count('reset run'), 1)
        for stage in ('boot', 'retired', TXPD_STAGE):
            self.assertEqual(self.run_stage(DOWN, stage, digest='0'*64, ok=False), [])
            self.assertEqual(self.run_stage(DOWN, stage, ap2=True, ok=False), [])
        self.assertEqual(self.run_stage(DOWN, 'first-iob-event-boot-trace', ok=False), [])
        for layout in (OLD, ICB, 'stock-peer-schedule', 'stock-local-update'):
            self.assertEqual(self.run_stage(layout, TXPD_STAGE, ok=False), [])

    def check_normal_media(self, layout):
        boot = self.run_stage(layout, 'boot')
        self.assertEqual(boot.count('reset run'), 1)
        self.assertNotIn('halt', boot)
        for stage in ('boot', 'retired'):
            for digest in ('', '0'*64, *(v for k, v in SIGNED.items() if k != layout)):
                self.assertEqual(self.run_stage(layout, stage, digest=digest, ok=False), [])
            self.assertEqual(self.run_stage(layout, stage, ap2=True, ok=False), [])
            self.assertEqual(self.run_stage(DOWN, stage, digest=SIGNED[layout], ok=False), [])
        for stage in (TXPD_STAGE, 'offset-ipc', 'offset-boot-trace', 'schedule-boot-trace',
                      'peer-phase-boot-trace', 'crc-init-boot-trace', 'first-iob-event-boot-trace',
                      'b4-tx-boot-trace', 'vendor-b0-t-boot-trace', 'member-ready-boot-trace',
                      'label-validator-window-boot-trace', 'reset', 'start'):
            self.assertEqual(self.run_stage(layout, stage, ok=False), [])

    def test_flow_only_allows_normal_boot_and_retired(self):
        self.check_normal_media(FLOW)

    def test_clock_only_allows_normal_boot_and_retired(self):
        self.check_normal_media(CLOCK)
        self.assertIn('read media-clock.bin 0x60006ac8 40', self.run_stage(CLOCK))

    def test_tail_only_allows_normal_boot_and_retired(self):
        self.check_normal_media(TAIL)
        lines = self.run_stage(TAIL)
        self.assertIn('read media-credit-tail.bin 0x60007c6c 172', lines)
        self.assertIn('read media-clock.bin 0x60006ad0 40', lines)
        self.assertIn('read media-completions.bin 0x60008850 160', lines)
        self.assertIn('read peer-cache.bin 0x60011058 1732', lines)

    def test_fault_only_allows_normal_boot_and_retired(self):
        self.check_normal_media(FAULT)
        lines = self.run_stage(FAULT)
        self.assertIn('read native-controller.bin 0x60007e70 396', lines)
        self.assertIn('read native-group.bin 0x600059c0 68', lines)

    def test_start_keeps_both_results_and_fault_ownership(self):
        self.check_normal_media(START)
        lines = self.run_stage(START)
        self.assertIn('read media-methods.bin 0x60007620 144', lines)
        self.assertIn('read peer-cache.bin 0x60011098 1732', lines)
        self.assertIn('read media-methods.bin 0x60007bac 84', self.run_stage(FAULT))
        self.assertEqual(self.run_stage(START, digest=FAULT_SIGNED, ok=False), [])

    def test_handoff_only_after_retirement_with_pinned_image(self):
        self.check_normal_media(HANDOFF)
        lines = self.run_stage(HANDOFF)
        self.assertEqual(lines.count('read tx-handoff.bin 0x60009200 240'), 1)
        self.assertIn('read media-methods.bin 0x60007620 144', lines)
        self.assertIn('read owner-paths.bin 0x600059bc 56', lines)
        self.assertIn('read peer-cache.bin 0x60011198 1732', lines)
        self.assertFalse(any(row.startswith('read tx-handoff.bin ') for row in self.run_stage(START)))

    def test_rx_lead_addresses_after_retirement_only(self):
        self.check_normal_media(LEAD)
        lines = self.run_stage(LEAD)
        self.assertIn('read rx-lead.bin 0x60007d98 64', lines)
        self.assertIn('read tx-handoff.bin 0x60009248 240', lines)
        self.assertIn('read media-loss-tail.bin 0x6000552c 12', lines)
        self.assertFalse(any('rx-lead.bin' in x for x in self.run_stage(HANDOFF)))

    def test_dispatch_is_pinned_and_only_read_after_retirement(self):
        self.check_normal_media(DISPATCH)
        lines = self.run_stage(DISPATCH)
        self.assertEqual(lines.count('read tx-dispatch.bin 0x600090b8 216'), 1)
        self.assertIn('read peer-cache.bin 0x60011298 1732', lines)
        self.assertIn('read tx-handoff.bin 0x60008a14 240', lines)
        self.assertIn('read rx-lead.bin 0x60007d90 64', lines)
        self.assertFalse(any('tx-dispatch.bin' in x for x in self.run_stage(LEAD)))
        self.assertEqual(self.run_stage(DISPATCH, digest=LEAD_SIGNED, ok=False), [])
        self.assertEqual(self.run_stage(LEAD, digest=DISPATCH_SIGNED, ok=False), [])

    def test_install_check_requires_its_own_signed_image(self):
        self.check_normal_media(GROUP)
        self.assertIn('read install-check.bin 0x6000acc0 256', self.run_stage(GROUP))
        self.assertEqual(self.run_stage(CANCEL, digest=GROUP_SIGNED, ok=False), [])
        self.assertEqual(self.run_stage(GROUP, digest=CANCEL_SIGNED, ok=False), [])

    def test_member_clock_only_adds_two_retired_records(self):
        from observe_3372 import records_for
        self.check_normal_media(MEMBER_CLOCK)
        self.assertFalse(any(line.startswith('read ') for line in self.run_stage(MEMBER_CLOCK,'boot')))
        lines = self.run_stage(MEMBER_CLOCK)
        reads = [line for line in lines if line.startswith('read ')]
        self.assertEqual(len(reads), 2+42)
        self.assertCountEqual([line.split()[1] for line in reads[2:]],
                              [name+'.bin' for name,_ in records_for(MEMBER_CLOCK)])
        self.assertIn('read media-methods.bin 0x600076c0 144', reads)
        self.assertEqual(reads[-3:], ['read install-check.bin 0x6000ad00 256',
                                     'read member-rate.bin 0x60008448 72',
                                     'read member-samples.bin 0x6000f020 320'])
        self.assertLess(lines.index(reads[-1]), lines.index('release'))
        for bad in ('member-rate.bin', 'member-samples.bin'):
            failed = self.run_stage(MEMBER_CLOCK,bad=bad,ok=False)
            self.assertEqual((failed.count('halt'),failed.count('release')), (1,1))
            self.assertNotIn('reset run',failed)
            self.assertNotIn(reads[-1],failed)

    def test_member_clock_digest_cannot_select_old_layout_or_live_map(self):
        for stage in ('boot','retired'):
            for layout in IMAGES.keys() - {MEMBER_CLOCK}:
                self.assertEqual(self.run_stage(layout,stage,digest=MEMBER_CLOCK_SIGNED,ok=False), [])
            with unittest.mock.patch.dict(os.environ, PEER_LIVE_MAP='8'):
                self.assertEqual(self.run_stage(MEMBER_CLOCK,stage,ok=False), [])

    @unittest.skipUnless(shutil.which('jimsh'), 'requires Jim Tcl')
    def test_member_clock_jim_stage_and_digest_gates(self):
        for stage in ('boot','retired'):
            lines = self.run_stage(MEMBER_CLOCK,stage,engine='jimsh')
            self.assertEqual([line for line in lines if line],self.run_stage(MEMBER_CLOCK,stage))
            for layout,digest in ((GROUP,MEMBER_CLOCK_SIGNED),(MEMBER_CLOCK,GROUP_SIGNED)):
                failed = self.run_stage(layout,stage,digest=digest,ok=False,engine='jimsh')
                # jimsh -e may echo the exit status. No mock command may run.
                self.assertTrue(all(line in ('','1') for line in failed))

    def test_member_history_boot_prefix(self):
        import observe_3372 as g
        env = dict(PEER_LAYOUT=MEMBER_HISTORY, PEER_STAGE='boot', PEER_BCPU_STATUS_WINDOW='0',
                   PEER_SIGNED_SHA256=MEMBER_HISTORY_SIGNED)
        stub = """proc init {} {
    if {$::live_map || $::sed_stage || $::env(PEER_STAGE) ne "boot"} {error "unexpected live stop"}
    puts member-history-1
    exit 42
}"""
        with unittest.mock.patch.object(g,'TCL',HERE/'observe_3372.tcl'):
            witness = g._check_boot_prefix(HERE,env,'member-history-1',stub)
            self.assertEqual((witness['flags'],witness['signed'],witness['stage']),
                             ('member-history-1',MEMBER_HISTORY_SIGNED,'before-init'))
            for bad in (dict(PEER_SIGNED_SHA256=MEMBER_CLOCK_SIGNED),dict(PEER_LAYOUT=MEMBER_CLOCK),
                        dict(PEER_BCPU_STATUS_WINDOW='1'),dict(PEER_LIVE_MAP='8')):
                with self.assertRaises(ValueError):
                    g._check_boot_prefix(HERE,env|bad,'member-history-1',stub)

    def test_ccm_selector_preflight(self):
        import observe_3372 as g
        env = dict(PEER_LAYOUT=CCM, PEER_STAGE='boot', PEER_BCPU_STATUS_WINDOW='0',
                   PEER_SIGNED_SHA256=CCM_SIGNED, READOUT=str(CCM_OUT))
        stub = """proc init {} {
    if {$::live_map || $::sed_stage || !$::ccm_selector} {error "unexpected CCM preflight"}
    puts ccm-selector-1
    exit 42
}"""
        with unittest.mock.patch.object(g, 'TCL', HERE / 'observe_3372.tcl'):
            w = g._check_boot_prefix(CCM_OUT, env, 'ccm-selector-1', stub)
            self.assertEqual((w['flags'], w['signed'], w['stage']),
                             ('ccm-selector-1', CCM_SIGNED, 'before-init'))
            for bad in (dict(READOUT=str(CCM_ISOLATION)), dict(PEER_SED_WINDOW='unexpected'),
                        dict(PEER_SIGNED_SHA256=MEMBER_AUTH_SIGNED), dict(PEER_LIVE_MAP='')):
                with self.assertRaises(ValueError):
                    g._check_boot_prefix(CCM_OUT, env | bad, 'ccm-selector-1', stub)

    def test_ccm_selector_stages_and_destinations(self):
        self.check_normal_media(CCM)
        boot = self.run_stage(CCM, 'boot')
        self.assertFalse(any(line.startswith('read ') for line in boot))
        lines = self.run_stage(CCM)
        self.assertIn('read member-history.bin 0x60013510 7800', lines)
        self.assertIn('read ccm-selector.bin 0x6000cee0 736', lines)
        self.assertLess(lines.index('read ccm-selector.bin 0x6000cee0 736'), lines.index('release'))
        for out in (CCM_WINDOW / 'hi3372-boot-records', CCM_ISOLATION):
            self.assertEqual(self.run_stage(CCM, out=out), lines)
            self.assertEqual(self.run_stage(CCM, 'boot', out=out, ok=False), [])
        for stage in ('boot', 'retired'):
            for out in ('.', CCM_WINDOW, CCM_WINDOW / 'preflight3372', CCM_ISOLATION / 'observed-3372',
                        CCM_WINDOW.parent / 'hi3372-ac1-window-20261216/observed-3372',
                        Path('/unexpected') / CCM_WINDOW.name / CCM_OUT.name):
                self.assertEqual(self.run_stage(CCM, stage, out=out, ok=False), [])
            self.assertEqual(self.run_stage(CCM, stage, clock=True, ok=False), [])
            with unittest.mock.patch.dict(os.environ, PEER_LIVE_MAP='8'):
                self.assertEqual(self.run_stage(CCM, stage, ok=False), [])
            for layout in IMAGES.keys() - {CCM}:
                self.assertEqual(self.run_stage(layout, stage, digest=CCM_SIGNED, ok=False), [])
        self.assertEqual(self.run_stage(CCM, SED_TRACE, ok=False), [])
        for bad in ('acpu', 'bt', 'member-history.bin', 'ccm-selector.bin'):
            failed = self.run_stage(CCM, bad=bad, ok=False)
            self.assertEqual((failed.count('halt'), failed.count('release')), (1, 1))
            self.assertNotIn('reset run', failed)
            self.assertFalse(any(line.startswith('read ccm-selector.bin') for line in failed))
            if bad in ('acpu', 'bt'):
                self.assertTrue(all('code-info.bin' in line for line in failed if line.startswith('read ')))

    @unittest.skipUnless(shutil.which('jimsh'), 'requires Jim Tcl')
    def test_ccm_selector_jim_matches_tcl(self):
        for stage in ('boot', 'retired'):
            actual = self.run_stage(CCM, stage, engine='jimsh')
            self.assertEqual([line for line in actual if line], self.run_stage(CCM, stage))
            bad = self.run_stage(CCM, stage, engine='jimsh', digest=MEMBER_AUTH_SIGNED, ok=False)
            self.assertNotIn('init', bad)

    def test_member_queue_reads_only_after_retirement(self):
        self.check_retired_history(MEMBER_QUEUE, MEMBER_QUEUE_SIGNED, '0x60013868 7792')
        self.check_retired_history(MEMBER_AUTH, MEMBER_AUTH_SIGNED, '0x60013250 7800')

    def check_retired_history(self, profile, signed, record):
        self.check_normal_media(profile)
        self.assertFalse(any(line.startswith('read ') for line in self.run_stage(profile, 'boot')))
        lines = self.run_stage(profile)
        reads = [line for line in lines if line.startswith('read ')]
        self.assertEqual(len(reads), 2+44)
        self.assertEqual(reads[-1], 'read member-history.bin '+record)
        self.assertLess(lines.index(reads[-1]), lines.index('release'))
        for stage in ('boot', 'retired'):
            for layout in IMAGES.keys() - {profile}:
                self.assertEqual(self.run_stage(layout, stage, digest=signed, ok=False), [])
                self.assertEqual(self.run_stage(profile, stage, digest=SIGNED.get(layout, ''), ok=False), [])
        failed = self.run_stage(profile, bad='member-history.bin', ok=False)
        self.assertEqual((failed.count('halt'),failed.count('release')),(1,1))
        self.assertNotIn('reset run',failed)

    def test_member_history_reads_only_after_retirement(self):
        from observe_3372 import records_for
        self.check_normal_media(MEMBER_HISTORY)
        boot = self.run_stage(MEMBER_HISTORY,'boot')
        self.assertFalse(any(line.startswith('read ') for line in boot))
        self.assertEqual(sum(line.startswith('BOOT_SAMPLE_') for line in boot),2)
        lines = self.run_stage(MEMBER_HISTORY)
        reads = [line for line in lines if line.startswith('read ')]
        self.assertEqual(len(reads),2+44)
        self.assertCountEqual([line.split()[1] for line in reads[2:-2]],
                              [name+'.bin' for name,_ in records_for(MEMBER_CLOCK)])
        self.assertIn('read media-methods.bin 0x60007710 144',reads)
        self.assertEqual(reads[-5:], ['read install-check.bin 0x60009960 256',
                                     'read member-rate.bin 0x60008498 72',
                                     'read member-samples.bin 0x6000f060 320',
                                     'read member-remote-features.bin 0x60007100 64',
                                     'read member-history.bin 0x60013868 7400'])
        self.assertLess(lines.index(reads[-1]),lines.index('release'))
        for bad in ('member-remote-features.bin','member-history.bin'):
            failed = self.run_stage(MEMBER_HISTORY,bad=bad,ok=False)
            self.assertEqual((failed.count('halt'),failed.count('release')),(1,1))
            self.assertNotIn('reset run',failed)
            self.assertNotIn(reads[-1],failed)

    def test_member_history_digest_cannot_select_old_layout_or_live_map(self):
        for stage in ('boot','retired'):
            for layout in IMAGES.keys() - {MEMBER_HISTORY}:
                self.assertEqual(self.run_stage(layout,stage,digest=MEMBER_HISTORY_SIGNED,ok=False),[])
            with unittest.mock.patch.dict(os.environ, PEER_LIVE_MAP='8'):
                self.assertEqual(self.run_stage(MEMBER_HISTORY,stage,ok=False),[])

    @unittest.skipUnless(shutil.which('jimsh'), 'requires Jim Tcl')
    def test_member_history_jim_stage_and_digest_gates(self):
        for stage in ('boot','retired'):
            lines = self.run_stage(MEMBER_HISTORY,stage,engine='jimsh')
            self.assertEqual([line for line in lines if line],self.run_stage(MEMBER_HISTORY,stage))
            for layout,digest in ((MEMBER_HISTORY,MEMBER_CLOCK_SIGNED),(MEMBER_CLOCK,MEMBER_HISTORY_SIGNED)):
                failed = self.run_stage(layout,stage,digest=digest,ok=False,engine='jimsh')
                self.assertTrue(all(line in ('','1') for line in failed))

    def test_cancel_has_its_own_image_and_post_run_layout(self):
        self.check_normal_media(CANCEL)
        self.assertIn('read tx-dispatch.bin 0x60008a60 216', self.run_stage(CANCEL))
        self.assertEqual(self.run_stage(DISPATCH, digest=CANCEL_SIGNED, ok=False), [])
        self.assertEqual(self.run_stage(CANCEL, digest=DISPATCH_SIGNED, ok=False), [])

    def test_identity_failure_releases_before_layout_reads(self):
        for layout in (ICB, FLOW, CLOCK, TAIL, FAULT, START, HANDOFF, LEAD, DISPATCH, CANCEL, GROUP, MEMBER_CLOCK, MEMBER_HISTORY, MEMBER_QUEUE, MEMBER_AUTH):
            for name, count in [('acpu', 1), ('bt', 2)]:
                lines = self.run_stage(layout, bad=name, ok=False)
                self.assertEqual(lines.count('release'), 1)
                self.assertEqual(len([line for line in lines if line.startswith('read ')]), count)

    def test_retired_layouts(self):
        for layout in IMAGES:
            lines = self.run_stage(layout)
            self.assertNotIn('reset run', lines)
            self.assertEqual((lines.count('halt'), lines.count('release')), (1, 1))
            reads = [line.split()[1:] for line in lines if line.startswith('read ')]
            self.assertEqual(reads[:2], [['acpu-live-code-info.bin','0x7002d100','72'],
                                        ['bt-live-code-info.bin','0x7020d100','72']])
            records = RECORDS[layout]
            self.assertCountEqual([row[0] for row in reads[2:]], [key+'.bin' for key in records])
            ranges = sorted((int(a,0),int(a,0)+int(n)) for _,a,n in reads[2:])
            self.assertTrue(all(a < b <= c for (a,b),(c,_) in zip(ranges,ranges[1:])))

    @unittest.skipUnless(shutil.which('readelf'), 'requires readelf')
    def test_retired_records_match_local_elf_and_map(self):
        for layout, (folder, digest) in IMAGES.items():
            image = ARTIFACTS / folder / 'application.elf'
            if not image.exists() or not image.with_suffix('.map').exists():
                self.skipTest('local evidence not available')
            self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), digest)
            if layout in SIGNED:
                signed = image.parent / 'application_signed.bin'
                self.assertEqual(hashlib.sha256(signed.read_bytes()).hexdigest(), SIGNED[layout])
            records = RECORDS[layout]
            expected = {}
            for line in self.run_stage(layout):
                if line.startswith('read ') and 'code-info' not in line:
                    _, filename, address, length = line.split()
                    label = Path(filename).stem
                    expected[OWNER_SYMBOLS.get(label, 'hi3372_'+records[label])] = (int(address,0), int(length))
            symbols = subprocess.check_output(['readelf','-Ws',image], text=True)
            self.assertEqual(expected, {p[7]:(int(p[1],16),int(p[2])) for line in symbols.splitlines()
                                       if len(p:=line.split())>=8 and p[3]=='OBJECT' and p[7] in expected})
            with image.with_suffix('.map').open() as f:
                self.assertEqual(expected, {p[4]:(int(p[0],16),int(p[2],16)) for line in f
                                           if len(p:=line.split())==5 and p[4] in expected})
