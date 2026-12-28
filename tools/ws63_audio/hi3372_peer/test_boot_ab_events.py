"""No device operations. In-memory fixtures and optional frozen v9 replay."""
from copy import deepcopy
import unittest
import boot_ab_events as run


def ledger(n=140):
    return [dict(t_event=e,t_rx_class='0x8001' if e%41==3 else 'clean_zero',t_rxpd_raw_length=0,
                 projected_mhz=2438,t_ticket=None,t_retire_delta=None,g_psn=None,g_consumed=None,
                 first_clock_event=None,first_to_retire_ticks=None,first_minus_deadline_ticks=None,
                 first_phase_ticks=None,first_status=None,pd10_mask=None,g_index_if_fixed_offset=None,
                 t_callback_ramp=None) for e in range(n)]


def fixture(key):
    n = 0 if key=='a' else 7
    identity = {k:f'{v+n:064x}' for v,k in enumerate(
        ('seal','plan_sha256','t_signed','t_readback','uart_sha256','t_receipt_sha256','g_receipt_sha256'),1)}
    identity.update(arm=key,pair_sha256='e'*64,trial=f'hi3372-boot-{key}-20261228',g_signed=run.G_SIGNED)
    rows = ledger()
    side = dict(generated=300,accepted=300,callbacks=0,callback_fraction=0,consumed=0,consumed_fraction=0,
                zero=0,cancelled=0,callback_not_consumed=0,source_span_us=2990000,source_elapsed_us=3000000,
                missing=list(range(300)))
    return dict(identity=identity,version=run.VERSION,performance_eligible=False,rf_assessed=False,
                overall='FAIL',events=rows,score=run.summarize(rows),g_to_t=side,t_to_g=side)


class BootEvents(unittest.TestCase):
    def test_fit_train_only(self):
        first = ledger()
        other = deepcopy(first)
        for r in other[41:]:
            r['t_rx_class'] = '0x8001'
        scores = [run.summarize(rows) for rows in (first,other)]
        for period in run.phase.PERIODS:
            a,b = (x['transfer'][str(period)] for x in scores)
            for field in ('origin_us','train_errors','ties'):
                self.assertEqual(a[field],b[field])
            self.assertEqual(sum(a['test'].values()),99)
            self.assertNotEqual(a['test'],b['test'])
            axis = [r['t_rx_class']=='0x8001' for r in first]
            self.assertEqual(a,run.phase.transfer(axis,period))
        self.assertEqual(scores[0]['lag_test']['41']['hits'],2)
        self.assertEqual(scores[0]['lag_all']['41']['hits'],3)

    def test_missing_does_not_shift(self):
        rows = ledger()
        reference = run.summarize(rows)
        for e in (44,93,139):
            rows[e].update(t_rx_class=None,t_rxpd_raw_length=None)
        result = run.summarize(rows)
        self.assertEqual(result['unknown_rx'],3)
        self.assertEqual(result['lag_test']['41']['hits'],1)
        for k,f in result['transfer'].items():
            self.assertEqual(f['origin_us'],reference['transfer'][k]['origin_us'])
            self.assertEqual(sum(f['test'].values()),96)
        rows[40].update(t_rx_class=None,t_rxpd_raw_length=None)
        self.assertIsNone(run.summarize(rows)['test_only'])
        self.assertIsNone(run.summarize(ledger(41))['test_only'])
        self.assertIsNone(run.summarize(ledger(42))['lag_test']['40']['hit_rate'])

    def test_unknown_suffix_preserves_tx_only(self):
        rows = ledger(415)
        for r in rows[384:]:
            r.update(t_rx_class=None,t_rxpd_raw_length=None)
        rows[402].update(t_ticket=1,pd10_mask=0x80,t_retire_delta=1,first_status='unobserved')
        s = run.summarize(rows)
        self.assertEqual(s['unknown_rx'],31)
        self.assertEqual(sum(s['transfer']['102400']['test'].values()),343)
        self.assertIsNone(s['all_t']['g_callbacks'])
        self.assertIsNone(s['all_t']['missing'])
        self.assertIsNone(s['all_t']['first_before_due'])
        self.assertEqual(s['all_t']['first_unknown'],1)
        self.assertEqual(s['all_t']['cross_group'],1)

    def test_clock_and_callback_separation(self):
        rows = ledger()
        rows[60].update(t_ticket=1,t_retire_delta=1,g_consumed=False,pd10_mask=0x80,
                        first_clock_event=60,first_status='observed',first_minus_deadline_ticks=-14,
                        first_phase_ticks=4,first_to_retire_ticks=103)
        rows[61].update(t_ticket=2,t_retire_delta=0,g_consumed=False,g_psn=61,pd10_mask=0x100,
                        first_clock_event=61,first_status='observed',first_minus_deadline_ticks=9,
                        first_phase_ticks=27,first_to_retire_ticks=0)
        s = run.summarize(rows)['all_t']
        self.assertEqual((s['programmed'],s['cross_group'],s['g_callbacks'],s['g_consumed']),(2,1,1,0))
        self.assertEqual(s['clock_return_callback'],{'before/cross/missing':1,'due_or_later/same/callback':1})
        for bad in (dict(t_ticket=2),dict(g_psn=58),dict(g_consumed=True),dict(pd10_mask=1),
                    dict(first_to_retire_ticks=-1),dict(first_status='unobserved'),dict(first_clock_event=62)):
            x = deepcopy(rows)
            x[60].update(bad)
            with self.assertRaises(ValueError):
                run.summarize(x)

    def test_bad_event_or_ramp(self):
        for fault in (dict(t_event=5),dict(t_rx_class='unclassified'),dict(t_rxpd_raw_length=324),
                      dict(t_rx_class=None),dict(t_callback_ramp=32),dict(projected_mhz=2403),
                      dict(first_clock_event=0),dict(g_psn=0),dict(g_consumed=True)):
            rows = ledger()
            rows[0].update(fault)
            with self.assertRaises(ValueError):
                run.summarize(rows)
        rows = ledger()
        rows[64].update(g_index_if_fixed_offset=1)
        rows[66].update(g_index_if_fixed_offset=2)
        with self.assertRaises(ValueError):
            run.summarize(rows)

    def test_cross_arm(self):
        a,b = fixture('a'),fixture('b')
        r = run.compare(a,b)
        self.assertEqual(r['overall'],'FAIL')
        self.assertFalse(r['performance_eligible'])
        self.assertIsNone(r['test_only_changes']['t_inside']['cross_group_rate']['b_minus_a'])
        for wrong in (a,dict(b,identity=dict(b['identity'],t_signed=a['identity']['t_signed'])),
                      dict(b,identity=dict(b['identity'],arm='a')),dict(b,score={}),
                      dict(b,identity=dict(b['identity'],pair_sha256='d'*64))):
            with self.assertRaises(ValueError):
                run.compare(a,wrong)
        with self.assertRaises(ValueError):
            run.compare(b,a)

    @unittest.skipUnless((run.phase.ROOT/run.V9/'SHA256SUMS').is_file(),'archived v9 unavailable')
    def test_frozen_v9(self):
        r = run.v9()
        self.assertEqual(r['overall'],'FAIL')
        self.assertFalse(r['performance_eligible'])
        self.assertEqual(r['events'][243]['projected_mhz'],2410)
        self.assertEqual(r['events'][243]['g_psn'],243)
        s = r['score']
        self.assertEqual(s['events'],363)
        self.assertEqual(s['transfer']['102400']['origin_us'],74800)
        self.assertEqual(s['transfer']['102400']['test'],dict(tp=30,fn=5,fp=6,tn=281))
        self.assertEqual(s['transfer']['102400']['tied_test_range']['tp'],[30,32])
        self.assertEqual([s['lag_test'][k]['hits'] for k in ('40','41','42')],[0,24,0])
        self.assertEqual([s['lag_all'][k]['eligible'] for k in ('40','41','42')],[37,37,37])
        self.assertEqual(s['all_t']['txpd10'],dict([('080',34),('100',266)]))
        for d,expected in zip(('g_to_t','t_to_g'),((255,255,45,43),(266,265,34,35)),strict=True):
            x = r[d]
            self.assertEqual((x['callbacks'],x['consumed'],len(x['missing']),x['zero']),expected)
        self.assertEqual(r['t_to_g']['retirement']['unconfirmed'],300)
        self.assertEqual(r['g_to_t']['unfilled_source_slots'],2)
        self.assertEqual(s['test_only']['t_inside']['cross_group'],11)
        self.assertEqual(s['test_only']['t_outside']['cross_group'],19)


if __name__ == '__main__':
    unittest.main()
