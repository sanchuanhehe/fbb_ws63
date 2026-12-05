import unittest
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
from discovery_evidence import board,public_information,SCOPE,campaign,scanner_uart

A='010101020102070405060606030e0606010000000100000001000000'
R='0b0957533633415544494f'

def fixture(node=1):
    adv=node==2;q={k:0 for k in SCOPE}
    q.update(version=1,generation=7,mode=int(adv),phase=5,starts=1,enabled=1,stops=1,disabled=1,
        removes=int(adv),removed=int(adv),reports=0 if adv else 20,updates=0 if adv else 2,no_connect=1)
    scope=('[AUDIODISC] SCOPE '+' '.join(f'{k}={v}' for k,v in q.items())+'\n').encode()
    done=6000220 if adv else 3000210
    time=(f'[AUDIODISC] TIME begin=100 active=200 stop={done-20 if adv else done-10} stopped={done-10 if adv else done} removed={done if adv else 0} done={done} callback_first=150 callback_last={done-1} scope=local-processing-and-ingress-not-RF irq=0\n').encode()
    local=f'[AUDIODISC] LOCAL type=0 address=02630000000{node} announce={A} response={R} irq=0\n'.encode()
    candidate=(f'[AUDIODISC] CANDIDATE index=0 generation=7 revision=2 type=0 address=026300000002 rssi=-50 event=3 services=3 streams=1 transmit=1 receive=1 eligible=1 announce={A} response={R} name={R[4:]} irq=0\n'.encode() if not adv else b'')
    end=f'[AUDIODISC] END eligible={0 if adv else 1} scope=radio-discovery-only-not-PCM-capability-or-connection irq=0\n'.encode()
    return scope+time+local+candidate+end

class DiscoveryEvidence(unittest.TestCase):
    def test_partial_audio_list_without_table89_is_retained_but_not_selected(self):
        boot=b'[AUDIOCTRL] BOOT ws63-audio-control-node-1 fixture\n'
        candidate_address=b'0123456789af'
        data=fixture().replace(b'address=026300000002',b'address='+candidate_address)
        prefix,data=data.split(b'[AUDIODISC] CANDIDATE ')
        data=data.replace(A.encode(),b'070405060606').replace(R.encode(),b'0b0454657374')
        data=data.replace(b'name='+R[4:].encode(),b'name=54657374')
        data=data.replace(b'streams=1 transmit=1 receive=1',b'streams=0 transmit=0 receive=0')
        data=boot+prefix+b'[AUDIODISC] CANDIDATE '+data.replace(b'eligible=1',b'eligible=0')
        result=scanner_uart(data,'0123456789AF')
        self.assertTrue(result['observation_pass'],result)
        row=result['candidates'][0]
        self.assertEqual(row['display_name'],'Test')
        self.assertTrue(row['advertises_audio_services'])
        self.assertFalse(row['table89_present'])
        self.assertEqual((row['eligible'],row['announce']),(0,'070405060606'))
        self.assertEqual(result['public_address_lookup']['matched_indices'],[0])
        self.assertFalse(result['peer_hardware_identity_proven'])
        self.assertFalse(result['PCM_capability_confirmed'])
        self.assertFalse(result['PCM_delivery_proven'])
        self.assertFalse(scanner_uart(data.replace(b'CANDIDATE index=0',b'CANDIDATE index=1').replace(
            b'type=0 address='+candidate_address,b'type=1 address='+candidate_address),
            candidate_address.decode())['public_address_lookup']['matched_indices'])
        self.assertFalse(scanner_uart(boot+data)['observation_pass'])
        self.assertFalse(scanner_uart(data.replace(boot,b''))['observation_pass'])
        self.assertFalse(scanner_uart(data+b'APP|exception:\n')['observation_pass'])
        self.assertFalse(scanner_uart(data.replace(b'report_drops=0',b'report_drops=1'))['observation_pass'])
        with self.assertRaises(ValueError):scanner_uart(data,'1234')

    def boot_fixture(self,root):
        sn='23121301';build=root/'build';build.mkdir()
        expected=dict(node=1,build=str(build),pcm_session_audit=True,
            device_discovery_radio_version=1,device_discovery_only=True)
        (build/'manifest.json').write_text(json.dumps(expected))
        prefix=b'[AUDIOCTRL] FAIL old interrupted instance\n'
        boot=b'[AUDIOPCM] BOOT fixture\n[AUDIOCTRL] BOOT ws63-audio-control-node-1 fixture\n'
        (root/(sn+'.uart.bin')).write_bytes(prefix+boot+fixture())
        (root/(sn+'.reset.log')).write_bytes(b'CAPTURE_RESET_ASSERTED\nCAPTURE_RESET_RELEASED\n')
        meta=dict(expected_boards={sn:expected},reset_offsets={sn:len(prefix)},reset_boundary_version=1,
            reset_boundaries={sn:dict(version=1,offset=len(prefix),uart_offsets={sn:len(prefix)},held_observed_s=0.6,quiet_observed_s=0.3)},
            reset_events=[dict(serial=sn,exit=0)])
        return sn,meta

    def test_capture_selection_retains_old_prefix_and_requires_actual_reset_proof(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);sn,meta=self.boot_fixture(root)
            (root/'campaign.json').write_text(json.dumps(meta))
            with patch('discovery_evidence.verify',return_value={'pass':True}):r=campaign(root)
            self.assertEqual(r['observer_version'],2)
            self.assertTrue(r['boards'][sn]['observation_pass'])
            self.assertEqual(r['selection'][sn]['reset_offset'],meta['reset_offsets'][sn])
            self.assertFalse(r['observation_pass']) # one board is not a paired radio test
            for change in ('version','marker','held','offset'):
                altered=json.loads(json.dumps(meta));log=b'CAPTURE_RESET_ASSERTED\nCAPTURE_RESET_RELEASED\n'
                if change=='version':altered['reset_boundary_version']=0
                if change=='marker':log=b'CAPTURE_RESET_RELEASED\n'
                if change=='held':altered['reset_boundaries'][sn]['held_observed_s']=0.1
                if change=='offset':altered['reset_offsets'][sn]+=1
                (root/'campaign.json').write_text(json.dumps(altered));(root/(sn+'.reset.log')).write_bytes(log)
                with patch('discovery_evidence.verify',return_value={'pass':True}),self.assertRaises(ValueError):campaign(root)

    def test_a_failure_inside_reset_window_cannot_be_hidden_by_a_later_good_scope(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);sn,meta=self.boot_fixture(root);p=root/(sn+'.uart.bin');data=p.read_bytes();offset=meta['reset_offsets'][sn]
            p.write_bytes(data[:offset]+b'[AUDIOCTRL] FAIL actual new instance\n'+data[offset:])
            (root/'campaign.json').write_text(json.dumps(meta))
            with patch('discovery_evidence.verify',return_value={'pass':True}),self.assertRaises(ValueError):campaign(root)

    def test_independent_standard_bytes_and_async_both_modes(self):
        decoded=public_information((bytes.fromhex(A),bytes.fromhex(R)))
        self.assertEqual(decoded['streams'],(1,1,1));self.assertEqual(decoded['services'],[0x605,0x606])
        self.assertFalse(decoded['services_complete']);self.assertEqual(decoded['name'],R[4:])
        for node in (1,2):
            x=board(fixture(node),node);self.assertTrue(x['observation_pass'],x)
            self.assertFalse(x['full_acceptance'])
    def test_acceptance_counts_not_callbacks_quiet_or_pcm(self):
        for node in (1,2):
            data=fixture(node)
            for a,b in ((b'enabled=1',b'enabled=0'),(b'disabled=1',b'disabled=0'),
                (b'phase=5',b'phase=3'),(b'fault=0',b'fault=-8'),(b'control_drops=0',b'control_drops=1'),
                (b'report_drops=0',b'report_drops=1'),(b'connections=0',b'connections=1'),
                (b'queued=0',b'queued=1'),(b'configure_api=0',b'configure_api=42'),
                (b'no_connect=1',b'no_connect=0')):
                self.assertFalse(board(data.replace(a,b),node)['observation_pass'],(node,a))
            for line in data.splitlines(True):
                if b'CANDIDATE ' in line:continue
                self.assertFalse(board(data.replace(line,b''),node)['observation_pass'])
                self.assertFalse(board(data+line,node)['observation_pass'])
            self.assertFalse(board(data+b'[AUDIODISC] LATE_FAULT retained=1\n',node)['observation_pass'])
    def test_candidate_contents_and_stream_purpose_not_codec(self):
        data=fixture()
        for a,b in ((b'rssi=-50',b'rssi=-500'),(b'eligible=1',b'eligible=0'),
            (b'services=3',b'services=2'),(b'event=3',b'event=11'),(b'index=0',b'index=4'),
            (b'name='+R[4:].encode(),b'name=00'),(b'revision=2',b'revision=0')):
            self.assertFalse(board(data.replace(a,b),1)['observation_pass'],a)
        for p in (b'\x03\x01\x06',b'\x07\x01\x06',b'\x0b\x03ab',b'\x01\x01\xff'):
            with self.assertRaises(ValueError):public_information((p,))
        with self.assertRaises(ValueError):public_information((bytes.fromhex(A),bytes.fromhex('05020506')))
