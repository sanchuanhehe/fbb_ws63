"""Bounded first-event witness counterexamples, not hardware validation."""
import unittest
from analyze_control import native_sed_map
from channel_map_evidence import first_parent_evidence,board,PARENT_ROW
from test_channel_map_evidence import evidence,parent_line,BINDING


IDENT=dict(parent=1,child=1,role=0,handle=3,installation=9)
EXPECTED=dict(BINDING,service_channel_first_parent_version=1)


def transition(revision):
    e=dict.fromkeys(PARENT_ROW,0);e.update(version=1,**IDENT,revision=revision,
        effective=47000+500*(revision-1),approved=1,settled=1)
    e.update(old=(6<<(revision-1)).to_bytes(10,'little').hex(),new=(6<<revision).to_bytes(10,'little').hex())
    return e


def event(revision):
    t=transition(revision);m=native_sed_map(bytes.fromhex(t['new'])).hex()
    return dict(revision=revision,effective=t['effective'],selected=m,live=m)


class Witness(unittest.TestCase):
    def run_case(self,latest=5,pin=None,history=None,first=None,events=None,expected=None):
        pin=[transition(1)] if pin is None else pin
        history=[transition(i) for i in range(max(1,latest-3),latest+1)] if history is None else history
        parent=dict(result=0,latest=latest,count=len(history),truncated=int(latest>4))
        return first_parent_evidence(EXPECTED if expected is None else expected,pin,True,IDENT,parent,history,
            event(1) if first is None else first,[event(1),event(latest)] if events is None else events)

    def test_evicted_first_is_recovered_only_with_real_separate_witness(self):
        ok,union=self.run_case();self.assertTrue(ok);self.assertEqual([q['revision'] for q in union],[1,2,3,4,5])
        self.assertFalse(self.run_case(pin=[])[0]);self.assertFalse(self.run_case(expected=BINDING)[0])
        self.assertFalse(self.run_case(expected=dict(EXPECTED,service_channel_first_parent_version=True))[0])

    def test_later_gap_never_passes_by_relabeling_truncation(self):
        self.assertFalse(self.run_case(latest=6)[0])
        self.assertFalse(self.run_case(latest=2**32-1,history=[transition(i) for i in range(2,6)],events=[event(1)])[0])
        self.assertFalse(self.run_case(history=[transition(i) for i in (2,3,5)])[0])
        self.assertTrue(self.run_case(latest=4)[0])

    def test_conflicting_owner_instant_map_phase_and_readback_fail(self):
        for key,value in (('parent',2),('child',2),('role',1),('handle',2),('installation',10),
                          ('effective',46999),('result',-7),('failed',1),('approved',0),('settled',0),
                          ('old','07000000000000000000'),('new','18000000000000000000')):
            p=transition(1);p[key]=value
            with self.subTest(key=key):self.assertFalse(self.run_case(pin=[p])[0])
        duplicate=[transition(1),transition(1)]
        self.assertFalse(self.run_case(pin=duplicate)[0])
        h=[transition(i) for i in range(1,5)];h[0]['new']=transition(2)['new']
        self.assertFalse(self.run_case(latest=4,history=h)[0])
        wrong=event(1);wrong['live']='ffffffffffffffffff0f'
        self.assertFalse(self.run_case(first=wrong)[0])

    def test_declared_full_board_uses_strict_new_proof_without_changing_legacy(self):
        mapped=native_sed_map(bytes.fromhex(transition(2)['new'])).hex()
        raw=evidence(plan=mapped,live=mapped)
        ident='version=1 parent=1 child=1 role=0 handle=3 installation=9'
        lease=(f'[AUDIOCTRL] FIRST_MAP_BIND {ident} valid=1 bound_parent=1 acb=0 head=2 revision=2 effective=48000 '
               f'begin=48820 begin_fine=20 remote=48820 remote_fine=20 span=6000 ref=2 age=100 map={mapped} irq=0\n').encode()
        raw=raw.replace(b'[AUDIOCTRL] FIRST_EVENT_MAP ',lease+b'[AUDIOCTRL] FIRST_EVENT_MAP ')
        # Fixture's parent_line uses1000us coarse steps; keep its actual48000.
        pin=parent_line(1,2,48000).replace('PARENT_MAP_TRANSITION','FIRST_PARENT_MAP').encode()
        good=board(raw+pin,EXPECTED)
        self.assertTrue(good['observation_complete'],good['checks'])
        self.assertTrue(good['legacy_parent_history_complete_at_retirement'])
        self.assertFalse(board(raw,EXPECTED)['observation_complete'])
        self.assertFalse(board(raw+pin+pin,EXPECTED)['observation_complete'])
        self.assertFalse(board(raw+pin,BINDING)['observation_complete'])
        self.assertTrue(board(raw,BINDING)['observation_complete'])
        for old,new in ((b'approved=1',b'approved=0'),(b'new=1800',b'new=1900'),(b'parent=1',b'parent=2')):
            self.assertFalse(board(raw+pin.replace(old,new),EXPECTED)['observation_complete'])


if __name__=='__main__':unittest.main()
