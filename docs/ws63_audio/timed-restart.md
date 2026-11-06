# 定时 PCM 软件启停：子链路集成与源窗口总预算

2026-11-07，接续0c3878f2。完整 WS63 PCM goal ACTIVE，M0～M5和已批准的
4MHz/AUTO/stereo5ms/1440B/≤30ms目标未完成。保留320B/10ms、640B/20ms及现有
1440B定时候选；不把本模型列成新的无线能力或加密/恢复/互通验收。

## 已有工作与本阶段接续

已有receive_init在新START推进native RX epoch、停止旧装配器并重建定时接收。
source_start要求新stream generation及TX安全静止，再resume；源origin依照新鲜native
counter/任务时钟重新选择，不把已接受wire instant或原生计数器归零。core STOP完成
清空旧接收/播放轴，后续有效完整SDU按新的完成时刻+已配置预算预缓冲。

但原测试未把这些真实子模块串成两个流：legacy restart只有320B/LOCAL路径，late-owner
测试的STOP最终关闭native通道，没有在同一ISO上再次START。当前builder仍明确禁止
service-timing+restart/recovery；本阶段先验证正确性和补预算，**没有直接解除构建门禁**。

## 新集成模型的边界

`tests/test_timed_restart.c`复用service/native边界夹具，链接实际core、service-channel、
service-timing、periodic、接收预算/迟帧和radio/business模型。两个无线角色分别执行
正常public START、owner方法、RX重建、source resume、public STOP及第二次START。
backend请求桥接和native/peer/clock/retirement由夹具提供；不是实际协调器/SSAP对端、
ROM定时器、射频或密码学实现验证。正式模型回调仍只由core在任务上下文调用。

| 场景 | 检查的实际契约 |
|---|---|
| 第一次和第二次START | 公共generation1→2，native RX epoch单调推进，已接受wire/原生组计数保留 |
| 重新选择源窗口 | 当前组收集已关闭，选择下一组；第二流从65535附近继续，不回到0或旧origin |
| 正常完整SDU | assembler在r1前持有，周期派发到正式core RX，再由绝对sink消费 |
| 完整迟派发 | 现有v3剩余播放预算，HOST_LATE保留；正式回调和实际消费分别计数 |
| 长虚拟暂停和SDU序号回绕 | 65535→0，使用新流播放轴；虚拟约655秒不是硬件运行时长/漂移证明 |
| 旧代次事件 | 拒绝旧TX完成、旧RX句柄、旧native epoch，credit不被旧完成重复增加 |
| 旧许可/旧空口counter | 旧v3许可不能建立新播放轴；新queue epoch不能救活陈旧空口身份 |
| 两种陈旧时刻 | 超1秒条件投影范围的counter按映射无效拒绝；近期但r1已过的counter按准入迟到拒绝，不把二者都称无线丢包 |
| STOP仍有在途TX | public credit保持占用；只有模拟native真实退休边界后Host take，再归还credit并完成STOP |
| STOP仍有未派发RX | 取消装配槽、归档统计，回调静止后允许新START；未将取消计交付成功 |
| 最后关闭 | 同一native通道完成两个流后退休，无公开/装配/模拟native资源残留 |

每角色两流共4个有效RX及4次sink返回；其中2个v3迟帧保留超差。每流一个TX经过public
复制、真实timed submit、模拟native退休及实际Host取完成，public credit从2→1→2。
这是一组确定性模型场景，不是双向100 SDU/s、1000次硬件启停、长测或99.9%指标。
定时器快照/调度及物理clock界未由这些模型证明，也没有移动r1/2ms/60ms。

## 修复控制层重启总源窗口预算

`audio_pcm_endpoint_duration_ms()`供audio_control的应用阶段预算使用。原实现只为
RECONFIGURE乘cycle数，普通STOP/START重启仍只返回一个源窗口。现改为已有
MULTI_CYCLES判定，计入两个重启窗口；单流及原重配置结果保持。

例如legacy fixture实际提交两轮各100个10ms SDU，总计划源窗口2秒；原helper返回1秒。
`test_pcm_restart.c`新增断言对照两轮实际模型提交数×周期，旧生产代码失败。控制层的
独立协议/建链余量仍另计；这个helper是**计划源窗口之和**，不是首末实际生成跨度或
STOP/START包含等待的整个墙钟时长，不能用来替代CYCLE实际时刻记录。

没有变更标准PCM报文、wire instant、A/R/FT/G/P、PHY、缓存、credit/队列、实际STOP
期限或资源静止门控。最大配置86400000ms×3仍在uint32范围。未用总预算增加来延长
逐操作2秒保护期限或吞掉已有超时/失败。

## 软件结果与失败纠正

- host-timed-restart-integration-20261107-r4：279/279 ASan+UBSan，先验证两角色两流的
  组合；此时尚未加入回绕/新预算回归。最终r5默认279/279、pool-r1为280/280，包含
  长虚拟暂停/65535→0、旧完成/epoch/许可及两类陈旧时刻，ASan+UBSan通过。
- host-timed-restart-duration-before-20261107-r1保留2个失败。public_pcm_software_restart
  对照200个真实模型提交的预算断言是生产缺陷负例；另一个新夹具错误地把超投影范围的
  古老counter期待成准入迟到，是夹具原因误分类，不能算第二个生产缺陷。
- integration-r1编译失败来自把receive_clock.valid误写成anchored；r2链接漏了共享
  radio-planner目标补充。将新目标放入已有公共target处理之前以复用配置，未重复维护
  一份planner实现。r3断言错误地要求已关闭的当前窗口可选；按既有strict collect规则
  修正为下一组，并使虚拟clock/收集/SDU时刻一致；没有放宽生产门槛。
- 上述过程失败、旧C、JUnit/命令/日志均保留，不能将它们描述成无线或硬件失败。
  新模型不改变既有late-owner/service timing测试的默认入口、ABI或边界。

复现（均不访问设备）：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
# 已生成的主机build可只执行新场景；不把主机结果当硬件成功
ctest --test-dir artifacts/ws63-audio/NEW/build -R timed_public_core_service_restart_generation_and_credit --output-on-failure
```

SDK验证使用已有明文320B/10ms两流重启入口，仅构建/审核，不烧录或复位。最终源码快照、
ELF/固件/预算及哈希另在阶段proof列出。设备仍21314125 G305/T301正常静止；不把它们
的旧单流加密结果作为新源码或timed restart的硬件结果。

## 接下来的完整接入（仍未完成）

1. 以明确版本接入timed+restart候选，保留旧模式；逐流保存真实源首末、origin选择、
   正式RX/消费及统计的原始代次，解决当前单流quiet报告在新START覆盖旧上下文的问题。
   不能仅解除builder限制或重标旧记录，然后把单流验收器的失败改成通过。
2. 复用正常协调器/SSAP START、STOP及成功响应的顺序，完成两板加密定时两流和角色交换；
   不重置Controller时钟/计数/nonce或注入anchor，不以core模型的backend完成代替真实响应。
3. 继续异常回收/断链自动恢复和取消；旧队列、许可、时间轴及未安全退休TX必须隔离。
   当前正常同通道重启模型不是父链重新建立或受控故障恢复。
4. 参数改变仍走正常协商/约定生效与在途过渡，再接业务planner。Host/clock可靠界、
   新deadline替换分支的硬件覆盖、RX根因、物理E2E、安全/SLE、1000启停/100恢复和
   1h/24h验收全部保持未完成。原goal不收缩为本里程碑。

最终SDK与审核证据（本轮没有设备操作）：

- build-restart-duration-node{1,2}-20261107-r2均成功；完整argv/cwd与源码快照保留。
  两模型与两SDK的281份C/H/CMake逐字节一致，新主机fixture不在firmware map中。
  SDK为明文320B/10ms、两轮各1秒；不是timed+restart，也没有用它冒充加密重启验证。
- 两端实际FUNC `audio_pcm_endpoint_duration_ms`均为`li a0,2000; ret`，控制流程有真实
  调用点；不只核对源码表达式。node1 signed SHA256：
  d95bbbbd724910c802785d329b04140bcf462b936eca729ad3e042c2ecd7bbf2；node2：
  c9599ee407a900857747650978349e3ddca5c5bd56d798182952f8de3891b994。
- 早期node1 r1完成SDK产物但外层驱动在link审核拒绝，manifest未完成，记作驱动失败。
  此多流配置的GCC把report_totals/full内联到真实`report.part.10`。补充限定的审核分支：
  原report_totals不存在时，仅接受唯一numeric report.part.N FUNC及真实
  pcm_endpoint_poll_owned→该report的调用，仍检查其stop snapshot调用、所有原RX门控
  及frozen admission报告边界；没有为报告符号人为修改固件noinline或跳过安全检查。
- 新审核按实际FUNC地址/大小读指令，反例覆盖缺调用、错误caller、相邻text/data样式
  指令不能补函数内调用，以及重复folded FUNC。无actual ELF的旧合成入口不授予折叠
  例外；独立report_totals路径结果保持。r1失败及独立复核保留，r2重新完成正式驱动。
- timed-restart-tools-20261107-r2.log为108项service timing/restart/profile/control回归，
  包含新增反例；r1的33项初测也保留。ROM/packed timer及现有absolute-rearm审核均通过，
  这是静态/模型证据，不是其未覆盖分支硬件执行。
- 此**明文320B重启配置**的组件SRAM输入94905B、RW94877B、代码/RO155656/155788B；
  所选OPEN2688B、endpoint poll112B、folded quiet report144B、duration helper0B。
  它与已部署1440B/加密/观测候选的特性配置不同，不据差额宣称节省内存。仍不含全机
  padding、厂商完整内存、动态资源、Host栈/IRQ/context或Controller EM；没有完整峰值。

子链路模型沿用late-owner夹具的late response1000us、clock error100us条件输入，不是
已部署候选的3000us/0配置，更不是可靠物理界或服务保证。本文结果限所有权/代次/
绝对轴的组合场景，不据它升级任何H/E、SERVICE、时延或能力声明。

完整旧失败、源码、模型、SDK/ELF/map/固件、工具及独立proof/哈希校验在
artifacts/ws63-audio/timed-restart-integration-evidence-20261107-r1；commit-receipt记录
最终源码提交。原始数据不入Git。下一小里程碑按上文1～4接续，完整goal保持ACTIVE。
