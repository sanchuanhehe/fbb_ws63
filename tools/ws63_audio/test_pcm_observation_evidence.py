import unittest
from pcm_observation_evidence import observation_checks, tx_raw_observation, connection_notification_observation, native_counter_observation
from lifecycle_evidence import pcm_pdu_digest


def trace(missing=(),extra_pd=0):
    mask=(1<<80)-1
    for n in missing:mask&=~(1<<(n-1))
    count=80-len(missing)
    digest=pcm_pdu_digest(1,[n for n in range(1,81) if n not in missing]).decode()
    lines=[f'PCM_PDU_RESULT sent=80 native_done=0 expired=80 cancelled=0 rx={count} bytes={count*320} irq=0',
           f'PCM_PDU_DIGEST peer_role=1 fnv1a={digest} bytes={count*320} irq=0 scope=task-callback-bytes',
           'PCM_SDU_RESULT accepted=80',
           f'PCM_CALLBACK_SET frames=80 seen={mask:020x} missing={len(missing)} irq=0 scope=validated-task-callback-pattern']
    for stage,owned in enumerate((0,2,2,0)):
        pd=10-owned+(extra_pd if stage>=2 else 0)
        lines.append(f'PCM_TX_POOL stage={stage} txpd={pd} buffers={6-owned} owned_txpd={owned} owned_buffers={owned} free={owned} queued=0 inflight=0 completed=0 irq=0 scope=global-and-local-not-ACB-attribution')
    lines.append('PCM_PDU_VERDICT result=0')
    return ('\n'.join(lines)+'\n').encode()


class Observations(unittest.TestCase):
    def test_full_and_missing_set(self):
        checks,row=observation_checks(trace(),True);self.assertTrue(all(checks.values()),checks)
        self.assertEqual(row['global_plus_local_txpd'],[10]*4)
        checks,row=observation_checks(trace((17,32,65,80)),True)
        self.assertTrue(checks['pcm_callback_set_count']);self.assertFalse(checks['pcm_callback_set_complete'])
        self.assertTrue(checks['pcm_callback_set_digest'])
        self.assertEqual(row['missing_sequences'],[17,32,65,80])

    def test_external_change_is_not_local_leak_proof(self):
        checks,row=observation_checks(trace(extra_pd=1),True)
        self.assertTrue(checks['pcm_local_reservations'])
        self.assertEqual(row['global_plus_local_txpd'],[10,10,11,11])
        self.assertIn('unproven',row['other_owner_attribution'])

    def test_missing_duplicate_context_and_counts(self):
        good=trace()
        for bad in (b'',good+good,good.replace(b'irq=0',b'irq=1'),
                    good.replace(b'missing=0',b'missing=4'),good.replace(b'rx=80',b'rx=79'),
                    good.replace(b'owned_txpd=2',b'owned_txpd=1',1),
                    good.replace(b'stage=2',b'stage=3'),good.replace(b'PCM_PDU_VERDICT',b'NO_VERDICT')):
            self.assertFalse(all(observation_checks(bad,True)[0].values()))
        self.assertFalse(all(observation_checks(good,False)[0].values()))
        self.assertTrue(all(observation_checks(b'',False)[0].values()))
        # Same frame count with a different claimed missing frame must fail
        # the independent digest over the received set, not silently agree.
        bad=trace((80,)).replace(b'seen=7fffffffffffffffffff',b'seen=bfffffffffffffffffff')
        self.assertFalse(observation_checks(bad,True)[0]['pcm_callback_set_digest'])


class TxRaw(unittest.TestCase):
    def test_bit13_integrity_is_not_semantics(self):
        raw=(b'[AUDIOPCM] TX_RAW_SCOPE generation=1 returned=4 overflow=0 irq=0\n'
             b'[AUDIOPCM] TX_RAW_SOURCE slot=0 pc=1234 context=0 samples=4 b13_00=1 b13_01=1 b13_10=1 b13_11=1 or8=8320 or10=128 irq=0\n')
        result=tx_raw_observation(raw)
        self.assertTrue(result['pass'],result)
        self.assertEqual(result['programmed_bit13_set'],2)
        self.assertEqual(result['retired_bit13_set'],2)
        self.assertIn('UNCONFIRMED',result['scope'])
        for bad in (b'',raw+raw,raw.replace(b'irq=0',b'irq=1'),
                    raw.replace(b'overflow=0',b'overflow=1'),raw.replace(b'returned=4',b'returned=5'),
                    raw.replace(b'samples=4',b'samples=3'),raw.replace(b'or8=8320',b'or8=128'),
                    raw.replace(b'context=0',b'context=4'),raw.replace(b'slot=0',b'slot=4')):
            self.assertFalse(tx_raw_observation(bad)['pass'],bad)


class ConnectionNotification(unittest.TestCase):
    def test_native_drain_is_not_recovery(self):
        raw=(b'[AUDIOCTRL] READY node=1 client=1 server=1 host_tid=15\n'
             b'[AUDIOCTRL] CONNECTION_CONTEXT producer_tid=9 generation=1 queued_error=0 irq=0\n'
             b'[AUDIOCTRL] CONNECTION id=0 state=2 reason=0 irq=0\n'
             b'[AUDIOCTRL] CONNECTION_CONTEXT producer_tid=9 generation=1 queued_error=0 irq=0\n'
             b'[AUDIOCTRL] CONNECTION_RETIRED submitted=2 completed=2 rejected=0 pending=0 high=1 faults=0 producer=15 consumer=9 scope=connection-state-only irq=0\n')
        self.assertTrue(connection_notification_observation(raw)['pass'])
        for bad in (b'',raw+raw,raw.replace(b'completed=2',b'completed=1'),
                    raw.replace(b'pending=0',b'pending=1'),raw.replace(b'faults=0',b'faults=1'),
                    raw.replace(b'producer=15',b'producer=6'),raw.replace(b'consumer=9',b'consumer=15'),
                    raw.replace(b'state=2',b'state=1'),raw.replace(b'irq=0',b'irq=1')):
            self.assertFalse(connection_notification_observation(bad)['pass'],bad)


class NativeCounter(unittest.TestCase):
    def test_two_wraps_and_bad_ledgers(self):
        raw=b'[AUDIOPCM] NATIVE_COUNTER result=0 generation=1 starts=139859 cancels=141 wraps=2 high=2 low=8928 fault=0 irq=0\n'
        self.assertTrue(native_counter_observation(raw)['pass'])
        for bad in (b'',raw+raw,raw.replace(b'irq=0',b'irq=1'),
                    raw.replace(b'fault=0',b'fault=-3'),raw.replace(b'result=0',b'result=-1'),
                    raw.replace(b'low=8928',b'low=8927'),raw.replace(b'high=2',b'high=0'),
                    raw.replace(b'wraps=2',b'wraps=1'),raw.replace(b'cancels=141',b'cancels=-1'),
                    raw.replace(b'generation=1',b'generation=0')):
            self.assertFalse(native_counter_observation(bad)['pass'],bad)


if __name__=='__main__':unittest.main()
