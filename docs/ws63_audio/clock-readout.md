# 扩展取钟的就绪字与最终读出字

2026-11-06，起点ebfcf807。goal ACTIVE，原M0～M5、320B/10ms基线及批准的stereo5ms/
30ms目标不变。接续clock-acquisition-budget.md：4条可用采样与4条SELECT拒绝是相同票据，
未进入原生发送；本阶段不把“取钟可用”改称业务修复，也不移动r1/源相位/收集边界。

## 从已有数据重新定位

旧T301初始源origin3549604μs，初始组15的条件earliest3555206μs。固定10ms绝对源轴下，
以`deadline−100000`恢复名义生成计划，以初始组轴加`(current−15)×10000`做诊断对照：

| ticket | current / 初始轴名义组 | 实际生成−当次through / μs | 当次group earliest−初始轴外推 / μs |
|---|---|---:|---:|
|1327|1340/1341|1248|4390|
|1876|1889/1890|1314|4458|
|3078|3091/3092|1266|4315|
|3279|3292/3293|1251|4531|

名义组是初始轴推导，不是已接受的原生目标。原始记录、输入SHA和假设在
clock-readout-origin-check-20261106-r1.json；同板TCXO与radio的条件模型才参与比较，
不减两板时钟。偏差不能直接命名为物理漂移、ISR时延、寄存器陈旧或准确的RF截止。
不能只把current换成名义组、提前源或挪动r1就接受原本未通过的事务。

## 固定ROM的真实差异

重新核查同一已保存ROM SHA256
`22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`、
Controller库017a773c…dc7f和acore.sym：

- `dts_gle_read_cur_clock@0x136576`在136596读取请求寄存器，13659a在bit31仍忙时返回循环。
- 清位后**13659e再执行独立的lw a5,0(a5)**，1365a2使用这次最终读值提取低30bit。
  现有适配器使用首次清位的轮询读值，并非逐条复现这段ROM的读出流程。
- 请求前`li −17 / andshf … ror,5`不能按普通AND立即数猜成清bit4。
  `fixtures/clock_request_masks.c`用同版FP工具链和保存的SDK优化选项交叉编译：clear31
  得到−17/ror5、clear30得到−17/ror6、low30得到−25/ror5。支持原请求掩码与ROM等价，
  没有据此改请求位。它是该工具链C对照，不是所有定制ISA或硬件寄存器语义证明。

正式`audit_iob_abi.py --clock-only`现在核对上述固定指令位置、分支、独立最终读及数据源，
并编译正式C/flags夹具；缺最终读、错误偏移/数据源/回边等反例拒绝。输出保留原字节、
反汇编、编译命令、工具/ROM/库/夹具哈希。新定稿为abi-clock-readout-20261106-r2；r1
是补编译器交叉对照前的过程结果。静态差异不证明首次就绪字一定陈旧或本轮异常由此引起。

## 本次最小改变：已隔离的继续路径

仍使用默认OFF的`--pcm-clock-deadline`；此实现升级为policy2/capture3，旧policy1/
capture2日志和固件保留，不能混合两端或把新字段按旧含义解释。没有新增无线能力或参数。

- 只在原TX继续路径（最初256轮已耗尽）看到请求清位后，再读取一次同一寄存器。
  保存`ready_word`和最终`latch.last`，输出只来自最终读值；不重新请求、清请求、重试SDU
  或换组。普通≤256轮完成、RX、source origin和启动guard继续旧路径，作为隔离边界。
- 最终读再次显示busy时返回原始BUSY，不发布时钟；单独READOUT_BUSY原因与计数。
  `completed`仍表示曾看到ready，readout_busy是其子集；usable须最终不忙且通过原
  TCXO顺序/≤1000μs跨度/参考新鲜度/逆投影。后续收集和原生资源窗口照旧复查。
- 总状态轮询仍最多4096，额外guard最多3840，不含初始状态读及独立最终读。
  本次澄清旧文“4096总MMIO”的缩写：policy1最多初始1+状态4096，policy2再最多最终1，
  不是4096次全部总线访问。状态poll计数不包含最终读，`post_reads`明确为0/1。
  guard后/最终读/报告保存仍有执行成本，不宣称严格1ms IRQ或未来响应上界。
- continuation结构增加ready_word/post-read计数；现有owner工作区、first4拒绝和first4
  可用采样副本按值保存，无新增载荷槽、堆、任务或ISR应用回调。media静止后才打印。

SERVICE_CLOCK_CONTINUATION version2保留ready/post_reads；SERVICE_CLOCK_POLICY version2
增加readout_busy；SERVICE_CLOCK_FAILURE version3跟随同票据。RESCUE仍只指采样可用，
即使就绪/最终字不同也不能计为SDU接管、退休或对端交付。离线观察按显式版本复核
单次最终读取、位状态/次数、guard、计数及身份，报告原始两字及低30bit差，不把差异
直接命名硬件延迟/陈旧时间。reference_us、PCM、2ms门槛、A/R/FT/G/P、播放轴及credit不变。

## 软件证据及当前边界

host-clock-readout-20261106-r2默认239/239、大池pool-r2为240/240 ASan+UBSan；真实
MMIO/LLCP模型包括就绪值1140/最终1177时发布最终值、最终重新busy时输出不变、最终
读取后SPAN/参考失效仍拒绝、零/倒退/状态轮询上限、最后一次状态轮询完成及旧普通
接口不变。真实service adapter模型覆盖completed/readout_busy/usable独立计数和后续拒绝。
最终工具clock-readout-tools-20261106-r4共226项通过，包含新旧版本、原始位/次数/时间/票据、
ROM独立最终读及错误ROM地址；原byte/value及总判据不改。r1模型/工具亦保留过程记录。

ON SDK build-clock-readout-node1/node2-20261106-r1串行通过，签名SHA256：
`6fdaf40445d9dc26c00d632af250e35148277d0afc2602b4b055679783119ce5`、
`5e303e2443ccab0adf643861f3ce0733ef1c0af64be047878ceed8c8169b8c27`。
实际ELF继续路径确认独立状态读取→符号分支→最终读取（node1 26e63e→26e644→26e648），
完整片段clock-readout-linked-node1-20261106-r1.asm，不以仅存在符号当执行见证。

组件SRAM输入149825B/RW149797B，比policy1增加72B固定元数据；代码/RO198870/198992B
另账。所选OPEN2720/构造2880B，TX首段384B与继续前沿464B分开；continue局部80B
（原48B）、owner144B、静止continuation printer48B。不是完整ROM/IRQ/context/异常峰值，
不含厂商/padding/堆/Host/其他任务栈/EM。新硬件水位未测，7KiB工程门槛仍须实际验证。

复现：

```sh
python3 tools/ws63_audio/audit_iob_abi.py NEW_ABI --clock-only --rom SAVED_ROM
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_iob_clock_audit test_wake_budget_evidence test_pcm_profile
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
```

上述命令不操作设备；完整SDK argv在driver-command.json，沿用原隔离flag但声明新版本。
serial_flash会烧录/复位，control_campaign会复位/运行。软件提交时尚未烧录；设备仍
G301/T305 policy1正常静止。下一步先T301实际继续分支，再交换角色，分别验证两读字、
采样跨度、最终下交、正式回调/消费、偏差、原生RX、资源/credit及阶段栈；没有触发或
没有字差就明确范围，不能靠减少SELECT计数推断物理机制、业务成功或低时延通过。
若最终读不能解释异常，继续核对radio/TCXO采样边界、参考语义、初始轴及SDU组身份，
不盲改源周期。可靠业务预算、AUTO正常更新/回退、多SDU、恢复安全SLE长测均未完成。

同C/H两OFF重建也通过，签名逐字节等于上一已测capture1（314ca5ac…ddc36、761deb4e…cead0）；
精确结果clock-readout-off-equivalence-20261106-r1.json。两ON清单539/539、473/473，
两OFF为539/539、473/473；四构建与最终两模型共六份源快照各260份C/H匹配。
对前轮两policy1硬件日志重放，完整layered PCM与service rejection对象均不变，保留
4个采样可用但SELECT拒绝和原FAIL。以上不算ON硬件或普通SLE回归通过。
软件源/编译器夹具/ABI及ELF原字节/模型/工具/固件和旧证据索引冻结到
clock-readout-evidence-20261106-r1，receipt记录对应提交；确切SDK命令在driver-command.json。

## a0899e64 两角色：最终读取未解释保留的异常

四次应用区烧录reset_exit/flash_exit0，签名SHA与软件节一致；先G305/T301，再交换。
每次交换前正常TERM/ACK、公开及原生资源退休，未以复位冒充回收。当前G301=node1-r1、
T305=node2-r1，已正常停止；前文“未烧录/水位未测”为软件提交时的历史状态。

T301 calls6003、continued/completed/usable均7，timed/invalid/limited/readout_busy均0；
另三端continued0。本轮只保留最早4个可用采样，后3个没有逐字现场：

| ticket | status polls / extra guards | before→after跨度 / μs | ready / final | post_reads | 后续同票据 |
|---|---|---:|---|---:|---|
|3897|352/96|240|342536/342536|1|SELECT TIMEOUT|
|4235|297/41|156|369576/369576|1|SELECT TIMEOUT|
|4559|301/45|157|395496/395496|1|SELECT TIMEOUT|
|4665|282/26|133|403976/403976|1|SELECT TIMEOUT|

4条真实执行了独立最终读，两个原始字完全相同、低30bit差0，随后仍为窗口拒绝。
因此“少一次最终读取使这4条首次就绪值陈旧”的解释**未获支持**；不能说该差异已修复
持续供给或4.3～4.5ms异常。它也不证明所有首次就绪字永远可靠，不能外推未保留的3条。
全局SELECT7/公开expired7与continued7数量相同，只对保留的4条完成了同票据关联；
其余不靠数量相同推断身份。CLOCK拒绝/公开failed0，不能据此说业务失败已消失。
readout_busy/时间/无效/硬状态轮询上限本轮没有硬件覆盖，模型结果单独保留。

| 端点 | 公开提交 | 原生接受/装载/退休/取回 | 正式有效RX | 有效消费 | 原生RX错误 | 完整帧Host迟派发 | 补零 |
|---|---:|---:|---:|---:|---:|---:|---:|
|G305首轮|6000|6000|5948|5943|42|2|51|
|T301首轮|6003|5996|5951|5947|48|1|49|
|G301交换|6000|6000|5927|5922|51|22|73|
|T305交换|6004|6004|5974|5970|26|0|26|

合计公开24007、原生24000安全取回、正式23800、消费23782。18个回调→未消费差额
为STOP后cancel_after（5/4/5/4），expire_before/after0，取消不计成功。正式内容错误、
重复、乱序、公开及原生overflow、ISR应用回调0，只覆盖已交付内容。所列TXPD/buffer、
原生队列/在途/DONE、公开及原生RX/TX占用0，credit2，fault/owner_fault0。
TX仍UNCONFIRMED，24000是安全退休，不是对端交付。原生错误167、Host迟派发25、
补零199及窗口拒绝7不按总和巧合或跨轮平均归因无线。原control两轮FAIL/exit1保留，
PHY/business/kernel/runtime观察exit0只证明记录/未知项自洽，不覆盖质量/时延验收。

| 同上端点 | 源实际首末跨度 / μs | 周期判定 min/max / μs（样本） | 正式回调 min/max / μs（样本） | 回调≥本地2ms cutoff | source job max / μs（超旧3ms次数） |
|---|---:|---|---|---:|---|
|G305|59990022|2/2225（5950）|429/2760（5948）|151|3151（11）|
|T301|60019447|1/2016（5952）|455/2469（5951）|53|3120（4）|
|G301|59990056|3/2366（5949）|592/2926（5927）|357|2998（0）|
|T305|60029604|95/1832（5974）|491/2173（5974）|47|2951（0）|

偏差仍相对条件offset投影的本地target，不是精确r1或标准统一2ms容差。周期丢弃25与
正式回调608次超cutoff是不同边界；保留的Host迟派发均在实际公开STOP接受前。
完整Host callback最大3440/3504/3112/3766μs与source job不同，15次超旧3ms继续否定
其作为可靠界。两轮观察100.011446/100.057998秒，源实际约59.990～60.030秒，不是
100秒持续PCM。按对端公开提交分母的整会话正式比例99.0838%、99.1833%、98.7175%、
99.5667%，含STOP尾部及下交前拒绝，不是稳态按期限交付率，未通过99.9%。

完整软件确认→数字验证返回的本地范围59926..61040、59045..61701、59959..61137、
59924..61962μs；消费相对计划最大迟到1002/1692/1041/1737μs。装配确认包围最大
62/498/62/949μs，均非RF时刻或物理误差。共同绝对播放轴、60ms目标缓存不变，缺帧
和补零分开。CALIBRATED0，没有新GPIO/LA/I2S测量或跨端100ms/30ms结论。
正常配置/OPEN/START/稳态/STOP/RELEASE阶段栈峰3400/3796/3400/3400B（8192B、overflow0），
不是ROM/IRQ/context/安全异常/恢复上界。静态预算仍如软件节，未以水位或回收通过
掩盖运行期失败，也不将跨轮数值变化归因于额外一次读。

### 下一实现边界

历史resource-investigation.txt的r42空闲读钟NMI证据继续有效，但不是本轮同因证明。
目前“有活parent”不足以证明任意Host时刻粗时钟读值都可作为当前时间。不能只继续
增大轮询/跨度、跟随异常投影改源相位或用reference.observed_us替代无线时刻。

最终ELF调用边另存clock-readout-native-callers-20261106-r1.json：gle_isr本身及
ACB statistics、IOB TX flush配置等原生路径已有dts_gle_read_cur_clock调用，直接父边
可核对。函数名/调用边仍不证明实际IRQ上下文、频率、无线唤醒或时间有效性。
下一步核查是否能复用**原生已有调用的结果**与本机TCXO形成有界时间对，避免Host
独立发起不确定的读钟；先证明调用顺序、上下文、原始调用恰好一次和生命周期。
若实现观测/桥接，须有明确全局时钟域/parent/代次/新鲜度及重入规则，禁止无保护共享
scratch或新增ISR应用逻辑；采样失败/过期不发布，不能用缓存绕过正常控制/窗口/资源守卫。

本候选继续默认OFF，保留为ABI读出对照，不称业务修复。真正AUTO/正常参数更新回退、
可靠时钟/Host预算、多SDU/重传、软件启停/自动恢复、安全/SLE及长测仍未完成。
原10ms/320B、60ms/100ms及批准的stereo5ms/30ms目标均不缩减，goal ACTIVE。

原始目录control-clock-readout-g305/g301-20261106-r1及四份flash-clock-readout-301/305-r1/r2；
权威聚合clock-readout-hardware-summary-20261106-r1.json、逐票据/资源校验crosschecks-
20261106-r2.json。原UART/FAIL、工具及argv、源码提交a0899e64、固件哈希、软件索引与
本阶段文档冻结到clock-readout-hardware-evidence-20261106-r1，receipt记录实际本地提交。

## 后续接入：原生读钟副本先隔离观测

默认OFF的Controller clock capture v1见[controller-clock-capture.md](controller-clock-capture.md)。
复用gle_isr已有的原始ROM调用，只加TCXO配对与binding副本，不再把Host任意读钟视作
已验证可用性。首阶段只配对记录，旧capture1选窗/RX/源起点和本地2ms判据仍执行；
此时没有承诺替换或修复，副本失败不能改变旧结果。待真实覆盖率和开销可解释后，
另一个明确版本才接管TX/RX；不得把旧a089的失败记录改写为成功或等待该支线才推进恢复。

7b6049de后续副本观测两角色已有硬件结果：TX24008/RX23891查询全可用；T301旧256读
拒绝6次，前4同票据副本有效但未被用于选窗，不能称已救回。源/组相位和Host/RX独立问题
仍在，两轮原FAIL保留。当前G301/T305正常静止；精确指标/哈希/范围及下一接管边界见
controller-clock-capture.md硬件节。本节policy2的原始失败和未确认机制保持不变。
