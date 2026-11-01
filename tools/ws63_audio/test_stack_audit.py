import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from stack_audit import adjustment, analyze_function, functions, instructions, memory_rows, path_evidence, compiler_comparison


class StackAuditTest(unittest.TestCase):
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
