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
