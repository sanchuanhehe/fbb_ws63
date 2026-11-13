# 默认320B路径的补零观测接入基础

接续6161a931。完整goal ACTIVE，当前两角色PCM的六次补零未结案。本阶段没有
硬件操作，没有改变缓存/r1/2ms/credit/时隙、载荷、原期限或任何准入结果。

源码提交6d73d8a7，证据入口artifacts/ws63-audio/
zero-baseline-observation-evidence-20261113-r1/index.json；1348/1348项SHA核对通过。
包含两份r1失败、两份r2完整模型、318项源码快照/命令、工具测试及失败链接命令。
尚无此版本SDK/固件哈希或新实板结果。

## 最新源码复核

已有audio_zero_trace提供32条补零决策、16项滚动RX历史、8个TX待完成metadata和
32个已知TX非成功记录；核心按会话/序号/本机1s匹配窗口合并见证，缺历史保持
UNKNOWN。它已包含计划消费、实际决策、回调前后及缓存状态，不应再造第二套池。

当前默认320B SDK没有开启该功能。旧--pcm-zero-trace只接受timed/cold/receive-
budget构建，zero_trace_policy版本1同样限制此配置。原生队列三个时间戳及Host
zero_native钩子也仅在对应高SDU/timed条件中存在。仅放宽Python开关会得到不完整
时间证据；不能把当前六个补零通过计数闭合写成逐帧原因已证。

## 本次C接入与保持的边界

- ws63_native_iob的私有队列在ZERO_TRACE或旧RX_ADMISSION_TRACE下保存同样三个
  uint64：复制后的入队前/后，及现有锁内借给Host之前的出队观测。默认小SDU也
  取得出队时刻。ISR只有有界字段保存，没有输出或应用回调；坏时钟不改变入队。
- ws63_service_channel复用zero_receive小函数，timed分支保持原post-push见证；
  默认非timed分支在push前取观测，再于结果已知后复制metadata。其target_us=0，
  明确没有已验证的协议r1投影，不把arrival或Host入口伪装成r1。
- 保存完整native/RX epoch、扩展counter/16bit序号、队列时间、实际push结果。
  payload仍由原有界复制和任务回调所有；观察没有调度/授权/重试作用。旧timed
  钩子的时钟错误、分区和失步门禁没有移到失败检查之后而丢失原见证。
- 原宏未启用的默认固件不增加队列时间字段或执行上述观测。本次没有修改
  component.cmake的生产配置依赖、SDK构建入口、manifest能力或既有policy版本。
  因此**尚无可供默认320B烧录的完整观测构建**，不能把模型宏当生产入口通过。

复用已有core metadata结构，没有扩大PCM池或credit。私有队列新增字段的名义
数据量为12×3×8=288B，实际段/对齐、core journal及调用链开销需在启用的SDK
ELF/map分账，不能由主机sizeof或288B推导整机RAM和Host栈上界。

## 实际主机验证

host-zero-baseline-20261113-r2为413/413；pool-r2为414/414，ASan+UBSan。
318项组件输入与两个快照逐一SHA相同。新增两项使用真实默认channel/assembler和
native队列源码，检查原全部接收/同步/停止结果不变，并取得无虚构r1的Host记录及
锁内enqueue/dequeue字段。测试的native/时钟/metadata接收器仍是stub，不是RF、
正式应用逐帧交付或真实TCXO耗时证据。既有core补零容量、回绕、旧generation、
后到及TX退休测试也继续通过。

两份r1在新service测试链接时漏连既有ws63_radio_planner，未进入ctest；原失败
日志、快照和result.json保留。补齐测试依赖后r2全套通过，没有修改生产planner
或删除原失败。当前已结束所有构建/测试进程，无烧录、复位或新的硬件结果。

## 临时构建资源与复现

磁盘余量约1.6GiB，而每份原全套模型build约870MiB；不删除历史证据。test_host
新增显式--temporary-build，默认行为不变。使用新建、独有的/tmp/ws63-audio-host-*
目录编译，源快照、SDK头、全部日志、JUnit、driver和结果留在artifacts。只在
全部成功后删除这个临时build；失败保留路径供排障。没有清理其他任务或已有目录。
result.json记录实际命令、temporary_build/build_retained，不把已删除对象称为可读。

```sh
python3 tools/ws63_audio/test_host.py UNIQUE_HOST --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py UNIQUE_POOL --sanitize --pool-1440 --temporary-build
PYTHONPATH=tools/ws63_audio python3 -m unittest test_host_driver
```

147项相关Python工具检查通过。test_host_driver的成功/失败/旧模式及清理失败检查
使用模拟CMake，不计入413/414模型数；工具先保存结果再清理，清理失败保留路径
并单独报告，不把它改写为模型失败或假称已删除。
实际r2两套build确实通过并删除其各自临时目录。依赖与原模型工具相同：Python3、
CMake、Clang、现有SDK头；不访问设备。失败r1目录暂留，不自动扩大清理范围。

## 下一独立里程碑

补齐显式默认观测profile及typed配对检查、CMake/SDK选择和实际链接/内存/栈审计；
不放宽旧timed-v1依赖。复用退休后出口，绑定单一parent/child/stream，明确默认
路径没有r1 target和TX目标窗口见证；缺失字段不能按0当成功。随后同参数两角色
隔离短测，以每次ZERO_ROW/CHAIN匹配native入队、正式回调、后到处置和发送侧
证据，观察溢出则不判完整。先有实际证据再修复，不提前给六次补零命名为RF丢包。

本阶段不计SDK、真机、时延、安全、恢复、AUTO或M0～M5完成。新源码尚未烧录，
板端仍是2fa777b2同源普通SSAP对照；旧320B短测和全部原FAIL继续保留。

## 默认观测profile与SDK软件阶段（接续b9208db6）

现新增显式--pcm-default-zero-trace，manifest zero_trace_version2及
default_zero_trace_version1。原--pcm-zero-trace和timed-v1依赖保留。新模式严格限于
单一parent/stream、明文320B/10ms/60ms、显式3000ms默认对照，拒绝secure/restart/
reconfigure/timed/其它缓存或包长等组合；不扩充协议能力声明。参数仍来自原
pcm320-baseline配置，唯一增加这个观察选项，不动wire/源期限/r1/2ms/credit/slots。
60ms是对照，不替代已批准的更低时延/AUTO目标。

component.cmake对同一模式设置全组件一致的ZERO_TRACE私有ABI，单独复核时长/
owner/冲突模式；缺共享观察宏不能静默忽略。新增ZERO_DEFAULT_SCOPE version1
在实际媒体/父连接静止后输出，绑定parent/session/stream，明确
protocol_target=NONE、tx_window=UNOBSERVED。通用ZERO_ROW/CHAIN/TX schema仍为1，
不将默认Host入口时间等同r1，不由TX窗口字段0推断“原生未调用”。每boot单parent/
单stream的隔离诊断，不是任意多连接/多会话日志服务。

zero_trace_evidence --campaign复用pcm_review的真实公开生命周期/源/资源以及
首live map证据，再用PERIODIC_PUSH_CAUSES的真实RX epoch绑定ZERO_CHAIN；native
installation epoch与RX epoch不要求数值相等。必须在退休map报告之后、endpoint
REPORT_EMIT_BEGIN之前导出。多RX epoch/失步恢复、缺行、溢出、错代次、虚构target/
window保持FAIL/UNKNOWN。相同read_trace用于旧timed路径，8份旧原始zero对象逐项
重放完全一致；没有合成CYCLE数据冒充默认路径的时序证据。

```sh
# 使用原baseline参数，仅附加此诊断选项；构建不操作设备。
python3 tools/ws63_audio/build_audio.py UNIQUE_BUILD --control-node 1 \
  --service-db --service-properties --service-config --service-channel \
  --pcm-session --startup-policy ready-gate --iob-open-lead-events 20 \
  --parent-timeout-ms 5000 --pcm-duration-ms 3000 --pcm-default-zero-trace
python3 tools/ws63_audio/zero_trace_evidence.py --campaign CAPTURE_DIR \
  > artifacts/ws63-audio/UNIQUE_ZERO_REVIEW.json
```

新解析命令只读，不烧录/复位；observation_pass只表示逐次metadata完整，不等于
原因全部结案、RF成功或M0～M5通过。缺少native/Host见证的帧仍UNKNOWN，不能由
总计数闭合命名空口丢包。已知本地机制与对端正式交付、补零、STOP取消分别报告。

### 实际软件与静态审计

- 最终host-default-zero-{pool-,}20261113-r2分别415/415、416/416，ASan+UBSan；
  新default endpoint模型覆盖真实回调时间戳、零帧序号41、实际消费时刻以及Host/
  静止门禁/一次导出。仍使用native/时钟stub，不是无线或真实调度延迟验证。
- 239项相关Python工具测试通过，含真实CMake条件片段及不支持profile/错clock/
  owner/epoch/target/overflow反例。8份20261107旧timed原始对象完全一致。
- SDK node1-r1在callback_at未为ZERO单独声明处编译失败，未链接/烧录。原失败及
  两份较早r1模型保留；补齐同一回调声明并增加endpoint模型后，最终两SDK r2均
  exit0、manifest完整性通过。319项组件输入与两最终模型/SDK逐字节相同。
- 签名SHA256 node1：31d2c91ec8b62af197cc5fcb3143efc55009ba77b3cb313e80e71e6ff1b45b87；
  node2：d2ed32ea8e36ae529d9cf2023ba052ce2c96a29d48ea26a42eaf929852a00147。
- 两端组件已分配SRAM输入105362→115114B，可写105334→115086B（均+9752B）：
  context内既有zero journal9200B、native队列时间288B、退休输出workspace264B。
  14B SRAM代码thunk从audio_core移到audio_zero_trace，净值0；不能漏算或重复算。
  Flash代码/只读各+5426B单列，不是整机RAM、任务栈、堆峰值或Controller EM预算。
- 选定OPEN静态路径仍2816B；zero_receive128、audio_zero_native32、stage_locked48、
  audio_zero_formal128、default report flush144B为入口帧，不机械相加成完整峰值。
  8KiB共享Host及检测不变；IRQ/ROM/间接调用、运行水位和观察扰动仍待实测。

软件核对入口default-zero-software-review-r1.json，保留失败/最终SDK、ELF/map/asm/
hash、两模型、8份旧对象、工具结果与实际argv。先提交软件并冻结证据，再在两
授权设备运行同配置双角色短测；尚无本版硬件数据，旧六次补零不由本节结案。

## 软件封存纠正与关闭观测镜像等价（5981bb612）

最初default-zero-software-evidence-20261113-r1/index.json包含了仍在写入的freeze标准
输出：进程内检查后又输出一行，退出后实查3370/3371。首轮硬件driver在预检即
退出，尚未创建状态receipt、烧录或复位；这不是一次硬件PCM失败。原index、原
stdout、预检FAIL与default-zero-software-index-recheck-r1.json均保留，没有重写。
同目录index-r2.json显式取代该索引的完整性入口，收录原失败与已结束文件，
verification-r2.json及重新检查均4526/4526。它证明列举文件哈希，不等于硬件验收。
原因与证据在default-zero-index-correction-r1.json。后续只在写入进程终止后封存，
不把仍打开的stdout、receipt或当前索引本身收进自己的files。

当前源码另建两角色空ISO与关闭观测PCM，均构建成功、manifest完整性通过：

| 镜像 | node1签名SHA-256 | node2签名SHA-256 |
|---|---|---|
| 空ISO | 84ff1904b64f0e27681b7f7dec62272033167ce138bea170c35cbae3bc29715b | c6fe0a9b8866f7445f923a34b47f18b9ce29c96dd9a98c072809d42f189b5c62 |
| PCM观测关闭 | 3f97abae05a54201fecc15dc9cbe54333e4e5defeebc8faec74af4304ee824d0 | c674890cbbc660404cdaac8b69118ca26a2e510f593349d756d0d311593871a3 |

空ISO与已测20轮的镜像字节相同，复用原矩阵，不重复同一空ISO实验；见
default-zero-iso-equivalence-r1.json。关闭观测PCM与先前有六次补零的2fa基线
字节相同，见default-zero-off-equivalence-r1.json；这只证明固件一致，不能据此
假定运行中分类图、实际信道或环境一致。开启观测使用上节r2两份签名。原始SDK
输入、driver命令及构建日志仍在各build-default-zero-{iso-,off-,}node*目录。

## 两角色ON/OFF/ON实板对照（全部终止，原总FAIL保留）

实际顺序为ON G301、ON G305、OFF G301、OFF G305、ON G301、ON G305；同一角色
是开启/关闭/再开启的重复比较。使用两块授权板，应用烧录+nRESET，未改缓存、
r1、本地2ms、credit、时隙、载荷或正常协商。每轮完整观察45s，源生成首末实际
间隔为2989719～3059627us，不是45s持续PCM。源码5981bb612，319项组件输入与
最终两模型及ON/OFF四SDK逐字节相同。正常分类图可能随轮次变化，未锁定RF信道。

| 模式/轮次 | G/T板号尾号 | 有效回调G/T | 数字消费G/T | 回调后STOP取消G/T | 补零/原生RX错误 |
|---|---|---:|---:|---:|---:|
| ON r1 | 301/305 | 302/300 | 295/297 | 7/3 | 0/0 |
| ON r1 | 305/301 | 300/300 | 294/297 | 6/3 | 0/0 |
| OFF r1 | 301/305 | 299/300 | 293/297 | 6/3 | 0/0 |
| OFF r1 | 305/301 | 300/300 | 294/297 | 6/3 | 0/0 |
| ON r2 | 301/305 | 300/300 | 294/297 | 6/3 | 0/0 |
| ON r2 | 305/301 | 300/300 | 294/297 | 6/3 | 0/0 |

合计3601正式有效回调（1152320B）、3546数字消费、55回调后STOP取消；内容错误、
重复、ISR应用回调、提交拒绝均0。3631次已接受TX全部programmed/returned/collected，
最终queued/inflight/done0、credit2及公开池0。原生RX入队3631=服务已停止丢弃30+
推送并正式回调3601，后者=消费3546+STOP取消55；这是分层计数对账，不是完整
跨端逐包捕获或稳态交付率证明。TX仍UNCONFIRMED，不能由回收或计数闭合改判空口成功。

六轮各自首事件身份、effective/live图、首8事件、完整reservation、运行切换/
readback和正常RELEASE通过。ON四轮的ZERO_DEFAULT_SCOPE/parent/stream/RX epoch
绑定及退休后导出结构完整，overflow/invalid/saturated均0；history_overwrites是
16条滚动历史的正常替换，不当成观察溢出。OFF两轮没有该观测，明确NOT_ENABLED。
Host实测峰3368～3748/8192B；这是有限路径水位，不是IRQ/ROM/安全/异常完整上界。

本轮没有一次实际补零，故没有实板ZERO_ROW正例，也没有实板逐次因果结案。两种
固件均未复现，不能把零错误归功于观察代码，不能据此证明没有观察扰动，或追认
旧六次补零已修复。分类图/无线环境/时序均可能不同；没有错误事件实际信道，
不推断坏信道、CRC/MIC或共同干扰。主机正例不能代替真实补零事件覆盖。当前
CONSUME_RETURN/RECEIVE_CACHE仍samples0，不支持校准端到端时延或100ms结论。

全部control-result.json仍为原FAIL，control_campaign按自身契约退出1；没有采集
异常且均完整观察至deadline。map/pcm/zero独立工具退出0只证明各自观测/审查，
不覆盖原pcm_tx_success及其余旧语义判据，更不构成PCM/M5总PASS。汇总辅助脚本
r1误要求原控制退出0，r2又直接比较含整数key的Python对象与JSON；两次分析失败
脚本/日志均保留。r3按原FAIL退出契约并规范化JSON后，逐轮只读重放与原结果相同，
未改固件、原UART、旧判据或原JSON，也未为这些汇总错误重新操作设备。

证据入口：default-zero-hardware-review-r3.json及default-zero-hardware-evidence-
20261113-r1/index.json（verification.json只核对列举文件哈希）。每个control-default-
zero[-off]-g{301,305}-20261113-r*目录保存driver.py、原UART/control、三类独立结果；
receipt和flash metadata保存实际串号、镜像、复位及命令。复现只读分析：

```sh
python3 tools/ws63_audio/channel_map_evidence.py CAPTURE_DIR
python3 tools/ws63_audio/pcm_review.py CAPTURE_DIR
# 仅ON版使用；OFF不能伪造ZERO_SCOPE或当作该观测通过。
python3 tools/ws63_audio/zero_trace_evidence.py --campaign CAPTURE_DIR
python3 tools/ws63_audio/verify_evidence.py index \
  artifacts/ws63-audio/default-zero-hardware-evidence-20261113-r1/index.json
```

上述命令不访问设备。重放硬件需用receipt中的serial_flash/control_campaign命令，
它们会烧录/复位；不能覆盖已有输出目录。有限对照至此收束，不等待自然补零复现
作为长期前置阻塞。后续在正常协议、安全、启停/恢复实验中复用有界观测，实际
出现补零时再逐次对native/Host/正式回调/后到证据；未证实原因仍UNKNOWN。继续
正常native0x25/0x26实际安装、运行期AUTO、完整SLE与原M0～M5，不调整本阶段参数。
