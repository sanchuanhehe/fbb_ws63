# 原生 TX 的独占退休与正常 STOP

2026-11-13，接续 e8b8e3aa0。先复核首事件信道图已完成的独立提交与原20轮矩阵，
当前只读重放通过，索引1240/1240及最新硬件631/631匹配；10f008cd保留历史FAIL
并更新入口。无活动WS63实验；另一个工程的两个USB监控进程不动。本阶段不改
cache/r1/2ms、credit、PCM内容、无线时隙/PHY、标准OPEN或信道自适应。

## 本阶段的边界

已有 EEQ receipt 只证明原生事件引用；TX DONE 仍持有结果，必须由所属 Host take
才使该固定池槽 FREE。旧普通 pause/quiescent/resume 没有独占事务身份，不能直接
作为未来正常参数安装器的旧数据所有权屏障。本阶段将独占 drain 真正接入正常
STOP，同时提供同一池的内部 UPDATE 互斥原语；不是注册0x25/26安装器或开启AUTO。

WS63 本机 node_free 的结果分类没有改变：资源安全退休不等于空口成功，更不
等于对端正式应用交付。Hi3322 正常/flush共同回收只作既有架构参考，不移植其位号
或 ABI。当前生产 TX 继续 UNCONFIRMED；没有把 DONE、credit 或收到PCM当成ACK。
Controller、ROM和实际回收调用链沿用 native-event-retirement.md 的固定SHA证据。

## 所有权和安全出口

- `ws63_native_tx_drain_begin` 绑定构造Host、handle、parent generation、单调序号
  和STOP/UPDATE用途。序号跨open保留，耗尽拒绝；失败不发布token。输出不能覆盖
  活跃path、原生env/LM、node/aux/buffer或拥有的EM载荷。
- begin暂停提交，只将未下交QUEUED转换为取消DONE；不回收INFLIGHT或DONE。真实
  node_free和Host take仍是唯一正常退休/结果消费边界，不释放原预留TXPD/EM池。
- `drain_quiescent` 必须token精确匹配、每槽FREE，且原生env+240/+252列表为空；
  两env都已经不存在也允许清理，单个缺失或非空返回BUSY，替换owner返回STALE。
  此查询不证明EEQ/RX/重组/应用静止，也不授权配置或安全状态安装。
- 普通resume/quiescent/close不能绕过持有的token。UPDATE恢复还检查当前live/
  security、原生列表及无介入STOP；普通pause会锁死该UPDATE的恢复权限。安全或
  状态失败保留租约，只有安全取消或实际完成后才释放；不恢复quota/nonce/计数器。
- `drain_end(...,0)`仅释放已FREE槽的互斥身份并保持暂停，不独自宣称原生队列或
  无线静止；调用者仍须先query。允许在无法继续运行时保留安全清理出口。

service_channel正常STOP禁止新PCM，持有STOP token，排空完成及任务回调，再query、
释放token并保持暂停。回调若长时间执行，使用新的本机时刻检查原2秒截止点，不能
用进入poll时的旧时间报告STOP成功；等于deadline也超时。没有延长原保护期限。
超时保持FAULT/旧资源直到真实退休；retire复用同一token处理迟到结果，再close。
若未来UPDATE持有该池，STOP不得抢夺或清零，原截止点仍有效；完整UPDATE取消/安装
服务尚未接入。正常START、无线参数和PCM时轴未改。

TX_DRAIN_SCOPE version1只在原退休/父连接静止后的任务出口，读取被冻结tx_final，
报告generation、started/ended/collisions/held。没有逐帧日志、新任务、堆分配或池
扩容。计数平衡只证明这些本地drain已释放，不是无线成功或整个ISO退休证明。

## 复现与验证工具

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --temporary-build --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_tx_drain_evidence
python3 tools/ws63_audio/tx_drain_evidence.py PCM_CAPTURE > NEW_REVIEW.json
python3 tools/ws63_audio/stack_audit.py BUILD NEW_STACK
```

Python3、既有CMake/Clang/SDK/binutils依赖不变。模型模拟原生设备，不是RF验收。
只读工具复用已有reset/PCM boot及map身份，要求安装manifest完整SHA与明确drain
版本1；旧日志缺行不自动通过。逐板核对唯一记录、owner、drain已完成及TX完整
collected/free2。原control-result不改，observation_pass不是PCM或M0～M5通过。

build_audio对实际ELF核对STOP→begin→finish、finish→take/query/end及retire→finish
再close的指令调用边；符号存在、数据伪指令、错函数或错序不通过。这是编译结构
证据，不是运行期CFG/IRQ/WCET或资源退休的完整证明。serial_flash会烧录/复位，
control_campaign会复位；本节其他命令不操作设备。正式工具输入/输出见README.txt。

## 保留的前期失败

host-tx-drain-20261113-r1的421项中3项失败，均来自新增慢回调用例错误地要求尚未
完成STOP的completed_result不是OK；它仍保存上一START结果。修正为先检查本次
channel_fault/仍inflight，真实退休后检查completed_result==TIMEOUT。没有修改生产
错误码或放宽期限。原失败源码、JUnit、日志保留；r2最终模型另存，不重写r1。

最终软件构建、静态预算、哈希及硬件范围待本阶段验证终态后追加。未验证候选
不得烧录；模型通过不代表正常更新、异常恢复、加密PCM或完整M0～M5通过。

## 最终软件结果

最终host-tx-drain-20261113-r2为421/421，大池pool-r2为422/422，ASan+UBSan；
832项Python工具测试通过。六个默认SDK及一个高SDU编译/链接候选全部exit0，330项
组件输入与两最终模型逐字节相同。高SDU只验证构建，不声明更大PCM已硬件支持。

全量工具r1发现旧ResponsePriority测试未向隔离AST命名空间注入coordinator_revisions。
用10f008cd未修改control_campaign独立复现同一NameError，证据prior-tool-fixture-
review日志；补真实helper并检查drain版本投影后r2全832通过。生产helper没有被
stub或删除，失败日志保留。

静态账：相对e082，ISO组件SRAM输入+92B、PCM+108B、SSAP+24B；PCM为105662B
（可写105634B），high148471B（可写148443B）另列，不混作整机RAM。代码/只读
ISO+1039/1041B、PCM+1091B、SSAP+0B、high+1089B，既有EM/媒体池与任务数不变。
selected OPEN默认2816B、high2864B，SSAP未链接；实际入口begin48/query16/end32、
finish16/work_media48/retire32B。不是相加的全栈/ROM/IRQ峰值或WCET上界。生产ELF
不含test-only drain序号注入函数；真实STOP及清理调用边审计通过。

固件SHA-256（全部build-tx-drain-*-20261113-r1）：

- build-tx-drain-iso-node1-20261113-r1: `356b7f49ef098e1874cc9c658fd6347c8288142b118c176b0caba2813caa71bf`
- build-tx-drain-iso-node2-20261113-r1: `55e91d6f09c5883ec3b0c95ae7b209296ce1a520ba14f95bae6300dce2b1a302`
- build-tx-drain-pcm320-node1-20261113-r1: `42cbfae5bb8df2d05ec58b2d3400617a4c0929a045744398a370ac44ec814662`
- build-tx-drain-pcm320-node2-20261113-r1: `2a616fd1ac3768d8b6aeee6d14300cc5d189b29f7d84caa0deec0736d2bd4ec9`
- build-tx-drain-ssap-node1-20261113-r1: `80ff85b3a41b775c2eb1e0099624eb648e3c84b516ddc99f3cc9c1c51ff3244e`
- build-tx-drain-ssap-node2-20261113-r1: `1573c507be63c313701f822a2623916c7412668cc034e59c92f7ec4214bb8bea`
- build-tx-drain-high-node1-20261113-r1: `3c922925b4dd60fde53ce077db328a0e165c7015c0b4053755d32a19367b2c67`

完整内存/栈、manifest校验、原命令及最终模型见tx-drain-software-review-r1.json、
tx-drain-build-commands-r1.json、tx-drain-high-build-command-r1.json与各stack-tx-drain
目录；原始固件/日志均在artifacts/ws63-audio。软件先提交再绑定已提交组件字节，
原dirty构建base_commit不重标。随后仅两角色空ISO→320B/10ms/60ms PCM→基础SSAP，
实际硬件结果另记；此处未将主机、静态或构建写成硬件通过。

## 1de4e639硬件：一轮空ISO通过，交换角色失败后停止

330项已提交组件字节绑定、5662/5662软件索引通过后，仅烧录授权两板，依次执行
control-tx-drain-iso-g301-20261113-r1与g305-r1，各45s完整采集。原始结果、UART、
flash/reset/hash及原命令保留；没有使用high镜像，没有改变无线/媒体参数。

G301/T305：原控制PASS，plan、首事件身份/live图、首8、whole reservation、后续
转换和实际readback完整；每端106次normal END且next=settled106，残留0，资源门槛
通过。仅空ISO，不是实际STOP drain、PCM或AUTO硬件通过。

G305/T301：原FAIL，独立map/整体EEQ观察也FAIL。两端plan相同、首事件counter0/
revision1/effective34400/live SED 0000fcffffffffffff0f一致，无已知reservation跨界。
T301只保存1次事件后fault=-11/AUDIO_E_DATA，G305随后3次事件后fault=-3/STATE；
首8不足，live_map_evidence_complete=false。不能凭首图相同放行或称为验收器误报。
原CHANNEL_MAP_FAULT stage0、counter_fault0，不能将此DATA写成首map拒绝。

两端SERVICE_CHANNEL_FAULT_RETIRED报告父连接已断、native/tx/rx/关联/队列/TXPD/
buffer占用均0；EEQ各3/1条normal END已结算，active/pending/completed0。这些是
已输出的特定资源证据，不补齐原正常生命周期/全层清理判据，更不把故障改成功。
自动门禁停止，后续PCM320、基础SSAP及新STOP drain硬件分支均未执行；未再次复位。
不将上阶段e082 PCM结果记到1de4，不以重新刷成功样本覆盖本FAIL。

当前可疑入口为sync_acquired的原生校验；其DATA可来自SED/调度缺失、fine>=125、
pending window或instant差。现有stage0不能确定是哪一项，也不能完全排除其他
内存破坏。实际ELF和固定原库证实原生connection_established使用125-RXrawfine，
有可能产生边界125，但未采到本轮失败时对应字段，**不能据此认定本轮就是fine125**。
本轮没有放宽fine、改变40us补偿、窗口或任何安装准入。追加固定首次acquisition
失败快照作为后续独立里程碑，仅补原因证据，不能从回收快照猜原env值。

只读tx-drain-hardware-failure-review-r1.json重新解析两原控制/map/EEQ JSON一致，
原PASS/FAIL均保留，软件索引仍5662/5662。原始硬件封存见tx-drain-hardware-
evidence-20261113-r1/index.json；其中包含失败及自动停止的tail命令。完整M0～M5
保持ACTIVE，当前优先定位T acquisition失败，未授权以降低验收要求继续PCM。

## 后续47cbe660：正常STOP真实分支已短测

前述1de4 FAIL不改。06ff取证保留19/20及父链失败；按本机ABI修复独立fine表示
边界后，47cbe660先完成两角色空ISO严格首8/live/readback/EEQ/资源门槛，再做
两角色320B/10ms/60ms PCM。四端TX_DRAIN_SCOPE均started=ended1、collision/held0；
合计1210节点安全返回并Host收集、free2、queued/inflight/done0，实际正常STOP
独占路径通过。不是空口ACK，全部1210结果仍UNCONFIRMED；两原PCM总FAIL保留。
正式回调1200、消费1182、补零0、18回调后STOP取消及10service STOP单列。
各源约3秒，不是持续45s/长期/反复软件重启或UPDATE drain的硬件覆盖。
命令、镜像SHA、完整原始结果和独立重放见acquisition-time-normalization.md及
artifacts/ws63-audio/acquisition-normalize-hardware-review-r1.json。
fine125硬件正例未出现，历史DATA不归因，完整M0～M5/AUTO继续ACTIVE。
