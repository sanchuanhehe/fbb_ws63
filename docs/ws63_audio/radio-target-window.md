# G 无线交付目标到任务时间窗口

2026-11-04，基线236fbc845，ACTIVE WS63 PCM工程收集／交付执行工作包。
沿用 rx-group-identity.md 已取得的BN1/FT1计数原点证据及 radio-task-clock.md 的真实锁存。
本次建立条件时间窗口并接入真实RX的首次4条metadata；正式A/R、timed RX、AUTO及M0～M5
继续未完成。基线1440B/10ms/mono、14/13槽、60ms缓存、A=R=0保持。

## 为什么需要保留区间

实际MMIO coarse锁存发生在TCXO before／after两次读取之间；它只给出125us刻度。
其物理时刻还含未知的[0,125us)相位。`reference.observed_us`是ISR观测时间，仅作参考年龄，
不能作为对应无线事件的TCXO值，也不能取锁存前后读数的中点宣称精确映射。

`audio_radio_task_sample`将原ws63_radio_task_sample结构移入核心，平台名保留为typedef，
字段、布局及实际锁存API不变。它保存同一事务的完整ACB参考、local tick、G投影及前后TCXO。

`audio_radio_task_project`接收实际sample、所属generation、当前时间及G域target：

1. 核对sample前后顺序、宽度≤1000us、年龄≤100ms；按原radio API核对参考和精确投影。
2. 算带fine及30bit回绕的有符号Δ=target−sample.remote；目标距离受显式≤1s策略限制。
3. 以整个粗时钟相位建模：nominal区间为 `[before+Δ−125, after+Δ]`。
4. 显式模型扩展M=ceil((abs(Δ)+125)×rate_error_ppm/1e6)+association_error_us+read_error_us。
   最终区间为 `[before+Δ−125−M, after+Δ+M]`，不取假定中点。
5. 校验所有加减、区间、代次、精确映射与边界；失败不修改out，无分配／设备／回调。

rate_error_ppm的定义是“每radio-us对应TCXO-us的相对斜率误差”，不是未换算的晶振标称ppm。
association和read输入均已换算成TCXO域us；调用者负责其证据。该API只做条件算术，
不生成CALIBRATED、SERVICE或native admission证明。

## 实际调用与当前误差能力

`ws63_service_channel.c::receive_identity`沿用所属Host、stream与OPEN身份，首次4次：

- 保留原rx()入口TCXO观察，调用真实ws63_native_llcp_task_clock取得新的原子锁存事务。
- 以该样本自己的完整ACB参考及接受IND推导的G域delivery目标做转换。
- 捕获失败／窗口错误单独保存，原LOCAL交付、标准PCM、序号、截止、credit及所有权不变。
- 达到4条后不再为此锁存；无额外PCM缓存、不逐帧打印。media实际静止后统一输出。

新行：RX_TASK_CAPTURE／RX_TASK_REFERENCE／RX_TASK_WINDOW，关联slot、native generation、
OPEN epoch与已有RX_IDENTITY中的stream generation、group／SDU和delivery。
参考owner来自被保留的实际reference.generation，不能用报告方代次替代。

当前设备模型明确为offset-only：horizon=1s、rate=0、association=0、read=1us。
read1us只是名义整数TCXO端点量化允许；rate／association0明确表示未扩展的名义模型，
**不表示物理误差为零或已经验证**。输出bound_verified=0，观察器physical_bound_verified=false。
本机未来时钟速率、G/T关联误差、寄存器时间戳物理意义仍需要证据和外部交叉测量。

当前A=R=0，delivery往往在收到PCM之前；得到其历史任务时间窗口不等于按r1执行。
正式timed RX仍未启用，也没有据本次算术放开非零A/R。下一步必须带入有依据的误差策略，
绑定实际MAC SDU接入t0、TX收集、RX r1和绝对wake，并处理失步、旧映射及代次取消。

## 测试与观察器

新增820组独立有理数物理包含性向量，逐一枚举0..125us相位、采样前后端点、正负斜率误差、
两角色、过去／未来、G／local回绕。以模拟真实目标时刻的有理数上下界验证区间包含性，
不照抄C的ceil运算当预期值。另测generation、过期、坏参考／投影、精确±1s及邻界、
TCXO下溢／上溢、失败out不变。真实service模型验证成功窗口、捕获失败仍LOCAL交付、
非法ordinal不锁存、满4条后不再锁存及既有STOP／失步回收。

`pcm_rx_task_window_audit`必须两端显式一致，并要求原RX identity和实际task-clock审计。
旧manifest不要求新行。独立观察器从真实接受的56B wire取目标，以每条新捕获自己的
参考重新推导radio投影、Δ、前后窗口，核对owner、freshness、原始端点及明确未验证的模型。
缺失／重复／旧owner／假称calibrated或bound_verified／改误差参数／错误目标窗口均拒绝。
输出的host_minus_target_window仅描述当前设备内的条件转换；不命名为E2E时延。

```
python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
python3 -m unittest discover -s tools/ws63_audio -p test_rx_identity_evidence.py
python3 tools/ws63_audio/stack_audit.py BUILD NEW_OUT
python3 tools/ws63_audio/phy_evidence.py SAVED_RUN > NEW_RESULT.json
```

正式工具说明见tools/ws63_audio/README.txt；离线测试／观察无设备修改，普通构建／烧录／
campaign副作用保持。原始输出与复现命令见
`artifacts/ws63-audio/radio-target-window-evidence-20261104-r1/`。
静态模型、构建、实际两板及外部时延分别验收；未通过项目保持未完成。

## 软件里程碑（提交时尚未烧录）

- `host-radio-target-20261104-r3`194/194、大池对应r3 195/195 ASan+UBSan通过。
  r1/r2亦通过，r3增加真实consumer成功窗口／4条上限／捕获失败不阻断LOCAL的断言。
- 相关工具129项通过，原radio-task-clock与rx-identity两组共4份完整JSON重放相同。
- 两SDK `build-radio-target-node1-20261104-r1`／node2-r1清单426/426、402/402一致，
  每端128份生产C/H与工作区匹配。link审计核对真实RX→task_clock及RX→task_project边。
- signed SHA node1为`7705b0efe824b896c3a06b6a4ccfaebdbb107072646f05e3def622ac7f506ec4`，
  node2为`588ca9e92810f289f811e2e4bb4547dbe290229d4dd1fa2e18b49a114b8b58fe`。
- 组件SRAM输入125236B／RW125222B，较前序+480B，全部是4份固定metadata；无新增PCM槽。
  两端非SRAM代码／RO150620／150750B；排除厂商对象、padding、堆、任务栈及Controller EM。
- OPEN2720／构造2880B保持；选定RX arithmetic528、G投影512、task capture480、target
  conversion464B为独立分支；quiet report尾调用80B。不是全任务峰值，未知ROM／间接分发／
  IRQ保存仍排除，分支不得相加。

软件索引 `artifacts/ws63-audio/radio-target-window-evidence-20261104-r1/index.json` 保存精确
源／工具／命令、host日志、ELF/map/signed及独立审计。接着在同参数两板及交换物理角色，
核对实际target窗口／原生及正式PCM／正常停止资源；没有由模型给物理误差或时延认证。
