"""Flash process lifecycle fixtures only; never open a UART or reset hardware."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import serial_flash as f


class FlashWait(unittest.TestCase):
    def exercise(self, interrupt=False, missing_assertion=False):
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp);root=base/'repo';root.mkdir();build=root/'build';build.mkdir()
            for name in ('ws63-audio-app.fwpkg','ws63-audio-sign.bin'):(build/name).write_bytes(b'fixture')
            hs=base/'hs-openocd/output/openocd-linux-x64';hs.mkdir(parents=True)
            flasher=root/'flasher';flasher.write_text('fixture');flasher.chmod(0o700)
            (hs/'openocd').write_text('fixture');(hs/'openocd').chmod(0o700)
            uart=root/'uart';uart.write_bytes(b'')
            out=root/'receipt';processes=[];events=[]
            class Process:
                def __init__(self,command,stdout,**kwargs):
                    self.pid=100+len(processes);self.returncode=0;self.kind='reset' if not processes else 'flash'
                    self.command=command;processes.append(self);events.append('spawn:'+self.kind)
                    stdout.write(b'no assertion\n' if missing_assertion else
                        (b'RESET_ASSERTED\nRESET_RELEASED\n' if self.kind=='reset' else b'fixture programmed\n'))
                    stdout.flush()
                def poll(self):return self.returncode
                def wait(self, *args, **kwargs):
                    self_test.assertEqual((args,kwargs),((),{}))
                    receipt=json.loads((out/'metadata.json').read_text())
                    self_test.assertFalse(receipt['terminal'])
                    self_test.assertEqual(receipt['flash_pid'],101)
                    events.append('wait:'+self.kind)
                    if self.kind=='flash' and interrupt:raise KeyboardInterrupt()
                    return self.returncode
                def terminate(self):raise AssertionError('must not terminate a flasher')
                def kill(self):raise AssertionError('must not kill a flasher')
            self_test=self
            args=['flash','23121301',str(build),str(out),'--entry','ws63-audio','--flasher',str(flasher)]
            with patch.object(f,'ROOT',root),patch.object(f,'load_devices',return_value={'23121301':{'uart':str(uart)}}), \
                 patch.object(f.subprocess,'Popen',side_effect=Process),patch('sys.argv',args),contextlib.redirect_stdout(io.StringIO()):
                if interrupt:
                    with self.assertRaises(KeyboardInterrupt):f.main()
                elif missing_assertion:
                    with self.assertRaises(RuntimeError):f.main()
                else:
                    with self.assertRaises(SystemExit) as result:f.main()
                    self.assertEqual(result.exception.code,0)
            receipt=json.loads((out/'metadata.json').read_text())
            self.assertEqual(receipt['serial'],'23121301')
            if missing_assertion:
                self.assertEqual(events,['spawn:reset'])
                self.assertEqual(receipt['phase'],'reset_assertion_missing')
            else:
                self.assertEqual(events,['spawn:reset','spawn:flash','wait:reset','wait:flash'])
                self.assertEqual(receipt['reset_exit'],0)
                self.assertIn('adapter serial 23121301', ' '.join(receipt['reset']))
                self.assertNotIn('23121309',' '.join(receipt['reset']))
                self.assertEqual(receipt['phase'],'waiting_flash_terminal' if interrupt else 'finished')
                self.assertEqual(receipt['terminal'],not interrupt)
                self.assertEqual('flash_exit' in receipt,not interrupt)

    def test_reset_before_program_then_wait_for_both_real_terminals(self):self.exercise()
    def test_interruption_retains_live_flash_receipt_without_kill_or_reset(self):self.exercise(interrupt=True)
    def test_missing_reset_assertion_never_starts_flasher(self):self.exercise(missing_assertion=True)


if __name__=='__main__':unittest.main()
