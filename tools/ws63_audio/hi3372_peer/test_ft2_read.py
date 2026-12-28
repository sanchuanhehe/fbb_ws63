from ft2_read import profile,read_pair,budget,masked_sed,HEADER,ROW
from unittest import TestCase,main
from ft2_read import read_sed,host_retirements
from struct import pack_into

class Fields(TestCase):
    def inputs(self,p):
        w=profile(p)
        lab=bytes([0,1,0,162,0,8,0,40,0,80,0,0,80,0,0,1,1,1,1,1,0,1,1,6,6,1,1,64,1,64,1,71,1,71,1,1])
        up=bytes([0,0,1,0,162,0,69,9,0,33,9,0,80,0,0,80,0,0,1,1,6,6,p,p,1,1,1,1,1,71,1,71,1,40,0])
        r=HEADER.pack(0x31325446,9,1,162,8,3,0,0)+ROW.pack(97,36,lab)+ROW.pack(98,35,up)
        c=dict(version=5,set_len=36,sent_len=36,generation=9,connection=1,member_handle=162,set_status=0,set_rc=0,
               conflict=0,set_done=1,set_wire=w.hex(),sent_wire=w.hex(),
               set_transport=dict(calls=1,length=41,returns=1,status=0,wire='a111282400'+w.hex(),truncated=False))
        for k,n in [('set_ingress',2),('set_result',0)]:c[k]=dict(events=1,reason=n,length=8,prefix='112801000801a200',truncated=False)
        t=dict(generation=9,conn=1,set=8,handle=162,complete=True,overflow=0,
               entries=[dict(stage='retire',opcode=op,detail=0,length=len(b),prefix=b[:8].hex()) for
                        op,b in [(0xa80f,lab),(0xa812,up)]])
        return r,c,t
    def test_fields(self):
        for p in (0,2):
            r,c,t=self.inputs(p)
            check=lambda data:read_pair(data,c,t,pilot=p,generation=9)['pair_fields_match']
            self.assertTrue(check(r))
            self.assertFalse(read_pair(r,c,t,pilot=2-p,generation=9)['pair_fields_match'])
            self.assertIsNone(check(bytes(96)))
            self.assertFalse(check(r[:13]+bytes([1])+r[14:56]+bytes(40)))
            for i in (4,8,10,12,14,16,18,20,25,41,43,45,55,56,58,61,64,78,80,82,83,84,88,89,93,95):
                bad=bytearray(r);bad[i]^=1;self.assertFalse(check(bad),i)
            for data in [r[:13]+bytes([2])+r[14:],r[1:],r+b'x',bytes([1])+r[1:]]:
                with self.assertRaises(ValueError):check(data)
            t['entries'].reverse()
            self.assertFalse(check(r))
    def test_budget(self):
        for p in (0,2):
            b=bytearray(60)
            b[:8]=bytes.fromhex('b000380008005000')
            b[15:20]=(10000|10000<<20).to_bytes(5,'little')
            b[20:23]=bytes((17,1,1))
            b[33]=b[41]=1
            b[48:50]=bytes([17,5 if p==0 else 165])
            b[37:41]=bytes([135,0,227,0])
            b[50:]=(320|320<<13|327<<26|327<<39|11<<52|9<<64).to_bytes(10,'little')
            self.assertEqual(budget(b,pilot=p)['capacity_time_us'],[1240,898])
            self.assertIsNone(budget(b,pilot=2-p)['capacity_time_us'])
            b[37]=124
            self.assertIsNone(budget(b,pilot=p)['capacity_time_us'])
            for bad in (-1,True,False,1,3,None):
                with self.assertRaises(ValueError):budget(b,pilot=bad)
    def test_masks(self):
        a={92:0x2101,114:0x4b,134:0x4000,192:0x800}
        self.assertEqual(masked_sed(a),dict(frame_fields=[2,2],bandwidth_fields=[1,1],pilot_fields=[2,3],
                         tx_rate=1,tx_polar_r=2,projected_txpd18_low7=0x49))
        self.assertIsNone(masked_sed(a|{192:0})['projected_txpd18_low7'])
        for bad in [a|{114:0x80},a|{92:0x8000},a|{91:0},a|{134:True}]:
            with self.assertRaises(ValueError):masked_sed(bad)
    def test_sed(self):
        raw=bytearray(HEADER.pack(0x31503246,9,1,162,8,15,15,15)+bytes(80))
        a,b=bytearray(256),bytearray(320)
        pack_into('<8I',a,0,0x31435349,1,256,9,1,162,4,0)
        for i,n in enumerate((0,0,1,32)):
            e=17*i+38
            pack_into('<I8H',raw,16+20*i,e,*([0x2101,0x4b,0x4000,0x800]*2))
            pack_into('<QQIII26xBB',a,32+56*i,10*i+1,10*i+2,n,e,e,1,0)
            pack_into('<I',b,80*i,e)
        check=lambda:read_sed(raw,a,b,generation=9)
        self.assertTrue(check()['complete'] and check()['ft2_fields_at_all_points'])
        self.assertFalse(check()['txpd_observed'])
        for data,ix in [(raw,4),(raw,8),(raw,10),(raw,12),(raw,15),(raw,16),(raw,20),
                        (a,12),(a,48),(a,52),(a,56),(a,86),(a,87),(b,80)]:
            data[ix]^=1
            q=check()
            self.assertFalse(q['complete'])
            self.assertIsNone(q['ft2_fields_at_all_points'])
            data[ix]^=1
        for ix in (0,13,14,21):
            raw[ix]^=(128 if ix==21 else 1)
            with self.assertRaises(ValueError):check()
            raw[ix]^=(128 if ix==21 else 1)
        raw[13:16]=bytes([7,3,3]);raw[68:]=bytes(28)
        q=check()
        self.assertFalse(q['complete'])
        self.assertTrue(q['rows'][1]['associated'])
        self.assertIsNone(q['rows'][2]['fields'])
        self.assertIsNone(q['rows'][3]['first'])
        self.assertIsNone(read_sed(bytes(96),a,b,generation=9)['complete'])
    def test_host(self):
        t=self.inputs(0)[2];t['initialized']=True
        t['entries'].insert(1,dict(stage='label_report',status=0,parameters_present=True))
        t['entries'].append(dict(stage='member_callback',member_state=1,reason=0))
        m=dict(initialized=True,generation=9,connection=1,set=8,label=0,handle=162,up=1,host_linked=1,failed=0,foreign=0,create_rc=0)
        check=lambda:host_retirements(t,m,generation=9)['host_callbacks_matched']
        self.assertTrue(check())
        m['foreign']=1
        self.assertFalse(check())
        m['foreign']=0
        t['entries'].reverse()
        self.assertFalse(check())
        t['entries'].clear()
        self.assertFalse(check())
if __name__=='__main__':main()
