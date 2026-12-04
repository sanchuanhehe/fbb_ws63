# 保持校验的运行期 radio 算术优化

2026-11-05，前基线b8c539b9。依据8fde50e6实际G305/T301预算记录：同ticket
观察→copy_begin181～678us（含可能抢占），部分PUBLISH失败在cutoff前仅剩约
192～312us；同次r1中Host进入后还耗404～1094us。最终ELF明确存在热路径64位
商余数调用，但这些区间不是纯CPU耗时，不能据此判定所有迟帧/拒绝的唯一根因。

## 更改及不变的契约

1. `core/audio_radio_time.c`：unproject仍先校验reference、generation、freshness、
   30bit规范化及完整int64有符号距离，仍先拒绝超出±1s的delta。只有该证明成立后
   才转换为int32并计算商/余数；负余数仍向下规范化。增加编译期范围断言，禁止将来
   直接扩大投影范围后发生静默窄化。输出、错误和失败不写目的对象的契约不变。
2. task_project的rate_error_ppm=0时，原ceil64项恒为0，直接取0；它仍表示未校准的
   offset-only模型，绝非完美时钟。非零率保持原64位乘法与向上取整，capture/参考
   一致性、距离、陈旧、低端/高端溢出、association/read项检查全部保留。
3. `core/audio_iob_collect.c`：通过原periodic检查并确认N=F=BN=FT=1之后，内部
   shift只需处理24bit reference和20bit period。先规范化有界signed32 offset与
   fine，再对30bit coarse相加；不用绝对微秒的64bit modulo/division。两次调用
   都在该范围证明后；未删除任何准入、选择、复制后或发布后复核。

没有修改priority、A8/R6、source phase2ms、1ms装载保护、2ms本地r1期限、无线14/13
几何、60ms播放缓存、credit/载荷池、标准线上报文、完成语义或验收器。
这是降低执行成本的实现变更，实际业务初选/更新与M0～M5保持未完成。

## 独立版本比较

`tools/ws63_audio/audit_radio_math.py NEW`从Git完整提交
8fde50e69743be492b0372abf59bd31152638780提取原始time/collection，与当前版分别
编译、重命名符号后放入同一ASan+UBSan可执行程序。头文件ABI及共享periodic parser
必须与原版一致，否则拒绝比较，不会悄悄使用修改后的参考。正式fixture在
`tests/radio_math_equivalence.c`，不链接到设备固件。

`radio-math-equivalence-20261105-r2`使用固定seed1673053497，100000组输入、
500000次五接口比较：返回码和所有定义字段无差异，失败时逐字节验证输出保持原样。
包括负floor、30bit回绕、39bit边界、非法维度、陈旧/代次/capture、接近0/UINT64_MAX
的TCXO、非125整倍数reference、最大encoded delay、零/非零/上界及非法rate、
association/read扩展。五接口成功比较数：unproject48329、project62375、
task_project37210、collect_at13887、collect_select8860。

r1未发生返回值/字段断言差异，但成功路径覆盖不足触发门槛失败；保留原始结果，
r2添加显式合法收集区间分层，不放宽比较或覆盖门槛。比较证明指定输入下与原代码
的语义相同，不独立证明原算法符合全部标准、物理时钟误差或硬件执行时间。

## 其它验证与构建

- `host-radio-math-20261105-r2` 202/202，
  `host-radio-math-pool-20261105-r1` 203/203 ASan+UBSan；不是两板验收。
- `radio-math-tools-20261105-r1.log` 147项工具测试，含最终ELF零分支反例；
  没有修改历史PHY/PCM观察器使当前轮通过。
- `build-radio-math-node1/2-20261105-r1`各424/424文件哈希匹配，各231份C/H与当前
  源码一致（含未链接的新增测试fixture）。node1在新增link checker前构建，
  `radio-math-node1-link-postbuild-20261105-r1.json`是独立后审计；node2由构建自动
  生成`radio-math-link-audit.json`。
- RV32的unproject/collect_at均无software64 divide/modulo调用。task_project保留
  一处非零率uint64除法，已核对rate字段offset4、beqz及a0/a1置零后跳到该调用的
  continuation。是指定call/branch见证，不是全部CFG或周期上界证明。
- node1 signed SHA256 `d7f2a86abb8235d2f814f6824f5d5e4fc39575f4636a426880ae4598ee9d9252`；
  node2 `fddf02639a2898438b6f4b5da6a87245d57193fde5a4975c9eba7f6b3b35cbb2`。
- `stack-radio-math-node1/2-20261105-r1`：静态组件SRAM129687/RW129659B不变；
  非SRAM代码/RO159115/159245B，比前版各减128B。OPEN2720/构造2880B保持，
  collection算术选定752B，投影中的SP仍unknown；不是整机RAM/栈峰值。

上述路径前缀均为`artifacts/ws63-audio/`，索引/提交收据在
`radio-math-evidence-20261105-r1/`。原ROM/Flash、失败记录及上一候选均保留。

```sh
python3 tools/ws63_audio/audit_radio_math.py NEW_EQUIVALENCE
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_radio_math_audit test_wake_budget_evidence
```

这些命令只编译/读取Git及写artifacts，不烧录/复位。依赖Python3、Git、Clang、
普通C运行库；SDK构建额外使用既有venv/交叉工具链，必须串行。设备复测命令和完整
选项沿用wake-service-budget.md与两份manifest，源码提交后才烧录。

硬件待执行：先同G305/T301对照，再交换G301/T305；保留同token/ticket分段及
rejection分类、正常启停/资源、正式应用内容和丢帧。若仍失败继续查父相位与执行
预算，不通过改cache/期限或仅报告好样本宣称完成。真正AUTO/多SDU/安全恢复/
普通SLE/长测/外部时延及原M0～M5仍保持ACTIVE。

## f5e4a064 两物理映射硬件结果

源码提交`f5e4a0640ee681aac425a5b8fc5f7c2c2b249d37`，两镜像哈希见上文，
应用分区串口烧录及nRESET均exit0；输入镜像哈希不是独立Flash回读。
实际格式仍48kHz/24bit/**mono10ms/1440B**、加密4MHz、14/13、60ms缓存，
不是最终stereo5ms／30ms。每轮源请求3s，全观察45.174／45.180s，不是45s持续PCM。

| 映射／接收板 | 正式RX／数字消费 | 补零 | native RX错 | r1 late／入口拒绝 | TX adapter拒绝 |
|---|---:|---:|---:|---:|---:|
| G305/T301：305 | 268／262 | 31 | 6 | 27／2 | 8=SELECT2+PUBLISH6 |
| G305/T301：301 | 286／284 | 14 | 6 | 0／0 | 0 |
| G301/T305：301 | 273／267 | 26 | 3 | 23／2 | 6=SELECT2+PUBLISH4 |
| G301/T305：305 | 293／291 | 7 | 0 | 1／0 | 1=PUBLISH1 |

四端内容、重复、乱序及公开溢出0，每端4个正式回调CRC独立匹配。正常STOP／RELEASE
均正式异步result0，TERM／ACK成对完成；所列公开池、native TX/RX、TXPD／buffer归零、
credit2。Host峰3192／3192、3220／3192，均8192B，无越界。
原生accepted=programmed=returned=collected分别292／307及294／305；公开接受
300／307及300／306，差额分别8／0及6／1与adapter实际拒绝一致。保留原总FAIL、
历史layered观察器的失败项及TX UNCONFIRMED；没有仅为本轮修改原验收器。

相对8fde50e6的单轮G305/T301，G正式仍268，r1 late32→27、TX拒绝仍8；T正式289→286。
RF／信道图及调度可能跨轮变化，不据此声称交付率改善或全部根因解决。最终ELF少64位
商余数是直接证据，硬件收益仍未形成稳健的因果／最坏时间结论。

原始数据：`artifacts/ws63-audio/control-radio-math-g305-20261105-r2/`、
`control-radio-math-g301-20261105-r1/`，相邻`.phy.json`由原观察器生成，
`.runtime-budget.json`为新增的独立本地预算报告。`radio-math-hardware-evidence-20261105-r1/`
保存summary、index及提交收据。G305 r1首次尝试因烧录尚占串口Errno16而未开始采集，
无UART／无reset记录，保留`control-radio-math-g305-20261105-r1/`和driver日志，
不是无线失败样本；确认烧录metadata完成后才执行r2。

新增工具只读核验campaign、所选UART、PHY provenance和实际安装值，再进行精确ticket／
token预算关联；原控制／PHY结果不覆盖。152项工具测试通过，包含缺失精确wake不猜配、
错owner／ticket／时间次序／重复、不同campaign／provenance／安装失败、joined同一callback不重复计入及原FAIL保持。
首次新fixture把T的7us相位差漏记，r1仅该预期失败；修正独立预期后r2/r3通过，保留日志。
无新增固件代码变化，不重复设备构建或原算术oracle。
对旧8fde50e6 G端，源与原生各前4条ticket集合不同，新增预算报告明确无法完整关联，
不猜配、不补造比较值；该新报告FAIL不改写旧控制／PHY结果。

```sh
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > artifacts/ws63-audio/RUN.phy.json
python3 tools/ws63_audio/wake_budget_evidence.py artifacts/ws63-audio/RUN --phy artifacts/ws63-audio/RUN.phy.json > artifacts/ws63-audio/RUN.runtime-budget.json
PYTHONPATH=tools/ws63_audio python3 -m unittest test_wake_budget_evidence test_service_timing_evidence test_tx_acceptance_evidence test_radio_math_audit
```

复测仍失败，下一步回到完整时隙／运行任务／资源预算，见[radio-slot-budget.md](radio-slot-budget.md)
最新审计；不通过改cache、期限、priority或单独换A/R常量宣布完成。
当前安装G301=node1、T305=node2，已正常停止，未操作ES8311或逻辑分析仪。
## 2026-12-05 直接用粗刻度和细相位投影

上一轮 G305 的 ticket 304 通过同票号记录把一次收集过窗定位到时钟观测后、
选择完成前。565 µs 的 IRQ47 覆盖原截止。它提供了本板时序证据，无法把全部
等待归因于无线算术。[收集与 IRQ 证据](source-host-job-budget.md)

每个目标继续独立校验代次、时效和投影一致性。反投影直接做 30 位粗刻度差
和细相位差，细相位跨刻度时借一格，保留原来的闭区间 ±1 秒。这样可省掉
先换算为微秒、再除以 125 取整和取余的步骤。任务投影先排除细相位无法拉回
有效距离的远点，再做有界 32 位偏移算术。非零速率的向上取整仍用 64 位，
TCXO 端点和最终溢出检查沿用原语义。从协议开窗、源时序到最后下交复核均沿用
现有边界。本节点没有跨调用的投影状态。

主机 C 测试新增 140625 个粗刻度和细相位边界组合，全部 1718 项 ASan／UBSan
测试通过。独立验证从 `ddf140bd0` 提取上版源文件，与候选分别编译并比较
250000 次反投影和 250000 次任务投影，全部逐项一致。任务投影包含 54646 次
非零速率成功样本及 158056 次拒绝。原固定参考工具因旧 SDU 身份 ABI 与当前
类型不一致，在编译前退出。独立比较固定到本节点前一提交，只涉及两个无线
时钟接口，原参考工具和旧证据继续保留。

源码、命令、哈希及工具输出位于
`artifacts/ws63-audio/radio-coarse-fine-software-20261205/`。选定 SDK 指令和实板
墙钟结果另记。上述数据仍不能证明真实时钟误差界或稳定交付。

两份 SDK 签名构建及 1899 项工具测试通过。两个 RV32 ELF 的反投影入口均由
186 B／60 条解码指令减为 140 B／47 条，原 `div` 和 `rem` 均消失。
任务投影入口由 706 B／209 条减为 634 B／190 条，链接审计确认仍保留非零
速率的 64 位除法和零速率分支。以上是所选链接函数的静态统计。构建及旧、新
Host/Controller 库成员的核对见 `artifacts/ws63-audio/radio-coarse-fine-sdk-20261205/`。

`tools/ws63_audio/configs/pcm-radio-coarse-fine.json` 在写板前固定 G305/T301
一轮对照，保留 v3 观测及原模式。每板两段名义 3 秒源，40 秒 UART 观察，使用
230400 baud，仅写既有应用区，零重试。两板现有资源退休的实板预检已通过。

### 一轮同配置实板结果

按 `86bae9de` 完成 G305/T301 一轮，两板均保留候选。四段源的首末帧跨度
为 2.989946～3.040277 秒。原质量判据为 **FAIL**，独立重放一致。两端应用区
均完整回读 1,765,376 B，签名与擦除尾部逐字节匹配，运行代码和中断分发表通过。
两板完成同通道再次 START 和最终 RELEASE，协议资源及任务所有权退休，CPU 运行。

1207 帧公开接受，对应 728 次底层安全退休 UNCONFIRMED 和 479 次本地发送过期。
G305/T301 分别正式交付且实际消费 270/371 帧，共 547 次补零。16 份正式回调
样本的 PCM CRC 独立复算一致，记录的内容错误、重复和 ISR 应用回调均为零。
8 帧已缓存 STOP 尾帧全部消费。上一轮同角色有 773 帧完成消费，本轮为 641 帧，
单轮比较不足以解释整体交付的下降。两轮均沿用原媒体配置和门槛。

同票号且同样选择下一原生组，同时排除记录到的 IRQ／任务离开贡献可能覆盖选择
区间的样本，旧 G305 仅有 1 条，为 169 µs，新 G305 有 3 条，为 155、156、156 µs。
这是一小批本地墙钟样本，T301 在两轮均没有满足该筛选的样本。479 次发送过期中，
208 次已在 SDU 领取处过窗，101 次在时钟观测处过窗，另有 89 次选择期和
81 次发布期过期。周期 RX 另有 52 次准入迟到、21 次派发迟到和 6 次 `push_other`。

T301 第二代 ticket 304 由 `9850446 µs` 的时钟观测进入选择，原截止为
`9851786 µs`，选择完成于 `9852381 µs`。选择期间最长任务 6 离开区间为
`9851050～9851430 µs`，对应 `bt_thread_handle`。随后 IRQ47 的
`9851484～9852045 µs` 区间覆盖截止。现场队头为类型 5，索引从 8 到 9，
回读分发表指向 `evt_prog_start_isr`。两板归档 ROM 哈希一致。针对该入口的
指令核对确认它分别处理两张事件队列后触发调度，入口队头无法给出整段 IRQ 的
独占子回调耗时。继续把领取前等待与已确认的 GLE 调度区间分开追踪。

软件索引 2390 项核验通过，SHA-256 为
`e8947c1e238495e7fd0e6eb2c24c03a4b00f62ef7005d97de030df267ef600b2`。
实板索引 238 项核验通过，SHA-256 为
`05ce8e079b2cdd308661de3a423a41546ce2839a429001f60daf6d9680b9d30f`。
原始质量报告、两板 UART、完整回读与派生分析均保留。本轮 RF CRC、同包关联及
校准时延测量为零。M0～M5、换角、安全恢复、普通 SLE 和长测仍按原条件验收。

```sh
out=artifacts/ws63-audio/radio-coarse-fine-hardware-20261205
python3 tools/ws63_audio/verify_evidence.py index "$out/evidence-index.json"
python3 tools/ws63_audio/source_owner_accounting.py "$out" /tmp/ws63-coarse-fine-replay.json --round 2
python3 tools/ws63_audio/source_distribution_evidence.py \
  artifacts/ws63-audio/control-radio-coarse-fine-g305-20261205 \
  --output /tmp/ws63-coarse-fine-distribution.json --budget-partition --preclaim --replay-current
```
