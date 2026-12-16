"""Explicit, bounded 301/309 scope for the user-authorized coupler experiment.

No default device authorization changes. Reuse OpenOCD's existing WS63 flash
driver and the existing normal audio session/capture; no factory commands.
"""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
PAIR = {'23121301', '23121309'}
BEGIN, END = 0x230000, 0x3d6000
CANDIDATES = {
    '59351ef85adcc68a8c5a6419931d9af5c45b92f3b46d08075cd53aad39a102d3',
    'ded1b36303c7bbbcb1a8dc58d8b08dd6a90e8c6b32358e4f0e968659325a83ae',
}
CANDIDATE_PACKAGES = {
    '59351ef85adcc68a8c5a6419931d9af5c45b92f3b46d08075cd53aad39a102d3':
        'd225752ccfbf53254bb085eaea1450bbc6f88183cf57f723e43ea47c94e3825f',
    'ded1b36303c7bbbcb1a8dc58d8b08dd6a90e8c6b32358e4f0e968659325a83ae':
        '7aded222198f7cb1a313fe65e289be9e37f7149c1537c94d7a304b5ca3d5f2e9',
}
RESTORE = '1b9cc861727a45d83d3f1453eb8f76662270c038447028fef7d0321addbbeacf'
REPAIRED_END = 0x3d8000
REPAIRED_RESTORE = 'c44fbb03699e1280ffb158bbba9ad91c8d9e1ac5f261a258d43c8ce7955d8608'
REPAIRED_PACKAGES = {'88a125d1e4e8df2e05b7d99861337a588e88053293493dd72a0071623eeae22e': '8de7e0ff157ad27546e4e1d795ca83e12371617a5ae60fe98d46489847604f95', 'c6123dd51361107e3a042257a01524c88e372449e64b67f848b46c7023affb2c': 'c6893e857c1cbd6ffb8864249296437eed2ab7b09367f8ec052b4b6c3eda41b0'}


def trigger_context(label, manifest):
    """UART receipt is not source activity; BODY completion EVENT is deferred."""
    if label not in ('media-one','media-two'):
        raise ValueError('explicit frozen media label required')
    deferred=label=='media-two' and manifest.get('pcm_body_periodic_journal_version')==1
    return dict(emission='retired-control-journal' if deferred else (
        'control-completion-receipt' if label=='media-two' else 'native-ready-receipt'),
        source_active_proven=False,
        live_source_trigger_eligible=False if deferred else None,
        scope='host receipt only; journal captured_us is historical, not emission time')


def mapping(output=None):
    value = json.loads((ROOT/'tools/ws63_audio/configs/devices-coupler-rf.json').read_text())
    if set(value) != PAIR:
        raise ValueError('explicit301/309 coupler mapping required')
    ports = [value[sn].get('uart') for sn in sorted(value)]
    if any(not isinstance(p, str) or not p.startswith('/dev/serial/by-path/') for p in ports) or len(set(ports)) != 2:
        raise ValueError('two distinct physical by-path UARTs required')
    if output is not None:
        (Path(output)/'devices.json').write_text(json.dumps(value, indent=2)+'\n')
    return value


def image_contract(data, restore=False, *, repaired=False):
    """Pure preflight before directories, reset, flash driver or other I/O."""
    if type(restore) is not bool or type(repaired) is not bool:
        raise ValueError('explicit image purpose required')
    digest = hashlib.sha256(data).hexdigest()
    if repaired:
        valid=(len(data)==REPAIRED_END-BEGIN and digest==REPAIRED_RESTORE) if restore else (
            0<len(data)<=REPAIRED_END-BEGIN and digest in REPAIRED_PACKAGES)
    elif restore:
        valid = len(data) == END-BEGIN and digest == RESTORE
    else:
        valid = 0 < len(data) <= END-BEGIN and digest in CANDIDATES
    if not valid:
        raise ValueError('image not in the exact authorized application contract')
    return digest


def serial_package_contract(image, package, *, repaired=False):
    digest = image_contract(image,repaired=repaired)
    if hashlib.sha256(package).hexdigest() != (REPAIRED_PACKAGES if repaired else CANDIDATE_PACKAGES)[digest]:
        raise ValueError('FWPKG not the exact frozen loader/application package')
    return digest


FANGGE_QUERY_PEERS = {(
    '74454d1e36f06129bc787a2c56b6ba54d6061a778b28c3fe5dc27dab92b1fed3',
    'e1ac4c8622749afe591d7fb9ad5454c71cfc067e2b1d90072b808022abf389ca',
): '1175a496ea17', (
    '8454638076a19b0619a998f46cb9cd28bd968583fbb10e650b3172afa5579805',
    '7dbbd9203f211ea9184498bc1048cb85db060e7a6e0696deea815cb169146da0',
): 'eeef339b8d5c'}
FANGGE_RESPONDER_PAIR = (
    '74468f859b7f1d0a470b786b27722c23262b3459c0f58f5388aa83582cd28ce1',
    '773b054ec218e1e45a15f1351124ba83f3e96c3d142b097f796c49807e6b1f36',
)
FANGGE_PASSIVE_MTU_PAIR = (
    '57b1c18827437a81e84883357e2d7ac44426427b5071b5fae2866dbff22db372',
    'f29f7063a77b73986bf4fbb336b89862094027b5a6ad943d8afc536a3d9f3104',
)
FANGGE_SOURCE_CONFIG_PAIR = (
    '0ba30dd109d757210e4af3f7b2b637085dc722b19c46ede72129618bf870cec1',
    'ff4d5d6c43952db5338c70d09f2f1525859bb2dc8dcb462bb4c2a5cead6699f9',
)
FANGGE_SOURCE_IDENTITY_PAIR = (
    'dbc7079f2db3bde476b10010d42b2c8e1457acfbf8395fd34ed9ed7ba6b72690',
    'cc83504cf2a44e921ab1445cc3a056a39e22d21da98bed22dacc611f1f21e234',
)
FANGGE_SINK_CONFIG_PAIR = (
    '2af459093efcd0723c9674d0bd8ee6c0dab0cc8f09bb23aa4d1e0cb099499516',
    'e17555e20aa539bbc17463961f234124f227e7dbfc171176e5b1014e51bc84f6',
)
FANGGE_NATIVE_PARENT_PAIR = (
    'd1ff50c3b5771791b475b7ec77c2b7496363eebd01ac0183173521d5c5433361',
    '5acbdb74da17927e2fa9f46f2a4cd813dcf170068b0b12972523fbdea43af928',
)
FANGGE_NATIVE_AUTH_PAIR = (
    '75a5378d520fd78d8aa9025a2767caa6f68a09afc8315babe9afae59e4918729',
    '3fa257e3e82594718a6321689ed5106c8f5ee4c6a17a4a21eebb6a58f39c10e8',
)
FANGGE_NATIVE_GROUP_PAIR = (
    '351035c6dd435640bfa0235f7d0cc897f066b621f55e0bdfdaab22ba3b10d21d',
    '65c3fae8e71eb28c6dccaf76f0c5d776377efb5c1bba3a386297abf40d0f810c',
)
FANGGE_ADDRESS_ISOLATED_PAIR = (
    'b3d603436c13f819d9ca6c7275a1b861122f5ae3e2f897ae286d3099581cfba2',
    'a82faf310245c291d20a7bf55a759c02228b23d48126251e90ebe7fa735766ca',
)
FANGGE_BROADCAST_ADDRESS_PAIR = (
    'd2b92bab3130614bf4ef0fca2c5d7cb9018b6027a33160fadbcb62d934130ee8',
    '6a3f620c068e9e5a38ee17c7b99fa7270623b86ae19716aca2573595c8f10c36',
)
FANGGE_ADDRESS_ISOLATED_309 = '026300000309'
FANGGE_NATIVE_OPEN_PAIR = (
    '1b662d0bca36cc1e18fddbb723c4fead3c493f87a9f9aa4368d4184e7a80c9bb',
    'dcf47bb93e9c8f2f5ae0a70127a8b11500eba067340cdfbb7c5b3e682174cdfa',
)
FANGGE_NATIVE_OPEN_INGRESS_PAIR = (
    'b352580717869d90e69a54791000e6d3da18fc9091889fc11ade7d6d51d943cc',
    '705399a6c8f6f5f7502a081aa1eb44a91f54fd8fdde18b6691652a1e6c9e07ce',
)
FANGGE_VENDOR_OPEN_CAPTURE_PAIR = (
    '90071860ddbaa00195a1ad4ae6468e5f587eec23753ef235033e0e543ab798b9',
    '5a1906058f41cb0eb6afd02758c55cd04293aed323061da2b1136ae9de3ff78b',
)
FANGGE_VENDOR_PRECURSOR_CAPTURE_PAIR = (
    'ccd853f7565b2fb6c9ed335e92e6f2fde3eead32980c2ba376312b886de310d1',
    '53a7432af205b6af81b3a80e20ebac977e63e8f3f238a532a83c153afce0aeaa',
)
FANGGE_VENDOR_CONTEXT_PAIR = (
    '7ae73ac5afed10f5d8e2e4bf5bd88e044cd4f1fd9d07366b23c3c548b180dd9d',
    'b3ecf151efb3dbc2f8f8288e703f70bd01f81870619c53e92854a7eea0954670',
)
FANGGE_VENDOR_RADIO_PAIR = (
    '2869e778153a7dab0985eec0a2e980c1ca71bd1057eef1f42699888829e7b8f1',
    'c10a33cfe79d372fdc6de42857f2b8b46520551c0fd630e41f43c1cccfca4183',
)
FANGGE_VENDOR_RADIO_2M_PAIR = (
    '81cdbb4b3572c8227c00af5dc098ca590c82ceb518bb34b720accc95b2a1a804',
    '63a68131dff501893593eb7abd87564c31e4fa79da107cf46ac589ddd63a64b7',
)
FANGGE_VENDOR_INSTALL_PAIR = (
    'a06a434966a3ae59c2c95bacaa7a572caabdb0637f0e04b8f7a1781a1d5e8d1c',
    '9983540d203f52e44f2b631e480d3daf69929f419ba0bdcc970a5337aaf1907d',
)
FANGGE_VENDOR_GUARD_PAIR = (
    '33dfb610d14aa5245e0177c89f9c7ab3576dfe0a543442d7b3c624b043ada312',
    '20044a7b8b9c8801a8e9d8df2a13631a3d26cae5820a142aea64f9ed43ff13b9',
)
FANGGE_VENDOR_MEDIA_PAIR = (
    'e971340c7878de342e0dc6d72b93014685f4044cdc8def66b97568905ca8b264',
    '82173c8f1b78aff52e1b18e1eee840a644fded7b52a9507b3a9a5d51a8a6f2b4',
)
FANGGE_VENDOR_MEDIA_ICB_PAIR = (
    '27312022e33808f403fb6a3228d6a61d524e364739805877d8094e78112b96e3',
    'eb65a37a9870e37b961bf441b25a6b6c6bdf146655b14ae850d0109785e2b749',
)
FANGGE_VENDOR_MEDIA_FLOW_PAIR = (
    '6ca28ee61066312aea0ff06b04301bd48831846a1c66248edfea2ca7781d52b7',
    'e35baba63f3671d79a01f87677c75660524693921f88f422f18ac82e66d27604',
)
FANGGE_VENDOR_MEDIA_REFRESH_PAIR = (
    '0a20699bd9c37b7815d24049d300d4984e8158e6bef761f180f3486849986ce6',
    '274debcbffeb2621b213e758e5b2052f2d52c10a05fd683a51c4fc0c8fa1b327',
)
FANGGE_VENDOR_MEDIA_PARKED_PAIR = (
    'bc2d1fde454e15244700425ed9fe1538d0e5ef7f2d0ff2d01f17e60f7a5659bd',
    'aa0890947033c4305ab0c461534f59c63c461e5ac24ed9be45877a427746598b',
)
FANGGE_VENDOR_MEDIA_START_PAIR = (
    '20af294093b3dd49a847c5d0eeff63384297a188731b6a7b2a6352929452394f',
    'fd1a8391ec4a38d2b421f9946a5cf8e3567bdf0a42f6b4db16512fa364d10a00',
)
FANGGE_VENDOR_MEDIA_TRACK_PAIR = (
    '39d3a3aef92c9e51f84638ec1b56bd4cd9755b899ede4b26e5f9d5948e21f8ab',
    '54cd9e0c4f33c738545865c0aa33cab437611a504a3ff87cd26e59a64af072b7',
)
FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR = (
    'ed4e6dcbf1ca1d49da8831f3f4fe8638647861de30a49c260770ba0256d598d4',
    '667ec74bec32220c6b433381ed25bd7f38629b8dd0d8a0744ec52419eb9604fa',
)
FANGGE_VENDOR_MEDIA_QUERY_START_PAIR = (
    '2d6294d1d3d930ba20985fa4332938851de885010818cc21341a2cb43ada2348',
    'add549d355cd527e9a2558617c527c783949edc2ca7f81cb69fecf2bd1f9a948',
)
FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR = (
    'b0ac72809d5c836c210dc99c8b9b43463f046c590711ebdc3bc1b6c2b47c0964',
    '78bc443212a6d15f23e4b9b2519dbc9bf56c39665fcbbb685855b5d505668899',
)
FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR = (
    '581b8fe328b9b8aaf4e3e26722763f8dc3a3cde9807e65e6b548d5a1b255cceb',
    '0922abdeee5bcea7ca6937280a1352504b5030c882012b5d884d46f248a35783',
)
FANGGE_VENDOR_MEDIA_RX_BASE_PAIR = (
    '73703acdf2c24dd6d968ec28b457f2cf7857b694abf888cc1f0a45b2f3d8fdad',
    '1569bca9d3048b62f3e06bbf24a9dba8d80e4c15bd05d8c08c2d58bc09eec6c6',
)
FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR = (
    'be028bbaaf81bd40bb85b36f77e8e31e70104934fe93416ff499ece5d57ab068',
    'a1eb9769c0b0e7868430b5ba07f4a894733e9929c7548a5c87106f1c09501136',
)
FANGGE_VENDOR_MEDIA_TX_PD_PAIR = (
    'ea0c0a841a2745cadb607dad72140542d6906db279396bfdc4823e695eacc939',
    '7e800d98fa7f2b2ca38d161cbd60887e1853b16b74fc5a4ea40a17a4f2835d41',
)
FANGGE_VENDOR_MEDIA_B2_MAP_PAIR = (
    '8c1895113fe1d26136a4cd3674705f8c3bbc24e9403a34eb4cc33bb80760edfe',
    '25caa54123f143f7d452f01226cd2199bc0d9871fdea489e3bc792f7b29b5c68',
)
FANGGE_VENDOR_INSTALL_CHECK_PAIR = (
    '4eb5353aa17ad9d33dbd1c50739c883064db0d9b114183d74376158f8c46a378',
    'f323fe15b356c822669b0b18fc18abe4f8caa35827312537cde1f7d85b02e04b',
)
FANGGE_VENDOR_LINK_CHECK_PAIR = (
    '4777f95444e4d603bec929b1b14923ec5d1529152802310c57610f1255b8c3fe',
    'c83c03c9083067d8be15fd229874837aab1a69440c9659ee02eae534f15b61d6',
)
FANGGE_VENDOR_IV_LAST_PAIR = (
    'fc92245cb5af841fb7ef7c16a7c035065f3b2ae2fee1314870a4cf498c2de67a',
    '7651f1f39de48950fc8d1c6b7ef806de8eab9e2a4073fedafc4fa34a6b5b218b',
)
FANGGE_VENDOR_TX_RETIRE_PAIR = (
    'd62743acf04a387f4eede51fcf9abb96802ba944c47e19fb4ea9f9bbe73c3a64',
    'e49ac51b2f4cf89f1df65595e0f46ecf86d1f421f7f1405d3b5a25bd08da4e2c',
)
FANGGE_VENDOR_RX_EDGE_PAIR = (
    'bdb2716d5f4b6cabeb9c0d5c4bc0ab68b415adbe4d6a786a5d7ba9bc3df24485',
    '6cb02aa27a3e4a47776921ae9740ad597490424956ac72c90d64d04ed73d3091',
)
FANGGE_VENDOR_AC1_PAIR = (
    '3384694a738decacfa82289eadf393888d83fe2ef710ca93c9e8eb1c66f1f145',
    '82c153716c7d8628e5cc164e84e5f5f695ceb6947512aecdc5e91d89f9b7febe',
)
FANGGE_VENDOR_PARENT_IV_PAIR = (
    '27cb5f1ab97b3f1e1933ce86692d072f2c7f76e43753dfcbd6d52b9bcbbdd414',
    'ccb545d656053596fb43d8f9476edf49ff1f5e783db0f147c09a22b9f13800ab',
)
FANGGE_VENDOR_CCM_PAIR = (
    '4c481dd322555bf2f0fa184426fa820c8d2b9f25a82401118ab6c1f6380892ac',
    'f77355529d83c24a057b6e418495cfa71f9a99c3bff0d2b4dc781df3e29698bc',
)
FANGGE_VENDOR_MEDIA_PAIRS = (FANGGE_VENDOR_MEDIA_PAIR, FANGGE_VENDOR_MEDIA_ICB_PAIR,
                             FANGGE_VENDOR_MEDIA_FLOW_PAIR, FANGGE_VENDOR_MEDIA_REFRESH_PAIR,
                             FANGGE_VENDOR_MEDIA_PARKED_PAIR, FANGGE_VENDOR_MEDIA_START_PAIR,
                             FANGGE_VENDOR_MEDIA_TRACK_PAIR, FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR,
                             FANGGE_VENDOR_MEDIA_QUERY_START_PAIR, FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR,
                             FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR, FANGGE_VENDOR_MEDIA_RX_BASE_PAIR,
                             FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR, FANGGE_VENDOR_MEDIA_TX_PD_PAIR,
                             FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, FANGGE_VENDOR_INSTALL_CHECK_PAIR,
                             FANGGE_VENDOR_LINK_CHECK_PAIR, FANGGE_VENDOR_IV_LAST_PAIR,
                             FANGGE_VENDOR_TX_RETIRE_PAIR, FANGGE_VENDOR_RX_EDGE_PAIR,
                             FANGGE_VENDOR_AC1_PAIR, FANGGE_VENDOR_PARENT_IV_PAIR, FANGGE_VENDOR_CCM_PAIR)
FANGGE_VENDOR_CRC_PAIR = (
    '296ab6ec8b5031817fe410c4dfc8aff6efe99f2f8af051399ba900ddad495fbd',
    '6ff2a70a0fa2bf8a433f62a0cfee12920491de3d6008b62a31e15274f81bbe31',
)
FANGGE_VENDOR_B0_REVERSE_PAIR = (
    '3d8322ac8097a523f859959ffef01474420c51c5b276a830fd0976972ca456e4',
    '6d51d72ab71850a8bd2ede58973ee7309f0f11c37ae93e698e961ad2c57b25b9',
)
FANGGE_VENDOR_B0_ISOLATED_PAIR = (
    '57bb883f10954bacd68a47bd47c693868f83fff5783800b78075a9dbddd10e61',
    '01bdd86fbdd168d3c5e9a352a8143e01287bdf97d18bd2b8e03169a7ae2cac3b',
)
FANGGE_VENDOR_B2_ISOLATED_PAIR = (
    '9951168f38bddb9ac730d4c0792726bf694accb68285666cd0deb41346b0849c',
    '005489885e2a93a0c892cbd560cf50d1067e9d72dd61264f6147d87ad5681f57',
)
FANGGE_NATIVE_OPEN_REVERSE_PAIR = (
    'b0807f1b47791aa6148932a5fce1e3deb1efcb50399855911b8b6ca2c21eac5e',
    '80eb804e1a13703e2a8dfda5ff536dcc386fef33ffcb8b28c1ec3a29b5fec811',
)
FANGGE_NATIVE_OPEN_PAIR_OWNER_PAIR = (
    'cd35e1c110ac2365f8e0c0e57a0070c2ecbb0e002f14bcee3f0bc64c506428ef',
    'a4e3015a0cb868d86cd3c246333b25b71449af7c3586687c183f9067299fd6c6',
)
FANGGE_NATIVE_OPEN_PRE_BIND_PAIR = (
    '6b07dca5cce7bbbda9f743d90283ca6469592089f6d630619c9067ce15789066',
    '90d5ec4cc1895045163b1997d287dd33a8b0273b8cdd4e7784b01c77abbc727e',
)
FANGGE_NATIVE_OPEN_FRESH_PAIR = (
    '7ad1032737d8631d0eca29fea62044044955bd5507faaf2b4238a6c54bb832e4',
    '65e13988237c95020eb994e3b16231b72d239896d46d19a6ffd492254445968f',
)
FANGGE_NATIVE_OPEN_FEATURE_PAIR = (
    '5165342ab89d37d3ae70db1f373904fd484b18944b71524798b2a3c30a2c0be6',
    'c1512ad2e46ab59a50caef38590c4b543d21a440c5061a7d7e6d18ba7fc9e857',
)


def peer_announcer_identity(signed_sha256, package_sha256):
    """Match a single frozen node-2 discovery build and its own FWPKG."""
    pair = (signed_sha256, package_sha256)
    if pair == FANGGE_VENDOR_OPEN_CAPTURE_PAIR:
        return 'FangGe protected passive 309 T with bounded vendor OPEN ingress capture'
    if pair == FANGGE_VENDOR_PRECURSOR_CAPTURE_PAIR:
        return 'FangGe protected passive 309 T with bounded vendor precursor ingress capture'
    if pair == FANGGE_VENDOR_CONTEXT_PAIR:
        return 'FangGe protected 309 T with owned vendor proposal context'
    if pair == FANGGE_VENDOR_RADIO_PAIR:
        return 'FangGe protected 309 T with conditional B0/B2 radio comparison'
    if pair == FANGGE_VENDOR_RADIO_2M_PAIR:
        return 'FangGe protected 309 T with conditional 2 MHz B0/B2 radio comparison'
    if pair == FANGGE_VENDOR_INSTALL_PAIR:
        return 'FangGe protected 309 T bmic B0/B2 empty ISO installation with first-map guard'
    if pair == FANGGE_VENDOR_GUARD_PAIR:
        return 'FangGe protected 309 T bmic B0/B2 empty ISO installation with first-map guard and first failure trace'
    if pair == FANGGE_VENDOR_MEDIA_PAIR:
        return 'FangGe protected 309 T bmic B0/B2 reciprocal control and 320B/10ms PCM follower'
    if pair == FANGGE_VENDOR_MEDIA_ICB_PAIR:
        return 'FangGe protected 309 T bmic 320B/10ms PCM follower with RX_BOUNDARY and RX_LENGTH'
    if pair == FANGGE_VENDOR_MEDIA_PARKED_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with parked ingress evidence'
    if pair == FANGGE_VENDOR_MEDIA_START_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with parked ingress and early START AS refusal'
    if pair == FANGGE_VENDOR_MEDIA_TRACK_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with per-event RXPD classes'
    if pair == FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with B2 control wake and FIFO timestamps'
    if pair == FANGGE_VENDOR_MEDIA_QUERY_START_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with passive START cancellation and association timing'
    if pair == FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with native RX timestamp evidence'
    if pair == FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with GFSK 2 MHz child centre intersection'
    if pair == FANGGE_VENDOR_MEDIA_RX_BASE_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with GFSK 2 MHz child centre intersection and RX_BASE'
    if pair == FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with GFSK 2 MHz RX_BASE and MAP_INGRESS'
    if pair == FANGGE_VENDOR_MEDIA_B2_MAP_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with GFSK 2 MHz B2_MAP and TX_PD'
    if pair == FANGGE_VENDOR_AC1_PAIR:
        return 'FangGe protected 309 T RX_EDGE with one cold AC1 suite comparison'
    if pair == FANGGE_VENDOR_CCM_PAIR:
        return 'FangGe protected 309 T AC1 with masked CCM selectors and post-retirement PD samples'
    if pair == FANGGE_VENDOR_PARENT_IV_PAIR:
        return 'FangGe synthetic 309 T AC1 single-member installed parent input diagnostic'
    if pair == FANGGE_VENDOR_RX_EDGE_PAIR:
        return 'FangGe protected 309 T 320B/10ms IV_LAST follower with TX_RETIRE and bounded RX_EDGE'
    if pair == FANGGE_VENDOR_TX_RETIRE_PAIR:
        return 'FangGe protected 309 T 320B/10ms IV_LAST follower with bounded TX retirements'
    if pair == FANGGE_VENDOR_IV_LAST_PAIR:
        return 'FangGe protected 309 T 320B/10ms B2_MAP follower with IV-last setup and paired link checks'
    if pair == FANGGE_VENDOR_LINK_CHECK_PAIR:
        return 'FangGe protected 309 T 320B/10ms B2_MAP follower with paired link checks'
    if pair == FANGGE_VENDOR_INSTALL_CHECK_PAIR:
        return 'FangGe protected 309 T 320B/10ms B2_MAP follower with owned setup readback'
    if pair == FANGGE_VENDOR_MEDIA_TX_PD_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with GFSK 2 MHz MAP_INGRESS and TX_PD'
    if pair == FANGGE_VENDOR_MEDIA_REFRESH_PAIR:
        return 'FangGe protected 309 T 320B/10ms follower with bounded OPEN reprojection'
    if pair == FANGGE_VENDOR_MEDIA_FLOW_PAIR:
        return 'FangGe protected 309 T bmic 320B/10ms PCM follower with bounded raw RXPD observations'
    if pair == FANGGE_VENDOR_CRC_PAIR:
        return 'FangGe protected 309 T with conditional B0/B2 CRC readout'
    if pair == FANGGE_VENDOR_B0_REVERSE_PAIR:
        return 'FangGe protected 309 G with one owned vendor B0 and no media'
    if pair == FANGGE_VENDOR_B0_ISOLATED_PAIR:
        return 'FangGe protected 309 G with one vendor B0 on isolated address 026300000309'
    if pair == FANGGE_VENDOR_B2_ISOLATED_PAIR:
        return 'FangGe protected 309 G with owned vendor B0 and B2 on isolated address 026300000309'
    if pair == FANGGE_NATIVE_OPEN_FEATURE_PAIR:
        return 'FangGe protected native OPEN node2 role G, known peer fresh pair eeef339b8d5c, feature RX trace'
    if pair == FANGGE_NATIVE_OPEN_FRESH_PAIR:
        return 'FangGe protected native OPEN node2 role G, known peer fresh pair eeef339b8d5c'
    if pair == FANGGE_NATIVE_OPEN_PRE_BIND_PAIR:
        return 'FangGe protected native OPEN node2 role G, pairing before audio bind, peer eeef339b8d5c'
    if pair == FANGGE_NATIVE_OPEN_PAIR_OWNER_PAIR:
        return 'FangGe protected native OPEN node2 role G, 309 initiates pairing, peer eeef339b8d5c'
    if pair == FANGGE_NATIVE_OPEN_REVERSE_PAIR:
        return 'FangGe protected native OPEN node2 role G peer eeef339b8d5c'
    if pair == FANGGE_NATIVE_OPEN_INGRESS_PAIR:
        return 'FangGe protected passive native OPEN node2 peer eeef339b8d5c with LLCP ingress trace'
    if pair == FANGGE_NATIVE_OPEN_PAIR:
        return 'FangGe protected passive native OPEN node2 peer eeef339b8d5c'
    if pair == FANGGE_NATIVE_GROUP_PAIR:
        return 'FangGe protected parent and negotiated group IDs node2 peer eeef339b8d5c'
    if pair in (FANGGE_ADDRESS_ISOLATED_PAIR, FANGGE_BROADCAST_ADDRESS_PAIR):
        return 'FangGe protected parent node2 with isolated test address ' + FANGGE_ADDRESS_ISOLATED_309
    if pair == FANGGE_NATIVE_AUTH_PAIR:
        return 'FangGe peer-initiated protected Controller parent node2 peer eeef339b8d5c'
    if pair == FANGGE_NATIVE_PARENT_PAIR:
        return 'FangGe authenticated Controller parent observation node2 peer eeef339b8d5c'
    if pair == FANGGE_SINK_CONFIG_PAIR:
        return 'FangGe authenticated duplex PCM configuration node2 peer eeef339b8d5c'
    if pair == FANGGE_SOURCE_IDENTITY_PAIR:
        return 'FangGe authenticated reciprocal source identity node2 peer eeef339b8d5c'
    if pair == FANGGE_SOURCE_CONFIG_PAIR:
        return 'FangGe authenticated source CONFIGURE node2 peer eeef339b8d5c'
    if pair == FANGGE_PASSIVE_MTU_PAIR:
        return 'FangGe peer-initiated MTU SSAPS responder node2 peer eeef339b8d5c'
    if pair == FANGGE_RESPONDER_PAIR:
        return 'FangGe SSAPS responder node2 peer eeef339b8d5c'
    if pair in FANGGE_QUERY_PEERS:
        return 'FangGe query server node2 peer ' + FANGGE_QUERY_PEERS[pair]
    profile = json.loads((ROOT / 'tools/ws63_audio/configs/device-server-query.json').read_text())
    if profile['source_commit'] != 'f4cd0eaeccb016180056ef7ecea5e29dcb7172ce':
        raise ValueError('unexpected standard discovery server revision')
    servers = [entry for entry in profile['images'] if entry['node'] == 2]
    if len(servers) != 1 or profile['application_begin'] != BEGIN:
        raise ValueError('expected one server in the application partition')
    files = servers[0]['files']
    if pair != (files['ws63-audio-sign.bin'], files['ws63-audio-app.fwpkg']):
        raise ValueError('discovery server image and FWPKG do not match a frozen pair')
    return 'f4cd0eae node2 standard advertising and SSAP query'


def peer_announcer_interval(signed_length):
    end = BEGIN + ((signed_length + 4095) & ~4095)
    if not BEGIN < end <= REPAIRED_END:
        raise ValueError('server exceeds the backed-up application interval')
    return BEGIN, end


def peer_announcer_metadata(image, package):
    signed_sha = hashlib.sha256(image).hexdigest()
    package_sha = hashlib.sha256(package).hexdigest()
    identity = peer_announcer_identity(signed_sha, package_sha)
    begin, end = peer_announcer_interval(len(image))
    return dict(peer_announcer=True, image_sha256=signed_sha, package_sha256=package_sha,
                application_begin=begin, application_end=end, candidate_and_package_contract=identity)


def peer_announcer_contract(image, package):
    receipt = peer_announcer_metadata(image, package)
    return receipt['application_begin'], receipt['application_end']


def prepared_precontrol(before, boot_id, actual):
    """Select the original quiet precontrol; cleanup may also have a postcontrol.

    No media attempt is eligible, and every original record remains retained.
    """
    records=before.get('captures',[])
    if ([c.get('label') for c in records] not in (['pre'],['pre','post']) or
        not all(c.get('complete') is True for c in records) or
        before.get('boot_id')!=boot_id or before.get('actual')!=actual):
        raise ValueError('prepared precontrol identity/configuration mismatch')
    pre=records[0]
    if hashlib.sha256(Path(pre['local_path']).read_bytes()).hexdigest()!=pre['summary']['sha256']:
        raise ValueError('prepared precontrol bytes changed')
    return pre


def program_309(image, output, *, restore=False):
    """Caller must first establish exclusive ownership and old-resource quiet.

    One existing SWD flash-driver transaction; never retries or kills it. Exact
    full-range readback must equal image+erased padding. No startup/NV/eFuse raw
    writes. Do not use this to bypass a failed native-retirement gate.
    """
    image, output = Path(image).resolve(), Path(output).resolve()
    data = image.read_bytes()
    digest = image_contract(data, restore)
    if not output.is_relative_to(ROOT/'artifacts/ws63-audio'):
        raise ValueError('new audio artifact output required')
    output.mkdir(exist_ok=False)
    hs = ROOT.parent/'hs-openocd/output/openocd-linux-x64'
    script = output/'program.cfg'
    readback = output/'application-readback.bin'
    script.write_text('source [find jlink.cfg]\nadapter serial 23121309\nadapter speed 4000\n'
        'gdb_port disabled\ntcl_port disabled\ntelnet_port disabled\n'
        'reset_config srst_only srst_nogate\n'
        f'set WS63_FLASH_BACKUP_DIR {{{output}/flash-driver-backups}}\n'
        'source [find ws63.cfg]\ninit\npoll off\nreset halt\n'
        f'flash write_image erase {{{image}}} {BEGIN:#x} bin\n'
        f'verify_image {{{image}}} {BEGIN:#x} bin\n'
        f'ws63_ap1_dump {{{readback}}} {BEGIN:#x} {END-BEGIN:#x}\n'
        'reset run\necho RF_RESET_COMPLETE\necho RF_CPU_STATE=[WS63.cpu curstate]\nshutdown\n')
    command = [str(hs/'openocd'), '-s', str(hs), '-f', str(script)]
    state = dict(serial='23121309', image_sha256=digest, image=str(image),
                 restore=restore, application_begin=BEGIN, application_end=END,
                 command=command, terminal=False, no_raw_startup_NV_efuse_write=True)
    def save():
        (output/'metadata.json').write_text(json.dumps(state, indent=2)+'\n')
    save()
    with (output/'openocd.log').open('xb') as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        state['pid'] = process.pid
        save()
        state['flash_exit'] = process.wait()
    state['terminal'] = True
    save()
    text = (output/'openocd.log').read_text(errors='replace')
    state['reset_exit'] = 0 if state['flash_exit'] == 0 and text.count('RF_RESET_COMPLETE') == 1 and 'RF_CPU_STATE=running' in text else -1
    if readback.exists():
        actual = readback.read_bytes()
        state['readback_sha256'] = hashlib.sha256(actual).hexdigest()
        state['exact_range_matches'] = actual == data+b'\xff'*(END-BEGIN-len(data))
        readback.chmod(0o600)
    save()
    if state['flash_exit'] or state['reset_exit'] or state.get('exact_range_matches') is not True:
        raise RuntimeError('309 application/reset/readback incomplete; retain state, no retry')
    return state
