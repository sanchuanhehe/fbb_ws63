# 业务预算：接收完成起点、绝对播放轴与未知响应界

2026-11-05，基线2fa189eb，接续runtime-time-observation.md。goal ACTIVE；不降低
48kHz/LE24/stereo/5ms/1440B/4MHz/双向加密/≤30ms与原M0～M5要求。
复用现有PHY/slot/parent、service/business、资源租约及Host planner，不另建时隙计算器。

## 已纠正的输入错误

旧路径把AP buffer_ms×1000填入business.playout_target_us，再直接变成service.sink_delay_us，
后者明确表示r1之后额外等待。新真实消费轴已从完整SDU完成区间起计缓存，继续这样相加会
重复计算交付前等待。原条件模型和原失败数据保留，不能事后把旧73750us改说成新模型结果。

业务内部ABI保留schema1/112字节规范编码；新schema2/120字节为每方向增加显式origin。
origin0=交付后额外sink等待，origin1=接收完成起点的名义缓存。v1不能夹带origin1，未知版本/
origin拒绝；新编码两方向各增加uint32 origin，不改PCM、SSAP或LLCP标准线上格式。
旧默认版本和编码常量保留；调用方选择v2需使用新的120字节容量常量并检查返回长度。

Host在`WS63_AUDIO_PCM_RECEIVE_BUDGET`时，使用实际已配置AP的缓存和origin1，
其余构建继续schema1旧模型。`audio_rx_info.reference_us`仍指校准源生成时刻，不挪用。
这里仍是**诊断业务请求**：本机RX的AP2缓存与`receive_init`一致；本机TX方向从AP1取的
值只作为对端接收缓存的请求占位，不能把源AP缓冲语义称为已确认的对端RX缓存。
双向目前同为60ms不证明非对称配置已核对。正式AUTO还须由真正业务合同提供请求，并与
对端音宿配置/接受事务逐项确认；现有UNKNOWN/peer/ALL-proof门控不会因此获得证明。

## 同一预算结果的时间轴

对第s个SDU，令D_s为协议r1+sP；L_s为最后一个已声明新传分片机会的起点，
F为完整保守PHY时长，H为RF末片结束至本机完整SDU确认的声明上界。
收集窗口、源jitter/submit、PHY、分片及事件映射仍由原模型计算。

新模型先得到覆盖任一首有效/重缓冲SDU的**共同相位区间**：

```text
phase_min = min_s(L_s − D_s)
phase_max = max_s(L_s + F + H − D_s)
计划消费区间(s) = D_s + [phase_min, phase_max] + B
消费返回上界(s) = D_s + phase_max + B + consume_response
```

这里把L_s作为保守的最早软件确认起点；完整PHY时长F是结束上界，不能拿它当结束下界。
区间属于同一首帧/重缓冲建立的绝对序号轴，后续按P推进，不逐帧改成实际arrival+B。
时钟转换、完成区间与后续phase tracking的不确定性须由独立clock_error覆盖；零值只有在
调用者明确指定相应位时才是“理想模型声明”，不能解释为物理误差已测为0。

除了原`radio_end+H+clock_error≤D_s`等条件，还检查正式回调可用时刻严格早于最早播放：

```text
D_s + delivery_response + clock_error < D_s + phase_min + B
消费返回上界 − source_ready_earliest + clock_error ≤ 业务deadline
```

等于最早播放也拒绝，保护首帧必须在建立播放轴前可用的准入条件；这是本地工程策略，
不是将某个未查到的数值容差写成标准要求。delivery_response和consume_response分别包围
协议目标→正式回调可用、计划消费→consume回调返回，不能只用旧2ms丢弃门槛代替它们。
consume_us在origin1结果中表示含consume_response的消费返回上界，旧origin0语义保持。
两种结果均是以调用者条件为前提的模型；不是实测值或硬件证明。

该计算只枚举明确的新传机会。未指派的重传、FT跨组接收/nonce、多SDU原生执行及更新支持
仍须独立证明，不因相位算术正确就获得能力。首帧之后丢失/补零不产生成功数据；重缓冲
需按原生命周期建立新轴。运行更新的轴/在途帧/代次过渡依然走正常协商与实际生效。

## 未提供的界保持UNKNOWN

service策略的timing_specified位分别对应completion、dispatch、consume、clock四项。
origin1缺任一项，返回BUSY及TIMING_UNKNOWN，输出不发布半成品；指定了不合法字段则
DATA，预算已确定不足则TIMEOUT/PLAYOUT或DEADLINE。缺输入不是容量不足、无线失败或
超时，也不能当作值0。指定全部位只表示明确声明条件，不提供WCET、SERVICE或ALL证明。

最新两映射短测只给有限最大值，Host/IRQ/慢应用和物理转换的完整界尚未建立。因此真实Host
review将四项标记为未指定；当前同PHY候选从旧“条件可行、无证明”进一步明确为
model=BUSY、service reason=TIMING_UNKNOWN、decision=UNKNOWN。影子review不安装参数，
不阻断原隔离诊断流，也不伪装完成业务AUTO。source/旧Host的3000us仍只是冻结的历史
诊断声明，不拿这两个数字或实测最大值补成新执行证明。

## 资源和观测贯通

business将同一origin/B/response条件传入service；候选输出保留共同相位区间和逐SDU
consume返回上界。公开RX租约检查`consume_us−delivery_us`所需的实际交付后持有预算，
不再把完整B作为另一份sink等待。native、periodic、public仍是三个独立资源池；
未知arrival/退役/完整快照照旧BUSY，不增加credit或载荷槽。停止后实际退休仍独立对账。

Host quiet report与manifest版本升为4（仅新receive模式），成对检查，旧1～3保留各自语义。
RADIO_BUSINESS带schema/origin，RADIO_TIMING_INPUT带四项指定情况和响应声明，
RADIO_TIMING_RESULT关联slot/candidate、原因、方向/SDU与有效相位区间；无效结果不冒充0相位。
独立Python观察器复算共同相位和期限，缺界只能验证UNKNOWN记录完整，不能输出可执行成功。
正常固件无逐帧打印、堆或新增PCM队列；工作区和记录仍归同一Host通道所有。

## 验证及未完成项

默认host-budget-origin-20261105-r1 230/230、大池pool r1 231/231，ASan+UBSan通过。
覆盖schema1编码不变、v2编码/拒绝、不同方向/周期及分片、共同相位不随arrival重建、
回调恰好/早于最早播放的边界、未指定/坏位、失败不发布、租约不足与停止资源回归。
其中显式理想条件的资源模型：B=10000us，但G交付后只需4654us的公开持有预算；
4653拒绝、4654接受。此为独立模型边界，不是WS63实测安全持有保证。
Python工具新旧版本及反例102项通过，日志budget-origin-tools-20261105-r2.log；
这些局部时间账不修改旧control总判据，也不将主机结果写成硬件通过。

build-budget-origin-node1/node2-20261105-r1串行SDK通过，两端各255份C/H匹配；
清单472/472和463/463。signed SHA256分别：
`5f2c68da4ea817c25fd3a98bf29e0ef8b7407096551de428f594ff7b40d1e404`、
`330cd5c6f3dfac66ceaa08ba8d7351a8ec86e3bf08a6b903100b9377e68844ee`。
node1组件SRAM输入147433B（RW147405B），比719f6f5b增加608B元数据，不含厂商全栈、动态、
Host栈/IRQ或EM；代码/RO190474B另账。所选OPEN/构造2720/2880B不变；query336B、
evaluate736B、business288B、service384B、frame80B、phase16B为局部入口，非整体峰值。
原8KiB/7KiB工程门槛继续，ROM/间接/异常/硬件水位另验。

复现（不访问设备）：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_business_review_evidence test_service_timing_evidence test_pcm_profile test_control test_stack_audit
python3 tools/ws63_audio/business_review_evidence.py RUN --phy RUN.phy.json
```

原始模型/构建/固件、源快照、命令及独立哈希在artifacts/ws63-audio/budget-origin-evidence-20261105-r1，
提交receipt另存。本软件里程碑尚未烧录/复位，不能计硬件通过。
下一步先核对新预算记录与正常诊断流、停止回收未受破坏，再细分Host生成/提交/flush和
周期处理的同post等待，以证据优化响应；随后继续真实业务初选、0x25/26生效/回退及低延迟目标。
不通过更换2ms、移动r1或放宽原判据获得完成；安全/SLE/恢复/长测均仍未完成。
