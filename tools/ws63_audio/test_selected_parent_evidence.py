"""Actual selected-map witness models; no hardware or retroactive FAIL upgrade."""
import copy
import unittest
from analyze_control import native_sed_map
from channel_map_evidence import selected_parent_evidence,first_parent_evidence,board
from test_first_parent_evidence import transition,IDENT,EXPECTED
from test_channel_map_evidence import evidence,parent_line

DECLARED=dict(EXPECTED,service_channel_selected_parent_version=1,iob_media_update_phase_version=1)


def evt(revision):
    p=transition(revision);m=native_sed_map(bytes.fromhex(p['new'])).hex()
    return dict(revision=revision,effective=p['effective'],selected=m,live=m,
        remote=p['effective']+50,remote_fine=0,span=6000)


def fixture():
    rows=[dict(transition(i),index=i-2) for i in range(2,8)]
    tail=[transition(i) for i in range(5,9)];tail[-1]['settled']=0
    changes=[evt(i) for i in range(2,8)]
    return dict(expected=DECLARED,rows=rows,shape_ok=True,identity=IDENT,
        parent=dict(result=0,latest=8,count=4,truncated=1),history=tail,
        pinned=[transition(1)],changes=changes,events=[evt(1)]+changes+[evt(7)])


class SelectedParent(unittest.TestCase):
    def test_only_new_captured_witnesses_close_real_contiguous_union(self):
        q=fixture();ok,union=selected_parent_evidence(**q)
        self.assertTrue(ok);self.assertEqual([r['revision'] for r in union],list(range(1,9)))
        old=first_parent_evidence(EXPECTED,q['pinned'],True,IDENT,q['parent'],q['history'],q['events'][0],q['events'])
        self.assertFalse(old[0]) # Same missing-history legacy capture stays FAIL.
        q['rows']=[];self.assertFalse(selected_parent_evidence(**q)[0])

    def test_BODY_reuses_exact_union_checks_without_MEDIA_update(self):
        from test_body_restart_evidence import restart_build
        from pcm_profile import periodic_body_capture_profile
        def expected(node):
            return dict(restart_build(node),service_channel_selected_parent_version=2,
                service_channel_first_parent_version=1,service_channel_map_binding_version=1,
                pcm_service_duration_version=3,pcm_duration_ms=3000)
        periodic_body_capture_profile({'23121301':expected(1),'23121305':expected(2)})
        q=copy.deepcopy(fixture());q['expected']=expected(1)
        self.assertTrue(selected_parent_evidence(**q)[0])
        for key,value in (('iob_media_update_phase_version',1),('iob_media_update_phase_version',False),
            ('pcm_body_periodic_version',0),('service_channel_first_parent_version',0),
            ('service_channel_selected_parent_version',1),('pcm_recovery_experiment',True)):
            bad=copy.deepcopy(q);bad['expected'][key]=value
            self.assertFalse(selected_parent_evidence(**bad)[0],(key,value))
        for kind in ('missing','pending','span','map','owner'):
            bad=copy.deepcopy(q)
            if kind=='missing':bad['rows'].pop(1)
            elif kind=='pending':bad['rows'][1]['settled']=0
            elif kind=='span':bad['events'][0]['span']=1000000
            elif kind=='map':bad['rows'][1]['new']=bad['rows'][0]['new']
            else:bad['rows'][1]['parent']+=1
            self.assertFalse(selected_parent_evidence(**bad)[0],kind)
        with self.assertRaises(ValueError):periodic_body_capture_profile({'23121301':expected(1),
            '23121305':dict(expected(2),service_channel_selected_parent_version=0)})

    def test_explicit_version_role_owner_and_no_retroactive_inference(self):
        for role in (0,1):
            q=copy.deepcopy(fixture());q['identity']['role']=role
            for r in q['rows']+q['pinned']+q['history']:r['role']=role;r['late']=role
            self.assertTrue(selected_parent_evidence(**q)[0])
        for key,value in (('service_channel_selected_parent_version',True),('service_channel_selected_parent_version',0),
                          ('iob_media_update_phase_version',0),('iob_media_update_phase_version',True),
                          ('service_channel_first_parent_version',0),('service_channel_map_binding_version',0)):
            q=fixture();q['expected']=dict(DECLARED,**{key:value})
            self.assertFalse(selected_parent_evidence(**q)[0],(key,value))
        q=fixture();q['shape_ok']=False;self.assertFalse(selected_parent_evidence(**q)[0])

    def test_declared_BODY_MEDIA_keeps_every_union_and_event_guard(self):
        from test_body_media_update import selected
        q=copy.deepcopy(fixture());q['expected']=dict(selected(1),service_channel_selected_parent_version=2,
            service_channel_first_parent_version=1,service_channel_map_binding_version=1)
        self.assertTrue(selected_parent_evidence(**q)[0])
        for kind in ('missing','unsettled','span','map','owner','unselected'):
            bad=copy.deepcopy(q)
            if kind=='missing':bad['rows'].pop(1)
            elif kind=='unsettled':bad['rows'][1]['settled']=0
            elif kind=='span':bad['events'][0]['span']=1000000
            elif kind=='map':bad['rows'][1]['new']=bad['rows'][0]['new']
            elif kind=='owner':bad['rows'][1]['parent']+=1
            else:bad['expected']['pcm_body_media_update_version']=0
            self.assertFalse(selected_parent_evidence(**bad)[0],kind)

    def test_record_loss_duplicate_index_or_wrong_event_identity_fails(self):
        for mutation in ('missing','duplicate','index','effective','revision'):
            q=copy.deepcopy(fixture())
            if mutation=='missing':q['rows'].pop(1)
            elif mutation=='duplicate':q['rows'][1]=q['rows'][0]
            elif mutation=='index':q['rows'][1]['index']=0
            else:q['changes'][1][mutation]+=1
            self.assertFalse(selected_parent_evidence(**q)[0],mutation)

    def test_capture_fault_pending_wrong_owner_or_map_fails(self):
        for key,value in (('parent',2),('child',2),('installation',2),('role',1),('handle',8),
                          ('result',-7),('failed',1),('approved',0),('settled',0),
                          ('old','07000000000000000000'),('new',transition(7)['new'])):
            q=copy.deepcopy(fixture());q['rows'][1][key]=value
            self.assertFalse(selected_parent_evidence(**q)[0],key)
        q=copy.deepcopy(fixture());q['history'][0]['effective']+=1
        self.assertFalse(selected_parent_evidence(**q)[0])

    def test_full_half_open_event_span_and_selection_start(self):
        q=copy.deepcopy(fixture());event=q['events'][0]
        event['remote']=event['effective'];event['remote_fine']=0
        self.assertTrue(selected_parent_evidence(**q)[0])
        event['remote']-=1;event['remote_fine']=124
        self.assertFalse(selected_parent_evidence(**q)[0])
        event['remote']=transition(2)['effective']-48;event['remote_fine']=0
        self.assertTrue(selected_parent_evidence(**q)[0]) # exact end at next effective instant
        event['span']+=1;self.assertFalse(selected_parent_evidence(**q)[0])
        event['remote']+=100;self.assertFalse(selected_parent_evidence(**q)[0])

    def test_wrap30_and_pending_future_are_not_unsigned_time_guesses(self):
        q=copy.deepcopy(fixture());shift=(1<<30)-48000
        for r in q['rows']+q['history']+q['pinned']:r['effective']=(r['effective']+shift)%2**30
        # changes share dictionaries with events; transform each only once.
        seen=set()
        for r in q['events']+q['changes']:
            if id(r) in seen:continue
            seen.add(id(r));r['remote']=(r['remote']+shift)%2**30;r['effective']=(r['effective']+shift)%2**30
        self.assertTrue(selected_parent_evidence(**q)[0])
        q['events'][-1]['live']=q['events'][0]['live']
        self.assertFalse(selected_parent_evidence(**q)[0])

    def test_hole_or_over_capacity_never_certifies_unobserved_tail(self):
        q=copy.deepcopy(fixture());q['parent']['latest']=9
        self.assertFalse(selected_parent_evidence(**q)[0])
        q=copy.deepcopy(fixture());q['rows']*=2
        self.assertFalse(selected_parent_evidence(**q)[0])

    def test_full_board_record_shape_version_and_matching_change_are_required(self):
        old=native_sed_map(bytes.fromhex(transition(2)['new'])).hex()
        new=native_sed_map(bytes.fromhex(transition(3)['new'])).hex()
        raw=evidence(plan=old,live=old)
        previous=raw.split(b'[AUDIOCTRL] STARTUP_EVENT_MAP ')[-1].split(b'\n',1)[0]
        current=raw.split(b'[AUDIOCTRL] CURRENT_MAP ',1)[1].split(b'\n',1)[0]
        newer=current.replace(b'revision=2 effective=48000',b'revision=3 effective=49430').replace(old.encode(),new.encode())
        raw=raw.replace(b'changes=0 kept=0',b'changes=1 kept=1').replace(b'switches=0',b'switches=1')
        raw=raw.replace(current,newer).replace(b'latest=2 count=2',b'latest=3 count=3')
        ident='version=1 parent=1 child=1 role=0 handle=3 installation=9'
        lease=(f'[AUDIOCTRL] FIRST_MAP_BIND {ident} valid=1 bound_parent=1 acb=0 head=2 revision=2 effective=48000 '
               f'begin=48820 begin_fine=20 remote=48820 remote_fine=20 span=6000 ref=2 age=100 map={old} irq=0\n').encode()
        pin=parent_line(1,2,48000).replace('PARENT_MAP_TRANSITION','FIRST_PARENT_MAP').encode()
        raw=raw.replace(b'[AUDIOCTRL] FIRST_EVENT_MAP ',parent_line(1,3,49430).encode()+pin+lease+b'[AUDIOCTRL] FIRST_EVENT_MAP ')
        raw+=b'[AUDIOCTRL] BEFORE_TRANSITION_MAP '+previous.replace(b'sample=7',b'sample=0')+b'\n'
        raw+=b'[AUDIOCTRL] TRANSITION_MAP '+newer+b'\n'
        selected=parent_line(1,3,49430).replace('PARENT_MAP_TRANSITION','SELECTED_PARENT_MAP').replace(' result=',' index=0 result=').encode()
        good=board(raw+selected,DECLARED)
        self.assertTrue(good['observation_complete'],good['checks'])
        self.assertFalse(board(raw,DECLARED)['observation_complete'])
        self.assertFalse(board(raw+selected,EXPECTED)['observation_complete'])
        for before,after in ((b'index=0',b'index=1'),(b'result=0',b'result=-7'),
                             (b'settled=1',b'settled=0'),(b'irq=0',b'irq=1')):
            self.assertFalse(board(raw+selected.replace(before,after),DECLARED)['observation_complete'])
        self.assertFalse(board(raw+selected+selected,DECLARED)['observation_complete'])


if __name__=='__main__':unittest.main()
