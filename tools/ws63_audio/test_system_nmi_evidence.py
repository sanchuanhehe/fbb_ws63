import unittest

from system_nmi_evidence import observation


_FAULT = b'APP|exception:8000000c\r\nAPP|Oops:NMI\n'


def sample(raw=2, active=2, enable=62, rtc=50, idle=3, idle_at=4294967290, entry=1):
    return (f'APP|AUDIO_NMI_HW version=1 entry={entry} raw=0x{raw:x} masked=0x{active:x} enabled=0x{enable:x} rtc={rtc}\r\n'
            f'APP|AUDIO_NMI_PROGRESS version=1 idle_count={idle} idle_rtc={idle_at} '
            f'host_enter=8 enter_rtc=48 host_exit=7 exit_rtc=42\r\n').encode() + _FAULT


class SystemNmiTests(unittest.TestCase):
    def test_confirm_masked_source_and_keep_modular_local_ages(self):
        result = observation(sample(raw=10))
        self.assertEqual(result['source'], 'chip_watchdog')
        self.assertEqual(result['entry'], 'board_hook')
        self.assertEqual(observation(sample(entry=2))['entry'], 'fatal_handler')
        self.assertEqual(result['idle_feed_age_ticks'], 56)
        self.assertEqual(result['host_enter_age_ticks'], 2)
        self.assertEqual(result['host_exit_age_ticks'], 8)
        self.assertFalse(result['full_acceptance'])

    def test_multiple_unknown_disabled_or_inconsistent_sources_stay_unknown(self):
        for data in (sample(active=10), sample(active=1), sample(enable=8), sample(raw=8)):
            with self.subTest(data=data):
                report = observation(data)
                self.assertEqual(report['status'], 'observed')
                self.assertIsNone(report['source'])

    def test_sdk_reboot_label_and_uninitialised_or_implausible_timer(self):
        report = observation(_FAULT + b'APP|Reboot core:2 cause 0x2008boot.\r\n')
        self.assertEqual(report['status'], 'raw_evidence_missing')
        self.assertIsNone(report['source'])
        self.assertIsNone(observation(sample(idle=0))['idle_feed_age_ticks'])
        self.assertIsNone(observation(sample(idle_at=51))['idle_feed_age_ticks'])
        self.assertEqual(observation(b'ordinary UART\r\n')['status'], 'not_observed')

    def test_malformed_duplicated_or_detached_records_fail_closed(self):
        for data in (sample()+sample(), sample(rtc=1<<32), sample(active=1<<16), sample(entry=3),
                     sample().replace(_FAULT,b'caption\n'+_FAULT),
                     sample().replace(b'version=1',b'version=2'), sample()[:-45]):
            with self.subTest(data=data):
                self.assertEqual(observation(data)['status'],'malformed_or_ambiguous')
