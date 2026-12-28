"""Reset the identified WS63 announcer once and save its live UART window."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
from typing import Callable, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from control_campaign import held_reset_boundary, reset_command
from coupler_rf import (FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR, FANGGE_VENDOR_MEDIA_QUERY_START_PAIR,
                        FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR, FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR,
                        FANGGE_VENDOR_MEDIA_RX_BASE_PAIR, FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR,
                        FANGGE_VENDOR_MEDIA_TX_PD_PAIR, FANGGE_VENDOR_MEDIA_B2_MAP_PAIR,
                        FANGGE_VENDOR_MEDIA_PAIRS, FANGGE_VENDOR_INSTALL_CHECK_PAIR, peer_announcer_identity,
                        FANGGE_VENDOR_LINK_CHECK_PAIR, FANGGE_VENDOR_IV_LAST_PAIR,
                        FANGGE_VENDOR_TX_RETIRE_PAIR, FANGGE_VENDOR_RX_EDGE_PAIR, FANGGE_VENDOR_AC1_PAIR,
                        FANGGE_VENDOR_PARENT_IV_PAIR, FANGGE_VENDOR_CCM_PAIR,
                        peer_announcer_interval, peer_announcer_metadata)
from hardware_session import ROOT, Session
from runtime_image import ap1_read_command
from secure_pcm_evidence import _row

SERIAL = "23121309"
WAKE_DEPLOYMENT = "hi3372-b2-wake-window-20261213"
SED_TRIAL = "hi3372-txpd-sed-window-20261213"
WAKE_FLASH = "c393114f685e98859af6e8b3da0a073b5d4406f5679bec0d0e7a3ad1276eabe1"
WAKE_XIP = "be5a2188a3a10c96f6afed77c35e3a78f0feed1a27be43d69252a7abbe6c4b6d"
QUERY_START_TRIAL = "hi3372-query-start-window-20261213"
QUERY_START_FLASH = "b508780d6373d1545c8235ac504404c7ae683c48dff6449029f5ee681e439b00"
QUERY_START_READBACK = "9ec18d61b23c7910f9e91a04fd006e099c68a7cecacfb4ab43ef0ab0c62e60d7"
HANDOFF_TRIAL = "hi3372-tx-handoff-window-20261213"
RX_STAMP_TRIAL = "hi3372-rx-stamp-window-20261213"
SED_STAMP_TRIAL = "hi3372-sed-stamp-20261213"
RX_STAMP_FLASH = "f2ff1ca8352f37fff5f9e8fba3f466f1bb9c41f280a858c4a561826b2c240372"
RX_STAMP_READBACK = "f02f1d7dfd3fb491e2d0d54d46f6cc67e6c63e2f51cda7760ce5c395f425cd91"
CHILD_MAP_TRIAL = "hi3372-child-map-window-20261213"
CHILD_MAP_READBACK = "73b6ed876ce9cf1d77cd111792ed573efabcde054f4ce64baf8fd8b4e481cc6f"
RX_BASE_TRIAL = "hi3372-rx-base-window-20261213"
RX_BASE_READBACK = "7d980086322e94ad41c29b9ff49638ac4cd8c85d3800893545657510074555af"
RX_BASE_FLASH = "a0cb0526bf790c345b1caf24af5903cbba46fe34f28ad2946c3b5d217a8dd972"
RX_BASE_AP1_RECEIPT = "34e25134da6ea7cb311cfd698664a6fa0d6b17ed8ff449ee7b0d0b348fc983ab"
LIVE_MAP_TRIAL = "hi3372-live-map-window-20261213"
LIVE_MAP_AP1_RECEIPT = "e0ad804e44ca5dcc2af3b9bc55c38625243423cfc6c756c7450098781b506325"
MAP_INGRESS_TRIAL = "hi3372-map-ingress-window-20261213"
MAP_INGRESS_READBACK = "cefbc82f267917da2a8a66e2139aa3203c834c05cd4059f146f05d20f7f2e411"
MAP_INGRESS_PREIMAGE = "c904d2f7a03d443c08cc84c4a9257db9efe1891f5f128abb48c38d9fe6f7333d"
MAP_INGRESS_ELF = "2b010fdb2be28c97626fbab28176142769e6124dd2b29786ee960a36346fd37c"
MAP_INGRESS_REVISION = "d73e9ebb7256c01a9d2310482acb087d238b8aaa"
MAP_INGRESS_SECTOR = "6f4e03d6cf45882432d8a0611b8561dcb88ce8ba85d92c95b6ad18e22d994a23"
MAP_INGRESS_FLASH = "fc1a7818cfb870d6b7c5f7e0d6b3efbc9d52e1ebc0c8196c904aa465093ba3db"
MAP_INGRESS_AP1_RECEIPT = "f9391ea8a25de7241ba47e375513dd14f95b27b6e34f093d2b4a51c006f8463b"
MEMBER_RX_TRIAL = "hi3372-member-rx-window-20261213"
MEMBER_RX_AP1_RECEIPT = "cf18a1c23bd0a090266de8c2e586524a991391294cb5bf561c02886d908718ba"
MEMBER_RX_309_RECEIPT = "9ddea3390dd8c6a0786b62322ab156f6fdbe54ac77215d1f78821943bf9456f1"
TX_PD_TRIAL = "hi3372-tx-pd-window-20261213"
TX_PD_PREIMAGE = MAP_INGRESS_READBACK
TX_PD_READBACK = "afeef8b3400475e0e28b3bc5652db5ca2abd273594a5034bcc7c52f4dfe1712a"
TX_PD_ELF = "46562e9f46736fc2b89ddde5fc0f58baeee7e38053cd4dae43fad2bb08052888"
TX_PD_REVISION = "b18ffba4ed3c6b296dc39fe1ebbd57b7e7430d0b"
TX_PD_END = 0x3c4000
HOST_HANDOFF_SIGNED = '5e19da96ac69204001fdd73972d2347d1c8ad20ee4487b8ef42b2c0f3fcc381b'
TX_WIRE_TRIAL = "hi3372-tx-wire-gated-window-20261213"
TX_PD_FLASH = "184dc7c3e0b80b4a9b28fb18e18e41af029f51aee03d62f3fd5d01d22d7db985"
TX_PD_AP1_RECEIPT = "1de1fd67d035bdfb72fd78d8200626e39aa8d2e1e78a93ac7044b450d563c045"
TX_PD_309_RECEIPT = "40c6011c45d2b1865c3e61963444f630b5dfad85cd3a21418562f5c30474046d"
B2_MAP_TRIAL = "hi3372-b2-map-window-20261213"
B2_MAP_REVISION = "4ab3f60cf311e9a5271f83aed8c8323a0f43a704"
B2_MAP_ELF = "33deddea8943eff23fff886cdb7c2b6f9caba14965fa5db083353b933d8461d5"
B2_MAP_READBACK = "789c375ef0262738c56f038d6ee882f686846a89461e3973e75394e714b16341"
B2_MAP_FLASH = "03296eee17bf77e530371e8d2e7b9f6199b1d3ce59ab390ee289ed932ddd944d"
B2_MAP_AP1_RECEIPT = "4280a1e914678b3aca259fd70857759b5a4baea53bd4a0217723d09e25abb452"
B2_MAP_309_RECEIPT = "3a4b09a4cb3064b7c2ac38652c78a5423e722ea73db2f3c938951efb858fb78d"
RX_LEAD_TRIAL = "hi3372-rx-lead-window-20261213"
HOST_LEAD_SIGNED = "a02604b4a903f2b878c58e72eba33d0faf2550dc2505fd13b74f1bdaa8b5898f"
HOST_LEAD_ELF = "bfbc3440974dfb0fa4c2f44136093b946a7a29b85a941a090b254da17792d46e"
HOST_LEAD_REVISION = "b4f62281103f4d872c1db4d868b0641e0413a17d"
RX_LEAD_309_RECEIPT = "4088b210d090ec8abddb4cc23fd60366c4f8fc48a4409642d71a203da2181138"
RX_LEAD_AP1_RECEIPT = "2acc3eb392721d975e2f3d16544f1baa77f2aca6ca2280db04145d2095efc738"
TX_DISPATCH_TRIAL = "hi3372-tx-dispatch-window-20261213"
RX_HISTORY_TRIAL = "hi3372-rx-history-window-20261213"
INSTALL_CHECK_TRIAL = "hi3372-install-check-window-20261213"
INSTALL_CHECK_REVISION = "241473bb4e2b5c6f2df46d10b298eeb65d5b043f"
INSTALL_CHECK_ELF = "9cc322af3e794bbea4d893430a574ce6b530add864b9ffdf78a3ba1d46cfa224"
INSTALL_CHECK_READBACK = "f3460025fd0d448c373aa4fd5dc6aed06d7dc698c8dfe2b95d20c258c6e5bed4"
INSTALL_CHECK_FLASH = "71278ab321c73f1b52e556bf2f9f3af574c2ff0544a98e4f4811340c80feff01"
REJECT_TRIAL = "hi3372-rx-reject-window-20261213"
RX_HISTORY_309_RECEIPT = "4bd988cc46a532e6aaa53ffdb669cc8e47064a8ebef462a26035770412a48249"
RX_HISTORY_AP1_RECEIPT = "fcbcb721609cf8eaca63129958f66cde01db237ee01f9e2299551efe51067e21"
RX_CLASS_HANDOFF = "hi3372-rx-mask-20261213"
RX_CLASS_IDLE = "a9dfb0a4c7d1d9098c454ac3d6f589a6e481ccfee7e0367683f10f631856855c"
HISTORY_WINDOWS = (RX_HISTORY_TRIAL, INSTALL_CHECK_TRIAL)
TX_DISPATCH_309_RECEIPT = "276a9a92cf0877b47b6fa1ce2719015429182981e895c73c23c399b807eeeeb0"
TX_DISPATCH_AP1_RECEIPT = "219c99f4278f7d74bfb709e55e776d930dbeb492fa4ea234865c98c0ad9d91e4"
HOST_CANCEL_TRIAL = "hi3372-terminal-host-window-20261213"
HOST_CANCEL_SIGNED = "75a094b20e90df48d1933c166d14ba192cb5aaccb4962943eff7264508e4c9a3"
HOST_CANCEL_ELF = "57b6eba65f86a6313983c77bf7d274702d05a69c167899e070bc3a64a1e901c7"
HOST_CANCEL_REVISION = "10d836887995bfdfd9c8ef3887227797fc5508a2"
GROUP_INSTALL_TRIAL = "hi3372-group-install-window-20261213"
GROUP_INSTALL_SIGNED = "c74fb3a7fc508464521943919fb40d9a5f22709018e9ef093798882dff853658"
GROUP_INSTALL_ELF = "65272b29b05e5b116f2753a2d98c74c776f808a9cf8cb90bf7605c3d002bd909"
GROUP_INSTALL_REVISION = "4f7dd83095d0f69d5c6b93f241654d77c0ceb9bd"
LINK_CHECK_TRIAL = "hi3372-link-check-window-20261213"
LINK_CHECK_ELF = "851b5e2c90d7511e19df599220c5bde3254053d3011ae68d96579157ad6583f9"
LINK_CHECK_REVISION = "cc5bc6ca74ba17157df0336d0827f8fead48f330"
LINK_CHECK_END = 0x3c5000
LINK_CHECK_PREIMAGE = "6ef1c8b77d8623b16aaa7abe9e1319748e3e0a524173705ef03140ecb7a59472"
LINK_CHECK_READBACK = "a95c2907123b354b318b0f85e814d7b79f778406b312f1d082a1c16bbb78d129"
IV_LAST_TRIAL = "hi3372-iv-last-window-20261214"
IV_LAST_ELF = "1745a8d051d208ec005a4a070cec2d3c115158abf503b281053434b52694cf79"
IV_LAST_REVISION = "488bf3b1dcfa8dbc790cf2906c03f36008a8a43e"
IV_LAST_READBACK = "a0ead0adf5626f499766b57ba4be45d7733800e92d2ca3d7de021f3d8dda7131"
IV_LAST_FLASH = "1ede29061974800afb58adc157f761859bd93171a5b66d2ddadfd14202802a80"
IV_LAST_AP1_RECEIPT = "5492dde58f1fdbdf905b72d29240e190ea186c0c2ef59c8f0441b48c5fa1b7b6"
IV_LAST_309_RECEIPT = "1b9686f04ba55da4df28b1484d074e5fbaec4344c29cfc3b00659cf886d717e4"
LINK_WINDOWS = (LINK_CHECK_TRIAL, IV_LAST_TRIAL)
# This window replaces G only. T retains the installed IV_LAST application.
MEMBER_CLOCK_TRIAL = "hi3372-member-clock-window-20261214"
MEMBER_CLOCK_SIGNED = "cf354c2c22e971785d23fc7bb031a7898f480c17532f0acd3ce003af9c2785a6"
MEMBER_CLOCK_ELF = "bde36bb56bfade4e56d4b93d958d40144994491876e57f763487869022900486"
MEMBER_CLOCK_REVISION = "a91d7fbf54391f5fa4907974363c65ee618b53db"
MEMBER_CLOCK_AFTER = "55012035e0cb4f1ed10738e5822aac8d55fda1767f70775086c038fe2f71482d"
TX_RETIRE_TRIAL = "hi3372-tx-retire-window-20261214"
TX_RETIRE_BUILD = "build-fangge-media-309-tx-retire-20261214"
TX_RETIRE_MANIFEST = "53ab3a4483bbffbefbec7164d2772a2326869cdc0a177c0f149ee2b249b438d9"
TX_RETIRE_ELF = "05870f4c53e86d0af4557c401bce57e88869f23263257dc4655b954f8c16a160"
TX_RETIRE_REVISION = "b8b3ee89e5cbcf8f9e60a51e284369e458747599"
TX_RETIRE_READBACK = "b72d8f9b6dc5bd50355f2649e1804c9d6c0842a3133a8508ee1909c11892078b"
TX_RETIRE_END = LINK_CHECK_END
TX_RETIRE_PREIMAGE = IV_LAST_READBACK
TX_RETIRE_FLASH = "a8c1813f7ed39ed64e1cef9d9904444056db48147ade6ff2a6cec05b3caa90c1"
TX_RETIRE_AP1_RECEIPT = "d0bcc05ba0679b9863319c3f3e78498ee35eba54bd5ec5eb896d576b9b07f0c3"
TX_RETIRE_309_RECEIPT = "5cd75b6ccf254474072a8418a97a9cf6495d45c7a854f4f0678bf4f57f7195b5"
MEMBER_HISTORY_TRIAL = "hi3372-member-history-window-20261214"
MEMBER_HISTORY_SIGNED = "0b820faa68dc9484b9eedc5b709dc93e6b5585e669589f0caa2548cf21c36067"
MEMBER_HISTORY_ELF = "e4c05a557c9fdf93e09648b5300ec15d0f72eb13f7cf4642d43a80fd2582d251"
MEMBER_HISTORY_REVISION = "2e9e29f76b83a8b6c2dafe60984b76a7983247b7"
MEMBER_HISTORY_AFTER = "790cdf3d90dd1c883c5fbeaca23168998951189ab524b7386271f37f528c2038"
MEMBER_HISTORY_AP1_RECEIPT = "4f977ebd2ecd505e3cff00f9fe304472d37f47effc4444c4060c5539c854d5f1"
MEMBER_HISTORY_309_RECEIPT = "6c044a123a8a6bf002e9453496ec87b957ca3a6f585ef16d86a208387590109a"
# Both applications change in the same window, within the existing extents.
MEMBER_QUEUE_TRIAL = "hi3372-member-queue-window-20261214"
MEMBER_QUEUE_SIGNED = "efcff50695504ad04287dff323dc37882e7bc5334f4bce668d094e2031bf266a"
MEMBER_QUEUE_ELF = "83abfd1e7b3a246f1e9d01a49759b1c8f08fe6d11304535c84ee3a8be5e7d109"
MEMBER_QUEUE_REVISION = "050119e8274d47568abf99b817cba3f19e4a3bac"
MEMBER_QUEUE_AFTER = "7fcae5c50771574cb3e04945cae27fdd5d61500678894289aa4bf9c09c8cc655"
RX_EDGE_BUILD = "build-fangge-media-309-rx-edge-20261214-r2"
RX_EDGE_MANIFEST = "1e1108a5924f117ab61d599fc72a056e6f76223de7351ab79ba2c66abed2c366"
RX_EDGE_ELF = "ebc559b2aaec76d7ba7ff0cd4c9e6da9bf4965f0bce828b996d9ac900de95c49"
RX_EDGE_REVISION = "a50da29d13cc97c9fb1c896d520897c7b9e641be"
RX_EDGE_READBACK = "54d8a3372997847cf69dc93491e2764fc023e98cc3641a3e4a97282bf9c93927"
RX_EDGE_END = TX_RETIRE_END
RX_EDGE_PREIMAGE = TX_RETIRE_READBACK
AC1_TRIAL = "hi3372-ac1-window-20261216"
AC1_BUILD = "build-fangge-media-309-ac1-20261216"
AC1_MANIFEST = "b3d5244710ced97c60a484e75455de05f4b0cd5fc561909c7e4d17e3a250d37b"
AC1_ELF = "ef76a245ca7de25f6c83a1e24221f1b2e466a5cf42b5533b707e54cfbe8fb642"
AC1_REVISION = "7cff589e5fc38374480183c13723f1a7a8f48af0"
AC1_READBACK = "49d8328e319a90dd425b7c402d15c65ed631a5d4d471fe51278eb5adf32dc6e3"
PARENT_IV_TRIAL = "hi3372-parent-iv-window-20261216"
PARENT_IV_BUILD = "build-fangge-media-309-parent-iv-20261216"
PARENT_IV_MANIFEST = "f118a51d8699dbdfad28cd04b93a4aa91c82ff1f5a3764b6e86e4ff03ff6f398"
PARENT_IV_ELF = "7d0508f0ffc11c6c0320199756ae068b315731dd84efc4610870f0b087203f44"
PARENT_IV_REVISION = "89db15816cf89a9053011790d33c942a14c009a8"
PARENT_IV_READBACK = "78b9d61113866024f590169eb308729d19377ae92b86c73a561c027a7806b511"
PARENT_IV_END = 0x3c6000
PARENT_IV_PREIMAGE = "f08e85d85187d7ca8e0fcc04084a672a31ef0456c20a624204a051b754ed1f55"
MEMBER_QUEUE_FLASH = "ed8aeba911e7a86b91026ddc97f834c9b7e0620bd994a41eb6b8b13ca8ba1b03"
MEMBER_QUEUE_AP1_RECEIPT = "1a72820dad1baa0ce589051df055bfdea1024e3185009429600b10c04d2ee738"
MEMBER_QUEUE_309_RECEIPT = "c0596fdddd064b64befec3d4ddde1691a03e83a7444aa696531c6e61e17b6a4d"

MEMBER_AUTH_TRIAL = "hi3372-member-auth-window-20261214"
MEMBER_AUTH_SIGNED = "881aa99babb03d06cfed32761ce9736f7e4c8afabb98144c31d1cba11c306c21"
MEMBER_AUTH_ELF = "a02ee4c129dabf56388b51eb6ab0fb98c15eb51205ae722c7b09e98234b44c53"
MEMBER_AUTH_REVISION = "71025841eba5d79e42d6aa151c8e9c49c7c5270f"
MEMBER_AUTH_AFTER = "0bcf52bc01b5b6276d4ea36e7b0f7142b3a354ae50861eac46332fa1ea1695c6"
CCM_DUAL_TRIAL = "hi3372-ccm-dual-window-20261216"
CCM_DUAL_BUILD = "build-fangge-media-309-ccm-20261216"
CCM_DUAL_MANIFEST = "b8754bde4c95bc57a8c1aa6de768dacfa6b873409232d6a4589867c74c02e945"
CCM_DUAL_ELF = "b14e0444dcac5a52c293da867b18d3935862a0e73df0c5b24b93b2049af265b9"
CCM_DUAL_REVISION = "71b048b86452702d200c118d1a55cb7ab8d21cbd"
CCM_DUAL_READBACK = "c21ecab3b3ff53b0bb7ecb13a0f0e8d57dbde5f69c397e2359b1c246c84aa4dc"
CCM_DUAL_END = 0x3c6000
CCM_SELECTOR_SIGNED = "4378c921e132919ea62de275d322652fd6d07c2248ea083c4f98a5b24dcb47e3"
CCM_SELECTOR_ELF = "29dc0802533489ac72cd5429298c9a6703a7d37c482a992ba2f9a7868fa90eb2"
CCM_SELECTOR_AFTER = "376e14e3008e50409f497296c87a342bf64b8ff8ba5b7c6f402c4b05303c1b39"
CCM_SELECTOR_BEFORE = "0efa77010fef2a08b88998f4da37dbcb833352cbd45ef92288c0b0655e0948bb"

HOST_DISPATCH_SIGNED = "87c907af767f3e9810bd3e204ac78b968a55212eb1ea58756af6d86734eaa980"
HOST_DISPATCH_ELF = "2f44f471ab6c592c2014a4b1740eca940414c8261da9d23cb434fe221b34bd70"
HOST_DISPATCH_REVISION = "3442e098391d7117e00bff3ae38e352a1309f402"
# G image for each receive-first window. Only the first three reuse B2_MAP.
LEAD_IMAGES = {RX_LEAD_TRIAL: (HOST_LEAD_SIGNED, HOST_LEAD_ELF, HOST_LEAD_REVISION),
               **dict.fromkeys((TX_DISPATCH_TRIAL, *HISTORY_WINDOWS),
                               (HOST_DISPATCH_SIGNED, HOST_DISPATCH_ELF, HOST_DISPATCH_REVISION))}
B2_MAP_WINDOWS = (B2_MAP_TRIAL, *LEAD_IMAGES)
TX_WIRE_AP1_RECEIPT = "c689585c1bf0deabab0e4f368d25d2a9b073123706324ddb15fdef5f9bde179a"
TX_WIRE_309_RECEIPT = "4428e13b7fd0d0dd7407d5fe5d74d1fb4dcec4664060bdf58219bdfb1e2af751"
IDLE_HANDOFF = "hi3372-ctrl-words-20261213"
IDLE_HANDOFF_RECEIPT = "c564f95292af4edf1e494b1c35139c68955f00ead01107d6d7acd30b6afb0153"
TX_PD_BUILDS = (TX_PD_TRIAL, B2_MAP_TRIAL, INSTALL_CHECK_TRIAL)
TX_PD_WINDOWS = (TX_PD_TRIAL, TX_WIRE_TRIAL, *B2_MAP_WINDOWS)
ANNOUNCE = b"[ACore] sle start announce in, adv_id:1"
BOOT = b"[AUDIOCTRL] BOOT ws63-audio-control-node-2 "
HS = ROOT.parent / "hs-openocd/output/openocd-linux-x64"


def receipt(path, record):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(record, indent=2) + "\n")
    temporary.replace(path)


def capture_policy(pair):
    """Only retired endpoint evidence can quantify the follower's actual source activity."""
    if pair in FANGGE_VENDOR_MEDIA_PAIRS:
        return dict(source_seconds=None, window_seconds=30, query_media=True, nominal_source_ms=3000)
    return dict(source_seconds=0, window_seconds=30)


def _reuse(trial):
    if trial.name == MEMBER_AUTH_TRIAL:
        return (MEMBER_QUEUE_TRIAL, MEMBER_QUEUE_FLASH, FANGGE_VENDOR_RX_EDGE_PAIR,
                RX_EDGE_READBACK, "MEMBER_AUTH_AP1")
    if trial.name == MEMBER_HISTORY_TRIAL:
        return (TX_RETIRE_TRIAL, TX_RETIRE_FLASH, FANGGE_VENDOR_TX_RETIRE_PAIR,
                TX_RETIRE_READBACK, "MEMBER_HISTORY_AP1")
    if trial.name == MEMBER_CLOCK_TRIAL:
        return (IV_LAST_TRIAL, IV_LAST_FLASH, FANGGE_VENDOR_IV_LAST_PAIR,
                IV_LAST_READBACK, "MEMBER_CLOCK_AP1")
    reused = {REJECT_TRIAL: "RX_REJECT_AP1", HOST_CANCEL_TRIAL: "HOST_CANCEL_AP1",
              GROUP_INSTALL_TRIAL: "GROUP_INSTALL_AP1"}
    if trial.name in reused:
        return (INSTALL_CHECK_TRIAL, INSTALL_CHECK_FLASH, FANGGE_VENDOR_INSTALL_CHECK_PAIR,
                INSTALL_CHECK_READBACK, reused[trial.name])
    if trial.name == RX_HISTORY_TRIAL:
        return B2_MAP_TRIAL, B2_MAP_FLASH, FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, B2_MAP_READBACK, "RX_HISTORY_AP1"
    if trial.name == TX_DISPATCH_TRIAL:
        return B2_MAP_TRIAL, B2_MAP_FLASH, FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, B2_MAP_READBACK, "TX_DISPATCH_AP1"
    if trial.name == RX_LEAD_TRIAL:
        return B2_MAP_TRIAL, B2_MAP_FLASH, FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, B2_MAP_READBACK, "RX_LEAD_AP1"
    if trial.name == TX_WIRE_TRIAL:
        return (TX_PD_TRIAL, TX_PD_FLASH, FANGGE_VENDOR_MEDIA_TX_PD_PAIR, TX_PD_READBACK, "TX_WIRE_AP1")
    if trial.name == MEMBER_RX_TRIAL:
        return (MAP_INGRESS_TRIAL, MAP_INGRESS_FLASH, FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR,
                MAP_INGRESS_READBACK, "MEMBER_RX_AP1")
    if trial.name == LIVE_MAP_TRIAL:
        return (RX_BASE_TRIAL, RX_BASE_FLASH, FANGGE_VENDOR_MEDIA_RX_BASE_PAIR,
                RX_BASE_READBACK, "LIVE_MAP_AP1")
    if trial.name == SED_STAMP_TRIAL:
        return (RX_STAMP_TRIAL, RX_STAMP_FLASH, FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR,
                RX_STAMP_READBACK, "SED_STAMP_AP1")
    if trial.name == SED_TRIAL:
        return WAKE_DEPLOYMENT, WAKE_FLASH, FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR, WAKE_XIP, "SED_AP1"
    if trial.name == HANDOFF_TRIAL:
        return (QUERY_START_TRIAL, QUERY_START_FLASH, FANGGE_VENDOR_MEDIA_QUERY_START_PAIR,
                QUERY_START_READBACK, "HANDOFF_AP1")
    return None


def _readback_binding(trial):
    if trial.name == CCM_DUAL_TRIAL:
        return trial.name, CCM_DUAL_READBACK, "CCM_DUAL_AP1"
    if trial.name == PARENT_IV_TRIAL:
        return trial.name, PARENT_IV_READBACK, "PARENT_IV_AP1"
    if trial.name == AC1_TRIAL:
        return trial.name, AC1_READBACK, "AC1_AP1"
    if trial.name == MEMBER_QUEUE_TRIAL:
        _rx_edge_pins()
        return trial.name, RX_EDGE_READBACK, "MEMBER_QUEUE_AP1"
    if trial.name == TX_RETIRE_TRIAL:
        _tx_retire_pins()
        return trial.name, TX_RETIRE_READBACK, "TX_RETIRE_AP1"
    if trial.name == IV_LAST_TRIAL:
        return trial.name, IV_LAST_READBACK, "IV_LAST_AP1"
    if trial.name == LINK_CHECK_TRIAL:
        return trial.name, LINK_CHECK_READBACK, "LINK_CHECK_AP1"
    if trial.name == INSTALL_CHECK_TRIAL:
        return trial.name, INSTALL_CHECK_READBACK, "INSTALL_CHECK_AP1"
    if trial.name == B2_MAP_TRIAL:
        return trial.name, B2_MAP_READBACK, "B2_MAP_AP1"
    if trial.name == TX_PD_TRIAL:
        return trial.name, TX_PD_READBACK, "TX_PD_AP1"
    if trial.name == MAP_INGRESS_TRIAL:
        return trial.name, MAP_INGRESS_READBACK, "MAP_INGRESS_AP1"
    if trial.name == RX_BASE_TRIAL:
        return trial.name, RX_BASE_READBACK, "RX_BASE_AP1"
    if trial.name == CHILD_MAP_TRIAL:
        return trial.name, CHILD_MAP_READBACK, "CHILD_MAP_AP1"
    if trial.name == RX_STAMP_TRIAL:
        return trial.name, RX_STAMP_READBACK, "RX_STAMP_AP1"
    origin, _, _, digest, tag = _reuse(trial)
    return origin, digest, tag


def check_stamp_plan(plan):
    _check_stamp_plan(plan, RX_STAMP_TRIAL)


def check_sed_stamp_plan(plan):
    """One diagnostic constructor stop on the installed HANDOFF / RX_STAMP pair."""
    _check_stamp_plan(plan, SED_STAMP_TRIAL)


def check_child_map_plan(plan):
    """Normal traffic after a complete follower replacement, without the SED halt."""
    _check_stamp_plan(plan, CHILD_MAP_TRIAL)


def check_rx_base_plan(plan):
    """Fresh follower install over CHILD_MAP, keeping the HANDOFF peer."""
    _check_stamp_plan(plan, RX_BASE_TRIAL)


def check_live_map_plan(plan):
    """Observe the G map once with the sealed RX_BASE follower still installed."""
    _check_stamp_plan(plan, LIVE_MAP_TRIAL)


def check_map_ingress_plan(plan):
    """One new T installation and the existing HANDOFF G with AP0-only observation."""
    _check_stamp_plan(plan, MAP_INGRESS_TRIAL)


def check_member_rx_plan(plan):
    """Use the sealed MAP_INGRESS T unchanged for one AP0-only G member observation."""
    _check_stamp_plan(plan, MEMBER_RX_TRIAL)


def check_tx_pd_plan(plan):
    """One T descriptor observation with the original G AP0 member sample moved earlier."""
    _check_stamp_plan(plan, TX_PD_TRIAL)


def check_tx_wire_plan(plan):
    """Only the passive receiver changes. No new 309 or FangGe deployment."""
    from passive_transition import check_auxiliary
    _check_stamp_plan(plan, TX_WIRE_TRIAL)
    check_auxiliary(plan, required=True)


def check_b2_map_plan(plan):
    """A fresh application deployment following isolated no-match, with no IQ."""
    _check_stamp_plan(plan, B2_MAP_TRIAL)


def check_rx_lead_plan(plan):
    """Change the application source order only on G. No new T image or RF capture."""
    _check_stamp_plan(plan, RX_LEAD_TRIAL)


def check_tx_dispatch_plan(plan):
    """Only the new Host task probes differ from the lead timing profile."""
    _check_stamp_plan(plan, TX_DISPATCH_TRIAL)


def check_rx_history_plan(plan):
    """Only extend the running G's AP0 sample, keeping both deployed images."""
    _check_stamp_plan(plan, RX_HISTORY_TRIAL)


def check_installation_plan(plan):
    """Keep the G image and history reader, change only T's owned setup check."""
    _check_stamp_plan(plan, INSTALL_CHECK_TRIAL)


def _stamp_builds():
    return {RX_STAMP_TRIAL: (FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR, check_stamp_plan),
            CHILD_MAP_TRIAL: (FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR, check_child_map_plan),
            RX_BASE_TRIAL: (FANGGE_VENDOR_MEDIA_RX_BASE_PAIR, check_rx_base_plan),
            MAP_INGRESS_TRIAL: (FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR, check_map_ingress_plan),
            TX_PD_TRIAL: (FANGGE_VENDOR_MEDIA_TX_PD_PAIR, check_tx_pd_plan),
            B2_MAP_TRIAL: (FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, check_b2_map_plan),
            INSTALL_CHECK_TRIAL: (FANGGE_VENDOR_INSTALL_CHECK_PAIR, check_installation_plan),
            LINK_CHECK_TRIAL: (FANGGE_VENDOR_LINK_CHECK_PAIR, check_link_plan),
            IV_LAST_TRIAL: (FANGGE_VENDOR_IV_LAST_PAIR, check_iv_last_plan),
            TX_RETIRE_TRIAL: (FANGGE_VENDOR_TX_RETIRE_PAIR, check_tx_retire_plan),
            MEMBER_QUEUE_TRIAL: (FANGGE_VENDOR_RX_EDGE_PAIR, check_member_queue_plan),
            AC1_TRIAL: (FANGGE_VENDOR_AC1_PAIR, check_ac1_plan),
            PARENT_IV_TRIAL: (FANGGE_VENDOR_PARENT_IV_PAIR, check_parent_iv_plan),
            CCM_DUAL_TRIAL: (FANGGE_VENDOR_CCM_PAIR, check_ccm_dual_plan)}


def _check_stamp_plan(plan, window):
    if "member_auth_version" in plan:
        raise ValueError("public auth observation requires MEMBER_AUTH")
    if "member_queue_version" in plan or "vendor_rxpd_window_version" in plan:
        raise ValueError("RX_EDGE requires the dedicated MEMBER_QUEUE window")
    build = {SED_STAMP_TRIAL: RX_STAMP_TRIAL, LIVE_MAP_TRIAL: RX_BASE_TRIAL,
             MEMBER_RX_TRIAL: MAP_INGRESS_TRIAL, TX_WIRE_TRIAL: TX_PD_TRIAL,
             **dict.fromkeys(LEAD_IMAGES, B2_MAP_TRIAL),
             INSTALL_CHECK_TRIAL: INSTALL_CHECK_TRIAL}.get(window, window)
    pair, _ = _stamp_builds()[build]
    expected = dict(ws63_trial=window, ws63_deployment=window, ws63_reused=False,
                    hi3372_trial=HANDOFF_TRIAL, prior_window=HANDOFF_TRIAL, prior_fangge_phase=8,
                    rx_stamp_version=1, query_start_version=1, tx_handoff_version=1,
                    ws63_signed=pair[0], ws63_package=pair[1], restore_309=QUERY_START_READBACK,
                    readback_309_expected=RX_STAMP_READBACK, ws63_flash_range=[0x230000, 0x3c3000],
                    role_order="FangGe G / WS63 23121309 T", capture_seconds=30, rf_samples=0,
                    rounds=1, retry=0, bcpu_status_window=False, media_txpd_trace=False)
    if build not in TX_PD_BUILDS and "vendor_tx_pd_version" in plan:
        raise ValueError("TX_PD requires its own follower installation")
    if window != MEMBER_RX_TRIAL and build not in TX_PD_BUILDS and "member_rx_version" in plan:
        raise ValueError("unexpected member RX observation")
    if build in (MAP_INGRESS_TRIAL, *TX_PD_BUILDS):
        expected.update(prior_window=LIVE_MAP_TRIAL, vendor_child_map_version=1, vendor_rx_base_version=1,
                        restore_309=MAP_INGRESS_PREIMAGE, readback_309_expected=MAP_INGRESS_READBACK,
                        ws63_flash_range=[0x230000, 0x3c4000], ws63_source_revision=MAP_INGRESS_REVISION,
                        ws63_elf=MAP_INGRESS_ELF, vendor_map_ingress_version=1, live_map_ap0_only=True)
        if window == MEMBER_RX_TRIAL:
            expected.update(ws63_reused=True, prior_window=MAP_INGRESS_TRIAL,
                            original_309_deployment=MAP_INGRESS_TRIAL, restore_309=MAP_INGRESS_READBACK,
                            member_rx_version=1)
        elif window not in (TX_WIRE_TRIAL, *LEAD_IMAGES) and "original_309_deployment" in plan:
            raise ValueError("map ingress requires a new follower installation")
        if build in TX_PD_BUILDS:
            expected.update(prior_window=MEMBER_RX_TRIAL, restore_309=TX_PD_PREIMAGE,
                            readback_309_expected=TX_PD_READBACK, ws63_flash_range=[0x230000, TX_PD_END],
                            ws63_source_revision=TX_PD_REVISION, ws63_elf=TX_PD_ELF,
                            member_rx_version=1, vendor_tx_pd_version=1)
            if build == INSTALL_CHECK_TRIAL:
                expected.update(restore_309=B2_MAP_READBACK, readback_309_expected=INSTALL_CHECK_READBACK,
                                ws63_source_revision=INSTALL_CHECK_REVISION, ws63_elf=INSTALL_CHECK_ELF,
                                vendor_b2_map_version=1, rx_bracket_version=1, vendor_install_check_version=1,
                                nominal_source_ms=3000, source_seconds=None, fault_group=True, parked_ingress=True,
                                prior_window=RX_HISTORY_TRIAL, prior_fangge_phase=0, prior_connection_phase=3,
                                idle_handoff=RX_CLASS_HANDOFF, idle_receipt=RX_CLASS_IDLE,
                                hi3372_trial=TX_DISPATCH_TRIAL, hi3372_reused=True, signed=HOST_DISPATCH_SIGNED,
                                elf=HOST_DISPATCH_ELF, fangge_source_revision=HOST_DISPATCH_REVISION,
                                rx_lead_us=400000, rx_lead_version=1, loss_tail_version=1,
                                tx_dispatch_version=1, rx_history_version=1)
                if "original_309_deployment" in plan:
                    raise ValueError("installation check needs its own follower deployment")
            elif build == B2_MAP_TRIAL:
                expected.update(readback_309_expected=B2_MAP_READBACK,
                                ws63_source_revision=B2_MAP_REVISION, ws63_elf=B2_MAP_ELF,
                                vendor_b2_map_version=1, rx_bracket_version=1,
                                nominal_source_ms=3000, fault_group=True, parked_ingress=True)
                if window in LEAD_IMAGES:
                    signed, elf, revision = LEAD_IMAGES[window]
                    expected.update(ws63_reused=True, original_309_deployment=B2_MAP_TRIAL,
                                    prior_window=B2_MAP_TRIAL, restore_309=B2_MAP_READBACK,
                                    hi3372_trial=window, signed=signed, elf=elf,
                                    fangge_source_revision=revision,
                                    rx_lead_us=400000, rx_lead_version=1, loss_tail_version=1)
                    if window == TX_DISPATCH_TRIAL:
                        expected.update(prior_window=RX_LEAD_TRIAL, prior_fangge_phase=7,
                                        tx_dispatch_version=1, source_seconds=None)
                    elif window == RX_HISTORY_TRIAL:
                        expected.update(hi3372_trial=TX_DISPATCH_TRIAL, prior_window=TX_DISPATCH_TRIAL,
                                        prior_fangge_phase=8, hi3372_reused=True, tx_dispatch_version=1,
                                        rx_history_version=1, source_seconds=None)
                else:
                    expected.update(prior_window=TX_WIRE_TRIAL, prior_fangge_phase=0, prior_connection_phase=3,
                                    idle_handoff=IDLE_HANDOFF, idle_receipt=IDLE_HANDOFF_RECEIPT,
                                    restore_309=TX_PD_READBACK)
            if window == TX_WIRE_TRIAL:
                expected.update(ws63_reused=True, prior_window=TX_PD_TRIAL, original_309_deployment=TX_PD_TRIAL,
                                restore_309=TX_PD_READBACK, tx_wire_version=1, nominal_source_ms=3000,
                                fault_group=True, parked_ingress=True)
    elif "vendor_map_ingress_version" in plan or "live_map_ap0_only" in plan:
        raise ValueError("map ingress requires its own follower and AP0-only window")
    elif build == RX_BASE_TRIAL:
        expected.update(prior_window=CHILD_MAP_TRIAL, vendor_child_map_version=1, vendor_rx_base_version=1,
                        restore_309=CHILD_MAP_READBACK, readback_309_expected=RX_BASE_READBACK)
    elif "vendor_rx_base_version" in plan:
        raise ValueError("RX base requires the dedicated follower build")
    elif window == CHILD_MAP_TRIAL:
        expected.update(prior_window=SED_STAMP_TRIAL, prior_fangge_phase=7, vendor_child_map_version=1,
                        restore_309=RX_STAMP_READBACK, readback_309_expected=CHILD_MAP_READBACK)
    elif "vendor_child_map_version" in plan:
        raise ValueError("child map requires the dedicated follower build")
    if window == LIVE_MAP_TRIAL:
        expected.update(ws63_reused=True, prior_window=RX_BASE_TRIAL, original_309_deployment=RX_BASE_TRIAL,
                        restore_309=RX_BASE_READBACK)
    if window == LIVE_MAP_TRIAL or build in (MAP_INGRESS_TRIAL, *TX_PD_BUILDS):
        expected.update(diagnostic_only=True, performance_eligible=False,
                        live_map_version=1, live_map_delay_ms=400 if build == TX_PD_TRIAL or window in LEAD_IMAGES else 850,
                        host_path_version=2,
                        start_methods_version=2, rx_event_track_version=1, b2_ingress_version=1)
        if any(k in plan for k in ("sed_map_trace_version", "txpd_pc", "hits")):
            raise ValueError("live map cannot use a SED stop")
    elif any(k in plan for k in ("live_map_version", "live_map_delay_ms")):
        raise ValueError("live map requires its own diagnostic window")
    elif window == SED_STAMP_TRIAL:
        expected.update(ws63_reused=True, prior_window=RX_STAMP_TRIAL, original_309_deployment=RX_STAMP_TRIAL,
                        restore_309=RX_STAMP_READBACK, sed_map_trace_version=3, media_txpd_trace=True,
                        txpd_pc=0x3c4fa, hits=1, diagnostic_only=True, performance_eligible=False)
    elif any(k in plan for k in ("original_309_deployment", "sed_map_trace_version", "txpd_pc",
                                 "hits", "diagnostic_only", "performance_eligible")):
        raise ValueError("RX stamp installation cannot use a SED stop")
    aux = plan.get("passive_iq_auxiliary")
    if window != INSTALL_CHECK_TRIAL and "vendor_install_check_version" in plan:
        raise ValueError("unexpected T installation check")
    if window not in (B2_MAP_TRIAL, INSTALL_CHECK_TRIAL) and any(k in plan for k in ("idle_handoff", "idle_receipt", "prior_connection_phase")):
        raise ValueError("unexpected idle handoff")
    if window not in HISTORY_WINDOWS and any(k in plan for k in ("rx_history_version", "hi3372_reused")):
        raise ValueError("unexpected member RX history")
    if window not in (TX_DISPATCH_TRIAL, *HISTORY_WINDOWS) and "tx_dispatch_version" in plan:
        raise ValueError("unexpected Host dispatch observation")
    if window not in LEAD_IMAGES and any(k in plan for k in ("rx_lead_us", "rx_lead_version", "loss_tail_version")):
        raise ValueError("unexpected source delay on historical window")
    if window not in B2_MAP_WINDOWS and any(k in plan for k in ("vendor_b2_map_version", "rx_bracket_version")):
        raise ValueError("unexpected B2 map or idle handoff")
    if (not isinstance(aux, dict) or aux.get("enabled_if_ready") is not (window == TX_WIRE_TRIAL)
            or (window != TX_WIRE_TRIAL and "tx_wire_version" in plan)
            or any(type(plan.get(k)) is not type(v) or plan[k] != v for k, v in expected.items())):
        raise ValueError("invalid RX stamp deployment plan")


def _readback_end(origin):
    if origin == CCM_DUAL_TRIAL:
        return CCM_DUAL_END
    if origin == PARENT_IV_TRIAL:
        return PARENT_IV_END
    if origin in (MEMBER_QUEUE_TRIAL, AC1_TRIAL):
        _rx_edge_pins()
        return RX_EDGE_END
    if origin == TX_RETIRE_TRIAL:
        _tx_retire_pins()
        return TX_RETIRE_END
    if origin in LINK_WINDOWS:
        return LINK_CHECK_END
    if origin in (MAP_INGRESS_TRIAL, *TX_PD_BUILDS):
        return TX_PD_END
    return 0x3c3000


def _verify_ap1_log(directory, marker=None, log_digest=None):
    """Match the command and running-state boundaries to this full 309 XIP dump."""
    command = (directory / "readback.cfg").read_text().splitlines()
    log = (directory / "openocd.log").read_bytes()
    # Collect every marker, including unexpected modes. The only accepted
    # value is constructed from this deployment, frozen plan and fresh read.
    markers = [line for line in command if re.match(r"echo [A-Z0-9_]+_AP1=", line)]
    events = [line for line in log.decode(errors="replace").splitlines()
              if line.startswith(("CODE_BEGIN=", "CODE_END=", "READBACK_FAILED="))
              or re.match(r"[A-Z0-9_]+_AP1=", line)]
    if markers != ([] if marker is None else [f"echo {marker}"]):
        raise ValueError("foreign or missing AP1 command marker")
    expected = ["CODE_BEGIN=running", "CODE_END=running"]
    if marker is not None:
        if log_digest != hashlib.sha256(log).hexdigest():
            raise ValueError("unbound AP1 marker")
        expected.insert(1, marker)
    root = ROOT / "artifacts/ws63-audio"
    # A new read-only diagnostic keeps the installed build's entire range.
    # Its own plan marker and output path must still be unique to this read.
    reuse = _reuse(directory.parent)
    origin = reuse[0] if reuse else directory.parent.name
    size = _readback_end(origin) - 0x230000 if directory.parent.parent == root else 0x193000
    dump = f"ws63_ap1_dump {{{directory/'application.bin'}}} 0x230000 {size:#x}"
    if (events != expected or f"adapter serial {SERIAL}" not in command or "set WS63_FLASH 0" not in command
            or [line for line in command if line.startswith("ws63_ap1_dump ")] != [dump]):
        raise ValueError("AP1 observation does not belong to this read-only window")


def check_map_ingress_preimage(trial):
    """Offline pre-flash check of the new full-area read against both sealed parts."""
    if trial.name != MAP_INGRESS_TRIAL:
        raise ValueError("wrong map ingress trial")
    return _stamp_install(trial, FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR)


def check_tx_pd_preimage(trial):
    """Check the fresh T preimage against the last retired MAP_INGRESS deployment."""
    if trial.name != TX_PD_TRIAL:
        raise ValueError("wrong TX_PD trial")
    return _stamp_install(trial, FANGGE_VENDOR_MEDIA_TX_PD_PAIR)


def check_b2_map_preimage(trial):
    """Check a fresh AP1 dump and actual last retirement before writing any sector."""
    return _stamp_install(trial, FANGGE_VENDOR_MEDIA_B2_MAP_PAIR)


def check_installation_preimage(trial):
    return _stamp_install(trial, FANGGE_VENDOR_INSTALL_CHECK_PAIR)


def _member_rx_retired(pre):
    """The prior T fault exit returned all owned resources. It was not a normal RELEASE."""
    _retired_follower(pre, MEMBER_RX_TRIAL, MEMBER_RX_309_RECEIPT, MEMBER_RX_AP1_RECEIPT, MAP_INGRESS_READBACK)


def _retired_follower(pre, window, receipt_sha, ap1_sha, image):
    prior = ROOT / "artifacts/ws63-audio" / window
    observation = prior / "observe"
    receipt = (observation / "result.json").read_bytes()
    if (hashlib.sha256(receipt).hexdigest() != receipt_sha
            or hashlib.sha256((prior / "readback309/result.json").read_bytes()).hexdigest() != ap1_sha
            or verified_announcer(prior)["readback_sha256"] != image
            or pre != (prior / "readback309/application.bin").read_bytes()):
        raise ValueError(f"unverified {window} predecessor")
    _check_fault_exit(observation, receipt, image)


def _check_fault_exit(observation, receipt, image):
    data = (observation / f"{SERIAL}.uart.bin").read_bytes()
    saved = json.loads(receipt)
    if (saved["serial"] != SERIAL or saved["boot_count"] != 1 or saved["readback_sha256"] != image
            or hashlib.sha256(data).hexdigest() != saved["uart_sha256"]):
        raise ValueError("unbound prior 309 UART")
    marks = label_status_boundaries(data, saved["reset_boundary"]["offset"])
    closing = json.loads((observation / "label-status-parent-retired.json").read_text())
    fields = "native tx rx associated queued inflight rx_used txpd buffers tx_queued tx_inflight tx_done parent_alive"
    exit_row = _row(data, "SERVICE_CHANNEL_FAULT_RETIRED", "generation epoch native_retired " + fields, "CTRL")
    tx = _row(data, "TX_LEDGER", "generation valid submitted programmed returned collected free queued inflight done", "PCM")
    if (marks.get("disconnected") is None or marks["disconnected"] != closing.get("uart_offset")
            or not exit_row or not tx or any(exit_row[k] for k in fields.split())
            or not (exit_row["generation"] == exit_row["epoch"] == exit_row["native_retired"] ==
                    tx["generation"] == tx["valid"] == 1 and tx["free"] == 2
                    and tx["queued"] == tx["inflight"] == tx["done"] == 0
                    and tx["submitted"] == tx["programmed"] == tx["returned"] == tx["collected"] > 0)):
        raise ValueError("unconfirmed prior T retirement")


def _map_ingress_parts(pre):
    root = ROOT / "artifacts/ws63-audio"
    previous = root / LIVE_MAP_TRIAL
    receipt = (previous / "readback309/result.json").read_bytes()
    if (hashlib.sha256(receipt).hexdigest() != LIVE_MAP_AP1_RECEIPT
            or verified_announcer(previous)["readback_sha256"] != RX_BASE_READBACK):
        raise ValueError("unverified LIVE_MAP predecessor")
    prefix = (previous / "readback309/application.bin").read_bytes()
    sector = (root / "hi3372-map-ingress-309-20261213/sector/first.bin").read_bytes()
    if (len(sector) != 4096 or hashlib.sha256(sector).hexdigest() != MAP_INGRESS_SECTOR
            or pre != prefix + sector):
        raise ValueError("prior map ingress application or added sector changed")


def _stamp_install(trial, pair):
    """Bind both the new firmware and the exact prior application region."""
    builds = _stamp_builds()
    if trial.name not in builds:
        raise ValueError("unexpected RX stamp deployment path")
    expected, validate = builds[trial.name]
    if trial.resolve() != ROOT / "artifacts/ws63-audio" / trial.name or pair != expected:
        raise ValueError("wrong RX stamp trial or deployment")
    if trial.name in (MEMBER_QUEUE_TRIAL, AC1_TRIAL, PARENT_IV_TRIAL, CCM_DUAL_TRIAL):
        records = ("application.bin", "result.json", "readback.cfg", "openocd.log")
        inputs = [trial/"plan.json", trial/"flash309/metadata.json"]
        inputs.extend(trial/folder/name for folder in ("preimage309", "readback309") for name in records)
        forbidden = ("live-map-go",) if trial.name == CCM_DUAL_TRIAL else ("passive-transition", "live-map-go")
        if (any(path.resolve() != path.absolute() for path in inputs)
                or (trial/"passive-transition").is_symlink()
                or any((trial/k).exists() or (trial/k).is_symlink() for k in forbidden)):
            raise ValueError("redirected or unrelated MEMBER_QUEUE inputs")
    raw = (trial / "plan.json").read_bytes()
    plan = json.loads(raw)
    validate(plan)
    prior = plan["restore_309"]  # pinned by the selected window validator
    # AP1 writes an absolute dump command even when the offline caller
    # supplied a relative trial. Keep matching the full original path.
    directory = trial.resolve() / "preimage309"
    _verify_ap1_log(directory)
    pre = (directory / "application.bin").read_bytes()
    result = json.loads((directory / "result.json").read_text())
    if (len(pre) != plan["ws63_flash_range"][1] - 0x230000 or hashlib.sha256(pre).hexdigest() != prior
            or result.get("serial") != SERIAL or result.get("scope") != plan["ws63_flash_range"]
            or result.get("original_match") is not True or result.get("sha256_read") != prior
            or result.get("cpu_running_before_and_after") is not True):
        raise ValueError("unverified prior 309 application")
    if trial.name == MAP_INGRESS_TRIAL:
        _map_ingress_parts(pre)
    if trial.name == TX_PD_TRIAL:
        _member_rx_retired(pre)
    if trial.name == B2_MAP_TRIAL:
        _retired_follower(pre, TX_WIRE_TRIAL, TX_WIRE_309_RECEIPT, TX_WIRE_AP1_RECEIPT, TX_PD_READBACK)
    if trial.name == INSTALL_CHECK_TRIAL:
        _retired_follower(pre, RX_HISTORY_TRIAL, RX_HISTORY_309_RECEIPT, RX_HISTORY_AP1_RECEIPT, B2_MAP_READBACK)
    if trial.name == LINK_CHECK_TRIAL and pre != link_predecessor():
        raise ValueError("changed previous image or adjacent application sector")
    if trial.name == IV_LAST_TRIAL and pre != iv_last_predecessor():
        raise ValueError("changed LINK_CHECK predecessor")
    if trial.name == MEMBER_QUEUE_TRIAL and pre != rx_edge_predecessor():
        raise ValueError("changed MEMBER_HISTORY T predecessor")
    if trial.name == AC1_TRIAL and pre != ac1_predecessor():
        raise ValueError("changed MEMBER_AUTH T predecessor")
    if trial.name == PARENT_IV_TRIAL and pre != parent_iv_predecessor():
        raise ValueError("changed AC1 T predecessor or adjacent sector")
    if trial.name == CCM_DUAL_TRIAL and pre != ccm_dual_predecessor():
        raise ValueError("changed previous T before CDC1")
    if trial.name == TX_RETIRE_TRIAL and pre != tx_retire_predecessor():
        raise ValueError("changed MEMBER_CLOCK T predecessor")
    return hashlib.sha256(raw).hexdigest()


def reject_plan():
    """One intrusive post-decision sample. No AP0 live capture or RF sidecar."""
    return dict(ws63_trial=REJECT_TRIAL, ws63_deployment=REJECT_TRIAL,
                original_309_deployment=INSTALL_CHECK_TRIAL, hi3372_trial=TX_DISPATCH_TRIAL,
                role_order="FangGe G / WS63 23121309 T", ws63_signed=FANGGE_VENDOR_INSTALL_CHECK_PAIR[0],
                ws63_package=FANGGE_VENDOR_INSTALL_CHECK_PAIR[1], ws63_elf=INSTALL_CHECK_ELF,
                ws63_source_revision=INSTALL_CHECK_REVISION, readback_309_expected=INSTALL_CHECK_READBACK,
                signed=HOST_DISPATCH_SIGNED, elf=HOST_DISPATCH_ELF, g_source_revision=HOST_DISPATCH_REVISION,
                controller="79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36",
                rounds=1, retry=0, rf_samples=0, capture_seconds=30, source_seconds=None, nominal_frames=300,
                pcm_bytes=320, interval_us=10000, receive_first_us=400000, diagnostic_only=True,
                performance_eligible=False, flash=False, ws63_reused=True, rx_reject_version=1,
                pc=0x3d16a, hits=1, stop="first masked non-bit0 G rejection or timeout regardless of length",
                idle_handoff="hi3372-rx-length-20261213", bcpu_status_window=False)


def check_reject_plan(plan):
    if json.dumps(plan, sort_keys=True) != json.dumps(reject_plan(), sort_keys=True):
        raise ValueError("different one-shot G RX rejection experiment")


def host_cancel_plan():
    """One ordinary media boot after isolating the failed, disconnected G group."""
    pack = ROOT / "artifacts/ws63-audio" / HOST_CANCEL_TRIAL / "verified-pack"
    return dict(ws63_trial=HOST_CANCEL_TRIAL, ws63_deployment=HOST_CANCEL_TRIAL,
                original_309_deployment=INSTALL_CHECK_TRIAL, hi3372_trial=HOST_CANCEL_TRIAL,
                role_order="FangGe G / WS63 23121309 T", ws63_signed=FANGGE_VENDOR_INSTALL_CHECK_PAIR[0],
                ws63_package=FANGGE_VENDOR_INSTALL_CHECK_PAIR[1], ws63_elf=INSTALL_CHECK_ELF,
                ws63_source_revision=INSTALL_CHECK_REVISION, readback_309_expected=INSTALL_CHECK_READBACK,
                signed=HOST_CANCEL_SIGNED, elf=HOST_CANCEL_ELF, g_source_revision=HOST_CANCEL_REVISION,
                controller="79ff4ed49216167ebc3ed79be738004da9b9b5824d6796fdb44f132a368bad36",
                rounds=1, retry=0, rf_samples=0, capture_seconds=30, source_seconds=None, nominal_frames=300,
                pcm_bytes=320, interval_us=10000, receive_first_us=400000, diagnostic_only=True,
                performance_eligible=False, ws63_reused=True, bcpu_status_window=False, media_txpd_trace=False,
                vendor_install=True, stock_bandwidth=1, host_cancel_version=1, host_path_version=2,
                vendor_install_check_version=1, tx_dispatch_version=1, prior_window=REJECT_TRIAL,
                flash_range=[0x2d000, 0x153000], fangge_flash=str(pack/"manifest.json"),
                flash_backup_sha="f25f2385cf8aefde12e0775d2cf1abeea02bcc518b930afd65afbe910885d803",
                fangge_after="b2730bf47636878380b5696c2eccd8399d8b1a5d717be7c1715e1656739c9278",
                stop="one normal window, fail closed on error, no forced loss or retry",
                fault_gate="post-DOWN local drop, distinct A4 completion, matching remove and released group",
                pcm_gate="both formal callbacks, exact content, timed sink, normal STOP/RELEASE, resource balance")


def check_host_cancel_plan(plan):
    if json.dumps(plan, sort_keys=True) != json.dumps(host_cancel_plan(), sort_keys=True):
        raise ValueError("different terminal Host cancellation window")


def group_install_plan():
    """Only the G task samples change. No additional IQ or breakpoint."""
    trial = GROUP_INSTALL_TRIAL
    return dict(host_cancel_plan(), ws63_trial=trial, ws63_deployment=trial, hi3372_trial=trial,
                signed=GROUP_INSTALL_SIGNED, elf=GROUP_INSTALL_ELF, g_source_revision=GROUP_INSTALL_REVISION,
                group_install_version=1, prior_window=HOST_CANCEL_TRIAL, flash_range=[0x2d000,0x154000],
                fangge_flash=str(ROOT/"artifacts/ws63-audio"/trial/"verified-pack/manifest.json"),
                flash_backup_sha="6071822c0200d717a2f5f64adcc0d62b9beffbd189f9b7a88cce3319b9491694",
                fangge_after="a8ac941302d028a78eda75cee80a24e8f1c37c3d5e34ac7491e95162952156f3",
                sample_gate="same live G member before and after each check, stable event and controls, "
                            "accepted 0/0/1/32, two distinct sync words, four valid points, no retry")


def check_group_install_plan(plan):
    if json.dumps(plan, sort_keys=True) != json.dumps(group_install_plan(), sort_keys=True):
        raise ValueError("different protected G installation window")


def link_predecessor():
    """The new image reaches one more application sector than INSTALL_CHECK."""
    base = ROOT / "artifacts/ws63-audio"
    old = (base / GROUP_INSTALL_TRIAL / "readback309/application.bin").read_bytes()
    _retired_follower(old, GROUP_INSTALL_TRIAL,
                      "19f7acbf4d12ac3cc212de6664e5340b991075bbcfe29ede497e270a20e9f89e",
                      "9a0ef672e15575f3a0f2f23e6dfa0f2715fdbda47d17398dcb8650945afbe676",
                      INSTALL_CHECK_READBACK)
    first, second = [(base / name / "application.bin").read_bytes() for name in
                     ("coupler-309-readback-20261125-r1", "hi3372-peer-309-readback-20261205-r2")]
    sector = slice(TX_PD_END-0x230000, LINK_CHECK_END-0x230000)
    data = old + first[sector]
    if (len(old) != sector.start or len(data) != sector.stop or first[sector] != second[sector]
            or hashlib.sha256(data).hexdigest() != LINK_CHECK_PREIMAGE):
        raise ValueError("invalid archived sector or predecessor")
    return data


def link_plan():
    """Keep the installed G. Only T gets the owner-local selector observation."""
    plan = group_install_plan()
    for key in ("original_309_deployment", "flash_range", "fangge_flash", "flash_backup_sha"):
        del plan[key]
    return dict(plan, ws63_trial=LINK_CHECK_TRIAL, ws63_deployment=LINK_CHECK_TRIAL,
                ws63_signed=FANGGE_VENDOR_LINK_CHECK_PAIR[0], ws63_package=FANGGE_VENDOR_LINK_CHECK_PAIR[1],
                ws63_elf=LINK_CHECK_ELF, ws63_source_revision=LINK_CHECK_REVISION,
                readback_309_expected=LINK_CHECK_READBACK, restore_309=LINK_CHECK_PREIMAGE,
                ws63_flash_range=[0x230000,LINK_CHECK_END], ws63_reused=False, hi3372_reused=True,
                prior_window=GROUP_INSTALL_TRIAL, vendor_link_check_version=1,
                link_gate="stable T public fields and both setup checks, G/T sync identities, no extra IQ or retry")


def check_link_plan(plan):
    if json.dumps(plan,sort_keys=True) != json.dumps(link_plan(),sort_keys=True):
        raise ValueError("different T selector observation window")


def check_link_preimage(trial):
    if trial.name != LINK_CHECK_TRIAL:
        raise ValueError("wrong T selector trial")
    return _stamp_install(trial, FANGGE_VENDOR_LINK_CHECK_PAIR)


def iv_last_plan():
    """Hold the G deployment, parent policy, START, clocks, resources and observation fixed."""
    return dict(link_plan(), ws63_trial=IV_LAST_TRIAL, ws63_deployment=IV_LAST_TRIAL,
                ws63_signed=FANGGE_VENDOR_IV_LAST_PAIR[0], ws63_package=FANGGE_VENDOR_IV_LAST_PAIR[1],
                ws63_elf=IV_LAST_ELF, ws63_source_revision=IV_LAST_REVISION,
                readback_309_expected=IV_LAST_READBACK, restore_309=LINK_CHECK_READBACK,
                prior_window=LINK_CHECK_TRIAL, vendor_iv_last_version=1)


def check_iv_last_plan(plan):
    if json.dumps(plan,sort_keys=True) != json.dumps(iv_last_plan(),sort_keys=True):
        raise ValueError("different IV-last comparison window")


def iv_last_predecessor():
    old = (ROOT/"artifacts/ws63-audio"/LINK_CHECK_TRIAL/"readback309/application.bin").read_bytes()
    _retired_follower(old, LINK_CHECK_TRIAL,
                      "df3431541b54b4334d58edd423ff7a5d9ecd802b6ffcac599f8c1a11a3d936f0",
                      "872d1d4f46ca42a63c246d149b27c2508c68a1d73f632271265fb772985aed2e",
                      LINK_CHECK_READBACK)
    return old


def check_iv_last_preimage(trial):
    return _stamp_install(trial, FANGGE_VENDOR_IV_LAST_PAIR)


def member_clock_plan():
    """Keep the IV_LAST T intact. Change only G's clock selection at media arm."""
    plan = iv_last_plan()
    pins = ((MEMBER_CLOCK_SIGNED, plan["signed"]), (MEMBER_CLOCK_ELF, plan["elf"]),
            (MEMBER_CLOCK_REVISION, plan["g_source_revision"]), (MEMBER_CLOCK_AFTER, plan["fangge_after"]))
    if any(not isinstance(new, str) or len(new) != len(old) or not re.fullmatch("[0-9a-f]+", new)
           or new == old for new, old in pins):
        raise ValueError("missing or invalid member clock G release identity")
    del plan["restore_309"], plan["hi3372_reused"]
    trial = MEMBER_CLOCK_TRIAL
    return dict(plan, ws63_trial=trial, ws63_deployment=trial, hi3372_trial=trial,
                ws63_reused=True, original_309_deployment=IV_LAST_TRIAL, prior_window=IV_LAST_TRIAL,
                signed=MEMBER_CLOCK_SIGNED, elf=MEMBER_CLOCK_ELF, g_source_revision=MEMBER_CLOCK_REVISION,
                member_clock_version=1, media_rate_source="sdk-shared-at-arm",
                flash_range=group_install_plan()["flash_range"], flash_backup_sha=plan["fangge_after"],
                fangge_after=MEMBER_CLOCK_AFTER,
                fangge_flash=str(ROOT/"artifacts/ws63-audio"/trial/"verified-pack/manifest.json"))


def check_member_clock_plan(plan):
    if json.dumps(plan, sort_keys=True) != json.dumps(member_clock_plan(), sort_keys=True):
        raise ValueError("different member clock observation window")


def _tx_retire_pins():
    """A candidate is usable only after explicit review of this build and erase extent."""
    signed, package = FANGGE_VENDOR_TX_RETIRE_PAIR
    pins = (TX_RETIRE_MANIFEST, TX_RETIRE_ELF, signed, package, TX_RETIRE_PREIMAGE, TX_RETIRE_READBACK)
    if (any(not isinstance(p, str) or not re.fullmatch("[0-9a-f]{64}", p) for p in pins)
            or len(set(pins)) != len(pins)
            or not isinstance(TX_RETIRE_REVISION, str) or not re.fullmatch("[0-9a-f]{40}", TX_RETIRE_REVISION)
            or TX_RETIRE_REVISION == IV_LAST_REVISION or TX_RETIRE_ELF == IV_LAST_ELF
            or TX_RETIRE_READBACK == IV_LAST_READBACK or FANGGE_VENDOR_TX_RETIRE_PAIR == FANGGE_VENDOR_IV_LAST_PAIR
            or FANGGE_VENDOR_TX_RETIRE_PAIR not in FANGGE_VENDOR_MEDIA_PAIRS
            or any(signed == s or package == p for s, p in FANGGE_VENDOR_MEDIA_PAIRS
                   if (s, p) != FANGGE_VENDOR_TX_RETIRE_PAIR)
            or FANGGE_VENDOR_MEDIA_PAIRS.count(FANGGE_VENDOR_TX_RETIRE_PAIR) != 1
            or TX_RETIRE_END != 0x3c5000 or TX_RETIRE_PREIMAGE != IV_LAST_READBACK):
        raise ValueError("missing or inconsistent TX_RETIRE release identity")


def tx_retire_plan():
    """One new T application paired exclusively with the installed MEMBER_CLOCK G."""
    _tx_retire_pins()
    plan = member_clock_plan()
    for name in ("original_309_deployment", "flash_range", "fangge_flash", "flash_backup_sha"):
        del plan[name]
    return dict(plan, ws63_trial=TX_RETIRE_TRIAL, ws63_deployment=TX_RETIRE_TRIAL,
                prior_window=MEMBER_CLOCK_TRIAL, hi3372_reused=True, ws63_reused=False,
                ws63_signed=FANGGE_VENDOR_TX_RETIRE_PAIR[0], ws63_package=FANGGE_VENDOR_TX_RETIRE_PAIR[1],
                ws63_elf=TX_RETIRE_ELF, ws63_source_revision=TX_RETIRE_REVISION,
                readback_309_expected=TX_RETIRE_READBACK, restore_309=TX_RETIRE_PREIMAGE,
                ws63_flash_range=[0x230000, TX_RETIRE_END], vendor_tx_retire_version=1)


def check_tx_retire_plan(plan):
    if json.dumps(plan, sort_keys=True) != json.dumps(tx_retire_plan(), sort_keys=True):
        raise ValueError("different TX_RETIRE observation window")


def member_history_plan():
    """Change G observations only. T must be re-read without a firmware write."""
    plan = tx_retire_plan()
    signed = MEMBER_HISTORY_SIGNED
    pins = (signed, MEMBER_HISTORY_ELF, MEMBER_HISTORY_AFTER)
    if (any(not isinstance(p, str) or not re.fullmatch('[0-9a-f]{64}', p) for p in pins)
            or len(set((*pins, plan['signed'], plan['elf'], plan['fangge_after']))) != 6
            or not isinstance(MEMBER_HISTORY_REVISION, str)
            or not re.fullmatch('[0-9a-f]{40}', MEMBER_HISTORY_REVISION)
            or MEMBER_HISTORY_REVISION == plan['g_source_revision']):
        raise ValueError('invalid member history image pins')
    del plan['restore_309'], plan['hi3372_reused']
    trial = MEMBER_HISTORY_TRIAL
    return dict(plan, ws63_trial=trial, ws63_deployment=trial, hi3372_trial=trial,
                ws63_reused=True, original_309_deployment=TX_RETIRE_TRIAL, prior_window=TX_RETIRE_TRIAL,
                signed=signed, elf=MEMBER_HISTORY_ELF, g_source_revision=MEMBER_HISTORY_REVISION,
                member_history_version=1, member_remote_features_version=1, member_gap_us=80000,
                member_history_points=44, flash_range=group_install_plan()['flash_range'],
                flash_backup_sha=plan['fangge_after'], fangge_after=MEMBER_HISTORY_AFTER,
                fangge_flash=str(ROOT/'artifacts/ws63-audio'/trial/'verified-pack/manifest.json'))


def check_member_history_plan(plan):
    if json.dumps(plan, sort_keys=True) != json.dumps(member_history_plan(), sort_keys=True):
        raise ValueError("different member history observation window")


def _rx_edge_pins():
    """Both releases must be distinct from the last G and T at the same erase extents."""
    _tx_retire_pins()
    pair = FANGGE_VENDOR_RX_EDGE_PAIR
    pins = (RX_EDGE_MANIFEST, RX_EDGE_ELF, RX_EDGE_READBACK, RX_EDGE_PREIMAGE,
            MEMBER_QUEUE_SIGNED, MEMBER_QUEUE_ELF, MEMBER_QUEUE_AFTER,
            TX_RETIRE_MANIFEST, TX_RETIRE_ELF, *FANGGE_VENDOR_TX_RETIRE_PAIR,
            MEMBER_HISTORY_SIGNED, MEMBER_HISTORY_ELF, MEMBER_HISTORY_AFTER)
    revisions = (RX_EDGE_REVISION, MEMBER_QUEUE_REVISION, TX_RETIRE_REVISION, MEMBER_HISTORY_REVISION)
    if (not isinstance(pair, tuple) or len(pair) != 2 or FANGGE_VENDOR_MEDIA_PAIRS.count(pair) != 1
            or MEMBER_WINDOWS[MEMBER_QUEUE_TRIAL].pair != pair
            or MEMBER_WINDOWS[MEMBER_QUEUE_TRIAL].signed != MEMBER_QUEUE_SIGNED
            or any(pair[0] == s or pair[1] == p for s, p in FANGGE_VENDOR_MEDIA_PAIRS if (s, p) != pair)
            or any(not isinstance(p, str) or not re.fullmatch("[0-9a-f]{64}", p) for p in (*pins, *pair))
            or len(set((*pins, *pair))) != len(pins) + 2
            or any(not isinstance(p, str) or not re.fullmatch("[0-9a-f]{40}", p) for p in revisions)
            or len(set(revisions)) != len(revisions)
            or RX_EDGE_END != TX_RETIRE_END or RX_EDGE_PREIMAGE != TX_RETIRE_READBACK):
        raise ValueError("missing or inconsistent RX_EDGE release identity")


def member_queue_plan():
    """One fresh G/T deployment. Inherit all history, protection and retirement gates."""
    _rx_edge_pins()
    plan = member_history_plan()
    del plan["original_309_deployment"]
    trial = MEMBER_QUEUE_TRIAL
    return dict(plan, ws63_trial=trial, ws63_deployment=trial, hi3372_trial=trial,
                ws63_reused=False, prior_window=MEMBER_HISTORY_TRIAL,
                ws63_signed=FANGGE_VENDOR_RX_EDGE_PAIR[0], ws63_package=FANGGE_VENDOR_RX_EDGE_PAIR[1],
                ws63_elf=RX_EDGE_ELF, ws63_source_revision=RX_EDGE_REVISION,
                readback_309_expected=RX_EDGE_READBACK, restore_309=RX_EDGE_PREIMAGE,
                signed=MEMBER_QUEUE_SIGNED, elf=MEMBER_QUEUE_ELF, g_source_revision=MEMBER_QUEUE_REVISION,
                flash_backup_sha=plan["fangge_after"], fangge_after=MEMBER_QUEUE_AFTER,
                fangge_flash=str(ROOT/"artifacts/ws63-audio"/trial/"verified-pack/manifest.json"),
                member_queue_version=1, vendor_rxpd_window_version=1)


def check_member_queue_plan(plan):
    if json.dumps(plan, sort_keys=True) != json.dumps(member_queue_plan(), sort_keys=True):
        raise ValueError("different MEMBER_QUEUE observation window")


def member_auth_plan():
    """Replace G only. Keep the installed RX_EDGE T and require a distinct full read."""
    plan = member_queue_plan()
    trial = MEMBER_AUTH_TRIAL
    pins = (MEMBER_AUTH_SIGNED, MEMBER_AUTH_ELF, MEMBER_AUTH_AFTER)
    prior = (MEMBER_QUEUE_SIGNED, MEMBER_QUEUE_ELF, MEMBER_QUEUE_AFTER,
             MEMBER_HISTORY_SIGNED, MEMBER_HISTORY_ELF, MEMBER_HISTORY_AFTER,
             MEMBER_CLOCK_SIGNED, MEMBER_CLOCK_ELF, MEMBER_CLOCK_AFTER,
             *FANGGE_VENDOR_RX_EDGE_PAIR, RX_EDGE_ELF, RX_EDGE_READBACK)
    if (any(not isinstance(p, str) or not re.fullmatch("[0-9a-f]{64}", p) or p in prior for p in pins)
            or len(set(pins)) != len(pins) or not isinstance(MEMBER_AUTH_REVISION, str)
            or not re.fullmatch("[0-9a-f]{40}", MEMBER_AUTH_REVISION)
            or MEMBER_AUTH_REVISION in (MEMBER_QUEUE_REVISION, MEMBER_HISTORY_REVISION, MEMBER_CLOCK_REVISION, RX_EDGE_REVISION)
            or MEMBER_WINDOWS[trial].signed != MEMBER_AUTH_SIGNED
            or MEMBER_WINDOWS[trial].pair != FANGGE_VENDOR_RX_EDGE_PAIR):
        raise ValueError("missing or inconsistent MEMBER_AUTH release identity")
    del plan["restore_309"]
    return dict(plan, ws63_trial=trial, ws63_deployment=trial, hi3372_trial=trial,
                ws63_reused=True, original_309_deployment=MEMBER_QUEUE_TRIAL, prior_window=MEMBER_QUEUE_TRIAL,
                signed=MEMBER_AUTH_SIGNED, elf=MEMBER_AUTH_ELF, g_source_revision=MEMBER_AUTH_REVISION,
                flash_backup_sha=plan["fangge_after"], fangge_after=MEMBER_AUTH_AFTER,
                fangge_flash=str(ROOT/"artifacts/ws63-audio"/trial/"verified-pack/manifest.json"),
                member_auth_version=1)


def check_member_auth_plan(plan):
    if json.dumps(plan, sort_keys=True) != json.dumps(member_auth_plan(), sort_keys=True):
        raise ValueError("different MEMBER_AUTH observation window")


def ac1_plan():
    """One fresh T installation with the sealed, unchanged MEMBER_AUTH G."""
    plan = member_auth_plan()
    for key in ("original_309_deployment", "flash_range", "fangge_flash", "flash_backup_sha"):
        del plan[key]
    return dict(plan, ws63_trial=AC1_TRIAL, ws63_deployment=AC1_TRIAL, prior_window=MEMBER_AUTH_TRIAL,
                hi3372_reused=True, ws63_reused=False, vendor_ac1_version=1,
                ws63_signed=FANGGE_VENDOR_AC1_PAIR[0], ws63_package=FANGGE_VENDOR_AC1_PAIR[1],
                ws63_elf=AC1_ELF, ws63_source_revision=AC1_REVISION,
                readback_309_expected=AC1_READBACK, restore_309=RX_EDGE_READBACK,
                suite_gate="boot support, pre-announce readback, AC1/HA1 CM, encrypted and integrity protected")


def check_ac1_plan(plan):
    if json.dumps(plan, sort_keys=True) != json.dumps(ac1_plan(), sort_keys=True):
        raise ValueError("different AC1 observation window")


def parent_iv_plan():
    return dict(ac1_plan(), ws63_trial=PARENT_IV_TRIAL, ws63_deployment=PARENT_IV_TRIAL,
                prior_window=AC1_TRIAL, vendor_parent_iv_version=1,
                ws63_signed=FANGGE_VENDOR_PARENT_IV_PAIR[0], ws63_package=FANGGE_VENDOR_PARENT_IV_PAIR[1],
                ws63_elf=PARENT_IV_ELF, ws63_source_revision=PARENT_IV_REVISION,
                readback_309_expected=PARENT_IV_READBACK, restore_309=PARENT_IV_PREIMAGE,
                ws63_flash_range=[0x230000, PARENT_IV_END],
                iv_scope="isolated synthetic member only; no cross-link nonce uniqueness or security pass")


def check_parent_iv_plan(plan):
    if json.dumps(plan, sort_keys=True) != json.dumps(parent_iv_plan(), sort_keys=True):
        raise ValueError("different installed-parent observation window")


def ccm_dual_plan():
    """One protected normal member, two new witnesses, one independent capture."""
    trial = CCM_DUAL_TRIAL
    # rf_samples is the number of endpoint-internal RF observations (none).
    # The independent instrument has its own data, receipt and completeness.
    aux = dict(enabled_if_ready=True, required_before_boot=True, attempts=1, repeat=0,
               trigger_delay_ns=450000000, scans=33554432, channels=['RX1 antenna','RX2 309 coupler'],
               center_hz=2441000000, rate=16000000, bandwidth_hz=10000000,
               boot='f3263f9b-f1ef-4a10-9380-fee1724fdb1a', serial='db6454314f3a2e2e')
    return dict(ac1_plan(), ws63_trial=trial, ws63_deployment=trial, hi3372_trial=trial,
                prior_window=PARENT_IV_TRIAL, hi3372_reused=False, ws63_reused=False,
                signed=CCM_SELECTOR_SIGNED, elf=CCM_SELECTOR_ELF, fangge_after=CCM_SELECTOR_AFTER,
                g_source_revision="ea8e47cd7766daac7fb3061d2b6a0823f7d78fad",
                flash_range=[0x2d000,0x155000], flash_backup_sha=CCM_SELECTOR_BEFORE,
                fangge_flash=str(ROOT/"artifacts/ws63-audio"/trial/"verified-pack/manifest.json"),
                ws63_signed=FANGGE_VENDOR_CCM_PAIR[0], ws63_package=FANGGE_VENDOR_CCM_PAIR[1],
                ws63_elf=CCM_DUAL_ELF, ws63_source_revision=CCM_DUAL_REVISION,
                readback_309_expected=CCM_DUAL_READBACK, restore_309=PARENT_IV_READBACK,
                ws63_flash_range=[0x230000,CCM_DUAL_END], vendor_ccm_selector_version=1,
                passive_iq_auxiliary=aux, ccm_dual_version=1,
                link_gate="unchanged live AC1 checks, distinct parent and child, one paired IQ acquisition",
                mic_gate="unique protected PDU and independent in-device result, CRC or RXPD alone insufficient")


def check_ccm_dual_plan(plan):
    if json.dumps(plan, sort_keys=True) != json.dumps(ccm_dual_plan(), sort_keys=True):
        raise ValueError("different paired CDC1 observation window")


class MemberWindow(NamedTuple):
    signed: str
    pair: tuple
    flags: str
    verify: Callable


# The installed T image is shared by two windows. It cannot select the G image.
MEMBER_WINDOWS = {
    MEMBER_CLOCK_TRIAL: MemberWindow(MEMBER_CLOCK_SIGNED, FANGGE_VENDOR_IV_LAST_PAIR,
                                     'member-clock-1', check_member_clock_plan),
    TX_RETIRE_TRIAL: MemberWindow(MEMBER_CLOCK_SIGNED, FANGGE_VENDOR_TX_RETIRE_PAIR,
                                 'member-clock-1', check_tx_retire_plan),
    MEMBER_HISTORY_TRIAL: MemberWindow(MEMBER_HISTORY_SIGNED, FANGGE_VENDOR_TX_RETIRE_PAIR,
                                      'member-history-1', check_member_history_plan),
    MEMBER_QUEUE_TRIAL: MemberWindow(MEMBER_QUEUE_SIGNED, FANGGE_VENDOR_RX_EDGE_PAIR,
                                    'member-queue-1', check_member_queue_plan),
    MEMBER_AUTH_TRIAL: MemberWindow(MEMBER_AUTH_SIGNED, FANGGE_VENDOR_RX_EDGE_PAIR,
                                   'member-auth-1', check_member_auth_plan),
    AC1_TRIAL: MemberWindow(MEMBER_AUTH_SIGNED, FANGGE_VENDOR_AC1_PAIR,
                            'member-auth-1', check_ac1_plan),
    PARENT_IV_TRIAL: MemberWindow(MEMBER_AUTH_SIGNED, FANGGE_VENDOR_PARENT_IV_PAIR,
                                 'member-auth-1', check_parent_iv_plan),
    CCM_DUAL_TRIAL: MemberWindow(CCM_SELECTOR_SIGNED, FANGGE_VENDOR_CCM_PAIR,
                                'ccm-selector-1', check_ccm_dual_plan),
}


def check_tx_retire_build(build):
    """Offline build gate, shared by the pre-write check and the AP1 reader."""
    _tx_retire_pins()
    return _check_member_build(build, rx_edge=False)


def check_rx_edge_build(build):
    """RX_EDGE is exactly the TX_RETIRE profile plus the bounded descriptor window."""
    _rx_edge_pins()
    return _check_member_build(build, rx_edge=True)


def check_ac1_build(build):
    _rx_edge_pins()
    return _check_member_build(build, rx_edge=True, ac1=True)


def check_parent_iv_build(build):
    _rx_edge_pins()
    return _check_member_build(build, rx_edge=True, ac1=True, parent_iv=True)


def check_ccm_dual_build(build):
    _rx_edge_pins()
    return _check_member_build(build, rx_edge=True, ac1=True, ccm=True)


def _check_member_build(build, *, rx_edge, ac1=False, parent_iv=False, ccm=False):
    if ccm and (not (rx_edge and ac1) or parent_iv):
        raise ValueError("CDC1 is an additive AC1 observation only")
    versions = ("vendor_child_map", "vendor_rx_base", "vendor_tx_pd", "vendor_b2_map",
                "vendor_install_check", "vendor_link_check", "vendor_iv_last", "vendor_tx_retire")
    sites = {"child_enable_key_iv_sites", "retire_clock_call", "retire_clock_sample", "retire_after_close"}
    if rx_edge:
        kind, name, flag = "RX_EDGE", RX_EDGE_BUILD, "--vendor-rxpd-window"
        prior, prior_sha = TX_RETIRE_BUILD, TX_RETIRE_MANIFEST
        manifest_sha, revision, elf = RX_EDGE_MANIFEST, RX_EDGE_REVISION, RX_EDGE_ELF
        pair, length, end, digest = FANGGE_VENDOR_RX_EDGE_PAIR, 1657536, RX_EDGE_END, RX_EDGE_READBACK
        versions += ("vendor_rxpd_window",)
        sites.update(("edge_at_descriptor", "edge_after_close"))
        if ac1:
            prior, prior_sha = name, manifest_sha
            kind, name, flag = "AC1", AC1_BUILD, "--vendor-ac1"
            manifest_sha, revision, elf = AC1_MANIFEST, AC1_REVISION, AC1_ELF
            pair, length, digest = FANGGE_VENDOR_AC1_PAIR, 1658816, AC1_READBACK
            versions += ("vendor_ac1",)
            sites.update("protected_suite_"+fn for fn in (
                "observe_suite_query", "ws63_native_hci_select_ac1", "uapi_gle_set_secu_params",
                "sapi_gle_set_security_params", "gle_sm_set_security_params", "ws63_native_hci_ac1_current"))
            if ccm:
                prior, prior_sha = name, manifest_sha
                kind, name, flag = "CDC1", CCM_DUAL_BUILD, "--vendor-ccm-selector"
                manifest_sha, revision, elf = CCM_DUAL_MANIFEST, CCM_DUAL_REVISION, CCM_DUAL_ELF
                pair, length, end, digest = FANGGE_VENDOR_CCM_PAIR, 1661184, CCM_DUAL_END, CCM_DUAL_READBACK
                versions += ("vendor_ccm_selector",)
            elif parent_iv:
                prior, prior_sha = name, manifest_sha
                kind, name, flag = "PARENT_IV", PARENT_IV_BUILD, "--vendor-parent-iv"
                manifest_sha, revision, elf = PARENT_IV_MANIFEST, PARENT_IV_REVISION, PARENT_IV_ELF
                pair, length, end, digest = FANGGE_VENDOR_PARENT_IV_PAIR, 1659200, PARENT_IV_END, PARENT_IV_READBACK
                versions += ("vendor_parent_iv",)
                sites.add("parent_iv_owned_copy")
    else:
        kind, name, flag = "TX_RETIRE", TX_RETIRE_BUILD, "--vendor-tx-retire"
        prior = "build-fangge-media-309-iv-last-20261214"
        prior_sha = "ae4101069c67e222422afb5e8e8daa78fade9b2a7842ac4fe511ca4ef13e3b9f"
        manifest_sha, revision, elf = TX_RETIRE_MANIFEST, TX_RETIRE_REVISION, TX_RETIRE_ELF
        pair, length, end, digest = FANGGE_VENDOR_TX_RETIRE_PAIR, 1656512, TX_RETIRE_END, TX_RETIRE_READBACK
    base = ROOT/"artifacts/ws63-audio"
    build = Path(build).absolute()
    if build != base/name or build.resolve() != build:
        raise ValueError(f"wrong {kind} build directory")

    def pinned(path, expected):
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"missing or redirected {kind} input " + path.name)
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"changed {kind} input " + path.name)
        return data

    baseline = json.loads(pinned(base/prior/"manifest.json", prior_sha))
    manifest = json.loads(pinned(build/"manifest.json", manifest_sha))
    argv = baseline["driver_command"]["argv"]
    if (manifest["repository"]["base_commit"] != revision
            or manifest["driver_command"]["argv"] != argv[:2] + [name] + argv[3:] + [flag]
            or any(type(manifest.get(k+"_version")) is not int or manifest[k+"_version"] != 1 for k in versions)):
        raise ValueError(f"different {kind} build profile")

    def artifact(filename, expected):
        data = pinned(build/filename, expected)
        if manifest["files"][filename] != dict(size=len(data), sha256=expected):
            raise ValueError(f"unbound {kind} build input " + filename)
        return data

    artifact("ws63-audio.elf", elf)
    image = artifact("ws63-audio-sign.bin", pair[0])
    package = artifact("ws63-audio-app.fwpkg", pair[1])
    audit = "query-responder-link-audit.json"
    checks = json.loads(artifact(audit, manifest["files"][audit]["sha256"]))
    if (not sites <= checks.keys() or not all(v is True for v in checks.values()) or len(image) != length
            or package.count(image) != 1 or package.index(image) != 31940
            or peer_announcer_interval(len(image)) != (0x230000, end)
            or hashlib.sha256(image.ljust(end - 0x230000, b"\xff")).hexdigest() != digest):
        raise ValueError(f"unverified {kind} package, link audit or padded readback")
    return peer_announcer_metadata(image, package)


def rx_edge_predecessor():
    """Bind the latest retired T and its fresh AP1 read back to the TX_RETIRE installation."""
    _rx_edge_pins()
    old = (ROOT/"artifacts/ws63-audio"/MEMBER_HISTORY_TRIAL/"readback309/application.bin").read_bytes()
    _retired_follower(old, MEMBER_HISTORY_TRIAL, MEMBER_HISTORY_309_RECEIPT, MEMBER_HISTORY_AP1_RECEIPT,
                      RX_EDGE_PREIMAGE)
    return old


def check_rx_edge_preimage(trial):
    if trial.name != MEMBER_QUEUE_TRIAL:
        raise ValueError("wrong RX_EDGE trial")
    return _stamp_install(trial, FANGGE_VENDOR_RX_EDGE_PAIR)


def ac1_predecessor():
    old = (ROOT/"artifacts/ws63-audio"/MEMBER_AUTH_TRIAL/"readback309/application.bin").read_bytes()
    _retired_follower(old, MEMBER_AUTH_TRIAL,
                      "0f7b4220c14e789d1839b42dab718b23888ae99f318c80179c11ac5fa346b1c6",
                      "38a87e2670a98cd5d3c846da7a5a60a220b976c57379be423b274fde659fef9b",
                      RX_EDGE_READBACK)
    return old


def check_ac1_preimage(trial):
    if trial.name != AC1_TRIAL:
        raise ValueError("wrong protected suite trial")
    return _stamp_install(trial, FANGGE_VENDOR_AC1_PAIR)


def parent_iv_predecessor():
    """Retired AC1 image plus the next sector, independently archived twice."""
    base = ROOT/"artifacts/ws63-audio"
    old = (base/AC1_TRIAL/"readback309/application.bin").read_bytes()
    _retired_follower(old, AC1_TRIAL,
                      "081633baaec076208b2c9ea7ccdcd72a51e2ea9713769b5b3b7e4b2f575ba13a",
                      "d2dd5983ec86bf3414fcd7ab7a81dc19c09f50fc21cd05982047f794f3636792",
                      AC1_READBACK)
    sector = slice(len(old), PARENT_IV_END-0x230000)
    a, b = [(base/name/"application.bin").read_bytes()[sector] for name in
            ("coupler-309-readback-20261125-r1", "hi3372-peer-309-readback-20261205-r2")]
    if len(a) != 4096 or a != b or hashlib.sha256(old+a).hexdigest() != PARENT_IV_PREIMAGE:
        raise ValueError("invalid AC1 preimage or adjacent application sector")
    return old+a


def check_parent_iv_preimage(trial):
    if trial.name != PARENT_IV_TRIAL:
        raise ValueError("wrong installed-parent trial")
    return _stamp_install(trial, FANGGE_VENDOR_PARENT_IV_PAIR)


def ccm_dual_predecessor():
    prior = ROOT/"artifacts/ws63-audio"/PARENT_IV_TRIAL
    old = (prior/"readback309/application.bin").read_bytes()
    _retired_follower(old, PARENT_IV_TRIAL,
                      "99cd2973861f3fe5b0d60ff706a7a0bed1ee099a70a10826b344ce1c05507e66",
                      "306b2176904431879b331eefba49445fd758f2e7e1f8fd98b7f577400fe53928",
                      PARENT_IV_READBACK)
    return old


def check_ccm_dual_preimage(trial):
    if trial.name != CCM_DUAL_TRIAL:
        raise ValueError("wrong paired CDC1 deployment")
    return _stamp_install(trial, FANGGE_VENDOR_CCM_PAIR)


def tx_retire_predecessor():
    """The last sealed T receipt covers exactly the same application sectors."""
    _tx_retire_pins()
    old = (ROOT/"artifacts/ws63-audio"/MEMBER_CLOCK_TRIAL/"readback309/application.bin").read_bytes()
    _retired_follower(old, MEMBER_CLOCK_TRIAL,
                      "0b8efde51782fa452a9f55f290f9e8146ea96273a18ce51ff460d4bfbee81242",
                      "d61814e0ddf7979ba562a3711ef195f30c70bbd73582212ffb8cff733fe8a37a",
                      TX_RETIRE_PREIMAGE)
    return old


def check_tx_retire_preimage(trial):
    if trial.name != TX_RETIRE_TRIAL:
        raise ValueError("wrong TX_RETIRE trial")
    return _stamp_install(trial, FANGGE_VENDOR_TX_RETIRE_PAIR)


def _deployment(trial):
    """Verify the installed image, binding any fresh AP1 read to its own plan."""
    reuse = _reuse(trial)
    if reuse is None:
        flash = json.loads((trial / "flash309/metadata.json").read_text())
        pair = (flash.get('image_sha256'), flash.get('package_sha256'))
        build = {MEMBER_QUEUE_TRIAL: RX_EDGE_BUILD, AC1_TRIAL: AC1_BUILD,
                 PARENT_IV_TRIAL: PARENT_IV_BUILD, CCM_DUAL_TRIAL: CCM_DUAL_BUILD}.get(trial.name)
        if build:
            package = ROOT/"artifacts/ws63-audio"/build/"ws63-audio-app.fwpkg"
            command = flash.get("flash")
            if (not isinstance(command, list) or command[-2:] != ["flash", str(package)]
                    or any(type(flash.get(key)) is not int or flash[key] != 0 for key in ("reset_exit", "flash_exit"))):
                raise ValueError("wrong RX_EDGE package path or incomplete flash")
        builds = _stamp_builds()
        if trial.name in builds or any(pair == expected for expected, _ in builds.values()):
            return flash, _stamp_install(trial, pair)
        return flash, None
    origin, flash_digest, pair, image_digest, _ = reuse
    root = ROOT / "artifacts/ws63-audio"
    if trial.resolve() != root / trial.name or (trial / "flash309").exists() or (trial / "flash309").is_symlink():
        raise ValueError("read-only window requires the original installation")
    if trial.name == MEMBER_AUTH_TRIAL:
        inputs = (trial/"plan.json", *(trial/"readback309"/name for name in
                  ("application.bin", "result.json", "readback.cfg", "openocd.log")))
        if any(path.resolve() != path.absolute() for path in inputs):
            raise ValueError("redirected MEMBER_AUTH inputs")
    raw = (trial / "plan.json").read_bytes()
    plan = json.loads(raw)
    expected = dict(original_309_deployment=origin, ws63_deployment=trial.name,
                    ws63_trial=trial.name, rounds=1, retry=0, ws63_signed=pair[0],
                    ws63_package=pair[1], readback_309_expected=image_digest)
    g_installs = {MEMBER_AUTH_TRIAL: check_member_auth_plan,
                  MEMBER_HISTORY_TRIAL: check_member_history_plan, MEMBER_CLOCK_TRIAL: check_member_clock_plan,
                  GROUP_INSTALL_TRIAL: check_group_install_plan,
                  HOST_CANCEL_TRIAL: check_host_cancel_plan}
    if trial.name in g_installs:
        g_installs[trial.name](plan)
        if any((trial/name).exists() or (trial/name).is_symlink()
               for name in ("preimage309", "passive-transition", "live-map-go")):
            raise ValueError("G replacement requires the installed 309 and no sidecar")
    elif trial.name == REJECT_TRIAL:
        check_reject_plan(plan)
        if any((trial/name).exists() for name in ("flash3372","verified-pack","first-boot","preimage309",
                                                  "passive-transition","live-map-go")):
            raise ValueError("rejection observation reuses the two installed images only")
    elif trial.name in LEAD_IMAGES:
        _check_stamp_plan(plan, trial.name)
        if trial.name == TX_DISPATCH_TRIAL:
            _retired_follower((root / origin / "readback309/application.bin").read_bytes(),
                              RX_LEAD_TRIAL, RX_LEAD_309_RECEIPT, RX_LEAD_AP1_RECEIPT, image_digest)
        elif trial.name == RX_HISTORY_TRIAL:
            if any((trial / name).exists() for name in ("flash3372", "verified-pack", "first-boot")):
                raise ValueError("member RX history requires both existing installations")
            _retired_follower((root / origin / "readback309/application.bin").read_bytes(),
                              TX_DISPATCH_TRIAL, TX_DISPATCH_309_RECEIPT, TX_DISPATCH_AP1_RECEIPT, image_digest)
        if (trial / "preimage309").exists() or (trial / "passive-transition").exists():
            raise ValueError("RX lead cannot reflash the follower or acquire IQ")
    elif trial.name == TX_WIRE_TRIAL:
        check_tx_wire_plan(plan)
        if (trial / "preimage309").exists() or (trial / "flash3372").exists():
            raise ValueError("TX_WIRE cannot install either firmware")
    elif trial.name == MEMBER_RX_TRIAL:
        check_member_rx_plan(plan)
    elif trial.name == LIVE_MAP_TRIAL:
        check_live_map_plan(plan)
    elif trial.name == SED_STAMP_TRIAL:
        check_sed_stamp_plan(plan)
    elif trial.name == HANDOFF_TRIAL:
        expected.update(tx_handoff_version=1, query_start_version=1, media_txpd_trace=False,
                        bcpu_status_window=False, ws63_reused=True, hi3372_trial=trial.name)
        if 'sed_map_trace_version' in plan:
            raise ValueError("handoff cannot use a SED stop")
    else:
        expected.update(sed_map_trace_version=3, media_txpd_trace=True,
                        diagnostic_only=True, performance_eligible=False)
    if trial.name in (HANDOFF_TRIAL, SED_TRIAL) and any(k in plan for k in (
            "rx_stamp_version", "vendor_rx_base_version", "vendor_child_map_version",
            "live_map_version", "live_map_delay_ms", "vendor_map_ingress_version", "live_map_ap0_only",
            "member_rx_version", "vendor_tx_pd_version", "member_queue_version", "vendor_rxpd_window_version",
            "member_auth_version")):
        raise ValueError("unexpected follower diagnostic in legacy read-only window")
    if any(type(plan.get(k)) is not type(v) or plan[k] != v for k, v in expected.items()):
        raise ValueError("unbound read-only plan")
    flash = _verified_installation(root / origin, flash_digest, pair, image_digest)
    return flash, hashlib.sha256(raw).hexdigest()


def _verified_installation(original, flash_digest, pair, image_digest):
    """Check the original deployment and retirement before a separate AP1 read."""
    origin = original.name
    metadata = (original / "flash309/metadata.json").read_bytes()
    if hashlib.sha256(metadata).hexdigest() != flash_digest:
        raise ValueError("changed installation receipt")
    flash = json.loads(metadata)
    if origin in (*TX_PD_BUILDS, IV_LAST_TRIAL, TX_RETIRE_TRIAL, MEMBER_QUEUE_TRIAL):
        ap1, retired = {
            MEMBER_QUEUE_TRIAL:(MEMBER_QUEUE_AP1_RECEIPT, MEMBER_QUEUE_309_RECEIPT),
            TX_RETIRE_TRIAL:(TX_RETIRE_AP1_RECEIPT, TX_RETIRE_309_RECEIPT),
            IV_LAST_TRIAL:(IV_LAST_AP1_RECEIPT, IV_LAST_309_RECEIPT),
            B2_MAP_TRIAL:(B2_MAP_AP1_RECEIPT, B2_MAP_309_RECEIPT),
            TX_PD_TRIAL:(TX_PD_AP1_RECEIPT, TX_PD_309_RECEIPT),
            INSTALL_CHECK_TRIAL:("3ce633d2888eb24ebf278d90ff1bc67a888b896760ca9fceac42e6a49ebd92e2",
                                 "7e694fb20f2f02e3f44e15dab0bd491ffa57ca4be2b228792192697abcaf6caf")
        }[origin]
        receipt = (original / "observe/result.json").read_bytes()
        if (hashlib.sha256(receipt).hexdigest() != retired or
                hashlib.sha256((original / "readback309/result.json").read_bytes()).hexdigest() != ap1):
            raise ValueError("changed 309 deployment or retirement receipt")
        _check_fault_exit(original / "observe", receipt, image_digest)
    if origin in (RX_BASE_TRIAL, MAP_INGRESS_TRIAL):
        prior_receipt = (original / "readback309/result.json").read_bytes()
        name, digest = (("MAP_INGRESS", MAP_INGRESS_AP1_RECEIPT) if origin == MAP_INGRESS_TRIAL
                        else ("RX_BASE", RX_BASE_AP1_RECEIPT))
        if hashlib.sha256(prior_receipt).hexdigest() != digest:
            raise ValueError(f"changed {name} AP1 receipt")
    # Revalidate the plan-bound original AP1 log, XIP and before-image
    # before issuing a distinct read-only marker for this diagnostic.
    identity = verified_announcer(original) if origin in _stamp_builds() else _verified_image(original, flash)
    end = _readback_end(origin)
    if ((identity["image"], identity["package_sha256"]) != pair or
            identity["verified_scope"] != [0x230000, end] or identity["readback_sha256"] != image_digest):
        raise ValueError("unverified original 309 image")
    return flash


def _verified_image(trial, flash):
    before = json.loads((trial / "readback309/result.json").read_text())
    pair = (flash['image_sha256'], flash['package_sha256'])
    identity = peer_announcer_identity(*pair)
    if pair in FANGGE_VENDOR_MEDIA_PAIRS and flash.get('candidate_and_package_contract') != identity:
        raise ValueError("media follower receipt does not match its frozen image and package")
    length = before["signed_image_length"]
    begin, end = peer_announcer_interval(length)
    if (flash["serial"] != SERIAL or flash.get("entry") != "ws63-audio"
            or flash.get("peer_announcer") is not True or flash.get("coupler_rf")
            or flash.get("terminal") is not True or flash.get("phase") != "finished"
            or flash.get("reset_exit") != 0 or flash.get("flash_exit") != 0
            or before["serial"] != SERIAL or before["scope"] != [begin, end]
            or [flash["application_begin"], flash["application_end"]] != [begin, end]
            or before["bytes_read"] != end - begin
            or any(before.get(k) is not True for k in ("same_signed_image", "whole_range_matches",
                                                       "cpu_running_before_and_after", "erased_pad"))):
        raise ValueError("verified 309 standard announcer image required")
    data = (trial / "readback309/application.bin").read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if (len(data) != end - begin or actual != before["sha256_read"]
            or hashlib.sha256(data[:length]).hexdigest() != flash["image_sha256"]
            or data[length:] != b'\xff' * (end - begin - length)):
        raise ValueError("309 XIP bytes differ from the frozen signed image or its erased padding")
    return dict(image=flash["image_sha256"], package_sha256=flash["package_sha256"],
                candidate_and_package_contract=identity, verified_scope=[begin, end], readback_sha256=actual)


def verified_announcer(trial):
    flash, plan_sha = _deployment(trial)
    identity = _verified_image(trial, flash)
    if plan_sha is not None:
        origin, image_digest, tag = _readback_binding(trial)
        output = trial.resolve() / "readback309"
        result = json.loads((output / "result.json").read_text())
        nonce = result.get("nonce", "")
        if (not isinstance(nonce, str) or len(nonce) != 32 or any(c not in "0123456789abcdef" for c in nonce)
                or result.get("original_309_deployment") != origin
                or result.get("plan_sha256") != plan_sha or identity["readback_sha256"] != image_digest):
            raise ValueError("missing fresh 309 readback")
        marker = f"{tag}={plan_sha}-{nonce}"
        _verify_ap1_log(output, marker, result.get("log_sha256"))
    return identity


def readback_announcer(trial, build, output):
    if (not trial.is_relative_to(ROOT / "artifacts/ws63-audio") or output != trial / "readback309"
            or any(char in str(output) for char in "{}\\\r\n")):
        raise ValueError("expected the trial's readback309 artifact directory")
    if trial.name == CCM_DUAL_TRIAL:
        check_ccm_dual_build(build)
    elif trial.name == PARENT_IV_TRIAL:
        check_parent_iv_build(build)
    elif trial.name == AC1_TRIAL:
        check_ac1_build(build)
    elif trial.name in (TX_RETIRE_TRIAL, MEMBER_HISTORY_TRIAL):
        check_tx_retire_build(build)
    elif trial.name in (MEMBER_QUEUE_TRIAL, MEMBER_AUTH_TRIAL):
        check_rx_edge_build(build)
    image = (build / "ws63-audio-sign.bin").read_bytes()
    package = (build / "ws63-audio-app.fwpkg").read_bytes()
    pinned_elf = {MAP_INGRESS_TRIAL: MAP_INGRESS_ELF, MEMBER_RX_TRIAL: MAP_INGRESS_ELF,
                  TX_PD_TRIAL: TX_PD_ELF, TX_WIRE_TRIAL: TX_PD_ELF,
                  **dict.fromkeys(B2_MAP_WINDOWS, B2_MAP_ELF), INSTALL_CHECK_TRIAL: INSTALL_CHECK_ELF,
                  REJECT_TRIAL: INSTALL_CHECK_ELF, HOST_CANCEL_TRIAL: INSTALL_CHECK_ELF,
                  GROUP_INSTALL_TRIAL: INSTALL_CHECK_ELF, LINK_CHECK_TRIAL: LINK_CHECK_ELF,
                  IV_LAST_TRIAL: IV_LAST_ELF, MEMBER_CLOCK_TRIAL: IV_LAST_ELF,
                  TX_RETIRE_TRIAL: TX_RETIRE_ELF, MEMBER_HISTORY_TRIAL: TX_RETIRE_ELF,
                  MEMBER_QUEUE_TRIAL: RX_EDGE_ELF, MEMBER_AUTH_TRIAL: RX_EDGE_ELF,
                  AC1_TRIAL: AC1_ELF, PARENT_IV_TRIAL: PARENT_IV_ELF,
                  CCM_DUAL_TRIAL: CCM_DUAL_ELF}.get(trial.name)
    if pinned_elf and hashlib.sha256((build / "ws63-audio.elf").read_bytes()).hexdigest() != pinned_elf:
        raise ValueError("wrong pinned linked image")
    identity = peer_announcer_metadata(image, package)
    flash, plan_sha = _deployment(trial)
    if (flash.get("entry") != "ws63-audio" or flash.get("serial") != SERIAL or flash.get("coupler_rf")
            or flash.get("terminal") is not True or flash.get("phase") != "finished"
            or flash.get("reset_exit") != 0 or flash.get("flash_exit") != 0
            or any(flash.get(k) != v for k, v in identity.items())):
        raise ValueError("successful flash receipt for this exact 309 image and package required")
    if trial.name == PARENT_IV_TRIAL:
        from observe_3372 import check_parent_iv_predecessor
        check_parent_iv_predecessor()
    elif trial.name == AC1_TRIAL:
        from observe_3372 import check_ac1_predecessor
        check_ac1_predecessor()
    if trial.name == MEMBER_AUTH_TRIAL:
        # Full sealed isolation belongs at acquisition, never in recursive archive replay.
        from observe_3372 import check_member_auth_predecessor
        check_member_auth_predecessor()
    begin, end = peer_announcer_interval(len(image))
    output.mkdir(mode=0o700, exist_ok=False)
    nonce = secrets.token_hex(16) if plan_sha is not None else None
    commands = (f"echo {_readback_binding(trial)[2]}={plan_sha}-{nonce}",) if nonce else ()
    command = ap1_read_command(SERIAL, {"application": (begin, end - begin)}, output, read_commands=commands)
    with (output / "openocd.log").open("xb") as log:
        process = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=210)
    log_lines = (output / "openocd.log").read_text(errors="replace").splitlines()
    path = output / "application.bin"
    data = path.read_bytes() if path.is_file() else b""
    pad = bytes([255]) * (end - begin - len(image))
    result = dict(serial=SERIAL, scope=[begin, end], bytes_read=len(data), signed_image_length=len(image),
                  same_signed_image=data[:len(image)] == image, erased_pad=data[len(image):] == pad,
                  whole_range_matches=data == image + pad, sha256_read=hashlib.sha256(data).hexdigest(),
                  cpu_running_before_and_after=(process.returncode == 0 and "READBACK_FAILED=1" not in log_lines
                                                and "CODE_BEGIN=running" in log_lines and "CODE_END=running" in log_lines))
    if nonce:
        result.update(original_309_deployment=_readback_binding(trial)[0], plan_sha256=plan_sha, nonce=nonce,
                      log_sha256=hashlib.sha256((output / "openocd.log").read_bytes()).hexdigest())
    receipt(output / "result.json", result)
    return verified_announcer(trial)


def label_status_boundaries(data, offset):
    """Matched complete lines in the current acquisition, with byte offsets."""
    marks = {}
    connected = None
    cursor = offset
    for line in data[offset:].splitlines(keepends=True):
        if not line.endswith(b'\n'):
            break
        if line.startswith(b'[AUDIOCTRL] CONNECTION id='):
            address, _, rest = line.partition(b' state=')
            if connected is None and rest.startswith(b'1 '):
                connected = address
                marks['connected'] = cursor
            elif address == connected and rest.startswith(b'2 '):
                marks['disconnected'] = cursor
                break
        elif (connected is not None and 'configured' not in marks and
              line.startswith(b'[AUDIOCTRL] PCM_CONFIG_SERVE ') and b'error=0 ap1=7 ap2=7 ' in line):
            marks['configured'] = cursor
        cursor += len(line)
    return marks


def require_peer_gate(trial):
    """Require the current Tcl pre-init result before touching 309, not just an open P2."""
    plan = (trial/"plan.json").read_bytes()
    window = MEMBER_WINDOWS.get(trial.name)
    if window:
        window.verify(json.loads(plan))
    g = trial / "observed-3372"
    armed = int((g/"armed").read_text())
    gate = json.loads((g/"tcl-preflight.json").read_bytes())
    flags = {**dict.fromkeys(LINK_WINDOWS, "group-install-1"), GROUP_INSTALL_TRIAL: "group-install-1",
             **{key: value.flags for key, value in MEMBER_WINDOWS.items()},
             HOST_CANCEL_TRIAL: "host-cancel-1", REJECT_TRIAL: "rx-reject-1",
             TX_WIRE_TRIAL: "4 1 1 1", B2_MAP_TRIAL: "5 1 1 1", RX_LEAD_TRIAL: "6 1 1 1",
             TX_DISPATCH_TRIAL: "7 1 1 1", **dict.fromkeys(HISTORY_WINDOWS, "8 1 1 1")}
    tcl = "rx_reject.tcl" if trial.name == REJECT_TRIAL else "observe_3372.tcl"
    expected = (window.signed if window else
                GROUP_INSTALL_SIGNED if trial.name in (GROUP_INSTALL_TRIAL, *LINK_WINDOWS) else
                HOST_CANCEL_SIGNED if trial.name == HOST_CANCEL_TRIAL else
                HOST_DISPATCH_SIGNED if trial.name == REJECT_TRIAL else
                LEAD_IMAGES[trial.name][0] if trial.name in LEAD_IMAGES else HOST_HANDOFF_SIGNED)
    if (trial.name not in flags or g.resolve() != trial.resolve()/"observed-3372"
            or not 0 <= time.monotonic_ns() - armed < 40_000_000_000
            or (g/"live-map-go").exists() or (g/"result.json").exists()
            or gate.get("window") != trial.name or gate.get("flags") != flags[trial.name]
            or gate.get("signed") != expected
            or gate.get("armed_ns") != armed or gate.get("stage") != "before-init"
            or gate.get("plan_sha256") != hashlib.sha256(plan).hexdigest()
            or gate.get("tcl_sha256") != hashlib.sha256(Path(__file__).with_name(tcl).read_bytes()).hexdigest()):
        raise ValueError("missing or stale FangGe pre-init proof")


def public_kats(data):
    """Exactly one cold self-test pair before this observer's first T control boot."""
    short=b'[AUDIOCTRL] RF_KAT version=1 status=3855 passed=1 scope=public-Annex-F-AES irq=0'
    long=b'[AUDIOCTRL] RF_MEDIA_KAT version=1 status=0 body=1 tag=1 body_sha=1 frame_sha=1 cleared=1 passed=1 irq=0'
    lines=data.splitlines()
    if not (lines.count(short)==lines.count(long)==data.count(b' RF_KAT ')==data.count(b' RF_MEDIA_KAT ')==1
            and data.count(BOOT)==1 and data.index(short)<data.index(long)<data.index(BOOT)
            and b'RF_COMPARE' not in data and b'PCMRF' not in data):
        raise ValueError('missing or crossed public KAT or unexpected comparison')


def media_ready(trial, output, live):
    """Arm just one encrypted READY/START after both application spans and peer owner verify."""
    import deploy_309 as dep
    import media_observe as g
    if (trial!=g.ORDER or trial.resolve()!=trial
            or output!=trial/'observe' or output.resolve()!=output or not live):
        raise ValueError("wrong staging capture or scope")
    verified = g.order.t_receipt(g)
    g.no_abort(trial)
    og = trial/'observed-3372'
    gate = dep.document(og/'tcl-preflight.json')
    now = time.monotonic_ns()
    dep.match(gate, window=trial.name, flags=g.profile(trial).name, tcl_sha256=g.sha(g.profile(trial).tcl), signed=g.g_signed(trial),
              stage='before-init', plan_sha256=g.sha(trial/'plan.json'))
    armed = dep.document(og/'armed')
    if type(armed) is not int or armed != gate['armed_ns'] or not 0 <= now-armed < 35_000_000_000:
        raise ValueError('stale G media preflight')
    dep.absent(og/'result.json', og/'window.json', og/'mode-g-start.json')
    return verified


def capture(trial, output, label_status_parent_window=False):
    from passive_transition import MEDIA_TRIALS
    media = trial.name in MEDIA_TRIALS
    if media or trial.name in ('hi3372-rx-label-20261228','hi3372-member-events-20261228','hi3372-ac2-order-20261228'):
        if not media or trial!=ROOT/'artifacts/ws63-audio/hi3372-ac2-order-20261228':
            raise ValueError('archived or unregistered media capture cannot be repeated')
    if trial.name in (TX_WIRE_TRIAL, CCM_DUAL_TRIAL, *MEDIA_TRIALS):
        from passive_transition import require_armed
        require_armed(trial)
    if trial.name in (*MEMBER_WINDOWS, *LINK_WINDOWS, GROUP_INSTALL_TRIAL, HOST_CANCEL_TRIAL,
                      REJECT_TRIAL, TX_WIRE_TRIAL, *B2_MAP_WINDOWS):
        require_peer_gate(trial)
    if (trial.name in (*MEMBER_WINDOWS, *LINK_WINDOWS, GROUP_INSTALL_TRIAL, HOST_CANCEL_TRIAL,
                       REJECT_TRIAL, MAP_INGRESS_TRIAL, MEMBER_RX_TRIAL, *TX_PD_WINDOWS)
            and (not label_status_parent_window or output != trial / "observe")):
        raise ValueError("map ingress requires its own live parent boundary capture")
    verified = (media_ready(trial, output, label_status_parent_window) if media
                else verified_announcer(trial))
    if not output.is_relative_to(ROOT / "artifacts/ws63-audio"):
        raise ValueError("capture must be under artifacts/ws63-audio")
    output.mkdir(exist_ok=False)
    session = Session(output, coupler_rf=True)
    session.mapping = {SERIAL: session.mapping[SERIAL]}
    (output / "devices.json").write_text(json.dumps(session.mapping, indent=2) + "\n")
    policy = (dict(source_seconds=None, window_seconds=30, query_media=True, nominal_source_ms=3000)
              if media else capture_policy((verified["image"], verified["package_sha256"])))
    state = dict(serial=SERIAL, **verified, **policy, start_seen=False)
    status_marks = {}
    try:
        with session, (output / "reset.log").open("xb") as log:
            if media:
                # Recheck the same plan and G preflight after acquiring the T session.
                if media_ready(trial,output,label_status_parent_window)!=verified:
                    raise ValueError('changed media installation')
                require_armed(trial)
                if (trial/'media-abort.json').exists():
                    raise RuntimeError("cancelled before reset")
            args = reset_command(HS, SERIAL, capture_boundary=True, coupler_rf=True)
            with subprocess.Popen(args, stdout=log, stderr=subprocess.STDOUT) as reset:
                log_path = output / "reset.log"
                state["reset_boundary"] = held_reset_boundary(session, SERIAL, log_path)
                if reset.wait(timeout=10) or b"CAPTURE_RESET_RELEASED" not in log_path.read_bytes():
                    raise RuntimeError("missing successful reset release")
            offset = state["reset_boundary"]["offset"]
            begin = time.monotonic()
            while time.monotonic() - begin < state["window_seconds"]:
                session.collect(0.025)
                data = session.data[SERIAL]
                if label_status_parent_window and state["start_seen"] and 'disconnected' not in status_marks:
                    for key, position in label_status_boundaries(data, offset).items():
                        if key not in status_marks:
                            status_marks[key] = dict(uart_offset=position,host_unix_ns=time.time_ns())
                            receipt(output/'label-status-boundaries.json',status_marks)
                            if key=='disconnected':
                                receipt(output/'label-status-parent-retired.json',status_marks[key])
                boot = data.find(BOOT, offset)
                if not state["start_seen"] and boot >= 0:
                    started = data.find(ANNOUNCE, boot)
                    if started >= 0:
                        if media:
                            try:
                                from ac2_install import public_kats as checked_order_kats
                                checked_order_kats(data[offset:started])
                            except ValueError:
                                # Keep draining for the original duration. No launch marker on failure.
                                state['public_kat_failed']=True
                                continue
                            session.logs[SERIAL].flush()
                        state["start_seen"] = True
                        receipt(output / "announce-request.json", dict(
                            serial=SERIAL, receipt_monotonic_ns=time.monotonic_ns(),
                            uart_offset=started, text=ANNOUNCE.decode(),
                            meaning="host saw live SDK start request; check actual completion independently"))
            state["elapsed_seconds"] = time.monotonic() - begin
            state["uart_sha256"] = hashlib.sha256(session.data[SERIAL]).hexdigest()
            state["boot_count"] = session.data[SERIAL].count(BOOT, offset)
    finally:
        receipt(output / "result.json", state)
    return state["start_seen"] and state["boot_count"] == 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path, help="directory with flash309 and readback309 receipts")
    parser.add_argument("output", type=Path, help="fresh directory for this observation")
    parser.add_argument("--readback-build", type=Path,
                        help="verify 309 over AP1 after installation or in a pinned read-only window; output must be TRIAL/readback309")
    parser.add_argument("--label-status-parent-window", action="store_true",
                        help="record the live UART control and retirement boundaries for a pinned trace")
    options = parser.parse_args()
    if options.readback_build is not None:
        if options.label_status_parent_window:
            parser.error("label status boundaries require a live control observation")
        print(json.dumps(readback_announcer(options.trial.resolve(), options.readback_build.resolve(),
                                            options.output.resolve()), indent=2))
        sys.exit(0)
    sys.exit(0 if capture(options.trial.resolve(),options.output.resolve(),options.label_status_parent_window) else 1)
