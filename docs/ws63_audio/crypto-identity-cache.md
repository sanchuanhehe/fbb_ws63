# 同步字身份缓存：保留实时安全检查的隔离优化

2026-11-06，接续44478622f919358be80bd8136e31ff6aeee983bf，goal ACTIVE。
M0～M5和批准stereo5ms/1440B/4MHz/AUTO/≤30ms不变。本候选仍为加密1440B/10ms mono、
60ms接收缓存/100ms期限及原2ms门槛；不改无线、r1、源相位、播放、队列、TX结果或credit。

## 独立核对的重复工作

实际74bdd459 node1-r2 ELF中ws63_parent_crypto_iob_live为0x27c310/220B，直接调用
identity（0x27bd3a/38B）。后者调用audio_iob_syncword_validate和encode；validate自身
又编码一次。正常输入等价于每次重复两次type1多项式/LFSR编码及32bit游程检查。
源码和实际FUNC调用均核对，不是根据符号存在推断控制流；整个旧live调用持有IRQ锁。
四组既有正常约60s源的task/isr检查数分别11903/12035、10505/12031、10788/12029、
11941/12032，均live_failures0。这些是调用数，不是测得CPU耗时、IRQ最大时长或迟到根因。
原ELF边界、源码提交、原UART哈希/计数见crypto-identity-cache-baseline-20261106-r1。

## 缓存范围与保留的检查

默认OFF `--pcm-crypto-identity-cache`，只允许secure PCM。当前identity函数只处理原有
frame0/type1逻辑ID；不将其推广至别的帧型/ABI或加密算法。这里只缓存纯确定性计算结果，
不缓存“鉴权成功”“加密有效”、原生存活状态、key/IV、发送/接收结果。

构造函数ws63_parent_crypto_install_iob仍独立调用原identity验证/编码，并核对当前SED、
角色、类型、零计数器、保护状态和原事务。仅在同一个IRQ保护的所有权提交中，记录该次
安装的父acb/generation、事务epoch、id及mask；部分安装失败保留原所有权并清除缓存。
缓存位于同一个私有parent owner内，不是跨连接/跨会话全局表，原单父连接限制不变。

每次live检查：

1. 原live_parent先核对owner、acb/generation、sealed/fault、当前Controller身份及SED保护。
   任务上下文仍实际查询gle_sm_link_is_authenticated/encrypted；ISR不新增Host链表访问。
2. 对当前claim_id，installed_identity只接受完整匹配的独立缓存元组且valid==1。
   旧代次、错误事务、claim被改或无缓存均拒绝，不用旧mask顶替新身份。
3. 仍逐次核对iso_active、iso_handle、claim_epoch/id、实际env指针、SED类型、实时保护位
   和SED中的实际同步字字段。缓存mask损坏与SED不符仍拒绝，命中不等于安全检查成功。
4. 非claim/零ID保留旧identity验证错误路径，避免把既有UNSUPPORTED等一概改为成功或
   其他结果。它不获得当前缓存；该冷分支仍可能编码，不能声称所有调用都没有编码。
5. 失效/重复材料/rekey及parent retire通过原erase路径清除缓存；child retire必须先确认
   两个native env都消失再清。ID烧毁水位、硬件counter、资源静止/代次隔离规则不变。

私有结构/非秘密observation仅在开关ON扩展，所有组件统一重编译；不改ROM/Controller/
标准报文ABI。公开遥测只新增cache安装、命中、冷miss、拒绝和清除计数，不输出mask/key/IV。
quiet CRYPTO_IDENTITY_CACHE v1跟随同一parent生命周期，严格版本成对声明。
hits+misses+rejected必须等于旧task_checks+isr_checks，清除与安装/退休分账。
命中后SED检查失败仍同时计入旧live_failures；部分安装失败可以有cache安装和清除而
旧installed为0，这不能被当成成功。派生计数不授予安全、空口或PCM通过。

## 验证与重现

```sh
python3 tools/ws63_audio/test_host.py NEW --sanitize
python3 tools/ws63_audio/test_host.py NEW_POOL --sanitize --pool-1440
PYTHONPATH=tools/ws63_audio python3 -m unittest test_crypto_identity_evidence test_parent_auth_evidence test_secure_pcm_evidence test_phy_evidence test_pcm_profile test_host_stage_evidence test_relay_budget_evidence test_wake_budget_evidence test_r1_failure_evidence test_stack_audit
python3 tools/ws63_audio/verify_evidence.py build BUILD/manifest.json
python3 tools/ws63_audio/stack_audit.py BUILD NEW_STACK_DIR
python3 tools/ws63_audio/phy_evidence.py RUN
python3 tools/ws63_audio/wake_budget_evidence.py RUN --phy EXISTING_PHY_JSON
```

模型实际链接包装原validate/encode入口，正常task16次/ISR16次检查不再调用它们，而任务
鉴权/加密查询仍各增加16次。构造仍独立调用原算法，非claim/零ID仍走原冷路径。覆盖
缓存valid/父/代次/事务/ID/mask损坏、SED损坏、旧claim、parent鉴权/加密/保护/存活丢失、
部分安装失败、retire前资源保留、新事务及key/IV擦除。完整旧crypto模型及G/T错误密钥
注入模型也在ON下运行。该包装是主机调用证据，不是硬件耗时或MIC/音频效果。

当前普通池257/257、1440池258/258 ASan+UBSan及工具217项通过。SDK复用74bdd459的
两板阶段候选driver，仅ON追加新开关；OFF须与对应已测签名固件逐字节一致。
最终ELF审计要求冷构造仍调用identity、匹配缓存helper无外部调用，helper分支不能再进入
identity冷分支，并保留live_parent、实时env/类型及任务鉴权/加密命名调用。不是全CFG、
所有ROM路径或未来WCET证明，完整SED语义与字段损坏另由模型及硬件核查。

构建/模型/离线工具不操作设备；serial_flash写授权应用分区并复位，control_campaign
复位/运行/捕获。固件/原始输出/命令留artifacts，源码/工具/说明选择性本地提交。
在新候选两映射硬件完成前，不声称移除迟交付、提高交付率、达成Host预算或启用AUTO。

## 最终软件里程碑（烧录前）

257/258 ASan+UBSan及最终工具218项通过；四个最终SDK通过、267个C/H及host/device CMake
在四SDK/两模型快照一致；六个历史PHY重放完全不变。精确清单为
crypto-identity-cache-software-proof-20261106-r1.json。

ON signed SHA256：

- node1 `c6aceaebc90f90efbdad5fa9b037c4b9a50895bd3a259711450320d662183f52`
- node2 `9f3c91ec2a10a28f855bf24b52a8e77dcd86c0d7cfdad4013074d935ffe02f78`

两OFF签名逐字节等于74bdd459阶段候选：8d7a119d…b996e / 98b922b0…7f9bf。
初始node1-r1构建的ELF审计失败原样保留且从未烧录：环境查询经过SDK跳板，而非直接
命名调用。最终核对readelf的__wrap_evt_task_comm_env_get为0x14cc88、size0 FUNC，
可执行.rom_ram_cb_text内，map的.romcall输入段只占4B，唯一j16确实跳到实际getter FUNC。
按map界定这个特定跳板，不把任意数据标签当函数，也没有跳过环境检查。
工具反例覆盖非执行段、OBJECT符号、错误大小/地址/目标、无map、额外指令及缺调用者。
后续node1-r2/node2-r1才是最终镜像；首轮失败不是硬件故障或cache功能失败。

静态组件SRAM输入152813/RW152785B，较阶段版+60B（private parent owner+40、quiet
observation+20），不含厂商/对齐/栈/堆/EM；code/RO202773/202901B另账。
OPEN所选2736B不变，live入口64B、缓存helper16B、旧identity32B；不同分支/子调用不能
机械相加为全栈上界。新候选实际8KiB/≤7KiB水位和任务/IRQ耗时仍需测量，不能挪用旧水位。

源、原算法调用见证、模型/工具、初始失败、ELF/map/固件和OFF对照冻结于
crypto-identity-cache-evidence-20261106-r1索引，receipt逐文件关联本地提交。
当前仍为74bdd459 G301/T305且正常静止，尚未部署cache。后续两映射独立记录cache与旧
live检查分区、正式PCM、迟交付、source job/消费、TX退休、credit和回收；没有命中率替代
安全或无线成功。硬件负面、完整恢复/SLE/正常更新/AUTO/长测及M0～M5仍未完成。
