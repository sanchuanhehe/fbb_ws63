#!/usr/bin/env python3
"""Execute current control codec against the pinned, actual pre-optimization C.

Only generated artifacts contain the old implementation. No device operations,
Controller fixtures, timing claims, or second maintained codec implementation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

BASELINE = '45b810103610989495a0b953daa156143637eea9'
CODEC = 'src/application/ws63/ws63_audio/core/audio_iob_wire.c'
BASELINE_SHA = '3cfb493fa3ba758bbeb15307906c02a55c16fb3cd8eab85bf6ecc16154cb8d31'
TEST = 'src/application/ws63/ws63_audio/tests/test_wire_codec_equivalence.c'

# Export metadata from the baseline's private tables in its own translation
# unit. This describes traversal/counts only; the oracle executes its original
# fields(), transfer() and all five public functions unchanged.
METADATA = r'''
unsigned legacy_codec_field(unsigned index,size_t *position,unsigned *width,uint32_t *maximum)
{
    const field *tables[]={ids,instant,timing,slot,tag,tail,update_tag,offset,terminate};
    const size_t counts[]={sizeof(ids)/sizeof(field),sizeof(instant)/sizeof(field),
        sizeof(timing)/sizeof(field),sizeof(slot)/sizeof(field),sizeof(tag)/sizeof(field),
        sizeof(tail)/sizeof(field),sizeof(update_tag)/sizeof(field),sizeof(offset)/sizeof(field),
        sizeof(terminate)/sizeof(field)};
    for(size_t n=0;n<sizeof(counts)/sizeof(counts[0]);n++) {
        if(index<counts[n]) {
            *position=tables[n][index].offset;*width=tables[n][index].bits;
            *maximum=tables[n][index].max;return 1;
        }
        index-=(unsigned)counts[n];
    }
    return 0;
}
static void legacy_codec_count(const field *table,size_t count,unsigned mode,
    unsigned *bit,unsigned *steps)
{
    for(size_t n=0;n<count;n++) {
        *steps+=mode?((*bit%8u+table[n].bits+7u)/8u):table[n].bits;
        *bit+=table[n].bits;
    }
}
unsigned legacy_codec_steps(uint16_t op,unsigned byte_mode)
{
    unsigned bit=0,steps=0;
#define COUNT(a) legacy_codec_count(a,sizeof(a)/sizeof(field),byte_mode,&bit,&steps)
    if(op==AUDIO_IOB_TERMINATE) {COUNT(terminate);}
    else if(op==AUDIO_IOB_UPDATE_REQ || op==AUDIO_IOB_UPDATE_IND) {
        COUNT(update_tag);COUNT(ids);
        if(op==AUDIO_IOB_UPDATE_IND) {COUNT(instant);COUNT(offset);}
    } else {
        COUNT(ids);if(op==AUDIO_IOB_ESTABLISH) {COUNT(instant);}
        COUNT(timing);if(op==AUDIO_IOB_ESTABLISH) {COUNT(slot);}else {COUNT(tag);}
        COUNT(tail);
    }
#undef COUNT
    return steps;
}
'''


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='new artifact directory; never overwritten')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    original = subprocess.check_output(['git', 'show', f'{BASELINE}:{CODEC}'], cwd=root)
    if digest(original) != BASELINE_SHA:
        raise ValueError('pinned original codec identity mismatch')
    names = re.findall(r'^(?:size_t|audio_result) (audio_iob_\w+)\(', original.decode(), re.M)
    if len(names) != 5 or len(set(names)) != 5:
        raise ValueError('original public interface changed')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    legacy = '\n'.join(f'#define {name} legacy_{name}' for name in names)
    (output/'baseline-original.c').write_bytes(original)
    (output/'baseline-namespaced.c').write_text(legacy+'\n'+original.decode()+METADATA)
    (output/'candidate.c').write_bytes((root/CODEC).read_bytes())
    (output/'test.c').write_bytes((root/TEST).read_bytes())
    (output/'driver.py').write_bytes(Path(__file__).read_bytes())
    component = root/'src/application/ws63/ws63_audio'
    for header in ('core/audio_iob_wire.h', 'include/ws63_audio.h'):
        (output/Path(header).name).write_bytes((component/header).read_bytes())
    command = ['/usr/bin/clang', '-std=c11', '-O2', '-g', '-Wall', '-Wextra', '-Werror',
               '-Wconversion', '-Wshadow', '-UNDEBUG', '-fsanitize=address,undefined',
               '-fno-omit-frame-pointer', '-I'+str(output),
               str(output/'candidate.c'), str(output/'baseline-namespaced.c'),
               str(output/'test.c'), '-o', str(output/'codec-equivalence')]
    state = dict(version=1, baseline_commit=BASELINE, baseline_sha256=BASELINE_SHA,
                 source_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root,
                                                      text=True).strip(),
                 worktree_status=subprocess.check_output(['git', 'status', '--short'], cwd=root,
                                                         text=True),
                 compiler_version=subprocess.check_output(['/usr/bin/clang', '--version'], text=True),
                 inputs={name: digest((output/name).read_bytes()) for name in
                         ('baseline-original.c', 'baseline-namespaced.c', 'candidate.c', 'test.c',
                          'driver.py', 'audio_iob_wire.h', 'ws63_audio.h')},
                 limitations=['host actual C only; no Controller or radio',
                              'iteration counts are not wall time or a WCET bound',
                              'no new supported mode, hardware result, or standard certification'],
                 SDK_builds=0, hardware_rounds=0, devices_modified=False, processes=[])

    def save():
        (output/'result.json').write_text(json.dumps(state, indent=2)+'\n')

    def execute(label, cmd):
        record = dict(label=label, command=cmd, terminal=False, start_ns=time.time_ns())
        state['processes'].append(record)
        with (output/f'{label}.stdout').open('xb') as stdout, (output/f'{label}.stderr').open('xb') as stderr:
            process = subprocess.Popen(cmd, cwd=root, stdout=stdout, stderr=stderr)
            record['pid'] = process.pid
            save()
            status = process.wait()  # No timeout, killing, or automatic retry.
        record.update(terminal=True, status=status, end_ns=time.time_ns())
        save()
        if status:
            raise RuntimeError(f'{label} failed ({status}); original logs retained in {output}')

    save()
    execute('compile', command)
    state['binary_sha256'] = digest((output/'codec-equivalence').read_bytes())
    execute('run', [str(output/'codec-equivalence')])
    state['comparison'] = json.loads((output/'run.stdout').read_text())
    state['passed'] = True
    save()
    print(json.dumps(state['comparison'], sort_keys=True))


if __name__ == '__main__':
    main()
