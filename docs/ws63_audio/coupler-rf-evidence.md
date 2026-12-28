# 正常 IOB 与 RX2 被动采样：2026-11-21 有限判别

2026-11-23 授权更新：用户随后明确“允许直接烧写，不需要临时”，并确认这些板均可
烧写。23121301/23121305/23121309 可沿用正常应用候选与 nRESET，不再要求每次
以临时固件方式自动恢复309；原应用备份及恢复能力仍保留。不据此写启动器、校准、
直接NV或eFuse，不扩大到其他设备，不改变固定轮次/首异常停止等实验约束。下文
各历史批次的原写入范围、临时恢复事实和失败保持原样，不用新授权改写旧结果。
本次源所有权软件节点没有烧录、复位或采样任何板。

本记录承接 `sync-frame-contract.md`，不是另一套 IOB 计划。goal ACTIVE，旧 FAIL、
320B 基线、高格式低时延/AUTO/M0～M5 门槛不变。软件封装、资源退休、空口 CRC、
正式交付、消费、互通分别判定。没有因本轮修改媒体、缓存、r1、2ms、credit 或时隙。

## 身份、实际轮次及范围

原冻结 `configs/pcm-coupler-rf.json`：G309/T301、G301/T309 交替各两轮，0 retry。
用户已明确批准309临时应用烧录/nRESET/原区恢复；只写 `[0x230000,0x3d6000)`。
实际只执行前两轮，各两代 nominal3s，40s是UART观察窗口。第二轮 G301 原生事件298
出现一次厂商 LATE（正常641/总642，kind1），按原门槛停止，第三、四轮**未执行**。
不将其命名为空口丢包或改变门槛续跑。原正常控制、live map、内容及安全资源检查
通过不等于总质量通过；两轮原质量 FAIL 均保留。G301 原 tail_cancel 检查也为false，
不能隐藏为总体成功。

根证据：`artifacts/ws63-audio/coupler-iob-rf-20261121-r1/`；正式轮次在 `normal-iob/`。
`hardware-summary.json`从各原control-result保留分代源跨度、正式交付、消费、取消、
补零、TX/RX包络及资源。八个方向/代次实际源first-last为2.989968～3.060107s，
不是连续40s音频。合计产生2414，正式交付1306、消费1289、已交付STOP取消17、
补零1059。补零不计交付，计数不是逐帧缺失归因；跨端时钟未校准，不报E2E通过。

旧9ecfbd1b候选/9daf54f5构建冻结用于隔离，未换成后续codec候选：

| 文件 | SHA-256 |
| --- | --- |
| node1 signed | 59351ef85adcc68a8c5a6419931d9af5c45b92f3b46d08075cd53aad39a102d3 |
| node2 signed | ded1b36303c7bbbcb1a8dc58d8b08dd6a90e8c6b32358e4f0e968659325a83ae |
| 原Controller | 017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f |
| 原ROM | 22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db |

每轮result另有真正执行的两个overlay库、ELF、FWPKG和manifest哈希，不把原库哈希
冒充改绑后库。初次SWD准备、残留固定pair CLI拒绝、quiet control选择guard拒绝全部
保留，均未冒充正式无线轮次；烧录至正式UART采集间自主历史缺少可审计源时长。

## 实际采集

309 RF→DBDC3000500600C Input，Output→天线，Cu→E310 RX2，用户确认的接线未改。
使用原OEM RAM 2R2T接收组合，正常IOB使用与音频相同Controller，未发SLERST/SLETX。
原厂测脚本仅按SHA钉住并导入接收/SSH逻辑，不执行厂测main。真实读回16MS/s、
LO2441MHz、模拟带宽10MHz、RX2 voltage2/3、B_BALANCED、manual0dB、TX LO down、
DDS0、loopback0。每轮两段8388608复样本，均0.524288s/33554432B，四段完整下载，
峰值65/15/62/16 ADC码、削顶比例0；样本丢失无设备计数器，仍UNKNOWN。

首轮沿用同boot/同配置的原quiet pre，因准备等待不紧邻媒体，背景平稳未证明。
全部control/rawIQ/下载完整性和采集触发身份保留于receiver.json与result。有限带宽/
窗口不等于全跳频捕获；Cu本地TX和天线入射不能按相同耦合条件处理。型号目录名义
30dB及AD9361额定输入仅作原规划，未新增逐频S参数或输入功率实测。

## 本机标准与独立判读

本机 `security-standard-20261102-r1/sle-v2.2.0.txt`：6.3.3的FT2、6.4.1.4表4 A3，
6.10.1 CRC，6.10.4按事件起始调度时隙低6位加bit6=1产生种子，控制编码比特与数据/
MIC/CRC编码比特连续加扰。表4长度包括物理数据信息和可选MIC。不能使用厂测无加扰
解码器直接判正常链路坏头。

复用参考 `sparklink-sim` 3e321f44326f137247353a5d843d550cb7784075 的实际Python
源快照，见 `offline-sync/inputs.json`/model。原树只读；保存实际dirty状态和全部源码
哈希，不只凭HEAD重现。已知SED同步字的四种显式序列化假设、7个频偏中心，1相位
分度/16符号能量窗/同步门槛0.85均固定；同步不使用载荷或CRC。

去重只以原IQ同步位置±8样本和最大相关得分，**先选同步，再解头**。选出19候选，
仅两轮media-one中有已同步候选；media-two均未得到。45条频偏重复假设不是45包。
无加扰初始控制头检查45/45未过的原记录保留，不能称空口坏头。使用标准64个合法
事件种子后，19候选均得到唯一控制头CRC12通过，独立标量CRC也一致；其中12个为
length0空包，7个data length327、CRC24通过，另用独立标量寄存器逐比特核对一致。

| 直接RF判读（参考模型假设下） | 结果与限制 |
| --- | --- |
| 同步 | base SED半字次序/LSB位序得到相关；非校准信道/时间证据 |
| 控制头 | A3 packet_type0，保留位0；空包LQI10，7数据包LQI8 |
| PHY数据 | 7包327B含适用MIC，CRC24通过；内容为密文字节，不据此证明MIC或PCM |
| 包身份 | 尚无确切事件/SDU/方向和TX→RF→RX唯一join，数量0 |
| 标准同步适配头 | 密文未合法解出，外层链接态2B/条件类型索引由谁生成仍未闭合 |

64种种子枚举是有界诊断，不是已知事件起始时隙。频偏搜索+CFO存在符号采样歧义，
不能把搜索offset当实际跳频信道；不按邻近时间或类似载荷硬配。7包CRC正确也不等于
完整标准单播、第三方互通、安全或音频质量通过。

## 新发现：SED与逐包发送模式未一致

所有实际SED观察为原预期format2/BW4及MCS10相关位，但7包数据的LQI均为MCS8，
使用QPSK/无编码才能按独立同步后唯一控制头给出的模式还原327B并通过CRC24。
不能继续将SED读回正确表述成“每个实际数据包已按8PSK3/4发送”。

原库 `abi-secure-rx-layout-20261103-r1/evt_task_gle_iob.c.obj.asm`：
fill_txpd+0x86读取SED168，+0x90读TXPD18；format2路径+0x9a清低6位并OR2写回。
本轮有界最终描述符在TXPD+18也为0x02。这是逐包配置来源的**直接指令/内存证据**，
与RF现象相符；位域语义/是否允许运行中覆写尚须在实际C＋原厂构造器验证后决定。
不按其它芯片位号直接写，不在本轮同时改PHY、时隙、BODY或地址。

下一最小工作是核对原生逐包MCS选择/空包与数据包的区别，把实际发送方式接回
既有PHY/业务预算及readback。327B RF与323B native BODY+4MIC的长度一致是线索，
因无同包join/解密，仍不足以证明缺少或重复链接态2B。不能为利用P₀−2盲加头。
P₀=B+2、F=B+4、D=F+3、align4/容量/MIC/EM重叠/恢复原地址/安全退休保护保留。

## 工具验证及复现

新增正式工具 `coupler_rf_analysis.py` 和 `coupler_phy_review.py`，无设备操作。
在根目录按tools README命令运行，分析输出为新目录，不覆盖原IQ/旧失败。
`offline-phy-r3/review.json` 是本次最终判读；r1/r2和初始无加扰假设仍保留。
三个合成边界测试及合计24相关工具测试通过，见phy-tool-tests-r3.log和
related-tool-tests.log。合成覆盖MCS8/10、连续头/数据解扰、错误种子/CRC、截断、
空包、同步选择不被CRC改变。**不是SDK新构建或新的硬件通过。**

初始合成测试复用了参考通用frame_to_symbols，其先调制再插导频的简化会改变后续
符号奇偶相位，造成两个失败；原phy-tool-tests.log保留。fixture改为按标准绝对符号
位置生成，每插入导频后推进位置，没有修改接收解码或实测IQ去迎合测试，参考树未改。

## 触发时刻复核与恢复终态

进一步核对发现：`audio_pcm_endpoint::event()` 在本候选将完成事件交给
`ws63_control_journal_event()`，`flush()`又要求`audio_service_session_reports_ready()`
（包含实际父链退休）。第二窗口据此匹配的EVENT/START generation2是在退休后
render的**历史事件**，不是实时通知；CONTROL_RECORD captured_us早于输出时刻。
因此两段media-two均不能算活动源采样，不能以“完整文件”满足活动流覆盖。它们
无同步候选的结果保留，不据此判第二代IOB射频没有发包。第一窗口有真实RF候选，
但也不凭READY日志单独证明整个采样窗与源重叠。

SSH日志显示四个窗口从host触发到采集shell开始分别0.307687/0.326041/
0.556761/0.314222s；采集shell墙钟含启动/等待，不能当硬件采样起点。这些延迟和
UART历史输出都不可以直接用于跨端校准。独立capture-window-review.json保留判别，
原round result不改写。工具现显式记录历史journal边界与source_active_proven=false，
没有把它改成新的正常媒体触发或补跑试次。下一批RF必须先具备真正在线的有界
源代次通知或预先armed的采样安排，不能再用退休后START输出冒充实时触发。

恢复已完成，`restoration.json` SHA256
`2a799180fd1ef58a7cfe5873e547b98bf55b8c6ac6b548a07a9c8c91e946362f`：

- 309原应用整区1728512B写回、验证和完整读回相同，SHA
  `1b9cc861727a45d83d3f1453eb8f76662270c038447028fef7d0321addbbeacf`，nRESET/CPU running。
  写入900.743652s，验证86.897491s、整区读回86.940140s；工作区不足提示后原有回退
  验证成功，日志保留。仅声明应用范围恢复；正常配对可能更新的NV未强制覆写，
  不宣称原4MiB逐字节全恢复。
- 301恢复采样前cancel-source node2，signed
  `5301573ae2359ea72b59541deb10fbd702fb5e6bce4ac5029109e183b989e658`，原串口工具exit0。
  只读快照quiet/CPU resumed，池/在途资源0；新boot没有故障冻结记录，带fault-public
  的原CLI相应退出1保留，不能将无故障快照缺失解释为新资源泄漏或故障验收通过。
- E310恢复原生产PL/FIT/6.12.77、taint0，boot
  `2e5d0436-b1d1-424d-9c84-6c9859e01dc9`，原内核owner prepare→stop，idle/queue0，
  原8MS/s/3MHz/2450MHz/50dB/ALERT全部读回，不提交TX任务、不写持久启动配置。
  只释放本会话逐项核实的空闲hw_server进程组；305及其它设备未改写。

两轮各117份冻结observer哈希匹配，独立完整重放与原control-result结构完全相同，
原FAIL未改写；见independent-review。旧codec940项索引中6份后续合法变化的tools
源码已用Git34faef41精确原blob另存解析映射，原索引/旧结果不覆盖，未重跑硬件。
本次新增触发边界反例后25相关工具测试通过，仍无新增SDK构建。源码工具提交
`be16d281`；恢复/触发语义和执行状态接续小提交。所有原始数据由最终seal清单钉住。

下一优先核实IOB fill_txpd逐包模式与planner一致性，再关闭同包封装责任；不盲写P₀−2，
不将7包CRC、1306次正式交付或本次恢复当M0～M5完成。正常软件、实板、RF、安全、
互通和完整工程验收继续分账，原两轮FAIL保留。

### 2026-11-21 逐包MCS修复软件小里程碑

独立复核同017a库ACB `set_txpd_phy_info`：+0x2a～+0x40分别把SED92[14:13]、
SED126[3:2]写入TXPD18[1:0]/[3:2]，保持其它位；不是Hi3322/Hi3372位号移植。
本模式对应3|8=11，原IOB写2与RF的MCS8一致。

`ws63_native_tx.c`在显式`WS63_AUDIO_PCM_TX_MCS_FROM_SED`候选中，producer先复核
handle/EM范围及当前唯一PSK4M/MCS10配置，再调用原厂重配置。原厂fill通过严格
weak+native alias保留指令，音频slot只在原函数返回后、原队列发布之前改低4位。
非本音频节点走原函数；默认关闭。非法配置在counter burn/新节点发布之前故障，
已构造之后出现readback故障则保留资源并报告失败，不宣称可回滚或空口未发射。
BODY/320B PCM/P0/F/D/align4/EM重叠/MIC容量/原地址恢复/UNCONFIRMED/credit不变。

SDK入口`--pcm-tx-mcs`要求secure PSK4M BODY restart和既有包络观测，manifest新增
`pcm_tx_mcs_version`；CMake二次拒绝不匹配。退休后TX_PHY固定小记录计数和前后位，
无ISR打印/应用回调。不是新数据面或通用PHY能力。

`tx-mcs-software-20261121-r1`保留实际C/ASan+UBSan+默认LSan结果、108工具测试及
失败过程；`tx-mcs-native-20261121-r2`20/20明文/加MIC查询组合执行原厂RV32
init/prog/fill/update_dataid与实际C，逐字节BODY/完整TXPD、2→11写入顺序、原队列
发布前位值、取消/STOP/再启/资源退休及原地址恢复检查通过。分配器、时钟、MIC查询、
列表和退休指示仍是夹具，不代表芯片AES、调度、RF、正常协商或真实重启通过。

最初fixture全入口的测试代码bank溢出失败保留，改为只编译本次periodic分支，未
扩内存或放宽边界；原正常入口测试仍存在。一个Host测试最初错误地尝试复用故障
会话，现明确故障后退休，新会话恢复不在该夹具证明范围。下一冻结SDK/相同参数
A/B及角色交换硬件，不改变缓存、r1、2ms、credit、时隙或其它策略。

补充验证：29项默认TX/align4/容量/明文加密批量/启停主机sanitizer回归通过，未放宽原池或退休契约。

2026-11-21逐包MCS SDK冻结：同源A/B两节点共4份SDK成功，80项原链接检查各通过；
另最终ELF确认original prog→owned fill→native fill且fill在原列表发布之前。A保留原字段，
B仅--pcm-tx-mcs；component-source-comparison记录两节点组件源逐文件完全相同。
初个B在CLI白名单缺新flag处退出2、未编译/未操作设备，失败保留；补精确白名单后
B1在独立r2构建，未重建已成功A1。127关联工具检查通过，默认/混合MCS策略严格区分。
configs/pcm-tx-mcs.json冻结ABBA两角色4轮、每轮2×3s、40s观察、0重试；首native/
map/core/content/MCS/资源故障停止后轮。current301/305真实ELF快照quiet/CPU恢复。
下一立即该固定硬件对照；不动309/E310，不以SDK/QEMU替代硬件或RF。全M0～M5 ACTIVE。

SDK签名SHA：A1 b4a09b61bdbd58ab62bdaea5053e53158a6740a7fc6ba127e30cdb0d25fc7f39；
A2 e9b7e534c567b9295114fcdd2eead046d8bd151f6454fca9d18e95224d566916；
B1 552a02027ec5059e3b1b3425ec9acec506c6a43223fcee73e3cb8df6f4510675；
B2 f0892344b2eb3d05b11a8d30a734edd4194d0986cdb49e2e56cdb7a40e3bbb2c。
精确manifest/ELF/FWPKG/overlay哈希见readiness-tx-mcs-20261121-r1/matrix-plan.json；
原链接/新增调用顺序审核和源比较见tx-mcs-sdk-20261121-r1。新TX_PHY观察仅作逐包构造
和一份最终描述符证据，不自动授予空口MCS、MIC、交付/时延或AUTO。

### 2026-11-21 逐包MCS实板：3/4轮执行，角色交换的第二代流失败

软件bf1bd427，构建/严格版本/见证工具ccea5599（SDK构建时的白名单补丁随后由该
提交归档；精确组件/工具快照及dirty状态随manifest保存，不只依赖HEAD）。原ABBA
按A T301/G305、B同角色、B T305/G301执行；第三轮发生真实TIMEOUT，第四轮未执行，
无重试，未触碰309/E310。readiness-tx-mcs-20261121-r1保留原计划、所有写入/复位、
原control-result、原分析脚本异常和两端退休快照。三轮原完整质量判定均FAIL。

| 轮次 | 原厂/修复 | 公开提交 | 原生已编程 | 正式交付 | 消费 | STOP后取消 | 补零 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | A 原厂，T301/G305 | 1204 | 709 | 673 | 666 | 7 | 518 |
| 2 | B 修复，同映射 | 1211 | 718 | 685 | 676 | 9 | 508 |

这两轮8段实际源first-last2.988842～3.060442s，40s只观察；A本地过期480/其它失败15，
B过期491/其它失败2。不得据小差异宣布交付率、调度、同步或低时延改进。两轮原
正常协商、phase-only安装/回读/返回、保留ISO的STOP/START、RELEASE和资源门槛通过，
仍有UNKNOWN、Host准入/派发迟到和补零。完整重放与原结果相同，见tx-mcs-hardware-
20261121-r1/summary.json，**该文件中的计数只覆盖正常完成的轮1/2**；combined-summary
另明确包含失败轮3，不能把正常子集合计数当三轮总数。

B的两种映射共4份实板TX_PHY，前值2/后值11、faults0，第一最终TXPD低4位均为11。
checked为633/634/466/467，applied为411/307/263/227；计数是构造/重配置次数，
不是空口成功包数。A没有新记录、最终TXPD仍为2。该结果证明本音频所有者构造与
已准入SED一致；本批RF采样0，不能据此宣布真实空口LQI10/MIC或唯一同步封装已证明。

第三轮细节与直接失败证据：

- G301：CORE_FAULT origin1、result-8，最后正式有效RX9804036us，到本地故障
  10805790us间隔1001754us，符合现有1s无有效RX看门狗；该间隔不是空口丢包时长。
  没有待控制操作，不能命名为START控制响应超时。后续本地child live失败-9/父链
  退休保留；G自身core先于本地child故障，未用两板未校准时钟排序。
- T305：CORE_FAULT origin2/result-3后端通知，触发时钟无有效值；后续原生故障-10，
  不能据该码命名CRC/MIC或逐包MCS错误。native事件G471/T474均normal，无LATE/CANCEL
  统计；TX_PHY故障0不证明其余链路无故障。
- 第三轮正式439/消费437/补零386，bad/duplicate0；故障取消尾帧2，与正常STOP的
  16次尾取消分账。8份第一代正式回调样本独立CRC一致，第二代样本覆盖缺失，不能
  把第一代样本当完整两代验证通过。
- 当前代源实际first-last：G第二代1.010360s/102次生成，T第二代1.409933s/142次。
  故障报告仅保存当前source_run，前一代first/last未保留，不推算成完成2×3s。
  旧fault_source_observation把当前代generated与END生命周期submitted比较，因此
  source_counts为false。保留该失败；需要补跨代冻结源历史和正确分代对账，不能
  将此诊断缺口误报为实际生成计数已坏或改变谓词取得通过。
- recorded_fresh_reset旧检查实际混合了selection.has_failure_or_exception：两端
  显式reset/唯一boot选择均已成功，false由真实故障标记触发，不是复位边界缺失。
  原独立回放完整保留false；不修改原验收器。临时normal-only分析器随后因
  source_phase_budget=None抛异常，原日志保存，不能把分析器异常当故障根因。

第三轮独立复核在tx-mcs-failure-20261121-r1/summary.json；三轮全部control-result
使用各自冻结observer重放一致。正常32个及故障8个回调CRC样本分别记录，不替代
逐帧/线上SDU身份。三轮3264公开提交=1915 UNCONFIRMED+1327本地过期+20其它失败+
2取消；1917原生编程全部安全返回，其中2在故障出口取消，不能报空口成功。
合计正式1797=消费1779+正常STOP取消16+故障尾取消2，补零1412不能算有效接收。
计数闭合仍不是逐补零归因。失败轮公开结果来自匹配parent/session/source/capture的
冻结RAM字段，UART缺少正常TX_OUTCOME行，不伪造补行。

状态和预算：两板当前安装B（G301 node2/T305 node1），已parked/core gen3，TXPD/
缓冲/队列/公开池0、credit2、worker已删并释放、CPU运行；这是故障退休，不是正常
第三轮RELEASE、再次START或自动恢复成功。当前只读快照不能倒推已丢失的第一代源
历史。OPEN选定驻留两臂均2912B，组件SRAM输入段A157228/B157236B，非整机内存。
新fill编译器帧16B、producer160B，原fill另48B；不是完整ISR/ROM/异常栈上界。
正常轮的4份HOST_STACK峰值为3608/3912/3608/3912B，均来自8192B任务栈、overflow0；
这是本轮有限路径实测，不是安全/异常/加密所有路径的7KiB上界证明。

本节点封存入口为artifacts/ws63-audio/tx-mcs-evidence-20261121-r1/：Git源码/工具/
文档快照、四SDK、实际C/原厂指令验证、三轮原始硬件及独立复核索引分账。
input-sha256.json不含自身；summary.json记录第二遍独立读回校验，不把文件哈希一致
当成协议或硬件验收。此前RF与309恢复封存在coupler-iob-rf-20261121-r1/seal，未替换。

本节点保留默认OFF对照：后续正式PSK排障使用已验证局部字段修复候选，A仅作为原厂
行为对照，不把旧MCS8行为宣称为已实现MCS10。下一优先补第二代源/接收的故障冻结
分账，核查供给、原生RX→Host→周期准入/交付的1s缺口及安全恢复，再继续协议及
业务planner。现有缓存/r1/2ms/credit/时隙保持；高格式低时延/AUTO、RF同包/标准封装、
安全恢复、普通SLE、校准E2E、逐补零、第三方及长测/M0～M5继续ACTIVE未完成。

2026-11-21 接续8db91df3故障代史实板：独立新2轮计划执行首轮G301/T305后，第二代
复现真实fault，后轮未执行/0重试。本轮RF0，309/E310未触碰。G第二代生成/接受100，
正式/消费0；T第二代正式/消费100。G启动初始化last_rx后1001217us触发看门狗。
新冻结历史两端完整，12份分代正式样本独立CRC匹配；原控制/质量FAIL保留。499原生
安全退休、credit2、工作任务释放。该观测关闭“清空cycles导致源/样本丢失”缺口，
不关闭第二代接收、空口结果或恢复问题。详见endpoint-rearm.txt最后实板段。
# 2026-11-21 work-package split after 3c273c662 (goal remains ACTIVE)

Priority remains the second-stream G301/T305 one-way gap. The following are
independent acceptance items; none is named "synchronous unicast passed".

| Item | Current direct evidence | Next acceptance evidence / concrete boundary |
|---|---|---|
| Actual MCS | Owned final TXPD low4=11 on repaired 301/305; old RF data LQI8 | New normal-IOB repaired-firmware RF with independent LQI/modulation/coding and original PHY expectation. No repaired RF packet yet. |
| IQ coverage | Old media-two START was a retired journal output | Prearm bounded IQ before actual source window, record capture launch and source intervals. No unsynchronized cross-board latency claim or full hopping claim. |
| Standard envelope | Actual C/native constructors, BODY3 standard segment/length plus group-scoped SDU identity | Compare actual linked identity, conditional type index, BODY, MIC/CRC/lengths. Hardware insertion/stripping still not uniquely identified; no P0-2 or skip2 change. |
| Same-packet chain | Bounded software/descriptor/native RX/callback/sink evidence exists | Unique real event/PDU/SDU plus explicit local generation mapping, TX to RF to RX to formal delivery and consume. Current exact RF join count0; ticket/epoch identities are distinct. |
| Encryption | Existing secure periodic entry and encrypted RF CRC | CRC is not MIC. Keep security checks; unsupported plaintext is not enabled. Any local decrypt requires actual private key/nonce/counter context without logging secrets. |
| 301 second-stream gap | G generated100/formal0, opposite formal100; retired FIFO counters insufficient | One fixed pre-cleanup watch with unchanged existing candidate; see endpoint-rearm.txt. Then fix only a proven first inconsistency and run an unprobed finite regression. |
| Third party / long run | Reference libraries only, no suitable real PCM peer acceptance | Actual capable Hi3322/Hi3372/GT-TE discovery/configuration/lifecycle/data test. Still unexecuted; original safety/latency/AUTO/SLE/long-run requirements unchanged. |

309 original authorization is exact old candidate pair and [230000,3d6000).
Latest 8db node1 ends3d7180/node2 ends3d71c0 (sector end3d8000); even MCS-only
candidate ends3d6a80/3d6b00 (sector end3d7000). These are concrete new write
ranges/candidates, not covered by that original authorization. Before requesting
expanded scope, verify the actual partition limit, current owner/firmware and
double-read backup for the full new erase span, then give exact candidate and
restore plan. Do not bypass coupler_rf.py's old hash/range guards. This does not
block the already authorized 301/305 fault diagnostic. E310/309 wiring unchanged.

### 2026-11-21 repaired RF concrete readiness, not execution

One real 301/305 diagnostic and observer failure are recorded in endpoint-rearm;
that round did not arm the fault breakpoint and did not reproduce the old G0.
No RF/CRC/new unique join was acquired. Work-package failures remain separate.

309 current read-only AP1 double copy completed without halt/reset/write:
[230000,3d8000)1736704B both SHA
c44fbb03699e1280ffb158bbba9ad91c8d9e1ac5f261a258d43c8ce7955d8608,
and identical to the original complete factory flash slice. Header0x200000/800B
also double-identical, SHA41ec9d2579bda1437da1797534dcca2e531c6f9f3166e3bdebd4edae2849fd86.
Actual partition header at0x200380, parsed according to partition.c and
param_packet.py: imageA230000..470000; added3d6000..3d8000 is inside imageA,
not NV/calibration/FOTA/startup. Whole expanded range is prepared for exact
restore/writeback/readback; original factory backup and prior restore retained.
This does NOT authorize new write scope. OpenOCD start/end CPU running.

Exact candidates are the existing8db node1 signed88a125d1e4e8df2e05b7d99861337a588e88053293493dd72a0071623eeae22e
and node2 c6123dd51361107e3a042257a01524c88e372449e64b67f848b46c7023affb2c;
source/ELF/FWPKG/overlay hashes and sector range are in the pending
followup_repaired config and artifact fixed-rf-plan.json. Four ordered rounds:
G309/T301,G301/T309,G301/T309,G309/T301; two nominal3s sources/40s observation,
zero retries, first native/core/map/content/resource/IQ safety failure stops
remaining rounds.320B/10ms, secure BODY3/align4/MIC/overlap/credit2/cache/r1/2ms/
wireless geometry unchanged. Restore309 exact expanded factory range at end;
301 returns to its current candidate.305 is not an RF participant.

Fresh readonly E310 inventory: production boot2e5d0436-b1d1-424d-9c84-6c9859e01dc9,
6.12.77,taint0,owner idle/queue0. No image loading/configuration/IQ yet in this
stage. A fresh controlled OEM RAM handoff and actual receiver readback is still
required. Exact coupler wiring remains309 Input/antenna Output/RX2 Cu; new
S-parameters/input-power/reverse observability are not inferred from its name.

Existing passive_rx2 gains explicit prearmed receiver-only mode: precontrol,
16 sequential existing-size0.524288s chunks,postcontrol; default remains four
records.512MiB host IQ,one32MiB remote chunk at a time. Start receiver before
normal IOB campaign, record actual host launch marker/process and SSH times.
Download/guard gaps are retained;8.388608s sampled is not continuous time and
not source duration. The host launch marker is NOT ADC/source onset. Packet
identity/CRC plus same actual installed sync context must establish any usable
media evidence; no successful packet means failed RF coverage, not no TX.
No journal generation2 START trigger.15 receiver tests pass only on command
fixtures; this mode has not yet been exercised on E310. No new SDR platform or
factory AT TX is introduced. Plaintext remains unsupported in this entry;
CRC of encrypted data is neither MIC nor PCM validation. No secret is emitted.

Evidence: artifacts/ws63-audio/rf-repaired-readiness-20261121-r1/{backup-process,
backup-verification,E310-production-inventory,fixed-rf-plan}.json and private
0600 double-backup files; receiver-tests.log. New erase scope/candidates require
explicit confirmation; old coupler_rf image/range guard is unchanged, not
bypassed. Once approved, integrate that exact scope and fixed train into the
existing normal campaign, not an alternate IOB data plane. Current G second-
stream root cause, RF MCS/field ownership/unique join/MIC and M0-M5 remain open.

2026-11-21 authorization arrived before any RF round: user explicitly approved
both frozen8db images, expanded3d8000 range and fixed matrix; then authorized
"允许直接烧写,不需要临时" / "这几个板子都能烧写".301/305/309 application writes
and nRESET need no repeated confirmation.309 may retain final audio candidate;
original private double-backups remain. E310 production/config restoration is
unchanged. New explicit --coupler-rf-repaired selects only those signed/FWPKG
pairs; original --coupler-rf candidates/end and ordinary device scope remain.
Current preparations:309node2/301node1 normal serial flasher terminal0; fresh
OEM RAM boot37230edd-98a4-422e-98af-cf14fa999d36, recovery assets verified. Initial
physical-key read found no OEM RAM host key yet; strict first SSH handshake
triggered normal key creation, then same-boot physical public pin/strict SSH
verified. Both preparation results retained, no media round/retry in those steps.
Next fixed matrix uses --repaired and exact installed receipts to avoid repeated
first-round flash, actual premedia resource check, one exclusive receiver worker,
prestarted train and normal control_campaign. It joins that worker before any
receiver restore, including errors. No retired generation2 START trigger remains
in the new branch.10 coupler/15 receiver/3 flasher host fixtures passed; new RF
hardware results still pending in this entry, not claimed by these tests.

### 2026-11-21 repaired normal IOB/RX2 actually executed: limited MCS10 air proof

Source8db91df31, integration05282333 plus saved exact execution drivers. Original
four-round plan executed1:G309/T301 and2:G301/T309; round2 G301 first non-normal
LATE event/group76 (native kind1, matching program/map/lease context) and final
fence normal633/late1/cancelled1 triggered the fixed stop.3/4 unexecuted,0 retry.
This is not the earlier G301/T305 generation2 formalRX0: this batch has formal
progress in both streams and directions, so that earlier failure remains open.
Original full quality results BOTH FAIL and independent frozen-reader replay
identical. No cache/r1/local2ms/credit/slots/BODY/align4/EM/MIC policy changed.

Actual source spans us: round1 T2988395/2991574,G3040586/3060579; round2
T2988429/2992748,G3040362/3039966.40s is UART observation, not source duration.
2422public=1460UNCONFIRMED+947local expiry+15other failed.1460native programmed,
safely returned and collected, not air acknowledgement.1351formal=1334digital
consume+17local STOP-tail cancellation;1003zero, content error/duplicate counters
zero.32formal callback CRC samples independently reconstructed. Unknown gaps,
per-zero attribution, late delivery and calibrated E2E remain separate/open.
Both resource snapshots quiet/credits2/workers retired/CPUs resumed. Original
periodic/quality failures and incomplete DRAIN/recovery coverage are not waived.

32complete media IQ chunks (16per round), each8388608complex samples=0.524288s,
plus4control chunks.16.777216s sampled aggregate, not continuous source time.
No clipping; sample drop counter unavailable => UNKNOWN. Real receiver process
was already executing first IIO command before normal campaign. Host chunk
launch/return and SSH records retained; first round launch span78.709s, roughly
4.7-5.7s apart due guards/SSH/download, despite only8.388608s sampled. Do not
claim uninterrupted coverage or exact overlap from unsynchronized clocks. This
exposes an inefficient capture duty cycle; no mid-matrix strategy change/retry.
Original preflight missing-backup filename exit occurred before directories or
hardware access; preserved and corrected to actual double-backup contract. Local
first DSP environment lacked scipy before search; same exact source inputs run
with installed system scipy, no IQ/model/CRC expectation change. All32chunks
searched once (round1 split4+12 explicit subsets; round2 all16), no hidden CRC
selection. Reuse exact old model3e321f44 source hash inventory; model tree is
copied and frozen in artifacts. Synchronization uses actual paired SED sync,
seven fixed carrier offsets and four fixed serialization hypotheses, original
score threshold.85. No expected PCM or CRC influences synchronization/selection.

Round1:0 valid known-sync candidates. Round2 prearm-03:12deduplicated actual
known-sync candidates, each exactly one independently CRC12-valid A3 control
header, all LQI10. Eight complete327B data sections decode as8PSK/rate3/4 and
CRC24-valid. Post-Polar output passed an independent scalar CRC register check;
original decoder/source unchanged and its CRC return is never overridden.
Remaining4 are not counted as valid data. Thus MCS10 is proven for these8actual
sampled data packets in this installed-sync context, beyond the prior local
TXPD11 evidence. Not all packets/channels/roles or AUTO qualification. Paired
negotiated profile/SED and captured owned final TXPD11 match this MCS choice,
but no individual TX ticket is matched to one RF packet. Descriptor11 and LQI10
are different field encodings, not interchangeable ordinal identities.

Decoded A3 control includes packet_type/empty_packet/tx_sn/rx_sn/flow_ctrl/
async_sched/reserved/data_length; these control bits do NOT prove a conditional
2B type index or the linked-body PDU/group fields. RF data length327 is consistent
with native BODY323 plus configuredMIC4, not proof of unique insertion/stripping.
MIC/decryption/standard BODY bytes/SDU identity remain unproven on RF. No key,
nonce or private security context was read/logged. Same-packet TX→RF→RX→formal→
sink unique joins0; seed search64..127 does not establish actual event/channel.
No RXskip2, P0-2 write, payload expectation change or security bypass was used.
No third-party peer was tested. Real MCS success does not close standard unicast,
G301/T305 fault, native LATE, Host timing, TX status, sync/latency or M0-M5.

Evidence root artifacts/ws63-audio/rf-repaired-readiness-20261121-r1:
hardware-summary.json,hardware-review.py,independent-review (both originals fully
replayed/32callback CRCs), round-01/02 receiver IQ/metadata and resource captures,
offline-sync-four/other/second,offline-phy-first/second. Two firmware source
identities/signatures remain the authorized8db pair; current309node1/301node2
are retained per user direct-write instruction,305 not altered in RF batch.

E310 production PL/FIT restored. First SSH after login prompt timed out while
network had not become ready; preserved. Host sudo attempt to add management
USB address required password and made no change. Physical root console read
then verified productionboot602b93aa-c696-4a45-93fc-2d995c290154,6.12.77,eth0
carrier1/original192.168.5.210; no network mutation needed. Existing kernel owner
prepare/stop (no TXtask) restored8MS/s/3MHz/2450MHz/manual50dB/ALERT; actual readback
and idle/empty queue verified. No persistent startup write. Own idle JTAG server
released only after no active clients and exact PID/group identity; other
experiments untouched. Original309 factory backups remain private/read-only.

Final readback/seal receipt (same stage, no new trial):301node2 and309node1 were
read through AP1 for the entire[230000,3d8000) while CPUs stayed running, no
halt/reset/write. Both equal exact frozen signed candidate plus erased padding;
current-readback/processes.json records full-span and signed hashes. This is
post-run installed-image evidence, not retrospective same-packet/air identity,
and does not rewrite the original observer's installed_image_proven=false.
309 keeps node1 by user direct-write instruction; factory backup remains intact.

Seal source9db6690875fb51f61c11df4522c4854eca876461, compiled8db91df31; component
source is byte-identical since compile.4126files/1329678010B, independent
sha256sum --check exit0. artifacts/ws63-audio/rf-repaired-readiness-20261121-r1/
seal/input-sha256.json SHA77ed9e7cbc69a72dcb856b6dbba3eeceff4f7560ecbeb6534155f2a8b104f3d7;
input-sha256.txt SHAdad1d0c2b26cf37294dbee3d7b261c8f6960ea889411e839f3ccc4feb7ff831f.
Exact tools/source/SDK/IQ/UART/normal FAIL replay/watch failure and restoration
receipts preserved. post-seal/dependency-receipts.json separately binds that
unchanged index to freshly reverified qualified E310 recovery assets/reference;
no other tree writes or source changes.Original .gitignore and20foreign untracked
iso_probe tools remain unmodified/unsubmitted; no push/history rewrite. Goal
ACTIVE; next priority is original G301/T305 second-stream fault localization,
followed by actual standard identity/MIC/same-packet delivery closure, not another
unbounded RF or software-only campaign. The new bounded observer byte-format
fix still needs a newly frozen hardware boundary test; old rejected watch is
not a pre-cleanup snapshot or root-cause proof. No current device process remains.

2026-11-21 后续授权记录：用户明确“允许直接烧写，不需要临时”及“这几个板子都能烧写”。
本会话23121301／23121305／23121309可直接烧写音频应用并保留，不要求309恢复原厂
应用。仍先核对真实应用分区、当前设备所有权、备份和退休边界；不扩展到启动器、
校准、NV、eFuse或其他设备，也不改变耦合器/E310物理接线。本次fault-live只写301/
305，309继续保留前轮8db node1音频候选，未操作309或E310。既有原始备份继续保留。

## 2026-11-25 耦合板应用身份与资源预检

三只 J-Link 均可枚举。设备空闲后，用正式工具回读了 23121309 的应用区间
`[0x230000,0x3d8000)`。全区 1,736,704 B 与 8db91df31 node1 的签名应用加擦除填充
逐字节一致，也通过独立 `cmp` 与 11 月 21 日的装机回读一致。区间 SHA-256 为
`f30d59a6c9daa031b687b56e1f0547042a5fac8bcff49edaf677302ebd0a8ab3`。
随后短暂 halt/read/resume，13 项原生资源计数均为 0，CPU 恢复运行。原厂应用备份
及双读核验仍位于 `rf-repaired-readiness-20261121-r1/`，备份的区间 SHA-256 为
`c44fbb03699e1280ffb158bbba9ad91c8d9e1ac5f261a258d43c8ce7955d8608`。

预检复用了旧固件、原烧写回执和其中的资源证据。新的 `--application-only` 入口用于
缺少后续 IRQ/prepare 审计配置的原 RF 候选，限定为烧写记录的精确应用范围。默认
回读继续校验 SRAM、TCM 和实际中断分发表。主机 98 项工具测试通过，包含错误板号
模式、区间越界、擦除尾部损坏和默认完整校验不通过的回归。本次实板范围为应用
回读和资源快照，新增 RF／PCM 轮次为 0，新增 CRC 解码及逐包关联数为 0。
301/305 两角色的实际源时长和原质量失败见 `source-host-job-budget.md`。

```sh
base=artifacts/ws63-audio
prior="$base/rf-repaired-readiness-20261121-r1/round-02"
build="$base/build-fault-stream-node1-20261121-r1"
flash="$prior/flash-23121309/metadata.json"
python3 tools/ws63_audio/runtime_image.py 23121309 "$build" "$base/NEW_READBACK" \
  --coupler-rf --application-only --flash-record "$flash" \
  --resource-snapshot "$prior/resources/23121309/snapshot.json"
python3 tools/ws63_audio/periodic_native_snapshot.py 23121309 "$build" "$base/NEW_RESOURCES" \
  --coupler-rf --body-restart-resources --flash-record "$flash"
```

原始命令、读回和日志保存在 `artifacts/ws63-audio/` 下的
`coupler-309-readback-20261125-r1/` 和 `coupler-309-resources-20261125-r1/`。
安装身份已核验。下一批正常 IOB/RF 仍需分别冻结 PCM 与采样窗口，并将实际无线包和
对端正式交付逐包关联。原 M0～M5 验收继续开放。

## 2026-12-13 方格 G／309 T 下一独立媒体窗口的取证约束

本条是下一候选的采集条件。已冻结的 `hi3372-native-media-20261213` 仅一轮，
RF=0，保持 FAIL，不追加重试。按同代次四次错误推算，309 事件 9 已进入连续
描述符异常，早于首次装载 320 B 的事件 13。两端首次实际发射事件仍待实测。

下一次另行冻结同一双端窗口时，同步准备已有 E310 RX2 被动采样，不增加板或轮数。
在正常 OPEN 之前使接收器就绪，覆盖 START 前空帧、双向控制和首次带载切换。
不以退休后的 journal 或 309 首次提交触发。旧每段 0.524288 s、启动间隔约
4.7～5.7 s；本轮 309 源生成跨度仅 0.978879 s。优先在 E310 本地容量允许的范围内
连续或背靠背有界采样，窗口结束后再下载。预先冻结频点、采样率、带宽、增益、
样本总数及截止条件。保留启动开销、实际样本计数、间隔、削顶与丢样证据。没有
共同时基或采样空洞无法排除时，覆盖标记为未证实，不按主机启动时间推断重叠。

定向耦合器 Cu→RX2 优先核对 309 自发方向，方格经天线入射的可见性单独验证。
按本轮 2 MHz GFSK 实际配置独立解同步、PHY、长度和 CRC，保留实际信道与事件、
PDU/SDU 和代次映射。缺信道或包身份不做同包判断。有限带宽漏捕不能否定发射，
密文 CRC 不能证明 MIC、PCM 或正式回调。仪器不可用时单列未执行，不阻塞双端取证。

### 2026-12-13 接线更新及双接收准备

用户确认 E310 RX1 现接天线。RX2 保持接 DBDC3000500600C 的 Cu，23121309
RF → Input，Output → 天线。本条更新前述只用 RX2 的后续测量安排。历史数据仍按
当时实际启用的单路处理。RX1 可能同时看到方格、309 和其他信号；RX2 优先用于
309 自发参考。不能用通道号、强弱或时间邻近单独判方向。两路同一采样序位也不
校准发射端时钟、模拟通路群延迟或数字播放时间。

历史 OEM 证据在 `artifacts/ws63-audio/rf-repaired-readiness-20261121-r1/round-01/receiver/ssh.jsonl`
的第 37 条 iio_info，SHA-256（整个 JSONL）
`c2dd819e00a118746d7ed7775bd9fd90319a8ad0b60f9a9c1efe039d2bcb696a`。
两 PHY 输入 B_BALANCED，输入 0 为 slow_attack、瞬时 71 dB，输入 1 为 manual 0 dB。
cf-ad9361-lpc 的 voltage0…3 扫描序位 0…3，均为 le:S12/16>>0，length_align_bytes=8。
这只证明旧启动的配置，未验证新接线的 I/Q 物理映射、增益或同步采集能力。

本次只读连接已登记的 192.168.5.210，主机 br0 UP，邻居状态 FAILED，
SSH 在建立连接前退出 255，见 `artifacts/ws63-audio/hi3372-dual-iq-preflight-20261213/inventory.stderr`。
未改动镜像、接收机、两板或接线。恢复管理连接和确认唯一所有者后重新核实当前启动、
外部 RF、四条扫描分量、两路端口与增益。先保留原始交织样本及明确的布局，按同一
IIO 缓冲拆路。下次独立窗口优先覆盖 START 之前至两端首次带载；无可靠 IQ 条件时
双端排障照常，RF 单列未执行。原 6e9e67844 媒体窗口保持 FAIL，不重跑。

### 双路软件就绪检查，2026-12-13

基于 40c777b1。历史 RX1 分量先例在只读参考工程 sparklink-hw 的
`build/antsdr_e310/tx-rf-compare-20261108/rf-v3-lan/e310_iio_rf_baseline.executed.py`
第 44～45、188 行，voltage0/1 对应 I、Q。既有 RX2 采集器使用 voltage2/3。
仍须用当次 OEM 的 iio_info 核对板型、两路端口、增益、四路索引和实际 ADC 速率。
原厂输出可单独降采样至 2 MS/s，仅核对 PHY 速率不足。

接收候选见 tools/ws63_audio/passive_rx2.py 和 configs/hi3372-dual-iq.json。
一次共享扫描，4×16 位存储字，33554432 个扫描位置，标称 2.097152 s。
此处选择的长度用于兼顾旧 tmpfs 容量和空帧到首个带载的过渡，未实测可持续吞吐，
也无法覆盖整个 3 s 标称媒体窗口。提前准备，采完再下载。当前物理方向须用真实信道、
同步字、同代次事件与帧身份另证。保持 2 MHz GFSK 媒体参数与控制角色不变。

只读检查和软件输出在 `artifacts/ws63-audio/hi3372-dual-iq-preflight-20261213/`。
重新核对管理连接仍返回 255，见 read-dual.stderr。未执行实机采集。历史实际
iio_info 重放见 historical-readback.json。主机单路、双路与耦合器边界测试
34/34，见 scope.log。最初模拟设备的接收时间字段遮蔽 80 MHz 参考时钟夹具，
已分开字段，保留 combined-initial.log。full-offline-replay.json 使用
`rf-repaired-readiness-20261121-r1/round-01/receiver/prearm-00…07.iq16`，
核对各自历史哈希，再将偶数段和奇数段按扫描位置交织成 256 MiB，拆分后两路哈希
分别与原有 4 段顺序拼接的哈希一致。八段均来自旧 RX2 且不同时，不能证明实机
同时采集、两路物理映射、时钟误差、无丢样或本轮媒体。原窗口不重跑。

在 dbcf3d5d6 之后，本地读取命令增加接收机 uptime 和活动使能核对。单一读取进程
写出首批字节时，从同一 SSH 命令读 buffer/enable 和四个扫描使能。最多 50 次
间隔 20 ms 的文件非空检查，超出仍等待原读取进程自然返回，不重启采集。缺少活动
使能、命令退出异常、时间倒退、时长明显不足或有告警时保留失败和原文件。命令
包围时刻、首次观察到输出的时刻与 ADC 启动时刻分别处理。未验证目标 BusyBox 的
小数 sleep 和满速传输。主机模拟文件系统和读取进程成功、失败均验证 wait/退出码。
本次相关测试共 36/36，见 uptime-checked.log。实板与实机 IQ 均无新增轮次。

### 重新上电后的 E310 双通道预检，2026-12-13

仅仪器预检，固定一次，无重试。接线延续 RX1 天线、RX2 接 23121309 定向耦合器
Cu。未控制两块板。使用 b7ed18930 的 passive_rx2.py 双路读取和
configs/hi3372-dual-iq.json。冻结记录、原始证据和执行副本在
`artifacts/ws63-audio/hi3372-dual-iq-powered-20261213/`，下文均相对此目录。
`preflight.json` 记录前提和判据。59 项 evidence.sha256 的 SHA-256 为
`30930ca7f89f9d6785e03769d7ffdbfeadbdf6e76228dcf00f3a866cf22c0b7b`。
断电期间的两次连接失败仍在前一目录，18 项原始校验均通过。

**管理连接已恢复。** 原 pin 检查失败见 inventory.stderr。用物理 Digilent
210279851331 的 if01 核对本次启动公钥，与 192.168.5.210 一致，单存
known_hosts-current，保留旧记录及严格检查。旧登录方式失败见 strict-inventory.log。
console-identity.uart.bin、current.boot 与采后串口对应同一次启动
`f3263f9b-f1ef-4a10-9380-fee1724fdb1a`，设备 db6454314f3a2e2e、MAC
00:0a:35:00:01:22，ant 内核 5.15.0-175882-ge14e351533f9-dirty，与历史
原厂环境一致。换钥本身不能判定换镜像，未验证启动介质、PL 和镜像哈希。没有重装系统。

**实机共享扫描通过，RX1 动态范围有风险。** 空闲检查见 host-owners.log 和
receiver-idle.uart.bin。iio-physical.uart.bin、standalone/iio-armed_dual.txt
与 standalone/receiver.json 记录 AD9361 双收双发、PHY device1、DDS device3、
cf-ad9361-lpc device4。两路均 B_BALANCED，调谐 2441 MHz，模拟带宽 10 MHz，
PHY 两路和 ADC 四路均 16 MS/s。RX1 slow_attack 配置后、读前、读后瞬时增益
69、63、69 dB，RX2 manual 0 dB。TX LO 采集时断电，DDS 幅度均为零。
按已核对的映射，扫描索引 0/1/2/3 为 RX1 I/Q、RX2 I/Q，均 le:S12/16>>0。
未引入已知射频源独立验证方向。

单进程读取 33,554,432 个共享扫描，每扫描 8 字节，采集中 buffer 和四个使能均为 1。
接收机 uptime 509.68 至 511.87 s，509.79 s 首见非空输出，110 ms 包含准备、
缓冲及轮询时间。主机调用 2.226753 s，每路样本标称 2.097152 s。首次看到文件
写入不能定位 ADC 启动时刻。采完再下载，原始 256 MiB 文件与远端 SHA-256 一致。
缺少硬件逐样序号或丢样计数，连续性仍未知。两路各 128 MiB，逐字节复核一致。
RX1 共 1,366,519 / 67,108,864 个 I/Q 存储字触及 −2048 或 2047（2.0363%），
每 65,536 扫描分块，189/512 块触顶，最重一块 16.26%，八个等长区间均出现。
RX2 范围 −16 至 15，触顶 0。不能据幅度或通道认定发射者。下次窗口先评估 RX1 增益，
保持接线，预置采集覆盖 START 前空帧到首次带载；采样范围和源时钟重叠需另证。
本轮无正式 PCM、未解码协议包，CRC 包和同包关联均为 0，未判 MIC 或交付。

**恢复已复核。** 见 postflight.log、physical-restored.uart.bin、physical-after.json。
两个 DMA 关闭、四个扫描使能清零、缓冲长度 4096，恢复 2400 MHz、30.72 MS/s、
18 MHz、双 slow_attack、FDD、TX LO 原状态及 DDS 零幅度。AGC 瞬时增益可变。
仅本轮远端临时 IQ 已下载核验后移除，控制连接退出。主机 test_passive_rx2、
test_coupler_rf 共 36/36 通过，见 host-tests.log。

以下仅离线重放。依赖 Python 3.11+ 和 NumPy，从仓库根目录执行，结果与
independent.json 比较。全程不接设备。

```sh
G=artifacts/ws63-audio/hi3372-dual-iq-powered-20261213
(cd "$G" && sha256sum --quiet -c evidence.sha256)
python3 - "$G" <<'PY' | diff - "$G/independent.json"
import hashlib, json, sys
from pathlib import Path
import numpy as np

base = Path(sys.argv[1])
p = base / "standalone"
meta = json.loads((p / "receiver.json").read_text())
assert meta["boot_id"] == json.loads((base / "preflight.json").read_text())["boot"]
assert meta["restored"] and meta["before"] == meta["after"]
c, = meta["captures"]
assert c["live_buffer_enabled"] and c["live_mask"] == [1]*4
assert c["capture_exit"] == c["download_exit"] == 0 and not c["capture_stderr"]
def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
row, = [r for r in map(json.loads, (p/"ssh.jsonl").read_text().splitlines())
        if r["command"] == "sha256sum " + c["remote_path"]]
raw = p/"transition.iq16"
assert row["status"] == 0 and row["stdout"].split()[0] == sha(raw) == c["summary"]["sha256"]
assert c["samples_requested"] == 33554432 and c["columns"] == [0,1,2,3]
x = np.memmap(raw, dtype="<i2", mode="r", shape=None).reshape(512,65536,4)
result = dict(raw_sha256=sha(raw), columns=c["columns"], scans=33554432,
              sample_loss="unknown", samples_per_block=65536, channels=[])
for k in range(2):
    path = p/f"transition.rx{k+1}.iq16"
    y = np.memmap(path, dtype="<i2", mode="r").reshape(512,65536,2)
    assert all(np.array_equal(s[:,2*k:2*k+2], t) for s,t in zip(x,y))
    assert -2048 <= y.min() and y.max() <= 2047
    counts = np.array([[(s == r).sum(axis=0) for r in (-2048,2047)] for s in y])
    blocks = counts.sum(axis=(1,2))
    spec = c["summary"]["channels"][k]
    assert spec["sha256"] == sha(path) and spec["clipped_words"] == blocks.sum()
    result["channels"].append(dict(file=path.name, sha256=spec["sha256"], exact=True,
        min=int(y.min()), max=int(y.max()), rails_neg_pos_iq=counts.sum(axis=0).tolist(),
        rail_words=int(blocks.sum()), rail_fraction=float(blocks.sum()/y.size),
        rail_blocks=int((blocks>0).sum()), max_block_fraction=float(blocks.max()/131072),
        rail_words_by_eighth=blocks.reshape(8,64).sum(axis=1).tolist()))
print(json.dumps(result, indent=2))
PY
```

### 2026-12-13 FAULT / PARKED 在线父连接触发

使用同一接收机配置和只读参考代码。原 powered 单次预检保留。新窗口先准备用
RX1 天线及 RX2 耦合口，设备占用或身份校验失败则不改仪器、不阻塞两板。
上线回执只用于调度。按历史连接至配置约 1.25 s、采集请求后前置检查约
0.54 s、首个非空记录另约 0.11 s，选择连接后 450 ms 请求一次 2.097152 s
有界采样。以上非时间校准，不保证覆盖首次发射。RX1 曾削顶，通道号不能识别
发射方。端点回放 rf_samples=0 表示其不接纳 IQ 作为交付判据，独立采样按
plan.json 的 passive_iq_auxiliary、passive-transition/ 实际状态和文件数报告。
详见 tools/ws63_audio/README.txt。44 项主机检查通过，仪器结果另列。

### RETIRE 实际窗口

2026-12-13 仅尝试一次。见 hi3372-retire-window-20261213/passive-transition/
的 ssh.jsonl、receiver.json、result.json 和上层 rf.log。读取 boot_id 的 SSH
命令在身份认证阶段退出 255，Permission denied (publickey,password)。
本次未确认启动身份，未改接收机，未取得 IQ，CRC 解码 0 包，唯一关联 0 包。
未取得采样覆盖或方向证据。此前 powered 预检与本次分开。
下一窗口需先在已核对的本次启动上恢复合法的采集账号公钥访问，保持严格主机身份
校验，复核双路实际配置和空闲状态。无需为本轮重采、重载系统或改线。

### 2026-12-13 TX_WIRE 窗口约束

`artifacts/ws63-audio/hi3372-tx-wire-preflight-20261213/` 的 owners.log 记录
J-Link 23121309、HSLink、Digilent 210279851331 和 E310 db6454314f3a2e2e。
`iio_info -u ip:192.168.5.210` 原文保留在 iio-info.log，layout.json 经
passive_rx2.dual_inventory 独立解析。AD9361、2R2T、B_BALANCED 两路，
扫描 0/1/2/3 均 le:S12/16>>0，初始 30.72 MS/s、18 MHz，两路 slow_attack，
瞬时 61/71 dB。IIO 读仅核设备和布局。尚未据此确认 DMA 独占、启动 ID 或采集。

唯一新增条件为 E310 双路被动测量。方格 HANDOFF 作 G，309 TX_PD 作 T，
复用 d98c88724 留存的退场和代码证据。新计划位于同级
`hi3372-tx-wire-window-20261213/plan.json`，SHA-256
1acf01be425bc0b50bff019c1b8e3d6c673d8b4398979e2ef08b9d97617b1950。
只读重核两板。单轮、无重试、标称 3 s 源、30 s 观察。原生事件及 AP0
观察保持不变。独立仪器窗口在父链在线回执后 450 ms 请求，最多迟 150 ms。
2441 MHz，10 MHz 模拟带宽，16 MS/s，每路 33554432 个复数样本，2.097152 s。
RX1 天线、RX2 定向耦合。只用本次同步字定位，控制信息和数据 CRC 在同步后判。
同一事件及方向必须另证。双路同一 ADC 可比较采样位置，板端时钟不直接相减。
入选链头、实际发射、方格接收窗口、正式交付和数字消费分别验收。
保留旧失败，不依靠缺包推断未发，不以调谐或采集成功判互通。

主机测试复现见 tools/ws63_audio/README.txt 的 TX_WIRE 与 hi3372_peer/README.md。
107 个相关检查、393 个互通工具检查分别通过，有重叠。未构建新固件。

### 2026-12-13 TX_WIRE 启动失败及修正

观察器 c7cd4295c，未重编或写入终端。原始包
`artifacts/ws63-audio/hi3372-tx-wire-window-20261213/` 的 140 项 SHA256SUMS
摘要 256c0f6ecd9eff32f3184e887d278d0521ae19797973724129074184271a76b9。
目录内运行 `sha256sum --quiet -c SHA256SUMS`。保留原始 FAIL，0 重试。

* `observed-3372/normal-restart.log` 第一次报错位于 observe_3372.tcl:80。
  Python 允许新窗口的模式 4，Tcl 只允许旧 TX_PD 目录。Tcl 在 init 之前退出，
  未启动方格 PMU，未执行本轮成员采样。309 AP1 全应用区比对通过，
  `observe/result.json` 的 start_seen 只指广播请求。309 实际启动一次，
  `observe/23121309.uart.bin` 中父连接超时，auth_events=0，无 CONNECTION。
  本次没有音频 START，源 0 s，未检验发射、回调、消费及双端退场。
* `passive-transition/receiver.json` 实读 B_BALANCED 两路，RX1 slow_attack
  71 dB，RX2 manual 0 dB，ADC 0/1/2/3 对应 RX1 I/Q、RX2 I/Q，
  le:S12/16>>0，每扫描 8 B，16 MS/s。控制配置成功，无父连接触发。
  captures 为空，IQ 0、CRC 解码和唯一关联均 0。restored=true，before 与
  after 完全相同。未用该结果推断空口静默或样本完整性。
* 用户明确以实际采集计，单独冻结一次修正窗口
  `hi3372-tx-wire-gated-window-20261213`。固件、角色、参数、采样和验收不变。
  先离线运行实际 Tcl 至 init 前，再进行仪器就绪、G 观察器就绪、T 广播、
  G 正常启动。G 等待真实广播才会启动，不能把 G 启动完成设为 T 广播前提。
  修正窗口不复用原目录。此前 TX_PD 的零回调及异常清退仍未关闭。

离线复现输入与结果见 `hi3372-tx-wire-gate-20261213/`。109 项相关检查和
395 项互通工具检查通过，两组重叠。主机测试不驱动设备。

### 2026-12-13 一次正常 IOB 双路接收及 FT1/A3 实测

**结果**　已完成唯一一次 ADC 采集。有效的带载 RF 有证，端到端 PCM 失败。
目录 `artifacts/ws63-audio/hi3372-tx-wire-gated-window-20261213/`，
288 项 SHA256SUMS 摘要 ef3dc998dda3794b88f964599d56eaf27899d01c98c53d94131272e4a6ac8faf。
观察器 e4fe5261c，plan 64e43a4d685cdceede0c27f377b1f72b5629dd193bfa8f1e04aff2129541d2bf，
window.sha256 摘要 84d100d6d89449230e5a9b1e42903df9b7486a0c2c69012e2a78a21a8479221f。
沿用方格签名 HANDOFF G 5e19da96…381b、签名 bmic 79ff4ed4…ad36、
309 T b18ffba4e。镜像、工具和完整哈希见 read-inputs.sha256、gate.json、
plan.json、decoder.sha256。两板不重刷。309 的 [0x230000,0x3c4000)
逐字节一致，摘要 afeef8b3400475e0e28b3bc5652db5ca2abd273594a5034bcc7c52f4dfe1712a。
方格 36 项仍与故障退场记录一致，另核对两核代码见证。首轮启动拒绝另包保留。

**仪器直接证据**　运行前实际执行 preflight-bound.sh 绑定新计划，
preflight.sh 是原输入留样。一次 OEM 管理会话、一次读数，未改访问配置。
RX1 天线、RX2 接 309 Cu，均 B_BALANCED，2441 MHz、10 MHz、16 MS/s。
以在线 CONNECTED 为起点，主机记录 450.507 ms 后提出请求，另经 533.881 ms
发起读取。接收机本地命令耗时 2.18 s，首次见输出约 80 ms。两个时钟域没有
对时。33,554,432 扫描，标称 2.097152 s。不能把命令耗时当作样本覆盖。
原始联合文件 268435456 B，远端、本地及独立复算 SHA-256 均为
765b5263022b9c1489f89182bf5e9a6415bd14d0947aa56c0395128b93ce52eb。
两路各 134217728 B，逐扫描还原一致。RX1 有 2404255 个分量到达码轨
（3.583%），RX2 为零，范围 −51 至 52。完整传输有证，丢样未知。
恢复后可变配置与初始读数相同，原始接收器 result.json 不做 PHY 判决。

**空口解码**　依据本机 T/XS 10002 V2.2.0 §6.3.2、§6.4.1.4、
§6.10.1、§6.10.3、§6.10.4 及表 45。已绑定父代次 1、G 组 8、槽 0、
标签 0、成员 0x00a2、T handle 1、epoch 1、instant 49960。PID 0x599fd9
得到同步字 0x60b25afa，与两次 AP0 和 T 一致。FT1 2 MHz GFSK、A3 无 LQI，
不属于此前 FT2 的 MCS 实验。每路全窗检索 2436 至 2446 MHz 的偶数中心，
两端为通带边缘。先用 20 符号前导和 32 位同步字决定采样相位，再检查 40 位
A3、连续加扰和 CRC。未使用预期 PCM 或明文定位，未读密钥。CRC12 唯一的
记录 15 条，1 条长度零，14 条非空。10 条非空 CRC24 通过，合并同扫描的
两路同包后为 9 包。其余 4 条控制头有效而数据 CRC 未通过，保留为观察错误。
空包不据后续样本判数据 CRC。9 包均采用 309 实装的 0x0041e4 校验成功，
均未通过 B0 初值 0x9d3c67。不能据此定位 CRC 生成电路。
所有非空头的 A3 长度 324，收发序号均 0。协商上限 327 另计。长度符合
320 B 加 4 B 的候选，未解密、未证 MIC、重复载荷或软件头的准确位置。

**条件关联**　比较 T 本次记录的 135 个事件，以实读子图、候选 G 图、双向
槽位、事件加扰种子、频点和 ADC 内相对扫描差穷举。125 µs 为判别网格，
不代表物理误差上界。仅使用 9 个 CRC 有效包时，四个模型中唯一解为
hold_and。改用 25、250、500 µs 或所有控制头复核均一致。该解假定单个
OPEN、两端每事件各一次机会、采样时基无跳变，未穷尽其他调度或信道图模型。

| 条件事件 | 方向 | RF MHz | T 模型 MHz | T 本事件原始掩码签名 |
|---|---|---|---|---|
| 21、38 | G | 2446 | 2446 | 0x8010 |
| 59 | T | 2444 | 2444 | 0x8008 |
| 64、110 | G | 2446 | 2448 | 0x8001 |
| 72、80、113 | G | 2442 | 2444 | 0x8001 |
| 117 | G | 2444 | 2446 | 0x8001 |

事件 59 的 T 分类来自整窗配准，RX1 与 RX2 第 17625291 次扫描同步，密文摘要
相同。两路均通过数据 CRC，RX2 无削顶。同事件 G 侧控制头在扫描 17599398，
两头加扰种子均 88，G 数据 CRC 不通过。相差 25893 扫描即 1618.3125 µs，
较 13×125 µs 早 6.6875 µs。T 帧按 2708 符号占 1354 µs，距名义 26 tick
末端余 277.6875 µs。采样间隔 62.5 ns，不能涵盖前端群延迟、时基误差和
定时提取偏差。8 个 G 数据 CRC 有效的点拟合 9999.94164 µs 每事件，
最大残差 0.0364 µs，仅说明所选点的内部一致性。方格两次 AP0 读取在
20→21、24→25，未测到事件 59 接收使能边沿。实际开窗是否覆盖仍缺证。
首四个 TXPD 属于事件 14–17，没有事件 59 描述符快照，唯一 PD 关联 0，
RF→正式 PCM 关联 0。有限带宽的未见包不能判未发。

**复核**　`ft1-review.json` 为全窗结果，`headers-independent.json` 使用
预先固定的 ft1_reference.py 长除法，在相同采样点独立校验加扰和 CRC，
不重复判定同步。原始控制证据和退出码由 audit.py 校验。143 项相关主机测试
通过。首次合成时序用例把 1625 µs 误写为 25920 扫描，已纠正为 26000，
失败记录保存在 ft1-tests.log。实测原始时差和判据未改。

```sh
# 原始脚本校验冻结工具的 SHA。当前分支加入新策略后，用原提交离线回放。
# 唯一的工作区工具引用先逐字节核对，以保留原安装绝对路径检查。
set -euo pipefail
t=artifacts/ws63-audio/hi3372-tx-wire-gated-window-20261213
tmp=$(mktemp -d /tmp/ws63-ft1-replay.XXXXXXXX)
session=tools/ws63_audio/hardware_session.py
git show "f821c281d:$session" | cmp - "$session"
git archive f821c281d tools/ws63_audio tools/iso_probe | tar -C "$tmp" --exclude="$session" -xf -
ln -s "$PWD/$session" "$tmp/$session"
ln -s "$PWD/artifacts" "$tmp/artifacts"
(cd "$tmp" && bash "$t/replay.sh")
```

该命令离线执行，不连接仪器或两板。硬件采集和控制器协议验收分别记录。

### 2026-12-13 对同一采集的带边复核

**范围**　只有一次双路采集。原始的 6 频点、9 条去重非空数据 CRC 有效
记录及其 FAIL 不变。下述 2 个数字频点由首四次装载的覆盖缺口提出，属于
事后隔离分析，单列 8 条有数据且通过 CRC 的观察。没有再次连接任何仪器。
源仍为 e4fe5261c 观察器记录的原 TX_PD 固件，未运行 4ab3f60cf 的候选。

`artifacts/ws63-audio/hi3372-b2-map-candidate-20261213/edge/` 中保存
review-plan.txt、首次 summary.json、alias-check.txt、alias.json、
check-headers.py 与 independent.json。主扫描的判定未放宽。相同 16 MS/s
采样率、双路 I/Q、同步字、相关阈值、加扰枚举、两个 CRC 初值。混叠检验
把所有中心按 16 MHz 取模，保留直接使用数字中心的结果。没有按哪个包更符合
预期来选择比对方式。加扰、方向槽、跳频模型和同 ADC 相对扫描必须同时匹配。
数字中心超出 10 MHz 模拟标称通带，不能据此单独反推天线的绝对频率。

| 带边证据 | 数字中心 MHz | 条件事件 | 本次 T 观察 |
|---|---:|---|---|
| 两个零长度有效控制头 | 2434 | 9，G 和 T；模型中心 2450 | 合格零长度 |
| 一个 324 B 有效控制头，数据 CRC 未过 | 2434 | 45，G；模型中心 2450 | 0x8010，原始长度 324 |
| 4 个 G 带载，CRC24 通过 | 2448 | 14、27、46、57 | 0x8010，原始长度 324 |
| 4 个 G 带载，CRC24 通过 | 2448 | 67、82、114、129 | 0x8001，原始长度 0，T 模型中心 2450 |

11 个额外控制头均来自 RX1。8 个数据 CRC 均使用父安装值 0x0041e4 通过，
均未通过 B0 初值。额外控制头的 tx、rx 字段均为 0。不得据此认定重传、
ACK 或应用序号。独立参考程序按已定相位验算两批共 26 个 ADC 视图的
CRC、加扰和非空载荷摘要，保留相同样本中两路 CRC 都通过的事件 59。

**模型边界**　合并的有效数据在 25、125、250、500 µs 四档下，按数字
中心直接匹配以及全体取模均只有 hold_and。合并 25 个去重控制观察直接
匹配无解，取模后才与原数据的关联一致。事件 9 的 G/T 控制头分别在
9599444、9625348 扫描，差 25904，即 1619 µs。与事件 59 的 1618.3125 µs
相差 0.6875 µs。G/T 的两个频偏估计分别为 +17.93/−35.80 kHz 和
+20.90/−34.86 kHz，仅作事后交叉核对。16 个有效 G 点线性拟合每事件
9999.941788 µs，最大残差 0.04133 µs。实际模拟群延迟、采样空洞、两机
时基误差及 G 接收使能未定，不能用该残差作单向延迟误差上界。

**首四笔的缺证范围**　按 309 实读子图和候选跳频，装载时刻 14、15、16、
17 分别预测 2448、2460、2452、2416 MHz。对应归还事件 15、16、16、18
分别预测 2460、2452、2452、2442 MHz。事件 14 唯一带边记录落在 G 的
时隙，不能关联成本端 TXPD。事件 18 虽在主搜索范围，未得到对应 T 数据。
板端首四笔到空口的唯一匹配仍为 0。每个事件有 1 次 T 机会的调度假设
不证明实际发射次数。也不能用 RX2 未检出带边数据判定 309 没有发射。

```sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
t=artifacts/ws63-audio/hi3372-tx-wire-gated-window-20261213
e=artifacts/ws63-audio/hi3372-b2-map-candidate-20261213/edge
ref=/home/sanchuanhehe/Documents/opensparklink/sparklink-hw
sha256sum --quiet -c "$e/binding.sha256"
sha256sum --quiet -c "$e/alias-inputs.sha256"
python3 -B tools/ws63_audio/coupler_ft1.py "$t" | cmp - "$t/ft1-review.json"
python3 -B tools/ws63_audio/coupler_ft1.py "$t" --edge-review | cmp - "$e/alias.json"
python3 -B "$e/check-headers.py" "$ref" "$t" "$e/alias.json" | cmp - "$e/independent.json"
```

12 项 FT1 主机用例通过。已复现原输出、带边输出与独立复算。未改变原
空口主判据、原生接收状态门、应用交付统计或固件。

### 同次 TX_WIRE 的 RX2 包络复核

**目的**　核对事件 59 的 ADC 活动时长，分开检查前四个描述符附近是否有
落在预留内的相当幅度。先探索过 100 µs 分块，再用 50 µs 分块复算。
这是回顾分析，沿用原方向条件解和原包数。没有重新采集或更改判决。

**时间轴**　仅用主结果中 8 个通过数据 CRC 的 G 点拟合扫描坐标，T 点不
参与回归。起点 8159453.279，周期 159999.0663 扫描。将 135 个条件事件
各划为 200 个 50 µs 小段，按分数周期取整公共边界。每段分别去掉 I、Q
均值，取两分量方差和的平方根，单位是 ADC 计数。复算从联合文件第 3、4
列独立读取，以浮点方差核对整数累加。共 27000 段，无重叠或漏分区。
这只描述已保存的数组，不能证明采样链没有丢样。

| 条件观察 | 结果 | 可判范围 |
|---|---|---|
| 每事件前 3250 µs | 6、10、20 三个数值门槛均仅事件 59 第 32～59 段超出 | 包含相对 1600～3000 µs，不能用幅度认包 |
| 事件 59 的 T 包 | RX2 峰值 40.030，无触轨。原解码起点 17625291，时长 1354 µs | 两路同包见前节，方向仍依赖原有配准 |
| 其余 134 个事件 | 预留内最大 4.346 以下，事件 14～18 各不超过 4.052 | 大部分机会在测量带外，不证明没有发射 |
| 预留之外 | 大于 6 的分段涉及 20 个事件，均在 5200～5450 µs，含 15、16、17 | 不归给首四个 TXPD，也不按相位判父连接 |

对已解出的事件 59，另以 1 µs 为单位检查未去直流的复功率。前后各取
32 µs，在远端各 16 µs 求基底中位数，包内去掉两端各 32 µs 求中位数。
两者为 11.53125 和 1588.71875 计数平方。以该差值的 25%、50%、75%
检查连续超出区间，相对解码起点分别为 [−2,1355)、[−1,1355)、[−1,1355) µs。
滤波、启动斜坡和判定方法都会影响边沿。该结果支持 ADC 上的持续带载，
不能转成 G 实际接收使能、校准传播时延、特定 TXPD 或对端交付。

**反例**　309 接收掩码 0x8008 的 4 个事件为 16、33、34、59，预测中心
2452、2414、2410、2444 MHz，仅最后一个在原搜索范围。309 本轮 TXPD
+10 bit7 未置位的退休也有 4 笔，但 LIVE_MAP、MAP_INGRESS、MEMBER_RX
三轮分别是 5 与 4。TX_PD 和 TX_WIRE 的 4 与 4 不能给出一一对应或因果。
原始 UART 摘要和逐轮核对在 envelope/independent.json。原厂错误门不变。

在仓库根离线检查，保留初次遗漏历史 PHY 模型路径的 suite.log。加上
extra-model.sha256 对应的旧模型后 67 项通过，含 15 项 FT1。主解码与带边
输出逐字节复现。无需登录设备。

```sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1
t=artifacts/ws63-audio/hi3372-tx-wire-gated-window-20261213
e=artifacts/ws63-audio/hi3372-b2-map-candidate-20261213/envelope
sha256sum --quiet -c "$e/inputs.sha256"
python3 -B tools/ws63_audio/coupler_ft1.py "$t" --rx2-envelope | cmp - "$e/result.json"
python3 -B "$e/check.py" | cmp - "$e/independent.json"
m=artifacts/ws63-audio/coupler-iob-rf-20261121-r1/offline-sync/model
sha256sum --quiet -c "$e/extra-model.sha256"
PYTHONPATH="${m}:tools/ws63_audio:tools/ws63_audio/hi3372_peer" python3 -B -m unittest \
  test_coupler_ft1 test_coupler_phy_review test_coupler_rf test_passive_rx2 test_passive_transition
```

### 2026-12-13 同次采样的两个方向及接收时刻边界

**范围**。仅复用已结束的 TX_WIRE。原定一次双路采集已用完。RX_LEAD
与 B2_MAP 没有同时采样，不能借用此处的条件事件。也没有用结果反推时隙
或改变固件。主结果 9 个去重非空 CRC24 包、带边补充 8 个保持原判。

**现场记录与条件关联**。同一 ADC 上，按已绑定的首图模型、加扰初值、
事件及方向槽，两个方向均有控制头的只有以下两组。保留带边频率混叠及
绝对时基未知的限制。表内间隔从 G 的前导起点到 T 的前导起点。

| 条件事件 | 两个控制头 | 两方向相差的扫描数 | 间隔 | 相对 13 tick | G 实际 RX 使能 |
|---|---|---:|---:|---:|---|
| 9 | 带边，两头均空，数字中心 2434 MHz | 25904 | 1619 µs | −6 µs | 未观测 |
| 59 | 主频点 2444 MHz，均声明 324 B | 25893 | 1618.3125 µs | −6.6875 µs | 未观测 |

两组仅相差 11 个扫描即 0.6875 µs。事件 59 的 T 在扫描 17625291 同时见于
RX1、RX2，相同 324 B 摘要，两个方向的控制头均使用加扰初值 88。
T 包两路均通过 CRC24，RX2 包络支持约 1354 µs 的有载活动。按 ADC 标尺
结束于 G 起点后 2972.3125 µs，距名义 26 tick 末端余 277.6875 µs。
据此支持 **309 在该条件事件有带载发射**。未见整槽错位。若接收机需要完整
前导，则实际使能必须覆盖起点，不能仅凭包尾在预约内判通过。0.0625 µs 是
采样间隔，未校准群延迟、采样空洞或时钟偏差。两板无可用绝对误差界。

G 实板两次 AP0 夹读在 20→21 和 24→25。成员 +136 均为 50772，
相对 B2 instant 49960 为 10 周期加 12 tick。按 bmic 79ff4ed4…
0x3d14e、0x3d158、0x3d1e8 的 0x4000−1217+1216=0x3fff，
0x3d1ec～0x3d202 从合格 RX 描述符 +18/+20 合成 30 位记录。
它没有保留事件 59 使能边沿，不能将 12 与 13 相差 1 tick 解释成错窗。
两次非空合格数均为 0，只能说明这两个样本。本轮四个 TXPD 记录在
14～17，无法唯一指定事件 59 的描述符。TXPD 唯一关联、正式 PCM 关联均为 0。

**离线判决敏感性**。原始记录有 15 个主扫描视图、11 个带边视图。
按 T/XS 10002 V2.2.0 §6.2.1.1 的 GFSK、2 MHz 和 0.5 µs 符号，
复用原 49 抽头滤波器和每符号 8 次采样。事后补充分析事先写入 intent.txt。
在固定起点用首 52 个已知符号中的第 4～47 个（零起算）拟合前一、当前、
后一符号及常量对相位增量的贡献。最小平方误差路径只依赖观测与已知前缀，
不给 CRC、应用内容或角色投票。随后单独核对 A3、连续加扰和 CRC24。
逆序动态规划对四列联合 IQ 复算，用独立长除法核实 26 个视图，全部一致。
两个方法仍共享原采样及已有同步点。

| G 条件事件 | 两个判决从 A3 开始计的分歧位数 | 首处分歧距包首 | 主结果／补充 CRC24 | 309 原生掩码及长度 |
|---|---:|---:|---|---|
| 20 | 4 | 1278.5 µs | 未过／过 | 0x8010，324 |
| 45 | 25 | 721.5 µs | 未过／未过 | 0x8010，324 |
| 59 | 77 | 726 µs | 未过／未过 | 0x8008，324 |
| 60 | 13 | 1114 µs | 未过／未过 | 0x8001，0 |
| 100 | 90 | 255.5 µs | 未过／未过 | 0x8001，0 |

其余 21 个视图无分歧，含原有效的 18 个非空视图和 3 个空控制头。
原两路同扫描只算一包。事件 20 的分歧为 2505、2506、2520、2639，
补充法仅按实装 CRC 初值通过，未计入主结果。全部 26 个视图的 A3 位判决
相同。这里的分歧位不代表实际空口错位数。

事件 59 的 G 视图从 [600,700) 到 [800,900) µs，滤波后幅度均方根从
2331.37 降至 735.48 ADC 计数，每 1600 个相位步进中绝对等效频偏超过
1.5 MHz 的从 0 增至 175。该门槛仅作描述。分歧早于 T 起点。G 视图原始
触轨 14795 个分量，T 在 RX1 触轨 19771 个仍通过，T 在 RX2 无触轨。
不足以断定 G 截短、同频干扰、T 实际接收时的 CRC 或 MIC 失败，亦不能
把 0x8008、0x8010 直接命名为对应硬件原因。

**复现**。工具基于 3442e0983，证据目录清单 15 项，SHA-256 为
ede10e2237260cd0efc21a1c00c356c4c8e078363eb7843e0efe4c696c91af2a。
17 项 FT1 测试、70 项采样和无线配套测试（含这 17 项）通过。主扫描、
带边、RX2 包络和本轮离线结果均可逐字节复现。保留首次 zsh 模块路径
展开错误的 replay.log，路径加花括号后见 replay-braced.log。

```sh
set -euo pipefail
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer OPENBLAS_NUM_THREADS=1
a=artifacts/ws63-audio
t=$a/hi3372-tx-wire-gated-window-20261213
e=$a/hi3372-b2-map-candidate-20261213/edge/alias.json
r=$a/hi3372-ft1-edges-20261213
ref=/home/sanchuanhehe/Documents/opensparklink/sparklink-hw
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/binding.sha256" "$r/tools.sha256"
python3 -B tools/ws63_audio/coupler_ft1.py "$t" --slot-review "$e" | cmp - "$r/slots.json"
python3 -B "$r/check-slots.py" "$ref" "$t" "$e" "$r/slots.json" | cmp - "$r/independent.json"
```

### 2026-12-13　TX_WIRE 装载计数区间和同频观测

**可确认的发送准备**　唯一一次双通道记录，原主结果 9 包不变。回读时的
309 为 TX_PD 版本（非后来的 B2_MAP），取本轮 readback309/application.bin
与签名及填充重比 [0x230000,0x3c4000)，SHA-256 afeef8b3…，ELF 46562e9f…。
以下地址和源码来自同一构建的 source/platform/ws63_native_tx.c。

1. 提交时初始化整个结果对象。0x28de88 或 0x28e018 调 0x28e066 清
   slot+40 起 208 B，包括 +244。0x28ece4 在累计装载达到 5 时跳过，
   只有之前的装载能在 0x28ed44 置 armed。TX_STARTUP 是按回收顺序存储。
   这四条都有 armed，票号互异，装载时刻递增，计数与本地事件均为 14～17。
   不能把一般的回收顺序当作装载顺序。
2. counter_window 的内联路径 0x28eae2～0x28eb54 检查基准关系和倒退，
   同一基准只允许尚有配额的机会，切换至新基准才增加 groups。
   0x28ec5a～7e 消耗配额、增加 programmed，再交原生编程。0x28ed48～6c
   复核顺序号及读回的计数，差异会增加 faults。
3. UART 的 TX_COUNTER_SCOPE 中每组一笔，groups=98，配额等待、计数故障
   均为零，最后一组 wire_base=111，descriptor_base=112。98 笔装载、退休、
   回收，两个 credit 归还，未取消、未过期。首尾闭区间 111−14+1=98，
   故软件装载基准连续覆盖 14～111。最长驻留样本恰好来自事件 111，
   是末端的另一处见证。此推断不依赖每个时隙都实际辐射。

**条件位置**　沿用 hold_and 和本轮单事件、单新包假设，将基准映射到
同号事件。98 个位置中主扫描 14，额外带边 7，范围外 77。没有逐个事件的
发送基准双读，不能把第 46 个装载位置（基准 59）当作已取得同包 TXPD、
应用 ticket 或 SDU 身份。主扫描内 14 个的 T 本地接收签名中，10 个
0x8001、3 个 0x8010、1 个 0x8008。接收签名不能当作本地发射结果。

**同频实录**　用原 8 个 G 数据 CRC 有效点拟合 ADC 时间轴，T 包不参与。
同一预测 T 中心 2444 MHz 的 5 个位置如下。每段交流均方根为去掉两列
直流分量后方差和的平方根，单位为 ADC 计数。名义切换点 1625 µs 位于
第 32 段内部，故该段另列。后列取随后 32 个 50 µs 区间的最大值。
所测为 RX2 宽带，未把能量用作方向、信道或有效包判据。

| 条件事件 | 预测 G MHz | T 接收签名 | [1600,1650) µs | [1650,3250) µs 峰值 | 主扫描 T 数据 CRC |
|---:|---:|---|---:|---:|---|
| 22 | 2444 | 0x8001 | 3.666 | 4.044 | 未解出 |
| 59 | 2444 | 0x8008 | 32.715 | 40.030 | 双路同包通过 |
| 72 | 2442 | 0x8001 | 3.824 | 4.026 | 未解出 |
| 80 | 2442 | 0x8001 | 3.571 | 4.172 | 未解出 |
| 88 | 2428 | 0x8001 | 3.477 | 4.111 | 未解出 |

这四次没有和事件 59 相当的 RX2 活动。其余同频位置均为 0x8001，
没有同频 0x8010 样本来单独判别 bit4 和应答行为。不能推断硬件取消发送、
对端接收机失能或实际漏发次数。首四次 TXPD 到空口、空口到 PCM 的唯一
关联仍为 0。事件 59 的相对时刻沿用上节，缺 G 真实接收门和校准误差界。

**只读复现**　工具基于 2bb821576。证据在 hi3372-tx-counter-coverage-20261213，
清单 12 项，SHA-256 为 bc3c025fcb7623b33bd72ca0044e6b62feb963e634e25a08aae507913fc5f48f。
直接读原始联合文件第三、四列，用浮点方差独立复算 3234 段。与整数累加的
98 对结果最大绝对差小于 2e-14。主、带边、包络、时隙复核输出均逐字节不变。
422 项互通工具、75 项配套（含 20 项 FT1）及 Tcl 回放通过，没有新实板或 RF。

```sh
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
a=artifacts/ws63-audio
t=$a/hi3372-tx-wire-gated-window-20261213
b=$a/build-fangge-media-309-tx-pd-20261213
r=$a/hi3372-tx-counter-coverage-20261213
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/inputs.sha256"
python3 -B tools/ws63_audio/coupler_ft1.py "$t" --tx-coverage "$b" | cmp - "$r/coverage.json"
python3 -B -m unittest test_coupler_ft1
```

### 2026-12-16　CDC1 同窗准备

RX1 接天线，RX2 接 309 定向耦合器 Cu 口。设备 db6454314f3a2e2e，
上电配置见 artifacts/ws63-audio/hi3372-ccm-dual-inventory-20261216。
两路 B_BALANCED、slow_attack，瞬时 71/63 dB，30.72 MS/s、18 MHz。
四列 RX1 I/Q、RX2 I/Q，le:S12/16>>0，共 8 B/扫描。仅为 IIO 清点，
未确认 DMA 空闲、实际布窗、连续性或空口结果。下轮正常方格 G／309 T 仅
同窗采集一次，参考单缓冲触发，核对严格设备身份、扫描使能、起止、溢出及恢复。
收发方不能由端口直接确定，有限带宽未捕获不得判未发送。发送、接收两侧的
独立 MIC 结果以及 0x8010 归类分列，见 hi3372-interop.md。

### 2026-12-16　随 CDC1 的一次双接收器，预先冻结

hi3372-ccm-dual-window-20261216/passive-inventory/inventory.json 为实机
只读回执。严格主机身份及 boot f3263f9b…，设备 db6454314f3a2e2e，空闲。
两端口 B_BALANCED、slow_attack，读到两路 71 dB，30.72 MS/s、18 MHz。
四路 le:S12/16>>0 顺序 RX1 I/Q，RX2 I/Q，与同一 ADC 缓冲绑定。
RX1 接天线，RX2 接 309 的定向耦合口。不能用通道号码判断发射方。

本轮同一窗口，两端启动前就绪。沿用有效在线连接回执后 450 ms 请求，
最多迟 150 ms，单次 33,554,432 个双通道扫描点，16 MS/s，2441 MHz，
模拟带宽 10 MHz，名义 2.097152 s，采完恢复后按文件检查。旧回放不代表
本轮已覆盖。固定有限频带，不能推断所有跳频、无丢样、未发射或跨设备时延。
ADC 数据 CRC 通过与有效标签分列。不得根据已知 PCM 猜同步、发射方向或密文。

### 2026-12-16　CDC1 实采、原判据及独立 AGC 复核

**实板，单次。** 部署提交 39cef0bccbb2b3304aaa323d3a2dd38e43d550f2。
所有相对目录均在 artifacts/ws63-audio/。原始目录
hi3372-ccm-dual-window-20261216，410 项 SHA256SUMS 摘要
`5e7d5fefa2bd414181a8e68bc6a7589e55a08abad8b993c0c04fde2c6c774990`。
passive-transition/ 下的 armed.json、trigger.json、receiver.json、result.json、
ssh.jsonl、transition.iq16 及两路分拆 IQ 对应该唯一窗口。未重试。
双端正常鉴权和 START 后的业务失败与采样脚本退出码 0 分开报告。

接收器先于两板观察器就绪。以在线父连接回执为基准，458.257242 ms 发出
采样请求，再过 530.499281 ms 启动采集命令。仪器侧命令历时约 2.17 s，
首次见输出约 80 ms。16 MS/s、带宽 10 MHz、2441 MHz、单缓冲双路
33,554,432 扫描点共 268,435,456 B，名义 2.097152 s。联合 IQ SHA-256
`9147f2daa6eb6972dd615ec6b0fc107ae614c0816f2512b8e611d54dd49c800d`
与设备端摘要相符。逐点分拆与两路原件相符。RX1 slow_attack，1,221,779 个
I/Q 分量触顶（1.8206%），15 个 CRC24 合格观察中 12 个含触顶分量。
RX2 手动 0 dB，峰值码 50，5 个 CRC24 合格观察，无触顶。ADC 连续性未知。
不可按通道号认定发送端，不能把命令时间当作首个采样点或推算跨端时延。

**原检查失败。** hi3372-ccm-dual-result-20261216/rf.err 为原快照不等，
rf-agc.err 为初次追加参数的本地 CLI 顺序错误。两次均未操作接收器。
采前与恢复后 RX2 在 slow_attack 下的瞬时读数为 65 和 69 dB。原采集端
passive_rx2.Receiver.restore 仅在手动模式写回并要求该值相等。未改动原始
文件或默认严格检查。独立诊断选项按实采配置及采前、恢复后设置逐一验证，
含自动模式、其他所有属性、扫描使能、缓冲长度、采集时实际模式、端口及手动值。
恢复设置通过，逐字快照相等依然失败。

**离线。** 仓库根目录下按 tools/ws63_audio/README.txt 的 CDC1 命令执行。
air.json SHA-256 为 `99348f545acade0aef1a562465bcc679f05dea493a9a4055cf11264b98683d0f`，
4 进程与 2 进程结果逐字节相同。radio-controls.log 为 41 项主机测试。
采用本轮安装同步字及 2 MHz FT1，2436 至 2446 MHz 每 2 MHz 一档。
37 个观察含 14 个空控制、1 个坏控制、2 个数据 CRC 未过及 20 个数据 CRC24
合格观察。按两路同一扫描点和相同码字合并 4 对后余 16 条，均为 A3 长度
324 B、发收 SN 均 0。16 条均匹配安装 CRC 初值 46063，不匹配 B0 的低
24 位 14755659。未用已知载荷选择解。共 15 种不透明数据摘要。
扫描点 13624177、13624178 对应不同 RX 通道且完整摘要相同，原始规则仍
保留两条。全体 16 条按 125 µs 工程门槛直接及考虑 16 MHz 折叠均无整窗解。
该结果不提供同包硬件身份、MIC 判定或应用交付证明。

### CDC1 补充验证　保留两个原始采样起点

**离线实测。** f710df8bd 的 air.json、原始 37 个观察、16 条记录和两类
整窗 0 解不变。复算检查 IQ 与元数据摘要。逐路在原起点复算前导、同步、
A3 控制和完整数据 CRC24，未根据 PCM、PD、接收成败或 CRC 分数选定相位。
唯一区间 13624177～13624178 采样点，中心 2442 MHz，RX2 先 RX1 一点。
均用本路已测频偏在两个原始起点交叉重解。两路四次从前导到 CRC 末位共
2708 个硬判符号逐位一致。两端都保留该区间。各自时相 20 次及交叉 2 次
均通过。按相同码字的两路观测分析，不声称唯一定向或独立发送次数。

**条件推导。** 给定一次 OPEN、ADC 相对间隔连续和本轮调度表，分别用区间
两端重做整窗配准，未改 125 µs 判别条件。两极均给 15 个相同条件位置，
直接与考虑折叠各一组 hold_and 解，残差 −6.8125～+3.375 µs。依次留出
一条，14/15 可预测。去掉末条后 follow_and 也可拟合，G115 可能为
2438 或 2440 MHz。保留时间顺序但不假定采样连续，考虑 16 MHz 折叠后
每项仍有 2～8 个候选。残差不能用作时钟校准误差上界。

四条候选 G 空控制至 T 带载起点间隔约 1618.3125～1618.9375 µs，
只说明本机采样点差。另有两条控制通过而数据 CRC 失败，25918190
在模型中可对应 G110，20024129 不可配准。12184188 控制 CRC 失败。
没有全部观察一致的结论。两端实际收发时钟、接收窗口、MIC、端点归属仍需独立证据。

**复算。** tools/ws63_audio/README.txt 的区间命令读取固定 air.json 及
原始 IQ，输出同目录 interval.json，SHA-256
`80b13bf1c7d4ba3649752abaf9ba5a7e6aca7ac6524f1a6571fa1ebb72a7793e`。
radio-interval.log 的 50 项主机测试包括原有 41 项及相位冲突、第三路
歧义、125 µs 边界和混叠反例。无新增通信或采集。

### 2026-12-16　CDC1 缺少 ADC 连续性证明时的方向歧义

承接 aa8003c82 的两相位复算和 aa913df46 的描述符旁证。原 16 条整窗
无解和 15 个条件位置均保留。这里只处理“观测之间可以丢扫描、不能插入扫描”
的模型。它不覆盖整包错认、重复扫描、帧内中断或调度规则本身不成立。
不使用板上 RX 状态、包正文、幅度、频偏或拟合出来的方向筛选候选。

令 d 为观测扫描起点减去模型扫描起点，单位为每秒 16 M 个扫描点。
同一信道图策略下枚举严格递增的槽位，每对 i&lt;j 都须满足
`d[j] − d[i] ≤ 2000`。实现用前缀最小值，避免只查相邻项积累偏差。
若额外要求补入空洞后每对绝对残差也在 125 µs 内，最少补入
`max(0, max(d) − min(d) − 2000)` 个扫描。下界来自最大落差，
把各前缀最低点依次抬至 max(d)−2000 即可达到。此处 125 µs 只是
继承的判别条件，未实测时钟误差上界，也没有证明设备实际丢样。

| 条件 | 可行解释 | 不确定项 |
|---|---|---|
| 只用 15 个数据位置 | 23 条策略路径，去重成 15 个槽位序列。组号及频点固定，8 个 G 和 1 个 T 方向固定 | 15、26、33、51、113、115 可双向 |
| 单加 RX2 的 3 条空控制 | 同上 | 同上 |
| 单加 RX1 的 11 条空控制 | 余 3 条 hold_and。前 4 个数据位置均为 T，独用 5 条单空头或其中首末 2 条也得到相同方向集合 | 113、115 仍允许 GG、GT、TT |

在第三行的附加绝对残差限制下，GG 允许零补入，GT、TT 至少要补
24123 个扫描（1507.6875 µs）。没有硬件给出的丢样上界，不能只取零补入。
两个起点、直接与 16 MHz 混叠分别复算一致。单独加控制有效但数据 CRC
无效的 20024129 后仍无解，25918190 可对应 G110，未用坏数据修正拟合。

**拟合后对照。** RX1 前导与同步区频偏独立于正文。上表第三行中，
稳定的 8 个 G 候选为 −13.93～−11.20 kHz，5 个 T 为 −68.17～−65.38 kHz。
113、115 分别为 −13.49、−13.05 kHz。它们与 G 候选范围相容。
前者未触顶，后者有 11836 个 I/Q 分量触顶。未校准单机频偏指纹，
不能据此消除方向歧义或建立 TXPD 与 RXPD 的唯一关联。

**复现。** 见 tools/ws63_audio/README.txt。hi3372-ccm-dual-result-20261216
目录的 gaps.json 摘要为
`a5f42d1f0436354bd0dd5ded55f9de9a55541cb6393ad912a36325e06868ef94`。
interval.json 原样逐字节重放。radio-gaps.log 保留首次未加载 nearlink_sdr
的失败。按前文核对 extra-model.sha256 并加入冻结模型，radio-gaps-model.log
共 113 项离线测试通过，含全数枚举短序列和空洞插入的独立对照。

### 2026-12-16　CDC1 带边补充及首次非空拒收

**取证边界。** 此处复用方格 G／309 T 唯一窗口和原始双接收器 IQ，
无再次烧写、监听或复位。原六个数字频点仍为 20 个数据 CRC24 合格视图、
16 条合并记录，整窗无解。原 AGC 快照失败与独立恢复检查继续分列。
补查现有 FT1 工具定义的两个带边频点，距 2441 MHz 为 ±7 MHz，
已在 10 MHz 标称模拟通带以外。沿用相同同步字、前导、判别和 CRC。
不由频点标签确定实际 RF 频率。先按 ADC 样本拟合，再查成员和描述符。

| 观察层 | 结果 |
|---|---|
| 额外数字频点 | 21 次观察中 7 个空控制、14 个 CRC24 合格视图，按严格同扫描规则合成 13 条数据记录 |
| 合看 8 个数字频点 | 58 个视图，21 个空控制、1 个坏控制、2 个数据 CRC 未过、34 个数据 CRC 通过。后者合成 29 条，仍无整窗匹配 |
| 同一代码字两种采样起点 | 对原一对相差 1 个扫描点的视图保留两种起点，得到 28 个条件位置。两起点下直接频率均无解。允许 16 MHz 折叠、假定连续时各有一个 hold_and 解。20、38、42、46、103 组的数字中心 2434，模型中心 2450 MHz |
| 独立预测 | 两个起点各做 28 次留一。拿掉整条数据的位置约束，用其余数据拟合后才按被留出扫描时刻查询未占用槽。全部预测与条件组号、角色和中心一致。未使用被留出的种子、频点、载荷、状态或头部选槽 |
| 允许丢扫描 | 仅用数据有 40 种时隙序列，15 个位置只支持 G、1 个只支持 T、12 个两向可行。加入 RX1 的 18 条空控制后余 4 种，15 G、10 T、3 个方向未定（113、115、116）。连续模型的 18 G、10 T 不能代替此结果 |
| 独立 PHY 核对 | 从交织 IQ 按固定起点和频偏，用双精度鉴频及冻结模型独立解白、长除法重算 CRC12、CRC24，复现全部 58 个观察含坏包。6 对双路视图的前 320 B 与末 4 B 分别一致。假设 MIC4 才能作这个分区解释，没有验算标签 |

**有判别力的对照。** 15 个固定 G 条件位置，T 同组接收均记录原长 324、
原状态 0x80d0，掩码 0x8010。53、60、101、103 的 RX1 区间没有分量触顶。
仅能说明 E310 在多处得到通过 PHY CRC 的数据，同时相应模型位置有 T 拒收。
接收机的信道条件不同。不能替代 T 对该包的 CRC、MIC 或独立同包验证。

* 新增扫描起点 16638254，在两种丢扫描判据下均指向 G52。RX1 有 251 个
  触顶分量。A3 发收 SN 均 0。若 MIC4，受保护区域 [16638990,16659470)，
  标签 [16659470,16659726)，随后 CRC24 至 16659918。方格 slot 5 的两读
  在事件 52、已受理 1 笔、SM4、基准 52，队头数 0。T 首次非空 RXPD
  地址偏移 12164、SM4、基准 52、状态 0x80d0。方向 1 和载荷计数 52 仍是
  条件推导。任务读点不能给出方格为该包实际选中的 TXPD。
* 新增扫描起点 10904185 由两路同时解得。仅加入空控制后才将该位置限定为
  T16。309 本地票 2、TXPD 7984、F=26352、同组退休。方格没有同包 RXPD。
* 另一个同组反例是 110。25918190 控制通过、数据 CRC 未过，仅按控制头
  可放入 G110，T 同组 RX 状态掩码 0x8008。25944090 的两个合格视图是
  T110 候选，T 同组持有票 95 和 96，不能用它们验证前一方向。20024129
  数据 CRC 失败且仍无配准，12184188 控制失败。不能把未知项排除后重算成功率。

**复核。** 父提交 2f45e96a9。目录 `artifacts/ws63-audio/hi3372-ccm-edges-20261216`，
清单 32 项，摘要 `61f014086541cf481d0611455fb92fe55659979b4dd9fe08b2e464f527689dc5`。
criteria.txt、inputs.sha256 为带边复核前的范围。保留 PID 字符串与整数比较
被拒的 format-mismatch.log。正式工具按同一六位十六进制身份检查父子代次、
标签、成员、instant 和封存。final-source.sha256 固定发布版源码。
audit.json、cross.json 和 report.log 是最终结果，旧 interval、gaps 与本次结果
均逐字节复现。工具测试 135 项通过，无新硬件结果。依赖见 tools/ws63_audio/README.txt。

```sh
e=artifacts/ws63-audio/hi3372-ccm-edges-20261216
(cd "$e" && sha256sum --quiet -c SHA256SUMS)
bash "$e/replay.sh"
```

### 2026-12-17　CDC1 同一整窗内的方向与票据

**实测输入。** 沿用 39cef0bcc 的唯一实板窗口、原始双路 IQ 和带边报告
`240db9cc1e5155b5f3d6e07228d39ce1df0c3900d8c5857749dff535dbd0a841`。
按同一仪器区间重放，原判据 20 个 CRC24 合格视图、16 个合并起点、
15 个条件位置。计入带边后 34 个视图、29 个起点、28 个条件位置。两者
包含同一批样本，不能相加。重跑原解码和独立参考比对与归档逐字节一致。

**附加模型。** 只用上述 28 个位置和 RX1 的 18 个空控制读点。保留
125 µs 工程条件、折叠敏感性、首末采样点两种解释和整窗同一信道图策略。
直接频率模型无解。允许 16 MHz 数字折叠时，两个采样端点各有 40 条仅数据
的 hold_and 路径。加入控制读点，最后三处的单点可选方向均为 G 或 T。
将这三处独立组合得出的 8 个排列中，GTG、TGG、TGT、TTG 均有一对
正残差达 25998 个扫描，超过 2000 的上限。其余四条如下，两个端点一致。

| 条件方向，按 113、115、116 组 | 双侧残差条件下最少补入扫描 | 假设 T 发送时缺少持有票据的组 |
|---|---:|---|
| GGG | 0 | 无 |
| GGT | 24125 | 116 |
| GTT | 24125 | 115、116 |
| TTT | 24125 | 115、116 |

**独立复算。** 以已封存的逐点候选为输入，枚举首、末端点各 8 种排列，
每种直接比较 46 个起点的全部 1035 对。三个尾部含 T 的可行解中，
扫描点 8958308 至 26878183 的残差下降 26125。额外要求补入后每一对
绝对残差不超过 2000 时，至少要补入 24125 个扫描，即 1507.8125 µs。
这是条件下界，未实测丢样量。早期 15 个位置与当前 28 个位置的下界
不可混用。对 GGG，下界为零也不能证明 ADC 连续。

**对照，不参与拟合。** 绑定同一 UART 和成员，复核 T 的 98 个装载至
退休闭区间。四条路径共同的 10 个 T 位置中，42、110 各有两笔在途。
TTT 的 113 对应票据 98，115、116 均无已登记票据。若按 G 解释，
113、115、116 各可查到 T 的 RXPD 55、56、57，状态 0x80d0、0x8090、
0x8090，均为 324 B。RXPD 是本地读点，不保证观察到相同空口包。
缺少在途票据也不证明硬件未发射。未给 ADC 丢样上界，未按本机结果
删去候选。没有独立同包的两侧验算。0x8010 仍只作原生错误签名。

**复现。** 工具基于 `95850c156`，入口见 `tools/ws63_audio/hi3372_peer/README.md`。
包含联合反例的方格离线测试 743 项、射频工具 90 项、被动采集工具 36 项
均通过。首个合成用例出现元组和列表的序列化差异，统一比较 JSON 后通过。
首次全量 RF 测试缺参考模型导入路径，按原版 3e321f443 重新配置通过。
旧 CLI 的原输出逐字节保留。无额外采集、板测或密钥输出。清单 23 项，
SHA-256 `c79509e7e5333c610b1012fc07b99a9f45d5c22971af53c5dd34d9a468bfc24a`。

```bash
r=artifacts/ws63-audio/hi3372-ccm-joint-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
jq '.transition.joint_routes' "$r/verified.json"
```

### 2026-12-17　按备选发送方向拆分同组的 309 观察

旧版带边报告的 `t_descriptor_class` 来自 309 同组的**接收**分类。
此前的 local_candidate 已按收发选择相应描述符。旧字段若跟随 T 发送
行展示，容易把反向接收误读为本次发送的结果。本次离线重放仍先解整窗
路径，再按各位置所有可行方向分栏。保留原始 IQ、UART 和原报告。

| 条件发送者 | 位置数 | 309 本地接收 | 解释 |
|---|---:|---|---|
| 仅 G | 15 | 15 次 0x8010/324 | 在模型下同向，缺实际发射 PD 绑定 |
| 仅 T | 10 | 9 次空接收、1 次 0x8008/324 | 全为反向观察 |
| G 或 T | 3 | 113、115、116 各一次 0x8010/324 | 只在 G 假设下同向，按位置只计一次 |

第 110 组，两路起点 25944090 数据 CRC 合格。309 的接收序号 52 是
本地观察槽序号，RXPD 偏移 12308、原始 0x80c8、长 324。这个状态与
T 发送候选分开。发送侧有票据 95、96，未读到实际选中的那一笔。
25918190 和 20024129 的数据 CRC 失败，均不在 28 个数据位置中。
第 16 组的票据 2 也没有方格对应的接收证据。未由同组或相邻时间配对。

**独立复算。** 直接解原始 UART 的 98 组 TX、57 组 RX 控制字，检查
RXPD 地址、错误掩码和长度，按原路径逐项比对。只读观察未增加实板样本。
仍为 0 包唯一关联，独立 MIC 验算 0 包。两端结果和 0x8010 的专属含义
均未判定。方格工具 747 项、RF 90 项、被动采集 36 项通过，原联合视图
逐字节复现。清单 19 项，SHA-256
`4949a84be99eb3ed804e989e82fa5f79be14e8179b99217e46679c6446f6b26f`。

```bash
r=artifacts/ws63-audio/hi3372-ccm-direction-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
jq '.transition.directional_pds.position_counts' "$r/replayed.json"
```

### 2026-12-17　CDC1 逐位置表

基于 `e37e97dde`。原实板部署 `39cef0bcc`。只对同一轮带边观察做索引。
`packets.md` 为人读表，`packets.json` 按位置保留 ADC 边界、整段摘要、
两端有效算法读点汇总、可行角色、309 的本地 PD 及条件计数。保护尾的扫描
范围以 MIC 为 4 B 为前提。没有导出密钥、载荷或标签值。**原业务 FAIL**。

| 条件位置 | 可核对的实测 | 仍缺的身份 |
|---|---|---|
| G52 | 309 的 RXPD 12164，原始 0x80d0，长 324，基准 52 | 方格实际发射 PD 和同包绑定 |
| T16 | 309 票 2 装载 TXPD 7984，基准 16，双收同一起点 | 发送选择、方格对应 RXPD |
| T42、T110 | 42 覆盖票 27 和 28，装载基准 41、42。110 覆盖票 95 和 96，基准 109、110 | 各有两笔持有。不可用较新的基准或同组反向状态确定发送者 |
| 113、115、116 | 按 T 解释，113 只有在 112 装载的票 98，后两组无持有记录。按 G 解释均有 T 拒收读点 | 完整窗口仍有四条可行路径 |

用原 UART 单独解析 98 项 TX、98 项退休和 57 项非空 RX。逐项核对
票据区间、地址、状态、选择字段、39 位本地基准及其条件运算。再按通道
和起点逐项核对先前独立解调的 34 个 CRC24 合格视图。28 个位置中第 4 号
保留两个扫描起点。13 个含 T 发送解释的位置中，2 个无登记、9 个单笔、
2 个双笔，含双向解释的 3 个位置仍只各计一次。选中 PD、同包计数、引擎
算法、两端 MIC 及 0x8010 专属含义均未知。

方格工具套件 751 项通过，含 8 项方向和表格定向测试。另核对 3 组 CLI
拒绝，旧方向及整窗报告逐字节不变。原业务重放仍为 paired=1，
retirements=0、flow=0 只说明对应的取证成功。新目录清单 22 项，摘要
`e76794e1ed8617ab860da83ffea6bed61f0cdc877d33024af4ccc95d8831027d`。

```bash
r=artifacts/ws63-audio/hi3372-ccm-index-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
bash artifacts/ws63-audio/hi3372-ccm-dual-result-20261216/evaluate.sh check
```

### 2026-12-17　CDC1 同包核对时保留整窗约束

从 6d9509812 继续离线复核。逐位置表列出各种方向解释，单独选取每行的一种
可能把互斥的发送与拒收读点拼在一起。例如把组 113 解释为 T 发，唯一在手
的是票 98。此时组 115 不能再取 G 发且 T 读到 0x8010 的那一项。
这项约束只在原窗口拟合条件下成立，票据在手也不能证明选中发射。

`ccm_evidence.py --packet-index --joint-routes` 按事件组、发送端及频点
复核同一整窗路径的每个位置。保留全部起点边界，未用状态字挑选任何一条。
用旧方向表独立复算，34 个 CRC24 合格视图、28 个条件位置、8 行边界解释
均可逐项还原。位置 25～27 对应组 113、115、116，G/T 表示假定的发送端。

| 末三组的解释 | 最少未观测扫描数（模型） |
| --- | ---: |
| GGG | 0 |
| GGT、GTT、TTT | 各 24125 |
| GTG、TGG、TGT、TTG | 无可行整窗路径 |

16 MS/s 下 24125 点对应 1507.8125 µs。实际丢样数未知，不能据此选 GGG。
两端仍无可唯一绑定的选中 TXPD、空口和 RXPD 组合。发送端独立 MIC、
接收端预期 MIC 均未执行，0x8010 专属含义仍缺证。需要原厂在役成员
按同包身份给出独立校验布尔值和 IOB 拒因。旧成员已经退场。

未新增采集、烧录或密钥读取。方格工具 753 项通过，旧表保持逐字节一致，
3 组不兼容参数按预期拒绝，原业务 paired 仍退出 1。清单 11 项，SHA-256
`869f01f8444734e411fa8bccafc2b01bd09ffd40b5780635f935d7716b2bd761`。

```bash
r=artifacts/ws63-audio/hi3372-ccm-path-index-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
bash artifacts/ws63-audio/hi3372-ccm-dual-result-20261216/evaluate.sh check
```

### 2026-12-17　固定同一扫描点，两路各自解码

**范围。** 复用部署 39cef0bcc 的唯一 CDC1 交织 IQ。工具基线 41b8474ed。
原始 E310 配置为 RX1 接天线、RX2 接 309 定向耦合器 Cu，16 MS/s、中心
2441 MHz、带宽 10 MHz。未新增板测、发射、采集或在役材料读取。复算前的
条件记录 `criteria.txt` 摘要为
`6ede4096e7f28d9f07bccbcd93a438129ee9ff00102b030212d109819d262741`。

**同一起点的独立检查。** 对每个原始起点和数字频点，只允许该相位。各路
独立从自己的前导和同步序列求频偏，保持原相关、增益、误码及频偏约束。
不借用对侧频偏、数据或控制头。各自确认控制 CRC、长度和已安装初值的
数据 CRC 后，才比较控制字段、不透明前 320 B 和末 4 B。未输出码字或尾部。
末 4 B 的边界以 MIC 为 4 B 为条件，两路一致不能证明其校验正确。

| 输入 | 结果 |
| --- | --- |
| 原 28 个条件位置、29 个起点 | 34 个已知视图全部重现 |
| 24 个对侧检查 | 22 个未过原同步门槛，另 2 个为同一位置的两个起点 |
| 双路控制及两段数据都一致 | 起点 7 个，位置 6 个，编号 0、1、3、4、8、24 |
| 位置 4 | RX2 起点 13624177、RX1 起点 13624178。在任一起点两路均可独立通过，不能计成两个包 |

**波形对照。** 固定前 320 B 的扫描区间，经过相同数字滤波后等分 8 段。
每段去掉首尾各 32 个扫描点，去均值后按两路复内积模平方除以两段能量之积。
每个起点有 8 个同段值和 56 个错段值。未搜索最优时延。先计算全部结果，
再查 4d3b95fe3 所保留的方向候选。列末只统计同一起点的最小同段值严格
大于最大错段值的起点数。所有假设共享一份 ADC 证据。

| 整窗模型允许的发送者 | 位置／起点 | 同段范围 | 最大错段 | 满足比较的起点 |
| --- | ---: | ---: | ---: | ---: |
| 仅 T | 10／11 | 0.522400～0.998785 | 0.042750 | 11 |
| 仅 G | 15／15 | 0.000064～0.013344 | 0.020811 | 0 |
| G 或 T | 3／3 | 0.000012～0.013833 | 0.015324 | 0 |

额外出现强同段相关的四个位置为 2、5、6、7，模型组号为 20、38、42、
46。它们落在 2434 MHz 数字带边，允许折叠的解释为 2450 MHz。另一路
均未独立通过同步。不能计作新增解码。113、115、116 与仅 G 候选的同段
范围接近，接收链路增益、限幅、传播条件和实际方向未独立标定，不能据此
选定 GGG，不能把缺少关联当作未发射。

**原判据。** 唯一 TXPD → 无线包 → RXPD 仍为 0。两端独立 MIC 均未执行，
0x8010 含义未定，原业务失败。独立脚本另用双精度滤波、最小二乘拟合
和固定参考多项式复算。8×8 相关矩阵逐项核对同段及最大错段，绝对差小于
等于 1e-6。初次工具回归漏设 nearlink_sdr 的参考路径，保留导入失败；
沿用固定 sparklink-sim 版本后 RF 94 项、被动采集 36 项、同包 47 项通过。
旧的六频点、带边、时间窗口和参考解码输出均逐字节重现。清单 22 项，
SHA-256 `c20f79c5902b71485f12bd3d5baa0f2a30c0bbcc647c13399c724a0a31a88724`。

```bash
r=artifacts/ws63-audio/hi3372-ccm-fixed-channels-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
bash artifacts/ws63-audio/hi3372-ccm-edges-20261216/replay.sh
```

### 2026-12-17　CDC1 末四个位置需要怎样的采样连续性证据

**实板输入。** 原部署 39cef0bcc 的同一组已封存 IQ。只复核时间边界，
沿用 d436b9e17 时的整窗解，不增加采集。位置 24～27 的起点为
25944090、26398187、26718185、26878183，对应的条件事件为 110、113、
115、116，中心频点为 2438、2446、2438、2448 MHz。第一个点在该模型
仅有 T 方向。后三个位置仍有四种整窗组合。两端点相差 934093 个扫描点，
16 MS/s 下名义 58380.8125 µs。这里一项扫描包含 RX1 和 RX2 的 I/Q。

**条件推导。** 一个事件组为 160000 点，T 相对 G 偏 26000 点。对同一
整窗解中每一对位置，取右端最晚减左端最早的扫描跨度。从排程名义跨度
减去该值和一次 2000 点容差，与零取大。只给必要下界，不能把相交区间
的下界相加。保留原 125 µs 条件，未证明它是物理误差上界。

| 位置 24～27 的假定发射方 | 相邻段各自的下界 | 两端下界 | 四位置内最强下界 | 原整窗下界 |
|---|---|---:|---:|---:|
| TGGG | 0、0、0 | 0 | 0 | 0 |
| TGGT | 0、0、24002 | 23907 | 24004 | 24125 |
| TGTT | 0、24002、0 | 23907 | 24004 | 24125 |
| TTTT | 23903、0、0 | 23907 | 23907 | 24125 |

**可判定的边界。** 在该模型内，如有独立证据将这一段缺失量严格限制在
23907 点以下，才可据此排除后三条。23907 点对应 1494.1875 µs。
receiver.json 中设备命令读时 313053.71～313055.88 s，涵盖启动与收尾，
sample_loss 为 unknown。整文件字节数和摘要完整不提供上述上界。四条均
保留，0 条选定，没有推定确实丢样。即使排除三条，也不能确定选中 TXPD、
两端实际计数、发送端 MIC、接收端预期或 IOB 拒因。

**验证。** 保留旧 28 行索引和全部组合。另一份脚本用相邻残差和角色变化
独立复算六对端点及最强约束，四种结果一致。耦合器 96 项、被动采样 36 项、
CCM 50 项测试通过，旧整窗入口 12 项复现，测试集有重叠。三种缺参
组合拒绝。没有新实板或跨端时延结论。清单 6 项，摘要
`7a14f51c582c62c805941b67d35105f9e9c91d6bab7b3e6021226d3d0bf7ab9e`。

```bash
r=artifacts/ws63-audio/hi3372-local-gap-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
```

### 2026-12-17　CDC1 两条数据 CRC 拒绝记录的独立时隙预测

**输入与方法。** 仍是 39cef0bcc 实装和同一次双收。预先固定的判据存于
下述目录的 criteria.txt，基线 889c5faa0。两条控制通过、数据 CRC
失败的 RX1 读点均不进入拟合。控制未通过的另一条也不参与。沿用
28 个有效候选位置、18 个 RX1 空控制，以及 16 MS/s 折叠模型和 125 µs
甄别格。两种合并起点各有 4 条全窗口路径。对每条路径只插入一个待查
扫描时刻，要求未占用、时序严格递增、与全部前后读点逐对满足缺样模型。
这一步不看待查频点、白化种子、本机接收状态或发送队列。

|RX1 起点|仅按时刻预测|预测中心 / 数字频点 MHz|白化种子|RX1 削顶字数|同点 RX2|
|---|---|---|---|---:|---|
|20024129|T 组 73|2468 / 2446|72 匹配|104|未同步|
|25918190|G 组 110|2438 / 2438|88 匹配|20515|未同步|

**第一条的冲突。** 全部路径在上述条件下都给出相同的时间候选，但
22 MHz 的差不符合 16 MHz 整倍数条件。未确定真实方向或频率。即便
只按时间假设，309 的组 73 RXPD 12164 观测的也是相反方向，不能将该行
与当组的 0x8008 配对。

**第二条的限制。** 同一假设下，309 的组 110 RXPD 12308 为
0x80C8、掩码 0x8008，原始长度 324，基准 110。该次数字接收存在大量
削顶，不能将采样器数据 CRC 失败当成 309 的原厂拒因。再后 25900 个
扫描点是原索引位置 24，起点 25944090。这里两个 ADC 才都通过数据
CRC。它的时间候选是 T 同组发射，309 的 95／96 两个票仍未区分。
不能用这个相邻的有效位置补前一个位置的身份、正文或保护尾。

**验收。** 另一份离线检查用相邻两段的残差极值求上下界，逐条对照
新工具的全对检查。20 项定向测试包含在 192 项回归内。保留第一次缺
nearlink_sdr 路径的导入错误，载入已存参考模型后通过。旧带边输出
逐字节相同。仍有 34 个合格 ADC 视图和 28 个条件位置。未增加有效
无线包、板测或射频采样。两端唯一同包和独立 MIC 仍为 0，不能证明
0x8010 或 0x8008 的专属语义。原双向正式回调为 0，业务仍失败。

rejected.json 是按轨迹的结果，comparison.json 与 review.json 记录
原始对照和两种检查的交集。清单 16 项，SHA-256 为
f4911243aae382b5c257176535c9de1053f256dd1b955aeefac09e74663553f5。

```bash
r=artifacts/ws63-audio/hi3372-ccm-bad-crc-slots-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
```

### 2026-12-17　MEDIA_STAGES 同窗双收与第 51 事件

**实测与口径。** 方格 G／23121309 T 的单次正常加密媒体观察，计划
2f3b9be0…、原清单 bc94ad76…，见 hi3372-interop.md。沿用 RX1 天线、
RX2 连接 309 定向耦合器 Cu，中心 2441 MHz、带宽 10 MHz、16 MS/s。
收到 309 的连接行后 454762827 ns 申请，准备 529628539 ns。同一缓冲
33554432 组，268435456 B。双路分离与恢复验证通过。名义 2.097152 s，
无逐扫描时戳或序号，不能排除采样空洞。RX1 触轨分量 2836403/67108864，
RX2 为 0。不能凭通道判断发射端或用主机回执校准无线时延。

**原判据与离线解码。** PID 0x995bcd，同步 0x03b14aaa。实装 CRC24 初值
0x005f9c，与 B0 的低 24 位 0xddd664 单列。主六格有 27 个 CRC 合格的
324 B 数据视图，带边增补 7 个，均仅实装初值通过。独立鉴频、白化与
多项式长除逐项复算 34 个数据和 22 个空控制。先按同起点全码字折叠，
再逐路复核唯一相差一个扫描点的双视图。主格 24 个位置，含带边 31 个。
首版把配置行当成连接行的绑定失败及修正均留档。全窗放入 T 的 135 事件
实录没有完整解，原结果 FAIL。

**独立诊断。** 主格第一个数据起点 12055291。按四种图策略、直接与模频率、
125 µs 工程网格，最早可能起点为 19G。最后实录 134T 的上界为
12055291 + (1341625 − 190000 + 125) × 16 = 30483291。
主格 30749263、31229260，带边 31069260 均在外。最后图外推的
136、139、138 仅为模型，不补写 T 事件。主格界内 22 个位置在连续模型下
只有 hold_and 解。17 个 G 候选全部对应 T 该事件的 0x8010/324。
其余为 T 19、34、40、72、82。允许空洞时，角色、事件、频格三项仍一致的
只有 8 处，不得从 T 拒收或已知 PCM 反选时序。

第 51 事件在两相位、直接与折叠、空洞和留一预测中均指向 G。RX1 起点
17149358，数字 2440 MHz，零触轨。相对 50 组空控制 16989359 晚
159999 个扫描点。T RX_EDGE 同两组的本机间隔 10000 µs，原始状态
0x80c0 → 0x80d0，长度 0 → 324。第 51 组时间有效性未成立。
G 的 accepted_one 与 idle_one_late 未见非零队头，idle_two 已见队头。
本地任务采样不能确认最终 TXPD。硬件唯一同包为 0，独立 MIC 为 0，
不能确认加密封装、实际鉴权失败、自动剥头或第三方互通。

相对于 `artifacts/ws63-audio/`，原始 IQ 在
`hi3372-media-stages-20261217/passive-transition/transition.iq16`，
SHA-256 为 c8b436276782f1e58aec1bc0c5a566a2ea907150f5208edfe934903807b8b44f。
`hi3372-media-stages-iq-20261217/` 内 README.md 给出逐项复算命令，
criteria.md 为先验判据，七份 JSON 已复算一致。清单摘要
b4834eab21f5f0578da9380e3588b94f4755344a86a0e13c85e825a12e307e1a。

### 2026-12-17 MEDIA_AC2 双路被动观测

对应 hi3372-interop.md 的 MEDIA_AC2，G 方格，T 23121309。实板窗口仅一次。
部署工具 9b38f8b0c。原始目录 artifacts/ws63-audio/hi3372-media-ac2-20261217/
的 SHA256SUMS 为 bf18bb6956d0107d30a44d5b23cbc3155f6b39f176550c78d7bc887e77df727e。
分析目录 hi3372-media-ac2-iq-20261217 的 20 项清单为
0bc76eb3579ab3add458bed7603e538a195e4a58813bb7569f7e9724cc52e97e。
setup 和 review 清单为 4f28ae0376d2b7c7083a7bdc95a8081d7120e5aed5cc8d4e3e379dcd9b23284d
及 cfcdf9350eb84db3f9417a351e775d7eca53658d3fdbac1d38e43919f2b6595a。

**采集通过。** E310 原启动，RX1 天线，RX2 耦合口。实际配置与回执在
passive-inventory、passive-transition/result.json。准备 527.937 ms，触发记录
450.778 ms，双收 2441 MHz / 10 MHz、16 MS/s，33554432 次四分量扫描，
268435456 B，名义 2.097152 s，配置已恢复。两份拆分与交织原件逐点一致。
RX1 触轨 3008721 个 I/Q 字，约 4.48%，RX2 为 0。无逐扫描计数，不能推断无丢样。
无两端时钟校准，不能用触发延迟推算同一包或实际覆盖时长。

**严格接收关联失败。** 使用相同安装及成员约束。T 有 74 条非空观测，
末笔详细记录没有有效所有权。第 74 笔对应缺口在事件 134。
`--ac2` 在 partial or foreign T RXPD history 拒绝，初版和提交版均退出 1。
`--ac2 --rf-only` 分开读取仪器证据，保留缺口和 rxpd_coverage.associated=false。
不进行首包比对或输出归属签名。

|离线分区|以实际安装种子通过的 CRC24 数据视图|严格采样位置|
|---|---:|---:|
|2436～2446 MHz 六个主格|23，A3 均为 324；另 8 个空控制视图|20，含 3 处双路同扫描|
|主格与 2434、2448 MHz 两个补充格合计|29，补充 6 个 A3 也为 324|26|

B0 的候选种子没有数据通过。分区只覆盖有限信道，位置不等于独立发射。
主格直接和折叠的整窗严格解均为 0。多处相邻一采样差不满足原单对合并条件，
原工具不输出时序上界。双方实装身份、独立 RF、实际选中 TXPD、同包接收、
独立 MIC 分项验收。唯一硬件关联 0，PCM 关联 0，MIC 未验。
未改解码期望、射频参数和载荷，也没有补采。

复现命令见 tools/ws63_audio/README.txt 的 MEDIA_AC2。93 项 FT1 主机测试通过，
2 和 3 个 worker 复算的 RF 独立 JSON 相同，SHA-256
39078cf397681a6693fc3a1274f66b4297a611ba959e0bca3e1c303956ab4068。
默认旧 AC1 回放仍为主 27、补充 7、条件第 51 事件，保留旧失败。

### 2026-12-17　MEDIA_AC2 双路重复视图、两方向与后发窗口

沿用唯一一次受保护 AC2 媒体窗口和相同原始 IQ。未新增采样或复位。
主格 20 个严格位置，含带边 26 个。原模型因要求恰一对相邻视图而拒绝。
新增 --ac2 --rf-only --two-pairs 只增加独立附表。去掉附表后与初版
39078cf3… 的 JSON 逐字段相等。完整双路重放和 97 项 FT1 测试已通过。

**直接证据。** 数字 2442 MHz 两处相邻观察从扫描 14771361/2、
17811343/4 开始。每对分别在两端点、两通道重算全部 2708 个硬判符号，
各自四次相同，控制 CRC12 与采用安装初值的 CRC24 都一致。保留独立原始
观察，不导出码字。两对之间不合并。主格 18 个区间位置，含带边 24 个。
共 29 个非空数据视图的 FT1 A3 控制低 28 位都是 0x02880000，数据长 324 B。
8 个空控制视图为 0x00000004，只有控制 CRC。收发 SN 均为 0。按本机
T/XS 10002 V2.2.0 §6.4.1.4，FT1 的 A3 不含 LQI；§6.5.2.4 的载荷计数
还需要事件组和基准。不能从 SN 推出引擎实值，也不能把长度当作同步头证明。

**条件判别。** 两对端点组合 00、01、10、11 分别计算。主格数据和叠加
7 个 RX1 空控制头后，直接与折叠连续模型各有同一 hold_and 分配。
无采样空洞假设下，19 个 G 起点都与对应 T 的预测频点相同。按与首次
短窗检查相同的方式，在每个起点后 13×125 µs ±125 µs 用安装同步字找
RX2 前导，未用本地拒收状态、期望载荷或能量选择时间模型。

|条件 G 内容|事件|命中窗口|RX2 8 µs RMS 峰值范围|
|---|---|---:|---:|
|空|1、25、31、35、38、44|6/6|33.764～39.700|
|324 B，T 同组仍有装载|53、55、58、68、73、79、83、86、90、92、97|0/11|4.216～5.086|
|324 B，已过 T 最后装载|131、132|0/2|4.604～4.807|

前一行的间隔 1617.9375～1618.875 µs，包含一处空对空。为同一 ADC 的
起点差，未扣方向耦合、通道、传播、采样时钟误差，不能套作方格接收机的
实际开闭时间或改动原时隙。另两行仅为限定频格和时窗内未检测到同等前导。
§6.5.1.1 异步链路中物理控制 CRC 不过的规则不能外推为同步链路 0x8010
必然禁止后发。RMS 以 ADC 计数表示，另含前导宽度，末尾不足 8 µs 的块不计。

**未闭合。** 加入带边后的直接连续模型无全窗解。只用主格非空数据，
允许空洞时直接和折叠模型分别有 90 和 236 条候选路径。若扫描新鲜有序、
只丢不重且 16 MS/s，设备命令包围 2.170 s，另加 20 ms 工程余量，以 N−1
个间隔得到丢样条件上界 1,485,569。该假设排除第一对归事件 13 的折叠解，
仍留 G25/G44、G25/T44、T25/T44。加入五个孤立控制头后在此条件下只留
T25/T44，但五个均有削顶，主机时间单独给出的界更宽。IIO 无样本级时标或
可证明连续性的记录。不能凭双路或低电平认定发送者，不能认定真实漏发。
全窗硬件同包、PCM 同包均为 0，独立 MIC 未执行。本轮既有 FAIL 不变。

**复算。** 相对 artifacts/ws63-audio/。分别检查目录的 SHA256SUMS。

|证据|清单 SHA-256|
|---|---|
|hi3372-ac2-response-proof-20261217|fc5d1435ad391c9d0fb0229afeb72fa179f89482a3fa6199f9bca52c8f138271|
|hi3372-ac2-rf-position-review-20261217|6cc2c269c24bb39f4718a5c31a7fa2e6385841c5ae47dc7bcc80d7a8ecc113b6|
|hi3372-ac2-sample-bounds-20261217|7b6259632303eb9e86a300f721885accab5dd4c7b3c376821a6681ecb531667c|
|hi3372-ac2-first-data-review-20261217|1aa975826833b4cddc703bd40ce52991b09fbcb4c1fddfa08c4567ff768a776d|

```sh
a=artifacts/ws63-audio
v=$a/hi3372-ac2-response-proof-20261217
export PYTHONPATH=tools/ws63_audio OPENBLAS_NUM_THREADS=1
python3 -B "$PYTHONPATH/coupler_ft1_media.py" --ac2 --rf-only --two-pairs --workers 2 | cmp - "$v/result.json"
python3 -B "$v/verify.py" | cmp - "$v/verify.json"
b=$a/hi3372-ac2-sample-bounds-20261217
python3 -B "$b/bounds.py" | cmp - "$b/bounds.json"
```

独立检查最初按带 ./ 的清单成员查找，实际该清单为文件名。原错误留在
initial/。按原清单字面路径复核，19 个窗口逐个一致。

## 2026-12-17 受保护 GUARD 的同一次采样

实板阶段见 `hi3372-interop.md` 的 7fc066d43 所记退场。309 镜像来源
cbf7ca7fe，冻结 eedb7576f，方格为沿用的 cfcb22153。以下仅重解该轮的一个
双通道缓冲。E310 RX1 接天线，RX2 接 309 定向耦合口，中心 2441 MHz，
带宽 10 MHz，16 MS/s，33554432 组四路交织分量，名义时长 2.097152 s。
准备 530425670 ns，触发调用 450225322 ns。恢复读回通过。RX1、RX2 各
67108864 字，触轨 2892814、0。丢样量未知，未在仪器端再次校验哈希。
禁止据此换算两台板的源时长或单向时延。

`artifacts/ws63-audio/hi3372-media-guard-20261217/passive-transition/transition.iq16`
共 268435456 B，SHA-256
`4817e634761f8082f77fbfe5d20c039e542ddb48ec8d4588093b85b0a89dfa30`。
`hi3372-media-guard-iq-20261217/` 的清单摘要
`469584d5be22a4d9b306f985c38256237f93e97910cca8dcacd6aab6649b2c3b`。
按工具 README 的 GUARD 两条命令分别复现 direct.json 和 supplement.json。
六组 FT1 离线测试 82/82，两次重解均退出 0。

* 六个主频格 2436 至 2446 MHz，9 个空控制视图，31 个 CRC24 合格数据视图，
  均为 A3=324。严格同起点得到 26 处，其中 5 处双路相同。仅将一对相差一
  个采样、完整码字相同的视图视作同一处后，有 25 个候选位置。
* 边缘格 2434、2448 MHz 再给出 11 个空控制、15 个 CRC24 合格数据、1 个
  数据校验失败。合计 46 个合格视图，严格同起点 39 处。单区间模型在这里
  不可用。分别复核两对相差一个采样的 2708 符号码字，得到 37 个候选位置。
  四种端点选择均无直频整窗拟合，各有一个折叠拟合。折叠仅为数字频点与
  事件预测频点间的条件模型，不能反推每包真实信道或硬件身份。
* 使用安装的父 CRC 输入 21304，改用同轮 B0 低 24 位 11173341 的通过数为 0。
  这只能说明所捕获的码字支持哪种 CRC 输入。两端没有可唯一关联的收发记录，
  硬件及 PCM 同包数均 0。两端均观察 AC2，但独立标准 MIC 仍缺受控同包校验。
  不能把 0x8010 命名为 MIC 失败，不能据 A3 推断所有字段和保护边界。

### GUARD 后发与空帧对照

对 79b834b00 的两份 JSON 和原始 IQ 独立复算。归档在
`artifacts/ws63-audio/hi3372-guard-edge-review-20261217/`，清单
`0d23895dfd6656ace2b1b94a767ce961f3ab56b344b459e648775239f73ce490`。
按该目录 README 用 scan.py 及 analysis.py 输出与已存 JSON 做 cmp。

**不依赖方向分配的观察。** 对 37 处合格带载候选穷举 666 对，每一对取允许的
最近起点。最小间距 159987 扫，即 9999.1875 µs，超过同事件 13 tick
加 125 µs 搜索余量的 28000 扫。仅补回缺样只能增大间距。故当前捕获且
通过解码的候选中找不到合格带载先发、合格带载后发的同组组合。不能排除
失收、失真、漏检和带宽外数据。

**有条件的对照。** 309 装载期间限六主频且连续时，空先发后 RX1 与 RX2
各命中 6/6 个带载候选，先发合格带载后两路各命中 0/15。加入边缘、仅取
折叠及连续模型，相应为 11/11、9/11 与 0/18、0/18。允许缺样后，四种端点
各 8704 种仅数据的折叠解释仍保留 G53、G55、G56、G59。对照的 309 事件
签名都是 0x8010，原始长度 324。不能单独据此做时钟校准、判因或确认未发射。
五处直频冲突对应 2434 和 2450 MHz，相差一个采样率，数字重混逐符号相同。

事件 61 单列。起点 18533103 的 324 B 先发视图控制 CRC12 通过，数据
CRC24 两种输入均未通过，RX1 有 2758 字触轨。18559006 的合格视图相差
25903 扫，约 1618.94 µs，RX2 未见后发前缀。本地 61、100、116 三次签名
0x8008 均无同包结论。该失败视图不进入 37 处，也不替换任何失败。

### 2026-12-17 单条被动候选

在板端比较前冻结独立选择规则。只看六个主频格，长度 324 B，双路同一
扫描起点，各自同步和前导无误、已安装 CRC24 通过且 RX2 无触轨。选最早
的唯一合格位置。再核对 2708 个符号、控制校验、固定解扰和全窗方向约束。
歧义或证据缺失即停止，不按预期明文、摘要或结果改选。不从相邻时间推断同包。

按 tools/ws63_audio/README.txt 命令从已封存 GUARD 的原始 IQ 重放。
40 个视图、25 个位置、5 个严格双路候选。第 11999052 扫，2444 MHz 数字
中心，1354 µs。RX1 有 19679 个字触轨。方向在包含空控制的排程模型下对应
T20，存在缺样及折叠限制。历史固件没有设备内对应结果，设备同包和 PCM 同包
均 0，MIC 未验。未增加实板或 RF 窗口。主机选择测试 13/13。
artifacts/ws63-audio/hi3372-receipt-host-20261217/replay.json 的 SHA256 为
8f145424cdc2439d4018ebcf9ff2816d325c737eb2ecb58f70cd572c59010962。

### 2026-12-17 RECEIPT 同轮实测，单次正文核对未唯一命中

按 `9dde3f677` 冻结、`d3af1d68e` 启动。方格 G／309 T 正常加密通信一次。
记录 `artifacts/ws63-audio/hi3372-media-receipt-20261217/` 下的原 IQ 和
`hi3372-media-receipt-result-20261217/` 下的离线结果，封存散列见
hi3372-interop.md 同名小节。双通道 2441 MHz，带宽 10 MHz，16 MS/s，
RX1 天线、RX2 耦合。就绪开销 536696908 ns，同一缓冲 33554432 扫，
268435456 B，名义 2.097152 s，恢复原配置。触轨分量 RX1 有 2876047 个、
RX2 为 0。未证明连续无缺样或两板时钟偏差，禁止用窗口代替实际源时长。

六主频格有 19 个 324 B CRC24 通过视图、15 个位置、4 个严格双路位置和
11 个空控制视图。原选择器退出 2，完整排程策略名不唯一。保留失败。
`77b5700b8` 只复核同一个最早位置，要求本轮图未变，两个策略在全部
113 个事件的 226 个双向机会逐项相同，含未捕获机会。直观测和折叠模型
及去掉相邻空控制的复算均约束到相同事件。该证据无法区分换图行为。

- 2436 MHz 第 13035831 扫，RX1 有 15446 个触轨分量，RX2 为 0。
  早一个空控制在 13009935，间隔 1618.5 µs。方向与组号仍是排程模型条件
  结论 T17，没有按相邻时刻直接匹配。
- T 本地 ticket 4、事件 17、TXPD 7984，P₀=26350，F=D=26352，
  描述符长度 324、SED76 和 wire 均 17、软件 packet 为 18。仅本机
  生成／提交／装载／退休／取走分别为 8722232、8722722、8724293、
  8728050、8729283 µs。此处未将软件 packet 当成空口计数。
- 设备内实算 9 个候选，5 次超过 2 ms，不作性能验收。一次比较有设备答复，
  `comparison.json` 的 unique_body=false，full_equal=null。没有返回发送身份，
  same_startup_record=false 只表示未证实。硬件同包与 PCM 唯一关联均为 0。
  未推定 G 发送 MIC、接收预期、T 的 0x8010 或完整线上头部。未改输入重算、
  未换包、未重采。原始失败及读数均保留。

只读复核用 `python3 -B tools/ws63_audio/hi3372_peer/constant_map_witness.py`。
首个离线失败见 offline-comparison.exit 与 .err，等价排程见
constant-observation.json，唯一一次实际答复见 comparison.json。

### 2026-12-28　仅重读 RECEIPT 的公开控制头和原生队首

使用同一批 IQ 和原有位置，未重新搜索、发射或改变比较条件。归档
`artifacts/ws63-audio/hi3372-receipt-public-edge-review-20261217`，按其
README 从仓库根复核 references.sha256，check.py 和 check_code.py 的标准
输出分别与 review.json 和 code.json 逐字节相同。目录清单 SHA256
c50b255d97278e04428d61a1f37db942a3e388f803d26001d14303ae6d667a37。

* 信号观测只覆盖每个已选视图开头的 736 扫，复用已核验的 T17。19 个有载
  视图的 A3 均为 0x02880000，长度 324、SN/RSN 均 0。另有 9 个有起点的
  空控制 0x4。28 个 CRC12 通过，未重算正文。15 个有载位置按原排程条件
  分为 T 6 个、G 9 个，尚未证实无缺样。
* 条件 G56、71、75、81、89、90、98、108、111 在 T 同号事件均为
  0x8010、原长 324。G90 在 2438 MHz，第 24689851 扫，RX1 整包没有
  触轨。不能用采集端削顶解释所有观察。这里 9 处的方向都与先前单次
  设备内核对的 T17 相反。两端硬件唯一关联仍为 0。
* 两轮 7 个拒收事件 START 仍见上一 TXPD，进入接收解析时 SED+22
  已指向本笔，解析前后相同。合格空帧也能见旧队首。T42 和 T94 各自
  同组归还两笔相同低七位。由此不能从队首或归还组单独锁定发射票。
* RECEIPT 实装 309 的 0x34c4a2..ae 取掩码 0x3b3f。0x8010 和 0x8008
  都在 0x34c576..58e 进入 othererr 和释放，跳过 0x34c562 取长与
  0x34c572 内容处理。确认失败位置早于 Host。未确认实际 MIC 原因。

### 2026-12-28 · RX_LABEL 同步双收与条件后发位置

实板、固件、部署、退出及原 FAIL 见 hi3372-interop.md 的同名节。一次正常
互通、一次被动采集，未重试。RX1 天线、RX2 接 309 定向耦合器 Cu，2441 MHz、
10 MHz、16 MS/s，ADC 双路同缓冲，33554432 扫、268435456 B，名义
2.097152 s。在线父链回执触发，delay_ns=450000000，prepare_ns=548231847。
接收器已恢复。UTC、ADC 和两板本地时钟无校准，不能据此证明无采集空洞、
两端全时段重叠或端到端时延。原始 transition.iq16 的 SHA-256 为
934baed473c1657c099b9adfd4fab441af31d07a5ec689714f8a205361f85f74。

**独立解码。** 仅用已安装同步字和原有 FT1 GFSK 搜索，先解 A3、CRC12 和
CRC24，再使用相对时序。主频格 2436 至 2446 MHz 步长 2 MHz。RX1 有
18 个 324 B CRC24 通过、18 个空控制、1 个坏控制，RX2 有 10 个 324 B
CRC24 通过、4 个空控制。带载均为 0x02880000，SN、RSN 为 0，CRC24
均吻合安装值，未命中 B0 候选。RX1 带载 16 处有触轨，RX2 为 0。
10 处双路均见相同码字，其中 4 处起点相同，6 处相距一扫。按每个可能
起点从两路重新解调，核实前导、同步、完整符号及两级 CRC。共 18 个
带载位置。这个计数不能当作跨设备唯一匹配的包数。

**排程假设。** 以 125 µs 作判别格。连续 ADC 解释下，64 种独立起点组合
分别用带载、带载加 RX1 空控制，直接与允许折叠的模型都只给出 hold_and。
RX2 单独有 5 解。允许 RX1 扫描缺口时还可把最后的 130 解释为 T，保留
两种方向。没有用收发结果、预期 PCM、频偏、触轨量或通道名筛选排程。
相对位置使用 10 ms 周期和两方向相隔 13 tick 的实际条件。下表列出
连续模型下的带载位置。

|条件先发方或后发方|事件|本地对照|
|---|---|---|
|G|57、67、83、92、102、130|T 同组 0x8010 / 324，130 方向有上述歧义|
|G|116、121|T 同组依次为 0x8008 / 324、0x8001 / 0。RX1 两处无触轨|
|T|16、18、22、24、29、38、39、41、88、110|T 同组收到合格空帧，装载当组归还，均有双路带载视图|

在有 T 装载且分向一致的先发位置，按相同频点另查 RX2 后发前导。10 个
合格空之后各检出一个，起点相隔 1618.0000 至 1618.8125 µs。G57、67、
83、92、102 及空控制 62 对应的 6 个延后归还组均未检出。窄带非命中不证明
未发射。时差测量分辨率为 1/16 µs，未校准起点检测、接收链路和仪器误差。
额外检查偏移 ±7 MHz 的两个数字频格，含原数据共 25 个带载位置，所有
直接模型均失败。仅折叠模型可解释，不能据此把 2434 MHz 数字格当作实际
2450 MHz 发射的无条件证明。

**边界。** G 有载转变之前 T 已有实际带载信号的条件证据。G 先收阶段
原生拒收和 T 对有载先发的拒收须分开追。无硬件唯一包关联、无正式 PCM
匹配，不知道实包 MIC、唯一封装和错误位含义。无额外设备比较请求。

**复现。** 仓库根运行下列离线命令。结果目录清单 SHA-256
4e2f8969b57462cd94e27ea612c807fd47cba07e55f4dc99c5a0c7e28f1c26d3。
独立检查首次 phy.json 的两路视图位置、频格、seed、长度、触轨和控制计数
与 positions.json 逐项一致。115 项测试通过，首次合成测试颠倒两个退休位的
夹具输入保存在 synthetic-first.log，实板记录不变。

```sh
d=artifacts/ws63-audio/hi3372-rx-label-iq-20261228
(cd "$d" && sha256sum --quiet -c SHA256SUMS)
python3 -B tools/ws63_audio/coupler_ft1_labels.py | cmp - "$d/labels.json"
python3 -B tools/ws63_audio/coupler_ft1_labels.py --phy --edge-bins | cmp - "$d/positions.json"
```

### 2026-12-28　MEMBER_EVENTS 双路 IQ 与两端首次拒收

使用 2fcdf7803 记录的唯一一轮，无追加采样和摘要下发。IQ 摘要
59ef13f73983228d67570bace0e4e657f6bf1f94e6a66fd2aabcc8cc760e030a。
16 MS/s × 两路同缓冲，每路 I、Q 各 16 bit，256 MiB 覆盖 2.097152 s。
范围相对 `artifacts/ws63-audio/`。主格 16 个带载 CRC24 合格位置
（RX1 16，RX2 8，双视图合并），含边缘格 22 个（22+11）。324 B。
RX1 主格均有触顶，扩展格 21/22；RX2 无触顶。不从接收增益推定发射端。

**全窗失败。** 所有原模型均 0 解。只按最早合法 RX1 空控制可能的首槽、
T 记录的 E0..115 和既有 125 µs 容差计算最大跨度。主格和扩展格上界
分别为 scan 27144017、27144038。27275878 和 27435877 的两个
324 B 位置均超出，保留未归属。没有增补虚构事件来适配这两条。

**表内条件判断。** 同一时间表和该首控制成立时，扩展格下连续及允许丢采
候选均支持 E14 和 E15 的空控制后有双通道 324 B。起点间隔分别为
1618.5625、1618.8125 µs。T 对应装载和归还同组，未改判 UNCONFIRMED。
G 早期双读的相应区间各增加一次 other，仍无合格非空。另一向首个
0x8010 在 E53，2406 MHz 超出本次范围。E59 在扩展格下的条件 G 载荷
对应 T 同序 0x8010/324，主格允许丢采时仍歧义。E73 的 0x8008/324
另记。以上不证明实际 RX 窗、硬件唯一包身份、空口 MIC 或业务接收。

`hi3372-member-events-iq-20261228/` 清单
f6cef474531f8c85c99088467e8fd4d2657538e66d9d3861b1a0db4049f78a89。
按该目录 README.md 复现。125 项离线测试通过，重放输出与 positions.json
完全一致。全窗硬件及 PCM 唯一关联仍为 0。

### 2026-12-28 AC2_ORDER 公开事件的筛选门槛

候选源 8109a50ed，保留原 RECEIPT、RX_LABEL 和 MEMBER_EVENTS 判据及
结果。公开窗口检验入口 `tools/ws63_audio/coupler_ft1_first.py` 不读设备，
只消费已验明双方身份和完整性的一整组观测。先冻结最早的严格双路同位置，
再用父链、同代成员、实际信道时间表、独立的空控制帧、方向和双路质量交叉
核对。要求同一原生票的描述符确实选中、内容未变、已退休且本地验算及时。
该票计时无效、达到 2 ms、来源未证实、出现冲突或不唯一即否决，不换票。
完整观测有超过两个单采样歧义时沿用原否决。有限跳频覆盖不以未捕获判断未发射。
筛选不执行串口命令，不代表 MIC、正式回调或时延通过。

公开时序与合成输入的边界复核见
`artifacts/ws63-audio/hi3372-ac2-first-review-20261228`，清单
`5f7bf9b373141c456f8c84b0956f1e186fdd274dc1df42d03123b3ad6abb9b87`。
24 项离线测试通过，主线程复核日志在同级 hi3372-ac2-format-review-20261228/obs-test.log。
实测轮次另记。该入口不受理指定的事件、信道或票据。

### 2026-12-28 AC2_ORDER 的首次观测条件未达到

对应 8a2faf24e，正常通信和被动采样各一次。计划 c4303f9ccb7dd37c7039efd0d34588efe0a1986dbb782a36e157f6410fdb9ad4。
`artifacts/ws63-audio/hi3372-ac2-order-20261228/passive-transition/` 中
RX1 为天线，RX2 为 Cu。2441 MHz、16 MS/s、10 MHz，同缓冲 33554432
次扫描，共 268435456 B，名义 2.097152 s，完整性检查及仪器恢复通过。
首格记录与独立重算在 `hi3372-ac2-order-iq-20261228/`，清单
524bbf49d0e99d83b0d4101a25b947efc5899b2d8125a4a041bbe9234655a4df。

主网格 RX1、RX2 各有 23、4 个 CRC24 合格视图，均为 324 B、仅匹配
安装种子。22、0 个分别出现轨限样本。同采样点与频点计 26 个位置，
仅一个双视图完全同点。另外三组同频相邻点起始于 11446944、15286912
和 25366830，相差一个采样点（62.5 ns）。冻结的 selected_rows 上限为
两组，先于选包即拒绝。27 个视图不能算 27 个独立包。可唯一关联到
本地票据 0，板内同包核对 0，不改上限、不重选。无方向或 MIC 结论。

### 2026-12-28　正常启动和三项隔离的共同采样边界

`hi3372-boot-ab-20261228/pair.json` 预注册两个独立单段窗口，每组一次。
两组使用同一 E310、布线和配置。仅 RX1 天线 40 dB、RX2 耦合 0 dB 的双手动
读回满足本次比较。选择 40 dB 是针对旧自动增益触顶的测量策略，未验证为最优。
控制机在连接报文到达后约 450 ms 请求单次 DMA。保存实际请求与启动开销。
不得以此推算跨板源时延。窗口前后分别读两路端口、增益和扫描格式，记录
原始字节数、削顶、可能的空洞及恢复。窗口不足时逐信道、逐事件标未知。
试验计划详见 hi3372-interop.md。47 个离线用例通过，日志
`hi3372-boot-ab-20261228/iq-tests.log`。旧 AGC 数据保留，未混入新对照。

### 2026-12-28 方格 G 与 309 T 启动隔离 A/B 的固定增益记录

两轮各有一次 E310 双通道被动采集，沿用正常加密 IOB。原始根目录为
artifacts/ws63-audio/hi3372-boot-{a,b}-20261228/passive-transition/。
RX1 天线与 RX2 定向耦合 Cu 固定手动 40/0 dB，原配置和恢复均读到 71/71。
2441 MHz，10 MHz 带宽，16 MS/s，共用四分量扫描。每次传回 33554432 扫描
共 268435456 B，名义 2.097152 秒。预启动以在线父连接为锚，不能证明覆盖
整个约 3 s 源区间。完整文件、配置恢复通过，连续性与漏采量未知。
串口、签名、实装与正式回调分账见 hi3372-interop.md 的启动隔离 A/B 合并核验。

| 量 | A | B |
|---|---:|---:|
| RX1 触轨分量 / 67108864 | 493953 | 741188 |
| RX2 触轨分量 / 67108864 | 0 | 0 |
| 324 B 现装 CRC24 通过的 RX1 视图（含触轨） | 47（26） | 23（22） |
| 324 B 现装 CRC24 通过的 RX2 视图（含触轨） | 26（0） | 23（0） |
| 独立确认的 RF → PCM 同包数 | 0 | 0 |

两个端口能同时看到同一发射。视图数不相加。不能从 CRC、相邻时刻或
强弱关系确认发端及真实 MIC。两轮原始 levels.json 均未通过全窗定位。

**A 离线补查。** 原因是单扫描歧义超过六处，原失败保留。穷举带载
1024 种和含控制 2048 种起点。两个模型在所见频点等价。连续假设下
55 个位置，允许任意空洞时仅 34 个稳定。E120 预测 2444 MHz，条件 G 载荷
与 T 的 0x8001 同槽，T 票据 106 首查 −16 tick、次组归还且 G 未回调。
两路均未检出对应后发前导。该后发区 RX2 RMS 3.780 码，其他可比载荷约
38.493–38.665 码。不能排除漏采或时频偏移。

**B 离线补查。** 原因是 prefix binding。另保留首轮补查的 slots.log
及零长 slots.json。索引 6 的 RX1 视图在扫描 19495815，2436 MHz，
前导第 4 位错误，32 位同步均正确。该条和 5 个 bad_control、2 个 bad_data
保留未指派。接收门槛不变。严格合格且含 RX1 的 77 条构成 54 个候选位置，
另两个独立 RX2 位置为 E52 和 E122。512 种载荷起点和含控制 2048 种起点
复核后，允许任意空洞时分别 39/54、40/56 稳定。条件 E120 先发有
324 B 候选，T 为 0x8008。条件 E145 先发有 324 B，T 回调序号 95。

**分离两类缺口。** 对 B 的主频、整门、T 真实装载子集，排除正检查的
事件，用合格前后先发锚点，按名义采样率及回填后 ±125 µs 的成对约束，
取 +1625±125 µs、21664 扫描回复的共同内区。共 29 个有覆盖，E145 缺后锚。

* E21/28/43/62/94/111/125 为 0x8001，均首查早于期限，未指派后发载荷，
  RX2 内区 RMS 3.673–3.785 码。E62 不使用失败前导，单由 E52、E73 限定
  977.1875 µs 内区，RMS 3.766。
* 其余 22 个有条件载荷，RX2 内区 RMS 32.255–39.856 码。E24/32/122
  首查分别 +7/+6/+8 tick，均同组归还却没有 G 回调。E122 仅 RX2 通过，
  38.464 码。应分别查后发机会和方格接收。E243 在这批内区之外。

这些是条件投影。两端未共同校时，有限带宽无法证明未发射、PA 改变、
完整跳频轨迹或端到端时延。不能用子集覆盖原失败。复算入口见
tools/ws63_audio/README.txt 的固定增益窗口离线复核。原件及结果
hi3372-boot-{a,b}-result-20261228 的 SHA256SUMS 摘要分别 300527ad…、
be763f00…。核对 A slots.json 61ec8660…、B prefix.json 5785fcc2…、
B bracket.json 9b7fe61e…。18 项离线测试通过，B 两项与独立重扫逐字节相同。
