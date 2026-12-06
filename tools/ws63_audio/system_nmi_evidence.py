"""Decode WS63 system-NMI evidence without using the SDK reboot label as a cause."""

import argparse
import hashlib
import json
import re
from pathlib import Path


_HW = re.compile(rb'^APP\|AUDIO_NMI_HW version=1 entry=([12]) raw=0x([0-9a-f]+) masked=0x([0-9a-f]+) '
                 rb'enabled=0x([0-9a-f]+) rtc=(\d+)\r?$', re.M)
_PROGRESS = re.compile(rb'^APP\|AUDIO_NMI_PROGRESS version=1 idle_count=(\d+) idle_rtc=(\d+) '
                       rb'host_enter=(\d+) enter_rtc=(\d+) host_exit=(\d+) exit_rtc=(\d+)\r?$', re.M)
_NMI = re.compile(rb'^APP\|exception:8000000c\r?$', re.M)
_SOURCES = {
    0x02: 'chip_watchdog',
    0x04: 'xip_controller',
    0x08: 'xip_cache',
    0x10: 'mdma',
    0x20: 'smdma',
}


def observation(raw):
    """One record pair before its matching NMI in a saved UART byte window."""
    hardware, progress, nmi = (list(pattern.finditer(raw)) for pattern in (_HW, _PROGRESS, _NMI))
    result = dict(scope='one UART window; raw APPS NMI registers and local RTC ticks',
                  status='not_observed', nmi_count=len(nmi), source=None, full_acceptance=False)
    if not hardware and not progress and b'APP|AUDIO_NMI_' not in raw:
        if nmi:
            result['status'] = 'raw_evidence_missing'
        return result
    if (len(hardware) != 1 or len(progress) != 1 or len(nmi) != 1
            or raw.count(b'APP|AUDIO_NMI_') != 2):
        return dict(result, status='malformed_or_ambiguous')
    hw, pr, fault = hardware[0], progress[0], nmi[0]
    if raw[hw.end():pr.start()] != b'\n' or raw[pr.end():fault.start()] != b'\n':
        return dict(result, status='malformed_or_ambiguous')
    entry = 'board_hook' if hw[1] == b'1' else 'fatal_handler'
    pending, masked, enabled = (int(value, 16) for value in hw.groups()[1:4])
    rtc = int(hw[5])
    idle, idle_at, entered, enter_at, exited, exit_at = (int(value) for value in pr.groups())
    if (max(pending, masked, enabled) >= 2**16
            or max(rtc, idle, idle_at, entered, enter_at, exited, exit_at) >= 2**32):
        return dict(result, status='malformed_or_ambiguous')

    def age(count, at):
        delta = (rtc - at) % 2**32
        return delta if count and delta < 2**31 else None

    # Three separate hardware reads can differ. A single known, enabled
    # masked source must also be present in raw before assigning an identity.
    if masked in _SOURCES and (pending & enabled & masked) == masked:
        result['source'] = _SOURCES[masked]
    return dict(result, status='observed', entry=entry, registers=dict(raw=pending, masked=masked, enabled=enabled),
                rtc=rtc, idle_feed_count=idle, host_enter_count=entered, host_exit_count=exited,
                idle_feed_age_ticks=age(idle, idle_at), host_enter_age_ticks=age(entered, enter_at),
                host_exit_age_ticks=age(exited, exit_at))


def linked(assembly, symbols):
    """Verify the three instrumented owners in the actual signed build's ELF."""
    from compiled_evidence import Functions

    functions = Functions(assembly, symbols)
    direct = {'jal', 'jal16', 'call', 'tail', 'j', 'j16'}

    def bounds(caller, *callees):
        body = functions.code(caller)
        positions = []
        for callee in callees:
            entries = [i for i, (_, op, arg) in enumerate(body)
                       if op in direct and arg.endswith(f'<{callee}>')]
            if len(entries) != 1:
                raise ValueError(f'expected one instruction from {caller} to {callee}')
            positions.append(entries[0])
        if positions != sorted(positions):
            raise ValueError(f'unexpected linked order in {caller}')
        return [body[i][0] for i in positions], body[positions[0]+1:positions[-1]]

    board, _ = bounds('LOS_NMIHandler', 'ws63_audio_nmi_capture',
                      'OsDbgTskInfoGet', 'OsExcStackInfo', 'do_hard_fault_handler')
    idle, idle_gate = bounds('idle_task_process', 'uapi_watchdog_kick', 'ws63_audio_nmi_idle_kicked')
    host, host_body = bounds('execute', 'ws63_audio_nmi_host_enter', 'ws63_audio_nmi_host_exit')
    if not any(op == 'bnez' and arg.startswith('a0,') for _, op, arg in idle_gate):
        raise ValueError('idle witness must follow the kick result check')
    if sum(op == 'jalr' for _, op, _ in host_body) != 1:
        raise ValueError('unexpected Host callback between witness calls')
    exception = functions.code('do_hard_fault_handler')
    first_print = next(i for i, (_, op, arg) in enumerate(exception)
                       if op in direct and arg.endswith('<print_str>'))
    if not any(op in direct and arg.endswith('<ws63_audio_nmi_report>') for _, op, arg in exception[:first_print]):
        raise ValueError('NMI report must precede original fatal output')
    return dict(pass_=True, board_instruction_addresses=board, idle_instruction_addresses=idle,
                host_instruction_addresses=host, scope='direct linked owner boundaries only')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('uart', type=Path)
    args = parser.parse_args()
    raw = args.uart.read_bytes()
    result = observation(raw)
    result['uart_sha256'] = hashlib.sha256(raw).hexdigest()
    print(json.dumps(result, indent=2))
    return 0 if result['status'] in ('observed', 'not_observed') else 1


if __name__ == '__main__':
    raise SystemExit(main())
