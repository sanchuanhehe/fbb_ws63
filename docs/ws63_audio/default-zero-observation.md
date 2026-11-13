# 默认320B路径的补零观测接入基础

接续6161a931。完整goal ACTIVE，当前两角色PCM的六次补零未结案。本阶段没有
硬件操作，没有改变缓存/r1/2ms/credit/时隙、载荷、原期限或任何准入结果。

源码提交6d73d8a7，证据入口artifacts/ws63-audio/
zero-baseline-observation-evidence-20261113-r1/index.json；1348/1348项SHA核对通过。
包含两份r1失败、两份r2完整模型、318项源码快照/命令、工具测试及失败链接命令。
尚无此版本SDK/固件哈希或新实板结果。

## 最新源码复核

已有audio_zero_trace提供32条补零决策、16项滚动RX历史、8个TX待完成metadata和
32个已知TX非成功记录；核心按会话/序号/本机1s匹配窗口合并见证，缺历史保持
UNKNOWN。它已包含计划消费、实际决策、回调前后及缓存状态，不应再造第二套池。

当前默认320B SDK没有开启该功能。旧--pcm-zero-trace只接受timed/cold/receive-
budget构建，zero_trace_policy版本1同样限制此配置。原生队列三个时间戳及Host
zero_native钩子也仅在对应高SDU/timed条件中存在。仅放宽Python开关会得到不完整
时间证据；不能把当前六个补零通过计数闭合写成逐帧原因已证。

## 本次C接入与保持的边界

- ws63_native_iob的私有队列在ZERO_TRACE或旧RX_ADMISSION_TRACE下保存同样三个
  uint64：复制后的入队前/后，及现有锁内借给Host之前的出队观测。默认小SDU也
  取得出队时刻。ISR只有有界字段保存，没有输出或应用回调；坏时钟不改变入队。
- ws63_service_channel复用zero_receive小函数，timed分支保持原post-push见证；
  默认非timed分支在push前取观测，再于结果已知后复制metadata。其target_us=0，
  明确没有已验证的协议r1投影，不把arrival或Host入口伪装成r1。
- 保存完整native/RX epoch、扩展counter/16bit序号、队列时间、实际push结果。
  payload仍由原有界复制和任务回调所有；观察没有调度/授权/重试作用。旧timed
  钩子的时钟错误、分区和失步门禁没有移到失败检查之后而丢失原见证。
- 原宏未启用的默认固件不增加队列时间字段或执行上述观测。本次没有修改
  component.cmake的生产配置依赖、SDK构建入口、manifest能力或既有policy版本。
  因此**尚无可供默认320B烧录的完整观测构建**，不能把模型宏当生产入口通过。

复用已有core metadata结构，没有扩大PCM池或credit。私有队列新增字段的名义
数据量为12×3×8=288B，实际段/对齐、core journal及调用链开销需在启用的SDK
ELF/map分账，不能由主机sizeof或288B推导整机RAM和Host栈上界。

## 实际主机验证

host-zero-baseline-20261113-r2为413/413；pool-r2为414/414，ASan+UBSan。
318项组件输入与两个快照逐一SHA相同。新增两项使用真实默认channel/assembler和
native队列源码，检查原全部接收/同步/停止结果不变，并取得无虚构r1的Host记录及
锁内enqueue/dequeue字段。测试的native/时钟/metadata接收器仍是stub，不是RF、
正式应用逐帧交付或真实TCXO耗时证据。既有core补零容量、回绕、旧generation、
后到及TX退休测试也继续通过。

两份r1在新service测试链接时漏连既有ws63_radio_planner，未进入ctest；原失败
日志、快照和result.json保留。补齐测试依赖后r2全套通过，没有修改生产planner
或删除原失败。当前已结束所有构建/测试进程，无烧录、复位或新的硬件结果。

## 临时构建资源与复现

磁盘余量约1.6GiB，而每份原全套模型build约870MiB；不删除历史证据。test_host
新增显式--temporary-build，默认行为不变。使用新建、独有的/tmp/ws63-audio-host-*
目录编译，源快照、SDK头、全部日志、JUnit、driver和结果留在artifacts。只在
全部成功后删除这个临时build；失败保留路径供排障。没有清理其他任务或已有目录。
result.json记录实际命令、temporary_build/build_retained，不把已删除对象称为可读。

```sh
python3 tools/ws63_audio/test_host.py UNIQUE_HOST --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py UNIQUE_POOL --sanitize --pool-1440 --temporary-build
PYTHONPATH=tools/ws63_audio python3 -m unittest test_host_driver
```

147项相关Python工具检查通过。test_host_driver的成功/失败/旧模式及清理失败检查
使用模拟CMake，不计入413/414模型数；工具先保存结果再清理，清理失败保留路径
并单独报告，不把它改写为模型失败或假称已删除。
实际r2两套build确实通过并删除其各自临时目录。依赖与原模型工具相同：Python3、
CMake、Clang、现有SDK头；不访问设备。失败r1目录暂留，不自动扩大清理范围。

## 下一独立里程碑

补齐显式默认观测profile及typed配对检查、CMake/SDK选择和实际链接/内存/栈审计；
不放宽旧timed-v1依赖。复用退休后出口，绑定单一parent/child/stream，明确默认
路径没有r1 target和TX目标窗口见证；缺失字段不能按0当成功。随后同参数两角色
隔离短测，以每次ZERO_ROW/CHAIN匹配native入队、正式回调、后到处置和发送侧
证据，观察溢出则不判完整。先有实际证据再修复，不提前给六次补零命名为RF丢包。

本阶段不计SDK、真机、时延、安全、恢复、AUTO或M0～M5完成。新源码尚未烧录，
板端仍是2fa777b2同源普通SSAP对照；旧320B短测和全部原FAIL继续保留。
