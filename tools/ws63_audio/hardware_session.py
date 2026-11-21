"""Exclusive two-board UART command collection; does not flash or reset."""
import json
from pathlib import Path
import re
import sys
import time
import serial

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools/iso_probe'))
from devices import load_devices


class Session:
    def __init__(self, out, *, coupler_rf=False):
        self.out = out
        if type(coupler_rf) is not bool:raise ValueError('explicit coupler scope required')
        if coupler_rf:
            from coupler_rf import mapping
            self.mapping = mapping(out)
        else:self.mapping = load_devices(out)
        self.ports, self.logs, self.data = {}, {}, {}
        self.timeline = []
        self.started = time.monotonic()

    def __enter__(self):
        try:
            for sn, device in self.mapping.items():
                self.ports[sn] = serial.Serial(device['uart'], 115200, timeout=0, exclusive=True)
                self.logs[sn] = (self.out / f'{sn}.uart.bin').open('xb')
                self.data[sn] = bytearray()
            self.collect(0.3)
            return self
        except BaseException:
            self.close()
            raise

    def collect(self, seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            for sn, port in self.ports.items():
                chunk = port.read(16384)
                if chunk:
                    self.logs[sn].write(chunk); self.logs[sn].flush()
                    self.data[sn].extend(chunk)
                    tail = self.data[sn][-max(len(chunk) + 128, 256):]
                    if b'Load access fault' in tail or b'APP|exception:' in tail:
                        # Finish collecting the exception's register dump before
                        # closing UART; do not issue another device command.
                        drain = time.monotonic() + 3
                        while time.monotonic() < drain:
                            for other, other_port in self.ports.items():
                                rest = other_port.read(16384)
                                if rest:
                                    self.logs[other].write(rest); self.logs[other].flush()
                                    self.data[other].extend(rest)
                            time.sleep(0.01)
                        raise RuntimeError(f'Board fault on {sn}; no host reset requested')
            time.sleep(0.01)

    def send(self, sn, command):
        offset = len(self.data[sn])
        self.timeline.append({'seconds': time.monotonic() - self.started,
                              'serial': sn, 'command': command, 'offset': offset})
        self.ports[sn].write(f'AT+{command}\r\n'.encode()); self.ports[sn].flush()
        return offset

    def done(self, sn, command_id, offset, timeout=30):
        until = time.monotonic() + timeout
        marker = f'[ISO] COMMAND {command_id} DONE'.encode()
        while marker not in self.data[sn][offset:]:
            if time.monotonic() >= until: raise RuntimeError(f'{sn} command {command_id} timeout')
            self.collect(0.1)
        # Firmware clears its one-command mailbox after printing DONE.
        self.collect(0.2)
        return bytes(self.data[sn][offset:])

    def command(self, sn, command, command_id, timeout=30):
        return self.done(sn, command_id, self.send(sn, command), timeout)

    def at_command(self, sn, command, timeout=10):
        """SDK AT result is request acceptance, not asynchronous completion."""
        offset = self.send(sn, command)
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            self.collect(0.1)
            raw = bytes(self.data[sn][offset:])
            if re.search(rb'(?:^|[\r\n])(?:ERROR|\+CME ERROR[^\r\n]*)(?:[\r\n]|$)', raw):
                raise RuntimeError(f'{sn}: AT+{command} rejected')
            if re.search(rb'(?:^|[\r\n])OK[\r\n]', raw):
                return raw
        raise RuntimeError(f'{sn}: AT+{command} result timeout')

    def close(self):
        for port in self.ports.values(): port.close()
        for log in self.logs.values(): log.close()
        (self.out / 'timeline.json').write_text(json.dumps(self.timeline, indent=2) + '\n')

    def __exit__(self, *args): self.close()
