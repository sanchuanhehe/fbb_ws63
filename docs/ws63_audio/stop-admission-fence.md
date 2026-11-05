# 公开 STOP 与本地周期 RX 的准入栅栏

2026-11-06，基线4dc50b94，接续post-phase-budget.md。goal ACTIVE，M0～M5及stereo5ms/
30ms目标不变。本改动不改变r1、原2ms准入/派发门槛、无线参数或60ms接收缓存。

## 证据与实际缺口

ba1f7043两角色短测中，两个G的group315完整帧分别在本地源关闭标记后4838/4636us
被旧周期任务判成Host迟派发，原失败均保留。该标记本身不证明公开STOP已接受；
新修复以实际`audio_get_state(core)==AUDIO_STOPPING`为准，不根据时间邻近猜测状态。

直接源码顺序：公开`audio_request(STOP)`接受即将core变为STOPPING，源端点取消自己的
deadline。服务端装配器原先直到后续正常音频服务STOP的work_media才清理；期间普通channel
poll仍可能派发之前持有的副本，而公开core早已拒绝新的PCM准入。这个生命周期间隔是
明确的工程缺口；不能据此解释所有历史运行期迟到、原生RX错误或声称无线性能已修复。

## 实现与所有权

正式session backend使用`pcm_bind_context`，经service到同一channel的media_context绑定。
core指针仅为内部不透明所有者，生命周期覆盖回调；不暴露Controller指针。确切的同一core、
代次和全部回调身份可幂等验证；新代次仍要求旧RX、TX及借用资源已静止，不能只按流号跳过。
原不带context的私有诊断绑定保留，用于旧对照；不是正式backend的可选绕过路径。

正常work、新native RX任务回调及held-due入口读取实际core代次/STOPPING状态。只有所属
Host任务、非ISR、无重入时，才调用原audio_periodic_stop/rx_stop取消装配器拥有的完整或
残缺副本，并归档原cancelled/epoch账。`local_receive_closed`阻止后续准入/周期派发及
next_delivery查询；后续原生RX仍由原队列所有者正常释放，service将其计为stopped。

栅栏**不**更改owner.streaming、native RX epoch、原生TX pause、完成通知、credit、协议
STOP/RELEASE结果；channel.receiving保留其既有协议状态，另用closed区分本地准入。
正常SSAP方法、STOP完成、TX安全退休和RELEASE仍必须发生，超时仍保留底层可能引用的资源。
新代次只在原安全media绑定成功后清除closed；不会用memset/reinit跳过旧资源清理。

守卫额外读取core状态/代次，不增加载荷池或队列；取消时仅增加两次本机读钟。零/回退时钟
标记clock_valid0，不影响已经由状态/所有权确定的取消，也不伪造时间见证。错误代次或不能
安全取消的活跃借用进入原fault/清理路径，不强制释放。应用回调仍只经正式任务链路执行。

## 版本、记录与复现

manifest/campaign使用`pcm_stop_admission_version=1`，历史缺字段按0；两端类型/版本必须
匹配。正常退休后的RX_ADMISSION_SCOPE v1记录parent、最后关闭的stream generation、
是否guarded/closed、累计closures/cancelled、实际观测状态及取消前后时间。计数归channel
所有者生命周期，generation/时间仅归最后一次关闭，不能把它们当全部重启帧的逐帧记录。
state5对应本版本公开枚举STOPPING；不是原生协议状态码。未触发栅栏可能是服务STOP已先
完成，应报告未触发，不能伪造closures1。关闭后已安全重新绑定也允许closed0而保留历史账。

独立观察器复用service_timing_evidence.py，不增加重复脚本：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_r1_failure_evidence test_wake_budget_evidence test_business_review_evidence test_service_timing_evidence test_pcm_profile test_control test_stack_audit
python3 tools/ws63_audio/service_timing_evidence.py receive-admission UART --parent N
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
```

上述模型/离线命令不访问设备；SDK构建也不刷机。既有serial_flash与control_campaign会
写应用分区/复位，继续使用既有授权。源码/正式工具/本说明入Git，原始输出在artifacts。
selected ELF FUNC审计核对真实context绑定、generation/state读取、原rx_stop取消和普通/
native RX/priority三入口守卫；不是完整CFG、ROM、并发、WCET或硬件验收证明。

当前软件验证：默认host-rx-stop-fence-20261106-r2 231/231、大池pool r2 232/232，
ASan+UBSan通过；rx-stop-fence-tools-20261106-r2.log为162项通过。包括实际公开STOP接受、
完整/残缺副本、已过期帧仍只取消、重复检查、ISR/错误任务/代次、活跃借用保留、零时钟、
安全重新绑定及回调身份；在途TX保持state2、credit未归还、pending未完成。
中间r1模型/源码保留，定稿对应上述r2快照，不将旧快照冒充最新实现。

build-rx-stop-fence-node1-20261106-r2、node2-r1串行SDK通过，清单463/463、465/465，
各255份C/H与定稿相同。signed SHA256分别：
`c6506459231ee32ecedfeed062bafe2f6c3e39959d9035374e9d898d9060132c`、
`031a1c51a675128f508b4060ffa1f0d3f901f6f84c96881ae6e833d84f8c79e0`。
node1初次r1已编译/链接，但审计只认源码函数原名，拒绝GCC的bind_media.isra.1；保留该失败，
已按实际ELF FUNC唯一边界和调用目标验证，并只允许唯一的已知GCC后缀，拒绝重复/歧义。
反例测试及node1-r2/node2-r1的10项接入见证通过，不靠符号存在或数据区反汇编放行。
两端组件SRAM输入148345B（RW148317B），较ba1f7043增加48B元数据，非全机RAM；
node1代码/RO193279B另账。所选OPEN/构造2720/2880B，局部栅栏32B、media32B、rx_stop16B，
不是完整栈峰值；8KiB/7KiB余量策略继续，ROM/间接/IRQ/异常上界仍未证明。
源、固件、map/ELF、测试、审计及命令索引在rx-stop-fence-evidence-20261106-r1；
本软件里程碑尚未烧录/复位，硬件结果另行追加，不以构建和模型替代。

新版本取消的帧仍是丢弃，不能计正式交付或成功消费。旧失败和旧验收器不改写；必须同时
报告新的cancelled、剩余Host迟到、原生错误、应用回调、消费/补零和最终资源账。原生停止
完成前，本地取消不证明空口静止。后续继续运行期等待/全帧分布、可靠响应/时钟和租约，
再授权业务AUTO初选及正常更新生效/回退；不把生命周期分类修复当传输/同步/时延已通过。
