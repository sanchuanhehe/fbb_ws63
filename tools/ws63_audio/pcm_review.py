#!/usr/bin/env python3
"""Read-only dimensional PCM review. Exit success is never PCM/M0-M5 acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import re

from channel_map_evidence import campaign as map_campaign, retired_report
from pcm_observation_evidence import native_tx_origin_observation, source_origin_observation
from pcm_profile import campaign_profile
from pcm_session_evidence import pcm_boot_epoch, deferred_trace_checks, rx_ownership_checks
from service_timing_evidence import runtime_time_observation


def positions(data, tag):
    return [m.start() for m in re.finditer(rb'^\[AUDIOPCM\] '+re.escape(tag)+rb' ', data, re.M)]


def report_contract(data, expected, identity, public_summary):
    """V2 has a bounded stack export after capture, then bulk after parent teardown.

    Reuse every existing capture/ownership equation. Only the explicitly dated
    emission order differs; the legacy results are returned verbatim alongside.
    """
    trace = deferred_trace_checks(data)
    owner = rx_ownership_checks(data)
    scope, rows = retired_report(data, expected, identity)
    checks = dict(declared_post_parent_v2=type(expected.get('pcm_retired_report_version')) is int and
                  expected['pcm_retired_report_version'] == 2,
                  actual_release_and_parent_retirement=scope,
                  trace_capture_integrity=all(v for k, v in trace['checks'].items() if k != 'emission_order'),
                  ownership_equations=all(v for k, v in owner['checks'].items() if k != 'ordering'),
                  public_summary=public_summary is True,
                  trace_emission_order=False, stack_export_after_capture=False, ownership_emission_order=False)
    tags = (b'REPORT_CAPTURE', b'REPORT_EMIT_BEGIN', b'TRACE', b'END', b'STATS', b'RX_NATIVE',
            b'RX_SERVICE', b'RX_PERIODIC', b'RX_PUBLIC', b'SOURCE_STOP', b'REPORT_EMIT_END', b'HOST_STACK_CAPTURE')
    found = {tag: positions(data, tag) for tag in tags}
    if all(len(v) == 1 for v in found.values()):
        p = {k: v[0] for k, v in found.items()}
        samples = positions(data, b'SAMPLE') + positions(data, b'SYNC_CAPTURE')
        stacks = [m.start() for m in re.finditer(rb'^\[AUDIOPCM\] HOST_STACK_PHASE phase=6 point=1 [^\r\n]* deferred=1 irq=0\r?$', data, re.M)]
        checks['trace_emission_order'] = (p[b'REPORT_EMIT_BEGIN'] < p[b'TRACE'] < p[b'END'] < p[b'STATS'] < p[b'REPORT_EMIT_END'] and
                                          bool(samples) and all(p[b'TRACE'] < x < p[b'END'] for x in samples))
        checks['stack_export_after_capture'] = (p[b'REPORT_CAPTURE'] < p[b'HOST_STACK_CAPTURE'] and bool(stacks) and
                                                all(p[b'HOST_STACK_CAPTURE'] < x < p[b'REPORT_EMIT_BEGIN'] for x in stacks))
        retired = data.find(b'SERVICE_CHANNEL_RETIRED ')
        checks['ownership_emission_order'] = (0 <= retired < p[b'REPORT_CAPTURE'] < p[b'RX_NATIVE'] < p[b'RX_SERVICE'] <
                                              p[b'RX_PERIODIC'] < p[b'REPORT_EMIT_BEGIN'] < p[b'END'] < p[b'RX_PUBLIC'] <
                                              p[b'SOURCE_STOP'] < p[b'REPORT_EMIT_END'])
    return dict(version=2, scope='bounded frozen trace/ownership export only, not response latency or PCM acceptance',
                checks=checks, observation_consistent=all(checks.values()), retired_scope=rows,
                legacy_trace=trace, legacy_ownership=owner, full_acceptance=False)


def source_contract(data, expected, parent, generation):
    """Actual post-generator clock observations and nominal scheduling stay distinct."""
    period = expected['pcm_period_us']
    legacy = source_origin_observation(data, period)
    native = native_tx_origin_observation(data, parent)
    runtime = runtime_time_observation(data, parent, generation)
    checks = dict(declared_actual_time=type(expected.get('pcm_time_observation_version')) is int and
                  expected['pcm_time_observation_version'] == 1 and expected.get('pcm_tx_origin_audit') is True,
                  selected_phase=all(v for k, v in legacy['checks'].items() if k != 'first_source'),
                  exact_native_source_observation=native['observation_pass'],
                  actual_source_run=runtime['source_well_formed'] and runtime['source']['clock_errors'] == 0,
                  nominal_schedule_and_stream=False, first_generation_observation=False)
    origins = legacy['rows']
    run = runtime['source']
    deviations = []
    if len(origins) == 1 and run and checks['exact_native_source_observation'] and checks['actual_source_run']:
        origin = origins[0]
        schedules = native['records']['SOURCE_SCHEDULE']
        samples = native['records']['SOURCE_SAMPLE']
        checks['nominal_schedule_and_stream'] = (origin['generation'] == run['generation'] == generation and
            all(q['generation'] == generation and q['scheduled_us'] == origin['origin_us'] + q['index'] * period < 2**64 and
                run['first_index'] <= q['index'] <= run['last_index'] for q in schedules))
        first = origin['origin_us'] + run['first_index'] * period
        checks['first_generation_observation'] = (first <= run['first_us'] < 2**64 and
            all(s['generated_us'] == run['first_us'] for s in samples if s['index'] == run['first_index']))
        deviations = [dict(index=q['index'], ticket=q['ticket'], nominal_us=q['scheduled_us'], actual_us=s['generated_us'],
                           generation_offset_us=s['generated_us']-q['scheduled_us'],
                           generation_to_submit_call_us=s['before_us']-s['generated_us'],
                           submit_call_to_return_us=s['accepted_us']-s['before_us']) for q, s in zip(schedules, samples)]
    return dict(version=1, checks=checks, observation_consistent=all(checks.values()), legacy_origin=legacy,
                actual_native_source=native, runtime=runtime, bounded_samples=deviations,
                scope='local task clock observations; offsets include scheduling/preemption, not CPU time, phase tolerance, RF or E2E guarantee',
                full_acceptance=False)


def board_review(data, expected, legacy, mapped):
    fmt = dict(sample_rate_hz=16000, interval_us=10000, sdu_bytes=320, bits=16,
               channels=1, signed_samples=1, little_endian=1)
    if (expected.get('pcm_session_audit') is not True or expected.get('service_channel_audit') is not True or
            any(type(expected.get(k)) is not int or expected[k] != v for k, v in
                (('pcm_period_us', 10000), ('pcm_sdu_bytes', 320), ('pcm_receive_cache_ms', 60),
                 ('pcm_retired_report_version', 2), ('pcm_time_observation_version', 1))) or
            not isinstance(expected.get('pcm_format'), dict) or
            any(type(expected['pcm_format'].get(k)) is not int or expected['pcm_format'][k] != v for k, v in fmt.items()) or
            expected.get('pcm_tx_origin_audit') is not True or expected.get('pcm_cold_control_version', 0) != 0 or
            any(expected.get(k) is not False for k in ('pcm_secure_experiment', 'pcm_restart_experiment', 'pcm_reconfigure_experiment'))):
        raise ValueError('review v1 supports the explicit default single-stream 320B/10ms PCM fixture only')
    identity = mapped['header']
    if not identity:
        raise ValueError('missing child/parent identity; cannot bind report metadata')
    pcm = legacy['pcm_session']
    trace = pcm['deferred_trace']['trace']
    if len(trace) != 1:
        raise ValueError('one explicitly captured source stream required')
    report = report_contract(data, expected, identity, pcm['rx_ownership']['checks'].get('public_summary'))
    source = source_contract(data, expected, identity['parent'], trace[0]['generation'])
    counts, stats = pcm['counts'], pcm['stats']
    outcome = legacy['tx_notification_observation']
    results = outcome['outcomes']
    application_checks = {k: legacy['checks'][k] for k in
                          ('pcm_no_diagnostic_substitute', 'pcm_public_lifecycle', 'pcm_callback_digests',
                           'pcm_callback_counts', 'pcm_final_response_order')}
    return dict(legacy_failed_checks=[k for k, v in legacy['checks'].items() if v is not True],
        report_contract=report, source_contract=source,
        application_delivery=dict(observed=all(application_checks.values()), checks=application_checks,
            valid_callbacks=counts['received'], bytes=stats['rx_bytes'], content_errors=counts['bad'], duplicate=counts['duplicate'],
            scope='endpoint validates each callback; four independent CRC witnesses, not complete captured payloads or steady-state delivery-rate proof'),
        digital_consumption=dict(consumed=counts['consumed'], zero=counts['zero'],
            cancelled_after_callback=report['legacy_ownership']['rows'].get('RX_PUBLIC', {}).get('cancel_after'),
            verified=stats['verified'], unverified=stats['unverified'],
            calibrated_e2e='NOT_PROVEN', local_completion_to_return_exercised=source['runtime']['exercised']),
        receive_path=dict(native=report['legacy_ownership']['rows'].get('RX_NATIVE'),
            service=report['legacy_ownership']['rows'].get('RX_SERVICE'),
            periodic=report['legacy_ownership']['rows'].get('RX_PERIODIC'),
            unattributed_zero_count=counts['zero'],
            scope='no per-zero causal witness in this default fixture; native raw error bits remain unnamed'),
        safe_retirement=legacy['tx_credit_observation'],
        tx_result_capability=dict(public_accounting_consistent=outcome['pass'], outcomes=results,
            known_local_non_success_count=sum(r['expired']+r['cancelled']+r['failed'] for r in results),
            unconfirmed_count=sum(r['unconfirmed'] for r in results),
            air_result='UNCONFIRMED' if any(r['unconfirmed'] for r in results) else 'NOT_VALIDATED_BY_THIS_REVIEW',
            scope='local public result categories and safe resources do not prove peer delivery or air ACK'),
        first_live_map=mapped['observation_complete'], full_acceptance=False)


def review(path):
    """Never calls the legacy writer; all original results remain byte-for-byte."""
    from analyze_control import analyze
    path = Path(path).resolve()
    manifest_path = path/'campaign.json'
    original_path = path/'control-result.json'
    manifest_raw, original_raw = manifest_path.read_bytes(), original_path.read_bytes()
    manifest, original = json.loads(manifest_raw), json.loads(original_raw)
    campaign_profile(manifest['expected_boards'])
    replay = analyze(path, write_result=False)
    if replay != original:
        raise ValueError('legacy replay differs from saved result; retain and investigate before reinterpretation')
    maps = map_campaign(path)
    boards, inputs = {}, {}
    for sn, expected in manifest['expected_boards'].items():
        raw = (path/(sn+'.uart.bin')).read_bytes()
        data, offset = pcm_boot_epoch(raw[manifest.get('reset_offsets', {}).get(sn, 0):])
        if offset is None:
            raise ValueError('missing/ambiguous PCM reset epoch')
        boards[sn] = board_review(data, expected, original['boards'][sn], maps['boards'][sn])
        inputs[sn] = dict(raw_sha256=hashlib.sha256(raw).hexdigest(), selected_sha256=hashlib.sha256(data).hexdigest())
        if any(inputs[sn][key] != maps['inputs'][sn][key] for key in inputs[sn]):
            raise ValueError('UART changed between map and PCM review')
    if manifest_path.read_bytes() != manifest_raw or original_path.read_bytes() != original_raw:
        raise ValueError('input changed during read-only review')
    return dict(review_version=1, scope=__doc__, source=str(path), legacy_total_pass=original['pass'],
                legacy_control_sha256=hashlib.sha256(original_raw).hexdigest(),
                campaign_sha256=hashlib.sha256(manifest_raw).hexdigest(), inputs=inputs,
                pair_live_map=maps['pair'], boards=boards, full_acceptance=False,
                unverified_requirements=['steady-state >=99.9%', 'calibrated E2E deadline', 'per-zero RF cause',
                    'security', 'recovery', 'normal native parameter updates/AUTO', 'full SLE', '1h/24h and lifecycle counts'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('campaign', type=Path)
    args = parser.parse_args()
    try:
        result = review(args.campaign)
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        print(json.dumps(dict(review_complete=False, error=str(error), full_acceptance=False), indent=2))
        return 1
    print(json.dumps(dict(review_complete=True, **result), indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
