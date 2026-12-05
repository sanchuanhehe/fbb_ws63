#!/usr/bin/env python3
"""Collect version-pinned radio reference evidence; no build or device access.

An extraction PASS proves provenance only, never semantics or RF support.
Full objects retain local helpers and data relocations. Identical TX/RX archive
bytes are checked independently but disassembled only once.
"""
import argparse
import json
import re
import shutil
import struct
import subprocess
from pathlib import Path

from audit_hi3322_reference import DEFAULT_REFERENCE, DEFAULT_TOOLS, PINNED, sha
from prepare_overlay import HOST_LIB, HOST_PIN, LIB, PIN, ROOT, TOOL
from provenance import repository_state

from audit_hi3322_reference import CONTROLLER_SHA, CONTROLLER_REFERENCE

HS = ROOT.parent / 'hs-fbb/src'
HI = ROOT.parent / 'hi3372/headset'
TX = HI / 'interim_binary/socmn2/libs/bluetooth/bth/demo_bmic_tx'
RX = TX.parent / 'demo_bmic_rx'
LIVE_PIN = '6e894cc8a4e9a2e2fbb5e81bce9880eef094f4a1effdca8eb2c50b14b411a49c'
SERVICE_PIN = 'cb8a73d394ad5ac1887560516f8ca447db61ebcc5a8e4fbe4b14f8d4afd01e7d'
ARCHIVES = (
    ('hi3322-service', HS / 'protocol/bt/host/service/sle_service/diting-community/libsle_service.a',
     PINNED['libsle_service.a'][0], ('ssf_autorate_calculate.c.obj',
     'ssf_autorate_process.c.obj', 'ssf_autorate_config.c.obj', 'subprocess_iso.c.obj',
     'ssf_as_util.c.obj')),
    ('hi3372-live-tx', TX / 'liblivemic_service.a', LIVE_PIN,
     ('bs_autorate.c.obj', 'bs_rx_main_process.c.obj', 'bs_config.c.obj', 'bs_api_up.c.obj')),
    ('hi3372-live-rx', RX / 'liblivemic_service.a', LIVE_PIN, ()),
    ('hi3372-service-tx', TX / 'libsle_service.a', SERVICE_PIN, ('ssf_as_util.c.obj',)),
    ('hi3372-service-rx', RX / 'libsle_service.a', SERVICE_PIN, ()),
    ('ws63-controller', LIB, PIN,
     ('lm_gle_acb_srv_phy_update.c.obj', 'evt_task_gle_acb.c.obj', 'evt_task_gle_imb.c.obj')),
    ('ws63-host', HOST_LIB, HOST_PIN, ()),
)
SOURCES = {
    'hi3322-autorate.h': HS / 'protocol/bt/host/include/sle/sle_service/ssf_autorate.h',
    'hi3372-ux_bs_sle.c': HI / 'application/ux/solution/bg/sle/ux_bs_sle.c',
    'hi3372-audio_service.c': HI / 'application/ux/activity/audio_activity/audio_service.c',
    'hi3372-audio_service_table.c': HI / 'application/ux/activity/audio_activity/audio_service_table.c',
    'hi3372-ux_api_audio_setting.c': HI / 'application/ux/solution/audio/setting/ux_api_audio_setting.c',
    'hi3372-ux_bs_autorate.c': HI / 'application/ux/solution/bg/common/ux_bs_autorate.c',
    'hi3372-sync_struct.h': HI / 'drivers/drivers/driver/audio/source/include/sync_struct.h',
    'hi3372-target_config.py': HI / 'build/config/target_config/socmn2/config.py',
    'hi3372-bs_autorate.c.xml': TX / 'build_hso_cfg/hso_database/xml/base/bth/bs_autorate.c.xml',
    'ws63-connection.h': ROOT / 'src/include/middleware/services/bts/sle/sle_connection_manager.h',
}

HI3372_CONTROLLER = HI / 'interim_binary/socmn2/bt/standard-socmn2-bt-bmic/bt_signed.bin'
HI3372_CONTROLLER_PIN = '79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36'
HI3372_TOOLS = HI / ('tools/bin/compiler/bisheng_25_09_1/'
                       'BiSheng-llvm-15.0.4-riscv-x86-linux-25.09.1/bin')
ISA = '+m,+c,+b0p92,+xlinxma,+xlinxmb,+xlinxmc,+xlinxmd'


def image_segments(data, load_base=0x9020d000):
    """Pinned3372 container: 0x300 signed prefix, count/reserved, 20B records.

    Load addresses are image-space addresses, NOT file offsets. Conversion is
    specific to this version; validate bytes/decoder anchors after extraction.
    No signature authentication or generic signed-image parser is implied.
    """
    if len(data) < 0x308:
        raise ValueError('short Controller segment table')
    count, reserved = struct.unpack_from('<II', data, 0x300)
    if count != 11 or reserved or 0x308 + count * 20 > len(data):
        raise ValueError('unexpected Controller segment table')
    result = []
    for i in range(count):
        kind, start, end, load, sentinel = struct.unpack_from('<5I', data, 0x308 + i * 20)
        if kind not in (1, 2, 3) or end < start or sentinel != 0xffffffff:
            raise ValueError('invalid Controller segment entry')
        entry = dict(index=i, type=kind, start=start, end=end, load=load)
        if kind == 3:
            # This image-space base already includes the signed prefix.
            offset = load - load_base
            if offset < 0x308 + count * 20 or offset + end - start > len(data):
                raise ValueError('Controller load mapping outside image')
            entry['file_offset'] = offset
        result.append(entry)
    return result


def text_elf(data, address):
    """Minimal RV32LE executable section with the actual runtime VMA.

    No guessed symbols/function boundaries or inferred RISC-V attributes.
    Decoder extensions are passed explicitly and saved in the command record.
    """
    names = b'\0.text\0.shstrtab\0'
    strings = 52 + len(data)
    sections = (strings + len(names) + 3) & ~3
    header = struct.pack('<16sHHIIIIIHHHHHH', b'\x7fELF\x01\x01\x01' + b'\0'*9,
                         2, 243, 1, address, 0, sections, 1, 52, 0, 0, 40, 3, 2)
    return (header + data + names + b'\0'*(sections-strings-len(names)) + b'\0'*40 +
            struct.pack('<10I', 1, 1, 6, address, 52, len(data), 0, 0, 2, 0) +
            struct.pack('<10I', 7, 3, 0, 0, strings, len(names), 0, 0, 1, 0))


def section_bytes(text, name):
    """Read one exact objdump -s section, not disassembled data as code."""
    marker = 'Contents of section '+name+':\n'
    if text.count(marker) != 1:
        raise ValueError('unique table section required: '+name)
    body = text.split(marker, 1)[1].split('Contents of section ', 1)[0]
    data = bytearray()
    for line in body.splitlines():
        match = re.fullmatch(r' ([0-9a-f]+) ((?:[0-9a-f]{2,8} ?){1,4})  .*', line)
        if not match or int(match[1], 16) != len(data):
            raise ValueError('invalid/gapped section dump: '+name)
        data.extend(bytes.fromhex(match[2]))
    return bytes(data)


def schedule_tables(out):
    groups, members = {}, {}
    def group(label, b):
        if len(b) != 16: raise ValueError('group table size: '+label)
        g, t, interval, fg, ft = struct.unpack_from('<IIHBB', b)
        groups[label] = dict(raw_hex=b.hex(), sdu_interval_us=[g,t], group_raw=interval,
            host_unit_us=250, group_us=interval*250, flush_groups=[fg,ft])
    def member(label, b):
        if len(b) != 30: raise ValueError('member table size: '+label)
        v=struct.unpack_from('<15H', b)
        members[label] = dict(raw_hex=b.hex(), nse=v[1], max_sdu=list(v[2:4]),
            max_pdu=list(v[4:6]), frame_raw=list(v[6:8]), bandwidth_raw=list(v[8:10]),
            mcs_raw=list(v[10:12]), pilot_raw=list(v[12:14]), bn=list(b[28:30]))
    for role in ('music', 'tele'):
        for kind, f in (('group',group),('member_config',member)):
            symbol='g_sle_as_tws_'+role+'_'+kind+'_param'
            f('hi3322-'+role, section_bytes((out/('data.'+symbol+'.txt')).read_text(), '.data.'+symbol))
    s=(out/'hi3322-service-ssf_autorate_config.c.obj.sections').read_text()
    group('hi3322-adaptive', section_bytes(s,'.data.g_default_ssf_iso_group_param'))
    for level in range(5):
        member('hi3322-L'+str(level),section_bytes(s,'.data.g_default_ssf_iso_member_config_param_level_'+str(level)))
    s=(out/'hi3372-live-tx-bs_config.c.obj.sections').read_text()
    merged=section_bytes(s,'.data..L_MergedGlobals')
    group('hi3372-1v2',merged[0x2c:0x3c]);group('hi3372-1v8',merged[0x3c:0x4c])
    for level in ('0','1','2','3','4','1v4','1v8'):
        member('hi3372-'+level,section_bytes(s,'.data.g_default_iso_member_config_param_level_'+level))
    return dict(scope='static initial templates; raw enums, not installed/accepted labels',
                groups=groups,members=members)


def schedule_reference(out):
    """Persist both Controller schedule frontiers and static table sources.

    Reuse retained objects/records, but recheck the archives and retained output
    hashes. The result is provenance/decoder coverage, never a semantic/RF PASS.
    """
    out.mkdir(parents=True, exist_ok=False)
    report = dict(scope='static schedule evidence; not WS63 ABI or hardware acceptance',
                  repository=repository_state(), inputs={}, outputs={}, commands=[], errors=[])

    def read(path):
        data = path.read_bytes(); report['inputs'][str(path)] = sha(data); return data

    def save(name, data):
        (out/name).write_bytes(data); report['outputs'][name] = sha(data)

    def run(command, name):
        report['commands'].append(list(map(str, command)))
        save(name, subprocess.check_output(command))

    try:
        save('tool-audit_radio_reference.py', read(Path(__file__).resolve()))
        manifest = json.loads(read(DEFAULT_REFERENCE/'manifest.json'))
        for name, (expected, _) in PINNED.items():
            if sha(read(Path(manifest[name]['source']))) != expected or manifest[name]['sha256'] != expected:
                raise ValueError('reference archive changed: ' + name)
        prior = ROOT/'artifacts/ws63-audio/radio-reference-20261102-r2'
        record = json.loads(read(prior/'result.json'))
        if record['passed'] is not True or record['errors']:
            raise ValueError('prior reference audit failed')
        for path, digest in record['inputs'].items():
            if path.endswith('.a') and sha(read(Path(path))) != digest:
                raise ValueError('prior archive changed: ' + path)
        for name in ('hi3322-service-ssf_autorate_config.c.obj.sections',
                     'hi3372-live-tx-bs_config.c.obj.sections', 'hi3372-live-tx-bs_config.c.obj.asm'):
            data = read(prior/name)
            if sha(data) != record['outputs'][name]:
                raise ValueError('retained table/assembly changed: ' + name)
            save(name, data)
        for name in ('data.g_sle_as_tws_music_group_param.txt', 'data.g_sle_as_tws_tele_group_param.txt',
                     'data.g_sle_as_tws_music_member_config_param.txt',
                     'data.g_sle_as_tws_tele_member_config_param.txt',
                     'libbth_gle/gle_set_iso_group_param_v1.asm',
                     'libbth_gle/gle_aa_ios_set_group_param_v1.asm'):
            save(name.replace('/', '-'), read(DEFAULT_REFERENCE/name))
        images = (('hi3322', HS/'tools/pkg/bin/3322/bt_signed.bin', CONTROLLER_SHA, DEFAULT_TOOLS,
                   0x34f8, 0x4a98, 0x6bc00,
                   ((0x4e2b0, 0x4e6f4), (0x4e6f4, 0x4e9c0),
                    (0x215da,0x21826),(0x22322,0x22430))),
                  ('hi3372', HI3372_CONTROLLER, HI3372_CONTROLLER_PIN, HI3372_TOOLS,
                   0x7540, 0x24000, 0x7da10,
                   ((0x52500, 0x528f0), (0x528f0, 0x52bc0),
                    (0x3ba78,0x3bc80),(0x3c3f8,0x3c4fc))))
        report['images'] = {}
        for label, path, expected, tools, offset, start, end, spans in images:
            data = read(path)
            if sha(data) != expected:
                raise ValueError(label + ': image version mismatch')
            if label == 'hi3372':
                entries = image_segments(data)
                matching = [s for s in entries if s['start'] == start and s['end'] == end]
                if len(matching) != 1 or matching[0].get('file_offset') != offset:
                    raise ValueError('3372 main segment differs from reviewed table')
                save('hi3372-segments.json', (json.dumps(entries, indent=2)+'\n').encode())
            else:
                retained = read(CONTROLLER_REFERENCE/'hs_fbb_bt_segment_7.bin')
                if data[offset:offset+end-start] != retained:
                    raise ValueError('3322 retained main segment mismatch')
            segment = data[offset:offset+end-start]
            save(label+'-controller.bin', segment)
            elf = out/(label+'-controller.elf'); save(elf.name, text_elf(segment, start))
            read(tools/'llvm-objdump')
            run([tools/'llvm-objdump', '-h', elf], label+'-sections.txt')
            for begin, stop in spans:
                run([tools/'llvm-objdump', '-d', '--mattr='+ISA,
                     '--start-address='+hex(begin), '--stop-address='+hex(stop), elf],
                    label+'-'+hex(begin)+'.asm')
            report['images'][label] = dict(path=str(path), sha256=expected,
                file_offset=offset, start=start, end=end, segment_sha256=sha(segment))
        anchors = {'hi3322': {0x4e324:'lh a0, 10(a0)',0x4e328:'slli a1, a0, 1',
            0x4e32c:'sh a1, 68(s2)',0x4e3ae:'c.push',0x4e3c0:'addi a0, a0, 125',
            0x4e3da:'addi a0, a0, 125',0x4e4bc:'jal ra, 0xc16b6',
            0x4e4e6:'jal ra, 0x4e3ae',0x4e510:'jal zero, 0x4e4d2',
            0x215da:'c.push',0x215ec:'beqi a4, 5',0x215f0:'bnei a4, 2',
            0x216f8:'c.popret',0x216fa:'c.push',0x217bc:'add a3, a2, a4',
            0x217c0:'sh a3, 4(s1)',0x217ce:'sub a0, a0, a4',
            0x217d8:'jal ra, 0x215da',0x22322:'c.push',0x22372:'sub a1, a1, a5',
            0x22374:'srli a1, a1, 2',0x22376:'sh a1, 4(s1)',0x2242e:'c.popret'},
            'hi3372':{0x52598:'lh a0, 10(s1)',0x525a8:'slli a2, a0, 1',
            0x525b8:'sh a2, 68(s0)',0x52602:'c.push',0x52612:'addi a0, a0, 125',
            0x5262c:'addi a0, a0, 125',0x526f6:'jal ra, 0xaede0',
            0x52ab6:'lhu a2, 10(s5)',0x52aba:'slli a2, a2, 1',0x52abc:'sw a2, 72(a1)',
            0x3ba78:'c.push',0x3ba86:'beqi a1, 5',0x3ba8a:'bnei a1, 2',
            0x3bb5a:'c.popret',0x3bb70:'c.push',0x3bc1e:'add a3, a2, a4',
            0x3bc26:'sh a3, 4(s0)',0x3bc34:'sub a0, a0, a4',
            0x3bc3a:'jal ra, 0x3ba78',0x3c3f8:'c.push',0x3c448:'sub a0, a0, a5',
            0x3c44a:'srli a0, a0, 2',0x3c44c:'sh a0, 4(s0)',0x3c4fa:'c.popret'}}
        report['instruction_anchors']={}
        for label, expected in anchors.items():
            decoded={}
            for path in out.glob(label+'-0x*.asm'):
                for line in path.read_text().splitlines():
                    m=re.match(r'\s*([0-9a-f]+):\s+(?:(?:[0-9a-f]{2})\s+)+(.+)',line)
                    if m: decoded[int(m[1],16)]=' '.join(m[2].split())
            for a, instruction in expected.items():
                if not decoded.get(a,'').startswith(instruction):
                    raise ValueError(f'{label} decoder/VMA anchor mismatch at {a:#x}: {decoded.get(a)}')
            report['instruction_anchors'][label]={hex(a):decoded[a] for a in expected}
        report['sync_envelope_reference']=dict(version=1,
            scope='Pinned instructions/parameter flow only, not WS63 ABI, wire-mode identification or RF proof',
            hi3322=dict(header_function=[0x215da,0x216fa],caller=[0x216fa,0x21826],
                descriptor_function=[0x22322,0x22430],configured_h_byte=0x79b60),
            hi3372=dict(header_function=[0x3ba78,0x3bb5c],helper=[0x3bb5c,0x3bb70],
                caller=[0x3bb70,0x3bc80],descriptor_function=[0x3c3f8,0x3c4fc],configured_h_byte=0x10c01),
            h2_h5_mode_mapping_proven=False,hardware_validation=False,full_acceptance=False)
        save('static-tables.json',(json.dumps(schedule_tables(out),indent=2)+'\n').encode())
        save('hi3372-bt_rom.sym', read(HI/'build/config/target_config/socmn2/bt_rom.sym'))
        standards = ROOT.parent.parent/'opensparklink/sparklink-standards/10_接入层'
        matches = [p for p in standards.glob('T-XS-10003-2025_V1.1.0_*.pdf') if '历史' not in p.name]
        if len(matches) != 1:
            raise ValueError('unique DLI standard required')
        read(matches[0]); read(Path(shutil.which('pdftotext')))
        run(['pdftotext', '-layout', matches[0], '-'], 'T-XS-10003-2025.txt')
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        report['errors'].append(str(error))
    report['passed'] = not report['errors']
    (out/'result.json').write_text(json.dumps(report, indent=2)+'\n')
    return report
for name in ('lm_gle_iog_autorate', 'lm_gle_img_autorate', 'lm_gle_imb_autorate',
             'evt_task_gle_imb_autorate', 'evt_task_gle_iob'):
    SOURCES['hi3322-' + name + '.c.xml'] = HS / (
        'interim_binary/3322/bt/build_hso_cfg/hso_database/xml/base/bt_core/' + name + '.c.xml')
for name in ('README.md', 'manifest.json', 'PCM_FINDINGS.md'):
    SOURCES['prior-' + name] = DEFAULT_REFERENCE / name
for name in ('core/audio_iob_airtime.c', 'core/audio_iob_plan.c',
             'platform/ws63_native_iob_start.c'):
    SOURCES['ws63-' + Path(name).name] = ROOT / 'src/application/ws63/ws63_audio' / name


def collect(out):
    out.mkdir(parents=True, exist_ok=False)
    report = {'scope': 'static provenance only; no semantic/build/hardware acceptance',
              'repository': repository_state(), 'inputs': {}, 'outputs': {},
              'archives': {}, 'commands': [], 'errors': []}

    def save(name, data):
        (out / name).write_bytes(data)
        report['outputs'][name] = sha(data)

    def command(*args):
        report['commands'].append(list(map(str, args)))
        return subprocess.check_output(args)

    try:
        for tool in ('llvm-ar', 'llvm-nm', 'llvm-objdump'):
            path = DEFAULT_TOOLS / tool
            report['inputs'][str(path)] = sha(path.read_bytes())
        for tool in ('ar', 'nm', 'objdump'):
            path = TOOL / ('riscv32-linux-musl-' + tool)
            report['inputs'][str(path)] = sha(path.read_bytes())
        # Save the local driver and shared helpers, not an inferred clean commit.
        for name in ('audit_radio_reference.py', 'audit_hi3322_reference.py',
                     'prepare_overlay.py', 'provenance.py'):
            save('tool-' + name, (Path(__file__).parent / name).read_bytes())
        for label, path, expected, members in ARCHIVES:
            digest = sha(path.read_bytes())
            if digest != expected:
                raise ValueError(f'{label}: archive SHA-256 changed; re-review version')
            report['inputs'][str(path)] = digest
            report['archives'][label] = {'path': str(path), 'sha256': digest, 'members': list(members)}
            if not members:
                continue
            def binary(tool):
                # The WS63 ISA extensions differ: its own toolchain decodes
                # instructions that the Hi3322 LLVM marks <unknown>.
                return (TOOL / ('riscv32-linux-musl-' + tool) if label.startswith('ws63-')
                        else DEFAULT_TOOLS / ('llvm-' + tool))
            save(label + '.symbols', command(binary('nm'), '-A', path))
            for member in members:
                data = command(binary('ar'), 'p', path, member)
                if not data:
                    raise ValueError(f'{label}: empty member {member}')
                if label == 'hi3322-service':
                    retained = DEFAULT_REFERENCE / 'libsle_service/objects' / member
                    if retained.read_bytes() != data:
                        raise ValueError(f'retained member mismatch: {member}')
                    report['inputs'][str(retained)] = sha(data)
                name = label + '-' + member
                save(name, data)
                save(name + '.asm', command(binary('objdump'), '-dr', out / name))
                save(name + '.relocations', command(binary('objdump'), '-r', out / name))
                save(name + '.sections', command(binary('objdump'), '-t', '-s', out / name))
        for name, path in SOURCES.items():
            data = path.read_bytes()
            report['inputs'][str(path)] = sha(data)
            save(name, data)
        standards = ROOT.parent.parent / 'opensparklink/sparklink-standards'
        pdf_tool = shutil.which('pdftotext')
        if not pdf_tool:
            raise ValueError('pdftotext required for local standard text evidence')
        report['inputs'][pdf_tool] = sha(Path(pdf_tool).read_bytes())
        for prefix in ('T-XS-10002-2025_V2.2.0_', 'T-XS-30003-2025_V1.1.0_'):
            matches = sorted(standards.rglob(prefix + '*.pdf'))
            if len(matches) != 1:
                raise ValueError(f'unique standard required: {prefix}')
            path = matches[0]
            report['inputs'][str(path)] = sha(path.read_bytes())
            save(prefix + '.txt', command(pdf_tool, '-layout', path, '-'))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        report['errors'].append(str(error))
    report['passed'] = not report['errors']
    (out / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', help='new artifacts/ws63-audio directory')
    parser.add_argument('--schedule', action='store_true', help='reproduce pinned3322/3372 schedule evidence; read-only')
    args = parser.parse_args()
    if Path(args.name).name != args.name or args.name in ('.', '..'):
        parser.error('fresh single directory name required')
    out = ROOT / 'artifacts/ws63-audio' / args.name
    report = schedule_reference(out) if args.schedule else collect(out)
    print(json.dumps({'passed': report['passed'], 'errors': report['errors'],
                      'result': str(out / 'result.json')}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
