# 真实交付失败处的 Host 阶段 v1

2026-11-06，接续667017174a727eb6cec978b66f43f5341f15b1a6。goal ACTIVE。
原M0～M5、stereo5ms/1440B/4MHz/AUTO/≤30ms不变；本轮仍使用加密1440B/10ms mono、
60ms缓存/100ms期限和原本地2ms门槛。没有新增无线能力、调整r1或扩大队列。

## 为什么需要这条证据

此前1fa r2两映射的11个保留失败中，10个在本次Host入场时尚早于目标约0.55～1.07ms，
但随后跨过cutoff。源phase记录均为精确前一post，不能把前一TX当当前RX的源或原因。
正常入口ws63_audio_control_poll在service channel检查点之前，还执行一次
ws63_native_iob_poll；后续native channel又可取RX。仅凭Host入场至失败总长，无法选择
要改变的那一个调用位置。新观测先定位真实调用阶段，不先修改队列、调度、优先级或内核。

## 实现与身份

默认OFF `--pcm-host-stages`，依赖既有 `--pcm-r1-failures` → source jobs/service timing。
同一个注册Host任务、正在运行的同一个post才允许 `ws63_native_work_stage()`：每个边界
一次TCXO读取、常量状态更新；无通知、堆分配、应用逻辑或协议决策。ISR、外任务和非运行
调用返回CONTEXT不修改证据。无效编号/回退或零时钟清除当前阶段并保留错误计数，不用旧
阶段假装新边界。每次Host execute重置有效阶段；marks为生命周期序号，不按流重置。

只增加一个当前阶段对象及原有四个失败快照的元数据，不增PCM池或逐帧事件队列。
旧失败判据、计数、deadline/投影/播放时间及TX退休/credit不变。所有组件统一重编译；
不改变Controller/ROM或标准线上ABI。阶段不是r1、接收时间、TX结果或源SDU身份。

阶段编号（具体常量在ws63_native_work.h；边界在audio_control.c/ws63_service_channel.c）：

| 编号 | 边界 |
|---|---|
| 1 | Host控制入口，包含其早期held-due pass |
| 2 / 3 / 4 | SSAP / LLCP / service properties |
| 5 / 6 | 入口原生RX drain / IOB lifecycle cleanup |
| 7 / 8 / 9 / 10 | parent auth / channel / public core / 后续控制 |
| 11 / 12 / 13 | before-source due / source / source flush |
| 14 / 15 | retained tail due / after-source due |
| 16 / 17 / 18 | channel RX admission / 第一checkpoint / native channel poll |
| 19 / 20 / 21 / 22 | 第二checkpoint / TX完成收集 / radio watch / 普通periodic poll |

阶段包含随后被调函数和抢占，属于“最后标记的调用区域”，不是内核任务状态或纯callee
耗时。channel子阶段会覆盖外层阶段；外层后续边界重新标记。它不是完整调用栈或时间
分区；未标记的控制子调用仍属于外层区域。此前计时点至实际函数入口也含调用/标记误差。

旧receive_failures仍立即消费装配器的首4失败，冻结timer/Host的同一IRQ排除区间。
新字段跟随同一个slot的Host快照，quiet阶段输出HOST_STAGE_POLICY及R1_HOST_STAGE。
新row的post必须匹配R1_FAILURE_HOST，begin须位于Host入场至snapshot capture内，
并先于实际failure.observed才能分类。边界不可用、或失败产生后才标记，分类UNKNOWN，
不推断另一个阶段。marks不回退，errors保留；模型覆盖空前缀/回退钟/新post/跨上下文。

仅首4失败快照有阶段见证，不能将其分布外推到全部失败。无失败时没有阶段样本，
policy存在不证明所有边界计数/时钟都正确；exercised=false，不发放时限或可靠性通过。
即使某阶段覆盖失败，也不证明是该callee本身慢、同一RX与某TX相互阻塞，或空口丢包。
时钟仍LOCAL/offset-only条件投影，没有物理误差界。

## 工具与验证方法

build/campaign以 `pcm_host_stage_version=1` 严格成对声明，bool/未知版/混用/缺R1拒绝。
最终ELF审计按真实FUNC边界检查marker、snapshot和control入口的命名调用，拒绝marker
中的已识别协议/分配/通知/打印及间接调用；这不是完整CFG、ROM/IRQ/WCET或元数据顺序证明。
同一wake_budget_evidence入口读取实际失败/阶段行，旧格式仍走原解析，未声明新行拒绝。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_host_stage_evidence test_relay_budget_evidence test_pcm_profile test_wake_budget_evidence test_r1_failure_evidence test_stack_audit
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
python3 tools/ws63_audio/stack_audit.py BUILD NEW_STACK_DIR
python3 tools/ws63_audio/phy_evidence.py RUN
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON
```

源码模型复用实际native work全部生命周期，并增加当前/外任务/ISR、错误编号、零/回退时钟、
新post清除及静止快照的反例。工具模型覆盖缺失/重复/坏字段、错误post、时间边界、UNKNOWN、
空失败及版本依赖；主机模型不代表内核或无线成功。工具初测保留一处解析错误：把UNKNOWN
的post0纳入有身份post的单调性检查；修正只比较已知post，marks仍全体单调，不放宽归属。

SDK复用1fa r2 driver-command，仅ON追加host-stages；OFF须与其签名固件逐字节一致。
依赖及烧录/复位行为沿用tools README：普通构建/离线工具/模型不操作设备；serial_flash
写授权应用分区并复位，control_campaign复位/运行/捕获。源、固件、原始输出和哈希留在
artifacts/ws63-audio，文档提交与快照receipt关联。有限观测和默认OFF对照均不授予AUTO预算。

## 软件里程碑结果（烧录前）

最终普通池host-stages-r3 254/254，pool-r2 255/255，ASan+UBSan通过；工具r2 170项通过。
保留工具r1的3个失败及此前模型/构建。SDK node1-r2/node2-r1及两OFF-r1通过；
266个C/H及host/device CMake在四SDK/两最终模型快照相同，六个历史PHY输出重放不变。
OFF签名固件逐字节等于1fa两份r2，哈希仍a4a414ee…655c/e78d71d3…0177。
精确结果在host-stages-software-proof-20261106-r1.json。

ON signed SHA256：

- node1 `8d7a119db160cbf4935203a98d79b906c4654979b122331330f03657b55b996e`
- node2 `98b922b033393af21be45539aa9a257d355f945b05d5e7235ae5938b6057f9bf`

静态组件SRAM输入152753B、RW152725B，比1fa+152B（session+128、native work+24），
不含厂商、padding、栈、堆、Controller EM；code/RO202314/202442B另账。
OPEN选定保留量2736B（原2720），并非完整峰值。marker入口32B、Host control352B，
snapshot160B、receive_failures48B分别记录，不把顺序分支或entry总和当完整上界。
新观测加深/加长路径，8KiB/≤7KiB工程门槛须实测，不能挪用旧3400水位。

软件源、模型/工具原失败、最终ELF/map/固件、OFF对照及重现命令冻结在
host-stages-evidence-20261106-r1/index.json，receipt关联选择性本地提交。
此软件里程碑尚未烧录；设备仍1fa r2 G301/T305正常静止。后续只用最终ON两镜像做
独立两映射，分账正式PCM、阶段身份/目标偏差、消费、TX安全退休、credit和回收。
新观测有额外读钟/任务占用，不能凭一轮结果宣称修复或仅据阶段名改优先级。

## 74bdd459 两板硬件阶段结果

上述尚未烧录是软件提交时的历史状态。随后仅烧录上述最终两份ON固件，四次均有
reset/flash exit0及image_sha256相符；G305/T301后交换为G301/T305。源码
74bdd459bb1af2f5c201c8175de93b122b4778e0，线上参数、PCM和旧失败门槛不变。
原始目录 `artifacts/ws63-audio/control-host-stages-{g305,g301}-20261106-r1`；
四个 `flash-host-stages-{g305,g301}-{23121301,23121305}-20261106-r1` 保留操作记录。

| 接收角色/板号 | 本板实际源跨度us | 正式RX | 数字消费 | 原生错误描述符 | 完整Host late | 补零 | 应用回调≥目标+2ms | source job>旧3ms / max us | Host peak B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| G305 | 59990079 | 5951 | 5946 | 47 | 2 | 49 | 93 | 193 / 3479 | 3416 |
| T301 | 60029389 | 5938 | 5934 | 62 | 0 | 62 | 6 | 20 / 3195 | 3476 |
| G301 | 59990411 | 5947 | 5942 | 52 | 0 | 52 | 44 | 348 / 5562 | 3416 |
| T305 | 60019271 | 5965 | 5961 | 28 | 7 | 35 | 103 | 0 / 2737 | 3416 |

实际源约60s，观察窗口分别100.018512/100.040518s。正式23801帧/消费23783帧，
差18是STOP后的cancel_after（5/4/5/4），公开expire_before/after0；补零198次。
正式回调内容错误计数、重复/乱序/溢出、ISR应用回调错误为0；不把补零算接收成功。
全会话正式RX/对端native提交分别99.117255%、98.966667%、99.067133%、99.416667%，
含建链/STOP尾部，不是稳态按期限交付率，不授予99.9%通过。
24007次提交/装载/退休/收集对账，仍UNCONFIRMED；正常TERM ACK、全部资源归零、credit2。
各Host水位overflow0，阶段记录含正常流运行，观察最大3476/8192满足当前工程余量，
并不覆盖异常、安全负例、ROM/IRQ/context或全路径峰值。未操作GPIO/逻辑分析仪。

周期判定相对本地执行目标min/max分别0/2148、0/1822、3/1971、80/2184us；
正式应用入口分别299/2592、353/2105、312/2279、327/2433us。仍有9个完整Host late、
246次正式回调超目标、189个原生错误描述符、561个source job超旧3ms（max5562us）。
各单位分开报告，不把Host late推为空口错误，不把描述符全命名为CRC错误。
相较无本观测的1fa r2，各项计数有所变化；标记增加读钟/任务占用和相位扰动，且只各一轮，
没有交替重复控制，不能把9或246减少解释为已修复。新开关仍默认OFF，旧两轮FAIL保留。
旧control聚合工具仍不支持LE24，另保留其analysis_supported=false；独立观察不改该结论。

旧layered的unfragmented clean判据在G305/G301/T305为false：分别有2个过期+1个装配器
STOP取消、1个STOP取消、7个过期，T301为true。formal_content_clean也保留原值，不改旧
验收器。独立host-stages-accounting证明accepted=valid+expired+STOP cancelled、公开
ingress=valid+expired及正式回调/消费取消分区；这证明账相符，不将其命名为质量达标。

### 调查方向被实际阶段证据收窄

原9个完整迟判定中保留6个样本：G305两个均stage11（before-source held due），
T305前四个均stage1（entry held due）；其余3个因首4容量限制未捕获，不外推阶段分布。
所有保留样本都有正确同post/时间归属，marks单调、errors0，均在公开STOP接受之前。
G301/T301没有阶段失败样本，不代表所有边界已获硬件误差界。

| 接收板/group | 阶段 | 阶段开始−本地目标us | 阶段开始至失败us | 失败−目标us |
|---|---|---:|---:|---:|
| G305/229 | before-source | 660 | 1391 | 2051 |
| G305/445 | before-source | 1617 | 531 | 2148 |
| T305/572 | entry | 1764 | 268 | 2032 |
| T305/1025 | entry | 1843 | 266 | 2109 |
| T305/1246 | entry | 1786 | 263 | 2049 |
| T305/1346 | entry | 1859 | 263 | 2122 |

G305本次Host入场分别早于目标712/578us，正常前缀1372/2195us后到before-source，
该服务又用1391/531us才观察失败。T305标记发生于Host入场13～21us后，其入口due服务
开始已晚1.764～1.859ms，余下263～268us检查/执行跨过门槛。不能将二者统一说成
“入Host已迟到”，也不能说所有失败由普通channel poll或source TX造成。
这些wall区间仍包含IRQ/抢占/内层检查及实际交付，未得到完整callee分区或调度唤醒因果。
下一步对同一due_owned路径细分查询、native control/安全/radio及周期执行，结合实际
等待上下文核对；不直接删除安全检查、改优先级、增大容差或移动r1。

接收软件完整至数字消费判定区间约57.574～61.823ms，仍LOCAL/reference0，
physical_bound_verified0；不是跨端生成至消费，没有≤100ms/≤30ms物理时延通过。
stage证据不给业务planner签Host/WCET上界，正常参数更新/回退、AUTO、多SDU、异常恢复、
安全负例、完整SLE、1h/24h和原M0～M5仍未完成。

独立结果：host-stages-hardware-summary、host-stages-frontier、host-stages-accounting
的20261106-r1.json及每轮phy/business-review/kernel-context/runtime-budget、四种接收时间
分析；完整命令及原始UART/固件在host-stages-hardware-evidence-20261106-r1索引。
本轮结束G301=node1/T305=node2，正常静止，后续实验沿用授权。
