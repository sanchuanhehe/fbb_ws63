import unittest
from em_capacity import WIDTHS,symbol_layout,capture_script,observation


def fixture():
    addresses={'g_em_size':0x1802ac,'g_em_gle_tx_buff_data_count':0x18029a,
        'g_em_gle_tx_buff_data_offset':0x18029c,'g_em_gle_tx_buff_data_size':0x18029e,
        'g_em_comm_rx_buff_count':0x180276,'g_em_comm_rx_buff_offset':0x180278,
        'g_em_comm_rx_buff_size':0x18027a,'g_em_comm_txpd_desc_count_extra':0x180286,
        'g_em_comm_txpd_desc_offset':0x180288}
    values={'g_em_size':32768,'g_em_gle_tx_buff_data_count':4,'g_em_gle_tx_buff_data_offset':24000,
        'g_em_gle_tx_buff_data_size':1532,'g_em_comm_rx_buff_count':8,
        'g_em_comm_rx_buff_offset':1000,'g_em_comm_rx_buff_size':1532,
        'g_em_comm_txpd_desc_count_extra':5,'g_em_comm_txpd_desc_offset':500}
    symbols='\n'.join(f'{addresses[n]:08x} {WIDTHS[n]:08x} D {n}' for n in WIDTHS)+'\n'
    raw='\n'.join(f'EMGLOBAL name={n} address={addresses[n]} width={WIDTHS[n]*8} value={values[n]}' for n in WIDTHS)
    return symbols,(raw+'\nEMCAPTURE prior=running status=0 resumed=0 elapsed_ms=23\n').encode()


class EmCapacity(unittest.TestCase):
    def test_dimensions_are_not_free_counts_or_high_format_support(self):
        symbols,raw=fixture();r=observation(raw,symbol_layout(symbols))
        self.assertEqual(r['aligned_tx_storage_bytes'],1528)
        self.assertEqual(r['aligned_tx_payload_with_mic4_bytes'],1524)
        self.assertTrue(r['tx_block_fit_1440_with_mic4'])
        self.assertFalse(r['full_acceptance']);self.assertNotIn('supported',r)
        small=raw.replace(b'value=1532',b'value=260')
        r=observation(small,symbol_layout(symbols));self.assertEqual(r['aligned_tx_payload_with_mic4_bytes'],252)
        self.assertFalse(r['tx_block_fit_1440_with_mic4'])

    def test_only_sized_aligned_nonoverlapping_dimension_symbols(self):
        symbols,_=fixture();layout=symbol_layout(symbols)
        for line in symbols.splitlines(keepends=True):
            for bad in (symbols+line,symbols.replace(line,'')):
                with self.assertRaises(ValueError):symbol_layout(bad)
        for old,new in (('001802ac','001802ad'),('001802ac','001902ac'),
                        ('00000004 D g_em_size','00000002 D g_em_size'),
                        (' D g_em_size',' T g_em_size'),('001802ac','0018029c')):
            with self.assertRaises(ValueError):symbol_layout(symbols.replace(old,new))
        script=capture_script(layout)
        self.assertIn('catch {resume}',script);self.assertIn('requires a running idle CPU',script)
        self.assertIn('CPU not running after resume',script)
        self.assertLess(script.index('set status [catch'),script.index('halt 1000'))
        self.assertLess(script.index('catch {resume}'),script.index('shutdown error'))
        self.assertNotIn('reset',script);self.assertNotIn('write_memory',script)

    def test_missing_duplicate_context_or_failed_resume_is_not_a_read(self):
        symbols,raw=fixture();layout=symbol_layout(symbols)
        for line in raw.splitlines(keepends=True):
            for bad in (raw+line,raw.replace(line,b'')):
                with self.assertRaises(ValueError):observation(bad,layout)
        for old,new in ((b'prior=running',b'prior=halted'),(b'status=0',b'status=1'),
                        (b'resumed=0',b'resumed=1'),(b'value=32768',b'value=4294967296'),
                        (b'value=1532',b'value=-1'),(b'width=16',b'width=32'),
                        (b'address=1573548',b'address=1573552')):
            self.assertIn(old,raw)
            with self.assertRaises(ValueError):observation(raw.replace(old,new),layout)
        with self.assertRaises(ValueError):observation(raw+b'EMERROR timeout\n',layout)

    def test_block_ranges_and_alignment_are_checked_before_capacity(self):
        symbols,raw=fixture();layout=symbol_layout(symbols)
        for old,new in ((b'value=24000',b'value=24002'),(b'value=1532',b'value=1533'),
                        (b'value=32768',b'value=16384'),(b'value=24000',b'value=1000'),
                        (b'width=8 value=4',b'width=8 value=0'),
                        (b'value=500',b'value=32760')):
            with self.assertRaises(ValueError):observation(raw.replace(old,new),layout)


if __name__=='__main__':unittest.main()
