"""Fail-closed composition evidence; actual QEMU runs are separate evidence."""
import copy
import unittest
from native_tx_contract import independent_review, layout_check, periodic_vector, VENDOR, COUNTERS


def normal():
    before=bytes([0xa5]*28);pd=bytearray(before)
    pd[0:2]=bytes(2);pd[8:12]=bytes(4);pd[2:4]=b'\x00\x80'
    pd[4:6]=(516).to_bytes(2,'little');pd[18]=0x82
    pd[22:24]=bytes(2);pd[24:26]=(0xa000|324).to_bytes(2,'little');pd[26:28]=b'\x00\xa0'
    seed=0x63fbb831;payload=bytearray()
    for _ in range(320):seed=(seed*1664525+1013904223)&0xffffffff;payload.append(seed>>24)
    return dict(passed=True,status=1,line=0,kind=2,length=320,raw=324,offset=516,captures=1,
        pd_before=before.hex(),pd_after=pd.hex(),pcm=payload.hex(),
        native_entries=[dict(name=n,pc=hex(0xa70000+2*i)) for i,n in enumerate(VENDOR)],
        em_accesses=[dict(op='W',address=0x49010044)])


class TxCompositionEvidence(unittest.TestCase):
    def single(self):
        row=normal();data=bytes.fromhex(row['pcm']);pd=bytearray.fromhex(row['pd_after'])
        pd[18]=0x80;pd[24:26]=(0xa000|327).to_bytes(2,'little')
        row.update(kind=66,arg=0,native_input_contract_version=3,sed168=0,restores=2,
            single_contract_version=1,retirement_join_version=1,rx_identity_version=1,framing_layout_version=1,
            direct_values=[1,1],framing_layout=[327,323,327,327,331,320,1],pair_values=[0,1,1,1,1,2,0,0],
            rx_identity=[99,94,5,5],sdu_completed=[1,99,(-14)&0xffffffff],
            pair_window=[99,500,2000,900,950,99,0,99,0,1000],length=323,raw=327,
            pcm=(bytes.fromhex('000a00')+data).hex(),pd_after=pd.hex())
        return row

    def native_counter_single(self):
        row=self.single();calls=[]
        def sample(wire,count,selector):
            rx=wire^0x1555555555
            if selector is None:
                group=wire//count+1
                raw=(group&65535).to_bytes(2,'little')+((group>>16)&0xffffffff).to_bytes(4,'little')+(group>>48).to_bytes(4,'little')
                return dict(name=COUNTERS[0],pc='0xa70400',args=[1,count,0xa68800],input_hex=raw.hex(),result=wire+count)
            raw=(wire&0xffffffff).to_bytes(4,'little')+bytes([(wire>>32)|128,165])+(rx&0xffffffff).to_bytes(4,'little')+bytes([(rx>>32)|128])
            return dict(name=COUNTERS[1],pc='0xa70500',args=[1,selector],input_hex=raw.hex(),result=rx if selector else wire)
        for count in (1,2):
            for wire in (0,2,65534,65536,0xfffffffe,0x100000000,(1<<39)-4,(1<<39)-2):
                calls.extend((sample(wire,count,0),sample(wire,count,1),sample(wire,count,None)))
        calls.extend((sample(99,1,None),sample(99,1,0),sample(99,1,None),sample(99,1,0)))
        row.update(counter_functions_version=1,counter_boundary_checks=16,counter_calls=calls)
        row['native_entries'] += [dict(name=v['name'],pc=v['pc']) for v in calls]
        return row

    def test_original_counters_require_explicit_scope_and_exact_boundary_calls(self):
        row=self.native_counter_single()
        self.assertTrue(independent_review(row,'secure',rx_identity_required=True,layout_required=True,counter_functions_required=True))
        self.assertFalse(independent_review(row,'secure'))
        self.assertFalse(independent_review(self.single(),'secure',counter_functions_required=True))
        for key in ('counter_functions_version','counter_boundary_checks','counter_calls'):
            bad=copy.deepcopy(row);bad.pop(key)
            self.assertFalse(independent_review(bad,'secure',counter_functions_required=True),key)
        for flag in (0,1,None):self.assertFalse(independent_review(row,'secure',counter_functions_required=flag))
        # Changing the reserved top SED bit does not change the39-bit value.
        bad=copy.deepcopy(row)
        for v in bad['counter_calls']:
            if v['name']==COUNTERS[1]:
                raw=bytearray.fromhex(v['input_hex']);raw[4]^=128;raw[10]^=128;v['input_hex']=raw.hex()
        self.assertTrue(independent_review(bad,'secure',counter_functions_required=True))

    def test_counter_result_identity_missing_trace_or_byte_changes_fail(self):
        row=self.native_counter_single()
        for i in range(len(row['counter_calls'])):
            for field,value in (('result',row['counter_calls'][i]['result']^1),('result',False),('pc','0xa60000')):
                bad=copy.deepcopy(row);bad['counter_calls'][i][field]=value
                self.assertFalse(independent_review(bad,'secure',counter_functions_required=True),(i,field))
        for i,offset in ((0,0),(1,6),(2,0),(47,0),(48,0),(51,0)):
            bad=copy.deepcopy(row);raw=bytearray.fromhex(bad['counter_calls'][i]['input_hex'])
            raw[offset]^=1;bad['counter_calls'][i]['input_hex']=raw.hex()
            self.assertFalse(independent_review(bad,'secure',counter_functions_required=True),(i,offset))
        for i in (0,1,2,47,48,51):
            bad=copy.deepcopy(row);bad['counter_calls'].pop(i)
            self.assertFalse(independent_review(bad,'secure',counter_functions_required=True))
        for key,value in (('counter_functions_version',True),('counter_boundary_checks',15),('captures',False)):
            bad=copy.deepcopy(row);bad[key]=value
            self.assertFalse(independent_review(bad,'secure',counter_functions_required=True))
        bad=copy.deepcopy(row);bad['native_entries'].pop()
        self.assertFalse(independent_review(bad,'secure',counter_functions_required=True))
        symbols={name:0xa70000+2*i for i,name in enumerate(VENDOR+COUNTERS)}
        symbols.update({name:0xa60000+2*i for i,name in enumerate(('ws63_contract_run','ws63_native_tx_open',
            'ws63_native_tx_submit_input_window','ws63_service_tx_submit_periodic','evt_task_gle_iob_prog_hci_data'))})
        symbols['ws63_test_em']=0x49010000
        layout_check(symbols,'single-sdu',True)
        symbols[COUNTERS[0]]=0xa60000
        with self.assertRaises(ValueError):layout_check(symbols,'single-sdu',True)

    def test_single_exact_prefix_payload_pd_and_original_execution(self):
        row=self.single();self.assertTrue(independent_review(row,'secure',rx_identity_required=True,layout_required=True))
        for key in ('pcm','pd_after'):
            for i in range(len(bytes.fromhex(row[key]))):
                bad=copy.deepcopy(row);value=bytearray.fromhex(bad[key]);value[i]^=1;bad[key]=value.hex()
                self.assertFalse(independent_review(bad,'secure'),(key,i))
        for key in ('native_entries','em_accesses'):
            bad=copy.deepcopy(row);bad[key]=[];self.assertFalse(independent_review(bad,'secure'))
        plain=copy.deepcopy(row);plain['raw']=323;plain['framing_layout']=[327,323,327,323,327,320,1]
        pd=bytearray.fromhex(plain['pd_after']);pd[24:26]=(0xa000|323).to_bytes(2,'little');plain['pd_after']=pd.hex()
        self.assertTrue(independent_review(plain,'plain'));self.assertFalse(independent_review(plain,'secure'))

    def test_single_typed_identity_window_and_retirement(self):
        row=self.single()
        for key in ('direct_values','framing_layout','pair_values','rx_identity','sdu_completed','pair_window'):
            for i in range(len(row[key])):
                bad=copy.deepcopy(row);bad[key][i]+=1;self.assertFalse(independent_review(bad,'secure'),(key,i))
                bad=copy.deepcopy(row);bad[key][i]=False;self.assertFalse(independent_review(bad,'secure'),(key,i,'bool'))
        for key in ('single_contract_version','native_input_contract_version','framing_layout_version','rx_identity_version'):
            bad=copy.deepcopy(row);bad.pop(key);self.assertFalse(independent_review(bad,'secure'),key)
        bad=copy.deepcopy(row);bad['offset']=514;self.assertFalse(independent_review(bad,'secure'))
        bad=copy.deepcopy(row);bad['em_accesses'][0]['address']=0x4901005c
        self.assertFalse(independent_review(bad,'secure'))

    def test_single_cancel_is_retirement_not_transmission(self):
        row=self.single();row.update(kind=72,captures=0,offset=0,raw=0,length=0,native_entries=[],em_accesses=[],
            pcm='',pd_after=bytes(28).hex(),pair_values=[0,0,1,0,1,2,0,0],rx_identity=[0,0,0,0],
            sdu_completed=[1,99,(-9)&0xffffffff],pair_window=[99,500,2000,900,950,99,0,0,0,1000])
        self.assertTrue(independent_review(row,'secure'))
        for key in ('captures','length'):
            bad=copy.deepcopy(row);bad[key]=1;self.assertFalse(independent_review(bad,'secure'))
        bad=copy.deepcopy(row);bad['sdu_completed'][2]=0;self.assertFalse(independent_review(bad,'secure'))

    def pair(self):
        row=normal();row.update(kind=42,arg=0,native_input_contract_version=2,sed168=0,
            captures=2,restores=2,offset=2048,raw=167,pair_values=[0,1,2,2,2,2,0,0])
        row['native_entries']*=2;source=bytes.fromhex(row['pcm']);bodies=[];pds=[]
        for n in range(2):
            bodies.append((bytes.fromhex('020500' if not n else '060500')+source[n*160:(n+1)*160]).hex())
            p=bytearray(b'\xa5'*28);p[0:2]=(92 if not n else 0).to_bytes(2,'little')
            p[2:4]=(0x8000+n).to_bytes(2,'little');p[4:6]=(516 if not n else 2048).to_bytes(2,'little')
            p[8:12]=bytes(4);p[18]=0x80;p[22:24]=bytes(2);p[24:26]=(0xa0a7).to_bytes(2,'little');p[26:28]=bytes.fromhex('00a0')
            pds.append(p.hex())
        row.update(pair_body=bodies,pair_pd=pds,pcm=bodies[1],em_accesses=[dict(op='W',address=0x49010040),dict(op='W',address=0x4901005c)])
        row.update(length=163,pd_after=pds[1])
        return row

    def test_pair_checks_both_fragments_and_actual_constructor_execution(self):
        row=self.pair();self.assertTrue(independent_review(row,'secure'))
        for key in ('pair_body','pair_pd'):
            for n in range(2):
                for at in range(len(bytes.fromhex(row[key][n]))):
                    bad=copy.deepcopy(row);data=bytearray.fromhex(bad[key][n]);data[at]^=1;bad[key][n]=data.hex()
                    self.assertFalse(independent_review(bad,'secure'),(key,n,at))
        for key in ('native_entries','em_accesses'):
            bad=copy.deepcopy(row);bad[key]=[];self.assertFalse(independent_review(bad,'secure'))
        for key,value in (('length',160),('offset',2046),('raw',163),('pd_after',bytes(28).hex())):
            bad=copy.deepcopy(row);bad[key]=value;self.assertFalse(independent_review(bad,'secure'),key)
        self.assertFalse(independent_review(row,'secure-aligned'))

    def test_pair_requires_complete_retirement_no_credit_debt_and_typed_counts(self):
        row=self.pair()
        for n in range(8):
            bad=copy.deepcopy(row);bad['pair_values'][n]+=1
            self.assertFalse(independent_review(bad,'secure'),n)
        for key in ('status','line','captures','restores','sed168','arg'):
            bad=copy.deepcopy(row);bad[key]=False
            self.assertFalse(independent_review(bad,'secure'),key)
        bad=copy.deepcopy(row);bad['pair_values'][0]=False;self.assertFalse(independent_review(bad,'secure'))

    def test_identified_receive_requires_logical_sdu_not_native_quotient(self):
        row=self.pair();row.update(rx_identity_version=1,rx_identity=[98,88,5,5])
        self.assertTrue(independent_review(row,'secure',rx_identity_required=True))
        for field in ('rx_identity_version','rx_identity'):
            bad=copy.deepcopy(row);del bad[field]
            self.assertFalse(independent_review(bad,'secure',rx_identity_required=True),field)
        for n in range(4):
            for value in (False,row['rx_identity'][n]+1,49):
                bad=copy.deepcopy(row);bad['rx_identity'][n]=value
                self.assertFalse(independent_review(bad,'secure',rx_identity_required=True),(n,value))
        for version in (0,True,2):
            bad=copy.deepcopy(row);bad['rx_identity_version']=version
            self.assertFalse(independent_review(bad,'secure',rx_identity_required=True))
        legacy=self.pair();self.assertTrue(independent_review(legacy,'secure'))
        self.assertFalse(independent_review(legacy,'secure',rx_identity_required=True))

    def test_identified_receive_tracks_target_group_but_not_relabelled_packet(self):
        row=self.pair();row.update(kind=50,pair_window=[100,500,2000,900,950,100,101,100,101,1000],
            rx_identity_version=1,rx_identity=[100,88,6,6])
        self.assertTrue(independent_review(row,'secure',rx_identity_required=True))
        for identity in ([98,88,5,5],[100,88,5,6],[100,88,6,50],[],None):
            bad=copy.deepcopy(row);bad['rx_identity']=identity
            self.assertFalse(independent_review(bad,'secure',rx_identity_required=True))

    def test_pair_window_requires_frozen_receipt_target_and_actual_retirements(self):
        row=self.pair();row.update(kind=50,pair_window=[100,500,2000,900,950,100,101,100,101,1000])
        self.assertTrue(independent_review(row,'secure'))
        for n in range(10):
            for changed in (row['pair_window'][n]+1,False):
                bad=copy.deepcopy(row);bad['pair_window'][n]=changed
                self.assertFalse(independent_review(bad,'secure'),(n,changed))
        for change in (None,[],row['pair_window'][:-1],row['pair_window']+[0]):
            bad=copy.deepcopy(row);bad['pair_window']=change;self.assertFalse(independent_review(bad,'secure'))
        bad=copy.deepcopy(row);del bad['pair_window'];self.assertFalse(independent_review(bad,'secure'))

    def test_pair_window_last_native_counter_is_not_a_group_or_descriptor_base(self):
        row=self.pair();last=(1<<39)-4
        row.update(kind=55,pair_window=[last,500,2000,900,950,last,last+1,last,last+1,1000])
        row['pair_values'][1]=0
        self.assertTrue(independent_review(row,'secure'))
        for n in (0,5,6,7,8):
            bad=copy.deepcopy(row);bad['pair_window'][n]+=2
            self.assertFalse(independent_review(bad,'secure'),n)

    def test_versioned_sdu_completion_join_requires_one_notice_after_both_takes(self):
        row=self.pair();row.update(retirement_join_version=1,sdu_completed=[1,99,0xfffffff2])
        self.assertTrue(independent_review(row,'secure'))
        for values in (None,[],[2,99,0xfffffff2],[1,1,0xfffffff2],[1,99,0],[True,99,0xfffffff2]):
            bad=copy.deepcopy(row);bad['sdu_completed']=values;self.assertFalse(independent_review(bad,'secure'))
        bad=copy.deepcopy(row);del bad['sdu_completed'];self.assertFalse(independent_review(bad,'secure'))
        for version in (True,2):
            bad=copy.deepcopy(row);bad['retirement_join_version']=version;self.assertFalse(independent_review(bad,'secure'))

    def test_direct_sdu_requires_views_quiet_exact_window_and_native_v3(self):
        row=self.pair();row.update(kind=58,native_input_contract_version=3,retirement_join_version=1,
            sdu_completed=[1,99,0xfffffff2],direct_contract_version=1,direct_values=[1,1],
            pair_window=[98,500,2000,900,950,98,99,98,99,1000])
        self.assertTrue(independent_review(row,'secure'))
        for field in ('direct_contract_version','direct_values','pair_window','sdu_completed'):
            bad=copy.deepcopy(row);del bad[field];self.assertFalse(independent_review(bad,'secure'),field)
        for n in range(10):
            bad=copy.deepcopy(row);bad['pair_window'][n]+=1;self.assertFalse(independent_review(bad,'secure'),n)
        for values in ([0,1],[1,0],[True,1],[1,True],[]):
            bad=copy.deepcopy(row);bad['direct_values']=values;self.assertFalse(independent_review(bad,'secure'))
        bad=copy.deepcopy(row);bad['native_input_contract_version']=2;self.assertFalse(independent_review(bad,'secure'))

    def test_direct_layout_distinguishes_data_body_descriptor_and_full_phy(self):
        row=self.pair();row.update(kind=58,native_input_contract_version=3,retirement_join_version=1,
            sdu_completed=[1,99,0xfffffff2],direct_contract_version=1,direct_values=[1,1],
            pair_window=[98,500,2000,900,950,98,99,98,99,1000],framing_layout_version=1,
            framing_layout=[167,163,167,167,171,160,2])
        self.assertTrue(independent_review(row,'secure',layout_required=True))
        for n in range(7):
            for value in (False,row['framing_layout'][n]+1):
                bad=copy.deepcopy(row);bad['framing_layout'][n]=value
                self.assertFalse(independent_review(bad,'secure',layout_required=True),(n,value))
        for field in ('framing_layout','framing_layout_version'):
            bad=copy.deepcopy(row);del bad[field]
            self.assertFalse(independent_review(bad,'secure',layout_required=True))
        for version in (0,2,True):
            bad=copy.deepcopy(row);bad['framing_layout_version']=version
            self.assertFalse(independent_review(bad,'secure',layout_required=True))
    def test_prefix_canary_lifecycle_and_original_constructors_independently_checked(self):
        for n in range(10):
            row=normal();row.update(kind=32+n,arg=0,native_input_contract_version=2,
                restores=1 if n==2 else 4 if n==6 else 2)
            row['captures']=2 if n==0 else 0 if n in (1,2,7) else 1
            row['native_entries']*=row['captures']
            if n==0:
                row['offset']=2048;pd=bytearray.fromhex(row['pd_after']);pd[4:6]=(2048).to_bytes(2,'little');row['pd_after']=pd.hex()
            initial=bytes(range(0x10,0x18)).hex();marker='d36ca55a2c935aa5'
            snapshot=bytes.fromhex(initial+marker+marker+initial)
            if n==4:snapshot=snapshot[:16]+b'\x7e'+snapshot[17:]
            row['prefix']=dict(used=int(n not in (2,7)),faults=int(n in (3,8,9)),initial=initial,final=initial,
                snapshot=bytes(32).hex() if n in (2,7) else snapshot.hex(),constructed=bytes(8).hex() if n in (1,2,7) else marker)
            self.assertTrue(independent_review(row,'secure-prefix-marker'),row)
            self.assertFalse(independent_review(row,'secure'))
            for key in row['prefix']:
                bad=copy.deepcopy(row);bad['prefix'][key]=None
                self.assertFalse(independent_review(bad,'secure-prefix-marker'),key)
            bad=copy.deepcopy(row);bad['restores']+=1;self.assertFalse(independent_review(bad,'secure-prefix-marker'))
    def periodic(self,kind,profile='secure',version=2,arg=0):
        row=normal();v=periodic_vector(kind)
        captures=0 if kind==29 or kind==28 and version==1 or kind==27 and profile=='secure' else 2 if kind==31 else 1
        row.update(kind=kind,arg=arg,captures=captures,decoded=int(bool(captures)),native_input_contract_version=version,
            sed168=0x800 if arg or version==1 else 0,
            sdu_length=v['sdu_length'],fragment=v['fragment'],ordinal=v['ordinal'],
            body_length=len(v['body']),encoded_body=v['body'].hex(),
            restores=0 if kind==28 and version==1 else 1 if kind==27 and profile=='secure' else 2)
        row['native_entries']=row['native_entries']*captures
        row['pcm']=v['body'].hex();row['length']=len(v['body'])
        row['raw']=len(v['body'])+(4 if profile=='secure' else 0)
        pd=bytearray.fromhex(row['pd_after']);pd[24:26]=(0xa000|row['raw']).to_bytes(2,'little')
        pd[18]=(pd[18]&0xc0)|(2 if arg or version==1 else 0)
        row['pd_after']=pd.hex()
        return row

    def test_periodic_body_cases_check_explicit_boundary_and_original_constructor(self):
        for profile in ('plain','secure'):
            for kind in range(22,32):
                for arg in (0,1):
                    with self.subTest(profile=profile,kind=kind,arg=arg):
                        self.assertTrue(independent_review(self.periodic(kind,profile,arg=arg),profile))
                self.assertTrue(independent_review(self.periodic(kind,profile,version=1),profile))
        self.assertEqual(periodic_vector(22)['body'][:3],bytes.fromhex('000a0d'))
        self.assertEqual(periodic_vector(26)['body'],bytes.fromhex('06001f'))
        self.assertEqual(len(periodic_vector(28)['body']),1443)

    def test_mcs_repair_needs_version_original_write_and_order(self):
        row=self.periodic(22,arg=1);row['tx_mcs_version']=1
        pd=bytearray.fromhex(row['pd_after']);pd[18]=(pd[18]&0xf0)|11;row['pd_after']=pd.hex()
        for v in (2,11):row['em_accesses'].append(dict(op='W',width=1,address=0x49010052,value=v,pc='0xa70080'))
        self.assertTrue(independent_review(row,'secure',tx_mcs_required=True))
        self.assertFalse(independent_review(row,'secure'))
        for values in ((11,2),(11,),(2,)):
            bad=copy.deepcopy(row);bad['em_accesses']=row['em_accesses'][:-2]+[
                dict(op='W',width=1,address=0x49010052,value=v,pc='0xa70080') for v in values]
            self.assertFalse(independent_review(bad,'secure',tx_mcs_required=True))

    def test_periodic_each_byte_metadata_retirement_and_missing_execution_fail(self):
        for kind in range(22,32):
            row=self.periodic(kind)
            for field in ('sdu_length','fragment','ordinal','body_length','decoded','restores'):
                bad=copy.deepcopy(row);bad[field]+=1
                with self.subTest(kind=kind,field=field):self.assertFalse(independent_review(bad,'secure'))
            raw=bytes.fromhex(row['encoded_body'])
            for index in range(len(raw)):
                bad=copy.deepcopy(row);data=bytearray(raw);data[index]^=1;bad['encoded_body']=data.hex()
                with self.subTest(kind=kind,byte=index):self.assertFalse(independent_review(bad,'secure'))
            if row['captures']:
                for field,value in (('native_entries',[]),('offset',514),('raw',320),('pcm','00')):
                    bad=copy.deepcopy(row);bad[field]=value
                    with self.subTest(kind=kind,field=field):self.assertFalse(independent_review(bad,'secure'))

    def test_unknown_case_or_unaligned_periodic_profile_is_rejected(self):
        for kind in (-1,32,100):
            row=normal();row.update(kind=kind,captures=0,native_entries=[])
            self.assertFalse(independent_review(row,'secure'))
            with self.assertRaises(ValueError):periodic_vector(kind)
        for profile in ('secure-aligned','plain-unaligned-probe','secure-unaligned-probe'):
            self.assertFalse(independent_review(self.periodic(22),profile))
        row=self.periodic(22);row['arg']=2
        self.assertFalse(independent_review(row,'secure'))

    def test_input_contract_and_raw_control_are_versioned_without_rewriting_history(self):
        for version in (None,0,4,True):
            row=self.periodic(22);row['native_input_contract_version']=version
            self.assertFalse(independent_review(row,'secure'))
        old=self.periodic(28,version=1);self.assertEqual(old['captures'],0)
        self.assertTrue(independent_review(old,'secure'))
        new=self.periodic(28);self.assertEqual(new['captures'],1)
        self.assertTrue(independent_review(new,'secure'))
        prefixed=copy.deepcopy(new);prefixed['native_input_contract_version']=3
        self.assertTrue(independent_review(prefixed,'secure'))
        for mutate in (lambda q:q.update(sed168=0x800),lambda q:q.update(native_input_contract_version=1)):
            row=self.periodic(22);mutate(row)
            self.assertFalse(independent_review(row,'secure'))

    def test_complete_known_descriptor_and_payload(self):
        self.assertTrue(independent_review(normal(),'secure-aligned'))
        self.assertTrue(independent_review(normal(),'secure'))

    def test_large_payload_has_its_own_exact_length_and_default_alignment(self):
        row=normal();row.update(kind=20,length=1440,raw=1444)
        pd=bytearray.fromhex(row['pd_after']);pd[24:26]=(0xa000|1444).to_bytes(2,'little');row['pd_after']=pd.hex()
        seed=0x63fbb831;pcm=bytearray()
        for _ in range(1440):seed=(seed*1664525+1013904223)&0xffffffff;pcm.append(seed>>24)
        row['pcm']=pcm.hex();self.assertTrue(independent_review(row,'secure'))
        for index in (0,319,320,1439):
            bad=copy.deepcopy(row);data=bytearray(pcm);data[index]^=1;bad['pcm']=data.hex()
            self.assertFalse(independent_review(bad,'secure'))
        bad=copy.deepcopy(row);bad['length']=1439;self.assertFalse(independent_review(bad,'secure'))
        bad=copy.deepcopy(row);bad['offset']=520;self.assertFalse(independent_review(bad,'secure'))
        self.assertFalse(independent_review(row,'unrecognized-mode'))

    def test_two_large_inflight_nodes_require_second_block_and_real_link(self):
        row=normal();row.update(kind=21,length=1440,raw=1444,offset=2048,captures=2)
        pd=bytearray.fromhex(row['pd_after']);pd[4:6]=(2048).to_bytes(2,'little')
        pd[24:26]=(0xa000|1444).to_bytes(2,'little');row['pd_after']=pd.hex()
        seed=0x63fbb831;pcm=bytearray()
        for _ in range(1440):seed=(seed*1664525+1013904223)&0xffffffff;pcm.append(seed>>24)
        row['pcm']=pcm.hex();row['native_entries']*=2
        row['em_accesses'].append(dict(op='W',address=0x49010040,width=2,value=92))
        self.assertTrue(independent_review(row,'secure'))
        for field,value in (('captures',1),('offset',516),('length',320)):
            bad=copy.deepcopy(row);bad[field]=value;self.assertFalse(independent_review(bad,'secure'))
        for value in (0,64):
            bad=copy.deepcopy(row);bad['em_accesses'][-1]['value']=value
            self.assertFalse(independent_review(bad,'secure'))

    def test_each_descriptor_byte_and_each_payload_byte_is_checked(self):
        for key in ('pd_after','pcm'):
            raw=bytes.fromhex(normal()[key])
            for index in range(len(raw)):
                row=normal();data=bytearray(raw);data[index]^=1;row[key]=data.hex()
                with self.subTest(key=key,index=index):self.assertFalse(independent_review(row,'secure-aligned'))

    def test_missing_execution_or_em_payload_write_is_not_a_pass(self):
        for mutate in (lambda r:r.update(native_entries=[]),lambda r:r.update(captures=2),
                       lambda r:r.update(status=2),lambda r:r.update(line=12),
                       lambda r:r.update(raw=320),lambda r:r.update(offset=514),
                       lambda r:r['native_entries'][0].update(pc='0xa60000'),
                       lambda r:r['em_accesses'].append(dict(op='W',address=0x49010202))):
            row=normal();mutate(row);self.assertFalse(independent_review(row,'secure-aligned'))

    def test_overlap_requires_rejection_and_unchanged_bytes(self):
        row=dict(passed=True,status=1,line=0,kind=11,captures=0,native_entries=[],
            overlap_submit_result=0xffffffff,overlap_unchanged=1,overlap_before='1234',overlap_after='1234')
        self.assertTrue(independent_review(row,'secure-aligned'))
        for field,value in (('overlap_submit_result',0),('overlap_unchanged',0),('overlap_after','1212')):
            bad=copy.deepcopy(row);bad[field]=value;self.assertFalse(independent_review(bad,'secure-aligned'))

    def test_constructor_and_actual_owner_cannot_be_placed_in_each_others_bank(self):
        symbols={n:0xa70000+i*4 for i,n in enumerate(VENDOR)}
        symbols.update({n:0xa60000+i*4 for i,n in enumerate(('ws63_contract_run','ws63_native_tx_open',
            'ws63_native_tx_submit','evt_task_gle_iob_prog_hci_data'))})
        symbols['ws63_test_em']=0x49010000;layout_check(symbols)
        for name in symbols:
            bad=symbols.copy();bad[name]=0
            with self.subTest(name=name),self.assertRaises(ValueError):layout_check(bad)
        direct=symbols.copy();del direct['ws63_native_tx_submit']
        direct.update(ws63_native_tx_submit_pair_window=0xa60100,ws63_service_tx_submit_periodic=0xa60200)
        layout_check(direct,'direct-sdu')
        for name in ('ws63_native_tx_submit_pair_window','ws63_service_tx_submit_periodic'):
            bad=direct.copy();bad[name]=0xa70000
            with self.assertRaises(ValueError):layout_check(bad,'direct-sdu')


if __name__=='__main__':unittest.main()
