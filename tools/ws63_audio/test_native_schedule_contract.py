"""Reject incomplete/mutated instruction-composition evidence; no devices."""
import copy
import json
from pathlib import Path
import unittest
from native_schedule_contract import validate
from prepare_overlay import IOB_CONFIG_ALIASES

class ScheduleContractTest(unittest.TestCase):
    @staticmethod
    def row(kind=0,role=0):
        raw=(0x2e0001).to_bytes(4,'little')+(1000).to_bytes(4,'little')+(160).to_bytes(4,'little')
        raw+=(12750).to_bytes(4,'little')+(12500).to_bytes(4,'little')+bytes(6)+(20).to_bytes(2,'little')+bytes((0x83,role,2,5,0,0,0,0))
        captured=bytearray(raw)
        if kind==2:captured[31]=6
        before=bytearray(72)
        before[4:16]=(160).to_bytes(4,'little')+(12750).to_bytes(4,'little')+(12500).to_bytes(4,'little')
        before[22]=role;before[23]=2;before[27]=2;before[30:33]=bytes((0x21,0x32,0x43));before[54]=98
        entries=[dict(name=n,pc='0xa70000') for n in ('evt_task_gle_iob_create_es_task','evt_task_comm_task_start')]
        entries[1]['argument']=raw.hex();after=bytearray(before);stores=[]
        if kind not in (2,3):
            entries += [dict(name=n,pc='0xa70100') for n in ('evt_task_comm_task_update','evt_sched_update_task')]
            native=bytearray(raw);native[8:20]=(80).to_bytes(4,'little')+(6250).to_bytes(4,'little')+(6500).to_bytes(4,'little')
            entries[2]['argument']=native.hex()
            if kind!=4:
                entries += [dict(name='es_check_param',pc='0x139cec'),dict(name='es_update_elt_by_param',pc='0x139dd4')]
                after[4:16]=(80).to_bytes(4,'little')+(6251 if kind==6 else 6250).to_bytes(4,'little')+(6500).to_bytes(4,'little')
                after[35]=0x43
                stores=[dict(offset=o,width=w,value=v,pc=hex(0x139de0+i*2)) for i,(o,w,v) in enumerate(
                    ((4,4,80),(8,4,6250),(12,4,6500),(16,4,0),(24,1,0),(25,1,0),(30,1,0x21),(31,1,0x32),(32,1,0x43)))]
        return dict(kind=kind,role=role,status=1,line=0,retained=0 if kind in (2,3) else 1,inserted=1,
            duration_calls=0 if kind in (2,3,4) else 1,guard_calls=0 if kind==2 else 1 if kind in (3,4) else 2,
            entries=entries,before=before.hex(),after=after.hex(),captured_after=captured.hex(),rom_writes=stores)

    def test_roles_and_declared_injections(self):
        for kind in range(9):
            for role in (0,1):self.assertTrue(validate(self.row(kind,role)),(kind,role))

    def test_native_constructor_update_and_readback_are_independent(self):
        for field in ('status','line','retained','inserted','duration_calls','guard_calls'):
            row=self.row();row[field]+=1;self.assertFalse(validate(row),field)
        for field in ('kind','role','status','retained'):
            row=self.row();row[field]=bool(row[field]);self.assertFalse(validate(row),field)
        for field in ('before','after','captured_after'):
            row=self.row();row[field]='';self.assertFalse(validate(row),field)
        row=self.row();row['after']=row['before'];self.assertFalse(validate(row))
        for index in range(6):
            row=self.row();del row['entries'][index];self.assertFalse(validate(row),index)
        for index in (1,2):
            for byte in range(36):
                row=self.row();raw=bytearray.fromhex(row['entries'][index]['argument']);raw[byte]^=1
                row['entries'][index]['argument']=raw.hex();self.assertFalse(validate(row),(index,byte))

    def test_all_original_rom_writes_required_and_no_extras(self):
        for i in range(9):
            row=self.row();del row['rom_writes'][i];self.assertFalse(validate(row),i)
            for key in ('offset','width','value'):
                row=self.row();row['rom_writes'][i][key]+=1;self.assertFalse(validate(row),(i,key))
            row=self.row();row['rom_writes'][i]['pc']='0xa60000';self.assertFalse(validate(row))
        row=self.row();row['rom_writes'][1]=copy.deepcopy(row['rom_writes'][0]);self.assertFalse(validate(row))
        for kind in (2,3,4):
            row=self.row(kind);row['retained']^=1;self.assertFalse(validate(row))
            row=self.row(kind);row['after']='01'+row['after'][2:];self.assertFalse(validate(row))

    def test_overlay_capture_uses_original_fsm_member(self):
        self.assertEqual(IOB_CONFIG_ALIASES['evt_task_fsm.c.obj'],['evt_task_comm_task_start'])
        self.assertNotIn('evt_task_comm.c.obj',IOB_CONFIG_ALIASES)



class RomDurationEvidenceTest(unittest.TestCase):
    @staticmethod
    def rows():
        from native_schedule_contract import validate_rom_duration
        fixture=json.loads((Path(__file__).parent/'fixtures/native-schedule-duration.json').read_text())
        if fixture['schema']!=1:raise ValueError('fixture schema')
        return [r['data'] for r in fixture['rows']],validate_rom_duration

    def test_actual_instruction_golden_rows(self):
        rows,validate_rom=self.rows()
        for row in rows:self.assertTrue(validate_rom(row),(row['kind'],row['scenario']))

    def test_requires_priming_and_separate_api_execution(self):
        rows,validate_rom=self.rows()
        for row in rows:
            for field in ('duration_prime_calls','duration_counter_source','duration_before','duration_state','duration_mode'):
                bad=copy.deepcopy(row);del bad[field];self.assertFalse(validate_rom(bad),field)
            for name in ('es_dur_compute','es_dur_compute_init'):
                bad=copy.deepcopy(row);bad['entries']=[e for e in bad['entries'] if e['name']!=name]
                if len(bad['entries'])!=len(row['entries']):self.assertFalse(validate_rom(bad),name)
            bad=copy.deepcopy(row);bad['entries'].append(dict(name='es_dur_compute_unknown',pc='0x139afa'))
            self.assertFalse(validate_rom(bad))

    def test_every_original_shared_store_not_only_final_state(self):
        rows,validate_rom=self.rows()
        for row in rows:
            for field in ('duration_prime_writes','duration_writes'):
                for i in range(len(row[field])):
                    bad=copy.deepcopy(row);del bad[field][i];self.assertFalse(validate_rom(bad),(field,i))
                    for key in ('offset','width','value'):
                        bad=copy.deepcopy(row);bad[field][i][key]+=1;self.assertFalse(validate_rom(bad),(field,i,key))
                    bad=copy.deepcopy(row);bad[field][i]['pc']='0xa60000';self.assertFalse(validate_rom(bad))
            # A shared-memory write beyond the intended12B remains a failure.
            bad=copy.deepcopy(row);bad['unexpected_duration_writes']=[dict(address=0xa68000,value=1,width=4)]
            self.assertFalse(validate_rom(bad))
            bad=copy.deepcopy(row);bad['unexpected_duration_writes']=False;self.assertFalse(validate_rom(bad))

    def test_actual_coex_consumer_and_cache_state_cannot_be_inferred_from_calls(self):
        rows,validate_rom=self.rows()
        for row in rows:
            for field in ('coex_native_prime_trace','coex_prime_trace','adapter_before','adapter_after'):
                bad=copy.deepcopy(row);bad[field]=[];self.assertFalse(validate_rom(bad),field)
            for field in ('coex_native_trace','coex_trace'):
                if row[field]:
                    bad=copy.deepcopy(row);bad[field]=[];self.assertFalse(validate_rom(bad),field)
            for field in ('adapter_before','adapter_after'):
                bad=copy.deepcopy(row);bad[field][0]^=1;self.assertFalse(validate_rom(bad),field)
            bad=copy.deepcopy(row);bad['adapter_sets']=1;self.assertFalse(validate_rom(bad))
            bad=copy.deepcopy(row);bad['extra_after']='01'+bad['extra_after'][2:];self.assertFalse(validate_rom(bad))

    def test_boundary_fixture_remains_native_model_not_audio_capability(self):
        rows,validate_rom=self.rows();row=next(x for x in rows if x['scenario']==9 and x['kind']==0)
        self.assertNotEqual(row['duration_before'],row['duration_state'])
        self.assertEqual(row['adapter_before'],row['adapter_after'])
        bad=copy.deepcopy(row);bad['scenario']=0;self.assertFalse(validate_rom(bad))
        for value in (-1,10,True,None):
            bad=copy.deepcopy(row);bad['scenario']=value;self.assertFalse(validate_rom(bad))

class SharedReferenceEvidenceTest(unittest.TestCase):
    @staticmethod
    def rows():
        from native_schedule_contract import validate_reference
        fixture=json.loads((Path(__file__).parent/'fixtures/native-schedule-references.json').read_text())
        if fixture['schema']!=1:raise ValueError('reference fixture schema')
        return [v['data'] for v in fixture['rows']],validate_reference

    def test_actual_native_clone_and_owner_cases(self):
        rows,check=self.rows()
        for r in rows:self.assertTrue(check(r),r['kind'])

    def test_mutation_or_success_before_retirement_cannot_be_hidden(self):
        rows,check=self.rows()
        for r in rows:
            for field in ('result','retained','copy_count','copy_shared','active','guard_calls'):
                bad=copy.deepcopy(r);bad[field]^=1;self.assertFalse(check(bad),(r['kind'],field))
            if r['copy_count']:
                bad=copy.deepcopy(r);bad['copy_after']='01'+bad['copy_after'][2:];self.assertFalse(check(bad))
                bad=copy.deepcopy(r);raw=bytearray.fromhex(bad['copy_node']);raw[8]^=1;bad['copy_node']=raw.hex();self.assertFalse(check(bad))
                bad=copy.deepcopy(r);bad['entries']=[e for e in bad['entries'] if e['name']!='es_create_elt_and_cpy_without_hdr'];self.assertFalse(check(bad))

    def test_queued_owner_is_not_the_unrelated_task_or_new_generation(self):
        rows,check=self.rows()
        for r in rows:
            for value in (True,None,8,20):
                bad=copy.deepcopy(r);bad['kind']=value;self.assertFalse(check(bad))
            bad=copy.deepcopy(r);bad['captured_after']='00'*36;self.assertFalse(check(bad))
        foreign=next(x for x in rows if x['kind']==18)
        self.assertEqual(foreign['result'],0);self.assertEqual(foreign['copy_shared'],0)
        stale=next(x for x in rows if x['kind']==19)
        self.assertEqual(stale['result'],(-4)&0xffffffff);self.assertEqual(stale['retained'],0)

    def test_requires_actual_rom_query_and_predicate_results(self):
        rows,check=self.rows()
        for r in rows:
            for field in ('reference_queries','reference_predicates'):
                bad=copy.deepcopy(r);bad[field]=[];self.assertFalse(check(bad),field)
            bad=copy.deepcopy(r);bad['actual_reference_query']=False;self.assertFalse(check(bad))
            for key,value in (('pc','0xa60000'),('list_offset',33),('predicate','0xa70000'),('task_id',1)):
                bad=copy.deepcopy(r);bad['reference_queries'][0][key]=value;self.assertFalse(check(bad),key)
            for value in (True,2):
                bad=copy.deepcopy(r);bad['reference_predicates'][0]['result']=value;self.assertFalse(check(bad))
            if r['copy_count']:
                bad=copy.deepcopy(r);bad['copy_node_address']='0x0';self.assertFalse(check(bad))

    def test_after_call_fault_requires_retained_responsibility_and_native_writes(self):
        rows,check=self.rows()
        for r in rows:
            if r['kind'] not in (16,17):continue
            self.assertEqual(r['result'],(-3)&0xffffffff);self.assertEqual(r['retained'],1)
            bad=copy.deepcopy(r);bad['rom_writes']=[];self.assertFalse(check(bad))
            bad=copy.deepcopy(r);bad['after']=bad['before'];self.assertFalse(check(bad))


if __name__=='__main__':unittest.main()
