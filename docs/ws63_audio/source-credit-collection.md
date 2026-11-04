# 源生成前收集安全退休的 TX

2026-11-04，基线 `8e79914c3`，ACTIVE WS63 PCM goal 的持续供给小里程碑。
主目标48kHz/24bit/stereo、5ms/1440B、4MHz、双向加密与≤30ms不变。

## 证据和预算执行的关系

3322／3372参考已在 `8bc85e9eb` 复现，`8066c924c` 接入统一方向／事件／父窗口预算，
`06aa6425a` 组合业务查询与逐SDU服务模型。见[时隙预算](radio-slot-budget.md)、
[业务预算](business-slot-budget.md)和[标准时间轴](periodic-service-budget.md)。
本次复核参考30份输入、24份输出哈希，零不匹配；复用已完成提取，不重复拆库。

| 证据级别 | WS63选择／实现位置 | 验证边界 |
|---|---|---|
| 参考D/I：Host组字段250us、内部×2；完整包时长加间隔／对齐、累计跨度 | `audio_iob_budget`／`audio_iob_business`分开SDU、组、NSE、新包、方向、父保护和期限 | 几何已实际执行；业务planner、A/R执行、多SDU及AUTO未接入 |
| 参考D/I：资源退休／credit与发送结果分开；部分完成通知交任务 | 源任务经session／service取真实DONE，再正常公开Host poll | 不复制参考ABI／队列／ACK语义；TX仍UNCONFIRMED |
| WS63硬件D：旧T301一次NO_CREDIT处于同票退休与取回之间 | 在实际生成前、公开credit为0时有界收集 | 只解释一个已采样区间，不解释全部拒绝／RX错误／补零 |
| S：收集后复核STOP／fault，不增加credit／队列／60ms缓存 | `pcm_endpoint_poll_owned`→`audio_ws63_host_collect_retired` | 主机竞态模型通过；软件提交时尚未烧录，硬件另记 |

原失败保留：`control-timed-rx-g305-20261104-r1/23121301.uart.bin`。
ticket294提交6552074us、装载6556362、退休观测6570836、源尝试6571618、取回6572282。
源尝试在退休后782us／取回前664us；同票native持有14474us、DONE等待1446us。
均为本地时钟区间；旧驻留行没有独立stream代次，不泛化为完整占用或空口因果。
其余三次拒绝保持未解释，原工具及原总FAIL不覆盖。

## 实现和所有权

`audio_ws63_host_collect_retired`限定所属Host任务，拒绝ISR、公开poll回调重入、旧stream、
pending／fault／非STREAMING状态。credit正数不收集；为0时每次最多取两个实际DONE，
再正常`audio_ws63_host_poll`处理安全、peer STOP、slot释放和任务应用回调。
INFLIGHT不提前释放，不重试提交、不延长期限。回调可异步STOP或消耗归还的credit；
端点收集后重新检查生命周期，再生成。错误仍保留，不将资源退休改报空口成功。

`ws63_service_channel_collect_tx`复用完成消费者、task及busy约束；核对native owner与
已知source generation后通知现有bridge。旧诊断generated_valid=0不伪造精确源时间。
每stream重置5个SOURCE_CREDIT计数，退休后只输出一次；TX_RESIDENCY_ORIGIN记录最长票
自己的source generation／ticket／valid，最长票可能属于早先stream。旧行格式不变。
paired `pcm_source_credit_audit`才要求新行；旧manifest输出不新增总字段。
观察工具区分记录自洽、zero-credit分支、实际take、credit增加；0次不证明竞态被触发。
credit增量还可能来自已排队公开完成，不强制等于本轮native take。

## 软件验证和构建

- 默认 `host-source-credit-20261104-r4` 192/192、大池 `host-source-credit-pool-20261104-r4`
  193/193 ASan+UBSan通过。实际core／platform配合模型DONE晚到，覆盖无DONE不归还、
  回调STOP／重新提交、安全丢失后只回收、错任务／ISR／重入／代次及2次take上限。非RF。
- 工具110项通过：observation47、PHY13、profile35、stack7、campaign8。
  新PHY夹具初次重复END失败保留r1/r2；修正单一END所有权，生产门槛未改。
- SDK `build-source-credit-node1-20261104-r1`／`build-source-credit-node2-20261104-r1`通过，
  清单403/403、395/395，各219个C／头文件与主机测试及当前实现相同。
  signed SHA分别为
  `0ea4fd6cd2eb83fa05cfe1b503f50efb8ae582367fbc696d02618fa9d378f611`、
  `bf12f4af9633f6421461a7d867042254e24314590d924958cb5cb885895fccc7`。
  仍为1440B/10ms/mono、PSK4M、14/13方向槽、60ms缓存中间诊断，非最终5ms/stereo。
- 音频SRAM输入123980B（RW123966B），node1／2非SRAM代码／RO145807／145945B；不含
  厂商对象、padding、堆、任务栈、EM，新增48B不是完整整机预算。
- 实际Host收集链入口32+session尾调用0+channel32+completion128+take32，选定驻留224B，
  不含ROM／间接callback完整峰值。源入口128B，但outlined跳转处SP未知，完整source
  路径预算保留null，不机械报352B上界；公开poll为顺序独立分支。OPEN2720／构造2880B
  不变。`.su`只代表新编译报告，增量构建不冒充所有函数重新编译。

软件索引 `artifacts/ws63-audio/source-credit-evidence-20261104-r1/index.json`保留源码、
工具、文档快照、原失败、成功日志、测试／SDK／栈审计、复现命令和提交回执。

```
python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
python3 -m unittest discover -s tools/ws63_audio -p test_pcm_observation_evidence.py
python3 -m unittest discover -s tools/ws63_audio -p test_phy_evidence.py
python3 tools/ws63_audio/stack_audit.py BUILD NEW_AUDIT_DIR
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/source-credit-evidence-20261104-r1/index.json
```

下一步设备空闲后做正常协商、正式PCM回调、双物理角色和STOP／资源对账。单轮分支未
执行不能宣布竞态硬件修复。真实业务预算执行、A/R时间映射、多SDU／flush、AUTO及
正常切换回退、30ms／99.9%、安全恢复、普通SLE和M0～M5长测继续未完成。
