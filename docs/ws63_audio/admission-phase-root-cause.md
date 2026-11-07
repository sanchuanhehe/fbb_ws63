# 固定相位准入丢弃与同事件编号错误：独立复核及隔离验证

2026-11-07，接续30ms梯度已结束的安全边界。该梯度硬件提交9bc9254f，源码/构建
9821381b；未中断实验、烧录或修改旧UART。当前三文件audio_periodic.c、
ws63_service_channel.c、app/audio_parameter_exercise.c与7a407759逐字节同，具体SHA及
快照在artifacts/ws63-audio/admission-phase-audit-20261107-r1/source及summary。
原.gitignore和20个iso_probe文件未纳入本任务。

## 已复核的直接机制与边界

复用owner-v2、parameter_failure_joins和CYCLE_NATIVE的本地native/RX epoch映射。
只读重放旧八轮60/40，16份selected UART的SHA均等于已保存分析；原632索引完整。
每段约3s源、60s是观察窗。五条LATE_PUSH完整采样如下，单位均为同板TCXO微秒：

| 物理G/缓存/重复/流 | Host提前目标 | 准入晚于目标 | 距＋2ms余量 | 距本板首帧 | 距最近本地控制副本 | 同post LLCP墙钟 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 305/40/1/1 | 719 | 1385 | 615 | 583724 | 4524 | 47 |
| 305/40/1/2 | 669 | 1452 | 548 | 573584 | 4581 | 34 |
| 301/60/1/1 | 903 | 462 | 1538 | 582863 | 3834 | 41 |
| 301/40/1/2 | 705 | 194 | 1806 | 572441 | 3928 | 35 |
| 301/40/2/1 | 702 | 1361 | 639 | 573646 | 4538 | 40 |

push_timed()在now>=delivery即记录LATE_PUSH并返回TIMEOUT，后续＋2ms交付截止点未
用于此准入。这是五帧未进入正式回调的直接软件机制；delivery仍是条件投影，不是
已验证物理r1。不能据此擅改准入到delivery+2ms，或把过期策略变化称为同步修复。
这些post的LLCP仅34～47us，不能归因为已移除的17ms参数打印。例首行Host从3904834
到准入3906938，目标3905553；channel-check-before577us、channel-native-poll1049us
仍是嵌套调用/IRQ/抢占/等待的墙钟，不是纯CPU分解或根因证明。

诊断性主动请求在四个TX返回及四个periodic交付条件成立后，再延迟500000us。
实际本地请求接受在首帧后544880～565000us；最近控制副本是捕获时刻，不是空口
发送时刻。五帧相位接近是待验证关联。现有日志没有同帧原生入队时刻，无法判断
其进入Host前偏晚、Host内部顺序拖晚或时间投影/相位问题，cause继续UNKNOWN。

新的60/30八轮另行重放：8次准入失败，与旧五条不混用；本批首帧后精确范围
573855～592868us（完整八行见summary），
所在post LLCP28～50us。60/30本批错误60、UNKNOWN56，与旧53/51分开。两批C源码
相同不证明运行环境、缓存时长或所有时序相同，也不把关联推广成无线500ms固有故障。

## 底层错误独立分账

旧八轮nativeTX→RX入队UNKNOWN51、原生错误描述符53。完整签名分布0x8001×34、
0x8008×14、0xa000×5，DONE全置位、missing_done0。签名是status & (0x3b3f|0x8000)，
不同于原始状态；36条前四/端的有界错误样本中，11组同轮两端event编号碰撞，G原始
status均0x8081。完整协商wire一致，记录set/group/instant/周期及各端本地owner；
这加强同一协商ISO的归属，但仍不证明两端物理同时异常或同一信道受干扰。

60/30本批为60错误、56UNKNOWN、43条有界样本、13组event编号候选；签名0x8001×39、
0x8008×21，候选G原始status也均0x8081。没有逐SDU对应，描述符与SDU数量不机械相减
或互相命名；未知位不称CRC/MIC/flush。两批都没有错误当组实际信道或完整缺失序列，
不能判固定坏信道、周期故障或连丢长度；就绪map不是错误当组信道。

## 有界接续工作包

1. 增加默认关闭、版本明确的250/500/750ms诊断延时选择。保持正常OPEN、被动协议
   处理、PCM/缓存/无线/相位、r1/2ms、池与credit相同；显式报告配置、实际eligible/
   requested/finished及会话/流身份。默认OFF需以旧镜像逐字节对照；实际请求接受不
   命名空口发送。停止、取消、BUSY重试、超时及新父会话隔离保持。
2. 补同帧入队区间/Host取出/投影/准入的固定值记录，复用已有四条失败存储与退休
   输出。ISR只增加有界时间值，不做应用逻辑；不新增PCM队列、堆或放大credit。
   定义时钟异常、观测溢出与未覆盖，不能让观测问题改变协议结果。正式回调/消费
   仍沿用已有身份和时间记录，不按邻近时间猜配。
3. 固定缓存档，按250/500/750及反序重复、交换物理角色。观察缺口是否随实际请求
   移动；不移动则查源/组/Host定时相位，移动仍需区分控制处理、唤醒和队列机制。
   对观测ON/OFF先核对开销。主动关闭对照另设真实模式，只要求正常OPEN及被动处理，
   不伪造缺失runtime事务通过。
4. 错误当组信道/双向反馈另立ABI审计与有界采样；未确认入口先记录未知，不猜寄存器
   位意义。这条支线不作为20ms、恢复、安全、普通SLE或协议/AUTO工作的长期前置。

20ms梯度与上述实验在设备静止边界协调，保留30/40/60对照，不同时改多个参数。
无论关联是否移动，原软件准入失败、Host迟派发仍交付、错误/UNKNOWN、STOP取消、
播放过期/补零、TX安全退休和credit/资源都分别报告；原FAIL与M0～M5/低时延/长测
要求保持，当前goal ACTIVE。当前未执行250/750或关闭主动请求硬件，不提前报成功。

## 工具与证据

在原parameter_evidence.py上新增--admission-phase，要求已有runtime/timing/retired
观察以及--g-build/--t-build，沿用严格boot输入。只读、不烧录/复位、不改数据或门槛。

```sh
python3 tools/ws63_audio/parameter_evidence.py G_SELECTED_UART T_SELECTED_UART \
  --runtime-exercise --parameter-timing --retired-trace --retired-render \
  --admission-phase --g-build G_BUILD --t-build T_BUILD
```

有界样本未覆盖所有准入决策时明确失败；无准入样本不代表排除控制因素。T不相减
远端G的请求时钟。23项相关工具测试包括epoch别名、错post、错流/时间、漏样本及
无邻近副本仍不排除原因。原始重放/输入SHA/3源快照及脚本在
artifacts/ws63-audio/admission-phase-audit-20261107-r1；index71/71为完整性而非根因
验收。新控制相位/入队观测尚待实现与硬件对照，不把本文件计划当实现完成。

相关工具组合120项本轮通过（仅主机/只读工具），原始日志artifacts/ws63-audio/admission-phase-tools-r3.log，
SHA256 2c915dd794f5a5ac823f500bde183be239714a5424e3b79ff169ebbfa513952e。


## N1：隔离诊断事务相位的软件入口（2026-11-07，接续5245458c）

已实现--iob-diagnostic-phase-ms250/500/750，正式配置phase250/phase500/phase750
复用cache60完整参数。该值是四个TX安全退休、四个periodic交付后到诊断请求可尝试
的等待，不是SDU/ISO事件周期、源首帧偏移或空口发送时刻。BUSY重试不重新武装；
运行事务的原2s期限、资格窗口、OPEN/被动处理和停止取消保持。未实现“关闭主动请求”
模式，不把T被动响应混称全被动对照。

明确未更改audio_periodic.c、ws63_service_channel.c、r1投影、准入规则/本地2ms截止、
PCM、无线时隙、缓存、队列或credit。默认未选该开关仍500ms，bin/sign/fwpkg在两端
分别与已留存cache60逐字节相同。显式选择包括500ms时均记录武装时间（复用poll已有
now，无新增时钟读取），只在现有资源静止后的任务输出头和两条G端arm记录；T端
配置头及0条arm。固定两条私有记录共增加16B静态SRAM；未增加媒体池、任务或ISR打印。
正常协议路径和观测失败分开，不用缺失记录冒充成功。

parameter_evidence的--diagnostic-phase-ms要求选择/两端配置一致，严格匹配本地父会话、
native epoch、流、事务序号，验证arm→eligible的实际差值；在实际源窗口内关联arm、
request/finish，不比较两板未校准时钟。历史无标记模式保持；显式标记未选对应观察
模式时拒绝通过。build/campaign manifest携带typed版本和延时，混合配置拒绝。

验证范围：ASan/UBSan主机模型640B池402/402、1440B池403/403；新增15场景覆盖三个
延时的精确准入边界、BUSY、停止、取消和溢出。相关工具124/124（其中参数25项），
另16对旧60/40及60/30UART只读重放兼容。八次SDK/栈审计均结束exit0；303份C/H/CMake
输入在八构建、两模型及当前源码间一致。两类主机模型、静态审计与SDK构建不等于
250/750硬件验证，更不证明等待原因。完整再现命令在各manifest/result.json和封存
build driver；CLI/config用法见tools/ws63_audio/README.txt及configs/README.md。

证据：artifacts/ws63-audio/diagnostic-phase-software-evidence-20261107-r1/index.json
5556/5556；validation-index.json4/4附最后源窗口边界回归，完整性不等于工程验收。
构建名build-diagnostic-phase-{0,250,500,750}-node{1,2}-20261107-r1；0为默认OFF。
显式配置SRAM164436B/RW164408B，较旧cache60+16B；代码/只读（非SRAM）node1/node2
235744/235882B，各+264B。poll/report入口帧仍64/80B，选定OPEN路径2736B；ROM/间接
调用/IRQ/上下文和其他路径完整峰值仍未知，不能称完整栈安全证明。

| 诊断延时ms | node1签名固件SHA-256 | node2签名固件SHA-256 |
| --- | --- | --- |
| 默认500 | 725848dde25667cc579d91fead761adb2004a0d06c648f6e06c8736af0cbd7f7 | 82c1cf0e730e1d1f047f39d4c233155c7055cbdf7784fbb1b53e995081d60f6e |
| 250 | f882be74c066bbc4d2ccd7ea1670bab2e93ef2d0bf2128c8dfdf8dc66011557c | 6952d969df96acff6cb88c3947513e2a1c5274c5a6032e6f6978b7b9b2e35709 |
| 500 | 3e911a667f409edf0a506c4ae832086fec61748863f79355d912985465575cab | c8dcc5256f336a4f1daece4ad5ef548a315ce4a16e55eb6a842c48f17dd1c0bf |
| 750 | e0dfb821e31f8e5ee15a435e6cee50aad659c38578f843bb967efc692611c155 | b9513f215b133be1708e3495aec1022b6c284a83621d3e9c5dd4a6aff6ae6eda |

后续隔离对照保持cache60：先按250/500/750及反序重复、交换物理G/T，不与20ms梯度
同时改变因素。每轮正式回调、资源静止和真实诊断记录核查后才进行下一轮；原总FAIL
不更改。每段约3s源与60s观察窗继续分列。新同帧原生入队区间/Host取出记录尚未实现，
错误当组实际信道仍未知；相位移动即使成立也只能加强关联。20ms、恢复、安全、SLE、
业务AUTO和正常更新继续待做，M0～M5及低时延目标不变，goal仍ACTIVE。
