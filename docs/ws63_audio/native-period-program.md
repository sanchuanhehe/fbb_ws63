# 原生周期更新：私有生效边界，尚未注册正常更新事务

2026-11-14后续软件：连续参数起点/全局ordinal及成功owner→selector交接已修正，
详[iob-update-origin.md](iob-update-origin.md)。默认部署镜像及ALLOC布局同本页e5
六轮入口，未重复烧录，不扩展本页硬件证明范围。实际完整更新后端仍未注册。

2026-11-14，基于01f0fd3d/f2b98f0a之后的同源软件小里程碑。当前goal ACTIVE，
范围仍为execution-plan.txt的单对单无压缩PCM终端与高带宽低时延目标。不是增加
产品限制，也不是0x25/0x26、AUTO或M0～M5完成声明。

## 核对与实现选择

开始及封存前均检查HEAD、status和进程；此前两角色peer-prepare实验已终态。
仅修改本阶段文件，不覆盖原.gitignore、.agents/、openspec/及tools/iso_probe文件。
已完成D2b2c的788正式接收/消费、36尾帧、814安全退休及6补零/8原生错、原总FAIL
继续按旧f2b98f0a记录，不自动继承给新固件。范围契约和延期登记继续有效。

直接ABI证据仍来自本机libbgtp.a：SHA256
017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f；ROM为
22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db。
原对象artifacts/ws63-audio/abi-native-tx-r1/evt_task_gle_iob.c.obj.asm：

- init_sed section+0x24调用memset_s清196B，+0xbe配置crypto、+0xc8调用update_sed、
  +0xf0调用init_link；init_link会清SED64/66/70/72等状态。不能把整套构造流程作为
  活动加密链接的更新器，避免重置协议/安全进度。
- start_cbk +0x44调用event_start_config_sed，+0x58推进env164，随后判清退及装TX；
  event_start_config_sed将env164写SED76，env346写SED62低13位。单条字段store
  不证明完整nonce或对端RX身份；继续复用原有39bit counter/EEQ审计，不重置它们。
- 本机group env+100及原生request period为125us粗时钟单位。duration元数据以us
  读回，原env+104/+108则为粗tick。不能套用Hi3322/3372 Host/HCI字段单位。
- 原future producer写pending tuple；原消费者可能提前清pending并更新元数据。
  pending=0或raw54推进都不能单独证明目标START已执行。

本轮复跑正式audit_iob_abi.py --schedule-future-only及--update-only，保存对象、
重定位、ROM反汇编、命令和SHA，见下方证据目录。Hi3322/3372仍作调度/生命周期
参考，不复制其内部偏移或据其静态路径宣称WS63生效。

## 私有API与结果分层

platform/ws63_native_iob_config.[ch]新增period_arm/read和两个有所有者的固定作业槽。
仅处理相同PHY、双向几何/配额、PID、CRC、cipher下的group period变化；不改SDU
格式、r1、2ms准入、缓存、credit或线上56B字段。没有生产调用者、硬件构建开关或
constant-OK guard。完整owner注册及其它字段更新仍未实现，不能对外声明新能力。

1. 持有真实scheduler lease/view，绑定generation、installation、sequence、handle、
   原node/config指针及扩展last_old_group。前后检查身份/时限及借用guard；发布错误
   也可能retained=1，必须保留所有权，不重试写入、不清零伪装回滚。
2. pending消费者提前工作时CPU env仍保持旧period。仅扩展目标last_old+1的真实
   START、精确local tick/fine/event、旧EEQ前缀退休后才允许CPU写新period。旧事件
   回绕按扩展ordinal处理，不拿16bit相等作为唯一身份。
3. 内部guard在发布及目标START前复核真实事务、父map/安全/时间、TX/RX/重组/
   public媒体fence。它运行在IRQ排除区，只能有界读写；禁止应用回调、等待/分配。
   user借用至租约释放或真实退休。此组合guard尚未接入，不能用恒OK回调烧录实验。
4. guard返回后再复核环境仍拥有且未STOP/销毁、packet counter未变、crypto/EEQ、
   actual scheduler node/config/pending/period/duration；元数据读取后重新取TCXO，
   过期或回退即失败。只写env+100、拥有config及接收相位周期，不调用SED/link初始化。
5. configured表示CPU侧写过；verified须原native START返回0，并通过实际元数据/
   env/counter后读回及原map/EEQ检查。保留原返回错误，不把资源变化当成功。
   verified仍不是空口、对端身份、正式PCM交付或播放证明。
6. scheduler lease可在verified、旧EEQ前缀退休、新period/crypto仍一致时释放；新事件
   可仍在运行。这只释放该scheduler控制租约，不释放媒体/TX/RX/public对象。错误或
   歧义仍按原真实END、destroy、event/LM不存在后退休，不以pending=0/墙钟替代。

默认未armed路径只多一次标量分支，不进入大临时对象/元数据链表读取，不增加打印、
任务或PCM队列。fault快照同时修复env已被guard销毁后的空指针，step=0只作故障信息，
不表示有效native状态。原接口别名、单Host所有者和重入保护保留。

## 可复现软件验证

复用tools/ws63_audio/README.txt的本机CMake/编译器和SDK依赖，无设备访问：

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
python3 tools/ws63_audio/build_audio.py NEW --control-node 1 --service-db --service-properties --service-config --service-channel
python3 tools/ws63_audio/stack_audit.py BUILD artifacts/ws63-audio/NEW-STACK
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/native-period-software-20261114-r1/index.json
```

确切八组构建参数见native-period-builds-20261114-r1/receipt.json：空ISO、普通320B
10ms、所选peer320B10ms、非媒体SSAP各node1/2。运行后一个NEW应换成新的目录名，
不覆盖既有证据。driver.py仅在artifacts保存本轮封存编排；正式测试/审计复用Git工具。

- r6默认513/513、大池514/514，ASan+UBSan；26个新增原生模型含连续160↔320、
  16bit事件回绕时保持39bit进度、30bit时钟回绕、提前pending消费、目标不符、旧引用、两阶段
  guard、读取跨期/回退、身份/nonce/STOP/父丢失、原START错误、取消和销毁。
  destroy负例故意保留未获真实END的墓碑，不宣称该负例已安全收完。
- 工具883项通过。新link审计使用定义函数地址和真实jal/tail指令验证7条调用边；
  数据或其它函数的同名文本不能通过。它明确protocol_owner_registered=false、
  hardware_acceptance=false，只证明hooks真实链接。
- 八SDK、350组件输入完全一致，完整build manifest校验通过；7699文件SHA索引。
  六媒体入口检查真实hook，非媒体不误报selected。SSAP raw/sign也已变化，不能借
  旧镜像结果当作本轮硬件兼容通过。
- r1模型502项中guard销毁后的故障快照触发UBSan，原结果/源码/日志保留；r2～r5
  中间成功版本不冒充r6。初版synthetic工具fixture缺有效callee地址的失败也保留，
  与固件错误分开；修正后2项及全量883通过。

证据根：artifacts/ws63-audio/native-period-software-20261114-r1/{review,index,verification}.json；
其中driver.py、tools快照及索引指向完整source/ELF/map/bin/反汇编/测试与失败记录。
八份signed/raw/app SHA全部在review.json，不用省略号哈希作为烧录核对。
ABI目录为abi-native-period-{future,fields}-20261114-r1。

## 栈与内存分账

四份native-period-stack-{iso,pcm320,selected,ssap}-20261114-r1/audit.json：组件SRAM
输入段分别90798、105886、112170、61956B，代码/只读非SRAM分别132233、191243、
202631、70281B。新period记录共224B（两个槽），未增加载荷池或credit。普通/所选
OPEN选定入口和分别2816/2832B，不是完整峰值；非媒体无OPEN，不把缺函数当0B。
实际链接入口：START208B、period_install144B、fields96B、identity32B、programmed32B。
arm/read未在实际生产调用路径注册，不能由被GC入口推断栈为0；guard是未知间接调用，
ROM/IRQ/context/native链表与完整WCET另审计。顺序或互斥分支不能机械累加。
共享Host8KiB及阶段<=7KiB余量门槛不变；没有本轮新硬件水位。厂商、padding、堆、
任务栈、Controller EM继续分账，不从组件数字推出整机RAM已验证。

## 下一步与不可冒领的边界

软件提交为e5c90795b5d8f1c8a1fdf946df02a3eabc42fab6，release-binding.json核对
350组件输入与Git blob逐字节一致，不改写旧构建manifest的dirty/base标记。
以下为原软件门禁计划；其默认兼容实板结果见下一节，新周期正向硬件仍未执行。

先提交本软件小里程碑，再在安全边界检查改变过的共享START/退休路径：两种G/T空ISO
严格首事件map/EEQ，随后两种G/T正式所选320B10ms/重START/STOP/最终退休；普通
SSAP独立回归。上述默认固件不arm新period作业，即使通过也只是兼容性证据。

接续完整正常更新后端：组合真实accepted labels/token/ACK/quiet，父time/map、安全
及媒体fence；实际0x25/26安装、规范56B与两方向身份读回、旧新SDU生成/播放绝对轴
和退役。再接业务自动初选/运行切换。不能把本周期私有primitive用作假成功封装。
原STOP异常/恢复、通用发现/配对历史、单向/应用角色、安全、补零归因、校准时延、
普通SLE完整矩阵、高目标和长测仍未完成；不因本轮软件通过降低任何原门槛。

## e5c90795默认入口硬件兼容：六轮已终态

2026-11-14，顺序为空ISO G301/T305、G305/T301，所选peer PCM两种G/T，最后基本
SSAP两种G/T。每轮均先完成真实STOP/RELEASE/断开和对应退休门禁，才进行下一次
应用分区烧录/nRESET；没有中断活动实验。没有启用period_arm，没有恒OK guard，
没有新周期正向设备结果。两板最后停在已正常结束的SSAP G305/T301，非活动PCM。

| 实际入口与范围 | 两种G/T结果 | 仍未证明 |
|---|---|---|
| 空ISO，原控制+严格首事件map+EEQ | 各1轮，原control PASS；首事件身份、首八live map、完整预留不跨切换点及实际退休通过 | 非新period执行，非重复10轮/角色或所有map竞态覆盖 |
| 所选peer320B/10ms、60ms缓存、明文；每端两次START | 各1轮，配置前实际重读/配置后AP读回、正式媒体、map/EEQ、同通道重START、正常STOP/最终退休专项通过；两轮原总FAIL保留 | 原17项/板失败逐项保留；不是质量、校准E2E、安全或连续45s验收 |
| 基本固定对端SSAP/普通SLE控制 | 各1轮，原control PASS及正常退出；无PCM | 非完整扫描/并发/安全恢复普通SLE矩阵或第三方 |

八段源的实际first→last为989605～1059618us，约0.990～1.060s；每轮45s只为观察
窗口。818生成/提交且无源拒绝，807原生RX入队，799正式应用交付/实际消费，即
255680B有效PCM；内容错误、重复、ISR应用回调、补零、原生错误描述符及public
准入拒绝/过期/取消均0。不能从本次短窗口零计数推导稳定最坏界或长测通过。

差额按层保留：19=11个TX到RX入队UNKNOWN缺口+8个服务层STOP取消。这是汇总
计数闭合，尚未逐帧一一对应，不能将11或19命名为空口丢包；0补零也不能证明
所有生成帧交付。已正式交付尾帧39/39按原绝对sink轴排空，未过期/取消；尾帧
消费减原due的本地最大9955us，不是源生成→消费E2E或物理误差上界。

818 TX均安全returned/collected，仍818 UNCONFIRMED，不据RX正确或描述符退休
改为空口成功。每端最终free/credit=2，queued/inflight/done、public TX/RX、native
RX、TXPD和buffer归零，SDK/SSAP/HCI/LLCP退休专项通过。没有借“配置清零”代替
真实退休。四板端64条Host阶段记录最高均3400/8192B、overflow0；不是全部IRQ/
ROM/context/安全/异常或新period guard分支的完整栈界。

证据为artifacts/ws63-audio/native-period-hardware-20261114-r1/：summary.json、
六轮receipt/UART/reset/flash元数据、原control-result和逐专项独立重放，281文件
SHA索引与verification.json通过。source/ELF/map/signed固件及八组完整SHA继续由
native-period-software-20261114-r1/review.json和release-binding.json绑定到e5c90795。
原FAIL不重写，分析副本明确full_acceptance=false。重现使用既有serial_flash.py与
control_campaign.py，确切全部参数在各receipt/driver.py；不需要新固件开关。

新增底层正向仍必须先接正常协议owner、完整fence/时间轴/实际读回与取消，才安排
设备测试；本轮不是绕过它们的许可。高目标、单向/应用角色、通用连接/配对历史、
真实AUTO、安全、异常恢复、逐帧归因、校准时延、普通SLE全矩阵和M5长测继续未完。
