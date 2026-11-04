# 完整 SDU 接入、收集相位与指定发送组

2026-11-04，源码基线9a29350c。ACTIVE WS63 PCM P0/P1，完整目标/M0～M5保持。
本阶段复用上一轮硬件，不新烧录/复位，不改无线参数或基线队列策略。

## 先复用证据，明确 t0 接入边界

标准T/XS10002-2025 V2.2.0 §6.5.3.2.2，SHA256
`2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7`。
收集阈值为`t1-(G/P-1)P-R`，t0是该阈值**之后**接收的首个高层SDU；
生成、公开池接受、完整SDU交给MAC、单个PDU接受、无线发送和对端交付不能任意互换。

本次没有再加一套相同采样或重烧。已有d4ec3f5d两映射日志同时包含：

- 公开source generation/ticket及生成完成、原始期限；
- TX_STARTUP实际wire counter、descriptor counter、event及编程/退休时刻；
- TX_ACCEPT中IRQ排除内的已拥有载荷发布区间；
- 本板RX_TASK_CAPTURE/REFERENCE的真实无线粗时钟与TCXO bracket。

重新审计并固定两份SDK源快照：
`ws63_service_channel.c` SHA256 `4f2029a0c48879bc60f16578508b42b83202bd9116a0b74d041e10f25a1602f8`，
`ws63_native_tx.c` SHA256 `a5ab58138e3b919bbc0f73f8b7e5aa24979e2ce82b0442f069f80e7f00c56ad9`。
该版本channel.submit先要求`n==tx_sdu`，随后直接调用一次native submit_origin，
后者复制全部n字节并发布QUEUED。结合线上N=F=BN=FT=1、实际bytes=maxSDU≤maxPDU，
这个**特定完整SDU/单PDU入口**的MAC接收完成区间就是已记录的native接受区间。
这不是把所有PDU都命名为SDU，更不适用于未来分片/级联/排队的不同接入层。
源快照有变化必须重新审计，工具不会仅凭UART猜测等价关系。

`audit_service.py --tx-collection RUN`另外核对完整SDK manifest、signed输入哈希、
实际正常子链/线上IND、父/公开stream代次、四条完整记录、计数/退休及任务时钟观察。
可选的强counter检查明确分开TX_STARTUP.parent与generation；旧调用/历史输出保持。

组原点保持接受IND.instant与已核对的原生零counter原点；
`group_start=(instant+actual_wire_counter×group_ticks) mod 2^30`。
**不减第一个观测counter、不用相邻TX/RX slot配帧、不按最好相位挑参考。**
优先最近的先前真实capture，没有时才取最近后续capture；距离≤100ms，
目标±1s内，使用已验证算术的offset-only模型包含完整125us粗相位及1us read项。
G/T各用自己的TCXO，不直接相减两端时钟；物理误差界仍未验证。

## 16 个既有样本的新结论

原始硬件目录与数据不改，读取：
`control-tx-checked-copy-g301-20261104-r1`、`control-tx-checked-copy-g305-20261104-r1`。
正式分析输出`tx-collection-phase-g301-20261104-r3/`及`tx-collection-phase-g305-20261104-r3/`。
r1/r2中间分析保留；r3将“复用硬件日志”和“本次硬件执行=false”分字段，防止truthy字符串误读。

| 映射/端 | SDU接受减实际发送组起点的条件区间总范围，us | R=0 | R=2500us | R=5000us |
|---|---|---|---|---|
| G301 | [-3683,-2823] | 4条均过早 | 4条均过早 | 4条在窗口内 |
| T305 | [-5234,-4495] | 4条均过早 | 4条均过早 | 1条在内、3条过早 |
| G305 | [-4475,-2797] | 4条均过早 | 4条均过早 | 4条在窗口内 |
| T301 | [-4871,-4286] | 4条均过早 | 4条均过早 | 4条在窗口内 |

每条原始区间、实际counter、capture选择、发布/编程相对组起点和阈值均保存。
对某样本，完整接受区间都落在该组收集窗口内所需的**条件参数区间**为：
`R_min=max(0,t1_latest-accept_before+1)`、
`R_max=min(0xffffff,t1_earliest+P-accept_after)`；严格“之后”保留+1。
两轮分别[5235,12823]us、[4872,12797]us，16样本交集[5235,12797]us。
这是名义映射和有限样本的算术约束，不是未来最坏R、时钟校准、芯片能力、
已协商参数或执行授权。**不能据此直接把R设6ms并宣称同步完成。**

这改变下一步选择：先前模型R=2500us不适用于当前源/装载相位；R=5000us也未覆盖现有样本。
须共同处理源的绝对周期相位、完整SDU接入层、装载cutoff、R/A及实际r1/wake。
较大R会延长持有，并不自动降低端到端时延。5ms双SDU下一组准备可能与上一组在途重叠，
必须分账公开池、尚未下交SDU、EM两个credit和跨组FT持有，不能只用该组两包能装下证明充分，
也不能先增加credit/缓存掩盖没有及时退休或错误分层。

## 新增指定组原生执行原语

`ws63_native_tx_submit_group`是private PDU入口，**不是标准收集器或公开能力**。
调用者仍须按已接受事务、完整SDU身份/时钟窗口及已验证counter原点推导target。
本接口复制一份到原来的两个owned EM块，不新建载荷池；同一native OPEN只能FIFO或group-bound。

- future目标：保持QUEUED，不写本节点描述符、不消耗该组counter；到目标组再装载。
- 同组目标：保持既有真实counter校验、nonce消耗、原厂编程及readback。
- missed目标：未下交，产生软件TIMEOUT/DONE，任务take后才归还credit；不偷偷移到下一组。
- 目标counter排序，避免先到的未来目标挡住当前目标；同target未退休/未take时拒绝重复。
- 即便安全退休，也不能复用已消耗counter；descriptor=wire+1同样不得跨39bit边界。
- STOP/断链/安全失败沿用原有取消和引用保护，INFLIGHT绝不强制free。
- 只支持每组一个new PDU；两new、混合FIFO/group、错误epoch/上下文等明确拒绝。
  group0用显式targeted位，不能因counter为0把它当无目标。

原生producer实际执行分支已实现；当前正式service仍调用FIFO接口，新增API在当前SDK
被GC，**没有生产collector调用者，也没有硬件执行此新模式**。不放开非零A/R、N=2或5ms/stereo。
模型中成功program/资源退休仍只给UNCONFIRMED，不证明空口或应用交付。

## 验证、内存和当前设备边界

- 最终host `host-tx-collection-group-20261104-r3`197/197、
  `host-tx-collection-group-pool-20261104-r3`198/198 ASan+UBSan通过。
  新增实际native C的未来等待、目标排序、重复/队列满、跨组跳过、同调用清过期再装当前、
  同ticket拒绝后复用、group0、39bit末端、mode不混用、软件期限、STOP/恢复及安全/引用回收模型。
  checked-copy部分写失败不绑定模式/target、不消费credit，随后FIFO同ticket成功。
- 149项相关工具测试通过；阈值严格等号、窗口不确定性、跨event16bit回绕、不同native/stream代次、
  错counter/event/clock失败、先前/后续capture及不同slot关联覆盖。
  原2880 service与1080 business独立模型回归零差异；六份历史JSON回放结果保持。
- 两SDK `build-tx-collection-group-node1-20261104-r1`、node2同名目录通过，
  signed SHA256分别`5d992ad3f14ea8d18514d7d72b38fe188f46ffcb523495ca9b4de3446fb8afcc`、
  `c5c8290116ad2b45bf4b46a5c926ceebf989ca884aa5f857ff3074786a7bfc61`；411/411、407/407清单核对。
  两端128个生产C/H与提交源码一致；SDK之后仅加强host测试，最终host证据另存。
- 两端组件SRAM输入125748B（RW125734B、SRAM代码14B），比d4ec3f5d多216B，来自有界target元数据/统计副本；
  非SRAM代码/RO151856/151986B。不是厂商栈、EM、堆或整机RAM总量。
  OPEN2720B/构造2880B所选路径不变；native publication144B、含channel224B，
  copy160B/含channel240B，比前轮各+64B（参数传递/驻留）。ROM/间接/ISR/context仍不含，
  未借用旧硬件3192B峰或98～107us区间为本候选背书。

本阶段没有新烧录/复位；上一轮G305/T301设备镜像仍为d4ec3f5d的`ea63bc20…`/`f9d6b193…`。
其中交换轮RX错误7/9、补零7/8和原FAIL继续保留，本次分析没有修复或洗掉它们。
源码/工具/文档commit与原始输出索引收据：`artifacts/ws63-audio/tx-collection-group-evidence-20261104-r1/`。

```sh
python3 tools/ws63_audio/audit_service.py NEW --tx-collection artifacts/ws63-audio/SAVED_NORMAL_RUN
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p test_tx_acceptance_evidence.py
python3 tools/ws63_audio/stack_audit.py BUILD artifacts/ws63-audio/NEW_STACK
```

工具均离线，无设备操作；新目录保存原始哈希/命令/源快照。下一步须把真正的SDU收集器
接到该执行原语，以同一接受事务联动A/R、源相位、r1和绝对wake；再做角色交换正式回调、
内容/期限/资源验证，之后才有生产planner的SERVICE/资源证据。AUTO/正常切换及M0～M5未完成。
