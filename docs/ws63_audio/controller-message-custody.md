# Controller 原生加密消息所有权：派发与实际释放

2026-11-15，基准6056f8fe；当前goal **ACTIVE／未完成**，范围契约16b2c50d不变。
这是安全回收的一个独立软件里程碑，不是完整安全自动恢复，也不替代STOP尾帧、
补零逐帧归因、发现/历史设备、单向配置、实际无线更新/AUTO或高带宽低时延目标。
本阶段不改PCM、缓存、r1、本地2ms门槛、credit、无线时隙或验收器原门槛。

## 证据及时间/所有权边界

原Controller库SHA-256 `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`；
ROM `22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。
审计复用既有对象/精确FUNC范围，未修改库、ROM或备份。

| 直接本机证据 | WS63选择／实现 | 实际验证边界 |
|---|---|---|
| ROM13f510..13f562：g_fsm_main1827e4+12为消息队列；raw+12查表，table+12函数、+16上下文 | AUTH构建用source `__wrap_fsm_common_msg_process` 保留FIFO、native IRQ与原处理函数/上下文 | 主机模型、两个ELF及13项ROM见证；不是全ROM调用图 |
| 返回0或无handler才走dts_free；1/2不由框架free；负数/≥3走env+24异常策略，异常返回后也不自动free | 20个**元数据票据**在原queue pop前登记。保留/转发不退休；handler自行free且返回1/2可按真正释放对账 | 返回/forward/异常/保留/满表模型；没有新增payload队列或native容量 |
| 原AES完成在callback之后发owner/basic及self消息；RAM完成也发owner，单看任务pending0不能涵盖消息 | 选择source或destination为0x39ffff的原生消息；已登记消息转发到其他服务仍保留同票据 | boot累计，generation只是最终采样关联，不声称逐消息父代次已确认 |
| dts_malloc helper1365f6按g_macro_cfg_flags18024c bit12选择0或12B debug前缀；13668c free对应减12 | 模式启动时固定、调用中复核；头仅读原生字段，无key/载荷复制 | 正/负debug模式及嵌套IRQ模型；不是允许运行时切换allocator模式 |
| ROM136706→13668c→固定跳板14cec8→osal_kfree→LOS_MemFree；原osal_kfree丢弃结果 | 条件wrap **LOS_MemFree**，不是递归wrap固定的__wrap_osal_kfree；未跟踪分配原样透传 | ELF独立核对跳板、系统池/指针转发及原内核调用；失败保留故障/债务 |

OSAL源码pin `562f71ac240165c8621e0235d45ff31c5ec3ed32b8105436b3f3ab6ad06ac7f1`；
LiteOS bestfit los_memory.c pin `3b258b0be66244954f3f6f2a774677fa61db966f68c0d389340ba20f8a22e32a`。
其LOS_MemFree以LOS_OK(0)表示成功，原内核源码未修改。编译见证不是执行内核错误出口的证明。

## 实现契约

`platform/ws63_native_crypto_messages.[ch]` 只编入原parent-auth路径：

- 原生任务6身份在首次真实派发绑定；其他任务、IRQ派发及递归派发拒绝并锁存fault。
  native内部callback亲和性不改；公开PCM应用回调仍在任务上下文。
- 登记后才pop原队列。票据满时保留原queue head、拒绝继续、锁存fault，不drop、不假free。
  20是观察票据容量，不是扩展原生queue或发送credit。
- `LIVE→FREEING→FREED` 以实际内核返回为界。进入实际free前交出地址查询身份，保留不可复用
  serial/票据和pending；地址回收后不再解引用raw。活动handler结束前即便已free仍保留债务。
  实际free失败隔离该地址、锁存fault、不重试、不伪造退休。
- handler已free却返回框架free或异常处理，阻止第二次使用旧地址并报告故障；普通未跟踪消息
  沿用原native策略。这不是通用堆损坏/任意double-free检测器。
- 父材料确认/退休复用 `parent_auth_queues`，补message pending/dispatching/freeing门禁及原
  queue有界扫描。最多检查20个原生头，超出为BUSY/scan_incomplete；后续完整快照可重新判断。
  非crypto消息仍可能产生新工作，扫描不到尚未入队的private producer：**不是future fence**。
- 无活动流printf。现有安全退休入口输出一次 `SECURITY_CRYPTO_MESSAGES_RETIRED version=1`；
  不记录地址、key、结果字节或逐帧PCM。统计为boot累计，retained是历史保留次数。
  `crypto_message_custody_version=1` 为双端强类型构建/捕获契约，旧记录不追认为有本门禁。
- 原secure recovery禁用和单次鉴权限制保持。ECC/引擎、未来来源闭合、所有旧tag/handle代次、
  reset/terminate完整入口屏障仍待实现。私有材料清零不等于上述工作均已完成。

## 软件验证（与实板分账）

- `crypto-messages-host-20261115-r4` **673/673**；扩大存储 `crypto-messages-pool1440-host-20261115-r4`
  **674/674**；ASan+UBSan，因既有ptrace限制LSan关闭。32个新增生产C模型覆盖正常1000次、
  queued/private边界、返回1/2、forward、异常、handler自free、地址复用、实际free失败隔离、
  错任务/ISR/递归、满表、queue形状、mode变化及debug嵌套IRQ；另补父材料BUSY/RESOURCE不清除。
  模拟原生堆/队列/调度，不执行ROM、AES或空口。
- 工具最终全量 **1074项**（见封存logs）；synthetic编译/ROM反例、typed快照及原验收器均保留。
  负例抓到“只检查8B范围而非跳板首指令”的不足，已收紧；原失败日志保留。
- `build-crypto-messages-secure320-node{1,2}-20261115-r4` 和默认selected320-node1-r4 **3SDK**；
  AUTH要求14项新编译见证；两个最终ELF独立13项ROM+14项链接审计，包含原系统池传参。
  默认bin/sign/pkg及完整ALLOC/PT_LOAD与6056默认对照严格等价。不是普通SLE新实板回归。
- 组件SRAM输入111863→112273B，writable111835→112245B，**+410B**；带初值stats的TCM另+88B（冷报告计入SRAM），
  writable输入合计+498B，不含对齐、任务栈、动态堆、Controller EM或完整厂商栈。不是整机RAM预算。
- 所选OPEN入口累计2864B、退休报告112B不变；新dispatch/enroll/deliver/free/gate各入口32B，
  retire0B。不是整个IRQ、ROM/内核/间接调用或安全路径峰值上界。
- r1候选SDK因报告被编译器拆分为part.9而审计拒绝；固定报告noinline/noclone后正常。
  r1/r2/r3候选、旧工具负例及旧失败不删除；r3→r4为收紧后端传参静态见证的最终构建。

软件提交时尚未实板，后续实测见下节。6056的四端正常AES64各1次、正式1181=消费、18尾帧全DRAIN，以及
19补零/15native错/4拒绝、两轮原总FAIL、TX1206全UNCONFIRMED仍属于旧固件，不能移作本候选结果。

## 证据、重现及下一安全边界

软件封存 `artifacts/ws63-audio/crypto-messages-software-20261115-r1/`：源码、全命令、ELF/map/
固件、模型/JUnit、独立分析及哈希index；`release-binding.json` 绑定本次本地源码提交，不推送。
最后sign SHA见该review/构建manifest，不用旧文件同名推断来源。精确ABI和预算分别在
`abi-crypto-messages-node{1,2}-20261115-r4/`、`stack-crypto-messages-node1-20261115-r4/`。

```sh
python3 tools/ws63_audio/test_host.py FRESH --sanitize --temporary-build
# 第二次独立输出名另加 --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test*.py'
python3 tools/ws63_audio/audit_crypto_messages.py FRESH_ABI --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin --elf artifacts/ws63-audio/build-crypto-messages-secure320-node1-20261115-r4/ws63-audio.elf
python3 tools/ws63_audio/crypto_message_evidence.py artifacts/ws63-audio/FRESH_CAPTURE
```

先正常新鲜配对/加密320B两角色，确认真实非空消息和内核free/任务上下文对账；空计数为
NOT_EXERCISED，不能当通用消息隔离通过。之后继续未来producer关闭和旧代次屏障，再安全恢复。
不以本安全支线长期替代既定数字协议/STOP/补零/发现/历史/单向/实际更新与AUTO、安全负面、
普通SLE/第三方/长测。高48k24stereo双向加密、5ms/1440B、校准数字E2E≤30ms及全部未修订
M0～M5仍未完成；320B只是回归，TX安全退休不等于ACK/对端交付，UNKNOWN不命名为空口丢失。


## 0bec0eac 两角色实板接续（完整goal仍未完成）

源码/观察器均 `0bec0eac34cfd4f754db578226eddc4c8dee1a2c`；同一r4候选依次
G301/T305、G305/T301，各新鲜烧录/nRESET和正常配对，45s为**观察窗**，不是持续PCM时长。
未改PCM/缓存/r1/2ms/credit/无线参数、未移除secure recovery或单次鉴权保护。
原总判据两轮均FAIL，七项False全部保存，没有通过改验收器追认PCM全通过。

| 角色／板 | 实际消息enrolled=framework_free=内核freed | 正式RX=消费 | 补零 | native RX错误 | 提交拒绝 | STOP尾帧排空 |
|---|---:|---:|---:|---:|---:|---:|
| G301 | 7 | 290 | 9 | 8 | 0 | 4 |
| T305 | 7 | 294 | 6 | 6 | 4 | 4 |
| G305 | 7 | 302 | 0 | 0 | 0 | 7 |
| T301 | 7 | 300 | 0 | 0 | 0 | 4 |

- **28条真实非空原生crypto消息**，四端各owner6/high1，handler均正常框架free，
  pending/dispatching/freeing/free_failed/rejected/fault、末次queue/selected和last_free均0。
  4333次有界扫描未发生scan_incomplete。此为boot累计、按源/目的服务筛选的消息，
  没有逐opcode/父代次记录，不称每种owner/self/DM路径全部覆盖。
- 转发、返回1/2保留、自free、异常、满表、实际内核free失败、mode变化、取消/并发/旧代次
  **本轮均未实板覆盖**；这些仅有模型/静态证据。相应retained/redispatched/exceptions为0，
  不把0写成这些分支已硬件通过。future producer/engine/所有消息与旧代次屏障仍未闭合。
- RAM80/AES64/OS worker各4次正常真实生命周期，均pending/fault0；原生HCI节点302实际
  free返回，信封302执行/退休。AES4333快照仍全空、max0，但AES任务票据记录实际4次IRQ/
  callback/free：空轮询不是没有AES，也不是引擎时长证明。
- **1186正式应用回调=1186实际数字消费**，内容错误/重复/ISR应用回调0；19个已交付尾帧
  全DRAIN，尾帧cancel_before/cancel_after/expired0。不是取消尾帧伪报消费，也不覆盖远端
  STOP/慢sink/超时等全部启停边界。
- **15补零、14原生错误、4提交拒绝**保留；计数不能逐帧归因，UNKNOWN不命名空口丢失，
  未核实的原生错误位不命名CRC/MIC/flush。首组失败更多、第二组无补零的有限顺序短测，
  不足以判断板号/角色、环境或本次消息插桩为因果。无交替AB根因结论。
- TX1207全部安全退休、全部 **UNCONFIRMED**；native FREE2、q/inflight/done0，公开池/borrow0、
  credit2，最终native/TXPD/buffer/associated归零。安全退休和归还额度不等于空口ACK或对端交付。
- RX offered=freed1194，copied=copy_retired1190、paused blocked4；service1190=stopped4+
  pushed1186。TX减native入队13仅为计数差，不写成13个空口丢包或补零逐次结案。
- 实际源first→last/first→closed：G3012989680/2999839µs、T3053040002/3058280µs、
  G3052989589/2999620µs、T3013049910/3068368µs；每端约3s，不能拿45s窗口计算持续运行。
  有限Host水位3432/8192、overflow0，不是Controller/IRQ/全安全路径最坏栈上界。
  校准E2E/外部LA未执行、verified0，不报告30ms/99.9%/长测通过。

最终sign SHA-256：node1 `1fb984bd8ccb970cda44fb013a69d420f381fb79d212700d9684bd5fac845a15`；
node2 `a82bf053b7160e25578514b3da29051c13b38d378fbb71fd6eafe1fa75a30142`。

`control-crypto-messages-pcm-g{301,305}-20261115-r1/` 保留原UART/总FAIL/七False、每端
正式回调/资源/map/STOP和原生消息独立结果；`crypto-messages-hardware-20261115-r1/summary.json`
保存全部端点、源时长与未完成边界。硬件index114项，SHA-256
`0db1a9da968c5630e972c26b7f91aee99fb622ef454f94a3d970b11c3b187133`；额外附录单独index，
含复现driver、源码/固件绑定和独立复核命令。不覆盖软件10374SHA或旧失败。
附录14项index SHA-256 `2d67f1e58fffe5a106280f308d8dc53fd8dbeb80f0148470109232026462f412`。
附录前两次只读自检因文本scope/旧字段名及累计term_queued误作当前队列而拒绝；按源码
区分实际queued0与历史terminate计数后，另要求正常(term_queued,term_ack,term_rx)为
(0,0,1)/(1,1,0)、term_failed0。保留两次脚本/原因，不改原总判定或设备状态。

下一步只将“普通非空消息正常释放”记为有限实测进展，继续未来来源关闭及旧代次隔离，再
进行安全软件恢复；不将物理复位当软件恢复，不提前解除guard。STOP/补零逐帧、发现/历史/
单向、真实0x25/0x26更新与AUTO、高stereo双向加密5ms/30ms、安全负面、普通SLE、第三方、
1h/24h、1000启停/100恢复和全部未修订M0～M5继续未完成。scope16b2只调整产品业务范围。

2026-11-15 父KDF入口代次接续见controller-crypto-epoch.md。当前完成精确callback/tag的
代次登记和关闭tombstone；非全native future/gen屏障，不开放rebind/安全恢复。另按map
纠正上一软件记录的stats/冷报告段位置，410+88=498B总额不变，原数据保留。

2026-11-15 任务内核释放软件接续：见controller-task-heap.md。新增per-ticket回执及
原LOS钩子的RAM/AES路由，真实kernel0+outer loan结束才退票；失败/漏钩子隔离。
709/710模型、1096工具、3SDK通过，新候选未实板，旧dts_free返回记录不追认为kernel0。
其他来源/旧消息/代次/引擎/ECC及恢复继续未完成，guard不解除。

2026-11-15 fa126a0e两角色：RAM/AES各4真实kernel0与最终task loan退休相符，非旧void
记录追认；失败/漏钩子/借用/模式/同址复用仍仅模型。1201正式=消费、21尾帧DRAIN，
本轮补零/native错/拒绝0，但原两总FAIL/七False及TX UNCONFIRMED保留。约3s源/45s
观察，无校准E2E/长测/完整恢复；详controller-task-heap.md，goal与guard保持。
