# 普通320B双周期控制输出对照

2026-11-14，接续b217ca30，当前goal仍ACTIVE。不是M0～M5或STOP根因结案。

## 问题与证据

6857f38c / `control-stop-tail-restart-g305-20261113-r1`的T301首段正式交付100、
消费99，STOP尾帧3个消费2个、过期1个。最后成功消费原due7119616us，返回7119885us，
尾部完成7139857us。原绝对播放机会被错过后的丢弃已证，等待来源仍未知。

当前默认代码在`audio_service_session_method/channel_poll/channel_remote/remote_result`
的START/STOP路径同步调用osal_printk及逐字节bytes()；该失败UART保留MEDIA_REQUEST/
REPLY实际经过的记录。不能从日志行位置推导精确阻塞时间，亦不能套用历史参数报文的
17ms墙钟值。已有`ws63_control_journal`解决另一加密timed-restart实验的控制输出，
但其原COLD_CONTROL开关改变报告路径且依赖不同无线/时间配置，不能直接冒充本基线对照。

## 实现：默认OFF，复用固定池

新增`--pcm-baseline-journal`（manifest typed `pcm_baseline_journal_version=1`），
只支持普通320B/10ms、60ms、1s×2 `--pcm-restart`；拒绝secure、timed、20ms、1440、
重配置、恢复及显式duration混合。CMake也检查核心不兼容项。它不启用COLD_CONTROL、
不生成timed START handler、未引入新媒体队列/任务或更改credit。

- 复用原48×48B任务所有的控制journal，复制真实START/STOP调用/响应、异步完成事件、
  栈phase采样。无应用回调/协议重放；观察失败或满池只记invalid/dropped，不回退热打印，
  不改变请求/响应的协议结果。时刻为本板复制发生时刻，非UART接收时刻或WCET。
- 原COLD_CONTROL、其handler及报告版本不改。本对照保留正常retired_report_version=2。
  从reports_flush提取无副作用的`audio_service_session_reports_ready()`，原身份、队列、
  native/SSAP及**父连接退休**检查原样保留；flush仍再次调用同一门禁。
- endpoint只在正常完成、media静止、timer静止及上述门禁通过后，先分批输出journal，
  再走原parent-retired map/ledger/公开报告出口。每次最多一个header/一个record对/END，
  普通Host仍能推进。未允许在STOPPING、仅native TX安静或仅公开RELEASE时输出。
- 原SERVICE_* / EVENT / HOST_STACK_PHASE文本在CONTROL_RECORD元数据后延迟渲染，
  captured_us与顺序保留；输出先后不当真实回调发生时刻。48条不足即观测失败。
- STOP尾帧策略、绝对播放轴、r1/2ms、缓存、空口时隙/PHY、载荷、credit及原native代码不改。

## 已完成软件验证，尚无本候选硬件结果

最终默认430/430、1440池431/431 ASan+UBSan，860工具测试通过，335项组件输入与四份
SDK全部匹配。新模型复用真实endpoint/core/session，验证两次START/STOP尾帧和任务回调，
本地release但父未退休时禁止输出、逐批推进，以及观察器永久RESOURCE失败也不改变真实
服务结果或回退START/STOP热打印。原journal复制/溢出/时钟/错误上下文模型继续通过。
原两角色restart tail JSON重放逐字段不变（G305/T301的真实过期继续FAIL）。

| 同源构建 | 签名镜像SHA256 | 音频SRAM输入段B | 选定OPEN前沿B |
|---|---|---:|---:|
| OFF node1 | 3699da1bbe5a6652abf29bf66a18f215f5d9aea852acb2eeb22dea9a43195813 | 105602 | 2816 |
| OFF node2 | 1e33f2b7bb2fe15ee4c2632e6b0f74dfd1e9afc3f0f7ab0a91461481fd1f5168 | 105602 | 2816 |
| ON node1 | 147f0255d42ffab73bd92b57ee678c8aa050a01a52cfd4c789f49428142d3a0d | 107986 | 2816 |
| ON node2 | 7502b766b2a1811b45c9b32221278a65c03b5dfafa6fda29173970290222c6f7 | 107986 | 2816 |

ON增加2384B SRAM输入段，主要是复用的观察journal；不是扩PCM池或全RAM预算。
OPEN2816B是选定调用前沿，不含所有间接调用、ROM、IRQ/上下文，不是全栈峰值保证。
两ON ELF的14项真实调用边审计通过，包括wire复制和父退休门禁。四份构建exit0。
原始软件/构建/栈/工具及旧结果重放：`artifacts/ws63-audio/baseline-journal-software-20261114-r1/`
的review.json/summary-r2.json；汇总索引在`baseline-journal-evidence-20261114-r1/index.json`。
软件提交号由该目录release-binding.json在提交后绑定，原manifest的dirty来源不改写。
第一次新工具测试误把合法bool True当非法输入导致断言失败，r1原日志保留；r2 860项通过。
软件review原驱动所有检查完成并写JSON后，仅最终控制台打印用了错误key而退出1；
summary-r2读取原完成数据核验，原驱动和异常保留，不重复构建或改写为exit0。

复现构建（只构建，不访问设备；用全新输出名）：

```sh
python3 tools/ws63_audio/build_audio.py NEW --control-node 1 --service-db --service-properties \
  --service-config --service-channel --pcm-session --startup-policy ready-gate \
  --iob-open-lead-events 20 --parent-timeout-ms 5000 --pcm-restart --pcm-baseline-journal
```

node2只改control-node；OFF去掉最后开关。主机仍用test_host.py NEW --sanitize
--temporary-build（另加--pool-1440）。精确argv、源码、ELF/map、签名固件、原始输出均保留。

## 硬件判别顺序

只在已证正常资源退休边界烧录授权两板。使用同HEAD OFF/ON、交替及交换角色，先各一轮，
保留每次失败；观察窗口45s不当实际源持续时间（每端两段约1s，按CYCLE_SOURCE实测）。
每轮分别审首8/live-map/span/readback、EEQ、正常线上START/STOP及同一native通道、
STOP尾帧消费/取消/过期、正式PCM内容、补零/UNKNOWN、TX安全退休/credit/最终RELEASE。
基线journal还必须typed metadata、完整记录/无溢出、原顺序及最终退休输出通过；不伪造
timed START handler，也不以日志观察替代正式PCM回调。原control verdict与旧FAIL全保留。

若尾帧缺口减少，仅支持该局部调度风险消除，有限短测不能证明根因唯一或M5通过；若仍
过期，继续补同板timer触发、Host入口、native/session/core/sink阶段的有界关联。不得移动
播放轴、增加缓存/credit或放宽tail验收来通过。CANCEL/超时/断链/复位、安全、自动恢复、
普通SLE、AUTO实际安装、外部校准时延及长测继续未完成。标准广播D1～D3保持后续工作包。
