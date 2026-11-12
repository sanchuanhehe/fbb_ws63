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
