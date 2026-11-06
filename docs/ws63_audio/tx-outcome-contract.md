# TX 结果、资源回收与 PCM 验收口径

2026-11-01。适用于当前 WS63 PCM goal；不缩减 M0～M5，不引入编解码。

## 四种独立事实

| 事实 | 所需证据 | 不能推出 |
|---|---|---|
| 提交接受 | 非阻塞接口接受、组件已复制并持有数据 | 已发送、对端收到 |
| 资源安全退休 | 底层不再引用；DONE 经 Host take 归还 FREE；完成回调/池对账 | 空口 ACK、成功发送 |
| 空口结果 | 本机版本经核实的 ACK、flush、期限或取消路径 | 对端正式应用交付 |
| 对端正式应用交付 | 任务上下文回调、正确代次/序号/长度、内容校验 | 已按播放期限消费 |

credit 在安全退休并由 Host 完成所有权交接后归还，不能以成功发送为前提。
失败、取消和期限清退同样要释放已安全退休的资源；未知结果保持 UNCONFIRMED。
资源仍可能被底层引用时不能强制释放，也不能清零状态假装完成。

## 本次独立复核的 Hi3322 证据

原始文件：`../hs-fbb/src/tools/pkg/bin/3322/bt_signed.bin`，452720 B。
SHA-256：`2f8226b9a9cc39e3282d312a9fc525f845b993c982e6e92cc507ad0f5b73b2da`，本机重算匹配。

参考段：`../fbb_ws53/output/iob-analysis/reference/hs_fbb_bt_segment_7.{bin,elf,dis}`。
段长 422248 B，与原始 signed 文件 `[0x34f8, 0x34f8+422248)` 逐字节一致。
段表 load=0x31f8，加 signed 头 0x300；运行地址基准 0x4a98，终点 0x6bc00。
ELF 包装的 `.text` VMA 实际是 0，不能直接用运行地址作为 objdump 的选择偏移。
审计工具先验证 ELF `.text` 等于原始段，再按偏移选择、显示地址加 0x4a98。

采用 SDK BiSheng 工具重新反汇编，保存以下四个连续区间：

| 区间 | 直接观察与推导 | 证据等级 |
|---|---|---|
| 0x22f4e～0x23054 | 0x22f8e 读描述符 +10 的字节，掩码 128；未置位跳出此完成路径 | 直接指令 |
| 0x22f9a～0x22fb6 | 读 +9 字节并掩码 32，即小端 +8 半字 bit13；未置位增加环境 +200 半字计数，置位增加 +206；两支汇入 0x22fba | 直接指令与小端位号推导 |
| 0x22fce～0x22fe8 | 分别从 +10 半字提取 bit7、从 +8 半字提取 bit13，作为日志参数 | 直接指令 |
| 0x21d34～0x21d4a | +200、+206 计数按此顺序进入统计日志参数 | 直接指令 |
| 0x22fba～0x23022 | 两支共享取节点、按条件调用 0x5b920、减少队列计数、回收节点路径 | 直接控制流；不等同逐 SDU 应用通知 |
| 0x22720～0x22840 | 对节点期限与当前参考作模计数比较；满足期限条件可不依赖 DONE 检查进入清退；随后调用回收路径并增加 +206 计数 | 直接分支与期限清退推导；未推定时间单位 |
| 0x22840～0x22900 | 另一待发送队列按期限比较出队、回收，并增加 +206 计数 | 直接分支与清退推导 |

对应 XML：`../hs-fbb/src/interim_binary/3322/bt/build_hso_cfg/hso_database/xml/base/bt_core/evt_task_gle_iob.c.xml`。
物理第 23 行给出 `tx_ack, tx_flushed`，第 55 行给出 `ble_txdone, ble_txpld_flush` 的参数顺序。
结合上述参数位置，将 +200/+206 解释为 tx_ack/tx_flushed，将 +10 bit7/+8 bit13 解释为 TXDONE/TXPLD_FLUSH。
这是二进制与诊断字典交叉推导，不是恢复出的 C 类型或硬件验证。
编译日志 token 分别为 0x88fa17e3、0x88fa3e0b，XML ID 为 0x88fa17e5、0x88fa3e0d；低位存在差异，不能宣称整个 ID 完全相等。
参数顺序及高位位置一致；完整日志 token 编码规则未在本次审计证明。

证据结论：DONE 是进入该完成处理的条件，仍要区分 flush；两类结果都进入资源回收。
此证据没有证明逐包应用通知、自动重传、默认无线周期或 Hi3322 音频效果。

可复现输出：`artifacts/ws63-audio/hi3322-controller-tx-20261101-r7/`。
`result.json` 保存原文件/工具/XML/段表哈希、命令和 11 个指令地址锚点；四个 `.asm` 保留上下文。
工具增量入口：

```sh
python3 tools/ws63_audio/audit_hi3322_reference.py NEW --controller-tx
python3 tools/ws63_audio/test_hi3322_reference.py NEW_TEST --controller-tx
```

仅读取参考文件，在新的 artifacts 目录输出，不烧录、不复位、不修改 SDK。
`hi3322-controller-tx-tests-20261101-r3` 的真实输入、错误镜像、错误段三组检查通过；这是提取/版本/解码保护测试，不是语义或硬件通过。
早期 r1～r5 产物保留：包括输出路径、VMA 和解码扩展选择问题。r2～r4 的提取成功标志不能当成语义复核通过；r5 的锚点检查明确拒绝了把压缩整数读解释成浮点读的配置。r6 已通过地址与指令锚点，当前采用补充审计脚本自身哈希的 r7。
原始输入哈希在所有共享记录中一致，未修改侧线程文件。

## WS63 边界

本机 `libbgtp.a` SHA-256：`017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。
`tx-unconfirmed-abi-20261101-r1/result.json` 中该库及七份审计输出再次核验匹配。

- `evt_task_gle_iob_status+0x14..0x24` 检查 +0x0A bit7，或 +0x08 bit7；后者是另一回收条件，硬件语义未确认。
- `evt_task_gle_iob_free_tx_prog_queue+0x28..0x2e` 明确由软件设置 +0x0A bit7，随后调用 node_free。仅这一事实就足以否定“该位置位必然代表空口成功”。
- +0x0A bit7 在原厂完成/调度/清理链路中被复用，不作唯一成功判据。本次没有重新证明全部硬件写入者及所有 ROM 分支。
- 不把 WS63 +0x08 bit7 命名为 TIMEOUT 或 TXPLD_FLUSH；也不把 Hi3322 的 +0x08 bit13 套到 WS63。
- 正式实现继续保留原始状态字和 `AUDIO_E_TX_UNCONFIRMED`。已知本地期限、取消、安全错误仍按其真实路径单独报告；所有安全退休结果都归还 credit。

尚未识别 WS63 flush 不等于无法交付。实际 flush 可能造成缺帧，按期限清退也能防止旧 PCM 积压。
辨认状态位改善分类和排障，不会自动改善吞吐或延迟。此审计是独立支线，不阻塞启停、异常回收、自动恢复、持续 PCM、安全或普通 SLE 回归。

## 对现有总门槛的审查与报告规则

`tools/ws63_audio/pcm_session_evidence.py` 中历史 `pcm_tx_success` 等价于 `END.tx_error==0`。
端点把所有非 OK 完成，包括 UNCONFIRMED，计入 tx_error；所以该门槛混合了“缺少空口结果能力”和“已知失败”。
不能以它为唯一依据报告“PCM 没传通”，也不能因为对端收到就把 UNCONFIRMED 改成 OK。

历史结果、退出码及原始日志保留，不回写成通过。本次不修改公开完成接口，也不放宽现有验收器使当前轮通过。
阶段报告必须同时列出以下独立维度；历史 combined FAIL 仅作为原判据的记录：

| 维度 | 当前 7efbda1d 两轮角色交换证据 | 尚未证明 |
|---|---|---|
| 应用交付 | 每种映射 G/T 正式回调 197/200 帧；两代次内容摘要独立校验，内容/重复/IRQ 错误 0 | 一小时/24 小时、按期限 ≥99.9% 全量交付 |
| 数字消费 | G/T 消费 184/194 帧、STOP 后取消 13/6 帧；补零 0，取消不计成功消费 | 可靠跨端时钟校准及 ≤100ms E2E 上界 |
| 资源回收 | 每次 STOP 池为 0、credit=2；最终原生节点/TXPD/缓冲/RX 队列为 0；跨轮层间数量可对账 | 故障恢复、1000 次循环、加密路径完整资源上界 |
| TX 状态能力 | G/T 200/207 次安全退休结果为 UNCONFIRMED，原始状态保留 | 逐 SDU ACK/flush 分类 |
| 总体 M0～M5 | 未完成 | 自动恢复、安全、重配置、持续运行与全部回归等原要求 |

下一次调整机器报告时应新增独立维度，不把多个事实折叠为一个布尔值；分清“观测到短测交付”“指标未验证”“已知失败”和“状态未知”。
保留历史 `pcm_tx_success` 作为旧断言，不能替代 M0～M5 的业务交付率、消费期限、恢复和长测门槛。

## WS63 +0x08 bit13 实测设计与结果

本次以 bit13 为待证假设，不命名为 WS63 TXPLD_FLUSH。新增观测不写描述符，
不改变原厂 status()、超时、退休、credit 或公开完成结果；没有人为置位后宣称硬件支持。

`ws63_native_tx.c` 在原厂 prog_tx_node 返回后记录 PD+8，在真实 node_free 入口
记录 PD+8/+10、调用返回地址和当时 paused/live 状态。原有 IRQ 临界区内仅增加有界字段保存。
Host take 后统计固定四个 `(PC, context)` 桶；超出桶容量明确计入 overflow。
每桶 b13_00/01/10/11 表示装载后 bit13→退休 bit13；or8/or10 是退休原始字的按位 OR，
不能替代逐包关联。context bit0=paused，bit1=!live；不是原厂退出原因。
返回地址需按同一候选 ELF 的实际调用指令解析；软件期限清理与正常完成共用函数，
仅定位到该函数不能证明某次经过期限分支。没有跨端序号关联，不能单凭置位率推导丢包率。

原生 TX 池安全关闭后，在任务中打印 TX_RAW_SCOPE/TX_RAW_SOURCE。若未能关闭，缺失报告
必须标记未采集，不作零次置位。此轮覆盖正常两次启停及远端硬复位；待确认其是否真正触发
原生期限退休，不把提交前软件过期当成硬件 flush。继续保留 UNKNOWN/UNCONFIRMED。

主机 `host-tx-bit13-20261101-r1`：35 项 ASan/UBSan 模型通过。新模型人为枚举
bit13 装载/退休组合、两个 bit7、四种 live/paused 上下文共64次，验证复制保存、分类不变、
每次 credit 安全恢复；这是观测实现测试，不是硬件位定义证据。
`tx-bit13-observer-tests-20261101-r1.log`：28 项既有与新增 PCM 证据解析测试通过。
`pcm_observation_evidence.tx_raw_observation` 仅核对日志数量和桶统计，作为独立 JSON 项；
不改变历史总判据，不把解析 PASS 当作 TXPLD_FLUSH 语义通过。

首次候选 de95f2fb 的正常两次启停：G/T 原生退休200/204次，bit13均为0（含T暂停时1次）。
正式回调194/200帧；G补零1次，restart观察未通过，不能写成PCM验收成功。
日志 `control-pcm-bit13-forward-20261101-r1` 与独立重放一致。
首次远端复位 `control-pcm-bit13-reset-server-20261101-r1` 看到存活端池回收，
但外层会话退出未到 TX_RAW 打印条件，因此该轮没有完整 bit13 证据，保留原始失败。
后续候选把原始观测输出移到 `tx_final_valid`（真实 TX close 成功）后，独立于外层
会话退休，不改变清理或故障结果；每绑定代次最多一次。只有进一步硬件复测才能确认该出口。

修正后候选 bd1a1967：两端 PCM 构建、32 项链接检查与定时器审计通过。
交换实体角色，G=23121305、T=23121301，分别在两端正式 START 后400ms通过 nRESET 复位对端。

| 设备实验 | 完整采样的存活端 | 原生退休样本 | 装载后/退休 bit13=1 | 观测到的调用路径 |
|---|---|---:|---:|---|
| reset-server r2（复位T） | G 23121305 | 55 | 0/0 | flush_and_free_txnode 55次 |
| reset-client r2（复位G） | T 23121301 | 69 | 0/0 | flush_and_free_txnode 68次；free_tx_prog_queue 1次 |

路径名仅定位调用者，不是每个 SDU 的空口结果或逐次期限分支证明。
T 端最后一次样本 context=2（!live），返回地址0x317a46，指向同一 ELF 的
`evt_task_gle_iob_free_tx_prog_queue+0x30`；原始 +8=0、+10=0x80。
静态调用前两条关键指令为 `ori ...,128`、`sh ...,10(...)`，符合软件设置 DONE 后清理。
G 正常退休返回地址0x316c62，T 为0x316ce2，均是对应函数+0x62，不能跨固件混用PC。

两轮存活端在约2秒、5秒故障快照均显示公开TX/RX池、原生RX队列、TXPD与缓冲归零，credit=2；
前者有1个待发，后者有待发/完成记录，经任务收取后安全清空。它们不证明2秒内完整停止上界，
也没有证明自动恢复：固件仍停在故障阶段，未重新交付PCM；RX取消场景未触发，原验收继续FAIL。
被复位设备的在途统计因复位丢失，不能计为安全退休样本。

截至上述实验，没有观察到 bit13 置位，也没有足够证据确认它就是 WS63 TXPLD_FLUSH。
只能排除“这些已测路径的每次退休/软件清理都会将 bit13 置位”；不能推出该位永久保留或硬件不支持。
没有修改它、没有人为强制硬件 flush、没有逐包分支跟踪或完整硬件写入/清除历史；
正常完成与软件期限退休可能经过同一函数。真正的硬件 flush 判据仍未知。
`+8 bit7`、`+10 bit7` 和 UNCONFIRMED 契约保持不变，主线故障恢复不以该位鉴定为前置条件。

交换角色正常对照 `control-pcm-bit13-reverse-20261101-r2`：G/T退休200/207次，
bit13装载后及退休时全部0。正式回调197/200、数字消费184/194帧，内容错误/重复/补零0；
该轮软件重启观察通过，完整PCM仍不通过原总验收。正反映射各只有2个1秒流，
不是1小时/24小时结果，无跨端时钟误差上界，不宣称≤100ms E2E。

有效完整观测总计935次（正常404+407、故障存活端55+69），没有bit13=1，桶溢出0。
首次缺失故障日志不加入分母，也不把复位设备的未退休数据计入。
四组来源均映射回各自ELF的真实调用后指令；原始记录/独立重放/固件与源码核对见
`artifacts/ws63-audio/tx-bit13-evidence-20261101-r1/release.json`。

### 2026-11-02：复核及持续 PCM 样本补充

针对“+0x08 bit13 在 WS63 是否有效”的再次核查，复用已结束的两轮60秒双向实验，
没有重新烧录、复位或修改描述符，也没有打断其他任务。固件源码为930416237，
构建及正式PCM交付记录见 `sustained-pcm.txt`；以下只核对原始位观测。

| 原始日志目录（artifacts/ws63-audio/ 下） | G / T设备 | G / T退休次数 | 装载/退休bit13置位 | 桶溢出 |
|---|---|---:|---:|---:|
| control-pcm-duration60-20261102-r1 | 23121305 / 23121301 | 6000 / 6001 | 0 / 0 | 0 |
| control-pcm-duration60-reverse-20261102-r1 | 23121301 / 23121305 | 6000 / 6001 | 0 / 0 | 0 |

使用现有 `pcm_observation_evidence.tx_raw_observation()` 从四份原始UART重新解析，
核对所有退休数量、各桶四种位转换计数与原始OR字段。新增24,002次完整观测均通过
记录一致性检查；加上先前935次，所列实验共24,937次，仍未观察到bit13置位。
两轮T端各有一次paused上下文退休，不能将paused自行解释为硬件flush。
两轮原始完整验收结果仍为FAIL；观测一致性通过不是FLUSH语义或M0～M5通过。

原证据索引222项已复核：217项当前文件哈希匹配；5项随主线演进的正式工具按
原记录提交9b77ffeb0读取Git内容，哈希均匹配。没有将工具后续修改误报成原始证据损坏。
复核结果、输入SHA-256和一次性复核脚本保存在
`artifacts/ws63-audio/tx-bit13-sustained-review-20261102-r1/{result.json,verify.py}`，
复核时HEAD为ede2e7493。正式解析器继续复用上述已纳入Git的工具。

结论仍是**未证实**，而不是“有效”或“永远无效”。尚缺硬件期限/flush分支被确实触发、
该位写入及清除时序的证据。后续若做定向期限实验，须区分提交前软件丢弃、原生软件清退
与硬件处理，记录同一TXPD的装载、退休、真实分支及对端正式回调；不能仅手动置位后
读取相同值便声称硬件支持。此前两处bit7与UNCONFIRMED契约、资源安全退休后归还credit
的规则均保持不变；本支线不阻塞PCM启停、恢复、安全与普通SLE主线。

### 2026-11-02：一小时失败实验中的新增原始观测

`control-pcm-duration3600-20261102-r1` 已正常结束，固件源码仍为930416237，
G=23121301、T=23121305。从原始UART重新运行既有 `tx_raw_observation()`，
与原报告完全一致：G退休360,000次，T退休359,995次，全部装载/退休转换均为
`b13_00`，没有bit13置位、漏收退休或统计桶溢出。T其中1次在paused上下文。
两端credit最终均为2，queued/inflight/done均为0；这是资源对账，不是空口成功。

调用地址按各自ELF重新核对：G `0x31a1aa`、T `0x31a232`，均为
`evt_task_gle_iob_flush_and_free_txnode+0x62`。该函数包含共用退休流程，
不能仅据函数名认定每次走过期限flush分支。本轮没有人为置位或修改描述符。

加上前述24,937次，列出的完整观测累计 **744,932次，bit13置位0次**。
仍然只能回答“这些实测路径未观察到该位有效”，不能确认该位就是WS63的
TXPLD_FLUSH，也不能证明所有条件下都无效；公开结果继续UNCONFIRMED。

本轮正式PCM长测真实失败：两端应用回调及数字消费均停在65,521帧，随后
周期重组层大量拒绝stale/duplicate，补零不能计为接收。详见 `sustained-pcm.txt`。
未将这项失败解释为bit13、空口丢失或仅仅TX状态未知；尚需独立定位原生计数回绕。
完整验收原始FAIL和独立重放均保留，未修改验收器。

证据索引 `artifacts/ws63-audio/pcm-duration3600-evidence-20261102-r1/release.json`
包含373项文件，逐项SHA-256复核全部一致；`independent-check.json` 保存本次
原始位解析、精确调用地址和索引SHA-256。两端固件哈希及构建/重放命令见
`sustained-pcm.txt`。本次复核基于fcc6eb912工作树，仅修改说明、读取已结束实验，
没有重新烧录、复位或干扰运行中的任务。bit13鉴定继续作为独立支线，
不阻塞正式PCM接收、启停恢复、安全和普通SLE修复。

### 2026-11-02：计数进位候选的原始位复核

针对用户再次提出的 bit13 实验，先复用已经结束的
`control-pcm-counter-carry-20261102-r1`，没有重刷或打断正在运行的反向角色采集。
生产源码提交 `38b385d91`；固件哈希和正式 PCM 结果见 `native-counter-carry.txt`。
G=23121301 退休72,000次，T=23121305退休71,998次：新增143,998次均为
装载/退休 `b13_00`，无统计桶溢出，原始计数一致性检查通过。
加上前述744,932次，本文已列完整观测累计 **888,930次，bit13置位0次**。
两端原始半字 OR 分别为 +8=0x007f/0x00ff、+10=0x0188/0x0188；
OR 是总体观测，不可解读为某个 SDU 的完整状态。

本轮返回地址按各自 linked.asm 复核为 G `0x31af72`、T `0x31affa`，
均在 `evt_task_gle_iob_flush_and_free_txnode+0x62`，紧随真实 node_free 调用。
这仍不能区分单次软件期限分支与正常退休，也不证明曾触发硬件 flush。
只读抽样未涵盖两次读取之间可能的短暂置位/清除；不能据此宣布该位永久无效。
不要手工置位并读回后就宣布支持，也不要改用该位判定 TX 成功或归还 credit。
结果继续 UNCONFIRMED；安全退休后资源回收与对端正式接收分别统计。

证据：`artifacts/ws63-audio/tx-bit13-counter-carry-review-20261102-r1/result.json`，
包含原始 UART、解析器、源码、各自反汇编及旧索引哈希、原始位解析和调用指令。
旧硬件索引364项已核对：363项当前字节一致；正在完善诊断入口的
`tools/ws63_audio/control_campaign.py` 按本次复核提交 `bff887fd7` 的 Git 内容匹配，
没有覆盖工作区修改或误判历史数据损坏。复核命令复用现有正式工具：

```sh
python3 tools/ws63_audio/analyze_control.py artifacts/ws63-audio/control-pcm-counter-carry-20261102-r1 --output /tmp/ws63-counter-carry-review.json
python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py
```

6项解析器测试通过。原实验总结果仍为 FAIL，复核不调整验收器，
也不把原始位计数检查当作 PCM 或 FLUSH 语义验收。本次尚在采集的反向角色轮次
不加入上述分母。下一项真正有区分力的位鉴定需要确认硬件期限触发并追踪写入/清除，
单纯重复正常流量不能补足这一证据；它不阻塞主线启停、回收、恢复及安全回归。

### 2026-11-02：反向角色记录复核及当前回答

本次读取已结束的 `control-pcm-counter-carry-reverse-20261102-r1`，没有烧录、
复位或修改描述符，也没有覆盖当前未提交的启动供给观测代码。该实验的硬件结果
此前已记录于 `native-counter-carry.txt`；这里补齐 bit13 支线的独立核对与累计数，
不把同一轮记录当作新做了一次硬件实验。

| 设备/角色 | 完整退休记录 | 装载后 bit13=1 | 退休 bit13=1 | 桶溢出 |
|---|---:|---:|---:|---:|
| 23121305 / G | 72,000 | 0 | 0 | 0 |
| 23121301 / T | 72,004 | 0 | 0 | 0 |

T 有一次 paused 上下文退休，仍不能自行称为硬件 flush。使用该轮归档解析器重新
解析 UART，原始位结果与旧索引逐项相等。557 个证据文件 SHA-256 全部与旧索引
一致；分别以对应构建的 linked.asm 确认返回 PC 为 G `0x31af72`、T `0x31affa`，
均在真实 node_free 调用之后，位于 `evt_task_gle_iob_flush_and_free_txnode+0x62`。
函数名不证明具体退休走了期限分支。生产源码 `38b385d91`，固件 SHA-256：

- node1/G：`fca97d43d6e2c40c9f72d90ab92e38b974f0698e10a3d5086ea934f1970af68a`
- node2/T：`94b3a2c8653802f8d6d4a31eb1dabcaa7c46f7358a06c35effa0e620073b52d4`

加上此前 888,930 次，本说明列出的互不重复完整观测为 **1,032,934 次，装载后和
退休时均未观察到 bit13 置位**。这是已测采样点的结果，不能排除两次采样之间的
短暂变化，也不能排除未触发的硬件条件；不作独立随机样本的概率推断。

对“在 WS63 上有效吗”的当前回答仍为 **未证实**。不能将该位纳入成功、超时或
credit 的判定。下一步有区分力的实验必须先建立 WS63 原生发送期限的可控触发点，
确认同一 TXPD 已装载且真正经过硬件期限处理，分别观察正常对照与期限处理，
并排除 Host 提交前过期及原生软件清退。手工置位后读回不证明硬件语义。
该定向实验尚未完成，不阻塞 PCM 主线；公开结果继续 UNCONFIRMED，资源安全退休
后归还 credit，空口结果与正式应用交付独立报告。

本次审核基线 `c2ebaaf74`，输出位于
`artifacts/ws63-audio/tx-bit13-reverse-review-20261102-r1/result.json`，记录 UART、
解析器、旧证据索引哈希、真实调用指令及固件身份。原完整验收仍为 FAIL。
完整解析重放最初因归档未包含 `pcm_recovery_evidence.py` 失败；从原审核版本
`ff1196f932876ecfc53c2d9fb3554526c6f80952` 提取该依赖后，完整结果与原报告相等。
保留两次重放日志，不改原归档文件。以下只读命令可重现，退出 1 是原总验收 FAIL：

```sh
replay_deps=$(mktemp -d /tmp/ws63-bit13-replay.XXXXXX)
git show ff1196f932876ecfc53c2d9fb3554526c6f80952:tools/ws63_audio/pcm_recovery_evidence.py > "$replay_deps/pcm_recovery_evidence.py"
PYTHONPATH="$replay_deps" python3 artifacts/ws63-audio/control-pcm-counter-carry-reverse-20261102-r1/analyze_control.py artifacts/ws63-audio/control-pcm-counter-carry-reverse-20261102-r1 --output /tmp/ws63-bit13-reverse-review.json
```

以下为前述早期 bit13 专用候选的镜像与复现命令，勿混同本节计数进位候选。

候选应用镜像SHA-256（bd1a1967，build-pcm-bit13-node{1,2}-20261101-r2）：

- node1/G：983a6644c01ef4edffb90138200ceb6f6b56cb3af0a2b7c719b2930dd6b143b2
- node2/T：972406f23d9d02251cc174e26e266b8c208ac977faa22d02200ce0ac58728e90

复现：

```sh
# 节点分别以N=1/2串行构建，NEW必须是新目录；不自行接触硬件。
TMPDIR="$PWD/artifacts/ws63-audio/native-start-milestone/tmp" python3 tools/ws63_audio/build_audio.py NEW --control-node N --service-db --service-properties --service-config --service-channel --pcm-session --pcm-restart
python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/NEW artifacts/ws63-audio/NEW_STACK
python3 tools/ws63_audio/audit_timer.py artifacts/ws63-audio/NEW NEW_TIMER
# 以下两项会烧录应用分区/复位设备；仅使用已授权301/305。
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/iso_probe/serial_flash.py SERIAL artifacts/ws63-audio/BUILD artifacts/ws63-audio/NEW_FLASH --entry ws63-audio --baud 460800
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/control_campaign.py NEW_RUN --node1-build artifacts/ws63-audio/BUILD_G --node2-build artifacts/ws63-audio/BUILD_T --client-serial 23121305 --seconds 60
# 故障试验在上一条增加二选一：
# --reset-server-after-stream-ms 400 / --reset-client-after-stream-ms 400
# 仅读取UART和campaign元数据，不接触设备；原总FAIL导致退出码1，保持原结果。
python3 tools/ws63_audio/analyze_control.py artifacts/ws63-audio/NEW_RUN --output artifacts/ws63-audio/NEW_RUN/independent-replay.json
```

每份campaign保存实际复位命令、时间触发与镜像身份；候选manifest与release记录
编译源文件对提交的逐文件比较、ELF/map/bin哈希。输出解析通过仅证明统计完整性。
上述早期实验结束时设备为305 G/node1、301 T/node2，均为bd1a1967候选，最后一轮正常释放；
主线仍需实现并验收旧资源静止后的新代次自动恢复、持续PCM、安全及普通SLE回归。

### 2026-11-02：源相位候选的既有日志补查

响应再次验证 bit13 的请求，先检查工作区及进程；未发现正在运行的构建、烧录或
采集。本次没有新烧录、复位、描述符写入或主动期限注入，复用已结束的
`control-pcm-source-origin-reverse-20261102-r1`，生产源码 `79eea1126`。
该轮是 T 端 Host 接收丢弃夹具及恢复实验，不是无线丢包或已证实的硬件 flush。

| 设备/角色 | 代次1完整退休 | 代次2完整退休 | 装载后/退休 bit13=1 |
|---|---:|---:|---:|
| 23121301 / G | 152 | 500 | 0 / 0 |
| 23121305 / T | 120 | 504 | 0 / 0 |

新增核对1276次，四个代次范围内计数相符、桶溢出均0。与前述列出的独立实验合计
1,034,210次，均未观测到bit13置位；这是列明范围的累计，不是所有实验的总数。
以各自linked.asm核对返回PC：G `0x31b8f2`、T `0x31bc8a`，都在实际
`evt_task_gle_iob_tx_node_free` 调用后，属于 `flush_and_free_txnode+0x62`。
函数名仍不能区分正常退休、软件期限清退或硬件结果。固件SHA-256：

- G：a718c03b542eb2701618afaf1d2a00c784a1dc228dea04249c011b4b3d725fd2
- T：d0dcfff5a27bd844308b7ee81739fd8ce0785fb497a6968dbb0ea65910a6e50f

归档的单代次 `tx_raw_observation` 对整份双代次日志返回FAIL（重复scope/slot），
原总验收也为FAIL，均保留。本次只在原始 `TX_RAW_SCOPE` 边界切分，调用同一个
归档解析器逐代次核对；没有修改解析器、总门槛或公开完成结果。这只证明上述原始
观测的完整性，不是PCM验收或FLUSH语义验证。首次导入缺少归档依赖搜索路径失败，
加入归档目录后完成复核；没有改动原始归档。可复现只读核对：

```sh
python3 - <<'PY'
import json, pathlib, re, sys
p = pathlib.Path('artifacts/ws63-audio/control-pcm-source-origin-reverse-20261102-r1')
sys.path.insert(0, str(p.resolve()))
from pcm_observation_evidence import tx_raw_observation
m = json.loads((p / 'campaign.json').read_text())
for sn in m['expected_boards']:
    raw = (p / (sn + '.uart.bin')).read_bytes()[m['reset_offsets'][sn]:]
    starts = [v.start() for v in re.finditer(rb'\[AUDIOPCM\] TX_RAW_SCOPE ', raw)]
    seen = set()
    for a, z in zip(starts, starts[1:] + [len(raw)]):
        r = tx_raw_observation(raw[a:z])
        assert r['pass'], r
        generation = r['scopes'][0]['generation']
        assert generation not in seen
        seen.add(generation)
        print(sn, r['scopes'], r['programmed_bit13_set'], r['retired_bit13_set'])
    assert seen == {1, 2}
PY
```

证据索引 `artifacts/ws63-audio/tx-bit13-source-origin-review-20261102-r1/result.json`
保存UART、归档解析器/依赖、campaign、原判定及反汇编哈希与真实调用指令。
同时重新核验此前反向计数进位实验索引的557个文件，SHA-256全部一致。

结论仍为 **WS63 +0x08 bit13 的 FLUSH 语义未证实**，不能将0解释为ACK成功，
也不能由未置位推出永久无效。需要真正区分硬件期限处理与软件清退的受控证据，
重复正常流量没有这一辨别力；手工置位只证明可写性。公开TX保持UNCONFIRMED，
安全退休后归还credit，正式PCM应用交付另行统计。该支线不阻塞恢复、持续PCM、
安全及普通SLE主线；M0～M5 goal保持ACTIVE。

### 2026-11-02：启动门控一小时实测复核

复用刚结束的 `control-pcm-boot-gate-hour-20261102-r1`，源码 `e638a7521`，
G23121305 / T23121301；未打断采集或重新烧录。独立重放与原总FAIL一致。
G/T 完整退休分别360000/360005次，装载及退休时bit13均为0，桶溢出0；
T有1次paused上下文。原始返回PC `0x31ce8a` / `0x31cf0a` 均以各自
linked.asm核对为 `evt_task_gle_iob_tx_node_free` 调用之后。新增720005次，
与本文此前列明的1034210次合计 **1754215次**，采样点未见bit13置位。
仅累计本文明确列出的独立实验；不据此声称所有实验或连续硬件采样覆盖。

本轮正式应用回调359995/360000帧，补零5/1，T无credit拒绝4；资源回收完整。
详见 `sustained-pcm.txt`，不能把原生退休、应用交付、按时消费互相替代。
仍无受控硬件期限处理与软件清退的区分证据，因此 **FLUSH语义仍未证实**，
零不代表ACK、未置位不代表永久无效，人工写位也不能证明硬件语义。
不修改UNCONFIRMED完成契约，不将该字段支线作为恢复/持续PCM/安全的前置条件。

证据 `artifacts/ws63-audio/boot-gate-hour-hardware-evidence-20261102-r1/`
含625文件哈希索引、逐板原始统计及返回PC的指令核查；固件哈希和复现命令见
`sustained-pcm.txt` 本轮记录。原始UART、原判定和独立重放均保留。

### 同日：选定 HCI 定时器候选的 60 秒普通 PCM 回归

`control-pcm-owned-hci-timer-20261102-r1`（固件源码 `bfa122546`）新增
G/T 6000/6005 次完整退休，bit13 装载及退休置位均0、桶溢出0；T含1次paused。
本文列明的独立实验累计 **1766220次**，结论仍为FLUSH语义未证实。
这是普通PCM回归，不是主动硬件flush注入；没有修改描述符位或放宽结果契约。
固件哈希、原始日志、返回PC核查和独立重放见 `parent-parameter-abi.txt` 及
`artifacts/ws63-audio/owned-hci-timer-hardware-evidence-20261102-r1/`。
正式RX5999/6000、G补零1仍单独记录，不能由TX字段统计推断成功或失败原因。

2026-11-07：已将late-retire正常G301 r2未下交的3项逐ticket核对：3732/5062是
SERVICE_REJECT stage=CLOCK、raw/public=-7（STALE），对应同ticket Controller trace
reason=REFERENCE，快照reference3833/5129、当前3834/5130。SERVICE_CLOCK_FAILURE全零
是显式Controller provider没有旧Host latch事务，不是一次成功读钟或ROM超时证据。
5924是PUBLISH/-8，目标5938，observed65793363、through65793776、finished65794260us。
提交前还剩413us、返回时已越窗484us；finished-observed897us含该阶段全部工作，不能
直接命名为纯memcpy或中断屏蔽耗时。1个窗口过期+2个clock stale与公开接受36013、
原生36010差额对账。结果是尚未接受，既不是安全退休，也不是空口失败。

一个局部缺口已修：native submit在复制之前已有copy_begin，但只在复制/暂态发布后
检查bounded collection window。现于同一IRQ排他、未发布的FREE槽路径，用同一
`copy_begin>after && copy_begin<=through`条件拒绝已知不合格窗口；BUSY/TIMEOUT原语义
保持。后续复制/发布检查不删，不改变deadline、counter、窗口、SDU或队列容量。
这可以避免已知无效的EM写入，不能证明5924当时入函数就已越窗，不能声称修复所有
跨窗/失期，也没有把2次STALE重试或当成功。直接按当前时间重选可能换SDU周期，
旧clock snapshot又不能跨父reference更新使用；完整异步重试必须先解决目标绑定。

主机tx-flush-model-20261107-r3实际native queue模型包含新增开窗等号/关窗越界前拒绝：
仅一次clock读取，EM sentinel全不变，free2/submitted0/queued0/inflight0/completed0，
可继续同ticket FIFO而无target/credit债；旧复制中/发布后跨窗与合法提交回收测试仍通过。
275项通过的工作区快照还包含未提交TX drain候选，不冒称仅本局部commit的全固件。
本局部修复提交前未构建SDK/烧录，证据native-window-precopy-evidence-20261107-r1，
只证明模型中的事务性拒绝；保持原失败、UNCONFIRMED、M0～M5及后续硬件门槛。

2026-11-07 44422e06 TX drain硬件四轮：48,014公开接受、48,013 native入队/装载/退休/
收集；全部native UNCONFIRMED/free2。另1个是OFF G305/T301的T301 ticket5937，CLOCK
stage1、result/raw=-7、Controller reasonREFERENCE2、snapshot6014/current6015，尚未
选择/发布原生窗，不应叫RF失败/超时。`generated65937914/observed65938807/finished65938832`
均为本机us，公开deadline66034147，target0未选择；零旧Host capture不证明ROM出错。
不自动重试或给同一SDU换下一组。旧a1三条pre-native失败及bit7/flush未知保持独立。
原始与独立总结见submission-wake-drain.md和tx-flush-hardware-evidence-20261107-r1；
正式PCM47,574/内容无错是对端应用事实，不能反向把本机UNCONFIRMED改为成功。
