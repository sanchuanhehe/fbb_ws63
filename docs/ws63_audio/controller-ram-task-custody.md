# WS63 RAM80B 派生任务所有权（软件阶段）

2026-11-15，接续 `5ef7aa5f`。本阶段沿用范围契约 `16b2c50d`，goal **ACTIVE**。独立范围契约及原 M4 延期理由已提交，不重复建立或将延期记为完成。下面是原生 RAM hash 分支的软件修复；AES64B、引擎、消息及未来生产者仍需接续，安全自动恢复继续禁止。

## 本机证据与边界

- Controller `libbgtp.a` SHA-256：`017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`；ROM：`22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。未修改原库、ROM或备份。
- `enc_kd_sm3_ram.c.obj` 的原 `encrypt_set_hash_task` 分配80B，输入+4/+20，tag+52，callback+56，active+60，algorithm+61；原 `encrypt_done_sm3` 回调之后还有 owner消息、list_pop、dts_free。零 triggered、回调返回、队列空均不单独证明任务退休。
- ROM `138d8c..138dee` 的按tag取消遍历两个派生队列，未检查任务+60。它支持“取消不能盲目释放活动RAM节点”的设计，但尚未证明调用方屏障缺失或真实并发UAF。原始失败不据此归为已确定根因。
- ROM `13471e..134732` 独立函数明确原队列 first+0/last+4/count+8。`13f5c4..13f5da` 的消息分配返回 header+20，未发布消息必须通过减20的原 `fsm_msg_buf_free` 释放。
- 正式审计入口 `tools/ws63_audio/audit_crypto_producers.py`：固定哈希、精确函数边界、重定位、原生队列/消息布局与实际ELF绑定。证据在 `artifacts/ws63-audio/abi-crypto-ram-tasks-node{1,2}-20261115-r3/`。字节加载与精确IRQ trampoline均核对；相邻数据不能补充缺失见证。不是完整CFG或运行时证明。

## 实现契约

`platform/ws63_native_crypto_tasks.[ch]` 只加入 parent-auth 构建。八个固定元数据票据是本适配器的保守准入上限，不是原厂队列容量、标准能力或新增PCM credit。没有新任务、媒体缓存、定时器或逐帧堆申请；仍使用原80B任务、1B消息及原队列。

1. **生产者先登记**：在可能被抢占的原分配器前登记 `{slot,serial,tag}`；任务地址附着后才构造。OOM退还私有义务；先获取原消息，再原子提交元数据和入队，保留此前发布顺序修复。提交者未返回前，即使消费者已实际free，pending仍不得归零。
2. **完成路径**：核对真实队首、tag、active及票据阶段，保留原16/32B结果、callback参数、source `39ffff`、owner tag、event `b004f`。回调在原任务上下文、IRQ排除之外执行；32B临时结果在退出前擦除，不输出密钥、结果或指针。callback可触发取消或提交下一任务，借用期内原节点保持存活。
3. **取消路径**：私有构造标记取消，不能再发布；已排队但未活动节点可移除；活动/正在回调节点只标记，等待原完成路径归还。取消后跳过尚未执行的callback/owner通知。已进入callback的通知不能被撤销，仍等待callback返回。幸存任务的队列顺序保持不变。
4. **AES保留**：单核IRQ排除及mutating门禁内临时给原ROM取消函数一个空RAM队列视图，保留其原AES取消，再恢复RAM队列。仅适用于已固定的两个队列/无回调ROM分支。AES活动任务安全性和真正引擎停止仍未解决，不能因该透传写成完整取消屏障。
5. **实际free返回**：free前移交地址查询权，凭不可变票据在原dts_free返回后退休，避免同址新任务被旧地址污染。dts_free是void ABI，本计数证明已调用并返回，不证明原生堆管理器无内部故障。原生堆/ROM的执行时间没有建立完整上界。
6. **禁止伪静止**：未知队首、旧token、错误消费者、ISR完成、重复完成、重入全局clear、容量/序号耗尽均保留sticky fault；不强制释放有歧义资源。全局clear仅在RAM队列、状态、trigger和票据完全空闲时转交原实现，不用于每parent清理。RAM消费者身份按boot绑定，取消对未命中RAM的AES路径仍保留原实现边界。
7. **父鉴权退休**：新增RAM任务门禁，BUSY/RESOURCE时不清除private material。仅在现有资源退休报告入口输出一次 `SECURITY_CRYPTO_TASKS_RETIRED version=1`，无ISR打印。该报告是boot累计；generation关联采样，不是逐代次所有权或未来提交源关闭证明。

静止时可核对 allocated=freed、serial=freed+allocation_failed、requested=serial+rejected，且pending/producing/queue/state/trigger/fault均零。`cancelled`含未发布和已发布节点，不能机械用published=completed+cancelled；`notifications`是owner消息调用次数，不是消息消费/free证据。零 allocated必须标为 **NOT_EXERCISED**，不能从已有ECC worker运行推断RAM分支运行。

## 软件验证与失败保留

| 层次 | 实际结果与限制 |
|---|---|
| 主机生产C组合模型 | 最终 `crypto-ram-tasks-host-20261115-r3` 593/593、`crypto-ram-tasks-pool1440-host-20261115-r3` 594/594，ASan+UBSan；既有ptrace限制关闭LSan。26组新增场景包含16/32B结果各1000轮、任务/消息OOM、私有/排队/活动/回调取消、幸存顺序、回调提交、消费者先完成、同址复用、满表、旧token、错误owner/ISR、重复完成和clear。原生堆/列表/调度为模型，不执行原RISC-V或加密算法 |
| 父鉴权门禁 | BUSY/RESOURCE时原private material保持；已有安全/Host/媒体门禁未删除 |
| 工具 | 定向55、全部1045项通过；包含旧发布审计兼容、12项新链接见证、字节加载/IRQ trampoline反例和6项ROM布局反例 |
| SDK | `build-crypto-ram-tasks-secure320-node{1,2}-20261115-r3`、`build-crypto-ram-tasks-selected320-node1-20261115-r3` 三个通过；AUTH必须通过新12项链接审计、遥测presence及typed `crypto_task_custody_version=1`，原安全审计保留 |
| 独立静态ABI | 两个最终ELF各archive9、ROM9、retirement13、worker17、RAM task12、queue/message6见证通过；保存表RAM done指向新源实现，不代表运行时选中该算法 |
| 默认回归等价 | 与 `build-crypto-worker-selected320-node1-20261115-r4` 的bin/sign/pkg、ALLOC和PT_LOAD七项全部相同；ELF调试信息可不同。不是新增普通SLE硬件验收 |
| 新候选硬件 | 尚未执行。上轮 `5ef7aa5f` 两角色1201正式回调=消费、20尾帧DRAIN、worker4次及原总FAIL保留；这些不是本候选、RAM非空取消或安全恢复证据 |

首轮主机 `...host-20261115-r1` 的两例模型错误保留：生产代码已锁存故障，测试仍要求BUSY；修正测试为不能静止，不清除fault。r2模型通过。SDK r1因跳转跨初始化被编译器拒绝，修正声明位置；SDK r2因实际字节加载/IRQ trampoline被审计拒绝，补正严格见证后r3通过。原日志/中间固件均保留，不将拒绝写成运行时故障。

## 预算与复现

同配置组件SRAM输入111271→111492B，writable SRAM111243→111464B，增加221B（票据128+mutating1+报告92）；另新增可写TCM输入stats92B，合计新增可写静态输入313B。TCM输出节因对齐实际3752→3840B，不能用输入和输出差额混算。上述不含厂商/堆/任务栈/EM或对齐填充，不是全机预算；无新增任务栈。

所选OPEN reservation仍2864B。新自身入口帧submit48、done80、cancel48、free32、quiescent16，退休报告112B（原64B）。这些不含间接callback、ROM、原生分配器、IRQ及上下文，不是峰值保证；硬件水位尚未测。stack_audit的non-SRAM总量含writable TCM，不当作纯代码/RO。

最终sign SHA-256：node1 `bf4f23705b4a22731cee452ff91d38886bf36551a6b50235c58a5ec754a3dc15`；node2 `74cc8a40b84324f1d612b9e98e76df2f64cb1900ac525a7f70ae5a5c50938471`。

```sh
python3 tools/ws63_audio/test_host.py FRESH --sanitize --temporary-build
# 加 --pool-1440 验证另一固定池ABI
python3 -m unittest discover -s tools/ws63_audio
python3 tools/ws63_audio/audit_crypto_producers.py FRESH_ABI --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin --elf artifacts/ws63-audio/build-crypto-ram-tasks-secure320-node1-20261115-r3/ws63-audio.elf
```

软件封存入口 `artifacts/ws63-audio/crypto-ram-tasks-software-20261115-r1/index.json`，release-binding绑定本地提交；含完整构建命令、源快照、SDK入口、固件/ELF/map哈希、原失败和独立检查。正式工具不烧录/复位，硬件接续另记。

下一步在安全边界进行当前320B两角色正常回归，RAM未实际运行如实记NOT_EXERCISED；再补AES任务、引擎、原生owner/self消息真正退休及未来生产者/旧代次屏障。不能仅删除secure+recovery拒绝或单次鉴权保护。STOP负面/复用、发现历史/单向、实际无线更新/AUTO、高stereo5ms/30ms、校准、完整安全/SLE/第三方/长测及全部未修订M0～M5继续未完成；本阶段未改PCM、r1、2ms、缓存、credit、时隙或验收门槛。
