#!/usr/bin/env python3
"""Independent bit-list BCH/LFSR reference for local native ABI validation.
No device access; not an over-air or ISO acceptance test.
"""
def encode(pid, frame):
    if not 0 <= pid < 2**24 or frame not in (0, 1):
        raise ValueError('24-bit PID, standard frame0 or1 required')
    bits = [(pid >> i) & 1 for i in range(24)]
    if frame == 0:
        bits = [1, 0] + bits
    degree, generator, width, tap = (5, 0o45, 5, 1) if frame == 0 else (39, 0o17323260404441, 6, 0)
    dividend = [0] * degree + bits
    poly = [(generator >> i) & 1 for i in range(degree + 1)]
    for i in reversed(range(degree, len(dividend))):
        if dividend[i]:
            for j, coefficient in enumerate(poly):
                dividend[i - degree + j] ^= coefficient
    code = bits + dividend[:degree]
    register = [1] * width
    for i in range(len(code)):
        code[i] ^= register[-1]
        register = [register[-1] ^ register[tap]] + register[:-1]
    code += [0]
    return sum(bit << i for i, bit in enumerate(code))


def valid(word, frame):
    if frame:
        return word != 0x7de7585c6d226540
    bits = f'{word:032b}'
    return (word != 0x5a2bda62 and '0000000' not in bits and '1111111' not in bits
            and sum(a != b for a, b in zip(bits, bits[1:])) < 26)


def corpus():
    state = 0x38636301
    for n in range(256):
        state ^= (state << 13) & 0xffffffff
        state ^= state >> 17
        state ^= (state << 5) & 0xffffffff
        pid = 0 if n == 0 else 0xffffff if n == 1 else 1 << (n - 2) if n < 26 else state & 0xffffff
        yield pid


def expected():
    digest, rejected = 2166136261, 0
    for pid in corpus():
        for frame in (0, 1):
            word = encode(pid, frame)
            for byte in word.to_bytes(8, 'little'):
                digest = ((digest ^ byte) * 16777619) & 0xffffffff
            if not frame and not valid(word, frame):
                rejected += 1
    return {'vectors': 512, 'hash': f'{digest:08x}', 'rejected_fsk': rejected}

if __name__ == '__main__':
    import json
    print(json.dumps(expected(), indent=2))
