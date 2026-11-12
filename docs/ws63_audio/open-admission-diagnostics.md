# OPEN 故障清理前的有界证据

接续 dd8f581f3。此前20轮空ISO矩阵通过，不能代替更早OPEN的正式320B/10ms
PCM路径：control-map-pcm320-g305-20261113-r1两端ENABLE超时，事后LLCP已清零，
原因UNKNOWN。原始FAIL及map-pcm320-hardware-evidence-20261113-r1保持不变。

本次先做观测，不修改first_map_ready、map timeline/late策略、56B wire、父周期、
OPEN lead、时隙/PHY、缓存、r1/2ms、PCM长度/格式或credit。没有从原事后零值
倒填时间线，没有为立即通链引入当前寄存器图/虚构effective instant。

## 记录及接入点

- ws63_service_channel的每个OPEN阶段只累计次数、最后阶段/结果/TCXO；首次
  BUSY/STALE/NO_CREDIT复制一份命名快照。OPEN成功或首个故障再复制一份终态。
  不是完整逐次事件journal；后续等待只计数，不假装保存了全部时间线。
- fail()在owner故障状态改变和父连接清理之前冻结终态。复制留在会话所属固定
  结构中；LLCP close清零、parent destroy、后续retire不能重写这份原始故障证据。
- ws63_native_llcp_open_probe仅由Host所属任务读取。严格核对generation/owner；
  保留binding/map/timeline fault、当前revision/instant、approved/settled/count/
  truncated、控制token/队列/hold及参考缓存。dead或原生身份不再相符时，不解引用
  旧env/LM/SED。live=0和sed_valid=0明确区分安全缺证据与全零有效图。
- ready是采集时重新执行**未修改的**初始map guard之结果，不能代替原阶段返回值；
  也不构成binding/安全/时间/资源的完整安装授权。
- 原map hook额外保留最后一次reference检查结果、audio_map_record返回值、phase
  和TCXO；不增加无线时钟latch、不重试、不清sticky fault。这是“最后一次已检查
  hook”，不保证就是sticky fault最初来源。
- 实际输出复用media_quiescent的故障资源静止入口，在显式LLCP close之前。格式
  OPEN_ADMISSION_SCOPE/STAGE/SAMPLE/MAP/REFERENCE v1。slot0为首次等待，slot1为
  终态。没有ISR打印/应用逻辑，也不向已有正常RELEASE批量输出路径增加打印。
- 两个命名槽无环形覆盖；计数饱和显式saturated。上次未输出就收到新OPEN则计
  overflow，保留旧证据而不覆盖，不因此更改协议结果；解析不能判观察完整。
  原始2s deadline单独保存，后续RELEASE更换service deadline不改变其身份。

阶段0～10依次为queued、parent snapshot、proposal、translate、LLCP submit、
peer ACK/RX等待、control release、native construct、native observe、parameters、
ready。终态stage是最后经过的检查点；之后TX/RX安装等错误仍需结合原故障结果，
不能把这个stage名字直接当唯一根因。

## 工具和验证边界

tools/ws63_audio/open_admission_evidence.py复用现有严格行解析，输入已由reset偏移及
单次boot选出的UART，JSON输出保存到artifacts。独立检查身份、唯一行、两槽、
阶段计数、采集顺序、溢出、原生状态和声明版本，不改原control/map判据。观察
完整可包含TIMEOUT或未知map，exit0不是硬件通过。正常成功退休暂不要求fault-only
记录；缺少故障快照时诊断保持不完整，不能补成正常map证据。

```sh
python3 tools/ws63_audio/open_admission_evidence.py SELECTED.uart.bin \
  --manifest BUILD/manifest.json > NEW-diagnostic.json
```

记录的TCXO只属于本机，reference年龄/offset不构成物理误差界或跨端时延。不会把
同一个本地revision直接当跨端身份。现有first-event/live-map、transition span、
readback和资源判据继续独立生效。

主机新增反例：首次map hook缺参考后sticky timeline BUSY仍存在，但诊断能区分
最后hook参考已恢复、record仍BUSY；不把这一模型fixture当实板原因。覆盖无初始
timeline、IRQ/错任务/旧代次/close后失败且输出不变、destroy后无旧指针读取、无
无线时钟读写/无控制发送副作用，以及G/T首次等待→原2s超时→清理后证据不变。
格式测试使用真实C报告实现，证明正常RELEASE改变deadline后仍打印原OPEN deadline。
独立Python反例覆盖缺行/重复/饱和/溢出/身份/时序/计数矛盾，不能替代硬件。

本阶段实际验证结果、固件SHA、证据路径及提交见下续记录。固件构建期间不改C/H。
全goal M0～M5保持ACTIVE；TX UNCONFIRMED、生命周期、AUTO、安全、SLE、持续PCM、
校准时延和长测没有因本观测里程碑而完成。

## 软件验证，硬件待执行

- host-open-admission-20261113-r2：410/410；pool-1440的
  host-open-admission-pool-20261113-r1：411/411，均ASan/UBSan。最初r1被-Wconversion
  拒绝enum→uint8隐式窄化，原失败产物保留，修正显式且有界的状态编码后重跑。
- open-admission-tools-r1.log：118项通过，包括新原因解析反例与既有control/map/
  matrix/profile回归。主机模型与解析均不接触设备。
- build-open-admission-node1/2-20261113-r1：SDK exit0。315项组件C/H/CMake与两份
  主机模型快照及当前源码SHA一致，普通无线/PCM参数与pcm320-baseline.json相同。
  签名SHA分别为9aea158f5dee89cb2ee5ccba1a34b9a528d8ee3e9844cb505a284e9a24dd740d、
  a4167cfab43987b79e9cd8f43d382ce0f09b5226663516aae4595b2674750005。
- stack-open-admission-node1/2-20261113-r1：selected OPEN路径2816B不变；
  owning probe入口64B、退休单样本打印176B、报告入口80B。仍有ROM/间接调用/上下文
  排除项，不能写成全程序峰值；8192B Host任务及既有越界检测不变。
- 两角色组件SRAM输入段104357B。与**相同PCM配置**旧node1的103965B比较增加392B：
  session 360B、LLCP两binding合计32B；不是与空ISO组件RAM横向比较。不能混作整机
  Host/Controller/EM/动态峰值/栈预算。原生PCM池、credit及四槽工作timeline不变。

软件完整性索引open-admission-software-evidence-20261113-r2保存上述源码、构建、
审计、失败/成功模型、工具输出、命令和说明；索引完整性不等于硬件验收。下一安全
边界先复测此前G305/T301 ENABLE失败，原因证据与旧FAIL对照后再决定策略修复。

首次归档r1使用了旧临时汇总模板，且误把仍写入的自身日志列入索引；不作为有效
证据包。保留该草稿，改用r2，排除自身活动日志并更正元数据。SDK/模型结果不变。

## af7a62f8 两板实际观测：不是修复后整体通过

先G305/T301、再G301/T305，各完整45s观察窗口，使用上述两个签名镜像；flash/
reset exit及镜像SHA均匹配。目录control-open-admission-pcm320-g305/301-20261113-r1，
两个原control和完整map观察仍FAIL。没有丢弃失败轮次或改原结果。

| 角色组合 | G正式有效回调/消费 | T正式有效回调/消费 | 内容错/重复/补零 | 故障 |
|---|---:|---:|---:|---|
| G305/T301 | 300/294 | 300/297 | 全0 | G RELEASE -8 |
| G301/T305 | 300/294 | 300/297 | 全0 | G RELEASE -8 |

本轮合计1200正式有效回调/384000B、1182次有效数字消费，native RX错误0。
每轮G300、T305原生提交/装载/安全退休/Host取回，合计1210个TX均credit归还、
queued/inflight/DONE0。资源退休仍不证明空口成功，旧sent0/tx_error1210仍按
UNCONFIRMED解释，原pcm_tx_success失败不改。每轮G service seen305=pushed300+
stopped5，不能把这10个停止拒收算无线丢包。T每轮300=297消费+3 cancel_after；
G每轮300→294缺少公开释放明细，不能把合计12帧直接结案为STOP取消。

T侧各4个正式回调CRC样本由既有独立工具通过；G故障路径无CRC样本，不能称离线
逐帧验完1200帧。T实际源首末跨度分别3039928us、3039977us，305帧；G只有配置
3000ms及提交300帧，实际首末未导出。45s不是持续PCM时长。全部消费时间仍
unverified，无跨端校准/LA新测量，不构成100ms或新版低时延目标通过。

### 初始map与旧ENABLE失败的判别

两轮本次均完成OPEN，**旧ENABLE超时未重现，继续UNKNOWN/未解决**。G305的真实
快照由故障静止出口成功保留并独立解析完整：首次等待stage4/LLCP submit BUSY，
TCXO2459884us，reference seq88已存在，但revision/count0、timeline fault0、
native MAP pending0，未取得token。终态TCXO2800768us已READY，revision1、
effective22640、count1、approved/settled1、ready0、pending0，ACK身份token serial1，
最后checked MAP hook的reference及record结果均OK。111次阶段检查、34次等待，
原deadline4450573us，没有超期续命。可证明本轮“先等可信初始timeline再成功”，
不能证明旧失败同因，更不能据此修改sticky-fault政策。

另外三端未进入该fault-only通道条件，所以没有OPEN_ADMISSION记录，独立诊断
明确incomplete。G301端点RELEASE出错后，channel本身已正常退休，条件不满足；
不能把没有记录解释成OPEN无等待。此次没有真实失败OPEN的终态采集验证，相关
证据跨清理保留仍只有模型覆盖；不以成功OPEN替代失败路径验收。

### 仍独立失败的完整map与报告问题

两轮首event counter0及wire身份一致、effective/live SED map一致，selected/LM/SED
readback无错；但退休时latest5/count4/truncated1，完整父map证据仍FAIL，不能
事后补失落的revision1或删除truncated门槛。工作timeline不扩大，后续将初始接受
transition的旁路证据与运行工作history分账，明确长期观察能力与溢出边界。

G305另发现OPEN_CLOCK_RETRY在正常退休和随后的故障静止出口各输出一次（均count0），
严格解析因重复而失败；不据此推断发生两次retry，不忽略重复行。G301只有一次。
后续在报告生命周期修复中明确一次输出身份，保留本轮失败。两轮G RELEASE均超时，
仍优先隔离“先批量报告再提交SSAP响应”的阻塞路径；本次不延长2s、不同时修改
缓存/时隙/credit，也未证明全部超时均由打印耗时造成。

独立汇总open-admission-pcm320-hardware-analysis-r1.json复用原control、map及分层
PCM解析，原结果只读重算一致/哈希不变；admission-independent-r1保存每板reset/
boot选择偏移、原始/选中UART SHA、精确manifest、命令、各项检查和UNKNOWN。
硬件完整性包open-admission-pcm320-hardware-evidence-20261113-r1包含全部两轮
烧录、UART、固件索引、软件索引、失败/独立报告及临时编排副本。它不是整体通过。
