import json
import unittest
from emulator import validate_launch

class LaunchTests(unittest.TestCase):
    def test_physical_port_and_guards(self):
        config = {'uuid': 'fixed', 'usb_port': '1-2.1.3'}
        device = {'driver': 'usb-host', 'id': 'ua-ws73e', 'hostbus': 1,
                  'hostport': '2.1.3', 'hostaddr': 0, 'port': '1',
                  'guest-reset': False, 'guest-resets-all': False,
                  'kernel-driver-detach': False, 'host-reset': False, 'host-retry': False}
        def args(d):
            return ['-uuid', 'fixed', '-device', json.dumps(d)]
        validate_launch(config, args(device))
        for key in device:
            with self.subTest(missing=key), self.assertRaises(ValueError):
                validate_launch(config, args({k:v for k,v in device.items() if k != key}))
        for key, value in [('hostport', '1.1.3'), ('hostbus', 2), ('hostaddr', 15),
                           ('guest-reset', True), ('guest-resets-all', True),
                           ('kernel-driver-detach', True), ('host-reset', True), ('host-retry', True)]:
            with self.subTest(changed=key), self.assertRaises(ValueError):
                validate_launch(config, args(dict(device, **{key:value})))
        good = args(device)
        for changed in (good + good[2:], good[:-2], ['-uuid', 'other']+good[2:], good[2:]):
            with self.assertRaises(ValueError):
                validate_launch(config, changed)

class AddressTests(unittest.TestCase):
    def test_refresh_changes_only_host_address(self):
        from refresh_usb import update_address
        import xml.etree.ElementTree as E
        xml = '<domain><name>sparklink-gtte-jammy</name><devices><hostdev><source><vendor id="0xffff"/><product id="0x3733"/><address bus="1" device="15"/></source><alias name="ua-ws73e"/><address type="usb" bus="0" port="1"/></hostdev></devices></domain>'
        root = E.fromstring(update_address(xml, 1, 23))
        self.assertEqual(root.find('./devices/hostdev/source/address').attrib, {'bus':'1', 'device':'23'})
        self.assertEqual(root.find('./devices/hostdev/address').attrib, {'type':'usb','bus':'0','port':'1'})
        for old, new in [('sparklink-gtte-jammy','other'), ('0x3733','0x0000'), ('ua-ws73e','another')]:
            with self.assertRaises(ValueError):update_address(xml.replace(old,new),1,23)


if __name__ == '__main__':
    unittest.main()
