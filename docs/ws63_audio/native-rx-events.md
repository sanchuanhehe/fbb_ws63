# 1440B原生RX回调与环游标观测

2026-11-04，前序36f65a09。目标仍是正式48k24双声道5ms、4MHz双向加密、30ms及业务AUTO；
本工作只定位1440B mono10ms中间候选的G持续RX故障，不修改无线参数/缓存/credit/保护。
上一轮G两条队列记录均955/1682us内Host准入，正式只1帧；详见pcm1440-single-sdu.md D真机。

## 当前固定库证据

本机libbgtp SHA256仍为
`017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`。
重新将既有提取对象与原库对象逐字节哈希比对后，仅提取三个回调段和分派表，未重复拆库：
artifacts/ws63-audio/abi-pcm1440-rx-events-20261104-r1/manifest.json记录命令、SHA和输出。

- evt_cbk +0x40读主SED+85原始字节，+0x56读env+46，差分截为u8后在+0x64调用
  recv_data_isr；+0x6e清env+46。字段含义以本版本读写链为限。
- rx_cbk +0x16读env+56的SED索引；+0x24读其SED+4高4bit，+0x34调用recv_data_isr，
  +0x3c～0x44累计env+46。不能把两条路径都命名为相同硬件计数。
- isr_cbk对5～10分派；对象重定位表直接映射5=start、6=sket、7=late、8/9=evt、10=rx。
  其余值保留原生fallback，不额外解引用task/info。

这是直接指令/重定位证据，不证明硬件计数单位、IRQ实际频率或原始故障原因。

## 实现与所有权

只在显式--pcm-1440-session启用三个强回调观察器和对应native别名。prepare_overlay仅在
standard_llcp/native_config的受控入口添加别名，原库不改；普通构建不添加这些别名。
全部原参数、原返回值和原函数体保留，原生解析/释放负责真实状态。ISR不打印、不分配、
不执行应用逻辑，不试写任何新寄存器，不接管或额外释放RX描述符。

每类回调记录前20次、之后每32次，合计最多48条。序号ordinal是**本机回调次数**，不是
SDU序号。固定64B记录包含本机进入/退出TCXO、代次/handle/role/event/原上下文IRQ标志，
以及回调前后原始SED/env字节、软件RX环游标、索引有界的RXPD状态/长度/缓冲索引。
环游标指向的前/后描述符可能不同，不能按同一个包比较；只读header，不读PCM载荷。

行的valid位：1环境、2主SED、4次SED、8环描述符读取有界、16两次PD状态读数相同；
32原有fault、64原有stop、128父连接live。位16不保证整个硬件快照原子一致。
SED索引/EM范围不通过则留下缺字段标记，不越界读，也不为采样放宽原生准入。
post_owner以binding cookie+generation+handle及live环境复核；退休或同地址复用则不再
读旧环境。记录空间只由IRQ锁保护，回调可嵌套，各自持有局部token；没有无保护的共享
临时plan或借用指针。固定数组跨绑定按组件寿命汇总，不能冒充逐连接全量记录。

任务getter拒绝IRQ、越界和未完成行。重日志最多48条，仅在实际媒体/控制静止及
parent_auth_retired成功、SM队列/定时器退休后输出；不以诊断成功作为协议退休条件，
不清原fault。本候选禁止recovery/reuse，不把这条重报告路径直接带入未来AUTO重试。
普通构建getter返回UNSUPPORTED、不写输出，字符串/别名不应进入镜像。

## 工具与验证

rx_event_evidence.py供现有build_audio.py/phy_evidence.py复用，不新增烧录入口。
链接审计按nm/map精确text边界复用指令解析，检查真实ISR注册字段、三个观察器向原函数
委托、原分派到原START及新EVT/RX观察器、退休后报告与媒体fence，共8条指定边；
保留未知间接跳转，不把数据区/下一标签当函数边界，不宣称全调用图或运行期证明。

独立UART观察检查明确manifest flag、唯一退休报告、完整行/点顺序、角色代次、计数宽度、
first20/every32与有界overflow对账、同板时间和原始字段范围。observation_consistent仅为
观测自洽；sample_policy_complete/字段完整性另列，full_acceptance恒false。
回调跨度包含观测开销及嵌套中断；snapshot_difference_mod256只是快照差，**不是**原函数
实际传入的接收数量，不作空口/正式应用/端到端时延或根因判据。

- 主机默认144/144、大池145/145 ASan+UBSan通过；模型包括完整1440B复制/覆写保留、
  原返回值/参数委托、IRQ getter拒绝、边界读、cookie防同地址复用、回调重入、未完成行
  BUSY和48条上限。原生回调体在模型中为stub，不是RF验证。
- 工具88项通过：新模块7，profile28、observation38、PHY7、campaign8。覆盖错路由/
  错注册、text外伪调用、缺/重复/重排/坏行、计数/时钟/代次、原主线失败报告不变。
- 第一次工具fixture漏原native函数的空操作正文而失败，修正fixture，未放宽审计。
- 首个node1 SDK已链接，但旧配置审计还按单级ISR→START而拒绝。原失败ELF/map/bin/sign
  及日志保留；显式新路由同时检查观察器→nativeISR→START，原其他配置检查全保留。
  read-only-reanalysis.json保存旧拒绝、新路径及8条有界边。修正审计前后signed完全同哈希。

| 构建，目录均在artifacts/ws63-audio | signed SHA256 | 清单哈希 |
|---|---|---|
| build-pcm1440-rx-events-node1-20261104-r2 | c8c83efcfe5469268de5938883182fef36ec808c296fd6b829452b8eb82e3324 | 376/376 |
| build-pcm1440-rx-events-node2-20261104-r1 | 9a3f570b96131b00930c211646bcc52c385074e5fcbae37761eb199d506aa9eb | 378/378 |
| build-pcm1440-rx-events-default-node1-20261104-r1，关闭session | 1e79b12cc6fe63fbd512c932c6b6518f00a514bd89477bef9f1f98b8f154b50a | 430/430 |

默认signed与原320B基线同哈希。所选静态OPEN2608B/构造2768B；新SRAM输入122988B，
其中可写122974B，代码/只读142130B。较0cc11f4f增3296B：trace3176B及任务报告52+64+4B。
无新堆/任务/PCM池。wrapper32B，event_begin64B，event_point16B，event_end48B入口；
begin与原函数体/after顺序执行，不能把全部帧机械相加。未含完整ISR/ROM/上下文上界，
不能复用前镜像硬件水位。

复现使用pcm1440-single-sdu.md B节原完整高格式构建命令，串行构建；不访问设备。
```
python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
python3 -m unittest discover -s tools/ws63_audio -p test_rx_event_evidence.py
python3 tools/ws63_audio/phy_evidence.py artifacts/ws63-audio/RUN > NEW.json
```
工具只读录制，输出native_rx_events；缺flag不从UART猜测。既有serial_flash会烧录复位，
control_campaign会复位采集，沿用授权；硬件前先本地提交。
证据索引：artifacts/ws63-audio/pcm1440-rx-events-evidence-20261104-r1，commit.txt定位提交。
此阶段尚未烧录新候选，硬件故障未修复；原C/D失败与所有M0～M5/最终AUTO要求仍保留。
