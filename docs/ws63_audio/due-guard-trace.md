# 到期接收守卫分段时间 v1

2026-11-06，接续72d5e082的重获同步守卫修正；goal ACTIVE。
现有时间合同、2ms、本轮1440B/10ms mono隔离候选及60ms/100ms对照不变。
批准stereo5ms/1440B/4MHz/AUTO/≤30ms及M0～M5继续未完成。

## 为何继续收窄，而非增加缓存/容差

0586faf5身份缓存候选两映射正式RX共23885，完整帧Host迟派发22，原生错误描述符93；
这三类不同单位，不用总丢包掩盖Host失期。133687e4保存8个首4失败快照，G305其中三次
在before-source-held-due边界后的1428～1495us才观察到失败。粗边界不能区分查询、
原生控制、安全、同步或周期回调，也包括IRQ抢占；不能断言哪一函数慢或与同一TX关联。

独立审查`audio_iob_periodic_identify()`没有发现逐帧完整配置编码；它只做范围检查和
计数换算。因此本轮没有为它新增缓存。不要为了优化假定的重复工作改变已接受参数验证。

## 可选观测及所有权

默认OFF `--pcm-due-guard-trace`，要求已有R1/source/Host stages/held-RX配置。
同一个service channel的Host忙锁内保留一个当前小记录和既有4个失败槽的冻结副本，
不保存载荷/Controller指针，不增队列，不在ISR调用应用。全部组件同定义重编译。

| 相位 | 源码边界 | 解释 |
|---|---|---|
| p1 | due_owned完成早期准入/next_delivery，实际now≥due | 复用原本读取的TCXO；此前查询开销仍在粗Host stage→p1中 |
| p2 | ws63_native_channel_poll_control返回 | p1→p2包含原生生命周期工作、抢占和观测开销 |
| p3 | ws63_native_iob_terminal返回 | 终止状态检查；不是空口状态 |
| p4 | ws63_native_iob_secure返回 | 保留原实时安全检查；失败仍原返回，不用观测授予安全通过 |
| p5 | radio_poll及最终parent检查之后、periodic之前 | 同步/生命周期门控；失败可只有短前缀 |
| p6 | audio_periodic_poll_timed返回 | 包含私有桥接/回调；在receive_failures采集之前 |

仅已到期且具备原资格的guard开始记录，其余查询不增时钟读取。p2～p6各一次TCXO。
私有begin/stamp helper只写有界元数据；begin序号按parent owner生命周期递增。
时钟0/倒退保留错误/已知前缀并停止进一步观测读钟，不能改变原协议结果；饱和不回绕。
任何退出清除active，ISR/外来任务/重入在进入private guard前拒绝，不覆盖活跃记录。
同一次receive_failures IRQ区间冻结current、timer和Host；其他路径采集默认全零UNKNOWN。
R1快照仍只有首4，所有失败总计/omitted仍来自原计数，不能将8个样本外推到所有失败。

quiet `DUE_GUARD_SCOPE`和`R1_DUE_GUARD` v1包含serial、steps、active、clock_error和6时刻，
不逐帧打印。严格成对build metadata，旧日志不添加假值/改判据。离线关联要求原R1 owner、
Host同post、stage/entry≤p1、p5≤实际失败观察≤p6≤快照；不符为UNKNOWN。相位墙钟包含
IRQ、任务抢占、日志元数据及私有回调，不能当callee纯CPU、同帧TX因果或未来上界。

## 验证及复现

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_due_guard_evidence test_host_stage_evidence
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON
```

模型保留真实service/assembler及既有STOP、安全、代次、忙锁、截止边界断言；另覆盖六段
精确模型时间、守卫跨截止但仍LOST、快照active与返回清除、外来/ISR不覆盖、未到期不
新增读钟、0/倒退观测时钟不改变协议结果、终止/安全错误短前缀和计数饱和。
新增联合R1/held-RX恢复目标属于72d5e082，避免重复列成两次恢复功能完成。
工具覆盖缺/重行、错误版本/owner/时钟/顺序、旧观测/不完整前缀及无失败未实际覆盖。
ELF检查限于真实FUNC、begin、5个stamp命名调用及helper时钟/无动态操作，不是全CFG/WCET。

旧失败完整保留于due-guard-model-20261106-r1/r2/r3：先是嵌套main测试组织，再是新目标
补全link依赖；r3进一步暴露原恢复守卫缺口，已独立复现/修正。不能将构建失败叫硬件故障。
原始输出/固件/精确命令/哈希/独立分析放artifacts，正式源码/工具/本文入Git。
观测本身有额外开销；后续两板结果单独报告，不凭短测最大值声明预算上界。

## 烧录前软件里程碑

259/259（普通池）及260/260（1440池）ASan+UBSan通过，工具227项通过。
四个最终SDK和两份模型的268个C/H及host/device CMake一致；四份构建manifest哈希
均验证通过。八轮旧PHY分析回放完全不变，未重写历史接收/资源/内容判据。
精确证明：`artifacts/ws63-audio/due-guard-software-proof-20261106-r1.json`。

最终ON固件signed SHA256：

- node1 `build-due-guard-node1-20261106-r3`：
  `068981c95791ced239e9b73d7fae5d9ad460a59290581b29bf8c47f6a568a5c0`。
- node2 `build-due-guard-node2-20261106-r1`：
  `322ca38bb468a277c4c5ebc171a85eff7a0f417bd4fc0a005047bb0a04b17dc8`。

OFF节点均为`build-due-guard-off-nodeN-20261106-r1`，元数据0、遥测字串和两个helper
均不在镜像内。它们包含72d5e082 initialized修复，因此**没有声称与0586faf5逐字节等价**。
初始node1-r1因调用形态审计失败未烧录；r2完成初步调用形态审计但尚缺一个审计反例，
同样未烧录。最终r3加入对不可达残留跳转的拒绝；编译器将四次含返回值调用共用短跳板，
第五处进入已证明直线跳板的后半段。只接受该已证明suffix，不接受任意内部标签、写sp/ra、
存储、额外调用或不可达的尾跳。原失败及审计反例均保留，不通过减少检查项让镜像过关。

实际ELF/map：组件SRAM输入153149B，RW153121B，较前版增加336B；code/RO分别
203433/203561B，不计入RAM。不是整机内存预算，仍不含厂商、对齐、动态资源、栈与EM。
due_owned入口64B、begin32B、stamp16B、receive_failures48B；所选OPEN路径2736B不变。
顺序helper不同时叠加，含调用路径的独立审计在两个`stack-due-guard-node*`目录。
ROM、间接调用、异常/IRQ上下文及实际执行峰值继续未知，不将入口帧当完整上界。

源码、模型、最终/失败构建、分析工具与重现命令冻结于
`artifacts/ws63-audio/due-guard-evidence-20261106-r1/index.json`及commit receipt。
此软件提交尚未部署；下一阶段两角色应独立记录实际源时长、正式交付/LOST/补零、
分段时间、资源及栈水位。不得把模型精确时间当成设备WCET或已验证物理校准。
