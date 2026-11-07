"""Pair-join guards with modeled upstream parsers; real UART replay is separate."""
import copy
import unittest
from unittest.mock import patch
from contextlib import ExitStack
from pcm_profile import expected_wire
from host_failure_evidence import native_error_pair_review


def fixture():
    data=[];manifests=[];cycles=[];statuses=[];errors=[]
    for node,parent,epoch,rx in ((1,91,4,1),(2,72,9,40)):
        data.append((f'[AUDIOCTRL] BOOT node={node}\n[AUDIOPCM] BOOT node={node}\n'
            f'[AUDIOCTRL] SERVICE_CHANNEL_READY owner={parent} wire={expected_wire(123).hex()} map=ffffffffffffffffff07\n').encode())
        manifests.append(dict(control_node=node,pcm_rx_status_version=1,pcm_format={}))
        cycles.append(dict(observation_pass=True,child_install=dict(observation_pass=True,
            records=dict(child=dict(generation=parent,epoch=epoch,iob=3))),
            records=dict(CYCLE_NATIVE=[dict(parent=parent,native_epoch=epoch,rx_epoch=rx),
                                      dict(parent=parent,native_epoch=epoch,rx_epoch=rx+1)])))
        statuses.append(dict(distribution_complete=True,header=dict(errors=2),
            bins=[dict(signature=0x8001,count=1),dict(signature=0x8008,count=1)]))
        errors.append(dict(pass_=True,headers=[dict(generation=epoch,seen=2)],
            rows=[dict(event=62,status=0x8081),dict(event=152 if node==1 else 153,status=0x8008)]))
        errors[-1]['pass']=errors[-1].pop('pass_')
    return data,manifests,cycles,statuses,errors


class NativeErrorPair(unittest.TestCase):
    def invoke(self,case):
        data,m,cycles,statuses,errors=case
        side=lambda d:0 if b'node=1\n' in d else 1
        with ExitStack() as stack:
            stack.enter_context(patch('host_failure_evidence.timed_restart_observation',
                side_effect=lambda d,n,*a,**k:copy.deepcopy(cycles[n-1])))
            stack.enter_context(patch('host_failure_evidence.rx_status_observation',
                side_effect=lambda d,*a:copy.deepcopy(statuses[side(d)])))
            stack.enter_context(patch('host_failure_evidence.rx_error_observation',
                side_effect=lambda d:copy.deepcopy(errors[side(d)])))
            return native_error_pair_review(data[0],m[0],data[1],m[1])

    def test_native_and_rx_epochs_are_local_and_distinct(self):
        r=self.invoke(fixture());self.assertTrue(r['observation_pass'],r)
        self.assertEqual([r['boards'][s]['native_epoch'] for s in ('g','t')],[4,9])
        self.assertEqual([r['boards'][s]['local_rx_epochs'] for s in ('g','t')],[[1,2],[40,41]])
        self.assertEqual(r['event_candidates'][0]['event'],62)
        self.assertEqual(r['event_candidates'][0]['g_rows'][0]['status'],0x8081)
        self.assertEqual(r['total_error_descriptors'],4)
        for k in ('full_acceptance','physical_simultaneity_proven','per_sdu_correspondence_proven'):
            self.assertFalse(r[k])
        self.assertIsNone(r['actual_error_channel'])
        self.assertFalse(r['event_candidates'][0]['event_wrap_ambiguity_excluded'])

    def test_rejects_wrong_native_owner_and_incomplete_upstream_evidence(self):
        for change in range(8):
            x=fixture();cycles,status,errors=x[2:]
            if change==0:cycles[0]['records']['CYCLE_NATIVE'][0]['native_epoch']=1
            if change==1:cycles[1]['records']['CYCLE_NATIVE'][1]['parent']=91
            if change==2:cycles[0]['child_install']['observation_pass']=False
            if change==3:cycles[1]['observation_pass']=False
            if change==4:status[0]['distribution_complete']=False
            if change==5:errors[1]['pass']=False
            if change==6:errors[0]['headers'][0]['generation']=1
            if change==7:errors[1]['headers'][0]['seen']=3
            with self.subTest(change=change):self.assertFalse(self.invoke(x)['observation_pass'])

    def test_rejects_typed_role_selection_boot_and_wire_mismatch(self):
        for change in range(8):
            x=fixture();data,m=x[:2]
            if change==0:m[0]['control_node']=True
            if change==1:m[1]['control_node']=1
            if change==2:m[1]['pcm_rx_status_version']='1'
            if change==3:data[0]+=data[0]
            if change==4:data[1]=data[1].replace(b'wire=',b'wire=0',1)
            if change==5:data[1]=data[1].replace(b'map=ffffffffffffffffff07',b'map=ffffffffffffffffff06')
            if change==6:data[0]+=b'[AUDIOCTRL] SERVICE_CHANNEL_READY bad=1\n'
            if change==7:data[1]=data[1].replace(expected_wire(123).hex().encode(),expected_wire(124).hex().encode())
            with self.subTest(change=change):self.assertFalse(self.invoke(x)['observation_pass'])

    def test_raw_samples_must_fit_masked_distribution(self):
        x=fixture();x[4][0]['rows'][1]['status']=0x8081
        self.assertFalse(self.invoke(x)['observation_pass'])

    def test_empty_intersection_is_not_no_error_or_no_common_cause(self):
        x=fixture();x[4][1]['rows'][0]['event']=63
        r=self.invoke(x);self.assertTrue(r['observation_pass']);self.assertEqual(r['event_candidates'],[])
        self.assertEqual(r['total_error_descriptors'],4);self.assertFalse(r['full_acceptance'])

    def test_no_native_errors_has_empty_samples(self):
        x=fixture()
        for side in range(2):
            x[3][side].update(header=dict(errors=0),bins=[])
            x[4][side].update(headers=[dict(generation=(4,9)[side],seen=0)],rows=[])
        r=self.invoke(x);self.assertTrue(r['observation_pass']);self.assertEqual(r['bounded_sample_count'],0)


if __name__=='__main__':unittest.main()
