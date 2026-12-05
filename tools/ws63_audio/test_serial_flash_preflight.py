"""No-device preflight and exact executable selection for the shared flasher."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ISO=Path(__file__).resolve().parents[1]/'iso_probe'


def module():
    spec=importlib.util.spec_from_file_location('audio_serial_flash_preflight',ISO/'serial_flash.py')
    m=importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules,{'devices':type('Devices',(),{'load_devices':lambda _:None})}):
        spec.loader.exec_module(m)
    return m


class SerialFlashPreflight(unittest.TestCase):
    def test309_requires_explicit_audio_scope_before_device_access(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);build,out=self.setup_files(root);m=module()
            for extra in ([],['--entry','iso-probe','--coupler-rf'],['--entry','ws63-audio','--coupler-rf'],
                          ['--peer-announcer'],['--entry','ws63-audio','--peer-announcer'],
                          ['--entry','ws63-audio','--peer-announcer','--coupler-rf']):
                argv=['serial_flash','23121309',str(build),str(out),*extra]
                with patch.object(sys,'argv',argv),patch.object(m,'load_devices') as devices,patch.object(m.subprocess,'Popen') as processes,contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as result:
                    m.main()
                self.assertEqual(result.exception.code,2);devices.assert_not_called();processes.assert_not_called();self.assertFalse(out.exists())

    def setup_files(self,root):
        build=root/'build';build.mkdir();(build/'ws63-audio-app.fwpkg').write_bytes(b'package')
        (build/'ws63-audio-sign.bin').write_bytes(b'image')
        return build,root/'output'

    def test_missing_nonexecutable_or_directory_never_maps_or_resets(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);build,out=self.setup_files(root);m=module()
            blocked=root/'not-executable';blocked.write_bytes(b'no')
            for flasher in (root/'missing',root,blocked):
                argv=['serial_flash','23121301',str(build),str(out),'--entry','ws63-audio','--flasher',str(flasher)]
                with patch.object(sys,'argv',argv),patch.object(m,'load_devices') as devices,patch.object(m.subprocess,'Popen') as processes,contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as result:
                    m.main()
                self.assertEqual(result.exception.code,2);devices.assert_not_called();processes.assert_not_called();self.assertFalse(out.exists())

    def test_missing_image_never_maps_or_resets(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);build,out=self.setup_files(root);(build/'ws63-audio-sign.bin').unlink();m=module()
            argv=['serial_flash','23121301',str(build),str(out),'--entry','ws63-audio']
            with patch.object(sys,'argv',argv),patch.object(m,'load_devices') as devices,patch.object(m.subprocess,'Popen') as processes,contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):m.main()
            devices.assert_not_called();processes.assert_not_called();self.assertFalse(out.exists())

    def test_explicit_binary_and_hash_follow_successful_preflight(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);build,out=self.setup_files(root);m=module();m.ROOT=root/'repo';m.ROOT.mkdir()
            hs=root/'hs-openocd/output/openocd-linux-x64';hs.mkdir(parents=True);exe=hs/'openocd';exe.write_bytes(b'reset fixture');exe.chmod(0o700)
            flasher=root/'hisiflash';flasher.write_bytes(b'flasher fixture');flasher.chmod(0o700)
            port=root/'tty';port.touch();calls=[]
            def spawn(cmd,**kw):
                calls.append(cmd)
                if len(calls)==1:kw['stdout'].write(b'RESET_ASSERTED\n');kw['stdout'].flush()
                return type('Process',(),{'pid':1000+len(calls),'returncode':0,
                    'poll':lambda _:None,'wait':lambda _,**__:0})()
            argv=['serial_flash','23121305',str(build),str(out),'--entry','ws63-audio','--flasher',str(flasher)]
            with patch.object(sys,'argv',argv),patch.object(m,'load_devices',return_value={'23121305':{'uart':str(port)}}),patch.object(m.subprocess,'Popen',side_effect=spawn),contextlib.redirect_stdout(io.StringIO()),self.assertRaises(SystemExit) as result:m.main()
            self.assertEqual(result.exception.code,0);self.assertEqual(len(calls),2);self.assertEqual(calls[1][0],str(flasher))
            metadata=json.loads((out/'metadata.json').read_text());self.assertEqual(metadata['flasher_sha256'],hashlib.sha256(flasher.read_bytes()).hexdigest());self.assertEqual(metadata['image_sha256'],hashlib.sha256(b'image').hexdigest())
            self.assertEqual((metadata['reset_pid'],metadata['flash_pid']),(1001,1002))
            self.assertTrue(metadata['terminal']);self.assertEqual(metadata['phase'],'finished')
