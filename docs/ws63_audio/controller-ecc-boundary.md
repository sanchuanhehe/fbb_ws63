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
