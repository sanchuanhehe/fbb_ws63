"""Synthetic fail-closed oracle tests; real RV32 execution is a separate run."""
import copy
import unittest
from native_tx_contract import independent_review,VENDOR,COUNTERS,layout_check


def fixture(pdus=1,mic=0,arg=0):
    def digest(raw):
        h=2166136261
        for value in raw:h=((h^value)*16777619)&0xffffffff
        return h
    body_size=320//pdus+3
    r=dict(kind=74+pdus,arg=arg,passed=True,status=1,line=0,formal_core_version=1,native_input_contract_version=3,
        counter_functions_version=1,counter_boundary_checks=0,captures=8*pdus,restores=2,sed168=0x800 if arg else 0,
        formal_counts=[1,8,8,8,8,8*pdus,2,0,0,1,0,2,1,1],formal_records=[],formal_bodies=[],formal_pds=[],
        native_entries=[],counter_calls=[],em_accesses=[dict(op='W',address=0x49010044)])
    for frame in range(8):
        seed=0x63fbb831;data=bytearray()
        for _ in range(320):seed=(1664525*seed+1013904223)&0xffffffff;data.append((seed>>24)^(frame*17))
        bodies=[];pds=[];hashes=[0,0]
        for part in range(2):
            if part>=pdus:bodies.append(bytes(323).hex());pds.append(bytes(28).hex());continue
            head=b'\x00\x0a\x00' if pdus==1 else bytes((2 if part==0 else 6,5,0))
            body=head+data[part*(320//pdus):(part+1)*(320//pdus)];hashes[part]=digest(body)
            bodies.append((body+bytes(323-body_size)).hex())
            pd=bytearray(b'\xa5'*28);pd[0:2]=(92 if pdus==2 and part==0 else 0).to_bytes(2,'little')
            pd[2:4]=(0x8000+part).to_bytes(2,'little');pd[4:6]=(516 if part==0 else 2048).to_bytes(2,'little')
            pd[8:12]=bytes(4);pd[18]=0x82 if arg else 0x80;pd[22:24]=bytes(2)
            pd[24:26]=(0xa000+body_size+mic).to_bytes(2,'little');pd[26:28]=b'\0\xa0';pds.append(pd.hex())
            for i,name in enumerate(VENDOR):r['native_entries'].append(dict(name=name,pc=hex(0xa70000+i*2)))
        r['formal_bodies'].append(bodies);r['formal_pds'].append(pds)
        r['formal_records'].append([frame+5,frame+1,digest(data),digest(data),digest(data),pdus,pdus,(-14)&0xffffffff,*hashes,1000+frame*10000,71000+frame*10000])
        wire=100+frame*pdus-pdus;group=wire//pdus+1
        raw=group.to_bytes(2,'little')+bytes(8)
        sed=wire.to_bytes(5,'little')+b'\0'+bytes(5)
        calls=[dict(name=COUNTERS[0],pc='0xa70100',args=[1,pdus,0xa68000],input_hex=raw.hex(),result=group*pdus)]*(2*pdus)
        calls += [dict(name=COUNTERS[1],pc='0xa70102',args=[1,0],input_hex=sed.hex(),result=wire)]*(2*pdus+1)
        r['counter_calls']+=copy.deepcopy(calls)
        r['native_entries'] += [dict(name=c['name'],pc=c['pc']) for c in calls]
    return r


def native_rx_fixture(pdus=1,mic=0,arg=0):
    r=fixture(pdus,mic,arg);n=8*pdus;size=320//pdus+3
    r.update(native_receive_version=1,native_rx_counts=[1,n,n,n,2,1,0,0,0,n,0,1],
        native_rx_custody=[n,n,n,0,0,0,0,0,n,0,1,1,0,n,n,0,0,0],native_rx_records=[],native_rx_pds=[])
    for frame in range(8):
        base=100+frame*pdus-pdus;records=[];pds=[]
        for part in range(2):
            records.append([11,1,2,size,0x8000,base,0,frame+5,frame+5,part*8,1000+frame*80,25] if part<pdus else [0]*12)
            pd=bytearray(72)
            if part<pdus:
                pd[2:4]=(0x8000).to_bytes(2,'little');pd[4:6]=(part*8).to_bytes(2,'little')
                pd[16:18]=(100).to_bytes(2,'little');pd[18:20]=(1000+80*frame).to_bytes(2,'little')
                pd[26:28]=((size+mic)<<5).to_bytes(2,'little')
            pds.append(pd.hex())
        r['native_rx_records'].append(records);r['native_rx_pds'].append(pds)
        for _ in range(pdus):
            call=dict(name=COUNTERS[1],pc='0xa70102',args=[2,1],input_hex=(bytes(6)+(base|(1<<39)).to_bytes(5,'little')).hex(),result=base)
            r['counter_calls'].append(call);r['native_entries'].append(dict(name=call['name'],pc=call['pc']))
    return r


def native_review(r,profile='plain'):
    return independent_review(r,profile,counter_functions_required=True,formal_core_required=True,native_receive_required=True)


def review(r,profile='plain'):
    return independent_review(r,profile,counter_functions_required=True,formal_core_required=True)


class FormalCoreEvidence(unittest.TestCase):
    def test_native_receive_scope_and_all_combinations(self):
        for pdus in (1,2):
            for mic in (0,4):
                for arg in (0,1):
                    r=native_rx_fixture(pdus,mic,arg);profile='secure' if mic else 'plain'
                    self.assertTrue(native_review(r,profile))
                    self.assertFalse(review(r,profile))
                    self.assertFalse(native_review(fixture(pdus,mic,arg),profile))
                    self.assertFalse(independent_review(r,profile,native_receive_required=True))
                    self.assertFalse(independent_review(r,profile,counter_functions_required=True,
                        formal_core_required=True,native_receive_required=True,formal_local_fifo_required=True))
        for flag in (0,1,None,'1'):
            self.assertFalse(independent_review(native_rx_fixture(),'plain',counter_functions_required=True,
                formal_core_required=True,native_receive_required=flag))

    def test_native_receive_requires_every_counter_and_metadata_field(self):
        from native_tx_contract import NATIVE_RX_FIELDS
        original=native_rx_fixture(2,4,1)
        for name in NATIVE_RX_FIELDS:
            bad=copy.deepcopy(original);bad.pop(name);self.assertFalse(native_review(bad,'secure'),name)
        for name in ('native_rx_counts','native_rx_custody'):
            for i in range(len(original[name])):
                for value in (original[name][i]^1,bool(original[name][i])):
                    bad=copy.deepcopy(original);bad[name][i]=value;self.assertFalse(native_review(bad,'secure'),(name,i))
        for frame in (0,7):
            for part in (0,1):
                for i in range(12):
                    bad=copy.deepcopy(original);bad['native_rx_records'][frame][part][i]^=1
                    self.assertFalse(native_review(bad,'secure'),(frame,part,i))
                for i in range(72):
                    bad=copy.deepcopy(original);pd=bytearray.fromhex(bad['native_rx_pds'][frame][part]);pd[i]^=1
                    bad['native_rx_pds'][frame][part]=pd.hex();self.assertFalse(native_review(bad,'secure'),(frame,part,i))
        for key,value in (('result',0),('args',[1,1]),('args',[2,0]),('args',[2,True]),('input_hex','00'),('pc','0xa70104')):
            bad=copy.deepcopy(original);bad['counter_calls'][-1][key]=value
            self.assertFalse(native_review(bad,'secure'),key)
        bad=copy.deepcopy(original);bad['counter_calls'].pop();self.assertFalse(native_review(bad,'secure'))
        bad=copy.deepcopy(original);bad['native_entries'].pop();self.assertFalse(native_review(bad,'secure'))

    def test_local_fifo_requires_exact_explicit_evidence_scope(self):
        for pdus in (1,2):
            r=fixture(pdus);r['formal_local_fifo_version']=1
            args=dict(counter_functions_required=True,formal_core_required=True,formal_local_fifo_required=True)
            self.assertTrue(independent_review(r,'plain',**args))
            self.assertFalse(review(r))
            self.assertFalse(independent_review(fixture(pdus),'plain',**args))
            for version in (0,True,None,'1',2):
                bad=copy.deepcopy(r);bad['formal_local_fifo_version']=version
                self.assertFalse(independent_review(bad,'plain',**args),version)
            for flag in (0,1,None):
                self.assertFalse(independent_review(r,'plain',counter_functions_required=True,
                    formal_core_required=True,formal_local_fifo_required=flag))
            self.assertFalse(independent_review(r,'plain',counter_functions_required=True,
                formal_local_fifo_required=True))

    def test_all_declared_combinations_and_scope(self):
        for pdus in (1,2):
            for mic in (0,4):
                for arg in (0,1):
                    r=fixture(pdus,mic,arg);self.assertTrue(review(r,'secure' if mic else 'plain'))
                    self.assertFalse(independent_review(r,'secure' if mic else 'plain',counter_functions_required=True))
                    self.assertFalse(independent_review(r,'plain',formal_core_required=True))
                    self.assertFalse(independent_review(r,'plain',formal_core_required=1))
    def test_every_body_and_descriptor_byte_is_checked(self):
        original=fixture(2,4,1)
        for field in ('formal_bodies','formal_pds'):
            for frame in (0,7):
                for part in (0,1):
                    raw=bytes.fromhex(original[field][frame][part])
                    for i in range(len(raw)):
                        bad=copy.deepcopy(original);value=bytearray(raw);value[i]^=1;bad[field][frame][part]=value.hex()
                        self.assertFalse(review(bad,'secure'),(field,frame,part,i))
    def test_each_formal_counter_record_and_identity_is_required(self):
        original=fixture(2)
        for field in ('formal_core_version','status','line','captures','restores','sed168','native_input_contract_version'):
            bad=copy.deepcopy(original);bad[field]^=1;self.assertFalse(review(bad),field)
        for i in range(14):
            bad=copy.deepcopy(original);bad['formal_counts'][i]^=1;self.assertFalse(review(bad),i)
            bad=copy.deepcopy(original);bad['formal_counts'][i]=bool(bad['formal_counts'][i]);self.assertFalse(review(bad),i)
        for frame in range(8):
            for i in range(12):
                bad=copy.deepcopy(original);bad['formal_records'][frame][i]^=1;self.assertFalse(review(bad),(frame,i))
    def test_missing_corrupt_and_legacy_fallback_never_pass(self):
        original=fixture()
        for field in original:
            bad=copy.deepcopy(original);bad.pop(field);self.assertFalse(review(bad),field)
        for field in ('formal_records','formal_bodies','formal_pds','counter_calls','native_entries'):
            bad=copy.deepcopy(original);bad[field]=None;self.assertFalse(review(bad),field)
        bad=copy.deepcopy(original);bad['formal_bodies'][0][0]='xx';self.assertFalse(review(bad))
        bad=copy.deepcopy(original);bad['native_entries'][0]['pc']='xx';self.assertFalse(review(bad))
        bad=copy.deepcopy(original);bad['counter_calls'][0]['result']+=1;self.assertFalse(review(bad))
        bad=copy.deepcopy(original);bad['em_accesses'].append(dict(op='W',address=0x4901003c));self.assertFalse(review(bad))
    def test_test_only_code_and_state_banks_remain_separate(self):
        symbols={name:0xa70000+i*2 for i,name in enumerate(VENDOR+COUNTERS)}
        symbols.update({name:0xa60000+i*2 for i,name in enumerate(('ws63_contract_run','ws63_native_tx_open','ws63_service_tx_submit_periodic','evt_task_gle_iob_prog_hci_data'))})
        symbols.update({name:0xa30000+i*2 for i,name in enumerate(('audio_submit','audio_poll','audio_backend_receive'))})
        symbols.update(ws63_test_em=0x49010000,formal_core=0xa50000)
        layout_check(symbols,'formal-sdu',True)
        for name in ('formal_core','audio_submit','ws63_native_tx_open',VENDOR[0]):
            bad=dict(symbols);bad[name]=0x800000
            with self.assertRaises(ValueError):layout_check(bad,'formal-sdu',True)


if __name__=='__main__':unittest.main()
