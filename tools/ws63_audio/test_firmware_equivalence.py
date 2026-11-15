import struct
import tempfile
from pathlib import Path
import unittest

from firmware_equivalence import compare,elf_image,allocated_bytes,FILES


def image(*,bss=32,entry=0x1000,debug=b'old',text=b'code',load_memory=64):
    names=b'\0.text\0.bss\0.debug_info\0.shstrtab\0'
    ident=b'\x7fELF\x01\x01\x01'+b'\0'*9
    header=struct.pack('<16sHHIIIIIHHHHHH',ident,2,243,1,entry,52,256,0,52,32,1,40,5,4)
    load=struct.pack('<8I',1,128,0x1000,0x1000,len(text),load_memory,5,4)
    data=bytearray(456);data[:52]=header;data[52:84]=load
    data[128:128+len(text)]=text;data[160:160+len(debug)]=debug;data[192:192+len(names)]=names
    rows=[(0,)*10,(1,1,6,0x1000,128,len(text),0,0,4,0),
          (7,8,3,0xa00000,0,bss,0,0,4,0),(12,1,0,0,160,len(debug),0,0,1,0),
          (24,3,0,0,192,len(names),0,0,1,0)]
    for i,r in enumerate(rows):data[256+i*40:296+i*40]=struct.pack('<10I',*r)
    return bytes(data)


class Equivalence(unittest.TestCase):
    def test_allocated_bytes_ignore_debug_and_reject_bss_or_ambiguous_ranges(self):
        self.assertEqual(allocated_bytes(image(),0x1000,4),b'code')
        for address,size in ((0xa00000,4),(0x1001,4),(-1,1),(0x1000,0),
                             (0x1000,True),(2**32-1,2)):
            with self.subTest(address=address,size=size),self.assertRaises(ValueError):
                allocated_bytes(image(),address,size)
        raw=bytearray(image())
        struct.pack_into('<10I',raw,256+3*40,12,1,2,0x1000,160,4,0,0,1,0)
        with self.assertRaises(ValueError):allocated_bytes(bytes(raw),0x1000,4)

    def test_debug_only_difference_is_not_a_runtime_difference(self):
        self.assertEqual(elf_image(image()),elf_image(image(debug=b'new debug')))

    def test_nobits_change_is_visible_even_with_identical_flash(self):
        self.assertNotEqual(elf_image(image()),elf_image(image(bss=36)))

    def test_entry_load_memory_or_instruction_change_is_not_equal(self):
        for altered in (image(entry=0x1004),image(load_memory=68),image(text=b'CODE')):
            self.assertNotEqual(elf_image(image()),elf_image(altered))

    def test_malformed_unknown_or_truncated_input_never_compares_equal(self):
        for data in (b'',image()[:51],image()[:400],b'bad!'+image()[4:]):
            with self.assertRaises((ValueError,struct.error)):elf_image(data)
        data=bytearray(image());data[4]=2
        with self.assertRaises(ValueError):elf_image(bytes(data))

    def test_build_comparison_checks_all_three_packages_and_runtime_image(self):
        with tempfile.TemporaryDirectory() as t:
            a,b=Path(t)/'a',Path(t)/'b';a.mkdir();b.mkdir()
            for d in (a,b):
                for name in FILES:(d/name).write_bytes(b'same')
                (d/'ws63-audio.elf').write_bytes(image())
            self.assertTrue(compare(a,b)['equivalent'])
            (b/'ws63-audio.elf').write_bytes(image(bss=36))
            r=compare(a,b);self.assertFalse(r['equivalent']);self.assertTrue(all(r['checks'][k] for k in FILES))
            (b/'ws63-audio.elf').write_bytes(image())
            (b/FILES[2]).write_bytes(b'different');self.assertFalse(compare(a,b)['equivalent'])

    def test_header_inside_load_is_still_a_strict_difference(self):
        a=bytearray(image(load_memory=128));struct.pack_into('<8I',a,52,1,0,0x1000,0x1000,128,128,5,4)
        b=bytearray(a);b.extend(b'\0'*4);b[260:460]=a[256:456];struct.pack_into('<I',b,32,260)
        x,y=elf_image(bytes(a)),elf_image(bytes(b))
        self.assertEqual(x['sections'],y['sections'])
        self.assertNotEqual(x['loads'],y['loads'])
        self.assertNotEqual(x,y)  # Never silently ignore an ELF-loader change.


if __name__=='__main__':unittest.main()
