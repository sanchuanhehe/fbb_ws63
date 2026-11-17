"""Synthetic scoped BODY records, not hardware/air/cipher evidence."""
import copy
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

from body_transport_evidence import (capture_profile,decode_body,formal_observation,board_observation,analyze_capture,_pattern)
from pcm_profile import campaign_profile,expected_wire
from test_pcm_envelope_evidence import fixture as tx_fixture
from test_pcm_rx_envelope_evidence import fixture as rx_fixture
from test_secure_pcm_evidence import child_trace


def build(node):
    return dict(node=node,pcm_body_transport_version=1,pcm_body_observation_version=1,
        pcm_tx_envelope_version=1,pcm_rx_envelope_version=1,pcm_period_us=10000,pcm_sdu_bytes=320,
        pcm_duration_ms=1000,pcm_duration_explicit=True,pcm_20ms_experiment=False,pcm_pool_capacity_bytes=640,pcm_session_audit=True,
        pcm_startup='ready-gate',parent_timeout_ms=5000,iob_open_lead_events=20,pcm_receive_cache_ms=60,
        service_channel_audit=True,service_db_audit=True,service_properties_audit=True,service_config_audit=True,
        pcm_secure_experiment=True,parent_fresh_pair_experiment=True,pcm_layout_capture_experiment=True)


def fixture(node=1):
    body=lambda origin:b'\x00\x0a\x00'+_pattern(origin,0)
    tx=tx_fixture(node).split(b'[AUDIOPCM] PCM_LAYOUT_SCOPE ')[0]
    tx=tx.replace(b'length=320',b'length=323').replace(b'stride=330',b'stride=1532').replace(b'capacity=326',b'capacity=1528')
    tx=tx.replace(b'role=0',f'role={node-1}'.encode())
    def tx_chunk(m):
        kind=int(m[1]);blob=bytearray.fromhex(m[3].decode())
        if kind in (2,5):blob[24:26]=(327).to_bytes(2,'little')
        if kind in (3,6):blob=body(node)[:8]+body(node)[-8:]
        return f'[AUDIOPCM] TX_ENVELOPE_DATA kind={kind} offset={m[2].decode()} hex={bytes(blob).hex()} irq=0'.encode()
    tx=re.sub(rb'\[AUDIOPCM\] TX_ENVELOPE_DATA kind=(\d+) offset=(\d+) hex=([0-9a-f]+) irq=0',tx_chunk,tx)
    rx=rx_fixture(node).split(b'[AUDIOPCM] PCM_LAYOUT_SCOPE ')[0].replace(b'length=320 raw=324',b'length=323 raw=327')
    def rx_chunk(m):
        blob=bytearray.fromhex(m[2].decode());blob[26:28]=(327<<5).to_bytes(2,'little')
        return b'[AUDIOPCM] RX_ENVELOPE_DATA kind=0 offset=0 hex='+bytes(blob).hex().encode()+b' irq=0'
    rx=re.sub(rb'\[AUDIOPCM\] RX_ENVELOPE_DATA kind=0 offset=(0) hex=([0-9a-f]+) irq=0',rx_chunk,rx)
    raw=tx+rx+b'[AUDIOPCM] PCM_LAYOUT_SCOPE version=1 capacity=2 per_boot=1 tx=1 rx=1 irq=0\n'
    for kind in (0,1):
        raw+=f'[AUDIOPCM] PCM_LAYOUT kind={kind} generation=1 ticket=1 epoch=1 handle=3 index=0 offset={516 if kind==0 else 512} pd_offset={516 if kind==0 else 2} raw=327 length=323 extent=331 status=32768 control=0 event=14 counter=14 irq=0\n'.encode()
        blob=body(node if kind==0 else 3-node)+b'\xa5'*8
        for i in range(0,len(blob),32):raw+=f'[AUDIOPCM] PCM_LAYOUT_DATA kind={kind} offset={i} hex={blob[i:i+32].hex()} irq=0\n'.encode()
    raw+=child_trace(node-1).replace(b'generation=7',b'generation=1').replace(b'epoch=2',b'epoch=1').replace(b'iob=1',b'iob=3')
    raw+=(f'[AUDIOCTRL] BODY_TRANSPORT version=1 parent=1 epoch=1 role={node-1} business=320 body=323 mic=4 native=opaque source=software-body-only RF_unique_head=unknown timing=local irq=0\n'
          f'[AUDIOCTRL] SERVICE_CHANNEL_READY generation=1 epoch=1 role={node-1} handle=3 associated=3 tx=1 rx=1 observed_generation=1 status=32768 irq=0 wire={expected_wire(48820,logical_id=3).hex()} map=ffffffffffffffffff0f\n'
          '[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=1 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 term_queued=1 term_ack=1 term_rx=0 term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0\n'
          '[AUDIOCTRL] PCM_CONFIG_CLOSE generation=1 active=0 ap1=0 ap2=0 irq=0\n'
          f'[AUDIOPCM] END node={node} fault=0 submitted=100 skipped=0 rejected=0 received=100 bad=0 duplicate=0 sent=0 tx_error=100 consumed=100 zero=0 irq=0\n'
          '[AUDIOPCM] STATS rx_bytes=32000 tx_used=0 rx_used=0 credits=2 verified=0 unverified=100\n'
          '[AUDIOPCM] RX_PERIODIC_TOTAL epochs=1 active=0 accepted=100 delivered=100 duplicates=0 stale=0 invalid=0 expired=0 overflow=0 cancelled=0 high=7 used=0 irq=0\n'
          '[AUDIOPCM] SOURCE_RUN version=1 parent=1 generation=1 generated=100 first_index=0 last_index=99 first_us=1000 last_us=991000 stop_observed_us=1001000 stop_kind=1 clock_errors=0 scope=last-source-stream-actual-completion irq=0\n').encode()
    import zlib
    for op,state,gen in ((0,1,1),(1,2,1),(2,3,1),(3,4,1),(4,3,2),(5,0,3)):
        raw+=f'[AUDIOPCM] EVENT type=0 op={op} result=0 state={state} sync=0 generation={gen} irq=0\n'.encode()
    for frame in range(4):raw+=f'[AUDIOPCM] SAMPLE seq={14+frame} frame={frame} bytes=320 crc={zlib.crc32(_pattern(3-node,frame)):08x} quality=0 capture_us={2000+frame*10000} generation=1 irq=0\n'.encode()
    raw+=b'[AUDIOPCM] TX_LEDGER generation=1 valid=1 submitted=100 programmed=100 returned=100 cancelled=0 expired=0 security=0 collected=100 free=2 queued=0 inflight=0 done=0 raw00=100 raw80=0 raw08=0 raw88=0 last8=0 last10=0 irq=0\n'
    for stage in range(3):raw+=f'[AUDIOPCM] TX_DELAY generation=1 stage={stage} samples=100 invalid=0 sum_us=100 max_us=1 scope=local-tcxo irq=0\n'.encode()
    return raw


class BodyCaptureEvidence(unittest.TestCase):
    def test_explicit_capture_does_not_relax_ordinary_profile(self):
        builds={'a':build(1),'b':build(2)}
        self.assertEqual(capture_profile(builds),(10000,320,False))
        with self.assertRaises(ValueError):campaign_profile(builds)
        for key,value in (('pcm_body_observation_version',0),('pcm_body_transport_version',True),
            ('pcm_sdu_bytes',640),('pcm_period_us',5000),('pcm_secure_experiment',False),
            ('pcm_layout_capture_experiment',False),('pcm_tx_envelope_version',0),('pcm_rx_envelope_version',0),
            ('pcm_recovery_experiment',True),('node',True)):
            bad=copy.deepcopy(builds);bad['b'][key]=value
            with self.assertRaises(ValueError):capture_profile(bad)
        for v in (1,True,None,'1'):
            with self.assertRaises(ValueError):campaign_profile({'a':{'pcm_body_observation_version':v},'b':{}})
    def test_bad_capture_scope_rejected_before_session_or_output(self):
        import contextlib,io,hashlib,sys
        import control_campaign as c
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            paths=[]
            for node in (1,2):
                folder=root/str(node);folder.mkdir();image=b'no-device-fixture';(folder/'ws63-audio-sign.bin').write_bytes(image)
                meta=dict(build(node),control_node=node,pcm_body_observation_version=0,
                    files={'ws63-audio-sign.bin':{'sha256':hashlib.sha256(image).hexdigest()}})
                (folder/'manifest.json').write_text(json.dumps(meta));paths.append(str(folder))
            args=['control_campaign','not-created','--node1-build',paths[0],'--node2-build',paths[1],'--body-transport-capture']
            with patch.object(sys,'argv',args),patch.object(c,'ROOT',root),patch.object(c,'Session') as session,contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as e:c.main()
            self.assertEqual(e.exception.code,2);session.assert_not_called();self.assertFalse((root/'artifacts').exists())
    def test_selected_profile_survives_real_capture_metadata_copy_before_io(self):
        import contextlib,io,hashlib,sys
        import control_campaign as c
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);paths=[]
            for node in (1,2):
                folder=root/str(node);folder.mkdir();image=b'fixture';(folder/'ws63-audio-sign.bin').write_bytes(image)
                (folder/'manifest.json').write_text(json.dumps(dict(build(node),control_node=node,
                    files={'ws63-audio-sign.bin':{'sha256':hashlib.sha256(image).hexdigest()}})));paths.append(str(folder))
            args=['control_campaign','model-only','--node1-build',paths[0],'--node2-build',paths[1],'--body-transport-capture']
            with patch.object(sys,'argv',args),patch.object(c,'ROOT',root),patch.object(c,'Session',side_effect=RuntimeError('MODEL: stop before device IO')) as session, \
                 patch.object(c,'analyze',return_value={'pass':False}),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(c.main(),1)
            session.assert_called_once();manifest=json.loads((root/'artifacts/ws63-audio/model-only/campaign.json').read_text())
            self.assertEqual(manifest['body_transport_capture_version'],1)
            self.assertEqual(capture_profile(manifest['expected_boards']),(10000,320,False))
    def test_every_body_byte_and_each_header_field_is_independently_checked(self):
        for node in (1,2):
            raw=b'\x00\x0a\x00'+_pattern(node,99);self.assertEqual(decode_body(raw,node)['frame'],99)
            for i in range(len(raw)):
                bad=bytearray(raw);bad[i]^=1
                with self.assertRaises(ValueError):decode_body(bytes(bad),node)
            for bad in (raw[:-1],raw+b'\0',b'\x48\0'+raw[:-2]):
                with self.assertRaises(ValueError):decode_body(bad,node)
    def test_native_body_formal_callback_and_credit_scopes_are_separate(self):
        for node in (1,2):
            r=board_observation(fixture(node),node);self.assertTrue(r['observation_pass'],r['checks'])
            self.assertEqual(r['formal']['source_actual_completion_span_us'],990000)
            self.assertFalse(r['formal']['legacy_pcm_tx_success_gate'])
            self.assertFalse(r['full_acceptance']);self.assertFalse(r['header_owner_proven'])
    def test_truncation_alias_wrong_head_content_scope_generation_and_callback_fail(self):
        raw=fixture()
        for before,after in ((b'business=320 body=323',b'business=320 body=320'),(b'parent=1 epoch=1 role=0',b'parent=2 epoch=1 role=0'),
            (b'first_tx=1',b'first_tx=0'),(b'installed=1',b'installed=0'),(b'overflow=0',b'overflow=1'),
            (b'head_after=64',b'head_after=92'),(b'offset=516 capacity=1528',b'offset=514 capacity=1528'),
            (b'raw=327 length=323',b'raw=326 length=323'),(b'seq=14 frame=0',b'seq=15 frame=0'),
            (b'received=100 bad=0',b'received=100 bad=1'),(b'delivered=100 duplicates',b'delivered=99 duplicates'),
            (b'credits=2',b'credits=1'),(b'collected=100',b'collected=99'),(b'stop_kind=1',b'stop_kind=0')):
            self.assertFalse(board_observation(raw.replace(before,after,1),1)['observation_pass'],before)
        for bad in (b'',raw+raw,raw[:len(raw)//2]):self.assertFalse(board_observation(bad,1)['observation_pass'])
    def test_pair_never_uses_adjacent_packet_or_cross_board_time_subtraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);m=dict(body_transport_capture_version=1,expected_boards={'a':build(1),'b':build(2)})
            (root/'campaign.json').write_text(json.dumps(m))
            for serial,node in (('a',1),('b',2)):(root/(serial+'.uart.bin')).write_bytes(fixture(node))
            def selected(p,*args):return p.read_bytes(),{'has_failure_or_exception':False}
            with patch('body_transport_evidence.campaign_boot_epoch',side_effect=selected):r=analyze_capture(root)
            self.assertTrue(r['transport_content_observed']);self.assertFalse(r['pass']);self.assertFalse(r['standard_RF_proven'])
            # A coherent local first-RX counter differing from the peer's first
            # TX cannot be hand-waved into the same packet.
            bad=fixture(2).replace(b'counter=14',b'counter=15')
            (root/'b.uart.bin').write_bytes(bad)
            with patch('body_transport_evidence.campaign_boot_epoch',side_effect=selected):r=analyze_capture(root)
            self.assertFalse(r['transport_content_observed'])
            self.assertFalse(r['directions'][0]['same_first_packet_witness'])


if __name__=='__main__':unittest.main()
