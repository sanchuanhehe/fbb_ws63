"""Synthetic observation tests, never board/connection/PCM acceptance."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from discovery_evidence import board, connection_board, main
from test_discovery_evidence import fixture as radio_fixture
from test_peer_discovery_evidence import fixture as peer_fixture
from build_audio import discovery_radio_link
import build_audio
import sys


def fixture():
    radio=radio_fixture().replace(b'generation=7',b'generation=1').replace(b'version=1',b'version=2').replace(b'no_connect=1',b'no_connect=0')
    request=b'[AUDIOCTRL] DEVICE_CONNECT_REQUEST version=1 generation=1 revision=2 index=0 type=0 address=026300000002 selected_us=3000220 announce_us=2999000 response_us=2999000 requested_us=3000250 parameters=0 status=0 accepted=1 scope=candidate-not-authentication-or-PCM irq=0\n'
    parent=b'[AUDIOCTRL] DEVICE_CONNECT_PARENT version=1 generation=1 revision=2 id=0 type=0 address=026300000002 callback_us=3000280 observed_us=3000300 scope=actual-connection-callback-not-pairing irq=0\n'
    build=b'[AUDIOCTRL] DEVICE_CONNECT_BUILD version=1 one_campaign=1 client_only=1 scope=discovery-parent-capabilities-not-PCM-or-safe-reopen irq=0\n'
    peer=peer_fixture().replace(b'begin_us=1000',b'begin_us=3000400').replace(b'finished_us=50000',b'finished_us=3049400')
    peer=peer.replace(b'[AUDIOCTRL] PEER_DISCOVERY_READY ',parent+b'[AUDIOCTRL] PEER_DISCOVERY_READY ')
    return build+radio+request+peer


def captured_fixture():
    return fixture().replace(b'DEVICE_CONNECT_BUILD version=1',b'DEVICE_CONNECT_BUILD version=2').replace(
        b'DEVICE_CONNECT_REQUEST version=1',b'DEVICE_CONNECT_REQUEST version=2').replace(
        b'client_only=1 scope=',b'client_only=1 time_source=callback-ingress scope=')


class DeviceConnectEvidence(unittest.TestCase):
    def test_invalid_build_combinations_rejected_before_output_creation(self):
        baseline=['--control-node','1','--service-db','--service-properties','--service-config','--service-channel',
                  '--pcm-session','--startup-policy','ready-gate','--device-discovery','--peer-discovery','--device-connect']
        with tempfile.TemporaryDirectory() as directory,patch.object(build_audio,'ROOT',Path(directory)):
            invalid=[['--device-connect'],[v for v in baseline if v!='--device-discovery'],
                     [v for v in baseline if v!='--peer-discovery'],baseline+['--pcm-secure'],
                     baseline+['--peer-session']]
            other=baseline.copy();other[other.index('--control-node')+1]='2';invalid.append(other)
            for flags in invalid:
                with patch.object(sys,'argv',['build_audio.py','rejected-model']+flags),contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2)
                self.assertFalse((Path(directory)/'artifacts').exists())

    def test_real_address_text_and_distinct_advertisement_query_revisions(self):
        r=connection_board(fixture());self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['request']['address'],'026300000002')
        self.assertEqual(r['request']['revision'],2)
        self.assertEqual(r['capability']['query']['revision'],1)
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['PCM_delivery_proven']);self.assertFalse(r['pairing_proven'])
        self.assertEqual(r['candidate_time_source'],'owner-processing');self.assertFalse(r['callback_ingress_age_observed'])

    def test_captured_source_contract_is_explicit_and_legacy_stays_distinct(self):
        r=connection_board(captured_fixture());self.assertTrue(r['observation_pass'],r)
        self.assertEqual(r['candidate_time_source'],'callback-ingress');self.assertTrue(r['callback_ingress_age_observed'])
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['pairing_proven'])
        for before,after in ((b'DEVICE_CONNECT_REQUEST version=2',b'DEVICE_CONNECT_REQUEST version=1'),
            (b'time_source=callback-ingress ',b''),(b'time_source=callback-ingress',b'time_source=owner-processing'),
            (b'DEVICE_CONNECT_BUILD version=2',b'DEVICE_CONNECT_BUILD version=3'),
            (b'announce_us=2999000',b'announce_us=1000250'),
            (b'announce_us=2999000',b'announce_us=201'),
            (b'response_us=2999000',b'response_us=3000220')):
            self.assertFalse(connection_board(captured_fixture().replace(before,after))['observation_pass'],(before,after))
        self.assertFalse(connection_board(fixture().replace(b'client_only=1 scope=',
            b'client_only=1 time_source=callback-ingress scope='))['observation_pass'])

    def test_no_response_name_not_required_for_eligible_advertisement(self):
        data=fixture().replace(b'response_us=2999000',b'response_us=0')
        # The local advertiser remains unchanged; only the peer lacks a response.
        line=next(line for line in data.splitlines(True) if line.startswith(b'[AUDIODISC] CANDIDATE '))
        altered=line.replace(b'response=0b0957533633415544494f',b'response=').replace(b'name=57533633415544494f',b'name=')
        self.assertTrue(connection_board(data.replace(line,altered))['observation_pass'])

    def test_missing_duplicate_broken_or_extra_fields_fail_closed(self):
        data=fixture()
        for line in data.splitlines(True):
            self.assertFalse(connection_board(data.replace(line,b''))['observation_pass'],line)
            self.assertFalse(connection_board(data+line)['observation_pass'],line)
        for tag in (b'DEVICE_CONNECT_BUILD ',b'DEVICE_CONNECT_REQUEST ',b'DEVICE_CONNECT_PARENT '):
            line=next(line for line in data.splitlines(True) if tag in line)
            for bad in (line.replace(b' irq=0',b' irq=0 irq=0'),line.replace(b' irq=0',b' garbage irq=0'),
                        line.replace(b' irq=0',b' extra=1 irq=0'),b'broken '+line):
                self.assertFalse(connection_board(data.replace(line,bad))['observation_pass'],bad)

    def test_wrong_identity_rejected_query_and_no_media_boundary(self):
        data=fixture()
        for old,new in [(b'index=0 type=0 address=',b'index=3 type=0 address='),
            (b'revision=2 id=0',b'revision=3 id=0'),(b'address=026300000002 selected',b'address=26300000002 selected'),
            (b'address=026300000002 callback',b'address=026300000003 callback'),
            (b'type=0 address=026300000002 selected',b'type=1 address=026300000002 selected'),
            (b'parameters=0',b'parameters=7'),(b'accepted=1',b'accepted=0'),(b'client_only=1',b'client_only=0'),
            (b'callback_us=3000280',b'callback_us=3000200'),(b'callback_us=3000280',b'callback_us=3000400'),
            (b'observed_us=3000300',b'observed_us=3000500'),(b'announce_us=2999000',b'announce_us=1000250'),
            (b'announce_us=2999000',b'announce_us=3000240'),(b'response_us=2999000',b'response_us=0'),
            (b'response_us=2999000',b'response_us=1000250'),(b'selected_us=3000220',b'selected_us=3000200'),
            (b'requested_us=3000250',b'requested_us=18446744073709551616'),
            (b'requested_us=3000250',b'requested_us=-1'),(b'version=2 generation',b'version=1 generation'),
            (b'no_connect=0',b'no_connect=1'),(b'tx_ap=42',b'tx_ap=43'),(b'retired=1',b'retired=0')]:
            self.assertIn(old,data);self.assertFalse(connection_board(data.replace(old,new))['observation_pass'],(old,new))
        self.assertFalse(connection_board(data+b'[AUDIOCTRL] PCM_CONFIG_BIND generation=1\n')['observation_pass'])
        self.assertFalse(connection_board(data+b'[AUDIOPCM] ATTACH session=1\n')['observation_pass'])
        self.assertFalse(board(data,1)['observation_pass'])
        with self.assertRaises(ValueError):board(data,2,bridge=True)

    def test_selected_file_cli_does_not_invent_reset_or_hardware_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'model.uart.bin';path.write_bytes(fixture())
            output=io.StringIO()
            with contextlib.redirect_stdout(output):self.assertEqual(main([str(path),'--connection-uart']),0)
            r=json.loads(output.getvalue());self.assertEqual(r['provenance'],'supplied-file-no-reset-selection-proof')
            self.assertFalse(r['full_acceptance'])
            path.write_bytes(b'')
            with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(main([str(path),'--connection-uart']),1)

    def test_link_scope_requires_candidate_edges_without_fixed_connect_fallback(self):
        missing={'edge':None}
        def edge(assembly,caller,callee):
            self.assertEqual(assembly,'model')
            if (caller,callee)==missing['edge']:return False
            return (caller,callee) not in (
                ('ws63_audio_control_poll','ws63_native_ssap_watch_peer'),
                ('ws63_audio_control_poll','sle_connect_remote_device'))
        with patch('build_audio.cold_control_call_witness',side_effect=edge):
            self.assertTrue(all(discovery_radio_link('model',True)['checks'].values()))
            for pair in (('device_connect_request','sle_connect_remote_device'),
                         ('device_connect_request','ws63_device_discovery_validate'),
                         ('ws63_device_discovery_poll','audio_discovery_report_captured'),
                         ('ws63_audio_control_poll','device_connect_parent')):
                missing['edge']=pair
                with self.assertRaises(ValueError):discovery_radio_link('model',True)
            missing['edge']=None
            with self.assertRaises(ValueError):discovery_radio_link('model',1)


if __name__=='__main__':unittest.main()
