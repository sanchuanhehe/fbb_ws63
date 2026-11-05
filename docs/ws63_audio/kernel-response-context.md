# 共享 Host 响应预算：被打断任务与定时器头快照

2026-11-05，起点 `4466d0bc9c3fc4efc149f97332212a10aecf5501`，goal ACTIVE。
这是 P0/P1 服务预算的隔离诊断，不替代业务初选、正常参数更新或 M0～M5 验收。
上一轮实际业务预算/PCM结果见 [host-business-review.md](host-business-review.md)。

## 问题与已有证据

491820ae 两映射 G 端有三次 r1 dispatch 超过原2ms期限，精确fire→enqueue为
1567/1553/1507us，enqueue→Host122/113/114us，Host→failure216/232/214us。
采到 interrupted priority0；这不证明SWT中某个callback运行了整个等待区间。
此前8ab0bf71现场还包含task18/priority5、enqueue→Host1098us，不能把所有失败只归于SWT。
没有提高优先级、扩大credit/缓存/期限或更改14/13槽来掩盖这段未知响应预算。

## 版本受控接入

仅显式 `--pcm-kernel-context` / `WS63_AUDIO_PCM_KERNEL_CONTEXT=1` 启用，要求既有
relay/r1/source审核链；默认关闭。原已通过候选及原始失败不覆盖。
`expired()` 在真实deadline firing读取当前tid/priority后，以两次TCXO夹住
`ws63_kernel_context_read()`，原event通知及任务enqueue流程保持。
额外耗时明确包含在后续fire→notify/relay区间，不把仪器成本隐去。

| D/I：当前真实链接指令/对象 | 读取约束 | 仍不能推出 |
|---|---|---|
| OsTaskEntry：stride108、entry+24；LOS_CurTaskIDGet从g_newTask取tid+20；priority+6/state+4 | g_osTaskCBArray与g_taskMaxNum范围、current指针、tid/priority和非unused状态一致；入口地址原样记录 | 入口不等于当前PC；不能由任务名/旧映射猜测其它固件现场 |
| g_percpu48B，head/tail为+16/+18，free+20，buf+24；SWT循环在callback返回后才推进head | 仅实际entry等于当前ELF OsSwtmrTask才看ring；head/tail<16、free<16、buf在SRAM | head可能在callback前后，不等于完整callback运行区间或根因 |
| g_osSwtmrCBArray指向16×36B静态池；CB in_process+15，timer_id+16，interval+20，expiry+24，handler+32 | 指针在池范围并对齐到节点、ID低4位等于index、in_process非0；不读取argument+28指向内容 | 参数单位、handler完整时长及响应上界仍需其它证据 |

读取为常数次load/check、固定输出，IRQ不遍历任务/队列，不分配，不打印，不enqueue，
不调用被观测handler，不解引用名字或callback参数。满ring的free=0/head==tail合法，
空ring是free=16；两者不混淆。未知/不匹配入口或布局明确只留下较低级flags，不推测身份。
flags1=task匹配，2=SWT入口，4=非空合法ring，8=池内合法CB，16=见到非零偶地址handler。
16不是执行安全证明；离线按**该固件**可执行ELF section/FUNC符号解释地址，未包含的ROM
地址保留unresolved。匹配地址也不证明它造成整段延迟。

`ws63_native_deadline_snapshot`将此元数据与实际fire token/generation一同冻结，既有
first4失败记录在正常静止后的 `r1_failure_report` 输出 `R1_KERNEL_CONTEXT`。
只按相同slot、代次、fire token及原timer/notify时刻相关；不拿相邻timer猜某帧。
`matches_rx_due`复用旧独立R1证据，最新timer与该RX due不一致时仍为false。
没有失败时报告未触发，不把缺失scope/记录当成零失败通过。

## 软件验证与复现

- 默认216/216、大池217/217 ASan+UBSan通过。真实读取模型使用进程独占低地址RAM映射，
  测空/满ring、错误任务/priority/id、越界/错位/不在池内CB、未在处理中节点、未知入口
  和不合法handler。另用deadline原代码验证实际IRQ顺序与任务snapshot复制。它不是设备映射。
- 288项evidence工具、36项profile、11项stack测试通过；新增kernel验证器7项counterexample，
  加旧relay的显式3/5时钟区别。旧诊断未增加字段时保留原逻辑，v1需两端明确同版和relay链。
- 两端SDK `build-kernel-context-node1-20261105-r1` / `...node2...` 成功，各238个C/H与
  工作区逐字节一致，505/445项manifest完整性匹配。实际ELF的17项审核通过：严格FUNC边界，
  对象大小，literal全局地址装载，108/36 stride及字段偏移，head推进在间接callback之后，
  expired真实调用reader，reader没有间接调用/分配/打印/队列/priority或timer修改。
  审核失败会拒绝构建结果；不是只相信本地头文件的sizeof。
- signed SHA-256：node1 `da36209b39d0c038c4ba4c725e5ef88917e34fecb1407829823814d3b0aa8400`；
  node2 `d7b99237b96c07722333b5e267a60b1e80f713a674cf84ae025860cd5a1bedf5`。
- 音频组件SRAM输入140127B、可写140099B，较491820ae增加360B；不是全机RAM、堆、栈
  或Controller EM预算。node1非SRAM代码/只读177368B。selected IRQ reader前沿48B
  （expired32＋reader16），不含driver入口、ROM和上下文保存，不能与共享Host路径机械相加。
- 保留失败：首轮集成模型漏依赖宏而拒绝编译，补全与既有R1相同的依赖，没有关闭guard。
  r2/r3低地址fixture因非PIE ASan自身BSS占用所需地址而失败；改为显式PIE，继续使用
  MAP_FIXED_NOREPLACE，没有覆盖现有映射或关闭sanitizer。正式RV32读取逻辑未扩大RAM范围。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p test_kernel_context_evidence.py
# 在既有明确relay/3s基线构建命令上追加 --pcm-kernel-context；设备步骤单独执行
python3 tools/ws63_audio/kernel_context_evidence.py RUN
```

工具只读retained campaign、UART和精确ELF/asm，输出JSON，没有设备操作。
软件源码/命令/失败/两SDK/静态报告索引：`artifacts/ws63-audio/kernel-context-evidence-20261105-r1/`，
receipt记录本地源码commit。软件提交时硬件尚未执行；随后再记录两板实际捕获耗时、
现场入口/handler、PCM和资源结果，不能将本节模型/构建当作硬件修复通过。
完整服务响应界、干扰消除、跨组资源/多SDU、真实初选/切换、目标PCM及原验收仍未完成。
