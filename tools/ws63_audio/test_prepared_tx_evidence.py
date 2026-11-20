"""Prepared-source preference contract and admission; no device access."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from prepared_tx_evidence import observation
from test_controller_clock_evidence import row
from test_rx_controller_clock import candidate
from pcm_profile import periodic_body_profile,periodic_body_capture_profile


def fixture():
    raw=row('PREPARED_TX_ORDER',version=1,parent=1,checks=10,preferred=5,gated=3,receive_urgent=1,sink_urgent=1,unknown=0,clock_invalid=0,
        saturated=0,samples=4,capacity=4,omitted=1,lead_us=2250,scope='endpoint-lifetime-order-hint',irq=0)
    for n in range(4):raw+=row('PREPARED_TX_POINT',version=1,slot=n,parent=1,generation=1,ticket=n+1,now_us=1000,receive_us=4000,sink_us=0,irq=0)
    return raw


class PreparedTx(unittest.TestCase):
    def test_bounded_prefix_is_not_transmission_or_physical_proof(self):
        p=observation(fixture(),1,1);self.assertTrue(p['observation_pass'],p);self.assertFalse(p['full_acceptance']);self.assertFalse(p['whole_IRQ_bound'])
        self.assertTrue(observation(b'',1,0)['observation_pass']);self.assertFalse(observation(fixture(),1,0)['observation_pass'])

    def test_missing_duplicate_wrong_owner_near_or_undeclared_records_fail(self):
        raw=fixture()
        for a,b in [(b'parent=1',b'parent=2'),(b'checks=10',b'checks=11'),(b'receive_us=4000',b'receive_us=3250'),
            (b'lead_us=2250',b'lead_us=2000'),(b'capacity=4',b'capacity=8'),(b'irq=0',b'irq=1'),(b'saturated=0',b'saturated=1'),
            (b'preferred=5',b'preferred=0'),(b'PREPARED_TX_POINT',b'MISSING')]:
            with self.subTest(a=a):self.assertFalse(observation(raw.replace(a,b),1,1)['observation_pass'])
        self.assertFalse(observation(raw+raw,1,1)['observation_pass'])
        with self.assertRaises(ValueError):observation(raw,1,True)

    def test_profile_pairing_and_cli(self):
        a=dict(candidate(1),pcm_prepared_tx_first_version=1);b=dict(candidate(2),pcm_prepared_tx_first_version=1)
        self.assertEqual(periodic_body_profile(a)['prepared_tx_first_version'],1)
        periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(b,node=2)})
        for k,v in [('pcm_prepared_tx_first_version',True),('pcm_rx_controller_clock_version',0),('pcm_relay_source_version',0),
            ('pcm_body_due_first_version',1),('pcm_host_continuation_version',1)]:
            with self.subTest(k=k),self.assertRaises(ValueError):periodic_body_profile(dict(a,**{k:v}))
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':dict(a,node=1),'23121305':dict(candidate(2),node=2)})
        import build_audio
        flags=json.loads((Path(__file__).parent/'configs/pcm-rx-controller-clock.json').read_text())['arguments_B']
        class Reached(Exception):pass
        with tempfile.TemporaryDirectory() as root,patch.object(build_audio,'ROOT',Path(root)),patch.object(build_audio,'audit_pcm_host_stack_inputs',side_effect=Reached),patch.object(sys,'argv',['build','candidate','--control-node','1',*flags,'--pcm-prepared-tx-first']):
            with self.assertRaises(Reached):build_audio.main()
        for bad in (['--pcm-prepared-tx-first'],flags+['--pcm-prepared-tx-first','--pcm-body-due-first']):
            with patch.object(sys,'argv',['build','bad',*bad]),contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):build_audio.main()


if __name__=='__main__':unittest.main()
