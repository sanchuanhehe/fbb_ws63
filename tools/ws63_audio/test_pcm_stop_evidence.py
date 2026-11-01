import unittest
from pcm_session_evidence import application_stop_checks
SERVICE={'local_method':17,'peer_method':17}


def trace(node=1,stop_node=1):
    lines=['[AUDIOPCM] BOOT restart=0','[AUDIOCTRL] BOOT node=1']
    for op,state in enumerate((1,2,3,4)):
        lines.append(f'[AUDIOPCM] EVENT type=0 op={op} result=0 state={state} sync=0 generation=1 irq=0')
    if node==stop_node:
        lines += ['[AUDIOPCM] APP_STOP_REQUEST result=0 received=40 tid=15 irq=0',
                  '[AUDIOCTRL] APPLICATION_STOP generation=1 result=0 path=protocol irq=0',
                  '[AUDIOCTRL] RECOVERY_CANCEL generation=1 irq=0']
        lines += ['[AUDIOCTRL] SERVICE_LOCAL opcode=4 error=0 request=04020102 response=040201000200 irq=0',
                  '[AUDIOCTRL] SERVICE_REMOTE_CALL opcode=4 handle=17 value=04020102 irq=0',
                  '[AUDIOCTRL] SERVICE_REMOTE_REPLY opcode=4 handle=17 value=040201000200 irq=0']
    else:
        lines += ['[AUDIOCTRL] SERVICE_MEDIA_REQUEST handle=17 epoch=3 error=0 value=04020102 irq=0',
                  '[AUDIOCTRL] SERVICE_MEDIA_REPLY epoch=3 error=0 value=040201000200 irq=0']
    lines += ['[AUDIOPCM] EVENT type=0 op=4 result=0 state=3 sync=0 generation=2 irq=0',
              '[AUDIOPCM] EVENT type=0 op=5 result=0 state=0 sync=0 generation=3 irq=0']
    if node==stop_node:
        lines.append('[AUDIOPCM] APP_STOP_RESULT started_us=1000000 finished_us=1100000 submitted_at_request=40 submitted_final=40 state=0 fault=0 irq=0')
    lines += [f'[AUDIOPCM] END node={node} fault=0 received=40 bad=0 duplicate=0 irq=0',
              '[AUDIOPCM] STATS tx_used=0 rx_used=0 credits=2',
              '[AUDIOPCM] TX_LEDGER generation=1 valid=1 submitted=1 programmed=1 returned=1 cancelled=0 expired=0 security=0 collected=1 free=2 queued=0 inflight=0 done=0 raw00=0 raw80=1 raw08=0 raw88=0 last8=0 last10=128 irq=0']
    for stage in range(3):
        lines.append(f'[AUDIOPCM] TX_DELAY generation=1 stage={stage} samples=1 invalid=0 sum_us=1 max_us=1 scope=local-tcxo irq=0')
    lines += ['[AUDIOCTRL] CONNECTION id=1 state=2 reason=0 irq=0','[AUDIOCTRL] END bound=1']
    return ('\n'.join(lines)+'\n').encode()


class StopEvidence(unittest.TestCase):
    def test_explicit_preinit_probe_requires_rejection_before_control_init(self):
        for node in (1,2):
            raw=trace(node,node)
            marker=f'[AUDIOCTRL] STOP_PREINIT result=-3 node={node} tid=16 irq=0\n'.encode()
            good=raw.replace(b'[AUDIOCTRL] BOOT ',marker+b'[AUDIOCTRL] BOOT ')
            self.assertTrue(application_stop_checks(good,node,node,SERVICE,True)['pass'])
            for bad in (raw,good.replace(b'result=-3',b'result=0'),good.replace(marker,marker+marker),raw+marker):
                self.assertFalse(application_stop_checks(bad,node,node,SERVICE,True)['pass'])
            self.assertTrue(application_stop_checks(trace(3-node,node),3-node,node,SERVICE,True)['pass'])
    def test_both_initiators_and_peers(self):
        for stop in (1,2):
            for node in (1,2):
                result=application_stop_checks(trace(node,stop),node,stop,SERVICE)
                self.assertTrue(result['pass'],result)
                self.assertFalse(result['full_acceptance'])
                if node==stop:self.assertEqual(result['metrics']['request_to_local_release_us'],100000)
                else:self.assertFalse(result['metrics'])

    def test_missing_duplicate_fault_order_and_retained_resources_fail(self):
        raw=trace()
        variants=[b'',raw+raw,raw.replace(b'credits=2',b'credits=1'),
                  raw.replace(b'returned=1',b'returned=0'),raw.replace(b'submitted_final=40',b'submitted_final=41'),
                  raw.replace(b'finished_us=1100000',b'finished_us=3100000'),
                  raw.replace(b'finished_us=1100000',b'finished_us=3000000'),
                  raw.replace(b'finished_us=1100000',b'finished_us=900000'),
                  raw.replace(b'received=40 tid=15',b'received=40 tid=9'),
                  raw.replace(b'op=5 result=0',b'op=5 result=-8'),
                  raw.replace(b'op=4 result=0 state=3',b'op=4 result=0 state=4'),
                  raw.replace(b'generation=3',b'generation=1'),
                  raw.replace(b'[AUDIOCTRL] END',b'[AUDIOCTRL] MISSING'),
                  raw+b'[AUDIOCTRL] RECOVERY_BEGIN generation=2\n',
                  raw.replace(b'irq=0',b'irq=1')]
        variants += [raw.replace(b'value=04020102',b'value=04020103'),raw.replace(b'handle=17',b'handle=18'),
                     raw.replace(b'040201000200',b'040201010200')]
        for bad in variants:self.assertFalse(application_stop_checks(bad,1,1,SERVICE)['pass'],bad)
        self.assertFalse(application_stop_checks(raw,2,1,SERVICE)['pass'])
        self.assertFalse(application_stop_checks(trace(2,1),2,2,SERVICE)['pass'])
        peer=trace(2,1)
        for bad in (peer.replace(b'epoch=3 error=0 value=040201000200',b'epoch=4 error=0 value=040201000200'),
                    peer.replace(b'handle=17',b'handle=18'),peer.replace(b'error=0',b'error=1')):
            self.assertFalse(application_stop_checks(bad,2,1,SERVICE)['pass'],bad)


if __name__=='__main__':unittest.main()
