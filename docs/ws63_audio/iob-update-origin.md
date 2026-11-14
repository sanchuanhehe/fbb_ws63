# 连续更新的全局组序号与参数起点

2026-11-14，接续9281871d/e5c90795；当前单对单无压缩PCM goal仍ACTIVE。
开始及结束均核对HEAD/status/进程，上轮六次硬件试验已终态。本轮没有烧录、复位、
修改缓存/r1/2ms/credit/时隙或PCM载荷，没有覆盖原.gitignore及无关未跟踪文件。

## 已复现的缺口

本机原生START/CANCEL/EEQ以安装寿命内的扩展组序号连续前进。0x26的instant是最后
一个旧参数组的起点，effective是该起点加update_offset。首次更新后current.instant
已经是新参数起点，不能再乘从安装起累计的完整全局序号。

此前core/audio_iob_update_owner.c仍调用origin0的prepare，原生selector也只接受
revision1。旧连续模型把第二次ordinal又设为2，掩盖了原生组计数没有重置的事实。
这不是已经观察到的实板故障归因；该正式更新后端尚未注册。是接入前必须修正的
源码/模型缺口，不能用旧模型通过证明真实连续更新正确。

独立C反例从Git 9281871d提取旧实现：新instant=340，对应全局origin=3，下一次
last_old_group=5；正确最后旧组时刻为500。旧调用从340加5×80得到740并返回STALE。
新显式origin接口得到last=500/effective=580。原源码、命令、输出及哈希在
artifacts/ws63-audio/update-origin-regression-20261114-r1，非硬件或标准互通结果。

当前统一计算为：

```text
tick(g) = (current.instant + (g - origin_group) × current.group_interval) mod 2^30
成功提交后的 origin_group = last_old_group + 1
```

这里只换参数时间轴的基准，不重置native group、EEQ、SDU、packet/nonce或会话代次。
不同更新offset不要求等于旧/新周期；禁止由wrapped距离整除反推扩展序号。

| 阶段 | current.instant / origin | 最后旧全局组 | 独立期望last/effective | 下一组周期 |
|---|---|---|---|---|
| 初始 | 100 / 0 | 2 | 260 / 340 | 80粗tick |
| 第二次 | 340 / 3 | 5 | 500 / 580 | 160粗tick |
| 第三次 | 580 / 6 | 9 | 1060 / 1220 | 80粗tick |
| 第四次 | 1220 / 10 | 13 | 1460 / 1540 | 160粗tick |

本机粗tick=125us，表中是纯控制模型，不声明20ms业务或其它新无线配置可用。PCM帧
周期、SDU周期、组周期、r1和sink期限仍分账，不借此移动本地交付目标或播放时间。

## 实现与交接契约

- audio_iob_update_prepare_at显式接收origin；旧prepare严格保留origin0语义。
  拒绝早于origin、不可表示后继或计算溢出的ordinal，失败不发布部分输出。
- update owner仅在真实readback及ops.retired均成功后，同时推进current/revision/
  origin。已applied但退休BUSY或超时不能推进；仍按原故障/父清理契约处理，不能
  将保留旧元数据解释为硬件已回滚。
- 原生choose/resolve保存当前revision/origin/不可变56B身份，按相对当前起点计算
  真实全局组时刻；send不再硬编码revision1。两个新读取前后仍检查native cursor、
  counter、角色、代次和取消；原producer token/ACK identity及单一控制owner保留。
- 私有ws63_native_iob_update_commit只消费同一ops.user、未take的成功finished owner，
  要求实际完整channel wire和plan已经由后端提交，核对prepared/readback/effective/
  两方向identity floor、原ACK映射及两次真实native cursor。仍active、未armed/
  applied、失败、待ACK/控制所有权、旧revision/epoch/plan或counter回退均不能交接。
  T被动接收G指示不伪造本地REQ/ACK；再次采用同一结果不成功。失败不修改selector。
- 该commit只同步选择器元数据，不执行Controller安装、释放资源或应用完成回调，
  不能代替完整arm/readback/retired。完整后端仍必须在发布前检查新周期与原有限
  1s投影/窗口的兼容性；不能安装后才发现可提前判断的本地不支持。该窗口是适配器
  策略，不是硬件周期上限或通用协议能力。

## 验证与保留的失败

最终同源主机结果：host-update-origin-20261114-r2默认516/516，
host-update-origin-pool1440-20261114-r3大池517/517，均ASan+UBSan、350输入一致。
新增三个具名组覆盖显式origin/回绕/大序号及失败输出、G主动/T请求连续四次更新、
读取后未退休不推进、旧指示，以及成功owner交接/30种负例/两种角色/被动T。
模型仍使用明确模拟的安装/退休结果，不是本机完整0x25/26或安全算法证明。

原r1全量515/516保留：新夹具只推进next_group、未同步推进模拟TX counter，被交接
检查正确拒绝；修正夹具并补ACK状态负例。名为pool1440-r2的运行实际遗漏该flag，
manifest明确为640B，只作默认重复；大池证据只认上述r3。工具第一版括号语法错误
及首轮严格ELF差异也保留，不改写成PASS。最终工具889项（含6项镜像边界）通过。

八SDK：iso/普通pcm320/selected/ssap各node1/2；精确命令见update-origin-builds-
20261114-r1/receipt.json。350组件输入逐文件匹配最终模型/SDK，完整manifest校验。
全部signed/raw/app SHA在update-origin-software-20261114-r1/review.json。

## 部署镜像相同与严格ELF差异分开

新增正式只读工具firmware_equivalence.py比较三种实际部署文件、ELF ALLOC段（含
NOBITS/BSS）、entry/ABI/加载布局和PT_LOAD文件字节。不能只凭raw flash相同忽略
RAM布局。该工具只做比较，不访问设备或赋予协议/硬件通过。

八SDK的raw/sign/app及ALLOC/BSS/执行布局均与e5c90795对应入口相同；六份严格ELF
比较为true，普通PCM两份仍false。后两份的差异只有ELF header的section-table文件
偏移和非加载PT_RISCV_ATTRIBUTES的文件偏移，属性内容本身相同。首轮严格失败和
这些load字节差异保留；没有放宽工具把它们改为严格相等。若改用ELF loader，不能
宣称字面PT_LOAD相同。当前授权流程实际写的是完全相同的app.fwpkg，ELF仅供解析。
完整区分/字节位置在update-origin-equivalence-20261114-r{1,2}。

因此不重复烧录。只复用e5c90795六轮空ISO/所选PCM/基本SSAP的同部署入口兼容证据，
不把未执行的普通PCM两份算硬件通过；也不把原799正式回调、39尾帧、818安全退休
追认为新origin/handoff分支结果。新增相关函数在八个默认ELF中均被GC，尚未执行。
原总FAIL、11入队前UNKNOWN+8服务STOP计数差额、UNCONFIRMED及其它旧失败全部保留。

## 栈、内存与复现

选定SDK静态审计仍为SRAM输入112170B/RW112142B、代码只读非SRAM202631B、所选
OPEN2832B；不含厂商/padding/堆/栈/EM或完整峰值。新origin/selector字段尚无生产
实例，不能据当前无静态增量推导完整后端零开销。
本轮从最后SSAP SDK提取真实RV32 pre-GC对象：commit432B、choose128B、resolve160B、
send128B、prepare_at304B、owner poll112B。包括push后附加调整；对象重定位不是已
链接call edge，不能顺序相加为峰值或把GC入口算0B。原生注册后还须审查完整调用链/
guard/IRQ/ROM/context及实际阶段水位。旧3400/8192B只适用同部署默认路径。

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build
python3 tools/ws63_audio/test_host.py NEW --sanitize --temporary-build --pool-1440
python3 -m unittest discover -s tools/ws63_audio -p 'test_*.py'
python3 tools/ws63_audio/firmware_equivalence.py OLD_BUILD NEW_BUILD
python3 tools/ws63_audio/verify_evidence.py index artifacts/ws63-audio/update-origin-software-20261114-r1/index.json
```

6650文件索引、driver/tools快照、source/ELF/map/固件和原始失败均在上述software目录
及其索引指向位置。对象审计在update-origin-object-stack-20261114-r1，SDK静态审计
在update-origin-stack-selected-20261114-r1。新目录名替换NEW，不覆盖原始结果。

下一步仍是完整正常更新后端：真实父time/map、安全、资源租约、native TX/RX/
重组/public静止、原始读回与旧新SDU生成/绝对播放轴，然后实际0x25/26和业务AUTO。
本轮未注册生产owner或新增能力声明；高配置/单向/发现配对历史、安全、恢复、
校准时延、普通SLE完整矩阵及M0～M5长测继续未完成，不以模型或兼容证据替代。
