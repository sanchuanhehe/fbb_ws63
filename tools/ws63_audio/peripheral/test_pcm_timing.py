import copy
import unittest
from pcm_timing import board,pair,capture_enclosure


def fixture(node):
    offset=0 if node==1 else 5_000_000
    samples=[1000,100000+node*1000,163000-node*1000,200000]
    rows=['[AUDIOPCM] GPIO_TRACE version=1 node=%d session=1 parent=%d stream=%d epoch=9 id=123 instant=456 count=8 edges=4 fault=0 restored=1 irq=0\n'%(node,node+2,node+5)]
    for i,(kind,frame) in enumerate(((0,0),(1,32),(2,32),(3,0))):
        t=samples[i]+offset
        rows.append(f'[AUDIOPCM] GPIO_EDGE ordinal={i+1} kind={kind} frame={frame} level={(i+1)%2} before={t-2} after={t+2} irq=0\n')
    for frame in range(32,257,32):
        if frame==32:
            t=samples[1]+offset;c=samples[2]+offset
            rows.append(f'[AUDIOPCM] GPIO_TX frame=32 generated=1 submitted=1 ticket=10 result=0 mapped=1 raw=1 counter={700 if node==1 else 900} enter={t-12} done={t-4} before={t+3} after={t+6} edge=2 irq=0\n')
            rows.append(f'[AUDIOPCM] GPIO_RX frame=32 seen=1 consumed=1 sequence={900 if node==1 else 700} received={c-60000} enter={c-8} done={c-3} edge=3 irq=0\n')
        else:
            rows.append(f'[AUDIOPCM] GPIO_TX frame={frame} generated=0 submitted=0 ticket=0 result=0 mapped=0 raw=0 counter=0 enter=0 done=0 before=0 after=0 edge=0 irq=0\n')
            rows.append(f'[AUDIOPCM] GPIO_RX frame={frame} seen=0 consumed=0 sequence=0 received=0 enter=0 done=0 edge=0 irq=0\n')
    channel=dict(initial=0,edge_count=4,first_edge_samples=samples)
    return ''.join(rows).encode(),channel


class TimingTest(unittest.TestCase):
    def test_capture_enclosure_and_selected_campaign(self):
        metadata=dict(capture_rc=0,campaign_rc=1,campaign_command=['python','campaign.py','selected'],
            capture_command=['capture','resources','DSLogic U3Pro32','60','/tmp/capture/capture.raw'],
            campaign_start_monotonic=2.0,campaign_end_monotonic=3.0)
        log='event=103 monotonic_us=1000000\nevent=102 monotonic_us=4000000\n'
        self.assertTrue(capture_enclosure(metadata,log,'/tmp/selected','/tmp/capture'))
        for changes in ({'capture_rc':1},{'campaign_rc':2},{'campaign_start_monotonic':0.5},
                        {'campaign_end_monotonic':4.5},{'campaign_command':['python','x','wrong']}):
            with self.assertRaises(ValueError):capture_enclosure(dict(metadata,**changes),log,'/tmp/selected','/tmp/capture')
        with self.assertRaises(ValueError):capture_enclosure(metadata,log+log,'/tmp/selected','/tmp/capture')

    def test_capture_rejects_unselected_builds_before_output_or_reset(self):
        import contextlib,io,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        import capture_pcm
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'artifacts/ws63-audio').mkdir(parents=True)
            for n in (1,2):
                b=root/str(n);b.mkdir()
                (b/'manifest.json').write_text(json.dumps({'pcm_gpio_trace_experiment':False}))
            args=['capture_pcm','new','--campaign-name','campaign','--node1-build',str(root/'1'),
                  '--node2-build',str(root/'2'),'--client-serial','23121305','--capture-binary','unused']
            with patch.object(capture_pcm,'ROOT',root),patch('sys.argv',args), \
                 patch.object(capture_pcm.subprocess,'Popen') as process,contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):capture_pcm.main()
                process.assert_not_called()
            self.assertEqual(list((root/'artifacts/ws63-audio').iterdir()),[])

    def test_sdu_identity_not_adjacent_pulses_or_unsynchronized_clocks(self):
        observed={n:board(*fixture(n),n) for n in (1,2)}
        r=pair(observed)
        for direction in ('1->2','2->1'):
            row=r['directions'][direction]['samples'][0]
            self.assertEqual(row['nominal_gpio_interval_us'],60000)
            self.assertLess(row['nominal_operation_interval_us'][0],60000)
            self.assertGreater(row['nominal_operation_interval_us'][1],60000)
            self.assertEqual(len(r['directions'][direction]['excluded']),7)
        self.assertFalse(r['full_acceptance']);self.assertFalse(r['latency_100ms_acceptance'])
        self.assertFalse(r['absolute_timebase_calibrated'])
        bad=copy.deepcopy(observed);bad[2]['rx'][0]['sequence']=701
        with self.assertRaises(ValueError):pair(bad)
        bad=copy.deepcopy(observed);bad[2]['header']['instant']+=80
        with self.assertRaises(ValueError):pair(bad)

    def test_missing_extra_edges_and_clock_inconsistency_rejected(self):
        raw,ch=fixture(1)
        for bad in (dict(ch,edge_count=5),dict(ch,initial=1),
                    dict(ch,first_edge_samples=[1000,102000,162000,200000]),
                    dict(ch,first_edge_samples=[1000,101000,200000,162000])):
            with self.assertRaises(ValueError):board(raw,bad,1)
        for old,new in ((b'fault=0',b'fault=-9'),(b'restored=1',b'restored=0'),
                        (b'ordinal=2',b'ordinal=1'),(b'edge=3',b'edge=2'),
                        (b'seen=1 consumed=1',b'seen=0 consumed=1'),
                        (b'generated=1 submitted=1',b'generated=0 submitted=1'),
                        (b'ticket=10 result=0',b'ticket=0 result=0'),
                        (b'GPIO_RX frame=64',b'GPIO_RX frame=32')):
            with self.assertRaises(ValueError):board(raw.replace(old,new,1),ch,1)

    def test_missing_consume_never_promoted_to_success(self):
        b={n:board(*fixture(n),n) for n in (1,2)}
        b[2]['rx'][0]['consumed']=0
        result=pair(b)
        self.assertEqual(result['directions']['1->2']['samples'],[])
        self.assertEqual(len(result['directions']['1->2']['excluded']),8)
        self.assertFalse(result['latency_100ms_acceptance'])
        b[2]['rx'][0]['consumed']=1;b[1]['tx'][0]['raw']=0
        self.assertEqual(pair(b)['directions']['1->2']['samples'],[])

if __name__=='__main__':unittest.main()
