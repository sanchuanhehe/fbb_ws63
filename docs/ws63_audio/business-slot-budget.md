# 业务需求到无线候选预算

2026-11-05 最新接入：实际Host OPEN已调用业务预算，冻结真实配置／已预留本机容量并
独立复算。下文“尚无生产调用／被GC”是当时历史结论；本轮改为实际影子评估，仍无
可执行AUTO初选或在线切换。见[host-business-review.md](host-business-review.md)。

2026-11-05最新执行审计见[radio-slot-budget.md](radio-slot-budget.md)首节。固定profile的
完整PHY／双向槽／父窗口已真实执行，条件A8/R6也已进入真实收集／r1；两角色仍有
期限拒绝与迟到，不能再笼统记成“尚未执行A/R”，也不能算完整支持。业务组合／selector
仍无生产planner，后续必须把业务、peer、安全、资源及任务期限接到同一预算与事务，
不重复已通过模型，不以新增固定档位代替AUTO。f5e4a064两角色及精确ticket/token
预算见radio-math-cost.md；下文保留原日期结论，不改写旧证据。goal ACTIVE。

最新收集前置见[tx-sdu-collection.md](tx-sdu-collection.md)：复用d4ec3f5d两轮16个真实SDU/组
关联，在未校准条件模型下R=0/2.5ms均过早、R5ms仍漏3条；不能直接照搬模型配置。
新增native指定组排队/错组安全退休原语（197/198主机组、149工具及两SDK），尚无生产collector
调用/硬件执行，不放开A/R或给PROOF_ALL。继续源相位、跨组资源、r1/wake与实际AUTO。

最新执行前置：见[native-tx-copy.md](native-tx-copy.md)。3322／3372参考30输入/24输出再核一致；
已有几何计算继续复用，未重复实现。先以本机原厂EM写入口缩短实际TX复制IRQ区间，再执行
原始SDU收集/A/R/r1及资源持有；本轮没有把短样本、模型service或固定profile改名为生产AUTO。
d4ec3f5d两板角色交换已执行：16条IRQ内同ticket观测由334～340us降至98～107us，
但交换轮RX错误7/9、补零7/8仍有；不向budget自动填入最坏submit界、clock界或PROOF_ALL。
源/提交/退休、无线机会与正式交付/消费分账，完整生产预算和正常切换仍未完成。

2026-11-04，基线690c34a6。纳入ACTIVE WS63 PCM goal；此为P0/P1候选预算组合，**未完成生产AUTO初选或运行切换**。
保留48kHz/24bit/双声道/5ms/1440B/4MHz/双向加密与≤30ms目标和全部M0～M5，不把已测mono10ms当作最终配置。

## 固定参数审计结论

3322／3372证据已由`audit_radio_reference.py --schedule`复现保存，详见`radio-slot-budget.md`。
两版Host组字段按250us，控制器×2为125us；逐方向完整包时长加间隔再向上对齐，累计双向／多成员跨度，均有静态指令证据。
参考ROM精确airtime、模板实际选择和运行测量仍未知；不复制参考私有字段／MCS／额外+4的未明语义。

| 值或约束 | 来源与适用范围 | 当前处理 |
|---|---|---|
| 46／23槽 | 旧320B、1MHz、明文候选；非通用标准能力 | 8066c924c起由完整airtime派生，不再在proposal写死 |
| 125us槽 | 所核WS63线上／原生单位；与参考Host250us分开 | 所有预算单位显式转换；不是任意Host/HCI字段的默认单位 |
| 125us跟随间隔 | 当前受控profile选择，参考排表也有该常量 | 每向各算一次，不当成所有模式唯一合法值 |
| 前1000us／后500us保护 | 当前适配器保守父窗口政策 | 保留；不是已证明的芯片最小保护 |
| T提前500us | WS63本机安装路径 | 与保护分别核算，不能重复或漏算 |
| G是父周期整数倍、完整预约放入父事件间隙 | 当前适配器模型的限制 | 保留；5ms拒绝不等于芯片永不支持5ms |
| 1440B时13槽PHY，第一向额外1／2／3／4槽 | 1404us完整PHY模型与独立处理政策；14/13、15/13有两角色短测，17/13 A–B–A保留 | 不称13或14为已证明的通用最小边界；不由平均ISR耗时生成安全上界 |
| A=R=0、单SDU/new1/FT1 | 现有显式诊断可执行子集 | 保留内容／资源证据，但不证明标准收集／r1交付时序；非零A/R仍拒绝 |

## 本次组合实现

`core/audio_iob_business.h/.c::audio_iob_business_measure`接收`audio_radio_query`与版本受控无线约束；不是按业务名称查固定slot表。
逐项复用既有标准编码、PCM需求、完整airtime、周期分片、slots、父窗口和service模型：

1. 从query的规范化业务契约重新计算各向PCM字节；不信任陈旧缓存的SDU长度。周期索引按`audio_business_prepare`的规范排序。
2. 用显式映射区分应用逻辑方向与无线先／后顺序，不把G/T或客户端身份固定为某个音频方向。
3. SDU数/组与PDU数/SDU决定各向新PDU需求；与候选允许的新包cap、最大event数分别比较。
4. 完整PHY模型使用候选的帧型、带宽、导频、CRC、反馈、最大PDU和明确MIC存储量；标准PSK2 oracle的MCS版本由caller绑定。
   按最大PDU预算，不随小SDU线性缩短，反向0载荷目前明确不支持，未丢掉反馈预算。
5. 推导方向offset、紧凑event间隔和NSE，按所需分片给每个新PDU分配递增event。额外event只保留机会，不虚构重传保证。
6. 检查snapshot声明的当前PDU／SDU槽可用量与真实父相位／保护窗口；暂时不足返回RESOURCE，编码／模式cap不足返回UNSUPPORTED。
7. 把每SDU收集、ready抖动、批次cutoff、最后分片结束、Host上界、交付、额外sink等待和时钟误差送入同一个service模型。
   deadline、sink等待和burst来自同一业务契约；不让独立配置悄悄延长期限或忽略突发。
8. 输出候选ID/版本、业务revision、原snapshot、完整wire、airtime、slots、父预算和逐SDU结果；所有失败保持整个输出不变。

工作区由调用者独占、固定容量、串行使用；没有无保护static、逐帧堆或ISR应用回调。先完成所有其它检查，最后直接调用service的事务输出，再发布其余小字段，避免深栈完整结果副本。
SDK编译器`.su`记录本函数静态帧272B；不是含business/service/oracle/ROM/异常上下文的完整峰值。

## 必须保留的执行边界

本函数已纳入正式组件编译，但**尚无生产planner调用者，当前镜像被链接GC**；不是已执行的AUTO。
它不设置AUDIO_PROOF_ALL，不替代native支持、加密身份、peer接受、实时资源租约或正常更新事务。
资源字段只是本轮snapshot必要条件，不是跨组FT持有/credit周转/队列峰值的充分证明；使用前还须真实预留和重新检查。
source/Host/clock界为输入，不会自动从短测样本得到可靠上界；0clock_error仅为理想模型。
非零A/R收集／任务交付、组内多SDU映射、在途flush／资源、正常更新instant、完成确认／回退、代次隔离仍须实际接入。
固定诊断proposal／peer严格子集及native门控未放宽；未来接入必须由同一budget输出贯穿提案、对端验证、安装和实际readback，不能只改标签。

## 验证范围与原始失败

- 默认`host-business-budget-20261104-r3`179/179，大池`host-business-budget-pool-20261104-r3`180/180 ASan+UBSan通过。
  新用例覆盖业务变化、逻辑方向交换、非对称SDU、分片、容量与暂时资源不足、过期缓存、MIC、父相位、A/R期限及全部失败不发布。
- `audit_service.py --business`复用独立标准PSK2计算与离散事件模型，1080种period/group/channels/margin/phase/A/R组合，零差异；仅26种满足这些声明的模型条件。
  不是26种硬件能力。示例5ms/1440B、10ms组、14/13、NSE2/new2，在**假设**A8ms/R2.5ms、ready1ms±100us、submit≤500us、Host≤1ms、clock误差≤100us、额外sink1ms下，模型生成→消费界15.7ms。
  这些上界没有硬件证明，不授权5ms／30ms通过。
- 首次独立脚本漏拒绝G不能整除P的组，保留`business-budget-oracle-20261104-r1`差异；补齐独立模型条件后r2/r3零差异，C端限制未修改。
- 既有32B service离散模型2880组回归仍零差异，6项工具单元测试通过；均为离线模型。
- 第一次SDK因GCC的misleading-indentation警告拒绝，修正语句排版后重建；保留`build-business-budget-node1-20261104-r1`原始失败。
- 两端正式SDK均编译通过；signed分别为`ad760c7b86783bad2ffbbb553cc5a933867644e349408271e35069d6355863e2`、`0706740361c0c3f0d01ba40802c3a43e38302f928a269343e13c5904cbc93809`。
  清单391/391及392/392匹配。与6000f318完全相同，因新预算尚未进入运行调用链，**不能将其硬件短测归到新业务预算上**。
- 静态组件SRAM输入123788B、RW123774B、非SRAM代码/RO145042B保持；所选OPEN2720／构造2880B，不是全机内存或完整栈峰值。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 tools/ws63_audio/audit_service.py NEW_AUDIT --host-build artifacts/ws63-audio/NEW_HOST --business
python3 -m unittest discover -s tools/ws63_audio -p test_audit_service.py
```

工具为离线host二进制与标准／源码核对，输出artifacts中的CSV.gz、JSON、命令、SHA及oracle副本；无烧录、复位或设备操作。
软件索引`artifacts/ws63-audio/business-budget-evidence-20261104-r1/index.json`固定源码、编译器报告、原始失败、两SDK及重现命令。
硬件生成时间结果独立见`pcm-source-origin.md`与690c34a6；新预算未硬件执行，实际AUTO／切换、目标持续PCM／30ms、安全恢复SLE长测与M0～M5继续未完成。

## dbcafd50 接入复核与下一执行边界

最新候选ELF再次核对：slots／parent预算已链接并执行，business／service／selector／timed RX
尚被GC。不能因文件已存在或模型可选出配置而声称设备有完整自适应预算机制。
3322／3372参考30输入／24输出重新核验一致，原排表复现及Host250us纠正不重复执行。

| 执行链 | 已具备 | 必须补齐后才可扩大实际支持 |
|---|---|---|
| 需求→逐方向SDU／PDU→PHY→slot／NSE→父窗口→逐SDU期限 | 有界业务组合模型，固定正常路径已共用几何计算 | 真实Host所有者的业务／peer／资源／安全一致快照与生产planner调用 |
| 生成／提交→收集→原生装载 | 实际源时间与ticket链；本次生成前安全退休收集 | t0绑定实际高层SDU接入边界；按接受instant和计数原点执行A/R窗口，非可变RX窗口 |
| 每SDU RF机会→接收／交付→sink | 有界timed装配原语，基线仍立即回调 | 有误差界的radio↔task映射、绝对wake仲裁、失步取消／新代次预缓冲 |
| 新传／重传／FT→资源 | 双域原生ordinal模型、正式仍new1/FT1 | 真实多SDU身份／分片、flush／旧引用退休和跨组最大持有；2credit不能只按平均速率证明充分 |
| 本地选择→对端接受→生效→确认 | 正常固定候选协商／安装回读 | 完整变更事务、实时预留、约定instant、实际值确认、迟到事件隔离／回退；AUTO须真执行 |

源收集修复见[source-credit-collection.md](source-credit-collection.md)。它不改时隙、NSE、
容量、PCM格式或60ms缓存，不能代替上述执行链或解决全部原生RX错误。
后续按真实时钟／收集交付→多SDU与资源→planner／正常切换推进，不再重做已通过的固定表／
几何模块。5ms/stereo和30ms仍须同一最终固件、正式回调及外部校准验收；goal ACTIVE。

2026-11-04 实际时钟接入前置见radio-task-clock.md：Host读取真正无线coarse／TCXO bracket，
保留独立ACB参考，不再以ISR observed_us假定事件TCXO时刻。复用两份固定报告及原startup
有界latch，未接服务执行或添加clock proof；误差／计数原点、A/R、实际AUTO仍未完成。

4b97ccc6两映射取得8次实际coarse/TCXO bracket（7～13us），前进／投影自洽；两个
采样点的相位／量化残差不能充当未来clock_error或SERVICE证明。先绑定接受的G instant
及独立组／SDU原点，再落实TX收集、RX r1与绝对wake，保留源期限／STOP／失步代次。
真实PCM错误／补零及原总FAIL继续保留，详见radio-task-clock.md硬件末节。

2026-11-04 实际RX身份接入：rx()由接受的IND和39bit SED batch计数推导group／SDU／fragment，
任务保存4条原始radio／G投影／accepted profile，静止后输出；零原点event／phase假设与记录
完整性分开验，SED76仍未知。默认193/大池194 ASan+UBSan、126工具和两SDK通过，尚待同
14/13基线两角色真机。没有开放A/R、多SDU或生产AUTO。详见rx-group-identity.md。

483dc457两映射RX实测补录：1196有效native记录支持BN1/FT1原生零原点和接受G instant关系；仅4份metadata/端独立复算，SED76一般语义仍未知。正式回调301/300与298/295，交换轮原生错误/补零2/5；资源正常停止，原总FAIL保留。A/R/time-error/多SDU/实际planner和AUTO仍待执行，不能据本阶段补齐了数据身份就声称完整时隙预算落地。详见rx-group-identity.md硬件节。

2026-11-04 接受G delivery→TCXO条件窗口已在真实RX首次4条metadata执行，保留实际锁存
前后端点及完整参考；目前offset-only、physical_bound_verified=false。默认194/大池195
ASan+UBSan、129工具和两SDK通过，实际调度准入仍A=R=0。后续须有依据的误差策略、
真实t0/收集/r1/绝对wake，不能将条件窗口填成SERVICE/AUTO证明。见radio-target-window.md。

4f75eaa8真实条件窗口两映射已完成：16capture/窗口独立匹配，物理界仍未验证；新证据为当前A=R=0的名义r1早于Host观察约3.9～4.5ms。预算不能只填正确几何后直接开启timed；下一步以真实native SDU接入t0执行收集，并协商A/R、实际r1/wake。正式PCM300/298及300/300、正常资源0credit2，保留原生错误/补零2和原总FAIL/TX未知。没有升级SERVICE/PROOF_ALL或生产AUTO。详见radio-target-window.md硬件节。

2026-11-04 实际native PDU接受已保存IRQ内QUEUED发布区间，复制期间过期/时钟错误在发布可见前拒绝，credit/accepted账不变；公开pool底层拒绝一次完成与复用已模型验证。该区间是标准收集阈值的后续输入，尚未关联原始多片SDU或执行A/R。host194/195、135工具和两SDK通过，待两板；不能补为PROOF_ALL。详见native-tx-acceptance.md。

37adc3c5两映射接受区间已实测16条，原始SDU t0/collect尚未分配；本轮没有触发拒绝/clock硬件分支。RX错误描述符5/0及4/6、补零5/0及3/5保留。关键后续风险为整帧EM复制仍IRQ排除，同ticket观测334～340us；应先审计EM写复制ABI或安全COPYING租约/发布前复核，再完成真正SDU收集及A/R/r1/wake和业务AUTO。不得用增大credit/时隙或把名义窗口填PROOF_ALL掩盖。详见native-tx-acceptance.md。
