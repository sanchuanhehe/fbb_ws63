"""Independent standard vectors against actual host C, not a radio backend.

The three-byte input starts at the periodic adaptation body, not the type/
linked-PDU prefix. Expected headers below are fixed standard vectors, not
derived by calling the C encoder. No board, flash, reset or network.
"""
import ctypes as C
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[2]
COMPONENT=ROOT/'src/application/ws63/ws63_audio'
BYTE=C.c_uint8


class Frame(C.Structure):
    _fields_=[('data',C.POINTER(BYTE)),('length',C.c_uint16),
              ('segment',BYTE),('sdu_in_group',BYTE)]


class PeriodicBodyCodec(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='ws63-periodic-body-')
        target=Path(cls.tmp.name)/'codec.so'
        subprocess.run(['/usr/bin/gcc','-std=c11','-shared','-fPIC','-Wall','-Wextra',
            '-Werror','-Wconversion','-Wshadow','-I'+str(COMPONENT/'include'),
            '-I'+str(COMPONENT/'core'),str(COMPONENT/'core/audio_iob_frame.c'),
            '-o',str(target)],check=True,capture_output=True)
        cls.lib=C.CDLL(str(target))
        cls.lib.audio_iob_periodic_frame_encode.argtypes=[C.POINTER(Frame),C.POINTER(BYTE),
            C.c_size_t,C.POINTER(C.c_size_t)]
        cls.lib.audio_iob_periodic_frame_decode.argtypes=[C.POINTER(BYTE),C.c_size_t,C.POINTER(Frame)]
        cls.lib.audio_iob_periodic_frame_encode.restype=C.c_int
        cls.lib.audio_iob_periodic_frame_decode.restype=C.c_int

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_fixed_standard_vectors_not_just_roundtrip(self):
        vectors=[(0,0,0,'000000'),(1,0,1,'080001'),(31,2,7,'fc0007'),
            (32,1,15,'02010f'),(320,0,0,'000a00'),(640,3,2,'061402'),
            (2047,3,31,'fe3f1f')]
        for length,segment,ordinal,head in vectors:
            payload=bytes((i*17+0x63)%256 for i in range(length))
            expected=bytes.fromhex(head)+payload
            src=(BYTE*max(1,length)).from_buffer_copy(payload or b'\0')
            source=Frame(src,length,segment,ordinal)
            dest=(BYTE*2052)(*[0xa5]*2052);written=C.c_size_t(999)
            with self.subTest(length=length,segment=segment,ordinal=ordinal):
                self.assertEqual(self.lib.audio_iob_periodic_frame_encode(C.byref(source),
                    dest,2050,C.byref(written)),0)
                self.assertEqual(written.value,len(expected))
                self.assertEqual(bytes(dest)[:len(expected)],expected)
                self.assertEqual(bytes(dest)[len(expected):],bytes([0xa5])*(2052-len(expected)))
                # Decode an independently constructed frame, not the output.
                wire=(BYTE*len(expected)).from_buffer_copy(expected);out=Frame()
                self.assertEqual(self.lib.audio_iob_periodic_frame_decode(wire,len(wire),C.byref(out)),0)
                self.assertEqual((out.length,out.segment,out.sdu_in_group),(length,segment,ordinal))
                self.assertEqual(C.string_at(out.data,length),payload)
                self.assertEqual(C.cast(out.data,C.c_void_p).value,C.addressof(wire)+3)

    def test_malformed_and_unimplemented_modes_never_publish_a_view(self):
        cases=[(b'',-11),(b'\0\0',-11),(b'\x08\0\0',-11),
            (b'\0\0\0\x63',-11),(b'\0\x40\0',-11),(b'\0\x80\0',-11),
            (b'\0\0\x40',-11),(b'\0\0\x80',-11),(b'\0\0\x20',-2),
            # Aperiodic byte2 can be an offset byte, never an SDU ordinal.
            (b'\x01\0\xc0',-2)]
        for raw,expected in cases:
            buf=(BYTE*max(1,len(raw))).from_buffer_copy(raw or b'\0')
            out=Frame();C.memset(C.byref(out),0x5a,C.sizeof(out));before=bytes(out)
            with self.subTest(raw=raw):
                self.assertEqual(self.lib.audio_iob_periodic_frame_decode(buf,len(raw),C.byref(out)),expected)
                self.assertEqual(bytes(out),before)

    def test_capacity_and_overlap_are_transactional(self):
        payload=(BYTE*320)(*[0x63]*320);f=Frame(payload,320,0,0)
        for capacity in (0,1,2,3,319,320,321,322):
            dest=(BYTE*324)(*[0xa5]*324);written=C.c_size_t(777)
            self.assertEqual(self.lib.audio_iob_periodic_frame_encode(C.byref(f),dest,
                capacity,C.byref(written)),-13)
            self.assertEqual(bytes(dest),bytes([0xa5])*324);self.assertEqual(written.value,777)
        buf=(BYTE*324)(*[0x63]*324);f=Frame(C.cast(C.byref(buf,2),C.POINTER(BYTE)),320,0,0)
        before=bytes(buf);written=C.c_size_t(777)
        self.assertEqual(self.lib.audio_iob_periodic_frame_encode(C.byref(f),buf,
            len(buf),C.byref(written)),-1)
        self.assertEqual(bytes(buf),before);self.assertEqual(written.value,777)
        view=C.cast(buf,C.POINTER(Frame))
        self.assertEqual(self.lib.audio_iob_periodic_frame_decode(buf,323,view),-1)
        self.assertEqual(bytes(buf),before)

    def test_format_width_is_not_a_native_capacity_or_sequence_claim(self):
        payload=(BYTE*1)(0x63);dest=(BYTE*16)(*[0xa5]*16)
        for length,segment,ordinal in ((2048,0,0),(1,4,0),(1,0,32),(1,0,255)):
            f=Frame(payload,length,segment,ordinal);written=C.c_size_t(111)
            self.assertEqual(self.lib.audio_iob_periodic_frame_encode(C.byref(f),dest,
                len(dest),C.byref(written)),-1)
            self.assertEqual(bytes(dest),bytes([0xa5])*16);self.assertEqual(written.value,111)


if __name__=='__main__':unittest.main()
