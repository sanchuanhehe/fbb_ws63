# SLE Host 密钥计算与 Controller ECC 边界

2026-11-16，接续2f74ee40f；goal ACTIVE，scope16b2及未修订M0～M5保持。

当前SLE调用点使用Host共享的公私钥缓存、`smp_ecdh_dh_key_reserv`及`mp_*`计算。
Controller的144B请求／129B工作区是另一条原生队列边界。**Controller ECC计数为0，
不能解释成SLE没有ECDH，也不应为了填该计数从Host硬调Controller。** 此为静态调用点
区分，不是ROM全局不可达证明、算法known-answer、内核free或安全回连通过。

## 本机直接证据

新增固定库 `src/protocol/bt/host/bt/ws63-liteos-app/libbt_host.a` SHA-256
`a3d5ae2b862c35a86c9e66d61ee1637fa2be816688ac0b6a4d9e11946e52ec30`。
GLE Host `b7f381bef8098e6acdd881c040a7c391afc8b7010c5bcafb6bc43be6a6279fc0`、
common `c81835b9afd169ce619e09626478714a627ee82efa609035345829adf1a835e5`、
Controller `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。

| 原对象／函数／偏移 | 直接观察 | 工程影响及未证明项 |
|---|---|---|
| gle_sm_key.c.obj generate_pub_pri_keys +4/+26/+44 | 调Host global private/public getter并复制到SLE记录 | 不读取、打印或另存密钥；缓存存在不证明算法结果或持久化 |
| gle_sm_proc.c.obj gle_sm_dhkey_check +18 | 调smp_ecdh_dh_key_reserv | 所查SLE DH路径走Host reserve，不用Controller144B计数作为其覆盖指标 |
| smp_reserv.c.obj public_key_reserv +a/+16/+32/+4a | mp_var_init→mp_seckey→mp_pubkey→mp_var_free | 同步调用路径；没有证明所有内部malloc/free结果或跨线程关闭 |
| 同对象 dh_key_reserv +8/+4c/+66 | mp_var_init→mp_dhkey→mp_var_free | 仍须核对原Host owner、scratch和释放结果，不把void返回当kernel成功 |
| global_public_key_calc +16/+18/+36 | 先写状态1、调reserve、后写2 | 这是另一全局计算状态；不能套Controller g_ecc_state的0/1意义 |
| ecc_calc_check +14/+26 | 状态1时循环调用osDelay，常量100000 | 本次未解释其单位或做最坏耗时保证；不得在实时Host路径额外调用它作为轮询门禁 |
| gle_sm_link_key_generate +90 | 调smp_cmac_reverse | 链路密钥生成与Controller会话KDF属于不同阶段，不能混同统计 |

现有`audit_service_abi.py --security`扩展同一提取流程，增加上述共享Host库和具体函数；
4库均先核SHA，按唯一对象/精确.text函数抽取，保留重定位及命令，不另造重复提取工具。
正式 `abi-sle-host-crypto-20261115-r2` 共102函数，7项指定调用点独立复核；1109工具测试
通过。没有应用C、SDK构建、设备操作或新算法验收。手工探索首个命令错选函数所属对象
导致objdump失败，保留部分目录；正式工具按nm唯一owner选择，不复用错误抽取结果。

## 接续策略

保留2eb53b6d Controller ECC门禁和NOT_EXERCISED结果，既不虚报其非空硬件通过，也不把
填满该队列作为所有SLE协议工作的长期前置。Host mp_*内部内存、全局缓存计算、旧SMP
事件及generation复用仍需关闭证据；一次鉴权／安全自动恢复guard继续保持。

下一先复用既有child-only错误密钥注入，保持父密钥、320B/10ms、r1/缓存/credit/无线不变，
复测当前安全任务/消息/密钥副本及正常父退出。区分启动未达媒体与实际媒体被拒收；
未生成PCM、没有错误载荷注入或没有故障退休，不能称完整数据面安全负例通过。
原正常判据/历史FAIL不修改，不把预期故障转成正常PCM成功。随后继续标准启停、正常
参数更新/AUTO、高stereo低时延、发现历史、恢复与完整M0～M5，不以参考审计代替它们。

```sh
python3 tools/ws63_audio/audit_service_abi.py FRESH --security
python3 -m unittest discover -s tools/ws63_audio -p 'test*.py'
```

原始输出、7项复核及命令在`artifacts/ws63-audio/sle-host-crypto-reference-20261115-r1/`，
index SHA-256 `4e10f15a765fa6bfc88170ec119e6df11f89e2b422f502bcb81069350f35f279`；
release-binding关联本地源码提交。无第三方、长测、校准E2E或完整安全接受声明。

## 2026-11-16：Host MP 工作区、内核路由与实际补丁映射

本轮只改静态工具、测试和说明。应用源码与6bfbe92b构建输入一致，没有新SDK构建、
PCM运行、烧录或复位。先确认无活动构建/实验，再在前轮正常RELEASE后的两板短暂停核、
读取非秘密元数据并恢复运行；没有调用加密函数、读取密钥或解引用工作区。

### 固定版本的直接证据与实现选择

ROM仍为`artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin`，
SHA-256 `22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`；
以上四个库的SHA保持。下表中的地址和偏移仅针对这组本机版本。

| 证据入口 | 直接证据或推导 | WS63选择／实现位置／验证边界 |
|---|---|---|
| ROM mp_var_init `[0x14a158,0x14a188)` | 请求2368B，写base到0x182880；proj=base+1472写0x182884，affine=base+2240写0x18287c | audit_service_abi.host_mp_rom_contract核对指令；偏移不是完整结构体尺寸证明 |
| ROM mp_var_free `[0x14a188,0x14a19c)` | 调0x14ce50后只清base，两个派生视图未清 | base=0且view非0符合原生退出行为；不能据此判泄漏，也不能证明kernel free成功 |
| ROM public helper `[0x14a20c,0x14a248)` | 内部绝对调用ROM init/free | 仅ELF --wrap不能截获这类内部跳转；不是全部ROM/间接调用的穷尽证明 |
| 安装ELF .rom_ram_cb_text，0x14ce50/0x14ce58各4B | 分别跳mem_frees/mem_news | 它们超出保存ROM末端0x14c000；改用file-backed ELF字节，工具拒绝从ROM空范围提证据 |
| common mem_news → BT Host osdep.c.obj:btos_new → osal_vmalloc → LOS_MemAlloc | GLE共享Host工作区的实际分配路由 | 与Controller ECC 144/129及RAM/AES工作区分账，不沿用其空计数证明本路由 |
| mem_frees → __wrap_btos_free → btos_free → osal_vfree → osal_kfree → __wrap_LOS_MemFree → ws63_native_task_heap_free → LOS_MemFree | 现有HCI/message匹配之外仍保留真实内核释放路由；原生void链丢弃结果 | 7项linked路由复核通过；没有给Host MP登记owner或实际kernel receipt，不能宣称已闭合 |
| libbt_host.a:osdep.c.obj btos_new/btos_free | 统计开关恰为1时，申请向4B对齐后增加4B头、返回base+4；否则无该头；free重读开关 | 本路由前缀是0/4B，不是DTS宏bit12的0/12B。未来receipt须保存分配时策略，校验释放时一致性；不能猜p-4或挪用RAM/AES映射 |
| smp_reserv.c.obj cache getters → ecc_calc_check → global_public_key_calc；gle_sm_dhkey_check → dh_key_reserv | 全局密钥懒初始化与每父连接DH是不同生命周期；ELF有10条所选直接引用 | cache状态2不是父generation2；indexed_callers只在有尺寸T/t函数内索引，排除数据/零尺寸别名，不证明无其他调用者 |
| common patch_bth_bg_common.c.obj mp_seckey_patch | 在.patch.text.on.flash，归档尺寸76B、当前链接68B | 只为该精确符号接受特殊段；仍要求唯一FUNC、起点0、正尺寸和有界反汇编，不以“无ELF直接调用”判未使用 |

原生btos_new失败会记录并panic；这里没有新增“分配失败仍继续”的适配。
osDelay(100000)的单位及完整计算耗时仍未核定，不在实时路径主动调用它探测完成。

### BIN补丁配置与两板读回：保留全表FAIL

本机一手源码：`src/build/config/target_config/ws63/patch_config/ws63-liteos-app.cfg`、
`src/build/script/patch/patch_riscv.py`、`src/application/ws63/ws63_liteos_application/main.c`
的patch_init和`src/drivers/chips/ws63/arch/riscv/riscv31/flash_patch.[ch]`。

Version1 APPLICATION表有194项（192指令、2数据），8B remap项；ELF patch_remap在
0x14c000、1552B，patch_cmp在0x14c610、788B。ELF是全零模板，postprocess填充应用BIN，
不能以ELF零模板判断现场补丁未安装。BIN remap从0x410开始，compare header在0xa10，
当前header为`[0,0x14c000,52]`。

mp_seckey的原ROM地址0x14a066，对应slot51/comparator=0x14a067；比较值仅清bit0，
保留半字地址bit1。AUIPC x6/JALR x0,x6按原ROM PC解码，两个应用BIN分别指向
node1的0x326cb8、node2的0x326d38，均等于各自ELF mp_seckey_patch。BIN没有配置
mp_var_init/free补丁。本工具只支持并严格检查当前版本表格式，不泛化其他版本。

前轮固件源码6bfbe92b，最后正常capture为`control-fault-source-gate-pcm-g305-20261116-r1`；
当前305=node1、301=node2。两板FPB control=7、remap base=0x14c000，前52项、slot51的
8B跳转和两个4B分配/释放veneer均逐字节匹配各自BIN/ELF。这是目标映射读回证据，
不是补丁曾执行、随机数质量、ECDH算法known-answer或安全恢复通过。

**原全192项字面比较仍FAIL**：尾部140项BIN为0，读回均为0x100000。原始snapshot中的
`configuration_readback_match=false`不改；独立bounded-interpretation只分列已证事实。
目前仅确认尾部bit0为0，没有核实其读回语义；不命名为“硬件强制ROM基址”或断言无效，
不忽略/归一化这些值，也不把此差异当作PCM故障原因或独立协议工作的长期前置。

空闲元数据两板均为base=0、proj=10897316、affine=10898084、cache_state=2、
heap_statistics=0。先用选定16B代码匹配ELF（并非全Flash核验），再读确切元数据地址。
这不是活跃计算/实际释放回执；此刻统计开关0也不证明历史alloc/free全程为0。

### 复现、实际验证与未完成项

```sh
python3 tools/ws63_audio/audit_service_abi.py FRESH --security \
  --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin \
  --layout-elf artifacts/ws63-audio/build-fault-source-gate-secure320-node1-20261115-r1/ws63-audio.elf \
  --image-bin artifacts/ws63-audio/build-fault-source-gate-secure320-node1-20261115-r1/ws63-audio.bin
PYTHONPATH=tools/ws63_audio python3 -m unittest test_audit_service_abi
python3 -m unittest discover -s tools/ws63_audio -p 'test*.py'
```

node2替换两个输入路径。静态工具不接触设备。正式输出`abi-host-mp-20261116-r5`与
`abi-host-mp-node2-20261116-r2`各109函数、8项ROM指令、2项ELF veneer、7项内存路由，
另有`abi-service-events-mp-regression-20261116-r2`原事件模式10函数回归。
9个针对性反例、1129工具测试通过；本轮C模型、SDK构建、新PCM实板均未执行。

原始只读设备证据在`host-mp-idle-snapshot-20261116-r1`和`host-mp-live-patch-20261116-r1`。
它们的诊断driver、确切OpenOCD命令及依赖SHA一同保存；命令短暂halt/read/resume，
没有reset/flash/函数调用/密钥与scratch内容读取，不用于活动流时延证明。
汇总`artifacts/ws63-audio/host-mp-reference-20261116-r1/review.json`，SHA索引
`index.json`为`31febf54857fed7b96bd48c7dd7e6acd8e7ae00127c2f64890de35890b963a3a`；
release-binding记录本地工具提交、固件源码及输入ELF/BIN哈希。早期错误空ROM范围、
首次特殊段提取中止、后续中间输出均留存，不覆盖为成功；只有上述最终有界输出用于结论。

下一实现按实际Host调用入口登记有界计算借用和2368B scratch owner，区分全局key缓存
与父连接DH；在真实LOS返回点给出精确内核指针/结果回执后才能退休。需覆盖并发、
取消、迟到调用、统计前缀变化及旧SMP/新代次；不能以无保护static或base=0替代。
当前一次鉴权/安全复用guard继续保持，不能据本轮解除。Controller ECC零队列保持
NOT_EXERCISED。STOP复用、逐帧补零、实际参数更新/AUTO、发现历史、高stereo低时延、
安全恢复、普通SLE、第三方与长测仍按goal继续；本轮没有修改其门槛或历史FAIL。

## Host MP借用与内核回执候选（2026-11-16）

接续36e5c71e3的静态审计，AUTH构建增加`platform/ws63_native_host_mp.[ch]`。
本机只有一份ROM全局工作区，适配器用IRQ保护的单个元数据所有者记录，不新增scratch、
PCM池或任务。`__wrap_mp_var_init`在原ROM分配前持有计算借用，返回后核对实际base、
两个视图及分配前后的BTOS 0/4B策略；`__wrap_mp_var_free`保持借用至原ROM返回。
同一任务完成一笔计算后可以由其他任务开始下一笔；并非永久绑定首个计算线程。

现有`__wrap_LOS_MemFree`先处理原消息所有者，再让Host MP识别其精确原生分配。
只在匹配系统池、当前任务、预期释放阶段和分配策略时调用真实LOS；不猜相邻分配。
调用内核前交出可用地址，保留串号和在途身份核对返回，只有真实结果0及ROM free返回、
base清零均成立才退休。内核失败保留隔离地址和未退休借用，不重试、不把void当成功。
没有读取密钥、工作区内容或BTOS头部。RAM/AES原路由与计数分开保留。

父鉴权/退休、KDF epoch退休及encrypt init/reset/deinit复核接入MP门禁。全局cache状态1
仅表示仍在计算而BUSY，0/2与工作区静止分别检查，不赋予父会话代次含义。
已确认的Host public/DH reserve必须实际调用两个包装入口，构建后在精确FUNC内检查；
ROM内部直接调用仍绕过ELF wrap，未证明全体未来调用者隔离。一次鉴权与安全复用guard
继续保持，未开放安全自动恢复。

原native init/free是void。若init重入、ISR/错误线程或工作区形状不可信，直接返回会使
后续原生算法访问缺失或他人的scratch，因此候选采用`osal_panic`终止这个不安全路径。
这与正常有界错误事件、可恢复协议故障分开，是本实现尚未具备优雅恢复的边界。
原生free的内核失败则留下sticky故障和借用，由正常门禁阻止退休；不强清资源。
不能将这些模型中的拒绝描述成硬件恢复通过。

资源静止后的任务出口增加`SECURITY_HOST_MP_RETIRED version=1`，只含计数、阶段、
策略和任务号。记录上的parent generation用于关联报告，不是逐次MP计算的父身份凭证。
构建/capture声明`crypto_host_mp_version=1`；现有`task_heap_evidence.py`严格核对声明、
链接证据、唯一记录、内核/原生两层计数和冷输出顺序。旧version0不追加新要求；声明1
却缺记录/证据仍失败。全零只记NOT_EXERCISED，不称实际kernel free或算法通过。
本轮同时修正该工具main退出码，证据缺失现返回1；不修改原UART或历史判据结果。

软件验证：24个原生借用/前缀/内核失败反例；完整ASan+UBSan模型769/770通过，25项
工具focused及1139工具全套通过。首轮两个模型因重复测试桩链接失败，保留r1，修正后
使用新r2目录；这不是设备故障或硬件通过。两角色正常secure320与G-key负例共4个SDK
构建、10项各自compiled custody检查、两份各109函数的ROM/ELF/BIN复核均通过。
模型中的1000次顺序地址复用/计算任务交接不是M5实板1000次启停。

两节点入口栈分别为init32/free32/kernel48/quiescent16B；OPEN选定路径2864、退休输出
112B保持。不是全调用链或异常峰值上界。组件已分配可写输入段比6bf候选增加164B，
其中.data_tcm76B、主SRAM的.plat_bss_flash88B，含冷报告静态快照；不含对齐、堆、
任务栈、厂商和Controller EM。既有stack_audit的non-SRAM汇总包含TCM，不能直接把它
解释为代码/ROM；本轮独立复核按W标志及输出段分账，原输出不覆盖。

复现示例（只构建，不写设备）：
```sh
python3 tools/ws63_audio/build_audio.py FRESH --control-node 1 --service-db \
  --service-properties --service-config --service-channel --pcm-session \
  --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 \
  --pcm-secure --parent-fresh-pair --pcm-layout-capture --pcm-tx-align4 --pcm-duration-ms 3000
python3 tools/ws63_audio/test_host.py FRESH --sanitize --temporary-build
# 再用新FRESH目录加--pool-1440；工具命令见上。
```
完整4份SDK argv在`host-mp-custody-builds-20261116-r1/receipt.json`，ELF/BIN/sign哈希、
两节点内存分账及调用帧在`host-mp-custody-software-20261116-r1/review.json`。
该目录index SHA-256 `97876154b2860305db66488e54e8f57ad017e160ec247539abb8ae327e7baf5a`，
5269文件逐一复核无差异；release-binding绑定本地源码提交。实板尚未执行，本轮没有
kernel硬件回执、算法、安全复用、校准E2E或完整普通SLE回归通过。

M0～M5、高stereo低时延、
STOP复用、补零归因、正常更新/AUTO、发现历史、安全恢复、SLE、第三方及长测仍未完成。

### 04c12f470 两角色实板接续（2026-11-16）

已按前述同一配置完成`control-host-mp-pcm-g301-20261116-r1`与`...g305...`，
每轮均烧录精确signed候选、nRESET建新boot、正常fresh pair，再运行双向320B/10ms。
没有改缓存、r1、2ms门槛、credit或无线时隙。两轮资源/map/事件/STOP尾帧、Host MP
及原RAM/AES/message/worker独立门禁通过；原normal control总结果仍FAIL，不覆盖。

| 实际G/T映射 | 正式应用有效PCM／数字消费 G,T | 补零 G,T | Host MP分配＝真实kernel成功＝native返回后退休 G,T |
|---|---|---|---|
| G301/T305 | 302,300／302,300 | 0,0 | 2,2 |
| G305/T301 | 296,298／296,298 | 5,2 | 2,2 |

四端合计8个MP计算的原生借用均退休，kernel_failed/pending/faults=0，现场prefix均0、
cache_state2、最后计算owner15。证明的是已包装Host工作区的真实成功释放与原生返回，
不是逐计算parent generation、ROM内部全覆盖、算法known-answer、缓存私钥清除或安全
自动恢复。4B统计前缀、kernel失败和fatal错误路径仅有模型，尚未实板。

合计1211个源帧、1209次接受，1196次正式有效交付＝数字消费；内容错误、重复、ISR
回调为0。T301有2次无credit拒绝（expired/full/state/busy均0），5帧native TX到RX入队
计数UNKNOWN缺口，原生错误描述符5，补零7。`7=2+5`只是总计数闭合，没有逐帧对应，
不得据此将补零全部结案或将UNKNOWN命名为空口/MIC/CRC错误。
1204次native offered均freed，其中blocked4/copied1200；1200份copy均退休，stopped4＋
正式1196。21个已交付STOP尾帧按DRAIN全部消费；不能外推为通道复用/重START或1000轮。
TX1209均UNCONFIRMED，结果未改成ACK成功，资源/credit仍独立对账。

四端资源最终pool/borrow/queued0、credit2/native FREE2、TXPD/buffer0。原RAM/AES各4次
真实kernel成功，消息28、原生HCI node302、worker4退休，Controller ECC仍0未执行。
两轮原总FAIL各保留七个False：pcm_tx_success/pcm_ordering/pcm_deferred_trace/
pcm_rx_ownership/configured_radio_profile/secure_pcm_acceptance_implemented/pcm_source_policy。
没有按新MP局部成功放宽它们。

实际源first-to-last跨度2.989917～3.049805秒，45秒是观察窗口；没有校准E2E、99.9%、
小时/24小时长测或完整SLE回归声明。四端有限Host checkpoint均3432/8192、overflow0；
MP冷输出在该checkpoint之后，不构成含新printf/panic/全部加密异常路径的峰值证明。

原始UART、flash/reset命令和SHA、原FAIL、独立门禁及顺序/源时间保存在
`artifacts/ws63-audio/host-mp-custody-hardware-20261116-r1/normal-summary.json`；
计数补充为`source-rejection-supplement.json`。128文件combined-index SHA-256
`87a95f48788d27acd9d03f7438bd1be1f12fd79db11fe0370b2e9f0cd2e4831f`；
release-binding关联实现04c12f470与本地结果提交，完整源码/固件哈希仍在软件capsule。
复现flash和control argv见每轮`-receipt.json`；离线可直接运行
`python3 tools/ws63_audio/task_heap_evidence.py artifacts/ws63-audio/control-host-mp-pcm-g301-20261116-r1`，
另一映射改g305。该命令不访问设备，保留原control FAIL，不能当M0～M5整体通过。

新候选G-key故障路径虽已构建，本轮未烧录；下一接续错误密钥退出及旧SMP/未来调用者/
代次安全边界。停止重启、逐帧补零、正常更新/AUTO、高stereo低时延及剩余协议工作
继续保留，安全复用guard不解除。本里程碑只补实际Host MP回收证据，不关闭goal。


## 排队配对请求的原生上下文身份（2026-11-18，接续 a9f6e791）

本次先复核工作树和进程：只有原有.gitignore/20个iso_probe未提交文件，没有活动的
本会话构建或硬件实验。上轮legacy首连接失败仍保留，未复位/烧录；E310保持23121309。
该失败发生于鉴权前，不能将以下排队SM缺口归为其根因。BODY仍是显式软件适配体经
opaque native入口，当前local立即交付；r1路径/实际头生成者/高格式/AUTO仍未闭合。

发现的具体缺口：原SM队列票据只固定回调、参数所有权和FSM实例。原厂
`gle_sm_pairing_start_core`在执行时才以请求中的地址查安全记录，接着使用record+88
父连接。因此入队后若记录/父上下文变化，旧请求可在同一FSM中作用于后来的上下文。
现有generation-safe timer与父KDF epoch不能自动证明该命令也已隔离。

本机证据来自同一固定GLE Host/四库SHA（见本文件开头），复用`audit_service_abi.py
--security`，新增查询器和disconnect caller的提取，完整111函数/对象/重定位在
`artifacts/ws63-audio/abi-security-pair-context-20261118-r2/`：

| 原函数/偏移 | 已核实内容 | 适用边界 |
|---|---|---|
| gle_sm_pairing_start_core +2/+8/+58 | 参数+1传入地址查询；安全记录+88为父连接指针 | 是本机私有ABI，不是标准报文布局 |
| gle_dm_secu_link_find_by_rmt_addr +14/+18/+1c/+26 | 比较6B地址与record+81，沿链表下一项；仅调用memcmp | 无分配/协议回调；不宣称内存破坏时仍有时延界 |
| gle_sm_link_release +2/+1a/+2c | parent+18取handle；按handle查record并清record+88，状态5/6保留记录 | 仅函数返回不等于全Controller/异步SMP静止 |
| gle_disconnect_create_cfm | 所选ELF调用现有__wrap_gle_sm_link_release | 不是所有ROM/间接/未来producer封闭证明 |

唯一生产修复仍在原`ws63_native_security_queue`的20个票据，不建新队列：

- 有效入队的pairing-start只保存record/parent/handle和本机release epoch，不保存密钥。
  消费前重新查找并比较；记录/父/handle变化或epoch失效时，走原生NULL-instance
  `gle_fsm_free_arg`取消，仅释放该请求自己的参数，不执行配对或伪造鉴权成功。
- 复用原SM release wrapper，在原生release入口与返回两侧持有有界lease；odd epoch
  表示函数仍在执行，even表示该调用已返回。入队发生于release中间也不能在地址完全
  复用后被当作新请求。结束使用handle/epoch/owner token，不再解引用原parent。
- 32个handle的epoch不清零；耗尽、嵌套release、错误上下文或不匹配token产生sticky
  fault，不能绕过真实原生清理或强清资源。release在途使原quiescent门禁BUSY。
  票据仍等producer/consumer/native-node各自返回后才能复用，credit/TX/RX不变。
- 原来缺少安全记录且执行时仍缺少时，保留原生错误路径；若期间新建了记录则取消。
  被安全取消的请求可能由上层原有超时退出，未伪造一个成功或原厂鉴权回调。

新epoch仅是“已观察原生SM release调用区间”的身份；不是公开audio generation，也
不是实际radio释放确认。未覆盖其他SM命令、SMP数据入站、所有HCI事件或Host缓存未来
调用者。原一次鉴权、persistent KDF tombstone、secure+recovery禁止全部保留。

资源退休后的原任务出口新增`SECURITY_PAIR_CONTEXT_RETIRED version=1`，只输出全boot
计数；generation只关联报告，不给每个配对请求伪造父代次。build/capture声明
`crypto_pair_context_version=1`，编译链接审计及task_heap reader严格匹配。零请求或
未观察release为NOT_EXERCISED；被动端不必本地主动配对，零记录的闭合快照不冒充该
分支执行，也不妨碍另外的真实kernel-free回执。旧version0历史结果不追加新要求。

软件证据：旧C已在“入队后parent替换”模型复现错误执行，原FAIL保留；新实际C模型
覆盖稳定/记录替换/parent替换、精确地址ABA、release区间入队及inline消费、无记录、
handle变化、其他handle release、counter耗尽、错token/ISR/错任务，以及原队列/SM
timer/HCI所有权回归。模型中的记录/原生FSM/原生release/时钟是夹具，没有新RF、
算法、真实secure恢复或首连接根因验收。最终源码/固件/模型/内存/复现argv和初次宏/
取消上下文错误均在`security-pair-context-software-20261118-r1/review-r2.json`分账。

下一继续其余旧SMP/HCI/Host cache来源围栏和正常错误密钥/异常退出，具备真实旧资源
静止证据后才开放新父代次；同步推进BODY正式周期交付与既定M0～M5，不因本项局部
修复声称安全自动恢复完成，也不把RF接线限制变成其他软件工作的长期阻塞。

最终软件验证：ASan+UBSan640池1146/1146、1440池1147/1147，工具1323项通过。
两BODY节点的9项compiled guard审计通过；普通SLE节点版本0、未链接新增guard入口。
三SDK构建通过，组件432输入逐hash一致。现有111函数本机ABI提取与新ELF的record+88
四字节copy、parent+18/+19读取分账；Host64位模型的指针访问器不冒充原RV32指令执行。
原2026-11-16 Host-MP硬件证据用新版reader另存回放仍通过，未重写原报告或当作新HIL。
本次没有新算法/QEMU/硬件结果。元数据552B及栈/ROM边界详host-stack-budget.txt。

提交前追加counter边界复核：首个候选只在release epoch耗尽时记录故障，未阻止地址仍
相同的旧排队请求继续进入handler。原反例在consume夹具中以RESOURCE而非预期BUSY
暴露，保留于`security-pair-context-counter-boundary-20261118-r1/red-test.log`，不改判。
最终在current检查中同时拒绝既有queue fault，取消参数仍依原ABI、保持sticky故障；
加强overflow用例为“先入队，再耗尽release epoch”，不是只测API拒绝。
最终采用r2模型及三份r2 SDK，1146/1147再次通过、432输入一致，工具1323/111函数ABI
复用不变的工具/原库结果。首个r1候选保留但不作为最终候选，不允许据其较弱用例验收。

首版草稿索引包含focused-build对象树；此次定向重编覆盖其中4个可变构建文件，
原index/verify按当时结果保留，superseded.json明确列出失效项。旧source、模型、SDK、
原始失败日志没有覆盖。最终r2索引排除可变对象树，仅绑定保留的快照/日志/ELF和独立
结果；不把首版草稿当作仍完整匹配的证据。没有通过重新计算旧索引来掩盖变化。

最终证据`security-pair-context-validation-20261118-r2/index.json`8078项SHA复核，索引
SHA256 `0a61ed269c7fb5ba2a12020dc2f110e7852c4a7a17ea62dade3ba40b48dc9c77`；
同目录release-binding.json在提交后绑定432个组件blob和正式工具输入。两BODY signed
SHA256为`8c706267880cad303f333e646384f4162ade56c6b829355b8fd0fc09d141b5d4`、
`94b7c3f4fcd110a86ac3998e50a88b27334eea104be785eee0559b527f763af7`。
复现用counter-boundary目录builds.json及host各result.results，目录名须用新名字；
只构建/软件执行，不刷设备。通过项限于上述软件/静态范围，goal保持ACTIVE。


## 2026-11-18：三个排队加密命令的上下文与取消副本

接续87b1bdae；goal ACTIVE。E310 RX2仍接23121309，按用户回复只做软件核查。
没有新烧录、复位、停核或RF改接；此前第4轮prehost故障现场及未执行轮次保持。
本轮不把该鉴权前故障归因于后续加密队列，也不解除secure恢复／KDF tombstone。

本机直接证据复用`audit_service_abi.py --security-hci`，输出
`artifacts/ws63-audio/abi-security-command-context-20261118-r1/`（51函数、16对象及重定位）。
GLE、common、Controller原库SHA与上文一致，review另行重核原库/对象/函数/重定位。
该提取在扩展linked审计前完成，保留当时driver及hash；不伪称由后改driver产生。

| 本机原生入口／对象 | 实际参数或行为 | 采用及边界 |
|---|---|---|
| gle_sm_enable_encryption／gle_sm_cmd.c.obj | btos_new(22)，+0..1为handle，+2..17为16B key-copy | 只保存handle身份；不读取/记录key值 |
| gle_sm_encryption_param_req_reply／同对象 | btos_new(20)，相同handle/key区，尾部flags | 同上；不推断整个SM密钥缓存布局 |
| gle_sm_encryption_param_req_negative_reply／同对象 | btos_new(2)，仅handle | 绝不清写+2..17；ASan用恰好2B对象验证 |
| gle_sm_cmd_read_support_crypto_algo | 全局查询、NULL参数、0参数长度 | 不从NULL/全局查询猜handle；保持原生流程 |
| gle_dm_secu_link_find_by_handle +10/+14 | record+88取parent，parent+18读取handle，非分配链表遍历 | 与原地址查询共用同一record/parent身份；是此版本私有ABI |
| gle_aa_enable_encryption／gle_aa_secu_ui.c.obj | 复制key后memset_s(argument+2,16,0,16) | 正常执行仍由原厂处理；不在原handler前破坏正常key |
| gle_aa_encrypt_param_req_reply／同对象 | 同样复制并清除16B参数副本 | 原generic gle_fsm_free_arg取消仅free；因此取消分支需补该副本清除 |

唯一责任位置仍是原`ws63_native_security_queue.c`，复用20票据及已有release epoch：
有效START/REPLY/NEGATIVE入队时固定native handle、record、parent、release epoch；执行前
复核，包括参数handle未被改变、全局sticky fault、odd/耗尽epoch及当前release区间。
失配不进入原协议consumer，以NULL-instance走原cleanup，不伪造成功回调。相同地址
在release返回后复用，也不能使先前票据重新有效。仅新捕获的请求可以指向新上下文。

取消START/REPLY时，只用volatile byte store清除已由该原生参数持有的16B副本，再调用
原cleanup；不改handle、尾部flags、原SM key cache或其他请求。NEGATIVE/QUERY不清写。
无票据／已知合法入队但捕获失败且尚未发布时，也依已核实的owner ABI清除并cleanup；
非法ISR/instance/cleanup/flag仍隔离，不猜测释放。cleanup和producer未返回前票据保持
占用，包含cleanup重入场景。清除计数耗尽仍执行清除并保持fault，不能用溢出重开恢复。
原生handler/cleanup返回不等于任务层LOS_MemFree的真实成功回执，此层不冒充该证明。

`SECURITY_PAIR_CONTEXT_RETIRED version=2`追加handle_captured/checked/cancelled及
secret_cleared；scope为`SM-native-context-subset-not-all-SMP`。它是boot计数，generation
仍仅关联报告，不是逐请求公开父代次。build/capture声明crypto_pair_context_version=2，
reader严格绑定对应13项linked见证与完整字段；version1历史保持可读，不追加新字段。
零请求/未观察release仍NOT_EXERCISED；不能以计数闭合证明未观测的未来producer已关闭。

软件证据在`security-handle-software-20261118-r1/review.json`：
- 旧87b实际C配同一新夹具：20个预期失败，另一个NEGATIVE无key取消对照通过。旧C与
  原失败不改写。原生record、FSM、producer参数分配/正常consumer/free均明确为模型。
- 新实际C有51个三类命令用例：稳定、parent/record/handle变化、精确地址ABA、release
  中入队/inline、无记录、其他handle release、epoch/计数耗尽、取消/队列满、坏handle、
  捕获失败、非法ABI隔离与cleanup重入。22/20/2B真实host分配检查容量，源key夹具不变。
- ASan+UBSan640/1440池1197/1198，工具1330；三SDK（两加密BODY及普通SLE）通过。
  两BODY的selected compiled erase loop为arg+2到arg+18、sb zero、逐字节循环，共16B；
  这是静态RV32见证，不宣称本轮实际执行了该RV32循环或完整CFG/原生producer闭合。
- 两BODY和两个模型快照中431/432组件文件与最终一致；唯一header在终态后修正文档
  注释，去注释token逐字节相同。SLE快照432/432一致。保留built/final SHA及精确差异，
  不改快照、不以“全部逐hash相同”描述。普通SLE signed hash与前版完全一致。
- 初次定向ctest筛选误含5个未构建target，为Not Run；原记录保留，精确筛选67/67通过。
  完整两池均执行全套。成功host build对象树按回执删除，source/JUnit/日志及关键exe保留。

复现（NEW为新输出目录，完整argv也在model result、SDK manifest及review中）：
```sh
python3 tools/ws63_audio/audit_service_abi.py NEW --security-hci
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio
python3 tools/ws63_audio/build_audio.py NEW --control-node 1 --service-db --service-properties --service-config --service-channel --pcm-session --startup-policy ready-gate --iob-open-lead-events 20 --parent-timeout-ms 5000 --pcm-duration-ms 1000 --pcm-secure --parent-fresh-pair --pcm-layout-capture --pcm-tx-envelope --pcm-rx-envelope --pcm-body-transport
# 另一节点改为--control-node 2；以上只构建，不操作设备。
```

此修复只覆盖已识别三个原生handle命令和pairing-start的旧上下文，不封闭所有SMP/HCI
入站、全局Host cache、Controller异步未来来源。安全自动恢复、算法、错误密钥/MIC/
重放全路径仍未验收。BODY的LOCAL立即交付不是r1达标，RF唯一封装责任仍缺独立空口
证据；标准周期交付、真实更新/AUTO、高格式低时延、普通SLE、恢复及长测继续未完成。

最终证据索引`security-handle-validation-20261118-r1/index.json`3993项SHA复核，索引
SHA256 `61f5f3f510f30ab3c977d0658d5f8b9ef78623e2d62541f4db1fa9d3016e920a`。
同目录release-binding.json在本地提交后绑定最终组件/工具blob。BODY node1/node2 signed
SHA分别`ea8ca539b2f92d5407b7b9360981e6807e77299d3dbfd46a3b3e52fa5f16e215`、
`d3fbc362d459496aa7709dbc6f4408e221948710cfbff84d15d13d54bb61510b`。
普通SLE仍`b20d0b58c8d1205beabed6aee06d3dab4ef86aad07df34c5227f2faec49b6fb5`。
上述仅构建与软件/静态范围，不是本轮硬件或第三方通过；goal保持ACTIVE。


## 2026-11-19：入站加密状态事件的排队身份

接续3b44fce1及原安全整改，goal ACTIVE。上一post-TX第3轮reason28失败仍保留：公开
SDK仅声明0x10/0x11，原厂ACB inactive timeout分支可产生28，但本次日志没有该分支
执行证据，不能直接命名该轮为某已证超时。旧第4轮未执行，不补跑成成功；这次修复
也不将鉴权前失败归因于后续HCI事件。原secure+recovery禁止与persistent KDF
tombstone保留；普通明文恢复管理已有实现，不重写一套连接器。

本机直接指令/表证据：`artifacts/ws63-audio/abi-security-event-context-20261119-r3/`，
原库SHA及命令见manifest.json，固定Host/Controller身份与既有记录一致。

| 固定对象／入口 | 直接证据 | 本次采用及边界 |
|---|---|---|
| lm_gle_acb_srv_enc.c.obj / lm_gle_acb_send_encryption_change_evt +0..+0x32 | 分配4B，handle LE16在+0、status在+2、flag在+3；opcode 0x30011 | 非密钥事件，不读取flags含义或密钥 |
| pub_if.c.obj / hci_gle_send_evt_msg | callback参数type162、packed opcode、payload、length | 不把0x30011直接当16bit事件码 |
| hci_if.c.obj / api_c2h_write、hci_init | opcode uxth，转发4B payload | 事件码为0x0011；不是标准线上音频字段 |
| tladapter.c.obj / pack_msg_ptr、bth_recv_data | type162路径写event LE16、length LE16后复制payload | Host所持copied frame为8B：11 00 04 00 + handle/status/flag |
| gle_hci_core.c.obj / gle_hci_tl_recv_data_buff | 12B envelope，+4 copied begin、+8 end；入原internal FSM | 在现有唯一入队gate捕获，非新增队列 |
| gle_hci_ev.c.obj / hci_tl_gle_recv_event_proc、gle_hci_cbk_traverse | 解析4B frame头，分配/复制payload并dispatch；NULL instance释放copy和envelope | stale只走原NULL-instance处置，不能仅fsm_free |
| gle_aa_secu_ui.c.obj / .rodata.g_gle_sm_cbk +8/+12 | 事件0x11及重定位gle_aa_encrypt_change_cbk | 保留原注册/dispatch机制，不换consumer签名 |
| gle_sm_cmd.c.obj / gle_sm_reg_cfm_cbk、gle_sm_encrypt_change_cbk | CFM41注册；从+16 payload取handle，再按handle找record、取消record+292 timer并更新状态 | 排队后再查handle可命中新记录，因此加record/parent/release epoch复核 |

对象名称以manifest/重定位为准；部分桥接对象由common库提供。上述静态证据没有执行
新算法、RF或第三方互通，也不证明全部未来HCI/Controller producer闭合。

唯一修改位置仍`ws63_native_security_queue.c`：只识别审计过的0x0011/4B参数，捕获
handle、record、record+88 parent、parent+18 handle及已有release epoch；执行前再核
同一身份、未在release区间、epoch未耗尽、原参数身份及共享sticky fault。记录替换、
parent替换、精确地址ABA、release中入队等均不能进入原协议consumer。取消继续原
NULL-instance双层释放及真实native node free-return对账，producer/callback/free未返回
前票据不退休。格式错误的已知选中事件在发布前安全处置并保留fault；非法外层ABI仍
隔离，不能猜释放。其他事件只辨识前两字节event码，不解读或复制其参数。

本修复围栏只覆盖enqueue→dispatch；事件若由旧Controller producer在新绑定后才产生，
仍需更上游的身份与关闭证明。缺记录事件不允许稍后碰巧绑定新record；可能通过既有
上层超时失败，不伪造鉴权结果。没有修改完整自动安全重连的禁止条件。

固定20票据复用原padding新增1byte标志，实际RV32 tickets仍960B；event_stats中已有
handle计数复用，无新增PCM池、credit、任务、timer或逐帧堆。新冷态行
`SECURITY_HCI_CONTEXT_RETIRED version=1`及build/capture `crypto_hci_context_version=1`
只报告boot事件子集，非逐audio generation证明。reader将缺失/重复/异代/不闭合报FAIL，
零检查为NOT_EXERCISED；选中compiled witness、原事件/节点所有权和原FAIL独立保留。

当前软件/硬件结果及复现见本节后续回执；本项不改PCM/BODY/地址/时限，
P0=B+2、F=B+4、D=F+3、320B/10ms、BODY323/MIC4/TXPD327、60ms/r1/2ms/credit2
保持。旧两字节错位、EM源重叠、Host迟到、TX UNCONFIRMED、逐补零、RF唯一封装仍分别验收。

软件回执：`security-event-context-software-20261119-r1/review.json`。实际旧C反例
record/ABA错误进入consumer；stable对照原consumer执行，但新计数不存在，不能称
stable功能回归。最终85定向模型ASan/UBSan/default LSan通过（未关闭LSan），1494
工具测试通过；两加密周期SDK及一普通SLE构建通过，两个453组件输入与最终源码逐
hash一致。普通SLE无新guard入口、contract0；该镜像不等同于很早版本的SLE镜像，
本轮尚未进行普通SLE实板。原生FSM/record/分配/释放是夹具，RV32部分为静态见证。
BODY node1/node2 signed SHA256：
`0cd04603b07bb999d52f1d9ff8574022e0323c24a8a0262ad0708da292061f83`、
`402f7a9af5acade24cd0dfbcbf77f038ce36f89c5017a5280e53f0c6add78066`。
ABI r3表渲染在BODY构建工具快照后扩充，仅静态导出main；各工具版本/hash均保留，
不声称构建时使用了后改exporter。

复现：ABI用上文命令新NAME；定向模型用README的CMake命令，构建
`test_native_hci_event test_native_security_queue test_native_sm_timer test_hci_encryption_chain`，
ctest筛选`^(native_hci_(internal_event|encrypt_context)|native_security_(queue|pair_context|handle)|native_sm_timer|hci_encryption_chain)`；
Python `python3 -m unittest discover -s tools/ws63_audio`。两个SDK按
`configs/pcm-body-security-event.json`的arguments加`--control-node 1/2`，普通SLE仅
`--control-node 1 --service-db --service-properties --service-config`。这些只构建，不操作设备。
下一按该config冻结四次G301/G305/G305/G301，每端两代名义3s、40s仅观察，保持全部
原质量判据，前host失败/生命周期或身份证据缺失即停；不是旧未执行第4轮的补跑。


## 2026-11-19：e341f99c 固定四轮真实周期PCM与安全事件回归

固件源码e341f99c53f8158b1da3a10ae5536b516fcf15ea；reader对账补严c8f8fdaa，未改
镜像。按configs/pcm-body-security-event.json执行G301/G305/G305/G301，各端两代
名义3s源，40s仅观察。四轮全部执行，没有补跑旧D失败后的第4轮。旧reason28失败
及其未执行轮次保留；这次没有复现该失败，不能因此宣布原始原因已解决。

| 新轮次 | G板正式回调＝消费 | T板正式回调＝消费 | 正常保留通道STOP/START/RELEASE及资源 | 原质量结果 |
|---|---:|---:|---|---|
| 1 G301/T305 | 425 | 599 | 通过 | FAIL |
| 2 G305/T301 | 390 | 595 | 通过 | FAIL |
| 3 G305/T301 | 473 | 599 | 通过 | FAIL |
| 4 G301/T305 | 444 | 573 | 通过 | FAIL |

八端各1次真实加密状态事件captured=checked=1/cancelled=0；原HCI envelope/node/
worker退休账、父鉴权与新context reader独立通过。硬件只覆盖正常事件，旧record/
ABA等取消分支仍仅主机夹具验证，不冒充硬件故障注入或全部安全恢复。后置reader
审计发现“captured>checked且无native取消”可能错误通过，保留合成反例；增加
原取消额度扣除checked-stale后的独立闭合条件，18定向工具测试通过，四轮原始
结果及所有固件不变，不是修改验收器让PCM通过。

分账结果：4823生成、4818公开接受、4815原生接受/装载/退休/Host取回；5公开拒绝
与3后续原生准入拒绝独立。公开TX_OUTCOME为4815 UNCONFIRMED、3 expired、0
confirmed/cancelled/failed；原生TX ledger expired=cancelled=0，不能把公开3 expired
写成硬件flush或空口超时。所有原生资源真实退休后credit恢复2，不等同对端交付。

正式4098帧＝数字消费4098帧（1,311,360B），内容/重复/ISR应用回调错误0。64个
有界正式回调CRC样本、八端各首native TX/RX BODY及实际TXPD独立核验；不是逐包
RF或跨芯片证明。62个已交付STOP尾帧依原绝对播放轴排空，无cancel/expire；再次
START复用关联，最终RELEASE。8个终态及2个预检快照13资源均0/CPU恢复。

176准入迟拒、488派发迟到、18原生RX错误、673补零分别报告；这些计数作用域不同，
不能相加或与生成减交付直接对应为无线丢包。逐补零与UNKNOWN未闭合。四轮完整
周期chain/按时质量仍FAIL；4098内容正确不能替代>=99.9%及校准时延指标。16段
源首末跨度2.989449..3.030172s，不是40s持续源，也不等于1h/24h长测。

新候选没有改封装与时限：P0=B+2，F=B+4，D=F+3，BODY323/PCM320/MIC4/TXPD327；
B=29412/P0=29414/F=29416/D=29419、stride1532/capacity1528。前缀B..F-1
为48000a00，before/after native install相同，原地址恢复通过；不将B前两字节
或F前两字节命名成已证标准头。align4/EM重叠/块界/MIC/安全退休保护保留。
E310 RX2仍接309，无新RF证据，唯一封装责任/重复头及第三方兼容继续未完成。

复现/原始证据：`artifacts/ws63-audio/readiness-security-event-20261119-r1/`内
preflight、matrix-plan、round-driver、driver-round-*及每轮完整argv；烧录只在既有
授权、匹配安装身份和资源已退休后执行，不能对活动设备盲重跑。四个
control-security-event-0*-e-g*-20261119-r1保存UART与原始control-result.json。
只读重现命令：
```sh
python3 artifacts/ws63-audio/security-event-context-hardware-20261119-r1/seal.py
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/security-event-context-hardware-20261119-r1/input-sha256.json
```
最终索引3268输入SHA逐项复核，索引SHA256：
`b5d10e9f74fdcc660d016ea597c9b5adff603bddb9bbc39f18cb3e1ecde29d39`。
独立reader源/18测试及合成旧false-positive随证据保存；初版索引回执保留，最终
增加reader和公开TX outcome分账，原UART/固件/FAIL未改。软件节点另有2812输入
索引`33b8ad3b3f7d664f7667df2780449fe98a94764ec21e0a74d7611e8a36776329`。

当前E G301/T305正常RELEASE、CPU运行，无活动实验。安全事件子集修复不等于
完整自动恢复；full secure重连禁令/KDF tombstone保持。普通SLE本轮只构建、未做
新的SLE实板；错误密钥/MIC/重放、恢复/长测、完整同步/校准E2E、RF互通、AUTO
及高格式低时延M0～M5继续未完成。主线回到已测source/flush/RX/Host时间预算和
周期交付：G最后源代1189/1200超声明3ms、最大6548us，不能把新增安全保护或四次
正常建链当成该预算已修复；不改r1/2ms/60ms/credit/无线取得通过。
