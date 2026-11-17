"""Isolated build/evidence scope tests, no compiler or device execution."""
import contextlib
import io
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch
import build_audio
from pcm_profile import campaign_profile


class BodyTransportProfile(unittest.TestCase):
    def test_mixed_or_incomplete_builds_rejected_before_artifacts(self):
        base=['--control-node','1','--service-db','--service-properties','--service-config','--service-channel',
              '--pcm-session','--startup-policy','ready-gate','--iob-open-lead-events','20','--parent-timeout-ms','5000',
              '--pcm-duration-ms','1000','--pcm-body-transport']
        bad=[['--pcm-body-transport'],base+['--pcm-restart'],base+['--pcm-service-timing'],
            base+['--pcm-psk4m'],base+['--pcm-secure'],base+['--parent-fresh-pair'],
            base+['--peer-session'],base+['--device-discovery'],base+['--pcm-tx-align4']]
        bad += [base+['--pcm-layout-capture'],base+['--pcm-secure','--parent-fresh-pair','--pcm-tx-envelope'],
                base+['--pcm-secure','--parent-fresh-pair','--pcm-layout-capture','--pcm-tx-envelope']]
        bad += [['--pcm-tx-pressure'],base+['--pcm-tx-pressure'],
                base+['--pcm-tx-pressure','--pcm-secure','--parent-fresh-pair']]
        shorter=base.copy();shorter[shorter.index('--pcm-duration-ms')+1]='3000';bad.append(shorter)
        with tempfile.TemporaryDirectory() as folder,patch.object(build_audio,'ROOT',Path(folder)):
            for flags in bad:
                with patch.object(sys,'argv',['build_audio.py','not-built']+flags),contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as error:build_audio.main()
                self.assertEqual(error.exception.code,2);self.assertFalse((Path(folder)/'artifacts').exists())
    def test_ordinary_campaign_never_infers_body_mode_or_rf_conformance(self):
        for version in (1,True,False,None,'1',2):
            with self.assertRaises(ValueError):campaign_profile({1:{'pcm_body_transport_version':version},2:{}})


if __name__=='__main__':unittest.main()
