# 已下交的公开提交唤醒消重，默认关闭候选

2026-11-06，前序8a8c51ef。goal ACTIVE，保留原M0～M5、320B/10ms、60ms/100ms及
stereo5ms/30ms目标。沿用delivery-distribution.md的3秒/60秒原始对照及全部失败。
不改r1、2ms工程门槛、A/R/FT/G/P、无线参数、缓存、credit、池或任务优先级。

## 可直接核对的执行路径

1. `audio_submit_before`复制并发布公开TX槽后，调用platform_notify_submit；它用
   ws63_native_work_notify_submission设置事件和dirty，保证线程安全的异步供给。
2. 正常控制callback在同一post生成并公开提交后，主动audio_ws63_host_flush_submissions，
   经完整session/core/安全/期限处理下交该copy。此时提交本身已被处理，TX仍可能在途。
3. 旧work只有一个dirty布尔值，无法独立确认这次提交唤醒；event bit也可能仍未被relay消费。
   原relay无论EventRead成功还是超时都会普通kick，可能再排一次实际无提交待处理的Host post。
4. 这是一条静态可证的重复处理路径，不证明所有后续post都多余。原生完成/RX/控制/deadline
   常与它合并，必须保留；60秒失败中“前一source post已返回、当前post接续且target在当前
   post中跨过”只与该路径相容，不能先据此认定它是9个迟派发或原生RX错误的共同根因。

Hi3322控制回调任务入队、资源退休与完成/credit分层的持续参考仍见hi3322-reference.md。
本修改依据本机实际公开提交/flush/relay源码，不从Hi3322静态符号推导本机FIFO或延迟界。

## 原子条件与所有权

新增默认关闭`--pcm-submit-drain`，必须搭配既有before-source/after/entry及其完整实验依赖。
启用时work.dirty内部改为原因位：bit0原生退休、bit1公开提交、bit2deadline、bit3控制、bit4RX。
其它既有布尔判定仍使用非零语义；旧R1 snapshot.dirty显式归一化0/1，不静默改变观察ABI。

flush仍先执行原正常Host poll。返回OK后，在**同一IRQ排除区**重新检查全部公开TX槽：
只有完全没有state1 queued copy，才调用同一Host所有者的submission_drained清bit1。
原本空队列的flush也作同样检查，处理延迟到来的旧提交通知。若sent/RX回调又排了copy，
原通知保留；新提交在该原子检查之后发布，会重新置位并唤醒。失败/错误上下文不清通知。
该判断不是“全部TX已结束”：state2在途、state3完成/待公开通知和所有credit保持原语义。

drained要求已建立的真实Host身份、正在执行的pending work、enabled/signal状态；
无读取时钟/分配/直接应用回调。它不操作TXPD/数据、完成结果、credit、native DONE→FREE
或源序号。只有原完成路径可以归还资源，失败/UNCONFIRMED仍按原账报告。

relay启动和一次tick超时继续普通kick，保留正常控制/超时清理；成功EventRead后先用
kick_notified检查是否仍有任意原因。空旧event bit只记empty_wakes，不排新Host事件。
若reason存在，复用原kick的slot预留/合并/原生外部FSM任务入队。为了不在IRQ排除期间
调用可能分配的外部入队，检查和原kick之间允许Host抢占；抢占后可能残留一次冗余post，
但不会丢工作，不声称消除所有额外post。pending期间新通知仍由execute退出时的dirty重臂保留。
stop关闭通知、清原因、唤醒waiter及等待真实pending退出的原规则不变。

## 观测与版本

`pcm_submit_drain_version=1`严格成对声明；缺失为旧0，版本0却出现新行拒绝。
quiet `WORK_SUBMIT_DRAIN`报告work生命周期checks/cleared/preserved/empty_wakes/rejected/
source_mask/saturated。cleared和preserved可以同时发生，不是互斥分母；计数饱和只标记证据
不完整，不破坏实际通知。source_mask反映当前其它原因，不是资源或静止证明。
它不等于成功SDU、返回credit、释放次数、节省CPU时长或满足时延。无逐帧打印/新PCM队列。
rejected记录任务入口后的拒绝；ISR入口直接返回CONTEXT且不清通知，不计入该任务计数。

正式工具复用relay_budget_evidence和wake_budget_evidence：独立校验范围/版本/账，
selected-call审核以最终ELF FUNC边界核对flush→drained、原Host poll、正常和notified kick
及原FSM外部入队。调用边存在不证明全部CFG/IRQ时序或WCET；并发安全由源契约及模型另证。

## 验证方法和未完成项

新模型运行真实work、公开core/platform/session（只mock原生服务/内核/FSM边界），覆盖：
全部其它原因及组合、pending时wake被消费、原子检查后新提交、空旧event bit、bootstrap/
超时fallback、错误线程/ISR、STOP/重新configure、饱和、在途载荷/credit不变、sent回调
再次提交、helper失败后保留通知及真实完成后归还credit。实际部署的SOURCE_JOBS/R1/relay/
post-phase组合也编译运行，旧布尔snapshot必须仍0/1。旧3秒/60秒原工具重放和全部模型保留。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_relay_budget_evidence test_service_timing_evidence test_pcm_profile test_control test_wake_budget_evidence
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
```

软件构建/模型/离线观察均不访问设备。SDK沿用原60秒driver-command.json加
`--pcm-submit-drain`，串行构建并换独立输出名；serial_flash会写授权应用区并复位，
control_campaign会复位/捕获。原始源码快照、模型/工具日志、ELF/map/固件/哈希和结果放artifacts。
最终软件/硬件结果在后续记录，没有把当前候选当已验证能力或默认启用。

开发记录：基础模型r1已通过；加入实际观察组合的r2因测试target漏配SOURCE_BUDGET被既有
编译守卫拒绝，未形成测试通过。补齐fixture依赖后的r3才是最终模型。node1 SDK r1虽有
packet success，但新审核器只认直接FSM调用，拒绝了本工程原有wrapper；保留驱动失败，
不计完整构建通过。修正为实际ELF内kick→原wrapper→原FSM调用链，并增加缺失/伪wrapper
反例；未修改固件来绕过检查。r2及node2才作最终候选，初次r1仍未烧录。

硬件要与旧60秒OFF两映射对比，分别报告真实源时长、正式内容/按时消费、完整两处分布、
原生RX错误、TX安全退休/公开过期、credit/池及停止；不能只看post减少或私有late计数。
若没有收益或出现回收/恢复/安全/SLE退化，保留失败，不提升默认。可靠Host/时钟/租约界、
业务初选/0x25-26正常更新、多SDU/重传、软件启停/恢复、安全/SLE及1小时/24小时仍未完成。

## 最终软件与OFF资格

- host-submit-drain-20261106-r3默认235/235，大池对应r3为236/236，ASan+UBSan通过。
  263份组件模型源与定稿匹配，包括真实观察组合的dirty布尔ABI和三组新增模型。
- submit-drain-tools-20261106-r2.log共201项通过。对上一轮60秒G301日志用新工具重放
  仍observation_pass=true/full_acceptance=false，原始control/PCM判据及日志未改写。
- ON最终SDK为build-submit-drain-node1-20261106-r2、node2-r1，串行成功；清单470/470、
  472/472匹配，各260份C/H与模型/源码一致。signed SHA256：
  node1 `1bce1425968e010ceed5d5b04d8256308fe41f74d2a413b9db5656ac01be6de1`，
  node2 `d08217c27597dedad8f19bbc219828d599ddd66e29986bd1fc4e3a97bef1ffe2`。
- 同一当前源码关闭新flag重建off-node1/node2-r1，清单537/537、471/471，各260份C/H一致。
  两signed分别逐字节等于615a8c6a的已测60秒镜像，SHA仍05b12dcc…0a243和7626f5e4…add5bd。
  因而原两角色60秒结果可作OFF比较；没有把重建等价说成ON已测。精确比对在
  submit-drain-off-equivalence-20261106-r1.json，旧固件/失败均保留。
- 组件SRAM输入149225B、RW149197B，比OFF多56B：work计数28B及串行quiet报告scratch28B。
  无新增载荷池/任务，代码/RO196965/197087B另账，不含厂商/对齐/动态堆/任务栈/Controller EM。
  所选OPEN2720/构造2880B不变；notified gate32B、drained32B、flush16B为局部入口，不是
  完整回调/ROM/IRQ/context峰值。ON阶段硬件水位尚待复测，不挪用OFF3972/8192当新结果。

正式构建命令仍在各driver-command.json；源/配置/工具/模型/ELF/map/固件/静态调用/哈希
完整冻结于`artifacts/ws63-audio/submit-drain-evidence-20261106-r1/index.json`，commit-receipt
关联实际Git号。此软件里程碑尚未烧录/复位；设备仍615a8c6a G301/T305、正常静止。
下一步保持同一60秒配置，两角色实际验证提交位消费/空旧wake跳过是否触发，以及所有正式
数据/时间/资源指标。WORK_SUBMIT_DRAIN本身不是质量、恢复、安全、SLE或AUTO通过条件。
