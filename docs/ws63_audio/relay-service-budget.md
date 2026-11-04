# Timer 到 Host 的实际服务预算

2026-11-05，接续124d2f02。纳入ACTIVE WS63 PCM／业务AUTO goal；不替代
3322／3372完整排表、跨组资源或正常更新事务。参考30输入／24输出的复核及单位
纠正沿用[radio-slot-budget.md](radio-slot-budget.md)，不重复反汇编或固定表实现。

## 已核实的缺口

完整PHY、方向间隔、125us对齐、双向跨度、NSE与父窗口已在受限正常提案／peer／
native路径执行。组合业务模型尚无生产planner调用，不能称为完整AUTO。
c018d5c8三轮实际六次r1失败中fire→enqueue为1334～1537us，Host再420～442us；
源job满足声明3ms并不能证明原2ms接收期限。不能靠延长期限／加缓存解决预算。

本次隔离诊断先补齐该区间的测量：`--pcm-relay-budget`要求source-jobs、r1-failures
与原secure4MHz／1440B／10ms单SDU候选；不更改无线参数、A8/R6、装载保护、
source相位、credit、优先级或60ms缓存。原320B基线和历史失败保留。

## 实现及所有权

- `ws63_native_deadline.c::expired`保存接受fire时被中断任务ID和实际优先级，以及
  notify调用前后TCXO。使用本机`LOS_CurTaskIDGet`／`LOS_TaskPriGet`，不用可能
  错误打印的OSAL getter。源码与实际ELF核对：直接查询TCB、短scheduler锁，
  无优先级setter、堆、应用回调或日志。记录的是被中断任务，不证明嵌套IRQ根因。
- `ws63_native_work.c`在真实EventRead前后采样；下一post冻结该次wait、返回值和
  序号。失败现场读取的是当前post的副本，不是后来wait。初次configure／execute及
  现场读取实际relay／Host优先级；65535保持未知，不用源码请求25代替观测。
- 原first4失败槽增加元数据，无PCM复制池；统计保持有界、同代次不清证据。
  quiet报告在正式RELEASE／安全退休后输出，不在ISR或逐帧打印。
- 显式模式每次wait增加2次TCXO，每次接受fire增加2次TCXO及两个getter；失败
  snapshot另增加两个priority getter。故诊断有扰动，尚无经测量的开销上界。

`relay_budget_evidence.py`复用原解析／owner检查；仅同stream、精确RX due、当前post、
时间包容和成功wait顺序齐全时分解：timer迟到、fire→notify、notify span、
notify返回→wait返回、wait返回→enqueue、enqueue→Host、Host→failure。
共享事件bit1不能证明是哪次通知唤醒；notify返回→wait返回也不是纯调度器等待。
超时、旧post、后触发timer、未知getter不拼凑因果，保留原值／null。
完整性通过不等于没有迟到、物理时钟上界或PCM质量通过，原判据／FAIL／UNCONFIRMED不改。

## 软件验证及可复现证据

- host-relay-budget-20261105-r1：210/210；pool版211/211，ASan＋UBSan。
  覆盖IRQ／外任务拒绝、真实post所有权、未返回enqueue、wait冻结与原生命周期。
- relay-evidence-regression-20261105-r1：270项；新增relay证据8项、stack11项。
  覆盖空／未触发、精确分解、timeout／旧wake未知、priority未知、坏行／顺序／owner
  拒绝及实际链接路径。均为主机或静态检查，不是硬件验收。
- SDK node1 r2／node2 r1构建通过，清单428/430哈希匹配，各231份C/H与工作区一致。
  signed SHA分别030cf5656a14da3423e704f35855d43abf4af737279274ef40799341e8d6c9df、
  8da65c91830908ec96dab87376fe0780b600cce308c1505f52c054cb63a501c7。
- 组件SRAM输入131843B、RW131815B，比c018增加436B元数据；非SRAM代码／RO
  165656／165786B。不是全机RAM／动态峰值／Controller EM预算。
  OPEN选定2720B、构造2880B不变；分开的IRQ priority64、relay wait clock48、
  task priority240、RX priority288、cold priority112B，仅选定路径，不含全部ROM、
  间接分发和上下文保存，不能相加成完整峰值。
- 首次node1 r1构建后静态证据器拒绝GCC共享clock tail；保留原失败。实际三个ra
  caller只进入单指令TCXO tail，工具严格识别后r2通过，加入非等价反例；未改固件
  时限／删校验让结果变绿。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test_*evidence.py'
python3 -m unittest discover -s tools/ws63_audio -p test_stack_audit.py
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy PHY_JSON > NEW_JSON
```

构建沿用`build_audio.py`原source-jobs/r1-failures完整命令并加`--pcm-relay-budget`；
完整命令／源快照／工具／SDK／日志／哈希索引在
`artifacts/ws63-audio/relay-budget-evidence-20261105-r1/`。工具只读离线证据；
烧录和复位仍由明确的serial_flash.py／control_campaign.py执行。

软件提交时尚未烧录本候选。下一步同参数两板取证，据区间选择可回退修复并交换角色，
检查等待是否只是转移到Host队列。业务真实初选、跨组credit/FT、多SDU／分片、更新／
回退、恢复、安全、普通SLE、外部时延和长测继续未完成，不授予PROOF_ALL。

## cdef2973 单映射真实结果及修复依据

G305/T301，`control-relay-budget-g305-20261105-r2`：源3s／观察45.195457785s。
正式RX295/294、消费289/291、补零4/6；内容／重复／乱序／公开溢出0，各端4份正式
回调CRC独立匹配；native错误描述符2/6，不能直接当业务丢包数。605源job完整对账，
最大2219/2468us、overrun0。STOP／RELEASE正式完成，TERM/ACK配对，TX提交／装载／
退休／收集300/305各自相等，所列在途／pool／TXPD／buffer归零、credit2；Host峰
3208/8192无越界。原control总FAIL、TX UNCONFIRMED、未校准端到端仍不改，非长测。
本轮未交换此候选角色，不借用其它版本的交换结果。

实际relay tid14/priority25、Host tid15/priority11。G侧两次dispatch失败均在同一Host
前一回调内过了due后才重新装载timer，不是旧证据中fire后1.4ms等待的简单复现：

| group | arm超过due | fire超过due | notify span | 前一component退出超过due | failure超过due |
|---|---:|---:|---:|---:|---:|
| 135 | 1772us | 1846us | 5us | 1814us | 2496us |
| 235 | 1941us | 2014us | 2us | 1975us | 2679us |

表中arm是最后一次请求在timer stop/start之前的TCXO采样，给出重新装载发生时间的
下界，不是硬件安装完成时刻。该快照也不能排除更早一次同due已经触发；不据此
断言“最初timer从未按时装载”。修复针对当前回调已到期却仍等第二轮的处理缺口，
不是将最后一条timer记录当全部调度历史。

两条wait_begin都晚于notify返回，EventRead马上消费已存在的事件bit，不能把该wait当
fire唤醒的睡眠等待；工具正确保留ordered_partition=false。被中断task为Host，不证明
Host本身或哪个嵌套IRQ耗尽全部时间。另一条group315 late push保留，最新timer与其due
无关；T侧failure seen0＝未触发。两端元数据完整性TRUE，不等于交付通过。

据此选择[due-service.md](due-service.md)的最小执行修复：源下交后已到期的RX在当前
Host再做一次正常通道／公开poll，减少不必要的第二轮relay/FSM等待。不盲调25／11、
不放大2ms，不删除安全／同步／父链检查，仍需实际对照。原始失败、一次参数路径
预检查失败（未复位）、两板flash元数据及独立报告由due-service-evidence-20261105-r1冻结。

## be5905fc 后续身份及入队边界核对

RX通知两角色首轮结束后，在G301已正式释放且45s采集结束的边界暂停／只读／恢复。
实际kernel getter指令要求TCB stride108，name pointer+52、priority+6、tid+20；
g_osTaskCBArray运行值0xa34cf4、g_taskMaxNum28，分配29槽（含额外保留槽）。匹配
本ELF后只读取task1/14/15的64B头和32B名称，未复位、写内存或调用目标函数；
恢复状态running。该暂停不纳入PCM时延或质量窗口，随后交换角色重新烧录／复位。

| tid | 实际名称／入口 | priority | 栈容量 |
|---|---|---:|---:|
| 1 | Swt_Task／OsSwtmrTask | 0 | 2048B |
| 14 | ws63_audio／audio_task | 25 | 4096B |
| 15 | schedule_loop | 11 | 8192B |

这说明此前fire task1的身份，但不是该任务在整个等待区间持续运行的证明。be5905fc
两映射first4实际失败的fire priority主要31，另有5，不能把所有迟到归给Swt_Task。
尚缺整个IRQ余段、软件timer callback、native Host其它消息与mutex等待的时序预算。

当前ELF也含其它CU的96B同名LosTaskCB DWARF，不能据此直接读内核；本机OpenOCD
liteos_ws63实现亦固定96/+40，本次没有启用。实际LOS_TaskPriGet／TaskInfoGet各自
使用108，TaskInfoGet用+52名称，且与运行三个已知任务交叉一致。组件公开
TSK_INFO_S存储92B，对应kernel输出范围到+88，不能与私有TCB尺寸混同。
首次count29检查安全拒绝并恢复，核对额外槽及实际有效28后再读；原失败保留。
证据task-identity-g301-20261105-r1/r2和rx-notify-task-layout-20261105-r1.txt，均在artifacts。

同一ELF实际Host边界：fsm_event_func_external@0x33e3d2调用fsm_q_buf_write；
enter_critical@0x34f044进入LOS_MuxPend，timeout=-1；leave_critical走MuxPost，
set_event走SemPost。fsm_q_buf_write@0x33dee6在页满时btos_new(408)，每页20条
20B记录及8B头，可串联页。故此入口既有阻塞mutex也有扩展分配，不能搬入ISR；
本组件仅一个pending不等于全Host队列有峰值证明。不能称为每帧必分配，也不能在
未核对稳态其它消息／高水位前宣称全数据面零分配。内核SwtmrTask通过间接handler
调用（0xa0ccc2），本次没有识别当时全部handler或改其优先级／kernel行为。
以上9个函数均按ELF FUNC边界保存真实指令及edge，不将后续data反汇编当成调用。
它们是后续完整Host预算及正常AUTO准入的证据，不是放宽当前2ms或填SERVICE的理由。

## 8ab0bf71映像的软件timer静态入口（未加运行期探针）

为后续查真实handler而只读检查新node1 ELF，复用stack_audit的FUNC/指令解析，保存6个
严格函数边界：OsSwtmrTask／Init、LOS_SwtmrCreate、OsSwtmrIdVerify、LOS_GetSwtmrInfo、
osal_timer_init。`artifacts/ws63-audio/kernel-swtmr-abi-20261105-r1/`保存指令、输入SHA及推导。
实际g_percpu为48B：expiry head+16、free+20、buf pointer+24；CB数组576B＝16×36B，
IdVerify也明确mask15／stride36；CB timerId+16、inProcess+15、arg+28、handler+32。
Task在+0x60间接调用handler，返回后才推进head；Create写同一handler/arg偏移。
此版本osal_timer_init把用户handler直接传给LOS_SwtmrCreate，没有另一个通用跳板。

这些是本ELF的静态事实，不代表采到了导致迟到的callback。即使下一轮在ISR看到
Swtmr task和非空head，head也可能处于调用前／返回后的边界；需验证实际ring／CB
范围和代码地址，不能据一个函数地址推断全部等待时间或更改全局优先级。
本轮无新kernel hook、无callback参数读取、无硬件访问，继续保留完整IRQ／Host响应
未知项。下次若需要现场证据，应复用已有first4冻结机制做有界元数据采样。
