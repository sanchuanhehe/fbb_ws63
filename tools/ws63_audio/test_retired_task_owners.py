"""Offline stopped-media/TaskCB evidence guards; never attach to a board."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from retired_task_owners import owner_fields,task_fields,observation,capture_round
from application_radio_role import round_nodes


class RetiredOwners(unittest.TestCase):
    def test_frozen_application_nodes_follow_explicit_client_role(self):
        row=dict(G='23121301',T='23121305',index=1,arm='B')
        legacy=(('23121305',1),('23121301',2))
        self.assertEqual(round_nodes({},row),legacy)
        self.assertEqual(round_nodes(dict(client_radio_role=1,rounds=[row]),row),legacy)
        self.assertEqual(round_nodes(dict(client_radio_role=0,rounds=[row]),row),
                         (('23121301',1),('23121305',2)))
        for bad in (False,2,'0',None):
            with self.assertRaises(ValueError):round_nodes(dict(client_radio_role=bad,rounds=[row]),row)
        with self.assertRaises(ValueError):round_nodes(dict(client_radio_role=0,rounds=[row]),dict(row,index=2))

    def test_idle_build_requires_its_real_policy_and_timer_retired_in_both_snapshots(self):
        a,b,e=self.fixture()
        extra={k:0 for k in set(owner_fields(True))-set(owner_fields())}
        a.update(extra);b.update(extra)
        r=observation(a,b,e,True);self.assertTrue(r['observation_pass'],r)
        self.assertTrue(r['checks']['idle_policy_retired'])
        for k in extra:
            for before,after in ((dict(a,**{k:1}),b),(a,dict(b,**{k:1}))):
                self.assertFalse(observation(before,after,e,True)['observation_pass'],k)
            missing=dict(a);del missing[k]
            self.assertFalse(observation(missing,b,e,True)['observation_pass'],k)
        self.assertFalse(observation(a,dict(b,executed=a['executed']),e,True)['observation_pass'])
        with self.assertRaises(ValueError):owner_fields(1)

    @staticmethod
    def fixture():
        a=dict.fromkeys(owner_fields(),0)
        a.update(host_tid=15,producer_tid=14,have_tid=1,enabled=1,pending=1,producing=1,
            publication=10,posted=10,executed=9,task_array=0xa1d000,task_count=28,endpoint_phase=8,credits=2)
        b=dict(a,publication=11,posted=11,executed=10,pending=0,producing=0)
        entries=dict(Host=0x371234,producer=0x251234,observed_BT=0x14d368)
        for name,tid,priority in (('Host',15,11),('producer',14,25),('observed_BT',6,1)):
            b[name+'_state_priority']=8|(priority<<16)
            b[name+'_ID_entry']=tid|(entries[name]<<32)
        return a,b,entries

    def test_empty_transient_borrow_is_not_a_media_resource(self):
        a,b,e=self.fixture();r=observation(a,b,e)
        self.assertTrue(r['observation_pass'],r);self.assertFalse(r['full_acceptance'])
        self.assertEqual(r['tasks']['producer']['priority'],25)
        for pending,producing in ((0,0),(1,0),(1,1)):
            self.assertTrue(observation(dict(a,pending=pending,producing=producing),b,e)['observation_pass'])

    def test_elevated_relay_preparation_readback_requires_retired_scratch(self):
        a,b,e=self.fixture()
        fields=set(owner_fields(source_prepare=True))-set(owner_fields())
        a.update(dict.fromkeys(fields,0));b.update(dict.fromkeys(fields,0))
        self.assertFalse(observation(a,b,e,relay_ready=True,source_prepare=True)['observation_pass'])
        b['producer_state_priority']=8|(10<<16)
        r=observation(a,b,e,relay_ready=True,source_prepare=True)
        self.assertTrue(r['observation_pass'],r)
        self.assertTrue(r['checks']['scratch_retired'])
        for k in fields:
            self.assertFalse(observation(dict(a,**{k:1}),b,e,relay_ready=True,source_prepare=True)['observation_pass'],k)
            self.assertFalse(observation(a,dict(b,**{k:1}),e,relay_ready=True,source_prepare=True)['observation_pass'],k)

    def test_active_media_or_any_original_resource_still_fails(self):
        from periodic_native_snapshot import QUIET
        a,b,e=self.fixture()
        for k in QUIET:
            self.assertFalse(observation(dict(a,**{k:1}),b,e)['observation_pass'],k)
        for k,v in (('endpoint_phase',4),('core_state',4),('credits',1),('tx_used',1),('rx_used',1)):
            self.assertFalse(observation(dict(a,**{k:v}),dict(b,**{k:v}),e)['observation_pass'],k)

    def test_no_progress_wrong_owner_deleted_task_priority_or_entry_fail(self):
        a,b,e=self.fixture()
        for k,v in (('posted',10),('executed',9),('host_tid',16),('producer_tid',15),('have_tid',0),
                    ('enabled',0),('producing',2),('task_array',0xa1d001),('Host_ID_entry',0),
                    ('producer_state_priority',8|(10<<16)),('Host_state_priority',9|(11<<16))):
            self.assertFalse(observation(a,dict(b,**{k:v}),e)['observation_pass'],k)
        self.assertFalse(observation(a,b,dict(e,observed_BT=0x14d36a))['observation_pass'])

    def test_missing_bool_or_overflow_not_silently_zeroed(self):
        a,b,e=self.fixture()
        for k in a:
            small=dict(a);del small[k]
            self.assertFalse(observation(small,b,e)['observation_pass'],k)
        for k in ('pending','posted','have_tid'):
            self.assertFalse(observation(dict(a,**{k:True}),b,e)['observation_pass'],k)
        self.assertFalse(observation(a,dict(b,posted=2**32),e)['observation_pass'])

    def test_derived_reads_are_bounded_before_target_access(self):
        a,_,_=self.fixture();f=task_fields(a)
        self.assertEqual(f['Host_ID_entry'],dict(address=0xa1d000+15*108+20,size=8))
        for k,v in (('task_array',0xa7fff0),('task_array',0xa1d001),('task_count',129),('task_count',0),('producer_tid',6),('host_tid',28)):
            with self.assertRaises(ValueError):task_fields(dict(a,**{k:v}))

    def test_missing_retirement_image_or_wrong_pair_never_runs_gdb_or_target(self):
        from periodic_native_snapshot import ROOT
        s=dict(plan=dict(T='23121305',G='23121301'),resources=dict(resources_quiet=True,CPU_resumed=True),runtime_code=dict(pass_=True))
        for group,k,bad in (('resources','resources_quiet',False),('resources','CPU_resumed',False),
                            ('runtime_code','pass_',False),('resources','resources_quiet',1),('plan','G','23121309')):
            q=copy.deepcopy(s);q[group][k]=bad
            with patch.object(Path,'read_text',side_effect=[json.dumps(q),'{}']), \
                 patch('retired_task_owners.subprocess.check_output') as gdb, \
                 patch('retired_task_owners.subprocess.run') as target:
                with self.assertRaises(ValueError):capture_round(Path('/tmp/round'),Path('/tmp/plan'),ROOT/'artifacts/not-created')
                gdb.assert_not_called();target.assert_not_called()


if __name__=='__main__':unittest.main()
