# 无线粗时钟与任务 TCXO 的配对采样

2026-11-04，源码基线 `0ac22580a`，ACTIVE WS63 PCM goal 的实际收集／交付时钟前置工作。
不是完整时钟同步、A/R执行、生产AUTO或30ms通过；原1440B/10ms/mono、14/13槽、60ms缓存保持。

## 已有边界与本次增量

`audio_radio_reference`是G无线时钟与本地无线时钟的关联；其`observed_us`只是ISR记录被观察的
TCXO时刻，用来判断参考新鲜度。它不是对应无线事件的任务时刻。不能将这个字段直接用作
播放目标或生成→消费时延。参考来源、125us/fine约定及既有失败继续见native-startup-time-abi.txt。

新增 `ws63_native_llcp_task_clock`，在所属Host任务中验证实时parent身份／代次和实际新鲜
ACB参考，在IRQ排除内按顺序读取TCXO→锁存无线coarse→读取TCXO，再通过保留的参考
逆投影到G。输出同时保存两次TCXO值、实际local tick、所用完整参考及映射结果。
单个sample复制后无底层指针／资源所有权；没有源SDU计数原点或权限票据。

- 复用 `parent_binding` 和 `reference_locked_at`；无绑定／错误任务／ISR／旧代次／已关闭／
  parent失效／参考过期均在MMIO前拒绝。失败不修改调用者输出。
- 提取原启动guard的锁存代码到 `ws63_native_clock.c`，两个实际调用者共用；保留同一
  bit31请求、最多256轮读取、BUSY／TIMEOUT、低30bit结果。启动前后的原验证和lead不删。
- TCXO=0、倒退或bracket宽度>1000us拒绝；1000us是本组件采样拒绝策略，不是实测时间上界。
  125us是已核实coarse单位；fine寄存器尚未用于此路径。
- 该API没有配置时钟、分配、等待任务、回调或日志，不将结果标记CALIBRATED。
  parent关联、radio↔TCXO速率及其误差仍须后续证据；两个样本不构成未来漂移保证。

生产 `audio_control.c` 复用已有两次Host观测和两条固定记录，不新增逐帧采样。
分别保存真实配对的结果，仍只在media实际静止后输出CLOCK_TASK／CLOCK_TASK_REFERENCE。
新增采样失败被单独记录，不改变媒体准入／安全／源期限；旧CLOCK_REFERENCE行不变。
当前未把这些诊断样本接入timed RX、收集窗口或普通PCM成功判据，非零A/R继续UNSUPPORTED。

## ROM依据及证据级别

| 直接证据／推导 | 工程选择 | 未验证边界 |
|---|---|---|
| D/I：固定ROM `136576..1365a6`，0x49001500请求及等待；原启动guard已使用有界实现 | 共用原coarse事务，保留IRQ排除和活parent门控 | 不在空闲或任意应用任务读取 |
| D：`1365a8..1365d4`重新请求同一寄存器，再读0x49001504并`&127` | 本次保留其原始函数／字节／符号，但不用fine进行换算 | 没有据此确定fine方向、相位、相邻两函数原子配对或全局时钟误差 |
| D：实际TCXO前后读包围coarse事务；I：同设备区间可作后续换算输入 | 保留区间，不用ISR观察时间代替事件时刻 | 不是两端TCXO已同步，不减两板未校准时钟 |
| 3322／3372已核实完整排表结构，WS63业务预算包含Host／clock界 | 用本机实际时钟证据补服务执行输入 | 不复制参考单位／私有偏移／播放算法，不把模型声明的误差当实测 |

固定ROM SHA `22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。
`audit_iob_abi.py --clock-only`只提取上述两个函数和对应acore.sym，不重拆已完成的协议库。
`abi-radio-task-clock-20261104-r1/`保存命令、工具／ROM／符号哈希、原字节和反汇编。
普通`--rom`／高速模式保持；错误模式或ROM大小／SHA在创建输出前拒绝。

## 观察器合同

`pcm_radio_task_clock_audit`必须在两构建明确配对，并要求PCM session；旧manifest不要求新行。
`phy_evidence.py`按实际child／parent owner选择正常boot代次，再执行独立整数观察器：
两条唯一sample、quiet report、代次／角色、宽度／年龄／范围、30bit逆投影、16bit事件回绕
和同一父周期的前进。缺失／重复／错误结果／虚报calibrated不通过新观察。

样本间报告coarse elapsed、TCXO区间及残差区间；差值仅在同一设备的两个时间域之间。
coarse相位差按±125us，整数TCXO输出的名义量化允许共2us计；这是所观测区间的解释，
不是已证明的硬件完整误差预算。`oscillator_bound_verified=false`与`full_acceptance=false`
固定保留。不得将metadata／投影自洽提升为误差有界、SDU交付或30ms验收。

## 软件验证及构建（提交时尚未烧录）

- `host-radio-task-clock-20261104-r3` 192/192、大池对应r3 193/193 ASan+UBSan通过。
  实际LLCP／shared latch消费者模型覆盖G／T、zero radio tick、30bit回绕、错误／过期／
  关闭身份、IRQ／task、忙请求、256轮上限、TCXO倒退／宽度界、失败输出不变。
  生产控制模型验证采样不打印、失败不改变正常媒体状态、静止前不报告及有界两记录。
- r1模型保留一次失败：新G夹具沿用超过100ms的旧参考，生产API正确拒绝；改为等待新的
  实际G观测后重测。没有放宽年龄限制或修改生产返回值。
- 相关工具122项通过：observation49、profile36、PHY14、audit2、commission6、campaign8、stack7。
- 两SDK `build-radio-task-clock-node1-20261104-r1`／node2-r1通过，清单411/411、398/398。
  实际link edges确认Host采样调用、shared latch和启动guard复用，不只检查符号存在。
  signed SHA分别为
  `4dc5daf8d248be94c3683cb914f26522372b84740a3d067781b54da7a7124145`、
  `9f9d352e0f95ed4cbade63547ae83677619760e153c0cdee12e7be6781cfc349`。
- 音频组件SRAM输入124140B／RW124126B（较前序+160B，两份固定配对元数据）；node1／2
  非SRAM代码／RO146506／146636B。不是全厂商内存、padding、堆、任务栈或Controller EM预算。
- 选定control→sample→capture→latch驻留688B，投影分支736B；guard→latch前沿96B，
  OPEN2720／构造2880B保持。不是ROM、IRQ／异常、间接回调及全任务峰值；分支不顺序相加。

软件证据索引 `artifacts/ws63-audio/radio-task-clock-evidence-20261104-r1/index.json`。
精确构建／审计命令、源及工具快照、失败／成功日志、固件及提交回执均保留。

```
python3 tools/ws63_audio/audit_iob_abi.py NEW --clock-only --rom SAVED_ROM
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize [--pool-1440]
python3 -m unittest discover -s tools/ws63_audio -p test_iob_clock_audit.py
python3 tools/ws63_audio/phy_evidence.py SAVED_RUN > NEW_RESULT.json
```

上述审计／测试／离线观察不烧录或复位。下一步在空闲两板验证真实采样及物理角色交换，
保留内容／RX错误／补零／credit／STOP回收及原总FAIL；再据误差和原生计数证据接收集／
交付窗口及绝对wake。A/R、多SDU、生产AUTO／切换、30ms、安全恢复／SLE／长测仍未完成。

## 4b97ccc6 两板实际配对与角色交换

每端请求3s源，完整观察45.182259／45.187954s；不是45s持续源或长期漂移测试。
目录 `control-radio-task-clock-g305-20261104-r1/`、`control-radio-task-clock-g301-20261104-r1/`。
同两份上表signed固件交换物理角色；四次烧录reset_exit／flash_exit均0且哈希匹配。
没有LA／GPIO标记、音频外设或独立频率基准测量。

| G/T映射 | 正式RX G/T | 有效sink消费 G/T | RX错误 G/T | 补零 G/T | 回调后取消 G/T | 源拒绝 G/T |
|---|---|---|---|---|---|---|
| G305/T301 | 300/299 | 294/297 | 0/1 | 0/1 | 6/2 | 0/0 |
| G301/T305 | 297/300 | 292/298 | 4/0 | 3/0 | 5/2 | 0/0 |

四端fault、正式内容错误、重复、乱序及公开RX溢出0；逐层账一致，取消解释全部回调→
未消费差额，但取消／补零不计成功。每端4个独立CRC见证匹配，不是捕获所有PCM字节。
TX接受=装载=安全退休=Host取回分别300/305、300/306，全部仍UNCONFIRMED。
正常TERM／ACK、child退休及所列公开／原生队列、在途／DONE、TXPD／buffer归零，credit回2。
源收集分支本轮checks/takes全0，不借本轮升级其硬件修复覆盖范围。

8次CLOCK_TASK均result0、IRQ0，bracket宽7～13us，参考年龄362～9353us，保留实际
reference sequence／event和30bit逆投影。wire／PHY／预算安装、preflight、counter／source
及新时钟窄观察匹配；固定group80／NSE1、14/13、event27、G预约27／T31不变。

| 板号／角色 | 两次bracket宽度us | coarse差值×125，us | TCXO差值区间us | TCXO减coarse残差区间us |
|---|---|---|---|---|
| 305 G | 13 / 7 | 999875 | [999934,999958] | [-66,208] |
| 301 T | 12 / 9 | 1001375 | [1001318,1001343] | [-182,93] |
| 301 G | 13 / 9 | 1007000 | [1006955,1006981] | [-170,106] |
| 305 T | 12 / 13 | 1001625 | [1001571,1001600] | [-179,100] |

coarse相位差±125us及整数TCXO名义量化共2us已分账。表只覆盖两个实际采样点，不是连续
1秒每点覆盖、未来速率或完整同步误差界；不能取表中最大值填clock_error并设置proof。
两板TCXO没有直接相减。一条原始差异例子：G305 sample1 before2599203与reference
observed2589863相差9340us；coarse22718与22640之差×125为9750us。410us差额不是
校准后的ISR延迟，不能将observed_us当无线事件的任务时刻计算期限。

任务15阶段所见栈峰3192/3192、3604/3192B，8KiB且overflow0，含配置／OPEN／START／
稳态／STOP／释放记录；非所有异常／ISR／安全上界。原本地RX→消费和未校准标记保留，
未判跨端30ms通过。两轮control-result均unsupported/FAIL、进程exit1；窄观察exit0不提升
总结果。新工具重放前轮source-credit两份旧日志，完整JSON及SHA与原独立结果相同。

证据索引 `artifacts/ws63-audio/radio-task-clock-hardware-evidence-20261104-r1/index.json`
保存源提交、固件、原UART／FAIL、观察器快照、历史重放、复现命令和独立结果。
当前安装G301=node1(`4dc5daf8…`)、T305=node2(`9f9d352e…`)，PCM正常停止。

下一执行边界：用接受的G instant及独立核实的packet／组原点建立SDU身份，结合新鲜
parent关联和真实radio／task样本定义TX收集及RX r1目标；不能用可变RX窗口加500us、
首个PCM或ISR观察代替组原点。高层接收t0、实际生成、公开复制、native入队分别记录，
原名义期限不延长。误差、计数回绕、不可变目标、source／playout／delivery最早绝对wake、
STOP／失步取消及代次须共同验证后扩展准入。本次只有实际输入接口，goal保持ACTIVE。
