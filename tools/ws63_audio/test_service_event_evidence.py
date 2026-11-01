"""Synthetic positive/counterexample tests; never hardware evidence."""
import unittest
from service_event_evidence import event_checks,event_pair_matches
from service_config_evidence import config_checks
from test_service_config_evidence import transcript


def event_transcript():
    lines=transcript().splitlines(keepends=True)
    # Replace the last method release with an actual server-initiated event.
    last_request=b'request=050201010201 response=050201000200'
    removed=0;out=[]
    for line in lines:
        if b'PCM_CONFIG_CALL step=10 ' in line:
            out += [b'PCM_EVENT_TX generation=1 handle=18 code=3 mask=3 ap1=0 ap2=0 irq=0 scope=queued-prechannel-release\n',
                    b'PCM_EVENT_WIRE direction=tx lcid=7 length=10 pdu=0f071200040003020102 irq=0\n',
                    b'PCM_EVENT_WIRE direction=rx lcid=7 length=10 pdu=0f072200040003020102 irq=0\n',
                    b'PCM_EVENT_RX generation=1 handle=34 code=3 mask=3 applied=3 remaining=0 irq=0 scope=prechannel-release\n']
            removed=1;continue
        if b'PCM_CONFIG_REPLY step=10 ' in line or (removed and last_request in line):continue
        out.append(line.replace(b'transactions=11',b'transactions=10'))
        if b'PCM_CONFIG_BIND ' in line:out.append(b'PCM_EVENT_BIND generation=1 local=18 peer=34 irq=0\n')
        if b'PCM_CONFIG_DONE ' in line:out.append(b'PCM_EVENT_DONE sent=1 received=1 remote=0 ap1=0 ap2=0 irq=0\n')
    return b''.join(out)


class EventEvidence(unittest.TestCase):
    def check(self,data):return event_checks(data,{'local_event':18,'peer_event':34})

    def test_full_trace_and_old_new_manifest_boundaries(self):
        data=event_transcript();checks,row=self.check(data);self.assertTrue(all(checks.values()),checks)
        args=({'local_method':17,'peer_method':33},{'peer_media':9})
        checks,_=config_checks(data,*args,True);self.assertTrue(all(checks.values()),checks)
        self.assertFalse(all(config_checks(data,*args,False)[0].values()))
        self.assertTrue(all(config_checks(transcript(),*args,False)[0].values()))
        self.assertFalse(all(config_checks(transcript(),*args,True)[0].values()))
        opposite={'wire_tx':row['wire_rx'],'wire_rx':row['wire_tx']}
        pair={'a':{'service_events':row},'b':{'service_events':opposite}}
        self.assertTrue(event_pair_matches(pair));opposite['wire_rx']='00';self.assertFalse(event_pair_matches(pair))

    def test_missing_duplicate_irq_and_corruption(self):
        data=event_transcript()
        for marker in (b'PCM_EVENT_BIND ',b'PCM_EVENT_TX ',b'PCM_EVENT_RX ',b'PCM_EVENT_WIRE direction=tx ',b'PCM_EVENT_WIRE direction=rx ',b'PCM_EVENT_DONE '):
            with self.subTest(marker=marker):self.assertFalse(all(self.check(data.replace(marker,b'MISSING ',1))[0].values()))
        for bad in (data+data,data.replace(b'local=18',b'local=19'),data.replace(b'applied=3',b'applied=0'),
                    data.replace(b'0f071200',b'0f031200'),data.replace(b'0f072200',b'0f071200'),
                    data.replace(b'040003020102',b'040003020101',1),data.replace(b'irq=0 scope=prechannel-release',b'irq=1 scope=prechannel-release'),
                    data.replace(b'PCM_AP_READ step=10 ap=1 length=4',b'PCM_AP_READ step=10 ap=1 length=74')):
            self.assertFalse(all(self.check(bad)[0].values()))

    def test_application_receipt_without_wire_is_not_enough(self):
        data=event_transcript();lines=data.splitlines(keepends=True)
        wire=next(i for i,line in enumerate(lines) if b'direction=rx ' in line)
        lines[wire],lines[wire+1]=lines[wire+1],lines[wire]
        self.assertFalse(self.check(b''.join(lines))[0]['event_order'])


if __name__=='__main__':unittest.main()
