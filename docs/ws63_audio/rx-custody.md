# RXPD／固定副本退休与高格式 STOP 观测 v1

2026-11-15，基准03c4058e；goal ACTIVE。范围16b2c50d、高stereo5ms双向加密、
业务AUTO和未修订M0～M5均不缩减。旧9ad整轮FAIL、84补零、1public invalid及
全部原始结果保留。本节为新软件契约，新增硬件结果另列，不追认旧固件。

## 本机直接证据与选择

platform/ws63_native_iob.c 的 receive_descriptor() 复制后释放RXPD，也会在
paused／stale／invalid／full路径释放未入队RXPD；非法索引或状态隔离而不释放。
worker poll_budget() 在回调返回或取消后才归还固定副本。原released是RXPD释放数，
stale_rx混合描述符stale与副本取消，不能要求released==queued==delivered。
旧575−571=4且blocked4是线索，不是旧固件副本归还的直接见证；旧判据仍FAIL。

新RX_CUSTODY version1由实际源路径计数，task-only getter在同一IRQ排除区间
复制快照，错误不写输出，不提供reset。原生仅在原IRQ锁内作有界标量更新；
无新队列、分配、等待或ISR输出，不改变标准wire、PCM、r1、缓存、2ms及credit。

| 账本 | 必须核对的等式／状态 |
| --- | --- |
| 描述符 | offered=freed+quarantined；freed=copied+blocked+stale+invalid+full |
| ROM释放调用 | freed=原released；quarantine绝不交给ROM free |
| 固定副本 | copied=queued=copy_retired+used；copy_retired=delivered+copy_cancelled |
| 借用 | used包含borrowed tail；borrowed为0/1；worker返回前保持借用，STOP不能清零冒充归还 |
| 原计数 | stale_rx=PD stale+copy_cancelled；invalid=PD invalid+quarantined；overflow=full；blocked=paused descriptors |
| 绑定 | active_bindings=binds−unbinds；当前正常两流观察仅接受一boot一次bind/unbind，更多代次不伪作单父连接证明 |
| 最终退休 | used=borrowed=active_bindings=0，quarantined=0，所有counter未饱和且小于UINT32_MAX |

计数范围是组件一boot生命周期，两owner容量，不是逐SDU／空口／应用交付。
offered只包括进入owned descriptor consumer的调用；原厂自行处理的空帧／错误
ISR不在此集合，不拿它覆盖整个Controller。饱和使观测失败，不停止媒体或回绕
归零；计数闭合也不单独证明每个复用descriptor identity只释放一次。

固定增加144B：原生72B账本+退休task72B工作区。原stats和旧行不改，新增行只在
已有安全退休出口输出。manifest/capture的native_rx_custody_version=1仅正式
PCM/channel，其他0；与native RX drain及PCM身份匹配。旧输入默认0保持旧规则，
缺新行、错误身份／未知版本／饱和／仍借用／隔离资源均不能改判通过。

## STOP 工具分工

stop_tail_evidence原1s／320B版本2保留。新明确timed-native/custody1的1440B配置
用版本3，复用现有timed_restart_observation的真实LE24格式CRC、接受请求／START／
STOP原始窗口、正常线上响应、代次及native/public退休；另核对actual child安装、
两次真实tail和新RXPD／副本账本。保留original_restart旧FAIL，不用320B CRC误判
1440B，也不将3s源当1s或45s持续流。两种方向仍须真实回调，补零不算交付。

rx_custody_evidence.py是共用只读模块（Python3标准库），由现有STOP／PCM／故障／
参数／补零工具复用，无新硬件入口。已有pcm_restart_evidence.py
--timed-native-build按冻结manifest选择版本，不提供给旧输入手动豁免的开关。
所有版本full_acceptance=false；本地退休、空口结果、远端回调和sink消费分账。

## 软件验证与边界

640B538/538、1440B539/539 ASan+UBSan模型，940工具测试及9个SDK通过，364组件
输入SHA相同。模型覆盖满队列、长度／索引隔离、descriptor拒收、borrowed回调、
STOP取消与两owner、getter错误不写；工具覆盖缺行／重复／错误身份／计数不闭合／
丢副本／多释放／未归还／饱和／隔离，以及高格式CRC、窗口、child和STOP负例。
ROM／无线仍是模型，不是新硬件通过。初次完整模型缺native桩的失败保留，桩返回
UNSUPPORTED而不伪造数据。高格式构建曾因旧释放审计不识别helper和中段trampoline
失败；现在按真实地址、无早退分支的实际free及所有ra caller证明释放支配唤醒，
保留反例和原FAIL，不以“存在free符号”放宽。临时构建脚本语法错发生在执行前，
无设备动作；记录保留。6个成功构建复用，失败构建不升级为成功。

静态SRAM/RW/非SRAM代码只读：MEDIA181473/181445/290974B、timed167769/167741/
251142B、EMPTY102326/102298/168344B、selected320112354/112326/203524B。均非整机
RAM／堆峰／栈／Controller EM；所选OPEN MEDIA/timed2880、EMPTY2848、320为2832B。
自身RV32 frame：custody_count0、RXPD release16、getter16、retired输出160、
receive_descriptor128、worker80B，必须考虑真实嵌套和未知ROM／IRQ／context，
不能机械当全路径峰值。共享Host8KiB／7KiB工程门槛未改，旧3636水位不作新路径证明。

9SDK精确argv、所有开发失败、ELF/map/sign/工具/日志和不可变文档副本见
artifacts/ws63-audio/rx-custody-software-20261115-r1；release-binding关联本地源码提交
和固件SHA。7默认镜像严格比较非等价，需新实板，不借旧结果覆盖。

重现（构建／只读，不烧录／复位）：

    python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
    python3 tools/ws63_audio/test_host.py NEW1440 --sanitize --temporary-build --pool-1440
    python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
    python3 tools/ws63_audio/stop_tail_evidence.py CAMPAIGN
    python3 tools/ws63_audio/pcm_restart_evidence.py SELECTED_UART --expected-cycles 2 --timed-native-build BUILD/manifest.json --node 1

下一仅在软件封存与原试验终态资源安全之后，复验MEDIA两G/T角色，再测最新320B
正式回调、STOP／再START／RELEASE和资源。任何失败先保留并安全退出；不调缓存、
r1、2ms、credit或时隙来过关。慢sink／取消／故障恢复、逐帧补零、普通SLE、安全、
第三方／长测、全参数／AUTO及高带宽低时延仍未完成。


## d759两种G/T实板（2026-11-15；整体未通过）

软件封存commit d759e676后，无活动进程；沿原授权只烧录应用/nRESET。两轮依次
control-rx-custody-media-g301/g305-20261115-r1。每轮45秒观察，实际8段source
first→last跨度2991022/2990493/3019767/3069566/2991164/2990501/3010676/3029099us。
不是45s持续PCM。来源代码、9个构建和raw/hash见软件release-binding、各flash
metadata及本节硬件索引。未碰r40/ROM/原Flash，未调缓存/r1/2ms/credit/无线时隙。

| 项目 | 本轮真实结果 | 结论边界 |
| --- | --- | --- |
| actual map／phase | 两角色first8/完整witness链/实际readback及2笔更新均通过 | 非全参数／AUTO／高stereo5ms |
| RXPD | offered=freed2363，其中copied2353、blocked10；无invalid/full/quarantine | 是owned consumer内描述符；不覆盖原厂空帧／错误ISR集合 |
| 固定副本 | published=retired2353，取消0；4板端used/borrowed/active0，bind/unbind各1 | 不是对端应用／空口结果 |
| 正式应用／数字sink | 2324正式，2323消费，内容错/重复/ISR0；另1public invalid | 缺帧/过期不能由bad0掩盖 |
| 补零／原生raw错 | 67次补零、33raw RX错误 | 不是逐帧对应，不命名空口丢包/CRC/MIC/flush |
| TX | 2395原生退休UNCONFIRMED，21公开过期、1failed，与2417提交闭合 | 不伪作ACK/发送成功 |
| STOP尾 | 8窗口30个eligible，29消费、1过期；取消0 | 7窗口成功、1实际FAIL，不能平均掩盖 |
| Host栈 | 四板端阶段观测最高3464/8192、overflow0 | 有限水位，非IRQ/ROM/context/全路径界 |

G301/T305的新STOP版本3、实际RX custody、phase/map/资源专项通过，旧
original_restart的1s/320B结果仍false；整轮原control FAIL保留。G305/T301则
STOP版本3正确拒绝，源/END fault0并未覆盖尾部异常；未继续新320B回归。

具体失败：G305首段generation1/token5正常DRAIN，eligible5、consumed4、expired1、
tail_result=-8；native_quiet1、通道保持associated1，再START复用、最终RELEASE。
accepted6394513us、drain deadline6494486us、native TX retired6451053us、tail_done
6451123us，末次消费6429686us／原due6429396us。整个STOP完成早于100ms保护期限，
不能将该过期误称2秒保护超时或native资源未退休。首段CYCLE_RX显示consumer
skipped1和expire_after1，末消费至tail_done相隔21437us；与播放游标追赶相符，
尚非该帧直接分支证据。sink_poll既能因序号追赶也能因rx_past_deadline丢帧，
现有日志没有这次过期的序号/原计划due/决策now/原因，不能直接归因打印或IRQ。

下一从上述实际分支补固定容量失败记录，保存会话/seq、原绝对播放轴、missed、
到达/参考时间质量及决定原因，任务退休后输出，关联现有deadline arm/wait/Host
阶段。先观察再修复有证据支持的等待；不能延长播放预算、按到达重排时间轴、
改r1/2ms或扩大PCM池/credit来掩盖。正常drain与故障即时取消继续分别验收。

101个不可变输入及复现driver在artifacts/ws63-audio/rx-custody-media-hardware-
20261115-r1/summary.json/index.json；每轮driver和正式control_campaign／map／
media_update／stop_tail命令保留。SOURCE运行时长来自CYCLE_SOURCE实际生成完成；
单板延时不当E2E，未测LA，未校准跨板时钟。个别max/短测不能当最坏保证。
没有改写任何旧FAIL，本轮也不算99.9%／低时延／安全／恢复／普通SLE／第三方／
长测验收。当前goal ACTIVE，高48k24双声道双向加密、正常全参数/AUTO均未完成。
