# LLCP提交token、ACK快照与OPEN控制租约

2026-11-08，接续2e82f64a。工作前Git只剩原.gitignore及20个iso_probe无关文件，
没有运行中的构建/设备实验。本阶段直接接入本机控制桥及正常OPEN，不开启0x25/26
无线更新；旧PCM/补零FAIL及M0～M5目标保持。

## 实际语义与边界

ws63_native_llcp.c的submit在原IRQ生命周期排除区中保存generation、caller scope、
procedure及只在真正fsm_send_msg发布时递增的serial。旧API仍传scope/procedure0，
也有本机publication serial；新send_owned/reject_owned要求实际父代次、非零ISO scope/
过程号及固定绝对deadline。scope/procedure在该父上按字典序前进，失败不消耗token。
这只是本地sideband，不添加到标准LLCP、PCM或DLI报文。

| 阶段 | 记录/约束 | 不代表什么 |
| --- | --- | --- |
| 提交成功 | 保存原始token，接管固定控制租约；实际wire bytes不变 | 没有证明空口、peer参数接受或生效 |
| 原生ACK钩子 | 已有ACK入口校验该binding/env及实际退休报文字节；在下一Host poll把原token复制成回调快照 | 不套用IOB TXPD未知位或把控制ACK当SDU交付 |
| peer reject/unknown | 在原生RX入队时复制当次候选token，强度为REJECT_CANDIDATE；无活跃匹配发送/租约则NONE | 线上只有被拒opcode，没有事务号，不能证明跨过程拒绝归属 |
| ACK派发完毕 | TX可quiescent，但租约仍独立持有，阻止本适配器下一发送 | 不表示更新/ISO资源/定时器退休 |
| release_owned | 同Host、精确token、无待TX/ACK/队列/回调；dead父还需event及LM皆无 | 只释放该控制租约，不替代原生更新或SM完整fence |

回调中delivery()只读取**当前回调实例的已复制快照**，不会读随后新发送的当前token。
测试包括ACK回调发下一条legacy包后，旧已入队拒绝仍保留旧serial。取快照仅允许正确
Host/父代次、当前binding回调上下文；失败不修改输出，不在ISR执行应用逻辑。
一个binding仍四个ingress槽，两处binding，单笔native TX；没有PCM池、credit或队列
数量扩容。元数据固定有界，ISR只多复制值。租约只约束本扩展桥，不是所有厂商LLCP
服务的全局互斥或未来airtime预约。

新deadline是Host→nativeFSM提交门槛：分配前和最终发布前复核真实TCXO；分配后若
过期、时钟回退或父失效，用相同fsm_msg_buf_free归还未发布消息，不消耗序号或更新
caller输出。不能由此宣称报文会在deadline前完成空口发送，或授权某个无线instant。
未来原生arm仍要在其最后实际生效边界检查最新时间、父窗口和资源。

强度边界不能隐去：ACK关联沿用已审计本机ACK钩子、binding及报文字节比较，不证明
全部Controller/ROM晚生产者fence或不可能的坏回调。scope来自上层真实ISO epoch，
传输层不自行猜ISO身份。peer拒绝候选不能直接交给audio_iob_update_owner的“精确
REJECT token”路径；正常事务的拒绝/碰撞与模糊结果清理还需单一服务所有者适配。

## 正常OPEN已使用owned接口

service_channel的G ESTABLISH与T的unsupported-ESTABLISH拒绝现在使用owned发送，
scope=真实work.epoch，procedure1。ACK必须与OPEN原generation/scope/procedure/serial
以及owned/ACK类型完全相同，错误token不能置acked或构造IOB。ACK后由正常Host work
显式release，成功前不进入构造/参数标签阶段。T正常仅接收IND，没有虚构出站token。

停止/取消/父断开仍先禁止业务，不因清配置假报控制资源退休。持有token阻止unbind；
若binding已关闭，只有原generation的完整LLCP quiescence才可清本地held。parent dead
但LM还在时，release和close均不能绕过该租约。普通控制callback也校验ACK快照的
opcode/generation/nonzero serial及association，保留原日志格式，不增加活动PCM打印。

这让真实建链路径使用同一生产者元数据和租约，而非只增加未调用API。没有把OPEN
伪装成UPDATE；更新owner本身仍未实例化，原子安装/扩展ordinal/新旧时间轴/nonce连续性
与readback尚未接入，不能宣布业务AUTO或0x25/26切换完成。

## 软件验证与开销

最新host-llcp-open-owner-20261108-r3为409/409，大池对应410/410，ASan/UBSan。
真实native_llcp.c在4种clock宏组合覆盖：wrong owner/gen、上下文、分配失败、
分配中跨deadline/回退/父变化且归还未发布消息、固定wire长度、只在发布时消耗serial、
ACK未消费/回调/已入队旧响应时的释放门槛、metadata不可被新TX改写、候选弱关联、
scope/procedure重复、错误旧ACK、owned reject及LM残留。新增实际service目标覆盖
错token拒绝确认、release背压阻止构造、取消和完整父缺席后清理。

前两组token模型和open-owner r1原日志保留；open-owner r2新增测试target漏planner
依赖而链接失败，r3只补主机CMake依赖。六SDK已成功，无生产C/H改变，没有重复构建
相同固件：SDK快照312项C/H/CMake中311项与r3逐一相同，唯一差异是不用来构建SDK的
主机CMake测试依赖；实际SDK输入component.cmake未变，manifest和差异列表均保存。
107项配置/campaign/参数/timeout工具通过，新增transport版本严格typed0/1、两端一致，
但不要求PCM：ordinary SLE也使用它。native_llcp_tx_identity_version=1表示生产者/
ACK callback guard版本，**不是更新支持或owned路径已硬件通过的声明**。

六份build-llcp-token-{ssap,iso_lifecycle,pcm320}-node{1,2}-20261108-r1均SDK exit0；
每份host-link-audit的实际llcp_event→delivery调用边通过。四份ISO/PCM stack_audit
成功，静态所选OPEN路径2688B；不机械累加顺序路径，不当作间接调用/ROM/IRQ峰值。
node1 .su：native LLCP poll320、owned send128、submit80、delivery32、release32、
llcp_event64、service ACK检查48B。node2增量缺相应新.su即缺失，不写成0。

空ISO node1对比旧2e82阶段镜像的两个明确对象：LLCP .bss.links从0x720到0x820
增加256B；service channel从0x62d8到0x62f0增加24B，合计280B元数据静态增量。
新空ISO组件SRAM84023/84011B，PCM320两端99693B（writable99665）；这些不是厂商
Host/Controller/任务栈/堆/EM总预算。代码/只读单列，不能混作RAM或动态峰值。

## 证据与复现

软件证据artifacts/ws63-audio/llcp-token-software-evidence-20261108-r2/index.json，
包括SDK/ELF/map/固件SHA、源码快照、全部模型/链接失败、静态审计、工具和命令。
初次stack_audit命令把输出写成非artifacts路径而被参数校验拒绝，两个失败日志保留；
后四份使用正确路径。没有把工具调用错误当成硬件失败，也不改旧判据。

```sh
python3 tools/ws63_audio/test_host.py NEW_NATIVE_TOKEN --sanitize
python3 tools/ws63_audio/test_host.py NEW_NATIVE_TOKEN_POOL --sanitize --pool-1440
python3 tools/ws63_audio/stack_audit.py BUILD_DIR artifacts/ws63-audio/NEW_STACK
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/llcp-token-software-evidence-20261108-r2/index.json
```
SDK用Git内sle-control.json的ssap/iso_lifecycle，PCM320用同一公共service flags，加
--service-channel --pcm-session --startup-policy ready-gate --iob-open-lead-events20
--parent-timeout-ms5000 --pcm-duration-ms3000；实际带空格参数以各driver-command.json
为准。工具README记依赖/输入输出；构建、主机测试、审计、验证均不操作设备，只有
serial_flash/control_campaign会在授权的两设备安全边界烧录/复位。

本节软件阶段尚无新两板结果。下一在冻结固件上完成普通控制/空ISO角色交换和正式
320B/10ms PCM回调回归，分别保留原control判据、资源账、真实源时长与未覆盖项。

封存纠正：r1在建立索引时把相对路径当作绝对路径处理而退出，未完成验证；
保留r1目录及Traceback。r2统一resolve路径后另建索引，包含r1失败材料；不覆盖
原始模型、构建或实验数据，也不收录自身仍写入的stdout日志。

## 2026-11-13 更新传输桥接接续（尚未启用生产更新）

ws63_native_llcp_send_update_owned只处理正常0x25/0x26，传输procedure在同一锁内
从真实binding floor分配，不等同于update owner本地sequence。失败不消耗floor，
不接管消息；分配前后有界child guard及最终TCXO期限仍执行。旧owned/legacy
接口不改lease语义；新control_idle比tx_quiescent额外要求无lease、OPEN hold及
入站队列。dead binding的实际FAULT回调允许读取generation-only快照，回调外
仍拒绝；不能借此读取已销毁native对象。

ws63_native_iob_update_control.c绑定保存的原token与owner sequence，RX不伪造
procedure，弱拒绝不提升为精确REJECT，清理只释放自身租约。真实ACK字节/环境
关联强度仍受上文已审计边界限制；没有宣称所有坏native生产者已被证明不存在。
G/T实际LLCP消息链主机模型417/418、112工具及四SDK通过，默认未注册新桥接，
实际Controller更新/回读与AUTO仍未实现。详iob-update-owner.md最新节的来源、
源码、镜像SHA和完整软件证据，不能以提交接受或资源退休代替更新生效/对端交付。
