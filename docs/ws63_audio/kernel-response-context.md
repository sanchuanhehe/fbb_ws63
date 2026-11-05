# 共享 Host 响应预算：被打断任务与定时器头快照

2026-11-05，起点 `4466d0bc9c3fc4efc149f97332212a10aecf5501`，goal ACTIVE。
这是 P0/P1 服务预算的隔离诊断，不替代业务初选、正常参数更新或 M0～M5 验收。
上一轮实际业务预算/PCM结果见 [host-business-review.md](host-business-review.md)。

## 问题与已有证据

491820ae 两映射 G 端有三次 r1 dispatch 超过原2ms期限，精确fire→enqueue为
1567/1553/1507us，enqueue→Host122/113/114us，Host→failure216/232/214us。
采到 interrupted priority0；这不证明SWT中某个callback运行了整个等待区间。
此前8ab0bf71现场还包含task18/priority5、enqueue→Host1098us，不能把所有失败只归于SWT。
没有提高优先级、扩大credit/缓存/期限或更改14/13槽来掩盖这段未知响应预算。

## 版本受控接入

仅显式 `--pcm-kernel-context` / `WS63_AUDIO_PCM_KERNEL_CONTEXT=1` 启用，要求既有
relay/r1/source审核链；默认关闭。原已通过候选及原始失败不覆盖。
`expired()` 在真实deadline firing读取当前tid/priority后，以两次TCXO夹住
`ws63_kernel_context_read()`，原event通知及任务enqueue流程保持。
额外耗时明确包含在后续fire→notify/relay区间，不把仪器成本隐去。

| D/I：当前真实链接指令/对象 | 读取约束 | 仍不能推出 |
|---|---|---|
| OsTaskEntry：stride108、entry+24；LOS_CurTaskIDGet从g_newTask取tid+20；priority+6/state+4 | g_osTaskCBArray与g_taskMaxNum范围、current指针、tid/priority和非unused状态一致；入口地址原样记录 | 入口不等于当前PC；不能由任务名/旧映射猜测其它固件现场 |
| g_percpu48B，head/tail为+16/+18，free+20，buf+24；SWT循环在callback返回后才推进head | 仅实际entry等于当前ELF OsSwtmrTask才看ring；head/tail<16、free<16、buf在SRAM | head可能在callback前后，不等于完整callback运行区间或根因 |
| g_osSwtmrCBArray指向16×36B静态池；CB in_process+15，timer_id+16，interval+20，expiry+24，handler+32 | 指针在池范围并对齐到节点、ID低4位等于index、in_process非0；不读取argument+28指向内容 | 参数单位、handler完整时长及响应上界仍需其它证据 |

读取为常数次load/check、固定输出，IRQ不遍历任务/队列，不分配，不打印，不enqueue，
不调用被观测handler，不解引用名字或callback参数。满ring的free=0/head==tail合法，
空ring是free=16；两者不混淆。未知/不匹配入口或布局明确只留下较低级flags，不推测身份。
flags1=task匹配，2=SWT入口，4=非空合法ring，8=池内合法CB，16=见到非零偶地址handler。
16不是执行安全证明；离线按**该固件**可执行ELF section/FUNC符号解释地址，未包含的ROM
地址保留unresolved。匹配地址也不证明它造成整段延迟。

`ws63_native_deadline_snapshot`将此元数据与实际fire token/generation一同冻结，既有
first4失败记录在正常静止后的 `r1_failure_report` 输出 `R1_KERNEL_CONTEXT`。
只按相同slot、代次、fire token及原timer/notify时刻相关；不拿相邻timer猜某帧。
`matches_rx_due`复用旧独立R1证据，最新timer与该RX due不一致时仍为false。
没有失败时报告未触发，不把缺失scope/记录当成零失败通过。

## 软件验证与复现

- 默认216/216、大池217/217 ASan+UBSan通过。真实读取模型使用进程独占低地址RAM映射，
  测空/满ring、错误任务/priority/id、越界/错位/不在池内CB、未在处理中节点、未知入口
  和不合法handler。另用deadline原代码验证实际IRQ顺序与任务snapshot复制。它不是设备映射。
- 288项evidence工具、36项profile、11项stack测试通过；新增kernel验证器7项counterexample，
  加旧relay的显式3/5时钟区别。旧诊断未增加字段时保留原逻辑，v1需两端明确同版和relay链。
- 两端SDK `build-kernel-context-node1-20261105-r1` / `...node2...` 成功，各238个C/H与
  工作区逐字节一致，505/445项manifest完整性匹配。实际ELF的17项审核通过：严格FUNC边界，
  对象大小，literal全局地址装载，108/36 stride及字段偏移，head推进在间接callback之后，
  expired真实调用reader，reader没有间接调用/分配/打印/队列/priority或timer修改。
  审核失败会拒绝构建结果；不是只相信本地头文件的sizeof。
- signed SHA-256：node1 `da36209b39d0c038c4ba4c725e5ef88917e34fecb1407829823814d3b0aa8400`；
  node2 `d7b99237b96c07722333b5e267a60b1e80f713a674cf84ae025860cd5a1bedf5`。
- 音频组件SRAM输入140127B、可写140099B，较491820ae增加360B；不是全机RAM、堆、栈
  或Controller EM预算。node1非SRAM代码/只读177368B。selected IRQ reader前沿48B
  （expired32＋reader16），不含driver入口、ROM和上下文保存，不能与共享Host路径机械相加。
- 保留失败：首轮集成模型漏依赖宏而拒绝编译，补全与既有R1相同的依赖，没有关闭guard。
  r2/r3低地址fixture因非PIE ASan自身BSS占用所需地址而失败；改为显式PIE，继续使用
  MAP_FIXED_NOREPLACE，没有覆盖现有映射或关闭sanitizer。正式RV32读取逻辑未扩大RAM范围。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p test_kernel_context_evidence.py
# 在既有明确relay/3s基线构建命令上追加 --pcm-kernel-context；设备步骤单独执行
python3 tools/ws63_audio/kernel_context_evidence.py RUN
```

工具只读retained campaign、UART和精确ELF/asm，输出JSON，没有设备操作。
软件源码/命令/失败/两SDK/静态报告索引：`artifacts/ws63-audio/kernel-context-evidence-20261105-r1/`，
receipt记录本地源码commit。软件提交时硬件尚未执行；随后再记录两板实际捕获耗时、
现场入口/handler、PCM和资源结果，不能将本节模型/构建当作硬件修复通过。
完整服务响应界、干扰消除、跨组资源/多SDU、真实初选/切换、目标PCM及原验收仍未完成。

## 8a727155 三轮真机与反例

源码 `8a727155c360fe9b2f1476eca2c5da6291bfe5e8`。同一对固件、相同14/13槽/A8/R6、
1440B/10ms mono加密/60ms缓存及原2ms r1期限；每轮计划源3s、完整观察45.199/45.195/45.164s。
两映射及G301重复轮原始记录均保留，四次flash/reset退出0。未动GPIO、ES8311或逻辑分析仪。

| 轮次/G与T | 正式RX | 实际消费 | 补零 | native RX错误 | r1准入迟到/dispatch迟到 |
|---|---|---|---|---|---|
| G301/T305 r1 | 299/300 | 293/295 | 1/0 | 1/0 | G0/0，T0/0 |
| G301/T305 r2 | 298/300 | 292/295 | 2/0 | 0/0 | G1/2，T0/0 |
| G305/T301 r1 | 296/300 | 290/295 | 3/0 | 0/0 | G0/3，T0/0 |

第一轮未触发任何r1失败，故kernel记录为空、handler未触发；不是原因已定位或已经修复。
重复轮G的准入迟到group15发生在第一次accepted timer fire之前，fire token/上下文全0，
明确unknown，不能拿后来的FRW timer为它归因。该条还有前一个Host post跨due1775us，
观察迟于delivery2558us。两条dispatch失败group144/295分别晚2040/2162us。

**直接现场D/I**：后两轮共5个与真实RX due、fire token和snapshot一致的dispatch现场：

| 现场 | 被打断任务入口 | 合法SWT头handler | 夹测耗时 | 超原2ms期限 |
|---|---|---|---:|---:|
| G301 r2 group144 | OsSwtmrTask，tid1/priority0 | frw_timer_timeout_proc_event_etc | 19us | 40us |
| G301 r2 group295 | 同上 | 同上 | 19us | 162us |
| G305 group148 | OsIdleTask，tid2/priority31 | 无；没有读取SWT ring | 14us | 12us |
| G305 group253 | OsSwtmrTask，tid1/priority0 | 同一FRW handler | 17us | 20us |
| G305 group299 | OsIdleTask，tid2/priority31 | 无 | 14us | 138us |

三份CB均在该ELF静态16×36B池内、ID低4位/index/in_process一致；entry与handler均命中
当前镜像FUNC起点，可执行section匹配。node1 handler为`0x290cf4`，来源是
`libwifi_driver_tcm.a(frw_timer.c.obj)`。原始interval/expiry字段均1，未将其解释成无线周期或
未经核对的毫秒值。14～19us只是两次TCXO夹测值，非所有ISR仪器成本或未来上界。

**静态调用证据D/I**（`frw-selected-static.json`保存严格FUNC边界内指令/调用/输入SHA）：
handler构造内部消息593、pri0、vap0，调用`frw_asyn_host_post_msg`，继而
`frw_host_post_msg_async → frw_host_post_async`；后者有节点分配、IRQ保护的链表投递和
`osal_adapt_wait_wakeup`。成功分支计数返回；失败分支另取时间、锁调度、重新安排timer。
不能把这两条条件分支全当作一次实测路径。`frw_thread_init`确实向priority setter传4，
`osal_kthread_set_priority`在所选ELF将其交LOS_TaskPriSet；这不是本轮FRW运行时tid/priority
的测量，也不能因此将旧固件task18/priority5命名为FRW。若要补完整等待界，还须看它投递
之后的任务处理、IRQ/调度和共享Host工作，不只审计这个82B handler。

**重要反例**：两次OsIdleTask入口足以否定“所有1.5ms间隔都是SWT该callback持续运行”
这一归因。G305的两个有序样本分解为：

| 区间/us | group148 | group299 |
|---|---:|---:|
| timer late | 177 | 259 |
| fire→notify begin | 36 | 35 |
| notify调用跨度 | 17 | 20 |
| notify return→wait return采样 | 1393 | 25 |
| wait return采样→enqueue begin | 22 | 1438 |
| enqueue begin→Host enter | 122 | 130 |
| Host enter→failure | 245 | 231 |

延迟可落在EventRead之后、kick之前；相邻代码之间也可能被抢占。`wait_return`是
EventRead返回后、IRQ保护下的采样，尚未覆盖随后的IRQ restore/调度及实际函数返回。
Event共享bit不能证明哪条通知唤醒任务，有序区间也不是纯ready-to-run时间。另三个
SWT现场该次wait记录为TIMEOUT，不满足完整有序分区，保持intervals=null，不拼造因果。
静态桥接循环只有kick/wait，没有在两者间另加相对sleep；仍需采完整IRQ退出与调度/
高优先级工作、桥接恢复执行、全局Host FIFO，才能给出准入所需响应界。

验证分账：三轮kernel observation完整性均通过，业务shadow预算独立复算均通过；
G301 r2的原PHY总报告exit1（寄存器pair本身匹配）与runtime budget false保留，具体为
`r1_matches_rx_target/rx_targets`首4点关联未过。不能直接把它定性为所有时间映射都错，
也不能修改验收器把该轮放行。其它两轮runtime完整性通过，仍不是PCM质量/时延通过。
三轮原control-result均FAIL/exit1、1440 aggregate未覆盖标志保留。

六端正常终止与所列资源归零、credit2，TX提交/装载/返回/收集共1812全部对账，仍为
UNCONFIRMED。正式回调1793、有效消费1760，差额33均在STOP后cancel_after清理；补零6
不计成功。应用内容/重复错误0；独立完整载荷捕获每端首4、共24份，不能扩充成全量独立验证。
1811次RX发布/通知对账；3976次PHY/时隙readback无mismatch。1812个源job最高2654us、
overrun0，1795次入口due服务最高2319us；有限最大值都不是未来安全界。
阶段Host栈最高3604/8192、overflow0；physical clock bound仍false，没有外部端到端测量。
安全负面、恢复、完整普通SLE、1000启停、每角色1h/24h均非本轮执行范围，不计验收完成。

证据：`control-kernel-context-g301-20261105-r1/r2`、`control-kernel-context-g305-20261105-r1`
及同名前缀的 `.phy/.runtime-budget/.business-review/.kernel-context.json`；冻结索引、
工具、命令、汇总和静态FRW选段在 `kernel-context-hardware-evidence-20261105-r1/`。
当前G305/T301已正常释放，无本轮采集。继续实际响应/跨组持有预算、业务初选及正常
更新事务；本轮保持原优先级、缓存、credit及deadline，goal ACTIVE。
