# IOB 参数交互与更新准备

2026-11-05，接续`d7b35e696a0c9e63a3df3403a6063a73e56e0167`。当前 goal ACTIVE。
此阶段补齐正常更新前必要的字段语义和候选时间准备；**尚未实现标签事务、原生安装或AUTO切换**。
原有正式PCM、时隙预算、RX错误、迟到、原FAIL和M0～M5边界保持。

## 标准与当前入口复核

本机标准：`/home/sanchuanhehe/Documents/opensparklink/sparklink-standards/10_接入层/T-XS-10002-2025_V2.2.0_星闪无线通信系统-接入层-同步低功耗空口SLE技术要求和测试方法.pdf`。
复用已提取文本并实际渲染、查看PDF第148/149页（印刷142/143页）图91～94，及
第187/188/190/191页（印刷181/182/184/185页）完整REQ/RSP表。输入SHA、摘录、PNG、
渲染命令与解释留在`artifacts/ws63-audio/iob-update-standard-20261105-r1/`，未把整份标准复制入Git。

| 内容 | 直接标准证据 | 本机当前边界 |
|---|---|---|
| G发送参数请求、T响应，多个标签分别交互 | §7.2.19.2图92 | native LLCP已承载0x23/24原始字段；service尚无完整标签所有者 |
| G更新IND，或T请求后G更新IND，双方在生效点更新 | §7.2.19.3图93/94 | 不等于收到报文、控制TX ACK或SDU回调即可报告更新完成 |
| REQ/RSP数值约定不同 | §7.3.2.38/.39 | 此阶段新增显式actual-count接口，原raw接口保持ABI |
| receiver_order相对于该消息的接收者 | §7.3.2.38/.39字段描述；REQ G→T、RSP T→G | RSP的接收者是G，与ESTABLISH G→T不同，不能直接比较相同比特作为相同物理方向 |
| UPDATE_IND参考旧参数最后一组起点，再加当前时隙单位的offset才生效 | §7.3.2.41 | 旧slot4=125us的准备层已实现；其它时隙不猜单位 |

原生`lm_gle_iob_get_sta_tbl`当前扩展仍仅74/77/78的终止/停止状态；
`ws63_service_channel_event`只处理现有ESTABLISH及其ACK/拒绝退休，不存在正常标签更新完成分支。
`evt_task_gle_iob_update_sed`是实际SED更新钩子，名称存在不能证明它实现了协议的标签切换。
后续需源码补齐所有者事务和原生约定边界，不将ACB参数更新、wire codec或直接改env当成功。

## 字段归一化

新增`core/audio_iob_wire.[ch]::audio_iob_parameters_decode/encode`，只处理0x23/24：

| 字段 | ESTABLISH 0x22 | REQ 0x23 | RSP 0x24 |
|---|---|---|---|
| max_time | 直接1～511 | 直接1～511 | raw+1，实际1～512 |
| new_packets | 直接1～15 | 直接1～15 | raw+1，实际1～16 |
| flush | 直接1～255 | raw+1，实际1～256 | raw+1，实际1～256 |

旧`audio_iob_wire_decode/encode`仍返回/接收原始字段，不静默改变现有LLCP或ESTABLISH。
新接口保留实际512/16/256，不以9/4/8位截断。`receiver_order`仍是该原消息的相对字段；
归一化计数不是改变接收者、证明配置可执行或扩充能力声明。精确长度、保留位、枚举、
字节别名及失败输出不变的契约均保留。两个接口层不能重复加/减1。

## 更新时间准备

新增`core/audio_iob_update.[ch]::audio_iob_update_prepare`：

1. 显式接收当前ESTABLISH、该**调度代次**的旧组扩展ordinal、参数来源opcode、归一化参数及UPDATE_IND。
   标签set/group/tag必须一致；REQ的接收者为T，RSP的接收者为G，后者翻转receiver_order后
   与ESTABLISH的T接收者语义对齐。逻辑lane ID和物理先后次序保持，不能隐式重接应用方向。
2. 用`(old_origin + expanded_ordinal * old_group_ticks) mod 2^30`验证旧组参考点，显式检查64位乘加溢出。
   2^30不能整除常用80槽，不能先截断距离再整除推导组序号。来源ordinal必须由真实所有者提供，
   函数不会从一个wire时间戳猜出它；错调度代次或错ordinal不是可继续执行的输入。
3. 生效点为`last_old_tick + update_offset`模2^30，单位来自旧slot4，不把last_old_tick本身当新anchor。
   检查旧名义双向跨度及NSE尾部不越新名义起点；不强制offset等于旧或新group周期。
   RX提前、父窗口、就绪/期限、旧资源持有和实际协议状态仍须单独完整验证，此检查不是总预约证明。
4. 生成规范ESTABLISH形状的**离线预算输入**。归一化RSP中合法但IND不能表示的512/16/256返回
   UNSUPPORTED，不能截断。该结构不能被当作一次新的建链指示发送以替代0x26；不会创建链路、
   重置PDU计数/nonce、改变时间映射或强制回收旧资源。
5. 输出仅在全部准备检查后发布。调用者仍须通过共享PHY/slots/parent/service/leases、真实peer接受、
   最新时钟、安装边界及实际回读，才有资格报告更新生效。函数没有时钟读取、堆、设备、回调或PROOF_ALL。

slot4、固定lane身份/物理顺序及名义旧预约不跨新起点是本阶段受限准备模型的政策，不冒充标准全部合法模式。
该模块尚无生产调用者，也没有新的成功控制接口；未知能力继续保持未完成。

## 验证与原始边界

- 默认`host-iob-update-preparation-20261105-r2`224/224，大池对应225/225，ASan+UBSan通过。
  新用例覆盖REQ/RSP raw/actual差异、实际512/16/256、空/短报文、字节别名、失败不发布、
  REQ/RSP物理方向等价、错误方向、旧组错位、标签/身份不符、旧预约相交、30bit回绕、
  超过完整时钟一圈的扩展组、64位溢出、生成候选后仍由原完整plan/新鲜度门槛拒绝。
- r1初版主机模型也通过，但源码复核发现尚未区分REQ/RSP接收者；r2显式加入opcode及
  方向转换/反例，并按opcode校验实际计数范围。原r1源码、测试和SDK全部保留，不将
  其通过记录扩大为方向语义完整。纠正记录`iob-update-preparation-design-correction-20261105-r1.json`。
- 两端r2 SDK串行构建、各248份C/H快照一致；最终清单和哈希见本阶段build-check。
  node1/2清单482/482及456/456匹配，signed SHA256仍分别为
  `cc58ad3e90d12a8b6adf9f2d7bc285f1023c785225a8798ddd2f76c0be6d7a2d`、
  `193d95e67ff9b45713a3bb3c1778b7afe6314130e23a3fc9bf4db9f9fe365e88`。
  新增三个函数在当前最终ELF均被GC，签名镜像与此前no-switch候选逐字节一致。
  **未将旧硬件结果归给此新准备层，也未再次烧录相同镜像。**当前设备仍为G305/T301，正常静止。
- node1编译器`.su`单函数静态帧：parameters_decode192B、parameters_encode224B、update_prepare304B；
  node2增量构建未保留这三个函数的新`.su`，明确为缺失而非0。不是完整调用链/ROM/IRQ/上下文峰值。
  追加记录会明确区分有编译记录与无新记录，不能把增量SDK缺少`.su`解释为零帧。
- 构建中的`driver-command.json`与manifest.driver_command实际一致；旧command继续表示SDK子命令。
  本阶段仅构建/主机/静态标准复核，无新硬件、时延、恢复、安全、普通SLE或长测验收。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
```

两端SDK用本阶段`build-iob-update-preparation-node{1,2}-20261105-r2/driver-command.json`的
实际argv，更换NEW_NAME后**串行**重现。现有build/test/verify工具依赖Python3、Clang/CMake、
既有SDK/交叉工具链，输出artifacts，无设备操作；仅serial_flash/control_campaign会烧录/复位。
源码、标准证据、原r1、r2完整模型日志/构建/固件/命令及校验留在
`artifacts/ws63-audio/iob-update-preparation-evidence-20261105-r1/`。

## 后续真实事务出口

继续在单一Host所有者上补齐：按父连接/调度代次隔离的标签记录；一条在途参数交互与
TX资源退休；真实T响应及内容校验；旧/新已接受配置区分；0x25/26发送、对端拒绝、
超时/取消、约定生效及实际readback；错过instant或原生失败后的安全清理/重新协商。
只有确认旧在途资源和回调静止，才允许发布新代次；不能把本准备输出直接复制到活动env。
原生边界必须保证计数/安全身份连续及新旧事件不混用。真实业务AUTO、5ms双声道/30ms、
跨组多SDU、可靠资源/响应界和M0～M5仍未完成；现有PCM迟到和native RX错误另线继续处理。

## 2026-11-05 参数标签交互的软件里程碑

前序056d257ed。新增 `audio_iob_labels`，在同一个Host所有者中管理父代次、ISO epoch、
绝对期限、16个不可变标签和一条在途REQ/RSP。G必须同时取得匹配的真实RSP及自身REQ的
TX_ACK；T必须等自身RSP的TX_ACK。ACK、传输资源静止和参数接受分别处理；响应或发送
接受本身不能发布成功。取消/超时已发布事务后保留所有权并要求关闭父连接，等待原生
LLCP真正静止；清配置、清parent标志、迟到响应或任意未知结果均不能替代安全退休。
每次发布前后重新核查当前父窗口、同步、安全、完整原生plan及原始2秒期限。
验证使用每会话拥有的工作区，没有无保护static或新的PCM队列。

`--iob-parameters`是默认关闭、必须搭配`--service-channel`的隔离候选。
它在正常OPEN就绪后、OPEN完成前交换当前已接受配置的参数标签；线上仍是0x23/0x24，
REQ/RSP分别按接收者语义归一化。一个tag不能换内容；目前同父最多定义16个tag，
START/STOP不会额外占tag。包观测最多8条/父，仅控制报文，非逐PCM打印。
可验证候选几何不再只比较固定模板，但仍需实际native支持、相同PCM合同和lane身份。
静态完整plan预检不是资源租约或未来生效时间保证。

**这不是0x25/0x26安装、业务AUTO或运行切换。**它不改A/R、时钟、无线参数、nonce、
credit、60ms缓存或2ms交付门槛。参数接受不等于ISO更新，更不等于正式PCM交付。
当前候选未烧录，两板仍运行此前observer-off镜像且正常静止。

- 主机默认r5 226/226、大池227/227 ASan+UBSan通过；包含真实服务源码的OPEN门控、
  两角色REQ/RSP、响应/ACK顺序、拒绝、取消、原始期限、迟到旧事件和静止前禁止解绑模型。
  r2缺osal_printk桩、r3把REQ覆盖成EST的fixture错误均保留；r4/r5修正测试后通过。
- 工具61项通过。两SDK串行构建，清单524/524及460/460匹配；ELF实际保留标签管理、
  参数验证和原生LLCP静止入口。signed SHA256：node1
  `33cb06f22824a7a626d92e8ee39b6720d04eaaed21c84d95c5c4f64856218cd2`，node2
  `11c6671910aaf3337d249687b7d79b31fca29d393e617c524e1dfe71d9c861fd`。
- 所选OPEN/构造静态预约2736/2912B，新增参数验证帧112B、gate80B、LLCP静止32B；
  回调间接边、ROM、上下文和IRQ未知，非峰值上界。组件SRAM输入144967B、其中RW144939B，
  非SRAM代码/RO分别185673/185809B；不是整机RAM或完整厂商栈占用。
- 原始源码/日志/构建命令/ELF/map/固件/静态报告见
  `artifacts/ws63-audio/iob-labels-evidence-20261105-r1/`；实际重现argv在两个
  `build-iob-labels-node{1,2}-20261105-r1/driver-command.json`，串行执行并换新输出名。
  主机命令仍为 `test_host.py NEW --sanitize`，大池加 `--pool-1440`。

此里程碑只有软件/构建/静态证据，没有新的硬件、交付率、时延、安全、恢复或SLE结论。
在其安全提交边界接续“周期交付、Host调度与播放预算”首个时间合同/原因分类里程碑，
保留现有丢弃策略；随后再独立处理播放时间轴、实测调度优化及planner正常更新。

## 2026-11-07 复用当前PCM基线准备标签候选，并保留运行期反例

源码内容fa351dcf，core-scan交替实验继续运行，未修改其镜像、工具或设备操作序列。
两个`build-labels-current-node{1,2}-20261107-r1`在PC上串行构建完成，只在对应
core-scan OFF r2的完整参数后增加`--iob-parameters`；CORE_SCAN仍0，其他格式/无线/
安全/时间/观测设置相同。此处没有新烧录、标签空口成功或ISO更新结论。

- node1 signed SHA256：028c31e63fa06d61de3693d5df546e5a1982d4f088ae0c20bfd9c8f50f9ee28e。
- node2 signed SHA256：81d24c6c49f124209685641db71938812746e93f4f507bd60b62537fe83123f4。
- 组件SRAM输入162372B/RW162344B，较当前OFF增加2120B，map对象差额全部归入
  audio_service_session，包含标签状态及preview工作区；无新PCM池/任务。代码/RO为
  230260/230398B，较各自OFF增加3831B。不是全机内存、动态峰值或Controller EM。
- 所选OPEN2752B，labels request112/event128/poll96B等单函数预约分别记录；不机械
  相加为峰值。后端间接、厂商分发、ROM/IRQ仍未知，需后续实际8KiB栈阶段水位。
- 两SDK296份C/H/CMake与fa351dcf、当前355/356模型快照相同，复用其中已有
  iob_label_control_ownership/service_open_parameter_exchange模型；未重新运行同一模型，
  也不将其解释为本机安全/无线通过。实际最小事务还须核对两端52B REQ/RSP、actual
  计数和receiver_order、各自真实TX_ACK/quiet后accepted，以及OPEN完成的先后关系。

已将公共构建参数与baseline/core_scan/labels三个独立选择保存到Git内
`tools/ws63_audio/configs/pcm-secure1440-timed.json`及同目录README。与六个真实SDK
构建argv逐项相等；这些构建早于该配置文件，不能声称当时已从文件读取。配置仅用于
重现隔离候选，不声明1440B/10ms或任意组合为正式支持，不替代原320B/10ms、640B/20ms。

### 实际查到的运行期所有者缺口

源码`ws63_service_channel_event()`会把0x23/24送入唯一labels owner；但正常
`audio_iob_labels_poll()`只在OPEN的`parameter_gate()`和retire中被调用。OPEN成功后
的ready/START/STOP路径没有独立的参数过程推进，而收到新REQ仍可能令parameters.active1。
此外入口提供的deadline来自共享work.deadline_us，而非新运行期过程自己的期限：
旧期限过期会使新过程错误失败，旧期限尚在时则可能接受后长期不响应。

`labels-runtime-red-20261107-r1`使用当前真实service源码、既有native stubs、ASan+UBSan：
先跑全部旧parameter模型并完成T角色正常OPEN/REQ/RSP/ACK；再在同一有效期限内送入
完全相同tag/内容的REQ。事件返回OK且owner active1，正常poll仍ready/OK，却没有新RSP。
要求“已接受的peer过程有响应和所有者推进”的反例按预期CTest exit8失败。它是主机
服务集成反例，不是已发生的无线故障，也不是原core labels模块不支持重复（其自身
exchange模型能完成重复重放）。原测试、源快照及失败输出均保存，未放宽判据。

所以本次准备的镜像只用于已有OPEN内最小标签事务，不代表运行期参数面完整。后续
修复需要真正独立的有界参数过程、原始绝对期限、结果/ACK/quiet分离及代次隔离，
正常work推进已接受的运行期请求；STOP/关闭先禁止新过程并取消，已发布资源仍等安全
退休。不能仅拒绝所有运行期请求便宣称协议面完成，也不能把poll返回OK当标签完成。
修复后加入正式集成反例及连续PCM期间标签交互，再接0x25/26与生效边界。

### 原生更新不能由函数名推断

复用既有ABI提取并核对当前libbgtp.a SHA256仍为
017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f；当前ar对象逐字节等于
abi-secure-rx-layout-20261103-r1/evt_task_gle_iob.c.obj，对象SHA256为
4413bd86cd9c39787c6ba05368730e9093ae1fbb49d9307f616e7ea28f9fef6a。
该对象中update_sed由init_sed+0xc8调用，正文写默认SED字段/清部分字段并调用config_map；
此前PHY/map wrappers已另有审计。这没有证明运行中完整的参数、时间轴、nonce/计数及
在途资源原子切换ABI，不能直接在收到0x26时调用初始化路径代替真实更新。

构建、命令、source/ELF/map/固件、当前库对象匹配、运行期反例及参数配方核对将冻结于
labels-current-evidence-20261107-r1，提交收据关联本说明/配置版本。硬件core-scan实验
仍按原ON/OFF/ON顺序完成；未将新标签候选混入对照。完整goal和M0～M5继续ACTIVE。

## 2026-11-07 运行期标签事务接续：独立期限、推进及结果所有者

接续622a0d80，开始前确认六轮实验均终止，未打断构建/设备；原21项无关改动保留。
上述runtime RED及旧OPEN-only镜像不删除。本阶段修复真实service集成，不重建
时隙计算器，也不改变r1、条件2ms、60ms缓存、播放时间轴、PCM或无线参数。

| 过程 | 接受/推进及期限 | 终态和所有权 |
|---|---|---|
| OPEN标签门控 | 原work的绝对2s期限；`parameter_gate`调用同一progress | 匹配响应、ACK、native quiet及最终预检后才完成OPEN |
| G运行期定义 | `ws63_service_channel_parameters_request`校验parent generation/current ISO epoch；接受时固定now+2s，正常ready poll在PCM处理后推进 | take按parent+procedure sequence取一次有值结果；单个未读本地回执阻止新本地请求，不增加队列 |
| T运行期REQ/相同标签重放 | event接受时固定新now+2s；active重复不延长；正常ready poll驱动真实RSP | core take由service自动消费，不依赖应用读结果；不能以poll OK代替响应、ACK及quiet |
| STOP/RELEASE/abort/父断开 | 先禁止新事务；取消已接受过程；原始deadline不被新媒体work覆盖 | 未发布可安全取消；已发布保留引用直到native quiet，按既有保守策略要求父清理。STOP此时可能失败，不能先报告成功 |

`parameter_send/validate`均改用当前labels owner的绝对期限；不再用最近的媒体work期限。
验证仍复核同步、安全、父连接、完整plan和时间，没有移除建链前必要检查。G提交接口
只接受请求，不直接发送、不在调用者栈里建plan；同一Host任务、busy防重入、无堆/新任务/
新PCM池。回执含generation、ISO epoch、procedure sequence、tag、result及本过程accepted；
accepted同时要求result OK，历史标签仍valid不能把本轮取消说成成功。回执无native指针，
需保留时复制，解绑前调用者应先取走所需结果。失败/拒绝的逐类原因仍沿用audio_result。

未发布失败或安全拒绝不必破坏健康PCM。发布后的超时/取消/未知状态保持fail-closed，
不能靠清配置归还仍借用的控制资源。迟到ACK/RSP不创建新过程；新父代次不能消费旧结果。
REQ/RSP和实际计数/方向线上编码v1不变；新增manifest
`iob_parameter_runtime_owner_version=1`，缺字段的旧镜像为0，混合配对在捕获前拒绝。
`IOB_PARAMETERS_SCOPE version=2`增加origin（1 OPEN、2本地G、3对端T）并将终态和包
输出分别限制为每父8条，其他过程由固定统计计数；这不是逐帧日志或完整分布。
拒绝通知也允许无参数载荷，保留reason-only/UNKNOWN入口；它仍不是成功完成。

主机模型`host-labels-runtime-20261107-r2`360/360、大池对应361/361，ASan+UBSan通过。
新增五组真实service/native-boundary模型：OPEN内期限及旧反例；期限过后T重放/自动排空；
G异步请求/单回执/错代次/错sequence/重入；无credit至恰好期限和已发布超时；正式分向START
后的未发布/已发布STOP；T拒绝与无载荷G拒绝。验证响应、ACK和quiet分别不足以伪造终态，
仅安全退休后可解绑，ISO epoch/wire未被标签接受改写。未宣称模型有无线、加密或真实时间。
工具78项通过，包含旧profile兼容、新旧runtime revision混用及非整数类型拒绝。

首轮r1保留：357/360，三个新夹具失败（独立T使用了前序G残留报文，及不合法的双端点
START）。只修正夹具为独立合法提案和正式分向START，旧断言/失败输出保留，不放宽
协议质量判据。最初fa版本的runtime RED仍保留，不用这次夹具问题掩盖原集成缺陷。

两端SDK和选定静态调用/栈/内存证据在本阶段独立记录；现阶段没有新标签烧录或硬件
成功。私有G request/take目前是后续正常更新管理者的接入边界，尚未接AUTO策略调用。
0x25/0x26、约定生效、在途媒体/nonce/时间轴过渡及安装readback仍未完成，不能因
标签运行期主机模型通过就宣称正常更新、AUTO或M0～M5通过。

### 本阶段构建及独立完整性记录

`build-labels-runtime-node{1,2}-20261107-r1`两SDK串行完成；逐端296份C/H/CMake与
两个r2模型快照及当前源码相同。签名应用SHA256：

- node1：9a99cda4cc1fde50f1205d31ee66fa25c4ab0a191f046f44a305d94a0392225f。
- node2：489467c33e389bb0395226b3997cbe8fe687cbb926361101c6c58793d5b4273d。

两端组件SRAM输入162388B/RW162360B，较旧OPEN-only标签候选各+16B，非全机RAM或
动态/Controller EM；代码/RO230778/230916B，各+518B。共享Host栈仍8KiB；所选OPEN
路径预约仍2752B，入口机械相加2784B不能覆盖尾调用归还，也不是完整峰值。
本阶段progress80B/gate32B/validate112B/send32B/event64B为各单函数入口预约。
七条实际ELF边分别确认正常work、retire、gate→progress，progress→labels poll/take，
send/quiet→native send/quiescent；间接backend、ROM、IRQ和上下文边界未覆盖为上界。

私有G request/take因尚无正式planner调用者，当前最终ELF被GC；不能用源接口存在或
主机测试当作当前镜像会自动发起运行期交互。正常ready的被动T推进和OPEN门控实际保留。
下一步先用当前最小0x23/24控制交互核对两端线上字段、ACK及资源静止，再以独立隔离
配置接入运行期G请求及结果消费，随后才是0x25/26安装、业务AUTO与时间轴过渡。

源码、r1失败、r2模型、工具日志、两SDK的命令/ELF/map/固件及静态报告冻结于
`artifacts/ws63-audio/labels-runtime-evidence-20261107-r1/`，2170/2170清单匹配。
此数字仅表明索引内文件完整性，不是硬件或完整验收。复现仍使用现有工具：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_profile test_control
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/labels-runtime-evidence-20261107-r1/index.json
```

SDK依照Git内configs/README，选择labels并为两个节点换新输出名，串行构建；实际argv
在每个driver-command.json。以上只操作本机构建/证据，不烧录或复位。

### 证据索引冻结方式纠正

软件提交bbe85b0d时r1确为2170/2170；但其临时freeze脚本把117个工具输入指向
工作区，未全部复制为不可变快照。后续增加只读报文工具的README后，原r1重验变为
2169/2170，唯一差异README；`post-readme-integrity.json`保留，不删除或重写原索引。
已从bbe85b0d的精确Git blob恢复这117个当时工具，逐个比对原SHA再复制到
`labels-runtime-evidence-20261107-r2/software-commit-tools/`。其他固件/模型/日志未改，
r2为2176/2176，新增项记录原索引、收据、差异与纠正脚本。后续引用r2完整性入口；
这只是冻结方式纠正，不是重做实验或把原失败改绿。硬件索引同样保存工具副本。

## 2026-11-07 bbe85b0d 最小OPEN标签交互：两板交换角色

确认无构建/实验后，沿用已授权应用分区烧录和nRESET，分别执行G305/T301、G301/T305。
使用上述两端原候选镜像，`--iob-parameters`开启、core-scan OFF、START hold OFF；
48kHz LE24 mono、1440B/10ms、双向加密PSK4M/MCS10、A8ms/R6ms/FT1、B60ms及条件2ms
不变。`control-labels-open-g{305,301}-20261107-r1`各完整采集约60s，但每端只有两段
名义3s源；八个first-to-last实际源跨度2.989897～3.039383s，不能写成持续60s PCM。

两个映射各一条真实OPEN参数事务：G TX的52B REQ与T RX逐字节相同，T TX的52B RSP
与G RX逐字节相同。独立工具复用原标准字段reader，在本地解码副本插入零instant并
用slot4替换tag位置，保留/检查原tag和保留位；不修改线上数据。REQ/RSP实际计数和
接收者方向归一化一致：tag0、first/second max_time14/13，new_packets1/1、flush1/1；
A8000us/R6000us、SDU1440B及周期10000us等字段亦相同。双方scope2记录各自真实
TX_ACK计数1后accepted1、parent_close0；静止门控来自已审计owner路径，这不是外部
空口ACK/quiet抓包。这里只验证OPEN内事务，未发生运行期G请求或参数安装切换。

| 物理G（另一板T） | 产生 | 正式有效回调 | 数字消费 | 超条件2ms | 补零 | 原生错误描述符 |
|---|---:|---:|---:|---:|---:|---:|
| 23121305 | 1207 | 1185 | 1166 | 40 | 14 | 14 |
| 23121301 | 1210 | 1199 | 1180 | 15 | 3 | 3 |

合计2417产生，2384正式交付（3,432,960B），2346实际消费（3,378,240B）；
正式2384=2346消费+38公开STOP取消，无公开到消费后过期。按本地条件2ms前交付2329，
55超差仍保留；坏内容/重复交付报告0，完整独立payload只留既有首4样本，非全量外部
PCM捕获。17补零不计成功。总正式/产生及按本地门槛交付均不足99.9%，不能完成验收。
2400原生入队=12 Host STOP门控+4装配器STOP取消+2384正式；队前17为UNKNOWN。
17错误描述符单独统计，数目相同不构成逐SDU空口因果证据。不得称所有缺失由RF导致。

四端TX提交/装载/退休/收集均对账，合计2417、全UNCONFIRMED，free2、queued/inflight/
done0；四端正常RELEASE，原生/TX/RX/association/TXPD/buffer均归零，TERM发送/ACK和
对端接收分别保留。Host阶段水位各3448/8192B、overflow0，非异常/安全/ROM/IRQ全界。
本机软件完整前沿至消费返回58.418～63.626ms、消费目标迟到最大3033us；不是源生成
到消费的物理端到端时延。没有新LA/GPIO测量、跨端钟校准、I²S/真实音频、异常恢复、
错误密钥、完整普通SLE、1000次循环或长测。设备最终G301/T305，正常退休后静止。

原`control-result.json`两轮均FAIL。直接false项是`aggregate_format_coverage`（实验
格式并未代表完整格式覆盖）；独立上述交付/时限缺口另列，不把两种失败原因混写，
也不移除原总门槛。新的parameter工具仅出独立观察，不能修改总报告或算PCM成功。

正式只读工具`tools/ws63_audio/parameter_evidence.py`与测试入Git，82项相关工具测试
通过；覆盖缺包、错字节/计数/方向、保留位、512/16/256实际边界、错scope/序号、
ACK计数缺失、ISR/未知版本和本观察器不支持的运行期origin。没有放宽原分析器。
原始固件/烧录元数据、完整UART、所选boot、独立对账/字段结果及重现驱动保存在
`labels-open-hardware-evidence-20261107-r1`，247/247完整性匹配。软件来源bbe85b0d，
固件SHA见上文；新的工具说明/硬件结论另以本地小里程碑提交，不混入原无关文件。

```sh
python3 tools/ws63_audio/parameter_evidence.py \
  artifacts/ws63-audio/control-labels-open-g301-20261107-r1/independent-r1/23121301.selected.uart.bin \
  artifacts/ws63-audio/control-labels-open-g301-20261107-r1/independent-r1/23121305.selected.uart.bin
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/labels-runtime-evidence-20261107-r2/index.json
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/labels-open-hardware-evidence-20261107-r1/index.json
```

以上均只读，无设备动作。重现硬件的原argv位于hardware sequence及各metadata；
serial_flash会烧录应用并nRESET，control_campaign会nRESET/捕获，须在下一安全边界执行。
下一直接接入有界运行期G请求/回执消费，继续正常0x25/26和新旧时间轴/资源/安全计数
生效边界；可靠Host/时钟预算和业务planner、协议交付/消费质量、M0～M5保持未完成。

## 2026-11-07 接入隔离的运行期G请求与真实回执消费

接续58b1239b，开始前核对原21项无关改动及全局进程，构建/烧录/捕获均静止。
新增默认OFF的`--iob-runtime-exercise`，同时要求`--iob-parameters --pcm-session`；
Git内配置variant为runtime_labels。新`app/audio_parameter_exercise.[ch]`与正式服务
所有者分离，在同一Host的真实`audio_service_session_channel_poll`之后执行，不建立
第二套LLCP、任务或PCM池。它是两段有限源的正常协议实验入口，尚非业务AUTO调用者。

G在当前流实际transmitting/receiving、源/宿stream generation一致，且已至少4次原生
TX安全返回和4次周期RX交付后记绝对基准，延后500ms。此为诊断收集相位，非协议
交付容差/延迟保证；周期RX计数也不能替代正式应用验收。每流申请一次新不可变tag，
最多2次/父；只复制当前已接受几何，不改变A/R/FT/G、PCM、r1/2ms/B60ms或nonce。
等待请求准入最多1s，BUSY不重置原绝对基准；接受后的独立原2s期限继续由labels owner
管理。`requested_us`直接取实际request begin的本地时刻，不用外围poll时刻代替。

G实际调用正式private request/take，回执只在匹配响应、ACK、最终预检及native quiet
后可取。pending期间即使STOP/父断开/故障也继续正常channel_poll与take，不主动归还
借用资源；取消记录accepted0。T不发测试请求，只推进正式被动服务。全部结果由
父拥有的固定两条值记录保留，仅媒体/控制资源实际退休后输出一次EXERCISE/RUNTIME，
不逐帧打印、不在ISR运行应用逻辑。新typed exercise version1配对，不与旧0混用。

真实service/native边界主机模型：r2默认363/363、1440B池364/364 ASan+UBSan通过。
新增exercise三组覆盖两流新tag/一个第三流不再请求，响应等待期间真实模型提交/返回
与周期回调继续，STOP已发布控制保持pending至quiet，报告不可早于退休，时钟/IRQ、
准入BUSY及原1s资格期限。模型使用既有原生边界桩及非定时周期RX，不代表真实无线、
同步算法或完整session hook硬件效果。r1模型363通过，r2进一步将开始观测取自实际
事务时刻；两版保留。相关工具86项通过，含默认OPEN-only观察器仍拒绝运行期origin，
显式runtime-exercise模式必须取得OPEN+两流请求/回执、双端字节/actual-count/方向、
不变几何、代次、活动与原2s期限；缺失、错误、延长期限或仅OPEN均不能通过。

两SDK串行构建完成，逐端298份C/H/CMake与两个r2模型及当前源码相同；六条实际ELF
边确认session→exercise poll/report、exercise→真实request/take、request→labels request、
progress→labels take。private G入口现在确实保留并被候选调用，不再只存在于源码。
这不能替代实际两板运行期完成，也不证明新标签安装为无线配置。

- node1 signed SHA256：14ed6e84dd3c14a00faa81d29e892cc53fa0aa0a0a5acef5d3b909b43327608c。
- node2 signed SHA256：0bcff7eb41ac0d27eef1da21d22e7e14e58982728d4035c1c06e3847b538ff80。
- 组件SRAM输入162556/RW162528B，比bbe候选+168B；代码/RO232633/232771B，各+1855B。
  单函数exercise poll64/report80、request/take各32、session poll272B，所选OPEN仍2752B。
  共享Host8KiB不变；这些是静态选定入口/路径，不是动态/全机/EM或间接ROM/IRQ峰值。

软件索引`parameter-exercise-evidence-20261107-r1`2259/2259，保存源码、两SDK、模型、
日志、实际argv和工具副本；不再索引活工作区工具。依赖和无设备操作的构建/测试命令
沿用前文及configs/README。下一在安全提交后两物理G/T映射执行有限PCM内真实运行期
交互，分别保留回调交付、迟到/补零、控制/数据退休及原FAIL；之后继续0x25/26、新旧
时间轴与资源安全生效。此软件里程碑未新增硬件通过，M0～M5/AUTO保持未完成。

## 2026-11-07 2283baef 运行期标签两板结果与Host预算缺口

上述候选经应用分区烧录/nRESET，依次G305/T301、G301/T305，两轮均终止并正常退休。
每种映射实际发生OPEN tag0及两段PCM中的新tag1/tag2，三组REQ/RSP在两端逐字节相同，
actual-count和接收者方向一致；current geometry除tag不变，各自真实响应/ACK/quiet后
scope2接受。G每段take消费一次准确sequence回执，T只被动推进；ISO epoch仍1，
不是0x25/26或已安装新无线参数。新private G入口已在实际镜像运行，不再只是模型。

新的只读source-window观察复用已验证的cycle-time2，不改变设备或原分析器：按G
parent/stream连接实际生成first/last、请求接受和回执消费。四次均完整落在对应源
窗口，原2s事务期限未延长。不同板的TCXO没有直接相减：

| 物理G | stream/sequence/tag | 本地请求接受→回执消费 |
|---|---|---:|
| 23121305 | 1/2/1 | 83.033ms |
| 23121305 | 2/3/2 | 77.722ms |
| 23121301 | 1/2/1 | 76.110ms |
| 23121301 | 2/3/2 | 81.383ms |

这些区间包含Host、协议等待、最终预检及回执消费，不是纯空口RTT、应用数据完成或
源到sink时延。活动门槛中的TX是安全资源返回，不是空口确认。新CLI在缺少/错代次/
越界源窗口时失败；默认OPEN-only观察器仍拒绝本运行期记录。87项相关工具测试通过。

格式和无线仍为隔离1440B/10ms、48kHz/LE24 mono、双向加密PSK4M/MCS10、A8/R6/FT1、
B60ms、条件2ms，core-scan/START hold OFF。每轮观察约60s，各端只有两段名义3s源，
实际first-to-last2.989905～3.039374s，不是连续60s。以下质量结果明显未达到验收：

| 物理G | 产生 | 正式有效回调 | 数字消费 | 超条件2ms | 补零 | 回调后播放过期 |
|---|---:|---:|---:|---:|---:|---:|
| 23121305 | 1191 | 1139 | 1108 | 63 | 57 | 13 |
| 23121301 | 1193 | 1169 | 1138 | 104 | 30 | 13 |

合计2384产生，2308正式（3,323,520B）=2246消费（3,234,240B）+36 STOP取消+26
回调后过期；只在本地条件2ms前交付2141，167超差保留，87补零不计成功。正式交付
约96.812%，本地门槛前约89.807%，均不能替代99.9%要求。坏内容/重复交付报告0，
独立payload仍为既有有限样本，不宣称全量外部PCM捕获。

资源/原因严格分账：2384=2373原生接受/装载/安全退休/收集（全UNCONFIRMED）+11
公开TX期限到期、未下交；不是2373空口成功。原生接受→RX入队差29为UNKNOWN，
29异常RX描述符另列，数量相同不能证明逐SDU因果。2344 RX入队=13 Host STOP门控+
20 Host准入迟到+3装配器STOP取消+2308正式。另21完整帧Host迟派发由现有v3保留，
仍记超差，不被改叫及时交付。接收内容正确不能掩盖167应用超差或26播放过期。

四端最终free2，TX queued/inflight/done0，native/TX/RX/association/TXPD/buffer全0，
正常TERM发送/ACK或对端终止分别记录。水位G305/T301为3448/3812B，G301/T305为
3620/3448B，size8192、overflow0；仅本轮正常路径余量，不是异常/ROM/IRQ全界。
软件完整前沿→消费返回58.455～69.917ms，消费目标迟到最大9612us，非校准E2E。
没有新LA/GPIO/I²S、错误密钥/异常恢复、完整普通SLE、1000次循环或长测。
原control-result两轮均FAIL，直接false为aggregate_format_coverage；上述独立质量
不足另列，原判据、旧失败不改。当前设备G301/T305，正常退休后静止。

### 本轮改变的下一步：测清运行期控制对Host预算的影响

保留的owner-v2失败样本已有具体线索。G305 post327在sequence2区间，两个目标
3905604/3915604us，进入Host分别晚8988us/早1012us，同轮LLCP阶段墙钟2880us；
post1206在sequence3区间，两目标7055550/7065550us，同轮LLCP2949us。
G301 post315亦在自己的sequence2区间，LLCP2761us。以上关联均只用本板TCXO。
T301 post669的LLCP墙钟18147us、T305 post660为18132us；它们没有G请求的同域
时间戳，不能与另一板的控制区间直接相减或强行关联。

`parameter_packet()`仍在Host LLCP/event或send路径执行52次hex printk及头尾格式化，
`parameter_progress()`也在终态打印scope；完整validate每过程前后仍执行。这些都是
实际同步调用，但阶段墙钟包含抢占/IRQ/其他工作，尚不能把18ms全归因printf或plan，
也不能拿单轮较差结果证明因果或最坏上界。当前不能把此候选提升为低时延默认能力。

下一先分项保留packet格式化、scope输出、完整validate的有界本地耗时，在静止后
输出；再按证据减少运行期格式化/重复排队，复用有界观测设施，不增大PCM池/credit/
缓存，不删除必要安全/父窗口/时间复核。对照必须区分原始包记录、重建配置及缺失
观测；不能因减少日志而伪称仍有相同的原始报文证据。保持原期限和原FAIL，复测两
映射PCM、过期与资源，再继续0x25/26的约定生效、在途帧/nonce和新旧时间轴过渡。

软件来源2283baef，固件哈希见上一节；原UART/烧录元数据、所选boot、独立字段及
source-window核对、完整Host失败现场、源跨度和资源对账在
`artifacts/ws63-audio/parameter-exercise-hardware-evidence-20261107-r1/`，248/248完整性。
此索引复制了所用工具，软件2259/2259索引仍匹配，不指向活工具文件。复现实际硬件
argv在hardware-sequence/metadata；烧录/复位影响同前。只读独立观察命令：

```sh
python3 tools/ws63_audio/parameter_evidence.py \
  artifacts/ws63-audio/control-parameter-exercise-g301-20261107-r1/independent-r1/23121301.selected.uart.bin \
  artifacts/ws63-audio/control-parameter-exercise-g301-20261107-r1/independent-r1/23121305.selected.uart.bin --runtime-exercise
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/parameter-exercise-hardware-evidence-20261107-r1/index.json
```

标签运行期交互观察通过和PCM质量失败并存；完整goal及原M0～M5/AUTO/低时延目标
继续ACTIVE，不能用新的参数成功替换业务交付、消费、恢复、安全、SLE和长测要求。

## 2026-11-07 参数处理墙钟分项计时：软件里程碑

接续19374543，先核对git及全局进程：原21项无关改动保留，无运行中构建/烧录/捕获。
为核查18.147ms LLCP跨度，新增默认OFF `--iob-parameter-timing`，要求真实runtime
exercise及cold-control退休报告；使用Git内parameter_timing构建variant。不改变日志
开关、协议语义、无线参数、PCM、r1、本地2ms、B60ms或credit。

| stage | 实际包围入口 | 包含/不包含 |
|---|---|---|
| 0 | `parameter_packet`计时开始到编码及头/逐字节hex/换行输出结束 | 真实编码和同步打印；不包含此前LLCP解码/队列等待，未打印的容量上限或编码失败不计此桶 |
| 1 | `parameter_progress`终态scope输出前后 | 原有scope格式化/打印；不等同于完整事务 |
| 2 | callback `parameter_validate`→原完整`parameter_validate_body`→返回 | 原全部父窗口/同步/安全/完整plan/新鲜度/期限复核；没有删除或缓存这些必要检查 |

每项分无TX/RX（phase0）和本地任一TX/RX启用（phase1），固定六桶。每桶只存
calls/valid/invalid/saturated、min/sum及一条max现场（本地before/after、ISO epoch、
stream、sequence、tag、opcode、origin、media mask、实际result），不是所有调用历史
或分布。固定值状态归同一个Host/父所有者，未新增任务、堆、PCM队列或ISR应用逻辑。
打印路径仍原样执行，坏观测钟/计数饱和只让证据失效，不改被测操作返回结果或延期。

元数据在已有`retired_detail_report`静止边界一次输出；safe unbind后仍可报告保留值，
不能在仍有media/native/control引用时报告。样本包括抢占/IRQ和读钟开销，既非纯CPU
也非WCET/可靠Host响应界。有限min/max不得直接填入planner证明位；计时自身开销和
同源码ON/OFF硬件对照尚未量化，当前只确认操作/内存有界，不能声称零扰动。

- r2默认369/369、1440B池370/370 ASan+UBSan通过；新增已知packet7000us、scope8000us、
  full validate300us注入，idle/live分别计数，deadline原值、实际成功、STOP/quiet及
  解绑契约不变。另覆时钟0/倒退、饱和、sum溢出、报告静止/任务上下文及启用计时时的
  OPEN、exercise、STOP、超时、拒绝。r1较少364项通过，原记录保留。
- 91项相关工具测试通过。新typed timing1配对并依赖cold报告1/2；缺失阶段/错角色/
  计数关系/区间/饱和/未知版本均不能给有效观察。BUSY或失败的validate仍是实际被测
  结果，不得通过观察器伪造为成功。默认OPEN/runtime观察器判据保持。
- 工具r1出现新测试方法内引用旧局部b的NameError；修正旧断言归属，不删除断言或
  失败输出。与固件/硬件失败分开保存。

四SDK按OFF1/OFF2/ON1/ON2串行完成，逐端300份C/H/CMake与两个r2模型和当前源码一致。
OFF的bin、sign及app.fwpkg两端均与2283baef对应固件逐字节相同；新默认关闭路径
无镜像变化，不仅比较请求参数或主机返回值。ON签名SHA256：

- node1：bb4fa8d52361de2f9d50b38292fcc949c72b730069f6b7fdea517983267877a9。
- node2：264c6928985bbd4daae54f8b94565019cf2fac6f6cc6a048d5fb25fe9e03e7c8。

ON组件SRAM输入162996/RW162968B（各+440），代码/RO234155/234293B（各+1522）；
OFF各账不变，不是全机/动态/EM占用。单函数入口：packet144、progress112、validate
wrapper64/body112、record48、report128B；所选原OPEN路径仍2752B，回调/ROM/IRQ和
上下文未知部分不由此变成峰值上界。两端各八条实际ELF边核对begin/record三处调用、
wrapper→原body及退休detail→report；不把源码函数名存在当实际链接证明。

软件证据`artifacts/ws63-audio/parameter-timing-evidence-20261107-r2/`3394/3394，含
不可变工具副本、模型/四SDK/命令/ELF/map/静态报告。初版freeze把controller-overlay
归档整体SHA差异误当代码不一致而停止，r1失败脚本/说明保留。r2逐一检查245个ar记录
（含符号索引/字符串表）：载荷及非date头字节全同，只有九个头时间戳变化；原归档
未规范化、未重写，原SHA均保存。OFF三个最终镜像仍逐字节一致，不以元数据解释
掩盖实际代码差异。

此时尚未新烧录。下一两物理角色映射采集实际分项时长、源窗口、原质量及资源；
只有测得具体等待来源后再选择优化，不先扩大缓存/队列或移动r1。实际0x25/26及
时间轴/nonce/资源过渡、可靠业务planner预算、安全恢复SLE长测与M0～M5仍未完成。

2026-11-07 8d9b1628硬件分项结果已核对，详host-post-history.md末节。两映射活动
packet11.916～17.172ms、scope15.656～16.384ms、完整validate0.472～1.487ms，
都是墙钟。正常资源清理通过，正式交付/消费/本地迟到仍失败；非M0～M5验收。
新epoch-domain join经native/RX档案确认两个同post LLCP相交样本，纠正r1漏报，
不修改旧证据。hardware-evidence-r2 263/263，软件3394/3394，14项相关工具通过。
后续按用户要求先固定记录/退休输出、同60ms配置交替对照，再40/30/20ms梯度；
尚未修改输出或缓存，不把只读分析、有限源或静态UART分支当优化完成。

### 退休输出候选（2026-11-07，前序776c37b0）

新增默认关闭`--iob-retired-trace`，依赖parameter owner及cold-control。每个Host父会话
持有16条value记录（8packet+8scope既有上限，最多1424B）；记录当次编码后的52B或
拒绝空报文、TCXO、native epoch、stream、sequence、tag、方向/来源、媒体开关及结果。
scope保存当次接受状态、计数及parent-close，不借用随后可变的labels/事件/Controller
指针；不是媒体队列。活动期此两处没有printk或堆申请，完整验证仍实时执行，原2s
事务未移动。存储满/时间无效/计数饱和独立记观测问题，不中止媒体、不改变协议返回。

原同步输出仍为OFF对照。ON只从既有retired_detail_report入口打印快照，私有report
再次检查同一任务、非ISR、非busy、parameters/native/TX/RX/owner队列全部静止；
安全unbind后可读且只报一次。渲染仍可同步等待/临时申请formatter缓冲，但在退休后，
不宣称实现异步UART/DMA。记录归父会话，有限夹具每父OPEN+两个runtime共9条；
超过容量或覆盖到新父会话而未取得证据不能算观察通过，不以日志反压延缓自动恢复。
后续连续在线观测需单独所有权/完成/取消方案。

计时header的`output=retired`明确stage0=encode/copy、stage1=scope copy；stage2仍完整
validate。工具必须显式`--runtime-exercise --parameter-timing --retired-trace`，验证9条
捕获身份/序号/时刻/原始报文相邻记录、退休先行及零溢出；不能仅凭旧raw reader通过
就忽略丢记录，或把copy时长标作print时长。原报文逐字节跨端匹配、PCM/时延/资源
判据均保持。常规固件及历史同步输出证据不覆盖。

主机r2默认380/380、1440池381/381（ASan+UBSan），包括深拷贝后修改原事件、活动期
零packet/scope打印、实际返回及deadline不变、任务/静止/安全unbind/重复报告，以及
记录满不影响实际标签完成；peer/requester/STOP/超时/拒绝/exercise取消均覆盖。
98相关工具通过（额外错误版本/溢出/错序/旧epoch/早输出不能通过）。这些不是硬件
结果。原r1模型376/376亦保留；增加peer/requester等覆盖后未删旧测试。
构建及两板同配置重复交替结果待单独记录；先保持60ms，不同时做缓存梯度。

四SDK串行终止：live两端bin/sign/fwpkg与8d9b候选逐字节相同；两种策略逐端300份
C/H/CMake与默认/1440池r2模型和工作区一致。retired签名SHA256：
node1 2c5b23f052daa8fb82058bbea8d233fc46f7a3c34204f92823135fb6f2502e38；
node2 6272b754f42f148f5256d6155ca102700ec5442f328189f8be8f3ebad4b65a6e。
实际ELF packet/progress没有osal_printk边；退休detail→trace_report及report→printk
边存在。不是仅凭宏/字符串认定移除输出。retired组件SRAM164420/RW164392B，较
live各+1424B，代码/RO两端各+1165B。单函数入口packet144/progress80/trace_next80/
report64/bind96B，选定OPEN2736B；未构造栈上完整trace副本。Host栈仍8KiB，间接/
ROM/IRQ/context未覆盖，不能当完整峰值界。原同步组件162996/RW162968B。
软件证据retired-trace-software-evidence-20261107-r1，冻结模型、四SDK、命令、原工具
和静态审计；具体数量见verification.json。本提交仍无新硬件结果/缓存改变。后续
同配置live/retired/live/retired、两物理G/T映射；保留每轮原FAIL、时长及独立账。

首轮硬件后的观察器纠正（固件84b538ae未改）：OPEN记录stream是已经绑定的1，
media=0；不是未绑定0。真实链audio_session_backend:bind_media→配置/OPEN，
ws63_service_channel:media提交stream_generation，START只是使能。原合成trace错误地
假定OPEN=0，导致新观察器在两端完整9条、overflow/invalid/saturated0且正常退休时
拒绝；自动序列已在该完整轮结束后停住，没有继续复位。保留原r1状态false和UART。
修正有限夹具严格要求OPEN/首流=1、第二流=2，另加强退休证据必须同parent；0、错父、
错误旧流仍拒绝。不放宽PCM、时限、内容、资源或原总FAIL。98工具测试通过，已完成
两轮仅只读重验，不重烧/重测；新独立结果在各run/independent-r2。

另保留临时analyze-r1脚本argv重命名失误（把--parameter-timing写成--retired-trace），
只影响首轮离线命令，正式观察器正确拒绝；r2修正显式参数，未修改固件/原始采集。
依据、脚本与原错误结果在retired-trace-analysis-driver-failure-20261107-r1。

84b538ae退休输出候选硬件已执行两映射各live/retired/live/retired，共8轮（7完整、
1退休文本被XO日志插入而保持失败），详host-post-history.md末节。活动packet墙钟
从11.920～17.118ms变为encode/copy66～1006us，scope完整证据19～25us；完整预检
未删、2ms/B60/无线/credit未改。不是纯CPU/Host上界或所有迟到解决。正式/按门槛/
sink、STOP/过期/UNKNOWN及1Host invalid另账，原质量均FAIL，无E2E/安全负面/恢复/
SLE套件/长测结论。hardware r2索引633/633、software3074/3074；四构建300源码与
Git84归档一致。默认仍OFF，不能把标签/输出候选当真实0x25/26或业务AUTO完成。


## 2026-11-08 更新事务所有者（尚无原生安装后端）

接续23c62438及隔离SLE四格证据，新增audio_iob_update_owner，复用已有labels和
update_prepare。G主动IND/T请求REQ、ACK/本地producer token、异步arm/readback、
实际回读与退休后提交current、取消/retained失败和连续identity下界已有主机模型。
详细契约、证据及未完成项见[iob-update-owner.md](iob-update-owner.md)。
没有service生产调用者/新成功开关；实际LLCP token、原生生效/回读/时间轴还未接入。
当前set_param经原始对象验证为li0/ret，update_sed有初始化清raw字段，不能调用后
报告更新成功。两个SDK镜像被GC后与旧空ISO逐字节一致，未重复烧录；408/409模型、
交叉编译、静态证据与真实两板更新验收严格分开。完整goal保持ACTIVE。
