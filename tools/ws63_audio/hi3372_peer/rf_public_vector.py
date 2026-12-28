"""Verify only the two published startup fixtures from the tracked C headers."""
import hashlib
from pathlib import Path
import re
import struct

from cryptography.hazmat.primitives.ciphers.aead import AESCCM


def check():
    platform = Path(__file__).resolve().parents[3]/'src/application/ws63/ws63_audio/platform'
    source = ''.join((platform/name).read_text() for name in
                     ('ws63_rf_engine_private.h', 'ws63_rf_public_long_private.h'))

    def data(name, size):
        expr = r'static const uint8_t '+name+r'\[([0-9]+)\] = \{([^}]+)\};'
        (width, body), = re.findall(expr, source)
        buf = bytes(int(x.strip(), 0) for x in body.split(',') if x.strip())
        if int(width) != len(buf) or len(buf) != size:
            raise ValueError(name)
        return buf

    published = data('annex_key', 16)
    callback = data('media_controller_fixture', 16)
    # Model the ROM's halfword stores from the last address downwards.
    words = struct.unpack('>8H', callback)
    imported = struct.pack('<8H', *reversed(words))
    if imported != published or callback == published:
        raise ValueError('callback to API representation')
    short = AESCCM(published, tag_length=4).encrypt(
        data('annex_nonce', 13), data('annex_plain', 17), bytes(1))
    plain = struct.pack('<160H', *range(0x9362, 0x9402))
    frame = AESCCM(imported, tag_length=4).encrypt(data('media_nonce', 13), plain, bytes(1))
    if short != data('annex_wire', 21) or frame != data('media_wire', 324):
        raise ValueError('public AES-CCM fixture')
    if (hashlib.sha256(frame[:-4]).digest() != data('media_body_sha', 32) or
            hashlib.sha256(frame).digest() != data('media_frame_sha', 32)):
        raise ValueError('public media fixture digests')


if __name__ == '__main__':
    check()
    print('PASS public inputs only: 17+4 and 320+4 bytes, two media digests and callback layout')
