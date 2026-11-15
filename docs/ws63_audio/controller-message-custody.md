# Controller 原生加密消息所有权：派发与实际释放

2026-11-15，基准6056f8fe；当前goal **ACTIVE／未完成**，范围契约16b2c50d不变。
这是安全回收的一个独立软件里程碑，不是完整安全自动恢复，也不替代STOP尾帧、
补零逐帧归因、发现/历史设备、单向配置、实际无线更新/AUTO或高带宽低时延目标。
本阶段不改PCM、缓存、r1、本地2ms门槛、credit、无线时隙或验收器原门槛。

## 证据及时间/所有权边界

原Controller库SHA-256 `017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f`；
ROM `22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db`。
审计复用既有对象/精确FUNC范围，未修改库、ROM或备份。

| 直接本机证据 | WS63选择／实现 | 实际验证边界 |
|---|---|---|
| ROM13f510..13f562：g_fsm_main1827e4+12为消息队列；raw+12查表，table+12函数、+16上下文 | AUTH构建用source `__wrap_fsm_common_msg_process` 保留FIFO、native IRQ与原处理函数/上下文 | 主机模型、两个ELF及13项ROM见证；不是全ROM调用图 |
| 返回0或无handler才走dts_free；1/2不由框架free；负数/≥3走env+24异常策略，异常返回后也不自动free | 20个**元数据票据**在原queue pop前登记。保留/转发不退休；handler自行free且返回1/2可按真正释放对账 | 返回/forward/异常/保留/满表模型；没有新增payload队列或native容量 |
| 原AES完成在callback之后发owner/basic及self消息；RAM完成也发owner，单看任务pending0不能涵盖消息 | 选择source或destination为0x39ffff的原生消息；已登记消息转发到其他服务仍保留同票据 | boot累计，generation只是最终采样关联，不声称逐消息父代次已确认 |
| dts_malloc helper1365f6按g_macro_cfg_flags18024c bit12选择0或12B debug前缀；13668c free对应减12 | 模式启动时固定、调用中复核；头仅读原生字段，无key/载荷复制 | 正/负debug模式及嵌套IRQ模型；不是允许运行时切换allocator模式 |
| ROM136706→13668c→固定跳板14cec8→osal_kfree→LOS_MemFree；原osal_kfree丢弃结果 | 条件wrap **LOS_MemFree**，不是递归wrap固定的__wrap_osal_kfree；未跟踪分配原样透传 | ELF独立核对跳板、系统池/指针转发及原内核调用；失败保留故障/债务 |

OSAL源码pin `562f71ac240165c8621e0235d45ff31c5ec3ed32b8105436b3f3ab6ad06ac7f1`；
LiteOS bestfit los_memory.c pin `3b258b0be66244954f3f6f2a774677fa61db966f68c0d389340ba20f8a22e32a`。
其LOS_MemFree以LOS_OK(0)表示成功，原内核源码未修改。编译见证不是执行内核错误出口的证明。

## 实现契约

`platform/ws63_native_crypto_messages.[ch]` 只编入原parent-auth路径：

- 原生任务6身份在首次真实派发绑定；其他任务、IRQ派发及递归派发拒绝并锁存fault。
  native内部callback亲和性不改；公开PCM应用回调仍在任务上下文。
- 登记后才pop原队列。票据满时保留原queue head、拒绝继续、锁存fault，不drop、不假free。
  20是观察票据容量，不是扩展原生queue或发送credit。
- `LIVE→FREEING→FREED` 以实际内核返回为界。进入实际free前交出地址查询身份，保留不可复用
  serial/票据和pending；地址回收后不再解引用raw。活动handler结束前即便已free仍保留债务。
  实际free失败隔离该地址、锁存fault、不重试、不伪造退休。
- handler已free却返回框架free或异常处理，阻止第二次使用旧地址并报告故障；普通未跟踪消息
  沿用原native策略。这不是通用堆损坏/任意double-free检测器。
- 父材料确认/退休复用 `parent_auth_queues`，补message pending/dispatching/freeing门禁及原
  queue有界扫描。最多检查20个原生头，超出为BUSY/scan_incomplete；后续完整快照可重新判断。
  非crypto消息仍可能产生新工作，扫描不到尚未入队的private producer：**不是future fence**。
- 无活动流printf。现有安全退休入口输出一次 `SECURITY_CRYPTO_MESSAGES_RETIRED version=1`；
  不记录地址、key、结果字节或逐帧PCM。统计为boot累计，retained是历史保留次数。
  `crypto_message_custody_version=1` 为双端强类型构建/捕获契约，旧记录不追认为有本门禁。
- 原secure recovery禁用和单次鉴权限制保持。ECC/引擎、未来来源闭合、所有旧tag/handle代次、
  reset/terminate完整入口屏障仍待实现。私有材料清零不等于上述工作均已完成。

## 软件验证（与实板分账）

- `crypto-messages-host-20261115-r4` **673/673**；扩大存储 `crypto-messages-pool1440-host-20261115-r4`
  **674/674**；ASan+UBSan，因既有ptrace限制LSan关闭。32个新增生产C模型覆盖正常1000次、
  queued/private边界、返回1/2、forward、异常、handler自free、地址复用、实际free失败隔离、
  错任务/ISR/递归、满表、queue形状、mode变化及debug嵌套IRQ；另补父材料BUSY/RESOURCE不清除。
  模拟原生堆/队列/调度，不执行ROM、AES或空口。
- 工具最终全量 **1074项**（见封存logs）；synthetic编译/ROM反例、typed快照及原验收器均保留。
  负例抓到“只检查8B范围而非跳板首指令”的不足，已收紧；原失败日志保留。
- `build-crypto-messages-secure320-node{1,2}-20261115-r4` 和默认selected320-node1-r4 **3SDK**；
  AUTH要求14项新编译见证；两个最终ELF独立13项ROM+14项链接审计，包含原系统池传参。
  默认bin/sign/pkg及完整ALLOC/PT_LOAD与6056默认对照严格等价。不是普通SLE新实板回归。
- 组件SRAM输入111863→112273B，writable111835→112245B，**+410B**；冷报告TCM另+88B，
  writable输入合计+498B，不含对齐、任务栈、动态堆、Controller EM或完整厂商栈。不是整机RAM预算。
- 所选OPEN入口累计2864B、退休报告112B不变；新dispatch/enroll/deliver/free/gate各入口32B，
  retire0B。不是整个IRQ、ROM/内核/间接调用或安全路径峰值上界。
- r1候选SDK因报告被编译器拆分为part.9而审计拒绝；固定报告noinline/noclone后正常。
  r1/r2/r3候选、旧工具负例及旧失败不删除；r3→r4为收紧后端传参静态见证的最终构建。

当前软件候选尚未实板。6056的四端正常AES64各1次、正式1181=消费、18尾帧全DRAIN，以及
19补零/15native错/4拒绝、两轮原总FAIL、TX1206全UNCONFIRMED仍属于旧固件，不能移作本候选结果。

## 证据、重现及下一安全边界

软件封存 `artifacts/ws63-audio/crypto-messages-software-20261115-r1/`：源码、全命令、ELF/map/
固件、模型/JUnit、独立分析及哈希index；`release-binding.json` 绑定本次本地源码提交，不推送。
最后sign SHA见该review/构建manifest，不用旧文件同名推断来源。精确ABI和预算分别在
`abi-crypto-messages-node{1,2}-20261115-r4/`、`stack-crypto-messages-node1-20261115-r4/`。

```sh
python3 tools/ws63_audio/test_host.py FRESH --sanitize --temporary-build
# 第二次独立输出名另加 --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test*.py'
python3 tools/ws63_audio/audit_crypto_messages.py FRESH_ABI --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin --elf artifacts/ws63-audio/build-crypto-messages-secure320-node1-20261115-r4/ws63-audio.elf
python3 tools/ws63_audio/crypto_message_evidence.py artifacts/ws63-audio/FRESH_CAPTURE
```

先正常新鲜配对/加密320B两角色，确认真实非空消息和内核free/任务上下文对账；空计数为
NOT_EXERCISED，不能当通用消息隔离通过。之后继续未来producer关闭和旧代次屏障，再安全恢复。
不以本安全支线长期替代既定数字协议/STOP/补零/发现/历史/单向/实际更新与AUTO、安全负面、
普通SLE/第三方/长测。高48k24stereo双向加密、5ms/1440B、校准数字E2E≤30ms及全部未修订
M0～M5仍未完成；320B只是回归，TX安全退休不等于ACK/对端交付，UNKNOWN不命名为空口丢失。
