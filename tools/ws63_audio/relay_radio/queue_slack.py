"""Audit QUEUED-to-collection slack on a selected two-START boot.

Input dictionaries are from the existing periodic, STOP and native credit readers.
No reconstruction of unsaved tickets, admission threshold or radio verdict.
"""
from bisect import bisect_right
from hashlib import sha256
import re


LIMITS = (250, 500, 1000, 2000)
UINT32_MAX = (1 << 32) - 1
FIELDS = b'parent slot stream valid invalid min_us max_us'.split()
UINT = rb'(0|[1-9][0-9]{0,9})'
ROW = re.compile(rb'^\[AUDIOPCM\] QUEUE_SLACK version=1 ' +
                 b' '.join(k+b'='+UINT for k in FIELDS) +
                 rb' bins=' + b','.join([UINT]*5) + rb' overflow=0 irq=0\r?\n', re.M)


def check(ok, reason):
    if not ok:
        raise ValueError('QUEUE_SLACK '+reason)


# One producer revision per archived build, in this exact source order.
PRODUCERS = (
    ('7c19e15612fbdacb7e73421c8fb8fe3660bda9e1d1a9d1cd82982bb9a492751d',  # RESERVE
     '3a40f16f0823a8e49f0bc0919573da8d36ecf9cc79dacd79ff7b4e5014ba10f4',
     '94cfd8b7a8060089807db7888b8ef7deced3ce48206963ec58fde36d6589e312'),
    ('0582e3b8fed35d10058afddde29c2bcca7cf21c5d2e0ddc5cc238df431e8b34b',  # WINDOW
     '34eeb82ce02ae67f6885bf4388c79df6bcd54bd7971ac0c98b37443412418255',
     'a7191ed592b9098071436253cf9e7aa7c3318aa35dda2f0b8a4cf6c3ef556a85'))


# TURN adds a bound early-claim check in the timing adapter. A compatible
# report format is not permission to mix a different publisher with it.
TIMED_PRODUCERS = {
    ('532394db35368959c0f3e74424906eda10ce8e6605862d442d86ea0d33cabda2',
     'f6cdd0b9c9698ccbb02f37bc3dc24693b30014225e6101a686569893b2f71045',
     'a7191ed592b9098071436253cf9e7aa7c3318aa35dda2f0b8a4cf6c3ef556a85'):
        '9fdc000c91d84e647573b55f6326e7d02ea592a818b1a5766d4b94ef66800d65',
    ('0582e3b8fed35d10058afddde29c2bcca7cf21c5d2e0ddc5cc238df431e8b34b',
     'e71eda621b1081827adfcb86933fbd9208408829fde58fa21f8268048029dcca',
     'a7191ed592b9098071436253cf9e7aa7c3318aa35dda2f0b8a4cf6c3ef556a85'):
        'acc7b1db60b4f72dd9451d1ce5f774d7abd0abee0cb218417ca69169d09d4bd1'
}


# D2a only. One coherent producer, including its changed playback core.
BALANCE = {
    'app/audio_control.c': '4e42cfa8ff616c6c025401e5a34e4314993e072a55abf68ca538f8e938b2820c',
    'app/audio_pcm_endpoint.c': 'c848ec037eb66634295e6982de547d0eb56fbdf8193bbdcfcb129afd981a1b22',
    'app/audio_service_session.c': 'fe24982396272a5ca6e110363ea648ebccb284d80f04331a78f3dc06eba74f8b',
    'app/audio_service_session.h': 'af71344c6aad7a5810f020f484a7187eb63b40dfd7a689d75c5d70a2f198e283',
    'core/audio_core.c': 'ac3c60d924ae3f8405429b43d7438471368f1ef0fa0bf02a8a7c0571ba2d3caa',
    'core/audio_iob_collect.c': 'a7191ed592b9098071436253cf9e7aa7c3318aa35dda2f0b8a4cf6c3ef556a85',
    'core/audio_periodic.c': '3b40cf43ee8335c888689220abc4137b3ee76535507bb3817c8e3b4e5eefde25',
    'core/audio_ws63_profile.h': 'b97484be5c9bb627b4ace35ab2f39c120948d612589228a1bc8c78709cbd3657',
    'include/ws63_audio_backend.h': '5c99f394de59ab8923ec8fe8840fee3f20c1b33940809b2b22a6109b93b547a0',
    'platform/ws63_native_iob.c': '3a3492419261a7c3cba3c5d85f817132c073a503669bad7b0987b5334597a647',
    'platform/ws63_native_work.c': '610d919033d2151aa89eb7c7a1d77fbfa04620f19c03abda8d45f58e0f77a296',
    'platform/ws63_service_channel.c': '2dbeefd4d03971a5b66de67c6c0715c5aea4b488585f38ba382eaf87df17b181',
    'platform/ws63_service_channel.h': '8a50652d137427a405101dc3b1583605f790c3bdfd13096b7032019e9259b83f',
    'platform/ws63_service_timing.c': '87cbd9e96b7e4ea2649ae7a2bd0c249746c51e166a541ade6ef989774a238efc',
    'platform/ws63_service_timing.h': '77dd9b0ec8aaebceec3f429dc0b1207326ff6810b3f6ce8f1b243183d1eb803b',
    'platform/ws63_turn_trace.h': '2891a66fcf9f9065d58cddc3a240dce61442875269a5c0f756d71d9674a211fe',
}
PUBLISHERS = ('platform/ws63_service_channel.c','app/audio_service_session.c','core/audio_iob_collect.c')
# D2b only. Bind to the frozen source and both manifests before replay.
ADVANCE_COMMIT = '3360cbf513fb8e43640d72977cf50a86987758b8'
ADVANCE = {**BALANCE,
    'app/audio_service_session.c': '19503bf2dc24efef743dced0e1b00a913af0474ddfb012ab0c4d7d48661a999d',
    'core/audio_iob_collect.c': 'df47676682b767944747aa48b8282ea70188d181fe1d470777c625b986fcf78e',
    'core/audio_periodic.c': 'bc634f1be552230ab0a6ab4468d76fc30ca91b2195731f90c150208e5beaaabb',
    'core/audio_pcm.c': '5aa7f97552304beead3821a77a081462ddbf97ded7337914f2ad6a46e30163c3',
    'platform/ws63_service_channel.c': '64a35256a434d38d39d9e8cf7f29d713d84e0cdb13d188992646700214eab09b',
    'platform/ws63_service_channel.h': '9ac0c82577254be007ae629d97ab14c78747c7791e0f5688c9042542b0e444f2',
}
# D2c includes the stack-owned playback pass in the endpoint header.
AUTHPLAY_COMMIT = 'd9b30a4934283fb7447c157c6b2f86fc76941aff'
AUTHPLAY = {**ADVANCE,
    'app/audio_control.c': 'c5be2b32255c848f7a84b8cd640980513e5ddbb7351b3d009597dfe8811f5d9f',
    'app/audio_pcm_endpoint.c': 'c226f52ccbcf8367c095a6b81a72058a0135ba7d96b192aba3d51d34c819b8a0',
    'app/audio_pcm_endpoint.h': '6a946f5157ef852c55e708e0943edb4a71afd0ae13eeb1d7b3a9138712589837',
    'app/audio_service_session.c': '9ca3075f7cc2f01efe96718ac91bf96f1be376ff6a0657aced05a92d7b4d657b',
    'app/audio_service_session.h': '98957c3cd9c3eb1eccd01c68c2d4d638b31fc7e01d14083468ccdc5c9a0a4a23',
    'platform/ws63_service_channel.c': '79dcfe3ac7d128a30764ff15c19572fba47b3b3ac472bc0e9194f5390a5663f8',
    'platform/ws63_service_channel.h': '6526959ce9a5e5f306dd7eb393e144091601c735e5668bebc3e69c4d5e636f05',
}

# D2d emits an additional TAIL_PLAY record, never folded into AUTH_PLAY.
TAILPLAY_COMMIT = '2dee49d2dcf676e0be2077bdc22c24423bcfc51c'
TAILPLAY = {**AUTHPLAY,
    'app/audio_control.c': '3395de3ef8643fd85100745f2bd6708af95732a8ceacf6eade10dc8831d209f0',
    'app/audio_service_session.c': 'ba68d562ccb20c0ce300c416590607a821a44cda481ab5b8f9004b28c25781da',
    'app/audio_service_session.h': '4c1276d84755c80a6c6f3be8cc2dfd0b788bfe13dcdfec0fc326cdac52850559',
    'platform/ws63_native_work.c': 'a2ae3058f156300e88d8ca91e0ffb8b60e82f05b72a3e1656ff344095215bdfa',
    'platform/ws63_native_work.h': '9193d0581374f1ced6a2d45848e1a617fb0d36ed3b5b65248f1c7e08ddbfa0ab',
    'platform/ws63_service_channel.c': '7ecdbb3e8c8629170fcb183d906619ec94d9ff81f1647353be5038b6a1feec4c',
    'platform/ws63_service_channel.h': '3778b76db4d76a427b1a7bdd45140189f93cf073fbe9e957d685eddc3f6d7e9f',
}

# Same two consumption checkpoints. Pin the core scan and context layout.
FASTPOLL_COMMIT = 'f44bb17646b4aeb993d9fdc99b50d2e8941765f6'
FASTPOLL = {**TAILPLAY,
    'core/audio_core.c': '29faf23df896a7aab030a717dcbe37e4e1037990d5bbb0c4befd8561325b507b',
    'core/audio_internal.h': '74a0283bf93623f0720368bdd5bbb8b4c85f84a09dab694926c45ee116848086',
}

# Pending old-axis TX and first same-head deferral require both producers.
OLDTURN_COMMIT = 'eee9f3ceb287799618de04600b435acc40d648ea'
OLDTURN = {**FASTPOLL,
    'app/audio_pcm_endpoint.c': 'f96f9737896fac8f0170a652177ba48de962c6459563ac886bd1f00886e098d6',
    'app/audio_service_session.c': '3de0aaeec6421a27ea62a7720e4fea5797ce9eae619756c8c428fcb489bbeeff',
    'app/audio_service_session.h': '566414dfeaa4ba34dcd4e556b55e9f1f955edb1645aab87104dd19c6b73b562d',
    'platform/ws63_native_iob.c': '77385f0855735aea287d7061a6314da8add0ae1ea2b4345b8db7f6f9f0ddd72e',
    'platform/ws63_native_iob.h': 'c437308cbeee76b4797e526ba53312fda33ec1b04c468b024dbf5ee02a8a0911',
    'platform/ws63_service_channel.c': '8afc55a02d240d63395bffc09ee3131b9bee10fc44155549ee1bf8c55851a9c1',
    'platform/ws63_service_channel.h': '622a309aabd86ce0417fbb2040f16816668a726f00a05e44a1f11a10fc6f823b',
    'platform/ws63_service_timing.c': '5fcd43de5f8d597fbedd03aa8c1a03f9051b4b556cf5cc45e4f446329806aac5',
    'platform/ws63_service_timing.h': '4eda274139bcf7addafdc0f433e27afe06ddc6cbba5da03dcabe43fab69be7ce',
    'platform/ws63_service_update.c': 'a4f7ffe59d7db0c479dfbc341f5fbe9ecaa3dcf482c44a59d0a76993bd7d85c6',
    'platform/ws63_service_update.h': '5022fdb5c60feeb75af880a3493af2c81a72310bccef8b536a08cd205727dc45',
    'platform/ws63_turn_trace.h': 'e28d4c072c0791295728b93f27d9beb6af9a2fbd4eeea12f20c4731ed639cb42',
}

# Fixed source commit, UTC day, UART layout and complete producer pins.
RXGAP_COMMIT = 'eba1e6ed311a77732a4c46a41395be56d0ce43a4'
RXGAP = {**OLDTURN,
    'app/audio_pcm_endpoint.c': 'b910fc99901f1d3eb6bbbc9e1ac45d75a370b6fb969d3b5458546cdae1959b53',
    'app/audio_service_session.c': '675b010619a414b95f4f6e6357f531e5f870fa6cd7c5053143db77a72e7b1a12',
    'app/audio_service_session.h': '073c122f811d66fab05848004b623b5639a19be52aa15ccd83b1a1d617db5d95',
    'platform/ws63_native_work.c': '2f732c11e9443b9bb111f9218679e17bfd5b5863fab402c57b4915859c67ed9f',
    'platform/ws63_native_work.h': '980fe4a55d4deaaac416bcd564a8e744d3da1b778ce830a567e4918f1a5937ba',
    'platform/ws63_service_channel.c': '0ccc2cfd4d5dcc36ccf019e95187c2841b2343c1176dbb12132e7d58934f80ca',
    'platform/ws63_service_channel.h': 'ab7ff6a327bfcdde63df94ed91d4114b0fb703a926c1f03bd7ba493407c3496b',
    'platform/ws63_service_timing.c': '47d10935aa44cb1374bb8931e519b54db8dee4ffdfb86f163e2471d13ae39da9',
    'platform/ws63_service_timing.h': 'e69e790a82388ae418bdf4f286c8d4befb29ef331f3dcb4d99b39744cb6e2809',
    'platform/ws63_turn_trace.h': '66e1b29349b7ab7d408129e893512c2245f12078e00ea5d5881186dd267bca59',
}


REJOIN_COMMIT = '181ba0291384eca61781563796b22ce27ac523be'
REJOIN = {**RXGAP,
    'app/audio_service_session.c': 'c02702ff40adca0551276bf33fce169922da5b20895373e34722eca97b0d800a',
    'platform/ws63_service_channel.c': '940b023eebcc89f50c9a6f473b6690e8f06f1fa0df79695f1509741179b06722',
    'platform/ws63_service_timing.c': 'c1b5751b546cc9ee52750eb1f95bd0532a5054a26060d71ce79b2ef5fe5d4ff8',
    'platform/ws63_service_update.c': '79d8525eb34f7f9b178c38a751516e6debac9362f7158bd28d261f95dbb07f0e',
    'platform/ws63_service_update.h': '592ba794f0705694731481047b35f0d749270b8dc7a61016e48e5ab004f90e20',
    'platform/ws63_turn_trace.h': 'edc6f1b20b373e164e33877cedcb1eed808e447a96632e3598694cc2ef243b14',
}


REANCHOR_COMMIT = '4c3089f83779583e507bd15feb574114fb7cb023'
REANCHOR = {**REJOIN,
    'app/audio_control.c': '543d4eaa327427808a8a1cb78a8127f9a8256dac02818827ffa0f187e806b398',
    'app/audio_service_session.c': '268bf740c5e7d55c3d038d5a0b15028c61836a5a48040a0473691fb55a687184',
    'platform/ws63_native_work.h': '3b07f445b555c8d8bd7cc40c2420180065863dcd2bdfde950739e7272d5d349d',
    'platform/ws63_service_channel.c': '6274b09a2c4df9ac065d304ab92e7789205de2be96d37c2cdaf5c51228db2ff3',
    'platform/ws63_service_channel.h': '55982e71a128e2721aa337c3bfcf9ffa96faa8babe850870cd98e32629095a24',
    'platform/ws63_service_timing.c': 'f6e0c82bdca0cbe81a055f6e203c96bebe6b2d8348be9d96ff3bac015c546592',
    'platform/ws63_service_timing.h': '0e7e8c29a77aff2368f3eb38d47c8c9ff16544acefe1d7e804afff2f99ee22f3',
    'platform/ws63_service_update.c': '0bf8fa527e0aadf3a7ad16c153f0000484b1706d656789d5c5cb33fcfa25be55',
    'platform/ws63_service_update.h': '829a29fdafa47ef12e86af8a8da6464ed49013f01b11e921adc202dd3ce1555a',
    'platform/ws63_turn_trace.h': '222ba39b54a5d1f3a275fbb5908f2cecf64bd8f60d9c3e10c9b0f63ec9feffc0',
}


QUIETLOCK_COMMIT = '80ca246b137d8d11d4ac06861ec341c64e3326a7'
QUIETLOCK = {**REANCHOR,
    'app/audio_pcm_endpoint.c': '5ecab39e6137d121701b0c38dc77330f38665a1c419c91c2fd2dcb6b987d1f7c',
    'app/audio_service_session.c': 'ba367f3d8515a7b264adb9c1875590ed0d579ce11bbceda25f97a53570047632',
    'app/audio_service_session.h': '2047df3673b2d4f085a8f8c8acb59c46a210b3cf45a198f53195b541de303cc5',
    'platform/ws63_service_channel.c': '263b2718d0ca824882f3e1f614f219f95b54b07d8802f98106204f1cc1ad0a1f',
    'platform/ws63_service_timing.c': 'c4dfeeb796b311622a13a5a62ba462bb85ac5e571828e703f1e1fb94824f76e5',
    'platform/ws63_service_timing.h': '458f540a3e9845511d26125aecabf9e58cfe7acc418f626f3a1c7578336c45b9',
    'platform/ws63_service_update.c': 'a0eb901dc56036f18f51cc81cbe195bb606e95d827cb13186c17ff7bbc1c7303',
    'platform/ws63_service_update.h': '5e85ff9e165b80e55a91ea1e0a3a3a245d075400529aedf6939000676cfab2bd',
}


PHASELOCK_COMMIT = 'e59e4a404f21baaf16f7a683739d4f01d2ee76c9'
PHASELOCK = {**QUIETLOCK,
    'app/audio_pcm_endpoint.c': '87427777cd39706cd921f52fbddb1ed2d1b76271f6ac5e72eacfec2fea15cf61',
    'app/audio_service_session.c': '098c76973152822222b14d2425bd4daae434968c251feebf04d303040ef29ec8',
    'platform/ws63_service_channel.c': '9a316f055a2096fea694b0e00bcfd8069d9c2ef9550ccce08198cc34dc6b6b26',
    'platform/ws63_service_timing.c': '99f7ee7e46b5ea7dfc5cfc7725e64338d6a213b1c08ebaa06910e6f0f70631ee',
    'platform/ws63_service_update.c': '0bf8fa527e0aadf3a7ad16c153f0000484b1706d656789d5c5cb33fcfa25be55',
    'platform/ws63_service_update.h': '829a29fdafa47ef12e86af8a8da6464ed49013f01b11e921adc202dd3ce1555a',
}


ROLELOCK_COMMIT = '1cea7ea577c658b59802d3d1255fb5e94d786df1'
ROLELOCK = {**PHASELOCK,
    'app/audio_pcm_endpoint.c': '5ecab39e6137d121701b0c38dc77330f38665a1c419c91c2fd2dcb6b987d1f7c',
    'app/audio_service_session.c': '147949f661afad7536b9c055b19b7f99a498e0fe27f6cbb5c2996c74b7e60273',
    'platform/ws63_service_timing.c': 'c4e01c1287113d8d2a75a9c898ed154fac98f446f1a56fb329da208a2978b3f0',
}


PRELOCK_COMMIT = '9114433f29757579cef229be2457bf3e560e8d4b'
PRELOCK = {**ROLELOCK,
    'app/audio_service_session.c': 'eff9d64a963f16183c6d725d210f75efaffa3f0b452eaf3c4d3b295ba3013dd2',
    'platform/ws63_service_timing.c': 'd37e071f6228ca90c8360acab7ef2af08e7495fff22c7564441f723919359c99',
    'platform/ws63_service_timing.h': '435ead0231306731e7860eed8d197276745b4ce95e816c1985c6066ff28ae31a',
}


UPDOPEN_COMMIT = 'c1b2b9839b1c308bb4c6457fddb97ef33a6b8341'
UPDOPEN = {**PRELOCK,
    'app/audio_service_session.c': '179507dd0f70164d18658907f7d792ec4d6c95a7b1f9098c4db91b0b84f4b949',
    'platform/ws63_service_timing.c': '0a73e33edc3936fff5a8a9a2fd20fc4b3d51c229b7e096272e0657643dd9b807',
    'platform/ws63_service_timing.h': '4709b3c22c1b7b6620f0e3ccd022890c7d3a116ee4dc56f93afce268c2501e16',
    'platform/ws63_service_update.c': 'b0a23e9e3df9662c1ad91a8687636066b2303ae033c9bd5a785a0be4dfabc55b',
    'platform/ws63_service_update.h': '08f80b752b2563805389ab3422b2eda4e6e0246ca887962eef2b9a5cd7186cad',
}


DUETURN_COMMIT = '24875a8dadb39d42c46149cabc53204c9ba57012'
DUETURN = {**UPDOPEN,
    'app/audio_pcm_endpoint.c': 'f1622233f7c00605229b2cf298675b1ffbd10467bc278df07b956086f6129447',
    'app/audio_service_session.c': '9d4b2f473f19b5727bfe304c8b7bda034109caae3980427fa846734617d627fc',
    'platform/ws63_service_channel.c': 'd80f6b67e55eafc6c8e873f74e9f600e600993a41db768adeba37f98dd0d2216',
}


MERGETURN_COMMIT = 'd99f2dc08da84ef72d3121bac8b3efa29dfecb77'
MERGETURN = {**DUETURN,
    'app/audio_control.c': '1c53b2f85c8a1509a1c18e87348af5380cc6bf7e45e4529dfd6a859981528513',
    'app/audio_pcm_endpoint.c': 'ab78c8456628be56abf59b9f2967ac3cbc74aa2771ec3181c628df376b0cc4e7',
    'core/audio_core.c': '67a346eed8d8b12a6f9889cea6bfe25d4fc95c43251282192e8180db0326f0cd',
}


OPENWAKE_COMMIT = '6a2184fffbf7ce06fe6a2fccdbad40a538a456ae'
OPENWAKE = {**DUETURN,
    'app/audio_pcm_endpoint.c': 'c81bd489e1a586466d2a9c3d44bfcc89675d2b3fa0b8a9c8a05a36de6076fbd4',
    'app/audio_service_session.c': '05a84132238e735d76d62a2f945d2a139392a6ffc9f507f4301b8b4418337127',
    'app/audio_service_session.h': '13ecb69d75ba84df7dfdd972732e1c39fe7dead0669e72c72b01c00384690b5d',
    'platform/ws63_service_channel.c': '33806e3e72a80ae4e3bc0a775bec558f38508944d10eec59395be60a826ed683',
    'platform/ws63_service_channel.h': '42f7fefa9baed0e7ced27a27e2b9d54f6f0b808a69c7167d3a92eace7eeaf11b',
    'platform/ws63_service_timing.c': '5aec577483edf8f539e560ccdf6d598bd094aa01d98463f846fd23ddbae222a0',
    'platform/ws63_service_timing.h': 'e276fe81e93455a07c6a0597cacc67023a279ba6f2f978377d70d350f0eb450f',
    'platform/ws63_service_update.c': 'd2db8c6f4ace52178601c12fe8789b284a822b4b94954fa1b083787e63f55f63',
    'platform/ws63_service_update.h': '578aa75efe53c6b183f0065d547faedfaf719f2f79288a19d936561b8c77aa16',
}


def strict_arms():
    return {'advance':(ADVANCE_COMMIT,'20261229','advance',ADVANCE),
            'authplay':(AUTHPLAY_COMMIT,'20261229','authplay',AUTHPLAY),
            'tailplay':(TAILPLAY_COMMIT,'20261229','tailplay',TAILPLAY),
            'fastpoll':(FASTPOLL_COMMIT,'20261229','tailplay',FASTPOLL),
            'oldturn':(OLDTURN_COMMIT,'20261229','tailplay',OLDTURN),
            'rxgap':(RXGAP_COMMIT,'20261229','tailplay',RXGAP),
            'rejoin':(REJOIN_COMMIT,'20261229','tailplay',REJOIN),
            'reanchor':(REANCHOR_COMMIT,'20261230','tailplay',REANCHOR),
            'quietlock':(QUIETLOCK_COMMIT,'20261230','tailplay',QUIETLOCK),
            'phaselock':(PHASELOCK_COMMIT,'20261230','tailplay',PHASELOCK),
            'rolelock':(ROLELOCK_COMMIT,'20261230','tailplay',ROLELOCK),
            'prelock':(PRELOCK_COMMIT,'20261230','tailplay',PRELOCK),
            'updopen':(UPDOPEN_COMMIT,'20261231','tailplay',UPDOPEN),
            'dueturn':(DUETURN_COMMIT,'20261231','tailplay',DUETURN),
            'mergeturn':(MERGETURN_COMMIT,'20261231','tailplay',MERGETURN),
            'openwake':(OPENWAKE_COMMIT,'20261231','tailplay',OPENWAKE)}


SPLIT_PINS = {'balance':BALANCE,**{name:v[3] for name,v in strict_arms().items()}}
# Keep the old source-only lookup stable. A new arm can change timing.c
# without changing ANY of the three publishers.
TIMED_PRODUCERS[tuple(BALANCE[p] for p in PUBLISHERS)] = BALANCE['platform/ws63_service_timing.c']


def arm_for_commit(commit):
    arms = strict_arms()
    found = [name for name,row in arms.items() if row[0] == commit]
    if not found:
        return None
    name = found[0]
    _,day,layout,pins = arms[name]
    expected = {'advance':'advance','tailplay':'tailplay','fastpoll':'tailplay','oldturn':'tailplay','rxgap':'tailplay','rejoin':'tailplay','reanchor':'tailplay','quietlock':'tailplay','phaselock':'tailplay','rolelock':'tailplay','prelock':'tailplay','updopen':'tailplay','dueturn':'tailplay','mergeturn':'tailplay','openwake':'tailplay'}.get(name,'authplay')
    required = {'advance':ADVANCE,'authplay':AUTHPLAY,'tailplay':TAILPLAY}[expected]
    if name == 'fastpoll':
        required = FASTPOLL
    if name == 'oldturn':
        required = OLDTURN
    if name == 'rxgap':
        required = RXGAP
    if name == 'rejoin':
        required = REJOIN
    if name == 'reanchor':
        required = REANCHOR
    if name == 'quietlock':
        required = QUIETLOCK
    if name == 'phaselock':
        required = PHASELOCK
    if name == 'rolelock':
        required = ROLELOCK
    if name == 'prelock':
        required = PRELOCK
    if name == 'updopen':
        required = UPDOPEN
    if name == 'dueturn':
        required = DUETURN
    if name == 'mergeturn':
        required = MERGETURN
    if name == 'openwake':
        required = OPENWAKE
    check(len(found) == 1 and name not in ('turn','duplex','balance')
          and re.fullmatch('[a-z][a-z0-9]*(?:-[a-z0-9]+)*',name)
          and re.fullmatch('[0-9a-f]{40}',commit) and re.fullmatch('[0-9]{8}',day)
          and layout == expected and required.keys() <= pins.keys()
          and all(re.fullmatch('[0-9a-f]{64}',h) for h in pins.values())
          and SPLIT_PINS.get(name) == pins and sum(v[3] == pins for v in arms.values()) == 1,
          'unbound or ambiguous '+name.upper())
    return name


def split_family(build):
    channel = build.get('files',{}).get('source/'+PUBLISHERS[0],{}).get('sha256')
    check(channel, 'missing channel identity')
    family = arm_for_commit(build.get('repository',{}).get('base_commit'))
    if not family:
        for name,(_,_,_,pins) in strict_arms().items():
            check(channel != pins[PUBLISHERS[0]], 'unbound '+name.upper())
        if not balance(build):
            return None
        family = 'balance'
    check(build.get('pcm_source_slack_version') == 3 and
          all(build['files'].get('source/'+k,{}).get('sha256') == h for k,h in SPLIT_PINS[family].items()),
          'mixed '+family.upper()+' manifest')
    return family


def balance(build):
    return build['files']['source/'+PUBLISHERS[0]]['sha256'] == BALANCE[PUBLISHERS[0]]


def timing_digest(build, source):
    """Only v3 has the early scratch reservation and the two-slot cold report."""
    family = split_family(build) if 'files' in build or 'repository' in build else None
    if build['pcm_source_slack_version'] == 3:
        producer = tuple(sha256(source(name)).hexdigest() for name in PUBLISHERS)
        if family:
            pins = SPLIT_PINS[family]
            check(producer == tuple(pins[k] for k in PUBLISHERS), 'mixed publisher tuple')
            return pins['platform/ws63_service_timing.c']
        if producer in TIMED_PRODUCERS:
            return TIMED_PRODUCERS[producer]
        check(producer in PRODUCERS, 'unreviewed producer')
        return '6322c1a17a2972d80020ffb036dbeb75c9eb19acecb07cd1047f9e9f3ba57a30'
    return 'f9eb5e71c11f7473d4305bf340bff2711ec88f0d3a7368317f49467206da460a'


def prefix(timing, parent, stream):
    """Reconcile independently saved take and successful publication boundaries."""
    accepted = timing['accepted_tx_prefix']
    collect = timing['records']['TX_COLLECT']
    check(accepted['observation_pass'] and len(accepted['records']) == len(collect) == 4 and
          timing['checks']['exact_collection_windows'] and timing['checks']['target_bound_publication'],
          'missing accepted ticket witnesses')
    seen = {}
    for i,(a,c) in enumerate(zip(accepted['records'],collect,strict=True)):
        n, r, w, k = a['native'], a['receipt'], a['copy'], a['ticket']
        check(type(k) is int and 0 < k <= UINT32_MAX and k not in seen and
              all((q['slot'],q['generation'],q['source_generation'],q['ticket'],q['valid'],q['irq']) ==
                  (i,parent,stream,k,1,0) for q in (n,c,w)) and
              (r['slot'],r['parent'],r['stream'],r['ticket'],r['kind'],r['assigned'],r['result'],r['irq']) ==
              (i,parent,stream,k,0,1,0,0), 'crossed accepted ticket')
        accepted_us = w['after_us']
        check(c['targeted'] == 1 and c['target'] == c['wire'] == r['target'] and
              c['after_us'] == r['opening_us'] and c['through_us'] == r['cutoff_us'] and
              0 < c['after_us'] < w['before_us'] <= accepted_us <= c['through_us'] < 2**64 and
              (w['before_us'],accepted_us) == (n['copied_us'],n['published_us']) and
              w['bytes'] == 323 and c['through_us']-accepted_us <= UINT32_MAX, 'collection interval')
        seen[k] = c['through_us']-accepted_us
    return [dict(ticket=k,slack_us=v) for k,v in seen.items()]


def distribution(valid, lo, hi, bins, witness):
    check(valid > 0 and sum(bins) == valid and 0 <= lo <= hi <= UINT32_MAX, 'totals or extrema')
    bucket = lambda n: bisect_right(LIMITS,n)
    populated = [i for i,count in enumerate(bins) if count]
    check((populated[0],populated[-1]) == (bucket(lo),bucket(hi)), 'extrema outside populated bins')
    # Extrema not already present among retained returns each require a distinct ticket.
    saved = [p['slack_us'] for p in witness]
    check(all(lo <= n <= hi for n in saved), 'prefix outside extrema')
    available = list(bins)
    for n in saved + sorted({lo,hi}-set(saved)):
        available[bucket(n)] -= 1
    check(min(available) >= 0, 'insufficient bin capacity for witnesses and extrema')


def verify_grid(data, build, timing):
    """Bind the timing proof to the reviewed producer and its native role."""
    count = data.count(b'] SOURCE_PREP_GRID ')
    base = build.get('repository',{}).get('base_commit')
    reviewed = {PRELOCK_COMMIT:'prelock',UPDOPEN_COMMIT:'updopen',DUETURN_COMMIT:'dueturn',MERGETURN_COMMIT:'mergeturn',OPENWAKE_COMMIT:'openwake'}
    if base not in reviewed:
        check(not count, 'unexpected T scratch grid')
        return
    check(split_family(build) == reviewed[base], 'unreviewed scratch producer')
    role = timing['body_policy']['scope_record']['role']
    checks = timing['checks']
    check(role in (0,1) and count == role and checks['actual_initial_origin'] and
          checks['absolute_source_schedule'] and
          (checks.get('T_preparation_grid') is True if role else 'T_preparation_grid' not in checks),
          'unverified role or preparation grid')


def audit(data, build, formal, timing, native):
    """None only for a reviewed v2 boot without this record. Otherwise fail closed."""
    phase = build['pcm_source_slack_version']
    verify_grid(data,build,timing)
    check(type(phase) is int and phase in (2,3), 'unknown phase')
    markers = data.count(b'QUEUE_SLACK')
    if phase == 2:
        check(not markers, 'unexpected v2 report')
        return None
    rows = ROW.findall(data)
    stops = formal['stopped_tx_reject_archive']
    periods = formal['native']['records']['CYCLE_TRANSPORT']
    check(markers == len(rows) == len(stops['records']) == len(periods) == 2 and
          stops['observation_pass'] and formal['native']['observation_pass'] and
          timing['checks']['source_phase_objective'] and timing['source_phase_budget']['observation_pass'], 'missing, malformed or overflowed checkpoint')
    parent = native['generation']
    check(0 < parent <= UINT32_MAX, 'invalid parent')
    previous = 0
    out = []
    for i,(row,stop,transport) in enumerate(zip(rows,stops['records'],periods,strict=True)):
        owner,slot,stream,valid,invalid,lo,hi,*bins = map(int,row)
        check(owner == parent == stop['parent'] > 0 and stream == stop['generation'] ==
              transport['generation'] and previous < stream <= UINT32_MAX and
              i == slot == stop['index'] == transport['index'], 'mixed stream or parent')
        check(not invalid and valid == stop['accepted'] == transport['tx_accepted'] < UINT32_MAX,
              'missing eligible retirement or invalid sample')
        previous = stream
        evidence = prefix(timing,parent,stream) if i == 1 else []
        distribution(valid,lo,hi,bins,evidence)
        out.append(dict(slot=slot,stream=stream,valid=valid,invalid=invalid,min_us=lo,max_us=hi,
                        bins=bins, witnesses=evidence,without_ticket_witness=valid-len(evidence)))
    total = sum(r['valid'] for r in out)
    check(total == native['collected'] == native['returned'] == native['programmed'] ==
          native['submitted'], 'lifetime retirement mismatch')
    return dict(version=1,parent=parent,limits_us=list(LIMITS),streams=out,total=total,
                bins=[a+b for a,b in zip(out[0]['bins'],out[1]['bins'],strict=True)],
                scope='Per-START collected tickets only. Lower bounds inclusive. Last stream prefix only.',
                full_acceptance=False)
