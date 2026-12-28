"""Synthetic counterexamples and one optional, pinned DUE UART regression."""
from hashlib import sha256
import json
from pathlib import Path
import re
import unittest
from wake_budget_evidence import logical_tail_sites
from business_review_evidence import (business_review_observation, calculate, decode_wire, frame_us,
                                      linked_business_review, map_review, periodic_extent, single_body_possible)
from pcm_profile import expected_wire, campaign_profile
from test_service_timing_evidence import selected_build


def line(tag,**fields):
    return '[AUDIOCTRL] '+tag+' '+' '.join(f'{k}={v}' for k,v in fields.items())+'\n'


def fixture(role=0):
    wire=expected_wire(10000,psk4m=True,pcm1440=True,logical_id=3,margin_mode='first1',service_timing=True)
    resource=dict(slot=0,first_direction=role,tx_max=1440,buffer=1528,
        pdus0=12 if role else 2,pdus1=2 if role else 12,sdus0=12 if role else 2,sdus1=2 if role else 12,
        group=80,phase_us=2500,advance=role*4,anchor_us=8000,reference_us=6000,
        source_bound_us=3000,host_bound_us=3000,clock_error_us=0,security_ready=1,
        max_sdu=1440,max_pdu=1447,mic=4,parent_ticks=80,parent_busy=8,
        guard_before=1000,guard_after=500,ready_phase_us=250,jitter_us=0,cutoff_us=-1000,irq=0)
    businesses=[dict(slot=0,direction=d,enabled=1,rate=48000,bits=24,channels=1,periods=1,
        p0=10000,p1=0,p2=0,p3=0,deadline_us=100000,sink_us=60000,bandwidth=0,security=1,irq=0) for d in range(2)]
    quote=dict(period0=10000,period1=10000,bytes0=1440,bytes1=1440,frame0_us=1404,frame1_us=1404,
        first=14,second=13,event=27,nse=1,bn0=1,bn1=1,reserve_us=5875+role*500,horizon_us=10000,
        bound0_us=73750,bound1_us=73750)
    text=line('RADIO_REVIEW_SCOPE',version=1,parent=7,reviews=1,samples=1,omitted=0,unavailable=0,
        input_error=0,busy=0,max_us=500,bounds_verified=0,execute=0,irq=0)
    text+=line('RADIO_REVIEW',slot=0,parent=7,epoch=3,revision=3,resource=3,result=0,fresh=1,reference=10,
        start_us=10000,end_us=10500,until_us=110000,candidates=2,selected=0,execute=0,irq=0)
    text+=line('RADIO_REVIEW_WIRE',slot=0,result=0,bytes=56,wire=wire.hex(),irq=0)
    text+=line('RADIO_REVIEW_INPUT',**resource)
    text+=''.join(line('RADIO_BUSINESS',**b) for b in businesses)
    zeros={k:0 for k in quote}
    text+=line('RADIO_REVIEW_ROW',slot=0,candidate=1,evaluated=1,admitted=0,reasons=(1<<11)|(1<<4)|(1<<3),
        calls=1,feasible=0,model=-11,stage=5,decision=11,**zeros,proofs=0,irq=0)
    text+=line('RADIO_REVIEW_ROW',slot=0,candidate=2,evaluated=1,admitted=0,reasons=(1<<10)|(1<<4),
        calls=1,feasible=1,model=0,stage=0,decision=10,**quote,proofs=0,irq=0)
    return text.encode(),wire,resource,businesses,quote


def lease_fixture(role,version):
    raw,wire,*_=fixture(role)
    raw=raw.replace(b'version=1 parent=',f'version={version} parent='.encode())
    for candidate in (1,2):
        raw+=line('RADIO_TX_LEASE',slot=0,candidate=candidate,result=-4 if candidate==2 else -3,
            known=0,retire_us=0,take_us=0,callback_us=0,native_capacity=2,native_unavailable=0,
            public_capacity=8,public_unavailable=0,native_peak=0,public_peak=0,native_hold_us=0,
            public_hold_us=0,native_phase_us=0,public_phase_us=0,native_fits=0,public_fits=0,irq=0).encode()
        if version==3:
            raw+=line('RADIO_RX_LEASE',slot=0,candidate=candidate,result=-4 if candidate==2 else -3,
                known=0,records_per_event=0,native_hold_us=0,periodic_release_us=0,public_hold_us=0,irq=0).encode()
            for layer in range(3):
                raw+=line('RADIO_RX_POOL',slot=0,candidate=candidate,layer=layer,capacity=12,unavailable=0,
                    peak=0,hold_us=0,phase_us=0,fits=0,irq=0).encode()
    return raw,wire


class BusinessReview(unittest.TestCase):
    def test_group_period_alone_does_not_establish_one_pdu(self):
        layouts=[dict(version=1,linked=1,type_index=1,mic=4)]*2
        for role in (0,1):
            _,wire,res,b,_=fixture(role)
            w=dict(decode_wire(wire.hex()),first_pdu=327,second_pdu=167)
            for i,v in enumerate(b):
                v.update(periods=2,p0=5000,p1=10000,rate=16000 if i==role else 8000,bits=16)
            self.assertTrue(single_body_possible(w,res,b,layouts))
            self.assertFalse(single_body_possible(w,dict(res,max_pdu=326),b,layouts))
            self.assertFalse(single_body_possible(dict(w,second_pdu=166),res,b,layouts))
            self.assertFalse(single_body_possible(dict(w,first_flush=2),res,b,layouts))
            b[1-role].update(rate=48000,bits=24,channels=2)
            self.assertFalse(single_body_possible(dict(w,second_pdu=727),res,b,layouts))

    def test_strict_body_review_preserves_dispatch_unknown(self):
        from test_periodic_body_psk4m import build,trace
        for role in (0,1):
            # Reuse the 4 MHz periodic model. Synthetic rows, no device verdict.
            b=dict(build(role+1),radio_business_review_version=5,pcm_late_complete_version=0,
                   radio_native_review_version=2,radio_buffer_contract_version=1,radio_frame_contract_version=1)
            _,wire=trace(role)
            _,_,r,bc,q=fixture(role)
            legacy,prev=lease_fixture(role,3)
            rows=legacy.decode().splitlines()
            s=''.join(v+'\n' for v in rows if not v.startswith(('[AUDIOCTRL] RADIO_BUSINESS ',
                '[AUDIOCTRL] RADIO_REVIEW_INPUT ','[AUDIOCTRL] RADIO_REVIEW_ROW ')))
            s=s.replace(prev.hex(),wire.hex()).replace('version=3 parent=','version=5 parent=')
            r.update(tx_max=323,max_sdu=640,max_pdu=647,anchor_us=3125,reference_us=6500,
                     source_bound_us=500,host_bound_us=2000,clock_error_us=250,ready_phase_us=2625,jitter_us=2375)
            s+=line('RADIO_REVIEW_INPUT',**r)
            s+=line('RADIO_BUFFER_CONTRACT',version=1,slot=0,layout=0,result=0,mic=4,
                    phy0=331,native0=331,phy1=331,native1=331,capacity=1528,header_owner_known=0,
                    scope='lengths-not-framing-or-airtime-proof',irq=0)
            for i,contract in enumerate(bc):
                s+=line('RADIO_BUSINESS',**dict(contract,rate=16000,bits=16,schema=2,origin=1))
                s+=line('RADIO_TIMING_INPUT',slot=0,direction=i,origin=1,specified=15,complete_bound_us=2000,
                        delivery_response_us=2000,consume_response_us=1000,clock_error_us=250,irq=0)
                s+=line('RADIO_FRAME_LAYOUT',version=1,slot=0,direction=i,layout_version=1,
                        linked=1,type_index=1,mic=4,owner_verified=0,execute=0,irq=0)
                s+=line('RADIO_FRAME_EXTENT',version=1,slot=0,candidate=2,direction=i,sdu=320,pdu_limit=327,
                        data=320,body=323,pdu=327,body_mic=327,phy=331,outer=4,fragments=1,irq=0)
            q.update(bytes0=320,bytes1=320,frame0_us=350,frame1_us=350,first=4,second=4,event=8,
                     reserve_us=3500+500*role,bound0_us=69850+500*role,bound1_us=70350-500*role)
            for cid in (1,2):
                valid=cid-1
                s+=line('RADIO_REVIEW_ROW',slot=0,candidate=cid,evaluated=1,admitted=0,
                    reasons=1040 if valid else 152,calls=1,feasible=valid,model=0 if valid else -8,
                    stage=0 if valid else 7,decision=10 if valid else 7,
                    **(q if valid else dict.fromkeys(q,0)),proofs=0,irq=0)
                s+=line('RADIO_TIMING_RESULT',slot=0,candidate=cid,valid=valid,reason=0 if valid else 8,
                    direction=0,sdu=0,min0_us=-3125*valid,max0_us=-775*valid,min1_us=-2625*valid,max1_us=-275*valid,
                    poll_limit_us=2000,poll_result=-4 if valid else -3,irq=0)
            def observe(text,build=b):
                return business_review_observation(text.encode(),7,role,wire,version=5,buffer_version=1,
                    frame_version=1,native_version=2,periodic_build=build)
            result=observe(s)
            self.assertTrue(result['observation_pass'],result)
            self.assertFalse(result['execution_authorized'])
            self.assertEqual(result['samples'][1]['timing']['poll_result'],-4)
            self.assertEqual(result['samples'][0]['rejection']['reason'],'completion')
            for old,new in (('reasons=1040','reasons=1296'),('model=0 stage=0','model=0 stage=7'),
                            ('valid=1 reason=0 direction=0 sdu=0','valid=1 reason=0 direction=1 sdu=1'),
                            (f'sdus{role}=2',f'sdus{role}=1'),('tx_max=323','tx_max=2044'),
                            ('poll_limit_us=2000','poll_limit_us=2001'),('poll_result=-4','poll_result=0'),
                            ('poll_result=-3',''),('host_bound_us=2000','host_bound_us=3000'),
                            ('delivery_response_us=2000','delivery_response_us=1999'),
                            ('reason=8 direction=0','reason=8 direction=1'),('version=5 parent','version=4 parent')):
                self.assertIn(old,s)
                self.assertFalse(observe(s.replace(old,new))['observation_pass'])
            for bad in (None,dict(b,pcm_body_host_budget_us=2125),dict(b,pcm_late_complete_version=1),
                        dict(b,pcm_service_timing_policy=dict(b['pcm_service_timing_policy'],physical_bound_verified=0))):
                self.assertFalse(observe(s,bad)['observation_pass'])
            # Move only the accepted anchor. Both candidates now miss
            # completion. Never synthesize a quote, frame or lease from failure.
            early=wire[:15]+(2000).to_bytes(3,'little')+wire[18:]
            failed=[]
            for v in s.splitlines():
                if v.startswith('[AUDIOCTRL] RADIO_FRAME_EXTENT '):continue
                if v.startswith('[AUDIOCTRL] RADIO_REVIEW_ROW '):
                    if 'candidate=1 ' in v:row=v
                    else:v=row.replace('candidate=1 ','candidate=2 ').replace('reasons=152 ','reasons=144 ')
                if v.startswith('[AUDIOCTRL] RADIO_TIMING_RESULT '):
                    if 'candidate=1 ' in v:timing=v
                    else:v=timing.replace('candidate=1 ','candidate=2 ')
                failed.append(v.replace('candidate=2 result=-4','candidate=2 result=-3'))
            failed=('\n'.join(failed)+'\n').replace(wire.hex(),early.hex()).replace('anchor_us=3125','anchor_us=2000')
            for rate,limit in ((16000,323),(8000,163)):
                # The peer still needs 323 B. It cannot cause a local overflow.
                for gap in (0,1):
                    for flag in (0,1):
                        text=failed.replace('direction=0 enabled=1 rate=16000',f'direction=0 enabled=1 rate={rate}')
                        text=text.replace('tx_max=323',f'tx_max={limit-gap}').replace('reasons=144 ',f'reasons={144+256*flag} ')
                        result=business_review_observation(text.encode(),7,role,early,version=5,
                            buffer_version=1,frame_version=1,native_version=2,periodic_build=b)
                        self.assertEqual(result['observation_pass'],gap==flag,(role,rate,gap,flag,result['errors']))
                        self.assertFalse(result['execution_authorized'])
            # Last-source setup takes precedence over a simultaneous
            # completion timeout. False SDU locations must not survive.
            both=early[:18]+(6000).to_bytes(3,'little')+early[21:]
            text=failed.replace(early.hex(),both.hex()).replace('reference_us=6500','reference_us=6000')
            text=text.replace('valid=0 reason=8','valid=0 reason=7')
            for i in (0,1):
                altered=text.replace('candidate=2 valid=0 reason=7 direction=0 sdu=0',
                                     f'candidate=2 valid=0 reason=7 direction=0 sdu={i}')
                result=business_review_observation(altered.encode(),7,role,both,version=5,
                    buffer_version=1,frame_version=1,native_version=2,periodic_build=b)
                self.assertEqual(result['observation_pass'],i==0,result['errors'])
            # In both roles the second opportunity leaves 2025 us to completion.
            args=(decode_wire(wire.hex()),dict(r,host_bound_us=2025),
                [dict(v,rate=16000,bits=16,origin=1,specified=15,delivery_response_us=2000,
                      consume_response_us=1000) for v in bc],2)
            layout=[dict(version=1,linked=1,type_index=1,mic=4)]*2
            self.assertTrue(calculate(*args,frame_layouts=layout))
            why={}
            self.assertIsNone(calculate(*args,frame_layouts=layout,strict=True,rejection=why))
            self.assertEqual(why,dict(reason='completion',direction=1,sdu=0,complete_us=3125,delivery_us=3125))

    def test_strict_psk_input_before_first_service_rejection(self):
        layouts=[dict(version=1,linked=1,type_index=1,mic=4)]*2
        for role in (0,1):
            _,wire,r,b,_=fixture(role)
            w=decode_wire(wire.hex())
            r.update(source_bound_us=500,host_bound_us=2000,clock_error_us=250,ready_phase_us=2625,jitter_us=2375)
            for v in b:v.update(channels=2,p0=5000,deadline_us=30000,sink_us=10000,origin=1,
                                specified=15,delivery_response_us=2000,consume_response_us=1000)
            checked={};why={}
            def rejected():
                self.assertIsNone(calculate(w,r,b,2,frame_layouts=layouts,strict=True,
                                            rejection=why,checked_input=checked))
            rejected()
            self.assertEqual(checked,dict(tx_body=1443))
            self.assertEqual(why,dict(reason='source_setup',direction=0,sdu=1,latest_submit_us=-500,cutoff_us=-1000))
            r.update(buffer=1450)
            rejected()
            self.assertEqual(checked,{})  # earlier storage failure cannot borrow the preceding result
            for d,prefix in enumerate(('first_','second_')):
                w[prefix+'pdu']=327 if d==role else 167
                w[prefix+'sdu']=320 if d==role else 160
                w[prefix+'max_time']=4
                b[d^role].update(rate=32000 if d==role else 8000,bits=16,channels=1,p0=10000)
            w.update(event_interval=8,anchor_delay_us=2000,reference_delay_us=6500)
            r.update(max_sdu=640,max_pdu=647,tx_max=322,anchor_us=2000,reference_us=6500,buffer=1528)
            why.clear();rejected()
            self.assertEqual(why['reason'],'completion')
            self.assertEqual(checked,dict(tx_body=323))  # 640 B in two fragments, not 643 or peer's 163

    def test_sparse_vendor_catalog_and_source_cutoff(self):
        # Only the internal translated wire is from 309. Rows below are test
        # vectors, not replacement records for the historical missing review.
        raw,old,res,business,quote=fixture(1)
        wire=bytes.fromhex('080038bd000050001a007d007d000100000000000024f5ad5bf5ad5b00f54001'
                           '14102700710247394a830611f12b0000f12b000001016807')
        raw=raw.split(b'[AUDIOCTRL] RADIO_REVIEW_INPUT')[0].replace(old.hex().encode(),wire.hex().encode())
        res.update(phase_us=5000,tx_max=320,max_sdu=640,max_pdu=647,anchor_us=0,reference_us=0)
        raw+=line('RADIO_REVIEW_INPUT',**res).encode()
        for b in business:
            b.update(rate=16000,bits=16)
            raw+=line('RADIO_BUSINESS',**b).encode()
        for cid,reason,rc,stage,decision in ((1,280,-13,6,8),(3,144,-8,7,7)):
            raw+=line('RADIO_REVIEW_ROW',slot=0,candidate=cid,evaluated=1,admitted=0,reasons=reason,
                calls=1,feasible=0,model=rc,stage=stage,decision=decision,**dict.fromkeys(quote,0),proofs=0,irq=0).encode()
        def check(data,version=2):
            return business_review_observation(data,7,1,wire,catalog_version=version)
        review=check(raw)
        self.assertTrue(review['observation_pass'],review)
        self.assertFalse(review['execution_authorized'])
        self.assertEqual(review['samples'][1]['rejection'],dict(reason='source_setup',direction=0,
            latest_submit_us=3250,cutoff_us=-1000,frame_us=[1382,1382],ticks=[13,13]))
        for version in (1,True,2.0,'2',0,3):
            self.assertFalse(check(raw,version)['observation_pass'])
        for bad in (raw.replace(b'candidate=3',b'candidate=2'),raw.replace(b'candidate=1',b'candidate=3'),
                    raw.replace(b'model=-8 stage=7',b'model=-13 stage=6')):
            self.assertFalse(check(bad)['observation_pass'])
        # Supplying a synthetic time contract is only an arithmetic control.
        d=decode_wire(wire.hex())
        d.update(anchor_delay_us=10000,reference_delay_us=6000)
        res.update(anchor_us=10000,reference_us=6000)
        self.assertEqual(calculate(d,res,business,3,1),dict(period0=10000,period1=10000,bytes0=320,bytes1=320,
            frame0_us=1382,frame1_us=1382,first=13,second=13,event=26,nse=1,bn0=1,bn1=1,reserve_us=6250,
            horizon_us=10000,bound0_us=75750,bound1_us=75750))
        self.assertEqual(frame_us(3,324),1354)
        for invalid in (0,4,True,3.0):
            with self.assertRaises(ValueError):frame_us(invalid,324)

    def test_periodic_extent_independent_boundaries(self):
        layout=dict(version=1,linked=1,type_index=1,mic=4)
        self.assertEqual(periodic_extent(320,167,layout),dict(sdu=320,pdu_limit=167,data=160,
            body=163,pdu=167,body_mic=167,phy=171,outer=4,fragments=2))
        self.assertEqual(periodic_extent(320,327,layout)['fragments'],1)
        self.assertEqual(periodic_extent(320,326,layout)['fragments'],2)
        self.assertEqual(periodic_extent(1,327,layout)['phy'],12)  # no fictitious full-quota padding
        for linked in (0,1):
            for index in (0,1):
                for mic in (0,4):
                    view=periodic_extent(320,167,dict(version=1,linked=linked,type_index=index,mic=mic))
                    self.assertEqual(view['phy']-view['body'],2*linked+2*index+mic)
        for bad in (dict(layout,version=2),dict(layout,linked=True),dict(layout,mic=2)):
            with self.assertRaises(ValueError):periodic_extent(320,167,bad)
        for sdu,pdu in ((0,167),(4096,167),(320,7),(4095,8),(320,2048)):
            with self.assertRaises(ValueError):periodic_extent(sdu,pdu,layout)

    def test_short_body_needs_full_negotiated_slot_evidence(self):
        for role in (0,1):
            raw,timed,r,bc,q=fixture(role)
            # Combine the 320-byte accepted PDU quota with the existing
            # fixture's service timing fields. Demand only 160 bytes.
            wire=expected_wire(10000,psk4m=True,logical_id=3)
            wire=wire[:15]+timed[15:21]+wire[21:]
            s=''.join(raw.decode().splitlines(True)[:3]).replace(timed.hex(),wire.hex())
            s+=line('RADIO_REVIEW_INPUT',**dict(r,tx_max=323,max_sdu=640,max_pdu=647))
            for d in (0,1):
                s+=line('RADIO_BUSINESS',**dict(bc[d],rate=8000,bits=16))
                s+=line('RADIO_FRAME_LAYOUT',version=1,slot=0,direction=d,layout_version=1,
                        linked=1,type_index=1,mic=4,owner_verified=0,execute=0,irq=0)
            for cid,cost,ticks in ((1,1474,13),(2,197,3)):
                for d in (0,1):
                    s+=line('RADIO_FRAME_EXTENT',version=1,slot=0,candidate=cid,direction=d,
                            sdu=160,pdu_limit=327,data=320,body=163,pdu=167,body_mic=167,
                            phy=171,outer=4,fragments=1,irq=0)
                q.update(bytes0=160,bytes1=160,frame0_us=cost,frame1_us=cost,
                         first=ticks,second=ticks,event=2*ticks,reserve_us=2500+ticks*250+500*role)
                s+=line('RADIO_REVIEW_ROW',slot=0,candidate=cid,evaluated=1,admitted=0,reasons=28,
                        calls=1,feasible=1,model=0,stage=0,decision=3,**q,proofs=0,irq=0)
            def observe(text):
                return business_review_observation(text.encode(),7,role,wire,frame_version=1,native_version=2)
            result=observe(s)
            self.assertTrue(result['observation_pass'],result)
            self.assertFalse(result['execution_authorized'])
            for cid in (1,2):
                prefix=f'candidate={cid} evaluated=1 admitted=0 reasons='
                self.assertFalse(observe(s.replace(prefix+'28',prefix+'24'))['observation_pass'])

    def test_explicit_frame_record_roundtrip_and_rejections(self):
        for role in (0,1):
            raw,wire,*_=fixture(role)
            declarations=''.join(line('RADIO_FRAME_LAYOUT',version=1,slot=0,direction=d,layout_version=1,
                linked=1,type_index=1,mic=4,owner_verified=0,execute=0,irq=0) for d in (0,1)).encode()
            extents=''.join(line('RADIO_FRAME_EXTENT',version=1,slot=0,candidate=2,direction=d,
                sdu=1440,pdu_limit=1447,data=1440,body=1443,pdu=1447,body_mic=1447,phy=1451,
                outer=4,fragments=1,irq=0) for d in (0,1)).encode()
            full=raw+declarations+extents
            result=business_review_observation(full,7,role,wire,frame_version=1)
            self.assertTrue(result['observation_pass'],result)
            self.assertTrue(result['checks']['independent_periodic_frame_contract'])
            # The previous observer accepted the model even without the
            # fixed COMPLETE_PDU blocker. Replay it only as a legacy result.
            for n in (1,True,2):
                self.assertFalse(business_review_observation(full,7,role,wire,
                    frame_version=1,native_version=n)['observation_pass'])
            limited=full.replace(b'reasons=2072 ',b'reasons=2076 ').replace(b'reasons=1040 ',b'reasons=1044 ')
            now=business_review_observation(limited,7,role,wire,frame_version=1,native_version=1)
            self.assertTrue(now['observation_pass'],now)
            self.assertTrue(now['checks']['native_batch_and_complete_pdu_accounted'])
            # Same contents, two review versions. v2 compares local native
            # input with BODY (1443), neither PCM (1440) nor PHY (1451).
            def body(record):
                return business_review_observation(record,7,role,wire,frame_version=1,native_version=2)['observation_pass']
            self.assertFalse(body(limited))
            short=limited.replace(b'reasons=1044 ',b'reasons=276 ').replace(b'decision=10 ',b'decision=8 ')
            self.assertTrue(body(short.replace(b'tx_max=1440 ',b'tx_max=1442 ')))
            self.assertFalse(body(short.replace(b'tx_max=1440 ',b'tx_max=1443 ')))
            self.assertTrue(body(limited.replace(b'tx_max=1440 ',b'tx_max=1443 ')))
            self.assertFalse(business_review_observation(short,7,role,wire,frame_version=1,native_version=1)['observation_pass'])
            self.assertFalse(now['execution_authorized'])
            self.assertFalse(business_review_observation(limited.replace(b'reasons=2076 ',b'reasons=2072 '),
                7,role,wire,frame_version=1,native_version=1)['observation_pass'])
            self.assertFalse(result['execution_authorized']);self.assertFalse(result['physical_bound_verified'])
            # Old schema must not silently reinterpret new frame evidence.
            self.assertFalse(business_review_observation(full,7,role,wire)['observation_pass'])
            for bad in (raw+declarations,full+extents,raw+declarations*2+extents,
                full.replace(b'body=1443',b'body=1440'),full.replace(b'owner_verified=0',b'owner_verified=1'),
                full.replace(b'phy=1451',b'phy=1447'),full.replace(b'layout_version=1',b'layout_version=2'),
                full.replace(b'fragments=1',b'fragments=2'),full.replace(b'linked=1',b'linked=0',1),
                full.replace(b'layout_version=1',b'layout_version=0')):
                self.assertFalse(business_review_observation(bad,7,role,wire,frame_version=1)['observation_pass'])

    def test_opaque_frame_schema_keeps_historical_semantics(self):
        raw,wire,*_=fixture()
        declarations=''.join(line('RADIO_FRAME_LAYOUT',version=1,slot=0,direction=d,layout_version=0,
            linked=0,type_index=0,mic=0,owner_verified=0,execute=0,irq=0) for d in (0,1)).encode()
        self.assertTrue(business_review_observation(raw,7,0,wire)['observation_pass'])
        self.assertTrue(business_review_observation(raw+declarations,7,0,wire,frame_version=1)['observation_pass'])
        self.assertFalse(business_review_observation(raw+declarations,7,0,wire,frame_version=1,native_version=2)['observation_pass'])
        self.assertFalse(business_review_observation(raw,7,0,wire,frame_version=1)['observation_pass'])
        self.assertFalse(business_review_observation(raw+declarations.replace(b'mic=0',b'mic=4'),7,0,wire,frame_version=1)['observation_pass'])
        base=dict(selected_build(),service_channel_audit=True,radio_frame_contract_version=1)
        self.assertEqual(campaign_profile({'a':base,'b':base}),(10000,1440,False))
        for value in (True,0,2,'1'):
            with self.assertRaises(ValueError):campaign_profile({'a':base,'b':dict(base,radio_frame_contract_version=value)})

    def test_map_cli_path_rechecks_same_uart_wire_and_keeps_phy_unknown(self):
        import hashlib,json,tempfile,copy
        from pathlib import Path
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(prefix='ws63-buffer-observer-') as tmp:
            root=Path(tmp);expected={};maps=dict(pair=dict(observation_pass=True),boards={},inputs={});data={}
            for role,sn in enumerate(('23121301','23121305')):
                raw,wire=lease_fixture(role,3)
                raw+=line('RADIO_BUFFER_CONTRACT',version=1,slot=0,layout=1,result=0,mic=4,
                    phy0=1451,native0=1444,phy1=1451,native1=1444,capacity=1528,
                    header_owner_known=0,scope='lengths-not-framing-or-airtime-proof',irq=0).encode()
                data[sn]=raw;(root/(sn+'.uart.bin')).write_bytes(raw)
                expected[sn]=dict(selected_build(),node=role+1,service_channel_audit=True,
                    radio_business_review_version=3,radio_buffer_contract_version=1)
                maps['boards'][sn]=dict(header=dict(parent=7,role=role),plan=dict(wire=wire.hex()))
                h=hashlib.sha256(raw).hexdigest();maps['inputs'][sn]=dict(raw_sha256=h,selected_sha256=h)
            (root/'campaign.json').write_text(json.dumps(dict(expected_boards=expected)))
            target=root/'map.json';target.write_text(json.dumps(maps))
            def boot(uart,campaign,role):return data[uart.name.removesuffix('.uart.bin')],dict(has_failure_or_exception=False)
            with patch('channel_map_evidence.campaign',return_value=maps),patch('secure_pcm_evidence.campaign_boot_epoch',side_effect=boot):
                q=map_review(root,target);self.assertTrue(q['observation_pass'],q)
                self.assertFalse(q['physical_bound_verified']);self.assertFalse(q['execution_authorized'])
                forged=copy.deepcopy(maps);forged['pair']['observation_pass']=False;target.write_text(json.dumps(forged))
                with self.assertRaises(ValueError):map_review(root,target)
                target.write_text(json.dumps(maps));(root/'23121301.uart.bin').write_bytes(data['23121301']+b'x')
                with self.assertRaises(ValueError):map_review(root,target)
                (root/'23121301.uart.bin').write_bytes(data['23121301'])
                data['23121301']=data['23121301']+b'x' # selected boot differs even if raw hash still matches
                with self.assertRaises(ValueError):map_review(root,target)

    def test_native_buffer_contract_preserves_full_phy_and_old_semantics(self):
        for role in (0,1):
            raw,wire=lease_fixture(role,3)
            raw=raw.replace(b'buffer=1528',b'buffer=1444')
            declaration=line('RADIO_BUFFER_CONTRACT',version=1,slot=0,layout=1,result=0,mic=4,
                phy0=1451,native0=1444,phy1=1451,native1=1444,capacity=1444,
                header_owner_known=0,scope='lengths-not-framing-or-airtime-proof',irq=0).encode()
            self.assertFalse(business_review_observation(raw,7,role,wire,version=3)['observation_pass'])
            r=business_review_observation(raw+declaration,7,role,wire,version=3,buffer_version=1)
            self.assertTrue(r['observation_pass'],r)
            self.assertEqual(r['samples'][1]['recomputed']['frame0_us'],1404)
            self.assertFalse(r['execution_authorized']);self.assertFalse(r['physical_bound_verified'])
            self.assertFalse(business_review_observation(raw+declaration,7,role,wire,version=3)['observation_pass'])
            self.assertFalse(business_review_observation(raw,7,role,wire,version=3,buffer_version=1)['observation_pass'])
            for before,after in ((b'layout=1',b'layout=0'),(b'native0=1444',b'native0=1440'),
                (b'phy1=1451',b'phy1=1444'),(b'header_owner_known=0',b'header_owner_known=1'),
                (b'capacity=1444',b'capacity=1443'),(b'result=0',b'result=-11')):
                bad=raw+declaration.replace(before,after)
                self.assertFalse(business_review_observation(bad,7,role,wire,version=3,buffer_version=1)['observation_pass'])
            self.assertFalse(business_review_observation(raw+declaration*2,7,role,wire,version=3,buffer_version=1)['observation_pass'])

    def test_buffer_revision_and_independent_capacity_boundary(self):
        _,wire,r,b,_=fixture(0);r['buffer']=1444;w=decode_wire(wire.hex())
        self.assertIsNone(calculate(w,r,b,2))
        q=calculate(w,r,b,2,buffer_layout=1)
        self.assertEqual((q['frame0_us'],q['first'],q['second']),(1404,14,13))
        r['buffer']=1443;self.assertIsNone(calculate(w,r,b,2,buffer_layout=1))
        base=dict(selected_build(),service_channel_audit=True,radio_buffer_contract_version=1)
        self.assertEqual(campaign_profile({'a':base,'b':base}),(10000,1440,False))
        for value in (True,0,2,'1'):
            with self.assertRaises(ValueError):campaign_profile({'a':base,'b':dict(base,radio_buffer_contract_version=value)})
        with self.assertRaises(ValueError):campaign_profile({'a':dict(base,service_channel_audit=False),'b':dict(base,service_channel_audit=False)})

    def test_v4_completion_origin_keeps_unspecified_response_unknown(self):
        for role in (0,1):
            raw,wire=lease_fixture(role,3);raw=raw.replace(b'version=3 parent=',b'version=4 parent=')
            quote=fixture(role)[-1];lines=[]
            for row in raw.decode().splitlines():
                if row.startswith('[AUDIOCTRL] RADIO_BUSINESS '):row=row.replace(' irq=0',' schema=2 origin=1 irq=0')
                if row.startswith('[AUDIOCTRL] RADIO_REVIEW_ROW slot=0 candidate=2 '):
                    row=row.replace('feasible=1 model=0 stage=0','feasible=0 model=-4 stage=7')
                    import re
                    for k in quote:row=re.sub(r'\b'+k+r'=\d+',k+'=0',row)
                if row.startswith(('[AUDIOCTRL] RADIO_TX_LEASE slot=0 candidate=2 ', '[AUDIOCTRL] RADIO_RX_LEASE slot=0 candidate=2 ')):
                    row=row.replace('result=-4','result=-3')
                lines.append(row+'\n')
            raw=''.join(lines).encode()
            for d in range(2):raw+=line('RADIO_TIMING_INPUT',slot=0,direction=d,origin=1,specified=0,
                complete_bound_us=3000,delivery_response_us=0,consume_response_us=0,clock_error_us=0,irq=0).encode()
            for candidate in (1,2):raw+=line('RADIO_TIMING_RESULT',slot=0,candidate=candidate,valid=0,
                reason=10 if candidate==2 else 0,direction=0,sdu=0,min0_us=0,max0_us=0,min1_us=0,max1_us=0,irq=0).encode()
            r=business_review_observation(raw,7,role,wire,version=4)
            self.assertTrue(r['observation_pass'],r);self.assertTrue(r['samples'][1]['timing_unknown'])
            self.assertFalse(r['full_acceptance']);self.assertFalse(r['execution_authorized'])
            # Same bytes per SDU, twice the rate. Missing Host bounds keep
            # timing UNKNOWN alongside the 5ms-only batch exclusion.
            stereo=raw.replace(b'channels=1 periods=1 p0=10000',b'channels=2 periods=1 p0=5000')
            stereo=stereo.replace(b'deadline_us=100000 sink_us=60000',b'deadline_us=30000 sink_us=10000')
            self.assertFalse(business_review_observation(stereo,7,role,wire,version=4,native_version=1)['observation_pass'])
            stereo=stereo.replace(b'reasons=2072 ',b'reasons=2076 ').replace(b'reasons=1040 ',b'reasons=1044 ')
            report=business_review_observation(stereo,7,role,wire,version=4,native_version=1)
            self.assertTrue(report['observation_pass'],report)
            self.assertTrue(report['samples'][1]['timing_unknown'])
            self.assertFalse(report['execution_authorized'])
            for bad in (raw.replace(b'reason=10',b'reason=0'),raw.replace(b'min0_us=0',b'min0_us=1'),
                        raw.replace(b'schema=2',b'schema=1'),raw.replace(b'origin=1',b'origin=0'),
                        raw.replace(b'specified=0',b'specified=16'),raw.replace(b'complete_bound_us=3000',b'complete_bound_us=3001'),
                        raw.replace(b'feasible=0 model=-4',b'feasible=1 model=0'),raw+raw.splitlines(keepends=True)[-1]):
                self.assertFalse(business_review_observation(bad,7,role,wire,version=4)['observation_pass'],bad)
        b=dict(selected_build(),service_channel_audit=True,pcm_delivery_semantics_version=1,
            pcm_receive_budget_version=1,pcm_playout_tracking_experiment=False,radio_business_review_version=4)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        native=dict(b,radio_frame_contract_version=1,radio_native_review_version=1)
        self.assertEqual(campaign_profile({'a':native,'b':native}),(10000,1440,False))
        body_review=dict(native,radio_native_review_version=2)
        with self.assertRaises(ValueError):campaign_profile({'a':body_review,'b':body_review})
        for field,value in [('radio_native_review_version',True),('radio_native_review_version',0),
                            ('radio_frame_contract_version',0)]:
            with self.assertRaises(ValueError):
                campaign_profile({'a':native,'b':dict(native,**{field:value})})
        with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,radio_business_review_version=3)})
        with self.assertRaises(ValueError):campaign_profile({'a':dict(b,pcm_receive_budget_version=0),'b':dict(b,pcm_receive_budget_version=0)})

    def test_completion_axis_uses_periodic_phase_not_each_arrival(self):
        _,raw,resource,business,_=fixture();wire=decode_wire(raw.hex())
        for b in business:b.update(origin=1,specified=15,delivery_response_us=100,consume_response_us=250)
        r=calculate(wire,resource,business,2)
        self.assertEqual((r['bound0_us'],r['bound1_us']),(70404,72154))
        self.assertEqual(r['completion_phases'],dict(min0_us=-8000,max0_us=-3596,min1_us=-6250,max1_us=-1846))
        for b in business:b['sink_us']=8100
        self.assertIsNone(calculate(wire,resource,business,2)) # exact availability at first due

    def test_shared_tail_thunk_requires_real_invocations_and_bounded_setup(self):
        code=[(0x100,'jal','ra,120 <owner+0x20>'),(0x104,'jal','ra,120 <owner+0x20>'),
            (0x108,'ret',''),(0x120,'mv','a0,s1'),(0x122,'j','800 <callee>')]
        sites,thunks=logical_tail_sites(code,'callee')
        self.assertEqual(sites,[0x100,0x104]);self.assertEqual(len(thunks),2)
        for op,arg in [('sw','a0,0(s1)'),('addi','sp,sp,-16'),('mv','ra,s1'),
                       ('jalr','a5'),('bnez','a0,122 <owner+0x22>')]:
            bad=code[:3]+[(0x120,op,arg)]+code[4:]
            self.assertEqual(logical_tail_sites(bad,'callee')[0],[0x122])
        self.assertEqual(logical_tail_sites(code[1:],'callee')[0],[0x104])
        self.assertEqual(logical_tail_sites(code[:2]+[(0x108,'mv','a1,s2')]+code[3:],'callee')[0],[0x122])
        large=code[:3]+[(0x120,'lui','a5,0x9'),(0x122,'add','a5,a5,s1'),
            (0x124,'lw','a1,1960(a5)'),(0x128,'lhu','a0,2040(a5)'),(0x12c,'j','800 <callee>')]
        self.assertEqual(logical_tail_sites(large,'callee')[0],[0x100,0x104])
        too_long=large[:-1]+[(0x12a,'mv','a2,s1'),large[-1]]
        self.assertEqual(logical_tail_sites(too_long,'callee')[0],[0x12c])
    def test_independent_complete_budget_and_role_advance(self):
        for role in (0,1):
            raw,wire,resource,business,quote=fixture(role)
            self.assertEqual(calculate(decode_wire(wire.hex()),resource,business,2),quote)
            self.assertIsNone(calculate(decode_wire(wire.hex()),resource,business,1))
            result=business_review_observation(raw,7,role,wire)
            self.assertTrue(result['observation_pass'],result)
            self.assertFalse(result['execution_authorized']);self.assertFalse(result['physical_bound_verified'])
            self.assertFalse(result['full_acceptance'])

    def test_no_admission_from_arithmetic_or_uncalibrated_bounds(self):
        raw,wire,*_=fixture()
        changes=[(b'proofs=0',b'proofs=31'),(b'feasible=1 model=0',b'feasible=0 model=0'),
            (b'fresh=1',b'fresh=0'),(b'parent=7 epoch=3',b'parent=8 epoch=3'),
            (b'resource=3',b'resource=4'),(b'bounds_verified=0',b'bounds_verified=1'),
            (b'selected=0',b'selected=1'),(b'execute=0',b'execute=1'),(b'bound0_us=73750',b'bound0_us=60000'),
            (b'reserve_us=5875',b'reserve_us=5375'),(b'first=14',b'first=13'),
            (b'bytes0=1440',b'bytes0=320'),(b'host_bound_us=3000',b'host_bound_us=1000'),
            (b'pdus0=2',b'pdus0=0'),(b'irq=0',b'irq=1'),(b'max_us=500',b'max_us=499'),
            (b'candidate=1 evaluated=1',b'candidate=2 evaluated=1')]
        for old,new in changes:
            self.assertIn(old,raw)
            self.assertFalse(business_review_observation(raw.replace(old,new,1),7,0,wire)['observation_pass'],old)
        for tag in ('RADIO_REVIEW_SCOPE','RADIO_REVIEW','RADIO_REVIEW_WIRE','RADIO_REVIEW_INPUT','RADIO_BUSINESS','RADIO_REVIEW_ROW'):
            row=next(l for l in raw.splitlines(keepends=True) if l.startswith(('[AUDIOCTRL] '+tag+' ').encode()))
            for bad in (raw+row,raw.replace(row,b'',1),raw.replace(row,row.replace(b' irq=0',b' irq=0 irq=0'),1)):
                self.assertFalse(business_review_observation(bad,7,0,wire)['observation_pass'],tag)

    def test_native_batch_scope(self):
        for role in (0,1):
            raw,wire,resource,business,quote=fixture(role)
            # Byte offsets in the canonical 56B ESTABLISH, not C offsets.
            for i,field in ((14,'events'),(52,'first_flush'),(53,'second_flush')):
                changed=wire[:i]+bytes([2])+wire[i+1:]
                parsed=decode_wire(changed.hex())
                self.assertEqual(parsed[field],2)
                expected=quote.copy()
                if field=='events':
                    expected.update(nse=2,reserve_us=9250+500*role)
                    self.assertIsNone(calculate(dict(parsed,events=3),resource,business,2))
                else:
                    expected['bound%d_us'%(role^(i-52))]+=10000
                self.assertEqual(calculate(parsed,resource,business,2),expected)
                data=raw.replace(wire.hex().encode(),changed.hex().encode())
                data=data.replace(b'reasons=2072 ',b'reasons=2076 ')
                for k,v in expected.items():
                    data=data.replace(f'{k}={quote[k]} '.encode(),f'{k}={v} '.encode())
                self.assertFalse(business_review_observation(data,7,role,changed,native_version=1)['observation_pass'])
                data=data.replace(b'reasons=1040 ',b'reasons=20 ').replace(b'decision=10 ',b'decision=2 ')
                report=business_review_observation(data,7,role,changed,native_version=1)
                self.assertTrue(report['observation_pass'],report)
                self.assertFalse(report['execution_authorized'])

    def test_actual_pcm_change_recomputes_count_and_resource_rejection(self):
        _,wire,r,b,_=fixture(1);r.update(max_sdu=4095,max_pdu=2043,buffer=2047)
        for d in b:d.update(channels=2,p0=5000,deadline_us=30000,sink_us=10000)
        q=calculate(decode_wire(wire.hex()),r,b,2)
        self.assertIsNotNone(q);self.assertEqual((q['bytes0'],q['bytes1'],q['bn0'],q['bn1'],q['nse']),(1440,1440,2,2,2))
        self.assertEqual(q['reserve_us'],9750)
        r['pdus1']=1;self.assertIsNone(calculate(decode_wire(wire.hex()),r,b,2))
        r['pdus1']=2;r['buffer']=1450;self.assertIsNone(calculate(decode_wire(wire.hex()),r,b,2))

    def test_revisions_require_exact_types_and_pair(self):
        b=dict(selected_build(),radio_business_review_version=1)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for version in (True,2,0,'1'):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,radio_business_review_version=version)})

    def test_actual_link_edges_required_not_symbol_presence(self):
        def fn(name,calls):
            return '100 <'+name+'>:\n'+''.join(f' {256+4*i:x}: 00000000 jal ra,800 <{call}>\n' for i,call in enumerate(calls))+' 1f0: 8082 ret\n\n'
        edges={'work_open':['review_business'], 'review_business':['ws63_native_tx_capacity_get']*2+
            ['ws63_radio_planner_review','ws63_native_llcp_parent_validate','ws63_radio_planner_finish'],
            'ws63_native_tx_capacity_get':[], 'ws63_radio_planner_review':['audio_radio_review'],
            'audio_radio_review':['evaluate'],'evaluate':[],
            'ws63_radio_candidate_query':['audio_iob_business_measure','audio_iob_tx_lease_measure'],'audio_iob_business_measure':[],
            'ws63_radio_planner_finish':[],'radio_review_report':['radio_review_wire','radio_lease_report'],'radio_review_wire':[],
            'radio_lease_report':[],'audio_iob_tx_lease_measure':['audio_iob_resource_measure']*2,'audio_iob_resource_measure':[]}
        assembly=''.join(fn(n,c) for n,c in edges.items())
        self.assertTrue(all(linked_business_review(assembly)['checks'].values()))
        for bad in (assembly.replace('<audio_iob_business_measure>\n','<missing>\n',1),
                    assembly.replace('1f0: 8082 ret','1f0: 00000000 jal ra,800 <malloc>',3),
                    assembly.replace('<audio_iob_tx_lease_measure>\n','<missing>\n',1)):
            with self.assertRaises(ValueError):linked_business_review(bad)
        edges['radio_review_report'].append('radio_buffer_report')
        edges['radio_buffer_report']=['audio_iob_buffer_measure']*2
        edges['audio_iob_business_measure']=['audio_iob_buffer_measure']
        edges['audio_iob_plan_build']=['audio_iob_buffer_measure'];edges['audio_iob_buffer_measure']=[]
        assembly=''.join(fn(n,c) for n,c in edges.items())
        self.assertTrue(all(linked_business_review(assembly,buffer_version=1)['checks'].values()))
        for caller in ('radio_buffer_report','audio_iob_business_measure','audio_iob_plan_build'):
            bad=edges.copy();bad[caller]=[]
            with self.assertRaises(ValueError):linked_business_review(''.join(fn(n,c) for n,c in bad.items()),buffer_version=1)
        edges['radio_review_report'].append('radio_frame_report');edges['radio_frame_report']=[]
        edges['ws63_radio_candidate_query'].append('audio_iob_periodic_extent_get')
        edges['audio_iob_business_measure'].append('audio_iob_periodic_extent_get');edges['audio_iob_periodic_extent_get']=[]
        self.assertTrue(all(linked_business_review(''.join(fn(n,c) for n,c in edges.items()),buffer_version=1,frame_version=1)['checks'].values()))
        for caller,target in (('radio_review_report','radio_frame_report'),
            ('ws63_radio_candidate_query','audio_iob_periodic_extent_get'),('audio_iob_business_measure','audio_iob_periodic_extent_get')):
            bad={k:list(v) for k,v in edges.items()};bad[caller].remove(target)
            with self.assertRaises(ValueError):linked_business_review(''.join(fn(n,c) for n,c in bad.items()),buffer_version=1,frame_version=1)
        for value in (True,2,'1'):
            with self.assertRaises(ValueError):linked_business_review(assembly,frame_version=value)

    def test_v2_requires_unknown_cross_group_bounds_not_zero_time_success(self):
        for role in (0,1):
            raw,wire,*_=fixture(role);raw=raw.replace(b'version=1 parent=',b'version=2 parent=')
            rows=[]
            for candidate in (1,2):
                rows.append(line('RADIO_TX_LEASE',slot=0,candidate=candidate,result=-4 if candidate==2 else -3,
                    known=0,retire_us=0,take_us=0,callback_us=0,native_capacity=2,native_unavailable=0,
                    public_capacity=8,public_unavailable=0,native_peak=0,public_peak=0,native_hold_us=0,
                    public_hold_us=0,native_phase_us=0,public_phase_us=0,native_fits=0,public_fits=0,irq=0).encode())
            raw+=b''.join(rows)
            result=business_review_observation(raw,7,role,wire,version=2)
            self.assertTrue(result['observation_pass'],result)
            self.assertEqual(result['samples'][1]['lease']['status'],'UNKNOWN')
            self.assertFalse(business_review_observation(raw,7,role,wire,version=1)['observation_pass'])
            for bad in (raw+rows[0],raw.replace(rows[1],b''),raw.replace(b'known=0',b'known=7'),
                        raw.replace(b'native_fits=0',b'native_fits=1'),raw.replace(b'result=-4 known=',b'result=0 known='),
                        raw.replace(b'native_capacity=2',b'native_capacity=12')):
                self.assertFalse(business_review_observation(bad,7,role,wire,version=2)['observation_pass'])
        b=dict(selected_build(),radio_business_review_version=2)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))

    def test_v3_three_rx_pools_unknown_is_not_zero_residence_or_verified_snapshot(self):
        for role in (0,1):
            raw,wire=lease_fixture(role,3)
            result=business_review_observation(raw,7,role,wire,version=3)
            self.assertTrue(result['observation_pass'],result)
            self.assertEqual(result['samples'][1]['rx_lease']['status'],'UNKNOWN')
            self.assertEqual([p['layer'] for p in result['samples'][1]['rx_lease']['pools']],[0,1,2])
            self.assertFalse(result['samples'][1]['rx_lease']['complete_snapshot_verified'])
            for version in (1,2,4):
                self.assertFalse(business_review_observation(raw,7,role,wire,version=version)['observation_pass'])
            for tag in ('RADIO_RX_LEASE','RADIO_RX_POOL'):
                row=next(v for v in raw.splitlines(keepends=True) if v.startswith(('[AUDIOCTRL] '+tag+' ').encode()))
                for bad in (raw+row,raw.replace(row,b'',1),raw.replace(row,row.replace(b'irq=0',b'irq=0 irq=0'),1)):
                    self.assertFalse(business_review_observation(bad,7,role,wire,version=3)['observation_pass'])
            for old,new in ((b'records_per_event=0',b'records_per_event=1'),
                (b'periodic_release_us=0',b'periodic_release_us=2000'),(b'capacity=12',b'capacity=36'),
                (b'peak=0',b'peak=1'),(b'fits=0',b'fits=1'),(b'unavailable=0',b'unavailable=-1'),
                (b'layer=0',b'layer=1'),(b'known=0 records_per_event=',b'known=31 records_per_event=')):
                self.assertIn(old,raw)
                self.assertFalse(business_review_observation(raw.replace(old,new,1),7,role,wire,version=3)['observation_pass'],old)
            # Old versions must not silently accept the new RX record set.
            for version in (1,2):
                bad=raw.replace(b'version=3 parent=',f'version={version} parent='.encode())
                self.assertFalse(business_review_observation(bad,7,role,wire)['observation_pass'])
        b=dict(selected_build(),radio_business_review_version=3)
        self.assertEqual(campaign_profile({'a':b,'b':b}),(10000,1440,False))
        for version in (True,0,1,2,4,'3'):
            with self.assertRaises(ValueError):campaign_profile({'a':b,'b':dict(b,radio_business_review_version=version)})

    def test_v3_link_requires_real_three_pool_calls_and_frozen_reports(self):
        def fn(name,calls):
            return '100 <'+name+'>:\n'+''.join(f' {256+4*i:x}: 00000000 jal ra,800 <{call}>\n' for i,call in enumerate(calls))+' 1f0: 8082 ret\n\n'
        edges={'work_open':['review_business'], 'review_business':['ws63_native_tx_capacity_get']*2+
            ['ws63_radio_planner_review','ws63_native_llcp_parent_validate','ws63_radio_planner_finish'],
            'ws63_native_tx_capacity_get':[], 'ws63_radio_planner_review':['audio_radio_review'],
            'audio_radio_review':['evaluate'],'evaluate':[],
            'ws63_radio_candidate_query':['audio_iob_business_measure','audio_iob_tx_lease_measure','audio_iob_rx_lease_measure'],
            'audio_iob_business_measure':[],'ws63_radio_planner_finish':[],
            'radio_review_report':['radio_review_wire','radio_lease_report','radio_rx_lease_report'],'radio_review_wire':[],
            'radio_lease_report':[],'audio_iob_tx_lease_measure':['audio_iob_resource_measure']*2,
            'audio_iob_resource_measure':[],'audio_iob_rx_lease_measure':['audio_iob_resource_measure']*3,
            'radio_rx_lease_report':['radio_rx_pool_report']*3,'radio_rx_pool_report':[]}
        assembly=''.join(fn(n,c) for n,c in edges.items())
        self.assertTrue(all(linked_business_review(assembly,version=3)['checks'].values()))
        for owner,target in (('ws63_radio_candidate_query','audio_iob_rx_lease_measure'),
            ('audio_iob_rx_lease_measure','audio_iob_resource_measure'),('radio_review_report','radio_rx_lease_report'),
            ('radio_rx_lease_report','radio_rx_pool_report')):
            changed={k:list(v) for k,v in edges.items()};changed[owner].remove(target)
            with self.assertRaises(ValueError):linked_business_review(''.join(fn(n,c) for n,c in changed.items()),version=3)
        self.assertTrue(all(linked_business_review(assembly,version=4)['checks'].values()))
        for version in (True,1,5):
            with self.assertRaises(ValueError):linked_business_review(assembly,version=version)


class DueRadioReplay(unittest.TestCase):
    """Only the RADIO rows from a completed capture. No DUT operations."""

    def test_frozen_v5(self):
        base=Path(__file__).resolve().parents[2]/'artifacts/ws63-audio'
        trial=base/'control-relay-due-g305-20261217-r1'
        if not trial.exists():
            self.skipTest('archived DUE pair unavailable')
        def pinned(path,digest):
            raw=path.read_bytes()
            self.assertEqual(sha256(raw).hexdigest(),digest)
            return raw
        profiles=(
            ('23121305','ad7bcf6983a534d8292142c3058a3d82d7f8d0a4f9de6eef8dafacc027d5b20e',
             'd0c8f288c77de1aabca9118886735a5bcdf7f4cac9a95be9c95b0bef9ea5972e',
             'ea670c63630440ef2b31299be9e5871816b1374221b78e5e2abde4d4d2ba2586'),
            ('23121301','328562c5374d2db4253891bde8a9dfb9bc7e499e44c4d1ffa1bd8d9a265165f6',
             'f85a7e3c0261b902c88892d5759778f77f713444edc06ca0cf3e75492df12849',
             'a0ce48583bd0cb39cacd3d03ee662ec8902590c06e5f88e246bcf2eb03d67a4d'))
        peers=[]
        for role,(sn,uart_sha,manifest_sha,out_sha) in enumerate(profiles):
            data=pinned(trial/(sn+'.uart.bin'),uart_sha)
            manifest=json.loads(pinned(base/f'build-host-relay-due-node{role+1}-20261217/manifest.json',
                                       manifest_sha))
            # Anchor to the accepted transaction, never the candidate's own quote.
            ready,=re.findall(rb'(?m)^\[AUDIOCTRL\] SERVICE_CHANNEL_READY generation=1 epoch=1 role=([01]) '
                rb'handle=1 associated=3 tx=1 rx=1 observed_generation=1 status=\d+ irq=0 '
                rb'wire=([0-9a-f]{112}) map=([0-9a-f]{20})\r?$',data)
            plan,=re.findall(rb'(?m)^\[AUDIOCTRL\] PLAN_MAP version=1 parent=1 child=1 role=([01]) '
                rb'handle=1 installation=1 anchor=\d+ group=80 reservation=\d+ map=([0-9a-f]{20}) '
                rb'wire=([0-9a-f]{112}) irq=0\r?$',data)
            self.assertEqual(ready,(plan[0],plan[2],plan[1]))
            self.assertEqual(int(ready[0]),role)
            peers.append(ready[1:])
            radio=b''.join(line for line in data.splitlines(True) if line.startswith(b'[AUDIOCTRL] RADIO_'))
            self.assertEqual(len(radio.splitlines()),27)
            def audit(raw):
                result=business_review_observation(raw,1,role,bytes.fromhex(ready[1].decode()),
                    version=5,buffer_version=1,frame_version=1,native_version=2,periodic_build=manifest)
                self.assertFalse(result['execution_authorized'])
                return result
            result=audit(radio)
            self.assertTrue(result['observation_pass'])
            self.assertEqual(sha256(json.dumps(result,sort_keys=True).encode()).hexdigest(),out_sha)
            for old,new in ((f'sdus{role}=2',f'sdus{role}=1'),('reasons=1040','reasons=1296'),
                            ('model=0 stage=0','model=0 stage=7'),
                            ('valid=1 reason=0 direction=0 sdu=0','valid=1 reason=0 direction=1 sdu=1')):
                self.assertEqual(radio.count(old.encode()),1)
                self.assertFalse(audit(radio.replace(old.encode(),new.encode()))['observation_pass'])
        self.assertEqual(peers[0],peers[1])


if __name__=='__main__':unittest.main()
