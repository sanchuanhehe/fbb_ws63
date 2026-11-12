# OPEN publication CLOCK 超时的退休后重试

2026-11-13，基线04d6ee2d。前一turn为有效进展：map入口及初始timeline屏障已提交，
G301首live/切图通过，G305仍失败。本次开始确认无活动构建或实验，既有.gitignore、
.agents/openspec及20个iso_probe文件不属于任务改动。M0～M5、新版业务/AUTO目标
保持ACTIVE；本阶段不调整缓存、r1、2ms、credit、slot/PHY、父周期或OPEN lead。

## 证据与边界

127b3e5f的control-open-map-initial-g305-20261113-r1保留原FAIL。正式任务报告T
installed1/scheduled0/admissionTIMEOUT/retained0/crypto0；G已schedule但尚无首事件。
采集结束后的一次性SRAM诊断显示双方接受相同revision/effective/map，T在publication
stage3(CLOCK)、checks1/published0返回TIMEOUT。它不证明首live一致、硬件busy原因或
实际锁存耗时。原始UART、固件和诊断见open-map-initial-hardware-evidence-20261113-r2。

本机构造器在无效构造结束时，检查实际env/LM及crypto所有权；retained0表示这些
引用均已不存在。scheduler_called在调用原生发布前即置1，防止成功发布后伪装为
未发布。guard失败原生unwind后才能返回这一状态，源码ws63_native_iob_config.c。
这份控制边界是重试依据，不用空闲计数或map相同推断资源退休。已发布的失败仍保留
引用并进入故障清理。已消耗安全身份不能靠内存释放撤销。

## 实现

ws63_native_channel_work仅在以下完整组合返回BUSY，等待下一次原Host任务poll：

- 明文owner，build generation一致，native结果非零且admission为TIMEOUT。
- 配置已安装、scheduler尚未调用、retained0、crypto_consumed0、合法非父handle。
- precheck成功，publication恰好一次检查、stageCLOCK、reasonOK、published0。
- 没有STOP，构造后TCXO有效且不倒退，仍严格早于原native OPEN绝对deadline。

新尝试重新执行完整parent、map/window、reference、安全及资源检查，保持同一个已
协商wire instant和原deadline。没有增加256次锁内轮询、继续旧MMIO事务、强清请求位、
固定延时、扩大队列或伪造成功。下一次普通锁存若初始仍忙，原BUSY路径继续生效；
只有它真实就绪后普通新锁存事务才会请求时钟。真实LINK_READY仍须native对端观察。

其他TIMEOUT、资源仍保留、已调度、crypto路径等不进入此分支；继续原失败处理。
明文限制是本次已验证边界，不宣称解决加密OPEN的锁存失败。原两秒service guard和
native1.5秒guard未延长；STOP自身原有清理deadline独立，不能覆盖重试的历史deadline。

owner新增48B固定记录，保存首次失败的raw native结果、admission、阶段/引用/handle、
首次/末次重试决策TCXO和原deadline，后续成功不清掉。计数到UINT32_MAX前拒绝继续，
不回绕、不新增堆/载荷池。应用/原生ISR不输出；既有正常退休/媒体静止故障任务出口
打印OPEN_CLOCK_RETRY version1。它是构造重试证据，不是物理时钟故障或空口结果。

manifest明确service_channel_clock_retry_version1，要求匹配service owner/map binding。
channel_map_evidence按版本要求唯一记录、身份/时间/计数/原失败一致；缺失/重复/坏
数据继续失败。旧version0日志不强加新字段，新记录不能补造缺失首live。原control-
result、READY plan、first8/live/timeline/overlap/readback条件均不放宽；旧G305重放仍FAIL。

## 软件验证（尚不等于硬件）

最终host-open-clock-retry-20261113-r3与pool-r2为410/411全通过，ASan+UBSan；181项
相关工具测试通过。真实native构造器模型覆盖pre-publication TIMEOUT资源释放与
post-publication TIMEOUT引用保留；owner模型覆盖两次失败后成功、原首次记录保留、
引用/crypto/已调度/其他阶段/坏precheck/native成功码的禁止重试，deadline边界、
TCXO倒退、STOP取消和计数上限。退休输出模型另验证任务/状态约束及实际序列化。

r1模型最初缺少session测试的观测接口stub而链接失败；r2新增构造器断言错误地要求
raw native结果等于真机的-1，而该既有边界夹具明确返回31，九个变体失败。两次失败
保留。最终要求非零native结果及完整退休/阶段证明，同时保存其原始值；未放宽资源
或发布条件。模型不是硬件建链/加密/PCM验收，观测stub也不作为原生行为证明。

build-open-clock-retry-node{1,2}-20261113-r2 SDK均exit0，315项组件输入与最终两
模型和源码相同。签名SHA256：

- node1 3d7a4bf77211ba634573ebf66cab490c560512234cd74755e475339562770c9d
- node2 30058d166bfaaa16e4a54552d78380a8dba70e5a74d890eadcab0e9471a0371b

选定OPEN静态路径2816B不变；新退休printer48B，publication guard64B。组件SRAM
输入88919/88907B，writable88891/88879B，较127b3e5f各增48B；代码/只读116478/
114563B单列。这不是完整Host/Controller/堆/栈/EM预算、峰值或WCET，硬件水位仍另验。

复现仍用既有工具，无新增重复脚本：

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_channel_map_evidence test_pcm_profile test_open_map_abi test_service_channel_evidence test_control_campaign test_verify_evidence test_stack_audit test_native_layout_evidence test_parent_update_evidence test_commissioning test_pcm_session_evidence
python3 tools/ws63_audio/build_audio.py NEW_BUILD --control-node 1 --service-db --service-properties --service-config --service-channel
python3 tools/ws63_audio/channel_map_evidence.py ARTIFACT_CAMPAIGN
```

上列只构建/模型/离线分析，不操作设备。serial_flash会写应用区并复位，control_campaign
会复位/运行/采集已授权两板；沿用configs/sle-control.json iso_lifecycle，先G305/T301。
软件快照、精确命令、失败/最终结果、ELF/map和固件归档open-clock-retry-software-
evidence-20261113-r1。临时编排放/tmp并保存到证据，正式工具/测试/说明入Git。

此软件阶段尚无新候选硬件结果。必须看到真实重试记录、两角色首live及正常退休，
再交替10+10；所有失败保留，不能重复跑到一次成功便关闭。完成map门槛后才跑最新
320B/10ms双向正式PCM，继续安全/恢复/SLE和长测，不用48k/1440B压力替代基线。

## ba794e00首轮两角色硬件

control-open-clock-retry-g305-20261113-r1、g301-r1按此顺序各完整45s空ISO采集，
原control及独立map观察均PASS；两板正常STOP/RELEASE、媒体/TXPD/buffer/RX资源归零。
G305/T301各107事件、首8/effective/live相同，运行中counter8/effective48800切图，
G真实deferred1/restores1、held期间MAP排入0；本版再次验证原生保存/恢复分支。
G301/T305同样首8/运行期切换/退休一致，原始事件数及完整表在独立输出中。

四端OPEN_CLOCK_RETRY均count0，本轮没有触发新的CLOCK退休重试分支。因此这里只能
报告本版两角色正常路径和map证据通过，不能把此前CLOCK失败因果归为已修复，也
不能把两轮当作20轮稳定性/PCM验收。旧127b3e5f的CLOCK FAIL和所有早期失败不改。
精确固件SHA同上，raw UART/flash/campaign/观察器输出与命令冻结到
open-clock-retry-hardware-evidence-20261113-r1。接续以相同候选交替到各10轮；
任何FAIL停止在该轮，保留完整窗口，不自动挑选成功样本。全goal仍ACTIVE。
