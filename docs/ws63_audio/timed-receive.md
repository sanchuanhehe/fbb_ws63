# 有界 SDU 定时任务交付

2026-11-04，源基线06aa6425a，当前WS63业务自适应PCM goal保持ACTIVE。
这是标准收集／交付执行的一个原语里程碑，不是完整r1时序或生产AUTO实现。

## 改变与所有权

`core/audio_periodic.c`在原12个接收装配槽内保存完整SDU，增加显式timed API：
`audio_periodic_init_timed`、`push_timed`、`poll_timed`、`next_delivery`。
没有新增一层PCM队列、逐帧堆、任务、IRQ应用逻辑或载荷私有头。旧立即交付API保留，
两模式共用分片、内容去重、冲突、截短／空填充判定；模式API混用明确STATE错误。

- 每个SDU的delivery与hard deadline不可变，要求deadline>delivery。后续分片不能改时刻。
- push只校验／有界复制／标记ready，不执行任何应用回调，包括坏包、队满和迟到分支。
- 在delivery之前，完整或已判无效的SDU都保持在原槽中；poll按delivery、完整扩展序号排序。
- 到delivery仍缺片，立即报告LOST，剩余dispatch grace不能用来继续装配。到期后新分片拒绝TIMEOUT。
- 完整SDU在hard deadline之前可交付，达到deadline则报告LOST；无效内容报告INVALID，均不计有效PCM成功。
- 每次回调之前重新读同一域单调时钟，慢回调后不沿用旧now。每轮最多12次交付；不睡眠、不重试等待。
- reader失败／时间倒退时返回明确错误，余下槽继续持有；不能用0伪装时钟或强清再报成功。
  读出0本身是合法观测。session必须处理故障／停止，纯复制槽可经stop安全取消。
- busy跨reader和借用回调保持；同步stop、重入push/poll/init/next均拒绝。stop只由拥有任务在调用退出后执行。
- next_delivery只给出最早拥有目标，用于今后的绝对wake仲裁；空队列BUSY且输出不变，不暗中拥有／重配硬件timer。

回调`reference_us`仍为0、`time_quality=LOCAL`：delivery是接收侧目标，不是源生成时间，
不能冒充CALIBRATED。读时钟到进入回调间仍可能被抢占；本原语不授予CPU抢占误差上界或端到端时延证明。
全缺失SDU需要session标准时间轴，装配器不凭收到的counter虚构整帧缺失；DLI与空口分片继续分开。

## 与协议时间映射的接入边界

本机标准§6.5.3.2.2以协商的G组instant、G/P、A/R和FT定义收集与r1交付。
原始两板日志还证明当前诊断G第0事件local等于wire instant，而T获取同步后窗口位置发生变化：
`control-pcm-origin-g305-20261104-r1`的T前4行remote(coarse125us tick / fine us)为26574/123、26654/122、26738/87、26818/87，
wire instant26580、group80；这些是map区间起点，不是可固定补500us的协议组起点。
同轮G local为26580、26660、26740、26820。精确原行及哈希在对应硬件证据目录，不能据少量样本证明通用漂移上界。

后续必须从已接受instant和独立确认的载荷计数原点建立每SDU身份／目标，再用新鲜父关联映射到
明确的本地单调时钟域；30bit回绕、fine、采样／映射误差、失步与重建代次都须验证。
不能用可变RX窗口、native callback的TCXO观察时刻或未校准的两板时钟直接替代。

**本次API尚无生产初始化调用者，timed函数在当前SDK镜像被GC。**
当前正常服务仍走立即交付诊断，非零A/R仍UNSUPPORTED，不把本次定时原语写成原生支持。
下一步还包括：真实radio→task时钟／计数映射、接收delivery加入source/playout绝对wake仲裁、
session启停／失步重建和统计归档、TX收集执行与多SDU安全供给，以及真实业务planner／正常更新回退。

## 软件证据

- `host-timed-rx-20261104-r3`180/180、`host-timed-rx-pool-20261104-r3`181/181 ASan+UBSan通过。
- 新用例覆盖到期前保留、乱序／同刻排序、冲突与部分SDU、grace与装配分离、不可变时间、
  慢回调、reader失败与倒退后资源保留、停止回收／新代次、16bit序号回绕、64bit时间上界、
  12槽同时交付及最多12读／dispatch、完整640／1440B多片逆序重组。
- 两端SDK及全部实际call-edge／安全门审计通过；7项栈审计工具测试通过。
- 组件静态SRAM输入123932B、RW123918B，较前序增加144B元数据；非SRAM代码/RO145036B。
  不含对齐、动态资源、整套厂商栈、共享Host栈及Controller EM；原12槽PCM载荷没有按本轮长度减半核算。
- 所选OPEN2720B／构造2880B保持，非完整峰值。node1 r1新鲜`.su`中timed push96B、poll32B、
  共享append32B、legacy push48B、deliver64B；不含回调／reader／ROM／上下文链。
  r2增量构建未重新生成这些报告，没有把旧文件伪装fresh；r1/r2生产C与头文件SHA已核对相同。

| SDK目录，artifacts/ws63-audio/下 | signed SHA256 | 清单 |
|---|---|---|
| build-timed-rx-node1-20261104-r2 | f03c1e83380809e5a6c06d3198db81d878dc626d11b0a8a3d8b38e88bad12b34 | 391 |
| build-timed-rx-node2-20261104-r1 | b3c2e84669d29e61e05cbec79dfb396c432325df8837d1498683f954086d9668 | 393 |

源码／报告／固件／测试／精确构建命令及源快照固定在`timed-rx-evidence-20261104-r1/index.json`。
新timed路径目前只在主机测试执行，尚无硬件定时交付验收；共享legacy装配路径的硬件回归将单独记录。
不能挪用6000f318的旧硬件结果；不放宽30ms、99.9%、恢复、安全、普通SLE或M0～M5。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/NEW_SDK artifacts/ws63-audio/NEW_STACK
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/timed-rx-evidence-20261104-r1/index.json
```

这些软件命令不烧录／复位设备。硬件仍沿用已授权两板应用分区与nRESET，未操作音频外设或逻辑分析仪。
