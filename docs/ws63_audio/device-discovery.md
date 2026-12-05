## Hi3372 实板发现的判据（2026-12-05）

T/XS 30003 V1.1.0 第12章允许音频服务端广播公开信息。采用表89时，0x03 字段
含 0x0606 和三个 32 位用途位图。缺少表89时，扫描仍可观察 0605/0606 服务列表；
服务能力和方向需要连接后读取。WS63 的 D1a 保留这种结构有效的记录，
设备选择策略仍要求两种服务和相容的用途位。扫描结束时仅输出四个槽内、仍在
2 秒有效期的记录。原始 UART 保留计数和有效载荷，可分别检查启停、截断和溢出。

本机 Hi3372 headset SDK 的 `usb_dli_dongle`、`demo_bmic_tx`、`demo_bmic_rx`
三份 `libsle_service.a` SHA-256 均为
`cb8a73d394ad5ac1887560516f8ca447db61ebcc5a8e4fbe4b14f8d4afd01e7d`。
其中 `ssf_discovery.c.obj:sle_announce_get_data` 的重定位引用了部分标准服务、
短名、全名及厂商字段的构造器。`ssf_announce_config_part_standard_service`
输出 `07 04 05 06 06 06`。这些指令说明该库可以构造哪些信息。目标板所装固件、
广播状态、实际发送字节和地址需分别取得证据；现场发现的名称或相似服务列表
不能唯一标识方格电子实板。对象、反汇编及原标准索引见
`artifacts/ws63-audio/device-info-reference-20261114-r1/`。

`tools/ws63_audio/discovery_evidence.py SELECTED.uart.bin --scanner-uart` 可独立
解析 D1a 单扫描端的一次启动，包括没有用途位图或未被选中的设备。可传
`--peer-address` 查对来自独立来源的公有地址，六字节顺序与 SDK 日志相同。
请分别保存 UART、复位边界及固件身份；观察器只验证传入窗口。旧扫描 301、305
的两个已封存窗口回放分别为 50 和 45 份 SDK 报告。这两组数据来自原 WS63 实验。
用途与服务信息用于后续标准 SSAP 查询；正式 PCM 互通仍须独立的能力协商和接收回调。

## 接续正式PCM回归的边界

查询专项2角色通过后，共享SSAP同槽修复已回到固定对端320B/10ms正式PCM，两角色
各30次转交/48条TM、无溢出或遗留。两轮原质量仍FAIL；第二轮还有1个core partial
导致原汇总丢项，独立事实与原FAIL并列，详[SSAP记录](ssap-prebind-owner.txt)。
这不是“通用发现后自动配置PCM”通过；选中地址的鉴权/D2/配置衔接继续未完成。

## 查询证据完整性封存

2026-11-23 查询节点封存：两种物理映射的query专项均通过；完整应用串行2000kHz
只读回验305/node1共1576960B、301/node2共1572864B（含各自擦除填充）逐字节匹配，
读前/后CPU均running，无reset/halt/write。5331文件396372677B封存索引SHA-256：
35a536b6c5fffd3c5c4177139848d68b6639aa9116279d5990a0c9f6a313a29e
artifacts/ws63-audio/ssap-server-output-hardware-20261123-r1/evidence-index.json，
verify_evidence全匹配。包含v3交换失败和v4两轮、首次链接审计失败/修正及源数量更正；
旧6288文件封存不变。复核命令：
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/ssap-server-output-hardware-20261123-r1/evidence-index.json
当前保留query固件G/client305=node1、T/server301=node2；接续同参数正式PCM回归。
本节点源/RF均0，无PCM/配对/第三方通过声明，M0～M5及高目标/AUTO继续ACTIVE。

## 2026-11-23 两角色正式查询实板接续

2026-11-23 最新接续（此前同日状态作为历史保留）：生产f4cd0eae、冻结87f422bc，
标准发现/已知对端SSAP查询固定两角色2/2完成，无重试。client301/server305、物理交换
各40.038856/40.162374s UART观察，PCM源0、RF CRC0、唯一TX/RF/RX关联0。每端每轮
均读到8项/92B属性，独立交集为16kHz/LE16/mono/320B/10ms；各24次同槽转交、三处
overflow计数0，TM queued/delivered每端首轮33/33、第二轮32/32，无丢弃/拒绝。
两轮所有父/派生消息、SSAP/watch/LLCP/native env/HCI/连接pending归零，CPU恢复。
独立query专项通过；旧aggregate的配置/PCM/父时钟等未执行门槛仍FAIL，不删除检查。
证据ssap-server-output-hardware-20261123-r1/{matrix-plan,query-01,query-02,
hardware-closeout}.json。旧same-slot v3首PASS/交换FAIL及更早QUEUE_FULL均不改。
活动父连接中的server DISC/handoff输出已推迟到实际退休，记录发生/输出时刻分离；
只减少这一路阻塞输出，并非证明原溢出唯一成因或所有Host等待已解决。

相关实际C消毒器8项/工具27项及最终两SDK分别通过。源快照准确为486 C/H，自
3c27153f新增两测试输入后由484增加；此前个别说明误标484，完整实际blob循环与
矩阵均为486。更正依据source-count-correction.json，旧封存和原始失败不改。
本节点尚无新正式PCM。下一先回到相同参数的320B/10ms正式周期PCM验证共享SSAP
修复，再接已选地址的鉴权/D2/配置会话；不删除发现/PCM互斥来冒充完成衔接。
通用incoming/历史绑定、标准空口责任、第三方、安全恢复、校准时延、高格式低时延、
AUTO和M0～M5继续ACTIVE未完成；2fe75027正式PCM质量FAIL与全部历史分账保留。
301/305应用保留候选已授权；309/E310本批未操作。最终完整映像回读及封存另记录。

2026-11-23 本节点封存/状态：结果提交513bb75c，生产候选0bf11df9；fixed r2仅第1槽
(client301/server305)实际通信，40.184037s观察、0PCM源/0RF/0唯一RF包关联，整轮FAIL，
第2槽未执行。发现/真实parent/radio terminal+remove交接有证，SSAP能力查询因共享
四槽嵌套转交耗尽未完成，不构成发现后PCM或第三方通过。5控制/平台C、原nativeSSAP
模型及24工具通过；单独KNOWN_FAILURE反例重现QUEUE_FULL，不是修复通过。
两端失败退休/只读native/watch/HCI点检通过并恢复CPU。当前保留client301/server305
query候选；301完整1572864B应用+擦除填充回读匹配，305SWD parity错误只得110592B
匹配前缀，完整r3回读未完成。该readback工具CPU_running=false指缺证，不是停机；
随后串行只读status确认两板running，未做大读或通信重试。309/E310未操作。

原始证据统一index覆盖6288文件469400222B，SHA-256：
2e34b49b39eba9345ba0438e9d639284af9dba3d2e1e706288e29db3a9be81c3
路径artifacts/ws63-audio/device-server-hardware-20261123-r2/evidence-index.json，
verify_evidence完整通过。复现只读完整性：
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/device-server-hardware-20261123-r2/evidence-index.json
历史FAIL、首次capture拒绝/watch遗留、完整读回失败均保留；不在封存目录重新执行
烧写/campaign/快照driver。formal --query-campaign对真实FAIL应继续返回失败。
最后工作树仅原.gitignore与20个tools/iso_probe未提交，.gitignore SHA仍
23be603409606b4f336fab984ade6214ad5880054b078257c8bb4dac3cfc2581；未推送/改历史。
下个具体实现是TM所有权两阶段转交，非扩池/移r1/放宽准入；本批停止不补跑。
原PCM质量/高格式低时延/AUTO/安全恢复/普通SLE/第三方/长测/M0～M5继续ACTIVE。

## 2026-11-23 有界实板结果与SSAP转交缺口

2026-11-23 接续标准广播已知对端：生产代码0bf11df9（此前3c27153f、1b35049b；采集
6ba8e329、固定矩阵bb514429）。两种query SDK r3构建/各484 C/H核验通过，普通PCM
原判据不改。r1两次烧写后采集在复位前因scope契约拒绝，0通信轮次；305无连接但
watch未退休的原点读FAIL保留。新增只在失败/从未建链/真实radio remove/空队列时
进入既有native/HCI/peer/property/watch退休的守卫；该新未建链超时分支实板尚未独立
触发，不能拿随后已连接再断链的退休当成它已验证。

修复后r2完成且仅完成第1槽：client301/server305，实际UART观察40.184037s、PCM源0、
RF0。标准28B广播+11B扫描响应被TLV识别/选中，双端真实CONNECTED，server实际
enable1/terminal1/remove1、同代已知父交接成立。随后server prebind_ingress=-6
(QUEUE_FULL)、client prehost_parent_down，交换信息status=2，未BOUND/未读到对端
音频能力，未配置/IOB/PCM。整轮FAIL，第二槽未执行，无通信重试。
两端PARTIAL_CONTROL_RETIRED和只读点检确认watch/SSAP/LLCP/native env/父链/HCI/
连接pending归零、CPU恢复；没有ISO创建，不能将未用的credit/TXPD说成已媒体回收。

服务端同轮点读：queue_overflow1、native_queued0、tm_queued5=delivered2+discarded3、
tm_rejected0；client overflow0/native queued1=delivered1、TM4全交付。这与源码三处
QUEUE_FULL赋值对照，将server异常收窄到未bound时的native_enqueue共享槽耗尽，而非
TM入口拒绝或应用core RX队列。实际C可复现4个TM占满时，第一个原消费者回调还未归还
本槽，借用indication转交又申请槽导致QUEUE_FULL；模型原TM消费者仍是夹具，不证明
硬件每个内部包/精确队满时刻。已有native_ssap_abi_model通过；新增已知失败反例也
按“重现缺陷”通过，不能写成修复或交付通过。相关C控制/平台5项、工具24项仍通过。

下一节点先修复原唯一SSAP owner的两阶段转交/退休与重入边界，保留代次/取消/消息和
buffer唯一所有者；不得扩队列或提前回收正在原消费者栈上的槽。广播/交接打印带来
已知阻塞风险，但本轮不能只归因打印；若移至退休输出，需保留实际发生时间与输出
时间的区分和历史v1观察。新候选另行冻结有限两板矩阵，不补跑本批已停止的第2槽。
完成能力查询后才接所选地址的鉴权/D2/配置，不能删互斥guard冒充发现后PCM通过。

保留2fe75027两角色正式PCM的原质量FAIL：2394生成、1279正式=消费、1098补零及895
EXPIRED/119CLOCK_SAMPLE等分账不改。高格式低时延、AUTO、标准IOB封装/RF/第三方、
安全恢复/普通SLE/长测及M0～M5均未完成，goal ACTIVE。当前301/305保留失败但已退休
的0bf query候选，309/E310本轮未操作。证据device-server-hardware-20261123-r{1,2}
及device-server-software-20261123-r1；完整固件回读/封存结果下文接续。

只读复现：`python3 tools/ws63_audio/discovery_evidence.py
artifacts/ws63-audio/control-device-server-01-client301-20261123-r2 --query-campaign`应返回
失败（原reset窗口含FAIL），不得隐藏。hardware目录independent-01保留带失败标记的
逐板boot选择、原始/选定UART SHA与完整失败检查。原aggregate control-result.json仍
false；没有新PCM源，不把40s观察写成持续流。

```sh
CCACHE_DISABLE=1 cmake --build /tmp/ws63-normal-stop-clang --target test_native_ssap --parallel 2
ASAN_OPTIONS=detect_leaks=1 ctest --test-dir /tmp/ws63-normal-stop-clang --output-on-failure -R '^native_ssap_(abi_model|known_tm_handoff_exhaustion)$'
```
后一个是明确的**已知失败反例**：断言预期QUEUE_FULL且随后安全释放，不是正常交付
成功用例。没有修改生产SSAP池/credit、载荷、r1、缓存或无线参数；完整修复仍待实现。

继续冻结r2有限两槽，固件0bf11df9/client+server r3，采集入口6ba8e329的显式query
模式；实际采集准入函数对真实SDK元数据的model-stop已到达Session，未开UART/复位。
两份SDK完整清单/484源文件核对通过，具体hash见已更新device-server-query.json。
r1两板完整应用读回匹配；有界点读另确认全部16个native env、GLE parent链表、SSAP/
LLCP及HCI/连接pending为0并恢复CPU，所以允许已有授权下诊断nRESET/烧写修复候选。
305 watch元数据仍1、原owner_quiet=false不消除，未在旧固件中强行释放。一次性
native预检driver末行沿用owners_quiet=true误标签已在独立interpretation.json纠正；
依据逐板native_reset_safe/retained_watch原始字段，不能据那行宣称watch退休。
r2仍每物理角色一轮/40s观察/0PCM源/0RF/0retry，首真实控制/观察/退休失败停止。

首批r1收尾的实际点读：两板应用逐字节回读匹配并恢复CPU；301 stage99、watch0、
SSAP/LLCP为空。305 stage99、无连接、native_pending/count/link/LLCP均0，但watch与
bindings[0].watching仍1，故原严格owner_quiet=false，保留完整失败，不写“资源全回收”。
这说明保留的预绑定元数据未退休，不等于已证明有活动TXPD、堆泄漏或空口故障。
直接源码原因：retire_prehost_control只由stage99 && down调用；从未建链无法产生
DISCONNECTED，server15s广播结束后parent等待失败进入99，因而不进入watch正常退休。

修正仅DEVICE_SERVER：独立radio_retired证明真实remove、QUIET、空复制队列、无控制
溢出/陌生连接记录；即使原尝试已失败也只证明radio退休，原fault不清除。仅在99、
从未seen/down、mailbox无连接/断链、无bound/attempt_acquired/PCM附着时，允许进入
原retire_prehost_control，仍执行native connection、HCI、peer absence、属性及watch
quiescence全部复核。没有伪造DISCONNECTED、强制清零、放宽已建立连接的退休或重开。
实际C五项及24工具通过；完整SDK/真实执行另验，旧失败不改。

实际烧写首批记录：client301/server305两次应用烧写均exit0，但旧采集器在任何
capture nRESET/UART打开前拒绝：matching explicit frame contract records required。
原因是query镜像保留编译的radio_frame/buffer版本1，而service_channel_audit=false
正确表示未安装媒体；旧普通PCM admission要求该字段true。原失败/两次烧写日志保留，
该批0个带reset边界通信轮次、0PCM源/0RF，第二槽未执行，不称通信已通过。

新增显式--discovery-query-capture，仅接纳typed DEVICE_CONNECT2/node1 + DEVICE_SERVER1/
node2、真实peer-discovery-only、媒体/安全/更新/源实验关闭；继续实际构建哈希和原
nRESET/UART所有权边界。普通campaign_profile及PCM验收完全不改。独立--query-campaign
核对实际选择的广播字节/地址、两端真实parent/能力查询/断开，仍full_acceptance=false。
本次只是采集准入修正，不把原拒绝消除或把未执行写成通过；先重新冻结有限采集槽。

两份修复SDK基于1b35049b已完成，清单分别1074/1077项，组件C/H各484个与提交逐字节
一致；实际静态call-site client22/server21均通过（不是运行证明）。冻结配置
`tools/ws63_audio/configs/device-server-query.json`：301 client/305 server、再交换各一轮，
40s UART观察，0PCM源/0RF/0retry，首flash/reset/control/独立观察失败停止。
服务端signed SHA7bdbca9e745f2ba05887b73901a0dffd218f5248e758838796a7d1f17960dd9f，
客户端身份见冻结JSON。预检原2fe装机301/305全部native资源静止并恢复CPU；没有强制
清零或把旧质量FAIL改写。只有实际执行收据才计入本批硬件结果。

烧写前审查补充：首版两份SDK已构建/清单通过但未烧写；发现公共END后node2仍会
再次直接stop/remove，和新radio owner的真实remove重复。仅DEVICE_SERVER编译分支
取消这两次SDK调用，普通固定对端不变；新增实际SDK无第二radio owner call-site检查。
首版SDK/原计划保留为未执行，重新冻结修复候选后才进行实板，不把发现静态问题写成
硬件失败或完成。软件仍5项实际C/22工具；原五项完整poll仍不在主机fixture执行范围。

## 2026-11-23 标准广播的已知对端服务端（实现候选，实板未执行）

承接730866eb/c175be00候选请求发布修复，当前增加显式DEVICE_SERVER版本1，
只允许node2、DEVICE_DISCOVERY+PEER_DISCOVERY、基线ready-gate。客户端仍DEVICE_CONNECT
版本2。普通固定对端/PCM及radio-only入口保留；未开放任意新设备、配对/历史、鉴权
或发现后CONFIGURE/OPEN/PCM。用户已授权301/305/309应用烧写并可保留候选，本轮计划
仅301/305，不涉及其他设备或启动器、校准、直接NV、eFuse。

唯一owner仍ws63_device_discovery，沿用D0有界0605/0606部分服务表与表89编码、8条复制
消息FIFO和原Host工作任务。server在广播前watch已知026300000001；必须真实START
发布后才接纳匹配CONNECTED。回调只复制/通知，不在ISR打印。实际enable、terminal、
remove回调及空队列/无溢出/未取消共同构成radio栅栏；同一IRQ排除快照复核仍存活
父连接、句柄、地址及generation，再交给原SSAP查询路径。API返回不代替完成回调。
陌生/提前/错句柄事件仍故障，真实匹配DISCONNECTED即使已有故障也交给原清理。

server广播run=15s仅为本地等待策略，不是音频缓存或标准定时器；连接自然终止广播后
应提前完成。新AUDIODISC SCOPE version3/no_connect=0与legacy radio-only v1及client v2
分开，观察器server_board独立检验，不能把旧radio-only检查放宽为连接成功。必须保留
真实terminal和remove证据；无证或不合本机回调顺序时先失败、保存现场再修复。
DEVICE_SERVER_HANDOFF记录known_peer_only=1，scope明确不证明鉴权或PCM。

实际C五项ASan/UBSan/LSan通过（2项新，3项回归），22项Python通过（4项server新增）。
app helper/callback是真实C，但完整control poll、SDK radio、native SSAP仍为夹具，
不能写成实板完成。初次fixture误写node2 const pcm_peer的编译错误已保留，改为使用
实际常量，无生产代码绕过。证据artifacts/ws63-audio/device-server-software-20261123-r1。
构建/硬件尚未执行，阶段结束另记实际结果，不替换原PCM质量FAIL、高格式低时延、
AUTO、安全恢复、普通SLE及M0～M5未完成状态。

无设备软件复现：
```sh
CCACHE_DISABLE=1 cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-normal-stop-clang
CCACHE_DISABLE=1 cmake --build /tmp/ws63-normal-stop-clang --target test_device_server_control test_device_discovery_server test_device_connect_control test_device_discovery_selection test_device_discovery_platform --parallel 2
ASAN_OPTIONS=detect_leaks=1 ctest --test-dir /tmp/ws63-normal-stop-clang --output-on-failure -R '^(known_peer_server_actual_control_handoff|sdk_standard_server_request_terminal_remove_fence|candidate_connection_actual_control_helper_and_callback|sdk_stopped_scan_candidate_identity_and_freshness|sdk_discovery_copy_enable_disable_remove_and_pressure)$'
PYTHONPATH=tools/ws63_audio python3 -m unittest test_device_server_evidence test_device_connect_evidence test_discovery_evidence test_peer_discovery_evidence
```
现有目录Clang/AUDIO_SANITIZERS=ON；新环境依上级README配置。工具读日志命令：
`python3 tools/ws63_audio/discovery_evidence.py LOG --server-uart`，仅只读，不推断reset来源。
硬件使用前须SDK静态call-site/身份、真实reset选择、独立对端地址与收尾检查。

## 2026-11-23 候选连接的真实请求发布边界

接c3ad656e，启动时只有原.gitignore和20项iso_probe改动，无活动音频/构建/SDR进程。
复用D1b1唯一发现/连接/SSAP所有者，不重开扫描或放开PCM混合构建。D1b1仍只到候选
连接与能力查询；通用incoming server、配对/历史、同栈重开及通用发现后的正式PCM
尚未完成，不能把本次守卫修复称作这些功能已打通。

直接缺陷：audio_control.c::connection以phase>=3认定回调属于本次请求。phase3包括
prebind完成后仍在候选校验的阶段，此时sle_connect_remote_device尚未调用；phase5
却表示SDK已经同步拒绝。相同地址在这两处都可能误入parent_seen、普通连接mailbox和
属性连接元数据。地址匹配不是请求身份，也不能拿SDK拒绝后的回调证明请求成功。

修复保持单次请求、原TTL/代次/peer watch和回收边界：

- 在现有静态attempt中增加requesting标量，只覆盖实际SDK调用窗口；设置/清除与phase
  在IRQ排除内发布，SDK本身仍在锁外。重入request helper在入口即拒绝，不重新验证、
  改写原request_us或重复发请求。
- CONNECTED仅在phase4，或phase3且requesting时进入既有有界回调处理。校验期间及
  同步拒绝之后的同地址CONNECTED锁存STATE，沿原发现异常通知路径报告，不发布普通
  SSAP连接元数据；校验后最终发布守卫再次检查异常，禁止已知异常后的连接请求。
- SDK调用中重入的合法回调仍可复制真实事实，但device_connect_parent只有在SDK接受
  返回并发布phase4后才允许交接。若调用中出现断链或SDK随后拒绝，保留回调/mailbox/
  watch事实供原故障清理，不伪报父连接完成或清零资源。不证明异常物理连接已退休。

没有新增队列、PCM缓存、扫描/协议所有者、无线报文、逐帧日志或ISR应用逻辑；D1b1
成功记录schema仍version2，普通固定对端/PCM编译分支不改变。后续D1→D2/安全→PCM
必须继续处理正常server广播终止/父连接交接、已选地址鉴权与配置所有者、取消和真正
资源静止；不能只删除现有互斥编译条件就启用。

软件证据在artifacts/ws63-audio/device-connect-publication-software-20261123-r1：
旧实际C在pre-request反例断言失败(exit134)，修复后3项相关实际C ASan/UBSan/LSan
通过；含SDK调用中重入、重入请求零副作用、SDK拒绝、调用中断链、拒绝后迟到、错
地址/句柄和原TTL/队列/所有权回归。原生SDK、完整control poll和radio仍是夹具边界。
18工具测试通过；初次只读ccache构建失败及误写测试模块名的ImportError均保存，
改为禁用cache/正确已有模块后验证，未放宽源码或验收器。SDK/实板另记，不冒充通过。

软件提交c175be00后，两种node1 SDK已串行完成：候选客户端30.102s、普通PCM关闭入口
对照97.242s，exit0。每份484个组件C/H与该提交blob逐字节匹配；清单分别1074/1186
文件独立通过。候选连接原21个真实call-site检查通过，但不是新守卫各分支的硬件
执行证明。客户端signed1572672B SHA-256
2bde6e4584a27587dab80e0d77ddba4b507a50987fe155ac1a2560b2f6e498db；PCM对照1750016B
SHA cd30f1d87285fac3c1773df218eec2ed4c61f177f5690522042f87f19ae35e01，**逐字节等于**
上一实板2fe75027 node1镜像。没有重建node2或将“两种SDK”写成两角色新实板。

本阶段新硬件/RF轮次均0，最后核实的装机仍G301/node2、T305/node1的2fe75027，未做
新的live设备读回。新客户端暂不烧录：普通PCM广播端仍仅名称，不是D1标准候选；D1
radio-only广播端又明确把连接视作实验异常，不能充当正常SSAP/音频server。最小解除
条件是复用D0/D1单owner完成正常server广播终止→父连接交接，再组合已选地址鉴权与
D2/配置会话；有这些源码/入口工作可继续，不是等待用户授权或把goal标记blocked。
直接去掉当前编译互斥、把API接受或模型回调写成已通过PCM均不允许。

device-connect-publication-sdk-20261123-r1保存进程终态、SDK-closeout.json/具体就绪缺口、
两次构建身份、旧C最小反例及既有实板时间复核输入。统一封存2323文件180744514B，
evidence-index.json SHA-256
3c1b4d87ecbd709b363014ebde31b13d94258bcd81f65d4c28bd987b5e26cf26；旧core-dispatch
7265文件索引再次完整通过，原FAIL未改。只读完整性复现：

```sh
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/device-connect-publication-sdk-20261123-r1/evidence-index.json
```

要复现旧C反例，使用c175be00对应头文件/Clang/LSan环境，先把上述software目录复制到
全新/tmp目录，再运行副本reproduce-old.py；不要在封存目录内重新编译。该脚本归档
flags/link/core库，期望旧C SIGABRT并保存exit−6；不是修复后的通过测试。首次脚本
找不到临时compile_commands的失败也保留，随后使用已保存flags/link且归档core库后
重现。index方法中的commands是封存前执行记录，不能据此改写已封存输入。

```sh
CCACHE_DISABLE=1 cmake --build /tmp/ws63-normal-stop-clang --target test_device_connect_control test_device_discovery_selection test_device_discovery_platform --parallel 2
ASAN_OPTIONS=detect_leaks=1 ctest --test-dir /tmp/ws63-normal-stop-clang --output-on-failure -R '^(candidate_connection_actual_control_helper_and_callback|sdk_stopped_scan_candidate_identity_and_freshness|sdk_discovery_copy_enable_disable_remove_and_pressure)$'
PYTHONPATH=tools/ws63_audio python3 -m unittest test_device_connect_evidence test_discovery_evidence test_peer_discovery_evidence
```

构建目录使用现有AUDIO_SANITIZERS=ON、clang配置；无目录时按上级README/test_host配置。
以上命令无设备操作。最后核实装机2fe75027的两角色原质量FAIL、RF/校准时延/高格式低
时延/AUTO/安全恢复/SLE/长测及M0～M5仍未完成；本次没有将发现竞态合并为PCM迟到根因。

历史范围接续：16b2c50d的单对单无压缩PCM范围矩阵仍为当前契约，goal ACTIVE。
171c4385的两角色有限MEDIA phase/正式应用返回/STOP/退休专项证据见
[native-update-install.md](native-update-install.md)；它不证明标准发现、第三方、单向、
历史设备持久化或安全恢复已完成。保留已有D0/D1及固定对端回归，不重做已完成验证；
本文件各待办和范围调整/延期保持，高stereo5ms双向加密及业务AUTO未发布为支持能力。

## 2026-11-15 范围与当前安全边界

16b2c50d的单对单无压缩PCM范围矩阵继续有效，当前goal仍ACTIVE。ac7四轮
EMPTY/所选320B真实回归已保存，9ad新增MEDIA选图witness仅G301/T305一轮专项
闭合；整轮仍FAIL、未角色交换，不新增发现/配对历史持久化/第三方能力声明。
STOP正常尾帧与故障取消仍分开验收；最新证据和纠正说明见
[native-update-install.md](native-update-install.md)。高stereo5ms双向加密/AUTO及
未修订M0～M5不缩减；D0/D1/D2已完成项不重做，通用候选连接/安全历史仍待完成。

2026-11-14 3acd默认入口兼容复验：所选peer两种G/T实际重读、媒体/AP交接、
正式797/消费797及35尾帧专项通过；原总FAIL、818 TX UNCONFIRMED、13队前UNKNOWN
及8服务STOP计数差额、2native错保留。无新通用连接/配对/持久化/第三方或D1/D2
完成；当前范围合同不变。空ISO0x25/26正向尚未执行，详native-update-install.md。

## 2026-11-14 e5c90795共享原生路径兼容增量

D2b2c发现/配置实现未变；新原生period-only hooks默认未armed，完整0x25/26 owner
尚未注册。两角色所选320B10ms入口的实际媒体/配置前重读/配置后AP读回、map/EEQ、
同通道reSTART/STOP/最终退休复验通过：799正式交付/消费、39/39已交付尾帧排空、
818 TX安全退休/credit2，内容/重复/ISR回调/补零/原生错0。仍原两轮总FAIL和全部
TX UNCONFIRMED；19差额仅汇总分为11入队前UNKNOWN+8服务层STOP，不是逐帧结案。
8段源实际0.990～1.060s，45s是观察窗口；Host64阶段最高3400/8192B非完整上界。
另空ISO/基本SSAP两角色原判据通过。281文件SHA索引和固件绑定见
native-period-hardware-20261114-r1及[native-period-program.md](native-period-program.md)。
这是同一固定ACB/应用角色/真实对称AP布局的兼容检查，不新增发现/能力/安全或
第三方支持，也不能算实际无线更新/AUTO。下方f2b98f0a结果按原固件范围保留。

## 2026-11-14 D2b2c：配置前真实重读，两种G/T有限实板结果

固件f2b98f0a2358d5bf2bdd623c7c3d7bda17afed32，使用下方软件节两个所选签名镜像
240c51ed…fd82 / b19227be…82fd。上一轮8f55已正常退休后，依次G301/T305与
G305/T301各1轮，均终态；没有活动实验被打断。软件及所有旧硬件FAIL保留，goal
仍ACTIVE。新门禁不是完整数据库/安全刷新、第三方互通、AUTO或M0～M5通过。

- 配置客户端每轮先实际重读106f=01，再按原发现句柄重读8属性/92B，共9次读；
  两轮作业墙钟219449us、219557us，固定1s预算内，公共gen1/token2匹配，job=1。
  原初始8属性/92B与独立媒体读取均仍存在，没有以缓存或伪造服务响应代替重读。
  两端实际仍AP1/2/媒体1，不证明不同第三方布局或真实属性变化负例；后者目前
  只有主机模型，服务拓扑/操作权限及安全epoch变化仍待正常重新发现/授权。
- 随后真实本地/远端CONFIGURE及响应、两次所选AP各74B读回完成；作业墙钟
  118292us、118388us。服务器没有发出远端CONFIGURE，因此prepare与readback作业
  都为未使用，不虚构另一客户端。上述时间是同板任务请求/验证墙钟，含等待和
  抢占，不是空口事务、纯CPU时间或源生成到消费的端到端时延。
- G301/T305正式回调/消费193+198，G305/T301为197+200，合计788/788，正式应用
  内容、重复和ISR回调错误0。源产生/接受814，提交拒绝0；仍6补零、8native错误
  （首轮5+3、次轮0+0）。不能把跨方向总差额命名无线丢失，补零/native/STOP入口
  缺口仍未逐帧闭合，也不能凭两轮原值较旧数值变化宣称质量改善。
- 8个STOP窗口36/36已交付尾帧按原绝对轴排空，无尾帧取消/过期；同native通道
  两次START、首STOP保留关联，最终RELEASE。最大本地消费due偏差9151us，不是
  严格按时或校准E2E通过，历史T301过期/取消证据不删除。
- 814提交=returned=collected；最终TX queued/inflight/done=0、free/credit=2，
  公开TX/RX/native RX占用0，SDK通知/SSAP/HCI/LLCP正常退休。814 TX仍UNCONFIRMED，
  资源退休不是空口成功/失败。严格首事件map及EEQ/drain/tail专项观察两轮通过。
- Host8KiB栈四板端阶段实测最高3400/3540/3400/3400B，overflow0，64条阶段记录；
  覆盖本轮正常配置/OPEN/START/运行/STOP/RELEASE，不是所有安全/故障/IRQ/ROM峰值。

8段实际源首末生成跨度0.989719～1.029941s，45s仍只是每轮观察窗口；未做1h/24h、
>=99.9%按期限交付/消费、校准E2E、安全或第三方验收。两轮原control总FAIL及每板
17项失败保留：固定发现/单流/日志顺序假设与实际补零、TX未知、源时间语义分账，
不调整原检查或用专项True覆盖总体False。新的typed重读观察均来自本候选实际UART，
不追认旧version0固件通过；本轮没有改变缓存/r1/2ms/credit/无线参数。

control-peer-prepare-g301-20261114-r1、control-peer-prepare-g305-20261114-r1保存
完整UART、held-reset/唯一BOOT、烧录/捕获命令、固件哈希、原FAIL及五种独立报告。
peer-prepare-hardware-20261114-r1/summary.json、index.json、verification.json及
提交后release-binding汇总，108文件SHA复核通过。只读复现使用下方五种observer
命令，将目录换为control-peer-prepare-g301/g305-20261114-r1；新的配置前值语义由
peer_session_evidence自动按匹配的peer_prepare_version1核查。原始前缀、失败和
旧报告均未覆盖，不能把只读复核算成重新运行硬件。

继续能力/拓扑/安全失效的正常刷新与通用候选连接/配对历史/catalog、单向/独立
应用角色；实际native参数更新/readback/AUTO、故障/安全/普通SLE、补零归因与长测
仍未完成。保留已批准高目标，320B基线不替代48k24双声道双向加密及低时延验收。

## 以下为D2b2c软件阶段快照（不覆盖上方新增实板结果）

## 2026-11-14 D2b2c：每笔CONFIGURE前重读当前值（软件里程碑）

接续faa96208，开始前只有原有.gitignore/.agents/openspec/及20项iso_probe文件，
无活动WS63构建/采集；旧8f55实板791帧/37尾帧、全部FAIL和证据不变。goal ACTIVE。
直接源码缺口：原发现快照只有父generation/本地revision约束，配置后有AP读回，
但配置前会继续用旧AP/组/codec/用途及媒体ID。现在仅--peer-session增加明确的
peer_prepare_version1；原普通与非媒体入口保持分离。新候选尚未烧录。

实际路径是同一正式协调器的CONFIGURE → session_peer_prepare → 原唯一SSAP
client/Host任务 → 106f重读 → 原发现元数据中的必读AP/组/能力/用途逐项重读 →
共同PCM选择器重算交集/身份 → 原本地及远端CONFIGURE → 实际响应 → 原配置后AP
读回 → CONFIGURE完成。服务器不发配置请求，因此使用自身真实入站配置准入，
不虚构另一笔远端重读。期间不OPEN、不安装媒体资源或改变PCM载荷。

- 一笔作业严格绑定父generation、本地选择revision、公共操作generation/token与
  当前已选format/媒体身份；同笔poll不重发/续期，新操作重新读取，旧token/代次
  不能复用完成结果。原公共操作期限不变，作业有固定1s本地预算，quiet等待后再
  取新鲜TCXO核对。1s不是标准容差、能力TTL或可靠Host最坏响应界。
- 必读值进入一个私有固定core-cache工作区，复用原32属性/128B值/1KiB arena限制
  和现有解析器；原发现缓存不覆盖，失败不发布部分新身份。只允许当前值仍选择
  相同AP/组/实际句柄并支持本请求；能力可语义兼容而不逐字节相等。媒体ID变化、
  引用变化、错误长度/状态、容量/用途不再支持均拒绝；已占用AP为BUSY，在原预算
  内等待而不擅自夺占。失败/取消仍保持pending/缓存，真实断开及SDK quiet后才退休。
- 这不是完整数据库rediscovery：只重读原来发现的句柄/元数据，不宣称发现了新增
  服务、变更后的句柄或操作权限；本地revision也不是对端数据库版本/安全epoch。
  元数据变化导致无法验证时安全退出，后续仍须正常重新发现/鉴权。两次读取与
  配置之间不构成远端原子预留，最终仍由服务端实际CONFIGURE执行实时准入。
- 当前所选格式仍固定320B/10ms；不因此公布640B、1440B、高目标或任意格式切换。
  安全epoch变化后的重新授权/完整刷新、typed方法事件catalog、单向及通用连接/
  配对历史尚未补齐。只读值刷新不能冒充安全检查或AUTO实际切换。
- 仅任务上下文输出退休后的PEER_PREPARE/MEDIA/PROPERTY，复用原hex出口，不增加
  PCM池、credit、任务或逐帧打印。工作区只保留最近一笔完整值，jobs明示次数；
  首期专项观察器要求恰好1笔，jobs>1不能假称已保存全部历史，并不阻塞协议执行。
  typed build/capture与实际原值、媒体重读、交集、身份和同板预算必须一致；旧
  version0记录仍保持“未执行配置前重校验”的原意，不把旧实板追认为新功能通过。

验证分账：487/488默认/1440池ASan+UBSan模型、881工具测试及六SDK通过，350
组件输入一致；LSan仍因ptrace关闭，不宣称完整泄漏检测。新增13个实际回调路由
模型覆盖内联、再次配置、媒体/能力/用途/组/身份变更、截断、忙、超时、quiet后
超时、SDK拒绝、取消；另两公共配置负例证明失败/超时前无本地/远端配置，晚到OK
不复活。原r1非媒体unused hex编译失败和r2新测试误要求异步请求立即OK的三项
失败保留，未改旧协议门槛。两个8f55旧capture只读重放仍handoff True、原control
False且prepare版本0，没有重烧来生成“新成功”。

ELF静态：所选组件SRAM输入段111946B，对同源普通105662B多6284B；query对象
6280B，较8f55的4480B增加1800B，为事务性控制缓存/作业元数据，非PCM池。
不包含厂商/动态堆/Host8KiB栈/Controller EM或对齐填充。所选OPEN路径仍2832B；
prepare入口80B、工作区初始化32B、session wrapper32B、backend poll144B，分支
顺序执行不能简单相加为峰值，ROM/间接调用/IRQ/context未知。新镜像无硬件栈实测，
不借用旧3400B。详host-stack-budget.txt及peer-prepare-stack-20261114-r1。

peer-prepare-software-20261114-r1/review.json、index.json、verification.json及
提交后release-binding记录完整命令/输入/源版本，5293文件SHA索引通过。普通PCM
两端bin/sign/app包逐字节等于8f55同配置，故不重复原硬件；所选候选须安全边界
单独烧录验证配置前9次读、原配置后2次AP读、正式回调和STOP/资源，再交换角色。
构建名均在artifacts/ws63-audio/，签名镜像SHA256如下：

| 构建 | SHA256 |
|---|---|
| build-peer-prepare-node1-20261114-r1 | 240c51ede091f459cdf0a265461c955e6a699247214470f642db9368da07fd82 |
| build-peer-prepare-node2-20261114-r1 | b19227bed737858e11ff88bf3c38c994102288d7b771c87131d236db1b7482fd |
| build-peer-prepare-baseline-node1-20261114-r1 | 20a6c44d48a14327eb15d5a714638bcdf98621fb06f4bce18a8a04cb10a82714 |
| build-peer-prepare-baseline-node2-20261114-r1 | 1e54da8eabf3f9e207353f40248172871116ce2baf690ce4ac7e55a442c60b9d |
| build-peer-prepare-query-node1-20261114-r1 | 680eed5826fde3006afff425059875d78349a561dae8528fe1c3e490c751b24f |
| build-peer-prepare-query-node2-20261114-r1 | ba74537c3b9b74abd7bb72f3314bf8117018091e49debeb1812a86c58d3c34ca |

复现仍使用下方--peer-session/test_host命令；peer_session_evidence.py CAPTURE只读
核查匹配typed版本，非烧录/复位。新调用链审计要求backend poll直接或经实际
configure函数调用prepare，再经wrapper/core选择器/quiet/原生读；不能用未调用
符号或模型替实板。M0～M5、高配置、原质量/安全/恢复/普通SLE/校准时延及长测仍未完。

## 2026-11-14 D2b2b：真实交接与配置后读回，两种G/T有限实板验证

固件源码8f55c686114ef3b0474a2969ac38ebf9e30a1856，沿用下方软件阶段两个所选
peer签名镜像（node1 SHA941d5c47…ca456、node2 SHA683641b4…4eaf）。开始前只有
原有.gitignore、.agents/、openspec/和20项iso_probe文件；无活动构建/采集，先核对
上一轮真实退出/退休边界，再依次执行G301/T305、G305/T301，各一轮，现均终态。
没有重烧原普通/非媒体query的四个镜像，也未操作GT-TE、I²S或逻辑分析仪。

当前goal仍ACTIVE；本节只是D2b2b所选身份交接的有限实板结果，不是完整D2、通用
第三方发现/音频互通、安全、高配置或M0～M5完成。ACB仍固定对端，应用node1配置
客户端/node2服务端，只有G/T角色交换；实际两端仍AP1/2、媒体ID1，不能引用主机
91/42、媒体ID9负例/正例宣称已经实板验证任意第三方布局。

| 观察对象 | 真实结果 | 证据/限制 |
|---|---|---|
| 同一SSAP owner真实发现/交集/会话绑定 | 每个板端实例8属性/92B，独立0614/106f实际句柄30读取1B=01，四个实例均完成 | retirement输出包含原字节、实际句柄、代次、时刻；不能将绑定标记当CONFIGURE或鉴权成功 |
| 真实远端CONFIGURE后AP读回 | 每轮客户端按source19、sink20实际句柄各读74B；两轮共4次，标准PCM/QoS/来源元信息独立语义核对通过 | 固定1s预算内完成，不重复配置；服务器未发远端CONFIGURE，因而没有虚构的远端读回任务；本轮约119～120ms是本地验证作业墙钟，不是PCM时延 |
| 正式应用回调/数字sink | G301/T305：198+199；G305/T301：195+199；共791正式/791消费，应用逐帧内容、重复和ISR回调错误0 | 保留7次补零、7个native错误及2次无credit提交拒绝；不是>=99.9%按期限交付或时延通过，错误与补零没有证明逐帧一一对应 |
| 正常STOP/再次START/RELEASE | 8个STOP窗口中37/37已交付尾帧排空，无尾帧取消/过期；每端一个native通道，首STOP保留关联、第二START新流代次复用，最终RELEASE | 本地尾帧消费相对原due的最大迟到9769us，只是有限实测值；不等于严格按时、校准E2E或最坏上界，不根治历史T301过期 |
| 安全退休和credit | 816提交=816 returned=816 collected；最终native queued/inflight/done=0、free=2，公开TX/RX与native RX占用0；SSAP/HCI/LLCP及SDK通知队列正常退休 | 816项仍UNCONFIRMED，不能称发送失败或空口成功；无强制清零、增credit或改载荷 |
| 首事件map/事件fence/Host栈 | 两轮原独立map/EEQ/drain/tail观察通过；四板端实例8KiB Host栈水位最高均3400B、overflow0 | 每轮32条、共64条阶段样本覆盖本轮实际执行路径；不是所有异常/ROM/IRQ/安全路径上界；native错误仍另行追踪 |

8段实际源首末生成跨度为0.989635～1.059647s；每轮45s仅为观察窗口。源产生818、
接受提交816，不能把这些跨方向总数和791直接相减后命名无线丢失。公开池取消/
过期/拒收本轮为0，native→正式差额与STOP入口丢弃、补零仍需逐帧归因。

原control-result.json两轮仍FAIL，四板端实例各17项失败完整保留。分账如下：

- 原service/property检查使用固定发现次数、服务枚举和句柄夹具；新读取由原字节
  独立解码验证，不要求第三方复制本地属性表，也不将专项通过替代原整体FAIL。
- 原pcm_public_lifecycle要求6个完成、只接受一次成功START；本构建明确双START
  有8个完成。原trace/CRC窗口和RX日志顺序也采用旧单流/输出契约。独立v2窗口、
  实际响应和样本可证明本轮两次正常启动/排空/退休，不能授予无损或时延通过。
- 两流RX数值所有权方程成立，但原顺序门禁仍FAIL；源实际生成时刻与名义origin
  不相等，旧first_source/absolute_source_period检查仍FAIL，需按时间契约继续
  核查；7补零、7native错和TX UNCONFIRMED也不是工具误报，不能统一豁免。

证据目录均在artifacts/ws63-audio/：control-peer-handoff-g301-20261114-r1与
control-peer-handoff-g305-20261114-r1，保留完整UART、held-reset/唯一BOOT证明、
control原FAIL、烧录metadata、命令、固件SHA及五种独立报告。归档为
peer-handoff-hardware-20261114-r2/summary.json、index.json、verification.json及
提交后release-binding；108文件SHA索引复核通过，driver.py只做只读归档/复核。
r1归档脚本因误从expected_boards取native_role而KeyError，部分输出及错误保留，
不是设备/固件失败；r2从真实control板端字段取值。没有为此重复烧录或实验。

复核命令（只读，不烧录/复位；完整设备操作命令见每轮receipt/driver.py）：

```sh
python3 tools/ws63_audio/peer_session_evidence.py artifacts/ws63-audio/control-peer-handoff-g301-20261114-r1
python3 tools/ws63_audio/channel_map_evidence.py artifacts/ws63-audio/control-peer-handoff-g301-20261114-r1
python3 tools/ws63_audio/event_fence_evidence.py artifacts/ws63-audio/control-peer-handoff-g301-20261114-r1
python3 tools/ws63_audio/tx_drain_evidence.py artifacts/ws63-audio/control-peer-handoff-g301-20261114-r1 --stop-once --stop-scope-v2
python3 tools/ws63_audio/stop_tail_evidence.py artifacts/ws63-audio/control-peer-handoff-g301-20261114-r1
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/peer-handoff-hardware-20261114-r2/index.json
```

另一角色替换目录中的g301为g305。软件验证472/473模型、878工具及六SDK沿用
本次同源软件证据，不把只读重放计为重新测试。后续仍需能力失效/安全刷新、通用
候选连接/配对历史、typed方法事件catalog、单向/应用角色交换，再接实际参数更新/
AUTO；故障/慢sink/安全/校准时延/补零归因及1h/24h长测继续未完成。320B基线
不替代已批准48k24双声道双向加密高目标；第三方本轮未执行。

## 以下为2026-11-14 D2b2b软件阶段快照（不覆盖上方实板结果）

接续acaef55e；初始工作区只有原有.gitignore、.agents/、openspec/和20项iso_probe
文件，无活动WS63构建/采集。以下不覆盖旧FAIL或D2b1两板结果。完整goal仍ACTIVE。
新增默认OFF `--peer-session`，是有实际控制流的正式PCM入口，不再停在选择快照。
当前仍固定对端ACB/应用配置客户端node1、服务端node2，G/T无线角色独立；不算通用
连接/配对历史、任意角色映射、单向、第三方或整个D2完成。尚未烧录此候选。

实际链路：同一SSAP callbacks/Host任务 → 实际0605/0606属性与交集 → 最小0614/
106f媒体实例发现/读取 → bind_peer复制身份 → 原正式Host/PCM引擎 → CONFIGURE方法
及真实响应 → 所选远端AP实际句柄读回 → CONFIGURE完成 → 原OPEN/START/STOP/RELEASE。
原普通PCM与peer-discovery非媒体入口保留分离；没有第二个SSAP协议处理者。

- 媒体身份：独立枚举0614，只要求可读106f，允许其他属性/描述符，不比较媒体名称
  或复制本地属性表。长度必须1B，标识1～255，保留请求/任务验证时刻、原生状态和
  原值有界样本；不从AP号或请求元信息反推授权。依据30003表11及30010 §8.13/表14，
  版本/SHA沿用selected-peer-reference-20261114-r1。不是完整MCP播放器或安全认证。
- 仍由原SDK唯一回调入口有界复制；普通发现原5s总预算包含媒体步骤；每次下一个SDK
  请求前保留group13/14生产者/消费者及native SSAP local-idle检查。peer_read_issue
  明确发布单个pending/issuing。超时/取消不丢弃仍可能被SDK引用的缓存，正常断开且
  native quiet后才报告/退休，不能用回调入口或API接受当安全退休。
- 实际发出远端CONFIGURE的客户端在响应后读回所选source/sink AP。公共CONFIGURE
  在此期间保持pending，消费过的响应不再消费，也不重复发CONFIGURE；未验证完成
  不继续OPEN。服务端使用自己的实际已提交AP，不虚构另一笔远端配置或竞争客户端。
  标准AP返回按身份/组、PCM、QoS、媒体元信息语义核对，允许AP项和元信息TLV重排，
  不按本地属性布局或整包memcmp；不接受截断、错误来源、私有前缀或悄悄降格式。
- 每笔校验有固定1s本地预算，重复poll不续期；原公共操作期限仍有效，不改变r1、
  本地2ms、缓存、credit、无线预算或PCM载荷。时间均为同板任务域的请求/验证时刻，
  包括队列/抢占/等待，不是CFM精确时刻、CPU耗时、物理误差界或跨端时延。
- 复用原输出出口：断开和native SSAP quiet后一次性PEER_MEDIA/PEER_VERIFY/
  PEER_AP_VERIFY。有8条固定观察记录，满时计overflow而不改变协议结果；该轮观察
  不能判通过。不是新媒体池/credit，不在ISR运行应用、逐帧打印或引入新PCM头。
  ready每父generation只报告一次，parent-prepare等待不造成重复日志。

超时负例另发现原公共操作超时已进入FAULTED，却未保留backend_fault原因，下一轮
协调器会以STATE替代TIMEOUT。core/audio_core.c现在仅锁存已发生的操作TIMEOUT，
让原协调器执行真实故障清理；没有延长期限、触发资源强制释放或把超时当退休证明。
新模型验证超时后晚到成功不能复活状态。原r1/r2/r3失败JUnit/source及结果保留：
其中r1负例还误用只接受OK/BUSY的测试辅助函数，r2/r3超时则暴露上述真实原因缺口。

验证分账：472/473项默认/1440池ASan+UBSan通过（LSan仍因ptrace关闭），878项
工具测试通过；新增模型覆盖独立媒体ID9与AP91/42、最小媒体服务、缺失/零/错误长度、
借用数据改写、内联回调、SDK拒绝、读回内容/截断、pending超时、quiet后新鲜时钟
超时、取消及公共CONFIGURE等待/负例/迟到成功。不是无线、安全或实际PCM交付。
六SDK为正式所选peer、原普通PCM、原非媒体query各两端；组件输入与最终两模型同源。
首SDK实际构建/链接成功但旧审计期待poll直接调用SDK，未识别拆出的读请求函数而FAIL；
保留镜像/源/反汇编。当前正向核查poll/verify→peer_read_issue→SDK两条真实边，
没有删除调用证据或放宽普通PCM审计。

静态ELF：所选peer组件SRAM输入段110146B，比同源码普通入口多4484B，正对应query
对象4480B及ready generation4B；它包含缓存/媒体信息/观察记录，不是PCM队列。
不含厂商、堆、Host8KiB栈、EM或对齐预算。所选OPEN路径2832B（前阶段2816B），
control poll320B、peer poll64B、verify96B、AP语义检查352B、读请求16B、session
readback32B、configure_finish16B；配置planner还有间接调用/ROM/IRQ边界，不把这些
函数简单相加成峰值，也不以旧3384B冒充新候选栈实测。详peer-handoff-stack-20261114-r2。

独立工具peer_session_evidence.py只验真实发现、源身份、会话交接和AP读回，不授予
PCM/RF/质量通过。要求相同typed版本/实际签名SHA、held-reset/唯一BOOT、真实句柄/
原值/结果及退出；复用已有TLV/能力解码，不调用C解析器。旧control固定夹具结果仍
保留，正式PCM回调/内容、按时消费、TX退休/credit、map/EEQ、STOP/资源另行验收。

复现（新目录；build/test/分析不烧录或复位）：

```sh
python3 tools/ws63_audio/test_host.py UNIQUE --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py UNIQUE_POOL --sanitize --pool-1440 --temporary-build
python3 tools/ws63_audio/build_audio.py UNIQUE_NODE1 --control-node 1 --service-db --service-properties --service-config --service-channel --pcm-session --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 --pcm-restart --peer-session
PYTHONPATH=tools/ws63_audio python3 -m unittest test_peer_session_evidence test_pcm_profile
python3 tools/ws63_audio/peer_session_evidence.py EXISTING_CAPTURE
```

node2使用不同新目录。peer-handoff-software-20261114-r1/review.json、index.json及
提交后release-binding保存精确命令、350组件输入、前驱失败、工具版本和来源提交。
6615文件索引已验证；以下签名镜像均尚未烧录（目录前缀artifacts/ws63-audio/）：

| 构建 | SHA256 |
|---|---|
| build-peer-handoff-node1-20261114-r2 | 941d5c470b1f2417755bd7a25a05770f8e042f8d3258daf612babee0cacda456 |
| build-peer-handoff-node2-20261114-r2 | 683641b40335b67b9c997d98b837c1f299645f634453f74e2d1e13f747524eaf |
| build-peer-handoff-baseline-node1-20261114-r1 | 20a6c44d48a14327eb15d5a714638bcdf98621fb06f4bce18a8a04cb10a82714 |
| build-peer-handoff-baseline-node2-20261114-r1 | 1e54da8eabf3f9e207353f40248172871116ce2baf690ce4ac7e55a442c60b9d |
| build-peer-handoff-query-node1-20261114-r1 | 3820f1e8db90ba4f86f0ad23983c5774b7a89101216b89bcf62820b12b822a6b |
| build-peer-handoff-query-node2-20261114-r1 | 25b71327700209fa25af38d18bd325b41a9106ae7f2afb71d9442a2ed58ab60e |

下一仅在安全退休边界烧录、交换G/T验证真实交接及320B/10ms正式PCM，不能
引用旧固件的789帧作为新候选通过。原普通SLE/安全/恢复/质量/长测与48k24双声道
加密/AUTO目标继续保持未完成。配置后重复发现/能力失效刷新、更多媒体实例/长UUID、
单向native状态机、完整推荐参数/事件及应用角色交换仍待补齐，不把本机限制当标准限制。

## 以下为D2b2a软件快照：所选远端身份接入正式会话

接续253c9184；工作前仅原有.gitignore、.agents/、openspec/及20项iso_probe未跟踪
文件，无活动WS63构建/OpenOCD/采集。本轮未操作设备，152c5709两板发现结果和
所有历史FAIL保留，完整goal ACTIVE。此节不是D2b2或通用PCM互通完成声明。

直接源码缺口：即使D2b1实际读取选择成功，原正式channel_request/accepted仍把
远端音源/音宿写为AP1/2，START固定AP2；释放事件也按1/2移位，无法处理实际选中
的其他标识。修复的是正式会话本身，不让诊断选择器代替正常方法响应或媒体交付。

| 证据/约束 | 实现位置与选择 | 实际验证/边界 |
|---|---|---|
| 30003表9/13～17使用目标AP标识；表2/26的AP/属性组不是本地布局 | audio_service_session_bind_peer复制实际selection、revision和所选format；peer_ap将远端音源映射本地RX、远端音宿映射本地TX。本地注册AP1/2不变，CONFIGURE/OPEN/START/STOP/RELEASE和完成检查使用实际远端标识 | 主机模型使用91/42、255/128、42/91三种布局，实际选择器解析标准属性值后进入同一正式会话/原生consumer；不等于SDK真实发现/无线通过 |
| 30003表11元信息引用30010 §8.13/表14媒体实例 | 独立输入peer_media，保持owner原媒体身份检查；不能以AP号、属性组号或请求里的媒体值授权该请求。属性组标识也不写进ISO QoS set/group字段 | 本机30010 V1.1.0 PDF SHA见selected-peer-reference-20261114-r1/manifest.json及30010.txt；媒体实例在设备内唯一，1～255。本轮没有新增媒体库/完整MCP业务，不假造未知媒体身份 |
| 选择快照不是鉴权、资源租约或实时能力保证 | 同一Host owner/generation，任务/ISR检查；非零revision、引用唯一性、已选格式和静态本机profile检查。绑定拥有56B增量身份状态，不借用cache字节，不添加PCM池/队列 | 复制后改写输入、错误generation、旧事件、跨任务、重复/无效AP及句柄、请求重入均覆盖。上层仍须保证实际连接/权限/安全及新鲜快照；不能把本API输入当认证证明 |
| 当前native仍是双向consumer | 单向selection在bind阶段UNSUPPORTED，不先CONFIGURE成功再到OPEN暴露已知不支持；固定prechannel commissioning与所选peer入口分开 | 不取消当前goal的单向要求；后续须实现真实方向资源与状态机。此限制属当前适配器，不是标准或芯片限制 |
| tokenless transport可能内联完成 | 调用前发布pending/opcode，issuing阶段禁止完成消费/再提交。API拒绝且无完成才解除提交状态；拒绝与完成矛盾则保留pending并故障隔离，等待正常清理 | 内联完成/重入、NO_CREDIT后重试、矛盾返回、错误AP响应和旧代次覆盖；Host模型不证明本机SSAP实际会内联或这类故障的硬件回收 |
| 标准释放事件可含不属于本流的其他AP | 有界32B去重位图验证整包；只更新选中两方向，不把未知合法AP错映射。先提交RSP身份，再处理同轮NTF，结果poll不能复活已经释放的AP | 其他AP、混合/重复事件及RSP→NTF顺序覆盖。固定fixture仍保留原严格断言；START/STOP事件泛化及完整推荐参数响应仍未完成 |

新增3个selected_peer_formal_session模型执行实际CONFIGURE、OPEN、START、STOP、
同通道再次START、RELEASE代码与原消费者；只模拟原生/SSAP边界，不生成任何PCM
交付或RF证据。450/451项默认/1440池ASan+UBSan通过，LSan仍因ptrace限制关闭。
源、命令、JUnit与明确标记的前驱r1/r2保存在host-selected-peer[-pool1440]-20261114-r3。

另保留selected-peer-contradiction-counterexample-20261114-r1：r2旧调用逻辑与
r3新契约测试组合，预期在矛盾回调仍返回NO_CREDIT处断言失败；不是历史SDK/实板
失败。当前将该矛盾返回DATA并保留pending/fault，避免上层把不明所有权当成可重试
额度不足。原r1软件索引/报告和所有既有FAIL不改，新软件包区分前驱与当前349输入。

本次是可调用会话API与正式控制路径的软件接入。**当前audio_control的实板发现入口
仍在CONFIGURE前退出，没有调用新bind_peer**。还需在同一SSAP owner中完成媒体实例
发现/权限、cache到会话的真实交接、实际所选AP配置读回及失效/刷新；typed方法/事件
catalog和固定peer连接未泛化。不可把模型中的完整生命周期写成实板动态配置通过。
当前所选绑定不允许运行中替换revision/format；同父链正常更新所需的新鲜能力租约与
合法刷新仍需接续，不能用此限制替代AUTO目标或把预先选择当实际参数更新。

静态预算：baseline node1的组件SRAM输入段105662B，对上一版105606B增加56B，
与peer对象增量对应；不含厂商堆/Host栈/Controller EM/对齐。session_bind入口112B，
event_received80B、channel_remote208B、remote_result32B；所选OPEN路径仍2816B。
来自selected-peer-stack-20261114-r2/实际ELF审计，含额外SP调整；不是完整调用/ROM/
IRQ峰值或所有安全路径上界。新增API包装未被默认SDK入口调用/保留，不能声称它有
实板运行时栈水位；旧PCM3384B同样不能替代新候选实测。

四SDK均完成，349组件输入逐项匹配两个最终模型及当前源码；4261文件索引核验通过。
证据为selected-peer-software-20261114-r2/review.json、index.json和提交后release-binding。
表中构建名均位于artifacts/ws63-audio/，签名镜像SHA256如下：

| 构建 | SHA256 |
|---|---|
| build-selected-peer-baseline-node1-20261114-r2 | 14230bf4f9adabda73f5ef060e30ff20cc6558aae2e453882ed314fb0161b969 |
| build-selected-peer-baseline-node2-20261114-r2 | 53f552d115781c12864b86f0e4269bb409773734d17a7f0076d5f09487c7cb6f |
| build-selected-peer-query-node1-20261114-r2 | a10f7b5e4bc862f1ff94156deb17e7bdf81d2bb4f41c350d8a7185bcf0cd8573 |
| build-selected-peer-query-node2-20261114-r2 | e6006211a81ccbd0c71cd1996c43cc15db5be03f34895fc4df765d56f8575606 |

可复现命令（UNIQUE均为新目录；以下不烧录/复位设备）：

```sh
python3 tools/ws63_audio/test_host.py UNIQUE_HOST --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py UNIQUE_POOL --sanitize --pool-1440 --temporary-build
python3 tools/ws63_audio/build_audio.py UNIQUE_PCM --control-node 1 --service-db --service-properties --service-config --service-channel --pcm-session --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 --pcm-restart
python3 tools/ws63_audio/build_audio.py UNIQUE_QUERY --control-node 1 --service-db --service-properties --service-config --service-channel --pcm-session --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 --peer-discovery
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/selected-peer-software-20261114-r2/index.json
```

node2改control-node并使用不同新目录；每个manifest/driver保留完整实际argv与工具版本。
当前候选未烧录，普通PCM镜像已变化，旧789帧结果不归入新候选硬件验收。原载荷、
缓存/r1/2ms/credit/时隙参数未改；安全、恢复、质量、普通SLE、长测和48k24双声道
加密目标仍未完。

## 2026-11-14 D2b1修复后两板真实动态读取结果

152c5709dd3261879645e22b8560460e7f59aff4修复固件在故障退出安全边界后复测G301/
T305，严格判据通过后才交换G305/T301。两轮正常END、真实断开及同一个version1
观察器的7项检查均通过；没有通过放宽FAIL窗口、END或退休判据获得通过。

| 捕获（artifacts/ws63-audio/） | 无线角色 | 两端实际属性/值字节 | 本地查询跨度us |
|---|---|---|---|
| control-peer-query-cleanup-g301-20261114-r1 | 301=G0，305=T1 | 各8项/92B | 387221 / 387508 |
| control-peer-query-cleanup-g305-20261114-r1 | 305=G0，301=T1 | 各8项/92B | 417416 / 417526 |

独立解码实际0605/0606服务范围、AP/属性组/能力/用途原值，复核TX→远端音宿AP2/
组2、RX←音源AP1/组1及真实句柄引用；无COUNT=10、本地值memcmp或0614客户端读取。
这仍是本机对称夹具，不是任意AP实板或第三方。物理G/T交换，不代表独立应用角色
全部组合。四个板端实例共32项属性、368B属性值，**PCM帧0**，不是业务载荷吞吐。
没有CONFIGURE、OPEN、Host/endpoint attach或PCM应用交付，不能扩展为正式媒体通过。

每端query fault/overflow/stale0、pending handle/最后API/read status0；本地查询包含
原生事务、等待和Host调度，未做跨端时钟相减，不能拿约0.4秒解释音频播放时延。
每轮25s仅观察窗口。SDK通知connection/service/security/parameter均pending/faults/
rejected0，HCI队列/命令/所选定时器pending/fault0；真实SSAP/预绑定/TM已退休，
LLCP_END close0/queued0。服务DB按设计保留，不把这些有限范围说成全厂商内存归零。
新模式Host实际栈峰值未导出，旧PCM的3384B不能代替本模式实测。

保留初始c368d236 G301/T305的完整FAIL、原receipt boundary_safe=false和独立拒绝结果；
它不计通过轮次。两轮修复后普通control分析器仍False，当前入口运行前已声明peer-only，
未执行的PCM/原生IOB项不计通过；没有改普通PCM判据，也不重写旧质量失败。
原始flash/reset/UART、预捕获启动残片、严格选择offset/单BOOT凭据、三轮原结果、
原观察器重放及所有权行保存在peer-query-hardware-20261114-r1/summary.json，
index.json验证130文件；JSON整数键经标准JSON往返规范化后，与两份原CLI报告逐字段
一致。原始前缀不删，不把被采集初始化reset终止的预启动算正常退休或成功会话。
提交后release-binding.json区分firmware_commit和documentation_commit。

当前两板为305=node1/G、301=node2/T，正常结束、父链/查询所有权已退休。继续D1b
通用候选到连接、配对/历史持久化，D2b2把实际选中AP/组身份用于正式配置/方向状态机、
统一能力源及运行期变化复核。当前短UUID/单服务实例/32属性/128B值/1KiB arena边界、
通用连接、单向及不对称实板、安全、AUTO、PCM质量/校准时延/恢复/长测都未完成，
不把这次无媒体读取成功当成原M0～M5或高带宽低时延目标通过。

## 以下为首次实板FAIL与清理修复的软件快照（当时待复测）

c368d236固件的control-peer-query-g301-20261114-r1已终态。G301/T305均经真实SDK
发现/读取8项属性、92B原值，选择远端TX音宿AP2/组2、RX音源AP1/组1；本地查询跨度
397379/397605us，包含原生队列、等待及调度，非纯CPU、音频时延或最坏上界。
但两板随后都在stage10报`parent_update_retire code=0xfffffff4`（AUDIO_E_CONTEXT）。
没有END；独立观察器严格拒绝FAIL窗口，原control与peer-independent-r1均保持FAIL，
不能把前面选择成功算完整正常生命周期，也不计入通过轮次。

直接原因：peer-only控制流从未创建媒体会话/parent_session，但继承的清理代码无条件
调用audio_service_session_parent_retire；其session_task仍未设置，正确拒绝错误上下文。
修复调用方按ACQUIRED_SESSION获取账本决定是否调用，不创建假owner，不把CONTEXT
改成成功，也不删除真正持有媒体资源时的清理。普通PCM入口保留原调用/检查。

原始记录已有真实DISCONNECTED、query cache退休、预绑定/TM释放、SDK connection/
service/security/parameter通知pending/faults/rejected=0、HCI队列/命令/定时器pending/
faults=0。peer-query-failed-preflash-boundary-20261114-r1.json为独立只读安全复核：
仅允许已结束故障后的诊断重烧，原receipt的boundary_safe=false不改；不是正常退出
验收。LLCP quiescent为精确旧固件在进入更后方已知FAIL前必经OK检查的控制流证据，
不是额外现场SED读回。无媒体attach/配置/ISO，不能借此宣称普通音频回收或M5通过。

修复软件重新跑447/448 ASan+UBSan，SDK/348同源与重现命令另存
peer-query-cleanup-software-20261114-r1，四SDK均成功、3186文件索引验证；default
raw/sign/app包仍与2b3a201d相同，不重复普通PCM实板。peer cleanup node1签名SHA256
b66942e94dac433803797a36ccbab4e755850fa213fcfbda32412d2ed997ed27、node2
d929a46fd25f3b2c5b62c4d37406ead7b589074cf22bbfa0fb5c1bc69e04f17d。
下一只在上述故障退出安全边界复测G301/T305，
完整正常END及相同严格观察器通过后再交换角色；原缓存、r1、2ms、credit、无线参数、
PCM载荷和原失败都不变。

## 以下为D2b1初始软件快照：实际SSAP动态读取与拥有的兼容快照

接续2969f9141；开始前只有原有.gitignore、.agents/、openspec/和20项iso_probe文件，
无活动WS63构建/实验。当前新增默认OFF `--peer-discovery`，复用同一个SDK回调注册、
原生SSAP owner、预绑定watch和Host任务。实际ACB仍采用固定对端夹具连接；连接后
按对端0605/0606范围发现属性，读取实际AP/组/能力/当前流用途，调用D2a交集选择器。
读取成功只产生兼容快照，入口在CONFIGURE/OPEN/Host附加之前正常断开，不伪造媒体。
通用广播候选到连接的迁移、任意AP身份在正式会话采用、完整D2与M0～M5未完成。

- core/audio_service_peer.[ch]增加非可复制的task-owned cache：最多32属性元数据、
  各值128B、共用1024B值区，无堆/媒体队列；未知/可选属性只存元数据，仍核查组内
  引用的方向/UUID。完整枚举后按句柄顺序读取必要属性，支持多个AP/组及单向/双向
  互补选择。源/宿AP标识共享空间；组按方向区分。generation/revision防止缓存旧快照
  复用；未完成snapshot返回BUSY且不改输出。格式不足/占用不发布成功，不自动降档。
- app/audio_service_peer_client.[ch]只承接原注册回调，audio_service_properties.c显式
  路由到此客户端时不再同时运行固定COUNT客户端。回调仅有界复制服务/元数据/最多
  128B响应；任务解析、选择、下一个请求。SDK保留的read handle/type不用于伪关联：
  同时仅一个请求，发布issuing/pending后再调用API，允许内联完成但不重入发下一请求。
- 下一次操作前，必须等原group13/14通知消费者及返回中的生产者都结束，并检查原生
  SSAP local-idle；回调入口不代表native退休。5秒为本地整次查询预算，含前面的类型
  发现；取最新TCXO再检查期限，不把陈旧now复活成完成。超时/取消/拒绝保留缓存与
  pending身份；DISCONNECTED后再经SDK及SSAP真实quiescent才报告并清除，旧代次不重开。
- 报告在父链退休后任务上下文一次性输出：PEER_DISCOVERY/QUERY_STATUS/FORMAT/
  RANGES/SELECTION/PROPERTY，保存真实范围、原值、选择身份、原生状态、溢出及本地
  起止时间。没有逐帧打印、PCM载荷变化、无线新私有字段或新credit。原BOUND/END
  日志未提供IRQ字段，观察器不伪造该字段；query报告与源码owner/退休检查单独证明上下文。
- 缓存是多次标准读取形成的快照，不证明远端能力未来不变或资源可用。当前只支持
  此SDK的canonical base/len2标准UUID、每个0605/0606一个服务实例，32/128/1024为本地
  版本边界；超容量/额外实例明确拒绝，不冒称标准限制或完整长UUID/第三方兼容。
  配置、OPEN/START前仍须重新确认身份/能力更新、安全和资源，不能把缓存当原子配置租约。

安全契约澄清：选择器从“按标准权限允许读取”的实际数据库求兼容；它本身没有鉴权
能力。先前D2a文档“已鉴权”不是模型或读取成功所证明的事实。媒体使用前的角色安全
要求、正常鉴权/加密及安全epoch绑定继续保留；本入口不安装数据路径，不计安全通过。
它不要求对端有0614或复制本机媒体属性，但当前前置方法/事件catalog仍为固定类型夹具，
local服务/普通PCM配置接口也未改成任意AP；下一步必须采用选中身份，不能停在影子选择。

验证：447/448默认/1440池ASan+UBSan模型，874工具测试。模型执行实际回调路由及SDK
公开结构，覆盖原缓冲改写、可选描述符/额外属性、不对称AP、内联完成、重复/未请求
完成、SDK拒绝、截断、期限/取消、元数据/值区耗尽、native BUSY、断开退休及同handle
新代次重用、占用AP的BUSY仍受原期限约束；不属于硬件协议/安全/互通。LSan仍因ptrace禁用。前两次SDK分别因原PCM
接收统计/配置通道绑定审计失败，原链接镜像/源码/日志保留；为peer-only新增独立调用
审计，普通PCM检查不改。新的18项真实调用/禁止控制流附加检查及原生通知/HCI/定时器
所有权审计通过。不生成PCM接收/配置/credit成功证明，manifest区分context与audit。
后续SDK还保留一份GCC误导缩进编译FAIL；未将旧SDK输出冒充该失败轮的已链接镜像。

另保存组合主机反例peer-query-busy-counterexample-20261114-r1：用旧客户端逻辑
加新增busy测试，实证永久BUSY绕过查询期限，预期TIMEOUT断言失败。它不是历史SDK/
硬件结果；原输入、命令及失败输出保留。新逻辑不将BUSY存为永久fault，仍不发布
配置成功；当前缓存不监听远端运行期变化，未获得可用快照则原5秒预算超时，不能
宣称已完成远端AP变化监视、实时资源租约或自动恢复。

独立工具peer_discovery_evidence.py不调用C解析器，按实际原值解码组引用/PCM能力，
复核选择结果、事务状态、退役顺序及无媒体。复用held-reset/唯一BOOT的严格选择逻辑，
但必须显式peer-only entry、typed版本和pcm_session_audit=false；不能降级一个PCM构建。
四类旧PCM分析不因该入口放宽，旧FAIL与所有已有通过项保持不变。

软件原始证据见peer-query-software-20261114-r1/（提交绑定与完整argv/哈希/索引）；
两端peer候选在build-peer-query-node{1,2}-20261114-r9。两个default baseline的raw/
sign/app包与2b3a201d对应镜像逐字节一致，复用上节两角色实板范围；ELF因调试信息与
来源变化而不同，不写成整个ELF相同。四SDK与两个最终模型的348组件输入逐项一致；
review.json/index.json保留12922项当前/明确标记的前驱软件文件，release-binding.json
提交后绑定源码。尚未在本软件阶段烧录peer候选。

| 当前SDK候选 | 签名SHA256 |
|---|---|
| peer node1 r9 | e452570985c865cc2d1193e5cbc79daf0d866816b52d4080e953e610374a0604 |
| peer node2 r9 | 7e05e18ce9849beddb581ecf155edd972c378106854396454b0ceb99f0361cf7 |
| default node1 r2 | cf5ff004780699820cbb5454538dedb33c6f26f55a3ca5b7dfb111593682e26b |
| default node2 r2 | 04d9ab9a4c2d75c014b4d8f04ac551086c041dcbca349c75f92ec8e496cf15a8 |

peer-query-stack-20261114-r1：组件SRAM输入段109458B，新增query固定对象3056B；
与双START baseline差3852B，另796B属保留endpoint链接形态差异。不能把全差算新池，
也不包含厂商/堆/Host8KiB栈/EM/对齐。实际ELF入口：peer poll48B、cache select48B、
selector144B、retire32B；并非完整调用/ROM/IRQ栈上界，新模式Host实测峰值尚未取得。

复现入口（各用新目录，构建不操作设备；capture会复位两板）：

```sh
python3 tools/ws63_audio/test_host.py UNIQUE --sanitize --temporary-build
python3 tools/ws63_audio/build_audio.py UNIQUE_NODE1 --control-node 1 --service-db --service-properties --service-config --service-channel --pcm-session --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 --peer-discovery
python3 tools/ws63_audio/peer_discovery_evidence.py SAVED_CAPTURE
```

## 2026-11-14 D2a普通PCM实板回归（完整goal仍未完成）

软件提交2b3a201dd77dd5584a1e4ea7274819aa8dd9e167之后，在D1a已QUIET、明确无连接/
PCM/ISO及无其他活动实验的边界，按既有授权烧录下方两个plain签名镜像。只覆盖应用
分区；原始ROM/Flash/历史固件/旧FAIL不动。G301/T305、G305/T301各1轮，每端两次
正常START（各设1s），中间正常STOP保留通道，最终RELEASE和父连接退休。仍为
320B/10ms、60ms缓存，未改r1、2ms、credit、PHY或时隙；未烧录secure/recheck镜像。

| 捕获（artifacts/ws63-audio/） | 正式有效回调/实际消费 | 补零 | native错误描述符 | 已交付STOP尾帧排空 |
|---|---:|---:|---:|---:|
| control-service-peer-baseline-g301-20261114-r1 | 397 / 397 | 0 | 0 | 15 / 15 |
| control-service-peer-baseline-g305-20261114-r1 | 392 / 392 | 4 | 10 | 18 / 18 |

两轮实际服务/属性读取及句柄检查通过，101a/1020读取执行新语义检查，但对端仍是
本机320B能力夹具，没有硬件superset、任意AP布局或第三方结果。两轮原control-result
均FAIL，完整保存：包括pcm_tx_success、pcm_ordering、pcm_deferred_trace等False，
各板原失败列表进入summary.json，本阶段没有逐项豁免或改写成整轮通过。

既有严格map/EEQ/STOP观察器对原UART独立重放与保存报告逐字段一致：两轮首事件/
live map、后续事件身份、STOP/START保留通道、正常RELEASE、TX/RX资源退休均满足
这些专项观察。最终池0、原生队列/在途/DONE均0，credit2；已交付尾帧33/33按原轴
排空，尾帧取消/过期0，Host实测3384/8192B（只属此有限路径，非完整上界）。

源生成816，公开提交815，其中1次提交拒绝；TX815安全退休、全部仍UNCONFIRMED，
不证明ACK或对端交付。正式789/消费789，内容/重复/ISR应用回调计数0。4次补零不计
成功；10个native错误的位含义不在本阶段命名，也不能将816-789或815-789全部解释
为空口丢包。STOP边界、缺口、错误描述符与补零尚未逐帧闭合；仍需后续owner-v2/
序号关联。公开迟到拒收/取消/播放过期计数本轮0，不消除其他失败和历史迟到问题。

8段实际源首末生成跨度989463～1050156us；每轮45s只是观察窗口，不是45s连续PCM。
未测单向/独立应用角色、加密/鉴权复读实板、故障CANCEL、慢sink、自动恢复、普通
SLE全回归、校准端到端、第三方或1h/24h。99.9%/高带宽低时延/M5未通过。

原始flash/reset/UART/manifest/完整FAIL、四类专项重放和逐板计数在
service-peer-hardware-20261114-r1/summary.json，index.json列102文件并验证；提交后
release-binding.json绑定firmware_commit与documentation_commit。源码、两plain镜像
哈希、五SDK/344同源证明继续复用下方软件索引，不重建/覆盖旧结果。
复现为summary/receipt中保留的serial_flash与control_campaign完整argv（会烧录/reset）；
只读复核用现有channel_map_evidence、event_fence_evidence、
tx_drain_evidence CAPTURE --stop-once --stop-scope-v2及stop_tail_evidence，不放宽原判据。

当前设备最终为23121305=node1/G、23121301=node2/T；两板正常结束、父链/媒体资源
已退休，没有自动重试或强行清零。接续D1b/D2b、安全及正常无线更新/AUTO、STOP故障/
补零归因、质量与长测，完整goal继续ACTIVE。

## 以下为D2a软件阶段快照：实际能力集合检查与远端AP交集基础

在cab8ad5d6之后的安全边界接续；无活动WS63实验/构建，仅原有.gitignore、.agents/、
openspec/和20项iso_probe未跟踪文件。它们不参与本里程碑。PCM终端范围契约继续
ACTIVE，不恢复已延期电话/codec业务，也不放宽320B回归、高带宽目标或M0～M5。

已独立复核本地T/XS30003 V1.1.0 §7.1.1表2/3、§7.2表25～28及附录B：服务允许多个
AP/属性组；AP标识跨音源/音宿共享，组按LSB→MSB排列引用句柄。表26允许组ID0，
但表2 AP不能引用0。表28是编解码器列表、通信方式及流用途集合，不要求对称设备的
能力字节相同。源PDF SHA256为618658ad50cc9fd7ebf6ac1553c32dfcabc6ee8e84e90869ef557f6cf430924d；
复用并重新核对device-info-reference-20261114-r1/30003.txt，不把Hi3322静态实现当新ABI。

| 实现位置 | 本次实际行为 | 尚未完成的接入 |
|---|---|---|
| core/audio_service_peer.[ch] | 表2/26/27有界结构解析；借用同一已鉴权连接实际发现/读取的属性视图，验证范围/唯一句柄/AP标识、组类型顺序及引用UUID；按指定本地PCM及用途求远端互补方向，支持单向/双向及多个AP，按最低AP ID确定性选择 | 纯任务侧选择器，不拥有SSAP/缓存/Controller资源；生产属性扫描仍须改为有界动态数据库，不能把模型选择当实板CONFIGURE |
| app/audio_service_properties.c | 实际0x101a/0x1020读取及鉴权后复读复用audio_as_check_capability，兼容额外编解码器、PCM参数超集和TLV重排；拒绝不足容量、缺PCM或截断。正式回调复制、单请求串行、native静止/时间/代次检查保留 | 其余AP/组/用途/媒体仍为COUNT/RANGES固定fixture比较；通用第三方属性/方法/事件、方向状态机及能力更新接续D2b |
| 现有D0/生产配置 | 本地当前请求格式、配置/调度准入、广播字节与PCM内容未改；peer超集不会发布成本地支持项 | SSAP/配置/planner统一能力来源未迁移；高目标未验收前不声明支持 |

选择器最多32个属性视图、每值128B，是版本化本地边界，不是标准容量上限；无堆、
内部池、任务、回调或新PCM缓存。调用方保有原值直到返回，串行化修改，给出完整且
同代次的实际数据库，CONFIGURE/OPEN前须再次核查身份/安全/资源。输出仅拥有句柄/
AP/组/代次，不保留借用指针。方向LOCAL_TX对应远端音宿，LOCAL_RX对应远端音源。
可选组字段必须引用实际发现且方向/UUID正确的属性，但其位置等业务值未在此解释。
AP内容只作结构验证；已配置AP不擅自覆盖，合适候选全占用时BUSY，缺角色/格式为
UNSUPPORTED，坏引用为DATA，超本地容量为QUEUE_FULL，错误时输出不变。它不证明
标准完整合法性、服务权限、物理同步、无线容量或实际开始；RFU在所选版本明确拒绝。

正式属性读取依然是固定peer回归入口：配置构建借用响应上限128B，非配置构建仍32B。
该入口只语义检查当前编译PCM请求及用途bit0（未定义用途，不是PCM位）；不接受
peer建议自动降采样、改成单向或声明L2HC。旧固定夹具、旧严格观察器和历史FAIL保留；
通用peer证据格式尚未接入，不能用旧对称验收器伪造第三方成功。

主机测试覆盖独立字面向量、任意AP/组/句柄、额外未知codec、参数超集/重排、单向/
双向互补、发现顺序、多个候选、可选引用、坏UUID/重复句柄/AP/组、缺失引用、RFU、
容量、代次、占用AP和各截断长度。实际client模块另跑原fixture和superset/too-small/
truncated/no-pcm四模式，包含复制后原缓冲改写、异步读取及退休旧事件不污染新代次。
完整默认池437/437、大池438/438 ASan+UBSan通过（LSan因ptrace限制禁用）；主机
模拟不是安全认证或硬件互通。五份SDK成功，344项组件输入与两个模型逐项一致。
service-peer-software-20261114-r1/review.json保存逐份完整argv/输入哈希/边界，index.json
列3914文件；提交后release-binding.json绑定本源码提交。此处尚未新增设备操作。

| SDK目录（artifacts/ws63-audio/） | 签名镜像SHA256 |
|---|---|
| build-service-peer-node1-20261114-r1 | cf5ff004780699820cbb5454538dedb33c6f26f55a3ca5b7dfb111593682e26b |
| build-service-peer-node2-20261114-r1 | 04d9ab9a4c2d75c014b4d8f04ac551086c041dcbca349c75f92ec8e496cf15a8 |
| build-service-peer-secure-node1-20261114-r1 | bcfb806dc27985024b2491986083a527d05e95f4ecca49d9bd625692242aa863 |
| build-service-peer-secure-node2-20261114-r1 | 4d9d7bd6e0db890abccef00855a23545f3020593d318b624364745981cf73b06 |
| build-service-peer-recheck-node1-20261114-r1 | f9894767a84955f7ac054ef49d334752e3cac5bed2a55ee03107b664dc88892e |

前两份320B/10ms、60ms、正常双START回归；中两份加密/对齐隔离候选；末份实际链接
PCM后鉴权复读入口。后两种仅构建，不冒充新安全实板验收。新选择器已编译，但尚未
在生产client调用，链接器去掉其未使用函数；不声称SDK上执行了任意AP选择。
service-peer-stack-20261114-r1保留push+后续sp调整及.su审计；当前实际属性peer入口
176B、AS能力检查32B、PCM检查64B，选定OPEN仍2816B。组件SRAM输入段105606B
未增加，不含厂商/堆/栈/EM/对齐，亦非完整栈/RAM界。初次定向ctest的LSan限制、
未带layout-capture的参数拒绝和审计输出路径拒绝均记录；未触发烧录或C断言失败。

本节不把已完成D1a的95份SDK报告重复算成D2或PCM结果。

复现（新目录；主机/SDK构建不操作设备）：

```sh
python3 tools/ws63_audio/test_host.py UNIQUE_PEER --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py UNIQUE_PEER_POOL --sanitize --pool-1440 --temporary-build
python3 tools/ws63_audio/build_audio.py UNIQUE_PEER_NODE1 --control-node 1 --service-db --service-properties --service-config --service-channel --pcm-session --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 --pcm-restart
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/service-peer-software-20261114-r1/index.json
```

后续顺序：连接owner安全迁移/配对历史 → D2b按实际服务/AP读入上述视图、配置/方向
管理采用所选身份及统一能力源 → 正常单向/双向协商与正式PCM回调 → 第三方验证。
普通fixture回归与D1a候选提示分开。正常无线更新实际安装/AUTO、STOP故障/慢sink、
补零逐帧、安全、普通SLE、校准端到端及长测仍未完成；不得因本模块延期或宣布通过。

## 2026-11-14 D1a正常两板发现结果（仍非完整D1/D2）

固件源码9e4ddc3b1413995dc7421e3cdc766068340dc842，使用下方r4签名镜像。两次实验
均终态：真实主动扫描、广播enable/disable与remove回调、标准查询回复字节、候选查询/
选择检查通过。没有连接/配对/ISO或PCM请求；25s是观察窗口，不是PCM持续时间。

| 捕获目录（artifacts/ws63-audio/） | 扫描板/广播板 | SDK报告数 | 音频合格候选 | 扫描/广播处理时钟跨度us |
|---|---|---:|---:|---|
| control-discovery-radio-scan301-20261114-r1 | 23121301 / 23121305 | 50 | 1 | 3008218 / 6002562 |
| control-discovery-radio-scan305-20261114-r1 | 23121305 / 23121301 | 45 | 1 | 3008235 / 6002591 |

这交换的是扫描/广播角色，尚未创建ACB，不能当作连接后的G/T或应用角色独立映射。
95份是SDK回调报告数，不是全部空口包数或交付率。第一轮还解析了另一个含未知字段/
不同名称的非音频广播，缺少0605/0606因此eligible=0；没有按整个名字/报文或固定
peer地址过滤发现结果，也没有连接它。每轮两板fault/溢出/容量/非法/连接计数0，
扫码enable/disable各1，广播enable/disable/remove各1，最终phase=QUIET、队列0。

扫描停止处理间隔1251/7312us；广播停止1829/1840us、随后remove 7317/7312us。
这些仅为本地任务处理时刻差，含等待/抢占，不是纯CPU、RF停止时刻、最坏界或标准
容差。callback复制时刻单列保留；没有跨板直接相减，也无端到端PCM时延结论。
硬件CANCEL、自然terminal、timeout、队列满及同一已使能栈内重开未测；本版本仍
每callback-owner只允许一次campaign，不能因此宣称完整D1/恢复已完成。

实际SDK发布/接收字节（两个角色交换均一致）：

```text
announce 010101020102070405060606030e0606010000000100000001000000
response 0b0957533633415544494f
name     WS63AUDIO
```

独立解码确认type7为部分0605/0606，type3/14B为UUID0606及三个用途位图1；没有私有
PCM字段。这里只确认能扫描、名称及音频服务识别，不确认远端PCM codec/格式、鉴权、
SSAP能力交集或第三方互通。相同测试固件不替代Hi3322/Hi3372/GT-TE验证。

观察器补强为version2：首版只用了reset offset和唯一BOOT，现复用原严格held-reset
选择器，必须有version1元数据、实际assert/release日志、保持/静默时间、正确offset/
node和唯一启动；新reset窗口内的FAIL/异常不得被后续正常scope掩盖。2个新增主机
反例与869工具测试通过。原r1报告保留，新discovery-independent-r2.json增加selection
证明，所有原board检查/字节/输入SHA逐字段不变。仅重审同一UART，没有重跑硬件。
原始UART包含烧录后预启动、随后被捕获初始化reset打断的残片，完整保留；它们不计
为已正常退休的campaign。此处通过仅针对有独立reset凭据的两次完整捕获。

普通PCM/control分析器的两个原False保留：本构建运行前已显式声明discovery-only，
本来没有执行连接/PCM，不能把缺少PCM结果算成该功能通过，也不改变其他真实PCM
FAIL或M0～M5门槛。radio观察与PCM/安全/普通SLE全回归继续分账。

源码/模型/四SDK证据继续使用discovery-radio-evidence-20261114-r1（8137文件）。
两次原始flash/reset/UART/manifest/receipt、r1/r2观察、独立复核及原生字节保存在
discovery-radio-hardware-20261114-r1/summary.json和index.json（98文件）；提交后
release-binding.json分别记录firmware_commit与observer/documentation_commit。
复现：按README原argv用全新目录运行serial_flash/control_campaign，随后
`python3 tools/ws63_audio/discovery_evidence.py SAVED_CAPTURE`，不覆盖旧证据。
后续继续D1b安全owner复用/连接选择、显式配对/历史管理和D2真实能力交集/统一来源；
正常无线更新实际安装/AUTO、STOP故障、安全、补零归因、普通SLE及长测仍未完成。

## 以下为D1a软件阶段快照：真实radio入口，当时尚待实板

最终软件验证：432/432默认池、433/433 1440池ASan+UBSan，867工具测试，四份SDK
成功，341项组件输入全部同源。两个radio ELF的13项实际调用/负面watch检查通过；
两个默认baseline ELF/raw/sign/app包与ac851335对应的OFF双START镜像逐字节相同，
复用既有8组STOP实板对照的适用边界，不重复烧录验证它们。

| 软件候选 | 签名镜像SHA256 | 音频组件SRAM输入段 |
|---|---|---:|
| build-discovery-radio-node1-20261114-r4 | 803f865312e0ff7f0a30f92303671fe25c63c5fb9d8314004a9492e6d16676a7 | 112098B |
| build-discovery-radio-node2-20261114-r4 | e0c44b1ba6af1e66528299ab786209d4118f718362388d70c5692e488113236a | 112098B |
| build-discovery-baseline-node1-20261114-r4 | 1394a7eb7663f20646df5a212676535a3d42f0978f1437893e1d3efd858865f1 | 105606B |
| build-discovery-baseline-node2-20261114-r4 | ff2a2ec3374a951ca3a237edae01663908e0bc48fba8c2fb5cdd2fe7ec22b0de | 105606B |

SRAM差6492B：新adapter固定对象5696B，另796B来自当前radio保留的单流PCM上下文
与双START baseline的链接形态差异，不全归为radio队列。当前radio仍保留原PCM构建
上下文，不能宣称最小产品RAM。上述不含厂商Host/Controller、堆/任务栈、EM或对齐。
实际目标入口帧：decode480、report80、adapter poll64、退休输出128B；.su与实际ELF
均留档，不能把单函数或旧OPEN选定2816B当完整radio/ROM/IRQ栈上界。尚无本模式的
实测Host峰值。完整源码/模型/构建/ABI/原失败/重现argv见discovery-radio-software-20261114-r1；
索引和提交绑定在discovery-radio-evidence-20261114-r1，原UART/固件不入Git。

本阶段复用D0编码，不重写TLV。新增core/audio_discovery.[ch]、
platform/ws63_device_discovery.[ch]；--device-discovery为默认OFF的隔离入口。
它复用真实service DB和8KiB Host构建上下文，但在READY后只运行广播/主动扫描，
不执行旧固定peer watch、不连接/配对、不安装ISO或产生PCM。默认固定对端夹具仍保留。
这一步不能宣称D1/D2或通用音频终端已完成：生产连接入口及SSAP能力交集仍须接续。

### 实现契约及边界

- 唯一sle_announce_seek_register_callbacks入口保留；adapter只补同一注册结构中的
  seek-enable/disable、announce-enable/disable/terminal/remove和报告回调。回调只在
  IRQ排他下有界复制元数据/最多255B及入队，再通知原Host任务。8条入口记录，报告
  最多占6条，控制保留2条。满时分报report/control drops；控制丢失进入保留故障。
  无新任务、堆分配、媒体队列或ISR应用逻辑/解析/打印。
- Host状态STARTING→ACTIVE→STOPPING→REMOVING(广播)→QUIET。API接受不替代
  原生callback；扫描stop及广播stop/remove各自等待真实回调。取消在未下交时可
  取消START，在已接受但未enable时等待结果再STOP。配置失败清除已创建的广播参数，
  remove失败/超时仍保留；局部2s响应预算不是标准或RF超时。迟到完成可帮助退休，
  不能抹去已经超出的本地预算。扫描3s/广播6s为本实验策略，非无线周期要求。
- 四个task-owned候选，按address type+6B地址+owner generation关联。保留adv/rsp
  原字节及独立更新时间；组合容量255B为当前本地限制，不冒称协议或SDK最大总长度。
  查询回复可先到；adv变化清除旧rsp，不完整/非法/冲突更新使旧候选失效，槽满和
  超容量显式拒绝。相同更新不任意改变revision，实质变化/过期改变token；旧索引/
  revision/代次不能选择新记录。2s TTL采用Host处理时钟，入口另检查排队年龄；
  未宣称物理广播年龄上界或校准误差。名称/标准用途/服务只作候选提示。
- selection还要求可连接announce、0605/0606及用途方向有交集，返回值为拥有的快照。
  不确认PCM codec/格式、安全、AP布局或实时资源。D2必须连接后实际发现/求交集。
- SDK扫描回调没有request ID，广播只有handle。这个版本只允许每个callback-owner
  生命周期一次campaign，不把“回调执行时的当前代次”伪装成原生事务token。旧任务
  队列有代次检查；未知晚完成/timeout不得重开。同一已使能栈内安全重复扫描、原生
  callback静止证明/owner rollover和连接/回连管理尚待实现，不能把此限制当硬件不支持。
- 本入口扫描3s、广播6s，正常完成后才批量输出字节和统计。首次故障保留一条FAULT，
  完成报告后再来的控制异常发LATE_FAULT，观察器继续FAIL。出现任何连接亦置故障，
  不将意外父链当作radio-only退休成功。没有新增通用配对模式或明文密钥存储。

### 已核对本机版本与原生转换

证据在artifacts/ws63-audio/discovery-radio-reference-20261114-r1/：原libbth_gle.a
SHA b7f381bef8098e6acdd881c040a7c391afc8b7010c5bcafb6bc43be6a6279fc0；
三个对象、重定位、实际ELF控制器片段及提取命令均保存。
lm_gle_scan_report_adv_set_evt_type的实际34145e..3414ac根据输入类型设置bit0/1，
在查询回复分支置bit3(0x08)。gle_dd_adv_report_cfm +0x9e..0xaa将内部事件低5位与
右移5的2位状态分别输出；btsrv_sle_adv_report_cbk +0x28..0x64再复制到公开结构，
消息派发调用用户callback后回收库内载荷。因此必须当场复制借用内存。

T/XS10003 V1.1.0 §9.1.19也定义bit3查询回复，但当前标准的packed状态位4..5
不能直接套到此版本内部packed字节。实现使用SDK已拆分的event_type/data_status，
只根据已确认的bit3区分adv/rsp；不对内部布局泛化新ABI。data_status!=0当前拒绝，
不猜测无重组标识的分片。原PDF路径/SHA及pdftotext命令见standard.json。

### 验证状态（软件阶段）

定向ASan/UBSan执行真实core/adapter，覆盖原内存改写后仍正确的借用数据复制、
IRQ只入队/唤醒、task/ISR所有者错误、回调前取消、start/stop/remove真实异步边界、
参数失败清理、超时后迟到完成、意外/重复/旧代次/错handle事件、缓存过期/容量/
token/非完整报文和组合冲突。最终验证与索引见上表；无实板广播/查询回复结果，
也没有第三方互通结论。取消API返回请求接受，依然等待原生disable/remove；不是同步
等待自身退出。所选标准用途bit0仍是“未定义”用途，不是PCM codec位。

保留两项失败：初份SDK的GCC误导缩进警告导致编译失败；第二份实际链接后，普通
PCM调用审计正确发现radio-only入口没有固定peer prebind watch。这不是PCM通过：
原PCM审计不改，radio构建改为独立radio-only SDK调用审计且明确要求watch不出现，
不生成pcm-session-link-audit.json。原control/PCM验收器仍保留其结果。早期适配器
模型误等BUSY，而实现已正确立即报告配置失败并继续remove；修正测试预期，保留
失败源码和原输出，不据此回退错误或把未退休状态写成完成。

## 2026-11-14 PCM终端范围修订1

2026-11-14在b2a0a0d7再次复核：本范围已由16b2c50d提交，接续D1/D2及配对/历史
管理，不重复实现D0/已完成有限实板。当前正常无线更新的默认OFF空ISO安装接入
见native-update-install.md；没有扩展广播PCM能力、替代高目标或赋予第三方通过。

当前goal仍ACTIVE；完整范围/角色/证据/阶段/验收矩阵及原M4延期理由保存在
[execution-plan.txt](execution-plan.txt)首节，状态见[implementation-status.txt](implementation-status.txt)。
本D0继续复用，不重复实现或验证；D1/D2是当前单对单PCM终端必做，非可选互通装饰。
接续真实广播、异步启停/取消/超时/终止、通用TLV扫描、有界候选/选择与连接后
实际服务/AP/PCM能力交集；固定地址/对称属性比较只保留独立回归配置。
表89是流用途位图，codec/格式走标准能力，不能加私有PCM字段或宣称L2HC。

增加显式配对模式与已绑定回连的分工，配对进入/退出、状态事件、超时及取消与
D1发现/连接owner协调；新增有界历史设备查询、选择、忘记与容量不足处理。
密钥只由原厂安全栈持有。SDK paired num/list/state/remove声明和已有固定peer
fresh-pair/unpair不等于通用历史管理或持久化；必须单独验证掉电重启、单端删除、
旧密钥失效、重配和安全回连，不增第二个SSAP/连接协议所有者。

首个实际广播入口仍仅声明经过当前能力来源/执行验证的16kHz/16bit/signedLE/mono、
320B/10ms PCM。最终48kHz/24bit/双声道、双向加密及业务AUTO目标继续保留，
高配置未通过前不公开支持；不得拿48k24单声道10ms/1440B压力替5ms双声道目标。
单向音源、单向音宿和同时双向的角色组合须分别验收，不以单向代替最终双向。

D3的Hi3322/Hi3372/GT-TE第三方验证保持独立、未执行；无需复制完整参考产品。
LiveMic厂商私有配对仅在明确该产品互通需求时另做。设备发现广播是当前范围，
广播音频/组播/集合拓扑仍延期。必要名称/型号/固件版本/故障状态是当前终端能力；
0609若启用仍需T/XS30012核对。完整CCP、播放器库、USB声卡、TWS、多手机、codec/
声学算法延期不等于符合完整30022，选定角色必选服务和安全不能被省略后冒称认证。

本次仅范围合同更新，无源码/设备改动、新模型或硬件通过。优先继续STOP调度与
8970日志退休契约失败修复；原交付率、校准时延、安全/资源/恢复/长测门槛不变。

# 标准音频设备广播与通用发现

2026-11-14；属于当前 ACTIVE WS63 PCM M0～M5 goal 的后续工作包，先实现 D0 隔离模块。
当前源码基准 d36fe24809d918d3379cf9f072fae69c3ede7525（其前驱9a8ac73c）。没有活动
WS63构建/采集；gtte/系统USB后台进程未触碰。原有.gitignore及tools/iso_probe改动隔离。
STOP播放尾帧真实过期、正常更新安装/AUTO、安全/恢复、普通SLE及长测的优先级不变。

## 最新源码审计

- `app/audio_control.c`的`name`是合法的公开信息TLV：`0b 09 57 53 36 33 41 55 44 49 4f`。
  0b是类型、09是内容长度，不是BLE的length/type编码。当前announce与response重复该名字，
  没有0605/0606列表或表89。`found()`要求status0、完整相同长度、整包memcmp；PCM还
  要求固定pcm_peer。注册了enable、seek-disable和result，未完整注册announce enable/
  disable/terminal及seek-enable。API接受与真实状态完成不能等同。
- `app/audio_service_properties.c`按COUNT/RANGES要求全部fixture属性，读取后按本地value()
  比较。默认cap最大320来自audio_ws63_profile；codec通用工具本身有640/1440模型不是
  已部署能力。现有固定对端/严格fixture有回归价值，保留，不把它解释为第三方兼容。
- 既有`audio_as_check_capability()`和PCM能力编解码可复用；通用发现不能再增第二套SSAP
  owner，不能绕过native admission、鉴权、数据路径及资源租约。

## 直接标准证据与参考库

本机PDF为首要编码依据，提取命令、精确路径、SHA及源码审计pin见
`artifacts/ws63-audio/device-info-reference-20261114-r1/result.json`。

| 证据 / 性质 | WS63选择 | 实现 / 验证 |
|---|---|---|
| T/XS20001 V1.2.0 §6.5.1图3、§6.5.2表1/4/5/7；直接标准 | 内部为type1B/length1B/content L字节；多字节LE，无padding。SLE外层承载类型255，不能当BLE AD | D0只生成内部payload；外层交给本机SDK的实际接入必须在D1核对捕获 |
| 0x05完整/0x07部分16bit服务列表；直接标准 | 首期只列0605/0606，固定使用部分列表；不声称列出数据库全部服务 | encode输出`07 04 05 06 06 06`；parser检查完整/部分集合一致性 |
| T/XS30003 V1.1.0 §12表89，内容14B；直接标准 | 0x03 + length14 + UUID0606 + 三个LE32流用途位图 | `audio_device_info`编解码；没有私有PCM字段 |
| 同标准表12，bit0为“未定义”，音乐bit1等；直接标准 | 沿用当前fixture的流类型1；该位不代表PCM，也不冒称媒体/通话应用支持 | baseline streams={1,1,1}；编解码类型在SSAP的标准能力中另表达 |
| Hi3322/Hi3372 `ssf_announce_config_part_standard_service()`+0x34/+0x42/+0x50/+0x60与bg_data_put_u8/le16调用重定位；直接静态指令 | type7、length4、0605、0606作为交叉参考，不复制其完整服务模板/旧ABI | 两原库独立提取ssf_announce_config.c.obj，保留完整反汇编和对象SHA；没有执行参考设备 |
| SDK `sle_device_discovery.h`、speed_server样例枚举与type/length数据；直接本机接口/源码 | raw public payload接口，与本机标准相符；回调的data_status/identity仍须D1实际验证 | 记录pin；不是空口捕获或回调寿命证明 |
| Hi3372 LiveMic厂商配对过滤；侧线程线索，未做互通 | 厂商配对与通用标准发现分别测试，标准广播不保证LiveMic接纳 | 第三方扫描/连接/PCM均未执行 |

PDF SHA：20001=`d148545864aead48e1b2c6b519906cb7e9b4c5f4cdee9879f9dbd5faf8a92302`；
30003=`618658ad50cc9fd7ebf6ac1553c32dfcabc6ee8e84e90869ef557f6cf430924d`。
Hi3322 service=`c70a98652b0a72c2b97784f7f1e03e8e46c39c8be986ee82933bcbde90d478ab`，
与原manifest匹配；Hi3372 usb_dli_dongle service=
`cb8a73d394ad5ac1887560516f8ca447db61ebcc5a8e4fbe4b14f8d4afd01e7d`。
未采用0609；若增加设备信息广播，必须先审T/XS30012别名、外观和服务要求。

## D0已实现：协议模块与主机边界

`core/audio_device_info.[ch]`是有界纯协议模块，无堆、任务、ISR调用、协议注册或设备操作。
当前仅加入主机CMake的专用测试目标，未加入SDK component.cmake、未改变生产广播/扫描。
这一步不能称为已实现两板通用发现。

- baseline/profile、能力生成及静态admit共享16kHz/signed LE16/mono/320B/10ms声明；
  SSAP复用audio_as_encode_capability，PCM codec ID0且最大320，不是L2HC。20ms、周期
  切换、1440候选编译模式明确拒绝复用baseline声明；池容量1440本身不是新增能力。
  D2尚须把生产属性、配置及实际执行接到同一来源，不能以测试函数存在声称已贯通。
- announce28B含一般可发现、SLE接入、部分0605/0606列表及表89；名称移到response。
  在任何写入之前检查两个容量和输入，失败不发布半包/长度；调用方须持有不重叠缓冲。
- snapshot parser接受任意字段顺序，跳过未知类型/其他服务；缺字段只表示未提供。
  按所选标准版本检查已知长度、流用途RFU及发送/接收子集，拒绝截断与冲突重复。
  同值重复单列计数，部分列表取并集，完整列表必须与所有部分/完整列表一致。
  UTF-8名称上限128B；局部策略拒绝NUL/非法UTF-8，缩写须是完整名称的严格前缀。
  当前255B输入上限是本模块/SDK结果表示的工程限制，不宣称协议所有场景最大255B。
- candidate仅表示本地可用方向与对端用途位图有交集、且存在0605/0606；不确认PCM、
  双向建链、鉴权或资源。单独response不能伪造完整候选。D1必须按地址/类型/scan代次
  组合announce与response，记录更新/超时/容量溢出；不同设备或旧代次绝不拼接。

D0模型字节（不是实际空口捕获）：

```text
announce:
01 01 01  02 01 02  07 04 05 06 06 06
03 0e 06 06 01 00 00 00 01 00 00 00 01 00 00 00
response:
0b 09 57 53 36 33 41 55 44 49 4f
```

测试使用独立手写标准向量，检查编码精确字节、解码字段、容量哨兵及失败不修改输出；
覆盖每个非TLV边界截断、未知信息/服务、顺序、重复冲突、完整/部分不一致、UTF-8、
流方向/零可用性，以及640B/20ms、5ms、48k、错误字节序的静态拒绝。
名字/服务列表本身不能证明codec或第三方能力。

复现（无设备操作，不烧录/复位）：

```sh
python3 tools/ws63_audio/test_host.py host-device-info-20261114-r1 --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py host-device-info-pool1440-20261114-r1 --sanitize --pool-1440 --temporary-build
```

复现时使用新的输出名，原目录不可覆盖。源码快照/JUnit/命令/原日志保存在相应artifacts。
默认池426/426、1440池427/427 ASan+UBSan通过，两份335项组件输入与工作区一致。GCC-O2独立严格编译通过；
host入口帧decode544B、encode80B，其余8～32B，仅主机编译器单函数帧，不是WS63
调用链上界；D1接线前须按目标ABI审计shared Host栈，避免把新解析放进深层建链路径。
第一次GCC经ccache触及只读目录失败，保留compiler-r1；CCACHE_DISABLE=1的r2通过。
证据索引`device-info-software-evidence-20261114-r1/index.json`由既有verify_evidence.py核验；
本次实现提交号由同目录release-binding.json记录（提交后绑定，不改原测试provenance）。
SDK构建/空口广播捕获/两板通用发现/第三方互通：本D0均未执行，原320B硬件结果不变。

## 后续工作包与门禁（不改变M0～M5优先级）

| 阶段 | 必做内容 | 成功证据 / 当前状态 |
|---|---|---|
| D0 | 标准编码、保守PCM来源、主机边界、候选提示 | 本次隔离模块；不算生产能力来源迁移完成 |
| D1 | 固定对端回归保留；单owner广播/扫描、真实异步启停/terminal、超时/取消/代次隔离；有界候选、TLV更新及adv/response身份组合 | D1a 9e4ddc3b有限两板发现/查询回复/正常stop-remove已验证；D1b同栈安全重开及通用连接尚未实现，硬件取消/超时等未测；API返回仍只接受 |
| D2 | 实际服务/AP/能力解析与兼容交集，复用标准codec/格式检查；将广播、SSAP、静态admit与planner/native执行统一来源；必须/可选属性依角色判定 | 待实现；固定fixture严格比较继续独立回归，不以删除安全/资源检查扩大兼容；合法/本机支持/临时资源不足分报 |
| D3 | 条件具备后Hi3322/Hi3372/GT-TE独立扫描、鉴权、服务/PCM协商及正式回调 | 未执行；按对端版本/厂商过滤独立记录，不能由两块相同固件相连推断第三方成功 |

D1/D2每步都需超时、取消、重复/迟到事件、扫描结果截断/刷新、候选满、地址复用、
父连接恢复与应用主动STOP取消覆盖。源产生、r1、2ms、credit、时隙、缓存均不随此工作包
变化。额外格式仅在正常协商、分片、实际安装与两板验证后加入，codec任务仍暂缓。
最终分别报告实际广播、可发现/识别、连接/能力协商、正式PCM交付/资源/SLE回归；
M0～M5交付率、校准时延、恢复、安全及长测不由发现阶段代替。

2026-11-14主线接续核对：本文件的单对单PCM终端范围合同、D1a已完成范围、D1b/
D2/历史绑定持久化等未完成项保持，不重复已完成D0或有限两板发现验证。a959
空ISO参数更新硬件失败只缩小到父map guard；不等于通用发现、加密高格式PCM或
第三方通过，不因此把电话/媒体库等延期业务重新放回当前前置。原M0～M5及最新
高带宽低时延目标继续；最新源/硬件/故障退休说明见native-update-install.md。

## D1b1：候选到正常连接及能力查询的软件接入（2026-11-17）

接续当前 D0/D1a/D2 与 6ffec342e；这是通用发现的首个客户端交接实现，未完成 D1b。
用户选择 E310 RX2 继续接23121309，本阶段只做软件/构建，未改接、烧录或复位。
标准封装的唯一生成/剥离责任、真实线上SDU身份仍未闭合；当前普通PCM保持opaque，
align4/MIC容量/EM源重叠/恢复原地址/安全退休不变，不能以本发现阶段替代正式数据面。

显式 `--device-discovery --peer-discovery --device-connect` 只允许 control-node1 client，
不允许 peer-session、媒体、安全或恢复实验混入。实际G/T仍由正常协商及既有原生绑定
确认，不把应用client角色直接当无线G。PCM编译标志仅复用原Host/服务所有者构建上下文，
本模式从未attach PCM，也不CONFIGURE/OPEN/START。旧固定对端和独立D1a入口保留。

```text
原8消息有界入口/4候选 → 真实seek disable处理 → 队列静止/无观测丢失
  → 候选fresh检查/值快照 → 原默认连接参数 + 原peer watch
  → 一次sle_connect_remote_device请求 → 同一地址/句柄实际连接回调
  → 原SSAP数据库发现/真实能力读回/交集 → 原查询停止及父连接退休
```

- 本地选择策略是最高RSSI、相同时按地址字节排序；只接受当前绑定支持的公开地址，
  排除自身地址。它是工程策略，不是标准配对算法、鉴权或codec判断。名称不是筛选条件。
- 候选值快照含scan generation、advertisement revision、index、地址类型/字节、RSSI、
  announce/response ingress时间及选择时间；无第二payload池。仅在真实停止、owner无fault、
  队列空、无control drop/意外连接时取得。初选与SDK连接前再次验证相同身份和2s TTL；
  announce/response时间也必须匹配。response缺失时为0，缺名字本身不拒绝合法候选。
- 只发布一次目标，prebind BUSY保持原候选和控制deadline，不重选/重复参数设置；
  SDK拒绝不自动再连接。连接接受不设置connected。回调仅有界复制身份/时间并唤醒原Host，
  后续实际连接、SSAP读取及退休仍走原任务链。旧句柄、断链后重连或不同地址不能覆盖mailbox。
- 意外连接/无token迟到事件使本次失败；不清空owner或提升代次假装安全复用。当前没有
  通用incoming server、取消在途连接的新API、意外父连接完整退休证明、同栈安全重开、
  pairing/history、鉴权回连或第三方结果。不能把一次正常请求/短测等同这些能力完成。
- `DEVICE_CONNECT_REQUEST`分别记录候选源时间、选择/请求时间、参数/SDK结果；
  `DEVICE_CONNECT_PARENT`记录实际callback与任务观察时间、原地址/revision/parent id。
  advertisement revision与SSAP cache revision作用域不同，不能要求数值相同。
- radio SCOPE v2只表述扫描阶段在连接前的退休/候选证据，v1仍是独立无连接D1a。
  新 `--connection-uart` 复用radio及D2解码，严格检查三个新记录、顺序/时间/身份、
  真实查询/交集及正常退休，不改旧campaign门禁。该输入是单份用户指定UART，保存SHA但
  没有held-reset/campaign选择证明；所有full_acceptance/pairing/PCM结论保持false。

实际C组合测试覆盖：未停止/有队列/取消/无候选/错误上下文、TTL/代次/地址/revision/
源时间变化、output alias、失败不发布；真实新helper及connection回调覆盖API接受与
回调分离、prebind BUSY、参数/连接拒绝、不重选及错误句柄隔离。原生radio、SSAP和
完整control poll仍为模型边界，未因函数名相同宣称整条实际控制生命周期执行。
工具合成日志测试包括十六进制地址前导零、独立revision、缺response、字段重复/损坏、
时间/身份/查询失败和禁止媒体混入；实际SDK链接另检查候选路径存在且无固定connect回退。

复现为无设备命令（各NEW必须全新目录）：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW1440 --sanitize --pool-1440 --temporary-build
python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
python3 tools/ws63_audio/build_audio.py NEW_CLIENT --control-node 1 --service-db \
  --service-properties --service-config --service-channel --pcm-session \
  --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 \
  --device-discovery --peer-discovery --device-connect
```

这一步不新增硬件能力声明，不调整PCM/r1/缓存/credit/时隙。后续先完成客户端候选
交接的实板及故障回收，再独立处理server接入/同栈rearm/配对持久化/正式PCM；当前
标准封装、AUTO正常安装、安全恢复、校准时延、4MHz/48k24双声道双向加密低时延及
M0～M5仍未完成。结果/固件/原失败、源码绑定及工具见device-connect-software证据索引。

本阶段代码提交 `6d0b80abe7dce46333843681678e62df0b7e4cf4`。最终1102/1103主机模型、1277工具、
四SDK通过，427组件输入与提交blob一致；无本轮HIL/RF。统一索引
`device-connect-software-20261117-r1/index.json` 验证5504项，SHA-256
`2b01030d9212b2082b3b337294bbc8a9148607a641adacffc35c02a70d39e395`。
source提交中的文档快照冻结，后续预算/计划/状态另由文档提交绑定，不覆盖原失败。

## D1b1接续：候选捕获时间与任务处理时间分离（2026-11-18）

接续a3e18860，goal ACTIVE。检查工作树及进程后，无活动实验；没有改接E310、烧录、
复位、停核或操作串口。复用D0/D1a和既有D1b1，不重做已完成发现，也不新增server/
同栈重开/配对持久化能力。当前标准PCM、正常协议和M0～M5/高格式低时延/AUTO仍优先。

本次纠正上一D1b1说明中的时间语义：原core注释明确以owner处理时间为cache TTL，
平台虽已在post里捕获本地TCXO，却以较晚的poll时间调用audio_discovery_report。
因此version1 DEVICE_CONNECT_REQUEST的announce_us/response_us实际是owner处理时间，
不能称为回调ingress或RF到达时间。历史原结果不改；旧观察仍可按原缓存策略解释，
不追认源年龄已验证。最小复现是1010us捕获、1020us处理，候选保存1020us；新增
断言在原代码下FAIL，原日志/JUnit保留。

新version2只对显式DEVICE_CONNECT候选客户端使用已有回调捕获时间作为TTL起点：

```text
回调post固定记录 captured_us → 原8消息队列 → owner poll的now_us
 → audio_discovery_report_captured（同一parser/cache）
 → 候选announce_us/response_us保留captured_us
 → 实际scan disable/静止 → 选择/再次验证
 → 请求观察时刻再核对源年龄 → 原sle_connect_remote_device
```

- captured_us是在post通过参数/容量检查后、复制前，IRQ保护下的本地TCXO观察；不含
  Controller内部或RF到回调等待，不能作为物理RF时间或跨设备时钟校准。
- owner的monotonic/lifecycle/响应超时仍用处理时间；2秒只是原本地候选TTL策略。
  队列等待不刷新源年龄，恰好2秒即过期；零/未来时间、早于begin的捕获拒绝。
- 同一announce/response分项更旧的捕获不能覆盖较新内容/RSSI/revision；过期坏包
  不能抹掉较新候选。重复同一捕获不续期。名称/response独立过期仍走原解析与revision。
- legacy audio_discovery_report仍以now/now进入同一个处理器，保留D1a及同步cache
  策略，包括原零/倒退处理时钟故障语义。未增加消息、候选、PCM池、任务或credit。
- 在最后一次可抢占validate后，读取request_us再检查原源时间，避免恰好越界后调用
  SDK；该检查只证明该次本地观察，不能保证其后没有抢占或无线等待。拒绝保留已借用
  peer watch并走原失败/安全退休流程，不清零、不重选、不发连接重试。

DEVICE_CONNECT_BUILD/REQUEST升级version2，BUILD显式time_source=callback-ingress；
parent callback记录仍version1，作用域未变。manifest device_connect_version=2，静态
链接检查必须看到poll→audio_discovery_report_captured。观察器保留version1解释为
owner-processing，callback_ingress_age_observed=false；version2要求配对版本、显式
时钟源、源时间处于本地callback记录范围且request时未过期。裸UART仍无安装/复位
证明，full_acceptance/pairing/PCM均false。不把旧数值或只看名称解释成新契约通过。

验证结果分账：

| 范围 | 本次结果 |
| --- | --- |
| 主机ASan/UBSan | 640/1440存储ABI分别1244/1244、1245/1245；原四个discovery/control组增加实际C边界断言，不把容量ABI称为包长能力 |
| 关键模型 | 回调借用缓冲释放后仍正确；近2s排队后停止扫描，候选应过期；exact TTL/旧片/重复/坏包/未来时间/失效response/validate期间过期均覆盖 |
| 工具 | 1370项通过，新增version2及legacy区分、混版/缺时钟源/坏时间、实际captured调用边缺失拒绝 |
| SDK | candidate client、新radio-only node1/2、原secure periodic PCM四构建通过，440项组件输入一致；没有烧录 |
| 历史只读重放 | 原scan301/scan305两个D1a campaign及其原始文件SHA不变，原观察仍通过；不计新硬件运行 |
| 未执行 | 新客户端实板连接/故障回收、server、同栈重开、配对/history持久化、真实RF/PCM/安全/第三方与长测 |

另保留首轮SDK构建门禁FAIL：新固件已链接正确，但较新的通用PLAYOUT_WAKE检查将
PCM上下文初始化等同于media session，误要求query-only入口包含已由原if(0)分支
排除的媒体报告。修正为复用现有media_session分类，并同步元数据；普通PCM仍必须
含该marker，query-only必须不含，不是删除检查。首轮失败raw/sign与后续成功客户端
镜像逐字节相同，未为通过门禁改写生产行为。新客户端wake_version=0，radio-only
编译报告上下文仍为1（不代表实际活动PCM），原媒体回归为1。

客户端sign SHA256：008b7843fb1ffe5c7fcc34213f923ddf6dbdca8ddb41708ee2278ad863f23cf3。
原secure PCM回归sign仍为c702112373cd57b7121ce9cfe0df73a6acd12dd68bc3919e9d2b8481899d2bd6，
与本阶段前逐字节相同；不重新算作安全/收发/时延通过。客户端静态SRAM输入117396B，
其中可写117368B，非SRAM代码/只读195309B；不含动态、Host/Controller、EM或完整栈。
目标ABI单函数入口：request96、poll80、captured16、process_report96、decode480B，
后续调用、thunk/ROM/IRQ和上下文未由这些数值覆盖，不能相加写成峰值或硬件水位。

证据根artifacts/ws63-audio/discovery-ingress-software-20261118-r1/review.json，保存原
FAIL、完整测试/构建输出、冻结源码、实际调用审计、镜像哈希及独立重放；复现命令见
tools README当日节。源码提交由同目录delivery-source.json在提交后绑定。下一仍为
通用连接的实际双端/故障退休、后续server/安全历史和正式协议接入，不以此TTL修复
替代同步头唯一责任、周期正式交付、AUTO正常安装、安全恢复/普通SLE与M0～M5验收。

### 指定对端查询服务的入站拒绝记录（2026-12-05）

方格 Hi3372 的连接镜像和鉴权发现镜像在原厂库配置 `g_gle_product_information_config`（实际 ELF `.data` 的 `0x60002f30`）有相同的六字节初值 `ee ef 33 9b 8d 5c`。连接镜像本轮从运行内存读回的六字节相同，309 的连接及断开 UART 显示其中三个字节。固定默认地址可用于这个已隔离的一对一对照；多块采用相同库默认值的板可能重名。实板证据和 `84546380…` 地址单变量镜像见 [方格互通记录](hi3372-interop.md)。

后续查询服务在 `device_server_connection` 的 CONNECTED 拒绝分支仅复制首条记录（本 SDK 静态 RAM 28 B）。记录包含本地代次和句柄、地址存在标志、SDK 原序地址和类型、地址字节比较、watch、阶段、是否执行及是否通过无线准入、本地准入错误和原始链路 reason。CONNECTED 中的 reason 沿用回调值；拒收原因按本地检查结果解读。`radio_checked=0` 表示在无线准入前已被其他条件拒绝。`addr_present=0` 时忽略地址与类型字段。控制任务在终态 99 打印一次 `DEVICE_SERVER_REJECT`。拒绝项不写入已接纳的父连接邮箱，不占用 SSAP 句柄，不触发配对。正常连接的输出及实际数据交付另行核查。

这份诊断与 `84546380…` 分开构建。编译输入、map、固件和两个真实回调入口的主机回归日志保存在 `artifacts/ws63-audio/build-fangge-query-server-reject-309-20261205-r1/`。原固定对端与方格实际地址编译各通过 1/1（Clang ASan/UBSan，泄漏检测关闭）；覆盖地址不同、类型不同、缺地址、源缓冲被复用、多个拒绝回调和终态任务只输出一次。SDK 构建、签名和链接审计通过，签名应用 SHA-256 为 `145ae60f8113f83d15502c36080531c2c4dabfa49a7760cdb817362587bc0ce1`。诊断镜像实板 0 轮。现场地址单变量对照继续使用单独冻结的 `84546380…`。

### 方格客户端主动发现、309 仅提供音频服务

第三轮保留为失败。309 的查询固件 `84546380…` 与方格客户端均完成信道信息交换。方格申请配对后，309 反向查找方格上的音频服务得到 `0x0b`、0 项，并在阶段 6 主动断开。方格没有收到配对或鉴权完成回调，正向发现尚未发起。本轮详情见 [双方 UART 和正式回调记录](hi3372-interop.md)。

新选项 `--query-responder` 用于指定公开地址的单连接 SSAPS 服务端。保留本地 0605、0606 注册完成检查、相同广播与扫描响应、双端信道级 MTU 交换、已核实的 SSAP/LLCP 绑定和代次。服务就绪后仅对方格的请求作答，不发起本机到方格的反向主服务和能力查询。原来的对称入口仍可复现上述失败。方格客户端继续使用独立的注册、配对、鉴权、发现结果与完成回调。

| 可见边界 | 软件行为与验收 |
|---|---|
| 身份与安全 | 仅接受指定地址 `eeef339b8d5c` 的公开类型。复用原厂 SM；认证与配对的正式回调分别记录次数、原始状态和身份，认证只记参数是否存在。动态属性保留 READ 与应用授权，并要求原厂验证链路认证。连接、MTU、本地属性注册或入站请求均不能代替客户端本轮认证。 |
| 收到的请求 | 原生入口在已有 watch 上仅按当前代次统计有效的 6 B 常规主服务范围查询，保存第一条的 LCID 与区间、累计数量及格式错误数。入站仍交原厂分发，不生成第二份响应。带其他查询格式的请求由原有协议处理，本计数仅覆盖上述格式。原生受保护属性的应用应答记录仍由 `PCM_PROPERTY_SERVE` 输出。 |
| 生命周期 | 绑定后最多等待 15 s。正常远端断开由现有清理路径核对资源。等待超时则保留故障并请求断开。终态 `QUERY_RESPONDER_END` 分别记录正式安全回调、主服务请求、来源不匹配和断开原因。阶段 98 只说明该端清理完成。服务发现成功依赖方格端收到两条目标服务及有效完成回调。 |
| 验证 | 签名应用 `74468f859b7f1d0a470b786b27722c23262b3459c0f58f5388aa83582cd28ce1`，FWPKG `773b054ec218e1e45a15f1351124ba83f3e96c3d142b097f796c49807e6b1f36`。应用区间 `[0x230000,0x3b1000)`。实际文件及交叉搭配拒绝已测试。Clang ASan/UBSan 主机测试 2/2（未启用泄漏检测），部署工具 13/13，SDK 编译、签名和链接检查通过。部署冻结时该新配置的实板验证仍待执行。 |

可复现输入、产物和验证日志位于 `artifacts/ws63-audio/build-fangge-passive-query-309-20261205-r1/`。从同目录 `driver-command.json` 可取得完整 SDK 命令，`query-responder-link-audit.json` 记录最终代码中的原生入站及等待入口、控制任务未直接发起反向查询或挂接 PCM，`signed-deployment.json` 对应可烧写镜像／FWPKG。以下命令仅运行主机回归。

```sh
cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-query-responder-host -G Ninja \
  -DCMAKE_C_COMPILER=/usr/bin/clang -DAUDIO_SANITIZERS=ON \
  -DCMAKE_C_FLAGS=-DWS63_AUDIO_DEVICE_SERVER_PEER_BYTES=0xee,0xef,0x33,0x9b,0x8d,0x5c
cmake --build /tmp/ws63-query-responder-host --target test_device_server_control test_known_peer_responder
ASAN_OPTIONS=detect_leaks=0 ctest --test-dir /tmp/ws63-query-responder-host -R known_peer_server --output-on-failure
```

### 方格发起 SSAP 信息交换，309 由原厂 SSAPS 响应

上一轮两板已完成标准广播发现和父连接。双方各自发起信息交换，两个客户端都收到状态 2、MTU 251，随后两端记录断链原因 28。309 在阶段 5 以 `prehost_parent_down` 失败，方格尚未发起配对和主服务发现。该轮源时长 0 s。原始 UART、方格回调快照及分别按方向给出的结果在 `artifacts/ws63-audio/hi3372-peer-air-server-ssap-20261205-r1/independent-services-r1.json`。

**第四轮状态 2 的来源尚未定位。** 对该轮签名应用 `74468f859b7f1d0a470b786b27722c23262b3459c0f58f5388aa83582cd28ce1`，可在 `artifacts/ws63-audio/build-fangge-passive-query-309-20261205-r1/linked.asm` 复核一个本地来源。原厂 `gle_disconnect_create_cfm`（0x362c44）在 0x362c94 取链路对象字节 1，0x362cd2 检查该值为 2 的分支，0x362ce8 重读并作为第三参数在 0x362cee 调用 `__wrap_gle_ssap_delete_tl_link_by_addr`。正常退休分支将该值传入原厂删除函数（0x36ca1e），由 0x36ca6e 传入 `cs_tl_done`。队列仍有挂起任务时，0x3612c6 将此状态交给 `cs_task_complete`。此路径可以产生数值 2 的本地清退结果。该轮缺少执行分支或对应 SSAP 错误响应包的取证，回调保留原值 2。已有受控的初始 ACB 等待超时可产生 28，当前自然断链的成因也待核对。参见 [受控 ACB 超时证据](peer-cache-retirement.md)。

新候选只改主动交换的方向和对应入场凭据。在 `--query-responder` 下显式加 `--query-responder-passive-mtu` 后，309 保留原来的服务注册与 `ssaps_set_info(server_id, {251, 0x0101})`。阶段 4 等待既定对端连接，阶段 5 等待同一代次、父句柄及通道级 ID 0 的 `ssaps_callbacks_t.mtu_changed_cb`。入场需要参数存在、原始 status 为 0、32 位 MTU 恰为 251，彼此矛盾的重复回调报错。服务端锁内复制借用参数与版本。严格地址准入后、Host 推进阶段 4 前到达的合法事件同样可用。来源不匹配或断开后到达的事件单独计数，客户端回调无法打开阶段 5。35 s 阶段期限、15 s 已绑定服务等待期限、配对与属性权限沿用既有分支。终态 `QUERY_MTU_END` 的 `events=0` 表示没有取得有效来源的回调，此时 status 和 mtu 只是字段初值。

在新签名镜像的最终代码中，`gle_ssap_create_tl_link_by_addr`（0x36ca70）设置状态 2，取本地 MTU 配置、建立链路并返回。这个入口没有主动发送信息请求。控制任务也没有调用客户端的 `ssapc_exchange_info_req`。接到对端的请求后，已有 `__wrap_ssaps_exchange_info_req_handle` 校验可选字段并将内部视图交给原厂 `ssaps_exchange_info_req_handle`（0x36c876）。原厂更新协商 MTU，在空闲状态且成功分配 PDU 时构造 6 字节响应（opcode 3、mask 3、协商 MTU、版本 0x0101），在 0x36c97c 经 `cs_tl_trans_init` 提交；0x36c948 派发服务器事件 11。其他原厂分支也能到达该本地事件，包括应答分配失败。是否到达客户端需看方格的正式完成回调；配对、鉴权、0605/0606 发现及 PCM 继续分别验收。

候选证据目录为 `artifacts/ws63-audio/build-fangge-peer-mtu-309-20261205-r1/`。签名应用 SHA-256 为 `57b1c18827437a81e84883357e2d7ac44426427b5071b5fae2866dbff22db372`，FWPKG 为 `f29f7063a77b73986bf4fbb336b89862094027b5a6ad943d8afc536a3d9f3104`。签名内地址及部署范围分别为 `eeef339b8d5c`、`[0x230000,0x3b1000)`。复现时采用同目录 `driver-command.json` 的参数并换用空产物目录。主机复用上节 CMake 配置，新增目标 `test_known_peer_passive_mtu`，三组实际 C 回调测试 3/3 通过；部署工具 13/13 通过。SDK 编译、签名和最终代码调用检查通过。软件冻结阶段未操作设备，后续实板轮次使用该签名独立登记。

### 第五轮主服务查询的逐字段复核

方格签名应用 `4de5f201…` 和 309 的 `57b1c188…` 实际完成单端发起的 MTU 交换（两端回调状态 0、251）、配对和鉴权。方格原厂客户端收到 3 条服务记录，0605 对应句柄 16～20，0606 对应 21～27，完成状态为 0、类型为 1。309 的旧版 `QUERY_RESPONDER_END` 却报告 0 条主服务请求。两板此轮没有产生 PCM。原始失败与分项判据保存在 `artifacts/ws63-audio/hi3372-peer-air-server-mtu-20261205-r1/independent-services-r1.json`，其中 `client_authenticated_services_found=true`、`authenticated_primary_services_confirmed=false`。

**漏计发生在 309 的入站观察器。** 在 `57b1c188…` 的最终代码中，0x27bee6 将当前 watch 的代次、报文 LCID、指针和长度传给 `ws63_query_responder_ingress`（0x252d3c），随后才决定是否交给原厂。绑定沿用已有 watch 和同一代次，`pcm_watch` 在安全退休后才清除。原观察器要求控制字节整体等于 1。原厂在 0x369eb6 检查此请求长度为 6 B，在 0x369ebc 仅取控制字节低三位识别结构类型，并另行处理标志位。

该轮 `observe/23121309.uart.bin`（SHA-256 `68056fb70636341b9084873c2c5f81653db1f92b05b0aaeb2f4c792582b735c9`）只有一次 watch、连接和绑定。原始行 60 是 generation 1 的 watch，行 72 是父连接 0，行 76 是 generation 1 绑定 LCID 0。行 78 的借用报文为 `04 11 01 00 ff ff`，早于行 81 断链。行 106 的退休记录把 generation 1 的父连接 0 关联到已核实的公开地址 `eeef339b8d5c`。两个 0 来自各自的正式句柄记录。

| T/XS 20001 V1.2.0 §7.4.4.4 表 54 字段 | 本轮接收值 |
|---|---|
| 操作码 | 0x04，SSAP_FIND_STRUCTURE_REQ |
| 控制字节 0x11 的 bits 2:0 | 1，首要服务 |
| bits 4:3 | 2，标准与厂商混合条目 |
| bit 5、bits 7:6 | 单次响应，保留位均为 0 |
| 起始及结束句柄，小端 | 0x0001、0xffff |

`compare_services.py` 在原有双端身份和捕获校验后单列 `offline_recovered_primary_requests`。它从上述单次绑定内的实际字节独立解出 1 条请求；该有界采样无法统计所有 SSAP 流量。使用同目录旧原始输入生成 `independent-primary-control-reread.json`，除附加字段外，与原 FAIL JSON 逐项相同。复现命令 `python3 tools/ws63_audio/hi3372_peer/compare_services.py artifacts/ws63-audio/hi3372-peer-air-server-mtu-20261205-r1` 应返回原判据的退出码 1。

独立候选仅调整入站观察。它按表 54 分类混合、标准或厂商范围并保留首条原始控制字节，在终态以 `QUERY_RESPONDER_END version=2` 输出。查找类型、范围、两个保留位或保留条目类型分别检查；原厂继续处理实际请求、返回结果及检查权限。签名应用 `d960ae8c0b30a0d5ced78b85eabf4c1cdd12f786dc7f5f4576266f5ca2ac300b`，FWPKG `b7e385fabb4f49776e5444fa9109da0272ac861da97a3968951ab91036d4febc`。SDK 构建、最终入站/角色调用审计通过，三个主机 ASan/UBSan 回归和十个服务对账测试通过。构建及复现参数在 `artifacts/ws63-audio/build-fangge-primary-control-309-20261205-r1/`。该修订镜像实板 0 轮，下一轮能力读取沿用已部署的 309 签名。
