# 1440B PCM 的运行内存边界

2026-11-04，前序0e4bea6d7。当前两板仍运行923adaa21的隔离PSK4M候选；新周期预算候选
只构建未烧录。本文确认EM块尺寸并列出后续SRAM工作，不声明1440B/5ms已支持。

## 两板运行读取

先核对主机无烧录、构建或采集进程，以及`control-psk4m-swap-20261104-r2`的正常退休和
池/credit对账。使用新`em_capacity.py`读取ELF导出的九个配置全局：
从对应已烧录build取符号地址/宽度，核对构建哈希、上一烧录与campaign镜像哈希及库PIN；
CPU原状态为running，短暂halt后通过原生CPU访存读取，完成或读失败均尝试resume。
没有复位、烧录、写应用内存或运行音频。不能在在途实验中使用此入口。

| 配置项 | 23121305（G） | 23121301（T） |
|---|---:|---:|
| EM大小 | 32768 | 32768 |
| GLE TX块数 / 起始offset / 块stride | 6 / 23284 / 1532 | 6 / 23284 / 1532 |
| 共享RX块数 / 起始offset / 块size | 6 / 12532 / 1532 | 6 / 12532 / 1532 |
| 额外TXPD配置数 / 描述符offset | 12 / 7592 | 12 / 7592 |
| 首次halt→读取→resume墙钟毫秒 | 88 | 90 |
| 增加恢复后poll检查的复读墙钟毫秒 | 89 | 90 |

两端退出0，CPU恢复命令返回0；原始日志分别在`em-capacity-305-20261104-r1`、
`em-capacity-301-20261104-r1`，未出现EMERROR。随后工具增加resume后poll及running检查，
同一空闲状态各复读一次，`em-capacity-{301,305}-20261104-r2`均通过，配置值与r1逐项相同。
时间为工具墙钟测量，不是硬件精确停机时长。
这里的配置数量不是空闲数量，不能用TX块6或TXPD extra12宣称可新增同等数量credit。
已有烧录/campaign记录提供实验溯源，不是工具对当前镜像进行在线远程证明。

沿用已核对ROM初始化：节点数据地址是块起点+2。当前TX起点与stride均4字节对齐，
owned对齐实验移动至块起点+4，因此每块可存1528B，再留4B MIC后为1524B载荷尺寸界。
1440B PCM及更保守的1447B+MIC4都落在块内；RX原始块1532B也大于1444B。
这是块尺寸和当前对齐规则的算术结果，不证明RX长度剥离、帧格式、FEC、分片、持续供给、
加密计数、队列可用、2.304Mbps或30ms期限。不可据此直接放宽协议能力。

当前TX区域为[23284,32476)，共享RX区域为[12532,21724)，都在32KiB EM内且不重叠。
块index4按此布局得到起点0x72e4、原地址0x72e6、对齐地址0x72e8，与先前对齐实验位置
一致；本轮没有重新捕获发包数据，也没有证明此前错误取数发生的硬件阶段。

## SRAM与所有权仍需单独实现

当前`AUDIO_MAX_SDU=640`仍未改动。已定位到的主链预留载荷随1440B变化如下：

| 层 / 实现 | 640B时载荷预留 | 1440B时所需载荷预留 | 增量 |
|---|---:|---:|---:|
| 公开TX8 + RX12，core/audio_internal.h | 12800B | 28800B | 16000B |
| 原生RX任务队列12，platform/ws63_native_iob.c | 7680B | 17280B | 9600B |
| 周期重组槽12，include/ws63_audio_periodic.h | 7680B | 17280B | 9600B |
| PCM发生暂存1，app/audio_pcm_endpoint.c | 640B | 1440B | 800B |

这是载荷数组算术，未实施的1440B列不是链接器实测。未包含元数据、填充、其他诊断实例、
DLI重组、厂商堆、任务栈、控制/服务缓存、Controller EM或代码/只读数据，不将其写成
已验证整机总预算。当前83364B组件SRAM输入段仅适用于新预算node1构建的640B配置。

三层接收复制有不同寿命：原生固定槽使ISR在释放EM前完成有界复制；周期槽持有未完成片段，
负责去重/重组及超时；公开RX槽在正式回调返回后继续持有到数字播放或取消。
本期不为降低表面占用破坏借用至回调返回、ISR有界或播放期限契约。未来单PDU直接交付优化
需先定义跨层所有权和停止静止条件，不能把同一EM指针长时间交给应用。

下一步为显式1440B研究构建制定各池容量、代次/并发及静止预算，并实际重建map/栈，
再接入紧凑24bit双声道的生成/校验和多SDU服务；默认640B回归保留。
即使SRAM和EM均可容纳，组内新PDU、服务时间轴和安全引用仍须通过正常协议及两板验证。

## 工具与证据

`em_capacity.py`仅支持已授权23121301/23121305，并要求显式`--halt-idle`及相符的
已烧录build、历史空闲campaign、上一flash目录。原CPU已halt时拒绝且保留其状态；
读/恢复错误保留原日志，不自动重置或重试。其四个主机测试覆盖符号宽度/重叠、缺失/重复、
恢复失败、块越界/对齐、大小与MIC预算，不能代替硬件异常恢复测试。
完整依赖及命令见tools/ws63_audio/README.txt的EM容量章节。

源快照、两板读取、上一烧录/campaign清单、ROM/库依据哈希和工具测试索引保存于
`artifacts/ws63-audio/em-capacity-evidence-20261104-r1/`，提交回执见同目录commit.txt。
本轮没有新PCM传输；保留之前全部RX错误和原control总FAIL，goal继续未完成。

## 显式1440B固定池实现（待硬件）

前序dc4313b5。新增`--pcm-1440-pool`，仅显式PSK4M研究构建可选，默认关闭。
它只改变各层固定载荷数组的存储ABI；无线仍320B/10ms/60ms，公开TX/RX槽8/12、
原生credit2及队列槽数均不变，SSAP能力/配置也不扩大。不以加深队列掩盖当前RX或供给问题。

SDK在所有条件源码加入SOURCES后统一设置`WS63_AUDIO_PCM_1440_POOL=1`，防止只改core却让
app或原生队列继续按旧结构解释。主机CMake独立配置也对全部目标统一定义。
`audio_pool_capacity()`提供core实际编译容量，端点初始化核对头文件容量，单独STORAGE行
记录pool profile；构建器核对该字符串与getter反汇编的返回常量，默认值显式重设而不继承环境。
两板capture清单记录flag和容量，混合/缺失/伪布尔或与PSK不一致的选择在设备操作前拒绝。
公开TX/RX复制入口额外检查长度不超过固定容量，防止内部格式不一致时越界。

验证：

- `host-pool1440-20261104-r2`：141/141 ASan+UBSan组通过；默认
  `host-pool1440-default-20261104-r1`：140/140通过。
- 原生RX模型实际复制/排空12个1440B槽并拒绝1441B；真实对齐TX所有者在1532B块模型中
  装载1440B、保护相邻块、退休为UNCONFIRMED并恢复元数据；含MIC/容量不足回滚覆盖。
- 新大池模型通过真实公开提交复制、任务RX回调、数字消费、慢消费队列满和STOP取消，
  以及1440B周期/DLI重组和超时。其高格式直接注入**测试内部上下文**，正常CONFIGURE仍
  明确拒绝；不是正常协商或两板48k24应用交付。不得把这些回调模型计成硬件验收。
- r1的3个主机失败保留：新fixture漏设START的last_rx_us触发原1s看门狗；旧DLI边界和
  TX模型仍写死641/320。修正测试初始化/容量参数后通过，没有删除或放宽运行时看门狗。
- 26个profile工具测试、8个campaign工具测试通过；工具未访问设备。

两端SDK及随后默认640B回归构建成功，pool marker/getter一致：

| 镜像 | signed SHA256 |
|---|---|
| build-pool1440-node1-20261104-r1 | 9c546fd099f0c115c80dc09498ca4ffa3a791b074b5d62b052e2d2cad2fb6d53 |
| build-pool1440-node2-20261104-r1 | ef60e757fd269e20e1bdc6dd442ddf6fa2ce3db708b61dbe5da75efb64f4c02d |
| build-pool1440-default-node1-20261104-r1 | 83b0ebd2d9b02ddc140276b54ac30193cccb7b5a0cb306ca1adbbc1885dcf9f0 |

`stack-pool1440-node1-20261104-r1`所选OPEN驻留2624B不变；组件SRAM输入119364B。
相对dc4313b5的83364B，真实map增量为ws63_platform +16000B、ws63_native_iob +9600B、
audio_service_session +9600B、audio_pcm_endpoint +800B，合计36000B，吻合上表载荷数组。
只读/代码、Controller EM、堆和共享任务栈仍分账；不是整机预算或新运行峰值。

复现：

```
python3 tools/ws63_audio/test_host.py NEW --sanitize --pool-1440
TMPDIR="$PWD/artifacts/ws63-audio/native-start-milestone/tmp" python3 tools/ws63_audio/build_audio.py NEW \
  --control-node 1 --service-db --service-properties --service-config --service-channel \
  --pcm-session --pcm-secure --pcm-layout-capture --pcm-tx-align4 --parent-fresh-pair \
  --pcm-playout-tracking --pcm-duration-ms 3000 --parent-timeout-ms 2000 \
  --iob-open-lead-events 20 --startup-policy ready-gate --pcm-psk4m --pcm-1440-pool
```

node2只改--control-node，默认640B去掉--pcm-1440-pool。上述命令不烧录或复位。
源码/初次失败及修正后的主机结果、SDK/静态内存和工具测试保存于
`artifacts/ws63-audio/pool1440-evidence-20261104-r1/`，commit.txt定位实现。
本小里程碑提交后再对两板正常烧录大池候选，用原320B参数检查实际栈/回收，
不预写硬件成功，也不计1440B无线、低时延或AUTO完成。

## 大池首轮硬件：OPEN失败，未进入PCM

实现068ab978，两端应用包烧录/复位exit0：`flash-pool1440-{301,305}-20261104-r1`。
沿用G305/T301，`control-pool1440-20261104-r1`完整45s观察（精确值在campaign.json）。
源计划3s/320B/10ms，但实际两端submitted/received/consumed全部0；不能算大池PCM回归通过。
两端STORAGE均报1440、TX8/RX12、capability=unchanged；独立storage_pair_match=true。
该行在PCM BOOT之前，必须从已记录reset_offset窗口读取，不能从截断后的PCM slice搜索。

G305：END fault=-7，native_retired0；CHANNEL_BUILD_RETIRED全部尚未安装/调度/消耗安全身份。
PUBLICATION_GUARD checks0/stage0，PHY getter未执行成功（-3/default零值），因此没有定位到
发布guard，也不能把零值当成真实radio clock/PHY。具体STALE来源尚未定因。
T301：曾安装/调度成功，guard stage6、PHY mismatch0，随后随父链取消安全清理，END fault=-3。
子crypto attempted/installed/retired各1、live_failures1/first=-9原样保留，不改成安全通过。

两端FAULT_RETIRED的TXPD/缓冲/原生/公开队列0、REARM_POOLS credit2，最终parked；
G没有构造原生对象，不能把native_retired0改成“成功退休”。实际Host阶段峰G2936、T3096，
8192B栈、overflow0，只覆盖配置、失败OPEN及清理，没有稳态或高格式栈测量。
原control总FAIL保留，PHY/正常子生命周期窄检也保持false。

工具把“唯一reset/boot选择”和“成功子生命周期”分开：基础选择记录failure标志，
STORAGE只观察已报告容量；原campaign_child_epoch仍严格拒绝control FAIL/异常。
因此失败轮可记录容量而不能冒充PHY/PCM成功。29观测+12安全证据+4PHY工具测试通过。
本轮失败和工具增量证据见`artifacts/ws63-audio/pool1440-hardware-evidence-20261104-r1/`。

后续先定位构造前STALE。源码中还存在“先取now、再获取可能刷新的父参考、随后用旧now投影”
的竞态候选，需先模型复现；本轮没有足够直接时间快照证明它就是当前硬件失败原因。
不盲目重启重试、不放宽时间/父链准入，原生多SDU、高格式能力和AUTO继续未完成。

## 大池320B正常链路回归（9e7e24b2）

`control-parent-snapshot-20261104-r1`，G305/T301，45.181903s完整观察、3s PCM源。
两端烧录exit0，signed哈希见`native-channel-owner.txt`及构建清单。仍为加密4MHz/MCS10、
320B/10ms/60ms，池1440B、8TX/12RX、原生credit2，不是1440B无线或48k24验证。

| 接收端 | 正式回调 | 有效消费 | 内容/重复错误 | 原生RX错误 | 补零 |
|---|---:|---:|---:|---:|---:|
| G305 | 298 | 292 | 0/0 | 2 | 2 |
| T301 | 297 | 295 | 0/0 | 3 | 3 |

TX分别300/305，提交=装载=安全退休=Host取出，全部结果仍UNCONFIRMED；公开统计沿用
tx_error计数，不据此声称空口失败/成功。跨端计数差不是逐帧归因，T额外尾帧及停止丢弃
按分层账本报告。两端分层对账、STORAGE和PHY/安装/正常退休窄观察通过，原control总FAIL保留。
正常终止及父链退休，可观测原生/公开资源归零、credit2；不是异常回收/自动恢复验收。

OPEN快照：G entry2880129/observed2871411/sampled2880171us，T3180412/3174866/3180456us，
checks1/result0。均未覆盖“observed在entry后刷新”的竞态，因此不反证历史失败归因。
实际Host15阶段峰G3172/T3096，8192B、overflow0；覆盖本短轮正常配置/建链/启停，非完整安全峰。
本地最大RX到消费约60ms，未给跨端校准误差，不能据此判断100ms/30ms端到端指标。

原始UART、45s实际时长、未改写FAIL、独立`phy-storage-observation.json`和字段检查
`preflight-inspection.json`存于上述run；索引`parent-snapshot-hardware-evidence-20261104-r1/`。
命令沿用README的serial_flash.py/control_campaign.py，精确构建、板号、reset偏移及工具
版本在flash metadata和campaign.json；离线复核：

```
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/control-parent-snapshot-20261104-r1
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/parent-snapshot-hardware-evidence-20261104-r1/index.json
```

这是大池候选恢复旧载荷的窄回归；RX错误/补零、交付率、低时延、异常、角色交换、
高SDU、多SDU/组、真实AUTO与M0～M5剩余项继续未完成。提案层另有独立模型修复待提交，
本次硬件只运行9e7e24b2，不把后续工作区修改计入它。

## 提案层修复后的物理角色交换（dfab39dd）

`control-proposal-snapshot-swap-20261104-r1`，G301/T305，45.144224s观察含3s源，
仍为同一320B/10ms/60ms/加密4MHz研究配置、1440B池。两端应用烧录/reset exit0。
G/node1 signed `7a17857ee2c81fcfa2e25f75a4012935628c91f15de8a91eb2adc8ff7fcef76c`；
T/node2 signed `e8072a4bf44d97b394c741392911bcb87c7f10aff6f498c161f6c8922d3b0195`。

| 接收端 | 正式回调 | 有效消费 | 内容/重复错误 | 原生RX错误 | 补零 |
|---|---:|---:|---:|---:|---:|
| G301 | 299 | 293 | 0/0 | 1 | 1 |
| T305 | 300 | 299 | 0/0 | 0 | 0 |

两端TX提交/装载/退休/取出分别300/306，队列0、free2。SERVICE_CHANNEL_RETIRED所列
native/TX/RX/关联/在途/RX槽/TXPD/缓冲均0；本轮T发起正常终止并收到ACK，G收到终止。
子安全安装/活性/退休窄观察通过，不能替代完整安全生产者静止和异常恢复验收。
原总FAIL保留（包含TX未确认、历史低速profile检查和未覆盖完整安全等门槛）；独立PHY、
STORAGE、分层对账和preflight均通过，只报告各自范围，不改写原始control-result。
本轮多了提案层修复，不能与9e7e24b2角色交换数据混成“完全相同固件两角色”验收。

本地预检G entered3000458/observed2991299/sampled3000489us，T3300512/3294589/3300544us，
各checks1/result0；本轮entry到sample间隔31/32us，参考年龄9190/5955us。两端都未覆盖observed>entered。
这些是各板的本地观测，不是跨端校准、空口时间或旧失败定因。Host15阶段峰各3080/8192B，
overflow0，仅覆盖本正常短轮；新30ms、高SDU、复杂安全/异常峰值和M5均未通过。

`phy_evidence.py`新增独立`open_preflight`/`preflight_pair_pass`，复用公共严格行解析和
reset/子生命周期选择，核对同generation/epoch、uint范围、任务上下文及100ms参考龄界。
31观测+5PHY工具测试通过，覆盖缺失/重复/伪子系统/未来/陈旧/无执行/失败/身份不匹配。
缺行的历史记录仍标为不可用；原register判定和control判定均不变。前轮的新离线报告另存
`phy-storage-preflight-observation.json`，已索引的旧`phy-storage-observation.json`保持原字节。

复现沿用上节命令，将run换为本轮路径；工具只读日志，不访问设备。完整镜像、原始UART、
工具/文档快照与独立结果索引：`proposal-snapshot-hardware-evidence-20261104-r1/`。
后续先补大SDU路径和逐PDU组内计数/期限，不把本短测变成1440B/48k24/AUTO/时延通过。
