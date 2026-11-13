## 2026-11-14 PCM终端范围修订1

当前goal仍ACTIVE；完整范围/角色/证据/阶段/验收矩阵及原M4延期理由保存在
[execution-plan.txt](execution-plan.txt)首节，状态见[implementation-status.txt](implementation-status.txt)。
本D0继续复用，不重复实现或验证；D1/D2是当前单对单PCM终端必做，非可选互通装饰。
接续真实广播、异步启停/取消/超时/终止、通用TLV扫描、有界候选/选择与连接后
实际服务/AP/PCM能力交集；固定地址/对称属性比较只保留独立回归配置。
表89是流用途位图，codec/格式走标准能力，不能加私有PCM字段或宣称L2HC。

增加显式配对模式与已绑定回连的分工，配对进入/退出、状态事件、超时及取消与
D1发现/连接owner协调；新增有界历史设备查询、选择、忘记与容量不足处理。
密钥只由原厂安全栈持有。SDK paired num/list/state/remove声明和已有固定peer
fresh-pair/unpair不等于通用历史管理或持久化；必须单独验证掉电重启、单端删除、
旧密钥失效、重配和安全回连，不增第二个SSAP/连接协议所有者。

首个实际广播入口仍仅声明经过当前能力来源/执行验证的16kHz/16bit/signedLE/mono、
320B/10ms PCM。最终48kHz/24bit/双声道、双向加密及业务AUTO目标继续保留，
高配置未通过前不公开支持；不得拿48k24单声道10ms/1440B压力替5ms双声道目标。
单向音源、单向音宿和同时双向的角色组合须分别验收，不以单向代替最终双向。

D3的Hi3322/Hi3372/GT-TE第三方验证保持独立、未执行；无需复制完整参考产品。
LiveMic厂商私有配对仅在明确该产品互通需求时另做。设备发现广播是当前范围，
广播音频/组播/集合拓扑仍延期。必要名称/型号/固件版本/故障状态是当前终端能力；
0609若启用仍需T/XS30012核对。完整CCP、播放器库、USB声卡、TWS、多手机、codec/
声学算法延期不等于符合完整30022，选定角色必选服务和安全不能被省略后冒称认证。

本次仅范围合同更新，无源码/设备改动、新模型或硬件通过。优先继续STOP调度与
8970日志退休契约失败修复；原交付率、校准时延、安全/资源/恢复/长测门槛不变。

# 标准音频设备广播与通用发现

2026-11-14；属于当前 ACTIVE WS63 PCM M0～M5 goal 的后续工作包，先实现 D0 隔离模块。
当前源码基准 d36fe24809d918d3379cf9f072fae69c3ede7525（其前驱9a8ac73c）。没有活动
WS63构建/采集；gtte/系统USB后台进程未触碰。原有.gitignore及tools/iso_probe改动隔离。
STOP播放尾帧真实过期、正常更新安装/AUTO、安全/恢复、普通SLE及长测的优先级不变。

## 最新源码审计

- `app/audio_control.c`的`name`是合法的公开信息TLV：`0b 09 57 53 36 33 41 55 44 49 4f`。
  0b是类型、09是内容长度，不是BLE的length/type编码。当前announce与response重复该名字，
  没有0605/0606列表或表89。`found()`要求status0、完整相同长度、整包memcmp；PCM还
  要求固定pcm_peer。注册了enable、seek-disable和result，未完整注册announce enable/
  disable/terminal及seek-enable。API接受与真实状态完成不能等同。
- `app/audio_service_properties.c`按COUNT/RANGES要求全部fixture属性，读取后按本地value()
  比较。默认cap最大320来自audio_ws63_profile；codec通用工具本身有640/1440模型不是
  已部署能力。现有固定对端/严格fixture有回归价值，保留，不把它解释为第三方兼容。
- 既有`audio_as_check_capability()`和PCM能力编解码可复用；通用发现不能再增第二套SSAP
  owner，不能绕过native admission、鉴权、数据路径及资源租约。

## 直接标准证据与参考库

本机PDF为首要编码依据，提取命令、精确路径、SHA及源码审计pin见
`artifacts/ws63-audio/device-info-reference-20261114-r1/result.json`。

| 证据 / 性质 | WS63选择 | 实现 / 验证 |
|---|---|---|
| T/XS20001 V1.2.0 §6.5.1图3、§6.5.2表1/4/5/7；直接标准 | 内部为type1B/length1B/content L字节；多字节LE，无padding。SLE外层承载类型255，不能当BLE AD | D0只生成内部payload；外层交给本机SDK的实际接入必须在D1核对捕获 |
| 0x05完整/0x07部分16bit服务列表；直接标准 | 首期只列0605/0606，固定使用部分列表；不声称列出数据库全部服务 | encode输出`07 04 05 06 06 06`；parser检查完整/部分集合一致性 |
| T/XS30003 V1.1.0 §12表89，内容14B；直接标准 | 0x03 + length14 + UUID0606 + 三个LE32流用途位图 | `audio_device_info`编解码；没有私有PCM字段 |
| 同标准表12，bit0为“未定义”，音乐bit1等；直接标准 | 沿用当前fixture的流类型1；该位不代表PCM，也不冒称媒体/通话应用支持 | baseline streams={1,1,1}；编解码类型在SSAP的标准能力中另表达 |
| Hi3322/Hi3372 `ssf_announce_config_part_standard_service()`+0x34/+0x42/+0x50/+0x60与bg_data_put_u8/le16调用重定位；直接静态指令 | type7、length4、0605、0606作为交叉参考，不复制其完整服务模板/旧ABI | 两原库独立提取ssf_announce_config.c.obj，保留完整反汇编和对象SHA；没有执行参考设备 |
| SDK `sle_device_discovery.h`、speed_server样例枚举与type/length数据；直接本机接口/源码 | raw public payload接口，与本机标准相符；回调的data_status/identity仍须D1实际验证 | 记录pin；不是空口捕获或回调寿命证明 |
| Hi3372 LiveMic厂商配对过滤；侧线程线索，未做互通 | 厂商配对与通用标准发现分别测试，标准广播不保证LiveMic接纳 | 第三方扫描/连接/PCM均未执行 |

PDF SHA：20001=`d148545864aead48e1b2c6b519906cb7e9b4c5f4cdee9879f9dbd5faf8a92302`；
30003=`618658ad50cc9fd7ebf6ac1553c32dfcabc6ee8e84e90869ef557f6cf430924d`。
Hi3322 service=`c70a98652b0a72c2b97784f7f1e03e8e46c39c8be986ee82933bcbde90d478ab`，
与原manifest匹配；Hi3372 usb_dli_dongle service=
`cb8a73d394ad5ac1887560516f8ca447db61ebcc5a8e4fbe4b14f8d4afd01e7d`。
未采用0609；若增加设备信息广播，必须先审T/XS30012别名、外观和服务要求。

## D0已实现：协议模块与主机边界

`core/audio_device_info.[ch]`是有界纯协议模块，无堆、任务、ISR调用、协议注册或设备操作。
当前仅加入主机CMake的专用测试目标，未加入SDK component.cmake、未改变生产广播/扫描。
这一步不能称为已实现两板通用发现。

- baseline/profile、能力生成及静态admit共享16kHz/signed LE16/mono/320B/10ms声明；
  SSAP复用audio_as_encode_capability，PCM codec ID0且最大320，不是L2HC。20ms、周期
  切换、1440候选编译模式明确拒绝复用baseline声明；池容量1440本身不是新增能力。
  D2尚须把生产属性、配置及实际执行接到同一来源，不能以测试函数存在声称已贯通。
- announce28B含一般可发现、SLE接入、部分0605/0606列表及表89；名称移到response。
  在任何写入之前检查两个容量和输入，失败不发布半包/长度；调用方须持有不重叠缓冲。
- snapshot parser接受任意字段顺序，跳过未知类型/其他服务；缺字段只表示未提供。
  按所选标准版本检查已知长度、流用途RFU及发送/接收子集，拒绝截断与冲突重复。
  同值重复单列计数，部分列表取并集，完整列表必须与所有部分/完整列表一致。
  UTF-8名称上限128B；局部策略拒绝NUL/非法UTF-8，缩写须是完整名称的严格前缀。
  当前255B输入上限是本模块/SDK结果表示的工程限制，不宣称协议所有场景最大255B。
- candidate仅表示本地可用方向与对端用途位图有交集、且存在0605/0606；不确认PCM、
  双向建链、鉴权或资源。单独response不能伪造完整候选。D1必须按地址/类型/scan代次
  组合announce与response，记录更新/超时/容量溢出；不同设备或旧代次绝不拼接。

D0模型字节（不是实际空口捕获）：

```text
announce:
01 01 01  02 01 02  07 04 05 06 06 06
03 0e 06 06 01 00 00 00 01 00 00 00 01 00 00 00
response:
0b 09 57 53 36 33 41 55 44 49 4f
```

测试使用独立手写标准向量，检查编码精确字节、解码字段、容量哨兵及失败不修改输出；
覆盖每个非TLV边界截断、未知信息/服务、顺序、重复冲突、完整/部分不一致、UTF-8、
流方向/零可用性，以及640B/20ms、5ms、48k、错误字节序的静态拒绝。
名字/服务列表本身不能证明codec或第三方能力。

复现（只读设备、不烧录/复位）：

```sh
python3 tools/ws63_audio/test_host.py host-device-info-20261114-r1 --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py host-device-info-pool1440-20261114-r1 --sanitize --pool-1440 --temporary-build
```

复现时使用新的输出名，原目录不可覆盖。源码快照/JUnit/命令/原日志保存在相应artifacts。
默认池426/426、1440池427/427 ASan+UBSan通过，两份335项组件输入与工作区一致。GCC-O2独立严格编译通过；
host入口帧decode544B、encode80B，其余8～32B，仅主机编译器单函数帧，不是WS63
调用链上界；D1接线前须按目标ABI审计shared Host栈，避免把新解析放进深层建链路径。
第一次GCC经ccache触及只读目录失败，保留compiler-r1；CCACHE_DISABLE=1的r2通过。
证据索引`device-info-software-evidence-20261114-r1/index.json`由既有verify_evidence.py核验；
本次实现提交号由同目录release-binding.json记录（提交后绑定，不改原测试provenance）。
SDK构建/空口广播捕获/两板通用发现/第三方互通：本D0均未执行，原320B硬件结果不变。

## 后续工作包与门禁（不改变M0～M5优先级）

| 阶段 | 必做内容 | 成功证据 / 当前状态 |
|---|---|---|
| D0 | 标准编码、保守PCM来源、主机边界、候选提示 | 本次隔离模块；不算生产能力来源迁移完成 |
| D1 | 固定配对回归开关保留；单owner广播/扫描状态机，enable/disable/terminal真实异步完成，超时/取消/旧代次隔离；有界候选表、TLV更新及adv/response按身份组合 | 待实现；先完成当前STOP安全边界。两角色实际字节/独立解码、名称、音频服务识别；API返回仅接受 |
| D2 | 实际服务/AP/能力解析与兼容交集，复用标准codec/格式检查；将广播、SSAP、静态admit与planner/native执行统一来源；必须/可选属性依角色判定 | 待实现；固定fixture严格比较继续独立回归，不以删除安全/资源检查扩大兼容；合法/本机支持/临时资源不足分报 |
| D3 | 条件具备后Hi3322/Hi3372/GT-TE独立扫描、鉴权、服务/PCM协商及正式回调 | 未执行；按对端版本/厂商过滤独立记录，不能由两块相同固件相连推断第三方成功 |

D1/D2每步都需超时、取消、重复/迟到事件、扫描结果截断/刷新、候选满、地址复用、
父连接恢复与应用主动STOP取消覆盖。源产生、r1、2ms、credit、时隙、缓存均不随此工作包
变化。额外格式仅在正常协商、分片、实际安装与两板验证后加入，codec任务仍暂缓。
最终分别报告实际广播、可发现/识别、连接/能力协商、正式PCM交付/资源/SLE回归；
M0～M5交付率、校准时延、恢复、安全及长测不由发现阶段代替。
