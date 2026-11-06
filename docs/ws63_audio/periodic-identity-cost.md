# 周期身份热路径：保留39位语义的有界数学优化

2026-11-06，接续2e1fb9098e2561c8fcf84f481562b8a6ee86947e。完整goal ACTIVE；原M0～M5及
4MHz/48kHz/LE24/stereo5ms/1440B双向/≤30ms要求不变。本隔离验证仍使用1440B/10ms
mono、60ms缓存/100ms期限和2ms本地门槛，保留320B/10ms/r40/16B/宽窗口等对照。

## 证据与实际选择

2e1fb909的优先级对照未证明总体改善，已恢复11/25，设备正常静止。G端仍有Host已经
在运行时跨过本地target的失败，不能只提高relay或移动r1。检查当前正式RX链发现：
`receive_identity`每SDU调用`audio_iob_periodic_identify`，后者对BN做39位商余数，再对
实际受限的交付偏移做64位125us归一化。

已从`build-response-default-node1-20261106-r2`实际ELF FUNC核对，原identity入口
0x25758a/348B，有4个逻辑软件64位商余数调用，末尾两个共享tail分别去
`__wrap___udivdi3`和`__wrap___umoddi3`。不能把相邻常量池当函数、不能凭静态调用数
称它占满了1.8ms，也没有证明它是全部根因。本阶段只消除可以证明等价的重复宽运算，
不删安全/父连接/资源复核，不加缓存或改deadline/数据内容。

## 数学边界及实现

仅`core/audio_iob_plan.c::audio_iob_periodic_identify`的运算方式变化：

1. 原`audio_iob_periodic_measure`及BN相等检查保留，证明BN为1..15。BN=1时relative
   就是完整group，不执行64位取模/除法；BN>1仍使用完整39位相对counter对齐与商，
   不将counter或group截为32位。原39位范围、整批overflow、ordinal、instant及失败
   输出不变。id.counter/sdu/group仍是uint64，不是只保留低位。
2. 仅用于30位无线coarse输出的`instant+group*group_interval`可先用uint32模2^32
   计算，再掩码模2^30；2^30整除2^32，保留低30位与原uint64乘加完全一致。
3. 交付偏移只在已有编码/周期检查之后归一化。保守上界
   `0xffffff + 254*65535*125 + 14*0xfffff = 2112193515`，小于UINT32_MAX，故用
   uint32除/余125不截断。fine/coarse carry与回绕结果不变。这是此标准字段/当前
   校验的数学边界，不是Hi3322/3372 Host/HCI单位，也不是无线/Host时间保证。

r1、A/R/FT/G/P、实际空口参数、投影策略、所有队列/池/credit、11/25、应用回调上下文
及版本全部保持。此处没有新的线上语义，未增加“5ms/多SDU已支持”或planner proof位。
更宽周期模型成功仍只是模型，不是正常协商/原生调度能力。

## 独立旧实现与审计工具修复

原`audit_radio_math.py`已无法用于当前公共头：运行在ws63_audio.h前置校验失败，
其旧单元还在audio_ws63_profile.h失效，原失败输出保留。原策略要求几乎全部头文件
字节相同，并让两实例共用原periodic parser；公共结构已扩展，本次也确实修改了该
parser，不能绕开guard后继续声称独立等价。

现在复用同一正式工具，固定原始8fde50e69743be492b0372abf59bd31152638780，分别保存、
编译其原radio/collect/plan C及完整原头文件树，当前实例用完整当前树；reference的
measure/identify/plan也独立重命名、编译，不调用当前periodic parser。编译器/命令/
源文件/头文件/aliases/哈希均留artifacts，无设备操作。

比较范围明确为选定数学ABI：9种结构、7个原接口、4个宏、选定返回码的声明必须
一致；运行前分别由两套头编译并比较199项真实size/alignment/member offset/width
（90成员，各offset+size）及结果类型宽度。未知成员语法、缺/重复/改变选定声明拒绝，
不把无关公共context新增字段等同于本组选定ABI改变，也不宣称全公共ABI兼容。
每实例显式`-fno-short-enums`并静态确认结果宽度；布局比较先于任何跨实例调用。

原100000无线向量/500000比较保留；新增200000组周期budget/identity输入、400000
比较，固定同一随机种子。覆盖BN1/多BN、双方向、非零origin、39位边界、整批溢出、
30/32位回绕、最大编码A/FT/周期、分片/SDU序号、不支持字段、NULL和失败输出不变。
成功identity37588，其中BN1=12653、多BN=24935。全部900000比较零差异；199项编译
布局一致，ASan+UBSan通过。成功只比定义字段，失败用sentinel核对未写输出，不比较
成功struct padding。原C identity模型9720向量保留，另加最大编码与近39位整批边界。

新增随机stratum最初把最大counter所在的不完整末批当合法，成功覆盖断言失败；修正
为最后完整批，不放宽有效性。初次布局计数预估>200错误，实为9类型/90成员等共199；
改为精确199项，未忽略布局不一致。中间所有输出保留：最终独立比较为
`periodic-math-equivalence-20261106-r4`，原500000比较的分离实现早期结果亦保存。

## 实际ELF验证与复现

`audit_radio_math.linked_periodic_math`用实际ELF FUNC范围，追踪measure的栈输出参数、
required_new_pdus+18的load、BN1分支、两个宽运算的参数以及32位125归一化。要求BN1
目标无法到达两宽helper、两helper由同一分支支配、参数高字0/低字BN，且寄存器无
中间改写；一般BN路径保留完整商余数。未知编译形式拒绝，不用只出现divu或某个符号
证明优化成功。`receive_identity`实际调用边也核对；不是全程序CFG/ROM/周期界证明。

首实际候选`build-periodic-identity-node1-20261106-r1`已核对：新函数338B，BN1 branch
0x2575f8→0x25761a绕过0x257602/0x257612两宽call；32位125归一化为0x25769c/0x2576ac。
原版4宽逻辑调用在新BN1路径变为0，BN>1保留2个。生成r1时新自动审计尚未接入builder，
另存独立实际ELF报告；最终两节点构建会含自动审计。均不由指令数推导CPU、Host/WCET、
时钟物理误差或实际PCM提升。

```sh
python3 tools/ws63_audio/audit_radio_math.py NEW_EQUIVALENCE
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_radio_math_audit test_pcm_profile test_control
```

以上只读源码/编译主机模型，不烧录或复位。实际SDK参数沿用response-default节点，
不启用`--pcm-response-priority`；保留精确driver-command.json并串行构建。正式工具及
说明入Git，固件、日志、源快照、独立校验在artifacts。新的主机模型、SDK/静态分账、
硬件结果与后续重复对照分开记录。M0～M5/校准E2E/AUTO/正常生效/恢复/安全/SLE/长测
仍未完成，不以本数学等价里程碑收缩或关闭goal。

## 烧录前最终软件结果

- 普通池`periodic-identity-model-20261106-r2`264/264、大池对应pool r2为265/265，
  ASan+UBSan通过；`periodic-identity-tools-20261106-r2.log`218项通过，含选定ABI/
  actual FUNC分支/错误字段偏移/寄存器clobber/错误宽参数/错误125等反例。
- 最终SDK：node1 r2、node2 r1，均`build-periodic-identity-*`；清单500/502项全部
  SHA匹配，270份C/H及host/component CMake与当前/两模型一致。两份实际ELF都含
  新identity自动审计，response-priority版本0/实际创建实参11/25未变。
- node1 signed SHA256：
  `6c75f60ac991aa8a1a2a125879cc7c527c95f510da8e7b7f483ef0e41f090337`；
  node2：`61ebe3687e1e1d172419375d3200ff4c7f4367839e56a2f0ccdb1d0fb26996e9`。
- 两map组件SRAM输入156261/RW156233B不变；非SRAM代码/RO206267/206405B，较默认
  对照各少10B。所选OPEN2736B、identity入口128B均不变；不是整机RAM、完整ROM/
  IRQ/间接调用或异常安全栈峰值，8KiB/≤7KiB实际工程门槛待新固件测量。
- 前序两priority ON和返回OFF共3个真实PCM run按当前PHY工具重放与原JSON相同，
  不把本数学优化套到旧硬件或改写旧FAIL。原64位数学固件、原失败及参数均保留。

独立证明`artifacts/ws63-audio/periodic-identity-software-proof-20261106-r1.json`。
源/工具/旧新独立编译/模型/SDK/实际ELF/map/固件/栈与全部中间失败统一冻结于
`periodic-identity-evidence-20261106-r1/index.json`，本地commit回执另存。
本软件阶段无烧录或复位；实际仍上轮11/25默认G301/T305且正常静止。
后续按同参数两角色/重复对照区分native错误、Host准入/派发迟到、正式回调偏差及数字
消费，验证正常停止和credit/资源。有限最大值不升格为planner Host/clock可靠上界。
