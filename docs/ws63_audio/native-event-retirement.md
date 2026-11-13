# 原生 EEQ 事件引用退休屏障

2026-11-13，接续 f263822d。上一轮为 progress：0ea9d426/f263822d 已提交调度租约及
六轮默认回归。工作前复核 HEAD/status/进程：无活动构建或硬件采集；原 .gitignore、
20 个 tools/iso_probe 文件、.agents/ 与 openspec/ 不属于本里程碑，保持原状。
M0～M5、业务自动初选/正常更新和新版低时延目标继续 ACTIVE。没有改 cache/r1/
2ms、credit、PCM 内容、无线 slot/guard/PHY 或标准56B OPEN。

## 为什么不是 START 游标或 pending0

现有真实 START/CANCEL 游标提供旧组的扩展 ordinal，供0x26 instant 选择。START
是在 programmer 中执行，返回后才 push EEQ；还不能据此认定旧事件引用已消失。
原生 scheduler 也会提前清 future pending。二者均不能充当 update.retired。

这一步补真实 EEQ 引用的生命周期屏障，是有效事件安装前旧引用检查的一部分，
不是完整安装器。必须继续分别处理 TX 节点/完成、RX 队列/重组/应用缓存、安全
及时间轴；没有用单一计数制造整体退休或开启 AUTO。

## 本机直接证据与推导

Controller libbgtp SHA-256：017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f。
ROM SHA-256：22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db。

| 类别/本机入口 | 观察与采用方式 |
|---|---|
| 直接反汇编：evt_prog_program_eeq | node+4（真实 environment）交给 callback，函数从该参数+8取得 dispatch；START 成功返回后才 push EEQ |
| 直接反汇编：原 start_cbk | 原生工作完成后按 env49 增 task header+7；本适配器只接纳已核验 step1 的组游标 |
| 直接反汇编：原 evt_cbk | 真实结束写 env148=info8，task+7非零则减1 |
| 直接反汇编：原 late_cbk/sket_cbk | 同样记录实际 event、减活动引用，具体寄存器使用a0而非normal分支的s0；不把它们叫接收成功 |
| 直接反汇编：原 cancel_cbk | 推进原 event/counter，没有 START 对应的活动引用；CANCEL 可结算该旧组但不伪造 END |
| 推导及代码前提 | 必须是实际 task==owned env、parent generation/installation 相同、原生结果和记录匹配，才接纳该 receipt；旧/未知调用不能证明新 owner |
| 工程策略 | 最多32个未完全结算 ordinal 的有界 bitmap；这不是硬件最大并发能力声明，超出只使屏障不可用，不增加媒体队列 |

证据由现有 audit_iob_abi.py --schedule-future-only 增补提取，保留原始对象、重定位、
各函数指令和实际 ELF programmer 链。当前文件目录 abi-iob-event-fence-20261113-r3。
原库/ROM未修改。r1/r2审计器误写 LATE/SKET load/store 的寄存器约束而失败，原
输出和日志保留；按实际指令纠正后r3通过，未把匹配器错误写成硬件/原库缺陷。

## 实现及 API 边界

platform/ws63_native_event_fence.[ch] 是实际生产固定存储账本。两个 native binding
分别持有自己的 next_group、settled_before、pending/completed bitmap 和各类
receipt计数。允许 END 乱序，只有连续前缀已经结算才推进 settled_before。处理
16位事件号回绕时只在已保存的32组真实扩展窗口匹配，不除时间、不从RX猜ordinal。
未知、重复、越窗、计数饱和或原生活动引用不符会永久拒绝该 installation 的证明。
不会据此重置原生计数器、释放资源、改 native 结果或触发应用成功回调。

platform/ws63_native_iob_config.c 的真实 START/CANCEL 完成处登记；END/LATE/SKET
wrapper 在原函数前后取得同一 owner token，原函数各调用一次。读取实际 native
header+7、env148、结果及 installation，回调执行期间重用handle不能由旧token认证新owner。高SDU已有RX
观察 wrapper 复用同一边界，不重复调用原函数/消费描述符。

- events_retired(handle,parent_generation,installation,through_group) 只在正确构造
  Host、活跃且健康/安全的对应原生 owner、连续旧组前缀已经退休时OK；未发生的
  END仍BUSY。新组可以继续有EEQ引用，因此不是全局停机/资源清零。
- events_read 是有界任务值快照，退休后仍保存原receipt直到slot重用；不是去读
  已释放env。接入原有退休输出一行 NATIVE_EVENT_FENCE，活动流没有新增printk。
- scheduler租约的reserve/refresh/final publish guard现在要求引用历史完整，活动
  计数吻合。允许已知旧引用继续运行，但不能在未知/溢出历史上发布需要将来fence
  的更新。发布后的retained和原end/destroy/deinit/LM门槛保持，不将本屏障当替代。

此接口只证明原生EEQ引用。即使normal receipt全部完整，也不证明TX ACK、对端
正式应用交付、PCM播放或新配置生效；LATE/SKET/CANCEL更不能变成成功数据帧。
正在运行的新PCM并不授权回收旧TX/RX，实际安装器还须组合独立资源fence。

该token是wrapper入口快照，不是scheduler生产时保存的generation。旧原生回调若在
完全重用后才首次进入，仍依赖原生stop/delete/全生命周期静止保证；本屏障没有
凭空给原生EEQ追加生产代次，也未证明所有嵌套IRQ/迟到回调边界。独立测试覆盖
的是旧token在owner替换后不能结算新账本，不能外推为完整跨重启证明。

## 工具和验证范围

build_audio 的 event-fence-link-audit 核对实际指令边：原 dispatch 到三个wrapper，
enter → original → leave 顺序、各一次、无 alias 递归；数据反汇编不当调用。普通
镜像的 END alias 与可选 RX 采样分开，旧 rx_event 检查只有在完整 common fence
调用链通过时才接受这一项；RX/ISR采样alias意外出现仍失败。旧manifest不重标。

event_fence_evidence.py复用已有reset/PCM boot选段和map身份，单独核对退休receipt
完整性、owner、活动引用归零、连续前缀和normal/late/skipped/cancelled计数。缺行、
重复、错误、溢出或输入SHA变化均失败；旧日志缺证不自动通过。不改control-result，
不把观察PASS写成ISO、PCM或M0～M5通过。读取依赖Python3，完全不操作设备。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --temporary-build --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_update_abi test_event_fence_evidence test_rx_event_evidence
python3 tools/ws63_audio/audit_iob_abi.py NEW_ABI --schedule-future-only --rom SAVED_ROM --layout-elf ACTUAL_ELF
python3 tools/ws63_audio/event_fence_evidence.py CAPTURE_DIR > NEW_REVIEW.json
```

以上无设备操作。已有serial_flash会覆盖授权应用/nRESET，control_campaign会复位
两板；只有软件同源校验、提交和安全边界后才执行。新固件的空ISO两角色先验证
严格首8/live图、receipt和安全退休，之后才320B/10ms/60ms基线两角色。高SDU仅做
编译/链接回归，不代替320B硬件，不改变当前主线媒体参数。

## 前期验证不足保留

r1两主机模型通过，但当时尚未将EEQ历史完整性接入租约最终guard；ISO两个SDK
通过，PCM构建在旧“普通镜像不得有任何RX alias”工具检查失败。原固件/日志不改，
未烧录r1。修复为独立common END fence的完整调用链审计，仍拒绝可选RX采样误开。
新增真实task/header模型替换租约中handle-only mock，r4定向旧销毁测试暴露活动
引用仍在；模型改为执行原END receipt后再结束，不放宽生产退休条件。r5定向通过。
最终以r2全量模型/SDK同源校验为准，不复用较早PASS冒充最终版本。

## 最终软件验证及预算

最终 host-iob-event-fence-20261113-r2 为421/421，pool-r2为422/422，ASan+UBSan；
172项相关Python工具测试通过。模型覆盖乱序END、32槽边界、未知/重复/缺失、
原生错误、活动计数或实际event不符、CANCEL、16位两次回绕、旧token/installation、
不同Host/ISR、停机及退休后快照。pure账本跑140000组，实际config/mock原生路径
跑70000组；不把模型数量当硬件或全部IRQ/安全路径证明。

最终六个默认SDK采用r2，另一个high node1编译/链接采用r3，共七个成功镜像。
330项组件输入与两最终模型和当前源码逐字节匹配。r2高SDU仍被旧安全审计要求的
start_owned直接调用链拒绝；原FAIL保留。核对实际channel→start_into→实时翻译/
私有安装两条必要边，加入缺边/未调用旧符号/数据伪指令反例后，原ELF只读重放
成立；再独立r3重建通过全部原安全检查。未改C源码、未把旧失败manifest改PASS。
高SDU仅此编译/链接检查，未烧录，不代替320B或加密PCM硬件。

各ELF实际dispatch→enter/original/leave及原生结束链审计通过。普通镜像的可选
RX采样仍关闭；high仅一个实际原函数转发。原生helper的events_retired及future
发布路径默认仍GC/未注册，因此本阶段软件不能称实板query/安装/AUTO通过。

两个event_fences对象实际总96B（0x60），没有新PCM池、任务、定时器或堆分配。
相对上一默认候选PCM组件SRAM输入由105458增为105554B，其中可写105526B；
ISO为90054/90042B，SSAP61384B。high148363B属不同配置，不和默认总RAM混算。
代码/只读另计，均不含整机RAM、EM、堆、对齐填充或任务栈完整峰值。
默认ISO/PCM selected OPEN仍2816B，SSAP NOT_LINKED；high2864B单列。实际入口
帧：event_enter48、leave16、三个普通wrapper各32（high END48）、program16、
complete16、check为无栈leaf、events_read32、map_report544B。不是机械相加后的
系统峰值；编译器.su/真实ELF/static报告保留，未证明完整IRQ/ROM/WCET上界。

签名SHA-256：
- build-iob-event-fence-iso-node1-20261113-r2: 39a4fb09f41d441e4fdb3f9f531d9a0e520ea6aa18fd4c29110374ad661c985d
- build-iob-event-fence-iso-node2-20261113-r2: f7aa9ad43cf5549e89fefe9c15ffed78299cfd8205c956729c7ea3fa65f7b89e
- build-iob-event-fence-pcm320-node1-20261113-r2: ca2902ea7cc074931469b990e4724cc0402407bd52926a4fea0b8cb1f574ac56
- build-iob-event-fence-pcm320-node2-20261113-r2: 1c052df800268dfd4a6abb58d88c74814c30314ce5fb746b9de7103ffe214884
- build-iob-event-fence-ssap-node1-20261113-r2: 82d5edd63c2c454aa264f7f086a5d3cdeaaf44b5b01cf8698e0a41ac2df5fc68
- build-iob-event-fence-ssap-node2-20261113-r2: e52551a9aab75148e259dfe192705e88109f5a55ff4595572cbd7beeee12952e
- build-iob-event-fence-high-node1-20261113-r3: 376124826aaf1fc52fa80fdd00330ac9ed83ad654f8e6ec9c3a856786be1d95d

最终软件核对：iob-event-fence-software-review-r1.json；准确构建argv及早期失败在
iob-event-fence-build-commands-r1/r2.json、build-final-r1.json和high-build-command-r3.json。
软件封存位于 iob-event-fence-software-evidence-20261113-r1/index.json。源码commit
随后通过release-binding绑定330项已提交字节，不改dirty build原base_commit。
旧六轮硬件索引628/628重新核对。新镜像尚未烧录，不继承旧固件的硬件通过。

## e082c8d5实板结果：默认路径的真实receipt

源码提交 e082c8d57a10b2153d0a682166d301df78127e95；release-binding-r1将330项
已提交组件字节与最终模型/镜像逐一绑定，软件索引8309/8309后才烧录。依次空
ISO双角色、默认PCM双角色、普通SSAP双角色，六轮均完整采集45s且工具终态，
每轮确认前轮安全退休才复位，没有烧录high候选或失败镜像。

- 空ISO：G301/T305和G305/T301每端各106次事件，合计424。原控制、原READY
  plan、严格首8/live图/完整reservation/readback、STOP/RELEASE资源检查PASS。
  每端next=settled=normal=106，active/pending/completed/fault均0。
- PCM：两角色每端各331次原生事件，合计1324；同样map/receipt/资源观察通过。
  G301/T305的正式回调为300+300，消费294+297；G305/T301回调299+300，
  消费293+297。内容错误、重复、ISR应用回调、补零、native RX错误均0。
- 普通SSAP：两角色原PASS及只读重放一致，只是普通连接/服务/方法/事件/属性/
  配置基础冒烟，不是完整普通SLE/安全测试集，也没有伪造不存在的IOB账本。

八条ISO/PCM板端记录共1748个实际原生事件引用，均normal END，next/settled
总计1748且残留0。没有硬件LATE/SKET/CANCEL/丢回调/溢出正例；这些仍是模型覆盖。
实板执行了账本及原生回调/任务快照；专用events_retired Host query及future租约
发布在默认镜像仍GC/未注册，不称它们的实板运行分支已通过，更不称新配置已生效。

1209次生成/提交、1199正式有效回调（383680B）、1181数字消费；10服务STOP丢弃、
18回调后STOP取消，两层计数闭合。这不是逐帧事件一一对应或稳态99.9%交付证明。
1209TX安全退休、credit归还，free2/queued/inflight/done0及RX释放账通过。全部TX
仍UNCONFIRMED，不能以normal END或资源归还改成发送成功，两轮原PCM总FAIL保留。
既有报告顺序/源语义旧判据与v2/actual-time1独立审查分别保存，没有放宽门槛。

实际源首末时长：G301 2.989834s、T305 3.039936s；G305 2.989813s、T301
3.029955s。45s为各轮观察窗口，不是持续PCM时长。消费校准E2E仍NOT_PROVEN，
没有将本地RX→sink当跨端源生成→消费。无新的补零正例，历史六补零不结案。
Host峰值四板分别3368/3368/3540/3732B，配置8192B；有限观测不是WCET、异常/
加密全路径或栈安全上界，也未做OFF/ON因果对照来解释不同峰值。

原始证据和复现入口（均在artifacts/ws63-audio）：
- iob-event-fence-{iso,pcm320,ssap}-hardware-g{301,305}-20261113-r1.json 保存完整
  flash/capture/observer argv、终态、映像SHA及安全边界；对应control-*目录有原
  UART/control-result、map/events/pcm独立JSON。
- iob-event-fence-hardware-review-r1.json独立重放全部6轮、校验flash及6份manifest，
  与原结果逐字节/结构一致；所有FAIL保留。
- iob-event-fence-hardware-evidence-20261113-r1/index.json封存原始数据/命令/工具
  及说明，排除当时仍写的自身stdout。软件与硬件SHA完整性不是验收PASS。

正式设备复现依次使用已提交源码和构建清单的新输出名：
```sh
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/iso_probe/serial_flash.py SERIAL BUILD NEW_FLASH_DIR --entry ws63-audio --baud 460800
/home/sanchuanhehe/.hs-fbb/venv/bin/python3 tools/ws63_audio/control_campaign.py NEW_CAPTURE --node1-build G_BUILD --node2-build T_BUILD --client-serial G_SERIAL --seconds 45 --full-window
python3 tools/ws63_audio/channel_map_evidence.py CAPTURE
python3 tools/ws63_audio/event_fence_evidence.py CAPTURE
python3 tools/ws63_audio/pcm_review.py PCM_CAPTURE
```
SERIAL仅23121301/23121305；只读分析不操作设备，flash/campaign会覆盖应用/复位。
失败安全退休/receipt门禁不得继续复位掩盖，完整编排及原argv在封存脚本与receipt。

下一工作仍是同一个工程：组合TX/RX/重组/应用的旧引用fence，落实有效事件的新
配置/PHY安装与实际readback、nonce连续性、旧/新时间轴，再注册唯一service/
planner业务初选和正常AUTO更新。不能用当前normal-only短测替代这些路径；
安全/恢复、普通SLE完整集、校准时延、每角色1h/24h、1000启停/100恢复仍未完成。
原ea9缺首事件证据FAIL及原map20轮边界保留，M0～M5继续ACTIVE。
