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

## a68952e8 共享legacy装配路径两板回归

新timed API仍未生产调用；本轮实际运行的是共享append后的**立即交付基线**，
1440B/10ms/mono、14/13、event27、new1/FT1、60ms缓存。每轮请求3s源，观察45.177／45.162s。

| G/T映射 | 正式RX | 有效sink消费 | RX错误 | 补零 | 回调后取消 | 源提交拒绝 |
|---|---|---|---|---|---|---|
| G305/T301 | 291/291 | 287/289 | 5/9 | 7/9 | 4/2 | 0/4 |
| G301/T305 | 294/300 | 288/298 | 7/0 | 6/0 | 6/2 | 0/0 |

四端fault、内容错误、重复、乱序及公开溢出均0。TX接受=装载=安全退休=Host取回为300/301、300/305。
所列公开TX/RX、原生队列／在途／DONE、TXPD及缓冲归零，credit回2；正常TERM/ACK及child退休通过窄观察。
各端首4 CRC／wire／PHY／两域计数／源时间精确见证匹配，但不等同于全帧离线载荷捕获。
Host栈峰G/T为3220/3192、3192/3192B，8KiB且overflow0；非所有异常／ISR／安全路径上界。
原control结果两轮均unsupported/FAIL、进程exit1，TX均UNCONFIRMED，完整保存。

原目录`control-timed-rx-g305-20261104-r1/`、`control-timed-rx-g301-20261104-r1/`；
独立文件名`timed-rx-legacy-result.json`，不覆盖`control-result.json`。
四次烧录reset_exit／flash_exit均0，镜像哈希匹配上表。当前安装G301=node1、T305=node2且PCM正常停止。
没有真实timed交付、A/R或校准时延的硬件通过结论，原30ms／99.9%及M0～M5继续未完成。
硬件与工具证据索引：`artifacts/ws63-audio/timed-rx-hardware-evidence-20261104-r1/index.json`。

## 一次NO_CREDIT的已退休等待证据

G305/T301轮，T301源index298返回NO_CREDIT；同一设备、同一native owner、本轮单流运行中的保留ticket294记录：

| 本板TCXO时间(us) | 事件 |
|---|---|
| 6552074 | ticket294原生接受 |
| 6556362 | 原生装载 |
| 6570836 | 原生安全退休时间观察 |
| 6571618 | index298提交尝试，返回NO_CREDIT |
| 6571712 | 拒绝后快照：tx_used2／credits0 |
| 6572282 | Host取回ticket294，恢复可复用资源 |

该ticket的原生排队4288us、native hold14474us、DONE→Host取回1446us，合计同ticket驻留20208us；拒绝发生在退休782us后、取回664us前。
`retired_credit_gap_observation`用显式代次／包长、源合同、原始行及正常退休账关联此交叠。
residency原行尚未打印其source_generation，工具将sample_stream_generation标为未知；不支持跨stream身份归因。
它不是全部并发槽状态的原子快照，也不据此解释其余3次拒绝、丢包或RF根因。
程序取回14ms、按时交付及空口成功继续分开；未知状态不命名为超时或ACK。

下一步优先在真实拥有任务中消除“已退休但生成前未取回”的窗口：用确定性测试在常规poll和
source之间注入DONE，验证有界完成收集／公开credit更新先于新提交；保留停止、安全、代次与回调重入守卫。
没有已退休资源时仍返回真实NO_CREDIT，不增加credit／队列、不提前释放INFLIGHT，也不通过重试隐藏拒绝计数。
跨组14ms持有及其它拒绝仍需原生flush／调度证据；本轮不声称根因全解或资源充分支持new2。

## 拒绝观察器的时间合同纠正

6000f318后`generated_us`是生成函数返回后的观察，旧helper的“差值严格等于index差×period”
只适用于旧计划时间。四次拒绝的新观测相对绝对计划的滞后分别195/359/199/393us；原索引、
期限、拒绝和载荷不改。`source_rejection_observation(..., observed_origin=True)`改为核对唯一SOURCE_ORIGIN、
代次／周期、计划不晚于生成及实际时钟单调；默认nominal合同保持原规则。
`analyze_control.py`仅按显式`pcm_tx_origin_audit`转发此语义；没有把此helper接入整体成功门槛。
large诊断本来的control unsupported/FAIL与此helper无关。startup旧nominal观察器不作为新生成时间的证据，
精确source/native关系使用已验证的`native_tx_origin_observation`。

新增gap工具只报告一个已记录ticket的退休等待交叠，不给PCM通过标志，full_acceptance固定false。
44项观察器与8项campaign测试通过。两个旧无origin标志的日志用新工具与a68952e8工具复放完全相同；
更早保存的原报告已有其它诊断字段差异，三个版本总判据均FAIL，原报告不改。
比较结果和工具版本见`legacy-tool-compatibility.json`，未声称与最早报告逐字节一致。

## 下一步收集边界须区分SDU接收与生成

重新读取标准§6.5.3.2.2，t0定义基于**发送端接收高层递交的SDU**，而不是PCM采样／生成时刻。
后续应明确绑定本机MAC／Host接入点，分别记录生成完成、公开复制接受、原生SDU接受和装载；
不能将其中任意两个直接视为同一时刻。现有service模型对ready相位／提交上界的声明是保守输入模式，
不是“标准要求PCM一定在收集阈值后才生成”的通用结论。应用生成→消费期限仍从真实生成观察核查，
不能通过改MAC收集边界延长期限。该边界核查、真实时钟映射、定时任务wake、TX窗口／flush和业务AUTO继续推进。
