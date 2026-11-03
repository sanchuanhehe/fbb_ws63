import unittest
from phy_evidence import field_observation
from pcm_profile import expected_wire
from syncword_reference import encode
from test_secure_pcm_evidence import child_trace


def fixture(role):
    word=encode(3,1)
    values=dict(result=0,generation=7,profile=1,checks=600,mismatches=0,
                format_tx=2,format_rx=2,bw_tx=4,bw_rx=4,sed92=0x6404,sed126=0x3b,sed154=0x4100,sed168=0x800,
                **{'sync'+str(i):(word>>(16*i))&65535 for i in range(4)},irq=0)
    line=b'[AUDIOPCM] PHY_OBSERVE '+' '.join(f'{k}={v}' for k,v in values.items()).encode()+b'\n'
    wire=expected_wire(10000,psk4m=True,logical_id=3).hex()
    ready=f'[AUDIOCTRL] SERVICE_CHANNEL_READY generation=7 epoch=2 role={role} handle=1 associated=3 tx=1 rx=1 observed_generation=7 status=32768 irq=0 wire={wire} map=ffffffffffffffffff0f\n'.encode()
    return child_trace(role)+line+ready,line,ready


class PhyEvidence(unittest.TestCase):
    def test_exact_requested_installed_and_retired_both_roles(self):
        for role in (0,1):
            raw,_,_=fixture(role);r=field_observation(raw,role)
            self.assertTrue(r['register_observation_pass'],r)
            self.assertFalse(r['full_acceptance'])
            self.assertFalse(field_observation(raw,1-role)['register_observation_pass'])

    def test_rejects_corrupt_fields_epochs_context_missing_and_duplicates(self):
        raw,line,ready=fixture(0)
        for a,b in ((b'profile=1',b'profile=0'),(b'checks=600',b'checks=2'),
                    (b'mismatches=0',b'mismatches=1'),(b'sed92=25604',b'sed92=1028'),
                    (b'sed126=59',b'sed126=55'),(b'sed154=16640',b'sed154=256'),
                    (b'sed168=2048',b'sed168=0'),(b'format_tx=2',b'format_tx=0'),
                    (b'bw_tx=4',b'bw_tx=2'),(b'irq=0',b'irq=1'),
                    (b'epoch=2',b'epoch=3'),(b'generation=7',b'generation=8')):
            damaged=raw.replace(line,line.replace(a,b)) if a in line else raw.replace(ready,ready.replace(a,b))
            self.assertNotEqual(damaged,raw,(a,b))
            self.assertFalse(field_observation(damaged,0)['register_observation_pass'],(a,b))
        for damaged in (raw+line,raw+ready,raw.replace(line,b''),raw.replace(ready,b''),
                        raw.replace(b'id=3',b'id=0')):
            self.assertFalse(field_observation(damaged,0)['register_observation_pass'])

    def test_legacy_wire_cannot_pass_the_explicit_candidate(self):
        raw,_,ready=fixture(0)
        old=ready.replace(expected_wire(10000,psk4m=True,logical_id=3).hex().encode(),expected_wire(10000,logical_id=3).hex().encode())
        self.assertFalse(field_observation(raw.replace(ready,old),0)['register_observation_pass'])
        with self.assertRaises(ValueError):expected_wire(1,20000,psk4m=True)
        with self.assertRaises(ValueError):expected_wire(1,psk4m=1)

if __name__=='__main__':unittest.main()
