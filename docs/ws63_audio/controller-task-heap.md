# RAM/AES任务：真实内核释放与原生借用结束

2026-11-15，基准96d18934，goal **ACTIVE／未完成**，范围16b2及未修订M0～M5不变。
不改PCM、缓存、r1、本地2ms、credit、无线参数、算法或原验收门槛，安全恢复/一次鉴权保护保持。

## 缺口与证据

原生dts_free是void：ROM136706→13668c→固定14cec8→osal_kfree→LOS_MemFree，OSAL
丢弃其返回值。旧RAM/AES代码在dts_free或整个encrypt_done_aes返回后直接记freed，不能
排除实际内核失败。旧结果保持“到dts_free返回”，不追认为内核成功。
原消息层28次和worker4次已检查内核结果，也不能替代RAM/AES任务的状态证据。

原库/ROM/OSAL/kernel pins与controller-message-custody.md一致，本轮未改库、ROM、内核或
备份；两ELF独立复核固定跳板、实际系统池/指针转发、原内核目标及原调试前缀ABI。

## 实现与所有权

- `ws63_native_task_heap.[ch]`为原有8个RAM、8个AES元数据票据各加8B回执，记录实际allocation
  base、0/12B前缀与LIVE/EXPECTED/KERNEL/OK/FAILED。没有额外payload池、queue、任务、credit。
- 分配后attach；调用原free之前prepare检查分配模式，拒绝模式变化后错误读取原调试头。
  支持本机稳定的0/12B模式，不宣称动态切换全局allocator模式安全。
- 复用现有 `__wrap_LOS_MemFree`，消息未认领时转入任务路由；只比较**精确已拥有的kernel base**。
  同时修正消息层原raw-12等替代地址匹配，避免把相邻未拥有分配误认领。其他分配保持原
  kernel调用、参数和返回值；没有递归wrap固定__wrap_osal_kfree。
- kernel前先移交地址身份，保留slot/serial/任务债务；实际返回后按不可复用token更新回执。
  不按可能已复用的地址寻找旧对象，也不在free后解引用原task或payload。
- RAM仅在自己的FREEING阶段允许内核free；AES原生完成仅在callback已退出、borrow为NULL、
  精确completion token仍匹配时允许。提前释放借用对象、错误pool、重复/不明释放均隔离并fault。
- 真实kernel0且回执已归属后，**仍等待整个原生free/完成函数、callback和producer loan退出**，
  才增加任务freed/complete/cancel并退票。AES self/owner消息仍由既有消息层单独退休。
- 非0结果保留allocation的隔离身份和任务pending，报告原始结果；不重试、清零或伪报成功。
  缺失kernel观察、token/end不可信也不能退票。故障状态继续阻止parent材料/epoch退休。
- `parent_auth_queues`及epoch退休增加共享heap门禁。退休后任务上下文输出一次
  `SECURITY_CRYPTO_TASK_HEAP_RETIRED version=1`，不输出key/数据/地址；IRQ只做有界元数据处理。
  新 `crypto_task_heap_custody_version1`为双端强类型契约，旧捕获不会自动升级。

这里的内核成功是allocation资源证据；不是空口ACK、对端PCM交付、全引擎静止或future/gen屏障。
对其他crypto callback、未入队生产者、旧消息/句柄重用、ECC及整个reset/terminate流程仍需补齐。

## 软件验证（提交时尚未实板）

- `crypto-task-heap-host-20261115-r4` **709/709**、pool1440 **710/710**，ASan+UBSan；既有ptrace
  限制下LSan关闭。20个新增模型：共享回执/两种前缀、内核失败隔离、漏过钩子、不可信end、
  借用中提前free、模式变化、相邻不归属对象、实际地址复用以及RAM/AES生产C组合失败路径。
  内核/ISR/分配器为模型，不是原RISC-V或物理内核错误注入。
- 原r2/r3地址复用模型自检FAIL保留：测试自己按旧地址选owner，以及ISR查询误期望BUSY；
  改为按正在KERNEL状态选模拟owner、ISR查询CONTEXT。生产代码仍按token，未放宽退休规则。
- **1096工具测试**，新编译/strict快照及配对版本反例通过。r1 SDK被静态地址顺序拒绝：
  GCC把真实kernel调用移入同FUNC move-only尾跳thunk。见证现识别FUNC范围内、最多8条、
  仅move/nop后直接tail到原kernel的调用，不接受branch/call/load/越界伪装，不声称完整CFG。
- `build-crypto-task-heap-secure320-node{1,2}-20261115-r2`与selected320-node1-r2 **3SDK**；
  两ELF各16新任务见证，加13 ROM/14消息后端见证，原AES/epoch/HCI/安全审计保留。
  默认bin/sign/pkg及完整ALLOC/PT_LOAD七项严格等价，不算普通SLE新硬件通过。
- 组件SRAM输入112393→112633，writable112365→112605，**+240B**：两类回执128、共享stats56、
  冷报告56；TCM不增，无新增任务栈/heap。非对齐/全机/厂商栈/Controller EM预算。
- selected OPEN2864/报告112保持；free_owned/aes_task_free/原生AES IRQ各32入口，
  两类claim48、共享router48。不是机械相加的峰值、ROM/内核/ISR完整上界。

sign SHA-256：node1 `2d43ba3cb759f554da24ec93688146774f8a14e2c417b7b21cd3d67950714b42`；
node2 `5b1c6902084cc3e75ce3954bc9d45f1cd15477c4a3e7fa794aa0f7207368b73f`。

## 保存与接续

`artifacts/ws63-audio/crypto-task-heap-software-20261115-r1/`保存源码、全部命令、模型/JUnit、
原拒绝及哈希index，release-binding绑定源码commit；build/ELF/map/原始输出均在artifacts。
ABI为 `abi-task-heap-node{1,2}-20261115-r2`及`abi-task-heap-backend-node{1,2}-20261115-r2`，
预算为`stack-task-heap-node1-20261115-r2`。

```sh
python3 tools/ws63_audio/test_host.py FRESH --sanitize --temporary-build
# 独立输出名另加 --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test*.py'
python3 tools/ws63_audio/audit_task_heap.py FRESH_ABI --elf artifacts/ws63-audio/build-crypto-task-heap-secure320-node1-20261115-r2/ws63-audio.elf
python3 tools/ws63_audio/task_heap_evidence.py artifacts/ws63-audio/FRESH_CAPTURE
```

下一正常320B两角色，必须观察两类非空kernel成功及所有outer loan退休；0为NOT_EXERCISED。
错误/漏钩子/借用/模式变化目前仅模型，正常内核0不能替代这些硬件负面。之后继续剩余生产者/
旧消息/ECC/引擎/代次重用才开放安全恢复。96d旧1199正式/20尾帧/1补零/2native错及原总FAIL/
TX UNCONFIRMED不挪作新候选结果。STOP/补零逐帧、发现历史/单向、实际更新AUTO、高stereo
双向加密5ms/校准30ms、安全/SLE/第三方、长测及全部未修订M0～M5继续未完成。
