"""Fail-closed linked submit witness, independent of board/runtime results."""
import unittest
from service_tx_link import service_tx_submit_link


def function(address,name,targets=()):
    lines=[f'{address:08x} <{name}>:']
    for n,(target,symbol) in enumerate(targets):
        lines.append(f'  {address+4*n:x}: 000000ef jal ra,{target:x} <{symbol}>')
    lines.append(f'  {address+4*len(targets):x}: 8082 ret')
    return '\n'.join(lines)+'\n\n'


def image():
    return (function(0x100,'ws63_service_channel_submit_origin',[(0x200,'submit')])+
        function(0x200,'submit',[(0x300,'ws63_service_tx_prepare'),(0x400,'ws63_service_tx_publish'),
            (0x500,'ws63_service_tx_abort'),(0x600,'ws63_native_tx_submit_origin')])+
        function(0x300,'ws63_service_tx_prepare')+function(0x400,'ws63_service_tx_publish')+
        function(0x500,'ws63_service_tx_abort')+function(0x600,'ws63_native_tx_submit_origin'))


class ServiceTxLink(unittest.TestCase):
    def test_explicit_body_transport_requires_its_own_bounded_owned_path(self):
        text=(function(0x100,'ws63_service_channel_submit_origin',[(0x200,'submit')])+
            function(0x200,'submit',[(0x240,'body_submit')])+
            function(0x240,'body_submit',[(0x280,'ws63_service_tx_submit_periodic_fifo')])+
            function(0x280,'ws63_service_tx_submit_periodic_fifo',[(0x2c0,'submit_periodic')])+
            function(0x2c0,'submit_periodic',[(0x300,'ws63_service_tx_prepare'),(0x400,'ws63_service_tx_publish'),
                (0x500,'ws63_service_tx_abort'),(0x600,'ws63_native_tx_submit_input_origin')])+
            function(0x300,'ws63_service_tx_prepare')+function(0x400,'ws63_service_tx_publish')+
            function(0x500,'ws63_service_tx_abort')+function(0x600,'ws63_native_tx_submit_input_origin'))
        self.assertFalse(service_tx_submit_link(text,'ws63_native_tx_submit_input_origin')['pass_'])
        self.assertTrue(service_tx_submit_link(text,'ws63_native_tx_submit_input_origin',body_transport=True)['pass_'])
        self.assertFalse(service_tx_submit_link(text.replace('ws63_service_tx_publish','unknown'),
            'ws63_native_tx_submit_input_origin',body_transport=True)['pass_'])
        self.assertFalse(service_tx_submit_link(text.replace('body_submit','unknown'),
            'ws63_native_tx_submit_input_origin',body_transport=True)['pass_'])
        with self.assertRaises(ValueError):service_tx_submit_link(text,'unused',body_transport=1)
    def test_periodic_body_requires_split_sized_owner_and_callback_witnesses(self):
        rows=[(0x100,'ws63_service_channel_submit_origin',[(0x200,'body_submit')]),
            (0x200,'body_submit',[(0x300,'ws63_service_timing_submit_periodic')]),
            (0x300,'ws63_service_timing_submit_periodic',[(0x400,'ws63_service_timing_submit')]),
            (0x400,'ws63_service_timing_submit',[(0x500,'publish_periodic')]),
            (0x500,'publish_periodic',[]),
            (0x600,'publish_body_sdu',[(0x700,'ws63_service_tx_submit_periodic')]),
            (0x700,'ws63_service_tx_submit_periodic',[(0x800,'submit_periodic')]),
            (0x800,'submit_periodic',[(0x900,'ws63_service_tx_prepare'),(0xa00,'ws63_service_tx_publish'),
                (0xb00,'ws63_service_tx_abort'),(0xc00,'ws63_native_tx_submit_input_window')]),
            (0x900,'ws63_service_tx_prepare',[]),(0xa00,'ws63_service_tx_publish',[]),
            (0xb00,'ws63_service_tx_abort',[]),(0xc00,'ws63_native_tx_submit_input_window',[])]
        text=''.join(function(*r) for r in rows).replace('  304: 8082 ret',
            '  304: 00000000 l.li a5,0x600\n  30a: 8082 ret').replace('  500: 8082 ret',
            '  500: 00000000 jalr a5\n  504: 8082 ret')
        nm=''.join(f'{a:08x} 00000040 t {n}\n' for a,n,_ in rows)
        def audit(t=text,n=nm,prepared=False,plan=False):return service_tx_submit_link(t,'ws63_native_tx_submit_input_window',
            body_transport=True,body_periodic=True,symbols=n,prepared_view=prepared,prepared_plan=plan)
        r=audit();self.assertTrue(r['pass_']);self.assertTrue(r['indirect_dispatch']);self.assertFalse(r['full_acceptance'])
        old='ws63_service_tx_submit_periodic';new=old+'_view'
        prepared_text,prepared_nm=text.replace(old,new),nm.replace(old,new)
        self.assertTrue(audit(prepared_text,prepared_nm,True)['pass_'])
        self.assertFalse(audit(prepared_text,prepared_nm)['pass_'])
        self.assertFalse(audit(prepared=True)['pass_'])
        prep='jal ra,d00 <ws63_service_tx_prepare_periodic_view>'
        timing='jal ra,400 <ws63_service_timing_submit>'
        plan_text=(prepared_text.replace(new,old+'_prepared').replace('<submit_periodic>', '<submit_plan>')
            .replace(f'300: 000000ef {timing}',f'300: 000000ef {prep}\n  302: 000000ef {timing}')
            +function(0xd00,'ws63_service_tx_prepare_periodic_view'))
        plan_nm=prepared_nm.replace(new,old+'_prepared').replace(' t submit_periodic\n',' t submit_plan\n')
        plan_nm+='00000d00 00000040 t ws63_service_tx_prepare_periodic_view\n'
        self.assertTrue(audit(plan_text,plan_nm,True,True)['pass_'])
        self.assertFalse(audit(plan_text,plan_nm,True)['pass_'])
        self.assertFalse(audit(prepared_text,prepared_nm,True,True)['pass_'])
        self.assertFalse(audit(plan_text.replace(f'{prep}\n  302: 000000ef {timing}',
            f'{timing}\n  302: 000000ef {prep}'),plan_nm,True,True)['pass_'])
        for old,new in [('l.li a5,0x600','l.li a5,0x604'),('jalr a5','ret'),
            ('800: 000000ef jal ra,900 <ws63_service_tx_prepare>','800: 000000ef .word 900 <ws63_service_tx_prepare>'),
            ('<ws63_service_timing_submit>','<unrelated>'),
            ('<ws63_native_tx_submit_input_window>','<ws63_native_tx_submit_input_origin>')]:
            with self.subTest(old=old):self.assertFalse(audit(text.replace(old,new))['pass_'])
        # The call/pointer-looking instructions outside the exact FUNC size
        # cannot make a truncated bridge acceptable.
        self.assertFalse(audit(n=nm.replace('00000300 00000040','00000300 00000004'))['pass_'])
        for kw in ({'body_transport':False,'symbols':nm},{'body_transport':True,'symbols':None}):
            with self.assertRaises(ValueError):service_tx_submit_link(text,'ws63_native_tx_submit_input_window',body_periodic=True,**kw)


    def test_declared_direct_shape_reaches_both_owning_audits(self):
        # Real sized-path and indirect installation checks, with only the
        # terminal shape witness changed. Old mode must not borrow the new edge.
        rows=[(0x100,'ws63_service_channel_submit_origin',[(0x200,'body_submit')]),
            (0x200,'body_submit',[(0xd00,'ws63_service_update_submit_periodic')]),
            (0x300,'ws63_service_timing_submit_periodic',[(0x400,'ws63_service_timing_submit')]),
            (0x400,'ws63_service_timing_submit',[(0x500,'publish_periodic')]),
            (0x500,'publish_periodic',[]),(0x600,'publish_body_sdu',[(0x700,'ws63_service_tx_submit_periodic')]),
            (0x700,'ws63_service_tx_submit_periodic',[(0x800,'submit_periodic')]),
            (0x800,'submit_periodic',[(0x900,'ws63_service_tx_prepare'),(0xa00,'ws63_service_tx_publish'),
                (0xb00,'ws63_service_tx_abort'),(0xc00,'ws63_native_tx_submit_input_window')]),
            (0x900,'ws63_service_tx_prepare',[]),(0xa00,'ws63_service_tx_publish',[]),
            (0xb00,'ws63_service_tx_abort',[]),(0xc00,'ws63_native_tx_submit_input_window',[]),
            (0xd00,'ws63_service_update_submit_periodic',[(0x300,'ws63_service_timing_submit_periodic'),
                (0xe00,'ws63_native_iob_update_timeline'),(0xf00,'ws63_service_timing_submit_periodic_cutover')]),
            (0xe00,'ws63_native_iob_update_timeline',[]),
            (0xf00,'ws63_service_timing_submit_periodic_cutover',[(0x300,'ws63_service_timing_submit_periodic')])]
        for direct in (False,True):
            target='audio_iob_wire_establish_phase_match' if direct else 'audio_iob_update_phase_match'
            image=rows+[(0x1000,'cutover_shape',[(0x1100,target)]),(0x1100,target,[])]
            text=''.join(function(*r) for r in image).replace('  304: 8082 ret','  304: 00000000 l.li a5,0x600\n  30a: 8082 ret').replace('  500: 8082 ret','  500: 00000000 jalr a5\n  504: 8082 ret')
            nm=''.join(f'{a:08x} 00000040 t {n}\n' for a,n,_ in image)
            def audit(t=text,flag=direct):return service_tx_submit_link(t,'ws63_native_tx_submit_input_window',body_transport=True,body_periodic=True,symbols=nm,media_update=True,direct_shape=flag)
            self.assertTrue(audit()['pass_']);self.assertFalse(audit(flag=not direct)['pass_'])
            self.assertFalse(audit(text.replace('1000: 000000ef jal','1000: 000000ef lw'))['pass_'])
            for bad in (1,None,'1'):
                with self.assertRaises(ValueError):audit(flag=bad)

    def check(self,text):return service_tx_submit_link(text,'ws63_native_tx_submit_origin')
    def test_actual_target_wrapper_and_metadata_edges_required(self):
        result=self.check(image());self.assertTrue(result['pass_'])
        self.assertEqual([v['address'] for v in result['path']],['0x100','0x200','0x600'])
        for name in ('prepare','publish','abort'):
            self.assertFalse(self.check(image().replace(f'<ws63_service_tx_{name}>','<unrelated>',1))['pass_'])

    def test_duplicate_static_names_are_not_unioned(self):
        text=image().replace('100: 000000ef jal ra,200 <submit>','100: 000000ef jal ra,700 <submit>')
        text+=function(0x700,'submit')
        self.assertFalse(self.check(text)['pass_'])
        # A complete unrelated same-name body cannot repair the actual callee.
        text=image().replace('20c: 000000ef jal ra,600 <ws63_native_tx_submit_origin>','20c: 8082 ret')
        text+=function(0x700,'submit',[(0x600,'ws63_native_tx_submit_origin')])
        self.assertFalse(self.check(text)['pass_'])

    def test_only_named_private_clones_are_traversed(self):
        text=image().replace('<submit>','<submit.constprop.2.isra.1>')
        self.assertTrue(self.check(text)['pass_'])
        self.assertFalse(self.check(image().replace('<submit>','<arbitrary_worker>'))['pass_'])

    def test_pointer_load_text_data_and_interior_branches_do_not_count(self):
        original='20c: 000000ef jal ra,600 <ws63_native_tx_submit_origin>'
        for replacement in ('20c: 000000ef lw a0,600 <ws63_native_tx_submit_origin>',
                            '20c: 000000ef .word 600 <ws63_native_tx_submit_origin>',
                            '20c: 000000ef jal ra,602 <ws63_native_tx_submit_origin+0x2>',
                            '20c: 000000ef jal ra,600 <wrong_name>'):
            self.assertFalse(self.check(image().replace(original,replacement))['pass_'])

    def test_indirect_and_undefined_targets_cannot_prove_path(self):
        self.assertFalse(self.check(image().replace('jal ra,200 <submit>','jalr a5'))['pass_'])
        self.assertFalse(self.check(image().replace('00000600 <ws63_native_tx_submit_origin>:',
            '00000604 <ws63_native_tx_submit_origin>:'))['pass_'])

    def test_tail_or_one_more_named_layer_within_bound(self):
        text=image().replace('20c: 000000ef jal ra,600 <ws63_native_tx_submit_origin>',
            '20c: 000000ef j 700 <submit_native>')
        text+=function(0x700,'submit_native',[(0x600,'ws63_native_tx_submit_origin')])
        self.assertTrue(self.check(text)['pass_'])
        text=text.replace('700: 000000ef jal ra,600 <ws63_native_tx_submit_origin>',
            '700: 000000ef jal ra,800 <submit_native.constprop.1>')
        text+=function(0x800,'submit_native.constprop.1',[(0x600,'ws63_native_tx_submit_origin')])
        self.assertFalse(self.check(text)['pass_'])

    def test_ambiguous_public_root_is_rejected(self):
        self.assertFalse(self.check(image()+function(0x800,'ws63_service_channel_submit_origin'))['pass_'])


if __name__=='__main__':unittest.main()
