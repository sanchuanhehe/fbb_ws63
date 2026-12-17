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


def protection_request(root, sdk):
    """Replay the two idle-boot code observations. No connection data or runtime secrets."""
    import observe_3372 as g
    from ft1_lengths import pinned
    from observe_309 import (CCM_DUAL_BUILD, CCM_DUAL_ELF, CCM_DUAL_READBACK,
                             CCM_DUAL_TRIAL, CCM_SELECTOR_AFTER)

    sub, variant, pin, sym_pin = PROFILES['bmic']
    raw = pinned(sdk/sub/'interim_binary/socmn2/bt'/variant/'bt_signed.bin', pin)
    symbols = pinned(sdk/sub/ROM_SYMBOLS, sym_pin).decode().splitlines()
    image = MappedImage(raw)
    trial = root/CCM_DUAL_TRIAL
    witnesses = g.local_feature_image_witnesses(pinned(trial/'flash3372/after.bin', CCM_SELECTOR_AFTER), raw)
    names = dict(g.records_for(g.CCM_SELECTOR_LAYOUT))
    previous = root/'hi3372-ccm-dual-isolation-20261216'
    folder = root/'hi3372-negotiation-rom-20261217'
    reads = {}
    for where, tag, digest, entries in (
        (folder, 'NEGOTIATE', '7866600f335f02510fba92c6e417e87742e232418e3b0486d9033ab58604798f',
         (0xd9818, 0xd9988, 0xd99fa)),
        (folder/'reply', 'REPLY', '30aaa5eeeeae5496191d09f2b31477c48b121c7045da857ca31835c5aa9b9be9',
         (0xd973a, 0xd97e4, 0xd9bd8, 0xd9bfa, 0xd9c1c, 0xd9cb2)),
    ):
        log = pinned(where/'session.log', digest).decode()
        spans = {0x9709e: SELECT[0x9709e]}
        # The entire raw log is pinned. Derive exact code lengths from the adjacent SDK symbols.
        for pc in entries:
            i, = (i for i, row in enumerate(symbols) if row.endswith(f'={pc:#010x}'))
            name = symbols[i].split('=')[0].split(',')[-1]
            size = int(symbols[i+1].split('=')[1], 16) - pc
            data = re.search(fr'^{tag}_ROM base={pc:#010x} bytes=([0-9a-f]+) ', log, re.M)
            require(data and len(data[1]) == 2*size, 'incomplete G function')
            spans[pc] = name, size, sha(bytes.fromhex(data[1]))
        read_code_windows(log, tag, spans)
        before, after = where/'before-code', where/'after-code'
        for path in (before, after):
            require(all((path/f'{name}-live-code-info.bin').read_bytes() == marker
                        for name, marker in witnesses.items()), 'changed FangGe firmware')
        require(len(names) == 45 and all((before/(n+'.bin')).read_bytes() == (previous/(n+'.bin')).read_bytes()
                                         for n in names), 'FangGe was not idle at the expected boundary')
        g.check_idle_records(after, g.CCM_SELECTOR_LAYOUT)
        conn = names['connection']((after/'connection.bin').read_bytes())
        scan = names['discovery']((after/'discovery.bin').read_bytes())
        require(conn['phase_name'] == 'no_match' and not conn['generation'] and not conn['connected']
                and scan['completed'] and scan['scan_stopped_callback'], 'not an isolated observation')
        previous = after
        reads[tag] = dict(sha256=digest, instructions_bytes=sum(spans[p][1] for p in entries),
                          symbols={hex(pc): spans[pc] for pc in entries})

    def target(pc, link=0):
        return jump_target(pc, int.from_bytes(image.read(pc, 4), 'little'), link=link)

    require(target(0x3260) == 0x4a4a0 and target(0x3288) == 0x4a54e
            and sha(image.read(0x4a4a0, 92)) == '485123b12e254509d86c340cae7340b9d3829bed6761b98eebfd6093c0041845'
            and image.read(0x4a54e, 8).hex() == '21650325c5498280'
            and image.read(0x54b60, 4).hex() == '83c5c403' and target(0x54b80, 1) == 0x970d2,
            'unexpected G mode test or child installation')
    mask = read_code_windows((root/BOOT/'session.log').read_text(), 'SELECT', SELECT)[0x971e2]
    require(len(mask) == 28, 'missing mode table')
    elf = pinned(root/CCM_DUAL_BUILD/'ws63-audio.elf', CCM_DUAL_ELF)
    readback = pinned(trial/'readback309/application.bin', CCM_DUAL_READBACK)
    rom = pinned(root/'rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin', T_ROM)
    ws63_program(rom, current_table(elf, readback))
    require(image.read(0x849c, 4) == allocated_bytes(elf, 0x1802b4, 4)
            == readback[0x19f4:0x19f8] == bytes.fromhex('03030300'), 'algorithm word mismatch')
    tables = [image.read(0x8086, 24), allocated_bytes(elf, 0x343326, 24)]
    require(tables[1] == readback[0x113326:0x11333e] and
            all([struct.unpack_from('<HB', row, i*6) for i in range(4)]
                == [(4,16), (5,15), (6,3), (7,3)] for row in tables), 'unexpected ACB control sizes')
    # 0x971e2 indexes two packed byte tables. Both directions enabled is
    # conditional on successful negotiation. Do not infer that it happened.
    shift = 8  # mode 1
    enc, mic = (v >> shift & 255 for v in (0x10001, 0x101))
    return dict(observations=reads, bmic=pin, follower=CCM_DUAL_ELF, follower_rom=T_ROM,
                llcp_internal_bytes=[16,15,3,3], request_mode_offset=15, response_mode_echo=None,
                integrity_only_expected_mask=enc*0x300 | mic*0xc00, cdc1_required_mask=0xf00,
                negotiated_mode=None, live_mic=None, pcm=None)


def ws63_mic_controls(rom, table):
    """Decode the two enable queries independently of the key setter selection."""
    # This also verifies the fixed ROM and table hashes. The query checks the
    # first nonzero result, so it cannot be used to distinguish SM4 from AES.
    selector = ws63_program(rom, table)
    getters = {}
    for label, pc, col, first, second in (
            ('tx', 0x139012, 16, '1c48', '1c54'), ('rx', 0x139034, 20, '5c48', '5c54')):
        code = bytes.fromhex('38801f04b8021800' + first + 'aa8489e7' + second
                             + '91e7014519a082977dd93480268530808287')
        require(rom.startswith(code, pc-0x100000), 'unexpected WS63 MIC dispatch')
        seen = {}
        for row in selector['rows']:
            target, = struct.unpack_from('<I', table, 24*row['row'] + col)
            body = rom[target-0x100000:target-0x100000+26]
            # SED offset + 196 * handle, halfword +4, C.SRLI, C.ANDI 1.
            require(body[:20].hex() == 'b707180083d7e7275b95a7c4b70701493e954a21'
                    and body[22:].hex() == '05898280', 'unexpected WS63 MIC query')
            shift, = struct.unpack_from('<H', body, 20)
            require(shift & ~0x7c == 0x8101, 'not a SED control bit')
            seen[row['algorithm']] = dict(pc=target, bit=shift >> 2 & 31)
        require(len(seen) == 2 and len({q['bit'] for q in seen.values()}) == 1,
                'WS63 algorithm controls differ')
        getters[label] = dict(dispatch=pc, getters=seen)
    return getters


def current_table(elf, readback):
    """Check CDC1 independently of both predecessor applications."""
    table = allocated_bytes(elf, 0x1802b8, 48)
    require(readback[0x19f8:0x19f8+48] == table and readback.count(table) == 1,
            'missing, changed or ambiguous CDC1 dispatch table')
    return table


def _current_host(elf, previous):
    """The encryption enable block moved. Check its bytes AND its new call targets."""
    start = 0x7012dd74
    opening = allocated_bytes(elf, start, 0xb4)
    require(opening == allocated_bytes(previous, 0x7012d8b0, len(opening))
            and sha(opening) == '86f36ff2a8f08cd81440776c58161fa1cd8cb3134048d0fddac7e4392e3e2c50',
            'unreviewed encryption enable block')
    enable = jump_target(0x7012de08, int.from_bytes(allocated_bytes(elf, 0x7012de08, 4), 'little'), link=1)
    establish = compressed_jump(0x7012de24, allocated_bytes(elf, 0x7012de24, 2), link=True)
    require((enable, establish) == (0x7011fb7c, 0x7012dcca), 'different conditional call targets')
    targets = {'0x7012de08': hex(enable), '0x7012de24': hex(establish)}
    handler = 0x70058642
    now = allocated_bytes(elf, handler, 0x1fa)
    old = allocated_bytes(previous, handler, len(now))
    changed = [handler+i for i, pair in enumerate(zip(old, now)) if pair[0] != pair[1]]
    require(sha(now) == '670331fcd9b9cffe146360f53d4ce840808681290f3d972ef23e4a2d48c7ac99'
            and old != now and max(changed) < 0x7005878a, 'changed ICB status/length handler')
    return dict(block=hex(start), calls=targets, handler=hex(handler), handler_sha256=sha(now),
                changed_offsets=[i-handler for i in changed], status_and_callback_suffix_equal=True)


_WRAPPER = 'uapi_drv_cipher_symc_ccm_decrypt_verify'
_DRIVER = 'drv_cipher_symc_ccm_decrypt_verify'
_CONTROL = 'uapi_drv_cipher_symc_crypt'


def _ccm_definitions(dump):
    """Read only public function definitions/argument names, not locations or data."""
    def attr(block, name):
        values = re.findall(r'(?m)^\s*DW_AT_' + name + r'\s+\((.+)\)$', block)
        require(len(values) == 1, 'missing or ambiguous DWARF ' + name)
        return values[0].strip('"')

    out = {}
    for record in re.split(r'(?m)^0x[\da-f]+:\s+DW_TAG_subprogram$', dump)[1:]:
        head, *children = re.split(r'(?m)^0x[\da-f]+:\s+', record)
        if 'DW_AT_declaration' in head:
            continue
        name = attr(head, 'name')
        require(name in (_WRAPPER, _DRIVER, _CONTROL) and name not in out,
                'unexpected or duplicate definition')
        low, high = (int(attr(head, key), 0) for key in ('low_pc', 'high_pc'))
        file = attr(head, 'decl_file').rsplit('/', 1)[-1]
        line = int(attr(head, 'decl_line'))
        args = [attr(child, 'name') for child in children if child.startswith('DW_TAG_formal_parameter')]
        if name != _CONTROL:
            prefix = 'alg' if name == _WRAPPER else 'symc_alg'
            require(args == [prefix] + ('key key_len keyslot_handle iv iv_len aad aad_len '
                                        'cipher_text plain_text data_len tag tag_len').split(),
                    'changed generic verify contract')
        out[name] = dict(file=file, line=line, low=low, high=high, arguments=len(args))
    require(set(out) == {_WRAPPER, _DRIVER, _CONTROL}, 'incomplete CCM and control definitions')
    return out


def _ccm_retention(defs, names, link_map, sections):
    """A zero PC in debug metadata alone cannot establish that code was discarded."""
    ranges = [(s['address'], s['address'] + s['size']) for s in sections
              if s['flags'] & 4 and s['size'] > 0]
    for name, source, line, start, size in (
            (_WRAPPER, 'cipher_simple.c', 271, 0, 46),
            (_DRIVER, 'drv_symc_ccm.c', 145, 0, 136),
            (_CONTROL, 'cipher_simple.c', 20, 0x7009ad46, 36)):
        record = defs[name]
        require((record['file'], record['line'], record['low'], record['high']) ==
                (source, line, start, start + size), 'changed CDC1 driver definition')
        expected = int(name == _CONTROL)
        overlaps = [(lo, hi) for lo, hi in ranges if lo < start + size and start < hi]
        require(len(overlaps) == expected and
                all(lo <= start and start + size <= hi for lo, hi in overlaps),
                'unexpected executable mapping')
        require((name in names) == bool(expected) and
                link_map.count(source + '.obj):(.text.' + name + ')') == expected,
                'symbol or section changed')
    inputs = re.findall(r'drv_symc_ccm\.c\.obj\):\(([^)]+)\)', link_map)
    require(len(inputs) == 6 and len(set(inputs)) == 6 and all(s.startswith('.debug_') for s in inputs),
            'unexpected CCM driver input sections')
    return dict(definitions=defs, driver_debug_sections=inputs, generic_verify_in_image=False,
                scope='CDC1 G application only. Debug definitions are not callable or an IOB verdict.')


def _ccm_link(g_dir, elf_path, image, names):
    import json
    import subprocess
    from firmware_equivalence import elf_image
    from ft1_lengths import pinned
    from observe_309 import CCM_SELECTOR_ELF, CCM_SELECTOR_SIGNED

    manifest = json.loads(pinned(g_dir/'manifest.json',
                                 '535a8a15ccafe441b8fbf396402a938c43663ea97aefbee67b4323bd4c0e6654'))
    hashes = manifest['output']
    require(manifest['target'] == 'demo_bmic_rx' and hashes['application.elf'] == CCM_SELECTOR_ELF
            and hashes['application_signed.bin'] == CCM_SELECTOR_SIGNED, 'different CDC1 build')
    link_map = pinned(g_dir/'application.map', hashes['application.map']).decode()
    dump = subprocess.run(['llvm-dwarfdump', '--show-children', '--recurse-depth=1',
                           *('--name=' + n for n in (_WRAPPER, _DRIVER, _CONTROL)), elf_path],
                          capture_output=True, text=True, check=True)
    require(not dump.stderr, 'incomplete DWARF read')
    elf = pinned(elf_path, CCM_SELECTOR_ELF)
    defs = _ccm_definitions(dump.stdout)
    result = _ccm_retention(defs, names, link_map, elf_image(elf)['sections'])
    ref = defs[_CONTROL]
    code = allocated_bytes(elf, ref['low'], ref['high'] - ref['low'])
    require(image.count(code) == 1 and image.index(code) == 0x6dd46, 'unbound control function')
    return dict(**result, control_signed_offset=image.index(code), control_sha256=sha(code),
                map_sha256=hashes['application.map'])


_T_MODES = {'CRYPTO_SYMC_ALG_AES': 1, 'CRYPTO_SYMC_ALG_SM4': 2,
            'CRYPTO_SYMC_WORK_MODE_CFB': 4, 'CRYPTO_SYMC_WORK_MODE_CCM': 5}


def _t_modes(dump):
    """Check every public enumerator definition in the deployed T application."""
    records = re.split(r'(?m)^(0x[\da-f]+):\s+DW_TAG_enumerator$', dump)[1:]
    require(len(set(records[::2])) == len(records[::2]), 'repeated T enumerator offset')
    counts = dict.fromkeys(_T_MODES, 0)
    for record in records[1::2]:
        names = re.findall(r'DW_AT_name\s+\("([^"]+)"\)', record)
        values = re.findall(r'DW_AT_const_value\s+\((0x[\da-f]+)\)', record)
        require(len(names) == len(values) == 1 and names[0] in counts and
                int(values[0], 0) == _T_MODES[names[0]], 'changed CDC1 T algorithm or mode')
        counts[names[0]] += 1
    require(set(counts.values()) == {9}, 'incomplete CDC1 T enumerators')
    return counts


def _t_config_paths(code):
    """Reviewed generic configuration paths only. No IOB engine execution inferred."""
    def expect(pc, op, args):
        require(code.get(pc) == (op, args), f'changed T configuration path at {pc:#x}')

    # Both long-lived and short-lived generic contexts use the same check.
    expect(0x3af5d4, 'jal', 'ra,3ae81a')
    expect(0x3ae8c8, 'andi', 'a5,a5,2')
    expect(0x3ae8ca, 'beqz', 'a5,3ae8f6')
    expect(0x3ae8d0, 'jal', 'ra,3abe1c')
    expect(0x3abe44, 'jal', 'ra,3abd3e')
    expect(0x3abe46, 'mv', 'a4,a0')
    expect(0x3abe48, 'bnez', 'a0,3abe3e')
    expect(0x3abe3e, 'mv', 'a0,a4')
    expect(0x3abe40, 'popret', '{ra,s0-s6},96')
    expect(0x3ae8f8, 'jal', 'ra,3abd3e')
    expect(0x3ae8fc, 'j', '3ae8d4')
    expect(0x3ae8d4, 'mv', 's0,a0')
    expect(0x3ae8d6, 'bnez', 'a0,3ae88a')
    expect(0x3ae890, 'mv', 'a0,s0')
    # alg in {1,2}. The AES branch differs. SM4 rejects mode >= 5,
    # including CCM, before any later checks can admit the configuration.
    expect(0x3abd40, 'mv', 'a5,a0')
    expect(0x3abd42, 'lw', 'a0,0(a0)')
    expect(0x3abd44, 'addi', 'a4,a0,-1')
    expect(0x3abd48, 'jal', 'ra,3abdf8')
    expect(0x3abd4a, 'bgeui', 'a4,2,3abd5a')
    expect(0x3abd4e, 'lw', 'a1,4(a5)')
    expect(0x3abd50, 'jal', 'ra,3abdf8')
    expect(0x3abdf8, 'lui', 'a6,0x44100')
    expect(0x3abdfc, 'ret', '')
    expect(0x3abd52, 'bnei', 'a0,1,3abd5e')
    expect(0x3abd56, 'bltui', 'a1,7,3abd62')
    expect(0x3abd5e, 'bgeui', 'a1,5,3abd5a')
    expect(0x3abd5a, 'mv', 'a0,a6')
    expect(0x3abd5c, 'popret', '{ra,s0},16')
    return dict(long_call_sites=[0x3ae8d0, 0x3abe44], short_call_sites=[0x3ae8f8],
                sm4_mode_check=0x3abd5e, generic_sm4_ccm_admitted=False,
                controller_support=None, actual_member_verdict=None)


def _t_config_image(signed, readback, span):
    """Match the whole agreed application range, including the last sector."""
    padding = span - len(signed)
    require(bool(signed) and 0 <= padding < 4096 and span % 4096 == 0
            and readback == signed + b'\xff' * padding, 'T application or padded readback changed')
    return dict(signed=sha(signed), readback=sha(readback), padding_bytes=padding)


def _t_ccm_link(build, readback):
    """Bind the public T check to the actual ELF, signed image and full flash receipt."""
    import json
    import subprocess
    from ft1_lengths import pinned
    from kernel_context_evidence import image_layout, selected_functions
    from observe_309 import CCM_DUAL_ELF, CCM_DUAL_END, CCM_DUAL_MANIFEST, CCM_DUAL_REVISION

    manifest = json.loads(pinned(build/'manifest.json', CCM_DUAL_MANIFEST))
    files = manifest['files']
    elf_path = build/'ws63-audio.elf'
    elf = pinned(elf_path, CCM_DUAL_ELF)
    signed = pinned(build/'ws63-audio-sign.bin', files['ws63-audio-sign.bin']['sha256'])
    require(manifest['repository']['base_commit'] == CCM_DUAL_REVISION, 'different T source revision')
    receipt = _t_config_image(signed, readback, CCM_DUAL_END - 0x230000)
    dump = subprocess.run(['llvm-dwarfdump', *('--name=' + n for n in _T_MODES), elf_path],
                          capture_output=True, text=True, check=True)
    require(not dump.stderr, 'incomplete T enum dump')
    counts = _t_modes(dump.stdout)
    assembly = pinned(build/'linked.asm', files['linked.asm']['sha256']).decode()
    names = ('uapi_drv_cipher_symc_set_config', 'kapi_cipher_symc_set_config',
             'drv_cipher_symc_set_config', 'inner_symc_cfg_param_check')
    functions = selected_functions(image_layout(build), assembly, names)
    offsets, code = {}, {}
    for name, f in functions.items():
        address, size = f['address'], f['size']
        raw = allocated_bytes(elf, address, size)
        offset = address - 0x230000
        require(offset >= 0 and signed[offset:offset + size] == raw and readback.count(raw) == 1,
                'configuration code absent or ambiguous in T readback')
        offsets[name] = dict(pc=address, size=size, offset=offset, sha256=sha(raw))
        for pc, op, arguments in f['instructions']:
            require(pc not in code, 'overlapping CDC1 T instructions')
            code[pc] = (op, arguments.split(' <')[0])
    return dict(enums=_T_MODES.copy(), definitions=counts, functions=offsets, paths=_t_config_paths(code),
                receipt=receipt, scope='Static generic SYMC admission only')


def service_scope(root, sdk, *, link=False):
    """Rebind the prior interface survey to the actual signed CDC1 applications.

    Absence of a matching public interface is scoped to these binaries. This
    never invokes crypto, takes session data or treats a name as capability.
    """
    import json
    import subprocess
    from audit_radio_reference import HI3372_TOOLS, RX, ROOT
    from ft1_lengths import pinned
    from observe_309 import (CCM_DUAL_BUILD, CCM_DUAL_ELF, CCM_DUAL_READBACK, CCM_DUAL_TRIAL,
                             CCM_SELECTOR_AFTER, CCM_SELECTOR_ELF, CCM_SELECTOR_SIGNED)

    archive = root/'hi3372-algorithm-readiness-20261216'
    trial = root/CCM_DUAL_TRIAL
    g = json.loads(pinned(archive/'g-scope/report.json',
                          '2b968fe46c69c398be01152ba8785d26bd2c9f43ac5c0c4d966c2249f1b1f82b'))
    t = json.loads(pinned(archive/'t-scope/result.json',
                          'f7b8e9804b142c144b32ef7447f9c90ea90f7d0331a068fbd7f8c6a7c58f945a'))
    for name, digest in g['bth_archives'].items():
        pinned(RX/name, digest)
    source = 'src/application/ws63/ws63_audio/platform/ws63_native_iob.c'
    for name, digest in t['source_sha256'].items():
        if name != source:
            pinned(ROOT/name, digest)
    # The working SDK may advance independently. Verify the exact source
    # archived with the CDC1 firmware, with no fallback to another revision.
    current = pinned(root/CCM_DUAL_BUILD/'source/platform/ws63_native_iob.c',
                     '539e5dec002d0d1b61297a5e9a4b855bf14424fab4b6204511c6a73f70a2724f')
    require(current.index(b'ws63_ccm_selector_pd_locked(') < current.index(b'if(rx_owner_live &&')
            < current.index(b'native_evt_task_gle_iob_process_rx_desc_isr(env,index,event_count);'),
            'unexpected 309 receive path')
    old = pinned(root/'hi3372-member-auth-20261214/checked/application.elf', g['app'])
    g_dir = root/'hi3372-ccm-select-20261216/checked'
    g_app = g_dir/'application.elf'
    loaded = pinned(trial/'flash3372/after.bin', CCM_SELECTOR_AFTER)
    image = pinned(g_dir/'application_signed.bin', CCM_SELECTOR_SIGNED)
    require(loaded.startswith(image), 'FangGe signed image differs from readback')
    host = _current_host(pinned(g_app, CCM_SELECTOR_ELF), old)
    registration = json.loads(pinned(g_dir/'dispatch-link.json',
                                    '52fddf0dd9f67a2cfb49bb17d57f50d5821a454f28e578084f5fd64b86227148'))
    require(registration['elf_sha256'] == CCM_SELECTOR_ELF and registration['registrations'][0] ==
            dict(producer='hci_tl_recv_data_buff_gle_icb', handler='__wrap_hci_tl_gle_recv_icb_data_proc',
                 address=host['handler']), 'wrong ICB registration')
    t_app = root/CCM_DUAL_BUILD/'ws63-audio.elf'
    t_readback = pinned(trial/'readback309/application.bin', CCM_DUAL_READBACK)
    table = current_table(pinned(t_app, CCM_DUAL_ELF), t_readback)
    writers = audit(root, sdk)
    rom = pinned(root/'rf-coupler-readiness-20261121-r1/ws63-23121309-rom.bin', T_ROM)
    require(ws63_program(rom, table) == writers['t'], 'different ROM dispatch')
    symbols = {}
    for role, path, digest in (('G', g_app, CCM_SELECTOR_ELF), ('T', t_app, CCM_DUAL_ELF)):
        nm = subprocess.run([HI3372_TOOLS/'llvm-nm','--defined-only','--format=just-symbols',path],
                            capture_output=True, text=True, check=True)
        names = set(nm.stdout.splitlines())
        require(not nm.stderr and sha(path.read_bytes()) == digest and
                any(n.startswith('sle_') for n in names), 'incomplete application symbols')
        if role == 'G':
            require(all(name in names for name in g['sle_iso_in_link']), 'missing G ISO entries')
        else:
            require('ws63_ccm_selector_pd_locked' in names, 'missing T status observer')
        symbols[role] = dict(elf=digest, sle_names=sum(n.startswith('sle_') for n in names),
                             service_candidates=sum(bool(re.search(g['symbol_filter'], n, re.I)) for n in names),
                             generic_verify=_WRAPPER in names)
        if role == 'G' and link:
            symbols[role]['ccm_link'] = _ccm_link(g_dir, g_app, image, names)
        if role == 'T' and link == 'both':
            symbols[role]['ccm_link'] = _t_ccm_link(t_app.parent, t_readback)
    require(all(not x['service_candidates'] and not x['generic_verify'] for x in symbols.values())
            and not t['SDK_SLE_public_per_packet_MIC_verdict_found']
            and t['SDK_generic_SM4_CCM_rejected'], 'new candidate needs independent interface review')
    return dict(trial=trial.name, bmic=writers['bmic'], ws63_rom=T_ROM, g_host=host,
                t_dispatch_sha256=sha(table), t_table_offset=0x19f8, t_rx_source=sha(current),
                t_generic_sm4_ccm_rejected=t['SDK_generic_SM4_CCM_rejected'],
                archives_checked=len(g['bth_archives']), t_headers=t['SDK_public_headers_checked'],
                defined_symbols=symbols, authorized_same_pdu_verifier_identified=False,
                independent_mic=None, sender_mic=None, receiver_mic=None, status_8010_is_mic=None,
                scope='No identified member-bound independent same-PDU verdict in the surveyed public '
                      'interfaces. Symbol names cannot certify private controller features or MIC validity.')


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
_STAGES = {1: ('install', 'first_tx', 'first_rx', 'stable'),
           2: ('install', 'first_tx', 'first_rx', 'tx_32', 'rx_32')}


def _follower_header(uart, version):
    # The build supplies the expected schema. A v1 record must not satisfy a
    # v2 run, even if a full first-direction observation would pass on v1.
    require(type(version) is int and version in _STAGES, 'unsupported follower selector version')
    size = 2 * _FOLLOWER_ROW.size * len(_STAGES[version])
    match = re.search(
        rb'^\[AUDIOCTRL\] CCM_SELECTOR_RETIRED version=%d ' % version +
        b''.join(k + rb'=(0|[1-9][0-9]{0,9}) ' for k in
                 b'generation epoch acb iob mask invalid tx rx'.split()) +
        rb'raw=([0-9a-f]{%d}) irq=0\r?\n' % size, uart, re.M)
    require(uart.count(_FOLLOWER_TAG) == int(bool(match)), 'ambiguous or malformed follower selector line')
    return match


def _follower_read(words, usable):
    parent, child, ep, ec, tl, tm, th, rl, rm, rh = words
    require(not ((parent | child) & ~MASK or (ep | ec) & ~0xf00) and th < 128 and rh < 128,
            'out-of-domain follower selector or base')
    return dict(parent_masked=parent, child_masked=child, parent_enable=ep, child_enable=ec,
                tx_base=tl | tm << 16 | th << 32, rx_base=rl | rm << 16 | rh << 32,
                parent=selected(parent) if usable else 'UNKNOWN',
                child=selected(child) if usable else 'UNKNOWN')


def _follower_point(slot, row, counts, invalid, version):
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
                slot >= 3 and ordinal == 32 and counts[kind] == 32 and
                (version == 1 or slot == kind + 2)), 'wrong follower phase')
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
    return dict(slot=slot, stage=_STAGES[version][slot],
                event=event, index=index, offset=offset, status=status, control=control,
                length=length, kind=kind, ordinal=ordinal, bit6=bit6, reason=reason,
                first=first, last=last, valid=not reason and known,
                rx_rejected=bool(status & RXPD_MASK) if kind == 2 and not reason & 9 else None)


def follower_points(uart: bytes, expected_parent: int, expected_epoch: int, expected_acb: int,
                    expected_iob: int, *, version=1):
    """One retired 309 synthetic transaction. Completeness applies only to sampled fields."""
    identity = (expected_parent, expected_epoch, expected_acb, expected_iob)
    require(isinstance(uart, bytes) and all(type(x) is int for x in identity) and
            all(0 < x <= 0xffffffff for x in identity[:2]) and
            all(0 <= h < 255 for h in identity[2:]) and expected_acb != expected_iob,
            'invalid expected follower owner')
    match = _follower_header(uart, version)
    # Keep archived v1 output and its one shared 32nd point intact. Only v2
    # requires a full paired read of both selectors in each direction at 32.
    mask = invalid = tx = rx = 0
    points = []
    if match:
        *owner, mask, invalid, tx, rx = map(int, match.groups()[:-1])
        stable_mask = ((int(tx == 32) << 3 | int(rx == 32) << 4) if version == 2
                       else int(max(tx, rx) == 32) << 3)
        require(tuple(owner) == identity and max(tx, rx) <= 32 and not invalid & ~mask and
                mask == 1 | int(tx > 0) << 1 | int(rx > 0) << 2 | stable_mask,
                'follower selector identity or coverage mismatch')
        raw = bytes.fromhex(match[9].decode('ascii'))
        for slot, row in enumerate(_FOLLOWER_ROW.iter_unpack(raw)):
            if not mask & (1 << slot):
                require(not any(row), 'unpublished follower data')
                continue
            point = _follower_point(slot, row, (0, tx, rx), invalid, version)
            if slot >= 3:
                start = next(p for p in points if p['slot'] == point['kind'])
                require(0 < (point['event'] - start['event']) % 65536 < 32768, 'stale follower stable event')
                if not ((point['reason'] | start['reason']) & 9):
                    stride = 28 if point['kind'] == 1 else 72
                    require(point['offset'] - start['offset'] == (point['index'] - start['index'])*stride,
                            'follower descriptor base changed')
            points.append(point)
    missing = [i for i in range(len(_STAGES[version])) if not mask & (1 << i)]
    unknown = [p['slot'] for p in points if not p['valid']]
    valid = [p for p in points if p['valid']]
    complete = not missing and not unknown
    # Failures do not imply AES, even when the unread fields are zero.
    pairs = {(p['first']['parent'], p['first']['child']) for p in valid}
    return dict(complete=complete, mask=mask, invalid=invalid, tx=tx, rx=rx, points=points,
                missing=missing, unknown=unknown, stable_at_samples=len(pairs) == 1 if complete else None,
                different=[p['slot'] for p in valid if p['first']['parent'] != p['first']['child']],
                independent_mic=None, delivery=None, scope='Local selector samples only. RXPD rejects may contain stale metadata.')


# CDC1 prints each halfword most significant nibble first, unlike the
# little-endian selector slots. A block offset is a row ordinal starting at zero.
_PD_HEADER = re.compile(rb'^\[AUDIOCTRL\] CCM_PD version=1 tx=([10]) count=(0|[1-9][0-9]{0,2}) '
                        rb'overflow=(0|[1-9][0-9]{0,4}) words=11 irq=0\r?\n', re.M)
_PD_BLOCK = re.compile(rb'^\[AUDIOCTRL\] CCM_BLOCK tx=([10]) offset=(0|[1-9][0-9]{0,2}) '
                       rb'data=([a-f0-9]{44,132})\r?\n', re.M)


def _packet(words, tx, ordinal):
    from media_evidence import RXPD_DONE, RXPD_MASK
    event, offset, sed76, lo, mid, high, status, control, word, extra, reason = words
    require(not high & ~(MASK | 127) and not extra & ~(31 if tx else 64)
            and (reason == 1 or not reason & ~14), 'unmasked or unknown CCM_PD fields')
    # Owner loss and an unreadable PD return before ANY word except 0,10
    # is filled. Reason 8 can also follow an actual PD readback mismatch.
    present = any(words[1:10])
    require((present and reason != 1) or (not present and reason in (1, 8)),
            'inconsistent CCM_PD ownership')
    length = word & 2047 if tx else word >> 5
    if present:
        require(offset % 2 == 0 and offset <= 65536 - (28 if tx else 72), 'invalid PD offset')
        if not reason & 8:
            require(length and (0 < control <= 65536-length and control % 4 == 0
                                if tx else status & RXPD_DONE), 'invalid PD geometry or missing DONE')
    algorithm = selected(high & MASK) if not reason else 'UNKNOWN'
    rx_read = not tx and not reason & 9
    return dict(ordinal=ordinal, words=list(words), event=event, offset=offset, sed76=sed76,
                base=lo | mid << 16 | (high & 127) << 32, child_masked=high & MASK,
                child=algorithm, status=status, control=control, length_word=word, length=length,
                tx_sn=extra if tx and present else None, rx_low5=word & 31 if not tx and present else None,
                bit6=((word if tx else extra) >> 6) & 1, reason=reason, present=present,
                valid=not reason and algorithm != 'UNKNOWN',
                rx_rejected=bool(status & RXPD_MASK) if rx_read else None,
                signature=status & (RXPD_DONE | RXPD_MASK) if rx_read else None)


def _packet_track(uart, cursor, tx, slots):
    from collections import Counter
    direction = 'tx' if tx else 'rx'
    header = _PD_HEADER.match(uart, cursor)
    require(header and int(header[1]) == tx, 'missing or out-of-order CCM_PD header')
    count, overflow = int(header[2]), int(header[3])
    require(count <= 300 and overflow <= 65535 and (not overflow or count == 300)
            and min(count, 32) == slots[direction], 'CCM_PD coverage or saturation mismatch')
    cursor = header.end()
    rows = []
    for offset in range(0, count, 3):
        block = _PD_BLOCK.match(uart, cursor)
        require(block and int(block[1]) == tx and int(block[2]) == offset and
                len(block[3]) == 44*min(count-offset, 3), 'missing, reordered or short CCM_BLOCK')
        for words in struct.iter_unpack('>11H', bytes.fromhex(block[3].decode('ascii'))):
            rows.append(_packet(words, tx, len(rows)+1))
        cursor = block.end()

    # The extra slot read follows selector_packet in the same hook. A changed
    # bracket or descriptor is evidence to retain, not an alternative match.
    changed = []
    for p in slots['points']:
        if p['kind'] != (1 if tx else 2):
            continue
        r = rows[p['ordinal']-1]
        require(r['event'] == p['event'], 'CCM_PD event differs from its local slot')
        if not p['valid'] or not r['valid'] or any(
                r[k] != p[k] for k in ('offset', 'status', 'control', 'length', 'bit6')) or (
                r['child_masked'], r['base']) != (p['first']['child_masked'], p['first'][direction+'_base']):
            changed.append(p['slot'])
    # Keep distinct producer rows even when two descriptors share an event.
    deltas = [(b['event'] - a['event']) % 65536 for a, b in zip(rows, rows[1:])]
    invalid = [r['ordinal'] for r in rows if not r['valid']]
    valid = [r for r in rows if r['valid']]
    regressions = [i for i, step in enumerate(deltas, 2) if step >= 32768]
    complete = bool(count and not (overflow or invalid or changed or regressions))
    return dict(count=count, overflow=overflow, overflow_saturated=overflow == 65535,
                raw_lengths=dict(Counter(r['length'] for r in rows if r['present'])),
                raw_signatures=dict(Counter(f"0x{r['signature']:04x}" for r in rows if r['signature'] is not None)),
                raw_rejected=sum(r['rx_rejected'] is True for r in rows) if not tx else None,
                complete=complete, rows=rows, valid=len(valid), invalid=invalid,
                unstable=[r['ordinal'] for r in rows if r['reason'] & 2],
                unresolved_slots=changed, repeated_events=deltas.count(0), regressions=regressions,
                stable_at_samples=len({r['child'] for r in valid}) == 1 if complete else None,
                lengths=dict(Counter(r['length'] for r in valid)),
                signatures=dict(Counter(f"0x{r['signature']:04x}" for r in valid if not tx)),
                rejected=sum(r['rx_rejected'] is True for r in valid) if not tx else None), cursor


def follower_packets(uart: bytes, *, version=1):
    """Decode one retired local producer. No peer, on-air or MIC attribution.

    Owner fields originate only from the adjacent selector line. Match them to
    the externally verified owner before joining other records. On RX the five
    low bits of +26 are literal observations, never a sequence number.
    """
    require(isinstance(uart, bytes), 'expected raw 309 UART bytes')
    header = _follower_header(uart, version)
    tags = (uart.count(b'CCM_PD'), uart.count(b'CCM_BLOCK'))
    if tags == (0, 0):
        return dict(complete=False, reason='missing CCM_PD tracks', tx=None, rx=None, independent_mic=None)
    require(header and tags[0] == 2, 'orphan, missing or duplicate CCM_PD')
    owner = tuple(map(int, header.groups()[:4]))
    slots = follower_points(uart, *owner, version=version)
    tx, cursor = _packet_track(uart, header.end(), 1, slots)
    rx, end = _packet_track(uart, cursor, 0, slots)
    require(tags[1] == uart.count(b'CCM_BLOCK', header.end(), end), 'unbound CCM_BLOCK')
    complete = slots['complete'] and tx['complete'] and rx['complete']
    child = {p['first']['child'] for p in slots['points'] if p['valid']}
    child.update(r['child'] for track in (tx, rx) for r in track['rows'] if r['valid'])
    return dict(generation=owner[0], epoch=owner[1], acb=owner[2], iob=owner[3],
                stable_at_samples=(len(child) == 1 and slots['stable_at_samples']) if complete else None,
                complete=complete, tx=tx, rx=rx, independent_mic=None, delivery=None,
                scope='Local descriptor samples only. Native rejects may contain stale metadata.')


# Ordered as in ws63_native_iob_config.c:slot_sample. Live SED+91 is not
# an event-count check. At START, unlike construction, it can already be 0.
_SLOT_FIELDS = ('role', 'env_group', 'env_event', 'env_first', 'env104', 'env108',
                'env_events', 'sed100', 'sed156', 'sed98', 'sed62')


def _slot_difference(s, budget):
    require(0 <= s['differences'] <= 2*s['before'], 'invalid slot difference count')
    if not s['differences']:
        require(all(s[k] == 0 for k in ('event', 'side', 'field', 'value')), 'spurious first slot difference')
        return None
    require(s['side'] in (1, 2) and 0 <= s['event'] <= s['last'] and
            1 <= s['field'] <= len(_SLOT_FIELDS), 'unbound slot difference')
    name = _SLOT_FIELDS[s['field']-1]
    width = 32 if name in ('env_group','env104','env108') else 8 if name == 'role' else 16
    mask = {'sed156': 511, 'sed62': 8191}.get(name, (1 << width)-1)
    require(0 <= s['value'] < 1 << width and s['value'] & mask != budget[name] & mask,
            'invalid first slot readback')
    # No later observe_phy means the final "after" is the verified budget
    # itself. It cannot also have supplied one of the differing samples.
    available = 2*(s['before']-s['event']) - (s['side']-1) - (s['check']==budget['checks'])
    require(s['differences'] <= available, 'more differences than remaining samples')
    return dict(event=s['event'], side='before' if s['side']==1 else 'after', field=name, raw=s['value'])


def follower_slot_span(uart, parent, epoch, acb, handle, installation, *, version, span_version):
    """Retired 309 T only. Supply the independently checked owner and manifest versions.

    A continuous range of programmed groups does not identify an RF packet.
    Wrap, cancellation and receipt gaps are outside this short-window check.
    """
    from event_fence_evidence import board
    from gfsk2m_evidence import _numbers, readback_rows, native_gfsk2m, slot_registers
    require(type(version) is int and version == 2 and type(span_version) is int and span_version == 1 and
            type(installation) is int and 0 < installation < 2**32, 'missing covered follower build or installation')
    stages = follower_points(uart, parent, epoch, acb, handle, version=version)
    pd = follower_packets(uart, version=version)
    require(stages['complete'] and pd['complete'], 'incomplete selector or descriptor observations')
    scope = dict(parent=parent, child=epoch, role=1, handle=handle, installation=installation)
    fence = board(uart, scope)
    require(fence['observation_pass'], 'unretired event fence or different owner')
    n = fence['rows'][0]['normal']
    require(0 < n == fence['rows'][0]['next'] < 65536, 'non-normal or wrapping group range')
    s = _numbers(uart, 'SLOT_SPAN', 'version generation epoch handle installation result before after first '
                  'last check differences invalid side event field value first91 last91 irq')
    require(s and uart.count(b'SLOT_SPAN') == 1 and s['version'] == span_version and
            (s['generation'], s['epoch'], s['handle'], s['installation']) == (parent, epoch, handle, installation)
            and s['result'] == s['irq'] == s['invalid'] == 0, 'invalid or crossed slot span')
    phy, timing = readback_rows(uart)
    require(native_gfsk2m(phy) and slot_registers(timing) and
            all((r['generation'], r['handle'], r['result'], r['irq']) == (parent, handle, 0, 0)
                for r in (phy, timing)) and timing['valid'] == timing['role'] == timing['env_events'] == 1 and
            timing['env104'] == timing['env108'] == 30 and timing['env_group'] == 80 and
            timing['env_event'] == 26 and timing['env_first'] == 13, 'missing installed follower slot reference')
    # Successful installation and scheduler admission each observe the PHY
    # before the first START. Additional observations are legal.
    require(s['before'] == s['after'] == n and s['first'] == 0 and s['last'] == n-1 and
            2+2*n <= s['check'] <= timing['checks'] == phy['checks'] and
            all(0 <= s[k] < 256 for k in ('first91','last91')), 'non-contiguous slot observation')
    require(s['check'] != timing['checks'] or s['last91'] == timing['sed91'],
            'conflicting final slot sample')
    hits = {}
    for direction in ('tx','rx'):
        rows = pd[direction]['rows']
        require(rows and all(0 <= r['event'] < n for r in rows), 'descriptor outside observed slots')
        # This short, single-opportunity diagnostic cannot tell which PD was
        # used if two observations name one group. Empty groups are legal.
        require(all(a['event'] < b['event'] for a,b in zip(rows, rows[1:])),
                'ambiguous descriptor group in short slot span')
        hits[direction] = dict(samples=len(rows), first=rows[0]['event'], last=rows[-1]['event'],
                               groups_without_record=n-len(rows))
    return dict(owner=scope, groups=n, observations=hits, differences=s['differences'],
                first_difference=_slot_difference(s, timing), first91=s['first91'], last91=s['last91'],
                after_last=timing['checks']-s['check'], consistent_at_boundaries=not s['differences'],
                independent_mic=None, selected_pd=None, delivery=None,
                scope='Programmed groups at both START boundaries. PD records need separate completeness evidence.')
