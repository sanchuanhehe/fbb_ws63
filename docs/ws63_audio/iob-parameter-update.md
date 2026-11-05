# IOB 参数交互与更新准备

2026-11-05，接续`d7b35e696a0c9e63a3df3403a6063a73e56e0167`。当前 goal ACTIVE。
此阶段补齐正常更新前必要的字段语义和候选时间准备；**尚未实现标签事务、原生安装或AUTO切换**。
原有正式PCM、时隙预算、RX错误、迟到、原FAIL和M0～M5边界保持。

## 标准与当前入口复核

本机标准：`/home/sanchuanhehe/Documents/opensparklink/sparklink-standards/10_接入层/T-XS-10002-2025_V2.2.0_星闪无线通信系统-接入层-同步低功耗空口SLE技术要求和测试方法.pdf`。
复用已提取文本并实际渲染、查看PDF第148/149页（印刷142/143页）图91～94，及
第187/188/190/191页（印刷181/182/184/185页）完整REQ/RSP表。输入SHA、摘录、PNG、
渲染命令与解释留在`artifacts/ws63-audio/iob-update-standard-20261105-r1/`，未把整份标准复制入Git。

| 内容 | 直接标准证据 | 本机当前边界 |
|---|---|---|
| G发送参数请求、T响应，多个标签分别交互 | §7.2.19.2图92 | native LLCP已承载0x23/24原始字段；service尚无完整标签所有者 |
| G更新IND，或T请求后G更新IND，双方在生效点更新 | §7.2.19.3图93/94 | 不等于收到报文、控制TX ACK或SDU回调即可报告更新完成 |
| REQ/RSP数值约定不同 | §7.3.2.38/.39 | 此阶段新增显式actual-count接口，原raw接口保持ABI |
| receiver_order相对于该消息的接收者 | §7.3.2.38/.39字段描述；REQ G→T、RSP T→G | RSP的接收者是G，与ESTABLISH G→T不同，不能直接比较相同比特作为相同物理方向 |
| UPDATE_IND参考旧参数最后一组起点，再加当前时隙单位的offset才生效 | §7.3.2.41 | 旧slot4=125us的准备层已实现；其它时隙不猜单位 |

原生`lm_gle_iob_get_sta_tbl`当前扩展仍仅74/77/78的终止/停止状态；
`ws63_service_channel_event`只处理现有ESTABLISH及其ACK/拒绝退休，不存在正常标签更新完成分支。
`evt_task_gle_iob_update_sed`是实际SED更新钩子，名称存在不能证明它实现了协议的标签切换。
后续需源码补齐所有者事务和原生约定边界，不将ACB参数更新、wire codec或直接改env当成功。

## 字段归一化

新增`core/audio_iob_wire.[ch]::audio_iob_parameters_decode/encode`，只处理0x23/24：

| 字段 | ESTABLISH 0x22 | REQ 0x23 | RSP 0x24 |
|---|---|---|---|
| max_time | 直接1～511 | 直接1～511 | raw+1，实际1～512 |
| new_packets | 直接1～15 | 直接1～15 | raw+1，实际1～16 |
| flush | 直接1～255 | raw+1，实际1～256 | raw+1，实际1～256 |

旧`audio_iob_wire_decode/encode`仍返回/接收原始字段，不静默改变现有LLCP或ESTABLISH。
新接口保留实际512/16/256，不以9/4/8位截断。`receiver_order`仍是该原消息的相对字段；
归一化计数不是改变接收者、证明配置可执行或扩充能力声明。精确长度、保留位、枚举、
字节别名及失败输出不变的契约均保留。两个接口层不能重复加/减1。

## 更新时间准备

新增`core/audio_iob_update.[ch]::audio_iob_update_prepare`：

1. 显式接收当前ESTABLISH、该**调度代次**的旧组扩展ordinal、参数来源opcode、归一化参数及UPDATE_IND。
   标签set/group/tag必须一致；REQ的接收者为T，RSP的接收者为G，后者翻转receiver_order后
   与ESTABLISH的T接收者语义对齐。逻辑lane ID和物理先后次序保持，不能隐式重接应用方向。
2. 用`(old_origin + expanded_ordinal * old_group_ticks) mod 2^30`验证旧组参考点，显式检查64位乘加溢出。
   2^30不能整除常用80槽，不能先截断距离再整除推导组序号。来源ordinal必须由真实所有者提供，
   函数不会从一个wire时间戳猜出它；错调度代次或错ordinal不是可继续执行的输入。
3. 生效点为`last_old_tick + update_offset`模2^30，单位来自旧slot4，不把last_old_tick本身当新anchor。
   检查旧名义双向跨度及NSE尾部不越新名义起点；不强制offset等于旧或新group周期。
   RX提前、父窗口、就绪/期限、旧资源持有和实际协议状态仍须单独完整验证，此检查不是总预约证明。
4. 生成规范ESTABLISH形状的**离线预算输入**。归一化RSP中合法但IND不能表示的512/16/256返回
   UNSUPPORTED，不能截断。该结构不能被当作一次新的建链指示发送以替代0x26；不会创建链路、
   重置PDU计数/nonce、改变时间映射或强制回收旧资源。
5. 输出仅在全部准备检查后发布。调用者仍须通过共享PHY/slots/parent/service/leases、真实peer接受、
   最新时钟、安装边界及实际回读，才有资格报告更新生效。函数没有时钟读取、堆、设备、回调或PROOF_ALL。

slot4、固定lane身份/物理顺序及名义旧预约不跨新起点是本阶段受限准备模型的政策，不冒充标准全部合法模式。
该模块尚无生产调用者，也没有新的成功控制接口；未知能力继续保持未完成。

## 验证与原始边界

- 默认`host-iob-update-preparation-20261105-r2`224/224，大池对应225/225，ASan+UBSan通过。
  新用例覆盖REQ/RSP raw/actual差异、实际512/16/256、空/短报文、字节别名、失败不发布、
  REQ/RSP物理方向等价、错误方向、旧组错位、标签/身份不符、旧预约相交、30bit回绕、
  超过完整时钟一圈的扩展组、64位溢出、生成候选后仍由原完整plan/新鲜度门槛拒绝。
- r1初版主机模型也通过，但源码复核发现尚未区分REQ/RSP接收者；r2显式加入opcode及
  方向转换/反例，并按opcode校验实际计数范围。原r1源码、测试和SDK全部保留，不将
  其通过记录扩大为方向语义完整。纠正记录`iob-update-preparation-design-correction-20261105-r1.json`。
- 两端r2 SDK串行构建、各248份C/H快照一致；最终清单和哈希见本阶段build-check。
  node1/2清单482/482及456/456匹配，signed SHA256仍分别为
  `cc58ad3e90d12a8b6adf9f2d7bc285f1023c785225a8798ddd2f76c0be6d7a2d`、
  `193d95e67ff9b45713a3bb3c1778b7afe6314130e23a3fc9bf4db9f9fe365e88`。
  新增三个函数在当前最终ELF均被GC，签名镜像与此前no-switch候选逐字节一致。
  **未将旧硬件结果归给此新准备层，也未再次烧录相同镜像。**当前设备仍为G305/T301，正常静止。
- node1编译器`.su`单函数静态帧：parameters_decode192B、parameters_encode224B、update_prepare304B；
  node2增量构建未保留这三个函数的新`.su`，明确为缺失而非0。不是完整调用链/ROM/IRQ/上下文峰值。
  追加记录会明确区分有编译记录与无新记录，不能把增量SDK缺少`.su`解释为零帧。
- 构建中的`driver-command.json`与manifest.driver_command实际一致；旧command继续表示SDK子命令。
  本阶段仅构建/主机/静态标准复核，无新硬件、时延、恢复、安全、普通SLE或长测验收。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
```

两端SDK用本阶段`build-iob-update-preparation-node{1,2}-20261105-r2/driver-command.json`的
实际argv，更换NEW_NAME后**串行**重现。现有build/test/verify工具依赖Python3、Clang/CMake、
既有SDK/交叉工具链，输出artifacts，无设备操作；仅serial_flash/control_campaign会烧录/复位。
源码、标准证据、原r1、r2完整模型日志/构建/固件/命令及校验留在
`artifacts/ws63-audio/iob-update-preparation-evidence-20261105-r1/`。

## 后续真实事务出口

继续在单一Host所有者上补齐：按父连接/调度代次隔离的标签记录；一条在途参数交互与
TX资源退休；真实T响应及内容校验；旧/新已接受配置区分；0x25/26发送、对端拒绝、
超时/取消、约定生效及实际readback；错过instant或原生失败后的安全清理/重新协商。
只有确认旧在途资源和回调静止，才允许发布新代次；不能把本准备输出直接复制到活动env。
原生边界必须保证计数/安全身份连续及新旧事件不混用。真实业务AUTO、5ms双声道/30ms、
跨组多SDU、可靠资源/响应界和M0～M5仍未完成；现有PCM迟到和native RX错误另线继续处理。
