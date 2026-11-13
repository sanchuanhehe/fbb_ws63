# 首事件map绑定与发布屏障

2026-11-13，接续c07690478。上一goal turn为progress：9898703c补齐live map观测，
c0769047保留两角色首轮结果。工作前HEAD/status和进程已复核，没有活动构建或实验；
原.gitignore、20个iso_probe文件及新.agents/openspec目录不属于本里程碑，未改动。
openspec list只返回空changes，继续既有批准方案及docs，不创建新的规划目录。

信道图问题仍为最高优先级；本阶段不修改缓存、r1、2ms、credit、PCM长度或无线
slot/guard/PHY参数。最新320B/10ms PCM等待空ISO首事件一致性及正常资源退休。
旧48kHz候选、宽窗口及16B对照不代替这一门槛，M0～M5与新版业务/AUTO目标保持。

## 复核与选择

原失败G301/T305：相同56B OPEN，两端本地检查通过，但READY plan不同；缺首事件
live证据，所以旧FAIL没有结案。观测版G301/T305完整PASS，G305/T301为另一故障：T
首个map/readback一致后发生DATA，随后父断开。后者只有故障后调试快照，没有正式
首8/退休报告，仍FAIL/UNKNOWN。不能让新map屏障自动解释或掩盖T acquisition错误。

源代码确认正常work在OPEN执行前再次translate，并由start_owned再生成另一份plan。
翻译直接复制当前parent.sed_map，原生首事件则根据新reference/timeline重新选图，
缺少两者的接受身份。本次保留纯translate作为格式/容量/时相验证，不在其中隐入
硬件查询；将实际准备、绑定及安装统一到调用者拥有的start_into工作区。

## 实施语义

ws63_first_map保存父generation/acb、当前timeline head revision、所选revision与
effective instant、实际local begin、条件映射remote begin、完整span、selected SED
map及reference seq/age。它是本地副带元数据，不进入56B标准wire或PCM；本地revision
不能作为跨端唯一身份，仍需wire/首event/effective/live map一致。

Host的ws63_native_llcp_first_map在IRQ排除中检查本机父身份、map procedure缺席、
真实timeline完整且未截断、head/所选条目approved与settled、当前LM协议图一致，并
将该协议图经本机转换器转换后与父连接实际SED五个半字相比较。T late记录可能先于
原厂set_map完成，只有timeline标志而父SED仍旧时必须BUSY，不能靠该标志安装。
对首个完整预留调用现有event_map/audio_map_select，span跨instant返回BUSY，不猜图。
revision0/条目缺失/截断不授权安装；失败不改输出。T的settled取自真实late timeline
条目，禁止由累计late/acked计数推断。没有新固定等待或禁用自动分类。

首个窗口与现有原生事件消费者相同：local coarse=legacy radio begin−1tick，fine
取计划anchor的fine；span=实际reservation_ticks×125+250us。T原500us提前和额外
reservation保留，±125us guard仍是本机保守工程策略，不称物理误差界或标准容差。
remote映射也不是源生成/播放时刻；跨端不直接相减TCXO。

start_into在同一个调用者workspace完成真实translate、reference复核、首map绑定、
原生install。parent identity/reference与首图选择在分配前同一IRQ排除区完成；安装
guard在真实资源/调度边界前及发布后再复核相同head/revision/effective/map/local/span。
reference序号正常前进不改变接受身份。正常channel不再另外生成第二份安装plan，
READY/PLAN_MAP保存的就是本次实际安装输入，guard借用的栈指针返回前从caller plan清除。

新图/procedure出现在选择之后：无已发布资源时返回BUSY/STALE，由原owner在原deadline
内重取完整计划；已保留或已消耗crypto identity时依原native/安全生命周期故障清理，
不清零、强制释放或复用nonce。纯translate的旧STALEx拒绝仍直接失败，不假装成map等待。
PUBLICATION stage7/reason5及precheck reason5标识map屏障（不计入reference_retries），避免归为普通reference迟到。
这些字段是失败分类，不是新的成功接口或无线deadline保证。

首个实际事件在原生program之前还检查实际local起点/完整span，以及同父generation、
无活跃procedure、相同head和selected revision/effective/SED。若发布之后才发生map
更新，阻止该次program并请求原任务清理。成功开始后不再固定初始图：每事件继续
原有follow-parent选择、完整窗口检查、写LM/SED及program。新图跨窗口或前置readback
失败仍禁止program；后置readback损坏只能判该已运行事件失败并阻止后续事件，不能
追溯声称已阻止过去的RF行为。保留原生错误结果，安全回收不等于空口成功。

## 观测与验收器

退休任务在原PLAN_MAP后输出FIRST_MAP_BIND的完整身份。构建/campaign使用显式typed
service_channel_map_binding_version=1，并要求已有live-map observer/service owner。
独立channel_map_evidence保留原configured_channel_pair_matches，新增绑定记录与真实
首事件/plan的一致性检查。旧binding0日志继续旧解释；看见新行但没有声明也不能通过。
planned remote与observed remote的偏差仅报告，不将条件投影包装为精确物理时钟。
没有逐帧printk、ISR应用回调、追加PCM队列或credit，也不靠当前父图替换READY隐藏差异。

## 测试与边界

覆盖真实native LLCP first-map API、pending/未ACK/缺失revision/历史截断、跨instant、
失败输出不变、Host/IRQ上下文、旧父代次、发布前后head变化、实际workspace/map与
父快照不同、首事件起点/span/版本不符时禁止native调用、开始后的正常换图，以及
后置readback异常后停止后续program。原STOP/取消、nonce和资源回收测试继续执行。
30bit coarse/16bit event回绕及跨端本地revision不同沿用实际timeline/观测模型反例。
模型中的parent、ROM/native调度/时间边界有stub，不称硬件协商或RF验收。

当前严格first-map gate拒绝已截断的4项父timeline，即使最近条目仍存在。这是本轮
保守边界，不能当成通用芯片限制或长期同父重启能力；需要正常新父会话/重新获取
可信覆盖才能安装。运行中的既有event_map策略未改为全局截断即停止。短观测工具的
8变化槽及完整父历史门槛也不是1h/24h可用的无限日志方案。不得因此宣称M3/M5完成。

固件构建、静态audit、主机模型与真机矩阵分别记录。先冻结并提交软件屏障，再在
两授权设备安全边界运行交替空ISO，完整保留失败，每角色至少10轮；实际首事件live
一致且资源正常退休后才运行最新HEAD的320B/10ms正式PCM。T DATA、Host迟到、RX错误、
TX UNCONFIRMED、校准E2E、安全/恢复、native0x25/26/AUTO、完整普通SLE和长测仍未结案。

## 软件阶段实际验证（尚无本版硬件验收）

最终host-first-map-bind-20261113-r7为410/410，大池对应411/411，ASan+UBSan。137项
相关Python工具通过。r1的两个channel模型失败揭示纯translate STALE被新重试分支吞掉，
已修复并保留旧拒绝语义；失败日志原样存档。r2/r3/r4/r5/r6较早模型/构建保留，最终
结果不以早期快照替代。最后R7源码与R4两SDK各315项C/H/CMake/component完全匹配。

build-first-map-bind-node{1,2}-20261113-r4均SDK exit0。实际ELF正常channel_poll直接
调用start_into；first-map timeline选择、首事件lease check和publication guard检查
调用边均通过。签名SHA-256：
- node1 170fb37d7d2f506e599c7de7929b5db3d7b22beca4e6271e9ee1c5b4a71a8a50
- node2 7f4e8ba1c0708c77a1b058a0fe2482405989fd0fe48404e92ae200639686bfa2

两份选定静态OPEN路径2816B（此前2688B），实际调用边完整；不能把两个顺序分支
或ROM/IRQ开销简单相加为峰值。入口帧：start_into144、first_map_capture32、
first_map_validate80、native_first_map192、first_map_ready64、first_map_check32、
native start callback208、retired report352B；不是WCET或整个异常/安全路径上界。
组件SRAM输入87843/87831B、writable87815/87803B，较观察版各增加200B；代码/只读
111612/109699B单列。不是厂商Host/Controller/任务栈/堆/EM总预算，无新增PCM池或任务。
审计细节在artifacts/ws63-audio/first-map-bind-final-stack-summary-r1.json。

软件封存artifacts/ws63-audio/first-map-bind-software-evidence-20261113-r1/index.json
包含最终/早期源码快照、全部模型/失败、SDK固件/ELF/map/哈希、审计、工具及命令。
本轮未烧录R4，也没有20轮空ISO或320B PCM结果；软件通过不关闭硬件门槛。

## R4两角色首轮硬件及真实屏障触发

源码b6c2d2e4（315项组件输入与R4镜像匹配）。两轮45s完整空ISO采集，先G301/T305
再交换G305/T301；没有PCM、额外参数调整或重跑覆盖失败。

- control-first-map-bind-g301-20261113-r1：原控制PASS、独立map/binding观察PASS。
  每端106事件、首8完整、changes=kept=1、overflow/invalid/saturated0。接受head/revision1、
  effective46400、first counter0，计划/首live map均ffffff01f0ff1fe0ff0f。G local begin48179，
  T local begin74048/fine69，与各自绑定起点相同。T的条件remote投影从准备时fine0到
  首事件fine3，只报告3us变化，不当作校准误差界。运行中两端在counter78、effective54400
  切换到ffff7f0080ff3ffcff0f；完整窗口不跨instant，LM/SED正确且资源正式退休。
  仅证明这一轮新代码正常建链和follow-parent，不是20轮稳定性或PCM通过。

- control-first-map-bind-g305-20261113-r1：两端service_channel_poll均AUDIO_E_STALE(-7)，
  无READY/正常退休输出，原控制及独立观察继续FAIL。立即停止下一复位/矩阵，不把
  拒绝改成成功。该轮并非上一观察候选中T首事件之后DATA的同一错误。

两轮实际进程退出、父连接断开后，对失败两板只做一次halt/cache同步/AP1组件SRAM
导出/resume，墙钟各1829ms，均status=0/resumed=0；没有复位、Flash写入或固件函数
调用。原二进制和离线ELF/GDB解码位于
artifacts/ws63-audio/first-map-bind-postmortem-g305-20261113-r1。这是故障诊断，不是
正式任务回调/无线/资源验收，也没有补造缺失的首事件live行。

两端构造/发布均成功通过两次guard，接受head/revision1、effective37680、SED图
00000000008003001200。首事件前父timeline已推进为revision2/effective45680，且两端
old/new图及effective相同、未截断。首事件拒绝快照stage11、errorSTALE、counter0；
实际start.coarse=info.local−1与绑定起点相同，G fine0、T fine42。两端map events0、
counter_starts0、counter_cancels0，说明该受保护调用没有进入原生program；旧图没有
被“覆盖成新plan”而掩盖。后续native owned0/retired1、slot used0，仅支持原生对象
后来退休，不代替未完成的全层正式资源账。

同板时间证据也闭合：first_map.reference_sequence与保留parent reference一致，
故可用其observed_us+first_map.reference_age_us还原本次**绑定采样时刻**。G为5290356us，
revision2记录5472335us；T为8520683us，revision2记录8634554us。各自在绑定后约
181979/113871us出现新记录；这是各自板内TCXO比较，不相减两板时钟，不是E2E延迟。
这验证了“发布后、首事件前map推进→禁止program并安全走失败路径”的设计分支。
不能倒推旧G301 FAIL的首事件曾用何图，也不能把本轮安全拒绝表述为成功建链。

硬件证据artifacts/ws63-audio/first-map-bind-hardware-evidence-20261113-r1/index.json
保留两份原FAIL/PASS、UART/flash/reset、独立结果、调试快照及编排/解码命令。
当前每角色仅1轮，尚未达到每角色10轮；320B PCM仍未启动。下一步优先补齐故障后
正常任务证据及正常协议重建/重试，使动态更新导致的安全拒绝能够经完整退休后
恢复可用；禁止通过固定等待、丢弃map更新或更改r1/cache/credit来让矩阵变绿。
旧T acquisition DATA仍单独调查，不能因为本轮在其之前被屏障拒绝就宣布它消失。

## 后续进展入口

以上是本提交当时的失败/范围，未改写。后续原生初始父图修复、两角色各10轮
完整矩阵及PCM见initial-parent-map-contract.md；06ff最新20轮为19原PASS和1个
父链前置FAIL，见acquisition-fault-diagnostics.md。47cbe660又完成两角色空ISO
及320B PCM的严格首8/live/完整reservation/readback/EEQ和资源回归，见
acquisition-time-normalization.md。原ea9缺首事件live证据仍FAIL/UNKNOWN，不能
从后续成功倒推它当时是否已经收敛。M0～M5、TX结果和端到端时延边界不变。
