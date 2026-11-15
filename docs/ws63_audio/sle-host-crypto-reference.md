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
