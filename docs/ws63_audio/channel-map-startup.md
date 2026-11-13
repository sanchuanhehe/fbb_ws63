# IOB OPEN与父连接信道图：首事件证据

当前索引（2026-11-13，复核 HEAD e8b8e3aa0）：本文下方按时间保留首个观测里程碑，
其中“下一阶段/尚未完成”是当时状态，不覆盖后续已完成工作。首事件观测提交
9898703c，首事件完整reservation绑定/最终屏障b6c2d2e，可信初始父MAP正常事务
2fa777b2；各10轮交替空ISO矩阵及4266事件证据见initial-parent-map-contract.md。
最新e082c8d5两角色空ISO及320B/10ms短测的首8/live图/readback/退休结果见
native-event-retirement.md。原ea9缺证FAIL仍为FAIL/UNKNOWN；没有追认原轮通过。
未提交TX drain候选不属于这些硬件结果，也没有重新烧录。完整PCM、安全、恢复、
AUTO、校准时延和长测仍未完成；不能以历史文档中的待办重新启动同一观测工作。

本次只读复核结果保存在artifacts/ws63-audio/channel-map-current-review-20261113-r1：
原矩阵索引1240/1240、最新六轮硬件索引631/631 SHA匹配；当前工具重放原20轮
矩阵及e082两角色空ISO、两角色320B PCM的live-map证据均exit0。没有改写任何
原control-result，尤其PCM总体FAIL和旧ea9缺证FAIL保持。复现命令在review.json，
只读编排在/tmp/ws63-map-current-review.py；没有为这次文档复核烧录、复位或新建
硬件通过项。当前工作区另有5个TX drain相关源码候选，未纳入上述已测版本。

2026-11-12，工作基线ea9ddaa93。检查Git、所有构建/采集/烧录/OpenOCD进程：均已
退出。原.gitignore及20个tools/iso_probe文件保持无关、未暂存。M0～M5继续ACTIVE。
本问题优先于新的320B/10ms PCM验证，不修改缓存、r1、2ms、credit或无线时隙。

## 原始失败复核

四轮control-llcp-token-{ssap,iso_lifecycle}-g{305,301}-20261108-r1全部已结束。
前3轮原始PASS；第四轮空ISO/G301原始FAIL，两端本地checks全部true，唯一总体
不满足项configured_channel_pair_matches。相同56B OPEN的instant48820、group80、
event46；READY中的G301 plan map=0300fcffff7f80feff0f，T305=0100fcffffffffffff0f。
两端sample2 wire_map=0200b8ffffffffffff3f、sed_map=0100fcffffffffffff0f、revision1、
instant38320；G的queued1/refreshed2/pre1/effective1/acked1，T的late1。父map到child
instant相距10500tick=1.3125s。真实UART、固件SHA和原结果没有改写。

这些直接证据只证明plan快照不一致。native_channel_work重新捕获parent/translate并
覆盖plan；实际native start又按完整reservation调用event_map并写config/LM/SED。
因此“首事件前收敛”“启动窗口错图”“持续错图”仍不能由旧日志区分。旧构建
没有service-channel首事件输出；新独立工具对旧日志给initial_plan_map_match=false、
其余live身份UNKNOWN、证据完整性false，不删或放宽原READY pair检查。
证据artifacts/ws63-audio/channel-map-original-failure-review-20261112-r2.json。
尚未把这一轮叫成验收器误报、空口错图或持续不同，也没有以一次valid RX作替代。

## 观测实现：不改安装策略

复用native_iob_config现有map_status/startup[8]。每个真实通过原native skip/stop门控、
成功完成map选择和预安装的回调保留：原生counter、相对本installation的ordinal、
local原值/归一fine、实际交给event_map的local begin（coarse减1tick）、条件投影remote
begin、选定revision/effective、reference seq/age、完整guarded span及native返回值。
前8记录、最后一次事件、最多8次revision/instant/map变化各保留前后相邻实际事件。
记录selected SED与原生函数返回后的实际5个SED半字readback、LM一致性及控制位检查。
原SED140高位是控制位，实际map输出掩去该位，不能把它当第77个信道。

首8之后不变的事件是明确的采样尾部；events/ordinal显示其数量，不伪称每帧存档。
每次map身份变化必须进入独立8槽journal；changes=kept+overflow，满后继续有界计数，
不阻塞或改变协议，观察失败。每次被观察的native返回/readback异常都有invalid计数，
即使不在首8或变化槽也不能被末次成功掩盖。saturated/overflow/缺行均不能判通过。

本地installation单调号只隔离观测所有者，随实际配置结果保存到build；退休报告
核对该号，不能把相同父generation、重用handle/slot的下一child记录贴给旧epoch。
它不进入线上报文、不授权原生资源复用；原生命周期/代次/安全/资源门槛保留。
serial耗尽只使观测无效，未改变协议结果。两槽固定存储，无堆分配、PCM池/credit扩容。
ISR/native回调只做有界值复制和MMIO读取，没有格式化、打印或应用回调。

audio_channel_map_report由原service退休出口调用，要求正确Host、CLOSED、native_retired
且不再owned；大map_status使用该序列化报告的静态workspace，getter逐行读取其余数据。
PLAN_MAP仍打印原plan和原56B wire；FIRST_EVENT_MAP/STARTUP_EVENT_MAP明确是首8事件；
CURRENT_MAP是最后一次真实事件的快照，**不是退休后读取已释放寄存器**。
BEFORE_TRANSITION_MAP/TRANSITION_MAP保留变化两侧的事件，不按相邻UART行猜同一帧。
无首事件、句柄失效或不安全退休时输出UNAVAILABLE，不能按“没打印=成功”处理。
正常活动流中没有新增打印。

父map复用原4项timeline/recent历史，只读导出CHANNEL_PARENT_MAP_SCOPE及各revision的
PARENT_MAP_TRANSITION，保留old/new协议图、instant、G/T阶段原始计数及approved/settled。
增加map_transition只读getter取得**该revision的真实timeline条目**：late/acked等计数
可能累计，不能用非零计数推导本revision settled。截断明确truncated=1，不能声称全
转换覆盖。父snapshot发生在退休报告时，不能倒推ACK/settled早于首事件；首事件即时
屏障是下一里程碑。协议图与SED表示不同，报告不将二者逐字节直接比较。

## 独立分析与语义

channel_map_evidence.py读取campaign的安装manifest和reset offset，保留原UART及
control-result；正式PCM若未来接入则按唯一PCM boot选择，但本阶段只运行空ISO。
它独立报告initial_plan_map_match、first_event_identity_match、first_event_live_map_match、
live_map_transition_handled、map_transition_overlap、live_map_evidence_complete及原结果。
同一父/child/本机installation、wire anchor/group、真实counter、投影的group index、
effective instant和live map用于关联。**跨端不要求本地revision/handle数字相等**。
只在首8及全部已记录变化/末次readback完整，父历史未截断且对应transition有效、
预留不跨任何已知instant时给观察PASS；原configured_channel_pair_matches完全不变。
plan不同而首事件收敛只作独立分类，不能写成旧总体PASS或根因已经修复。

跨端remote是已有父reference条件映射；native +/-125us guard和工具group归属允许的
1000us只继承本机采集/接收提前模型，均不是物理校准误差界、标准容差或时延保证。
没有用两板TCXO相减。当前只证明选定事件的软件身份及SED readback，不证明完整
硬件发射时序、RF成功、PCM交付或稳定期全部无线事件。

## 验证及复现

主机验证、SDK构建、硬件结果分别记录；最终本轮结果追加在下节。主机native-config
包括实际回调、4种LLCP clock宏、30bit coarse回绕、旧父代次、slot重用、首8/末次/
变化journal溢出、readback损坏且不改变原native返回；报告模型另验证任务/退休出口。
新timeline getter覆盖准确settled、待ACK、late及历史过期，失败不修改caller输出。
工具反例覆盖legacy缺证、不同比例的本地revision、首counter/effective/live不匹配、
首8/变化/父历史缺行、截断、overflow、坏readback、whole-window半开边界和计数回绕。
这些不是第二里程碑全部安装屏障测试或硬件验收。

```sh
python3 tools/ws63_audio/test_host.py NEW_MAP_MODEL --sanitize
python3 tools/ws63_audio/test_host.py NEW_MAP_POOL --sanitize --pool-1440
# build_audio复用configs/sle-control.json的iso_lifecycle，无PCM。
python3 tools/ws63_audio/channel_map_evidence.py NEW_CAPTURE > NEW_INDEPENDENT.json
python3 tools/ws63_audio/stack_audit.py BUILD_DIR artifacts/ws63-audio/NEW_AUDIT
```
构建、模型、分析不操作设备。serial_flash覆盖授权应用并nRESET，control_campaign
复位采集；仅在两授权设备安全边界运行。不覆盖r40、原ROM/Flash或旧FAIL。

## 下一阶段及未完成项

1. 观测独立提交，在冻结空ISO镜像验证真实首8事件输出及两物理角色；缺证保留FAIL。
2. 另一提交将start plan绑定parent generation/revision/effective、child remote begin、
   reservation及selected SED，在最终资源保留/安装处复核，变化则BUSY/安全取消；
   跨instant不猜图，T late无可信时间线不安装，不用固定等待或禁用自适应规避。
3. 两角色至少各10轮交替空ISO，保存全部失败、transition、readback、清理及资源账。
   只有首事件live一致且资源退休后，才进行最新HEAD正式320B/10ms PCM双角色验证。
4. 本问题不替代native0x25/26实际安装/readback、AUTO、Host迟到、native RX错误、
   TX UNCONFIRMED、安全/恢复、完整普通SLE、校准时延及1h/24h长测。全部继续ACTIVE。

## 首个软件里程碑实际结果

最终host-channel-live-map-20261112-r4为410/410，大池411/411，ASan+UBSan；122项相关
Python测试通过。r1主机首次新增报告漏session模型stub而链接失败、r3工具一个反例
只改首counter导致同时破坏本地递增（修正为整串平移以隔离跨端身份），以及父历史
反例推动更严格的先前settled检查，原失败日志均保存。r2/r3较早模型已通过，但最终
production输入以r4为准，不复用早期模型冒充最后验证。

两份build-channel-live-map-node{1,2}-20261112-r2 SDK exit0，315份C/H/CMake/component
逐一匹配最新源码和r4模型；r1较早软件构建保留，不作为本轮最终硬件镜像。实际ELF
退休report→map_status、逐行report→map_trace_read及原event_map/timeline调用边审计
通过；不能把符号存在当成硬件执行。签名SHA-256：
- node1 234c8f9c3052523677f813b507b561cbd44c492f5d1cdaea15b908d1e6537f11
- node2 1e87f445128ccd4d01346cdb707ba92013d6bb1a49521ae91d4efad9626ffe5b

两份静态栈审计所选OPEN路径2688B、调用边完整；不是ROM/IRQ/间接调用或异常峰值。
独立map_trace固定2784B，两native slot含扩展首8行共1632B，退休report workspace704B；
这些是指定对象实值，不是整机总RAM。组件SRAM输入段、代码/只读、各入口帧以
artifacts/ws63-audio/channel-live-map-stack-summary-r1.json分账；无新增任务或媒体池。
新增5次有界SED半字读取及元数据复制的实际扰动未做OFF/ON对照，不宣称无开销或WCET。

软件封存：artifacts/ws63-audio/channel-live-map-software-evidence-20261112-r1/index.json，
保留最终/早期模型及构建、失败、原第四轮UART/control-result、hash、工具、源码和命令。
烧录前尚无本版本硬件结果；下一步仅空ISO首事件判别，不提前启动320B PCM。

## 观测镜像两角色首轮硬件：一轮完整、一轮失败

源码提交9898703c29854c520abfb68a9f3f70bd8f1a16ff，对应上表r2两份冻结镜像；虽构建
base为带dirty源码的ea9ddaa93，315项输入与该提交逐字节匹配。没有为硬件改缓存、
时隙、r1、2ms或credit；两轮都是45s完整采集、空ISO，不产生PCM。

- control-channel-map-g301-20261112-r1：原控制PASS，独立map观察PASS。每端107次
  已选择/安装事件，首8完整；首次counter0/revision2/effective46000，live map均为
  ffff3f0000f8ffffff0f。正常运行在counter69、effective54000转到ffff3f0000fcffffff0f，
  两端转换身份相同，前后完整reservation不跨instant，actual SED/LM回读一致。
  末次counter106，changes=kept=1、overflow/invalid/saturated0，父历史3项且未截断。
  原本地checks全部true，STOP/RELEASE/native队列/TXPD/buffer正常归零。
  该轮plan本身也相同，没有重现原G301 plan分歧；不能把它写成竞态已修复。

- control-channel-map-g305-20261112-r1：原控制FAIL，独立map观察FAIL/UNKNOWN。T301
  在service_channel_poll报AUDIO_E_DATA(-11)，G305随后service_channel_event报
  AUDIO_E_STATE(-3)，均stage8。G有READY，T无READY，没有正常退休报告/首8正式
  记录，因此完整性及资源验收均未通过。这不是旧轮“全部本地通过，仅plan pair
  不同”的同一种失败；不能仅看configured_channel_pair_matches=false合并归因。
  保留整个45s UART及全部失败，结束后没有再烧录或复位。

两轮实际进程均退出后，为保留新失败机制进行了授权的故障后调试读数：两板各
halt→dcache同步→AP1 SRAM dump→resume，未调用固件函数、复位或写Flash。记录的
调试墙钟G1824ms/T1819ms（含缓存/导出/恢复，非精确暂停误差界），均prior=running、
status=0/resumed=0。原始二进制、完整OpenOCD命令、离线ELF core及GDB解码保存于
artifacts/ws63-audio/channel-live-map-postmortem-g305-20261112-r1；只是诊断，绝不
补造成正式任务输出或把失败观察改PASS。

故障后保留的native首事件：G/T counter0、revision2/effective45680，selected及实际
live map均ffffff0700fdffffff0f，before/after/LM均1、native_result0。G记录3事件，
T仅1事件；两端timeline相同的2条转换、均未截断且approved/settled1。T最终fault=-11、
start_fault.stage0、counter_fault0；G的后续stage1/-3发生在父断开后。两端native
owned0/retired1、slot used0，支持“native对象后来已退休”，**不替代完整正式资源账**。
这缩小了新失败的机制范围：首个已保存事件没有map/readback分歧，T在其后出错；
尚未定位原始错误写入指令。sync_acquired等后续入口仍需逐项核查，不能只凭静态
可疑分支宣布根因。原G301旧FAIL仍无首事件证据，不能用这次快照替其结案。

硬件封存artifacts/ws63-audio/channel-live-map-hardware-evidence-20261112-r1/index.json
保存两轮原UART、两份原control-result、独立map结果、flash/reset/hash、故障快照、
临时编排和离线解码脚本。SHA完整性不代表硬件通过。正式重放：
```sh
python3 tools/ws63_audio/channel_map_evidence.py artifacts/ws63-audio/control-channel-map-g301-20261112-r1
python3 tools/ws63_audio/channel_map_evidence.py artifacts/ws63-audio/control-channel-map-g305-20261112-r1
```
第二条应exit1；不挑选成功轮替换，不放宽旧READY检查。各角色目前仅1轮，尚未达到
各10轮交替矩阵；首事件map绑定/最终安装屏障还未实施，当前问题仍最高优先级。
320B/10ms PCM未开始；安全/恢复/AUTO及M0～M5全部未完成项继续保留。
