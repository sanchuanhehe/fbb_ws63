"""Retired PHY evidence counterexamples, no device or RF access."""
import copy
import unittest
from tx_mcs_evidence import observation


class TXMCS(unittest.TestCase):
    def fixture(self):
        m=dict(pcm_tx_mcs_version=1,pcm_body_psk4m_version=1,pcm_secure_experiment=True,
               pcm_body_restart_version=1,pcm_tx_envelope_version=1)
        data=(b'[AUDIOPCM] TX_PHY version=1 generation=7 checked=12 applied=4 faults=0 before=130 after=139 scope=owned-construction-not-RF irq=0\n'
              b'[AUDIOPCM] TX_LEDGER generation=7 programmed=3\n')
        pd=bytearray(28);pd[18]=139
        return data,m,dict(observation_pass=True,captures={'5':pd.hex()})

    def test_raw_descriptor_counters_and_scope_are_independent_gates(self):
        data,m,e=self.fixture();r=observation(data,m,e)
        self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
        for old,new in ((b'faults=0',b'faults=1'),(b'applied=4',b'applied=2'),
                        (b'after=139',b'after=130'),(b'irq=0',b'irq=1'),
                        (b'checked=12',b'checked=0'),(b'before=130',b'before=386')):
            with self.subTest(old=old):self.assertFalse(observation(data.replace(old,new),m,e)['observation_pass'])
        bad=copy.deepcopy(e);pd=bytearray.fromhex(e['captures']['5']);pd[18]=130;bad['captures']['5']=pd.hex()
        self.assertFalse(observation(data,m,bad)['observation_pass'])
        self.assertFalse(observation(data+data.splitlines()[0]+b'\n',m,e)['observation_pass'])

    def test_original_profile_never_inherits_selected_evidence(self):
        data,m,e=self.fixture();m['pcm_tx_mcs_version']=0
        self.assertFalse(observation(data,m,e)['observation_pass'])
        pd=bytearray(28);pd[18]=130;e['captures']['5']=pd.hex()
        data=data.split(b'\n',1)[1]
        self.assertTrue(observation(data,m,e)['observation_pass'])


if __name__=='__main__':unittest.main()
