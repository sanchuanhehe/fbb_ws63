# Host 源任务阶段观测 v1

2026-11-05，接续573b00b0及business-receive-budget.md。goal ACTIVE；本增量先定位
Host响应耗时，不改变2ms门槛、r1、A/R/FT、无线参数、60ms缓存、credit或任务优先级。
原10ms/320B对照及stereo5ms/1440B/30ms目标均保留。最新硬件判定见后续追加记录。

## 边界和所有者

`--pcm-post-phases`为默认关闭的隔离观测，要求已有source-jobs及r1-failures所有者。
PCM生成入口取样，生成完成沿用原时间；公开提交前沿用原submit_before时间；
`ws63_native_work_source_inputs`在API返回后登记这些边界，登记本身不插入生成/API区间。
source_mark补采API返回上界；control poll在真实同步`audio_ws63_host_flush_submissions`
前后各取一次样。正常每帧增加四次TCXO读取，不在ISR执行应用回调，不申请堆、不加队列。
测得的是含IRQ/抢占及观测成本的本机墙钟区间，不是纯CPU时间或未来WCET。

固定source所有者包含parent、stream generation、endpoint index、ticket和Host post。
`phase_mask`为0（没有调用API）、1（API已返回）、3（进入flush但尚未返回）、7（flush已返回）。
“调用后失败”仍属于API返回，不能按ticket0推断没有调用；无效/零/回退的时钟独立报invalid。
flush返回不证明空口成功、对端交付或所有资源安全退休；原TX UNCONFIRMED与退休账不变。
scope累计attempts、submit_returns、flush_returns、invalid和各段最大值，first4样本保留细节。

R1失败仍只冻结原first4现场；新快照kind0无关联，kind1关联当前已标记source post，
kind2只关联精确的上一个**本组件已返回的source callback**，不是最后一个厂商Host工作。
后者保留host_exit/valid，不把快照之后才完成的阶段补写回失败现场。按值复制，无活动指针。
同post可解释局部等待，但本机TX序号不是对端失败RX的序号，不能称同一SDU传输测量。
旧SOURCE_JOB_SCOPE/SAMPLE、R1_FAILURE及原验收语义保持；新manifest/campaign字段
`pcm_post_phase_version=1`成对检查，缺字段按历史0，版本0出现新行则拒绝。

## 输出与独立核对

quiet任务输出SOURCE_POST_SCOPE、SOURCE_POST_SAMPLE、R1_SOURCE_POST，正常PCM不逐帧打印。
既有wake_budget_evidence读取原UART、manifest和实际ELF FUNC边界，核对真实flush调用前后
的标记顺序、四个计时点、无新增分配/通知、scope/旧源样本/失败现场身份与时间一致性。
current_partition仅在失败现场flush已完成时分解：control_prefix、generation、prepare_submit、
submit、before_flush、flush、after_flush之和必须等于entry到失败观测。partial保持未知。
previous只报告确证callback尾部及与本次target的时间重叠，不把其它间隔归给未知函数。
各区间有限最大值不变成planner的响应上界；新业务review仍TIMING_UNKNOWN/execute0。

复现（仅处理本地文件，不烧录或复位）：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_r1_failure_evidence test_wake_budget_evidence test_business_review_evidence test_service_timing_evidence test_pcm_profile test_control test_stack_audit
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
python3 tools/ws63_audio/stack_audit.py BUILD NEW_STACK
```

SDK构建沿用build_audio，增加`--pcm-post-phases`；完整argv保存在两构建driver-command.json。
烧录/控制campaign仍使用既有工具且会修改/复位设备。本地观察器输出JSON不代表PCM验收。

## 软件验证

默认host-post-phases-20261105-r5 231/231、大池pool r3 232/232（ASan+UBSan）；
post-phase-tools-20261105-r10.log 156/156。覆盖当前/精确前一post、迟到/未返回、错误scope/
IRQ/线程、重入、API跳过与拒绝、时钟0/回退、计数重置和冻结快照；反例不能混成观测通过。
中间失败夹具及旧候选保留，不改写成定稿通过。

build-post-phases-node1-20261105-r5、node2-r2串行SDK通过，各255份C/H与定稿一致；
清单474/474、464/464。signed SHA256分别：
`6d523cc568e659f9bfb77673c36e21d5368e43baa64954a0b6022986668fd8c2`、
`d1f0150e1b4f2c444b11243aa9096b618973ccba3f917007cf7ed94cbc3783e1`。
组件SRAM输入148297B（RW148269B），比cf08f2ed增加864B固定元数据，不含整套厂商栈/
动态/任务栈/EM；代码RO两节点192594/192726B另账。所选OPEN/构造路径2720/2880B，
不是全栈峰值；局部snapshot128B、source_mark80B、phase_finish32B。8KiB/7KiB余量策略不变。

原始构建、日志、分析、源码及哈希索引在post-phase-evidence-20261105-r1。曾重复调用已存在
的node1栈输出目录，工具正确拒绝、audit原件未变；shell提前截断其driver stdout日志，
细节独立记入duplicate-attempt JSON。不能声称该stdout仍完整；原audit/固件不受影响。
本软件里程碑未上板，后续以阶段实际耗时选择优化，保留所有RF/Host迟到和原总FAIL。
