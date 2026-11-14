# 0x25/0x26更新事务所有者：软件层，原生端尚未接入

2026-11-14连续更新修正：current.instant必须配合全局origin_group；仅在实际读回和
退休完成后推进，choose/resolve/send及成功owner→selector交接不再固定revision1。
独立反例及516/517模型、889工具、八SDK/350输入与6650文件索引见
[iob-update-origin.md](iob-update-origin.md)。八份app部署/ALLOC布局同e5c90795，
普通PCM两份严格ELF头指针差异保留，未重烧；新分支未链接/未实板执行，完整
arm/readback/媒体fence/时间轴和生产0x25/26/AUTO仍未完成。下方早期模型不覆盖此修正。

2026-11-14接续说明：下方2026-11-07/08为历史快照，producer token/ACK及OPEN控制
租约已有ea9ddaa9及后续证据，不能据旧段落判定仍全缺。当前新增私有period-only
真实START程序/实际后读回和scheduler-only lease退出，见native-period-program.md。
没有注册到本owner，没有组合媒体/父map/安全fence或完整旧新SDU时间轴，故正常
0x25/26实际安装及AUTO仍未完成；不通过空set_param或恒OK后端提供虚假成功。
本轮513/514模型、883工具、八SDK仅软件证据，默认hooks也须独立实板兼容检查。

2026-11-07开始，2026-11-08终态复核；接续23c62438。补零实验八轮已终止后继续协议
主线，没有覆盖它们的FAIL、31条缺行或原观测门槛。设备当前停在已完成的普通SLE
空ISO回归（G23121301/T23121305），未烧录本更新代码。

当前新增core/audio_iob_update_owner.[ch]，**没有生产调用者、更新构建开关或公开成功
接口**。原生安装器、LLCP生产者token和事件生效回读还没有实现；不能把本主机模型
称为两板0x25/26、AUTO或M0～M5通过。当前service仍没有可执行的运行更新路径。

## 已复核的标准与实际边界

复用iob-parameter-update.md所列本机T/XS10002 V2.2.0 §7.2.19.3、图93/94及
§7.3.2.40/.41的提取与原PDF证据；0x25是T发出的3B请求，0x26是G发出的9B指示。
0x26参考旧参数最后一组起点，加当前slot单位的offset才是新起点。继续复用
已有audio_iob_update_prepare、参数归一化、immutable labels、完整planner；不新建
时隙计算器、不将wrapped distance整除当作真实扩展ordinal。

新增audit_iob_abi.py --update-only，先校验本机libbgtp.a SHA256
017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f，只取两个实际对象：
- evt_task_gle_iob.c.obj的set_param四字节01458280：li a0,0；ret。FSM preproc表第三项
  事件0xb0003，relocation+0x14指向该函数。函数本身没有安装或完成逻辑，返回0不算成功。
- init_sed+0xc8调用update_sed；后者+0x2e置a1=0，在+0x74/+0x96分别清raw SED26/36。
  这些是直接store证据，不在此命名未知字段，更不把整段初始化作为安全运行切换。
- start_cbk+0x2c写env150、+0x58写env164；是原16bit事件相关字段，不是已证明的
  扩展旧事件组ordinal、标准SDU序号或nonce连续性接口。

实际提取在artifacts/ws63-audio/abi-iob-update-owner-20261107-r1，含原对象、精确
section、raw table、relocation、工具源码/命令和SHA。所有未知安装边界明确列出，
native_update_ready=false。预编译库不是停止实现的理由；这些结果用于选择源码接入
位置，而不是调用空函数或套用Hi3322内部偏移。

## 事务契约

绑定真正已接受的ESTABLISH及原labels父代次/ISO epoch，单Host所有者持有状态。
当前准备模型只支持slot4=125us；不会据此声明其它slot或全部合法模式已支持。

1. G可主动请求应用已接受标签；T可发0x25，请求后等待G的0x26。标签必须在本ISO
   epoch通过真实REQ/RSP/ACK/quiet提交；不把pending、旧epoch或未知标签当可应用。
2. 每过程固定绝对<=2s期限。重试、重复请求/指示不续期；没有credit/暂忙可等待，
   已知永久错误保留。choose/resolve从真实调度所有者提供扩展ordinal，只有pure preview。
3. G预检后发0x26，T可直接接受合法主动0x26；单独的提交接受、控制ACK、arm接受、
   实际生效回读和资源退休分开。G须等自身IND ACK；T自身REQ若已发送也须先等其ACK。
4. send带本地procedure token；ACK/reject必须来自原TX生产者保存的同一token。
   RX线上报文不带该token，传入0；禁止在晚事件派发时直接读当前sequence冒充归属。
   同父/ISO/opcode但属于上一过程的ACK/reject不能推进新事务。原生LLCP目前没有该
   token生产接口，实际适配必须补齐后才可启用，不能只在service投递时补当前值。
5. 完整预检后重新读真实Host时钟；send/arm后端还须在最后原生发布边界复核实际
   deadline/instant/父状态/资源。不能使用进入poll时的旧now签字；模型覆盖预检墙钟
   跨deadline而禁止send/arm。没有修改r1、本地2ms、播放缓存或现有2s超时。
6. arm OK仅为异步接管，retained=1；错误也可能retained=1，此时不得重试安装或清零。
   取消须请求后端停止、等待控制quiet及更新定时器/旧资源/回调fence，不强制释放。
   指示已经发布/收到后的模糊失败隔离owner并要求父清理。明确peer拒绝、尚未指示或
   arm的T请求可按真实control quiet安全失败；不把每个拒绝都伪装成应用成功。
7. readback必须是原生实际生效后的规范56B参数及parent/ISO/old-new revision、旧
   ordinal、生效tick、crypto epoch和两方向单调identity。逐字节/逐身份核对，拒绝旧
   revision、错wire、错时刻、安全epoch变化或counter回退。成功切换的identity下界
   保留到下一切换，第二次不能拿旧回读重新开始。单调模型并不证明本机nonce完整ABI。
8. 回读和旧引用真正退休后才发布新current/revision。若实际回读已确认，但退休前
   超时：结果仍失败、applied=1、committed_revision仍旧值、需要父清理，不谎报回滚。
   applied=0只是“未得到有效回读”，不能作为硬件完全没改动的证明。take仅消费一次。

对G已收到REQ但后续预检永久失败，当前只保留本地失败/清理结果；服务层向对端的
正常拒绝/碰撞响应尚未接入，也不能声称对端已获知拒绝。on_event未接受的未知标签
或忙冲突同样要由下一阶段单一协议所有者处理。此边界必须在开放生产接口前补齐。

没有堆分配、应用回调、ISR逻辑或PCM缓存；大工作对象归owner，busy拒绝回调重入。
多连接必须各自拥有实例，不能把该存储变成全局scratch。旧新PCM时间轴、在途SDU、
计数与nonce实际连续性必须由后续原生arm/readback/retired实现，当前没有虚构默认后端。

## 验证范围

最新host-iob-update-owner-20261107-r3为408/408，大池对应409/409，ASan/UBSan。
新用例复用真正labels codec/事务与update_prepare，后端是明确model：G主动、T请求、
IND早于REQ ACK、重复不续期、错误代次/方向、未知/冲突标签、控制拒绝、无credit、
取消、资源退休等待、错误后仍retained、缺失ACK、延迟回读、十类错误回读、期限边界、
30bit/full-wrap扩展ordinal、连续切换identity下界及旧过程ACK/reject均覆盖。
模型不提供本机调度/安全/时延证明。18项相关ABI/clock/TX-copy工具测试通过，3组是
新增update witness检测正反例；真实两对象提取另存，不把synthetic detector测试当ABI。
前r1/r2模型和SDK保留，只r3模型/r2SDK是最终带producer-token契约的源码。

两端build-iob-update-owner-node{1,2}-20261107-r2交叉构建exit0，每份311个C/H/CMake
输入与最新模型/本次源码逐一匹配。新函数全部被GC，raw/sign/app.fwpkg分别与原
818efe3c空ISO镜像逐字节相同；没有新运行期instance/RAM或硬件更新结果，未重复刷相同
镜像。签名SHA仍为node1 5b0e146008ef97603e8625321ac261ae4b17db0d973477677a024b13083df1e4，
node2 d74aaf29be2d2c90ad03da4c40cc1c4c10f3597fee926aeb6035c0a59b9c3358。
构建base23c62438带修改，不能仅用base代替保留source hashes。node1编译器.su给出
bind96、request48、on_event80、poll96、take32B；node2增量没有新.su，标缺失不当0。
这些不是嵌套调用/ROM/IRQ峰值，也不作为未来真实后端8KiB栈余量证明。

完整源码/工具、模型、构建、ABI和校验留在
artifacts/ws63-audio/iob-update-owner-software-evidence-20261108-r1/index.json。
索引只在所有生产者退出后建立，不收录仍写入的自身输出日志。具体文件数与复核见
同目录verification.json。主机、交叉编译、静态ABI、硬件结果分账。

## 复现及下一接入点

```sh
python3 tools/ws63_audio/test_host.py NEW_OWNER_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_OWNER_POOL --sanitize --pool-1440
python3 tools/ws63_audio/audit_iob_abi.py NEW_UPDATE_ABI --update-only
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/iob-update-owner-software-evidence-20261108-r1/index.json
```
SDK用各driver-command.json的实际argv换新目录串行重现（sle-control.json/iso_lifecycle）。
这些命令不烧录/复位/访问设备；Python3、Clang/CMake、SDK与已装交叉工具链为依赖。
正式工具说明见tools/ws63_audio/README.txt。所有原FAIL和旧基线保持。

下一直接补native LLCP TX token生产/消费fence；再从已审计event_start/调度边界实现
旧组ordinal、原子arm、实际readback和回调退休，接回service及business planner同一
预算，完成正常约定生效。不能收到0x26就调用init_sed或重新发0x22替代更新。两板真
切换、PCM在途与时间轴、反向切换、STOP/断链/超时、安全和回退尚未验证。原M0～M5、
低时延/业务AUTO、安全恢复与长测目标继续ACTIVE；本软件层不是这些目标的完成替代。


2026-11-08原生token接续：ws63_native_llcp新增publication-owned token/租约及callback
快照，正常OPEN已接入，详llcp-tx-identity.md。peer reject只有RX时的候选关联，不能
冒充本owner的精确REJECT token；实际更新的拒绝适配和原子生效后端仍未完成。软件
模型/构建不当作两板0x25/26或业务AUTO。旧失败与整体goal ACTIVE保持。

## 2026-11-13 原生旧调度组位置：从真实callback连续推进

先核对HEAD b5999079和无关工作区，确认六轮PCM及全部构建终止，才继续实现。
此前native token已完成，不重复该工作。本节补实际更新后端的一项必要输入，
不是另一个补零观察器：ws63_native_iob_schedule_position提供构造实例拥有的真实
旧组位置，供后续choose/resolve/安装屏障消费，无日志、计时、PCM队列或成功开关。
原set_param空实现、arm/readback/retired及service绑定缺口仍未被此接口替代。

### 本机直接证据

原库与ROM SHA仍为上文固定版本。新增audit_iob_abi --schedule-position-only，
还要求实际ELF导出的es_init_elt_by_param=0x139cfc、es_set_cbk_param=0x139eee。
abi-iob-schedule-source-20261113-r1/result.json保存实际argv、原始对象/函数、SHA
及九项指令witness，底层对象SHA仍4413bd86...9fef6a。关键链：

| 位置 | 直接行为 | 用途/边界 |
|---|---|---|
| create_es_task+0x68/+0x6a | 原生写env49=1 | 此接入仅支持step1；不是组内NSE或SDU数 |
| 实际ELF task_start→insert_task→ROM initializer | 真正创建该调度节点 | 不从函数名或单独寄存器快照猜来源 |
| ROM0x139d78/0x139d8c | a3=0，写node24 | 构造实例的callback counter从0开始 |
| ROM0x139efa/0x139efc | node24→event_info+8 | 此字段独立于细时间；node26→event_info+10 |
| START+0x10/+0x2c；CANCEL+0x36/+0x3c | 保存实际callback event到env150 | START与取消都属于调度序列，取消不能漏算 |
| 原native及既有counter_finish | env164低16及env232进位独立维护 | 39bit身份另外命名，不拿它替代旧组ordinal |

手工初查曾误找evt_task_comm.c.obj中的task_start，实际在ELF另一对象；部分产物及
事后错误说明保留在abi-iob-schedule-20261113-r1（不是原stdout文件）。正式工具
改为提取实际链接函数，
不是假造该对象含此函数。证据中parameters+84经init写env72，是fine字段，不能
当作初始event。ROM initializer另有按type选30/27bit掩码的分支：本接口不换算
时钟，不能据此批准把标准instant直接写入scheduler。原子更新仍须单独核查域。

### 实现与所有权

每个既有binding增加有界cursor，无堆/新任务。构造实例从0开始，在原START与
CANCEL前检查实际event是否等于下一组低16bit，原处理及既有counter复核结束后
才递增uint64 next_group。时间戳跳变/回绕不参与ordinal计算；缺失、重复、step
变化或原native失败会使cursor不可用于更新，不猜漏掉的组，也不改原媒体返回值。
发生原同步/安全故障时仍走原故障路径。本模块不报告空口结果或应用交付。

任务读取要求构造Host、parent generation、handle及唯一map installation完全
匹配；初次回调前/处理中BUSY，停止、父/子失效或退休STATE，旧实例STALE。失败
不写输出。返回next_group是下一个尚未处理的旧组，不是最后组接收时刻；另返回
独立tx_counter/crypto_epoch，仅为既有本机身份值，不证明更新后的nonce连续。
START/CANCEL返回后的旧回调写入还增加installation复核，不能只靠同父generation
在同handle复用后推进新cursor。已有整段map屏障、原资源退休和同步逻辑保持。

这仍是初始schedule接口：没有修订current/revision，没有把同一数值跨新旧时间轴
复用。后续后端必须绑定已接受wire，验证同步/时间/父图/租约/安全，并在真实生效
后记录新revision基准；本接口返回OK不能替代这些条件。未注册生产更新ops，getter
在当前PCM最终ELF被GC；START/CANCEL中的cursor推进确实链接。没有虚构运行期更新。

### 实际验证与开销

- host-iob-schedule-position-20261113-r2：415/415；pool-r2：416/416，ASan+UBSan。
  真实config源码模型覆盖两角色、START接续65536次CANCEL、16bit回绕、独立39bit
  carry、乱跳/回绕时间戳、前向缺口后永久拒绝推断、错误任务/IRQ、stop/失效、
  旧generation/installation及同handle重建。未计为真实无线运行或65536次启停。
- r1重复counter反例先被既有同步watch拒绝，8项失败、legacy通过；源码/日志保留。
  r2改为watch允许的前向缺口，验证cursor额外拒绝且原native取消确实执行；没有
  放宽生产同步检查。17项工具测试通过，包括旧更新/TX证据及新链路变异反例。
- 两SDK build-iob-schedule-position-node{1,2}-20261113-r1成功，319项组件输入与两
  模型逐字节相同。签名SHA：node1
  18dba5ad84507a4728546c44d11845d01cafd480d2b397b73c90ac56c64e69cc；node2
  5ecc1d180f08b2a92b4a71a9a6ae1426e390da6a41041c24562558691d1a49dd。
- 对比同源前默认320B配置，组件SRAM输入105362→105394B，可写105334→105366B，
  各+32B；非SRAM输入+338B另列。selected OPEN仍2816B，START208/CANCEL48B入口帧
  不变，group_begin/group_finish为0B入口叶函数；不是全栈/整机/堆/EM/WCET上界。
  getter未在最终ELF保留，不能把它的运行开销说成已实测。
- SDK辅助编排r1把driver_command对象当数组，在启动SDK前失败；r2使用argv后两份
  成功。静态工具首轮output缺artifacts前缀而在解析时拒绝；正确路径重跑通过。
  原失败日志均保留，不算SDK失败镜像或设备操作。

本阶段没有烧录/复位、新硬件更新或PCM结果。最近实板仍为5981的六轮有限对照；
原ea9/PCM FAIL、TX UNCONFIRMED、历史补零及完整M0～M5继续保持。复现：

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440 --temporary-build
python3 tools/ws63_audio/audit_iob_abi.py NEW_ABI --schedule-position-only \
  --rom SAVED_ROM --layout-elf ACTUAL_ELF
PYTHONPATH=tools/ws63_audio python3 -m unittest test_update_abi test_tx_acceptance_evidence
```

SDK实际argv见iob-schedule-position-build-commands-r2.json，换新目录串行重现；上述
工具均不访问设备。源码/模型/失败/SDK/ABI/静态审计与命令封存在
iob-schedule-position-software-evidence-20261113-r1/index.json及verification.json。
下一步直接消费此位置完成choose/resolve、精确token控制及真正的有效事件arm/
readback/旧资源退休，再接service/planner；不拿新增getter替代0x25/26硬件切换。

## 2026-11-13 原生choose/resolve接续：有限窗口与实时位置复核

接续fa0c63eb。工作区只存在原有无关改动，确认构建/实验全终止后继续。新增
platform/ws63_native_iob_update.[ch]，实际调用上节的原生位置接口，签名可用于
audio_iob_update_ops.choose/resolve。没有另造调度ordinal、时隙计算器、成功arm
或默认生产update ops；本节仍不是0x25/26生效/回读或AUTO硬件通过。

### 选择与身份契约

- bind借用真实LINK_READY channel，固定parent generation、OPEN epoch、原生
  installation、crypto epoch、Host任务及规范56B原ESTABLISH。停止、退休、旧身份、
  channel重新构造/改wire或不一致的原生位置均拒绝；未有首回调时BUSY，不发布
  半个绑定。当前明确仅revision1初始schedule，不能假装已支持连续新revision。
- G选择来自真实next_group的明确lead；T只在minimum..last的扩展ordinal中枚举，
  每次由old.instant+ordinal*old.group_interval求30bit值并核对收到的last-old instant。
  不从wrapped distance除以周期猜序号。uint64乘加溢出先拒绝，窗口最多64组。
- minimum/lead/last是调用者显式提供的工程策略，满足1<=minimum<=lead<=last；
  整窗口加一旧周期限制在既有1s算术范围。这不是标准容差、Host响应保证或已测
  时延上界。测试中的1/8/32等值不是运行默认值，不修改旧无线常数或业务planner。
- G的候选offset取一旧周期；T保留实际指示的offset，不改成自己的值。当前T另有
  整窗口加peer offset的1s保守边界。候选必须继续走既有update_prepare、标签接受、
  PHY/父窗口/地图/安全/资源/新鲜时钟完整预检；此策略不宣称支持全部标准合法组合。
- 发布结果前再次读取真实位置，禁止counter/ordinal回退，或最后旧组已经不满足
  minimum前瞻时返回BUSY。输出仅在所有检查通过后写入，禁止覆盖channel、selector、
  输入或相互重叠。固定元数据/有界循环，无堆、ISR应用逻辑、打印、credit或PCM池变化。

这里的“发布”只是返回离线候选，不是LLCP发布或Controller arm。最终真实send/arm
仍须在自己的IRQ/所有权边界重查绝对期限、父图和资源；两次读取不能封闭其后竞态。
实际标签是否在本ISO接受仍归原labels/update owner，selector不越权宣布接受。

### 初始化时钟分支补证：不能混淆ES类型与EE类型

正式audit_iob_abi --schedule-position-only新增实际ELF matches、ee getter及veneer
和es getter提取，保留原九项counter链检查，另有七项初始时钟witness。结果在
abi-iob-native-select-source-20261113-r1/result.json；原库、ROM哈希不变，实际输入
ELF是上节已验证fa0候选，原始函数、命令、源码版本及SHA均保留。

直接证据：owned matches要求env6=131（0x83）；create把env6放入scheduler参数28。
ROM0x139d44经实际0x14cb68 veneer调用es_get_ee_type；该函数只右移6，因此0x83
对应EE type2。0x139d6e比较的是这个返回值，进入0x139d72/74的30bit掩码分支，
create的两个duration同时乘125us。反汇编推导：es_get_es_type(0x83)返回0，和
EE type2不是同一个字段。上节“存在27/30bit分支”保留，但不能用ES值0误选27bit。

此结论仅覆盖本owned0x83初始化路径。evt_sched_update_acl_param_with_instant还
有future pending、即时和late处理等分支，不能由此批准所有路径或把标准instant
直接写入任意Host/HCI字段。实际生效、旧PDU引用、同步跟踪竞争及读回仍未解决。

### 验证、镜像与未覆盖边界

- host-iob-native-select-20261113-r2：416/416；pool-r2：417/417，ASan+UBSan。
  新独立模型覆盖G/T角色、窗口所有端点、16bit及多圈30bit扩展位置、整型溢出、
  错代次/安装/任务/IRQ、STOP、计算期间位置前进/回退、原wire变更、重入与输出
  别名。已有真实config模型额外直接从真实START/CANCEL cursor走选择器、再进入
  update_prepare，含65536次取消后的选择。外层channel生命周期仍是明确model。
- r1共416项中仅新独立模型失败：错误反例修改了不编码进ESTABLISH的tag，canonical
  wire没变，选择器正确返回OK。改测实际编码的first_sdu后通过，原r1与定向诊断
  失败日志保留；没有为错误反例改变codec或放宽选择器。18项工具测试通过，含
  原更新/TX检测及新EE/ES、125/625、30/27bit误用反例。
- 两SDK build-iob-native-select-node{1,2}-20261113-r1成功，322项组件输入与最终
  两模型逐字节一致。raw、signed、app.fwpkg分别与fa0候选逐字节相同：signed
  node1 18dba5ad84507a4728546c44d11845d01cafd480d2b397b73c90ac56c64e69cc；
  node2 5ecc1d180f08b2a92b4a71a9a6ae1426e390da6a41041c24562558691d1a49dd。
  新selector尚无生产update调用，全部被GC，无新增运行instance/已分配SRAM；
  不能把编译或相同镜像当新功能的硬件通过。fa0本身也尚未上板，本阶段没有刷机。
- 两端组件SRAM105394/RW105366B与前版相同，代码/非SRAM输入也相同，OPEN2816B。
  node1实际.su：bind192、choose96、resolve128、live96、final_position80、wire32B；
  node2增量无新.su，标缺失不填0。这些未链接函数的入口记录不是嵌套峰值、IRQ/
  ROM或时延上界。编译输出、静态报告及GC状态均保留。

复现仍用上节test_host和audit命令；最终SDK实际argv见
iob-native-select-build-commands-r1.json，更换新输出名串行重建。完整源码、旧失败、
模型、ABI、SDK、哈希和独立核对在iob-native-select-software-evidence-20261113-r1/
index.json，verification.json只证明列举文件完整性，不是原生更新验收。无新硬件，
仍保留原ea9、PCM、TX UNCONFIRMED及未逐帧结案项。

下一直接实现正常send/token绑定、future有效点arm、实际配置/身份回读及旧资源
fence，并接回唯一service owner/planner。还要处理T同步跟踪与参数更新共用原生
scheduler pending资源的互斥；不得调用init_sed清计数或空set_param当成功。新旧
PCM时间轴、双向真实切换与回退、安全、恢复、SLE和完整M0～M5继续未完成。

## 2026-11-13 正常控制发送桥接：软件阶段

接续baf0b87a1；确认四SDK串行构建全部终止后核对，无运行中的硬件实验。本次
增加platform/ws63_native_iob_update_control.c，复用唯一native LLCP consumer，
尚未注册生产update owner，也没有实现Controller arm/readback/旧引用fence。
首事件图修复与20轮矩阵已完成，见initial-parent-map-contract.md；没有重做它们
或把缺首live证据的ea9原FAIL改判。PCM/cache/r1/2ms/credit/时隙均保持原值。

### 传输与所有权

- send/quiet是audio_iob_update_ops的真实控制传输实现，不是返回成功的占位符。
  owner本地sequence与LLCP publication procedure独立保存。后者在同一个IRQ边界
  按binding现有scope/procedure分配下一值，不能把owner的sequence1重复用作OPEN
  已消耗的procedure1。只有实际FSM发布成功才消耗serial/floor并持有原token。
- 完整56B规范wire与channel/任务/parent/OPEN epoch/installation/crypto身份预检在
  Host执行；native分配前后仍检查真实child位置、状态、停止/退休与绝对期限。
  最终锁内guard只做有界标量及既有native position检查，不在锁内编码整份wire。
  分配后失败只释放尚未移交的FSM消息，不返回假成功或接管token。
- ACK只接受原始四字段token、opcode、owned/NATIVE_ACK及保存的owner sequence；
  不读取“当前sequence”给迟到ACK重新盖章。RX保留procedure0，必须来自实际
  LLCP callback快照。STOP后仍可排空原ACK，quiet必须离开callback后执行。
- opcode-only REJECT/UNKNOWN不是精确拒绝身份。旧候选token拒绝为STALE；当前
  模糊响应安全cancel并要求parent清理，不增加declined或假报回滚完成。FAULT
  同样要求真实回调的generation-only快照，外部伪造调用不能修改owner。
- quiet仅释放自身exact lease，再核对无外来lease、OPEN map hold、原生TX或入站
  队列。父dead但native LM仍在时保持BUSY；binding已close也须同代次真实quiescent。
  不强制清本地held、不释放仍被引用资源。实际调用者仍须遵守needs_parent_close。

### 已验证与未覆盖

最终host-iob-update-control-20261113-r2为417/417，pool-r2为418/418，ASan+UBSan。
新增目标运行实际LLCP、wire、selector与core owner，覆盖G/T真实消息分配/发布/
ACK快照、OPEN后procedure10→11与owner sequence1、前/后guard失败、分配期间
STOP/跨deadline、未消费ACK、IND先于REQ ACK、错token、模糊拒绝、父销毁/LM残留。
模型的外层channel/cursor/native arm仍明确建模；arm返回UNSUPPORTED，applied0，
不以模型占位符制造实际更新成功。r1模型通过也保留；r2仅缩短锁内guard并强化
FAULT来源检查。112项Python工具测试通过，不当作无线验收。

四SDK build-iob-update-control-{iso,pcm320}-node{1,2}-20261113-r1成功，324组件
输入与最终两模型及工作区逐字节一致，manifest完整性核验通过。签名SHA：

| profile | node1 | node2 |
|---|---|---|
| 空ISO | 0cee523bd91d01cfabcd9465c17f6326d1bb02361fc67bf6bdeed3d05963fe6a | b6e0b1f6567988e327c4291ba0a52bb312ca02e38bae86e1609c1b9e84e55d22 |
| PCM320 | b782967c80936b09582f6bcba15317b697226f8792ae076968c7a13dc50b9402 | aa343bd90fb3bd760fc47f5b540e2bf481372b6ab9703c431654de86b0ce299e |

新桥接及update API在默认ELF仍GC，无运行instance；共享submit/delivery实际改变
镜像，不能复用旧硬件结果。PCM组件SRAM105394/RW105366B不变，非SRAM输入分别
174279/174411B（较baf各+54）；空ISO89894/89882B包含已接续的cursor，不与旧
2fa直接混算。四份selected OPEN2816B；submit80、owned-send128、delivery32。
node1实际.su另含新send_update80、control_idle16B；node2增量无新记录，标缺失。
这些是入口/选定路径和组件静态输入，不是ROM、IRQ、任务栈、EM、堆峰值或WCET界。

复现复用test_host.py NEW --sanitize --temporary-build（另加--pool-1440），
SDK实际argv在iob-update-control-build-commands-r1.json；更换新输出目录串行执行。
stack_audit/verify_evidence不操作设备。软件审查iob-update-control-software-review-r1.json，
全源码/命令/模型/SDK/静态证据封存在iob-update-control-software-evidence-20261113-r1。
当前尚无本候选硬件通过；先本地提交，再空ISO两角色，严格首8/live/资源门槛后
才320B/10ms PCM。实际0x25/26生效、跟踪互斥、新旧轴、安全、恢复与AUTO仍未完成。

## 5bbe2251默认固件实板回归：先空ISO，再320B PCM

软件先提交，再使用上节四SDK，严格顺序执行；每轮前均确认上一进程终止，没有
中断实验。iob-update-control-release-binding-r1.json逐一核对324个组件文件与
5bbe22514e370918ef731713c33f32dd1602372e已提交内容相同。原build manifest仍记录
baf dirty基线，不改写它或把旧镜像重命名为新源码。两块板只写应用并nRESET，
原始ROM/Flash备份未动。新控制桥接未注册，因此下列不是实际UPDATE硬件测试。

| 顺序 | 实际G/T | 模式 | 两端IOB事件 | 正式回调 | 数字消费 | 回调后STOP取消 | 补零 |
|---|---|---|---|---|---|---|---|
| 1 | 301/305 | 空ISO | 107/107 | 不适用 | 不适用 | 不适用 | 不适用 |
| 2 | 305/301 | 空ISO | 106/106 | 不适用 | 不适用 | 不适用 | 不适用 |
| 3 | 301/305 | 320B/10ms PCM | 332/332 | 300/300 | 294/297 | 6/3 | 0/0 |
| 4 | 305/301 | 320B/10ms PCM | 331/331 | 300/300 | 294/297 | 6/3 | 0/0 |

空ISO两轮原control PASS，累计426事件回调；两PCM原总FAIL保留。四轮独立map
观察均完整：plan与首8身份/live图一致、完整reservation无已知transition重叠、
实际LM/SED读回通过、map fault/overflow0；每端空ISO有1次、PCM有3次正常切图。
时间仍来自既有条件投影，不是已校准的物理误差界或RF同时性证明。
G305空ISO实际走forced_forwarded1的同图刷新与T已接受事务，未禁用自动分类。
没有据此追认ea9原FAIL：其首事件live证据缺失，原始机制仍不能唯一反推。

两PCM合计1200有效正式回调、1182消费、18回调后STOP取消；另10帧在服务停止
边界丢弃，分开计数。1210提交/原生安全退休/credit对账，最终TXPD/buffer/RX池
回零；内容、重复、ISR回调、补零、native RX错误0。消费仍unverified，校准E2E
未证明；没有把资源退休当空口成功。源各端实际首末跨度2989832、3039921、
2989917、3039543us，源生成数300/305、300/305。45s只是各轮完整观察窗口，不
能当作持续PCM时长。Host实测峰均3368/8192，不是其他安全/异常/IRQ路径上界。

旧pcm_tx_success、ordering、deferred_trace、rx_ownership、source_policy总门槛
结果保留，正常只读pcm_review按已有post-parent2/actual-time1分别审查，不更改
固件时刻、门槛或原结果。TX1210均UNCONFIRMED，不命名为空口失败/成功。默认
zero观测本次未开启，没有伪造逐帧zero记录；原六补零与旧native错误仍未结案。
有限零错误回归不构成99.9%、1h/24h、恢复、安全、SLE或完整M0～M5通过。

复现命令/实际烧录SHA/串号/reset元数据在四份
iob-update-control-{iso,pcm320}-hardware-g{301,305}-20261113-r1.json及其campaign。
复用serial_flash.py SERIAL BUILD OUT --entry ws63-audio --baud460800，随后
control_campaign.py NEW --node1-build G_BUILD --node2-build T_BUILD --client-serial G
--seconds45 --full-window；实际argv以receipt中的分离参数为准。两空ISO及严格
首8/live/资源门槛通过后才可执行PCM，不能调换顺序或以PCM有效RX补证首事件。
烧录/复位会修改设备，沿用已有两板授权；其余审查命令不操作设备。

完整原始日志/固件由软件索引及iob-update-control-hardware-evidence-20261113-r1/
index.json关联；独立全量只读重放iob-update-control-hardware-review-r1.json，
保存原control/UART SHA，四轮均重新生成map证据及重放原analyze，PCM维度审查与
保存JSON逐字一致。没有挑选失败轮次或新建宽松总PASS。下一直接做真正native
future arm/readback/旧引用fence与T跟踪仲裁，再接唯一service/planner；当前
0x25/26切换/AUTO和完整M0～M5继续ACTIVE，缓存/r1/2ms/credit/时隙全部未变。

## 2026-11-13 原生future发布边界（接续e7e622fb，软件验证）

### 已确认的本机ABI及不能混淆的状态

新增platform/ws63_native_scheduler.[ch]；读取与原生update相同的主task list和
predicate，不伪造callback ordinal，也不调用空set_param/init_sed。此模块只完成
原生future参数的原子发布和pending读回，尚未注册生产update owner，不能单独
开启标准更新或AUTO。T漂移跟踪仍保留原实现；其共享资源互斥尚待接入。

ABI使用原libbgtp SHA017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f，
ROM SHA22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db。
正式audit_iob_abi.py --schedule-future-only已对本阶段两个实际ELF各核验9项witness，
输入SHA/命令/符号/函数边界与原始反汇编在abi-iob-scheduler-future-node{1,2}-20261113-r1。
更早探索及首份5bbe ELF审计也保留，不能将它们当新运行结果。

| 本机直接证据 | 实际含义及实施选择 |
|---|---|
| evt_sched_insert_task将输入env写入node+4；ROM139c36..139c44比较该env的word0 | 除task ID外还比较实际env指针、主节点和configuration身份；本模块仍不代替上层generation/installation租约 |
| update在g_es_env+0x20用原predicate定位node；node+8是configuration | 复用同一list_locate及原ROM谓词，无自建并行任务表或猜测寄存器pending |
| 四个输入word：task ID、period、coarse、fine低16/event高16 | 显式打包，不把SDU/RX序号或fine字段替代原生event counter |
| future分支写cfg+70、+56、+60、+64、+68 | 只接受严格未来事件，排除原函数的即时、迟到和reschedule分支；拒绝覆盖原pending |
| es_calc_next_sn_and_timestamp先推进primary node24，再按cfg56选择future tuple；清70、改node12/26及cfg4 | pending清零表示scheduler已准备未来节点，**不是实际媒体事件执行、完整配置应用或资源退休** |
| es_task_insert先复制/插入待执行节点，再推进primary；evt_prog_program_eeq随后构造callback | primary游标与实际START/CANCEL进度不同，仍须保留前述连续callback cursor及后续执行证明 |
| ROM139ed6..139eec把node24写入cfg54；program_eeq在callback前调用它 | view.processed_event仅是原生raw54观察，亦不能当作已发生空口事件或对端接收 |
| evt_sched_is_update_flag读取特定连接env83/103或task类型 | 名称不能证明它读cfg70；本实现不使用它来判scheduler空闲 |

raw54及完整producer/consumer背景保留在abi-iob-scheduler-pending-20261113-r1，
manifest记录原ROM/ELF和实际提取命令。它是静态直接证据/反汇编推导，非硬件验收。
owned0x83的ES0/EE2、125us/30bit初始映射沿用上一节已核验链；不外推到其他类型。
cfg8/cfg12来自原生创建时乘125后的reservation字段，单列原始微秒值；cfg4/target
仍是coarse ticks。没有套用Hi3322的Host单位或推导物理误差界。

### 调用契约与真实所有权

- read只复制固定字段；要求env0x83、node.env完全相同、周期模式ES0/EE2、单步
  0或1及合法coarse/fine。错误不发布输出，不向公开音频API暴露指针。
- future要求保存的主节点/config/env/cursor/period/duration/pending快照仍一致，
  原pending为空。future event正向距离1..32767，coarse正向不超过既有8000ticks；
  period亦受该1s算术范围限制。这是保守实现范围，不是标准容差/支持能力声明。
- 在同一IRQ排他边界调用强制内部guard，随后再次读快照、再读实际TCXO核对
  单调及绝对deadline（剩余最多2s），再调真实原生函数。guard必须继续负责
  parent/peer/代次/安全/资源租约、真实无线时刻与完整map窗口；这个低层函数
  不自行获得这些资格。没有应用回调、等待、堆分配、native pending私自写入。
- 调用方初始化retained0；发布前失败保持输出原值。原生调用开始即retained1，
  非零原生返回或任何回读不符也不改回0。调用方须安全取消/退休，不可直接
  释放或重试。回读schema/身份异常统一为DATA，避免误读成未发布的“不支持”。
- OK只证明future tuple被原生接纳并实际读回。四个word由原生复制，request/view
  仅在调用期间借用；retained指向scheduler状态/相关资源的可能引用，不表示
  原生持有栈上request指针。不能以pending清零、TCXO经过或一次有效RX宣布applied。
- API仅Host发布；读可在具备真实env所有权的IRQ或任务执行。原生list遍历、间接
  guard和ROM调用的完整WCET/栈上界尚未证明，不能因局部固定复制便声明全局有界。

### 软件验证、失败保留与默认镜像

host-iob-scheduler-future-20261113-r1为418/418，pool-r1为419/419，ASan+UBSan。
新模型执行真实helper；native list/32bit指针/clock/future分支显式建模。覆盖pending
覆盖拒绝、same-ID换env、node/config更换、guard期间推进/销毁/跨deadline、16bit与
30bit回绕、立即/迟到/半范围/算术超界、IRQ发布、输出别名、原生错误与发布后读回
损坏。模拟primary提前消费后pending0而raw54仍旧，未产生actual-applied成功接口。
模型不是原生Controller运行或标准0x25/26事务通过。44项工具测试通过，含混合/
缺参/错ROM不创建输出、错误位号/参数/分支及假数据指令反例。

早期定向r1误用ccache包装clang，配置因sandbox缓存目录不可写失败；随后“No tests
found”绝不算通过。r2实际模型在发布后配置指针/schema异常的分类断言失败，当时
retained已为1；实现统一post-publication DATA后r3通过。原日志全部保留。旧predicate
源码仅按保留的一行修改显式反向重建，位于iob-scheduler-focused-r2-reconstruction，并标明它
不是不可变历史快照/原二进制；可由最终源码和reverse_edit复现原断言，不能伪称
曾保存原ELF。没有烧录这些失败版本。

两SDK build-iob-scheduler-future-node{1,2}-20261113-r1成功，327组件输入与两模型及
当前源码完全一致。raw/sign/app分别与5bbe候选逐字节相同，新helper被GC，未新增
运行instance或分配静态SRAM。签名仍node1 b782967c80936b09582f6bcba15317b697226f8792ae076968c7a13dc50b9402、
node2 aa343bd90fb3bd760fc47f5b540e2bf481372b6ab9703c431654de86b0ce299e。
组件SRAM105394/RW105366B，非SRAM174279/174411B，selected OPEN2816B不变。node1
实际.su：future176、read80、read_locked160B；node2增量无新记录，标缺失不填0。
这是未链接函数入口/组件静态输入，非嵌套峰值、EM、堆、IRQ或运行时延保证。

本阶段没有新硬件或烧录；仅复用相同默认镜像的四轮兼容性证据，不归给新future
函数硬件成功。原ea9/PCM总FAIL、TX UNCONFIRMED、旧六补零和全部M0～M5边界不变。
模型/SDK/原失败/ABI/静态报告及命令在iob-scheduler-future-software-evidence-20261113-r1，
独立review为iob-scheduler-future-software-review-r1.json。复现：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --temporary-build --pool-1440
python3 tools/ws63_audio/audit_iob_abi.py NEW_ABI --schedule-future-only --rom SAVED_ROM --layout-elf ACTUAL_ELF
PYTHONPATH=tools/ws63_audio python3 -m unittest test_update_abi test_iob_clock_audit test_initial_map_abi test_open_map_abi test_tx_acceptance_evidence
```

SDK实际argv见iob-scheduler-future-build-commands-r1.json，更换新输出名串行重建。
以上工具均不操作设备。下一必须把此primitive与T获取/漂移跟踪的同一scheduler
slot租约绑定，接真正有效事件的完整配置/PHY安装与读回、新旧counter/nonce/
RX/TX引用fence和时间轴，再接唯一service/planner。不能拿这个低层OK填补完整
audio_iob_update_ops.arm/readback/retired，更不能用一次no-op调度实验宣称协议完成。

## 接续：调度租约、获取/跟踪互斥及真实退休

详 [scheduler-update-lease.md](scheduler-update-lease.md)。该阶段保留同一 map/父/安全
复核，最终419/420模型、135工具和6SDK通过；private future租约尚无真机正例，
默认未注册，活跃旧引用fence和完整有效配置安装仍是后续工作。

0ea9d426默认回归现已完成：空ISO/基础SSAP两角色原PASS，PCM两角色原FAIL保留；
1201正式回调/1182消费/19回调后STOP取消，另10服务STOP丢弃，1211TX安全退休、
UNCONFIRMED不变。首8live/整区间/资源检查通过，无新的future-lease实板正例。
索引预检纠正、原始证据/命令及完整未测边界见scheduler-update-lease.md末节。

## 接续：真实EEQ引用前缀

见[native-event-retirement.md](native-event-retirement.md)：START/CANCEL游标之外
新增实际END/LATE/SKET引用结算，允许新的EEQ引用继续，旧prefix未完整不得认证。
租约发布要求历史完整；这仍不代替TX/RX/重组/应用fence、实际安装或AUTO。
最终421/422模型、172工具和7SDK/330组件同源通过；当前尚无新固件硬件证据。

e082c8d5默认两角色空ISO/PCM加普通SSAP共6轮已完成：1748真实normal END
引用完整结算，1199正式PCM回调/1181消费、1209TX安全退休，原PCM FAIL及
UNCONFIRMED保留。没有新的future/query/配置生效/AUTO硬件结论。完整证据、
实际源时长/栈观测和未测边界见native-event-retirement.md末节。
