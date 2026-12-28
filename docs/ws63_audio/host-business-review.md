# Host 业务快照与完整无线预算评估

2026-11-05 最新接收预算起点纠正见[business-receive-budget.md](business-receive-budget.md)：
新receive模式使用schema2/origin1与共同绝对播放相位，不再把整份缓存当r1后的额外等待。
Host响应/时钟界缺失明确UNKNOWN；下面schema1/旧影子和原始结果保留历史范围，不作新执行证明。

2026-11-05 口径纠正：`SAMPLE`保存正式回调的全帧CRC及身份，工具按旁路序号重建期望
模式并独立复算CRC；不是首4份原始全帧payload捕获。下文旧“独立完整payload捕获”表述
予以纠正，原UART/工具输出不改；应用逐帧内容检查与独立CRC见证也不能混为一项证据。
最新跨组资源/角色交换见[cross-group-resource-budget.md](cross-group-resource-budget.md)。

2026-11-05，起点 `bffca069e185e43aa5f042fa194793530248841c`。纳入当前 ACTIVE goal，
这是 P0/P1 的实际调用接入小里程碑，**不是可执行 AUTO 初选或运行中切换完成**。
原 M0～M5、最终 48kHz/LE24/stereo/5ms/1440B/4MHz/双向加密/≤30ms 不变。
仍保留 320B/10ms、640B/20ms、1440B/10ms mono/60ms 对照。测试未改变无线时隙、
credit、优先级、r1期限或播放缓存，也不把未知 TX 结果改为成功。

## 固定参数及参考复核

旧 `proposal()` 的 46/23 已在先前提交由完整 PHY 与统一 slot/parent 计算替换。
`8ab0bf71` 又把原生 PHY 安装改为解析接受 wire；不能据此称业务自适应已完成。
本次不重复参考反汇编。既存 `radio-schedule-reference-20261104-r4/result.json` 的
30输入/24输出逐项 SHA 再核一致，记录 `business-review-schedule-recheck-20261105-r1.json`。
完整参考与纠正保留在 [radio-slot-budget.md](radio-slot-budget.md)：

| 证据级别及事实 | WS63 选择 | 实现/验证边界 |
|---|---|---|
| D/I：3322/3372 Host组字段250us，控制器×2成125us；逐方向完整包时长＋间隔后取整，累计双向/成员跨度 | PCM周期、组周期、NSE、方向offset、A/R、FT及sink分开计算 | 复用 `audio_iob_business_measure` 与既有独立 PHY oracle；不复制私有偏移/MCS数值 |
| D：WS63 接受wire、实际预留TX块及当前RX占用可由所有者读取 | 正常 OPEN 在TX预留/暂停、RX初始化后冻结输入 | `review_business`、`ws63_native_tx_capacity_get`；两者仍在Host上下文 |
| S：1000us前保护/500us后保护、T提前4槽、父周期整除与完整间隙模型 | 保留且分别计入预算 | 是当前适配器政策/本机安装约束，不宣称通用芯片极限 |
| U：参考ROM完整airtime/运行切换效果；WS63全Host响应界、时钟误差界、跨组租约 | 预算结果不获得执行权 | `proofs=0`、`selected=0`、`execution_authorized=0`；不能代替正式协商、安装及确认 |

没有把载荷字节数除裸速率作为airtime，也没有把接受的14/13线性缩放成其它档位。
保留的头部容量政策为“接受PDU−接受SDU”差额；重新推导PDU上限后完整计算MAC/PHY
相关模型。该政策不是所有PHY、加密模式及分片的普适ABI。参考额外+4仍不贸然命名。

## 实际接入与所有权

`ws63_service_channel.c::work_open → review_business → ws63_radio_planner_review →
audio_radio_review → evaluator → ws63_radio_candidate_query → audio_iob_business_measure`。
这是正常 OPEN 的影子评估，不参与本轮的原服务提案或设备安装选择；当前固定配置仍需
原 CONFIGURE/peer/native 检查。没有返回虚假的AUTO/更新成功。

- 业务需求由正式 AP 的 rate/bits/channels/SDU周期和buffer_ms生成，逐方向重算PCM字节。
  本轮显式使用旧基线100ms observer期限；不能把它当成最终stereo5ms/30ms请求。
- 正式接受wire、父连接duration/interval、实际preflight phase、T提前量、安全状态一并冻结。
  不用已经过去的30bit instant做无符号模运算推phase；2^30不是父周期整数倍。
- TX容量在IRQ锁内只读两节点，区分FREE/QUEUED/INFLIGHT/DONE，DONE在take前仍占用；
  `buffer_bytes`取对齐后两块实际容量的较小值，含MIC容量检查。失败输出不变、不消费credit。
- RX native PDU槽与周期重组SDU槽分别计数；这只是当前本机容量必要条件，不是对端credit。
- 评估后重新检查原父连接、TX容量/状态和RX占用；期限不超过原OPEN期限与100ms快照寿命。
  计数前后相等不能排除ABA，也不是跨组持有租约，不能由此得到RESOURCES证明。
- 工作区归通道所有，显式busy、parent代次和配置epoch隔离；无无保护全局scratch、堆分配
  或ISR应用逻辑。前4次OPEN评估保留完整输入与结果，其余计omitted，不逐帧输出。

评估器对缺少peer/bench证据的候选仍计算条件容量和期限，便于定位拒绝原因，证据门槛不变。
当前源码目录表 v1 仅有默认GFSK1M及显式PSK4M/MCS10实验元组；不同PHY/SDU/周期仍缺
peer范围，多SDU/多fragment/NSE不等于当前native支持。声明source≤3ms、Host≤3ms、
ready250us、clock_error=0只是模型输入，没有以有限短测填成未来上界。条件可行仍为UNKNOWN，
必要时明确NATIVE/PEER/RESOURCE拒绝；不会填入ALL证明。

## 可复现验证

以下目录均在忽略的 `artifacts/ws63-audio/`，源码/工具/本说明入Git：

- `host-business-review-20261105-r4`：214/214 ASan+UBSan；
  `host-business-review-pool-20261105-r4`：215/215。覆盖容量、对齐后剩余空间、DONE持有、
  陈旧epoch、只读输入、先验证后窄化、快照过期、方向互换和历史有界保存。
  stereo5ms模型确实得到每组两个1440B、NSE2/new2，再由NATIVE门槛拒绝执行。
  更改业务和单向不对称输入会改变计算，不能把它当新的固定档支持。
- `business-review-tool-tests-20261105-r1.log`：281个证据工具用例；另36 profile、11 stack用例通过。
  新5个用例包含重复/缺失/错代次/假证明、错槽、错字节、漏T提前量、容量不足及错误调用链。
- `build-business-review-node1-20261105-r2`、`build-business-review-node2-20261105-r1` 两端SDK成功，
  各235个C/H与工作区逐字节一致，438/439项manifest完整性匹配。ELF selected-edge audit确认
  新业务预算真实链接并由OPEN调用；间接planner dispatch和完整CFG不由该审计独自证明。
  signed SHA-256分别为
  `f2a62b42784961fe9b3050a73938c23a62744f00a521d6346a9fba33b5370680`、
  `6eee3d387cec7828acbb393a1fcc499b42ed8675b7eb4732ca8ad5f373850800`。
- 原始失败保留：host r2两项仅因新测试把wire encode非法参数错误误期望成DATA；
  依据既有encode契约修正为ARGUMENT，没有放松wire检查。node1 SDK r1因
  `-Werror=jump-misses-init`失败，修正失败分支作用域后重建；没有关闭警告。

静态分账（所选map输入段，不含对齐/任务栈/堆/Controller EM/全厂商栈）：
音频组件SRAM139767B，其中可写139739B，较起点增加7840B，主要为独占工作区和有界历史。
非SRAM代码/只读176478/176612B。所选OPEN2720B、构造2880B保持；review到evaluator
直接路径2080B，query→service前沿896B，quiet wire report前沿464B。不能把这些分支机械
相加或称完整峰值；evaluator和业务airtime仍有间接调用、ROM和上下文开销。
SDK `.su`/指令：review_business384B、review208B、evaluator720B、query256B、
business272B、service368B。8KiB栈/7KiB工程余量策略保持，硬件水位另记。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p test_business_review_evidence.py
python3 tools/ws63_audio/stack_audit.py BUILD artifacts/ws63-audio/NEW_STACK
python3 tools/ws63_audio/business_review_evidence.py RUN --phy PHY_JSON
```

`business_review_evidence.py` 读取完整冻结wire和真实业务/资源记录，独立重算编码、导频、
MCS10、CRC/MIC、ceil槽、NSE、父窗口/advance/guard和逐SDU期限，输出条件预算JSON。
所有这些命令均不烧录/复位。固件构建命令、原始日志、源码冻结及索引位于
`business-review-evidence-20261105-r1`；提交receipt记录精确本地源码commit。

## 后续执行门槛

本次软件里程碑提交时尚未烧录。继续两板交换角色，验证真实输入/调用/耗时、正常释放、
栈水位及正式PCM回调，失败记录独立于预算计算通过。正式业务请求与候选初选安装、
约定生效/完成/失败回退、跨组资源租约、多SDU原生执行、真实服务/clock界仍未完成。
短测的有限最大值不能授予SERVICE/ALL或稳定性结论。安全负面、自动恢复、普通SLE、
外部数字时延与原长测门槛仍需继续，不以本轮影子评估代替M0～M5验收。

## 491820ae 两板执行与角色交换

软件提交 `491820ae42ae5c83c317470ef38cba80936ca632` 后，两端上述同一候选分别烧录，
四次flash/reset元数据均为0。两轮各计划3s源、完整观察45.190s/45.009s；实际提交数量
以下表为准，没有将45s观察当45s持续PCM。节点仍为1440B/10ms mono加密/60ms sink，
不是最终5ms/stereo/30ms。本轮没有操作ES8311、GPIO或逻辑分析仪。

| 轮次及无线角色 | 实际TX提交 | 正式RX回调 | 实际有效消费 | 补零 | native RX错误 | r1 dispatch late |
|---|---:|---:|---:|---:|---:|---:|
| G305/T301：G305 | 300 | 297 | 291 | 2 | 1 | 1 |
| G305/T301：T301 | 303 | 297 | 292 | 3 | 3 | 0 |
| G301/T305：G301 | 300 | 297 | 291 | 3 | 1 | 2 |
| G301/T305：T305 | 304 | 300 | 295 | 0 | 0 | 0 |

硬件预算接入证据：

- 四端各真实调用一次review、两个candidate各评估一次，unavailable/busy/输入错误均0。
  输入来自正式AP：48kHz/24bit/mono、10ms、100ms observer期限、60ms sink。
  实际TX最大SDU1440B、对齐后块容量1528B、MIC4B、可用TX2/RX12；T角色的逻辑方向和
  无线顺序互换。group/parent各80槽、phase2500us、父占用8槽、保护1000/500us，均保存。
- 接受wire与quiet冻结wire逐字节一致。独立PSK2/FEC/导频/CRC/MIC模型重算每向1404us、
  offsets14/13、event27、NSE1/new1。包含父占用/保护/T提前后总预约G5875us、T6375us。
  逐SDU ready→consume条件界73750us只是上述声明/理想clock模型，**不是测得端到端时延**。
- GFSK候选的完整时长放不入组，返回SLOTS/DATA及拒绝诊断；PSK条件计算可行，仍为
  UNKNOWN、reasons1040、proofs0、admitted/selected/execute全部0。没有自动安装或切换。
- 四次snapshot→评估→新鲜性/容量复核完成壁钟耗时1357、903、897、909us，含可能抢占，
  不是纯CPU开销或未来上界。2648次原生PHY/时隙readback均无mismatch；未测同一运行会话
  GFSK↔PSK正常协商，不把两个shadow候选当两个无线模式均已执行。
- 新CLI两轮预算独立复算均通过，旧runtime evidence记录完整性均通过；这只验证观测和
  条件算术。四端所采配置/OPEN/START/运行/STOP/RELEASE栈峰3272/8192B、overflow0；
  不是所有异常/加密/未知间接路径的峰值证明。
- 四端TERM/正常释放、已列native/RX/TXPD/buffer/public池均归零，credit恢复2；
  TX submitted=programmed=returned=collected共1207，全部仍为UNCONFIRMED。
  资源退休不是空口成功。RX发布1202次均对应1202次通知；正式1191帧中22帧在STOP后的
  缓存清理取消，故实际消费1169；这些取消与补零不计有效消费。
- 应用逐帧内容/重复错误0；每端首4个正式回调保存全帧CRC，共16份独立期望模式CRC见证匹配。
  原称“独立完整payload捕获”不准确，按本页纠正说明解释；未独立捕获全部1191帧。

保留失败：G305 group297超2ms期限7us；交换轮G301 group146/297分别超98/8us。
精确分解timer late102/200/173us，fire→enqueue1567/1553/1507us、enqueue→Host
122/113/114us、Host→failure216/232/214us。采样为interrupted priority0，但分区时序未完全
闭合，不能由此声称已识别某个SWT callback或证明全部迟到根因。1049次入口due服务最大
2261us；1207个源job最大2499us/overrun0仍不能授予3ms未来界或SERVICE证明。
本轮RX少收、native错误、r1迟到、TX未知分别保留，不将其全部归于同一原因。

两轮原 `control-result.json` 均FAIL/exit1，旧1440B aggregate未覆盖标志保留；G的分层
unfragmented-periodic诊断也仍失败，未修改验收器放行。时钟物理误差界仍false，没有外部
测量，消费记录calibrated=0；不以本地约61.9ms驻留判端到端≤100ms或≤30ms通过。
正常连接/鉴权/SSAP控制有本轮日志，完整普通SLE回归、安全负面、恢复/长测未在本轮执行。

原始UART/元数据/失败输出位于 `control-business-review-g305-20261105-r1` 与
`control-business-review-g301-20261105-r1`；同名前缀 `.phy.json`、`.business-review.json`、
`.runtime-budget.json` 为独立报告。冻结命令、工具、汇总和索引见
`business-review-hardware-evidence-20261105-r1/`。当前停在G301/T305，正常释放、无本轮
采集运行。后续继续实际Host干扰预算、跨组资源/多SDU与业务初选/正常更新事务；goal ACTIVE。

2026-11-07 周期/Host/播放闭环接续：现有audio_iob_business把真实PCM/完整airtime、分片/
机会/parent窗口接audio_iob_service，再接TX/RX租约。receive-budget review的源/接收
时间输入仍timing_specified=0，quote.proofs=0，不因短测给予AUTO或正常安装授权。
44422e06四轮Host source flush对照中G over减少但T迟派发增加；source约60秒、观察100秒，
不是Host最坏界。不得把H3000/E0或有限phase最大值回填成已证时钟/Host保证。具体分账、
源码/固件/原始路径及下一步正常更新/在途代次边界见submission-wake-drain.md。原目标
继续ACTIVE，当前OFF G305/T301正常静止，不能用此注释替代后续业务自动初选/切换实现。

## 2026-12-14　4 MHz 同时双向的四项独立限制

这是离线拒绝测试。复用 `control-cache20-b20-g301-20261107-r1` 的
A8/R6、10 ms 组及父占用作为对照条件。原实板使用单声道，以下双声道
参数由 `tests/test_radio_planner.c` 的 `stereo_request` 与
`stereo_receive_budget` 代入既有业务、PHY、资源及周期服务模型。

- 48 kHz、24 bit、双声道每方向每 5 ms 产生 1440 B。假设周期 BODY 3 B、
  链接态及索引合计 4 B、MIC 4 B，进入 PHY 数据预算为 1451 B。
  两方向各 1404 µs，14 + 13 tick 的两次交换都要送新数据。占用 6750 µs，
  含保护 9250 µs，连父事件预约共 9750 µs。相位前余量 0、后余量 250 µs。
  第三次完整交换连组内几何都放不下。这里的字段模型不能代替方格空口证据。
- 旧交付起算模型的几何可行仍被原生 BN1 拦截。即使给出理想租约输入，
  现有保守模型的 TX 峰值 4 超过实际 2 个额度。未增加 credit 或授权执行。
- 改用完整接收起算模型分别检查两个角色。缺响应预算报 TIMING_UNKNOWN。
  在 3 ms Host 模型下代入现有 2 ms 派发、1 ms 消费、250 µs 时钟假设，
  10 ms 播放预算报 PLAYOUT。20 ms 分支的第一方向首 SDU 已需
  10750 + 1404 + 3000 + 20000 + 1000 + 250 = 36404 µs，超过 30 ms。
- 加入现有源相位和抖动后，第二个 SDU 最迟就绪与提交截止重合，
  报 SOURCE_SETUP。当前几何下须同时检查收集相位、每组新包数、
  原生占用期限与接收时间轴。单改缓存不能解除这些限制。

从仓库根运行 `cmake -S src/application/ws63/ws63_audio -B "$build"`，
然后执行 `cmake --build "$build" -j8`，
以 `ctest --test-dir "$build" -R host_owned_radio_review --output-on-failure`
检查，分别选 `-DAUDIO_POOL_1440=OFF` 和 `ON`。
`artifacts/ws63-audio/pcm-terminal-example-20261214/` 留存 inputs.sha256、
host.sh、两份完整日志与 *-selected。Clang ASan/UBSan 主机 1822/1822、
1823/1823，通过包括公共示例 f17a476ac 和本次预算断言。
没有新板测、参数安装、自动切换或高格式能力发布。

## 2026-12-28 4 MHz 双 SDU 模式的独立资源拒因

基点 b305a60fc。ws63_radio_candidate_query 对业务预算成立、原生执行尚不支持的
MCS10 软件 BODY 组合，保留 NATIVE 为首拒因。同时累计本地 TX 实际输入超限、
已知的 TX 队列／额度或 RX 持有容量不足，复用 RESOURCE 位 0x100。
未知持有时间不会被当作池已耗尽。位图是同一 PHY 所审查的候选集合，
不能推出这一 PHY 所有配置均有相同短缺。没有增加资源、放宽准入或授权切换。

主机条件模型为每方向 48 kHz、24 bit、双声道，5 ms 生成，
10 ms 组各两份。按这个候选的明确字段配置，DATA 1440、BODY 1443、
含 MIC 的 PDU 1447、PHY 数据 1451 B。这里的 BODY 归属不外推至方格单播。
本地 1440 B 上限不足，不能只按 PCM 长度判定。理想 TX 退休测试的原生资源峰值
4/2，60 ms 公开持有模型的接收峰值 13/12。另测反向和非对称、恰好等于上限、
租约未知、较短持有及 PHY 提前拒绝。数值为输入假设及计算值，尚无实板上界。

从仓库根目录用独立临时目录复现正式 C 测试。

```sh
for pool in OFF ON; do
  d=$(mktemp -d)
  cmake -S src/application/ws63/ws63_audio -B "$d" -G Ninja -DCMAKE_BUILD_TYPE=Debug -DAUDIO_POOL_1440="$pool"
  cmake --build "$d" --target test_radio_planner_base test_radio_planner_psk test_radio_planner_vendor
  ctest --test-dir "$d" -R '^host_owned_radio_(review|frame_layout)_' --output-on-failure
done
```

两种池各 5/5 通过。独立 Clang ASan/UBSan 复算 312 组，104 组只多 RESOURCE，
其余 208 组不变，旧程序在新增断言上会失败。两端 DUE 原始 4 行重放一致。
`artifacts/ws63-audio/relay-idle-auto-budget-20261228/` 清单
`953ddca0ae3b5ec775220813eac814085e96b878ebdf1558914ae413604eb045`，
independent/ 保留原评审输入与独立复算脚本。未刷写、未证实动态安装或高格式实测。

### 2026-12-28 服务时限和本地输入上限同时失败

接续 f589823b5 的成功测算分支。165b8ab68 上即使两个分片布局已通过校验，
出现时限未知或超期时仍会先从 SERVICE 返回，遗漏已知的本地输入短缺。
4 MHz MCS10 的显式周期 BODY 评审现在同时保留 RESOURCE。用逻辑方向 0
的本地 SDU 字节数和该端对应的无线方向 DATA 上限取小值，再加周期 BODY 头。
640 B 分成两个 320 B 数据段时，逐次输入上限按 323 B 核对。
对端更大的输入不算本地短缺。未通过布局、时隙或存储校验的早退不引用计算结果。

原 SERVICE 原因和主决定保持不变。没测得的租约仍未知，不推断实际池已满。
此改动只补拒绝原因，不选中候选，不切换、不授予执行权限。未改方格 G／309 T。

GCC Debug 全部 1924 项、Clang 开启 AUDIO_SANITIZERS 的上述
`^host_owned_radio_(review|frame_layout)_` 5 项通过。Clang 首个过滤式未命中，
该次不计。原 planner 跑新增断言会失败。独立 C 和 Python 对照 64 项中，
32 项仅增加 RESOURCE，其余 32 项保持相同。未开 PSK4M 的预处理结果相同。
`artifacts/ws63-audio/4mhz-service-input-20261228/` 的 README.md 含重放命令，
SHA256SUMS 摘要 `eb7663aa81c4847192995fe21bd8fe3b7d1a48c06e995a6e56467a284b731ede`。
本节只验证主机，不改写已封存 DUE 的四行评审，未验证高格式空口、SDK 或运行切换。

### 2026-12-28 两个 4 MHz 角色的 SDK 实际链接

4199d8bb0 的拒绝原因修正随 effab1b632d9dfcc9d4617ff070443ccd2bb7e02
构建。沿用两份 idle 实验参数，仅改输出目录。没有占用 301/305 或打开串口。
在 `artifacts/ws63-audio/` 下，`4mhz-service-sdk-20261228/` 保存两条
`node{1,2}.argv.json`、日志、退出码、栈审计和独立检查。使用该版本源树和
原 SDK 环境，给 argv 的第 3 项选择全新的构建名。已封存结果在仓库根复查用

```sh
s=artifacts/ws63-audio/4mhz-service-sdk-20261228
(cd "$s" && sha256sum --quiet -c SHA256SUMS)
python3 -I -B "$s/verify.py" | cmp - "$s/check.json"
```

|构建目录|清单文件数|签名镜像字节|应用区余量|签名镜像 SHA-256|
|---|---:|---:|---:|---|
|build-host-relay-service-node1-20261228|1612|1793664|384|`ff1f31098ee801c2d02fd528ba1d1fca47495736bcf7ee8fdeefccba2d1a80dc`|
|build-host-relay-service-node2-20261228|1512|1793856|192|`10d7699cd79539843b7327621bc7c64eb0415022ce17e4c03c23510f0c673bdf`|

两端各核对 532 个组件 Git blob，26 项链接检查通过。按 ELF LOAD 段定位，
`ws63_radio_candidate_query` 在各自镜像中的 1894 B 与 ELF 逐字节一致，
镜像在对应 FWPKG 仅出现一次。函数入口预留均为 368 B。只有节点 1 另有
该函数的编译器报告，节点 2 的增量构建没有该项。此处不推算任务栈峰值。
核对包及两个构建目录的 SHA256SUMS 摘要依次为
`03402c2b98b34ef32c67098b0d346c8ccee3468ec0bf0c49fd0743c229050c74`、
`47acb1e0585bbc08c247472164caa4c951f9aec6be5811a0afeca76b97cfa189`、
`a201b24eed8bedb95b15e505ca232d52efd9c452ebaaf7e74c75f386deaf4a99`。
余量不能保证下一版能装下。没有烧录或验证 AUTO、实际 4 MHz、时延及安全恢复。

### 2026-12-28 补核 v5 4 MHz MCS10 的资源与时限记录

仅限 `business_review_evidence.py` 的 v5 严格评审候选 2。实装固件未变。
按 ws63_service_channel.c 的同一 TX 快照核对两个本地计数及 TX 上限，
RX 的独立槽位分开判断。按 ws63_radio_planner.c 的本地方向比较单片
BODY 与 TX 可用容量，不把对端长度、PHY 长度或未知资源租约算作本地
超限。按 audio_iob_service.c 的检查顺序，先检查该方向最后一个 SDU
的提交上界，再检查接收和播放。未产出可行预算时保留具体失败阶段。

`artifacts/ws63-audio/relay-radio-v5-crosscheck-20261228/` 中 tests.log
为 23 项主机用例。base.log 与 current.txt 复核 control-relay-due-g305-20261217-r1
原始两端 RADIO 各 27 条，输出摘要仍为 ea670c63… 与 a0ce4858…。
e2608d4df 基线每端额外接受了 4 条人为矛盾的记录，修订后均拒绝。
基线辅助脚本首次误用绝对路径触发了脚本自身的模式断言，原片段保留为
previous.txt。恢复命令行的字面参数 base 后得到完整基线。

正式回归 DueRadioReplay 直接校验双方实板 UART 和构建清单摘要，使用同一代
SERVICE_CHANNEL_READY 与 PLAN_MAP 的 wire 和信道图作为输入。与合成测试、
PCM 参数回归共 98 项通过，见 full-tests.log。只有前两个辅助脚本回放按
RADIO 自带的 wire 计算，不能单独作为配置来源。运行下列只读回放时，若本机
缺整个 DUE 历史目录，正式测试会注明跳过。
```sh
p=artifacts/ws63-audio/relay-radio-v5-crosscheck-20261228
PYTHONPATH=tools/ws63_audio python3 -B -m unittest -v test_business_review_evidence test_pcm_profile
python3 -IB "$p/replay.py" base
python3 -IB "$p/replay.py" "$PWD"
```
这是原 RADIO 子集的条件算术结果。未证明 G305 故障退出、实际调度余量、
高格式 4 MHz 安装或无线切换，`execution_authorized` 仍为 false。
