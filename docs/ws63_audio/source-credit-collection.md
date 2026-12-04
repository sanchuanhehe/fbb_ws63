# 源生成前收集安全退休的 TX

2026-11-04，基线 `8e79914c3`，ACTIVE WS63 PCM goal 的持续供给小里程碑。
主目标48kHz/24bit/stereo、5ms/1440B、4MHz、双向加密与≤30ms不变。

## 证据和预算执行的关系

3322／3372参考已在 `8bc85e9eb` 复现，`8066c924c` 接入统一方向／事件／父窗口预算，
`06aa6425a` 组合业务查询与逐SDU服务模型。见[时隙预算](radio-slot-budget.md)、
[业务预算](business-slot-budget.md)和[标准时间轴](periodic-service-budget.md)。
本次复核参考30份输入、24份输出哈希，零不匹配；复用已完成提取，不重复拆库。

| 证据级别 | WS63选择／实现位置 | 验证边界 |
|---|---|---|
| 参考D/I：Host组字段250us、内部×2；完整包时长加间隔／对齐、累计跨度 | `audio_iob_budget`／`audio_iob_business`分开SDU、组、NSE、新包、方向、父保护和期限 | 几何已实际执行；业务planner、A/R执行、多SDU及AUTO未接入 |
| 参考D/I：资源退休／credit与发送结果分开；部分完成通知交任务 | 源任务经session／service取真实DONE，再正常公开Host poll | 不复制参考ABI／队列／ACK语义；TX仍UNCONFIRMED |
| WS63硬件D：旧T301一次NO_CREDIT处于同票退休与取回之间 | 在实际生成前、公开credit为0时有界收集 | 只解释一个已采样区间，不解释全部拒绝／RX错误／补零 |
| S：收集后复核STOP／fault，不增加credit／队列／60ms缓存 | `pcm_endpoint_poll_owned`→`audio_ws63_host_collect_retired` | 主机竞态模型通过；软件提交时尚未烧录，硬件另记 |

原失败保留：`control-timed-rx-g305-20261104-r1/23121301.uart.bin`。
ticket294提交6552074us、装载6556362、退休观测6570836、源尝试6571618、取回6572282。
源尝试在退休后782us／取回前664us；同票native持有14474us、DONE等待1446us。
均为本地时钟区间；旧驻留行没有独立stream代次，不泛化为完整占用或空口因果。
其余三次拒绝保持未解释，原工具及原总FAIL不覆盖。

## 实现和所有权

`audio_ws63_host_collect_retired`限定所属Host任务，拒绝ISR、公开poll回调重入、旧stream、
pending／fault／非STREAMING状态。credit正数不收集；为0时每次最多取两个实际DONE，
再正常`audio_ws63_host_poll`处理安全、peer STOP、slot释放和任务应用回调。
INFLIGHT不提前释放，不重试提交、不延长期限。回调可异步STOP或消耗归还的credit；
端点收集后重新检查生命周期，再生成。错误仍保留，不将资源退休改报空口成功。

`ws63_service_channel_collect_tx`复用完成消费者、task及busy约束；核对native owner与
已知source generation后通知现有bridge。旧诊断generated_valid=0不伪造精确源时间。
每stream重置5个SOURCE_CREDIT计数，退休后只输出一次；TX_RESIDENCY_ORIGIN记录最长票
自己的source generation／ticket／valid，最长票可能属于早先stream。旧行格式不变。
paired `pcm_source_credit_audit`才要求新行；旧manifest输出不新增总字段。
观察工具区分记录自洽、zero-credit分支、实际take、credit增加；0次不证明竞态被触发。
credit增量还可能来自已排队公开完成，不强制等于本轮native take。

## 软件验证和构建

- 默认 `host-source-credit-20261104-r4` 192/192、大池 `host-source-credit-pool-20261104-r4`
  193/193 ASan+UBSan通过。实际core／platform配合模型DONE晚到，覆盖无DONE不归还、
  回调STOP／重新提交、安全丢失后只回收、错任务／ISR／重入／代次及2次take上限。非RF。
- 工具110项通过：observation47、PHY13、profile35、stack7、campaign8。
  新PHY夹具初次重复END失败保留r1/r2；修正单一END所有权，生产门槛未改。
- SDK `build-source-credit-node1-20261104-r1`／`build-source-credit-node2-20261104-r1`通过，
  清单403/403、395/395，各219个C／头文件与主机测试及当前实现相同。
  signed SHA分别为
  `0ea4fd6cd2eb83fa05cfe1b503f50efb8ae582367fbc696d02618fa9d378f611`、
  `bf12f4af9633f6421461a7d867042254e24314590d924958cb5cb885895fccc7`。
  仍为1440B/10ms/mono、PSK4M、14/13方向槽、60ms缓存中间诊断，非最终5ms/stereo。
- 音频SRAM输入123980B（RW123966B），node1／2非SRAM代码／RO145807／145945B；不含
  厂商对象、padding、堆、任务栈、EM，新增48B不是完整整机预算。
- 实际Host收集链入口32+session尾调用0+channel32+completion128+take32，选定驻留224B，
  不含ROM／间接callback完整峰值。源入口128B，但outlined跳转处SP未知，完整source
  路径预算保留null，不机械报352B上界；公开poll为顺序独立分支。OPEN2720／构造2880B
  不变。`.su`只代表新编译报告，增量构建不冒充所有函数重新编译。

软件索引 `artifacts/ws63-audio/source-credit-evidence-20261104-r1/index.json`保留源码、
工具、文档快照、原失败、成功日志、测试／SDK／栈审计、复现命令和提交回执。

```
python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py
python3 -m unittest discover -s tools/ws63_audio -p test_phy_evidence.py
python3 tools/ws63_audio/stack_audit.py BUILD NEW_AUDIT_DIR
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-credit-evidence-20261104-r1/index.json
```

下一步设备空闲后做正常协商、正式PCM回调、双物理角色和STOP／资源对账。单轮分支未
执行不能宣布竞态硬件修复。真实业务预算执行、A/R时间映射、多SDU／flush、AUTO及
正常切换回退、30ms／99.9%、安全恢复、普通SLE和M0～M5长测继续未完成。

## dbcafd50 两板回归与物理角色交换

两轮完整观察45.180811／45.178120s，每端计划3s音源，非45s持续业务。
`control-source-credit-g301-20261104-r1`及`control-source-credit-g305-20261104-r1`
保留原UART、campaign、原control FAIL／exit1和独立`source-credit-result.json`。
同两份上表固件，四次应用分区烧录reset_exit／flash_exit均0且镜像哈希匹配；未操作外设或LA。

| G/T映射 | 正式RX G/T | 有效sink消费 G/T | RX错误 G/T | 补零 G/T | 回调后取消 G/T | 源拒绝 G/T |
|---|---|---|---|---|---|---|
| G301/T305 | 295/300 | 290/299 | 5/0 | 4/0 | 5/1 | 0/0 |
| G305/T301 | 298/298 | 292/296 | 2/2 | 2/2 | 6/2 | 0/0 |

四端fault、内容错误、重复、乱序和公开RX溢出0；layered对账一致，cancel_after解释
回调→未消费差额，补零／取消不计成功。每端4条独立CRC见证匹配，不是离线捕获全部载荷。
正常TERM／ACK与child退休有证据；公开TX/RX、原生队列／在途／DONE、TXPD及缓冲归零，
credit回2。TX接受=装载=安全退休=Host取回第一轮300/306、第二轮300/305；全部仍UNCONFIRMED。
原END的tx_error包含未知结果，原字段及总FAIL不改，不将其解释成已证实的全部空口失败。

SOURCE_CREDIT四端polls为609/613、604/615；checks为0/0、0/2，collected/restored/errors全0。
T301两次零credit分支确实执行且无DONE，不提前归还credit；本轮没有在新分支取回已退休票，
**不得宣称已退休等待竞态的硬件修复效果通过**。该场景目前仅确定性主机模型验证，仍保留硬件覆盖缺口。
两轮0源拒绝不能解释或抹去旧4次拒绝、RX错误或跨组长持有。

统一预算实际值仍为group80tick／NSE1、first14／second13、event27；G预约27、T31。
wire／PHY／SED回读、父投影／preflight、counter／source-origin和新credit记录完整性均匹配。
这是固定候选计算→协商→实际安装的一致性回归，不是业务AUTO或新配置支持。

各阶段任务15所见栈峰第一轮3192/3192、第二轮3540/3192B，8KiB且overflow0；第二轮G在
OPEN结束观测已3540，不归因于尚未执行的源收集。配置／OPEN／START／稳态／STOP／释放
记录均保留；不是所有中断／异常／安全路径上界，新实际DONE桥接分支仍未硬件执行。
本地RX→消费最大60891/61429、60723/61350us，均无跨端时钟校准；不判生成→消费30ms通过。

当前安装G305=node1(`0ea4fd6c…`)、T301=node2(`bf12f4af…`)，PCM正常停止。
硬件证据、源码提交、固件哈希、精确构建／烧录／实验命令和文档／工具快照索引：
`artifacts/ws63-audio/source-credit-hardware-evidence-20261104-r1/index.json`。
后续继续实际时钟／收集交付、多SDU与资源、生产planner／切换；M0～M5仍未完成。

## Relay 源的零 credit 收取

2026-12-05，基线 `d5c299aeb`。上一轮 G305/T301 加密 320B/10ms 在
T301 第一次 START、序号153记录 `AUDIO_E_NO_CREDIT`。生成于8133808µs，
尝试于8135339µs，观察于8135515µs，公开槽占用2、credit为0。两槽在
本帧尝试时分别处于哪一层仍无逐票证据。原判据将旧运行代次的拒绝与
第二次 START 的源原点对齐，得到错误的相位。独立对齐使用第一段源的
6603439µs原点和8133439µs计划时刻，生成实际晚369µs。
见 `artifacts/ws63-audio/shared-source-wake-hardware-20261205/public-reject-attribution.json`。
原始 FAIL、源拒绝和质量结论保留。

- `WS63_AUDIO_PCM_HOST_SOURCE_CLAIM` 下，零 credit 时 relay 复用已有源 scratch，
  准备当前绝对周期内的 PCM，交给同一次唤醒已排定的 Host。该路径无需额外唤醒、
  PCM 队列或 credit。
- Host 仍先检查接收和播放的服务余量，再用现有 service 入口有界收取真实 DONE。
  session 刷新保留 peer STOP 与安全门槛。公开 completion-only pass 只消费
  已完成的 TX 槽及调用其任务完成回调。待发送槽、RX 回调和数字消费继续由正常
  Host flush/poll 负责。与非 relay 版本沿用的完整公开 poll 分开。
- 每个当前序号最多收一次。收取可以触发回调，之后重新校验会话、租约、原周期
  和 RX/sink 限期。余量不足即让出，仍无 credit 时真实提交保留原拒绝结果。
  STOP 停止准入，安全故障保留并进入原处理，安全退休仍单独记录。
- `SOURCE_CREDIT` 保留原最新流口径。`SOURCE_HOST_CREDIT` 补记端点生命周期
  的收取检查、实际收取、净归还及错误计数，退休后由任务输出。净归还可能
  被任务回调提交立即消费，与实际 take 分别统计。
- `SOURCE_PREPARE` 的调用、准备完成和使用计数覆盖两条 scratch 准备入口。
  零 credit 分支准备后即使因 RX 或 STOP 让出，仍计入实际准备，使用次数保持为零。

复现 C 侧验证，实际执行 endpoint/core/platform 与 work bridge。Controller
退休、定时与线程调度使用夹具。工具检查直接调用边和栈前沿，ROM、回调与
抢占的完整峰值仍未知。构建和上板另记。

主机 ASan／UBSan 1733/1733，工具 1906/1906。新增夹具覆盖真实公开完成、
无 DONE 时保留拒绝、待发与 RX 不推进、回调消费 credit、收取时 STOP／
接收期限变化及安全失效。原始输出见
`artifacts/ws63-audio/host-source-credit-software-20261205/`。

```sh
cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-credit -DAUDIO_SANITIZERS=ON
cmake --build /tmp/ws63-credit --parallel 10
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-credit --output-on-failure
```

## 2026-12-05 直接烧写与同角色实板对照

源码 `a13663632`，冻结配置 `0d1ca602`，只执行 G305/T301 一轮。两端
16kHz/LE16/mono、320B/10ms、原加密周期 BODY。缓存、协议投影、本地交付门槛、
credit与无线参数沿用对照。观察窗口40秒，两端分别两段名义3秒音源。按各板
TCXO，首帧至末帧生成完成间隔为2.989845～2.999952秒。

| J-Link | 角色 | 产生并公开接受 | 原生安全退休／UNCONFIRMED | 服务TX过期 | 正式交付／实际消费 | 补零 |
|---|---|---:|---:|---:|---:|---:|
| 23121305 | G | 600 | 324 | 276 | 394／394 | 196 |
| 23121301 | T | 601 | 506 | 95 | 278／278 | 315 |

两端内容错误、重复、IRQ应用回调与公开提交拒绝为0。11帧 STOP 尾帧排空并实际消费，
两端无回调后取消或过期。54次公开RX准入拒绝属Host迟到；不计为空口丢包。
`SOURCE_HOST_CREDIT` 的检查、收取、归还、错误均为0，本轮没有触发新分支。
对照原轮消费793、服务TX过期343、补零398，本轮分别672、371、511；这是同角色单次对照，
不能从差异推断修复效果或认定一个共同原因。原轮和本轮的质量判据均为FAIL。

保留的8个同票时间链中，T301第二代ticket302的收集截止点9762895µs落在
`security_leave` 9762692µs与`update_enter` 9763711µs之间。同期IRQ47的最大已记录
区间为9762731～9763301µs，之后任务6的已记录离开段为9763359～9763560µs；
来源上界仍未闭合。证据只定位该票第一次跨越截止点的区间，不能推广到371次过期。
后续优先区分进入收集窗口前的Host停顿、收集窗口内的调度及其余无线／接收缺口。

两份签名镜像及整应用读回哈希见`independent-readback.json`。两板
`[0x230000, 0x3e0000)`各1,769,472字节均逐字节匹配签名镜像及擦除填充。
停止后公开及原生资源对账通过，两端credit回2、CPU恢复运行，候选留板。
本轮仅操作23121301和23121305。原诊断仍因T301源定时器装定回执与源派发覆盖检查
失败而禁止续轮。没有自动重试。
证据目录为 `artifacts/ws63-audio/host-source-credit-hardware-20261205/`；
`capture-plan.json`、`round-02.json` 和 `driver.py` 保留指令、映射及停机条件。
`distribution.json` 保存独立复放，`source-owner-accounting-02.json` 保存实际源时长和计数。
本轮只覆盖一个G/T映射，零credit竞态、角色交换、校准时延、标准RF互通及长测仍待完成。
