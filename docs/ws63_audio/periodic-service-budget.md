# 周期SDU服务时间轴与无线组起点

2026-11-04，前序 `151492f99`，当前4MHz业务自适应PCM goal继续ACTIVE。
这是时隙几何之后的逐SDU服务工作包，不将模型、原始参数或控制器退休当作应用验收。

## 先纠正组起点与同步锚点的混用

本机T/XS10002-2025 V2.2.0：§3.35、§6.5.2.1、§6.5.3.2.2和§7.3.2.37，
PDF SHA256 `2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7`。
复用已提取全文 `artifacts/ws63-audio/radio-reference-20261102-r2/T-XS-10002-2025_V2.2.0_.txt`，
重新核验SHA256 `19c117b710a66ca24a17defb6f90e77a62481675eba7cdbc6a3665fdc7a07ad5`，
与原result.outputs一致。未换版本，也未重新拆参考全库。

明确分开：

- ESTABLISH生效时隙及无线事件组起点；
- 事件组内部的时间同步锚点时延A；
- 时间同步参考点时延R；
- 服务周期P、组周期G、FT组数，以及实际消费时刻。

按§6.5.3.2.2的时间同步式，n=G/P：发送侧收集阈值为
`组起点 - (n-1)×P - R`，接收首SDU交付目标相对组起点为
`A+(FT-1)×G`，后续SDU按P间隔交付。它们不应反过来平移无线组起点。
标准部分描述对R有不一致措辞，本实现依据该节明确的时间公式保存其输入意义，
不据旧Host或某参考芯片偏移自行改变公式。

审计发现：旧`audio_iob_plan_build`把A传入`audio_radio_project`，原生适配又在父相位、
legacy起点和发布复核中使用同一A。这把服务交付偏移混成了RF起点的细时间。
该非零行为只覆盖过主机私有模型；已验证正式服务profile一直要求A=R=0，
所以不撤销已有硬件内容/回收证据，也不宣称旧非零模型证明过协议符合性。

修正后的通用plan只投影无线生效instant，保留A在`periodic.delivery_offset_us`中。
原生尚无按非零A/R执行SDU交付的机制，因此先检查字段宽度并明确UNSUPPORTED，
不继续用平移RF伪装支持。将来接入真正收集/交付时钟后解除此临时入口限制；
它不是标准或芯片禁止非零A/R。T的本地fine关联、30bit回绕、提前500us、父guard均保留。
`audio_radio_project`仍可投影显式物理偏移，命名/注释不再冒用标准SDU锚点时延。

旧private translate模型用A=1/124/37us制造物理fine的例子现改为非零拒绝；
T参考自带fine=0..124及30bit回绕继续正测，任意fine父窗口仍由独立预算模型覆盖。
新增反例要求：只改A=37→20000us时，RF组起点不动，而各向交付目标正确移动。
所有失败输出保持不变，静态不支持与当前父资源不足分别报告。

## 服务预算的真实缺口

统一slots预算只给几何、事件机会和新PDU计数；还需逐SDU核查：

1. 收集窗口及源产生相位/抖动，批次装载前是否已完成复制/准备。
2. 每个分片分配到哪个明确的新传机会，不能把所有NSE当保证新业务服务。
3. 最后一片到达加Host处理上界，是否早于该SDU的交付目标。
4. 交付、额外数字sink等待和时钟映射误差之后，是否满足准备完成→消费期限。
5. 新包计数/39bit nonce、credit、固定池和当前真实父窗口是否支持同一方案。

现有A=0、FT1诊断不能证明第3项：非零PHY传输结束在组起点之后，
而该公式的交付目标在组起点。实际任务回调和60ms sink确实收到内容，
但尚未按上述r1执行标准周期交付；不能因此宣布完整同步协议或30ms目标已通过。
既有正式回调内容统计继续保留，不能用改验收器覆盖这个时间契约缺口。

多SDU也不能直接循环旧owned装载：本机原厂`prog_hci_data+0x98..0xbe`将
env224/228连续计数给aux16/20并逐新输入递增；目前owned每次直接cal_basecnt。
本机cal_basecnt/set_basecnt/update_dataid和原始HCI循环已在radio-opportunities.md审计，
本轮不重复提取、不声称新发现。需要下一步实际实现安全的逐载荷映射及空批次/取消规则。
flush第三参原厂仍逐输入传0；不可擅自称作组内SDU ordinal。

下一步将以上约束实现成C端有界服务预算，明确每SDU准备、机会、交付、消费及误差，
用于业务planner；它不替代本机能力、对端接受、资源快照、加密和真实原生执行证明。
当前单SDU/组、新包1/flush1限制保留；不直接放开5ms或将旧mono10ms称成stereo5ms。

## 组起点修正验证

默认host-group-start-semantics-20261104-r3：148/148 ASan+UBSan通过；
大池host-group-start-semantics-pool-20261104-r1：149/149通过。
r1初版新增反例在检查原oracle seen之前清零fixture，导致测试自身失败；另有非零delay
遇到大父占用时先报RESOURCE的次序问题。r2修正fixture后仍保留后一失败；r3将明确
不支持的delay宽度/能力检查提前，未放宽parent/airtime或改成功门槛，全部失败日志保留。

SDK build-group-start-node1-20261104-r1构建/链接检查通过，404/404清单哈希一致；
signed SHA256 f9907fb6e9ff6e87d25358ee0a92783631424fa7794b2ccce694542f67ed3135。
stack-group-start-node1-20261104-r1：所选OPEN2720B、构造2880B不变；
组件SRAM输入122988B、RW122974B不变，非SRAM代码/RO142992B；ROM/间接/context未知边界不变。
仅构建node1，未烧录；硬件仍为151492f99记录的8066c924两镜像，不移用其硬件验收。

复现命令：
```
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
TMPDIR=$PWD/artifacts/ws63-audio/native-start-milestone/tmp python3 tools/ws63_audio/build_audio.py NEW_BUILD --control-node 1 --service-db --service-properties --service-config --service-channel --pcm-session --pcm-secure --pcm-layout-capture --pcm-tx-align4 --parent-fresh-pair --pcm-playout-tracking --pcm-duration-ms 3000 --parent-timeout-ms 2000 --iob-open-lead-events 20 --startup-policy ready-gate --pcm-psk4m --pcm-1440-pool --pcm-1440-session --pcm-1440-event-margin first
python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/NEW_BUILD artifacts/ws63-audio/NEW_STACK
```

完整源快照、失败/通过日志、标准摘录定位、固件及提交回执索引：
artifacts/ws63-audio/group-start-semantics-evidence-20261104-r1/。
未新增执行支持，不计完整标准服务、实际AUTO、5ms/30ms或M0～M5通过。

## 逐SDU必要服务条件的C实现

新增`core/audio_iob_service.h/.c`，输入线上ESTABLISH参数、两向完整PHY时间上界、
每个PDU明确分配的新传event索引，以及各向源相位/抖动、提交上界、批次装载cutoff、
Host处理上界、额外sink等待、时钟转换总误差和消费期限。索引为传输先/后顺序，
不固定绑定J-Link或应用客户端。所有时间在同一组起点坐标系计算，不相减两块板时钟。

执行顺序：

1. 复用标准wire宽度/周期分片和统一slots计算；NSE与new_cap分别检查。
2. 每方向明确列出全部所需新PDU的递增机会，未列出的event不算可用新包或重传保证。
3. 源ready最早/最晚时刻须留在正确周期窗口；最后一个SDU的ready上界加提交时间，
   不得超过声明的装载cutoff。cutoff又必须早于所分配首个新传机会。
4. 每SDU的最后分片RF结束加Host处理和时钟误差，须早于该SDU的标准交付目标。
5. 标准交付目标加额外sink等待，减源ready最早值并计时钟误差，逐SDU核对消费期限。

当前只表示两个连续周期源、每方向每组一个批次装载，burst_limit必须1；
不是所有突发/禁发窗口/多成员/动态重传模型。每SDU输出准备区间、末片RF结束、
标准交付/消费时刻、时延模型上界及首尾event。batch_payload_bytes只是该组载荷，
不能当跨组等待、公开池或Controller EM的完整峰值预算。

输出由planner工作区持有；两个有界pass先校验全部方向/SDU，再发布，错误时整个输出不变。
没有完整输出的深栈副本、无保护static、堆、时钟或设备操作。调用者须提供不变且互不重叠的
输入/输出/error，并串行调用。零时钟误差仅是显式理想模型，不证明实际校准为0。
模型成功不写任何AUDIO_PROOF_*、不授权协商或执行。

### 可复核的2×5ms例子

此例只是时序算术，未验证4MHz/双SDU原生执行：G=10ms、P=5ms、两个1440B SDU/向，
两次13/13槽exchange，完整PHY上界1404us/向。R=2500us、源在收集阈值后1000us准备
（±100us）、submit≤500us、cutoff=-500us；A=8000us、FT1、Host≤1000us、
声明时钟误差≤100us、sink额外等待0。

| 项目，单位us | 第一SDU | 第二SDU |
|---|---:|---:|
| 源ready区间 | [-6600,-6400] | [-1600,-1400] |
| 先发方向RF结束 | 1404 | 4654 |
| 后发方向RF结束 | 3029 | 6279 |
| 标准交付/消费目标 | 8000 | 13000 |
| 最坏ready→consume模型界，含声明误差 | 14700 | 14700 |

反例：R=0来不及在cutoff前备齐；A=0/FT1在RF收齐前要求交付；额外加20ms sink等待
超过30ms。first改为17槽仍可有逐SDU算术结果，但两个17/13 event占7500us，
在当前父相位/保护下被独立parent预算拒绝。不以某一子模型通过掩盖另一失败，
更不把13槽PHY最低预算当成实际处理已支持。

### 验证与实现边界

- host-periodic-service-20261104-r2默认149/149、host-periodic-service-pool-20261104-r1
  大池150/150 ASan+UBSan通过。覆盖不对称周期、四片的末片收齐、精确截止边界、
  Host/提交/时钟误差、非法/重复/缺失event、突发拒绝、最大字段/32bit以上时刻及失败不发布。
  原baseline、四种1440诊断、安全和停止模型保留。
- audit_service.py复用通过的C binary --dump，由独立离散事件模型核对2880个合成32B/350us
  配置的每SDU坐标与结果，零差异：284满足模型必要条件，1400准备不足、960源窗口越界、64交付过早、
  172消费超期。只是模型输入集，合成airtime不是新PCM/PHY容量。Python不成为设备策略。
  test_audit_service.py另有5项独立向量/枚举检查通过。
- build-periodic-service-node1-20261104-r1 SDK构建通过，384/384文件哈希一致；模块C/头与
  当前源码逐字节相同。函数目前**没有正式运行调用者，已被链接GC移除**，signed仍为
  `f9907fb6e9ff6e87d25358ee0a92783631424fa7794b2ccce694542f67ed3135`。
  不能写成AUTO或原生服务已接入。编译器su仅给measure368B/frame80B，不是实际链接路径/
  ROM/context峰值。SDK之后只新增host dump入口，生产模块哈希相同。
- 本阶段无烧录/复位、无新硬件结果；硬件仍为8066c924c两镜像。

```
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/audit_service.py NEW_AUDIT --host-build artifacts/ws63-audio/NEW
python3 -m unittest discover -s tools/ws63_audio -p test_audit_service.py
```

原始CSV压缩记录、源码/命令/结果见periodic-service-evidence-20261104-r1和
service-timeline-audit-20261104-r1。实际供给、安全计数、新传机会、处理/时钟误差上界及
定时交付仍须实现和实测；不能用声明值代替证据。多SDU/非零A/R未开放；实际AUTO、
5ms stereo/30ms、恢复/安全/SLE/长测及M0～M5仍未完成。

2026-11-04 定时接收原语见timed-receive.md：同一有界装配池保留完整SDU，push不回调，按不可变delivery/deadline由任务poll交付；慢回调重读时钟，错误／倒退保留所有权，next_delivery供未来绝对wake。尚无真实协议时钟映射／生产初始化者，不开非零A/R、不把LOCAL目标塞入source reference。完整标准服务与实际AUTO仍未完成。

2026-11-04 收集边界补充：标准6.5.3.2.2以发送端接收高层SDU为t0定义，生成完成／公开复制接受／原生SDU接受须分账。当前ready模式是保守声明，不概括所有标准合法生成模式。后续需把本机实际服务接入点绑定到collect窗口；真实生成到消费期限保持独立。详见timed-receive.md末节及原标准文本2678段起。

## 2026-11-18 固定事件安排的业务 A/R 初选（软件阶段）

承接4c7cea79e的完整SDU定时BODY桥接。本次不新建时隙计算器，不改变实际板端的
缓存、r1、2ms门槛、credit、PHY或调度安排。`audio_iob_service_derive()`复用同一
layout/policy/frame和完整service checker，为**新的候选**计算共同A/R；已接受事务
和已安装wire不能通过本入口悄悄重定时。

令G为组起点，P为本方向周期，S为组内SDU数，j为SDU序号，FT为flush组数：

- 以R=0求 ready_latest=−(S−1)P+phase+jP+jitter；
  R下界=max(0, 两方向各SDU的ready_latest+submit_bound−producer_cutoff)。
- 以A=0求 delivery=(FT−1)G+jP，末片radio_end来自声明的新PDU事件映射和
  完整PHY上界；A下界=max(0, radio_end+host_bound+clock_error−delivery)。
- 向上取整到调用方明确给出的工程quantum，满足24bit字段和显式min/max。
  125us可作实验量化策略，**不是标准要求所有A/R为125us倍数的声明**。
- 用同一完整checker再检验源窗口、容量、slot、重组、Host、播放和生成至消费期限。
  仅满足两个下界不能绕过播放/期限失败。对固定事件模型，更大的A/R不能修复这种
  播放/期限不足；应另选并正常协商候选，不能移动已接受r1掩盖迟到。

缺失完成/派发/消费/时钟输入仍BUSY，范围不足UNSUPPORTED；期限TIMEOUT仅为模型
拒绝，不是实际发送超时。失败不发布结果；输入/输出/error重叠拒绝且无写入。
无堆、全局scratch、新队列或扩大池；小wire副本不替代Controller资源复核。
`audio_iob_business_measure()`可显式传timing_limits，完整PHY/分片/父预算后推导；
NULL保持旧模板A/R。失败不得回退模板，最终A/R在同一标准wire及service结果中。
现有post-install `ws63_radio_planner_review()`仍保持旧语义/零执行proof，未偷偷启用。

测试复用现有C入口：test_iob_service --derive、test_iob_business --timing及
test_iob_pair_pipeline_{plain,secure} ROLE 8。后者把推导值经56B codec往返后，输入
实际定时提交桥接→标准BODY→原生owned复制/退休→身份拆头重组→条件r1任务派发→
正式core回调→完成时刻起算的绝对数字sink。两角色、明文/MIC查询模式均覆盖。
完整PHY来自现有airtime，接收完成夹具不早于模拟RF结束；时钟/构造器/传输/MIC查询/
退休仍为夹具，不是实际空口、安全、校准、正常控制建链或固件自动选参证据。

已知向量：2×5ms/1440B、13/13槽、1404us、phase1000±100、submit500、cutoff−500、
Host1000、clock100时，量化1us得到A4129/R2100，量化125us得到4250/2125；
经business的一槽首向余量使14/13槽时得到4375/2125。不是部署默认值。
24个固定映射/FT/不对称周期/播放原点场景，另穷举同一旧完整checker的88920个
125us网格点，核对分量最小性；旧独立Python模型继续验证旧checker坐标，不能将
上述有限网格推广成所有无线安排的最优性或实际最坏时延保证。

本轮结果和复现入口：`artifacts/ws63-audio/ar-derived-software-20261118-r1/`；
最终验证后写入review/index及源码绑定。初次focused测试的LSan沙箱限制与FT2接收
缓存不足夹具断言保留在ar-derived-focused-20261118-r1，后续使用既有ASan/UBSan
策略（detect_leaks=0）和明确60ms模型期限/20ms FT2模型缓存；没有放宽生产验收。

仍须在正常CONFIGURE/OPEN中采用、校验这份候选，并衔接原生时间/源相位和周期RX；
默认SDK BODY仍FIFO/LOCAL。未允许BODY+TIMING宏组合，未添加支持能力，未触碰板端。
RF头部生成/剥离责任、实际AUTO更新/读回、高格式低时延、安全恢复、普通SLE硬件与
长测、M0～M5均保持未完成；不以本软件阶段替代。

本轮最终验证（源码绑定见同目录review.json和提交后release-binding.json）：

- 最终640/1440池ASan+UBSan主机测试1215/1215、1216/1216；新增6个CTest，
  各池另独立重放6个C入口。24场景88920网格点通过。最终BODY夹具采用显式
  250us源抖动/时钟预算覆盖其条件投影区间，旧100us夹具保留，不宣称物理校准。
- 原独立Python oracle的2880个service及1080个business配置零差异；工具1330项
  通过。不是独立求解器/RF验证；SDK前后只有Host测试误差夹具调整。
- BODY、timed1440、普通SLE各node1 SDK构建通过，见build-ar-derived-*-node1-20261118-r2。
  433输入中432与最终一致，唯一差异为未编入SDK的Host test_iob_pair_pipeline.c；
  **全部生产C/头/配置一致**。第一次SDK driver143终止、无最终manifest的r1保留不计通过。
- signed SHA256：BODY `e3e8f02bfb9c5c922d688786ac30200318a59401c19310bc1142a8dc438132cb`；
  timed1440 `196e7d031722cfd52683ddc40852ac5703ab11b8c3a01f21416cffab90014b89`；
  SLE `b20d0b58c8d1205beabed6aee06d3dab4ef86aad07df34c5227f2faec49b6fb5`。
- SDK actual linked derive已因business的可选分支被保留；platform仍传NULL，
  `body_submit`仍调用FIFO，timed BODY桥接仍被GC。不能把符号存在算作运行调用。
- 静态SRAM和共享池不变，代码/只读非SRAM输入段增加908B；栈分账详
  host-stack-budget.txt。无新硬件水位、烧录、复位、RF改接或QEMU执行。

2026-11-18 edfaffb8a后接入正常服务consumer：配置/提案/native复核使用同一派生
A/R，源任务相位与下一r1也纳入初选。只满足当前SDU的source cutoff/RX lower bound
会遗漏上一组r1的Host义务，不能据此启用固件。已复用source_phase_measure进行
最多80步R搜索（先固定最小A），并将真实源任务due→返回0..3000us映射为ready区间，
避免将上界当精确时长。完整方法、实际C链及尚未开放的SDK边界详sync-frame-contract.md
当日“正常服务consumer”节与body-periodic-channel-software-20261118-r1。

### 2026-12-17　完整帧须在交付目标前就绪

复用 6351bed6c 的 control-cutoff-phase-g305-20261216-r1 两端相同
56 B OPEN 及预算。原始业务帧准入晚 G 2、T 7，派发晚均 0。
以下实验只用其配置重放主机 C，时钟与排队由夹具提供。

在 2643be89d 上，真实 audio_periodic_push_identified_resolved 在复制完成
读点等于本地目标时返回 TIMEOUT。原服务模型在等号处仍允许。按两向
350 µs 帧、第二向 500 µs 偏移、250 µs 时钟假设，分别提交 2025 和
2525 µs 的假设 Host 值便能复现。当前 2000 µs 假设尚余 25、525 µs，
无法据此解释原轮迟到。不存在已经校准的物理误差上界。

新增每方向 complete_before_delivery。严格模式拒绝
`radio_end + host_bound + clock_error >= delivery`，返回具体方向和 SDU。
按整数微秒求新候选最小值时也应用同一开区间。仅新提案可参与量化，
已接受 wire 只校验，失败不修改输入或发布半成品。普通周期 BODY 在
初始双向推导选择这项策略。通用模型默认仍用闭区间，晚帧对照另计。
business 按逻辑方向传入，G/T 交换时一同换算。原 WS63 方案仍为
A=3125、R=6500 µs，两个方向的条件预算仍为 69850 与 70350 µs。

明确区分本地派发开区间 2000 µs 与正式回调可用的 2000 µs 条件值。
前者替代五处同值常量，后者未重解释成 1999 µs。已就绪帧在目标后
1999 µs 派发为 VALID，2000、2001 µs 为 LOST。仅依据回调上界不能
证明实际派发赶在截止前。此节的业务复算显式传入严格位，线上运行中的
评审及实际调度能力另验，保留 proofs=0、execute=0。

复现用 `bash artifacts/ws63-audio/strict-receive-model-20261217/verify.sh`。
同目录 before 记录原版及负例，explicit 为严格输入。96 组 355680 个
网格点核对最小性。Clang ASan、UBSan、LSan 全量 1842/1842、1844/1844。
30 项清单 SHA256SUMS 摘要为
`b174d4f8ba6dcfd128d391763dbd155aa97d90825b7a88030cea2135e195575b`。
没有新增 SDK 构建、设备轮次或 RF 采样。
