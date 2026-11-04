# P1：事件机会、新包与周期适配边界

2026-11-04，前序实现923adaa21、角色交换证据e3d081f5。本文为标准及本机ABI审计，
没有改动运行固件、增大队列或把未验证参数加入能力。主目标仍是4MHz、48k24双声道双向加密
PCM和业务驱动AUTO；320B/10ms只作为已运行的隔离对照。

## 已核对的标准

复用本机T/XS10002-2025 V2.2.0 PDF（SHA256
`2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7`）及既有文本
`artifacts/ws63-audio/radio-reference-20261102-r2/T-XS-10002-2025_V2.2.0_.txt`，
印刷页43～45、50，§6.5.2.1～4、§6.5.3.1～2：

- 事件总数是每组最多可用事件；新包数是每组新数据包上限，二者独立。
- ACK/反馈、流控和有限丢弃期限决定后续机会如何使用，事件上限不保证每次都发送新包。
- 每组最小载荷计数由组号、丢弃周期和新包数决定；同一载荷的重复机会不能计新业务容量。
- 周期适配允许组周期为SDU周期的整数倍。每组所需无线帧数为
  `ceil(SDU最大值/PDU最大值) × (组周期/SDU周期)`，两个方向分别核算。
- 标准还规定发送收集和接收向上交付的时间关系。多SDU/组增加的等待必须进入期限预算，
  不能仅用平均吞吐决定可行。

因此10ms组/5ms SDU属于标准允许研究的周期关系；不是当前适配器已支持，也不意味着
可不修改计数/接收时间映射便投入运行。新包与SDU分片的数量关系必须先按适配定义核对。

## 本机库直接证据及推导

库 `src/protocol/bt/controller/bgtp/ws63-liteos-app/libbgtp.a` SHA256
`017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。
`audit_iob_abi.py`原先已提取大部分函数；本轮复用对象，仅补独立保留
`tx_prog_update_sed`和`reconfig_txdesc`，新增opportunity_findings。所有偏移是函数内相对地址，
env与EM SED地址域分开，不是Hi3322偏移或HCI单位。

| 本机直接指令证据 | 有限解释 |
|---|---|
| create_es_task +0x68～0x6a写env49=1；+0x1a读env100，+0x40～0x54把env104/108乘125 | 软件调度步长、组周期、整个预留时长；env49不是组内事件总数 |
| init_link_param +0x14～0x38由`(env100-10)/SED100`截为u8，写SED98/62/91和env346 | 原厂按简化公式生成事件数；当前owned初始化后会覆盖为已协商值，不能把该原公式作为通用容量依据 |
| event_start_config_sed +0x30～0x34写SED76；+0x48～0x58写SED62低13位；+0x5a～0x70写SED154[12:8] | 组计数、env346事件数与env353新包字段是不同输入，逐组重装 |
| cal_basecnt +0x0～0x4e；update_dataid +0x28～0x2a | `max(扩展组计数+1-flush,0)×new_packets`与辅助节点计数之差模32；组内机会数不在该公式中 |
| prog_hci_data +0x98～0xbe逐输入递增env224/228 | 原厂排队输入有连续载荷计数；不是每一个硬件重传都生成新计数 |
| prog_tx_node +0x1c～0x3e链接TXPD；tx_prog_update_sed +0x36～0x54遍历TXPD+10 bit7，写SED22 | 存在描述符链及起点选择；该bit仍不能升级为对端ACK或应用成功 |
| config_tx_flush_time +0x2c～0x56用SED62低13除SED98[11:8]，再乘第三实参+1和SED100，后加组/延迟/角色项 | 丢弃时刻并非只按帧长；需核查事件数/新包数及实参的语义、整除/取整；不是WS63 TXPLD_FLUSH位语义证明 |

这些是固定库的静态读取/写入链。没有完整证明多事件的RF执行次序、反馈抑制、重传率、
原生硬件容量、加密载荷计数连续性或实际业务时延。

## 当前源码的实际限制

| 实现位置 | 当前边界与扩展要求 |
|---|---|
| core/audio_iob_plan.c | SDU周期必须等于组周期；这是当前适配限制，标准允许范围更宽。未来改动须同时实现多SDU计数、逐帧期限和时间映射，不直接删条件 |
| platform/ws63_native_iob_start.c | 每方向new_packets=1、flush=1，父周期整除及整个预留落入父事件之间；这些检查继续保留 |
| platform/ws63_native_iob_config.c | 受所有者/代次控制写SED事件总数/env346；env49仍按每组递进。寄存器表达能力不代表正式发送端支持多个新包 |
| platform/ws63_native_tx.c::prog_hci_data | 每次生产回调仅选一个QUEUED槽，辅助计数直接取cal_basecnt。若只改成循环装载，同次回调会重复使用该base，不能据此支持多个新包 |
| 同文件source_origin | 仅10/20ms、组周期=PCM周期、事件数1，并基于新鲜生产参考安排绝对生成周期 |
| core/audio_periodic.c与公开播放层 | 现有分片/去重/交付不能自动证明多SDU/组的标准时间关系，需与新映射一起验证 |

当前PINNED候选是事件1、新包1、flush1，不包含额外同组重传机会。两原生credit主要用于
所有权周转；加credit不能凭空增加无线新包预算。

## 1440B/5ms后续研究路径，尚未准入

标准airtime计算已给出1440PCM+7协议+4MIC=1451B的4MHz/MCS10/16:1完整帧为
1403.25us，详见psk2-airtime.md。沿当前125us间隔/125us槽取整，每方向13槽，
双向一个事件26槽=3250us。只是已有计算模型的预算，不是新配置硬件结果。

若组仍10ms、每5ms产生一个SDU，单PDU/SDU需每组两个新PDU/方向。最少两个事件
占6500us，不预留重传。若事件保持5ms间隔，整个预留是8250us；按当前2.5ms起始相位及
0.5ms末保护，需要11250us，当前父10ms模型会拒绝。不能只把裸帧时长相加就说有余量。
将两个事件聚在一起在几何上可能缩短跨度，但需重新证明标准收集/交付、载荷及安全计数、
源准备时间、父占用/相位及30ms期限；不将这一算术方案发布为可用档位。

下一实现顺序：

1. 冻结PDU实际载荷/MIC/块对齐容量和1440B有界池；保持旧配置与资源分账。
2. 用标准周期关系生成单一组内新PDU计数/序号及逐方向服务机会，核对原生链消费、反馈与flush；
   ISR只做有界装载/退休，正式回调和供给仍由任务处理。
3. 单独验证多事件但新包1的重传研究、多新包计数、多个SDU/组及分片，不能混为一个验收。
4. 通过真实候选/容量/期限/父资源planner接入业务选择器，再进入正常变更事务与AUTO；
   缺证据的组合保持UNKNOWN/UNSUPPORTED，不将新纯算术计入PROOF_ALL。

## 复现和验收边界

```
python3 tools/ws63_audio/audit_iob_abi.py NEW --high-rate
```

命令只读本机固定库，不访问/修改设备。新增输出
`artifacts/ws63-audio/abi-psk4m-opportunities-20261104-r1/`有215个原生/Host对象、表和函数
输出哈希，逐项核对一致；result.json记录库版本、提取命令上下文及明确未知项。
本节源快照、标准文本摘要哈希、审计结果、复现命令及提交回执在
`artifacts/ws63-audio/psk4m-opportunity-evidence-20261104-r1/`。
此轮无新SDK构建或硬件测试，沿用e3d081f5两种物理角色短测及其全部失败；
不把静态审计算作RX错误修复、额外重传、1440B/5ms或AUTO通过。

## 周期需求与容量检查实现

后续基线0e62b8f3f。`audio_iob_periodic_measure()`已在实际`audio_iob_plan_build()`中调用，
不是只放在试算工具中：两方向分别生成SDU/组、PDU/SDU、所需新PDU/组，以及
收集跨度、收集加参考跨度、接收交付偏移和丢弃跨度。仅使用已经过宽度校验的IND字段，
输出事务性发布；单次固定常量数量的整数运算，无分配/时钟/设备操作。

计算遵循§6.5.3.2：`required=ceil(SDU/PDU)×(组周期/SDU周期)`，
收集跨度=`(SDU数-1)×SDU周期`；收集加参考跨度再加reference_delay；
接收首SDU交付偏移=`anchor_delay+(flush-1)×组周期`，丢弃跨度=`flush×组周期`。
这些时间不是实测排队或端到端时延界，未包含源准备相位、真实服务机会、处理/播放和时钟误差。
新PDU需求超过15返回UNSUPPORTED，属于所选IND字段和当前模型范围，不是芯片能力判定。

通用计划器此前没有核对分片所需新PDU数。本轮补齐必要条件：每方向需求均不得超过
声明的新包上限，也不得超过实际事件上限。多给事件不能弥补新包额度不足，反之亦然。
这只证明最小无重传需求有计数预算，不为剩余事件宣称可用重传率，也不取代完整服务证明。
通用测试中640B/164B的四片案例过去仅配2/3个新包，现正确拒绝；修正为每向4个后才能
继续验证几何。原运行640B/647B单PDU配置及320B回归不因此改变。

测量函数可表达1440B/5ms、720B/2.5ms或非对称需求，但实际计划器继续明确限制单SDU/组，
原生入口、固定池、源供给、SSAP能力及配置表均未开放多SDU/组。新增原生负面测试验证：
即使160B/5ms、两个事件在几何上可放入10ms组，仍在构造/读时钟前拒绝。
不通过删除周期限制来绕过尚未实现的计数、供给与安全路径。

验证与边界：

- `host-periodic-budget-20261104-r2`：139/139 ASan+UBSan组通过，覆盖独立期望向量、
  整数周期/最大字段/15PDU边界、方向隔离、容量不足、失败输出不变和旧建链回归。
- `build-periodic-budget-node1-20261104-r1`：SDK与链接检查通过，清单374文件哈希一致。
  signed SHA256 `1ea911f8bcb5ea2b4a7899b4a0c44073d8dacda179fe06b4acd881399e50591f`。
  仅构建node1，未烧录；不能算角色交换或新固件硬件通过。
- `stack-periodic-budget-node1-20261104-r1`：所选OPEN入口和2656B、考虑所选尾调用驻留2624B；
  helper编译器帧48B、plan_build560B、translate_owned624B。测量与wire编码顺序调用，
  不能机械叠加两条不同子路径。ROM、间接分发与上下文保存仍是未知边界。
- 音频组件SRAM输入段83364B，比前候选83324B增加40B（两方向的规范预算结果随plan保存）。
  不是整机RAM/动态峰值。当前硬件仍为923adaa21，其2984/8192实测峰不能移用给新候选。

源码、日志、源快照、构建/栈索引和提交回执保存于
`artifacts/ws63-audio/periodic-budget-evidence-20261104-r1/`。不计多SDU无线、额外重传、
1440B完整链路、30ms、RX错误修复或AUTO执行通过。

## 多SDU之前补核的调用语义（2026-11-04）

复用上面的固定库/已提取对象，不重拆参考库。重新核对原库哈希和result.outputs中以下3项：

| 已存函数文件 | SHA256 |
|---|---|
| evt_task_gle_iob_prog_hci_data.asm | fccca5fee39708b6bfd234a85eecb6001db3411c541f4e212cdd7314fc0989e2 |
| evt_task_gle_iob_config_tx_flush_time.asm | 4bf8d5a2bb49299ebc1aacd4300d0fdf0bcfbe95e49879726d6adbeac20895d2 |
| evt_task_gle_iob_set_basecnt.asm | af9997ccfa0c74468e2d0d59c8ee185bee750b61a8f8997ab5cde15413034357 |

直接证据：prog_hci_data +0x7e把a2置0，+0x8c设置a1=env，+0x8e设置a0=aux，
+0x90重定位调用config_tx_flush_time；该对象完整反汇编只列此一处该函数的CALL。
此前工具称第三实参为ordinal，只描述公式中的乘数，尚无证据证明它可直接作为“组内第j个SDU”。
特别是原厂HCI循环给所有新输入都传0，不能照公式把owned第二个SDU改成传1便宣称期限正确。
函数自身+0x44使用有符号div、+0x4e再截低8位，参数范围及整数取整亦需单独准入。

直接证据：set_basecnt +0x36～0x4e写SED64/66/68低7，+0x60～0x7a写70/72/74低7，
各为39位；cal_basecnt的软件扩展计算更宽。设计要求是每个实际载荷计数都小于2^39，
new_packets>1时不能只复用当前“扩展组号<2^39”的检查。还须验证post-increment env与
pre-increment SED基准、组内5位ID、丢帧/取消及新会话安全代次，避免循环装载复用nonce。
当前counter_begin和原生入口仍只准入new=flush=1，未改运行参数、源供给或硬件限制。

后续实现见`native-tx-counter-window.md`：实际owned producer增加最多两个新PDU的
组内编号／额度，保留SED与后增软件基数之差，39bit边界、重复调用、credit回收及
暂停恢复不重置额度。旧cal_basecnt测试stub逐调用递增的错误已纠正。这里的私有PDU
基础不取消本节正式单SDU/new1/FT1与A/R限制，也不代替收集／交付／RX／flush的执行。

这组结论是本机静态证据/推导，不是多事件、重传、flush结果分类或高SDU真机成功。
未重新生成旧result.json；audit_iob_abi.py后续输出措辞改为third argument并保留未知项。
本轮3项匹配及来源见proposal-snapshot-hardware-evidence-20261104-r1/reference-check.json。
