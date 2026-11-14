import copy
import unittest
from empty_update_evidence import board,pair,HEADER,APPLIED,NATIVE,WIRE,decode_indication,progress,PROGRESS,WAIT,PARENT,END,ARBITER,ATTEMPT,CURSOR,RETRY,cursor_retry_supported
from test_parameter_evidence import packets,trace
from pcm_profile import expected_wire


def fixture(role):
    identity=dict(parent=1,child=1,role=role,handle=3,installation=2)
    emit=lambda tag,fields,q:('[AUDIOCTRL] '+tag+' '+' '.join(f'{k}={q[k]}' for k in fields)+'\r\n').encode()
    data=b'[AUDIOCTRL] SERVICE_CHANNEL_RETIRED generation=1 fault=0 owner_fault=0 native=0 tx=0 rx=0 associated=0 queued=0 inflight=0 term_queued=1 term_ack=1 term_rx=0 term_failed=0 rx_used=0 txpd=0 buffers=0 irq=0\r\n'
    for i in range(3):data+=trace(role,*packets(i),generation=1,epoch=1,sequence=i+1,origin=1 if not i else 2 if role==0 else 3)
    h=dict(zip(HEADER,(1,1,1,role,2,1,0,0,0,0,'empty-ISO-phase-only')))
    data+=emit('IOB_UPDATE_EMPTY',HEADER,h)
    old=expected_wire(100);origin=0
    for i,last in enumerate((20,45)):
        offset=81 if i==0 else 79;instant=(int.from_bytes(old[2:6],'little')+(last-origin)*80)&((1<<30)-1)
        new=old[:2]+((instant+offset)&((1<<30)-1)).to_bytes(4,'little')+old[6:]
        q=dict(version=1,parent=1,epoch=1,role=role,index=i,sequence=i+1,tag=i+1,result=0,applied=1,parent_close=0,
            old_revision=i+1,new_revision=i+2,committed=i+2,origin=last+1,rx_epoch=i+1,completed_us=1000+1000*i,
            radio_us=1100+1000*i,valid_before=30+30*i,valid_after=31+30*i,rx_held=0,tx_held=0,schedule_held=0,irq=0)
        n=dict(version=1,index=i,handle=3,installation=2,lease=i+1,last_old=last,event=last+1,tick=2000+2000*i,fine=0,
            old_period=80,new_period=80,programmed_us=900+1000*i,published=1,configured=1,verified=1,fault=0,
            packet_before=20+30*i,packet_after=21+30*i,tx_before=10+30*i,tx_after=22+30*i,rx_before=10+30*i,rx_after=22+30*i,
            map_revision=1,effective=0,map_verified=1,span_us=6000 if not role else 6500,map='ffffffffffffffffff0f',irq=0)
        ind=bytes((i+1,old[0],old[1]))+instant.to_bytes(4,'little')+offset.to_bytes(2,'little')
        w=dict(version=1,index=i,label=packets(i+1)[0].hex(),old=old.hex(),new=new.hex(),indication=ind.hex(),irq=0)
        data+=emit('IOB_UPDATE_APPLIED',APPLIED,q)+emit('IOB_UPDATE_NATIVE',NATIVE,n)+emit('IOB_UPDATE_WIRE',WIRE,w)
        old=new;origin=last+1
    return data,identity,expected_wire(100).hex()


def receipt_fixture(role=0):
    data,identity,wire=fixture(role)
    emit=lambda tag,fields,q:('[AUDIOCTRL] '+tag+' '+' '.join(f'{k}={q[k]}' for k in fields)+'\r\n').encode()
    for i,last in enumerate((20,45)):
        q=dict(zip(PROGRESS,(3,i,i+1,10,15,6,0,6,0,0,0)))
        data+=emit('IOB_UPDATE_PROGRESS',PROGRESS,q)
        for phase in (0,1):
            q={k:0 for k in PARENT};q.update(version=1,index=i,sequence=i+1,phase=phase,observed=1,
                step=13,sampled_us=11+phase,parent=1,head=1,first_head=1,selected=1,first_revision=1,
                expected='00'*10,selected_map='00'*10)
            data+=emit('IOB_UPDATE_PARENT',PARENT,q)
            q=dict(zip(END,(1,i,i+1,phase,1,2,i+1,last-1 if not phase else last+2,
                last-2 if not phase else last+1,1,(800 if not phase else 950)+1000*i,0)))
            data+=emit('IOB_UPDATE_END',END,q)
        for step in range(10):data+=emit('IOB_UPDATE_WAIT',WAIT,dict(zip(WAIT,(1,i,i+1,step,0,0,0,0,0,0))))
    return data,identity,wire


def map_fixture(role):
    data,identity,wire=receipt_fixture(role)
    data=data.replace(b'IOB_UPDATE_PROGRESS version=3',b'IOB_UPDATE_PROGRESS version=4')
    for i in (0,1):
        q={k:0 for k in ARBITER};q.update(version=1,index=i,sequence=i+1)
        if not role:q.update(observed=1,parent=1,scope=1,procedure=i+2,serial=i+2,ended=1,
            deferred=1,restores=1,started_us=100+1000*i,deadline_us=5000+1000*i,released_us=980+1000*i)
        data+=('[AUDIOCTRL] IOB_UPDATE_MAP_ARBITER '+' '.join(f'{k}={q[k]}' for k in ARBITER)+'\r\n').encode()
    return data,identity,wire


def attempt_fixture(role):
    data,identity,wire=map_fixture(role)
    data=data.replace(b'IOB_UPDATE_PROGRESS version=4',b'IOB_UPDATE_PROGRESS version=5')
    emit=lambda tag,fields,q:('[AUDIOCTRL] '+tag+' '+' '.join(f'{k}={q[k]}' for k in fields)+'\r\n').encode()
    for i,last in enumerate((20,45)):
        q=dict(version=1,index=i,sequence=i+1,observed=1,stage=10,result=0,retained=1,groups=last-1,last_old=last,
            request_period=80,request_tick=2000+2000*i,request_event=last+1,request_fine=0,
            publication=7,future=14,future_result=0,mismatch=0,seen=7,irq=0)
        data+=emit('IOB_UPDATE_ATTEMPT',ATTEMPT,q)
        for side in (0,1):
            c=dict(version=1,index=i,sequence=i+1,side=side,period=80,tick=1000+2000*i,duration8=5750,duration12=5750,
                event=last-1,fine=0,processed=last-2,pending=side,pending_period=80 if side else 0,
                pending_tick=q['request_tick'] if side else 0,pending_event=last+1 if side else 0,pending_fine=0,irq=0)
            data+=emit('IOB_UPDATE_CURSOR',CURSOR,c)
    return data,identity,wire


def retry_fixture(role,retried,processed=False):
    data,identity,wire=attempt_fixture(role)
    data=data.replace(b'IOB_UPDATE_PROGRESS version=5',b'IOB_UPDATE_PROGRESS version='+str(7 if processed else 6).encode())
    emit=lambda tag,fields,q:('[AUDIOCTRL] '+tag+' '+' '.join(f'{k}={q[k]}' for k in fields)+'\r\n').encode()
    for i,last in enumerate((20,45)):
        r=dict(version=1,index=i,sequence=i+1,count=int(retried),deadline_us=5000+1000*i,first_deadline_us=5000+1000*i if retried else 0,irq=0)
        data+=emit('IOB_UPDATE_RETRY',RETRY,r)
        at={k:0 for k in ATTEMPT};at.update(version=1,index=i,sequence=i+1)
        if retried:at.update(observed=1,stage=9,result=-7,groups=last-6,last_old=last,request_period=80,
            request_tick=2000+2000*i,request_event=last+1,publication=7,future=3,future_result=-7,mismatch=288,seen=1)
        if retried and processed:at.update(groups=last-1,mismatch=1024)
        data+=emit('IOB_UPDATE_RETRY_ATTEMPT',ATTEMPT,at)
        for side in (0,1):
            c={k:0 for k in CURSOR};c.update(version=1,index=i,sequence=i+1,side=side)
            if retried:c.update(period=80,tick=680+2000*i+side*160,duration8=5750,duration12=5750,event=last-5+side*2,processed=last-6)
            if retried and processed:c.update(tick=1000+2000*i,event=last-1,processed=last-3+side)
            data+=emit('IOB_UPDATE_RETRY_CURSOR',CURSOR,c)
    return data,identity,wire


class EmptyUpdates(unittest.TestCase):
    def test_same_period_real_phase_both_roles_not_pcm_acceptance(self):
        results={role:board(*fixture(role)) for role in (0,1)}
        for x in results.values():self.assertTrue(x['observation_pass'],x);self.assertFalse(x['full_acceptance'])
        self.assertTrue(pair(results))

    def test_missing_duplicate_or_malformed_records_fail(self):
        data,identity,wire=fixture(0)
        for raw in (b'',data+data,data.replace(b' verified=1',b' verified=bad'),data.replace(b' used=2',b' used=1'),
                    data.replace(b'IOB_UPDATE_NATIVE',b'OTHER',1),data.replace(b' fault=0',b' fault=0 fault=0',1)):
            with self.subTest(raw=raw[-80:]):self.assertFalse(board(raw,identity,wire)['observation_pass'])

    def test_pending_not_actual_or_stale_identity_fails(self):
        data,identity,wire=fixture(0)
        for old,new in ((b' verified=1',b' verified=0'),(b' map_verified=1',b' map_verified=0'),
                        (b' result=0 applied=1',b' result=-3 applied=0'),(b' rx_held=0',b' rx_held=1'),
                        (b' valid_after=31',b' valid_after=30'),(b' installation=2',b' installation=3'),
                        (b' old_period=80',b' old_period=160'),(b' overflow=0',b' overflow=1'),
                        (b' committed=3',b' committed=2'),(b' rx_epoch=2',b' rx_epoch=1')):
            with self.subTest(old=old):self.assertFalse(board(data.replace(old,new),identity,wire)['observation_pass'])

    def test_wire_and_original_open_must_agree(self):
        data,identity,wire=fixture(0)
        self.assertFalse(board(data,identity,expected_wire(101).hex())['observation_pass'])
        for a,b in ((b'5100 irq=0',b'5000 irq=0'),(b' label=',b' missing_label=')):
            self.assertFalse(board(data.replace(a,b),identity,wire)['observation_pass'])

    def test_pair_needs_actual_event_and_map_not_local_revision_alone(self):
        a,b=board(*fixture(0)),board(*fixture(1));self.assertTrue(pair({0:a,1:b}))
        for key,value in (('event',22),('effective',1),('map','feffffffffffffffff0f')):
            changed=copy.deepcopy(b);changed['native'][0][key]=value
            self.assertFalse(pair({0:a,1:changed}))
        self.assertFalse(pair({0:a}));b['observation_pass']=False;self.assertFalse(pair({0:a,1:b}))

    def test_bounded_wait_diagnostics_are_separate_from_acceptance(self):
        emit=lambda tag,fields,q:('[AUDIOCTRL] '+tag+' '+' '.join(f'{k}={q[k]}' for k in fields)+'\r\n').encode()
        p=dict(zip(PROGRESS,(1,0,1,10,4,6,0,4,-4,0,0)))
        raw=emit('IOB_UPDATE_PROGRESS',PROGRESS,p)
        for step in range(10):
            q=dict(zip(WAIT,(1,0,1,step,11,20,3,2,-4,0)))
            raw+=emit('IOB_UPDATE_WAIT',WAIT,q)
        self.assertTrue(progress(raw)['complete'])
        self.assertEqual(progress(raw)['records'][0]['native_checkpoint'],4)
        self.assertFalse(progress(b'')['available'])
        for a,b in ((b'saturated=0',b'saturated=1'),(b'first_us=11',b'first_us=21'),
                    (b'busy=2',b'busy=4'),(b'step=9',b'step=8'),(b'guard1=4',b'guard1=7')):
            self.assertFalse(progress(raw.replace(a,b))['complete'])
        data,identity,wire=fixture(0)
        self.assertFalse(board(data+raw,identity,wire)['observation_pass']) # guard failure contradicts verified
        # Generate matching two-job diagnostics for the real positive fixture.
        good=b''
        for i in range(2):
            v=dict(p,index=i,sequence=i+1,native_checkpoint=15,guard1=6,result1=0)
            good+=emit('IOB_UPDATE_PROGRESS',PROGRESS,v)
            for step in range(10):
                v=dict(zip(WAIT,(1,i,i+1,step,11,20,3,2,-4,0)))
                good+=emit('IOB_UPDATE_WAIT',WAIT,v)
        self.assertTrue(board(data+good,identity,wire)['observation_pass'])
        bad=board(data+good.replace(b'saturated=0',b'saturated=1'),identity,wire)
        self.assertTrue(bad['installation_observation_pass'])
        self.assertFalse(bad['observation_pass'])
        # No new success by adding diagnostics to an invalid installation.
        self.assertFalse(board(data.replace(b'verified=1',b'verified=0')+raw,identity,wire)['observation_pass'])

    def test_version2_parent_guard_witness_requires_both_owned_phases(self):
        emit=lambda tag,fields,q:('[AUDIOCTRL] '+tag+' '+' '.join(f'{k}={q[k]}' for k in fields)+'\r\n').encode()
        q=dict(zip(PROGRESS,(2,0,1,10,4,6,0,4,-7,0,0)))
        raw=emit('IOB_UPDATE_PROGRESS',PROGRESS,q)
        for phase in (0,1):
            v={k:0 for k in PARENT};v.update(version=1,index=0,sequence=1,phase=phase,observed=1,
                step=13 if not phase else 12,result=0 if not phase else -7,sampled_us=11+phase,
                parent=1,head=1+phase,first_head=1,selected=1,first_revision=1,
                expected='00'*10,selected_map='00'*10)
            raw+=emit('IOB_UPDATE_PARENT',PARENT,v)
        for step in range(10):raw+=emit('IOB_UPDATE_WAIT',WAIT,dict(zip(WAIT,(1,0,1,step,0,0,0,0,0,0))))
        self.assertTrue(progress(raw)['complete'])
        for a,b in ((b'phase=1',b'phase=0'),(b'connection_fsm=0',b'connection_fsm=3'),
                    (b'step=12',b'step=14'),(b'guard1=4',b'guard1=6'),
                    (b'phase=1 observed=1',b'phase=1 observed=0'),(b'expected=0000',b'expected=zz00')):
            self.assertFalse(progress(raw.replace(a,b))['complete'])
        self.assertFalse(progress(raw.replace(b'IOB_UPDATE_PARENT',b'MISSING_PARENT',1))['complete'])

    def test_version3_requires_actual_end_receipt_after_programming(self):
        data,identity,wire=receipt_fixture()
        self.assertTrue(board(data,identity,wire)['observation_pass'])
        for a,b in ((b'normal=1 captured_us=950',b'normal=1 captured_us=899'),
                    (b'next=22 event=21',b'next=21 event=20'),
                    (b'normal=1 captured_us=800',b'normal=1 captured_us=960'),
                    (b'phase=1 parent=1 installation=2 lease=1',b'phase=1 parent=1 installation=2 lease=2'),
                    (b'IOB_UPDATE_END',b'MISSING_END')):
            self.assertFalse(board(data.replace(a,b,1),identity,wire)['observation_pass'])

    def test_version4_finite_map_lease_is_not_open_or_transport_retirement(self):
        for role in (0,1):self.assertTrue(board(*map_fixture(role))['observation_pass'])
        data,identity,wire=map_fixture(0)
        for a,b in ((b'held=0 ended=1',b'held=1 ended=1'),(b'ended=1 deferred=1',b'ended=2 deferred=1'),
                    (b'deferred=1 restores=1',b'deferred=1 restores=0'),(b'released_us=980',b'released_us=949'),
                    (b'queued_held=0',b'queued_held=1'),(b'scope=1 procedure=2',b'scope=2 procedure=2'),
                    (b'IOB_UPDATE_MAP_ARBITER',b'MISSING_ARBITER')):
            self.assertFalse(board(data.replace(a,b,1),identity,wire)['observation_pass'])

    def test_version5_original_publication_diagnostics_do_not_relax_installation(self):
        for role in (0,1):self.assertTrue(board(*attempt_fixture(role))['observation_pass'])
        data,identity,wire=attempt_fixture(0)
        for a,b in ((b'IOB_UPDATE_ATTEMPT',b'MISSING_ATTEMPT'),(b'IOB_UPDATE_CURSOR',b'MISSING_CURSOR'),
                    (b'observed=1 stage=10',b'observed=1 stage=9'),(b'mismatch=0 seen=7',b'mismatch=256 seen=7'),
                    (b'mismatch=0 seen=7',b'mismatch=0 seen=3'),(b'request_event=21',b'request_event=22'),
                    (b'pending=1 pending_period=80',b'pending=1 pending_period=160')):
            self.assertFalse(board(data.replace(a,b,1),identity,wire)['observation_pass'])
        self.assertFalse(board(data.replace(b' configured=1',b' configured=0',1),identity,wire)['observation_pass'])

    def test_version6_frozen_target_cursor_retry_is_bounded_and_proven(self):
        for role in (0,1):
            for retried in (False,True):self.assertTrue(board(*retry_fixture(role,retried))['observation_pass'])
        data,identity,wire=retry_fixture(0,True)
        for a,b in ((b'count=1 deadline_us=5000',b'count=0 deadline_us=5000'),
                    (b'first_deadline_us=5000',b'first_deadline_us=5001'),
                    (b'mismatch=288 seen=1',b'mismatch=289 seen=1'),
                    (b'result=-7 retained=0',b'result=-7 retained=1'),
                    (b'IOB_UPDATE_RETRY_ATTEMPT',b'MISSING_RETRY_ATTEMPT'),
                    (b'IOB_UPDATE_RETRY_CURSOR',b'MISSING_RETRY_CURSOR')):
            self.assertFalse(board(data.replace(a,b,1),identity,wire)['observation_pass'])
        # Changing only the frozen first target cannot be hidden by a valid final install.
        first=data.index(b'IOB_UPDATE_RETRY_ATTEMPT')
        changed=data[:first]+data[first:].replace(b'request_tick=2000',b'request_tick=2001',1)
        self.assertFalse(board(changed,identity,wire)['observation_pass'])

    def test_version7_pinned_processed_bookkeeping_needs_program_cursor_anchor(self):
        for role in (0,1):
            self.assertTrue(board(*retry_fixture(role,True,True))['observation_pass'])
            self.assertTrue(board(*retry_fixture(role,False,True))['observation_pass'])
        data,identity,wire=retry_fixture(0,True,True)
        old=data.replace(b'IOB_UPDATE_PROGRESS version=7',b'IOB_UPDATE_PROGRESS version=6')
        self.assertFalse(board(old,identity,wire)['observation_pass'])
        first=data.index(b'IOB_UPDATE_RETRY_ATTEMPT')
        bad=data[:first]+data[first:].replace(b'groups=19',b'groups=18',1)
        self.assertFalse(board(bad,identity,wire)['observation_pass'])
        a=dict(observed=1,stage=9,result=-7,retained=0,publication=7,future=3,future_result=-7,seen=1,
            mismatch=0x400,groups=16,last_old=30,request_event=31,request_tick=50901)
        x=dict(period=80,tick=49780,event=17,fine=0,processed=14,duration8=5750,duration12=5750,pending=0)
        y=dict(x,processed=15)
        self.assertFalse(cursor_retry_supported(a,x,y,6))
        self.assertTrue(cursor_retry_supported(a,x,y,7))
        for a_change,y_change in (({},dict(processed=13)),({},dict(processed=16)),
            (dict(groups=0),{}),(dict(retained=1),{}),(dict(future=10),{}),
            (dict(mismatch=0x402),{}),({},dict(fine=1))):
            self.assertFalse(cursor_retry_supported(dict(a,**a_change),x,dict(y,**y_change),7))
        both=dict(y,event=19,tick=49940)
        self.assertTrue(cursor_retry_supported(dict(a,mismatch=0x520),x,both,7))
        self.assertFalse(cursor_retry_supported(dict(a,mismatch=0x520),x,dict(both,tick=49941),7))
        wrapx=dict(x,processed=65535);wrapy=dict(y,processed=0)
        self.assertTrue(cursor_retry_supported(dict(a,groups=65537,last_old=65560,request_event=(65560+1)&65535),wrapx,wrapy,7))
        self.assertFalse(cursor_retry_supported(dict(a,groups=1),wrapx,wrapy,7))

    def test_indication_exact_length_reserved_and_30bit(self):
        for raw in ('','00'*8,'10'+'00'*8,'000000000000400000'):
            with self.subTest(raw=raw),self.assertRaises(ValueError):decode_indication(raw)

    def test_early_output_or_missing_actual_retirement_fails(self):
        data,identity,wire=fixture(0);line,tail=data.split(b'\n',1)
        for raw in (tail,tail+line+b'\n',data.replace(b' txpd=0',b' txpd=1',1)):
            self.assertFalse(board(raw,identity,wire)['observation_pass'])


if __name__=='__main__':unittest.main()
