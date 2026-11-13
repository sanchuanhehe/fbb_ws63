# STOP、接收尾帧与 RELEASE（语义版本1）

2026-11-13；实现基线3730c8b7。本增量属于当前仍ACTIVE的WS63 PCM M0～M5，
不替代交付率、时延、恢复、安全、普通SLE、AUTO或长测要求。当前源码提交用
`git log -1 --format=%H -- docs/ws63_audio/stop-tail-policy.md`定位；软件证据记录
提交前基线与逐文件SHA，不将模型、构建写成硬件通过。

## 独立核对的证据与边界

| 性质 / 证据 | WS63选择与实现 | 证明范围 |
|---|---|---|
| 标准：本机T/XS30003-2025 V1.1.0 §8.2.6、§8.2.7，印刷页46/47；STOP停止传输但保留关联，RELEASE移除关联，可按参数清配置 | 公开STOPPING→READY表示本地STOPPED且仍可START；RELEASE→DISCONNECTED。SSAP标准STOP字节不变 | 未发现指定尾帧排空/丢弃、最后序号、共同停止时刻或drain字段；本地策略不冒充协议字段 |
| D/I：Hi3322 `libsle_service.a::ssf_as_client.c.obj`，`bs_sle_stop_audio_stream`0x10a重定位调用`saf_asmc_stop_stream`；返回后的0x11c调用`sle_update_ep_state`；另有异步`sle_as_asmc_operation_result_callback` | 请求接受、协议结果、资源退休、播放尾帧完成分账 | 静态调用/状态路径，不是DSP队列策略或Hi3322硬件结果；不能由API返回值推断异步完成 |
| D/I：同一结果分发函数中release0x61a、remove-path0xd5e及独立remove-path回调；另有`bs_sle_release_audio_stream` | STOP不调用RELEASE替代停止；保留原通道/父连接/安全与资源复核 | 仅支持STOP/RELEASE分离，不证明所有异常出口都已分析 |
| D：Hi3372 `ssf_as_stru.h`有OPENED/STARTING/STREAMING/STOPED/CLOSED；`ssf_as.h`有独立stop/release接口 | 保留再次START及异步状态转换 | 头文件契约不是无线/播放硬件证据。已找到的UX STOPPING/STOPPED在`ux_api_bt_audio.h`，属于BT；不能称作SLE专属实现。SLE wrapper有STOPED，通用UX音频有STOPPED，尾帧策略仍未知 |
| 本机直接源码：3730中STOP立即STOPPING；rx_poll/sink_poll仅STREAMING；成功STOP的clear_quiescent清公开RX | 新增本地STOPPING_DRAIN，区分未回调副本与已交付尾帧；故障/断链仍立即取消 | 原策略可以解释“正式回调后、消费前”的本地STOP取消，不能据此命名无线丢包 |

参考原库四个SHA与182对象的已有审计完整性重新核查，`hi3322-stop-reference-check-20261113-r1/result.json`通过。
标准PDF、四库、五份Hi3372头文件、五段Hi3322反汇编的路径/SHA/提取命令在
`artifacts/ws63-audio/stop-reference-20261113-r1/result.json`；同目录保留原文、摘录、
复制头文件与重现脚本。它们是本机版本证据，不是可直接套用的WS63 ABI。

## 本地策略与所有权

- `audio_request(STOP)`默认`AUDIO_STOP_DRAIN`；显式
  `audio_request_stop(ctx,AUDIO_STOP_CANCEL)`用于抢占或立即停止对照；已在排空时可
  合并到同一个STOP，保持原token、期限和单次完成，不再发送第二次STOP。公开状态仍
  AUDIO_STOPPING；`AUDIO_STOPPING_DRAIN`只是本地phase，不改标准报文/访问点状态。
- 接受STOP的同一锁内关闭提交/RX准入，绑定generation/token，并标记最多12个尾槽。
  已进入正式receive回调但尚未返回的借用也纳入尾帧；它必须先返回。已选择的consume
  借用允许返回，但不重复计为新增尾帧。其余回调尚未开始的副本取消为cancel_before。
  Worker/回调重入保护不变，不在ISR执行应用逻辑，不在回调借用中释放槽。
- 正常STOP仅消费标记的、已正式交付副本，沿原会话/序号绝对播放时间轴。没有新接收
  回调，不生成新PCM，不为尾部缺口补零，不按到达或STOP时刻重设播放。已排定的
  重新预缓冲时刻可继续生效；新帧不能建立新时间轴。过期/错过原消费机会仍记expired。
- 排空上限为接受请求开始的100000us，属于本地工程策略，不是标准容差或调度WCET。
  原2秒底层退休期限不变。慢sink不可被同步API抢占；返回后记录真实时间及超限，
  不回填为按时消费。无consume回调不能伪称排空，取消并记UNSUPPORTED。
- 本地尾帧已空（消费/取消/过期之一）且底层成功静止后才报告STOP完成/READY。
  尾帧超时可安全取消组件自己的副本，`tail_result=TIMEOUT`保留；随后协议STOP可完成，
  但“正常尾帧全部消费”验收失败。底层未静止且2秒超时仍FAULTED并保留在途资源，
  不能因本地队列空而归还仍被借用的TX credit。
- backend故障、安全失效、断链/复位在任务边界立即取消尾帧，独立记录取消及原因。
  `audio_backend_radio(lost)`在STOPPING只可关闭，不允许恢复重开准入。软件不能抢占
  正在执行的应用回调；该借用返回前不得清理。安全退休不等于空口成功或对端交付。
- STOP保留数据通道；公开stream generation仍按既有规则前进，旧公开句柄无效，
  START获取新句柄并重置媒体序号/播放轴。generation改变不是创建新ISO。只有RELEASE
  才走路径撤销/会话清理；真正同一路径再次START还需原生/两板证据。

核心实现：`core/audio_core.c`、`core/audio_internal.h`、`include/ws63_audio.h`。
`audio_get_stop_status`返回单次STOP有界快照，不借出PCM指针。端点
`app/audio_pcm_endpoint.c`复用既有绝对定时器，在WAIT_STOP只唤醒sink；不增加任务、
PCM池、credit或相对delay循环。任务上下文、媒体/父连接退休后输出STOP_TAIL，
多周期保存CYCLE_STOP_TAIL；容量沿用既有周期/退休报告上限，无逐帧打印。

## 记录与验收

STOP_TAIL版本1保存generation/token、policy/phase、接受（即关闭新提交）时间、
排空deadline、TX安全退休时间、尾帧完成、最后实际consume返回/计划时刻/最大偏差、
STOP完成、再次START、RELEASE；eligible/consumed/cancel_before/cancel_after/expired
和tail_result分别报告。native_quiet是backend介质引用证书；associated是核心依据
backend契约的状态，不是额外寄存器回读。路径实际关联仍由服务/native证据核对。
所有时间在该板单调时钟；不相减两端时钟，不据此认证端到端100ms。

尾帧账：eligible = consumed + cancel_after + expired；未进入回调的cancel_before
单列，不进入这条尾帧等式。公开RX lifetime账及旧计数含义不改。新工具
`tools/ws63_audio/stop_tail_evidence.py CAPTURE`叠加既有live-map及TX/RX安全退休、
每次真实STOP仅一次RX drain检查，要求新manifest/capture显式版本1；缺证、重复、
超时、尾帧丢弃不能判正常排空通过。它不改旧control-result或M0～M5总判据。

历史18帧保留为**本地STOP策略取消的已交付尾帧**，不是空口丢包、补零或成功消费：
`initial-map-refresh-media-evidence-20261113-r1`的1192正式回调/1174消费/18取消；
acquisition-normalize阶段另有1200/1182/18，属于另一批实验，不能合并为同一批。
此前d970的597/589/8、native错误4、补零3也保持原结果，不由新策略追认。
3730修复RX drain重复进入后的候选尚未烧录；本次在该安全边界接续，无实验中断。

## 软件验证与后续硬件边界

- ASan+UBSan：`host-stop-tail-20261113-r9`422/422，pool配置
  `host-stop-tail-pool-20261113-r9`423/423。主机1000启停仍是模型，不是1000次实板。
- 新真实核心模型覆盖正常/立即停止、后端早/晚完成、未静止TX保留、排空/操作超时、
  缺口/过期、慢sink/缺sink、回调内STOP、重新预缓冲、序号/32位边界及故障取消。
  session_backend真实协调模型覆盖远端STOP、不重复发STOP及同关联再次START。
  端点模型按真实绝对deadline查询消费尾帧；旧即停所有权夹具显式选择CANCEL。
  r1～r8中间验证/失败/编译记录原样保留，旧固件/硬件FAIL不改。
- 工具回归`stop-tail-tool-tests-r2.log`852/852。标准及参考静态核查不计硬件通过。
- 最终r9两组模型与r4七SDK均匹配331项组件输入；review为
  `stop-tail-software-review-r3.json`。两组ISO、PCM320、普通SSAP及一个high
  compile-only构建成功。相对3730，PCM组件静态SRAM+488B、代码/只读+约2.3KiB，
  ISO/SSAP静态+128B；不是整机RAM。selected OPEN仍2816B（high2864B），
  request_policy80B、control_poll48B、audio_poll112B、stop timer32B入口帧；
  间接/ROM/中断保存及全路径峰值未知，不机械累加所有函数。
  七个完整固件SHA、各输入/ELF/map/反汇编及审计命令均在review与各manifest。
  当前新候选尚未开始实板；不预先宣称完成。
  待两角色320B/10ms正常停止对照、同ISO再次START、立即取消、慢sink/超时、
  远端STOP/断链/复位、安全及RELEASE credit完整回收。整机RAM/异常栈上界未知。

重现（均先确认当前设备/构建安全边界；下列命令不烧录/复位）：
```
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440 --temporary-build
python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
python3 tools/ws63_audio/audit_hi3322_reference.py NEW_REF --check-record artifacts/ws63-audio/hi3322-reference-audit-r1/result.json
python3 tools/ws63_audio/stop_tail_evidence.py artifacts/ws63-audio/CAPTURE
```

最终320B/10ms候选签名镜像（r4，软件验证，尚未烧录）：

| 角色构建 | SHA-256 |
|---|---|
| build-stop-tail-pcm320-node1-20261113-r4 | `63899678ec17ca0db15676ec186cc308e4d3aa66a36d342b146fc19a172ebf39` |
| build-stop-tail-pcm320-node2-20261113-r4 | `c90d17ddc13cfe86e103df861f8d53ad0737536736dc6e90caf3114a8e2b6231` |
