# PCM 标准字段与本机执行能力分离

2026-11-04，基线3990d9e4。本轮完成配置编解码的表示层；没有烧录或扩大本机能力。

## 依据与字段

本机主文档：T/XS 30003-2025 V1.1.0，`opensparklink/sparklink-standards/30_基础应用层/`
下的音频流配置与传输管理PDF，SHA256
`618658ad50cc9fd7ebf6ac1553c32dfcabc6ee8e84e90869ef557f6cf430924d`。
复用`artifacts/ws63-audio/radio-reference-20261102-r2/T-XS-30003-2025_V1.1.0_.txt`，
SHA256 `2ea583928eb50ab961a02dcbd3ce025e348efc750104f974bcf9ccdd51810c58`。
表62～74/§11.1.4和表31分别给出能力、配置及通道位置；不将Hi3322内部字段当标准枚举。

| 含义 | 配置值 | 能力值（不同编码） |
|---|---|---|
| 16kHz／48kHz | 表68枚举2／7 | 表62位图bit2／bit7 |
| 16／24／32bit | 表69枚举1／2／3 | 表63位图bit1／bit2／bit3 |
| 单声道 | 表70类型1＋8字节None Location位图0 | 表64最大通道数量至少1 |
| 本实现选定的双声道 | 表70类型1＋M+030/M-030位图0x18 | 最大通道数量至少2，仍需位置/配置交集 |
| 有符号整数／小端 | 表71/72枚举1／1 | 数据类型bit1／字节序1或2 |
| SDU长度／无时间戳 | 表73两字节LE／表74枚举0 | 表67最大SDU，不是任意组合支持保证 |

双声道lane0=M+030、lane1=M-030是本组件选定的规范布局，不声称是标准唯一排列或音频HAL
已经映射的左右声道。当前format结构只有通道数，无法保存任意位置位图，因此只接受None
Location或0x18；其他合法标准位置返回UNSUPPORTED，不能丢弃位置信息后擅自改成0x18。
默认服务音源/音宿的位置和能力仍为原单声道子集，未因此发布双声道支持。

48k24/双声道/5ms/1440B的独立配置向量（30B，无PCM私有头）：

```
01 01 07  02 01 02  03 09 01 18 00 00 00 00 00 00 00
04 01 01  05 01 01  06 02 a0 05  07 01 00
```

周期不在该codec配置中单独编码。解码器以`SDU/(通道数×样本字节数)`得到采样帧数，
再由采样率推导精确整数微秒时长；QoS周期仍是独立字段，服务层继续核对两者。
相同1440B在48k24单声道是10ms，在双声道是5ms；720B双声道是2.5ms。
24bit按3字节，不接收以4字节DMA槽填充计算出的伪长度。

## 实现与安全边界

`core/audio_pcm.c`的配置编码/解码及peer能力比对现在可表示16/48kHz、有符号LE16/24/32、
上述一/双通道布局和精确整数时长。输出失败不变，严格处理重复TLV、长度、未知枚举及时间戳。
这是选定的标准表示范围；不把拒绝的其他标准合法形式判成芯片不支持。

`audio_pcm_validate()`仍只准入现有16k16单声道10/20ms。发出的本地能力字节保持原样；
`audio_request()`、完整配置编码及WS63 profile准入继续拒绝高格式。在
`audio_as_plan_configure_checked()`增加显式本机格式检查，使广义wire解码不能绕过执行策略。
主机用合法48k16/单声道/3ms/288B验证：虽小于原320B容量，分步和全参数CONFIGURE仍返回
codec配置失败，保留/回滚状态，未调用后续准入回调，更不会延迟到OPEN才拒绝。

未来1440B正式候选需要真实profile/容量/能力/位置属性/端点/校验器一起接入。仅本轮API能
编码1440B或2880B，不能直接改变SDU池、DLI上限、原生分片、组内新包/安全计数或无线时隙。
业务驱动AUTO和48k24双声道30ms目标保持未完成，不使用这份表示层结果代替硬件验收。

## 验证与复现

- `host-pcm-wire-20261104-r2`：142/142 ASan+UBSan大池组。
- `host-pcm-wire-default-20261104-r1`：141/141 ASan+UBSan默认池组。
- 新`test_pcm_wire.c`含独立30B向量、48个格式/周期组合、65520B codec-only边界、截断/
  容量哨兵/无效字段/非整帧/非整数时长、peer能力缺项及分步/完整配置的本机策略隔离。
  r1也通过；r2增加完整CONFIGURE回滚和不调用准入的验证。
- `build-pcm-wire-node{1,2}-20261104-r1`：两端SDK构建。签名哈希/清单及完整命令在证据
  summary.json/manifest.json。构建仍协商320B/10ms/60ms，未烧录。
- `stack-pcm-wire-node1-20261104-r1`：选定OPEN驻留2608B，组件SRAM119404B/可写119390B
  不变；代码/只读138427B另计。入口帧decode112B、encode80B、measure32B、configure368B，
  不能机械相加为峰值；不含完整ROM/间接/上下文、厂商堆/任务栈/EM或新实测水位。

```
python3 tools/ws63_audio/test_host.py NEW --sanitize --pool-1440
python3 tools/ws63_audio/test_host.py OTHER --sanitize
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/pcm-wire-evidence-20261104-r1/index.json
```

命令只构建/运行模型或读证据，不访问设备。源码、原始主机输出、SDK/ELF/map/固件与标准
哈希检查索引在`artifacts/ws63-audio/pcm-wire-evidence-20261104-r1/`，commit.txt定位本轮实现。
上一轮dfab39dd两板结果不算本增量的硬件验证，失败及原总FAIL均保留。
