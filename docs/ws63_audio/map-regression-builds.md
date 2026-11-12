# Map修复后的SLE与320B构建准备

2026-11-13，组件源码ba794e00，接续49be82bc。空ISO交替矩阵仍在运行，本次只
构建，不复位/烧录或改变该矩阵。无C/H/component改动，既有无关文件继续不触碰。

新增正式配置tools/ws63_audio/configs/pcm320-baseline.json，完整复用此前
build-llcp-token-pcm320-node1-20261108-r1/driver-command.json的业务参数，记录该
driver SHA及原manifest base2e82f64a。保留16kHz/LE16单声道320B/10ms、60ms缓存、
名义3000ms源、ready-gate、lead20及父超时5000ms。原构建的base并不代表其全部
dirty源码，本次实际使用315项当前组件输入，不以旧commit代替源快照。

60ms是原320B控制档，不替代已批准的低缓存/低时延目标；有限3s源也不替代持续
运行或M5长测。本阶段不同时改无线、缓存、r1/2ms或credit；不采用48k/1440B压力
配置。配置本身只有参数，不授予20ms/5ms、AUTO、安全或真实音频能力。

四份SDK均exit0，构建清单逐文件SHA核验通过，315项C/H/CMake/component与当前
源码、此前410/411模型输入一致。两PCM argv逐项匹配新配置；manifest核对实际
采样格式、320B/10000us、cache60、duration3000和clock-retry版本1。两普通SLE
构建没有PCM/service-channel启用，不将编译成功写成硬件SLE回归通过。

| 构建 | 签名镜像SHA256 |
|---|---|
| build-open-clock-retry-ssap-node1-20261113-r1 | bb0c9e4d5d28b176a25fe20abd223280d86bf85bf5723570d5d6e42f42861102 |
| build-open-clock-retry-ssap-node2-20261113-r1 | 77e1379c47c7e276f75c7d7ce23e3c3cf4cc4df674c3ba79664c0cfbfd9487cf |
| build-map-pcm320-node1-20261113-r1 | e80f2ca17baa0902f7a442eec2eb93f59fc756385c236c7d6ebbf6d631830f1c |
| build-map-pcm320-node2-20261113-r1 | 5febaf978f74659cc11a45d3ab04b0d02bcf38be506ca2439267fcc9a8e7cf5c |

复用configs/README.md的JSON命令，PCM使用pcm320-baseline.json的arguments；普通
SLE使用sle-control.json的arguments与ssap variant。build_audio仅构建/保存artifact，
serial_flash会写应用并复位，control_campaign会复位/采集。精确argv/cwd、固件、
ELF/map/哈希、source/tools快照和结果在各构建目录及
artifacts/ws63-audio/map-regression-build-preparation-20261113-r1.json；汇总完整性
索引为map-regression-build-evidence-20261113-r1。临时编排在/tmp并归档，正式工具
与配置/说明入Git。

此里程碑无上述四固件的硬件结果。先完成当前map空ISO门槛，再运行原320B正式
应用回调和序号/内容校验，分别报告交付、消费、资源及UNKNOWN；随后普通SLE
回归。未执行的安全/恢复/长测和全部M0～M5项目继续开放。

## 28d55026后两角色正式PCM实测：均保留FAIL

空ISO20轮门槛通过、整组独立复核并提交后，才烧录以上两PCM镜像；先G301/T305，
再交换G305/T301。各45s完整窗口，精确签名SHA/flash exit/reset exit均匹配；没有
缓存、r1/2ms、credit、PHY/时隙、lead、载荷或验收判据变更。目录为
control-map-pcm320-g301-20261113-r1和g305-r1。两轮原control及独立完整map观察均FAIL。

### G301/T305：正式载荷通过，RELEASE及完整证据失败

| 板端 | 公开提交 | 原生装载/安全退休/取回 | 正式有效RX | 数字消费 | 内容错误/重复 | END fault |
|---|---:|---:|---:|---:|---:|---:|
| G301 | 300 | 300/300/300 | 299 | 293 | 0/0 | -8 |
| T305 | 304 | 304/304/304 | 300 | 297 | 0/0 | 0 |

正式应用回调合计599帧/191680B，均经received_inner的句柄/代次/VALID状态/320B长度
及完整斜坡模式校验后计数；不是诊断快照载荷。数字消费590帧，补零0。T305导出
四个完整320B CRC样本，原独立校验通过；G301故障路径未导出其样本，不能补造四
个CRC见证或宣称离线逐帧复核了全部载荷。原control的callback完整性门槛不改。

两端native RX错误/overflow/invalid/stale0。G源programmed300，对端native queued300；
T源programmed304，对端native queued304。它是本次一PDU/SDU基线的聚合数相等，不是
逐SDU或空口零丢包证明。G的service seen304=pushed299+stopped5；这5个不能算无线
丢包。T公开回调300=consume297+cancel_after3；G回调299→consume293的6帧缺少
公开释放明细，暂不能全部归为STOP取消或逐帧结案。零填充不计接收成功。

604个TX均已安全取回，queued/inflight/DONE0、credit2；END的sent0/tx_error604
沿用旧计数名，本机backend能力仍UNCONFIRMED，不能叫604次空口失败或推断对端
没收到。原pcm_tx_success仍FAIL，未为通过修改验收器。原生/组件资源账归零，
G的控制收尾不完整；不把这些局部池账当完整Host/SM/heap生命周期通过。

G确切故障是EVENT type3/op5(RELEASE)/TIMEOUT，已正常STOP/原生退休后缺最终
RELEASE成功；不是因“RX少于300”直接判故障。源码正常CLOSED分支先同步执行
retired_detail_report，再到ws63_native_ssap_respond；T的最终SERVICE_MEDIA_REPLY
也出现在大量退休输出之后。这支持优先隔离后延报告，但本轮没有报告前后TCXO，
不能量化所有TIMEOUT都由打印造成。不能延长2s保护期限或把响应提交当实际发出。
已有pcm-cold-control依赖整个secure/timed-restart配置，不能为本基线“只改打印”而
连带启用一串无关参数；后续复用其实际SSAP空闲/释放门禁，单独处理报告出口。

plan/首event身份及首live相同；两端父history latest5/count4/truncated1，完整观察
只因parent_history_complete_at_retirement失败。首8实际行仍保留，不能据此删除
truncated检查或将完整map判据改PASS。后续应保留所需初始/事件转换证据，原四槽
工作history与长期观察需求分开，不扩大PCM池/credit或编造丢失的transition。

T SOURCE_RUN实际首末6157449→9187398us，跨度3029949us，304帧；G首末记录未导出，
只有配置3000ms和提交300帧，不能确认其实际源持续时间。45s是观察窗口。所有已
消费时间质量unverified，local_max60891/61078us不构成源生成→消费E2E指标；无新
逻辑分析仪校准/误差界/物理时延或抖动验收，不能用该数字证明100ms或低时延目标。

### G305/T301：更早的ENABLE超时，尚无PCM

两端EVENT type3/op2(ENABLE)/TIMEOUT，提交/接收/消费均0，没有READY/首事件live；
正式CHANNEL_BUILD_RETIRED显示epoch0、installed/scheduled/retained/crypto0。REARM
端点池均归零、credit2并停放。这轮不能称为PCM内容/传输成功，也未完成软件自动恢复。

采集终态后仅作一次halt/cache同步/AP1静态区导出/resume/板，无reset/flash或固件
函数调用，均exit0且恢复running。map-pcm320-postmortem-g305-20261113-r1保存原
SRAM/精确ELF离线解码。native owner未构造，但LLCP binding已经清零，因此其
timeline0不能证明等待时无图、timeline记录损坏或从未发送LLCP。原因保持UNKNOWN；
下一安全边界在故障入口、LLCP close之前保存有界准入/父map原因，不能倒填状态。

两轮原结果只读重算对象一致、SHA不变。现有控制/map/PCM分层解析复用，汇总在
map-pcm320-hardware-analysis-r1.json；临时聚合/诊断编排放/tmp并归档，只调用已有
正式解析器。复核原判据可用analyze_control.py RUN --read-only和
channel_map_evidence.py RUN（只读，预期继续FAIL）。完整证据索引为
map-pcm320-hardware-evidence-20261113-r1，包含两签名镜像引用、烧录/UART/原结果/
独立分析、诊断及命令。没有把599有效回调写成整个PCM工程通过。

后续优先：ENABLE失败前的map/控制准入证据与真实初始map接入；退休打印移出
RELEASE关键路径；有界长期map证据。分开验证，保持本轮基线/旧FAIL；正式PCM角色
交换、持续供给/同步/恢复、安全、普通SLE硬件和长测等原M0～M5项目仍未完成。
