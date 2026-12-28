"""Host-only. Original C model projections and explicitly synthetic paired fixtures."""
from pathlib import Path
import copy
from functools import lru_cache
import re
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import query_rx_map as q


@lru_cache
def raw(name):
    """Recreate the selected lines from the actual endpoint test binary, without storing logs."""
    data = subprocess.check_output([str(Bitmap.binary), name], timeout=15)
    tags = set(b'ATTACH REPORT_EMIT_BEGIN SESSION TRACE SAMPLE END SOURCE_RUN FAULT_SOURCE_RUN '
               b'QUERY_RX_MAP REPORT_EMIT_END'.split())
    return b''.join(row for row in data.splitlines(keepends=True)
                    if row.startswith(b'[AUDIOPCM] ') and row.split()[1] in tags)


def adjust(data, **values):
    line, = (l for l in data.splitlines() if b' QUERY_RX_MAP ' in l)
    new = line
    for k, v in values.items():
        new, n = re.subn(r'(?<= )'.encode()+k.encode()+rb'=[^ ]+', (k+'='+str(v)).encode(), new)
        assert n == 1
    return data.replace(line,new)


def paired():
    """Construct five real content positions with two other SDK positions not delivered."""
    # These four direct samples are from a synthetic leading-9 case (base=52).
    ramp = [9,10,11,12,299]
    sdk = [5,9,10,11,12,32,299]
    data = raw('leading').replace(b'parent=1 ', b'parent=7 ').replace(b'session=1 ',b'session=8 ')
    data = data.replace(b'id=1 ',b'id=8 ').replace(b'generation=1 ',b'generation=4 ')
    data = data.replace(b'pattern_base=1 ',b'pattern_base=4 ').replace(b'received=291 ',b'received=5 ')
    data = data.replace(b'consumed=291 ',b'consumed=5 ')
    data = adjust(data,rx=len(ramp),map=f'{sum(1<<i for i in ramp):075x}')
    def log(text):
        return ('[AUDIOPCM] '+text+' irq=0\r\n').encode('ascii')
    data += log('RX_IDENTITY_SCOPE generation=7 seen=5 derived=5 invalid=0 mapped=5 clock_errors=0 '
                'event_match=5 sed_match=5 phase_in_group=5 samples=4 capacity=4 saturated=0 origin=0')
    for slot, i in enumerate(ramp[:4]):
        e = 52+i
        data += log(f'RX_IDENTITY slot={slot} generation=7 source_generation=4 epoch=6 native_event={e} '
                    f'sed_group={e} group={e} sdu={e} fragment=0 bytes=320')
        data += log(f'RX_IDENTITY_PROFILE slot={slot} generation=7 epoch=6 instant=11000 '
                    'group_ticks=80 period_us=10000 sdu_bytes=320 new_packets=1 flush=1')
    t = dict(END=[dict(node=2, received=5, fault=0, bad=0)],
             RX_NATIVE=[dict(queued=5, delivered=5, released=5)], RX_SERVICE=[dict(seen=5,pushed=5)],
             RX_PERIODIC=[dict(accepted=5,delivered=5)], RX_PUBLIC=[dict(ingress=5,delivered=5)])
    for tag in ('END','SOURCE_RUN'):
        line, = (x for x in data.splitlines() if x.startswith(('[AUDIOPCM] '+tag+' ').encode()))
        t[tag] = [{k.decode():int(v) for k,v in re.findall(rb'(\w+)=(-?\d+)(?= |$)',line)}]
    owner = dict(generation=42, conn=1, member=162)
    member = dict(**owner, set=8, slot=0)
    body = dict(errors={},peer_errors={},ws63=t,
                fangge_checks=dict.fromkeys(('same_member open_member dual_path start_reply reverse_start '
                    'source_order suite_binding suite_both_ac2').split(),True),
                binding=dict(g_generation=42,g_connection=1,g_handle=162,g_local_group=0,member_slot=0,external_set=8,label=0,t_acb=0,
                             instant=11000),
                tx_selection=dict(scope=dict(parent=7,generation=4),epoch=6,handle=1), owner=(7,6,0,1),
                fangge=dict(**owner,streaming=3,source_begin=1400000,first_generated=1450001,
                            last_generated=4390001,source_end=4400000,generated=8,accepted=7,tx_indices=sdk[:]),
                rx_lead=dict(**owner,begin=1000000,due=1400000,observed=1400002,complete=True),
                tx_handoff=dict(**member,group_handle=0,entered=sdk[:], returned_ok=sdk[:]),
                tx_dispatch=dict(**member,group_handle=0,host=sdk[:], hci=sdk[:], returned=sdk[:], comparable=True),
                first_tx_handoff=True,first_tx_icb=dict(**member,observed_us=1450010,pb=0,ts=0,length=329,dli_extent=324,
                    sdu_field=320,complete_vector=True,psn_matches_ramp=True,transport_return=0,irq=0,
                    psn=5,ramp_index=5))
    codes = ''.join('2' if i-52 in ramp else '1' for i in range(365))
    mapped = dict(identity=dict(parent=7,child=6,handle=1,role=1,installation=5),map_fault=0,
                  group_ticks=80,anchor=11000,events=len(codes),
                  event_track=dict(first=0,codes=codes,legend={'2':dict(kind='clean_nonzero'),
                                                             '1':dict(kind='clean_zero')}))
    classes = [('clean_nonzero',324) if c=='2' else ('clean_zero',0) for c in codes]
    return data, body, mapped, classes


class Bitmap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix='query-rx-map-')
        cls.addClassCleanup(tmp.cleanup)
        cls.addClassCleanup(raw.cache_clear)
        source = HERE.parents[2]/'src/application/ws63/ws63_audio'
        cls.binary = Path(tmp.name)/'test_query_rx_map'
        for argv in (['cmake','-S',str(source),'-B',tmp.name,'-DCMAKE_BUILD_TYPE=Debug'],
                     ['cmake','--build',tmp.name,'--target','test_query_rx_map','-j','3']):
            subprocess.run(argv,check=True,stdout=subprocess.DEVNULL,timeout=120)

    def test_original_host_models(self):
        names = dict(clean=300,wrap=300,leading=291,missing=299,bad=299,history=299,
                     duplicate=299,outside=299,reordered=300,swapped=300)
        names.update({'counter-gap':300,'fault-empty':0,'fault-partial':16,'missing-last':299})
        for name,n in names.items():
            with self.subTest(name=name):
                out=q.join(raw(name))
                self.assertEqual(len(out['local']['t_indices']), n)
                self.assertIsNone(out['peer'])
                self.assertIsNone(out['event_ramp'])
                self.assertIsNotNone(out['unknown'])
                if name.startswith('fault'):
                    self.assertEqual(out['local']['row']['fault'],-8)
                else:
                    self.assertEqual(len(out['direct_seq_ramp']),4)
        self.assertEqual(q.decode(raw('wrap'))['t_seq_by_ramp'][:3],[[0,65534],[1,65535],[2,0]])
        self.assertEqual(q.decode(raw('leading'))['t_seq_by_ramp'][0],[9,61])
        self.assertEqual(q.decode(raw('counter-gap'))['first_change'],dict(at=101,seq=153,frame=100))
        self.assertIsNone(q.decode(raw('swapped'))['t_seq_by_ramp'])
        self.assertIsNone(q.decode(raw('fault-empty'))['sequence_base'])

    def test_zero_base_distinct_from_no_base(self):
        self.assertEqual(q.decode(adjust(raw('clean'),base=0))['sequence_base'],0)
        d=q.decode(adjust(raw('fault-empty'),rx=1,outside=1))
        self.assertIsNone(d['sequence_base'])
        self.assertEqual(d['t_indices'],[])

    def test_bits(self):
        for i in (0,1,31,32,63,64,127,128,255,256,287,288,299):
            d=q.decode(adjust(raw('clean'),rx=1,map=f'{1<<i:075x}'))
            self.assertEqual(d['t_indices'],[i])

    def test_old_or_truncated(self):
        r=raw('clean')
        old=b''.join(l for l in r.splitlines(keepends=True) if b' QUERY_RX_MAP' not in l)
        self.assertIsNone(q.decode(old))
        self.assertIsNone(q.join(old)['local'])
        for bad in (r+r, r[:r.index(b'map=')+7],r.replace(b'[AUDIOPCM] QUERY',b'[AUDIOPCM] XXQUERY'),
                    r.replace(b'QUERY_RX_MAP ',b'QUERY_RX_MAP irq=0 '),
                    r.replace(b'QUERY_RX_MAP ',b'QUERY_RX_MAP  '),
                    r.replace(b'QUERY_RX_MAP ',b'QUERY_RX_MAP ignored=0 ')):
            with self.assertRaises(ValueError):
                q.decode(bad)

    def test_bad_fields(self):
        for changes in (dict(version=2),dict(generation=0),dict(session=0),dict(parent=-1),
                        dict(generation=2**32),dict(fault=-(2**31)-1),dict(rx=2**32),
                        dict(rx='0300'),dict(irq=1),dict(fault='-0'),dict(base=65536),
                        dict(seq=65536),dict(frame=2048),dict(at=1),dict(changes=1),
                        dict(dup=1),dict(outside=1),dict(reorder=300),dict(map='f'*74),
                        dict(map='F'*75),dict(map='g'*75),dict(map='0'+'f'*75),
                        dict(changes=1,at=2,seq=53,frame=1),dict(changes=2,at=300,seq=2,frame=1),
                        dict(changes=1,at=2,seq=53,frame=300),dict(changes=1,at=2,seq=46,frame=9,
                             map='0'*74+'3',rx=2)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                q.decode(adjust(raw('clean'),**changes))

    def test_crossed_local(self):
        x=raw('clean')
        for y in (adjust(x,base=0),adjust(x,parent=2),adjust(x,session=2),adjust(x,generation=2),
                  x.replace(b'crc=b9a27f3a',b'crc=11111111'),x.replace(b'received=300',b'received=301'),
                  x.replace(b'duplicate=0',b'duplicate=1',1),x.replace(b'bytes=320',b'bytes=319',1),
                  adjust(x,changes=1,at=3,seq=51,frame=2)):
            with self.assertRaises(ValueError):
                q.join(y)

    def test_sparse_peers_do_not_share_a_counter(self):
        args=paired()
        before=copy.deepcopy(args)
        out=q.join(*args)
        self.assertEqual(args,before)
        self.assertIsNone(out['unknown'])
        self.assertEqual(out['peer']['missing_source_indices'],[5,32])
        self.assertEqual(out['peer']['first_g_psn'],5)
        self.assertEqual(out['direct_seq_ramp'][0],[61,9])
        self.assertEqual(out['event_ramp'][-1],[351,299])
        self.assertEqual(out['peer']['g_owner']['generation'],42)
        self.assertEqual(out['peer']['t_generation'],4)
        self.assertEqual(out['peer']['t_owner'],[7,6,0,1])
        self.assertEqual(len(out['event_ramp']),5)

    def test_unknown_limits(self):
        x,b,m,c=paired()
        self.assertIsNone(q.join(x,b)['event_ramp'])
        self.assertEqual(q.join(x,b)['peer']['missing_source_indices'],[5,32])
        for key in ('tx_dispatch','first_tx_handoff','tx_handoff','owner','binding','tx_selection'):
            copy_b=dict(b)
            del copy_b[key]
            out=q.join(x,copy_b,m,c)
            self.assertIsNone(out['peer'])
            self.assertIsNotNone(out['unknown'])
        for key in ('suite_binding','same_member','source_order'):
            altered=copy.deepcopy(b)
            altered['fangge_checks'][key]=False
            self.assertIsNone(q.join(x,altered,m,c)['peer'])
        b['tx_dispatch']['hci'].pop()
        self.assertIsNone(q.join(x,b,m,c)['peer'])

    def test_counter_shift_preserves_content(self):
        x,b,m,c=paired()
        x=adjust(x,changes=1,at=5,seq=352,frame=299)
        out=q.join(x,b,m,c)
        self.assertEqual(out['peer']['missing_source_indices'],[5,32])
        self.assertIsNone(out['event_ramp'])
        self.assertIsNone(out['local']['t_seq_by_ramp'])

    def test_peer_mismatch(self):
        for k,v,o in [('tx_selection','epoch',9), ('first_tx_icb','psn',4),
                      ('rx_lead','due',1450000),('tx_dispatch','generation',4),
                      ('tx_handoff','slot',2),('binding','g_connection',2),
                      ('binding','t_acb',1),('binding','instant',11001),
                      ('fangge','tx_indices',[5,9,9,11,12,32,299])]:
            x,b,m,c=paired()
            b[k][v]=o
            with self.subTest(key=k,field=v), self.assertRaises(ValueError):
                q.join(x,b,m,c)
        x,b,m,c=paired()
        for y in (x.replace(b'source_generation=4',b'source_generation=7'),
                  x.replace(b'epoch=6',b'epoch=4'),x.replace(b'sdu=61',b'sdu=51'),
                  x.replace(b'instant=11000',b'instant=11001'),
                  adjust(x,map=f'{(1<<298)|0x1e00:075x}')):
            with self.assertRaises(ValueError):
                q.join(y,b,m,c)

    def test_crossed_same_ids_other_source_start(self):
        x,b,m,c=paired()
        b['ws63']['SOURCE_RUN'][0]['first_us']+=1
        with self.assertRaisesRegex(ValueError,'first_us'):
            q.join(x,b,m,c)
        x,b,m,c=paired()
        b['first_tx_icb']['observed_us']=1449999
        with self.assertRaisesRegex(ValueError,'early first G TX'):
            q.join(x,b,m,c)
        x,b,m,c=paired()
        b['tx_dispatch']['group_handle']=1
        with self.assertRaisesRegex(ValueError,'group_handle'):
            q.join(x,b,m,c)

    def test_different_clean_set_same_total(self):
        x,b,m,c=paired()
        c[351],c[350]=c[350],c[351]
        m['event_track']['codes']=''.join('2' if length else '1' for _,length in c)
        with self.assertRaisesRegex(ValueError,'clean events'):
            q.join(x,b,m,c)


if __name__=='__main__':
    unittest.main(verbosity=2)
