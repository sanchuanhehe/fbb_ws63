"""Offline evidence and byte checks only. No build, package generation or device entry."""
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

SERIAL = '23121309'
PAGE, BASE, PART_END = 4096, 0x230000, 0x470000
OLD_N, OLD_SPAN, SPAN, READ_N = 1674816, 0x199000, 0x19a000, 0x19b000
SCOPE, READ_SCOPE = [BASE, 0x3ca000], [BASE, 0x3cb000]
APP = 'c1deb9dde8ae3bb5632390fd65c4e30ce4deba912b13fbe32f7278973f39d653'
OLD_GUARD = '05717ac0f1a3cbeff312a0079d5577a4333182abbb909ec6d31588f125588ee6'
RS = '156b3fd00b530b574e5add3c54d2a817535c4ec338d19a769629315535340693'
GUARD = '58e9dce6acdcabb759fc66b079306c60a89388c53f163f690e313331a0f2b328'
BEFORE = '6c02700b26424a4998f8003c0511d5523023523588390856120c5435e2e31d35'
FACTORY = 'c44fbb03699e1280ffb158bbba9ad91c8d9e1ac5f261a258d43c8ce7955d8608'
HIST = 'f30d59a6c9daa031b687b56e1f0547042a5fac8bcff49edaf677302ebd0a8ab3'
LOADER = '15ec28cf80d6e88c3a336954297bb46f7e3e8a74bc9e6f69530be58f8cdddbee'
COLD = 'f42ff375f46190912e68cbde6cc932d3d45914b88362a86fa8c571522e403218'
MEDIA = '05204e3380b35c55bec6fa02b964117234844c93c387a33bf115964d1c1eb721'
REVIEW = '5c3329d77590188932366d651f0962036e839f5676611a5577c1a7d4b0be0f2e'
LEDGER = '997c8d408650fa486847398d1cc74753a9643db219d68739eff52c7257232b0e'
TRIAL = 'hi3372-restart-slots-20261228'
SEALS = {
    TRIAL: 'e3883d0b7e0d9a4946ae98da5d738e14e1aacbecf59e9426d63da81350bab7fb',
    'hi3372-restart-slots-setup-20261228': 'a0563d1aa883bce2c118c69cfa3dd5ea488df5e2e912571d7cd63b33d5904446',
    'hi3372-restart-slots-result-20261228': '0e674bdda5319380d2892f0fe690fa82cd8095143d7da21bbe09a1ff235e2939',
    'hi3372-restart-slots-g-install-20261228': 'eaa42d011c67353cac88e4d3361f57b8f3be5b0cd324386a6990d5f1d6e446ee',
}


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return sha256(data).hexdigest()


def read(path, pin):
    check(path.is_file() and path.stat().st_nlink==1 and path.resolve() == path.absolute(), str(path))
    raw = path.read_bytes()
    check(sha(raw) == pin, 'digest: ' + str(path))
    return raw


def fields(record, **expected):
    for k, v in expected.items():
        check(k in record and type(record[k]) is type(v) and record[k] == v, 'field: ' + k)


def archive(art, name):
    folder = art / name
    rows = read(folder / 'SHA256SUMS', SEALS[name]).decode().splitlines()
    pins = {}
    for row in rows:
        digest, sep, key = row.partition('  ./')
        check(sep and re.fullmatch('[0-9a-f]{64}', digest) and key not in pins and
              not Path(key).is_absolute() and '..' not in Path(key).parts, 'seal row')
        pins[key] = digest
    # Only the listed, accessed evidence is opened. No broad data export.
    def selected(key, extra=None):
        check(key in pins and (extra is None or extra == pins[key]), 'missing pin ' + key)
        return read(folder / key, pins[key])
    return selected


def old_history(art):
    folder = art / 'rf-repaired-readiness-20261121-r1'
    auth = json.loads(read(folder / 'authorization.json',
          '1f9fe76e0b0f70904a706904753bc20f2b2365831881a731ce0505c010de3421'))
    backup = json.loads(read(folder / 'backup-verification.json',
          'f0b0d44cffe3a2e16b29228f71414620c7d52dc9a360ff965aec397ec0a517fd'))
    common = dict(serial=SERIAL, begin='0x230000', end_exclusive='0x3d8000',
                  double_read=True, restore_sha256=FACTORY)
    fields(auth, keep_309_candidate=True)
    fields(auth['write_scope'], **common, actual_application_end='0x470000')
    fields(backup, **common, size=0x1a8000, matches_original_factory_backup=True,
           candidate_write_authorized=False)
    fields(backup['actual_partition'], id=32, start=BASE, end=PART_END, size=PART_END-BASE)
    a, b = [read(folder / f'309-{key}-app.bin', FACTORY) for key in 'ab']
    h, h2 = [read(folder / f'309-{key}-header.bin', backup['header_sha256']) for key in 'ab']
    check(h == h2 and a == b and len(a) == backup['size'], 'different backups')
    magic, version, _, offset, n = struct.unpack_from('<IIIHB', h, 0x380)
    ids = h[0x38f:0x38f+n]
    check((magic,version,offset,n)==(0x4b87a54b,65536,32,16) and ids.count(32)==1, 'partition')
    off, size = struct.unpack_from('<II', h, 0x380+offset+8*ids.index(32))
    check((0x200000+off, size) == (BASE, PART_END-BASE), 'application')
    old = art / 'coupler-309-readback-20261125-r1'
    checked = json.loads(read(old / 'result.json',
          '410a0bd20cc2cfa35aa1890a8ebd2abbdb2b27fcbe8e2a4ff0f8a82218c0973d'))
    fields(checked, serial=SERIAL, pass_=True, application_only=True, whole_application_matches=True,
           exit=0, CPU_running=True, application_sha256=HIST, ranges={'application':[BASE,len(a)]})
    past = read(old / 'application.bin', HIST)
    signed = read(art / 'build-fault-stream-node1-20261121-r1/ws63-audio-sign.bin',
          '88a125d1e4e8df2e05b7d99861337a588e88053293493dd72a0071623eeae22e')
    check(len(past) == len(a) and past == signed.ljust(len(a), b'\xff'), 'older readback')
    check(sha(past[OLD_SPAN:SPAN]) == OLD_GUARD and sha(past[SPAN:READ_N]) == GUARD
          and past[SPAN:READ_N] != a[SPAN:READ_N], 'guard history')
    return past


def package_layout(p, image, ref_loader_record):
    """Check frozen FWPKG structure, independent SHA pins still required externally."""
    magic, _, count, total = struct.unpack_from('<4sHHI', p)
    check((magic,count,total)==(b'\xdf\xad\xbe\xef',2,len(p)), 'package header')
    check(struct.unpack_from('<32s5I',p,12) ==
          (b'loaderboot.bin'.ljust(32,b'\0'),116,31808,0,0x200000,0), 'loader entry')
    check(struct.unpack_from('<32s5I',p,64) ==
          (b'ws63-audio-sign.bin'.ljust(32,b'\0'),31940,len(image),BASE,len(image),1), 'app entry')
    check(sha(p[116:31924])==LOADER and p[116:31940]==ref_loader_record and
          p.count(p[116:31924])==1 and p[31940:-16]==image and p.count(image)==1, 'package bodies')


def lifecycle(ledger):
    fields(ledger, plan_sha256=MEDIA, review_sha256=REVIEW)
    life = ledger['lifecycle']
    fields(life, g_release=True, g_group_removed=True, g_member_retired=True,
           t_normal_exit=True, t_two_drains_and_retired=True, t_credit_restored=True,
           t_release_reply_and_channel_retired=True)
    check(all(v is True for k,v in life.items() if k not in ('scope','g_resources')), 'exit')
    fields(life['g_resources'], credit_16=True, retired=True, member_credit=True, down_matches_baseline=True)
    check(all(v is True for v in life['g_resources'].values()), 'G resource')
    g = ledger['g_credit']
    fields(g, balanced=True, global_credit_restored=True, accepted=600, applied=600, returns=600, paired=600)
    check(g['checks'] and all(v is True for v in g['checks'].values()), 'G credit')
    fields(ledger['t_credit'], valid=1, submitted=600, programmed=600, returned=600, collected=600,
           free=2, inflight=0, expired=0, cancelled=0, queued=0, done=0)
    check([w['t_unconfirmed'] for w in ledger['windows']] == [300,300], 'unconfirmed boundary')


def predecessor(art):
    w, setup, result, _ = [archive(art, k) for k in SEALS]
    w('t-plan.json', COLD)
    w('plan.json', MEDIA)
    info = json.loads(w('installed.json'))
    fields(info, serial=SERIAL, trial=TRIAL, plan_sha256=COLD, profile='RESTART_SLOTS_READ_ONLY',
           complete_readback=True, length=OLD_N, pad=448, application_scope=[BASE,BASE+OLD_SPAN],
           read_scope=SCOPE, t_flash_sha256=RS, application=APP, guard_sha256=OLD_GUARD,
           same_boot_reuse=False, installs=0, retries=0, resets=0)
    build = art / info['build']
    signed = read(build / 'ws63-audio-sign.bin', info['signed'])
    fw = read(build / 'ws63-audio-app.fwpkg', info['package'])
    read(build / 'manifest.json', info['manifest'])
    read(build / 'ws63-audio.elf', info['elf'])
    check(read(build / 'loaderboot.bin', LOADER)==fw[116:31924], 'old loader')
    package_layout(fw, signed, fw[116:31940])
    rs = w('readback309/application.bin', RS)
    ap = w('readback309/result.json', info['t_result_sha256'])
    apr = json.loads(ap)
    fields(apr, serial=SERIAL, trial=TRIAL, step='readback309', plan_sha256=COLD, scope=SCOPE,
           bytes_read=SPAN, observed_running=True, openocd_exit=0, whole_range_matches=True,
           previous_verified_prefix=True, application_sha256=APP, guard_page_matches=True,
           guard_page=OLD_GUARD, sha256_read=RS)
    w('readback309/openocd.log', apr['log_sha256'])
    w('readback309/readback.cfg', '7090569580e7c2e6a6f369e70c50ba2a4749103031f71238b8ca2a9d75a9c28d')
    check(len(signed)==OLD_N and rs[:OLD_SPAN]==signed.ljust(OLD_SPAN,b'\xff')
          and sha(rs[:OLD_SPAN])==APP and sha(rs[OLD_SPAN:])==OLD_GUARD, 'installed bytes')
    for prev in ('hi3372-same-member-309-install-20261228','hi3372-restart-queue-20261228'):
        check(read(art / prev / 'readback309/application.bin',RS) == rs, 'old readbacks')
    t = w('observe/result.json')
    u = w('observe/23121309.uart.bin')
    tmeta = json.loads(t)
    fields(tmeta, serial=SERIAL, installation=TRIAL, installation_receipt=sha(ap), plan_sha256=MEDIA,
           image=info['signed'], package_sha256=info['package'], readback_sha256=RS,
           uart_sha256=sha(u), boot_count=1, start_seen=True, window_seconds=42, iq_captures=0)
    fields(tmeta['reset_boundary'],version=1,offset=0,uart_offsets={SERIAL:0})
    g = w('observed-3372/result.json')
    fields(json.loads(g), trial=TRIAL, plan_sha256=MEDIA, t_plan_sha256=COLD, t_result_sha256=sha(ap),
           t_flash_sha256=RS, t_window_sha256=sha(t), t_quiet='connected_then_disconnected',
           confirmed=True, same_boot_reuse=False, stage='retired', snapshot_verified=True,
           snapshot_exit=0, g_parent_down=True)
    fields(json.loads(w('observe-exits.json')), fangge=0, ws63=0)
    check(w('owners-before.log')==w('owners-after.log'), 'archived owners')
    review = json.loads(setup('rs-review.json', REVIEW))
    fields(review, trial=TRIAL, objects=50, plan_sha256=MEDIA, receipt_sha256=sha(g),
           same_boot_reuse=False, normal_release=None, media_pass=None, t_slice_sha256=sha(u))
    fields(review['result'], verified=True)
    lifecycle(json.loads(result('receipt.json', LEDGER)))
    return rs


def previous_markers(art):
    """Archived AP1 replay exclusions for the two latest 309 trials."""
    prior = art / 'hi3372-restart-queue-20261228'
    plan = 'aff153afb16942d86d0e5ffb15bd30211d078d17b02ba1f2a4847b6ebe05f3fc'
    read(prior / 't-plan.json', plan)
    markers = {json.loads(archive(art, TRIAL)('readback309/result.json'))['nonce']}
    for name,pin in (('preimage309','ccd0e240b705359c7ebb01a7bf61b99e8d18357359655112e92dacef723c7436'),
                     ('confirm309','bfd9ae958fef9196189f2c72cbb84a85ef8b0ccaf92680e79000e93af41e824e'),
                     ('readback309','e91498b1e826671178762fcd4c97ccd0e177bc1afc6b48b376f13ed363c26bb1')):
        rec=json.loads(read(prior/name/'result.json',pin))
        fields(rec, serial=SERIAL, trial=prior.name, step=name, plan_sha256=plan, observed_running=True)
        markers.add(rec['nonce'])
    check(len(markers)==4 and all(re.fullmatch('[0-9a-f]{32}',m) for m in markers),'old markers')
    return frozenset(markers)


def prediction(art):
    past = old_history(art)
    rs = predecessor(art)
    before = rs + past[SPAN:READ_N]
    check(len(before)==READ_N and sha(before)==BEFORE and rs[OLD_SPAN:]==past[OLD_SPAN:SPAN],
          'historical projection')
    return before


def one_more_page(length, write_scope, read_scope):
    """A single additional page. No implicit expansion or extra writes."""
    check(type(length) is int and OLD_SPAN < length <= SPAN, 'outside one-extra-page profile')
    check(write_scope == SCOPE and read_scope == READ_SCOPE and
          all(type(x) is int for x in (*write_scope,*read_scope)) and
          BASE+((length+PAGE-1)//PAGE)*PAGE==SCOPE[1]==BASE+SPAN and
          BASE+READ_N==READ_SCOPE[1]==SCOPE[1]+PAGE < PART_END, 'scope mismatch')


def expected(image, before):
    """Byte model only. Never infer a signature, deployment permission or media pass."""
    one_more_page(len(image), SCOPE, READ_SCOPE)
    check(sha(before)==BEFORE and len(before)==READ_N and sha(before[:SPAN])==RS and
          sha(before[SPAN:])==GUARD, 'wrong projection')
    after = image.ljust(SPAN,b'\xff') + before[SPAN:]
    check(after[:SPAN]!=before[:SPAN], 'no replacement')
    return after


def evidence(index, bound, nonce, log, rc, data, reference):
    """Verify one bounded running AP1 trace after command and file binding."""
    check(type(index) is int and index in (0,1,2) and re.fullmatch('[a-f0-9]{64}',bound)
          and bound not in (COLD,MEDIA) and re.fullmatch('[a-f0-9]{32}', nonce), 'stage')
    check(type(rc) is int and rc==0 and len(data)==READ_N and data==reference
          and sha(data[SPAN:])==GUARD and (sha(data[:SPAN])==RS)==(index!=2), 'AP1 bytes')
    tag = f'TURN_{index}_AP1={bound}-{nonce}'
    trace = [s for s in log.decode(errors='replace').splitlines() if
             s.startswith(('CODE_', 'dumped ', 'Dump image', 'Error:', 'Error :', 'shutdown command'))
             or '_AP1=' in s or 'READBACK_FAILED' in s]
    check(len(trace)==6 and re.fullmatch(r'dumped 1683456 bytes in \d+(?:\.\d+)?s .*',trace[1])
          and trace==['CODE_BEGIN=running',trace[1],'Dump image success!',tag,'CODE_END=running',
                      'shutdown command invoked'], 'AP1 trace')
    return dict(application_sha256=sha(data[:SPAN]), whole_sha256=sha(data),
                guard_sha256=sha(data[SPAN:]), log_sha256=sha(log), nonce=nonce, step=index)
