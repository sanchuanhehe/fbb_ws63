# 首次 acquisition 拒绝的原因快照

2026-11-13，接续1de4e639/44d142be。当前M0～M5 goal保持ACTIVE。新两轮空ISO中
G301/T305通过，交换角色时T301首事件后DATA、G305随后STATE；自动门禁停止后续
PCM/SSAP。正式首事件身份/live图相同，但首8不足，不能将该轮改判通过。原始两轮
和失败完整性103/103见native-tx-drain.md及tx-drain-hardware-evidence索引。
当前两板保持失败采集结束状态，无后续复位或烧录；没有活动SDK/实验时才修改C。

## 已知与未知

CHANNEL_MAP_FAULT只记录首个预native START拒绝。本轮stage0、counter_fault0、
T端仅一次event，不能解释sync_acquired入口中的失败。静态调用链支持该入口是
重要嫌疑，但没有本轮原始fine/instant/pending字段，不能宣称已定位某个条件。

本机libbgtp SHA017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f，
已保存evt_task_gle_iob.c.obj.asm的connection_established在+0x60～0x9c写入fine=
125-(RX+16&0x3ff)。+0x8a～0xd6按env148/49计算未来instant并调用原生future更新。
实际1de4 node2 ELF也具备这些指令；不是从Hi3322/WS53偏移或时间单位外推。
证据在abi-secure-rx-layout-20261103-r1/evt_task_gle_iob.c.obj.asm和
build-tx-drain-iso-node2-20261113-r1/linked.asm。

这提示125边界需核查，但没有证明本次故障字段为125，也不能从退休后已释放env
猜值。本里程碑不更改fine>=125、2×step、pending、40us补偿、窗口、父map/时间/
安全/资源检查；不改cache/r1/2ms/credit/slot或标准报文。

## 实现及记录契约

ws63_iob_rx_phase_stats增加一个固定36B的acquire_fault，沿原owner/generation与
retire/slot复用语义保留。只有sync_acquired第一次失败写入，没有时钟读取、分配、
printk、应用回调或成功响应。正常predicate和错误返回不变；多个条件不满足时
按位记录全部条件，不把先后短路顺序当物理根因。

| reason位 | 本地直接拒绝条件 |
|---|---|
|1|SED不存在|
|2|没有已保存调度|
|4|原生fine>=125|
|8|已有pending window|
|16|native instant与最后program事件差不等于2×step|
|32|上述前提通过但原生future update返回非零，仍映射既有RESOURCE|

记录当次原生未来调度coarse/fine/instant、最后scheduled event、env148 completed event、
窗口、step、have_schedule/pending/SED有效性及原audio_result。它们是同一板的原始
字段，不是源生成、r1、消费时刻或跨板校准时间。first failure不被后来调用改写；
零reason只表示没有记录该入口失败，不证明整个acquisition或首事件成功。

原故障退休出口在正确任务、native_retired且不再owned后增加ACQUISITION_FAULT
version1行，复用已经捕获的phase值。活动流无新增输出。start_fault和FIRST_MAP_REJECT
的原语义保持独立，stage0不能被新行伪造为stage11。新行不能用于资源授权或放行。

channel_map_evidence在存在新tag时给出独立acquisition_failure，按明确原值重算本地
拒绝条件；缺失、重复、错owner、IRQ或不一致行仍UNKNOWN，不填补first8/live图，
不改变原control-result。旧日志没有tag时结构不变，继续原FAIL/UNKNOWN。reason
解释的是软件决定，不将其称作CRC/MIC、物理错图、RF失败或已证明的硬件根因。

## 复现与待测边界

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --temporary-build --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_acquisition_evidence test_channel_map_evidence
python3 tools/ws63_audio/channel_map_evidence.py CAPTURE > NEW_REVIEW.json
```

Python3、既有CMake/Clang/SDK/binutils依赖不变；以上没有设备操作。SDK复用正常空
ISO配置，先以两份隔离镜像验证构建/栈/输入一致性，硬件必须在提交后另行安排。
serial_flash和control_campaign会覆盖授权应用/复位；不得把新候选的模型结果
写成1de4失败轮次现场已采到reason，也不以刷到成功样本替代根因验证。

模型新增检查fine边界拒绝、instant差及原生更新失败的原值/原因、首失败不覆盖；
已有真实getter覆盖旧generation、IRQ、退休及slot复用。报告模型检查实际序列化与
任务/退休门禁；工具反例覆盖旧缺证、重复、错identity、条件矛盾、零记录与回绕。
最终模型/构建/静态预算在终态后追加。新观测在硬件尚未执行，不降低空ISO→PCM门槛。

## 最终软件结果与未执行范围

最终r2主机421/421、大池422/422，ASan+UBSan；836项Python工具测试通过。两份
空ISO r2 SDK全部exit0，330项组件输入与最终模型逐字节匹配。r1的模型/SDK较早
通过但未在记录中显式保存installation，随后补严并增加旧installation拒绝模型，
最终以r2为准；早期结果不覆盖。静态review-r1把未拥有连接的原生tail fallback
也计入“owned原生调用一次”而失败；保留原日志，r2区分jal调用和未拥有时tail，
真实owned路径原生调用后再进入sync_acquired，没有为审计修改固件或重跑硬件。

两份空ISO组件SRAM输入为90266/90254B，可写90238/90226B，相对1de4均+120B；
代码/只读均+605B。selected OPEN仍2816B；实际sync_acquired入口64B、phase getter
48B、fault report128B。是所选函数/组件计量，不是全栈、ROM/IRQ、EM、总RAM或
WCET上界，新增观察成本没有实板OFF/ON对照。

签名SHA-256：

- build-acquisition-fault-iso-node1-20261113-r2: `f4c13d1554574f501e7a7ae660e6df0c96e7ae1a0f9ffafd2b17a9e58874bd96`
- build-acquisition-fault-iso-node2-20261113-r2: `f2ee12ae0b27a4f6ffa610ea2df4302a1c319f3076ddac9cd88ce3db3ba4317f`

复现argv、输入SHA、静态栈和实际调用边在acquisition-fault-software-review-r2.json、
acquisition-fault-build-commands-r2.json及对应stack目录，原始输出均在artifacts/
ws63-audio。本阶段没有新烧录/复位、PCM或新故障原因硬件证据，1de4失败仍UNKNOWN。
软件封存、选择性提交后，接续安全边界以新快照判别T端首拒绝；空ISO门槛未通过
之前不放行PCM，不重复旧20轮通过来掩盖当前FAIL。完整M0～M5继续ACTIVE。
