# 公开core空槽检查：有界分组候选

2026-11-07，接续037b9587。完整M0～M5、业务AUTO/正常更新及已批准低时延目标仍ACTIVE。
本候选只处理重复的slot-state检查，不改PCM长度/周期、r1、条件投影、2ms门槛、B60ms、
播放轴、无线参数、队列容量、TX结果语义或正式回调契约。原320B/10ms、640B/20ms及
当前1440B/10ms mono隔离镜像均保留，候选不扩充能力声明。

## 证据及实施选择

671ba437两映射五条完整Host迟派发已按原流代次复核，见host-post-history.md。
G301同post的public-core墙钟区间1337/1366µs位于target之后；它包含IRQ/抢占/观察及
回调，尚不能认定全部是core CPU。源码另有可直接确认的重复工作：tx_poll对8个槽、
rx_poll对12个槽逐个调用同一backend lock/unlock，即使没有待处理状态也重复边界。
因此实现一个可隔离比较的优化，而不宣称它是上述迟到的唯一原因。

显式`--pcm-core-scan`，默认关闭。SDK候选要求真实secure PCM、task RX及既有Host
history观测，typed成对`pcm_core_scan_version=1`，禁止混配/布尔伪版本。没有公开新的
同步链路参数或自动选择成功接口。启动仅打印一行CORE_SCAN version1/quantum4/8/12；
热路径没有新日志、时钟读取、堆、PCM副本、任务或队列。

`core/audio_core.c`两个noinline helper在每次排除区间最多检查4个槽状态：

- TX选择state1待下交或state3已安全完成；state0空闲和state2底层仍借用均跳过。
  跳过state2不退休资源、不改credit；完成事件将其变为state3后正常取回。
- RX只选择state1待正式回调，跳过state0空闲及state2已正式交付/待sink消费。
  不修改sink选择、序号、时间质量、播放期限或缓冲所有权。
- 遇到待处理槽时携原锁key返回，调用者执行原来的fresh clock/状态/期限/借用及
  结果处理，在原位置恢复锁后才调用后端/应用。**选中槽的原处理与前面最多3次
  metadata检查可能同处一个排除区间**；不能将整个排除时长说成只有四次读状态。
- 未找到时恢复锁，再开始下一组；到池尾返回无锁。4是本地工作量策略，不是无线
  slot、时间容差或实测IRQ上界。模型验证非零变化的原始key原样恢复，所有回调无锁。
- 不缓存ready位或接收时刻。组间中断新填入已扫描前缀时，保留副本供后续正常poll，
  不倒回重放/无限追赶。模型验证该边界不丢失、不重复；未据此保证实际唤醒或交付时限。

原control_poll/radio通知、TX退休回调、RX正式回调、sink和playout顺序完全保留。特别
是STOP/RELEASE静止证书、START完成、LOSS-before-restored/media、异步STOP、慢回调
后的fresh期限及已借出TX不能强清均未绕过。ISR仍不执行应用逻辑。

## 验证方式及当前结果

host-core-scan[-pool]-20261107-r3分别355/356项ASan+UBSan通过。13个新增入口包含
ON/OFF各6场景及原task RX完整契约，复用原test_audio模型，不以新增数量当协议覆盖：
空闲、已交付RX/底层借用TX、全池直到最后槽、扫描中跨100ms期限、排除区间恢复时
到达的ISR副本、原生命周期/慢回调/异步STOP/故障/credit/LOSS通知等契约。
这些是软件模型，不是硬件IRQ/CPU、无线质量或端到端时延证明。

空槽TX-only poll模型的总lock次数11→5，RX-only14→5；这是入口/control/收尾在内的
操作次数，不能按某个假定单次成本换算µs。已正式交付但未消费RX仍不重复调用应用。
旧逐槽实现恢复到新ON模型后，空槽lock-count契约必须失败；原始负例另存，不改验收。
首轮模型r1因测试的字符串取反触发-Werror，未跑测试；r2修正断言通过，r3补非零key
和RV32 primitive布局核查。所有中间源码、编译输出和结果保留。

core-scan-tools-r4.log为243项通过，包含typed选择、依赖/成对传播、marker范围及
有界loop/key写入反例。实际ELF审计按唯一FUNC及受限constprop后缀选择，核查tx_poll/
rx_poll真实调用、原lock/unlock primitive、cursor+4、逐次+1、组界和池界分支，以及
原key写入；helper无新时钟、payload读取/复制、分配、应用或其他外调。RV32源码
static_assert核查backend lock/unlock偏移12/16，原primitive经backend传入，未另造锁。
这是选定编译器loop/ABI见证，不是所有CFG/ROM/context的证明或WCET。

首个probe SDK用来读取编译器实际输出，观察到core_scan_{tx,rx}.constprop.N，不能仅按
裸函数名搜索断言函数未链接。正式r2驱动另内置六项严格审计；旧控制/安全/原生/RX/
时间边界审计均保留。probe不等于已经部署，实际SDK/内存/硬件结果接续另记。

### 最终同源软件构建

四个`build-core-scan-{on,off}-node{1,2}-20261107-r2`串行完成，所有既有审计通过；
ON额外六项core-scan-link-audit通过。两次最终模型和四SDK的296份C/H/CMake逐字节
一致。OFF两端bin/sign/app.fwpkg分别逐字节等于671ba437已部署的AUTH候选，不把
该旧硬件质量结果归给新ON。ON probe r1仅供编译器复核，未烧录。

| 镜像 | signed SHA256 |
|---|---|
| ON node1 | 56228a6636513341e5f2e1a51ca436db1b92e7635a2dfe2860feaa83cec7b392 |
| ON node2 | d7e1dbf3c1a2f4f3748546fe2f4ed2003fd794ffe6e4b6b2addc6bcebd6fc350 |
| OFF node1 | 5863b53af8eca11b48f5176c8f0653f6cbf01766f96e8f756f50531ff86f67a7 |
| OFF node2 | 5f89a3eca49ac8a470467ffd25c0d91f86f87e885bfa66a1d35f28f0a3cf27fb |

组件已分配SRAM输入160252B，其中RW160224B，ON/OFF无增量；不是全系统RAM、动态峰值
或Controller EM。ON代码/RO分别226832/226970B，较对应OFF各增加403B。Host仍8KiB，
没有新增任务或存储池。所选OPEN2752B；tx_poll48、rx_poll64、audio_poll96B入口预约
不变，ON另有helper各16B。此为静态分账，不机械累加为完整峰值；ROM/IRQ/间接及
上下文仍须测，8KiB/≤7KiB只是工程门槛。

正式软件证据`artifacts/ws63-audio/core-scan-evidence-20261107-r1/`冻结source、精确
构建argv、模型/负例、原编译失败、ELF/map/bin/package、审计及哈希，commit-receipt
记录本地源码提交。此软件阶段尚无新设备结果，不以锁次数变化宣称迟到或IRQ改善。
提交后接续两种物理G/T映射的ON/OFF/ON重复比较；各轮只有完整采集及正常退休被
独立验证后才进入下一轮，故障/不完整观察保留并停在该安全边界，不强制清零资源。

## 复现、证据和后续边界

正式工具仍为build_audio.py、test_host.py、core_scan_evidence、stack_audit及既有
control_campaign；不增加重复正式campaign。Python3、CMake/Clang、既有SDK/交叉工具链
为依赖。构建/主机测试/只读审计不操作设备，输出artifacts；只有serial_flash及
control_campaign会按原授权烧录应用区/nRESET或运行两板。原备份、外设接线不动。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_core_scan_evidence test_pcm_profile
# 使用build-auth-budget-node{1,2}-20261107-r3/driver-command.json的完整参数，
# 仅换新输出名并加 --pcm-core-scan；两个SDK必须串行，OFF去掉该参数。
```

先核对最终同源ON/OFF构建、OFF固件字节等价、静态内存/所选栈，独立提交后才烧录。
两板交换角色，记录源实际时长、正式有效交付/偏差、sink/补零、原生错、Host迟到、
TX安全退休/credit/资源及栈。尽量同源码重复交替比较；有限max不能签planner H或物理
误差界，数量改善不能单独宣称同步/时延问题解决。新IRQ持有范围需独立核查，未证明
其全部安全/异常路径上界时不晋升默认。任何失败保留，原M0～M5/30ms/恢复安全SLE/
长测及正常0x25/26、旧新时间轴/在途资源与业务planner可靠预算仍未完成。

## fa351dcf 两映射ON/OFF/ON重复结果：不晋升默认

六轮已经顺序完成，原script/session均终止；12次应用区烧录/nRESET及12次初始capture
复位均有回执，输入bin/package哈希一致，未做逐字节Flash回读。每轮都是两端两次
名义3000ms源窗口，各窗口首末实际生成跨度2.989331～3.039382s，约60s为观察时间，
不是持续60s源。物理板分别交换G/T，应用node1/客户端仍为G，未穷举应用角色映射。
全程无GPIO/逻辑分析仪/音频外设操作，不将其视为真实I²S或物理时延验证。

| 物理G/模式 | 实际生成 | 正式有效回调 | sink内容消费 | 回调超条件本地2ms | Host准入迟到 | 完整帧Host迟派发 | 原生错描述符 | 补零 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| G301 ON第一次 | 1206 | 1195 | 1177 | 22 | 0 | 1 | 3 | 3 |
| G301 OFF | 1204 | 1185 | 1167 | 13 | 0 | 0 | 11 | 11 |
| G301 ON第二次 | 1206 | 1196 | 1178 | 98 | 0 | 8 | 2 | 2 |
| G305 ON第一次 | 1204 | 1192 | 1174 | 19 | 2 | 0 | 2 | 4 |
| G305 OFF | 1208 | 1184 | 1165 | 20 | 0 | 0 | 16 | 16 |
| G305 ON第二次 | 1208 | 1188 | 1170 | 24 | 1 | 0 | 11 | 12 |

每行是该物理映射两方向、两窗口合计，不是单向稳态指标。逐方向/流代次的实际源
首末/关闭时刻、有效PCM字节及按实际源跨度计算的速率保留在independent-r1/paired.json；
不拿60s观察时间当吞吐分母，也不从两个板的未校准时间戳相减求时延。

**没有一致的交付时限优势，候选继续默认OFF。**G301第二次ON的8个完整迟派发全部
保留现场，较本组OFF更多；G305的回调超差也未持续降低。原生错误数量不同，环境/干扰
未被严格控制，只有短窗口重复；PC上两次标签SDK构建还与部分采集重叠，未把PC日志
时间当MCU时延。不能从这些数字宣称源码导致全部退化或改善，亦不能只选择第一次ON。
操作次数减少仍是模型可验证事实，不能换算为实际IRQ/纯CPU收益或可靠planner H。

### 交付、原因与回收分账

六轮原control-result均FAIL。合计7236生成，7140内容正确正式回调，其中6944未超
条件本地2ms目标；7031内容消费，109为正式回调后STOP取消，expire_after0。公开
内容错误、重复交付计数0，仅覆盖这些有限源及应用逐帧校验；独立CRC仍仅保留的旁路
样本，不声称全载荷外部捕获。有效正式PCM字节10281600，sink内容字节10124640。

原生队列7191＝36 Host STOP门控＋3 Host准入迟到＋12装配器STOP取消＋7140正式。
队前源差额45保持UNKNOWN；45个原生异常描述符另列，masked signature为0xa000×3、
0x8008×25、0x8001×17。数值相等不是逐SDU的空口丢失证明。3次准入失败仍由原
now≥target规则拒绝，不改为无线错误；9个完整帧迟派发按已有v3策略保留，仍记超差，
不称为按时交付或救回RF丢包。48补零不计成功，不能因数字凑合便建立逐帧因果。

初版独立freeze只用了“门控＋装配器取消＋正式”简化等式，遗漏3次push_late，断言
正确地失败；原始driver/failure.json保留在hardware-evidence-r1。r2恢复原已验证的
完整所有权分类，未改设备、日志、质量判据或正式解析器使其通过。

7236个TX submitted/programmed/returned/collected一致，结果全部UNCONFIRMED，12端
原生credit2，queued/inflight/done0；12端正常STOP/第二START/RELEASE，TERM/ACK与
peer通知分账，native/TXPD/buffer/RX/关联/回调相关观察资源归零。每个boot只有两次
软件流，轮间会重新烧录/复位，不能据此声称1000次启停、跨重启堆增长或故障恢复通过。

本轮阶段Host峰最大3556/8192B、overflow0，非所有异常/安全路径的上界。本机
complete_before软件前沿→consume回调返回为57.999～63.664ms，消费相对计划迟到
最大2848µs；前沿不是源生成或RF到达，没有物理时钟误差界、LA或≤100/30ms验收。
条件投影、2ms工程门槛及E0声明保持原解释，不能把它们改称标准精确r1/容差。

### 失败现场决定后续工作

G301第二次ON：G301与T305各4条完整迟派发，parent/原stream generation/epoch/post
均已通过保留流版本2校验。包括目标前进入Host后跨SSAP/Properties区间、入场已晚及
已有完整帧后跨public-core/后续guard等不同拓扑。G301的两个SSAP片段在target后
占1846/1870µs；另一个Properties片段占1527µs。T305有两次entry-held-due片段在
target后占1497/1541µs，也有入场已晚1982µs的样本。区间包含IRQ/抢占/observer及
调用者尾部，不支持把整段命名为SSAP、属性或安全函数纯CPU。

本固件已有任务切换冻结，但旧schedule_observation仍按最终stream做owner-v1校验，
会拒绝其中保留的旧流；未将未执行/失败视图当成零切换或CPU结论。原始环形快照
继续保存，可按精确原代次接续复核，不必重新增加探针或仅调高优先级。

下一协议实现直接处理iob-parameter-update.md记录的运行期标签所有者/期限反例，再接
正常0x25/26及新旧在途资源/时间轴；时限分解、可靠Host/clock预算与planner继续保持
UNKNOWN而非用有限最大值授权AUTO。安全负例、普通SLE、恢复、周期/长测和M0～M5仍
未完成。当前设备是本组最后的ON映射G305=node1/T301=node2，已正常释放，软件默认
未改变；不会为了恢复“看起来干净”而额外复位/烧录。

完整硬件证据`artifacts/ws63-audio/core-scan-hardware-evidence-20261107-r2/`包含原始
六轮日志/失败结果、烧录回执、真实构建引用、所有权/耗时/原代次失败分析、初版断言
纠正及index/verification（337/337）。source commit仍fa351dcf；各次精确命令在
core-scan-hardware-sequence-20261107-r1.json，软件/固件哈希见上文，报告commit见收据。
第三方/GT-TE未执行，不把这些对照写成互通、认证或整个工程验收完成。

## 2026-12-17　完成回收后按提交顺序下交

**主机复现。** 基线 `faf338976`。A 已经下交，B 在槽 1 排队。只处理完成的
入口归还 A 的槽 0，C 随后使用槽 0。旧实现按物理槽号下交，C 可以先于 B，
在 B 仅剩 1 µs 时还能令它过期。七个有区分度的用例在旧代码上全部失败。
此处验证的是本地可达的顺序问题，尚不能给历史实板的过期逐帧归因。

**实现。** 在现有发布锁下把状态 1 的副本串成单向队列。槽号加一，零表示空。
取最老副本，重新检查时限，移交 Controller 后仍保留状态 2 和相应 credit，
观察到安全完成才回收。完成顺序可以不同。分组扫描命中别的槽时先释放再取锁，
避免同一临界区超出原扫描上限。STOP 和安全清退保留原门槛。损坏的队首或
非法索引触发本地 TX_ORDER 故障，保留未决所有权，继续归还独立完成项。

初版在进入轮询时锁定票据上限，破坏已有生产任务在 transmit 期间提交的场景。
`host/host-full.log` 保留 1/1859 失败。改为在首次回收之前锁定上限，允许
这类交错。sent 回调重新提交的内容留给后续发送轮次。每批受固定槽数限制，
不增加队列容量、credit 或超时。保留原 only-done 测试，另测回收后填槽。

**最终主机证据。** `artifacts/ws63-audio/tx-queue-order-20261217/` 的
`red.log`、`split/host/`、`tool-tests.log` 与 `rechecked-prior.log`。
两种池的 Clang 内存、泄漏及未定义行为检查分别通过 1860/1860、1862/1862。
含满池、票据上限、乱序完成、回调重入、停止、损坏索引和扫描开关两组。
观测工具 188 项通过。启用新链接要求后，历史三份 ELF 都因缺少队列故障
调用点被拒绝。清单 47 项，SHA-256
`aa0115391fa311b7ad73edbe0ab373ba6ed146c51be2b02fb67ba73deb2193ab`。
未部署，未测空口或 MIC。可在仓库根目录用全新临时目录复验。

```bash
set -eu
e=artifacts/ws63-audio/tx-queue-order-20261217
(cd "$e" && sha256sum --quiet -c SHA256SUMS)
b=$(mktemp -d)
for pool in OFF ON; do
  cmake -S src/application/ws63/ws63_audio -B "$b/$pool" -G Ninja \
    -DAUDIO_SANITIZERS=ON -DAUDIO_POOL_1440="$pool" -DCMAKE_C_COMPILER=clang
  cmake --build "$b/$pool" -j8
  ctest --test-dir "$b/$pool" -j8 --output-on-failure
done
bash "$e/tool-tests.sh"
```

### 三份 SDK 静态复核

源码 `005e7507a`。保持各自原实验的驱动参数，依次构建 309 原厂兼容、
G305 和 T301 周期 BODY。下表列包内应用的排他结束地址，起点均为
0x230000。没有烧录、读板或更改已有现场。

| 输出目录，位于 artifacts/ws63-audio | 包内应用末端 | 签名应用 SHA-256 |
|---|---|---|
| build-fangge-media-309-fifo-20261217 | 0x3c5e00 | dff44106111a624f371ca694b6ebebddef358b45a2fb1749d8c309fdca3b16a3 |
| build-host-fifo-node1-20261217 | 0x3e4f80 | 1ead4ca6cba47751327279227c0978b94e78fd46364430b62022a7a849b3f961 |
| build-host-fifo-node2-20261217 | 0x3e5000 | 26452ded7fd9c31dc8a03785052eb5d508ec44299dd19b5376f19bc2a6772be6 |

对三份候选及各自旧清单逐文件复算哈希，核对 FWPKG 头及 CRC、应用和
loaderboot 字节与填充。候选分别有 1421、1507、1407 项。每份有 23 项
安全 PCM 和 26 项业务静态检查。两节点离线配对读到 10000 µs、320 B。
309 初次断言清单一致失败，保留 309-check.log。追到 `2f51bef89` 引入
radio_native_review_version。原 309 无此字段，新候选为 1，周期版为 2。
除驱动、文件和仓库记录外只允许 309 这一项明确差异。源码输入相对于
对应基线各有 69、9、9 个变化，不能用于归因单个修正。

调试信息显示 context 仍为 17408、17488、17488 B，每个槽仍为 728 B。
按实际指令核对，submit 入口均保持 96 B，tx_poll 均从 48 增至 64 B。
309 和 node1 候选另有编译器用栈记录一致，node2 缺这两条编译器记录。
各有一个从 tx_poll 到 core_fault_record 的调用点。这些是函数级证据，
未测任务峰值、空口、实时派发、芯片内部验算或 MIC。

清单 19 项，摘要 `1c60a6efb58cc9a8b5835552f21b5ab19c3a3ab969139d989c1b1c306a6839c0`。
309.sh 和 pair.sh 记录原始构建命令，复建需给镜像及日志分配新名称。

```bash
e=artifacts/ws63-audio/tx-order-sdk-20261217
(cd "$e" && sha256sum --quiet -c SHA256SUMS)
bash "$e/replay.sh"
```
