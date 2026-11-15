# WS63 原生 AES 队列、ISR 与退休边界

2026-11-15，核对基准 `b4750405`。沿用 `16b2c50d` 的单对单无压缩PCM范围与全部未修订M0～M5门槛，goal **ACTIVE**。软件阶段记录保留，后续实板见末节。RAM80任务已完成e70正常非空实板路径；本节处理另一个尚未完成的AES64分支，不将二者混为同一引擎或所有权。

## 已核对的直接证据

Controller SHA-256 `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`；ROM `22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。原库、ROM和原备份不改。

| 位置 | 实际行为及边界 |
|---|---|
| 已保存ELF `g_encrypt_key_deriv_tab` 1802e8、两行各24B | AES行state182724、queue182718、submit1387d0、start138848，execute和done均0。不能把RAM行done替换办法直接用于AES |
| ROM `encrypt_init_aes` 1388ee..138920 | 清state、init队列；以event13将callback138758注册到 `ble_isr_cb_register`13417e |
| ROM13417e..13418a | callback表180194，按event×4写入。实际表100B，event13在范围内 |
| 已保存ELF `bt_init` → dts_ble_int_func_reg → isr_reg_list183790 | 真实ble_isr函数作为BLE中断入口注册；dts_ble_intc_init向OS IRQ注册dts_osal_ble_isr，后者间接调用该入口 |
| 已保存ELF `ble_isr` | 从原生ISR队列解析event，查180194表后间接调用；并非Host工作任务中的普通音频回调 |
| ROM `encrypt_done_aes`138758..1387ce | active+60时，从EM复制16B到task+36，调用+56 callback(tag+52)，发owner b004f，pop/dts_free；之后另发payload1的self b004f。正常callback、任务free、self消息和后续state更新分离 |
| ROM `encrypt_process`138c20..138c86 | self b004f的AES行done为0，继续调用start，最后写state。queue已空但state1仍需等待，不得仅凭queue0宣布静止 |
| ROM `encrypt_clear_aes_tasks`138922..138940 | 在原中断排除内state清零、fsm_list_free整个队列；未在这段中见引擎停止/ISR静止证明，不能当按parent安全取消 |

以上是精确边界的正向指令见证，不是全ROM调用图或运行时AES已执行证明。原生内部callback的IRQ路径也不能等同于公开PCM应用回调；公开应用契约仍为任务上下文。通用ROM线性反汇编 `abi-aes-task-boundary-20261115-r1/rom-search.asm` 仅作定位索引，数据区候选不计为函数或调用证据。

## 本小里程碑实现

新增 `platform/ws63_native_aes_quiet.[ch]`，只加入现有parent-auth构建：

- 在已有parent_auth_queues门禁中补原生AES队列和state检查，用于确认/密封及退休；BUSY/RESOURCE时不清除原private material。原Host/RAM/worker/安全/媒体/peer门禁全部保留。
- 单核、任务上下文、中断排除内读取12B队列头、state、原生派生表AES行和event13 callback。只读，不遍历节点、不解引用载荷、不访问引擎MMIO、不更换回调或原生函数。
- count/first/last结构不一致、未对齐指针、state非0/1或原生绑定改变时sticky RESOURCE。未初始化callback0是BUSY，不是静止；错误任务/ISR调用返回CONTEXT。计数饱和不能变成成功。
- 仅queue空、state0且所有版本绑定一致时返回该快照的OK。原生队列不加任意8项上限；本模块没有任务、队列、heap、credit或定时器。
- 仅在现有退休输出入口记录一次 `SECURITY_AES_NATIVE_SNAPSHOT version=1`，scope为 `queue-state-only-not-producer-or-engine-fence`；不输出指针、key、结果，不在ISR或活动PCM逐帧打印。统计为boot累计，generation只是采样关联。
- SDK强制14项编译见证和遥测presence，typed `crypto_aes_quiet_version=1`；campaign保存版本并在操作设备前拒绝混合/非法版本。旧双端未声明版本仍走原模式，不追认旧结果含新门禁。

**该门禁不是完整AES退休屏障。** 原生分配尚未入队的private producer无法被queue/state表示；尚未证明引擎没有后续IRQ、owner/self消息已free、未来来源已关闭或旧tag/handle不会复用。测试明确保留“private producer存在但此快照OK”的反例；不会把这项有限检查改称full fence。安全恢复及单次鉴权保护仍禁止解除。

## 软件验证与预算

- `aes-quiet-host-20261115-r1` **613/613**、`aes-quiet-pool1440-host-20261115-r1` **614/614**，ASan+UBSan；原ptrace限制下LSan关闭。20组新增模型覆盖queue/state顺序、uninitialized、ISR/无任务、原表/回调身份改变、队列异常、sticky fault及上述private-gap反例。原生内存/调度为模型，不执行AES或IRQ。
- 父鉴权模型验证AES BUSY/RESOURCE时private material不变。**1052项工具测试**通过；新增7组编译/ROM/版本反例，定向41项通过。相邻数据、弱/重复FUNC、错误原生地址/表大小及丢失IRQ链路见证均拒绝。
- `build-aes-quiet-secure320-node{1,2}-20261115-r1` 及 `build-aes-quiet-selected320-node1-20261115-r1` **3个SDK**通过；两个最终ELF/ROM独立审计含新增14项链接/IRQ链及3项ROM边界见证。不是硬件AES活跃/取消证明。
- 默认对照与e70 selected320的bin/sign/pkg及ALLOC/PT_LOAD七项严格等价；不是新增普通SLE硬件验收。
- 组件SRAM输入111492→111588、writable111464→111560B，新增96B（stats48+报告48），无新增任务栈/heap/payload池；不是全机预算。所选OPEN2864B不变，新gate自身入口16B，报告112B不变，get_stats0B；ROM/内核/IRQ/间接调用未建立完整上界。
- 新候选尚未实板。b475的两角色1191正式/消费、20尾帧、13补零/11native错误/4拒绝及原总FAIL按历史保留，不能移作本候选结果。

最终sign SHA-256：node1 `8d3e603fe2544116c2753f80462b9333d3c072c633eded6ddbf50a04b078d034`；node2 `cc114aaa574d69e919021b35c1d5f735068e68196581711a097528d9bb31a8c6`。

软件证据 `artifacts/ws63-audio/aes-quiet-software-20261115-r1/index.json`，release-binding绑定本地提交；保存源码快照、构建入口、全部命令、ELF/map/固件及哈希。静态边界 `abi-aes-quiet-node{1,2}-20261115-r1/`，完整source/model/SDK/hash与实际硬件结果分账。

```sh
python3 tools/ws63_audio/test_host.py FRESH --sanitize --temporary-build
# 另加 --pool-1440
python3 -m unittest discover -s tools/ws63_audio
python3 tools/ws63_audio/audit_crypto_producers.py FRESH_ABI --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin --elf artifacts/ws63-audio/build-aes-quiet-secure320-node1-20261115-r1/ws63-audio.elf
```

## 下一实施边界

先同配置320B两角色正常回归，确认运行时原生表/回调绑定和资源结果；空快照只证明采样门禁，不称AES64非空路径验收。之后继续：

1. 为AES64提交前的private producer登记所有权；核查初始化/重置真正安装入口及所有回调消费者。若采用Controller任务完成路径，必须保留ISR对EM结果的有界复制、原self消息推进与state顺序，不能在RAM行的做法上机械增加一个done指针。
2. 核对完整的活动取消、引擎/ISR停止引用与实际任务free返回。原全局clear或返回值0不能替代这一证明；有歧义资源保留并报告故障。
3. 跟踪owner/self原生FSM消息到真正free及结果1/2的保留分支；补未来来源关闭、旧代次/tag/handle隔离后，才开展安全软件重连/恢复。

不以这条安全支线永久替代STOP/补零归因、持续PCM、安全负面、普通SLE、正常无线更新/AUTO、通用发现/历史/单向、高stereo5ms/30ms及长测。所有未完成项和原FAIL继续有效；本轮不改PCM载荷、缓存、r1、2ms、credit、时隙或验收门槛。

## 9099f635 两角色实板接续（原总FAIL保留）

软件来源 `9099f635bf90c2369b262a9b40af6455f4f3efac`，候选为本节三个r1 SDK中的两个secure320；先G301/T305，再G305/T301，两轮四端均重新烧录/nRESET、新鲜配对。四次flash/reset exit0，首轮正常map/事件/资源终态后才交换；这是物理复位后的两次正常运行，不是软件或安全恢复。

| 映射 | G正式/消费 | T正式/消费 | 补零G/T | 原生RX错误G/T | 提交拒绝G/T | 已交付STOP尾帧G/T |
|---|---:|---:|---:|---:|---:|---:|
| G301/T305 | 301/301 | 300/300 | 0/0 | 0/0 | 0/0 | 6/6、3/3 |
| G305/T301 | 291/291 | 295/295 | 11/5 | 9/5 | 0/3 | 7/7、3/3 |

AES新门禁实际checks为1006/945/999/965，合计3915，quiet全部相同；四端callback_bound/table_bound1，最终queue/state及busy/invalid/uninitialized/context_errors/fault0、max_queued0。只证明当前固件执行了只读检查并看到了合法空快照，**未观察到AES64非空队列、活动取消或引擎完成**，不能说AES全部没运行或已经退休。每代采样generation与RAM/worker记录一致，raw与编译绑定/固件哈希可追踪。

RAM80任务四端各实际request/allocate/publish/callback/complete/原dts_free返回1次、pending/fault0；OS worker各创建/删除/释放1；302个选定内部HCI事件及302个native FSM node真正free返回，pending/fault0。START2、REPLY2、QUERY4正常，NEGATIVE和自然timeout仍未实板覆盖。不能用这些非空类替代AES执行或owner/self/future消息fence。

1187正式=实际消费，内容/重复/ISR回调错误0；19个已交付STOP尾帧均DRAIN，取消/过期0。1210 TX提交均安全退休 **UNCONFIRMED**，无伪报空口成功；每端仍只一次START。组件RX offered=freed1197、copied=copy_retired1191、paused blocked6；service seen1191=stopped4+pushed1187。公开池0、credit2，原生TX FREE2且queued/inflight/done0，RX used/borrowed0；最终SERVICE_CHANNEL_RETIRED native/tx/rx/associated/queued/inflight/rx_used/txpd/buffers及fault均0。

第二轮16补零、14原生错误、3提交拒绝以及成功TX提交→native offered差额13分别记录，没有逐帧关联，不以数值闭合命名无线丢包、CRC/MIC/flush或AES故障。b475也出现第二轮较差，但角色、顺序、时间及无线环境未解耦，不能据此判定板号或G/T根因。两个新原control-result仍FAIL，四端仍同七项False：pcm_tx_success、pcm_ordering、pcm_deferred_trace、pcm_rx_ownership、configured_radio_profile、secure_pcm_acceptance_implemented、pcm_source_policy；旧报告不覆盖。

实际源first→last / first→closed（µs）：G301 2989749/2999716，T305 3050098/3067622，G305 2989732/2999820，T301 3059588/3071516；约3秒源，45秒为观察窗。Host有限peak各3432/8192、overflow0，非完整峰值；STATS verified0/unverified1187，无校准E2E、按期限99.9%、长测或高配置/第三方通过。局部RX→消费时长不当作两端源生成→消费时延。

证据 `artifacts/ws63-audio/aes-quiet-hardware-20261115-r1/`：110项SHA主索引、资源/时间质量及文档附录，release-binding绑定结果提交。两轮原始数据在 `control-aes-quiet-pcm-g{301,305}-20261115-r1/`。此前软件613/614模型、1052工具、3SDK/静态ABI仍分账；本次没有新C改动，不重跑无关模型。下一继续private producer/真正引擎与消息退休/未来来源和代次隔离，保持secure recovery保护；补零根因、STOP后续、发现历史/单向、正常无线更新/AUTO、高stereo5ms/30ms、安全/普通SLE/第三方和全部未修订M0～M5继续未完成。

## AES64 任务所有权源码接续（软件阶段，基准bb12c767）

2026-11-15继续实现，不把此前3915空快照升级为非空执行证据。新增 `ws63_native_aes_tasks.[ch]`，仅AUTH构建：

1. 在真实 `bt_thread_handle → bt_init → encrypt_init` 入口包装原初始化，先执行原初始化，再检查空队列/state及原生表/ISR身份；中断排除内安装source constructor和event13包装，实际读回确认。派生表start/execute/done、原算法、EM读写和IRQ dispatch不改。原始ELF的表仍是原始指针，运行期安装须由新版本日志/读回证明。
2. AES64分配前登记固定8个元数据票据。原64B节点、两个16B输入、tag+52、callback+56、active+60、1B self消息及native队列不变；callback字段改为受控proxy，原callback保存在票据。不是新增PCM池、credit或通用连接能力，也不把它当原生队列容量。先取消息再入队，OOM/取消只释放自己的私有对象。
3. 保留原生callback的ISR时机，proxy只做有界身份/借用检查后调用原生callback；不增加应用或PCM逻辑。原16B结果仍借用至callback返回。IRQ包装调用原 `encrypt_done_aes`，它继续执行原owner消息、pop/free和self kick。只有整个原函数返回后，才凭不可变slot/serial退休；不以callback返回宣布free完成。free前的地址查询权与borrow分开，同址新任务不会被旧地址退休。
4. RAM按tag取消转交本AES适配；两原队列均临时隔离后才调用原ROM取消。未活动节点可释放，活动/借用节点仅标记并等待原完成；幸存顺序不变。已取消任务不再调用尚未执行的原callback，但原函数仍会发owner消息，**消息并未因此退休**。AES原生callback内的跨RAM取消被明确识别，公开应用回调仍只走原Host任务链路。
5. 包装原 `encrypt_reset/deinit`，有本类/RAM/worker所有权或绑定异常则拒绝原清理并锁存故障；空闲时执行原函数并复核。deinit后恢复原指针并记录已知空闲模式，再init可建立新绑定。它不是整个bt_reset/terminate的入口屏障：原调用者此前可能已做MAC/EM清理，ECC/消息/未来来源仍未全审完，不能据此放开安全恢复。
6. 父鉴权增加AES task debt门禁，再查queue/state。原有SLE/Host/RAM/worker门禁保留。原生状态1即使队列已空仍BUSY；self kick分配失败也不伪造state0。未知节点、错owner、重入IRQ、绑定异常/序号耗尽锁存fault，不强制释放有歧义资源。
7. 退休入口一次任务日志 `SECURITY_AES_TASKS_RETIRED version=1`，仅boot计数/owner/绑定状态，不输出key、结果或地址；空请求数仍是NOT_EXERCISED。queue快照升级version2，typed `crypto_aes_task_custody_version=1`必须与`crypto_aes_quiet_version=2`成对，旧version1保留原意义；不混合固件或追认旧结果。

全生命周期仍不等于整个安全fence：未证明owner/self消息已经actual-free、引擎不会有迟到IRQ、未来producer已关闭或旧tag/handle绝不复用。全局API是void ABI，内部拒绝表现为fault/后续超时，不伪报协议成功。secure recovery和单次鉴权保护继续保留。

最终软件验证：`aes-tasks-host-20261115-r5` **641/641**，`aes-tasks-pool1440-host-20261115-r5` **642/642**，ASan+UBSan，原ptrace限制关闭LSan。28组新增生产C组合模型包含1000轮正常、64B/消息OOM、private/queued/active/回调取消、跨RAM取消、callback提交、完成先于producer返回、同址复用、reset/deinit、self kick失败及错误绑定/owner/IRQ。原生算法/分配器/IRQ/FSM是模型，没有计算或执行原RISC-V AES。**1059项工具测试**通过，新增编译/版本反例；原20项queue模型和既有RAM/worker/Host回归均保留。

故障与纠正原样保存：r1 SDK被GCC误导缩进检查拒绝，已拆开if/goto；r2拒绝原因是审计把可重定位的20B平台 `isr_reg_list`错当固定地址，现从唯一ELF B符号取址并核对两条引用。固定ROM callback表180194/派生表1802e8仍严格固定。编译器将已检查的PRIVATE=1留在callee-saved寄存器作1B分配参数；审计核对该明确分支/不被改写的寄存器路径，错误值/布局/越界标签均拒绝，不是看到任意常数1就接受。

另有三份生产C红模型复现绑定异常后“恢复指针便再次OK”的问题，位于 `aes-tasks-binding-red-20261115-r1/`：三个进程预期断言abort，非硬件异常。已在quiescent和binding-mode查询锁存故障；新模型确认恢复指针仍RESOURCE。初期r1～r4模型快照、原拒绝/中间ELF与最终r5分开，不覆盖历史。

最终 `build-aes-tasks-secure320-node{1,2}-20261115-r3`、`build-aes-tasks-selected320-node1-20261115-r3` **3 SDK通过**；AUTH强制20项AES所有权/真实调用者见证、14项queue/IRQ见证、遥测presence及所有旧安全审计。两个最终ELF/ROM独立审计通过；默认bin/sign/pkg、ALLOC/PT_LOAD七项与9099对照严格相同。当前候选尚未实板，不用bb12结果代替本候选，更不把空AES快照计为任务执行。

同配置组件SRAM输入111588→111863B、writable111560→111835B，增加275B（元数据160+borrow/状态/token15+报告100）；另TCM stats100B，共新增可写静态输入375B。非全机RAM、heap、EM或对齐预算。OPEN所选2864B、报告112B不变；新自身入口submit64、IRQ32、proxy32、init16、lifecycle32、task free32、retire16、quiet16，不含原生callback、ROM、IRQ/内核及上下文。IRQ峰值和非空AES64水位尚未实测。

最终sign SHA-256：node1 `1a7cf1c7b196fe1e713fb9a38c7ff07489cdba183371fa5c98309856b0c1b00c`；node2 `652c69862ddcad52bc2ce60cc5c6381a98f76de0338217e45aa0e65016b54c02`。软件封存 `artifacts/ws63-audio/aes-tasks-software-20261115-r1/index.json`，release-binding绑定提交。复现仍用上节正式工具，ABI入口换 `abi-aes-tasks-node{1,2}-20261115-r3`/对应ELF；构建精确argv、源码快照、map/固件/原失败哈希保存在封存中。

下一先两角色320B正常回归及真实binding读回；若AES64计数仍零，明确未执行，并安排通过可信Controller任务入口的隔离非空请求/已知数据验证，不由Host线程硬调构造器或伪造IRQ/完成。随后继续消息actual-free、未来来源/代次屏障与安全恢复。STOP/补零根因、发现历史/单向、实际无线更新/AUTO、高stereo5ms/30ms、完整安全/SLE/第三方/长测和未修订M0～M5仍未完成。

## 5c1196a8 两角色实板：非空AES64正常生命周期

软件来源 `5c1196a81ce8fe355f8085b2c1cad7d2c1df36cc`，最终r3 secure320两份固件。先G301/T305、再G305/T301，四端重新烧录/nRESET，两个新鲜配对及正式320B回调运行窗口；四次flash/reset exit0。首轮map/事件/资源终态之后才交换，未干扰其他设备。物理复位不算软件恢复。

| 映射 | G正式/消费 | T正式/消费 | 补零G/T | 原生RX错误G/T | 提交拒绝G/T | 已交付STOP尾帧G/T |
|---|---:|---:|---:|---:|---:|---:|
| G301/T305 | 298/298 | 300/300 | 1/0 | 1/0 | 0/0 | 6/6、3/3 |
| G305/T301 | 287/287 | 296/296 | 14/4 | 10/4 | 0/4 | 6/6、3/3 |

四个端点各 `requested=allocated=published=completed=freed=callbacks=irq_calls=1`，init_calls/binds/bound1、owner6/high1，pending/producing/fault/rejected/empty_irqs/取消/OOM0。运行期source constructor与IRQ绑定读回一致，真实原生完成函数经过proxy后返回，捕获了**4个非空AES64正常生命周期**。reset/deinit计数0，活动取消、OOM、强制同址复用和生命周期失败仍仅模型覆盖，不因正常生命周期通过而宣称已实板。

queue快照2合计4240次均quiet、max_queued0；与4次非空任务计数同时存在，证明单纯轮询空快照不足以判断是否执行过AES。没有该任务的起止时间，本轮不能从计数推导其时长、周期或时延。统计为boot-global，generation只关联这次采样，不证明具体音频parent或某种配对算法是唯一发起者；也不证明全部AES功能、已知答案或认证。

RAM80和OS worker各4个正常生命周期，pending/fault0；302选定HCI内部事件和302 native FSM node完成其现有退休证据，START2/REPLY2/QUERY4正常，NEGATIVE及自然timeout未实板。**AES/RAM任务退休仍不能替代owner/self消息实际释放或未来来源关闭。** 已经观察到正常AES64，无需额外诊断请求仅为证明它是否执行；下一优先继续消息/未来来源及安全恢复，算法向量及异常分支另行验证。

1181正式=实际消费，内容/重复/ISR应用回调错误0，18个已交付STOP尾帧全DRAIN、取消/过期0。1206提交全部安全退休，仍1206 **UNCONFIRMED**，不改成空口成功。组件RX offered=freed1191，copied=copy_retired1185、paused blocked6；service seen1185=stopped4+pushed1181。公开TX/RX池0、credit2；原生TX FREE2/queued/inflight/done0、RX used/borrowed0，最终SERVICE_CHANNEL_RETIRED native/tx/rx/associated/queued/inflight/rx_used/txpd/buffers及fault均0。

19次补零、15个原生错误描述符、4次提交拒绝及TX提交→native offered差额15分别保留，没有逐帧关联，不以数字闭合命名无线丢包、CRC、MIC、flush或AES故障。两轮原control-result仍FAIL，四端同七项False：pcm_tx_success、pcm_ordering、pcm_deferred_trace、pcm_rx_ownership、configured_radio_profile、secure_pcm_acceptance_implemented、pcm_source_policy。此前多个候选的第二轮较差仍受角色/顺序/时间/环境混杂，不能据此认定板号、无线角色或本修复导致。

实际源first→last / first→closed（µs）：G301 2989556/2999594，T305 3030022/3048216，G305 2990024/2999643，T301 3050076/3068288。约3秒源，45秒为观察窗；Host有限peak各3432/8192、overflow0，不是IRQ/全路径界。STATS verified0/unverified1181，无校准E2E、99.9%稳态、1h/24h、1000cycles/100recoveries、完整SLE/第三方或高stereo/AUTO通过。

证据 `artifacts/ws63-audio/aes-tasks-hardware-20261115-r1/`：112项主SHA、资源/时间质量及文档附录，release-binding绑定结果提交；原始两轮 `control-aes-tasks-pcm-g{301,305}-20261115-r1/` 保留原FAIL。软件641/642模型、1059工具、3SDK及7669项软件SHA分别记录。

后续接入线索已核对：ROM dts_free的底层路径经固定14cec8 `__wrap_osal_kfree` 到实际RAM `osal_kfree`；`src/kernel/osal/src/liteos/osal_addr.c` 的osal_kfree调用LOS_MemFree并丢弃返回值。为消息actual-free/失败追踪提供了比“回调返回”更强的候选接入点；当前尚未修改OSAL或内核，也未验证所有free分支。应继续核对20B消息头、可选DTS调试前缀、转发/保留分支、不可变token/同址复用和真实内核结果，不能猜偏移或把旁路观察写成所有权完成。

安全恢复与单次鉴权保护仍保留。engine迟到IRQ/owner-self消息/未来producer/旧代次、STOP后续/补零根因、发现历史/单向、正常无线更新/AUTO、高stereo5ms/30ms、完整安全/SLE/第三方/长测及全部未修订M0～M5继续未完成。本轮不改PCM、r1、2ms、缓存、credit、无线参数或验收门槛。

2026-11-15 消息层接续：见controller-message-custody.md。AES/RAM任务完成之后的
owner/self消息现在按原生派发及真实内核free对账；并非future producer或旧代次屏障。
673/674模型、1074工具、3SDK及静态见证通过，当前新候选尚未实板；原FAIL和goal未完成。

2026-11-15 0bec0eac两角色实板：28条原生crypto消息实际内核free，四端pending/fault0；
AES/RAM/worker各4真实正常生命周期，非future/旧代次或安全恢复。1186正式=消费、19尾帧
全DRAIN；15补零/14native错/4拒绝、原总FAIL和TX1207全UNCONFIRMED保留。约3s源、
45s仅观察窗。详controller-message-custody.md及crypto-messages-hardware-20261115-r1。

2026-11-15 父KDF入口代次软件接续：见controller-crypto-epoch.md。RAM/AES私有票据
保存generation并在发布/回调检查，父已退出后关闭精确KDF入口，tombstone不重开；
689/690模型、1085工具、3SDK分账，当前候选未实板，不解除安全恢复guard。RAM/AES
的void dts_free返回仍不是内核成功证明，消息层28次结果不能替代任务层，后续补齐。

2026-11-15 8c5d8af4两角色：四个匹配父KDF普通代次admit/callback/close/retire完成，
非关闭拒绝/旧代次重用或其他callback来源证明；guard继续禁止恢复。消息28真实内核free，
RAM/AES各4仅dts_free返回，后续补任务级LOS结果。1199正式=消费、20尾帧DRAIN，1补零/
2native错、原总FAIL/TX UNCONFIRMED保留；详controller-crypto-epoch.md。

2026-11-15 任务内核释放软件接续：见controller-task-heap.md。新增per-ticket回执及
原LOS钩子的RAM/AES路由，真实kernel0+outer loan结束才退票；失败/漏钩子隔离。
709/710模型、1096工具、3SDK通过，新候选未实板，旧dts_free返回记录不追认为kernel0。
其他来源/旧消息/代次/引擎/ECC及恢复继续未完成，guard不解除。

2026-11-15 fa126a0e两角色：RAM/AES各4真实kernel0与最终task loan退休相符，非旧void
记录追认；失败/漏钩子/借用/模式/同址复用仍仅模型。1201正式=消费、21尾帧DRAIN，
本轮补零/native错/拒绝0，但原两总FAIL/七False及TX UNCONFIRMED保留。约3s源/45s
观察，无校准E2E/长测/完整恢复；详controller-task-heap.md，goal与guard保持。
