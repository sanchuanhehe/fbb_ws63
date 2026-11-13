## 2026-11-13 6857f38c 正常STOP增量

原生RX drain与公开PCM尾帧排空分层；3730的单次STOP latch已随新候选上板，
两角色四端每次STOP的RX drain均started=ended=1。公开19/19已交付尾帧消费，
不是native RXPD/公开/安全复合更新fence完成。完整失败、计数及边界见
[stop-tail-policy.md](stop-tail-policy.md)硬件节。

# Native RX 副本与回调借用屏障

2026-11-13，接续 `aa473422`。上一goal turn是progress：47cbe660修复时间表示，
aa473422保留两角色空ISO、正式320B PCM及正常TX drain的实际结果。工作前复核
HEAD/status/主机进程，无活动WS63构建/实验；原.gitignore、20个iso_probe文件、
.agents/和openspec/保持原状。当前M0～M5/AUTO继续ACTIVE。

## 缺口与本次实际产品路径

原生future helper只接受period/tick/fine/event，pending清零不证明新配置或PHY
安装、更不证明旧数据引用已经退休。已有EEQ与TX屏障不能代替RX副本/回调借用、
周期重组和公开PCM池。这里补组件RX副本/借用，并真正接入正常AS STOP/START，
不是新增未注册的成功stub；完整运行期安装器仍需继续组合其他独立屏障。

| 层次 | 已核查的真实所有权 | 本次处理 |
|---|---|---|
| 原生RXPD | ISR验证索引/状态/缓冲，复制后归还；另有legacy FSM入口 | 保留原验证与归还，关闭准入时只归还有效描述符，不新增副本；错误索引仍隔离 |
| 固定组件FIFO | head/tail/used前缀拥有完整副本 | pause在同一IRQ排除内阻止新复制；旧副本由原worker顺序退休，不移动head/tail强制清空 |
| 已借用回调 | tail记录到回调返回后才从used移除 | quiescent的有界扫描包含该借用；不得在回调内报已退休/释放。其他连接的条目不阻塞本连接证明 |
| 周期接收槽 | audio_periodic_stop拒绝busy，成功后取消槽并归零 | 复用原停止及累计统计；STOP完成前同时要求未初始化、used0及epoch已归档 |
| 公开PCM/sink | 独立的公开池、回调与消费 | 本屏障不证明它们、也不强制清理；仍使用原公开STOP契约/后续更新fence |

FIFO扫描最多AUDIO_RX_SLOTS，读取标量，不复制载荷。新字段是每binding元数据和
既有service工作区token；没有增加PCM池、credit、队列或任务。ISR无打印/应用逻辑。
保持320B/10ms/60ms、r1、2ms、无线slot/PHY及原40μs补偿不变。

## 私有接口与并发约束

ws63_native_iob.h新增rx_pause、rx_drain_begin/quiescent/end及rx_resume。token包含
parent generation、唯一binding cookie、单调drain sequence、暂停时stream epoch、
handle和STOP/UPDATE用途。要求构造该binding的Host任务；IRQ/错误任务、旧cookie/
sequence/代次及输出覆盖内部queue/binding均拒绝。sequence饱和时拒绝新lease，
不回绕复用。旧handle在同parent代次重建也不能接受旧token。

- pause仅关闭副本/回调准入，不停止原生事件或同步监督，也不归还TX credit。
- UPDATE begin要求健康且尚未pause；只持有RX副本lease，没有发布无线配置。
- quiescent必须暂停且该owner没有FIFO副本，包含正在借出的tail；其他连接仍可有
  副本。它不读取/证明原生硬件RXPD、EEQ、公共PCM或协议更新生效。
- end两种模式都要求真正副本静止。resume1仅UPDATE、健康的原parent/child owner、严格
  更新的stream epoch、未被STOP介入时允许。错误保留lease，不清零对象或重试生效。
- STOP的pause使UPDATE不得恢复；取消方可在副本静止后end0，门保持关闭。
- 正常START推进原stream epoch，初始化周期接收后显式resume。持有lease/旧epoch/
  故障/父断链不能开门。未暂停的初始路径不额外等待现有prestart副本。
- unbind增加held检查；即使原生对象已销毁，副本/lease仍须由原路径完成，不能
  用“配置清空”取代退休。原全局FIFO/unbind保守条件未删除。

service正常STOP先关闭receiving和原周期槽，再取得RX lease，BUSY时保持原两秒
期限及inflight事务，等待后续Host worker清掉旧副本。资源/回调未静止不会报告
STOP成功；超时进入原故障流程，保留held token，待安全回收后才释放。START和
媒体代次重绑不能绕过held。现有STOP后的新时钟检查与TX独占drain都保留。

## 观测与证据范围

退休任务输出RX_DRAIN_SCOPE，绑定服务/child代次和原binding token，计数started/
ended/held、handle/用途及周期槽状态；RX_DRAIN_NATIVE分别记录阻止复制的描述符及丢弃的既有
FIFO副本，scope明确为component-lifetime-not-air。前者可含空/错误原生帧，后者
是stale计数子集；均不能计为PCM无线丢包。旧RX_NATIVE线上格式不变。

高SDU RX_FLOW增加独立gate7=component_admission_paused。只有存在有效version1
扩展记录时，读取工具才接受这个新软件原因；旧gate0..6及旧结果保持。STOP请求、
故障、generation/parent/child无效仍各自分类，不将UPDATE暂停写成空口失败。

复用tx_drain_evidence.py的退休证据组，原TX输出保留；新配对manifest/campaign
声明native_rx_drain_version1才允许新RX报告。缺失、重复、旧owner、busy、残留、
错误范围/取消计数以及实际ELF调用边缺失均失败。静态调用边只证明真实路径链接，
不当成硬件执行、RF、旧公共池fence或整个更新流程通过。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440 --temporary-build
PYTHONPATH=tools/ws63_audio python3 -m unittest test_tx_drain_evidence test_pcm_observation_evidence
python3 tools/ws63_audio/tx_drain_evidence.py EXISTING_PCM_CAPTURE > NEW_REVIEW
```

这些测试/复核均不操作设备。SDK、serial_flash及control_campaign沿用原工具与
已授权应用分区/nRESET；软件冻结提交、同源绑定和安全边界后，才两角色空ISO
严格首8/live/readback/EEQ资源门槛，再320B/10ms PCM与基本SSAP。高SDU仅编译。

模型覆盖ISR/legacy FSM两入口、回调内取得lease仍BUSY、后续副本抑制、跨连接
隔离、暂停后START、STOP压过UPDATE、同代次同handle重用、父失效、退休/unbind，
以及真实service RX等待、两秒超时保留、清理及新代次START。native设备和调度
使用受控模型；没有将模型更新恢复叫做两板运行期更新。

安全epoch仍需安装器在发布/恢复边界单独复核；本复制屏障不证明加密连续性。
完整旧引用组合、原生RXPD结束/晚FSM引用证明、公开PCM/消费fence、真正0x25/0x26
配置/PHY安装/readback、nonce/旧新时间轴、service/planner AUTO继续未完成。
原1de4 DATA、06ff父链FAIL、TX UNCONFIRMED、Host迟到/native错误、校准时延、
安全/恢复/完整普通SLE及1h/24h、1000启停/100恢复仍保留，不以本小里程碑关闭goal。

本轮模型、SDK、内存/栈和硬件实际范围在后续结果节与artifacts/ws63-audio/
rx-drain-*分别记录；构建/主机/静态/硬件不得混报。

## 软件里程碑实际结果

最终host-rx-drain-20261113-r4为421/421，大池pool-r4为422/422，ASan+UBSan；
LSan沿用ptrace限制关闭。845项Python工具通过。六默认SDK及一high编译r2通过，
330项组件输入与两模型及全部七manifest完全一致。原47cbe660六轮control/map/
EEQ/PCM/drain只读重放一致，两原PCM总FAIL不变；旧硬件索引633/633完整。

一条早期工具fixture将TX函数整体改名后又追加同名RX函数，导致查询边检查失败；
修正为唯一符号/明确调用地址的测试夹具，反例仍拒绝缺失/伪数据调用。原r2失败
日志保留，没有放宽生产代码。prototype七个r1构建也保留；退休行补全handle与
用途后重新做同源r4模型/七个r2构建，最终数据不以较早source快照替代。

| 最终构建 | 组件SRAM输入段 B | 相对47cbe660增量 B | 已识别OPEN路径 B |
|---|---:|---:|---:|
| ISO node1 / node2 | 90378 / 90366 | 各88 | 2816 |
| PCM320 node1 / node2 | 各105902 | 各96 | 2816 |
| SSAP node1 / node2 | 各61544 | 各40 | 未链接 |
| high node1 | 148711 | 96 | 2864 |

不含对齐、堆峰值、共享任务栈、厂商栈或Controller EM，不是整机总预算。实际
ELF入口帧：rx_drain_begin48、quiescent32、end48、resume32、service finish16、
work_media48、retire32B；不是同时相加的完整峰值，ROM/IRQ及异常仍单独未知。
默认PCM及high实际指令边均符合STOP pause→begin→finish、finish query→end、
START显式resume及retire清理；未证明硬件执行或无线参数生效。

最终签名镜像SHA-256：

```text
ISO1 dc3478b80d594c18e540415de4d774b6976c6cff09cad451fb905a2318726fa1
ISO2 e075df697f2574a68c411c04f841fb6fa6bfcd9fe7000fc8d570ecf4e0c8069c
PCM1 98024545709b13f08cb20bc2ce8043f164b59a9e316658f7c05f763748f31b88
PCM2 6ba54a7a6f1467621d6e5900c466182cc35215714453d44e09ea5931c0c46996
```

完整argv在rx-drain-build-commands-r2.json及各manifest.driver_command，源/固件/
内存/栈/真实调用边和旧结果重放在rx-drain-software-review-r1.json/log、
rx-drain-legacy-replay-r1.json。软件封存rx-drain-software-evidence-20261113-r1/
index.json，先本地提交再绑定Git字节；此处尚无新候选硬件结果。当前安全、
原生RXPD/EEQ/公开池全组合及0x25/26实际安装/readback/AUTO未完成，不因本屏障
存在提前开启更新或改变能力声明。

## d970b60a 首轮硬件：实际回收通过，STOP重复取得需修正

源码 `d970b60a260a72a0e7c9213bb9d93a306708beb2` 与330项Git/模型/七SDK输入及
软件索引10938/10938绑定后，执行两角色空ISO，再G301/T305 PCM，各45s完整
观察；均已终态。没有继续交换PCM/SSAP或修改当前参数，也没有打断进程。

两空ISO原PASS，PCM原总FAIL保留。三轮严格首8/live/完整span/readback/EEQ和
指定资源门槛通过，合计1092个normal END结算，残留0。PCM实际两方向有效
回调298/299，共597，内容错/重复0；消费292/297，共589，回调后STOP取消8，
补零2/1共3。源G300帧2.989880s，T306帧3.049975s；T一次无credit拒绝，实际
TX提交/安全退休/Host收集605，均UNCONFIRMED。不得按45s持续、M5或E2E通过。

两端原生错误描述符各2（共4），首错误原始0x8081、masked各2、missing_done0；
没有将未知位命名CRC/MIC/flush，也不把descriptor错误数等同缺失PCM帧数。
另service STOP3、准入阻止复制descriptor3、既有FIFO抑制副本0。后两项为软件
复制层统计，descriptor可含非PCM帧，不能用它们给3次补零逐帧结案。原生错误、
credit拒绝、UNKNOWN及历史缺帧继续独立调查，不归因于下述STOP重复处理。

实际RX scope G started=ended1、T started=ended3，均held/initialized/periodic_used0；
cookie1、native/owner epoch1、handle1、kindSTOP、paused epoch1。TX scope各1次、
free2且queued/inflight/done0。Host记录峰值3384/8192B，无记录overflow；非全路径界。
这些是组件/周期及TX退休观察，不能替代原生RXPD/公开池/安全/更新整体证明。

T重复取得的直接软件机制已核对：work_media先完成RX并清held，再因TX尚未退休
返回BUSY；下一轮仍处理同一STOP，但没有“本事务RX已完成”标记，于是再次begin/
end。不是旧token误放行或未释放，仍属应消除的重复处理。新增真实服务模型在
RX完成、TX仍BUSY时再poll一次，3个已有变体按预期复现失败；保存于
host-rx-stop-once-repro-20261113-r1，后续仅补事务完成标记，不改变资源条件。

本轮另取得首次fine125硬件正例：G301空ISO的T305在同一parent/child/handle/
installation1记录normalized observed1、event2、local coarse74101/fine85，底层
accepted1；首8真实START中相同身份/时刻、native0、SED/LM前后图匹配。
这证明该次规范化请求和未来事件编程边界执行，不证明RF/整个更新生效，更不
追认历史1de4 DATA是fine125。实际记录和原C/库版本仍独立保存。

rx-drain-hardware-review-r1.json/log重放三份原control/map/EEQ/PCM/drain结果一致，
逐项核对镜像/flash/reset/UART SHA。complete_six_run_matrix=false，缺少的PCM
交换角色及SSAP不补造通过。原始记录、临时编排及证据封存
rx-drain-hardware-evidence-20261113-r1/index.json，后续修复另用新源码/目录。

## 同一STOP只完成一次RX：软件修复

接续5412449e，RX完成后保存的是本地service work.epoch事务号，独立于native
child epoch、RX stream epoch、map revision或无线event counter。仅在原query与
end真正成功后记录；同一STOP后续因TX BUSY重入时不再begin/end RX。新事务仍
执行完整RX复核，native channel/parent和原2s期限及最终fresh clock复核不跳过。
未清除held、未恢复准入、未合成TX完成/credit，也未改变STREAMING数据路径。

新增服务断言在修复前使3个已有变体失败；保存host-rx-stop-once-repro-20261113-r1
全部源/JUnit/日志。修复后421/421及大池422/422 ASan+UBSan通过，330项输入与
七SDK完全一致。静态OPEN仍2816/2864B、入口帧不变；ISO/PCM/high组件SRAM输入
较d970增加8B，SSAP增量0。不是整个RAM/栈/时延界，也不解释3补零或原生错误。

现有退休工具新增显式只读 `--stop-once`，version1只适用于本组件AP1/source、
AP2/sink的正常STOP。独立计数本机SERVICE_LOCAL正常完成及对端SERVICE_MEDIA_
REQUEST/REPLY事务，核对真实请求、正常响应、去重epoch和顺序；AP1-only不计RX。
比较RX lease started/ended与AP2 STOP次数，不从相邻日志/角色猜事务，不减去
重试次数来伪造一次。848项工具测试通过。

```sh
python3 tools/ws63_audio/tx_drain_evidence.py PCM_CAPTURE --stop-once > NEW_REPORT
```

无参数旧JSON/原判据完全不变：d970三轮重放一致。新增严格检查对原G301本机STOP
1次/lease1次通过，对T305 peer STOP epoch3仅1次/lease3次失败，CLI exit1及原
结果保存在rx-stop-once-prior-negative-r1.json。它是额外协议/资源检查，不是
PCM接收、播放、RF或更新验收。旧FAIL与历史资源观察保留，不修改旧验收器过关。

最终签名镜像：

```text
ISO1 7e8ebaa52c22f92cf92805ca5a94670005897c223f3799583eb13158768dba63
ISO2 65e3bc3a827be35bbbc9b198dbc5b599e4412165ed1b367dd9a185ffc2c94723
PCM1 fae5d5e6f4f3a52148637c33c303e250c22890960d9e0cf11d2c0ed7da129c07
PCM2 19776ac55d25795da2f76ea099bc505922e3904453d028b18f02ddc45394e008
```

rx-stop-once-build-commands-r1.json记录六默认及一high编译命令；software-review-r1
对应初始845未改工具，追加严格检查后的最终software-review-r2记录848测试和
当前工具SHA、330同源、七SDK/栈/真实调用边及原504/504硬件完整性，二者分别保留。
软件冻结rx-stop-once-software-evidence-20261113-r1/index.json后本地提交，再按
同源首8/live/EEQ/资源空ISO→320B PCM（追加--stop-once）→基础SSAP门禁验证。
此处还没有新修复版硬件结果；完整安装器/安全/旧新时间轴/AUTO/M0～M5继续ACTIVE。
