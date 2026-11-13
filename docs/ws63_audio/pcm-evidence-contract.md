# PCM 分维度证据与实际源时间契约

接续 c618c6f4。开始前 HEAD/status 与进程已核对，无运行中的硬件实验/构建；原
.gitignore、.agents/、openspec/ 及20个 iso_probe 文件保持未动。本次只读重放已有
采集，不复位或烧录，不改 PCM/cache/r1/2ms/credit/无线参数，也不缩小 M0～M5。

## 直接证据与本次选择

2fa777b2 两角色最新320B/10ms PCM已完成首图和资源门槛，原总FAIL仍保留。
五项失败分开解释：TX结果未知；三种旧输出顺序检查；实际生成/计划origin判据。
不能把它们合并解释成PCM未交付，也不能因已有1192个正确正式回调而忽略六次
补零、四条native原始错误、STOP取消或尚未证明的时延/交付率。

本阶段源码提交6161a93154b71cbdbfbed9f7354c928498d1354f，封存入口
artifacts/ws63-audio/pcm-contract-review-evidence-20261113-r1/index.json；39/39项
SHA核对通过，含源码/工具/命令、五份原始输入与独立重放结果。没有新固件。

源码 audio_pcm_endpoint.c 的生成循环实际执行 source_pcm_frame() 后读取本机
TCXO，作为 generate_done 传给 audio_submit_before；scheduled独立等于
origin+index×period，原截止时刻仍是scheduled+100000us。SOURCE_SAMPLE记录实际
generate_done/调用前/返回时刻，SOURCE_SCHEDULE保存原计划及期限，TX_ORIGIN与
TX_STARTUP继续记录同ticket的原生接受/装载。真实源时长来自SOURCE_RUN首末完成
观测，不是TRACE、45s UART窗口或最后打印时刻。

现有source_origin_observation要求首个generated==origin，这是历史判据，不符合
当前实际时间语义。保留其FAIL和原JSON。新增pcm_review.py独立审查这些已存在的
记录，不改原analyze_control输出/退出码，不改实际时间或把新的时间目标写回设备。

## 审查版本1，适用范围明确

只接受显式构建选择的默认非cold、单流、明文16kHz LE16 mono、320B/10ms、60ms
对照档；retired_report_version2、time_observation_version1及tx_origin_audit必须
声明。安全/多次启停/其他包长缓存仍使用各自工具，本工具不宣称通用或完成支持。
依赖Python3和现有ws63_audio解析器，不需要SDK、调试器或设备权限。

```sh
python3 tools/ws63_audio/pcm_review.py \
  artifacts/ws63-audio/control-initial-map-refresh-pcm320-g301-20261113-r1 \
  > artifacts/ws63-audio/UNIQUE_REVIEW.json
PYTHONPATH=tools/ws63_audio python3 -m unittest test_pcm_review
```

输入为完整campaign.json、原control-result.json和两端UART；标准输出为独立JSON。
只读重算必须与原control JSON相同，否则拒绝解释；同一reset后的唯一PCM boot、
map/PCM选择SHA必须一致。工具不证明固件来源真实性，仍须结合现有软件/烧录/
矩阵索引与实际固件哈希。exit0和review_complete仅表示已生成审查，绝不表示PCM
通过；输出始终full_acceptance=false，legacy_total_pass保留原值。

## 输出／所有权与时间契约

- report_contract v2：复用所有既有capture边界、容量、代次和所有权分区方程，
  加入公开汇总对账。真正RELEASE及REPORT_CAPTURE后可以输出已有有界栈样本；
  它们并非全部在父断开之后，不能将它们重命名为post-parent bulk。批量TX/RX/
  map报告仍必须在实际父断开/配置清理之后，且匹配同一capture/emit及安装身份。
  新审查只明确这套已有输出顺序，不接受先输出再完成、错owner或缺失/溢出。
- source_contract v1：复用native_tx_origin_observation、SOURCE_RUN与旧phase检查；
  按实际generation/ticket/index关联，scheduled必须等于origin+index×period，
  实际完成不得早于自己的计划，原生metadata必须等于真实观测；原期限不能变。
  API返回可能被抢占，因此不发明“调用返回早于原生接受”的错误前置关系。
  first_us与首个已采样index相同时要一致；记录偏差而不设新的隐含容差。
- 时钟观测含调度/抢占，不是纯CPU耗时或物理误差界；四个源样本不是全程上界。
  没有跨端相减，未行使的消费时延ledger保持NOT_PROVEN/未行使。
- 提交、TX安全退休/credit、公开结果类别与对端应用交付分别报告。复用现有
  TX_OUTCOME，UNCONFIRMED不变，期限/取消/已知失败分列，不将取消称为空口失败。
- 正式回调数和端点逐帧内容检查保留，四个CRC样本由原Python解析器独立验证；
  不是完整载荷捕获。消费、STOP取消、补零单列；缺少逐次原因的补零仍UNKNOWN。
  原始native状态不命名为CRC/MIC/flush。没有总的“新PCM PASS”布尔替代M5门槛。

## 本次验证与证据

146项相关Python测试通过（pcm-review-tests-r3.log）。新反例覆盖：旧顺序仍FAIL、
缺parent退休、过早/重复导出、错installation、坏capture时刻、资源分账不闭合、
公开汇总失败、实际源/计划phase不一致、扩展期限、错generation/时钟、无时延
样本、typed版本错误、不支持profile、只读reset选择和legacy重放不一致。
没有改C/H/CMake，不重复此前411/412主机模型、六份SDK或硬件矩阵。

pcm-contract-review-replay-r1.json记录五份已存在采集的命令、原输入SHA及输出SHA：

|采集|新审查范围|原总结果|
|---|---|---|
|initial-map-refresh PCM G301、G305|report/source契约、正式短测交付与安全退休有据|均FAIL，未重写|
|post-parent-report PCM G301|同上，历史数据只读重放|FAIL，未重写|
|post-parent-report PCM G305|无完整child/首事件证据，拒绝绑定|FAIL，未重写|
|retired-report v1 G301|不支持的旧输出生命周期，拒绝套v2|FAIL，未重写|

当前两轮四端首个实际生成相对计划分别+823、+784、+864、+825us；每端保留前四个
实际偏差，不称标准容差、周期锁定或最坏界。四端已接受300/303/300/303 SDU均为
UNCONFIRMED，已知本地非成功类别0；不由此认定空口成功。六次补零仍无本轮逐次
完整证据，消费时延ledger samples0，不能认定按期限99.9%或E2E≤100ms通过。

后续优先把既有有界zero观测链接入默认320B路径，补齐缺口的同一帧身份与最终
消费决策证据，再继续真实协议更新、持续PCM、安全、恢复、普通SLE及长测。
这次契约校正不改变任何原FAIL、业务期限、首事件图门禁或既定验收要求。
