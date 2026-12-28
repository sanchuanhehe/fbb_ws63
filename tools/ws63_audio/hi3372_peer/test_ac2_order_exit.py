"""Offline AC2_ORDER regression. All mutations are in memory. No devices or fresh snapshots."""
import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ac2_order_exit as x


class OrderExit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=x._sealed()
        cls.ref,cls.edges=x._reference(cls.plan)
        cls.r=json.loads(x._file(x.RESULT,x.DECODE))
        uart,offset,_=x.o.t_window(x.TRIAL)
        cls.raw=uart[offset:]

    def fault(self,r=None,raw=None):
        return x._fault(self.r if r is None else r,self.raw if raw is None else raw,
                        self.plan,self.ref,self.edges)

    def reject(self,*changes):
        for path,value in changes:
            r=deepcopy(self.r)
            obj=r
            for part in path[:-1]:
                obj=obj[part]
            self.assertNotEqual(obj[path[-1]],value)
            obj[path[-1]]=value
            with self.subTest(path=path),self.assertRaises(ValueError):
                self.fault(r=r)

    def change(self,tag,old,new):
        line,=[s for s in self.raw.splitlines(keepends=True) if s.split()[1:2]==[tag.encode()]]
        self.assertEqual(line.count(old.encode()),1)
        return self.raw.replace(line,line.replace(old.encode(),new.encode()))

    def test_sealed_replay_has_no_hardware_or_positive_media_verdict(self):
        with patch.object(subprocess,'Popen',side_effect=AssertionError), \
             patch.object(x.o,'operation',side_effect=AssertionError), \
             patch.object(x.previous,'reread',side_effect=AssertionError):
            result=x.check()
        self.assertTrue(all(result[n] is True for n in ['quarantine','archived_retired_snapshot',
            't_accounted','t_public_balanced','t_watch_retired','t_selected_references_drained']))
        self.assertTrue(all(result[n] is False for n in ['snapshot_verified','read_authorized',
            'same_boot_reuse','normal_release','media_pass','g_credit_snapshot','g_order_observed',
            't_all_host_references_proved']))
        self.assertIsNone(result['g_global_credit_restored'])
        self.assertIsNone(result['g_all_references_released'])
        self.assertEqual((result['objects'],result['code_witnesses']),(48,2))
        self.assertEqual(result['raw_decode_sha256'],x.DECODE)

    def test_no_crossed_seals(self):
        for key in ('SEAL','INSTALL_SEAL','SETUP_SEAL','PLAN','T_READBACK','G_RECEIPT','T_RECEIPT','DECODE'):
            with self.subTest(pin=key),patch.object(x,key,'0'*64),self.assertRaises(ValueError):
                x.check()

    def test_standalone_ap1_and_current_t_elf(self):
        self.assertEqual(self.edges,(0x34ca02,0x34d774))
        with self.assertRaises(ValueError):
            x._reference(self.plan|dict(ws63_elf=x.o.stock.RX_LABELLED.elf))
        with self.assertRaises(ValueError):
            x._fault(self.r,self.raw,self.plan,self.ref,self.edges[::-1])

    def test_no_stale_snapshots(self):
        idle=x.o.outdir(x.TRIAL,'idle')
        with self.assertRaises(ValueError):
            x.previous._retired_g(lambda tag:x._file(idle/(tag+'.bin')))

    def test_raw_boundary_order_and_duplicate_watch(self):
        lines=self.raw.splitlines(keepends=True)
        tags=[s.split()[1:2] for s in lines]
        a,b=(tags.index([tag]) for tag in (b'FAULT_CONTROL_RETIRED',b'REARM_POOLS'))
        altered=lines.copy()
        altered[a],altered[b]=altered[b],altered[a]
        watch=lines[tags.index([b'PREBIND_WATCH'])]
        for raw in (b''.join(altered),self.raw+watch,self.raw.replace(watch,b'')):
            with self.assertRaises(ValueError):
                self.fault(raw=raw)

    def test_auth_handoff_and_reference_lifetime(self):
        for tag,old,new in [
            ('BOUND','generation=1','generation=2'),
            ('PREBIND_RETIRED','delivered=1','delivered=0'),
            ('TM_RETIRED','queued=40','queued=41'),
            ('TM_HANDOFF_RETIRED','core_full=0','core_full=1'),
            ('SERVICE_NOTIFICATIONS_RETIRED','pending=0','pending=1'),
            ('CONNECTION_RETIRED','faults=0','faults=1'),
            ('HCI_FRAGMENT_RETIRED','nonempty=0','nonempty=1'),
            ('HCI_COMMANDS_RETIRED','removed=2','removed=1'),
            ('HCI_TIMERS_RETIRED','deleted=2','deleted=1'),
            ('HCI_QUEUE_RETIRED','executed=40','executed=39'),
            ('SECURITY_HCI_NODE_RETIRED','freed=73','freed=72'),
            ('FAULT_CONTROL_RETIRED','local_db=retained','local_db=none'),
            ('QUERY_RESPONDER_END','reason=17','reason=16')]:
            with self.subTest(tag=tag),self.assertRaises(ValueError):
                x._watch(self.change(tag,old,new))

    def test_native_and_fault_shapes_are_distinct(self):
        for tag,old,new in [
            ('SERVICE_CHANNEL_FAULT_RETIRED',' fault=-3',' fault=-8'),
            ('SERVICE_CHANNEL_FAULT_RETIRED','txpd=0','txpd=1'),
            ('CHANNEL_FIRST_PARENT','closing=1','closing=0'),
            ('REARM_POOLS','credits=2','credits=1'),
            ('REARM_RETIRED','state=parked','state=working'),
            ('TX_RAW_SOURCE','context=0','context=2'),
            ('TX_RETIRE_TRACK','count=96','count=98'),
            ('FAULT_POOLS','completed=1','completed=0'),
            ('FAULT_TX_FINAL','initial_used=1','initial_used=0'),
            ('FAULT_TX_FINAL','unconfirmed=96','unconfirmed=95')]:
            with self.subTest(tag=tag,field=old),self.assertRaises(ValueError):
                self.fault(raw=self.change(tag,old,new))

    def test_t_counts_are_not_member_events_or_receipt(self):
        a=self.fault()
        self.assertEqual([a[k] for k in ['t_generated','t_rejected','t_submitted','t_end_errors',
            't_initial_used','t_dispatched','t_returned','t_unconfirmed','t_before_dispatch_cancelled',
            't_after_dispatch_cancelled','t_final_credits']],[98,2,96,95,1,96,96,96,0,0,2])
        self.assertEqual(a['t_program_gaps'],[19,29])
        self.reject((('ws63','FAULT_SOURCE_RUN',0,'generated'),99),
                    (('ws63','END',0,'submitted'),97),
                    (('ws63','END',0,'tx_error'),96),
                    (('ws63','END',0,'rejected'),1),
                    (('ws63','fault_tx_final','record','cancelled'),1),
                    (('ws63','fault_tx_final','record','completed'),1),
                    (('ws63','TX_LEDGER',0,'returned'),95),
                    (('ws63','TX_LEDGER',0,'raw00'),28))

    def test_t_credits_watchdog_and_references(self):
        self.reject((('ws63','CORE_FAULT_RX',0,'credits'),1),
                    (('ws63','CORE_FAULT',0,'observed_us'),9640941),
                    (('ws63','RX_CUSTODY',0,'borrowed'),1),
                    (('ws63','RX_CUSTODY',0,'active_bindings'),1),
                    (('ws63','RX_NATIVE',0,'used'),1),
                    (('ws63','REARM_RETIRED',0,'credits'),1),
                    (('ws63_pools','buffers'),1),
                    (('rx_labels','complete'),False))

    def test_g_tail_is_post_down_and_does_not_fix_strict_order(self):
        a=self.fault()
        self.assertEqual([a['g_accepted'],a['g_applied'],a['g_tail_order'],a['g_tail_credit']],
                         [88,87,[175,176,177],[15,16]])
        self.reject((('credit_tail','samples','down','order'),176),
                    (('credit_tail','samples','before','pending'),0),
                    (('credit_tail','samples','after','credit'),15),
                    (('credit_tail','samples','after','returns'),87),
                    (('loss_tail','reconciled'),False),
                    (('media_completions','applied'),88),
                    (('media_completions','balanced'),True),
                    (('order_observed',),True),
                    (('errors',),{}))

    def test_g_isolated_not_released(self):
        self.reject((('normal_release',),True),
                    (('same_boot_reuse',),True),
                    (('media_pass',),True),
                    (('fangge','available','final_credit'),True),
                    (('fangge','tx_indices',1),2),
                    (('tx_dispatch','hci_without_return'),[87]),
                    (('fault_owners','group_counts',0),1),
                    (('fault_owners','list_empty'),False),
                    (('fault_owners','both_cancelled'),False),
                    (('terminal_loss','quarantine'),False),
                    (('boundary','samples','peer_stop_exit','in_flight'),1),
                    (('icb_accounting','terminal_settled'),True))


if __name__=='__main__':
    unittest.main()
