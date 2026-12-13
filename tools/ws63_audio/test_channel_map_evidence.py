"""Synthetic first8/readback counterexamples; never hardware map validation."""
import unittest
from channel_map_evidence import board,pair,fault_board,map_ack_path,map_txpd_snapshot,map_tx_cursor
from test_service_channel_evidence import trace

MAP='ffffffffffffffffff0f'
OTHER='feffffffffffffffff0f'
WIRE='0101b4be000050002e007d007d00010000000000002456341256341200f040011410270071024739ca850b11555555005555550001016807'
def parent_line(node,revision,effective):
    ident=f'version=1 parent=1 child=1 role={node-1} handle=3 installation=9'
    old=(6<<(revision-1)).to_bytes(10,'little').hex();new=(6<<revision).to_bytes(10,'little').hex()
    return f'[AUDIOCTRL] PARENT_MAP_TRANSITION {ident} result=0 revision={revision} effective={effective} queued={revision if node==1 else 0} refreshed=0 pre={revision if node==1 else 0} applied={revision if node==1 else 0} acked={revision if node==1 else 0} late={revision if node==2 else 0} failed=0 approved=1 settled=1 old={old} new={new} irq=0\n'

def evidence(node=1,plan=MAP,live=MAP,revision=2,effective=48000):
    raw=trace(node);ready=raw.split(b'SERVICE_CHANNEL_READY ',1)[1].split(b'\n',1)[0]
    import re
    raw=re.sub(rb'wire=[0-9a-f]{112} map=[0-9a-f]{20}',f'wire={WIRE} map={plan}'.encode(),raw)
    ident=f'version=1 parent=1 child=1 role={node-1} handle=3 installation=9'
    body=f'[AUDIOCTRL] CHANNEL_MAP_SCOPE {ident} result=0 events=9 switches={int(plan!=live)} fault=0 startup=8 capacity=8 changes=0 kept=0 change_capacity=8 overflow=0 invalid=0 saturated=0 irq=0\n'
    body+=f'[AUDIOCTRL] PLAN_MAP {ident} anchor=48820 group=80 reservation=5750 map={plan} wire={WIRE} irq=0\n'
    body+=f'[AUDIOCTRL] CHANNEL_PARENT_MAP_SCOPE {ident} result=0 latest={revision} count={revision} truncated=0 irq=0\n'
    for rev in range(1,revision+1):body+=parent_line(node,rev,effective-(revision-rev)*1000)
    for i in range(9):
        tag='FIRST_EVENT_MAP' if not i else 'CURRENT_MAP' if i==8 else 'STARTUP_EVENT_MAP'
        sample=0 if i==8 else i;remote=(48820+i*80)&((1<<30)-1)
        body+=f'[AUDIOCTRL] {tag} {ident} sample={sample} ordinal={i+1} local={remote+1} local_fine=20 begin={remote} begin_fine=20 remote={remote} remote_fine=20 counter={i} revision={revision} effective={effective} ref={i+2} age=100 span=6000 before=1 after=1 lm_after=1 native=0 selected={live} live={live} irq=0\n'
    marker=b'SERVICE_CHANNEL_RETIRED ';at=raw.index(b'\n',raw.index(marker))+1
    return raw[:at]+body.encode()+raw[at:]

def obs(raw):return board(raw,dict(service_channel_audit=True,service_channel_live_map_version=1))

def rejected():
    """Modeled quiet rejection, not a live first event or an OPEN success."""
    ident='version=1 parent=1 child=1 role=0 handle=3 installation=9'
    raw='[AUDIOCTRL] SERVICE_CHANNEL_FAULT_RETIRED generation=1 epoch=1 fault=-7 native_fault=-7 owner_fault=-7 state=6 native_retired=1 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 rx_used=0 txpd=0 buffers=0 tx_queued=0 tx_inflight=0 tx_done=0 parent_alive=0 irq=0\n'
    raw+=f'[AUDIOCTRL] CHANNEL_MAP_FAULT {ident} fault=-7 state=6 retired=1 owned=0 phase_result=0 phase_parent=1 starts=0 cancels=0 counter_fault=0 stage=11 error=-7 valid=1 scheduled=0 event=0 local=48821 fine=20 expected=48820 irq=0\n'
    raw+=f'[AUDIOCTRL] FIRST_MAP_REJECT {ident} observed=1 revision=2 effective=48000 remote=48820 remote_fine=20 ref=3 age=200 selection_only=1 selected={OTHER} irq=0\n'
    raw+=f'[AUDIOCTRL] CHANNEL_MAP_SCOPE {ident} result=0 events=0 switches=0 fault=-7 startup=0 capacity=8 changes=0 kept=0 change_capacity=8 overflow=0 invalid=0 saturated=0 irq=0\n'
    raw+=f'[AUDIOCTRL] PLAN_MAP {ident} anchor=48820 group=80 reservation=5750 map={MAP} wire={WIRE} irq=0\n'
    raw+=f'[AUDIOCTRL] FIRST_MAP_BIND {ident} valid=1 bound_parent=1 acb=0 head=1 revision=1 effective=47000 begin=48820 begin_fine=20 remote=48820 remote_fine=20 span=6000 ref=2 age=100 map={MAP} irq=0\n'
    raw+=f'[AUDIOCTRL] CHANNEL_PARENT_MAP_SCOPE {ident} result=0 latest=2 count=2 truncated=0 irq=0\n'
    raw+=parent_line(1,1,47000)+parent_line(1,2,48000)
    return raw.encode()

BINDING=dict(service_channel_audit=True,service_channel_live_map_version=1,service_channel_map_binding_version=1)

VENDOR=dict(BINDING,service_channel_first_parent_version=1,vendor_child_map_version=1)
FULL='ffffffefffffffefff0f'
CENTRES='aaaa4a45555555455505'
PARENT='feffbfbfffffffbfff3f'
POLICY=b'[AUDIOCTRL] VENDOR_CHILD_MAP version=1 parent=1 child=1 role=1 handle=3 installation=9 policy=1 irq=0\n'


def vendor_evidence():
    """Synthetic T transaction with the two distinct SED_STAMP map domains."""
    wire='0800b4be000050001a007d007d000100000000000024c5b122c5b12200f5400114102700710247394a830611783b0000783b000001016807'
    raw=evidence(2,CENTRES,CENTRES,revision=1).replace(WIRE.encode(),wire.encode())
    raw=raw.replace(b'reservation=5750',b'reservation=3750').replace(b'span=6000',b'span=4000')
    transition=parent_line(2,1,48000)
    actual=transition.split(' old=')[0]+f' old={PARENT} new={PARENT} irq=0\n'
    binding=(f'[AUDIOCTRL] FIRST_MAP_BIND version=1 parent=1 child=1 role=1 handle=3 installation=9 '
             f'valid=1 bound_parent=1 acb=0 head=1 revision=1 effective=48000 begin=48820 begin_fine=20 '
             f'remote=48820 remote_fine=20 span=4000 ref=2 age=100 map={FULL} irq=0\n')
    raw=raw.replace(transition.encode(),POLICY+(binding+actual+actual.replace(
        'PARENT_MAP_TRANSITION','FIRST_PARENT_MAP')).encode())
    return raw+(
        f'[AUDIOCTRL] QUERY_VENDOR_OPEN_RX version=2 index=1 generation=1 acb=0 role=1 peer_type=0 '
        f'peer=026300000001 reference=16 protection=3840 opcode=00b2 related=00b2 length=36 '
        f'pdu=b20021080000b4be000000{PARENT}000000000000000000000000000000 irq=0\n'
        f'[AUDIOCTRL] QUERY_VENDOR_RADIO version=3 generation=1 acb=0 pid=22b1c5 period_g=10000 period_t=10000 '
        f'pdu_g=327 pdu_t=327 slot_g=13 slot_t=13 frame=0 bw=1 pilot=3 stage=6 result=0 irq=0\n'
        f'[AUDIOCTRL] QUERY_VENDOR_RADIO_MAP version=1 generation=1 acb=0 local_begin=48821 phase_us=5000 '
        f'ref=2 reservation=30 revision=1 effective=48000 peer={PARENT} parent_sed={FULL} irq=0\n').encode()


B2_POLICY=dict(VENDOR,vendor_b2_map_version=1)


def vendor_transition(wire,child):
    raw=vendor_evidence()
    prior=raw.split(b'[AUDIOCTRL] STARTUP_EVENT_MAP ')[-1].split(b'\n',1)[0]
    current=raw.split(b'[AUDIOCTRL] CURRENT_MAP ')[1].split(b'\n',1)[0]
    proof=parent_line(2,2,49430).split(' old=')[0]+f' old={PARENT} new={wire} irq=0\n'
    nextrow=current.replace(b'revision=1 effective=48000',b'revision=2 effective=49430').replace(
        CENTRES.encode(),child.encode())
    data=raw.replace(b'changes=0 kept=0',b'changes=1 kept=1').replace(b'latest=1 count=1',b'latest=2 count=2')
    data=data.replace(b'switches=0',b'switches=1' if child!=CENTRES else b'switches=0')
    tag=b'[AUDIOCTRL] FIRST_PARENT_MAP '
    data=data.replace(current,nextrow).replace(tag,proof.encode()+tag)
    data+=b'[AUDIOCTRL] BEFORE_TRANSITION_MAP '+prior.replace(b'sample=7',b'sample=0')+b'\n'
    return data+b'[AUDIOCTRL] TRANSITION_MAP '+nextrow+b'\n'


def b2_evidence(wire='faffbfbfffffffbfff3f',child=CENTRES):
    data=vendor_transition(wire,child).replace(b'policy=1',b'policy=2')
    return data+(
        b'[AUDIOCTRL] VENDOR_B2_FENCE version=1 generation=1 acb=0 child=1 group=8 label=0 checks=9 updates=0 overflow=0 irq=0\n'
        b'[AUDIOCTRL] QUERY_VENDOR_CONTEXT version=1 generation=1 acb=0 group=8 label=0 precursor=1 proposal=1 member=0 instant=48820 ticks=80 sdu_g=320 sdu_t=320 rejected=0 duplicates=0 error=0 retired=1 irq=0\n'
        b'[AUDIOCTRL] QUERY_VENDOR_MAP_SCOPE version=1 generation=1 acb=0 group=8 label=0 entries=14 stale=0 short=0 outside=0 unprotected=10 protected=4 delegated=2 armed=3 after_b2=1 overflow=0 irq=0\n'
        b'[AUDIOCTRL] QUERY_VENDOR_MAP_RX version=1 generation=1 acb=0 op13=2 ref13=95 bad13=0 op209=0 ref209=0 len209=0 not35=0 decl209=0 not32=0 r03_13=0 r0c_13=0 r03_209=0 r0c_209=0 r03_203=0 r0c_203=0 bad_reply=0 irq=0\n')


class Evidence(unittest.TestCase):
    def test_vendor_filtered_child_requires_explicit_contract_and_actual_b2(self):
        raw=vendor_evidence()
        result=board(raw,VENDOR)
        self.assertTrue(result['observation_complete'],result['checks'])
        self.assertEqual(result['binding']['map'],FULL)
        self.assertEqual(result['first']['live'],CENTRES)
        self.assertNotIn('vendor_child_map',obs(evidence())['checks'])
        for v in (0,True,2,'1',None):
            self.assertFalse(board(raw,dict(VENDOR,vendor_child_map_version=v))['checks']['first_map_binding'])
        self.assertFalse(board(raw,BINDING)['checks']['first_map_binding'])
        for old,new in ((POLICY,b''),(POLICY,POLICY*2),(POLICY,POLICY.replace(b'child=1',b'child=2')),
                (b'policy=1',b'policy=2'),(b'policy=1 irq=0',b'policy=1 irq=1'),
                (b'role=1',b'role=0'),(b'protection=3840',b'protection=0'),
                (b'QUERY_VENDOR_OPEN_RX',b'MISSING'),(b'b2002108',b'b2002107'),(b'b4be000000fe',b'b5be000000fe'),
                (b'pid=22b1c5',b'pid=22b1c4'),(b'frame=0',b'frame=1'),(b'bw=1',b'bw=0'),
                (b'00f54001',b'00f04001'),(b'FIRST_PARENT_MAP',b'ABSENT_PARENT'),
                (CENTRES.encode(),FULL.encode()),(CENTRES.encode(),b'aaaa4a55555555555505'),
                (FULL.encode(),CENTRES.encode()),(b'parent_sed=ff',b'parent_sed=fe')):
            self.assertIn(old,raw)
            self.assertFalse(board(raw.replace(old,new),VENDOR)['checks']['first_map_binding'],old)
        # Discarded RF1 is still part of the parent identity.
        changed=raw.replace(f'new={PARENT}'.encode(),b'new=fcffbfbfffffffbfff3f')
        self.assertFalse(board(changed,VENDOR)['checks']['first_map_binding'])

    def test_vendor_child_tracks_every_parent_even_if_only_removed_centres_change(self):
        for wire,child in (('fcffbfbfffffffbfff3f',CENTRES),('faffbfbfffffffbfff3f','a8aa4a45555555455505')):
            data=vendor_transition(wire,child)
            nextrow=data.split(b'[AUDIOCTRL] CURRENT_MAP ')[1].split(b'\n',1)[0]
            report=board(data,VENDOR)
            self.assertTrue(report['observation_complete'],report['checks'])
            stale=data.replace(nextrow,nextrow.replace(child.encode(),FULL.encode()))
            self.assertFalse(board(stale,VENDOR)['checks']['vendor_child_map'])

    def test_b2_policy_binds_every_event_and_preserves_parent_history(self):
        data=b2_evidence()
        observed=board(data,B2_POLICY)
        self.assertTrue(observed['observation_complete'],observed['checks'])
        self.assertTrue(observed['checks']['vendor_b2_map'])
        self.assertEqual([e['revision'] for e in observed['parent_transitions']],[1,2])
        self.assertEqual(observed['current']['live'],CENTRES)
        self.assertFalse(board(data,VENDOR)['observation_complete'])
        self.assertFalse(board(vendor_evidence(),B2_POLICY)['observation_complete'])
        self.assertFalse(board(b2_evidence(child='a8aa4a45555555455505'),B2_POLICY)['observation_complete'])
        # A valid original intersection cannot hide a current parent with
        # just one valid centre or a transition overlapping the prior span.
        self.assertFalse(board(b2_evidence(wire='06'+'00'*9),B2_POLICY)['observation_complete'])
        self.assertFalse(board(data.replace(b'49430',b'49401'),B2_POLICY)['observation_complete'])
        for version in (True,None,'1',1.0,0,2):
            self.assertFalse(board(data,dict(B2_POLICY,vendor_b2_map_version=version))['observation_complete'])
        for before,after in ((b'checks=9',b'checks=8'),(b'updates=0',b'updates=2'),(b'policy=2',b'policy=1'),
                (b'VENDOR_B2_FENCE',b'NO_RECORD'),(b'overflow=0',b'overflow=1'),(b'op209=0',b'op209=1'),
                (b'bad13=0',b'bad13=1'),(b'duplicates=0',b'duplicates=1'),(b'member=0',b'member=2'),
                (b'child=1 group=8',b'child=2 group=8'),(b'group=8 label=0',b'group=8 label=1'),
                (b'entries=14',b'entries=16'),(b'new=faff',b'new=fbff'),(b'switches=0',b'switches=1')):
            self.assertIn(before,data)
            self.assertFalse(board(data.replace(before,after),B2_POLICY)['observation_complete'],before)

    def test_vendor_minimum_centres_and_parent_bits(self):
        # Do not accept one usable centre plus an unusable neighbour, even
        # when every readback agrees with the too-small projected value.
        raw=vendor_evidence()
        for first,full,child,valid in (('14','0a','0a',True),('06','03','02',False),
                                      ('15','0a','0a',False)):
            data=raw
            for source,target in ((PARENT,first),(FULL,full),(CENTRES,child)):
                data=data.replace(source.encode(),(target+'00'*9).encode())
            self.assertEqual(board(data,VENDOR)['checks']['vendor_child_map'],valid,first)

    def test_timeline_ack_path_is_bound_to_the_rejected_event(self):
        rejection=dict(valid=True,record=dict(_at=-1,parent=1,child=1,role=0,handle=3,
            installation=9,event=18,remote_valid=1,step=6,latest=2,sequence=88,
            error=-3,timeline_fault=0,remote=48020))
        raw=(b'[AUDIOCTRL] CHANNEL_MAP_ACK_PATH version=1 parent=1 child=1 role=0 handle=3 installation=9 '
             b'event=18 revision=2 instant=48000 tx_seen=1 tx_ref=42 unmatched=1 action=0 action_ref=0 approved=0 irq=0\n')
        self.assertEqual(map_ack_path(raw,rejection)['reason'],'controller_confirm_seen_action_unobserved')
        self.assertEqual(map_ack_path(raw.replace(b'action=0 action_ref=0',b'action=1 action_ref=44'),
            rejection)['reason'],'action_entered_map_unapproved')
        self.assertEqual(map_ack_path(raw.replace(b'tx_seen=1 tx_ref=42',b'tx_seen=0 tx_ref=0'),
            rejection)['reason'],'native_confirm_could_not_be_associated')
        self.assertEqual(map_ack_path(raw.replace(b'instant=48000',b'instant=48030'),
            rejection)['reason'],'recorded')
        for old,new in ((b'event=18',b'event=19'),(b'parent=1',b'parent=2'),
                (b'revision=2',b'revision=3'),(b'approved=0',b'approved=2'),
                (b'tx_ref=42',b'tx_ref=89'),(b'irq=0',b'irq=1')):
            self.assertFalse(map_ack_path(raw.replace(old,new),rejection)['valid'],old)
        self.assertFalse(map_ack_path(raw+raw,rejection)['valid'])
        self.assertFalse(map_ack_path(raw,dict(rejection,valid=False))['valid'])
        self.assertNotIn('map_ack_path',fault_board(rejected(),BINDING))

    def test_refresh_paths_distinguish_queued_packet_and_txpd_without_proving_confirmation(self):
        rejection=dict(valid=True,record=dict(_at=-1,parent=1,child=1,role=0,handle=3,
            installation=9,event=18,remote_valid=1,step=6,latest=2,sequence=88,
            error=-3,timeline_fault=0,remote=48020))
        line=(b'[AUDIOCTRL] CHANNEL_MAP_ACK_PATH version=2 parent=1 child=1 role=0 handle=3 installation=9 '
              b'event=18 revision=2 instant=48000 tx_seen=0 tx_ref=0 unmatched=0 action=0 action_ref=0 '
              b'approved=0 refresh_paths=%d irq=0\n')
        for path in range(4):
            report=map_ack_path(line%path,rejection)
            self.assertTrue(report['valid'])
            self.assertEqual(report['reason'],'native_confirm_unobserved')
            self.assertEqual(report['queue_refresh_observed'],bool(path&1))
            self.assertEqual(report['txpd_payload_refresh_observed'],bool(path&2))
        self.assertFalse(map_ack_path(line%4,rejection)['valid'])
        self.assertFalse(map_ack_path((line%3)+(line%3).replace(b'version=2',b'version=1').replace(
            b' refresh_paths=3',b''),rejection)['valid'])

    def test_programmed_txpd_snapshot_is_event_bound_and_preserves_raw_status(self):
        owner=dict(parent=1,child=1,role=0,handle=3,installation=9,event=18,revision=2,instant=48000)
        ack=dict(valid=True,record=dict(owner,_at=-1,approved=0))
        raw=(b'[AUDIOCTRL] CHANNEL_MAP_TXPD version=1 parent=1 child=1 role=0 handle=3 installation=9 '
             b'event=18 revision=2 instant=48000 state=1 walked=2 matches=1 head=4 head_status10=128 '
             b'position=1 index=5 payload=1024 status8=8192 status10=4 irq=0\n')
        def observe(data):return map_txpd_snapshot(data,ack)
        self.assertEqual(observe(raw)['observation'],'match_in_programmed_list_status10_bit7_clear')
        self.assertEqual(observe(raw.replace(b'status10=4 ',b'status10=132 '))['observation'],
            'match_in_programmed_list_status10_bit7_set')
        self.assertEqual(observe(raw.replace(b'state=1',b'state=2'))['observation'],'invalid_snapshot')
        self.assertEqual(observe(raw.replace(b'state=1 walked=2',b'state=3 walked=16'))['observation'],'scan_limit')
        self.assertEqual(observe(raw.replace(b'matches=1',b'matches=2'))['observation'],
            'multiple_matches_in_programmed_list')
        empty=raw.replace(b'walked=2 matches=1 head=4 head_status10=128 position=1 index=5 payload=1024 status8=8192 status10=4',
                          b'walked=0 matches=0 head=0 head_status10=0 position=0 index=0 payload=0 status8=0 status10=0')
        self.assertEqual(observe(empty)['observation'],'no_match_in_programmed_list')
        for old,new in ((b'event=18',b'event=17'),(b'instant=48000',b'instant=48001'),
                (b'walked=2',b'walked=17'),(b'state=1',b'state=3'),(b'position=1',b'position=0'),
                (b'matches=1',b'matches=0'),(b'irq=0',b'irq=1')):
            self.assertFalse(observe(raw.replace(old,new))['valid'],old)
        self.assertFalse(observe(raw+raw)['valid'])
        self.assertFalse(map_txpd_snapshot(raw,dict(valid=True,record=dict(owner,_at=-1,approved=1)))['valid'])

    def test_cursor_joins_the_selected_payload_and_the_same_parent_return_sequence(self):
        owner=dict(parent=1,child=1,role=0,handle=3,installation=9,event=18,revision=2,instant=48000)
        txpd=dict(valid=True,record=dict(owner,_at=-1,state=1,matches=1,payload=1024))
        fault=dict(valid=True,record=dict(sequence=88))
        raw=(b'[AUDIOCTRL] CHANNEL_MAP_TX_CURSOR version=1 parent=1 child=1 role=0 handle=3 installation=9 '
             b'event=18 revision=2 instant=48000 descriptor=204 now_valid=1 now_ptr=204 now_event=3 now_ref=88 '
             b'now_return=2 now_selected=1 now_payload=1024 now_status10=2056 refresh_valid=1 refresh_ptr=204 '
             b'refresh_event=65535 refresh_ref=85 refresh_return=65535 refresh_selected=1 refresh_cursor_payload=1024 '
             b'refresh_status10=2048 refresh_payload=1024 irq=0\n')
        def observe(data):return map_tx_cursor(data,fault,txpd)
        row=observe(raw)
        self.assertTrue(row['valid'] and row['pointer_at_refresh'] and row['pointer_at_reject'])
        self.assertEqual(row['accepted_returns_after_refresh'],3)
        self.assertTrue(row['refresh_same_payload'])
        self.assertIsNone(observe(raw.replace(b'refresh_payload=1024',b'refresh_payload=1284'))['pointer_at_refresh'])
        self.assertIsNone(observe(raw.replace(b'refresh_cursor_payload=1024',b'refresh_cursor_payload=1284'))['pointer_at_refresh'])
        self.assertIs(observe(raw.replace(b'now_ptr=204',b'now_ptr=232'))['pointer_at_reject'],False)
        self.assertIsNone(observe(raw.replace(b'now_payload=1024',b'now_payload=1284'))['pointer_at_reject'])
        for old,new in ((b'event=18',b'event=19'),(b'refresh_ref=85',b'refresh_ref=89'),
                        (b'now_ref=88',b'now_ref=87'),(b'now_selected=1',b'now_selected=0'),
                        (b'now_ptr=204',b'now_ptr=203'),(b'irq=0',b'irq=1')):
            self.assertFalse(observe(raw.replace(old,new))['valid'],old)
        self.assertFalse(observe(raw+raw)['valid'])

    def test_current_plan_cannot_replace_initial_open_evidence(self):
        raw=evidence()
        current=(f'[AUDIOCTRL] CURRENT_PLAN_MAP version=1 parent=1 child=1 role=0 handle=3 installation=9 '
                 f'anchor=48821 group=80 reservation=5750 map={OTHER} wire={WIRE} irq=0\n').encode()
        self.assertEqual(obs(raw)['observation_complete'],obs(raw+current)['observation_complete'])
        missing=raw.replace(b'[AUDIOCTRL] PLAN_MAP ',b'[AUDIOCTRL] MISSING_PLAN_MAP ')
        self.assertFalse(obs(missing+current)['observation_complete'])
        bad=raw.replace(b'[AUDIOCTRL] FIRST_EVENT_MAP ',b'[AUDIOCTRL] MISSING_FIRST_EVENT_MAP ')
        self.assertFalse(obs(bad+current)['observation_complete'])

    def test_publication_clock_retry_evidence_never_supplies_live_map(self):
        from channel_map_evidence import clock_retry
        expected=dict(BINDING,service_channel_clock_retry_version=1)
        identity=dict(parent=1,child=1)
        line=b'[AUDIOCTRL] OPEN_CLOCK_RETRY version=1 parent=1 child=1 count=2 first_us=1000 last_us=1100 deadline_us=1501000 handle=1 reference=88 stage=3 published=0 native_status=-1 result=-8 irq=0\n'
        self.assertTrue(clock_retry(line,expected,identity)[0])
        self.assertFalse(clock_retry(line,{},identity)[0])
        self.assertFalse(board(line,expected)['observation_complete'])
        for old,new in ((b'child=1',b'child=2'),(b'count=2',b'count=4294967295'),(b'first_us=1000',b'first_us=0'),
            (b'last_us=1100',b'last_us=1501000'),(b'last_us=1100',b'last_us=999'),(b'stage=3',b'stage=7'),
            (b'result=-8',b'result=0'),(b'native_status=-1',b'native_status=0'),(b'published=0',b'published=1'),(b'irq=0',b'irq=1'),(b'reference=88',b'reference=0')):
            self.assertFalse(clock_retry(line.replace(old,new),expected,identity)[0],old)
        self.assertFalse(clock_retry(line+line,expected,identity)[0])
        self.assertFalse(clock_retry(b'',expected,identity)[0])
        zero=b'[AUDIOCTRL] OPEN_CLOCK_RETRY version=1 parent=1 child=1 count=0 first_us=0 last_us=0 deadline_us=0 handle=0 reference=0 stage=0 published=0 native_status=0 result=0 irq=0\n'
        self.assertTrue(clock_retry(zero,expected,identity)[0])
        self.assertFalse(clock_retry(zero.replace(b'reference=0',b'reference=1'),expected,identity)[0])

    def test_controller_policy_requires_exact_native_frame_and_binding(self):
        from channel_map_evidence import arbitration
        ident='parent=1 child=1 role=0 handle=3 installation=9'
        arb=f'[AUDIOCTRL] OPEN_MAP_ARBITER version=1 {ident} result=0 generation=1 scope=1 procedure=1 serial=3 held=0 ended=1 deferred=1 restores=1 fault=0 started_us=1000 deadline_us=2001000 released_us=201000 irq=0\n'
        entry=f'[AUDIOCTRL] OPEN_MAP_ENTRY version=2 {ident} generation=1 scope=1 serial=3 calls=1 held_calls=1 irq_calls=0 other_owner=1 existing=0 unavailable=0 map_queued_held=0 event={0xb007f} destination={0x1f0000} parent_table=3300000 parent_state=74 owner_tid=15 caller_tid=99 first_held_tid=99 reason=5 first_reason=5 saturated=0 irq=0\n'
        lease=f'[AUDIOCTRL] FIRST_MAP_BIND version=1 {ident} valid=1 bound_parent=1 acb=0 head=2 revision=2 effective=48000 begin=48820 begin_fine=20 remote=48820 remote_fine=20 span=6000 ref=2 age=100 map={MAP} irq=0\n'
        expected=dict(BINDING,service_channel_open_map_arbiter_version=2,service_channel_open_map_entry_version=2)
        identity=dict(parent=1,child=1,role=0,handle=3,installation=9)
        good=(arb+entry+lease).encode()
        ok,rows=arbitration(good,expected,identity,True)
        self.assertTrue(ok);self.assertIn('non-Host-owner',rows[0]['entry_diagnosis'])
        for old,new in ((str(0xb007f),'1'),('destination=2031616','destination=2031617'),
            ('saturated=0','saturated=1'),('map_queued_held=0','map_queued_held=1'),
            ('OPEN_MAP_ENTRY version=2','OPEN_MAP_ENTRY version=1')):
            self.assertFalse(arbitration(good.replace(old.encode(),new.encode()),expected,identity,True)[0],old)
        self.assertFalse(arbitration((arb+entry).encode(),expected,identity,True)[0])
        self.assertFalse(arbitration(good,dict(expected,service_channel_open_map_entry_version=1),identity,True)[0])

    def test_entry_diagnosis_does_not_relax_map_or_callback_verdict(self):
        from channel_map_evidence import arbitration
        ident='version=1 parent=1 child=1 role=0 handle=3 installation=9'
        arb=f'[AUDIOCTRL] OPEN_MAP_ARBITER {ident} result=0 generation=1 scope=1 procedure=1 serial=3 held=0 ended=2 deferred=0 restores=0 fault=0 started_us=1000 deadline_us=2001000 released_us=0 irq=0\n'
        entry=f'[AUDIOCTRL] OPEN_MAP_ENTRY {ident} generation=1 scope=1 serial=3 calls=1 held_calls=1 irq_calls=0 other_owner=1 existing=0 unavailable=0 map_queued_held=1 parent_table=3300000 parent_state=134 owner_tid=15 caller_tid=99 first_held_tid=99 reason=2 first_reason=2 saturated=0 irq=0\n'
        expected=dict(BINDING,service_channel_open_map_arbiter_version=1,service_channel_open_map_entry_version=1)
        identity=dict(parent=1,child=1,role=0,handle=3,installation=9)
        ok,rows=arbitration((arb+entry).encode(),expected,identity,False)
        self.assertTrue(ok);self.assertIn('Host-owner',rows[0]['entry_diagnosis'])
        self.assertFalse(arbitration((arb+entry).encode(),expected,identity,True)[0])
        for old,new in (('saturated=0','saturated=1'),('serial=3 calls','serial=4 calls'),
            ('calls=1 held_calls=1','calls=0 held_calls=1'),('other_owner=1','other_owner=2')):
            self.assertFalse(arbitration((arb+entry.replace(old,new)).encode(),expected,identity,False)[0],old)
        self.assertFalse(arbitration(arb.encode(),expected,identity,False)[0])
        self.assertFalse(arbitration((arb+entry+entry).encode(),expected,identity,False)[0])

    def test_native_open_map_arbitration_is_explicit_and_resumes(self):
        ident='version=1 parent=1 child=1 role=0 handle=3 installation=9'
        line=f'[AUDIOCTRL] OPEN_MAP_ARBITER {ident} result=0 generation=1 scope=1 procedure=1 serial=3 held=0 ended=1 deferred=1 restores=1 fault=0 started_us=1000 deadline_us=2001000 released_us=201000 irq=0\n'.encode()
        lease=f'[AUDIOCTRL] FIRST_MAP_BIND {ident} valid=1 bound_parent=1 acb=0 head=2 revision=2 effective=48000 begin=48820 begin_fine=20 remote=48820 remote_fine=20 span=6000 ref=2 age=100 map={MAP} irq=0\n'.encode()
        expected=dict(BINDING,service_channel_open_map_arbiter_version=1)
        good=evidence()+lease+line
        self.assertTrue(board(good,expected)['observation_complete'])
        self.assertFalse(obs(good)['observation_complete'])
        self.assertFalse(board(evidence(),expected)['observation_complete'])
        for old,new in ((b'held=0',b'held=1'),(b'restores=1',b'restores=0'),(b'fault=0',b'fault=-3'),
            (b'scope=1',b'scope=2'),(b'ended=1',b'ended=2'),(b'released_us=201000',b'released_us=2001000')):
            self.assertFalse(board(evidence()+lease+line.replace(old,new),expected)['observation_complete'],old)
        tline=line.replace(b'role=0',b'role=1')
        tline=tline.replace(b'scope=1 procedure=1 serial=3',b'scope=0 procedure=0 serial=0').replace(b'ended=1 deferred=1 restores=1',b'ended=0 deferred=0 restores=0').replace(b'started_us=1000 deadline_us=2001000 released_us=201000',b'started_us=0 deadline_us=0 released_us=0')
        self.assertTrue(board(evidence(2)+lease.replace(b'role=0',b'role=1')+tline,expected)['observation_complete'])

    def test_quiet_fence_diagnostics_never_become_first_live_success(self):
        raw=rejected();f=fault_board(raw,BINDING)
        self.assertTrue(f['fault_evidence_complete'],f['checks'])
        self.assertTrue(f['safe_rejection_observed'] and f['first_map_change_proven'])
        self.assertFalse(f['full_acceptance'])
        a=board(raw,BINDING);self.assertFalse(a['observation_complete'])
        self.assertTrue(a['fault_evidence']['first_map_change_proven'])
        p=pair(a,board(raw,BINDING));self.assertFalse(p['observation_pass'])
        self.assertIsNone(p['first_event_live_map_match'])
        self.assertFalse(fault_board(raw,{})['fault_evidence_complete'])

    def test_fault_scope_retirement_generation_and_bounded_failure(self):
        good=rejected()
        for old,new in ((b'parent_alive=0',b'parent_alive=1'),(b'txpd=0',b'txpd=1'),
            (b'phase_parent=1',b'phase_parent=2'),(b'phase_result=0',b'phase_result=-3'),
            (b'native_retired=1',b'native_retired=0'),(b'overflow=0',b'overflow=1'),
            (b'truncated=0',b'truncated=1'),(b'settled=1',b'settled=0'),(b'fault=-7',b'fault=0')):
            f=fault_board(good.replace(old,new,1),BINDING)
            self.assertFalse(f['fault_evidence_complete'],(old,f))
        self.assertFalse(fault_board(good+good,BINDING)['fault_evidence_complete'])
        missing=good.replace(b'[AUDIOCTRL] FIRST_MAP_REJECT ',b'[AUDIOCTRL] MISSING_MAP_REJECT ')
        self.assertFalse(fault_board(missing,BINDING)['fault_evidence_complete'])
        malformed=good.replace(b'observed=1',b'observed=?')
        self.assertFalse(fault_board(malformed,BINDING)['fault_evidence_complete'])

    def test_reject_not_every_stale_fault_is_a_map_change(self):
        for old,new in ((b'stage=11',b'stage=1'),(b'starts=0',b'starts=1'),
            (b'scheduled=0',b'scheduled=1'),(b'observed=1',b'observed=0'),
            (b'local=48821',b'local=48822'),(b'expected=48820',b'expected=48819')):
            f=fault_board(rejected().replace(old,new,1),BINDING)
            self.assertFalse(f['safe_rejection_observed'],old)
        unchanged=rejected().replace(OTHER.encode(),MAP.encode())
        f=fault_board(unchanged,BINDING)
        self.assertTrue(f['safe_rejection_observed']);self.assertFalse(f['first_map_change_proven'])
        self.assertIn('UNKNOWN',f['classification'])

    def test_event_map_rejection_joins_retired_owner_without_promoting_first_live(self):
        raw=rejected().replace(b'stage=11 error=-7',b'stage=1 error=-7')
        line=(b'[AUDIOCTRL] CHANNEL_MAP_REJECT version=1 parent=1 child=1 role=0 handle=3 installation=9 '
              b'event=0 step=3 error=-7 checked_us=101000 reference_us=999 sequence=42 reference_invalid=0 '
              b't_valid=0 ref_interval=80 live_interval=80 remote_valid=0 remote=0 remote_fine=0 history=4 '
              b'truncated=1 oldest=48100 latest=6 latest_us=950 timeline_fault=0 irq=0\n')
        reply=fault_board(raw+line,BINDING)
        self.assertTrue(reply['event_map_rejection']['valid'])
        self.assertEqual(reply['event_map_rejection']['reason'],'parent_reference_expired')
        self.assertFalse(reply['safe_rejection_observed'])
        self.assertFalse(reply['full_acceptance'])
        for changed in (line.replace(b'event=0',b'event=1'),line.replace(b'installation=9',b'installation=8'),line+line):
            self.assertFalse(fault_board(raw+changed,BINDING)['event_map_rejection']['valid'])
        evicted=line.replace(b'step=3',b'step=6').replace(b'remote_valid=0 remote=0',b'remote_valid=1 remote=48000')
        self.assertEqual(fault_board(raw+evicted,BINDING)['event_map_rejection']['reason'],'map_history_evicted')
        sticky=evicted.replace(b'timeline_fault=0',b'timeline_fault=-7')
        self.assertEqual(fault_board(raw+sticky,BINDING)['event_map_rejection']['reason'],'recorded_timeline_fault')

    def test_binding_is_declared_and_matches_actual_first_event(self):
        raw=evidence();ident='version=1 parent=1 child=1 role=0 handle=3 installation=9'
        line=f'[AUDIOCTRL] FIRST_MAP_BIND {ident} valid=1 bound_parent=1 acb=0 head=2 revision=2 effective=48000 begin=48820 begin_fine=20 remote=48820 remote_fine=20 span=6000 ref=2 age=100 map={MAP} irq=0\n'.encode()
        raw=raw.replace(b'[AUDIOCTRL] FIRST_EVENT_MAP ',line+b'[AUDIOCTRL] FIRST_EVENT_MAP ')
        expected=dict(service_channel_live_map_version=1,service_channel_map_binding_version=1,service_channel_audit=True)
        self.assertTrue(board(raw,expected)['observation_complete'])
        self.assertFalse(obs(raw)['observation_complete'])
        self.assertFalse(board(evidence(),expected)['observation_complete'])
        for old,new in ((b'bound_parent=1',b'bound_parent=2'),(b'head=2',b'head=3'),(b'begin=48820',b'begin=48821'),
            (b'valid=1',b'valid=0'),(b'effective=48000',b'effective=47999'),(b'span=6000',b'span=5999')):
            bad=raw.replace(line,line.replace(old,new))
            self.assertFalse(board(bad,expected)['observation_complete'],old)

    def test_exact_and_plan_mismatch_convergence_is_separate_from_old_verdict(self):
        a,b=obs(evidence()),obs(evidence(2,OTHER,MAP,revision=1))
        self.assertTrue(a['observation_complete'],a['checks']);self.assertTrue(b['observation_complete'],b['checks'])
        p=pair(a,b);self.assertTrue(p['observation_pass']);self.assertFalse(p['initial_plan_map_match'])
        self.assertIn('converged',p['classification'])
    def test_missing_legacy_never_downgrades_to_success(self):
        p=pair(obs(trace(1)),obs(trace(2)));self.assertFalse(p['observation_pass']);self.assertIsNone(p['first_event_live_map_match'])
    def test_real_first_map_or_effective_identity_mismatch(self):
        a=obs(evidence())
        for b in (obs(evidence(2,OTHER,OTHER)),obs(evidence(2,effective=47999))):
            self.assertTrue(b['observation_complete'],b['checks']);self.assertFalse(pair(a,b)['observation_pass'])
    def test_bad_shapes_owner_readback_overflow_pending_missing_event(self):
        good=evidence()
        for old,new in ((b'overflow=0',b'overflow=1'),(b'truncated=0',b'truncated=1'),(b'settled=1',b'settled=0'),(b'approved=1',b'approved=0'),(b'invalid=0',b'invalid=1'),(b'saturated=0',b'saturated=1'),
            (b'after=1',b'after=0'),(b'lm_after=1',b'lm_after=0'),(b'native=0 selected',b'native=-7 selected'),
            (b'revision=2',b'revision=0'),(b'parent=1 child=1 role=0 handle=3 installation=9 sample=0',b'parent=2 child=1 role=0 handle=3 installation=9 sample=0'),
            (b'FIRST_EVENT_MAP',b'MISSING_FIRST_EVENT_MAP'),(b'age=100',b'age=100001'),(b'irq=0\n[AUDIOCTRL] PLAN_MAP',b'irq=1\n[AUDIOCTRL] PLAN_MAP'),
            (b'span=6000',b'span=5999'),(b'effective=48000',b'effective=48821')):
            x=obs(good.replace(old,new,1));self.assertFalse(x['observation_complete'],(old,x['checks']))
        self.assertFalse(obs(good+good)['observation_complete'])
    def test_first_native_event_identity_mismatch(self):
        import re
        a=obs(evidence());raw=re.sub(rb'counter=(\d+)',lambda m:b'counter='+str(int(m[1])+1).encode(),evidence(2));b=obs(raw)
        self.assertTrue(b['observation_complete'],b['checks'])
        self.assertFalse(pair(a,b)['first_event_identity_match'])
        self.assertFalse(pair(a,b)['observation_pass'])
    def test_full_record_wrap_does_not_use_unsigned_subtraction(self):
        import re
        raw=evidence();shift=(1<<30)-49000
        raw=re.sub(rb'(?<![a-z_])(local|begin|remote|effective|anchor)=(\d+)',
            lambda m:m[1]+b'='+str((int(m[2])+shift)%2**30).encode(),raw)
        w=bytearray.fromhex(WIRE);w[2:6]=((48820+shift)%2**30).to_bytes(4,'little')
        raw=raw.replace(WIRE.encode(),w.hex().encode())
        raw=re.sub(rb'counter=(\d+)',lambda m:b'counter='+str((int(m[1])+65532)%65536).encode(),raw)
        x=obs(raw);self.assertTrue(x['observation_complete'],x['checks'])

    def test_native_result_and_live_map_not_selected_alone(self):
        bad=evidence().replace(f'live={MAP}'.encode(),f'live={OTHER}'.encode(),1)
        self.assertFalse(obs(bad)['checks']['native_readback'])
    def test_wrap_and_half_open_overlap(self):
        from channel_map_evidence import _inside,_delta
        self.assertEqual(_delta(5,(1<<30)-5),10)
        r=dict(remote=(1<<30)-2,remote_fine=0,span=250)
        self.assertFalse(_inside(r,0));r['span']=251;self.assertTrue(_inside(r,0))
    def test_full_transition_boundary_and_current_accounting(self):
        raw=evidence();x=obs(raw);first=x['first'];current=x['current']
        before=raw.split(b'[AUDIOCTRL] STARTUP_EVENT_MAP ',1)[1].split(b'\n',1)[0]
        # A transition between event8 and9, not a fake local revision equality.
        prev=raw.split(b'[AUDIOCTRL] STARTUP_EVENT_MAP ')[-1].split(b'\n',1)[0]
        nextrow=raw.split(b'[AUDIOCTRL] CURRENT_MAP ',1)[1].split(b'\n',1)[0]
        newer=nextrow.replace(b'revision=2 effective=48000',b'revision=3 effective=49430').replace(MAP.encode(),OTHER.encode())
        raw=raw.replace(b'changes=0 kept=0',b'changes=1 kept=1').replace(b'switches=0',b'switches=1')
        raw=raw.replace(nextrow,newer).replace(b'latest=2 count=2',b'latest=3 count=3')
        raw=raw.replace(b'[AUDIOCTRL] FIRST_EVENT_MAP ',parent_line(1,3,49430).encode()+b'[AUDIOCTRL] FIRST_EVENT_MAP ')
        raw+=b'[AUDIOCTRL] BEFORE_TRANSITION_MAP '+prev.replace(b'sample=7',b'sample=0')+b'\n'
        raw+=b'[AUDIOCTRL] TRANSITION_MAP '+newer+b'\n'
        x=obs(raw);self.assertTrue(x['observation_complete'],x['checks']);self.assertFalse(x['map_transition_overlap'])
        overlap=obs(raw.replace(b'effective=49430',b'effective=49400'))
        self.assertTrue(overlap['map_transition_overlap']);self.assertFalse(overlap['observation_complete'])
        missing=obs(raw.replace(b'BEFORE_TRANSITION_MAP',b'ABSENT_BEFORE_MAP'));self.assertFalse(missing['observation_complete'])

if __name__=='__main__':unittest.main()
