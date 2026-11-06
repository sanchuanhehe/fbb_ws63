# Host控制阶段间的周期交付检查 v1

2026-11-06，接续2724f843；完整goal ACTIVE，不缩减M0～M5及批准的
stereo5ms/1440B/4MHz/AUTO/≤30ms目标。当前实验仍1440B/10ms mono，60ms接收缓存/
100ms期限及2ms本地派发门槛；320B/10ms等原对照不变。

## 依据和边界

8781cb88两有效映射的14次完整帧Host迟派发保留9个样本。其中G305 group3346的Host
post在target前600us进入，入口检查尚早；到before-source时p1已target+1914us，
只余86us。G301 group1946在p1已target+2090us，后续检查不能复活它。
另有G301 group446的native-control墙钟1749us：源码control-only没有搬运RX，主要是
生命周期/终止/环境检查；不能根据这一次墙钟删除必要检查或归为callee CPU根因。
完整原始/时刻及失败位于due-guard-trace.md和对应硬件索引，不重写旧判据。

本次分别处理：

1. 通过已完成控制操作之间再检查held RX，缩短“入口尚早→整段前缀结束”无人检查的
   时间。它不承诺整个前缀或单个vendor函数的响应上界。
2. 对函数内部长区间继续保留UNKNOWN抢占/IRQ原因。已有16项schedule ring只能看到
   任务切换及选择，不能测全IRQ；本次不混合启用另一组追踪、改变优先级或假造CPU预算。

## 实现与契约

默认OFF `--pcm-control-due`，要求secure PCM、entry-style due/priority及Host阶段观察。
`audio_control.c`仅在pcm_attached且stage8，完成LLCP poll后调用boundary0，完成parent-auth poll后调用boundary1。不在LLCP/native队列处理半途中调用，
不从ISR调用。API返回错误沿用原control fail/后续静止清理，不假报成功。

`audio_pcm_endpoint_service_control()`核对Host、busy/回调深度及boundary范围，然后
复用`endpoint_due_pass()`：未来/空队列/已停止不执行guard/core，已到期仍走原
service_channel_poll_due的父连接、终止、安全、同步、状态与代次检查；之后以原公开
core进行正式回调。完整帧迟派发仍LOST，未完整帧保留原原因；不会移动target、放宽2ms、
增加缓存、改无线参数或从中断执行业务。共享worker不生成源PCM，也不重新arm。
STOP或回调STOP仍关闭准入/取消后续提交，不能复用在途TX/credit假装资源已退休。

每个endpoint副本增加2×24B计数（checks/runs/busy/errors/max），不存载荷/Controller
指针、不增队列/任务/堆，实际含retired报告副本的静态开销以map单独核算。
新增两行quiet CONTROL_DUE v1，按trace generation报告，包含boundary0/1。
入口/前后source等旧计数不混入新计数，全部端点副本一起编译；内部ABI需完整重编译。

Host stage policy v2/sites24保留旧1～22，新增23=control-after-llcp、24=control-after-auth。
R1_HOST_STAGE格式仍v1；两个新边界不偷用旧“LLCP/ROOT_RX”分类。开启时manifest声明
pcm_control_due_version1和pcm_host_stage_version2，成对且类型严格。关闭时保留原
policy1/sites22及旧字段范围；旧日志不补新行、旧失败不重新归为新阶段。

新增检查本身有query/guard/core开销，可能增加其它工作等待；没有测量或受控交替前
不宣称改善交付率或源预算。不能用额外检查遮蔽单个不可抢占操作长于剩余期限。

## 验证

主机模型复用真实endpoint/core与原服务边界模型，保留原due/after/before的STOP、
安全、时钟、重入和资源错误断言；新时间场景先复现未检查的长前缀导致原2ms gate
失期，再在完成的阶段之间派发同一帧。验证正式接收回调、无重复源/提交/相位变化、
无rearm、空/未来目标、已经过期不复活、STOP、安全/旧代次/非法boundary、计数满、
外来任务/ISR及回调重入。原真实service/assembler截止/所有权测试仍独立保留。
不是执行完整真实vendor栈的硬件时序模型。

native-work模型额外核对23/24合法、25拒绝、旧阶段编号不变、跨post清除及错误时钟；
工具核对有序两行、代次/版本/时刻/计数/上下文及policy1不能解释新阶段。
实际ELF审计只核对选择的完整FUNC/CFG边，不当成全状态/全ROM或WCET证明。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_control_due_evidence test_host_stage_evidence test_due_guard_evidence
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON
```

初始`control-due-model-20261106-r1`因quiet报告局部变量遮蔽参数而-Wshadow失败，未烧录；
修正后的r2为261/261 ASan+UBSan，工具232项通过。此阶段尚未有新固件的硬件结果。
正式工具不烧录；独立构建输出、ELF/固件/哈希、失败记录、命令和验证留artifacts。
后续先验证OFF对照、真实静态/栈账，再按正确镜像/序号映射烧录和独立BOOT确认，
分别记录实际源跨度、正式应用交付、Host偏差、消费/补零、资源与UNCONFIRMED。
没有校准物理界不判定100ms/30ms E2E，不能用短测最大值授予planner/AUTO保证。

构建条件复核：正式service-channel候选未编入顶层IOB_ESTABLISH root-RX/cleanup
分支，不能以它定义第二个边界。boundary1实际位于父鉴权poll完成之后、正式会话
poll之前；即使同一control函数还有初始化阶段的其它auth调用，ELF按可达性选择
前缀的唯一auth调用，不把符号出现当作这个边界已执行。

前缀安全复核：新检查位于应用待处理peer STOP/configuration的正常会话worker之前，
不能沿用旧after-control pass在guard BUSY后仍pump core的行为。仅当stats属于这两个
私有control槽，BUSY计数后延后core，不提前派发公开回调；下一正常控制处理仍拥有
操作执行/静止。其它旧入口行为保留，OFF可做字节等价对照。模型专门验证core仍
STREAMING但guard BUSY时不执行core/回调，避免把请求未应用当可交付许可。

## 最终软件里程碑（尚未烧录）

最终普通池`control-due-model-20261106-r4`261/261、1440池
`control-due-pool-20261106-r3`262/262 ASan+UBSan通过，工具233项通过。四个SDK通过，
四SDK/两模型的268个C/H及host/device CMake一致；10轮旧PHY独立重放完全不变。
完整命令、版本和哈希在`artifacts/ws63-audio/control-due-software-proof-20261106-r1.json`。

ON signed SHA256：

- node1 `build-control-due-node1-20261106-r2`：
  `15d02ebd8defe9222400427b38dae897683f0773d5154a3a2bcd897e0880800f`。
- node2 `build-control-due-node2-20261106-r1`：
  `6096c1da6504d857fcc22a0968f686fa65d3d3d3bcce6a665f2e8b6708d4291a`。

两OFF节点`build-control-due-off-nodeN-20261106-r1`分别与8781cb88已测镜像逐字节相同，
新helper/CONTROL_DUE字串不在OFF镜像，Host policy仍1/sites22。不是只核对符号存在。
首次SDK node1-r1在实际链接审计被拦截且从未部署：GCC把3处鉴权调用提取到同一
直线tail，按物理tail地址不能证明它在第二个检查前返回。复用原有bounded local tail
识别后，以实际调用位置选择前缀唯一auth；保留初始化阶段另外两处，不计作同一边界。
反例包含写SP/存储/indirect、缺callee、错误顺序、缺调用和边界参数0/1交换。
后续还先修正了前缀BUSY不能pump core的安全约束，再构建最终r2/r1。旧r1镜像/
日志和早期主机原型均完整保留且不作最终同版证明。

实际map组件SRAM输入153293/RW153265B，较上一候选+144B（端点及retired副本的2槽
计数），不是整机内存；code/RO203833/203971B另账，不混算RAM。control wrapper入口
16B、共享endpoint_due_pass48B、control主函数352B；所选OPEN入口和2768B，考虑实际
尾调用后所选保留2736B，与前版一致。未知间接调用、ROM、上下文和IRQ开销仍另列。
新增control→wrapper→共享worker→实际guard/core的路径进入原stack_audit预算，不把
多个顺序检查机械叠加为峰值。两份`stack-control-due-node*`保存真实ELF审计。

CONTROL_DUE.max_us是共享worker内部起点→返回，包含guard/core/抢占，不含wrapper
owner检查及其stage marker之前的全部开销，不能当整个API或前缀的上界。更不能以
静态小帧/有界池证明实时预算达标。源、工具、最终/失败构建、模型及OFF冻结于
`artifacts/ws63-audio/control-due-evidence-20261106-r1/`，receipt关联本地commit。
正常硬件尚未更新；烧录后另记两映射、实际BOOT、正式回调、资源和剩余失败。
