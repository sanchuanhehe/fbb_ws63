# 原生 ECC 提交／完成借用与队列边界

2026-11-15，接续12479ebe，goal **ACTIVE／未完成**。范围16b2c50d及原未修订M0～M5保持。
这一步阻止ECC构造器私有期、节点pop后原生callback、工作区或state仍活动时，把父材料
判作可seal/清理。它不是全部ECC分配的内核释放证明、算法验证或未来生产者/旧代次屏障。
当前**安全自动恢复与一次鉴权保护不解除**；未改PCM/r1/2ms/缓存/credit/无线/原验收器。

## 直接本机证据

Controller `src/protocol/bt/controller/bgtp/ws63-liteos-app/libbgtp.a` SHA-256
`017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。
ROM `artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin`
SHA-256 `22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。

| 位置／直接指令 | 结论与限制 |
|---|---|
| ROM138942，138946/138950分配144；13895a先分配消息；1389a4/+a8/+ac写kind132/tag136/callback140；1389bc入队 | 独立ECC请求布局，不是RAM80/AES64；wrapper不重写它或复制密钥 |
| enc_ke_ecc_ram.c.obj start+28/2c/3a/72：129B分配→g_current_ke_task_data→触发worker | 队列之外还有临时工作区。其指针为零只是一项快照，不是内核free回执 |
| execute+26/+5c原dts_ecdh_p256_gen_key/dhkey；+a4 free，+ae清指针，+b2分消息 | 原native算法与worker保留。清指针或void free返回不能证明kernel成功 |
| ROM138af8 list_pop；138b1a原callback；138b2c owner消息；138b34 dts_free | **队列先空、callback尚未返回**是直接路径证据；完成借用必须覆盖原函数返回 |
| init_ext+0/6/e重定位及+c/+14写table36/40 | 原RAM start/execute覆盖ROM版本；不能只查ROM旧start/execute |
| ROM138c6e/7a/7c及共享5a/5c，按event80选择exchange表、done→start | 保留独立exchange状态/表语义，不套AES ISR13或Hi3322偏移 |

固定native queue/state为182738/182744，exchange表180318共48B，RAM工作区pointer符号
`g_current_ke_task_data`为唯一4B B对象。正式工具按FUNC边界、库/ROM SHA和实际ELF核查；
只抽submit/done/init/clear/process函数，排除138bc0..138c20常量区。初次探索输出
`abi-ecc-lifetime-20261115-r1/ecc-queue-rom.asm`跨常量区，**不用于调用图或函数峰值证明**。
Hi3322/3372只提供异步所有权分工参考，不把其位号、单位或实现替作WS63 ABI。

## 实现与所有权

`platform/ws63_native_ecc_boundary.[ch]`仅AUTH构建启用。原bt_init通过link wrap调用init_ext：
先执行原init_ext，核对原constructor、RAM start/execute、done及queue/state指针，然后仅
替换constructor/done表项为借用包装。原函数、144B布局、129B工作区、算法、native FIFO、
消息和非ISR Controller callback上下文不变。没有新heap、任务、PCM缓存、credit或负载。

- constructor开始先持有producing，调用原函数后归还；覆盖分配/私有复制/发布/通知。
- done开始先持有completing，原pop/callback/owner通知/void free全返回后归还；队列空
  不能提前结束借用。原callback可按既有入口提交后续任务，不能重入done或在ISR提交。
- Host只在任务上下文、IRQ排除区检查有界queue形状、state、工作区是否存在、表身份及
  producing/completing。**不遍历/解引用节点、密钥或工作区**，不读结果或引擎寄存器。
- 活动/未初始化为BUSY；表身份、形状、重入、非法owner或计数饱和锁存fault。指针恢复
  或后来队列为空不清除故障。没有不明资源的强制free、全局清零或自动重试。
- 父鉴权poll/seal、父退休及KDF epoch退休增加同一gate。原全局encrypt init冷态可在
  storage全空且尚未bind时执行；reset/deinit必须已bind、借用/queue/state/scratch皆空。
  这仍不是所有bt_reset/terminate入口的屏障，之前发生的MAC/EM清理未因此被证明。
- 仅在已有退休任务出口输出一次 `SECURITY_ECC_BOUNDARY_RETIRED version=1`；无活动流
  打印、额外数据队列或公开应用回调。submissions/submit_returns只表示原函数调用借用，
  **不是allocated/freed、算法成功、某parent代次或对端交付**。done空调用也不能算有效任务。

`crypto_ecc_boundary_version=1`要求两端typed task_heap1，旧捕获无该版本保留旧语义。
独立观察器输出 `SUBMISSION_LOANS_OBSERVED` 或 `NOT_EXERCISED`。即使记录闭合、quiescent
观察通过，也始终 `actual_kernel_free_proved=false`、algorithm/future/recovery/full=false。
不能将RAM/AES真实kernel0借给ECC任务作为释放证明，亦不能因此重开epoch/rebind。

## 软件验证与当前未覆盖项

- `ecc-boundary-host-20261115-r2` **745/745**，pool1440 **746/746**，ASan+UBSan；已有
  ptrace限制下LSan关闭。新增33项ECC模型含1000次正常模拟、private期、pop后callback、
  callback提交下一请求、scratch/state独立活动、cold/init抢占、表异常、owner/ISR/重入、
  队列坏形状与sticky fault；3项组合AES模型确认ECC BUSY/RESOURCE阻止global清理。
  父鉴权与epoch原模型新增ECC debt门禁断言，材料不能提前清除。算法/调度/heap为模型。
- r1保留741/742原FAIL：测试init-preempt已验证初始化中的BUSY，但main遗漏该场景收尾
  分支而assert；修正夹具，未放宽生产门禁。tools r1同样保留strict parser抛ValueError，
  夹具现接受明确拒绝；不把非法行当有效数据。原失败源/JUnit/输出不删除。
- **1109工具测试**；新增13项含5原库/7 ROM及12链接见证的正反例、错误表/数据边界、
  缺失借用/旧版本/不成对版本/重复截断日志。工具模型不是硬件ECC执行或known-answer。
- `build-ecc-boundary-secure320-node{1,2}-20261115-r1`、selected320-node1-r1 **3 SDK通过**。
  两ELF独立 `abi-ecc-boundary-node{1,2}-20261115-r1` 各5原库/7 ROM/12链接见证；原安全、
  RAM/AES heap/worker/message/epoch审计保留。默认bin/sign/pkg、ALLOC/PT_LOAD七项与
  fa126a0e默认对照严格等价，不新增普通SLE硬件成功声明。
- 组件SRAM输入112633→112714B，writable112605→112686B，**+81B**（报告80+initializing1）。
  TCM stats另80B，共新增可写静态输入161B；不是对齐、动态heap、任务栈、Controller EM、
  厂商协议栈或全机RAM预算。原生144/129动态分配仍需独立峰值/actual-free核算。
- selected OPEN2864/退休报告112不变；新自身帧submit32/done16/init_ext16/snapshot32，
  gate/lifecycle16，binding0；get_stats入口0、有效分支另push16。不是机械叠加的ROM/
  IRQ/回调/内核全路径峰值。静态结果见stack-ecc-boundary-node1-20261115-r1。

新候选软件提交时**尚未实板**。12479ebe的1201正式/消费、21尾帧、RAM/AES各4 kernel0及
零补零/native错/拒绝是旧固件范围；两旧总FAIL和TX1209全UNCONFIRMED保持。不能拿其
正常结果替新表接入，也不以任何约3s源短测宣称持续、校准E2E、≥99.9%或完整M4/M5。

下一先安全边界两角色正常320B，验证真实table/binding与借用计数；零为NOT_EXERCISED，
原生ECDH算法及144/129真实kernel返回/失败、callback/owner消息和future/旧代次仍须闭合。
不因新gate观察通过开放安全回连。STOP慢sink/取消/补零逐帧、发现历史/单向、实际无线
更新AUTO、高48k24stereo双向加密5ms/校准30ms、完整安全/SLE/第三方/长测继续未完成。

## 证据与重现

软件封存 `artifacts/ws63-audio/ecc-boundary-software-20261115-r1/` 绑定源码commit，保留
模型/JUnit、原FAIL、全部源、构建配置/ELF/map/固件、哈希和独立结果。

```sh
python3 tools/ws63_audio/test_host.py FRESH --sanitize --temporary-build
# 新输出名可加 --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test*.py'
python3 tools/ws63_audio/audit_ecc_boundary.py FRESH_ABI --elf CANDIDATE_ELF --rom ROM_BACKUP
python3 tools/ws63_audio/ecc_boundary_evidence.py CAPTURE_DIRECTORY
```

sign SHA-256：node1 `2855d22a30625e70324b88b7a3cb77f9376dee53f5bb4ee23fb15afa0ed33373`；node2 `a98a4c9a87e62a8790a77d3586718f040f595085145303bfd9a28715c487296d`。

## 2eb53b6d 两角色实板接续：ECC绑定与空快照

源码/观察器 `2eb53b6dc941cb6c4c199da3325db2e6814d5fbc`，同一r1候选正常新鲜配对/nRESET，先G301/T305再G305/T301。
原320B/10ms与缓存/r1/2ms/credit/无线不变，不注入恢复或改配对算法。

| 角色／板 | ECC bind | submit／done | 正式RX=消费 | STOP尾帧排空 | 有限Host水位 |
|---|---:|---|---:|---:|---:|
| G301 | 1 | 0／0 | 302 | 7 | 3432／8192 |
| T305 | 1 | 0／0 | 300 | 4 | 4004／8192 |
| G305 | 1 | 0／0 | 299 | 6 | 3432／8192 |
| T301 | 1 | 0／0 | 300 | 4 | 3432／8192 |

- 四端实际init_ext绑定、表指针读回各1；共4574次有效任务快照，queue/state/scratch与
  producing/completing/fault均0。**ECC submissions=done=0，全部NOT_EXERCISED**。
  只能确认原生表接入及空快照门禁没有阻断本正常流程，不能宣称ECC非空借用/算法、
  活动取消、144/129内核free或安全回连已验证；更不能解释成WS63硬件不支持ECC。
- RAM/AES各4真实kernel0及outer loan退出、消息28实际kernel free、worker4删除/free、
  HCI节点302退休。四端父KDF各1匹配admit/callback/close/retire；仍非所有来源/代次。
- **1201正式回调=1201数字消费**，内容/重复/ISR应用回调0；21个已交付STOP尾帧全DRAIN，
  取消/过期0。本轮补零/native RX错误/提交拒绝0，但两轮**原总FAIL与七False**保留：
  pcm_tx_success、pcm_ordering、pcm_deferred_trace、pcm_rx_ownership、configured_radio_profile、
  secure_pcm_acceptance_implemented、pcm_source_policy。TX1209全部UNCONFIRMED，未改旧判据。
- RX offered=freed1209、copied=copy_retired1205、paused blocked4；service seen1205=
  stopped4+pushed1201。8帧未正式交付在计数上对应blocked4+stopped4，仍非逐帧归因，
  不能命名无线丢包或以本轮无native错宣称99.9%。21尾帧已包含在1201中，不重复相加。
- 公开池/borrow0、credit2、native FREE2、queued/inflight/done0，最终native/TXPD/buffer/
  associated/实际queued及fault0。历史term_queued为累计计数，另与ACK/RX方向核对，
  不把它误当当前待发送；不把配置清除当完整厂商协议栈资源清空。
- 首轮临时驱动的旧validation_gate列表漏含ECC项，独立review另强制ecc_boundary的真实
  报告通过，才允许次轮；次轮列表已补齐。首轮receipt和捕获中的原driver保留，未追改
  原gate字段、旧FAIL或标准协议结果；ECC结论来自正式独立观察器及实际记录。

源first→last/first→closed（µs）：G301 2990019/2999863、T305 3049717/3067875、G305 2989679/2999614、T301 3020048/3037869。
**实际源约3s，45s仅观察窗**；不是45s持续双向PCM。


T305本轮首次在phase2 ENABLE/OPEN完成点记录4004，之前phase1完成2664；其余3432。
本轮静态OPEN2864/报告112未变，本入口ECC提交计数为0；没有具体指令、IRQ/抢占或交替AB证据，
不能将4004归因ECC算法、某函数自身帧或断言根因已解决。原96d3812等历史波动保留。
全部8192栈/overflow0，满足当前≤7168B工程门槛，不构成所有路径/上下文的完整上界。

verified0，未执行外部LA校准E2E、1h/24h、1000启停/100恢复、完整普通SLE或第三方。
高stereo双向加密5ms/校准30ms、真实无线更新AUTO、安全/恢复及未修订M0～M5保持未完成。
硬件配对仍用原正常算法；所查公开sle_connection_manager只给pair请求/回调和算法结果
类型，未找到可直接指定ECC交换算法的公开入口。需继续查Host正常协商路径/本机能力，
不得从Host硬调Controller构造器、伪造IRQ或完成来填非空覆盖。

原始捕获 `control-ecc-boundary-pcm-g{301,305}-20261115-r1/` 保留UART/原总FAIL/独立观察与
烧录记录；`ecc-boundary-hardware-20261115-r1/summary.json`含全部端点/源时长/计数。

主硬件index120项，SHA-256 `19e0cf43e493578f9e2012820979778191d5e428e42b8854c11a29d46c3a268d`；阶段水位7项index SHA-256 `7a215761522f134d48e74f6d84799ab068af5b440c7e157732fa0d8e6e97cef6`。
资源及source-binding附录另存，不修改软件3648SHA和任何历史失败；固件SHA同上。


本阶段只实测了新边界的绑定与空快照，非空借用仅模型。下一沿正常协议核查ECC能力/
非空入口、144/129真实内核结果及其他消息/旧代次，再受控开放安全回连；不以此支线
替代STOP/补零逐帧、发现历史/单向、无线AUTO、高目标和完整M0～M5，goal仍ACTIVE。

阶段水位草稿纠正：初稿误沿用旧轮phase1的3076，本轮独立所选UART实际为2664，提交前
已按stack-phase-appendix修正文字；原草稿生成器封存在附录，纠正记录另存，不改原数据。

## SLE Host边界澄清

已沿本机调用点确认SLE generate_pub_pri_keys使用Host缓存，dhkey_check调用Host
smp_ecdh_dh_key_reserv/mp_*。详sle-host-crypto-reference.md及102函数/7项静态复核。
Controller144/129计数0不代表SLE未执行ECDH；不得硬调Controller填计数，也不作为
所有SLE工作长期前置。原ECC NOT_EXERCISED、Host内部释放/旧代次未证及恢复guard保持。

2026-11-15 错误child key四组合：八端实际init/bind，但ECC submissions/done仍0，
NOT_EXERCISED。其空快照/借用静止检查只是故障退休的一道边界，不是算法或实际
144/129内核free证据。RAM/AES各8真实kernel free、消息56、worker8分别报告。
保留安全恢复guard；详secure-pcm-entry.txt与security-fault-hardware-20261115-r1。
