# 接收 PDU、事件组与 SDU 身份

2026-11-04，基线 `cfaec6cc3`，当前 ACTIVE WS63 PCM goal 的时隙执行工作包。
3322／3372 排表与单位已复核，见 radio-slot-budget.md；本次不重复拆库或重做固定表。
统一完整 PHY／slot／父窗口计算已经执行，业务 service 模型尚未进入生产 planner。
本次将接收身份接入真实 Host，准备按接受的 G instant 执行交付，而非借用可变 T 接收窗口。
仍保持1440B/10ms/mono、14/13槽、BN1/FT1、A=R=0及60ms缓存；不是5ms/stereo/AUTO通过。

## 本机证据与边界

复用 `artifacts/ws63-audio/abi-psk4m-opportunities-20261104-r1/`，重新核验5份相关函数
反汇编与本机原库，6/6 SHA一致；核验记录在本次软件证据的 reused-abi-integrity.json。
原 `libbgtp.a` SHA为
`017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。

| 证据级别／来源 | 当前解释及实现 | 尚未证明 |
|---|---|---|
| D/I：get_base +0x30..0x54，读取SED70/72/74低7位 | RX batch counter为39bit；air control位3..7为组内PDU ordinal，真实rx()使用两者 | 不代表nonce完整审核或FT>1重传头的原始收集组 |
| D：init_link_param +0x6e..0xb8，TX/RX基数置0／高7位清0；I：cal_basecnt扩展事件计数并算max(E+1-FT,0)×BN，set_basecnt保存该值 | 当前BN1/FT1用原生零原点；不得在START重设，也不从首个PCM反推 | 原生事件与SED基数的相位关系仍须两板独立观测；不提前扩大准入 |
| D/I：软件TX后增计数与SED线上基数分开 | 使用原生RX基数，不使用TX软件后增值；TX_STARTUP的raw=1是valid标志 | raw=1不能解释成ordinal1 |
| D/I：实际ACB时间关联由ws63_native_llcp_event_time投影 | 记录raw radio时间、规范化local、G域remote、reference sequence和组内相位 | 没有未来clock error／rate上界，不是两板TCXO同步 |
| U：RX快照中的SED76／group_counter | 保留原值及匹配计数，不作准入或成功门槛 | 尚未独立确认其语义，不能命名成保证的组原点 |

## 运行实现

`audio_iob_periodic_identify`接受明确的原始收集组基数及其原点，按实际wire计算：

- N=group/SDU period，F=ceil(SDU/PDU)，要求BN=N×F；base相对origin整组对齐。
- counter=base+ordinal，group=(base-origin)/BN，position=ordinal/F，fragment=ordinal%F。
- SDU=group×N+position；G域group start=(accepted instant+group×group ticks)模30bit。
- delivery=group start+A+(FT−1)×group+position×SDU period，保留125us以内fine。
- 检查完整39bit batch边界、ordinal及编码容量，失败不修改输出；无堆、设备、回调或proof。

宽N/F/FT算术是主机模型，**不是原生支持声明**。FT>1必须另证当前RX base指向哪个
收集组；不得把flush head或重传窗口直接送入此函数。

`ws63_service_channel.c::rx→receive_identity`在原序列化Host任务真实调用。有效单包键
仍为原base+ordinal；新增非法ordinal／布局拒绝，既有所有权、PCM和任务回调不变。
每次保留有界计数，首次4条只保存metadata与各自native代次、公开stream代次、OPEN epoch、
完整profile。raw fine=125严格进位，fine>125记clock error；不丢弃原值。
时间投影缺失／event不匹配／phase不在组内仅记录，不改变当前LOCAL交付，也不授权非零A/R。

所有计数饱和显式标记；没有额外PCM队列或逐帧打印。仅media实际静止后输出
RX_IDENTITY_SCOPE／RX_IDENTITY／TIME／PROFILE。固定记录在session所有者内，不用无保护全局临时区。

## 独立观察与验证

新manifest显式声明 `pcm_rx_identity_audit`，两板必须一致且是PCM session。旧manifest
不要求新行；两份已保存radio-task-clock硬件完整JSON重放相同。
`rx_identity_evidence.py`从**实际接受的56B IND**独立解码，核对一次正常OPEN／stream、
唯一4条各类记录、代次、39bit计数、30bit目标、原始fine进位、映射算术及汇总账。
当前native观察仅支持N1/F1/BN1/FT1；多OPEN／故障捕获不混进单正常轮观察。

483dc457之后、首次campaign之前的源码复查纠正观察器字段宽度：实际producer读取
`u16(RXPD+4)`，control按完整16bit保存，只有位3..7提取ordinal。未知高位不应被当成
畸形字节；新增0x8000合法及0x10000越界夹具，6项观察器测试通过。固件及准入均未修改；
该纠正不来自硬件失败，也不提升任何空口或交付结论。

`integrity_pass`与`zero_origin_observation_supported`分别报告。事件或相位不匹配不能
通过“加一个拟合offset”消除，原始PCM与FAIL均保留。SED76匹配不作为门槛。
即使本观察通过，也不表示每包内容、收集／r1实际执行、clock误差、E2E或M0～M5通过。

- 默认193/193、大池194/194 ASan+UBSan通过（host-rx-identity[-pool]-20261104-r4）。
  新增9720个独立算术向量：双方向、多N/F/FT／显式原点、16/32bit跨越、39bit完整
  batch边界、失败输出不变；实际service测试覆盖clock失败仍LOCAL交付、非法ordinal
  不回调、raw fine125进位及真实任务调用。r1仅向量总数断言写成19440，已更正为实际
  9720，原始失败保留；没有改生产算法让算术失败通过。
- 工具覆盖旧记录重放、新manifest／实际campaign dispatch、错误owner／wire／缺失／
  重复／超宽计数／失败clock／错误相位／不支持模式。软件证据中保留各组原始日志。
- 两SDK候选与真实link edges核验，哈希、RAM和选定栈分支见下述软件索引；尚未据此
  声称两板零原点关系或正式定时交付通过。

两SDK为 `build-rx-identity-node1-20261104-r1`／node2-r1，清单411/411、401/401通过，
每端128份生产C/H与当前源码一致。signed SHA分别
`f8640a8fc920fb4a293b44d0dc10799eca6198d3ce212c68d3a2e647d1b0e176`、
`4f8d04f6f861e8a87dac11f5bbe833729a3e9b637c910172daac9ff28fbfc915`。
组件SRAM输入124756B／RW124742B（+616B固定metadata），两端非SRAM代码／RO
149069／149199B；不含厂商对象、padding、堆、任务栈、Controller EM。
选定RX→identity→measure驻留496B，RX→identity→projection为480B，延迟report尾调用80B；
OPEN2720／构造2880B保持。分支顺序执行，不能相加或当成含ROM／中断／间接分发的全任务峰值。
相关工具126项通过，原硬件JSON两份完整重放相同；没有新增硬件通过项。

```
python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
python3 -m unittest discover -s tools/ws63_audio -p test_rx_identity_evidence.py
python3 tools/ws63_audio/stack_audit.py BUILD NEW_OUT
python3 tools/ws63_audio/phy_evidence.py SAVED_RUN > NEW_RESULT.json
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/rx-identity-evidence-20261104-r1/index.json
```

源码、命令、构建、原始失败及新候选：`artifacts/ws63-audio/rx-identity-evidence-20261104-r1/`。
索引保存精确快照、构建哈希及证据路径；本地提交回执另存同目录，避免自引用哈希。
离线工具不烧录／复位，设备实验仍使用原已授权入口。

## 继续落地

先以同一14/13基线交换物理角色验证实际计数／事件／G域相位及正式PCM、STOP／资源账。
如果原点假设失败，保留完整失败并查真实SED／事件边界，不能据模型开放A/R。
随后补有误差界的radio↔task转换、实际高层SDU接入t0、TX收集、RX r1绝对wake，
再做双SDU／flush／资源与生产planner／对端接受／生效确认／失败回退。
3322／3372提供机制参考；WS63的单位、资源、实测处理余量与时隙执行独立验收。
5ms/stereo、≤30ms、实际业务AUTO／运行切换、安全恢复SLE长测及M0～M5保持未完成。
