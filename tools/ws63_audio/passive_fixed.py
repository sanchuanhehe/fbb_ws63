"""Opt-in, manual/manual E310 ADC windows using the existing receiver owner.

No CLI, login, trigger, independent read or change to passive_rx2's old profiles.
"""
from pathlib import Path
import re

import passive_rx2 as rf


def fixed_dual_profile(rx1_gain_db, rx2_gain_db):
    # Keep the qualified coupler reference and the original four-key IQ plan.
    if (type(rx1_gain_db) is not int or not -3 <= rx1_gain_db <= 71 or
            type(rx2_gain_db) is not int or rx2_gain_db != 0):
        raise ValueError('integer RX1 gain in the OEM range and pinned RX2 zero required')
    return dict(rf.DUAL_PROFILE, version=2, rx1_gain_mode='manual',
                rx1_gain_db=rx1_gain_db, rx2_gain_db=rx2_gain_db)


def fixed_layout(text, phy, adc, *, serial, gains):
    """Read the unmodified inventory. gains=None denotes both restored AGCs."""
    def one(pattern, data):
        matches = re.findall(pattern, data, re.M)
        if len(matches) != 1:
            raise ValueError('missing or ambiguous fixed IIO field: '+pattern)
        return matches[0]

    def device(path, name):
        line = '\t'+Path(path).name+': '+name
        one('^'+re.escape(line)+r'(?: \(buffer capable\))?$', text)
        return re.split(r'^\t[^\t ]', text.split(line, 1)[1], maxsplit=1, flags=re.M)[0]

    def attr(block, key):
        return one(r'^\s*attr +\d+: '+key+r' value: (.+)$', block)

    if (one(r'^\s*hw_serial: (\S+)$', text) != serial or
            one(r'^\s*hw_model: (.+)$', text) != 'Analog Devices ANTSDR Rev.C (Z7020-AD9361)'):
        raise ValueError('unexpected receiver identity')
    if gains is not None:
        fixed_dual_profile(*gains)
    hz, bw = (30720000, 18000000) if gains is None else (16000000, 10000000)
    mode = 'slow_attack' if gains is None else 'manual'
    source = device(phy, 'ad9361-phy')
    rows = []
    for i in range(2):
        line = one(r'^\t{3}voltage'+str(i)+r': +\(input\)$', source)
        block = re.split(r'^\t{3}[\w-]+: +\(|^\t{2}\S', source.split(line, 1)[1], maxsplit=1, flags=re.M)[0]
        value = attr(block,'hardwaregain')
        if (not re.fullmatch(r'-?\d+(?:\.\d+)? dB', value) or
                attr(block,'hardwaregain_available') != '[-3 1 71]' or
                not {'manual','slow_attack'}.issubset(attr(block,'gain_control_mode_available').split())):
            raise ValueError('unqualified RX gain readback or capability')
        row = dict(port=attr(block,'rf_port_select'), mode=attr(block,'gain_control_mode'),
                   gain_db=float(value.split()[0]), hz=int(attr(block,'sampling_frequency')),
                   bandwidth=int(attr(block,'rf_bandwidth')))
        if (row['port'] != 'B_BALANCED' or row['mode'] != mode or
                row['hz'] != hz or row['bandwidth'] != bw or not -3 <= row['gain_db'] <= 71 or
                (gains is not None and row['gain_db'] != gains[i])):
            raise ValueError(f'RX{i+1} readback differs from fixed or idle profile')
        rows.append(row)
    # The original parser intentionally requires RX1 slow_attack. Check the
    # ADC independently here so its manual-mode input need never be rewritten.
    capture = device(adc, 'cf-ad9361-lpc')
    scans = re.findall(r'^\s*voltage(\d+): +\(input, index: (\d+), format: ([^)]+)\)$', capture, re.M)
    rates = [int(attr(part,'sampling_frequency')) for part in
             re.split(r'^\t{3}voltage\d+: +\(input,', capture, flags=re.M)[1:]]
    if (one(r'^\s*(\d+) channels found:$', capture) != '4' or
            attr(capture,'sync_start_enable') != 'disarm' or attr(capture,'length_align_bytes') != '8' or
            sorted(scans) != [(str(i),str(i),'le:S12/16>>0') for i in range(4)] or rates != [hz]*4):
        raise ValueError('unexpected shared ADC scan order, format or clock')
    layout = dict(inputs=rows, columns=[0,1,2,3], bytes_per_scan=8, adc_rates=rates,
                  format='le:S12/16>>0', components=['rx1_i','rx1_q','rx2_i','rx2_q'])
    if gains is None and rf.dual_inventory(text, phy, adc) != layout:
        raise ValueError('inconsistent idle profile')
    return layout


class FixedDualReceiver(rf.Receiver):
    """Serial-bound, single-window receiver. The caller retains the original lease."""

    def __init__(self, remote, reference, output, boot_id, *, serial, rx1_gain_db, rx2_gain_db, dual=True):
        if dual is not True or not isinstance(serial,str) or not re.fullmatch(r'[0-9a-f]{16}', serial):
            raise ValueError('explicit dual receiver and OEM serial required')
        profile = fixed_dual_profile(rx1_gain_db, rx2_gain_db)
        super().__init__(remote, reference, output, boot_id, dual=True)
        self.gains = (rx1_gain_db,rx2_gain_db)
        self.serial = serial
        self.state.update(version=3, serial=serial, dual_profile=profile)
        self._restoring = False

    def read_dual(self, stage):
        if stage not in ('inventory_dual','configured_dual','armed_dual','after_dual','restored_dual'):
            raise ValueError('unexpected dual inventory stage')
        info = self.remote.text('iio_info')
        (self.out/f'iio-{stage}.txt').write_text(info+'\n')
        gains = None if stage in ('inventory_dual','restored_dual') else self.gains
        layout = fixed_layout(info, self.phy, self.adc, serial=self.serial, gains=gains)
        self.state[stage] = layout
        self.save()
        return layout

    def inspect(self, iq):
        super().inspect(iq)
        expected = dict(zip(rf.ATTRS, ('30720000','18000000','2400000000','slow_attack',None,'0','fdd')))
        if (self.state['scan_before'] != ['0']*4 or self.state['buffer_length_before'] != '4096' or
                any(self.state['before'][k] != v for k,v in expected.items() if v is not None)):
            raise RuntimeError('unexpected preflight idle state')

    def write_attr(self, key, value):
        # Pair the two mode switches at the original owner's RX2 step, after
        # TX LO shutdown on entry. Every RX1 write gets the same idle/boot guard.
        if key == 'in_voltage1_gain_control_mode':
            if value != ('slow_attack' if self._restoring else 'manual'):
                raise RuntimeError('unexpected gain transition')
            self.remote.run(self.idle_guard()+f'printf %s {value} > {self.phy}/in_voltage0_gain_control_mode')
            if not self._restoring:
                self.remote.run(self.idle_guard()+f'printf %s {self.gains[0]} > {self.phy}/in_voltage0_hardwaregain')
        super().write_attr(key, value)

    def read_attrs(self):
        # The base restore reads attributes *before* it publishes restored=True.
        # Validate both ports and both AGCs here, also after a partial configure.
        values = super().read_attrs()
        if self._restoring:
            self.state['after'] = values
            self.read_dual('restored_dual')
            self.quiet()
            if (self.scan_mask() != self.state['scan_before'] or
                    self.buffer_length() != self.state['buffer_length_before']):
                raise RuntimeError('dual scan state not restored')
        return values

    def restore(self):
        self._restoring = True
        try:
            super().restore()
        finally:
            self._restoring = False
