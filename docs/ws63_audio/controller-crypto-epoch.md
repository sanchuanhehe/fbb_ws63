# 父连接 KDF 入口代次与关闭门禁

2026-11-15，基准049aa8dc，goal **ACTIVE／未完成**，范围16b2c50d及全部未修订M0～M5不变。
这一步解决已识别父KDF入口的“退休后还能重新提交”缺口。它是完整安全恢复的组成部分，
不是完整原生generation/future-producer屏障，**未开放安全自动恢复或移除一次鉴权保护**。
不改PCM载荷、格式、缓存、r1、本地2ms、credit、无线参数及原验收门槛。

## 已核实证据及覆盖边界

原库 `src/protocol/bt/controller/bgtp/ws63-liteos-app/libbgtp.a` SHA-256
`017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。
精确对象lm_gle_acb_srv_enc.c.obj、函数lm_gle_acb_set_sk_hash_task：

- +2 `lui s1,0x500`，+18 `or s1,s1,a0`，构造 **0x00500000 | acb**。不是0x05000000；
  既有部分主机模型使用不同synthetic tag，不能把它当作实际ABI。
- +90的R_RISCV_48_LLUI指向 `lm_gle_acb_retrieve_sk`，+96以a3传owner；+2e调用RAM hash，
  +66调用原生key_deriv分派。callback身份与tag共同识别本父KDF，而非猜任意tag都属于该父连接。
- 原生实际heap task仍RAM80/AES64、tag+52/callback+56/active+60，未改变Controller heap布局、
  事件opcode或标准线上报文。新增generation只在组件私有元数据中。
- 28条消息实际内核free证明仅属于0bec旧候选的消息层。RAM/AES旧任务层仍以void dts_free
  返回后退票，**尚需关联其实际LOS_MemFree结果**，不能用消息成功替任务证明内核释放成功。

Hi3322/Hi3372的异步完成、资源退休和自动连接分工作为参考；此实现采用WS63本机入口，
不复制对方偏移、位号、定时器或时间单位。源码与证据索引见下文。

## 实现

`platform/ws63_native_crypto_epoch.[ch]`只在原AUTH路径接入，无新任务、heap、payload池、
PCM队列、credit或业务头。

1. `ws63_parent_auth_arm`在private owner已绑定后绑定acb/generation和Host任务身份。
   新模块绑定失败会保留FAILED清理语义，不留“已绑定private但仍IDLE”的可重试半状态。
2. RAM/AES构造入口在分配前判断精确callback/tag，为票据登记父generation；分配／发消息
   期间父连接退出，发布前再次检查。预期关闭拒绝为CANCELLED并计数，不伪造OOM或发送成功。
3. 实际native callback之前再次验证generation、OPEN状态和ISR安全的父binding。已关闭／
   失效代次抑制native callback，仍由既有task loan完成安全清理。AES原函数仍会发owner消息，
   不能因为callback被抑制而省略消息门禁；公开PCM应用回调仍在任务上下文。
4. `parent_auth_retire`在媒体、原父及peer静止后，先持久关闭该父KDF入口，再等待原安全
   队列/任务/消息/record门禁，最后epoch退休及private copy清除。STOP保留父连接/通道期间
   不关闭epoch；同一已鉴权父连接的媒体STOP/START语义不变。
5. 内部EMPTY→OPEN→CLOSING→RETIRED；close只允许原父已不alive、精确Host/acb/generation。
   **RETIRED保留tombstone，当前不允许再次bind，包括新generation**。这保持原一次鉴权
   限制，未把它作为最终产品能力。正常原生重用/生产者关闭屏障完成后才可实现受控rebind。
6. pre-arm精确父KDF保留原native行为但记录unscoped；随后bind明确失败，不能追认代次。
   foreign父或其他callback保留原行为、不赋予虚构generation。它们不属于本门禁的完整
   生产者关闭证明；单对单正常观测要求unscoped/foreign0。后续既有密钥回连需单独接入和验证。
7. 仅在现有退休输出一次 `SECURITY_CRYPTO_EPOCH_RETIRED version=1`，不输出key/输入/结果、
   callback地址或每帧PCM。admitted是本地KDF策略允许次数，不等于分配成功、空口成功或PCM交付。

## 软件验证

- `crypto-epoch-host-20261115-r2` **689/689**；`crypto-epoch-pool1440-host-20261115-r2`
  **690/690**，ASan+UBSan，原ptrace限制下LSan关闭。新增10个实际epoch C模型及6个RAM/AES
  组合模型；prearm/外来callback不作为本父证明、真实tag、close前alive、错任务/代次、
  五类债务、私有分配期关闭、活动AES/RAM、关闭后两类新提交、owner消息单独BUSY以及不重开。
  这些模拟原生堆/消息/ISR/状态推进，不是实际ROM算法、内核失败或负面硬件实验。
- **1085工具测试**通过，包括编译/原库反例、闭合快照及配对版本。默认旧捕获不追认为含新门禁。
  首SDK候选被旧参数见证拒绝：GCC在`mv a0,s4`与fsm_msg_alloc之间安排4条store。
  新审计只允许最多8条范围内的store，不跳过call/branch/算术/寄存器改写；严格验证实际调用
  参数为已检查PRIVATE=1，私有AES metadata phase现为+20。保留原拒绝和负例，不改分配长度。
- `build-crypto-epoch-secure320-node{1,2}-20261115-r2`与selected320-node1-r2 **3SDK**通过；
  独立两ELF各14项新链接及5项精确原库见证通过。旧20项AES/原消息/原安全审计全部保留。
  默认bin/sign/pkg及完整ALLOC/PT_LOAD七项与049aa默认对照严格等价；未声称普通SLE新硬件通过。
- 组件SRAM输入112273→112393B，writable112245→112365B，**+120B**：RAM/AES metadata各32、
  冷报告ce56。TCM初始化stats另+56，selected writable输入合计 **+176B**；private auth新bool
  吸收原padding。不包含对齐、heap、任务栈、Controller EM、完整厂商栈或全机预算。
- 所选OPEN2864B、报告112B及AES submit64B不变；RAM begin64、epoch bind/admit32、
  close/retire48、current/callback16B入口。不能机械叠加所有函数，也不是ROM/IRQ/内核峰值上界。

软件提交时本候选尚未实板。049aa的1186正式=消费、19尾帧、15补零/14native错/4拒绝及
原总FAIL/TX UNCONFIRMED保留为旧来源，不挪作本候选结果。

## 证据与重现

软件封存 `artifacts/ws63-audio/crypto-epoch-software-20261115-r1/`，release-binding绑定本地提交；
完整source/command/ELF/map/固件/SHA/模型/JUnit/原拒绝/独立结果都保留。
`abi-crypto-epoch-node{1,2}-20261115-r2/`、`stack-crypto-epoch-node1-20261115-r2/`为静态边界。

最终sign SHA-256：node1 `685652db8b1f464bd65287931bbae224b01a8e6082bc3bca8bda997e6ef459cf`；
node2 `81b25c4ce867ef6f55998081438b982b44c0a0ae9d8662639ec1a8c7854391bd`。

```sh
python3 tools/ws63_audio/test_host.py FRESH --sanitize --temporary-build
# 独立输出名另加 --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test*.py'
python3 tools/ws63_audio/audit_crypto_epoch.py FRESH_ABI --elf artifacts/ws63-audio/build-crypto-epoch-secure320-node1-20261115-r2/ws63-audio.elf
python3 tools/ws63_audio/crypto_epoch_evidence.py artifacts/ws63-audio/FRESH_CAPTURE
```

下一安全边界：先正常320B两角色，确认本机真实父KDF的admitted/callback/close/retire；0为
NOT_EXERCISED。之后补RAM/AES真实内核free结果、Host/Controller其他生产者及所有旧消息/
引擎/ECC/代次隔离，再解除guard实现安全回连，不能仅以本scope退休宣布完成。
STOP/补零逐帧、发现历史/单向、真实无线更新/AUTO、高48k24stereo双向加密5ms/30ms、
完整安全/普通SLE/第三方、1h/24h/1000启停/100恢复和全部未修订M0～M5仍未完成。

## 内存段说明纠正

0bec文档曾把“冷报告TCM”和“初始化stats SRAM”写反。旧message模块实际：.data.stats88
在.data_tcm；audio_control .bss.cm88在SRAM；metadata320+mode2+报告88共SRAM410，TCM88，
总selected writable **498B未变**。本轮按map纠正文字并保留本说明，不更改旧输入段和原始数据。
