# 首事件 map 拒绝的正式故障退休证据

2026-11-13，接续 5226a2d4 / b6c2d2e4。完整 M0～M5 goal 保持 ACTIVE。
本阶段先补齐已验证安全拒绝之后的正式记录；不改变 map 安装屏障、缓存、r1、
本地 2ms、credit、PCM 或无线时隙。没有新增正常建链成功条件。

## 已有证据及缺口

b6c2d2e4 的 G301/T305 空 ISO 一轮原控制及独立 live-map 通过，106事件/端；
G305/T301 一轮仍 FAIL。后者组件 SRAM 故障快照显示：发布时接受 head/revision1，
首事件前 parent revision2 生效，stage11/STALEx、counter_starts0，原生对象后来退休。
证据已封存在 first-map-bind-hardware-evidence-20261113-r1（132/132 哈希匹配）。
快照是离线诊断，不能补造缺失的正式首8/live map/全层资源退休报告。

源码复核发现：非 PCM 空 ISO 调用 session_close 继续真实清理，但没有调用共享
media_quiescent 观测；map 报告只接受 CLOSED，拒绝 FAULTED。父连接失效后，普通
map_snapshot/map_revision/transition 仍严格检查 live 对象，不能读取退休历史。
这解释故障证据出口缺失，不是原失败的无线根因，也不是正常重建已经实现。

## 实现及边界

- ws63_native_iob_config 在现有 IRQ 锁中，仅在首次 stage11 拒绝时复制已经计算的
  ws63_event_map 到已有首故障结构。固定容量1条/安装，不查询新时间、不分配、不打印，
  后续拒绝不覆盖。字段明确是 rejected selection，不是实际安装或 live SED。
- ws63_native_llcp_map_retained 只读取现有有界 recent/timeline，保留 owner/generation
  及精确 revision/instant/map 一致性检查。不解引用已销毁的 native/Host 对象，不修改
  时间线，失败不改输出。仅在显式 LLCP close 前可用。它不能用于 map 准入或安装；
  原 live admission API 及所有检查保持不变。缺失、截断、非单调更新不补造证据。
- 空 ISO 在实际 DISCONNECTED、session_close 后复用 media_quiescent；旧 owner、
  native、TX/RX、回调及队列尚忙则继续 BUSY。没有新增 cleanup、detach、复位、
  generation、重连或成功响应。报告不能授权重用。PCM 继续使用同一既有静止出口。
- 既有 SERVICE_CHANNEL_FAULT_RETIRED 后，任务输出 CHANNEL_MAP_FAULT、
  FIRST_MAP_REJECT、原 FIRST_MAP_BIND/PLAN_MAP、保留父图历史及已有实际事件记录。
  正常 CLOSED 报告入口保持独立，绝不将 FAULTED 改为 CLOSED。阶段非11或没有
  observed selection 时，明确没有对应机制证明。读取失败报告 UNAVAILABLE。
- channel_map_evidence.py 添加 fault_evidence：严格核对退休资源、所有者、原绑定、
  有界历史和拒绝选择。safe_rejection_observed 仅证明这次被保护 program 未进入；
  first_map_change_proven 还要求不同的已接受后 revision/instant/选择。其他原因 UNKNOWN。
  原首事件/首8/live-map 判据和 control-result.json 均不变；有故障记录的轮次仍不能
  observation_pass。资源退休不是 RF 成功或正式 PCM 交付。

## 重现与验收范围

主机模型：

    python3 tools/ws63_audio/test_host.py host-map-fault-outlet-20261113-r2 --sanitize
    python3 tools/ws63_audio/test_host.py host-map-fault-outlet-pool-20261113-r2 --sanitize --pool-1440

工具（只读，输入为已保存 campaign；输出使用新路径）：

    python3 tools/ws63_audio/channel_map_evidence.py EXISTING_RUN > NEW_REPORT.json
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_channel_map_evidence

SDK 复用 tools/ws63_audio/configs/sle-control.json 的 iso_lifecycle。精确命令、315项
源码输入、签名固件及审计由 build_audio manifest 保存；构建/分析不操作设备。
已有 serial_flash 会烧录应用并复位；control_campaign 会复位/运行/采集两授权板。
本阶段没有新增硬件工具。临时编排在 /tmp，归档时保存副本；正式工具/测试/说明入 Git。

模型覆盖：真实 LLCP 历史读出在 destroy 后有效、close 后失效、旧 generation/IRQ/
外任务/无精确条目不输出；真实 start 回调首拒绝复制且不覆盖；fault report 上下文、
owned/native retirement/父历史来源隔离；真实 session 资源非零不输出、静止只输出一次。
Python 反例覆盖缺行/坏形状/错 owner、残留资源、overflow、未settled、已有program、
本地起点不符与选择未变化；不将故障记录拼成 live-map 成功。

本版软件验证、固件哈希、实际硬件轮次及结果在完成后追加。尚未完成正常协议重建、
每角色10轮矩阵和最新320B/10ms PCM；不能以本观测补齐替代这些工作。原 T acquisition
DATA、Host 迟到、TX UNCONFIRMED、E2E、安全、AUTO、完整 SLE 与长测继续独立开放。

## 软件阶段实际结果（烧录前）

最终 host-map-fault-outlet-20261113-r2 为410/410、大池 pool-r2 为411/411，
ASan+UBSan。213项相关工具测试通过（map-fault-tools-20261113-r2.log）。
R1模型4个LLCP变体失败是新测试误将既有故意注入非单调的revision6当成完整
timeline；改为验证revision5可读、revision6只能读latest snapshot而精确条目仍
STALE。未放宽实现；R1失败保留。SDK R1编译后旧审计期待report直接调用status，
因共享函数拆分而失败；审计改为验证正常/故障→共享report→status以及静止出口
→fault report、parent report→retained getter，R1失败和重核结果保留，不绕过审计。

build-map-fault-node{1,2}-20261113-r2 均 exit0，315项组件源码与两个最终模型/
工作树逐项一致；静态SDK及正常/故障报告调用边通过。签名SHA-256：

- node1 bbcd34c65dbf0c03dca15be7eec9ed585a32d239896e78a5331915361e36325f
- node2 7350a3f341b7f1139c3a0e47b6444e5bed0ae894bd4b1bc7b5bd7da079bbdcd3

map-fault-stack-summary-r1.json：选定OPEN仍2816B，不是完整峰值；native start208B、
start_fault_record32B未增长。fault report128B、共享map_report352B、parent_maps256B、
media_quiescent80B、retained getter48B。额外打印只发生媒体静止之后。组件SRAM输入
88647/88635B，writable88619/88607B，较b6各+804B（session+684、native config+120）：
包括空ISO现在真正链接的既有静止统计对象与扩展首故障结构，不是新增PCM队列。
代码/只读113773/111858B单列，不能当RAM；未包含厂商Host/Controller、全部任务栈/
堆、ROM上下文及EM，不称已验证总预算或时延最坏界。

软件证据封存在 artifacts/ws63-audio/map-fault-software-evidence-20261113-r1/index.json。
本节软件阶段没有硬件结果；硬件必须使用已核对镜像并独立保留原控制FAIL/PASS。

## eecbba7d 两角色正式硬件故障证据

使用以上R2镜像，先G305/T301，再G301/T305，各一轮45s完整空ISO采集。
两轮 control_campaign 正常完成但其exit=1表示原控制FAIL；独立map观察exit=1。
编排进程exit0仅表示编排结束，不能当成硬件通过。本阶段没有PCM、debugger
halt/读写/函数调用、额外复位重跑、缓存或无线参数变化。烧录/复位metadata均0，
镜像SHA匹配，两轮原FAIL均保留。

control-map-fault-g305-20261113-r1：两端接受head/revision1、effective37680、
SED ffffffffc3ffffefff0f。首事件时两端均选到revision2/effective45680、
ffffffedc7ffffffff0f，stage11/STALEx、starts0、event0。两端全部 quiet fault
结构/身份/资源/有界历史检查通过，first_map_change_proven=true；不是首次live map
成功，因为两端都被禁止进入native program。原configured plan匹配不改变FAIL。

control-map-fault-g301-20261113-r1：出现有区分度的不对称接受身份：

| 对象 | 构造时接受 | 首事件处理 | 正式故障 |
| --- | --- | --- | --- |
| G301 | head/rev2，effective46880，fcffff0700ffffffff0f | counter0～2三次native program、选择/实际SED及LM回读一致 | 父链清退后stage1/STATE，event3，starts3 |
| T305 | head/rev1，effective38880，feffff0300ff3fffff0f | event0选到rev2/effective46880，stage11拒绝，starts0 | STALE；已记录的选择与G301实际图相同，但未安装为T首事件 |

同一56B wire并未使两个本地接受身份一致。这里直接证明一端开始、另一端被屏障
拒绝的启动竞态；**不能**称为两端已实际使用不同live map，也不能用G单端三次
回读或T的新选择补造双端首事件成功。完整首8、正常READY/RELEASE和矩阵均未通过。
G侧后续STATE是明确记录的另一阶段，不能把它改写成stage11或解释旧T DATA根因。

四个板端均在真实父断开后输出 SERVICE_CHANNEL_FAULT_RETIRED，native/TX/RX/
关联/队列、native RX、TXPD、buffer、TX queued/inflight/DONE全部0；旧fault/state
保持。新fault_evidence完整，但 full_acceptance=false。它只完成媒体静止观测，
不替代完整Host/HCI/SM控制队列退休、堆泄漏/全层资源、正常协议重新建链或RF/PCM验收。

独立二次核查复用analyze_control.native_sed_map：每个接受SED图和三个拒绝选择
都与相应保留protocol map精确转换相同；不是凭revision数值推断跨端一致。原UART
SHA、每端接受/拒绝/实际event、全部transition及转换核查在
artifacts/ws63-audio/map-fault-hardware-summary-r1.json。临时summary的首轮错误
假设capture exit0已作为summary-r1.log保留；实际FAIL exit1核对后输出r2.log，没有
重跑硬件、修改原control-result或放宽功能判据。

硬件归档：artifacts/ws63-audio/map-fault-hardware-evidence-20261113-r1/index.json。
软件提交eecbba7d；本阶段结果的文档提交另行记录。正常重建和每角色10轮仍未完成，
320B/10ms PCM继续等待；没有把这两次故障诊断当作新增通过项。

## 下一步已收敛的接入问题

本地屏障按预期工作，尚未解决建链可用性。源码直接证据：work_open 在原生构造
前调用open_control_release；现有0x22租约是transport/ACK身份所有权，不是父map
procedure到child首事件的共同事务屏障。两端构造时刻不同会分别接受不同head，
新图到达后T正确拒绝，却不能由此自动获得一轮新的成功OPEN。

下一实施需继续核查本机G map producer及其正常FSM排队/取消/唤醒边界，并完成
真实旧资源退休后的正常协议重建（复用已有250ms/1s/4s恢复策略）。不能为避免
此竞态固定等待、禁用分类、吞掉map请求、覆盖已接受plan、清零owner fault或复用
已消耗crypto identity。是否可用正常procedure仲裁由本机ABI/模型/硬件继续验证，
不能将本节观察写成仲裁实现已经完成。旧失败和M0～M5所有门槛保持。
