# TX本地准入结果与SDU期限：语义版本1

2026-11-06，起点7326ecec。goal ACTIVE；不改变r1、2ms门槛、A/R/FT/G/P、无线参数、
播放、队列/credit或源周期。保持已批准stereo5ms/30ms及原M0～M5要求。

## 证据与旧计数的纠正

submit-drain重复ON的T301：SERVICE_REJECT_SCOPE clock10/select1、expired11；返回OFF
的T301：clock11/select0、expired11。v0的expired按通用返回码AUDIO_E_TIMEOUT分类，
不是11个已经证明的SDU deadline expiry。保留原始UART、TX_OUTCOME、接口结果及原FAIL。
对应原始日志为：

- artifacts/ws63-audio/control-submit-drain-repeat-g305-20261106-r1/23121301.uart.bin
- artifacts/ws63-audio/control-submit-drain-return-off-g305-20261106-r1/23121301.uart.bin

本机调用链为platform_transmit → audio_session_backend_transmit_origin → channel submit
→ ws63_service_timing_submit。CLOCK阶段在调用native submit_window前获取task_clock。
ws63_native_llcp_task_clock的TIMEOUT可来自clock_latch的256次MMIO有界尝试，或采样前后
跨度超过1000μs；该阶段没有检查SDU deadline，也没有交给原生TX。reference/unproject
返回错误的其它分类不重命名。现有first4 CLOCK失败没有失败子阶段快照，不能进一步认定
究竟是latch耗尽还是采样跨度超限，不根据Hi3322的TXDONE/flush语义解释它。

因此上一阶段“公开下交前过期11”仅能作为旧公开tx_expired计数的简称；准确表述应为
“公开下交前TIMEOUT11，其中CLOCK与SELECT按原scope分账”。旧SELECT的条件窗口重算
证据保持；CLOCK不能叫无线丢失、空口超时或传输失败后的资源退休。

## 实际接口变化及所有权

新增本地公开结果AUDIO_E_CLOCK_SAMPLE=-15。仅在CLOCK阶段原结果TIMEOUT，且本端已
观察到0<generated≤observed<SDU deadline时发布；原始结果仍记录-8。恰好deadline或
之后保留TIMEOUT，同时记录CLOCK原始失败，两个事实不互相覆盖。坏/回退时钟不伪造
“期限尚有余量”。其它阶段的TIMEOUT、其它CLOCK错误不变。

这是应用真实sent回调的结果变化，不是仅调整分析器：

| 情况 | sent结果及公开账 | 所有权/不能推出的结论 |
|---|---|---|
| 未过SDU deadline的本地CLOCK预算耗尽 | CLOCK_SAMPLE，tx_failed；不是tx_expired | 没有原生SDU引用，公开copy/credit可回收；未发送，不是空口失败 |
| 已观察到deadline到达，或SELECT收集窗口超时 | TIMEOUT，tx_expired；保留阶段/原始结果 | 不等同控制器flush；具体本地窗口/公开期限按证据区分 |
| 已被原生接受，实际安全退休但空口结果未知 | TX_UNCONFIRMED，tx_unconfirmed | 保持真实退休后归还credit；不等于对端正式交付 |

core本来就将未接管引用的backend失败通过同一个sent通知；新结果只进入现有tx_failed
分支。endpoint.tx_error仍统计一切非OK，正式RX/按时消费、质量失败及原总判据不放宽。
不重试、不换目标组、不重新生成或移动r1，不延长任何deadline。STOP/取消/原生在途
引用及真实完成路径均未修改。之后若做重试，必须另证同SDU/同收集组、剩余预算和所有权，
不能将本结果当许可。尚未证明这次分类会改善任何交付或时延。

## 版本、观测及复现

service-timing构建声明pcm_tx_rejection_semantics_version=1，无新增实验档位/开关。
campaign要求两端显式同版本；旧manifest缺字段为0，不能混合。新SERVICE_REJECT_SCOPE
带version1及clock_sample独立原因计数，first4 SERVICE_REJECT带raw_result。固定容量仍4，
无新载荷队列、逐帧输出、堆分配或ISR应用逻辑，也没有改原取钟次数和1000μs限制。

build_audio校验最终镜像包含新版本格式/原始结果格式；正式PHY观察器复用原有
rejection_observation。新版本核对阶段/发布结果/原始码/本地deadline、scope计数及
TX_OUTCOME failed≥clock_sample、expired≥adapter expired。后者为必要分账，不能代替
逐ticket硬件完成证明；公共core可能另有过期或失败。旧版保留旧码，仅追加解释，不改写
旧报告。未知原生位、未采样失败子阶段及物理误差界继续UNKNOWN。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_wake_budget_evidence test_pcm_profile test_service_timing_evidence test_control test_stack_audit
python3 tools/ws63_audio/phy_evidence.py RUN
```

这些为主机/离线命令，不修改设备；SDK复用原60秒OFF driver-command，仅更换输出名。
既有serial_flash/control_campaign仍会烧录/复位，须在旧会话实际退休后执行。接收时间
契约、分布、绝对播放轴和业务预算沿用delivery-time-contract.md及business-receive-budget.md。

## 验证边界与接续

首版模型及SDK已形成，但在烧录前的边界复核发现缺少“CLOCK超时且SDU期限也到达”的
重叠处理。首版未烧录；原件保留，修订版新增deadline前/恰好/后模型及公开失败计数见证。
软件最终结果、固件哈希、静态预算和硬件实际结果在后续记录；不拿主机通过代替硬件。

本地CLOCK子阶段、Host执行内跨target与真正唤醒等待、原生RX错误仍需独立排障。
可靠响应/时钟/持有界、业务AUTO/正常0x25-26生效/回退、多SDU/重传、软件启停/恢复、
完整安全/SLE及长测没有因本次分类完成。维持当前隔离基线，不能用新tx_failed分类隐藏
旧expired、补零或未交付。

## 最终软件验证（尚未烧录）

- host-tx-clock-class-20261106-r2默认235/235、大池r2为236/236，ASan+UBSan通过；两份
  快照各260份组件C/H与定稿一致。真实service timing/channel模型验证两无线角色、仅
  CLOCK超时映射、原始码、未调用publish、其它错误/SELECT超时不变、恰好/超过SDU deadline。
  真实公开core模型验证一次失败回调、tx_failed而非tx_expired、copy/credit归还、旧完成
  不能重复归还、下次显式提交及真实UNCONFIRMED完成；不等于硬件成功。
- tx-clock-class-tools-20261106-r3.log共206项通过，含新旧版本/混合/未知/坏原始码、
  CLOCK与SDU deadline重叠、公共failed/expired不足及原SELECT条件重算反例。
  新工具重放重复ON和返回OFF的v0日志仍保留5950/5947、5933/5944正式RX及full_acceptance=false；
  没有覆盖旧JSON/UART。重放输出为tx-clock-class-legacy-{repeat,off}-replay-20261106-r1.json。
- build-tx-clock-class-node1/node2-20261106-r2均串行SDK通过，清单472/472、471/471；
  各260份组件C/H与定稿/模型一致，声明TX语义v1。signed SHA256：
  node1 `d57766c8b00f0d4211fbb6726425a75dc8db790d6df54e190a8f17fd338d0b17`；
  node2 `db522bf3769e35aa3393e13457841672bb91fba2b7a19eee89a311e1e62a8813`。
  实际配置复用60秒OFF基线，submit-drain保持关闭；没有更改空口报文/能力或参数协商。
- 组件SRAM输入149177B/RW149149B，比同配置OFF基线增加8B固定元数据；代码/RO两端
  196506/196628B另账，不含厂商/padding/动态/任务栈/Controller EM。所选OPEN2720/构造
  2880B不变；submit入口144→160B、quiet rejection printer96B不变，仅局部入口预算。
  硬件新水位未测，不能借旧3620/8192或3604/8192当新固件结果。

原模型/SDK r1保留但未烧录，r2才含SDU期限重叠守卫。首个stack_audit命令误给artifacts
之外的输出路径，被工具拒绝、未创建输出；正确命令及拒绝日志一起保留，不作为有效审计。
构建精确argv、ELF/map/固件/模型/原始日志/工具及文档源哈希冻结于
artifacts/ws63-audio/tx-clock-class-evidence-20261106-r1/index.json，commit-receipt关联Git。
本软件里程碑尚未复位/烧录，设备仍7326ecec所记录的G305/T301 OFF正常静止；下一步
用修订版两板交换角色，核对真实CLOCK_SAMPLE/原始码/公开失败、正常退休与正式PCM，
没有CLOCK失败的轮次应报告未触发，不能以注入或控制器完成代替正式应用证据。

## ec9e28d8 两板实际验证

后续诊断软件见clock-failure-capture.md：默认关闭，直接保留失败子阶段/已读latch值，
不改本页结果契约或预算。下方ec9e28d8推导继续保持其证据等级，尚不能改成已知硬件根因。

软件提交ec9e28d89b3fc69831a5d24db07c32dbc8b58011，上文r2两signed镜像。四次应用区
烧录/nRESET均退出0且哈希匹配；先G305/T301，确认正常STOP/RELEASE及真实资源退休后
才交换为G301/T305。目前后者正常静止，没有本轮构建或实验仍在运行。没有操作GPIO/LA、
I2S或ES8311/功放，未增加校准/E2E测量。

仍为隔离48kHz/LE24/mono、1440B/10ms、PSK4M双向PCM、60ms缓存、2ms本地cutoff，
submit-drain关闭；不是stereo5ms能力验收。两轮目录分别control-tx-clock-class-g305-
20261106-r1及control-tx-clock-class-g301-20261106-r1，均位于artifacts/ws63-audio。
完整观察100.201206s /100.005352s，与配置60秒源分账：

| 源端顺序 | 实际生成首末跨度μs | 首帧至实际源关闭μs | public提交 | native安全收回 | CLOCK_SAMPLE / expired |
|---|---:|---:|---:|---:|---:|
| G305 | 59990142 | 59999915 | 6000 | 6000 | 0 /0 |
| T301 | 60029525 | 60047057 | 6004 | 5992 | 12 /0 |
| G301 | 59990156 | 60000068 | 6000 | 6000 | 0 /0 |
| T305 | 60029537 | 60046013 | 6004 | 6004 | 0 /0 |

源first_index0、last=generated−1，skip/reject/clock_errors0。两端版本均1。T301 scope
CLOCK12/clock_sample12，公开TX_OUTCOME failed12、expired0，与全部public未进入native
的12次对账。native23996全部仍UNCONFIRMED，不能当作空口成功；公开callback的既有
tx_error仍按全部非OK计，不伪装12次失败传通。另一映射CLOCK错误0，**该分支未触发**，
不是其硬件排除性证明；deadline重叠分支本轮仍只有模型，未注入假硬件成功。

T301保留first4 raw=-8/result=-15的ticket3887/4827/5179/5220；同板generation→observed
为392/365/381/415μs，SDU deadline尚余98789/98732/98636/99398μs，明确不是公开SDU
deadline到达。CALL→CLOCK在generation完成之后、observed之前；若保留调用顺序及本地
TCXO单调成立，则其采样前后>1000μs分支被该上包围排除，优先核查256次latch尝试耗尽。
这是**静态调用链加本地日志的条件推导**，不是失败寄存器/循环次数直接捕获，不推广到
另外8次未保存子现场的CLOCK失败。独立*.clock-inference.json保存假设和逐ticket值。
本轮没有增加latch尝试次数、解除IRQ排除、移用Hi3322字段或改为无界等待。

| 接收端 | 正式有效RX/对端public提交 | 有效数字消费 | native RX错误状态 | 完整帧Host late | app本地cutoff超差 | 补零 |
|---|---:|---:|---:|---:|---:|---:|
| G305 | 5936/6004 | 5931 | 48 | 4 | 245 | 64 |
| T301 | 5935/6000 | 5931 | 65 | 0 | 11 | 65 |
| G301 | 5966/6004 | 5961 | 33 | 1 | 166 | 34 |
| T305 | 5989/6000 | 5985 | 11 | 0 | 31 | 11 |

这是包含正常停止尾部及下交前失败的整段分母，比例98.8674/98.9167/99.3671/99.8167%，
不是校准稳态按期限交付率，也没有达到原99.9%目标。旧peer-native分母另存于汇总，
不以排除CLOCK失败提高业务交付率。正式23826、有效消费23808，相差18为正常STOP
cancel_after，expire_after0。正式字节/选中消费字节按各自计数×1440另存；补零不计有效字节。
157个native错误状态、5个Host late、12个CLOCK失败和174次补零的单位/身份不同；即使
数值恰好相加相等，也不构成逐帧丢失原因分区，更不能一律叫无线丢包。原FAIL保持。

| 接收端 | 周期偏差μs /样本数 | 正式回调偏差μs /样本数 | source due→Host离开maxμs /超旧3ms次数 | marked Host callback maxμs |
|---|---|---|---|---:|
| G305 | 86..2096 /5940 | 456..2800 /5936 | 3114 /3 | 3405 |
| T301 | 83..1829 /5935 | 460..2193 /5935 | 3375 /22 | 3562 |
| G301 | 89..2204 /5967 | 468..2601 /5966 | 3220 /4 | 3286 |
| T305 | 1..1810 /5989 | 472..2154 /5989 | 3063 /1 | 3301 |

完整两处分布invalid/early/saturated0，分母不同；条件latest不是物理r1上界，453个
正式回调本地超差不能被“periodic只late5”掩盖。5个保留Host late均在实际公开STOP之前，
不能改作停止取消；CLOCK分类与这5个失败不同链路。30次源作业超旧3ms仍保留，有限
3375/3562μs不是可靠未来响应界或可授予AUTO的值。不据本轮较少overrun推断分类优化了CPU。

四端正常终止ACK/对端终止、原生submitted=programmed=returned=collected，对应
6000/5992/6000/6004；native queued/inflight/done、TXPD/buffer、关联及公开TX/RX/
原生RX池归零，credit2，fault/owner_fault0。正式bad/重复/乱序/溢出及ISR回调观测0。
正常阶段栈峰为3400/3460/3400/3764B，size8192、overflow0，包括配置/OPEN/START/
稳态/STOP/RELEASE；仍非全部ROM/IRQ/安全异常/恢复上界。原control-result/exit1及
1440B legacy aggregate未覆盖、原严格质量失败均保留，不将分账完整性当质量通过。

每轮phy/business-review/kernel-context/wake-budget及source-time/receive-budget/
periodic-causes/distribution独立报告、命令/退出值、原UART和固件哈希冻结在
tx-clock-class-hardware-evidence-20261106-r1/index.json，commit-receipt对应阶段Git。
汇总为tx-clock-class-hardware-summary-20261106-r1.json；软件索引/r1限制及旧失败不变。

接续先有界采集latch失败子阶段/寄存器/耗时，保留IRQ及活parent/代次验证，不盲目增加
256或1000μs；并独立拆分Host已执行跨target与真正唤醒等待。另已确认源START对齐后用
origin+index×period，后续源相位相对无线时钟的持续跟踪需独立实现/验证，不从当前Host
到达抖动反推漂移，不直接改源相位或协议r1。可靠响应/时钟/全池持有界、业务AUTO与正常
0x25/26更新/回退、多SDU/重传、软件启停/故障恢复、安全/SLE及长测仍未完成；本轮不新增
100ms/30ms E2E、低时延或整体协议通过项，M0～M5继续ACTIVE。
