# 有证据的任务响应优先级隔离对照

2026-11-06，接续60e4cfe41fb4d9115325e544ea9b5ca7f54a8035。完整goal ACTIVE，原M0～M5、
批准的4MHz/48kHz/LE24/stereo5ms/1440B双向及≤30ms目标不取消。本候选仍1440B/10ms
mono、60ms接收缓存/100ms期限、2ms本地交付门槛；不是支持能力或最终配置。

## 证据、选择和限制

7078b300当前60秒源两物理映射见relay-phase-trace.md及其硬件索引。T301四个真实同due
失败的fire→enqueue为1460..1671us，其中relay25被选择29..38us；其余主要FRW4/
priority5/BT1，包含IRQ/context。G301四个失败Host在timer前已执行，guard p1才在
本地target+1884..2018us，无法只靠提高relay消除本Host前序等待。其它样本还有定时器
自身已晚、Host准入迟到及无法对应同timer的UNKNOWN。因此本实验只检验优先级竞争
这一部分，不能先宣称根因、WCET或全链路优化已解决。

选取Host=2、relay=3：保留原Host高于relay关系，均高于已观测FRW4/priority5，仍低于
SWT0/BT1。数值来自当前任务优先级间隙，是工程实验策略，不是星闪标准或3322/3372
参数；不更改其它任务配置。相对调度/抢占当然会变化，普通SLE、安全及资源回归需独立
实测，不能声称其它行为因此自动不变。IRQ/关中断/同Host前序工作仍可能造成超时。

## 实现与契约

默认关闭`--pcm-response-priority`；component和CLI要求现有secure/control_due1及
schedule_trace1/checked kernel。所有现有guard、parent/security/peer STOP复核仍执行。

- `platform/ws63_response_policy.h`统一Host/relay创建参数；OFF为11/25，ON为2/3。
- `platform/ws63_host_stack.c`只给指针精确等于`schedule_loop`的入口传新优先级；
  栈仍8192，其他create_thread调用继续走原厂入口，不改全局RTOS默认。
- `app/audio_entry.c`仍在原kernel lock内创建并设relay优先级，释放原task包装对象；
  不是运行中反复调整、动态提升或逐帧系统调用。`audio_control.c`在同会话control BOOT后打印RESPONSE_PRIORITY，仅声明选择。
- `platform/ws63_native_work.c`实验ON时在configure发布owner/安装hook前读取实际relay
  priority，若不是3返回STATE；execute在既有context拒绝分支读实际Host priority，若非2
  不调用业务，保留原取消/禁用路径。没有任务ID硬编码、全局priority改写或强制资源释放。
  已在途底层资源不能因停work就视作已释放；实际异常退出仍需正常回收证据。
- manifest/campaign的`pcm_response_priority_version=1`必须两端同型同版本，并要求
  control/schedule观察配套；旧缺字段=0，0与1混用/布尔/负数/未知版本拒绝。
  这只选择隔离实验，不作为radio/business能力或planner SERVICE证明。

PCM格式、生成时刻、submit及期限、A/R/FT/G/P、PHY、native credit2、各层队列/固定池、
60ms消费轴与2ms截止均未改。保持绝对周期及同代次所有权；不在ISR做应用逻辑。

## 软件与离线验证方法

复用真实native-work全生命周期/trace模型，另测实际优先级错误拒绝、无非法hook发布、
Host在enqueue返回前完成、取消/pending/停止/重新configure与上下文错误。stack路由模型
验证8192和仅目标入口2/其它入口原厂路由，原默认11模型继续运行。模型不模拟RTOS
调度、真实高优先级任务工作量或加密无线结果。

`kernel_context_evidence.linked_response_priority`由readelf实际FUNC范围选取创建/工作
函数，不将audio_entry尾随常量池反汇编当函数体。创建实参须有可达、支配实际call的
立即数且无中间clobber/call；未知outline/数据流拒绝。原厂回落路由和新getter调用点
另列；这是选定CFG/实参证据，不是全程序验证。runtime模型验证getter结果的拒绝语义。
`response_priority_observation`核对声明与同会话RELAY_SCOPE初始/末尾优先级，不把声明
当实际应用；它们也不是连续记录所有优先级变化。复用原16项ring/首4失败，无新队列。

```sh
python3 tools/ws63_audio/test_host.py NEW_MODEL --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_response_priority_evidence test_relay_schedule_evidence test_kernel_context_evidence test_due_guard_evidence test_relay_budget_evidence test_wake_budget_evidence test_service_timing_evidence test_pcm_profile test_control test_stack_audit test_host_stage_evidence
```

SDK完整旧参数见relay-phase-trace.md；实验ON仅追加`--pcm-response-priority`，OFF不加。
两节点/ON-OFF须串行构建，新目录保留driver-command.json。build只生成固件，以上离线
工具不操作设备；烧录/复位仍经已有独立工具与既有授权。

初次普通/大池r1未定义组合模型所需SOURCE_BUDGET，编译守卫正确拒绝；未生成候选、
未操作设备，失败日志保留。修正测试目标后r2普通264/264、大池265/265 ASan+UBSan通过。
首工具反例自身有重复指令地址，原失败保留并补重复地址拒绝。首次SDK ON/OFF均通过，
但声明位于PCM BOOT前会被正常会话切片排除；部署前将它移至control BOOT后并补反例，
原r1固件未部署。最终模型/SDK采用修正版，原212工具及OFF镜像对照结果保留。
这些软件结果不算两板或普通SLE验收；最终SDK/静态分账、OFF字节对照和硬件结果另记。

## 后续验证约束

先提交有完整软件证据的隔离候选再部署。用旧schedule11/25及新2/3做重复/交替对照、
交换物理角色；每轮分别报告源实际跨度、正式RX/消费/偏差、原生错误描述符、Host准入/
派发迟到、所选task墙钟、TX安全退休/UNCONFIRMED/credit、资源和阶段栈水位。首次只
做有限60秒源；随后按必要范围复测STOP/重启/故障/安全/普通SLE，不能直接长测盖过故障。

减少T入队等待不证明G内部延迟已解决；native错误增加或资源无法退休要单独保留，
不得用提高优先级掩盖、统一改成功或扩大期限/队列。测量环本身扰动保持单独报告。
planner的Host和物理clock上界仍UNKNOWN，有限最大值仍measured，不批准AUTO/新能力。
后续正常协商更新/实际生效与旧新时间轴过渡、低时延配置、安全/SLE/恢复及M0～M5长测
全部继续未完成，保持原320B/10ms与r40/16B/宽窗口等对照和原始ROM/Flash。

## 烧录前最终软件证据

最终普通/大池r3分别264/264、265/265 ASan+UBSan通过；工具r3为213项通过。四SDK最终
均r2（两ON、两OFF），每份build清单哈希及与模型/当前270份C/H和host/component CMake
一致性独立核对。两OFF的bin、signed及应用fwpkg均与7078b300所测schedule11/25镜像
逐字节相同；新版本字段不改变旧PCM线上语义或旧镜像。两个旧硬件run的kernel boards
及原PHY结果按当前工具重放完全相同，原负面结果不改。

- ON node1 `build-response-priority-node1-20261106-r2` signed SHA256：
  `ee15ec280c31cb149c157d70ed93678ff3cdd4ebc2157cfb6cfe154eac7c93ec`。
- ON node2 `build-response-priority-node2-20261106-r2`：
  `cb71952d2f29d687ef4157744d8883c5cee03ec95912b07e0868edb112319f9c`。
- OFF为`build-response-default-node{1,2}-20261106-r2`，signed仍旧schedule固件SHA。

组件SRAM输入156261/RW156233B均不增加；非SRAM代码/RO node1/2为206403/206541B，
与前序206277/206415B分别+126B。不是整机预算，不含厂商/padding/动态资源/任务栈/EM。
所选OPEN2736B保持；execute入口32→48B、configure32B、audio_entry16B、create_thread
wrapper0B，局部入口不能机械相加或替代ROM/IRQ/上下文全峰值。新实际水位尚待部署测量，
不能借用前序3476/8192；8KiB/≤7KiB只是工程余量门槛，不是完整异常安全界。

原始SDK/两次模型失败及修正、ELF/map/固件、精确driver argv、实际FUNC审计和栈审计
均在artifacts/ws63-audio，相应prefix为response-priority-/build-response-/stack-response-。
独立软件证明`response-priority-software-proof-20261106-r2.json`，完整哈希/源快照/工具/
模型与文档索引在`response-priority-evidence-20261106-r1/index.json`，本地commit回执另存。
本软件阶段没有烧录、复位或新硬件验收；实际仍旧11/25 G301/T305正常静止。

### 正式采集前的campaign字段接续修正

54caec1a提交后、首轮正式capture/reset前发现：control_campaign的显式expected字典尚未
转抄`pcm_response_priority_version`，会把已选择的实验元数据丢掉。固件/创建策略不受影响，
但不能让运行记录按旧默认解释。只补转抄，不从UART推断、修改固件/旧记录或放宽判据。
新增测试执行实际main的manifest→expected→admission路径，用合成镜像/manifest并在
admission中止；未导入/创建Session、没有设备能力。旧源码RED显示字段None（而非0），
修正后旧缺省/显式0/1均传递且214项工具GREEN。真实配对校验和运行期priority核验仍独立。
本修正不需重构建固件或重复主机C模型；54caec1a所有C/H/镜像和OFF字节对照证据仍有效。
原RED/GREEN和工具/文档冻结到response-priority-campaign-evidence-20261106-r1，回执另存。
此时应用区烧录已完成，正式新campaign尚未运行；不得当硬件通过。
