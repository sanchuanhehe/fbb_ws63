# 原生RX发布后的任务唤醒

2026-11-05，前序918c6dd3。纳入完整执行预算／PCM goal，未完成生产AUTO或M0～M5。
3322／3372完整PHY／排表结构仍按既有30输入／24输出引用；本项处理本机实际Host
服务依赖，不重复几何，也不移植参考偏移或优先级。

## 缺口与改动

原`receive_descriptor`完成ISR有界复制、发布queue和释放描述符后没有独立通知Host。
只能等待TX退休、timer、其它控制事件或一个kernel tick的fallback；source停止而RX
尚未关闭时尤其不能依赖下一个source timer。旧late push仍是证据线索，不预断全因。

新增`ws63_native_work_notify_receive`复用现有永久存储、单waiter的LiteOS event：

- 仅成功完整复制并发布record时置published；先释放本次有效描述符、更新released，再
  设置event／dirty。容量／地址／长度／MIC状态／owner检查保持。
- invalid、overflow、copy失败、stale／stop与quarantine路径均不通知；普通未拥有连接
  原厂fallback保持。已有record仍带parent／stream epoch，旧事件不能伪造新会话载荷。
- IRQ只设置event，没有fsm enqueue、堆分配、应用回调或新timer；实际Host enqueue仍
  由原bridge任务，callback仍由既有任务poll执行。EventWrite合并不等于每次独立post。
- 停止禁用signal后通知为no-op，静态event不会释放；已发出的bit不携带借用buffer指针。
  正常STOP／回调静止／资源退休依旧必须完成，不用通知代替交付或释放。

这是正式组件的RX事件供给修复，不新增无线能力或扩大原生模式；无新CLI开关。
构建清单`pcm_rx_notification_audit`与链接实际call-site核查固定此实现版本。
诊断对照本轮关闭未证明G有效的due-service候选，其源码／固件／失败证据保留；
与cdef2973 relay-only对照具有相同RF、源相位、A8/R6、2ms期限、priority和60ms缓存。

独立`RX_WAKE signals`是启动以来的queue发布通知数。旧`TX_WAKE`格式保持，signals
总账额外加RX通知，不能把RX当成TX完成或credit。通知数与RX_NATIVE queued核对，
不与正式应用received混同。缺行、重复、错误数／IRQ、双方版本不一致均拒绝新证据。
RX_WAKE缺席的历史报告保持旧语义，不能用新公式重写旧结果。

## 软件验证

- host-rx-notify-20261105-r3／pool-r3，211/211及212/212 ASan＋UBSan通过。既有真实
  adapter模型在每次fake notification核对queue已发布、本次free已执行及released已更新；
  同时覆盖overflow／长度／安全／stop／stale／copy失败、native fallback、ISR无应用回调。
  work模型核对ISR不enqueue、独立RX计数、合并、pending结束重发、停止和fallback。
- 274证据工具／11栈工具通过。7个历史runtime报告除tool SHA外一致，包含原先的FAIL。
  新通知ledger不提升UNCONFIRMED，不放宽原内容／期限／质量验收。
- SDK node1 r4／node2 r1通过，清单430/432哈希匹配，各232 C/H与工作区一致。
  signed：f580b959602bc69a65792ebfefc82696d4d022086454ea3360980334b3500e0f、
  b6406697b4df203e12e3f33fc41ee33e12993b5d88f780a9d283f8f83d4638fe。
- 组件SRAM输入131855B／RW131827B，比relay-only增加12B统计（不是PCM buffer）；
  非SRAM代码／RO165798／165928B。OPEN2720／构造2880保持；选定
  receive_descriptor→receive notify→实际notify→signal_locked→EventWrite为176B，
  不含全部native/ROM/IRQ上下文，不能当完整峰值或将顺序copy/free分支相加。
- 保留r1／r2 Host失败：fixture最初误将原厂fallback的free总数等同本组件released；
  改为本次free时的queue／released快照，严格核对先后，没有修改生产释放逻辑。
  保留SDK前3次静态审计拒绝：同名SDK static、地址前导零和GCC局部free trampoline。
  现在按实际目标地址选择callee，并严格证明两条ra caller进入`mv a0,sN; tail free`，
  反例仍拒绝，不按名字选方便函数或略过未知路径。

软件提交时尚未烧录本修复。IRQ EventWrite及额外post成本未硬件定界；不能假定其它
notify的2～22us就是本入口上界，也不能承诺修好priority0干扰或全部G r1迟到。
完整命令、冻结源码、原失败、构建和日志见
`artifacts/ws63-audio/rx-notify-evidence-20261105-r1/`。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test_*evidence.py'
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy PHY_JSON > NEW_REPORT
```

构建沿用完整relay-only命令（不加due-service）。build及离线工具不操作设备；
serial_flash／control_campaign明确烧录／复位。下一步提交后两映射短测，分别报告发布
通知、Host阶段、正式RX、消费／补零、r1、源job与停止资源，不因ledger相等宣称质量。
随后继续整个Host干扰／父相位与任务期限、native坏包、跨组FT/credit、多SDU和实际
业务初选／正常更新；5ms/stereo／30ms、安全恢复、普通SLE、长测与M0～M5保持未完成。

## be5905fc 两映射及重复硬件

实际仍为1440B/10ms单声道、每向100 SDU/s、14/13、A8/R6和60ms缓存，due-service关闭。
run前缀`control-rx-notify-`，下面轮次对应g301-20261105-r1、g305-20261105-r1/r2。
各源3s，观察45.194609815／45.198849765／45.179967442s；不是长测或stereo5ms。

| 实际映射／轮次 | 发布＝通知 G/T | 正式RX G/T | 有效消费 G/T | 补零 G/T | native错误描述符 G/T | r1 dispatch迟到 G/T | late push G/T |
|---|---|---|---|---|---|---|---|
| G301/T305 r1 | 303/300 | 295/300 | 289/295 | 5/0 | 1/0 | 5/0 | 0/0 |
| G305/T301 r1 | 301/296 | 292/296 | 286/291 | 8/4 | 3/4 | 5/0 | 0/0 |
| G305/T301 r2 | 303/300 | 298/300 | 292/295 | 1/0 | 0/0 | 1/0 | 0/0 |

共1803次成功queue发布有1803次独立RX signal，总signal与TX退休、submit、deadline、
control、RX分项严格对账。通知不是应用帧：原生prestart／epoch／STOP及timed丢弃
依旧生效。队列发布后的独立任务供给已真实执行；三轮late push未复现，不据短样本
宣称所有负载下已根除，更不将raw RX当正式交付。

1811源attempt（G300/300/300，T304/304/303）全部对账，source job最高2473us、
overrun0。六端正式有效内容bad／duplicate／reorder／公开overflow0，各4份CRC见证
独立符合PCM模式；有效callback字节和消费字节另存各PHY JSON，不以补零作成功。
G的layered复合判据仍失败，原control aggregate对1440仍FAIL，TX UNCONFIRMED不变。
native错误描述符含空／非业务帧，不能直接与dispatch丢弃相加当作业务丢包率。

正常STOP/RELEASE均正式result0、TERM/ACK配对；TX submitted/programmed/returned/
collected分别300/304、300/304、300/303相等。所列native、TXPD、buffer、queue及公开
pool最终0、credit2；Host峰最高3620/8192、无越界。不是1000次启停／软件无复位重启、
异常回收／安全负面／普通SLE完整回归。动态堆／整个Host queue峰值仍未认证。

复制后采样至first Host dequeue的单个同板前缀分别932/630、843/648、892/663us；
包含元数据／发布／free／ISR尾部和排队，不是纯queue等待、应用交付或端到端时延，
也不是未来上界。未做两端外部GPIO校准，physical_bound_verified=false保持；
不能将两端TCXO直接相减或判定30ms／100ms指标通过。

两物理G都仍有r1失败，first4 raw中fire priority多为31，另有5，并非总是priority0。
停流后读到的Swt_Task身份只解释task1，不证明全部等待由它造成；详
[relay-service-budget.md](relay-service-budget.md)的108B内核布局及阻塞FSM入口。
G的5次失败只存4条、omitted1仍保留；T的failure seen0明确未触发，不计错误分支通过。

冻结日志／报告／签名哈希／命令／代码／停流只读证据见
`artifacts/ws63-audio/rx-notify-hardware-evidence-20261105-r1/`。当前G305/T301正常静止。
下一执行候选应优先验证同一正常通道服务在Host入口、批量控制poll之前按due优先处理，
继续保持父链／同步／安全／STOP和代次检查；不能把原FSM mutex/动态扩展入口搬进ISR。
之后将完整Host响应／IRQ／FIFO及跨组资源预算接到业务planner和正常更新事务，
不把修好RX事件供给当作3322／3372同等完整预算、5ms/stereo或AUTO完成。
