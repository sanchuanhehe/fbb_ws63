# 原生调度更新租约与安全退休

2026-11-13，接续 cb26c7bb。工作前核对 HEAD、status 和现有进程；最终构建完成后
没有活动构建、烧录或采集。原 .gitignore、20 个 tools/iso_probe 文件、.agents/
及 openspec/ 未纳入本修改。M0～M5/AUTO/低时延工程继续 ACTIVE。

## 与父信道图问题的关系

首事件 live map 观测已在 9898703c 独立提交，完整 reservation 绑定及最终安装屏障
在 b6c2d2e，初始父 MAP 真实事务在 2fa777b2。20 轮交替空 ISO（每角色 10 轮，
4266 次事件回调）及后续同配置 PCM 记录见 initial-parent-map-contract.md。最近
5bbe 默认候选双角色空 ISO 和 PCM 见 iob-update-owner.md。没有重复这些已完成
工作，也没有把原 ea9 G301 失败改判；它缺首事件 live 证据，历史根因仍 UNKNOWN。
本组不改 56B OPEN、PCM 内容、cache、r1、2ms、credit、无线 slot/guard/PHY。

当前工作是后续正常参数更新的前置资源互斥：T 获取/漂移跟踪和 future update
共用一个原生 scheduler pending 槽，不能各自看到空闲便发布。它不代替首事件
map/父身份/安全/资源复核，更不是完整 0x25/0x26 或 AUTO 实现。

## 本机证据与实现选择

本机 libbgtp SHA-256：017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f。
保存 ROM SHA-256：22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db。

| 证据类别和入口 | 含义 / 实现位置 |
|---|---|
| 直接反汇编：abi-native-tx-r1/evt_task_gle_iob.c.obj.asm 的 end_process | 调用 evt_task_comm_task_end，设置 env80 bit0，仅 active byte7=0 时发 B004B；新 wrapper 原函数只调一次，再记录同一代次/installation/lease 的结束见证 |
| 本机 ROM/ELF：evt_task_comm_task_end → evt_sched_delete_task | 保留原原生结束链；config-link-audit 验证实际指令调用边，不以同名符号或数据区域代替 |
| 直接反汇编：原 destory 释放 env，未自行终止 scheduler | destruction alone 不授权租约归还；必须另有原生结束见证、实际成功 destroy/deinit 和 event/LM 消失 |
| 已核查 scheduler producer/consumer，详 iob-update-owner.md | pending70 清零/raw54 变化发生在提前准备阶段，不能证明媒体生效或安全退休 |
| 工程策略：最长 2s 绝对租约期限 | 不是标准定时器或 WCET；到期也不强制释放可能被引用资源 |
| 模型 / ELF 静态证据 | 不等于 Controller 真机 future 更新、安全时延上界或完整生命周期硬件验收 |

原反汇编和调用链在 artifacts/ws63-audio/abi-iob-scheduler-pending-20261113-r1、
abi-native-tx-r1。没有将 Hi3322/WS53 位号或时间单位套入 WS63。

## 代码契约

platform/ws63_native_iob_config.[ch] 为每个真实 installation 保留独立受 IRQ 保护的
租约（两槽共 64B）。token 包含 parent generation、installation、handle、sequence，
绑定原构造 Host；不暴露给公开音频句柄。reserve 拒绝旧身份、原生 pending、初始
获取或跟踪更新未完成、无有效 schedule、错误容量和期限。refresh 通过仍有效的
binding 读取原生快照，不使用销毁后借用的 env，也不延长期限。

publish 必须携带上层内部 guard，继续核对已接受事务、父连接、完整 map 窗口、
无线时间、安全 epoch 和资源；此模块不替其完成准入。在同一排他边界再次核查
身份/活性和实际 TCXO 期限，再调用真实 future primitive。发布后任何失败仍
retained=1；不能重复发布、清零 pending 或按时钟已过推断完成。guard 重入 release/
publish 被拒绝。原生函数不持有栈上 request 指针，但可能持有 scheduler 状态引用。

T 持有租约时，在原 acquisition producer 之前 gate；跟踪暂缓新居中更新，但有效
RX 的监督更新时间仍保留。ISR 没有应用回调、打印、堆分配或新增 PCM 队列。
同一 binding 的新租约不能覆盖未退休旧租约；held tombstone 阻止 slot 重用。

未发布租约可撤销。已发布租约目前只允许原生 end 见证 + 成功 destroy/deinit +
event/LM 都消失后 release。故意绕过 end 直接销毁的模型保持 held/fault，不能把
全局 cleanup、pending0 或对象消失当安全。尚无活跃链路上的旧引用退休 fence，
因此这些 API 默认不注册到 update owner，也不能用于宣布运行期切换完成。

platform/ws63_native_channel.c 对明文/加密均无条件执行 reap_configured。held 时
不设置 native_retired、不 unbind；本地停止沿用原绝对期限，对端停止/父断开先
建立一次 2s 期限再等待，不逐 poll 延长。期限超时保留故障；迟到清理不能抹去
TIMEOUT。模型入口时刻覆盖不能当慢回调、IRQ、ROM 全路径实时上界证明。

## 验证及保留的前期不足

最终 host-iob-schedule-lease-20261113-r3 为 419/419，pool-r3 为 420/420，ASan+
UBSan。新增模型执行真实 config 和 future helper，原生 list/时间/回调显式建模；
覆盖获取/跟踪互斥、有效 RX 监督、过期/clockback、输出别名、guard 重入/销毁、
发布后错误、pending0、旧 generation/installation、LM 残留、无 end 故障保留、
STOP/peer cleanup 超时和迟到退休。不是原生 RF 执行。135 项相关 Python 测试通过。

r1 的模型/SDK 通过仅覆盖较早源码；后续补 guarded refresh 和 held reaper。r2 又
被实际 ELF 调用边反查发现 plaintext channel 的 #ifdef 编译掉 reaper：原结果
保留，新增 iob-schedule-lease-reap-backtest-r1.json 明确拒绝四个旧 ISO/PCM ELF。
r3 移除该条件并补实际 channel/STOP 模型及 ELF 指令边检查。r1/r2 均未烧录，
不能改写为硬件失败或用它们替代最终 r3 同源证据。

六个最终 build-iob-schedule-lease-{iso,pcm320,ssap}-node{1,2}-20261113-r3 SDK
exit0，327 项组件输入与两主机模型和当前源码逐字节匹配。ISO/PCM 实际 channel
→reaper、三个原生 end 调用者→wrapper→original→scheduler delete，以及获取 gate
在原 producer 之前，全部静态检查通过。SSAP 没有 channel owner，明确 NOT_LINKED。
private reserve/publish/release 在默认镜像被 GC，未注册运行期 update。

静态分账：PCM SRAM 输入段 105458B，其中可写 105430B；相对 5bbe 增 64B，对应
两租约槽。ISO 89958/89946B，SSAP 61288B；代码/只读另计，不是整机 RAM、任务栈、
动态峰值或 EM。六份 stack 审计 ISO/PCM selected OPEN 2816B，SSAP NOT_LINKED。
入口 reserve144/publish80/status96/lease_live64/guard32/gate16/end32/reaper32B（node1
编译器记录或真实入口帧）；不是机械相加峰值，node2 缺新增 .su 不填 0。详最终
review 中实际每 ELF 数值。未证明 IRQ/ROM/间接调用栈或调度 WCET 上界。

签名 SHA-256：
- build-iob-schedule-lease-iso-node1-20261113-r3: e0cbb1ee58ec03bdaeb7e41ae96444363b03683ec89b00ef7953fc8923f544e0
- build-iob-schedule-lease-iso-node2-20261113-r3: 7c6338510b00a9e8443960e592d8735f5047c08980f3282773714241f02163a7
- build-iob-schedule-lease-pcm320-node1-20261113-r3: 583784d4e102569456079c35cb48f21721b3808aed6b83a33ea537de7a6e24f5
- build-iob-schedule-lease-pcm320-node2-20261113-r3: 743ba7ef8b4692c6665b6049c4e4a122b4899108c76ef881e2fab59336a6ebcf
- build-iob-schedule-lease-ssap-node1-20261113-r3: e7d547baf578e24da8cc404c1a3b2ac091d6ff22d0e81c133254b27ee3009459
- build-iob-schedule-lease-ssap-node2-20261113-r3: 869e01e47c9610249b8810b2cc83e9e4f2da41a1993921400524283d8521e64d

最终独立软件核对：artifacts/ws63-audio/iob-schedule-lease-software-review-r2.json。
软件封存：artifacts/ws63-audio/iob-schedule-lease-software-evidence-20261113-r1/index.json。
源码提交号在后续 release-binding 中绑定全部 327 项已提交输入，不改写原 dirty
build 的 base_commit 或 manifest。原硬件证据 532/532 重新核对，完整性不代表新分支通过。

## 复现与接续

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --temporary-build --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_profile test_control_campaign test_update_abi test_stack_audit test_stop_probe_link test_iob_clock_audit test_initial_map_abi test_open_map_abi
python3 tools/ws63_audio/stack_audit.py BUILD_DIR artifacts/ws63-audio/NEW_STACK
python3 tools/ws63_audio/verify_evidence.py build BUILD_DIR/manifest.json
```

六 SDK 的原始 argv、顺序和 exit 在 iob-schedule-lease-build-commands-r3.json；更换输出名
使用同样参数重建。工具仅主机/文件操作。已有 serial_flash.py 会覆盖授权应用并
nRESET，control_campaign.py 会复位两板；当前软件提交前没有新烧录。

接下来仅默认兼容性回归：两角色空 ISO 先检查原控制、首8/live map、完整区间和
资源账，安全退休后才两角色 320B/10ms/60ms PCM，再做基本普通 SSAP。每个阶段
保留原 verdict，不把一次 RX 当首图一致，也不把原 PCM FAIL 改 PASS。由于默认
没有持有/发布新租约，这些回归仍不能证明实板 future 分支正确。真正有效事件
配置/PHY 安装与读回、活跃旧引用/nonce/RX/TX fence、唯一 service/planner 注册及
业务 AUTO 仍待实现。完整安全、恢复、普通 SLE、校准 E2E 与长测继续未完成。

## 烧录前封存索引纠正

软件提交为 0ea9d426301011d1dfdb6b931a9c0022995d6874。首次 release-binding 预检
发现软件 freeze 的 glob 纳入了仍在写入的自身 stdout，原 index.json 实际重放为
12950/12951；因此该预检停止，没有操作设备。原索引、失败核对 JSON 及最终
stdout 保留，仅对已结束的该 stdout 更新哈希形成 index-r2.json，12951/12951。
固件/源文件/测试结果均未修改或重标。iob-schedule-lease-release-binding-r1.json
使用修正索引，将全部 327 项已提交组件字节绑定到最终 r3 产物，才开始烧录。
后续硬件封存明确排除正在写的自身 stdout，不将这一辅助索引问题算硬件故障。

## 当前提交的默认实板回归

在 release-binding 校验后，依次 empty ISO 两角色 → PCM 两角色 → 普通 SSAP 两角色，
六轮工具均正常退出；每轮烧录/复位元数据与对应签名镜像 SHA 匹配。没有打断已有
进程，没有在缺少前轮安全退休证据时继续复位。各轮完整捕获 45s，源实际首末时长
另列，绝不当持续 45s PCM。源码均为 0ea9d426，不将未提交文档或原 dirty base 当
另一个固件版本；所有六个 SDK 的 327 项组件字节与 release-binding 一致。

| 当前候选轮次 | 原结果 | 实际范围 |
|---|---|---|
| 空 ISO G301/T305 | PASS | 每端107次事件；首8/live/身份/effective、完整reservation/readback及STOP/RELEASE资源检查PASS |
| 空 ISO G305/T301 | PASS | 每端107次事件，同样严格检查PASS |
| PCM G301/T305 | FAIL保留 | G收到302/消费295、T收到300/消费297；源G300帧2.989759s、T307帧3.059690s |
| PCM G305/T301 | FAIL保留 | G收到299/消费293、T收到300/消费297；源G300帧2.989861s、T304帧3.029945s |
| 普通 SSAP G301/T305 | PASS | 普通连接、服务发现、方法/属性/事件/配置交互基础冒烟，未启ISO |
| 普通 SSAP G305/T301 | PASS | 同样基础冒烟，非完整普通SLE验收 |

所有四个 ISO/PCM 采集的原 READY plan 检查和独立首8/live观察均通过，无 known map
边界重叠/readback fault。当前两轮空ISO合计428事件，不冒充当前固件各10轮矩阵。
先前2fa候选的20轮矩阵完整性重新核对1240/1240，结果/版本保留，不重跑同源旧轮。
原 ea9 单轮仍无首事件证据，不能用本次同图样本补成其根因证明或改写原FAIL。

PCM仅明文320B/10ms/60ms。合计1211次实际生成/提交、1201正式有效回调（384320B）、
1182数字消费；10帧服务STOP丢弃，19帧回调后STOP取消。以上计数闭合，不能扩展成
逐帧因果证明或稳态99.9%交付率。内容错误/重复/ISR应用回调/补零/native RX错误均0。
1211 TX安全退休、credit返还，四条ledger均free2、queued/inflight/done0，无未回收
RX队列。四板Host实测peak3368/8192B，是短测工程余量，不是全路径上界。

全部1211 TX仍UNCONFIRMED；safe retirement不证明空口成功或对端交付。两原PCM
总FAIL保持，pcm_tx_success及既有报告顺序/源语义旧检查的失败与独立v2/actual-time1
审查分列；没有只改验收器让当前轮通过。数字消费仍unverified、校准E2E未证明，
没有用本地接收→消费代替源生成→消费。未启default-zero专用观测，因此没有新的
补零正例/历史六补零归因结论，也不能用这几轮无错误证明无线异常已解决。

实际命令、flash/reset/image SHA、两端原UART、原control-result及独立重放：
- iob-schedule-lease-{iso,pcm320,ssap}-hardware-g{301,305}-20261113-r1.json。
- control-iob-schedule-lease-{iso,pcm320,ssap}-g{301,305}-20261113-r1/。
- iob-schedule-lease-hardware-review-r1.json（原结果只读重放及6份manifest校验）。
- iob-schedule-lease-hardware-evidence-20261113-r1/index.json（原始证据及编排脚本）。

复现使用六SDK清单的argv，serial_flash.py SERIAL BUILD NEW_DIR --entry ws63-audio
--baud 460800；随后control_campaign.py NEW --node1-build G_BUILD --node2-build T_BUILD
--client-serial G_SERIAL --seconds 45 --full-window。实际CLI各参数是独立token；完整
可执行argv保存在每份receipt/campaign，避免从本文换行误拷。flash与campaign会
覆盖应用/复位设备；独立channel_map_evidence/pcm_review/verify_evidence不操作设备。

默认future lease API仍未注册，所以本组只能验证共享end/gate/reaper的默认兼容性，
**不能证明持有/发布新租约的实板分支、0x25/26实际配置生效或AUTO**。接续必须完成
活跃旧引用fence、实际配置/PHY安装与readback、时间轴/安全连续性及唯一service/
planner接入；安全/恢复/普通SLE完整集、1h/24h和M5次数门槛全部仍ACTIVE。旧FAIL、
原M0～M5、新版低时延目标和本阶段参数冻结规则保持。
