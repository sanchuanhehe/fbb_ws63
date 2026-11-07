# 公开core空槽检查：有界分组候选

2026-11-07，接续037b9587。完整M0～M5、业务AUTO/正常更新及已批准低时延目标仍ACTIVE。
本候选只处理重复的slot-state检查，不改PCM长度/周期、r1、条件投影、2ms门槛、B60ms、
播放轴、无线参数、队列容量、TX结果语义或正式回调契约。原320B/10ms、640B/20ms及
当前1440B/10ms mono隔离镜像均保留，候选不扩充能力声明。

## 证据及实施选择

671ba437两映射五条完整Host迟派发已按原流代次复核，见host-post-history.md。
G301同post的public-core墙钟区间1337/1366µs位于target之后；它包含IRQ/抢占/观察及
回调，尚不能认定全部是core CPU。源码另有可直接确认的重复工作：tx_poll对8个槽、
rx_poll对12个槽逐个调用同一backend lock/unlock，即使没有待处理状态也重复边界。
因此实现一个可隔离比较的优化，而不宣称它是上述迟到的唯一原因。

显式`--pcm-core-scan`，默认关闭。SDK候选要求真实secure PCM、task RX及既有Host
history观测，typed成对`pcm_core_scan_version=1`，禁止混配/布尔伪版本。没有公开新的
同步链路参数或自动选择成功接口。启动仅打印一行CORE_SCAN version1/quantum4/8/12；
热路径没有新日志、时钟读取、堆、PCM副本、任务或队列。

`core/audio_core.c`两个noinline helper在每次排除区间最多检查4个槽状态：

- TX选择state1待下交或state3已安全完成；state0空闲和state2底层仍借用均跳过。
  跳过state2不退休资源、不改credit；完成事件将其变为state3后正常取回。
- RX只选择state1待正式回调，跳过state0空闲及state2已正式交付/待sink消费。
  不修改sink选择、序号、时间质量、播放期限或缓冲所有权。
- 遇到待处理槽时携原锁key返回，调用者执行原来的fresh clock/状态/期限/借用及
  结果处理，在原位置恢复锁后才调用后端/应用。**选中槽的原处理与前面最多3次
  metadata检查可能同处一个排除区间**；不能将整个排除时长说成只有四次读状态。
- 未找到时恢复锁，再开始下一组；到池尾返回无锁。4是本地工作量策略，不是无线
  slot、时间容差或实测IRQ上界。模型验证非零变化的原始key原样恢复，所有回调无锁。
- 不缓存ready位或接收时刻。组间中断新填入已扫描前缀时，保留副本供后续正常poll，
  不倒回重放/无限追赶。模型验证该边界不丢失、不重复；未据此保证实际唤醒或交付时限。

原control_poll/radio通知、TX退休回调、RX正式回调、sink和playout顺序完全保留。特别
是STOP/RELEASE静止证书、START完成、LOSS-before-restored/media、异步STOP、慢回调
后的fresh期限及已借出TX不能强清均未绕过。ISR仍不执行应用逻辑。

## 验证方式及当前结果

host-core-scan[-pool]-20261107-r3分别355/356项ASan+UBSan通过。13个新增入口包含
ON/OFF各6场景及原task RX完整契约，复用原test_audio模型，不以新增数量当协议覆盖：
空闲、已交付RX/底层借用TX、全池直到最后槽、扫描中跨100ms期限、排除区间恢复时
到达的ISR副本、原生命周期/慢回调/异步STOP/故障/credit/LOSS通知等契约。
这些是软件模型，不是硬件IRQ/CPU、无线质量或端到端时延证明。

空槽TX-only poll模型的总lock次数11→5，RX-only14→5；这是入口/control/收尾在内的
操作次数，不能按某个假定单次成本换算µs。已正式交付但未消费RX仍不重复调用应用。
旧逐槽实现恢复到新ON模型后，空槽lock-count契约必须失败；原始负例另存，不改验收。
首轮模型r1因测试的字符串取反触发-Werror，未跑测试；r2修正断言通过，r3补非零key
和RV32 primitive布局核查。所有中间源码、编译输出和结果保留。

core-scan-tools-r4.log为243项通过，包含typed选择、依赖/成对传播、marker范围及
有界loop/key写入反例。实际ELF审计按唯一FUNC及受限constprop后缀选择，核查tx_poll/
rx_poll真实调用、原lock/unlock primitive、cursor+4、逐次+1、组界和池界分支，以及
原key写入；helper无新时钟、payload读取/复制、分配、应用或其他外调。RV32源码
static_assert核查backend lock/unlock偏移12/16，原primitive经backend传入，未另造锁。
这是选定编译器loop/ABI见证，不是所有CFG/ROM/context的证明或WCET。

首个probe SDK用来读取编译器实际输出，观察到core_scan_{tx,rx}.constprop.N，不能仅按
裸函数名搜索断言函数未链接。正式r2驱动另内置六项严格审计；旧控制/安全/原生/RX/
时间边界审计均保留。probe不等于已经部署，实际SDK/内存/硬件结果接续另记。

### 最终同源软件构建

四个`build-core-scan-{on,off}-node{1,2}-20261107-r2`串行完成，所有既有审计通过；
ON额外六项core-scan-link-audit通过。两次最终模型和四SDK的296份C/H/CMake逐字节
一致。OFF两端bin/sign/app.fwpkg分别逐字节等于671ba437已部署的AUTH候选，不把
该旧硬件质量结果归给新ON。ON probe r1仅供编译器复核，未烧录。

| 镜像 | signed SHA256 |
|---|---|
| ON node1 | 56228a6636513341e5f2e1a51ca436db1b92e7635a2dfe2860feaa83cec7b392 |
| ON node2 | d7e1dbf3c1a2f4f3748546fe2f4ed2003fd794ffe6e4b6b2addc6bcebd6fc350 |
| OFF node1 | 5863b53af8eca11b48f5176c8f0653f6cbf01766f96e8f756f50531ff86f67a7 |
| OFF node2 | 5f89a3eca49ac8a470467ffd25c0d91f86f87e885bfa66a1d35f28f0a3cf27fb |

组件已分配SRAM输入160252B，其中RW160224B，ON/OFF无增量；不是全系统RAM、动态峰值
或Controller EM。ON代码/RO分别226832/226970B，较对应OFF各增加403B。Host仍8KiB，
没有新增任务或存储池。所选OPEN2752B；tx_poll48、rx_poll64、audio_poll96B入口预约
不变，ON另有helper各16B。此为静态分账，不机械累加为完整峰值；ROM/IRQ/间接及
上下文仍须测，8KiB/≤7KiB只是工程门槛。

正式软件证据`artifacts/ws63-audio/core-scan-evidence-20261107-r1/`冻结source、精确
构建argv、模型/负例、原编译失败、ELF/map/bin/package、审计及哈希，commit-receipt
记录本地源码提交。此软件阶段尚无新设备结果，不以锁次数变化宣称迟到或IRQ改善。
提交后接续两种物理G/T映射的ON/OFF/ON重复比较；各轮只有完整采集及正常退休被
独立验证后才进入下一轮，故障/不完整观察保留并停在该安全边界，不强制清零资源。

## 复现、证据和后续边界

正式工具仍为build_audio.py、test_host.py、core_scan_evidence、stack_audit及既有
control_campaign；不增加重复正式campaign。Python3、CMake/Clang、既有SDK/交叉工具链
为依赖。构建/主机测试/只读审计不操作设备，输出artifacts；只有serial_flash及
control_campaign会按原授权烧录应用区/nRESET或运行两板。原备份、外设接线不动。

```sh
python3 tools/ws63_audio/test_host.py NEW_HOST --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_core_scan_evidence test_pcm_profile
# 使用build-auth-budget-node{1,2}-20261107-r3/driver-command.json的完整参数，
# 仅换新输出名并加 --pcm-core-scan；两个SDK必须串行，OFF去掉该参数。
```

先核对最终同源ON/OFF构建、OFF固件字节等价、静态内存/所选栈，独立提交后才烧录。
两板交换角色，记录源实际时长、正式有效交付/偏差、sink/补零、原生错、Host迟到、
TX安全退休/credit/资源及栈。尽量同源码重复交替比较；有限max不能签planner H或物理
误差界，数量改善不能单独宣称同步/时延问题解决。新IRQ持有范围需独立核查，未证明
其全部安全/异常路径上界时不晋升默认。任何失败保留，原M0～M5/30ms/恢复安全SLE/
长测及正常0x25/26、旧新时间轴/在途资源与业务planner可靠预算仍未完成。
