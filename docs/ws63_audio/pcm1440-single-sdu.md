# 1440B 单 SDU 受控候选

2026-11-04，基线257c9051。主目标仍为48k24双声道、5ms/1440B、双向加密、≤30ms及真实
业务AUTO。本候选用**48k24单声道、10ms/1440B**隔离验证完整单包尺寸，保留单新包/组。
它不满足最终格式/速率/期限目标，不替换320B/10ms/60ms对照或原M0～M5验收。

## A：准入、协议字段和完整 core 模型

新增私有编译开关`WS63_AUDIO_PCM_1440_SESSION=1`。依赖显式1440B池、secure和PSK4M，
本阶段只由隔离CMake测试启用；SDK构建/采集入口尚未开放它，未生成/烧录高格式固件。
默认源码路径保持旧能力，普通1440B pool-only构建仍发送320B。

| 项目 | 本候选的明确选择 |
|---|---|
| Codec/布局 | PCM，48kHz、24bit signed LE、mono None Location、无SDU时间戳 |
| 业务周期/长度 | 10ms、480采样点、1440B；每方向100SDU/s、1.152Mbps纯PCM |
| 无线 | 标准frame2、4MHz、MCS10、16:1 pilot、CRC24、MIC4 |
| SDU/PDU上限 | 1440/1447B；保守PHY预算含MIC为1451B，不给PCM添加私有头 |
| 完整帧时间 | 已有PSK计算器1403.25us，取上界1404us；125us间隔后取整13槽/方向 |
| 事件/组 | 26×125us=3250us，一个事件/10ms组、new1/flush1 |
| 父链/相位 | 仍按实际parent重查，原前/后保护及T提前500us规则不删除 |
| 数字缓存 | 仍60ms对照；不以本配置判定新30ms目标通过 |

`audio_pcm_default_format()`统一选择初始化/源/服务推荐的本地首选格式。
开关启用时`audio_pcm_validate()`仅准入上述1440B格式，发出的rate/depth/最大SDU能力为
48k/24bit/1440；默认仍16k16及旧最大值。`audio_as_pcm_maximum_supported()`统一服务
能力编码、owner和配置planner的本机尺寸集合，避免一处通过而另一处仍写死640。
profile v6从同一组常量生成本地提案和peer比较；fmt不支持与parent当前资源不足分别返回。

标准PCM配置仍30B，完整codec/QoS/metadata仍67B，控制消息并不携带1440B音频。
源/宿位置仍是mono None Location。STORAGE在此模式明确标`pcm1440-experimental`，
FORMAT另报rate/bits/channels/bytes/period与显式开关；不继续写“capability=unchanged”。

隔离测试`pcm1440_explicit_service_and_native_translation`使用完整core源码列表及同一组
宏，独立于默认640B core库，避免池ABI混用。测试直接执行真实CONFIGURE方法和编码器、
双方向提案与原生translate_owned、公开audio_request/submit/RX/consume/STOP/RELEASE，
无需注入core.format或越过CONFIGURE。transport和parent来自模型；未调用ROM构造/调度。
其unused native START边界由function-sections/GC丢弃，不得把链接成功称作原生安装成功。

包括：独立codec能力/配置字节向量、错误媒体实例ID返回带附加信息的0x89且不发布AP，
实际注册ID配置成功、双G/T方向13槽/资源结果、12槽不足拒绝及parent保护不足返回RESOURCE。
1440B提交与接收均在复制后覆写调用者缓冲，随后验证借用、任务回调及消费内容；
退休仍UNCONFIRMED、credit归还及停止后占用0。无配对/空口/加密效果或时延硬件证明。

## 已执行验证

- `host-pcm1440-admission-20261104-r5`：143/143默认ASan+UBSan组。
- `host-pcm1440-admission-pool-20261104-r2`：144/144大池组。两套均包含独立高格式core。
- 初次失败r1～r3保留：fixture误用TX完成函数名、媒体实例ID/附加信息bit7、backend
  request的generation/token参数顺序。修正fixture遵循实际API，未放宽产品检查或改原失败。
- `build-pcm1440-admission-baseline-node1-20261104-r1`只构建**默认320B**对照，425项
  清单哈希匹配。signed SHA256
  `1e79b12cc6fe63fbd512c932c6b6518f00a514bd89477bef9f1f98b8f154b50a`。
- `stack-pcm1440-admission-baseline-node1-20261104-r1`：所选OPEN2608B、音频SRAM输入
  119404B/可写119390B，代码/只读138994B另计。不是高格式固件预算/实际栈水位，也不是
  ROM/间接/上下文/厂商堆栈/Controller EM完整上界。

复现：`python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]`，不访问设备。
源码、原始失败/通过日志、baseline构建/ELF/map及哈希索引在
`artifacts/ws63-audio/pcm1440-admission-evidence-20261104-r1/`，commit.txt定位实现。
本轮未操作板，当前dfab39dd硬件结果不计本增量验收。

## B/C：下一步实际接入与验证

1. 构建器提供显式实验开关，强制secure/align4/layout/1440池；把完整格式、候选ID及flag
   写入两端manifest，默认重新清零开关。统一施加到全部component core/platform/app源码。
2. 采集前校验两端格式/开关一致；独立证据工具按完整格式生成紧凑PCM/CRC，保持旧结果
   和旧profile判据，不能让未适配的16bit验收器错误解释24bit。
3. 两端SDK高格式候选及native安装模型/栈审计通过后，本地提交，再按授权烧录和正常协议
   建链。全部成功来自正式任务应用回调；记录供给、退休/credit、RX、消费、原生错误和回收。
4. 交换物理角色；失败原样保留。单SDU尺寸通过后再补多个SDU/组的实际新包计数、39bit
   安全、flush实参语义、收集/供给相位及逐帧期限，然后接真实planner/变更事务/AUTO。

B/C及1440B空口尚未通过。停止/异常/安全/SLE/长测及最终48k24 stereo5ms/30ms要求继续未完成。
