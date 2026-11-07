# 补零逐帧归因：默认关闭的观测链

2026-11-07，接续426d0a4b。先核对Git、进程及最近证据：设备实验均已结束，未打断
缓存梯度或覆盖原始数据。工作区原.gitignore和20个iso_probe文件不属于本里程碑。
当前M0～M5及低时延/AUTO目标继续ACTIVE，不因新增观测宣称协议或交付率通过。

## 旧20ms结果的边界

重新校验四轮20ms、8份selected UART的SHA，与cache20-hardware-analysis-r1.json
逐一相同。八个方向合计补零30、发送侧过期7、nativeTX减RX入队计数缺口20、Host
准入迟到3，30=7+20+3；另正式回调后STOP取消9。新的独立汇总在
artifacts/ws63-audio/zero-trace-legacy20-audit-20261107-r1.json。
这是计数闭合，不是30个具体消费序号的原因证明；旧日志缺逐次决策/计划/消费时刻，
不能追补不存在的记录。UNKNOWN不叫空口丢包；原FAIL、旧固件和原判据均保留。

## 观测契约

新增默认关闭--pcm-zero-trace，必须同时选择timed restart、receive budget、现有
same-entry RX及cold-control退休报告；各端typed pcm_zero_trace_version=1须一致。
core真实sink_poll确定selected为空时记录，而不是仅在应用发现零字节后倒推：
- 每context32条补零值记录，跨当前两段流共享；generation为实际公开core句柄代次。
- 保存预期16bit SDU序号、绝对计划消费时刻、真实决策前后TCXO区间、实际数字sink
  回调进入/返回、回调是否调用及原始时钟有效性。时间均同板，不相减两板时钟。
- 保存匹配public缓存状态0不存在/1待回调/2已回调/3匹配副本在消费处过期、清理前后
  占用、radio_lost/rebuffering和本次跳过机会数。跳过机会不增造为已记录补零。
- 固定16项滚动元数据history，捕获真实Host取得的native发布区间/取出、原生counter、
  native ISO epoch及RX epoch、原严格push返回、条件目标和Host观察时刻；在补零点
  拷贝匹配项。后续同代次/序号事件可更新该条补零的后到证据。
- 正式应用回调通过原内容/身份校验后才标formal_seen；core按旧序号拒绝后到public
  输入时标late_seen。原生时间不是RF接收，条件target不是精确物理r1。

history按代次/序号及1s局部时间窗关联，不按邻近脉冲配帧；跨16bit回绕的旧时间不
匹配。history覆盖不了的事件仍UNKNOWN，history_overwrites显式输出，不以没有记录
证明没发生。主32槽满时seen/overflow继续累计，独立观察必须失败，协议不阻塞；
时钟坏、饱和、缺行同样不能通过完整性观察。不增加媒体队列、PCM池或credit。
所有新媒体路径hook只复制有界标量；本机实际接入在既有Host任务，未增加ISR输出或
ISR应用逻辑。core getter拒绝正在poll/活动流/未清队列的读取，报告不复制整个大对象
到Host栈。ZERO_SCOPE/ROW/CHAIN/TX仅在现有正常媒体和定时器退休后的任务出口输出。
提前故障不能到该出口时，本轮逐帧覆盖仍失败，不以缺日志当zero0；异常退休输出
及复用父会话仍是后续边界。新观测未使安全/恢复构建组合自动获准。

## 发送侧与后到链

8项TX元数据映射仅跟随公开固定池中已接受的ticket，成功提交后记录实际源index、
scheduled/generated/deadline。正式sent回调安全退还时释放对应元数据；OK和
UNCONFIRMED不写入失败journal。32项失败journal保存真实结果、完成时刻及最后一次
实际window选择：window_valid、counter、stage、native_called、native_accepted分别
记录，不能混为已发送或已收到。原生接受、资源退休、空口结果、正式交付继续分开。

ws63_service_timing在当前真实调用返回时复制其flags/choice，不借用陈旧choice，也
不按源index线性猜目标。过期前从未选择窗口时counter未知，不能将该过期强配给某
一补零。数据不变，无私有头或CRC尾。跨端工具只按已接受完整READY wire/map、正常
两流index及各自CYCLE_NATIVE身份建立候选，不比较两端本地epoch数值或时钟。
缺直接extended counter时，peer低16bit窗口匹配只列候选，明确回绕时代未证明；
即使匹配也不证明独占原因或真实空口传输。

## 独立只读验收

zero_trace_evidence.py复用原timed_restart、child install、owner-v2/R1 review及原
周期/资源账目，要求每代次补零条数与CYCLE_RX一致，记录容量/溢出、时钟原值、
public缓存状态、native/RX代次、counter和源TX结果均可核对。不改control-result。
逐条给出记录、证据、已证局部机制、peer候选、后到处置及未知项：
- exact R1 LATE_PUSH、同代次/epoch/counter/target才确认为预期序号的Host准入拒收；
- 发布早于补零、取出晚于补零可确认该帧在Host队列等待，但不是RF丢包；
- 匹配副本过期、待回调或本地radio fence分别记录；不能推为对端未发送；
- 缺少匹配native证据、完整帧到public副本之间缺证，继续UNKNOWN；
- late_seen只证明原core旧序号拒收入口已执行，formal_seen只证明正式内容校验回调。

STOP取消保留在CYCLE_RX/RX_PUBLIC/完整方向账中，单独报告。发送失败数、描述符错误、
UNKNOWN、准入、迟派发、播放过期和补零不机械相加当无线丢失。不将observer PASS或
计数闭合写成全部因果结案、PCM交付/时延或M0～M5通过。

## 软件验证与开销

640/1440池ASan+UBSan407/407、408/408；真实core补零入口覆盖序号回绕、精确时间、
后到拒收、代次隔离、容量溢出、坏时钟、只读上下文、source ticket/窗口/完成分层。
新增service target在完整观察ABI下复用真实timing/channel guard模型，native/时钟仍
为stub，不能写成硬件同步通过。142项相关Python工具通过，新增8组逐零/源TX正负例。
前r3模型宏装配失败及r1交叉编译misleading-indentation错误日志均保留；r5最终模型
与r2六份SDK逐一匹配308份C/H/CMake输入。

六份SDK及静态栈审计已结束exit0。OFF两端bin/sign/fwpkg与旧500ms RX观测ON候选
逐字节相同；ON保留同PHY/时隙、PCM、2ms门槛、credit和池。新增core journal9200B，
channel只读last-window24B，退休报告静态workspace264B，总组件SRAM增9488B：
165012→174500B，writable164984→174472B。代码/只读不是RAM，ON60 node1/2为
242369/242507B（各增加5603B）；ON20各少10B。不是整机Host/Controller/堆/EM总预算。

入口栈：audio_poll96→128B，rx176→272B，新zero_decision48B、formal/late128B、
TX source80B、TX completion/window48B、getter32B；退休flush128B。选定OPEN2736B
保持，Host仍8192B并保留越界检测；ROM/间接/IRQ及完整峰值未证明，不机械相加入口帧。
ELF实际core→zero decision、late-ingress两调用边通过，不称完整路径/WCET审计。
本轮尚未有ON硬件峰值、观测耗时或无线扰动证明。

软件证据artifacts/ws63-audio/zero-trace-software-evidence-20261107-r1/index.json7148/7148，
包含旧计数复核、失败/成功模型、全部构建/审计、源快照、工具及再现命令。构建名
build-zero-trace-{zero60-off,zero60,zero20}-node{1,2}-20261107-r2。签名SHA-256：

| 配置 | node1 | node2 |
| --- | --- | --- |
| zero60-off | 2c8fe0ca000e753feef669ac1162cfd4d81f8a9446f9c7d291c0326fffd8ce06 | 83b1e4b4fbaa235bdd912840a7eaf4a9633c5fb93f8fd57d0b12b56b995aefa2 |
| zero60 | 427ba1950061f880e1e89715f2251eeec4b0b02017d4244bd1346e74207beea9 | c30cb7b22fb80ccc3b75601a0a8843fe4a48a11a7851bf2b6e7619eb20b538c7 |
| zero20 | c1df1063037fda3b929a2484c55006b03f89673da9e70584ef7c2a8d974b9d5f | 384e4a6a45f3e102604652cdc90151017e79fac4d8a68b6f73f9d7f5b551855d |

下一阶段在设备静止边界做ON60/20交替、重复和物理角色交换；原入口候选仍OFF，
正常OPEN及500ms诊断保持。每轮必须核对正式回调、逐零覆盖、STOP和全层资源后再
继续；失败留存，不能只因计数对上而换成PASS。首段3s是实际源运行目标、60s是观察
窗；不计为持续1h/24h或可靠E2E。没有硬件结果之前，本文件仅记录软件里程碑。

## 硬件前置检查纠正

595c775c首轮两板zero60烧录exit0，尚未打开采集/复位入口即被工具版本校验拒绝。
zero_trace_policy错误只接受cold_control_version=1，当前builder明确发出2，现有
receive_cache及timed_restart解析已支持1/2。修正为精确整数1/2，并继续拒绝bool、
字符串、0/3；不改固件、准入、缓存或credit。这是工具兼容遗漏，不是PCM硬件FAIL。
原zero-trace-hardware-sequence-20261107-r1.json、driver及flash日志保留。续测复用
首轮已安装的相同哈希zero60镜像，采用新采集名，不重复烧录掩盖原失败。

首轮60ms完整采集已结束，正常lifecycle/参数/缓存和资源观察均完整。独立zero工具
原FAIL为CYCLE_RX读取错误层级；真实契约在timing.records，测试stub误放records。
修正读取位置和stub，补错误层级反例；同一UART另存zero-independent-r2.json，原
zero-independent.json和control-result FAIL均保留。19次补零均有完整记录且无溢出，
其中1次有精确Host准入拒收证据；其余18次仍无独占原因证明。两次可匹配对端失败
窗口只作为候选，不当作空口缺失；未改门槛/载荷或固件让结果通过。

测试记录纠正：70d4657d提交说明误写10项通过；cycle-shape-tests-r1实际为9通过、
1项旧overflow测试仍使用错误嵌套而报KeyError。补齐该测试引用后r2为10/10，原
失败日志保留。真实首轮UART重放在r1即通过，不受该stub错误影响；不改写已有提交。

## 两板60/20ms、角色交换硬件结果：覆盖仍FAIL

八轮全部实际结束，两种物理G/T映射各按60→20、20→60交替重复。每端每轮为两段
实际源2.988160～3.039522s（64位TCXO本地实测），60s只是采集窗口。当前为既有
48kHz/LE24/单声道1440B/10ms隔离候选；不是原16kHz基线或目标立体声5ms通过。
phase500、RXentryOFF、无线配置、r1条件投影、本地2ms门槛、PCM池及credit均保持。
SSAP实际配置两个AP只在offset56/126将缓存60改20，原生参数canonical逐轮相同。

| G序号 | 缓存ms | 重复 | 补零决策seen | 保存逐帧记录 | 溢出缺行 |
| --- | --- | --- | --- | --- | --- |
| 23121305 | 60 | 1 | 19 | 19 | 0 |
| 23121305 | 20 | 1 | 34 | 34 | 0 |
| 23121305 | 20 | 2 | 13 | 13 | 0 |
| 23121305 | 60 | 2 | 13 | 13 | 0 |
| 23121301 | 60 | 1 | 17 | 17 | 0 |
| 23121301 | 20 | 1 | 18 | 18 | 0 |
| 23121301 | 20 | 2 | 56 | 42 | 14 |
| 23121301 | 60 | 2 | 50 | 33 | 17 |

合计220次，189条有序号/计划/决策/实际sink入口与返回/缓存/匹配链，31条溢出。
两次溢出均在23121301：20ms重复2的generation2缺14条；60ms重复2的generation2
缺17条。只知道缺口代次及数量，没有其序号和消费时刻，不能补造或逐次结案。
ZERO_SCOPE seen=records+overflow和各代次CYCLE_RX均能对账。6轮配对完整、合计14个端点
逐零覆盖完整，两端scope.invalid/saturated、TXjournal溢出均0；整体覆盖仍FAIL。

189条已保存记录的严格机制分类为18条精确Host准入拒收、106条无匹配native见证、
65条native已入队/取得但public副本不可用而缺完整原R1决策见证。后两类继续UNKNOWN，
不能叫空口丢包。65条保留真实push结果和时间，而不根据计数补全缺失上下文。
旧四槽R1/entry链有5轮覆盖不完整，其FAIL与omitted原值保留，未伪造成通过。
有7条可列对端TX预期窗口失败候选，均不证明独占原因或真实RF发送；两次溢出轮的
配对观察失败，工具没有给75条已保存记录配对候选，明确为UNAVAILABLE而非“无候选”。
未看到formal/late后到事件不证明之后永远未到：history是16槽/1s窗，覆盖和回绕边界
继续按原契约保留。STOP取消不算无线缺失，补零不算有效消费。

一个可复核实例：control-zero-attribution-b60-g305-20261107-r1，23121305、parent1/
generation2/seq381；native ISO epoch1与RX epoch2由CYCLE_NATIVE映射。发布区间
7040022～7040024us，Host取出7044065us；条件交付target7044491us，原R1 LATE_PUSH
决策7044916us、截止7046491us，真实push返回-8。public无匹配副本；计划消费
7101394us，补零决策7101808～7101854us，sink调用7101870～7101978us。这是同板
本地机制链，不是跨端时延；帧未通过正式内容回调，不能据native记录声明有效交付。

### PCM、停止和资源分账

| 四轮合计 | 60ms | 20ms |
| --- | --- | --- |
| 源生成 | 4823 | 4818 |
| 正式内容正确回调 | 4692 | 4664 |
| 原本地交付条件内的正式回调 | 4430 | 4264 |
| 内容正确数字消费 | 4620 | 4652 |
| 补零 | 99 | 121 |
| 正式回调后STOP取消 | 72 | 12 |
| 正式回调后播放过期 | 0 | 0 |
| public TX过期/其他失败 | 7/2 | 20/1 |
| native TX至RX入队UNKNOWN计数缺口 | 33 | 42 |
| Host准入迟到总数 | 55 | 56 |
| Host迟派发但保留交付 | 10 | 40 |
| native错误描述符 | 33 | 42 |

这些层不能机械相加为逐零原因，也不能因为错误描述符数量恰好等于UNKNOWN就配帧。
原始状态位不命名CRC/MIC/flush。正式内容错误、重复交付、公开重排/池溢出均0。
16端点native submitted=returned=collected，free2、queued/inflight/done0；公开池
TX/RX used0、credit2，最终native/关联/队列/TXPD/buffer/owner fault0。TX仍保留
UNCONFIRMED语义，资源退休不是空口成功。8个control-result原始FAIL均保留。

实际Host栈峰值3432～4004/8192B、越界标志0；只是这些路径的有限测量，不是异常/
安全/ROM/IRQ完整上界。已记录补零决策相对计划迟16～3152us，decision_after至sink
入口最大23us、sink回调墙钟最大556us；包含抢占/IRQ，不是纯CPU/WCET或误差保证。
本地完整帧→消费60ms组56.972～64.564ms、20ms组17.823～26.460ms；这不是源生成→
消费端到端时延。没有新增逻辑分析仪测量/两板物理时钟误差界，不判E2E或100/30ms
目标通过。观测自身对Host时序的扰动没有OFF交替对照，本轮不能归因缓存或观测开销。

### 证据、复现与未完成项

artifacts/ws63-audio/zero-trace-hardware-evidence-20261107-r1/：
- summary.json保存所有189条完整链、每端scope/缺失代次、方向账、wire单因素和失败边界；
- per-zero.csv逐条导出序号、计划/决策/sink时刻、匹配缓存、native/Host/formal/late及候选；
- index-terminal.json/verification-terminal.json为681/681终态文件完整性验证，不是实验质量PASS。
每轮control-zero-attribution-b{60,20}-g{305,301}-20261107-r{1,2}/independent-r1
保留selected UART、SHA、failure-review、零/参数/缓存/生命周期独立结果。原raw UART、
reset、flash、构建和所有原FAIL不变；r1预检失败、两次解析修复、失败测试及续测日志
也归档。临时波次编排/分析脚本随artifact冻结，正式组件/配置/观察工具已在Git。

C/H/CMake每份308输入匹配595c775c实现及c336ad5a组件树。构建manifest的base426d0a4b
带工作区修改，不能仅用base标识固件；必须用保留source SHA与签名镜像哈希。四个
ON固件签名哈希见上表，未重建或改动其媒体策略。工具修复bb359592、70d4657d及
测试描述纠正c336ad5a；最新相关配置/零/参数/缓存/启停Python集成118/118通过。

复现一轮（变量均指上述已冻结路径，烧录/复位仅在已授权两设备安全边界执行）：
```sh
python3 tools/ws63_audio/build_audio.py --help
# configs/README.md给出pcm-secure1440-timed.json zero60/zero20构建入口。
# 用serial_flash.py分别安装相应node1/node2镜像，保留metadata和SHA后运行：
python3 tools/ws63_audio/control_campaign.py UNIQUE_NAME --node1-build G_BUILD --node2-build T_BUILD --client-serial G_SERIAL --seconds 60 --full-window
python3 tools/ws63_audio/zero_trace_evidence.py G_SELECTED T_SELECTED --g-build G_BUILD --t-build T_BUILD > NEW_ZERO_REPORT.json
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/zero-trace-hardware-evidence-20261107-r1/index-terminal.json
```
SELECTED为按campaign.reset_offsets选出的单boot PCM UART，不直接拼接重启前后数据。
无需重新烧录即可重放已保存UART；溢出轮zero工具应exit1，不能为了使命令成功改判据。

本轮确认固定容量溢出确实不阻塞媒体并明确失败，但没有完成全部220次的逐帧覆盖或
全因果归因。31缺行、171条已保存UNKNOWN、7条仅候选和75条候选不可用分别保留；候选字段
与机制分类交叉，不能相加。
后续若要完整覆盖，须单独预算元数据容量、索引/复制开销及非阻塞出口，并重新对照；
不能增加PCM池、credit/播放缓存或放宽门槛掩盖。此观测支线不成为协议主线长期前置。
持续PCM、安全/软件恢复/普通SLE完整回归、正常AUTO更新及M0～M5长测、校准时延
仍未完成，goal保持ACTIVE，不以本次记录或计数闭合关闭。

封存纠正：r1初次索引把仍写入的自身zero-trace-hardware-freeze-r1.log按空日志哈希收录。
producer结束后复核为676/677，仅此日志变化，UART/固件/结果未变。旧index、verification、
最终日志及失败复核均保留；待producer退出后生成index-terminal.json，只修正该日志
哈希并加入原索引/校验/失败记录/说明，终态681/681通过。新终态索引不覆盖原失败，
也不将哈希通过解释为硬件质量或逐帧覆盖通过。复现应使用上面的终态索引。
