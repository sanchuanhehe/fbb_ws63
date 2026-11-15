# 原生 TX 复制与供给预算

2026-11-04，基线 c9034cb42468；纳入 ACTIVE 的 WS63 PCM P0/P1。
这是完整时隙预算中“数据何时准备好”的执行前置，不是新的无线能力或 AUTO 完成。
3322／3372 排表参考见 [radio-slot-budget.md](radio-slot-budget.md)，
需求／逐 SDU 时间模型见 [business-slot-budget.md](business-slot-budget.md)。

## 独立核对的依据

参考排表产物 `artifacts/ws63-audio/radio-schedule-reference-20261104-r4/result.json`
所列30输入、24输出再次逐一 SHA256 匹配；没有重拆参考库或重做已经完成的排表。
Host group 250us 与 native 125us、完整 PHY→各向间隔→槽对齐→双向跨度的结论沿用。
这些静态结论不能提供 WS63 的源任务、复制、Host、时钟或资源持有最坏界。

WS63 直接写入 TX EM 的证据，复用原对象而非用 RX 读路径反推：

| 级别 | 证据 | 解释与边界 |
|---|---|---|
| D/I | 原厂 `evt_task_gle_acb_prog_copy_data` +0x18 读长度到a3，+0x1c读buffer node+4，+0x1e读source，+0x20/26组合0x49010000+offset，+0x24令capacity=count，+0x28调用`memcpy_s` | 同一GLE private TX分配族的同步写复制；错误分支先释放新块，成功复制后再释放source/发布状态 |
| D/I | pinned ROM `memcpy_s=0x10aeb4` 检查capacity、NULL、符号及重叠，+0x30调用0x14ce68 | 保存ROM只到0x14c000，**不包含**0x14ce68跳板，不能声称从dump读到了它 |
| D | 当前候选ELF `__wrap_memcpy=0x14ce68` 跳到RAM `memcpy=0xa0e4be` | libc有word批量、对齐及byte尾部路径；不是自行发明EM总线写宽要求 |
| S | `ws63_tx_copy_payload` 按相同capacity=count调用，额外检查owned容量及当前EM范围 | 保留IRQ内FREE→复制→过期复核→QUEUED→再复核；没有提前解锁或异步DMA租约 |
| U | securec/libc全部路径、EM总线排序、最坏延迟、RF中断影响 | 静态调用见证和短测不证明全部上界，不产生SERVICE/clock/native新能力证明 |

Controller SHA256 `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`；
ROM SHA256 `22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。
命令、原对象/原始ROM片段、反汇编、实际ELF/工具哈希：
`artifacts/ws63-audio/abi-tx-checked-copy-20261104-r1/`（已安装旧基线ELF），
`abi-tx-checked-copy-20261104-r2/`（新node1 ELF）。首次提取检查器未接受objdump的`0x`地址前缀，
未创建输出；修正表示解析后通过。没有改变ROM地址或容量判断。

## 隔离实现与契约

构建新增 `--pcm-tx-checked-copy`，仅显式secure/aligned/1440 session接受；
默认保留volatile字节复制，旧37adc3c5固件和原FAIL不覆盖。
不改PCM、最大SDU、credit2、队列、无线时隙、PHY、A/R或60ms缓存。
copy失败返回DATA，部分写入只能留在仍FREE的本组件块中；不发布ticket/order/完成/credit债务。
同ticket可重试；相邻QUEUED/INFLIGHT不修改。停止、回调任务上下文和UNCONFIRMED语义保持。
静止后的 `TX_COPY_SCOPE` 一次报告backend及拒绝计数，不在ISR或逐帧输出。

`build_audio.py`保存实际helper→pinned memcpy_s、ELF跳板→RAM libc的链接见证；
三次时间调用／单个QUEUED存储仍由原接受区间检查器独立验证。
campaign要求两端显式相同选项；独立工具缺行、代次错或copy拒绝均不能通过该窄观测。
旧manifest没有新选项时不添加新成功项或改写原总结果。

## 软件验证（硬件另记）

- `host-tx-checked-copy-20261104-r1`196/196、`host-tx-checked-copy-pool-20261104-r1`197/197 ASan+UBSan。
  包含原全部所有权/时钟/发布后撤销用例；新增1/2/3、31/32/33、319/320/321、639/640、1439/1440B
  （按池容量执行），源对齐0..3、载荷/邻块canary、源不变、部分复制失败、EM边界缩小、同ticket重试、
  在途邻包保留及credit回收。另编译secure align实际owner模型；模型的memcpy_s是stub，不能写成ROM或总线通过。
- 140项相关工具测试通过；新增实际链接链、错误边/跳板、配对manifest、缺行/错代次及campaign调度测试。
  首个负面fixture同时移动了跳板目标和函数地址，仍一致，本应不拒绝；修正为只改目标地址。
  保留此纠正，不靠放宽实际链接检查获得通过。
- 两SDK：`build-tx-checked-copy-node1-20261104-r1` signed SHA256
  `ea63bc20c88b8248a340c2445791f08a89cc682542ab75a579ee2d6d3133b599`，462/462清单一致；
  node2同名目录signed `f9d6b193df4afba5c3d1b8cb69aacc9144534f0c05131eb2a29234f72ff14ed9`，406/406。
  两端生产C/H逐文件核对，源码提交与索引收据位于`tx-checked-copy-evidence-20261104-r1/`。
- node1组件SRAM输入125532B（RW125518B，含SRAM代码14B），比前轮+40B计数及其存储副本；
  非SRAM代码/RO151432B，不是整机RAM。OPEN2720B/构造2880B所选路径不变。
  publication路径80B、含service wrapper160B；copy路径96B/含wrapper176B，
  **不含**ROM securec/libc、厂商分发/上下文/ISR完整开销，不能把顺序publication和copy相加。

重现（均先保存至新artifacts目录，不操作设备）：

```sh
python3 tools/ws63_audio/audit_iob_abi.py NEW --tx-copy-only --rom SAVED_ROM --layout-elf CANDIDATE_ELF
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p test_tx_acceptance_evidence.py
python3 tools/ws63_audio/stack_audit.py BUILD artifacts/ws63-audio/NEW_STACK
```

SDK精确命令保存在两份manifest：原secure/PSK4M/1440/first-margin1基线命令仅增加
`--pcm-tx-checked-copy`。授权烧录/复位及45s全窗口campaign使用原正式工具，必须等现有实验静止。
验实际copy区间、正式PCM内容/消费、RX错误/补零、TX退休与credit、TERM/ACK及栈；
本轮source仍3s，不能报告为45s持续业务或长期稳定性。

## 后续预算落地顺序

复制结果只用作准备预算的证据；短样本最大值不是可靠最坏界。随后继续：
原始SDU接入t0与收集阈值→接受instant/计数原点→协商A/R与实际r1、绝对wake及失步取消→
多SDU/分片身份、FT持有与资源周转→同一业务/peer/安全/资源快照的真实planner→正常更新、
生效确认和失败回退。各向PHY/MCS/导频、容量、NSE、偏移、期限及安装回读须同事务更新。
目前非零A/R、多SDU与生产AUTO仍拒绝/未接入；不开放5ms/stereo或2.5ms能力。
保留所有基线、原始失败及M0～M5门槛，goal继续ACTIVE。

## d4ec3f5d 两板角色交换实测

两轮使用上述同一两份signed固件，第二轮仅交换物理G/T映射，仍为加密
48kHz/24bit/**mono**、1440B/10ms、first14/second13/event27、group80ticks、NSE1，
接收目标缓存60ms。不是目标5ms/stereo，也不是新无线配置或AUTO。
原始目录前缀`artifacts/ws63-audio/`：

- `control-tx-checked-copy-g301-20261104-r1/`，完整观察45.155605s。
- `control-tx-checked-copy-g305-20261104-r1/`，完整观察45.168530s。

每轮source只请求3s。独立`phy_evidence.py`检查原线上IND、正常子链、安全/PHY及安装回读，
两端copy scope与实际代次、四条接受区间、正式PCM CRC见证及分层对账均通过；
两轮原`control-result.json`及campaign exit1/FAIL保留，窄观察exit0从不覆盖总结果。

| 映射 | 正式RX回调 G/T | 有效消费 G/T | 原生错误 G/T | 补零 G/T | 回调后取消 G/T |
|---|---|---|---|---|---|
| G301/T305 | 301/300 | 295/298 | 0/0 | 0/0 | 6/2 |
| G305/T301 | 293/291 | 287/290 | 7/9 | 7/8 | 6/1 |

四端内容错误、重复、乱序、公开RX溢出、源提交拒绝/跳过0；每端四条CRC为独立载荷见证，
全部正式回调内容由固件逐帧校验，不能写成外部捕获了所有帧。
停止边界公开状态拒绝G端各1、T端0，消费差额全部为上表取消；不算成功消费。
第二轮9个原生错误与8次补零不是同一个计数，不能为了对齐而修改。

copy_begin→before（每端前4个真实ticket，单位us）：

| 映射/端 | 复制至发布前 | 发布括号 | **同ticket**copy_begin→accepted |
|---|---|---|---|
| G301 | 97,97,97,98 | 6,6,6,8 | 103,103,103,106 |
| T305 | 97,96,96,92 | 6,6,6,6 | 103,102,102,98 |
| G305 | 97,92,96,99 | 6,7,9,8 | 103,99,105,107 |
| T301 | 96,97,98,97 | 6,7,6,6 | 102,104,104,103 |

旧37adc3c5两映射的16条同ticket跨度334～340us，本轮98～107us。
这些区间均在IRQ排除内，包含相应的时钟读取/检查/发布开销，**不是纯memcpy时长**、
完整关中断总时长、未来最坏界或物理校准结果。没有把不同ticket阶段最大值相加。
四端copy拒绝/过期/clock计数0，负面分支仍仅主机模型；第一轮RX错误0不能说明根因已解决，
第二轮错误再次出现提供直接反例。不能据此增加SERVICE证明或缩短时隙。

TX accepted/programmed/retired/taken第一轮300/306、第二轮300/305，各端四账相等，
全部空口结果仍UNCONFIRMED。各轮公开池/原生队列/inflight/done/TXPD/buffer归零，credit恢复2；
T主动TERM收到ACK、G收到TERM，fault/owner_fault0。不是仅父断链强制清空。
四端Host阶段采样峰3192/8192、overflow0，覆盖所记录配置/OPEN/START/稳态/STOP/释放，
不代表全部加密/异常/ISR上界。T301 source零credit检查7次、实际take/restored0，
旧DONE等待场景仍没有硬件命中证明。
未校准本地RX→消费最大60732/61729us、60847/61307us，不是跨端延迟；
没有改GPIO、逻辑分析仪、I²S或音频模块，不判30ms或完整时钟映射通过。

源码commit `d4ec3f5da92ccbb305a96b4c60b4348f318da424`；软件6231项文件索引
`tx-checked-copy-evidence-20261104-r1/index.json`，独立验证全部匹配。
四次刷写输入哈希及exit、两个真实reset/观察窗口、原UART/原FAIL、独立输出、
同ticket统计和精确重现命令见`tx-checked-copy-hardware-evidence-20261104-r1/`。
刷写哈希是输入镜像与工具完成证据，不是独立Flash读回校验。
最终已安装G305=node1(`ea63bc20…`)、T301=node2(`f9d6b193…`)，本轮PCM/control已正常停止。

结论：补上了有本机ABI依据、实际执行且更短的TX供给复制路径；尚未补齐真实SDU收集、
A/R/r1、跨组FT资源证明、生产业务planner及正常运行切换，第二轮失帧也未解决。
下一步仍沿上节顺序推进，不把参考排表或本轮优化当成完整预算验收。

## 2026-11-16：拒绝阶段与真实复制区间须分开

承接18244fd5的固定四轮，当前没有活动设备实验。软件修复94a7的相位准入不等于
持续PCM成功：两MEDIA方向共265个公开TX_OUTCOME.expired，不是265次已证SDU
绝对期限到期。保留原2041有效消费/333补零/24native错误及全部总FAIL。

旧UART直接证据（control-update-scope-media-g301/g305-20261116-r1）：
最后source_generation=2的SERVICE_REJECT_SCOPE分别记录G301 select6/publish40、
G305 select21/publish36（另clock1/stale1）。这不是两个周期的累计265统计。
其中G301 ticket317：observed6889797、immutable through6890892、finished6892012，
SDU deadline6986294；G305 ticket310：observed6979975、through6981136、finished
6982497，SDU deadline7076490。它们都是公开deadline尚远时在本地收集/发布路径
返回TIMEOUT，不能命名为空口丢包或native flush。这里只对这些实际ticket作判断。

同一轮成功接受的有限G305样本copy_begin→accepted约120～127us；与历史d4ec3f5d
98～107us都是包含检查/时钟/发布的区间，不是纯memcpy或完整关IRQ峰值。失败的
observed→finished约1～2ms包含选窗、调用前等待、native前置有效性/安全检查及
复制；不能凭该跨度认定复制本身变慢。旧日志没有选窗结束点，原因仍未闭合。

复用既有ws63_service_timing_rejection[4]，新增selected_us：task时钟在原immutable
选窗函数返回后、native submit之前读取。原observed/finished/窗口/结果保持不变；
未到选窗时为0。每次进入选窗多一次TCXO读，包含抢占的wall区间，不保证CPU成本。
该时间不参与准入，不重试、不换SDU/group、不移动r1、cache或deadline，不扩池/
credit，不添加IOB数据入口。Controller不持有这份元数据，不在ISR执行应用逻辑。

既有退休后service_rejection_point输出独立SERVICE_REJECT_FRONTIER version1，
旧SERVICE_REJECT行保持格式与语义；SERVICE_TX_FRONTIER_SCOPE显式列出samples和
omitted。当前记录只有最后一个source generation的前4个拒绝，omitted>0即不能
逐次结案。manifest/campaign pcm_tx_frontier_version=1仅timed PCM；构建核对真实
字符串存在，不能只靠API或元数据声明。没有拒绝时可校验空账，仍NOT_EXERCISED。

正式只读工具复用service_timing_evidence.py的新tx-frontier模式：
 python3 tools/ws63_audio/service_timing_evidence.py tx-frontier SELECTED_UART --parent PARENT_GENERATION --generation SOURCE_GENERATION
输入应为campaign选定的单次boot UART，必须与实际父/源代次匹配；结果输出stdout
含输入SHA，不烧录/复位/改设备。按同slot/generation/ticket连接两记录，拒绝重复、
缺失、倒序时钟和不闭合omitted。WINDOW_PASSED_BEFORE_NATIVE只表示调用前已过
本地窗口；NATIVE_INTERVAL_CROSSED_WINDOW包含前置检查/等待/复制，不能叫纯copy；
选择失败没有成功target时保留COLLECTION_SELECTION_TIMEOUT，不猜目标counter。
绝对SDU deadline在返回时已到单列；这些都是软件区间归因，不是无线结果或M0～M5。

实际C模型保留所有原四阶段返回/flags/不可变窗口，补selected到达条件；工具独立
字面向量覆盖native前过窗、native区间跨窗、仍窗内TIMEOUT未知、绝对deadline、
早期未选窗、错误身份/时钟/缺条/重复及省略计数。软件/SDK/实板分别记录，硬件
尚未执行前不把本观测说成根因修复或供给改善。

本候选软件终态：789/790双池ASan+UBSan、1171工具、4SDK通过，404组件输入逐项
一致；默认secure320两节点bin/sign与94a7/97ed已执行版本相同。MEDIA静态输入
185952B（RW185924B），同配置+32B元数据；submit自身192B、冷输出96B，OPEN选定
2880B保持，不是全栈/IRQ/ROM/动态/EM上界。软件胶囊tx-frontier-software-20261116-r1
含4049项SHA，index b017de936d1b9e41a3792d9f6f6be90a98f0eb7537b26455a9bb29aa58b7de98。
首次归档器tuple/list拼接错误在创建index前失败，原driver/log保留；修复仅拼接，
相同review逐字节核对后冻结，不重做设备操作或改变测试。新源码尚未两板执行。
