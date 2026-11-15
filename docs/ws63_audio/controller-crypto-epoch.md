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

软件提交时尚未实板，后续实测见下节。049aa的1186正式=消费、19尾帧、15补零/14native错/4拒绝及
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


## 8c5d8af4 两角色实板接续

源码/观察器 `8c5d8af452b0e4f3a4cb2a5a5dbd0371621da892`，同一r2候选依次G301/T305、
G305/T301，新鲜烧录/nRESET、正常配对与原320B/10ms加密配置；45s是观察窗。

| 角色／板 | 匹配父KDF admitted=callbacks | bind/close/retire | 正式RX=实际消费 | 补零 | native RX错误 | STOP尾帧DRAIN |
|---|---:|---|---:|---:|---:|---:|
| G301 | 1 | 1/1/1 | 298 | 0 | 1 | 6 |
| T305 | 1 | 1/1/1 | 299 | 1 | 1 | 3 |
| G305 | 1 | 1/1/1 | 302 | 0 | 0 | 7 |
| T301 | 1 | 1/1/1 | 300 | 0 | 0 | 4 |

四端均parent generation1/acb0、Host owner15、phase3、fault/unscoped/foreign/denied/
callback_blocked0。这证明**四个真实匹配父KDF的普通代次生命周期**，不证明关闭后请求
已在硬件拒绝；后者及私有期/活动期取消、旧回调、rebind仍仅模型或未执行。

**不要扩大unscoped0的含义。** 它只统计pre-arm的精确父KDF，其他callback原样保留、
不归属本父代次。RAM/AES各观察4个普通任务，但本轮每端父KDF只有1个，未逐任务记录kind，
不能称RAM和AES两分支均已硬件验证本代次保护，更不能称所有加密任务/生产者已有generation。

- 消息层28 enrolled/framework_free/真实内核free，pending/fault0；HCI节点302实际free。
  RAM/AES各4个普通task完成／dts_free返回，worker4个实际删除/free；**前两者仍缺任务级
  LOS_MemFree结果关联**，不能把其freed字段写成8次已核实内核释放成功。
- 正式**1199=消费1199**，内容错误/重复/ISR回调0；20个尾帧全部DRAIN，无尾帧取消/过期。
  仍**1补零、2原生错误**，原总FAIL两轮、七项False均保留；TX1210全UNCONFIRMED。
  原生位未核实，不称CRC/MIC/flush；补零和计数差未逐SDU结案，不称空口丢包。
- offered=freed1208、copied=copy_retired1203、paused blocked5；service1203=stopped4+
  pushed1199；TX减native入队2仅为计数差。公开池/borrow0、credit2，native FREE2，最终
  native/TXPD/buffer/associated/实际queued0，正常终止计数与ACK记录保留。
- 每端源first→last/first→closed：G3012989665/2999767µs、T3053030030/3048214µs、
  G3052989784/2999525µs、T3013049629/3058516µs；约3s，不是45s持续源运行。
- 有限Host水位T305 **3812/8192**，另外三端3432/8192，全部overflow0。T305在phase2
  （AUDIO_ENABLE/OPEN）完成后首次记录3812，之前phase0为1880、phase1完成3076；
  父鉴权已先于phase0完成。本轮静态OPEN2864、AES submit64及报告112未变，不能把单轮
  增量直接归因KDF门禁、某函数自身帧或IRQ；实际指令/上下文峰值尚未定位。保留原波动证据，
  仍满足当前8KiB/≤7KiB工程门槛，不是所有安全/异常/ISR路径的上界。
- verified0、未校准E2E/外部LA、未执行≥99.9%长测/完整安全/SLE/第三方或高stereo/AUTO。
  少量错误较旧轮下降不构成调度、无线或本改动的因果证明；没有交替AB或统计保证。

原始捕获 `control-crypto-epoch-pcm-g{301,305}-20261115-r1/`，含原总结果、UART及每项独立
观察；`crypto-epoch-hardware-20261115-r1/summary.json`保存全部端点/源时长/失败/边界。
硬件index116项，SHA-256 `0d784959c3b295fe0ec0c584af994ce38d14a6640333f202b759ac8152c74ba2`，
追加资源/时延未校准/阶段水位复核单独index，不改原软件4270SHA和旧FAIL。固件SHA同上。
资源附录11项index SHA-256 `7e2ef5c7151b7f6c6bdfc2eb83854c8003dc8e6f6cc614f64a37d38b527ac9e2`；
阶段水位7项index SHA-256 `bcb6d06267ed3aa1385919ca817bd6eb19f10de38d0e2e818dad0871c1f044af`。
后者独立解析每个已选boot的所有HOST_STACK_PHASE，校验字段/单调水位/阶段及原UART
SHA，保留首个达到最大水位的记录；不把有限最大值当全路径上界或具体指令的归因。

下一优先补RAM/AES任务真正内核释放及失败保留，再继续其他Host/Controller入口、旧消息/
引擎/ECC及代次重用屏障，之后才开放安全回连。STOP/补零逐帧、发现历史/单向、真实无线
更新/AUTO、高stereo5ms双向加密/校准30ms、完整安全/恢复/SLE/第三方、长测与全部未修订
M0～M5仍未完成，不以物理reset当软件恢复、不以本scope退休宣称完整generation隔离。

2026-11-15 任务内核释放软件接续：见controller-task-heap.md。新增per-ticket回执及
原LOS钩子的RAM/AES路由，真实kernel0+outer loan结束才退票；失败/漏钩子隔离。
709/710模型、1096工具、3SDK通过，新候选未实板，旧dts_free返回记录不追认为kernel0。
其他来源/旧消息/代次/引擎/ECC及恢复继续未完成，guard不解除。

2026-11-15 fa126a0e两角色：RAM/AES各4真实kernel0与最终task loan退休相符，非旧void
记录追认；失败/漏钩子/借用/模式/同址复用仍仅模型。1201正式=消费、21尾帧DRAIN，
本轮补零/native错/拒绝0，但原两总FAIL/七False及TX UNCONFIRMED保留。约3s源/45s
观察，无校准E2E/长测/完整恢复；详controller-task-heap.md，goal与guard保持。

2026-11-15 ECC借用边界接续：见controller-ecc-boundary.md。父seal/退休与epoch增加原生
ECC producing/completing、queue/state/scratch门禁，原144/129布局/算法保持；745/746模型、
1109工具/3SDK，新候选未实板。原生void返回不是ECC真实内核释放，future/旧代次和安全
回连仍未完成。原FAIL/范围16b2/高目标/全部未修订M0～M5保持。

2026-11-15 2eb53b6d两角色：ECC实际bind各1/4574空快照，无ECC submit/done，明确
NOT_EXERCISED；父KDF四次正常代次退休与RAM/AES各4真实kernel0保持，不能替ECC证明。
1201正式/消费、21尾帧、补零/native错/拒绝0；两总FAIL/TX UNCONFIRMED保留，T305有限
Host4004无溢出，不是算法/单函数归因。详controller-ecc-boundary.md，恢复guard保持。
