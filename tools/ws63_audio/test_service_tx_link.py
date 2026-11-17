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
