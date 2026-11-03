import unittest
from secure_pcm_evidence import wrong_key_observation, wrong_key_fault_exit_observation


def trace(role,target):
    return (f'[AUDIOPCM] PCM_KEY_FAULT_SCOPE target_role={target} installs={int(role==target)} child_only=1 experiment=1 irq=0\n'
            '[AUDIOCTRL] PARENT_AUTH_CONFIRMED auth=1 encrypted=1 protection=3840\n'
            '[AUDIOPCM] END node=1 submitted=30 received=0 bad=0 duplicate=0 consumed=0 zero=27 irq=0\n'
            '[AUDIOPCM] TX_LEDGER valid=1 submitted=30 programmed=30 returned=30 cancelled=0 expired=0 collected=30 free=2 queued=0 inflight=0 done=0 irq=0\n'
            '[AUDIOPCM] RX_NATIVE descriptors=40 errors=30 queued=0 delivered=0 released=0 used=0 overflow=0 invalid=0 stale=0 error_or=16\n'
            '[AUDIOCTRL] SERVICE_CHANNEL_RETIRED native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 rx_used=0 txpd=0 buffers=0 term_failed=0 term_ack=1 term_rx=0 irq=0\n'
            '[AUDIOCTRL] PARENT_MATERIAL_RETIRED cleared=1 fault=0 irq=0\n').encode()


class WrongKeyEvidence(unittest.TestCase):
    def test_both_roles_and_targets_are_narrow_observations(self):
        for role in (0,1):
            for target in (0,1):
                r=wrong_key_observation(trace(role,target),role,target)
                self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
                self.assertEqual(r['records']['end']['zero'],27)

    def test_no_delivery_alone_never_proves_rejection(self):
        raw=trace(0,0)
        for old,new in ((b'programmed=30',b'programmed=0'),(b'errors=30',b'errors=0'),
                        (b'installs=1',b'installs=0'),(b'error_or=16',b'error_or=0'),
                        (b'auth=1',b'auth=0'),(b'received=0',b'received=1'),
                        (b'bad=0',b'bad=1'),(b'delivered=0',b'delivered=1'),
                        (b'collected=30',b'collected=29'),(b'cleared=1',b'cleared=0'),
                        (b'overflow=0',b'overflow=1'),(b'returned=30',b'returned=29'),
                        (b'buffers=0',b'buffers=1'),(b'child_only=1',b'child_only=0')):
            with self.subTest(old=old):self.assertFalse(wrong_key_observation(raw.replace(old,new),0,0)['observation_pass'])

    def test_missing_duplicate_malformed_or_wrong_role(self):
        raw=trace(0,0)
        for line in raw.splitlines(keepends=True):
            for bad in (raw.replace(line,b''),raw+line):
                self.assertFalse(wrong_key_observation(bad,0,0)['observation_pass'])
        for bad in (b'',raw.replace(b'errors=30',b'errors=bad'),raw.replace(b'installs=1',b'installs=1 installs=1')):
            self.assertFalse(wrong_key_observation(bad,0,0)['observation_pass'])
        self.assertFalse(wrong_key_observation(raw,1,0)['observation_pass'])
        for role in (True,2,None):
            with self.assertRaises(ValueError):wrong_key_observation(raw,role,0)


def fault_trace(role=0,target=0):
    raw=trace(role,target).replace(b'PARENT_AUTH_CONFIRMED ',b'PARENT_AUTH_CONFIRMED generation=7 ')
    raw=raw.replace(b'END node=1 ',f'END node={role+1} fault=-8 '.encode())
    raw=raw.replace(b'TX_LEDGER ',b'TX_LEDGER generation=7 ')
    raw=raw.replace(b'PARENT_MATERIAL_RETIRED cleared=1 fault=0',b'PARENT_MATERIAL_RETIRED generation=7 cleared=1 fault=-9')
    raw=b'\n'.join(line for line in raw.splitlines() if b'SERVICE_CHANNEL_RETIRED ' not in line)+b'\n'
    return raw+(
        b'[AUDIOCTRL] SERVICE_CHANNEL_FAULT_RETIRED generation=7 epoch=2 fault=-8 native_fault=-9 owner_fault=0 state=6 native_retired=1 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 rx_used=0 txpd=0 buffers=0 tx_queued=0 tx_inflight=0 tx_done=0 parent_alive=0 irq=0\n'
        b'[AUDIOCTRL] FAULT_CONTROL_RETIRED generation=7 state=faulted irq=0\n'
        b'[AUDIOPCM] REARM_POOLS parent=7 tx_used=0 rx_used=0 credits=2 native_rx=0 txpd=0 buffers=0 queued=0 inflight=0 completed=0 irq=0\n'
        b'[AUDIOPCM] REARM_RETIRED session=1 parent=7 fault=-8 tx_used=0 rx_used=0 credits=2 core_generation=2 state=parked irq=0\n')


class FaultExitEvidence(unittest.TestCase):
    def test_separate_contract_preserves_normal_failure(self):
        for role in (0,1):
            for target in (0,1):
                raw=fault_trace(role,target);r=wrong_key_fault_exit_observation(raw,role,target)
                self.assertTrue(r['observation_pass']);self.assertFalse(r['full_acceptance'])
                self.assertFalse(r['normal_exit_observation_pass'])
                self.assertFalse(wrong_key_observation(raw,role,target)['observation_pass'])

    def test_retained_resources_parent_generation_and_faults(self):
        raw=fault_trace()
        for old,new in ((b'txpd=0',b'txpd=1'),(b'buffers=0',b'buffers=1'),
                        (b'tx_done=0',b'tx_done=1'),(b'rx_used=0',b'rx_used=1'),
                        (b'parent_alive=0',b'parent_alive=1'),(b'native_retired=1',b'native_retired=0'),
                        (b'state=6',b'state=5'),(b'parent=7',b'parent=8'),
                        (b'fault=-8',b'fault=bad'),(b'cleared=1',b'cleared=0'),
                        (b'core_generation=2',b'core_generation=1'),(b'state=parked',b'state=running'),
                        (b'errors=30',b'errors=0'),(b'programmed=30',b'programmed=0')):
            with self.subTest(old=old):self.assertFalse(wrong_key_fault_exit_observation(raw.replace(old,new),0,0)['observation_pass'])

    def test_missing_duplicates_and_order(self):
        raw=fault_trace()
        for line in raw.splitlines(keepends=True):
            for bad in (raw.replace(line,b''),raw+line):
                self.assertFalse(wrong_key_fault_exit_observation(bad,0,0)['observation_pass'])
        lines=raw.splitlines(keepends=True)
        lines[-1],lines[-2]=lines[-2],lines[-1]
        self.assertFalse(wrong_key_fault_exit_observation(b''.join(lines),0,0)['observation_pass'])


if __name__=='__main__':unittest.main()
