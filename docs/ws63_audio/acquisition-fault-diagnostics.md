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

## 原生输入来源补证（静态，不是本轮拒绝原因）

复用正式audit_iob_abi.py --schedule-future-only，新增从哈希固定Controller提取
connection_established、process_rx_desc_isr、evt_cbk和rx_cbk。source witness核对
真实指令及call relocation，拒绝数据伪指令；不按FUNC大小为0的重命名别名猜函数
边界。原始对象和实际ELF future API/consumer分别保存，并保留原反汇编和输入SHA。

abi-acquisition-timing-20261113-r2核对：原生fine来自125-(RX+16&0x3ff)，写env142；
未来instant读取env148 completed event和env49 step计算，再写env140并调用原生
future API。正常END及RX回调均先写env148，再进入RX parser。原parser的首次
connection_established在其完整错误掩码检查前；现有组件wrapper的先验状态/错误
检查仍必要，不能删除。

因此raw fine0在算术上可生成native fine125；已有PCM sync_in_reservation还会将
ascending fine125进位为下一coarse+fine0。这揭示首次acquisition和现有RX规范化的
边界不一致，值得单独构造验证；它不能反推1de4失败现场就是fine125，更不证明
硬件对所有端点的容忍度、真实生效时刻或跨板校准。该审计提交当时未改fine>=125
等准入；后续有依据的表示修复见 [acquisition-time-normalization.md](acquisition-time-normalization.md)，
不据此追认历史DATA根因。

最初一次临时静态提取要求native重命名别名必须是ELF FUNC，因其FUNC大小为0而
退出（acquisition-fault-abi-driver-r1.log）；未操作设备。正式工具改为复用固定库
成员的真实section反汇编，加现有实际ELF future witness，不把别名大小猜成FUNC。
22项ABI工具测试通过；完整工具验证另存，硬件取证与静态审计分别记录。

## 06ffb761有界空ISO取证实际结果

两份r2冻结镜像绑定330项已提交字节、4103/4103索引后，G305/G301交替各10轮，
均45s完整观察。19份原control-result为PASS，G301第3轮原FAIL，矩阵总体不是
20/20通过；全20份原结果/命令/flash/reset/UART不改写。19个成功路径合计4038次
事件、38条逐板map切换，首8/live图/完整reservation/readback和EEQ/资源
门槛通过。G305成功10轮，G301成功9轮；不以旧矩阵补成本候选10个成功G301。

G301-r3公开日志中G未收到有效连接完成（随后id65535断链），T exchange-info
返回2后断链reason28，最终stage5 deadline；没有IOB scope/READY/事件记录。
停下矩阵后一次halt→dcache同步→AP1只读导出→resume，两板均prior=running、
status0、resumed0，调试墙钟2019/2013ms（不是精确暂停误差界）。离线ELF core
显示channel generation/bound/work、native owned、TX active/drain和两个configured
slot均0，LM原始表0；T event env索引8非零，不声称整个radio/task关闭。只是诊断
快照，不补造正常清理/应用成功。原失败和全部快照保存在acquisition-discovery-
postmortem-g301-20261113-r1。

经独立diagnostic reset boundary审查后冷复位恢复剩余轮次，不算软件重启/正常
释放成功；原receipt.boundary=false不改。一次恢复预检因相对/绝对路径比较失败
而退出，未设备操作；规范化同一文件路径并核对原SHA后重试，原日志保留。
所有后续轮次通过，仍保留此父链失败及普通SLE/自动恢复未完成项，未称ACB prepare
根因已证明。没有PCM、STOP drain硬件正例、参数更新/AUTO或时延验收。

20轮未取得ACQUISITION_FAULT正例，原1de4的T DATA仍UNKNOWN。不能把19条通过路径
当成历史DATA已经修复；静态raw0→native125与现有规范化分歧是独立可构造软件
边界，后续有依据修复和对照，但不得据此追认旧失败原因。

acquisition-fault-hardware-review-r1.json独立重放20轮原control/map/EEQ、镜像与
flash元数据全部一致，软件索引仍4103/4103。正式ABI工具22项及完整839项工具
测试通过，C/H/CMake未改，无需为工具变更重复SDK。原始输出/静态反汇编/故障
快照及临时编排副本封存在acquisition-fault-hardware-evidence-20261113-r1/index.json。
