# 初始父信道图的可信来源与无变化分类边界

接续bec84f6c、cf3f071f，完整goal ACTIVE。此里程碑补只读、可复现的根因证据，
没有改运行代码、放宽OPEN或启动图屏障、触发分类、烧录或复位设备。
当前没有构建/硬件实验运行；原有.gitignore和tools/iso_probe等无关文件保持。

## 直接实板证据

control-post-parent-report-pcm320-g305-20261113-r1，两端公开op2超时、PCM0、
native installation0。OPEN首次G/T probe都是revision0/count0/pending0，LM协议
图feffbfffffffffffff3f、SED ffffffffffffffffff0f。G在map-ready阶段等待94次，
T等待OPEN94次。末次周期probe仍BUSY，退休快照已有revision1/effective30560：
G approved1/settled0，T late1/settled1。不能从末次快照倒推首次queued/settled
时点，更不能直接相减两板TCXO。原始FAIL及全部资源退休记录不改变。

已有20轮空ISO和G301的有效PCM首图证明的是具备真实transition的已测路径；
没有证明“初始图始终不变化”也能完成OPEN。本轮G305不足以证明每个BUSY都因
图不变，但结合下列本机指令，可以证明当前等待策略并非通用建链实现。

## 本机原生控制路径：审计而非硬件结论

Controller libbgtp.a SHA-256：
017a773c3cb4aad449f2da059de2b1ff3a806c8019e249977760dd3b6e6ddc7f。
ROM SHA-256：22d92fbba1a7a7333a6fc4a8e1f38b791c06ec3b495e5dc8734bfb44575f39db。
abi-initial-map-contract-20261113-r1保留五个原始对象、符号、重定位、隔离函数及
ROM消息函数，result.json保存输入哈希和全部实际提取命令。正式工具的15项
指令witness检查通过；所有地址为对应函数内偏移，不能当最终链接地址。

| 证据 | 实际行为 | 对WS63的含义 |
|---|---|---|
| lm_gle_req_map_upd_act +0x86/+0xd0 | 从Host分类取得候选并经实际扫描/共存筛选 | 请求不是指定最终固定图；必须保留原分类策略 |
| 同函数 +0x10a..+0x11c | 比较LM+95与10B候选；相等时a5=0，跳到+0x4c返回，不调用+0x126构造器 | 周期定时器可继续跑但没有真实transition；等待自然更新不能保证进展 |
| 同函数 +0x132..+0x13e | 继续设置原0xb007f timer | timer活跃不是已产生图事务，不能靠新固定延时假定完成 |
| dm_gle_hci_set_chnl_cls_act +0x5c/+0x66 | Host分类相同，跳过+0x8c的广播 | 重发相同0x0409不能当作必然刷新；不借用原--map-update固定掩码做产品修复 |
| lm_gle_create_map_srv_fsm +0x04/+0x6a/+0xa6 | 分配24B、建立真实native service、转发原消息；成功返回2，失败释放自身分配并返回0 | 不能把0当已创建；消息转移/失败/销毁必须先核查，不直接调它伪造完成 |
| lm_gle_acb_init_desc +0x2e/+0x32 | 构造参数+50..59复制到LM+95..104 | 有真实初始图来源；与Host bind时读当前LM是不同证据 |
| 同函数 +0x02/+0x0e/+0x14 | 输入role60→LM52，peer63→LM69 | 初始图需绑定正常连接身份、角色、代次，不能只按acb索引猜匹配 |
| lm_gle_acb_init_task_param | 前60B复制；local stamp来自输入72/fine76；T的差值另读wire0 | 本机local时间与wire时间不能混用；没有证明wire0应再次加24bit offset |
| lm_gle_acb_start、start_init_map | 先发连接完成，再启动原生评估和timer | 函数名称的init_map不是已完成MAP指示或已获得effective instant |

目前first_map_ready要求可信timeline/revision、settled/approved、无MAP service、
LM与SED一致。这些屏障仍保持；本审计不把revision0、map_pending0或图非零授权
为可安装。首reservation整段、安装前身份/安全/资源复核、每事件follow-parent、
readback和故障清退也不改变。

## 标准核对与推导边界

本地T/XS10002-2025 V2.2.0 SHA-256：
2c610f62f369d330064e0cf562056d78991351647c8e62350b3ff7f6d9e7ebf7。
已逐页渲染/查看物理PDF98、99、134页（印刷92、93、128），文本及PNG在
abi-initial-parent-map-20261113-r1。复现：pdftotext -layout原PDF；pdftoppm -f98
-l99及-f134 -l134 -scale-to1400 -png原PDF。原PDF只读，没有生成修改版标准。

§7.1.4.3表29/30的传输指示为2.4GHz60B，含32bit系统基础时隙顺序号（范围30bit）、
24bit微秒偏移和80bit可用跳频图；时隙顺序号描述事件组起始。native60B布局
和字段偏移与表的长度相容，但这不自动证明当前调用者何时接纳/发送了这些
字段，也不证明它们在后续断链/重连中的有效性。尤其不能将wire0改解释成
“当前时钟再加offset”、忽略fine或从T提前接收窗口反推共享effective instant。

§7.2.9图64要求G发地图指示，并按生效时刻处理旧/新图，考虑T未收信令。
已查段落未要求为了IOB必须先发生一次自然分类变化；也没有由此证明可以
跳过peer ACK或把单方snapshot当标准事务。相同图主动刷新能否复用本机真实
MAP procedure仍需核查接收/ACK、原生消息所有权、超时、取消和父销毁，不能
仅凭构造器存在声明已支持或标准互通通过。

## 后续实施选择及不可省略的证明

当前可研究两个真实来源，尚不授权安装：

1. 正常连接建立报文的初始图与共享时间身份：需要在原参数被释放前捕获，核对
   G/T实际生产者、字段更新时间、首有效事件、fine转换及native接纳结果；绑定
   native对象/peer/role/父代次，并覆盖发生于Host bind前的MAP更新和销毁。
2. 在不改变分类策略的前提下，正常请求一次可验证的MAP procedure；若分类图
   未改变，也必须有真实标准指示、ACK、有效时刻和LM/SED退休证明。不能将同
   掩码HCI成功当成这件事。ROMfsm_msg_alloc增加20B头并返回payload地址，
   fsm_send_basic_msg会报告分配失败；新命令若采用该边界，必须明确正常队列
   接纳、消息forward返回2、native clear及旧generation/同地址复用的语义。

先完成上述所有权/时间身份检查并选定最小正常协议接入，再实现对应模型与
两角色空ISO，保留全部失败，然后重跑本版320B/10ms PCM。不要反复只挑有自然
图变化的成功样本，也不靠关闭分类、固定all-map、私有wire字段或新等待绕开。
本问题不替代Host迟到、native错误、TX UNCONFIRMED、安全/恢复/SLE/AUTO或长测。

## 工具、反例和真实验证范围

复用audit_iob_abi.py新增--initial-map-only --rom；不额外散落另一份提取脚本。
仅允许新artifacts子目录；错库/错ROM在输出前失败，不混合其他模式。指令检查
要求隔离函数、真实指令列及对应重定位，不能把数据/符号名当调用。

    python3 tools/ws63_audio/audit_iob_abi.py NEW --initial-map-only --rom artifacts/ws63-rom/20261027-222151/ws63_23121301_rom_0x00100000_0x4c000.bin
    PYTHONPATH=tools/ws63_audio python3 -m unittest test_initial_map_abi test_open_map_abi test_iob_clock_audit

14项通过，包括真实原库、改等值分支/返回值/forward参数、错误输入偏移、把
local/wire时间互换、无指令的重定位、重复函数及混合模式/错哈希不产生输出。
这些是静态提取/工具测试，不是Host媒体模型、SDK构建或新硬件结果。运行组件
未改，不重复构建/烧录。此前cf3f071f的410/411/两SDK结果保持原范围。
