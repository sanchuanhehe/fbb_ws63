#!/usr/bin/env python3
"""Synthetic counterexamples for configured channel evidence; no device access."""
import unittest
import re
from service_config_evidence import vectors
from service_channel_evidence import channel_checks, channel_pair_matches
from analyze_control import iob_reject_payload


def trace(node):
    role=node-1;initiator=node==1
    requests=[vectors(3,1,1)[0],bytes((2,2,1,2)),bytes((5,2,1,1,2,1))]
    replies=[bytes((op,2,1,0,2,0)) for op in (1,2,5)]
    lines=[f'SERVICE_CHANNEL_BIND generation=1 role={role} irq=0']
    def local(i):
        return f'SERVICE_LOCAL opcode={(1,2,5)[i]} error=0 request={requests[i].hex()} response={replies[i].hex()} irq=0'
    def call(i):
        return [f'SERVICE_REMOTE_CALL opcode={(1,2,5)[i]} handle=33 value={requests[i].hex()} irq=0',
                f'SERVICE_REMOTE_REPLY opcode={(1,2,5)[i]} handle=33 value={replies[i].hex()} irq=0']
    def served(i):
        return f'PCM_CONFIG_SERVE handle=17 error=0 ap1=7 ap2=7 request={requests[i].hex()} response={replies[i].hex()} irq=0'
    lines+=([local(0)]+call(0)+call(1)+[local(1)]) if initiator else [served(0),served(1)]
    lines+=[f'SERVICE_CHANNEL_READY generation=1 epoch=1 role={role} handle=3 associated=3 tx=1 rx=1 observed_generation=1 status=32768 irq=0 wire={iob_reject_payload(10000,True).hex()} map=ffffffffffffffffff0f']
    lines+=call(2) if initiator else [served(2)]
    lines+=[f'SERVICE_CHANNEL_RETIRED generation=1 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 term_queued={int(not initiator)} term_ack={int(not initiator)} term_rx={int(initiator)} term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0']
    if initiator:lines+=[local(2)]
    lines+=[f'SERVICE_EXERCISE_DONE initiator={int(initiator)} irq=0 scope=channel-only-no-PCM',
            'PCM_CONFIG_CLOSE generation=1 active=0 ap1=0 ap2=0 irq=0']
    return ('\n'.join(lines)+'\n').encode()


def deferred_release_trace(data):
    """Synthetic new contract; preserve actual standard request/response bytes."""
    marker=b'[AUDIOCTRL] RELEASE_RESPONSE_CONTRACT generation=1 deferred=1 irq=0\n'
    request=b'SERVICE_MEDIA_REQUEST handle=17 epoch=5 error=0 value=050201010201 irq=0\n'
    response=b'SERVICE_MEDIA_REPLY epoch=5 error=0 value=050201000200 irq=0\n'
    data,count=re.subn(rb'PCM_CONFIG_SERVE [^\n]*request=050201010201 [^\n]*\n',request,data)
    if count:
        data=re.sub(rb'(SERVICE_CHANNEL_RETIRED [^\n]*\n)',lambda m:m[0]+response,data)
    return marker+data


class ConfiguredChannelEvidence(unittest.TestCase):
    def check(self,data,node):
        return channel_checks(data,node,node-1,{'local_method':17,'peer_method':33},{'peer_media':1})
    def test_success_is_only_channel_evidence(self):
        boards={}
        for node in (1,2):
            checks,row=self.check(trace(node),node)
            self.assertTrue(all(checks.values()),checks)
            boards[node]={'node':node,'service_channel':row}
        self.assertTrue(channel_pair_matches(boards))
        boards[2]['service_channel']['map']='feffffffffffffffff0f'
        self.assertFalse(channel_pair_matches(boards))
    def test_missing_failed_or_duplicate_evidence(self):
        for node in (1,2):
            data=trace(node)
            for old,new in ((b'irq=0',b'irq=1'),(b'observed_generation=1',b'observed_generation=0'),
                            (b'fault=0',b'fault=-6'),(b'txpd=0',b'txpd=1'),(b'inflight=0',b'inflight=1'),(b'status=32768',b'status=32769'),
                            (b'020201000200',b'0202010c020c'),(b'050201010201',b'05020102'),
                            (b'SERVICE_EXERCISE_DONE',b'MISSING')):
                self.assertFalse(all(self.check(data.replace(old,new,1),node)[0].values()),(node,old))
            self.assertFalse(all(self.check(data+data,node)[0].values()))
    def test_submitted_termination_is_not_ack(self):
        self.assertFalse(all(self.check(trace(2).replace(b'term_ack=1',b'term_ack=0'),2)[0].values()))
    def test_pair_requires_actual_served_exchange(self):
        rows={n:{'node':n,'service_channel':self.check(trace(n),n)[1]} for n in (1,2)}
        rows[2]['service_channel']['served'][0]='00'
        self.assertFalse(channel_pair_matches(rows))
    def test_deferred_release_contract_and_order(self):
        boards={}
        for node in (1,2):
            checks,row=self.check(deferred_release_trace(trace(node)),node)
            self.assertTrue(all(checks.values()),checks)
            self.assertEqual(row,self.check(trace(node),node)[1])
            boards[node]={'node':node,'service_channel':row}
        self.assertTrue(channel_pair_matches(boards))
        data=deferred_release_trace(trace(2))
        response=b'SERVICE_MEDIA_REPLY epoch=5 error=0 value=050201000200 irq=0\n'
        early=data.replace(response,b'').replace(b'SERVICE_CHANNEL_RETIRED ',response+b'SERVICE_CHANNEL_RETIRED ')
        for damaged in (early,data.replace(response,b''),data.replace(b'REPLY epoch=5',b'REPLY epoch=6'),
                data.replace(b'deferred=1',b'deferred=2'),data.replace(b'CONTRACT generation=1',b'CONTRACT generation=2'),
                data+data.splitlines(keepends=True)[0],data.replace(b'term_ack=1',b'term_ack=0')):
            self.assertFalse(all(self.check(damaged,2)[0].values()))


if __name__=='__main__':unittest.main()
