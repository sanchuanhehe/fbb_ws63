"""Replay the real Tcl layout with mock OpenOCD commands. No probe or board access."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import unittest


HERE = Path(__file__).resolve().parent
ARTIFACTS = HERE.parents[2] / 'artifacts/ws63-audio'
OLD = 'stock-native-media'
ICB = 'stock-native-media-icb'
IMAGES = {
    OLD: ('hi3372-native-media-20261213/fangge', '5de888cdcbbcb09fb98d609871dbfb540c4cb05872d2f5c2faa57b9605894b43'),
    ICB: ('hi3372-media-tx-icb-20261213/publish', '6dc746f71a6e528ed50cf4b4021dc7174af38d21ba224c6d3bea477e092759c4'),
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


@unittest.skipUnless(shutil.which('tclsh'), 'requires tclsh')
class MediaLayout(unittest.TestCase):
    def run_stage(self, layout, stage='retired', bad='', ap2=False, ok=True):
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
            proc dump_image {path address length} {puts "read [file tail $path] $address $length"}
            if {[catch {source observe_3372.tcl} err]} {puts stderr $err; exit 1}
        """
        proc = subprocess.run(['tclsh'], cwd=HERE, env=dict(os.environ, PEER_STAGE=stage,
                              PEER_LAYOUT=layout, BAD=bad, READOUT='.', PEER_BCPU_STATUS_WINDOW=str(int(ap2))),
                              input=stub, capture_output=True, text=True, timeout=5)
        self.assertEqual(proc.returncode, 0 if ok else 1, proc.stderr)
        self.assertEqual('PEER_STAGE_OK='+stage in proc.stdout.splitlines(), ok)
        return proc.stdout.splitlines()

    def test_normal_boot_only(self):
        lines = self.run_stage(ICB, 'boot')
        self.assertEqual(lines.count('reset run'), 1)
        self.assertNotIn('halt', lines)
        for stage, probe in [('offset-boot-trace', False), ('boot', True)]:
            self.assertEqual(self.run_stage(ICB, stage, ap2=probe, ok=False), [])

    def test_identity_failure_releases_before_layout_reads(self):
        for name, count in [('acpu', 1), ('bt', 2)]:
            lines = self.run_stage(ICB, bad=name, ok=False)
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
            records = SYMBOLS | EXTRA if layout == ICB else SYMBOLS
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
            records = SYMBOLS | EXTRA if layout == ICB else SYMBOLS
            expected = {}
            for line in self.run_stage(layout):
                if line.startswith('read ') and 'code-info' not in line:
                    _, filename, address, length = line.split()
                    expected['hi3372_'+records[Path(filename).stem]] = (int(address,0), int(length))
            symbols = subprocess.check_output(['readelf','-Ws',image], text=True)
            self.assertEqual(expected, {p[7]:(int(p[1],16),int(p[2])) for line in symbols.splitlines()
                                       if len(p:=line.split())>=8 and p[3]=='OBJECT' and p[7] in expected})
            with image.with_suffix('.map').open() as f:
                self.assertEqual(expected, {p[4]:(int(p[0],16),int(p[2],16)) for line in f
                                           if len(p:=line.split())==5 and p[4] in expected})
