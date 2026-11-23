## 2026-11-23 Host所有权策略落实：本机验证与参考边界

| 证据性质 | WS63选择与实现位置 | 验证与仍未完成 |
|---|---|---|
| 既有H5/H8静态参考：部分控制消息复制入任务、资源退休与上层结果分离；不证明Hi3322内部TM ABI或PCM时延 | 本机原gle_tm_data_recv_core单次借用回调后释放两分配，是本机ELF直接证据；platform/ws63_native_ssap.c保留同4槽，将嵌套indication分两阶段在原TM消费者返回后再排队；不照搬参考芯片偏移，不在ISR内执行协议/应用 | bdf91387/f4cd0eae；8项相关实际C消毒器、27工具、query两角色及正式PCM两角色各30次转交/48条TM，无溢出/遗留。原厂消费者/FSM/分配器在C模型中仍是夹具，实际SDK调用另有6条ELF见证，非新原厂指令仿真 |
| 本机活动父链阻塞输出与共享槽压力有证；不是从Hi3322静态库推断硬件根因 | app/audio_control.c仅把已知对端server DISC/handoff打印移至真实退休，保留callback/handoff发生时刻及report时刻；无新队列或credit | f4cd0eae固定query两角色专项通过；不能据有限两轮证明历史溢出唯一由打印造成。正式PCM质量仍FAIL，1135正式=消费/1230补零，core partial1未逐票归因；高目标/AUTO/同步/时延/安全恢复/第三方仍未完成 |

有效实现与分项证据见[SSAP所有权记录](ssap-prebind-owner.txt)及artifacts/ws63-audio/
ssap-server-output-hardware-20261123-r1、pcm-ssap-handoff-hardware-20261123-r1。
新增的是WS63本机实施/有限实板，不新增Hi3322/Hi3372运行、DSP排空、RF或互通结论。

2026-11-15 本机恢复timer选择审查（78b基准，goal ACTIVE）
本次不增加Hi3322/3372静态证据或移植其时间单位。直接本机证据：receive同锁
发布ready/have_playout；sink按ready恢复due切换，旧查询仅旧静音tick。真实API/
端点timer模型10/20ms复现遗漏，修复只读最早目标选择，未改变原绝对时间轴。
PCM/SDU/无线组/缓存/播放边界继续独立，60ms及高stereo5ms目标/原FAIL不变；
无跨端校准、完整Hi3322播放算法或本轮无线失步恢复成功声明。实施audio_core.c
next_playout查询，证据rebuffer-wake-software-20261115-r1；详stop-tail-policy.md。

2026-11-14 正常更新接入增量：依据既有H1/H2/H6区分帧/SDU/无线组/播放时刻，
新增默认OFF空ISO两笔真实协商phase-only安装后端；保持320B10ms/PHY/几何，先+125us
再返回，不把period-only原语冒充流中全参数或业务AUTO。实现/证据/限制见
native-update-install.md：519/520模型、895工具、十SDK同源，仅软件；尚无本入口
实板、参考芯片硬件或新支持能力声明。静态参考仍不证明其DSP播放/自适应算法，
本机native125us不套Hi3322/3372 Host单位。原PCM高目标/安全/恢复/M5及FAIL保留。

2026-11-14连续更新时间轴增量：WS63的扩展native组序号不能在参数生效后重置。
current.instant现配显式origin_group，实际读回+退休后才推进；这是本机源码/模型
缺口修复，不是从Hi3322/3372证明了其DSP/播放算法。继续按H1/H2/H6区分帧、SDU、
组与播放时刻，并保留Host250us/本机native125us单位边界。516/517模型、889工具
及八SDK/350输入证据见iob-update-origin.md；新分支未链接/未实板执行，未新增
Hi3322/3372硬件、自适应或时延结论。所有旧FAIL及高目标/M0～M5门槛保留。

2026-11-14 原生周期更新落实增量（e5c90795，非参考芯片硬件结果）：

| 证据及性质 | WS63选择/实现 | 当前验证与未知 |
|---|---|---|
| 既有Hi3322静态H1/H2/H6：codec帧长、SDU周期、Host组字段分别配置，表值/单位需按各层转换；不证明其运行切换或播放算法 | 不改当前320B/10ms或播放缓存；先在本机真实START实现私有period-only基础，不能用构造SED替代活跃更新。实现ws63_native_iob_config的period_arm/install/programmed/read | e5c90795 r6 513/514模型、883工具、八SDK同源通过。模型160↔320粗tick为20↔40ms，只验证native周期控制，不声明PCM支持这些档位；guard/媒体fence、完整0x25/26注册及AUTO未完 |
| 本机直接反汇编：init_sed清196B且init_link重置多处状态；future tuple可提前消费；native START才推进原counter | 仅在扩展target START、旧EEQ前缀与真实guard后写env+100，保持PID/CRC/PHY/cipher/39bit进度，原程序后实际读回；不移植Hi3322/3372偏移 | 具体函数偏移/库ROM pin及7699文件证据见native-period-program.md。pending=0、CPU configured、native verified、空口结果、正式PCM消费分开；新底层正向硬件更新未执行 |

本轮未修改PCM载荷、时隙几何、r1、2ms、接收缓存或credit。e5c90795默认兼容六轮
已终态：空ISO/基本SSAP两角色原判据通过，PCM专项799正式/消费、39尾帧及818安全
退休通过，原总FAIL/19差额/UNCONFIRMED保留；新period未armed，前者不证明实际更新。
证据native-period-hardware-20261114-r1与native-period-program.md。原H表与全部历史
FAIL继续保留；本轮也不是Hi3322/3372硬件、自适应或播放算法验收。

2026-11-14 发现参考增量：已重新提取Hi3322/Hi3372的ssf_announce_config对象，
确认type7/length4/0605/0606及LE写入；静态证据/精确库pin、标准图3/表89及WS63
D0～D3工程对照见[device-discovery.md](device-discovery.md)。没有参考设备或第三方
扫描/音频互通结果；不复制厂商配对过滤或增加codec。STOP实板1尾帧过期仍FAIL。

2026-11-13 WS63落实证据：6857f38c正常STOP两角色短测19/19已交付尾帧实际消费，
仍有15补零/14native错与父链失败，均保留；不是Hi3322/3372硬件或完整WS63验收。
详stop-tail-policy.md硬件节及379项硬件封存，随后继续同ISO再次START与异常策略。

## 2026-11-13 STOP语义增量

已重新核对四库/182对象、T/XS30003 §8.2.6/8.2.7与Hi3372 SLE头文件。
STOP保留关联、RELEASE解除；Hi3322/3372播放尾帧策略仍未知。WS63新增本地
正常排空/立即取消及独立验收，证据→设计→实现→验证见[stop-tail-policy.md](stop-tail-policy.md)。
已找到的Hi3372 UX STOPPING在BT接口，不能据此声称SLE的DSP策略。

## WS63 私有安全安装接线（2026-11-03，基线 b748dbcf）

| 参考/证据性质 | WS63 设计选择与实现位置 | 实际验证与边界 |
|---|---|---|
| Hi3322 复制控制消息后任务处理、资源释放与断开通知分离：既有静态参考 | `ws63_parent_crypto` 的 Host 准入/材料所有权与 ISR 原生保护检查分开；`ws63_native_iob_config` 保留 tombstone，`ws63_native_channel_poll` 在 event/LM 均退休后清理 | 105 组主机、126 工具测试及 SDK 链接；不是 Hi3322 或 WS63 加密硬件验收 |
| 本机新直接证据：Host 安全查询遍历链表；IOB 初始化清 39 位计数器 | ISR 不查询 Host 安全链表；已安装安全 IOB 禁止重复清零初始化；私有事务身份在同一材料寿命内不复用 | 复用真实 owner/installer 的 G/T 模型；ROM、SM、RF 仍为边界桩 |
| 未验证假设不能据参考芯片补齐：方向位、MIC/airtime、rekey/异常寿命 | 不移植 Hi3322 偏移/位号；保留原生 G/T 配置，先完成 WS63 正常安全配置事务再实测 | 安全 PCM 尚未开放；双向密文/负例、完整 SM fencing 和 EM 残留材料仍待验证 |

详见 [本机材料/安装证据](parent-crypto-material.txt) 当前节，原库 pin 和逐函数提取记录
在 `artifacts/ws63-audio/abi-secure-native-install-20261103-r1/`；10ms/320B、60ms缓存及
原 M0～M5 门槛保持。以下各历史参考结论保持其静态证据范围。

# Hi3322 静态证据与 WS63 PCM 工程对照

更新：2026-11-02，Asia/Singapore。此文档是当前 **active** 的 M0～M5 goal 的持续参考与评审约束，不是独立完成条件。Hi3322 没有硬件验收；静态参考复核本身不烧录、复位或改变无线配置。下文 WS63 真机证据单独标注。

新增 Hi3322/Hi3372 无线参数与自适应工作包见
[radio-adaptation-reference.md](radio-adaptation-reference.md)：已独立核对选定库、
容量比较/标签更新、Hi3372 应用码率确认与 1R2T/编译宏限制，以及 WS63 ACB/IMB
入口和当前 IOB 固定组合边界。R0证据→R1固定配置→R2正常更新→R3策略顺序纳入
当前goal；不推迟PCM现有缺陷修复，不把5档成员参数称作5个MCS，不放宽M0～M5。
本文件较早条目的“待查”以该增量的精确范围为补充，旧失败与未覆盖边界继续保留。

## 版本与证据入口

2026-11-03 接收侧播放跟踪设计增量：Hi3322 已有静态证据仍只支持控制/数据
任务交付等行为，未证明完整播放时钟算法。WS63 新增的相位增益1/64、有界
slew及到达序号筛选是本工程设计，**不是 Hi3322 算法移植或校准结论**。
实现位于 `core/audio_playout_clock.c`、`audio_core.c` 的任务路径，实验保持
10ms/320B、60ms目标缓存、原无线时隙；PCM周期、空口周期和实际消费时刻仍
分别管理。99组主机、两端候选构建及默认对照已通过，硬件未执行；完整配置、
哈希、模型范围和下一步见 [playout-clock.txt](playout-clock.txt)。固定节奏和
期限丢弃对照保留，不把 ±500ppm/450s 合成结果作为芯片性能或E2E证明。

仓库根目录：`/home/sanchuanhehe/Documents/hispark/fbb_ws63`。下文工程和证据路径均相对于此目录；Hi3322 原库位于相邻 `../hs-fbb/src/`。

- 侧线程入口：`artifacts/hi3322-audio-reference-jv8358sr/README.md`、`manifest.json`；同目录另有 `PCM_FINDINGS.md`，本轮一并核查。
- 独立复核：`artifacts/ws63-audio/hi3322-reference-audit-r1/result.json`，4 个原库 SHA-256 全部匹配；178 个音频/服务对象及 4 个 Host 对象逐字节与原归档成员一致，共 **182/182**。
- 上述复核目录重新生成了 9 个关键对象的完整反汇编及符号表、3 份组参数表，保存所查头文件、工具/输入/输出哈希和完整命令。完整对象保留局部 outlined 函数，避免同名符号跨对象误连。
- 自动工具的 `passed` 只表示固定版本、对象一致性和证据再生成成功；下列调用链及语义由人工审阅，不是自动工具证明的协议或硬件结果。旧摘录/说明的哈希只标识输入，不等于语义背书。
- 工程参考基线 `b07fd4b94a14bbd66bc91916edccaf5cfe4bea5a`；TX 统计回绕主机修复 `251a11f4`。本轮文档与工具的精确提交用 `git log -1 --format=%H -- docs/ws63_audio/hi3322-reference.md` 查询；复核 JSON 保留执行时 base commit、dirty diff 与状态，不把未提交工作冒称已提交固件。

| 库（diting-community） | 成员核查 | SHA-256 |
|---|---:|---|
| libbth_saf.a | 64/64 | c421e2a0ea6da963792e47fa2b7e1c87a4aaf9178365526025f7a4a5d6b64944 |
| libsle_service.a | 83/83 | c70a98652b0a72c2b97784f7f1e03e8e46c39c8be986ee82933bcbde90d478ab |
| libbth_saf_private.a | 31/31 | 809f1e004c3b5300c4dc986d035ad83da7623c912ee63774da2fc6d22aa8b327 |
| libbth_gle.a | 4 个指定对象，非全库分析 | 421cd40fc56be74d4ee1d1babfe6a566bff9e4e4a41797d853d777765cec1c75 |

库升级必须重做结构、调用链和单位审查；不能只更新哈希继续沿用结论。原库/头文件版权保留，不把反汇编重新包装成自行恢复的 C 源码；当前只引用行为，未移植 Hi3322 代码或完整 OpenHarmony 环境。

## 证据 → 设计 → 实现 → 验证

证据分类：**D** 为可直接核对的字节、重定位或头文件；**I** 为根据指令和寄存器数据流作出的静态推导；**S** 为 WS63 设计选择；**U** 为未验证假设或待补证据。D/I 都不代表 Hi3322 运行时已发生。

下表对象默认来自 `libsle_service/objects/`；重新生成的文件在复核目录中命名为 `libsle_service-OBJECT.asm`。WS63 实现位置前缀为 `src/application/ws63/ws63_audio/`。

| ID / Hi3322 证据与边界 | WS63 设计选择 | 实现位置与实际验证 |
|---|---|---|
| H1 **D/I** `ssf_as_util.c.obj::sle_as_get_frame_length`：4 分支返回 `4096+904=5000`，8 分支返回 `8192+1808=10000`；其他值记录日志后落到 10000。`ssf_as_stru.h:132–133` 对应 L2HC 5ms/10ms 枚举，支持按微秒解释。不是 PCM 支持列表或无线周期声明。 | **S** PCM/编码帧时长、SDU 周期分别命名，不能把编码模式直接填入调度单位。 | `core/audio_pcm.c` 与 `include/ws63_audio.h`：PCM 能力/配置原语及主机模型已有；完整服务与无线协商仍未完成。5ms 不加入当前能力声明。 |
| H2 **D/I** `ssf_as_server.c.obj::sle_server_audio_stream_dispatch` 0x410 调转换函数，0x418 `divu`，0x42c/0x430 比较商是否 ≥2，0x432 写 flag；分子源自配置字段，帧长来自另一字段。把该 flag 解释为帧聚合是静态数据流推导，不是实际聚合吞吐证据。 | **S** 区分帧与传输周期；低时延 PCM 默认不额外聚合多个 SDU。若启用聚合，明确聚合层、容量收益和首帧新增等待；不把标准分片/重组叫作聚合。 | `core/audio_periodic.c`、`core/audio_media.c`：空口组装与 DLI 原语各自有界；640B 空口分片、正式 DLI 接入未验收。当前 320B 私有夹具无额外多 SDU 聚合。 |
| H3 **D/I** `ssf_as_client.c.obj::sle_as_asmc_operation_result_callback` 0xbf8/0xbfc 选择分支；0xbfe/0xc02 取 music 组/成员表，0xc26/0xc2a 取 tele 表，0xc62 调 `sle_iso_set_group_param_v1`，随后检查返回值。可证表被配置调用引用，不能证某个设备默认运行哪一分支。 | **S** 会话参数按协商结果配置并等待真实异步完成，拒绝把静态表存在当成生效。保留版本受控转换边界。 | `platform/ws63_native_hci.c`、`ws63_native_iob_config.c`、`ws63_native_iob_start.c`：本机短测已有真实建立/完成；完整公共音频配置→ISO 联动、失败回滚仍需完成。 |
| H4 **D/I/U** `ssf_autorate_config.c.obj::ssf_iso_get_member_param` 输出数量5，循环复制5×30B，引用 level0…4 配置；不能证明运行时选择、切换门限、回退或效果。 | **S** 先固定可重现基线；自适应必须记录旧/新参数、生效时刻、决策输入和失败回退。不得套用未经证实的五档算法。 | `platform/ws63_native_map.c` 有原生地图事务/生效时刻边界，**不是**音频自适应速率实现。自适应音频策略 **U/未实现**，不作为 M0～M5 已完成项。 |
| H5 **D/I** `ssf_as_server.c.obj::sle_as_iso_label_update_cbk` 0x44 分配4B、0x56 `memcpy_s`、0x64 同对象 `OUTLINED_FUNCTION_X1_5` → `ssf_send_simple_msg`；失败分支0x82释放。`ssf_thread.c.obj::ssf_send_simple_msg` 0x6a 调 `osal_msg_queue_write_head_copy`；同对象任务侧有 `osal_msg_queue_read_copy`。report 同名回调有客户端/服务端两份，不能混淆。 | **S** ISR 有界处理，复制必要记录到有界池，Host 任务投递；队列满和停止要对账、回收。Hi3322 控制消息模式不能证明 PCM 延迟、上下文全部安全或完整同步算法。 | `platform/ws63_native_work.c`、`ws63_native_iob.c`、`ws63_native_tx.c`，`app/audio_pdu_exercise.c::pcm_receive`。任务回调/资源短测与主机模型已有；公共数据面、所有失败出口及慢消费者仍未验收。不照搬逐帧堆分配。 |
| H6 **D/I，11月4日纠正** music/tele SDU=20000/20000、组原值80、FT=5/5和3/3；default=10000/10000、40、15/15。控制器4e324..4e32c将Host组字段×2，结合DLI定义核实Host单位250us。 | **S** 保存原值和转换：组表20ms/20ms/10ms；WS63 IND/native125us不能直接套Host。 | 旧版曾将组单位列U，仅追到Host打包；现补控制器及DLI证据，见[时隙预算](radio-slot-budget.md)。静态初始表不是实测运行周期；选择/约束/运行变化仍U。 |
| H7 **D/I** `ssf_as_util.c.obj::ssf_as_get_codec_payload_len` 对 codec0 返回0x80006003；对1/2/255写24并返回0。头文件 PCM ID=0，`sle_errcode.h` 将相应值定义为参数错误；`ssf_as_get_attribute_group_len` 调用并处理非零错误。 | **S** PCM 能力、配置、QoS 与服务接入要自行按标准补齐；不能假定声明 PCM ID 就已有完整 PCM 服务。这里24是**能力编码长度，不是PCM SDU容量上限**。 | `core/audio_service_wire.c`、`app/audio_service_properties.c`、`platform/ws63_native_service.c`。`bfbb81b5` 已接入0605访问点/0606能力：301G/305T两端各8项实际属性读取及句柄对应通过；正向配置方法、状态事件和正式会话联动仍未实现。该轮PCM为79/80与80/80，整体失败，不能以属性通过判M2完成。 |
| H8 **D/I/U** `sle_srv_isom.c.obj::sle_iso_send_data` 分配/复制后送 `sapi_gle_iso_send_data`；`gle_isom_core.c.obj::gle_iso_send_data_handle`→`gle_aa_iso_send_data`→`gle_hci_imb_data_send`。RX handler 复制、调用 `gle_iso_exter_cbk(7,…)` 后释放；所查路径无编码调用，不证明端到端原始 PCM 服务可用。 | **S** 提交成功复制到组件固定池；RX 借用到任务回调返回；实际完成/credit 独立于提交。保留同步参考和消费时刻的映射接口。 | `platform/ws63_native_tx.c`、`core/audio_periodic.c`、`include/ws63_audio_media.h::audio_clock_map`。原生flush分类尚不等于对端ACK；仿射时钟原语不是已测漂移跟踪/校准算法，100ms端到端仍未通过。 |

后续增量验证见 `pcm-close-milestone.txt`：分离夹具资源退役与内容判定，22项主机测试及两种物理角色各80帧/方向短测通过，属性读取也已交换角色。两轮均未触发负面PCM判定；失败后的完整硬件清理仍未验收，旧79/80失败不被抵消。H5/H8的完整公共数据面、时钟与延迟边界保持未完成。

增量 H9 **D/I**：`saf_asm_server.c.obj::asms_encode_ep_data_field`写入1B类型和1B长度，`asm_encode_ep_field`分别打包codec、QoS和元信息；`asms_encode_ep_rsp`的SLE QoS推荐为1+2+11B。`hi3322-configuration-r1`仅核验两个SAF对象。**S/实现**：`core/audio_service_config.[ch]`和`audio_service_wire.[ch]`分别实现配置提案、属性外层TLV和推荐响应，避免将方法配置字节当属性。**验证**：23项主机测试及普通构建通过，原生方法尚未绑定，媒体ID归属/活动重配置仍待接入；细节与精确证据见 `service-config-milestone.txt`。不据此宣称Hi3322 PCM或WS63 M2完成。

更精确的回调引用：原产物 `sle_as_iso_label_report_cbk-0.asm` 是客户端路径，不能用它证明服务端复制入队；核查入队必须使用服务端对象的 report/update 及同对象 outlined helper。即使看到释放分支，也不能推断所有成功/失败路径无泄漏。

## 固定设计边界与后续实现顺序

2026-11-02，H1/H2/H3/H6 的落实增量：正式 WS63 配置已改为保存请求格式、
生成匹配的标准 PCM/QoS 参数，并在成功响应后核对实际本地 AP 配置。
具体实现、134文件源码快照、固件哈希及58项主机结果见 `pcm-configuration.txt`。
320B基线报文逐字节不变；640B仅完成配置编码模型，调度、容量和硬件重配置
仍未验收。没有改动当前运行的无线周期、聚合、缓存或时延判据。
父连接周期切换的本机前置核查见 `parent-parameter-abi.txt`：公开参数更新是
异步请求，完成通知还需结合新鲜的原生观测验证生效。参数通知现纳入原厂释放后
的静止检查；这不代表全部 Host 命令已回收，也不直接证明 20ms 无线配置可用。

| 时间维度 | 必须分别记录 | 当前边界 |
|---|---|---|
| PCM/编码帧 | 采样率、样本数、字节数、帧时长、codec ID | 本期无压缩编码；16kHz/16bit/mono，160样本=320B=10ms |
| SDU 产生/提交 | 源采样计数、绝对产生基准、提交时刻、credit等待、是否聚合 | 基线每方向100 SDU/s；拒绝提交不能偷偷重置源时间轴 |
| 无线事件组/机会 | 参数原值及单位证据、组周期、组内机会、首次可发送时刻、重传预算 | 本机ABI单独验证；Hi3322原值不直接迁移；实际编程时刻不等于空口/对端ACK |
| RX/播放 | 到达、任务回调、计划播放、实际消费、缺帧标志、时间转换误差 | 目标60ms接收缓存、12 SDU上限、100ms产生至数字消费期限；这些仍是完整链路待验收指标 |

1. **先协议完整性**：维持10ms/320B双向及60ms RX目标缓存；完成现有 M0～M5，包括20ms/640B重配置、安全、恢复、资源和普通SLE。保留r40、16B、宽窗口和无预缓冲源暂停对照。侧线程不改变验收门槛，不恢复本期暂缓的编解码/I2S。
2. **消除额外排队**：以绝对周期基准和源采样计数定位 PCM 准备时刻，逐步接入任务通知并对齐无线发送机会；避免多个相对延时循环叠加等待。当前 `audio_pdu_exercise.c` 只是固定源时钟+Host轮询重试+20ms本地TX预缓冲的诊断夹具，**还不是**通知驱动的正式音频任务，也不是60ms RX sink。
3. **ISR/所有权**：ISR保持有界，应用逻辑只在任务运行。全部热路径有界池；满队列先处理过期项，仍满则丢新到项并计数。停止后等待底层引用静止，不能强行释放并报告成功。
4. **5ms实验门槛**：后续单独构建配置16kHz/16bit/mono，80样本/160B，每方向200 SDU/s，PCM字节率仍32000B/s；它是**待验证实验，不是已支持能力**。启用前确认双向事件机会、加密/MIC长度、分片与重传预算、credit回收和CPU/任务处理能力。需要重新实测有效长度上限；不能从L2HC 5ms或未加密短测推定。
5. **不默认聚合**：低时延 PCM 不额外聚合多个 SDU。若试验聚合，记录收益、队首帧最大等待、迟到率和期限剩余量，不能借聚合掩盖供数不足。标准DLI/空口分片分别核查。
6. **循证缩缓存**：先取得迟到/丢帧/队列水位、调度抖动和时钟转换误差，再逐档降低播放目标缓存并保留对照；仅将10ms改成5ms不构成降低端到端时延的证据。
7. **期限与恢复**：超过播放期限丢弃整帧并释放片段；按时间轴输出等长零样本，保留缺失标志，补零不计成功。重传/积压不得延长播放期限；重建清除旧会话缓存。100ms缺流、32次10ms同步事件缺观测、1s重建及退避仍按批准方案；换周期时须审查这些计数/时间的关系，不机械沿用“32次”。
8. **2.5ms**：只留后续探索；不写入当前能力、通过结论或低时延宣传。

## 每次周期、聚合、缓存或调度变更的评审记录

以下项目必须附在对应阶段文档和 artifact manifest 中。没有校准误差上界时只能报告本地延迟/RTT，不能判端到端100ms通过。

```text
变更理由 / 关联H1-H9 / M里程碑 / 仍未验证假设：
源码commit + dirty快照hash；两端固件SHA-256；角色映射：
PCM采样率/位深/声道/样本数/字节数/帧时长：
SDU产生与提交周期；绝对源epoch；聚合层/数量/新增等待：
无线组/成员原始字段、ABI版本/单位证据、实际生效时刻/发送机会：
加密/MIC、有效长度、分片、重传预算；credit/队列上限：
RX目标/上限/播放期限；缺帧补零/丢弃/回收策略：
时延起点=发送端PCM生成；终点=接收端数字消费（回调时延另记）：
跨时钟校准方法/参考采样/误差上界/有效期/漂移及回绕处理：
本机提交→编程/回收、接收→回调→消费分段；RTT定义：
包长/速率/持续时间/测试条件；任务通知/ISR上下文证据：
正式回调业务有效字节、按期限交付率、迟到/丢失/重复/乱序/CRC或内容错误：
队列峰值、信用耗尽、慢消费、重组超时、启停/失步/父断链/普通SLE结果：
原始日志、独立分析命令/结果hash；对照配置；未覆盖边界及保留失败：
```

## 后续 Hi3322 补查清单

- H3/H6：继续服务选择→运行修改→实际生效核查。11月4日已补组字段250us及控制器×2证据，80/40对应静态20/10ms；修正此前“只追到Host打包”的范围。SDU/组内机会/动态约束仍不能跳步，见radio-slot-budget.md。
- H4：找出五档的调用方、指标采样、门限/迟滞、切换事务、完成事件与失败回退；静态可达性和真机实际效果分开记录。
- H5/H8：核对完成事件/credit、RX所有权/失败回收、同步参考质量和播放时刻映射；排队模型与实际任务调度分开。
- 预编译库不构成停止分析的理由。继续按需抽取对象、符号/重定位、完整局部调用链，与头文件、本地opensparklink标准和WS63实际ROM ABI交叉核验。不要重新拆出已核实的178个对象，也不要为分析中断其他构建或实验。

## 本轮验证与原工程未完成边界

只读复核重现：

```sh
python3 tools/ws63_audio/audit_hi3322_reference.py hi3322-reference-review
python3 tools/ws63_audio/test_hi3322_reference.py hi3322-reference-review-tests
```

新目录名不得已存在；工具依赖和输出详见 `tools/ws63_audio/README.txt`。原始文件保留在忽略的artifacts；正式复核工具及此文档入Git。工具失败必须非零退出，不应在库/对象不匹配时继续沿用旧结论。

本轮正式集成检查 `artifacts/ws63-audio/hi3322-reference-tests-r1/result.json`：正常182对象核查通过；临时manifest哈希改坏和首个对象追加字节两项均按预期拒绝（退出码1），共3/3检查通过。负例仅使用临时副本，原库和原产物未修改。该测试入口及固定版本契约随文档提交；没有运行Hi3322硬件测试。

初次参考集成提交为 `3a7ca9bc3da0de15346c8edc225ea14f022f8704`，提交后复核保存在 `artifacts/ws63-audio/hi3322-reference-committed-r1/result.json`。本次增量更新核对 README、manifest、PCM_FINDINGS 的 SHA-256 与该记录一致，未重复提取对象。证据索引复核结果在 `artifacts/ws63-audio/hi3322-reference-refresh-r1/result.json`；只检查原输入及下述阶段证据的固定哈希，不重新宣称静态或硬件验收。

后续 WS63 部分服务提交 `bfbb81b5dad14996f03010a5d3e845b24e258f41` 已独立构建并烧入两板：`build-service-properties-node1-r1/node2-r1`，23121301=node1/G、23121305=node2/T。签名固件 SHA-256 分别为 `e3f66830fffb66c56d687849d98a958f9e930deb88e439b3c81d0308091bbf5c`、`d3997f56a3af36ee31922d82135041ca7bf3899d6e7bbf894c349c67ff87f999`。完整源快照差异（仅说明注释）、构建/ABI/主机21项测试、原始UART及独立回放哈希见 `artifacts/ws63-audio/service-properties-milestone/release.json`；重现命令见 `service-properties-milestone.txt`。

`control-service-properties-forward-r1` 两端属性检查通过，但整体及独立回放均 **FAIL**：301仅收79/80帧，305收80/80。G侧内容失败导致当时的生命周期提前返回、跳过unbind/IOB_END与父链清理。该代码缺陷已由 `4da488ee3` 修复；负面内容判定后的完整硬件路径仍未验收。TXPD和缓冲计数恢复不能替代完整生命周期结束。源提交跨度811ms；60s捕获窗口不是60s持续PCM，更不是1h/24h验收。此轮维持320B/10ms、20ms本机TX预缓冲的原对照；尚无60ms RX消费端或校准后的100ms端到端结果。属性角色互换在后续 `control-pcm-close-reverse-r1` 已短测通过，不能倒推本次失败轮通过。

必须继续保留自然计数跳变未完整归因、79/80接收失败及内容失败出口清理证据缺口。完整PCM服务、双向持续数据面、640B无线重配置、加密/MIC、校准后100ms、1000次启停/100次恢复、完整普通SLE、GT-TE/第三方仍未完成；本参考整理不关闭任何一个M里程碑。第三方没有陪测设备时明确“未执行”。


## 2026-10-29 持续参考复核

本轮重新读取侧线程 README、manifest 与 PCM_FINDINGS，并核对 H1～H5 的完整对象
反汇编引用。复用初次 `3a7ca9bc3` 的已核验记录，不重新拆库。新增 `--check-record`
只比较原库、保留对象、原输入及既有反汇编/参数表的哈希：

- `artifacts/ws63-audio/hi3322-reference-continuity-r1/result.json`：252 个不同文件匹配，
  原记录覆盖 4 库及 182 对象；这是证据未变检查，不是重新证明调用语义。
- `artifacts/ws63-audio/hi3322-configuration-continuity-r1/result.json`：11 个文件匹配，
  只覆盖 H9 的两个 SAF 对象及相关输入/输出。
- `artifacts/ws63-audio/hi3322-reference-continuity-tests-r1/result.json`：7/7 检查通过，
  包含正常记录，以及失败记录、输入哈希错误、输出损坏、输出缺失、版本错误、
  对象数量错误的拒绝。配置记录对应的 `hi3322-configuration-continuity-tests-r1`
  同样 7/7 通过，两类合计 14 项。负例使用临时副本，不修改原产物。

复现时将输出名改成未使用的新目录名：

```sh
python3 tools/ws63_audio/audit_hi3322_reference.py hi3322-reference-continuity-r1 --check-record artifacts/ws63-audio/hi3322-reference-committed-r1/result.json
python3 tools/ws63_audio/audit_hi3322_reference.py hi3322-configuration-continuity-r1 --check-record artifacts/ws63-audio/hi3322-configuration-r1/result.json
python3 tools/ws63_audio/test_hi3322_reference.py hi3322-reference-continuity-tests-r1 --check-record artifacts/ws63-audio/hi3322-reference-committed-r1/result.json
```

`--check-record` 依赖人工选定的可信旧记录，不是数字签名认证；结果保存记录本身的
SHA-256、当前源码提交号和 dirty 状态。若库、工具、对象或头文件变化，应回到完整
审阅入口，不能更改旧记录中的哈希以获取通过。此轮未构建、烧录或复位，也未修改
周期、聚合、缓存或调度策略，没有新增硬件验收结果。

当前源码前置基线 `816248cc366d20a482bee27d6ee1d4623cb0cb5e`；该阶段为配置核心
主机/静态验证，原生正向配置和正式 PCM 会话未完成。当前板上最近验证镜像仍为
`4da488ee309596cd890a5cc927a6e052d1d34d1e` 对应诊断固件，23121305=node1/G、
23121301=node2/T；精确固件哈希及两种角色日志见 `pcm-close-milestone.txt` 和
`artifacts/ws63-audio/pcm-close-milestone/release.json`。本轮还核对这两个阶段 release 索引中的 38 项证据文件哈希，结果保存在
`artifacts/ws63-audio/hi3322-reference-continuity-r1/ws63-evidence.json`；这仅为既有证据
完整性检查，不增加硬件通过轮次。本轮开始已存在的配置所有者/
服务属性接线草稿保持未提交、未验收，不能写成已安装功能。

下一实现仍按 execution-plan.txt 的 C/D 工作包：补齐正向 SSAP 配置的实际媒体实例
归属、原生 ISO 联动和状态事件，同时验证负面清理。H3/H9 用于配置评审，H5/H8 用于
任务交付和所有权评审；随后才逐项收敛 M3～M5。5ms/160B 仍仅为优化实验计划，
原始 10ms/320B 与 60ms 接收目标缓存、全部 M0～M5 门槛保持不变。

## 2026-11-01 配置接入与负面清理证据

沿用 H3/H5 的异步结果与任务所有权约束，`app/audio_service_session.c`、
`core/audio_service_owner.c` 已将标准方法配置接入唯一 Host SSAP 处理者。
两种物理角色各完成每端 11 次配置事务和 10 次实际 AP 读回，见
`service-owner-hardware.txt`；ISO OPEN、完整状态事件及配置驱动 PCM 仍未实现。
正向 PCM 对照出现 76/80 与 TXPD 9→10，安全清理后报失败；反向 80/80 短测
不能抵消它。没有改变周期、聚合、60ms 目标缓存，未测跨端时延或 Hi3322 硬件。
下一步补有界观测后再归因，不能用全局资源净变化代替各所有者对账。

H5 的任务所有权审查增加 `pcm-observation-milestone.txt`：在既有回调验证之后
输出有界接收集合，在本路径 TX 打开/关闭两侧保存全局与本地持有量。四轮正向
短测一致，旧缺帧/全局资源变化仍未解释；没有采用 Hi3322 未验证的自适应参数，
没有修改无线周期、聚合或播放缓存，不能据此推断端到端时延改善。

## 2026-11-01 TX、credit 与异常生命周期增量复核

本节替代旧段落中的“当前板上/当前实现”时间描述，不改变旧轮结果。
基线源码 `9416ad11351fe8ba2e104970a65fa1001bc66154`，最近硬件及固件哈希
见 `fault-receive-ownership.txt` 和 `artifacts/ws63-audio/fault-rx/release.json`。
正常正式 PCM 短测仍 FAIL（TX 全部报告错误、供给不足及缺帧），自动恢复未实现。

重新读取侧线程 README/manifest/PCM_FINDINGS；`hi3322-tx-continuity-20261101-r1/result.json`
核对 252 文件，包括四原库，全部匹配。为完成链补充抽取十个完整对象，未重拆178对象：
`artifacts/ws63-audio/hi3322-lifecycle-20261101-r1/result.json` 保存两库固定 SHA、
工具 SHA、对象 SHA、完整反汇编/符号 SHA 及每条命令。下表偏移均为该版本对象的
**函数内偏移**，不是 WS63 地址。`--lifecycle` 提取成功不证明语义或硬件通过。

| Hi3322 证据及分级 | WS63 选择 / 实现位置 | 验证与未知项 |
|---|---|---|
| H10 D/I：`libbth_gle/gle_hci_ev.c.obj::gle_hci_ev_number_of_completed_packets` 0x76/0x86 分别查询group/member；0x96–0xbc 将完成数限制在当前未完成数以内再扣减；0xc2 调 `gle_tx_icb_num_add`；0xe4/0xe8 用编号69调用 `gle_aa_get_cfm_cbk_proc`。`gle_hci_data.c.obj::gle_tx_icb_num_add` 0x4–0xe 只增加配置内额度字节。 | 提交接受、底层退休/归还credit、发送结果、对端应用交付四层分账。`platform/ws63_native_tx.c` 的 DONE→take→FREE 和 `core/audio_core.c` 的公开完成分别记账。 | 计数不是逐SDU ACK，也不是应用交付。WS63 PD+8/+10 bit7 的真实含义仍U；保留旧错误轮，不统一改成功。 |
| H11 D/I：`gle_isom_core.c.obj::gle_iso_reg_cbk_cfm` 0x1bc–0x1c8 将69注册到 `gle_iso_packet_complete_evt`；后者0x44读完成数量，0x8c/0x92向 `gle_iso_exter_cbk(6,…)` 报告。外部回调分发使用注册表及间接跳转。`sle_srv_isom.c.obj::btsrv_sle_iso_conn_data_send_cbk` 0x8分配7B、0x1a复制、0x26–0x2e向 `btsrv_send_simple_msg(23,7,…)` 入队。 | 完成处理与下一次提交在资源所属Host任务执行，ISR不执行应用逻辑。先测退休→Host取回耗时，再选择安全通知边界；不直接在ISR调用目前仅支持任务的 `ws63_native_work_kick`。 | 编号69注册关系已核对；外部回调表的最终绑定、服务消息23/7消费者及是否促发补数仍U。不能把分配成功当入队成功或全失败路径无泄漏。ACB的0x6e `gle_hci_acb_data_send_pending` 仅属于ACB分支。 |
| H12 D/I：`gle_isom_core.c.obj::gle_iso_release_connection_handle` 0x12/0x20查组成员，0x2e检查状态6，0x36调用 `gle_aa_iso_remove_member`，0x54释放请求副本；`gle_iso_report_disconnect_state` 0x48/0x4a独立调用 `gle_iso_exter_cbk(1,…)`。 | 停止请求、实际底层退休、资源清理与断开通知分开。`platform/ws63_service_channel.c` 保留INFLIGHT引用，`core/audio_core.c`只清组件拥有RX副本。 | 请求对象释放不证明TXPD/EM/Host池释放；状态6不映射为WS63状态。正常两板清理已有短测，远端复位记录0/2002/5002ms观测；待接收RX取消覆盖、软件重启/自动恢复未通过。 |
| H13 D/I：`libsle_service/ssf_auto_conn.c.obj` 的连接状态回调0x26设置超时、0x30继续串行重连；`sle_auto_conn_reconnect_serially` 0x8c定向广播、0xba停扫描、0xd4停定向广播、0xe6启扫描、0x11c设置超时；`sle_auto_conn_timer_callback` 0x1c检查本地模式，0x28–0x32投递SSF消息13；`sle_auto_conn_stop_connect` 0x10/0x18/0x20/0x28停止定时/定向广播/普通广播/扫描。 | 连接管理、音频会话恢复、旧代次资源静止分开；沿用250ms/1s/4s，主动STOP立即取消，不复制Hi3322内部数值。 | 可见阶段与任务化行为，尚未证明所有返回值失败处理、消息消费者与取消竞态。WS63自动恢复仍未实现；重新连接不能当音频恢复。 |

本轮 `hi3322-lifecycle-tests-20261101-r1/result.json` 三项通过：固定版本提取，
错误manifest哈希拒绝、缺失原库拒绝。只读工具不烧录/复位。复现：

```sh
python3 tools/ws63_audio/audit_hi3322_reference.py NEW --lifecycle
python3 tools/ws63_audio/test_hi3322_reference.py NEW-TESTS --lifecycle
```

新目录名不得存在。十对象输出保留完整局部helper和重定位，避免把不同对象的
`OUTLINED_FUNCTION`连错。后续应继续跟踪H11的回调表/消息消费者、H12的异步完成、
H13的超时/取消失败出口；当前证据不足以声称Hi3322稳定持续PCM或完整播放时钟。
WS63实际TX分段统计与后续硬件轮次见 `tx-credit-ledger.txt`。

H10/H11 的首次 WS63 分段实测：`9b23d384` 候选、
`control-pcm-tx-ledger-reverse-20261101-r1`。正式回调167/155帧，整体FAIL；
原生退休→Host取回平均4076/2505μs、最大13450/10333μs。两端资源/credit最终
对账通过，但不能提升为TX/PCM成功。raw状态组合、签名固件哈希、时间起止及
未覆盖边界见 `tx-credit-ledger.txt`。下一步同时纠正未知状态语义与安全通知路径；
不能将Hi3322已存在的完成计数当成逐SDU空口结果。

H10 完成契约修正：WS63 本机 init_txpd 清除两状态字，status 对两个 bit7 作OR，
清队列还会主动置 PD+10 bit7。当前证据不能认证任何组合为逐SDU成功或超时。
源码改用 `AUDIO_E_TX_UNCONFIRMED`，资源退休照常归还credit，独立统计未知结果；
公开PCM成功门槛未放宽。见 `tx-credit-ledger.txt` 的七函数固定版本摘录及33组
主机测试。该修订只有主机/构建验证，尚未烧录，不回写旧硬件结论。

H11 实现增量：`tx-completion-notify.txt`。固定事件把 WS63 原生退休通知到既有桥接
任务，再进入唯一Host工作者；IRQ不投递厂商功能消息，不调用应用。保留一tick兜底
和绝对PCM时基，补Host回调期间通知被消费后的重置位。Hi3322仍只作层次参考；
核对的是本机LiteOS事件实现和固定Host队列ABI。厂商共享队列满时408B扩展分配
风险保留，不能宣称整个Host内存已有界。主机33组通过，硬件比较另列。

H10/H11 两种物理角色实测增量（b63dc5fc6）：任务中成功复制提交后也唤醒所属
Host，第一轮本地提交→后端尝试均值约0.20ms；交换角色约0.39/0.24ms。
正式回调前轮123/171帧，交换角色299/299帧；两轮整体仍FAIL，TX均为未确认。
资源退休、credit和通知分别对账通过，不能当逐SDU成功或持续100Hz证明。
前轮T源跳过51周期、交换后0，尚不能分离物理设备/相位/RF影响。见
`tx-completion-notify.txt` 及 `artifacts/ws63-audio/tx-supply/release.json`。
因此此前“尚未烧录”仅适用于契约修订提交时状态；当前两板已验证新契约记录，
并未解决原生空口状态含义、异常恢复或Hi3322最终服务消费者的未知项。

H11/H5 继续定位而非改大缓存：`cadence-observation.txt` 增加源任务轮询间隔、
首8次跳周期及原生RX任务最终计数。它只观察本机源相位及队列/描述符拒绝，
未补出Hi3322播放时钟，也不等于WS63端到端时延；正常成功仍来自正式应用回调。

### H14：完成通知的注册表及服务消费者（静态补查）

`artifacts/ws63-audio/hi3322-completion-dispatch-20261101-r1/result.json` 固定
原库、工具、11对象及44输出的SHA；新增 `gle_manager_ui.c.obj`，保存数据区
重定位。不能只读 `-dr` 的代码区推断 switch；这里另外读取 `llvm-objdump -r`。
下列均是同版本函数内偏移，D=指令/重定位直接证据，I=跨函数推导：

| 证据 | 对 WS63 的意义及边界 |
|---|---|
| D/I：`sle_srv_isom.c.obj::btsrv_sle_iso_connection_init` +0x10/+0x14指向 `btsrv_handle_sle_iso_connection_msg`，+0x18/+0x1a注册消息类23；+0x6e/+0x76加载send回调，+0x82存入48B表的offset28，+0xb6调用 `sapi_gle_iso_register_cbks`。后者+0x8/+0xa/+0xe以类13、长度48注册。 | 之前“Host外部回调表绑定未知”在此范围得到补全；仍以注册成功为前提，不能忽略初始化失败。 |
| D/I：`gle_manager_ui.c.obj::gle_manager_reg_exter_cbks` +0x5c分配、+0x64存表指针、+0x70复制指定长度；get函数+0x10/+0x14比较类号、+0x20返回表。`gle_iso_exter_cbk` +0x6/+0xa取类13；其 `.rodata.gle_iso_exter_cbk` offset6的ADD8/SUB8指向 `.LBB16_11`；+0x6e读取offset28，再经+0x38–0x3c调用。 | H11的事件6确实能到已注册send回调；计数仍不是逐SDU空口确认。没有借此改变WS63未知结果契约。 |
| D/I：服务处理函数+0x18读取子命令；数据跳表 `.rodata.btsrv_handle_sle_iso_connection_msg` offset0x0e的ADD16/SUB16将命令7指向 `.LBB26_21`（+0x2b4）。+0x2c0/+0x2c8取公开表offset16，+0x2d0检查非空；+0x418–0x42a组装参数并间接调用，+0x42e释放消息副本。公开 `sle_iso_register_callbacks` +0xa/+0xe/+0x16复制44B表。 | 已找到23/7服务消费者及正常调用后释放路径；不是在这个消费者中直接调用ISO pending-send。队列满、分配失败及任意用户回调仍不能宣布无泄漏/自动持续供给。 |
| D/I：已固定的 `ssf_as_client.c.obj::sle_init_as_client` +0x4e/+0x52通过同对象 `OUTLINED_FUNCTION_X1_5` 清零32B（base=s0-76），公开表base=s0-88，因此offset16在清零范围内；后续各写入不覆盖offset16，+0xb2注册。server初始化+0x1f6–0x200清零44B、+0x208–0x250只写其他槽位，+0x254注册。 | **所查音频客户端/服务端初始化没有注册公开send完成槽位**。不能把Hi3322音频服务当成已证明“完成回调自动补数”的范本。其他模块可重新注册，设备实际加载顺序及其他音频数据路径仍U。 |

音频初始化摘录复用原178对象，未重新拆库；
`audio-registration-evidence.json` 记录三条 `llvm-objdump -dr --section=.text.FUNCTION OBJECT`
命令、原对象与输出SHA。保留同对象outlined helper，避免跨对象同名误连。
该发现收窄H11此前未知项，不抹掉历史审计记录，也不证明Hi3322硬件PCM支持。

正式工具 `audit_hi3322_reference.py NEW --lifecycle` 现提取11对象并保留数据重定位；
`test_hi3322_reference.py NEW --lifecycle` 核查成功提取、错哈希拒绝、缺库拒绝及
数据跳表输出。`hi3322-completion-dispatch-tests-20261101-r2` 三项通过；r1因旧测试
仍期望30输出失败，已改为44并核查数据跳表内容，未放宽库版本检查。
WS63下一步仍应依据本机期限/完成事件调度，而非移植Hi3322内部偏移或补数假设。

WS63持续供给增量：`deadline-wake.txt` 按本机ROM及已打包补丁审计接入单次绝对
源期限唤醒；与完成/成功复制后的通知共用既有事件，IRQ不运行应用。Hi3322只提供
分层参考，实际timer1容量、微秒单位、取消/过期次序来自WS63证据。该候选主机及
构建通过，硬件比较另列，不据此改变10ms/60ms基线或声称自动恢复已完成。

2026-11-01 hardware follow-up to H10/H14: WS63 source5b87b1a1 uses verified local
ROM timer1 to notify the existing Host owner at absolute source deadlines. This
is a WS63 scheduling choice, not a Hi3322 timer/PCM ABI inference. Both mappings
have T source skipped0; reverse formal172/170 versus forward300/299 and native
reject146/146 versus0/0 leave RF and TX outcome investigations open. All normal
owned-credit/timer accounting observations pass, but full PCM verdicts remain
FAIL. Peer reset drains sampled owned TX resources without automatic new-session
PCM; fault timer silence has no retained snapshot yet. See deadline-wake.txt and
artifacts/ws63-audio/deadline-wake/release.json for source/image/log hashes.

H12 follow-up, firmwarebec86689/toolcc4bc66a: separate request, resource retirement
and notification remain visible in both valid peer-reset trials. PublicTX1 and
native reservedTXPD2/buffers2 at fault become0 at later2001/2002ms observations;
credits return2. Local source timer arms/signals are stable at45/60 across three
fault snapshots, but no pendingRX cancellation or automatic new PCM session was
exercised. This is WS63 hardware evidence of the sampled ownership transition,
not proof of Hi3322 release semantics or full WS63 recovery. Strict fault-pool and
PCM verdicts remain FAIL. Exact hashes, invalid trigger trial and normal role
regressions:deadline-wake.txt,artifacts/ws63-audio/fault-deadline-wake/release.json.

H10/H14 follow-up: source credit retirement and parent-relative RX phase are
separate observations. WS63 `rx-phase-observation.txt` adds bounded owner-based
RX/scheduler records to investigate reverse-role native rejects without widening
the80us acquired window or changing60ms playback buffering. This is a WS63
measurement design, not a transferred Hi3322 clock algorithm. Bad native RX clock
fields are retained raw and excluded from phase calculations. Root cause and
continuous drift correction remain unverified; formal callback and PCM verdicts
remain authoritative. H12 automatic new-session recovery is still unfinished.

H10/H12/H14 WS63 hardware follow-up,88f7183a: all sampled native/public resources
retire with two credits returned in both role trials, while TX remains explicitly
UNCONFIRMED. Reverse role receives169/167 formal frames with150 native rejects
per side; forward300/299 with zero native rejects. The fresh-boot parser5a1d9a23
fixes delayed old UART cleanup tails but both PCM verdicts still fail. T parent
projection changes-35us reverse/+34us forward over316 ten-millisecond intervals;
constant local schedule fine and valid RX phase shift support investigating
continuous centering. These are WS63 observations, not Hi3322 hardware evidence,
not calibrated end-to-end delay and not proof of completed drift/auto recovery.
Exact source/image/raw-log hashes and checks:rx-phase-observation.txt and
artifacts/ws63-audio/rx-phase-evidence-20261101-r1/release.json.

Next WS63 candidate: `rx-phase-tracking.txt` uses the locally audited native
future-instant scheduler API and valid T RX timestamp to keep the80us window
centered. Request acceptance, observed application at an event, and cancellation
after native teardown are counted separately, following the H10/H12 semantic
separation. These are WS63 implementation choices. Hi3322 RX copy/callback/free
and completion consumers do not prove this synchronization algorithm; hardware
validation and automatic loss recovery remain pending for this candidate.

bf868aea hardware intervention: T future-instant corrections requested9/applied9
in both physical role mappings, observed valid error<=4us, no native RX rejects
in either short trial; reverse formal delivery improved169/167->297/299 against
88f7183a. This supports WS63 continuous-centering repair in that reproduced case,
not a Hi3322 algorithm/performance claim. Public/native pools retire with credits2;
TX still has no positive air result (UNCONFIRMED plus known stop cancellations).
Both G- and T-survivor peer-loss trials show sampled TX retirement/timer silence,
but no pendingRX cancellation or automatic PCM recovery. A pre-START connection
failure is retained, not averaged away. Full hashes and boundaries:
rx-phase-tracking.txt and artifacts/ws63-audio/rx-track-evidence-20261101-r1/release.json.

H10/H14 continuation: deferred-stream-trace.txt removes avoidable WS63 streaming
UART output while retaining task callback capture time and live stack enforcement.
Hi3322 completion-consumer evidence supports separate notification/resource
ownership, not automatic ISO refill or UART performance claims. No Hi3322 ABI or
clock algorithm is transferred. Hardware effect on source gaps is pending; TX
UNCONFIRMED and recovery boundaries remain unchanged.

9ad1867b WS63 hardware follow-up: both physical role trials have zero source skips
and credit refusals,300/306 accepted submissions,301/300 formal PCM receives and
no content/duplicate/native RX errors. DONE-to-FREE mean199–555us by endpoint;
credits2 and owned pools0 at retirement. This measures WS63 task scheduling,
not Hi3322 completion behavior. TX remains UNCONFIRMED; T stop-state refusal and
G native-to-public5-frame difference are open. Local residence up to70.781ms is
not calibrated E2E. Both full PCM verdicts FAIL; recovery remains incomplete.
Exact evidence:deferred-stream-trace.txt and deferred-evidence-20261101-r1/release.json.

H10/H12/H14 follow-up: rx-stop-accounting.txt adds local WS63 source cancellation
at public STOPPING plus service/assembly/public receive retirement counters.
Hi3322 release/report separation motivates explicit accounting, not inferred
success. Accepted PCM, formal callback, consumption and cancelled copies stay
separate. This candidate is host-tested; hardware boundary attribution is pending.
No positive TX bit, recovery or Hi3322 hardware claim follows from these counters.

720c2a9d1 WS63 hardware: both role mappings close native->service->periodic->public
RX accounting. G306 native callbacks =4 stop-gated +302 periodic deliveries;
302 public ingress =1 state refusal +301 formal callbacks;301=294 consumed +7
cancelled after callback. T300=297 consumed +3 cancelled. Source STOP gate removes
T's unnecessary post-close TX attempt. This applies H12 separation with WS63
runtime evidence; cancellations are not successful PCM. Both full PCM verdicts
still fail unconfirmed TX, no automatic recovery or Hi3322 hardware conclusion.
Exact hashes/commands/results:rx-stop-accounting.txt and
artifacts/ws63-audio/stop-ledger-evidence-20261101-r1/release.json.

H12/H14 restart follow-up: restart-admission.txt separates paused resources from
new-stream admission. WS63 now rejects sink/source restart under the old public
generation and blocks callback rebinding until DONE nodes are collected and RX
borrowed/queued copies are absent. Old-code behavioral counterexample and fixed
Host models are retained; neither proves actual two-board restart. Hi3322 release
and disconnect functions remain design references, not WS63 ABI or recovery proof.

H12/H14 continuation: pcm-software-restart.txt introduces a bounded real public
STOP/START experiment, retaining new-generation callback content and old-resource
quiescence evidence. It uses the same native channel until final release. Hi3322
static notification/release evidence does not prove this works on WS63; hardware
results and remaining multi-session/automatic recovery limits are reported apart.

0c695cb9 WS63 follow-up: both physical mappings perform two1s public PCM streams
with one normal software restart, fresh generation digests and STOP pools0/credit2.
Final native TX nodes/RX/TXPD/buffers retire; all air TX outcomes remain UNCONFIRMED.
DONE-to-Host-take means362-602us across endpoints, not acknowledgement or peer RX.
A premature peer START is rejected until new binding, then succeeds by normal
retry. This is WS63 runtime evidence for bounded normal reuse, not Hi3322 hardware
or automatic fault recovery. Full multi-epoch periodic accounting/acceptance still
incomplete; exact counts,hashes,commands and FAILs:pcm-software-restart.txt and
two-cycle-evidence-20261101-r1/release.json. Original M0-M5 goal stays active.

H12 lifetime accounting follow-up: WS63 assembler retirement now archives each
stopped epoch exactly once before next START reinitializes per-epoch counters.
The Host owner retains64-bit totals; callbacks, native ownership and credit rules
are unchanged. Normal restart and STOP-timeout/partial-cancellation Host models
pass. This applies release/report separation without inferring Hi3322 completion
or recovery behavior. Actual new hardware results remain pending; see successor
candidate in pcm-software-restart.txt. No automatic-recovery completion claim.

## H15: Controller DONE / flush / shared retirement (2026-11-01)

Independent byte/ELF/decoder review and acceptance implications are maintained in
[tx-outcome-contract.md](tx-outcome-contract.md). Pinned Hi3322 bt_signed.bin hash
2f8226b9a9cc39e3282d312a9fc525f845b993c982e6e92cc507ad0f5b73b2da matches.
The normal0x22f8e completion path checks DONE(+10 bit7), then +8 bit13 selects
counters+200/+206 before shared recycling. XML names support tx_ack/tx_flushed
and TXDONE/TXPLD_FLUSH as cross-source inference; low log-token bits differ and
are explicitly documented. Deadline-based retirement is separately retained.
Do not transplant these bits to WS63. Unknown WS63 +8 bit7 remains unnamed.

WS63 choice: accepted submit, safe retirement/credit, air outcome and formal
application delivery remain distinct. UNCONFIRMED is retained and credits return
on safe ownership retirement even without a known air success. Historical
pcm_tx_success FAIL must not erase measured PCM callback delivery. Report
application delivery, consumption/calibration, resources and TX-state capability
separately; M0-M5 rate/duration/recovery/security gates remain unchanged. Field
analysis is an independent reference, never a prerequisite to continuing the
software restart, fault recovery, sustained PCM, security or SLE regression work.

## H16: WS63 bit13 hypothesis tested without changing outcomes

Hi3322 +8 bit13 motivated observation, not an ABI port. de95f2fb records the raw
program-to-retirement bit with return PC; bd1a1967 moves summary to actual TX pool
close so fault paths do not lose it behind outer-session failure. Across two
physical-role normal runs and two surviving-peer reset runs,935 native retirements
show no bit13 set. One is explicitly original free_tx_prog_queue teardown,
PD+8=0/PD+10=0x80. This is WS63 runtime observation, not proof bit13 is reserved
or a hardware flush never occurs. Source/PC/hash/log/replay details and failed
first telemetry attempt:tx-outcome-contract.md. UNCONFIRMED/credit unchanged;
normal first run has a missing-frame zero fill and remains failed. No M0-M5 waiver.

H12/H14 recovery follow-up:WS63 safe-rearm foundation keeps release/notification
separate and requires real service/native/control detach plus empty public slots
and drained callbacks before advancing generation. Stale RX/TX after STOP or new
attach is rejected using the core's actual generation. Host models exercise the
barriers and a new formal callback; connection-manager/hardware recovery is still
unimplemented. No Hi3322 internal timers/offsets were copied. See fault-recovery.txt.

H5/H12 recovery follow-up (2026-11-01): copied control messages need an owner
until their task callback/cancellation returns. Independent WS63 native analysis
shows delayed SSAP LCID lookup and a nested-buffer cancellation gap. Bound native
SSAP RX now retains generation/instance identity and blocks detach until its
queued copies retire; the original native protocol consumer remains in use.
Evidence -> design -> platform/ws63_native_ssap.c -> 35 passing host models is
recorded in ssap-rx-lifetime.md, with pinned WS63 objects/offsets and remaining
pre-binding/hardware-recovery boundaries. Hi3322's queued-control evidence is a
design reference, not proof of this implementation or a PCM latency algorithm.

H12/H14 next step:5a37abd2 retains failed-session identity while separately
retiring WS63 media, LLCP/SSAP and peer caches. Actual native connection callback
task9 differs from Host15; hardware falsified the initial same-task assumption.
A bounded transition mailbox fixes ownership without importing Hi3322 task IDs
or timers. Both remote-reset survivor roles reached real old control retirement,
but no new START/PCM followed. Source/tests/raw failure and corrected results:
peer-cache-retirement.md. Independent auto-connection management remains next;
neither release nor a disconnect notification is labeled audio recovery.

H12/H14 endpoint follow-up: cea1570e makes WS63 resource retirement and resumption
separate operations. `audio_pcm_endpoint_rearm` cancels/verifies the source timer,
uses actual Host/backend/core quiescence guards, preserves original failure and
lifetime stats, and parks source activity. Fresh attachment is required by resume.
This is a WS63 design decision informed by the previously audited Hi3322 release
versus disconnect-notification split, not a copied ABI or Hi3322 runtime result.
Both WS63 surviving roles now execute the real rearm after remote reset; neither
reconnects or delivers new PCM afterwards. Hardware/code/evidence and missing
recovery stack samples are in endpoint-rearm.txt. Backoff, cancellation, new
session identity and formal post-recovery PCM remain separate required work.

H5/H12 further WS63 ownership work:5f5a5c58 reserves the peer before radio activity
and uses existing fixed native-copy slots for initial SSAP information exchange.
Both WS63 boards actually process2 early control messages, then retire their
owner before core rearm on either remote-reset survivor. Stale early-copy reuse
is modeled, not injected on RF. `889a357e` independently extracts the WS63 TM
producer/consumer and confirms another external queue with late LCID lookup
upstream of this guard. That boundary remains unprotected; neither Hi3322 control
queue behavior nor this WS63 retirement proves global callback quiescence or
PCM recovery. Evidence/design/implementation/results:ssap-prebind-owner.txt;
next-boundary objects/offsets/pins:reconnect-order-abi.txt. No Hi3322 ABI copied.

## H17: WS63 HCI receive ownership before handle reuse

Hi3322's copied control-message/task hand-off remains an architectural reference,
not evidence of WS63 buffer layout or task identity. WS63 pinned Host/common/
Controller extraction `reconnect-order-abi-20261102-r9` supplies the actual ABI.
Implementation `17c7530a2`, `platform/ws63_native_hci_rx.c`, preserves native
consumer/reassembly and owns only bounded queue metadata through completion or
cancellation. Closing spans the original destructor so arrivals during teardown
cannot acquire the new epoch. Original fragment transfer does not imply release.

Two-board short trials show native HCI producer task6 and Host consumer task15,
with observed queues drained and no context errors. These are WS63 runtime
observations; stale queue rejection remains model-only, and automatic reconnect,
complete fragment lifetime and postfault PCM recovery remain unfinished. See
`hci-rx-owner.txt` and `hci-rx-evidence-20261102-r2/release.json`. No codec,
aggregation, radio-period, PCM-period or playback-buffer policy was changed.

## H18: Native fragment lifetime on WS63 single-link teardown

Hi3322 RX copy/callback/release evidence motivates explicit ownership accounting;
it does not define WS63 teardown or justify a replacement allocator. WS63 pinned
`reconnect-fragment-abi-20261102-r2` shows native global teardown clears retained
HCI fragments, while the inspected individual-link path clears QoS TX and unlinks
before freeing the device. `8c365d8aa` invokes the original RX fragment clear
before individual unlink and preserves the native return/allocator. Task/context
faults remain faults. The exact ABI, models and limitations are in
`hci-rx-owner.txt`.

Two-board normal and peer-reset trials observed link removal on Host task15,
matching HCI consumption. Lists were empty at every observed removal, so real
nonempty fragment cleanup remains unverified; models are not substituted for
that hardware case. The normal G side had two zero-fill frames and its restart
observer failed. Keep that result, the original aggregate FAIL and all M0-M5
requirements. No PCM period, aggregation, buffer or TX outcome policy changed.

## H19: WS63 native nonempty-fragment teardown observed

The H18 empty-list hardware boundary is now supplemented by an explicitly
isolated on-device probe (`a225ba6f1`). After real PCM RELEASE, original WS63
`gle_hci_acb_data_recv(...,1)` retained one allocated first fragment; both boards
then observed the original clear drain the nonempty list and original free
release its payload and list allocation once each during single-link removal.
Task15 and exact free-pointer records are preserved in
`retained-fragment-evidence-20261102-r2` and checked by `verify_fragment_probe.py`.
This is direct WS63 native retention/free evidence, not Hi3322 ABI transfer or
an RF/PCM success. Formal builds exclude injection; the diagnostic manifest and
logs force PCM acceptance false. Notification ordering, reattach, automatic
recovery and the full M0-M5 requirements remain incomplete.

## H20: Separate WS63 disconnect delivery from notification retirement

Hi3322's separate release/disconnect reporting remains a design reference only.
Pinned WS63 `sle_srv_cm.c.obj` independently shows its application disconnect
callback precedes service-node deletion and notification free. Source `44091b0d1`
tracks the original state message from pre-enqueue through both producer return
and native consumer return, then gates watch retirement. This uses WS63's actual
20-byte service record/18-byte payload ABI, not Hi3322 offsets or timing.
See `reconnect-order-abi.txt` for addresses, extraction and validation boundaries.
It does not yet identify provenance of every late authentication/discovery event
or implement the automatic connection manager. No PCM rate/cache/aggregation,
TX result classification or M0-M5 requirement changes are implied.

## H21: Connection management now resumes a real WS63 PCM session

Hi3322's independent auto-connection module remains the separation-of-concerns
reference. WS63 source `6a0307888` uses its own native notification ABI, fixed
ownership tracking and approved backoff; it does not copy Hi3322 offsets/timers.
Both remote-reset directions now reattach, configure and receive formal PCM in
endpoint session2 after old resource retirement. The evidence and commands are
in `reconnect-manager.txt`. Local fault-to-RX observations are5366/8269ms; peer-ready
origin is unverified and G has a zero-fill in each fault campaign. This is actual
WS63 bounded recovery evidence, not complete recovery/security/long-run acceptance.
Early-attempt cancellation/retry, teardown latency and packet loss remain work.

## H22: Late connection closure remains separate from resource retirement

Hi3322 release/disconnect separation (existing H17-H21 evidence) remains a design
reference, not WS63 ABI evidence. WS63's own pinned release path was rechecked in
`reconnect-cancel-abi-20261102-r1`: native request acceptance can precede a queued
handler which finds no releasable link. A late CONNECTED after fault therefore
needs a new Host-owned close attempt; it cannot be treated as already cancelled.
Implementation: `audio_control.c` transition serial/fault poll and
`audio_reconnect.c` bounded close policy. Models and both builds pass; native
late-connect/cancel hardware behavior is not yet proven. The precise offsets,
hashes, reproduction and outstanding graceful-stop work are recorded in
`reconnect-manager.txt`. No Hi3322 timer, private offset or state byte was ported.

## H23: Application stop uses native release and distinct completion evidence

The existing Hi3322 release-versus-notification evidence remains the design
reference; no new Hi3322 hardware or ABI equivalence is asserted. WS63 source
4db97993/e4ccd179 routes active stop through real STOP/RELEASE, preserves original
request time and retains outstanding TX on timeout. Both application initiators
were exercised in separate two-board short trials; request acceptance, actual
native retirement, formal public completion and cancellation are reported
separately. See application-stop.txt for exact firmware hashes, epochs, logs,
aggregate-deadline model tests and remaining early-cancel/long-run boundaries.

## H24: Security admission preserves completion and ownership distinctions

The earlier Hi3322 task-copy and release/notification evidence motivates separate
request, native completion, configuration and application-delivery states; it
supplies no WS63 key derivation or encryption ABI. WS63's pinned 33-function,
11-object audit (`abi-security-20261102-r3`) traces native encryption-change through
the service queue to this version's public pair callback, and confirms original
IOB configuration writes static material with TX/RX disabled. See security-abi.txt
for exact libraries, offsets, relocation evidence and remaining implementation.
The runtime keeps explicit plaintext policy and encrypted-TX rejection. No
Hi3322 private fields were transplanted; secure admission and encrypted PCM
hardware verification remain incomplete.

## H25: Parameter changes retain parent identity across queued work

Hi3322's separate configuration periods and copied task notifications (H1/H3/H6)
remain design references, without importing field units or private offsets.
WS63's actual request path has a23B external-FSM request followed by an internal
HCI command queue. The first-stage request now shares native RX parent epochs,
bounded metadata and original run/cancel ownership in ws63_native_hci_rx.c.
A reused peer address/handle cannot revive a request from a destroyed parent.
The65-model host suite and two linked candidates validate this adapter boundary;
no normal interval-change hardware success is claimed. HCI completion precedes
native free and has additional timer ownership still to handle. Exact functions,
offsets, hashes and pending work are recorded in parent-parameter-abi.txt and
parent-request-queue-evidence-20261102-r1. This is a WS63 design/implementation
choice, not a new Hi3322 hardware or complete recovery result.

## H26: Command completion and storage retirement stay separate

The prior Hi3322 release-versus-notification evidence guides the distinction,
without supplying WS63 offsets or a successful update sequence. Pinned WS63
remove/clear callbacks run BEFORE node/payload free. The PCM-only
ws63_native_hci_owner.c now retains bounded ownership metadata through original
send and actual remove/clear return. Queued-but-unlisted commands survive clear;
native free/credit/timer behavior is preserved. Seventy-one host models and two
static candidates validate this boundary; no candidate was flashed. Deferred
timeout arguments, Controller procedure lifetime and normal20ms activation remain
unproven. Exact source/images/audit/commands are in parent-parameter-abi.txt and
hci-node-owner-evidence-20261102-r1; this is not Hi3322 hardware validation.

## H27: Continuing radio ingress does not replace formal PCM liveness

The previously verified Hi3322 separation of resource release, notifications
and independent reconnection management (H17-H21) remains a design reference.
It does not supply WS63 playback timing or a hardware flush interpretation.
WS63 c4159d713 uses actual public receive liveness independently of native
scheduling. The1e4edb03 diagnostic drops bounded Host ingress after20 admissions;
513f4d5f adds a real quiet-pool snapshot before rearm, with no cleanup policy
change. In the G305/T301 hardware repeat,100 continuing Host SDUs were dropped,
public TIMEOUT occurred, old owned pools/credit were accounted, and parent/core2
then delivered fresh CRC-checked formal PCM on both boards. Local fault-to-RX
3530/3489ms is a WS63 observation, not a Hi3322 result or a peer-ready/E2E bound.

| Reference evidence | WS63 choice / implementation | Verified scope and boundary |
|---|---|---|
| Native retirement is separate from notification | `audio_control.c` fences, `REARM_POOLS`, endpoint guarded rearm | Both old pools quiet before new parent; first run missing this snapshot retained as FAIL |
| Separate automatic connection management | `audio_reconnect.c`, `audio_control.c`, session backend | New parent, configuration, START and formal local PCM after G-side Host starvation; one directed case |
| Task delivery / borrowed RX ownership | `audio_session_backend.c`, bounded `audio_media_loss_probe.c` test build | Native/Host input continues during public loss; no ISR application work or descriptor/status injection |

Exact firmware/source hashes, raw UART, commands, original aggregate FAIL and
independent scoped PASS are in `fault-recovery.txt` and
`media-loss-hardware-evidence-20261102-r2`. Keep10ms/320B/60ms, no aggregation,
UNCONFIRMED TX and original M0-M5 thresholds. This closes neither T-side/physical
role recovery coverage nor32-event radio-sync, security, repetition or long tests.

## H28: T-side recovery and a remaining startup supply gap

The same existing Hi3322 task-notification/independent-reconnect references now
also have a WS63 T-selected Host-loss trial, in the same physical G305/T301
mapping. Both actual old pools retire, both new sessions receive CRC-valid PCM;
local fault-to-RX3551/3615ms is not a peer-ready bound. G has one new-session
zero-fill. Its first wire sequence14->16 spans20035us while observed PCM frames
are0->1, so a missing event opportunity or timing gap must be investigated before
claiming improved supply/latency; air outcome is still UNCONFIRMED. This is WS63
runtime evidence, not a Hi3322 timing model or an identified flush cause.

Retain10ms/320B/60ms. Next inspect preparation-to-native-program/event alignment,
following the original separate-frame/SDU/event/playback design constraint; do
not increase credit/cache or aggregate to conceal the gap. Exact hashes, counts,
old queue overflow boundary, original aggregate FAIL and scoped recovery PASS
are in `fault-recovery.txt` and `media-loss-server-hardware-evidence-20261102-r1`.
The two directed roles do not close physical-role exchange, repetitions,
32-event resynchronization, security, E2E or full M0-M5 acceptance.


## H29: Same-device startup timing identifies avoidable Host dispatch waiting

The original Hi3322 frame/SDU/event separation and completion-task reference
remain design guidance, not WS63 ABI. WS63 candidate178c3f67 now joins four
source/native records per START by ticket. In the T-selected recovery run,
T source frames0,1,2,3 are programmed with wire14,15,16,18 and match G's formal
callback samples. Frame3 waits2285us between public acceptance and native submit;
the native program interval is20055us. This establishes this observed TX-side
sequence gap, not an ACK, a Hi3322 timing effect or a cross-device latency.

| Evidence class | WS63 implementation / next decision | Validation boundary |
|---|---|---|
| Direct local records and matched peer frame/sequence | Endpoint SOURCE_SAMPLE, channel TX_STARTUP | T captures complete; G old-generation native capture missing, retained as FAIL |
| Source control-flow observation | Regular Host poll precedes generator; pending copy waits another bridge turn | Remove that additional wait with bounded same-owner dispatch; no queue/cache increase |
| Design recommendation, pending validation | Keep source absolute10ms,60ms playback cache,2 credits and deadline checks | Cannot claim continuous phase margin or improved latency before candidate hardware test |

See `startup-supply.txt` and startup-timing-hardware-evidence-20261102-r1 for
hashes, local times, counts and remaining ambiguity. Both sessions resumed, but
G zero-fill1 and original aggregate FAIL remain; M0-M5 stays open.


## H30: Bounded same-owner dispatch, measured separately from RX errors

Hi3322 task-driven supply remains a design reference; no native offsets or
wire-period assumptions were copied. WS63 e9ce4199 uses the existing session/core
poll once after the local producer returns, only if public TX copies are queued.
Task/reentry guards, peer STOP, deadlines and native retirement credits remain.
72 host models and both firmware builds pass their scope. In two G305/T301
T-Host-loss recovery runs, four fresh T API-return->native-copy samples are
132..202us, with continuous14..17 native/peer sample sequences. Native queue
means1.93/3.82ms differ from the baseline11.50ms; phase still matters.

Both runs restore actual old pools and formal new PCM. First run retains one
G zero-fill and a separate native RX error at event381; exact correspondence is
not proven. Repeat has zero new-session zero-fill/RX errors. Both original full
verdicts remain FAIL. No calibrated E2E, physical-role swap, long-run or security
claim follows. `startup-supply.txt` holds hashes, local timing boundaries, counts,
commands and source-dispatch-hardware-evidence-20261102-r1. Next align/verify
supply under exchanged roles and sustained load, preserving10ms/320B/60ms.

## H31: Initial source phase follows a measured WS63 producer reference

Hi3322's separate frame/transport intervals remain a design reference. WS63
79eea112 records its own native producer TCXO time and chooses an initial source
epoch5ms ahead of a predicted subsequent producer. This5ms is preparation lead,
not a5ms SDU capability or Hi3322 HCI unit. Endpoint queries stay task-bound and
generation-bound; the ISR only records bounded metadata. Subsequent source
periods still use local absolute10ms: continuous radio/source drift is NOT fixed.

One G301/T305 T-Host-loss recovery run has fresh first-four wire15..18 matching
formal peer callbacks; first actual program is104/74us after local prediction.
Fresh formalRX499/500, zero-fill0/0 and retired pools0/credit2 are bounded hardware
evidence, not full acceptance. Original fullFAIL and old loss/trace failures stay.
See startup-supply.txt and source-origin-hardware-evidence-20261102-r1 for precise
hashes and reproduction. No-loss60s builds are ready; sustained margin and eventual
clock discipline remain to validate without increasing credits or60ms cache.

## H32: Initial-phase candidate sustained for60s in both physical mappings

The reference design separation of source period, native opportunities and
playback cache remains explicit. With79eea112 and unchanged10ms/320B/60ms/2credits,
G301/T305 formalRX5999/6000 and G305/T3016000/6000 follow normal SSAP START,
STOP/RELEASE. No source skip/rejection, bad/duplicate PCM or zero-fill occurred;
native retirement/collection and final resources account. Native queue means
remain about3.94..4.58ms; these local stages are not end-to-end latency.

This demonstrates bounded task supply for these intervals, not automatic ongoing
source/radio frequency lock. T RX tracking is separately measured and cannot
stand in for that missing TX clock discipline. No Hi3322 timing units, adaptive
mode thresholds, hardware ACK or codec performance are inferred. All original
full failures remain, including one parent snapshot interrupted by XO logging.
See sustained-pcm.txt and the85-file source-origin-duration60-hardware evidence
index for exact raw counts, stop-tail accounting, firmware hashes and commands.
Proceed to the1h candidate and missing timing/recovery/security work; M0-M5 open.

## H33: Radio observation recovery is separate from fresh PCM playback

**D/I reference retained:** the previously verified Hi3322 task delivery and
borrowed RX/release paths (H17–H21) justify keeping notification, ownership and
application delivery separate. They do not establish a32-event threshold,
WS63 time units, playback clock map, recovery window or measured latency.

**S, WS63 implementation:** `radio-sync-watch.txt` records the pinned WS63
START/CANCEL/RX watch, native RX epoch fences, task-only public SYNC notifications,
partial/public buffer cancellation and same-stream replay-history preservation.
Fresh PCM must rebuffer for the60ms target, aligned upward by less than one
consumer interval to retain the silence timeline.10ms/320B, no aggregation,
2credits and steady60ms baseline remain unchanged. This recovery alignment is
explicit additional waiting; it is not an E2E improvement claim.

**Verified scope:**74 sanitized host groups and62 parser tests, two SDK builds
and static stack/timer audits. Subsequent7bdf79069 hardware baseline:60s on
G305/T301, formal callbacks6000/6000, bad/duplicate/zero/reject0, normal stop and
pool/credit recovery. No radio loss/resync occurred; this does not validate
loss notifications or rebuffer transitions. See radio-delivery-duration60-
evidence-20261102-r1 (616 files), exact aggregateFAIL retained. Expanded
window reacquisition, continuous radio/source/consumer clock calibration and
original M0–M5 acceptance remain unverified. Exact implementation, firmware
hashes and reproduction commands are pinned in radio-sync-watch.txt and
radio-delivery-build-evidence-20261102-r1; no Hi3322 hardware result is implied.

### WS63 control-event scheduling follow-up (2026-11-02)

The previously audited Hi3322 copy/enqueue control callbacks remain architectural
reference only. WS63's local property callbacks already copy responses/requests;
this change wakes its existing bridge task after publication, then the actual
Host consumer validates and advances the transaction. It does not import a
Hi3322 offset, credit count or ISO completion semantic. Implementation and
negative ownership tests: `control-event-wake.txt`; hardware latency is pending.
The 10ms SDU, event-group timing and 60ms playback buffer are unchanged.

WS63-only follow-up:55b56a6e two-board opposite-reset runs observed about497ms
for recovered service discovery/properties, versus599–615ms in the previous
candidate. Formal PCM resumed both ways; local recovery5154/4315ms still leaves
a5s failure, and fault paths differed. See `control-event-wake.txt` for exact
evidence and limits. This validates the local copied-event wake integration in
two lifetimes, not Hi3322 timing or full WS63 recovery acceptance.

### WS63 boot prerequisite follow-up (2026-11-02)

Hi3322 automatic connection management remains a separation-of-responsibility
reference, not a source of WS63 boot callback ABI or timer units. WS63 local
inspection now identifies the common Host completion and actual systick
calibration boundary; implementation7a52504af gates an explicit experiment on
both before normal SLE enable. See `boot-readiness.txt` for pinned objects and
selected instructions. This preserves the250ms/1s/4s reconnect policy,10ms SDU,
60ms cache and2credits. Model/build checks do not prove RF readiness, media
restoration or Hi3322 timing. Hardware evidence is recorded separately there.
WS63-only hardware:7a52504af opposite resets resume formalPCM locally4065/3360ms,
with clean resumed60s payload counts; native peer-ready5s bound still unknown.
Normal60s comparison has one Gzero and nativeerror0x8081 despite startupPASS.
This is not Hi3322 audio performance,not proof bit0 CRC,and not a reason to
change frame/SDU/event timing or60ms buffer. Exact evidence:boot-readiness.txt.

### WS63 format-owned endpoint follow-up (2026-11-03)

H1/H2/H31 remain design references: PCM frame/SDU period, radio opportunities
and playback buffering are distinct. WS63's endpoint now owns a validated10ms
or20ms format; its core/endpoint models cover640B/20ms, while deployed capability
and the build default remain320B/10ms with60ms buffer and2credits. No aggregation,
codec or Hi3322 internal field is imported. Native source preparation requires
the accepted period to match the actual WS63 env+100 group and env+346 single
event, plus a matching bounded producer snapshot. Half-period lead is an explicit
WS63 engineering policy, not a Hi3322 measured timing fact or a new RF support
claim.82 host groups and baseline builds pass; actual waveform/capacity and
source-to-consume calibration remain separate. Implementation/evidence and
the still-missing640B profile/normal reconfiguration: `pcm-configuration.txt`.
WS63-only follow-up69f1464d: G305/T301 baseline60s formalRX5999/6000,
bad/duplicate/zero/reject/late0, pools retired and credits2. The new live native
period/snapshot checks are exercised for10ms;20ms timing stays model-only.
This is not Hi3322 timing,640B RF, clock calibration or M5 acceptance.

2026-11-03 WS63 experimental20ms row integration: no new Hi3322 evidence.
PCM/SDU20ms and native group20ms happen to coincide in this single-opportunity
candidate; they remain separate fields, not a universal equality. Full WS63
GFSK647B airtime/guard model chooses44/88slots, no aggregation/MIC/extra retries.
Public60ms buffer remains, rebuffer aligns to the selected consumption grid.
85 host groups/four builds are not radio timing or Hi3322 hardware results.
See pcm-configuration.txt for hashes, failed fixtures and pending RF/tool work.

2026-11-03 actualWS63 640B/20ms followup: two60s G305/T301 trials deliver formal
callbacks2997/2999 with bad/duplicate0, but zero-fill3/1 and T rejection1 repeat.
Resource retirement returns both credits even though all TX results remain
UNCONFIRMED. T long native residence and small DONE->take delay direct further
investigation toward native occupancy; there is no per-ticket proof of causality.
No Hi3322 register meaning or ISO pending-send behavior is inferred. See
pcm-configuration.txt and pcm20-hardware-evidence-20261103-r1 for raw evidence.

2026-11-03 WS63 credit-residency follow-up (no new Hi3322 evidence):
The existing Hi3322 completion/credit separation motivates measuring WS63 safe
retirement independently of air outcome. ws63_native_tx_take now retains one
longest programmed ticket's local submit/program/return/collect timestamps in
bounded owner storage; task-only quiet reporting and independent parser preserve
UNCONFIRMED. Different tickets' stage maxima are never summed as an actual
credit holding interval.85 sanitized host groups and69 parser tests pass; no
new hardware success or Hi3322 pending-send behavior is inferred. Source phase,
2credits and60ms cache stay unchanged. See tx-credit-ledger.txt for the candidate
build/evidence scope and the remaining actual-credit-causality limitation.

WS63-only hardware follow-up64e475b6: one60s640B/20ms duplex run completed normal
retirement. Same-ticket max native credit residence G/T23.590/21.844ms; no new
NO_CREDIT or >40ms example, so historical long-hold causality remains unproven.
FormalRX2996/3000 and zero-fill2/0 preserve failure. A separate trace bug used
local TX source origin as the duplex RX capture lower bound; firstT RX preceded
it683us. Fix the endpoint's capture-window origin, not the acceptance thresholds.
Details/hashes/raw evidence: tx-credit-ledger.txt. No new Hi3322 runtime inference.

2026-11-03 WS63-only controlled source-phase experiment:
The shared ws63_pcm_source policy optionally prepares640B/20ms PCM5ms before
its predicted producer invocation, instead of10ms; radio/SDU period,2credits,
60ms cache and completion semantics stay unchanged. This follows the design
recommendation to remove extra queueing, not a copied Hi3322 timer or proven
adaptive algorithm. The native sampled producer remains the initial reference;
ongoing TX clock discipline is still absent.87 host groups and80 evidence tests
pass; hardware effect must be measured separately. Original half-period builds
remain. Implementation, metadata contract and limitations: startup-supply.txt.

2026-11-03 安全候选接入：参考H10～H13的“资源退休与结果分离、任务所有权”选择，
WS63实际实现位置为parent_auth/parent_crypto/native_channel/native_tx；使用本机
ROM和实际SED，不移植Hi3322偏移。新secure profile、epoch、前置鉴权及验证结果
见[secure-pcm-entry.txt](secure-pcm-entry.txt)。107主机模型与SDK构建不属于硬件
证据；TX仍UNCONFIRMED，credit安全退休后归还，原M0～M5门槛不变。

2026-11-03 WS63-only fault-retirement hardware follow-up (de10bbcdd):
The H10–H13 distinction between completion outcome, resource release and disconnect
reporting is now exercised on G305/T301 with a wrong child key. Native programmed/
returned/collected98/98/98 and97/97/97, free2 on both; formal payload0 with actual
RX errors. The native pool gate reports FAULTED after all owned pools retire,
then control/endpoint retirement follows; private copy cleared, faults preserved.
Strict fault-exit observation passes both, normal-session/full acceptance does not.
This neither assigns Hi3322 flag meanings to WS63 nor proves full SM cancellation,
automatic reconnect or audio latency. Implementation: audio_service_session.c
media_quiescent, native_tx completion ownership, audio_control fault retirement.
Raw logs/firmware/limits: secure-pcm-entry.txt and
artifacts/ws63-audio/fault-retirement-hardware-evidence-20261103-r1.

2026-11-03 H10–H13 -> WS63 selected security command queue:
Task ownership and resource retirement guide the new bounded adapter in
platform/ws63_native_security_queue.c and parent_auth_queues. All10 consumer
ABIs and cancellation NULL/events are checked against pinned WS63 Host/Common,
not Hi3322 field offsets.128 host groups,13 tool tests,both SDKs/38 queue link
checks PASS; hardware pending. Armed timers/future producers/generation reuse
remain open. Details:security-command-queue.txt. No new Hi3322 runtime claims.

cb8961c7 WS63 hardware follow-up:G305/T301 selected external SM commands5/5,
4/4 executed; pending/failures/stale0, both owned media pools0credit2 after
wrong-key failure. Original failure preserved, endpoints parked. This supports
only WS63 task-owned command draining/resource retirement, not a Hi3322 result
or armed SM timer/re-authentication proof.45.1206s evidence/limits and independent
observers:security-command-queue.txt. M0–M5 remains open.

2026-11-04 参考调度分层 → WS63 条件收集/r1 执行候选：在本机实际counter、
LLCP taskclock和统一PHY预算之上，service_timing adapter绑定完整单SDU到目标组，
复制/发布后复核收集截止，复用任务装配池与绝对wake。A8/R6、2ms源相位仅隔离
实验，时间误差界未验证，不提升Hi3322/3372静态结论为硬件通过。200/201主机、
135工具、两候选SDK及legacy基线构建通过，真机待软件提交后另测。实际实现位置、
来源区分、哈希及未知项见service-timing.md；业务AUTO/更新/多SDU及M0～M5继续。

2026-11-06 本机提交通知消重候选，参考边界继续分开：

| 参考/证据类别 | WS63设计选择 | 实现及验证位置 |
|---|---|---|
| Hi3322既有任务消息分发与credit/资源退休分析；不证明WS63调度时延，也没有相同dirty位消重的直接证据 | 保留任务上下文和真实完成归还credit，只消除已被同步flush处理完的公开提交唤醒 | ws63_native_work.c、ws63_platform.c、audio_entry.c；submission-wake-drain.md |
| WS63直接源码调用链：公开提交notify后，同一post flush，旧dirty/EventRead仍可再kick | 原子空队列检查仅清submission位；其它通知及timeout/bootstrap保留，重入/STOP/代次边界仍受原所有者约束 | 真实work及core/platform/session模型，最终ELF FUNC调用边；硬件收益独立验证 |

这不是移植Hi3322内部字段/优先级或把静态库分析当硬件成功。默认关闭候选不改变空口结果、
TX_UNCONFIRMED或M0～M5验收，不据post减少填充未知的业务响应/时钟/租约上界。

e70f722b本机硬件续证：两角色ON加同映射重复、再返回OFF，每轮真实源约60秒，
submission原因清位及空旧wake跳过均触发，正常资源0/credit2。但ON仍有Host迟派发24、
正式回调本地cutoff超差1519及原生RX错误145，重复/交替结果有波动；保持默认OFF，
不授予可靠响应界或AUTO。原生安全退休36000与公开下交前过期11、正式交付35819分账，
TX仍UNCONFIRMED。具体源码/固件/原始日志/两处分布/反例和复现见submission-wake-drain.md
及submit-drain-hardware-evidence-20261106-r1。此为WS63直接实验，不是新Hi3322/3372
硬件或静态字段语义证据；继续保留参考分层与本机独立验证的边界。

2026-11-06 本机准入边界修订：CLOCK采样TIMEOUT在原生SDU接受前，不套用Hi3322
DONE/flush/资源退休解释；本机新增CLOCK_SAMPLE真实应用结果及原始码/SDU deadline
分账。Hi3322仍仅提供提交、退休、空口结果分层参考，未移植其时钟/字段ABI。实现、
原v0 expired解释纠正、主机/SDK及未测边界见tx-admission-results.md；不宣称质量改善。

ec9e28d8 WS63两映射续证：T301真实本地CLOCK_SAMPLE12与公开failed12一致，原生
23996安全退休及正式RX23826分账；交换映射CLOCK未触发。阶段栈最高3764/8192、
所列资源0/credit2不掩盖Host late5/app超差453/native错157及原FAIL。first4本地时间
包围仅条件支持优先查latch预算耗尽，未捕获失败寄存器，不推广为Hi3322字段/时钟规律。
源一次START对齐与后续持续跟踪也继续独立核查；具体证据/哈希/未知项见tx-admission-results.md。

2026-11-06 本机clock-failure-capture默认关闭软件：使用WS63既有粗时钟事务，捕获
真实读取的initial/last及最多256次poll和本地阶段；不移植Hi3322时钟单位/字段，不扩大
限制或从静态库推出完成/空口结果。软件与原FAILED重审计、OFF字节对照及待测边界见
clock-failure-capture.md；在直接WS63硬件证据形成前，原latch耗尽推导不升级为定论。

176b118d WS63本机续证：两映射实际源约60秒，T301两条保留CLOCK现场为256次末读
请求位仍置位，同板包围76/71μs、小于既有1000μs门槛；只证明这两次软件轮询预算先
耗尽，其余14次无寄存器，交换轮未触发，不借Hi3322单位解释其完成时刻。下一步使用
本机同一事务的绝对预算设计，继续独立验证IRQ/所有者/窗口和失败出口；不套用Hi3322
TXDONE/FLUSH或任务调度上界。正式23758/消费23740、资源0/credit2与Host late41/
native错180及原FAIL同时保留，见clock-failure-capture.md和硬件索引。可靠响应/时钟
预算、业务AUTO/正常更新与原M0～M5仍未完成，参考分析不代替WS63硬件验收。

2026-11-06 WS63本机续修：针对两条直接latch耗尽现场，新增默认OFF的TX同一次请求
时间guard继续路径，capture2/policy1；不移植Hi3322/3372时钟单位、优先级、寄存器或
硬完成上界。首256次、1000μs最终跨度与参考/收集/资源守卫保留，4096仅故障有限调用数。
新增completed/usable/最终SDU发布分账及first4按值记录，对应参考的分层思想，不把
可用取钟当资源退休或正式应用接收。239/240模型、219工具和两ON SDK仅软件结果，新
候选硬件未测；详clock-acquisition-budget.md。源持续相位、Host响应、AUTO正常更新和
M0～M5继续；不以这条独立取钟修复解释原生RX或播放时钟。

76042316 WS63真实续证：T3014次同一请求继续后采样可用，但逐票据核对全部在SELECT
错过收集窗口，未进入原生下交；另三端未触发。再次验证参考分层的必要性：本地取钟
completed/usable、SDU接管/退休和正式应用接收不是同一成功。正式23809/消费23791、
资源0/credit2与Host late23/native错164/原FAIL独立保留。接续核对本机源相位、SDU/group
身份和投影，不借Hi3322/3372单位或表项跳过此问题。有限采样198～389μs不作物理时钟/
IRQ保证，候选默认OFF，详clock-acquisition-budget.md及硬件逐票据r2校验。

2026-11-06 本机ROM继续复核：首次就绪轮询后还独立读取最终coarse；这来自WS63固定
ROM，不来自Hi3322/3372字段或单位。默认OFF policy2/capture3仅对TX继续路径补此读，
保留ready/last，最终忙则拒绝，普通RX/启动保持旧对照。请求mask用同版编译器C夹具
交叉核查，不按定制指令的普通AND助记符猜测。静态/模型/SDK结果及未测边界见
clock-readout.md；不能据独立最终读证明异常根因、采样物理误差或对端正式应用成功。
后续仍以本机正常协议、所有权/credit和M0～M5实测为准，参考库不代替这些证据。

a0899e64本机续证：两映射完成，T3017次继续得到可用采样，保留4条ready/final完全
相同且同票据仍SELECT拒绝；未证明独立最终读解释投影异常。普通角色未触发，不称
机制或业务成功。正式23800/消费23782、资源0/credit2与Host late25/native错167/原FAIL
分开。接续核查本机原生Controller读钟上下文及能否复用已有调用时间对，不借Hi3322/
3372时钟单位或静态调度表猜测误差/唤醒条件，也不把ACB observed当无线事件时刻。
候选默认OFF、M0～M5未完成，详clock-readout.md和本机原生调用边/硬件索引。

2026-11-06 Host周期交付接续：本机8781cb88的同post证据同时有进入前失期和guard内
跨截止，不能借Hi3322静态“控制消息入任务”推导WS63的CPU/WCET或播放同步已完成。
control-delivery-checkpoints.md沿用分层和减少额外等待原则，在真实LLCP/parent-auth
完成后复用原有guard；未更改帧/SDU/group周期、聚合、60ms缓存或无线表，也不移植
参考库的内部偏移/时钟单位。前缀BUSY必须等正常控制应用STOP/configuration，不能
提前pump公开回调。261/262模型与OFF等价是本机软件证据，后续两板仍需独立正式
交付/期限/资源和校准误差核验，不能用Hi3322静态分析或本机短测最大值批准AUTO。

2026-11-06 任务响应优先级隔离候选（response-priority.md）：Hi3322控制消息复制后入队
的既有静态证据只支持分离ISR与任务处理，不能提供WS63优先级或响应界。本轮Host2/
relay3选择依据WS63真实T301调度窗，未套用3322/3372任务字段、定时器或Host/HCI单位。
无线事件组/SDU周期、帧长/聚合、A/R/FT、收集与60ms消费预算均未改；已见G301本Host
前序工作不因relay更高就被证明解决。实现为默认OFF创建策略、实际优先级核查，264/265
模型/213工具/四SDK仅软件证据，实际两板待独立测试；Host/物理时钟可靠界仍UNKNOWN。

54caec1a上述2/3实验已两映射实测并返回11/25：ON Host迟派发比前序少，但native错误
合计更多；同G301/T305返回OFF与ON正式RX合计相同，旧OFF与返回OFF也明显波动。
只能支持分开核查Host和底层任务服务，不能把Hi3322异步设计或WS63一次短测转为优先级/
时延保证。原始/阶段对账见response-priority.md及hardware索引，未以参考库解释未知RX位。

2026-11-06 周期身份运算优化（periodic-identity-cost.md）：依WS63实际BN1/39位counter
和既有标准字段范围，只减少宽数学运算；与Hi3322静态帧时长、SDU周期、事件组及缓存
四层分离原则一致，未套其Host/HCI单位或任务策略。无线/周期/聚合/缓存未变，未新增
编解码。900000独立比较/199实际编译布局及实际ELF分支只是数学/指令证据，硬件尚待测；
Host/物理时钟可靠界仍UNKNOWN，不据此授权AUTO或假定端到端时延。

14f4be922上述WS63数学候选已两映射实测：23780正式有效PCM、23762数字消费、
27完整Host迟派发/191原生错误描述符/514有效回调超本地2ms，正常24006安全退休仍
UNCONFIRMED、资源0credit2。首4调度窗同时保留Host已执行与timer/桥接等待两类；
数学等价或Hi3322分层设计不证明这些等待已消除。全部消费本地缓存观察最大62479us、
计划消费迟到1978us仍不是跨端时延界。未新增3322/3372静态/硬件能力结论、未改周期/
聚合/缓存/编解码范围；Host/物理时钟证明、业务AUTO正常更新及M0～M5继续未完成。
后续按periodic-identity-cost.md的时间预算/原因/显式策略边界接续，不套参考库字段单位。

2026-11-06 本机时间预算接续：用WS63现有completion轴/序号cursor与相同D>H+E公式
贯通service判定、首帧/重新预缓冲及新的只读任务窗口查询；查询本身无载荷/资源授权。
这落实帧/提交/无线组/播放缓存分离，不引入Hi3322/3372字段单位或其未知同步算法。
50000独立算术对照、301交叉边界和264/265模型、两SDK只是本机软件证据；查询无生产
调用者，旧迟帧策略仍保留。本轮无硬件实验，不称改善时延或默认可交付超cutoff帧。
后续按receive-budget-timeline.md显式接入策略并保留协议超差；Host/物理clock可靠界及
AUTO/正常更新和M0～M5保持未完成。

2026-11-06 v3完整迟派发组件策略：沿用Hi3322参考的分层/任务交付原则，但依据WS63
本机已完整帧与绝对播放预算判定，不移植参考库时钟单位、偏移或未知播放算法。
HOST_LATE/原cutoff与正式内容有效性独立，未知query错误保存资源与超差，credit仍与
TX安全退休分开。265/266模型和默认SDK只证明本机软件，真实owner/成对语义/新分账
尚待接入，无硬件改善结论。后续按late-complete-policy.md门槛实现并两板验证，不用
参考静态分析或本模型给Host/物理时钟proof，M0～M5/AUTO/正常更新继续未完成。

2026-11-06 complete-late真实owner软件接续：落实任务交付/分层期限，保留原协议cutoff
与内容可用性分账；基于WS63本机既有绝对播放轴，不套用Hi3322/3372字段、时钟单位或
未知播放算法。显式H/E、两端版本、owner代次/安全/STOP复核及query/copy/formal三处
重查只证明本机软件契约。266/267模型、231工具/四SDK不是Host WCET或物理clock界，
也没有新的参考库硬件结论。下一步实际两板交替对照，未改变无线表/聚合/60ms基线；
AUTO/正常更新/M0～M5继续未完成，详late-complete-policy.md及late-owner软件索引。

800d2edf本机owner两映射OFF/ON交替实测：49完整迟帧保留并正式回调，原HOST_LATE不改；
ON正式/消费23765/23746，OFF23778/23759，native波动与ON更高的源job超预算均保留，
不能把Hi3322任务分离建议或本机保留内容当作传输/同步改善。TX48014安全退休仍
UNCONFIRMED，资源0credit2；没有新增参考芯片硬件或完整播放算法结论。下一步按
late-complete-policy.md补有界v3消费关联及本机Host代价证据，不套参考字段单位或用
3ms/E0条件签业务planner。AUTO正常更新、安全/恢复/SLE/长测及M0～M5仍未完成。

a1fca2df本机v3副本退休/消费验证：50次实际consume返回与5个同身份晚期样本分开报告，
仍保留原本地cutoff超差和未知物理clock界。参考库的任务分离/释放与通知分离原则没有
被拿来证明本机播放算法或WCET。新的本机同SDU冻结窗显示timer→enqueue等等待，
单窗仍非CPU/唤醒因果；ON源job超预算更多的反向证据保留，不移植参考优先级/字段。
06468b17修未来采集复位边界而非标准线上语义；旧失败不重判。后续继续本机Host接入/
同身份采样审计，AUTO/正常更新及M0～M5未完成，详late-complete-policy.md和硬件索引。

2026-11-07 持续供给参考落地：Hi3322完成消息/任务处理仅作分层参考，不证明WS63的
完成唤醒时限或自动续发。当前本机source flush静态有第二遍完整core poll；TX/control
专用候选保留正常session/security及ready RX/sink/同步full fallback，不改原生退休和
credit，也不在ISR调用FSM分配/互斥入队。276/277模型、241工具、四真实SDK已通过软件
阶段；实际CPU/等待、正式交付和RF效果待两角色交替硬件。映射、精确入口、基线及
证据见submission-wake-drain.md和tx-flush-evidence-20261107-r1；不是Hi3322硬件结论。

2026-11-07 本机WS63 RX签名补证：502efc92两角色记录196个错误，8001/8008/a000分别
125/65/6；数字为RXPD+2现有DONE+拒收mask，不是Hi3322命名后的CRC/MIC，也不是
TXPD+0x08 bit13的TXPLD_FLUSH。本机process_rx_desc_isr有bit0提前释放和mask错误记录
两个路径；Hi3322错误/完成分层只作设计参考，位号/单位不移植。正式交付/消费/TX资源
继续分账；T305无native错误仍Host迟53，下一步仍需本机真实Host调用链证据。精确库/
对象/调用偏移、原始分布与限制见native-rx-events.md和rx-status-hardware-evidence索引。

2026-11-07 参考分层在WS63的有限实测：933b907a的两角色正常加密定时两流中，
2412 TX实际安全退休/取回而公开结果仍UNCONFIRMED；2380正式有效回调和2348sink返回
单独对账。每STOP暂停TX/take完但保留ISO，最终RELEASE才核原生描述符/缓冲及材料退休；
不把Hi3322“共同回收流程”或其flush位名移植成WS63的空口成功。新周期观察v2从接受
START请求开始计数，覆盖pending START RX；首次Host可用性与稳态H仍分开，不能从静态
复制入队行为推出时延。真实WS63结果/源码/固件/限制见timed-restart.md硬件节与相应
hardware-evidence；Hi3322/3372静态表和算法仍只是参考，本轮没有它们的硬件验收。

2026-11-07 b0e2966b的WS63实测进一步区分任务接口与时间边界：两映射中6次真实START
result到core完成入队39～46us，另两次仍等实际sink；这不是Hi3322完成机制的硬件证明。
旧endpoint的start_us在事件/水位输出后，较core完成晚约15ms，不能用其推定wire延迟
或完整Host算法。实际WS63 ELF的osal_printk有ConsoleVprintf/UartPuts/UART同步路径，
后续优先冷输出并明确真正callback入口、pending START的RX deadline所有权；不能因
参考库也复制入队就签H/E或宣称端到端时延。两板2368正式回调、2332sink、2406安全退休
UNCONFIRMED及原FAIL分别保留，详timed-restart.md与start-commit-hardware-evidence。


2026-11-08，持续参考追加（接续23c62438；不改变Hi3322静态证据等级）：

| Hi3322证据 | WS63设计选择 | 实现位置 | 实际验证/未知 |
| --- | --- | --- | --- |
| 完成/credit归还、ISO释放与disconnect报告各有路径，不能相互代替 | 更新提交、控制ACK、异步arm、生效回读、旧引用退休及current发布分层；错误retained不能重试/强清 | core/audio_iob_update_owner.[ch] | 408/409主机模型；本机原生后端与两板0x25/26仍缺 |
| 音乐/通话参数表与帧长/周期分开，静态表不证明运行效果 | 复用既有planner/labels/update_prepare；约定生效不改PCM帧长或r1掩盖迟到 | 同上及audio_iob_update.c | 没有更新能力声明、MCS/周期/时延硬件结论 |

未把Hi3322完成位、计时单位、内部偏移或静态成功路径直接套到WS63。当前本机
set_param空返回与update_sed初始化写入来自pinned WS63实际对象，详iob-update-owner.md。


2026-11-08 WS63本机接续：nativeLLCP token在原FSM publication保存，ACK派发复制原值，
控制租约释放与TX quiescent分开；不把Hi3322 HCI completed-packet语义套给WS63控制
报文或IOB SDU。peer拒绝因标准报文无本地事务号只记候选，保持未知。实现/主机409/410
模型/实际ELF调用边见llcp-tx-identity.md；两板0x25/26/原生安装/安全连续性仍未证明。

2026-11-15持续参考：

| 参考证据等级 | WS63设计选择 | 实现位置 | 当前证据/边界 |
| --- | --- | --- | --- |
| Hi3322静态完成/回收及异步事件分层，不证明WS63 ABI或Controller已静止 | 原SM交接后新增精确加密HCI命令/定时器所有权；回调≠原free完成，命令退休≠加密成功 | platform/ws63_native_hci_owner.c、ws63_native_hci_timer.c；security_hci_evidence.py | 本机Host/Common/Controller哈希复核；119c03→1c03来自WS63字段/指令，非复制Hi3322位号。543/544模型；新硬件尚未执行 |

Hi3322/Hi3372的ISO completed-packet计数不能用作本次HCI控制命令结果判据。
没有据此证明WS63的Controller/hash/internal-event生产者停止，secure recovery
限制保持。原16b2范围/高stereo5ms目标及全部未修订M0～M5门槛保留，详
security-command-queue.txt，原始本机对象见abi-security-hci-owner-20261115-r1。

2026-11-15 bf1e本机硬件接续：两物理板G角色各真实119c03命令1/退休1、timer2/
退休2，T该类0仍未覆盖；1203正式PCM回调/消费、原整体FAIL保留。
Hi3322资源退休≠协议/应用结果的分层继续采用，不把其位号、ISO完成计数或时基
套给本机HCI。WS63静态新增1c05/1c06/1c07入口40函数见abi-security-hci-peer，
只作为下一适配依据，不是T实际执行证明或Hi3322硬件结论。详security-command-
queue.txt；secure recovery、Controller/internal-event/hashfence及原M0～M5仍未完成。

| 2026-11-15参考级别 | WS63选择 | 实现 | 验证边界 |
| --- | --- | --- | --- |
| Hi3322静态资源退休与协议结果分层；非WS63身份或全恢复证明 | 在既有8+8票据上按START/REPLY/NEGATIVE/QUERY精确分类，保留原free/token/取消契约及secure-recovery禁用 | ws63_native_hci_security/owner/timer；security_hci_evidence instrumentation2/observer3 | raw/normalized/metadata及SM生产者由本机45函数ABI核查；四类模型与工具验证，候选实板尚未执行。query是boot-global，report generation不是逐命令身份；0类计数不充覆盖 |

2026-11-15 6e56本机两角色实板接续（不升级Hi3322证据等级）：START2、positive
REPLY2、boot QUERY4真实命令及timer安全退休，NEGATIVE/自然timeout未覆盖。1197
正式PCM回调/消费，18尾帧正常排空；仍3补零/3原生错误、原总FAIL保留。只证明WS63
选定正常路径资源专项，不证明Controller未来producer/hash/旧事件fence或安全恢复。
Hi3322完成/回收分层仍持续参考，位号/ABI/ISO计数和时基均未直接套用。原始194SHA
及实际源约3s/无校准E2E边界见security-command-queue.txt；完整M0～M5仍ACTIVE。

| 2026-11-15 reference → local evidence | WS63 implementation choice | Implementation | Coverage boundary |
| --- | --- | --- | --- |
| Hi3322 copied-message/task/free layering remains an engineering reference; actual12B envelope/cancel ABI comes from pinned WS6349-function audit | Share20 SM metadata tickets with internal type162, retire only after producer and consumer/cancel return; use native NULL handler to release both copy and envelope | ws63_native_security_queue.c, hci_event_evidence.py, AUTH-only SDK wrap | 547/548 models,976 tools; software candidate, no new hardware yet. No Hi3322 offset/timer copied, no Controller/future callback fence or secure recovery claim |

2026-11-15 6e40 WS63本机接续：正常两角色302 internal事件复制载荷/信封退休，
consumer tid15与SM一致，cancel0故取消修复仍仅模型。原生外层FSM list node在
callback之后由dispatcher另行free，本步未钩其free，不宣称整个内部队列或未来
Controller/hash生产者fence。1202正式回调/消费、19尾帧排空；补零1/原生错误1和
原control总FAIL保留。Hi3322复制/回收分层只作参考，真实ABI来自本机49函数。
证据hci-event-hardware-20261115-r1（199SHA）；secure recovery/完整M0～M5未完成。

| 2026-11-15 reference → WS63 evidence | Choice | Implementation | Verification boundary |
| --- | --- | --- | --- |
| Hi3322 callback/completion does not establish storage retirement; WS63 Common52-function ABI supplies exact20B payload+4B prefix/free order | Reserve the same native24B node before publication, retain immutable ticket until exact original free returns; shared20 metadata, no PCM/credit growth | ws63_native_security_queue.c / ws63_native_free.c / explicit node1 evidence | 547/548 models,985 tools,8SDK software; original timer-audit refusal/red/fixture failures retained. No new hardware yet; Controller dts_free/ROM KDF/future producers remain separate, secure recovery disabled |

2026-11-15 872本机正常实板：302选定原生FSM节点实际free返回，1200正式PCM回调/
消费、20尾帧排空；仍3补零/2原生错误及原总FAIL。Hi3322回调≠存储释放分层继续
采用，实际24B前缀/字段/free来自本机52函数。此结论不覆盖所有原生队列、取消/
地址回收抢占、Controller dts_free/ROM KDF及未来消息。208SHA见hci-node-hardware；
完整goal、secure recovery、高stereo5ms/低时延/AUTO均未完成，未新增Hi3322硬件结论。

| 2026-11-15 reference / local evidence | WS63 choice | Implementation | Result and boundary |
| --- | --- | --- | --- |
| Hi3322 completion/storage separation remains reference; actual address lifetime derives from WS63 native allocator plus forced-reuse model, not Hi3322 offsets | Transfer address at native free entry, retain FREEING/token/pending until actual original free returns; never keep dangling address as a new-object identity | ws63_native_security_queue.c / ws63_native_free.c, source1459c813 | 547/548 models,985 tools,current2SDK; two-role normal hardware302 selected actual frees,pending/fault0. Forced reuse/cancel/OOM model-only; no Controller dts_free/ROM KDF/future-producer fence |

1459正常本机1200正式PCM回调/消费、20尾帧排空；3补零/2原生RX错误及原两轮总FAIL
保留。实际源约3s，无校准E2E/交付率/长测/安全恢复声明；高stereo5ms/AUTO及原
M0～M5不缩减。证据hci-node-recycle-hardware-20261115-r1，不新增Hi3322硬件结论。

| 2026-11-15 reference → exact WS63 ABI | Choice / implementation | Validation boundary |
| --- | --- | --- |
| Hi3322 asynchronous completion/storage separation is reference only; WS63 ROM dispatch/table and native tag cancel now independently audited | audit_crypto_producers.py distinguishes RAM80B/ROM AES64B, owner notification vs self kick by destination/payload and task/message free order; reuse strict ELF reader | 998 tool tests and both saved1459 ELF initial tables; no live branch, cancel/engine/future fence, secure recovery or Hi3322 hardware claim. Details child-crypto-observation.txt |

| 2026-11-15 evidence → WS63 repair | Implementation | Verification / remaining boundary |
| --- | --- | --- |
| Hi3322 resource/result separation remains reference. WS63 ROM AES already allocates message before publishing; WS63 RAM hash original order can free a linked object on message allocation failure | AUTH-only ws63_native_crypto_publish.c preserves native80B/1B/tag/callback, obtains message before list publication; weak pinned alias covers both original callers | Minimal old-order red plus actual-source failure model548/549,1001 tool tests,3SDKs; default strict image equivalence. No native-binary/hardware OOM, cancel/engine/future fence, secure recovery or Hi3322 hardware claim |

2026-11-16 同步封装参考接入（接续36a568b6，goal仍ACTIVE）：

| 直接证据 / 未证明项 | WS63工程选择 | 实现及验收位置 |
| --- | --- | --- |
| 固定3322 `2f8226b9…`、3372 headset `79ff4ed4…` 镜像及完整主段重新匹配；filler/caller/PD范围内实际存在长度+H、目的P+offset-H、PD地址>>2 | 借鉴单一封装责任及完整长度/地址流程；不移植字段偏移/地址单位，不将H2/H5映射为周期/非周期 | 复用 `audit_radio_reference.py --schedule` 的固定身份/完整区间/指令锚点；原始结果 `envelope-radio-reference-20261116-r1/result.json` |
| H5还操作其他字段；标准两字节头不含后续SDU编号/24bit时间偏移；尚未闭合参考库模式选择与标准版本 | 保留当前WS63 purePCM入口、align4及真实退休，不注入推测头/skip2；当前非周期/额外分片能力不得因静态编码存在而开放 | `tx-alignment-evidence.txt` 第三小里程碑维护TX→RX责任表、模型+7与native L+MIC的差异、既有planner/periodic/播放轴接入 |
| 本机原厂prog_tx_node之后仍由START程序设置SED22，早期layout不是最终安装证据 | 仅新隔离诊断开关下有界保留首TX构造快照和post-original-START读回，同一owner/票据/几何；SED密钥/IV区域不读不打印 | `ws63_native_tx.c` / `ws63_native_iob_config.c` / `ws63_pcm_layout.c`；分析器独立检查数据完整性、PD长度、同布局载荷、SED22及缺证据，不能替代正式应用交付或RF成功 |

本节不新增Hi3322/Hi3372硬件结果。WS63头的实际生成层、标准模式映射、完整
airtime安装一致性、真正多片/非周期、AUTO与高格式/低时延及M0～M5未完成；
原错误和安全恢复guard不变。软件构建与实板结果在原TX说明后续分账记录。

2c2c86c3 WS63 publication repair hardware follow-up:3 attempts, one pre-auth
parent failure with G retirementUNKNOWN, explicit physical-reset retry and two
completed role trials.1204 formal/consume,21 tails and302 HCI node frees;
original FAILs retained. This does not prove actual RAM/OOM/cancel/engine/future
retirement or add Hi3322 hardware evidence. See child-crypto-observation.txt.

2026-11-16 参考封装机制的WS63实板落实（固件fc639e1d）：保留纯PCM/单一原厂
构造层，新增实际安装快照及共同event/map/counter关联，四轮地址对照已执行。
A四方向直接捕获P-2=4800并在相同包RX重现前缀+318B；B四方向320B匹配且首
正式回调SAMPLE独立一致，合计1199有效交付/内容消费。Hi参考H2/H5及>>2没有
移植，WS63头生成仍UNKNOWN；不据此改PD长度/PHY+7或注入头。B仍4补零/3
native错和全部原FAIL，2414总TX安全退休都UNCONFIRMED。参考中“回收与结果
分离”在真实对照中保持，非Hi芯片硬件成功或WS63完整协议/时延/恢复/AUTO/
M0～M5通过。细表、有限开销/实际源时长、误差和剩余边界见tx-alignment-evidence.txt。

| 2026-11-16 reference → WS63 actual implementation | Choice / location | Actual result / unresolved boundary |
| --- | --- | --- |
| 3322/3372完整长度/起点/PD责任链的参考，不能据H2/H5推模式或移植>>2；WS63 fc对照证明旧P=B+2内容错位 | 在既有ws63_native_tx.h/c将owned块内align4/原P恢复设为正式默认，消除diag flag决定正确性的第一处不一致；build/profile/BOOT/analysis同一typed存储契约，保留EM源拒绝与安全退休 | 6d08：788/789模型、1161工具、实际C+原4构造器75场景35PD、9SDK；正式无捕获四轮2388有效回调/内容消费、39尾帧排空，2416TX全UNCONFIRMED安全退休；12补零/11native错误/2拒绝和4原总FAIL不改。SLE仅两角色服务/配置PASS，driver中断另记UNKNOWN |

本次将参考的“完整契约、单一责任及结果/资源分离”落实到正式路径和验收，不
新增Hi3322/3372硬件结论。WS63头生成和完整PHY+7模型仍未闭合；默认对齐不是
AES/所有硬件模式通用ABI。正式无捕获结果、此前诊断PD/SED及组合夹具各分账；
没有用参考H2/H5注入头、skip2或改PCM/时隙/缓存。范围见tx-alignment-evidence.txt。

| 2026-11-16 参考机制 → 当前WS63缺陷 | 实现选择 | 证据与边界 |
| --- | --- | --- |
| 3322/3372的业务/封装/长度/地址/PD分层提示须分开核算；WS63原native已证L+MIC，模型PDU+MIC却被同一buffer容量比较 | audio_iob_buffer_measure共享COMPLETE_PDU/SINGLE_SDU契约接plan/business/native translation；不改56B wire/PHY完整时间、不移植H或>>2；未知分片映射拒绝 | 788/789模型、1163工具、6SDK；全部75场景既有执行镜像的分配段重新编译一致，未计新QEMU。新实板尚待执行，冷记录不是PD/RF读回或AUTO授权 |

97edfeca本机两角色接续：新冻结记录明确native324/PHY模型331/可用容量1528，
与同一wire/map/boot关联后独立重算通过；1192正式回调/内容消费、20尾帧全排空，
1207TX安全退休仍全UNCONFIRMED。10补零/7native错/3拒绝及两原总FAIL保留，不将
参考的长度分层推成WS63头生成闭合或传输改善。普通GFSK新增只读--map重放入口，
独立重算map/双方UART，工具1164通过；原PSK --phy边界不变。详TX契约/length-budget
胶囊。没有新增Hi芯片硬件结果，也没有新高格式/AUTO/安全恢复/M0～M5通过声明。

| 2026-11-17 参考机制 → WS63责任核查 | 实现/观察 | 验证边界 |
|---|---|---|
| 3322/3372的PDU/group、适配body/SDU、head/地址/长度分层继续采用；H2/H5及私有PD单位不移植 | c4d33483复用现有RX-envelope，采首checked copy与native253..258的原始RXPD word14；只在既有Controller owner读取，固定480B，退休冷输出 | 827/828模型、1206工具、4SDK；两板角色交换28条实际记录中word14为完整253..258，排除字面8位组字段的用法，仍不证明头owner/标准SDU。1202正式内容消费与1210安全退休UNCONFIRMED分别报告；原control均FAIL |

实际来源、布局/模式边界、计数差额、未校准时间和证据路径见sync-frame-contract.md
最新节。不能用参考芯片的软件封装机制或本机raw covariance替代WS63标准字段读回；
本次没有新增Hi3322/3372硬件结果，M0～M5、高格式低时延和AUTO门槛不变。


2026-11-17 WS63前置区动态判别补充（参考芯片没有新增硬件结果）：

| 参考证据 → WS63选择 | 实现/实板证据 | 未完成边界 |
| --- | --- | --- |
| 3322/3372已核实软件H回退、填头、长度+H，WS63原构造器没有同样CPU写头；不能由此猜缺头 | b17fd794现有单一owner的2x4B非业务marker；固定ABBA两角色，构造/START/退休采样仍为marker，八块原字节恢复，首320B正式回调匹配 | 本次aligned/secure320路径不依赖前置旧值；未证明硅片是否读取/自动封装，H2/H5仍不映射成标准模式 |
| 参考完整封装责任必须落实，非以纯PCM成功替代标准SDU证明 | sync-frame-contract.md与prefix-marker-hardware-20261117-r1：2374有效回调/消费，原四FAIL、29补零/23原生错误及7credit拒绝全部保留 | 真正标准SDU身份/分段/拆头、周期交付与预算/实际AUTO仍需接续；不注入P-2、不改7B模型或放宽验收 |

本轮无Hi3322/3372硬件、无音频板RF、无校准E2E/高格式或长测验收。此有限判别
不作为其他可独立推进的M0～M5工作的长期阻塞，原guard与未完成项继续保留。


2026-11-17 STOP/RELEASE参考的WS63落点：保留同ISO重启时，新增媒体代次/回调发布前
复核子链路及private crypto健康。Hi3322既有STOP与data-path remove/release分离只
是语义参考，不证明WS63安全复用或尾PCM策略。WS63实际C反例/修复、counter连续性
模型、四SDK及未完成边界见secure-pcm-entry.txt；无新增Hi芯片或WS63硬件验收。


2026-11-17 WS63 implementation cross-reference (no new reference-chip evidence):
The previously pinned Hi3322/3372 complete data flow (business SDU -> header/
length/address -> descriptor -> retirement) motivates explicit ownership of ALL
fragments before completing one SDU. WS63 now has same-owner opaque native
submit_pair, atomic two-copy acceptance and whole-quota gating; actual C/Vendor
constructor tests plus codec/reassembly/core/sink composition. Source location:
platform/ws63_native_tx.c; tests/test_native_tx_pair.c and test_iob_pair_pipeline.c.
950/951 models,138QEMU cases/109PD; no board pair caller, no header/SDU/AES/RF
claim. Hi H2/H5/offsets/units not transplanted; current WS63 framing producer and
formal collection/aggregation remain unclosed. See sync-frame-contract.md for
independent evidence, fixtures, failures, budgets and actual boundaries.

2026-11-17 WS63落实接续：在既有同owner双PDU接受上，增加完整SDU接收时刻与固定
收集组/精确PDU counter绑定；实际C的双copy/发布都检查同一窗口，错过不改投新组。
这采用参考芯片“准备、封装/长度、下交、回收分层”的工程边界，未复制其H=2/H=5、
私有偏移、地址单位或定时常量。本轮没有新增Hi3322/3372镜像结论/硬件结果。
BUSINESS几何用共同TX/RX shape，wire PDU max不直接解释成每片PCM数据；收集参考
时间、native counter和全局音频序号分别管理。998/999主机、170 RV32组合/141原厂PD、
1221工具及四SDK验证见sync-frame-contract.md/pair-window-software-20261117-r1。
实际WS63头责任、RX标准身份、access-layer receipt及SDU聚合仍未闭合，不以模拟回调
或两片安全退休替代空口/对端应用验收；高格式低时延与M0～M5继续未完成。

2026-11-17 接续：将参考中“资源退休/credit与业务结果分离”落实到实际WS63 channel。
单片也记录SDU→PDU身份，真实take立即回收原生credit；pair须全部退休才一次公开完成，
UNCONFIRMED不变。生产聚合已替换host链夹具，并与实际native C/原厂构造器组合执行。
这不是Hi3322/3372私有头/状态位/枚举移植，也不证明自动重传或对端应用交付。
软件1009/1010模型、1229工具、170 RV32/141PD/40聚合及四SDK，边界与夹具纠正详
sync-frame-contract.md/sdu-retirement-software-20261117-r1。头责任/RX身份/板端pair和
其余M0～M5继续未完成；本段不增加参考芯片硬件结论。

2026-11-17 落实接续：完整SDU在Controller适配helper经唯一标准codec视图形成head与
借用DATA，再由同一native owner原子复制到已有align4块内，关联两次退休/一次SDU
完成。没有机械移植H=2/H=5、右移地址单位或参考定时常量；标准body head3不据此
解释参考芯片配置H，也没有向P−2填值。直接借鉴的是单一责任层、长度分层和所有权。
1053/1054模型、202 RV32/173PD/60完成、1230工具、四SDK详sync-frame-contract.md/
direct-sdu-software-20261117-r1；新helper未在板端启用，header/RX实际责任与PHY映射
仍未闭合，不作Hi3322/3372硬件结论，不减少既有M0～M5/高格式低时延目标。

2026-11-17 标准身份进入WS63已有重组器：参考芯片“封装/编号/描述符分工”继续指导
接口拆分，但本次直接依据为本机periodic measure/identify及实际C反例，不新增
Hi3322/3372位号或H=2/H=5解释。origin88/base98对应逻辑SDU5，不能将native计数/2
得到49作为正式序号；新audio_periodic_push_identified复用同池，验证标准SDU字段
与分片/身份几何并输出逻辑序号。四正式direct回调/sink及92 QEMU场景通过都不是
参考芯片或WS63空口验证。新增identity字段不沿用旧cross-call ABI，即使sizeof
未变；未解决Controller头责任/正常BN2或RX身份来源。证据sync-frame-contract.md、
rx-identity-link-review-20261117-r1；其它M0～M5不变，仍无设备/RF操作。

2026-11-17 继续落实参考芯片的“封装/长度/发送起点/描述符分工”：本机标准布局显式
建模后，唯一extent/shape结果进入WS63实际C BODY直提/原厂PD与RX身份，并用于业务
预算及TX/RX租约。没有把参考H=2/5或地址>>2移植；outer是否由WS63生成/剥离仍未知。
标准布局+MIC模型与实际原厂PD两类证据分开，QEMU不证明空口/AES。1447/1446边界及
DATA319资源witness证明软件接口已纠正，非参考芯片或WS63硬件验收。详sync-frame-
contract.md/layout-link-review-20261117-r1；正常协商/平台planner布局接入、实际头责任
和其它M0～M5继续未完成，本轮未操作设备。

2026-11-17 WS63实际采用边界（source842084e4）：
将“独立周期/时长、完整参数、实际安装读回、失败回收”的参考原则落实为当前owner捕获
原36B scheduler参数、租约getter及立即full geometry原语；字段由WS63原厂构造/API/ROM
而非3322偏移推导。18例实际C+原厂指令通过，es_dur_compute/事件屏障仍为夹具；四SDK
生产输入一致，但full API/getter普通SDK仍GC，未宣称未来切换/AUTO或无线通过。
标准封装92例只复核执行输入未变并复用，不据此声明硅片头生成者或加密端到端通过。
详native-update-install.md及geometry-native-software-20261117-r1；高目标及M0～M5未变。

2026-11-17 sourcef4d6b202进一步落实“完整安装/共享预算”参考：通过WS63自身固定ROM、
原厂API/共存消费者执行，查明full geometry触发共享es_dur_params及条件coex更新，
不能只观察本连接三个字段。120例隔离组合及18默认回归、1246工具通过；不套用3322
位号/时间单位，period25等原始分支值不变成音频能力。真实adapter/事件屏障仍未执行，
生产222输入未变，没有新SDK/板端/RF验收，正常AUTO/标准封装/M0～M5未关闭。

2026-11-17 source3ee4b9e3落地“安装前真实引用复核”：以WS63本机原始32B clone和
ROM查询证明调度副本共享配置，而非套用参考芯片偏移或假定snapshot独立。实际C几何
原语增加env7及三副本链检查；22例通过，旧不完整guard负对照FAIL保留。native字段
检查不替代共同target、map/安全/coex/Controller预留；normal full geometry/AUTO仍未
接通。HOST1061/1062、1253工具、四SDK与18/120回归均按各自范围记录，无硬件/RF结果。

2026-11-17 sourcee07c104f接续“完整数据契约服务预算/交付”的实现参考：没有复制Hi3322/
Hi3372的H枚举、私有地址单位或偏移，而是将本机标准C唯一周期extent接入WS63平台
业务planner，用同一DATA几何进入现有TX/identified重组/正式core及绝对sink组合。
参考机制→本机选择→位置→验证：分层长度/封装职责→显式布局value和每候选extent→
ws63_radio_planner + audio_iob_business + 原codec/service/lease→新增4正式HOST
回调消费组合、1067/1068主机/1256工具/四SDK；独立工具重算退休后固定记录。它没有
证明本机silicon填头/剥头责任，普通模式仍opaque、native/proof/AUTO门禁保留。
实际C+原厂PD旧组合因两个private头依赖变化，严格拒绝直接升级历史结果，原工具新
输入92例/96PD/60本地退休/24低层RX补跑通过；不是Hi3322实板或本机RF/加密验收。
原始失败/依赖差异/源码和固件SHA均在frame-planner-software-20261117-r1统一索引；
原高格式/低时延/AUTO和M0～M5继续ACTIVE，无设备操作，不变更P−2/skip2/PCM期望。

2026-11-17 sourcec8dd8657继续落实完整SDU→唯一codec→长度/起点→descriptor→标准身份/
重组→周期→消费的参考机制：原仅BN2 helper新增BN1同owner路径，完整320B DATA对应
323B BODY，prefix复制在align4块内，不按Hi3322/Hi3372私有H/右移两位推导本机ABI。
N仍只DATA，ordinal0只当前单SDU/group；opaque默认与封装责任未知保持独立。Host四
新增组合通过正式core/sink；新36 RV32实际C/原厂PD例有24构造、28本地SDU退休和16
低层RX，短/空SDU不冒充正式PCM。全部兼容回归共218/181PD，1099/1100主机、1259工具、
四SDK；source和精确固件SHA在single-body-software-20261117-r1索引17269项。
新wrapper首版嵌套IRQ影响观测语义的负对照保留，改为短锁freeze后原primitive实时复查，
没有复制参考库动态逐帧分配，也没加大队列/credit或移动r1。软退休仍UNCONFIRMED，
与air/peer正式交付分开。silicon自动封装/剥头与真实receipt/线上身份尚未证实，普通
模式不调用新helper；无新设备/RF或Hi3322实板结果，M0～M5/高格式低时延/AUTO不关闭。

### 2026-11-17：完整SDU接入时间不可被Host等待改组

| 证据性质 | 参考/WS63设计选择 | 实现与验证 |
|---|---|---|
| 已有Hi3322/Hi3372静态证据 | 编码帧、SDU提交、无线组与播放时刻分层；任务消息与完成不等于空口/播放成功 | 保留前述固定镜像身份，不据此推断WS63私有字段或物理时钟界 |
| WS63实际源码与可执行反例 | 完整SDU首次adapter claim先于取时钟；后续工作不能改派到另组 | ws63_service_timing_submit + collect_assign_received_origin/cutover，复用原投影；旧实际C反例FAIL、当前PASS |
| 工程契约与有界观测 | 本地claim不是public接受/生成/native发布；entry已晚与clock返回时已晚分别统计 | 原4+4记录、显式omitted、退休输出和独立复核，不加pool/task/credit、不逐帧打印 |
| 未验证 | 标准接入层物理边界、silicon头自动生成/剥离、真实线上SDU身份与板端时延 | 无新RF/设备操作；不能由参考库H2/H5/地址右移或该软件反例宣布硬件标准链完成 |

source `87bfb07278bcc34dac96910450c4606d2ea866b5`。1100/1101主机、1267工具、四SDK/426源匹配，
未新增QEMU；旧218例/181原厂PD只保留为上一里程碑证据。真实协议/高格式低时延/AUTO/
M0～M5目标继续；未将此改动当作298/300、UNKNOWN、补零、安全或长测的修复。
统一证据`received-sdu-software-20261117-r1/index.json`：5840项，SHA256
`1fccf96cbeb518d9e1b4b553a5b304851baa72710622617c447ed5cd10c1c9f7`。

### 2026-11-17：参考机制落实到WS63原厂计数指令验证

沿用既有Hi3322/Hi3372固定镜像的“封装、长度、描述符、SDU/事件身份分层”证据，
没有移植私有H/偏移/单位。WS63新增原cal_basecnt/get_base实际RV32执行，单段与两片
原C sender/codec/PD/拆头重组/退休组合复用；raw输入/返回/PC由独立oracle核对。
同一BODY两片ordinal0/0、PD低5位0/1，证实本软件组合不能把两者混名；不命名未知
硬件字段。Host type164所选ret stub也不能替代标准SDU解析/正式应用交付。
104例/80PD、416 helper调用、64边界执行、1270工具；env/SED及外围仍夹具，无新
SDK/HOST全套/HIL。真实头生成/剥离/线上身份仍未证，普通BODY/AUTO不因此启用。
source `8e6a3702d5469f894f8b42d27c18c01bd850d40f`，证据`native-counter-software-20261117-r1/index.json`，
3163项，SHA256 `53e199998bb45109faaa3bf4dfead8c20be81c6461b813af40cc29e2fbeeb759`。完整PCM/高格式低时延与M0～M5仍ACTIVE。
