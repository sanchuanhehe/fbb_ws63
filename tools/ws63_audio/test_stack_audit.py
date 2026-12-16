import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from stack_audit import adjustment, analyze_function, functions, instructions, memory_rows, path_evidence, compiler_comparison, acceptance_paths,service_timing_paths,resource_paths,due_service_paths,clock_path


class StackAuditTest(unittest.TestCase):
    def test_prepared_host_copy_and_relay_use_shared_frames_from_distinct_stacks(self):
        from stack_audit import relay_source_paths
        relay = ['audio_pcm_endpoint_produce', 'audio_pcm_source_poll_observed']
        host = ['ws63_audio_control_poll', 'audio_pcm_endpoint_claim_prepared', 'audio_pcm_source_claim_prepared']
        common = ['source_poll_owned', 'audio_submit_source_before', 'submit']
        names = relay + host + common
        frames = dict(zip(names, (288, 0, 112, 80, 0, 128, 48, 96)))
        addresses = {name: 0x100 + i * 0x100 for i, name in enumerate(names)}
        edges = dict(zip(relay, relay[1:] + common))
        edges.update(zip(host, host[1:] + common))
        edges.update(zip(common, common[1:]))
        rows = []
        for name in names:
            address = addresses[name]
            frame = frames[name]
            code = [(address, 'push', f'{{ra}},-{frame}')] if frame else []
            if name in edges:
                target = edges[name]
                operand = f'{addresses[target]:x} <{target}>'
                code.append((address + 2, 'jal', f'ra,{operand}') if frame else (address, 'j', operand))
            rows.append(analyze_function(dict(name=name, address=address, size=32), code, set(addresses.values())))
        paths = relay_source_paths(rows)
        self.assertEqual(paths['public_copy']['selected_path_reservation'], 560)
        self.assertEqual(paths['Host_claim_copy']['selected_path_reservation'], 464)
        self.assertNotIn('Host_entry_claim_copy', paths)
        broken = [dict(row, edges=[]) if row['name'] == host[1] else row for row in rows]
        self.assertTrue(relay_source_paths(broken)['public_copy']['all_edges_present'])
        self.assertFalse(relay_source_paths(broken)['Host_claim_copy']['all_edges_present'])

        early, priority, flush = ('pcm_prepared_source_entry', 'pcm_priority_pass',
                                  'audio_ws63_host_flush_submissions')
        addresses.update({early: 0x900, priority: 0xa00, flush: 0xb00})
        frames.update({early: 32, priority: 16, flush: 128})

        def entry(name, targets):
            address = addresses[name]
            code = [(address, 'push', f'{{ra}},-{frames[name]}')]
            code.extend((address + 2 + i * 4, 'jal', f'ra,{addresses[callee]:x} <{callee}>')
                        for i, callee in enumerate(targets))
            return analyze_function(dict(name=name, address=address, size=32), code, set(addresses.values()))

        rows = [r for r in rows if r['name'] != host[0]] + [entry(host[0], [early, host[1]]),
            entry(early, [host[1], priority]), entry(priority, [flush]), entry(flush, [])]
        paths = relay_source_paths(rows)
        self.assertEqual(paths['Host_entry_claim_copy']['selected_path_reservation'], 496)
        self.assertEqual(paths['Host_entry_flush']['selected_path_reservation'], 288)
        self.assertEqual(paths['Host_claim_copy']['selected_path_reservation'], 464)
        gate,probe,shared,note=('pcm_source_after_auth','audio_pcm_endpoint_claim_after_auth',
                                'claim_prepared','ws63_native_work_auth_note')
        addresses.update({gate:0xc00,probe:0xd00,shared:0xe00,note:0xf00})
        frames.update({gate:32,probe:48,shared:64,note:16})
        extra=[entry(host[0],[early,host[1],gate]),entry(host[1],[shared]),
               entry(gate,[probe,priority]),entry(probe,[shared,note]),entry(note,[]),
               entry(shared,[host[2]])]
        guarded=[r for r in rows if r['name'] not in host[:2]]+extra
        paths=relay_source_paths(guarded)
        self.assertEqual(paths['Host_claim_copy']['selected_path_reservation'],528)
        self.assertEqual(paths['Host_entry_claim_copy']['selected_path_reservation'],560)
        self.assertEqual(paths['Host_auth_claim_copy']['selected_path_reservation'],528)
        self.assertEqual(paths['Host_auth_note']['selected_path_reservation'],208)
        self.assertEqual(paths['Host_auth_flush']['selected_path_reservation'],288)
        broken=[entry(probe,[note]) if r['name']==probe else r for r in guarded]
        self.assertFalse(relay_source_paths(broken)['Host_auth_claim_copy']['all_edges_present'])
        self.assertTrue(relay_source_paths(broken)['Host_claim_copy']['all_edges_present'])
        rows = [entry(host[0], [host[1]]) if r['name'] == host[0] else r for r in rows]
        disconnected = relay_source_paths(rows)
        self.assertFalse(disconnected['Host_entry_claim_copy']['all_edges_present'])
        self.assertIsNone(disconnected['Host_entry_flush']['selected_path_reservation'])

    def test_stamped_copy_includes_shared_constructor_frame(self):
        from stack_audit import relay_source_paths
        names=['audio_pcm_endpoint_produce','audio_pcm_source_poll_observed','audio_submit_source_before','submit',
            'audio_pcm_generate_frame','audio_pcm_source_read_window']
        addresses={n:0x100+i*0x100 for i,n in enumerate(names)}
        frames=dict(zip(names,(288,160,48,96,56,32)));rows=[]
        links={names[0]:[names[5],names[1]],names[1]:[names[2],names[4]],names[2]:[names[3]]}
        for name in names:
            address=addresses[name];code=[(address,'push',f'{{ra}},-{frames[name]}')]
            for i,to in enumerate(links.get(name,[])):code.append((address+2+i*4,'jal',f'ra,{addresses[to]:x} <{to}>'))
            code.append((address+20,'popret',f'{{ra}},{frames[name]}'))
            rows.append(analyze_function(dict(name=name,address=address,size=32),code,set(addresses.values())))
        paths=relay_source_paths(rows)
        self.assertEqual(paths['public_copy']['selected_path_reservation'],592)
        self.assertEqual(paths['generate']['selected_path_reservation'],504)
        self.assertEqual(paths['source_window']['selected_path_reservation'],320)
        self.assertTrue(paths['public_copy']['all_edges_present'])
        broken=[dict(r,edges=[]) if r['name']==names[1] else r for r in rows]
        self.assertIn('error',relay_source_paths(broken)['public_copy'])

    def test_source_owner_copy_and_generator_are_separate_real_edges(self):
        from stack_audit import relay_source_paths
        names=['audio_pcm_endpoint_produce','audio_pcm_source_poll_observed','audio_submit_before','audio_pcm_generate_frame']
        addresses={n:0x100+i*0x100 for i,n in enumerate(names)}
        frames=dict(zip(names,(288,128,64,56)));rows=[]
        links={names[0]:[names[1]],names[1]:names[2:]}
        for name in names:
            address=addresses[name];code=[(address,'push',f'{{ra}},-{frames[name]}')]
            for i,to in enumerate(links.get(name,[])):code.append((address+2+i*4,'jal',f'ra,{addresses[to]:x} <{to}>'))
            code.append((address+20,'popret',f'{{ra}},{frames[name]}'))
            rows.append(analyze_function(dict(name=name,address=address,size=32),code,set(addresses.values())))
        paths=relay_source_paths(rows)
        self.assertEqual(paths['public_copy']['selected_path_reservation'],480)
        self.assertEqual(paths['generate']['selected_path_reservation'],472)
        broken=[dict(r,edges=[]) if r['name']==names[1] else r for r in rows]
        self.assertFalse(relay_source_paths(broken)['public_copy']['all_edges_present'])
        # A linked owner symbol without a real producer edge does not select it.
        wrong=[dict(r,edges=[]) if r['name']==names[0] else r for r in rows]
        self.assertEqual(len(relay_source_paths(wrong)['public_copy']['functions']),2)

    def test_provider_clock_frontiers_follow_the_actual_copy_calls(self):
        names=['ws63_service_channel_submit_origin','ws63_service_timing_submit','controller_observe',
            'ws63_native_llcp_controller_clock','rx','receive_identity','ws63_service_timing_project']
        frames=dict(zip(names,(80,160,32,96,128,240,32)))
        addresses={n:0x100+i*0x100 for i,n in enumerate(names)}
        links={names[0]:names[1],names[1]:names[2],names[2]:names[3],names[4]:names[5],names[5]:names[6],names[6]:names[2]}
        rows=[]
        for n in names:
            a=addresses[n];code=[(a,'push',f'{{ra}},-{frames[n]}')]
            if n in links:code.append((a+2,'jal',f'ra,{addresses[links[n]]:x} <{links[n]}>'))
            code.append((a+6,'popret',f'{{ra}},{frames[n]}'))
            rows.append(analyze_function(dict(name=n,address=a,size=32),code,set(addresses.values())))
        p=service_timing_paths(rows,False,True)
        self.assertEqual(p['tx_collection_capture']['selected_path_reservation'],368)
        self.assertEqual(p['rx_timed_capture']['selected_path_reservation'],528)
        self.assertTrue(p['tx_collection_capture']['all_edges_present'])
        broken=[dict(r,edges=[]) if r['name']==names[2] else r for r in rows]
        self.assertFalse(service_timing_paths(broken,False,True)['tx_collection_capture']['all_edges_present'])

    def test_leaf_epilogue_does_not_cancel_entry_reservation(self):
        leaf=analyze_function(dict(name='leaf',address=0x100,size=16),
            [(0x100,'push','{ra},-16'),(0x102,'addi','sp,sp,-32'),(0x106,'lw','a0,0(a1)'),
             (0x10a,'addi','sp,sp,32'),(0x10e,'popret','{ra},16')],{0x100})
        self.assertEqual(leaf['entry_reserved'],48)
        self.assertEqual(path_evidence([leaf],['leaf'])['selected_path_reservation'],48)
        self.assertFalse(leaf['flow_problems'])

    def test_observed_clock_paths_keep_real_wrappers_and_no_missing_edge_shortcut(self):
        old=['ws63_service_timing_submit','ws63_native_llcp_task_clock','ws63_native_clock_latch']
        self.assertEqual(clock_path([],old),old)
        names=['ws63_service_timing_submit','ws63_native_llcp_task_clock','ws63_native_llcp_task_clock_observed',
            'ws63_native_clock_latch','ws63_native_clock_latch_observed','native_start_admit']
        rows=[dict(name=n) for n in names]
        self.assertEqual(clock_path(rows,old),[names[0],names[2],names[4]])
        self.assertEqual(clock_path(rows,old[1:]),[names[1],names[2],names[4]])
        self.assertEqual(clock_path(rows,[names[5],names[3]]),[names[5],names[3],names[4]])
        # One observed symbol is not permission to silently fall back to the
        # old shorter path; the absent function/edge remains an audit unknown.
        self.assertIn(names[4],clock_path([dict(name=names[2])],old))
        frames=dict(zip(names,(160,0,128,0,32,16)))
        addresses={n:0x100+i*0x100 for i,n in enumerate(names)}
        links={names[0]:names[2],names[1]:names[2],names[2]:names[4],names[3]:names[4],names[5]:names[3]}
        ins=[]
        for n in names:
            a=addresses[n];frame=frames[n];offset=0
            if frame:ins.append((a,'push',f'{{ra}},-{frame}'));offset=2
            if n in links:ins.append((a+offset,'jal',f'ra,{addresses[links[n]]:x} <{links[n]}>'));offset+=4
            else:ins.append((a+offset,'lw','a0,0(a1)'));offset+=4
            ins.append((a+offset,'popret' if frame else 'ret',f'{{ra}},{frame}' if frame else ''))
        rows=[analyze_function(dict(name=n,address=addresses[n],size=0x80),ins,set(addresses.values())) for n in names]
        r=path_evidence(rows,clock_path(rows,old));self.assertTrue(r['all_edges_present']);self.assertEqual(r['selected_path_reservation'],320)
        broken=[dict(r,edges=[]) if r['name']==names[2] else r for r in rows]
        self.assertFalse(path_evidence(broken,clock_path(broken,old))['all_edges_present'])

    def test_body_periodic_stack_keeps_receipt_and_indirect_publisher_frontiers_separate(self):
        path=['ws63_service_channel_submit_origin','body_submit','ws63_service_timing_submit_periodic',
            'ws63_service_timing_submit','audio_iob_collect_assign_received_origin','audio_iob_collect_at_origin','audio_iob_periodic_measure']
        pub=['publish_body_sdu','ws63_service_tx_submit_periodic','submit_periodic','ws63_native_tx_submit_input_window']
        names=path+pub+['publish_periodic'];addresses={n:0x100+i*0x100 for i,n in enumerate(names)}
        links={a:[b] for chain in (path,pub) for a,b in zip(chain,chain[1:])}
        links['ws63_service_timing_submit'].append('publish_periodic')
        rows=[]
        for n in names:
            a=addresses[n];code=[(a,'push','{ra},-16')]
            code += [(a+2+i*4,'jal',f'ra,{addresses[t]:x} <{t}>') for i,t in enumerate(links.get(n,[]))]
            rows.append(analyze_function(dict(name=n,address=a,size=64),code,set(addresses.values())))
        result=service_timing_paths(rows,body_periodic=True)
        for key,frames in (('tx_collection_arithmetic',7),('tx_borrow_dispatch',5),('tx_borrow_publisher',4)):
            self.assertTrue(result[key]['all_edges_present']);self.assertEqual(result[key]['selected_path_reservation'],frames*16)
        self.assertFalse(service_timing_paths(rows)['tx_collection_arithmetic'].get('all_edges_present',False))
        bad=[dict(r,edges=[]) if r['name']=='ws63_service_timing_submit_periodic' else r for r in rows]
        self.assertFalse(service_timing_paths(bad,body_periodic=True)['tx_borrow_dispatch']['all_edges_present'])
        self.assertNotIn('publish_periodic',[f['name'] for f in result['tx_borrow_publisher']['functions']])

    def test_collection_stack_uses_observed_single_wire_admission(self):
        from stack_audit import radio_anchor_path
        choose='audio_iob_collect_assign_received_origin'
        worker='audio_iob_collect_project_origin'
        small='audio_iob_periodic_admit_single_wire'
        full='audio_iob_periodic_measure'
        path=[choose,'audio_iob_collect_at_origin',full]
        rows=[dict(name=choose,edges=[dict(symbol=worker)]),dict(name=small)]
        self.assertEqual(radio_anchor_path(rows+[dict(name=worker,edges=[dict(symbol=full)])],path),
            [choose,worker,full])
        self.assertEqual(radio_anchor_path(rows+[dict(name=worker,edges=[dict(symbol=small)])],path),
            [choose,worker,small])
        wrapper='ws63_service_update_submit_periodic'
        submit='ws63_service_timing_submit_periodic'
        linked=[dict(name='body_submit',edges=[dict(symbol=wrapper)]),
                dict(name=wrapper,edges=[dict(symbol=submit)])]
        self.assertEqual(radio_anchor_path(linked,['body_submit',submit]),['body_submit',wrapper,submit])
        self.assertEqual(radio_anchor_path(linked[:1],['body_submit',submit]),['body_submit',submit])

    def test_deadline_clock_tx_and_ordinary_paths_have_distinct_owner_calls(self):
        tx=['ws63_service_timing_submit','ws63_native_llcp_task_clock','ws63_native_clock_latch']
        names=tx+['ws63_native_llcp_task_clock_observed','ws63_native_clock_latch_observed',
            'ws63_native_llcp_task_clock_budgeted','task_clock_owned','ws63_native_clock_continue']
        rows=[dict(name=n) for n in names]
        self.assertEqual(clock_path(rows,tx),[tx[0],'ws63_native_llcp_task_clock_budgeted','task_clock_owned','ws63_native_clock_latch_observed'])
        self.assertEqual(clock_path(rows,tx[1:]),[tx[1],'ws63_native_llcp_task_clock_observed','task_clock_owned','ws63_native_clock_latch_observed'])

    def test_due_shared_worker_uses_actual_clone_and_separate_rearm_frontier(self):
        frames={'audio_pcm_endpoint_service_due':16,'audio_pcm_endpoint_service_after_source':48,
            'endpoint_due_pass.constprop.0':64,'endpoint_due_pass.unused':2048,
            'audio_service_session_channel_poll_due':0,'ws63_service_channel_poll_due':16,
            'due_owned':48,'audio_periodic_poll_timed':64,'audio_ws63_host_poll':32,'audio_poll':112,
            'arm_stream_deadline':96,'ws63_native_deadline_at':32,'ws63_native_deadline_cancel':16}
        addresses={n:0x100+i*0x100 for i,n in enumerate(frames)}
        links={'audio_pcm_endpoint_service_due':['endpoint_due_pass.constprop.0'],
            'audio_pcm_endpoint_service_after_source':['endpoint_due_pass.constprop.0','arm_stream_deadline','ws63_native_deadline_cancel'],
            'endpoint_due_pass.constprop.0':['audio_service_session_channel_poll_due','audio_ws63_host_poll'],
            'audio_service_session_channel_poll_due':['ws63_service_channel_poll_due'],
            'ws63_service_channel_poll_due':['due_owned'],'due_owned':['audio_periodic_poll_timed'],
            'audio_ws63_host_poll':['audio_poll'],'arm_stream_deadline':['ws63_native_deadline_at']}
        rows=[]
        for n,frame in frames.items():
            a=addresses[n];code=([(a,'push',f'{{ra}},-{frame}')] if frame else [(a,'nop','')])
            code += [(a+2+i*4,'jal',f'ra,{addresses[t]:x} <{t}>') for i,t in enumerate(links.get(n,[]))]
            rows.append(analyze_function(dict(name=n,address=a,size=64),code,set(addresses.values())))
        paths=due_service_paths(rows)
        self.assertEqual(paths['held_rx_due_delivery']['selected_path_reservation'],208)
        self.assertEqual(paths['after_source_due_delivery']['selected_path_reservation'],240)
        self.assertEqual(paths['after_source_rearm']['selected_path_reservation'],176)
        self.assertTrue(all(p['all_edges_present'] for p in paths.values()))
        bad=[dict(r,edges=[] if r['name']=='endpoint_due_pass.constprop.0' else r['edges']) for r in rows]
        self.assertFalse(due_service_paths(bad)['after_source_due_delivery']['all_edges_present'])
    def test_tx_rx_and_three_pool_calls_are_separate_stack_frontiers(self):
        frames={'ws63_radio_candidate_query':304,'audio_iob_tx_lease_measure':144,
            'audio_iob_rx_lease_measure':176,'audio_iob_resource_measure':112,
            'radio_review_report':64,'radio_rx_lease_report':48,'radio_rx_pool_report':32}
        addresses={n:0x100+i*0x100 for i,n in enumerate(frames)}
        links={'ws63_radio_candidate_query':['audio_iob_tx_lease_measure','audio_iob_rx_lease_measure'],
            'audio_iob_tx_lease_measure':['audio_iob_resource_measure']*2,
            'audio_iob_rx_lease_measure':['audio_iob_resource_measure']*3,
            'radio_review_report':['radio_rx_lease_report'],'radio_rx_lease_report':['radio_rx_pool_report']*3}
        rows=[]
        for n,frame in frames.items():
            a=addresses[n];code=[(a,'push',f'{{ra}},-{frame}')]
            code += [(a+2+i*4,'jal',f'ra,{addresses[t]:x} <{t}>') for i,t in enumerate(links.get(n,[]))]
            rows.append(analyze_function(dict(name=n,address=a,size=64),code,set(addresses.values())))
        paths=resource_paths(rows)
        self.assertTrue(all(v['all_edges_present'] for v in paths.values()))
        self.assertEqual(paths['business_credit_lease_frontier']['selected_path_reservation'],560)
        self.assertEqual(paths['business_rx_lease_frontier']['selected_path_reservation'],592)
        self.assertEqual(paths['business_rx_lease_report']['selected_path_reservation'],144)
        bad=[dict(r,edges=[] if r['name']=='audio_iob_rx_lease_measure' else r['edges']) for r in rows]
        self.assertFalse(resource_paths(bad)['business_rx_lease_frontier']['all_edges_present'])
    def test_source_phase_solver_and_projection_are_separate_call_frontiers(self):
        frames={'ws63_service_timing_origin':128,'plan_source_phase':96,'audio_iob_source_phase_measure':80,
            'audio_iob_collect_next_receive':96,'audio_radio_task_project':64,'audio_radio_unproject':32,
            'audio_iob_periodic_measure':0}
        addresses={n:0x100+i*0x100 for i,n in enumerate(frames)}
        links={'ws63_service_timing_origin':['plan_source_phase'],
            'plan_source_phase':['audio_iob_collect_next_receive','audio_iob_source_phase_measure'],
            'audio_iob_collect_next_receive':['audio_iob_periodic_measure','audio_radio_task_project'],
            'audio_radio_task_project':['audio_radio_unproject']}
        rows=[]
        for n,frame in frames.items():
            a=addresses[n];code=([(a,'push',f'{{ra}},-{frame}')] if frame else [])
            code += [(a+2+i*4,'jal',f'ra,{addresses[t]:x} <{t}>') for i,t in enumerate(links.get(n,[]))]
            rows.append(analyze_function(dict(name=n,address=a,size=64),code,set(addresses.values())))
        paths=service_timing_paths(rows,True)
        self.assertEqual(paths['source_phase_cost']['selected_path_reservation'],304)
        self.assertEqual(paths['source_phase_projection']['selected_path_reservation'],416)
        self.assertEqual(paths['source_phase_periodic']['selected_path_reservation'],320)
        damaged=[dict(r,edges=[e for e in r['edges'] if e['symbol']!='audio_iob_source_phase_measure']) for r in rows]
        self.assertFalse(service_timing_paths(damaged,True)['source_phase_cost']['all_edges_present'])

    def test_service_timing_frontiers_include_actual_adapter_without_sequential_sums(self):
        names=['ws63_service_channel_submit_origin','ws63_service_timing_submit','audio_iob_collect_select',
            'audio_iob_collect_at','audio_iob_periodic_measure','audio_radio_task_project','audio_radio_unproject',
            'ws63_native_llcp_task_clock','ws63_native_clock_latch','ws63_service_timing_origin',
            'rx','receive_identity','ws63_service_timing_project']
        addresses={n:0x100+i*0x100 for i,n in enumerate(names)}
        links={names[0]:[names[1]],names[1]:[names[2],names[7]],names[2]:[names[3]],
            names[3]:[names[4],names[5]],names[5]:[names[6]],names[7]:[names[8]],
            names[9]:[names[3]],names[10]:[names[11]],names[11]:[names[12]],names[12]:[names[7],names[5]]}
        rows=[]
        for n in names:
            a=addresses[n];code=[(a,'push','{ra},-16')]+[(a+2+i*4,'jal',f'ra,{addresses[t]:x} <{t}>') for i,t in enumerate(links.get(n,[]))]
            rows.append(analyze_function(dict(name=n,address=a,size=64),code,set(addresses.values())))
        paths=service_timing_paths(rows)
        self.assertTrue(all(p['all_edges_present'] for p in paths.values()))
        self.assertEqual(paths['tx_collection_projection']['selected_path_reservation'],96)
        self.assertEqual(paths['tx_collection_capture']['selected_path_reservation'],64)
        self.assertIn('error',service_timing_paths([r for r in rows if r['name']!=names[12]])['rx_timed_capture'])
        # New local three-target calculation has its own scratch/worker stack.
        # Follow direct edges, never substitute merely present helper symbols.
        expanded=dict(addresses,audio_radio_task_project3=0x8000,task_project=0x8100)
        new_links=dict(links)
        new_links[names[3]]=[names[4],'audio_radio_task_project3']
        new_links.update(audio_radio_task_project3=['task_project'],task_project=['audio_radio_unproject'])
        added=[]
        for name,a in expanded.items():
            frame=16 if name in addresses else 32
            code=[(a,'push',f'{{ra}},-{frame}')]+[(a+2+i*4,'jal',f'ra,{expanded[t]:x} <{t}>')
                for i,t in enumerate(new_links.get(name,[]))]
            added.append(analyze_function(dict(name=name,address=a,size=64),code,set(expanded.values())))
        projection=service_timing_paths(added)['tx_collection_projection']
        self.assertTrue(projection['all_edges_present'])
        self.assertEqual(projection['selected_path_reservation'],144)
        damaged=[dict(r,edges=[] if r['name']=='task_project' else r['edges']) for r in added]
        self.assertFalse(service_timing_paths(damaged)['tx_collection_projection']['all_edges_present'])
        # Same frame/edge math, but actual callers select explicit origin APIs.
        aliases={n:n+'_origin' for n in names[2:4]}
        anchored=[dict(r,name=aliases.get(r['name'],r['name']),
            edges=[dict(e,symbol=aliases.get(e['symbol'],e['symbol'])) for e in r['edges']]) for r in rows]
        revised=service_timing_paths(anchored)
        self.assertTrue(all(p['all_edges_present'] for p in revised.values()))
        self.assertEqual(revised['tx_collection_projection']['selected_path_reservation'],96)
        # A real wrapper adds its own frame; it is not silently elided.
        old=names[2];target=aliases[old];wrapper=0x2000
        wrapper_code=[(wrapper,'push','{ra},-16'),(wrapper+2,'jal',f'ra,{addresses[old]:x} <{target}>')]
        anchored.append(analyze_function(dict(name=old,address=wrapper,size=64),wrapper_code,set(addresses.values())|{wrapper}))
        legacy=[dict(r,edges=[dict(e,symbol=old,target=wrapper) if e['symbol']==target else e for e in r['edges']])
            if r['name']==names[1] else r for r in anchored]
        result=service_timing_paths(legacy)['tx_collection_projection']
        self.assertEqual([f['name'] for f in result['functions']][2:4],[old,target])
        self.assertTrue(result['all_edges_present'])
        self.assertEqual(result['selected_path_reservation'],112)

    def test_acceptance_follows_actual_clone_addresses_not_name_prefix_alone(self):
        names=[('ws63_service_channel_submit_origin',0x100,16),('ws63_native_tx_submit_origin',0x200,16),
            ('ws63_tx_submit_owned.isra.1',0x300,64),('ws63_tx_publish_queued.isra.0',0x400,0),
            ('ws63_tx_submit_owned.constprop.2',0x800,1024)]
        ins=instructions('''
 100: 8048 push {ra},-16
 102: 000000ef jal ra,200 <ws63_native_tx_submit_origin>
 106: 8044 popret {ra},16
 200: 8048 push {ra},-16
 202: 000000ef jal ra,300 <ws63_tx_submit_owned.isra.1>
 206: 8044 popret {ra},16
 300: 8048 push {ra},-64
 302: 000000ef jal ra,400 <ws63_tx_publish_queued.isra.0>
 306: 8044 popret {ra},64
 400: 00008067 ret
 800: 8048 push {ra},-1024
 802: 8044 popret {ra},1024
''')
        rows=[analyze_function(dict(name=n,address=a,size=16),ins,{q[1] for q in names}) for n,a,_ in names]
        r=acceptance_paths(rows)
        self.assertTrue(r['native_publication']['all_edges_present'])
        self.assertEqual(r['native_publication']['selected_path_reservation'],80)
        self.assertEqual(r['channel_submission']['selected_path_reservation'],96)
        self.assertIn('error',acceptance_paths([x for x in rows if x['address']!=0x400]))

    def test_split_prologue_and_epilogue(self):
        f = dict(name='work', address=0x100, size=0x20)
        ins = instructions('''
00000100 <work>:
 100: 9f68                 push {ra,s0-s4},-528
 102: 7125                 addi sp,sp,-416
 104: 123450ef             jal ra,200 <callee>
 108: 000080e7             jalr a5
 10c: 2c010113             addi sp,sp,896
 110: 80c4                 popret {ra,s0-s4},48
''')
        r = analyze_function(f, ins, {0x100, 0x200})
        self.assertEqual(r['entry_reserved'], 944)
        self.assertEqual(sum(a['delta'] for a in r['adjustments']), 0)
        self.assertEqual(len(r['unknown']), 1)
        self.assertEqual(r['edges'][0]['target'], 0x200)

    def test_copy_and_publication_are_separate_resident_branches(self):
        names=[('ws63_native_tx_submit_origin',0x100),('ws63_tx_submit_owned',0x200),
            ('ws63_tx_publish_queued.isra.0',0x300),('ws63_tx_copy_payload.isra.3',0x400)]
        ins=instructions('''
 100: 8048 push {ra},-16
 102: 000000ef jal ra,200 <ws63_tx_submit_owned>
 106: 8044 popret {ra},16
 200: 8048 push {ra},-64
 202: 000000ef jal ra,400 <ws63_tx_copy_payload.isra.3>
 206: 000000ef jal ra,300 <ws63_tx_publish_queued.isra.0>
 20a: 8044 popret {ra},64
 300: 00008067 ret
 400: 8048 push {ra},-32
 402: 000000ef jal ra,10aeb4 <memcpy_s>
 406: 8044 popret {ra},32
''')
        rows=[analyze_function(dict(name=n,address=a,size=16),ins,{q[1] for q in names}) for n,a in names]
        paths=acceptance_paths(rows)
        self.assertEqual(paths['native_copy']['selected_path_reservation'],112)
        self.assertEqual(paths['native_publication']['selected_path_reservation'],80)
        self.assertTrue(any(e['boundary']=='ROM/absolute/unresolved' for e in rows[-1]['edges']))

    def test_function_boundaries_not_data(self):
        sec = [dict(index='1', flags='AX'), dict(index='2', flags='WA')]
        sym = '''1: 00000100 32 FUNC LOCAL DEFAULT 1 work
2: 00000200 48 OBJECT LOCAL DEFAULT 2 work
3: 00000300 12 OBJECT LOCAL DEFAULT 1 table
4: 00100000 0 FUNC GLOBAL DEFAULT ABS rom'''
        self.assertEqual(len(functions(sym, sec)), 1)
        f = functions(sym, sec)[0]
        r = analyze_function(f, [(0x100, 'push', '{ra},-16'),
                                 (0x102, 'jal', 'ra,110 <work+0x10>'),
                                 (0x110, 'j16', '100000 <rom>'),
                                 (0x200, 'jal', 'ra,300 <false_data_call>')], {0x100})
        self.assertEqual(len(r['edges']), 2)
        self.assertEqual(r['edges'][0]['kind'], 'local_thunk')
        self.assertEqual(r['edges'][1]['boundary'], 'ROM/absolute/unresolved')

    def test_late_adjustment_not_silently_counted_as_entry(self):
        r = analyze_function(dict(name='f', address=0, size=16),
                             [(0, 'push', '{ra},-16'), (2, 'bnez', 'a0,8 <f+0x8>'),
                              (4, 'addi', 'sp,sp,-32'), (8, 'sub', 'sp,sp,a0')], {0})
        self.assertEqual(r['entry_reserved'], 16)
        self.assertEqual(r['later_reservations'][0]['delta'], 32)
        self.assertEqual(len(r['unknown']), 1)
        self.assertEqual(adjustment('addi', 'a0,sp,-32'), None)

    def test_path_requires_actual_edges_and_unique_symbols(self):
        a = dict(name='a', address=1, entry_reserved=16, edges=[])
        b = dict(name='b', address=2, entry_reserved=32, edges=[])
        self.assertFalse(path_evidence([a, b], ['a', 'b'])['all_edges_present'])
        self.assertIn('error', path_evidence([a, a], ['a']))

    def test_tail_pop_and_sequential_calls(self):
        a = analyze_function(dict(name='a',address=0x100,size=16),
            [(0x100,'push','{ra},-32'),(0x102,'jal','ra,200 <b>'),
             (0x106,'pop','{ra},32'),(0x108,'j','300 <c>')], {0x100,0x200,0x300})
        b = dict(name='b',address=0x200,entry_reserved=64,edges=[])
        c = dict(name='c',address=0x300,entry_reserved=48,edges=[])
        self.assertEqual(path_evidence([a,b,c],['a','b'])['selected_path_reservation'],96)
        self.assertEqual(path_evidence([a,b,c],['a','c'])['selected_path_reservation'],48)
        self.assertFalse(path_evidence([a,b,c],['a','b','c'])['all_edges_present'])

    def test_compiler_report_comparison_is_not_a_bound(self):
        reports={'a.su':'a.c:1:1:f\t944\tstatic\na.c:2:1:g\t16\tdynamic,bounded\na.c:3:1:h\t48\tstatic\n'}
        rows=[dict(name='f',address=1,entry_reserved=944),dict(name='g',address=2,entry_reserved=16)]
        r=compiler_comparison(reports,rows)
        self.assertEqual([x['status'] for x in r],['entry matches','dynamic/unknown','not linked/renamed'])
        rows.append(dict(name='f',address=3,entry_reserved=944))
        self.assertEqual(compiler_comparison(reports,rows)[0]['status'],'ambiguous symbol')

    def test_allocated_source_inputs_only(self):
        with TemporaryDirectory() as d:
            source = Path(d)
            (source / 'a.c').touch()
            (source / 'tests').mkdir()
            (source / 'tests/test_a.c').touch()
            m = ''' .bss.dead 0x00000000 0x30 lib.a(a.c.obj)
 .bss.pool
                0x00a00000 0x20 lib.a(a.c.obj)
 *fill*         0x00a00020 0x8
 .bss.vendor 0x00a00028 0x10 lib.a(vendor.c.obj)
 .bss.fixture 0x00a00038 0x10 lib.a(test_a.c.obj)
 .text.a 0x00200000 0x40 lib.a(a.c.obj)'''
            secs = [dict(address=0xa00000, size=0x100, flags='WA', name='.bss'),
                    dict(address=0x200000, size=0x100, flags='AX', name='.text')]
            r = memory_rows(m, source, secs)
            self.assertEqual([a['size'] for a in r if a['sram']], [0x20])
            self.assertEqual(len(r), 2)


if __name__ == '__main__':
    unittest.main()
