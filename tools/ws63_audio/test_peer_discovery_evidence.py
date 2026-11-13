import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from peer_discovery_evidence import board,campaign,pcm_compatible
from secure_pcm_evidence import campaign_boot_epoch
from pcm_profile import paired_peer_discovery,campaign_profile

CAP=bytes.fromhex('020700000000000000000000140602a005050102040106030102020106010284000303000000')
ATTRS=[(0x605,0x1016,0x126,bytes([9,42,0,0])),(0x605,0xaaaa,0x130,b''),
    (0x605,0x1015,0x113,bytes([7,91,0,0])),(0x606,0x1078,0x243,bytes([3,0,0,0])),
    (0x606,0x101b,0x224,b''),(0x606,0x101a,0x222,CAP),
    (0x606,0x101f,0x241,bytes.fromhex('092142024302')),(0x606,0x1077,0x223,bytes([3,0,0,0])),
    (0x606,0x1019,0x221,bytes.fromhex('0723220224022302')),(0x606,0x1020,0x242,CAP)]
def fixture():
    lines=['PEER_DISCOVERY_BUILD version=1 only=1 scope=real-read-not-configuration irq=0',
        'CONNECTION id=0 state=1 reason=0 irq=0','BOUND lcid=7 generation=1 host_tid=15',
        'PEER_DISCOVERY_READY generation=1 revision=1 directions=3 tx_ap=42 rx_ap=91 scope=compatibility-not-configuration irq=0',
        'CONNECTION id=0 state=2 reason=16 irq=0',
        'PEER_DISCOVERY version=1 generation=1 revision=1 directions=3 properties=10 reads=8 bytes=106 phase=5 fault=0 overflow=0 stale=0 begin_us=1000 finished_us=50000 retired=1 irq=0',
        'PEER_QUERY_STATUS generation=1 pending_handle=0 last_api=0 read_status=0 discovery_status=11 irq=0',
        'PEER_FORMAT generation=1 rate=16000 interval=10000 sdu=320 bits=16 channels=1 signed=1 little_endian=1 stream=1 irq=0',
        'PEER_RANGES generation=1 conn=0 lcid=7 control_first=256 control_last=384 capability_first=512 capability_last=640 irq=0',
        'PEER_SELECTION generation=1 revision=1 tx_ap=42 tx_group=9 tx_handle=294 tx_capability=578 tx_types=579 rx_ap=91 rx_group=7 rx_handle=275 rx_capability=546 rx_types=547 irq=0']
    for service,uuid,handle,value in ATTRS:lines.append(f'PEER_PROPERTY generation=1 service={service:04x} uuid={uuid:04x} handle={handle} operations=29 length={len(value)} value={value.hex()} irq=0')
    lines += ['PEER_CACHE_RETIRED generation=1 conn=0 lcid=7 local_db=retained irq=0',
        'END bound=1 native_disconnect=1 detach_failed=0 rx=2 tx=2 scope=peer-discovery-not-PCM']
    return ''.join('[AUDIOCTRL] '+line+'\n' for line in lines).encode()

class PeerDiscoveryEvidence(unittest.TestCase):
    def test_explicit_nonmedia_profile_never_downgrades_a_pcm_pair(self):
        fmt=dict(sample_rate_hz=16000,interval_us=10000,sdu_bytes=320,bits=16,channels=1,signed_samples=1,little_endian=1)
        b=dict(peer_discovery_only=True,peer_discovery_version=1,pcm_session_audit=False,service_channel_audit=False,pcm_format=fmt)
        pair={1:dict(b),2:dict(b)}
        self.assertTrue(paired_peer_discovery(pair));self.assertEqual(campaign_profile(pair),(10000,320,False))
        for key,value in [('peer_discovery_only',False),('peer_discovery_version',True),('pcm_session_audit',True),
            ('service_channel_audit',True),('pcm_secure_experiment',True),('pcm_format',{**fmt,'sdu_bytes':640})]:
            bad={1:dict(b),2:{**b,key:value}}
            with self.assertRaises(ValueError):campaign_profile(bad)
        with self.assertRaises(ValueError):campaign_profile(pair,peer_reset=True)
    def test_independent_nonfixture_identity_and_superset(self):
        self.assertEqual(len(CAP),38);self.assertTrue(pcm_compatible(CAP))
        r=board(fixture());self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['independently_selected'][1]['ap'],42)
        self.assertEqual(r['independently_selected'][2]['ap'],91)
        self.assertEqual(r['local_query_span_us'],49000)
    def test_missing_duplicate_and_corrupt_records_fail_closed(self):
        data=fixture()
        for line in data.splitlines(True):
            self.assertFalse(board(data.replace(line,b''))['observation_pass'],line)
            self.assertFalse(board(data+line)['observation_pass'],line)
        for old,new in [(b'fault=0',b'fault=-8'),(b'phase=5',b'phase=4'),(b'overflow=0',b'overflow=1'),
            (b'retired=1',b'retired=0'),(b'bytes=106',b'bytes=105'),(b'properties=10',b'properties=9'),
            (b'last_api=0',b'last_api=9'),(b'read_status=0',b'read_status=5'),(b'pending_handle=0',b'pending_handle=275'),
            (b'reads=8',b'reads=7'),(b'tx_ap=42',b'tx_ap=2'),(b'bits=16',b'bits=24'),
            (b'tx_capability=578',b'tx_capability=580'),(b'finished_us=50000',b'finished_us=5001000'),
            (b'capability_first=512',b'capability_first=300'),(b'operations=29',b'operations=0'),
            (b'handle=578',b'handle=546'),(b'uuid=1020',b'uuid=101a'),(b'length=38',b'length=37')]:
            self.assertFalse(board(data.replace(old,new))['observation_pass'],old)
        self.assertFalse(board(data+b'[AUDIOPCM] ATTACH session=1\n')['observation_pass'])
        self.assertFalse(board(data.replace(b'irq=0',b'irq=1'))['observation_pass'])
    def test_capability_malformed_missing_and_capacity(self):
        for n in range(len(CAP)):
            with self.assertRaises(ValueError):pcm_compatible(CAP[:n])
        self.assertFalse(pcm_compatible(bytes.fromhex('010700000000000101000000')))
        small=bytearray(CAP);small[15:17]=(319).to_bytes(2,'little');self.assertFalse(pcm_compatible(small))
        bad=bytearray(CAP);bad[12]=255
        with self.assertRaises(ValueError):pcm_compatible(bad)
    def setup_capture(self,root):
        sn='23121301';build=root/'build';build.mkdir()
        expected=dict(node=1,build=str(build),image_sha256='0'*64,peer_discovery_only=True,peer_discovery_version=1,pcm_session_audit=False)
        manifest={**expected,'control_node':1,'files':{'ws63-audio-sign.bin':{'sha256':'0'*64}}}
        (build/'manifest.json').write_text(json.dumps(manifest))
        prefix=b'[AUDIOCTRL] FAIL old instance\n';boot=b'[AUDIOPCM] BOOT context\n[AUDIOCTRL] BOOT ws63-audio-control-node-1 fixture\n'
        (root/(sn+'.uart.bin')).write_bytes(prefix+boot+fixture())
        (root/(sn+'.reset.log')).write_bytes(b'CAPTURE_RESET_ASSERTED\nCAPTURE_RESET_RELEASED\n')
        meta=dict(expected_boards={sn:expected},reset_offsets={sn:len(prefix)},reset_boundary_version=1,
            reset_boundaries={sn:dict(version=1,offset=len(prefix),uart_offsets={sn:len(prefix)},held_observed_s=0.6,quiet_observed_s=0.3)},
            reset_events=[dict(serial=sn,exit=0)])
        (root/'campaign.json').write_text(json.dumps(meta));return sn,meta
    def test_peer_reset_scope_never_becomes_pcm_proof(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);sn,meta=self.setup_capture(root)
            with self.assertRaises(ValueError):campaign_boot_epoch(root/(sn+'.uart.bin'),root/'campaign.json',0)
            with patch('peer_discovery_evidence.verify',return_value={'pass':True}):r=campaign(root)
            self.assertTrue(r['boards'][sn]['observation_pass']);self.assertFalse(r['observation_pass'])
            for field,value in [('peer_discovery_version',True),('pcm_session_audit',True),('peer_discovery_only',False),('image_sha256','1'*64)]:
                altered=json.loads(json.dumps(meta));altered['expected_boards'][sn][field]=value
                (root/'campaign.json').write_text(json.dumps(altered))
                with patch('peer_discovery_evidence.verify',return_value={'pass':True}),self.assertRaises(ValueError):campaign(root)
            (root/'campaign.json').write_text(json.dumps(meta));p=root/(sn+'.uart.bin');raw=p.read_bytes();offset=meta['reset_offsets'][sn]
            p.write_bytes(raw[:offset]+b'[AUDIOCTRL] FAIL new instance\n'+raw[offset:])
            with patch('peer_discovery_evidence.verify',return_value={'pass':True}),self.assertRaises(ValueError):campaign(root)

if __name__=='__main__':unittest.main()
