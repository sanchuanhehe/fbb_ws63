"""Review public selector instructions, never session data or live registers."""
import re
import struct

from audit_iob_install import (MappedImage, PROFILES, ROM_SYMBOLS, T_ROM, allocated_bytes,
                               compressed_jump, jump_target, read_code_windows, sha, text_elf)
from map_replay import require


BOOT = 'hi3372-ccm-boot-code-20261216'
SELECT = {
    0x9709e: ('encrypt_set_ccmctr_initial_vector', 4, '72326e254699f30f5312afe6c340b0206db6389e2c9a5242683518532eaea012'),
    0x96f34: ('encrypt_set_aes_ccm_sk', 30, 'da0c1750bb6b6d0f177992098fd95cfdddaa1bc3ecb021a3407fe298400bf6fe'),
    0x96fdc: ('encrypt_set_sm4_ccm_sk', 38, 'ace0eb862ad4af490f1cc685995785d7a1a6a7c93e5a2d63725484492599e23f'),
    0x970b8: ('encrypt_set_ccmctr_session_key', 26, '0f9a990eea9c8527e6ad023f73222cffd0c51df301131b632bce2358d114ba11'),
    0x97170: ('encrypt_set_sed_sk', 114, 'cf08cf13b8b04377b76de562be9602ad444b1a49ab707bb7336f320d9d6dea62'),
    0x970f4: ('encrypt_clear_sed_counter', 58, '9d0c90019e60026c740782a4ada8ed8ba348711feb3be7a38e784e8d053949e3'),
    0x971e2: ('encrypt_set_ccmctr_mask', 28, 'c437caf524d5595441216ac9aa3451cc4813048ffd5be30e9feff607c1bde78f'),
    0x971fe: ('encrypt_reset_ccmctr_enc', 36, '28da7540920efe9df72aa660aa55c00710e89913fbd8e2cc6f8067e73f4c852b'),
}
SOURCES = {
    'ac1': 'ef76a245ca7de25f6c83a1e24221f1b2e466a5cf42b5533b707e54cfbe8fb642',
    'parent-iv': '7d0508f0ffc11c6c0320199756ae068b315731dd84efc4610870f0b087203f44',
}
MASK = 0x3c00


def selected(value):
    """Require a masked read and a separate validity witness from the caller."""
    require(type(value) is int and value >= 0 and not value & ~MASK, 'unmasked selector')
    return {0x1400: 'SM4', 0: 'AES'}.get(value, 'UNKNOWN')


def fangge_program(rom, image, symbols):
    for pc, (name, _, _) in SELECT.items():
        require(re.search(r'^-Wl,--defsym,' + name + f'={pc:#010x}\\r?$', symbols.decode(), re.M),
                f'wrong symbol at {pc:#x}')

    def target(pc, link=1):
        return jump_target(pc, int.from_bytes(image.read(pc, 4), 'little'), link=link)

    dispatch = rom[0x970b8]
    require([target(p) for p in (0x54b80, 0x54b8c, 0x54b98)] == [0x970d2, 0x970b8, 0x9709e]
            and image.read(0x54b84, 4).hex() == '03c5b403'  # LBU +59
            and jump_target(0x970be, struct.unpack_from('<I', dispatch, 6)[0], link=1) == 0x3270
            and target(0x3270, 0) == 0x5111a and dispatch[12:14].hex() == '1c45'  # LW +8
            and image.read(0x5111a, 22).hex() == '814505466367a600a565938505a6abf5a5182e858280',
            'unexpected group selector dispatch')
    rows = []
    for row, (start, extra) in enumerate(((0x96fdc, '93e606409396c628'), (0x96f34, ''))):
        setter, = struct.unpack('<I', image.read(0x8a60 + 24*row + 8, 4))
        code = rom[start]
        # MULIADD stride 228. LHU +14, LUI 12, ADDI 1023, AND, optionally
        # ORI 1024 / SBSETI 12, SH +14, then tail-call common body.
        require(setter == start and code[:-2].hex() ==
                '05660326c6922b76a6e4b70681593696762631671307f73ff98e' + extra + '76a6'
                and compressed_jump(start + len(code) - 2, code[-2:]) == 0x97170,
                'unexpected FangGe selector writer')
        value = (1024 | 1 << 12) if extra else 0
        rows.append(dict(row=row, setter=setter, control=value, algorithm=selected(value)))
    return dict(stride=228, rows=rows, keep=(12 << 12) + 1023, common=0x97170)


def ws63_program(rom, table):
    require(sha(rom) == T_ROM and sha(table) == '81df5cb19d4975ffa6d2acbd7ef2e0a9ffb6d7d144b8e8470e6304c1af48b241',
            'unreviewed WS63 ROM or table')
    # ANDSHF ROR32(-25,25), optional ORI 1024, AND 0xcfff, optional OR 4096.
    # Independently decoded 196 B stride. Dispatch uses row*24 + 8.
    require(rom[0x38ea6:0x38ec2].hex() == 'aa872e85bbf507021f07b8021800db17f7189c4799c3b28582878280',
            'unexpected WS63 dispatch')
    rows = []
    for row, (pc, ops) in enumerate(((0x138672, '93e70740f58f8566d58f'), (0x13858c, 'f58f'))):
        setter, = struct.unpack_from('<I', table, 24*row + 8)
        expected = bytes.fromhex('b707180003d7e727b70701499d563e975b17a7c47e27231f070a9bc7d7f2f576fd16' + ops + '7ea7')
        require(setter == pc and rom.startswith(expected, pc - 0x100000), 'unexpected WS63 selector writer')
        value = (1024 & 0xcfff | 4096) if row == 0 else 0
        rows.append(dict(row=row, setter=setter, control=value, algorithm=selected(value)))
    operand = (-25) & 0xffffffff
    return dict(stride=196, rows=rows, keep=((operand >> 25) | (operand << 7)) & 0xcfff)


def audit(root, sdk, export=None):
    log = (root/BOOT/'session.log').read_bytes()
    code = read_code_windows(log.decode(), 'SELECT', SELECT)
    require(sha(log) == '79d754925f36b62157c926ad77a61dfbc53fddd7d49fe31e0cdeba4b6e9cfa52',
            'expected the original isolated boot')
    sub, variant, pin, sym_pin = PROFILES['bmic']
    raw = (sdk/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin').read_bytes()
    symbols = (sdk/sub/ROM_SYMBOLS).read_bytes()
    require((sha(raw), sha(symbols)) == (pin, sym_pin), 'wrong bmic image or symbols')
    g = fangge_program(code, MappedImage(raw), symbols)
    rom = (root/'rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin').read_bytes()
    for name, digest in SOURCES.items():
        elf = (root/f'build-fangge-media-309-{name}-20261216/ws63-audio.elf').read_bytes()
        require(sha(elf) == digest, 'unrecognized WS63 program')
        table = allocated_bytes(elf, 0x1802b8, 48)
        with (root/f'hi3372-{name}-window-20261216/readback309/application.bin').open('rb') as flash:
            flash.seek(0x19f8)
            require(flash.read(48) == table, 'table differs from application readback')
        t = ws63_program(rom, table)
    require(g['keep'] == t['keep'] == (0xffff ^ MASK), 'unexpected writable selector bits')
    if export:
        export.mkdir(exist_ok=False)
        for pc, body in code.items():
            (export/f'{pc:#010x}.elf').write_bytes(text_elf(body, pc))
    return dict(source='ROM code and initial dispatch tables', boot=BOOT, observation=sha(log),
                bmic=pin, ws63_rom=T_ROM, ws63_images=SOURCES, g=g, t=t,
                byte_offset=14, mask=MASK, protection_offset=4, protection_mask=0xf00,
                active_algorithm=None, independent_mic=None)


def _public_read(raw, offset):
    event, p, c, ep, ec, head, heads, tl, tm, th, rl, rm, rh, depth = struct.unpack_from('<I12HB', raw, offset)
    require(not ((ep | ec) & ~0xf00) and th < 128 and rh < 128 and
            raw[offset+29:offset+32] == bytes(3), 'out-of-domain CCM1 observation')
    return dict(event=event, parent=selected(p), child=selected(c),
                parent_masked=p, child_masked=c, parent_enable=ep, child_enable=ec,
                head_word=head, heads=heads, depth=depth,
                tx_base=tl | tm << 16 | th << 32, rx_base=rl | rm << 16 | rh << 32)


def _issue(a, b):
    if a['event'] != b['event']:
        return 5
    if any(x[k] != 0xf00 for x in (a, b) for k in ('parent_enable', 'child_enable')):
        return 6
    for i, fields in enumerate((('parent_masked', 'child_masked'), ('tx_base', 'rx_base'),
                                ('head_word', 'heads', 'depth')), 7):
        if any(a[k] != b[k] for k in fields):
            return i
    return 10 if 'UNKNOWN' in (a['parent'], a['child']) else 0


def member_points(raw, binding, auth, group):
    """Bound G task brackets, with no implied radio observation."""
    require(len(raw) == 736, 'wrong CCM1 record length')
    if not any(raw):
        return dict(complete=False, reason='no CCM1 attempts', points=[], independent_mic=None)
    magic, version, size, gen, conn, handle, mask, invalid = struct.unpack_from('<8I', raw)
    require((magic, version, size) == (0x314d4343, 1, len(raw)) and
            (gen, conn, handle) == (binding['g_generation'], binding['g_connection'], binding['g_handle'])
            and (conn, handle, binding['external_set'], binding['member_slot']) == (1, 0xa2, 8, 0)
            and (gen, conn) == (auth['generation'], auth['conn']) and gen
            and 0 < mask <= 255 and not invalid & ~mask
            and mask & 15 == (1 << len(group['points']))-1, 'unbound CCM1 record')
    cm = auth.get('indication') or {}
    expected = {1: 'SM4', 2: 'AES'}.get(cm.get('crypto_algo')) if cm.get('both_enabled') else None
    samples = []
    stages = ('stream_entry', 'receive_lead', 'accepted_one', 'accepted_32',
              'idle_one_early', 'idle_one_late', 'idle_two', 'idle_32')
    for i, stage in enumerate(stages):
        data = raw[32+i*88:32+(i+1)*88]
        if not mask & (1 << i):
            require(not any(data), 'unpublished CCM1 data')
            continue
        begin, end, accepted, valid, reason = struct.unpack_from('<QQIHH', data)
        a, b = _public_read(data, 24), _public_read(data, 56)
        require(reason <= 10 and valid == int(not reason) and bool(invalid & 1 << i) == bool(reason)
                and accepted == (0, 0, 1, 32, 1, 1, 2, 32)[i], 'invalid CCM1 point')
        if i < 4:
            p = group['points'][i]
            require((begin, end, accepted) == (p['begin_us'], p['end_us'], p['accepted']) and
                    reason == (_issue(a, b) if p['valid'] else 1), 'CCM1 install pairing')
            if valid:
                require(all(p[k] == a[k] for k in ('event', 'tx_base', 'rx_base')), 'CCM1 install changed')
        else:
            ref = 3 if i == 7 else 2
            require(len(group['points']) > ref and group['points'][ref]['valid'] and
                    (reason in (2, 3, 4) or reason == _issue(a, b)), 'CCM1 idle pairing')
        if valid:
            require(0 < begin <= end, 'invalid CCM1 bracket')
        samples.append(dict(slot=i, stage=stage, begin_us=begin, end_us=end, accepted=accepted,
                            valid=bool(valid), reason=reason, first=a, last=b,
                            agrees_with_cm=(a['parent'] == a['child'] == expected) if valid and expected else None))
    ordered = [p for p in sorted(samples, key=lambda p: (0, 1, 2, 4, 5, 6, 3, 7).index(p['slot'])) if p['valid']]
    require(all(a['end_us'] <= b['begin_us'] and
                (b['first']['event'] - a['first']['event']) % (1 << 32) < 1 << 31
                for a, b in zip(ordered, ordered[1:])), 'unordered CCM1 observations')
    heads = [p for p in ordered if p['accepted'] and p['first']['heads'] and p['first']['head_word']]
    return dict(complete=bool(mask == 255 and not invalid and group['complete'] and expected),
                expected=expected, mask=mask, invalid=invalid, points=samples,
                different=[p['slot'] for p in ordered if p['agrees_with_cm'] is False],
                first_observed_head=heads[0]['slot'] if heads else None, first_actual_tx=None,
                independent_mic=None, scope='Task observations only. A queue head does not identify an air packet.')


_FOLLOWER_ROW = struct.Struct('<6H4B20H')
_FOLLOWER_TAG = b'CCM_SELECTOR_RETIRED'
_FOLLOWER_LINE = re.compile(
    rb'^\[AUDIOCTRL\] CCM_SELECTOR_RETIRED version=1 ' +
    b''.join(k + rb'=(0|[1-9][0-9]{0,9}) ' for k in
             b'generation epoch acb iob mask invalid tx rx'.split()) +
    rb'raw=([0-9a-f]{448}) irq=0\r?\n', re.M)


def _follower_read(words, usable):
    parent, child, ep, ec, tl, tm, th, rl, rm, rh = words
    require(not ((parent | child) & ~MASK or (ep | ec) & ~0xf00) and th < 128 and rh < 128,
            'out-of-domain follower selector or base')
    return dict(parent_masked=parent, child_masked=child, parent_enable=ep, child_enable=ec,
                tx_base=tl | tm << 16 | th << 32, rx_base=rl | rm << 16 | rh << 32,
                parent=selected(parent) if usable else 'UNKNOWN',
                child=selected(child) if usable else 'UNKNOWN')


def _follower_point(slot, row, counts, invalid):
    from media_evidence import RXPD_DONE, RXPD_MASK
    event, index, offset, status, control, length, kind, ordinal, bit6, reason = row[:10]
    left, right = row[10:20], row[20:]
    require(reason <= 15 and bool(invalid & (1 << slot)) == bool(reason)
            and bit6 <= 1 and length <= 2047, 'invalid follower observation flags')
    if slot == 0:
        require(not kind and not ordinal and (event, index, offset) == (65535,)*3 and
                not (status or control or length or bit6 or reason & 8), 'bad install metadata')
    else:
        require(kind in (1, 2) and (slot == kind and ordinal == 1 or
                slot == 3 and ordinal == 32 and counts[kind] == 32), 'wrong follower phase')
        if (reason & 1 or reason & 8) and not (offset or status or control or length or bit6):
            pass  # No PD read. Event and index were saved before the rejection.
        else:
            stride = 28 if kind == 1 else 72
            require(not reason & 1 and stride*index <= offset <= 65536-stride and
                    offset % 2 == 0 and (length or reason & 8), 'invalid follower PD bounds')
            if kind == 1:
                require(bit6 == (length >> 6) & 1 and (reason & 8 or
                        0 < control <= 65536-length and control % 4 == 0), 'invalid follower TXPD')
            else:
                require(index < 255 and (status & RXPD_DONE or reason & 8), 'invalid follower RXPD')
    if reason & 1:
        require(reason == 1 and not any(left + right), 'unowned follower observation')
    else:
        require(bool(reason & 2) == (left != right) and
                bool(reason & 4) == any(v != 0xf00 for v in left[2:4] + right[2:4]),
                'follower double-read or protection verdict mismatch')
    first, last = (_follower_read(sample, not reason) for sample in (left, right))
    known = 'UNKNOWN' not in (first['parent'], first['child'])
    return dict(slot=slot, stage=('install', 'first_tx', 'first_rx', 'stable')[slot],
                event=event, index=index, offset=offset, status=status, control=control,
                length=length, kind=kind, ordinal=ordinal, bit6=bit6, reason=reason,
                first=first, last=last, valid=not reason and known,
                rx_rejected=bool(status & RXPD_MASK) if kind == 2 and not reason & 9 else None)


def follower_points(uart: bytes, expected_parent: int, expected_epoch: int, expected_acb: int,
                    expected_iob: int):
    """One retired 309 synthetic transaction. Completeness applies only to sampled fields."""
    identity = (expected_parent, expected_epoch, expected_acb, expected_iob)
    require(isinstance(uart, bytes) and all(type(x) is int for x in identity) and
            all(0 < x <= 0xffffffff for x in identity[:2]) and
            all(0 <= h < 255 for h in identity[2:]) and expected_acb != expected_iob,
            'invalid expected follower owner')
    match = _FOLLOWER_LINE.search(uart)
    require(uart.count(_FOLLOWER_TAG) == int(bool(match)), 'ambiguous or malformed follower CCM1 line')
    mask = invalid = tx = rx = 0
    points = []
    if match:
        *owner, mask, invalid, tx, rx = map(int, match.groups()[:-1])
        require(tuple(owner) == identity and max(tx, rx) <= 32 and not invalid & ~mask and
                mask == 1 | int(tx > 0) << 1 | int(rx > 0) << 2 | int(max(tx, rx) == 32) << 3,
                'follower CCM1 identity or coverage mismatch')
        raw = bytes.fromhex(match[9].decode('ascii'))
        for slot, row in enumerate(_FOLLOWER_ROW.iter_unpack(raw)):
            if not mask & (1 << slot):
                require(not any(row), 'unpublished follower data')
                continue
            point = _follower_point(slot, row, (0, tx, rx), invalid)
            if slot == 3:
                start = next(p for p in points if p['slot'] == point['kind'])
                require(0 < (point['event'] - start['event']) % 65536 < 32768, 'stale follower stable event')
                if not ((point['reason'] | start['reason']) & 9):
                    stride = 28 if point['kind'] == 1 else 72
                    require(point['offset'] - start['offset'] == (point['index'] - start['index'])*stride,
                            'follower descriptor base changed')
            points.append(point)
    missing = [i for i in range(4) if not mask & (1 << i)]
    unknown = [p['slot'] for p in points if not p['valid']]
    valid = [p for p in points if p['valid']]
    complete = not missing and not unknown
    # Failures do not imply AES, even when the unread fields are zero.
    pairs = {(p['first']['parent'], p['first']['child']) for p in valid}
    return dict(complete=complete, mask=mask, invalid=invalid, tx=tx, rx=rx, points=points,
                missing=missing, unknown=unknown, stable_at_samples=len(pairs) == 1 if complete else None,
                different=[p['slot'] for p in valid if p['first']['parent'] != p['first']['child']],
                independent_mic=None, delivery=None, scope='Local selector samples only. RXPD rejects may contain stale metadata.')
