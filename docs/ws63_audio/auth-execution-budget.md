# AUTH执行预算与发布参考复核

接续8c61a517，完整goal ACTIVE。先复用已有失败证据，再增加隔离的有界观测；不改
正常安全检查、协议r1、2ms本地门槛、B60ms、无线参数、队列/credit或验收条件。

## 已有ENABLE STALE的准确返回边界

422cf60f，control-pending-tail-g305-20261107-r1，T301在ENABLE/op2失败，尚未START。
原日志已有足够元数据，不必另加重复快照：

- PRECONSTRUCT_REFERENCE：ref123→123、anchor coarse53112/fine120，result0。
- PUBLICATION_GUARD：checks1、stage2/REFERENCE、published0、result-7；ref123→124，
  同一已协商instant的anchor coarse仍53112，fine从120变121。
- final_reason4/MAPPING，CHANNEL_BUILD_RETIRED：installed1、scheduled0、
  retained_at_return0、crypto_consumed1。这里installed不是完整native LINK_READY。

`native_start_admit()`调用`reference_check()`，后者在新父参考上重投影原instant，
允许参考序号正常前进，再精确比较coarse/fine；序号更新本身不拒绝，差1us才返回STALE。失败发生在clock-latch/lead检查前，因此
clock/lead为0不是测得无线时钟0，也不能归因为发送提前量不足或scheduler已失败。
`ws63_native_iob_start_configured()`保存已消费身份，再安全回收未发布资源；channel
禁止以同crypto epoch重试并关闭父连接。资源退休没有撤销子key/IV命名空间的消费。

**已定位的是返回条件，1us变化的机制仍未知。**原生采样/量化、参考更新、漂移及其他
关联误差尚未区分；这不是已经建立的物理误差界，也不是±1us通用许可。不能直接
放宽比较、移动本地anchor/r1、复用已消费身份，或把正常复位重试成功当可靠建立通过。
后续需要把实际参考采样区间、安装几何和误差预算一起论证，再决定正常协议恢复方案。

证据`artifacts/ws63-audio/auth-guard-review-20261107-r1/`包含review/index/verification、
冻结源码和精确源ELF/manifest/raw UART引用，14/14哈希匹配。临时复核脚本driver.py
只读解析原记录，不操作设备；原构建、原FAIL与reset-only重试均不改写。

## 当前AUTH观测缺口和接续顺序

71bd正常基线的同SDU seq52已有Host入口、AUTH/CONTROL_AUTH marker、timer及正式RX
关系：AUTH点间1838us是墙钟跨度，包含IRQ、抢占、调用者收尾及观察开销，不能直接
称为鉴权纯CPU时间。当前`ws63_parent_auth_poll()`从原osal_irq_lock至restore包围
parent/安全队列、父关联观察/原生鉴权谓词及seal。这支持优先核查IRQ排除区间，尚不
证明1838us全程关中断，更不是WCET或Host响应保证。

下一隔离观测将保留原执行顺序和返回值，按父代次、调用序号、AUTH状态及控制phase
记录：进入前、lock后、原guard结束、queues后、observe后、seal后、restore前与restore后。
分别报告lock内的观测区间和包围lock/restore的外侧墙钟区间；不把二者或子调用差值
称为纯CPU成本。固定所有者保存最后一次及媒体phase最大区间，不分配逐帧堆/队列。
坏观测时钟、饱和和重入只使观测不可用，不能改变安全/媒体结果。冷输出在真实安全
退休后完成，正式应用回调仍在任务上下文。

先用模型验证这些边界、异常/取消/退休及observer-off，再用双板正常PCM候选测量。
新增clock reads本身会扰动时间；必须标出观察开销和未做同源码off/on对照的边界。
保留422cf镜像及压力/正常对照，实测最大值不升级为最坏上界。依据阶段证据才优化
不可抢占工作，再接正常0x25/26更新、在途代次与现有业务planner的共同预算。
安全负面/普通SLE/故障恢复/1000启停/角色长测与物理E2E均继续未完成。


## AUTH_BUDGET version1 隔离实现

显式`--pcm-auth-budget`，只允许真实`--pcm-secure`路径；manifest及成对输入带
pcm_auth_budget_version1，默认0且拒绝混合/错误类型。当前正式构建基于原normal
pending2/cold2/guarded timed-restart候选，**关闭25ms START hold**；所有线上的控制、
安全决策、r1/2ms/B60ms、PHY和PCM格式保持原配置，未增加能力或自动切换成功接口。

观测存储属于每个ws63_parent_auth实例和原Host任务，保存最后一次与phase8-confirmed
最大内部区间两条记录、计数及8档分布；没有共享无保护工作区或新任务/PCM池/堆。
phase8是应用控制phase，包括CONFIG/OPEN、流动及清理，不能把该分布称为纯稳态。
max outer可能来自另一调用，只保留其数值/序号；若未落入两条记录，具体子阶段仍未知。

| 点 | 软件边界 |
|---|---|
| t0 | auth_budget_begin元数据准备后、原osal_irq_lock之前 |
| t1 | 原lock返回后，原guards之前 |
| t2 | 原guards后，queues之前；不走queues时在退出guard分支后记录 |
| t3 | parent_auth_queues返回后，仅调用时有效 |
| t4 | parent_auth_observe返回后，仅调用时有效 |
| t5 | ws63_parent_crypto_seal返回后，仅调用时有效 |
| t6 | 原osal_irq_restore之前 |
| t7 | restore返回后、计数/有效性/最大值整理之前 |

mask绑定每个真实执行点，缺失阶段为未测，不补零推耗时。内部区间t6−t1位于原OSAL
排除区域内；外部区间t7−t0包围这次lock/restore，可能包含锁前/restore后抢占，且不含
整个函数入口/观察准备/尾部整理。因此t7**不是函数实际返回时刻**，outer也不是完整
AUTH函数耗时；内部last_return_us仅保存上一t7以检查单调，不是公共完成契约。
未记录进入时MIE状态，不宣称此前/此后必然开中断或整机最长屏蔽界。现有AUTH/CONTROL_AUTH
markers继续提供调用者侧墙钟跨度，两套边界不混用。子阶段差值也不是纯CPU成本。

完整路径新增8次TCXO读取（6次在原排除区间内）、固定元数据处理；记录/计数整理及
最大记录复制在restore之后。不证明这些读取的WCET或零扰动。本阶段尚未做同源码
observer-off/on硬件开销对照，实测值必须保留观察器影响，不能直接代入planner当H上界。
坏观测时钟、回退、缺点、饱和/重入只影响观测有效性，原安全操作仍照常返回；原安全
使用的now及其原故障检查没有替换。getter拒绝ISR/其他任务/活跃读取，错误不改输出。

冷输出在真实ws63_parent_auth_retire成功后：AUTH_BUDGET摘要及两条AUTH_BUDGET_SAMPLE。
包含原父代次、调用序号、phase、操作前后状态及原结果，不复制或输出SK/IV/原生指针。
固定冷scratch264B避免将完整统计压到Host栈。独立工具auth_budget_evidence分别报告
结构/计数一致性和timing_complete；即使观测完整，full_acceptance与physical_bound_verified
仍false。不以before状态CONFIRMED推断本次安全操作成功，原result/after完整保留。

## 软件/ABI验证与已保留的构建失败

- 最终host-auth-budget[-pool]-20261107-r4，342/343 ASan+UBSan通过。覆盖原AUTH操作、
  原BUSY/安全失败、observer坏钟/回退、重入、错误上下文、饱和及零分辨率；fake clock
  还核实首/末点在模型lock之外、其余点在内。合成时间不是硬件耗时。
- r1 341/342为未加零分辨率用例的中间版本；r2/r3再补相同时间戳也必须保存最大调用
  身份、锁位置断言及静态workspace。恢复旧zero-maximum条件的冻结负例预期abort -6。
- tools r5共230项通过，包含原安全、旧ABI/CFG与新mask/计数/峰值/坏输入、选择依赖；
  原规则默认不变，不把新profile当认证或PCM质量通过。
- SDK node1 r1拒绝：GCC将三处AUTH片段合为局部jal-s5块，旧检查不能证明第二due
  在其返回后。保留原ELF/日志，未修改成“找到一个名字即可通过”。改为noinline
  auth_budget_poll并显式审计真实wrapper→原AUTH、标记/phase/时钟以及返回后的due顺序。
- SDK node1 r2仍被旧parent-auth直接边审计拒绝，按明确profile选择补wrapper→原AUTH
  两段边；普通版本继续要求原直接边。追加模型删除任一原操作边都拒绝。
- 原osal_irq API在实际ELF通过SDK4B ROM-callback veneer调用。复用推广已有crypto
  veneer检查：实际zero-size FUNC、可执行段、map输入大小、精确尾跳及真实目标FUNC
  都必须吻合；不把任意数据反汇编当函数。原crypto调用边全部回归。
- 最终SDK build-auth-budget-node{1,2}-20261107-r3均通过，AUTH专项17项及其余既有
  审计全保留。signed SHA256分别
  5863b53af8eca11b48f5176c8f0653f6cbf01766f96e8f756f50531ff86f67a7、
  5f89a3eca49ac8a470467ffd25c0d91f86f87e885bfa66a1d35f28f0a3cf27fb。
  选定OPEN2752B，auth wrapper/stamp/begin/getter16B，poll/end32B、冷report96B。
  这些不是完整栈峰值，ROM/间接/IRQ/context仍需实际水位和边界验证。
- 组件SRAM输入160252B，其中RW160224B；增加528B（owner预算264＋冷副本264），
  不是整机RAM。非SRAM代码/只读node1/2为226429/226567B；与START-hold候选选择不同，
  不能把代码差额全部算为此observer的开销。Host仍原8KiB任务，无新增任务栈。

软件证据auth-budget-evidence-20261107-r1将冻结精确构建argv、源码、ELF/map、失败、
模型、工具及只读审计。本软件阶段尚无新烧录或硬件时延/安全成功结论；下一步两映射
正式PCM回调、原生队列/credit/停止资源账与AUTH区间联合复核，失败保持原样。

## 671ba437 两映射硬件结果：锁内观测和外侧墙钟分账

两组已顺序结束，无25ms START hold。源为48k/LE24/单声道1440B/10ms，secure4M
MCS10、A8/R6/FT1，原pending2/cold2/timed-restart和B60ms/本地2ms不改。
每端两次名义3000ms源窗口，实际首末生成跨度2.989670～3.029155s；60s是各组UART
观察窗口，不能称为连续60s PCM。两端真实START/STOP/第二START/RELEASE及终止观察
一致，四端fault0，未复现此前ENABLE STALE；旧失败仍保留，不能据此称可靠建立完成。

| 组/物理板角色 | phase8有效样本 | t6−t1观测max µs | t7−t0观测max µs | 保存的最大内部样本位于实际源窗口 |
|---|---:|---:|---:|---|
| G301/T305：G301 | 1895 | 183 | 1598 | 第二流，call1327 |
| G301/T305：T305 | 1911 | 163 | 796 | 否，call987 |
| G305/T301：G305 | 1928 | 174 | 862 | 第一流，call918 |
| G305/T301：T301 | 1899 | 163 | 811 | 第二流，call1846 |

7746次尝试全部观测有效、无坏钟/重入/饱和；7633次属于phase8-confirmed统计范围。
最大内部记录的guards/queues/observe/seal差值，依表顺序为24/46/92/18、29/56/59/15、
22/45/83/22、30/54/61/16µs；相邻clock reads、采样和可能的执行中断仍在区间内，
不能称为这些函数的纯CPU时间。这些是四条选中调用，不能当各子阶段的全局峰值。

**结论是边界被区分，不是AUTH根因被排除。**较大的外侧区间没有对应的完整t0..t7
记录：outer_call分别1353/508/1693/85，均不是保存的内部最大调用，无法恢复其具体
等待阶段。初版连接器的空join中，G301/T305实际被旧最终stream归属检查挡住，不能
称为前置校验通过后的零匹配。后续显式归属版本2复核了历史流及完整STOP回执，
五条合法失败与各端last/max-interior共10对、匹配0，纠正与原输出见host-post-history.md。
没有“某AUTH调用导致某SDU迟到”的新证据，也不能从选中记录未匹配推断无因果。
旧1838µs调用者墙钟不能全部归为关中断；本轮有限最大值同样不能证明旧跨度的来源。
原进入MIE、锁外抢占、观察开销、函数尾部整理仍有未测边界。本轮没有同源码off/on
交替对照，不以不同版本/角色间的差异宣称优化。不能把183µs或1598µs直接签为planner
的可靠H上界，不能据此移除安全锁/检查、挪r1或增加本地容差。

| 保留原质量判据的结果 | G301/T305 | G305/T301 |
|---|---:|---:|
| 实际生成SDU | 1206 | 1204 |
| 内容正确的正式应用回调 | 1193 | 1180 |
| 正式回调未超条件本地2ms目标 | 1110 | 1154 |
| 数字sink内容正确消费 | 1174 | 1163 |
| 回调后STOP取消 | 19 | 17 |
| 补零（不计成功） | 5 | 15 |
| 正式回调超条件本地2ms目标 | 83 | 26 |

汇总2373正式=2337消费+36回调后STOP取消；内容错误/重复交付0。原生入队2389=
12 Host STOP门控+4装配器STOP取消+2373正式；5个完整帧Host迟派发按现有晚帧保留
策略进入正式链路，仍记超差，不是“救回了5个空口丢包”。它们也不能解释全部109次
应用超差。源至原生队前差额21保留UNKNOWN；23个异常描述符（masked signature
0x8001×15、0x8008×7、0xa000×1）另列，不能直接与源序号或差额建立因果。

2410个TX submitted/programmed/returned/collected一致，四端free credit2，queued/
inflight/done0；结果全UNCONFIRMED，旧END tx_error计入它们，不改为成功。最终native/
TXPD/buffer/关联/回调相关观察资源0，正常TERM request/ACK与对端通知分账；这些是
本轮正常停止清理，不覆盖远端复位/错误密钥/超时安全退休。Host实测峰3812/3448/
3448/3508B，8192B栈overflow0，未达到所有异常/加密路径的完整峰值证明。

complete_before软件前沿到consume回调返回观测为58.305～66.176ms，播放目标迟到
最大3651µs；该前沿不是源实际生成，不是物理r1，也不是跨端E2E。补零和消费迟到
依然存在，无新LA波形、物理误差校准或≤100/30ms验收。两轮原control-result均FAIL，
有限数据没有达到原99.9%按期限有效交付要求；没有通过新观察器来改写原质量结论。

硬件证据`artifacts/ws63-audio/auth-budget-hardware-evidence-20261107-r1/`：proof含
逐板所有权/credit/退役账、原结果、选中AUTH时间及严格连接结果，index/verification
114/114哈希匹配；原始波形未采。四次flash和两次campaign精确argv位于
auth-budget-hardware-sequence-20261107-r1.json。源码671ba437；两固件SHA见上节，
本轮验证host image/hash、烧录回执与选定BOOT一致，未做设备Flash逐字节回读哈希。
只读复算脚本及独立selected UART一并冻结；正式复用入口仍为auth_budget_evidence.py、
pcm_restart_evidence和verify_evidence，不新增重复正式campaign工具。

后续顺序：保留安全操作与当前观察器默认OFF；先从真实失败post继续区分Host入口/
IRQ/锁外等待和应用派发，只有需要定位outer峰时才增加固定记录，不增加PCM队列。
observer同源码off/on交替测量独立于安全/媒体成功。正常0x25/26更新、旧新时间轴/在途
资源过渡与业务planner继续推进，可靠预算不足明确拒绝，不把有限max包装为支持能力。
STALE的1µs参考投影机制、安全负面/普通SLE/故障恢复/1000启停/长测、物理E2E、原M0～M5
及已批准的stereo5ms/≤30ms/AUTO目标继续未完成。
