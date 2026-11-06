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

## e70f722b 两角色、重复ON及返回OFF硬件结果

后续语义审计纠正：下文“公开下交前过期”是v0 tx_expired计数的历史简称，不能据此
断定SDU deadline已过。重复ON T301的11次分别为CLOCK10/SELECT1，返回OFF的11次
全部CLOCK；原始接口码均TIMEOUT。CLOCK采样失败不等同SDU期限或空口结果，参见
tx-admission-results.md的新真实接口分类；本节旧计数/固件/失败保留，不作追溯改写。

2026-11-06，软件e70f722bf16640d5333b43981066ca47fcdee13b。四轮已全部结束，当前
设备为G305/T301 OFF，正常STOP/RELEASE后静止。**默认继续关闭**；机制触发、资源账
成立，但尚无稳定交付/时限收益或可靠响应界，不给业务planner增加PROOF_SERVICE。
此前软件阶段“未烧录”是该阶段的历史状态，以下是新的真机结果。

### 配置、源时长和比较口径

三轮ON沿用本页最终node1-r2/node2-r1；返回OFF使用同一源码的off-node1/node2-r1，
signed与615a8c6a逐字节相同。均为48kHz/LE24/mono、1440B/10ms、双向、加密PSK候选、
4MHz、对齐checked-copy、A8/R6、first-margin1、60ms接收缓存、原2ms本地门槛，以及
相同entry/after/before-source组合。无任务优先级、PCM池、credit、r1或无线参数调整。
不是stereo5ms候选，不改变原320B/10ms、60ms/100ms和已批准低时延目标。

| 本轮输出目录（均位于artifacts/ws63-audio） | 实际观察秒 | G源首末跨度/首帧至关闭（μs） | T源首末跨度/首帧至关闭（μs） |
|---|---:|---:|---:|
| control-submit-drain-g301-20261106-r1 | 100.192289 | 59989988 / 59999955 | 60019022 / 60026574 |
| control-submit-drain-g305-20261106-r1 | 100.036006 | 59990156 / 60000070 | 60029568 / 60047231 |
| control-submit-drain-repeat-g305-20261106-r1 | 100.054162 | 59990026 / 59999986 | 60029568 / 60047130 |
| control-submit-drain-return-off-g305-20261106-r1 | 100.037060 | 59989638 / 60000005 | 60029320 / 60046881 |

源时长明确声明60000ms；不是100秒持续PCM。源序号首0、末generated−1，skip/reject/
clock_errors为0。T多出的3/4帧及停止尾部保留，不裁掉失败尾段。每轮捕获终止且独立确认
正常TX/RX/终止协议及资源对账后，才进入下一次复位/交换角色/重烧。未强制清空在途资源。

以下为整段原始计数。native列仅原生RX错误状态，不能直接命名为无线丢包；Host late
为完整装配帧未在本地cutoff前派发；app超差是内容有效正式回调相对条件本地target达到
2ms的计数。三列不是互斥丢包分类，不能相加。数字消费列不含补零。

| 配置/轮次 | 接收端 | 正式有效RX | 有效消费 | native错 | 周期Host late | app超差 | 补零 |
|---|---|---:|---:|---:|---:|---:|---:|
| 旧OFF G301 | G301 | 5973 | 5968 | 26 | 0 | 202 | 26 |
| 旧OFF G301 | T305 | 5981 | 5977 | 14 | 5 | 231 | 19 |
| 旧OFF G305 | G305 | 5963 | 5958 | 32 | 4 | 273 | 37 |
| 旧OFF G305 | T301 | 5958 | 5954 | 42 | 0 | 18 | 42 |
| ON G301 | G301 | 5958 | 5953 | 36 | 5 | 432 | 41 |
| ON G301 | T305 | 5971 | 5967 | 18 | 11 | 361 | 29 |
| ON G305 | G305 | 5993 | 5988 | 2 | 5 | 368 | 7 |
| ON G305 | T301 | 6000 | 5996 | 0 | 0 | 17 | 0 |
| 重复ON G305 | G305 | 5950 | 5945 | 36 | 3 | 327 | 50 |
| 重复ON G305 | T301 | 5947 | 5943 | 53 | 0 | 14 | 53 |
| 返回OFF G305 | G305 | 5933 | 5928 | 46 | 10 | 382 | 67 |
| 返回OFF G305 | T301 | 5944 | 5940 | 56 | 0 | 28 | 56 |

保留原peer-native-accepted分母；新汇总另列peer-public-submitted分母，显式包含下交前
过期，避免用较小分母掩盖业务失败。例如重复ON G305为5950/5993(native)及5950/6004
(public)，T301为5947/6000；返回OFF G305为5933/5993及5933/6004。它们含停止尾部，
都不是校准后的稳态按期限交付率。单轮T301的6000/6000不能替代99.9%及长测验收。
formal_pcm_bytes与digital_selected_pcm_bytes分别按正式RX/有效消费×1440保存在独立
汇总；补零、截获的PDU或控制器完成不计有效PCM。没有新的校准E2E吞吐/延迟结论。

### 机制触发、时间与失败解释

| ON端点顺序 | submission清位 | 空旧event wake | work posted | 周期偏差μs（samples） | 正式回调偏差μs（samples） |
|---|---:|---:|---:|---|---|
| G301 | 6000 | 56 | 18249 | 124..2273（5963） | 528..2533（5958） |
| T305 | 6003 | 1208 | 24024 | 122..2428（5982） | 511..2384（5971） |
| G305 | 6000 | 30 | 18275 | 196..2265（5998） | 599..2558（5993） |
| T301 | 6004 | 1850 | 18347 | 385..1792（6000） | 1439..2179（6000） |
| 重复G305 | 6000 | 71 | 18295 | 119..2230（5953） | 467..2609（5950） |
| 重复T301 | 6004 | 1898 | 18263 | 358..1729（5947） | 1435..2103（5947） |

六端checks/cleared/preserved/empty_wakes有界账均通过，rejected/source_mask/saturated为0；
所有其它唤醒原因及timeout/bootstrap仍工作。六端共36011次清submission位，不等于省掉
36011个post。旧OFF G301/T305 posted为18908/25225，旧OFF G305/T301为18361/20416，
返回OFF为18326/21638。它们是启动至quiet的work生命周期账，且通知合并、deadline及
timeout次数不同，不直接换算CPU节省或稳态调度上界。

ON周期Host late共24，正式回调cutoff超差1519，原生错误状态145、补零180；均保留。
周期/正式两处完整分布各有独立分母，无invalid/early/饱和。首4失败槽只保留15个ON样本，
不能代表全部24个迟派发；所保留样本全部早于实际公开STOP接受，不能改作停止取消。
G301首4次失败的Host进入早于目标、对应timer在当前post期间触发，fire_to_host=null；
host_to_failure为2827..3014μs。T305首4次有1272..1785μs fire→Host，不能把二者都
解释成首次排队等待，也不能因前一source post已结束便证明当前post毫无必要。
IRQ上下文的tid仍是被中断任务，不据此声称timer运行在该任务中。

ON六端SOURCE_JOB max为3334/2815/3303/3676/3055/3440μs，overrun为190/0/296/48/5/57；
对应whole callback最大3402/2872/3390/3388/3267/4006μs。前者=Host离开−源绝对due，
后者=Host离开−Host进入，时段不同且含抢占/IRQ，不互当纯CPU成本。旧3ms响应声明仍被
反驳，不能用本次有限3676/4006加padding写成可靠上界。返回OFF125次overrun也保留。

重复ON与返回OFF均有T301公开提交6004、原生接受5993、公开expired11；service reject
分别为clock10/select1与clock11/select0，expired均11。此11个没有进入原生提交/退休账，不能命名空口超时；
也不是ON独有现象。原生RX错误状态的具体射频/底层位置继续独立审计，不能据上述波动
证明“消重导致/解决无线丢失”。目前证据只支持本机重复唤醒路径得到处理，不支持质量
稳定改善；保持候选默认OFF，不移动r1、扩大2ms或缓存来使结果通过。

### 资源、栈、仍未通过的边界

三轮ON：公开提交36011、原生program/retire/collect均36000、公开下交前expired11；
全部原生结果仍UNCONFIRMED，不重命名为空口成功/失败。正式RX35819、有效消费35792，
差27为正常停止取消after-delivery，expire_after=0。四轮所列原生queued/inflight/done、
TXPD、buffer、服务/公开RX/公开TX池均0，credit2，fault/owner_fault/overflow为0；
正常终止ACK/对端终止和回调静止独立保留。返回OFF对应原生11993、公开expired11、
正式11877/消费11868/停止取消9，资源同样归零，不用配置清除代替数据池回收。

正式内容bad、重复、乱序、溢出及ISR应用回调观测为0；不等于全部故障/慢应用测试通过。
ON配置/OPEN/START/稳态/STOP/RELEASE阶段所见栈峰最高3620/8192、返回OFF最高3604，
overflow0。静态ON为149225B SRAM/149197B RW、OFF为149169B/149141B，局部/调用路径预算不变；有限水位不是
ROM/上下文/安全异常/恢复的完整上界，不能把峰值下降当根因已全部解决。

所有原control-result/overall FAIL/exit1和TX_UNCONFIRMED保持原样；1440B显式观察不冒充
legacy16bit aggregate覆盖。未新增时钟校准、LA/GPIO操作或I2S/模拟输出；没有把条件
latest或声明零漂移当物理r1误差界。60ms本地播放预算观察仍不是100ms/30ms E2E通过。
也没有软件连续重启、远端复位恢复、安全负面、完整普通SLE、1小时/24小时或1000启停新验收。

### 复现与后续接回planner

每轮campaign.json保存角色/固件/来源与实际观察时长；串口原文、reset、原判据及正式
phy/business-review/kernel-context/wake-budget、runtime-time/receive-budget/periodic-causes/
delivery-distribution JSON全部保留。分析argv和退出值在各*.analysis-commands.json及
*.runtime-time-summary.json；没有只修改验收器。首条错误venv路径的exit127也保留在
G301 *.driver.log，尚未访问设备；正确运行是*.campaign.driver.log。

```sh
# 已授权的设备实验：复位/运行/捕获；烧录仍使用既有serial_flash.py。
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/control_campaign.py NEW_RUN --node1-build /ABS/BUILD_NODE1 --node2-build /ABS/BUILD_NODE2 --client-serial 23121305 --seconds 100 --full-window
# 以下仅离线读证据，不修改设备或改写原判据。
python3 tools/ws63_audio/phy_evidence.py RUN
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
python3 tools/ws63_audio/service_timing_evidence.py delivery-distribution RUN/23121301.uart.bin --parent 1 --generation 1
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/submit-drain-hardware-evidence-20261106-r1/index.json
```

独立汇总为submit-drain-hardware-summary-20261106-r1.json和submit-drain-comparison-
20261106-r1.json，后者包括历史OFF、两角色ON、重复ON和返回OFF，分母/时间/资源分账。
冻结目录submit-drain-hardware-evidence-20261106-r1保存这些结果、精确命令、工具源快照、
各固件/清单/原始UART的哈希、文档源及commit-receipt；先前软件和失败索引继续保留。

接续次序：以相同身份拆分timer在当前Host执行内触发与真正fire→Host等待，检查测得的
不可抢占工作/重复排队；独立追公开pre-native过期和原生RX错误，不把24个Host late解释
成空口丢失。随后补可靠响应/时钟及资源持有界、正常软件启停/异常回收，再接同一预算的
业务自动初选、0x25/26正常更新/读回/回退和多SDU/重传机会。现在不重做时隙计算器，
不以有限最大值或本地改变r1授予AUTO；全部M0～M5及stereo5ms/30ms仍ACTIVE。

## 2026-11-07：source flush的空core遍历隔离候选

接续82348b2f消费见证；原公开提交通知/dirty消重与所有历史判据不变。21545ba3已独立
提交native窗口复制前拒绝，参见tx-outcome-contract.md；不是用重试救回原2次STALE。
本机ELF/既有ABI已证实FSM入队含mutex与扩展分配，不能直接搬入deadline ISR。

原source在同post生成并提交后，flush再次执行完整session/backend/core poll。候选新增
私有任务API `audio_backend_poll_tx`：新鲜读钟、同一receive watchdog、pending control与
原TX expiry/retirement/sent回调，保持polling重入保护和gen核对，不派发RX或消费PCM。
不改变提交失败的“一次终结”契约，没有隐式retry、跨组、延后deadline或提前归还credit。

平台仍先执行同一正常session poll，保留父链/peer STOP/安全复核。专用drain后，只有
没有ready work才省去第二遍完整core遍历；pending操作、故障、同步notice、待正式交付
RX、到期playout/rebuffer或推导同步状态将变化时，立即回到正常audio_poll。全poll与
readiness共用推导状态，包含100ms缺流边界；source/完成回调跨播放目标的情况不延后。
已有正常full poll、绝对RX/sink唤醒及后source检查均保留，不加相对delay、池或任务。

`--pcm-tx-only-flush`默认OFF，需secure/session/source budget/jobs/post phases和task RX
owner链。paired typed `pcm_tx_flush_version=1`由campaign转发/验证；新boot marker只表示
本地执行策略，不是线上服务能力。精确ELF审计按ON/OFF严格选择：ON必须session refresh、
专用core和ready full fallback，OFF必须旧full wrapper，不接受任意一种来凑链接通过。
首次ON r1实际ELF已通过6项检查，但后续复核补齐了无RX时100ms状态变化，r1不作最终
候选，不部署。所有中间产物保留，最终模型/镜像另记录。

模型新增真实core的TX/control-only路径及复用真实platform/coordinator的source credit
场景：pending STOP、secure失效、回调再提交、慢sent导致后续copy过期、stale/ISR/重入/
时钟倒退、pending RX与到期sink fallback及缺流阈值。专用API自己不遍历RX/sink，平台
有ready work时必须执行原回调/消费；固定池/资源等式不变。共享watchdog防止只改一处。
初次测试误写control_poll参数、漏fixture tx_handle、以及工具漏导入_sites的失败原输出
保留，均未算构建成功或更改原断言。主机/静态通过不等于新硬件、Host界或M0～M5。

本轮ON/OFF对照仅开关TX flush策略，两组都包含21545ba3、v3迟帧策略H3000/E0和原
1440B/10ms、60ms/100ms、无线/11-25；这里ON/OFF不是旧v3保留策略的开关。H/E仍是
条件性工程值，未被证明为Host/物理clock界。软件与硬件结果分别记录，保留完整r1
覆盖缺口、pre-native失败及原生RX错误；不把减小job值直接当因果、保证或AUTO资格。

最终软件验证（冻结于`tx-flush-evidence-20261107-r1`）：默认池模型r5为276/276，1440池
r3为277/277，ASan+UBSan（LSan因ptrace环境关闭）；工具r4为241/241。四SDK均r2，
每份与两模型及工作区277份C/H/CMake逐字节一致；清单ON/OFF node1各578、node2各511
文件哈希一致。四实际ELF的正确模式通过、反模式拒绝，旧a1 ON-late镜像按TX flush OFF
通过。该审计只证所选精确调用边，非全部CFG、IRQ开销或WCET。中间r1及失败测试不删除。

| TX flush / node | signed SHA256 |
|---|---|
| OFF / 1 | `768ca397856aec9219669779c605de3c0855e00ea86a8c7f606fe88654aa8bc6` |
| OFF / 2 | `e938ea1cace6bf438a008ff0303cb9935fc140914acb449eaabf4c522e26713f` |
| ON / 1 | `8b6aef25af7e37a5ee7d4494ac35d8414cc462b741d5133ea7affdfdfc899a1c` |
| ON / 2 | `6a7b5b63773da1d9ee838d286490d3c79ccaf0ea636c39fb5093bee5515059a7` |

复现命令见各`build-tx-flush-{on,off}-node{1,2}-20261107-r2/driver-command.json`；
Host模型见各`tx-flush-model-20261107-r5/result.json`、`tx-flush-pool-20261107-r3/result.json`
的原始command及tests.xml；strict ELF、源码/清单、map/栈汇总见索引proof.json和冻结脚本。
主机276/277不是硬件周期数。软件提交号见同目录commit-receipt.json。

下一阶段两映射交替OFF→ON、ON→OFF，每板源计划60秒、观察100秒，报告实际源起止。
分别核对正式内容、native错误/Host准入和派发迟到/播放过期、source job各阶段、TX公开
接受与native退休/credit以及启停回收，保留旧r1覆盖缺口和所有原总判据失败。不得将
最大值下降直接写成最坏界、因果或AUTO资格；此处软件提交时尚未烧录四份候选。

## 2026-11-07 四轮硬件对照：不提升默认、不授予AUTO

源实现`44422e06`，同一r2镜像按OFF G301/T305 → ON G301/T305 → ON G305/T301 → OFF
G305/T301执行。不是旧v3保留开关；四轮都late ON H3000/E0，48kHz/LE24/mono、1440B/
10ms、60ms缓存/100ms期限、同无线/11-25及21545ba3 precopy门控。不是stereo5ms/30ms
或320B基线重验。每轮观察100.037～100.093s；下表源span为首末实际生成完成间隔，
另保存实际marks/提交数，不能把100秒观察叫100秒持续源。没有新外部LA/跨端校准。

| TX flush / G | 板及角色 | 源span s | 正式RX / 数字消费 / 补零 | native错误 / push迟尝试 / Host迟SDU | APP超本地cutoff | 源job超3ms | Host峰B |
|---|---|---:|---|---|---:|---:|---:|
| OFF / 301 | 301 G | 59.988908 | 5929 / 5923 / 71 | 68 / 3 / 0 | 61 | 4485 | 3432 |
| OFF / 301 | 305 T | 60.028619 | 6000 / 5996 / 0 | 0 / 0 / 8 | 187 | 8 | 3432 |
| ON / 301 | 301 G | 59.989690 | 5951 / 5946 / 49 | 46 / 4 / 0 | 26 | 1732 | 3432 |
| ON / 301 | 305 T | 60.029555 | 5999 / 5995 / 1 | 1 / 0 / 16 | 325 | 0 | 3432 |
| ON / 305 | 305 G | 59.990122 | 5952 / 5947 / 47 | 47 / 0 / 0 | 13 | 2252 | 3432 |
| ON / 305 | 301 T | 60.019746 | 5916 / 5912 / 84 | 84 / 0 / 20 | 317 | 15 | 3812 |
| OFF / 305 | 305 G | 59.988817 | 5939 / 5934 / 60 | 59 / 0 / 0 | 48 | 3045 | 3432 |
| OFF / 305 | 301 T | 60.019834 | 5888 / 5884 / 112 | 112 / 0 / 13 | 370 | 3 | 3432 |

直接观测：ON在G301/G305的source job超3ms次数分别4485→1732、3045→2252；但T端
Host迟派发分别8→16、13→20。G的max flush分别1790→1865、1742→2498us，没有一致
最大值下降。正式RX增加22/-1和13/28帧，native错误仍在；一次/映射、交替且非隔离RF
条件不足以证明因果、可靠交付改善或最坏界。默认继续OFF，保留候选及原失败。

四轮48,014次公开接受中48,013次实际进入native，programmed=returned=collected，全部
UNCONFIRMED，credit均恢复2。另1个是OFF G305的T301 ticket5937、stage CLOCK/result
STALE：snapshot reference6014/current6015，未到native。它不是RF丢包、SDU过期或ROM
采样超时；不盲重试或挪到下一组。旧3个pre-native失败仍独立保留，不能拿本轮无窗口
超时宣称21545ba3已修复其根因。提交、资源退休、空口状态和正式应用交付继续分层。

正式47,574=数字消费47,537+STOP后缓存取消37，expire_after=0。补零424不算成功；内容/
重复/乱序/overflow/ISR应用回调错误为0，normal SERVICE_CHANNEL_RETIRED各占用及公开
池归零，TX free2，无残留在途。57个保留的Host迟帧均走正式回调、被sink选中并实际返回；
其中8个有固定2+2时间槽及精确owner/gen/seq/target的外部工具关联（每轮T各2）。这是
有界样本，不是全部57帧逐序号时间证明，也不抹掉协议超差。

本地完整前观察→消费入口的24个固定样本为59,981～62,113us；这不是源生成→消费。
`CONSUMPTION.verified=0`、物理误差界false，不能据此判100ms/30ms E2E通过。迟帧目标
与core授予目标差-2～+2us（采集读取/当前轴观察），仍不能当作精确RF时间或clock界。
四轮`kernel-context`精确关联均通过；notify-return→wait-sample等区间含抢占/观测，不
可求和当CPU，也不能仅从优先级/选中任务符号认定根因。示例ON G301/T305 frame70/112
notify-return→wait为1315/1457us，enqueue→Host为125/148us，Host→首次失败329/341us。

全部原`control-result`仍FAIL/exit1、runtime-budget仍exit1。PHY/业务静态复核和kernel
观察通过只表示各自scope，不代替整体工程验收；APP超cutoff不能与periodic Host迟数
混为同一个指标。旧ON/OFF a1原PHY重放完全相同（包括旧首4覆盖失败），未改验收器。
8KiB栈本轮正常阶段最大3812B、overflow0，满足本轮≤7KiB余量策略，异常/ROM/IRQ/
安全/恢复仍无全界。原99.9%、长期/1000启停/100故障恢复、安全/SLE/第三方均未关闭。

原始及独立输出：`artifacts/ws63-audio/control-tx-flush-{off,on}-g{301,305}-20261107-r1`，
同名前缀`.phy.json`、`.runtime-budget.json`、`.kernel-context.json`、`.selected-timing/`
保留完整分布、原因、时间、样本与原判据。汇总`tx-flush-hardware-summary-20261107-r1.json`；
命令/顺序`tx-flush-hardware-sequence-20261107-r1.json`。八次flash metadata均复核image/
package哈希及reset/flash exit0。索引、冻结脚本、源码版本和独立对账在
`tx-flush-hardware-evidence-20261107-r1/`，硬件说明提交号另见commit-receipt.json。

当前设备停在本轮OFF G305/T301，正常释放，无运行采集。后续保持原time-contract /
receive-origin/绝对播放轴；优先同身份有界分解relay等待、Host不可抢占/重复工作以及
收集窗/父reference竞态，独立排查native RX错误，不先扩大缓存/队列或移r1。业务
`audio_iob_service`/business/lease已有预算，receive-budget shadow输入timing_specified=0、
quote.proofs=0，仍拒UNKNOWN；本轮有限最大值不回填为保证值。只有Host/clock边界和
正常协商/更新过渡得到验证，才能允许初选/切换，旧/新代次及在途资源规则仍须完成。

2026-11-07 后续502efc92保持TX flush OFF，新增两角色原生错误签名观察，未改本页策略。
原生196错误不是单一类型；T305 native0、正式6000仍有53次Host迟派发，是继续Host
排障的独立样本。两条精确样本说明Host已在目标前执行、post中跨过r1，不能把所有迟到
归为relay唤醒。Host→失败3980/3481us包含IRQ/抢占，不当CPU/WCET；另T301仍有约
1.4ms的notify→wait观察。详native-rx-events.md及rx-status-host-frontier-20261107-r1.json，
继续分解正常执行链/重复工作/定长PCM校验；不以统计完整、少缺帧或更大容差授予AUTO。
