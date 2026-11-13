# 0x25/0x26更新事务所有者：软件层，原生端尚未接入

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
