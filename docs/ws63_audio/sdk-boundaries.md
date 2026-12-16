# 单对单 PCM 的 SDK 接入与回归边界

应用从 [PCM terminal 示例](../../src/application/ws63/ws63_audio/examples/pcm_terminal/README.md) 和 [ws63_audio.h](../../src/application/ws63/ws63_audio/include/ws63_audio.h) 开始。示例可单独编译，运行时由 Host 初始化一次，交给应用 `audio_context *`，并保留唯一工作任务。[主机测试](../../src/application/ws63/ws63_audio/tests/test_public_pcm_terminal.c) 使用真实核心和模拟后端、时钟。[固件入口](../../src/application/ws63/ws63_audio/app/audio_entry.c) 仍注册 `audio_pcm_endpoint`。替换端点时只保留一套应用回调。

| 层次 | 调用关系与所有权 |
|---|---|
| 应用 | 示例用 `audio_request` 依次请求 DISCOVER、CONFIGURE、ENABLE、START，每步收到完成事件再继续。START 完成后用 `audio_get_streams` 获取本代句柄。STOP 默认排空，回到 READY 后调用 `audio_get_stop_status(ctx, &status)`，成功时另查 `status.tail_result`。同通道再次 START 要重取句柄，最终等 RELEASE 完成。 |
| Host 与会话 | [audio_control.c](../../src/application/ws63/ws63_audio/app/audio_control.c) 在服务绑定后调用 `audio_ws63_host_attach`。DISCOVER 确认已有服务发现结果。[ws63_platform.c](../../src/application/ws63/ws63_audio/platform/ws63_platform.c) 的 `audio_ws63_host_poll` 推进会话后端和核心。同一任务也可单独分派接收或回收 TX。回调只借用数据，禁止在回调里轮询、等待或重初始化。 |
| 发送 | [audio_core.c](../../src/application/ws63/ws63_audio/core/audio_core.c) 在 `audio_submit` 受理时复制 PCM 并分配票据。内置端点用私有 `audio_submit_before` 保留更早的截止时间。两者经 [会话后端](../../src/application/ws63/ws63_audio/app/audio_session_backend.c)、[服务会话](../../src/application/ws63/ws63_audio/app/audio_service_session.c)、[服务通道](../../src/application/ws63/ws63_audio/platform/ws63_service_channel.c) 进入 `ws63_native_tx`。原生归还经 `audio_backend_tx_done` 回到核心，按票据核对 `sent`。 |
| 接收 | `ws63_native_iob` 管理原生描述符。服务通道交给 `audio_periodic_*` 组装与按期交付，经 `audio_backend_receive` 进入核心。分别核算有效 `receive`、逐帧内容和 `consume` 返回。`missing=1` 是补零，有效静音仍算消费。故障清退另查队列、借用、成员、组和额度，正常 STOP／RELEASE 需各自完成。 |
| 兼容与诊断 | 标准 `0x0022` 与方格 B0/B2 分开验收。兼容入口在 [ws63_native_llcp.c](../../src/application/ws63/ws63_audio/platform/ws63_native_llcp.c) 的 `ws63_vendor_open_plan`，由 `work_open` 在原 OPEN 代次和期限内接入同一原生通道。保留安全检查和清退所有权。B4 单独验证运行期更新。`review_business` 只评估无线预算，不执行 AUTO 切换。 |

**容易误读的接口和文档**

- [component.cmake](../../src/application/ws63/ws63_audio/component.cmake) 用私有搜索路径组装固件。`include/ws63_audio_backend.h` 供 Host 驱动，应用不自行初始化或轮询。`ws63_audio_media.h` 的 DLI 分片与 `ws63_audio_periodic.h` 的周期 PDU 组装分属不同层，应用无需再封装 PCM。当前公开提交接口只约定 PCM，外部编码帧透传尚未交付。
- `AUDIO_TX_SLOTS=8` 表示存储槽数，当前 WS63 服务后端提供 2 个发送额度。`sent` 的 `AUDIO_OK` 确认本地发送完成，对端交付还要查接收回调。`AUDIO_E_TX_UNCONFIRMED` 表示已归还本地资源，空口结果未知，不补发过期帧。
- [audio_pcm.c](../../src/application/ws63/ws63_audio/core/audio_pcm.c) 分别处理格式表示、能力声明和本地校验。普通校验接受 16 kHz、LE16、单声道的 320 B／10 ms 或 640 B／20 ms。1440 B 池只改变存储上限。1440 B 实验会话选择 48 kHz、LE24、单声道、10 ms。双声道 5 ms 仍是目标。实际使用还要通过对端协商和平台准入。
- [11 月 1 日后端记录](public-session-backend.txt) 和 [端点记录](public-pcm-endpoint.txt) 对应当时的明文实验。当前 `--pcm-session` 依赖服务通道，安全候选还需 `--pcm-secure`，安全策略不降级。`--repair-probe` 与正式控制节点互斥。方格兼容的 `--query-vendor-install` 只覆盖空 ISO，增加 `--query-peer-control` 后还需 `--query-media` 才进入媒体路径。

**从仓库根复验**　按 [2026-12-14 主线修订](execution-plan.txt) 分开记录主机、回放和实板结果。`artifacts/ws63-audio/` 下的本地归档不随 Git 分发。

当前示例源自 f17a476ac。公开头编译与符号证据在 `pcm-terminal-example-20261214/`。下表的五项 CTest 在 8a0afc73b 的两个池配置均通过，见 `periodic-rx-wake-host-20261214/distinct/`。方格最新失败与退场复核另见 [MEMBER_CLOCK 记录](hi3372-interop.md)。不把本机演示、原厂兼容和标准第三方互通合并判定。

| 用途 | 入口与判据 |
|---|---|
| 示例与主机回归 | 用示例 README 的独立构建命令运行 `public_pcm_terminal_lifecycle`。改动会话或原生层时，按 [CMakeLists.txt](../../src/application/ws63/ws63_audio/CMakeLists.txt) 复验 `public_audio_session_backend`、`timed_public_core_service_restart_generation_and_credit`、`native_channel_lifecycle_owner`、`native_channel_vendor_first_start`。完整主机回归用 `python3 tools/ws63_audio/test_host.py NEW_RUN --sanitize --temporary-build`，需新目录名，写入 `artifacts/ws63-audio/`。 |
| 证据回放 | 双 WS63 按 [源时序记录](source-host-job-budget.md) 使用 [source_distribution_evidence.py](../../tools/ws63_audio/source_distribution_evidence.py) 的 `--replay-current`，先运行可信归档中的原版解析器，再另存新报告。方格按 [IV_LAST 实板与独立回放](hi3372-interop.md) 执行 `bash artifacts/ws63-audio/hi3372-iv-last-result-20261214/replay.sh`。预期业务退出码仍为 1，分类退出码为 0。回放一致保留原 FAIL。 |
| 构建与设备 | [build_audio.py](../../tools/ws63_audio/build_audio.py) 会重建共享 WS63 SDK 产物，[方格构建](../../tools/ws63_audio/hi3372_peer/build.py) 使用 SDK 副本，两者均不烧录。[WS63 工具](../../tools/ws63_audio/README.txt) 和 [方格工具](../../tools/ws63_audio/hi3372_peer/README.md) 中的 `control_campaign.py`、`observe_309.py` 和 `observe_3372.py` 正常窗口涉及复位，`loader_download.py apply` 会写板，`passive_rx2.py` 访问仪器。复用 309 固件时，按窗口核对原部署回执和本轮独立 AP1 读回。共享构建和设备由主线程协调，不打断进行中的写入、回读、采集和退场，不重跑 LINK_CHECK、IV_LAST。 |

### 2026-12-14　公共示例的代次和票号

旧示例用 last_ticket 和累计数记录完成。若两笔同轮退休且仅一笔过期，
交换过期的票号可得到同一摘要，且旧示例把过期算入失败。现在沿用单个
sent 回调，在同一任务把流句柄、票号、结果转给可选的应用处理者。
公开提交被拒时没有待还票号。受理后才报告的错误仍须逐票处理。
STOP 尾帧只在版本、结束状态和原流代次一致时发布，新的 START 或
DISCOVER 被接受后清除示例的旧结果。核心仍可查询上一次 STOP 的历史。

基线 cfdc20931，证据 `artifacts/ws63-audio/sdk-example-stop-20261214/`，
清单 `5127c4ba985532a698748afe17c1c153bc637b113e85e0cb59791e8e10c0bb73`。
见 per-ticket-reproduction.log、changes.sha256、combined.patch 和两个
full.log。主机 CTest 两种池分别 1824/1824、1825/1825，覆盖两笔倒序完成、
提交后原缓冲改写、真实额度耗尽、异步拒绝、STOP 超时、取消及旧票隔离。
可用上表全量命令或示例 README 的单项命令复现。没有改公开库 ABI，
没有替换在板固件或增加无线验收结果。

### 2026-12-14　外部应用链接与双向 PCM 消费

从独立 C11 工程把 ws63_audio 作为子目录加入，只链接 pcm_terminal。
构建目标给应用提供 pcm_terminal.h、ws63_audio.h、匹配的池定义和核心链接
依赖。原来在同目录测试时可继承池宏并手工链接核心，无法发现外部应用遗漏
头、依赖或 1440 档池定义。现在用 [外部项目](../../src/application/ws63/ws63_audio/tests/pcm_consumer)
在两种配置各自检查头和库的容量一致，业务帧仍固定 320 B。Host 负责分配、
初始化上下文与调度。此入口适用于主机构建树，未提供独立安装包。

应用可注册 play 接收借用的数字消费数据及流代次、序号、期限、缺失标记。
两端模型互传真实核心复制的不同内容，在同通道重新启动及 RELEASE 后重建时
核对每字节、回绕、旧完成、旧包、尾帧及票号。被拒的 START 仅在 RELEASE
完成后清除设置错误。断开态 DISCOVER 异步忙时，回到 Host 等下一次显式请求。
原端点、控制器和设备均未变。

证据以 ad7ba2360 为基线，源码逐项摘要见
artifacts/ws63-audio/pcm-terminal-duplex-20261214/changes.sha256，
目录清单 SHA-256 为 d2c6d57d34b9703cadc24cc82975be8cdcd5d9dca30a302366f95148e20d8aba。
按示例 README 运行两个 public_pcm_terminal_ 测试和外部链接，另用
-DAUDIO_POOL_1440=ON 重复。GCC 两种外部工程均通过，仅有两个公开头。
Clang ASan、UBSan、LSan 完整主机回归分别为 1827/1827 和 1828/1828。
此处的设备、无线和第三方验收均未执行。

### 2026-12-16　外部 Host 与应用共用同一固定池容量

外部应用链接 pcm_terminal，独立编译的 Host 只链接 ws63_audio_core。
原来开启 AUDIO_POOL_1440 时，应用和已编译库是 1440 B，外部 Host 的
重组槽与周期槽仍按 640 B 声明。同目录测试会继承目录宏，无法发现该差异。
现在核心导出相同池定义。应用仍只见两个公开头，不继承 Host 的内部头。
池容量与端点格式协商分开，未增加任何可宣告能力。

基线 f121c9dcb，证据 artifacts/ws63-audio/pcm-host-consumer-20261216，
清单 a2fc74c5f5c20425884949746d2db04a801e1294c20fb01c74edaea98c44133e。
verification.md 留有原始反例。按示例 README 从外部根目录编译 client，
分别传入 -DAUDIO_POOL_1440=OFF 和 ON，GCC 两次通过，usage.log 中
应用、Host、核心分别全为 640 或全为 1440。Clang ASan、UBSan、LSan
回归分别通过 1827/1827 和 1828/1828。只改主机 CMake 传递和外部测试，
未执行板级 SDK 构建或设备测试，不用于解释跨芯片接收失败。

### 2026-12-16　安全清退后复用公开 PCM 示例

在 10609fe01 上复现了旧错误阻止新一轮发现。旧票仍在途时 Host 拒绝
rearm。退休、归还两笔额度、新父代通过鉴权并 ready 后，核心已回到
DISCONNECTED，示例仍持有旧句柄并返回 -11。故障退场没有 RELEASE 完成事件。

现在只有 FAULT 作废示例的两个流句柄，发送退休仍按回调携带的原票据和句柄
处理。Host 确认新父链就绪后由应用显式请求 DISCOVER。该请求完成后才清错。
普通配置失败仍需正常 RELEASE。示例没有替代 Host 判断父链是否已鉴权。

证据见 `artifacts/ws63-audio/host-residency-20261216/sdk/`，清单 SHA-256
`f22089cbd22f73f94388e10aec60fc649a6f3539e2635fbd93f0ca27241ae14d`。
`negative.log` 是原版失败，`README.md` 记录原版对照的构建命令。
按示例 README 构建后执行 `ctest --test-dir "$build" -R public_pcm_terminal --output-on-failure`。
主机 Clang ASan/UBSan 全量默认池 1838/1838，1440 池 1839/1839，
独立 GCC 示例 3/3。全量包含并行开发中的 Host 阶段计时测试。
Host、协调器、核心和示例使用实际代码，服务、时钟及鉴权结果为夹具。
本项未构建目标固件，未验证断电、实板重连或方格故障隔离后的可复用性。

### 2026-12-16　正常 RELEASE 后同父链重开时鉴权失败

在 be32c09f9 的真实 Host 后端、核心和公开示例中加入一条故障用例。
成功 RELEASE 已封闭媒体入口。再次 DISCOVER 在重新申请媒体资源前
重新核对鉴权。若此时鉴权失败，后端和核心同时锁存故障。旧入口会因
released 拒绝清退，又因 FAULTED 拒绝连接新父链。两种池均复现。

现在仅在后端已锁存故障、核心确为 FAULTED 时允许这个已释放的实例
进入原有清退检查。沿用所属任务、原父链代次、控制层静止、借用、槽和
credit 核对。成功后旧入口仍封闭，不能再次清退。新父链必须严格更新
代次并通过鉴权，新的 DISCOVER 异步成功才清除示例的故障记录。
用例还注入上一次 RELEASE 前的旧完成和接收，验证不会重新交付。

复验用 `ctest --test-dir "$build" -R '^public_pcm_terminal_rearm$' --output-on-failure`。
两池 Clang ASan/UBSan 分别 1841/1841、1843/1843。原版回归失败以及
扩充测试时误用新句柄与自身代次比较的失败单独保留，最终测试分别保存两组
旧句柄。证据目录 `artifacts/ws63-audio/released-fault-20261216`，清单摘要
`8cb334d10f2c1bbba968f10c688e3dfe264aeb4eef0212a912c7ad4a48ea9a00`。
时钟、服务和鉴权判定由主机夹具提供。没有复位设备，不证明目标板鉴权恢复，
也不改变方格故障隔离要求或解释其原生拒收。

### 2026-12-16　公开示例接收调用者的完整字节数

在 cdaf340d3 的公开示例与真实核心组合中，调用者把 65856 B 交给
pcm_terminal_send 时，在函数入口前已截断为 320 B。两种池均复现。
示例改用 size_t 入参，超出 uint16_t 范围直接拒绝，其余仍由核心按
协商长度检查。调用者需要重新编译并传原始长度。核心 audio_submit
接口未变。已先自行截断的输入无法从数值还原。

同一流先提交 0、319、321、65856 和 SIZE_MAX，均未动票据、未发起
传输。随后连续两次正常 320 B 入队和原额度耗尽、退休检查均通过。
复现用示例 README 的 public_pcm_terminal_lifecycle 测试。默认与
1440 池 Clang ASan、UBSan、LSan 全量通过 1842 与 1844 项，GCC
-Wconversion 通过。未构建或改写板端。证据目录
`artifacts/ws63-audio/terminal-width-20261216` 含原失败及重现命令，
SHA256SUMS 摘要为 `4b162034cb8004d72f5eb43e34e873415ccc0eb6701a0b8bc1e8b9c109ba59b0`。

### 2026-12-17　RELEASE 后截止故障和跟随端代次

复核基线 f099c9533 的公开示例、平台、会话后端和核心，复用模拟服务、
时钟和鉴权判定。双方实板未参与。先启动、STOP、同一数据路径再次
START、STOP，再检查 RELEASE。核心与后端按原顺序运行，完成通知
并不覆盖核心的截止检查。

| 场景 | 原结果 | 修订后 |
|---|---|---|
| 回复早 1 µs | 正常结束 | 保持，无 abort，不能按故障 rearm |
| 回复恰在截止 | 核心和应用 -8，后端持续返回 0，静止后 rearm 仍 -3 | 下一次 Host 轮询交接 -8，同父代只启动一次清退 |
| 服务仍忙时截止 | 原故障清退 | 保持原进度和忙态保护 |
| 正常释放后 DISCOVER 在首次派发前到期 | 与回复恰到截止相同 | 交接 -8，未复用旧服务 |
| 交接前服务已换父代 | 未转交核心超时 | 保留 -8，禁止清退新父代 |
| 远端跟随后故障已退场 | 新父代接入前，旧后端再次触发 abort | 故障 rearm 成功才撤旧跟随，正常 RELEASE 仍可继续跟随 |

`audio_session_backend_poll` 在已释放且不跟随时仍核对核心 FAULTED，
只在服务仍属于原父代时转交清退。首次核心超时事件仍由应用收到，
下一次轮询取回后端状态。旧会话的媒体入口保持关闭。服务未静止
时仍为 BUSY，原有 TX/RX 占用、回调和 credit 检查不变。包含 2 个
credit 的夹具在静止后可前进一个代次、重新 attach、完成 DISCOVER。
此项不代表方格隔离后的同启动重用通过，也不解释 CDC1 的 0x8010。

复现用示例 README 中的 CMake 命令。两套池各 7 项定向及全量
1848/1848、1850/1850 项 ASan/UBSan/LSan 主机测试通过。未单独构建 SDK。
证据 `artifacts/ws63-audio/release-boundary-20261217/` 34 项，清单摘要
`83821a2159b9654a052848c9acfd49b18411061281c057255467f46e91a29336`。
before.log 和 after.log 为外部夹具。最初 reproduce-host.log 的等待中
attach 预期误写为 -3，实际仍在等待，应为 -4。改正后同一组断言链接
原后端复现 4 个失败，见 original.log。以下在副本上重放，避免改动原件。

```sh
r=artifacts/ws63-audio/release-boundary-20261217
(cd "$r" && sha256sum --quiet -c SHA256SUMS)
d=$(mktemp -d)
cp -a "$r"/. "$d/"
bash "$d/original.sh" 2>"$d/check.err"
(cd src/application/ws63/ws63_audio && sh "$d/run.sh") | cmp - "$r/after.log"
```
