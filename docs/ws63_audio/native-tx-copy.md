# 原生 TX 复制与供给预算

## 2026-12-14　G305／T301 按发送方向核账与 Host 等待分段

复用 12 月 9 日的 A 轮 `control-rx-retention-t301-20261209` 和 B 轮 `control-prepared-capacity-t301-20261209`。B 只换了 T301 的容量检查候选 `ab120323`，已回退。两轮原判均为 **FAIL**。两板都缺完整的周期链和图证据，B 的 T301 还保留 `normal_control`、`formal_delivery` 失败。本次仅离线复核，未增加板测或 RF 采样。

从仓库根执行 `bash artifacts/ws63-audio/periodic-rx-wait-20261214/commands.sh`。同目录 `evidence.sha256` 的 SHA-256 为 `941db1e63949082b64339df63bc34a251005a6cd931c1a32668560f05bca1795`。重放依赖旧 campaign 记录的本机构建路径。先核对 75 项文件哈希，再用封存的等待分析器和 A 轮原有读取程序复核复位边界、构建清单、UART 与两份历史 `control-result.json` 的解析内容。新生成的摘要和逐代数据分别与 `replay.log`、`result.json` 逐字节比对。历史文件保持原样。

### 两次 START 分段核对后求和

源跨度按发送板每代末帧减首帧，单位为秒，排除 STOP 间隔。原生受理、发送描述符编程、归还和收集的总数在各板各轮相等，退休后两个槽空闲，credit 回到 2。`差额` 为发送板原生受理减对端 RX push 尝试，双方缺逐包对应关系，无法据此统计空口丢包。补零是接收端播放计数，不参与回调差额分解。

| 轮次和方向 | 两段实际源跨度 | 生成 | TX 过期 | 原生受理 | 差额 | 对端 push | 迟准入 | 迟分派 | 正式回调 | 有效消费 | 补零 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A G305 → T301 | 29.989845／29.989959 | 6000 | 290 | 5709 | 35 | 5674 | 54 | 0 | 5619 | 5619 | 378 |
| B G305 → T301 | 29.990312／29.989870 | 5999 | 261 | 5738 | 67 | 5671 | 104 | 0 | 5566 | 5565 | 432 |
| A T301 → G305 | 30.029929／30.029915 | 5979 | 829 | 5149 | 50 | 5099 | 155 | 1 | 4943 | 4943 | 1055 |
| B T301 → G305 | 30.019956／30.019988 | 5933 | 1345 | 4586 | 75 | 4511 | 199 | 2 | 4310 | 4310 | 1680 |

- **G305 → T301** 的 B 轮原生受理多 29 次，含 A 轮一次 `clock_sample` 拒绝消失的差异。差额增 32，迟准入增 50，两轮另各有一次 `push_other`，正式回调净少 53。B 第二代有一次回调后播放过期，有效消费净少 54。
- **T301 → G305** 的 B 轮生成少 46 次，本地 TX 过期多 516 次，另有一次 BUSY。两轮第一代生成都比 TX 尝试多 1 次，保留为计数差。原生受理净少 563 次，再计入差额增 25、迟准入增 44、迟分派增 1，正式回调净少 633。这是两轮计数分解，无法单独归因给容量检查改动。

### 已入队到 Host 取出

每板每轮只留前四条失败，其中还可能有其他失败类型。两轮共 512 次迟准入，仅 13 条有匹配的 `R1_RX_CHAIN`，其余 499 次缺少分段记录。表中分母为该接收板当代全部迟准入次数。第二代没有可用样本。时间均来自接收板本地墙钟，含抢占和 IRQ，目标取自该条 r1 条件投影。

| 接收板 | 第一代 | 第二代 | 前一 post 已退出 | 与前一 post 尾部重叠 | 同一 post | 缺证 | 冲突 |
|---|---:|---:|---:|---:|---:|---:|---:|
| A T301 | 4/19 | 0/35 | 2 | 1 | 1 | 0 | 0 |
| B T301 | 4/48 | 0/56 | 2 | 2 | 0 | 0 | 0 |
| A G305 | 3/75 | 0/80 | 0 | 0 | 0 | 3 | 0 |
| B G305 | 2/145 | 0/54 | 0 | 0 | 0 | 2 | 0 |

T301 八条均在目标前完成 RX 入队，Host 取出时已晚 1694–2965 µs。A 组号 266、414 和 B 组号 173、286 的前一 post 在 RX 入队结束前 500–524 µs 退出。从 RX 入队结束到取出该帧的 post 开始投递相隔 3711–4893 µs，投递开始到 Host 入口 161–187 µs，入口到取出 181–198 µs。另三条 A 119、B 165、214 的发布区间在前一 post 的 flush 返回后、退出前。A 120 在同一 post 内发布和取出。G305 五条均缺前一 post 的入口，保留缺证。其中 B 60 取出时尚早 229 µs，投影耗时 364 µs，首个已越过目标的留存点是投影结束。样本不能代表其余错失，也没有证明某次 RX 触发了对应 post。

下一项最小判别条件是给同一父连接、流代次、RX epoch、组号和槽的发布记录补一条可追溯的唤醒记录。在现有留存上限内，将首次处理该 RX 的 dirty／pending 状态、`ws63_native_work_kick()` 合并或新投递结果与实际取帧的 post 编号相连。这样才能区分投递前尚未处理、合并到旧任务和投递后排队。缺唯一身份时继续列为缺证，不按相邻时间认领。

## 2026-12-09：在标准周期准备路径合并容量检查

实板 `control-rx-retention-t301-20261209` 上，T301 两段源共有 829 次 TX 本地过期。第一段选窗／发布分别为 60／122，第二段为 221／426。第二段保留的发布样本 ticket 3010、3095、3096 在选窗完成后尚有 1104、368、244 µs，原生提交入口却分别晚于原截止 741、579、626 µs。该三次均未复制或发布。日志测的是本地墙钟，缺少对应 IRQ 区间，无法定位该段全部等待的来源。既有接收窗口、交付质量和时延结论沿用原报告。

`ws63_service_tx_prepare_periodic_view()` 仅对准备好的 320 B 单 PDU 标准周期帧声明 323 B 原生容量要求。它在现有 `ws63_tx_input_freeze()` 元数据锁下检查两个原生槽、暂停、credit 和配置容量，省去此前同一提交的独立容量锁和 owner 查询。服务层仍先建立私有租约，原生拒绝则撤销。撤销释放租约槽，租约序号保持单调。最终拥有者的 live、安全、槽和复制／发布截止复核继续在原锁内。普通非准备入口、FIFO、双片、原 `input-single-lock` 和全发布外层 IRQ 对照继续使用原先容量入口。协议和 PCM 长度、目标窗口、r1、2 ms 门槛、缓存、PHY 和 credit 数未修改。

可用 `tools/ws63_audio/source_distribution_evidence.py` 对原版及候选重复核对选窗／发布次数、实际有效回调、补零、取消和安全退休。原版复核在 `artifacts/ws63-audio/tx-collection-recovery-20261209/retention-tx-baseline.json`。实际 C 回归 `prepared_sdu_capacity_freeze_and_fresh_cutoff` 按容量不足、元数据锁退出后恰逢选窗过期、正常复制和真实 owner 退休对账。夹具提供时钟、配对安全和 Controller 资源；硬件调度收益需要独立实测。

项目磁盘复现通过 1767 项 ASan／UBSan 主机测试、1973 项工具测试和 T301 SDK 构建，首轮 `/tmp` 配额失败日志留存。复现入口为 `python3 tools/ws63_audio/test_host.py host-prepared-capacity-disk-20261209 --sanitize` 和证据目录的 `sdk-driver-disk-command.json`。候选 `build-prepared-capacity-t301-20261209-disk` 的签名应用 SHA-256 为 `701a806d397abca54ae3bab1a01614bc262b3323bb571ca8a6f99be7077f5944`。1293 项构建文件哈希、最终 ELF 的容量函数调用边界及两板采集配置的离线准入均通过。本节为软件和构建证据，实板结果单列。

### G305／T301 一轮实板结果

候选为 `ab120323`，仅替换 T301，G305 沿用基线应用。两板写前整区逐字节匹配既有应用，T301 `[0x230000,0x3e4000)` 写后实读 1,785,856 B，SHA-256 `a53b5281c68135d3534e2b3c7db997bfa7c7dd6d942a008b82f502d94b3369b6`。固定一轮，无追加轮次、无在流 AP1 或 RF。观察窗 115.074 秒。按板端真实生成时刻，G305 源运行 29.990312／29.989870 秒，T301 为 30.019956／30.019988 秒。

| 方向或指标 | 原轮 | 候选轮 |
|---|---:|---:|
| G305 → T301 正式应用回调／源生成 | 5619／6000 | 5566／5999 |
| T301 → G305 正式应用回调／源生成 | 4943／5979 | 4310／5933 |
| T301 本地 TX 过期 | 829 | 1345 |
| G305 本地 TX 过期 | 290 | 261 |

T301 第一段有一次非过期 BUSY，466 次过期只能约束为选窗 180–181、发布 285–286。第二段明确为选窗 380、发布 499。G305 消费 4310、补零 1680，T301 消费 5565、补零 432，另有 1 帧正式交付后播放过期。16 个回调内容抽样的 CRC 均匹配，端点记录的坏帧与重复均为零。两端原生 TX 安全退休、credit 均恢复到 2，观察到 T 端终止 ACK 与 G 端终止接收，最终资源静止。原交付判据失败，首事件身份和图一致，但前八个事件的完整图证据判据仍失败。端到端时钟未校准。

T301 第二段有三个通过软件选窗后、复制前被拒的有界发布样本。表中时刻以各自中间截止为零，来自同一个本地时钟。

| ticket | 选窗完成 µs | IRQ47 区间 µs | 原生入口 µs | 队列头观察 |
|---|---:|---:|---:|---|
| 2967 | −333 | −280…+248 | +546 | 入口 ready，类型 5，记录回调指针对应 `evt_prog_start_isr` |
| 2976 | −492 | −348…+205 | +528 | 入口未见 ready，索引随后改变 |
| 2978 | −416 | −271…+266 | +544 | 入口未见 ready，索引随后改变 |

实际 ELF 将 IRQ47 的处理入口映射到 `dts_osal_gle_isr`。这三次外层中断均跨截止点，均在复制前拒绝。队列采样不能证明每个回调的耗时、该次唯一分派或整轮过期的共同原因。T301 现有 `IOB_UPDATE_COST` 只有事件 44、81 两条，均早于三次晚帧，不能用来分摊其内部耗时。单轮 G 侧也有变化，无法将交付差额归因于容量检查改动。当前没有证据支持保留合并路径作为默认实现，主线源码已恢复原容量入口。接续应对同一 ticket 核对 IRQ47 内部真实分派与前后可运行时段，尤其区分已就绪的 program-start 与入口无 ready 头的样本。

原始 UART 在 `artifacts/ws63-audio/control-prepared-capacity-t301-20261209/`。`artifacts/ws63-audio/tx-collection-recovery-20261209/` 保存冻结 `plan.json`、`run-one.py`、构建及烧录回执、`review-one.py` 独立复核、`comparison.json` 整轮对照和 `review-irq-cutoff.py` 的同票据时间核对。`source_distribution_evidence.py` 对两轮均启用 `--tx-expiry --tx-stage-bounds --budget-partition --preclaim --body-preparation --replay-current`，各有 8 个有界对账；原质量结果均保留失败。

实板退场后仅恢复 T301 一次，未再跑无线。恢复后的 1,785,856 B 与写前整区逐字节相同，SHA-256 `53686c215a086115b160363d0918800326018828a7bb80dab3e09052913bf9d9`。恢复前后分别确认两个 Controller 的资源静止，CPU 恢复运行。独立回执在同目录 `restore-baseline/result.json`。

### IRQ47 内同票据的子链 START 观测

原始 ROM `22d92fbba1a7…` 中，类型 5 的 `evt_prog_start_isr` 分别经过两条 EEQ 检查，最后跳到 `0x14cbd8`。实际链接镜像将 `0x14cb90` 转至 `evt_prog_program_eeq`，由它在单 EEQ 分支间接调用事件所有者的 START，随后按原结果决定是否推入 EEQ。`0x14cbd8` 是 `evt_sched_trigger` 的原跳板。入口的 ready/type/head 快照只表明 ISR 开始时的一个队列位置，无法识别实际子链 START，也无法覆盖随后变为 ready 的队项。

隔离项 `--pcm-irq-iob-span` 复用原 TX 票据的最大外层 IRQ 样本和现有子链 START 包装。只在已观测 IRQ47、外层深度 1、父代次相同且有有效 START 参数时，记录实际子链句柄、事件号、首个 START 的进入、进入原生回调前和整个包装返回前时刻。一条外层 IRQ 仍最多保留一个跨度，多次进入明确标记。提前返回可以只有入口记录，较短 IRQ 的记录不会替代原最大 IRQ。三个有界 TCXO 读取仅在采到该路径时发生。未开启时仍使用原调用和输出。现场判读区分完整、部分、多次及未观测，且保留所有跨度的墙钟含义。

忽略目录 `artifacts/ws63-audio/irq47-deadline-dispatch-20261209/` 保存 ROM 切片和构建命令。1766 项 Clang ASan／UBSan、1974 项工具测试及 T301 SDK 构建通过。`build-irq-iob-span-t301-20261209` 的实际链接检查确认三个读取入口、原生委派及冷报告入口，签名应用 SHA-256 `27b5f8dc79619ae3182ac4f76b0e828583b26092d2b58be5dc7d294877f8808e`，1395 项构建文件校验通过。保留原目标和实板通过判据。只读复核使用 `python3 tools/ws63_audio/irq_queue_evidence.py <构建目录> --uart <UART> --dispatch-file <同轮退场读回>`。

#### 单轮实板失败，IRQ47 同票据归因缺证

`32b86f9d4` 固定一轮 G305／T301，无重试、在流 AP1 或 RF。仅烧录 T301，写后整区 `[0x230000,0x3e4000)` 1,785,856 B 与签名应用加擦除填充逐字节相同，SHA-256 `aae5feb8614fbc941a3febf0a99ee51ac30d0675e7d09a8362ef7d69876962ec`。两端 READY 的 wire 相同。115.013 秒观察窗内，计划的两段 30 秒源未跑完。

- G305 第一段实际首末生成相隔 19.380003 秒，公开提交 1939。反方向正式回调与消费各 1129，补零 800，坏帧／重复均 0，4 个回调样本 CRC 独立重算匹配。事件 1953 在父图 revision 21 的 instant 183920 后进入时间线检查，remote 183939，`tx_seen=0 action=0 approved=0`，step 6 拒绝 −3。故障退场时原生提交 1895，编程并归还 1894，取消 1，收取 1895，credit 恢复 2。公开提交和原生收取相差 44，缺逐帧结果，不能归为空口丢失。
- T301 在同轮出现两次 BOOT，复位前后 `0x400000a0` 从 `0x1a` 变为 `0x19`，按 SDK `reboot_port_get_rst_reason()` 新增系统看门狗复位历史位。未收到 `SERVICE_IRQ_IOB_SPAN` 冷报告，无法核对 T301 源时长、正式回调、复位前退休和 START 跨截止情况。退场读回的 IRQ 分发表、注册指针和双端静止快照只覆盖重启后。两端时钟未校准，缺少复位前 NMI 和同票据现场，无法确认 T301 重启与 G305 图故障的先后或原因。正常双端 RELEASE 未证实，保留原 FAIL。

离线核对命令如下。原观察器 137 个文件复核及重放一致，源分布工具因缺唯一启动代次返回 1。原关联脚本随后访问缺失的 `build_manifest_sha256` 退出，错误保存在 `join-start-cutoff.stderr`。独立复核保留未观测状态，不从两个启动中挑选一段。

```sh
D=artifacts/ws63-audio/irq47-deadline-dispatch-20261209
C=artifacts/ws63-audio/control-irq-iob-span-t301-20261209
export PYTHONPATH=tools/ws63_audio:/home/sanchuanhehe/Documents/opensparklink/sparklink-sim/src
python3 "$D/review-one.py" | cmp - "$D/independent.json"
replay=$(mktemp -d)
python3 tools/ws63_audio/source_distribution_evidence.py "$C" --output "$replay/source.json" \
  --tx-expiry --tx-stage-bounds --budget-partition --preclaim --body-preparation --replay-current || test "$?" -eq 1
cmp "$replay/source.json" "$D/source-tx-evidence.json"
python3 "$D/replay-reset-gate.py" | cmp - "$D/irq-start-cutoffs.json"
sha256sum --quiet --check "$D/evidence.sha256"
```

2026-11-04，基线 c9034cb42468；纳入 ACTIVE 的 WS63 PCM P0/P1。
这是完整时隙预算中“数据何时准备好”的执行前置，不是新的无线能力或 AUTO 完成。
3322／3372 排表参考见 [radio-slot-budget.md](radio-slot-budget.md)，
需求／逐 SDU 时间模型见 [business-slot-budget.md](business-slot-budget.md)。

## 独立核对的依据

参考排表产物 `artifacts/ws63-audio/radio-schedule-reference-20261104-r4/result.json`
所列30输入、24输出再次逐一 SHA256 匹配；没有重拆参考库或重做已经完成的排表。
Host group 250us 与 native 125us、完整 PHY→各向间隔→槽对齐→双向跨度的结论沿用。
这些静态结论不能提供 WS63 的源任务、复制、Host、时钟或资源持有最坏界。

WS63 直接写入 TX EM 的证据，复用原对象而非用 RX 读路径反推：

| 级别 | 证据 | 解释与边界 |
|---|---|---|
| D/I | 原厂 `evt_task_gle_acb_prog_copy_data` +0x18 读长度到a3，+0x1c读buffer node+4，+0x1e读source，+0x20/26组合0x49010000+offset，+0x24令capacity=count，+0x28调用`memcpy_s` | 同一GLE private TX分配族的同步写复制；错误分支先释放新块，成功复制后再释放source/发布状态 |
| D/I | pinned ROM `memcpy_s=0x10aeb4` 检查capacity、NULL、符号及重叠，+0x30调用0x14ce68 | 保存ROM只到0x14c000，**不包含**0x14ce68跳板，不能声称从dump读到了它 |
| D | 当前候选ELF `__wrap_memcpy=0x14ce68` 跳到RAM `memcpy=0xa0e4be` | libc有word批量、对齐及byte尾部路径；不是自行发明EM总线写宽要求 |
| S | `ws63_tx_copy_payload` 按相同capacity=count调用，额外检查owned容量及当前EM范围 | 保留IRQ内FREE→复制→过期复核→QUEUED→再复核；没有提前解锁或异步DMA租约 |
| U | securec/libc全部路径、EM总线排序、最坏延迟、RF中断影响 | 静态调用见证和短测不证明全部上界，不产生SERVICE/clock/native新能力证明 |

Controller SHA256 `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`；
ROM SHA256 `22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。
命令、原对象/原始ROM片段、反汇编、实际ELF/工具哈希：
`artifacts/ws63-audio/abi-tx-checked-copy-20261104-r1/`（已安装旧基线ELF），
`abi-tx-checked-copy-20261104-r2/`（新node1 ELF）。首次提取检查器未接受objdump的`0x`地址前缀，
未创建输出；修正表示解析后通过。没有改变ROM地址或容量判断。

## 隔离实现与契约

构建新增 `--pcm-tx-checked-copy`，仅显式secure/aligned/1440 session接受；
默认保留volatile字节复制，旧37adc3c5固件和原FAIL不覆盖。
不改PCM、最大SDU、credit2、队列、无线时隙、PHY、A/R或60ms缓存。
copy失败返回DATA，部分写入只能留在仍FREE的本组件块中；不发布ticket/order/完成/credit债务。
同ticket可重试；相邻QUEUED/INFLIGHT不修改。停止、回调任务上下文和UNCONFIRMED语义保持。
静止后的 `TX_COPY_SCOPE` 一次报告backend及拒绝计数，不在ISR或逐帧输出。

`build_audio.py`保存实际helper→pinned memcpy_s、ELF跳板→RAM libc的链接见证；
三次时间调用／单个QUEUED存储仍由原接受区间检查器独立验证。
campaign要求两端显式相同选项；独立工具缺行、代次错或copy拒绝均不能通过该窄观测。
旧manifest没有新选项时不添加新成功项或改写原总结果。

## 软件验证（硬件另记）

- `host-tx-checked-copy-20261104-r1`196/196、`host-tx-checked-copy-pool-20261104-r1`197/197 ASan+UBSan。
  包含原全部所有权/时钟/发布后撤销用例；新增1/2/3、31/32/33、319/320/321、639/640、1439/1440B
  （按池容量执行），源对齐0..3、载荷/邻块canary、源不变、部分复制失败、EM边界缩小、同ticket重试、
  在途邻包保留及credit回收。另编译secure align实际owner模型；模型的memcpy_s是stub，不能写成ROM或总线通过。
- 140项相关工具测试通过；新增实际链接链、错误边/跳板、配对manifest、缺行/错代次及campaign调度测试。
  首个负面fixture同时移动了跳板目标和函数地址，仍一致，本应不拒绝；修正为只改目标地址。
  保留此纠正，不靠放宽实际链接检查获得通过。
- 两SDK：`build-tx-checked-copy-node1-20261104-r1` signed SHA256
  `ea63bc20c88b8248a340c2445791f08a89cc682542ab75a579ee2d6d3133b599`，462/462清单一致；
  node2同名目录signed `f9d6b193df4afba5c3d1b8cb69aacc9144534f0c05131eb2a29234f72ff14ed9`，406/406。
  两端生产C/H逐文件核对，源码提交与索引收据位于`tx-checked-copy-evidence-20261104-r1/`。
- node1组件SRAM输入125532B（RW125518B，含SRAM代码14B），比前轮+40B计数及其存储副本；
  非SRAM代码/RO151432B，不是整机RAM。OPEN2720B/构造2880B所选路径不变。
  publication路径80B、含service wrapper160B；copy路径96B/含wrapper176B，
  **不含**ROM securec/libc、厂商分发/上下文/ISR完整开销，不能把顺序publication和copy相加。

重现（均先保存至新artifacts目录，不操作设备）：

```sh
python3 tools/ws63_audio/audit_iob_abi.py NEW --tx-copy-only --rom SAVED_ROM --layout-elf CANDIDATE_ELF
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p test_tx_acceptance_evidence.py
python3 tools/ws63_audio/stack_audit.py BUILD artifacts/ws63-audio/NEW_STACK
```

SDK精确命令保存在两份manifest：原secure/PSK4M/1440/first-margin1基线命令仅增加
`--pcm-tx-checked-copy`。授权烧录/复位及45s全窗口campaign使用原正式工具，必须等现有实验静止。
验实际copy区间、正式PCM内容/消费、RX错误/补零、TX退休与credit、TERM/ACK及栈；
本轮source仍3s，不能报告为45s持续业务或长期稳定性。

## 后续预算落地顺序

复制结果只用作准备预算的证据；短样本最大值不是可靠最坏界。随后继续：
原始SDU接入t0与收集阈值→接受instant/计数原点→协商A/R与实际r1、绝对wake及失步取消→
多SDU/分片身份、FT持有与资源周转→同一业务/peer/安全/资源快照的真实planner→正常更新、
生效确认和失败回退。各向PHY/MCS/导频、容量、NSE、偏移、期限及安装回读须同事务更新。
目前非零A/R、多SDU与生产AUTO仍拒绝/未接入；不开放5ms/stereo或2.5ms能力。
保留所有基线、原始失败及M0～M5门槛，goal继续ACTIVE。

## d4ec3f5d 两板角色交换实测

两轮使用上述同一两份signed固件，第二轮仅交换物理G/T映射，仍为加密
48kHz/24bit/**mono**、1440B/10ms、first14/second13/event27、group80ticks、NSE1，
接收目标缓存60ms。不是目标5ms/stereo，也不是新无线配置或AUTO。
原始目录前缀`artifacts/ws63-audio/`：

- `control-tx-checked-copy-g301-20261104-r1/`，完整观察45.155605s。
- `control-tx-checked-copy-g305-20261104-r1/`，完整观察45.168530s。

每轮source只请求3s。独立`phy_evidence.py`检查原线上IND、正常子链、安全/PHY及安装回读，
两端copy scope与实际代次、四条接受区间、正式PCM CRC见证及分层对账均通过；
两轮原`control-result.json`及campaign exit1/FAIL保留，窄观察exit0从不覆盖总结果。

| 映射 | 正式RX回调 G/T | 有效消费 G/T | 原生错误 G/T | 补零 G/T | 回调后取消 G/T |
|---|---|---|---|---|---|
| G301/T305 | 301/300 | 295/298 | 0/0 | 0/0 | 6/2 |
| G305/T301 | 293/291 | 287/290 | 7/9 | 7/8 | 6/1 |

四端内容错误、重复、乱序、公开RX溢出、源提交拒绝/跳过0；每端四条CRC为独立载荷见证，
全部正式回调内容由固件逐帧校验，不能写成外部捕获了所有帧。
停止边界公开状态拒绝G端各1、T端0，消费差额全部为上表取消；不算成功消费。
第二轮9个原生错误与8次补零不是同一个计数，不能为了对齐而修改。

copy_begin→before（每端前4个真实ticket，单位us）：

| 映射/端 | 复制至发布前 | 发布括号 | **同ticket**copy_begin→accepted |
|---|---|---|---|
| G301 | 97,97,97,98 | 6,6,6,8 | 103,103,103,106 |
| T305 | 97,96,96,92 | 6,6,6,6 | 103,102,102,98 |
| G305 | 97,92,96,99 | 6,7,9,8 | 103,99,105,107 |
| T301 | 96,97,98,97 | 6,7,6,6 | 102,104,104,103 |

旧37adc3c5两映射的16条同ticket跨度334～340us，本轮98～107us。
这些区间均在IRQ排除内，包含相应的时钟读取/检查/发布开销，**不是纯memcpy时长**、
完整关中断总时长、未来最坏界或物理校准结果。没有把不同ticket阶段最大值相加。
四端copy拒绝/过期/clock计数0，负面分支仍仅主机模型；第一轮RX错误0不能说明根因已解决，
第二轮错误再次出现提供直接反例。不能据此增加SERVICE证明或缩短时隙。

TX accepted/programmed/retired/taken第一轮300/306、第二轮300/305，各端四账相等，
全部空口结果仍UNCONFIRMED。各轮公开池/原生队列/inflight/done/TXPD/buffer归零，credit恢复2；
T主动TERM收到ACK、G收到TERM，fault/owner_fault0。不是仅父断链强制清空。
四端Host阶段采样峰3192/8192、overflow0，覆盖所记录配置/OPEN/START/稳态/STOP/释放，
不代表全部加密/异常/ISR上界。T301 source零credit检查7次、实际take/restored0，
旧DONE等待场景仍没有硬件命中证明。
未校准本地RX→消费最大60732/61729us、60847/61307us，不是跨端延迟；
没有改GPIO、逻辑分析仪、I²S或音频模块，不判30ms或完整时钟映射通过。

源码commit `d4ec3f5da92ccbb305a96b4c60b4348f318da424`；软件6231项文件索引
`tx-checked-copy-evidence-20261104-r1/index.json`，独立验证全部匹配。
四次刷写输入哈希及exit、两个真实reset/观察窗口、原UART/原FAIL、独立输出、
同ticket统计和精确重现命令见`tx-checked-copy-hardware-evidence-20261104-r1/`。
刷写哈希是输入镜像与工具完成证据，不是独立Flash读回校验。
最终已安装G305=node1(`ea63bc20…`)、T301=node2(`f9d6b193…`)，本轮PCM/control已正常停止。

结论：补上了有本机ABI依据、实际执行且更短的TX供给复制路径；尚未补齐真实SDU收集、
A/R/r1、跨组FT资源证明、生产业务planner及正常运行切换，第二轮失帧也未解决。
下一步仍沿上节顺序推进，不把参考排表或本轮优化当成完整预算验收。

## 2026-11-16：拒绝阶段与真实复制区间须分开

承接18244fd5的固定四轮，当前没有活动设备实验。软件修复94a7的相位准入不等于
持续PCM成功：两MEDIA方向共265个公开TX_OUTCOME.expired，不是265次已证SDU
绝对期限到期。保留原2041有效消费/333补零/24native错误及全部总FAIL。

旧UART直接证据（control-update-scope-media-g301/g305-20261116-r1）：
最后source_generation=2的SERVICE_REJECT_SCOPE分别记录G301 select6/publish40、
G305 select21/publish36（另clock1/stale1）。这不是两个周期的累计265统计。
其中G301 ticket317：observed6889797、immutable through6890892、finished6892012，
SDU deadline6986294；G305 ticket310：observed6979975、through6981136、finished
6982497，SDU deadline7076490。它们都是公开deadline尚远时在本地收集/发布路径
返回TIMEOUT，不能命名为空口丢包或native flush。这里只对这些实际ticket作判断。

同一轮成功接受的有限G305样本copy_begin→accepted约120～127us；与历史d4ec3f5d
98～107us都是包含检查/时钟/发布的区间，不是纯memcpy或完整关IRQ峰值。失败的
observed→finished约1～2ms包含选窗、调用前等待、native前置有效性/安全检查及
复制；不能凭该跨度认定复制本身变慢。旧日志没有选窗结束点，原因仍未闭合。

复用既有ws63_service_timing_rejection[4]，新增selected_us：task时钟在原immutable
选窗函数返回后、native submit之前读取。原observed/finished/窗口/结果保持不变；
未到选窗时为0。每次进入选窗多一次TCXO读，包含抢占的wall区间，不保证CPU成本。
该时间不参与准入，不重试、不换SDU/group、不移动r1、cache或deadline，不扩池/
credit，不添加IOB数据入口。Controller不持有这份元数据，不在ISR执行应用逻辑。

既有退休后service_rejection_point输出独立SERVICE_REJECT_FRONTIER version1，
旧SERVICE_REJECT行保持格式与语义；SERVICE_TX_FRONTIER_SCOPE显式列出samples和
omitted。当前记录只有最后一个source generation的前4个拒绝，omitted>0即不能
逐次结案。manifest/campaign pcm_tx_frontier_version=1仅timed PCM；构建核对真实
字符串存在，不能只靠API或元数据声明。没有拒绝时可校验空账，仍NOT_EXERCISED。

正式只读工具复用service_timing_evidence.py的新tx-frontier模式：
 python3 tools/ws63_audio/service_timing_evidence.py tx-frontier SELECTED_UART --parent PARENT_GENERATION --generation SOURCE_GENERATION
输入应为campaign选定的单次boot UART，必须与实际父/源代次匹配；结果输出stdout
含输入SHA，不烧录/复位/改设备。按同slot/generation/ticket连接两记录，拒绝重复、
缺失、倒序时钟和不闭合omitted。WINDOW_PASSED_BEFORE_NATIVE只表示调用前已过
本地窗口；NATIVE_INTERVAL_CROSSED_WINDOW包含前置检查/等待/复制，不能叫纯copy；
选择失败没有成功target时保留COLLECTION_SELECTION_TIMEOUT，不猜目标counter。
绝对SDU deadline在返回时已到单列；这些都是软件区间归因，不是无线结果或M0～M5。

实际C模型保留所有原四阶段返回/flags/不可变窗口，补selected到达条件；工具独立
字面向量覆盖native前过窗、native区间跨窗、仍窗内TIMEOUT未知、绝对deadline、
早期未选窗、错误身份/时钟/缺条/重复及省略计数。软件/SDK/实板分别记录，硬件
尚未执行前不把本观测说成根因修复或供给改善。

本候选软件终态：789/790双池ASan+UBSan、1171工具、4SDK通过，404组件输入逐项
一致；默认secure320两节点bin/sign与94a7/97ed已执行版本相同。MEDIA静态输入
185952B（RW185924B），同配置+32B元数据；submit自身192B、冷输出96B，OPEN选定
2880B保持，不是全栈/IRQ/ROM/动态/EM上界。软件胶囊tx-frontier-software-20261116-r1
含4049项SHA，index b017de936d1b9e41a3792d9f6f6be90a98f0eb7537b26455a9bb29aa58b7de98。
首次归档器tuple/list拼接错误在创建index前失败，原driver/log保留；修复仅拼接，
相同review逐字节核对后冻结，不重做设备操作或改变测试。新源码尚未两板执行。

## 41f69f7a 两角色判别终态：定位软件窗口，未完成因果闭环

预先冻结的两轮：control-tx-frontier-media-g301/g305-20261116-r1，各一次，无重试。
同一既有加密48k24mono1440B/10ms候选，未改PHY/槽、cache/r1/2ms/credit或载荷。
额外一次任务时钟读存在开销，不能称为零扰动，或据非交替短测判改善/回退根因。
两端同manifest版本1、正常更新安装/map、application-return、STOP/DRAIN、native
退休及限定安全观察门禁通过；原两control总FAIL全部保留，整体PCM质量继续失败。

本机源generation2的实际拒绝记录：
- G301：106拒绝，仅保留4、omitted102；两次SELECT timeout；ticket315的
  observed6859808→selected6861644（1836us），原through6860889，进入native前
  已晚755us，native区间117us。该条不能归咎实际复制；墙钟仍包含IRQ/抢占。
  ticket320 observed6910604→selected6910688（84us），through6910898，finished
  6911757，native区间1069us跨窗；尚不能区分调用前抢占、native检查和实际复制。
- T305：该代次拒绝0，空账有效但EXERCISED=false，不假称覆盖非空拒绝。
- G305：81拒绝，4记录、omitted77；两次SELECT timeout、两次其他拒绝。
- T301：2拒绝均记录，一次SELECT timeout、一次其他拒绝。
10条样本=5 SELECT timeout+1进入native前过窗+1 native区间跨窗+3其他；省略179条。
第一源周期以及省略项没有获得本时间点，不能把这10条推广为393过期或446补零
的一一因果。无成功target的SELECT失败不猜counter；OTHER仍查原始stage/result。
旧94a7没有该时间点，新工具对它明确NOT_RECORDED/FAIL，不追认历史结果。

两轮累计2412提交=1990原生安全退休UNCONFIRMED+393公开expired+29failed；
1937内容正确正式回调=1937数字消费，bad/duplicate/ISR0。446补零、6native RX错误
独立报告，UNKNOWN不命名CRC/MIC/空口丢失。28/28 eligible尾帧按原轴DRAIN，
expire/cancel0；RXPD1986 offered=freed，1974副本=retired，12blocked，最终公开/
原生资源和credit门禁均安全。此处没有逐帧统计闭合或99.9%交付率通过声明。
8段first→last2989887～3039636us、first→source_closed3000160～3056811us；45s
只是各轮观察窗。有限Host峰4052/8192B、overflow0，非完整WCET/IRQ/安全路径证明。
无LA、未校准跨板E2E，不判定高stereo5ms或20/30/100ms目标通过。

软件提交41f69f7a783174184a1c62411e330613d03746a5，MEDIA签名输入：
node1 2ef96e35975d9d972e91351640691577cbc11c190adc580ef9961357bd4a2726；
node2 c2e99fa64bc2c0527791593677e2450e52ca85b42caac1b69011fc546cad8348。
这是工具刷写输入及完成证据，不冒充Flash独立读回。每轮命令/复位窗口及精确
源/固件/UART SHA在receipt/campaign和tx-frontier-software-20261116-r1中保存。
硬件胶囊tx-frontier-hardware-20261116-r1/index.json核验128项，SHA
6ca3adea62265feabc108f67a8edd5f5621055ede8a0e21a47ab12d7a9b645f3；summary.json
含逐板/逐周期/逐ticket原记录、明确省略与原FAIL，未过滤失败样本。

只读复现：
 python3 tools/ws63_audio/service_timing_evidence.py tx-frontier artifacts/ws63-audio/control-tx-frontier-media-g301-20261116-r1/23121301.tx-frontier-selected.uart.bin --parent 1 --generation 2
 python3 tools/ws63_audio/service_timing_evidence.py tx-frontier artifacts/ws63-audio/control-tx-frontier-media-g305-20261116-r1/23121305.tx-frontier-selected.uart.bin --parent 1 --generation 2
 python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/tx-frontier-hardware-20261116-r1/index.json
其他两端同命令替换各自selected文件，空账/省略语义不变。以上不烧录/复位。
当前G305=node1/T301=node2为本候选，正常RELEASE、无活动实验。

下一在既有native接受观测中分清IRQ前等待、IRQ内有效性/安全检查与复制，保留
单一TX owner、严格前后窗口、align4/容量/MIC/EM重叠拒绝、失败零发布和实际退休。
只有证据支持后才优化；不凭成功copy的有限120us推断失败分支相同，也不把本
观察变成AUTO/完整参数更新、安全恢复及其他M0～M5的长期前置阻塞。原高目标与
全部原验收继续ACTIVE，供给/Host/未知无线错误分别追踪，不加credit或挪r1兜底。

## 2026-11-16：native IRQ 内外观测候选（不改接受策略）

接续ab67109e，先核对HEAD/工作树：只有旧.gitignore和20个iso_probe未提交文件；
上一两轮终态、两板已正常RELEASE。保留原1937有效消费/446补零/393公开expired/
29failed及所有FAIL。不把此前native区间1069us解释为纯复制或已识别的IRQ。

显式默认OFF --pcm-tx-native-frontier，仅允许既有隔离--iob-media-update配置。
不新增submit入口，ws63_tx_submit_owned的三处原接受时钟、严格收集窗口、EM源
重叠拒绝、align4/容量/MIC、发布失败回撤及真实退休/credit规则均不变。
诊断增加三次本地TCXO读取；会扰动运行，不能声称零开销或将两轮当性能A/B。

| 字段 | 精确软件边界及含义 |
|---|---|
| enter_us | 原native owner函数内、osal_irq_lock调用之前的观测；不是准确函数入口或IRQ开始 |
| locked_us | osal_irq_lock返回后、access/live/security复核之前的观测；不等于锁的准确生效时刻 |
| eligible_us | 复用原copy_begin：前置身份/安全/参数检查后、期限/窗口及两个FREE槽选择前 |
| copied_us | 复用原before：owned复制成功返回后的观测，包含槽选择/复制检查/时钟开销，不是纯memcpy |
| published_us | 复用原after：临时QUEUED存储后，最终期限/窗口复核前；不等于接受成功 |
| unlock_us | finish内、IRQ恢复之前的观测；**不是实际开中断时刻**。其后仍有记录写入、函数返回及restore，恢复后的IRQ亦可能拖延service finished_us |

enter→locked只括住调用/prologue、可能的抢占和锁操作/时钟开销；不能据此认定
等待锁、某次IRQ或全部关IRQ时间。locked→eligible包含access/live/security及
诊断初始化。eligible→copied含FREE槽/容量/重叠检查和复制；部分复制失败没有
copied时钟，不能把0解释为“没有写EM”。原拒绝仍无接受/order/credit债务。
所有时间为同板TCXO，未校准物理误差，不混用对端时钟或转成端到端时延。

原native path内只有一份最近调用的72B纯标量记录及本open内单调serial，不保留
资源/数据/Controller/调用方指针。仅正确owner/generation的task调用发布；ISR
不修改。ws63_native_tx_attempt_read为只读查询，必须紧跟同次submit，用h/parent/
source generation/ticket匹配；新调用覆盖、close/open清除，不能充当历史队列。
getter拒绝旧代次/错误ticket/context和输出与path/native对象或整个EM重叠，失败
输出不变。serial耗尽仅令观测不可用，不阻止或伪造业务接受。

仅最初四条既有service拒绝槽追加native副本；stage未进入PUBLISH时不查询、不
伪造记录。query本身在原finished_us之后，故该边界不包含元数据查询时间。
退休后SERVICE_REJECT_NATIVE version1逐字段输出真实native身份、serial、原返回、
flags和时间。flags1/2/4表示已到达eligible/copied/published时钟，8仅为native
本地接受；负面记录不能携带8。valid仅指该元数据记录已完成，不证明时钟或无线。
manifest/campaign pcm_tx_native_frontier_version=1声明并核对真实编译及调用路径；
普通构建为0，原v1 SERVICE_REJECT/FRONTIER行和解析结果不升级、不改写。

正式工具复用tx-frontier模式，显式--native才要求新增证据：
 python3 tools/ws63_audio/service_timing_evidence.py tx-frontier SELECTED_UART --parent P --generation S --native
必须唯一匹配READY、原拒绝身份、native身份/返回/递增serial、已达时钟及正向括号。
它分别报告BY_ENTRY/BY_LOCK_OBSERVATION、GUARD_INTERVAL、OWNED_COPY_INTERVAL和
PUBLICATION_INTERVAL过窗；这些是软件区间，名称不证明具体IRQ、CPU开销或RF丢失。
默认不带--native保留旧报告。省略计数、未命中和无法解释的TIMEOUT仍单列。
新linked_native_frontier实际解析FUNC/指令列，要求两观测call夹住IRQ call、其余
时钟helper及service→getter/退休输出路径，数据/decoy/错误次序不能补证；这不是
全CFG/ROM/所有中断路径的证明，也不替代实际资源和PCM回调检查。

实际owner C新模型复用原allocator/list/security/copy/clock/retirement夹具，覆盖
成功、复制前超窗、复制后超窗、临时发布回撤、部分复制失败、输入拒绝、输出alias、
错误owner/代次、上次调用/新open、serial耗尽和诊断时钟倒退不改变原接受结果。
不称夹具为ROM、EM总线或IRQ实际执行。首轮测试在group模式中误用FIFO提交而
被原保护拒绝，只纠正测试；原失败留存。首次工具增加ENTRY向量后旧预期1us未
同步改成150us，纠正独立字面预期，未放宽生产/验证条件。最终790/791双池
ASan+UBSan、1177工具、4SDK通过；新实板未执行前不宣称native区间根因已闭合。

候选静态分账：MEDIA诊断SRAM输入186352B（RW186324B），关闭诊断同配置185952B
（RW185924B），增加400B固定元数据；不是PCM池/任务栈或全厂商RAM。所选OPEN仍
2880B。自身帧native submit112/start48/finish16/getter32/冷输出96B，不机械累加
顺序阶段，也未计全ROM/IRQ/上下文。secure320保持111409/111381B、OPEN2864B。
两诊断ELF的实际clock call夹住IRQ call、service→getter和冷输出见证通过；原
三接受clock与tentative QUEUED校验同时保留。旧QEMU/原构造器组合证据继续保留，
本次新诊断不宣称又执行了QEMU、完整原生调度、真实MIC或总线模型。

软件胶囊native-frontier-software-20261116-r1/index.json核验5786文件，SHA
4acdbc63a1c4e543b8342579c8b53af72b3647a4630976b25979e89216bff13f；405组件输入
与最终两模型、四SDK逐项相同。原开发失败/r2过渡结果/r3最终结果分别保留，
提交后release-binding绑定源码，未将dirty构建的base HEAD冒充完整版本。
下一仅预定两轮同配置角色交换，首轮门禁失败即不继续，无选择性重试。新native
证据若未命中PUBLISH拒绝则保持NOT_EXERCISED，不扩大队列/改门槛获取成功。

## 7d5f21a1 两角色 native 判别终态及预算接续

固定两轮control-native-frontier-media-g301/g305-20261116-r1正常结束，无额外重试。
两端各两笔更新的原生安装/读回/map、application-return、STOP及资源退休和限定
安全观察通过，所有原control总FAIL保留。此处仍是隔离48k24mono1440B/10ms，
不替代320B/10ms或目标stereo5ms。额外时钟扰动及非交替短测不支持性能改善归因。

源generation2的9个拒绝样本：7条PUBLISH调用有exact native记录，2条SELECT未
下交；另69条明确omitted，第一源代次亦未获得本native时间点。分类为：
- 1条进入native前已过窗；原严格门禁在eligible检查时拒绝，无copy完成时钟。
- 1条在入口观测前跨窗（T305 ticket523，selected→enter751us、enter→locked1us、
  locked→eligible69us）；不是已证明的某次IRQ或等待锁。
- 5条在owned检查/复制区间跨窗：同ticket eligible→copied为106～109us，
  flags3，未达到临时QUEUED存储（published0），因此没有native接受/credit债务。
- 2条未进入native，不能伪造其时钟。BY_LOCK、GUARD及PUBLICATION过窗仅模型
  覆盖，本轮未实际命中。T301该代次拒绝0，native为NOT_EXERCISED，不冒充覆盖。

G301 ticket318：选窗墙钟1035us，selected6880672→enter6880699→locked6880701，
原through6880902；eligible6880819，copied6880928，晚26us。ticket321检查/复制108us，
晚15us。G305同类106～108us；其中ticket316选窗83us，但selected→enter1042us，
随后guard121us、检查/复制107us仍跨窗。所有这些都是同板软件点，不比较未校准
的两板时钟，也不能从成功/失败有限样本推定最坏复制或整个IRQ上界。
证据关闭了这些具体样本的“毫秒级跨度都发生在复制内”的解释，尚未识别具体
抢占/IRQ/原厂函数，也不将7条扩展为全部242 expired或280补零的逐帧归因。

复用既有SOURCE_JOB/POST边界，按同parent/generation/post/index/ticket独立连接：
G301首4条generation区间151～153us，source前段926～1300us、flush1104～1215us；
G305首4条generation152～604us（含抢占）、source前段1685～2425us、flush656～2463us。
T端source前段可能从due之前的Host入口开始，故不能把它全部算作可删除的迟到。
所有都是墙钟，不能当纯CPU。G端最后代次的完整Host返回3ms声明分别289/300和
299/300超出；T端88/301和61/307亦超出。Host返回覆盖更多后续工作，**不是纯
生成或native接受预算**，不能机械把它的最大值填进source_work或当最坏时延。
当前source_work3000/handoff500仍只是条件模型输入，不能以valid1宣称已满足
真实准备/响应上界。优先沿现有Host phase处理准备前段与flush中的等待、重复
工作及调度顺序；保留控制/STOP/安全/父map/资源复核，不缓存陈旧状态或挪窗口。
本证据不支持优先改PCM内容、简化验证或把ramp生成器当作主要瓶颈。

上述原生字段/归因/资源/正式应用原始数据封存native-frontier-hardware-20261116-r1：
index.json131项SHA核验，SHA61495db24e7fd94a1f00a6b31c6cb33b76d71d4603b40c2b5ce94f1208eeb032。
同目录budget-review.json复用既有rows/_row连接source边界，budget-index.json另核验
3项（报告、固定分析驱动和原index），SHA0f36f937c9bb4ce526c555927ea5f86036e4a67407ce62bb736ca1ade836e03c。
原index未修改；budget报告不将完整Host返回误作准备耗时，保留原始scope和每个
同post时间。4份旧41f69f7a选定UART用ab67109e原工具源码重放，新工具默认模式
逐字典完全相同；旧数据缺native时间仍不升级为新证据。重放源码/命令亦封存。

两轮累计：2416提交=2167原生安全退休UNCONFIRMED+242公开expired+7failed；
2112内容正确正式回调=2112数字消费，bad/duplicate/ISR0。280补零、12native错误
独立保留，未知状态不命名CRC/MIC/空口丢失。32/32 eligible尾帧DRAIN、expire/
cancel0；RXPD2157 offered=freed、2145副本=retired、12blocked，最终池/借用/队列/
credit门禁安全。源8段first→last2989952～3059056us、first→close2999996～3076320us；
45秒为观察窗。Host有限checkpoint3844/8192B不等于完整冷输出/ROM/IRQ峰值。
无LA/校准E2E、99.9%/长测、全参数/AUTO或高目标通过声明。

软件7d5f21a1304aea7014a6352a2996a06919d7de1c；签名输入node1
8bb4b38982309fbf06143ede06c0cf6a184f9f9296e9b05e8734e854aebe359e，node2
5f7e77cb59b459987f86179ed89df4abef70d59383cafb6e2c54d287ee2d4922。
这些是刷写输入/工具完成证据，不是独立Flash回读。源/ELF/map/原UART/复位窗口/
完整flash和capture命令由software/hardware release-binding、receipt与campaign保存。
当前G305/node1、T301/node2为本候选，正常RELEASE，无本会话活动实验。

只读复现（不烧录/复位）：
 python3 tools/ws63_audio/service_timing_evidence.py tx-frontier artifacts/ws63-audio/control-native-frontier-media-g301-20261116-r1/23121301.tx-frontier-selected.uart.bin --parent 1 --generation 2 --native
 python3 tools/ws63_audio/service_timing_evidence.py tx-frontier artifacts/ws63-audio/control-native-frontier-media-g305-20261116-r1/23121305.tx-frontier-selected.uart.bin --parent 1 --generation 2 --native
 python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/native-frontier-hardware-20261116-r1/index.json
 python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/native-frontier-hardware-20261116-r1/budget-index.json

下一从上述已证阶段做有对照的Host准备/提交顺序优化，将实际阶段预算接回现有
业务planner；不再以新增一般观测或完整参考逆向阻塞协议实现。完整geometry正常
生效事务/readback/AUTO、头部生成/真实PHY开销、安全恢复、单向/发现绑定、普通
SLE/第三方及M0～M5/高stereo低时延原门槛均继续未完成，goal保持ACTIVE。


## 2026-11-16：同一选窗调用的三目标投影去重（软件阶段）

接续 b72c1c362，goal 仍 ACTIVE。没有把此前 7d5 的 106～109us 检查/复制样本
解释成全部242次公开过期、280次补零的原因，也未改源格式/内容、r1、缓存、credit、
预留或本地截止点。实查 `audio_ws63_host_poll` 仅作 session 协调和公开 core；不是
再次执行完整 service channel。旧 TX-only flush 已有对照且仍默认 OFF，不重复启用。

实际可去重的是 `audio_iob_collect_at_origin` 对同一只读 wire、同一已复制 clock、
同一 now/parent generation 连续计算 group、opening、next_opening：旧三次单点投影
各自验证 sample/reference 并 unproject。改为内部三目标投影，一次验证共有输入，逐个
保留目标边界、非零漂移的向上取整、30bit回绕、误差扩展和原顺序首错误。仅调用内
复用，不缓存跨 post/会话/map revision 的数据。三个结果全成功才发布；第二/第三点
失败仍不修改调用方窗口。select 的 BUSY/TIMEOUT、new-origin/cutover、窗口不变。

原生发送的 live owner/identity/security、collection/deadline、容量/MIC、align4、EM
源重叠拒绝、失败回滚、原地址恢复和真实退休均未变。没有加入同步头或 RX skip，
也没有以参考芯片 H=2/H=5 解释 WS63 实际头生成。封装责任未闭合和实际PHY开销
继续原问题记录；本项不改变97ed区分 native输入324B/PHY模型331B的契约。

验证与资源：
- `shared-projection-equivalence-20261116-r1` 用正式 audit_radio_math 从 Git 固定
  8fde50e6 取独立原始头/C，当前头/C另编译，900000比较零差异、失败输出不变。
  它比较原有纯数学 API，不是新硬件/时钟校准或 QEMU/RF 测试。
- 真实三目标 C 边界模型覆盖两角色、回绕、正/负/零 delta、0/非零 rate、每一点非法/
  超距、第二/第三失败、陈旧样本与非法后续目标的首错误顺序及全输出不发布。
  默认池790/790、大池791/791 ASan+UBSan；LSan沿用ptrace限制关闭。
- 四 SDK：build-shared-projection-{media-control,secure320}-node1-20261116-r1 和
  build-shared-projection-media-node{1,2}-20261116-r1。前两者关闭 native 诊断；不声称
  与旧固件相同，本次纯数学实现也进入它们。MEDIA诊断配置与7d5一致。
- 工具1178项；初次新增栈夹具因伪调用目标地址未对应符号地址而失败，修正夹具实际
  地址后通过，未放宽实际边检查。初次栈CLI误用非artifacts输出被拒，输出均保留。
- 实际ELF明确见 collect→project3→task_project→unproject；单点wrapper也必须进入
  同一worker，保留0 rate跳过/非0 rate64位除法见证，不接受只有符号/间接调用。
- MEDIA SRAM输入186352/RW186324B、关闭诊断MEDIA185952/185924、secure320
  111409/111381均未增加；不含厂商、heap/EM、栈与对齐。OPEN所选2880/2864不变。
  collect帧256→368B；project3新增112B；task_project64B；单点wrapper32B；unproject48B。
  当前所选TX投影1152B、cutover投影1472B、source-origin736B；不是全部回调/ROM/IRQ峰值。
  旧ELF部分边深度未知保留UNKNOWN，不由入口相加伪造旧峰值。

现阶段仅证明重复验证已合并和模型结果一致，不能称毫秒等待已解决、纯CPU加速或可靠
Host上界。保持原SOURCE_JOB3000us为已多次被实测超出的工程声明，不将callback总最大值
机械充当生成预算；不给planner新增proof位或AUTO资格。源码/模型/4构建/审计与原始
失败冻结于 `artifacts/ws63-audio/shared-projection-software-20261116-r1/`；提交绑定另存。

软件先本地提交，再按同配置固定8轮交替/换角色 A301 B301 A305 B305 B301 A301 B305 A305。
A为已冻结7d5原版，B为本次共享计算，均native-frontier ON；每方向两段约3s，45s仅观察。
每轮必须正常map/参数实际生效、正式回调、STOP DRAIN/RELEASE和资源静止后才进入下一轮；
保留control原FAIL。分别比较选窗区间、源post/flush、正式内容/消费/补零/native错误、
安全退休/credit与资源。没有外部LA或跨端校准时不得给E2E结论。全部旧UNKNOWN、
UNCONFIRMED、恢复/普通SLE/高格式低时延/AUTO/长期M0～M5均未关闭。


### 431db689 八轮实际对照终态：未证明收益，正式路径撤回

8轮按预定顺序全部执行，无追加重试。A=7d5原版，B=431共享投影；两者均native
frontier ON，同48k/LE24/mono1440B/10ms加密MEDIA、原cache/r1/window/credit/PHY。
这不是320B回归或高stereo5ms验收。每端两段源：A首末2.990167～3.058613s，
B2.989976～3.069792s；首帧至关闭另见source_runs，45s只是观察。没有LA/跨端校准。

| trial | 版本/G | G公开提交 | G本地过期 | T正式有效/消费 | T补零 |
|---|---|---:|---:|---:|---:|
|1|A/301|600|44|547|51|
|2|B/301|600|152|435|164|
|3|A/305|600|119|468|131|
|4|B/305|600|169|421|179|
|5|B/301|600|73|517|83|
|6|A/301|600|69|518|77|
|7|B/305|600|131|448|150|
|8|A/305|600|132|446|148|

合计A公开4818、正式=消费4277、补零485、expired382、failed37、native raw错误49；
B公开4847、正式=消费4138、补零658、expired547、failed38、native raw错误44。
T源STOP边界使总公开数不同，不把观察窗/aggregate比例当稳态交付率。过期与raw错误
不是同一互斥射频归因；不能因B raw错误较少宣称无线改善。选中拒绝样本有省略，
first4 source-post也不是全部帧或CPU取样，未据此给因果或最坏上界。

8轮map、phase实际安装/readback、正式应用返回见证、STOP DRAIN、RELEASE及原
AUTH资源专项观察门禁通过，8个原control总FAIL保留。共9665公开=8661安全退休
UNCONFIRMED+929expired+75failed；8415正式有效=实际消费、bad/重复/ISR0；1143补零
不是成功。123/123正常STOP尾帧DRAIN、过期/取消0。RXPD8584 offered=freed、8538
copied=retired、46 blocked，最终公开池/loan/RX队列/TXPD/buffer归零、credit/FREE2。
有限Host最高4052/8192、overflow0，非全部cold/IRQ/ROM或安全异常峰值。

结论是**没有稳定收益，且有额外临时栈/实现复杂度，不采用该优化作为正式路径**。
恢复4个组件文件为b72原内容，整个405输入与7d5已构建/模型/本次A真机镜像逐字节
一致；不是回写431或删除其证据。build审计回到原单点模式，保留新共享模式审计
用于复核历史B。未新增rollback SDK/主机模型/硬件运行：以精确405输入身份复用
已执行A和原790/791模型，工具1178项另重跑通过，不能写成又测了新固件。
最终板上G305/T301为第8轮A（7d5）、正常资源静止；没有为软件恢复额外复位。

原始8轮固件/flash/UART/observer/driver均在shared-projection-hardware-20261116-r1：
481项SHA索引a0bf778d65fd5db51e781433e28b774f393410273588bfd0e51548b12467243f；
budget附录3项57145eff9c37fae312dfac5697df06bcb6f446fd4b1ead8052e6d94bfa17c7cb。
软件4295项索引75361c340f141e7f3dc82098e2998aaf071e89f6a98002d8b81dead20d4ae181。
source-identity在shared-projection-disposition-20261116-r1明确restore/复用范围。
原431提交与完整C/测试/SDK保留，可以复现B；不通过扩大缓存/窗口、加credit或
修改验收器使其通过。下一Host工作以真实准备/提交前等待为重点，不重试这项
已无收益的微优化。用户新增标准同步封装/SDU正式路径优先在本安全边界接续，
保留align4/EM保护；不能把头生成UNKNOWN或本次失败当永久阻塞或完整goal完成。

## 2026-11-19 标准周期 BODY 单变量 checked-copy 候选

接6b427ea4四轮真实两代流：正常保留通道/再次START成立，但236补零、150准入晚、
91派发晚、4公开TX过期仍失败。首轮/历史RF、Host等待和UNCONFIRMED不改归因。
r3 G305两个同ticket原生现场直接显示：copy结束→发布越过collection cutoff，
分别晚21/33us（ticket154、184），copy包围区间94/99us；包含检查/时钟，非CPU memcpy。
r4 G301第一代亦有两个原生发布拒绝。不能由这四例解释全部Host迟到或补零。

核对当前实际实现：`ws63_tx_copy_input`按原先两个调用依次写BODY3、PCM320；
F=B+4对齐，但D=F+3。默认volatile byte循环不走已验证的原厂复制API。
复用本文件原已验证链：Controller ACB prog_copy_data→ROM memcpy_s=0x10aeb4
→候选ELF veneer0x14ce68→RAM memcpy0xa0e4be；当前ROM/库哈希仍匹配。
此libc有不同源/目的对齐的移位组合分支，不能只看到对齐快速分支就推断BODY仍
必须全字节复制，也不能称为新的硬件地址要求。ABI脚本在新ELF重新取证：
abi-body-checked-copy-node1-20261119-r1/result.json及ROM/veneer/memcpy反汇编。

仅打开现有`--pcm-tx-checked-copy`到严格secure retained BODY profile；原1440入口
不变，默认BODY仍byte。不是新发送API/自写word-store/DMA，也不调整任何布局、
PCM/头字节、323/327长度、MIC、无线、r1/2ms、60ms、source-priority或credit2。
仍在原IRQ排除下同步复制；每段capacity=count，但组件先检查owned容量/当前EM/
源别名/块界/MIC。部分失败只可改组件自己的FREE区，拒绝发布/原生提交/credit债务；
不改INFLIGHT节点，原node offset仅在真实退休释放路径恢复。复制之后和发布之后
的截止复核保留，不因为复制较快放宽collector门槛。

代码只扩展现有ws63_native_tx.c/component/CLI版本受控准入；没有增加任务、PCM池
或第二发送入口。工具保留旧linked_copy默认审计，对BODY额外要求实际owned→
copy_input及两条独立pinned ROM调用。运行期TX_COPY_SCOPE必须与声明匹配且无
copy拒绝；静态调用/标记不是实际耗时或RF通过。

软件证据body-checked-copy-software-20261119-r1/：
- models-r2.log/xml 35/35 Clang ASan/UBSan：原secure_checked SDU28场景、两个
  checked native ownership/align、四个retained真实C链、新BODY第二次复制部分失败。
  后者验证前缀已写/PCM部分写但未发布，EM合法extent外不变，同ticket可重试并退休，
  原allocator offset恢复。memcpy_s/EM总线/allocator/时钟/Controller仍为夹具。
- 初新模型在已经take完成后又尝试cancel同一结果，夹具正确失败；移除重复take，
  未修改生产代码或退出门槛。原models.log保留。工具负面夹具曾只改地址却保留错误
  符号标签（非正常objdump输出），修正为缺真实callee，原失败日志仍保留。
- 1439工具测试通过，两个SDK/实际ELF审计通过，composition两调用/pinned veneer/
  libc word+tail证据完整；新单流/非安全/错误类型/混合backend继续拒绝。
- SRAM输入段128576B，选定OPEN2912B/含入口2944B不变；不是全RAM或全栈峰值。
  copy路径新增ROM调用的栈与IRQ时间需实板观察，不能把所选OPEN不变当安全全证明。
- signed node1=745729c3dc41056ec0e377425d22eeaa430eace0e4073b60986863d2ce1691b6，
  node2=a2a78e546038fe2e253221e3fd052716e1ec321c1f505283d2710f5a3bccc2a8。
  生产C/H、配置、源码delta、实际命令在candidate-freeze.json及sdk-node*-command.json。
- readiness-body-checked-copy-20261119-r1/preflight.json确认原65283两板13字段未变，
  资源静止/CPU恢复，无活动实验；不打断当前工作。

固定configs/pcm-body-checked-copy.json：A=65283原byte，B=checked同源/相同保留通道
模式，顺序A301/B301/B305/A305。每轮两段1s源/30s观察，先单独报告copy bracket、
发布过期/credit及生命周期，再报告正式回调/消费/补零/原生错误。有限变化不签
Host/WCET或99.9%质量保证。新故障/资源不明立即停，不强制清零后重试。
构建/离线不操作设备；后续烧录+nRESET/资源读回沿原301/305授权。此节提交时
新硬件尚未执行，不计为优化有效；RF/外部E2E/恢复/AUTO/高目标/长测仍未完成。

### 同日首A轮按安全规则停止：默认backend无checked标记

首轮A301/T305正式两流结束、正常RELEASE。观察器/driver原误要求byte有
TX_COPY_SCOPE checked=0；实际audio_service_session.c:1562的ifdef仅在checked构建
输出checked=1。原control-result.json、异常退出及第一次快照均保留，矩阵未推进。
随后依据第二板完整正常退休日志补只读13字段快照，两板quiet/CPU恢复，无再烧录。

纠正只要求：显式byte无该标记（任何额外/截断标记仍失败），checked必须有唯一、
正确parent/checked1/零reject/任务上下文行。不得伪造一行checked=0当runtime读回。
另用exact ELF FUNC size范围独立验证两A镜像copy_input/payload均有lbu/sb且无
memcpy_s调用；byte指令证据/源码身份与标记缺席共同核查，缺席本身不证明后端。
B的两条ROM调用/真实marker/数据/资源仍必须验证，未放宽协议或质量门槛。

新增测试含截断/重复/错误owner、混合backend、FUNC截断与word-store冒充byte；
1441工具通过。8份旧BODY UART独立重放生命周期仍成立、总pass仍false；本轮
独立review逐字段确认只declared_copy_backend false→true，timing/map/载荷/正式
计数不变，原FAIL不覆盖。命令和SHA：body-checked-copy-hardware-20261119-r1/
review-byte-marker.py、observer-review-byte-marker.json、legacy-byte-replay.json及
readiness-*/continuation-01.json。固定计划/固件不变，原首轮不重跑；仅从第二轮接续。

### 5a4b375f 单变量四轮硬件结果（2026-11-19）

固定顺序A301/B301/B305/A305全部执行；A为65283b17旧byte镜像，B为5a4b375f。
首A原FAIL及标记观察器异常保留，85459ab5独立review只修正预期的无标记语义；
首A不重跑，其余三轮依预定顺序接续。固件、布局、参数、源时长、验收器原门槛不变。

| 轮/臂/G | G第二媒体代次复制括号(us) | T同口径(us) | G/T两代正式=消费 | G/T补零 | Host准入晚G/T | Host派发晚G/T |
|---|---|---|---|---|---|---|
|1/A/301|93,94,94,93|94,93,93,94|152/181|45/19|26/0|20/19|
|2/B/301|43,41,41,41|41,41,42,42|161/185|35/15|11/0|24/15|
|3/B/305|47,42,42,43|42,42,43,42|161/177|33/21|21/0|15/23|
|4/A/305|98,96,92,94|93,92,93,93|123/181|69/17|65/0|9/19|

观测范围必须区分：原TX_STARTUP/TX_ACCEPT数组会在media bind时重置，因此这里
是**每端最后媒体代次2的前4个保留样本**，不是全链接首4、两代全部复制或未来最大。
每条按CYCLE_TIME最后代次、TX_STARTUP_SCOPE parent/generation/count、同ticket/长度
及同板窗口核对。初离线review误期待source_generation=1而拒绝；改按真实代次绑定，
原review-progress.log保留，未补改UART或固件，也未当整个时间轴已覆盖。

- 两臂各16个同口径样本：copy_begin→before为A92..98us、B41..47us；
  before→after为A47..67us、B44..62us；copy_begin→after为A140..160us、B86..103us。
  包含原检查/计时/元数据/发布开销，均非纯CPU memcpy、完整IRQ时长或WCET。
  两方向B均见局部复制成本下降，是此单变量候选的直接正面证据。
- A生成/公开接受811、B809；均全部native编程/安全退休/收取，结果仍UNCONFIRMED。
  本批两臂公开拒绝、TX过期/取消/失败、复制拒绝均0，**旧4次过期没有在A重现**，
  所以不能仅凭B为0就宣称旧过期根因闭合或抹掉其失败。credit仍实际退休后归还。
- 正式=消费A637、B684，补零A150、B104；Host准入晚91/32、派发晚67/77。
  本批有限对照有交付改善信号，但距离>=99.9%很远；尤其A4较差，不能把47帧差
  当可重复的长期收益或把所有Host迟到归于复制。两臂native RX错误均0，也不能
  据此解释上一批12个错误或宣称RF更可靠。补零逐帧归因仍未全部闭合。
- 四轮16段有限源，first→last生成完成跨度0.989252..1.030467s；每轮30s只观察。
  总正式1321/422720业务字节、补零254。64条有界正式callback CRC独立重算匹配；
  所有已正式交付PCM内容/重复/ISR应用回调错误0，不把未交付帧算内容正确。
- 32个保留通道检查点与两个媒体/RX代次、正常8完成事件成立；69个eligible STOP
  尾帧全消费、取消/尾帧过期0。四组live map/首8/运行期switch读回一致。
  8终态13字段resource-only快照全0，公开池0/credit2，CPU恢复；无强清或故障复位。
- Host检查点峰4180/8192B、overflow0，组件SRAM128576B及选定OPEN2912B/入口2944B
  不变；都不是全栈/异常/ROM/完整厂商RAM上界。没有外部时钟校准/E2E验收。

正常BODY仍保留byte默认；checked可供后续正式协议/恢复工作作为有证据的隔离候选。
在更长交替复测、必要安全/普通SLE回归前，不宣布默认产品策略或时延能力；不因此
提高planner的Host/clock证明等级、延长r1/2ms、扩大队列/credit或缩减高格式/AUTO目标。
最终安装A（65283 G305/node1、T301/node2）正常静止，无本任务构建/烧录/实验进程。

复现和证据：
- configs/pcm-body-checked-copy.json、body-checked-copy-software-20261119-r1/
  sdk-node{1,2}-command.json/candidate-freeze.json，2SDK ELF/map/固件/linked audit；
  构建35模型/1439工具与标记纠正后1441工具分别记录，不算硬件通过。
- readiness-body-checked-copy-20261119-r1固定matrix-plan/round JSON/实际argv、
  原matrix-run异常及matrix-continue、首A独立review/continuation及逐轮安全读回。
  control-body-checked-copy-*/两端原UART/campaign/control-result及完整flash/snapshot。
- 独立离线：
  `python3 artifacts/ws63-audio/body-checked-copy-hardware-20261119-r1/seal.py`
  review.json/summary.json、byte实际ELF见证、原FAIL与纠正、observer源码、raw UART/
  固件/快照/测试命令共同绑定579输入SHA，seal已逐一复核无变更。无第三方RF结果。

本节点证实局部复制缩短及受限生命周期/资源行为，未完成整体音频目标。下一步回到
现有R1链/原生RX→Host的等待与投影/准入前处理，基于同代次现场排查主要剩余开销；
不再叠加无效控制检查点。随后继续正式BODY异常取消/断链/复位后的安全恢复及正常
参数更新/实际读回/AUTO，原长测、校准时延、安全/普通SLE/高目标/互通门槛不变。

## 2026-12-14 周期接收通知和宿主任务归属

原 301／305 时序记录能给出本机入队、宿主投递、进入回调及取出边界，
缺少通知时的真实工作槽状态。沿用原四个迟准入观察槽，周期 BODY 且同时
开启接收准入、排队延后、接收排空、源准备和服务计时的构建才记录
`R1_RX_WAKE`。不改变 309 的原厂单播配置。每条和 `R1_RX_CHAIN` 按
代次、接收 epoch、事件组、序号及槽绑定，通知序号在原 FIFO 锁内只许推进一次。
宿主生产者可能先预占、后发布，故 token 和 post 分别保存。撤销、跨代、
溢出、歧义和未留存的样本不能计作取证通过。共享通知来源没有逐帧因果保证。

原生 RX 不新增时钟读取，Host 在预占时多取一次本机时间。静态 RV32 布局
估计增加 664 B，含 12 个 FIFO 槽和四个观察槽的各 40 B，以及 24 B 工作状态。
打印复用任务退场出口，无新增 PCM 槽、credit 或准入宽限。以实际 ELF 复核
可执行代码、静态开销和栈，并在板端验证时序影响后才能评价收益。

基线 1e20f6bf3。独立保留未插桩的 deadline-defer 回归。两套主机开启
ASan、UBSan 及泄漏检查，分别 1823/1823 和 1824/1824，Python 57 项通过。
两轮旧 UART 不能提供新增行，现有解析与失败结果保持。证据根目录为
`artifacts/ws63-audio/`。原始定向验证见 `periodic-rx-wake-20261214/`。
完整验证见 `periodic-rx-wake-host-20261214/distinct/`，父目录清单 SHA-256
`e916719ca96fc3bd0fc53ee868eb32ffb1a08565bc1603aaab20c016fc6b2a49`。
在仓库根用 `python3 -B -m unittest discover -s tools/ws63_audio -p test_service_timing_evidence.py`
复核解析，主机命令见该目录 host.sh，复跑使用新的输出与构建目录。
下次先复核 T301 的 SDK 版本、签名范围和板上实际前像，不能沿用旧还原包。
尚无新增 301／305 实板或性能结果。

### T301 候选 SDK 构建复核

`bf6da3b87` 依原 `rx-retention-t301-20261209` 的 82 项 argv 仅替换输出目录。
共享 SDK 构建退出 0，复核 1454 个 manifest 输入。相对历史 ELF，queue 增长
480 B、channel 160 B、work 24 B。三对象合计 664 B，未折算成整机 RAM。
实际链接中 0x29036a 记录通知、0x290370 调原通知、0x290376 登记分支、
0x2915ce 取出。固件含 R1_RX_WAKE，封包恰含一次原签名应用。

证据同在 `artifacts/ws63-audio/`，目录 `build-periodic-rx-wake-t301-20261214/`
含 driver-command.json、ELF、map、签名、FWPKG 及完整清单。
ELF SHA-256 为 `2ff0934d7507d2486adfb72a96e96a476471b53856fb94b8bfbde4b66bde5e4b`，
签名 SHA-256 为 `52c643d3025cdfc77dfc394a594bec8757822ca6db4c5ec2c962ff9a128041b3`。
运行 `python3 -B artifacts/ws63-audio/check-periodic-rx-wake-t301-20261214/check.py`
只读复算，清单摘要 `738164f27a7d269b3df6c8a3446a1e1e6cd9759f008bd15442144e6f11e05086`。
1785728 B 签名在历史 [0x230000,0x3e4000) 余 128 B。本轮未写板。
相同参数不足以消除 3520c7b3c 至本候选的其他源码差异，不认定为单变量实测。

### 2026-12-14　G305／T301 标准周期 RX_WAKE 实板 1/1 FAIL

冻结于 43c769942，候选源 bf6da3b87。保留 2026-12-09 的 IRQ 对照失败。
证据路径相对于 `artifacts/ws63-audio/`。固定条件及实际命令见
`periodic-rx-wake-ops-20261214/acceptance.txt`、`periodic-rx-wake-field-20261214/plan.json`。
G305 的 [0x230000,0x3e3000) 读回
`2d7a9a715887e30538cc573ca2b7dc380274fac0e965936cfd9aea10bcf12e1c` 保持不变。
T301 烧录后 [0x230000,0x3e4000) 读回
`8e3aaf216422b93868e6de0811bcc11b3634bc79375906b8ab25dea2ee16b03c`，
逐字节等于签名加 128 B 擦除尾。原区恢复包 restore-t301.fwpkg 已保留，未回退。
原始 UART 在 `control-periodic-rx-wake-field-20261214/`。
两端加密周期 320 B / 10 ms，60 ms 缓存、本地 2 ms，各两段名义 30 s，
仅一次窗口，实际观察 115.202 s。未追加试验或 RF。

第一代两端 READY。G305 第一帧生成 3342543 µs，末帧 26732530 µs，
跨度 23.389987 s。2340 次公开提交等于 2234 次安全归还 UNCONFIRMED、
105 次本地过期和 1 次取消。2353 个 RX 描述符中 62 个错误，
1564 次载荷入队并取出。141 次准入迟到，1423 次周期派发中另有
1 次迟到。1422 次正式有效接收共 455040 B，实际消费 1422 次，
重复与内容错均零，另有 908 次补零。四个留样的独立内容校验通过。
没有逐帧证据把 908 归为同一原因。接收至消费返回为本地
60185～66542 µs，全部缺跨端校准，不能判端到端时延达标。

G 同一代次的计数及 ELF 支持这样的顺序。2296 为反推的最后一次合格同步组。
已闭 2297～2351 共 55 组连续缺失，第 32 个缺口在 2329 关组时触发失同步。
2353 才有父图未批准、已结算，step 6 返回 −3。两轮均是失步先于该拒绝。
这不足以将整段缺失归因于换图、T 复位或固定信道。
G 故障冻结的公开分区归零、credit 恢复 2，完整活动端点报告缺失。
T 计划复位结束后出现新的 BOOT，历史由 0x1a 变到 0x19，含新增 WDT 位。
未保留 T 原代唤醒记录、正式回调数或资源账目。两端读后均恢复运行且处于
静止状态，不能据此补 T 的原代账。正常 STOP、第二段 START、RELEASE 均未通过。
下一证据应在同一个 T 时钟下保留复位前 Host、IRQ、父链与喂狗进度。

从仓库根离线复核。清单摘要
`7582e88625b4bb2a72db27feff32610ffadb9bd40c5d3bf5eab2a80aca754213`。
`paired.sha256` 固定本轮 255 个原始文件，旧轮只取原清单中本地 259 个文件。

```sh
d=artifacts/ws63-audio/periodic-rx-wake-result-20261214
(cd "$d" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$d/paired.sha256"
python3 -B "$d/review.py" | cmp - "$d/review.json"
```

#### 2026-12-14 T301 看门狗前进度，独立窗口冻结

上次 RX_WAKE 的无在线 AP1 窗口已经结束。原 T 代次缺失的最后进度
无法从新启动还原。此次唯一新增变量是 T 侧在线只读 AP1，目标是区分
Idle、Host、IRQ、父图入口和 ACB 批次各自是否仍在推进。保留原失败及
计时，调试总线的扰动另计。原 G305／T301 固件及应用范围不变，须先实读
全区、核对归还和恢复运行。无刷写、无注入、无 E310 或方格操作。

一轮观察，原 control_campaign 的两个起始复位，各端名义两段 30 s，
观察 115 s。加密周期 BODY 320 B/10 ms，60 ms 缓存、2 ms 本地门槛不变。
两次复位均完成后，T301 最多 104 个观察位置、原 250 ms 休眠，开启四种
已有辅助计数。任一看门狗状态非零即保存该次不完整读数并停读。第二次启动、
CPU 或所有权异常、读错和超时也停止后续读取。观察进程退出不打断媒体；
无自动重试。只在进程均退出、两板空闲后核对退场。不能撤回在途总线操作。
两端交付、码流、补零、STOP、RELEASE 和资源验收不变，不跨板相减。

`tools/ws63_audio/watchdog_window/README.md` 有离线命令和输入要求。
16 项拒绝边界、14 项 Jim Tcl 夹具、3 组进程联演通过。单次 fuser 合并查
四节点保留 PID 与端口对应，歧义拒绝。实装 OpenOCD 的 noinit 本地脚本
验证命令支持，未连接目标。执行配方和离线结果在
`artifacts/ws63-audio/t301-watch-before-20261214/`，17 项 SHA256SUMS
摘要 `073cd39c6bf3b3704ee4d764a18c3e9afa98433ebe1ee428c570bcc6df080162b`。
预定原始目录为 t301-watch-20261214 和 control-t301-watch-20261214。

### T301 原代进度观察结果（2026-12-14）

**1/1 FAIL，窗口已用完。** 观察器取自 c519156fe，未更换在板应用。
准备阶段第一次字段集合核对漏列 frozen_credits，保存 preflight-stop.txt。
preflight.py 复核原读数及额度后才放行，未重复启动。T 为 RX_WAKE，
G 为 map-tx-cursor，按物理序号核对整区。原始证据均在 artifacts/ws63-audio 下。

|目录|SHA256SUMS 摘要|用途|
|---|---|---|
|t301-watch-20261214|56219ff5b12b92a57d3e90ad321db7ea57f0b36ad71cb20e3345136fa13e804e|准备、原代 AP1、终点停读、两端退出和重启后快照|
|control-t301-watch-20261214|3d586a031e6c11076a3e7980bde24f6152c30442d4e85555e5097b2248c75971|原始双 UART、控制回执和原判据|
|t301-watch-analysis-20261214|ecc9d0cb68857da702c5d9ee9e9c58b34e72bf5ea8da446f2f795eeb15c2f5dc|该轮原始字段审计、独立复算和逐项结果|

- 实读索引 0…64 为 0/0，索引 65 前值 raw/masked 为 1/1 就停止。
  不补读后值。T 同一 UART 在字节 11020 再次启动，复位历史从 0x18 到
  0x19。退出时双端静止且 CPU 运行，只证明现场可退场，T 原代清退仍缺证。
- T 12…64 的 Idle 成功计数 5818957、RTC 217112 未再变化。以本次校准
  31749 Hz 换算，64 后读与 65 前读距该次喂狗约 14.824 和 15.093 秒。
  这组读数与配置的 15 秒一致，无法定位置位的精确时刻。52 对相邻样本
  Host enter/exit 各增加 40…59，合计各 2672，排除整个区间 Host 停摆。
  读数字段不原子，不能推断出哪一次回调阻塞或 Idle 完全没被调度。
  12→60 的已登记 IRQ 增量 18189，累计占相应发布间隔约 24.21%。
  2579 次定时通知（12→64）中 2498 次发生于 active，17 次 queued。
  实际可合并的重唤醒数仍未知。保持看门狗、入口时间和复核条件。
- T 同父链最后合格批次到父事件 1654。按 14…16 版间距投影第 17 版到
  1702，已超覆盖。G 在组 1553 拒绝未获准的版本 17，不能据此认定 T 丢图。
- G 源首末 3372625…18752954 µs，实际跨度 15.380329 秒。1539 次公开提交，
  33 次底层拒绝。底层接受 1506 笔，其中 1505 原生归还、1 取消、1506 收集、空额 2。
  TX 均无可证明的空口成功，保留 END 的 tx_error=1539。G 原生分派 1001，
  准入迟到拒绝 31，正式接收与数字消费各 970（310400 B），内容错误和重复均 0，
  补零 559。970 帧时间均 unverified，本地最大 63764 µs。T 原代源时长、
  回调与消费无证，不填零。未做 RF 或跨板校准，未通过正常停止及重启。

在根目录用本轮原始文件离线复算，运行前分别在上表目录核对 sha256sum -c SHA256SUMS。

```sh
d=artifacts/ws63-audio/t301-watch-analysis-20261214
python3 -B "$d/review.py" --closed | cmp - "$d/review.json"
python3 -B "$d/detail.py" --closed | cmp - "$d/detail.json"
```

### 2026-12-16　分开观察 Host 阶段、IRQ 和定时器到期

封存的 T301 回放位于 `artifacts/ws63-audio/host-residency-20261216/replay/`。
在该目录验证 SHA256SUMS，按 README 从仓库根复算，替换示例里的临时目录为此目录。
样本 44 的 Host 退出读数到 61 的进入读数最多覆盖 827 个回调，内层
44–60 有 839 个 Host 定时器信号。结合旧 ELF 的单发机制和全部直接臂定点，
即使带入前一笔，至少 11 次是同一回调内再次设定后到期。RX 和 sink 可能
有不同的合法期限，这个下界没有识别相同目标，更不能直接据此清除待办位。

`--pcm-host-wall` 让第一笔源任务完成后连续 192 次 Host 进入至离开的墙钟
按已有 stage 标记分摊，重复标记也单列为区间。复用同一锁下已有 TCXO 和
最外层 IRQ 累计值，不追加 IRQ 钩子、时钟读取或活动期输出。计入最后一次
标记后至下一标记前的全部工作及抢占，剩余时间不能解释为该函数净 CPU。
区分带源标记及其余调用，统计调用期间 Host 定时器信号、多次到期及退出时
只剩 0x40 的次数。后者未证明后继任务冗余。首段完成后永久封存，代次变化、
非连续 post、IRQ 或时钟异常都不能用下一段修补。退场后按 ELF 双读
`host_wall_report` 508 B，用 `tools/ws63_audio/host_wall.py` 独立检查。
不含密钥或音频数据。标记本身有开销，初段不能代表故障后段或最坏值。

构建从 `build-periodic-rx-wake-t301-20261214/driver-command.json` 取选项，
SHA-256 为 261918e55c576ac67abf232e1f00b08f797eff19bf5a348e7a8633f732651876。
两个节点仅改输出目录名、节点号、观测时长和新观察开关。保留原有看门狗、
加密、正常 STOP 与同一通道重启。短观察使用 3000 ms 两段，单独编译开关
才允许现有 30 s 系统 NMI 观察器配合该短窗口。无此开关的旧准入保持不变。
主机 `host/{host,pool}-full.log` 1838/1838、1839/1839，`tools/unit.log`
100 项，覆盖时间回绕、异常读数、连续性、计数闭合和旧快照。首个 /tmp
构建因配额失败，保留日志后移至忽略的 scratch 重建。设备结果另记。

### 2026-12-16　G305／T301 HOST_WALL 短窗口 1/1

**实板。** d209b2935，PSK 4 MHz，加密周期 BODY，320 B/10 ms、60 ms 接收目标、
2 ms 本地门槛、原信用与时隙。两个应用区 [0x230000,0x3e5000) 各 1789952 B，
含擦除填充，逐字节回读通过。签名文件 SHA-256 依次为
`1beef6ae835e7ef6805dc961a55cb3d87b5b09a4448fa5005f7a3c656109fd00` 和
`5a73caf6def8d99be54acdc41166bc02bdd16cf83cd64a4e5527518208e67012`。
60 s 为观察窗口。两段名义各 3 s，中间正常 STOP 后复用同一通道。无重跑。

| 方向 | 各段源首末跨度 µs | 产生 | 本机 TX 过期（选择、发布） | 退休 UNCONFIRMED | 正式交付且消费 | 补零 |
|---|---|---:|---:|---:|---:|---:|
| G305 → T301 | 2989947、2989863 | 600 | 56（24、32） | 544 | 246+264 | 52+36 |
| T301 → G305 | 3019937、3040005 | 602 | 181（104、77） | 421 | 201+207 | 95+91 |

原判据 **FAIL**，两端 periodic_chain 未过。G/T 各 643 个 RX 描述符，错误各 11。
T 533 次准入有 22 次迟到和 1 次 other，510 次派发。G 411 次准入有 1 次迟到，
410 次派发另有 2 次迟到。T 源另跳过 6 个计划点。正式内容错误、重复和 ISR
应用回调均 0。补零按播放时间轴计，不能拿差额归因为空口丢失。无已校准时延。
G 排空 4+4，T 排空 1+2，STOP 前后取消及尾帧过期均 0。再次 START 和最后
RELEASE 已观察，各归还两个原生额度。退场后各工作任务已释放，静止检查和
CPU 恢复均通过。未改变原窗口退出码 1。无 E310，未跑方格或 309。

**分段测量。** 每端首代 192 次连续 Host 回调。总墙钟 G 885759、T 866198 µs，
已有 IRQ 记账各 198539、175100 µs。FLUSH 标记至下一个标记或退出的墙钟为
344589、360143 µs，扣同口径 IRQ 后为 238301、245907 µs，均为最大分段。
它含 TX、可能的 RX、后续重设定时等。对带源作业另按完整两代划分，核心入口
到 TX drain 返回每段平均 G 1761、1715，T 2248、2248 µs。两种分组不能直接相加。
定时器信号 G/T 共 153/172，47/65 次调用有多个信号，退出时仅余 Host 唤醒位
17/72 次。尚不能证明下一轮服务冗余。以上都含等待和观察开销，不能换算为纯
CPU 或超时上界。短源未覆盖历史长窗喂狗失效。

**证据与复算。** 目录 `artifacts/ws63-audio/host-residency-20261216`。
build/plan.json、build/build.sh 和 operator/ 记录冻结、构建与执行。
board/old、new、flash、exit 和 post 保留应用回读与资源、阶段双读。
board/review.json 是本机统计分组，board/expiry.json 是原观察器独立复算，
八个有限采样关联通过，原质量失败。analysis/inputs.sha256 指向两个构建与
control-host-wall-g305-20261216-r1 的原 UART、固件与观察器清单。主清单 312 项，
不含可重建的 scratch，摘要 `226b722a9b98affc651b4e74c3f1c19c338c71b0f0de4c432ba5796a5849fc39`。

```sh
r=artifacts/ws63-audio/host-residency-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
old=artifacts/ws63-audio/control-cutoff-phase-g305-20261216-r1/source_distribution_evidence.py
sed "s|tools/ws63_audio/source_distribution_evidence.py|$old|g" "$r/analysis/replay.sh" | bash
```

### 2026-12-16　斜坡生成与整帧比对的实装对照

源码 `3200a0b17`，参考上节实装，保持已鉴权 4 MHz PSK 周期 BODY、
320 B／10 ms、60 ms 接收目标、2 ms 本机交付检查、每端两个原生额度、
正常参数事务及两次 STOP。新旧业务评审均不执行切换。对照只运行
G305、T301 一次，60 s 是观察窗口。无方格、309 或 RF。

主机小池 1838/1838、大池 1840/1840。按 qemu/README.md 独立调用两端
实际 SDK 链接函数。首个未装入 GOT 的尝试保留。单步 TCG 对同一跨越
16 位边界的未对齐 320 B 向量，发生器 5905→1746，验证 6868→2550，
识别含验证 7351→3033 条。均保持逐字节校验。这些计数不能换算实板时间。

两份 SDK 构建和 [0x230000,0x3e5000) 含填充的整区 1789952 B 比对通过。
签名应用 SHA-256 按 G、T 为
`54d797067e6c08d3063c7c55fbdc3027f7cc93672c2ea0ce8d1610804ab0810d`、
`ab30c483f4bb691d1d1508e30688fdf61df402add78326425f4ea763a66cf998`。

| 发送方向 | 源首末跨度 µs | 产生 | 选择／发布过期 | 安全退休 UNCONFIRMED | 正式交付且消费 | 补零 |
|---|---|---:|---:|---:|---:|---:|
| G305 → T301 | 2989881、2989877 | 300+300 | 28／38 | 534 | 246+268 | 54+31 |
| T301 → G305 | 3010389、3029889 | 297+303 | 107／133 | 359 | 133+215 | 161+83 |

原判据 **FAIL**，窗口退出 1，未补跑。按产生数计 85.67% 和 58.00%，未校准
端到端时延。T 跳过 6 个源点，第二段 303 个公开提交只有 302 次传输尝试。
全程唯一一次公开 TX 取消与差额相符。原生 359 次提交、装载、归还和领取相等，
原生取消为 0。没有逐票取消证据。两向正式内容错误、重复和 ISR 应用回调均
为 0。旧判据的时间、回调、摘要及所有权等失败仍见原 control-result.json。

T 接收侧 523 次周期准入，8 次迟入、1 次迟派发。G 有 348 次，均交付。
两方向从原生 TX 到对端周期准入各差 11。G 的 351 次 RX 入队与 348 次准入也
有差异，保留 UNKNOWN。两端各 641 个描述符，G/T 错误各 9/11。补零无法用
以上差额逐一解释。G 排空 3+5，T 排空 3+3，接收尾部无取消与过期。首次
STOP 保留关联，随后再次 START、最终 RELEASE，各代原生 free=2、无待退项。
终态两端静止及恢复运行已核。

实板生成分段均值 G/T 从 89.60/99.03 到 74.60/85.03 µs。首代 192 次 Host
调用中，FLUSH 至下一标记扣原有 IRQ 记账为 227886/245366 µs。T 两代带源作业
从核心入口到 TX drain 返回均值 2338.41 µs，上一轮 2248.05 µs。T 传输前
到期仍多，不能由生成函数指令减少推断交付率改善。计时含等待和抢占。

**复核**　`ramp-host-20261216` 的 build/plan.json、build/build.sh、operator/
及 board/ 保留冻结条件、命令和回读。analysis/inputs.sha256 关联两个构建及
`control-ramp-loop-g305-20261216-r1`。analysis/first-cumulative.py 未减累计量，
first-attempts.py 又把生成和传输尝试等同，均保留并排除。directions.py
另按代次差分，与独立观察器及全程 TX_LEDGER 和 TX_OUTCOME 交叉核对。
八个有界现场复算通过，质量保持失败。主清单 343 项，SHA-256
`197a3189bd27272e92be8264fbce882f4c8bc50b7631f4b65a87863087a92702`。

```sh
r=artifacts/ws63-audio/ramp-host-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
old=artifacts/ws63-audio/control-cutoff-phase-g305-20261216-r1/source_distribution_evidence.py
sed "s|tools/ws63_audio/source_distribution_evidence.py|$old|g" "$r/analysis/replay.sh" | bash
```

### 2026-12-16　提交前区间与旧窗口构造

**实装旧证据。** 复算 d209b2935 与 3200a0b17 的四份原 UART、固件、
ELF 和封存清单。T301 选择过期 104→107，发布过期 77→133。后者再按
两代累计的 TX_WINDOW_SCOPE 拆成复制前 75→118、复制后 0→2、暂存后
2→13。两板两轮只在第 2 代留有最初四条拒绝现场。能定位到复制前的
8 条都在最后一次原生锁取得时已晚，2 条首次超差出现在进入输入处理时，
5 条在离开输入处理时，1 条在原生锁取得时。5 条观测到最长 IRQ47 跨越
截止，3 条无有效 IRQ 记录。区间含中断和调度，样本不能外推到全部过期。

**最小变更。** 在 ws63_service_timing_submit 先分派已绑定的 BODY
发布者。独立的旧格式发布路径才构造 ws63_native_tx_window。原截止、
冻结的接收区间、单一发布入口及所有者检查不变。主机测试还验证同一
计时对象先后走两条路径时，边界相等、各自只调用一次、拒绝不重投。

**编译核对。** 基于 5d33af5a6 的差分，保留本机 WS63 SDK 编译单元
参数。旧目标文件在 +0x73e 到 +0x764 条件跳转前构造未用的旧窗口。
新目标在 +0x740 跳到 +0x356，BODY 路径省掉 4 次取数和 7 次栈写入。
两版函数均为 0x7b2 字节，编译器栈报告均为 224 B。ASan／UBSan 两池
1838/1838、1840/1840，工具测试 144/144。此处是单元编译和历史实板复算。
未运行新固件，不能认定节省了多少墙钟时间或改善交付率。

目录 host-sample-breakdown-20261216 的清单 30 项，摘要
`029fb8fba84164569212a89031f5996ada7cfbd26b107d4db62099fcc2b92781`。
compiler/cc.json、compare.log 和两组 timing.asm 对应实际 RISC-V 参数与目标文件。
review/compare.py 沿用两次原判据及封存身份，只读历史数据。

```sh
r=artifacts/ws63-audio/host-sample-breakdown-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$r/review/compare.py" | cmp - "$r/review/review.json"
```

### 2026-12-16　按绝对源时刻核对当前序号

在音频发生器的 source_index 中先验证租约、会话、忙状态和源时段。
再用现有 slot_remaining 判断 `next × period ≤ now − origin < (next + 1) × period`。
命中时商必为 next。其余情况保留原宽除法及过早／跳过判断。产生前后
分别持锁复核各自时刻，跨周期完成仍拒绝。未改变 Host 已预备帧的直接领取、
采样格式或媒体时序。没有提前生成。

**推算。** 前两次 G305/T301 各两代，共 2402 次源作业。按原路径的 ready、
used、Host 领取和跳过记录，旧实现至少 4589 次锁内宽除法，若执行轨迹不变，
其中至少 4526 次可绕开。计数是旧样本上可避免的调用次数，不能当作微秒
或还原一批失效帧。首要待证项仍是两代各自首次超过提交时限的区间。

**验证。** 基于 b8ce45eb5。本机 RISC-V 对象的 source_index 从 0x46 到
0x8c B，命中分支在 +0x72 返回，回退保留 +0x76 的 __udivdi3 重定位。
编译器报告 source_index、prepare、poll_owned 栈帧保持 32、64、192 B。
ASan／UBSan 两池 1838/1838、1840/1840，另有 2375973 个新旧结果与输出
差分相等。仅为主机和目标文件结果，未将原实板结果记给新固件。
目录 pcm-source-ordinal-20261216 的清单 113 项，摘要
`c3322ee78f58c3dc96a6ada80682f34309afe8b3d51aeb26146bfa45c53cdbab`。

```sh
r=artifacts/ws63-audio/pcm-source-ordinal-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$r/oracle/replay.py" | cmp - "$r/oracle/summary.json"
scratch=$(mktemp -d)
cp -r "$r/oracle" "$scratch/"
CCACHE_DISABLE=1 sh "$scratch/oracle/host.sh"
```

### 2026-12-16　两次 STOP 各自的提交时限观测

**已有实板证据的边界。** d209b2935 与 3200a0b17 的 T301 在复制前超过
收集截止时刻的总数从 75 增至 118。按两代各自的发布拒绝上限和保留样本
约束，第一代增量在 25～42，第二代在 1～18。旧记录无法给出各代精确值，
最后一代少量票号也无法代表整个会话。见下述目录的 review/ranges.json。

**仅在隔离的双锁 BODY 重启候选启用。** 以 1de1c66ae 为基线，
`--pcm-tx-cutoff-trace` 只对已被原生复制前保护拒绝的项目计数。沿用同一次
尝试的原有取时，按输入检查入口、检查出口、原生入口、取得锁、复制资格
的顺序记录首个严格大于 through_us 的观测点。等于仍在窗口内。无法核对
尝试身份、时间缺失或倒退归 unknown。观察包含抢占及等待，不能由此确定
某条指令的成本。未加取时点，未更改检查、r1、缓存、额度或返回值。

原生所有者每次暂停且为空后读累计数。退休后由任务输出两行 CYCLE_TX_CUTOFF。
离线读取核对两代的父链、会话、原生代次、各两份所有者记录、两笔空闲额度、
各阶段差分、最终窗口计数及同票号样本下界。未知或观测不全让本项失败。
未能归入四种窗口拒绝的发布结果另列 unclassified_publish。主验收独立。

**软件结果。** 两池 Clang 检查 1838/1838、1840/1840，工具 237/237。
原生 C 夹具覆盖端点相等、倒退、错代、暂停恢复及拒绝不动 EM。旧原始记录
以原参数回放逐字节相同，要求新字段时缺版本而失败。首次额外启用
`--replay-current` 时多出三项读者信息，已保留比较差异。原质量判据仍失败。
此处无新 SDK 或硬件结论。native-publish-stage-20261216 共 27 项，清单
`c2a94a008825200485f7f2685448c2960fcafc88d8913ee8642e944ee9a6a427`。

```sh
r=artifacts/ws63-audio/native-publish-stage-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
old=artifacts/ws63-audio/control-cutoff-phase-g305-20261216-r1/source_distribution_evidence.py
sed "s|tools/ws63_audio/source_distribution_evidence.py|$old|g" "$r/replay.sh" | bash -s -- "$(mktemp -d)"
```

### 2026-12-16　6351bed6c 双 WS63 复制前截止点实板结果

**实板 1/1，原质量判据 FAIL，不重试。** 与方格／309、E310 窗口独立。
以 `artifacts/ws63-audio/` 为根。冻结的 `cutoff-phase-20261216/build/plan.json`
摘要 `f1bb59d88589eb5b687414c721c61d433c063d934b93fa3a40fd874d259bd7aa`。
源码 `6351bed6c33fbc0e18ca28c2b552aa838b7f6c4d`，受保护 4 MHz，
320 B／10 ms，接收目标 60 ms，本地派发门槛 2 ms，保留原 r1 与两笔原生额度。
未启用 AUTO。两份 SDK 固件均构建、链接核查、备份及烧录成功。
两端分别逐字节核对应用及填充 `[0x230000,0x3e5000)` 共 1789952 B。
板上保留新候选。签名应用 SHA-256 如下。

| 设备 | 长度 B | SHA-256 |
|---|---:|---|
| G 23121305 | 1788160 | `5cd8338eee08d9bd03c6d3a92cbeee83371712367e416d5f8aa9bae8845f70ea` |
| T 23121301 | 1788224 | `b8b2b52ed982faa1fe4c5f2eb74543ec2543e3b7f6a53e7ecf5c799c1446874a` |

每端两段各名义 3 s，60 s 为观察窗。下表时间为各端本地首末生成跨度，
交付率分母为实际产生帧。T 另有 7 次源跳过。消耗数包含正常 STOP 的尾帧。

| 方向 | 两段跨度 µs | 产生 | 选窗过期 | 发布过期 | 安全退休 | 对端入队 | 周期准入尝试 | Host 准入迟到 | 正式有效交付及消费 | 补零 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| G→T | 2990108 / 2989882 | 600 | 53 | 42 | 505 | 504 | 504 | 7 | 231+266，82.83% | 100 |
| T→G | 3000242 / 3019920 | 597 | 97 | 87 | 413 | 411 | 409 | 2 | 186+221，68.17% | 186 |

两向正式回调内容错误和重复计数均为 0。原生错误描述符 T 1、G 2。
退休到入队缺口 1、2，另有 G 入队至周期尝试差额 2，均不能靠总量指认具体
丢失包或补零归因。两端 TX 结果均为 UNCONFIRMED。未见播放过期丢弃或
STOP 取消，但从完整帧记录下界到消费返回已超过接收目标的 T 为 497/497、
G 为 406/407。该值含执行与等待，未作两板时钟校准。正式计数有交付，
原独立内容抽样、时序和完整周期链判据未通过，不能作为按期交付结果。

两次 STOP 尾帧消耗 G 5+2、T 3+3，首停保留关联，原生代次 1 上复用
第二次 START，最终 RELEASE 解除关联。各暂停点原生空闲 2、在途 0，
两端终态静止。Host 栈观测峰值 G 3988、T 3960 B，容量各 8192 B。
原始 `control-cutoff-phase-g305-20261216-r1/control-result.json` 保留
`periodic_restart_lifecycle_observed=true`、`periodic_chain_observed=false`。

**新观测通过，不改变原判据。** 下表取两次暂停累计数的差分，列为首次观察到
已经超过截止点的位置。复制前共 123 次，未知 0。另有复制后 1、发布时 5。

| TX 及代次 | 输入入口 | 输入出口 | 原生入口 | 取锁后 | 复制资格 |
|---|---:|---:|---:|---:|---:|
| G 1 | 11 | 11 | 2 | 2 | 0 |
| G 2 | 6 | 4 | 0 | 0 | 0 |
| T 1 | 26 | 18 | 3 | 0 | 0 |
| T 2 | 22 | 16 | 1 | 1 | 0 |

114/123 最迟到输入检查出口已超时，另有两端合计 150 次在选窗阶段过期。
仅放宽后续复制保护不能补回这些帧。仅末段的 SOURCE_JOB_SCOPE 在本地
3000 µs 预算上，G 300/300、T 301/301 超出，峰值 6784、14650 µs。
应先分清进入后端前的服务刷新、选窗和返回时间。旧 `TX_drain_to_flush_return`
残差还含后端前部，不能全部归于 TX 后等待。相对 3200a0b17 有多项改动，
本次不能据交付数变化推断单项优化效果。

**离线复算。** 目录清单 286 项，摘要
`543843f79406c28cf5bd33c9ce255a435e592b374c646ec648cfce10cf72d4fb`。
`analysis/inputs.sha256` 固定两个构建目录和控制目录的清单，`build/link.json`
保存链接证据，`board/expiry.json` 为两次暂停分项结果。下列命令不接触板子。

```sh
r=artifacts/ws63-audio/cutoff-phase-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/analysis/replay.sh"
```

### 2026-12-16　复核 flush timing 的两端边界

**更正旧报告的字段解释。** `ws63_platform.c` 在会话刷新后才记录
`flush_step(0)`，在 TX 处理后记录 `flush_step(1)`。按
`ws63_native_work.c` 留存的时间戳，同一段流的分解如下。

```text
flush 入口 → 会话刷新返回 → TX 核心首个时钟 → TX 处理返回 → RX 及后续工作 → flush 返回
           A             before_sum        core_sum                     B
第 4 相位累计 − before_sum − core_sum = A + B
```

旧 `TX_drain_to_flush_return` 实际为 A+B，旧 `due_to_TX_drain_return`
漏计 A。保留封存原件。`--budget-partition` 的嵌套报告改为版本 2，
精确报告合量，分别给出 A、B 及返回点两侧的互补区间。无本代样本时 A
只能取 0 至 A+B。仅末段匹配同一父链、代次、任务总数、票号、post、
样本位置和原时刻后，才能使用该段的完整前缀与分项最大值。若最大值尚未
在前缀出现，余项至少包含一次该值，至多为余项数乘该值。再用 B 的两段
范围反推 A 并求交。观测缺损或矛盾时不作成功判定。

**只读回放。** 6351bed6c 一轮的计划源时刻到 TX 处理返回，四组均值区间
依次为 G 第一段 3449.38～4168.11、第二段 3308.45～4066.60、T 第一段
4318.50～4853.47、第二段 4100.76～4762.67 µs。连同 d209b2935、3200a0b17，
12 组均值下界最小 3148.14 µs，已超过本地整项 3000 µs 预算。仅缩短
TX 后的工作无法让这些原样本满足预算。含抢占和拒绝路径，未证明单帧
超时位置、纯 CPU 成本、空口失败或最坏时延。

289 项主机测试通过，60534 组穷举的真实分项均落在区间内。三轮旧 JSON
逐字节复现，除分区外报告完全一致，原观察器和三轮质量 FAIL 保留。
无新构建、实板或 RF 采样。前文三个旧回放用 6351bed6c 随轮留存的脚本
读取版本 1，未修改归档。版本 2 复算目录 25 项，清单 SHA-256
`9963d71ca501419df6e808455532d60b6f25154e915a7c1e3bf1f506a5944afb`。

```sh
r=artifacts/ws63-audio/flush-boundaries-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/inputs.sha256"
bash "$r/replay.sh" "$(mktemp -d)"
```

### 2026-12-16　同一 SDU 选窗中的相邻候选

**定位。** 重放 host-wall、ramp-loop、cutoff-phase 各两端的第二段记录，
逐行核对父代次、源代次、票号、分派结果和切换边界。每端留存 8 笔，
46/48 的目标组为当前组加一，2/48 为当前组，均已过两次参数生效点。
旧路径针对这 48 笔会做 94 次单组静态准入。只代表留存前缀，不能推算
全程调用次数，也未从墙钟分离出该函数的 CPU 时间。

**变更。** 仅限同一次完整 SDU 回执搜索。前一候选通过全部检查、回执在
窗口之后且继续检查同一时间轴的紧邻组时，沿用上次已验证的单组单包形状
和下一开窗点。限私有候选自身的 `next_opening`，用 39 位组号复核相邻性。
新调用重做准入，协商边界按旧轴末组、新轴开点和新轴首组分别检查。
不保存跨调用状态。保留时钟投影、实际截止点、实时安全、租约和安装检查。

**验证。** 以 89a051498 为旧实现。30 万组 C 差分的返回值及结果一致，
含 160030 次拒绝。静态检查 510421 → 329355 次，投影各 1132855 次。
新增单测核对原窗口和后两组的 3、5、7 次投影，跨轴 3 次准入及 9 次投影，
同地址新回执被拒时输出保持不变。两种池配置的 Clang ASan、LSan 和 UBSan 分别通过
1838/1838 和 1840/1840，工具 95 项。目标编译器独立对象中投影函数
362 → 414 B，栈报告维持 96 B，上层回执函数维持 240 B。非调用链峰值。
RV32 首次 24 项均在本机套接字权限处失败，原记录保留。相同用例 r2 的
明文和受保护夹具各 12 项通过。实际执行 C 所有者、原厂构造器和计数函数，
分配、时钟、MIC 查询、链表和退休仍为夹具。没有本次改动的实板耗时、
业务交付或密码引擎结论，原三轮 FAIL 不变。

原始清单 117 项，SHA-256
`e53debfc343249dfb93a149972adf052ae5e0cc15769a0acb30daf2182c5cb87`。
只读复算使用新临时目录。完整 RV32 参数见两轮的 commands.json。

```sh
r=artifacts/ws63-audio/collect-adjacent-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/inputs.sha256"
python3 -B "$r/san/evidence.py" | cmp - "$r/san/first/paired.json"
tmp=$(mktemp -d)
cp -r "$r/san" "$tmp/"
sh "$tmp/san/host.sh" | cmp - "$r/san/result.log"
```

**6c8384925 两端 SDK 构建。** 复用 6351bed6c 的两个节点命令。清单中
`native_*` 和 `pcm_*` 配置相同。独立核对 FWPKG 表、表头 CRC、分区地址、
两段内容与末尾填充，应用文件与各自包内应用逐字节一致。未烧写。

| 节点 | 选窗静态准入调用 / 相邻分支目标 | 签名应用 SHA-256 |
|---|---|---|
| 1 | 0x25f93e / 0x25f948 | `91e9fecce231a8f7a77c142416956a2cd5547280f1cb7a7c692af12ece66f924` |
| 2 | 0x25f9ae / 0x25f9b8 | `e32099f08c416eafb58c6efb6ece823a97db5a79c9b3b5049b629c28ba597e5a` |

最终 ELF 定长符号中，投影函数由 338 增至 390 B，仍有三个投影调用点。
回执函数、静态准入、path 和 cycles 大小不变。离线核对新旧清单和代码，
完整 ELF、map、签名及 FWPKG 摘要在 linked.json。原构建命令见 build.sh，
重新生成时须另取未用的输出目录名。12 项清单 SHA-256
`73cb29947cbca8291d1f159b500fa94efcde4ed554aec309ec25015946fd478f`。

```sh
r=artifacts/ws63-audio/collect-adjacent-sdk-20261216
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/inputs.sha256"
PYTHONPATH=tools/ws63_audio python3 -B "$r/build/link.py" | cmp - "$r/build/linked.json"
```

### 2026-12-17 入队后尚未预约的等待

以 `d478d5b68` 为基点。重放 G305／T301 的 host-residency、ramp-host、
cutoff-phase 三轮封存结果。40 次迟准入和 3 次迟派发中保留 17 个样本，
其余 26 次无逐帧归因。14 条入队链里有 6 条 T301 样本满足同一代次连续
两次 Host 投递之间入队，通知写事件成功。组号依次为 132、121/172/187、
166/276。前次退出到复制结束 525～567 µs，复制结束到预约 3762～4791 µs。
预约时 6 条均过本地投影目标，5 条已过目标加 2 ms。假定预约后的实测时长
不变，单独扣去整个关联定时器迟到量仍晚 84～1025 µs。此推算不证明
定时器归属或任务占用。前 192 次投递的 AP1 记录未覆盖这些间隔。

沿用诊断构建 `--pcm-host-wall` 和既有迟准入前缀容量。任务在
`source_host_leave` 和预约点复用同一个锁区内的时间戳，读取外层中断
累计微秒数，使用 24 B 快照。在原 R1 退场输出中按槽增加 `R1_RX_GAP`，
不加中断打印、媒体队列或新唤醒。读取失败保留零 token。新清单要求
reserve IRQ v1、Host wall v1、累计 IRQ v2 和 RX drain v4，混合版本、
身份冲突、计数非法或缺行都不能作完整观测。旧版不回填。

令 X、Y、R 为前次退出、入队复制结束、预约，d 为 X 到 R 的无符号 32 位
中断累计差。只在同代连续、通知身份一致、无取消、X ≤ Y ≤ R 且
d ≤ R−X < 2³² µs 时，对 Y 到 R 内受到跟踪的中断给出区间
`[max(0,d−(Y−X)), min(d,R−Y)]`。余量仍含未记录的中断、等待、抢占及代码。
X 早于实际解锁，Y 早于发出通知，R 早于进入厂商队列。保持后段开销时，
严格准入所需提前量为拒绝时刻减目标再加 1 µs。上述区间不能证明 CPU 耗时、
物理时延或丢失根因，也不改变准入、播放和整轮判据。

封存路径 `artifacts/ws63-audio/host-wake-gap-20261217`。32 项清单 SHA-256
`08d30da6fb5cff2fbc92606e901c9f73c3b0c0a38fd5df7d476937a9c6dadbb9`。
两种池的主机消毒器测试分别通过 1849、1851 项，Python 406 项通过。
六份历史 UART 解析与基点逐字节相同，ramp-host G305 仍无对应迟准入
样本。此处没有新 SDK 或实板结果。重放从仓库根执行。

```sh
r=artifacts/ws63-audio/host-wake-gap-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/source.sha256"
python3 -B "$r/irq/replay.py" | cmp - "$r/irq/replay.json"
PYTHONPATH=tools/ws63_audio python3 -B "$r/legacy.py" | cmp - "$r/legacy.log"
bash "$r/tools.sh"
```

### 2026-12-17 预约间隔候选与单轮条件

候选源码 `9540a26e293f1c6fff7c5453a0a3dbb1a7360d56`。
`artifacts/ws63-audio/host-gap-sdk-20261217/build/` 留存串行构建命令、
结果和双端离线准入。相对 strict-receive 的 native、pcm 和 radio 清单，
仅增加 reserve IRQ 版本。两个 ELF 均在退出时间戳后和预约时间戳后
调用锁内读取。静态暂存 24 B，保留 508 B AP1 记录。业务评审 26 个链接
检查各自通过，保持只评审。FWPKG 校验覆盖表头 CRC、实际地址、长度、
签名应用全字节和填充。未对 CPU 开销或硬件作通过判断。

| 角色与节点 | 有效签名长度 | 签名应用 SHA-256 |
|---|---:|---|
| G 23121305 node1 | 1789056 | `9cf90eb6f12ed7a9347f1193baa306116b03fb79f66afc81912ea18c60f62024` |
| T 23121301 node2 | 1789184 | `ccf40fe7648fb782dca1d92a64822cdf6f8b43023425915eedeeb8ac523c4fd1` |

冻结 `host-gap-20261217/build/plan.json`，摘要
`4fbf96259a82750e82e5a604a50a30f4e129f878b95d3282b150a0b0b17a6f85`。
只用上述两板，先核对空闲和上轮退休、固件、分区及原应用全区，准备恢复包。
写入和逐字节回读仅限应用区间 [0x230000,0x3e5000)。只在两端各自孤立
发现超时后核对静止和复位历史。两板配对只做一轮，不重试。
4 MHz PSK，正常鉴权加密，320 B PCM、10 ms、周期 BODY，60 ms 缓冲，
2 ms 本地门槛，正常 STOP 后同通道再次 START。两段各名义 3 s，
复位后观察 60 s，源跨度另读。媒体运行中不暂停，退场后读保留记录。
不操作方格、309 或 E310。

冻结原始判据及所有失败。先分别核对正常退场、源、正式交付、实际消费、
迟到、补零、取消、TX 退休与 credit。两端 192 次任务留存和两段提交
预算独立核对。若出现保留的迟准入，按前述同代、连续条件判中断区间，
缺记录或无相应间隔则证据不足。多项实现差异不能归因为一次优化。
独立于跨芯片 MIC、上层质量门槛、AUTO 与长测。

```sh
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio
r=$a/host-gap-sdk-20261217
for d in "$r" "$a"/build-host-gap-node{1,2}-20261217-r1; do
  (cd "$d" && sha256sum --quiet -c SHA256SUMS)
done
sha256sum --quiet -c "$r/inputs.sha256"
python3 -B "$r/build/link.py" | cmp - "$r/build/linked.json"
~/.hs-fbb/venv/bin/python3 -B "$r/build/pair.py" | cmp - "$r/build/pair.json"
```

### 2026-12-17　Host 等待实板对照，G305／T301，FAIL

源码 9540a26e2，冻结 dd4750c11。两轮单板孤立启动均在发现超时后静止。
配对只执行一次，首段、STOP 后同通道再 START、RELEASE 及资源退场有记录。
两端各 1,789,952 B 回读，包括尾部擦除填充，均与计划相同。签名镜像摘要如下。

* G305 `9cf90eb6f12ed7a9347f1193baa306116b03fb79f66afc81912ea18c60f62024`
* T301 `ccf40fe7648fb782dca1d92a64822cdf6f8b43023425915eedeeb8ac523c4fd1`

| 发往 | 两段源首末跨度 µs | 产生 | 选择过期 / 发布过期 / 其余未下交 | 原生退休 | 对端周期准入尝试 | 准入迟到 | 正式交付 / 消费 | 补零 |
|---|---|---:|---|---:|---:|---:|---|---:|
| G305 → T301 | 2989975 / 2990088 | 600 | 134 / 115 / 时钟拒绝 1 | 350 | 342 | 14 | 328 / 328 | 269 |
| T301 → G305 | 3020039 / 3040081 | 603 | 146 / 107 / 下交前取消 1 | 349 | 333 | 0 | 333 / 333 | 259 |

按产生数计交付率 54.6667% 和 55.2239%。内容错误、重复、派发过期、
RX 取消及过期均为 0。T 源另跳过 5 个产生点，接收时轴跳过 1 个位置。
两向的原生至准入差额 8、16 保留 UNKNOWN，不能与 T/G 错误描述符
11、14 或补零逐帧相认。两端均无 credit、队满或安全拒绝。所有 699 笔
原生提交均装载、归还、收取，空闲槽各 2，在途为零，空口结果均 UNCONFIRMED。
公开端退场后 credit 为 0。两板各保留 192 次 Host 执行，工作计数平衡。

T/G 完整接收起点至 sink 返回分别为 60492～69269 / 60228～67632 µs，
所有返回均超过本地 60 ms 目标。相对各自计划消费时刻，返回最迟
9700 / 7357 µs。包含回调耗时，不能判定源生成至消费的单向时延。
原 `periodic_restart_lifecycle_observed` 为真，`periodic_chain_observed`
与总体质量仍为假。独立回读不回写旧验收器的 `installed_image_proven`。

**首代 T 的迟准入。** 保留最早 4/14，未记录 10 次。下表为本地墙钟 µs。
中断上下界仅在相邻 Host 轮次、相同归属且队列发布位于两端点之间时计算。

| 事件组 | 发布至保留 | 其中跟踪 IRQ 区间 | 保留至决定 | 决定晚于目标 |
|---:|---:|---|---:|---:|
| 138 | 4817 | 4194～4817 | 1332 | 3790 |
| 158 | 4815 | 4233～4815 | 1379 | 3859 |
| 160 | 4804 | 4168～4804 | 1302 | 3774 |
| 182 | 5118 | 与上一轮尾部重叠，缺界 | 1156 | 3900 |

前三帧到 Host 保留时已迟到 2458、2480、2472 µs。跟踪区间足以容纳
达到严格准入所需的提前量，具体中断源、可消除的耗时和因果关系待查。
G 无迟准入样本。没有移动 r1、2 ms 门槛或播放目标。

原始试验 `control-host-gap-g305-20261217-r1` 清单 155 项，SHA-256
`391a7ee2a30abf8898a611fa64d31a24677842136e989671e4cc7efd4c5b47ee`。
`host-gap-20261217` 清单 306 项，SHA-256
`c70e6c8eff4403aba1db96083ac6aa0b72f76774436b704e642217cfa5a7fa45`。
详见 build/plan.json、board/new、board/post、board/final.json 和 analysis。
初次离线核算沿用旧轮 failed=0 断言，在 G 首段失败。保留 directions-first
脚本及日志。新核算逐段要求对应的 1 次时钟拒绝、1 次失败及其余原因均为零。
原控制器退出 1，零重试。以下仅重放归档，无设备操作。

```sh
set -eu
r=artifacts/ws63-audio/host-gap-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/analysis/replay.sh"
```

### 2026-12-17　同轮取时和截止点复核，定时回调减写

**原实板的离线复核。** G305 第 1 段一次 Host 取时超时，未回退。T301
先后 10 次超时，Controller 副本均可用，1 次接受（第 1 段票 183，
counter 204）。由 T 的非过期拒绝数为零可推断其余 9 次已含在 253 次
过期里。不能再累加。Host 原始超时共 11 次，最终时钟阶段拒绝 1 次。
当时未保存 G 首段锁存轮尽与采样跨度超 1000 µs 的区分证据。

以每段 TX_REJECT 与同代暂停边界的累计差分，502 次过期首次越线如下。
其中“取时后”包含取时前等待及读取返回后的工作。只保留第二段各 4 个逐票
样本。6 个样本有记录到 IRQ47 覆盖截止，另 2 个的最长区间在截止后开始。

| 领取 | 取时后 | 选窗后 | 输入进入 | 输入返回 | 原生进入 | 加锁后 | 复制资格 | 复制后 | 发布 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 48 | 115 | 117 | 112 | 59 | 12 | 1 | 2 | 12 | 24 |

T 接收事件 138、158、160，发布至定时回调读钟的跟踪 IRQ 时间下界为
4094、4101、4029 µs，读钟至 Host 保留只有 100、132、139 µs。假设仅
消除读钟相对定时到期的全部迟到量，保持后续墙钟间隔，距严格准入仍差
1098、1178、1102 µs。只累计最外层 IRQ，不能细分单个中断、嵌套或连续中断。
事件 182 与上一轮 Host 尾部重叠，不能这样算。发送端样本不能替代接收侧归因。

**实现。** 旧 T301 链接指令 0x2a6108～0x2a6110 在参数判定前清 88 B，
0x2a62be 起有效分支再清后 56 B，重写前 32 B。两次调用同一清零入口。
在 `ws63_native_work_observe_deadline` 的锁内，将仅含 serial 的失效值
移入无效退出。有效路径仍完整初始化和保存首个匹配的到期记录，未新增时标。
此处位于上述回调读钟之后，不能解释主要等待。实际收益待量测。

以 9221bd29d 为基础，Clang 夹具核对带 arm/IRQ 的有效记录、无效输入、
旧首发查询和下一次有效记录。两池主机 1849/1849、1851/1851 通过。
初次 GCC 单文件编译触发原夹具的 shadow 警告，保留 old.log，随后的单文件
与全量检查使用工程原有 Clang。未新增实板窗口，保留原始 FAIL。

```bash
set -eo pipefail
r=artifacts/ws63-audio/host-gap-local-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$r/tx.py" | cmp - "$r/tx.json"
python3 -B "$r/rx.py" | cmp - "$r/rx.log"
```

清单 25 项，摘要
`27b2dc0cfac7731fae20e6c473e0fb1358f8f248bf97720f307ce552fec628d9`。

### 2026-12-17　Host 复核候选的双端 SDK 与实际链接检查

源码 `9a7e528c311bb657f03d03484a4c3ae47fa99dc0`。沿用前次 host-gap
两端的周期加密 320 B/10 ms、60 ms 目标、2 ms 工程门槛、重启和无线参数。
两份构建、打包和业务预算的 26 项链接检查逐端通过。离线配对准入通过，
设备会话在回放脚本中禁用。未再烧录、采样或判定性能，原实测 FAIL 不变。

| 目标 | 签名应用字节 | 签名应用 SHA-256 |
|---|---:|---|
| node1，G305 | 1789184 | `967c911ab50a1f3c615d2e1efc09284b6d6e30fc047a2cfab776e666c1a9a75b` |
| node2，T301 | 1789312 | `5934d094de21f437cb11339a89b3e9a8822f27baca98f7b1612180ae7881b1e1` |

用两代同角色 ELF 的函数边界比对反汇编。两端的 `audio_poll` 在 `rx_poll`
后检查 STOPPING，再决定是否推进排空（323a15b02）。候选查询保留两处
时隙余量检查和原生不支持位（e2d9f9b03）。到期观测中，88 B 清零参数
只在无效出口保留，地址依次为 0x2a6244、0x2a62b4。有效路径仍设置
56 B 尾部和 8 个字的前缀。以上为链接证据，未测 IRQ 锁内实际节省时间。

归档目录在 `artifacts/ws63-audio/`。两份 `build-host-recheck-node{1,2}-20261217-r1`
分别保留 1413、1410 项。新旧四份清单的摘要见 `builds.sha256`。
本次 23 项复核清单摘要为
`be41ad4781656953245ca0bdb72b8969aef645c82ce7a7a166af5bd0673954ed`。
完整 SDK 命令保存在 `build/build.sh`，重新构建须使用新的输出目录。
在仓库根执行以下只读复核。

```bash
set -eo pipefail
export PYTHONPATH=tools/ws63_audio
r=artifacts/ws63-audio/host-recheck-sdk-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/builds.sha256"
while read -r digest manifest; do
    (cd "$(dirname "$manifest")" && sha256sum --quiet -c SHA256SUMS)
done < "$r/builds.sha256"
python3 -B "$r/build/link.py" | cmp - "$r/build/linked.json"
python3 -B "$r/build/paths.py" | cmp - "$r/build/paths.json"
~/.hs-fbb/venv/bin/python3 -B "$r/build/pair.py" | cmp - "$r/build/pair.json"
```

### 2026-12-17　区分周期 RX 等待中各类外层中断的占用

前述 T301 的 3 个可界定样本没有分项真值。原 AP1 Host wall 在
7698594 µs、post 721 封存，早于第一例发布的 7875836 µs。另一个 36 B
进度结构以约 100 ms 为发布间隔，不能替代两个锁内读点。继续沿用既有
`--pcm-host-wall` 诊断，其他配置不采集。此项和跨芯片的 CDC1 分开验收。

在 X 和 R 锁内复用现有时钟和 `irq_runtime`，各保存 completed、gle_us、
timer1_us、other_us。记录从 24 B 增至 56 B，不新增锁、队列、唤醒、
读钟和 ISR 操作。失效读数不沿用上轮分类，零令牌不得用于分析。
退场输出 GAP v2 及独立的 R1_IRQ_PART v1，最多四对。附行各字段取
uint32 最大值时合计 247 B（含 CR/LF），适合本机 256 B 格式化缓冲。
本项不改变其他长日志的行为。旧 GAP v1 不补数据，混合版本拒绝配对。

对每个读点独立验证三类时间和按 32 位取模等于总量。对符合上文 X/Y/R、
同代连续发布和通知条件的区间，三类无符号差的**宽整数和**必须等于
总差 d。对其中任一类 dᵢ，Y 到 R 的占用范围为
`[max(0,dᵢ−(Y−X)), min(dᵢ,R−Y)]`。各项上界不能同时取到时，不将它们
相加。嵌套期间归入外层 ID。completed 只报 32 位模差，无法证明区间内
调用次数，因为可能出现不足一微秒的记录。不证明单次处理时间或调度因果。

以 ed7d643a6 为基础，两个主机池 1849/1849、1851/1851 项通过，工具 414 项
通过。小区间枚举核对独立边界，错误代次、冲突计数、错误伴随行及签名
版本检查均有覆盖。GAP v1 双端及更早 6 份记录各自与封存输出一致。
没有新板测，不能给 138、158、160 和 182 回填 IRQ47 或 IRQ27 时长。
证据清单 22 项，摘要
`2fb71700ef4a84af9b45597ed6be5ffb62385baa0d55272b3a587187707c13d6`。

```bash
set -eo pipefail
a=artifacts/ws63-audio
r=$a/host-gap-parts-20261217
t=$a/control-host-gap-g305-20261217-r1
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
PYTHONPATH=$t python3 -B "$r/v1.py" "$t" | cmp - "$r/v1-sealed.log"
export PYTHONPATH=tools/ws63_audio
python3 -B "$r/v1.py" tools/ws63_audio | cmp - "$r/v1-sealed.log"
python3 -B "$a/host-wake-gap-20261217/legacy.py" | cmp - "$r/older.log"
python3 -B -m unittest test_service_timing_evidence.InterPostIrq
```

### 2026-12-17　SDK 首错与共享类型可见性

提交 `20dd61e6d` 的 node1 完整构建失败。首错保存在
`artifacts/ws63-audio/build-host-parts-node1-20261217-r1/build.log:282`，
`ws63_native_work.h:547` 的 `ws63_irq_parts` 未定义。node2 未开始。
失败包清单摘要为 `99ee9c8daffc195babe94e65d0785be0bb669fba76dbcc0abe34209483f1306c`。

`component.cmake` 给快照读者定义 HOST_WALL，另给三个生产者启用
RUNTIME_IRQ_TOTALS。原主机夹具同时定义两者，漏掉了读者的编译条件。
将 16 B 计数类型放到 HOST_WALL 范围，读取函数和实际计时钩子仍按原范围
编译。接收桥组合测试的读者单元去掉第二个宏，独立编译的生产者继续启用。

`artifacts/ws63-audio/host-parts-sdk-20261217/guard/replay.py` 提取首轮
6 条失败命令，仅重定向对象和依赖文件并停用编译缓存。两版分别 6 条全败、
6 条全过，见同目录 `before.log`、`after.log` 及 `fix.patch`。两个主机池
1849/1849、1851/1851 全过。可从仓库根核验
`(cd artifacts/ws63-audio/host-parts-sdk-20261217 && sha256sum --quiet -c SHA256SUMS)`，
清单摘要 `88f247bdc5f63fd25838e4424f439d89cb0afe81796f9d91f94caf1252d8673e`。
这里只验证编译单元与主机测试，完整 SDK 链接和板上时序单独记录。

### 2026-12-17　GAP v2 两份 SDK 与观测开销

修正后源码 `a7e7df1a759a61c5daafa7eed4485d2082b73822`。相对 `9a7e528c3`
原两节点构建的 native、pcm、radio 清单项仅 `pcm_rx_reserve_irq_version`
由 1 改为 2。两端保留 320 B／10 ms、60 ms 缓存、2000 µs Host 限制，
名义源配置 3000 ms。未烧录，未运行媒体源，也未打开 E310。仅在本机
以禁止创建设备会话的方式重放配对准入。两份 ELF 各 26 项业务链接检查
通过，AUTO 仍为只评审。核对包表 CRC、地址、长度、填充、签名应用与
各自 FWPKG 内实际字节，不判定设备安全启动或跨端交付。

| 构建 | 签名应用字节 | 签名应用 SHA-256 | 归档 SHA256SUMS 摘要 |
|---|---:|---|---|
| node1 | 1789376 | `4a5ed54bd76aa9070fdb3b9c8fa83cce303bd4f7ad9ab78adad7b36078d60919` | `651d1aa8ab65a4d6935fe5e699e27fc821aedeaa2b674c96cfe2a56081a0e2b2` |
| node2 | 1789504 | `75158bc79dc0fe5ebe47917ee74087a47ae66b13cba7aa922ce5ddb55a605b4c` | `28f0734eb60c4b7f60f782051c8792c8ce555a58d4616aba704c813ba36bf20d` |

两端锁内读取入口分别为 0x2ac492 和 0x2ac502。退出和下次预约分别写
`reserve_irq` 偏移 24、40，各 16 B。最终指令有独立的无效清零分支。
此函数从 38 B 增至 64 B，无额外函数调用。未测量锁内耗时。

**静态开销。** 每端 7 个不重叠 BSS 对象合计 68088 → 68344 B。
channel 增 128 B，reserve_irq、stop_host_scratch、endpoint 和
retired_reports 各增 32 B，host_wall_report、irq_runtime_progress 不变。
DWARF 中单条样本 1200 → 1232 B、四条记录结构 4856 → 4984 B、故障快照
1968 → 2000 B，后者仍在 2560 B 限制内。结构体大小不能重复加到上述
对象合计。未核算全系统 RAM 或动态峰值。

两端各自对照旧 ELF，锁内读取、r1_failure_report、source_host_leave、
ws63_native_work_snapshot、ws63_native_work_kick、receive_failures 的入口
栈分别仍为 0、128、48、32、48、48 B。node1 的六条编译器报告一致。
node2 的增量构建仅保存了其他单元的报告，用实际链接指令核对。kick
仍有两处间接调用，未据此推算任务峰值。旧实板仅有 GAP v1，不能回填
分类时间或判定中断导致某一帧超期。

**证据。** 仓库根下的 `artifacts/ws63-audio/build-host-parts-node{1,2}-20261217-r2`
保存 ELF、map 与包。下方目录的 `build/build.sh` 保存原构建命令，复建
需使用新输出目录。复核依赖本机 SDK、GDB、jq、原两端对照包和 Python 环境。
清单摘要 `d7d5bcba79b28f1a16d0138b6770c9ed416e02c942bffb38cd2e76ca7b0d9dd5`。

```bash
set -eo pipefail
export PYTHONPATH=tools/ws63_audio
r=artifacts/ws63-audio/host-parts-sdk-20261217-r2
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/builds.sha256" "$r/inputs.sha256" "$r/code.sha256"
python3 -B "$r/build/link.py" | cmp - "$r/build/linked.json"
python3 -B "$r/build/layout.py" | cmp - "$r/build/layout.json"
"$HOME/.hs-fbb/venv/bin/python3" -B "$r/build/pair.py" | cmp - "$r/build/pair.json"
```

### 2026-12-17　GAP v2 实板窗口冻结

仅 G305（23121305，node1）和 T301（23121301，node2），沿用上节两份
`a7e7df1a7` 签名应用。复核版本 `801e70847`，期间源码和工具差异仅在独立
方格离线审计。命令及身份见 `artifacts/ws63-audio/host-parts-20261217/build/plan.json`，
SHA-256 `b10171bbf6e24e303b4ebc9aeffd660d801e423f6349cfae0f188d9525a29045`。

写入前要求实际空闲、上轮两端原始应用和退休记录相符、备份和分区有效。
只处理 [0x230000,0x3e5000)，预制恢复包，按 G、T 顺序单独写入并核对
孤立启动终态、整区字节、重启历史和静止状态。任一条件失败停止后续写入。
正常配对 1 轮、零重试，观察 60 s。两段各名义 3 s，中间正常 STOP 和
同通道 START，实际跨度另计。保持 4 MHz PSK、正常鉴权加密、周期 BODY、
320 B／10 ms、60 ms 缓存、原 r1 与 2 ms 工程门槛、credit 和时隙配置。
媒体活动中不暂停，终态后查留存和清退。不操作 309、方格或 E310。

相对 GAP v1 原 FAIL，本轮针对迟准入保留样本的两个锁内读点，核对 GAP v2、
IRQ_PART v1、同代令牌和 IRQ 总量，求 GLE、定时器及其他外层中断各自的
占用区间。缺样本或不满足关联条件时保留缺证。分开核对 192 次 Host 任务、
源端选择与发布过期、原生收发、按序正式回调与内容、消费、补零、取消、
资源退休和额度。保留所有原判据，多项变化不归因到单一优化。

### 2026-12-17　GAP v2 实板 1/1，原验收 FAIL

按 `863ddd1d6` 执行，固件源码 `a7e7df1a7`。两板应用原区都有备份和恢复包。
孤立启动达到发现超时，写后各 1,789,952 B 连同填充与预期逐字节相同。
G305 签名 SHA-256 `4a5ed54bd76aa9070fdb3b9c8fa83cce303bd4f7ad9ab78adad7b36078d60919`，
T301 为 `75158bc79dc0fe5ebe47917ee74087a47ae66b13cba7aa922ce5ddb55a605b4c`。
仅一次配对，观察 60.017 s，零重试。源首末跨度分段报告，空隙不计入源运行。
原控制进程退出 1，两端 periodic_chain 未过，同通道重启观察通过。

| 方向 | 源跨度 µs | 产生 | 选择 / 发布过期 | 原生退休 | 对端 FIFO / 周期准入尝试 | 迟准入 | 正式回调 / 消费 | 补零 |
|---|---|---:|---|---:|---|---:|---|---:|
| G305 → T301 | 2990000 / 2989787 | 600 | 50 / 50 | 500 | 487 / 487 | 16 | 471 / 471 | 126 |
| T301 → G305 | 3020324 / 3000277 | 593 | 86 / 99 | 408 | 394 / 391 | 0 | 391 / 391 | 202 |

按实际产生数计分别交付 78.50% 和 65.94%。T 另跳过 11 个产生点。
原生接纳至对端 FIFO 差额 13、14，G 从 FIFO 至周期准入另差 3，均保留
UNKNOWN。T/G 错误描述符 15/17 包含空帧机会，未与差额或补零逐次匹配。
正式内容错误、重复、派发迟到、接收取消及播放过期均 0。T/G 完整接收至
数字回调返回为 59549～69402 / 59906～67309 µs，470/471 和 390/391
超过本地 60 ms 目标。没有端到端校准，不能据此判时延通过。

**本地发送。** 285 次过期中 45 次在适配层入口已晚。发布阶段 149 次按
首次越界读点划分，进入输入处理 82、离开 35、进入原生 5、加锁后 3、
可提交检查 2、复制完成后 9、发布时 13。复制前合计 127。仅 8 条保留
的逐票过期样本可核对最长中断区间，其中 4 条 IRQ47 横跨截止点。两个
192 次 Host 窗口的 flush 残余墙钟为 G 245938 / T 247991 µs，不能解释为
纯 CPU 时间。上一轮 502 次过期仍为独立失败，不作单变量性能结论。

**T 的接收等待。** 首段 10 次、再次 START 后 6 次迟到。保留最早 4 次，
其余 12 次缺完整读点。下表为同板时刻差，单位 µs。预约指 Host 工作预约。

| 事件组 | FIFO 发布至预约 | 预约至决定 | 准入晚于投影目标 | 可判定范围 |
|---:|---:|---:|---:|---|
| 134 | 4667 | 1259 | 3602 | 前轮退出至预约 5196，其中 IRQ 4726 |
| 136 | 4821 | 1193 | 3744 | 发布早于前轮退出 |
| 177 | −407 | 6407 | 3608 | 先预约后发布，发布至出队 5192 |
| 178 | 5387 | 1318 | 4292 | 发布早于前轮退出 |

组 134，令牌 745→746。前轮退出至预约的 7 次外层 IRQ 按 47、27、其余
分解为 4545、90、91 µs。发布在退出后 529 µs，故发布至预约的 IRQ47
至少 4016、至多 4545 µs，IRQ27 为 0～90，其他为 0～91，总 IRQ 为
4197～4667。分别为边际区间，不能累加各自上限。嵌套归外层，无法据此
认定单个 GLE 函数的独占耗时、可省时间或全部 16 次的共同原因。
组 177 不能用预约前的零增量排除预约后中断。未改目标、缓存或截止。

**退场。** 908 笔均装载、归还并收取，均为 UNCONFIRMED。每段结束原生
空闲 2，queued/inflight/done 为 0。最终 STOP 尾帧 G 6/6、T 3/3 消费。
端点 END 时各有 2 个公开 credit，RELEASE 后读回占用及公开额度归零。
两板工作计数平衡、资源静止，留装上述候选。未操作 309、方格或 E310。

**归档。** 以下只重放，保留原始 FAIL、原脚本与独立核算。首个目录 155 项，
清单 SHA-256 `0b4ecdc3e22355db34fde40b97bd468868d66683536fa7934d3eb91f55fc3731`。
第二个目录 308 项，清单 `42728014336cd4ec30dd5c368bb8919e0c4c153bc496323b9e281ed14810094e`。
其中 build 保存冻结命令与日志，board 保存写前、写后及退场读回，analysis
保存方向对账、区间复算和版本关联。独立回读不覆盖原验收器的镜像判据。

```bash
set -eu
a=artifacts/ws63-audio
r=$a/host-parts-20261217
(cd "$a/control-host-parts-g305-20261217-r1" && sha256sum --quiet -c SHA256SUMS)
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/analysis/replay.sh"
```

### 2026-12-17　G305／T301 同轮留存计时器与共享 Host 等待

重放上一节同一轮 T301 的 4/16 个迟准入样本。G305 无留存迟准入。
使用同板 TCXO。STREAM 表示 ws63_native_deadline.c 的 Host 定时任务。
设置读点是 armed_us，早于定时器实际启动结束。触发读点在已核对令牌的
回调内。表中各差值单位 µs，正值为晚。Host 定时目标不同于本地投影
交付目标，最后一列相对交付目标加 2000 µs。不能据此认定唤醒原因。

| 组 | 定时令牌 | 设置读点减定时目标 | 触发减定时目标 | 触发减本地截止 |
|---:|---:|---:|---:|---:|
| 134 | 209 | −8668 | 3326 | 242 |
| 136 | 212 | −6037 | 3339 | 256 |
| 177 | 288 | −7009 | 3321 | 222 |
| 178 | 290 | 3879 | 4018 | 920 |

**组 134。** Host 定时目标至触发的区间 [7748114,7751440) 完整落在
745 退出至 746 预约之间。5196 µs 中 IRQ47 外层占 4545，其他两类占
90、91。即使将区间以外 1870 µs 全归 IRQ47，区间内仍至少有 2675，
全部外层中断至少 2856。两次完成计数的 32 位差为 7。若无额外整圈回绕，
另外两类各至少一次，IRQ47 最多 5 次，至少一次达到 909 µs。单次下界
仅适用于整个 5196 µs 观察区间。嵌套中断计入外层，未测独占 CPU 时间。

**组 177、178。** 前者的预约与后者保存的前次退出均指向父 1、流 1、
RX epoch 1、发布令牌及 post 832。预约至退出 [8176412,8192057) 长
15645，三类外层累计 10334、276、180。FIFO 发布到取出与之相交的两段
[8176819,8182011)、[8186797,8192057) 合计 10452。故并集内 IRQ47
至少 5141，全部外层至少 5597。无法把这些下界分别归给某一帧。
组 178 设置读点已经晚了 3879，至回调仅 139。不能笼统把 4018 都算作
定时器等待。其余 12 个迟准入缺逐次证据，原 FAIL、阈值及设备状态不变。

**独立复算。** 基线 `b59ca7b61`。直接解 UART，按整数微秒集合求交，
检查上下界。11 项定向测试在内的 246 项通过。首版测试插入位置错误
导致旧断言找不到变量，保留 initial-test.log，原测试复位后重跑通过。
清单 15 项，SHA-256
`3c646efe2eb60ae7f67e8bff7dac9aa88620bdd0d0c998cce8a52a86f73960f2`。

```bash
q=artifacts/ws63-audio/host-irq-bound-20261217
(cd "$q" && sha256sum --quiet -c SHA256SUMS)
bash "$q/check.sh"
bash "$q/related.sh"
```

### 2026-12-17　事件信道图的两个本地副本

基线 `437385ec8`。实际事件仍逐次核对父链时间线、角色和预约，安装
LM+76 与 SED，在原生调用前后回读。在同一把锁内，仅在选出的子图不同
时更新配置字节。状态副本在首次事件或版本、生效时刻、子图变化时写入。
计数、时钟、当前事件、启动和切换记录仍按原频率更新。

**主机模型。** test_native_config.c 的 steady_event_map 运行两组各 11 次，
覆盖相同字节的新版本、实际换图、启动留存已满及平稳事件。每次调用前
破坏模拟 LM 和 SED，必须正常重装。分别在最后一次原生回调损坏二者之一，
必须记录坏回读并拒绝下个事件。常规和 legacy 在修改前均通过。仅在离线
计数版本中包装该 C 文件的 memcpy，实测两份 RAM 写入从 22/22 次降至
2/6，LM 输入仍为 22 次。未给板上中断增加探针。

上一节原 G/T 的 642/643 个事件各有 6 次切换和 6 次变更。若新固件遇到
相同轨迹，预计配置副本少 1273 次、状态副本少 1271 次，各 10 B。这个
估算不能推出 IRQ47 节省时间、交付率改善或 0x8010 原因。两池 Clang
回归 1860、1862 项及信道图工具 54 项通过。未实装或采样。
清单 24 项，SHA-256
`1623e92538da3a897c551636fd30c45ab06eaf26713742a60c1e20a3ecf086dd`。

```bash
e=artifacts/ws63-audio/native-map-copy-20261217
(cd "$e" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$e/candidate.sha256"
python3 -B "$e/replay.py" | cmp - "$e/conditional.json"
bash "$e/map-tools.sh"
# 指向默认池的 Clang sanitizer 主机构建目录
for variant in before after; do
  bash "$e/count.sh" "$variant" "$(cat "$e/host/host-dir")" | cmp - "$e/$variant.log"
done
```

### 2026-12-17　三份 SDK 复核

对照 `005e7507a`，候选 `f3c1c2492`。复用各自的构建参数，309 为方格互通
接收端配置，另两份为 4 MHz 周期双向配置。原固件与 UART 留存。所有
SDK 文件都在 `artifacts/ws63-audio/`，每行给出候选签名应用的 SHA-256。

| SDK 目录 | 清单文件数 | 回调代码字节，旧→新 | 入口栈帧，旧新相同 | 签名应用 |
|---|---:|---:|---:|---|
| build-fangge-media-309-rammap-20261217 | 1421 | 2482→2496 | 224 B | `1a438414b31c8c54dbad0453fa1ab9da05afc7a2a7f64f243f509a23bd1100e8` |
| build-host-rammap-node1-20261217，G305 | 1507 | 2424→2418 | 208 B | `2fd99290600f6d122317006fd8fe7a6566fe14349871f40c078321e99c6f18e4` |
| build-host-rammap-node2-20261217，T301 | 1407 | 2424→2418 | 208 B | `65fe6da88a9ca34773d6dd2f3650472707858e1401a8e09868c0e68e69485aee` |

**静态核对。** 限定 ELF 函数 `evt_task_gle_iob_start_cbk` 的地址范围。
309 在 0x284406 相等时转至 0x284416，跳过配置副本，保留 0x284418
的 LM 复制。另两份在 0xa0f8e4 转至 0xa0f8f4，保留 0xa0f8f6 的 LM
复制。各自核对了 10 B 比较与复制的实际调用。309 写图、先读、原生
调用、再读的指令地址为 0x28441e、0x284426、0x284660、0x28481e。
另两份为 0xa0f8fc、0xa0f904、0xa0fb52、0xa0fd0a。各保留事件选图、首图
校验和故障出口。309 与 G305 有编译器报告交叉核对，T301 两版仅依据
入口指令。未测完整调用链峰值。

**离线范围。** 六份清单逐文件核对。每对 `source/` 只有
`platform/ws63_native_iob_config.c` 和 `tests/test_native_config.c`
有差异。每份候选各通过 23 项加密 PCM 和 26 项业务链接检查。
FWPKG 头部校验、分区与包内 loader、签名应用的逐字节比较通过。
双板参数读者在创建设备会话前识别 320 B／10 ms。未操作设备，不证明
执行时间缩短、无线交付改善或实包 MIC 正确。CDC1 和原 G305／T301
实测均保留 FAIL。

**复现。** 目录内 `309.sh`、`pair.sh` 记录实际构建命令，重新构建时
使用独立输出目录。以下命令离线核对本次封存文件。16 项清单 SHA-256
`ffcb4443baff839c59d218d85ce8463686fca988d5966289ac65e880a19602ac`。

```bash
e=artifacts/ws63-audio/map-copy-sdk-20261217
(cd "$e" && sha256sum --quiet -c SHA256SUMS)
bash "$e/replay.sh"
jq '.[].candidate | {root,images,frames}' "$e/audit.json"
```

### 2026-12-17　双 WS63 队列顺序和信道图候选实板条件

复用 `f3c1c2492` 的 build-host-rammap-node1-20261217（G305）及
node2（T301）。应用摘要和链接实测见上一节。离线检查 `9a40ea28d`。
相对上次实装 `a7e7df1a7` 包含 TX 顺序、RAM 图副本和原厂 B0 长度检查
变化。按标准建链，不走方格私有 B0。即便有改善也不归因到单一改动。
计划和校验输出在 `artifacts/ws63-audio/rammap-window-20261217/build/`，
plan.json SHA-256 `f374a7f7084bf7a0142fdba0c9e722db4cc63c19fd6e39e06641d79d1a05aabc`。

先核对 USB 归属、旧应用及已清退状态。仅写 23121305、23121301 的
[0x230000,0x3e5000)，先保存整区并校验两份恢复包，按此顺序逐板写入。
核对孤立启动终态、完整读回与资源。任何异常停在该步，不自动重试。
仅一轮正常加密 4 MHz PSK、周期 BODY、320 B／10 ms、缓存 60 ms。
观察 60 s，名义两段各 3 s，正常 STOP 后同通道 START。实际源跨度另计。
不改 r1、2 ms 准入策略、credit、时隙或看门狗。媒体期只收串口，终态
后核对退场。309、方格和 E310 均不参与。

完整保留 paired、periodic_chain、每方向内容与正式交付、消费、补零、
取消、发射退休与队列结果。另查首处过期、保留的 IRQ 区间和 Host 窗口。
缺少同序号、代次或令牌时保留未知。无校准的本地读点不能验收单向时延。
本次不代替 CDC1、独立 MIC、AUTO 或角色交换长测。

### 2026-12-17　双 WS63 原生 TX 队列与图副本实测

**实板一次，业务 FAIL。** 执行冻结提交 `01a02aa0f`，源码与签名应用
见上述 `f3c1c2492` 记录。先封存原应用和两套已比对的恢复包。逐板
写入、单板发现超时后回读，各 1,789,952 B 全部相等。G305 末尾含
128 B 擦除填充，整区摘要
`59bcc88a03aef16aa348d1ea97080066afbcdcbafbe68252a89b1a3830385d56`。
T301 整区摘要同其签名应用。两端保留本次应用。复位后观察 60.015 s，
活动期只采 UART。单板发现超时与联合窗口分开。两板的受保护子链安装、
正常 STOP、同通道再次 START、最终 RELEASE 和资源静止均有记录。
原判据 configured_channel_pair_matches 和 periodic_restart_lifecycle_observed
为真，periodic_chain_observed 为假，控制进程退出 1。无追加实验。

| 发送方向与代次 | 首末实际生成间隔 µs | 产生 | 选择过期 | 发布过期 | 原生装载 | 正式回调 | 消费 | 补零 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| G305 → T301，1 | 2989942 | 300 | 11 | 18 | 271 | 247 | 247 | 53 |
| G305 → T301，2 | 2989957 | 300 | 3 | 2 | 295 | 281 | 281 | 18 |
| T301 → G305，1 | 3019927 | 301 | 95 | 39 | 167 | 163 | 163 | 135 |
| T301 → G305，2 | 3039900 | 304 | 32 | 30 | 241 | 239 | 239 | 61 |

**方向对账。** 用本轮控制工具、两个终态和源生成完成间隔复算。
每流首末间隔不含末帧后的剩余时间。T301 另有 3 个源机会跳过。
按实际产生计，正式有效交付率 528/600（88.00%）、402/605（66.45%）。
均未达到 99.9%。逐向本地门槛、下交和消费分列，计数闭合不能逐帧归因。

- G305 有 34 次过期。566 笔下交与 T301 的 565 次原生接收入口相差 1，
  保留 UNKNOWN。全部 565 份进入任务，5 次取时钟对失败，另外 32 次
  准入迟到。成功进入公开回调的 528 帧逐帧内容检查无错。
- T301 有 196 次过期，第二段另有 1 次 TX 取消。408 笔下交与 G305 的
  407 次原生接收入口相差 1，保留 UNKNOWN。G305 暂停期释放 1 个描述符，
  另有 406 个副本入队并归还。RX_SERVICE 在停止状态挡下 3 份，403 份
  到达周期入口，1 次准入迟到。402 帧有效。两个方向在事件 585 各有
  一条原始状态 0x8081。无逐包证据将其等同上述差额或认定共同干扰。
- 共 974 笔 TX 装载、归还和 Host 取回，全部 UNCONFIRMED。每段原生
  free=2，queued/inflight/done=0。终态任务快照两端公开 credit 均为 2，
  RELEASE 后读回公开额度、退休记录占用及丢弃均为 0。两端源与任务清退。
  正式内容错误、重复、乱序、回调后取消和播放过期均为 0。末次 STOP
  尾部 G305 为 6/6、T301 为 3/3。补零均不计有效消费。

**时钟与调度。** T301 的 5 次时钟拒绝均为 pair，保留的前四条在组
124、140、183、205，读点跨度分别为 2891、2776、2876、2746 µs，
超过 1000 µs 限制。第 5 条无详细时标。两端共 33 次准入迟到，
派发迟到为 0。G305 留存 1 条、T301 留存 4 条，其余 28 条缺详细时标。
组 123 满足相邻令牌和 IRQ 界限。T301 入队至工作预约 3736 µs，
预约至实际准入 892 µs，晚于本地投影目标 2191 µs。前一区间的
外层 IRQ47 占 3021～3573 µs，总 IRQ 占 3197～3736 µs。其余 4 个
样本不满足这条界限的时序条件。不能从中断外层时间推出可省的执行时间。

两端各保留 192 次 Host 工作。G305、T301 的 flush 区段扣除已观测
中断后分别合计 245752、262476 µs，仍可能包含其他任务和等待。
本地完整帧至消费回调返回 G305 为 60036～65039 µs、T301 为
60229～67164 µs。`STATS verified` 是时延校准计数，均为 0。
未验单向端到端时延。上一轮 285 次发送过期，本轮 230 次，接收准入
迟到却从 16 增至 33。不同实装与不同相位，不能单独归因于图副本或 FIFO。
309、方格和 E310 未参与，本轮未增加任何独立 MIC 样本。

**复现。** 原始 UART 与 147 份已复核观察器在 control 目录，155 项
清单摘要 `01fb234da453bf3c1010ff8eee95908a7b54b1187b061cc21fbc371411851bf4`。
备份、回执、整区与双份退场读取、分析在 rammap-window 目录，317 项
清单摘要 `cf208f75c8481e86fbc3dce48269dcd2f8bed8ae619ae91becb3f4bf3538ced3`。
原命令见 build/plan.json 和 board/campaign-process.json。仅离线重放如下。

```bash
set -euo pipefail
r=artifacts/ws63-audio/rammap-window-20261217
c=artifacts/ws63-audio/control-rammap-g305-20261217-r1
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/analysis/replay.sh"
for s in 23121305 23121301; do
    p=23121301
    if [[ $s == 23121301 ]]; then p=23121305; fi
    "$HOME/.hs-fbb/venv/bin/python3" -B "$c/rx_custody_evidence.py" \
        "$c/$s.uart.bin" "$c/$p.uart.bin" --parent 1 --peer-parent 1 --rx-last-good 2 \
        | cmp - "$r/analysis/$s-custody.json"
done
```

### 2026-12-17　中继任务持有工作槽时的本地提交通知

**量化。** `audio_entry.c` 首次执行一次 kick，此后每次等待返回最多一次。
普通预约和准备都在 `ws63_native_work.c` 的同一工作槽上串行。
`TX_WAKE` 与 `SOURCE_PREPARE` 来自同一份锁内快照。对这两轮配置，
从合并次数扣除所有超时、已返回的准备调用、首次 kick 和最多一次未返回
的准备调用，取非负值，可得由事件唤醒且未拿到新槽、未执行准备的保守
下界。分母为开机累计，包含多种唤醒原因。不能直接算成多余提交次数。

| 窗口、设备 | 合并 | 超时 | 准备 | 下界 | SUBMIT 通知 |
|---|---:|---:|---:|---:|---:|
| host-parts，G305 | 2579 | 1874 | 516 | 187 | 600 |
| host-parts，T301 | 3087 | 2277 | 389 | 419 | 593 |
| rammap，G305 | 2646 | 1870 | 376 | 398 | 600 |
| rammap，T301 | 3139 | 2347 | 467 | 323 | 605 |

**候选。** 已有 queued 分支只处理生产者交还工作槽后的通知。实际 PCM
生产者在持有尚未入队的同一工作槽时也会收到自身的提交唤醒。默认关闭的
`--pcm-relay-submit-defer` 仅在相同任务、本次预约令牌、Host 已知、FSM
一致、无待准备或等待时保留 SUBMIT 位并省去这一次写事件。原队列投递仍
执行。撤销沿用原唤醒，生产中或派发前丢失 FSM 依据原令牌重新唤醒。
停止时原所有权检查保留。外部提交、完成、控制、IRQ、定时器均沿用旧路径。
新计数在退休后输出。分支未触发、丢失 FSM 后恢复、上下文错误、重复或
缺失回执均无法形成干净的性能对照。保留原媒体检查和真实失败。

**主机验证。** 实际 PCM 发生器、核心、工作槽与时间任务，模拟内核、
调度、空口和归还。100 次 320 B 提交，两组均为 101 次投递（含首次），
100 笔 UNCONFIRMED。只在这个夹具中，提交后空转从 100 次降为 0。
另测取消与陈旧执行、跨任务、中断非法提交、RX、定时、归还、控制、
FSM 变化及 STOP。两种池 Clang 检查 1862/1862、1864/1864，Python
351 项通过。旧两轮结果按原工具的 JSON 序列化语义重放，字段和值完整
相同。初次比较 Python 对象和原始字节的失败保留，内存类型与集合生成的
键序均不适合作为此处的比较依据。未测本改动的实板耗时、媒体或 RF。

证据 `artifacts/ws63-audio/relay-submit-20261217`，27 项清单摘要
`0e2289fc0fb768af0cc0d7a457973c32d10013b010dd8e65e2126a009e0aadf6`。
保留编译命令、日志和精确修改。以下只在主机执行。

```bash
set -euo pipefail
r=artifacts/ws63-audio/relay-submit-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/tools.sh"
PYTHONPATH=tools/ws63_audio "$HOME/.hs-fbb/venv/bin/python3" -B "$r/replay.py" | cmp - "$r/normalized.json"
```

### 2026-12-17　中继提交通知候选的两份 SDK 产物

以 `b1c0116ec` 分别构建 G305 和 T301。与 `f3c1c2492` 已上板的两份
rammap 相比，除输出名，构建参数仅增 `--pcm-relay-submit-defer`。
两端保留原有加密、周期 BODY、320 B／10 ms、每段名义 3 s、同通道再启动、
2 ms 派发门槛和 IRQ 观测。两份固件的清单（1509 与 1409 项）、签名标记、
包头、分段、包内 loader 和应用内容通过核对。未验证设备签名检查或上板行为。

| 节点 | 签名应用字节 | 签名应用 SHA-256 | 投递前及派发前恢复调用位置 |
|---|---:|---|---|
| G305 | 1790208 | `1744299571aa00a94f401b26b41079c1bd900994444fd8ea38914cec93c29146` | 0x2a7bf8、0x2a601c |
| T301 | 1790336 | `7e5ec742b223d647b4065ada482a6c6b4dcc83f7226b0c2645d5d9a41d4cd1ed` | 0x2a7c68、0x2a608c |

**静态边界。** 从提交入口跟随跳转选取正确的同名 notify。两端的工作对象
216→224 B，两处统计快照各 96→104 B。提交入口、notify、kick、execute
本地栈帧分别 16、32、48、48 B，恢复函数 16 B。统计读取空指针分支
直接返回，有效路径在复制前另占 16 B。G 的编译器报告与此相符，T 对应
报告未随这次增量构建归档。保留最初入口直线检查与间接调用检查的失败。
最终按控制流核对本函数栈深，明确列出每份 ELF 中 kick 的两个 jalr 及
execute 的 jalr、jr，未把间接目标或其栈需求视为已知，未推算整链峰值。

**离线复核。** 真正的运行工具已接受两端标记，设备会话在构造前由夹具
截停，退出 1 符合预期。未烧录。两份按扇区向上取整的末地址均为 0x3e6000，
比上一窗口多一个扇区。既有 0x3e5000 末地址的回读不能覆盖本候选。
原始构建命令见 pair.sh，复建须换输出目录。下列复核只读取现存固件，证据
清单 21 项，摘要 `ba4b151967b9318ec29f0fc7eb1aceadf1d441ac5273b35264efe3028d03d9c8`。

```bash
set -euo pipefail
a=artifacts/ws63-audio
r=$a/relay-submit-sdk-20261217
export PYTHONPATH=tools/ws63_audio:tools/ws63_audio/hi3372_peer
v="$HOME/.hs-fbb/venv/bin/python3"
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
for i in 1 2; do
    (cd "$a/build-host-relay-submit-node$i-20261217" && sha256sum --quiet -c "../relay-submit-sdk-20261217/node$i.sha256")
done
"$v" -B "$r/check.py" 1 2 | cmp - "$r/audit.json"
"$v" -B "$r/offline.py" | cmp - "$r/offline.log"
```

### 2026-12-17　中继任务提交通知的单次板测冻结

以 `01a02aa0f` 已封存的 rammap 联合窗口为原判据对照，不重跑。新窗口只开
上述 `b1c0116ec` 的中继生产者提交通知策略。方格、309 和 E310 不参与。
固定 G305、T301，一次加密 4 MHz PSK 标准周期 BODY，320 B／10 ms，
60 ms 缓存。原 r1、2 ms 门槛、credit、时隙、安全和看门狗保持。
正常 STOP 后同通道再次 START，名义两段各 3 s，观察 60 s，首末生成跨度
独立记录。板号、固件、命令和工具摘要在
`artifacts/ws63-audio/relay-submit-window-20261217/build/plan.json`，
SHA-256 `c16a4b823b659dce8a892f764ac0e0ad8ab4d06da2c4a3cc2baf8452361ec664`。

先确认两个目标的探针、串口、程序和资源静止。只处理应用区间
[0x230000,0x3e6000)，前 1789952 B 与上轮回读逐字节核对，新增 4096 B
须整区读和末扇区复读都与各自完整原备份一致。先校验两份整区恢复包，
再按 G、T 逐板写入并核对单板发现终态、含填充的整区和资源。任一步异常
停止，不重试。联合媒体期只读 UART，终态复核两端资源及复位记录。

两端须各有一条退休后 RELAY_SUBMIT_WAKE v1，deferred 大于零，restored
及 irq 均零，与 TX_WAKE、准备调用和固件身份相符。对比合并下界、过期、
接收准入、回调、消费、补零、取消、清退，保留完整原判据。一次对照不确定
因果，不把延后通知数当成少执行的工作次数或节省时长。缺实时同包身份时
仍不判空口结果，CDC1 与 M0～M5 均保持独立结论。

### 2026-12-17　中继提交通知实板一次，原验收失败

按 6d9509812 冻结执行，源码 b1c0116ec。仅 G305／T301 一轮，两代，无
重试、无 RF。两板都保留已实装的诊断镜像，已离开媒体运行。原应用末段和
新增 4096 B 复读与恢复包核对见 `analysis/ownership.json`，两端按各自
应用加擦除态填充逐字节比对 [0x230000, 0x3e6000)，长度 1794048 B。

| 设备 | 整区回读 SHA-256 |
| --- | --- |
| G305 | `03d3b72ec69acd085cc1d9d2e42085d14a915690f2ded5fa6897fead2e15137e` |
| T301 | `852e92f50dd6a4e6066a9216fed039f21dbe420a74dfd7abe58af3ec16c3d8a9` |

复位后观察 60.027950 s。以下时间均为本地首末生成跨度。第一行回调和消费
取自 T301，第二行取自 G305。两向回调均无内容错误、重复或 ISR 回调记录。

| 方向 | 两代源跨度 µs | 产生 | 下交前过期／其他失败／取消 | 原生装载与归还 | 对端回调 | 消费 | 补零 |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: |
| G305 → T301 | 2989995、2990112 | 600 | 89／1／0 | 510 | 439 | 435 | 154 |
| T301 → G305 | 3019915、3039910 | 564 | 364／0／2 | 198 | 191 | 191 | 391 |

* G 首代 54 次拒绝按阶段分为选择 30 和发布 24，按原因分为过期 53 和
  BUSY 1。两维没有逐项对应，原方向比较器要求全部过期，已保留断言失败。
  T 跳过 44 个源点。两端 708 笔原生退休全部 UNCONFIRMED。
* 两端接收保管计数均闭合，T301 的 510 次原生提交中有 1 次时钟拒绝、
  70 次 Host 准入迟到，样本保留 4 次。G305 的 198 次中有 7 次派发迟到。
  本轮原生发送到接收提交的 UNKNOWN 计数均为 0，不能据此证明逐包空口结果。
* T301 每代回调后过期各 2 次，STOP 前后取消均为 0。消费返回记录分别
  为 435 和 191 笔。接收完成到本地消费回调返回的范围分别为 59979～
  73451、60136～65205 µs。该区间不含源到接收的时延。补零、跳槽、有效
  消费分别记录，不能用补零逆推无线丢包。
* 原 `pcm_restart_evidence.py` 的 retirement 要求 received 等于 consumed
  加 cancel_after。T301 差额 4，`body_restart_evidence.py` 的 normal_control
  继承失败。两端其余 7 项控制条件成立。原重启、过期、边界及业务报告保留
  失败，缺少合格的逐帧接收过期链。另查两代 STOP 均有 2 个空闲原生槽，
  排队、在途、待收完成、公开池占用均为 0，最终归还后读回两端静止。

生产者延后通知 G 163、T 288，分别等于提交减 Host 认领，恢复写事件均 0。
按前述开机累计口径，合并保守下界从 398／323 变为 9／140。T 的共享信号
为 1442−843＝599，另有 10 个 Host 逾期提示，实际领取电平 600 次。
`ws63_native_work_request_source_due` 也会置相同的位。原 notice 把共享
信号和领取次数要求为相等，已保留失败。9 的差额不能单独归因于丢唤醒。
对照的回调分别为 528/600 和 402/605。本次两向均下降。单轮未证明成因，
维持默认关闭，禁止把唤醒统计改进换算成业务通过。

原始窗口清单 155 项，摘要 `e5d17d8767049f9e7a2cc9fc35fb34b1c427c9945f4c64c0deede45add167a85`。
配套归档 334 项，摘要 `2f3f62591a478a41936cf302cae6100932ce5ac1b61d697f1a1e393d4325f87e`。
只读复算会校验旧断言失败及其原始输入。结果见 `analysis/closure.json`。

```bash
a=artifacts/ws63-audio
r=$a/relay-submit-window-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/analysis/replay-failure.sh"
```

### 2026-12-17　父链鉴权检查后的同一 Host 轮次领取

**既有实板观测。** `control-rammap-g305-20261217-r1/23121301.uart.bin`
第 583～614 行，第一代、父代次 1、slot 1、post 717、index/ticket 105。
同一块板的 AUTH 和 CHANNEL 标记为 7607379 和 7608052 µs。生产
7607946～7608014，领取 7609336，提交 7609426～7609518。记录显示
生成到领取隔了 1322 µs。生成结束比 CHANNEL 早 38 µs，但在此期间是否已
发布准备槽、是否有额度以及接收和播放保留时间是否充足均未知。快照
`mask=3 valid=0` 取自工作尚未返回时。不得当成 flush 已成功或提前必能领取。

**隔离假设。** 在已有 LLCP、接收及鉴权检查后，若尚无优先处理，允许
Host 在进入 CHANNEL 前对同一准备槽多检查一次。限定父链确认、连接和代次
一致、无断开和停止，仍走已有租约、源身份、接收紧急标志、期限、播放及
credit 保护。拒领沿用尾部顺序。领取后沿用同一次优先处理，禁止第二次
调度。未改变请求报文、缓冲池、门槛或全局轮询周期。与上项提交通知
实验分开，默认关闭。

每代在 Host 归还工作槽时按父链、流代次、post 和帧号校验导入记录，
只有此位置领取的工作可计入。仅保留前两个样本和总计，不增加时钟读取。
退休后分别输出 CYCLE_AUTH_CLAIM 和 CYCLE_AUTH_SAMPLE。领取、提交调用、
返回接受、flush 返回独立计数。时间样本缺失、跨代、漏导入或计数饱和保留
证据失败。领取未触发不能用来证明改善。任何计数均不代表对端收到。

**主机。** 基线 `7af94bc67`。12 个定向用例通过，含失败鉴权、紧急 RX、
过期、额度、停止、跨代及同一调度内记账。Clang 开启 ASan/UBSan 的普通
和 1440 B 池全量分别 1874/1874、1876/1876。首次选择了未构建测试且
LSan 无法枚举线程的日志保留。此步尚未接入 SDK 构建开关或实装。
以下自仓库根目录运行，原始证据在 artifacts/ws63-audio，清单 22 项，
摘要 `cca551940a708f4c6892a343e0f635e3779cfa9f72fdb6aefb0a14f87e5dab98`。

```bash
r=artifacts/ws63-audio/relay-claim-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
for pool in OFF ON; do
  dir=$(mktemp -d)
  cmake -S src/application/ws63/ws63_audio -B "$dir" -G Ninja \
    -DAUDIO_SANITIZERS=ON -DAUDIO_POOL_1440="$pool" -DCMAKE_C_COMPILER=clang
  cmake --build "$dir" -j8
  ctest --test-dir "$dir" -j8 --output-on-failure
done
```

**构建选择与独立观测。** 在 `79317e74a` 基础上增加隔离开关
`--pcm-source-after-auth`。仅适用同配置的安全周期 BODY 两代试验。
构建和活动前分别检查编译标记和签名应用，配对检查两端选择。两个
STOP 按其自身 CYCLE_TIME 确认父链、代次和样本时段。空记录不算
实际领取。每个保留前缀和其余总计均须可对账。缺记录和未声明标记拒绝。
两代均有记录仍不能证明无线质量合格。

23 组工具测试共 358 项通过。RAMMAP 与 RELAY_SUBMIT 四份旧 UART 离线
重算的原始验收与历史 JSON 一致，两轮业务仍失败。把四份输入当作新格式
均缺领取证据。仅完成离线准入，尚未实际 SDK 链接和运行。清单 10 项，
摘要 `f04c18b727b7986f23bdeb1da328113578ed0434e43b6013eea8d63c708b88ad`。

```bash
r=artifacts/ws63-audio/relay-claim-tools-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
export PYTHONPATH=tools/ws63_audio
python3 -B "$r/precheck-driver.py"
bash "$r/tools.sh"
python3 -B "$r/replay.py"
```

**保留首次链接审计失败。** `af476374d` 节点 1 生成 ELF 后在
`linked_after_auth` 退出，节点 2 未启动。前一版错误地假设整段
ws63_audio_control_poll 仅调用一次父链鉴权查询。实际有三个调用点，
共用 `0x256e78` 跳转。活动流检查在 `0x255fa2`，初次确认在
`0x256db0`，阶段 12/13 的受保护属性复查在 `0x256e56`。对应源码
audio_control.c 的 2598、3276、3304 行。该配置没有查询应答器。

修正仅涉及离线链接分析。保留三个逻辑调用，要求从 LLCP 后检查到新检查
再到 CHANNEL 的局部指令路径中只对应一个鉴权调用，隔离其他两个调用。
这是调用和局部可达性证据，运行时是否确认仍由父链状态、身份和实际样本判定。
原 ELF 摘要 `5afba3f0038741d3cb569fec8929c97e915ead027869d4119602bdc26436fd0e`。
该文件和 359 项工具回归通过复核，不把初次不完整构建用作实装候选。
记录清单 10 项，摘要 `52c03390e141d4d13cc298a7517d45468e3d2a6d057793825ff8d098c835976e`。

```bash
r=artifacts/ws63-audio/relay-claim-sdk-20261217
sha256sum --quiet -c "$r/failed-elf.sha256"
PYTHONPATH=tools/ws63_audio python3 -B "$r/review.py" | cmp - "$r/first-review.json"
```

**共享领取和资源路径。** `dbcfbb7bc` 节点 1 再次生成相同 ELF。
原公开审计在 host_claim_uses_core、host_claim_collects_safe_retirements
失败。旧入口 `0x26ab00` 尾跳，新入口 `0x26ab24` 调用，两者指向
`claim_prepared`（0x26801a）。其中 0x2680ba 检查退休，0x26819c 调用
核心领取。两条分支不能各自再提交或自行收取额度。保留旧构建直连
校验，新构建要求共享入口和唯一的核心领取及退休调用。只修工具。

同一 ELF 重放 130 项公开及 19 项中继调用检查通过。359 项工具和
22 项栈测试通过。未完成构建没有 manifest.json，整套栈工具按预期
拒绝，保留失败日志。直接按 ELF 函数边界重放取到的选定 Host 子路径
栈预留为普通领取 912 B、早期 944 B、新分支 976 B（其中共享帧 144 B），
记账及 flush 独立各 480 B。路径有顺序关系，不可相加，未覆盖完整上下文、
中断及厂商间接路径。尚无实板栈水位。记录清单 19 项，摘要
`9c36866a4851eec3f51bf816bea5e421125797987ca5d8e92ab05c59bafbc0fd`。

```bash
r=artifacts/ws63-audio/relay-claim-link-20261217
export PYTHONPATH=tools/ws63_audio
sha256sum --quiet -c "$r/failed-elf.sha256"
python3 -B "$r/audit.py" | cmp - "$r/audit.json"
python3 -B "$r/frame-subset.py" | cmp - "$r/subset.json"
bash "$r/suite.sh"
```

### 2026-12-17　鉴权后领取候选 SDK 与单次对照冻结

**构建通过。** 固定 `d39872fbf99358ed1ee261d44236a6bcbdf34341`。
以下路径相对 artifacts/ws63-audio。两端 build-host-relay-claim-pair-node{1,2}-20261217
清单分别 1408、1410 文件。验证每个文件、包头 CRC、包条目和签名应用
逐字节一致。节点 1 与前两次中止构建的 ELF 和签名应用相同。两端选定领取
路径均为 976 B，含新入口的原生收取为 912 B。统计槽 200 B，两个周期
快照共增加 384 B，未改变载荷池或额度。完整静态账及不确定边界另见
relay-claim-pair-20261217/stack{1,2}/audit.json。这些是离线证据。

| 节点 | 签名应用字节 | 签名应用 SHA-256 | ELF SHA-256 |
|---|---:|---|---|
| 1 G305 | 1791488 | `b85b91ad22021b01ca53fe53f203f9d9bc3bf3be83cbb05483450c5d96aa9e22` | `5afba3f0038741d3cb569fec8929c97e915ead027869d4119602bdc26436fd0e` |
| 2 T301 | 1791616 | `d7fb4db1fb260b507466c5ba5896276f5f95e60589cbbff147cf30db04cf4f7e` | `63cb50f8496b70fcae1a8431d59c8a5605bfc0727c62513688470bf9c513329c` |

**设备接入前冻结。** 只针对 G23121305、T23121301。与旧 RAMMAP 的
命令相比仅新增 `--pcm-source-after-auth`，未开提交延期。两版源码差异
由 check.json 列出，不能把单次变化全归因于调度。保留 4 MHz PSK、
正常鉴权、MIC、320 B/10 ms、60 ms、原 r1、2 ms、两项原生额度、父链
及资源门禁。两段各名义 3 s，同通道 STOP/START，60 s 观察，只一次，
无重试。方格、309、E310 均不参与。此分支不能用于解释 0x8010。

先核对探针与串口归属和占用、上一版完整镜像及退出状态、原始备份、应用
分区、静止和复位历史。两端均有精确恢复包后，只安装应用区
`[0x230000,0x3e6000)`，包含扇区尾的全段回读必须相等。单机启动等待
发现窗口自然结束，若已连接或资源未静止则停止。仅在两端都完成且复核
通过时开放上述一轮。活动通信期间不暂停、不补抓。异常时保留现场，
只在两端都到达终态后读取资源，禁止重置掩盖失败。

新观察要求两端均覆盖两代，日志与 CYCLE_TIME 绑定，每代保留前
min(2,taken) 项。各板至少一次真实领取、一次接受才称对照已执行。
无调用、漏记录或溢出不判有效对照。交付、超期、消费、补零、停止、
取消、原生退休和剩余资源仍按原判，不以新观察覆盖基线 FAIL。

离线审计清单摘要 `8a4137f039108c8fd7260f04f7f3ea7fc68978b3baf6739459e78c7b5d3da8ad`。
relay-claim-window-20261217/build/plan.json 摘要
`21930410121108610c9a36d25b17bfae7d22605fddd051cabd452e446922c261`，
配套 tools.sha256 摘要 `af7bd974ffc926658ca3324fe37f840241b5e6c2303729e26153fd41052487e3`。
构建调用见 pair.sh，复现时使用新目录。下面仅离线读回。

```bash
r=artifacts/ws63-audio/relay-claim-pair-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$r/node1.sha256" -c "$r/node2.sha256"
PYTHONPATH=tools/ws63_audio python3 -B "$r/check.py" 1 2 | cmp - "$r/check.json"
```

### 2026-12-17　鉴权检查后领取的实板对照

**结果为 FAIL。** 固件源码 d39872fbf，冻结 8531d3b3f，独立分账工具
3bdab2ea5。只执行 G305／T301 一次，无追加轮次。60.023385 s 为复位后
观察窗口。正常加密、周期 BODY、4 MHz、320 B/10 ms、60 ms 和本地
2 ms 规则不变。未操作方格、309 或 E310。不能从本轮推断方格 MIC。

**安装。** 本次和上轮应用区终点相同。原离线打包器将再次读出的末扇区
与“增量区”的空串比较，首次失败保留于 build/restore.log，写板前已停止。
保留原工具和冻结参数，另存 operator-same-range，差异见 build/same-range.patch。
明确要求范围相同、全段旧读回与原镜像相符、末 4096 B 再读一致和恢复包
覆盖完整旧区。验收固件与命令未改。两板上电单机未连接，按期退出发现后，
各读回 [0x230000,0x3e6000) 全部 1794048 B。核对签名应用和全 FF 尾部，
控制器与工作任务静止后才启动双端。

| 板 | 新应用尾部 B | 整区 SHA-256 |
|---|---:|---|
| G305 | 2560 | 519a3ad778de4b5bbad80a28135f75c8e427e3b3dbd2fa2651a010cfdc50e5c6 |
| T301 | 2432 | f4850fc76d8ca726a52c4995523c58abf691aaaffc195ab64c251c3dde0c08e3 |

**实测。** 每段持续时间为发送板末帧生成减首帧生成，按两次 START 次序对应。
正式列按接收板有效任务回调计，超差列是回调子集。两板的内容错误、重复、
ISR 应用回调和回调前后取消／过期计数均为 0。保存的摘要和首包只能核到
其覆盖范围，未证明全部逐帧内容、时限或端到端校准。

| 方向 | 段 | 源跨度 µs | 生成 | TX过期 | 原生受理 | 正式 | 其中超差 | 消费 | 补零 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| G305→T301 | 1 | 2990040 | 299 | 59 | 240 | 219 | 7 | 219 | 80 |
| G305→T301 | 2 | 2989955 | 300 | 34 | 266 | 244 | 1 | 244 | 56 |
| T301→G305 | 1 | 3030172 | 298 | 171 | 124 | 123 | 11 | 123 | 172 |
| T301→G305 | 2 | 3019899 | 303 | 116 | 187 | 185 | 1 | 185 | 110 |

* G305 600 个计划点跳过 1，正式 463/599（77.30%）。506 笔全部进入
  对端投影，时钟拒绝 4，复制完成触及本地目标 39。四项和三十九项不能
  再从已收到的 463 帧扣除。T301 607 个计划点跳过 6，正式 308/601
  （51.25%）。1 笔下交前取消、2 笔 busy、287 笔过期。311 笔对端入队，
  RX_SERVICE 的 stopped 为 3，进入 BODY 308。两方向总量上
  native_TX_to_RX_offered_UNKNOWN 均 0，无法由总量识别每次补零原因。
* 305 新增领取 14+9，301 为 9+9。41 次调用都被受理且执行下交，和原生
  受理、空口成功及正式交付分账。两板每代仅保留 2 个样本，生成至领取
  98～128 µs，提交至下交返回 2879～4227 µs，含中断与等待。
  相对 RAMMAP，G305→T301 正式少 65，T301→G305 少 94。两方向发送
  过期分别多 59 和 91。只有单次对照，未证明变化原因，保持默认关闭。
* 同通道两代的 native_epoch=1，rx_epoch 从 1 变为 2。四次 STOP 的
  尾帧 G305 为 2/2、3/3，T301 为 3/3、3/3，均排空。首次 STOP 仍关联，
  第二次后 RELEASE。各次暂停时原生和公开额度均为 2，无在途节点。
  两端最终主机退出记录均已恢复 CPU，工作项对账，源静止，冻结额度
  0，未归还占用 0。G305 和 T301 分别 506、311 笔 UNCONFIRMED。
  两板 periodic_chain 仍失败，主命令退出 1，终态核验退出 0。

**离线复核。** 原始 UART 和控制分析、部署与快照、独立分账的清单依次为
3b423854f25678c8c7dfe84fdb06326965b09d31846c81160d1841cb15dff8df、
d406576ba66e7179373dd3d3e893d79f9018cf82a92d1c39890e7d29124a05d4、
7f42d0181f7b30f0fd9889213b0a4448aac12ae717a6781a828e83ad87df2100。
首次离线 cycles.py 误将对象传给需要文件路径的入口，保留 claim.err，
改用 replay_claim.py。12 个单测、7 个内存反例和三轮报告复算通过，
原判据未改。以下不访问设备。

```bash
set -eo pipefail
export PYTHONPATH=tools/ws63_audio
a=artifacts/ws63-audio
w=$a/relay-claim-window-20261217
d=$a/relay-claim-direction-20261217
for p in "$a/control-relay-claim-g305-20261217-r1" "$w" "$d"; do
    (cd "$p" && sha256sum --quiet -c SHA256SUMS)
done
python3 -B "$w/analysis/installed.py" | cmp - "$w/analysis/installed.json"
python3 -B "$w/analysis/replay_claim.py" | cmp - "$w/analysis/replay_claim.json"
bash "$d/replay.sh"
```

### 2026-12-17　首次超过收集时限的本地读点

重放 RAMMAP 和 CLAIM 两个原始 G305／T301 窗口。两轮各两段正常 START，
各自原判 FAIL。未增加实板或 RF 窗口。以 a9209df8c 为修改前版本。
body_direction_ledger.py 增加可选 --tx-frontier，原输出逐字节一致。
前提为同一个已暂停的原生所有者、无组或取时拒绝、发布拒绝全部有原生
超期记录，其余非过期全部为未分配的 BUSY。核过两轮实际参与编译的
ws63_service_timing.c 与 ws63_native_tx.c。分配成功之后的选时检查没有
BUSY 出口。由此才能扣去未分配项，分拆余下结果。末代另与实测选时计数
交叉核验。第一代选时项为推算值。首个超过收集时限的读点按先后排列，
同一笔只计一次。发布段含进入输入检查至最终发布的各次检查。

| 发送板及版本 | 收齐 SDU | 取时后 | 选时后 | 发布段 | 发送超期 | 另计 BUSY |
|---|---:|---:|---:|---:|---:|---:|
| G305 RAMMAP | 7 | 1 | 6 | 20 | 34 | 0 |
| G305 CLAIM | 4 | 11 | 23 | 55 | 93 | 0 |
| T301 RAMMAP | 55 | 21 | 51 | 69 | 196 | 0 |
| T301 CLAIM | 46 | 60 | 86 | 95 | 287 | 2 |

T301 的 CLAIM 发布段 95 次中，输入前 50，输入后 32，原生入口 8，
锁内 3，发布 2。第二代单板第 299、300、305 号票据，输入前尚余
308、312、324 µs。最长 IRQ47 在此后 43、46、43 µs 开始，跨过
各自截止点。302 已在取时后的读点超期。另一侧证据是该代受理前缀
301、303、304、306 的最长 IRQ47 也都跨过截止点，但开始于发布之后，
比解锁读点晚 5、5、4、5 µs。不能据 IRQ 编号或跨越截止点直接判因。

G305 第二代首笔 post 810、ticket 300，提交调用返回至 flush 返回
3970 µs。原生发布在前 2108 µs 完成，余量 951 µs。其后至 TX 返回
771 µs、再到 RX 返回 1062 µs、最后 29 µs。不能把这部分时间算入
发布前的等待。以上只比较本板同一任务及票据。

T301 从生成完成到 Host 服务读点至少 1 ms 的作业从 97/605 到 177/601。
服务读点为有领取时间时的领取调用前时刻，否则为 Host 入口。
18 次新领取有 4 次实测小于 250 µs，故至少 163 次长间隔来自其余作业。
保守地将未抽到的领取按该代最慢直方图区间的上沿和实际最大值取较小者，
从总和扣除后，另 583 笔的平均至少 608.34 µs。该界限不构成因果判断。
两次短测的总量差无法与全部过期票据一一对应。

主机 89 项通过，原分析和独立分账均可重放。清单 15 项，摘要
b1cc4155cd65d135f1ca9442de0c1981815d73cc6f5f000e22cde8dd66d8de63。
未改固件、验收和业务参数。和方格 CDC1 的拒收及 MIC 验算分开。

```bash
d=artifacts/ws63-audio/relay-claim-frontier-20261217
(cd "$d" && sha256sum --quiet -c SHA256SUMS)
bash "$d/replay.sh"
```

### 2026-12-17　中继生产入口的到期判断

**实装依据。** eb5e14462 的中继函数与 CLAIM 两个源归档一致。G305
0x26ac40、T301 0x26acc0 调用 __wrap___udivdi3，发生在是否到期、
是否要读前四次诊断时刻以及是否转交准备的判断之前。与核心持锁选时
中的 source_index 是两个调用位置。原 SOURCE_DUE_SCOPE 的 not_due
为 1015 和 739。other 包括还没到起点和已经结束时的让行。即使全数
从 not_due 扣掉，仍有至少 681 和 218 次未让行且下一帧未到的入口。
若决策与执行轨迹不变，这 899 次早醒都能避开该宽除法。未换算成耗时，
也没将它们与 287 次过期建立因果关系。

**修改。** 仅 WS63_AUDIO_PCM_SOURCE_OWNER 的中继入口利用
audio_pcm_source_start 已检查的序数上界。先排除起点前和终点后，
再用 elapsed < uint64(next) × period 判断未到。两项均为 32 位，
乘积不会越过 64 位。周期由原有非零检查保证。首四次计时需要精确
定时器归属，且只有跨过下一槽才求商。持锁租约、实际生成前后的二次校验、
原截止点、接收顺序和 credit 保持不变。

**验证。** 新增的真实中继测试在原实现和当前实现都通过，覆盖提前
1 µs、恰好到期、末 1 µs、前缀内外跳帧、同一槽额外的定时器记录、
逐帧归还 credit 和收尾。时钟、任务、传输和中断为夹具。
Clang ASan/UBSan 普通池 1875/1875、1440 B 池 1877/1877。
同一份 SDK 选项下对比实际 RV32 对象。原函数 920 B，所选 proposed
970 B，栈帧都为 96 B。另三种共用中间量或分类的对象为 112 或 128 B
栈帧，未采用。原对象 +0x10e 调用变成首四次且跨槽才到的 +0x3a4。
没有新板测、射频或时延结论。清单 61 项，摘要
87eef33ec8ddf407c04e8a3edb24bb052f77c9b812b785ab4660dcba2ae2900a。

```bash
d=artifacts/ws63-audio/relay-source-entry-20261217
(cd "$d" && sha256sum --quiet -c SHA256SUMS)
sha256sum --quiet -c "$d/current.sha256"
PYTHONPATH=tools/ws63_audio python3 -B "$d/audit.py" | cmp - "$d/verified.json"
python3 -B "$d/object.py" proposed "$(mktemp -d)/candidate"
bash "$d/host.sh"
```

### 2026-12-17　首个链接核查失败与修正

e57a04e82 的 node1 已生成 ELF。构建在 release_linked 的
actual_producer_snapshot_before_public_copy 检查停止，node2 尚未启动。
保留 relay-entry-sdk-20261217/node1.log 和未放行的
build-host-relay-entry-node1-20261217。未烧录。G305 和 T301
仍沿用上一轮的身份，方格与 E310 没有新操作。

旧工具以读取调用地址小于提交调用地址为条件。实物指令中，0x26ac6c
按首四次条件跳到 0x26ae76，0x26aea8 调用原来的只读函数，0x26aeac
跳回 0x26ac70 后才在 0x26aca4 调用音频源。重用 wake_budget_evidence
的局部可达性核查。仅接受唯一读点、唯一提交点，读点能在提交前到达，
返回后能走到提交且不能再读，提交后不可再到达任一调用点。另查本地
子程序是否会重入这两个点。直接子调用按会返回处理。前缀允许跳过，
实际执行频次与动态使用的计时数据仍待板端验证。

96 项工具测试通过。原始失败 ELF 的三处内存内反例均拒绝。CLAIM 两份
实装 ELF 的原检查输出逐字节一致。清单 12 项，摘要
bc9323420e90fc8a1e452e9e49c197d7ae4c6c1bced4c0e1920815c88f09f29d。

```bash
d=artifacts/ws63-audio/relay-release-flow-20261217
(cd "$d" && sha256sum --quiet -c SHA256SUMS)
bash "$d/replay.sh"
```

### 2026-12-17　常规唤醒短路径的两角色 SDK 复核

基于 e57a04e82 的源端修改，在 5aa139249 重建。相对 d39872fbf，
两端命令的候选选项相同，归档源码变化限 CMakeLists.txt、
app/audio_pcm_endpoint.c 和 tests/test_source_owner_endpoint.c。
3000 ms 源、正常加密、2000 µs 门槛和重启配置保持。这里只做构建和离线复核。

| 角色 | 读点 → 提交点 | 签名应用字节 | 签名应用 SHA-256 |
|---|---|---:|---|
| G305 | 0x26aea8 → 0x26aca4 | 1791488 | 106752b50896d20f566beded2306002584af165d59a86654486cfdf20ab92c0c |
| T301 | 0x26af28 → 0x26ad24 | 1791616 | 7c3e986fe929c78b0f736873d774b84b810b51a3c272b2dd4fcffce71c60fa24 |

G 的 ELF 与原先链接检查失败的 ELF 逐字节相同。两端局部控制流复核通过，
各自拒绝 3 项内存内反例。两份 FWPKG 的头、内容及签名应用匹配，扇区结束
地址均为 0x3e6000。Host 领取复制、记录、刷新与原生收集、会话刷新、
公开退休六条选定静态路径分别为 976、480、480、912、784、672 B。
这些数值只覆盖列出的调用边。Session 替身完成候选准入后主动拒绝设备访问，
未复位、烧录或发流，实际省时和交付变化未知。保留 CLAIM 的原始失败。

复核目录为 artifacts/ws63-audio/relay-entry-sdk-flow-20261217，29 项清单摘要
e80d9fe25589d20a416114a8c89d89e25405139b62a0f10b816d4434f9035b84。
pair.sh 保留原构建命令，重建需另选目录。以下只读取归档。

```bash
r=artifacts/ws63-audio/relay-entry-sdk-flow-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/review.sh"
```

### 2026-12-17　播放游标与接收过期判断

**原始读数。** control-relay-claim-g305-20261217-r1 的 23121305.uart.bin
第 847、898 行和 23121301.uart.bin 第 924、975 行合计 771 次有效消费、
418 次补零，四行 skipped 均为 0。对应至少 1189 次数字消费决策不需要补跳。
第二代已有 TX 拒绝发生在首次消费之前，不能用播放开销解释全部故障。

**修改。** 在 91ded1c57 上，接收任务仍按应用回调前的当前时刻校验。
有播放轴、未重新预缓冲、已到游标且序号距离 d 非负时，过期判据等价于
经过时间 ≥ (d+1) × 周期。d 最大为 32767，先转 64 位，避免时刻相加。
数字消费独立取时，延后不足一个周期保持游标，跨界时仍按完整商补跳。
不改变首次预缓冲、时钟跟踪、播放期限和停止排空。

**主机。** ASan / UBSan 默认池 1878/1878，1440 池 1880/1880。
10/20 ms、回绕、过期前后和超 32 位间隔覆盖 56 组。仅接收任务另验两帧
跨序号回绕，在第二边界前 1 µs、恰到和后 1 µs 均不提前移动播放轴。
整数判据独立枚举 983040 组，含最大 32 位周期的纯算术边界。尚未验证
链接、实板耗时和交付率。原始 FAIL 保留。

```bash
r=artifacts/ws63-audio/playout-cursor-math-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
```

上面 15 项清单摘要 1dcc9e7a51f2040b9c64a020027777a76ba99e3ab112ac233bdb3a49c446390b。

### 2026-12-17　CURSOR 两角色签名候选与单窗冻结

源码 b3c873e79。相对 CLAIM 的 d39872fbf，组合验证源入口短路径和播放
游标计算。两边子项目均有 10 个源文件差异，含测试和独立的 309 诊断
选位代码。构建选项逐项一致，不用本次结果归因单项优化。

| 角色 | 签名应用 B | SHA-256 |
|---|---:|---|
| G305 | 1791488 | 2be7f60f2280569f9997563c1abfd7a632ece955b4d77e1ac6a6d98715eb732f |
| T301 | 1791616 | faf2676b0c60b058104546caa783c0f94a4708f69726e74a89bba9dd368f85f4 |

**离线通过。** 两端 ELF 中 rx_poll、audio_poll 的指令各自在签名应用
唯一命中。前者取消原除法调用，后者在 G 0x25d8dc、T 0x25d95c 以周期比较
跳过常规路径的除法。慢路径仍在。源读点及提交的局部控制流各拒绝 3 项反例。
六条选定调用边仍为 976、480、480、912、784、672 B。FWPKG 两项、全体
清单文件和扇区范围匹配。Session 替身在设备入口中止，未计为通信结果。

**执行约束。** 只允许 G23121305／T23121301，先验证原 CLAIM 两端仍
静止、镜像、复位历史、分区和尾扇区复读。生成并验证两端原应用恢复包。
只写 [0x230000,0x3e6000)，逐板隔离启动并整区比对后再双端准入。
身份或资源不符即止。只观察一次，重试 0，60 秒记录窗。正常加密，
320 B／10 ms，4 MHz 周期 BODY，60 ms 缓存、2 ms 门槛、原时隙与 credit。
两段源各名义 3000 ms，分别记录实际源跨度。比较两代期限、送达、
消费和退场。要求每板新领取和接受均有样本，各两代来源和计数完整，
无孤立投递与计数饱和。原质量判据独立，不得用观测覆盖代替。
不接触方格、309 或 E310。没有 AUTO、RF 或独立 MIC 验收。

归档在 artifacts/ws63-audio 下。relay-cursor-pair-20261217 中 pair.sh
记录两条构建命令，复建另选目录。check.json 固定 ELF、FWPKG 和源差异。
relay-cursor-window-20261217/build/plan.json 固定命令和条件，摘要
9f3bd4413b2a02d58f58b5aeddae2ee3964dc00ae501affb2fecb31d9c4cc1a9。
同目录 tools.sha256 的摘要为
912ec3b58c49333085982f6706ded1c89ed89d165ed771d098839705f73b937c。
离线复核如下。

```bash
a=artifacts/ws63-audio
for d in "$a"/{relay-cursor-pair,build-host-relay-cursor-node1,build-host-relay-cursor-node2}-20261217
do (cd "$d" && sha256sum --quiet -c SHA256SUMS)
done
bash "$a/relay-cursor-pair-20261217/review.sh"
```

### 2026-12-17 CURSOR 实装及取时分账

按 df813145d 固定 b3c873e79，G305 和 T301 各实装一次。各自从旧镜像读回、
应用写入、签名映像加尾部和整区逐字节核对均完成。范围 [0x230000,0x3e6000)，
每端 1,794,048 B。G305 整区 SHA-256 为
55bbcfccad01e3e8278833fb23aade8eeb1494a068f1353f7de9004f65d402b4，
T301 为 9264ecc6ae214118fb1298ead7ad0adfe3be3c0c2d8b3ccd46f9eaf5164c0ec6。
ELF、签名应用、FWPKG、旧区和范围详见下述 analysis/installed.json。

一次正常加密 4 MHz 周期 BODY320，两段之间 STOP 后原通道重启，无重试。
源跨度为本板最后生成减首次生成，分母为实际生成，60 秒仅为观察上限。

|方向|两段实际源跨度 µs|正式有效回调|数字消费|补零|跳过播放槽|
|---|---|---|---|---|---|
|G305 → T301|2989823 / 2989931|213+213 / 600|211+212|169|5|
|T301 → G305|3030191 / 3029978|151+189 / 555|151+189|248|0|

G 600 次提交，96 过期，1 次本地取时失败，503 次原生接受。T 503 次周期
准入中 2 次投影失败、75 次已过本地目标。3 帧正式交付后过期，未计消费。
T 源网格 608，跳过 53，生成 555，2 次在传输前取消。553 次传输尝试中
204 过期、3 忙、346 次原生接受。G 端对应的 5 次差额包括原生到提供之间
2 次 UNKNOWN、1 次原生受阻、2 次已停止。341 次周期准入，1 次派发超时。
两方向 2 ms 回调门槛分别超出 8、9 次，属于回调子集。补零没有逐次归因。
503 和 346 次原生接受的 TX 结果均为 UNCONFIRMED。无 RF 或单向延迟结论。

原始检查退出 1。公开接收过期仍会造成旧清退判据失败。两侧 STOP 记录中
G 待排空 1+4，T 待排空 1+2，均已消费，无尾部超时。两次停止时每板
公共 credit 和原生空槽各 2，首段仍关联，末段 RELEASE，终态静止。
新领取路径按代分别接受 13+5 和 17+7，无该路径计数溢出。旧 CLAIM
同序两方向有效回调为 463/599、308/601。样本量和源数不同，不能据一轮判断优化。
保留旧门槛的原始 FAIL 和全量验收未过状态。

离线修订只涉及两个已复核 core 摘要及本机父级取时增量。归档源码
ws63_service_timing.c 的接收投影和发送最终取时失败都增加 clock_errors。
G 第二代本地 TX_REJECT 中 clock 和 clock_sample 均为 1，父累计增量 1，
RX_CLOCK_SCOPE 全程 341/341 成功。按同板同代扣掉发送项后仍逐项复核
准入和全程 RX。第一版的源码拒绝和旧的混账拒绝见 original.err、basic.err。
两个第二代的过期细分仍未通过。G 含额外 CLOCK_SAMPLE，T 有 1 条未分类
publish。保留 directions.err、first-cross.log 和 bounds.json 的未决项，
未放宽旧的四样本领取时限和 --tx-frontier 拒绝条件。

```bash
a=artifacts/ws63-audio
w=$a/relay-cursor-window-20261217
c=$a/control-relay-cursor-g305-20261217-r1
for dir in "$w" "$c"
do (cd "$dir" && sha256sum --quiet -c SHA256SUMS)
done
bash "$w/analysis/replay.sh"
```

摘要清单分别为 4a8a774225ac15f4016660d45116b4eac67d008ba30c19606a947a1e4d787e28
和 bdb61cff9b84b47cd7a064ce9639ac2698f0666ab0c8cadcbb798c2f3d9448cf。
前者含 board/final.json 和 analysis/{claim,refined,bounds}.json，后者含原始
UART 和 control-result.json。17 项离线测试通过，旧 RAMMAP/CLAIM 账本逐字节复现。

### 2026-12-17 CURSOR 播放跳过和正式回调后的过期

原样重放 52723fbd0 的实装资料，没有新增板测。T301 的 CYCLE_RX 在第 908、
959 行。将它们与同一启动的 CONSUMPTION（981）、RX_PUBLIC（991）和
CYCLE_STOP_TAIL（912、963）关联。行号按 23121301.uart.bin 的换行计算。

|代次|正式回调|消费|跳过播放槽|回调后越过游标|选中后过期|补零|STOP 尾帧消费／待排|
|---|---:|---:|---:|---:|---:|---:|---:|
|1|213|211|2|2|0|85|1/1|
|2|213|212|3|1|0|84|2/2|

**实装源码和计数。** 两代均无回调前过期、STOP 取消或尾帧过期。
CONSUMPTION 的 expired 取 latency_over_deadline，仅在已经选中、消费前
检查未通过时递增。另一个 rx_expire_after 增量来自游标越过已有副本。
两者各自非负，前者合计为零，故两代移除的已交付副本数各为 2 和 1。
空槽也能被跳过，5 个跳过时隙不对应 5 个有效副本。没有逐次过期的序号，
也没有独立的跨端 100 ms 上界。G305 的两项过期计数和跳过数均为 0。

**不能从一次唤醒推定漏播。** T301 第 548、549、988 行中，第一代序号 17
计划 6633705 µs，实际消费进入 6640534 µs，验证 6640612 µs。相同计划
时刻的唤醒样本与后一时刻共用 post 535，6643941 µs 才开始入队，
6644143 µs 才进入 Host。该帧已先被消费。该记录只留存 16/906 项，
缺失 890 项，不能反推三帧分别在哪个工作轮次过期。

**主机边界。** 以 b734bea9d 为基线，test_local_residence_deadline 增加
65535→2 的回绕，经过三槽只有一份副本被越过，当前副本在 90 ms 消费。
100000 和 100001 µs 分别核对已回调／未回调的分账。两池 ASan/UBSan
1878、1880 项均通过。未改播放策略、门槛或源时序。原媒体失败保留。

```bash
r=artifacts/ws63-audio/cursor-sink-audit-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh"
```

清单 16 项，摘要 81e33aeba773377b5d300b316c18dc19ebdd5f5fb10b366cf6c8cf75f7a6b0aa。
held.json 记录两端实际行号。budget.json 另外审查两轮源端时序与指令，
不作为上述三帧的逐帧证据。

### 2026-12-17 发送任务记录的初始化

**实装旧版。** cursor-sink-audit-20261217 下的 budget.py 核对两轮四端
UART、ELF 和反汇编。以 CURSOR T301 的 source_owner_account 为例，
0x2676cc～0x2676d4 对 relay_job 相对 [16,256) 清零。之后 release 覆盖
[32,120)，另有 17 次 sw 和 1 次 sb，共 157 B 立即被覆盖。按这条分支
每笔执行一次估算，两端合计 CURSOR 1155 笔、181335 B，CLAIM 1200 笔、
188400 B。这是已发出的冗余写入量估算，不能外推为 CPU 或墙钟节省。

**改动。** owner 仍在核实来源、lease、代次、序号及绝对时隙之后填入
私有记录。直接写生产者字段和完整定时记录，仅将 Host 工作结果、释放阶段
的计时及错误字段显式初始化。未由 Host 领取时领取时刻为 0。保留生产者
对前四笔之后的定时记录清理、拒绝路径、发布顺序和 source_external 加锁
复核与独立副本。未改时隙、调度、音频内容或安全配置。

**主机。** 在未发布位置预填 0xa5，验证全部有效字段和 worker 输出。
覆盖 40 和 88 B 定时记录、Host 领取成功和无额度、序号跳过、第五笔以后
及取走前一次任务让出。真实端点、任务交接和核心代码，底层发送、时钟、
中断和任务调度为夹具。旧／新三项定向均通过。最终两池 ASan/UBSan
1879、1881 项通过。13 项 LSan 在沙箱内无法启动，原错误保留，沙箱外启用
后通过。未烧录。SDK 指令验证另列。

证据在 artifacts/ws63-audio/relay-note-copy-20261217，复现见 README.md。
24 项清单 SHA-256 e80b014f05cd2290690b03648f43777e0748e065611c3db10f98c6c44ecfa874。

### 2026-12-17 NOTE 两角色固件和 CURSOR 对照冻结

**源码 7d59cd68c。** 两角色仍使用 CURSOR 的参数和同一份加密 4 MHz
BODY320 配置。归档源码共 9 处文件差异，包括单独的 309 观测、主机用例
和构建文件。两个构建均未启用原厂兼容诊断开关，签名应用中均未找到
SLOT_SPAN、CCM_SELECTOR_RETIRED，ELF 无 slot_sample。启动器和应用
逐项核对。构建清单计 1512、1412 项。两份链接审计文件在原清单生成后
产出，外层归档清单也覆盖它们。

| 角色 | 签名应用 B | SHA-256 |
|---|---:|---|
| G305 | 1791488 | 7ce9efbe28cc0f51d07719e319f3fca37df8d9cbb62a028c770d45c3ccfcd683 |
| T301 | 1791616 | a0953c380477165e5b6d7eb5bb6374ee9241e13d21998a0cdabd1442c0dc26a6 |

**链接证据。** note.py 逐项检查两版本的 source_owner_account 与
ws63_native_work_source_external 的 ELF、签名应用和指令。
G、T 原来在 0x267654、0x2676d4 通过局部跳板清零 240 B。新路径分别在
0x26767a、0x2676fa 复制 88 B 的定时记录，0x2676da、0x26775a 发布。
246 B 有效字段各写一次，含 73 B 零初始化，10 B 填充不参与判定。
锁内 256 B 独立副本保留。此项不证明节省了多少实际时间。

两端函数自身栈帧 192→96 B。选取的 owner 和 close 路径分别
208→112、224→128 B，Host_auth_note 仍为 480 B。每版仅 G 新生成该函数
的编译器报告，T 的增量构建只生成两个其他报告。两端独立核对 push、两种
返回及附加 SP 调整。保留初版要求 T 也生成报告的失败和重放导入路径错误。
不代表任务完整峰值。生产者定时记录和实际提交的顺序核对通过，每角色
均拒绝三个反例。设备入口替身仅核对离线准入。

**仅冻结一次新的 G305／T301 双段实板对照。** 对照为封存的 CURSOR。
新条件是实际生效的源记录赋值。各板至少一次 Host 领取和对应提交，核对
两代头四笔留存和稳态、源跳号、过期、有效交付、消费、尾帧和额度。
缺项不判通过。原始媒体判据保留，不从单轮推定性能因果。两次正常 START
各名义 3 s，60 s 为记录上限，原 10 ms、60 ms、2 ms 门槛、信用额度、
无线时隙、看门狗、正常鉴权、加密和 MIC 均保留。零重试。核对原静止
资源、设备排他、映像、复位历史、分区、尾扇区复读和恢复包。只写原
应用区 [0x230000,0x3e6000)，单板终态和整区比对后才允许配对观察。
出现不一致先停。不操作方格、309 或 E310。

**复现。** 位于 artifacts/ws63-audio。构建见 relay-note-sdk-20261217 的
pair.sh，复建需新输出名。check.json 记录签名应用、ELF、包和源差异。
离线重放用 bash artifacts/ws63-audio/relay-note-sdk-20261217/replay.sh。
该目录清单 45bf2ca085f754d3205a604f497a5308ad202c5a598ce2523ee97d95a9f735ce。
两份 build-host-relay-note-node{1,2}-20261217 清单分别为
3d3ade6fafcd7f01d7fbc6a752d8c745aca482740b8e9c8344149d3aa28cd97f、
bfb3eeaa7d5734b685cee36827450f5186465aa702ccb9034a485c80ec3ef8dd。
relay-note-window-20261217/build/plan.json 与 tools.sha256 摘要分别为
543ce191da388807c1091dafc04f2f3aa5a37ccee4df31e38888d3cfd0c878b0、
83a37d182981d9f99cfff29a8ebc0c5511c82927c6655ae720563745218e1acc。

### 2026-12-17 NOTE 实装与分向对账，原判 FAIL

源码 7d59cd68c，冻结 889c5faa0。只操作 G305／T301，原 4 MHz 加密
周期单片 BODY、320 B／10 ms、60 ms 缓存、r1、2 ms 派发检查、两份原生
额度。一次双段，不重试。无方格、309 或 RF 采集。各自原应用区和最后
扇区已复核并保留。两份签名应用加 0xff 尾填充与实装区各 1,794,048 B
逐字节相同。范围 [0x230000,0x3e6000)，整区 SHA-256 如下。

* G305　938f42b08fbcb46a00340424cf8a97e2dfa78f9faaac584fe8e482e6a38c51a8
* T301　954a763fdb34a83e9031acb60b6e5fb158fe1b1efa273b90f6d5807f9af5685f

**实际运行。** 各板源跨度取生成末帧与首帧本地时刻之差，60 s 仅为观察
上限。入口按正式回调计数。两端内容错、重复和应用 ISR 调用均为 0。
未获得带误差界的跨板映射，消费未计入校准时延通过数。

|方向|两段源跨度 µs|正式有效／生成|数字消费|补零|播放跳槽|回调超 2 ms|
|---|---|---|---|---|---|---|
|G305 → T301|2989976 / 2989938|217+233 / 600|217+232|80+65|1|6+2|
|T301 → G305|3010103 / 3040026|136+136 / 593|136+136|153+159|0|2+0|

* G 发送 70 次过期。原生接受的 530 次对应 T 侧 530 次原生入队。
  时钟投影拒收 6 次、准入晚 73 次、完整后派发晚 1 次。T 第二代正式
  回调后有 1 份越过播放游标，已选帧过期为 0。未定位具体帧序。
* T 的 607 个源时隙中跳过 14 个。生成后 2 次传输前取消，591 次尝试中
  315 次过期、1 次忙、275 次原生接受。G 原生入队 275 次，服务层
  已停止 2 次，准入晚 1 次。两端原生接收各自出队和释放同数。上述
  数量闭合没有建立逐包对应。原生 TX 均为 UNCONFIRMED。超 2 ms 的
  回调是交付子集，未再次扣减。补零仍无完整逐帧归因。
* 鉴权处理后领取并接受各为 G 16+5、T 12+12，四组均有同代样本，
  无该记录的错误或饱和。对照 CURSOR，正向正式有效从 426/600 到
  450/600，反向从 340/555 到 272/593。反向 TX 过期从 204 到 315。
  单轮方向变化不同，不能据此认定缩短 Host 等待或带来吞吐收益。

**停止与原判据。** 两次 STOP 后 G 的尾帧 3+3、T 的尾帧 2+1 均排空。
第一次仍关联，原通道重启，第二次后 RELEASE。两次在每端均有
tx_used=rx_used=0、credits=2、native_free=2。T 第二代累计正式交付 450、
消费 449，原 retirement、normal_control 和生命周期总判据仍失败。
原控制进程退出 1。保持这条失败与独立的游标过期分账。终态双端均已
恢复执行，资源静止、工作任务收支相符，retired_used=0。
post 的 credits 取自未占用的故障快照，不能替代两代 STOP 在役读数。

**复核。** 第一目录的 analysis/installed.json 列出旧区、签名应用、ELF 和
整包摘要。analysis/claim.json、ledger.json、bounds.json 分别核对观察
覆盖、方向计数与过期边界。board/exit、post 和 final.json 保存终态。
第二目录保留原始 UART、控制回执和失败判据。离线重放及 17 项测试通过。

```bash
a=artifacts/ws63-audio
r=$a/relay-note-window-20261217
c=$a/control-relay-note-g305-20261217-r1
for dir in "$r" "$c"
do (cd "$dir" && sha256sum --quiet -c SHA256SUMS)
done
bash "$r/analysis/replay.sh"
```

两份清单各 306、156 项，摘要依次为
f39eda619cfbf9ab372130a3963103fd60fda5a24cc4e32121e96877cb341882、
a171027adaef8a3a4546e9ce5673320262325a709310f0875cdd40e88c7f6607。

### 2026-12-17　发送租约准备时的重复复制

以已冻结的 CURSOR、NOTE 末代 T301 各前 4 笔受理与 4 笔拒绝为样本。
原 UART、SHA 和对应行号见 `artifacts/ws63-audio/relay-entry-20261217/quotes/`。
两组共 16 个样本均有 IRQ47 的观测区间跨过截止点，其中 8 笔已经受理。
IRQ 入口读点不能确定物理到达时刻。NOTE 共 315 次发送过期，185 次在
选定目标或更早，另有 77 次在输入检查前已越线。不能从是否跨线判断单一根因。

**已核实的实现。** NOTE T301 的 ws63_service_tx_prepare 在
0x2b3a90～0x2b3abc 先经 32 B 栈副本再填目标，包含一次 44 B 清零。
既有检查已拒绝状态、计划、输出互相重叠。保留全部准入检查，直接向空槽
复制计划，重置每个分片结果、回收位图和流水号，再置 PREPARED。发布仍需
真实下层受理，归还仍需实际 take。未改变中断锁、时限或 PCM。

**主机。** 上述目录内 `host-G9HjCOBj/ctest.log` 为 224/224，
`run.log` 另验证修改前后两种枚举布局共 44 次，含污染空槽、有并存租约、
改写结构尾部填充、拒绝不改状态或租约。原 `host-tOiThNSF` 受 ptrace
限制，LeakSanitizer 退出，后续保留 ASan/UBSan 并关闭泄漏检测。
运行 `bash artifacts/ws63-audio/relay-entry-20261217/replay.sh` 写入新的
独立主机目录。SDK 指令变化和实板收益待复核，原失败保留。

### 2026-12-17　Host 让出时重新核对到期的播放轴

源优先提交的本轮 TX 检查可能发生在播放时刻 D 前，后面重设唤醒和接收
处理仍会占用时间。旧端点在让出前只看状态，无法区分此时播放是否已到期。
在 `audio_pcm_endpoint_handoff_ready` 内查询同代播放轴，有轴才取一次
TCXO。到期、读时无效、早于已知源轮询或生成结束及后端故障时，保留本轮
已有控制和完整轮询。无轴仍可让出。旧代次、上下文错误继续上报。
没有提前消费、修改播放轴、移动截止点或另加 sink。

**主机反例。** 在 D−1 完成优先提交与 TX 轮询，再于三个时刻判断让出。
模型将让出后的下一轮推至当前格结束。每个格为 10000 µs。
D 和 D+9999 两种场景均注入一帧，D+10000 另有后一帧。

|让出前时刻|旧实现过期／消费|修正后过期／消费|
|---|---|---|
|D|1 / 0|0 / 1|
|D+9999|1 / 0|0 / 1|
|D+10000|2 / 0|1 / 1|

最后一项仍丢弃过期首帧。两种池各通过 89 项主机回归，ASan/UBSan 开启，
泄漏检查关闭。原始反例、故障分支修正及最终输出见下列目录，53 项清单
摘要 4d33a8f42a1f32030c7435b3c8b599eab11bfd71ebaeae4ad1b4d46bb359f204。
没有实板因果证据证明 NOTE 的一次消费跳格经过此路径。时钟仍可在两个
已知下界之后回退，读时后也仍可被抢占。新增读时和查询的实板开销待测。

```sh
r=artifacts/ws63-audio/relay-handoff-playout-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
bash "$r/replay.sh" "$(mktemp -d)/results"
```

### 2026-12-17 READY 的 G305／T301 单窗口冻结

只在 23121305 G 与 23121301 T 比较 NOTE 和 d032a5bbd。候选同时启用
28d1e6370 的直接槽准备和让出前播放到期复核。两项的单独贡献不可分辨。
4 MHz、双向加密、320 B／10 ms、周期 BODY、每端两段各 300 帧、观察 60 s，
仅一次，失败不追加。保留原准入、资源、时钟和内容判据。复核 SOURCE_HANDOFF
及两代 CYCLE_AUTH_CLAIM。未执行的分支不能算优化通过。该档不验证 1440 B、
5 ms、AUTO 或跨芯片互通。先核排他、旧应用、静止、分区及末扇区，再准备恢复。
仅操作两板 [0x230000,0x3e6000)，逐板回读并确认可退场。异常立即停。

SDK 及独立代码证据在 artifacts/ws63-audio 的 relay-ready-sdk-20261217
和 relay-ready-code-20261217，见 verify.sh、report.json。主机核对通过，
首次缺少增量栈文件的错误留在 pass1.err，复核沿用相同地址和相同机器码。
node1、node2 均核对选中 37 个函数与签名正文。签名应用依次为
e249c1eb121cab0f9eb0e2e3177c78b2385b7b24b5901727a21521e9387183a2 和
64aeb6ca84d2d9994f3b971634cb3019e650ccf5d14ec715ca43e1397f5bc767。
relay-ready-window-20261217/build 的 plan.json 和 tools.sha256 的摘要为
c09156f665faa3f25c095d36cc7dfc3dd19547776984368e6f665fc47ac2e595 和
ee1d2030a9a0bee20ece5ac3a39950c3b02b7f0304c97e4382baad70208ca956。

### 2026-12-17 READY 固定窗口实板 FAIL

按 2cb05f7e5 执行一次 G305／T301。两块应用区均完整回读，含尾部。
原 control 退出 1，未重跑。两板退出后资源及独占检查通过。两段分别实测如下，
时长为本机首末生成完成之差，单位 µs，60 秒仅为观察窗。

|方向|源跨度|生成|原生接受|对端正式有效|实际消费|过期（交付后）|补零|
|---|---|---|---|---|---|---|---|
|305→301|2990024 / 2989921|300 / 300|257 / 281|236 / 244|234 / 241|2 / 3|62 / 55|
|301→305|3009960 / 3030203|286 / 280|159 / 133|156 / 132|156 / 132|0 / 0|134 / 161|

两方向正式回调均未见内容错误或重复，STOP 前后取消计数为零。两代均执行
CYCLE_AUTH_CLAIM，G 取走 15 / 7，T 取走 4 / 5。SOURCE_HANDOFF 分别
299 / 459 次，均等数恢复，未见错误。G 的 62 次原生拒绝均为过期，T 的
272 次拒绝中 268 次过期、4 次 busy，另有 2 帧未进入原生尝试。
不能由差额认定空口丢包，也不能从一次组合变更归因单个机制。
TX 退休和空口状态分别验收。无 RF、跨板时钟或高格式结论。

证据根为 artifacts/ws63-audio，control-relay-ready-g305-20261217-r1
和 relay-ready-window-20261217 分别保存 UART 与原判、板级前像、安装、
双读和清退快照。SHA256SUMS 摘要依次为
31554d3066f7712078b748e00de7e4e1cd19fb472545f7dda938f0849a57c1e0 和
dc848bc7399cb34bc4cbc29a5b481d5c18fa55b6946172ba0fb3a136fb89b704。
只读核验在两个目录分别运行 `sha256sum --quiet -c SHA256SUMS`，
查看 board/review.json、board/final.json 和 build/review.log。原 operator/run.py
包含硬件动作，勿用于离线复查。

上述表格为各端按代次汇总。原判 same_first_packet_witness 在 G305→T301
为 false，首个 TX (16,0) 与首个 RX (17,1) 不同。反向均为 (22,4)。
原双向账本因此拒绝，不从单端计数推定逐包配对成功。

### 2026-12-17　READY 与 NOTE 的独立复算

单端汇总中，T301 的生成后过期拒绝从 315 降至 268，同时跳号 14→40，
实际生成 593→566。原生接受分段为 138→159 和 137→133。不能将总量差值
等同于稳态吞吐改善。G305 收到的正式回调中，本地 2 ms 超差从 2 增至 14。
本轮 G305 首发 16/0 所在的事件有 LATE 记录，T301 组 16 有 0x8081，
掩码 0x8001。不据此判定未发送或具体空口错因。仍需分开定位预约至入队
和上一次 Host 任务占用。T301 token 714 的 14658 µs 区间可核对累计中断，
没有 Host 入口的分界，不能分别指认两个子区间的原因。

只读复核用 `bash artifacts/ws63-audio/relay-ready-review-20261217/replay.sh`。
该目录 SHA256SUMS 为 c43921eaf34844b5344b32708a65d683959d64f7db0ad00f7418cd9ed254990c，
含原脚本拒绝的证据。无追加板测。

### 2026-12-17　补足 READY 的 Host 入口 IRQ 观测

G305／T301 的 READY 原判失败不变。归档 `artifacts/ws63-audio/relay-ready-gap-20261217/`
的 gap.json、gap.py 将原始 UART 关联到本地 FIFO 发布和 Host 回调。
T 首段第 119 条延迟样本在预约后、真正投递前发布。通知时 post=713，
真实持有者为 post 714。Host 入口已比本地投影目标晚 2788 µs。
第 120 条在 714 仍运行时发布，至该回调返回还有 4263 µs。
此前计数只涵盖上次退出到下一预约，不能分辨这两段内的中断开销。
仅有 4 例留存，不能将其归因为无线丢失或外推至全部缺口。

仅在已有 Host wall 诊断配置下复用进入任务时的累计计数，保留当前和上一
持有者，按 publication token、post、父代次和流代次关联。原有固定数量的
准入拒绝样本在退出后输出 R1_ENTRY_IRQ。缺失主体、回调先于发布或新旧代次
不一致时不据此量化等待。解析器拆分有界观察与因果结论，新增记录不改变
交付、消费和资源门槛。没有修改 PCM、业务队列、空口参数或信用额度。

主树检查见 `artifacts/ws63-audio/relay-entry-irq-sdk-20261217/` 的 host.log、
sanitize.log、tools.log。GCC 与 Clang ASan/UBSan 各 5/5，Python 96/96。
旧 NOTE／READY 对照和原签名拒绝冒认测试见 relay-ready-next-20261217/。
以上均为主机或历史数据，SDK 与新增板测另记。

### 2026-12-17　4 MHz Host 入口中断计时的单窗口冻结

**构建通过。** 实装前的候选源码 55f28a7f9，工具审查 5a3bd22a7。
原始构建在 `artifacts/ws63-audio/relay-entry-irq-sdk-20261217/`，
命令见 pair.sh 和 verify.sh。check.json 对照上一版 READY 的 ELF、map、
签名应用和配置，order.json 核对实际链接的发送顺序。每个节点比 READY
增加 576 B 签名应用，均落在既有 [0x230000, 0x3e6000) 应用区内。

|角色|签名应用字节|SHA-256|
|---|---:|---|
|G 23121305|1792128|96e1d27b3289d5e6d940a0e6cec08a2b5d534bc10d413f3c5dc5e4468b02b827|
|T 23121301|1792256|4d6ef76ea3ad3e29171de0c62f94e4b2d497ec09786d8ee97bbdff810aceb62f|

**已冻结的范围。** 计划 `relay-entry-irq-window-20261217/build/plan.json`
的 SHA-256 为 5823b16a3f87a633f18c5182405ba7fa650e7c15f11052d90edada1541215bed。
工具清单 build/tools.sha256 的 SHA-256 为
c8bfab9dd243463843a0d52b9a79d42b846921114367e73866c395186412eacd。
构建和审查间的 148 项观察工具只有 passive_transition.py 不同，独立检查
两版摘要。该双板窗口没有仪器操作。预检在 Session 入口中断，未接触设备。

按 READY 维持原加密、320 B/10 ms、4 MHz、Host 2 ms 判据、credit、
看门狗、相位、STOP 和重启约束。一次 60 s 观察，零重试。每端两段各
名义 300 帧，时长按实际记录。先验证旧镜像与双板资源静止，独立备份和
全区回读，任一异常保留原始结果并停在该阶段。与方格实测错开。

按 CYCLE_TIME 和 CYCLE_AUTH_CLAIM 复核两代与实际交接。每端最多四条
保留的迟准入分别要求 R1_ENTRY_IRQ v1 和同持有者关联。T301 至少需一条
合格记录才能评价本项观察。未覆盖和不合格单列。区间累计中断无法定位
具体 ISR。采用原有正式回调、消费、期限、停止和资源判据。业务预算仍只作
影子评审，未启用 AUTO。审查仓库内记录不代表已经实测。

### 2026-12-17 ENTRY_IRQ 4 MHz 实板结果

**总判据 FAIL，新增计时有两个有效样本。** 仅执行上述一次，控制进程
退出 1，未重试。宿主源码 55f28a7f9，冻结 a23089029。两端旧应用读回、
备份、签名应用写入及 [0x230000,0x3e6000) 整段逐字节比对通过。
G305 与 T301 的整区 SHA-256 分别为
1217f6ce9c05dacd1fef67527c02a341befb67d120beaff72b6c7670f7e24fed、
a6ffba47bb242f493622e67e783c062706723e3b0a096ead51cd3f417a355a1c。
真实条件是 320 B/10 ms 加密双向，60 s 仅为观察窗口。未用射频仪器。

|方向／代次|源首末实际生成差 µs|实际生成 / 网格跳过|原生接受|对端有效回调 / 数字消费|对端补零|
|---|---:|---:|---:|---:|---:|
|305→301 一|2989915|300 / 0|254|238 / 238|61|
|305→301 二|2989742|300 / 0|273|263 / 263|37|
|301→305 一|3030007|294 / 10|116|110 / 110|183|
|301→305 二|3040124|298 / 7|155|152 / 152|147|

- 305 端 600 个 TX 终态含 72 次过期、1 次失败和 527 次 UNCONFIRMED。
  301 接收 527 次，1 次投影失败、25 次准入迟到、501 次交付。
  第 2 代 305 发送侧另有 1 次取时失败。不能将两端取时失败配对。
- 301 端 592 个 TX 终态含 318 次过期、2 次失败、1 次取消和 271 次
  UNCONFIRMED。305 接收侧分出 UNKNOWN 1、阻塞 4、停止 2、
  迟派发未交付 2。其余 262 有效消费。业务有效交付按实际生成分别
  501/600 和 262/592，远低于目标，不能按进入原生发送的数量缩小分母。
- 正式回调达到或超过本地目标后 2 ms 的计数，301 两段 6、0，305 为 9、7。
  两端消费后过期和 STOP 已交付帧取消均 0。无跨端校时上界，未验证
  100 ms。301 的尾帧 2+3、305 的 3+5 均排空。双方首次 STOP 保留关联并
  重启、二次 RELEASE、原生与公开可用数各 2、最终静止均通过。
- 301 的 25 次迟准入保留前 4 次，另 21 次无细项。组 62、162 关联上次
  Host 的入口和出口，与关注区间分别交叠 1545、4752 µs。区间累计 IRQ
  不能定位其中执行了多久。组 160、173 没有对应的在途持有者，不能把
  全零读点当作零等待。未推断某个 ISR 是根因。

原始证据前缀 `artifacts/ws63-audio/`。每个目录的 SHA256SUMS 摘要如下。

|目录|项数|SHA-256|
|---|---:|---|
|relay-entry-irq-window-20261217|295|baef9bfe7c1c32544b52dd8552509cdef6f5840e5b4349bfdeaacf5ce7a9ea02|
|control-relay-entry-irq-g305-20261217-r1|156|5995752c7301f556f1bf94efce62d002f10f46116a3ab6bef8583f1510041a34|
|relay-entry-irq-review-20261217|7|f06ca41d738e62cd8b329f59552bb4494228b5a363a90ceaecc3485424ecd682|
|relay-entry-irq-sdk-20261217|10411|985d36c824bb5a40b45352168b4b5ab8677f1eb42aff52fa9c654d5a51361446|
|build-host-relay-entry-irq-node1-20261217|1527|46f0ae5171ab0291b3f1b9ded8798a4732ddfc9f3c10eb286db8380f681f9de0|
|build-host-relay-entry-irq-node2-20261217|1427|f714b3c24d89173d8f6c87a03f4cadc9924ac056c20a034bf120da89579bcaee|

```sh
a=artifacts/ws63-audio
c=$a/control-relay-entry-irq-g305-20261217-r1
(cd "$c" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$c/body_direction_ledger.py" "$c"
python3 -B "$c/body_direction_ledger.py" "$c" --tx-frontier
```

首项方向账可生成。扩展账及对应 post.py 均退出 2，保留原拒绝
`unresolved rejection population`。305 第二代 attempts=300、assigned=299、
busy=0、clock_sample=1。后者未进入期限分支，不能合成 27 次过期。
不得修改原脚本令该轮通过。

### 2026-12-17 ENTRY_IRQ 取时分账

这是同一轮 4 MHz 实板 UART 的离线复核，不新增实板轮次。封存入口与原始
`--tx-frontier` 仍报 unresolved rejection population，退出 2。复核该轮
`ws63_service_timing.c` 拒绝映射，只有 CLOCK 阶段且实际生成和 deadline 之间的
取时超时会产生 CLOCK_SAMPLE，尚未分组。显式分账要求该阶段计数恰被此原因
覆盖，BUSY、已赋组、各拒绝阶段和各原因同时配平，缺失或饱和则保持未知。
本地过期首次超差点依旧只针对 expired。选窗耗时、IRQ 抢占与调度等待未分离。

|发送方|代次|过期|未赋组取时失败|未赋组忙|
|---|---|---:|---:|---:|
|G305|1|46|0|0|
|G305|2|26|1|0|
|T301|1|177|0|1|
|T301|2|141|0|1|

T301 共 318 次过期，进入时 58、读时后 36、选窗后 62、进入发布路径后 162。
最后一项按首次超差细分为 input_enter 106、input_exit 40、native_enter 10、
locked 1、publication 5。代次累计值按差分统计。不能将第一次看到超差的
调用点认作 CPU 瓶颈，取时失败也不归空口缺帧。

```sh
a=artifacts/ws63-audio
w=tools/ws63_audio
c=$a/control-relay-entry-irq-g305-20261217-r1
PYTHONPATH=$w python3 -B -m unittest test_body_direction_ledger
python3 -B "$w/body_direction_ledger.py" "$c" --tx-frontier --split-clock-sample
```

18 项测试通过，普通方向账和旧版逐字节一致，所有旧 FAIL 保留。
$a/relay-entry-clock-ledger-20261217 的 8 个文件封存清单 SHA-256
a06ce9074eae1101f881e4ef0f801e56684c12f18344777aa42f2a804ba0afbb。

### 2026-12-17 同一 SDU 回执内的相邻组选窗

仅改 audio_iob_collect_project_origin。一次同步搜索内，前一个候选已完成、
组号相邻、同一组轴、同一个无线时间样本且速率误差模型为 0，才平移既有
group 和 next_opening 的区间。单包准入已验证周期等于组间隔。向后移一组只需
复核最大距离和两个区间右端点能否安全相加；否则回到原计算并保留原拒绝次序。
开窗沿用前一个 next_opening。跨切换点从独立投影重新开始。每次新回执、非零
速差与动态取时保留原处理。未改选窗后第二次取时、发布检查、r1、缓存和 credit。
零速差只表示本地模型，不是时钟已校准。

* 主机重放与差分见 artifacts/ws63-audio/relay-entry-irq-priority-20261217，
  56 项清单 772599ad119282aeb451f5f34503778e466c0913d85718db27ed63d5109c28ce。
  两代的接收组候选按原始回执另算，选取双方第二代共 16 条保留记录，
  目标、开窗和截止一致，投影 80→48，单包准入仍 16 次。30 万条差分一致。
  调用下降比例不能换算成实板过期改善。
* GCC 首轮 8/10。relay-adjacent-projection-20261217 下的 plain-failure.log
  与 padding/ 保留原断言和失败目标的 memcmp 包装重放。两个独立成功结果
  的 128 B 对象仅在偏移 60、61、92、93、124、125 不同，均在三个时间
  窗末尾的填充区。现对成功结果比较全部 17 个语义字段；任何失败输出未变
  仍用 memcpy 的字节快照以及整块 memcmp 核验。未为通过测试改运行时布局。
* relay-adjacent-sdk-20261217 的 plain-fields.log、sanitize-host.log 各
  10/10。隔离环境中 LeakSanitizer 无法跟踪线程的首次运行也留存。复现用
  bash artifacts/ws63-audio/relay-adjacent-sdk-20261217/host-check.sh plain
  及相同命令末参 sanitize。本节未判双端 SDK 或实板性能。

### 2026-12-17　ADJACENT 双 WS63 4 MHz 单窗口冻结

只验证同一份回执内相邻组计算短路。源码 6412c3a5bdcb1bb4c4a666a0c6e13c2ad5fa2a57。
证据根目录为 artifacts/ws63-audio/。两次 SDK 构建在
build-host-relay-adjacent-node{1,2}-20261217。G305 和 T301 的签名摘要依次为
03f747ee4771083d6eeba9d1f37d55a448f2fcb6f2fe407a864d2d9305b81fb2、
ba57100b3cafe8736836908177edfc6b2c5751d77486272f40a4ec49b45a2d96。
两个 FWPKG、ELF、签名与旧版整区 SHA 绑定在下列计划和 SDK 核查中。
首次归档检查在成员 45 停止，见 relay-adjacent-sdk-20261217/initial。
archive-review.json 复核 245 项，除索引时间外仅有 14 个 ar 头中权限
100644→100600，正文、索引内容和填充均相同。后续 check.py 固定差异集合。

同目录 stack.py 要求人工复核，原退出状态保留。两端各 60 条有值的路径
只有 tx_collection_arithmetic 从 960 增至 976 B。目标函数在
0x25fbc8 和 0x25fc48 的签名指令均为 112 B 栈帧，原为 96 B。两端代码或
只读段各增 236 B，静态 SRAM 输入 184804 B 不变。增量构建 node2 只保存
2 个 .su，另 100 个未配对，不能把 node1 报告计为 node2。实机前可复算
python3 -B artifacts/ws63-audio/relay-adjacent-sdk-20261217/manual-review.py。
ENTRY_IRQ 的 Host 观测峰值 4244/3960 B。结合 16 B 增量可进入一次有界
测量。仍有每端 24 条未闭合路径及中断、ROM 边界，需实测 8192 B 栈、
峰值不超过 7168 B 且无溢出。没有最坏值证明。

relay-adjacent-window-20261217/build/plan.json 的 SHA-256 固定为
a80033b1d778aa2158fbab8cade7b87dea861f14d5fcb62b71280a3cb3708e85。
复现及冻结顺序见 relay-adjacent-operator-review-20261217/README.md。
五个入口静态复核、149 项工具身份及截断在设备会话前的预演通过。
仅 23121305 G／23121301 T 各自 [0x230000,0x3e6000) 的应用区。
先核前一窗口资源、整区和末扇区复读、备恢复包，再逐板写入与完整回读。
一轮零重试，60 秒观察，每端两段各 300 格名义 3 秒。加密 320 B/10 ms，
保留时隙、时间轴、2 ms、缓存、信用、看门狗及原准入。无方格、309 或 E310。
按原 control、两代正式回调、内容、消费、补零、取消和资源核验。额外核查
原有 Host 入口 IRQ 覆盖及同一回执的相邻组可达性。单轮不能断定性能因果，
原始判据失败仍保留。当前仅冻结，尚未操作设备。

### 2026-12-17　ADJACENT 实板结果（FAIL）

按 995a6930aa051bba18ff9487b6c4a98a6becaf54 执行一次，未重试。固件源码
6412c3a5b，签名见上节。原区与 ENTRY_IRQ 完全一致，末扇区复读相同，
双方均留存恢复包。每端只写 [0x230000,0x3e6000)，1,794,048 B 全量匹配，
包括签名区和尾部。G305 新整区 35fc150aa1aaff0c2061c05008d55c1b842cefa7ebdc9884e65a62202c08737d，
T301 新整区 c56e663d671a5a76549526db60e3cd749c587b447494c1989b297b35a7876ed5。
单独启动均按预期等到无对端超时。在两端静止后才开始联合试验。

60.027 秒为观察时长。下表按发送方至接收方，跨度取各代源首末生成时刻，
单位 µs。每段均实际生成 300 帧。G 两段计划格数合计 600，T 604，T 跳过 4 格。
正式回调数等于该方向实际消费数，最后一列为发送端原生提交。

|方向|首末跨度|正式回调|补零|合计有效 / 生成|原生受理|
|---|---|---|---|---|---|
|G305→T301|2990013 / 2989973|219 / 209|79 / 88|428/600 (71.33%)|478|
|T301→G305|3009840 / 3010035|160 / 174|134 / 120|334/600 (55.67%)|338|

* G 发送过期 122。T 收到 478 个原生观察，时钟拒绝 1，准入迟到 48，
  完整派发迟到 1。T 的 48 笔迟准入中保留 3 份入口，45 份未保留。
* T 发送过期 260，另 2 笔在后端之前取消。G 收到 338 个原生观察，
  复制受阻 1，337 笔进入服务层。两笔在服务停止时挡住，335 笔进周期门，
  准入迟到 1。STOP 的两笔服务层挡住与两笔公开发送取消属于不同层，
  不互相抵销。方向账中 before_BODY_UNCLASSIFIED=2 保留原口径，补充核对
  见 RX_SERVICE 的 seen/stopped/pushed/push_failed。以上均为计数对账。
* 816 笔原生受理全部装载、退休、Host 收取，均为 UNCONFIRMED。
  两端最终均 2 个空闲槽，无在途、未取完成、原生取消和过期。原生两端
  计数差为 0，不能推导逐包空口成功。已交付后取消、播放过期均 0。
  两次 START、同通道正常 STOP、最终清退及资源检查通过，两个处理器恢复运行。
  G 的 20 个 Host 读点峰值 3672 B，T 的 16 个峰值 4148 B，均未报溢出。
* control 返回 1，两端 periodic_chain 失败。旧 time_bounds、callback_progress、
  rx_lifetime 和 final_callback_accounting 等原判保留。T 另有 digests=false。
  逐样本按对端代次和帧号重建斜坡，两端各 8 个 CRC 全对，但 T 两个首样本
  分别早于本地发送源 origin_us 568 / 618 µs，未满足旧时间条件。应用
  bad/duplicate 为 0。G/T 本地消费延迟最大值为 63790/66443 µs，跨端校准
  样本均为 0。没有逐帧补零因果、持续交付、校准 E2E、AUTO 或 RF 通过结论。
* 相对前轮，G→T 501→428，T→G 262→334。实际生成数和运行时序不同。
  单轮不能证明算术短路使无线性能提高或降低。

封存目录均相对于 artifacts/ws63-audio/。复核整区、退出和工具身份用
relay-adjacent-window-20261217/board/{before.json,new,ready,exit,post,final.json}。
原始 UART 和冻结验收器在 control 目录，复算不需要连接板子。

|目录|文件数|SHA256SUMS 的 SHA-256|
|---|---|---|
|relay-adjacent-window-20261217|299|811bedb057a747bb97c04bfafe9fa34b3a118498fd524920cd18f712fe6b254d|
|control-relay-adjacent-g305-20261217-r1|157|d8ad1fa7840b1e0fbbf234c13cf4cc0e78d621f58143be15cdc076e48570d71e|
|relay-adjacent-review-20261217|16|a81d314dee4c924994ad094bb335043381f5a19ec20ba758d13c37f72b148819|
|relay-adjacent-sdk-20261217|10865|2209e0cbb6111519a2c05dedea0d6dd62fdc09fb0ed2dec0b02e4aa1b958a924|
|build-host-relay-adjacent-node1-20261217|1541|5d1f197e92a522ea68e028026b71e93dab8243cf58e0f18f1fe7615c0d2c5cc4|
|build-host-relay-adjacent-node2-20261217|1441|90f79ea3ee49f187bc399d462bf55bd0debaeefc67956fb5869d2033dd2bd0a5|

```sh
a=artifacts/ws63-audio
c=$a/control-relay-adjacent-g305-20261217-r1
v=$a/relay-adjacent-review-20261217
for d in "$c" "$v" "$a/relay-adjacent-window-20261217"; do (cd "$d" && sha256sum --quiet -c SHA256SUMS) || exit 1; done
python3 -B "$v/post.py" | cmp - "$v/post.json"
python3 -B "$c/body_direction_ledger.py" "$c" --tx-frontier | cmp - "$v/frontier.json"
python3 -B "$c/body_direction_ledger.py" "$c" --tx-frontier --split-clock-sample | cmp - "$v/split.json"
python3 -B "$v/witnesses.py" | cmp - "$v/witnesses.json"
```

### 2026-12-17　ADJACENT 两端第一次超过发送截止的区间

复用 f11ce763d 的一次 4 MHz 实板失败，未重跑。下表每票仅计首个超时点。
clock 列含入口已迟，后段从 input_enter 算到 publication。未下交、超时、
退休是三种独立结果。计数来自两代差分。

|发端|公开提交|进入传输前取消|截至 clock 过期|到 selected 新过期|后段新过期|受理并退休|
|---|---:|---:|---:|---:|---:|---:|
|G305|600|0|26|23|73|478|
|T301|600|2|104|82|74|338|

G 的接收端独立记账。338 次 RX 出现 1 次 blocked、337 次任务领取、
其中 2 次 stopped，335 次进入 BODY、1 次准入迟到、334 次正式有效。
两次 stopped 没有逐帧证据可与 T 的两次发送取消配对。原有合计字段保留。

两种主机编译器对第二代 16 份实际回执重放。15 份可用相邻组，
一次保持原组。55f28a7f9 和 6412c3a5b 的主机投影调用合计分别 78、48，
选组、开窗和截止均与原回执一致。8 份受理样本另与本机原生执行记录相符。
实板没有对全部票逐次计投影调用，不能由此声称设备上节省了多少时间。

T 的 4 份受理样本中，最长 IRQ47 全在发布后开始。第 302、304、305 票
从选组结束到进入提交，第 306 票从时钟采样到选组结束，保守扣除已覆盖的
中断及任务离开时间后，仍至少余 98、138、75、297 µs 未解释。第 309 票
进入时余量 393 µs，到读钟已过 1155 µs，即使扣掉覆盖前 8 µs 及全窗
已记录中断 615 µs，仍超余量 139 µs。余数包含切换和测量成本，无法全部算作
代码执行或可节省的时间。两端下一步分别核查 Host 领取入口及原生发布前的工作。

复算目录及 GCC、Clang ASan/UBSan 命令见目录内 README.md。13 项清单
e5943f23561c7b47dffd617726f19ce4e689b7d0d36348c30924b301d744b74c。

```sh
r=artifacts/ws63-audio/relay-adjacent-receipts-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
python3 -B "$r/counters.py" | cmp - "$r/counters.json"
cmp "$r/projections-clang.csv" "$r/projections-gcc.csv"
```

### 2026-12-17　Host 锁内判断待发副本

在 audio_ws63_host_flush_submissions 的两次判断中，首次遇到 state 为 1
的副本即结束本次扫描。没有命中时仍检查全部槽。保持首次检查和回调后的
重新检查，后者与空队列的唤醒确认仍在同一把 IRQ 锁内。占用数包含在途
和完成待取的副本，不能替代待发判断。首命中只减少命中时的读槽数，
未改变队列、credit、接收窗口或期限。尚未测得墙钟收益。

测试把 sent 回调新提交的一帧挪到最后一槽，保留 FIFO 和额度，分别检查
有空洞时的唤醒保留、下次下交及退休。故意遗漏最后一槽的两个单点改动
均被拦截。GCC 及 Clang ASan/UBSan 各 50/50，另测安全、TX_ONLY_FLUSH
与 SUBMIT_DRAIN 组合。Clang 初次因 ptrace 不能运行 LSan，保留失败。
在允许 LSan 的环境启用 detect_leaks=1 后同组 50/50，记录在
artifacts/ws63-audio/relay-presence-sdk-20261217/leak-test.txt。

主机对照命令见 artifacts/ws63-audio/relay-presence-host-20261217/replay.commands，
清单 dd35e8f47e83db74e02f089474d2ecb8381ba9067e518c555aa6cbd6e04167c6。
此处无新 SDK 或实板结论。

### 2026-12-17　PRESENCE 实板前冻结

源码 1ef2973228b21014fc9b57a7e85d0cebf43a8335。对照使用已封存的 ADJACENT。
两端 SDK 开关和无线参数不变。当前 pcm_submit_drain_version=0，
实板变量仅为 Host 下交前的扫描。回调后的再次检查仅在主机覆盖。
从原 600 笔每端任务记录看到首扫描走命中分支，复核依据见
relay-adjacent-next-review-20261217/review.md。保持原始 IRQ、任务及有界统计。

以下均相对 artifacts/ws63-audio/。build-host-relay-presence-node1-20261217
和 node2 对应 G305、T301。签名应用 SHA-256 依次为
eebdc25fde654592f3643ecdbd124418781cc313cec3e7766d84c247dcbd6960、
a6fc217effb66c8a40ab0606c9e6169aa5c9f1fcd9a7f7088344320aec7f9d6f。
应用、ELF、封包和固件范围见 relay-presence-sdk-20261217/check.json。
该目录清单 ea2a5d30677371b89dcd40fee874d84fb4dd95a1666b3050396a084c531ceb83。
两份最终链接函数均为 518 B，核对全部签名指令。在 0x2ab616 和 0x2ab696
读后比较 1，命中跳至释放锁路径，未中跨距 728 B，终点 5824 B。
两端均保留 Host 受理前检查，原栈帧 48 B 未变。

stack.json 已逐端检查。每端 60 条有值的配对路径和 SRAM 输入 184804 B
均未增大，另有 24 条未闭合。增量编译输出 3/2 份 .su，不能跨端借用。
原版实板采样峰值 3672/4148 B。本次允许测量，不声明最坏栈界。
两端构建和签名复核用 pair.sh、verify.sh，历史目录不能原地重跑。
最初摘要内沿用了更早的标题，原文件保留在 initial-caption，
重算仅 review_threads[0] 文字更正。

relay-presence-window-20261217/build/plan.json 的 SHA-256 固定为
b3053dc7148a94035cf58e3106a6bdae94b67d12bd4bd583d31ebddb46b1d7ec。
派生和静态核对见 relay-presence-operator-review-20261217/README.md。
预演在设备会话前截断，零复位。149 个工具均核对，较 ADJACENT 仅有两项
独立 RF 分析脚本变化。五个操作入口已复核，安装、运行及复盘三份未变。
仅 23121305 作 G、23121301 作 T，各自 [0x230000,0x3e6000) 应用区。
先查独占、前版终态与全区原始读回、末扇区复读及恢复包。每板写后整区复核，
任一步缺失即停止。仅一轮，零重试，60 s 观察，每端两段各 300 格名义 3 s。
4 MHz 加密 320 B/10 ms，保持缓存、时隙、r1、2 ms、credit 及看门狗。
记录原判、两代方向交付和消费、首次逾期、停止与实际清退，不按单轮推断收益。
无 E310、方格或 309 操作。

### 2026-12-17　PRESENCE 加密 4 MHz 实板结果（FAIL）

源码 1ef297322，冻结 f22b0b08c。仅运行一次，无重试。两端原应用区与
ADJACENT 相同，均留存恢复包。应用区 [0x230000,0x3e6000) 各写入一次并
整区逐字节读回 1794048 B，签名和尾部均相符。G305 整区 SHA-256
a24407da83dc1723909ef6ab2e1236f65d2f3aea044d86c7f53b5e321119d753，
T301 为 c0025c19bb2126084df336b8001a2b967fbd4026a62efecda88f42c2b32dce96。
单板发现超时后分别确认静止，双端准入复查通过才启动测量。

观察窗 60.018 s。表中源跨度取每代本地首次至末次生成，单位 µs。
总计分别按本轮真实生成数计算。每方向 320 B／10 ms。无 E310 采样。

|方向|两段跨度|生成|正式回调|数字消费|补零|回调 / 生成|
|---|---|---|---|---|---|---|
|305→301|2989888 / 2989700|299 / 300|222 / 248|221 / 248|77 / 52|470/599（78.46%）|
|301→305|3029816 / 3039988|287 / 289|98 / 135|98 / 135|195 / 158|233/576（40.45%）|

* G 源 600 格跳 1，过期 75，原生受理 524。T 原生观察 524，时钟拒绝 1，
  Host 准入晚 52、完整派发晚 1，正式收到 470。T 仅保留 3 笔准入晚的入口。
  第一代交付后过期 1、sink 跳格 1。该代 CYCLE_RX 和第二代累计周期账均有
  1 帧差额，停止取消为 0，不能归为无线丢失。没有逐帧补零归属。
* T 源 609 格跳 33，过期 333，另有 4 笔 TX_OUTCOME failed。
  CYCLE_TX_REJECT 两代各 2 笔 busy，assigned 分别 285/287 和 287/289。
  CYCLE_TX_CUTOFF 累计 70/139 笔与发布端超时闭合。4 笔未赋组，发生在
  进入原生发布之前。未见 credit、queue、state 拒绝。G 原生观察 239，
  复制受阻 3，服务入口 236，停止挡住 1，准入晚 1、完整派发晚 1。
  原 before_BODY_UNCLASSIFIED=1 保留，停止计数来自 RX_SERVICE。
* 首次超时按入口、取时、选窗、发布四段分别为 G 8/6/8/53，T 62/41/91/139。
  T 在发布前已过期 194，发布内首次跨线 139 中 87 在 input_enter。
  G 发布内有 4 笔 after_copy。区间包含抢占，不能按纯 CPU 解释。
  相较 ADJACENT，两向正式回调 428→470 和 334→233。生成数、调度和
  接收开销均有变化，单次结果未证实扫描短路有稳定收益。
* 应用 bad、duplicate 均为 0。16 个有界样本由对端帧序、方向和代次重算
  斜坡，CRC 全部一致。原时间及周期交付判据仍失败。G/T 接收到本地消费
  的最大值为 66074/67880 µs，跨端校准样本 0。无端到端或长期可靠性结论。
* 双方同通道 STOP 后再次 START 和最终 RELEASE 均有记录。G 两次各排空
  1/1、3/3，T 为 2/2、3/3。原生 524+239 笔均装载、归还、收取，全部
  UNCONFIRMED。每代两端公开池空、credit 2。末次两端原生均 free=2，
  无排队、在途或待收。独立退出快照静止，处理器已恢复。Host 水位 G 20 个
  读点峰值 4244 B，T 16 个峰值 3960 B，无观测溢出。
* 原 control 退出 1。两端 periodic_chain 均失败。T 额外 formal_delivery
  失败，旧 retirement 等式仅计消费和取消，交付后过期的一帧导致
  normal_control 和 restart_lifecycle_observed 也为假。两次正常 STOP 的
  独立观察均为真。保留原判和 legacy-assert.py 第 32 行拒绝。补充 witnesses.py
  明确要求 T 的三个原失败状态并复核差额，未修改验收器或把资源静止写成整轮通过。

数据目录均在 artifacts/ws63-audio/。构建、原区、退场及应用区身份见
window 的 build/plan.json、board/{before.json,new,ready,exit,post,final.json}。
原始 UART 在 control 目录。离线只读命令如下。

|目录|项数|SHA256SUMS 的 SHA-256|
|---|---|---|
|relay-presence-window-20261217|299|735bcb55e504d2fdd968fab7d4d139491aad1dc21053ef20629cc635a89ae0d8|
|control-relay-presence-g305-20261217-r1|157|849e59d8d03c51c34393a9abbc9f03b30a91731ff0a267442a624ae4e712ea4b|
|relay-presence-review-20261217|22|60d9d3cdf4b94f4408585a082244b8c7614ef03a680178201335d1f717a4e6c1|
|relay-presence-sdk-20261217|43|ea2a5d30677371b89dcd40fee874d84fb4dd95a1666b3050396a084c531ceb83|
|build-host-relay-presence-node1-20261217|1442|42e848839d4a6de241d8c57879dbfe9474074f39dcfb565bfd8e0b9df13d99a4|
|build-host-relay-presence-node2-20261217|1441|21422bf1e9f63be1f24f14d634b6c4d951802929659cffccbc846d54456623a0|

```sh
a=artifacts/ws63-audio
c=$a/control-relay-presence-g305-20261217-r1
v=$a/relay-presence-review-20261217
for d in "$c" "$v" "$a/relay-presence-window-20261217"; do (cd "$d" && sha256sum --quiet -c SHA256SUMS) || exit 1; done
python3 -B "$v/post.py" | cmp - "$v/post.json"
python3 -B "$c/body_direction_ledger.py" "$c" --tx-frontier --split-clock-sample | cmp - "$v/split.json"
python3 -B "$v/witnesses.py" | cmp - "$v/witnesses.json"
```

### 2026-12-17　区分选组失败与发布过期，消除重复分桶

**实板原判不变。** 复查 PRESENCE 封存 T301 的 ELF、签名及回读。UART 第
902/953 行各 2 笔 busy。按代次差分，第 903/954 行两段复制前拒绝 66/69，
发布临界区超时撤回 4/0，恰好覆盖发布端 70/69。前者的 4 笔 busy 属 SELECT
未分组，后者的 4 笔撤回属于 333 笔过期。两者不能相互代换，没有这 4 个
busy 票据对应的原始选窗记录。保留两个时间边界和首代切换守卫的区分缺口。
依据为 relay-presence-outcome-20261217/review.md，SHA-256
ae6ed45b82a0a417946c42cf6924c43b4f337565c77ac0f4848cfa4b604cc104。

**实装指令和计数推导。** G/T 的 jobs 和 complete 分别为 299+300、287+289，
四段均无 partial、invalid 或 saturated。原分桶调用点 G 为 0x2a5dc4 和
0x2a5e18，T 为 0x2a5e44 和 0x2a5e98。每次 6 段预查和 6 段提交按同一时间分桶。
因此 14100 次中有 7050 次重复，未单独计时。双端函数已对照实读镜像，旧栈帧
均为 128 B。复算目录 relay-presence-distribution-20261217 的清单 SHA-256
f166ff5679988ffc330d84df14ecd6a48999effb1724ec9fdc2e86d5da4db698。

**实现。** 在 ws63_native_work.c 的 source_distribution_finish 仅于本次
调用保存 6 个分桶索引。更新前仍检查全段时间、计数和累加上限。末段失败时，
前五段也不累加。无新增读钟、锁、全局存储或回调。源任务的 host_exit_us
在此之前已记，非空唤醒跟踪的另一个退出读点和 dirty 唤醒可能在此之后。
不能据此推断本笔提交更快或交付率提高。时隙、参数协商和媒体策略未动。

**主机。** GCC 及 Clang ASan/UBSan/LSan 各 53/53。覆盖 0、各桶上下界、
跨 32 位间隔、末段累加和桶溢出、Host 领取、取消及额度。原 GCC 在包含
生产 C 的模型中遇到两处 -Wshadow，仅重命名夹具回调及其参数，未改告警。
Clang 沙箱内 LSan 因 ptrace 中止，完整检查在本机通过。原日志保留。
此提交未做新 SDK 或板测。相对于 1ebe0b9a0 的源补丁及首轮日志见
relay-bin-host-20261217，364 项清单 SHA-256
aeea4e6b93c57f064524d2cef3028e1063839cf22f6aa666425d97f55c3c49c6。
以下均从仓库根运行，重建使用新目录，不写入证据原件。

```sh
a=artifacts/ws63-audio
d=$a/relay-presence-distribution-20261217
python3 -B "$d/replay.py" | cmp - "$d/ledger.json"
p=$a/relay-bin-host-20261217
out=$(mktemp -d "$a/rebuild-distribution.XXXXXXXX")
cp "$p/host.sh" "$p/replay.sh" "$p/source.sha256" "$out/"
for cc in gcc clang; do bash "$out/host.sh" "$cc" && bash "$out/replay.sh" "$cc" || exit 1; done
```

### 2026-12-17　BIN 两端 SDK 核验

**构建通过，未部署。** 278956dedea4ed3757181cb119e556dc73288042。
沿用 PRESENCE 两条 build_audio.py 命令，仅改输出名。两端均复查 SDK 清单、
Controller 归档各成员内容、ELF、签名及 FWPKG 内的两个文件、地址、长度与校验。
对比实板前版，只变动 ws63_native_work.c 和两份测试。两份候选和所有分析均在
artifacts/ws63-audio/。保留现有两块板的 PRESENCE，未用本次构建覆盖回读。

|项目|node1 对应 305 G|node2 对应 301 T|
|---|---|---|
|ELF SHA-256|20ddd66dae8902909f52a52c6823eb3465f070cc7061ce19e1ba1d0034486b2c|8dd1a5819312ab7cb5693bd296403b869c69742849904cc5992a99c056d62689|
|签名应用 SHA-256|76b17c4d37a918f18b5d5953a5b24c0f192f9470d0dc2a5f447cebbf69553203|0a0dc262dd96c30df7d04bf425be2d440191fe8274b0a5cefde26cda91108448|
|FWPKG SHA-256|099a05307ad28e5b3690ce0fd5e809a7fe1df3a7803452736f9707811cb279c7|37f4a4a828274d0d66a4ff5f10155fe88f663a6935aa4d973828a22982ebb818|
|source_distribution_finish 入口|0x2a5c28|0x2a5ca8|
|预检写入、累加读回|0x2a5dc0、0x2a5e1c|0x2a5e40、0x2a5e9c|

两个入口各 606 B 指令已按 ELF 装载段、签名及反汇编复核。预检中内联一次
分桶，更新循环通过 lbu 使用同一下标。原函数 518 B 和独立分类函数 88 B
合计也是 606 B。函数自身栈帧从 128 B 降至 80 B，未发现追加压栈。
此前优化的 audio_ws63_host_flush_submissions 保持 518 B，签名内容逐字节相同。
比较脚本从上次的“扫描实现发生变化”改为要求本次扫描实现长度和字节完全一致，
见 retain_scan.py、prior-stack-check.txt。未改变板端或交付判据。

每端可比 60 条路径不变，各有 24 条未闭合。增量 .su 各 3 和 2 份。
音频 SRAM 输入段 184804 B，其中可写 177820 B，未增加。不能由局部栈帧
下降推定任务峰值下降，或把首次超时、接收准入、播放过期及 4 MHz 高格式
列为已修复。未追加因果相同的板测或 IQ。下一次评估应分别检查当前源退出
之后的 Host 余段和下一次唤醒，不将更早已完成的发送计入收益。

|证据目录|项数|SHA256SUMS 的 SHA-256|
|---|---|---|
|build-host-relay-bin-node1-20261217|1442|a57cf508176cd373e754641bcc1c75ae85166793fdd84d71d00d613fc13f22bb|
|build-host-relay-bin-node2-20261217|1441|c01f3e1014052d9ab2e5e470348de1079ba60ff8a1d2a6e5c2db12a6c7964d9b|
|relay-bin-sdk-20261217|43|6512a6879593c656248707ebd1ac91306f763ae7037ecf3f53568b0262ad0381|

构建原命令与次序见 pair.sh。pin.py 还要求源码身份、原回读和未用目录，
原地重建将被拒绝。以下离线复核命令只需原件和 Python 3。

```sh
a=artifacts/ws63-audio
d=$a/relay-bin-sdk-20261217
for i in "$d" "$a"/build-host-relay-bin-node[12]-20261217; do
    (cd "$i" && sha256sum --quiet -c SHA256SUMS) || exit 1
done
python3 -B "$d/bin_sites.py" | cmp - "$d/bin-receipts.json"
python3 -B "$d/stack.py" | cmp - "$d/stack.json"
```

### 2026-12-17　发送时钟偏差只提交一次

保留 PRESENCE 的 4 笔未分组忙及 333 笔过期。PRESENCE T301 的
0x2b2dd8 调用 audio_iob_collect_compare 后，0x2b2e04～0x2b2e0e
还把完整的 40 B 偏差从临时槽复制到最后一项。比较函数在所有范围、
相位及数值检查成功后才写结果。现在由现有串行所有者直接提交到
record[2].deviation，保留原结构大小及失败前的最后记录。没有改动选组、
取时次序、期限、无线参数、缓存或额度。未推断提前发布或中断等待缩减。

主机 GCC 与 Clang ASan/UBSan 各 5/5，覆盖比较中途上界溢出、过期
所有者、恢复及前后两种记录次序。未运行 LSan，未在本节点构建或部署。
基线 09b0fc92c，证据 artifacts/ws63-audio/relay-deviation-host-20261217
的 237 项清单 SHA-256 为
144e9bdf671f7523f7167abf49b9309242ffbf3d14c1e399c159426ab5f4d551。
复现时复制 host.sh 和 after.sha256 至新目录，再依次执行
`bash host.sh gcc` 和 `bash host.sh clang`（从仓库根指定脚本路径）。

## 2026-12-17 独立源定时器在生产任务运行中到期

PRESENCE 实板的独立定时器在生产任务运行时到期，T301 为 160/605，
G305 为 56/602。原观察不能确定其中有多少发生在任务刚取走旧时刻、
尚未归还执行权的间隙，也无法把其中任意一项直接等同于发送过期。

* 主机复现。时钟取样为 due−1 µs，随后定时器在 due+40 µs 进入。
  原桥接层保留唤醒但因 producing 跳过下一次准备提示。两个 Host 领取
  入口均可复现缺少准备帧。初版探索还包括共享时钟，不将共享场景算入
  本轮修复。最终红测另有四条拒绝分支的调用计数不符。
* 仅在原有源准备及 Host 领取配置启用。独立源定时器可以保留提示。
  归还执行权时若有提交、控制、RX、Host 唤醒或未知原因就丢弃这次
  提示，保留正常唤醒。原任务下次得到执行权才准备帧，仍复核所有者、
  代次、序号和有效期。共享定时器和提交延后对照保持原行为。无新增
  定时器、PCM 池或 ISR 应用工作。
* `artifacts/ws63-audio/relay-due-edge-20261217/` 保留复现和原始夹具。
  `relay-due-host-20261217/` 在主树整合，修正测试回调参数和类型遮蔽。
  GCC 与 Clang ASan/UBSan 分别通过相同的 76 项，LSan 未开。
  封存 SHA256SUMS 摘要 13a92ce9a0a6dabf443245764f29f2281553c9a3f3cf06f2b15f96488efcf01b。
  从仓库根目录复制后者的 host.sh 到空目录，依次运行
  `bash "$d/host.sh" gcc`、`bash "$d/host.sh" clang`，d 为该目录。
  不操作板卡，实板收益未测。BIN、偏差记录和此修复若一并实装，只能评价组合。

### 2026-12-17　301/305 的 4 MHz DUE 候选和单次实板窗口

源码 636894d0b，工具基准 79b834b00，预演 ca657aaf3。沿用 PRESENCE
的实际板端前像，BIN 只做过离线检查。下列目录相对 artifacts/ws63-audio/。

* relay-due-sdk-20261217/ 两份 SDK、应用签名和固件包核对完成。原
  stack.py 第 123 行按候选地址截取了旧镜像，退出 1，空文件和失败保留。
  原清单 e6bb7f9484dd8286f44c190e6f12ada49aa3d0726bb8d6fa89779777504aa354。
* relay-due-stack-review-20261217/ 的 stack_review.py 独立重放匹配 stack.json。
  两端 flush 入口均移后 32 B，以各自符号重取签名区域的 518 B。变更的 15 B
  分布在 12 个同目标转移，其余 157 条逐字节相同。60 条路径保留深度不变，
  24 条仍缺证。退出分桶的三层小计 224→176 B。SRAM 输入段 184804 B。
  这未证明完整峰值。清单 3819d58cb08d230416a112e44707a8bc5001143ee3b307fabc75feb3e8a2461c。
* relay-due-operator-review-20261217/ 的 README 记录派生及验收命令。清单
  d14126d7cf7106ba8f7b500452386b597ad377f221f77dec08f2597330979e7f。
  五份操作脚本只调整准备和预演的证据绑定及范围。149 个顶层工具相对 SDK
  仅有 coupler_ft1_media.py 一项变化。预演在设备会话处拦截，0 复位。
  relay-due-window-20261217/build/plan.json SHA-256
  5ebb2c193159cc438356c94abb431cceadbf6d80cdfa2cf6d23c97104ec1cdf3。

只允许本窗口按序触及 23121305 G、23121301 T 的 [0x230000,0x3e6000)。
须核对独占、上轮静止状态、分区、历史、应用区和末扇区复读及可恢复包。
新整区目标 SHA-256 分别为
fa3f92f749286078440a0b4c84a350f0a36f21dbc4aa56b8d53698929f51f257、
e44cb35d28001bfe83042db6684ad431b051605d5e4c2814a0d83dd56524b10d。
每端实写后逐字节核对签名及填充，静止后再进入测量。任一安全条件缺失即停。
一次双端观察 60 s，零重试，每端两段各 300 帧名义 3 s，保护开启，320 B/10 ms，
不改变时隙、缓存、r1、2 ms、看门狗、credit 或验收器。原判、实际源时长、
正式回调和消费、补零、取消、停止和资源单列。包括 PRESENCE 之后的分桶、
计时、尾帧及提示交接多项变化，不把单次结果归给一处。不同步操作方格、309 或 E310。

### 2026-12-17 DUE 实板分账

固件 636894d0b，冻结 16e65a139。G305／T301 共一次，零重试。两端旧区和恢复包
已保存，新应用区各 1794048 B 与上列摘要和签名逐字节相符。实际控制进程退出 1，
两端均未通过 periodic_chain。两次 STOP、复用、最终退出、原生退休及控制资源
检查通过。退场读回后两主核恢复运行。未运行 E310 或方格。

|发送→接收|段|源首末跨度 µs|生成|对端回调|消费|补零|
|---|---|---:|---:|---:|---:|---:|
|G305→T301|1|2989989|299|249|249|50|
|G305→T301|2|2989976|300|275|275|25|
|T301→G305|1|3010039|301|193|193|103|
|T301→G305|2|3020333|299|205|205|92|

* G305 发向 T301，599 中 TX 到期 64、原生受理并安全退休 535。T301 映射
  535，准入晚 11，524 有效，按生成计 87.48%。G305 另有 1 个源网格跳过。
* T301 发向 G305，600 中 2 取消、197 到期、401 原生受理并退休。G305
  offered 401，其中 1 blocked、1 在 BODY 前未分类，映射 399，迟派发 1，
  有效 398，按生成计 66.33%。T301 另跳过 5 个源网格。两向全部原生退休
  均为 UNCONFIRMED。总量相等不能证明各帧经空口一一对应或补零原因。
* 正式回调内容错、重复、回调前后 RX 取消、播放过期均为 0。无时钟校准的
  本地消费 922 次，不能判定端到端期限。60 秒为观察窗口。DUE 在两端有
  实际交接，源过期仍是主要损失。单轮不能区分调度、抢占和先前多项改动。

证据在 `artifacts/ws63-audio/`。在各目录执行 `sha256sum -c SHA256SUMS`。
以下依次是目录和清单 SHA-256。

* relay-due-window-20261217，3a61c51a180ddf7097f0ab4801bcdab5c06e20b1b6e05ed55876f6e827d76d85。
  operator 下 prepare、precheck、install、run、review 的实际回执在 build 和 board。
  board/review.json 记录两段，board/final.json 保留资源证据。实板窗口已用完。
* control-relay-due-g305-20261217-r1，bbf46da688dcb0f0260493eecf8c7780ee6cf508602328194e23963054142827。
  两份原始 UART 与 control-result.json 保留 FAIL。
* relay-due-review-20261217，283db5d3a610fcd49382a103202a654413ba540d7296e4c9b6cbc3def56fa312。
  在该目录执行 `python3 -B post.py`，原方向工具不接受本版 STOP 及时间暂存源码
  摘要，保留退出 2。补充复核分别绑定差分、时钟及两代记录，见 post.json 的
  due_diagnostic。不能用其结果代替原验收。

### 2026-12-28　4 MHz 斜坡生成和验证对照 PAIRS

保留 DUE 原始 FAIL。可重放复核见 artifacts/ws63-audio/
relay-due-recheck-20261228/README.md。T301 的 197 次过期中 192 次在复制前。
有一笔在生成前已花去至少 3427 µs。优化斜坡不能解释或消除所有调度等待。
不更改采集相位、最后一刻授权、交付和消费期限、队列、credit 或保护条件。

在小端编译器上，仅当 16 位且首地址和长度均按四字节对齐时才合并相邻样本。
使用四字节拷贝，避免以其他类型解引用调用方数组。逐字节验证仍返回首差位置。
其余格式、奇数样本和未对齐视图走原分支。修改也作用于使用相同斜坡的其他夹具，
不追溯改变已构建的 309 镜像。单文件 HCC 的成功循环估算为每 320 B 生成
1440→880 条、单次验证 2240→960 条。未换算成实板耗时或时延保证。

在仓库根执行
`CC=gcc CMAKE_GENERATOR=Ninja python3 -B tools/ws63_audio/test_host.py 新目录名 --temporary-build`。
本次 relay-pairs-host-20261228 的 1890/1890 通过，包括四种对齐、回绕、逐字节
破坏和边界保护。result.json SHA256
8aa97a4d491b7fcda4cacb405ca3267aefa227e4cddfa97e42aed41137ff5830。
源码归档在同目录 source/，SDK 和硬件须单独验证。

### 2026-12-28　PAIRS 构建和唯一一次板测冻结

源码 96733f158，保持 DUE 的 85 项 argv，仅替换输出名。构建目录
build-host-relay-pairs-node1-20261228 和 build-host-relay-pairs-node2-20261228
各自包含 driver-command.json、清单、ELF、map、签名及 FWPKG。下列均相对
artifacts/ws63-audio/。签名应用和补 FF 至 [0x230000,0x3e6000) 的整区 SHA256 如下。

|映射|签名字节／尾部|签名 SHA256|整区 SHA256|
|---|---|---|---|
|G305 node1|1792512／1536|f5bf056c8e20e887d70e41b66b0b4e1e257208dc3854cc6e839311045644dd9d|5eea2a1f0e3836d62d709663d59f8912b887e68cf294eb384cd1a512ccf7d9c3|
|T301 node2|1792640／1408|06aa4b0da3355d2f2d1e5426da54c2349497e61b930fce0e84e72ec3de098a69|262cf83ab0ad917d475fc769f10fe4e2a2f2775249997ce92f8d87840f3be739|

* relay-pairs-sdk-20261228/ 的 check.json、stack.json、stack1 和 stack2，13 项清单
  994f33f5ef8d09a16156fdf48d310e06a3357235a10eb00bfc198609561d97de。
  `bash artifacts/ws63-audio/relay-pairs-sdk-review-20261228/replay.sh` 离线复核。
  与 DUE 各 35 项源变化，245 个归档成员内容均一致。两端静态栈各 60 条可比、
  24 条未闭合，.su 各 102/2 份。SRAM 输入 184804 B，可写 177820 B，均无变化。
  保留 initial-stack.json 的待审结果。单片准备要求 fragments=1，实际提交函数
  栈 112 B、长度 1570 B。双片特化 1516→1526 B，未推定等价或实测栈上界。
* relay-pairs-operator-review-20261228/ 清单
  e7dee34cf888cef229f414fb72fbef40a3853fdefb73c816d85ec9f60bcfe79e。
  核对 150 个实际观察器、历史退出和烧录边界。预检在 Session 前被拦截，
  无复位，双端各核对 328 项。relay-pairs-window-20261228/build/plan.json
  SHA256 658d47f1ace3efbd7d3e5b752b11296b07ab93ab55dffaa1b0cbe69acf7c52a9。
* 冻结一次 G305／T301 的 4 MHz 受保护周期 BODY，320 B／10 ms，两段各名义
  300 帧，60 s 只作观察。正常 STOP、复用和最终清退，保留跳格、发送过期、
  接收偏差、内容、消费、补零与额度原判据。无 RF，不访问方格和 309。
  只在 DUE 旧签名、整区、重复末页、历史、静止和恢复包均核实后写入上述应用区。
  身份或资源不符即停止，零重试。单轮不支持单因素归因，不证明 AUTO 或长期性能。

#### PAIRS 板前停止，未烧录、未启动

冻结 941773b3f。实际 G305 设备 7-1.4、串口 7-1.1，T301 为 7-1.3、
7-1.2。原守卫在 G 的 before-quiet 核验后以 changed retired fields 退出。
未在 T 请求停核。G 抽查镜像一致，已恢复运行，静止项合格，但与 DUE 退出时
的 60 项有 9 项变化。worker_serial、allocated、deleted、freed 均从 1 到 0，
source_owner_lease、endpoint_source_lease 从 2 到 0，source_account_owner、
parent、generation 从 1、1、2 到 0。与 DUE 原配对前 admit 和 ready 各 60 个值及
布局相同，不能借此声称本次已经观测到一次完整启动。保留失败，零重跑。
relay-pairs-window-20261228/ 的 build/prepare.log、board/before-quiet/23121305/，
清单 6fae8d6d718e9b0a1e44ff8bdd9d5bebc85bcf4e7605241565636172ddbac3f2。

独立 AP1 只读复核记录位于 relay-pairs-post-guard-ap1-20261228/，
清单 b991798edbb8fffb9528ea0381cbb136c4e4a5467e7a3e2ba5a5212d6dc8ec46。
保留每端命令、完整数据和 read.json。两端运行中，分区、原 DUE 应用
1794048 B 和重复读末页均相同。0x400000a0 前后实读 G 0x1a、T 0x18，
上轮结束两端皆 0x18。reboot_porting.c:93 将新增 0x02 定义为 SYS_SOFT_RST_HIS。
未调用会清位的 getter。没有归因复位时间、来源或次数，不假设发现已停止。

已封存的窗口不再启动。下一阶段需独立取得新启动、两端发现退场、资源和
原镜像证据后另建基线。源时长、回调和消费在此轮均未测，不把预检失败写成
无线丢帧。无方格、309 及 E310 操作。

#### 2026-12-28 · 独立的 UART 线规程检查

relay-pairs-passive-review-20261228/ 的只读入口和 48 项离线检查已复核。
仅在四个节点空闲且映射与 AP1 相符时尝试打开。305 输入输出实读均为
230400，保留的 mode 为 [4,0,268639411,0,230400,230400]。DUE 应用
UART0 为 115200。格式检查在读取字节前退出，未改端口、未发命令、未请求调试，
未打开 301。after.json 中四节点空闲。零字节源于未采集，不能判定无线静止或
程序异常，主机的串口设置也不能解释复位。配置不符的窗口不重试。
relay-pairs-post-guard-uart-20261228/ 清单
3fffe74e9260cd46b974f89da6f05c8abfb722778a8a4c588076ad2400d2d833。

#### 2026-12-28 · 固定对端失败后的发现所有权

在 PAIRS 新写入前就终止的原窗口仍为 FAIL，没有新 PCM 数据。本节只处理
旧 DUE 发现路径。证据均在 artifacts/ws63-audio/。relay-due-owner-ap1-20261228/
首读缺少调试器占用期间的证明。后续 relay-due-discovery-ap1-20261228/
（清单 a9a8834f81ad045df7adb5cf0e50d6145dec0fb46e07df54f3009ccbe5c47005）
保留运行中 AP1、前中后占用及原始记录。301 三点 stage=98，扫描活动位 0。
305 在首点 stage=99、未附着、无父连接和下线通知、watch=1，扫描活动位 1，
stop=0，按约定停读。未复位，未写内存。缓存侧快照不构成完整静止证明。

relay-due-failed-scan-review-20261228/ 对照了原 DUE 的 ELF 和控制流。
未建立过连接时等不到正常 DISCONNECTED。原厂停扫接口最多处理扫描，
不会退休应用的 SSAP watch。旧 305 未解除隔离，不将空闲连接槽计成清退。

本次修改限默认固定地址、加密、首次配对、4 MHz relay ready 优先的单次夹具。
audio_control.c 只在确认发现已启动、从未接到连接事件且仍持有同代 watch
时接管发现超时退场。G 等停扫成功，T 等待停播、移除两次成功，广播终结
不能代替回执。原 Host 复核状态和借用后才清退未绑定的 watch。每一步沿用
2 s 响应保护。外来、迟到或冲突事件阻止本分支报告成功。阶段 99 和原失败
不变。DISCOVERY_CLEANUP 的 phase 4/6 只表示接口调用，11 表示阻塞。
确认回收须同时见到同代 PREBIND_RETIRED、PARTIAL_CONTROL_RETIRED
（conn=65535、acquired=0）和 phase=12 status=0 watch=0。

复现用 cmake -S src/application/ws63/ws63_audio -B /tmp/ws63-fixed -DCMAKE_BUILD_TYPE=Debug，
cmake --build /tmp/ws63-fixed -j4 后运行 ctest --test-dir /tmp/ws63-fixed --output-on-failure。
relay-idle-cleanup-host-20261228/ 清单
6b07e177572222d7036a60e6c0ca17e77654b33e4f0cd9891c50d4e3f8aa5232。
GCC 1892/1892，Clang ASan/UBSan 新增两例通过，未执行 LSan。
六组排除配置的主机目标文件逐字节相同。SDK 签名尺寸、栈、真实回执及
4 MHz 无线性能仍需独立验证。没有改变时隙、缓存、credit 或性能门槛。

### 2026-12-28  G305/T301 孤板退出候选的独立核对

主机改动 6201f4445，SDK 归档基准 bcf8671ef，构建入口及组件逐字节一致。
`artifacts/ws63-audio/relay-idle-sdk-20261228/` 的 29 项清单哈希
88f13fddacb52329358aff26a17ba709dc1f0fcb9faaaa746930310ffcea016f。
同级 build-host-relay-idle-node1-20261228 的应用为 1793536 B，
SHA256 a5a0ce6c9c13181de4a19e26955d107b80561bd31302cb4245d59ccad22c1c96。
node2 为 1793728 B，SHA256 ad0a6df5ed6af4456169dcfcaf6932ecdd390b2a07f824178f7bf247fb6a7975。
在 [0x230000,0x3e6000) 期望补 FF 512 和 320 B。仅核实 SDK 格式与摘要，
未证明板端签名认证。完整工具树差异和旧入口拒绝见 legacy.json 和
check.json。60 条可计算路径及 24 条未决路径不变，运行峰值未测。

`tools/ws63_audio/relay_idle/README.md` 有复查命令。10 项离线用例、
两端各 17 个反例及清单核对通过。preview 输出 SHA256
fff16f3e9bef8037070583b1c7858d430d5fb7780fbbcca6e57e430607419f19。
原 PAIRS 在写前拒绝保持原状。新工具只审核候选记录，未签发设备许可。
G305 的旧扫描、watch 和两端本代静止态仍要独立核对，本次无 4 MHz
上板、吞吐或时延结论。

G305 发现状态核对采用原 DUE ELF 的 0xa12cfc 表项，+12 指向
sle_at_stop_scan。静态存在不足以证明 UART 正在接收或已经执行，
普通 OK 也不足以确认停扫。历史 26 的样本显示 watch 仍被持有。
`artifacts/ws63-audio/relay-due-at-plan-20261228/RESULT.md` 记录字段
与入口。清理两项文件末尾的空行后重算 plan-used.json，仅工具和计划
摘要变化，配置未变。与现有归档交叉复核及 8 项离线测试通过。
只读计划摘要 171ee43358a60128f8d605b8c3c1b62532956eee0d163086fea339f8f9b3720a。
执行结果、普通停扫和原应用 watch 归还仍需分别核对。

### 2026-12-28 G305 发现停扫的串口静默检查

a97df6bfc 的 AP1 前样重放通过，report.json 摘要
b66a4fe30093d2c89fb352559f33fa66344e06e407d3a930349980ffa1349801。
记录为 stage 99、watch 1、active 1、stop 0，UART0 空闲。
45dcab5d6 的原计划 40edbbe… 仅打开 7-1.1 的 ttyUSB0，115200 8N1 读回。
一秒静默检查首读 64 B，此后无字节，未满足写入前置条件。无 attempt.json，
写入次数 0。恢复原 230400，释放锁和端口。没有执行 AT、复位或烧录。
不能仅凭突发长度就认定是旧 FIFO 或当前程序输出。
原始目录 relay-due-g305-stopscan-20261228 的 SHA256SUMS 为
ea0c3ac397e13259d00694f18187977ec54737ccd25e4ac5dd2874857fb03636。

独立连续观察先重放这次明确的写前中止。要求所有接入身份不变，
连续八秒零数据，不忽略首字节，不排空。仅允许原定的一条 AT，
写前永久保留尝试记录。任何出错不重发。50 项主机测试通过，实际结果另记。

fc7d42835 的延长观察仍在写前中止，命令写入合计为 0。前 64 B 与短观察
逐字节相同，约 3.76 秒后另获完整 77 B 的 APP|[SYS INFO]，at_recv 0。
relay-due-g305-stopscan-qualified-20261228 的清单
b29161ff9bbf37c7ef30e3b7f1776e0da5c7e86abdd1aada30ed0e801354ca3e。
旧 DUE node1 的 app_main 在 0x2890bc 延时 1000 tick，
0x2890e2 读取 at_uart_get_rcv_cnt，0x2890f6 输出。对照
src/application/ws63/ws63_liteos_application/main.c 第 234、278–285 行，
每 10 秒会打印一次状态。应用周期输出与命令下交分开识别。
后续只按实读到的完整状态确认工作周期。强制两次旧检查均零写入并留存
现有前缀，不丢弃未知字节。两次状态任一不符或未保持独占即中止。
53 项主机验证通过，未凭 SYS INFO 判定已停扫。

8626eb5db 的只读心跳记录为两个完整的 77 B 行，间隔约 10 s，
at_recv 为零，已用分别为 65,692、65,708 B，空闲为 107,816、107,800 B，
总量同为 173,508 B。严格比较瞬时已用值导致原工具未匹配，calls=0。
relay-due-g305-sysinfo-20261228 的清单为
e02ddaac263a5ecea267b28d082bc29bc4148134b66b0e8dbd1aa87d2e56b6d6。
现按应用的两个动态十进制字段及固定总量核对。其它字段、心跳间隔和静默条件不变；
所有旧原件都要证明零写入。原始两条心跳重放一致，54 项主机测试通过。

### 2026-12-28　DUE 停扫与时基复核

b305a60fc 对 23121305 写入一次 15 B 停扫命令，19 B 回显与 OK。
在 `artifacts/ws63-audio/` 中重放 `relay-due-g305-command-20261228`
及 `relay-due-g305-discovery-after-20261228`。清单 SHA-256 分别为
`5e422c1a4d409bd5e162d0965ad8c04fdca5dcad19acd140f3c4c23e46c492c8` 和
`aebe2d48d94013ae2c33c5143e2e4a5a3471a8c74d7fd083eda6dc3f0d06dec2`。
后样 active 1→0、stop 0→1、received 0→15、stop_entry=1。
G 的 stage=99、watch=1 未退，保留 needs_review。原 discovery verify-after
的 32768 Hz 时钟检查失败，退出码 3，不重发命令或更改原判据。

该区间 129484002 tick 与约 4032 至 4035 s 主机包络相符的频率约为
32090 至 32113 Hz。两次较早的 G305 启动记录分别为 32099、32103 Hz，
T301 为 31749、31748 Hz。两个 G 值同时落入两段旧观测的范围，32768 均不在。
DUE 签名应用中 app_main 经 systick_clock_set 再报告 boot clock，
G 0x2890b2/0x2890b8，T 0x289132/0x289138。旧启动值只用于尺度复核。

追加独立的只读隔离审计。固定 G 一个故障点、T 最多三点，比较上次所有者投影，
检查 181 个字段及各自 boot_hz、clock_count 和 ready。每点 179 次读取合计
1005 B，区别延迟到达、任务归属、仍持有的资源与未清的历史位。任一不一致时
保留失败，不重复读取。主机运行 65 项测试及两份原 ELF 离线复核，
命令见 tools/ws63_audio/relay_idle/README.md。只读样本不授予烧写或复位许可。

### 2026-12-28　DUE 两端各一次只读采样

13f003364 的两个探针都在 running 进入和退出。未暂停、复位、烧录、重发停扫命令或新开媒体。
`artifacts/ws63-audio/relay-due-isolation-23121305-20261228/` 清单
`43935dba5f388cc657b1268be7efd71e74a4d7c46048e667e8f97d4a6bff5a38`，
`relay-due-isolation-23121301-20261228/` 清单
`c2b557dcb2d5cdccee5ed04d8fee35bbdef61c0b3fddc7f3ea48916d48519e86`。
两端实际字段都与固定 32768 Hz 不相容。G 启动 32100 Hz，区间差
28419324 tick。T 启动 31749 Hz，低字 4064731097→73300421，模差 303536620。
两组均落在各自校准值的主机观测范围，不作跨板时延或绝对连续性证明。

- G 保留 stage 99、watch 1，停扫回调状态 1，未见连接、媒体和发送预留。
  OWNER_STOP 在公开投影判错之前结束观察，工作 pending 非零，verify 返回 2。
- T 首点 stage 98、watch 0、down 1。pending、callback_active、槽 0 installed 三项非零，
  触发 ISO_PUBLIC_MISMATCH，后两点未采，不伪造完整报告。
  槽 0 used 和 crypto_owned 均零。实际 DUE 的销毁函数清 used 和 env，
  installed 在重建时清零，单独的 installed 不等于正在使用。
- 两端的常驻工作线程在终态仍能投递 Host 轮询。execute 在回调前置 active，
  返回后才清 active 与 pending。不同读取非原子，尚不能排除工作没有完成。
  不以单点判断冻结，亦不能据此确认完全静止或准许新实验。

`relay-due-calibrated-review-20261228/pair-replay.json` 独立复算两个首点，
各检查 12 个函数。历史 ELF、签名区及历史整区回读的对应字节相同，
G 3010 条指令／9280 B，T 3037 条／9370 B。清单摘要
`9482d2489e91ee04bd3a5c79b6889c3f371257490a60ba85639985aa80aee984`。
下一判断需要同一 Host 发布的执行或取消进展，G 异常退出与正常清退分开。

### 2026-12-28　旧 DUE 的 Host 工作和 watch 分开核对

旧应用入口以各自的实际 ELF 为准。新增只读重放
`python3 -I -B tools/ws63_audio/relay_idle/review_isolation.py --owner-paths`。
核对函数起止、相应签名应用和历史 AP1 整区的相同字节及链接反汇编。
G305 的 19 个函数共 3324 条／10174 B，T301 的 19 个共 3351 条／10264 B。
原先 12 个函数的输出仍逐字节相同。主机 67 项通过。没有新设备操作。
`artifacts/ws63-audio/relay-due-owner-paths-20261228/` 中 paths.json、legacy.json、
all-tests.log 和源码摘要，SHA256SUMS 摘要
`3b09db56a12225e227aab740b894212f1fda036c67c1b362f2d2838f3b8a0a81`。

* T301 的历史同代 UART 依次有 PREBIND 2/2、TM 47/47、连接退休 2/2 和正常断开。
  0x255756 进入本端 0x2a1176，在 0x2a117a 调原厂 TL 和所有权静止检查。
  成功才清 watching、link 和应用 pcm_watch。可确认当时该 watch 正常退休。
  这也符合旧首点的 98、down=1、watch=0，但不能追认中断的三点静止核验。
* G305 的同名函数在 0x2a10f6。当前所留首点为 99、down=0、watch=1。
  在这组条件下 0x2560ae/0x2560b2 跳到 0x25725e 后经 0x25615e 返回。
  没有走 0x257012 到 0x255712 的退休分支。停扫回执不产生已连接对端的断开回调。
  在这份已安装的 DUE 中未找到该状态可用的正常退出入口。后续 IDLE 的启动修复
  无法追溯作用于该引用。保留故障，不能伪造断开、清 RAM 或将故障恢复计为正常释放。
* pending 涵盖生产、排队及回调。原首点无 publication、posted、executed、
  cancelled 或进入和退出计数，不能追认当时工作归还。即使有后续 Host 进展，
  也不能证明 G 的 watch 已退休。两端的旧 FAIL 均保留，原窗口不重开。

### 2026-12-28 G305 旧 DUE 无链路时的预绑定

`artifacts/ws63-audio/relay-due-watch-routing-20261228/` 的 review.json
由 `python3 -IB tools/ws63_audio/relay_idle/review_isolation.py --watch-routing`
离线产生。原 `--owner-paths` 输出和存档逐字节相同。G305 在原 19 个函数以上
增核 6 个、740 条指令、2,092 B。原 DUE ELF、签名应用与历史 AP1 读回相符。
原首点的 cached_stage=99、connected=0、down=0、pcm_watch=1，
slot 0 的 watching、watch_generation 和 task 仍有对应关系，link 为空。
0x2a1234、0x2a1bd0 到 watched_ingress，0x2a0a16 查 watched_peer，
若后续 TL、LCID、对端、任务相符且未关闭，0x2a0a3c–50 仍可登记 link。
这一可达分支不能证明本轮发生新流量。不同所有者的顺序读取也不提供全局静止点。

现行同源适配器的主机测试 `test_native_ssap.c:prebind_lifetime`
验证无 TL 时 quiescent 为 OK，重复登记当前代次幂等，异代返回 STALE。
只有原任务成功 retire 后，才能申请新代次，旧代水位仍会拒绝重复使用。
GCC Debug 默认池和 1440 池的原生 SSAP 三项各 3/3，Python 回放 14/14。
未烧录或复位 301/305。旧 G305 的 stage 99 未获得上述正常注销，仍不复用。

### 2026-12-28　DUE 双端工作进展补充读数准入

只取原启动同一端固定字段，沿用原始 179 个读操作并在内侧和外侧增加已核对的
工作计数、队列头非空掩码、启动见证。G 每点共 215 项，T 每点 211 项，间隔 317 ms。
不追踪节点地址。原 G 99/未 down/仍 watching、T 98/已 down 的证据独立保留。
只比较连续读点的 publication、posted、executed、cancelled、Host 进出和 pending。
采样非原子，区间有进展不能充当全部静止，也不能用软件对账证明射频、缓存或旧额度。
实际可部署、可重启、可发送均不由该工具批准。

计划位于 `artifacts/ws63-audio/relay-due-worker-host-20261228/`，G305
30d90de1…，T301 16f21aaa…，与独立草案字节一致。`tests.log` 12 项离线通过，
覆盖原时钟、回绕和中断反例。实测需待现有方格与 309 设备占用结束，独立复核现场。

### 301／305 FT2 4 MHz 交付与信道图的独立复核

`tools/ws63_audio/relay_radio/` 复用原始 UART、边界、内容核验和时钟读数。
`artifacts/ws63-audio/relay-radio-evidence-20261228/` 的 review.json 为六个方向，
links.json 为 DUE 与 SERVICE 各两份 ELF 核验。两份重放结果逐字节一致，
11 项离线测试包含多描述符、缺项、跨代和方向冲突。未新发射。旧三轮保持失败。

| 档案与来源方向 | 实际源跨度 µs（分两窗） | 生成 | 已编程 | 原生递交机会 | 正式正确且消费 | 补零 | 8001 / 8008 / 其他 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 12-06 G301→T305 | 2989991 / 2989860 |600|573|569|273+296|31|5 / 1 / 0|
| 12-06 T305→G301 | 3019993 / 3030043 |607|539|533|210+281|106|5 / 4 / 0|
| 12-06 G305→T301 | 2989850 / 2989895 |600|565|562|270+291|39|0 / 2 / 1|
| 12-06 T301→G305 | 3010391 / 3010460 |604|567|562|248+270|78|2 / 3 / 0|
| DUE G305→T301 | 2989989 / 2989976 |599|535|535|249+275|75|0 / 0 / 0|
| DUE T301→G305 | 3010039 / 3020333 |600|401|401|193+205|195|0 / 0 / 0|

原始状态与掩码 0xbb3f 的签名分开，其他一笔为 0xa000。回调重复和公开重复拒绝
均 0。DUE 两端各 643 个正常事件，G 发端过期 64，T 发端过期 197、取消 2。
编程归还的状态均为 UNCONFIRMED。正向 Host 准入迟 11，反向原生 blocked、
服务已停、Host 派发迟各 1。消费返回距本地完整帧时间超过 60 ms 的有
524 和 396 次，不可据此相减两端时钟。每端仅 16 条 RX_PHASE，其余 627 条
没有逐事件定位。错误签名为零不能排除丢帧。质量统计须分别识别未供给、
已编程、已授权机会、实发证据、原生拒收、正式交付和按时消费。

原厂 46 项 LLCP 描述符和 65 项 ACB 动作表均有 0x13（17 B）及 0x14（5 B），
检查的四份镜像未见 0x10/11/12 或 0x0209。SERVICE 原厂 ACB 更新方在 PHY=4
时有 0x35c92c 投影和 0x3718e4 补偿。按 T/XS 10002 V2.2.0 表 45，
4 MHz RF 编号 3、7 至 75，步长 4，排除 23，共 18 个。比较 SED 前需去掉
RF 0、22、78 做压紧转换。DUE 两端留存的有效图在事件 0、55、155、255、
355、455、555 与该集合交集分别 7、7、5、5、6、6、3。末项低于 ACB
初始最少 5 的计算输入。不能只在一侧裁图，也不表示实测只用了 3 个频点。
未见逐事件选频证据，不将频表指针、BLE 接收字段或缺样用作 GLE 质量输入。

### 2026-12-28　301/305 故障启动隔离与维护前像

DUE 的 G305 仍留有旧预绑定，不能再进入该代次，也不改旧静止判据。
本阶段只审阅新 IDLE 前像取证。以 AP1 保留公开状态，检查分区及应用
[0x230000,0x3e6000) 两次读回与原应用一致后才能制备本地恢复件。
新增现场读数仅限发现管理对象的计数及两个列表端点。G 必须仍为
停扫、无活动调度、旧预绑定在、无已连接对象。T 必须仍为已断开，
且无发现和调度活动。不能从任一离散切片推出连续 RF 静默或旧资源归还。

`artifacts/ws63-audio/relay-idle-maintenance-host-20261228/` 的
`host-pins.json` 对应独立模板与已有两板证据。首轮 tests.log 一项失败，
测试将已安装的模块误当临时路径，缺目录退出。已改为只校验模拟临时路径，
不从测试进入实际采集。host.log 的两端历史重放、Tcl 模拟及负例共 78/78。
涉及 `relay_idle` 的 test_quarantine、test_maintenance、test_maintenance_site、
test_solo、test_due_watch、test_stopscan。未改变构建、固件或执行设备维护。

### 2026-12-28　IDLE 单次双端窗口条件冻结

旧 DUE 故障启动不复用。若现场、恢复和两次独立退出均可核实，仅对 IDLE
的 23121305 G／23121301 T 启用一次新配对，版本 bcf8671ef 对应构建。
先逐板检查旧状态和启动史，再验证签名实装、隔离发现超时退出及独立静止。
按 `tools/ws63_audio/relay_idle/README.md` 分步执行，不对失败自动追加。
固定 4 MHz、双向加密周期 320 B／10 ms、两次 START 各名义 300 帧、
原接收时轴和准入条件，完整采集 60 秒，保留原 PAIRS 交付和资源判据。
无新 RF 采集。独立退场证据必须覆盖发现、预绑定、原生组、资源和真实终态。

离线 `campaign.plan()` 摘要为
`9dce03ef28a64ae5043fe7ae8d6dbef06a85525a1e3fc9a4503eb887c3682acb`。
原 151 个观察入口和当前 158 个的差异见同前缀维护资料
`observer.diff`，SHA-256 `ee1f7486477728137ea3d357061a0dbaa33d837aea70eed8e27b4a78a5fdfdad`。
主入口和重置顺序保持。主机新测试 9/9 见 `paired-host.log`。
启停、硬件和长测结果待独立记录。

### 2026-12-29　双 WS63 现场重新核对

按 `68c08353a` 切换主线，不碰已移走的方格板。固定旧 PAIRS/DUE 失败。
`artifacts/ws63-audio/relay-idle-window-20261228/` 的 AP1 读取全部完成，
`relay-idle-maintenance-host-20261228/preimages.out` 有四项结束记录。
每次读取覆盖 [0x230000,0x3e6000) 的 1794048 B、最后 4096 B、分区及前后历史。
两次循环内同板逐字节相同，程序头尾均为 running。原窗口超过一小时，
未写入、无单板或双板新试验。两个历史整区 SHA-256 如下。

| 板号 | 旧应用整区 SHA-256 |
|---|---|
| 23121305 | `fa3f92f749286078440a0b4c84a350f0a36f21dbc4aa56b8d53698929f51f257` |
| 23121301 | `e44cb35d28001bfe83042db6684ad431b051605d5e4c2814a0d83dd56524b10d` |

新版现场操作沿用 bcf8671ef 两份已签名候选，未更改无线参数或旧固件。
`tools/ws63_audio/relay_idle/README.md` 给出逐步调用。新程序重放两次
旧读数并禁止旧窗口后续动作与新窗口并存，首次新 AP1 记录重新开始计时。
新窗口 `relay-idle-window-20261229` 每板独立读取一次，均须与已核验双读、
历史和分区相符才可生成恢复件。独占、断链和停扫检查仍需实读；不能由历史
不变推断期间无任何复位，也不处理成旧预绑定安全退休。

离线验收见 `relay-idle-renew-20261229/`。主机 `cycle-tests.log` 58/58，
包括过期批准、漏一端、跨过时限、遗漏终态及错误维护角色。
`inventory.json` 为新窗口开始前六处占用的主机采样。`candidates.json`
和 `freeze.jsonl` 中的维护摘要为
`3ea046051d912ab7e9d506e54d575d8a3badd83afa5b1cc162f9c1df3ff6ba74`，
双板候选和观察工具摘要为
`2cebb2bab119cad9099873a4d6ea163fafc8a8e5f76395980d9fb33f0a9a34d4`。
只读前像、烧录回读、实板互测和媒体判据区分记录。

### 2026-12-29　IDLE 双板实测及供给对照基线

窗口完成，质量 FAIL。保持 4 MHz FT2、Polar、双向加密、周期 BODY、320 B/10 ms。
未做 RF 采样。源为 bcf8671ef 的两份 IDLE 固件，维护入口 15b843b86，
回执路径更正 4d775d1d7。两板 AP1 新读数均与 28 日已完成的两次读数逐字节相同。
恢复包已核，单次写入区间 [0x230000,0x3e6000)，实装 1794048 B 全比对。

|板号|新整区 SHA-256|签名应用 SHA-256|
|---|---|---|
|G305|da9d7ef5de52be4ce9a2eb2b681878d399c93985f95dcbc1c93d1c46b254f662|a5a0ce6c9c13181de4a19e26955d107b80561bd31302cb4245d59ccad22c1c96|
|T301|632e3bc9713942cf8b80cc3157015ae3168bce36381a42ec8631e89e6d822d50|ad0a6df5ed6af4456169dcfcaf6932ecdd390b2a07f824178f7bf247fb6a7975|

G 第一次离线汇总查错了旧目录，见 relay-idle-renew-20261229/g-install.err。
新证据绑定后重放本次回执，未重复写入。两端单独启动故意无对端，超时后
预绑定均退出。分别读取资源后才执行一次 T→G 复位。无额外重试。

|发送方与 START|实际首末生成跨度 µs|产生|尝试|过期|原生 TX 接受|对端正式有效／消费|补零|
|---|---:|---:|---:|---:|---:|---:|---:|
|G305 1|2990192|300|300|69|230|211 / 211|86|
|G305 2|2990148|300|300|22|278|253 / 253|46|
|T301 1|3019901|300|299|156|143|139 / 139|153|
|T301 2|3029918|298|297|168|128|127 / 127|169|

60 秒是观察窗。逐段原生数取 CYCLE_TX_REJECT.accepted，装载和退休分别
只核整轮 TX_LEDGER 合计 508/271。G/T 端各 1 笔非过期拒绝，T 另取消 2。
安全退休均为 UNCONFIRMED，末态各 free=2，queued/inflight/done=0。
相对 DUE 的 64/599 与 197/598，本轮 G 过期 91/600，T 324/596。
两板 credit 及队满拒绝均为 0。源网格跳过 G 0、T 9。原读者的 G→T 首包
匹配未过，表内按同一控制窗口分代计数，不声明首包唯一关联。G/T 的
PHY_OBSERVE 各 1278 次均无不匹配，
TX_PHY 实际应用 508/271，after=11。RX_NATIVE 收端 T/G 的错误 3/0、入队
505/270。不能从总数为某一帧贴空口错误标签。两代正式消费无重复或内容差错，
未校准端到端时延。完成两次 START、正常终态和资源独立检查，原读者
periodic_chain_observed 和 periodic_restart_lifecycle_observed 仍为 false，
不能作为完整启停或按期交付通过。P1 先做 Host 预约，原判据保留。

证据在 artifacts/ws63-audio/。原板端 UART、完整读回、快照和冻结读者分别保留。
使用 4d775d1d7 的工具以及本轮文件复核。复算命令不调用设备。

```sh
for x in relay-idle-window-20261229 control-relay-idle-g305-20261229-r1 relay-idle-renew-20261229; do
  (cd "artifacts/ws63-audio/$x" && sha256sum --quiet -c SHA256SUMS) || exit 1
done
PYTHONPATH=tools/ws63_audio/relay_idle python3 -B -c 'import json,campaign,receipt_window;print(json.dumps(receipt_window.bind(campaign).review(),sort_keys=True))' | cmp - artifacts/ws63-audio/relay-idle-renew-20261229/pair-review.json
```

清单自身的 SHA-256 按上述顺序为
`4b6cf34ca4db164cf400bb098cef0a9d89f686333e45507a8f0026de87b99e2f`、
`d8f4ceeea813c978b7bd9862acba46fae0fdc86558e260f42722db19d193f18b`、
`e82fb1a31d0a8aac8de0e029ae1297bfbdaca873cae07ccd8dc5a2094e04668a`。

### 2026-12-29 P1 第一项改动，提前预约可撤销的准备

执行顺序沿用 execution-plan.txt。IDLE 实测 T301 的发送受理比 DUE 少 130 次，正式交付少 132 次。T 生成结束至 Host 处理至少 1 ms 的计数从 98 增为 225。先在既有 relay 所有者和原生发布入口之间争取准备时间，不从个别 IRQ 样本推定全部失约原因。

* 在 IDLE 的两份 driver-command.json 上各改构建目录名并追加 `--pcm-tx-reserve`。构建参数存 `relay-reserve-sdk-20261229/commands.json`，新测试记录存 `relay-reserve-host-20261229/`。不改变 v2 及早期控制组。v3 仅供这组配对编译，不能与 v2 混用。
* `ws63_service_timing_origin` 沿用当前原生组、收集映射、无线时钟投影和 RX 目标。先要求 v2 完整准备预算可行，再用相同截止点、3 ms 工作预算、0.5 ms 交接预算及 125 µs 量化求最早可准备时刻。上一 RX 投影上界后先留一个交接预算给既有任务。若两个判定任一失败即不预约。原协议交付后 2 ms 本地时限保持。没有改变无线 instant、相位、收集截止、生成绝对周期或接收缓存。
* 在提前唤醒后的保护区，producer 即使有 credit 也只能准备原有单个暂存帧。Host 在任务上下文复核流、预约、剩余槽时间、信用、紧急 RX、播放和控制状态，仍须通过原生窗口、鉴权和资源复核。保留迟唤醒的原有路径。首版没有按单次迟到平移业务网格，尚未闭合连续相位反馈。
* 完成处理只在已有 take 和归属校验后统计。按本地 START 隔离 `QUEUE_SLACK`，记录此次原生目标收集上界减 QUEUED 后读钟值（同机 µs）的最小、最大和区间次数。分界为 250、500、1000、2000 µs，左闭右开，末档无上限。缺时刻、采样越界、超过两代分别报告，统计缺失不补零。冷输出保留超时和原始拒绝。该指标只计已受理且收回的票，另查首次越限、TXPD 装载、退休、正式接收与消费，不能推导 ACK 或跨机时延。
* 首次 Python 校验中旧工具测试把版本 3 当作未知，保留 phase-tests.log。现在显式验证 v2/v3 不可互换、2 ms 未变及未知版本拒绝。硬件质量仍按原判据。

#### 预约 v3 双板实测冻结

固件提交 `fb6678ec5`。Clang Debug 开启 ASan/UBSan，2104/2104 含本次 17 项，Python 131/131。两份 SDK 返回 0，配对观察器 158 个模块，离线角色互换均通过。与同角色 IDLE 对比，控制配置只有固件标识及 source_slack_version 变化。完整身份和离线预期见 `artifacts/ws63-audio/relay-reserve-20261229/pins-g{305,301}.json`。两份应用为 1794368 和 1794560 B，分别按 439 页核对 [0x230000,0x3e7000)，只写应用，按物理板号保存旧整区和恢复件。旧 438 页证据不够覆盖多出的一页。

先 23121305 G / 23121301 T，再 23121301 G / 23121305 T，每种一次，各 60 s 观察，正常两次 START，每段名义 300 帧、3 s，实测源时长用生成时刻。固定 IDLE 的 FT2、Polar、4 MHz、安全、收发时隙、收集与交付截止、接收缓存、credit、STOP 及所有正式验收器。不采 IQ、不操作 309 或方格。每次处理前审查上轮完整退出和新前像，准入异常、写入或回读不一致、设备被占用、超时、未清退均停在该步，零自动重试。质量失败保留并只在完整退出后继续固定对照。分别保存 relay-reserve-g{305,301}-20261229 和 control-relay-reserve-g{305,301}-20261229-r1。比较实际尝试过期、产帧和缺网格、装载退休、入队余量、逐向正式交付、消费、补零、取消及接收损失。不能用跳过更多网格或牺牲 RX 改善 TX 比例。G301 作为换向观测，缺同序号 IDLE 对照时不声称同板增益。

首轮维护记录更正。旧观察器核对 305 已安装应用时使用前次归档的写入根，`maintenance._write` 因 unsafe destination 拒绝生成本轮 quiet.json。原 `relay-reserve-g305-20261229/` 封存，清单摘要 `d9a162496ab59a36fad1279462eea172b01e661a2a25fad6a459f0900c948e31`。当次仅查询静止，CPU 确认恢复，资源与退出快照一致，未重置、写入、采集双端或执行 AP1 整区操作。修正后旧应用的身份和角色仍来自上轮，写入根严格限本轮。维护目录移至 `relay-reserve-g305-application-20261229/`，对应 install-plan 和 install-profile。签名应用、PCM 窗口、顺序、次数和判据未变。

#### 2026-12-29　RESERVE G305／T301 实测，未通过

一次，固件源码 `fb6678ec5`，维护入口 `5d7662e79`。按本节冻结条件全程运行。G/T 单端启动时分别按预期进入无对端超时并清退。配对复位前两个 439 页读回均逐字节匹配。两个角色都实读 FT2、4 MHz，PHY_OBSERVE 各 1284 次未见差异，TX_PHY after=11。未作 RF 抓取。按发送方向列实际生成首末时距，单位 µs。

| 方向与 START | 生成 / 跳格 | 跨度 | 尝试 / 过期 | 原生受理 | 对端正式有效 / 消费 | 补零 |
|---|---:|---:|---:|---:|---:|---:|
| G305→T301 一 | 299 / 1 | 2990014 | 299 / 40 | 259 | 236 / 236 | 61 |
| G305→T301 二 | 300 / 0 | 2989994 | 300 / 28 | 272 | 259 / 259 | 41 |
| T301→G305 一 | 302 / 0 | 3009853 | 302 / 45 | 257 | 208 / 208 | 88 |
| T301→G305 二 | 305 / 0 | 3039920 | 305 / 24 | 281 | 235 / 235 | 64 |

* 两次正常 START 及清退有记录。原配对读者 periodic_restart_lifecycle_observed 为真，periodic_chain_observed、pass 仍为假。两端无正式内容错误、重复或乱序。T 的停止由对端到达触发，未把 302 和 305 裁到 300。以实际生成作分母，正式有效交付为 495/599 和 443/607。APP_RX_DEVIATION 另有 84 和 53 次达到本地 2 ms 门槛。跨端时延没有校准，不作为按期验收。
* 发送过期率 G 从 IDLE 的 15.17% 降至 11.35%，T 从 54.36% 降至 11.37%。对比 DUE，G 的 11.35% 仍高于 10.68%。合计 137/1206，首次越限在收件 24、读钟 18、选择 21、发布阶段 74。前两项及选择取各代 CYCLE_TX_REJECT，发布明细取 CYCLE_TX_CUTOFF 第二次累计读点。未见信用或队满拒绝。G 多跳一格，仍须消除。调度相位为 250 µs，原生 QUEUED 余量五档计数 G 75/23/49/279/105，T 102/54/7/312/63，最小 3/2 µs。装载、归还及收回分向均为 531、538，结果均 UNCONFIRMED。各方末态原生 free=2、公开 credits=2、无队列或借用残留，CPU 已恢复。
* G→T offered=531，无底层计数缺口。Host 准入迟到 16，派发过期 20，余 495。T→G offered=538，blocked 5、已停 3、准入迟到 72、派发前装配取消 1、派发过期 14，余 443。各方向正式回调后取消、播放过期均为 0。总量相符不能逐帧确认收发身份，也不能由此排除空口问题。相对 IDLE 两向有效消费各增 31、177，但 G 接收准入迟到由 2 增至 72。
* G 首个迟派发样本组 21 已于本地目标前 618 µs 进入 held。定时器在目标后 36 µs 触发，post 212 从阶段 3 到 4 跨越目标，直到 +2366 µs 判定过期。先验证同一 Host 的到期工作顺序，保留真实父连接、安全和原 2 ms 复核。这是阶段墙钟观测，尚未定位全部等待来源。

证据均相对于 `artifacts/ws63-audio/`。维护目录 `relay-reserve-g305-application-20261229` 和 UART 目录 `control-relay-reserve-g305-20261229-r1` 的 SHA256SUMS 摘要分别为
`fc7ce0feb2f85e22d586cf53f5608c2c4ae87e0986423c8eee41b2f79fe73cad`、
`deea9827f148662fee2a90df3bfe6ab9e3015cad710d6320ef35521b183f2c83`。
应用、FWPKG、前像和逐字节实装身份见 `relay-reserve-20261229/install-plan-g305.json` 及维护目录 board/new/各序号/verify.json。严格计数复算 `f2bd7329a` 在 G 复位前有 77 B 完整 SYS INFO 行，拒绝非零偏移；首代 G 周期层另有一笔装配取消，也不满足零取消前提。原拒绝保存于 `relay-reserve-20261229/delivery-g305.err`。启动日志中与 DUE、IDLE 同样的 Flash Init Fail 仍保留。维护流程原始复算使用完整记录的复位边界，按代读取正式字段。以下命令只读。

```sh
a=artifacts/ws63-audio/relay-reserve-20261229
PYTHONPATH=tools/ws63_audio/relay_idle python3 -B -c 'import json,handoff,sys;print(json.dumps(handoff.review(json.load(open(sys.argv[1]))),indent=1),end="")' "$a/install-profile-g305.json" | cmp - "$a/review-g305.json"
```

### 2026-12-29 RESERVE 角色互换，父链中断

G301/T305 使用相同 `fb6678ec5` 候选互换，两板 [0x230000,0x3e7000) 各 1798144 B 经回读逐字节一致。按原定 T 后 G 各复位一次。观察窗 60.096681 s，实发源时长 0 s，0 次尝试，过期率没有分母。原判 FAIL，未重跑。
G 第 4 阶段连接发起返回到断开相隔本地 10000040 µs，未获连接句柄。T 第 5 阶段 id=0，连接后 71296 µs 收到 reason 28，ACB_TIMEOUT_ENV 保存 timeout70=500、interval84=80。两端的时钟未相减，不能据此认定 RF 原因。
两端唯一 PARTIAL_CONTROL_RETIRED 均为 acquired=0、pcm_attached=0。普通读者拒绝 failure/exception in reset window。仅补采退出资源，未再次执行 campaign。两端原生资源静止，worker_pending=retired_used=retired_dropped=0，source_owner_started=false，已恢复 CPU。无 PCM credit 借用证据，非正常 STOP/RELEASE。

* 证据目录为 `artifacts/ws63-audio/` 下 `relay-reserve-g301-20261229` 和 `control-relay-reserve-g301-20261229-r1`。SHA256SUMS 的 SHA256 分别为 `2442e8d0bb8622dbb827c1c0e6eca3fb3f188c8aa89981ce72d1ad48f11b4887`、`dc05f42adf33681428ff27fbc73d2bee3d4cb6cc35c6c6953178ab6b427aec8e`。
* 同上命令将 g305 改为 g301 可回放故障。原维护入口要求媒体目录未创建，第一次退场核查在加锁前拒绝，回执 `relay-reserve-20261229/retire-prehost-no-entry.txt`。退场专用入口要求媒体进程已结束、完整 FAIL 和控制清退，同时使用原排他锁。读回及归档见同目录 review-g301.json、retire-prehost-g301.json。G305 的补充计数在 counts-g305.json，1 次取消归到回调前。

### WINDOW 实板前冻结，2026-12-29

主机修改 `1e0f64071` 和 `fcda56d7f` 共同生效。以下为 Host 联合候选，不能拆作单项因果。RESERVE 的 G305/T301 首次越限中 95/137 在选择或之后；另有已完整的帧因 Host 派发迟到丢弃。按此选择两处修改。

* `core/audio_iob_collect.c` 以本次有效无线组投影复用零扩展率下的同一差值轴，并校验两个相邻开点的距离和时间表示。非零速差、不满足边界或复用相邻点时保留原检查和错误顺序。没有缓存上次事件或放宽发布窗。
* `ws63_service_channel_poll_rx_after_llcp` 只在保留发送和 LLCP 后检查的组合下，原生头不匹配、周期槽已持有且目标到达时交由同一 Host 的受保护入口复核，早于后续准备好的发送认领。不改变 r1 和 2 ms 截止。原 after_llcp 直接取队入口仍不直接调应用，新间接到期路径可以在任务中交付。退休后读 RESERVED_RX。原 QUEUE_SLACK 仍是原生 QUEUED，不是 TXPD 或空口时刻。
* 2116 项主机测试、33 项无线对账测试通过。实验输出 `relay-window-host-20261229/`。前版 G301 早期失败后，独立运行态快照见 `relay-reserve-20261229/{control-read,prehost-es}/`。G 的扫描和发起描述符仍分配，T 的 discovery_count=1、adv 掩码 1、事件表掩码 256。两端 stage=99，scan_active、connected、pcm_watch、channel_owned、SSAP 绑定、LM 连接及 9 个排程表在各自读点均空。没有强清对象。没有连续静默或广播 remove 成功证据。原始失败不作新的实板分母。
* 候选先 G305/T301，再 G301/T305，各一轮，零重试。沿用 RESERVE 全部 SDK 参数，包括 16 kHz S16LE 单声道 320 B/10 ms、原加密及 MIC、PHY FT2、Polar、4 MHz、逐包 MCS、原重传、时隙、缓存 60 ms、r1、2 ms 和两份原生额度。保持原正式服务和启停，每轮两个名义 300 网格的绝对 3 s 段，60 s 只作观察。以原始正式回调、逐帧、消费、补零、取消、各阶段过期和退出快照为准。任何资源非静止、身份或回读不符立即停止，先隔离故障，不重试或清标志。父连接未成的轮次无媒体样本。正常清退而质量不达标仍保留失败，完成另一映射。无新 RF、跨端时延校准、互通或长测结论。

构建基准 `fcda56d7fcd07abacc3bcaf70b274662e5250c64`。用 `artifacts/ws63-audio/relay-window-sdk-20261229/commands.json` 的两个 argv 在新输出名下依次运行，均 rc=0。维护只触及两板 [0x230000,0x3e7000) 应用区，按本板当前全区回读做独立恢复包。每个新镜像补齐擦除尾部的逐字节期望如下。

| 角色 | 签名应用 SHA256 | 全区 SHA256 |
|---|---|---|
| G / node1 | `8c29eb8488a2651e8b4949c04697151b6ff6991cd5c490dede56866a03fa2d09` | `4244a2b3c4bfbfedb80a32d6796375742d00133b8deb2f59c170385488bd36a2` |
| T / node2 | `f30682a34f556ec5a3772ac092c1e20e6c6d0cc789ed2de83451823b1b390f83` | `4d7e0b46ebd925b03f6afa80faf4e32d2a84330411fae654dc6d575081cc1572` |

### 2026-12-29 WINDOW 第一组及 FIFO 整改依据

按 d78bbe600 冻结，源码 fcda56d7f。G305/T301 各原像先匹配 RESERVE，签名与
补齐尾部的应用区回读相符。证据根在 `artifacts/ws63-audio/`，下同。先在
`relay-window-g305-20261229/` 和 `control-relay-window-g305-20261229-r1/`
各执行 `sha256sum -c SHA256SUMS`，两清单 SHA256 为
`e784aaa44250c196797639a96171e2498149238d607b28290735092f30dd20a4`、
`c60abc39ac3c162304ea460292ad08c4548d7c208a25ed888476db2d6d6fac6a`。
`relay-window-20261229/{install-plan,prepare,G,T,pair,review}-g305.json`
记录已执行动作，完整命令沿用上节。以两份 UART 的 CYCLE_SOURCE、CYCLE_TX_REJECT、
SOURCE_OWNER_CYCLE 和 CYCLE_RX 按代计，CYCLE_PERIODIC 取父代累计差。

| 本板/段 | 实际首末生成跨度 µs | 生成/跳格 | 本端 TX 入队/过期/其他 | 接收准入迟到/尝试 | 已持有派发迟/派发 | 正式/消费/补零 |
|---|---:|---:|---:|---:|---:|---:|
| G305 1 | 2990045 | 299/1 | 249/49/1 | 29/187 | 7/158 | 151/151/143 |
| G305 2 | 2990292 | 300/0 | 267/33/0 | 32/223 | 1/191 | 190/190/108 |
| T301 1 | 3009981 | 291/11 | 190/101/0 | 16/248 | 2/231 | 229/229/71 |
| T301 2 | 3049959 | 285/21 | 227/58/0 | 27/267 | 0/239 | 239/239/61 |

**质量 FAIL**。对比 RESERVE，发送过期合计由 137/1206 增至 241/1175。
T301→G305 为 341/576，反向 468/599。按实际生成算，跳格单列，两向均未达标。
前者原生提供 417，5 blocked、2 stopped、410 准入，后者提供 515，较发送
原生受理少 1，保留 UNKNOWN。T 原生错误 1 不能按相等数量配对。T 周期
持有后少 2（逐段各 1），不计作派发过期。两端内容错误及重复计数 0，正式
回调后取消和过期均 0。消费本地时刻不证明端到端时延。两代 QUEUE_SLACK
最低 G 4/20、T 26/66 µs。已退休未确认 G 516、T 417。两次 START、STOP、
RELEASE 后双端 credit=2，工作及退休队列静止，CPU 已恢复。见 board/final.json、
board/exit/pair-resources.json 和 board/exit 各序号的 snapshot.json。
G 第一代另有 1 STALE。22 笔 publish 拒绝只有 21 笔归入复制前/后及发布超时，
不能从边际计数直接认定另 1 笔就是 STALE。保留 delivery-g305.err 与
counts-g305.err 原拒绝 `unresolved rejection population`。严判未过。

**RESERVE 直接证据**。`control-relay-reserve-g305-20261229-r1/23121305.uart.bin`
父 1、流 1、RX epoch 1、组 24 的 R1_RX_CHAIN/Wake 和 WAKE_SAMPLE。
入队完成 3477143，条件目标 3479200，取队 3481171。4028 µs 中 3474 在
post 215 退出前，其后到预约 90、到 216 进入 235、到取队 229 µs（用
R1_FAILURE_HOST 口径）。同组 TX 已于 3475468 装载，3477487 归还。
seq18 数字消费进入 3479508，已在目标之后。仅在消费后补查救不回此帧。
路由 ACTIVE 与 post 变化有证据，但保留的阶段 5 属于 216。旧 192 轮墙钟
分桶不能重建 215 入队时在执行哪个函数。72 次准入迟到只留 1 条链。

**WINDOW 直接证据**。G305 的 20、27、34 和 T301 的 66、71 均为 ACTIVE
跨轮。入队到取队分别为 2129、1894、2252、2382、2342 µs。上一 Host
退出相对条件目标仍分别有 476、821、456、847、818 µs。未留样的位置不可外推。
`audio_periodic_next_delivery` 只看 active 槽，`source_claim_fence` 不直接包含
原生 FIFO。READY_PROJECT 以完整拷贝后时间 after 与 latest_us 比较，
preproject_us 在进入投影前，observed_us 已在投影后，三者不能替代。
新增 LLCP 后 held 检查推进 G 18、T 19，均未在该检查处过期。总计 G 准入
72/530→61/410，派发 14/457→8/349，T 准入 16/531→43/515，派发
20/515→2/470。不能把派发变化或原生供给下降记为准入改善。

**实施选择**。在真实 channel owner 返回且公共处理尚未进入的空隙，按当前
父、成员、RX epoch 的队首评估一次有界取队，沿用原先 STOP/安全/时间/资源
检查及独立派发。后续按可用预算协调 RX、发送和绝对播放。借鉴 PH01/RS02
把预约、实际入队、选中和退休拆开（见 hi3372-interop.md，peer_local_audio.c
与 sdu/pcm_sdu.c）。原厂成员边沿和 Host 适配分列，不套用 PSN、时钟或私有布局。

### 2026-12-29 WINDOW 换向完成，先做无线预约下的提前供给

**实板**。沿用 fcda56d7f 和 d78bbe600。两端签名应用的整区读回在
`artifacts/ws63-audio/relay-window-g301-20261229/board/new/{23121301,23121305}/`
的 verify.json，长度 1798144 B。审核清单 SHA-256 为
`29e3a9e9d3dc2cd2de040ba64360d75fc201e0a30d1dd3ca7fbc718eac682014`。
原始双 UART 和 control-result 在 `control-relay-window-g301-20261229-r1/`，
清单 `f24c2f8e54146fcd2e4ef02ec4fe4ef49e4f095e5b261b730b517127f85954a2`。
本次两段都已进媒体，不能抹去 RESERVE 的反向连接失败。控制工具退出 1。
两个应用在各自 STOP 后再次 START，最终 RELEASE。总计 963 次原生退休
均 UNCONFIRMED，退出快照 quiet 且 CPU resumed，两端 worker_pending、
frozen_credits、retired_used/dropped 均 0。冻结端点报告不可用，未拿空快照
代替 UART 的正式交付及信用对账。无 RF、同包时延或长期结论。

|方向|源首末跨度 µs|生成/跳过|TX 过期|准入迟/尝试|迟派发/派发|正式有效且消费|补零|
|---|---|---|---|---|---|---|---|
|G301→T305|2989936、2990535|600/0|119|34/481|9/445|216+220|84+79|
|T305→G301|3009969、3029959|599/7|117|68/474|13/406|162+231|133+68|

G→T 另有 2 次投影拒绝，T→G 原生提供后 blocked 6、stopped 2。
G305 那轮的 G→T 差额也有 2 次时钟拒绝。均不计入空口丢包。
本次 829 帧中有 68 次正式回调时已达到或超过条件目标后 2 ms，
不从有效内容回调再次扣除，也不冒充按期。保留旧 FAIL。
301 串口在第一块板复位前已经有单行 77 B SYS INFO，两板各一对 PCM、
CTRL BOOT。严格读者分别拒绝单一启动偏移及首次复位前非零记录。
补充重放单列，未裁剪原始 UART 或改放行条件。从仓库根在本版执行
`python3 -IB artifacts/ws63-audio/relay-window-20261229/supplement/301/counts.py`
及同级 `305/read.py`。对照两份存档输出均逐字一致，汇总根清单为
`82233557a15f6799b3edaa182296ae2f4c79b8de0a21975ca75ec1d27675470b`。

**预约依据**。T301 的两份原始 UART（RESERVE / WINDOW，均 G305）
中 CYCLE_TX_REJECT 的 entry、clock、选择剩余、发布分别为 9/10/10/40
和 49/30/34/46。新增 84 次选组过期有 60 次先于选择计算。SOURCE_DUE_SCOPE
deferred 9→70，CYCLE_AUTH_CLAIM deferred 22→146。8 条 SOURCE_SKIP_ID
首次原因均含 RX 位。按唯一入口数复算，尾部领取为 SOURCE_PRIORITY.checks
减 PREPARED_TX_ORDER.checks、SOURCE_AFTER_LLCP.runs 及两段 auth taken，
T301 为 253→343。只有正常完整回调路径才作此推导，不证明早先必能接管。

票 303/305 的 selected 到 cutoff 只剩 349/408 µs，同票 IRQ47 均跨越截止。
311 的 receipt.after 到 observed 为 2016 µs，317 的 observed 到 selected
为 997 µs。均为墙钟。424 的首参考到当前粗时钟相差 10720 ticks，按
125 µs 得 1340000 µs，TCXO 括号差 1343864..1343902 µs。差值在读取
输入中已经存在。按原投影重算组 462 为 [11026689,11026839]，收集截至
11025689，实际 receipt.after 为 11027870。源时间对应 ordinal 134，
名义预约组 463 与实际选择 462 不同，不能拿 ticket 差重定向或移动截止。

**静态与选择**。签名 bmic 79ff4ed4… 的 controller-mapped.asm
在 0x4e7ce、0x4e564 分别调用首次定锚和目标映射，START 0x3cd5a
先检查等待项，再于 0x3cd68 选队，END 0x3d98a 再查。PH01 与 RS02
的首段正常空长相对 P0 从 178 降至 0，正式交付分别为 221、212、56。
信道图不同，未作单因素因果结论。WS63 先在原 Host 与同一 scratch 上将
准备、预约服务时限与真实领取分开，再做前述 FIFO 快取，保留旧标准和原始失败。

### TURN，首次提前领取对照 C

保留 WINDOW 的标准协商、FT2、Polar、4 MHz、正常安全、时隙、收集、r1、
派发、播放、池和原验收器。源一直使用同一绝对网格和 relay scratch。
仅在已有 TX_RESERVE 构建下，成功选择 START 参考时保存父、流、首次 PDU、
准备时刻、开闭边界及周期。既有 single-wire 限定每组一个新 PDU、每周期
一组、一次冲刷周期。因此本次期望 PDU 为首 PDU 加实际源序号，跳过的
源网格也占序号。序号使用 prepared_index，不用本地 ticket，不改安全计数。

现有通道工作和 PUBLIC 返回各检查一个边界，priority_ran 限同一 Host
最多一次真实优先领取。仅尝试已准备完成且仍在本格的 scratch。以最初
投影的最晚收集时间减去 3000 µs 源任务策略、250 µs 时钟余量和 500 µs
交接余量决定何时值得在当前轮服务。这是条件调度提示，3000 µs 是历史
源到 Host 退出策略，未证为到 QUEUED 的上界。保留 auth、连接、控制、
原生 FIFO、held、sink、credit 和最终时钟复核，额外机会不执行 credit
回调。可用性检查拒绝时仍按原路径。实际领取绑定后不改投其他 PDU。
TX_TURN 是全父代次已绑定数和结果，different 是失败子集，matched 只到
原生受理。原时钟路径和首过期判据继续使用真实 receipt 至收集闭点。
不声称每个既有发送路径都已有逐票预约或闭环漂移控制。

`relay-turn-host-20261229/` 下 ctest-1.log 保留首个夹具失败。再次调用
owner_context 后唯一结果已从 source_attempt 移交 relay，分别断言两端
状态。ctest-3.log 26 项通过，full-test.log 2120 项 Clang ASan/UBSan，
relay-1.log 33 项 Python 测试通过。命令与原 WINDOW 相同。硬件待验。

### TURN 实板前冻结，2026-12-29

源码 `928d2c879a2477ad0777efd71358471ee72b0295`。复用 WINDOW 同一
SDK 参数，见 `artifacts/ws63-audio/relay-turn-sdk-20261229/commands.json`。
两个 SDK 构建、签名包内容检查和两种角色离线预检已完成。SDK 目录清单
SHA-256 为 `f937f040e52ba1bc03d74b3d3f09d3a3250dadb4a32781ed6bd2c850d3b1fb57`。
保留直接调用审计的未解项。按 `turn_stack.py` 对实际共享尾跳、两个
逻辑站点及 SP 逐项复核，新增分支中选取的最大路径为 976 B，既有
授权复制从 976 到 992 B。全表已解析的选定路径最高 2960 B。新增
可写 SRAM 输入 88 B。增量 .su 文件不全，以上不证明含中断的运行峰值。

|角色|签名应用 SHA-256|完整应用区 SHA-256|
|---|---|---|
|G / node1|`33fdc0890ab4b1d99d35be27f5915bbe467036e1b9350de35098cbf051f1b2ec`|`3a9ed379622ea5f107e7eba1b6f5624cae152e966eb7ce439800d35866c06ff8`|
|T / node2|`de22254773175dd0ce926b1aa748d4ed5934ebfe8f0a487288d4fb106959d41d`|`b681a71f7beffe35ffbf537ca7d51b5883e3ad86228be1b4f0ff8936d9265440`|

固定 G305/T301 后 G301/T305，各一轮，零重试。每轮正常 START、
STOP、保留通道再 START、STOP 与 RELEASE。两段各名义 300 个
10 ms 网格，60 s 为观察窗口。使用既有 320 B 加密 PCM、FT2、
Polar、4 MHz、MCS、导频、时隙、BN、反馈、冲刷期限、鉴权、MIC、
60 ms 缓存、r1、2 ms、本地两份原生额度及原验收器。比较原生
受理前分阶段过期、源跳过、RX 准入及派发、有效回调、消费和退休，
分别给出两向实测分母，不按短测推断长测。TX_TURN 按父连接对账，
不拆猜两段命中。无新 RF 或独立时钟校准。D 的 FIFO 快取与期限比较
不进入本轮。

只操作两板 `[0x230000,0x3e7000)`。每轮核对前一轮已封退场与原区读回，
保留原图供恢复，按 G、T 顺序写入、单板退场和逐字节读回；配对时 T
先复位。身份、回读、所有权或退场异常立即停止，未静止时不覆盖或
强清资源。安全退场后保留候选和恢复图，质量失败保留原判并按序换向。
首轮计划摘要 `39dff343a47471330cb2d4b30eadc48007ba6e08936b217622fabde73a8971ee`。
换向计划使用同一 SDK 清单和前一轮实际封存结果。

### TURN 双向结果，2026-12-29，原 FAIL 保留

按 f1fde3deb 执行，固件源码 928d2c879。两种映射各一次，两次 START 均有
完整源段。305 G 在前，换向计划摘要
`bb9b2fc6452262e851ab85d616ffc2a689c3ec748761bea40b189b3a2972b32d`。
两轮四次安装的 1798144 B 整区逐字节一致，签名和回读摘要见上表。
以下均为两段合计。源跨度按本机逐段末次生成完成减首次生成完成，单位 µs。
“过期拆分”依次为接管时、读钟中、选择计算、发布。源格跳过另列。

|发送→接收|源跨度|生成/跳格|过期拆分|原生受理|接收准入迟/尝试|派发迟/次数|正式有效/消费|补零|
|---|---|---|---|---|---|---|---|---|
|G305→T301|2989928,2990019|598/2|25+12+19+23|519|18/519|2/501|499/499|100|
|T301→G305|3009981,3009981|599/5|19+29+30+37|483|145/475|9/329|320/320|265|
|G301→T305|2990546,2989957|599/1|18+16+13+20|531|18/531|36/513|477/476|122|
|T305→G301|2999974,3045945|597/9|28+15+38+51|465|105/458|9/353|344/344|248|

T301 首段另有一次 BUSY。单看拒绝边际，选择过期范围 52..53。
两段 CYCLE_TX_CUTOFF.before_copy 累计 18、37，after_copy 与 publication
均零，原生过期占满全部 37 次发布拒绝，独立推得选择过期合计 78。
G301 第二段另一次 CLOCK_SAMPLE。没有 credit、队列满拒绝。各板
submitted/programmed/returned/collected 均等于对应原生受理，空闲 2，
queued/inflight/done 均零。全部原生结果仍为 UNCONFIRMED。T→G 原生至
准入计数差 8、7 保持未逐包归因。各端 END.bad、duplicate 为零。
G305→T301、T301→G305、G301→T305、T305→G301 的有效回调跨本地截止
分别 65、33、72、44，不能把有效回调或消费全算按时。四端按上表顺序
QUEUE_SLACK 的 [0,250),[250,500),[500,1000),[1000,2000),[2000,∞)
分箱依次 [65,9,58,315,72]、[36,32,1,359,55]、[53,22,36,303,117]、
[38,38,9,333,47]。只覆盖成功发布，G301 ticket303 发布余量 0 µs。

两种映射分别从 WINDOW 的 241/1175、236/1199 降到 194/1197、
199/1196 过期。不过双向有效从 809/1175、829/1199 变为 819/1197、
821/1196。T301→G305 的正式交付从 341/576 降到 320/599。G305 准入
迟到率由 61/410 变为 145/475，分段 69/224、76/251。换向 G301 从
68/474 变为 105/458，分段 51/224、54/234。两个 G 均退化，样本
不能证明由某一次提前发送所致。T305 第二段 255 已交付、254 消费、
1 播放过期。旧 pcm_restart_evidence.py 的 retirement 等式未计 expire_after，
原 normal_control、restart_lifecycle_observed 失败原样保留。G305 第二段
175 入组、174 派发，另 1 项 STOP 取消。组 626 原目标 9489191、截止
9491191，STOP 受理夹在 [9490318,9490322]。该项未入应用，原
body_direction_ledger 严格检查拒绝，未转为派发迟到或空口丢包。
两个窗口均有 STOP、重启、最终 RELEASE 和两端独立静止快照。未做 RF
或跨端校时，没有取得整体生命周期或交付验收。

两板保存的 G305 E17/19/20、T301 E49/67/69/71、G301 E18/31/33 和
T305 E35 共 11 份链路中的取队均跨 Host 轮次。下列 G 行是本机
时间差，入队取 enqueue_after，目标取有条件投影。未覆盖的 G 端
142 和 102 次不能外推。IRQ 时间已在相应墙钟内。

|事件|入队距目标|到旧轮退出|两轮间隙|入新轮至取队|取队至决定|迟到|
|---|---:|---:|---:|---:|---:|---:|
|G305 17|1894|1396|359|177|449|487|
|G305 19|2034|2194|370|561|467|1558|
|G305 20|2049|3423|276|200|473|2323|
|G301 18|1750|1168|342|186|459|405|
|G301 31|2041|1872|467|200|750|1248|
|G301 33|1908|1707|408|177|774|1158|

G305/T301/G301/T305 的 TX_TURN considered 分别 413/332/370/353。
PUBLIC 前均 0，后 230/107/218/148，其中受理 188/83/182/119，
过期 42/24/36/29，different 与 pending 均零。G 的 linked.asm
0x25651a、0x25651c、0x256538 确认 edge 1 在 PUBLIC 前。四端
SOURCE_IRQ_STAGE 9 分别 142/154/110/172，定时器触发不能替代准备完成。
G305 第二段窗口约 5107 µs，余量大于 3750 时不尝试。尚不能把零命中
归因于此门槛。D1 复用原守卫，按首次短路记两处检查，增加有界同轮 FIFO
准入和通知阶段记录。D2 据实测比较 TX、未来 RX、已持有交付与播放期限。

证据根在 artifacts/ws63-audio。relay-turn-20261229 下的
install-{plan,profile}-g*.json、review-g*.json、delivery-g*.{json,err}、
counts-g*.json、turn-g*.json 对应 relay-turn-g{305,301}-20261229 与
control-relay-turn-g{305,301}-20261229-r1。两组封条按维护、控制顺序为
`4acf7f96c2fa3ad69a0514a0db2476762632af4d83f5871326c66b10d56a2a4f`、
`8b67b82aec59c61026a50467fb0b4be3853523234286ea939068364265adfabb` 和
`e0b0b24300c31f7423d9b6699fdfabd7767d8ffcb92070c40042d056d73a516e`、
`9dfe898e3c69f8a195ac7b57e6031373dd70ee4c60ecc413c6442bb4cf22dd4f`。
复算见 tools/ws63_audio/relay_radio/README.md。换向时 turn_counts
因旧生命周期失败不生成分段样本，上表采用原 UART、pair_delivery、
pair_counts 和退场快照单列。逐包相关、端到端时延和长测仍未完成。

### DUPLEX D1 同轮准入，2026-12-29，实装前冻结

主线继续。代码 `b629b24c7e3b2dadbf6ff5256b049173698afa63`，交接保护
`0245f70c6`。场内仅 23121305（7-1.4、ttyUSB0）、23121301（7-1.3、
ttyUSB1）。保留 TURN 两个条件窗口，增加三处同任务快速检查。在 Channel
工作返回到 PUBLIC 之间、PUBLIC 返回后第二次 TURN 之前及本轮唯一的
source/flush 后重新查同一代次的真实原生队头。每处最多一条，仍由原
poll_rx_entry 核验父链、停机、待生效更新、所有权与接收状态。紧迫的
已有交付和播放保留原路径，两个新增后置检查不派发应用。播放临界区
只在原 BN1 预约、起点和基准仍一致时使用组序推算提示，实际准入仍按
完整 SDU 重新投影。没有改 3750 µs 提示或将推算当成收到的帧。

每段单独归档 RX_CHECKPOINT 0/1/2、RX_FIFO_WAIT 与两行 TURN_EDGE。
检查次数和发送票是不同分母。首项短路可能掩盖后面的其他不满足项。
FIFO 时长覆盖所有实际周期提交尝试，包括迟拒，未覆盖拆头前的错误；
active 只确定通知时有活跃 Host 且可关联同一或紧邻的 post/token。
R1_RX_NOTICE 的阶段年龄为原入队通知处的局部记录，采样前缀不能归责
所有失败。复核严格生命周期、逐帧正式交付、资源及独立分项，溢出、
记录缺失、跨段或身份不符都不能当验证通过。D2 的未来 RX 提醒及
期限选择未混入 D1。

保持同一 FT2、Polar、4 MHz、双方 MCS、导频、时隙、BN、反馈、冲刷、
鉴权、加密与 MIC、两份额度、PCM 池、60 ms、r1 和本地 2 ms。先
G305/T301，再 G301/T305，各一轮零重试，每轮两段 START 各名义
300 个 320 B/10 ms 网格，中间正常 STOP 并复用通道，结束 STOP、
RELEASE。实报生成跨度、漏格、发送拒绝、超时、受理、装载及退休、
FIFO 和周期交付、实际消费、补零与取消，不以 60 s 观察窗替代运行时长。
两向正式有效率为主，分段揭示代价，不以降采样掩盖损失。未经校准的
两端时钟不相减，纯板端观测无独立空口、时延和长测结论。

应用分区 32 为 `[0x230000,0x470000)`。两份候选均仅使用
`[0x230000,0x3e8000)` 的 440 个扇区。首次增加一页
`[0x3e7000,0x3e8000)`。先按序号与前一轮封存退场、实际分区表、载入
历史和回读核对，再独立读新增页，与同板整区及首次 4 MiB 备份逐字节
核对。任一不同或原像恢复包不齐禁止写入。维护顺序 G 再 T，单板退场、
全写区与签名应用含 FF 补齐逐字节回读。配对 T 先复位。身份、写入、
回读、清退及资源异常停在当前状态，不强退、不重试。可证两端静止后
即使质量失败也保留原判并按顺序执行下一组。换向复核上一组完整实际
回读与封存，不复用过期维护令牌。

|角色|长度 B|签名 SHA-256|完整写区 SHA-256|
|---|---:|---|---|
|G / node1|1800640|48b2d131edee1b7042a04aa5711132c5517ef95b20d949515a0cc635a3d988dd|b6c0d7d9b0b5898d8368c1ea3f58f9e31d20f68ed7a59ca1b5c49c16e58e8a75|
|T / node2|1800832|987ba7b3d872af317b9acc40f0a27ece7a7b42a1dfe9a50bf1ced319ecde6a42|4ae71394e8b1b356eee6f5aeea0a44675748f671041c63f3bd09883d62a6ccf2|

证据根 `artifacts/ws63-audio/`。两 SDK 均已通过，命令、签名清单、
ELF 与栈核查在 `relay-duplex-sdk-20261229/`，清单 SHA-256
`65146a4b9b8ab62d7fff5065dcb48cbcddc4252ebc7a53a5fa07299903ecb822`。
重现时按 commands.json 顺序使用新的输出目录。相对 TURN 两端
ws63_audio_control_poll 入口 384→400 B，既有路径选段最大 2976 B，
音频可写 SRAM 输入段每板增加 528 B，含静态计数。前两者不是峰值。
主机 2137 项和 relay_radio 47 项通过，详见实施状态。
`relay-duplex-20261229/install-plan-g305.json` 首次计划规范摘要
`592934c076dc99d84e7d7303f1787e221a7b75dd106d96b18e661eb1d3d8e8de`。此处只冻结，实装与交付另报。

### DUPLEX D1 两轮结果，2026-12-29，均 FAIL

代码 b629b24c7，冻结 d88f5ce68。每种映射一次，两段 START，未重试。FLASH
与业务分开。四次真实写区均为 `[0x230000,0x3e8000)` 1,802,240 B，
对比本板当次签名镜像及 FF 尾部完全相等。首轮两板新增 4 KiB 在相应
`board/old/<序号>/tail.bin`，SHA-256 均为
`f47a8ec3e9aff2318d896942282ad4fe37d6391c82914f54a5da8a37de1300c6`。
增量与全区读取的末页、同板原备份一致，恢复包先于写入，换向前像与
前轮本板实装逐字节相等。换向计划规范摘要
`63eecb8aab99b44d4e84be50e3074b7192995edb8e76965877ed0158e0035389`。
保留 0x3e8000 以上区域。按每份签名大小单独定界，未将整个分区设为默认擦除范围。

下表从发送端看。跨度为本机本段首末次实测源时刻之差（µs）。生成以外的
跳格另列，接收分母从完整周期提交尝试起算。排队、派发均在接收端。
第二段重新起算。消费不含补零。

|发送→接收|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播放过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305→T301|1|2990000|300/0|56/3|241|45/241|3/196|193/192|1/106|
|同上|2|2989656|300/0|70/0|230|23/230|14/206|192/191|1/106|
|T301→G305|1|2999971|273/28|120/0|153|27/149|8/122|114/114|0/179|
|同上|2|3050006|291/15|64/0|227|0/223|12/223|211/211|0/88|
|G301→T305|1|2989995|300/0|62/0|238|26/238|0/212|212/211|1/84|
|同上|2|2990109|300/0|79/0|221|13/221|2/207|205/205|0/95|
|T305→G301|1|3000035|290/11|83/0|207|26/204|5/178|173/173|0/120|
|同上|2|2989987|298/2|88/0|210|0/206|5/206|201/201|0/94|

G305 首段另拒 2 次 TX 读钟和 1 次忙。两 T 第二段各一次 RX 时钟拒绝。
四端 RX_NATIVE.errors=0。T301→G305 与 T305→G301 在原生装载到准入
间少 8/7 次，按父链寿命分别有 RX_CUSTODY.blocked 6/4，RX_SERVICE.stopped
2/3。仅分层总量可闭合，逐帧原因仍 UNKNOWN，不能记为无线丢失。两 G→T
无此差额。CYCLE bad、duplicate、STOP 前后取消及周期槽撤销都为 0。
可见回调的内容检查不替代整流摘要，未留完整序列时不推断逐帧乱序为零。
T301 的 2 帧和 T305 的 1 帧交付后播放游标过期，旧 retirement 等式未覆盖
该项。原生命周期、内容摘要、期限和原始 FAIL 全保留。T301、G305、
T305、G301 的正式回调观察点达到本地门槛分别 53、87、70、112 次，
与派发迟分开。
两段源均已停、通道复用后最终 RELEASE。装载、归还和收走数按表逐端
合计相等，TX 结果全为 UNCONFIRMED，每端 free=2、inflight=0。两轮 exit
四个独立快照 quiet、CPU resumed，worker_pending、frozen_credits、
retired_used、retired_dropped 均为零。

|本板|TX 过期/生成|PUBLIC 前检查/未备/播放保护/早/领|PUBLIC 后领/发布/过期|本板 FIFO 同轮/跨一轮|最大等待 µs|≥3000 µs|本地准入迟|
|---|---:|---:|---:|---:|---:|---:|---:|
|G305|126/600|713/375/289/4/0|182/147/35|276/30|2522|0|27/372|
|T301|184/564|627/302/280/3/0|153/96/57|240/80|6602|55|68/471|
|G301|141/600|697/361/284/4/0|167/125/42|321/27|2583|0|26/410|
|T305|171/588|637/349/263/3/2|153/100/53|231/58|5798|30|39/459|

T305 首段在 PUBLIC 前两笔分别发布和过期各一。首个短路受未备、播放
保护影响最大，D1 无法区分已到期播放与临近。四端按表顺序的 TX 发布
余量桶（下界 0、250、500、1000、2000 µs，收走的票）依次为
64/1/20/308/78、47/32/0/244/57、63/3/19/284/90、56/50/0/245/66。
两映射的正式有效分别 710/1164、791/1188，均低于 TURN。G 的准入
迟到率从 30.53%、22.93% 降到 7.26%、6.34%，两个 T 同时退化。发送
过期合计 622/2352，TURN 为 393/2393。T301 的 flush 平均墙钟从
2425 增至 3016 µs，其中也有接收检查与中断，不能作为连续 CPU 阻塞。
单次映射不能给统计保证。

留样中 G305 E77、T301 E118 跨轮，E118 通知晚于同票 flush 返回
439 µs，旧轮退出在通知后 5126 µs。G301 E23 同轮，stage22 处通知
时距目标 2001 µs，取队只余 201 µs，投影后晚 377 µs。还有 7 条已完成
的迟派发样本到 CONTROL 时还剩 528～757 µs。不能将其外推到
所有丢失。160 次准入迟中只留 9 条完整样本，5 条取队已晚，
另 4 条取队余 105～201 µs。拒收以真实组装时刻为准。D2 需在原守卫下及时派发、消费并重估已就绪的任务，缩短
真实不可服务段，不挪动 3750 µs、r1 或 2 ms 线。

证据根同前。板端目录 `relay-duplex-g{305,301}-20261229/`，原始
`control-relay-duplex-g{305,301}-20261229-r1/`。按上述顺序每轮先硬件
再控制目录的 SHA256SUMS 摘要为

```text
ff2b6cc239dfbe03dd467393988603d163684903ad4de804a075345ee428c7fb
e7f86269d98f439a2794c308fe043f6fcd058dde4de4ac6d3b5e4016c6c6538e
0d00ea806a090e5aab5cbcb8585a65de47cadc126f383361b8fe308a92f7d757
c520eeaf9b4e16fa86488822f94bcf39fe9c3c4f717788d212ce06f694e9db44
```

`relay-duplex-20261229/` 的 install-profile、install-plan、review、
delivery、counts、turn 各有 g305/g301 两份。按 relay_radio README
使用 pair_delivery.py、pair_counts.py 和 turn_counts.py，控制目录与
两个 manifest 各取 SHA256SUMS 文件摘要和 manifest.json 摘要。
原 turn 读者因生命周期拒绝，保留输出。FIFO 和两个 edge 分别回看
counts.boards 的 ingress 和原 UART 的 TURN_EDGE，分母和剩余首因
均保留在原始记录。无本轮 RF 或跨端校时证据。

### BALANCE D2a，D1 退场后的主机变更与实装约定

代码 59999ddca。复核两轮 D1 严格失败及 160 个准入迟、49 个派发迟中的
9/7 个定位样本。见 relay-duplex-20261229/{wake,retirement-replay}，
总清单 SHA-256 为 22efc43312f7140bba6258853e73c667e751391e40e650096384329ec6c4e09f。
其中 T305 E16 在本地 START 完成前，上一轮媒体身份也不全，不能套用稳态。
另 7 个派发迟样本在转入 CONTROL 时都已到期。阶段取样只有第一段。

D2a 在 PUBLIC 前已经备好源、接收没有 held 目标、播放确实已到期时，可在
同一任务先消费一次。只允许已完成正式回调且命中当前绝对播放游标的副本。
本次不得提前消费、追赶、补零或排空 STOP 尾帧。按原守卫保留正常 PUBLIC。
回调返回重新核对 STOP、所有者、两种期限、准备槽、credit 及实时提交条件。
PUBLIC 后若 held 已到期且播放没有更紧迫的真实义务，以原通道检查重新
派发。对同刻就绪的接收和播放，以准入预算、时钟余量、严格小于目标的
最后 1 µs 和消费预算比较，保留 3750 µs TX 守卫。新 SINK_SPLIT 仅退休
输出，按代次区分已到期与临近。没有把未来机会当成有效载荷。预约未来
RX 的提前唤醒和压缩真实提交热段在下一步独立验证。

冻结条件与 D1 相同，先 G305/T301，再 G301/T305，各一轮零重试。每轮两次
START 各名义 300 格，中间正常 STOP 保留通道，结束 STOP/RELEASE。
16 kHz 单声道 16 bit，320 B/10 ms，保留原 FT2、4 MHz、MCS、Polar、
导频、时隙、反馈、BN、FT、配对鉴权、加密、MIC、60 ms、r1、2 ms 和
两份额度。取实际生成跨度和跳格，双向正式有效为主，分列 TX 发布余量、
FIFO 等待、两道迟到、游标过期、补零、内容、取消和归还。保留原 FAIL。
60 s 仅为观察窗，无 RF 或跨端时延判定。不因质量失败追加重试。
身份、备份、写入、回读、启动或退场证据异常即停，不带疑似在用的
资源继续下轮。G 先实装，单板核对并退出，再 T，再配对先复位 T。

构建重现 `relay-balance-sdk-20261229/commands.json`，替换新目录名按
顺序执行。SHA256SUMS 摘要
`868bc51de37bfbd676c9d2047d4106d4a2332c611c798f87b86782c51911a5a0`。
两个 ELF 新的 pre-PUBLIC 消费选段入口合计 784 B，FIFO 608 B；
原 63 个有数值的路径未变，最大 2976 B。可写 SRAM 输入段 178636 B。
选段不覆盖全部下层调用，不作峰值保证。实装前的主机消毒构建 2138/2138，
两个角色任务夹具，离线读者 50 项通过，见 relay-balance-host-20261229。
SINK_SPLIT 的测试使用合成记录，须独立核对实机 UART。首轮规范摘要
`5bcb4a34fd55de32155384e275c20a3365ca2d986b371af9086a6e1ff2c534ca`。

|角色|签名字节|签名 SHA-256|补齐到 0x3e9000 后 SHA-256|
|---|---:|---|---|
|G|1802304|fe71fac2f866df071ac89b220b1455914cdd00827cb3fe47fa87646e56ed3906|098d8978af8bb0693bd8ca3de2ff68b3f2b46012eef0a9bb0820ceeeedb9be83|
|T|1802496|518dddeaf43eb20c5c06cc972c9d60f20e6bf3dc660a1b0bc5fc148a621dbdb8|cb6b864efe4c6e464918ef3b780656d7273548f06cbc9f0f6b6877ce93908c0b|

两板本轮只写 `[0x230000,0x3e9000)`，在分区 32 内新增
`[0x3e8000,0x3e9000)`。逐板核实上一版退场、双读、原始整片同址、
恢复包、含补齐整区实读，要求与 D1 一致。309 及其他板不在本轮范围内。

### BALANCE D2a 两轮结果，2026-12-29，均 FAIL

源码 59999ddca，冻结 ff565d58a。先 G305，再 G301，各一次。两板按签名
实际长度向上取整，四次写区 [0x230000,0x3e9000) 各 1,806,336 字节全相等。
新增页逐板两读且与同址原像一致，SHA-256 均为
`f47a8ec3e9aff2318d896942282ad4fe37d6391c82914f54a5da8a37de1300c6`。
写前逐板保留恢复包，换向前再核对同板实装签名及填充，未写其他分区。
换向计划摘要为 `5e13ed3284038223e48f3256f944d376a0c588428871e9dfa31e99ecf4cdb6cc`。

以下按发送端分段。每个跨度为该段本地首末次生成完成差（µs），未把观察窗
计入源时长。准入从真实周期提交起算，派发分母再扣准入拒绝和派发前取消。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2990221|300/0|22/0|278|29/278|2/247|245/245|0/55|
|同上|2|2989954|300/0|62/0|238|19/238|0/219|219/219|0/81|
|T301|1|3009945|286/16|78/0|208|52/204|0/152|152/152|0/144|
|同上|2|3039945|293/12|33/0|260|1/255|0/254|254/254|0/47|
|G301|1|2989673|300/0|31/0|269|35/269|1/234|233/231|2/65|
|同上|2|2990013|300/0|62/0|238|19/238|0/215|215/212|3/82|
|T305|1|3009974|285/17|69/0|216|58/214|1/156|155/155|0/138|
|同上|2|3049949|289/17|73/0|216|1/212|0/211|211/211|0/91|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒另见 first_late。
接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量按上界读取，分界
250、500、1000、2000 µs。FIFO 等待另有 3000 µs 分界。ACTIVE 只列同轮和
相邻轮，未计无活动接收通知。无提示为两次 START 中检查的次数，可能重复查头。
末列为最长 FIFO 等待和最长本地消费时间（µs）。未校准到发送端。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|84/37/16/10|130/148/205/73|44/3/42/281/146|0/1/347/67/43/1|316/61|75/0|3571/65791|
|T301|111/60/23/8|52/170/159/63|32/21/1/345/69|0/0/244/217/13/42|335/71|60/0|6538/68605|
|G301|93/35/30/13|139/172/232/79|43/6/39/303/116|0/0/326/56/42/2|266/64|109/0|3658/64299|
|T305|142/55/29/27|70/168/149/89|55/27/0/277/73|0/0/266/183/8/50|316/54|43/0|6745/68282|

两轮正式 870/1179、814/1174，合计 1684/2353，消费 1679，补零 703。
逐字节错误及重复均 0。125 个应用到达越过截止，不能与 4 次派发前超时
相加，也不认定所有正式回调都按时。TX 过期 430 次，187 次入口、98 次
读钟已经来不及。T 共跳 62 格。对比 TURN 两轮 1640/2393、393 次 TX 过期，
G→T 正式 976 降至 912，T→G 从 664 到 772。双向均改善尚未实现。相对
D1 的 1501/2352 和 622 次 TX 过期有改善，T 跳格仍多。D1 的 TURN_EDGE
显示四端 PUBLIC 前 sink 门共 1116 次，原 TURN 无分项，不能倒填全部原因。
本版 PUBLIC 前 391 次绑定中 187 次发布、204 次过期，需继续提前供给。

接收侧两个 G 第一段 110/418 准入迟，第二段 2/467。ACTIVE 跨轮 120→5，
FIFO 至取队至少 2 ms 的次数 87→1，无提示检查 184→0。首段两轮真实更新
各从 E44/E45 转入新轴，第二次均 E82。即使后来回到相同相位，旧 START
的组起点仍与新轴不同。此时有临近消费的接收提示失效。G305 留存的四次
准入迟在取队时已迟，G301 留存的三次也如此。前者 E44 仍处切换，不能
对 110 次统一归因。T 两端准入迟 64/547 与 38/476。保留原始两段时序。
G305、T301、G301、T305 各 640 个描述符，原生错误分别 2、1、0、0。
来自 T 的 900 个装载中，G 原生入队 890，10 个差额 UNKNOWN，另有 5 个
在 STOP 门被拒。来自 G 的 1023 个全部在 T 入队，6 次读钟拒绝。禁止
按计数反推空口丢失。

T305 两段消费游标跳过 2 和 4 格，正式回调后过期 2 和 3。STOP 尾部均
消费 1，取消和尾过期为 0。CONSUMPTION.expired 是 latency_over_deadline，
此轮为 0。按 audio_core.c sink_poll 的两处分支，过期与游标越过已交付槽
一致。没有逐槽时间证据将其归因给某笔 TX。保留 T305 的 normal_control、
旧 retirement 和正式生命周期拒绝。两次 START 都有实测，不能将读者提前
退出的提示当无样本。两轮按实际复位边界分开核验，STOP 和 RELEASE 后的
安全状态独立记录。实装 516、468、507、432，全部由原生归还并取回，
空闲额度均为 2，在途和待取均为 0。1923 笔 UNCONFIRMED。两轮最终
CPU 均恢复，worker_pending、frozen_credits、retired_used、retired_dropped
均为零。无新增 RF、校准时延或持续运行结论。

证据根 `artifacts/ws63-audio/`。复用本节冻结构建与同目录原有命令，
把名字换成 relay-balance。维护目录 relay-balance-g{305,301}-20261229，
UART 与原判 control-relay-balance-g{305,301}-20261229-r1。独立汇总
relay-balance-20261229 的 SHA256SUMS 摘要
`52f811842c8d895d773b6c538b52527e5becfd8ce0bacdccf4ee1f93e8016878`。
G305 见 counts-g305、turn-g305。G301 见 delivery-g301.err、counts-g301.err
和 turn-g301.json，均保留原拒绝。复位前 77 字节 SYS INFO 与同板
solo.uart.bin 的整行两处逐字节相同，复位偏移 77 和 0，两个 BOOT 各仅
一次。用 ff565d58a 的原始读者从仓库根执行下列独立复算，保留单次启动和
前缀拒绝，原目标判定不变。

```sh
v=artifacts/ws63-audio/relay-balance-20261229
(cd "$v" && sha256sum --quiet -c SHA256SUMS)
python3 -IB "$v/g301-supplement.py" | cmp - "$v/supplement-counts-g301.json"
```


### ADVANCE D2b，2026-12-29，冻结两轮

d8290b22c 和 3360cbf51 的范围为 Host 关键路径与 RX 顺序提示。复用 D2a
选组规则、调度预算、保护条件和同一入口。分两部分核查效果。

* PCM 以每帧字节数先求样本数，反验声道、宽度、完整采样时间积及溢出。
  对当前调用已完整验证但刚过期的收集区间，仅在零速率误差的投影模型下，
  同一条 wire 上可证今次接收上下界皆落入下一组时，平移整个投影。其余
  走原来的逐点复核。每次提交仍重新取时及验证准入。组间比较保留 30 位
  回绕和 39 位计数。空周期槽不再逐槽扫描，单个非零槽仍走通用搜索。
* 原 START 的接收提示在更新后失效。仅当提交过的完整准入 SDU 提供了
  可信本地投影、父和流代次、原生与 FIFO 代次、事件及 SED 匹配时，允许
  使用已生效新轴上相邻组的提示。检查队头相邻、时钟年龄、更新静止、
  方向约束和原有播放保护。只影响真实队头与即将到期消费的先后，已到期
  消费不让位。无队头不运行，丢组不可外推，不能修改 TX 轴、r1、截止或
  产生额外回调。下一次真实准入重新取时。没有把提示写成定时器的到期债务。
  首次切换、尚无可信前项及时间漂移仍须区分。
* RX_FIFO_PHASE 复用已有 ISR 标记，跨轮按同一通知与取队 post 和 token
  判断，只在任务上下文累计，按真实 START 分开，退休后输出。统计阶段
  表示入队时最后标记，无法将整个等待归为该阶段的独占 CPU 时间。缺行、
  饱和及保存样本矛盾不出观测通过判定。

先 G305/T301，后 G301/T305，各一次，零重试。正常鉴权加密 MIC、FT2
Polar 4 MHz、MCS、导频、时隙、BN、反馈、FT、两份额度均同 BALANCE。
双向 320 B/10 ms，两段各名义 300 个源格，原正常 STOP、再 START 和
终止 RELEASE。60 ms 缓存、r1 和 2 ms 保持。观察 60 s 只用于取证。
比较两方向生成、跳格、过期首界、排队余量、实际错误、跨轮、准入、
派发、回调、消费、过期、补零、取消和归还。质量失败不追加样本。
身份、原像、写入、复位、回读和资源退场有疑点即停，不进入下一映射。
本轮无方格或 309 操作，无 RF，不作跨板校准时延及长期通过结论。

候选源码 3360cbf513fb8e43640d72977cf50a86987758b8。以下均相对
artifacts/ws63-audio/。主机包 relay-advance-host-20261229，Clang
sanitizers 2142/2142、两个原生 FIFO 到数字消费的夹具、relay_radio
54 项通过。旧 BALANCE G305 turn_counts 原样回放 SHA-256
fc9c23c80ef8646535e640c59b5c85954183ac587836511b9bd0d43be9473848。
主机清单 982c87f698b8966fc62e0c931e44a13842cfee333ecd085bb0443ca6f33e2f4f。
SDK 包 relay-advance-sdk-20261229，清单 f8518194de6b8b84b2b93fcbca41d304f51b86e1cacfa84942442ecf6ef7ee7f。
运行命令及构建身份见 build-host-relay-advance-node{1,2}-20261229/manifest.json，
比对见 check.json、stack-delta.json 和 stack.json。两种角色的可写输入段
178636→178828 B，选定收集路径入口总和 960→944 B，最大选定路径 2976 B。
audio_pcm_verify_frame 的入口增加 16 B。所选入口和不是完整运行栈上界。

* G 签名 1803840 B 39524516ff03c3d814b8e80a25f54fcde5947bf7dafc77f6550f5da1298e8912，
  补齐 7cd4134f5992ea3f025482970f179f2b213423d69d4d01fa52b29b5aa17b27ed。
* T 签名 1804032 B d6512d44604241d0b8ed5ee38e8de61b7edbcfe8373efa5407b681df3085167b，
  补齐 efc440be8e7554296d6731169ba6c9512da7aa0038d6aaa9bb7fffd855851381。
* 两端均为 [0x230000,0x3e9000)，1806336 B，未增加扇区。沿用 BALANCE
  已核实原镜像的双读范围。两轮均先核对上一轮完整回读和恢复包，再逐板
  安装、整段回读并逐字节比对。记录 relay-advance-20261229 下 pins、
  install-plan、install-profile 和 prepare 文件。G305 首轮计划摘要
  b58ab66bd4a87702fb8cc1e34d4d071793b2c7453ba020af60d36e626b8d0bb0。
  反向以首轮实装核准的完整回读为前态。此处只冻结，实板待验。

### ADVANCE D2b，双板复测，源码 3360cbf51，冻结 2d08eea40

两轮均按已批准顺序一次，未重试。每次把签名镜像补到真实扇区边界，
校验目标板旧区和对应恢复件，写后比较全部 1806336 B，含 FF 尾部。两端
单板预备等待父链超时是成对复位前的独立记录。指标只取成对运行的两段
正式 START，每段计划 3 s。
两个方向配置一致的检查及正常 STOP、第二次 START、RELEASE 生命周期均成立。
退场时各板 worker_pending、frozen_credits、retired_used、retired_dropped
均为零，CPU 恢复运行。两轮总结果均 **FAIL**。

G301 首次复位前串口比预期多 77 B 的 APP|[SYS INFO]。pair_delivery
及 pair_counts 均拒绝这份原始输入，原判据、报错和原始串口不动。下表
G301／T305 及包含该映射的总和仅作补充统计。既有 turn_counts 独立核验
清单、镜像和退场，保留前缀全文、启动偏移、UART SHA 与原判；没有通过
第二次运行替换样本。末列本地消费间隔来自 CONSUMPTION.local_max_us。

以下按发送端分段。每个跨度为该段本地首末次生成完成差（µs），未把观察窗
计入源时长。准入从真实周期提交起算，派发分母再扣准入拒绝和派发前取消。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2990030|297/3|40/0|257|15/257|0/242|242/242|0/58|
|同上|2|2989860|300/0|46/0|254|3/254|0/251|251/251|0/47|
|T301|1|3010021|297/5|44/0|253|15/249|0/234|234/234|0/62|
|同上|2|3040034|303/2|54/1|248|2/245|1/243|242/242|0/58|
|G301|1|2989970|298/2|45/0|253|16/253|1/237|236/236|0/62|
|同上|2|2990097|300/0|61/1|238|5/238|0/233|233/233|0/66|
|T305|1|3010114|294/8|53/0|241|8/237|3/229|226/226|0/72|
|同上|2|3029900|301/3|10/0|291|1/287|0/286|286/286|0/14|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒另见 first_late。
接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量按上界读取，分界
250、500、1000、2000 µs。FIFO 等待另有 3000 µs 分界。ACTIVE 只列同轮和
相邻轮，未计无活动接收通知。无提示为两次 START 中检查的次数，可能重复查头。
末列为最长 FIFO 等待和最长本地消费时间（µs）。未校准到发送端。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|86/46/16/11|106/93/138/61|26/4/28/349/104|0/0/383/101/9/1|416/16|10/0|5908/64897|
|T301|98/36/21/17|87/163/171/79|59/32/2/352/56|0/0/206/286/5/14|329/19|19/0|6432/67730|
|G301|106/50/22/14|127/114/165/76|39/2/31/361/58|0/1/410/106/6/1|414/13|12/0|5780/67887|
|T305|63/17/27/14|55/52/62/45|18/26/1/412/75|0/0/208/262/4/17|398/22|18/0|6359/69185|

下表按接收本机。中点分隔两次 START，跨表示活动入队到相邻 Host
轮次取队，其他迟按没有匹配活动通知的记录计。前三个 FIFO 时间分类
依次是取队时已迟、取队后才迟、没有可信目标。相邻提示列按 Channel、
PUBLIC、尾部三个点计次。AUTH 备/取是检查中发现已准备、实际领到的数目，
非逐票分母。本版没有单独的 AUTH 提前消费入口。

|本机|描述符/错/缺DONE|交接/关口挡回/拷贝|停/准入拒/准入收|AUTH备/取|提前播查/用/开|同迟/同数/跨迟/跨数/其他迟|取时晚/取后晚/无目标|相邻提示|
|---|---|---|---|---|---|---|---|---|
|G305|637/0/0|501/5/496|2/17/477|139/2|—|4/212/11/13/0 · 0/204/2/3/0|10/5/0 · 2/0/0|56/17/0 · 0/0/0|
|T301|637/0/0|511/0/511|0/18/493|103/0|—|9/142/5/17/1 · 3/187/0/2/0|14/1/0 · 3/0/0|0/3/6 · 0/0/0|
|G301|641/0/0|532/6/526|2/9/515|156/1|—|1/196/7/11/0 · 0/218/1/2/0|7/1/0 · 1/0/0|49/11/1 · 0/0/0|
|T305|641/0/0|491/0/491|0/21/470|78/4|—|8/194/8/20/0 · 3/204/1/2/1|14/2/0 · 5/0/0|1/18/8 · 0/0/0|

G305 首轮的可复核分账。G305→T301 的 511 笔装载中有 511 笔周期准入尝试。
T301→G305 的 501 笔装载，对端记录 RX_CUSTODY 的 offered=freed=501，
blocked=5、copied=496，RX_SERVICE 的 stopped=2，进入准入 494、通过 477，
派发晚 1，最终交付和消费 476。两端各检查 637 个原生描述符，错误和缺
DONE 均为 0。分段装载减准入为 4 和 3，不能逐帧还原 5 和 2 的归属。
五次 blocked 发生在原生帧接管暂停期间。不得把
7 的计数差和 G305 的 120 次补零对应到同一批帧。

G305 的 17 次准入迟中，13 次跨相邻轮，4 次仍在同轮，取队时已迟 12 次。
跨轮按入队时最后阶段标记分为 PERIODIC 5、PUBLIC 5、flush 2 和其它 1。
每轮允许多次检查，阶段计数不能当 CPU 占用。首段相邻投影已用于 73 次检查，
没有将未来接收当作实际到队。两次 START 的时间轴不相互借用。
换向的 8 笔差额同属 T→G，关口挡回 6、停止 2。两轮合计 TX 2390 次，
跳格 23，过期 353（14.77%），另 T301 一次 BUSY、G301 一次取时拒绝。
第一越限依次为入口 149、时钟 86、选组 56、输入进入 23、输入返回 20、
locked 1、eligible 1、复制后 8、发布 9。分项以四板 first_late 为准。
原生接受 TX、装载、归还、取完成各 2035 次，结果全部
UNCONFIRMED，未从退休推导空口成功。最终各端两份额度全部可用。
RX 端 2020 次准入，65 迟，5 次派发迟，正式交付及实际消费均为 1950，
内容错误、重复、乱序、公开层取消及播放过期均为 0。另有补零 439、
T305 跳过一次播放位置。这些计数不能逐帧推定无线损失。

按生成数计算的正式交付由 BALANCE 的 1684/2353 到 1950/2390（81.59%）。
两轮 G 准入迟到从 TURN 的 145/475、105/458 到 17/494、9/524。
T301 从 TURN 跳 5 格到 7 格，仍须整改。时钟未跨端校准，
不可从本地消费统计认定时延。AUTH 已有 476 次准备好但只取到 7 次，
PUBLIC 前绑定 375 次过期 226 次。优先试验已到期且有效的播放义务能否
在 AUTH 点提前安全完成，并立即重查发送资格。不会改动真实发送窗口。

复算沿用此处 TURN 的三种命令。源码参数取 3360cbf51 的完整哈希，
窗口名 relay-advance-g{305,301}-20261229 及对应 control- 前缀、-r1
后缀。清单 SHA-256 如下，先在各目录核对 `sha256sum -c SHA256SUMS`。

|记录|SHA256SUMS 的 SHA-256|
|---|---|
|G305 维护|8e467210d72a7df41e381836e34e7fcf464386ca91fd83580c57594f1608f274|
|G305 采集|3225aa4f6605b4d317e4b052e7cbfd6b8f4dfb818280461acffeaba3cea94010|
|G301 维护|96917f7b99f7f83b51101c50f164b8d807f3dba503d2126426b1ea17129a35de|
|G301 采集|e24cb9b1eea7037218850e86d993e7378928795614c5fdf0605b1b43e1b4b9f5|
|relay-advance-20261229，含原读者拒绝、补充计数及两组回执|0c43d57af5f2dcbcbe81f2176e8fffc06e7f5d0fb1a8d4dcf048388aaffa029e|

### AUTHPLAY D2c，2026-12-29，双向调度对照

本版检验一个问题。Host 在认证检查后已看到准备完毕的帧，但数字消费
已到期。能否就在该点先完成一个有效播放，再重新判断同一个已备序号，
从而减少进入原生前的 TX 超时。保留所有常规接收检查、公共轮询和 STOP。
AUTH 及 PUBLIC 前共用栈内一次机会。没有真实有效到期帧则走原路，拒绝
也耗用机会。回调后重查连接、STOP、代次、真实 FIFO、时间窗和额度。
不在新消费分支上额外收割会触发回调的 TX 完成。入口依据 claim 前
的原 prepared_index 和当前绝对格，既不平移截止也不重建时间轴。
AUTH_PLAY 的 checked、consumed、open 与 CYCLE_AUTH_CLAIM 的 taken、
最终发布结果分开。未在留样中唯一关联的记录，只做集合统计。

e18e29e8e 初版因 GCC 生成 pcm_source_after_auth.constprop.12，SDK 拒绝
唯一入口核验，未烧录。见 relay-authplay-link-rejected-20261229，
清单 65ad5c19bc36d98de7225d584f73113c99afaf92f7168dcaa525818755ea6f9a。
沿用相邻函数的编译属性，保留原核验。正式源码 d9b30a4934283fb7447c157c6b2f86fc76941aff。

相对 ADVANCE 只变 Host 供给与已到期数字消费的次序及必要的分账。
G305／T301 后 G301／T305，各一次，零重试。保持 FT2、Polar、4 MHz、
MCS、导频、时隙、BN 及原重传、双向加密 MIC 和正常鉴权。320 B/10 ms、
60 ms 缓存、r1、2 ms、3750 µs 判定、两份 credit 均不变。每方向两段
各名义 300 格，实际跨度、生成、跳格需从板端重新核对。观察 60 s。
保留 TURN 与 ADVANCE 的过期、补零、RX 晚、回调、消费、取消及资源判据。
不得借减少源格、转移丢弃或改变严格读者来判改善。若身份、备份、恢复、
实装回读或安全退场有疑点立即停止，质量 FAIL 单独留存，不加跑次。
无 309、方格或 RF 设备操作。

主机包 relay-authplay-host-20261229，Clang ASan/UBSan 2155/2155，
两个角色实际 FIFO 到 sink 夹具各交付和消费 2 帧，源、时钟、Controller、
加密与退休为夹具。relay_radio 58 项，旧 ADVANCE 两份 turn_counts 回放
均逐字节相等。清单 e16b87d96ff1e66bec39d9d6553170b84e8b84fbafd59453f57ff9de38b08766。
SDK 包 relay-authplay-sdk-20261229，check_candidate.py 核对两份 86 项 argv
及 542 份源码、1000 份工具。最终 ELF 核对三处接收、两处 TURN 与认证后
调用。可写输入段增加 24 B 至 178852 B，Host 控制入口 400→416 B，
选定 RX 入口和 624 B，提前消费路径 TURN 816 B、AUTH 848 B。最长选定
路径 2992 B。含间接调用与中断的完整峰值未知。清单
a5c3f272a65bbf7cfca11ccf6f0ee34dcb189c3e99533dcf9335bcd90df8e6b5。

* build-host-relay-authplay-node1-20261229。G 签名 1804480 B
  1b19ac50d9fee951012f5dc4168afdb905b0f22c17c48c4b6a93d7a06de2c287。
  FF 补齐 6f5c79f6a135f628b83a0bd281832429aa634b32afc623648d6ce51adfd42c3e。
* build-host-relay-authplay-node2-20261229。T 签名 1804736 B
  e1f5138a31467f6108384e9bf82636ce24ad6d8d24c6758b2ae3271506fcfe1d。
  FF 补齐 b8a01d45094fd8dc8c19cb1711a1b29c29711e1429d69aff4f812421caf35562。
* 两端均 [0x230000,0x3e9000)，无新增页。沿用同一已验证备份范围，
  操作时逐板比对上次完整读回并核恢复件。详见 relay-authplay-20261229
  下 pins、install-profile 和 install-plan。首轮 G305 计划
  e53070867aca56ed0d15835387ed376c3e4c40697f482327dc8656df502ea6c9。
  换向以上一轮两端已证实状态为准。此处为冻结，实板结果另记。

### AUTHPLAY D2c，实板源码 d9b30a493，冻结 61254fda7

按冻结顺序 G305／T301、G301／T305 各一轮，板号与角色均来自本轮回执。
每次在 [0x230000,0x3e9000) 比较签名件及 FF 尾部全部 1806336 字节，
旧镜像在逐板核对的恢复链中。两轮均保留 **FAIL**，无追加重试。各端均有
两个 START、对应 STOP、RELEASE 和退场快照。末态 worker_pending、
frozen_credits、retired_used、retired_dropped 为零，两核恢复运行。

第一轮 G305 在首段有一次已交付但未消费的播放过期，另记一次跳过播放位置。
无法定位具体序号，未归入无线丢包。原 periodic_restart_lifecycle_observed
为 false，turn_counts 原样拒绝并保留空的 boards/directions。第二轮该项
为 true，turn_counts 仅给补充统计。两轮 pair_delivery 和 pair_counts
均能独立分账，下表用这两份原始结果，未覆盖严格校验判定。

以下按发送端分段。每个跨度为该段本地首末次生成完成差（µs），未把观察窗
计入源时长。准入从真实周期提交起算，派发分母再扣准入拒绝和派发前取消。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2990149|298/2|27/0|271|3/271|0/268|268/268|0/32|
|同上|2|2990017|300/0|8/0|292|3/292|0/289|289/289|0/11|
|T301|1|3009991|302/0|43/0|259|12/255|0/243|243/242|1/55|
|同上|2|3029970|303/1|9/0|294|10/290|0/280|280/280|0/20|
|G301|1|2989993|298/2|31/0|267|13/267|1/254|253/253|0/47|
|同上|2|2989989|300/0|39/0|261|8/261|0/253|253/253|0/47|
|T305|1|3020065|296/7|53/0|243|15/240|0/225|225/225|0/72|
|同上|2|3049978|305/1|8/0|297|1/293|0/292|292/292|0/10|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒另见 first_late。
接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量按上界读取，分界
250、500、1000、2000 µs。FIFO 等待另有 3000 µs 分界。ACTIVE 只列同轮和
相邻轮，未计无活动接收通知。无提示为两次 START 中检查的次数，可能重复查头。
末列为最长 FIFO 等待和最长本地消费时间（µs）。未校准到发送端。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|35/14/7/5|1/116/106/11|22/5/22/412/102|0/1/391/140/13/0|478/19|19/0|2365/67375|
|T301|52/15/19/4|3/239/224/18|46/51/2/429/25|0/0/354/201/5/3|359/53|14/0|4718/65027|
|G301|70/18/19/14|1/95/85/11|22/1/18/388/99|0/0/387/138/8/0|415/20|22/0|2412/66997|
|T305|61/21/11/10|2/161/138/25|62/29/2/385/62|0/0/235/262/15/16|254/81|4/0|5767/66193|

下表按接收板和本机两段。AUTH 备/取为预约就绪和本轮取走。提前播为此次
新增的 AUTH 检查/有效消费/回调后仍可继续，不等同于发射。每对数为
迟到/机会。末列为相邻位置的检查提示，不能将同一队头的两次检查视作两帧。

|本机|描述符/错/缺DONE|交接/关口挡回/拷贝|停/准入拒/准入收|AUTH备/取|提前播查/用/开|同迟/同数/跨迟/跨数/其他迟|取时晚/取后晚/无目标|相邻提示|
|---|---|---|---|---|---|---|---|---|
|G305|639/0/0|553/6/547|2/22/523|80/56|64/52/52|1/210/11/13/0 · 5/268/5/6/0|8/4/0 · 5/5/0|53/8/0 · 0/0/0|
|T301|639/0/0|563/0/563|0/6/557|100/69|74/69/69|1/187/2/15/0 · 1/172/1/38/1|1/2/0 · 3/0/0|21/1/28 · 0/0/0|
|G301|642/0/0|540/5/535|2/16/517|220/179|195/178/178|1/198/14/18/0 · 0/217/1/2/0|7/8/0 · 0/1/0|46/6/2 · 0/0/0|
|T305|642/0/0|528/0/528|0/21/507|87/68|72/65/65|5/99/5/61/3 · 2/155/6/20/0|12/1/0 · 4/4/0|23/1/36 · 0/0/0|

合计 2402 次生成，13 格未生成。原生 TX 过期 218（9.08%），首越限
按 entry、clock、selected、input_enter、input_exit、native_enter、
publication 分别 68、56、33、29、15、5、12。接受、装载、退休和取回各
2184，均为 UNCONFIRMED。每板末态公开池全空、2 credit 可用。未见原生
错误描述符。原生 TX 到准入差 15，11 次接收关口挡回，4 次 STOP 交接取消。
2169 次准入中迟 65，另有一次派发过晚。四端合计正式 2103/2402（87.55%），
消费 2102，补零 294，内容错误、重复、乱序及公开层 STOP 取消为零。
callback_cutoff 共 190 次单列，未校准两端时钟，不能计作按期验收。

对照 ADVANCE 的 1950/2390、过期 353、跳格 23，两方向总体提高。
AUTH 就绪 487 次取 372 次，上轮 476 次取 7 次，PUBLIC 前绑定从 375
降到 7。单看后者会漏掉更早完成的认领。两臂各一次，不能推出长期效果。
与 TURN 的 G305 145/475、G301 105/458 相比，目前 22/545、16/533。
但较 ADVANCE 的 17/494、9/524 有回升。G305 跨相邻轮 19 次中 16 迟，
G301 为 15/20。G305 E62、66、86 三个留样上轮退出到目标仅余
543、262、400 µs，下一轮取队时均已越限。轮尾见头 19 次中 15 次
被到期播放保护，另外 4 次缺提示，未建立逐头一一对应。下轮只试普通
Host 轮尾在原重设定时器前完成一次到期有效消费，原 edge2 独立重读队头。
优先 TX 仍走原轮尾检查。G301 E62 上一回合有 TX，退出尚早于该轮已记
Host due 175 µs，不能认定属于上述到期消费机会。轮尾不允许补零抢占、
不重入应用回调、不增加第二个取队者。

沿用本节 TURN 的三种复算命令，采用 d9b30a493 完整哈希、目录
relay-authplay-g{305,301}-20261229 与相应 control- 前缀和 -r1 后缀，
在 artifacts/ws63-audio/ 下按各目录的 `sha256sum -c SHA256SUMS` 验证。

|记录|SHA256SUMS 的 SHA-256|
|---|---|
|G305 维护|2fc873182384e4b1cd3a1c5ffdbca06e4b913afc1bdf9003b276e566a22af0a7|
|G305 采集|90b55cd0af632ea60f9e73bc4f34548f72ed11cfcc196a8e3cf3ecd8cfef3a3a|
|G301 维护|181771ee35f79fd3d863abdfb6233300a4af3b5d236f4b32ccf810c3183bbe8c|
|G301 采集|8f9f196b8ec5c774621ab9a4f7a8248fddb8b8cfcdb2fe45aa729497ea32ff20|
|relay-authplay-20261229|2f4e78a5e2bd464b27b54b0d3d0e480006038d53b1ff240d087e107fdaad43aa|

### TAILPLAY D2d，2026-12-29，双向调度对照

源码 2dee49d2dcf676e0be2077bdc22c24423bcfc51c。相对 AUTHPLAY 仅检验普通 Host 尾部
在原重设定时器前服务已经到期的有效消费能否减少真实 FIFO 的跨轮准入迟到。
优先 TX 已执行、早先尝试消费、无头、已持有周期段、无有效帧、未到期、
控制或代次冲突都不在这里消费。回调可以请求 STOP。重查接收准入及原队头，
使用原有定时器、同一个 edge2 和实际准入路径。任何时刻不从 IRQ 调应用。
TAIL_PLAY 单列，不能将到期消费计为已挽回的 RX。第一关看 G305、G301 的
准入迟到和跨轮等待，最终以两方向正式交付、消费、源格、过期和退场评估。

G305／T301 后 G301／T305，各一次，零重试。保持 FT2、Polar、4 MHz、
MCS、导频、时隙、BN 及原重传、双向加密 MIC 和正常鉴权。320 B/10 ms、
60 ms 缓存、r1、2 ms、3750 µs 判定、两份 credit 均不变。每方向两段
各名义 300 格，实际跨度、生成、跳格需从板端重新核对。观察 60 s。
保留 TURN、ADVANCE、AUTHPLAY 的过期、补零、RX 晚、回调、消费、取消及资源判据。
不得借减少源格、转移丢弃或改变严格读者来判改善。若身份、备份、恢复、
实装回读或安全退场有疑点立即停止，质量 FAIL 单独留存，不加跑次。
无 309、方格或 RF 设备操作。

主机包 relay-tailplay-host-20261229，Clang ASan/UBSan 2157/2157，
覆盖实际原生 FIFO、周期槽、正式接收、播放、回调 STOP 与两种角色。
Controller、时钟、安全状态及退休为夹具。relay_radio 61 项通过，
AUTHPLAY 两轮 turn_counts 含原拒绝的输出逐字节一致。清单
5c3ce515e6e66422512264987f58f8ef942b7de7424bd565a63902afd0ea98cb。

SDK 包 relay-tailplay-sdk-20261229，沿用同一 86 项 argv 模板，
check_candidate.py 对照 542 份源码及 1001 份工具。selected.py 核对最终
两端 ELF 的三处接收、两处 TURN、两处连接复核和新增轮尾消费的实际调用。
可写输入段增加 24 B 至 178876 B，Host 控制入口 416 B，轮尾消费和 RX
选定入口和各 624 B，TURN、AUTH 消费分别为 848 B、880 B。最长选定
路径 2992 B。尾跳入口和为保守计入，未给出含全部间接调用和中断的上界。
清单 2dd6dc2d50a0de60213ad9ae06e97888bd06ec6bb978b6a12c6045e4c4b05195。

* build-host-relay-tailplay-node1-20261229。G 签名 1805184 B
  7c8f41529a73ff25fe85c735284329ac3b6888574a37226401b05fff14bf539a。
  FF 补齐 82d9aaad91cc2bc852b229a15d631188380cc6ae7fcbe1b2e8e630525ecddd4f。
* build-host-relay-tailplay-node2-20261229。T 签名 1805376 B
  336a02d0a9a5a073baaa5638bba7639767e0488e9fbf2157acc3f90e66f17712。
  FF 补齐 76209bbba25e47ce5ab01c05d1452db1b0be7ee693dd4c9897a046157bcef6b1。
* 两端均 [0x230000,0x3e9000)，无新增扇区。按板复核旧区、恢复件及
  写后全区逐字节读回。见 relay-tailplay-20261229 的 pins、install-profile、
  install-plan。首轮 G305 计划
  e5a3eb6c1a557e3da78f569c26cb370668427526a150bdc81ad550e8cb3fc424。
  退场合格才换向，以上一轮实际读回及退场为准，不在两轮间修改工作树。
### TAILPLAY 双角色结果，2026-12-29

2dee49d2d，冻结 774d8b68b。按计划各一次，零重试，均 FAIL。两轮均复核
旧区与恢复件，实装后 1806336 B 全区一致。G301 维护计划
707f8b40e2da2f09cb265c7d4e5c56b082088e5a6a77e55d0e3253587e3ad751。
结束时源、工作任务及两端 CPU 静止检查与恢复通过，未留挂起 credit、
在途、待取回或掉落的退休记录。原结果及读者拒绝均保留。

* G305／T301 原两段生命周期观察通过。G 复位前 77 B SYS INFO 使严格
  pair_delivery 和 pair_counts 拒绝。turn_counts 绑定单板同字面记录及
  复位边界作补计。G 首段 33 次过期外另一次 stale，严格首拒未能分离。
* G301／T305 复位前无额外字节。G 首段 45 次过期外另一次 stale，两种
  严格读取均报 unresolved rejection population。T 首段正式交付后过期
  2、跳过播放 3，原生命周期不通过。turn_counts 拒绝，单次归档脚本
  g301-supplement.py 重放两个拒绝，分别用 G 的独立退休计数及 T 的
  逐段统计取证。未改原输入或生命周期标准。退出快照不能覆盖该项失败。

以下按发送端分段。每个跨度为该段本地首末次生成完成差（µs），未把观察窗
计入源时长。准入从真实周期提交起算，派发分母再扣准入拒绝和派发前取消。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2990037|299/1|33/1|265|12/265|0/252|252/252|0/48|
|同上|2|2990047|300/0|15/0|285|17/285|0/268|268/268|0/32|
|T301|1|3019838|298/5|30/0|268|11/264|1/253|252/252|0/45|
|同上|2|3029985|298/6|17/0|281|0/277|0/277|277/277|0/23|
|G301|1|2990282|298/2|45/1|252|24/252|1/228|227/225|2/72|
|同上|2|2989913|300/0|24/0|276|15/276|0/261|261/261|0/39|
|T305|1|3009933|289/13|56/0|233|10/229|3/219|216/216|0/82|
|同上|2|3020116|296/7|27/0|269|0/265|0/265|265/265|0/34|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒另见 first_late。
接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量按上界读取，分界
250、500、1000、2000 µs。FIFO 等待另有 3000 µs 分界。ACTIVE 只列同轮和
相邻轮，未计无活动接收通知。无提示为两次 START 中检查的次数，可能重复查头。
末列为最长 FIFO 等待和最长本地消费时间（µs）。未校准到发送端。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|48/14/11/≥1|3/230/220/13|31/8/19/447/45|0/0/436/97/6/2|490/2|11/0|6360/65828|
|T301|47/16/8/6|1/138/125/14|44/50/1/383/71|0/0/314/199/15/22|373/40|17/0|6641/66291|
|G301|69/17/18/≥4|12/179/176/15|51/1/32/373/71|0/0/408/78/6/2|425/15|13/0|6035/65522|
|T305|83/32/15/8|2/152/119/35|60/84/2/307/49|0/0/293/188/17/30|303/58|15/0|6505/68146|

G 两行选组只计第二段严格值。rejection-sums.py 按真实分段重算，
两臂 247 次过期中，接管入口 79、时钟 52、选组余项 32、复制前 61
（输入开始 38、结束 18、原生 3、锁后 1、资格 1）、复制后 2、发布 21。
选组余项依据全部票已选定、TURN 绑定无错组、TX_TARGET_SCOPE 拒绝数
等于 publish，且 publish 总数等于窗口过期加 stale。此为计数闭合，
没有将两笔 stale 分配给具体票或推断触发分支。

每格用点分隔两次 START，迟为准入迟。相邻提示沿用 AUTHPLAY 分类。

|本机|描述符/错/缺DONE|交接/关口挡回/拷贝|停/准入拒/准入收|AUTH备/取|AUTH播查/用/开|TAIL播查/用/开|同迟/同数/跨迟/跨数/其他迟|取时晚/取后晚/无目标|相邻提示|
|---|---|---|---|---|---|---|---|---|---|
|G305|642/0/0|549/6/543|2/11/530|75/56|66/55/55|6/5/5|10/240/1/2/0 · 0/250/0/0/0|7/4/0 · 0/0/0|22/10/3 · 0/0/0|
|T301|642/0/0|550/0/550|0/30/520|105/79|89/81/81|2/2/2|6/195/4/10/2 · 9/178/3/30/5|9/3/0 · 14/3/0|10/9/5 · 0/0/0|
|G301|641/0/0|502/5/497|3/10/484|187/149|166/148/148|3/1/1|3/191/7/9/0 · 0/234/0/6/0|8/2/0 · 0/0/0|36/11/1 · 0/0/0|
|T305|641/0/0|528/0/528|0/39/489|117/70|102/75/75|4/4/4|11/157/9/18/4 · 2/146/8/40/5|23/1/0 · 11/4/0|15/7/7 · 0/0/0|

两端合计 2378 帧，跳格 34。接受、装载、退休和取回各 2129，
均 UNCONFIRMED，无原生错误描述符。11 次关口挡回，5 次停止取消，
2113 次准入迟 89，另 1 次时钟拒绝，派发迟 5。正式 2018/2378（84.86%），
实际消费 2016，补零 375。未见内容错、重复或公开层停止取消。callback_cutoff
282 次另计，本地时间未作端到端校准。无法按全部源格判 99.9% 通过。

相比 AUTHPLAY，G 共迟 21/1035，原 38/1078。尾部实际消费仅 12 次，
不能把差额全归于新分支。T 从 27 次升至 68 次，57 次在取队时已迟。
G305／T301 合计从 1080/1203 降至 1049/1195，G301／T305 从 1023/1199
降至 969/1183。G305 的 11/541 较 TURN 的 145/475 低，但双向退化，
不能据此推广。过期 218→247，跳格 13→34。

T301 post695 墙钟 22356 µs，所记 IRQ 12445 µs。E180、181、182 三个
FIFO 等待与该轮重叠合计 12982 µs，外层 IRQ47 至少覆盖 2452 µs。
E180、182 准入迟，E181 参考 318 对当前 319，独立归为时钟失配。
无证据将全段归因于某个中断或函数。下一步减少同一个 Host 内无工作
槽位的遍历与重复加锁，不调整空口、播放、准入、池或信用。

复算沿用 TURN 的三种命令，固定 774d8b68b 读者、上节源码及本节清单。
在仓库根目录 D=artifacts/ws63-audio/relay-tailplay-20261229，
用 python3 -IB "$D/g301-supplement.py" 重算 supplement-counts-g301.json，
rejection-sums.py 同理。post695/{review,detail}.py 及
g305-observation/{proof,anchors,phase}.py 的标准输出与同名 json 核对。
观察、板维护、采集目录内各自执行 sha256sum -c SHA256SUMS。

|记录|SHA256SUMS 的 SHA-256|
|---|---|
|relay-tailplay-g305-20261229|cf4c73b19cdd429fa5824385f27f9f98ecc2871738ce1ca497ae0b76b05e80f4|
|control-relay-tailplay-g305-20261229-r1|a48779394bdcdc13581eaa8624f53a3ef352f4a1f417cbff791278635f5e9d67|
|relay-tailplay-g301-20261229|8b823a6953ba87a66356903d1275ff0fa7f8a642d24bd9e45e636bd681d895bb|
|control-relay-tailplay-g301-20261229-r1|7cba087852300ec97fa16ac2020e9a71ceab97a2f192ebe6aed258ba9379c770|
|relay-tailplay-20261229|42a74d1ce3e6a96349fd009186e10ee3c4a464734044dcc5f5fe839d3669ac83|
### FASTPOLL D2e，2026-12-29，双向实时调度对照

源码 f44bb17646b4aeb993d9fdc99b50d2e8941765f6。保持 TAILPLAY 的检查点，仅减少
Host 在没有工作可做的公开槽上循环加锁的次数。TX 分配每次用首个空位，
占用和扣额度同锁，分配索引 i 需要同时有 i 个占用及至少一份可用额度。
所以扫描上界为不可变的总额度，与暂时可用数及 tx_used 无关。顺序故障
仍全表清查。RX 用原上下文的填充空间保存 state=1 的 12 位集合，
与槽状态同锁变更。借用中保持标记，回调退出重新上锁，后续只看新读的集合。
保持原槽顺序、解锁后回调、真实时间、晚到判定和停止语义。每轮不追已走过
位置的重填。全满时不合并锁，原 CORE_SCAN 对照单列。

主机夹具空 TX 和空 RX 的加锁次数分别由 11 和 14 降至 5 和 3，不计回调自身加锁，单个 RX
槽 0 为 5、槽 11 为 4。实际处理时间由 IRQ、任务与真实工作量共同决定。
优先比较 G 两端相邻轮等待、T 两端取队时已晚比例、TX 过期与供给。
两端合计及分方向正式交付、消费、补零、跳格、内容、重启与清退均需复核。
与 AUTHPLAY、TAILPLAY 作短窗对照，不以局部耗时或单臂提高替代正式验收。

G305／T301 后 G301／T305，各一次，零重试。保持 FT2、Polar、4 MHz、
MCS、导频、时隙、BN 及原重传、双向加密 MIC 和正常鉴权。320 B/10 ms、
60 ms 缓存、r1、2 ms、3750 µs 判定、两份 credit 均不变。每方向两段
各名义 300 格，实际跨度、生成、跳格需从板端重新核对。观察 60 s。
保留 TURN、AUTHPLAY、TAILPLAY 的过期、补零、RX 晚、回调、消费、取消及资源判据。
不得借减少源格、转移丢弃或改变严格读者来判改善。若身份、备份、恢复、
实装回读或安全退场有疑点立即停止，质量 FAIL 单独留存，不加跑次。
无 309、方格或 RF 设备操作。

主机包 relay-fastpoll-host-20261229。Clang ASan/UBSan 2169/2169，
含实际 FIFO 至应用回调和消费、回调中停止、边界跨期、空和满槽、不同额度。
沿用 Controller、加密、时钟和退休夹具。relay_radio 62 项，TAILPLAY
两次 turn_counts 重放与原件完全一致，保留换向时的原拒绝。清单
d7de0d697a2b88cae4ca29dc559e9027d72e83e814e1d3f09c41e79241339e50。

SDK 包 relay-fastpoll-sdk-20261229。86 项 argv 沿用，核对 542 份源和
1001 份工具。poll.py 从两份 ELF 独立提取 tx_poll 和 rx_poll，对比
linked.asm 并查额度、位图、解锁、回调及重上锁。检查脚本修正了本地
srl 偏移为 +0x12，固件无变化。实例大小 0x4450，SRAM 可写输入段
178876 B 不变。audio_backend_receive 入口 80→96 B，控制 416 B，
最长选定路径 2992 B。静态入口和不含全部间接调用、ROM 和上下文。
清单 73a120b874f8c20863d48e0ad07a38d06888b15fab181807720a9267af18f751。

* build-host-relay-fastpoll-node1-20261229。G 签名 1805312 B
  68fe8a3f9eac3d95f713dba8a6c58dde56ae139a152f7b9aabf051e48ced494a。
  FF 补齐 146dcb88891092f0244de4ed783c25a8f79ef109b2a1180262ff2c82db502219。
* build-host-relay-fastpoll-node2-20261229。T 签名 1805504 B
  83801c978558ddc34f9858202b377acb435c27c149c65516500d31e2234bb2a5。
  FF 补齐 33e5a5202edf9c2e81ec06c2930716ee26c91210c2af2200aecd910b17f4ce4c。
* 两端均 [0x230000,0x3e9000)，无新增扇区。逐板重读旧区，对照上轮
  实装与恢复件，写后全区逐字节比对。relay-fastpoll-20261229 的 G305 计划
  090f74eeada2ba6664a84a2f748ab4a4b250f9d65368e2b17f76a796684cd252。
  仅在该臂退场通过后按同源固件和上轮回读生成换向计划。

### FASTPOLL 双角色实板，2026-12-29

源码 f44bb1764，冻结 9e2a22bc6，G301 换向计划
07c5a073aa28eeb52665b6c1921b33877eb173b232b668f00b2f3dbb08978396。按顺序各一次，未重试。两臂均
保留质量 FAIL。两板各轮原像与上轮实装回读、恢复包匹配，各轮写后
1806336 B 含 FF 逐字节一致。两次 START、STOP 保持通道及最后 RELEASE
的原生命周期观察通过。两臂退出各有独立的任务静止、CPU 恢复和资源快照，
worker_pending、frozen_credits、retired_used、retired_dropped 均为 0。

以下按发送端分段。每个跨度为该段本地首末次生成完成差（µs），未把观察窗
计入源时长。准入从真实周期提交起算，派发分母再扣准入拒绝和派发前取消。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2990056|299/1|31/0|268|11/266|1/255|254/254|0/46|
|同上|2|2989997|300/0|23/0|277|0/277|0/277|277/277|0/23|
|T301|1|2999988|298/3|29/0|269|6/266|1/260|259/259|0/39|
|同上|2|3039848|305/0|1/0|304|0/300|0/300|300/300|0/1|
|G301|1|2989997|299/1|39/0|260|5/260|0/255|255/255|0/45|
|同上|2|2990082|299/1|29/0|270|3/270|0/267|267/267|0/33|
|T305|1|3020035|302/1|32/0|270|17/265|0/248|248/248|0/51|
|同上|2|3030001|302/2|7/0|295|1/290|0/289|289/289|0/11|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒另见 first_late。
接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量按上界读取，分界
250、500、1000、2000 µs。FIFO 等待另有 3000 µs 分界。ACTIVE 只列同轮和
相邻轮，未计无活动接收通知。无提示为两次 START 中检查的次数，可能重复查头。
末列为最长 FIFO 等待和最长本地消费时间（µs）。未校准到发送端。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|54/16/21/8|2/81/82/1|14/3/31/419/78|0/1/441/122/2/0|460/9|4/0|2341/67730|
|T301|30/14/5/6|2/87/79/10|16/38/1/448/70|0/0/383/142/11/7|433/24|22/0|6431/67994|
|G301|68/26/20/13|2/115/101/16|18/4/29/398/81|0/0/446/95/12/2|478/12|22/0|3412/66120|
|T305|39/14/5/4|0/122/109/13|40/40/4/399/82|0/0/330/183/10/7|353/41|10/0|5054/65252|

|本机|描述符/错/缺DONE|交接/关口挡回/拷贝|停/准入拒/准入收|AUTH备/取|AUTH播查/用/开|TAIL播查/用/开|同迟/同数/跨迟/跨数/其他迟|取时晚/取后晚/无目标|相邻提示|
|---|---|---|---|---|---|---|---|---|---|
|G305|639/0/0|573/5/568|2/6/560|158/146|150/146/146|0/0/0|1/235/5/7/0 · 0/225/0/2/0|3/3/0 · 0/0/0|67/13/2 · 0/0/0|
|T301|639/2/0|543/0/543|0/11/532|78/61|66/59/59|4/4/4|4/199/7/14/0 · 0/234/0/10/0|10/1/0 · 0/0/0|16/13/10 · 0/0/0|
|G301|639/3/0|563/6/557|2/18/537|114/91|100/90/90|8/7/7|10/231/7/10/0 · 0/247/1/2/0|12/5/0 · 1/0/0|58/16/4 · 0/0/0|
|T305|639/0/0|530/0/530|0/8/522|63/48|54/46/46|3/2/2|2/153/3/23/0 · 1/200/2/18/0|4/1/0 · 3/0/0|12/6/19 · 0/0/0|

CYCLE 第一越限按每票的已观测边界分账，入口 70、时钟 51、选组 31、
输入进入 16、输入返回 11、锁内 1、可选性 2、复制后 4、发布 5。
182/191 在复制前。无其他提交拒绝，2213 笔装载、退休、取回均闭合，全部
UNCONFIRMED。相对 TAILPLAY 过期 247/2378 → 191/2404，跳格 34 → 9；
相对 AUTHPLAY 为 218/2402 → 191/2404，跳格 13 → 9。前检查绑定 6 笔，
后检查 405 笔。接管票发布 371、过期 40，未决、异组和其他为零。
QUEUE_SLACK 为原生队列余量，不代表空口时刻。

T301→G305 正式 559/603，G305→T301 为 531/599。T305→G301 为 537/604，
G301→T305 为 522/598。两臂合计有效 2149/2404（89.39%），业务 687680 B。
两板同臂交付可对账，所有回调内容错误、重复、RX 乱序统计和溢出均为 0。
最迟应用前准入拒绝 43/2194（TAILPLAY 89/2113，AUTHPLAY 65/2169），
另 2 次迟派发。原生装载至准入的 19 笔差额包括 4 笔装载至交接 UNKNOWN、
11 笔关口挡回、4 笔入队后停止。5 个原生错误描述符无法按此差额逐票归因。
消费 2149，交付后取消和播放过期为 0，补零 249，不能按交付差额推补零。
原始 STATS 的 verified 仅指源钟校准，所有帧跨端未校准，未采 RF。
实际一段约 2.99～3.04 s，零重试短窗不证明改善稳定，未达 99.9%。

跨轮和下一步

* G305、G301 在 TURN 分别为 145/475、105/458，当前降到 6/566、18/555。
  四端合计 43 次迟到中，33 次取队已迟，25 次为相邻活动轮。四端的
  14 个首错样本中，8 笔可同时匹配上一轮及紧邻下一轮的通知、取队
  token 与 post。分解 FIFO 等待共 22129 µs，入队后等到上轮退出 17048，
  换轮 3419、下轮进入到取队 1662。保持原后续墙钟，仅将中段置零的条件
  估计只有 2/8 能严格早于目标。投影完成时的判定读钟晚于实际复制完成，
  此估计不等价于重放准入。其余样本和未留样帧不外推。
* G305/T301 的第二段都没有准入迟到，但 G305 仍过期 23/300，T301 为
  1/305。G301/T305 第二段分别过期 29/299、7/302。第二段 G305 和 G301
  的就绪到服务均值 1195、1189 µs，flush 2249.7、2231.9 µs，包含抢占。
  各段的调度与执行直方图见 job-phases。第一段截至首次变更完成前
  G305、T301、G301、T305 过期下界依次 6、6、3、6。以第一票对齐、首个
  已发布等待且非末旧组为更窄集合，四个下界均为 0，不能从区间接收数
  证明哪一票可以挽回。基于前两版 T301 同口径下界 8/13、3/12，下一步
  仅在首个被动 IND 仍等安装时，复核真实租约与旧轴能否继续接管。
  并按真实队首首次被挡原因计数。G 的重启后时钟和选组过期另查，
  不将两项同轮改动冒充单变量。

复算沿用 TURN 的 pair_delivery、pair_counts 和 turn_counts 命令和冻结读者，
本次两臂三项均可读取，无需修订原判据。归档下 D 为
artifacts/ws63-audio/relay-fastpoll-20261229。对 305、301 分别运行
`python3 -IB "$D/post-gap.py" 305 <对应控制目录清单摘要>`，将脚本替为
check-axis.py、job-phases.py 可复算区间与墙钟。替换末尾两个参数检查另臂。
rejection-sums.py 与 irq-brackets/edges.py 无参数（后者对照历史 T301
E180、E463 的旧 IRQ 区间，不能移作本轮样本）。标准输出已对照同名或
axis-g*.json 等原件。目录内各执行 `sha256sum -c SHA256SUMS`。

|记录|SHA256SUMS 的 SHA-256|
|---|---|
|relay-fastpoll-g305-20261229|6672577d4d5a98770716365522be19621bb1716922b5efad4790a12a29729593|
|control-relay-fastpoll-g305-20261229-r1|9bfda5e2b1b36c1481c78b33be22dcdc42bee715ef3979d8fbc820386a96a639|
|relay-fastpoll-g301-20261229|34292e4d877478514a621f783ff98a12bc3846081a9737740bc235576594db89|
|control-relay-fastpoll-g301-20261229-r1|569861138d8ebb19c994a853110761b6ac4a85e4e9d79aec2f8edf4b52578529|
|relay-fastpoll-20261229|0140078f862241f5bc658a39a4804acde3e6feb6c0b29d41b99d69cc1c0554cc|

### OLDTURN D2f，2026-12-29，旧轴发送与首次接收让行

源码 eee9f3ceb287799618de04600b435acc40d648ea。FASTPOLL 的 T 仍有受理前过期，
G 的第二段也有时钟及选组过期。先分离被动更新的影响。

OLDTURN 仅在 T 已收到首个运行期 IND、尚未切入新周期的确认等待区间，允许 PUBLIC 返回后检查旧轴待交件。要求首变更、被动、无待发命令、无本地租约和未决控制、同父链会话、原始时基、同源轴、同计划和安全代次、已公布贴合的更新、同一调度租约及未触发安装。用现有原生 period_read 最后复读，拒绝上次任务观测之后已经开始写入／安装／影子未确认的情况。只取末个旧组之前的旧组，末旧组、新轴、G、主动方和后续更新均走原有控制流程。仍要通过原 claim 的播放、持有帧、FIFO、3750 µs、时间、映射及资源保护，重新投影并核对真实目标。读后仍会抢占，旧轴筛选不代替提交。无新计时器、额外任务或第二发送入口。

UPDATE_TURN 两个 START 各一条。waiting 为第二入口实际进入非空闲更新检查，包含 G。eligible 才通过 T 被动首个更新的快照检查。due 再过真实 FIFO 与原 TURN 余量门，bound 才安装票，之后按发布、过期和其他分账。不能从 waiting 推算能挽回的帧数。

RX_FIRST_BARRIER 每段一条，真实队首原锁同时读出入队时刻。任务保存首次被延后的检查点，后续相同队首不覆盖。进入周期提交时按父、流、RX 代次、句柄、原生计数及入队时标匹配。六项依次为已到期持有帧、即将到期持有帧、已到期消费、无准入提示、提示过时、消费先于准入。三个检查点依次为 PUBLIC 前、后及轮尾。late 为其中准入迟到，early 和 past 按首次观察是否早于交付目标，rest 是无匹配首次延后记录的迟到，不能归为无线丢失。unknown 和 pending 对不齐即证据失败。span 分开记录使用保留参考时的样本、迟到且被拒读钟区间在 FIFO 等待内覆盖交付线、其他合格区间和未归类项。区间不是 IRQ 执行耗时，已过目标后执行和非迟到不能混入覆盖次数。所有新增输出在退休任务中完成。

G305／T301 后 G301／T305，各一次，零重试。保持 FT2、Polar、4 MHz、
MCS、导频、时隙、BN 及原重传、双向加密 MIC 和正常鉴权。320 B/10 ms、
60 ms 缓存、r1、2 ms、3750 µs 判定、两份 credit 均不变。每方向两段
各名义 300 格，实际跨度、生成、跳格需从板端重新核对。观察 60 s。
保留 TURN、AUTHPLAY、TAILPLAY、FASTPOLL 的过期、补零、RX 晚、回调、消费、取消及资源判据。
不得借减少源格、转移丢弃或改变严格读者来判改善。若身份、备份、恢复、
实装回读或安全退场有疑点立即停止，质量 FAIL 单独留存，不加跑次。
无 309、方格或 RF 设备操作。

主机包 relay-oldturn-host-20261229。Clang ASan/UBSan 2170/2170，
包括旧周期授权正反例、真实任务 FIFO 链。Controller、加密、时钟及退休为夹具。
relay_radio 63 项通过，两次 FASTPOLL turn_counts 重放与原件逐字节相同。
清单 0c051e3e9951ed5c9f8c2a14f72d1e71135f97d4b8fa67ab25e0659db32be29e。

SDK 包 relay-oldturn-sdk-20261229。86 项 argv 沿用，核对 542 份源和
1001 份工具。linked-old.py 查两侧真实旧轴入口、更新屏障和 period_read。
SRAM 可写输入段 179108 B，增 232 B，控制帧 416 B，最长选定入口和 2992 B。
检查脚本首版沿用了旧 RX checkpoint 路径 624 B，实算 640 B，保留首版。
不含所有间接调用、ROM 或上下文。清单
30a14f489140c1efc33f1e93d639d3a7133ae3f4772d29070d6a41b41ebc7e35。

* build-host-relay-oldturn-node1-20261229。G 签名 1808512 B
  934f5989f702881d23768b976a977aefb8e359e4719a6c421c41a9e33dfb8d41。
  FF 补齐 351fce59d4eaac0f6d3ce0aabd4c43f3f0b14ef5d199288199eff3ed30afcc31。
* build-host-relay-oldturn-node2-20261229。T 签名 1808704 B
  0cb3c044263c0d4e9f343810c7dee281b0e6847b085b821aa98e9f049cf10c98。
  FF 补齐 dc64e6b214c42a6f0d96abad04bdd531cf6ed19793307691de967dc60ca4d72f。
* 两端均 [0x230000,0x3ea000)，新增 [0x3e9000,0x3ea000)。逐板全区读回，
  新段再单读，与各自原始 4 MiB 备份及先前实装核对。逐板确认恢复件，
  写后整区逐字节核对。relay-oldturn-20261229 的 G305 计划
  13a70d4444a347ebcb23c240a974bcb7fd35997b146cadb2e98dd95cee558633。
  仅在该臂退场通过后按同源固件和上轮回读生成换向计划。

### OLDTURN 双角色实板，2026-12-29

源码 eee9f3ceb，冻结 2ae0fd400。每臂一次，G305 在先，G301 的换向计划
6aaa995f97025bde06514eb91a78d6eeff0d32f32862649fe0f5fbda2d110d32。
新增 [0x3e9000,0x3ea000) 在首臂分板双读，与各自 4 MiB 原始镜像一致。
该段两板 SHA-256 均为 f47a8ec3e9aff2318d896942282ad4fe37d6391c82914f54a5da8a37de1300c6。
原像、上次实装与逐板恢复包核对通过。 写后每次 1810432 B 含 FF 逐字节一致，CPU 恢复。
两臂的两段 START、保留通道 STOP、再 START 和 RELEASE 通过生命周期检查。
worker_pending、frozen_credits、retired_used、retired_dropped 各为 0。
质量均 FAIL。换向 G301 在复位前多一条 77 B 的 SYS INFO 行，
pair_delivery 和 pair_counts 各自原判失败。turn_counts 使用已有的单行前缀
规则和全 UART 摘要独立计数，保留原始字节、两个错误和 exit=1。

以下按发送端分段。每个跨度为该段本地首末次生成完成差（µs），未把观察窗
计入源时长。准入从真实周期提交起算，派发分母再扣准入拒绝和派发前取消。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2989987|296/4|76/0|220|9/220|0/211|211/211|0/88|
|同上|2|2989748|300/0|30/0|270|15/270|0/255|255/255|0/45|
|T301|1|3020016|295/8|22/0|273|12/270|2/258|256/256|0/43|
|同上|2|3040079|297/8|15/0|282|0/278|1/278|277/277|0/24|
|G301|1|2990626|297/3|46/0|251|20/251|1/231|230/230|0/70|
|同上|2|2990017|300/0|13/0|287|28/287|0/259|259/259|0/41|
|T305|1|3019790|296/7|52/0|244|13/240|2/227|225/225|0/74|
|同上|2|3029910|295/9|57/0|238|6/233|0/227|227/227|0/69|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒另见 first_late。
接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量按上界读取，分界
250、500、1000、2000 µs。FIFO 等待另有 3000 µs 分界。ACTIVE 只列同轮和
相邻轮，未计无活动接收通知。无提示为两次 START 中检查的次数，可能重复查头。
末列为最长 FIFO 等待和最长本地消费时间（µs）。未校准到发送端。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|106/41/12/15|1/255/230/26|60/3/47/357/23|0/0/471/71/6/0|439/10|17/0|2178/66286|
|T301|37/13/11/1|3/158/140/21|57/62/2/345/89|0/1/289/166/17/17|296/48|8/0|6235/66577|
|G301|59/19/14/7|6/233/215/24|28/2/42/426/40|0/0/389/70/14/0|410/8|25/0|2536/68223|
|T305|109/40/17/13|2/205/151/56|62/50/3/322/45|0/1/298/179/23/37|316/89|13/0|5341/66275|

|本机|描述符/错/缺DONE|交接/关口挡回/拷贝|停/准入拒/准入收|AUTH备/取|AUTH播查/用/开|TAIL播查/用/开|同迟/同数/跨迟/跨数/其他迟|取时晚/取后晚/无目标|相邻提示|
|---|---|---|---|---|---|---|---|---|---|
|G305|642/0/0|555/5/550|2/12/536|138/98|112/98/98|6/6/6|8/195/4/7/0 · 0/244/0/3/0|5/7/0 · 0/0/0|12/20/7 · 0/0/0|
|T301|642/0/0|490/0/490|0/24/466|91/58|73/57/57|7/6/6|1/140/3/7/5 · 5/156/6/41/4|9/0/0 · 11/4/0|10/1/19 · 0/0/0|
|G301|646/1/0|481/6/475|2/19/454|100/63|77/55/55|13/12/12|11/193/2/5/0 · 4/217/2/3/0|11/2/0 · 2/4/0|6/6/6 · 0/0/0|
|T305|646/0/0|538/0/538|0/48/490|112/68|92/72/72|4/2/2|6/161/10/20/4 · 13/155/10/69/5|18/2/0 · 23/5/0|15/1/18 · 0/0/0|

四端 TX 第一越限按入口、读钟、选组、输入进入、输入返回、锁内、资格、复制后、发布依次为
113、54、36、60、26、2、1、8、7。另有 native_enter 4。PUBLIC 前后绑定 12、851，发布 736，过期 127，其他 0，
异组 0，未决 0。全部 2065 次原生接受中，退休结果 UNCONFIRMED 2065。
相对上版 TX 过期 191/2404（7.95%） → 311/2376（13.09%），跳格 9 → 39，
实际接收准入迟 43/2194 → 103/2049，派发迟 2 → 6。
正式有效 2149/2404（89.39%） → 1940/2376（81.65%），消费 1940，补零 454。
已进入正式回调的样本中，325 次回调入口达到或超过本地交付目标加 2 ms，
按此分开计的线内回调为 1615/2376。该线为本地工程门槛，
派发检查、进入回调、数字消费是不同边界，均未用异端时钟直接求差。
本机 G305、T301、G301、T305 依次发送过期 106/596、37/592、59/597、109/591，
接收准入迟到 12/548、24/490、19/473、48/538，收到对端有效 PCM 533/592、466/596、452/591、489/597。
按板端 CYCLE，坏帧 0，重复 0，回调前后取消 0、0。

下表每项左／右为两次 START，按本机。更新等待包含 G。通过 T 旧轴检查的
次数再分为急迫、绑票、发布及过期。首次受挡后迟到按持有到期、持有将到、
播放到期、无提示、提示已过期、播放将到、其余依次列出。早晚仅计有首次
让行记录的迟到，以第一次观察和本次交付目标比较。span 按保留样本、拒读
区间跨过目标的迟到、其他合格区间和未归类项列出。回调偏差在本机度量。

|本机|等待/合格/急迫/绑定/发/过期|六种首次让行迟到及其余|早/晚|span|线外/正式/最大偏差 µs|
|---|---|---|---|---|---|
|T301|20/3/2/2/2/0 · 0/0/0/0/0/0|0/0/1/1/0/0/7 · 0/0/3/0/0/6/6|1/1 · 6/3|1/1/0/0 · 1/1/0/0|14/211/8399 · 12/255/2559|
|G305|46/0/0/0/0/0 · 0/0/0/0/0/0|0/0/1/9/0/0/2 · 0/0/0/0/0/0/0|10/0 · 0/0|0/0/0/0 · 0/0/0/0|75/256/5379 · 50/277/6677|
|G301|45/0/0/0/0/0 · 0/0/0/0/0/0|0/0/0/13/0/0/0 · 0/0/6/0/0/0/0|13/0 · 6/0|0/0/0/0 · 0/0/0/0|58/225/6370 · 27/227/5575|
|T305|46/14/14/14/0/14 · 0/0/0/0/0/0|0/0/8/4/0/0/8 · 0/0/8/0/0/6/14|5/7 · 6/8|11/11/0/0 · 20/20/0/0|35/230/7335 · 54/259/2652|

* T301 两票旧轴均发布，T305 的 14 票均过期。即使不计 14 票，仍有
  大量过期发生在别处，不能将整轮退化归因于该分支。保留失败并限制在诊断
  配置，不推广旧轴策略。队列发布、原生装载、退休、Host 取回各 2065，
  credit 最终每端 2，RX 水位 1。无内容错、乱序、重复或溢出。消费过期 0。
  T301 的 sink 跳过一格另计。2065 至准入 2049 的差 16 包含原生入口前
  差 1（UNKNOWN）、关口挡回 11 和停时取消 4，单个原生错误不能按数量
  反推缺失身份。总补零无法由源数直接相减推断。
* G305 首段 12 笔准入迟到中 9 笔首次无提示。E19、26、57 真实排队
  1893、1857、2010 µs，取队只剩 143、177、14 µs。G301 首段 13 笔
  全为首次无提示。首次被挡发生在目标前，不证明后来仍有可用执行余量。
  T305 两段 41/48 取队时已过目标。31 个拒读时钟区间覆盖了等待内的目标，
  未证明这 31 笔都由读钟造成。跨相邻轮迟到各 4、9、4、20，合计 37，
  原前缀中只有 4 笔可完整拆解先前任务退出、重投及取队，不能外推。
* G305 的首段 40 次 POST EARLY 按旧时间线与 D2g 的严格限制核对，唯一
  可能提前的第 4 票已发布。重启有 78 次，旧证据仅能约束直接挽回为
  0～29 笔，尚无已证增益。令下一候选实测能否利用上一组已交付的时间，
  并保留跨轮等待最长的原生通知与先前执行阶段。两项会一起改变执行布局，
  不按单一因果解释。保留 FASTPOLL 作为较优对照。
* 在仓库根目录取 A=artifacts/ws63-audio、D=$A/relay-oldturn-20261229/g305-review。
  `python3 -IB "$D/check.py" "$A"` 对照 summary.json，
  `python3 -IB "$D/eval_gap.py" "$A/control-relay-oldturn-g305-20261229-r1"`
  对照 d2f.json。原件与从 Git 导出的源码摘要匹配。

沿用 pair_delivery、pair_counts、turn_counts 和前文命令，保留独立严格结果。
在 artifacts/ws63-audio/relay-oldturn-20261229 内对 305 和 301 分别运行
`python3 -IB post-gap.py 305 <对应控制目录清单摘要>`，将脚本替为 check-axis.py
及 job-phases.py 同样复算。另执行 `python3 -IB rejection-sums.py`、
`python3 -IB review-barriers.py`，按同名 JSON 对照。各目录内执行
`sha256sum -c SHA256SUMS`。有限墙钟样本含抢占，不作为全程上界。
未操作方格、309 或 E310，未校准端到端时钟，未用这些短测验证空口逐包
身份、99.9%、普通 SLE、安全恢复和长测。

|记录|SHA256SUMS 的 SHA-256|
|---|---|
|relay-oldturn-g305-20261229|adba24cb3b433851e8dcf0e2b0a41e8b8a983820cec928c5de428707a820e1df|
|control-relay-oldturn-g305-20261229-r1|a6bf83a1749ba7fd2c31e4a714ec84d88e29289c6e829e0a1f12f45085b5b288|
|relay-oldturn-g301-20261229|544505a8d993785cc45d8acc5be53de1d9fcfd13a1dd5e86be29eefbe6228b61|
|control-relay-oldturn-g301-20261229-r1|2a4bf6a1f3acdd84c4d3408b24ec91ee71e6ec34438aa2e7a9b6f861cafd3bdf|
|relay-oldturn-20261229|67837e62cf1dba83c3759147af4cf15dd87889c296bfb8e56788ee5518af7c7b|

### RXGAP D2g，2026-12-29，原生队首跨轮取证与相邻已交付组后的 G 预约

源码 eba1e6ed311a77732a4c46a41395be56d0ce43a4，含 708373d6b 的跨轮观测。
沿用 OLDTURN 固件条件和两次 START。保留旧失败，不将处理范围、观测成本
和机器码布局一起变化的结果归为某个单一原因。

* 第一个观察点为原生入队。当前轮次和上一轮次交替保存原有阶段时间线。
  每次 START 对跨相邻活动任务轮且最终准入迟到的队首计数，并选取 FIFO
  等待最长的第一笔。以通知及取队的 post、token、父连接、流及时间核对。
  从入队处到上次退出，最多留后六个标记，另报超出数以及原始 32 点历史截断。
  和同票发送目标、选择及提交结果关联。旧轮未经过 TX、缺痕迹及无迟到分开。
  仅在 Host 侧补存，退休输出。不在 IRQ 执行应用或格式化。前缀留样、最长
  样本和总体指标按各自范围报告。墙钟不能直接拆成连续 CPU 或中断耗时。
* 原有 PUBLIC 前后接管入口不变。仅在 G、PUBLIC 后、原计划判 EARLY、
  无更新且在原 START 锚点时检查已准备的票。必须有上一组真实派发、同父链
  同流及原生代次、有效 PCM 收到并归还、组序相邻、无待领取 FIFO 或持有帧。
  在原始投影及前组实测投影两者下都留出 3750 µs，保护最新可发布时刻和
  RX 准入与消费余量。实际票仍走原有授权、实时选组、安全及发布。两轴不符、
  抢占越限或回调后状态不符不获特权。T 不获得该预约。
* 保留 TURN、UPDATE_TURN 账和首次让行。新增 TURN_GAP 和 GAP_BARRIER
  按 START 核对检查通过、绑定、发布、过期、其他及八项拒绝。
  只有实际通过的票才算命中。以 TX 总过期、跳格、FIFO 等待与准入迟到、
  派发与应用回调偏差、双向正式有效交付、实际消费和清退共同判断。

G305／T301 后 G301／T305，各一次，零重试。保持 FT2、Polar、4 MHz、
MCS、导频、时隙、BN 及原重传、双向加密 MIC 和正常鉴权。320 B/10 ms、
60 ms 缓存、r1、2 ms、3750 µs 判定、两份 credit 均不变。每方向两段
各名义 300 格，实际跨度、生成、跳格需从板端重新核对。观察 60 s。
保留 TURN、AUTHPLAY、TAILPLAY、FASTPOLL、OLDTURN 的过期、补零、RX 晚、回调、消费、取消及资源判据。
不得借减少源格、转移丢弃或改变严格读者来判改善。若身份、备份、恢复、
实装回读或安全退场有疑点立即停止，质量 FAIL 单独留存，不加跑次。
无 309、方格或 RF 设备操作。

主机证据 relay-rxgap-host-20261229。隔离两次定向 9/9、17/17，整套 Clang
ASan/UBSan 2178/2178。覆盖正式原生 FIFO、周期、应用回调与数字消费的 C 路径，
时钟、Controller、加密和退休为夹具。relay_radio 共 79 项测试，OLDTURN
左右两臂 turn_counts 结果逐字节不变。清单
b7ff2cc7276385533aa338ed33bda6437b5b5cca42468146a4e2dc4d7c81917b。

构建 relay-rxgap-sdk-20261229，沿用 86 项 argv。审计可写 SRAM 输入段
180656 B，增 1548 B。控制入口 416 B、选定最长路径 2992 B。新增
reserve_gap 96 B、fifo_cross 48 B、rx_prior 80 B，非所有路径的同时峰值。
linked-gap.py 首次把 T 端 0x252fb4 字节当跳转，超出 0x252636 起长 304 B 的
函数，且反汇编目标寄存器为 s0。保留首版和错误。linked-paths.py 按实际
ELF 的 FUNC 范围与调用指令核对两端活路径，通知史仅由 fifo_cross 查询，
cross_report 只从退休报告调用。清单
958fbe78f66c0ab13f60628067d9cbea14cfc318476dec332b3e6760dfbe2a35。

* build-host-relay-rxgap-node1-20261229。G 签名 1814784 B
  964b01949cdd2c1e89fc08d616a42b10ee56bb229b78e26d71a0f0908aed5890。
  FF 补齐 6101febad7aa79149371f364cb168f7a4d157c2289b81dc90afbfe63fc70c4ce。
* build-host-relay-rxgap-node2-20261229。T 签名 1814976 B
  5ab1882437aca3980dd0e0743088cf5386f8d73d483d731cf6e4eaa12e0fd631。
  FF 补齐 cc71b615b4b16e0af33fce67493bcd01700ab708a9e958aa4bef048304113836。
* 两板 [0x230000,0x3ec000)。新增两个 4 KiB 扇区 [0x3ea000,0x3ec000)
  每板全区读回加独立段二读，对各自出厂原像、前次实装及恢复包。写后整区
  1818624 B 逐字节核对。relay-rxgap-20261229 的 G305 计划
  8dab60816b5da8f264666de1a092fe84f806144aa3219f02c6ff38b6758228dc。
  仅首臂安全退场后用同一候选换向。

### RXGAP 双角色实板，2026-12-29

源码 eba1e6ed3，冻结 d12c2d794。G305 后 G301，各一次，换向计划
9c9e789ed7a32c4009be978e31eebf20f518568f1e1d506951c7e3164175df9b。
本次应用扩至 [0x230000,0x3ec000)，未触及上限 0x470000。增加的两扇区
[0x3ea000,0x3ec000) 逐板双读，与各自 4 MiB 原像相符。新增范围 SHA-256
均为 7d2c7ac4888bfd75cd5f56e8d61f69595121183afc81556c876732fd3782c62f。
逐板恢复材料、实际签名镜像与擦除填充核对，换向前再次检查上轮常驻应用。

以下按发送端分段。每个跨度为该段本地首末次生成完成差（µs），未把观察窗
计入源时长。准入从真实周期提交起算，派发分母再扣准入拒绝和派发前取消。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2990199|299/1|61/0|238|25/238|1/210|209/209|0/91|
|同上|2|2990273|300/0|23/0|277|4/277|0/273|273/273|0/27|
|T301|1|3000169|288/13|80/1|207|14/204|0/190|190/190|0/108|
|同上|2|3039962|302/3|6/0|296|0/292|0/292|292/292|0/9|
|G301|1|2989985|298/2|118/1|179|9/179|1/169|168/168|0/132|
|同上|2|2990653|300/0|80/0|220|12/220|0/207|207/207|0/93|
|T305|1|3019913|301/2|29/0|272|10/268|3/258|255/255|0/43|
|同上|2|3029949|302/2|20/1|281|0/277|0/277|277/277|0/21|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒另见 first_late。
接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量按上界读取，分界
250、500、1000、2000 µs。FIFO 等待另有 3000 µs 分界。ACTIVE 只列同轮和
相邻轮，未计无活动接收通知。无提示为两次 START 中检查的次数，可能重复查头。
末列为最长 FIFO 等待和最长本地消费时间（µs）。未校准到发送端。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|84/22/4/12|0/286/269/17|55/3/46/380/31|0/1/421/62/8/4|414/10|23/0|3376/65776|
|T301|86/32/9/23|0/143/123/20|40/47/2/382/32|0/0/297/179/9/30|345/22|6/0|6794/68871|
|G301|198/56/20/43|1/218/173/46|102/3/75/206/13|0/3/442/96/4/0|410/15|12/0|2388/66506|
|T305|49/23/8/7|1/167/139/29|36/47/1/330/139|0/0/219/150/16/14|265/28|10/0|5146/64700|

四端 TX 第一越限按入口、读钟、选组、输入进入、输入返回、锁内、资格、复制后、发布依次为
133、41、85、59、39、4、0、8、38。另有 native_enter 10。PUBLIC 前后绑定 2、814，发布 704，过期 112，其他 0，
异组 0，未决 0。全部 1970 次原生接受中，退休结果 UNCONFIRMED 1970。
相对上版 TX 过期 311/2376（13.09%） → 417/2390（17.45%），跳格 39 → 23，
实际接收准入迟 103/2049 → 74/1955，派发迟 6 → 5。
正式有效 1940/2376（81.65%） → 1871/2390（78.28%），消费 1871，补零 524。
已进入正式回调的样本中，291 次回调入口达到或超过本地交付目标加 2 ms，
按此分开计的线内回调为 1580/2390。该线为本地工程门槛，
派发检查、进入回调、数字消费是不同边界，均未用异端时钟直接求差。
本机 G305、T301、G301、T305 依次发送过期 84/599、86/590、198/598、49/603，
接收准入迟到 14/496、29/515、10/545、21/399，收到对端有效 PCM 482/590、482/599、532/603、375/598。
按板端 CYCLE，坏帧 0，重复 0，回调前后取消 0、0。

两次 START 结束都经过 STOP，通道留用、重启、最后 RELEASE、两侧清退
和 CPU 运行状态复核通过。签名应用加填充 1818624 B 逐字节相符。
每端结束时 credit 2，TX/RX 池、冻结额度、待处理任务、退休占用、退休溢出
均 0。两臂整体验收均为 **FAIL**。G305/T301 正式 964/1189，换向为
907/1201。两臂均低于 D2e FASTPOLL，不能将部分改善当作整体进步。

接收侧原生描述符错误、缺 DONE、队列溢出、乱序均为 0。按发端到收端，
1970 次装载中，关口拒绝 11、接收停止取消 4、周期准入尝试 1955。
周期层 74 次迟到、5 次时钟相关拒绝、5 次迟派发，余 1871 次正式回调。
原生 FIFO 入队后最高占用仅 1。准入迟到 74 次中 61 次取队时已经晚，
13 次取队后才迟。投影区间尚缺物理校准。下表按接收本机，
“同/跨”为同一和相邻活动 Host 轮，左右两项分别为两个 START。
取时晚等按迟到帧计，相邻提示按检查计，见 turn-g*.json 的分母。

|本机|描述符/错/缺DONE|交接/关口挡回/拷贝|停/准入拒/准入收|AUTH备/取|AUTH播查/用/开|TAIL播查/用/开|同迟/同数/跨迟/跨数/其他迟|取时晚/取后晚/无目标|相邻提示|
|---|---|---|---|---|---|---|---|---|---|
|G305|643/0/0|503/5/498|2/14/482|148/116|137/116/116|10/5/5|6/164/8/9/0 · 0/250/0/1/0|12/2/0 · 0/0/0|4/14/7 · 0/0/0|
|T301|643/0/0|515/0/515|0/32/483|97/64|83/64/64|2/2/2|16/167/4/9/5 · 3/178/1/13/0|24/1/0 · 4/0/0|12/2/3 · 0/0/0|
|G301|644/0/0|553/6/547|2/10/535|282/238|255/236/236|2/2/2|4/195/6/11/0 · 0/215/0/4/0|4/6/0 · 0/0/0|8/51/35 · 0/0/0|
|T305|644/0/0|399/0/399|0/23/376|73/46|47/33/33|12/8/8|6/121/2/8/1 · 6/144/4/20/2|7/2/0 · 10/2/0|4/2/7 · 0/0/0|

下表每项左／右为两次 START，按本机。更新等待包含 G。通过 T 旧轴检查的
次数再分为急迫、绑票、发布及过期。首次受挡后迟到按持有到期、持有将到、
播放到期、无提示、提示已过期、播放将到、其余依次列出。早晚仅计有首次
让行记录的迟到，以第一次观察和本次交付目标比较。span 按保留样本、拒读
区间跨过目标的迟到、其他合格区间和未归类项列出。回调偏差在本机度量。

|本机|等待/合格/急迫/绑定/发/过期|六种首次让行迟到及其余|早/晚|span|线外/正式/最大偏差 µs|
|---|---|---|---|---|---|
|T301|43/13/6/6/3/3 · 0/0/0/0/0/0|0/0/7/1/0/0/17 · 0/0/1/0/0/0/3|2/6 · 0/1|8/5/0/3 · 1/1/0/0|6/209/2413 · 9/273/2265|
|G305|51/0/0/0/0/0 · 0/0/0/0/0/0|0/0/1/13/0/0/0 · 0/0/0/0/0/0/0|13/1 · 0/0|0/0/0/0 · 0/0/0/0|45/190/4368 · 60/292/2260|
|G301|43/0/0/0/0/0 · 0/0/0/0/0/0|0/0/0/8/0/0/2 · 0/0/0/0/0/0/0|8/0 · 0/0|0/0/0/0 · 0/0/0/0|45/255/4522 · 43/277/2831|
|T305|28/10/7/7/1/6 · 0/0/0/0/0/0|0/0/1/3/0/0/5 · 0/0/0/0/0/5/7|3/1 · 5/0|6/5/0/1 · 8/7/0/1|36/168/4281 · 47/207/2457|

G 端新增预约在第二段满足全部保护时发布 44/44 和 25/25，未证明这些票
在原路径必然丢失。首段两个 G 合计 58 次止于身份检查，含非相邻组等
不同可能性。两次更新回相后原锚点仍不同。原图与实际安装、事件、组和
回调对齐后再试接管。表内计数为原 TURN 的子集。拒因为身份、相邻、
交付、持有、投影、其他工作、时效和余量。前置未分仅指 G 上未进入
上述细分的 EARLY。T 不使用这条预约。

|本板/流|检查通过/绑定/发布/过期/其他|八项拒因|前置未分|相邻跨轮准入迟|最长等待 µs|
|---|---|---|---|---|---|
|T301/1|0/0/0/0/0|0/0/0/0/0/0/0/0|—|4|6794|
|T301/2|0/0/0/0/0|0/0/0/0/0/0/0/0|—|1|5384|
|G305/1|0/0/0/0/0|45/0/0/0/0/0/0/0|1|8|3193|
|G305/2|44/44/44/0/0|0/1/0/0/0/0/0/5|0|0|0|
|G301/1|0/0/0/0/0|13/0/0/0/0/0/0/0|0|6|2326|
|G301/2|25/25/25/0/0|0/3/0/0/0/0/0/8|0|0|0|
|T305/1|0/0/0/0/0|0/0/0/0/0/0/0/0|—|2|4594|
|T305/2|0/0/0/0/0|0/0/0/0/0/0/0/0|—|4|2715|

每流选最长一笔相邻活动轮迟到。入队、取队均按同一板通知身份核对，
不跨端减时间。四段等待各为入队到旧轮退出、退出到预约、预约到进轮、
进轮到取队。阶段·µs 只列入队后的墙钟，9 为 PUBLIC，12 为源，20 为
TX 完成，21 为 RADIO，22 为周期。上一轮无标记不推断没有其它 TX。
结果 −8 是本机超时。只对这些选中的队首给出完整因果时序。

|本板/流|组|通知/取队 post/阶段|四段等待 µs|旧轮阶段·µs|未归属尾段|首次让行|入队/取队/准入余量 µs|旧源格/票/关联|位置/预期组/获组/实际组/结果|
|---|---|---|---|---|---|---|---|---|---|
|T301/1|192|725/726/9|6231/72/275/216|9·4804 10·108 12·245 13·1074|0|sink_due|2424/-4370/-5464|0/0/0|—|
|T301/2|578|1141/1142/12|4659/217/279/229|12·4659|0|sink_due|2414/-2970/-3871|248/535/1|2/578/1/578/-8|
|G305/1|297|567/568/20|2254/117/526/296|20·626 21·20 22·355 9·441 10·102 12·195 13·515|0|no_hint|2009/-1184/-1622|0/0/0|—|
|G301/1|53|251/252/22|1723/132/271/200|22·645 9·315 10·108 12·330 13·325|0|no_hint|2006/-320/-994|0/0/0|—|
|T305/1|189|768/769/12|3956/173/263/202|12·3956|0|sink_due|2394/-2200/-2637|171/171/1|2/189/1/189/-8|
|T305/2|421|1070/1071/22|2170/122/239/184|22·882 9·293 10·226 12·209 13·560|0|sink_soon|2521/-194/-625|0/0/0|—|

G305 E297 入队后 874 µs 已见头，距投影目标尚有 1135 µs，
G301 E53 的对应数为 512 和 1494 µs。此时缺顺序提示，不能据此认定
仍能在保护播放的前提下提前取队。T301 E192 的 PUBLIC 段占 4804 µs，
T301 E578 与 T305 E189 均见旧轮在源阶段的过期票。不能用 6 笔替代
全部 74 笔。T 侧旧轴 13 票只发布 4 票。PUBLIC 前 2 次实际绑定都发布，
零命中已非普遍现象，规模不足。G301 两段合计 198 次过期，56 次到入口
已晚。第二段仍过期 80 次，不能只查更新期间。下一步 P1 先按已完成的
正式更新复核回相，继续缩短已准备帧至发布、原生 FIFO 至准入的实际路径。

严格原始双臂判据及独立读者结果都保留。两份附加复算首稿曾假定忙为 0，
见 check-axis-original.py、axis-original.err、rejection-sums-original.py 和
rejection-original.err。三笔 BUSY 独立于过期，按每流核对其与未分组数，
不推测票号。时轴下界同时扣掉忙和陈旧。补充计算不改完整验收或原始输入。

沿用 pair_delivery、pair_counts、turn_counts 和前文命令，保留独立严格结果。
在 artifacts/ws63-audio/relay-rxgap-20261229 内对 305 和 301 分别运行
`python3 -IB post-gap.py 305 <对应控制目录清单摘要>`，将脚本替为 check-axis.py
及 job-phases.py 同样复算。另执行 `python3 -IB rejection-sums.py`、
`python3 -IB review-barriers.py`，按同名 JSON 对照。各目录内执行
`sha256sum -c SHA256SUMS`。有限墙钟样本含抢占，不作为全程上界。
未操作方格、309 或 E310，未校准端到端时钟，未用这些短测验证空口逐包
身份、99.9%、普通 SLE、安全恢复和长测。

|记录|SHA256SUMS 的 SHA-256|
|---|---|
|relay-rxgap-g305-20261229|796f8ae75e06a136e99bddeceb09542b464cdb1eb796004953c7a9e5c7b3cac2|
|control-relay-rxgap-g305-20261229-r1|df7af892643b8763456d00df1272200e33beeb8949eea2b827488ef18f56a213|
|relay-rxgap-g301-20261229|c9b9343e8cae032d866ca65a47af69b09d152ac8d1eda67e90663010965c2d7e|
|control-relay-rxgap-g301-20261229-r1|d19b8668c19b68503c57f120afa6534fc6d621aa736d137f9193adf8e6b17896|
|relay-rxgap-20261229|d6ae682a4e01e4a179e852170fcd82f6344cb6263e6ab45ff2e822d59c9db340|

### REJOIN D2h，2026-12-29，正式更新后的 G 同轴预约

源码 181ba0291384eca61781563796b22ce27ac523be。复用 RXGAP 正式入口与 G 端
PUBLIC 后的单票检查。两次正常业务更新均已完成，当前活动成员、密钥代次、
安装、实际提交修订和原生读回、更新后有效无线观察与正式回调一并核对。
以完整组号核对同一 START 的前序交付。仅在 30 位时基回相且建立参数除
instant 外相同，才以原 START 投影与相邻实测投影中更保守的一条限制准备
余量。已释放的排程租约只用在役期间的读回记录。使用现有时间线核对活通道，
不凭历史读回自行发布。仍需原 STOP、持有、播放、FIFO、实时选组和发布检查。
T 及第二次 START 不借用第一段的更新证据。TURN_REJOIN 单列 TURN_GAP 子集。
首轮先判断是否有实际命中、发送余量、准入等待、TX 过期及双向正式交付。
不能凭相同周期、调试计数或一次本地提交认定对端已接收。

G305／T301 后 G301／T305，各一次，零重试。保持 FT2、Polar、4 MHz、
MCS、导频、时隙、BN 及原重传、双向加密 MIC 和正常鉴权。320 B/10 ms、
60 ms 缓存、r1、2 ms、3750 µs 判定、两份 credit 均不变。每方向两段
各名义 300 格，实际跨度、生成、跳格需从板端重新核对。观察 60 s。
保留 TURN、AUTHPLAY、TAILPLAY、FASTPOLL、OLDTURN、RXGAP 的过期、补零、RX 晚、回调、消费、取消及资源判据。
不得借减少源格、转移丢弃或改变严格读者来判改善。若身份、备份、恢复、
实装回读或安全退场有疑点立即停止，质量 FAIL 单独留存，不加跑次。
无 309、方格或 RF 设备操作。

主机 Clang ASan/UBSan 2178/2178。更新前端用实际两次事务及隔离反例，
时钟、Controller 和加密为夹具。relay_radio 82 项通过，新读者对 RXGAP 两臂
turn_counts 输出与封存结果逐字节一致。relay-rejoin-host-20261229 清单
f3852b89fb85c83fa7b566de52ddcaba5ff9139a7ba87a65958fbef08c8d745b。
两个 SDK 角色构建、最终 ELF 调用与输入核对通过。继承脚本首轮因前版本
工具清单 1001 项与实际 1005 项不符、栈脚本多条 expect 赋值而拒绝。
保留 prior-count、previous-selected 及错误。核对新增四个工具、逐项应用
Git 内容和栈帧差量后重验通过。静态 SRAM 输入 187664 B、可写 180680 B，
各增 24 B。reserve_gap 入口 112 B，新增 rejoined 入口 64 B。
所选最大路径 2992 B，未覆盖全部 ROM 和中断路径。relay-rejoin-sdk-20261229
清单 10bec747bf0f0d15004e2da59c5f2c9d9be853946b3b32639ea40ced56442447。

* build-host-relay-rejoin-node1-20261229。G 签名 1816128 B
  a31363abdc3cf7db54d75b4261a487339ff9ce9f20e0160b5ad6da5705f1c981。
  FF 补齐 502594251f6a9668ddb75b3261c475112b22dca035c506da8350de2b937874bd。
* build-host-relay-rejoin-node2-20261229。T 签名 1816320 B
  105d429d28a073f51b059106a2b283eb48f2c497115e02aee2593b6697dc863f。
  FF 补齐 d2320a7914181f95a486e11ccb0155c17c444c08cb5a4dbdbd94175526116f57。
* 计划沿用已备份的 [0x230000,0x3ec000)，对前轮实际应用和恢复包，
  写后整段 1818624 B 逐字节比对。未增加扇区。relay-rejoin-20261229 首臂
  ed6d5cfe1d412c0e614869dc13448898170d57c26d650e7edb010d4552e5f34a。
  首臂安全退场后才用同一候选换向。

### REJOIN 双角色实板，2026-12-30

源码 181ba0291，冻结 a5218430b，过期维护窗续期入口 931595d0。G305／T301
首臂在先，G301／T305 换向计划
af956f12d5590314bd4ab0e85d806f68f8df6492299ad86a418960d1d8eedbe5。
两臂均沿用 [0x230000,0x3ec000)，无新增扇区，写后四次 1818624 B 整区逐字节一致。
换向臂完成双板安装与 ready 静止核验后跨过原 1 小时维护时限：先原样封存
ready 清单 8828ed6f2b6aa3b7c214e72fbdc4d4c3b23aa2e2485dc93b9dbf08110522575b，
再由 `handoff.renew_ready` 在新时基下顺序执行两板运行态 AP1 整区、分区、尾页和
启动计数（均为 26，隔夜零复位）重读比对，回执摘要
f93f9c6ecf1a4dfcbea5977185d1b0ff04eae64faa94be20c2db259f0a22fe5f，免重刷完成
单轮 60 s 配对采集与正常退场。

两臂均完成两次 START、STOP 保留通道、再 START、最终 RELEASE 与退场静止快照，
`worker_pending`、`frozen_credits`、`retired_used`、`retired_dropped` 各为 0，CPU 已恢复。
两臂质量均为 **FAIL**。首臂 T301 第一段出现 2 帧正式交付后播放过期（正式 151、
消费 149），严格重启生命周期未通过，`turn_counts` 按既定门禁返回无完整双段样本，
由 `partial.py` 绑定 `counts-g305.json` 汇总服务计数；换向臂 G301 复位前有 77 B
`SYS INFO` 单行，`pair_delivery` 与 `pair_counts` 保留原判拒绝，`turn_counts`
核对孤板同字面空闲行后独立通过。

以下按发送端分段。每个跨度为该段本地首末次生成完成差（µs），未把观察窗
计入源时长。准入从真实周期提交起算，派发分母再扣准入拒绝、时钟拒绝和派发前取消。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2990255|294/6|114/0|180|28/180|0/151|151/149|2/142|
|同上|2|2990010|300/0|88/0|212|6/212|1/205|204/204|0/91|
|T301|1|3020197|287/16|51/0|236|13/232|1/219|218/218|0/79|
|同上|2|3000086|298/3|18/0|280|0/276|0/276|276/276|0/21|
|G301|1|2989991|296/4|90/0|206|21/204|0/178|178/178|0/119|
|同上|2|2989939|300/0|91/0|209|1/209|0/208|208/208|0/90|
|T305|1|2999980|296/5|90/1|205|14/203|0/189|189/189|0/105|
|同上|2|3050041|306/0|7/0|299|0/295|0/295|295/295|0/7|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒见 `rejection-sums.json`。
接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量分界 250、500、1000、
2000 µs，FIFO 等待另有 3000 µs 分界。末列为最长 FIFO 等待和最长本地消费时间（µs）。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|202/72/30/39|8/221/173/56|72/3/72/225/20|0/0/383/121/3/1|366/18|15/0|3023/69235|
|T301|69/33/14/7|2/151/109/44|40/42/5/330/99|0/0/235/119/8/30|281/20|10/0|6597/69369|
|G301|181/60/28/30|2/193/146/49|92/1/54/258/10|0/0/394/93/10/1|385/20|29/0|3488/67437|
|T305|97/53/17/9|9/138/112/35|35/47/0/320/102|0/0/243/141/4/25|310/17|20/0|5945/68413|

四端合计生成 2377、跳格 34。TX 过期 549（23.10%），另 T305 首段 `select_busy` 1。
第一越限按入口、读钟、选组余项、输入进入、输入返回、原生进入、复制后、发布依次为
218、89、85、80、32、10、11、24（锁内与资格均 0）。PUBLIC 前后绑定 21、703，
发布 540，过期 184，其他、异组和未决均 0。全部 1827 次原生接受中，装载、退休、
取回均闭合且全为 `UNCONFIRMED`。接收侧 1811 次周期准入尝试中，准入迟 83、时钟相关
拒绝 7（G305→T301 各段 1，G301→T305 首段 5）、迟派发 2，正式有效回调
1719/2377（72.32%，首臂 849/1179、换向 870/1198），实际消费 1717，补零 654。
已进入正式回调的样本中，242 次回调入口达到或超过本地交付目标加 2 ms，线内回调
1477/2377。按板端 `CYCLE`，坏帧、重复、乱序及回调前后取消均为 0。

* **更新后同轴预约核验与回锚结论**：`TURN_REJOIN` 在 G305 首段命中并发布 2/2 票
  （第二段 `TURN_GAP` 15/15），在 G301 首段命中并发布 6/6 票（第二段 `TURN_GAP`
  8/8），证明两次业务更新完成与回相身份核对可安全接通；T301、T305 首段旧轴
  `UPDATE_TURN` 分别绑定 4、8 票并发布 1、6 票。但与 `D2e FASTPOLL`（正式
  2149/2404 = 89.39%，TX 过期 191）及 `D2g RXGAP`（1871/2390 = 78.28%，过期
  417）相比，连续三版边缘接管与逐轮跨轮观测使单轮 Host 墙钟维持在 6.1～7.1 ms
  高位，G305 与 G301 第二段无更新稳态下仍分别过期 88/300 和 91/300。
* `OLDTURN`、`RXGAP`、`REJOIN` 留作已封存诊断证据，不推广为生产默认路径。
  下一轮 P1 回锚 `D2e FASTPOLL`（`f44bb1764`）纯净基线，单变量推进按无线组事件
  反推源唤醒相位及缩短单轮 Host 不可服务段。

在 `artifacts/ws63-audio/relay-rejoin-20261229` 内可运行 `partial.py 305`、
`post-gap.py`、`check-axis.py`、`job-phases.py`、`rejection-sums.py` 与
`review-barriers.py` 对照同名 JSON，并在五个封存目录分别执行
`sha256sum -c SHA256SUMS`。未操作方格、309 或 E310，无端到端校时或 RF 结论。

|记录|SHA256SUMS 的 SHA-256|
|---|---|
|relay-rejoin-g305-20261229|3c8674b62602d5f8324c480235e2e5d327a777ed1fabd95240ab48d3d7634aa9|
|control-relay-rejoin-g305-20261229-r1|157ef90529d13b5db2c0a3a458c5c7d044ff96a9b8e062c03ec607e0d2a9e4c9|
|relay-rejoin-g301-20261229|4ac384dc184db94697297e87433690cec0e5edf657f84316adbdc529756c211c|
|control-relay-rejoin-g301-20261229-r1|956febc29342894bbdda8844897627afe8e6b5ed28b90815092e3e95f7fbabf2|
|relay-rejoin-20261229|30076693318a99b4a0b05c64470ff885669922ba387e4af71e1288c263655ada|

### REANCHOR 实时重构候选冻结，2026-12-30

基于 `D2e FASTPOLL` 回锚基线，在 `4c3089f83779583e507bd15feb574114fb7cb023` 参考 Hi3372 `PH01/RS02` 实时机制完成三项重构：
1. 将 `OLDTURN`、`RXGAP`、`REJOIN` 与 `RX_PRIOR` 默认诊断膨胀收归显式开关，在默认固件中剔除其结构占用与冷输出；将 `SOURCE_HANDOFF` 让行点移至 `pcm_source_after_auth` 之后、`WS63_STAGE_CHANNEL` 之前，使认证后 `AUTH_PLAY` 领跑的 TX 提交同样拆分后续 `CHANNEL/PUBLIC/CONTROL` 重活；并新增 `ws63_service_timing_turn_preload` 在当前已提交轴 `(open_after, close_through]` 开窗即允许已备妥的 scratch 帧提前装填 EM。
2. 在 `update_finished` 的 `ws63_native_iob_update_commit` 成功后立即调用 `ws63_service_timing_reanchor_turn`（并在 `audio_service_session_pcm_turn` 保留同代惰性补齐），自动把 `anchor_pdu/anchor_group/anchor_tick/after_us/through_us/first_rx_us` 重锚至新时轴，同时以 `ws63_service_update_quiet && !fault` 放开更新被动等待期对 `pcm_turn`、`rx_target_hint`、`AUTH_PLAY` 与 `TAIL_PLAY` 的误封锁。
3. 在 `ws63_service_channel_rx_checkpoint` 中，当 `sink <= at` 播放窗剩余余量仍大于 `3000 µs` 且原生 RX 队首存在有效紧迫 `r1` 目标（`target > at` 且 `admission <= at + 500 µs`）时，允许单条无回调 FIFO 快取先行完成，解除 `sink <= at` 与 `rx_head` 的互锁饥饿。

保持 4 MHz FT2 Polar、双向加密 MIC、正常鉴权、320 B/10 ms、60 ms 缓存、`r1`、2 ms、两份 credit、零 ISR 应用回调与 99.9% 门禁不变。Clang ASan/UBSan 2179/2179 通过（`host-relay-reanchor-asan-20261230` 清单 `9751b0133e5cd81602d230227d69629c4fd6897bb43406e6d75811248388ae98`），`relay_radio` 83 项与 `test_handoff` 17 项通过。双角色 SDK 静态审计通过（`relay-reanchor-sdk-20261230` 清单 `27abde866021a5a33f4e3fddb32b8b80d3259ba199789557714ea898549c8153`），静态 SRAM 输入 185876 B、可写 178892 B（较 `REJOIN` 缩减 1788 B），所选最大路径仍为 2992 B。

* `build-host-relay-reanchor-node1-20261230`：G 签名 1806272 B（扇区末 `0x3e9000`），`332577318d1c12ee650664ed6e089ae62bc3fc894419a0ed867785e032bc3e98`，FF 补齐 `b269295ddb99bbd5e06767b6c4aad81d2bf409d43ed151950258ed0010deca8e`。
* `build-host-relay-reanchor-node2-20261230`：T 签名 1806464 B（扇区末 `0x3ea000`），`54ffcc9e55ef5fb5a046298124e4b65c39f91098c84e0da04e1d1c69aea93cfb`，FF 补齐 `e9d29fea3ffd7da52f85bb7037b67332e0f9fdf5113bfbaf6bb67973cfb44265`。
* 首臂 `G305/T301` 计划摘要 `51c7b6fa29dc34cb61070e2ef59c4ad326d8b6de632d54ca8df6ef737ce12e26`，对前轮 `[0x230000,0x3ec000)` 全区回读与生成恢复包后分别写入 `[0x230000,0x3e9000)` 与 `[0x230000,0x3ea000)` 并校验未触及尾扇区保留；安全退场后换向执行 `G301/T305`，各单轮 60 s、零重试，不操作方格、309 或 E310。

### REANCHOR 双角色实板，2026-12-30

源码 `4c3089f83`，冻结 `6316cc63`。`G305/T301` 首臂计划 `51c7b6fa29dc34cb61070e2ef59c4ad326d8b6de632d54ca8df6ef737ce12e26` 在先，`G301/T305` 换向计划 `8c920f2b89d00ee563d0124b76ac9250d47d807de9b930e8101bc736b01e45fb` 在后。两臂对前轮 `[0x230000,0x3ec000)` 完整回读并生成恢复包后，按角色写入 `[0x230000,0x3e9000)`（1806336 B）与 `[0x230000,0x3ea000)`（1810432 B），写后应用全区及缩减保留尾扇区 `[end,0x3ec000)` 四次逐字节一致。两臂均在 1 小时维护时限内单轮 60 s 采集完成，零重试。

两臂均完成两次 `START`、`STOP` 保留通道、再 `START`、最终 `RELEASE` 与退场静止快照，`worker_pending`、`frozen_credits`、`retired_used`、`retired_dropped` 各为 0，CPU 已恢复。两臂无复位前额外串口前缀、无交付后播放过期，`pair_delivery`、`pair_counts`、`turn_counts` 三个严格读者在两臂全部直接通过（`rc=0`）。按 `≥99.9%` 正式按时有效交付门禁，两臂业务结论仍为 **FAIL**，但双向正式交付与消费刷新双 WS63 加密 4 MHz 历史最高基线。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2990063|297/3|20/1|276|1/276|1/275|274/274|0/26|
|同上|2|2990041|300/0|15/0|285|3/285|0/282|282/282|0/18|
|T301|1|3019789|303/0|36/0|267|4/261|2/257|255/255|0/44|
|同上|2|3030047|304/0|2/0|302|0/298|0/298|298/298|0/2|
|G301|1|2990193|296/4|34/0|262|10/262|0/252|252/252|0/47|
|同上|2|2990056|300/0|21/0|279|4/279|0/275|275/275|0/25|
|T305|1|3009991|299/3|20/0|279|2/275|2/273|271/271|0/27|
|同上|2|3030066|304/0|5/0|299|0/295|0/295|295/295|0/5|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒见 `rejection-sums.json`。接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量分界 250、500、1000、2000 µs，FIFO 等待另有 3000 µs 分界。末列为最长 FIFO 等待和最长本地消费时间（µs）。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|35/10/8/12|3/478/471/10|11/2/14/380/154|0/0/496/61/1/1|241/288|0/0|3061/67421|
|T301|38/9/14/7|12/489/495/6|14/22/2/368/163|0/0/387/169/4/1|160/274|0/0|4016/66281|
|G301|55/22/15/10|9/450/446/13|15/1/15/348/162|0/1/478/91/0/0|254/269|0/0|1956/68970|
|T305|25/14/3/3|14/446/455/5|13/22/2/383/158|0/0/381/144/5/11|209/239|0/0|5342/68450|

四端合计生成 2403、跳格 10。TX 过期由 `REJOIN` 的 549（23.10%）与 `FASTPOLL` 的 191（7.95%）进一步降至 **153（6.37%）**，另 G305 首段 `clock_sample` 1（`busy/stale` 均 0）。第一越限按入口、读钟、选组余项、输入进入、输入返回、复制后、发布依次为 55、40、32、16、6、1、3（原生进入、锁内与资格均 0）。开窗提前装填与运行期重锚使 `TX_TURN` 在 PUBLIC 前后共绑定 38 与 **1863** 票，成功发布 **1867/1901（98.21%）**，过期仅 34 票，其他、异组和未决均 0；发布余量 `>1000 µs` 占比达 **2116/2249（94.09%）**（其中 `>2000 µs` 637 票）。全部 2249 次原生接受中，装载、退休、取回均闭合且全为 `UNCONFIRMED`。接收侧 2231 次周期准入尝试中，无目标提示 `no_hint` 从 `REJOIN` 的 74 降至 **0（四端两段全 0/0）**，准入迟降至 **24（1.08%，T301 与 T305 第二段均为 0）**，时钟拒绝 0，迟派发 5，正式有效回调与实际消费同为 **2202/2403（91.64%，首臂 1109/1204 = 92.11%，换向 1093/1199 = 91.16%，其中 `T301→G305` 与 `T305→G301` 第二段分别达 298/304 = 98.03% 与 295/304 = 97.04%）**，交付后播放过期 0，补零 194。已进入正式回调的样本中，212 次回调入口达到或超过本地交付目标加 2 ms，线内回调 **1990/2403（82.81%）**。坏帧、重复、乱序及回调前后取消均为 0。

* **对照结论与下一单变量定位**：参考 Hi3372 `PH01/RS02` 的三项重构全部产生直接正向收益——运行期 `IOB_MEDIA_UPDATE` 提交即重锚彻底消除了首段更新后的 `no_hint`（`74 → 0`）；开窗提前装填与 `SOURCE_HANDOFF` 后移至 `pcm_source_after_auth` 之后将 `T` 端第二段稳态 TX 过期压至 `2/304` 与 `5/304`、单帧平均 `due→exit` 墙钟降至 `4.54～5.01 ms`；紧迫单条 RX 快取将 `G301` 全程最大 FIFO 等待压至 `1956 µs`。当前距 `99.9%` 剩余的 153 次 TX 过期中，`127/153（83.0%）` 集中于进入 `submit_window` 前的选窗阶段（`entry 55 + clock 40 + select_residual 32`），且 `G` 端稳态（第二段 15 与 21 次）高于 `T` 端（2 与 5 次），主因仍是源 10 ms 唤醒网格固定锚在首次 `START` 时刻而未像 Hi3372 `PH01` 那样锁定在父/子无线事件结束后的安静窗口起点，导致部分周期落入父链 ACB + Controller 优先级 1 任务的 `1.5～2.3 ms` 抢占带。下一轮以 `REANCHOR`（`4c3089f83`）为新 P1 基线，推进源唤醒相位向无线事件后安静窗对齐。

在 `artifacts/ws63-audio/relay-reanchor-20261230` 内可运行 `check-axis.py`、`job-phases.py`、`post-gap.py` 与 `rejection-sums.py` 对照同名 JSON，并在五个封存目录分别执行 `sha256sum -c SHA256SUMS`。未操作方格、309 或 E310，无端到端校时或 RF 结论。

|记录|SHA256SUMS 的 SHA-256|
|---|---|
|relay-reanchor-g305-20261230|40a6a78044bf4ede9a3f3076c9b1cc3c3c031f598bf2e5f5aa25ccd878c82a45|
|control-relay-reanchor-g305-20261230-r1|4639000935111c29e83b957044bf1c5dcc05e22bea8e7f6ad33c4ead2d14af9d|
|relay-reanchor-g301-20261230|219c3565d2df9df0468d2c06785dec2dc4e300e0404f6c88f1124e79341c867d|
|control-relay-reanchor-g301-20261230-r1|e95b2be3a08857bbc86ae710b54e57e410f38eebae6aa93ffeb03f08ff6b1394|
|relay-reanchor-20261230|088efd0d93984ad9c1c5ceea2de6ef71dc0b62fd7349dcc03b1edc0e6937abb0|

### QUIETLOCK 安静窗源唤醒锁相候选冻结，2026-12-30

基于 `D2i REANCHOR` 基线，在 `80ca246b137d8d11d4ac06861ec341c64e3326a7` 参考 Hi3372 `PH01/RS02` 将源唤醒与领取时轴锁定至父/子无线事件结束后的安静窗口：
1. 在 `ws63_service_timing_submit` 每次非跨界成功发布后由 `s->choice` 实时刷新 `s->turn` 无线锚点以消除跨百帧晶振累积漂移，新增 `ws63_service_timing_wake_due`（保持前 4 帧精确 `origin + ordinal * 10000` 原点契约，自第 4 帧起将源定时器唤醒对齐至当前无线事件 `open_after + 250 µs` 并限幅于 `[nominal, min(nominal + 1750 µs, tx_start)]`）与 `ws63_service_timing_window_open`（拦截 `now <= open_after + 62 µs` 的过早非边缘领取，防止 `receipt_candidate` 误落前一组触发 `entry_late`）。
2. 新增 `ws63_service_update_media_live` 与 `ws63_service_update_turn_ready`，在 `G/T` 两端 `IOB_MEDIA_UPDATE` 被动倒计时窗口内（保留单一旧轴交界组边界保护）放行 `turn_preload`、`AUTH_PLAY`、`TAIL_PLAY` 与 `rx_target_hint`。
3. 将 `source_clock_observe` 移出提交发布临界段，在 `ws63_service_channel_poll_rx_pre_tx` 中当存在真实待发槽（`c->tx[i].state == 1`）且当前组截止余量处于 `3250 µs` 紧迫区间时延后非紧迫 RX 预处理至 `poll_tx` 之后，并将每秒 4 KiB 栈水位扫描延后至 `audio_pcm_endpoint_rearm_after_flush`。

保持 4 MHz FT2 Polar、双向加密 MIC、正常鉴权、320 B/10 ms、60 ms 缓存、`r1`、2 ms、两份 credit、零 ISR 应用回调、绝对 10 ms 源时表与 99.9% 门禁不变。Clang ASan/UBSan 2180/2180 通过（`host-relay-quietlock-asan-20261230` 清单 `194d55a22db7d5d82df3eaf1f2d53c80428146490c7b0f8c4faadef4ae7c8719`），`relay_radio` 84 项与 `test_handoff` 17 项通过。双角色 SDK 静态审计通过（`relay-quietlock-sdk-20261230` 清单 `9e973838bd5838b5a912b629554502aa8c63e184f084cb060923055e92badbfe`），静态 SRAM 输入 185876 B、可写 178892 B（零增长），所选最大路径保持 2992 B。

* `build-host-relay-quietlock-node1-20261230`：G 签名 1809088 B（扇区末 `0x3ea000`），`5796edc743cf84dcf5a6fe9e3e675fbd1818556c2803596fa516ecee666824fe`，FF 补齐 `be2c46b6d512d000312d5afc2146c60def73934c0aecbd2de878f1a8563c94bb`。
* `build-host-relay-quietlock-node2-20261230`：T 签名 1809280 B（扇区末 `0x3ea000`），`d8581bebac7e13277178f45ba920e364705bb3fdba4ae7e303d2b55d1f23d202`，FF 补齐 `c2b9274dca669ff71fc559c5f79af588959282df683498c2c3746b201ef86580`。
* 首臂 `G305/T301` 计划摘要 `fb8dc486ea6633090ddf4c2e66aa458617f490f059ebc9f972ec1948180dc9b4`，对前轮 `[0x230000,0x3ec000)` 全区回读与生成恢复包后写入 `[0x230000,0x3ea000)`（1810432 B）并校验尾扇区 `[0x3ea000,0x3ec000)` 保留未变；安全退场后换向执行 `G301/T305`，各单轮 60 s、零重试，不操作方格、309 或 E310。

### QUIETLOCK 双角色实板，2026-12-30

源码 `80ca246b1`，冻结 `6303b14a1`。`G305/T301` 首臂计划 `fb8dc486ea6633090ddf4c2e66aa458617f490f059ebc9f972ec1948180dc9b4` 在先，`G301/T305` 换向计划 `6ca806d90d7df5b88231a3017c7f70c926acfa7988693cd1535265fe8e24a085` 在后。两臂对前轮 `[0x230000,0x3ec000)` 完整回读并生成恢复包后，按角色写入 `[0x230000,0x3ea000)`（1810432 B），写后应用全区及保留尾扇区 `[0x3ea000,0x3ec000)` 四次逐字节一致。两臂均在 1 小时维护时限内单轮 60 s 采集完成，零重试。

两臂均完成两次 `START`、`STOP` 保留通道、再 `START`、最终 `RELEASE` 与退场静止快照，`worker_pending`、`frozen_credits`、`retired_used`、`retired_dropped` 各为 0，CPU 已恢复。首臂 `pair_delivery`、`pair_counts`、`turn_counts` 全部 `rc=0` 直接通过；换向臂 `G301` 复位前有 77 B `SYS INFO` 空闲行，`pair_delivery` 与 `pair_counts` 保留原判拒绝，`turn_counts` 核对孤板同字面空闲行后 `rc=0` 独立通过。按 `≥99.9%` 正式按时有效交付门禁，两臂业务结论均为 **FAIL**。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2990069|298/2|29/0|269|7/268|0/261|261/261|0/39|
|同上|2|2990258|300/0|8/0|292|3/292|0/289|289/289|0/11|
|T301|1|3020158|297/6|69/0|228|0/223|0/223|223/223|0/76|
|同上|2|3039890|303/2|16/0|287|0/283|1/283|282/282|0/19|
|G301|1|2989951|299/1|34/0|265|4/265|0/261|261/261|0/39|
|同上|2|2989811|300/0|4/0|296|3/296|0/293|293/293|0/7|
|T305|1|3010015|297/5|72/0|225|4/221|0/217|217/217|0/79|
|同上|2|3039994|302/3|16/0|286|0/282|1/282|281/281|0/20|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒见 `rejection-sums.json`。接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量分界 250、500、1000、2000 µs，FIFO 等待另有 3000 µs 分界。末列为最长 FIFO 等待和最长本地消费时间（µs）。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|37/12/14/2|10/438/421/27|25/4/15/504/13|0/1/441/64/0/0|420/6|0/0|1482/67902|
|T301|85/32/14/5|8/372/321/59|71/103/8/308/25|0/0/156/394/1/9|190/120|0/0|6147/68862|
|G301|38/12/11/4|7/430/411/26|25/7/17/488/24|0/1/423/78/0/1|423/4|0/0|3416/67522|
|T305|88/35/10/9|5/363/316/52|72/56/4/326/53|0/0/269/285/0/7|289/124|0/0|5919/69132|

四端合计生成 2396、跳格 19。TX 过期共 248（10.35%），`clock_sample`、`select_busy`、`select_stale` 全部为 **0**。第一越限按入口、读钟、选组余项、输入进入、输入返回、原生进入、锁内、复制后、发布依次为 91、49、20、40、33、7、2、4、2（资格为 0）。`TX_TURN` 在 PUBLIC 前后共绑定 30 与 1603 票，成功发布 1469 票，过期 164 票，其他、异组和未决均 0。全部 2148 次原生接受中，装载、退休、取回均闭合且全为 `UNCONFIRMED`。接收侧 2130 次周期准入尝试中，`no_hint` 保持四端两段全 **0/0**，准入迟进一步降至 **21（0.99%，其中 `T301→G305` 全程 0/506、`T305→G301` 第二段 0/282）**，时钟拒绝 0，迟派发降至 **2**，正式有效回调与实际消费同为 **2107/2396（87.94%，首臂 1055/1198 = 88.06%，换向 1052/1198 = 87.81%）**，交付后播放过期 0，补零 290。已进入正式回调的样本中，497 次回调入口达到或超过本地交付目标加 2 ms，线内回调 1610/2396。坏帧、重复、乱序及回调前后取消均为 0。

* **角色非对称对照与精确物理归因**：
  1. **`G` 端（`role == 0`）大幅正向跃升**：安静窗源唤醒锁相与待发槽紧迫让行在两块物理板的 `G` 角色上高度一致复现——`G→T` 正式有效交付由 `REANCHOR` 的 `1083/1193（90.78%）` 提升至 **`1104/1197（92.23%）`**（其中 `G301→T305` 由 `527/596` 升至 **`554/599`，+27 帧**）；`G` 端第二段无更新稳态 TX 过期由 `15 + 21 = 36` 锐减 3 倍至 **`8 + 4 = 12`（`G305` 289/300 = 96.33%、`G301` 293/300 = 97.67% 正式消费，`G301` 第二段 TX 装载达 296/300 = 98.67%）**，`G305` 全程最大 RX FIFO 等待压至 **`1482 µs`**，且四端第二段稳态选窗过期（`entry + clock + select_residual`）合计仅 **16/1205（1.33%）**。
  2. **`T` 端（`role == 1`）回退的两项确定性根因**：`T→G` 过期增至 `85` 与 `88`（`before_copy` 由 `REANCHOR` 全网 22 激增至 82，其中 `T` 端占 **68**；`T` 首段 `entry` 占 **63**），根因明确由两处非对称改动触发：其一，首段两次 `IOB_MEDIA_UPDATE` 后 `T` 端新时轴 `open_after` 相对首次 `origin_us` 偏移约 `+1870 µs`，超出 `ws63_service_timing_wake_due` 的 `1750 µs` 位移上限，使第 82～302 组唤醒恰好卡在 `open_after` 之前并触发 `CYCLE_AUTH_CLAIM deferred` 与 `TURN_EDGE after.expired`（`T301/T305` 首段后半程新增约 50 次过期）；其二，`ws63_service_channel_poll_rx_pre_tx` 以 `3250 µs` 宽门限在 `T` 端跳过 `87%` 的 `PRE_TX_INGRESS`，将 `G→T` 入队 RX 留存至跨轮 `AUTH_PLAY`（`T` 端 `AUTH_PLAY` 消费由 18 升至 148、FIFO `[1000,2000)` 翻倍），把 `T` 端 `SM4-CCM` 加密（`input_enter → input_exit`）整体推入 `through_us - 970 µs` 处的**父链 ACB `IRQ 47` 抢占带**，直接制造 `T` 端 68 次 `before_copy` 过期。
  3. **结论与下一步**：`QUIETLOCK` 不取代 `D2i REANCHOR`（`4c3089f83`，`2202/2403 = 91.64%`）作为全网双角色最高基线，但已实证 `G` 端安静窗锁相可将稳态 TX 过期压至 `4/300`～`8/300`。下一轮在 `REANCHOR` 基线上仅保留实时刷新 `s->turn`、`G` 端安静窗锁相及放开更新后 `>1750 µs` 新时轴相位跟随，同时恢复 `T` 端未受阻的 `PRE_TX_INGRESS` 与被动更新静默门禁，并避开 `through_us - 1000 µs` 父链 ACB 事件抢占带以双向合并 `G`（97%+）与 `T`（98%+）稳态收益。

在 `artifacts/ws63-audio/relay-quietlock-20261230` 内可运行 `check-axis.py`、`job-phases.py`、`post-gap.py` 与 `rejection-sums.py` 对照同名 JSON，并在封存目录分别执行 `sha256sum -c SHA256SUMS`。未操作方格、309 或 E310，无端到端校时或 RF 结论。

|记录|SHA256SUMS 的 SHA-256|
|---|---|
|relay-quietlock-g305-20261230|686232458e5e0e0a06631b087a775079924e6bbee500b507d9c6cb664bbe03ee|
|control-relay-quietlock-g305-20261230-r1|45f729cf09ed217e2b64a99fcee6a1a35db854e7806e3f5b6c9e0cd81b6eed97|
|relay-quietlock-g301-20261230|d2c4de5a4440715efd87155685b069a2b7db7ff8148b2b50253971ed1e605d80|
|control-relay-quietlock-g301-20261230-r1|dd9997b37e084cbfeec5188ed8ccf11c0f6b7a4057fb990723f74cb7e00b4e08|
|relay-quietlock-20261230|b3167ea98a7d5a069884ae4abf0d58b2bdc8e50b23a4c048fe779664d5ebd351|

### PHASELOCK 角色门控收敛与跨更新跟相候选冻结，2026-12-30

基于 `D2j QUIETLOCK` 双角色实板定位的两项 `T` 端回退根因，在 `e59e4a404f21baaf16f7a683739d4f01d2ee76c9` 收敛安静窗锁相角色门控并放宽跨更新相位跟随范围：
1. 将 `ws63_service_timing_wake_due` 与 `audio_pcm_endpoint_prepare` 的安静窗跟随上限由 `1750 µs` 放宽至 `period_us - 3000 µs`（`7000 µs`），确保首段 `IOB_MEDIA_UPDATE` 后新时轴 `open_after` 发生 `+1870～+3500 µs` 偏移时 `T` 端仍对齐在 `open_after + 250 µs` 安静窗起点而非落入无线事件内部（若超出上限则回退 `nominal` 而非截断）；同时在 `audio_pcm_endpoint_produce` 中增加 `already_prepared` 护栏，禁止 Relay 线程在 `age >= 2500 µs` 时绕过 Host `window_open`/`pcm_turn` 抢提已备妥帧导致落入前一组触发 `entry_late`。
2. 在 `ws63_service_channel_poll_rx_pre_tx` 中将待发槽紧迫让行收敛为 `!s->role`（仅 `G` 端生效），恢复 `T` 端 100% 无阻塞 `PRE_TX_INGRESS`，消除跨轮 `AUTH_PLAY` 把 `T` 端 `SM4-CCM` 加密推入 `through_us - 970 µs` 父链 ACB `IRQ 47` 抢占带所致的 `before_copy` 过期。
3. 撤回 `ws63_service_update_media_live` 与 `ws63_service_update_turn_ready`，统一恢复 `ws63_service_update_quiet` 被动倒计时门禁，消除更新过渡期 `TURN_EDGE after.expired` 抖动，同时完整保留 `G` 端安静窗锁相、每次成功发布刷新 `s->turn`、`source_clock_observe` 移出提交临界段及栈水位扫描延后至冲刷后重武装。

保持 4 MHz FT2 Polar、双向加密 MIC、正常鉴权、320 B/10 ms、60 ms 缓存、`r1`、2 ms、两份 credit、零 ISR 应用回调、绝对 10 ms 源时表与 99.9% 门禁不变。Clang ASan/UBSan 2180/2180 通过（`host-relay-phaselock-asan-20261230` 清单 `c59a81a7211db5d551aacbca2fd1bffa2a04225c2337d7942ae0f01c67a9041a`），`relay_radio` 85 项与 `test_handoff` 17 项通过。双角色 SDK 静态审计通过（`relay-phaselock-sdk-20261230` 清单 `7684145876ccf4757a8fff4316fe85078689ac64cfbb72d28aab88faaccae234`），静态 SRAM 输入 185876 B、可写 178892 B（零增长），所选最大路径保持 2992 B。

* `build-host-relay-phaselock-node1-20261230`：G 签名 1808640 B（扇区末 `0x3ea000`），`56a8d25a1ae9e7168d7bc968401fc6a09b2fccb99fff54c06783c3cf1c952a72`，FF 补齐 `f2503c1eb6ca4a7ebc14858f190e716219ad110729a7f3eb8195e7a22c917a08`。
* `build-host-relay-phaselock-node2-20261230`：T 签名 1808832 B（扇区末 `0x3ea000`），`aae6cb63b5ee66f595cb8e86320312803611cc4c557b9c7b8dfe54da79a2c05b`，FF 补齐 `c9de7668eed5236b767bb16938a47813f091f42009a43a6b33fd90ff95ca06c1`。
* 首臂 `G305/T301` 计划摘要 `af2e34bffa3dfef4461d467f4e132e1210e15817c009be1643cb045d347e76d0`，对前轮 `[0x230000,0x3ec000)` 全区回读与生成恢复包后写入 `[0x230000,0x3ea000)`（1810432 B）并校验尾扇区 `[0x3ea000,0x3ec000)` 保留未变；安全退场后换向执行 `G301/T305`，各单轮 60 s、零重试，不操作方格、309 或 E310。

### PHASELOCK 双角色实板，2026-12-30

源码 `e59e4a404`，冻结 `90daa6230`。`G305/T301` 首臂计划 `af2e34bffa3dfef4461d467f4e132e1210e15817c009be1643cb045d347e76d0` 在先，`G301/T305` 换向计划 `09fced990aa7b6cd3cb4d2647acf13807a46574a8a754cba6b24bf874ca94959` 在后。两臂对前轮 `[0x230000,0x3ec000)` 完整回读并生成恢复包后，按角色写入 `[0x230000,0x3ea000)`（1810432 B），写后应用全区及保留尾扇区 `[0x3ea000,0x3ec000)` 四次逐字节一致。两臂均在 1 小时维护时限内单轮 60 s 采集完成，零重试。

两臂均完成两次 `START`、`STOP` 保留通道、再 `START`、最终 `RELEASE` 与退场静止快照，`worker_pending`、`frozen_credits`、`retired_used`、`retired_dropped` 各为 0，CPU 已恢复。首臂 `G305` 复位前有 77 B `SYS INFO` 空闲行，`pair_delivery` 与 `pair_counts` 保留原判拒绝，`turn_counts` 核对孤板同字面空闲行后 `rc=0` 独立通过；换向臂 `pair_delivery` 与 `pair_counts` 直接 `rc=0`，因 `T305` 首段出现 2 帧正式交付后播放过期（正式 257、消费 255），`turn_counts` 按严格重启生命周期门禁返回无完整双段样本，由 `partial.py 301` 绑定 `counts-g301.json` 汇总服务计数。按 `≥99.9%` 正式按时有效交付门禁，两臂业务结论均为 **FAIL**。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2990069|296/4|37/0|259|12/259|0/247|247/247|0/53|
|同上|2|2990118|300/0|6/0|294|7/294|0/287|287/287|0/13|
|T301|1|3020103|300/3|71/0|229|0/225|0/225|225/225|0/73|
|同上|2|3040002|302/3|13/0|289|0/285|0/285|285/285|0/16|
|G301|1|2989868|296/4|29/0|267|10/267|0/257|257/255|2/43|
|同上|2|2990596|300/0|10/0|290|2/290|0/288|288/288|0/12|
|T305|1|3029986|296/8|91/0|205|0/202|0/202|202/202|0/93|
|同上|2|3020022|301/2|13/0|288|0/284|2/284|282/282|0/17|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒见 `rejection-sums.json`。接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量分界 250、500、1000、2000 µs，FIFO 等待另有 3000 µs 分界。末列为最长 FIFO 等待和最长本地消费时间（µs）。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|43/16/14/8|4/444/430/18|9/0/6/500/38|0/2/432/76/0/0|458/5|0/0|1591/69881|
|T301|84/31/18/7|6/354/323/37|53/80/5/319/61|0/0/183/350/2/18|285/58|0/0|4936/67908|
|G301|39/14/7/5|7/432/415/24|19/6/14/481/37|0/0/425/61/0/0|429/4|0/0|1540/68690|
|T305|104/40/21/10|6/365/338/33|67/81/6/309/30|0/0/252/293/0/12|270/57|0/0|6779/69581|

四端合计生成 2391、跳格 24。TX 过期共 270（11.29%），`clock_sample`、`select_busy`、`select_stale` 全部保持为 **0**。第一越限按入口、读钟、选组余项、输入进入、输入返回、原生进入、锁内、复制后、发布依次为 101、60、30、48、23、4、2、0、2（资格为 0）。`TX_TURN` 在 PUBLIC 前后共绑定 23 与 1595 票，成功发布 1506 票，过期 112 票，其他、异组和未决均 0。全部 2121 次原生接受中，装载、退休、取回均闭合且全为 `UNCONFIRMED`。接收侧 2106 次周期准入尝试中，`no_hint` 保持四端两段全 **0/0**，准入迟共 31（其中 **`T→G` 两臂全程 `0/996` 零准入迟**，`G305` 与 `G301` 最长 FIFO 等待分别压至 **`1591 µs`** 与 **`1540 µs`**，两块 `G` 板均无 `≥2000 µs` FIFO 等待），时钟拒绝 0，迟派发 2，正式有效回调 **2073/2391（86.70%，首臂 1044/1198 = 87.15%，换向 1029/1193 = 86.25%）**，实际消费 2071（`T305` 首段播放过期 2），补零 320。已进入正式回调的样本中，349 次回调入口达到或超过本地交付目标加 2 ms，线内回调 1724/2391。坏帧、重复、乱序及回调前后取消均为 0。

* **两项精确时序机制结论**：
  1. **`G` 与 `T` 的父/子无线事件安静窗拓扑天然相反**：在 `G`（`role == 0`）上，父链 ACB 与子链 IOB 事件紧贴在 `open_after` 之前（`[open_after - 1750 µs, open_after]`），`open_after + 250 µs` 锁相配合 `!s->role` 的 `PRE_TX_INGRESS` 让行将 `G305` 第二段稳态 TX 装载推至 **`294/300 = 98.00%`（发布阶段过期 `0/300`、最小入队余量 `776 µs`）**、`G301` 第二段选窗过期压至 **`2/300`**，并将两块 `G` 板的接收 `admission_late` 清零（`0/996`）；但在 `T`（`role == 1`）上，`open_after` 恰为 `G→T` RX 到达唤醒 `T` Host 的时刻，把 `T` 的源唤醒延后至 `open_after + 250 µs`（`TX_ORIGIN` 实测 `generated_us = after_us + 575 µs`）反而使 `T` 错过该轮 `G→T` RX Host 的 `TURN_EDGE` 顺风车，额外等待 `2.2～3.4 ms` 至下一轮并撞上 `T` 在 `close_through - 970 µs` 处的父链 ACB `IRQ 47` 抢占带（而 `REANCHOR` 中 `T` 在父链事件后、子链事件前的 `prev_rx + 500 µs ≈ open_after - 1500 µs` 预生成进 `relay.scratch`，在 `open_after` 当轮由 `TURN_EDGE` 顺带装填，稳态达 `302/304 = 99.34%`、`min_us = 1185 µs`）。
  2. **跨更新 `>1750 µs` 位移与 `turn_preload` 的 `slot_at` 假过期碰撞**：当 `max_shift` 放宽至 `7000 µs` 后，首段 `IOB_MEDIA_UPDATE` 将 `open_after` 移至 `nominal + 5500～6500 µs`（对应 `close_through = nominal + 13250～14250 µs`），一旦 Host 在 `nominal + 10050 µs` 检查 `ws63_service_timing_turn_preload`，虽距 `close_through` 仍有 `>3200 µs` 开窗余量，却被 `slot_at - origin >= period_us` 误判为 `TURN_EXPIRED`（`T301/T305/G305` 首段 `TURN_EDGE edge=2 expired` 分别达 28、24、15）。
  3. **下一步（`D2l ROLELOCK`）**：将 `wake_due`/`window_open`/`prepare` 后置安静窗锁相严格收敛至 `G`（`role == 0`，保持 `1750 µs` 位移上限使跨更新大偏移回退 `nominal` 预生成），恢复 `T`（`role == 1`）在子链事件前安静窗预生成进 `relay.scratch` 搭乘 `open_after` Host 轮次的路径，并移除 `turn_preload` 在重锚后对开窗 `(open_after, close_through]` 的 `slot_at >= period_us` 误拒。

在 `artifacts/ws63-audio/relay-phaselock-20261230` 内可运行 `partial.py 301`、`check-axis.py`、`job-phases.py`、`post-gap.py` 与 `rejection-sums.py` 对照同名 JSON，并在封存目录分别执行 `sha256sum -c SHA256SUMS`。未操作方格、309 或 E310，无端到端校时或 RF 结论。

|记录|SHA256SUMS 的 SHA-256|
|---|---|
|relay-phaselock-g305-20261230|591f7d51f9ab670703a729eb1fc71e89979158ad43aaa7824fc7aeaa145b866f|
|control-relay-phaselock-g305-20261230-r1|038a727f49674fdce49da18b5b2f8d63853ecc118e2cd8c55fa9d242b810b594|
|relay-phaselock-g301-20261230|188bdb7c304c05d4e3cba3e41d986b346fd1001c9652650ef510d62bc58c60e1|
|control-relay-phaselock-g301-20261230-r1|1f8703f4570d34b6b92447e3aa64075859a5eb578c380ceae687134c4a866ac1|
|relay-phaselock-20261230|8691a9cdf84d6620492e012edae3fafa2688c8f320d3723a2adb60302b8c46a6|

### ROLELOCK 分角色事件前后安静窗锁相候选冻结，2026-12-30

基于 `D2k PHASELOCK` 双板实测揭示的 `G/T` 安静窗拓扑非对称与 `>2000 µs` 位移越过 Relay `2000 µs`（`AUDIO_WS63_PERIODIC_RESPONSE_US`）仅准备门限根因，在 `1cea7ea577c658b59802d3d1255fb5e94d786df1` 实现分角色事件后安静窗锁相并约束预约锚点同票刷新：
1. 在 `audio_service_session_pcm_wake_due` 与 `audio_service_session_pcm_window_open` 中加入 `channel.role` 分流：仅在 `G`（`role == 0`）启用子链事件后 `open_after + 250 µs` 安静窗唤醒锁相与 `open_after + 62 µs` 开窗护栏，并将 `max_shift` / `max_phase` 收敛至 `AUDIO_WS63_PERIODIC_SOURCE_PHASE_US`（`2000 µs` = `1750 µs` 事件跨度 + `250 µs` 保护，超出时回退 `nominal`；当偏移叠加唤醒延迟跨过 `AUDIO_WS63_PERIODIC_RESPONSE_US = 2000 µs` 时由晋升路径与 `window_open` 协同门控）；`T`（`role == 1`）恢复 `nominal` 唤醒，并撤回 `already_prepared` 恢复 `[2000, 10000) µs` Relay 兜底晋升。
2. 在 `ws63_service_timing_submit` 中将 `s->turn` 锚点实时刷新约束为 `matched_turn && assigned`（仅在 `TURN_EDGE` 同票绑定时刷新，排除非边缘路径跨组提交，但尚未附加 `s->choice.counter == s->turn.expected` 同组校验），同时保留已验证的 `G` 端 `!s->role` 待发槽紧迫 `PRE_TX_INGRESS` 让行、`source_clock_observe` 后置与栈水位冲刷后扫描。

保持 4 MHz FT2 Polar、双向加密 MIC、正常鉴权、320 B/10 ms、60 ms 缓存、`r1`、2 ms、两份 credit、零 ISR 应用回调、绝对 10 ms 源时表与 99.9% 门禁不变。Clang ASan/UBSan 2180/2180 通过（`host-relay-rolelock-asan-20261230` 清单 `20c996d3e8411025d884f9dfea305c7a4163e2132d101393ca48bd7d80800357`），`relay_radio` 86 项与 `test_handoff` 17 项通过。双角色 SDK 静态审计通过（`relay-rolelock-sdk-20261230` 清单 `d7645b0b2f0e0ca2c286f4ac4c60290031819dfec7207ab6eebe70400f922bbb`），静态 SRAM 输入 185876 B、可写 178892 B（零增长），所选最大路径保持 2992 B。

* `build-host-relay-rolelock-node1-20261230`：G 签名 1808576 B（扇区末 `0x3ea000`），`0b18af9e5ddf2c1ae5aa9acdf900ea3d286404977623205d5bde155bfdb64477`，FF 补齐 `0766b132496e7fc17489ac114969fa9e9ca3065ebcd92ad7c3ea26c6e636db18`。
* `build-host-relay-rolelock-node2-20261230`：T 签名 1808768 B（扇区末 `0x3ea000`），`a5dc2714ff3d349d1158af7ea805dd36de15a852ddfba44d4420b70e8b06f313`，FF 补齐 `4df449075e08deaa8c19be1f82c65bbe1082b994a9e5e6f0a11df9e2095dd26f`。
* 首臂 `G305/T301` 计划摘要 `ab25fe25156f1d21db2390ff140dbaa4f5329fca73615900d028a22166a96090`，对前轮 `[0x230000,0x3ec000)` 全区回读与生成恢复包后写入 `[0x230000,0x3ea000)`（1810432 B）并校验尾扇区 `[0x3ea000,0x3ec000)` 保留未变；安全退场后换向执行 `G301/T305`，各单轮 60 s、零重试，不操作方格、309 或 E310。

### ROLELOCK 双角色实板，2026-12-30

源码 `1cea7ea57`，冻结 `1d9dd46ba`，已装首板过期维护窗运行态 AP1 双板重读续期 `5ce42e4c4`（`test_handoff` 18 项与 `relay_radio` 87 项通过）。首臂初始只读准备窗 `relay-rolelock-g305-20261230`（计划 `ab25fe25156f1d21db2390ff140dbaa4f5329fca73615900d028a22166a96090`）在未执行任何擦写或复位前跨过 1 小时时限，按原样封存后切换至 `relay-rolelock-g305-application-20261230`（计划 `cf650ce336814cbad11273f43ed0d51d78f426849b83a2a91c9edd0e1a0687d3`）；完成双板回读与 `G305` 实装回读后因跨过 1 小时时限，经 `renew_install_g`（`g_seal` `982a37e433b33d3f4c13502710686c40c6612c8d400bfc8c22da71bfdff4722c`）对运行态 `G305` 新像与 `T301` 旧像各 1818624 B 全区、分区表及复位计数重读核验续期（零重刷），随即完成 `T301` 实装与单轮 60 s 采集。换向臂 `G301/T305`（计划 `c23cb0f926cd34a2ca4a2f0b4e30ad165307c613e00dc232780bcba963cff608`）在单一 1 小时窗口内连续完成双板回读、1810432 B 写入回读、保留尾扇区 `[0x3ea000,0x3ec000)` 校验与单轮 60 s 采集，全程零重试。

两臂均完成两次 `START`、`STOP` 保留通道、再 `START`、最终 `RELEASE` 与退场静止快照，`worker_pending`、`frozen_credits`、`retired_used`、`retired_dropped` 各为 0，CPU 已恢复，且两臂均无复位前串口前缀（`recorded_offsets` 全 0）。首臂 `pair_delivery` 与 `pair_counts` 直接 `rc=0`，因 `T301` 第二段出现 2 帧正式交付后播放过期（正式 287、消费 285），`turn_counts`（`rc=0`）按严格重启生命周期门禁不给双段完整样本，由 `partial.py 305` 绑定 `counts-g305.json` 汇总服务计数；换向臂 `pair_delivery`、`pair_counts`、`turn_counts` 三个严格读者全部直接 `rc=0` 通过。按 `≥99.9%` 正式按时有效交付门禁，两臂业务结论均为 **FAIL**，但 `G` 端发送装载与 `G→T` 正式有效交付均创下双 WS63 加密 4 MHz 历史最高纪录。

|发送端|段|跨度|生成/跳格|TX 过期/其他拒绝|装载|准入迟/尝试|派发迟/尝试|正式/消费|播过期/补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305|1|2990044|295/5|17/0|278|4/278|2/274|272/272|0/28|
|同上|2|2990022|300/0|6/0|294|7/294|0/287|287/285|2/13|
|T301|1|3010143|299/3|42/0|257|2/253|2/251|249/249|0/47|
|同上|2|3019946|296/7|15/0|281|0/277|0/277|277/277|0/21|
|G301|1|2990071|295/5|23/0|272|2/272|0/270|270/270|0/30|
|同上|2|2990001|300/0|2/0|298|16/298|0/282|282/282|0/18|
|T305|1|3020108|301/2|30/0|271|3/267|0/264|264/264|0/35|
|同上|2|3020230|293/10|41/1|251|0/247|0/247|247/247|0/51|

下表按本机。首拒为总过期/接管入口/时钟/选组，其他首拒见 `rejection-sums.json`。接管为 PUBLIC 前绑定/后绑定/两处发布/两处过期。发布余量分界 250、500、1000、2000 µs，FIFO 等待另有 3000 µs 分界。末列为最长 FIFO 等待和最长本地消费时间（µs）。

|本机|TX 首拒|接管|排队余量|FIFO 等待|ACTIVE|无提示|两项最大值|
|---|---|---|---|---|---|---|---|
|G305|23/14/3/3|9/474/474/9|7/16/12/476/61|0/0/454/76/0/0|230/261|0/0|1941/70081|
|T301|57/30/14/3|9/436/432/13|40/47/1/379/71|0/0/233/327/1/11|191/130|0/0|6547/69604|
|G301|25/13/6/4|6/449/451/4|9/3/12/501/45|0/1/437/74/0/2|225/236|0/0|3406/68432|
|T305|71/22/21/14|7/367/346/28|51/72/4/358/37|0/0/271/281/0/18|123/133|0/0|5764/68969|

四端合计生成 2379、跳格 32。TX 过期由 `PHASELOCK` 的 270（11.29%）与 `QUIETLOCK` 的 248（10.35%）大幅降至 **176（7.40%）**，另 `T305` 第二段 `select_busy` 1（`clock_sample`、`select_stale`、`after_copy`、`publication` 全为 **0**）。第一越限按入口、读钟、选组余项、输入进入、输入返回、原生进入、锁内依次为 79、44、24、16、9、3、1（资格、复制后、发布均为 0）。`TX_TURN` 在 PUBLIC 前后共绑定 31 与 1726 票，成功发布 **1703/1757（96.93%）**，过期 54 票，其他、异组和未决均 0；发布余量 `>1000 µs` 达 **1928/2202（87.56%，其中 `>2000 µs` 214 票）**。全部 2202 次原生接受中，装载、退休、取回均闭合且全为 `UNCONFIRMED`。接收侧 2186 次周期准入尝试中，`no_hint` 保持四端两段全 **0/0**，准入迟 34（其中 **`T→G` 两臂第二段合计 `0/524` 零准入迟**），时钟拒绝 0，迟派发 4，正式有效回调 **2148/2379（90.29%，首臂 1085/1190 = 91.18%，换向 1063/1189 = 89.40%）**，实际消费 **2146**（`T301` 第二段播放过期 2），补零 243。已进入正式回调的样本中，回调入口达到或超过本地交付目标加 2 ms 的次数降至 **204**（低于 `REANCHOR` 的 212、`PHASELOCK` 的 349 与 `QUIETLOCK` 的 497），线内回调 1944/2379（占正式交付 **90.50%**）。坏帧、重复、乱序及回调前后取消均为 0。

* **分角色锁相验证结论与下一单变量定位**：
  1. **`G` 端（`role == 0`）事件后安静窗锁相在两块物理板上全面创历史新高**：将 `open_after + 250 µs` 安静窗锁相（`2000 µs` 上限）严格限定在 `G` 端并配合 `matched_turn` 同票锚点刷新后，`G` 端两臂总 TX 过期由 `REANCHOR` 的 `35 + 55 = 90` 锐减 **46.7%** 至 **`23 + 25 = 48`（总装载 `1142/1190 = 95.97%`）**；第二段无更新稳态 TX 过期由 `REANCHOR` 的 `15 + 21 = 36` 压低 **4.5 倍**至 **`6 + 2 = 8`（稳态装载 `592/600 = 98.67%`，其中 `G305` 第二段 300 帧零 `≥1000 µs` 唤醒抖动、最大唤醒延迟仅 `870 µs`；`G301` 第二段装载达 **`298/300 = 99.33%`**，发布阶段过期、读钟越限与选组余项全部为 **0**，仅 2 次入口迟到）**；**`G→T` 双向合计正式有效交付升至 `1111/1190（93.36%）`**，超越 `REANCHOR`（`1083/1193 = 90.78%`，**+28 帧**）刷新双 WS63 历史纪录。
  2. **`T` 端（`role == 1`）四层单向准备契约、父/子连接相对相位与同票跨组刷锚归因**：对照 `SOURCE_ORIGIN` 与 `TX_ORIGIN` 可知，`plan_source_phase` 在 `REANCHOR` 与 `ROLELOCK` 第二段均将 `T` 端 `origin_us` 解算在 `open_after + 2266～2479 µs`。`ROLELOCK` 中 `T305` 第二段过期升至 41 次来自两项叠加机制：一是该次连接的父链 ACB 与子链 IOB 相对相位使父链 `IRQ 47` 落入 `T` 端发送冲刷带（单帧 `due→exit` 均值由 `5.10 ms` 升至 `7.22 ms`），且 `G301` 装载升至 `298` 帧后 `T305` 在 `edge=1` 因到期播放让行（`sink` 由 81 升至 169）更频繁推迟至 `edge=2`；二是 `matched_turn` 刷新 `anchor_pdu` 尚未校验 `choice.counter == turn.expected`，同票偶发滑入下一组即推高 `anchor_pdu`，使 `T301/T305` 第二段稳态分别新增 5 次与 8 次 `TURN_EDGE owner` 拒收（`REANCHOR` 为 0）。此外，现有源码在 `pcm_wake_due`（`role == 1` 返回 `nominal`）、`stream_source_wake_due`（仅 `locked > due` 生效）、`audio_pcm_endpoint_produce`（`elapsed < advance` 直接返回）与 `audio_pcm_source`（`source_index` 按绝对业务网格限制帧号）四处共同禁止早于 `S(n)` 提前准备。
  3. **基线与下一步闭环路径**：全网双臂合并正式交付基线继续保留 `D2i REANCHOR`（`4c3089f83`，`2202/2403 = 91.64%`），`D2l ROLELOCK`（`1cea7ea57`）则确立了 `G` 端稳态 `98.67%`（单板 `99.33%`）装载与 `G→T` `93.36%` 正式交付上界。下一步在不改动 `G` 端事件后正向锁相的前提下，须先补齐 `choice.counter == turn.expected` 同组刷锚守卫，并通过 `plan_source_phase` 初相求解或四层预准备门控协同将 `T` 端准备移入子链事件前安静窗，再配合轻量级 RX 准入让行与空口重传冲击 `≥99.9%` 门禁。

在 `artifacts/ws63-audio/relay-rolelock-20261230` 内可运行 `partial.py 305`、`check-axis.py`、`job-phases.py`、`post-gap.py` 与 `rejection-sums.py` 对照同名 JSON，并在八个封存目录分别执行 `sha256sum -c SHA256SUMS`。未操作方格、309 或 E310，无端到端校时或 RF 结论。

|记录|SHA256SUMS 的 SHA-256|
|---|---|
|relay-rolelock-g305-20261230|fe236e3607fa2e2fc0e4eb7a07061f83c5ed3ac68e68558e1bb5d41e3171e33d|
|relay-rolelock-g305-application-20261230|25d1b2e43db659781f44ce2a339139ccb68e84032b8468ad88df5d0c0d8aa5d0|
|control-relay-rolelock-g305-20261230-r1|45abfa23fa46c8dc4889ec9fd5ad649605e108c485debee32c3dd74fd3861aec|
|relay-rolelock-g301-20261230|9dc4c2e7c221fe99e19c58fac3a9654d080864afc0aa14cbc4d09b4c2f785593|
|control-relay-rolelock-g301-20261230-r1|a8050789059b56ca6a66412f72264901a4fb722a21b5ecece85075b98c5e613f|
|relay-rolelock-20261230|f289c9fe5086d1c42429b60c2447ba16be0e62fea5d22eff872627f373aef3a8|

### D2m PRELOCK 交叉验证，主机与实装边界

固件输入 `9114433f29757579cef229be2457bf3e560e8d4b`，对照为 ROLELOCK `1cea7ea57`，整体参考仍为 REANCHOR `4c3089f83`。保留原报告、缺证和失败。只验证 RT-04、RT-05、RT-12 的发送准备相位，未启用重传或调整协议。

**时刻勘误**　将 `SERVICE_T_WINDOW kind=1` 与同一代 `SOURCE_ORIGIN` 比较，REANCHOR 和 ROLELOCK 的四个 T 端第二段原点全部是 `after_us+250`。ROLELOCK T301 的原点为 9683058，初选开窗为 9682808，T305 分别为 9830674、9830424。首张成功票的实时开窗更新到 9682810、9830413，至提交为 2374、2483 µs。先前把提交相位写成了源相位。原代码在实际分配后、发布前已将同票异组转为 STALE。两臂 `TX_TURN.different=0`，不能据 owner 计数推断已发生跨组刷锚或归因到某个 IRQ。

**唯一变量**　G 仍按原正向锁相及让行机制运行。T 的两个 START 均用现有真实投影确定首个有至少 1000 µs 设闹余量的可用组，以 `after_us−1500` 为准备原点。每 10 ms 按绝对序号推进，不移动无线生效点、r1 或原 2 ms 判据。500 µs 为此实验的本地 scratch 准备预算，ROLELOCK T 的四段 phase1 最大观测为 457 µs，未测得最坏界。求解时排除前一收集区间，并要求距前次最早 r1 至少 500 µs。保留两遍正向 Host 可行性检查、现有 FIFO、sink、控制、credit 和 native 实时复核。T 在开窗前只能准备，正常接管也等开窗。显式同组条件只保护成功票刷锚。退休后 `SOURCE_PREP_GRID` 单列 T 源原点及 Host 预算时刻，离线按真实角色、相同代次及两种时间关系复算。标称源时刻变化时，源期限仍按其真实网格加 100 ms，禁止伪造生成时间。

**冻结的通过条件**　顺序 G305/T301、G301/T305，各一臂零重试。每臂一轮 60 s 观察，两次 START 各沿用名义 3000 ms，按实际起末生成跨度及跳格报告。只写 301、305 应用，在原维护工具确认前像、静止和本板恢复包后逐板安装，核验每个写入字节及未写尾部。安装或静止证据异常即停，不把当前失败替换为重跑。正常清退后的媒体失败仍保留并继续换向。保持加密、鉴权、MIC、FT2、4 MHz、Polar、320 B/10 ms、原时隙及 2 个 credit。第二段每板装载/生成均须 ≥98.5%，同时看完整网格分母与两处 TURN_EDGE owner；各项须分别通过，正式有效交付须超过历史合并 2202/2403，目标 ≥95%。越 2 ms 回调、缺帧、消费、补零、STOP 取消独立列出。≥99.9%、端到端校准、可靠性、安全及 M0～M5 原门槛不变。

**构建与封存**　`artifacts/ws63-audio/` 下的 `relay-prelock-sdk-20261230/commands.json` 记录两个顺序构建的原始参数。主机复现用 `python3 -B tools/ws63_audio/test_host.py <新目录名> --sanitize`，首轮 `host-relay-prelock-asan-20261230` 的两项原生 RX 夹具查询过晚，保留 2178/2180。次轮 `host-relay-prelock-asan-20261230-r2` 为 2180/2180。定向 C 35/35，Python 计时 72/72、源相位 5/5、relay_radio 88/88、handoff 18/18，见 `relay-prelock-tests-20261230`。T 构建前首次栈审计缺 manifest，重取以两套完整 manifest 为准。SDK 清单摘要 `89d0ebfa4e038de6bcd20a2af55270db49bbf6ddbfd59e1c82824d5d3c09d108`。两版可写 SRAM 输入段均 178892 B，选定路径最大静态入口之和 2992 B，不作为栈峰值证明。

|节点|签名应用字节|签名应用 SHA-256|
|---|---:|---|
|G|1809024|d26b82c5923cc5f15b61e189a5b66b39736815ced5144dc55ca86c92836f2257|
|T|1809216|a8e27fe9e9e38da6a48ca42f9bd5b57147d425db552c72e118e496350717b84c|

两板写区间 `[0x230000,0x3ea000)`，恢复核对至 `0x3ec000`，无新增扇区。沿用 `relay_idle/README.md` 的逐阶段操作。首臂计划 `relay-prelock-20261230/install-plan-g305.json` 的规范化摘要为 `066361f16d4d787986523159d6175df895eaedebfbcb5f04d1b9c3f6e6266bb9`。第二臂将引用首臂实际封存的前像与退出记录，禁止跳过清退复核。冻结时尚未实装或获得媒体结果。

### D2m PRELOCK 双板结果（2026-12-30）

**第一步未通过。** 两块 T 均提前准备，第二段的 T 装载率由 532/589 升至 561/603，G 由 592/600 降至 578/600。四个发送端均未达到 98.5%。本机第二段的两个检查点合计 7 次 owner 拒收，只有 T301 为零。保留 REANCHOR 作为双向对照。候选源码 `9114433f2`，冻结 `32ca5ef0b`，追加只读时间复核 `acfc09a5`。

#### 实装和判据

按上述顺序各执行一次，零重试。先核对原应用、分区表、启动记录和未写尾段，生成每板恢复包。换向计划摘要为 `b4e089cc31ebbe7998f9bc3a508c067c659fbabc46e7597e18eb8b176fce76ce`。四次对签名应用及填充区共 1810432 B 逐字节回读，另验 8192 B 尾段不变。G 的写区 SHA-256 均为 `b505a814df96649fd44fd866b427ed4f0f703c6743bd572db7df693a96b610fb`，T 均为 `f38192a8e51cfc101248f68ccae90d0a30db9782e8dc6ae78a44ff2c0319dbe2`。末次 G301、T305 保留候选，已恢复运行，未操作其他设备。

两臂均运行两次 START，首段有运行期更新，第二段无更新。每臂 60 s 为观察期。两次原始 `control-result.json` 均 FAIL，`periodic_restart_lifecycle_observed=true`、`periodic_chain_observed=false`。控制流程和数据质量分开判定。

|映射|pair_delivery / pair_counts / turn_counts 返回码|证据范围|
|---|---|---|
|G305/T301|0 / 0 / 0|三项可分账，未获全项通过|
|G301/T305|1 / 1 / 0|仅补充分账，两个严格拒绝保留|

换向时 G301 的复位偏移为 77。前缀是单行 `APP|[SYS INFO] mem`，used=66260、free=106176。首个读者要求零偏移，第二个只允许空或指定常量行。既有 `turn_counts.prefix` 校验了 T、G 复位顺序、实际记录边界、单次 BOOT/END 和独立 `board/new/23121301/solo.uart.bin` 的逐字节同一行。没有裁剪 UART 或修改上述规则。以下合并值含补充证据。复核两臂新增的 preparation 字段后，去掉该字段与各自原 `turn-g*.json` 完全相同。

#### 两段数据

按发送方向列出。跨度为本地最后一次减第一次实际生成时刻，单位 µs。装载列取本段原生接受数，每板两段合计与 `TX_LEDGER.programmed` 相同，未将退休计为 ACK。owner 为该发送端两次检查点的计数之和，同帧可能多次检查。准入、派发、回调越线和补零在对端统计。越线指有效回调达到或超过本地目标加 2 ms。

|发送 → 接收|段|跨度|生成 / 跳格|过期 / 其他拒绝|装载|owner|准入迟 / 派发迟|正式 / 消费|越线|补零|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|G305 → T301|1|2990036|300 / 0|20 / 0|280|25|0 / 0|279 / 279|12|21|
|G305 → T301|2|2990060|300 / 0|9 / 0|291|3|3 / 0|288 / 288|4|12|
|T301 → G305|1|3019981|287 / 16|20 / 0|267|45|2 / 1|259 / 259|15|40|
|T301 → G305|2|3029944|303 / 1|20 / 0|283|0|0 / 0|279 / 279|8|19|
|G301 → T305|1|2990016|299 / 1|21 / 0|278|29|2 / 0|276 / 276|5|24|
|G301 → T305|2|2990580|300 / 0|13 / 0|287|3|9 / 0|278 / 278|4|22|
|T305 → G301|1|3009934|281 / 21|29 / 1|251|58|0 / 1|246 / 246|18|52|
|T305 → G301|2|3029867|300 / 4|22 / 0|278|1|0 / 0|274 / 274|29|26|

四个方向在本地 2 ms 线内的有效回调按生成加跳格计，依表顺序为 551/600、515/607、545/600、473/606。以两次 START 中记录的网格为分母，不代表预定长测。每方向的正式回调与消费总数相等，未逐帧测得跨端时延。

|对照|生成 / 记录网格|TX 过期|有效 / 生成|有效 / 网格|线内 / 网格|实际消费 / 补零|
|---|---:|---:|---:|---:|---:|---:|
|REANCHOR|2403 / 2413|153|91.64%|91.26%|1990 / 2413|2202 / 194|
|ROLELOCK|2379 / 2411|176|90.29%|89.09%|1944 / 2411|2146 / 243|
|PRELOCK|2370 / 2413|154|91.94%|90.30%|2084 / 2413|2179 / 216|

相对 ROLELOCK，原生装载增加 13，正式回调增加 31，越线回调由 204 降到 95。相对 REANCHOR，在同样 2413 个网格内少生成 33，少有效交付 23，线内多 94。按生成计的比例略高不能掩盖跳格。首臂 1105/1190，换向 1074/1180，未达 95% 阶段目标或 ≥99.9% 正式要求。

#### 证据与下一处缺口

1. **初相和发布分别成立。** 两次 START 都以 `SOURCE_ALIGNMENT.origin_us − CYCLE_NATIVE.source_after_us` 复核，G 为 +250 µs，T 为 −1500 µs。第二段每端保留四张成功票。按同板、同代次、票号和实时 `TX_COLLECT` 关联，T301 生成提前 1032～1138 µs，发布区间在开窗后 1797～3868 µs。T305 提前 1095～1157 µs，发布在开窗后 2054～2455 µs。八张 T 票的发布后最小剩余时间为 1494 µs。G 八张在开窗后 545～649 µs 完成生成。这里使用 `TX_ACCEPT.before_us/after_us` 包围本地入队，TXPD 装载另计。以上不能覆盖失败票、所有帧、空口或 IRQ 归因。
2. **准备时间仍会超出估计。** T 的 `CYCLE_SOURCE_PHASE phase=1` 有 3/1171 笔落在 500～999 µs 桶，实测最大 827 µs。500 µs 只能作为本轮预算。第二段 T 从生成完成至 Host 接管的平均墙钟由 ROLELOCK 的 1285 µs 变为 2468 µs，其中含提前准备后有意等开窗的时间。不能把整个差值归因于任务阻塞。
3. **首段供给与第二段分开处理。** 首段 T 跳格由 5 增至 37，第二段由 17 降至 5。第二段 T 过期 56→42，G 过期 8→22，合计仍为 64。全程 154 次首次越限按接管入口、时钟、选组余项、输入进入、输入返回、原生进入、发布依次为 84、28、23、5、7、3、4，前三级合计 135。另有 T305 首段 1 次 busy。无提交时 credit 不足或队列满。TURN 绑定 1841，匹配成功 1806，过期 35，异组、未决均零。第二段 owner 由 19 降至 7，G305、T301、G301、T305 分别为 3、0、3、1。原版和本版均未观察到异组票，owner 涵盖租约、状态和剩余时长等多个拒绝入口，不能单独证明跨组刷锚。
4. **损耗对账。** 2413 − 43 跳格 − 154 过期 − 1 busy = 2215 张装载票。装载与周期准入尝试相差 17，均在 T→G，保留 UNKNOWN。四端原生错误描述符仅 G305 有 1 条，不作逐帧对应。2198 次尝试减去 1 次投影拒绝、16 次准入迟、2 次派发迟，得到 2179 次正式有效回调。内容错、重复、乱序、播放过期、回调前后取消均为 0。补零独立计数。两次 STOP 的归档中每次均有 2 个可用原生槽，最终 RELEASE 后无在途票、占用的 TXPD、缓冲、RX 借用或待处理工作。全部 2215 票已退休且收回，均为 `UNCONFIRMED`。
5. **首段有界反查。** 两板 T 的各 8 条 `SOURCE_SKIP_ID` 均为第一段，每条跳 1 格。14 条首次让行时 `first_reasons=72`，包含 `ws63_native_work.c` 标记的控制位 8。其中 11 条尚未到 Host 截止，3 条也已到期。其余 2 条无此位、已到 Host 截止。T305 的首条查询已比该格原点晚 11115 µs，不能把此次让行解释为此前错过网格的原因。按 `source_due_observe` 和 `source_due_generated` 的语义，等待记录到后续尝试记账为止，无法单独确定暂存是否已就绪。两板 `timing.source_due.checks.counter_closure` 均失败，T301 和 T305 的 `attempted/allowed` 分别为 60/50、76/47，未满足旧读者的上界。保留此失败，不把 16 条样本外推成全部 37 格的原因。
6. **下一单变量。** 保持 G、无线参数、截止点和接收优先保护，先分清 T 首段遗漏的网格在准备前还是已准备未取走。重点关联原定序号、单槽占用、首次合法接管检查点和更新边界。不能由第二段成功前缀推断首段等待原因，不能把 17 个差额命名为物理丢包。未重跑，未进入重传阶段。

#### 复现与封存

在工程根目录执行以下只读核对。第二臂两个严格失败的命令和返回码见 `readers-g301.json` 及同名分析的 `.err`，可直接按参数重现。额外诊断保存在 `turn-phase-g*.json`，未替换原始 `turn-g*.json`。

```sh
a=artifacts/ws63-audio
for d in "$a"/relay-prelock{,-sdk,-g305,-g301}-20261230 "$a"/control-relay-prelock-g{305,301}-20261230-r1
do
    (cd "$d" && sha256sum --quiet -c SHA256SUMS) || exit 1
done
python3 -IB - <<'PY'
from pathlib import Path
import json, subprocess
p = Path("artifacts/ws63-audio/relay-prelock-20261230")
for g in (305, 301):
    commands = json.loads((p / f"readers-g{g}.json").read_bytes())
    args = commands["argv"] + [commands["board_seal"], commands["base"]]
    raw = subprocess.check_output(["python3", "-IB", "tools/ws63_audio/relay_radio/turn_counts.py", *args])
    report = json.loads(raw)
    assert report == json.loads((p / f"turn-phase-g{g}.json").read_bytes())
    for sn, board in report["boards"].items():
        print(sn, board.pop("preparation"))
    assert report == json.loads((p / f"turn-g{g}.json").read_bytes())
PY
```

|目录（均在 `artifacts/ws63-audio/`）|SHA256SUMS 的 SHA-256|
|---|---|
|relay-prelock-g305-20261230|421ea428d1d4bae57d3ffcd90621719a8d644306894ad2996714cc3723053c57|
|control-relay-prelock-g305-20261230-r1|7436f92752c33e8b1bdf5ac62243dae4fecfad43e0603e4cc98d4a38c68cc23b|
|relay-prelock-g301-20261230|3e4cfd9f1bdad36c9f5d4b6dc2a3586997ae384a01f0b2360691d3b91f8a96ea|
|control-relay-prelock-g301-20261230-r1|64e422dfc56701f826cc9830b5270c52e47a3a92c6a430fc87c7e4f76d24a3fa|
|relay-prelock-20261230|dc0e60eb6f05e1b356d58f772abc0df82d2203b20e624c3cedeff2b4e49bae97|

### D2n UPDOPEN 更新期旧轴开窗放行，主机与实装边界

固件输入 `c1b2b9839b1c308bb4c6457fddb97ef33a6b8341`，直接对照 PRELOCK `9114433f2`（保留其历史报告、复位前缀拒绝与两轮 FAIL），整体参考仍含 REANCHOR `4c3089f83` 与 ROLELOCK `1cea7ea57`。本轮仅针对首段两次 `IOB_MEDIA_UPDATE` 期间的 T 端开窗与边缘领取饥饿（P0-1 单变量），不改动 `62 µs` 开窗护栏、`2250 µs` 接收播放围栏、`G` 正向 `after_us+250` 锁相、`T` `after_us−1500` 提前准备原点、协议参数、缓存深度或重传配置。

**唯一变量**　PRELOCK 在 `!pcm_update_quiet_live()` 期间对 T 的 `pcm_window_open` 一律返回 `-1` 且 `pcm_turn` 返回 `0`，导致两次更新约 450 ms 内普通 Host 领取与边缘预约同时关闭（T 首段跳格由 5 升至 37，14/16 留存跳格与更新窗口重叠）。UPDOPEN 在验证无故障/取消/越界、无未处理的暂存 `UPDATE_IND`、且时序锚点与当前生效 `origin_group/instant` 一致的前提下：对尚未收到 `UPDATE_IND`（如延迟 `PARAMETERS_REQ` 或第二次更新 T 已发 `UPDATE_REQ` 等待 `G-IND`）以及已校验 `last_old_group` 之前的旧轴事件组（`target + 1 < new_origin`），同时放开 T 的 `pcm_window_open`（含 `62 µs` 护栏）与未进入新配置的 `pcm_turn`；在切分边界（`last_old_group` 及 `new_origin`）保守禁止 `pcm_turn` 跨界预约，普通 `pcm_window_open` 对 `last_old_group` 收缩负相位 `close_through`，对 `new_origin..new_origin+2` 仅在 `new_tx_ready` 与调度租约成立后按真实相位偏移平移 `(open_after, close_through]` 并保持 `62 µs` 护栏；更新提交后按既有 `reanchor_turn`（及稳态惰性补齐）切换至新时间轴。

**冻结的通过条件与构建封存**　顺序 `G305/T301`、`G301/T305` 各一臂零重试、60 s 全窗口，保持全部安全、物理层、资源与离线严格验收口径不变。主机复现：`host-relay-updopen-asan-20261231` 首轮 2179/2180 拦截并修正首次更新重锚后 `first_pdu < anchor_group` 的第二次更新序号下界（改为 `target >= anchor_group`），次轮 `host-relay-updopen-asan-20261231-r2` 2180/2180 通过；Python 计时 72/72、源相位 5/5、relay_radio 90/90、handoff 18/18 通过。双 SDK 构建清单 `relay-updopen-sdk-20261231/SHA256SUMS` 摘要为 `396f69926f1d7ae91c40369b9b915c91b39061bc0feebb3ffd2eca1ec0b7b30e`；两版 `sram_input_bytes` 均为 `185876 B`、`writable_sram_input_bytes` 均为 `178892 B`（零增长），选定路径最大静态栈入口和仍为 `2992 B`（路径差集为空）。

|节点|签名应用字节|签名应用 SHA-256|
|---|---:|---|
|G|1810560|31404ede797fe7a32452b26b7bf67cfa01a2917b885fc90da68387099d9894c2|
|T|1810752|ce39bf554f079299b8d859adf24d14a571341386b25a94bc9b3b0083753a2cfc|

两板写区间 `[0x230000,0x3eb000)`，恢复核对至 `0x3ec000`。首臂计划 `relay-updopen-20261231/install-plan-g305.json` 绑定前序封存 `relay-prelock-g301-20261230`，规范化摘要为 `1af612555ec08f3d97fa8754ba9e3b4f25e916873cab1a165edb0977297f7b6d`。冻结时尚未实装或采集媒体结果。

### D2n UPDOPEN 双板换向结果与稳态耦合定位

两臂各一轮零重试（先 `G305/T301`、后 `G301/T305`，换向计划摘要 `a8ac58591eff32c01c85e9ff881cd3578b8c59fd12cabf41990a14636df85e5a`），四次 `1810560/1810752 B` 应用整区回读与保留尾扇区核验一致，双端正常清退静止并恢复运行。两臂 `G` 复位前各有 `77 B` 空闲 `SYS INFO` 前缀（已由 `turn_counts` 对照 `solo.uart.bin` 逐字节核实），两个严格读者按原规则拒绝；换向臂 `T305` 首段出现 `2` 帧交付后播放过期（`expire_after=2`），`turn_counts` 保持原门禁返回无双段样本摘要，以下换向分账来自封存原始 UART 确定性记录，两轮原 `FAIL` 完整保留。

**更新期饥饿消除核验**　两块 T 板两次运行期参数更新期间原生接受帧显著恢复：`T301` 为 `11→26`（`+15`）与 `37→57`（`+20`，含切分后 `later_done=1`），`T305` 为 `8→19`（`+11`）与 `30→46`（`+16`）。两板共保留的 `16` 条 `SOURCE_SKIP_ID` 首次发生时刻分别为 `8003000 µs`（距第二次更新完成 `+581 ms`）与 `7682869 µs`（距第二次更新完成 `+374 ms`），与两次更新窗口重叠数由 PRELOCK 的 **`14/16`（87.5%）降至 `0/16`（0.0%）**；T 首段总跳格由 `37`（`16+21`）降至 `20`（`8+12`），全网总跳格由 `43` 降至 `31`。

**第二段稳态与全网汇总**

| 发送端 | 第二段生成 | 第二段装载（装载率） | 第二段 TX 过期（选窗/发布） | 第二段 TURN_EDGE owner（e1/e2） |
|---|---:|---:|---:|---:|
| G305 | 300 | 287（95.67%） | 13（5 / 8） | 2 / 1 |
| T301 | 299 | **288（96.32%）** | **11（8 / 3）** | **0 / 0** |
| G301 | 300 | 287（95.67%） | 13（5 / 8） | 2 / 1 |
| T305 | 303 | **296（97.69%）** | **7（5 / 2）** | **0 / 0** |
| **第二段合计** | **1202** | **1158（96.34%）** | **44（23 / 21）** | **4 / 2** |

T 第二段稳态装载由 PRELOCK 的 `561/603`（93.03%，过期 42）跃升至 **`584/602`（97.01%，过期 18，削减 57.1%）**，两块 T 板稳态 `TURN_EDGE owner` 均清零；保留的 8 张 T 第二段成功票仍全部提前 `1169～1319 µs`（`T301`）完成准备并在窗口内发布。但首段在更新期双向满载流量恢复后，收发与播放同轮耦合暴露：全网两臂两段合计生成 `2384`、跳格 `31`（记录网格 `2415`）、原生装载 `2128`、TX 过期 `255`（首段 `211`、第二段 `44`）、正式有效回调 `2076`（`87.08%`，有效消费 `2074`、交付后播放过期 `2`、补零 `320`、回调达或越 `2 ms` 线 `330`），整体仍低于 REANCHOR 基线（`2202/2403 = 91.64%`），四端第二段亦尚未跨过 `98.5%` 门槛。

**下一轮（D2o DUETURN，P0-2）精确瓶颈定位**　核查四端第二段 `TURN_EDGE edge=1` 与 `SINK_SPLIT`：`G305` `turn_due=173/173`（`early_play=0`）、`G301` `turn_due=182/182`（`early_play=0`）、`T301` `turn_due=198/198`（`held_due=32/36`、`early_play=7`）、`T305` `turn_due=195/196`（`held_due=14/22`、`early_play=4`）。根因是双向 `100 SDU/s` 连续到达时，`s->rx` 几乎常驻下一组远期 `r1`（距当前 `7～8.5 ms >> 2250 µs`，`s->rx.stats.used >= 1`），而 `source_claim_fence` 要求 `r == AUDIO_E_BUSY` 且 `play_owned` 要求 `!s->rx.stats.used` 才允许执行 `play_due`，同时 `rx_checkpoint` 在 `play < dispatch` 时让行 `sink` 却与 `source_claim_fence` 的 `TURN_HELD` 互锁，导致 `88%～94%` 的已备妥 TX 在 `AFTER_AUTH` 与 `edge=1` 无法先排空已到期 `sink/held_rx` 并同轮立即领取，被迫推迟至整轮 `PUBLIC` 之后撞上 `close_through` 选窗/发布截止及首段播放过期。下一轮单变量解除远期 `s->rx` 对已到期 `play_due` 的误封锁并在排空到期 `held_rx/sink` 后同轮即刻补领已备妥 TX。

|目录（均在 `artifacts/ws63-audio/`）|SHA256SUMS 的 SHA-256|
|---|---|
|relay-updopen-sdk-20261231|396f69926f1d7ae91c40369b9b915c91b39061bc0feebb3ffd2eca1ec0b7b30e|
|relay-updopen-g305-20261231|277b671d6f4f33dadfaa9886006860f25d6315253439cd4f046a764dcba8367c|
|control-relay-updopen-g305-20261231-r1|74b4e0d3cb3ae07ae6b9a0d26e4858964d47590453559f9c5064a216ed3adb6b|
|relay-updopen-g301-20261231|8ba88fda9132e45c7304a93d9fc255d8f26f611237c182d2e19a4ce920b0934c|
|control-relay-updopen-g301-20261231-r1|2fcaa783c3bc2e12297e60a724fc9b92bbdda6af0f1dcc2f0f411a600506a438|
|relay-updopen-20261231|34a748f662a06f17fcaf2f90e143cb341c53bc1c9cceaf13698ac2a69419623d|

### D2o DUETURN 到期播放解耦与同轮即刻补领，主机与实装边界

固件输入 `24875a8dadb39d42c46149cabc53204c9ba57012`，直接对照 UPDOPEN `c1b2b9839`（保留其历史报告、复位前缀拒绝与两轮 FAIL），整体参考仍含 REANCHOR `4c3089f83`、ROLELOCK `1cea7ea57` 与 PRELOCK `9114433f2`。本轮针对双向满载下远期暂存 RX 对到期播放的误封锁及 `rx_checkpoint` 与 `edge=1` 的让行互锁（P0-2 单变量），保持 `62 µs` 开窗护栏、`2250 µs` 接收播放围栏、`G` `after_us+250` 锁相、`T` `after_us−1500` 提前准备原点、更新期旧轴开窗规则、协议参数、缓存深度与无重传配置不变。

**唯一变量**　在 `source_claim_fence`、`play_owned`（仅限 `PLAY_AUTH` 与 `PLAY_PUBLIC`，`PLAY_REARM` 保持原判）及 `audio_service_session_play_due`（运行期更新无故障期间不再封锁到期播放）中：当 `s->rx` 持有严格晚于 `now + 2250 µs` 的远期交付帧且无匹配原生 RX FIFO 队头时，允许 `AFTER_AUTH` 与 `edge=1` 正常消费已到期 `sink <= now` 并在同一轮立即复查围栏与开窗/边缘门禁领取已备妥 TX；当 `edge=1` 同时遇到 `sink <= now` 与 `rx <= now` 且 `play < dispatch`（`rx_checkpoint(0)` 已为保护播放让行）时，在同轮依序完成到期 `sink` 消费与 `body_held_rx` 交付，随即复查全部活动与围栏约束补领已备妥 TX；若 `at < rx <= at + 2250 µs`，仍保持原 `TURN_HELD` 让行且不消耗共享 `pass->tried` 令牌。

**冻结的通过条件与构建封存**　顺序 `G305/T301`、`G301/T305` 各一臂零重试、60 s 全窗口，保持全部安全、物理层、资源与离线严格验收口径不变。主机复现：`host-relay-dueturn-asan-20261231` 2180/2180 通过；Python 计时 72/72、源相位 5/5、relay_radio 91/91、handoff 18/18 通过。双 SDK 构建清单 `relay-dueturn-sdk-20261231/SHA256SUMS` 摘要为 `59d700fb19e7672e7272bae27d8b1e1f92cf84a3af9f5d44d38d16a20811f6d8`；两版 `sram_input_bytes` 均为 `185876 B`、`writable_sram_input_bytes` 均为 `178892 B`（零增长），选定路径最大静态栈入口和仍为 `2992 B`（路径差集为空）。

|节点|签名应用字节|签名应用 SHA-256|
|---|---:|---|
|G|1811072|99644d1e177e207f5eb198913e019846228f4dbd260c975e65716d4ab6506631|
|T|1811264|72546f7ec4b1a8f3f8b226143fefa8cb14d1b59418dd7e8151cf7161204271f1|

两板写区间 `[0x230000,0x3eb000)`，恢复核对至 `0x3ec000`。首臂计划 `relay-dueturn-20261231/install-plan-g305.json` 绑定前序封存 `relay-updopen-g301-20261231`，规范化摘要为 `a69eba31bfcefd89beab851619a0fe7b08409c2cf9d0ca336f2b12cbda93622d`。冻结时尚未实装或采集媒体结果。

### D2o DUETURN 双板换向结果与分角色不对称归因

两臂各一轮零重试（先 `G305/T301`、后 `G301/T305`，换向计划规范化摘要 `fc537288aded07c6b30a68623c4be6efb18fd446427329574b799bd94475a13e`），四次 `1811072/1811264 B` 应用整区回读与保留尾扇区核验一致，双端正常清退静止并恢复运行，全部 `1988` 张原生装载票均已安全退休归还（`UNCONFIRMED`）。两臂两段共四块端点交付后播放过期全部清零（`expire_after = 0`）：换向臂 `G301/T305` 无复位前缀字节，`pair_delivery.py`、`pair_counts.py` 与 `turn_counts.py` **三个离线严格读者全部 `rc=0` 通过**；首臂 `G305` 复位前有 `77 B` 空闲 `SYS INFO` 行（经 `turn_counts.py` 对照 `solo.uart.bin` 逐字节核实），`turn_counts.py` `rc=0` 通过，前两个严格读者按原单次启动偏移规则保持拒绝，两臂正式门禁原 `FAIL` 完整保留。

**第二段稳态与分角色对照**

| 发送端 | UPDOPEN 第二段装载 | DUETURN 第二段生成 / 跳格 | DUETURN 第二段装载（装载率） | DUETURN 第二段 TX 过期（选窗/发布） | 第二段 TURN_EDGE owner（e1/e2） |
|---|---:|---:|---:|---:|---:|
| G305 | 287/300（95.67%） | 300 / 0 | **294（98.00%）** | **6（4 / 2）** | 2 / 1 |
| T301 | 288/299（96.32%） | 291 / 12 | 235（80.76%） | 56（43 / 13） | 0 / 2 |
| G301 | 287/300（95.67%） | 300 / 0 | **294（98.00%）** | **6（1 / 5）** | 2 / 1 |
| T305 | 296/303（97.69%） | 298 / 6 | 263（88.26%） | 35（26 / 9） | 0 / 0 |
| **G 合计** | 574/600（95.67%） | **600 / 0** | **588（98.00%）** | **12（5 / 7）** | 4 / 2 |
| **T 合计** | **584/602（97.01%）** | 589 / 18 | 498（84.55%） | 91（69 / 22） | 0 / 2 |

1. **G 端收益、播放过期清零与 `held_due` 互锁解除均被实证。** 两块 G 板全程四段共 `1200/1200` 帧 **零跳格**；G 首段装载由 `489/596`（`82.05%`）升至 **`515/600`（`85.83%`）**，G 第二段稳态装载双双由 `287/300`（`95.67%`，过期 `13`）跃升至 **`294/300`（`98.00%`，过期削减 `53.8%` 至 `6` 帧，距 `98.5%` 仅差 `2` 帧）**。四端两段 `edge=1 held_due` 由 UPDOPEN 的 `71`（`25+46`）骤降至 **`1`（`0+1`）**，证明 `rx_checkpoint(0)` 与 `edge=1` 的到期持有帧让行互锁已被打破；全网正式有效交付的 `1920` 帧 **100% 按时有效消费（`expire_after` 由 `2` 归零）**。T 第二段保留的 8 张成功票仍全部提前 `1174～1296 µs` 完成准备并在开窗后 `+1888～+3931 µs` 发布（最小发布余量 `1428 µs`），16 条留存 `SOURCE_SKIP_ID` 与两次更新窗口重叠保持 `1/16`（`T305` `0/8`、`T301` `1/8`）。
2. **T 端回退与 `edge=1 early_play` 受抑的两处精确根因。** 全网两臂合计生成 `2378`、跳格 `36`（记录网格 `2414`）、装载 `1988`、TX 过期 `390`、正式回调与有效消费均为 `1920`（`80.74%`，`2 ms` 线内 `1683/2414`，补零 `469`），整体低于 REANCHOR（`2202/2403 = 91.64%`），不升级整体基线。对比 `UPDOPEN` 与 `DUETURN` 计数器可精确锁定分角色不对称机理：
   - **T 端通道前 `SOURCE_HANDOFF` 早退饥饿**：T 提前 `1500 µs` 备妥后，放开 `AUTH_PLAY` 使 `T301/T305` 第二段 `CYCLE_AUTH_CLAIM taken` 由 `32/55` 增至 `76/79`（`TURN_EDGE edge=1 priority` 由 `10/3` 飙升至 `66/44`）；但 `audio_control.c:3032` 在 `pcm_source_after_auth` 成功后触发 `pcm_handoff_try` **直接 `return` 早退**，跳过了同轮 `audio_service_session_channel_poll()`（含 `tx_completions` 回收原生 credit、原生 RX 取队与更新推进，`T305 SOURCE_HANDOFF yields` 达 `186`），导致 T `edge=1 credit` 拒收由 `4` 翻倍至 `14` 且后续帧排队过期由 `118` 升至 `293`。
   - **`work()` 未即时派发远期 `state=1` 接收槽阻断 `edge=1 early_play`**：`ws63_service_channel.c:2331` 在 `channel_poll` 内执行 `audio_periodic_poll_timed(&s->rx)` 将新到 `+60 ms` 远期帧推入 `audio_context`（`c->rx[i].state = 1`），却未像 `body_task_service` 那样紧接调用 `audio_backend_poll_rx` 将其转为 `state = 2`；随后 `edge=1` 的 `sink_poll(c, due_generation)`（`audio_core.c:1319`）因扫描到任一 `s->state != 2` 直接返回 `AUDIO_E_BUSY`，使已就绪的 `next_sequence`（`state = 2`）仍无法在 `edge=1` 提前消费（`G305/G301` 第二段 `early_play` 仍为 `0`、`turn_due` 为 `123/175`）。
3. **下一步单变量收敛方向。** 将 `UPDOPEN` 已证实的 **T 第二段 `97.01%`（`584/602`）** 与 `DUETURN` 已证实的 **G 第二段 `98.00%`（`588/600`）** 合流：一方面禁止 T 在 `pcm_source_after_auth` 后跳过 `channel_poll` 的 `tx_completions`/RX 取队早退（或对 T 仅在 `edge=1` 通道轮询后执行补领），另一方面在 `channel_poll` 周期推入后即时派发或仅要求 `sink_poll` 目标槽及更早序号满足 `state == 2`，即可在不触碰协议与安全边界的前提下同时释放 G/T 双端 `edge=1` 容量冲击 `≥98.5%` 稳态装载与 `≥95%` 阶段交付门禁。

|目录（均在 `artifacts/ws63-audio/`）|SHA256SUMS 的 SHA-256|
|---|---|
|relay-dueturn-sdk-20261231|59d700fb19e7672e7272bae27d8b1e1f92cf84a3af9f5d44d38d16a20811f6d8|
|relay-dueturn-g305-20261231|583379ca11527a42dec9f8ce273c1ab442c7061936d512f2be31c56a4df5ce25|
|control-relay-dueturn-g305-20261231-r1|1340d2c0ae905d94a2139d5cce2346b165e01a91e7a8b74fe80d8b3e2037e63b|
|relay-dueturn-g301-20261231|63189abea0e9fcf69c0a1b4816721f64fc3e510d9b3dd95bba626b0c232ed86a|
|control-relay-dueturn-g301-20261231-r1|857da663eee8e4c9c6edc2f36b41f0eb16fc665e4704654f1e121ee137f5e3ac|
|relay-dueturn-20261231|8db119819db47f4ebfead8977e45ab0899239848f1be645f43dfc75d5861060e|

### D2p MERGETURN 双角色收益合流与远期接收槽解耦，主机与实装边界

固件输入 `d99f2dc08da84ef72d3121bac8b3efa29dfecb77`，直接对照 DUETURN `24875a8da` 与 UPDOPEN `c1b2b9839`（保留各轮历史报告、复位前缀拒绝与原 FAIL），整体参考仍含 REANCHOR `4c3089f83`、ROLELOCK `1cea7ea57` 与 PRELOCK `9114433f2`。本轮针对阻碍 UPDOPEN（T 稳态 97.01%）与 DUETURN（G 稳态 98.00%）合流的两处结构耦合，保持 `62 µs` 开窗护栏、`2250 µs` 接收播放围栏、`G` `after_us+250` 锁相、`T` `after_us−1500` 提前准备原点、更新期旧轴开窗规则、协议参数、缓存深度与无重传配置不变。

**合流变量**　（1）在 `pcm_handoff_try` 中对从角色（`native_role != 0`）禁止通道轮询前的 `SOURCE_HANDOFF` 早退，确保 T 在通道前领取发送后同轮必继续执行 `audio_service_session_channel_poll()` 完成 `tx_completions` credit 回收、原生 RX 取队与更新推进，不再产生额外 `defer_control` 跨轮排队；（2）在 `claim_prepared` 非边缘 `probe` 入口执行 `play_due` 前先核验 `pcm_window_open >= 0`，避免 T 在开窗护栏前无效消耗共享 `pass->tried` 令牌；（3）在 `sink_poll(c, due_generation)` 中仅要求当期及更早序号槽满足 `delta == 0 && state == 2`（拒绝 `delta < 0` 或 `!delta && state != 2`），不再因 `channel_poll` 刚推入的 `+60 ms` 远期未派发槽（`delta > 0 && state == 1`）误拒当期已就绪播放槽，从而在 G/T 双端同时释放 `edge=1 early_play` 与同轮 TX 预约。

**冻结的通过条件与构建封存**　顺序 `G305/T301`、`G301/T305` 各一臂零重试、60 s 全窗口，保持全部安全、物理层、资源与离线严格验收口径不变。主机复现：`host-relay-mergeturn-asan-20261231` 2180/2180 通过；Python 计时 72/72、源相位 5/5、relay_radio 92/92、handoff 18/18 通过。双 SDK 构建清单 `relay-mergeturn-sdk-20261231/SHA256SUMS` 摘要为 `37e79e4978bcc938e45527df8b457ca0eef0fa07159a2a113e8b441bdada7080`；两版 `sram_input_bytes` 均为 `185876 B`、`writable_sram_input_bytes` 均为 `178892 B`（零增长），函数栈入口差集与选定路径栈差集均为空（最大仍为 `2992 B`）。

|节点|签名应用字节|签名应用 SHA-256|
|---|---:|---|
|G|1811072|6e62e5c41f5d445d5f2ed50c1a37b76da4a1d43e235c4e1ddf27e56f3460e78d|
|T|1811264|7b492af3f2964d7e9e3f82aa32e4c83ea459bb791e6d6375dbb32ca64dd220c3|

两板写区间 `[0x230000,0x3eb000)`，恢复核对至 `0x3ec000`。首臂计划 `relay-mergeturn-20261231/install-plan-g305.json` 绑定前序封存 `relay-dueturn-g301-20261231`，规范化摘要为 `6c80a36ed8423f73734ae4396d8eef6c7524b0166757be3083b438f61895073e`。冻结时尚未实装或采集媒体结果。

### D2p MERGETURN 双板换向实测证伪与跨轮耦合复盘

两臂各一轮零重试（先 `G305/T301`、后 `G301/T305`，换向计划 `install-plan-g301.json` 规范化摘要 `b9cfd75e3a9da4fcbac5619f25d73e8187c49bef71fb22168580577cf92eb8c4`），四次 `1811072/1811264 B` 应用整区回读与保留尾扇区核验一致，双端正常清退静止并恢复运行，全部 `1976` 张原生装载票均安全退休归还（`UNCONFIRMED`，最终 `credits=2`、`tx_used=0`、`rx_used=0`）。首臂因 `G305` 复位前 `77 B` 空闲 `SYS INFO` 行及 `T301` 首段 `expire_after=1`，换向臂因 `T` 端 `SOURCE_HANDOFF yields=0` 时 `parent=0` 未绑定父代次且 `audio_core.c` 改动偏离 `body_direction_ledger.py` 固定摘要（`6ed51f39c5...`），`pair_delivery.py` 与 `pair_counts.py` 在两臂均按原严格门禁返回 `rc=1`，`turn_counts.py` 返回 `rc=0`（未计正式样本）；全部原始读者输出与两臂正式 `FAIL` 完整保留，下表计数由封存原始 `.uart.bin` 确定性复算。

**第二段稳态与前两轮对照**

| 发送端 | UPDOPEN 第二段装载 | DUETURN 第二段装载 | MERGETURN 第二段生成 / 跳格 | MERGETURN 第二段装载（装载率） | 第二段 TX 过期（选窗/发布） | 第二段 early_play / e1 credit / e2 expired |
|---|---:|---:|---:|---:|---:|---:|
| G305 | 287/300（95.67%） | **294/300（98.00%）** | 300 / 0 | 246（82.00%） | 54（31 / 23） | 87 / 25 / 40 |
| T301 | **288/299（96.32%）** | 235/291（80.76%） | 296 / 8 | 234（79.05%） | 62（46 / 16） | 40 / 2 / 9 |
| G301 | 287/300（95.67%） | **294/300（98.00%）** | 300 / 0 | 267（89.00%） | 33（23 / 10） | 102 / 33 / 26 |
| T305 | **296/303（97.69%）** | 263/298（88.26%） | 299 / 6 | 256（85.62%） | 42（27 / 16，另 busy 1） | 25 / 0 / 7 |
| **G 合计** | 574/600（95.67%） | **588/600（98.00%）** | **600 / 0** | 513（85.50%） | 87（54 / 33） | 189 / 58 / 66 |
| **T 合计** | **584/602（97.01%）** | 498/589（84.55%） | 595 / 14 | 490（82.35%） | 104（73 / 32） | 65 / 2 / 16 |

1. **本轮合流假设在实板上被明确证伪，两项负向机理完全闭合：**
   - **放行存在未派发 `state=1` 接收槽时的 `edge=1 early_play` 抢占了 `PUBLIC` 正式接收回调并拖垮 `edge=2` 余量**：两臂四端 `early_play` 激增至 `350` 次（`G305/G301` 第二段分别达 `87/102` 次），证明远期 `state=1` 槽确实是此前 `early_play=0` 的直接开关；但当 `channel_poll` 刚推入当期新到 `state=1` 帧、尚待紧随其后的 `PUBLIC` 在 `2 ms` 期限内派发 `receive` 回调时，`edge=1` 先执行 `consume` 回调（约 `0.8～1.0 ms`）并立即进入 `pcm_priority_pass`（`FLUSH` 墙钟约 `3.0～4.5 ms` 含 IRQ47 抢占），直接把 `PUBLIC` 正式接收回调推迟 `3～7 ms`，使全网回调越 `2 ms` 线由 `237` 暴增至 **`429`**（`G305/G301` 接收 `T` 方向分别达 `184/192` 次）；同时 `edge=1` 频繁撞上未回收 credit（`G305/G301` 第二段 `edge=1 credit` 拒收飙升至 `25/33`）并将后续 `edge=2` 绑定挤压至窗口末尾，导致 `G305/G301` 第二段 `edge=2` 绑定后过期由 `DUETURN` 的 `5/5` 暴增至 **`40/26`**，证明 `audio_core.c:1319` 的全槽 `s->state != 2` 门禁本身是保护 `PUBLIC` 正式接收回调与 `edge=2` 发布余量的必要不变量，不可放宽。
   - **对 T 端一刀切禁止 `SOURCE_HANDOFF` 消除了长轮切分边界，造成跨周期雪崩迟到**：`T301/T305` 全程 `SOURCE_HANDOFF yields=0`，虽然保留跳格与更新窗口重叠仍维持 **`1/16`**（`T301` `0/8`、`T305` `1/8`）且 `G` 端全程保持 `1200/1200` 零跳格，但 T 失去 `FLUSH` 后的让行切分后，每次通道前发送（`e1 priority` 高达 `243～266`，主要由上一轮末尾消费推进 `next_playout` 后的下一轮入口领取触发）均在同一 Host 轮次串行跑完 `FLUSH + CHANNEL + PUBLIC + CONTROL`，单轮墙钟拉长至 `10～12 ms`（`T301/T305` `SOURCE_JOB_SCOPE max_job_us` 飙升至 `22099/19706 µs`）。例如 `T301` 第二段 `post=861`（`ticket=297`）从 `9914232 µs` 运行至 `9925628 µs`（`11.40 ms`），`post=862`（`ticket=298`）延续至 `9937023 µs` 已越过下一帧开窗；雪崩累积后 `ticket=303/307/309/310` 迟至 `open_after + 3763～3944 µs` 才进入提交并撞上下一事件 IRQ47 抢占而过期。
2. **跨轮复核揭示 `UPDOPEN` 与 `DUETURN` 的真实反相关来源**：回查 `UPDOPEN` 与 `DUETURN` 原始计数可见，`DUETURN` 放开 `s->rx.stats.used != 0` 时的 `AFTER_AUTH`（`PLAY_AUTH`）在 G 端并未增加有效领取（`G305/G301` 第二段 `AUTH_PLAY` 为 `26→14` 与 `19→19`），反而在 T 端使 `AUTH_PLAY` 翻倍（`T301` 第二段 `44→96`）并触发 `230` 次通道前早退，使 `T301` 第二段少发 `53` 帧（`G305` 第二段少收 `52` 帧 RX），从而在 G 端人为多出 `52` 个无 RX 空闲入口轮次（G 入口领取由 `19` 增至 `71`，推高 G 至 `294/300`）。真正独立有效且不破坏 T 端的是 `UPDOPEN` 的更新期旧轴开窗（T 稳态 `edge=2` 绑定 `241→238` 与 `227→222` 发布，合计 `584/602 = 97.01%`）与 `DUETURN` 仅在 `edge=1` 处理 `rx<=now && sink<=now` 的 `play_ready==2u` 解锁（`held_due: 71→1`）。
3. **归档结论与下一步修正方向**：全网两臂合计应产网格 `2414`、实际生成 `2388`、跳格 `26`、原生装载 `1976`（`82.75%`）、TX 过期 `410`（选窗 `295`、发布 `117`，另 `busy` `2`）、正式有效回调 `1911`（`80.03%`，含跳格 `79.16%`）、有效消费 `1910`、交付后播放过期 `1`、补零 `483`、回调越 `2 ms` 线 `429`。本轮验收未通过，不升级基线，整体基线继续保留 REANCHOR（`2202/2403 = 91.64%`；无重传提前准备最高参考为 PRELOCK `2179/2370 = 91.94%`、越 `2 ms` 线 `95`）。下一步须先撤回 `audio_core.c` 远期槽放行（恢复 `check_expiry_source` 固定摘要与 `PUBLIC` 接收回调优先级）和 T 端 `SOURCE_HANDOFF` 禁令（恢复单轮有界切分与 `formal.source_handoff`），并在保留 `UPDOPEN` 更新期开窗与 `edge=1` 双到期解耦基础上，将 `s->rx.stats.used != 0` 时的 `AFTER_AUTH` 消费限制在不会阻断 T 端 `edge=2` 稳态主路径的条件下，再配合首段两次参数更新后的源相位对齐（RT-05/RT-10）与分阶段剩余工作预算（RT-09/P0-3）冲击 `≥98.5%` 稳态装载与 `≥95%` 阶段交付门禁。

|目录（均在 `artifacts/ws63-audio/`）|SHA256SUMS 的 SHA-256|
|---|---|
|relay-mergeturn-sdk-20261231|37e79e4978bcc938e45527df8b457ca0eef0fa07159a2a113e8b441bdada7080|
|relay-mergeturn-g305-20261231|f5631d84cc2909527a993ca933163bb8bda276df85048d99f53d5b40dc477958|
|control-relay-mergeturn-g305-20261231-r1|364d1bf5c9b1a7f1e08e0b9942396d6b92daf28aa673d1c6a8037197d6d52f22|
|relay-mergeturn-g301-20261231|3e2db1e612a0aba61b8fd81e397fb4579ec1088931c02221686e62248be784c4|
|control-relay-mergeturn-g301-20261231-r1|f10a71745d8bccc922c4c4a4ac864e086225a80f57e912c03acf56a5e5f5fcc0|
|relay-mergeturn-20261231|836694f58664083911af0b25fc6f1ce6d04e30755e2066e9fbd87ba5a008b074|

### D2q OPENWAKE 待领帧开窗唤醒与通道后接收信用即时结算，主机与实装边界

固件输入 `6a2184fffbf7ce06fe6a2fccdbad40a538a456ae`，直接对照 MERGETURN `d99f2dc08`、DUETURN `24875a8da` 与 UPDOPEN `c1b2b9839`（保留各轮历史报告、复位前缀拒绝与原 FAIL），整体参考仍含 REANCHOR `4c3089f83`、ROLELOCK `1cea7ea57` 与 PRELOCK `9114433f2`。本轮完整撤回 MERGETURN 两处被实板证伪改动（恢复 `audio_core.c:1319` 全槽 `s->state != 2` 门禁与 `check_expiry_source` 原始摘要，恢复 `pcm_handoff_try` T 端正常有界让行），在保持 `62 µs` 开窗护栏、`2250 µs` 接收播放围栏、`G` `after_us+250` 锁相、`T` `after_us−1500` 提前准备原点、更新期旧轴开窗规则、协议参数、缓存深度与无重传配置不变的前提下，针对跨轮微观时序解剖确认的两项阻塞点落地收敛修复。

**单轮变量**　（1）**T 端已准备待领帧开窗闹钟唤醒**：当 `source_owner` 已完成 `endpoint.next` 提前准备且因处于 `open_after + 62 µs` 之前尚未合法领取时，`arm_stream_deadline` 通过 `audio_service_session_pcm_claim_due`（含稳态与 `ws63_service_update_t_claim_due` 更新期偏移轴）将 `open_after + 63 µs` 纳入 `host_due` 并将已准备帧的 `absolute_source` 推进至下一周期，消除 T 端在 `rx_r1`（约 `open_after − 380 µs`）与 `sink`（约 `open_after − 1600 µs`）提前清毕后直至 `open_after + 8400 µs` 的唤醒盲区；（2）**通道后 `edge=1` 前未派发接收槽与发送完成信用即时结算**：在 `audio_service_session_rx_checkpoint(parent, 0)` 紧接 `WS63_STAGE_CHANNEL` 之后、`edge=1` 之前新增 `ws63_service_channel_before_public`，于不修改 `audio_core.c` 的前提下即时派发通道轮询刚推入的 `state=1` 接收槽回调并回收 `state=3` 已完成发送槽的公开 credit，既不推迟 `receive` 回调 `2 ms` 期限，又同时在 G/T 双端解除 `edge=1` 的 `state=1` 播放忙拒与 `TURN_CREDIT` 阻塞；（3）**通道前早退收敛与对称紧急门禁**：将通道前 `AFTER_AUTH`（`PLAY_AUTH`）恢复为仅在无暂存 RX（`!channel.rx.stats.used`）且更新静默时尝试，保留 `edge=1`（`PLAY_PUBLIC`）的远期暂存 RX 与 `play_ready==2u` 双到期解耦（`edge=1` 位于通道轮询之后，不会触发 `SOURCE_HANDOFF` 跳过通道），在 `audio_pcm_endpoint_handoff_ready` 中于更新期（`!pcm_idle_eligible`）禁止 `SOURCE_HANDOFF` 早退，并将 `ws63_service_channel_poll_rx_pre_tx` 的发送紧急跳检对称扩展至双角色。

**冻结的通过条件与构建封存**　顺序 `G305/T301`、`G301/T305` 各一臂零重试、60 s 全窗口，保持全部安全、物理层、资源与离线严格验收口径不变。主机复现：`host-relay-openwake-asan-20261231` 2180/2180 通过；Python 计时 72/72、post-flush 4/4、relay-budget 31/31、idle-timeout 12/12、relay_radio 93/93、handoff 18/18 通过。双 SDK 构建清单 `relay-openwake-sdk-20261231/SHA256SUMS` 摘要为 `fb8c1ad44ca23b5977a29d1539a40c0d739a7924bcbd81ac9cdfc3acf713a82d`；两版 `sram_input_bytes` 均为 `185876 B`、`writable_sram_input_bytes` 均为 `178892 B`（零增长），最大选定路径栈保留仍为 `2992 B`（`post_flush` 路径净减 `16 B`）。

|节点|签名应用字节|签名应用 SHA-256|
|---|---:|---|
|G|1812288|3c05bca46e713beac502ab64f284cbd3c83fea47a3bca7a98fcf792f80ca3bc1|
|T|1812480|720c2199b448dd4532ff85e61282f3737a9ca848c8efb0d0ca64cbd2edc87e3a|

两板写区间 `[0x230000,0x3eb000)`，恢复核对至 `0x3ec000`。首臂计划 `relay-openwake-20261231/install-plan-g305.json` 绑定前序封存 `relay-mergeturn-g301-20261231`，规范化摘要为 `33594b6610c59679c265636c17dcf0637febe9beaf4287f9ef86f0d252f8052a`。冻结时尚未实装或采集媒体结果。

### D2q OPENWAKE 双板换向实测结果与通道后结算收益归档

两臂各一轮零重试（先 `G305/T301`、后 `G301/T305`，换向计划 `install-plan-g301.json` 规范化摘要 `b6baa061d7b098ae4aa7d33769fc2f17e0c59772307e80e000e1acda7ffa1124`），四次 `1812288/1812480 B` 应用整区回读与保留尾扇区 `0x3ec000` 核验一致，双端正常清退静止并恢复运行，全部 **`2227`** 张原生装载票均安全退休归还（`UNCONFIRMED`，最终 `credits=2`、`tx_used=0`、`rx_used=0`）。**换向臂（`G301/T305`）三个严格离线验收器 `pair_delivery.py`、`pair_counts.py` 与 `turn_counts.py` 全部 `rc=0` 零标准错误通过**（含 `audio_core.c` 原始摘要核验与 `formal.source_handoff` 契约恢复）；首臂（`G305/T301`）因 `G305` 复位前 `77 B` 空闲 `SYS INFO` 行（`uart_before = {'23121301': 0, '23121305': 77}`）以及 `T301` 第二段启动第 4 帧 `ticket=306` 过期使留存 `TX_ACCEPT` 样本（`303, 304, 305, 307`）与 `SOURCE_SCHEDULE` 前 4 帧（`303..306`）错位触发 `absolute_source_schedule=False`，三个严格读者按原门禁返回 `rc=1`，原始输出与首臂正式 `FAIL` 完整保留，下表两臂计数由封存原始 `.uart.bin` 与换向臂正式读者确定性复算。

**第二段稳态与前序候选对照**

| 发送端 | UPDOPEN 第二段装载 | DUETURN 第二段装载 | MERGETURN 第二段装载 | OPENWAKE 第二段生成 / 跳格 | OPENWAKE 第二段装载（装载率） | 第二段 TX 过期（选窗/发布） | 第二段 early_play / e1 credit / owner |
|---|---:|---:|---:|---:|---:|---:|---:|
| G305 | 287/300（95.67%） | 294/300（98.00%） | 246/300（82.00%） | 300 / 0 | 288（96.00%） | 12（7 / 5） | 54 / **0** / 2 |
| T301 | **288/299（96.32%）** | 235/291（80.76%） | 234/296（79.05%） | **305 / 0** | 278（91.15%） | 27（20 / 7） | 190 / **0** / **0** |
| G301 | 287/300（95.67%） | 294/300（98.00%） | 267/300（89.00%） | 300 / 0 | **297（99.00%）** | **3（3 / 0）** | 92 / **0** / 2 |
| T305 | **296/303（97.69%）** | 263/298（88.26%） | 256/299（85.62%） | 302 / 3 | 288（95.36%） | 14（4 / 10） | 176 / **0** / **0** |
| **G 合计** | 574/600（95.67%） | 588/600（98.00%） | 513/600（85.50%） | **600 / 0** | **585（97.50%）** | 15（10 / 5） | 146 / **0** / 4 |
| **T 合计** | **584/602（97.01%）** | 498/589（84.55%） | 490/595（82.35%） | 607 / **3** | **566（93.25%）** | 41（24 / 17） | 366 / **0** / **0** |

1. **通道后即时结算与开窗唤醒在双板满载下创出四项历史最佳记录：**
   - **原生 TX 装载创历轮最高（`2227 / 2407 = 92.52%`），且 `G301` 首次在满双工负载下跨过 `≥98.5%` 稳态门槛（`297/300 = 99.00%`）**：两臂合计应产网格 `2415`、实际生成 `2407`、原生装载 **`2227`**（超越 `PRELOCK` `2215`、`UPDOPEN` `2169`、`DUETURN` `1988` 与 `MERGETURN` `1976`）。`G` 第二段在 `T` 满载发送 `566` 帧（远高于 `DUETURN` 的 `498` 帧）的真实双向压力下达到 **`585/600`（`97.50%`）**，其中换向臂 `G301` 第二段达 **`297/300`（`99.00%`，`e1` `94→94`、`e2` `173→173` 零绑定过期）**，`T305` 对向第二段消费同步升至 **`292`** 帧（零 `≥2 ms` 越线）；`T` 第二段由 `DUETURN/MERGETURN` 的 `84.55%/82.35%` 恢复至 **`566/607`（`93.25%`，其中 `T305` 达 `288/302 = 95.36%`）** 且稳态 `TURN_EDGE owner` 保持 **`0/0`**。
   - **全网跳格压至历轮最低 `8` 帧（更新窗口重叠 `0/8`）**：两臂八段总跳格仅 **`8`** 帧（`G305: 1`、`T301: 0`、`G301: 1`、`T305: 6`，低于 `REANCHOR` `10`、`UPDOPEN` `31`、`DUETURN` `36`、`PRELOCK` `43`），`T301` 全程 `607` 帧 **零跳格**，留存 `SOURCE_SKIP_ID` 与两次 `IOB_UPDATE` 窗口重叠为 **`0/8`**。
   - **`edge=1 credit` 拒收全网彻底归零，正式接收回调越 `2 ms` 线砍半创历轮最低 `48` 次**：`ws63_service_channel_before_public` 在不触碰 `audio_core.c:1319` 的前提下即时派发 `state=1` 接收槽并回收 `state=3` 完成槽 credit，使四端八段 **`edge=1 credit` 拒收全部归零**（`MERGETURN` 为 `58` 次），`edge=1` 跃升为双端高成功率主载体（全网 `T` `edge=1` 绑定 `708→696` 发布 = **`98.31%`**，`G` `edge=1` 绑定 `316→311` 发布 = **`98.42%`**）；同时全网回调越 `2 ms` 线由 `MERGETURN` 的 `429`、`DUETURN` 的 `237`、`PRELOCK` 的 `95` 大幅压降至 **`48`** 次（两块 `T` 板合计仅 **`1 / 1099 = 0.09%`**，`T305` 全程 **`0`** 次），全网正式交付的 `2169` 帧 **100% 按时消费（`expire_after = 0`）**。
2. **距四向同步 `≥98.5%` 稳态装载与 `≥95%` 阶段交付门禁的三处精确剩余瓶颈：**
   - **首段两次 `IOB_MEDIA_UPDATE` 后的源相位失锁占全网 TX 过期的 `68.0%`（`119 / 175`）**：首段 `G` 过期 `53` 帧（`G305` `29`、`G301` `24`）、`T` 过期 `66` 帧（`T301` `24`、`T305` `42`），而第二段重新 `START` 重新按最新无线锚点计算初相后总过期立降至 `56` 帧（削减 `52.9%`）。根因是首段两次参数更新大幅平移无线事件相位后，`endpoint.origin` 仍锚在更新前 `START 1`（`G` 端 `wake_due` 正向锁相受 `2000 µs` 上限截断回退 `nominal`，`T` 端 `open_after − 1500 µs` 仅在流启动计算一次而未随新事件组相位平移），对应 `RT-05 / RT-10`。
   - **`T` 端开窗唤醒时 `s->rx` 已排空仍落入通道前 `AFTER_AUTH` 及 `2250 µs` 固定围栏推迟（`RT-09 / P0-3`）**：由于 `T` 端上一组 `rx_r1`（约 `open_after − 380 µs`）早于 `open_after + 63 µs` 已将 `s->rx` 排空，此时 `!channel.rx.stats.used` 为真，使 `T301/T305` 第二段仍有 `60/63` 帧走通道前 `CYCLE_AUTH taken` 并触发 `103/138` 次 `SOURCE_HANDOFF` 让行；且当 `sink_due` 落在 `open_after + 63 µs` 后 `2250 µs` 内时，静态 `2250 µs` 围栏未区分已备妥 PCM 帧的剩余提交预算，将领取推迟至 `open_after + 4.7～5.0 ms`（如 `T305` `SERVICE_REJECT` 票 `483/485/523/528/531` 进入提交时距 `through_us` 仅剩 `403～625 µs`）。
   - **单机会裸发下的空口与接收准入尾差（装载 `2227` → 正式交付 `2169`，差额 `58` 帧）**：两臂合计 `39` 帧未进入接收端重组/覆盖 STOP 边界、`19` 帧因 `push_late / dispatch_late / reject_invalid` 拒收；即便 `G301` 第二段达到 `297/300`（`99.00%`）装载，对端 `T305` 有效消费为 `292/300`（空口与 `r1` 准入损耗 `5` 帧），再次印证在 Host 调度跨过 `≥98.5%` 装载门禁后，最终冲击 `≥99.9%` 必须接通原厂反馈与有界自动重传（`ARQ-03～ARQ-10`）。
3. **归档结论与下一步收敛目标**：全网两臂合计应产网格 `2415`、实际生成 `2407`、跳格 `8`、原生装载 `2227`（`92.52%`）、TX 拒收 `180`（过期 `175`、忙拒 `5`；首败选窗 `135`、发布 `45`）、正式有效回调 `2169`（`90.11%`，含跳格 `89.81%`）、有效消费 `2169`、交付后播放过期 `0`、补零 `227`、回调越 `2 ms` 线 `48`。因首臂复位前缀空闲日志与启动单帧过期未过严格读者且四向尚未同时跨过 `≥98.5%` 稳态装载，本轮暂不升级整体交付基线（继续保留 REANCHOR `2202/2403 = 91.64%` 与 PRELOCK `2179/2370 = 91.94%`），但 **`OPENWAKE` 确立为后续调度迭代的新代码起点**。下一步围绕 `OPENWAKE` 推进：（1）`IOB_MEDIA_UPDATE` 生效后的 `G/T` 源准备相位在线重对齐（`RT-05/RT-10`）以削减首段 `119` 次失相过期；（2）对 `T` 端将常规待领帧统一收敛至通道后 `edge=1` 并把已备妥帧的 `2250 µs` 静态围栏细化为真实剩余提交预算（`RT-09`），使四向同步突破 `≥98.5%` 稳态装载与 `≥95%` 阶段交付门禁。

|目录（均在 `artifacts/ws63-audio/`）|SHA256SUMS 的 SHA-256|
|---|---|
|relay-openwake-sdk-20261231|fb8c1ad44ca23b5977a29d1539a40c0d739a7924bcbd81ac9cdfc3acf713a82d|
|relay-openwake-g305-20261231|7be7b97547910f4511a128c24884e606cef62b8ab03df79c5372c64b21bfd0ff|
|control-relay-openwake-g305-20261231-r1|963cca7dfdfef018e3625d96f67f1c160333d2aada41a1797621d5d5b059e62f|
|relay-openwake-g301-20261231|988c6b43bdbfebcc188e4f0716d359bc8de54c11b6efae39c644987bc8930351|
|control-relay-openwake-g301-20261231-r1|1b19ea9580785b81bd2d4ca0fd1dd21437a2c0c6bd4730c5d0f7576a8e4cd2e0|
|relay-openwake-20261231|d6e1a7e4920fd848458896b49603cebfabbe0ed064638b6dc1a4ef2d05e502e0|
