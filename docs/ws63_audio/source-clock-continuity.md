# 源周期与已投影无线组的连续性

2026-11-20，接 `082c4b3fe` publication 实板结论；goal ACTIVE。本项不替代
标准封装、正式 PCM、正常更新、AUTO、高格式低时延及 M0～M5 验收。

## 已核实的边界

- `9f868d411` 引入的 collection `setup=1000us` 是本地装载工程保护量，非标准容差。
  当前不缩减。publication A1 的同 ticket 有界样本，T301 原生 programmed 时刻相对
  条件 group 窗口约 -888..-612us，G305 约 -805..-586us；该时刻已经在原生生产函数
  返回之后，不能据此把保护量改成500us，也不是 RF 发送时刻或物理误差界。
  原始输入：`artifacts/ws63-audio/control-publish-atomic-01-a-g305-20261120-r2/`，
  `TX_STARTUP` 与同 ticket `SERVICE_T_CAPTURE/REFERENCE/WINDOW`，原 FAIL 不变。
- 当前源只在 START 对齐一次，后续用源 ordinal×10000us 的绝对 TCXO 轴。
  不把“相对 delay 累积”作为未经证实的根因；当前已是绝对轴。
- 原生 producer 记录的 CPU 时刻与之后读出的 live SED counter 不保证属于同一事件。
  `evt_task_gle_iob_get_base()` 读取 SED TX base 字段，不可将其与旧 producer_us
  拼成一个新的校准样本。现有 producer age 的有效性检查保留。
- 条件 offset-only 投影、参考更新、远端相位与 TCXO 轴之间是否发生足以影响装载的
  变化，仍需本轮实板观测。不能把它预先命名为物理漂移。

## 唯一观测责任层与算法

`ws63_service_timing_origin()` 留下已经成功投影的首组窗口；
`ws63_service_timing_submit()` 在完整 SDU 被分配组身份之后、原迟到判断之前，
将已有 `choice`、本次真实 `clock`、receipt、生成和 observed 时刻交给 owner-local
`source_clock_observe()`。不再次取钟、不再投影、不创建任务/定时器/PCM 队列。

`audio_iob_collect_compare()` 只比较已有投影：

```
whole_ticks = (current_counter - origin_counter) * group_ticks
phase_ticks = signed30(current_tick - origin_tick - whole_ticks)
expected_window = origin_window + (whole_ticks + phase_ticks) * 125us
residual = [current.earliest - expected.latest,
            current.latest - expected.earliest]
```

小于一个组的正常 remote phase 变化单列，不能当漂移。整组相位不明、counter 倒退、
parent/stream/周期改变、溢出均只记诊断失败，不改变原始提交结果。39bit counter 与
30bit tick 回绕明确分开；该计算不以邻近脉冲或本地 ticket 推断对端身份。

固定三份标量记录分别为 residual 下界最小、上界最大、最后一次；允许同一个点重复，
`distinct/omitted` 明确报告未保留轨迹，不宣称完整逐帧日志。attempts=compared+failed，
计数饱和显式失败。仅保留最后一次 source stream，与既有 timing 报告范围一致。
结构静态限制768B以内，不存 PCM、不增加 native credit。观测自身有复制和整数运算
开销，真实 wall time 包含它；不能称无扰动。

所有输出复用资源退休后的任务出口：`SOURCE_CLOCK_SCOPE/BASE/POINT/SAMPLE`。
`physical_bound=0`，不在 ISR 打印或执行应用逻辑；旧业务头、长度、标准 BODY3、MIC4、
align4/EM 重叠保护/原地址恢复/安全退休/UNCONFIRMED 契约均不改变。

## 重现与分层验证

- 主机命令与逐次失败日志：`artifacts/ws63-audio/source-clock-software-20261120-r*/`。
  r1 新 owner 测试遗漏 planner 链接；r2/r3 测试发送到早于其起点的组，触发真实 STALE。
  修正夹具选择实际起点，不放宽生产比较或准入。最终结果待本节后续追加。
- 正式工具 `tools/ws63_audio/source_clock_evidence.py` 独立复算 phase/residual 及原始
  task/reference 投影，检查 typed manifest、owner、计数、极值/末次快照和遗漏范围。
  `linked()` 只检查最终 ELF 的有尺寸 FUNC 和选定调用边，非完整 CFG/WCET 证明。
- 固定实板配方 `tools/ws63_audio/configs/pcm-source-clock-diag.json` 复用
  `pcm-rx-pair-diag.json` 的全部实际构建参数。两角色各一轮、每端两段名义3s，
  40s只是观察窗口，0重试。新 v1 观测隐含于现有 PSK4M relay 隔离构建，无新策略开关。
- 先完成必要 C/工具/旧证据回放，冻结两 SDK 后立即两板；不添加无依据软件矩阵。
  原质量、正常控制、实际读回、正常事件、STOP/reSTART/RELEASE、独立资源门槛保留。
  遇到旧引用未退休、异常/fence失败、诊断缺证据则停止，不自动复位强制回收。

无音频板 RF 或校准 E2E 证据，不能由本项或两板内容正确宣称唯一空口封装/第三方互通。

软件小里程碑：r4 的202项相关实际 C Clang ASan/UBSan 与1592工具测试通过；
四轮 publication 原 control-result 完整 JSON 用最新 observer 复算逐结构相同。
新 compare 的 typed/range 检查随后仅重跑5项对应 Python 测试通过；无硬件结论。
当前声明只是 SDK/HIL 候选就绪，下一两 SDK/两角色；原质量 FAIL 不变。

## SDK 冻结（尚未执行本轮实板时的记录）

源码 `8329542d`；两份 SDK 各75项链接审计通过，构建/完整命令/冻结摘要在
`artifacts/ws63-audio/source-clock-sdk-20261120-r1/`。
签名固件 node1 SHA256 `b46378d56dddd2bf114b6d3c25dcd14cf77f665a160892ac5299b23e87d7dba7`，
node2 `2c0420c515d15158b91273479bf39b128309f126ae0deb76cbf0662d159a6ad0`。
最终 ELF 证明 submit→observe→compare，无新增取钟/投影/分配/队列/应用回调调用。
observe 入口80B，compare32B；submit224B、原OPEN选择路径2912B、RX608/576B未变化。
这些是所选函数/路径，不是完整厂商/ROM/IRQ 栈上界。组件 SRAM 输入段155464B，
较旧A154800B多664B（owner-local trace），非全机内存预算。

下一立即固定两轮实板，旧装机仍 publication A T305/G301；先按该旧 ELF 与
`readiness-publish-atomic-20261120-r2/round-04.json` 的真实 flash receipt 取独立静止快照。
新候选不能用于解释旧内存。参数不动，旧资源未安静不得烧录，原质量 FAIL 继续保留。
