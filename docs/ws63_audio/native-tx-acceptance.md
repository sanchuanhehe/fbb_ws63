# 原生 TX 接受边界与复制期间过期

2026-11-04，基线46b2855ce，ACTIVE WS63 PCM goal的实际收集／交付工作包。
上一阶段已证实A=R=0的名义r1早于Host接收观察；本次先绑定实际原生PDU接受边界，
并修复复制期间过期仍进入QUEUED的问题。A/R、原始SDU分组及业务AUTO尚未执行。

## 接受层次及时间语义

必须分开PCM生成、公开组件复制／接受、原生队列接受、描述符装载、资源退休、
空口结果和对端正式交付。SOURCE_SAMPLE.accepted_us是公开API返回后的任务观察，
可能含抢占；不得强制它早于另一任务中的原生接受或装载。

`ws63_native_tx_result`增加两个64bit值和一个填充位置内的标志：

- copy_begin_us：原生提交检查期间、写入本组件已拥有的EM之前的TCXO观察，包含随后检查。
- submitted_us：保留原字段，在EM复制完成后、QUEUED发布前取下界。
- accepted_us：在实际QUEUED发布后、仍持IRQ排除时取上界。
- accepted_valid：正值且单调的观察区间；不表示时钟已校准或空口成功。

源generated_us／source_generation及原deadline原样保留。结果由所属slot持有，直到真实
退休／取消并由Host take；既有首次4结果和longest ticket快照继续保存完整同一条结果。
没有增加PCM、描述符、credit或逐帧堆分配，没有改变线上载荷。
私有旧PDU接口的时间0模型保持accepted_valid=0；正式source-origin提交在TCXO读0时拒绝。
源生成时间0仍可作为显式源观察，不与原生clock读0混为一谈。

该边界是**原生PDU接受**。当前单SDU／单PDU模式可以将它作为后续MAC t0输入，
但仍需明确定义原始SDU与PDU的映射、收集阈值及第一条满足阈值的数据。
未来分片或多SDU不得给每片重新发明一个原始SDU t0。

## 真实发布与拒绝处理

`ws63_tx_submit_owned`保留原owner／状态／父子安全、长度、重复ticket、容量及顺序检查。
固定池slot必须FREE，EM块已经属于组件且无Controller引用。过程始终持原IRQ排除：

1. 检查copy_begin及原期限；已过期时不复制，记expired_before_copy。
2. 有界EM复制后重新读before；倒退／正式clock0拒绝，期限已到则记expired_after_copy。
3. 准备metadata后，经`ws63_tx_publish_queued`实际写QUEUED，立刻取得after。
4. after倒退／正式clock0或达到期限时，在unlock前把该**临时节点**撤回FREE。
   此时原生producer没有观察它，也没有装载描述符；不增加order、submitted或完成事件，
   不形成credit债务。它不是INFLIGHT清退，不调用释放器或强制清除Controller引用。
5. 仅完整通过后提交order／submitted并释放IRQ排除；后续原生程序看到完整接受记录。

拒绝不会接管调用者缓冲，也不修改其内容；已写入的本组件FREE EM在下次接受时覆盖。
其他QUEUED或INFLIGHT节点不受影响。before／after与deadline相等都拒绝，没有额外宽限。
reject_expired_before_copy／after_copy／reject_clock计数饱和并显式标记；不与已接受节点的
cancelled／expired／returned／collected混账，也不据计数归还credit。

公开组件可能已经接受请求并复制数据，随后才遇到这个底层拒绝。既有任务core将非OK
backend返回转成一次正式发送完成，释放公开池／credit；不能伪造一条原生退休。
新增公开core模型覆盖TIMEOUT／DATA／NO_CREDIT／QUEUE_FULL／STATE，含backend中耗时
跨过期限、回调一次、迟到伪完成拒绝、credit恢复及后续UNCONFIRMED安全复用。

## 反汇编审计与工具边界

`tx_acceptance_evidence.py::linked_acceptance`由构建入口执行：从公开origin wrapper的实际
目标跟到私有提交和发布函数，核对三次时钟观测、一次发布及单字节QUEUED写。
编译器可把publish参数优化成状态字节指针，或把三个时钟调用合并为一个纯tail-jump跳板。
工具验证精确单跳指令并列出**三个实际调用点**，不把跳板自身当第四次调用，
不通过任意helper文字包含tcxo来猜调用。stack审计同样沿ELF实际目标地址跟随clone。
这些是实际指令见证，不是所有CFG、ROM或IRQ保存开销的完整证明。

失败候选完整保留：node1-r1审计遇到不相关的重名submit及优化后函数名，拒绝；
随后将本组件私有入口加明确前缀。node1-r2因旧工具只数外部符号而漏掉共享跳板，拒绝；
实际三点为0x26fbca／0x26fc6a／0x26fcf2，共用0x26fd0e→ROM0x10d34a，
发布在0x26fcf0。修正观察器并加入clone／纯跳板／错误跳板反例后，r3完整构建通过。
未修改期限或放宽原生接受条件来迁就审计，也未将失败候选烧录。

新manifest的pcm_tx_acceptance_audit必须两端显式匹配，并要求实际source-origin审计。
media静止后输出一次TX_ACCEPT_SCOPE及原有4结果对应的TX_ACCEPT，无逐帧打印。
离线观察器按实际parent／stream／ticket、原始源和期限验证区间，并单独报告拒绝分支是否
真的执行；0次拒绝不证明故障处理经过硬件测试。旧manifest不要求新行，6份历史JSON重放相同。

## 软件验证（提交时尚未烧录）

- 最终host-tx-acceptance[-pool]-20261104-r4：194/194、195/195 ASan+UBSan通过。
  新增EM复制前／复制后／临时发布后过期、读0／倒退、无假完成或credit债务、相邻节点
  不被取消、重用ticket、实际接受区间及公开失败回调测试。旧时间0私有模型保持。
- 135项相关工具通过；node1-r3、node2-r1两SDK及128份生产C/H一致，清单403／405全匹配。
  node1的测试目录快照早于最后新增公开core断言；该断言已由最终host-r4执行，不参与固件编译。
- signed node1 SHA为`9be82a5225f232986dd54df086d73bf75cbfcb04c76ad2444b3a7fe3157e7968`；
  node2为`7bf4ae4a7343eb5026d883bd0810c621814383b89bd745c6ba441b7188af6458`。
- 组件SRAM输入125492B／RW125478B（+256B固定metadata），非SRAM代码／RO151286／151416B；
  排除厂商对象、对齐、堆、任务栈及Controller EM。未增加payload池。
- OPEN2720／构造2880B保持；native publication选定驻留80B，channel submission160B。
  ROM时钟／复制、间接分发及上下文仍未知，不是全任务峰值；顺序三个clock不能机械相加。

证据 `artifacts/ws63-audio/tx-acceptance-evidence-20261104-r1/index.json` 保存精确源、
构建／工具快照、失败和成功输出、ELF/map/signed、实际跳板见证及复现命令。

```
python3 tools/ws63_audio/test_host.py NEW --sanitize [--pool-1440]
python3 -m unittest discover -s tools/ws63_audio -p test_tx_acceptance_evidence.py
python3 tools/ws63_audio/stack_audit.py BUILD NEW_OUT
python3 tools/ws63_audio/phy_evidence.py SAVED_RUN > NEW_RESULT.json
```

以上测试／离线观察无设备操作。接着按同基线两板及角色交换验证真实接受区间、正式PCM、
正常TERM/ACK和资源，故障分支若未真机执行保持未测。
下一步以完整接受区间、已验证计数原点及G→task转换执行真实收集／r1／绝对wake；
物理误差、A/R、多SDU／flush、生产业务AUTO／切换、目标5ms/stereo/30ms及M0～M5仍未完成。
