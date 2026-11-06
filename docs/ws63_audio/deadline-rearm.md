# 绝对期限替换：在安全停止后刷新相对等待

2026-11-07，接续db35545a。完整goal ACTIVE，M0～M5和已批准的低时延/AUTO业务目标
均未完成。本阶段接续host-post-history.md，修复一个独立的本地计时偏移；不将其当成
该轮1413us timer迟到、旧3.5～4ms Host区间或native RX错误的已证实根因。

## 证据与缺陷

`ws63_native_deadline_at`接收本端TCXO域的绝对due：原实现在停止旧native arm之前读now，
计算wait=due−now，再调用stop/start。即使stop返回成功，其非零执行时间也被额外加到新
相对等待中。r1/due未被显式移动，但实际装载参考点已晚于用于计算wait的采样点。

本机ROM固定SHA256：22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db。
复用audit_timer.py而不重建审计器：timer-rearm-baseline-20261107-r1检查实际ON node2
镜像的packed CMP/remap，仍将ROM0x10a2e4映射到本机timer_update_timers_time_patch。
该patch只更新正在运行的槽；不能拿通用driver/timer.c的其它布局直接推定当前ABI。
原始ROM uapi_timer_start 0x10a816接收32bit微秒，保存callback/data后经过共享timer选择、
HAL间接配置/启动；uapi_timer_stop 0x10a8da清run/duration/callback/data。它没有通用
源码中的扫描分支；本次不访问这些私有槽、不修改ROM/原库/共享timer初始化或IRQ优先级。
这些静态指令证明调用/布局，不给硬件执行时长或完整ISR服务上界。

新增正式test_native_deadline.c夹具在人为stop中推进500us。旧实现仍安装10000us，
安装参考已是1000500us，而原绝对due为1010000us，故模型期限多出500us。
这500us是判别注入，不是实测stop耗时。host-deadline-rearm-before-20261107-r1保留
278项中的5项失败：原生基本/timing/relay/R1/kernel-context编译路径均在同一回归断言失败，
其余273项通过。原生产C、副本、JUnit/日志保留；不是先改验收器使旧实现通过。

## 修复与所有权

- 先检查原请求范围；无效远期due仍返回ARGUMENT，不停止已有有效arm。
- 同一绝对due且仍armed时沿用原arm，不能因无关唤醒重复延迟。
- 替换时保持原IRQ排除/单Host所有者；stop失败保持原故障及引用保留语义。
- stop成功后明确记录旧arm不再活动，再fresh读TCXO，重新计算同一个绝对due的wait。
  now已越过due时仍按原50us最小等待，不arm0、不自旋或在ISR运行应用逻辑。
  新采样单调前进时剩余wait不会大于之前已验证值；不引入新的容量放宽。
- 新采样0/倒退时不发布新token/arm，关闭本次准入并报DATA/sticky fault；固定boot lease
  保留。旧回调仍被active/armed/token门控，不借一次安全stop伪报整个会话恢复。
- 原armed_us继续表示**stop/start前请求采样**，不是安装完成时刻；原快照版本、失败
  原因、timer→relay→Host分段及旧日志解释不变。本修复增加一次替换时读钟，非零开销。

没有改变协议r1/A/R/FT/G/P、无线时隙、原2ms cutoff、v3剩余播放预算、绝对播放轴、
60ms接收目标、PCM载荷、池/credit或默认任务/IRQ优先级。初次安装及同due无额外读钟。
start函数内部、共享timer回调、IRQ等待、Host派发及消费仍有未证明预算；不能将本地
重新计时当成精确安装、物理clock界或端到端100ms/30ms保证。

## 验证与接续

修复后host-deadline-rearm-after-20261107-r1默认278/278、pool-r1为279/279，ASan+UBSan
通过。沿用既有LSan环境限制。覆盖500us重算、same-due不重启、超最大范围不取消旧臂、
stop期间越过due的50us修正、fresh clock0故障不启动/不通知/保留lease，以及旧token、
取消、停止失败、跨代次和1000次**模型**循环。不是硬件1000次启停验收。
deadline-rearm-tools-20261107-r1.log为55项相关工具回归，原判断和旧失败不改写。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_timer_audit test_wake_budget_evidence test_host_history_evidence test_kernel_context_evidence
python3 tools/ws63_audio/audit_timer.py artifacts/ws63-audio/BUILD NEW_TIMER_AUDIT
python3 tools/ws63_audio/stack_audit.py artifacts/ws63-audio/BUILD artifacts/ws63-audio/NEW_STACK
```

以上均不操作设备。SDK复用host-history ON的完整argv，只改输出名，两端串行。构建及
最终源/ELF/预算结果另记在本阶段evidence proof中；软件提交前不新烧录/复位。
下一步两角色硬件对照（每板实际源跨度另记）、正式回调/消费/超差分账、正常停止及
credit/资源账；timer原始迟到和旧长post保持未解决，不能因模型修正直接签Host保证给planner。
再继续异常回收/自动恢复、正常协商更新和业务初选，原M0～M5验收不收缩。

最终软件证据：

- 两个build-deadline-rearm-node{1,2}-20261107-r1均完成，实际完整argv/cwd保存在
  driver-command.json。两模型、两SDK共280份C/H/CMake逐字节一致。
- node1 signed SHA256：2685af461c0f178b2f3fb6e5912473221bb7cc9b890fbc372c6eadc5ac893131；
  node2：1ba6d9a449369ce6d6d7829302a1bbf58ffb3eb4cab7d7508b050d8b0a335bf4。
- timer-deadline-rearm-node{1,2}-20261107-r1实际ROM/packed patch及新增`--absolute-rearm`
  审核通过；限定实际FUNC范围中的两次读钟、stop与start调用点顺序。它不是完整CFG或
  必达性证明，语义和所有权由C模型覆盖。旧ON node2镜像的新审核exit1，原记录保留。
  新工具在SDK结束后新增，单独记录其源码/命令哈希；不声称SDK原工具快照包含该新审核。
- 初始55项工具回归保留；加入相邻函数/数据不能补缺失调用、旧单采样/错顺序、缺失/
  重复/数据符号反例后，deadline-rearm-tools-20261107-r2.log最终57项通过。
- 两端组件SRAM输入159879B/RW159851B，与history ON不变。代码/RO211663/211801B，
  各增80B；不混作RAM。所选OPEN2752B、deadline_at32B、expired32B、snapshot48B，
  不含完整厂商/ROM/间接调用/IRQ/context，不是8KiB Host任务完整峰值证明。

源码、负例、模型、正式审计器和原始工具/SDK/栈输出、proof/哈希索引与提交receipt在
artifacts/ws63-audio/deadline-rearm-evidence-20261107-r1；原始数据不入Git。
复现新增审核：`python3 tools/ws63_audio/audit_timer.py BUILD NEW --absolute-rearm`，
旧镜像预期拒绝，原不带该选项的历史审核不变。软件提交时设备仍6f7ac2d6 G305/T301
正常静止，尚未新部署；后续硬件结果单独记录。

## 21314125 两角色正常 PCM 回归及未覆盖分支

依次G301/T305、G305/T301，四次应用区烧录/nRESET exit0，image/package哈希匹配软件
清单，未独立回读Flash。原1440B/10ms加密候选、原r1/2ms/60ms、优先级及TX flush OFF
不变；未测320B基线或stereo5ms，不扩大能力声明。完整观察100.036654/100.179776秒。

| 轮次/接收端 | 本板源实际首末跨度us | 正式RX | sink返回 | 补零 | native错 | Host迟派发 | late push | APP超2ms | Host峰B |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| G301/301 | 59989031 | 5928 | 5923 | 71 | 69 | 1 | 2 | 45 | 3828 |
| G301/305 | 60018344 | 5944 | 5940 | 56 | 56 | 25 | 0 | 325 | 3620 |
| G305/305 | 59989729 | 5926 | 5921 | 74 | 74 | 1 | 0 | 49 | 3448 |
| G305/301 | 60029115 | 5937 | 5933 | 63 | 63 | 0 | 0 | 50 | 4020 |

源配置60秒，上表为真实生成完成首末跨度，不是完整观察窗口，不能据此单独证明其间
每一周期无间断。正式23735=实际consume返回23717+STOP取消18，过期后退出0。
27个v3保留迟派发帧全部正式交付并consume返回；4个固定时间样本按owner/seq关联。
协议超差不消失，补零264不算成功；native错误262和late push2仍分别计数，不推成同一
无线丢包集合。APP超cutoff469与周期决策Host迟27的边界不同，原计数/判据全部保留。

公开TX24007=native提交/装载/安全退休/Host取回，均UNCONFIRMED；本轮没有公开接受但
未下交的退出，不抹去历史CLOCK STALE等问题。四端正式内容bad/重复/乱序/队列overflow/
ISR应用回调计数0。TERM/ACK及正常STOP/RELEASE后公开/原生池、关联/在途/DONE、
队列、TXPD/buffer均0、credit2。Host size8192/overflow0，最高4020B，仅当前正常路径。
原control/runtime-budget仍FAIL/exit1，不能写成M0～M5或99.9%期限交付验收通过。

### 定时器新分支没有在这些正常流中触发

四端DEADLINE arms=fired分别12105/15110/12197/12375；**cancelled均0**，stale/errors/
early均0，结束active/armed0。fixed boot lease仍allocated1是原设计，不当成会话泄漏。
因此本轮**只验证新镜像的正常流未破坏所列行为，未执行stop→fresh-read→replace分支**。
该分支仍只有旧负例/修复模型和实际ELF调用点证据；需要受控硬件替换或自然出现
cancelled>0且身份匹配的后续记录。不得拿本轮normal PCM来冒充新分支硬件通过。

fire相对本地due最大1535/1983/1544/1561us，未校准也非未来上界。与前轮的差别不是
受控性能因果证据；仍无法解释旧timer/Host等待/native错误，不能签Host/clock proof给AUTO。
本轮没有新LA波形、物理误差界、异常回收/自动恢复/安全负面/SLE/长测结果。

### 同post历史与内核区间提供的新定位

29次周期失败=27次完整Host迟派发+2次准入迟到，保留8个failure现场，T305另21次因原
4槽容量遗漏（仍计总数）。8份marker完整，无截短/错误；不是全部29次详细现场。
复用正式kernel `_selected_phase`，精确同owner/slot/epoch/ordinal/post，将原pre-switch
记录投影至每个marker区间；不外推到ring以前，IRQ/context/observer成本仍包含。

| 角色/失败组 | 较长marker区间/us | kernel覆盖 | Host15被选中us | BT6被选中us | 其他可见/未知us |
|---|---:|---|---:|---:|---|
| G301/4455，准入迟到 | channel-native-poll779 | FULL | 650 | 129 | 0 |
| G301/5615，准入迟到 | channel-native-poll774 | FULL | 646 | 128 | 0 |
| G301/5844 | public-core1742 | FULL | 1397 | 345 | 0 |
| T305/2984 | public-core2511 | PARTIAL | 204 | 275 | FRW16:979、task18:717、task19:115、未知221 |
| T305/3544 | properties2081 | FULL | 81 | 401 | SWT1:112、FRW16:1360、task19:127 |
| G305/4736 | channel-periodic-poll1559 | FULL | 1237 | 322 | 0 |

这区分同名Host调用跨度和被抢占区间，不是纯CPU或callee耗时。T305 post9572总入口→
失败3544us、post11315为2680us；前者public跨度绝大部分可见时间不是Host被选中。
G端保留了Host被选中较长的独立样本，仍包含IRQ；不能借此认定纯PCM校验计算根因。
其余两个T305现场在entry-held-due分别313/320us，全部分区/未知前缀见frontier。

RX错误签名完整：8001:103/8008:147/a000:11/a006:1，无spill/saturated/missing-DONE。
位含义及实际坏帧发送者UNKNOWN，不能从这些签名推出CRC/MIC或TX flush。

原始control-deadline-rearm-{g301,g305}-20261107-r1及同名phy/runtime/kernel/selected-timing
全部保留。deadline-rearm-hardware-summary-20261107-r1.json、frontier与hardware-evidence
冻结逐端账、输入哈希、命令/源码/固件及独立结果。一次临时projection脚本缺import路径的
失败副本及真实stderr单独保存，补入口后复用正式工具；原raw/正式判据未修改。

接续优先级：新替换分支保持“硬件未覆盖”，不阻塞协议主线。继续将已有timed交付/播放轴
接入正常软件启停和异常代次过渡（当前builder仍隔离restart/recovery），确保旧在途资源
与序号不污染新会话；再正常更新/业务初选。Host/radio错误继续独立定位。旧priority A/B/A
已有有限证据，不盲重复/提升默认。原M0～M5、物理时延/恢复/安全/SLE/长测和最终业务
目标继续ACTIVE，不以局部计时修复缩小交付范围。
