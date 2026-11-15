# WS63 Controller crypto-worker 句柄所有权

2026-11-15，基准 `3a80dfbd1`。goal 仍为 ACTIVE，沿用 `16b2c50d` 范围及全部未修订 M0～M5 门槛。本阶段是生产代码、主机模型、SDK 与静态证据，**尚无本候选硬件结果**。

## 直接证据与实现选择

| 本机证据 | 本轮处理 |
|---|---|
| ROM `13637a..1363ce` 经 trampoline `14c9d8` 创建唯一 crypto worker；`1363dc..136402` 销毁后无条件清零全局句柄／标志 | 在真实 RAM create/destroy 入口保留独立所有权，ROM 清零不抹除回收义务 |
| 原 `dts_task_destroy` 设置 a1=0 后跳到 void `osal_kthread_destroy`；当前链接代码先 `LOS_MemFree(handle)`，再 tail-call `LOS_TaskDelete(tid)` | 检查实际内核删除结果，删除成功后才释放句柄；其他任务继续原实现 |
| OSAL 分配一个保存 task ID 的 4B 句柄，构造参数包含 DETACHED=256 | 句柄不是 80B 派生任务、64B AES 任务或任务栈；分别对账，不经 dts_free 释放 |
| 实际 TCB 步长108，state+4、flags+8、ID+20、entry+24；SYSTEM bit1、DETACHED bit0 | 强制链接审计；仅单核编译；调度锁内复核身份、非当前／system、detached，并防止 ID 在检查与删除之间复用 |

原库／ROM未改。版本仍固定为 Controller `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`、ROM `22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`，由正式工具重新校验。精确对象、重定位、ROM片段及实际ELF绑定保存在 `artifacts/ws63-audio/abi-crypto-worker-node{1,2}-20261115-r2/`。

## 生产契约

`platform/ws63_native_crypto_worker.[ch]` 仅在现有 parent-auth 构建加入，不新增任务、PCM池、credit、队列、定时器或堆申请，不改变 PCM、缓存、r1、2ms、时隙或鉴权期限。

1. 下交原创建函数前登记唯一、单调序号和构造中义务，返回后保存实际句柄／ID；原生创建失败可退休未分配义务。其他 entry 的参数和返回值原样转交 native alias。
2. 回收须匹配所持／native句柄、exist／need-delete、Controller owner 和构造状态。ISR、重入、未知身份、序号耗尽及重叠创建保留故障，不制造静止结果。
3. 调度锁内复核真实 TCB。已 UNUSED 的同 ID 槽记 already_gone，不对其调用删除；活任务必须是原 crypto entry 的 detached 非system／非当前任务，LOS_TaskDelete 返回0才继续。
4. LOS_MemFree 前撤销地址查询权，义务持续至实际free返回。错误保留独立句柄元数据及 sticky fault，即使ROM清零也拒绝静止和后续本类创建；不强制清理或自动复位。删除与句柄free分别计数。
5. parent_auth_queues 检查新门禁：pending／native标志非零为BUSY，故障为RESOURCE；已有门禁不变，private material 不提前清除。
6. 只在原退休报告入口输出一次任务上下文 SECURITY_CRYPTO_WORKER_RETIRED version=1，包含计数和非秘密原始返回值，无地址、key、IV、逐帧打印或ISR应用逻辑。

这是 **boot-global worker类**，不是逐parent代次归因；报告generation仅关联采样。零计数表示尚未执行，不能证明非空硬件覆盖。

## 已验证范围

- 最终 `host-crypto-worker-20261115-r3` **567/567**、`host-crypto-worker-pool1440-20261115-r3` **568/568**，ASan／UBSan；既有ptrace限制下关闭LSan。17组新增模型包含正常／已退出各1000次、普通任务透传、创建／删除／free失败、错误身份、system／joinable／self、错误owner、ISR、重入及缺少删除请求。内核、分配器和native lifecycle为模型，不是执行原RISC-V二进制或硬件故障注入。
- 父鉴权模型验证新门禁BUSY／RESOURCE时private material保持原样。**1028项工具测试**通过；定向集33项，包括新7组编译证据反例。
- 最终 `build-crypto-worker-secure320-node{1,2}-20261115-r4`、`build-crypto-worker-selected320-node1-20261115-r4` 三个SDK通过；AUTH强制17项worker链接见证、遥测presence及既有安全／timer／node／PCM审计。
- 两份最终ELF／ROM独立审计通过archive9、ROM9、retirement13、基础binding7和新worker17。仅为正向指令／函数边界见证，不是完整CFG或未来生产者证明。
- 原r1 SDK因未识别实际调度trampoline被拒绝；原失败保留。r2构建通过，但独立CLI拒绝无FUNC长度的native alias；已修复overlay以保留原函数大小，并拒绝可能被改名绕过门禁的同目标文件引用。r3为detached检查前的中间版本，不能混作最终r4。全部模型、原拒绝及中间固件留存。
- 默认对照与旧 `build-never-connected-selected320-node1-20261115-r1` 的bin、sign、pkg、ALLOC及PT_LOAD全部相同；属于软件等价，不是新增普通SLE硬件通过。

最终sign SHA-256：

```text
node1 d3768d70db1b0b2eb33a07e4ebfb19f310f34fea4036df8b464cd1bb30359cce
node2 5851f4e95713e08cfa1a5cacba8359dba6fe42957868bb532618238df4ce36ec
```

## 静态预算、证据及复现

节点1 selected OPEN仍2864B；自身帧create48、destroy32、identity16、quiescent16、parent retirement64B，不含原生调用链、内核、IRQ及上下文，不能当峰值证明。

同配置组件SRAM输入111207→111271B，writable SRAM111179→111243B，新增64B（owner12＋退休报告52）。另有初始化可写TCM stats52B，新增可写静态对象合计116B。现有stack_audit的code_or_readonly_non_sram_bytes含data_tcm，本轮该数字不能当纯代码／RO预算。原native worker／任务栈不增加；完整heap峰值及全机RAM未测。

索引 `artifacts/ws63-audio/crypto-worker-software-20261115-r1/index.json`，同目录release-binding绑定本地提交。正式源码／工具／测试／说明入Git，原始固件、map及日志留artifacts。

```sh
python3 tools/ws63_audio/test_host.py FRESH_MODEL --sanitize --temporary-build
# 另加 --pool-1440 验证大池ABI
PYTHONPATH=tools/ws63_audio python3 -m unittest test_crypto_worker_link test_crypto_producers
python3 tools/ws63_audio/audit_crypto_producers.py FRESH_ABI --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin --elf artifacts/ws63-audio/build-crypto-worker-secure320-node1-20261115-r4/ws63-audio.elf
```

三次最终构建的完整命令在 `crypto-worker-builds-20261115-r4/receipt.json`：320B／10ms、20-event OPEN lead、fresh pairing、3000ms源；构建不烧录。secure+recovery及一次auth门禁未放开。

## 下一步及未完成项

冻结提交后进行两角色新鲜配对／加密320B，独立验证非空worker回收、正式PCM、尾帧和既有HCI／credit／map／资源门禁。删除失败、地址复用抢占、OOM及取消尚无硬件证据。

本轮仅补OS worker句柄，不补完80B／64B派生任务、AES引擎／中断、Controller保留消息、service来源截止及旧tag／handle代次屏障。安全恢复仍禁用。原失败、STOP、发现／历史绑定、AUTO、高格式、校准时延、安全、普通SLE、第三方和M5长测继续未完成。

## 独立观测器接续，硬件执行前

生产源码已冻结为 `139dc2c111a83fc6e802d9fbcc90806ec2bc3f5b`。复用 `hci_event_evidence.py CAPTURE --crypto-worker`，不新增固件开关、任务或队列。采集复制manifest的typed worker1，profile在设备操作前拒绝混配；独立读取器要求build／capture版本相同及17项完整编译见证。

静止快照与非空执行分开：requested=allocated+create_failed=serial，allocated=deleted+already_gone=freed，pending／fault／rejected／free错误为0；按类别校验最后delete原始返回值、owner、同parent退休顺序及干净复位窗口。freed=0只能为NOT_EXERCISED。保留parent原fault，不将资源专项当作鉴权、PCM、KDF计算或恢复成功。

9组新读取器模型、30项相关定向及1037项完整工具测试通过。旧eb537b6e两角色HCI报告逐字段重放相同，旧capture开启worker选项均明确拒绝。模型、日志、工具及旧结果对照位于 `artifacts/ws63-audio/crypto-worker-observer-20261115-r1/` 索引。未重复Host-C模型／SDK，无新硬件结果。软件候选及全部原失败继续保留；下一步在安全边界烧录139dc2c1最终固件，执行正常fresh-auth／加密320B角色交换。
