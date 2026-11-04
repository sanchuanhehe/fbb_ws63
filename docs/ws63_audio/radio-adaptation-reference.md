# 无线参数配置与自适应调度：证据与工程工作包

> 2026-11-04补查：已独立复现3322/3372控制器组字段转换、方向取整及成员跨度算法，
> 保存此前未落盘的3372反汇编；Host组单位250us已确认。旧文“字段/时间单位待查”
> 仅保留给尚未核实的字段、策略计时器及运行生效，不再涵盖这两个版本的组周期。
> 完整D/I/S/U及静态表、WS63实施缺口见[双向时隙预算](radio-slot-budget.md)。

> 2026-11-04 范围更新：用户批准的 [4MHz业务自适应方案](ws63-4mhz-adaptive-pcm-plan.md)
> 将业务驱动初选及运行中切换提升为主目标，48kHz/24bit双声道双向加密，数字时延30ms目标。
> 以下11月2日优先级与320B/60ms是历史上下文；保留为回归，不再代表最终目标。
> 最新实现、证据与未完成项见 [P0/P1进展](adaptive-pcm-progress.md)。


2026-11-02，基线提交 `1dbd960b7`。本工作包纳入当前 **ACTIVE 的 WS63 PCM M0～M5 goal**。
顺序为证据/边界 → 固定组合 → 正常更新事务 → 自动策略；完整自适应不阻塞当前
PCM 持续供给、异常回收、恢复、安全与普通 SLE 修复。保持 16kHz/LE16/mono、
320B/10ms、每方向 100 SDU/s、60ms RX 目标缓存、两个原生 credit。
不增加编解码、真实音频 HAL 或多设备拓扑，不改变 M0～M5 的验收门槛。

## 版本、复现与证据强度

工程根为 `/home/sanchuanhehe/Documents/hispark/fbb_ws63`，以下路径相对该目录。
本轮为只读参考审计，没有新固件、烧录、复位或无线配置变化。
已读取原 `artifacts/hi3322-audio-reference-jv8358sr/README.md`、manifest 和
PCM_FINDINGS；不重新做已完成的 178 对象全库分析。

正式增量工具：`tools/ws63_audio/audit_radio_reference.py`，复用既有哈希、
版本常量、工具链定位和 repository_state。输出
`artifacts/ws63-audio/radio-reference-20261102-r2/` 保存命令、原库/源码/工具哈希、
13 个完整对象及反汇编、数据重定位、段/原始数据和本地标准文本。
Hi3322 的 5 个对象与原保存对象逐字节核对。Hi3372 TX/RX 两个目录独立核验，
同字节库只拆一次。`r1` 使用 LLVM 读取 WS63 扩展指令出现 unknown，保留历史；
`r2` 改用 WS63 自带 GNU 工具，不能用 r1 的未知指令推导寄存器语义。

| 原库/版本 | SHA-256 |
|---|---|
| Hi3322 `hs-fbb/src/protocol/bt/host/service/sle_service/diting-community/libsle_service.a` | `c70a98652b0a72c2b97784f7f1e03e8e46c39c8be986ee82933bcbde90d478ab` |
| Hi3372 `headset/interim_binary/socmn2/libs/bluetooth/bth/demo_bmic_tx/liblivemic_service.a`，RX 同字节 | `6e894cc8a4e9a2e2fbb5e81bce9880eef094f4a1effdca8eb2c50b14b411a49c` |
| 同目录 `libsle_service.a`，RX 同字节 | `cb8a73d394ad5ac1887560516f8ca447db61ebcc5a8e4fbe4b14f8d4afd01e7d` |
| WS63 `libbgtp.a` | `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f` |
| WS63 `libbth_gle.a`，本轮仅核验版本 | `b7f381bef8098e6acdd881c040a7c391afc8b7010c5bcafb6bc43be6a6279fc0` |

Hi3322 Host、完成/credit、五档成员表和既有 PCM 能力审计复用
`hi3322-reference.md`，不把本次未重新拆取的 Host 对象算进 13 个对象。
未检查其他 Hi3372 demo 的实际二进制、链接 ELF 或运行配置。
选定 `config.py` 的 demo_bmic_rx/tx 条目分别定义 `MELODY_DEMO_BMIC_RX/TX`、
`SUPPORT_LIVEMIC_SERVICE`；这只证明配置源意图，不证明某台设备运行该构建。

证据分级：**D 直接证据**（源码、字节、符号、重定位、标准字段）；
**I 反汇编推导**（条件、数据流）；**S 设计选择**；**U 未知/未验证**。
提取成功只是可复核性检查，D/I 均不是参考芯片或 WS63 硬件验收。
参考源码保留原版权，不移植其私有 ABI 或宣称已恢复完整算法。

## 本轮独立复核

1. **D/I，WS63 入口边界**：公开 `sle_connection_manager.h:917/940` 声明
   `sle_set_phy_param` / `sle_set_mcs`。`lm_gle_acb_srv_phy_update.c.obj` 中
   `lm_gle_hci_set_mcs_act+0x0c/+0x1c` 分别调用 ACB check/set，+0x2e 报命令完成。
   `evt_task_gle_imb.c.obj::evt_task_gle_imb_config_mcs` 是非空函数：+0x26 调
   tx_rate_convert_by_mcs，+0x48 调 tx_polar_r_convert_by_mcs，并写 SED 字段。
   **不能**把 ACB 或 IMB 路径当作 IOB 生效证据；也不能把当前适配未接入写成芯片无能力。
2. **D/I，Hi3322 容量与更新**：`ssf_autorate_calculate.c.obj` 的
   `ssf_autorate_phy_can_carry+0x08` 查最大可承载码率，+0x10/+0x14 比较并返回
   `max >= requested`。`ssf_autorate_process.c.obj::ssf_autorate_try_change_phy`
   +0x04/+0x10 检查处理/本地状态，+0x30 比较当前/目标，+0x3e 检查容量，
   +0x48 再检查方向条件，+0x58 转入 update。`ssf_autorate_update_phy+0x86`
   调 subprocess；成功分支 +0xdc 设置本地等待状态，错误分支释放临时成员信息。
   `subprocess_iso.c.obj::subprocess_iso_phy_update_process+0x18` 转
   `sle_iso_update_member_label`。完成处理符号/对象已保留，但所有拒绝、超时、回退
   尚未闭环审计。五个 30B 成员配置不是五个 MCS；字段单位、完整生效路径继续待查。
3. **D/I，Hi3372 策略线索**：`bs_autorate.c.obj::bs_autorate_param_update`
   +0x1c/+0x26/+0x30 检查 processing/enable/ISO action；+0x8a 查询档位 RSSI 门限；
   +0x16a…0x192 累加一类质量计数并清另一类，+0x1ca/+0x1d6 比较门限，
   +0x1f2/+0x214 查上下档。配套 XML 的 error/missed/RSSI、good/bad counts、
   unstable 描述与该控制流相符。`bs_autorate_phy_can_carry+0x08…0x14` 同样比较
   容量。计数更新和门限支持迟滞设计参考，但采样周期、所有输入偏移的精确含义、
   时间单位及真实防振荡效果仍 U，不复制其门限数值。
4. **D，Hi3372 应用接线**：`ux_bs_sle.c:853…869` 复制 rate 到消息并
   `ux_api_fwk_push_mail`；`audio_service_table.c:29` 将事件映射到音频活动，
   `audio_service.c:269…305` 执行设置再确认。`ux_api_audio_setting.c:606…630`
   调的是 **AudioStreamSetBitRate**，不是采样率设置。
   `ux_bs_autorate.c:42…52`：BMIC 分支回 `bs_reply_audio_rate_change_request`；
   DONGLE/SOUNDBAR 才回 `bs_autorate_reply_rate_change_request`；其余分支直接返回
   success，不能据此认定完成协议确认。`ux_bs_sle.c:957` 仅在 **1R2T** 分支配置
   autorate。队列失败、设置失败可直接记录并返回；源码还有请求入队前更新本地
   autorate_level 的动作，因此该字段不能直接当成已生效状态。未证明所有失败出口回滚。
5. **D/I，PCM 边界**：两套 `ssf_as_util.c.obj::ssf_as_get_codec_payload_len`
   都在 codec=0 时返回 `0x80006003`；Hi3372 +0x1c…0x20 对支持的1/2/255写24。
   这是能力编码长度，不是最大 SDU。原始 ISO 接口存在不等于 PCM 服务已经完备。
6. **D/U，同步接口**：`sync_struct.h:30…46` 的 auto_speed_sync、PCM in/out
   samples、dma_count/ts、expected_ts 和延迟字段可作为接口分层参考；未取得算法、
   实际调用时序、精度/ASRC 或端到端延迟证明。保留纯数字端点范围。

Hi3322 五个 Controller XML 的 label_id/update_instant、G→T/T→G MCS、
subevent、PHY/pilot、rx_win/clkoff、anchor 修正只作为 **D 模板字段 / U 运行行为**。
后续必须与对应库/ROM 调用链关联，不把模板输出当作真机日志。

## 标准 → 参考实现 → WS63 能力矩阵

标准来自本地 `opensparklink/sparklink-standards` 原 PDF（路径/哈希见 result.json）：
T/XS10002-2025 V2.2.0 与 T/XS30003-2025 V1.1.0；不是故事图解或其他版本的推断。
实施位置前缀为 `src/application/ws63/ws63_audio/`。

| 标准要求/关注面 | Hi3322 | Hi3372 | WS63 本机边界与当前实现 | 实际验证/缺口 |
|---|---|---|---|---|
| 10002 §6.2、6.4、6.10.5表22：PHY/帧型、导频、MCS与编码；改变编码须重算占用 | D/I member label + XML 字段；单位不能移植 | D/I bs_autorate 容量与目标 PHY | D ACB MCS 和 IMB config 存在；S `audio_iob_gfsk_airtime` 仅GFSK，无PSK/FEC模型；native translate 仅1MHz/无导频/CRC24 | 固定组合已有PCM结果；IOB MCS动态生效、加密/编码组合 U |
| 10002 §6.5.2.2、§7.3.2.37…39：双向参数、事件组/子事件、机会与时间预算 | D XML区分mcs_g2t/t2g，五档含多字段 | D 当前/目标档位与容量比较 | `audio_iob_wire/plan` 分两方向检查；原生适配限定共用PID/CRC、G先发、125μs间隙、new_packets=1、flush=1 | 双向320B已有正式回调；一般独立方向配置/新增重传组合未开放 |
| 10002 §7.3.2.40/.41：参数标签更新请求/指示、真正生效时刻 | I subprocess→update_member_label，XML更新状态机 | I update/finish，D应用请求/确认 | `audio_iob_wire` 已编解码0x25(3B)/0x26(9B)；**没有完整运行期事务**。父连接参数更新是另一条ACB过程 | 不能把报文模型、ACB API或表写入算作IOB切换；双方即时一致性/回退 U |
| 期限、flush、停止引用及资源退休分离 | I TXDONE与FLUSH路径共同回收；见旧审计 | D 有interrupt_finish；资源闭环仍U | `ws63_native_tx`、Host取完成与公开完成；TX未知保持UNCONFIRMED | 已有资源对账与bit13观测；未知空口状态不是ACK，不妨碍安全退休归还credit |
| 30003 §11.1：PCM能力、配置与码流；码率与容量协调 | I selected service拒绝codec0；容量检查不是PCM服务 | 同左；应用设置编码码率 | `audio_service_wire`/properties/config承担PCM；256kbps/方向固定 | 320B基线已传；640B/20ms实际无线重配置未完成，不接受偷偷降为64/128kbps |
| 10002事件参考 + 数字消费时间映射 | D XML rx_win/clkoff/anchor；算法U | D sync_struct接口，算法U | `audio_radio_reference`、native sync、公开RX/数字sink；ISR有界复制，任务回调 | 本地延迟可测；跨端校准误差上界、≤100ms及完整漂移控制未完成 |

注意：§7.3.2.41 的参考时隙是**使用旧参数的最后一个事件组起点**，还需加入
当前时隙单位的组起始偏移才得到真正生效时刻。不能直接把该字段当新 anchor，
也不能把 WS63 的125μs套到 Hi3322/Hi3372 Host/HCI 字段。更新请求选已交互的 label；
不虚构一个通用“更新响应”报文，接受/拒绝必须依选定标准状态机和已验证协议入口落地。

## 分步落地与出口

### R0：证据和能力边界（本次静态里程碑）

保留上述版本/函数/偏移/条件和未知项。接口存在、Controller有实现、PCM开放、
硬件通过分栏记录。已确认缺的是当前 PCM 的运行期参数更新事务和自动策略；
未证明参考芯片全部失败出口，也未证明 WS63 的其他无线组合无硬件能力。
R0不关闭M0～M5任一里程碑。

### R1：固定组合准入与两板验证（待完成）

先维护现有组合，不通过放宽 mask 或改能力声明开放新组合。复用
`core/audio_iob_airtime.c`、`audio_iob_plan.c` 和 `platform/ws63_native_iob_start.c`：
GFSK模型包括10μs前导、32bit同步、40bit控制、完整PHY数据/MIC和CRC；
它能计算1/2/4MHz，**当前原生适配只开放1MHz**，拒绝保护链路，尚无加密准入。
max_offset含gap，帧预算必须减gap；双方offset相加检查事件跨度；父连接窗口检查
不能用整个组周期的总和代替（20ms组内两个10ms父事件仍可能冲突）。

每个候选固定profile保存：版本/字段原值/单位证据、两方向完整SDU/PDU/头/MIC/CRC、
FEC尾/填充/导频、组周期/事件数/发送与重传机会、反馈、父占用、guard、deadline，
以及credit/队列/CPU/ISR与任务处理预算。容量未知时明确拒绝；不得用名义PHY速率
乘周期代替编码后airtime，也不能认为增加NSE必然增加新SDU容量。
新增组合按同一源码构建两端，交换角色，测正式应用内容、按期限交付、资源/普通SLE；
保存固定基线对照。640B/20ms优先走现有父链更新主线，不等待自动策略。

### R2：正常更新事务（待完成）

分清父连接周期更新、IOB label切换、ACB PHY/MCS设置三种过程。先完成当前
`parent-parameter-abi.txt` 的生命周期闭环，再接入IOB标签事务。
协议提议/能力和容量复核 → 对端接受或明确拒绝 → 约定生效时刻 → 双方切换 →
实际完成/失败。每次请求具有本地操作序号和会话代次；线上格式保持标准。
未完成请求不能接受重叠更新。完成通知须与实际新鲜时钟/参数观测一致。

对超时/取消/迟到、父链断开、对端复位、错过instant、切换失败分别记录出口。
停止新提交，处理尚未下交数据，等待旧TXPD/缓冲安全退休，排空旧RX/重组/任务与回调，
资源对账后才允许新代次。无法确认引用静止时保留资源并FAULTED；不能强清计数。
回退也要有可观察的双方协议结果；对端状态未知则重建，不能本地改回并报告回退成功。
不使用调试器写两端anchor、直接寄存器修改或伪成功替代协议过程。

### R3：自动策略（R1/R2后，待完成）

策略只选择已验证、能承载完整双向PCM的固定profile。指标包含按期交付/迟到/丢失、
**已确认**空口统计、RSSI、队列/供给空洞、credit等待、时钟误差；UNCONFIRMED不算ACK。
使用升级/降级累计、不同门限、最短保持时间、切换禁止状态和失败回退；先以离线回放
检查决策，再接正常事务，不单凭RSSI触发。未校准、恢复中、资源未静止、控制事务冲突
或候选容量不足时禁止切换。PCM格式保持固定；不足则拒绝、正式重新协商或期限丢弃。

每次决策记录输入窗口/有效性、旧新profile、原因、请求/参考instant/实际生效时刻、
时钟转换误差、失败/取消/回退及业务影响。固定和动态结果分开；覆盖双向/角色交换、
切换边界、超时/回退、停止重启、回收、普通SLE。不得增加credit/队列/缓存掩盖失败。
ISR仍有界、应用仍在任务；跨端延迟写清PCM生成→数字消费及校准误差。

## 当前验证与未完成边界

复现（NEW为尚不存在的目录名）：

```sh
python3 tools/ws63_audio/audit_radio_reference.py NEW
python3 tools/ws63_audio/test_radio_reference.py
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/radio-reference-20261102-r2/evidence-index.json
```

本轮7个archive路径版本核验、13对象提取/源码/标准留档成功；4个负例/保护测试通过
（改坏库、改坏保留对象、缺失源码、拒绝覆盖旧证据）。独立文件哈希复核见
`radio-reference-20261102-r2/verification.json`：129/129 文件匹配。未运行SDK构建或硬件试验。
提交号用 `git log -1 --format=%H -- docs/ws63_audio/radio-adaptation-reference.md` 查询。

沿用实际已装固件 bfa122546、结果提交1dbd960b7：G305/T301正常60s正式RX5999/6000，
G补零1，最终池归零/credit2；选定HCI定时器未触发。此前一小时有补零/拒绝，原FAIL保留。
这些不是动态参数/新无线组合证据；固件SHA、原始UART、复现命令见
`parent-parameter-abi.txt`、`sustained-pcm.txt`及其evidence索引。
当前20ms父链更新、640B、加密、安全、完整SLE、校准时延、角色交换1h/24h、
1000启停/100故障等未通过项目继续未完成。没有参考芯片硬件或第三方互通结果。
