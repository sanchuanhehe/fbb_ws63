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

## cf08f2ed 两板记录与未通过项

四次应用区烧录/复位退出均0，镜像哈希与上述两构建一致。先G305/T301，后交换G301/T305；
两轮均正常协议建链、正式PCM后STOP/RELEASE，最终安装G301=node1/T305=node2并已停止。
本轮未操作GPIO/外设，没有逻辑分析仪波形或新物理时钟校准。

两端/两轮RADIO_REVIEW_SCOPE均version4。candidate2记录model−4（BUSY）、stage7（SERVICE）、
reason10（TIMING_UNKNOWN）、decision10（UNKNOWN），两个方向origin1、specified0。
独立工具两轮均核对原wire/PCM/父窗口与新预算记录，完整性通过；所有phase valid0、execute0。
这验证**真实OPEN已使用新预算语义并保留未知输入**，不表示时限模型可行或AUTO开始工作。
candidate1仍保留其时隙容量拒绝，未把未知时限伪装成无线容量问题。

| 接收端（轮次） | 正式有效RX/对端原生提交 | 整会话比例 | 有效数字消费 | 原生RX错误 | 完整帧Host迟派发 | 补零 |
|---|---:|---:|---:|---:|---:|---:|
| G305（首轮） | 283/304 | 93.0921% | 278 | 14 | 4 | 17 |
| T301（首轮） | 289/300 | 96.3333% | 285 | 11 | 0 | 11 |
| G301（交换轮） | 297/303 | 98.0198% | 292 | 2 | 1 | 2 |
| T305（交换轮） | 300/300 | 100.0000% | 296 | 0 | 0 | 0 |

整会话计数保留停止尾部，不作为稳态按期限交付率；一端单轮100%不能代表双向99.9%通过。
正式回调内容bad/重复/乱序、队满和ISR回调均0，仅覆盖实际交付的内容。原生错误分类仍未知，
不直接命名为空口CRC/MIC失败；首轮14/11明显差的结果单独保留，不与交换轮平均或删除。
预算影子在OPEN执行，本轮未改变实际wire的PHY/slot/周期/A/R/FT，不据短测宣称提升或恶化
由预算修正造成。正式有效字节及消费字节全量见独立hardware-summary的逐端字段。

| 本机软件观测 | G305 | T301 | G301 | T305 |
|---|---:|---:|---:|---:|
| 源实际生成首末跨度/us | 2990118 | 3028980 | 2990122 | 3018958 |
| 实际生成数 | 300 | 304 | 300 | 303 |
| 消费返回缓存min/max/us | 60423/61113 | 60881/61504 | 60342/60807 | 59470/62322 |
| 返回观测invalid | 0 | 0 | 0 | 0 |
| Host栈峰/8192B | 3400 | 3400 | 3400 | 3400 |

观察窗口45.188428/45.179645秒，源配置3秒，但上表为真实首末生成跨度；不是45秒持续PCM，
也不能证明首末间完全连续。消费样本278/285/292/296与实际core消费账相符；除T305一帧外
全部超过名义60000us。绝对播放轴不逐帧重置B，故相对当前帧完成时刻的实际缓存可略低或高
于名义目标；不能将此读成确定的物理漂移。CALIBRATED0，没有跨端100ms/30ms证明。

G305四次完整帧相对条件target偏差2059/2057/2226/2848us，超原2ms门槛59/57/226/848us；
G301一次2290us，超290us。首轮G有288片准入、287次派发=283有效+4Host迟到，另1片在
停止路径取消；不同单位及取消不混成新的无线丢包。其它原因账和原始失败快照保留。
原control-result仍为1440旧总分析不支持的FAIL/exit1，G侧原layered失败不改写；
新version4观察器通过只代表记录/UNKNOWN语义正确，不覆盖这些失败。

每轮G300、T304/303的原生提交=装载=安全退休=Host取回，队列/在途/DONE、公开TX/RX池、
关联、TXPD/buffer均0，credit2；可见正常退休对账成立。TX均UNCONFIRMED，即使原始状态
组合出现变化，也没有将其重命名为ACK/flush/timeout。消费后取消G5/T4逐端对账，栈overflow0。
这不是全部厂商堆/异常资源、1000次软件启停、自动恢复或普通SLE回归证明。

原始目录control-budget-origin-g305-20261105-r1、control-budget-origin-g301-20261105-r1；
独立权威聚合budget-origin-hardware-summary-20261105-r1.json，早期临时聚合含3个字段选择不符
的null仅为过程输出，不用于资源结论。原始UART、campaign、固件/哈希、正式工具及argv、
软件索引/commit-receipt和本阶段文档冻结于budget-origin-hardware-evidence-20261105-r1。

继续顺序：细分同一个Host post内生成完成、公开提交、native flush返回与r1判定的时间，
保留原生RX错误这条独立缺陷；据实测定位等待再优化。随后验证软件启停/旧代次退休，
推进真实业务请求与对端音宿预算、Host ISO/multi-SDU和正常0x25/26生效/回退。
有限观测不填成WCET，UNKNOWN不作为永久停止实现的理由；M0～M5及最终低时延目标保持ACTIVE。

## 2026-12-17　周期 BODY 的准入和派发分别核算

沿用 `1be3dda62` 的严格准入。仅启用于周期 BODY 且未启用 late-complete 的构建。
`ws63_service_channel.c` 的业务评审也向两个方向传递 `complete_before_delivery`。
无线末端加 Host 上界和时钟误差必须早于交付目标。等于目标保留失败方向、SDU
和服务超时。普通配置及历史评审沿用原算法。

在 `ws63_radio_planner.c` 单独核对本机 RX。完整帧的派发决定发生在回调可用
之前，完成准入也不保证派发。v5 的 `RADIO_TIMING_RESULT` 记下本地开放区间的
上限 2000 µs 和 `poll_result`。未取得可行模型时为 −3。已声明的回调上界等于
或大于 2000 µs 时为 −4，无法据此判定实际派发是否赶上。小于时为 0，仅表示
模型给出充分条件。保留原 `feasible`、时限、实际验收、`proofs=0` 和 `execute=0`。
未把 2000 改成 1999，未更改无线时隙、r1、缓存或额度。

用 `pcm_profile.periodic_review_policy` 在采集前与离线重放时校验同一份有类型的
声明，再从 UART 的角色、父代次、实际 wire、资源和两向时间输入独立计算。
旧通用检查中的 3000 µs 不适用于本批 Host=2000 µs 的 BODY 模型。旧 v4
通用入口的拒绝保留。新入口见 `tools/ws63_audio/README.txt` 的 v5 说明。

**主机结果。** 两种固定池 Clang 检查 1842/1842、1844/1844，18 组 Python
测试 400/400。覆盖角色互换、1999/2000/2001 µs、恰好到达、改写输入、字段
缺失和版本不配对。对 `control-cutoff-phase-g305-20261216-r1` 的 v4 JSON
逐项重放相同，原 FAIL 保留，原文件 SHA-256 为
`55615d142ac9a7924a8b61f41663af5ee82fcfaa9faa061317ce6a4ab6fe016f`。
仅在内存构造的 v5 记录，G 和 T 均得到候选 1 为 −3、候选 2 为 −4。
本项没有 v5 实板数据，未作物理延迟或自动切换判定。

证据在 `artifacts/ws63-audio/strict-receive-review-20261217/`，清单 25 项，
SHA-256 为 `f7a482771a68acf8af48f39739f65ae0186a0c1823694f4001e070bf68a75592`。
`changes.sha256` 记录参与文件，`tools-final.sh`、`old.py` 与 `synthetic.py`
分别保留测试、旧报告复核和合成对照。后者参数为上述 campaign 目录。

### v5 SDK 候选复核

源码 `24bab4dae73ffb8fd868bccab3442c3699fce455`，两个独立 SDK 构建都通过。
与 `6c8384925` 的两份 collect-adjacent 清单对照，`pcm_*`、`native_*` 参数
未变，`radio_*` 只变更评审版本。两端均保留 320 B/10 ms、Host 2000 µs、
时钟误差声明 250 µs、接收目标 60000 µs 及正常加密选择。每端复算 26 项
链接检查，核对源文件、ELF、应用签名文件和 FWPKG 内容。两份签名应用均含
唯一的派发结果格式串。离线配对经实际 campaign 准入函数，在设备入口前退出。

| 构建 | 计划设备 | 签名应用 SHA-256 |
|---|---|---|
| build-strict-receive-node1-20261217-r1 | 23121305 G | `7da2b6e73489a5e1c8c9ca91d7c6689548fd1cf161792d99687ecc47668d13cb` |
| build-strict-receive-node2-20261217-r1 | 23121301 T | `35de014c5041a453b7365bbd04e182439533f9398c223271f4944d0e0bfe8ecf` |

目录均在 `artifacts/ws63-audio/`。同级 `strict-receive-sdk-20261217` 保存
`build/build.sh`、两份构建日志、`build/link.py`、`build/pair.py` 和
`inputs.sha256`。在仓库根目录设置 `PYTHONPATH=tools/ws63_audio`，用 SDK
虚拟环境的 Python 依次运行两份离线脚本。归档 15 项，清单 SHA-256
`13ad3370886f4ec538dc6ab9dcf25a58dd85385460a75152c9d1ac8d3143cec2`。
本次没有烧录或实板运行，尚未用板端 v5 记录验证独立复算。
