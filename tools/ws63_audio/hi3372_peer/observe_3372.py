"""Run one FangGe native-connect boot on 309's fresh announcement request and read retired records."""
import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import select
import struct
import subprocess
import time

from observe_309 import (ROOT, SED_TRIAL, WAKE_DEPLOYMENT, WAKE_XIP, verified_announcer,
                         HANDOFF_TRIAL, QUERY_START_TRIAL, QUERY_START_READBACK,
                         RX_STAMP_TRIAL, RX_STAMP_READBACK, check_stamp_plan,
                         SED_STAMP_TRIAL, check_sed_stamp_plan,
                         CHILD_MAP_TRIAL, CHILD_MAP_READBACK, check_child_map_plan,
                         RX_BASE_TRIAL, RX_BASE_READBACK, check_rx_base_plan,
                         LIVE_MAP_TRIAL, check_live_map_plan, label_status_boundaries,
                         MAP_INGRESS_TRIAL, MAP_INGRESS_READBACK, MAP_INGRESS_PREIMAGE,
                         MAP_INGRESS_ELF, MAP_INGRESS_REVISION, check_map_ingress_plan,
                         MEMBER_RX_TRIAL, check_member_rx_plan,
                         TX_WIRE_TRIAL, check_tx_wire_plan, HOST_HANDOFF_SIGNED,
                         TX_PD_TRIAL, TX_PD_READBACK, TX_PD_PREIMAGE, TX_PD_ELF, TX_PD_REVISION, TX_PD_END,
                         check_tx_pd_plan, TX_PD_WINDOWS, B2_MAP_TRIAL, check_b2_map_plan, B2_MAP_WINDOWS,
                         RX_LEAD_TRIAL, check_rx_lead_plan, HOST_LEAD_SIGNED, HOST_LEAD_ELF, HOST_LEAD_REVISION,
                         TX_DISPATCH_TRIAL, check_tx_dispatch_plan, HOST_DISPATCH_SIGNED, HOST_DISPATCH_ELF,
                         HOST_CANCEL_SIGNED, HOST_CANCEL_ELF, HOST_CANCEL_TRIAL, check_host_cancel_plan,
                         GROUP_INSTALL_SIGNED, GROUP_INSTALL_ELF, GROUP_INSTALL_TRIAL, check_group_install_plan,
                         LINK_CHECK_TRIAL, LINK_CHECK_READBACK, check_link_plan,
                         IV_LAST_TRIAL, IV_LAST_READBACK, IV_LAST_ELF, check_iv_last_plan, LINK_WINDOWS,
                         MEMBER_CLOCK_TRIAL, MEMBER_CLOCK_SIGNED, MEMBER_CLOCK_ELF, MEMBER_CLOCK_AFTER,
                         check_member_clock_plan, TX_RETIRE_TRIAL, TX_RETIRE_READBACK, check_tx_retire_plan,
                         MEMBER_HISTORY_TRIAL, MEMBER_HISTORY_SIGNED, MEMBER_HISTORY_ELF, MEMBER_HISTORY_AFTER,
                         MEMBER_WINDOWS, TX_RETIRE_ELF, check_member_history_plan,
                         MEMBER_QUEUE_TRIAL, MEMBER_QUEUE_SIGNED, MEMBER_QUEUE_ELF, MEMBER_QUEUE_AFTER,
                         RX_EDGE_ELF, RX_EDGE_READBACK, check_member_queue_plan,
                         MEMBER_AUTH_TRIAL, MEMBER_AUTH_SIGNED, MEMBER_AUTH_ELF, MEMBER_AUTH_AFTER,
                         AC1_TRIAL, AC1_READBACK,
                         PARENT_IV_TRIAL, PARENT_IV_READBACK,
                         RX_HISTORY_TRIAL, check_rx_history_plan, HISTORY_WINDOWS, INSTALL_CHECK_TRIAL,
                         INSTALL_CHECK_ELF, INSTALL_CHECK_READBACK, INSTALL_CHECK_REVISION,
                         RX_CLASS_HANDOFF, RX_CLASS_IDLE, check_installation_plan,
                         LEAD_IMAGES, B2_MAP_ELF, B2_MAP_REVISION, B2_MAP_READBACK, IDLE_HANDOFF, IDLE_HANDOFF_RECEIPT)
from media_txpd import SED_TRACE
from audit_radio_reference import HI3372_CONTROLLER_PIN
from coupler_rf import (FANGGE_VENDOR_RADIO_2M_PAIR, FANGGE_VENDOR_B0_ISOLATED_PAIR, FANGGE_VENDOR_B0_REVERSE_PAIR,
                        FANGGE_VENDOR_B2_ISOLATED_PAIR, FANGGE_VENDOR_INSTALL_PAIR, FANGGE_VENDOR_GUARD_PAIR,
                        FANGGE_VENDOR_MEDIA_PAIR, FANGGE_VENDOR_MEDIA_ICB_PAIR, FANGGE_VENDOR_MEDIA_FLOW_PAIR,
                        FANGGE_VENDOR_MEDIA_PAIRS, FANGGE_VENDOR_MEDIA_REFRESH_PAIR,
                        FANGGE_VENDOR_MEDIA_PARKED_PAIR, FANGGE_VENDOR_MEDIA_START_PAIR,
                        FANGGE_VENDOR_MEDIA_TRACK_PAIR, FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR,
                        FANGGE_VENDOR_MEDIA_QUERY_START_PAIR, FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR, FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR,
                        FANGGE_VENDOR_MEDIA_RX_BASE_PAIR, FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR,
                        FANGGE_VENDOR_MEDIA_TX_PD_PAIR, FANGGE_VENDOR_MEDIA_B2_MAP_PAIR,
                        FANGGE_VENDOR_INSTALL_CHECK_PAIR, FANGGE_VENDOR_LINK_CHECK_PAIR, FANGGE_VENDOR_IV_LAST_PAIR,
                        FANGGE_VENDOR_TX_RETIRE_PAIR, FANGGE_VENDOR_RX_EDGE_PAIR, FANGGE_VENDOR_AC1_PAIR,
                        FANGGE_VENDOR_PARENT_IV_PAIR)
from host_path_evidence import decode as decode_host_paths
from loader_boot import RESET, classify, receipt as verify_loader_receipt
from read_connection import decode as decode_connection, decode_capabilities, decode_configuration, decode_services
from read_record import decode as decode_discovery
from rom_handshake import first_ack, p2_port


PROBE = 'F35E19CFB4F465E2EED7E97A8CEE09F0'
SIGNED = 'bf339ce773b4ee31563aa8f459e3cb6fda448bc6ddd6dbf7082c56cad6e466ec'
FULL = '4f40eea46c9bbdb8feb1b29e85e2341baa6d55a17cb87f6ee8eecd0d0eec16fd'
SDK = ROOT.parent / 'hs-openocd-hi3372'
BIN = SDK / 'output/hi3372-validation/chip-reset-linux-x64/openocd-linux-x64'
TCL = Path(__file__).with_suffix('.tcl')
ARTIFACTS = ROOT / 'artifacts/ws63-audio'
SERVICE_SIGNED = '4de5f201b56678b218af8531f6695e86d632f067d9382c0952f102452b4d94f9'
SERVICE_FULL = '4291dbb64d6e47013d4f7cc0424e49f5eac8f1c31c02e6879a06a87e8c19d3d0'
SERVICE_ELF = 'ca9b27ddb0381dbbf77ec54a7466ee938574d988288fc40d919d731eb2578372'
CAPS_ELF = 'dec89433aa6274af29f9e60e79f1e4e1f51514f5dc2c051341044168aa088852'
CONFIG_ELF = '3b64ec1a71da1e5620b0eed0517829f07c0678f7674dc9239f34b6abe00220fe'
CONFIG_SIGNED = '987b2e3633b348066f2eeff3371dd54a8d103713938c66ab4f968dc4c6250101'
SOURCE_ELF = '8d2e2182e96b0747de64d8848c008bb005181eb522ee3f7909e68119aa48e325'
SOURCE_SIGNED = '08976483c96015e767721db927952f52718aefdd367cfadcffad101eea4fe6e9'
DUPLEX_ELF = '84e4804a4b0e745e07e9bb65b8ec4e46c3e67bc4fac615d0e37b7738392281eb'
DUPLEX_SIGNED = 'ff6ec71d95e750569ffcbfa5735e3f41c0ce7ab18ac98bc1963a7824f099f3ac'
NATIVE_PARENT_ELF = 'a7bd57a3f948ae1802370e07e4a4cd55fd44f58e73628be836fcfa02a82eca15'
NATIVE_PARENT_SIGNED = 'bb6160a74cc8dd8328479f8f84765b278f9fe3b7b3c0496a09cff05c7bdbfd14'
NATIVE_GROUP_ELF = '6a804e3a2e6459fbd4debaa39c70802f32a8a185d4c1f07fbb359283d8661201'
NATIVE_GROUP_SIGNED = 'c64054de0265888b963f5fcddbb2355b7f96bda53e6f1e7d01d5c5e1b4d2b338'
NATIVE_CONTROLLER_ELF = 'af42f7cee8df7f67c902f012805e86fe199d281a6292461e5c6356771057658d'
NATIVE_CONTROLLER_SIGNED = '6f65fb87db6beaf3ffcda77546332e8c25f74cb3014f440fdca5cefbceab513b'
NATIVE_CONTROLLER_WIRE_ELF = '8050c16e52ff546b00d442071fe0f8d5747305a07677dd85dfae02d988d905d3'
NATIVE_CONTROLLER_WIRE_SIGNED = '198560c5c7d72cc6f5faec64841cf0870e04ca9bbd24228b12f98a9b500794ea'
NATIVE_CONTROLLER_RESULT_ELF = 'e4428f2128974fb50636867c7218e61663a3bcb3e9d2b5d51bd9f477eef35524'
NATIVE_CONTROLLER_RESULT_SIGNED = '349e13c467e1bf17ebbec0ee8405f90ad397f925bd0927b4909b43e86c052fa8'
NATIVE_CONTROLLER_CROSS_ELF = '6cd007c29628a7a91f2b65afa670b79c437bad05abe5bec34f32149fb3cee746'
NATIVE_CONTROLLER_CROSS_SIGNED = '5e3d6d186debb37bdce8a1aa55cf389ad6a4ada6c80123eeed4529791410b00f'
NATIVE_CONTROLLER_TRANSPORT_ELF = '73b120dd471ceb7302ca8f1567ae0ca41408530d25d3014cf7ecdfd984e49fd9'
NATIVE_CONTROLLER_TRANSPORT_SIGNED = '66232d55a8d410c85b4ccbad8f64ecb601b312a7ae088b1d0b02b7251883e827'
NATIVE_CONTROLLER_FIXED_ELF = '7fe3dc0e0e7ce328a4a535ccfbfadc292b2ee0a6fb21e8da0144edbc8dc916d5'
NATIVE_CONTROLLER_FIXED_SIGNED = '875b17f52c7b06399bba30004f28c3832e1747e4dce62c9463580bd8872f2371'
STANDARD_CONTROLLER_FIXED_ELF = '5e27d4e6ac99d2b2765a5f86ee68d11fea17913ca85804a1bff280d333672d7e'
STANDARD_CONTROLLER_FIXED_SIGNED = 'fa6622b825aee46b6bff1c381d1c09f2a4cb589fa76bdccc362a7df1d0b09940'
STANDARD_ADDRESS_ISOLATED_ELF = '1642aacec0859c8a31b33109d79eff04c8d00378addc5e8cd284a4e8bd6f9260'
STANDARD_ADDRESS_ISOLATED_SIGNED = 'b4b28896cb6c1129f2d7259ab7179b1bb9aba137110355a66a558fdc6697ae95'
VENDOR_ADDRESS_ISOLATED_ELF = 'de3ef578541baf514f0980561da519f538d6b7ed5f9543bd05a12477c2a5e504'
VENDOR_ADDRESS_ISOLATED_SIGNED = '33b3971a47d6a27da318b56fe980b30fd7b329293079c2ec2ee06b501ecbe294'
VENDOR_OPEN_CAPTURE_ELF = '1a74e9e8cbb743f8aa01a6a0eb18b514daf4c8d276474f5bd6a8416c97e74a81'
VENDOR_OPEN_CAPTURE_SIGNED = '826e0f2dc2289dc9ee216bff3dad2341e3fccea2a64062e66a6898b6eb249508'
STOCK_ACB_OFFSET_ELF = 'a2511809f7ff5f610484c06af9939af13577a66ca7efdf31f9a20adac252dc6a'
STOCK_ACB_OFFSET_SIGNED = '5daa8f32dcb4ef5903d64edd0bf707e2c14d17c8e1275cc1fa1b3ba65f2b0758'
STOCK_ACB_OFFSET_LAYOUT = 'stock-acb-offset'
STOCK_ACB_PHASE_ELF = 'f825cebb90b31fcaa43f6e1755f556c6aedfea75a0f2b4f7e54f5b940abbfdab'
STOCK_ACB_PHASE_SIGNED = '14230328a4f1179abb5d08d28d6c36e24b91e01598700be61e5f3f5cdcf9553a'
STOCK_ACB_PHASE_R2_ELF = 'b494e6d4ca8416130039ee1b1bfae0889e83f611b4a27e0661cb0c86e5137a33'
STOCK_ACB_PHASE_R2_SIGNED = '7886d047d7287baa5b148c4bda01422302a2cd58b3d31d25130d69cff66017d6'
STOCK_PEER_SCHEDULE_ELF = '6d13b52bdc731fe0ca0dc2fb14814c4aad14714529de6b69ae23f96697b462d0'
STOCK_PEER_SCHEDULE_SIGNED = '8ac825c2d13a2295eb8a48f2650f56c7a6bd77b8626f9cfc2524efad1dc8d797'
STOCK_PEER_GFSK_2M_ELF = 'd91aafd3fcf70ac240bda9b428c35d1b46cc2e415d209ac7303a37dfd1535a73'
STOCK_PEER_GFSK_2M_SIGNED = '6924dffa199a17107d741f0a247193a493de0d77e117a3832742a1e21ded6171'
STOCK_ACB_PHASE_LAYOUT = 'stock-acb-offset-phase'
STOCK_PEER_SCHEDULE_LAYOUT = 'stock-peer-schedule'
LOCAL_UPDATE_ELF = 'a29a9fe299ab9d821c94cc3ad968a21dc2cb8019bf46cee77261e6c6104ca316'
LOCAL_UPDATE_SIGNED = 'ec1308a5f85acf46460ae7807d100de1fca9b3ddf704feaa1e727b269fcb82be'
HOST_PATH_ELF = 'c901013bb5bcdedb94e4f378e3968ef65a2dc37bcd5f1a8787d9b516bfdeb793'
HOST_PATH_SIGNED = '98a0ec5440ce8f5b01e10d94309669a0cd749849ac94d54483f01d3ef522f9dd'
HOST_PATH_LAYOUT = 'stock-host-paths'
HOST_GUARD_ELF = 'dacae4037b1d1feb2bd61b67497b502efadc4516ccb355444e9a185af59e10c4'
HOST_GUARD_SIGNED = 'bdc600c3d07027a5ec96c977b229341e5493a4e776ffdcc364f6cd70f0c6b3e8'
HOST_GUARD_LAYOUT = 'stock-host-guard'
HOST_MEDIA_LAYOUT = 'stock-native-media'
HOST_MEDIA_ELF = '5de888cdcbbcb09fb98d609871dbfb540c4cb05872d2f5c2faa57b9605894b43'
HOST_MEDIA_SIGNED = '40540d94e2350bdb0084404d8cc3ae05135926c02905dbfb4a4c64aefc303c6b'
HOST_ICB_LAYOUT = 'stock-native-media-icb'
HOST_ICB_ELF = '6dc746f71a6e528ed50cf4b4021dc7174af38d21ba224c6d3bea477e092759c4'
HOST_ICB_SIGNED = '26642d3316a2b9d0d412ba46d716b467f5b6f1ad8c2ed71349558f79ee16ba26'
HOST_DOWN_LAYOUT = 'stock-native-media-down'
HOST_DOWN_ELF = '9e8c6815ee111cd1c012e8058ff10b0fd9439c649ebd9a231bc7b12edc8361ec'
HOST_DOWN_SIGNED = '1fb8bc9a46ca55ec7f94e1ae9d6d3a561388ff0d8067c46a37f487d8472c5b33'
HOST_FLOW_LAYOUT = 'stock-native-media-flow'
HOST_FLOW_ELF = 'b3b78eb0722749f7422e20547f4328ff0cf8eb48eeaac08ac9b6e6c188caf533'
HOST_FLOW_SIGNED = '018f6e9ebab3b963e3b0e462510f90a81c07c61c0511956fc4e7b5d766c41c14'
HOST_CLOCK_LAYOUT = 'stock-native-media-clock'
HOST_CLOCK_ELF = '91987203ddf7aa3e9773e6513e9e0a998e5c0628ce39321b04557da7220e8b79'
HOST_CLOCK_SIGNED = '97afd6a03d70d4e7a01dd453d0003bd1c9e61360909d9b724532cd6f267e9d92'
HOST_TAIL_LAYOUT = 'stock-native-media-tail'
HOST_TAIL_ELF = '3c57f1560ac1936668d46c34a838954bc05cf64b1df8f12d5f0089b6e66bc153'
HOST_TAIL_SIGNED = '320ce49eb8f652aebfea274c4987ac170380a20bfa31061f5fd9535534cd894f'
HOST_FAULT_LAYOUT = 'stock-native-media-fault'
HOST_FAULT_ELF = 'e97f47699a399cca29007fb2ab8525a93eb81ee800b2ad67dd5867a421b51a23'
HOST_FAULT_SIGNED = '9f6dcf5ae07e9ad65e53f39b5e40094c1e54e872f9d9ee12ead86a87116607b3'
HOST_START_LAYOUT = 'stock-native-media-start'
HOST_START_ELF = 'cbe59559c5bad605725679c58036707efb503e188ae38da62e5eb6c60005b4e0'
HOST_START_SIGNED = '9353a9708672d9a5879e27f4b7c8b7b41ba742464fbb25a595886e3abceceacd'
HOST_HANDOFF_LAYOUT = 'stock-native-media-handoff'
HOST_HANDOFF_ELF = '919e3b2fe57c033999386a9f6928389daf95c24b86730b032be85e53fc178095'
HANDOFF_REVISION = 'dbdb78b60e1b232b90602118b4fcb4ff3e990654'
HOST_LEAD_LAYOUT = 'stock-native-media-rx-lead'
HOST_DISPATCH_LAYOUT = 'stock-native-media-tx-dispatch'
HOST_CANCEL_LAYOUT = 'stock-native-media-host-cancel'
GROUP_INSTALL_LAYOUT = 'stock-native-media-group-install'
MEMBER_CLOCK_LAYOUT = 'stock-native-media-member-clock'
MEMBER_HISTORY_LAYOUT = 'stock-native-media-member-history'
MEMBER_QUEUE_LAYOUT = 'stock-native-media-member-queue'
MEMBER_AUTH_LAYOUT = 'stock-native-media-member-auth'
HISTORY_SIZES = {MEMBER_HISTORY_LAYOUT: 7400, MEMBER_QUEUE_LAYOUT: 7792, MEMBER_AUTH_LAYOUT: 7800}
MEMBER_LAYOUTS = (MEMBER_CLOCK_LAYOUT, *HISTORY_SIZES)
LEAD_LAYOUTS = (HOST_LEAD_LAYOUT, HOST_DISPATCH_LAYOUT, HOST_CANCEL_LAYOUT, GROUP_INSTALL_LAYOUT,
                *MEMBER_LAYOUTS)
LEAD_SIGNATURES = tuple(dict.fromkeys(image[0] for image in LEAD_IMAGES.values()))
HOST_OWNER_IMAGES = (HOST_FAULT_SIGNED, HOST_START_SIGNED, HOST_HANDOFF_SIGNED, *LEAD_SIGNATURES,
                     HOST_CANCEL_SIGNED, GROUP_INSTALL_SIGNED, MEMBER_CLOCK_SIGNED, MEMBER_HISTORY_SIGNED,
                     MEMBER_QUEUE_SIGNED, MEMBER_AUTH_SIGNED)
HOST_TAIL_IMAGES = (HOST_TAIL_SIGNED, *HOST_OWNER_IMAGES)
HOST_FIXED_IMAGES = (HOST_CLOCK_SIGNED, *HOST_TAIL_IMAGES)
HOST_FLOW_IMAGES = (HOST_FLOW_SIGNED, *HOST_FIXED_IMAGES)
HOST_MEDIA_IMAGES = (HOST_MEDIA_SIGNED, HOST_ICB_SIGNED, HOST_DOWN_SIGNED, *HOST_FLOW_IMAGES)
HOST_TAIL_LAYOUTS = (HOST_TAIL_LAYOUT, HOST_FAULT_LAYOUT, HOST_START_LAYOUT, HOST_HANDOFF_LAYOUT, *LEAD_LAYOUTS)
HOST_FIXED_LAYOUTS = (HOST_CLOCK_LAYOUT, *HOST_TAIL_LAYOUTS)
HOST_FLOW_LAYOUTS = (HOST_FLOW_LAYOUT, *HOST_FIXED_LAYOUTS)
HOST_MEDIA_LAYOUTS = (HOST_MEDIA_LAYOUT, HOST_ICB_LAYOUT, HOST_DOWN_LAYOUT, *HOST_FLOW_LAYOUTS)
HOST_PATH_LAYOUTS = (HOST_PATH_LAYOUT, HOST_GUARD_LAYOUT, *HOST_MEDIA_LAYOUTS)
HOST_PATH_IMAGES = (HOST_PATH_SIGNED, HOST_GUARD_SIGNED, *HOST_MEDIA_IMAGES)
INSTALL_PAIRS = (FANGGE_VENDOR_INSTALL_PAIR, FANGGE_VENDOR_GUARD_PAIR, *FANGGE_VENDOR_MEDIA_PAIRS)
# Window identity, not just the image pair, selects the allowed observation.
LIVE_MAP_WINDOWS = {
    LIVE_MAP_TRIAL: (FANGGE_VENDOR_MEDIA_RX_BASE_PAIR, check_live_map_plan, '1'),
    MAP_INGRESS_TRIAL: (FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR, check_map_ingress_plan, '2'),
    MEMBER_RX_TRIAL: (FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR, check_member_rx_plan, '3'),
    TX_PD_TRIAL: (FANGGE_VENDOR_MEDIA_TX_PD_PAIR, check_tx_pd_plan, '4'),
    TX_WIRE_TRIAL: (FANGGE_VENDOR_MEDIA_TX_PD_PAIR, check_tx_wire_plan, '4'),
    B2_MAP_TRIAL: (FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, check_b2_map_plan, '5'),
    RX_LEAD_TRIAL: (FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, check_rx_lead_plan, '6'),
    TX_DISPATCH_TRIAL: (FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, check_tx_dispatch_plan, '7'),
    RX_HISTORY_TRIAL: (FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, check_rx_history_plan, '8'),
    INSTALL_CHECK_TRIAL: (FANGGE_VENDOR_INSTALL_CHECK_PAIR, check_installation_plan, '8'),
}
LIVE_MAP_PAIRS = {window: rule[0] for window, rule in LIVE_MAP_WINDOWS.items()}
CENTRE_MAP_PAIRS = (FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR, *dict.fromkeys(LIVE_MAP_PAIRS.values()))
STAMP_PAIRS = (FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR, *CENTRE_MAP_PAIRS)
B2_QUEUE_PAIRS = (FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR, FANGGE_VENDOR_MEDIA_QUERY_START_PAIR,
                  *STAMP_PAIRS)
LOCAL_UPDATE_LAYOUT = 'stock-local-update'
STOCK_PHASE_LAYOUTS = (STOCK_ACB_PHASE_LAYOUT, STOCK_PEER_SCHEDULE_LAYOUT, LOCAL_UPDATE_LAYOUT, *HOST_PATH_LAYOUTS)
STOCK_ACB_LAYOUTS = (STOCK_ACB_OFFSET_LAYOUT, *STOCK_PHASE_LAYOUTS)
STOCK_PEER_SCHEDULE_IMAGES = (STOCK_PEER_SCHEDULE_SIGNED, STOCK_PEER_GFSK_2M_SIGNED, LOCAL_UPDATE_SIGNED, *HOST_PATH_IMAGES)
STOCK_ACB_PHASE_IMAGES = (STOCK_ACB_PHASE_SIGNED, STOCK_ACB_PHASE_R2_SIGNED, *STOCK_PEER_SCHEDULE_IMAGES)
ISOLATED_ADDRESS_IMAGES = (STANDARD_ADDRESS_ISOLATED_SIGNED, VENDOR_ADDRESS_ISOLATED_SIGNED,
                           VENDOR_OPEN_CAPTURE_SIGNED, STOCK_ACB_OFFSET_SIGNED, *STOCK_ACB_PHASE_IMAGES)
NATIVE_OPEN_ELF = 'db7a80a8c99f0dc57162d20fa76865aa622f541c1508c67dedb524151d95ea7e'
NATIVE_OPEN_SIGNED = '6ea3775c360a6ff93ee5cc596f15506245b2ed60c8075b52cdcc9273fec83e43'
NATIVE_MEMBER_HCI_ELF = '1b0842e9fc6aafc20abd45d7111ecf9836a2f05fa8a43c361b6c63fc7f3ba056'
NATIVE_MEMBER_HCI_SIGNED = 'c9e9b1e86774c87e2fbac9e931024dd297c7406dee483966bc2a320fc6b48d41'
NATIVE_MEMBER_LABEL_ELF = '4f586484387dd1b8004df5071d3160e4024371a10b544979fc94676f34a9c807'
NATIVE_MEMBER_LABEL_SIGNED = '9637ced5157998fe45760b53de951bb4b4925798317ff86455abce8912ea14a6'
NATIVE_MEMBER_LABEL_ABI_ELF = '8871f5a2b2f1a6bb076285a4ed9c585dbc16853b1ae7700282ff4803d575687c'
NATIVE_MEMBER_LABEL_ABI_SIGNED = 'f12bfbdd12be602ef77474cd1efed4bdfca4808103d144f335bad5dfaaeb9ea8'
NATIVE_MEMBER_STANDARD_ELF = 'fec8856378227d9fc3302d878e7fae92ed6f020871e68e8eb686dcad60de59b6'
NATIVE_MEMBER_STANDARD_SIGNED = '00cced12f1598b64438d961952cccb014b78f92fa423e98c110e9e7d9c65522a'
NATIVE_INCOMING_ELF = 'bdcb96a36409e79beda07efdf9ccccfd37494ecc743e7e4d0fc49987aa8e0cb7'
NATIVE_INCOMING_SIGNED = '2349b43b3286bec911ab9d8496e6b18a9a31d4bf4e4c8b088d2083b0d2229a41'
NATIVE_INCOMING_PAIR_OWNER_ELF = '8318febc73a80158a228406c8365799220a9f1ca5e119c3956bfcf1cea0ae467'
NATIVE_INCOMING_PAIR_OWNER_SIGNED = 'bbc339f782e30d35debff0ef577f423c441398045591cc701130bd06a833f708'
NATIVE_INCOMING_B0_ISOLATED_ELF = '0258322fc08ee3b524d9e84f273ecee486959b7c354a76a3acdfb9e32e64b75e'
NATIVE_INCOMING_B0_ISOLATED_SIGNED = '6808655ddbbae616013285c0aac9b6d2432a7f6d4e69c6092961cc8c1e7954c1'
NATIVE_INCOMING_LABEL_ELF = '8b32cfcd6e2112f6eb038d3a22eef437939ed53ac12249e739e80128b0009f32'
NATIVE_INCOMING_LABEL_SIGNED = '8d48e325cb2dfdc14d29577c618923b18a3786137abbe2d07b2abb4c2d52e1f4'
NATIVE_INCOMING_LABEL_LAYOUT = 'native-incoming-label'
NATIVE_INCOMING_READINESS_ELF = '9dcdb9aca0d7fdca860231f53311453b2bac7b2b6b12f9575450a310a2c3d862'
NATIVE_INCOMING_READINESS_SIGNED = '5f77b5e1f53039d79dfd5644beac4816059eaff980cc0fa18a11460e9a8f2263'
NATIVE_INCOMING_READINESS_LAYOUT = 'native-incoming-readiness'
NATIVE_INCOMING_RESPONSE_ELF = 'e886f461e98e273615541296dce92d614f815db5a73812e4790d594868214122'
NATIVE_INCOMING_RESPONSE_SIGNED = '792fd8c15ac9decc49be71ceb549a6966918ac131933cd97cdca575bc119ca7b'
NATIVE_INCOMING_RESPONSE_LAYOUT = 'native-incoming-response'
NATIVE_INCOMING_B2_IMAGES = (NATIVE_INCOMING_READINESS_SIGNED, NATIVE_INCOMING_RESPONSE_SIGNED)
NATIVE_INCOMING_ISOLATED_IMAGES = (NATIVE_INCOMING_B0_ISOLATED_SIGNED, NATIVE_INCOMING_LABEL_SIGNED)
VENDOR_B0_TRACE_PAIRS = {NATIVE_INCOMING_PAIR_OWNER_SIGNED: FANGGE_VENDOR_B0_REVERSE_PAIR,
                         **dict.fromkeys(NATIVE_INCOMING_ISOLATED_IMAGES, FANGGE_VENDOR_B0_ISOLATED_PAIR)}
NATIVE_INCOMING_LAYOUT = 'native-incoming-open'
NATIVE_INCOMING_LABEL_LAYOUTS = (NATIVE_INCOMING_LABEL_LAYOUT, NATIVE_INCOMING_READINESS_LAYOUT,
                                 NATIVE_INCOMING_RESPONSE_LAYOUT)
NATIVE_INCOMING_LAYOUTS = (NATIVE_INCOMING_LAYOUT, *NATIVE_INCOMING_LABEL_LAYOUTS)
LOCAL_FEATURES_LAYOUT = 'local-features'
LOCAL_FEATURES_ELF = '70268ac42dbccf4a46fcecf166e7f5bfef99d7c59677d2f54b6f5e7f77080efe'
LOCAL_FEATURES_SIGNED = '109f70d4b14c9c3e9bf3c367d153b59e60f664533b9cb8f1868e13add437fe33'
BMIC_CONTROLLER = (ROOT.parent / 'hi3372/headset/interim_binary/socmn2/bt'
                   / 'standard-socmn2-bt-bmic/bt_signed.bin')
CODE_INFO = slice(0x100, 0x148)
NATIVE_INCOMING_IMAGES = (NATIVE_INCOMING_SIGNED, *VENDOR_B0_TRACE_PAIRS, *NATIVE_INCOMING_B2_IMAGES)
NATIVE_MEMBER_LABEL_IMAGES = (NATIVE_MEMBER_LABEL_SIGNED, NATIVE_MEMBER_LABEL_ABI_SIGNED,
                              NATIVE_MEMBER_STANDARD_SIGNED, VENDOR_OPEN_CAPTURE_SIGNED, STOCK_ACB_OFFSET_SIGNED,
                              *STOCK_ACB_PHASE_IMAGES)
NATIVE_MEMBER_TRACE_IMAGES = (NATIVE_MEMBER_HCI_SIGNED, *NATIVE_MEMBER_LABEL_IMAGES)
NATIVE_OPEN_IMAGES = (NATIVE_OPEN_SIGNED, *NATIVE_MEMBER_TRACE_IMAGES, *NATIVE_INCOMING_IMAGES)
CONTROLLER_CROSS_IMAGES = (NATIVE_CONTROLLER_CROSS_SIGNED, NATIVE_CONTROLLER_TRANSPORT_SIGNED)
CONTROLLER_IMAGES = (NATIVE_CONTROLLER_SIGNED, NATIVE_CONTROLLER_WIRE_SIGNED, NATIVE_CONTROLLER_RESULT_SIGNED,
                     *CONTROLLER_CROSS_IMAGES, NATIVE_CONTROLLER_FIXED_SIGNED, STANDARD_CONTROLLER_FIXED_SIGNED,
                     *ISOLATED_ADDRESS_IMAGES, NATIVE_OPEN_SIGNED, *NATIVE_MEMBER_TRACE_IMAGES)
NATIVE_OPEN_LAYOUTS = ('native-open', 'native-member-hci', 'native-member-label', 'native-member-standard',
                       *STOCK_ACB_LAYOUTS)
CONTROLLER_LAYOUTS = ('native-controller', 'native-controller-wire', 'native-controller-result', 'native-controller-transport',
                      'native-controller-fixed', 'standard-controller-fixed', *NATIVE_OPEN_LAYOUTS)
DUPLEX_LAYOUTS = ('duplex-configuration', 'native-parent', 'native-group', *NATIVE_INCOMING_LAYOUTS, *CONTROLLER_LAYOUTS)
SOURCE_LAYOUTS = ('source-identity', *DUPLEX_LAYOUTS)
CONFIGURATION_LAYOUTS = ('configuration', *SOURCE_LAYOUTS)
CAPABILITY_LAYOUTS = ('capabilities', *CONFIGURATION_LAYOUTS)


@dataclass(frozen=True)
class ServiceRelease:
    layout: str
    signed: str
    signed_size: int
    predecessor: str
    full: str
    span: int


HOST_GUARD_RELEASE = ServiceRelease(HOST_GUARD_LAYOUT, HOST_GUARD_SIGNED, 1173360,
    'c3ae314b7349903f3c7611cd878342ce6a382c18c808ab3fd1fcf46f4270247e',
    '75d524f047f89b25140e422f9a5528b014d3172d6003c1cced21fed6ed5c93a6', 0x11f000)


HOST_MEDIA_RELEASE = ServiceRelease(HOST_MEDIA_LAYOUT, HOST_MEDIA_SIGNED, 1193312,
    '186de9e71651bd4d2fc4257e1e4bb4417849f08b691a37ee56e2a4214751e025',
    '35385d69628f8d917504bbd9ab07ab5b2d72af4aa893e8d7b78fc61b84001dae', 0x124000)


HOST_ICB_RELEASE = ServiceRelease(HOST_ICB_LAYOUT, HOST_ICB_SIGNED, 1194080, HOST_MEDIA_RELEASE.full,
    '774357366b84b14a26542027d736bb3a8a08fc685eb14d8d461aed4f09f10605', HOST_MEDIA_RELEASE.span)

HOST_DOWN_RELEASE = ServiceRelease(HOST_DOWN_LAYOUT, HOST_DOWN_SIGNED, 1194384, HOST_ICB_RELEASE.full,
    'd29a168fca7eafc24b86560d1465f32d6eb40b8aa87347e7d9262d8d001e272e', HOST_ICB_RELEASE.span)

HOST_FLOW_RELEASE = ServiceRelease(HOST_FLOW_LAYOUT, HOST_FLOW_SIGNED, 1195776, HOST_DOWN_RELEASE.full,
    'e7099ae521e4f6a215dc14350f489bf1f8fc8c067327be54489c55a36d7762ef', HOST_DOWN_RELEASE.span)

HOST_CLOCK_RELEASE = ServiceRelease(HOST_CLOCK_LAYOUT, HOST_CLOCK_SIGNED, 1196000, HOST_FLOW_RELEASE.full,
    '542b0354d9882383c2d23e3d9c6db7aebce8ce82c4179f0ac6ce9ee00d58f866', HOST_FLOW_RELEASE.span)

# CLOCK's full readback plus the next sector from the original ACPU backup.
HOST_TAIL_RELEASE = ServiceRelease(HOST_TAIL_LAYOUT, HOST_TAIL_SIGNED, 1196848,
    '143ce38e3012b8b0e868c061ec3107323327ca7bb8171aba54cd70f60db3c8cb',
    '263b8fcfde2f3e71833a5e11069594277d747180f82c36fc2b03a6ce3a02f0c4', 0x125000)

HOST_FAULT_RELEASE = ServiceRelease(HOST_FAULT_LAYOUT, HOST_FAULT_SIGNED, 1199824, HOST_TAIL_RELEASE.full,
    '008d0c50945b1327f78d2b5d1b18901c49aecb7cde1652adaa857e9f6acc5ba9', HOST_TAIL_RELEASE.span)
PARKED_READBACK = '84a9070f3da90d59f83546ab8604fefe70f8bc5f0fc9b941d0b19155be77987a'
# FAULT readback plus the next ACPU sector. Both still require live confirmation.
HOST_START_RELEASE = ServiceRelease(HOST_START_LAYOUT, HOST_START_SIGNED, 1201328,
    'a960423c12ca43a5dc73a947ffb174a00259bc288381d54b44cca8674824b42b',
    'ad7b3ffd025860e5465b11527b2a6082c2131742504288d0cee4de21845084ff', 0x126000)
START_READBACK = 'a4785422a09ba8d7085eddfb458010a6036f96f2a68123c01dc1e8e7b20ace74'
HOST_HANDOFF_RELEASE = ServiceRelease(HOST_HANDOFF_LAYOUT, HOST_HANDOFF_SIGNED, 1202032,
    HOST_START_RELEASE.full, '32c4022bd326bf5123e4a9969841095a6e80d31c2e9927d82d783945be55d973',
    HOST_START_RELEASE.span)
QUERY_START_ELF = '1b372fb2e1e45c5f6005b8f59857af85161291c8e9443b0d04835ecb8fb094e0'
HOST_LEAD_RELEASE = ServiceRelease(HOST_LEAD_LAYOUT, HOST_LEAD_SIGNED, 1202928,
    HOST_HANDOFF_RELEASE.full, '05057dffc7ae890963e3adc2421ab8784caddf932b26981994065ca38713fe2a',
    HOST_HANDOFF_RELEASE.span)
HOST_DISPATCH_RELEASE = ServiceRelease(HOST_DISPATCH_LAYOUT, HOST_DISPATCH_SIGNED, 1203792,
    HOST_LEAD_RELEASE.full, 'f25f2385cf8aefde12e0775d2cf1abeea02bcc518b930afd65afbe910885d803',
    HOST_LEAD_RELEASE.span)
HOST_CANCEL_RELEASE = ServiceRelease(HOST_CANCEL_LAYOUT, HOST_CANCEL_SIGNED, 1204208,
    HOST_DISPATCH_RELEASE.full, 'b2730bf47636878380b5696c2eccd8399d8b1a5d717be7c1715e1656739c9278',
    HOST_DISPATCH_RELEASE.span)
GROUP_INSTALL_RELEASE = ServiceRelease(GROUP_INSTALL_LAYOUT, GROUP_INSTALL_SIGNED, 1205392,
    '6071822c0200d717a2f5f64adcc0d62b9beffbd189f9b7a88cce3319b9491694',
    'a8ac941302d028a78eda75cee80a24e8f1c37c3d5e34ac7491e95162952156f3',
    HOST_CANCEL_RELEASE.span + 4096)
MEMBER_CLOCK_RELEASE = ServiceRelease(MEMBER_CLOCK_LAYOUT, MEMBER_CLOCK_SIGNED, 1206192,
    GROUP_INSTALL_RELEASE.full, MEMBER_CLOCK_AFTER, GROUP_INSTALL_RELEASE.span)
MEMBER_HISTORY_RELEASE = ServiceRelease(MEMBER_HISTORY_LAYOUT, MEMBER_HISTORY_SIGNED, 1207264,
    MEMBER_CLOCK_RELEASE.full, MEMBER_HISTORY_AFTER, MEMBER_CLOCK_RELEASE.span)
MEMBER_QUEUE_RELEASE = ServiceRelease(MEMBER_QUEUE_LAYOUT, MEMBER_QUEUE_SIGNED, 1207472,
    MEMBER_HISTORY_RELEASE.full, MEMBER_QUEUE_AFTER, MEMBER_HISTORY_RELEASE.span)
MEMBER_AUTH_RELEASE = ServiceRelease(MEMBER_AUTH_LAYOUT, MEMBER_AUTH_SIGNED, 1207744,
    MEMBER_QUEUE_RELEASE.full, MEMBER_AUTH_AFTER, MEMBER_QUEUE_RELEASE.span)
MEDIA_PROFILES = {
    MEMBER_AUTH_SIGNED: (MEMBER_AUTH_RELEASE, MEMBER_AUTH_ELF, FANGGE_VENDOR_RX_EDGE_PAIR, RX_EDGE_ELF),
    MEMBER_QUEUE_SIGNED: (MEMBER_QUEUE_RELEASE, MEMBER_QUEUE_ELF, FANGGE_VENDOR_RX_EDGE_PAIR, RX_EDGE_ELF),
    MEMBER_HISTORY_SIGNED: (MEMBER_HISTORY_RELEASE, MEMBER_HISTORY_ELF, FANGGE_VENDOR_TX_RETIRE_PAIR, TX_RETIRE_ELF),
    MEMBER_CLOCK_SIGNED: (MEMBER_CLOCK_RELEASE, MEMBER_CLOCK_ELF, FANGGE_VENDOR_IV_LAST_PAIR, IV_LAST_ELF),
    GROUP_INSTALL_SIGNED: (GROUP_INSTALL_RELEASE, GROUP_INSTALL_ELF, FANGGE_VENDOR_INSTALL_CHECK_PAIR, INSTALL_CHECK_ELF),
    HOST_CANCEL_SIGNED: (HOST_CANCEL_RELEASE, HOST_CANCEL_ELF, FANGGE_VENDOR_INSTALL_CHECK_PAIR, INSTALL_CHECK_ELF),
    HOST_DISPATCH_SIGNED: (HOST_DISPATCH_RELEASE, HOST_DISPATCH_ELF, FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, B2_MAP_ELF),
    HOST_LEAD_SIGNED: (HOST_LEAD_RELEASE, HOST_LEAD_ELF, FANGGE_VENDOR_MEDIA_B2_MAP_PAIR, B2_MAP_ELF),
    HOST_HANDOFF_SIGNED: (HOST_HANDOFF_RELEASE, HOST_HANDOFF_ELF,
                          FANGGE_VENDOR_MEDIA_QUERY_START_PAIR, QUERY_START_ELF),
    HOST_START_SIGNED: (HOST_START_RELEASE, HOST_START_ELF, FANGGE_VENDOR_MEDIA_START_PAIR,
                        '32e479fb1477c1f544050170099a67c577075d09a8d2efbca3f6e9f3732a7ff9'),
    HOST_FAULT_SIGNED: (HOST_FAULT_RELEASE, HOST_FAULT_ELF, FANGGE_VENDOR_MEDIA_PARKED_PAIR,
                        'd6b66e81def449dbb4ce4e95ee0f1a13ea1a61765ba2209dd8a4b768c2254b81'),
    HOST_TAIL_SIGNED: (HOST_TAIL_RELEASE, HOST_TAIL_ELF, FANGGE_VENDOR_MEDIA_FLOW_PAIR,
                       'c09c7d78bd537b2003594ed39c0fb8c63bbffd5d74db77706def4cc39d096b71'),
    HOST_CLOCK_SIGNED: (HOST_CLOCK_RELEASE, HOST_CLOCK_ELF, FANGGE_VENDOR_MEDIA_FLOW_PAIR,
                        'c09c7d78bd537b2003594ed39c0fb8c63bbffd5d74db77706def4cc39d096b71'),
    HOST_FLOW_SIGNED: (HOST_FLOW_RELEASE, HOST_FLOW_ELF, FANGGE_VENDOR_MEDIA_FLOW_PAIR,
                       'c09c7d78bd537b2003594ed39c0fb8c63bbffd5d74db77706def4cc39d096b71'),
    HOST_DOWN_SIGNED: (HOST_DOWN_RELEASE, HOST_DOWN_ELF, FANGGE_VENDOR_MEDIA_ICB_PAIR,
        '316c038a4ba830a0daa911503be9c2f8377ab6a3717bc2c65228ce414c816827'),
    HOST_ICB_SIGNED: (HOST_ICB_RELEASE, HOST_ICB_ELF, FANGGE_VENDOR_MEDIA_ICB_PAIR,
        '316c038a4ba830a0daa911503be9c2f8377ab6a3717bc2c65228ce414c816827'),
    HOST_MEDIA_SIGNED: (HOST_MEDIA_RELEASE, HOST_MEDIA_ELF, FANGGE_VENDOR_MEDIA_PAIR,
        '5b54cb0ed214df77fcf0c78b05f2cd02765c49f3e3402af09fd89de1be2a44e4'),
}


# Each 309-only change reuses one particular FangGe deployment. Original
# windows must remain replayable with their own image pairs and receipts.
TAIL_DEPLOYMENT = 'hi3372-tail-window-20261213'
REFRESH_ELF = '15adbe1f4f5bc154eb60f672d4a194a4761325b07cdd75c3a458ff6145feaca4'
REFRESH_READBACK = 'db881de8ac64cee4d581d8afd7f3b70ac040196a5153c72c1bb757c817645cde'
FLOW_READBACK = 'ee9cbac2ba12b5fcf9b7feee842ef4ee6212c7a46904e10d4d106cbfae6c7d54'
START_DEPLOYMENT = 'hi3372-start-window-20261213'
TRACK_ELF = '9df18aba3d67afcddf4625ae542ce574ce51cf0bbc71efc0b71ffcbf66fcf297'
TRACK_PREIMAGE = '4d55a6a1b9fe0913696d85b07940c0da95fccc35d437cd63977c6145e9bbab7e'
TRACK_READBACK = 'e277d9e1b91ca57e235ece55c38147e9bd7ff4a6cc189ed18ba4be8698875af9'
TRACK_REVISION = 'edac6bcbfe009ed807d0036c091a75a86ea66006'
WAKE_ELF = '681c3b25d3375d16ff6ffda2efeafc5c415c85499e21c7508d2cbd77e6af7143'
WAKE_REVISION = '2bb016133762574c5ebc0fed05d18734b46ffd58'
# Expected signed bytes and erased padding only. Require both actual AP1 images.
WAKE_READBACK = WAKE_XIP
QUERY_START_REVISION = '0893ced92cd414e4a717ba0f248f7bab27730642'
RX_BASE_ELF = '56e441b00754480874568595202c48e5d0ea144516f8e4a5ca01adba47bc17ae'
RX_BASE_REVISION = 'b646e77bdf8c5bd38f4111d55ce1fa8ba80f7d84'
CHILD_MAP_ELF = '5ef8da71c14827be3f4bc58b7ca4c21a6a995cf6f9d5f87d08004502d4dac0bb'
CHILD_MAP_REVISION = '8eebb1255476cf2033e836bd0c34ffaee9d9e6ef'
RX_STAMP_ELF = '8094785bf935e17fd52db78360b2ca9d7ad797cc4ea7f60fda79509bdca32c4e'
RX_STAMP_REVISION = 'ca23ee38b61d3e9e4e6de9cbfcbbcd5d211f6b5e'
REUSED_PEERS = {
    FANGGE_VENDOR_PARENT_IV_PAIR: (MEMBER_AUTH_SIGNED, MEMBER_AUTH_TRIAL, PARENT_IV_READBACK),
    FANGGE_VENDOR_AC1_PAIR: (MEMBER_AUTH_SIGNED, MEMBER_AUTH_TRIAL, AC1_READBACK),
    FANGGE_VENDOR_TX_RETIRE_PAIR: (MEMBER_CLOCK_SIGNED, MEMBER_CLOCK_TRIAL, TX_RETIRE_READBACK),
    FANGGE_VENDOR_IV_LAST_PAIR: (GROUP_INSTALL_SIGNED, GROUP_INSTALL_TRIAL, IV_LAST_READBACK),
    FANGGE_VENDOR_LINK_CHECK_PAIR: (GROUP_INSTALL_SIGNED, GROUP_INSTALL_TRIAL, LINK_CHECK_READBACK),
    FANGGE_VENDOR_MEDIA_TX_PD_PAIR: (HOST_HANDOFF_SIGNED, HANDOFF_TRIAL, TX_PD_READBACK),
    FANGGE_VENDOR_MEDIA_B2_MAP_PAIR: (HOST_HANDOFF_SIGNED, HANDOFF_TRIAL, B2_MAP_READBACK),
    FANGGE_VENDOR_INSTALL_CHECK_PAIR: (HOST_DISPATCH_SIGNED, TX_DISPATCH_TRIAL, INSTALL_CHECK_READBACK),
    FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR: (HOST_HANDOFF_SIGNED, HANDOFF_TRIAL, MAP_INGRESS_READBACK),
    FANGGE_VENDOR_MEDIA_RX_BASE_PAIR: (HOST_HANDOFF_SIGNED, HANDOFF_TRIAL, RX_BASE_READBACK),
    FANGGE_VENDOR_MEDIA_REFRESH_PAIR: (HOST_TAIL_SIGNED, TAIL_DEPLOYMENT, REFRESH_READBACK),
    FANGGE_VENDOR_MEDIA_TRACK_PAIR: (HOST_START_SIGNED, START_DEPLOYMENT, TRACK_READBACK),
    FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR: (HOST_START_SIGNED, START_DEPLOYMENT, WAKE_READBACK),
    FANGGE_VENDOR_MEDIA_QUERY_START_PAIR: (HOST_START_SIGNED, START_DEPLOYMENT, QUERY_START_READBACK),
    FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR: (HOST_HANDOFF_SIGNED, HANDOFF_TRIAL, RX_STAMP_READBACK),
    FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR: (HOST_HANDOFF_SIGNED, HANDOFF_TRIAL, CHILD_MAP_READBACK),
}


def media_pair_matches(signed, pair):
    if pair in (FANGGE_VENDOR_AC1_PAIR, FANGGE_VENDOR_PARENT_IV_PAIR):
        return signed == MEMBER_AUTH_SIGNED
    if signed in (MEMBER_AUTH_SIGNED, MEMBER_QUEUE_SIGNED) or pair == FANGGE_VENDOR_RX_EDGE_PAIR:
        return signed in (MEMBER_AUTH_SIGNED, MEMBER_QUEUE_SIGNED) and pair == FANGGE_VENDOR_RX_EDGE_PAIR
    if signed == MEMBER_HISTORY_SIGNED:
        return pair == MEMBER_WINDOWS[MEMBER_HISTORY_TRIAL].pair
    if pair == FANGGE_VENDOR_TX_RETIRE_PAIR:
        return signed == MEMBER_CLOCK_SIGNED and TX_RETIRE_READBACK is not None
    if signed == MEMBER_CLOCK_SIGNED:
        return pair == FANGGE_VENDOR_IV_LAST_PAIR
    if pair in (FANGGE_VENDOR_LINK_CHECK_PAIR, FANGGE_VENDOR_IV_LAST_PAIR):
        return signed == GROUP_INSTALL_SIGNED
    if pair == FANGGE_VENDOR_INSTALL_CHECK_PAIR:
        return signed in (HOST_DISPATCH_SIGNED, HOST_CANCEL_SIGNED, GROUP_INSTALL_SIGNED)
    if signed in (HOST_CANCEL_SIGNED, GROUP_INSTALL_SIGNED):
        return False
    if signed in LEAD_SIGNATURES:
        return pair == FANGGE_VENDOR_MEDIA_B2_MAP_PAIR
    if signed == HOST_HANDOFF_SIGNED and pair == FANGGE_VENDOR_MEDIA_QUERY_START_PAIR:
        return True
    if pair in REUSED_PEERS:
        return signed == REUSED_PEERS[pair][0]
    return signed in MEDIA_PROFILES and MEDIA_PROFILES[signed][2] == pair


def sed_readback_id(trial):
    return hashlib.sha256((trial/'readback309/result.json').read_bytes()).hexdigest()


# The two isolated windows use different, already installed peers. Never
# take the previous image or the number of records from a supplied plan.
SED_PREFLIGHT = {
    SED_TRIAL: (WAKE_DEPLOYMENT, HOST_START_LAYOUT, 35,
                '408a37dc055abf854b45d5337fe6fb955ba8aeae3cd64b6842694427fc5e5abc'),
    SED_STAMP_TRIAL: (RX_STAMP_TRIAL, HOST_HANDOFF_LAYOUT, 36,
                      '5f75c0fb6d8dd7e1ebe65529567047f3d2cd315adbc4362adab5394f9c7c8653'),
}


def check_sed_preflight(trial, proof):
    """Require the exact prior fault-parked state and both live code witnesses."""
    if trial.parent != ARTIFACTS or trial.name not in SED_PREFLIGHT:
        raise ValueError('unregistered SED window')
    previous, layout, count, digest = SED_PREFLIGHT[trial.name]
    prior = (ARTIFACTS/previous/'observed-3372/result.json').read_bytes()
    if hashlib.sha256(prior).hexdigest() != digest:
        raise ValueError('unknown prior FangGe retirement')
    sealed = json.loads(prior)
    before = trial/'preflight3372'
    log = (before/'records.log').read_text().splitlines()
    records = read_objects(before, layout)
    if (before.is_symlink() or log.count('PEER_STAGE_OK=retired') != 1 or len(records) != count or
            log.count('SED_READBACK='+sed_readback_id(trial)) != 1 or
            any(sealed.get(k) != v for k,v in records.items())):
        raise ValueError('FangGe changed since isolated phase 8 retirement')
    for core, expected in local_feature_image_witnesses(
            (proof/'after.bin').read_bytes(), BMIC_CONTROLLER.read_bytes()).items():
        if (before/f'{core}-live-code-info.bin').read_bytes() != expected:
            raise ValueError('different FangGe preflight image')


RX_BASE_RETIRED = 'aa40b346036d8e2ca68b6d16652942abcbf0076d6504066247da7b8a858a860e'
LIVE_MAP_RETIRED = '1e933e913ff04c1c1ff5c1a38226e0eebba512b1dbcd5649e9dc9d7364bf52f0'
MAP_INGRESS_RETIRED = 'c847fb5449faa1a44e2bbba92cc3584e8d308ff81ebea785b914dc6dee7002fe'
MEMBER_RX_RETIRED = '02767abe19592afd9fbcef2cd11a1f48943587ff99acb967a1f146c8ba2a7794'
TX_PD_RETIRED = 'a25f5cdcfea5f08fdd6cda9660ea69d71d4e5d55d8fc8c94ecf500a8b332ac59'


def check_rx_base_retirement(folder):
    """Recheck the frozen fault exit. This is not a successful RELEASE."""
    from media_evidence import boundary, fault_owners, local_audio, media, media_completions, member_tail

    def read(name):
        return (folder / (name + '.bin')).read_bytes()

    group = native_group_record(read('native-group'))
    member = native_member_record(read('native-member'))
    paths = host_path_record(read('host-paths'), guarded=True)
    owners = fault_owners(read, paths, member)
    fg = media(read('media'))
    sample = boundary(read('media-boundary'), local_audio(read('local-audio')), fg)['samples']['local_stop_exit']
    tail = member_tail(read('media-credit-tail'), media_completions(read('media-completions'), paths, fg), member)
    if not (decode_connection(read('connection'))['phase_name'] == 'disconnected'
            and group['phase'] == group['set'] == member['set'] == 8
            and group['removes'] == group['host_gone'] == 1 and member['handle'] == 0xa2
            and not paths['pending'] and not native_open_record(read('native-open'))['pending']
            and owners['both_cancelled'] and owners['group_counts'] == (0, 0) and owners['list_empty']
            and sample and sample['stopping'] and not sample['in_flight'] and not sample['authorized']
            and tail['consistent'] and tail['samples']['after']['pending'] == 0
            and tail['samples']['after']['credit'] == 16):
        raise ValueError('unconfirmed RX_BASE fault removal or outstanding member resources')


def _idle_after_control_read(fresh, proof, *, rx_class=False):
    """Bind the previous fault exit separately from the later no-match reboot."""
    if rx_class:
        previous, isolated, idle_sha = RX_HISTORY_TRIAL, ARTIFACTS/RX_CLASS_HANDOFF, RX_CLASS_IDLE
        prior_sha = '120d37ce9a95284f1fd725af9ad51e652435765c6370af73a9a03c1a6aa763a7'
        session_sha = '204de2ebd97d2b5e395763207df465fb74fb458f43a5f8a71fcc6042bb7e8f99'
        layout, count = HOST_DISPATCH_LAYOUT, 39
        if (proof != ARTIFACTS/TX_DISPATCH_TRIAL/'flash3372' or
                hashlib.sha256((proof/'after.bin').read_bytes()).hexdigest() != HOST_DISPATCH_RELEASE.full):
            raise ValueError('wrong installed TX_DISPATCH image')
    else:
        previous, isolated, idle_sha = TX_WIRE_TRIAL, ARTIFACTS/IDLE_HANDOFF, IDLE_HANDOFF_RECEIPT
        prior_sha = '6d1c4be3194055e9cc6ed32ef5c927a54a2e97d6293411673593b91fe5e8527a'
        session_sha = '8ba9b312d363bdcf9836ffbf77ac13db21c38a40b039453c045d160d5c1bf21d'
        layout, count = HOST_HANDOFF_LAYOUT, 36
    original = ARTIFACTS / previous / 'observed-3372'
    saved = (original/'result.json').read_bytes()
    idle = (isolated/'after/result.json').read_bytes()
    if (hashlib.sha256(saved).hexdigest() != prior_sha or hashlib.sha256(idle).hexdigest() != idle_sha
            or hashlib.sha256((isolated/'session.log').read_bytes()).hexdigest() != session_sha):
        raise ValueError('unverified G retirement or isolated restart')
    old, new = json.loads(saved), json.loads(idle)['hashes']
    for folder, record in ((original, old), (isolated/'before', old), (isolated/'after', new), (fresh, new)):
        _handoff_witnesses(folder, proof, record, layout, count)
    check_rx_base_retirement(original)
    connection = decode_connection((fresh/'connection.bin').read_bytes())
    if (connection['phase_name'] != 'no_match' or connection['generation'] or connection['connected']
            or any(any((fresh/(name+'.bin')).read_bytes()) for name in
                   ('native-group', 'native-member', 'native-open', 'host-paths', 'media',
                    'media-completions', 'first-icb'))):
        raise ValueError('G not idle after isolated restart')


def check_disconnected_handoff(root, proof):
    """Pin the last fault state and code witnesses before the next normal boot."""
    fresh = root/'preflight3372'
    if root.name == B2_MAP_TRIAL:
        return _idle_after_control_read(fresh, proof)
    if root.name == RX_LEAD_TRIAL:
        prior = ARTIFACTS / B2_MAP_TRIAL
        digest = '7c6ecfb071ca2984e4188169ef576bf5a68e296cd290feada92ee34105b84ad4'
        folders = (fresh,)
    elif root.name == TX_WIRE_TRIAL:
        prior = ARTIFACTS / TX_PD_TRIAL
        digest = TX_PD_RETIRED
        folders = (fresh,)
    elif root.name == TX_PD_TRIAL:
        prior = ARTIFACTS / MEMBER_RX_TRIAL
        digest = MEMBER_RX_RETIRED
        folders = (fresh,)
    elif root.name == MEMBER_RX_TRIAL:
        prior = ARTIFACTS / MAP_INGRESS_TRIAL
        digest = MAP_INGRESS_RETIRED
        folders = (fresh,)
    elif root.name == MAP_INGRESS_TRIAL:
        prior = ARTIFACTS / LIVE_MAP_TRIAL
        digest = LIVE_MAP_RETIRED
        folders = (fresh,)
    elif root.name == LIVE_MAP_TRIAL:
        prior = ARTIFACTS / RX_BASE_TRIAL
        digest = RX_BASE_RETIRED
        folders = (fresh,)
    elif root.name == RX_BASE_TRIAL:
        # CHILD_MAP recorded a completed fault removal, not a normal RELEASE.
        prior = ARTIFACTS / CHILD_MAP_TRIAL
        digest = '7e12a39dfc0918f515735591ba822db78399d3f5bd866d62fb87c05246f3e6cd'
        folders = (fresh,)
    elif root.name == CHILD_MAP_TRIAL:
        # SED_STAMP retained the failed phase 7 group until PMU reboot.
        prior = ARTIFACTS / SED_STAMP_TRIAL
        digest = '3fd48e013a1a2628d056e80a3f631a68cbdc35e77a3e4bd514f98fe8826d8c8d'
        folders = (prior/'postfault3372', fresh)
    else:
        raise ValueError('unknown HANDOFF preflight')
    saved = (prior/'observed-3372/result.json').read_bytes()
    if hashlib.sha256(saved).hexdigest() != digest:
        raise ValueError('unrecognized prior HANDOFF fault state')
    records = json.loads(saved)
    for folder in folders:
        _handoff_witnesses(folder, proof, records)
    if root.name in LIVE_MAP_PAIRS:
        check_rx_base_retirement(fresh)


def _handoff_witnesses(folder, proof, records, layout=HOST_HANDOFF_LAYOUT, count=36):
    hashes = read_objects(folder, layout)
    if (folder.is_symlink() or len(hashes) != count or
            any(records.get(k) != v for k,v in hashes.items()) or
            (folder/'records.log').read_text().splitlines().count('PEER_STAGE_OK=retired') != 1):
        raise ValueError('changed fault state before PMU isolation')
    for core, expected in local_feature_image_witnesses(
            (proof/'after.bin').read_bytes(), BMIC_CONTROLLER.read_bytes()).items():
        if (folder/f'{core}-live-code-info.bin').read_bytes() != expected:
            raise ValueError('changed HANDOFF image before PMU isolation')


def check_dispatch_predecessor(root):
    """A parked DOWN failure can only be isolated by PMU reset. Never report removal."""
    previous = ARTIFACTS / RX_LEAD_TRIAL
    folder = root / 'preflight3372'
    raw = (previous/'observed-3372/result.json').read_bytes()
    app = (previous/'flash3372/after.bin').read_bytes()
    if (root != ARTIFACTS/TX_DISPATCH_TRIAL or folder.is_symlink() or
            hashlib.sha256(raw).hexdigest() != 'da65926048f3db9bd66e402b828e7bff6bc5b82e6bd6b9e95e138912108ac8ff' or
            hashlib.sha256(app).hexdigest() != HOST_LEAD_RELEASE.full):
        raise ValueError('wrong RX_LEAD endpoint or application')
    _handoff_witnesses(folder, previous/'flash3372', json.loads(raw), HOST_LEAD_LAYOUT, 38)
    _require_parked_member(folder)


def _require_parked_member(folder):
    def get(name):
        return (folder/(name+'.bin')).read_bytes()

    cm, group = decode_connection(get('connection')), native_group_record(get('native-group'))
    member = native_member_record(get('native-member'))
    if (cm['phase_name'] != 'disconnected' or cm['connected'] != 1 or cm['disconnected'] != 1 or
            cm['unmatched_callbacks'] or not cm['generation'] or
            not (cm['generation'] == cm['connected_generation'] == group['generation'] == member['generation']) or
            not (cm['conn_id'] == cm['disconnect_id'] == group['connection'] == member['connection']) or
            cm['address_sdk'] != '026300000309' or group['phase'] != 7 or group['removes'] or group['host_gone'] or
            group['wrong'] or group['set'] != member['set'] or member['last_state'] != 2 or
            member['down'] != 1 or member['up'] != 1 or member['foreign'] or member['host_clear'] or
            get('owner-stop') != b'\1' or get('owner-cancel') != b'\1' or get('owner-invalid') != b'\0'):
        raise ValueError('previous G was not parked on the same disconnected member')


def check_cancel_predecessor():
    """Allow isolation of one known DOWN failure, never classify it as RELEASE."""
    from rx_reject import PROOF, TRIAL, review
    previous = review()
    parked = ARTIFACTS/'hi3372-terminal-host-preflight-20261213/current'
    old = json.loads((TRIAL/'observed-3372/result.json').read_bytes())
    _handoff_witnesses(parked, PROOF, old, HOST_DISPATCH_LAYOUT, 39)
    _require_parked_member(parked)
    # RX_REJECT cancelled a queued T node *before* programming it. Its strict
    # all-programmed test still failed. Check that sealed snapshot separately.
    ledger, = previous['ws63']['TX_LEDGER']
    exit_row, = previous['ws63_retained']['SERVICE_CHANNEL_FAULT_RETIRED']
    released = 'native tx rx associated queued inflight rx_used txpd buffers tx_queued tx_inflight tx_done parent_alive'
    want = dict(generation=1, valid=1, submitted=11, programmed=10, returned=10, cancelled=1,
                expired=0, security=0, collected=11, free=2, queued=0, inflight=0, done=0, irq=0)
    if (previous['normal_release'] or previous['fangge']['dispatch']['returned_without_a4'] != [30] or
            any(ledger.get(k) != v for k,v in want.items()) or
            any(exit_row[k] != '0' for k in released.split()) or
            not (exit_row['generation'] == exit_row['epoch'] == exit_row['native_retired'] == '1') or
            previous['ws63_pools'] != dict(parent=1, tx_used=0, rx_used=0, credits=2, native_rx=0,
                                           txpd=0, buffers=0, queued=0, inflight=0, completed=0, irq=0)):
        raise ValueError('unverified RX_REJECT quarantine or T pools')


def check_history_predecessor(root, proof):
    """Bind a fresh disconnected snapshot to TX_DISPATCH's phase 8 fault retirement."""
    previous = ARTIFACTS / TX_DISPATCH_TRIAL
    folder = root / 'preflight3372'
    raw = (previous/'observed-3372/result.json').read_bytes()
    if (root != ARTIFACTS/RX_HISTORY_TRIAL or folder.is_symlink() or proof != previous/'flash3372' or
            (root/'flash3372').exists() or (root/'first-boot').exists() or
            hashlib.sha256(raw).hexdigest() != 'e5d98782e59badf3517598da3a39338287e2c0cabc1fb4d3517f5135e6fcb463' or
            hashlib.sha256((proof/'after.bin').read_bytes()).hexdigest() != HOST_DISPATCH_RELEASE.full):
        raise ValueError('wrong TX_DISPATCH endpoint or application')
    _handoff_witnesses(folder, proof, json.loads(raw), HOST_DISPATCH_LAYOUT, 39)
    check_rx_base_retirement(folder)


def _removed_group_predecessor(prior,folder,layout,count,*,installation=None):
    """Require a sealed fault exit and a matching independent read before PMU isolation."""
    from media_evidence import review
    g = json.loads((prior/'observed-3372/result.json').read_bytes())
    report = review(prior)
    _handoff_witnesses(folder, (installation or prior)/'flash3372', g, layout, count)
    check_rx_base_retirement(folder)
    if (report['normal_release'] or not all(report['terminal_loss'][k] for k in
            ('a4_reconciled', 'fault_remove', 'quarantine')) or
            report['ws63_pools'] != dict(parent=1, tx_used=0, rx_used=0, credits=2, native_rx=0,
                                         txpd=0, buffers=0, queued=0, inflight=0, completed=0, irq=0)):
        raise ValueError('incomplete predecessor quarantine or credit return')


def check_group_install_predecessor():
    _removed_group_predecessor(ARTIFACTS/HOST_CANCEL_TRIAL,
                               ARTIFACTS/'hi3372-group-install-preflight-20261213/current',
                               HOST_CANCEL_LAYOUT,39)


def check_link_predecessor():
    _removed_group_predecessor(ARTIFACTS/GROUP_INSTALL_TRIAL,ARTIFACTS/LINK_CHECK_TRIAL/'preflight3372',
                               GROUP_INSTALL_LAYOUT,40)


def check_iv_last_predecessor():
    # The most recent fault records and the G application came from different windows.
    _removed_group_predecessor(ARTIFACTS/LINK_CHECK_TRIAL,ARTIFACTS/IV_LAST_TRIAL/'preflight3372',
                               GROUP_INSTALL_LAYOUT,40,installation=ARTIFACTS/GROUP_INSTALL_TRIAL)


def check_member_clock_predecessor():
    retired = ARTIFACTS/'hi3372-clock-ram-20261214'
    _removed_group_predecessor(ARTIFACTS/IV_LAST_TRIAL,retired,GROUP_INSTALL_LAYOUT,40,
                               installation=ARTIFACTS/GROUP_INSTALL_TRIAL)


MEMBER_CLOCK_ISOLATION = ARTIFACTS/'hi3372-member-clock-isolation-20261214'
MEMBER_CLOCK_DEPLOYMENT = '146e55986988fa2d6c48648d2dc6594093237a46'
TX_RETIRE_ISOLATION = ARTIFACTS/'hi3372-tx-retire-isolation-20261214'
TX_RETIRE_DEPLOYMENT = 'd4d75fc9093bb783ae856b5e978597883b810164'


MEMBER_QUEUE_ISOLATION = ARTIFACTS/'hi3372-member-queue-isolation-20261214'
MEMBER_QUEUE_DEPLOYMENT = '144e68cdbf647895fc9ca7486b9f9d2cf1d0fa13'
MEMBER_AUTH_ISOLATION = ARTIFACTS/'hi3372-member-auth-isolation-20261216'
MEMBER_AUTH_DEPLOYMENT = 'e4730536cd73e47429e44ecc4cf421b84ce70791'
AC1_ISOLATION = ARTIFACTS/'hi3372-ac1-isolation-20261216'
AC1_DEPLOYMENT = '403cbbc4ba65a6f0c2d2af2483baaeccbd103c7a'
PARENT_IV_ISOLATION = ARTIFACTS/'hi3372-parent-iv-isolation-20261216'
PARENT_IV_DEPLOYMENT = 'ab5efeac862eba5f6d67fe1185ec1b9bdafc0475'
MEMBER_HISTORY_ISOLATION = ARTIFACTS/'hi3372-member-history-isolation-20261214'
MEMBER_HISTORY_DEPLOYMENT = 'a5410f376e673f00732b93273eda108ab6e88c12'


@dataclass(frozen=True)
class MemberIsolation:
    trial: Path
    folder: Path
    proof: Path
    release: ServiceRelease
    elf: Path
    count: int


def _member_archives():
    """The second T installation spans two different G applications."""
    for window, folder in ((MEMBER_CLOCK_TRIAL,MEMBER_CLOCK_ISOLATION),
                           (TX_RETIRE_TRIAL,TX_RETIRE_ISOLATION),
                           (MEMBER_HISTORY_TRIAL,MEMBER_HISTORY_ISOLATION)):
        history = window == MEMBER_HISTORY_TRIAL
        proof = ARTIFACTS/(MEMBER_HISTORY_TRIAL if history else MEMBER_CLOCK_TRIAL)/'flash3372'
        build = 'hi3372-member-history-20261214' if history else 'hi3372-member-clock-20261214'
        release = MEMBER_HISTORY_RELEASE if history else MEMBER_CLOCK_RELEASE
        yield MemberIsolation(ARTIFACTS/window, folder, proof, release, ARTIFACTS/build/'checked/application.elf',
                              44 if history else 42)
    queue = ARTIFACTS/MEMBER_QUEUE_TRIAL
    yield MemberIsolation(queue, MEMBER_QUEUE_ISOLATION, queue/'flash3372', MEMBER_QUEUE_RELEASE,
                          ARTIFACTS/'hi3372-member-queue-20261214/checked/application.elf', 44)
    auth = ARTIFACTS/MEMBER_AUTH_TRIAL
    yield MemberIsolation(auth, MEMBER_AUTH_ISOLATION, auth/'flash3372', MEMBER_AUTH_RELEASE,
                          ARTIFACTS/'hi3372-member-auth-20261214/checked/application.elf', 44)
    for trial, folder in ((AC1_TRIAL, AC1_ISOLATION), (PARENT_IV_TRIAL, PARENT_IV_ISOLATION)):
        yield MemberIsolation(ARTIFACTS/trial, folder, auth/'flash3372', MEMBER_AUTH_RELEASE,
                              ARTIFACTS/'hi3372-member-auth-20261214/checked/application.elf', 44)


def member_clock_exit_evidence(trial):
    """Replay the sealed fault exit only. Never invoke this from the media review itself."""
    from media_evidence import (MEMBER_CLOCK_SEAL, TX_RETIRE_SEAL, MEMBER_HISTORY_SEAL,
                                MEMBER_QUEUE_SEAL, MEMBER_AUTH_SEAL, AC1_SEAL, PARENT_IV_SEAL, review)
    from observe_309 import _check_fault_exit

    trial = Path(trial).absolute()
    accepted, cancelled = 88, 0
    queue = trial == ARTIFACTS/MEMBER_QUEUE_TRIAL
    parent_input = trial == ARTIFACTS/PARENT_IV_TRIAL
    ac1 = parent_input or trial == ARTIFACTS/AC1_TRIAL
    auth = ac1 or trial == ARTIFACTS/MEMBER_AUTH_TRIAL
    if ac1:
        seal, deployment, image = ((PARENT_IV_SEAL, PARENT_IV_DEPLOYMENT, PARENT_IV_READBACK)
                                   if parent_input else (AC1_SEAL, AC1_DEPLOYMENT, AC1_READBACK))
        receipts, sent = ('plan-commit.txt',), 98
    elif auth:
        seal, deployment, image = MEMBER_AUTH_SEAL, MEMBER_AUTH_DEPLOYMENT, RX_EDGE_READBACK
        receipts, sent = ('deploy-commit.txt', 'observer-commit.txt'), 98
    elif queue:
        seal, deployment, image = MEMBER_QUEUE_SEAL, MEMBER_QUEUE_DEPLOYMENT, RX_EDGE_READBACK
        receipts, sent = ('deploy-commit.txt', 'observer-commit.txt'), 99
    elif trial == ARTIFACTS/MEMBER_HISTORY_TRIAL:
        seal, deployment, image = MEMBER_HISTORY_SEAL, MEMBER_HISTORY_DEPLOYMENT, TX_RETIRE_READBACK
        receipts, sent = ('deploy-commit.txt', 'observer-commit.txt'), 98
        accepted, cancelled = 68, 1
    elif trial == ARTIFACTS/TX_RETIRE_TRIAL:
        seal, deployment, image = TX_RETIRE_SEAL, TX_RETIRE_DEPLOYMENT, TX_RETIRE_READBACK
        receipts, sent = ('plan-commit.txt',), 98
    elif trial == ARTIFACTS/MEMBER_CLOCK_TRIAL:
        seal, deployment, image = MEMBER_CLOCK_SEAL, MEMBER_CLOCK_DEPLOYMENT, IV_LAST_READBACK
        receipts, sent = ('deploy-commit.txt', 'observer-commit.txt'), 99
    else:
        raise ValueError('expected the sealed MEMBER_CLOCK deployment')
    if (trial.resolve() != trial or hashlib.sha256((trial/'SHA256SUMS').read_bytes()).hexdigest() != seal
            or any((trial/name).read_text().strip() != deployment for name in receipts)):
        raise ValueError('expected the sealed MEMBER_CLOCK deployment')
    # review checks all sealed files, both boots, current AP1, the T UART,
    # the original G installation, its complete layout and the two image witnesses.
    report = review(trial)
    t = trial/'observe'
    _check_fault_exit(t, (t/'result.json').read_bytes(), image)
    d = trial/'observed-3372'
    if queue:
        # Both STOP samples are already closed in this capture. Require the
        # original raw retirement predicate as well as the common A4 ledger.
        check_rx_base_retirement(d)
    if auth or queue:
        edge, head = report['rx_edge'], report['member_queue']
        if not (edge['generation'] == head['generation'] == edge['handle'] == 1
                and head['host_prefix'] and not edge['ambiguous'] and not edge['irq']):
            raise ValueError('unverified RX_EDGE generation or owner')
    if auth:
        # The two STOP exits differ in this capture. The stricter RX_BASE
        # retirement check remains failed, as it did in MEMBER_HISTORY.
        if ac1 and not all(report['fangge_checks'][k] for k in ('suite_both_ac1', 'suite_binding')):
            raise ValueError('unverified protected selection or parent binding')
        if parent_input and not (report['fangge_checks']['same_parent_input_at_samples']
                                 and report['link_setup']['observed_same_relation']
                                 and report['link_setup']['parent_input']['retired'] == 1):
            raise ValueError('unverified installed-parent retirement')
        cm_report = report['member_auth']
        if (cm_report['generation'] != head['generation'] or cm_report['conn'] != 1
                or cm_report['state'] != 0x11 or cm_report['indication'] is None
                or cm_report['first_accepted_queue'] is None):
            raise ValueError('unbound MEMBER_AUTH observations')
    def read(name):
        return (d/(name+'.bin')).read_bytes()

    cm = decode_connection(read('connection'))
    services, config = decode_services(read('services')), decode_configuration(read('configuration'))
    source = source_record(read('source-identity'))
    group, member = native_group_record(read('native-group')), native_member_record(read('native-member'))
    paths, opening = host_path_record(read('host-paths'), guarded=True), native_open_record(read('native-open'))
    trace, methods, reverse = report['boundary'], report['methods'], report['reverse']
    local, peer = (trace['samples'][key] for key in ('local_stop_exit','peer_stop_exit'))
    # The original rule requires unauthorized at LOCAL exit. Keep that FAIL.
    # The separate observation after channel_method(STOP) cannot certify a reply.
    if not (report['window'] == trial.name and report['manifest'] == seal
            and trace['complete'] and trace['identity'] == dict(generation=1,conn=1,member=0xa2,set=8,slot=0)
            and local and peer and local['observed_us'] < peer['observed_us']
            and local['authorized'] == (0 if queue else 1) and peer['authorized'] == 0
            and all(s['generation'] == s['stopping'] == s['linked'] == 1 and s['member'] == 0xa2
                    and s['global_credit'] == 16
                    and not s['in_flight'] and not s['stopped'] for s in (local,peer))
            and not methods['stopped'] and not methods['remote_stop'] and not methods['closed']
            and not methods['stop']['responses'] and not methods['stop_submit_confirmed']
            and cm['phase_name'] == 'disconnected' and cm['connected'] == cm['disconnected'] == 1
            and cm['conn_id'] == cm['disconnect_id'] == 1 and not cm['unmatched_callbacks']
            and cm['disconnect_reason'] == member['last_reason'] == 16
            and services['conn'] == config['conn'] == source['connection'] == reverse['conn'] == 1
            and all(r['generation'] == 1 for r in (cm,services,config,source,reverse,member,group,opening))
            and not any(r['active'] for r in (services,config,source)) and reverse['phase'] == 5):
        raise ValueError('unverified MEMBER_CLOCK STOP observations or parent disconnect')

    owners, controller, loss = report['fault_owners'], report['controller'], report['terminal_loss']
    if not (group['phase'] == group['set'] == member['set'] == group['host_set'] == 8
            and group['connection'] == member['connection'] == 1
            and group['creates'] == group['host_new'] == group['removes'] == group['host_gone'] == 1
            and member['up'] == member['down'] == member['host_linked'] == 1
            and member['handle'] == 0xa2 and not member['label'] and not member['host_clear']
            and not paths['pending'] and not paths['retired'] and not opening['pending']
            and not opening['released'] and not opening['member_retired'] and not report['normal_release']
            and owners['both_cancelled'] and tuple(owners['group_counts']) == (0,0) and owners['list_empty']
            and owners['same_member'] and owners['flags'] == dict(stop=True, cancel=True, invalid=False)
            and controller['fault_remove_receipts'] and controller['host_node_removed']
            and controller['raw_remove'] == dict(outcome='command_complete',status=0,controller_credit=1,returned_set=8)
            and loss['fault_remove'] and loss['quarantine']):
        raise ValueError('unverified MEMBER_CLOCK lost group or path ownership')

    c, tail, late = report['media_completions'], report['credit_tail'], report['loss_tail']
    points = [tail['samples'][key] for key in ('down','before','after')]
    # DOWN with one in flight follows 2*N-2 paired events. Keep the
    # distinction between accepted returns and the N-1 applied in time.
    orders = [(2*accepted-1,1,15),(2*accepted,1,15),(2*accepted+1,0,16)]
    if not (loss['a4_reconciled'] and loss['disposition'] == 'not_exercised'
            and c['accepted'] == c['raw_total'] == c['returns'] == accepted
            and c['applied'] == c['paired'] == accepted - 1
            and c['conflict'] == late['checked'] == late['returned'] == 1 and late['reconciled']
            and not c['balanced'] and tail['consistent'] and tail['order'] == 'down_before_event'
            and tail['delta_observed'] and all(p['flags'] == 0xab for p in points)
            and [(p['order'],p['pending'],p['credit']) for p in points] == orders):
        raise ValueError('unverified MEMBER_CLOCK late member credit')
    final, pools = report['ws63']['fault_tx_final'], report['ws63_pools']
    retired, ledger = report['ws63_retained']['SERVICE_CHANNEL_FAULT_RETIRED'], report['ws63']['TX_LEDGER']
    if not (len(retired) == len(ledger) == 1 and retired[0]['generation'] == retired[0]['native_retired'] == '1'
            and retired[0]['parent_alive'] == '0' and ledger[0]['generation'] == ledger[0]['valid'] == 1
            and all(ledger[0][k] == sent for k in ('submitted','programmed','returned','collected'))
            and ledger[0]['free'] == 2 and not any(ledger[0][k] for k in ('queued','inflight','done','irq'))
            and final['accounted'] and final['native_retired'] and final['public_balanced'] and final['same_source']
            and final['record']['submitted'] == sent + cancelled
            and final['record']['unconfirmed'] == final['record']['dispatch'] == sent
            and final['cancelled_before_dispatch'] == final['record']['cancelled'] == cancelled
            and pools == dict(parent=1,tx_used=0,rx_used=0,credits=2,native_rx=0,
                              txpd=0,buffers=0,queued=0,inflight=0,completed=0,irq=0)):
        raise ValueError('unverified MEMBER_CLOCK follower retirement')
    return dict(window=trial.name, manifest=seal, deployment=deployment,
                rx_base_retirement=queue, failed_checks=[] if queue else ['local_stop_exit.authorized'],
                normal_release=False, same_boot_reuse=False, snapshot_verified=False,
                connection=dict(generation=cm['generation'], conn=cm['conn_id'], disconnected=True,
                                reason=cm['disconnect_reason'], local_stop_exit=local, peer_stop_exit=peer,
                                sample_gap_us=peer['observed_us']-local['observed_us']),
                member=dict(identity=trace['identity'], down_reason=member['last_reason'],
                            owners=dict(owners, group_counts=list(owners['group_counts'])),
                            up=member['up'], down=member['down'], group_phase=group['phase'], host_gone=group['host_gone'],
                            remove=controller['raw_remove'], quarantine=True, paths_retired=False, host_clear=False),
                credits=dict(accepted=c['accepted'], applied=c['applied'], conflict=c['conflict'],
                             live_balanced=c['balanced'], returns=c['returns'], late=late, samples=tail['samples'],
                             a4_reconciled=loss['a4_reconciled'], order=tail['order']),
                ws63=dict(pools=pools, fault_tx=final['record'], ledger=ledger[0], parent_alive=False, native_retired=True),
                unknown=['exact_parent_disconnect_us','peer_stop_submission','per_packet_air_outcome'])


def check_member_clock_isolation(folder):
    """Read a separate pre-boot snapshot. No device access, boot or permission to reuse a live binding."""
    folder = Path(folder).absolute()
    archive = next((a for a in _member_archives() if a.folder == folder),None)
    if not archive or folder.resolve() != folder or not folder.is_dir():
        raise ValueError('expected the separate MEMBER_CLOCK pre-boot folder')
    trial = archive.trial
    records = [folder/(name+'.bin') for name,_ in records_for(archive.release.layout)]
    witnesses = [folder/f'{core}-{stage}-code-info.bin' for core in ('acpu','bt') for stage in ('expected','live')]
    log = folder/'records.log'
    if any(not f.is_file() or f.is_symlink() or f.stat().st_nlink != 1 for f in (*records,*witnesses,log)):
        raise ValueError('missing or shared MEMBER_CLOCK pre-boot evidence')
    # The same TCL layout dumps exactly the same lengths, in the same order.
    # Reject a copied timing trace even if the surrounding log has changed.
    raw_log = log.read_bytes()
    lines = raw_log.decode().splitlines()
    states = [line for line in lines if line.startswith(('BEFORE=', 'AFTER=', 'PEER_STAGE_OK='))]
    dumps = [line.split() for line in lines if line.startswith('dumped ')]
    prior = [line.split() for line in (trial/'observed-3372/records.log').read_text().splitlines()
             if line.startswith('dumped ')]
    if (len(dumps) != archive.count+2 or any(len(row) < 5 for row in dumps + prior) or
            [row[:4] for row in dumps] != [row[:4] for row in prior] or
            any(not row[4].endswith('s') or not row[4][:-1].replace('.', '', 1).isdecimal() for row in dumps) or
            [row[4] for row in dumps] == [row[4] for row in prior] or
            [line.partition('serial=')[2] for line in lines if 'serial=' in line] != [PROBE] or
            [line.partition('=')[0] for line in states] != ['BEFORE','AFTER','PEER_STAGE_OK'] or
            states[-1] != 'PEER_STAGE_OK=retired' or
            any(line.split()[2:8] != 'authenticated 1 allrunning 1 allhalted 0'.split() for line in states[:2]) or
            [int(row[1]) for row in dumps[:2]] != [0x48,0x48] or
            sorted(int(row[1]) for row in dumps[2:]) != sorted(f.stat().st_size for f in records) or
            lines.count('Dump image success!') != archive.count+2 or
            any(witnesses[i].read_bytes() != witnesses[i+1].read_bytes() for i in (0,2))):
        raise ValueError('unverified MEMBER_CLOCK pre-boot probe, running state or images')
    result = member_clock_exit_evidence(trial)
    sealed = json.loads((trial/'observed-3372/result.json').read_bytes())
    _handoff_witnesses(folder,archive.proof,sealed,archive.release.layout,archive.count)
    return dict(result, snapshot_verified=True, snapshot_objects=len(records),
                snapshot_log_sha256=hashlib.sha256(raw_log).hexdigest())


def check_tx_retire_predecessor():
    return _sealed_isolation(MEMBER_CLOCK_ISOLATION,
        '05d8b2dadb1d0ab7ffd6e7865193201f4f5419888c327d2b39a687fdb90fc494')


def check_member_history_predecessor():
    return _sealed_isolation(TX_RETIRE_ISOLATION,
        'e7b8e284b8e57c23eaa63554d0114a3076c301d89689428d6205add965a8a84f')


def check_ac1_predecessor():
    return _sealed_isolation(MEMBER_AUTH_ISOLATION,
        'ef16972d78fdb3fbb63aef18cdd617deddee986725495f9a50ba6f2a658152e2')


def check_parent_iv_predecessor():
    return _sealed_isolation(AC1_ISOLATION,
        '863cb74224aa8df50a457f7e69ab6140bbcbcac038de32fee66840cd8153c1e3')


def check_member_auth_predecessor():
    return _sealed_isolation(MEMBER_QUEUE_ISOLATION,
        'e9bf5a5361ef8af7e9243f1f77ce672584d0b108276f8d090b39ae70e05d8440')


def check_member_queue_predecessor():
    return _sealed_isolation(MEMBER_HISTORY_ISOLATION,
        '7fc8bff63b9116a38daf70454e4ad779765122f24aea125d2c03f4d685c90cf2')


def _sealed_isolation(folder, digest):
    """An unchanged failed session can authorize replacement, never same-boot reuse."""
    if hashlib.sha256((folder/'SHA256SUMS').read_bytes()).hexdigest() != digest:
        raise ValueError('unsealed MEMBER_CLOCK isolation')
    subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'], cwd=folder, check=True)
    state = check_member_clock_isolation(folder)
    if (state != json.loads((folder/'isolation.json').read_bytes())
            or state['snapshot_verified'] is not True
            or state['snapshot_objects'] != next(a.count for a in _member_archives() if a.folder == folder)
            or state['same_boot_reuse'] is not False or state['normal_release'] is not False):
        raise ValueError('unexpected MEMBER_CLOCK isolation state')
    return state


def check_refresh_deployment(trial, plan, identity, proof, deployment):
    # A refresh may replace one application or both. Pin deployments independently.
    pair = (identity.get('image'),identity.get('package_sha256'))
    root = trial.resolve()
    if (root.name in (AC1_TRIAL, PARENT_IV_TRIAL) or pair in (FANGGE_VENDOR_AC1_PAIR, FANGGE_VENDOR_PARENT_IV_PAIR)
            or 'vendor_ac1_version' in plan or 'vendor_parent_iv_version' in plan):
        if root.name == PARENT_IV_TRIAL:
            expected, target, verify = PARENT_IV_TRIAL, PARENT_IV_READBACK, check_parent_iv_predecessor
        else:
            expected, target, verify = AC1_TRIAL, AC1_READBACK, check_ac1_predecessor
        check_install_pair(plan['signed'], pair, plan)
        if (root != ARTIFACTS/expected or trial != root or deployment != root
                or pair != MEMBER_WINDOWS[expected].pair or plan.get('ws63_trial') != expected
                or proof != ARTIFACTS/MEMBER_AUTH_TRIAL/'flash3372' or proof.resolve() != proof
                or any((root/name).exists() or (root/name).is_symlink() for name in
                       ('flash3372','verified-pack','first-boot','hi3372-boot-records','passive-transition','live-map-go'))
                or identity.get('readback_sha256') != target or verified_announcer(root) != identity):
            raise ValueError('need the sealed MEMBER_AUTH G and a new AC1 T installation')
        verify()
        return
    if (root.name in (MEMBER_QUEUE_TRIAL, MEMBER_AUTH_TRIAL)
            or plan.get('signed') in (MEMBER_QUEUE_SIGNED, MEMBER_AUTH_SIGNED)
            or pair == FANGGE_VENDOR_RX_EDGE_PAIR):
        check_install_pair(plan['signed'], pair, plan)
        auth = root.name == MEMBER_AUTH_TRIAL
        expected = MEMBER_AUTH_TRIAL if auth else MEMBER_QUEUE_TRIAL
        if (root != ARTIFACTS/expected or trial != root or plan['signed'] != MEMBER_WINDOWS[expected].signed
                or deployment != root or proof != root/'flash3372' or proof.is_symlink()
                or identity.get('readback_sha256') != RX_EDGE_READBACK or verified_announcer(root) != identity):
            raise ValueError('need bound G installation and fresh RX_EDGE readback in the same window')
        if auth:
            check_member_auth_predecessor()
        else:
            check_member_queue_predecessor()
        return
    if pair not in REUSED_PEERS:
        raise ValueError('unregistered follower update')
    _, peer, expected = REUSED_PEERS[pair]
    if root.name == MEMBER_HISTORY_TRIAL or plan.get('signed') == MEMBER_HISTORY_SIGNED:
        check_install_pair(plan['signed'], pair, plan)
        if (root != ARTIFACTS/MEMBER_HISTORY_TRIAL or trial != root or plan['signed'] != MEMBER_HISTORY_SIGNED
                or deployment != root or proof != root/'flash3372' or proof.is_symlink()
                or identity.get('readback_sha256') != TX_RETIRE_READBACK or verified_announcer(root) != identity):
            raise ValueError('need new history G deployment and a fresh TX_RETIRE T readback')
        check_member_history_predecessor()
        return
    if root.name == TX_RETIRE_TRIAL or pair == FANGGE_VENDOR_TX_RETIRE_PAIR:
        check_install_pair(plan['signed'], pair, plan)
        if (root != ARTIFACTS/TX_RETIRE_TRIAL or peer != MEMBER_CLOCK_TRIAL
                or proof != ARTIFACTS/MEMBER_CLOCK_TRIAL/'flash3372' or deployment != root
                or any((root/name).exists() or (root/name).is_symlink() for name in
                       ('flash3372','first-boot','hi3372-boot-records','passive-transition','live-map-go'))
                or identity.get('readback_sha256') != TX_RETIRE_READBACK or verified_announcer(root) != identity):
            raise ValueError('need the original MEMBER_CLOCK and a fresh TX_RETIRE T deployment')
        check_tx_retire_predecessor()
        return
    if root.name == MEMBER_CLOCK_TRIAL or plan.get('signed') == MEMBER_CLOCK_SIGNED:
        check_install_pair(plan['signed'],pair,plan)
        if (root != ARTIFACTS/MEMBER_CLOCK_TRIAL or plan['signed'] != MEMBER_CLOCK_SIGNED
                or proof != root/'flash3372' or deployment != root
                or identity.get('readback_sha256') != IV_LAST_READBACK or verified_announcer(root) != identity):
            raise ValueError('need new member clock G deployment and a fresh IV_LAST T readback')
        check_member_clock_predecessor()
        return
    if pair in (FANGGE_VENDOR_LINK_CHECK_PAIR, FANGGE_VENDOR_IV_LAST_PAIR):
        check_install_pair(plan['signed'],pair,plan)
        if (root != ARTIFACTS/plan['ws63_trial'] or proof != ARTIFACTS/peer/'flash3372' or deployment != root
                or any((root/name).exists() for name in ('flash3372','first-boot','passive-transition','live-map-go'))
                or identity.get('readback_sha256') != expected or verified_announcer(root) != identity):
            raise ValueError('need the installed GROUP_INSTALL and a fresh checked follower readback')
        if pair == FANGGE_VENDOR_IV_LAST_PAIR:
            check_iv_last_predecessor()
        else:
            check_link_predecessor()
        return
    if plan.get('signed') in (GROUP_INSTALL_SIGNED, HOST_CANCEL_SIGNED):
        check_install_pair(plan['signed'], pair, plan)
        if (root != ARTIFACTS/plan['ws63_trial'] or proof != root/'flash3372' or deployment != root or
                identity.get('readback_sha256') != INSTALL_CHECK_READBACK or verified_announcer(root) != identity):
            raise ValueError('need new G deployment and fresh 309 readback')
        if plan['signed'] == GROUP_INSTALL_SIGNED:
            check_group_install_predecessor()
        else:
            check_cancel_predecessor()
        return
    if plan.get('signed') in LEAD_SIGNATURES:
        check_install_pair(plan['signed'], pair, plan)
        install = ARTIFACTS/TX_DISPATCH_TRIAL if root.name in HISTORY_WINDOWS else root
        if (root != ARTIFACTS/plan['ws63_trial'] or proof != install/'flash3372' or deployment != root or
                identity.get('readback_sha256') != expected or verified_announcer(root) != identity):
            raise ValueError('need pinned G installation and a fresh B2_MAP readback')
        if root.name == INSTALL_CHECK_TRIAL:
            if (root/'flash3372').exists() or (root/'first-boot').exists():
                raise ValueError('installation check must reuse the current FangGe application')
            _idle_after_control_read(root/'preflight3372', proof, rx_class=True)
        elif root.name == RX_HISTORY_TRIAL:
            check_history_predecessor(root, proof)
        elif root.name == TX_DISPATCH_TRIAL:
            check_dispatch_predecessor(root)
        else:
            check_disconnected_handoff(root, ARTIFACTS/HANDOFF_TRIAL/'flash3372')
        return
    if plan.get('signed') == HOST_HANDOFF_SIGNED and pair == FANGGE_VENDOR_MEDIA_QUERY_START_PAIR:
        # Unlike QUERY_START, only the G application changes here. Its proof
        # and a fresh, plan-bound 309 AP1 read must belong to the same trial.
        check_install_pair(HOST_HANDOFF_SIGNED, pair, plan)
        if (root != ARTIFACTS/HANDOFF_TRIAL or proof != root/'flash3372' or deployment != root or
                identity.get('readback_sha256') != expected or verified_announcer(root) != identity):
            raise ValueError('need HANDOFF installation and fresh QUERY_START readback')
        return
    if (root.parent != ARTIFACTS or root.name == peer or
            plan.get('ws63_trial') != root.name or plan.get('ws63_deployment') != root.name or
            plan.get('hi3372_trial') != peer or deployment != root or
            proof != ARTIFACTS / peer / 'flash3372' or
            identity.get('readback_sha256') != expected):
        raise ValueError('expected original FangGe installation and current 309 readback')
    if pair in CENTRE_MAP_PAIRS:
        check_install_pair(HOST_HANDOFF_SIGNED, pair, plan)
        if (root.name != plan["ws63_trial"] or (root/'flash3372').exists()
                or identity.get('verified_scope') != plan['ws63_flash_range']
                or verified_announcer(root) != identity):
            raise ValueError('expected new centre-map follower and unchanged HANDOFF')
        if (root.name in (LIVE_MAP_TRIAL, MEMBER_RX_TRIAL, TX_WIRE_TRIAL)
                and ((root/'preimage309').exists() or (root/'flash309').exists())):
            raise ValueError('live map requires both original installations')
        check_disconnected_handoff(root, proof)
    elif pair == FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR:
        check_install_pair(HOST_HANDOFF_SIGNED, pair, plan)
        isolated = plan.get('sed_map_trace_version') == 3
        if (root.name != (SED_STAMP_TRIAL if isolated else RX_STAMP_TRIAL)
                or (root/'flash3372').exists()
                or identity.get('verified_scope') != [0x230000,0x3c3000]
                or verified_announcer(root) != identity):
            raise ValueError('need original HANDOFF proof and fresh RX stamp readback')
        if isolated:
            if (root/'preimage309').exists():
                raise ValueError('no flash operation in the constructor window')
            check_sed_preflight(root, proof)
    elif pair == FANGGE_VENDOR_MEDIA_TRACK_PAIR:
        # Crosses the previous sector limit. Pin the full current preimage
        # and independently read last sector, not only the old signed prefix.
        pre = (root/'preimage309/application.bin').read_bytes()
        if (identity.get('verified_scope') != [0x230000,0x3c3000] or
                len(pre) != 0x193000 or hashlib.sha256(pre).hexdigest() != TRACK_PREIMAGE or
                pre[-4096:] != (root/'preimage309/extension.bin').read_bytes()):
            raise ValueError('unverified 309 event-track sector')
    elif pair == FANGGE_VENDOR_MEDIA_QUERY_START_PAIR:
        if root.name!=QUERY_START_TRIAL or identity.get('verified_scope')!=[0x230000,0x3c3000]:
            raise ValueError('wrong passive START diagnostic installation')
        for folder,digest in (('preimage309',WAKE_READBACK),('readback309',QUERY_START_READBACK)):
            data=(root/folder/'application.bin').read_bytes()
            if len(data)!=0x193000 or hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError('invalid passive START image in '+folder)
    elif pair == FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR:
        if identity.get('verified_scope') != [0x230000,0x3c3000]:
            raise ValueError('incorrect 309 B2 wake range')
        original = root
        if plan.get('sed_map_trace_version') == 3:
            if root.name != SED_TRIAL or (root/'preimage309').exists() or verified_announcer(root) != identity:
                raise ValueError('expected fresh read-only WAKE verification')
            original = ARTIFACTS/WAKE_DEPLOYMENT
            check_sed_preflight(root, proof)
        for folder, digest in ((original/'preimage309', TRACK_READBACK), (root/'readback309', WAKE_READBACK)):
            data = (folder/'application.bin').read_bytes()
            if len(data) != 0x193000 or hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f'unverified 309 B2 wake {folder}')


def check_refresh_receipt(trial, receipt):
    identity = receipt['paired_ws63']
    pair = (identity.get('image'), identity.get('package_sha256'))
    live_map = trial.name in LIVE_MAP_PAIRS
    if live_map:
        if pair != LIVE_MAP_PAIRS[trial.name]:
            raise ValueError('live map requires the frozen follower for this window')
        check_live_map_receipt(trial, receipt)
    elif any(k in receipt for k in ('live_map_version', 'live_map_delay_ms', 'live_map_trigger',
                                    'live_map_window_unix_ns', 'live_map_ap0_only', 'vendor_map_ingress_version',
                                    'member_rx_version', 'vendor_tx_pd_version', 'vendor_b2_map_version',
                                    'rx_bracket_version', 'rx_history_version')):
        raise ValueError('crossed live map observation')
    if (trial.name in (MEMBER_AUTH_TRIAL, MEMBER_QUEUE_TRIAL, AC1_TRIAL, PARENT_IV_TRIAL)
            or receipt.get('hi3372_signed_sha256') in (MEMBER_AUTH_SIGNED, MEMBER_QUEUE_SIGNED)
            or pair in (FANGGE_VENDOR_RX_EDGE_PAIR, FANGGE_VENDOR_AC1_PAIR, FANGGE_VENDOR_PARENT_IV_PAIR)):
        raw = (trial/'plan.json').read_bytes()
        plan = json.loads(raw)
        if (receipt.get('plan_sha256') != hashlib.sha256(raw).hexdigest()
                or receipt.get('diagnostic_only') is not True or receipt.get('performance_eligible') is not False
                or trial.name not in (MEMBER_QUEUE_TRIAL, MEMBER_AUTH_TRIAL, AC1_TRIAL, PARENT_IV_TRIAL)
                or receipt.get('hi3372_signed_sha256') != MEMBER_WINDOWS[trial.name].signed
                or pair != MEMBER_WINDOWS[trial.name].pair):
            raise ValueError('unbound RX_EDGE member boot')
        check_refresh_deployment(trial, plan, identity, Path(receipt.get('hi3372_install_proof','')),
                                 Path(receipt.get('ws63_deployment','')))
        return
    if pair in (FANGGE_VENDOR_MEDIA_PARKED_PAIR, FANGGE_VENDOR_MEDIA_START_PAIR):
        plan = json.loads((trial/'plan.json').read_text())
        check_install_pair(receipt.get('hi3372_signed_sha256'), pair, plan)
        root = trial.resolve()
        if (root.parent != ARTIFACTS or root.name != plan['ws63_trial'] or
                identity.get('readback_sha256') != plan['readback_309_expected'] or
                Path(receipt.get('hi3372_install_proof', '')) != root/'flash3372' or
                Path(receipt.get('ws63_deployment', '')) != root):
            raise ValueError('fault retirement requires both readbacks in this window')
        return
    if pair not in REUSED_PEERS:
        return
    plan = json.loads((trial/'plan.json').read_text())
    check_install_pair(receipt.get('hi3372_signed_sha256'), pair, plan)
    if pair in LIVE_MAP_PAIRS.values():
        if type(receipt.get('vendor_rx_base_version')) is not int or receipt['vendor_rx_base_version'] != 1:
            raise ValueError('missing RX base observation version')
    elif 'vendor_rx_base_version' in receipt:
        raise ValueError('unexpected RX base version')
    if pair in CENTRE_MAP_PAIRS:
        if type(receipt.get('vendor_child_map_version')) is not int or receipt['vendor_child_map_version'] != 1:
            raise ValueError('missing child map observation version')
    elif 'vendor_child_map_version' in receipt:
        raise ValueError('unexpected child map version')
    if pair in STAMP_PAIRS:
        if (type(receipt.get('rx_stamp_version')) is not int or receipt['rx_stamp_version'] != 1 or
                receipt.get('plan_sha256') != hashlib.sha256((trial/'plan.json').read_bytes()).hexdigest()
                or receipt.get('bcpu_status_window') or receipt.get('vendor_schedule_observation')):
            raise ValueError('wrong RX stamp observation')
    elif 'rx_stamp_version' in receipt:
        raise ValueError('RX stamp evidence on a historical pair')
    if pair in B2_QUEUE_PAIRS:
        isolated = plan.get('sed_map_trace_version') == 3
        if (isolated != (receipt.get('media_txpd_trace') is True) or
                (isolated or live_map) != (receipt.get('diagnostic_only') is True) or
                isolated != ('media_txpd_trace_sha256' in receipt) or
                isolated == ('vendor_install_boot_sha256' in receipt) or
                receipt.get('sed_map_trace_version') != plan.get('sed_map_trace_version') or
                isolated and (receipt.get('performance_eligible') is not False or
                              receipt.get('plan_sha256') != hashlib.sha256((trial/'plan.json').read_bytes()).hexdigest())):
            raise ValueError('mixed WAKE and isolated map observations')
        if isolated:
            d = trial/'observed-3372'
            marker = 'SED_READBACK='+sed_readback_id(trial)
            for filename in (SED_TRACE+'.log', 'records.log'):
                if (d/filename).read_text(errors='replace').splitlines().count(marker) != 1:
                    raise ValueError('unbound FangGe window at '+filename)
            for core in ('bt','acpu'):
                path = core+'-live-code-info.bin'
                if (d/path).read_bytes() != (trial/'preflight3372'/path).read_bytes():
                    raise ValueError('different live FangGe code after SED observation')
    check_refresh_deployment(trial, plan, identity, Path(receipt.get('hi3372_install_proof','')),
                             Path(receipt.get('ws63_deployment','')))


def live_map_release(window):
    if window in LEAD_IMAGES:
        return MEDIA_PROFILES[LEAD_IMAGES[window][0]][0]
    return HOST_HANDOFF_RELEASE


def check_install_pair(signed, pair, plan):
    """Reject crossed deployments at capture and replay, including a v1/v2 record swap."""
    window = MEMBER_WINDOWS.get(plan.get('ws63_trial'))
    if window:
        window.verify(plan)
        if signed != window.signed or pair != window.pair:
            raise ValueError('wrong member observation images')
        return
    if (signed in (MEMBER_CLOCK_SIGNED, MEMBER_HISTORY_SIGNED, MEMBER_QUEUE_SIGNED, MEMBER_AUTH_SIGNED)
            or pair in (FANGGE_VENDOR_TX_RETIRE_PAIR, FANGGE_VENDOR_RX_EDGE_PAIR, FANGGE_VENDOR_AC1_PAIR, FANGGE_VENDOR_PARENT_IV_PAIR)
            or any(key in plan for key in ('vendor_parent_iv_version', 'vendor_ac1_version', 'member_auth_version',
                                           'member_queue_version', 'vendor_rxpd_window_version',
                                           'member_history_version', 'member_remote_features_version',
                                           'vendor_tx_retire_version', 'member_clock_version'))):
        raise ValueError('unregistered member observation window')
    if (plan.get('ws63_trial') == IV_LAST_TRIAL or 'vendor_iv_last_version' in plan
            or pair == FANGGE_VENDOR_IV_LAST_PAIR):
        check_iv_last_plan(plan)
        if signed != GROUP_INSTALL_SIGNED or pair != FANGGE_VENDOR_IV_LAST_PAIR:
            raise ValueError('wrong IV-last comparison images')
        return
    if (plan.get('ws63_trial') == LINK_CHECK_TRIAL or 'vendor_link_check_version' in plan
            or pair == FANGGE_VENDOR_LINK_CHECK_PAIR):
        check_link_plan(plan)
        if signed != GROUP_INSTALL_SIGNED or pair != FANGGE_VENDOR_LINK_CHECK_PAIR:
            raise ValueError('wrong paired link observation images')
        return
    if signed == GROUP_INSTALL_SIGNED or plan.get('ws63_trial') == GROUP_INSTALL_TRIAL or 'group_install_version' in plan:
        check_group_install_plan(plan)
        if signed != GROUP_INSTALL_SIGNED or pair != FANGGE_VENDOR_INSTALL_CHECK_PAIR:
            raise ValueError('wrong G install observation pair')
        return
    if signed == HOST_CANCEL_SIGNED or plan.get('ws63_trial') == HOST_CANCEL_TRIAL or 'host_cancel_version' in plan:
        check_host_cancel_plan(plan)
        if signed != HOST_CANCEL_SIGNED or pair != FANGGE_VENDOR_INSTALL_CHECK_PAIR:
            raise ValueError('wrong cancellation observation pair')
        return
    isolated = 'sed_map_trace_version' in plan
    window = plan.get('ws63_trial')
    live_map = window in LIVE_MAP_PAIRS
    dispatch = window in (TX_DISPATCH_TRIAL, *HISTORY_WINDOWS)
    if (window == INSTALL_CHECK_TRIAL) != (pair == FANGGE_VENDOR_INSTALL_CHECK_PAIR) or (
            window != INSTALL_CHECK_TRIAL and 'vendor_install_check_version' in plan):
        raise ValueError('unexpected T installation check')
    if window not in HISTORY_WINDOWS and any(k in plan for k in ('rx_history_version', 'hi3372_reused')):
        raise ValueError('member RX history requires reused TX_DISPATCH')
    if (signed == HOST_DISPATCH_SIGNED) != dispatch or (not dispatch and 'tx_dispatch_version' in plan):
        raise ValueError('dispatch requires a separate Host build and observation')
    if (signed in LEAD_SIGNATURES) != (window in LEAD_IMAGES) or (
            signed not in LEAD_SIGNATURES and any(k in plan for k in
                                               ('rx_lead_version','rx_lead_us','loss_tail_version'))):
        raise ValueError('source order requires the isolated RX_LEAD installation')
    if live_map:
        if signed != live_map_release(window).signed or pair != LIVE_MAP_PAIRS[window]:
            raise ValueError('live map requires the frozen image pair for this window')
        _, verify_plan, _ = LIVE_MAP_WINDOWS[window]
        verify_plan(plan)
    elif pair in (FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR, FANGGE_VENDOR_MEDIA_TX_PD_PAIR,
                   FANGGE_VENDOR_MEDIA_B2_MAP_PAIR) or any(
            k in plan for k in ('live_map_version', 'live_map_delay_ms', 'vendor_map_ingress_version',
                                'live_map_ap0_only', 'member_rx_version', 'vendor_tx_pd_version', 'vendor_b2_map_version', 'rx_bracket_version')):
        raise ValueError('live map requires the isolated HANDOFF window')
    if pair not in LIVE_MAP_PAIRS.values() and (
            'vendor_rx_base_version' in plan or plan.get('ws63_trial') == RX_BASE_TRIAL):
        raise ValueError('RX base trial requires its own follower')
    if pair not in CENTRE_MAP_PAIRS and (
            'vendor_child_map_version' in plan or plan.get('ws63_trial') == CHILD_MAP_TRIAL):
        raise ValueError('child map trial requires its own follower')
    if pair in CENTRE_MAP_PAIRS:
        if pair == FANGGE_VENDOR_MEDIA_RX_BASE_PAIR and not live_map:
            check_rx_base_plan(plan)
        elif pair == FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR:
            check_child_map_plan(plan)
        if signed != live_map_release(window).signed:
            raise ValueError('child map requires the pinned G image')
    elif pair == FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR:
        if isolated:
            check_sed_stamp_plan(plan)
        else:
            check_stamp_plan(plan)
        if signed != HOST_HANDOFF_SIGNED:
            raise ValueError('RX stamp requires HANDOFF and the frozen follower build')
    elif 'rx_stamp_version' in plan or plan.get('ws63_trial') in (RX_STAMP_TRIAL, SED_STAMP_TRIAL):
        raise ValueError('RX stamp requires its own follower')
    if signed in (HOST_HANDOFF_SIGNED, *LEAD_SIGNATURES):
        if not live_map and pair != FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR and (
                isolated or any(k in plan for k in ('txpd_pc', 'diagnostic_only', 'performance_eligible', 'hits'))):
            raise ValueError('HANDOFF installation uses normal traffic only')
    elif 'tx_handoff_version' in plan or plan.get('ws63_trial') == HANDOFF_TRIAL:
        raise ValueError('handoff requires its own image')
    elif isolated or 'original_309_deployment' in plan or plan.get('ws63_trial') == SED_TRIAL:
        if not isolated or signed != HOST_START_SIGNED or pair != FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR:
            raise ValueError('SED diagnostic requires the exact START/WAKE pair')
    if signed in MEDIA_PROFILES or pair in FANGGE_VENDOR_MEDIA_PAIRS:
        if not media_pair_matches(signed, pair):
            raise ValueError('native media requires the exact FangGe and 309 pair')
        release, elf, _, ws_elf = MEDIA_PROFILES[signed]
        refresh = pair == FANGGE_VENDOR_MEDIA_REFRESH_PAIR
        if refresh:
            ws_elf = REFRESH_ELF
        required = dict(signed=signed, elf=elf, controller=HI3372_CONTROLLER_PIN,
            ws63_elf=ws_elf, ws63_signed=pair[0], ws63_package=pair[1],
            rounds=1, retry=0, source_seconds=None, nominal_source_ms=3000, rf_samples=0,
            capture_seconds=30, bcpu_status_window=False, vendor_schedule=False, vendor_install=True,
            host_paths=True, host_path_version=2, stock_bandwidth=1, query_media=True,
            flash_backup_sha=release.predecessor, fangge_after=release.full,
            flash_range=[0x2d000, 0x2d000 + release.span], ws63_flash_range=[0x230000, 0x3c2000],
            ws63_address='026300000309', opcode='0x2811', allocation=1)
        if signed == HOST_DOWN_SIGNED:
            required.update(media_boundary=True, first_tx_icb=True, role_order='FangGe G / WS63 23121309 T',
                ws63_reused=True, media_txpd_trace=True, txpd_pc=0x3c4fa, hits=1,
                diagnostic_only=True, vendor_peer_phase=False, vendor_schedule_parent=False,
                readback_309_expected='6102ccf3eee0758f66347520fe63cb696548367334c34d7b09ef4b89e61829aa')
        elif not isolated and plan.get('media_txpd_trace', False) is not False:
            raise ValueError('TXPD stop is isolated to the FangGe loss guard candidate')
        if signed in HOST_FLOW_IMAGES:
            required.update(media_boundary=True, first_tx_icb=True, role_order='FangGe G / WS63 23121309 T',
                vendor_peer_phase=False, vendor_schedule_parent=False, completion_observation=True,
                rxpd_words=True, media_txpd_trace=False, ws63_reused=signed in HOST_FIXED_IMAGES,
                restore_309='6102ccf3eee0758f66347520fe63cb696548367334c34d7b09ef4b89e61829aa',
                readback_309_expected=FLOW_READBACK)
        if signed in HOST_FIXED_IMAGES:
            required.update(clock_observation=True, media_clock='systick_fixed_hz',
                            ws63_deployment='hi3372-media-flow-20261213')
        if refresh:
            if not plan.get('ws63_trial') or plan['ws63_trial'] == TAIL_DEPLOYMENT:
                raise ValueError('a separate refresh window is required')
            required.update(ws63_reused=False, hi3372_trial=TAIL_DEPLOYMENT, ws63_deployment=plan['ws63_trial'],
                            restore_309=FLOW_READBACK, readback_309_expected=REFRESH_READBACK,
                            projection_refresh=True, ws63_source_revision='cc0c497260df65042ac883eefe79f68b5b2b5a80')
        elif signed in HOST_OWNER_IMAGES:
            window = plan.get('ws63_trial')
            if not window or not isinstance(window, str) or Path(window).name != window or window in ('.', '..', TAIL_DEPLOYMENT):
                raise ValueError('new retirement deployment required')
            required.update(ws63_reused=False, hi3372_trial=window, ws63_deployment=window,
                            projection_refresh=True, parked_ingress=True, fault_group=True)
            if signed in LEAD_SIGNATURES:
                required.update(start_methods_version=2, fangge_source_revision=LEAD_IMAGES[window][2])
            elif signed == HOST_HANDOFF_SIGNED:
                required.update(start_methods_version=2, fangge_source_revision=HANDOFF_REVISION)
            elif signed == HOST_START_SIGNED:
                required.update(restore_309=PARKED_READBACK, readback_309_expected=START_READBACK,
                                start_methods_version=2,
                                fangge_source_revision='333e87ada6ac101864feff8c78566758b915f912',
                                ws63_source_revision='ddcca71ede7382f557d607967f34ebe795579529')
            else:
                required.update(restore_309=REFRESH_READBACK, readback_309_expected=PARKED_READBACK,
                                fangge_source_revision='f4cd7051b72c3814ed70e0239b88452531f7c942',
                                ws63_source_revision='3321eb9782c18ceaf8e6b7a1827272e2438fb582')
        elif plan.get('projection_refresh',False) is not False:
            raise ValueError('reprojection requires the pinned refresh follower')
        if pair == FANGGE_VENDOR_MEDIA_TRACK_PAIR:
            required.update(hi3372_trial=START_DEPLOYMENT, ws63_elf=TRACK_ELF,
                            ws63_source_revision=TRACK_REVISION, rx_event_track_version=1,
                            ws63_flash_range=[0x230000,0x3c3000], restore_309=TRACK_PREIMAGE,
                            readback_309_expected=TRACK_READBACK)
        elif pair == FANGGE_VENDOR_INSTALL_CHECK_PAIR:
            required.update(hi3372_trial=TX_DISPATCH_TRIAL, hi3372_reused=True, ws63_reused=False,
                            ws63_elf=INSTALL_CHECK_ELF, ws63_source_revision=INSTALL_CHECK_REVISION,
                            ws63_flash_range=[0x230000, TX_PD_END], restore_309=B2_MAP_READBACK,
                            readback_309_expected=INSTALL_CHECK_READBACK, rx_event_track_version=1,
                            b2_ingress_version=1, **live_map_features(window))
        elif pair == FANGGE_VENDOR_MEDIA_B2_MAP_PAIR:
            required.update(hi3372_trial=HANDOFF_TRIAL, ws63_elf=B2_MAP_ELF,
                            ws63_source_revision=B2_MAP_REVISION, rx_event_track_version=1,
                            ws63_flash_range=[0x230000, TX_PD_END], restore_309=TX_PD_READBACK,
                            readback_309_expected=B2_MAP_READBACK, b2_ingress_version=1,
                            **live_map_features(window))
            if window in LEAD_IMAGES:
                required.update(hi3372_trial=window, ws63_reused=True, original_309_deployment=B2_MAP_TRIAL,
                                restore_309=B2_MAP_READBACK,
                                prior_window=RX_LEAD_TRIAL if window == TX_DISPATCH_TRIAL else B2_MAP_TRIAL)
                if window == RX_HISTORY_TRIAL:
                    required.update(hi3372_trial=TX_DISPATCH_TRIAL, prior_window=TX_DISPATCH_TRIAL,
                                    hi3372_reused=True, prior_fangge_phase=8)
        elif pair == FANGGE_VENDOR_MEDIA_TX_PD_PAIR:
            required.update(hi3372_trial=HANDOFF_TRIAL, ws63_elf=TX_PD_ELF,
                            ws63_source_revision=TX_PD_REVISION, rx_event_track_version=1,
                            ws63_flash_range=[0x230000,TX_PD_END], restore_309=TX_PD_PREIMAGE,
                            readback_309_expected=TX_PD_READBACK, b2_ingress_version=1,
                            member_rx_version=1, vendor_tx_pd_version=1)
            if window == TX_WIRE_TRIAL:
                required.update(ws63_reused=True, restore_309=TX_PD_READBACK,
                                original_309_deployment=TX_PD_TRIAL, tx_wire_version=1)
        elif pair == FANGGE_VENDOR_MEDIA_MAP_INGRESS_PAIR:
            required.update(hi3372_trial=HANDOFF_TRIAL, ws63_elf=MAP_INGRESS_ELF,
                            ws63_source_revision=MAP_INGRESS_REVISION, rx_event_track_version=1,
                            ws63_flash_range=[0x230000,0x3c4000], restore_309=MAP_INGRESS_PREIMAGE,
                            readback_309_expected=MAP_INGRESS_READBACK, b2_ingress_version=1)
            if window == MEMBER_RX_TRIAL:
                required.update(ws63_reused=True, restore_309=MAP_INGRESS_READBACK,
                                original_309_deployment=MAP_INGRESS_TRIAL, member_rx_version=1)
        elif pair == FANGGE_VENDOR_MEDIA_RX_BASE_PAIR:
            required.update(hi3372_trial=HANDOFF_TRIAL, ws63_elf=RX_BASE_ELF,
                            ws63_source_revision=RX_BASE_REVISION, rx_event_track_version=1,
                            ws63_flash_range=[0x230000,0x3c3000], restore_309=CHILD_MAP_READBACK,
                            readback_309_expected=RX_BASE_READBACK, b2_ingress_version=1)
            if live_map:
                required.update(ws63_reused=True, restore_309=RX_BASE_READBACK)
        elif pair == FANGGE_VENDOR_MEDIA_CHILD_MAP_PAIR:
            required.update(hi3372_trial=HANDOFF_TRIAL, ws63_elf=CHILD_MAP_ELF,
                            ws63_source_revision=CHILD_MAP_REVISION, rx_event_track_version=1,
                            ws63_flash_range=[0x230000,0x3c3000], restore_309=RX_STAMP_READBACK,
                            readback_309_expected=CHILD_MAP_READBACK, b2_ingress_version=1)
        elif pair == FANGGE_VENDOR_MEDIA_RX_STAMP_PAIR:
            required.update(hi3372_trial=HANDOFF_TRIAL, ws63_elf=RX_STAMP_ELF,
                            ws63_source_revision=RX_STAMP_REVISION, rx_event_track_version=1,
                            ws63_flash_range=[0x230000,0x3c3000], restore_309=QUERY_START_READBACK,
                            readback_309_expected=RX_STAMP_READBACK, b2_ingress_version=1)
            if isolated:
                required.update(ws63_reused=True, media_txpd_trace=True, restore_309=RX_STAMP_READBACK)
        elif pair == FANGGE_VENDOR_MEDIA_QUERY_START_PAIR:
            required.update(ws63_elf=QUERY_START_ELF,
                            ws63_source_revision=QUERY_START_REVISION, rx_event_track_version=1,
                            ws63_flash_range=[0x230000,0x3c3000],
                            readback_309_expected=QUERY_START_READBACK, b2_ingress_version=1,
                            query_start_version=1)
            if signed == HOST_HANDOFF_SIGNED:
                required.update(hi3372_trial=HANDOFF_TRIAL, ws63_trial=HANDOFF_TRIAL,
                                ws63_deployment=HANDOFF_TRIAL, original_309_deployment=QUERY_START_TRIAL,
                                prior_window=QUERY_START_TRIAL, prior_fangge_phase=7, ws63_reused=True,
                                restore_309=QUERY_START_READBACK, tx_handoff_version=1)
            else:
                required.update(hi3372_trial=START_DEPLOYMENT, ws63_trial=QUERY_START_TRIAL,
                                ws63_deployment=QUERY_START_TRIAL, restore_309=WAKE_READBACK,
                                prior_window=SED_TRIAL, prior_fangge_phase=4)
        elif pair == FANGGE_VENDOR_MEDIA_B2_WAKE_PAIR:
            required.update(hi3372_trial=START_DEPLOYMENT, ws63_elf=WAKE_ELF,
                            ws63_source_revision=WAKE_REVISION, rx_event_track_version=1,
                            ws63_flash_range=[0x230000,0x3c3000], restore_309=TRACK_READBACK,
                            readback_309_expected=WAKE_READBACK, b2_ingress_version=1,
                            prior_window='hi3372-event-window-20261213', prior_fangge_phase=7)
            if isolated:
                required.update(sed_map_trace_version=3, media_txpd_trace=True, diagnostic_only=True,
                                performance_eligible=False, txpd_pc=0x3c4fa, hits=1,
                                prior_window=WAKE_DEPLOYMENT, prior_fangge_phase=8,
                                original_309_deployment=WAKE_DEPLOYMENT, ws63_reused=True,
                                ws63_trial=SED_TRIAL, ws63_deployment=SED_TRIAL, restore_309=WAKE_READBACK)
        elif 'rx_event_track_version' in plan:
            raise ValueError('unexpected event track on historical follower')
        if pair not in (FANGGE_VENDOR_MEDIA_QUERY_START_PAIR, *STAMP_PAIRS) and 'query_start_version' in plan:
            raise ValueError('unexpected START decision record on historical follower')
        if pair not in B2_QUEUE_PAIRS and 'b2_ingress_version' in plan:
            raise ValueError('unexpected B2 ingress timing on historical follower')
        if signed not in (HOST_START_SIGNED, HOST_HANDOFF_SIGNED, *LEAD_SIGNATURES) and 'start_methods_version' in plan:
            raise ValueError('unexpected START transaction version for a historical layout')
        if signed in HOST_TAIL_IMAGES:
            required.update(credit_tail=True)
        elif plan.get('credit_tail', False) is not False:
            raise ValueError('credit tail requires the pinned extended media image')
        if signed == HOST_ICB_SIGNED:
            required.update(restore_309='7ae4d9013f38f36faa0e5f24d9dbc41cacb7e4c943bc53f3ccc194916ed55432',
                readback_309_expected='6102ccf3eee0758f66347520fe63cb696548367334c34d7b09ef4b89e61829aa',
                media_boundary=True, first_tx_icb=True, role_order='FangGe G / WS63 23121309 T')
        for key, value in required.items():
            if key not in plan or type(plan[key]) != type(value) or plan[key] != value:
                raise ValueError(f'native media plan differs at {key}')
        return
    if (signed == HOST_GUARD_SIGNED) != (pair == FANGGE_VENDOR_GUARD_PAIR):
        raise ValueError('Host guard requires the exact guarded 309 T')
    if ((signed in HOST_PATH_IMAGES) != (plan.get('host_paths') is True) or
            (signed in HOST_PATH_IMAGES and pair not in INSTALL_PAIRS) or
            (pair in INSTALL_PAIRS) != (plan.get('vendor_install') is True) or
            pair in INSTALL_PAIRS and (signed not in (STOCK_PEER_GFSK_2M_SIGNED,*HOST_PATH_IMAGES) or
                (plan.get('ws63_signed'), plan.get('ws63_package')) != pair or plan.get('vendor_schedule') or
                plan.get('stock_bandwidth') != 1 or
                tuple(plan.get(k) for k in ('rounds','retry','source_seconds','rf_samples')) != (1,0,0,0))):
        raise ValueError('initial installation differs from the pinned zero-media pair')
    if signed == HOST_GUARD_SIGNED:
        frozen = dict(signed=signed, elf=HOST_GUARD_ELF, host_path_version=2, controller=HI3372_CONTROLLER_PIN,
                      ws63_elf='8e2996f1d1b5616f41904ff4959c52f92d79478af4668ed86b06caef6da1cd8f',
                      capture_seconds=30, bcpu_status_window=False, vendor_schedule=False,
                      flash_backup_sha=HOST_GUARD_RELEASE.predecessor, fangge_after=HOST_GUARD_RELEASE.full,
                      flash_range=[0x2d000, 0x14c000], ws63_address='026300000309', opcode='0x2811', allocation=1)
        for key, value in frozen.items():
            if plan.get(key) != value:
                raise ValueError(f'guarded Host path plan differs at {key}')
    elif signed == HOST_PATH_SIGNED and plan.get('host_path_version', 1) != 1:
        raise ValueError('original Host path requires a v1 record')


def host_path_record(raw, *, guarded):
    record = decode_host_paths(raw)
    if record['initialized'] and record.get('version', 1) != (2 if guarded else 1):
        raise ValueError('Host path record version differs from the signed application')
    return record


def service_release(elf):
    identity = hashlib.sha256(elf.read_bytes()).hexdigest()
    if identity == SERVICE_ELF:
        return ServiceRelease('services', SERVICE_SIGNED, 1146608, FULL, SERVICE_FULL, 0x118000)
    if identity == CAPS_ELF:
        return ServiceRelease('capabilities',
            '0e90928cd6225682d3a07efeecbda8a1da39ffc98cc0fa63d199db3e7dea1c29', 1152864,
            '590763a5530e237dea18da195619259bd7a43afc7b00575e931fab2dae6e3678',
            '3d17efb0e5c34bd6c97ee514ab23a128b864bfb90bc8bb5681bac92de772604f', 0x11a000)
    if identity == CONFIG_ELF:
        return ServiceRelease('configuration',CONFIG_SIGNED,1156112,
            'ace6f8cfe65abc09657852aa0064936f78d2cae7e250d8a9f8193e3f2f793399',
            '5df58cbaa7aff2dc72ca03583d882681f88f734ec00c0e622f4caeaf2e91d8e5',0x11b000)
    if identity == SOURCE_ELF:
        return ServiceRelease('source-identity', SOURCE_SIGNED, 1160464,
            'b04beed4cdde61fe573ed1ca33f687c5ffabed11563eddec6d14491b955ec410',
            '4946c3f985ffbcbb1042fb0c94f8893fa56f874d8fe26c40b9d3ae49b91201d5', 0x11c000)
    if identity == DUPLEX_ELF:
        return ServiceRelease('duplex-configuration', DUPLEX_SIGNED, 1161344,
            '4946c3f985ffbcbb1042fb0c94f8893fa56f874d8fe26c40b9d3ae49b91201d5',
            'e2d4fea6d1ac3fa40a9cd6ed127b84f9feddb06de011144831d0f0aa5bf29b62', 0x11c000)
    if identity == NATIVE_PARENT_ELF:
        return ServiceRelease('native-parent', NATIVE_PARENT_SIGNED, 1161696,
            'e2d4fea6d1ac3fa40a9cd6ed127b84f9feddb06de011144831d0f0aa5bf29b62',
            'ff0ffca5d980afa09a944f733f0c8c875c1898969117cc555d1a08a759e046bb', 0x11c000)
    if identity == NATIVE_GROUP_ELF:
        return ServiceRelease('native-group', NATIVE_GROUP_SIGNED, 1162576,
            'ff0ffca5d980afa09a944f733f0c8c875c1898969117cc555d1a08a759e046bb',
            '6f7b34e4c2628de614370b9cbae9781ae4cce0bef4819dd5c9a4b9d84e46dea2', 0x11c000)
    if identity == NATIVE_CONTROLLER_ELF:
        return ServiceRelease('native-controller', NATIVE_CONTROLLER_SIGNED, 1164848,
            '60fdecb2f74ec1db34ea594a8b13cb8bdd28f46d3b0d2ab3c4c2e50390cc3516',
            'f6dd398145e13fb4bdd7ca2c172369b9aeff665dd3dd1f4bc79d8293da28bdb6', 0x11d000)
    if identity == NATIVE_CONTROLLER_WIRE_ELF:
        return ServiceRelease('native-controller-wire', NATIVE_CONTROLLER_WIRE_SIGNED, 1165008,
            'f6dd398145e13fb4bdd7ca2c172369b9aeff665dd3dd1f4bc79d8293da28bdb6',
            '75b2805f61f2bec73344d8dc086823482b979fed9e5a9d324f61421899f22313', 0x11d000)
    if identity == NATIVE_CONTROLLER_RESULT_ELF:
        return ServiceRelease('native-controller-result', NATIVE_CONTROLLER_RESULT_SIGNED, 1165184,
            '75b2805f61f2bec73344d8dc086823482b979fed9e5a9d324f61421899f22313',
            'c511bacfdf01829340c7bb946b7c92fe912f825433b3259e5ce2c1f2c4269426', 0x11d000)
    if identity == NATIVE_CONTROLLER_CROSS_ELF:
        return ServiceRelease('native-controller-result', NATIVE_CONTROLLER_CROSS_SIGNED, 1165184,
            'c511bacfdf01829340c7bb946b7c92fe912f825433b3259e5ce2c1f2c4269426',
            '8d904eddd1104768a8858c4615e9e589b5d383b3a750e8dfff6c76a47d418385', 0x11d000)
    if identity == NATIVE_CONTROLLER_TRANSPORT_ELF:
        return ServiceRelease('native-controller-transport', NATIVE_CONTROLLER_TRANSPORT_SIGNED, 1165536,
            '8d904eddd1104768a8858c4615e9e589b5d383b3a750e8dfff6c76a47d418385',
            '85816bbefc0905dcd4bbc532e3c4df4d55477efae1019415a810e2fa86647b93', 0x11d000)
    if identity == NATIVE_CONTROLLER_FIXED_ELF:
        return ServiceRelease('native-controller-fixed', NATIVE_CONTROLLER_FIXED_SIGNED, 1164800,
            '85816bbefc0905dcd4bbc532e3c4df4d55477efae1019415a810e2fa86647b93',
            'b22b7c0c483ab7774d3dcdec4f781db7d2851cbca573f67233acefa958ae2762', 0x11d000)
    if identity == NATIVE_OPEN_ELF:
        return ServiceRelease('native-open', NATIVE_OPEN_SIGNED, 1167216,
            'b22b7c0c483ab7774d3dcdec4f781db7d2851cbca573f67233acefa958ae2762',
            '781d51bb049a5df999f0db270d1bfa2117ba8129e31bb2409593eb3d2eef48d3', 0x11d000)
    if identity == NATIVE_MEMBER_HCI_ELF:
        return ServiceRelease('native-member-hci', NATIVE_MEMBER_HCI_SIGNED, 1167600,
            '07c3e68c3b211336b316ccb6c504ad531a99d07a34ae1cf8b728120997233100',
            '4549b61fe53aad58b059c22b40d9fffed4549b968cfad14f0027d484d727e669', 0x11e000)
    if identity == NATIVE_MEMBER_LABEL_ELF:
        return ServiceRelease('native-member-label', NATIVE_MEMBER_LABEL_SIGNED, 1167840,
            '4549b61fe53aad58b059c22b40d9fffed4549b968cfad14f0027d484d727e669',
            '060c63827fbb843d60180456f62ca3d1efd78bd4e39b655ac03b7cdc921bca53', 0x11e000)
    if identity == NATIVE_MEMBER_LABEL_ABI_ELF:
        return ServiceRelease('native-member-label', NATIVE_MEMBER_LABEL_ABI_SIGNED, 1167856,
            '060c63827fbb843d60180456f62ca3d1efd78bd4e39b655ac03b7cdc921bca53',
            '2e41e8ad2fdd4524c3734ec5f42e4fe2a189b123f3d6b6d73d16ff599d3babbb', 0x11e000)
    if identity == NATIVE_MEMBER_STANDARD_ELF:
        return ServiceRelease('native-member-standard', NATIVE_MEMBER_STANDARD_SIGNED, 1167520,
            '2e41e8ad2fdd4524c3734ec5f42e4fe2a189b123f3d6b6d73d16ff599d3babbb',
            '473981bbdbfeb02fa30b7784720c22aef8f84db6d929984aa4e825fdc62d925c', 0x11e000)
    if identity == NATIVE_INCOMING_ELF:
        return ServiceRelease(NATIVE_INCOMING_LAYOUT, NATIVE_INCOMING_SIGNED, 1166208,
            '473981bbdbfeb02fa30b7784720c22aef8f84db6d929984aa4e825fdc62d925c',
            '660438e3d3f3ea1de86a53dea55b06f02196b2b787a3e035f285fdd902936dae', 0x11e000)
    if identity == NATIVE_INCOMING_PAIR_OWNER_ELF:
        return ServiceRelease(NATIVE_INCOMING_LAYOUT, NATIVE_INCOMING_PAIR_OWNER_SIGNED, 1166144,
            '660438e3d3f3ea1de86a53dea55b06f02196b2b787a3e035f285fdd902936dae',
            '5b100d6dc6a31c4db70197844348cb1b3fe99d4f768e837b06a1a631da959912', 0x11e000)
    if identity == NATIVE_INCOMING_B0_ISOLATED_ELF:
        return ServiceRelease(NATIVE_INCOMING_LAYOUT, NATIVE_INCOMING_B0_ISOLATED_SIGNED, 1166144,
            'd603ad1c0711bfa928b72b8a572ed5a88dd775df3ee2a79b104ef8a4a5d616fb',
            'a244e47ab9548d373a6be30024e29f51c102186e9b00859d7aaf691f805ec966', 0x11e000)
    if identity == NATIVE_INCOMING_LABEL_ELF:
        return ServiceRelease(NATIVE_INCOMING_LABEL_LAYOUT, NATIVE_INCOMING_LABEL_SIGNED, 1166496,
            'a244e47ab9548d373a6be30024e29f51c102186e9b00859d7aaf691f805ec966',
            'e99a764bf4c9f824a3fb78aece20a3299232953772a27744fdfa33885b67e336', 0x11e000)
    if identity == NATIVE_INCOMING_READINESS_ELF:
        return ServiceRelease(NATIVE_INCOMING_READINESS_LAYOUT, NATIVE_INCOMING_READINESS_SIGNED, 1166464,
            'e99a764bf4c9f824a3fb78aece20a3299232953772a27744fdfa33885b67e336',
            '5bdf35bcf73fef3cc988453d8fb2b764dbd657c896b7d195cff3aec0c21fba7c', 0x11e000)
    if identity == NATIVE_INCOMING_RESPONSE_ELF:
        return ServiceRelease(NATIVE_INCOMING_RESPONSE_LAYOUT, NATIVE_INCOMING_RESPONSE_SIGNED, 1167296,
            '5bdf35bcf73fef3cc988453d8fb2b764dbd657c896b7d195cff3aec0c21fba7c',
            '198cc9aef37c17a3a52b7f75786f5ad6f160ef33d86e0858a58e27f7364e64b0', 0x11e000)
    if identity == LOCAL_FEATURES_ELF:
        return ServiceRelease(LOCAL_FEATURES_LAYOUT, LOCAL_FEATURES_SIGNED, 1141584,
            '5b100d6dc6a31c4db70197844348cb1b3fe99d4f768e837b06a1a631da959912',
            '1de3a12d20b4d45410338bf9e5274488580727aa2838503be36822091dc9707a', 0x11e000)
    if identity == STANDARD_CONTROLLER_FIXED_ELF:
        return ServiceRelease('standard-controller-fixed', STANDARD_CONTROLLER_FIXED_SIGNED, 1164960,
            '1de3a12d20b4d45410338bf9e5274488580727aa2838503be36822091dc9707a',
            '193f041a506b10961adc38a4b83cb11a07e5bcebd5ce04f2077419ff88b76b01', 0x11e000)
    if identity == STANDARD_ADDRESS_ISOLATED_ELF:
        return ServiceRelease('standard-controller-fixed', STANDARD_ADDRESS_ISOLATED_SIGNED, 1164960,
            '193f041a506b10961adc38a4b83cb11a07e5bcebd5ce04f2077419ff88b76b01',
            '0cdc94e36f6e114409fc419b4656d57a637dfd7ead468ab04e1c69d573b27c7e', 0x11e000)
    if identity == VENDOR_ADDRESS_ISOLATED_ELF:
        return ServiceRelease('native-controller-fixed', VENDOR_ADDRESS_ISOLATED_SIGNED, 1164800,
            '0cdc94e36f6e114409fc419b4656d57a637dfd7ead468ab04e1c69d573b27c7e',
            '8255b8e0b1d1626d96ed9ea4f650a9d8d3e39cc0cc398b1feb05cecde4e54ade', 0x11e000)
    if identity == VENDOR_OPEN_CAPTURE_ELF:
        return ServiceRelease('native-member-label', VENDOR_OPEN_CAPTURE_SIGNED, 1167856,
            '8255b8e0b1d1626d96ed9ea4f650a9d8d3e39cc0cc398b1feb05cecde4e54ade',
            '678e5428e87d4bbbe19c587ab3b4257b5f82f4a563a4375edfd8bc1b1ca8cd50', 0x11e000)
    if identity == STOCK_ACB_OFFSET_ELF:
        return ServiceRelease(STOCK_ACB_OFFSET_LAYOUT, STOCK_ACB_OFFSET_SIGNED, 1168656,
            '678e5428e87d4bbbe19c587ab3b4257b5f82f4a563a4375edfd8bc1b1ca8cd50',
            '273d42221f49db11028d02e590414f076b9fa6cbbd27ce9196579557edf0064b', 0x11e000)
    if identity == STOCK_ACB_PHASE_ELF:
        return ServiceRelease(STOCK_ACB_PHASE_LAYOUT, STOCK_ACB_PHASE_SIGNED, 1168864,
            '273d42221f49db11028d02e590414f076b9fa6cbbd27ce9196579557edf0064b',
            'a982dfb39215fad9323666049618dbd70d86db20b794343eb0616522fe32cdde', 0x11e000)
    if identity == STOCK_ACB_PHASE_R2_ELF:
        return ServiceRelease(STOCK_ACB_PHASE_LAYOUT, STOCK_ACB_PHASE_R2_SIGNED, 1168864,
            'a982dfb39215fad9323666049618dbd70d86db20b794343eb0616522fe32cdde',
            '964a54383ffc86f672544e20cca8357cc3678184d44975885a81727da10992a1', 0x11e000)
    if identity == STOCK_PEER_SCHEDULE_ELF:
        return ServiceRelease(STOCK_PEER_SCHEDULE_LAYOUT, STOCK_PEER_SCHEDULE_SIGNED, 1169968,
            '964a54383ffc86f672544e20cca8357cc3678184d44975885a81727da10992a1',
            'a8bf3a1a946c2e66785c500772327b68f2f386099ee73193830a105b12d1dbdd', 0x11e000)
    if identity == LOCAL_UPDATE_ELF:
        return ServiceRelease(LOCAL_UPDATE_LAYOUT, LOCAL_UPDATE_SIGNED, 1170128,
            '198cc9aef37c17a3a52b7f75786f5ad6f160ef33d86e0858a58e27f7364e64b0',
            '41ac3823bfb21099cc136aff8535593e33bcf93b78d8972a4c663a61a54bd078', 0x11e000)
    if identity == MEMBER_AUTH_ELF:
        return MEMBER_AUTH_RELEASE
    if identity == MEMBER_QUEUE_ELF:
        return MEMBER_QUEUE_RELEASE
    if identity == MEMBER_HISTORY_ELF:
        return MEMBER_HISTORY_RELEASE
    if identity == MEMBER_CLOCK_ELF:
        return MEMBER_CLOCK_RELEASE
    if identity == GROUP_INSTALL_ELF:
        return GROUP_INSTALL_RELEASE
    if identity == HOST_CANCEL_ELF:
        return HOST_CANCEL_RELEASE
    if identity == HOST_DISPATCH_ELF:
        return HOST_DISPATCH_RELEASE
    if identity == HOST_LEAD_ELF:
        return HOST_LEAD_RELEASE
    if identity == HOST_HANDOFF_ELF:
        return HOST_HANDOFF_RELEASE
    if identity == HOST_START_ELF:
        return HOST_START_RELEASE
    if identity == HOST_FAULT_ELF:
        return HOST_FAULT_RELEASE
    if identity == HOST_TAIL_ELF:
        return HOST_TAIL_RELEASE
    if identity == HOST_CLOCK_ELF:
        return HOST_CLOCK_RELEASE
    if identity == HOST_FLOW_ELF:
        return HOST_FLOW_RELEASE
    if identity == HOST_DOWN_ELF:
        return HOST_DOWN_RELEASE
    if identity == HOST_ICB_ELF:
        return HOST_ICB_RELEASE
    if identity == HOST_MEDIA_ELF:
        return HOST_MEDIA_RELEASE
    if identity == HOST_GUARD_ELF:
        return HOST_GUARD_RELEASE
    if identity == HOST_PATH_ELF:
        return ServiceRelease(HOST_PATH_LAYOUT, HOST_PATH_SIGNED, 1173008,
            'd67711501be0ab215b6d483ef63e1d95621e9764994918d687b676393ad1f4eb',
            'c3ae314b7349903f3c7611cd878342ce6a382c18c808ab3fd1fcf46f4270247e', 0x11f000)
    if identity == STOCK_PEER_GFSK_2M_ELF:
        return ServiceRelease(STOCK_PEER_SCHEDULE_LAYOUT, STOCK_PEER_GFSK_2M_SIGNED, 1169968,
            'a8bf3a1a946c2e66785c500772327b68f2f386099ee73193830a105b12d1dbdd',
            '2636dce76a86948164dd39e176d84782dcb0350b9fc03d61cf841af7e4f56cc1', 0x11e000)
    raise ValueError('unrecognized services ELF layout')


def service_install(proof, elf):
    r = service_release(elf)
    before = (proof/'before.bin').read_bytes()
    after = (proof/'after.bin').read_bytes()
    predecessor = hashlib.sha256(before).hexdigest()
    if r.signed == STOCK_PEER_GFSK_2M_SIGNED and predecessor == (
            '41ac3823bfb21099cc136aff8535593e33bcf93b78d8972a4c663a61a54bd078'):
        r = ServiceRelease(r.layout, r.signed, r.signed_size, predecessor,
                           'a3bfb1056171eddee3a6949ef1f7bb7a8ba11a376066f1458fbce6d65beb7a7a', r.span)
    if r.signed == NATIVE_INCOMING_PAIR_OWNER_SIGNED and predecessor == (
            '2636dce76a86948164dd39e176d84782dcb0350b9fc03d61cf841af7e4f56cc1'):
        r = ServiceRelease(r.layout, r.signed, r.signed_size, predecessor,
                           'd603ad1c0711bfa928b72b8a572ed5a88dd775df3ee2a79b104ef8a4a5d616fb', r.span)
    if (len(before) != r.span or len(after) != len(before)
            or predecessor != r.predecessor or hashlib.sha256(after).hexdigest() != r.full
            or hashlib.sha256(after[:r.signed_size]).hexdigest() != r.signed
            or before[r.signed_size:] != after[r.signed_size:]):
        raise ValueError('signed services application, predecessor or preserved tail differs')
    if r.signed in HOST_TAIL_IMAGES:
        previous_span = (HOST_CANCEL_RELEASE.span if r.layout in (GROUP_INSTALL_LAYOUT, *MEMBER_LAYOUTS) else
                         HOST_FAULT_RELEASE.span if r.layout in (HOST_START_LAYOUT, HOST_HANDOFF_LAYOUT, *LEAD_LAYOUTS)
                         else HOST_CLOCK_RELEASE.span)
        extra = r.span - previous_span
        if extra != 4096:
            raise ValueError('expected exactly one media extension sector')
    else:
        extra = r.span - HOST_GUARD_RELEASE.span if r.signed in HOST_MEDIA_IMAGES else 4096
    if r.layout in HOST_PATH_LAYOUTS and (proof/'before-extension.bin').read_bytes()!=before[-extra:]:
        raise ValueError('Host path extension must match the verified full preimage')
    if r.signed in HOST_TAIL_IMAGES:
        with (proof/'events.jsonl').open() as events:
            first = json.loads(events.readline())
        if first != dict(stage='preimage-confirmed', sha256=r.predecessor,
                         extension_offset=0x2d000 + previous_span, extension_bytes=extra,
                         extension_sha256=hashlib.sha256(before[-extra:]).hexdigest()):
            raise ValueError('credit tail requires a matching first extension receipt')
    if r.layout in CAPABILITY_LAYOUTS or r.layout == LOCAL_FEATURES_LAYOUT:
        verify_loader_receipt(proof, before, after, r.span)
        return r
    events = [json.loads(row) for row in (proof/'events.jsonl').read_text().splitlines()]
    if (len(events) < 2 or events[-2].get('stage') != 'loader-completed' or events[-2].get('result') != 0x5a
            or events[-1].get('stage') != 'readback-confirmed' or events[-1].get('bytes') != len(after)
            or events[-1].get('sha256') != r.full):
        raise ValueError('incomplete signed loader operation or B4 readback')
    return r


def normal_boot(directory, proof=None, release=None):
    receipt = json.loads((directory/'result.json').read_text())
    tx = (directory/'tx.bin').read_bytes()
    rx = (directory/'rx.uart').read_bytes()
    expected = classify(rx)
    if tx != RESET or not expected['reset_acknowledged'] or receipt.get('rx_sha256') != hashlib.sha256(rx).hexdigest():
        raise ValueError('missing matching normal signed-loader reset receipt')
    if proof is not None:
        if (receipt.get('command') != 'SEBOOT_RESET' or not receipt.get('reset_issued')
                or receipt.get('expected_sha256') != (release.full if release else SERVICE_FULL)
                or Path(receipt.get('receipt', '')).resolve() != proof.resolve()
                or (receipt.get('offset'), receipt.get('bytes')) != (0x2d000, release.span if release else 0x118000)
                or any(receipt.get(k) != v for k, v in expected.items())):
            raise ValueError('normal boot does not belong to this loader installation')
        if (release and (release.layout in CAPABILITY_LAYOUTS or release.layout == LOCAL_FEATURES_LAYOUT) and
                not receipt.get('same_session_install_readback')):
            raise ValueError('capability client requires the final B4 and reset from the same installation')
    else:
        ack, _ = first_ack(rx, 0)
        if receipt.get('command_hex') != tx.hex() or receipt.get('reset_ack') != ack:
            raise ValueError('invalid archived normal-boot receipt')
    return hashlib.sha256(rx).hexdigest()


def installed(proof_path):
    receipt = json.loads((proof_path / 'result.json').read_text())
    if (receipt['sha256'] != FULL or receipt['length'] != 0x118000
            or any(receipt.get(k) is not True for k in ('matches_expected', 'signed_acpu_body_and_header_match',
                                                        'sector_tail_matches_original', 'loop_resumed_after_each_read'))):
        raise ValueError('Hi3372 native-connect signed application requires its independent XIP proof')
    raw = b''.join((proof_path / f'acpu-{offset:06x}.bin').read_bytes() for offset in range(0, 0x118000, 65536))
    if hashlib.sha256(raw).hexdigest() != FULL or hashlib.sha256(raw[:1142976]).hexdigest() != SIGNED:
        raise ValueError('independent Hi3372 readback identity differs')


def accept_marker(marker, armed, seen):
    when = marker['receipt_monotonic_ns']
    if (marker['serial'] != '23121309' or marker['text'] != '[ACore] sle start announce in, adv_id:1'
            or not armed <= when <= seen or seen - when > 500_000_000):
        raise ValueError('expected a fresh 309 announcement request from this armed window')


def service_deployment(trial, proof, boot_check, signed=SERVICE_SIGNED):
    deployment = proof.parent
    if proof.name != 'flash3372' or deployment.parent != ARTIFACTS:
        raise ValueError('expected original service deployment flash3372 directory')
    if trial.name in (AC1_TRIAL, PARENT_IV_TRIAL):
        if (trial != ARTIFACTS/trial.name or trial.resolve() != trial or boot_check
                or signed != MEMBER_AUTH_SIGNED or deployment != ARTIFACTS/MEMBER_AUTH_TRIAL
                or proof.resolve() != proof):
            raise ValueError('AC1 requires the unchanged MEMBER_AUTH G deployment')
        MEMBER_WINDOWS[trial.name].verify(json.loads((trial/'plan.json').read_bytes()))
    elif trial.name == TX_RETIRE_TRIAL:
        if (trial != ARTIFACTS/TX_RETIRE_TRIAL or trial.resolve() != trial or boot_check
                or signed != MEMBER_CLOCK_SIGNED or deployment != ARTIFACTS/MEMBER_CLOCK_TRIAL):
            raise ValueError('TX_RETIRE requires the original MEMBER_CLOCK deployment')
        check_tx_retire_plan(json.loads((trial/'plan.json').read_bytes()))
    elif signed in (MEMBER_QUEUE_SIGNED, MEMBER_AUTH_SIGNED) or trial.name in (MEMBER_QUEUE_TRIAL, MEMBER_AUTH_TRIAL):
        expected = MEMBER_AUTH_TRIAL if signed == MEMBER_AUTH_SIGNED else MEMBER_QUEUE_TRIAL
        window = MEMBER_WINDOWS[expected]
        if (trial != ARTIFACTS/expected or trial.resolve() != trial
                or deployment != trial or proof.is_symlink() or signed != window.signed):
            raise ValueError('member queue requires its own G deployment')
        window.verify(json.loads((trial/'plan.json').read_bytes()))
    elif signed == MEMBER_HISTORY_SIGNED or trial.name == MEMBER_HISTORY_TRIAL:
        if (trial != ARTIFACTS/MEMBER_HISTORY_TRIAL or trial.resolve() != trial
                or deployment != trial or proof.is_symlink() or signed != MEMBER_HISTORY_SIGNED):
            raise ValueError('member history requires its own G deployment')
        check_member_history_plan(json.loads((trial/'plan.json').read_bytes()))
    elif signed == MEMBER_CLOCK_SIGNED or trial.name == MEMBER_CLOCK_TRIAL:
        if (deployment != trial or trial.name != MEMBER_CLOCK_TRIAL or signed != MEMBER_CLOCK_SIGNED):
            raise ValueError('member clock requires its own G deployment')
        check_member_clock_plan(json.loads((trial/'plan.json').read_bytes()))
    if signed == GROUP_INSTALL_SIGNED:
        if trial.parent == ARTIFACTS and trial.name in LINK_WINDOWS and not boot_check:
            validate = check_iv_last_plan if trial.name == IV_LAST_TRIAL else check_link_plan
            validate(json.loads((trial/'plan.json').read_bytes()))
            if deployment != ARTIFACTS/GROUP_INSTALL_TRIAL:
                raise ValueError('checked follower needs the original G deployment')
        elif deployment != trial or trial.name != GROUP_INSTALL_TRIAL:
            raise ValueError('G installation check requires a dedicated deployment')
    if signed == HOST_CANCEL_SIGNED and (deployment != trial or trial.name != HOST_CANCEL_TRIAL):
        raise ValueError('Host cancellation requires its own frozen deployment')
    if deployment != trial:
        plan = json.loads((trial/'plan.json').read_text())
        if (boot_check or plan.get('hi3372_trial') != deployment.name
                or plan.get('signed') != signed):
            raise ValueError('existing Hi3372 deployment must match this frozen trial')
    return deployment


def collect(fd, raw, wait):
    if select.select([fd], [], [], max(0, wait))[0]:
        data = os.read(fd, 4096)
        if not data or len(raw) + len(data) > 65536:
            raise ValueError('UART closed or receive capture full')
        raw.extend(data)


LIVE_MAP_LATE_NS = 150_000_000
LIVE_MAP_BOOT_NS = 17_000_000_000


def live_map_target(marks, state):
    """The live UART observer timestamps complete lines on this host's real-time clock."""
    connected, configured = marks['connected'], marks['configured']
    if (any(type(mark[key]) is not int for mark in (connected, configured)
            for key in ('host_unix_ns', 'uart_offset'))
            or not state['live_map_window_unix_ns'] <= connected['host_unix_ns'] <= configured['host_unix_ns']
            or not state['marker']['uart_offset'] < connected['uart_offset'] < configured['uart_offset']):
        raise ValueError('stale or out-of-order live map boundary')
    return dict(configured_unix_ns=configured['host_unix_ns'], configured_uart_offset=configured['uart_offset'],
                target_unix_ns=configured['host_unix_ns'] + state['live_map_delay_ms'] * 1_000_000)


def poll_live_map(out, state, proc):
    """Signal once, or keep the first missed-window reason and continue collecting retirement."""
    if 'live_map_trigger' in state:
        return
    peer = out.parent / 'observe'
    path = peer / 'label-status-boundaries.json'
    try:
        marks = json.loads(path.read_bytes()) if path.exists() else {}
        if not isinstance(marks, dict):
            raise ValueError('invalid live labels')
        if ('disconnected' in marks or (peer/'label-status-parent-retired.json').exists()
                or (peer/'result.json').exists()):
            result = dict(status='retired')
        elif time.monotonic_ns() - state['pmu_launch_ns'] >= LIVE_MAP_BOOT_NS:
            result = dict(status='timeout')
        elif proc.poll() is not None:
            result = dict(status='boot_ended')
        elif 'configured' not in marks:
            return
        else:
            result = live_map_target(marks, state)
            now = time.time_ns()
            error = now - result['target_unix_ns']
            if error < 0:
                return
            result.update(error_ns=error)
            if error > LIVE_MAP_LATE_NS:
                result.update(status='late', checked_unix_ns=now)
            else:
                # File existence is the only handshake. Bracket publication instead of
                # treating this host timestamp as an observed Controller sample.
                (out/'live-map-go').touch(mode=0o600, exist_ok=False)
                result.update(status='issued', signal_unix_ns=now, publish_end_unix_ns=time.time_ns())
    except (OSError, KeyError, TypeError, ValueError) as exc:
        result = dict(status='invalid', reason=str(exc))
    state['live_map_trigger'] = result


def live_map_features(window):
    """Only B2_MAP uses the late TX_PD trigger. RX_LEAD samples during the lead."""
    tx_pd = window in TX_PD_WINDOWS
    fields = dict(live_map_delay_ms=400 if window in (TX_PD_TRIAL, TX_WIRE_TRIAL, *LEAD_IMAGES) else 850)
    if window in B2_MAP_WINDOWS:
        fields.update(vendor_b2_map_version=1, rx_bracket_version=1)
    if window in (TX_DISPATCH_TRIAL, *HISTORY_WINDOWS):
        fields.update(tx_dispatch_version=1)
    if window == INSTALL_CHECK_TRIAL:
        fields.update(vendor_install_check_version=1)
    if window in HISTORY_WINDOWS:
        fields.update(rx_history_version=1)
    if window in LEAD_IMAGES:
        fields.update(rx_lead_version=1, rx_lead_us=400000, loss_tail_version=1)
    if window in (MAP_INGRESS_TRIAL, MEMBER_RX_TRIAL) or tx_pd:
        fields.update(vendor_map_ingress_version=1, live_map_ap0_only=True)
    if window == MEMBER_RX_TRIAL or tx_pd:
        fields.update(member_rx_version=1)
    if tx_pd:
        fields.update(vendor_tx_pd_version=1)
    return fields


def check_live_map_receipt(trial, receipt):
    """Validate boot and trigger provenance independently of the map sample's validity."""
    out = trial/'observed-3372'
    peer = trial/'observe'
    expected = dict(live_map_features(trial.name), live_map_version=1, diagnostic_only=True,
                    performance_eligible=False, media_txpd_trace=False, boot_exit=0, snapshot_exit=0,
                    readback309_sha256=sed_readback_id(trial),
                    vendor_install_boot_sha256=hashlib.sha256((out/'normal-restart.log').read_bytes()).hexdigest())
    if any(k in receipt and k not in expected for k in
           ('member_rx_version', 'vendor_map_ingress_version', 'live_map_ap0_only', 'vendor_tx_pd_version',
            'vendor_b2_map_version', 'rx_bracket_version', 'rx_lead_version', 'rx_lead_us',
            'loss_tail_version', 'tx_dispatch_version', 'rx_history_version', 'vendor_install_check_version')):
        raise ValueError('crossed live map observation')
    event = receipt.get('live_map_trigger')
    if (any(type(receipt.get(k)) is not type(v) or receipt[k] != v for k, v in expected.items())
            or not isinstance(event, dict) or type(receipt.get('live_map_window_unix_ns')) is not int
            or receipt.get('marker') != json.loads((peer/'announce-request.json').read_bytes())):
        raise ValueError('wrong live map boot or trigger identity')
    signal = out/'live-map-go'
    if event.get('status') != 'issued':
        if signal.exists() or event.get('status') not in ('retired', 'timeout', 'boot_ended', 'late', 'invalid'):
            raise ValueError('unexpected live map signal')
        return
    marks = json.loads((peer/'label-status-boundaries.json').read_bytes())
    target = live_map_target(marks, receipt)
    raw = (peer/'23121309.uart.bin').read_bytes()
    offsets = label_status_boundaries(raw, receipt['marker']['uart_offset'])
    if (signal.is_symlink() or signal.read_bytes() or
            any(event.get(k) != v for k, v in target.items()) or
            any(type(event.get(k)) is not int for k in ('signal_unix_ns', 'publish_end_unix_ns', 'error_ns')) or
            event['error_ns'] != event['signal_unix_ns'] - target['target_unix_ns'] or
            not 0 <= event['error_ns'] <= LIVE_MAP_LATE_NS or
            event['signal_unix_ns'] > event['publish_end_unix_ns'] or
            offsets != {k: v['uart_offset'] for k,v in marks.items()} or
            ('disconnected' in marks and marks['disconnected']['host_unix_ns'] <= event['signal_unix_ns'])):
        raise ValueError('unbound live map signal or late decision')


def debug_environment(out, stage, layout='connect', *, bcpu_status_window=False, live_map_boot=False):
    env = os.environ.copy()
    env.pop('PEER_LIVE_MAP', None)
    env.pop('PEER_RETIRED_CLOCK', None)
    if stage == 'retired-clock':
        if layout != GROUP_INSTALL_LAYOUT or bcpu_status_window or live_map_boot:
            raise ValueError('clock witness requires an idle GROUP_INSTALL endpoint')
        stage = 'retired'
        env['PEER_RETIRED_CLOCK'] = '1'
    if live_map_boot:
        window = out.parent.name
        if (window not in LIVE_MAP_PAIRS or out.resolve() != ARTIFACTS / window / 'observed-3372' or stage != 'boot'
                or layout != live_map_release(window).layout or bcpu_status_window or (out/'live-map-go').exists()):
            raise ValueError('live map signal requires the pinned isolated boot')
        env['PEER_LIVE_MAP'] = LIVE_MAP_WINDOWS[window][2]
    sed_window = out.parent.parent == ARTIFACTS and out.parent.name in SED_PREFLIGHT
    return {**env, 'READOUT': str(out), 'PEER_STAGE': stage,
            'PEER_LAYOUT': layout,
            'PEER_SED_READBACK': (sed_readback_id(out.parent)
                                  if sed_window else ''),
            'PEER_SED_WINDOW': out.parent.name if sed_window else '',
            'PEER_SIGNED_SHA256': {HOST_DOWN_LAYOUT: HOST_DOWN_SIGNED,
                                   HOST_FLOW_LAYOUT: HOST_FLOW_SIGNED,
                                   HOST_CLOCK_LAYOUT: HOST_CLOCK_SIGNED,
                                   HOST_TAIL_LAYOUT: HOST_TAIL_SIGNED,
                                   HOST_FAULT_LAYOUT: HOST_FAULT_SIGNED,
                                   HOST_HANDOFF_LAYOUT: HOST_HANDOFF_SIGNED,
                                   HOST_LEAD_LAYOUT: HOST_LEAD_SIGNED,
                                   HOST_DISPATCH_LAYOUT: HOST_DISPATCH_SIGNED,
                                   HOST_CANCEL_LAYOUT: HOST_CANCEL_SIGNED,
                                   GROUP_INSTALL_LAYOUT: GROUP_INSTALL_SIGNED,
                                   MEMBER_CLOCK_LAYOUT: MEMBER_CLOCK_SIGNED,
                                   MEMBER_HISTORY_LAYOUT: MEMBER_HISTORY_SIGNED,
                                   MEMBER_QUEUE_LAYOUT: MEMBER_QUEUE_SIGNED,
                                   MEMBER_AUTH_LAYOUT: MEMBER_AUTH_SIGNED,
                                   HOST_START_LAYOUT: HOST_START_SIGNED}.get(layout, ''),
            'PEER_BCPU_STATUS_WINDOW': str(int(bcpu_status_window))}


def check_live_tcl(out):
    """Evaluate the actual boot policy with no OpenOCD, probe or port. Stop at init."""
    members = {key: (MEDIA_PROFILES[w.signed][0].layout, w.flags) for key, w in MEMBER_WINDOWS.items()}
    ordinary = {**members,
                HOST_CANCEL_TRIAL: (HOST_CANCEL_LAYOUT,'host-cancel-1'),
                **dict.fromkeys(LINK_WINDOWS,(GROUP_INSTALL_LAYOUT,'group-install-1')),
                GROUP_INSTALL_TRIAL: (GROUP_INSTALL_LAYOUT,'group-install-1')}
    if out.parent.name in ordinary:
        layout, tag = ordinary[out.parent.name]
        env = debug_environment(out, 'boot', layout)
        if out.resolve() != ARTIFACTS/out.parent.name/'observed-3372':
            raise ValueError('unexpected G observation directory')
        return _check_boot_prefix(out, env, tag, """proc init {} {
    if {$::live_map || $::sed_stage || $::env(PEER_STAGE) ne "boot"} {error "unexpected live stop"}
    puts %s
    exit 42
}""" % tag)
    env = debug_environment(out, 'boot', live_map_release(out.parent.name).layout, live_map_boot=True)
    mode = env['PEER_LIVE_MAP']
    expected = ' '.join([mode, *(str(int(int(mode) >= n)) for n in (2, 3, 4))])
    return _check_boot_prefix(out, env, expected, """proc init {} {
    if {$::rx_history != [expr {$::env(PEER_LIVE_MAP) eq "8"}] ||
        $::rx_bracket != [expr {$::env(PEER_LIVE_MAP) >= 5}]} {error "incorrect AP0 member scope"}
    puts "$::env(PEER_LIVE_MAP) $::live_map_only $::member_rx $::tx_pd"
    exit 42
}""")


def _check_boot_prefix(out, env, expected, init):
    probe = "proc echo {s} {}\n" + init + """
if {[catch {source observe_3372.tcl} err]} {puts stderr $err; exit 1}
exit 2
"""
    result = subprocess.run(['tclsh'], cwd=TCL.parent, input=probe, env=env, text=True,
                            capture_output=True, timeout=5)
    if result.returncode != 42 or result.stdout.strip() != expected or result.stderr:
        raise ValueError('FangGe pre-init Tcl policy rejected window: ' + result.stderr.strip()[:256])
    return dict(window=out.parent.name, flags=expected, tcl_sha256=hashlib.sha256(TCL.read_bytes()).hexdigest(),
                signed=env['PEER_SIGNED_SHA256'], stage='before-init')


def probe_command(log, script):
    return [str(BIN / 'openocd'), '-l', str(log), '-f', str(BIN / 'cmsis-dap.cfg'), '-c',
            f'adapter serial {PROBE}; set HI3372_MCPU_DEBUG 1', '-f', str(SDK / 'opensource/openocd/tcl/target/hi3372.cfg'),
            '-c', 'gdb_port disabled; tcl_port disabled; telnet_port disabled; reset_config none', '-f', str(script)]


def run_debug(out, stage, layout='connect', *, bcpu_status_window=False, live_map_boot=False):
    env = debug_environment(out, stage, layout, bcpu_status_window=bcpu_status_window, live_map_boot=live_map_boot)
    log = out / {'boot': 'normal-restart.log', 'offset-boot-trace': 'offset-boot-trace.log',
                 'schedule-boot-trace': 'schedule-boot-trace.log',
                 'schedule-parent-boot-trace': 'schedule-parent-boot-trace.log',
                 'peer-phase-boot-trace': 'peer-phase-boot-trace.log',
                 'crc-init-boot-trace': 'crc-init-boot-trace.log',
                 'media-txpd-boot-trace': 'media-txpd-boot-trace.log',
                 SED_TRACE: SED_TRACE+'.log',
                 'first-iob-event-boot-trace': 'first-iob-event-boot-trace.log',
                 'vendor-b0-t-boot-trace': 'vendor-b0-t-boot-trace.log',
                 'member-ready-boot-trace': 'member-ready-boot-trace.log',
                 'label-gate-boot-trace': 'label-gate-boot-trace.log',
                 'label-status-boot-trace': 'label-status-boot-trace.log',
                 'label-status-window-boot-trace': 'label-status-window-boot-trace.log',
                 'label-validator-window-boot-trace': 'label-validator-window-boot-trace.log',
                 'label-origin-window-boot-trace': 'label-origin-window-boot-trace.log',
                 'b4-tx-boot-trace': 'b4-tx-boot-trace.log',
                 'retired': 'records.log', 'retired-clock': 'records.log', 'offset-ipc': 'records.log'}[stage]
    args = probe_command(log, TCL)
    return subprocess.Popen(args, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def capability_record(data):
    if data == bytes(96):
        return dict(initialized=False, phase_name='not_started')
    return dict(initialized=True, **decode_capabilities(data))


def source_record(data):
    layout = struct.Struct('<20I4H4B')
    if data == bytes(layout.size):
        return dict(initialized=False)
    fields = ('magic version size phase register_rc callbacks_rc add_rc name_rc instance_rc start_rc start_status '
              'remove_rc start_events generation connection active reads instance_reads invalid wait_expired '
              'service name instance last_read server media removed reserved').split()
    record = dict(zip(fields, layout.unpack(data), strict=True))
    if (record['magic'], record['version'], record['size']) != (0x53524350, 1, layout.size):
        raise ValueError('wrong signed Hi3372 source identity record')
    return dict(initialized=True, **record)


def sink_configuration_record(data):
    layout = struct.Struct('<8I3H2B42s2x')
    if data == bytes(layout.size):
        return dict(initialized=False)
    fields = ('magic version size generation connection phase call_rc invalid method access_point '
              'response_length ap media response').split()
    result = dict(zip(fields, layout.unpack(data), strict=True))
    if (result['magic'], result['version'], result['size']) != (0x534b4350, 1, layout.size) or result['response_length'] > 42:
        raise ValueError('wrong signed Hi3372 sink configuration record')
    result['response'] = result['response'][:result['response_length']].hex()
    return dict(initialized=True, **result)


def native_parent_record(data):
    layout = struct.Struct('<8I5H2B')
    if data == bytes(layout.size):
        return dict(initialized=False)
    fields = ('magic version size generation set_rc role_rc connection role min_interval max_interval '
              'supervision scan_interval scan_window gt_negotiate initiate_phys').split()
    result = dict(zip(fields, layout.unpack(data), strict=True))
    if (result['magic'], result['version'], result['size']) != (0x50434d50, 1, layout.size):
        raise ValueError('wrong signed Hi3372 native parent record')
    return dict(initialized=True, **result)


def native_group_record(data):
    layout = struct.Struct('<17I')
    if len(data) != layout.size:
        raise ValueError('incomplete Hi3372 native group record')
    if data == bytes(layout.size):
        return dict(initialized=False)
    fields = ('magic version size generation connection phase init_rc deinit_rc creates removes wrong host_new '
              'host_gone set group host_set host_member').split()
    result = dict(zip(fields, layout.unpack(data), strict=True))
    if (result['magic'], result['version'], result['size']) != (0x47504350, 1, layout.size):
        raise ValueError('wrong signed Hi3372 native group record')
    return dict(initialized=True, **result)


def native_command_sample(data):
    events, reason, length, present, body = struct.unpack('<IIII12s', data)
    if present not in (0, 1):
        raise ValueError('invalid native Controller result presence')
    return dict(events=events, reason=reason, length=length,
                prefix=body[:min(length, len(body))].hex() if present else None,
                truncated=bool(present and length > len(body)))


def native_acb_offset_record(data):
    layout=struct.Struct('<12I28s28s11sx')
    if len(data)!=layout.size:
        raise ValueError('invalid ACB offset receipt size')
    if not any(data):
        return dict(initialized=False)
    keys='magic version size raw api_rc queued sends returns send_rc polls ready conflicts ingress retirement wire'.split()
    result=dict(zip(keys,layout.unpack(data),strict=True))
    if (result['magic'],result['version'],result['size'],result['raw'])!=(0x314f4241,1,layout.size,40):
        raise ValueError('invalid ACB offset receipt header')
    if result['ready'] not in (0,1) or result['polls']>50:
        raise ValueError('invalid ACB offset scan gate state')
    for key in ('ingress','retirement'):
        result[key]=native_command_sample(result[key])
    result['wire']=result['wire'].hex()
    received=result['ingress']
    retired=result['retirement']
    body=bytes.fromhex(received['prefix'] or '')
    proof=(result['api_rc']==result['send_rc']==result['conflicts']==0 and
           result['queued']==result['sends']==result['returns']==1 and
           result['wire']=='a10bfc0600050128000000' and
           received['events']==retired['events']==1 and received['reason']==2 and retired['reason']==0 and
           not received['truncated'] and len(body)==received['length']==retired['length']>=4 and
           received['prefix']==retired['prefix'] and body[:2]==b'\x0b\xfc' and body[3]==0)
    if result['ready'] and not proof:
        raise ValueError('ACB offset discovery gate opened without a complete result')
    return dict(initialized=True, confirmed=bool(proof and result['ready']), **result)


def stock_offset_timeout_retired(record):
    return (record.get('initialized') and not record['confirmed'] and not record['ready'] and
            record['api_rc']==record['send_rc']==record['conflicts']==0 and
            record['queued']==record['sends']==record['returns']==1 and
            record['wire']=='a10bfc0600050128000000' and not record['ingress']['events'] and
            record['retirement']==dict(events=1, reason=0x102, length=6,
                                       prefix='0d000bfc0000', truncated=False))


def native_peer_schedule_command(data, opcode, expected_body):
    layout = struct.Struct('<10I28s28s16s')
    if not any(data):
        return dict(started=False, confirmed=False)
    keys = 'opcode started api_rc queued sends returns send_rc retired success conflicts ingress retirement wire'.split()
    row = dict(zip(keys, layout.unpack(data), strict=True))
    if (row['opcode']!=opcode or row['started']!=1 or row['success'] not in (0,1) or
            row['retired'] not in (0,1) or row['queued'] not in (0,1)):
        raise ValueError('invalid peer schedule command header')
    for name in ('ingress','retirement'):
        row[name] = native_command_sample(row[name])
    raw, retired = row['ingress'], row['retirement']
    body = bytes.fromhex(raw['prefix'] or '')
    header = struct.pack('<BHH', 0xa1, opcode, len(expected_body))
    proof = (row['api_rc']==row['send_rc']==row['conflicts']==0 and
             row['queued']==row['sends']==row['returns']==row['retired']==1 and
             row['wire']==header+expected_body+b'\0' and raw['events']==retired['events']==1 and
             raw['reason']==2 and retired['reason']==0 and raw['prefix']==retired['prefix'] and
             not raw['truncated'] and not retired['truncated'] and
             len(body)==raw['length']==retired['length']>=4 and int.from_bytes(body[:2],'little')==opcode and not body[3])
    if row['success'] and not proof:
        raise ValueError('peer schedule success lacks its own native completion and retirement')
    row['wire'] = row['wire'].hex()
    return dict(confirmed=bool(row['success'] and proof), **row)


def native_peer_schedule_record(data):
    if len(data)!=256:
        raise ValueError('invalid peer schedule receipt size')
    if not any(data):
        return dict(initialized=False)
    magic, version, size, generation, blocked, body, reserved = struct.unpack_from('<5I10s2s',data)
    if ((magic,version,size)!=(0x31534350,1,len(data)) or not generation or blocked not in (0,1) or
            body[6:]!=b'\x01\0\x08\0' or any(reserved)):
        raise ValueError('invalid peer schedule receipt')
    set_command = native_peer_schedule_command(data[32:144],0xfc20,body)
    clear_command = native_peer_schedule_command(data[144:],0xfc22,body)
    if not set_command['started'] or clear_command['started'] and not set_command['retired']:
        raise ValueError('unexpected peer schedule registration/clear order')
    return dict(initialized=True, generation=generation, address=body[:6].hex(), group=8,
                cleanup_blocked=bool(blocked), set=set_command, clear=clear_command)


def native_controller_record(data):
    layouts = {108: (1, struct.Struct('<21I23sB')), 136: (2, struct.Struct('<21I23sBI22s2x')),
               192: (3, struct.Struct('<21I23sBI22s2x28s28s')),
               336: (4, struct.Struct('<21I23sBI22s2x28s28s44s44s28s28s')),
               396: (5, struct.Struct('<21I36sB3xI36s28s28s60s60s28s28s')),
               392: (6, struct.Struct('<21I35sBI35sx28s28s60s60s28s28s'))}
    if len(data) not in layouts:
        raise ValueError('invalid native Controller snapshot size')
    version, layout = layouts[len(data)]
    if data == bytes(layout.size):
        return dict(initialized=False)
    fields = ('magic version size generation connection role_rc role register_rc set_rc remove_rc '
              'set_done set_status remove_done remove_status count member group_handle member_handle '
              'set_len remove_len conflict set_wire remove_set').split()
    if version >= 2:
        fields.extend(('sent_len', 'sent_wire'))
    if version >= 3:
        fields.extend(('set_result', 'remove_result'))
    if version >= 4:
        fields.extend(('set_transport', 'remove_transport', 'set_ingress', 'remove_ingress'))
    result = dict(zip(fields, layout.unpack(data), strict=True))
    if (result['magic'], result['version'], result['size']) != (0x44474350, version, layout.size):
        raise ValueError('invalid native Controller snapshot header')
    result['set_wire'] = result['set_wire'].hex()
    if version >= 2:
        result['sent_wire'] = result['sent_wire'].hex()
    if version >= 3:
        snapshots = ('set_result', 'remove_result')
        if version >= 4:
            snapshots += ('set_ingress', 'remove_ingress')
        for name in snapshots:
            result[name] = native_command_sample(result[name])
    if version >= 4:
        for name in ('set_transport', 'remove_transport'):
            sample = result[name]
            calls, length, returns, status = struct.unpack_from('<IIII', sample)
            wire = sample[16:]
            result[name] = dict(calls=calls, length=length, returns=returns, status=status if returns else None,
                                wire=wire[:length].hex(), truncated=length>len(wire))
    return dict(initialized=True, **result)


def native_open_record(data):
    fmt = '<15I3I6s2x3I6s2x'
    if len(data) != struct.calcsize(fmt):
        raise ValueError('invalid native OPEN receipt size')
    if not any(data):
        return dict(initialized=False)
    magic, version, size, *fields = struct.unpack(fmt, data)
    if (magic, version, size) != (0x414f4350, 1, len(data)):
        raise ValueError('invalid native OPEN receipt header')
    result = dict(zip('generation client connection method source sink pending invalid opened member_up released member_retired'.split(),
                      fields[:12], strict=True))
    for i, name in enumerate(('open', 'release')):
        rc, responses, length, value = fields[12+i*4:16+i*4]
        if length not in (0, 6):
            raise ValueError('invalid native method response length')
        result[name] = dict(call_rc=rc, responses=responses, value=value[:length].hex())
    return dict(initialized=True, **result)


def native_member_record(data):
    names = 'generation connection set label handle create_rc last_state up down failed last_reason foreign host_linked host_clear'
    if len(data) != 68:
        raise ValueError('invalid native member receipt size')
    if not any(data):
        return dict(initialized=False)
    magic, version, size, *values = struct.unpack('<17I', data)
    if (magic, version, size) != (0x4d4f4350, 1, len(data)):
        raise ValueError('invalid native member receipt header')
    return dict(initialized=True, **dict(zip(names.split(), values, strict=True)))


def native_incoming_record(data):
    names = ('generation conn set label role_rc role register_rc standard native standard_handle native_handle '
             'foreign requests early_state response_issued response_rc linked cleared')
    if len(data)!=84:
        raise ValueError('invalid incoming IOB receipt size')
    if not any(data):
        return dict(initialized=False)
    magic,version,size,*values = struct.unpack('<21I',data)
    if (magic,version,size)!=(0x52584950,1,len(data)):
        raise ValueError('invalid incoming IOB receipt header')
    return dict(initialized=True, **dict(zip(names.split(),values,strict=True)))


def native_label_response_record(data):
    magic, version, size, *values = struct.unpack('<10I',data)
    if not any(data):
        return dict(initialized=False)
    if (magic,version,size)!=(0x34424f50,1,len(data)):
        raise ValueError('invalid responder label update record')
    return dict(initialized=True, **dict(zip(
        'generation conn handle submitted worker resolved queue_rc'.split(),values,strict=True)))


def native_member_hci_record(data):
    header, row = struct.Struct('<9I'), struct.Struct('<IHHBB8s2x')
    if len(data) != header.size + 24*row.size:
        raise ValueError('invalid member HCI journal size')
    if not any(data):
        return dict(initialized=False)
    magic, version, size, generation, conn, set_id, handle, used, overflow = header.unpack_from(data)
    if ((magic, version, size) != (0x484d4350, 1, len(data)) or not generation or not 0 <= used <= 24
            or (overflow and used != 24) or any(data[header.size + used*row.size:])):
        raise ValueError('invalid member HCI journal header or unused records')
    stages = ('queue', 'send', 'send_return', 'ingress', 'retire', 'member_callback', 'label_report', 'update_return')
    entries = []
    for i in range(used):
        detail, opcode, length, stage, captured, prefix = row.unpack_from(data, header.size + i*row.size)
        is_security = opcode in (0x9c28, 0x1c28)
        if (not 1 <= stage <= len(stages) or (stage>=6) != (opcode==0) or
            opcode not in (0,0x9c28,0x1c28,0xa812,0x2812,0xa80f,0xa803,0x2803,0x280f,0xa810,0x2810) or
            captured > min(length, len(prefix)) or (stage==8 and length) or (is_security and captured) or any(prefix[captured:])):
            raise ValueError('invalid member HCI journal entry')
        item = dict(stage=stages[stage-1], opcode=opcode, length=length, detail=detail,
                    prefix=prefix[:captured].hex())
        if stage==4:
            item.update(event_type=detail & 0xffff, status=detail >> 16)
        elif stage==6:
            item.update(member_state=detail & 0xff, reason=detail >> 8)
        elif stage==7:
            item.update(parameters_present=bool(detail & 1), status=detail >> 8)
        entries.append(item)
    return dict(initialized=True, generation=generation, conn=conn, set=set_id, handle=handle,
                overflow=overflow, complete=not overflow, entries=entries)


def local_features_record(data):
    fields = ('magic version size started allocated queue_returned send_calls send_returns send_rc '
              'ingress_events recorded retired retire_reason window_ended malformed command event').split()
    layout = struct.Struct('<15I5s18sx')
    if len(data) != layout.size:
        raise ValueError('incomplete local feature snapshot')
    if data == bytes(layout.size):
        return dict(confirmed=False, outcome='query_not_started')
    r = dict(zip(fields, layout.unpack(data), strict=True))
    if (r['magic'], r['version'], r['size']) != (0x464c4350, 1, layout.size) or r['recorded'] > 18:
        raise ValueError('invalid local feature snapshot')
    raw = r['event'][:r['recorded']]
    request = r['command']
    r.update(command=request.hex(), event=raw.hex(), confirmed=False)
    if not r['allocated']:
        return dict(r, outcome='command_allocation_failed')
    if (r['started'], r['queue_returned'], r['window_ended']) != (1, 1, 1):
        return dict(r, outcome='query_window_unverified')
    if ((r['send_calls'], r['send_returns'], r['send_rc']) != (1, 1, 0) or
            request != bytes.fromhex('a103040000')):
        return dict(r, outcome='native_transport_unverified')
    if not r['ingress_events']:
        return dict(r, outcome='no_native_command_complete')
    if (r['ingress_events'] != 1 or r['malformed'] or len(raw) < 8 or
            struct.unpack_from('<HHH', raw) != (2, len(raw)-4, 0x0403)):
        return dict(r, outcome='invalid_native_command_complete')
    r.update(status=raw[7], command_credits=raw[6])
    if r['retired'] != 1 or r['retire_reason']:
        return dict(r, outcome='native_command_retirement_unverified')
    if raw[7]:
        return dict(r, outcome='controller_rejected')
    if len(raw) != 18:
        return dict(r, outcome='invalid_native_command_complete')
    bitmap = raw[8:]
    return dict(r, confirmed=True, outcome='native_local_features_read', features=bitmap.hex(),
                synchronous_unicast_g=bool(bitmap[8] & 0x40), synchronous_unicast_t=bool(bitmap[8] & 0x80))


def native_incoming_label_record(raw):
    if len(raw) != 84:
        raise ValueError('unexpected incoming label record size')
    if raw == bytes(84):
        return dict(armed=False, ingress=0, reports=0)
    fields = ('magic version size generation conn role_rc role register_rc ingress ingress_length reports '
              'set type info_present report_conn label parameters_present status').split()
    r = dict(zip(fields, struct.unpack_from('<18I', raw)))
    if (r['magic'], r['version'], r['size']) != (0x4c494f50, 1, 84) or not r['generation']:
        raise ValueError('unexpected incoming label record ABI')
    if bool(r['ingress']) != (r['ingress_length'] >= 2) or r['ingress_length'] > 65535:
        raise ValueError('unexpected incoming label ingress length')
    r['ingress_prefix'] = raw[72:72+min(10, r['ingress_length'])].hex()
    r['armed'] = r['role_rc'] == 0 and r['role'] == 1 and r['register_rc'] == 0
    return r


def records_for(layout):
    if layout == LOCAL_FEATURES_LAYOUT:
        return [('local-features', local_features_record)]
    records = [('discovery', decode_discovery), ('connection', decode_connection)]
    if layout in ('services', *CAPABILITY_LAYOUTS):
        records.append(('services', decode_services))
    if layout in CAPABILITY_LAYOUTS:
        records.extend([('capabilities', capability_record), ('peer-cache', None)])
    if layout in CONFIGURATION_LAYOUTS:
        records.append(('configuration',decode_configuration))
    if layout in SOURCE_LAYOUTS:
        records.append(('source-identity', source_record))
    if layout in DUPLEX_LAYOUTS:
        records.append(('sink-configuration', sink_configuration_record))
    if layout in ('native-parent', 'native-group', *NATIVE_INCOMING_LAYOUTS, *CONTROLLER_LAYOUTS):
        records.append(('native-parent', native_parent_record))
    if layout in ('native-group', *CONTROLLER_LAYOUTS):
        records.append(('native-group', native_group_record))
    if layout in CONTROLLER_LAYOUTS:
        records.append(('native-controller', native_controller_record))
    if layout in (*NATIVE_OPEN_LAYOUTS, *NATIVE_INCOMING_LAYOUTS):
        records.extend((('native-open', native_open_record), ('native-member', native_member_record)))
    if layout in NATIVE_INCOMING_LAYOUTS:
        records.append(('native-incoming',native_incoming_record))
    if layout in NATIVE_INCOMING_LABEL_LAYOUTS:
        records.append(('native-incoming-label', native_incoming_label_record))
    if layout == NATIVE_INCOMING_RESPONSE_LAYOUT:
        records.extend((('native-label-response',native_label_response_record),
                        ('native-member-hci',native_member_hci_record)))
    if layout in NATIVE_OPEN_LAYOUTS[1:]:
        records.append(('native-member-hci', native_member_hci_record))
    if layout in STOCK_ACB_LAYOUTS:
        records.append(('acb-offset', native_acb_offset_record))
    if layout in (STOCK_PEER_SCHEDULE_LAYOUT, LOCAL_UPDATE_LAYOUT, *HOST_PATH_LAYOUTS):
        records.append(('peer-schedule', native_peer_schedule_record))
    if layout in HOST_PATH_LAYOUTS:
        records.append(('host-paths', lambda raw: host_path_record(raw, guarded=layout != HOST_PATH_LAYOUT)))
    if layout in (HOST_FAULT_LAYOUT, HOST_START_LAYOUT, HOST_HANDOFF_LAYOUT, *LEAD_LAYOUTS):
        for name, size in (('owner-paths',56), ('owner-stop',1), ('owner-cancel',1),
                           ('owner-invalid',1), ('owner-groups',4), ('owner-list',8)):
            records.append((name, lambda raw, n=size: media_snapshot(raw, n)))
    if layout in HOST_TAIL_LAYOUTS:
        records.append(('media-credit-tail',lambda raw: media_snapshot(raw,172)))
    if layout in (HOST_HANDOFF_LAYOUT, *LEAD_LAYOUTS):
        records.append(('tx-handoff',lambda raw: media_snapshot(raw,240)))
    if layout in MEMBER_LAYOUTS:
        records.append(('member-rate',lambda raw: media_snapshot(raw,72)))
        records.append(('member-samples',lambda raw: media_snapshot(raw,320)))
    if layout in (GROUP_INSTALL_LAYOUT, *MEMBER_LAYOUTS):
        records.append(('install-check',lambda raw: media_snapshot(raw,256)))
    if layout in (HOST_DISPATCH_LAYOUT, HOST_CANCEL_LAYOUT, GROUP_INSTALL_LAYOUT, *MEMBER_LAYOUTS):
        records.append(('tx-dispatch',lambda raw: media_snapshot(raw,216)))
    if layout in LEAD_LAYOUTS:
        records.append(('rx-lead',lambda raw: media_snapshot(raw,64)))
        records.append(('media-loss-tail',lambda raw: media_snapshot(raw,12)))
    if layout in HOST_FIXED_LAYOUTS:
        records.append(('media-clock',lambda raw: media_snapshot(raw,40)))
    if layout in HOST_FLOW_LAYOUTS:
        records.append(('media-completions',lambda raw: media_snapshot(raw,160)))
    if layout in (HOST_ICB_LAYOUT, HOST_DOWN_LAYOUT, *HOST_FLOW_LAYOUTS):
        records.extend((('media-boundary',lambda raw: media_snapshot(raw,544)),
                        ('first-tx-icb',lambda raw: media_snapshot(raw,400))))
    if layout in HOST_MEDIA_LAYOUTS:
        for name, size in (('control',100), ('ap-read',340), ('media-control',128),
                           ('media-methods',144 if layout in (HOST_START_LAYOUT,HOST_HANDOFF_LAYOUT,*LEAD_LAYOUTS) else 84),
                           ('local-audio',52), ('media',960), ('first-icb',24)):
            records.append((name, lambda raw, n=size: media_snapshot(raw, n)))
    if layout in HISTORY_SIZES:
        records.extend((('member-remote-features', lambda raw: media_snapshot(raw, 64)),
                        ('member-history', lambda raw, n=HISTORY_SIZES[layout]: media_snapshot(raw, n))))
    return records


def check_idle_records(folder, layout):
    """The CM owner initializes its version tag and two invalid IDs before scanning."""
    for key, _ in records_for(layout):
        if key in ('connection', 'services', 'acb-offset', 'discovery'):
            continue
        raw = (folder/(key+'.bin')).read_bytes()
        if key == 'member-history' and len(raw) != HISTORY_SIZES[layout]:
            raise ValueError('wrong first boot member-history size')
        if layout in HISTORY_SIZES and key == 'member-remote-features':
            if raw != struct.pack('<6I', 0x31464d43, 1, 64, 0, 0xffffffff, 0xffffffff) + bytes(40):
                raise ValueError('unexpected first boot CM record')
        elif not raw or any(raw):
            raise ValueError('unretired prior media or group record on first boot: '+key)


def media_snapshot(raw, size):
    if len(raw) != size:
        raise ValueError('truncated media snapshot')
    return dict(initialized=any(raw), bytes=size, sha256=hashlib.sha256(raw).hexdigest())


def read_objects(out, layout, save=False):
    hashes = {}
    for name, decode in records_for(layout):
        data = (out / (name + '.bin')).read_bytes()
        if decode:
            result = decode(data)
            if save:
                (out / (name + '.json')).write_text(json.dumps(result, indent=2) + '\n')
        elif len(data) != 1732:
            raise ValueError('incomplete capability cache snapshot')
        hashes[name + '_sha256'] = hashlib.sha256(data).hexdigest()
    return hashes


def collect_records(out, layout, *, stage='retired'):
    with run_debug(out, stage, layout) as proc:
        status = proc.wait(timeout=45)
    if stage == 'retired-clock':
        stage = 'retired'
    if status or f'PEER_STAGE_OK={stage}' not in (out/'records.log').read_text().splitlines():
        raise RuntimeError('post-window record or return to running not confirmed')
    return read_objects(out, layout, save=True)


def local_feature_image_witnesses(application, controller):
    if hashlib.sha256(controller).hexdigest() != HI3372_CONTROLLER_PIN:
        raise ValueError('unexpected signed FangGe BT image')
    for image, magic in ((application, 0x4b0f2d2d), (controller, 0x4bf01e2d)):
        witness = image[CODE_INFO]
        if len(witness) != 0x48 or struct.unpack_from('<I', witness)[0] != magic:
            raise ValueError('invalid code information in reference image')
    return {'acpu': application[CODE_INFO], 'bt': controller[CODE_INFO]}


def collect_identified_records(out, layout, proof, *, stage='retired'):
    witnesses = local_feature_image_witnesses((proof / 'after.bin').read_bytes(), BMIC_CONTROLLER.read_bytes())
    for name, expected in witnesses.items():
        (out / f'{name}-expected-code-info.bin').write_bytes(expected)
    hashes = collect_records(out, layout) if stage == 'retired' else collect_records(out, layout, stage=stage)
    for name, expected in witnesses.items():
        actual = (out / f'{name}-live-code-info.bin').read_bytes()
        if actual != expected:
            raise ValueError(f'{name} live code information differs')
        hashes[f'{name}_live_code_info_sha256'] = hashlib.sha256(actual).hexdigest()
    return hashes


def read_retired_clock(out):
    """Decode only the shared calibration record and the two local rate fields."""
    reads = []
    for index in (0, 1):
        def raw(field):
            return (out/f'clock-{field}-{index}.bin').read_bytes()
        magic, hz, complete = struct.unpack('<IIB',raw('shared'))
        local, = struct.unpack('<I', raw('local'))
        cached, = struct.unpack('<I', raw('cache'))
        reads.append(dict(magic=magic,shared_hz=hz,finished=complete,
                          local_centi_hz=local,local_getter_hz=local//100,cached_hz=cached))
    stable = reads[0] == reads[1]
    valid = stable and magic == 0xdeaddead and complete == 1 and hz > 0
    return dict(reads=reads, stable=stable, published_hz=hz if valid else None,
                during_stream_hz=None, fresh=None,
                scope='Retired RAM only. No recalibration, clock selection or attribution to a packet.')


def require_free_retired_probe():
    from rom_handshake import P2
    device = Path('/sys/bus/usb/devices/1-2.1.3.1')
    if (device/'serial').read_text().strip() != PROBE:
        raise ValueError('incorrect or missing FangGe HSLink')
    usb = Path('/dev/bus/usb') / ('%03d' % int((device/'busnum').read_text())) / (
          '%03d' % int((device/'devnum').read_text()))
    if not usb.is_char_device() or not P2.is_char_device():
        raise ValueError('probe or P2 missing')
    owners = subprocess.run(['fuser',str(usb),str(P2)],capture_output=True)
    if owners.returncode != 1 or owners.stdout.strip() or owners.stderr.strip():
        raise RuntimeError('FangGe probe or P2 in use or unavailable')


def capture_member_clock_isolation(trial, proof, out):
    """One retired-state read only. The failure cannot be reused as a normal STOP."""
    from observe_309 import receipt
    archive = next((a for a in _member_archives() if a.trial == trial),None)
    if (not archive or proof != archive.proof or proof.resolve() != proof or
            out != archive.folder or out.resolve() != out or out.exists() or out.is_symlink()):
        raise ValueError('expected the original MEMBER_CLOCK and unused isolation folder')
    member_clock_exit_evidence(trial)
    if service_install(proof, archive.elf) != archive.release:
        raise ValueError('changed MEMBER_CLOCK deployment')
    require_free_retired_probe()
    out.mkdir(mode=0o700)
    records = collect_identified_records(out, archive.release.layout, proof)
    receipt(out/'result.json', records)
    snapshot = check_member_clock_isolation(out)
    receipt(out/'isolation.json', snapshot)
    return snapshot


def capture_retired_clock(trial, proof, out):
    """One stopped-then-resumed MCPU read. No normal boot, UART, peer, or RF command."""
    prior = ARTIFACTS/GROUP_INSTALL_TRIAL
    if (trial != ARTIFACTS/IV_LAST_TRIAL or proof != prior/'flash3372' or out.parent != ARTIFACTS
            or out.exists() or out.is_symlink()):
        raise ValueError('need the sealed IV_LAST, original FangGe proof and a fresh artifact directory')
    release = service_install(proof, ARTIFACTS/'hi3372-group-install-20261213/checked/application.elf')
    if release.layout != GROUP_INSTALL_LAYOUT or release.signed != GROUP_INSTALL_SIGNED:
        raise ValueError('unexpected application for clock read')
    _removed_group_predecessor(trial,trial/'observed-3372',release.layout,40,installation=prior)
    require_free_retired_probe()
    out.mkdir(mode=0o700)
    hashes = collect_identified_records(out,release.layout,proof,stage='retired-clock')
    _removed_group_predecessor(trial,out,release.layout,40,installation=prior)
    clock = read_retired_clock(out)
    result = dict(trial=trial.name,probe=PROBE,application=release.signed,controller=HI3372_CONTROLLER_PIN,
                  witnesses=hashes,clock=clock,reset=False,flash=False,media_runs=0)
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return clock


def observe_local_features(trial, proof, elf, output=None):
    if trial.parent != ARTIFACTS or proof != trial / 'flash3372':
        raise ValueError('expected the original FangGe loader proof from this trial')
    if Path('/sys/bus/usb/devices/1-2.1.3.1/serial').read_text().strip() != PROBE:
        raise ValueError('incorrect or missing FangGe HSLink')
    release = service_install(proof, elf)
    if release.layout != LOCAL_FEATURES_LAYOUT:
        raise ValueError('expected the standalone feature query ELF')
    boot = normal_boot(trial / 'first-boot', proof, release)
    out = output or trial / 'observed-3372'
    if not out.is_relative_to(ARTIFACTS) or any(ch in str(out) for ch in '{}\\\r\n'):
        raise ValueError('expected a new snapshot directory under artifacts/ws63-audio')
    out.mkdir(mode=0o700)
    hashes = collect_identified_records(out, release.layout, proof)
    decoded = json.loads((out / 'local-features.json').read_text())
    (out / 'result.json').write_text(json.dumps(dict(signed=release.signed, normal_boot_rx_sha256=boot,
        controller_reference_signed=HI3372_CONTROLLER_PIN, live_code_info_matched=True,
        snapshot_exit=0, **hashes), indent=2)+'\n')
    return bool(decoded['confirmed'])


def wait_for_announcement(fd, prior, marker, armed, state):
    while not marker.exists():
        if time.monotonic_ns() - armed >= 150_000_000_000:
            raise TimeoutError('timed out before announcement request')
        collect(fd, prior, 0.004)
    seen = time.monotonic_ns()
    announced = json.loads(marker.read_text())
    accept_marker(announced, armed, seen)
    state.update(marker=announced, marker_seen_ns=seen, pmu_launch_ns=time.monotonic_ns())


def observe(trial, proof, service_elf=None, boot_check=False, announcer_trial=None, *, bcpu_status_window=False,
            vendor_schedule=False, vendor_b0_t=False, member_ready_trace=False, label_gate_trace=False, media_txpd=False):
    if not trial.is_relative_to(ARTIFACTS):
        raise ValueError('expected existing trial under artifacts/ws63-audio')
    if trial.name == TX_WIRE_TRIAL:
        from passive_transition import require_armed
        require_armed(trial)
    live_map = trial.name in LIVE_MAP_PAIRS
    if live_map and (trial != ARTIFACTS/trial.name or not service_elf or (trial/'observe').exists()
                     or (boot_check and (trial.name not in LEAD_IMAGES or trial.name in HISTORY_WINDOWS))
                     or any((announcer_trial, bcpu_status_window, vendor_schedule, vendor_b0_t,
                             member_ready_trace, label_gate_trace, media_txpd))):
        raise ValueError('live map requires a fresh paired observation with no other trace')
    if media_txpd and (boot_check or not service_elf or announcer_trial or vendor_b0_t or
                       member_ready_trace or label_gate_trace or bcpu_status_window or vendor_schedule):
        raise ValueError('TXPD trace requires a fresh paired trial with no other observation')
    marker = trial / 'observe/announce-request.json'
    if marker.exists():
        raise ValueError('announcement request already exists')
    if bcpu_status_window and (boot_check or not service_elf or not announcer_trial):
        raise ValueError('BCPU status window requires a frozen two-board control run')
    if vendor_schedule and (boot_check or not service_elf or bcpu_status_window):
        raise ValueError('vendor schedule trace requires the paired stock offset control')
    if vendor_b0_t and (boot_check or not service_elf or not announcer_trial or bcpu_status_window or vendor_schedule):
        raise ValueError('B0 T trace requires an isolated paired reverse control run')
    if member_ready_trace and (boot_check or not service_elf or not announcer_trial or
                               bcpu_status_window or vendor_schedule or vendor_b0_t):
        raise ValueError('member ready trace requires the exact reverse readiness pair and no other trace')
    if label_gate_trace and (boot_check or not service_elf or not announcer_trial or
                             bcpu_status_window or vendor_schedule or vendor_b0_t or member_ready_trace):
        raise ValueError('label gate trace requires the exact responder pair and no other trace')
    if Path('/sys/bus/usb/devices/1-2.1.3.1/serial').read_text().strip() != PROBE:
        raise ValueError('incorrect or missing FangGe HSLink')
    trace_parent = trace_peer_phase = trace_crc_init = trace_first_event = trace_b4_tx = False
    layout, signed = 'connect', SIGNED
    if service_elf:
        release = service_install(proof, service_elf)
        layout, signed = release.layout, release.signed
        if vendor_schedule:
            plan = json.loads((trial/'plan.json').read_text())
            trace_parent = plan.get('vendor_schedule_parent') is True
            trace_peer_phase = plan.get('vendor_peer_phase') is True
            trace_crc_init = plan.get('vendor_crc_init') is True
            trace_first_event = plan.get('vendor_first_iob_event') is True
            trace_b4_tx = plan.get('vendor_b4_tx') is True
            expected = (LOCAL_UPDATE_LAYOUT if trace_b4_tx else STOCK_PEER_SCHEDULE_LAYOUT if trace_peer_phase or trace_crc_init or trace_first_event
                        else STOCK_ACB_PHASE_LAYOUT)
            if (layout != expected or plan.get('vendor_schedule') is not True or
                    sum((trace_parent, trace_peer_phase, trace_crc_init, trace_first_event, trace_b4_tx)) > 1 or
                    (trace_crc_init or trace_first_event or trace_b4_tx) and plan.get('stock_bandwidth') != 1):
                raise ValueError('vendor schedule trace requires the matching pinned phase-control layout')
        deployment = service_deployment(trial, proof, boot_check, signed)
        if layout in CAPABILITY_LAYOUTS and json.loads((trial/'plan.json').read_text()).get('signed') != signed:
            raise ValueError('capability client must match the frozen trial')
        boot_hash = normal_boot(deployment/'first-boot', proof, release)
        check = deployment/'hi3372-boot-records'
        if boot_check:
            check.mkdir(mode=0o700)
            hashes = (collect_identified_records(check, layout, proof) if layout in STOCK_ACB_LAYOUTS or
                      signed in NATIVE_INCOMING_ISOLATED_IMAGES or signed in NATIVE_INCOMING_B2_IMAGES
                      else collect_records(check, layout))
            if layout in STOCK_ACB_LAYOUTS:
                offset = native_acb_offset_record((check/'acb-offset.bin').read_bytes())
                if not offset.get('confirmed') and not (layout in STOCK_PHASE_LAYOUTS and stock_offset_timeout_retired(offset)):
                    raise ValueError('expected native completion or pinned phase-control timeout retirement')
            if layout in CAPABILITY_LAYOUTS:
                scan = decode_discovery((check/'discovery.bin').read_bytes())
                if not all(scan[k] for k in ('completed', 'stack_enabled_callback', 'scan_started_callback',
                                              'scan_stopped_callback')):
                    raise ValueError('primary application startup scan has not completed')
            (check / 'result.json').write_text(json.dumps(dict(signed=signed, boot_rx=boot_hash,
                                                               **hashes), indent=2)+'\n')
            return
        checked = json.loads((check/'result.json').read_text())
        if checked.get('signed') != signed or checked.get('boot_rx') != boot_hash:
            raise ValueError('missing post-install normal application records')
        for key, digest in read_objects(check, layout).items():
            if checked.get(key) != digest:
                raise ValueError('startup record hash mismatch')
    else:
        if boot_check:
            raise ValueError('first-boot record check requires the signed service release and its ELF')
        installed(proof)
    if announcer_trial and (announcer_trial.parent != ARTIFACTS or
                            json.loads((trial/'plan.json').read_text()).get('ws63_trial') != announcer_trial.name):
        raise ValueError('309 deployment must match this frozen trial')
    isolated = (signed, trial.name) in ((HOST_START_SIGNED, SED_TRIAL),
                                       (HOST_HANDOFF_SIGNED, SED_STAMP_TRIAL))
    if media_txpd != (signed == HOST_DOWN_SIGNED or isolated):
        raise ValueError('explicit one-shot TXPD observation and matching signed candidate required')
    identity = verified_announcer(announcer_trial or trial)
    pair = (identity['image'], identity['package_sha256'])
    if live_map and (signed != live_map_release(trial.name).signed or pair != LIVE_MAP_PAIRS[trial.name]):
        raise ValueError('live map requires the frozen applications for this window')
    install = pair in INSTALL_PAIRS
    if install or signed in HOST_PATH_IMAGES:
        plan = json.loads((trial/'plan.json').read_text())
        check_install_pair(signed, pair, plan)
        if pair in REUSED_PEERS or pair == FANGGE_VENDOR_RX_EDGE_PAIR:
            check_refresh_deployment(trial, plan, identity, proof, announcer_trial or trial)
        elif signed in HOST_FLOW_IMAGES and (proof != trial/'flash3372' or announcer_trial not in (None,trial)
                or plan.get('ws63_trial') != trial.name or plan.get('hi3372_trial') != trial.name
                or identity['readback_sha256'] != plan['readback_309_expected']):
            raise ValueError('flow evidence requires the current trial and live 309 readback')
        if media_txpd:
            if ((not isolated and (proof != trial / 'flash3372' or plan.get('hi3372_trial') != trial.name)) or
                    plan.get('ws63_trial') != trial.name or isolated != (plan.get('sed_map_trace_version') == 3) or
                    identity['readback_sha256'] != plan['readback_309_expected']):
                raise ValueError('TXPD diagnostic requires the same trial and live 309 image')
            witnesses = local_feature_image_witnesses((proof/'after.bin').read_bytes(),BMIC_CONTROLLER.read_bytes())
            for core,expected in witnesses.items():
                if (check/f'{core}-live-code-info.bin').read_bytes()!=expected:
                    raise ValueError('changed first-boot code information')
        if any((vendor_schedule, bcpu_status_window, vendor_b0_t, member_ready_trace, label_gate_trace)):
            raise ValueError('initial OPEN requires the pinned non-updating group and normal boot without AP2 stops')
    if signed == LOCAL_UPDATE_SIGNED:
        plan = json.loads((trial/'plan.json').read_text())
        if (not trace_b4_tx or (identity['image'],identity['package_sha256']) != FANGGE_VENDOR_RADIO_2M_PAIR or
                (plan.get('rounds'), plan.get('retry'), plan.get('source_seconds'), plan.get('rf_samples')) != (1,0,0,0)):
            raise ValueError('local update requires the one-round 2 MHz B4 trace without PCM')
    label_probe = 'identity'
    if member_ready_trace or label_gate_trace or signed in NATIVE_INCOMING_B2_IMAGES:
        plan = json.loads((trial/'plan.json').read_text())
        if (signed not in NATIVE_INCOMING_B2_IMAGES or plan.get('incoming_member_readiness') is not True or
                (layout == NATIVE_INCOMING_RESPONSE_LAYOUT) != (plan.get('incoming_label_response') is True) or
                (member_ready_trace and layout != NATIVE_INCOMING_READINESS_LAYOUT) or
                (label_gate_trace and layout != NATIVE_INCOMING_RESPONSE_LAYOUT) or
                label_gate_trace != (plan.get('label_gate_trace') is True) or
                member_ready_trace != (plan.get('member_ready_trace') is True) or
                (identity['image'], identity['package_sha256']) != FANGGE_VENDOR_B2_ISOLATED_PAIR or
                (plan.get('rounds'),plan.get('retry'),plan.get('source_seconds'),plan.get('rf_samples')) != (1,0,0,0)):
            raise ValueError('member readiness requires the pinned one-round long B2 control pair')
        label_probe = plan.get('label_gate_probe', 'identity')
        if (label_probe not in ('identity','status','status-window','validator-window','origin-window') or
                (label_probe!='identity' and not label_gate_trace)):
            raise ValueError('label gate probe must match the frozen trace')
    if vendor_b0_t:
        plan = json.loads((trial/'plan.json').read_text())
        if (plan.get('vendor_b0_t') is not True or
                (identity['image'], identity['package_sha256']) != VENDOR_B0_TRACE_PAIRS.get(signed) or
                (plan.get('rounds'), plan.get('retry'), plan.get('source_seconds'), plan.get('rf_samples')) != (1, 0, 0, 0)):
            raise ValueError('B0 T trace requires the pinned one-round zero-media pair')
    out = trial / 'observed-3372'
    out.mkdir(mode=0o700)
    state = dict(serial=PROBE, paired_ws63=identity, ws63_deployment=str(announcer_trial or trial),
                 hi3372_signed_sha256=signed,
                 hi3372_install_proof=str(proof),
                 pcm_seconds=None if signed in HOST_MEDIA_IMAGES else 0)
    if pair in (FANGGE_VENDOR_RX_EDGE_PAIR, FANGGE_VENDOR_AC1_PAIR, FANGGE_VENDOR_PARENT_IV_PAIR):
        state.update(diagnostic_only=True, performance_eligible=False,
                     plan_sha256=hashlib.sha256((trial/'plan.json').read_bytes()).hexdigest())
    if pair in LIVE_MAP_PAIRS.values():
        state.update(vendor_rx_base_version=1)
    if pair in CENTRE_MAP_PAIRS:
        state.update(vendor_child_map_version=1)
    if pair in STAMP_PAIRS:
        state.update(rx_stamp_version=1, plan_sha256=hashlib.sha256((trial/'plan.json').read_bytes()).hexdigest())
    if live_map:
        state.update(live_map_features(trial.name), live_map_version=1, diagnostic_only=True,
                     performance_eligible=False, media_txpd_trace=False, readback309_sha256=sed_readback_id(trial))
    if media_txpd:
        state.update(media_txpd_trace=True,diagnostic_only=True)
        if isolated:
            state.update(sed_map_trace_version=3, performance_eligible=False,
                         plan_sha256=hashlib.sha256((trial/'plan.json').read_bytes()).hexdigest())
    if signed in HOST_MEDIA_IMAGES:
        state.update(query_media=True, nominal_source_ms=3000)
    if bcpu_status_window:
        state['bcpu_status_window'] = True
    if vendor_schedule:
        state['vendor_schedule_observation'] = True
    prior, raw = bytearray(), bytearray()
    if trace_parent:
        state['vendor_schedule_parent_observation'] = True
    if trace_peer_phase:
        state['vendor_peer_phase_observation'] = True
    if trace_crc_init:
        state['vendor_crc_init_observation'] = True
    if trace_first_event:
        state['vendor_first_iob_event_observation'] = True
    if trace_b4_tx:
        state['vendor_b4_tx_observation'] = True
    if vendor_b0_t:
        state['vendor_b0_t_observation'] = True
    try:
        with p2_port() as fd:
            armed = time.monotonic_ns()
            if trial.name in (*MEMBER_WINDOWS, *LINK_WINDOWS, GROUP_INSTALL_TRIAL, HOST_CANCEL_TRIAL,
                              TX_WIRE_TRIAL, *B2_MAP_WINDOWS):
                gate = check_live_tcl(out)
                if trial.name == TX_WIRE_TRIAL:
                    require_armed(trial)
                gate.update(armed_ns=armed, plan_sha256=hashlib.sha256((trial/'plan.json').read_bytes()).hexdigest())
                (out/'tcl-preflight.json').write_text(json.dumps(gate, indent=2)+'\n')
            (out / 'armed').write_text(str(armed) + '\n')
            wait_for_announcement(fd, prior, marker, armed, state)
            # A schedule/offset breakpoint can hold the G past its first instant.
            # Use the ordinary two-running-sample boot for this install only.
            phase_trial = layout in STOCK_PHASE_LAYOUTS and not install
            stage = 'boot'
            if media_txpd:
                stage = SED_TRACE if isolated else 'media-txpd-boot-trace'
            elif vendor_b0_t:
                stage = 'vendor-b0-t-boot-trace'
            elif member_ready_trace:
                stage = 'member-ready-boot-trace'
            elif label_gate_trace:
                stage = f'label-{("gate" if label_probe=="identity" else label_probe)}-boot-trace'
            elif trace_b4_tx:
                stage = 'b4-tx-boot-trace'
            elif trace_first_event:
                stage = 'first-iob-event-boot-trace'
            elif trace_crc_init:
                stage = 'crc-init-boot-trace'
            elif trace_peer_phase:
                stage = 'peer-phase-boot-trace'
            elif trace_parent:
                stage = 'schedule-parent-boot-trace'
            elif vendor_schedule:
                stage = 'schedule-boot-trace'
            elif phase_trial:
                stage = 'offset-boot-trace'
            if live_map:
                state['live_map_window_unix_ns'] = time.time_ns()
            with run_debug(out, stage, layout, bcpu_status_window=bcpu_status_window,
                           live_map_boot=live_map) as proc:
                end = time.monotonic() + 30
                while time.monotonic() < end:
                    if live_map:
                        poll_live_map(out, state, proc)
                    tick = 0.01 if live_map and 'live_map_trigger' not in state else 0.2
                    collect(fd, raw, min(tick, end - time.monotonic()))
                state['boot_exit'] = proc.wait(timeout=5)
            trace_path = out / (f'{stage}.log' if phase_trial or vendor_b0_t or member_ready_trace or label_gate_trace or media_txpd
                                 else 'normal-restart.log')
            trace = trace_path.read_bytes()
            if media_txpd:
                state['media_txpd_trace_sha256'] = hashlib.sha256(trace).hexdigest()
            elif install:
                state['vendor_install_boot_sha256'] = hashlib.sha256(trace).hexdigest()
            if phase_trial:
                trace_key = 'schedule_boot_trace_sha256' if vendor_schedule else 'offset_boot_trace_sha256'
                state[trace_key] = hashlib.sha256(trace).hexdigest()
            if vendor_b0_t:
                state['vendor_b0_t_trace_sha256'] = hashlib.sha256(trace).hexdigest()
            if member_ready_trace:
                state['member_ready_trace_sha256'] = hashlib.sha256(trace).hexdigest()
            if label_gate_trace:
                state['label_gate_trace_sha256'] = hashlib.sha256(trace).hexdigest()
            if state['boot_exit'] or f'PEER_STAGE_OK={stage}' not in trace.decode(errors='replace').splitlines():
                raise RuntimeError('normal PMU boot not confirmed')
        state['record_capture_ns'] = time.monotonic_ns()
        hashes = (collect_identified_records(out, layout, proof) if layout in STOCK_ACB_LAYOUTS or vendor_b0_t or
                  layout in NATIVE_INCOMING_LABEL_LAYOUTS
                  else collect_records(out, layout))
        state.update(hashes, snapshot_exit=0)
    except Exception as exc:
        state['error'] = str(exc)
        raise
    finally:
        (out / 'pre-event.uart').write_bytes(prior)
        (out / 'uart.bin').write_bytes(raw)
        (out / 'result.json').write_text(json.dumps(state, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trial', type=Path)
    parser.add_argument('proof', type=Path, help='native-connect XIP directory or native-discover completed loader receipts')
    parser.add_argument('--service-elf', type=Path, help='matching SDK ELF of the signed service-discovery release')
    parser.add_argument('--boot-check', action='store_true', help='only read the service objects after normal boot; no reset')
    parser.add_argument('--announcer-trial', type=Path, help='existing 309 flash/readback directory named by this plan')
    parser.add_argument('--bcpu-status-window', action='store_true',
                        help='sample AP2 status after normal boot during a frozen two-board control run')
    parser.add_argument('--trace-media-txpd',action='store_true',
                        help='one timing-intrusive AP2 stop at the pinned IOB descriptor return, diagnostic only')
    parser.add_argument('--trace-vendor-schedule', action='store_true',
                        help='observe one stock B2 primary search in the pinned paired phase control')
    parser.add_argument('--trace-vendor-b0-t', action='store_true',
                        help='observe B0 dispatch, cache and follow-up on the pinned FangGe T using AP2')
    parser.add_argument('--trace-member-ready', action='store_true',
                        help='observe the committed stock member state on one pinned FangGe T readiness run')
    parser.add_argument('--trace-label-gate', action='store_true',
                        help='read the stock 0x2810 second identity operand on the pinned responder')
    parser.add_argument('--local-features', action='store_true', help='read the installed standalone 0x0403 snapshot')
    parser.add_argument('--snapshot-out', type=Path, help='new directory for a standalone read')
    parser.add_argument('--retired-member', action='store_true',
                        help='read the pinned parked member objects, briefly halting then resuming MCPU')
    parser.add_argument('--retired-clock', action='store_true',
                        help='read the retired IV_LAST FangGe clock fields, briefly halting then resuming MCPU')
    args = parser.parse_args()
    if args.retired_member:
        if not args.snapshot_out or any(v for k,v in vars(args).items()
                                        if k not in ('trial','proof','snapshot_out','retired_member')):
            parser.error('--retired-member requires --snapshot-out and cannot boot or trace')
        print(json.dumps(capture_member_clock_isolation(args.trial.absolute(),args.proof.absolute(),
                                                        args.snapshot_out.absolute()),indent=2))
        raise SystemExit(0)
    if args.retired_clock:
        if not args.snapshot_out or any(v for k,v in vars(args).items()
                                        if k not in ('trial','proof','snapshot_out','retired_clock')):
            parser.error('--retired-clock requires --snapshot-out and cannot boot or trace')
        print(json.dumps(capture_retired_clock(args.trial.resolve(),args.proof.resolve(),
                                              args.snapshot_out.resolve()),indent=2))
        raise SystemExit(0)
    if args.snapshot_out and not args.local_features:
        parser.error('--snapshot-out requires --local-features')
    if args.trace_vendor_schedule and (args.service_elf is None or args.announcer_trial is None or
                                       args.boot_check or args.bcpu_status_window):
        parser.error('--trace-vendor-schedule requires the paired release and its ELF with no other boot trace')
    if args.local_features and args.trace_media_txpd:
        parser.error("cannot combine local features and TXPD observation")
    if args.local_features:
        if (args.service_elf is None or args.boot_check or args.announcer_trial or
                args.bcpu_status_window or args.trace_vendor_schedule or args.trace_vendor_b0_t or
                args.trace_member_ready or args.trace_label_gate):
            parser.error('--local-features requires only the matching --service-elf')
        output = args.snapshot_out.resolve() if args.snapshot_out else None
        raise SystemExit(0 if observe_local_features(args.trial.resolve(), args.proof.resolve(),
                                                     args.service_elf, output) else 1)
    observe(args.trial.resolve(), args.proof.resolve(), args.service_elf, args.boot_check,
            args.announcer_trial.resolve() if args.announcer_trial else None,
            bcpu_status_window=args.bcpu_status_window, vendor_schedule=args.trace_vendor_schedule,
            vendor_b0_t=args.trace_vendor_b0_t, member_ready_trace=args.trace_member_ready,
            label_gate_trace=args.trace_label_gate, media_txpd=args.trace_media_txpd)
