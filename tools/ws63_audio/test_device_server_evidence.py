"""Synthetic server observation/build guards, not hardware or PCM acceptance."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import build_audio
from discovery_evidence import server_board,board
from test_discovery_evidence import fixture as radio_fixture
from test_peer_discovery_evidence import fixture as peer_fixture

def fixture():
    radio=radio_fixture(2).replace(b'generation=7',b'generation=1').replace(b'version=1',b'version=3').replace(b'no_connect=1',b'no_connect=0')
    radio=radio.replace(b'stops=1 disabled=1 terminated=0',b'stops=0 disabled=0 terminated=1').replace(b'stop=6000200',b'stop=0')
    build=b'[AUDIOCTRL] DEVICE_SERVER_BUILD version=1 one_campaign=1 known_peer_only=1 scope=standard-advertisement-parent-query-not-PCM irq=0\n'
    watch=b'[AUDIOCTRL] PREBIND_WATCH generation=1 irq=0\n'
    parent=b'[AUDIOCTRL] DEVICE_SERVER_HANDOFF version=1 generation=1 parent=0 type=0 address=026300000001 callback_us=3000000 handoff_us=6000300 known_peer_only=1 radio_removed=1 scope=actual-parent-not-authentication-or-PCM irq=0\n'
    peer=peer_fixture().replace(b'begin_us=1000',b'begin_us=6000400').replace(b'finished_us=50000',b'finished_us=6049400')
    return build+watch+radio+parent+peer

class DeviceServerEvidence(unittest.TestCase):
    def test_complete_query_is_not_pairing_or_pcm(self):
        r=server_board(fixture());self.assertTrue(r['observation_pass'],r)
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['pairing_proven']);self.assertFalse(r['PCM_delivery_proven'])
        self.assertFalse(board(fixture(),2)['observation_pass']) # original radio-only verdict is preserved

    def test_actual_terminal_remove_and_known_identity_required(self):
        for old,new in ((b'terminated=1',b'terminated=0'),(b'removed=1',b'removed=0'),
            (b'queued=0',b'queued=1'),(b'control_drops=0',b'control_drops=1'),
            (b'address=026300000001',b'address=026300000003'),(b'parent=0',b'parent=1'),
            (b'known_peer_only=1',b'known_peer_only=0'),(b'handoff_us=6000300',b'handoff_us=3000000')):
            self.assertFalse(server_board(fixture().replace(old,new))['observation_pass'],old)
        for tag in (b'DEVICE_SERVER_BUILD ',b'DEVICE_SERVER_HANDOFF ',b'PREBIND_WATCH '):
            line=next(x for x in fixture().splitlines(True) if tag in x)
            for altered in (b'',line+line,line.replace(b' irq=0',b' irq=0 extra=1'),line.replace(b' irq=0',b' irq=0 irq=0')):
                self.assertFalse(server_board(fixture().replace(line,altered))['observation_pass'],(tag,altered))

    def test_invalid_builds_cannot_create_output(self):
        flags=['--control-node','2','--service-db','--service-properties','--service-config','--service-channel',
               '--pcm-session','--startup-policy','ready-gate','--device-discovery','--peer-discovery','--device-server']
        invalid=[['--device-server'],[x for x in flags if x!='--peer-discovery'],[x for x in flags if x!='--device-discovery'],
                 flags+['--device-connect'],flags+['--peer-session'],flags+['--pcm-secure'],flags+['--pcm-duration-ms','3000']]
        wrong=flags.copy();wrong[1]='1';invalid.append(wrong)
        with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)):
            for args in invalid:
                with patch.object(sys,'argv',['build_audio.py','rejected-model']+args),contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as e:build_audio.main()
                self.assertEqual(e.exception.code,2);self.assertFalse((Path(folder)/'artifacts').exists())

    def test_real_call_edges_are_required(self):
        missing=None
        def edge(assembly,a,b):return (a,b)!=missing and not (a=='ws63_audio_control_poll' and b in ('ws63_native_ssap_watch_peer','sle_start_announce','sle_stop_announce','sle_remove_announce'))
        with patch('build_audio.cold_control_call_witness',side_effect=edge):
            self.assertTrue(all(build_audio.discovery_radio_link('fixture',server=True)['checks'].values()))
            for missing in (('device_server_begin','ws63_native_ssap_watch_peer'),
                ('device_server_handoff','ws63_device_discovery_server_quiet'),
                ('device_server_connection','ws63_device_discovery_parent_admit'),
                ('discovery_begin_owned','audio_device_info_encode')):
                with self.assertRaises(ValueError):build_audio.discovery_radio_link('fixture',server=True)
            with self.assertRaises(ValueError):build_audio.discovery_radio_link('fixture',True,True)

if __name__=='__main__':unittest.main()
