# 源周期与已投影无线组的连续性

2026-11-20，接 `082c4b3fe` publication 实板结论；goal ACTIVE。本项不替代
标准封装、正式 PCM、正常更新、AUTO、高格式低时延及 M0～M5 验收。

## 已核实的边界

- `9f868d411` 引入的 collection `setup=1000us` 是本地装载工程保护量，非标准容差。
  当前不缩减。publication A1 的同 ticket 有界样本，T301 原生 programmed 时刻相对
  条件 group 窗口约 -888..-612us，G305 约 -805..-586us；该时刻已经在原生生产函数
  返回之后，不能据此把保护量改成500us，也不是 RF 发送时刻或物理误差界。
  原始输入：`artifacts/ws63-audio/control-publish-atomic-01-a-g305-20261120-r2/`，
  `TX_STARTUP` 与同 ticket `SERVICE_T_CAPTURE/REFERENCE/WINDOW`，原 FAIL 不变。
- 当前源只在 START 对齐一次，后续用源 ordinal×10000us 的绝对 TCXO 轴。
  不把“相对 delay 累积”作为未经证实的根因；当前已是绝对轴。
- 原生 producer 记录的 CPU 时刻与之后读出的 live SED counter 不保证属于同一事件。
  `evt_task_gle_iob_get_base()` 读取 SED TX base 字段，不可将其与旧 producer_us
  拼成一个新的校准样本。现有 producer age 的有效性检查保留。
- 条件 offset-only 投影、参考更新、远端相位与 TCXO 轴之间是否发生足以影响装载的
  变化，仍需本轮实板观测。不能把它预先命名为物理漂移。

## 唯一观测责任层与算法

`ws63_service_timing_origin()` 留下已经成功投影的首组窗口；
`ws63_service_timing_submit()` 在完整 SDU 被分配组身份之后、原迟到判断之前，
将已有 `choice`、本次真实 `clock`、receipt、生成和 observed 时刻交给 owner-local
`source_clock_observe()`。不再次取钟、不再投影、不创建任务/定时器/PCM 队列。

`audio_iob_collect_compare()` 只比较已有投影：

```
whole_ticks = (current_counter - origin_counter) * group_ticks
phase_ticks = signed30(current_tick - origin_tick - whole_ticks)
expected_window = origin_window + (whole_ticks + phase_ticks) * 125us
residual = [current.earliest - expected.latest,
            current.latest - expected.earliest]
```

小于一个组的正常 remote phase 变化单列，不能当漂移。整组相位不明、counter 倒退、
parent/stream/周期改变、溢出均只记诊断失败，不改变原始提交结果。39bit counter 与
30bit tick 回绕明确分开；该计算不以邻近脉冲或本地 ticket 推断对端身份。

固定三份标量记录分别为 residual 下界最小、上界最大、最后一次；允许同一个点重复，
`distinct/omitted` 明确报告未保留轨迹，不宣称完整逐帧日志。attempts=compared+failed，
计数饱和显式失败。仅保留最后一次 source stream，与既有 timing 报告范围一致。
结构静态限制768B以内，不存 PCM、不增加 native credit。观测自身有复制和整数运算
开销，真实 wall time 包含它；不能称无扰动。

所有输出复用资源退休后的任务出口：`SOURCE_CLOCK_SCOPE/BASE/POINT/SAMPLE`。
`physical_bound=0`，不在 ISR 打印或执行应用逻辑；旧业务头、长度、标准 BODY3、MIC4、
align4/EM 重叠保护/原地址恢复/安全退休/UNCONFIRMED 契约均不改变。

## 重现与分层验证

- 主机命令与逐次失败日志：`artifacts/ws63-audio/source-clock-software-20261120-r*/`。
  r1 新 owner 测试遗漏 planner 链接；r2/r3 测试发送到早于其起点的组，触发真实 STALE。
  修正夹具选择实际起点，不放宽生产比较或准入。最终结果待本节后续追加。
- 正式工具 `tools/ws63_audio/source_clock_evidence.py` 独立复算 phase/residual 及原始
  task/reference 投影，检查 typed manifest、owner、计数、极值/末次快照和遗漏范围。
  `linked()` 只检查最终 ELF 的有尺寸 FUNC 和选定调用边，非完整 CFG/WCET 证明。
- 固定实板配方 `tools/ws63_audio/configs/pcm-source-clock-diag.json` 复用
  `pcm-rx-pair-diag.json` 的全部实际构建参数。两角色各一轮、每端两段名义3s，
  40s只是观察窗口，0重试。新 v1 观测隐含于现有 PSK4M relay 隔离构建，无新策略开关。
- 先完成必要 C/工具/旧证据回放，冻结两 SDK 后立即两板；不添加无依据软件矩阵。
  原质量、正常控制、实际读回、正常事件、STOP/reSTART/RELEASE、独立资源门槛保留。
  遇到旧引用未退休、异常/fence失败、诊断缺证据则停止，不自动复位强制回收。

无音频板 RF 或校准 E2E 证据，不能由本项或两板内容正确宣称唯一空口封装/第三方互通。

软件小里程碑：r4 的202项相关实际 C Clang ASan/UBSan 与1592工具测试通过；
四轮 publication 原 control-result 完整 JSON 用最新 observer 复算逐结构相同。
新 compare 的 typed/range 检查随后仅重跑5项对应 Python 测试通过；无硬件结论。
当前声明只是 SDK/HIL 候选就绪，下一两 SDK/两角色；原质量 FAIL 不变。

## SDK 冻结（尚未执行本轮实板时的记录）

源码 `8329542d`；两份 SDK 各75项链接审计通过，构建/完整命令/冻结摘要在
`artifacts/ws63-audio/source-clock-sdk-20261120-r1/`。
签名固件 node1 SHA256 `b46378d56dddd2bf114b6d3c25dcd14cf77f665a160892ac5299b23e87d7dba7`，
node2 `2c0420c515d15158b91273479bf39b128309f126ae0deb76cbf0662d159a6ad0`。
最终 ELF 证明 submit→observe→compare，无新增取钟/投影/分配/队列/应用回调调用。
observe 入口80B，compare32B；submit224B、原OPEN选择路径2912B、RX608/576B未变化。
这些是所选函数/路径，不是完整厂商/ROM/IRQ 栈上界。组件 SRAM 输入段155464B，
较旧A154800B多664B（owner-local trace），非全机内存预算。

下一立即固定两轮实板，旧装机仍 publication A T305/G301；先按该旧 ELF 与
`readiness-publish-atomic-20261120-r2/round-04.json` 的真实 flash receipt 取独立静止快照。
新候选不能用于解释旧内存。参数不动，旧资源未安静不得烧录，原质量 FAIL 继续保留。

## 两角色实板与独立复核

实现 `8329542d`，冻结 `9c859293`，固定两轮0重试：T301/G305、T305/G301。
`artifacts/ws63-audio/readiness-source-clock-20261120-r1/` 保存旧ELF preflight、冻结
SHA、完整烧录/捕获命令、实际flash receipt与postflight；新两SDK均已执行实板。

正常OPEN、首事件map身份、PSK/MCS readback、实际phase更新、正式BODY接收链、
STOP/reSTART/RELEASE及退休均留证。两轮原quality均FAIL；首轮G305空DRAIN的原
nonempty-tail coverage FAIL保留，第二轮原lifecycle通过。两轮4端native fence
均normal、13资源/公开池0、credit2、worker allocated=deleted=freed=1、CPU正常恢复。
当前装机 C T305/G301 RELEASE，下一必须用 `round-02.json` 的真实receipt/本轮ELF。

两轮8段源first-to-last实际 `2.986320..3.039979s`，不是40s持续PCM；40s仅观察。
完整raw/frozen observer/逐段时长、CRC、资源独立审查：
`artifacts/ws63-audio/source-clock-hardware-20261120-r1/summary.json`。
16条正式回调CRC样本独立复算正确，内容错误/重复/ISR应用回调计数0；有限已交付样本
不能证明RF唯一封装、所有丢失原因或第三方互通。

### 条件组轴与源/Host时间

连续性仅保留每端**第二段源流**；四端1199次已分配组全部比较成功，0失配/饱和。
计数与receipt assigned一致，原始 clock/reference/窗口由独立Python复算一致。

| 轮次/角色 | 比较次数 | 条件残差极值包络us |
| --- | ---: | ---: |
| 1 T301 | 295 | [-258,186] |
| 1 G305 | 305 | [-167,258] |
| 2 T305 | 295 | [-276,161] |
| 2 G301 | 304 | [-258,163] |

三类快照允许同一点重复；本轮每端distinct3，其他1187个点未保存轨迹。
仅极值覆盖成功比较，不提供斜率、逐帧完整过程或物理漂移/误差上界。
本轮条件模型中未见毫秒级持续偏移，不能因此宣称时钟已物理校准。
参考/参数切换可能在首段发生，本观测不覆盖被丢弃的首段连续轨迹；独立phase audit
通过也不补造该轨迹。

12份保留快照的本地墙钟分区见 `continuity-analysis.json`：生成完成→receipt前
1006..2068us，完整SDU receipt括号3..12us，receipt后→clock前140..952us，
clock sample16..24us，clock后→observed24..796us；总1219..2300us。
这些是按残差极值/末次挑选的样本范围，**不是各阶段全体极值或CPU耗时/WCET**。
所有端点时间在同板TCXO域，未直接相减两板时钟。

第二段原拒绝分项（`last-stream-stage-split.json`）合并两轮：T QUERY_CLOCK6、
SELECT198（receipt进入已迟129，取钟/后续后迟69）、PUBLISH106、accepted286；
G CLOCK0、SELECT52（entry33/clock19）、PUBLISH100、accepted457。
这里CLOCK只是原阶段名，不能将SELECT或整个墙钟归为锁存慢/打印/空口丢失。
1199=1205次提交尝试−6次取钟前置失败，不与两段总数2411混用。

### 保留失败与分账

```
2411公开接受 = 921本地过期 + 14其它本地失败 + 1476原生编程/安全退休
1476 = 5 nativeTX→peer入队UNKNOWN + 4 RXblocked + 8 BODY前其它
     + 19 RXclock拒绝 + 44 Host准入迟拒 + 23 Host迟派发 + 1373正式有效交付
1373正式 = 1354数字消费 + 19本地STOP策略取消
```

另源skip6、native错误描述符9、补零988分别报告。native错误与5个UNKNOWN未逐帧
对应；UNKNOWN不命名无线丢包。988补零未全部逐帧结案，不能因总账闭合称已归因。
1476退休均UNCONFIRMED，只证明底层停止引用/credit可收，不是空口成功或对端交付。

当前失败仍以共享Host响应/完整SDU进入前后等待和实际装载预算为优先；不支持继续
盲调TX取钟或扩大IRQ临界区，也不支持直接减setup1000。下一核 generation→公开
接受→Host完整SDU receipt 的真实调用/排队成本、与共享Host工作/源到期的关系，
再将有证据的响应预算接回现有business planner及正常生效流程。不得以移动r1、
扩大缓存/credit、降低格式或仅放宽验收器解决。短测没有证明所有异常/安全路径界。

## 清理、封存和剩余边界

已核真实主机无活动引用，仅删除本轮 `src/output/ws63/acore/ws63-liteos-app` 与
`/tmp/ws63-source-clock-20261120-r1/build`，共530560854B可重建cache；配置/清单保留在
`artifacts/ws63-audio/source-clock-cleanup-20261120-r1/`。根分区约230GiB可用。
清理后12份独立回放输出逐字节一致；两轮原 control-result 完整JSON相同。

本轮2525文件索引 `source-clock-hardware-20261120-r1/input-sha256.json` SHA256
`721e9ed505ae0673e7f0f54acfb511af924866ee666dd994a9f3a2d445633f96`；
此前publication索引5683文件全部重新校验，SHA
`5c186c13d32b1eb6e833b7e01c9ea573e0dd01280424b4d559d71c31f54572fa`。
未删除固件、原始UART、失败SDK/报告、ROM/Flash、r40、16B或宽窗口证据。

有限Host水位最大4084/8192（门禁≤7168），非所有调用链/IRQ/ROM异常的完整界。
源码/工具无剩余未提交；原有`.gitignore`和20个无关iso_probe未跟踪文件保持原样，
不暂存、不删除。高格式双向加密/低时延、AUTO、恢复/安全/SLE、校准E2E、唯一空口
封装/第三方、逐补零、1h/24h及M0～M5仍未完成，goal ACTIVE，候选未推广。

补充区分运行期更新判据：独立 `01-phase-update-review.json` 整体FAIL，第二轮为PASS。
首轮T301第0笔 `IOB_UPDATE_MEDIA_PREFIX rx_before=10,rx_after=10`，未满足严格
`media_prefix_and_supply` 的收包前进要求；`actual_target_readback`、
`phase_wire_consistent`、退休后正式返回证据本身均true。复合
`pair_phase_and_map_match=false` 不能解读为已经证明live map不同，也不能把实际
readback正确写成整轮phase更新验收通过。该首轮供给FAIL与空DRAIN覆盖/PCM质量FAIL
分别保留，未放宽或删除任何判据。上述“实际phase更新留证”仅指证据存在。

## 后续隔离候选：合并 source flush 前后的下一唤醒选择

接 `a2e681cd1`，活动构建/硬件均静止、原21项foreign保持。已有first4同票样本显示
公开API约几十us，submit返回→flush进入仍有数百us（部分约1.2ms）。这些不是CPU
极值或单一根因证明。继续追到 `audio_pcm_endpoint_poll_priority()` 的relay分支：
登记已准备job→完整endpoint poll→`arm_stream_deadline(next)`→flush→原有post-flush
再次 `arm_stream_deadline(next/RX/sink min)`。这重复选择发生在当前SDU下交之前。

默认OFF `--pcm-defer-source-arm` 只省略这个完整poll末尾的下一唤醒选择，保留完整
poll的owner/回调重入、公共状态、源起点、STOP/运行时长/peer超时/栈水位检查。
起点等待、重新对齐及STOP分支的原timer不省。原flush仍检查session/peerSTOP/安全/
pre-TX RX/public核心及native实际准入；原post-flush函数再合并source/RX/sink绝对轴。
不修改当前SDU receipt/cutoff、源origin/index、PCM/BODY、r1、缓存、credit或无线参数。

新增endpoint内约束：before_flush仅在serialized priority调用栈内有效；deferred记录
等待已有epilogue，真实selector成功后才settled。原fault/不适用生命周期出口记录
cancelled，这只取消本地唤醒优化，不表示底层资源已取消。epilogue缺失时下次走原arm
且报invalid，不得继续静默省略。实际timer失败保留pending和原错误，不报settled。
最终 `SOURCE_ARM_DEFER` 为固定标量账、资源退休后输出，非逐帧print/新队列/新timer。
次数指端点调用，不等于accepted SDU/发射/正式接收；不能拿它替代质量或timer触发验收。

候选限定prepared PSK4M relay，禁止叠加publication/TX-copy/internal-handoff/Host
continuation，原strict RX及TX/source Host取钟不变。固定同源码ABBA两角色各重复一次，
配方 `tools/ws63_audio/configs/pcm-defer-source-arm.json`；每端2×名义3s/40s观察/0重试。
先实际C与工具/旧JSON回放，再4SDK冻结→立即实板，所有原质量/资源门槛保留。
主机测试、SDK与硬件分别验收；未有实板结果前不启用默认策略。

软件203项实际C sanitizer、1596工具及2轮旧完整JSON一致；随后首份B SDK构建完成但
新arm_linked工具缺少局部re导入，在审计时退出，r1未烧录。修正后新增实际调用边
检查测试，1597工具通过；保留ELF上6项新链接见证全部过，但部分r1不补写成完整SDK。
原始失败/复核位于defer-arm-sdk-20261120-r1与build-defer-arm-b-node1-20261120-r1。
下一同源码完整重建四份r2后冻结，四轮实板不变，不重复C测试或叠加策略。

四份r2 SDK已完整冻结：实现0b18da5a、工具修复c594543e，A各75/B各76链接审计，详
`artifacts/ws63-audio/defer-arm-sdk-20261120-r2/freeze-summary.json` 与builds.json命令。
A node1/2签名SHA256：
`5fc865c04aa5131ea150744f106992d3b1e3c98a28329f347da2553948ae9ea0` /
`746a54bb3f15f9faf55f8fe932f84a8eefda4cc081ec8db81ddb14e4caa18f1d`。
B node1/2：`dd191953f24d3ac281c32e69c8233ffe74a5c19cc54748ba5897c1ac092a9f82` /
`b537372363618b6b2c0320418d4497aea6abe8bdbe0c1e135c7c5c3e750970c6`。
A/B组件静态输入155464/155512B（+48B，本地endpoint与退休快照各24B），非整机预算。
新helper入口无栈分配、priority16B、producer144B、submit192/224B、OPEN2912B、
RX608/576B所选帧/路径未增加；不把tailcall或局部和称完整调用峰值。
A重编译随源码行号等诊断常量变化，不要求等于上一批旧镜像，正常策略保持原样。

下一立即按ABBA四轮两角色，不新增软件矩阵。当前旧装机source-clock C T305/G301，
必须用该ELF及readiness-source-clock-20261120-r1/round-02.json真实receipt先做静止
检查，不能拿新candidate解释旧内存。未退休、原生late/fault或唤醒账不闭合即停后续。

## defer-source-arm ABBA 首轮 A 中止：不作 A/B 性能结论

实现0b18da5a、工具c594543e、冻结40fe332b。实际仅运行第1轮A T301/G305；原live_maps
复合门禁失败后进程退出，0重试，B从未烧录，2/3/4轮未执行。不能把四SDK完成写成
四轮硬件完成，不能据此评价优化收益或启用默认策略。原driver/round JSON不修改。

原始：`artifacts/ws63-audio/control-defer-arm-01-a-g305-20261120-r2/`；
独立：`artifacts/ws63-audio/defer-arm-hardware-20261120-r2/abort-review.json`；
冻结、真实烧录命令/receipt及两板快照：`readiness-defer-arm-20261120-r2/`。
当前装机A T301/G305，故障停车并退休，非正常RELEASE；下一按本轮round01 receipt与
build-defer-arm-a-node1/2-20261120-r2 ELF做静止核查，不能沿用旧source-clock C镜像。

### 不混淆复合判据、实际map及安全退出

- 两个reset命令exit0，held-reset UART边界/独立boot选择成立。原字段
  `recorded_fresh_reset=false` 来自 `not selection.has_failure_or_exception`，选定日志
  含AUDIOCTRL FAIL会使它false；不表示已证明复位脉冲失败。保留原字段/判据，不改名
  让该轮通过。见secure_pcm_evidence.py::campaign_boot_epoch与service_timing_evidence。
- 原 `initial_plan_map_match=true`、`first_event_live_map_match=true`；两端首8的
  selected/live map均相同，counter逐项0..7。原完整map验收仍FAIL：故障出口缺正常
  CURRENT_MAP等完整shape，channel_map_evidence.board()提前返回，未派生group_index；
  pair()的first_event_identity_match=false不能直接读成观测到两个counter不同。
  完整身份/timeline/预留区间证据不足不能自动降级为通过。
- 同一parent remote域的条件begin差T−G前2项-502us，后6项-38us；不是直接相减两板
  TCXO，也不是校准物理误差或协议时延。该差异未作为放宽验收的依据。
- 原标签CHANNEL_MAP_FAULT的 `stage=10,error=-9` 在本机实际枚举为
  WS63_START_SECURITY / AUDIO_E_CANCELLED，**不是MAP安装失败、DATA、CRC或MIC错误**。
  CHILD_CRYPTO_FAILURE两端均reason20(LIVE_PARENT)、origin1(OTHER)、first_irq1。
  live_parent()先返回已存在parent fault；parent_auth_cancel()可设置CANCELLED。
- G305首次端点故障TIMEOUT(-8)本机10765529us；首次child CANCELLED在11159342us，
  晚393813us。T301首次child CANCELLED7931928us、端点STATE(-3)7989882us，早57954us。
  都仅比较各自同板TCXO。G的先后直接排除“此child CANCELLED是其端点最初故障”；
  两板共同根因、谁先触发控制退出仍不能由未校准时钟直接排序。
  清理中的安全拒绝是工作推断，不能拿它证明错误密钥/MIC失败或空口问题。

### 实际有限结果与剩余缺口

T301 END：公开444、正式358、消费353、补零83、skipped4、faultSTATE(-3)。
G305：公开411、正式65、消费65、补零327、skipped0、faultTIMEOUT(-8)。
内容/重复/ISR应用回调计数均0；8份FAULT_CALLBACK_SAMPLE的同帧CRC独立复算一致。
T侧rx_cancelled5与正式/消费差额计数相符，未逐帧结案，不计为空口损失或成功消费。
正常TX_OUTCOME/完整CYCLE_*出口缺失，不补造完整普通退休分类或连续运行时长。
FAULT_SOURCE_RUN直接保存第二段：T148帧first6453019/last7918988，跨度1465969us；
G106帧first9696393/last10746359，跨度1049966us。不是每段完成3s，更不是40s连续PCM。

第二段T receipt148次全部分配，accepted43、expired105（SELECT36：entry14/clock22；
PUBLISH69）；G106次全部accepted。T/G累计nativeRX offered373/113、G queue_full26、
G copy_cancelled12；G正式65、RXclock失败0。不能仅凭这些总数逐项命名空口丢失或
确认所有堆积属于第二代。后续优先关联第二代RX gate/队列/周期交付、最后有效接收及
实际超时入口；若无直接证据，保留UNKNOWN，不先改watchdog、缓存、r1、2ms、credit。
源码receive_watchdog为1s无有效接收门槛，但当前TIMEOUT事件尚未直接证明命中它；
不能把用户恢复策略中的100ms缺流检测混作当前实现的超时来源。

两个原生fence中已编程事件477/474均settled/normal、无active/pending；之后安全检查
拒绝仍是本轮失败，不能用正常事件计数掩盖。两板独立快照13资源/公开池0、credit2、
worker allocated=deleted=freed=1、CPU恢复。**这是故障退休证据，不是正常STOP/reSTART/
RELEASE验收通过，也不是自动恢复**。后续矩阵保持未执行，不换一套判据续跑。

### 可复现与清理

离线执行 `python3 artifacts/ws63-audio/defer-arm-hardware-20261120-r2/abort-review.py`
复核原结果/原始SHA/故障回调CRC，不能操作设备。初始独立脚本误要求正常SAMPLE，
在fault出口失败；保留initial-failed脚本/解释，改读真实FAULT_CALLBACK_SAMPLE，未改变
期望PCM、CRC或正常判据。清理后原control-result完整JSON逐结构相同。

已精确清理533216131B本轮SDKapp与/tmp CMake缓存，真实进程无引用；原始UART、全部
四SDK、未烧录r1部分SDK、ROM/Flash/r40/16B/宽窗口均保留。cleanup/replay清单位于
`artifacts/ws63-audio/defer-arm-cleanup-20261120-r2/`，根分区约230GiB可用。
本轮封存索引与seal见defer-arm-hardware-20261120-r2，前一source-clock索引2525文件
重新校验。所有M0～M5/高格式低时延/AUTO/安全恢复/SLE/逐补零/RF/第三方/校准E2E/
长测仍未完成；新优化默认OFF、未推广，goal ACTIVE。

最终5275输入索引SHA256：
`679829cdc208598aee3516b5ab80caca2d49bb2d8f635c0035beaa6dd6635fea`。
前一2525文件索引SHA `721e9ed505ae0673e7f0f54acfb511af924866ee666dd994a9f3a2d445633f96`
全量重核；文档给出的abort-review命令从保存脚本实际执行成功，清理后原JSON相同。
只提交本任务源码/正式工具/测试/配置/说明，不推送。foreign `.gitignore` SHA仍为
23be603409606b4f336fab984ade6214ad5880054b078257c8bb4dac3cfc2581，20个iso_probe
未跟踪文件未动；无活动构建/设备访问进程，goal ACTIVE。

## 带首次核心故障记录的同源码 defer-source-arm 对照

接c264079c，上一独立fault-origin两角色未复现旧故障（不代表修复），资源均正常退休。
不继续增加纯故障短测，回到现有源→receipt→native等待整改。r2中止结果永久保留，
不是续跑或重标r2；本次重新冻结r3 ABBA：A T301/G305、B T301/G305、B T305/G301、
A T305/G301，每端2×名义3s、40s观察、0重试。对照重复A是新固定矩阵的控制，不把
先前已看见的好坏样本选作新对照。

A直接复用build-fault-origin-node{1,2}-20261120-r1（源码1376d141）的不可变镜像，
只构建B build-defer-arm-b-node{1,2}-20261120-r3（构建时HEAD c264079c）。两者生产
C/H/CMake/构建工具逐文件SHA相同，git diff1376d141对应源码/工具为空；不能只因
commit不同或相同判断源码身份。两节点manifest差异只有已有defer开关0→1及
driver_command/files/repository，其他能力/配置完全相同。B保留core-first-fault记录，
不叠加publication、TX-copy或internal-handoff。

冻结明细/命令/原A复用证据：artifacts/ws63-audio/defer-arm-sdk-20261120-r3/
{freeze-summary.json,builds.json,baseline-reuse.json}。A各76、B各77实际链接审计过。
B签名SHA256 node1 14414e2ab2a411e50b31f133b828446ea68b47f8b77f3f546ac64dd7c469029a；
node2 6ad509d6704b4d372e330034621a3e7c06d9abfff3d4f13611f7255aa79be596。
A签名及真实安装身份见core-fault-attribution.md。组件静态输入A155816/B155864B，
增量仍48B，非全RAM；所选OPEN2912/RX608/576、submit192/224、priority16B不变，
helper入口0B，不是IRQ/ROM/异常完整栈上界。此前204 C sanitizer/1602工具结果复用，
本次没有修改生产/正式工具代码，也未将其写成重新执行或硬件通过。

旧r2一次性实验驱动在未执行到的B分支把arm=='B'误传为publication版本。r2只跑A，
原结果未受该未执行分支影响，保存脚本不改。新驱动明确publication0，defer版本仍
来自真实manifest；两个观察维度不混用。常规正式build/control/observer入口不变。

下一立即实板：先按readiness-fault-origin-20261120-r1/round-02.json真实ELF/烧录
回执核当前A T301/G305静止，再用新冻结镜像执行上述固定矩阵。first-core-fault、
非正常native fence、map安装/读回故障、wake ledger不闭合或资源未退休均停后续，
不重试。原quality和G空DRAIN覆盖FAIL独立保留，不作为优化成功；不改r1/cache60ms/
本地2ms/credit2/setup1000/PHY/时隙或正常协商。候选默认OFF，不推广，M0～M5 ACTIVE。

### r3 实板：B已执行，末轮A故障，不能完成公平ABBA比较

冻结2e42fa0f后，预定四轮均实际尝试，0重试；1A/2B/3B完成正常安全门禁，4A在第一
代发生故障，原live-map门禁使驱动exit1。round04仍保留retirement-review/
safe_for_next_round=false，没有补写finished；terminal明确aborted。旧r2记录未动。

B两轮四个端点共2416次deferred，全部settled、cancelled/invalid/pending/saturated
均0，证明现有post-flush selector实际结清优化账，不证明timer触发或逐包空口结果。
B两轮2416公开提交，906本地过期/19其它失败，原生安全退休1491均UNCONFIRMED；
正式1404=消费1383+STOP取消21、补零977。UNKNOWN20、native错误28、RX时钟拒绝8、
Host准入30/派发14分别保留。原PCM质量四轮均FAIL，候选保持默认OFF、不推广。

唯一完整同角色对照是1A→2B的T301/G305，描述如下（每次都是两段名义3s）：

| 本板/角色 | A提交 / 本地过期 | B提交 / 本地过期 | A正式RX | B正式RX | A/B末流submit返回→flush入口有限最大墙钟us |
| --- | ---: | ---: | ---: | ---: | ---: |
| 301/T | 591 / 488 | 600 / 288 | 525 | 423 | 1913 / 1573 |
| 305/G | 608 / 42 | 608 / 152 | 67 | 285 | 2373 / 1145 |

本板TX与本板RX是相反方向，不能把T本地过期减少直接解释为T的RX改善。总正式592→
708、过期530→440，但G方向过期增大，且另一角色的最终A故障截短，不能据此给出
完整两角色ABBA性能结论或最坏时延保证。3B T305/G301的T末流before-flush最大仍
2694us，说明省一次selector没有解决所有Host等待；墙钟含IRQ/抢占，不是纯CPU。

第1/2轮G空DRAIN覆盖FAIL及原复合restart=false保留。第3轮真实STOP/再次START/
RELEASE、非空尾部观察及复合restart为true；这是该短轮结果，不是1000次循环。
前三轮独立MEDIA观察PASS，第四FAIL；不等于AUTO或高配置更新完成。正常12段源实际
跨度2.986286..3.049948s，40s仅观察；第四轮不能记作3s或持续运行。

第四轮A T305/G301的新首因证据：两个core快照origin=2（BACKEND_NOTICE），T result=-3
（STATE），G=-9（CANCELLED），clock_valid=0/observed_us=0。这证明本次核心故障由
backend通知设置，不是本次RX watchdog或control timeout；不能推广到旧r2 TIMEOUT。
T core accepted=delivered=22、last_rx=3691703；G=15、last_rx=6934205。首次赋值前
原state均STREAMING，未处于pending控制操作，不能将后来取消倒推为最初原因。

T CHILD_CRYPTO_FAILURE first=-10是AUDIO_E_SECURITY（STALE实际为-7），reason20为
LIVE_PARENT，origin10为PARENT_GONE，即原controller_live活性谓词返回false。该谓词
包含dead/closing/binding fault、env/LM身份、SED类型及role；尚未证明具体哪一项。
G为SECURITY阶段10/CANCELLED(-9)/origin1；两者均不能命名MIC、CRC或map根因。
同板child拒绝先于端点回调：T3777536<3837685、G6959329<6979440us。但core原始
backend赋值和首条控制FAIL没有时钟，不能据此断定child拒绝早于原始STATE；父活性
失败也可能是原fail/断链清理的后果，仍需定位首次STATE的实际返回点与活性假值谓词。
UART首条控制FAIL分别为pcm_prepared_source_entry/STATE及service_channel_parent_close。

第四轮原map整体FAIL保留：两端首8 raw counter/effective/selected/live字节相同，但
fault出口缺正常完整身份/transition证据，不能删复合检查或改判通过。T native66
事件全normal；G60 settled=59 normal+1 cancelled。8端最终资源0、credit2、worker
allocated=deleted=freed=1/pending0/fault0、CPU恢复；末轮是故障退休，非正常生命周期。
末轮T源53帧跨度517553us、G45帧459079us，正式22/15、消费22/13。没有完整正常TX/
尾部账，未对其强造与前三轮相同的逐层计数闭合。

独立32份保留回调样本CRC正确、END内容/重复/ISR均0；有限Host水位max4084/8192B，
非IRQ/ROM/异常上界。首因记录真正触发，但仍不构成恢复、标准空口唯一封装或校准
E2E证明。E310 RX2仍接309，未挪线或将其RF结果算作音频证据。

### r3 复算、清理与下一入口

原始control-defer-arm-{01-a-g305,02-b-g305,03-b-g301,04-a-g301}-20261120-r3、真实烧录
回执及快照位于artifacts/ws63-audio/，矩阵/终止记录在readiness-defer-arm-20261120-r3。
独立结果、分析器冻结副本及索引在defer-arm-hardware-20261120-r3。重现：

```sh
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 artifacts/ws63-audio/defer-arm-hardware-20261120-r3/reproduce.py
python3 artifacts/ws63-audio/defer-arm-hardware-20261120-r3/seal.py
```

首份独立review误要求故障第四轮仍有正常source-due完整记录，exit1及脚本已保留；
改为读取并保留原observation_pass=false，未放宽正式验收。旧source_prefix_review
还要求SOURCE_JOB_SCOPE v1，而当前是v2，部分G还因空DRAIN覆盖退出：其FAIL原样保存，
不能当本轮新增传输故障，也不据此伪造完整prefix。另用已验证source-clock有限快照
独立分割同票generation→receipt→clock墙钟（analysis.json）；它不是全流时间分布。

仅删除已完成、无进程引用的207469381B SDK可重建缓存，CMake配置/清单保存到
defer-arm-cleanup-20261120-r3。所有A/B固件、原失败、UART、ROM/Flash保留，26份输出
清理后逐字节一致，四份完整原control-result都重放相同。封存4845输入，索引SHA256
4e71a9d5ec047f783aa87186873fded90e0f1705ee26825288b525717a7a510b；上一2514输入全重核。

当前实际安装A不可变first-core-fault node1 T23121305/node2 G23121301，故障停车/
资源静止/CPU恢复。下一必须用本r3 round04实际flash回执与fault-origin node1/2 ELF
preflight，不能用B或此前T301/G305映像解释当前板。下一优先在现有BODY/父连接边界
定位首次STATE返回点及controller_live原谓词，保留原安全检查与query顺序；不盲改
父存活判断、超时或map。不继续重跑相同ABBA；B保留回归候选/default OFF，高格式
低时延/AUTO/安全恢复/SLE/长测/逐补零/RF/E2E/M0～M5继续ACTIVE。
