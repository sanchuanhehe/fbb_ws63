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
