# P1 隔离候选：4MHz / 帧类型2 / MCS10

2026-11-21校正：此前MCS10字段读回及双WS63内容结果不能证明每个数据包实际使用
8PSK3/4。正常IOB被动RF已发现数据LQI8/CRC正确，对应原厂fill_txpd强制TXPD18
低6位=2；详见coupler-rf-evidence.md。现默认OFF `--pcm-tx-mcs` 候选在原厂fill
返回、原prog_tx_node链接队列之前，从同一已准入SED复制rate/polar低4位。原地址/
长度/MIC/dataid/发布与退休保留。软件结果不提升为RF或支持能力。

2026-11-04，前序d37869290。当前goal ACTIVE；本候选为高速通路接入，仍用320B/10ms/60ms
以隔离PHY变化，不代表48k24双声道/30ms或AUTO完成。旧固件、失败记录与ROM/Flash备份保留。

## 原生依据与有限交集

复用原有ABI对象，新增 `abi-psk4m-install-20261104-r1` 固定原库审计及头文件快照。
Controller SHA `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。
`evt_task_gle_comm.c.obj` 的MCS索引10→0x0b→rate=3/polar=2；本机
`sle_factory_manager.h` 对应8PSK/3:4、PHY4M=4、pilot16:1=3。
结合IMB init_phy_sed/config_mcs写入位置，标准MCS10与原生3/4具备可测试交集。
不把其他索引及不同码率的名称直接当作已验证映射，也不接受8:1的静默降级。

原生frame字段使用0/2，对应标准frame0/1；该映射及PSK BCH输出复用
`syncword-milestone.txt` 的本机512向量、两角色硬件ABI核对，未重复运行该实验。
PSK同步字位于SED182/184和178/180，不能只改原GFSK的SED6/8。

## 单一配置与安装顺序

`audio_ws63_profile` 中显式候选：frame1、bandwidth2、pilot2、MCS10、CRC24、MIC4、
双向单新包/flush1；每方向完整331B PHY存储时长349.25us，取整350us，
加125us间隔并按125us槽取整=4槽，事件共8槽。原生容量/父时间轴仍重新检查。
固定候选是P1入口，最终业务驱动AUTO仍由独立选择/事务链路完成。

`--pcm-psk4m` 仅允许与secure/aligned PCM显式入口一起使用，默认0；CMake二次校验。
不允许与20ms/周期切换混用。普通profile保留旧值及旧入口。
配置增加私有phy_profile，默认0。默认构建明确拒绝非零，避免绕过显式实验选项。

owned init边界在原厂初始化之前设置env60/61=2、62/63=4；原厂update返回后安装：

| 字段 | mask / value |
|---|---|
| SED92：双向4MHz及TX8PSK | 0x6707 / 0x6404 |
| SED168：TX frame2 | 0x0c00 / 0x0800 |
| SED154：RX frame2、CRC24 | 0xe000 / 0x4000 |
| SED126：TX/RX16:1及TX3/4 | 0x003f / 0x003b |
| SED182/184、178/180 | 同一已协商PID的标准PSK同步字两32位输出 |

所有写入读改写，只处理 owned/generation 受控实例。原厂完整init后再次安装，私有加密安装后
回读一次，首次create_es_task检查全部字段。原厂update后持续恢复候选配置，防止其清零速率位。
不触碰密钥/IV/计数器，不改变TX/RX所有权或credit含义。原生set_param空成功未用作更新接口。

pre/post START进行有界寄存器检查；异常锁定故障，后续恢复字段也不重新允许该会话发送。
post检查只能证明回调返回时的值，不代表射频分析仪确认，也不能倒推每一个内部指令时刻。
`PHY_OBSERVE` 只在任务报告阶段输出固定小快照及计数；没有ISR打印/应用回调。
观测保留到slot复用并核对generation，不把已退休env继续解引用。

## 主机、构建与栈

`host-psk4m-install-20261104-r2`：139/139 ASan+UBSan通过，包括默认/20ms/切换回归，
新增PSK提案、真实wire→plan→installer链路、两个角色、字段损坏拒绝、运行期故障保持，
以及实际私有加密所有者与安装器的成功/失败/退休模型。它们不是硬件验收。
25个PCM profile工具测试及8个campaign工具测试通过；混合PHY候选、缺安全/对齐的组合被拒绝。

SDK两端成功：

- `build-psk4m-node1-20261104-r1`，signed SHA256
  `40b1207106ff018b8523f7317b854a22b62b60b64bba05778b4c03a668778df9`。
- `build-psk4m-node2-20261104-r1`，signed SHA256
  `18e075721b69017760576344733970c177126e1810445be63eb748003e23a810`。

完整构建命令、源快照、库/固件/工具哈希见各manifest。以本文件所在提交定位实现；
构建时base为d37869290加保留增量，不能仅用旧base重现候选。
`stack-psk4m-node1-20261104-r1`：选定OPEN入口相加2528B、尾调用驻留2496B，
音频输入SRAM段83268B（比前候选+104B），均非整机或完整调用峰值；待硬件记录实际水位。

## 实验和验收边界

硬件前先本地提交；随后授权J-Link23121301/23121305正常应用分区烧录、nRESET及完整采集。
既有capture加入明确psk4m manifest标记并要求两端一致。原控制验收器与历史失败不改写。
若其固定GFSk预期不识别本候选，仍保留原总FAIL，另核对协商wire、实际PHY字段、正式PCM回调、
内容、消费、资源及安全观测，不能仅以字段回读宣称空口或业务通过。

重现：沿用README已有secure aligned3s build/flash/control命令，build加 `--pcm-psk4m`。
build/audit/test不访问设备；serial_flash修改授权app分区并复位，control_campaign复位并采集。
实际烧录、运行、角色交换、故障和时延结果在后续增量填写，不预先记通过。

默认secure GFSK构建 `build-psk4m-default-node1-20261104-r1` 也成功，构建器验证仍为v4 profile；
未因先构建PSK而沿用宏。三次构建清单分别通过完整哈希校验。
本里程碑证据索引及提交回执：`psk4m-install-evidence-20261104-r1/`。

## 第一轮真实硬件（失败证据）

实现提交 `bb9c786ce`；两板烧录日志 `flash-psk4m-301-20261104-r1`、
`flash-psk4m-305-20261104-r1` 均exit0，只使用授权app分区包和nRESET。
`control-psk4m-20261104-r1` 观察45.124692593s，保留完整UART、campaign和原控制总FAIL。

- G301：OPEN失败，native_status=-1/admission=-7(STALE)，installed=1、scheduled=0，
  crypto_consumed=1。尚未证实STALE来自父状态、参考序号还是锚点余量。
- T305：native_status=0/admission=0、installed=1、scheduled=1；随后G关闭父链，
  T清理并报告CANCELLED。T的预调度软件检查被接受，不等同实际空口或正式载荷交付。
- 两端PCM submitted/received/consumed均0。未尝试复用已消耗身份；各attempt/install/retire=1。
  T live_failures=1/first=-9与父链取消同时出现，原错误保留，不改成安全成功。
- 失败退休快照：两端TXPD、缓冲、TX/RX队列、公开池0、credit2；未留下本轮在途载荷。
  G native_retired=0因未调度，不能把该字段改为成功退休。未覆盖异常超时/长期回收。
- Host峰2984/8192、overflow0，只覆盖配置、失败OPEN及清理；没有稳态PCM峰值。

第一轮没有PHY_OBSERVE：原报告挂在tx_final_valid的媒体报告中，OPEN失败未触发。
G未发布构造返回后会清空binding，旧getter还依赖binding.handle，导致诊断快照无法读取。
这两处观测缺口已经修复：快照自带handle/generation独立保留，OPEN失败退休也输出。
新增PUBLICATION_GUARD记录阶段1父校验、2参考版本、3时钟、4锚点余量、5绑定、6完成，
携带expected/current reference、anchor、clock、lead和pre/post。它只增加有界观测，
不放宽准入、提前返回成功或重新安装已消耗身份。

139主机组再次通过，覆盖各guard出口及发布前后余量、参考版本差异、已释放binding的坏字段
快照保留。后续诊断候选仍需实测来定位STALE，不能凭首轮失败就把4MHz字段判错。
独立 `phy_evidence.py` 的首轮结果也为false（存在真实FAIL且无正式交付），没有覆盖原control-result。

发布检查观测候选：`build-psk4m-publication-node1-20261104-r1` SDK通过，signed SHA256
`1fa49268c48848d8fd0c941fcccaffe6ea2b305a496be6adf1945c9a58f26cb0`。
静态OPEN驻留仍2496B、音频SRAM输入段83308B；新增诊断未改变PHY/周期/安全/重试规则。
该候选计划替换G301以定位首个guard失败；T305可沿用同wire/PHY的第一候选，
必须在campaign逐板记录真实固件哈希，不能将混合源码版本说成同一完整候选长测。

## 第二轮诊断与参考推进修复

G301更新为18498105诊断实现，T305沿用bb9c786ce候选；无线和业务参数相同，源码版本不同。
`flash-psk4m-publication-301-20261104-r1` exit0。
`control-psk4m-publication-20261104-r1` 完整45.115818870s，原总FAIL保留，PCM仍全0。
G的直接记录：PHY profile1、checks2、mismatches0，format2/2、BW4/4，
SED92=25604、126=59、154=16640、168=2048，PSK同步字39614/46045/26026/29826。
这些字段通过软件回读；G仍未发布，不能宣称空口验证。

同轮 `PUBLICATION_GUARD`：result=-7、checks1、stage2、published0、
expected_ref=125/current_ref=126、anchor27140；clock/lead仍0（尚未执行该阶段，不是时钟值为0）。
因此这轮具体退出来自缓存参考版本不相等，父参数复核已通过，尚未检查即时锚点余量。
日志摘要及哈希在同目录publication-findings.json，不改写首轮未知分支结论。

源码修复：父参考在正常ACB事件后更新sequence，不意味着已协商锚点发生改变。
以**新鲜参考对已接受同一协议instant/delay的精确投影**替换sequence必须相等的条件：

- 仍先校验活父连接、角色、周期、占用、超时、peer、保护和信道图/更新状态；
- 禁止参考sequence倒退；检查参考generation/年龄、角色时钟关系及两端未来投影界；
- 投影coarse/fine必须与原计划anchor逐值相等，既不移动已协商instant也不重写本地anchor；
- 随后仍读取实际radio clock，检查发布前81tick/发布后9tick余量，绑定和加密所有权保持；
- 新鲜参考改变映射、过期或锚点已过时仍拒绝，消费过的安全身份仍不重试。

这是把缓存版本条件替换成实际时间不变量的复核，不是删除时序/资源验证。
投影前后coarse/fine加入有界guard快照。139主机组通过，新增正常参考推进且投影相等可接受、
倒退/未来时间戳/接收端映射偏移不可接受；原发布前后时限、失败静止及所有权回归保持。
修复候选尚待两板实际运行，不能由模型通过宣布STALE根因全部关闭。

精确投影修复候选（尚待硬件）：

- `build-psk4m-projection-node1-20261104-r1` signed
  `d204757fb124b6022f91d8f4b5a68d4ebb80fde32b9aa1ea8d9f7223094059cf`。
- `build-psk4m-projection-node2-20261104-r1` signed
  `aa3371436eb5bb6e6ba3e15588242e4444397b414c260001109acca29fae05a7`。

两端SDK通过；`stack-psk4m-projection-node1-20261104-r1` OPEN驻留2496B、音频SRAM输入段83324B。
原诊断固件及失败日志全部保留；提交后再烧录该修复候选，不把新逻辑倒推成旧硬件通过。

## 修复后第三轮：正式回调已传通，验收仍未完成

源码 `923adaa2`；两板相同实现，刷写记录 `flash-psk4m-projection-301-20261104-r1`、
`flash-psk4m-projection-305-20261104-r1` 均exit0，镜像哈希与上述修复候选一致。
`control-psk4m-projection-20261104-r1` 完整观察45.137807398s，源计划3s、320B/10ms，
此轮没有角色交换、故障注入、播放缓存调整或真实音频HAL。

G真实guard：expected_ref125/current_ref126，result0、checks2、stage6、published1；
expected/projected均coarse26260/fine0，radio clock24895、剩余1365tick。
这轮实际覆盖了此前触发失败的参考正常推进，精确投影成立后完成发布。
T参考124/124，nominal/projected28695/fine85，实际提前500us的anchor28691，clock27288、lead1403tick。
两端PHY检查662次、mismatch0，format2/2、BW4/4、MCS10/pilot16字段及PSK同步字匹配。
`phy-observation.json` 独立字段/锚点复算pair=true，正式样本CRC pair=true，full_acceptance=false。

| 层次/计数 | G301 | T305 |
|---|---:|---:|
| 本地提交/编程/资源返回/Host收集 | 300/300/300/300 | 306/306/306/306 |
| 原生RX描述符 / 原生错误 | 330 / 3 | 330 / 0 |
| 非空原生任务递交 | 303 | 300 |
| service停止后丢弃 | 4 | 0 |
| 周期层交付 | 299 | 300 |
| 公开STOPPING拒绝 | 2 | 0 |
| 正式应用RX回调 | 297 | 300 |
| 有效数字消费 | 291 | 299 |
| 消费前取消 | 6 | 1 |
| 时间轴补零 | 3 | 0 |
| 正式交付内容错误 / 重复 | 0 / 0 | 0 / 0 |

T提交306与G原生303在数量上差3，匹配3个原生RX错误；错误记录在event201/220/252，
原状态41088/32904/32897，未直接命名为某种PHY原因。仍需逐方向/角色、相位与射频条件定位。
G后续303→299→297→291分别有4个service停止丢弃、2个公开状态拒绝、6个消费前取消，
未算作成功交付。T方向300个正式回调后取消1个待消费帧。不能用总计数抹去边界损失。

本轮实际证明按帧类型2/4MHz/MCS10字段安装的隔离候选，通过正常协议、原生IOB和正式任务回调
双向传输PCM；没有RF频谱仪认证，也没有证明48k24双声道/200SDU/s容量。
G的3个原生RX错误与3次补零继续计失败，尚未达到完整交付率要求。

正常STOP/RELEASE/对端终止：G term_rx1，T term_queued1/ack1；双端TERM失败0，
RX槽/公开池/TXPD/EM缓冲/可观测工作队列归零，credit恢复2。两端各一次加密安装及退休，
live_failures0、原始计数器初始化0、父/子保护3840；未覆盖错误密钥、重用和异常恢复全部路径，厂商加密生产者完整静止边界也未证明。
TX资源安全返回不代表空口ACK：公开结果仍UNCONFIRMED，历史END的tx_error300/306不改写。
不能因为这个旧混合计数而表述成“PCM没传通”。

Host峰2984/8192、overflow0；本地RX到消费max60559/61247us，均未校准跨端时钟。
60ms缓存仅回归，不能通过新30ms目标。原control-result总FAIL保留：TX成功未知、
安全全验收未实现、旧固定GFSK/固定PID判断不适用本候选、初始timeout观测检查失败。
没有修改原验收器让本轮变绿。独立字段及应用样本结果按其窄范围报告。

下一步：交换两块物理板角色以区分3个RX错误的方向/板号因素，核查事件机会/重传及相位，
再继续高SDU/分片/业务容量与低时延。AUTO初选/运行中事务、完整安全恢复、SLE回归及长测继续未完成。

## 角色交换和原样复测：短窗口已执行，RX错误仍未关闭

前一阶段提交 `f63ac239c`，运行镜像实现仍为 `923adaa21`，没有修改无线或PCM参数。
交换烧录成功：`flash-psk4m-swap-305-20261104-r1` 将node1/G镜像写入23121305；
`flash-psk4m-swap-301-20261104-r1` 将node2/T镜像写入23121301，两个flash/reset exit均0。
固件SHA仍分别为上文 `d204757f…4059cf`、`aa337143…e05a7`，完整值在build及flash清单。
第二次复测只用既有campaign复位两端，未重烧、未改播放缓存、时隙、PHY、安全或验收器。

| 观察项 | 交换r1：G305 / T301 | 同配置复测r2：G305 / T301 |
|---|---:|---:|
| 提交/编程/资源返回/Host收集 | 各300 / 各306 | 各300 / 各304 |
| 正式应用RX回调 | 294 / 291 | 299 / 298 |
| 有效数字消费 | 288 / 289 | 293 / 296 |
| 原生RX错误描述符 | 8 / 10 | 0 / 2 |
| 时间轴补零 | 7 / 9 | 0 / 2 |
| 正式内容错误 / 重复 | 两端均0 / 0 | 两端均0 / 0 |
| 本地RX→消费max，未校准us | 63441 / 61404 | 60522 / 63366 |

原始目录为 `control-psk4m-swap-20261104-r1`、`control-psk4m-swap-20261104-r2`。
每轮源计划3s；完整观察窗口分别45.158170360s、45.132444762s，**不是45s持续PCM**。
独立 `phy-layered-observation.json` 的字段/锚点检查与正式样本CRC两轮均匹配；
G在r2真实覆盖reference125→126。PHY mismatch均0，原control-result总FAIL全部保留。
Host峰2984/8192、overflow0；两端正常终止、公开/原生可观测池队列归零、credit2。
两轮子加密安装/退休各1、live_failures0，仍不证明完整安全生产者静止或M4完成。

交换r1保存的前四个错误样本在两端都为event29、39、66、89；G状态0x8081，
T前两个0xa080、后两个0x8081。每端仅保存前4条，T另6条/G另4条未采到逐条状态。
复测r2仅T有2条0x80c8，event29、41；G错误0。不得据此把错误固定归为某板、某角色、
射频干扰、父链冲突或接收窗口。共同事件号是后续关联调度/空口观测的线索，不是原因证明。
错误描述符也包括空包机会：交换r1两个方向programmed减peer非空原生RX分别9、7，
并不等于peer错误描述符10、8，不能将每个错误直接计为丢失一个PCM。

### 可复用的分层对账

`pcm_observation_evidence.layered_pcm_observation()`核对单正常退休、单PDU/SDU、单epoch：
TX提交/编程/退休/credit，原生RX排空，service全部分支（含同步丢弃），周期层，
公开入口拒绝，回调前取消/过期，回调后取消/过期与有效消费。PCM与CTRL同名END按域分开解析，
缺行、重复行/字段、错误角色/代次、越界计数、ISR输出及未回收资源均不通过对账。
多epoch、分片和异常退出需各自契约，不借用这些等式伪装覆盖。

`phy_evidence.py`复用该函数并输出相同wire/双角色的方向总数；没有新增接受通过门槛，
没有更改历史结果。`accounting_consistent=true`只证明差额可解释；RX错误、补零和内容错误
单独报告，TX空口结果固定UNCONFIRMED。停止丢弃不计作接收成功，补零不计有效消费。
三轮六个端点的计数均平衡；此前G301的297回调/291消费等历史值也不会被覆盖。

28个观测测试、11个安全证据测试、4个PHY证据测试通过，属于离线工具验证；
未因工具改动重建固件或声称主机测试代表硬件通过。原始三轮、两次烧录、比较结果、
工具快照/测试与哈希索引见 `artifacts/ws63-audio/psk4m-swap-evidence-20261104-r1/`。
实现提交以该目录commit.txt和Git中本节所在提交确定。

重现（control命令复位两板，离线分析不访问设备）：

```
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/control_campaign.py NEW \
  --node1-build artifacts/ws63-audio/build-psk4m-projection-node1-20261104-r1 \
  --node2-build artifacts/ws63-audio/build-psk4m-projection-node2-20261104-r1 \
  --client-serial 23121305 --seconds 45 --full-window
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/NEW
python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py
```

此轮完成两种物理角色映射的短测覆盖，未完成每角色1小时/最终24小时、交付率、校准时延、
故障恢复/安全负面及普通SLE回归。RX错误继续追踪，不以最好一轮宣布修复；
48k24双声道容量、低时延、真实AUTO初选与运行中切换仍在主目标待办。
