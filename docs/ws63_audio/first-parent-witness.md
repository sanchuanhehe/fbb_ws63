# 首个真实事件的父 map transition 证据

接续d052e5ee。此前20轮空ISO首event检查通过；两轮af7a62f8的320B/10ms PCM
合计1200有效回调，但退休时父map latest5/count4/truncated1，完整map证据FAIL。
原始control、READY检查、UART、缺失的revision1及失败结论均保留，不事后补造。

## 直接缺口与选择

audio_map_timeline的四槽承担运行期窗口选择。第五次transition淘汰revision1，
并不证明首个事件没有合法图；同样，也不能仅凭后面的有效PCM证明那个初始图。
首8个live SED行不包含被淘汰的原始old/new协议图和accepted/settled记录，无法
独立进行原生protocol→SED核对。

本次不扩大四槽工作timeline。只在首个真实IOB事件成功完成现有map选择、首事件
绑定、资源/安全/完整reservation检查后，**原生program之前**，复制一份专属初始
见证到现有native slot的旁路观测结构。它含确切native snapshot和audio_map_transition，
不是另一套工作timeline。首8、8次change、PCM池、credit和标准56B wire不变。

ws63_native_llcp_map_witness在同一IRQ排除区核对活父generation/Controller身份，
要求被选revision同时存在于recent native snapshot和accepted timeline中，校验
instant、old/new、approved/settled及原生protocol→SED结果。无Host查找/应用回调、
无线clock读取、分配或安装授权；失败输出不变。

每个installation只尝试一次，采集失败保留result，不回退到当前父寄存器，不改变
原生调度/协议结果。任务getter检查generation，报告再核对installation；退休后
保留，slot复用清除。没有ISR打印。首次原生program或readback之后的失败仍然是
失败，这份见证不能将它们转换为启动成功。

## 明确的版本契约

新构建声明service_channel_first_parent_version=1，双方必须同类型/同值，并有
first-event binding。退休任务输出FIRST_PARENT_MAP v1，身份含parent、child、
role、handle、installation；字段与PARENT_MAP_TRANSITION一致，来源是首event
保存值。正常无event的早期拒绝没有首event见证，不能伪造一条成功行。

旧CHANNEL_PARENT_MAP_SCOPE、truncated值、PARENT_MAP_TRANSITION尾部及原判据
继续输出/保留。新独立观察只有在真实见证存在时才能按新契约合并：

1. 原四槽尾部必须唯一、连续，count/min(latest,4)和truncated保持一致。
2. 见证必须与首个live行同revision/effective，协议new图独立转换后等于selected/live。
3. 若见证与尾部重复，同一revision的effective、old/new及接受状态必须一致。
4. 合集仍须覆盖完整revision1..latest，无缺口；连续old/new、30bit顺序、事件图
   accepted/settled、完整reservation不跨边界和实际readback检查均保留。
5. 同一轮旧的tail-only结果在legacy_parent_history_complete_at_retirement中保留。
   原control结果和configured_channel_pair_matches不重写，旧manifest不适用新契约。

这是有新增实际证据的版本化核对，不是把truncated改0或删除检查。最多一份初始
见证加四槽尾部；若latest6使revision2也消失，仍FAIL/UNKNOWN。长期观测尚需另做
有界导出/汇总设计，不能凭本次约3s短测声称支持1小时/24小时完整map历史。

独立工具沿用channel_map_evidence.py RUN，不改正常协议报文、PCM内容、缓存、r1/
2ms、credit、时隙、PHY或OPEN deadline。该工具不烧录/复位，不把本地revision
相等当跨端身份，仍需同一child event、effective instant、实际live图和无重叠/fault。

## 验证记录

主机、SDK和硬件结果分别在下续记录；没有验证的项目保持未完成。C/IRQ模型用
mocked Controller并不证明空口；见证成功不证明对端交付、TX空口结果或时延。
M0～M5及新低时延/AUTO目标继续ACTIVE。本里程碑没有修复RELEASE阻塞输出，
不扩大2s保护期限，也不将旧ENABLE超时判为已解决。

### 软件验证，硬件待执行

host-first-parent-20261113-r1为410/410，pool-1440为411/411，ASan+UBSan；
first-parent-tools-r3.log为122项通过。最初工具r1的极大revision反例在fixture构造
自身发生整数溢出，原输出保留；修正测试输入构造，生产核对的有界/gap策略未放宽。
first-parent-legacy-replay-r1.json保存24份旧观察对象的只读重放一致结果：20轮空
ISO成功及4轮旧PCM失败均不变。不是24轮新硬件执行。

两SDK build-first-parent-node1/2-20261113-r1 exit0；315项C/H/CMake输入与两份模型
及当前源码SHA完全一致。签名SHA分别为：

- node1：217a2287f2e9c89ee69b2e804bd076a67acd6134a61996e431863750697e6750
- node2：744b6a7f94a5bd706812f60cd7a43f37b454347f3fc8bce4fed5c669defbe92f

static stack审计保留push后附加SP调整、实际调用关系及未知ROM/间接/上下文项。
selected OPEN路径2816B不变；当前原生start入口208B，witness入口64B，退休报告
入口176B；这些不是完整峰值/WCET保证。Host8192B栈、检测及其他任务不变。
相同320PCM组件SRAM输入段由104357增加到104693B（+336B）：两native旁路见证
共224B、串行任务报告workspace112B；PCM/工作timeline池不变。不将其混作完整
Host/Controller/EM/动态/栈预算。首事件只多有界扫描/转换/元数据复制，IRQ时间
影响尚未实测，不宣称零开销。

完整软件产物与失败/成功工具输出索引为
artifacts/ws63-audio/first-parent-software-evidence-20261113-r1。原始构建、ELF/map、
源码/工具快照、命令、哈希与静态报告均可复现。索引验证仅证明所列文件完整性。
先本地提交，再在已空闲安全边界两角色观测；不把软件通过写成新硬件建链通过。

### 69aec32f 两角色实际观测

按G301/T305→G305/T301顺序运行，各45s完整窗口，沿用相同320B/10ms、60ms控制
缓存、原r1/2ms及无线/credit。烧录/复位退出0且签名SHA与上表一致。目录为
control-first-parent-pcm320-g301/305-20261113-r1。两轮原control仍FAIL；不是两轮
整体PCM通过，也不是新候选的20轮空ISO矩阵。

两轮四端均真正捕获FIRST_PARENT_MAP，G侧queued/refreshed/pre/effective/ACK与T侧
late的accepted/settled记录，old/new协议图及首事件effective一致；分别为22400、
23120。与首event的实际SED转换/回读一致。工作tail仍是latest5/count4/truncated1；
初始revision1旁路见证与tail2..5组成完整链，两轮四端新父图证据检查均通过，
legacy_parent_history_complete_at_retirement均为false且保留。没有更改truncated为0。

- G301/T305：完整独立live-map观察PASS，包含首8、实际后续transition、同一event
  身份、无完整reservation跨界和map读回fault；原control继续FAIL。
- G305/T301：同样初始/完整父图链和实际map安装检查通过，但G重复输出两条
  OPEN_CLOCK_RETRY（均count0），所以严格完整观察继续FAIL；不忽略重复行，不能
  称为两角色完整map验收均通过。原control继续FAIL。

| 轮次 | G有效回调/数字消费 | T有效回调/数字消费 | 补零 | 实际源首末跨度 |
|---|---:|---:|---:|---|
| G301/T305 | 298/292 | 300/297 | G 1 | T 3030029us；G缺证据 |
| G305/T301 | 300/294 | 300/297 | 0 | T 3039918us；G缺证据 |

共1198正式有效回调/383360B、1180有效数字消费，内容错/重复0。每轮G提交300，
T分别304/305；1209个TX均原生装载、安全退休及Host取回，credit2且在途/队列/DONE0。
仍是TX UNCONFIRMED，不把资源回收或对端交付反向命名为空口确认。G故障路径未
导出4个CRC样本，T每轮4个通过独立核对，不能说离线逐帧校验了全部1198帧。

G301本轮native RX有1条原始状态0x8081错误，T的programmed304与G的native queued303
有1个计数差；两者和1次补零尚无逐SDU一一对应，不能命名CRC/MIC、空口丢包或
宣布这次补零已逐帧结案。G service303=298+stopped5。G305轮native RX错误0，
G service305=300+stopped5。T每轮公开回调300=consume297+cancel_after3；G两轮各6帧
回调到消费差额缺公开释放明细，保持未结案。所有补零/停止取消不计有效交付。

两轮G确切故障均op5 RELEASE TIMEOUT；没有重现旧op2 ENABLE超时，后者继续UNKNOWN。
本机消费时间质量全部unverified，未进行外部LA/跨端校准，不证明E2E100ms或新版
低时延目标；45s是观察窗口，不能当持续源时长，G的配置3000ms不是实际测量。

原control只读重算对象/SHA不变；first-parent-pcm320-hardware-analysis-r1.json
保存分层结果，admission-independent-r1保存选择偏移/原始与选中UART SHA/命令及
先前OPEN原因诊断。first-parent-link-audit-r1.json复用stack_audit的实际ELF函数边，
确认两角色原生start→map_witness、任务报告→retained getter（4条边），不是仅存在
未调用符号。完整硬件索引first-parent-pcm320-hardware-evidence-20261113-r1保存
两轮全部结果、烧录、原始UART、固件/软件索引及临时编排副本。没有自动push。

后续单独处理报告生命周期：推迟批量报告到实际RELEASE/SSAP idle以后，明确一次
CLOCK_RETRY输出身份；不放宽2s或重复行检查。工作history与更长期完整观测仍需
独立设计，原ENABLE、native错误、补零归因、同步/恢复、安全、普通SLE、AUTO和
全部M5门槛保持未完成。
