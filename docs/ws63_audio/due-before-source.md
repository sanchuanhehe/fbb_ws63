# 常规 Host 工作后的单次到期服务

2026-11-06，基线a4e269ea。goal ACTIVE；保留原10ms/320B、60ms/100ms和隔离1440B/10ms
mono对照，以及已批准的stereo5ms/30ms目标。此次不改变PHY、A/R/FT/G/P、r1、2ms门槛、
PCM载荷、credit、池容量或任务优先级，不声明新增无线能力或业务AUTO已可执行。

## 实测依据与假设

eb6b4b8d两次G305运行期现场中，当前Host post在条件target前1061/656us已进入；精确前一
source callback分别在target前1295/891us返回，其flush后尾部51/61us，不曾跨target。
但同generation/due/token的timer在target后1823/685us才重装，随后338/1366us记录迟派发。
这支持检查“常规Host后→端点credit/源工作/重臂→源后到期处理”之间的顺序；不证明这些
区间是纯CPU、唯一根因，或解释其它timer/relay/原生RX错误。原始失败见stop-admission-fence.md。

STOP时间契约已独立补齐并提交a4e269ea，不能把它与本次调度位置变化混为同一修复。
Hi3322任务分发/队列参考仍沿用既有hi3322-reference.md的证据边界；没有从静态库推导本机
响应上界，也没有将编码帧、SDU周期、无线组周期和播放缓存合为一个10ms。

## 执行契约

新增默认关闭`--pcm-due-before-source`，要求完整after-source/held-priority/entry及既有
service/source/relay观察依赖。正常stage8在常规channel和Host/core工作之后、控制时钟观察
和源端点poll之前，只调用一次`audio_pcm_endpoint_service_before_source`。
新wrapper调用原endpoint_due_pass，使用独立24B计数，不复制其实现。

worker重新读真实时钟和held target，仅已到期帧走原native生命周期、父连接/security/sync/
STOP检查及原periodic派发，再经原Host/session/core正式任务回调。已经过期/不完整的帧仍
按原规则失败；未到期/无RX不等待、不自旋。不直接生成/提交新源PCM，不直接重装timer。
正式应用回调允许原契约内的提交/异步STOP，后续正常端点poll继续检查状态和绝对source轴，
原源后服务仍负责相应wake刷新。没有增加独立相对delay循环或修改core消费顺序。

这可能把已有RX工作移到源准备之前，**必须同时观察TX供给/期限、源作业、正式交付和
消费**；不能只因私有r1 late减少就宣布整体改善。未知Host响应/时钟界继续UNKNOWN，
不得把有限最大值授予SERVICE/ALL证明。实际更新A/R/FT/G/无线参数仍需原正常协商/生效路径。

## 观测和版本

`pcm_due_before_source_version=1`严格成对声明，缺字段按旧0；不满足依赖在构建/采集前拒绝。
quiet任务输出DUE_BEFORE_SOURCE v1的checks/runs/busy/errors/max；runs不是有效SDU数，
max仅为实际运行分支的本机墙钟包围，含抢占/IRQ/应用回调，未运行查询成本不因此有上界。
这些计数和entry/after各自独立；priority调用/延后总账必须等于三个实际入口的对应总数，
不能为了新入口放宽原记录。声明0却出现新行拒绝。

正式工具复用relay_budget_evidence/wake_budget_evidence。实际ELF FUNC/CFG审计核对
常规Host调用到生产者的所选路径须经过middle，且新wrapper调用同一worker、没有新源/
timer/打印路径。模型覆盖状态/边界；静态CFG可达性不是所有分支、ROM或WCET证明。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_relay_budget_evidence test_service_timing_evidence test_r1_failure_evidence test_wake_budget_evidence test_business_review_evidence test_pcm_profile test_control test_stack_audit
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
```

依赖、输入输出及设备影响沿用tools/ws63_audio/README：模型/构建/离线重放不接触设备，
既有serial_flash/control_campaign会写授权应用区并复位。正常固件不逐帧打印/堆分配，
工具和配置入Git，原始输出/固件/波形留artifacts。

## 软件证据与对照资格

host-before-source-20261106-r1 232/232、大池pool r1 233/233，ASan+UBSan通过。
新增真实endpoint/core模型覆盖常规工作跨target但没有生成新源的情况，正式callback在
新入口执行，源计数/序号及timer arm不变；覆盖空检查、正常STOP回调、security错误、
ISR/错误任务/回调重入。原未开启入口/after全部模型保持运行。工具185项通过，
before-source-tools-20261106-r2.log；r1仅缺失夹具的RX通知依赖而拒绝，原记录保留。

build-before-source-node1/node2-20261106-r1两SDK串行通过，清单531/531、466/466，
各255份C/H及模型258份源码文件与定稿一致。signed SHA256分别：
`10e2d1c6d9a2ff08999b672383e39e2d1a8329d6242866c728eb0ac5baf34ce6`、
`2532cff9fc1d25e14de87fd2c37c04c0e695ff1a3f0f890c89ac737f029a99c8`。
组件SRAM输入148753B/RW148725B，比a4e269ea多72B：24B活动endpoint统计及两份已有
退休报告快照各24B，不能只按活动对象算24B。不是全机RAM；代码RO195207/195329B另账。
OPEN/构造所选2720/2880B不变；control336B、wrapper0B tail、共用worker48B均非完整峰值。

用**同一份当前源码**关闭新开关重建off-node1/node2-r1，signed分别逐字节等于
build-stop-clock-node1-r2/node2-r1的a4e269ea已测基线。清单530/530、465/465，C/H各255匹配。
因此原基线镜像可作为OFF比较，不能把“重建相同”说成ON已上板。
原始比对before-source-off-equivalence-20261106-r1.json。此处为软件里程碑当时记录；
随后ON/OFF硬件结果见下节，不覆盖原始失败。
M0～M5、安全/普通SLE/恢复/长测、物理校准及真正业务初选/更新保持未完成。

## 52384ddb：两角色、重复与返回OFF对照

2026-11-06。固件/工具均为52384ddb的冻结版本；OFF使用上节已证明逐字节等价的
a4e269ea镜像。各次烧录metadata的flash/reset均0、signed哈希与清单相符。仅复位/应用区
烧录，不改无线参数、r1、2ms、缓存、PCM、credit或优先级。未操作音频外设/逻辑分析仪。

| 顺序、策略及映射 | 正式有效RX G/T | 有效数字消费 G/T | Host派发迟到 G/T | 原生RX错误 G/T | 补零 G/T |
|---|---:|---:|---:|---:|---:|
| OFF G301/T305，stop-clock r1 | 291/297 | 286/293 | 1/1 | 8/2 | 8/3 |
| OFF G305/T301，stop-clock r1 | 298/299 | 293/295 | 1/0 | 0/1 | 1/1 |
| ON G305/T301 r1 | 299/299 | 294/295 | 0/0 | 1/1 | 1/1 |
| ON G301/T305 r1 | 300/300 | 295/296 | 0/0 | 0/0 | 0/0 |
| ON G301/T305 r2，仅复位重复 | 299/300 | 294/296 | 0/0 | 1/0 | 1/0 |
| 返回OFF G301/T305 r1 | 297/300 | 292/296 | 2/0 | 0/0 | 2/0 |

前三个ON目录分别为`control-before-source-g305-20261106-r1`、
`control-before-source-g301-20261106-r{1,2}`；返回目录为
`control-before-source-return-off-g301-20261106-r1`。前两OFF原记录及冻结索引详
stop-admission-fence.md。每轮均保留原control-result **FAIL/exit1**、G层原账不一致和
TX_UNCONFIRMED，不因新观测通过改写整体判据。内容错、重复、乱序、公开溢出、ISR应用回调
在这些短测中均0；补零不是有效接收。返回OFF首次CLI误传带路径name，在设备访问前拒绝，
driver.log原样保留；改用合法新目录名的实际采集为driver-r2.log，不能把前者算实验。

当前证据支持继续保留该**默认关闭**候选：两种映射及G301重复未出现原2ms判定的Host迟派发，
返回OFF同映射又出现2次。它不是随机化/长期/相同RF条件的因果证明，不能据此认定原生错误、
所有排队或同步已解决。返回OFF两次失败均发生在实际公开STOP之前：group147/246，
观察分别target+2040/+2055us，即超本地cutoff40/55us；不能删除为停止尾部。
其timer迟到588/1836us，第一轮fire→enqueue1080us，第二轮该段未被精确包围，保留UNKNOWN。

ON新增入口的实际runs依G/T为47/30、58/40、49/30；每轮entry+before+after的调用账与
priority总账精确相符，busy/errors为0。runs不是有效SDU数。运行分支包围最大2396us含
抢占/IRQ/正式回调；不是CPU或未来响应上界。G305轮T301的source job达到3009us、
overrun1，仍反驳旧3ms声明；不能用其余短轮最大值给业务planner授予SERVICE证明。

各轮源配置3000000us；ON实际首末生成跨度G为2990045/2990214/2990049us，T为
3028947/3028799/3028599us；返回OFF为2989794/3018392us。采集45.156/45.199/45.180/
45.172秒仅是观察窗口，不能声称持续45秒PCM。ON各G原生提交300、各T304，返回OFF
G300/T303；三ON共1812、返回OFF603个资源均accepted/programmed/retired/collected对齐。
这不是空口ACK；所列公开池/原生queued/inflight/DONE/RX/TXPD/buffer正常归零、credit2，
无故障退休。停后回调取消与各自正式RX−消费差额保留，不改为有效消费。

ON全帧core消费决策相对软件完成的缓存范围合计60176～61360us，名义60000us并非实际上界；
返回OFF60152～61316us。消费决策早于sink回调完成，不能冒称全帧sink完成时延。
实际端点完整callback最大3181us与源job最大3009us是不同包围。首4 RECEIVE_TIME只能提供
首4回调/验证时刻；**正式应用全部帧的交付偏差分布仍缺**。无外部波形/新增校准，跨端
100ms/30ms均未验证，不直接相减两板TCXO。当前投影还是条件offset模型，known界为0，
business v4维持TIMING_UNKNOWN/execute0，不把短测零Host late转换成可执行AUTO。

阶段Host峰ON最高3620/8192B，返回OFF3812/8192B，overflow0；仅正常短测，非所有
安全/异常/ROM/IRQ边界。静态内存和选定栈路径仍以上节独立软件审计为准。
当前设备已恢复G301/T305 OFF镜像，正常停止释放，未启动新源。

独立汇总`artifacts/ws63-audio/before-source-hardware-summary-20261106-r1.json`只引用正式
phy/layered、runtime-time、periodic-causes、receive-budget和runtime-budget结果；原始UART、
manifest、固件及命令冻结于`before-source-hardware-evidence-20261106-r2/index.json`，
提交后回执记录源码号。复现下列离线命令不会访问设备：

```sh
python3 tools/ws63_audio/phy_evidence.py RUN
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy RUN.phy.json
python3 tools/ws63_audio/service_timing_evidence.py periodic-causes RUN/23121301.uart.bin --parent 1
python3 tools/ws63_audio/service_timing_evidence.py runtime-time RUN/23121301.uart.bin --parent 1 --generation 1
python3 tools/ws63_audio/service_timing_evidence.py receive-budget RUN/23121301.uart.bin --parent 1 --generation 1
```

下一小里程碑补有界的全帧周期判定/正式回调偏差分布及慢回调/旧代次边界，先不改变丢弃策略。
之后推进更长实际源窗口、软件启停/恢复/安全/SLE及正常业务初选/更新，不以重复短探针代替
原M0～M5、stereo5ms/30ms、资源/时钟可靠界及长测验收。
